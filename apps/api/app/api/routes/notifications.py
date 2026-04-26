from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.notifications import RegisterDeviceRequest, RegisterDeviceResponse
from app.services.notifications_service import register_device_token

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.post("/register-device", response_model=RegisterDeviceResponse)
def register_device(
    payload: RegisterDeviceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    register_device_token(db, current_user.id, payload.token.strip())
    return RegisterDeviceResponse()
