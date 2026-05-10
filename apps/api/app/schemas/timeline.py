from datetime import datetime

from pydantic import BaseModel, Field


class TimelineItem(BaseModel):
    id: str
    event_type: str
    category: str
    occurred_at: datetime
    title: str
    summary: str
    metadata: dict = Field(default_factory=dict)


class TimelineResponse(BaseModel):
    items: list[TimelineItem]
    total: int
