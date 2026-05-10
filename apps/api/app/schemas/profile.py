from datetime import datetime

from pydantic import BaseModel, Field


class CommunicationPreferences(BaseModel):
    language: str = "en"
    contact_channel: str = "in_app"


class OnboardingState(BaseModel):
    current_step: int = 0
    completed_steps: list[str] = Field(default_factory=list)
    skipped_steps: list[str] = Field(default_factory=list)
    completed: bool = False
    updated_at: datetime


class UserProfileUpsertRequest(BaseModel):
    age_range: str | None = Field(default=None, max_length=60)
    sex_at_birth: str | None = Field(default=None, max_length=40)
    chronic_conditions: list[str] | None = None
    allergies: list[str] | None = None
    medications: list[str] | None = None
    goals: list[str] | None = None
    emergency_contact_name: str | None = Field(default=None, max_length=120)
    emergency_contact_phone: str | None = Field(default=None, max_length=40)
    consent_data_use: bool | None = None
    consent_emergency_contact: bool | None = None
    communication_preferences: CommunicationPreferences | None = None


class OnboardingStepUpdateRequest(BaseModel):
    step_key: str = Field(min_length=1, max_length=80)
    completed: bool = True
    skipped: bool = False
    payload: UserProfileUpsertRequest | None = None


class UserProfileResponse(BaseModel):
    user_id: str
    age_range: str | None = None
    sex_at_birth: str | None = None
    chronic_conditions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    medications: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    consent_data_use: bool = False
    consent_emergency_contact: bool = False
    communication_preferences: CommunicationPreferences = Field(default_factory=CommunicationPreferences)
    onboarding: OnboardingState
    profile_summary: str
    created_at: datetime
    updated_at: datetime
