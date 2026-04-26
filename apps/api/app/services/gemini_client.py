from typing import Literal

import httpx

GeminiRole = Literal["user", "model"]


class GeminiError(Exception):
    pass


def generate_chat_reply(
    *,
    api_key: str,
    model: str,
    system_instruction: str,
    contents: list[tuple[GeminiRole, str]],
) -> str:
    if not api_key.strip():
        raise GeminiError("Missing API key")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload: dict = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": role, "parts": [{"text": text}]} for role, text in contents],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 1024},
    }

    try:
        response = httpx.post(
            url,
            params={"key": api_key},
            json=payload,
            timeout=httpx.Timeout(60.0),
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise GeminiError(str(exc)) from exc

    try:
        data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise GeminiError("Empty candidates")
        parts = candidates[0].get("content", {}).get("parts") or []
        if not parts or "text" not in parts[0]:
            raise GeminiError("Missing text in response")
        text = parts[0]["text"].strip()
        if not text:
            raise GeminiError("Empty model text")
        return text
    except (KeyError, IndexError, TypeError) as exc:
        raise GeminiError("Invalid response shape") from exc
