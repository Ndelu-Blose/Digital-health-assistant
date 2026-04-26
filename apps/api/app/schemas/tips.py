from datetime import datetime

from pydantic import BaseModel


class HealthTipResponse(BaseModel):
    id: str
    title: str
    content: str
    category: str
    language: str
    featured: bool
    created_at: datetime


class DailyTipResponse(BaseModel):
    tip: HealthTipResponse
