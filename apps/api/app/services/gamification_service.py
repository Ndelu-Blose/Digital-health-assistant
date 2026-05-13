from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.services.event_service import list_events

UTC = timezone.utc
ADHERENCE_TZ = ZoneInfo("Africa/Johannesburg")


def _parse_occurred_at(raw: object) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(UTC) if raw.tzinfo else raw.replace(tzinfo=UTC)
    if isinstance(raw, str):
        try:
            cleaned = raw.replace("Z", "+00:00")
            dt = datetime.fromisoformat(cleaned)
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            return None
    if hasattr(raw, "to_datetime"):
        dt = raw.to_datetime()  # type: ignore[no-untyped-call]
        if isinstance(dt, datetime):
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    return None


def weekly_adherence_snapshot(user_id: str, *, reference_time: datetime | None = None) -> dict:
    """Rolling 7-day calendar window in **Africa/Johannesburg**; streak uses consecutive local days with ≥1 taken, ending today in that zone.

    ``reference_time`` is an instant in time (timezone-aware or assumed UTC); window and streak use its projection into Johannesburg local dates.

    ``reference_time`` fixes "now" for tests; production callers omit it.
    """
    events = list_events(user_id)
    now_utc = reference_time if reference_time is not None else datetime.now(UTC)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=UTC)
    else:
        now_utc = now_utc.astimezone(UTC)
    now_local = now_utc.astimezone(ADHERENCE_TZ)
    today_local = now_local.date()
    window_start = today_local - timedelta(days=6)

    taken_days_window: set[str] = set()
    skipped_in_window = 0
    taken_days_all: set[str] = set()

    for e in events:
        et = e.get("event_type")
        if et not in ("medication_taken", "medication_skipped"):
            continue
        dt = _parse_occurred_at(e.get("occurred_at"))
        if dt is None:
            continue
        d_local = dt.astimezone(ADHERENCE_TZ).date()
        day = d_local.isoformat()
        if et == "medication_taken":
            taken_days_all.add(day)
            if window_start <= d_local <= today_local:
                taken_days_window.add(day)
        elif et == "medication_skipped" and window_start <= d_local <= today_local:
            skipped_in_window += 1

    streak_days = 0
    cursor = today_local
    while cursor.isoformat() in taken_days_all:
        streak_days += 1
        cursor -= timedelta(days=1)

    badges: list[str] = []
    if streak_days >= 3:
        badges.append("consistency_bronze")
    if streak_days >= 7:
        badges.append("consistency_silver")
    if streak_days >= 14:
        badges.append("consistency_gold")

    return {
        "weekly_goal": 7,
        "completed": len(taken_days_window),
        "skipped": skipped_in_window,
        "streak_days": streak_days,
        "streak_recovery_available": skipped_in_window > 0,
        "badges": badges,
    }
