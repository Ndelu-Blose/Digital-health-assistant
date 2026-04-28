from uuid import uuid4

from app.db.session import SessionLocal
from app.models.clinic import Clinic


def register_and_login(client, email: str):
    client.post("/auth/register", json={"name": "App User", "email": email, "password": "StrongPass123!"})
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def seed_clinic() -> str:
    db = SessionLocal()
    try:
        clinic = Clinic(
            id=str(uuid4()),
            name="Booking Clinic",
            type="Clinic",
            province="Gauteng",
            city="Johannesburg",
            address="1 Care Street",
            phone="+27 11 000 0000",
            email="booking@clinic.test",
            latitude=-26.0,
            longitude=28.0,
            services="General care",
            opening_hours="Mon-Fri 08:00-17:00",
        )
        db.add(clinic)
        db.commit()
        return clinic.id
    finally:
        db.close()


def test_create_appointment(client):
    headers = register_and_login(client, "appt-create@example.com")
    clinic_id = seed_clinic()
    response = client.post(
        "/appointments",
        headers=headers,
        json={
            "clinic_id": clinic_id,
            "preferred_date": "2026-05-01",
            "preferred_time": "10:00",
            "reason": "Follow-up consultation",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["clinic_id"] == clinic_id
    assert data["status"] in {"pending", "sent"}


def test_list_user_appointments(client):
    headers = register_and_login(client, "appt-list@example.com")
    clinic_id = seed_clinic()
    client.post(
        "/appointments",
        headers=headers,
        json={"clinic_id": clinic_id, "preferred_date": "2026-05-02", "preferred_time": "09:00", "reason": "Check-up"},
    )
    response = client.get("/appointments", headers=headers)
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_cancel_appointment(client):
    headers = register_and_login(client, "appt-cancel@example.com")
    clinic_id = seed_clinic()
    created = client.post(
        "/appointments",
        headers=headers,
        json={"clinic_id": clinic_id, "preferred_date": "2026-05-03", "preferred_time": "11:00", "reason": "Review"},
    )
    appointment_id = created.json()["id"]
    cancelled = client.patch(f"/appointments/{appointment_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


def test_cannot_access_another_users_appointments(client):
    user_a = register_and_login(client, "appt-a@example.com")
    user_b = register_and_login(client, "appt-b@example.com")
    clinic_id = seed_clinic()
    created = client.post(
        "/appointments",
        headers=user_a,
        json={"clinic_id": clinic_id, "preferred_date": "2026-05-05", "preferred_time": "13:00", "reason": "Review"},
    )
    appointment_id = created.json()["id"]
    response = client.patch(f"/appointments/{appointment_id}/cancel", headers=user_b)
    assert response.status_code == 404


def test_invalid_clinic_rejected(client):
    headers = register_and_login(client, "appt-invalid@example.com")
    response = client.post(
        "/appointments",
        headers=headers,
        json={"clinic_id": "missing", "preferred_date": "2026-05-10", "preferred_time": "14:00", "reason": "Help"},
    )
    assert response.status_code == 400
