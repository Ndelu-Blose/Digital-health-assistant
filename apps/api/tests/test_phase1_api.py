from uuid import uuid4

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.session import SessionLocal
from app.models.user import User, UserRole


def register_user(client, email="user@example.com", password="StrongPass123!"):
    return client.post(
        "/auth/register",
        json={"name": "Test User", "email": email, "password": password},
    )


def login_user(client, email="user@example.com", password="StrongPass123!"):
    return client.post("/auth/login", json={"email": email, "password": password})


def auth_header(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_register_success(client):
    response = register_user(client)
    assert response.status_code == 201
    body = response.json()
    assert "access_token" in body
    assert body["expires_in_days"] == settings.jwt_access_token_expire_days
    assert body["user"]["role"] == "user"


def test_register_duplicate_email_fails(client):
    register_user(client)
    response = register_user(client)
    assert response.status_code == 400


def test_login_success(client):
    register_user(client)
    response = login_user(client)
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_invalid_credentials(client):
    register_user(client)
    response = login_user(client, password="wrong-password")
    assert response.status_code == 401


def test_auth_me_requires_auth(client):
    response = client.get("/auth/me")
    assert response.status_code == 401


def test_auth_me_with_token(client):
    register_response = register_user(client)
    token = register_response.json()["access_token"]
    response = client.get("/auth/me", headers=auth_header(token))
    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"


def test_dashboard_requires_auth(client):
    response = client.get("/dashboard")
    assert response.status_code == 401


def test_dashboard_regular_user_no_admin_shortcut(client):
    register_response = register_user(client)
    token = register_response.json()["access_token"]
    response = client.get("/dashboard", headers=auth_header(token))
    assert response.status_code == 200
    data = response.json()
    assert data["show_admin_shortcut"] is False
    assert len(data["quick_actions"]) == 6
    assert (
        data["disclaimer"]
        == "This app provides general health guidance only and does not replace professional medical advice."
    )


def test_logout_endpoint(client):
    response = client.post("/auth/logout")
    assert response.status_code == 200
    assert response.json()["message"] == "Logged out"


def test_admin_user_sees_admin_shortcut(client):
    db = SessionLocal()
    try:
        admin = User(
            id=str(uuid4()),
            name="Admin",
            email="admin@example.com",
            password_hash=get_password_hash("StrongPass123!"),
            role=UserRole.ADMIN,
        )
        db.add(admin)
        db.commit()
    finally:
        db.close()

    login_response = login_user(client, email="admin@example.com", password="StrongPass123!")
    token = login_response.json()["access_token"]
    response = client.get("/dashboard", headers=auth_header(token))
    assert response.status_code == 200
    assert response.json()["show_admin_shortcut"] is True
