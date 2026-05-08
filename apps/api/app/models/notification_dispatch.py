import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NotificationDispatchStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    SKIPPED = "skipped"


class NotificationDispatch(Base):
    __tablename__ = "notification_dispatches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dispatch_key: Mapped[str] = mapped_column(String(220), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id"), nullable=False, index=True)
    medication_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("medications.id"), nullable=True, index=True)
    token: Mapped[str] = mapped_column(Text, nullable=False)
    scheduled_for: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[NotificationDispatchStatus] = mapped_column(
        Enum(NotificationDispatchStatus), nullable=False, default=NotificationDispatchStatus.PENDING
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
