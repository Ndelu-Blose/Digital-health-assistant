def register_user(client, email="user@example.com", password="StrongPass123!"):
    return client.post(
        "/auth/register",
        json={"name": "Test User", "email": email, "password": password},
    )


def login_user(client, email="user@example.com", password="StrongPass123!"):
    return client.post("/auth/login", json={"email": email, "password": password})


def auth_header(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_health_auth_and_dashboard(client):
    assert client.get("/health").status_code == 200
    register = register_user(client)
    assert register.status_code == 201
    token = register.json()["access_token"]

    me = client.get("/auth/me", headers=auth_header(token))
    assert me.status_code == 200
    assert me.json()["email"] == "user@example.com"

    dashboard = client.get("/dashboard", headers=auth_header(token))
    assert dashboard.status_code == 200
    assert dashboard.json()["show_admin_shortcut"] is False


def test_login_and_logout(client):
    register_user(client, email="login@example.com")
    login = login_user(client, email="login@example.com")
    assert login.status_code == 200
    assert login.json()["access_token"]
    assert client.post("/auth/logout").status_code == 200
