from app.core.chat_prompts import FALLBACK_ASSISTANT_MESSAGE, HEALTH_ASSISTANT_SYSTEM_PROMPT
from app.core.config import settings
from app.services.gemini_client import GeminiError, generate_chat_reply
from app.services.firestore_repositories import append_chat, chat_history, clear_chat, symptom_history
from app.services.profile_service import get_or_create_profile
from app.services.timeline_service import fetch_timeline

MAX_USER_MESSAGE_LEN = 4000
MAX_CONTEXT_MESSAGES = 40


def _symptom_summary_for_prompt(check: dict) -> str:
    symptoms = check.get("symptoms", []) or []
    sym_text = ", ".join(str(s) for s in symptoms) if symptoms else "(none parsed)"
    return (
        f"Symptom check id: {check['id']}. "
        f"Urgency level: {check['result_level']}. "
        f"Reported symptoms: {sym_text}. "
        f"Duration: {check['duration']}. Severity: {check['severity']}. "
        f"Guidance summary (not a diagnosis): {check['possible_explanation']} "
        f"Recommended steps already shown to user: {check['recommended_next_steps']}"
    )


def get_recent_messages(user_id: str, limit: int = MAX_CONTEXT_MESSAGES) -> list[dict]:
    rows = chat_history(user_id)[-limit:]
    return list(reversed(rows))


def clear_history(user_id: str) -> None:
    clear_chat(user_id)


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
) -> tuple[str, bool]:
    text = message.strip()
    if not text:
        raise ValueError("Message cannot be empty")
    if len(text) > MAX_USER_MESSAGE_LEN:
        raise ValueError("Message too long")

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

    if settings.gemini_api_key.strip():
        try:
            reply = generate_chat_reply(
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                system_instruction=system,
                contents=contents,
            )
        except (GeminiError, Exception):
            used_fallback = True
            reply = FALLBACK_ASSISTANT_MESSAGE
    else:
        used_fallback = True

    append_chat(user_id, "assistant", reply, None)

    return reply, used_fallback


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
