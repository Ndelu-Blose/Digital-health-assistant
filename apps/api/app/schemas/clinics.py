from datetime import datetime

from pydantic import BaseModel


class ClinicResponse(BaseModel):
    id: str
    name: str
    type: str
    province: str
    city: str
    address: str
    phone: str | None
    email: str | None
    latitude: float | None
    longitude: float | None
    services: str
    opening_hours: str
    created_at: datetime
    updated_at: datetime


class NearbyHealthcareItem(BaseModel):
    id: str
    name: str
    category: str
    distance_km: float
    eta_minutes: int
    open_now: bool
    emergency_capable: bool
    phone: str | None
    address: str
    services: list[str]
    score: int
    source: str
    latitude: float
    longitude: float


class NearbyHealthcareResponse(BaseModel):
    source: str
    results: list[NearbyHealthcareItem]
