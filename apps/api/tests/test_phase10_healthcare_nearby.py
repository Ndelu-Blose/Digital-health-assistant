from app.services.firestore_store import FirestoreStore, now_utc


def _seed_healthcare_record(
    collection_name: str,
    doc_id: str,
    *,
    name: str,
    category: str,
    latitude: float,
    longitude: float,
    open_24_hours: bool,
    emergency_capable: bool,
    rating: float,
):
    store = FirestoreStore()
    collection = {
        "clinics": store.clinics,
        "hospitals": store.hospitals,
        "pharmacies": store.pharmacies,
    }[collection_name]
    # Derive a unique phone per seeded doc so the production-level dedupe (which collapses rows
    # that share a phone) does not treat unrelated test facilities as the same branch listing.
    phone_suffix = f"{abs(hash(doc_id)) % 10000:04d}"
    store.add(
        collection,
        {
            "name": name,
            "category": category,
            "type": category,
            "active": True,
            "province": "KwaZulu-Natal",
            "city": "Durban",
            "address": f"Demo Address {doc_id}",
            "phone": f"+2731000{phone_suffix}",
            "services": ["Emergency", "ICU"] if emergency_capable else ["Primary Healthcare"],
            "opening_hours": "24 hours" if open_24_hours else "Mon-Fri 08:00-16:00",
            "open_24_hours": open_24_hours,
            "emergency_capable": emergency_capable,
            "rating": rating,
            "latitude": latitude,
            "longitude": longitude,
            "created_at": now_utc(),
            "updated_at": now_utc(),
        },
        doc_id=doc_id,
    )


def test_healthcare_nearby_returns_ranked_results(client):
    _seed_healthcare_record(
        "hospitals",
        "hosp-1",
        name="Durban Emergency Hospital",
        category="hospital",
        latitude=-29.8585,
        longitude=31.0219,
        open_24_hours=True,
        emergency_capable=True,
        rating=4.2,
    )
    _seed_healthcare_record(
        "clinics",
        "clinic-1",
        name="Durban Day Clinic",
        category="clinic",
        latitude=-29.86,
        longitude=31.025,
        open_24_hours=False,
        emergency_capable=False,
        rating=4.8,
    )
    response = client.get(
        "/healthcare/nearby",
        params={"lat": -29.8587, "lng": 31.0218, "radius_km": 15, "urgency": "urgent"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] in {"firestore", "hybrid"}
    assert len(payload["results"]) >= 2
    first = payload["results"][0]
    assert "distance_km" in first
    assert "eta_minutes" in first
    assert "score" in first
    assert first["name"] == "Durban Emergency Hospital"


def test_healthcare_nearby_honors_open_now_filter(client):
    _seed_healthcare_record(
        "pharmacies",
        "pharm-open",
        name="Open Pharmacy",
        category="pharmacy",
        latitude=-29.8587,
        longitude=31.0222,
        open_24_hours=True,
        emergency_capable=False,
        rating=4.0,
    )
    _seed_healthcare_record(
        "pharmacies",
        "pharm-closed",
        name="Closed Pharmacy",
        category="pharmacy",
        latitude=-29.8587,
        longitude=31.0232,
        open_24_hours=False,
        emergency_capable=False,
        rating=4.9,
    )
    response = client.get(
        "/healthcare/nearby",
        params={
            "lat": -29.8587,
            "lng": 31.0218,
            "radius_km": 10,
            "category": "pharmacy",
            "open_now": "true",
        },
    )
    assert response.status_code == 200
    rows = response.json()["results"]
    assert len(rows) >= 1
    assert all(row["open_now"] is True for row in rows)
    assert "Open Pharmacy" in {row["name"] for row in rows}
