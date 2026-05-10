from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.schemas.symptoms import SymptomCheckHistoryItem, SymptomCheckRequest, SymptomCheckResponse, UrgencyLevel
from app.schemas.events import EventType
from app.services.event_service import log_health_event
from app.services.firestore_repositories import create_symptom_check, symptom_history

router = APIRouter(prefix="/symptoms", tags=["symptoms"])


@router.post("/check", response_model=SymptomCheckResponse)
def check_symptoms(
    payload: SymptomCheckRequest,
    current_user = Depends(get_current_user),
):
    check = create_symptom_check(current_user.id, payload)
    log_health_event(
        current_user.id,
        EventType.SYMPTOM_CHECKED,
        {
            "urgency_level": str(check["result_level"]),
            "symptoms_count": len(check.get("symptoms", [])),
            "summary": str(check["possible_explanation"]),
        },
    )
    return SymptomCheckResponse(
        id=check["id"],
        urgency_level=UrgencyLevel(str(check["result_level"])),
        possible_explanation=check["possible_explanation"],
        recommended_next_steps=check["recommended_next_steps"],
        created_at=check["created_at"],
    )


@router.get("/history", response_model=list[SymptomCheckHistoryItem])
def symptoms_history(current_user=Depends(get_current_user)):
    rows = symptom_history(current_user.id)
    return [
        SymptomCheckHistoryItem(
            id=row["id"],
            symptoms=row.get("symptoms", []),
            duration=row["duration"],
            severity=row["severity"],
            result_level=UrgencyLevel(str(row["result_level"])),
            possible_explanation=row["possible_explanation"],
            recommended_next_steps=row["recommended_next_steps"],
            created_at=row["created_at"],
        )
        for row in rows
    ]
