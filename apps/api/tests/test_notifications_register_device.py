def register_and_login(client, email="notif@example.com"):
    client.post(
        "/auth/register",
        json={"name": "Notif User", "email": email, "password": "StrongPass123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_register_device_requires_auth(client):
    response = client.post(
        "/notifications/register-device",
        json={"token": "ExponentPushToken[xxxxxxxxxxxxxxxxxxxxxx]"},
    )
    assert response.status_code == 401


def test_register_device_stores_token(client):
    headers = register_and_login(client)
    token_value = "ExponentPushToken[test-token-phase-notifications]"
    response = client.post(
        "/notifications/register-device",
        headers=headers,
        json={"token": token_value, "platform": "android"},
    )
    assert response.status_code == 200
    assert response.json()["ok"] is True

    response2 = client.post(
        "/notifications/register-device",
        headers=headers,
        json={"token": token_value},
    )
    assert response2.status_code == 200
