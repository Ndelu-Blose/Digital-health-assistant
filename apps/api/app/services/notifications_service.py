from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.device_token import DeviceToken


def register_device_token(db: Session, user_id: str, token: str) -> None:
    stmt = select(DeviceToken).where(DeviceToken.user_id == user_id, DeviceToken.token == token)
    existing = db.execute(stmt).scalar_one_or_none()
    if existing:
        return
    row = DeviceToken(id=str(uuid4()), user_id=user_id, token=token)
    db.add(row)
    db.commit()
