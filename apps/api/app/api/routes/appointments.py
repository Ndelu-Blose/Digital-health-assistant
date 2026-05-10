import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.schemas.events import EventType
from app.schemas.appointments import AppointmentCreateRequest, AppointmentResponse
from app.services.event_service import log_health_event
from app.services.firestore_repositories import (
    create_appointment as create_appointment_repo,
    get_clinic,
    list_appointments as list_appointments_repo,
    update_appointment_status,
)

router = APIRouter(prefix="/appointments", tags=["appointments"])
logger = logging.getLogger(__name__)


@router.get("", response_model=list[AppointmentResponse])
def list_appointments(current_user=Depends(get_current_user)):
    rows = list_appointments_repo(current_user.id)
    return [AppointmentResponse(**row) for row in rows]


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreateRequest,
    current_user=Depends(get_current_user),
):
    preferred_datetime = datetime.fromisoformat(f"{payload.preferred_date}T{payload.preferred_time}")
    if preferred_datetime <= datetime.now():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Preferred appointment must be in the future")
    clinic = get_clinic(payload.clinic_id)
    if not clinic:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid clinic")
    appointment = create_appointment_repo(current_user.id, clinic, payload.model_dump())
    log_health_event(
        current_user.id,
        EventType.APPOINTMENT_CREATED,
        {"appointment_id": appointment["id"], "clinic_name": appointment.get("clinic_name", "")},
    )
    logger.info("Simulated appointment email send for appointment_id=%s clinic_email=%s", appointment["id"], clinic.get("email"))
    return AppointmentResponse(**appointment)


@router.patch("/{appointment_id}/cancel", response_model=AppointmentResponse)
def cancel_appointment(
    appointment_id: str,
    current_user=Depends(get_current_user),
):
    appointments = list_appointments_repo(current_user.id)
    appointment = next((a for a in appointments if a["id"] == appointment_id), None)
    if not appointment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    if str(appointment.get("status", "")).lower() in {"confirmed", "cancelled", "declined"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Appointment cannot be cancelled")
    updated = update_appointment_status(appointment_id, "cancelled")
    log_health_event(
        current_user.id,
        EventType.APPOINTMENT_CANCELLED,
        {"appointment_id": appointment_id, "summary": "Appointment cancelled by user"},
    )
    return AppointmentResponse(**updated)
