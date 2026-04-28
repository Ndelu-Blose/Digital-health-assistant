import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.appointment import Appointment, AppointmentStatus
from app.models.clinic import Clinic
from app.models.user import User
from app.schemas.appointments import AppointmentCreateRequest, AppointmentResponse

router = APIRouter(prefix="/appointments", tags=["appointments"])
logger = logging.getLogger(__name__)


@router.get("", response_model=list[AppointmentResponse])
def list_appointments(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Appointment).where(Appointment.user_id == current_user.id).order_by(Appointment.created_at.desc())
    ).scalars().all()
    return [AppointmentResponse.model_validate(row, from_attributes=True) for row in rows]


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clinic = db.execute(select(Clinic).where(Clinic.id == payload.clinic_id)).scalar_one_or_none()
    if not clinic:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid clinic")
    appointment = Appointment(
        id=str(uuid4()),
        user_id=current_user.id,
        clinic_id=clinic.id,
        clinic_name=clinic.name,
        clinic_email=clinic.email,
        preferred_date=payload.preferred_date.strip(),
        preferred_time=payload.preferred_time.strip(),
        reason=payload.reason.strip(),
        status=AppointmentStatus.PENDING,
    )
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    logger.info("Simulated appointment email send for appointment_id=%s clinic_email=%s", appointment.id, clinic.email)
    return AppointmentResponse.model_validate(appointment, from_attributes=True)


@router.patch("/{appointment_id}/cancel", response_model=AppointmentResponse)
def cancel_appointment(
    appointment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appointment = db.execute(
        select(Appointment).where(Appointment.id == appointment_id, Appointment.user_id == current_user.id)
    ).scalar_one_or_none()
    if not appointment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    if appointment.status in {AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED, AppointmentStatus.DECLINED}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Appointment cannot be cancelled")
    appointment.status = AppointmentStatus.CANCELLED
    db.add(appointment)
    db.commit()
    db.refresh(appointment)
    return AppointmentResponse.model_validate(appointment, from_attributes=True)
