from __future__ import annotations

from app.schemas.dashboard import AdaptiveCard
from app.services.event_service import list_events
from app.services.firestore_repositories import list_appointments, list_medications


def calculate_care_plan_score(user_id: str) -> tuple[int, list[AdaptiveCard]]:
    events = list_events(user_id)
    appointments = list_appointments(user_id)
    meds = list_medications(user_id)

    score = 100
    pending_appointments = [x for x in appointments if str(x.get("status", "")).lower() == "pending"]
    if pending_appointments:
        score -= min(25, len(pending_appointments) * 8)

    active_meds = [x for x in meds if bool(x.get("active", True))]
    skipped_actions = [e for e in events if e.get("event_type") == "medication_skipped"]
    if active_meds:
        score -= min(20, len(skipped_actions) * 3)

    urgent_symptoms = [
        e
        for e in events
        if e.get("event_type") == "symptom_checked"
        and str((e.get("metadata") or {}).get("urgency_level", "")).lower()
        in {"emergency", "same_day_clinic", "urgent"}
    ]
    if urgent_symptoms:
        score -= 30

    score = max(0, score)
    cards: list[AdaptiveCard] = []
    if urgent_symptoms:
        cards.append(
            AdaptiveCard(
                key="risk_watch",
                title="Risk watch",
                body="Recent symptom checks indicate elevated risk. Escalate care if symptoms persist.",
                cta_label="Find a clinic",
                cta_target="Clinics",
                urgency="high",
            )
        )
    if pending_appointments:
        cards.append(
            AdaptiveCard(
                key="care_continuity",
                title="Care continuity",
                body=f"You have {len(pending_appointments)} pending appointment request(s).",
                cta_label="View appointments",
                cta_target="Appointments",
                urgency="medium",
            )
        )
    if active_meds:
        cards.append(
            AdaptiveCard(
                key="med_pulse",
                title="Medication pulse",
                body=f"{len(active_meds)} active medication routine(s) being tracked.",
                cta_label="Open medications",
                cta_target="Medications",
                urgency="low",
            )
        )
    if not cards:
        cards.append(
            AdaptiveCard(
                key="top_action",
                title="Top action for today",
                body="Run a quick symptom check to keep your care plan up to date.",
                cta_label="Check symptoms",
                cta_target="Symptoms",
                urgency="low",
            )
        )
    return score, cards
