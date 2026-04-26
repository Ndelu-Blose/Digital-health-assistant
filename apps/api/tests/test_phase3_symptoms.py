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
    assert "10177" in data["recommended_next_steps"]
    assert "you have" not in data["possible_explanation"].lower()


def test_symptom_check_consult_rule(client):
    headers = register_and_login(client, email="consult@example.com")
    response = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Fever"], "duration": "3-5 days", "severity": "moderate"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["urgency_level"] == "CONSULT"
    assert "consult a healthcare professional" in data["recommended_next_steps"].lower()


def test_symptom_check_self_care_rule(client):
    headers = register_and_login(client, email="selfcare@example.com")
    response = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Headache", "Fatigue"], "duration": "today", "severity": "mild"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["urgency_level"] == "SELF_CARE"
    assert "these symptoms may be associated with" in data["possible_explanation"].lower()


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
