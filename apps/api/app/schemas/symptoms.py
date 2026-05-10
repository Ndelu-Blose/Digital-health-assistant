from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class UrgencyLevel(str, Enum):
    EMERGENCY = "EMERGENCY"
    URGENT = "URGENT"
    CONSULT = "CONSULT"
    SELF_CARE = "SELF_CARE"


class SymptomCheckRequest(BaseModel):
    symptoms: list[str] = Field(min_length=1)
    duration: str
    severity: str


class SymptomCheckResponse(BaseModel):
    id: str
    urgency_level: UrgencyLevel
    possible_explanation: str
    recommended_next_steps: str
    created_at: datetime


class SymptomCheckHistoryItem(BaseModel):
    id: str
    symptoms: list[str]
    duration: str
    severity: str
    result_level: UrgencyLevel
    possible_explanation: str
    recommended_next_steps: str
    created_at: datetime
