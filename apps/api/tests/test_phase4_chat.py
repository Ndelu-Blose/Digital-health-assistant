import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app.core.chat_prompts import FALLBACK_ASSISTANT_MESSAGE, HEALTH_ASSISTANT_SYSTEM_PROMPT
from app.db.session import SessionLocal
from app.models.symptom_check import SymptomCheck


def _gemini_on_settings():
    return SimpleNamespace(gemini_api_key="test-key", gemini_model="gemini-2.0-flash")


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


def test_system_prompt_contains_safety_wording():
    text = HEALTH_ASSISTANT_SYSTEM_PROMPT.lower()
    assert "not a doctor" in text or "doctor" in text
    assert "final diagnosis" in text or "diagnosis" in text
    assert "10177" in HEALTH_ASSISTANT_SYSTEM_PROMPT
    assert "prescrib" in text


def test_fallback_message_contains_safety_wording():
    low = FALLBACK_ASSISTANT_MESSAGE.lower()
    assert "10177" in FALLBACK_ASSISTANT_MESSAGE
    assert "healthcare professional" in low or "professional medical" in low


def test_post_chat_message_persists_history(client):
    headers = register_and_login(client)
    with patch("app.services.chat_service.settings", _gemini_on_settings()):
        with patch(
            "app.services.chat_service.generate_chat_reply",
            return_value="Thanks for sharing. Please consult a healthcare professional if symptoms persist.",
        ):
            r = client.post("/chat/message", headers=headers, json={"message": "I have a mild headache"})
    assert r.status_code == 200
    body = r.json()
    assert body["used_fallback"] is False
    assert "headache" not in body["reply"].lower() or "professional" in body["reply"].lower()

    hist = client.get("/chat/history", headers=headers)
    assert hist.status_code == 200
    messages = hist.json()
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "I have a mild headache"
    assert messages[1]["role"] == "assistant"


def test_chat_history_chronological_order(client):
    headers = register_and_login(client, email="chatchrono@example.com")
    with patch("app.services.chat_service.settings", _gemini_on_settings()):
        with patch("app.services.chat_service.generate_chat_reply", return_value="Reply one"):
            client.post("/chat/message", headers=headers, json={"message": "First"})
        with patch("app.services.chat_service.generate_chat_reply", return_value="Reply two"):
            client.post("/chat/message", headers=headers, json={"message": "Second"})
    hist = client.get("/chat/history", headers=headers).json()
    assert [m["content"] for m in hist if m["role"] == "user"] == ["First", "Second"]


def test_delete_chat_history_clears_messages(client):
    headers = register_and_login(client, email="chatclear@example.com")
    with patch("app.services.chat_service.settings", _gemini_on_settings()):
        with patch("app.services.chat_service.generate_chat_reply", return_value="OK"):
            client.post("/chat/message", headers=headers, json={"message": "Hi"})
    assert client.delete("/chat/history", headers=headers).status_code == 200
    assert client.delete("/chat/history", headers=headers).json()["deleted"] is True
    hist = client.get("/chat/history", headers=headers).json()
    assert hist == []


def test_chat_fallback_when_gemini_fails(client):
    headers = register_and_login(client, email="chatfallback@example.com")
    with patch("app.services.chat_service.settings", SimpleNamespace(gemini_api_key="", gemini_model="gemini-2.0-flash")):
        r = client.post("/chat/message", headers=headers, json={"message": "Hello"})
    assert r.status_code == 200
    data = r.json()
    assert data["used_fallback"] is True
    assert "10177" in data["reply"]
    assert "temporarily limited" in data["reply"].lower()


def test_chat_fallback_when_generate_raises(client):
    headers = register_and_login(client, email="chatraise@example.com")
    with patch("app.services.chat_service.settings", _gemini_on_settings()):
        with patch("app.services.chat_service.generate_chat_reply", side_effect=Exception("network")):
            r = client.post("/chat/message", headers=headers, json={"message": "Hello"})
    assert r.status_code == 200
    data = r.json()
    assert data["used_fallback"] is True
    assert data["reply"] == FALLBACK_ASSISTANT_MESSAGE


def test_symptom_check_id_wrong_returns_404(client):
    headers = register_and_login(client, email="chat404@example.com")
    r = client.post(
        "/chat/message",
        headers=headers,
        json={"message": "Discuss my check", "symptom_check_id": str(uuid4())},
    )
    assert r.status_code == 404


def test_symptom_check_id_loads_context(client):
    headers = register_and_login(client, email="chatctx@example.com")
    login_body = client.post("/auth/login", json={"email": "chatctx@example.com", "password": "StrongPass123!"}).json()
    user_id = login_body["user"]["id"]

    check_id = str(uuid4())
    db = SessionLocal()
    try:
        db.add(
            SymptomCheck(
                id=check_id,
                user_id=user_id,
                symptoms=json.dumps(["Fever"]),
                duration="today",
                severity="mild",
                result_level="SELF_CARE",
                possible_explanation="May be viral.",
                recommended_next_steps="Rest.",
            )
        )
        db.commit()
    finally:
        db.close()

    captured: dict = {}

    def capture_reply(*, api_key, model, system_instruction, contents):
        captured["system"] = system_instruction
        return "I see your symptom check context."

    with patch("app.services.chat_service.settings", _gemini_on_settings()):
        with patch("app.services.chat_service.generate_chat_reply", side_effect=capture_reply):
            r = client.post(
                "/chat/message",
                headers=headers,
                json={"message": "What should I do?", "symptom_check_id": check_id},
            )
    assert r.status_code == 200
    assert check_id in captured.get("system", "")
    assert "SELF_CARE" in captured["system"]
