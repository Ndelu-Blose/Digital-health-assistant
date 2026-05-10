from __future__ import annotations

import json
from datetime import date
from uuid import uuid4

from app.schemas.symptoms import SymptomCheckRequest, UrgencyLevel
from app.services.firestore_store import FirestoreStore, now_utc
from app.services.symptoms_service import evaluate_symptoms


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
    level, explanation, next_steps = evaluate_symptoms(
        payload,
        recurrence_count=recurrence_count,
        recent_skipped_meds=recent_skipped_meds,
    )
    created_at = now_utc()
    row = {
        "user_id": user_id,
        "symptoms": payload.symptoms,
        "duration": payload.duration,
        "severity": payload.severity,
        "result_level": level.value,
        "possible_explanation": explanation,
        "recommended_next_steps": next_steps,
        "created_at": created_at,
    }
    return store.add(store.symptoms, row)


def symptom_history(user_id: str) -> list[dict]:
    store = FirestoreStore()
    rows = store.query_eq(store.symptoms, "user_id", user_id, order_by="created_at", desc=True)
    return rows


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
                    str(r.get("services", "")),
                ]
            ).lower()
        ]
    if city:
        rows = [r for r in rows if str(r.get("city", "")).lower() == city.strip().lower()]
    if clinic_type:
        rows = [r for r in rows if str(r.get("type", "")).lower() == clinic_type.strip().lower()]
    return rows


def get_clinic(clinic_id: str) -> dict | None:
    store = FirestoreStore()
    return store.get(store.clinics, clinic_id)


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
