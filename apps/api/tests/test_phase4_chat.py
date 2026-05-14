from unittest.mock import patch

from app.core.chat_prompts import FALLBACK_ASSISTANT_MESSAGE
from app.services.gemini_client import GeminiError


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
    data = r.json()
    assert "reply" in data
    assert data.get("assistant_source") == "gemini"
    assert data.get("chat_error") is None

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
    assert data.get("assistant_source") == "fallback_unexpected"
    assert data.get("chat_error") is not None
    assert data["chat_error"]["code"] == "unexpected"


def test_chat_gemini_error_returns_chat_error_metadata(client):
    headers = register_and_login(client, email="chatgeminierr@example.com")
    err = GeminiError("upstream", code="timeout", http_status=None)
    with patch("app.services.chat_service.generate_chat_reply", side_effect=err):
        r = client.post("/chat/message", headers=headers, json={"message": "Hi"})
    assert r.status_code == 200
    d = r.json()
    assert d["used_fallback"] is True
    assert d["assistant_source"] == "fallback_gemini_error"
    assert d["chat_error"]["code"] == "timeout"
    assert "took too long" in d["chat_error"]["message"].lower()


def test_chat_validation_returns_structured_detail(client):
    headers = register_and_login(client, email="chatval@example.com")
    r = client.post("/chat/message", headers=headers, json={"message": " " * 5001})
    assert r.status_code == 422
