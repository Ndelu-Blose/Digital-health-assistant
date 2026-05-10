from __future__ import annotations

from app.services.event_service import list_events


def weekly_adherence_snapshot(user_id: str) -> dict:
    events = list_events(user_id)
    taken = [e for e in events if e.get("event_type") == "medication_taken"]
    skipped = [e for e in events if e.get("event_type") == "medication_skipped"]
    streak_days = max(0, len(taken) - len(skipped))
    badges: list[str] = []
    if streak_days >= 3:
        badges.append("consistency_bronze")
    if streak_days >= 7:
        badges.append("consistency_silver")
    if streak_days >= 14:
        badges.append("consistency_gold")
    return {
        "weekly_goal": 7,
        "completed": len(taken),
        "skipped": len(skipped),
        "streak_days": streak_days,
        "streak_recovery_available": len(skipped) > 0,
        "badges": badges,
    }
