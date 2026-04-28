from datetime import datetime

from pydantic import BaseModel, Field


class AppointmentCreateRequest(BaseModel):
    clinic_id: str
    preferred_date: str = Field(min_length=4, max_length=20)
    preferred_time: str = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=2, max_length=500)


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
