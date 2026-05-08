from datetime import datetime
from uuid import uuid4

import httpx
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.device_token import DeviceToken
from app.models.medication import Medication
from app.models.notification_dispatch import NotificationDispatch, NotificationDispatchStatus

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
MAX_RETRIES = 3


def register_device_token(db: Session, user_id: str, token: str) -> None:
    stmt = select(DeviceToken).where(DeviceToken.user_id == user_id, DeviceToken.token == token)
    existing = db.execute(stmt).scalar_one_or_none()
    if existing:
        return
    row = DeviceToken(id=str(uuid4()), user_id=user_id, token=token)
    db.add(row)
    db.commit()


def _time_key(now: datetime) -> str:
    return now.strftime("%Y-%m-%d %H:%M")


def _parse_medication_time(raw: str) -> tuple[int, int] | None:
    try:
        hour_str, minute_str = raw.strip().split(":", 1)
        hour = int(hour_str)
        minute = int(minute_str)
    except (ValueError, AttributeError):
        return None
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        return None
    return hour, minute


def _is_due(medication: Medication, now: datetime) -> bool:
    parsed = _parse_medication_time(medication.time)
    if not parsed:
        return False
    hour, minute = parsed
    return now.hour == hour and now.minute == minute


def _send_push(token: str, title: str, body: str) -> tuple[bool, str | None]:
    try:
        response = httpx.post(
            EXPO_PUSH_URL,
            json={"to": token, "title": title, "body": body, "sound": "default"},
            timeout=15.0,
        )
        response.raise_for_status()
        data = response.json()
        receipt_status = data.get("data", {}).get("status")
        if receipt_status == "ok":
            return True, None
        detail = data.get("data", {}).get("message")
        return False, str(detail or "push rejected")
    except Exception as exc:  # pragma: no cover - network/runtime variability
        return False, str(exc)


def dispatch_due_medication_reminders(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    current = now or datetime.utcnow()
    scheduled_for = _time_key(current)
    medications = db.execute(select(Medication).where(Medication.active == True)).scalars().all()  # noqa: E712
    sent = 0
    failed = 0
    skipped = 0

    for medication in medications:
        if not _is_due(medication, current):
            continue
        tokens = db.execute(select(DeviceToken).where(DeviceToken.user_id == medication.user_id)).scalars().all()
        if not tokens:
            skipped += 1
            continue

        for token_row in tokens:
            dispatch_key = f"med:{medication.id}:{token_row.id}:{scheduled_for}"
            dispatch = NotificationDispatch(
                id=str(uuid4()),
                dispatch_key=dispatch_key,
                user_id=medication.user_id,
                medication_id=medication.id,
                token=token_row.token,
                scheduled_for=scheduled_for,
                status=NotificationDispatchStatus.PENDING,
            )
            db.add(dispatch)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                skipped += 1
                continue

            ok, error = _send_push(
                token_row.token,
                "Medication reminder",
                f"Time for {medication.medicine_name} ({medication.dosage}).",
            )
            dispatch.attempts += 1
            if ok:
                dispatch.status = NotificationDispatchStatus.SENT
                dispatch.last_error = None
                sent += 1
            else:
                dispatch.status = (
                    NotificationDispatchStatus.FAILED
                    if dispatch.attempts >= MAX_RETRIES
                    else NotificationDispatchStatus.PENDING
                )
                dispatch.last_error = error
                failed += 1
            db.add(dispatch)
            db.commit()

    return {"sent": sent, "failed": failed, "skipped": skipped}


def retry_failed_dispatches(db: Session) -> dict[str, int]:
    rows = db.execute(
        select(NotificationDispatch).where(
            and_(
                NotificationDispatch.status.in_(
                    [NotificationDispatchStatus.FAILED, NotificationDispatchStatus.PENDING]
                ),
                NotificationDispatch.attempts < MAX_RETRIES,
            )
        )
    ).scalars().all()

    retried = 0
    sent = 0
    for row in rows:
        ok, error = _send_push(row.token, "Medication reminder", "Please check your due medication.")
        row.attempts += 1
        retried += 1
        if ok:
            row.status = NotificationDispatchStatus.SENT
            row.last_error = None
            sent += 1
        else:
            row.status = (
                NotificationDispatchStatus.FAILED if row.attempts >= MAX_RETRIES else NotificationDispatchStatus.PENDING
            )
            row.last_error = error
        db.add(row)
    db.commit()
    return {"retried": retried, "sent": sent}
