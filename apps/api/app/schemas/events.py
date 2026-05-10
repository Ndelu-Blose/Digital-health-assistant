from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class EventType(str, Enum):
    SYMPTOM_CHECKED = "symptom_checked"
    CHAT_MESSAGE_SENT = "chat_message_sent"
    APPOINTMENT_CREATED = "appointment_created"
    APPOINTMENT_CANCELLED = "appointment_cancelled"
    MEDICATION_CREATED = "medication_created"
    MEDICATION_TAKEN = "medication_taken"
    MEDICATION_SKIPPED = "medication_skipped"
    ONBOARDING_STEP_UPDATED = "onboarding_step_updated"


class HealthEvent(BaseModel):
    id: str
    user_id: str
    event_type: EventType
    category: str
    occurred_at: datetime
    metadata: dict = Field(default_factory=dict)
