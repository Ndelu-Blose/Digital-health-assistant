from fastapi import APIRouter, Depends
from app.api.deps import get_current_user, require_admin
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
    current_user=Depends(get_current_user),
):
    register_device_token(current_user.id, payload.token.strip())
    return RegisterDeviceResponse()


@router.post("/dispatch-medication-reminders", response_model=DispatchMedicationRemindersResponse)
def dispatch_medication_reminders(
    _admin=Depends(require_admin),
):
    result = dispatch_due_medication_reminders()
    return DispatchMedicationRemindersResponse(**result)


@router.post("/retry-dispatches", response_model=RetryNotificationDispatchesResponse)
def retry_dispatches(
    _admin=Depends(require_admin),
):
    result = retry_failed_dispatches()
    return RetryNotificationDispatchesResponse(**result)
