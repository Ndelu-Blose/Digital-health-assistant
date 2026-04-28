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
