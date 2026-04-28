from uuid import uuid4

from app.db.session import SessionLocal
from app.models.clinic import Clinic
from app.models.user import User, UserRole


def register_and_login(client, email: str):
    client.post("/auth/register", json={"name": "Admin Test", "email": email, "password": "StrongPass123!"})
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_admin(email: str):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        user.role = UserRole.ADMIN
        db.add(user)
        db.commit()
    finally:
        db.close()


def test_admin_can_access_dashboard(client):
    email = "admin-dashboard@example.com"
    headers = register_and_login(client, email)
    make_admin(email)
    response = client.get("/admin/dashboard", headers=headers)
    assert response.status_code == 200
    assert "total_users" in response.json()


def test_regular_user_blocked(client):
    headers = register_and_login(client, "regular@example.com")
    response = client.get("/admin/dashboard", headers=headers)
    assert response.status_code == 403


def test_admin_can_update_appointment_status(client):
    admin_email = "admin-appt@example.com"
    admin_headers = register_and_login(client, admin_email)
    make_admin(admin_email)
    user_headers = register_and_login(client, "user-appt@example.com")
    clinic_id = str(uuid4())
    db = SessionLocal()
    try:
        db.add(
            Clinic(
                id=clinic_id,
                name="Status Clinic",
                type="Clinic",
                province="Gauteng",
                city="Johannesburg",
                address="1 Main St",
                phone=None,
                email="status@clinic.test",
                latitude=None,
                longitude=None,
                services="Primary care",
                opening_hours="Mon-Fri",
            )
        )
        db.commit()
    finally:
        db.close()
    created = client.post(
        "/appointments",
        headers=user_headers,
        json={"clinic_id": clinic_id, "preferred_date": "2026-05-12", "preferred_time": "10:00", "reason": "Help"},
    )
    appointment_id = created.json()["id"]
    response = client.patch(
        f"/admin/appointments/{appointment_id}/status",
        headers=admin_headers,
        json={"status": "confirmed"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"


def test_admin_can_create_update_delete_clinic(client):
    email = "admin-clinic@example.com"
    headers = register_and_login(client, email)
    make_admin(email)
    created = client.post(
        "/admin/clinics",
        headers=headers,
        json={
            "name": "Admin Clinic",
            "type": "Clinic",
            "province": "Gauteng",
            "city": "Pretoria",
            "address": "2 Main St",
            "phone": None,
            "email": None,
            "latitude": None,
            "longitude": None,
            "services": "General care",
            "opening_hours": "Mon-Fri",
        },
    )
    assert created.status_code == 200
    clinic_id = created.json()["id"]
    updated = client.patch(f"/admin/clinics/{clinic_id}", headers=headers, json={"city": "Johannesburg"})
    assert updated.status_code == 200
    deleted = client.delete(f"/admin/clinics/{clinic_id}", headers=headers)
    assert deleted.status_code == 200


def test_admin_can_create_update_delete_health_tip(client):
    email = "admin-tip@example.com"
    headers = register_and_login(client, email)
    make_admin(email)
    created = client.post(
        "/admin/tips",
        headers=headers,
        json={
            "title": "New tip",
            "content": "Tip content",
            "category": "Preventive care",
            "language": "English",
            "featured": False,
        },
    )
    assert created.status_code == 200
    tip_id = created.json()["id"]
    updated = client.patch(f"/admin/tips/{tip_id}", headers=headers, json={"featured": True})
    assert updated.status_code == 200
    deleted = client.delete(f"/admin/tips/{tip_id}", headers=headers)
    assert deleted.status_code == 200
