from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.schemas.events import EventType
from app.schemas.symptoms import AppActions, SymptomCheckHistoryItem, SymptomCheckRequest, SymptomCheckResponse, UrgencyLevel
from app.services.event_service import log_health_event
from app.services.firestore_repositories import create_symptom_check, symptom_history

router = APIRouter(prefix="/symptoms", tags=["symptoms"])


@router.post("/check", response_model=SymptomCheckResponse)
def check_symptoms(
    payload: SymptomCheckRequest,
    current_user=Depends(get_current_user),
):
    check = create_symptom_check(current_user.id, payload)
    red_flag_count = sum(1 for v in payload.red_flags.values() if v)
    log_health_event(
        current_user.id,
        EventType.SYMPTOM_CHECKED,
        {
            "symptom_check_id": str(check["id"]),
            "urgency_level": str(check["result_level"]),
            "symptoms_count": len(check.get("symptoms", [])),
            "summary": str(check.get("possible_causes_disclaimer") or check.get("possible_explanation", "")),
            "red_flag_count": red_flag_count,
        },
    )
    aa_raw = check.get("app_actions")
    app_actions = AppActions(**aa_raw) if isinstance(aa_raw, dict) else AppActions()
    next_steps = check.get("next_steps")
    if not isinstance(next_steps, list):
        next_steps = [str(next_steps)] if next_steps else []

    return SymptomCheckResponse(
        id=str(check["id"]),
        urgency_level=UrgencyLevel(str(check["result_level"])),
        possible_causes_disclaimer=str(check.get("possible_causes_disclaimer") or check.get("possible_explanation", "")),
        reason_for_recommendation=str(check.get("reason_for_recommendation", "")),
        next_steps=[str(x) for x in next_steps],
        app_actions=app_actions,
        created_at=check["created_at"],
        possible_explanation=str(check.get("possible_explanation", "")),
        recommended_next_steps=str(check.get("recommended_next_steps", "")),
    )


@router.get("/history", response_model=list[SymptomCheckHistoryItem])
def symptoms_history(current_user=Depends(get_current_user)):
    rows = symptom_history(current_user.id)
    items: list[SymptomCheckHistoryItem] = []
    for row in rows:
        aa_raw = row.get("app_actions")
        app_actions = AppActions(**aa_raw) if isinstance(aa_raw, dict) else None
        ns = row.get("next_steps")
        if not isinstance(ns, list):
            ns = []
        pcd = row.get("possible_causes_disclaimer") or row.get("possible_explanation", "")
        rfr = row.get("reason_for_recommendation", "")
        items.append(
            SymptomCheckHistoryItem(
                id=str(row["id"]),
                symptoms=row.get("symptoms", []),
                duration=str(row.get("duration", "")),
                severity=str(row.get("severity", "")),
                result_level=str(row.get("result_level", "")),
                possible_explanation=str(row.get("possible_explanation", "")),
                recommended_next_steps=str(row.get("recommended_next_steps", "")),
                possible_causes_disclaimer=str(pcd or ""),
                reason_for_recommendation=str(rfr or ""),
                next_steps=[str(x) for x in ns],
                app_actions=app_actions,
                created_at=row["created_at"],
            )
        )
    return items
