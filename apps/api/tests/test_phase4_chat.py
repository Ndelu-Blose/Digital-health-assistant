from unittest.mock import patch

from app.core.chat_prompts import FALLBACK_ASSISTANT_MESSAGE


def register_and_login(client, email="chatuser@example.com"):
    client.post(
        "/auth/register",
        json={"name": "Chat User", "email": email, "password": "StrongPass123!"},
    )
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_chat_endpoints_require_auth(client):
    assert client.post("/chat/message", json={"message": "Hello"}).status_code == 401
    assert client.get("/chat/history").status_code == 401
    assert client.delete("/chat/history").status_code == 401


def test_chat_message_and_history(client):
    headers = register_and_login(client)
    with patch("app.services.chat_service.generate_chat_reply", return_value="Please monitor symptoms."):
        r = client.post("/chat/message", headers=headers, json={"message": "I have a mild headache"})
    assert r.status_code == 200
    assert "reply" in r.json()

    hist = client.get("/chat/history", headers=headers)
    assert hist.status_code == 200
    messages = hist.json()
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "I have a mild headache"
    assert messages[1]["role"] == "assistant"


def test_delete_chat_history_clears_messages(client):
    headers = register_and_login(client, email="chatclear@example.com")
    with patch("app.services.chat_service.generate_chat_reply", return_value="OK"):
        client.post("/chat/message", headers=headers, json={"message": "Hi"})
    assert client.delete("/chat/history", headers=headers).status_code == 200
    assert client.delete("/chat/history", headers=headers).json()["deleted"] is True
    hist = client.get("/chat/history", headers=headers).json()
    assert hist == []


def test_chat_fallback_when_generate_raises(client):
    headers = register_and_login(client, email="chatfallback@example.com")
    with patch("app.services.chat_service.generate_chat_reply", side_effect=Exception("network")):
        r = client.post("/chat/message", headers=headers, json={"message": "Hello"})
    assert r.status_code == 200
    data = r.json()
    assert data["used_fallback"] is True
    assert data["reply"] == FALLBACK_ASSISTANT_MESSAGE
