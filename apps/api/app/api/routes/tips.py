from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.tips import DailyTipResponse, HealthTipResponse
from app.services.tips_service import get_daily_tip, list_health_tips

router = APIRouter(prefix="/tips", tags=["tips"])


@router.get("", response_model=list[HealthTipResponse])
def get_tips(category: str | None = Query(default=None), db: Session = Depends(get_db)):
    tips = list_health_tips(db, category)
    return [HealthTipResponse.model_validate(tip, from_attributes=True) for tip in tips]


@router.get("/daily", response_model=DailyTipResponse)
def get_daily(db: Session = Depends(get_db)):
    tip = get_daily_tip(db)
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
    return DailyTipResponse(tip=HealthTipResponse.model_validate(tip, from_attributes=True))
