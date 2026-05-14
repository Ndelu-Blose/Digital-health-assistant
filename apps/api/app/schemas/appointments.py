from datetime import date, datetime, time
from enum import Enum

from pydantic import BaseModel, EmailStr, Field, field_validator


class AppointmentStatus(str, Enum):
    PENDING_FACILITY_RESPONSE = "pending_facility_response"
    CONFIRMED = "confirmed"
    DECLINED = "declined"
    NEEDS_MORE_INFO = "needs_more_info"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class AppointmentUrgency(str, Enum):
    ROUTINE = "routine"
    SOON = "soon"
    URGENT = "urgent"


class AppointmentRespondAction(str, Enum):
    CONFIRM = "confirm"
    DECLINE = "decline"
    NEEDS_MORE_INFO = "needs_more_info"


class AppointmentCreateRequest(BaseModel):
    clinic_id: str
    preferred_date: str = Field(min_length=4, max_length=20)
    preferred_time: str = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=2, max_length=500)
    symptom_check_id: str | None = Field(default=None, max_length=200)

    @field_validator("symptom_check_id")
    @classmethod
    def validate_create_symptom_check_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = value.strip()
        return raw or None

    @field_validator("preferred_date")
    @classmethod
    def validate_preferred_date(cls, value: str) -> str:
        raw = value.strip()
        date.fromisoformat(raw)
        return raw

    @field_validator("preferred_time")
    @classmethod
    def validate_preferred_time(cls, value: str) -> str:
        raw = value.strip()
        time.fromisoformat(raw)
        return raw


class AppointmentResponse(BaseModel):
    id: str
    user_id: str
    clinic_id: str
    clinic_name: str
    clinic_email: str | None
    preferred_date: str
    preferred_time: str
    reason: str
    status: str
    created_at: datetime
    updated_at: datetime


class AppointmentStatusUpdateRequest(BaseModel):
    status: str


class AppointmentRequestCreate(BaseModel):
    facility_id: str = Field(min_length=1, max_length=200)
    preferred_date: str = Field(min_length=4, max_length=20)
    preferred_time: str = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=2, max_length=500)
    urgency: AppointmentUrgency = AppointmentUrgency.ROUTINE
    user_email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    symptom_check_id: str | None = Field(default=None, max_length=200)

    @field_validator("preferred_date")
    @classmethod
    def validate_preferred_date(cls, value: str) -> str:
        raw = value.strip()
        date.fromisoformat(raw)
        return raw

    @field_validator("preferred_time")
    @classmethod
    def validate_preferred_time(cls, value: str) -> str:
        raw = value.strip()
        time.fromisoformat(raw)
        return raw

    @field_validator("symptom_check_id")
    @classmethod
    def validate_symptom_check_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = value.strip()
        return raw or None

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = value.strip()
        return raw or None

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        raw = value.strip()
        return raw or None


class AppointmentRequestResponse(BaseModel):
    id: str
    user_id: str
    facility_id: str
    facility_collection: str
    facility_name: str
    facility_email: str | None
    user_email: str
    user_name: str | None
    phone: str | None
    preferred_date: str
    preferred_time: str
    reason: str
    urgency: AppointmentUrgency
    notes: str | None
    symptom_check_id: str | None = None
    reference_number: str
    status: AppointmentStatus
    status_reason: str | None
    responded_at: datetime | None
    created_at: datetime
    updated_at: datetime
