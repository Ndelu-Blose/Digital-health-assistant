from datetime import date
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.medication import Medication
from app.models.medication_log import MedicationLog, MedicationLogAction
from app.models.user import User
from app.schemas.medications import MedicationCreateRequest, MedicationResponse, MedicationUpdateRequest, MedicationWithStreakResponse

router = APIRouter(prefix="/medications", tags=["medications"])


def _get_streak_days(db: Session, medication_id: str, user_id: str) -> int:
    logs = db.execute(
        select(MedicationLog)
        .where(
            MedicationLog.medication_id == medication_id,
            MedicationLog.user_id == user_id,
            MedicationLog.action == MedicationLogAction.TAKEN,
        )
        .order_by(MedicationLog.date.desc())
    ).scalars().all()
    if not logs:
        return 0
    taken_dates = {item.date for item in logs}
    streak = 0
    cursor = date.today()
    while cursor.isoformat() in taken_dates:
        streak += 1
        cursor = date.fromordinal(cursor.toordinal() - 1)
    return streak


@router.get("", response_model=list[MedicationWithStreakResponse])
def list_medications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Medication).where(Medication.user_id == current_user.id).order_by(Medication.created_at.desc())
    ).scalars().all()
    result: list[MedicationWithStreakResponse] = []
    for med in rows:
        result.append(
            MedicationWithStreakResponse(
                medication=MedicationResponse.model_validate(med, from_attributes=True),
                streak_days=_get_streak_days(db, med.id, current_user.id),
            )
        )
    return result


@router.post("", response_model=MedicationResponse, status_code=status.HTTP_201_CREATED)
def create_medication(
    payload: MedicationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    med = Medication(id=str(uuid4()), user_id=current_user.id, **payload.model_dump())
    db.add(med)
    db.commit()
    db.refresh(med)
    return MedicationResponse.model_validate(med, from_attributes=True)


@router.patch("/{medication_id}", response_model=MedicationResponse)
def update_medication(
    medication_id: str,
    payload: MedicationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    med = db.execute(
        select(Medication).where(Medication.id == medication_id, Medication.user_id == current_user.id)
    ).scalar_one_or_none()
    if not med:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(med, key, value)
    db.add(med)
    db.commit()
    db.refresh(med)
    return MedicationResponse.model_validate(med, from_attributes=True)


def _mark_action(db: Session, medication_id: str, user_id: str, action: MedicationLogAction) -> MedicationWithStreakResponse:
    med = db.execute(select(Medication).where(Medication.id == medication_id, Medication.user_id == user_id)).scalar_one_or_none()
    if not med:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication not found")
    today = date.today().isoformat()
    existing = db.execute(
        select(MedicationLog).where(
            MedicationLog.medication_id == medication_id,
            MedicationLog.user_id == user_id,
            MedicationLog.date == today,
        )
    ).scalar_one_or_none()
    if existing:
        existing.action = action
        db.add(existing)
    else:
        db.add(
            MedicationLog(
                id=str(uuid4()),
                medication_id=medication_id,
                user_id=user_id,
                date=today,
                action=action,
            )
        )
    db.commit()
    db.refresh(med)
    return MedicationWithStreakResponse(
        medication=MedicationResponse.model_validate(med, from_attributes=True),
        streak_days=_get_streak_days(db, med.id, user_id),
    )


@router.patch("/{medication_id}/taken", response_model=MedicationWithStreakResponse)
def mark_taken(medication_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _mark_action(db, medication_id, current_user.id, MedicationLogAction.TAKEN)


@router.patch("/{medication_id}/skipped", response_model=MedicationWithStreakResponse)
def mark_skipped(medication_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _mark_action(db, medication_id, current_user.id, MedicationLogAction.SKIPPED)


@router.delete("/{medication_id}")
def delete_medication(medication_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    med = db.execute(
        select(Medication).where(Medication.id == medication_id, Medication.user_id == current_user.id)
    ).scalar_one_or_none()
    if not med:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medication not found")
    db.execute(select(MedicationLog).where(MedicationLog.medication_id == medication_id))
    logs = db.execute(
        select(MedicationLog).where(MedicationLog.medication_id == medication_id, MedicationLog.user_id == current_user.id)
    ).scalars().all()
    for item in logs:
        db.delete(item)
    db.delete(med)
    db.commit()
    return {"deleted": True}
