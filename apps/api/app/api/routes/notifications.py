from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.notifications import (
    DispatchMedicationRemindersResponse,
    RegisterDeviceRequest,
    RegisterDeviceResponse,
    RetryNotificationDispatchesResponse,
)
from app.services.notifications_service import dispatch_due_medication_reminders, register_device_token, retry_failed_dispatches

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("/register-device", response_model=RegisterDeviceResponse)
def register_device(
    payload: RegisterDeviceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    register_device_token(db, current_user.id, payload.token.strip())
    return RegisterDeviceResponse()


@router.post("/dispatch-medication-reminders", response_model=DispatchMedicationRemindersResponse)
def dispatch_medication_reminders(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    result = dispatch_due_medication_reminders(db)
    return DispatchMedicationRemindersResponse(**result)


@router.post("/retry-dispatches", response_model=RetryNotificationDispatchesResponse)
def retry_dispatches(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    result = retry_failed_dispatches(db)
    return RetryNotificationDispatchesResponse(**result)
