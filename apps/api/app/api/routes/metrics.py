from fastapi import APIRouter, Depends

from app.api.deps import require_admin
from app.services.firestore_store import FirestoreStore

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/product")
def product_metrics(_=Depends(require_admin)):
    store = FirestoreStore()
    events = store.query_all(store.events)
    onboarding_complete = len(
        [
            p
            for p in store.query_all(store.profiles)
            if bool((p.get("onboarding") or {}).get("completed"))
        ]
    )
    return {
        "total_events": len(events),
        "onboarding_completed_users": onboarding_complete,
        "event_counts": {
            "symptom_checked": len([e for e in events if e.get("event_type") == "symptom_checked"]),
            "chat_message_sent": len([e for e in events if e.get("event_type") == "chat_message_sent"]),
            "medication_taken": len([e for e in events if e.get("event_type") == "medication_taken"]),
            "medication_skipped": len([e for e in events if e.get("event_type") == "medication_skipped"]),
            "appointment_created": len([e for e in events if e.get("event_type") == "appointment_created"]),
        },
    }
