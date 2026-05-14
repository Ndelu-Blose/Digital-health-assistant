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
    assert data["urgency_level"] == "emergency"
    assert data["id"]
    assert isinstance(data.get("next_steps"), list)
    assert data.get("app_actions")


def test_symptom_mild_headache_self_care(client):
    headers = register_and_login(client, email="phase3self@example.com")
    response = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Headache"], "duration": "today", "severity": "mild"},
    )
    assert response.status_code == 200
    assert response.json()["urgency_level"] == "self_care"


def test_symptom_mild_cold_pharmacy(client):
    headers = register_and_login(client, email="phase3pharm@example.com")
    response = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Cough", "Runny or stuffy nose"], "duration": "today", "severity": "mild"},
    )
    assert response.status_code == 200
    assert response.json()["urgency_level"] == "pharmacy"


def test_symptom_red_flag_confusion_emergency(client):
    headers = register_and_login(client, email="phase3red@example.com")
    response = client.post(
        "/symptoms/check",
        headers=headers,
        json={
            "symptoms": ["Headache"],
            "duration": "today",
            "severity": "mild",
            "red_flags": {"confusion_new": True},
            "risk_context": {"age_band": "age_5_64", "pregnant": False, "higher_risk_conditions": False},
        },
    )
    assert response.status_code == 200
    assert response.json()["urgency_level"] == "emergency"


def test_symptom_moderate_prolonged_routine_clinic(client):
    headers = register_and_login(client, email="phase3routine@example.com")
    response = client.post(
        "/symptoms/check",
        headers=headers,
        json={"symptoms": ["Body pain"], "duration": "1_week_plus", "severity": "moderate"},
    )
    assert response.status_code == 200
    assert response.json()["urgency_level"] == "routine_clinic"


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
