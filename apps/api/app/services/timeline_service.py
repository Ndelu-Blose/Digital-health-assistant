from __future__ import annotations

from datetime import datetime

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


def _matches_filters(item: dict, category: str | None, start: datetime | None, end: datetime | None) -> bool:
    if category and str(item.get("category", "")).lower() != category.strip().lower():
        return False
    occurred_at = item.get("occurred_at")
    if isinstance(occurred_at, datetime):
        if start and occurred_at < start:
            return False
        if end and occurred_at > end:
            return False
    return True


def fetch_timeline(user_id: str, category: str | None = None, start: datetime | None = None, end: datetime | None = None) -> list[dict]:
    events = list_events(user_id)
    filtered = [e for e in events if _matches_filters(e, category, start, end)]
    out: list[dict] = []
    for row in filtered:
        event_type = str(row.get("event_type", ""))
        metadata = row.get("metadata", {}) or {}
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
    return out
