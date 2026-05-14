import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.core.config import settings
from app.schemas.chat import ChatClearResponse, ChatMessageOut, ChatSendRequest, ChatSendResponse
from app.schemas.events import EventType
from app.services.chat_service import build_explainable_reply, clear_history, list_chat_history, process_user_message
from app.services.event_service import log_health_event

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


@router.post("/message", response_model=ChatSendResponse)
def send_message(
    payload: ChatSendRequest,
    current_user=Depends(get_current_user),
):
    msg = payload.message.strip()
    logger.info(
        "chat_route_message_received user_id=%s message_len=%s gemini_key_configured=%s gemini_model=%s",
        current_user.id,
        len(msg),
        bool(settings.gemini_api_key.strip()),
        settings.gemini_model,
    )
    try:
        reply, used_fallback, meta = process_user_message(
            current_user.id,
            payload.message,
            payload.symptom_check_id,
        )
        explainable = build_explainable_reply(reply)
        log_health_event(
            current_user.id,
            EventType.CHAT_MESSAGE_SENT,
            {"used_fallback": used_fallback, "summary": payload.message[:120]},
        )
        return ChatSendResponse(
            reply=reply,
            used_fallback=used_fallback,
            assistant_source=meta.get("assistant_source") if isinstance(meta.get("assistant_source"), str) else None,
            chat_error=meta.get("chat_error") if isinstance(meta.get("chat_error"), dict) else None,
            **explainable,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "validation_error", "message": str(exc)},
        ) from exc
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": str(exc)},
        ) from exc
    except Exception:
        logger.exception("chat_route_unhandled_error user_id=%s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "chat_unavailable",
                "message": "Chat could not be completed. Please try again shortly.",
            },
        ) from None


@router.get("/history", response_model=list[ChatMessageOut])
def chat_history(current_user=Depends(get_current_user)):
    try:
        rows = list_chat_history(current_user.id)
    except Exception:
        logger.exception("chat_history_list_failed user_id=%s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "chat_history_unavailable",
                "message": "Could not load chat history from the server. Please try again.",
            },
        ) from None
    return [
        ChatMessageOut(
            id=r["id"],
            role=str(r.get("role", "assistant")),
            content=str(r.get("content", "")),
            created_at=r["created_at"],
            symptom_check_id=r.get("symptom_check_id"),
        )
        for r in rows
    ]


@router.delete("/history", response_model=ChatClearResponse)
def delete_chat_history(current_user=Depends(get_current_user)):
    try:
        clear_history(current_user.id)
    except Exception:
        logger.exception("chat_history_clear_failed user_id=%s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "chat_clear_unavailable",
                "message": "Could not clear chat history. Please try again.",
            },
        ) from None
    return ChatClearResponse()
