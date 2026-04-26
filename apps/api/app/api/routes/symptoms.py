from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.symptoms import SymptomCheckHistoryItem, SymptomCheckRequest, SymptomCheckResponse, UrgencyLevel
from app.services.symptoms_service import create_symptom_check, get_symptom_history

router = APIRouter(prefix="/symptoms", tags=["symptoms"])


@router.post("/check", response_model=SymptomCheckResponse)
def check_symptoms(
    payload: SymptomCheckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check = create_symptom_check(db, current_user.id, payload)
    return SymptomCheckResponse(
        id=check.id,
        urgency_level=UrgencyLevel(check.result_level),
        possible_explanation=check.possible_explanation,
        recommended_next_steps=check.recommended_next_steps,
        created_at=check.created_at,
    )


@router.get("/history", response_model=list[SymptomCheckHistoryItem])
def symptoms_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return get_symptom_history(db, current_user.id)
