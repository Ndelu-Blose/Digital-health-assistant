import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.core.config import settings
from app.services.notifications_service import dispatch_due_medication_reminders, retry_failed_dispatches

logger = logging.getLogger(__name__)

SCHEDULER_JOB_ID = "dispatch_medication_reminders"
_scheduler: BackgroundScheduler | None = None


def _run_dispatch_cycle() -> None:
    try:
        dispatch_result = dispatch_due_medication_reminders()
        retry_result = retry_failed_dispatches()
        logger.info(
            "Reminder scheduler cycle complete dispatch=%s retry=%s",
            dispatch_result,
            retry_result,
        )
    except Exception:  # pragma: no cover - defensive guard for background job
        logger.exception("Reminder scheduler cycle failed")


def start_reminder_scheduler() -> None:
    global _scheduler
    if not settings.reminders_scheduler_enabled:
        logger.info("Reminder scheduler is disabled via configuration")
        return
    if _scheduler and _scheduler.running:
        return

    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _run_dispatch_cycle,
        trigger=IntervalTrigger(seconds=settings.reminders_scheduler_interval_seconds),
        id=SCHEDULER_JOB_ID,
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info(
        "Reminder scheduler started interval_seconds=%s",
        settings.reminders_scheduler_interval_seconds,
    )


def stop_reminder_scheduler() -> None:
    global _scheduler
    if not _scheduler:
        return
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Reminder scheduler stopped")
    _scheduler = None
