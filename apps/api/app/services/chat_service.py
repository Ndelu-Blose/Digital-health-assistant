from __future__ import annotations

import logging

from app.core.chat_prompts import FALLBACK_ASSISTANT_MESSAGE, HEALTH_ASSISTANT_SYSTEM_PROMPT
from app.core.config import settings
from app.services.gemini_client import GeminiError, generate_chat_reply, normalize_model_name
from app.services.firestore_repositories import append_chat, chat_history, clear_chat, symptom_history
from app.services.profile_service import get_or_create_profile
from app.services.timeline_service import fetch_timeline

logger = logging.getLogger(__name__)

MAX_USER_MESSAGE_LEN = 4000
MAX_CONTEXT_MESSAGES = 40


def _symptom_summary_for_prompt(check: dict) -> str:
    symptoms = check.get("symptoms", []) or []
    sym_text = ", ".join(str(s) for s in symptoms) if symptoms else "(none parsed)"
    red = check.get("red_flags") or {}
    risk = check.get("risk_context") or {}
    next_steps = check.get("next_steps")
    if isinstance(next_steps, list):
        ns_text = " | ".join(str(x) for x in next_steps)
    else:
        ns_text = str(check.get("recommended_next_steps", ""))
    reason = check.get("reason_for_recommendation") or ""
    disclaimer = check.get("possible_causes_disclaimer") or check.get("possible_explanation", "")
    return (
        f"Symptom check id: {check['id']}. "
        f"Urgency level: {check['result_level']}. "
        f"Reported symptoms: {sym_text}. "
        f"Duration: {check['duration']}. Severity: {check['severity']}. "
        f"Red flags (structured): {red}. Risk context: {risk}. "
        f"Non-diagnostic disclaimer shown to user: {disclaimer} "
        f"Reason for recommendation: {reason} "
        f"Next steps already shown: {ns_text}"
    )


def get_recent_messages(user_id: str, limit: int = MAX_CONTEXT_MESSAGES) -> list[dict]:
    rows = chat_history(user_id)[-limit:]
    return list(reversed(rows))


def clear_history(user_id: str) -> None:
    clear_chat(user_id)


def _user_safe_message_for_gemini_failure(code: str) -> str:
    """Patient-facing copy; never echo raw provider errors or API key hints."""
    return {
        "missing_api_key": "The AI assistant is not fully configured on the server yet.",
        "timeout": "The AI assistant took too long to respond. Safe general guidance is shown instead.",
        "network": "Could not reach the AI service. Check your connection; safe general guidance is shown instead.",
        "auth_error": "The AI service rejected the request (configuration). Safe general guidance is shown instead.",
        "rate_limited": "The AI service is busy right now. Please try again in a minute.",
        "bad_request": "The AI service could not process this request. Safe general guidance is shown instead.",
        "provider_error": "The AI service had a temporary problem. Safe general guidance is shown instead.",
        "http_error": "The AI service returned an error. Safe general guidance is shown instead.",
        "json_decode": "The AI service returned an unexpected response. Safe general guidance is shown instead.",
        "empty_candidates": "The AI service returned no answer for this prompt. Safe general guidance is shown instead.",
        "missing_text": "The AI service response was incomplete. Safe general guidance is shown instead.",
        "empty_text": "The AI service returned an empty answer. Safe general guidance is shown instead.",
        "parse_shape": "Could not read the AI service response. Safe general guidance is shown instead.",
        "unknown": "The AI assistant could not complete this turn. Safe general guidance is shown instead.",
    }.get(code, "The AI assistant could not complete this turn. Safe general guidance is shown instead.")


def build_gemini_contents(messages: list[dict]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for m in messages:
        role = str(m.get("role", "user")).lower()
        if role == "user":
            out.append(("user", str(m.get("content", ""))))
        else:
            out.append(("model", str(m.get("content", ""))))
    return out


def process_user_message(
    user_id: str,
    message: str,
    symptom_check_id: str | None,
) -> tuple[str, bool, dict[str, object]]:
    """Returns (reply, used_fallback, meta). meta includes assistant_source and optional chat_error for clients."""
    text = message.strip()
    if not text:
        raise ValueError("Message cannot be empty")
    if len(text) > MAX_USER_MESSAGE_LEN:
        raise ValueError("Message too long")

    logger.info(
        "chat_message_received user_id=%s message_len=%s symptom_check_id=%s gemini_configured=%s gemini_model_raw=%s gemini_model=%s",
        user_id,
        len(text),
        bool(symptom_check_id and symptom_check_id.strip()),
        bool(settings.gemini_api_key.strip()),
        settings.gemini_model,
        normalize_model_name(settings.gemini_model),
    )

    check: dict | None = None
    if symptom_check_id:
        checks = [row for row in symptom_history(user_id) if row["id"] == symptom_check_id.strip()]
        check = checks[0] if checks else None
        if check is None:
            raise LookupError("Symptom check not found")

    append_chat(user_id, "user", text, symptom_check_id.strip() if symptom_check_id else None)

    history_rows = get_recent_messages(user_id, MAX_CONTEXT_MESSAGES)
    system = f"{HEALTH_ASSISTANT_SYSTEM_PROMPT}\n\n{continuity_context(user_id)}"
    if check is not None:
        system = (
            f"{system}\n\nContext from the user's latest symptom checker "
            f"(factual summary only; not a diagnosis): {_symptom_summary_for_prompt(check)}"
        )

    contents = build_gemini_contents(history_rows)
    used_fallback = False
    reply = FALLBACK_ASSISTANT_MESSAGE
    meta: dict[str, object] = {
        "assistant_source": "fallback_no_key",
        "chat_error": None,
    }

    if settings.gemini_api_key.strip():
        try:
            reply = generate_chat_reply(
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                system_instruction=system,
                contents=contents,
            )
            meta["assistant_source"] = "gemini"
            meta["chat_error"] = None
        except GeminiError as exc:
            used_fallback = True
            reply = FALLBACK_ASSISTANT_MESSAGE
            meta["assistant_source"] = "fallback_gemini_error"
            meta["chat_error"] = {
                "code": exc.code,
                "message": _user_safe_message_for_gemini_failure(exc.code),
            }
            logger.warning(
                "chat_gemini_failed user_id=%s code=%s http_status=%s detail=%s",
                user_id,
                exc.code,
                exc.http_status,
                str(exc),
            )
        except Exception as exc:
            used_fallback = True
            reply = FALLBACK_ASSISTANT_MESSAGE
            meta["assistant_source"] = "fallback_unexpected"
            meta["chat_error"] = {
                "code": "unexpected",
                "message": _user_safe_message_for_gemini_failure("unknown"),
            }
            logger.exception("chat_gemini_unexpected_error user_id=%s err=%s", user_id, type(exc).__name__)
    else:
        used_fallback = True
        meta["assistant_source"] = "fallback_no_key"
        meta["chat_error"] = {
            "code": "no_api_key",
            "message": _user_safe_message_for_gemini_failure("missing_api_key"),
        }
        logger.warning("chat_gemini_skipped user_id=%s reason=no_gemini_api_key_configured", user_id)

    append_chat(user_id, "assistant", reply, None)

    return reply, used_fallback, meta


def continuity_context(user_id: str) -> str:
    profile = get_or_create_profile(user_id)
    timeline = fetch_timeline(user_id)[:5]
    timeline_bits = [f"{item['event_type']} ({item['summary']})" for item in timeline]
    if not timeline_bits:
        timeline_text = "No recent events."
    else:
        timeline_text = "; ".join(timeline_bits)
    return f"Profile summary: {profile.get('profile_summary', 'N/A')} Recent events: {timeline_text}"


def build_explainable_reply(reply: str) -> dict:
    return {
        "recommendation": reply,
        "why_this_advice": "Guidance is based on your message and recent app context; it is non-diagnostic.",
        "what_to_monitor": "Watch for worsening pain, breathing trouble, persistent fever, or new severe symptoms.",
        "escalation_triggers": "Escalate to urgent care if symptoms worsen quickly or do not improve.",
        "actions": ["Find clinic", "Book appointment", "Run symptom check"],
    }


def list_chat_history(user_id: str, limit: int = 200) -> list[dict]:
    return chat_history(user_id)[-limit:]
