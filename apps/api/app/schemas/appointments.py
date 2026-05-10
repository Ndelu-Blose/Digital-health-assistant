from datetime import date, datetime, time

from pydantic import BaseModel, Field, field_validator


class AppointmentCreateRequest(BaseModel):
    clinic_id: str
    preferred_date: str = Field(min_length=4, max_length=20)
    preferred_time: str = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=2, max_length=500)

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
