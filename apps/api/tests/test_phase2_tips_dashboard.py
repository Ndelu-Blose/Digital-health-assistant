from app.services.firestore_store import FirestoreStore, now_utc


def register_and_login(client, email="phase2@example.com"):
    client.post(
        "/auth/register",
        json={"name": "Phase Two User", "email": email, "password": "StrongPass123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def seed_tip(title: str, category: str, featured: bool):
    store = FirestoreStore()
    store.add(
        store.tips,
        {
            "title": title,
            "content": f"{title} content",
            "category": category,
            "language": "English",
            "featured": featured,
            "created_at": now_utc(),
        },
    )


def test_tips_daily_and_dashboard(client):
    seed_tip("Fallback tip", "Preventive care", False)
    seed_tip("Featured hydration", "Preventive care", True)
    tips = client.get("/tips")
    assert tips.status_code == 200
    assert len(tips.json()) >= 2

    daily = client.get("/tips/daily")
    assert daily.status_code == 200
    assert daily.json()["tip"]["title"] == "Featured hydration"

    headers = register_and_login(client)
    dashboard = client.get("/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["quick_actions"]
