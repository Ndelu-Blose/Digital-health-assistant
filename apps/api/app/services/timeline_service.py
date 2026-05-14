from __future__ import annotations

from datetime import datetime, timezone

from app.services.event_service import list_events

EVENT_TITLES: dict[str, str] = {
    "symptom_checked": "Symptom check completed",
    "chat_message_sent": "Chat message sent",
    "appointment_created": "Appointment requested",
    "appointment_cancelled": "Appointment cancelled",
    "medication_created": "Medication added",
    "medication_taken": "Medication taken",
    "medication_skipped": "Medication skipped",
    "onboarding_step_updated": "Onboarding updated",
}


def _occurred_at_utc(item: dict) -> datetime | None:
    """Normalize Firestore / JSON / in-memory shapes for timeline date filters."""
    raw = item.get("occurred_at")
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if hasattr(raw, "to_datetime"):
        dt = raw.to_datetime()
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _matches_filters(item: dict, category: str | None, start: datetime | None, end: datetime | None) -> bool:
    if category and str(item.get("category", "")).lower() != category.strip().lower():
        return False
    if not start and not end:
        return True
    occurred_at = _occurred_at_utc(item)
    if occurred_at is None:
        return False
    occurred_at = _as_utc(occurred_at)
    if start is not None and occurred_at < _as_utc(start):
        return False
    if end is not None and occurred_at > _as_utc(end):
        return False
    return True


def _annotate_symptom_booking_follow_up(rows: list[dict]) -> None:
    """Mark symptom rows when an appointment (request or legacy) referenced the same symptom_check_id."""
    linked: set[str] = set()
    for row in rows:
        if row.get("event_type") != "appointment_created":
            continue
        md = row.get("metadata") or {}
        sid = md.get("symptom_check_id")
        if isinstance(sid, str) and sid.strip():
            linked.add(sid.strip())
    for row in rows:
        if row.get("event_type") != "symptom_checked":
            continue
        md = dict(row.get("metadata") or {})
        sid = md.get("symptom_check_id")
        if isinstance(sid, str) and sid.strip():
            md["booked_follow_up"] = sid.strip() in linked
        row["metadata"] = md


def fetch_timeline(user_id: str, category: str | None = None, start: datetime | None = None, end: datetime | None = None) -> list[dict]:
    """
    Intended pipeline: other routes call `log_health_event` → rows in `health_events` → this reads
    recent events for `user_id`, applies optional category / date filters, and maps `event_type` to titles.
    """
    events = list_events(user_id)
    filtered = [e for e in events if _matches_filters(e, category, start, end)]
    out: list[dict] = []
    for row in filtered:
        event_type = str(row.get("event_type", ""))
        metadata = dict(row.get("metadata") or {})
        out.append(
            {
                "id": row["id"],
                "event_type": event_type,
                "category": row.get("category", "general"),
                "occurred_at": row.get("occurred_at"),
                "title": EVENT_TITLES.get(event_type, "Health event"),
                "summary": str(metadata.get("summary") or metadata.get("message") or EVENT_TITLES.get(event_type, "Health event")),
                "metadata": metadata,
            }
        )
    _annotate_symptom_booking_follow_up(out)
    return out
