import logging
from typing import Literal

import httpx

GeminiRole = Literal["user", "model"]

logger = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiError(Exception):
    """Raised when the Gemini REST call fails or returns an unusable payload."""

    def __init__(self, message: str, *, code: str = "unknown", http_status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def normalize_model_name(raw: str) -> str:
    """Accept both `gemini-2.0-flash` and `models/gemini-2.0-flash` and return the short id.

    The Gemini REST URL is `…/v1beta/models/{model}:generateContent`. If the caller already
    prefixed `models/`, we strip it so we never construct `…/models/models/gemini-2.0-flash`.
    Empty/whitespace input falls back to `gemini-2.0-flash` to avoid building a malformed URL.
    """
    value = (raw or "").strip()
    if not value:
        return "gemini-2.0-flash"
    if value.startswith("models/"):
        value = value[len("models/") :].strip()
    return value or "gemini-2.0-flash"


def build_generate_content_url(model: str) -> str:
    return f"{GEMINI_API_BASE}/models/{normalize_model_name(model)}:generateContent"


def _truncate_for_log(text: str, limit: int = 1200) -> str:
    if not text:
        return ""
    flat = text.replace("\n", " ").replace("\r", " ")
    if len(flat) <= limit:
        return flat
    return f"{flat[:limit]}…(+{len(flat) - limit} chars)"


def generate_chat_reply(
    *,
    api_key: str,
    model: str,
    system_instruction: str,
    contents: list[tuple[GeminiRole, str]],
) -> str:
    final_model = normalize_model_name(model)
    if not api_key.strip():
        logger.warning("gemini_generate_skipped reason=missing_api_key model=%s", final_model)
        raise GeminiError("Missing API key", code="missing_api_key")

    url = build_generate_content_url(final_model)
    payload: dict = {
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": role, "parts": [{"text": text}]} for role, text in contents],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 1024},
    }

    # URL is logged without the API key (we pass `key` via `params`, not in the URL string).
    logger.info(
        "gemini_request_start model_raw=%s model=%s url=%s contents_turns=%s system_chars=%s",
        model,
        final_model,
        url,
        len(contents),
        len(system_instruction),
    )

    try:
        response = httpx.post(
            url,
            params={"key": api_key},
            json=payload,
            timeout=httpx.Timeout(60.0),
        )
        status = response.status_code
        if status >= 400:
            body = _truncate_for_log(response.text or "")
            logger.warning(
                "gemini_http_error model=%s url=%s http_status=%s response_body=%r",
                final_model,
                url,
                status,
                body,
            )
            if status in (401, 403):
                code = "auth_error"
            elif status == 429:
                code = "rate_limited"
            elif status == 400:
                code = "bad_request"
            elif status >= 500:
                code = "provider_error"
            else:
                code = "http_error"
            raise GeminiError(f"Gemini HTTP {status}", code=code, http_status=status)

    except GeminiError:
        raise
    except httpx.TimeoutException as exc:
        logger.warning("gemini_request_timeout model=%s url=%s", final_model, url)
        raise GeminiError("Gemini request timed out", code="timeout") from exc
    except httpx.RequestError as exc:
        logger.warning("gemini_network_error model=%s url=%s err=%s", final_model, url, type(exc).__name__)
        raise GeminiError("Gemini network error", code="network") from exc

    try:
        data = response.json()
    except ValueError as exc:
        logger.warning("gemini_json_decode_failed model=%s http_status=%s", final_model, response.status_code)
        raise GeminiError("Invalid JSON from Gemini", code="json_decode") from exc

    try:
        candidates = data.get("candidates") or []
        if not candidates:
            logger.warning("gemini_empty_candidates model=%s keys=%s", final_model, list(data.keys())[:12])
            raise GeminiError("Empty candidates", code="empty_candidates")
        parts = candidates[0].get("content", {}).get("parts") or []
        if not parts or "text" not in parts[0]:
            logger.warning("gemini_missing_text_parts model=%s", final_model)
            raise GeminiError("Missing text in response", code="missing_text")
        text = parts[0]["text"].strip()
        if not text:
            logger.warning("gemini_empty_model_text model=%s", final_model)
            raise GeminiError("Empty model text", code="empty_text")
        logger.info("gemini_request_ok model=%s reply_chars=%s", final_model, len(text))
        return text
    except GeminiError:
        raise
    except (KeyError, IndexError, TypeError) as exc:
        logger.warning("gemini_parse_shape_error model=%s err=%s", final_model, type(exc).__name__)
        raise GeminiError("Invalid response shape", code="parse_shape") from exc
