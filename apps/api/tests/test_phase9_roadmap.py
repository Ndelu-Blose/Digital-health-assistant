from app.services.firestore_store import FirestoreStore, now_utc


def register_and_login(client, email="phase9@example.com"):
    client.post(
        "/auth/register",
        json={"name": "Phase Nine User", "email": email, "password": "StrongPass123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def seed_clinic() -> str:
    store = FirestoreStore()
    row = store.add(
        store.clinics,
        {
            "name": "Test Clinic",
            "type": "Clinic",
            "city": "Durban",
            "address": "1 Main Road",
            "phone": "000",
            "services": "General",
            "hours": "08:00-16:00",
            "created_at": now_utc(),
            "updated_at": now_utc(),
        },
    )
    return row["id"]


def make_admin(client, email: str):
    store = FirestoreStore()
    users = store.query_eq(store.users, "email", email, limit=1)
    users[0]["role"] = "admin"
    users[0]["updated_at"] = now_utc()
    store.set(store.users, users[0]["id"], users[0], merge=False)


def test_profile_onboarding_timeline_and_dashboard(client):
    headers = register_and_login(client)

    profile = client.get("/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["onboarding"]["completed"] is False

    patch = client.patch(
        "/profile",
        headers=headers,
        json={"goals": ["Sleep better"], "allergies": ["Penicillin"]},
    )
    assert patch.status_code == 200
    assert "Sleep better" in patch.json()["profile_summary"]

    onboarding = client.patch(
        "/profile/onboarding",
        headers=headers,
        json={"step_key": "goals", "completed": True, "skipped": False},
    )
    assert onboarding.status_code == 200
    assert "goals" in onboarding.json()["onboarding"]["completed_steps"]

    symptom = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Headache"], "duration": "today", "severity": "mild"},
    )
    assert symptom.status_code == 200

    chat = client.post("/chat/message", headers=headers, json={"message": "I have a mild headache"})
    assert chat.status_code == 200
    assert "recommendation" in chat.json()
    assert "actions" in chat.json()

    timeline = client.get("/timeline", headers=headers)
    assert timeline.status_code == 200
    assert timeline.json()["total"] >= 3

    dashboard = client.get("/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["profile_summary"]
    assert dashboard.json()["care_plan_score"] is not None
    assert dashboard.json()["adaptive_cards"]


def test_triage_recurrence_and_medication_gamification(client):
    headers = register_and_login(client, email="phase9b@example.com")
    clinic_id = seed_clinic()
    store = FirestoreStore()
    user = store.query_eq(store.users, "email", "phase9b@example.com", limit=1)[0]

    med = client.post(
        "/medications",
        headers=headers,
        json={"medicine_name": "Amoxicillin", "dosage": "1 tablet", "time": "09:00", "frequency": "daily", "active": True},
    )
    assert med.status_code == 201
    medication_id = med.json()["id"]

    for _ in range(2):
        client.patch(f"/medications/{medication_id}/skipped", headers=headers)

    # Create two historical matching checks for recurrence.
    for _ in range(2):
        store.add(
            store.symptoms,
            {
                "user_id": user["id"],
                "symptoms": ["headache", "fatigue"],
                "duration": "today",
                "severity": "severe",
                "result_level": "CONSULT",
                "possible_explanation": "history",
                "recommended_next_steps": "history",
                "created_at": now_utc(),
            },
        )

    check = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["headache", "fatigue"], "duration": "today", "severity": "severe"},
    )
    assert check.status_code == 200
    assert check.json()["urgency_level"] in {"same_day_clinic", "emergency"}

    weekly = client.get("/medications/adherence/weekly", headers=headers)
    assert weekly.status_code == 200
    assert "streak_recovery_available" in weekly.json()

    appointment = client.post(
        "/appointments",
        headers=headers,
        json={
            "clinic_id": clinic_id,
            "preferred_date": "2099-12-31",
            "preferred_time": "10:00:00",
            "reason": "Recurring headache",
        },
    )
    assert appointment.status_code == 201


def test_admin_product_metrics(client):
    headers = register_and_login(client, email="adminphase9@example.com")
    make_admin(client, "adminphase9@example.com")

    # generate at least one event
    client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Cough"], "duration": "today", "severity": "moderate"},
    )
    metrics = client.get("/metrics/product", headers=headers)
    assert metrics.status_code == 200
    payload = metrics.json()
    assert "event_counts" in payload
    assert payload["total_events"] >= 1
