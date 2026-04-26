from datetime import datetime

from pydantic import BaseModel, Field


class ChatMessageOut(BaseModel):
    id: str
    role: str
    content: str
    created_at: datetime
    symptom_check_id: str | None = None


class ChatSendRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    symptom_check_id: str | None = Field(default=None, max_length=36)


class ChatSendResponse(BaseModel):
    reply: str
    used_fallback: bool


class ChatClearResponse(BaseModel):
    deleted: bool = True
