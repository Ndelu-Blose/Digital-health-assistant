from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user
from app.schemas.timeline import TimelineItem, TimelineResponse
from app.services.timeline_service import fetch_timeline

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("", response_model=TimelineResponse)
def get_timeline(
    category: str | None = Query(default=None),
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    current_user=Depends(get_current_user),
):
    rows = fetch_timeline(current_user.id, category=category, start=start, end=end)
    return TimelineResponse(items=[TimelineItem(**row) for row in rows], total=len(rows))
