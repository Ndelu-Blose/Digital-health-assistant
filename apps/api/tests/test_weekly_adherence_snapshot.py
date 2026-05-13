"""Regression tests for ``weekly_adherence_snapshot`` (medication adherence weekly card).

Calendar days and the rolling window use **Africa/Johannesburg** (SAST, UTC+2, no DST).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.schemas.events import EventType
from app.services.event_service import log_health_event
from app.services.gamification_service import weekly_adherence_snapshot

UTC = timezone.utc


def _ref_wednesday_may_13() -> datetime:
    """Fixed \"now\" (UTC instant) so local date in Johannesburg is 2026-05-13."""
    return datetime(2026, 5, 13, 14, 30, 0, tzinfo=UTC)


def _utc_noon_on(ref: datetime, *, days_from_ref: int) -> datetime:
    """Calendar day offset from ref's **UTC** date at 12:00 UTC (same local SAST date when offset is 0)."""
    d = ref.date() + timedelta(days=days_from_ref)
    return datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=UTC)


def test_distinct_taken_days_counted_once() -> None:
    """Multiple taken logs on the same UTC day contribute one adherence day."""
    user_id = "adh_distinct_days"
    ref = _ref_wednesday_may_13()
    log_health_event(
        user_id,
        EventType.MEDICATION_TAKEN,
        {"medication_id": "a", "summary": "a"},
        occurred_at=_utc_noon_on(ref, days_from_ref=0).replace(hour=8, minute=0),
    )
    log_health_event(
        user_id,
        EventType.MEDICATION_TAKEN,
        {"medication_id": "b", "summary": "b"},
        occurred_at=_utc_noon_on(ref, days_from_ref=0).replace(hour=20, minute=0),
    )
    out = weekly_adherence_snapshot(user_id, reference_time=ref)
    assert out["completed"] == 1
    assert out["weekly_goal"] == 7


def test_seven_day_window_excludes_day_before_window_start() -> None:
    """Window is ref date minus 6 days through ref date (7 inclusive UTC days)."""
    user_id = "adh_window"
    ref = _ref_wednesday_may_13()
    # May 7 = first day in window; May 6 is one day before window_start
    outside = _utc_noon_on(ref, days_from_ref=-7)
    inside = _utc_noon_on(ref, days_from_ref=-6)
    assert outside.date().isoformat() == "2026-05-06"
    assert inside.date().isoformat() == "2026-05-07"

    log_health_event(user_id, EventType.MEDICATION_TAKEN, {"summary": "outside"}, occurred_at=outside)
    log_health_event(user_id, EventType.MEDICATION_TAKEN, {"summary": "inside"}, occurred_at=inside)

    out = weekly_adherence_snapshot(user_id, reference_time=ref)
    assert out["completed"] == 1


def test_skipped_does_not_count_as_taken() -> None:
    user_id = "adh_skip_not_taken"
    ref = _ref_wednesday_may_13()
    log_health_event(user_id, EventType.MEDICATION_SKIPPED, {"summary": "skip"}, occurred_at=_utc_noon_on(ref, days_from_ref=-1))
    out = weekly_adherence_snapshot(user_id, reference_time=ref)
    assert out["completed"] == 0
    assert out["skipped"] == 1
    assert out["streak_days"] == 0


def test_streak_increments_consecutive_taken_days() -> None:
    user_id = "adh_streak_consecutive"
    ref = _ref_wednesday_may_13()
    for days_ago in (0, 1, 2):
        log_health_event(
            user_id,
            EventType.MEDICATION_TAKEN,
            {"summary": f"d{days_ago}"},
            occurred_at=_utc_noon_on(ref, days_from_ref=-days_ago),
        )
    out = weekly_adherence_snapshot(user_id, reference_time=ref)
    assert out["streak_days"] == 3
    assert out["completed"] == 3


def test_missing_day_breaks_streak() -> None:
    user_id = "adh_streak_gap"
    ref = _ref_wednesday_may_13()
    # Today and two days ago, but not yesterday → streak ends at 1
    log_health_event(user_id, EventType.MEDICATION_TAKEN, {"summary": "today"}, occurred_at=_utc_noon_on(ref, days_from_ref=0))
    log_health_event(
        user_id,
        EventType.MEDICATION_TAKEN,
        {"summary": "two_days_ago"},
        occurred_at=_utc_noon_on(ref, days_from_ref=-2),
    )
    out = weekly_adherence_snapshot(user_id, reference_time=ref)
    assert out["streak_days"] == 1


def test_two_medications_same_day_one_adherence_day() -> None:
    """Same calendar day, different meds → one day toward weekly completed."""
    user_id = "adh_two_meds"
    ref = _ref_wednesday_may_13()
    day = _utc_noon_on(ref, days_from_ref=-3)
    log_health_event(user_id, EventType.MEDICATION_TAKEN, {"medication_id": "m1", "summary": "m1"}, occurred_at=day.replace(hour=9))
    log_health_event(user_id, EventType.MEDICATION_TAKEN, {"medication_id": "m2", "summary": "m2"}, occurred_at=day.replace(hour=21))
    out = weekly_adherence_snapshot(user_id, reference_time=ref)
    assert out["completed"] == 1


def test_johannesburg_date_bucket_for_late_utc_evening() -> None:
    """UTC time after 22:00 can fall on the next **local** SAST calendar day (UTC+2)."""
    user_id = "adh_jhb_boundary"
    ref = datetime(2026, 5, 13, 14, 30, 0, tzinfo=UTC)
    # 2026-05-12 23:30 UTC → 2026-05-13 01:30 SAST → adherence day is May 13 local
    log_health_event(
        user_id,
        EventType.MEDICATION_TAKEN,
        {"summary": "late utc"},
        occurred_at=datetime(2026, 5, 12, 23, 30, 0, tzinfo=UTC),
    )
    out = weekly_adherence_snapshot(user_id, reference_time=ref)
    assert out["completed"] == 1
    # Streak counts from local "today" (May 13); dose attributed to May 13 local → streak 1.
    # If bucketed as UTC May 12 only, ref May 13 UTC would yield streak 0.
    assert out["streak_days"] == 1
