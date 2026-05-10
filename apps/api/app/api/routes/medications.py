from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.schemas.events import EventType
from app.schemas.medications import MedicationCreateRequest, MedicationResponse, MedicationUpdateRequest, MedicationWithStreakResponse
from app.services.event_service import log_health_event
from app.services.firestore_repositories import (
    add_medication_log,
    create_medication as create_medication_repo,
    delete_medication as delete_medication_repo,
    list_medications as list_medications_repo,
    medication_streak_days,
    update_medication as update_medication_repo,
)
from app.services.gamification_service import weekly_adherence_snapshot

router = APIRouter(prefix="/medications", tags=["medications"])


def _get_streak_days(medication_id: str, user_id: str) -> int:
    return medication_streak_days(user_id, medication_id)


@router.get("", response_model=list[MedicationWithStreakResponse])
def list_medications(current_user=Depends(get_current_user)):
    rows = list_medications_repo(current_user.id)
    result: list[MedicationWithStreakResponse] = []
    for med in rows:
        result.append(
            MedicationWithStreakResponse(
                medication=MedicationResponse(**med),
                streak_days=_get_streak_days(med["id"], current_user.id),
            )
        )
    return result


@router.post("", response_model=MedicationResponse, status_code=status.HTTP_201_CREATED)
def create_medication(
    payload: MedicationCreateRequest,
    current_user=Depends(get_current_user),
):
    med = create_medication_repo(current_user.id, payload.model_dump())
    log_health_event(
        current_user.id,
        EventType.MEDICATION_CREATED,
        {"medication_id": med["id"], "summary": f"Medication added: {med['medicine_name']}"},
    )
    return MedicationResponse(**med)


@router.patch("/{medication_id}", response_model=MedicationResponse)
def update_medication(
    medication_id: str,
    payload: MedicationUpdateRequest,
    current_user=Depends(get_current_user),
):
    med = update_medication_repo(medication_id, payload.model_dump(exclude_unset=True))
    if not med or med.get("user_id") != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication not found")
    return MedicationResponse(**med)


def _mark_action(medication_id: str, user_id: str, action: str) -> MedicationWithStreakResponse:
    meds = list_medications_repo(user_id)
    med = next((m for m in meds if m["id"] == medication_id), None)
    if not med:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication not found")
    add_medication_log(user_id, medication_id, action)
    log_health_event(
        user_id,
        EventType.MEDICATION_TAKEN if action == "TAKEN" else EventType.MEDICATION_SKIPPED,
        {"medication_id": medication_id, "summary": f"Medication {action.lower()} recorded"},
    )
    return MedicationWithStreakResponse(
        medication=MedicationResponse(**med),
        streak_days=_get_streak_days(med["id"], user_id),
    )


@router.patch("/{medication_id}/taken", response_model=MedicationWithStreakResponse)
def mark_taken(medication_id: str, current_user=Depends(get_current_user)):
    return _mark_action(medication_id, current_user.id, "TAKEN")


@router.patch("/{medication_id}/skipped", response_model=MedicationWithStreakResponse)
def mark_skipped(medication_id: str, current_user=Depends(get_current_user)):
    return _mark_action(medication_id, current_user.id, "SKIPPED")


@router.delete("/{medication_id}")
def delete_medication(medication_id: str, current_user=Depends(get_current_user)):
    med = next((m for m in list_medications_repo(current_user.id) if m["id"] == medication_id), None)
    if med is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication not found")
    delete_medication_repo(medication_id)
    return {"deleted": True}


@router.get("/adherence/weekly")
def weekly_adherence(current_user=Depends(get_current_user)):
    return weekly_adherence_snapshot(current_user.id)
