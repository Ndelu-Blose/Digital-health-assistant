from datetime import datetime

from pydantic import BaseModel, Field


class MedicationCreateRequest(BaseModel):
    medicine_name: str = Field(min_length=1, max_length=180)
    dosage: str = Field(min_length=1, max_length=120)
    time: str = Field(min_length=1, max_length=20)
    frequency: str = Field(min_length=1, max_length=80)
    notes: str | None = Field(default=None, max_length=500)
    active: bool = True


class MedicationUpdateRequest(BaseModel):
    medicine_name: str | None = Field(default=None, min_length=1, max_length=180)
    dosage: str | None = Field(default=None, min_length=1, max_length=120)
    time: str | None = Field(default=None, min_length=1, max_length=20)
    frequency: str | None = Field(default=None, min_length=1, max_length=80)
    notes: str | None = Field(default=None, max_length=500)
    active: bool | None = None


class MedicationResponse(BaseModel):
    id: str
    user_id: str
    medicine_name: str
    dosage: str
    time: str
    frequency: str
    notes: str | None
    active: bool
    created_at: datetime
    updated_at: datetime


class MedicationLogResponse(BaseModel):
    id: str
    medication_id: str
    user_id: str
    date: str
    action: str
    created_at: datetime


class MedicationWithStreakResponse(BaseModel):
    medication: MedicationResponse
    streak_days: int
