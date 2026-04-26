from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import ChatClearResponse, ChatMessageOut, ChatSendRequest, ChatSendResponse
from app.services.chat_service import clear_history, list_chat_history, process_user_message

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/message", response_model=ChatSendResponse)
def send_message(
    payload: ChatSendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        reply, used_fallback = process_user_message(
            db,
            current_user.id,
            payload.message,
            payload.symptom_check_id,
        )
        return ChatSendResponse(reply=reply, used_fallback=used_fallback)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/history", response_model=list[ChatMessageOut])
def chat_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = list_chat_history(db, current_user.id)
    return [
        ChatMessageOut(
            id=r.id,
            role=r.role.value,
            content=r.content,
            created_at=r.created_at,
            symptom_check_id=r.symptom_check_id,
        )
        for r in rows
    ]


@router.delete("/history", response_model=ChatClearResponse)
def delete_chat_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    clear_history(db, current_user.id)
    return ChatClearResponse()
