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
    recommendation: str | None = None
    why_this_advice: str | None = None
    what_to_monitor: str | None = None
    escalation_triggers: str | None = None
    actions: list[str] = Field(default_factory=list)
    assistant_source: str | None = Field(
        default=None,
        description="gemini | fallback_no_key | fallback_gemini_error | fallback_unexpected",
    )
    chat_error: dict[str, str] | None = Field(
        default=None,
        description="When used_fallback and AI failed, user-safe {code, message}.",
    )


class ChatClearResponse(BaseModel):
    deleted: bool = True
