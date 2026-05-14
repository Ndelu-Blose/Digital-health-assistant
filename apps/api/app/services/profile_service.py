from __future__ import annotations

from app.services.event_service import log_health_event
from app.schemas.events import EventType
from app.services.firestore_store import FirestoreStore, now_utc


def _empty_profile(user_id: str) -> dict:
    now = now_utc()
    return {
        "user_id": user_id,
        "age_range": None,
        "sex_at_birth": None,
        "chronic_conditions": [],
        "allergies": [],
        "medications": [],
        "goals": [],
        "emergency_contact_name": None,
        "emergency_contact_phone": None,
        "consent_data_use": False,
        "consent_emergency_contact": False,
        "communication_preferences": {"language": "en", "contact_channel": "in_app"},
        "onboarding": {
            "current_step": 0,
            "completed_steps": [],
            "skipped_steps": [],
            "completed": False,
            "updated_at": now,
        },
        "profile_summary": "No profile details captured yet.",
        "created_at": now,
        "updated_at": now,
    }


def _build_summary(profile: dict) -> str:
    chunks: list[str] = []
    if profile.get("chronic_conditions"):
        chunks.append(f"Chronic conditions: {', '.join(profile['chronic_conditions'])}.")
    if profile.get("allergies"):
        chunks.append(f"Allergies: {', '.join(profile['allergies'])}.")
    if profile.get("goals"):
        chunks.append(f"Goals: {', '.join(profile['goals'])}.")
    language = (profile.get("communication_preferences") or {}).get("language")
    if language:
        chunks.append(f"Preferred language: {language}.")
    return " ".join(chunks) if chunks else "No profile details captured yet."


def get_or_create_profile(user_id: str) -> dict:
    store = FirestoreStore()
    existing = store.get(store.profiles, user_id)
    if existing:
        return existing
    base = _empty_profile(user_id)
    return store.set(store.profiles, user_id, base, merge=False)


def upsert_profile(user_id: str, payload: dict) -> dict:
    store = FirestoreStore()
    row = get_or_create_profile(user_id)
    updates = {k: v for k, v in payload.items() if v is not None}
    if "communication_preferences" in updates:
        merged = {**row.get("communication_preferences", {}), **updates["communication_preferences"]}
        updates["communication_preferences"] = merged
    row.update(updates)
    row["updated_at"] = now_utc()
    row["profile_summary"] = _build_summary(row)
    return store.set(store.profiles, user_id, row, merge=False)


def update_onboarding_step(user_id: str, step_key: str, completed: bool, skipped: bool, payload: dict | None = None) -> dict:
    profile = get_or_create_profile(user_id)
    if payload:
        profile = upsert_profile(user_id, payload)
    onboarding = profile.get("onboarding", {})
    completed_steps = set(onboarding.get("completed_steps", []))
    skipped_steps = set(onboarding.get("skipped_steps", []))
    if completed:
        completed_steps.add(step_key)
        skipped_steps.discard(step_key)
    if skipped:
        skipped_steps.add(step_key)
        completed_steps.discard(step_key)
    onboarding["completed_steps"] = sorted(completed_steps)
    onboarding["skipped_steps"] = sorted(skipped_steps)
    onboarding["current_step"] = len(onboarding["completed_steps"]) + len(onboarding["skipped_steps"])
    onboarding["completed"] = len(onboarding["completed_steps"]) >= 4
    onboarding["updated_at"] = now_utc()
    profile["onboarding"] = onboarding
    profile["updated_at"] = now_utc()
    store = FirestoreStore()
    saved = store.set(store.profiles, user_id, profile, merge=False)
    log_health_event(
        user_id,
        EventType.ONBOARDING_STEP_UPDATED,
        {"step_key": step_key, "completed": completed, "skipped": skipped},
    )
    return saved
