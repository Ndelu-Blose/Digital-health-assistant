def register_and_login(client, email="phase3@example.com"):
    client.post(
        "/auth/register",
        json={"name": "Phase Three User", "email": email, "password": "StrongPass123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_symptom_check_requires_auth(client):
    response = client.post(
        "/symptoms/check",
        json={"symptoms": ["Chest pain"], "duration": "today", "severity": "severe"},
    )
    assert response.status_code == 401


def test_symptom_history_requires_auth(client):
    response = client.get("/symptoms/history")
    assert response.status_code == 401


def test_symptom_check_emergency_rule(client):
    headers = register_and_login(client)
    response = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Chest pain"], "duration": "today", "severity": "severe"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["urgency_level"] == "EMERGENCY"
    assert data["id"]


def test_symptom_history_returns_user_entries(client):
    headers = register_and_login(client, email="history@example.com")
    client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Vomiting", "Dizziness"], "duration": "1-2 days", "severity": "moderate"},
    )
    client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Headache"], "duration": "today", "severity": "mild"},
    )

    response = client.get("/symptoms/history", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert all("result_level" in item for item in data)
