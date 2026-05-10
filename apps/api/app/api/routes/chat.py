from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.schemas.events import EventType
from app.schemas.chat import ChatClearResponse, ChatMessageOut, ChatSendRequest, ChatSendResponse
from app.services.chat_service import build_explainable_reply, clear_history, list_chat_history, process_user_message
from app.services.event_service import log_health_event

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/message", response_model=ChatSendResponse)
def send_message(
    payload: ChatSendRequest,
    current_user=Depends(get_current_user),
):
    try:
        reply, used_fallback = process_user_message(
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
        return ChatSendResponse(reply=reply, used_fallback=used_fallback, **explainable)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/history", response_model=list[ChatMessageOut])
def chat_history(current_user=Depends(get_current_user)):
    rows = list_chat_history(current_user.id)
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
    clear_history(current_user.id)
    return ChatClearResponse()
