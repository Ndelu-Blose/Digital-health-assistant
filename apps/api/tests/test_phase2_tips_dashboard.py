from uuid import uuid4

from app.db.session import SessionLocal
from app.models.health_tip import HealthTip

DISCLAIMER = "This app provides general health guidance only and does not replace professional medical advice."


def register_and_login(client, email="phase2@example.com"):
    client.post(
        "/auth/register",
        json={"name": "Phase Two User", "email": email, "password": "StrongPass123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def seed_tip(title: str, category: str, featured: bool):
    db = SessionLocal()
    try:
        db.add(
            HealthTip(
                id=str(uuid4()),
                title=title,
                content=f"{title} content",
                category=category,
                language="English",
                featured=featured,
            )
        )
        db.commit()
    finally:
        db.close()


def test_get_tips_returns_library(client):
    seed_tip("Daily walk", "Exercise", False)
    seed_tip("Healthy snack", "Nutrition", False)

    response = client.get("/tips")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 2
    assert {"Daily walk", "Healthy snack"}.issubset({tip["title"] for tip in data})


def test_get_tips_can_filter_by_category(client):
    seed_tip("Meditation", "Mental wellness", False)
    seed_tip("Protein meal", "Nutrition", False)

    response = client.get("/tips", params={"category": "Nutrition"})
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert all(tip["category"] == "Nutrition" for tip in data)


def test_get_daily_tip_prefers_featured(client):
    seed_tip("Fallback tip", "Preventive care", False)
    seed_tip("Featured hydration", "Preventive care", True)

    response = client.get("/tips/daily")
    assert response.status_code == 200
    data = response.json()
    assert data["tip"]["featured"] is True
    assert data["tip"]["title"] == "Featured hydration"


def test_get_daily_tip_has_fallback_when_empty(client):
    response = client.get("/tips/daily")
    assert response.status_code == 200
    data = response.json()
    assert data["tip"]["title"] == "Stay hydrated"


def test_dashboard_returns_quick_actions_and_daily_tip(client):
    seed_tip("Featured daily", "Preventive care", True)
    headers = register_and_login(client)

    response = client.get("/dashboard", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["daily_tip"] == "Featured daily content"
    assert len(data["quick_actions"]) == 6
    assert any(action["target"] == "HealthTips" for action in data["quick_actions"])
    assert data["disclaimer"] == DISCLAIMER
