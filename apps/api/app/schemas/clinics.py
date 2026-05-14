from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class ClinicResponse(BaseModel):
    id: str
    name: str
    type: str | None = None
    province: str = ""
    city: str = ""
    address: str = ""
    phone: str | None = None
    email: str | None = None
    booking_email: str | None = None
    accepts_email_booking: bool = False
    latitude: float | None = None
    longitude: float | None = None
    services: list[str] = Field(default_factory=list)
    opening_hours: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @field_validator("services", mode="before")
    @classmethod
    def coerce_services(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            stripped = value.strip()
            return [stripped] if stripped else []
        if isinstance(value, list):
            return [str(x).strip() for x in value if str(x).strip()]
        return [str(value).strip()] if str(value).strip() else []


class NearbyHealthcareItem(BaseModel):
    id: str
    name: str
    category: str
    distance_km: float
    eta_minutes: int
    open_now: bool
    emergency_capable: bool
    phone: str | None
    email: str | None = None
    booking_email: str | None = None
    accepts_email_booking: bool = False
    address: str
    services: list[str]
    score: int
    source: str
    latitude: float
    longitude: float


class NearbyHealthcareResponse(BaseModel):
    source: str
    results: list[NearbyHealthcareItem]
