from datetime import datetime, timezone

from fastapi import APIRouter, Query

from app.schemas.tips import DailyTipResponse, HealthTipResponse
from app.services.firestore_repositories import daily_tip, list_tips

router = APIRouter(prefix="/tips", tags=["tips"])


@router.get("", response_model=list[HealthTipResponse])
def get_tips(category: str | None = Query(default=None)):
    tips = list_tips(category)
    return [HealthTipResponse(**tip) for tip in tips]


@router.get("/daily", response_model=DailyTipResponse)
def get_daily():
    tip = daily_tip()
    if tip is None:
        tip = HealthTipResponse(
            id="default-tip",
            title="Stay hydrated",
            content="Drink water throughout the day and rest when you feel unwell.",
            category="Preventive care",
            language="English",
            featured=True,
            created_at=datetime.now(timezone.utc),
        )
        return DailyTipResponse(tip=tip)
    return DailyTipResponse(tip=HealthTipResponse(**tip))
