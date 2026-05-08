import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MedicationLogAction(str, enum.Enum):
    TAKEN = "taken"
    SKIPPED = "skipped"


class MedicationLog(Base):
    __tablename__ = "medication_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    medication_id: Mapped[str] = mapped_column(String(36), ForeignKey("medications.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id"), nullable=False, index=True)
    date: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    action: Mapped[MedicationLogAction] = mapped_column(Enum(MedicationLogAction), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
