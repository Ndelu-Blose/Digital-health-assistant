import json
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.chat_prompts import FALLBACK_ASSISTANT_MESSAGE, HEALTH_ASSISTANT_SYSTEM_PROMPT
from app.core.config import settings
from app.models.chat_message import ChatContextType, ChatMessage, ChatRole
from app.models.symptom_check import SymptomCheck
from app.services.gemini_client import GeminiError, generate_chat_reply

MAX_USER_MESSAGE_LEN = 4000
MAX_CONTEXT_MESSAGES = 40


def _symptom_summary_for_prompt(check: SymptomCheck) -> str:
    try:
        symptoms = json.loads(check.symptoms)
    except (json.JSONDecodeError, TypeError):
        symptoms = []
    sym_text = ", ".join(str(s) for s in symptoms) if symptoms else "(none parsed)"
    return (
        f"Symptom check id: {check.id}. "
        f"Urgency level: {check.result_level}. "
        f"Reported symptoms: {sym_text}. "
        f"Duration: {check.duration}. Severity: {check.severity}. "
        f"Guidance summary (not a diagnosis): {check.possible_explanation} "
        f"Recommended steps already shown to user: {check.recommended_next_steps}"
    )


def append_message(
    db: Session,
    user_id: str,
    *,
    role: ChatRole,
    content: str,
    context_type: ChatContextType | None = None,
    symptom_check_id: str | None = None,
) -> ChatMessage:
    row = ChatMessage(
        id=str(uuid4()),
        user_id=user_id,
        role=role,
        content=content,
        context_type=context_type,
        symptom_check_id=symptom_check_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_recent_messages(db: Session, user_id: str, limit: int = MAX_CONTEXT_MESSAGES) -> list[ChatMessage]:
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
    )
    rows = list(db.execute(stmt).scalars().all())
    return list(reversed(rows))


def clear_history(db: Session, user_id: str) -> None:
    db.execute(delete(ChatMessage).where(ChatMessage.user_id == user_id))
    db.commit()


def build_gemini_contents(messages: list[ChatMessage]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for m in messages:
        if m.role == ChatRole.USER:
            out.append(("user", m.content))
        else:
            out.append(("model", m.content))
    return out


def process_user_message(
    db: Session,
    user_id: str,
    message: str,
    symptom_check_id: str | None,
) -> tuple[str, bool]:
    text = message.strip()
    if not text:
        raise ValueError("Message cannot be empty")
    if len(text) > MAX_USER_MESSAGE_LEN:
        raise ValueError("Message too long")

    ctx_type: ChatContextType = ChatContextType.GENERAL
    check: SymptomCheck | None = None
    if symptom_check_id:
        check = db.execute(
            select(SymptomCheck).where(
                SymptomCheck.id == symptom_check_id.strip(),
                SymptomCheck.user_id == user_id,
            )
        ).scalar_one_or_none()
        if check is None:
            raise LookupError("Symptom check not found")
        ctx_type = ChatContextType.SYMPTOM_RESULT

    append_message(
        db,
        user_id,
        role=ChatRole.USER,
        content=text,
        context_type=ctx_type,
        symptom_check_id=symptom_check_id.strip() if symptom_check_id else None,
    )

    history_rows = get_recent_messages(db, user_id, MAX_CONTEXT_MESSAGES)
    system = HEALTH_ASSISTANT_SYSTEM_PROMPT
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

    append_message(
        db,
        user_id,
        role=ChatRole.ASSISTANT,
        content=reply,
        context_type=None,
        symptom_check_id=None,
    )

    return reply, used_fallback


def list_chat_history(db: Session, user_id: str, limit: int = 200) -> list[ChatMessage]:
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id)
        .order_by(ChatMessage.created_at.asc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())
