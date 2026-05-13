from __future__ import annotations

import math
from datetime import date
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.symptoms import SymptomCheckRequest
from app.services.facility_dedupe import (
    cluster_by_normalized_phone,
    pick_cluster_keeper,
)
from app.services.facility_validation import (
    looks_like_synthetic_name_clone,
    normalize_sa_phone_digits,
)
from app.services.firestore_store import FirestoreStore, now_utc
from app.services.symptom_triage import evaluate_triage


def list_tips(category: str | None = None) -> list[dict]:
    store = FirestoreStore()
    rows = store.query_all(store.tips, order_by="created_at", desc=True)
    if category:
        c = category.strip().lower()
        rows = [r for r in rows if str(r.get("category", "")).lower() == c]
    return rows


def daily_tip() -> dict | None:
    rows = list_tips()
    featured = [r for r in rows if bool(r.get("featured"))]
    return (featured[0] if featured else (rows[0] if rows else None))


def create_symptom_check(user_id: str, payload: SymptomCheckRequest) -> dict:
    store = FirestoreStore()
    history = store.query_eq(store.symptoms, "user_id", user_id, order_by="created_at", desc=True, limit=10)
    recurrence_count = len(
        [
            row
            for row in history
            if set(str(s).lower() for s in row.get("symptoms", [])) == set(str(s).lower() for s in payload.symptoms)
        ]
    )
    recent_skipped_meds = len(
        [
            row
            for row in store.query_eq(store.medication_logs, "user_id", user_id, order_by="updated_at", desc=True, limit=10)
            if str(row.get("action", "")).upper() == "SKIPPED"
        ]
    )
    triage = evaluate_triage(
        payload,
        recurrence_count=recurrence_count,
        recent_skipped_meds=recent_skipped_meds,
    )
    created_at = now_utc()
    next_lines = "\n".join(triage.next_steps)
    row = {
        "user_id": user_id,
        "symptoms": payload.symptoms,
        "duration": payload.duration,
        "severity": payload.severity,
        "red_flags": dict(payload.red_flags),
        "risk_context": payload.risk_context.model_dump(mode="json"),
        "result_level": triage.urgency.value,
        "possible_causes_disclaimer": triage.possible_causes_disclaimer,
        "reason_for_recommendation": triage.reason_for_recommendation,
        "next_steps": triage.next_steps,
        "app_actions": triage.app_actions.model_dump(),
        "possible_explanation": triage.possible_causes_disclaimer,
        "recommended_next_steps": next_lines,
        "created_at": created_at,
    }
    return store.add(store.symptoms, row)


def symptom_history(user_id: str) -> list[dict]:
    store = FirestoreStore()
    rows = store.query_eq(store.symptoms, "user_id", user_id, order_by="created_at", desc=True)
    return rows


def _facility_services_search_text(services: Any) -> str:
    if services is None:
        return ""
    if isinstance(services, list):
        return " ".join(str(x) for x in services)
    return str(services)


def list_clinics(search: str | None = None, city: str | None = None, clinic_type: str | None = None) -> list[dict]:
    store = FirestoreStore()
    rows = store.query_all(store.clinics, order_by="name")
    if search:
        term = search.strip().lower()
        rows = [
            r
            for r in rows
            if term in " ".join(
                [
                    str(r.get("name", "")),
                    str(r.get("city", "")),
                    str(r.get("address", "")),
                    _facility_services_search_text(r.get("services")),
                ]
            ).lower()
        ]
    if city:
        rows = [r for r in rows if str(r.get("city", "")).lower() == city.strip().lower()]
    if clinic_type:
        rows = [r for r in rows if str(r.get("type", "")).lower() == clinic_type.strip().lower()]
    return [_normalize_facility_email_fields(dict(r)) for r in rows]


def _normalize_facility_email_fields(row: dict[str, Any]) -> dict[str, Any]:
    """Make sure facility rows expose consistent email/booking_email/accepts_email_booking values."""
    email = row.get("email")
    booking_email = row.get("booking_email")
    accepts = row.get("accepts_email_booking")
    if accepts is None:
        accepts = bool((isinstance(booking_email, str) and booking_email.strip()) or (isinstance(email, str) and email.strip()))
    row["email"] = email if isinstance(email, str) and email.strip() else None
    row["booking_email"] = booking_email if isinstance(booking_email, str) and booking_email.strip() else None
    row["accepts_email_booking"] = bool(accepts)
    return row


def _normalize_facility_for_appointment(row: dict[str, Any]) -> dict[str, Any]:
    """Ensure legacy appointment flow sees type/email-compatible clinic snapshots."""
    out = dict(row)
    if not out.get("type"):
        raw = str(out.get("category") or out.get("facility_type") or "Clinic")
        out["type"] = raw.replace("_", " ").title()
    return _normalize_facility_email_fields(out)


def get_clinic(clinic_id: str) -> dict[str, Any] | None:
    store = FirestoreStore()
    for collection_attr in ("clinics", "hospitals", "pharmacies"):
        col = getattr(store, collection_attr)
        row = store.get(col, clinic_id)
        if row:
            return _normalize_facility_for_appointment(row)
    return None


def find_facility(facility_id: str) -> dict[str, Any] | None:
    """Look up a facility across clinics/hospitals/pharmacies and tag the source collection."""
    store = FirestoreStore()
    for collection_attr in ("clinics", "hospitals", "pharmacies"):
        col = getattr(store, collection_attr)
        row = store.get(col, facility_id)
        if row:
            normalized = _normalize_facility_for_appointment(row)
            normalized["facility_collection"] = collection_attr
            return normalized
    return None


def _to_float(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            parsed = float(value)
        except ValueError:
            return None
        return parsed
    return None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_km * c


def _estimate_eta_minutes(distance_km: float) -> int:
    # Conservative city-driving estimate to keep expectations realistic.
    avg_city_speed_kmh = 35
    return max(2, int(round((distance_km / avg_city_speed_kmh) * 60)))


def _normalize_services(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return []


def _category_to_collection(category: str) -> str | None:
    normalized = category.strip().lower()
    if normalized in {"all", ""}:
        return None
    mapping = {
        "clinic": "clinics",
        "clinics": "clinics",
        "hospital": "hospitals",
        "hospitals": "hospitals",
        "pharmacy": "pharmacies",
        "pharmacies": "pharmacies",
    }
    return mapping.get(normalized)


def _urgency_match_score(urgency: str, category: str, services: list[str], emergency_capable: bool) -> int:
    if urgency not in {"urgent", "emergency"}:
        return 1
    service_blob = " ".join(services).lower()
    if emergency_capable or "emergency" in service_blob or "trauma" in service_blob or "icu" in service_blob:
        return 1
    if "hospital" in category.lower():
        return 1
    return 0


def _distance_score(distance_km: float, radius_km: float) -> float:
    bounded = min(max(distance_km, 0.0), max(radius_km, 0.1))
    return 1.0 - (bounded / max(radius_km, 0.1))


def _rating_score(value: Any) -> float:
    rating = _to_float(value) or 0.0
    return min(max(rating / 5.0, 0.0), 1.0)


def _compute_score(
    item: dict[str, Any],
    *,
    urgency: str,
    radius_km: float,
) -> int:
    urgency_match = _urgency_match_score(
        urgency=urgency,
        category=str(item.get("category", "")),
        services=item.get("services", []),
        emergency_capable=bool(item.get("emergency_capable", False)),
    )
    open_now = 1 if bool(item.get("open_now", False)) else 0
    emergency_capable = 1 if bool(item.get("emergency_capable", False)) else 0
    distance_component = _distance_score(float(item.get("distance_km", radius_km)), radius_km)
    rating_component = _rating_score(item.get("rating"))
    score = (urgency_match * 40) + (open_now * 20) + (emergency_capable * 20) + (distance_component * 15) + (rating_component * 5)
    return int(round(score))


def _is_open_now(raw: dict[str, Any]) -> bool:
    if bool(raw.get("open_24_hours", False)):
        return True
    opening_hours = str(raw.get("opening_hours", "")).lower()
    if "24" in opening_hours and "hour" in opening_hours:
        return True
    return False


def _fetch_firestore_healthcare_rows(collection_name: str) -> list[dict[str, Any]]:
    store = FirestoreStore()
    if collection_name == "hospitals":
        rows = store.query_all(store.hospitals, order_by="name")
    elif collection_name == "pharmacies":
        rows = store.query_all(store.pharmacies, order_by="name")
    else:
        rows = store.query_all(store.clinics, order_by="name")
    return rows


def _normalize_row_for_nearby(row: dict[str, Any], collection_name: str) -> dict[str, Any] | None:
    raw_lat = _to_float(row.get("latitude"))
    raw_lng = _to_float(row.get("longitude"))
    if raw_lat is None or raw_lng is None:
        location = row.get("location")
        if isinstance(location, dict):
            raw_lat = _to_float(location.get("latitude"))
            raw_lng = _to_float(location.get("longitude"))
        else:
            lat_attr = getattr(location, "latitude", None)
            lng_attr = getattr(location, "longitude", None)
            raw_lat = _to_float(lat_attr)
            raw_lng = _to_float(lng_attr)
    if raw_lat is None or raw_lng is None:
        return None

    email_value = row.get("email")
    booking_email_value = row.get("booking_email")
    return {
        "id": str(row.get("id", "")),
        "name": str(row.get("name", "")).strip(),
        "category": str(row.get("category") or row.get("type") or collection_name[:-1]),
        "address": str(row.get("address", "")),
        "phone": (str(row.get("phone")) if row.get("phone") else None),
        "email": (str(email_value) if email_value else None),
        "booking_email": (str(booking_email_value) if booking_email_value else None),
        "accepts_email_booking": bool(row.get("accepts_email_booking", False)),
        "services": _normalize_services(row.get("services")),
        "rating": row.get("rating"),
        "open_now": _is_open_now(row),
        "open_24_hours": bool(row.get("open_24_hours", False)),
        "emergency_capable": bool(row.get("emergency_capable", False)),
        "latitude": raw_lat,
        "longitude": raw_lng,
        "source": "firestore",
    }


def _enrich_with_google_places(
    *,
    lat: float,
    lng: float,
    radius_km: float,
    category: str,
) -> list[dict[str, Any]]:
    api_key = settings.google_places_api_key.strip()
    if not api_key:
        return []
    included_type = "hospital"
    normalized_category = category.strip().lower()
    if normalized_category.startswith("pharm"):
        included_type = "pharmacy"
    elif normalized_category.startswith("clinic"):
        included_type = "doctor"
    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": (
            "places.id,places.displayName,places.formattedAddress,places.location,places.nationalPhoneNumber,"
            "places.currentOpeningHours.openNow,places.rating,places.types"
        ),
    }
    body = {
        "includedTypes": [included_type],
        "maxResultCount": 10,
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": radius_km * 1000,
            }
        },
    }
    try:
        with httpx.Client(timeout=8.0) as client:
            response = client.post(
                "https://places.googleapis.com/v1/places:searchNearby",
                headers=headers,
                json=body,
            )
            response.raise_for_status()
        payload = response.json()
    except Exception:
        return []

    results: list[dict[str, Any]] = []
    for place in payload.get("places", []):
        location = place.get("location", {})
        place_lat = _to_float(location.get("latitude"))
        place_lng = _to_float(location.get("longitude"))
        if place_lat is None or place_lng is None:
            continue
        results.append(
            {
                "id": str(place.get("id", "")),
                "name": str(place.get("displayName", {}).get("text", "")),
                "category": included_type,
                "address": str(place.get("formattedAddress", "")),
                "phone": (str(place.get("nationalPhoneNumber")) if place.get("nationalPhoneNumber") else None),
                "email": None,
                "booking_email": None,
                "accepts_email_booking": False,
                "services": [],
                "rating": place.get("rating"),
                "open_now": bool(place.get("currentOpeningHours", {}).get("openNow", False)),
                "open_24_hours": False,
                "emergency_capable": included_type == "hospital",
                "latitude": place_lat,
                "longitude": place_lng,
                "source": "google",
            }
        )
    return results


def list_healthcare_nearby(
    *,
    lat: float,
    lng: float,
    radius_km: float = 15.0,
    category: str = "all",
    urgency: str = "normal",
    open_now: bool = False,
) -> dict[str, Any]:
    selected_collection = _category_to_collection(category)
    collections = [selected_collection] if selected_collection else ["clinics", "hospitals", "pharmacies"]

    normalized_rows: list[dict[str, Any]] = []
    for collection_name in collections:
        rows = _fetch_firestore_healthcare_rows(collection_name)
        for row in rows:
            normalized = _normalize_row_for_nearby(row, collection_name)
            if normalized and normalized["name"]:
                normalized_rows.append(normalized)

    # Drop synthetic suburb/number clones (e.g. "Unjani Clinic Durban Morningside 14").
    # The canonical "Unjani Clinic Durban" is kept by the same predicate.
    normalized_rows = [
        row for row in normalized_rows if not looks_like_synthetic_name_clone(row.get("name", ""))
    ]

    # Collapse same-phone clusters down to a single keeper. Real branches almost never share
    # the exact same listed phone, so a same-phone cluster is overwhelmingly a duplicate listing.
    phone_clusters = cluster_by_normalized_phone(normalized_rows)
    if phone_clusters:
        ids_to_drop: set[str] = set()
        for cluster in phone_clusters.values():
            keeper = pick_cluster_keeper(cluster, same_phone=True)
            keeper_id = str(keeper.get("id", ""))
            for member in cluster:
                member_id = str(member.get("id", ""))
                if member_id and member_id != keeper_id:
                    ids_to_drop.add(member_id)
        if ids_to_drop:
            normalized_rows = [row for row in normalized_rows if str(row.get("id", "")) not in ids_to_drop]

    for row in normalized_rows:
        row["distance_km"] = _haversine_km(lat, lng, row["latitude"], row["longitude"])
        row["eta_minutes"] = _estimate_eta_minutes(row["distance_km"])

    filtered = [row for row in normalized_rows if row["distance_km"] <= radius_km]
    if open_now:
        filtered = [row for row in filtered if row["open_now"]]

    for row in filtered:
        row["score"] = _compute_score(row, urgency=urgency.strip().lower(), radius_km=radius_km)

    filtered.sort(
        key=lambda row: (
            0 if urgency.strip().lower() in {"urgent", "emergency"} and row["emergency_capable"] else 1,
            -row["score"],
            row["distance_km"],
        )
    )
    results = filtered[:25]

    google_rows = _enrich_with_google_places(lat=lat, lng=lng, radius_km=radius_km, category=category)
    if google_rows:
        firestore_names = {row["name"].strip().lower() for row in results}
        for row in google_rows:
            if row["name"].strip().lower() in firestore_names:
                continue
            row["distance_km"] = _haversine_km(lat, lng, row["latitude"], row["longitude"])
            if row["distance_km"] > radius_km:
                continue
            row["eta_minutes"] = _estimate_eta_minutes(row["distance_km"])
            if open_now and not row["open_now"]:
                continue
            row["score"] = _compute_score(row, urgency=urgency.strip().lower(), radius_km=radius_km)
            results.append(row)
        results.sort(key=lambda row: (-row["score"], row["distance_km"]))
        results = results[:25]

    # Defence-in-depth: collapse anything sharing coordinates+phone or coordinates+address into one
    # entry. Catches Google overlap with Firestore even when the names differ slightly.
    fingerprint_seen: dict[str, dict[str, Any]] = {}
    deduped: list[dict[str, Any]] = []
    for row in results:
        coord_key = f"{round(float(row['latitude']), 5)},{round(float(row['longitude']), 5)}"
        phone_digits = normalize_sa_phone_digits(row.get("phone"))
        address_key = str(row.get("address") or "").strip().lower()
        fingerprints = []
        if phone_digits:
            fingerprints.append(f"phone:{phone_digits}@{coord_key}")
        if address_key:
            fingerprints.append(f"addr:{address_key}@{coord_key}")
        if not fingerprints:
            fingerprints.append(f"coord:{coord_key}|{row.get('name', '').strip().lower()}")
        if any(fp in fingerprint_seen for fp in fingerprints):
            continue
        for fp in fingerprints:
            fingerprint_seen[fp] = row
        deduped.append(row)
    results = deduped

    source = "hybrid" if google_rows and results else ("google" if google_rows else "firestore")
    response_items = [
        {
            "id": row["id"],
            "name": row["name"],
            "category": row["category"],
            "distance_km": round(float(row["distance_km"]), 2),
            "eta_minutes": int(row["eta_minutes"]),
            "open_now": bool(row["open_now"]),
            "emergency_capable": bool(row["emergency_capable"]),
            "phone": row["phone"],
            "email": row.get("email"),
            "booking_email": row.get("booking_email"),
            "accepts_email_booking": bool(row.get("accepts_email_booking", False)),
            "address": row["address"],
            "services": row["services"],
            "score": int(row["score"]),
            "source": row["source"],
            "latitude": float(row["latitude"]),
            "longitude": float(row["longitude"]),
        }
        for row in results
    ]
    return {"source": source, "results": response_items}


def list_appointments(user_id: str) -> list[dict]:
    store = FirestoreStore()
    return store.query_eq(store.appointments, "user_id", user_id, order_by="created_at", desc=True)


def create_appointment(user_id: str, clinic: dict, payload: dict) -> dict:
    store = FirestoreStore()
    now = now_utc()
    return store.add(
        store.appointments,
        {
            "user_id": user_id,
            "clinic_id": clinic["id"],
            "clinic_name": clinic.get("name", ""),
            "clinic_email": clinic.get("email"),
            "preferred_date": payload["preferred_date"].strip(),
            "preferred_time": payload["preferred_time"].strip(),
            "reason": payload["reason"].strip(),
            "status": "pending",
            "created_at": now,
            "updated_at": now,
        },
    )


def update_appointment_status(appointment_id: str, status: str) -> dict | None:
    store = FirestoreStore()
    row = store.get(store.appointments, appointment_id)
    if not row:
        return None
    row["status"] = status
    row["updated_at"] = now_utc()
    return store.set(store.appointments, appointment_id, row)


def list_appointment_requests(user_id: str) -> list[dict]:
    store = FirestoreStore()
    return store.query_eq(
        store.appointment_requests,
        "user_id",
        user_id,
        order_by="created_at",
        desc=True,
    )


def get_appointment_request(request_id: str) -> dict | None:
    store = FirestoreStore()
    return store.get(store.appointment_requests, request_id)


def find_appointment_request_by_token(token: str) -> dict | None:
    store = FirestoreStore()
    rows = store.query_eq(store.appointment_requests, "response_token", token, limit=1)
    return rows[0] if rows else None


def _stringify_enum_value(value: Any) -> str:
    if hasattr(value, "value"):
        return str(value.value)
    return str(value)


def create_appointment_request(
    user_id: str,
    *,
    facility: dict,
    payload: dict,
    user_name: str | None,
    reference_number: str,
    response_token: str,
) -> dict:
    store = FirestoreStore()
    now = now_utc()
    facility_email = (
        str(facility.get("booking_email") or facility.get("email") or "").strip() or None
    )
    raw_urgency = payload.get("urgency") or "routine"
    row = {
        "user_id": user_id,
        "facility_id": facility["id"],
        "facility_collection": str(facility.get("facility_collection") or "clinics"),
        "facility_name": str(facility.get("name", "")),
        "facility_email": facility_email,
        "user_email": str(payload["user_email"]).strip(),
        "user_name": (user_name or "").strip() or None,
        "phone": (str(payload.get("phone") or "").strip() or None),
        "preferred_date": str(payload["preferred_date"]).strip(),
        "preferred_time": str(payload["preferred_time"]).strip(),
        "reason": str(payload["reason"]).strip(),
        "urgency": _stringify_enum_value(raw_urgency),
        "notes": (str(payload.get("notes") or "").strip() or None),
        "symptom_check_id": (str(payload.get("symptom_check_id") or "").strip() or None),
        "reference_number": reference_number,
        "response_token": response_token,
        "status": "pending_facility_response",
        "status_reason": None,
        "responded_at": None,
        "created_at": now,
        "updated_at": now,
    }
    return store.add(store.appointment_requests, row)


def update_appointment_request(request_id: str, fields: dict) -> dict | None:
    store = FirestoreStore()
    row = store.get(store.appointment_requests, request_id)
    if not row:
        return None
    fields = dict(fields)
    fields["updated_at"] = now_utc()
    return store.set(store.appointment_requests, request_id, fields)


def list_medications(user_id: str) -> list[dict]:
    store = FirestoreStore()
    return store.query_eq(store.medications, "user_id", user_id, order_by="created_at", desc=True)


def create_medication(user_id: str, payload: dict) -> dict:
    store = FirestoreStore()
    now = now_utc()
    return store.add(
        store.medications,
        {"user_id": user_id, **payload, "created_at": now, "updated_at": now},
    )


def update_medication(medication_id: str, payload: dict) -> dict | None:
    store = FirestoreStore()
    row = store.get(store.medications, medication_id)
    if not row:
        return None
    row.update(payload)
    row["updated_at"] = now_utc()
    return store.set(store.medications, medication_id, row)


def delete_medication(medication_id: str) -> bool:
    store = FirestoreStore()
    row = store.get(store.medications, medication_id)
    if not row:
        return False
    logs = store.query_eq(store.medication_logs, "medication_id", medication_id)
    for item in logs:
        store.delete(store.medication_logs, item["id"])
    store.delete(store.medications, medication_id)
    return True


def add_medication_log(user_id: str, medication_id: str, action: str) -> dict:
    store = FirestoreStore()
    today = date.today().isoformat()
    existing = [
        x
        for x in store.query_eq(store.medication_logs, "medication_id", medication_id)
        if x.get("user_id") == user_id and x.get("date") == today
    ]
    now = now_utc()
    if existing:
        row = existing[0]
        row["action"] = action
        row["updated_at"] = now
        return store.set(store.medication_logs, row["id"], row)
    return store.add(
        store.medication_logs,
        {
            "medication_id": medication_id,
            "user_id": user_id,
            "date": today,
            "action": action,
            "created_at": now,
            "updated_at": now,
        },
    )


def medication_streak_days(user_id: str, medication_id: str) -> int:
    store = FirestoreStore()
    logs = [
        x
        for x in store.query_eq(store.medication_logs, "medication_id", medication_id)
        if x.get("user_id") == user_id and x.get("action") == "TAKEN"
    ]
    taken_dates = {str(item.get("date")) for item in logs}
    streak = 0
    cursor = date.today()
    while cursor.isoformat() in taken_dates:
        streak += 1
        cursor = date.fromordinal(cursor.toordinal() - 1)
    return streak


def append_chat(user_id: str, role: str, content: str, symptom_check_id: str | None = None) -> dict:
    store = FirestoreStore()
    return store.add(
        store.chat,
        {
            "user_id": user_id,
            "role": role,
            "content": content,
            "symptom_check_id": symptom_check_id,
            "created_at": now_utc(),
        },
    )


def chat_history(user_id: str) -> list[dict]:
    store = FirestoreStore()
    return store.query_eq(store.chat, "user_id", user_id, order_by="created_at", desc=False, limit=200)


def clear_chat(user_id: str) -> None:
    store = FirestoreStore()
    rows = store.query_eq(store.chat, "user_id", user_id)
    for row in rows:
        store.delete(store.chat, row["id"])


def admin_counts() -> dict:
    store = FirestoreStore()
    users = store.query_all(store.users)
    clinics = store.query_all(store.clinics)
    tips = store.query_all(store.tips)
    appointments = store.query_all(store.appointments)
    pending = [a for a in appointments if str(a.get("status", "")).lower() == "pending"]
    recent = sorted(appointments, key=lambda x: x.get("created_at", now_utc()), reverse=True)[:5]
    return {
        "total_users": len(users),
        "total_clinics": len(clinics),
        "total_tips": len(tips),
        "total_appointments": len(appointments),
        "pending_appointments": len(pending),
        "recent_appointments": recent,
    }
