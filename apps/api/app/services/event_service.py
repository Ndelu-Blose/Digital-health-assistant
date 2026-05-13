from __future__ import annotations

from datetime import datetime

from app.schemas.events import EventType
from app.services.firestore_store import FirestoreStore, now_utc

EVENT_CATEGORY_MAP: dict[EventType, str] = {
    EventType.SYMPTOM_CHECKED: "symptoms",
    EventType.CHAT_MESSAGE_SENT: "chat",
    EventType.APPOINTMENT_CREATED: "appointments",
    EventType.APPOINTMENT_CANCELLED: "appointments",
    EventType.MEDICATION_CREATED: "medications",
    EventType.MEDICATION_TAKEN: "medications",
    EventType.MEDICATION_SKIPPED: "medications",
    EventType.ONBOARDING_STEP_UPDATED: "onboarding",
}


def log_health_event(user_id: str, event_type: EventType, metadata: dict | None = None, occurred_at: datetime | None = None) -> dict:
    store = FirestoreStore()
    row = {
        "user_id": user_id,
        "event_type": event_type.value,
        "category": EVENT_CATEGORY_MAP[event_type],
        "metadata": metadata or {},
        "occurred_at": occurred_at or now_utc(),
        "created_at": now_utc(),
    }
    return store.add(store.events, row)


def list_events(user_id: str, *, limit: int = 500) -> list[dict]:
    """Recent health_events for a user, newest first (capped for latency)."""
    store = FirestoreStore()
    return store.query_eq(store.events, "user_id", user_id, order_by="occurred_at", desc=True, limit=limit)
