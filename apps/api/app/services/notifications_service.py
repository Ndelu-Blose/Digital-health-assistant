from datetime import datetime

import httpx
from app.services.firestore_store import FirestoreStore, now_utc

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
MAX_RETRIES = 3
STALE_TOKEN_CODES = {
    "devicenotregistered",
    "messageratetoomanyrequests",
    "mismatchsenderid",
    "invalidcredentials",
}


def register_device_token(user_id: str, token: str) -> None:
    store = FirestoreStore()
    existing = store.query_eq(store.device_tokens, "token", token, limit=5)
    if any(row.get("user_id") == user_id for row in existing):
        return
    store.add(
        store.device_tokens,
        {"user_id": user_id, "token": token, "created_at": now_utc()},
    )


def _time_key(now: datetime) -> str:
    return now.strftime("%Y-%m-%d %H:%M")


def _parse_medication_time(raw: str) -> tuple[int, int] | None:
    try:
        hour_str, minute_str = raw.strip().split(":", 1)
        hour = int(hour_str)
        minute = int(minute_str)
    except (ValueError, AttributeError):
        return None
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        return None
    return hour, minute


def _is_due(medication: dict, now: datetime) -> bool:
    parsed = _parse_medication_time(str(medication.get("time", "")))
    if not parsed:
        return False
    hour, minute = parsed
    return now.hour == hour and now.minute == minute


def _classify_stale_token(error_code: str | None, error_message: str | None) -> bool:
    code = (error_code or "").strip().lower()
    message = (error_message or "").strip().lower()
    if code in STALE_TOKEN_CODES:
        return True
    return "not registered" in message or "device not registered" in message


def _send_push(token: str, title: str, body: str) -> dict[str, object]:
    try:
        response = httpx.post(
            EXPO_PUSH_URL,
            json={"to": token, "title": title, "body": body, "sound": "default"},
            timeout=15.0,
        )
        response.raise_for_status()
        data = response.json()
        entry = data.get("data", {})
        receipt_status = entry.get("status")
        if receipt_status == "ok":
            return {"ok": True, "error": None, "error_code": None, "stale_token": False}
        detail = str(entry.get("message") or "push rejected")
        error_code = str(entry.get("details", {}).get("error") or "")
        return {
            "ok": False,
            "error": detail,
            "error_code": error_code or None,
            "stale_token": _classify_stale_token(error_code, detail),
        }
    except Exception as exc:  # pragma: no cover - network/runtime variability
        return {"ok": False, "error": str(exc), "error_code": "network_error", "stale_token": False}


def dispatch_due_medication_reminders(*, now: datetime | None = None) -> dict[str, int]:
    store = FirestoreStore()
    current = now or datetime.utcnow()
    scheduled_for = _time_key(current)
    medications = [m for m in store.query_all(store.medications) if bool(m.get("active", True))]
    sent = 0
    failed = 0
    skipped = 0

    for medication in medications:
        if not _is_due(medication, current):
            continue
        tokens = store.query_eq(store.device_tokens, "user_id", medication["user_id"])
        if not tokens:
            skipped += 1
            continue

        for token_row in tokens:
            dispatch_key = f"med:{medication['id']}:{token_row['id']}:{scheduled_for}"
            existing = store.query_eq(store.dispatches, "dispatch_key", dispatch_key, limit=1)
            if existing:
                skipped += 1
                continue
            dispatch = {
                "dispatch_key": dispatch_key,
                "user_id": medication["user_id"],
                "medication_id": medication["id"],
                "token": token_row["token"],
                "scheduled_for": scheduled_for,
                "status": "pending",
                "attempts": 0,
                "stale_token": False,
                "created_at": now_utc(),
                "updated_at": now_utc(),
            }
            dispatch = store.add(store.dispatches, dispatch)

            result = _send_push(
                token_row["token"],
                "Medication reminder",
                f"Time for {medication['medicine_name']} ({medication['dosage']}).",
            )
            attempts = int(dispatch.get("attempts", 0)) + 1
            if bool(result["ok"]):
                dispatch.update(
                    {
                        "attempts": attempts,
                        "status": "sent",
                        "dispatched_at": now_utc(),
                        "last_error_code": None,
                        "last_error": None,
                        "updated_at": now_utc(),
                    }
                )
                sent += 1
            else:
                stale_token = bool(result["stale_token"])
                status = "skipped" if stale_token else ("failed" if attempts >= MAX_RETRIES else "pending")
                dispatch.update(
                    {
                        "attempts": attempts,
                        "status": status,
                        "stale_token": stale_token,
                        "last_error_code": str(result["error_code"]) if result["error_code"] else None,
                        "last_error": str(result["error"]) if result["error"] else "push rejected",
                        "updated_at": now_utc(),
                    }
                )
                if stale_token:
                    store.delete(store.device_tokens, token_row["id"])
                failed += 1
            store.set(store.dispatches, dispatch["id"], dispatch)

    return {"sent": sent, "failed": failed, "skipped": skipped}


def retry_failed_dispatches() -> dict[str, int]:
    store = FirestoreStore()
    rows = [
        row
        for row in store.query_all(store.dispatches)
        if row.get("status") in {"failed", "pending"}
        and int(row.get("attempts", 0)) < MAX_RETRIES
        and not bool(row.get("stale_token", False))
    ]

    retried = 0
    sent = 0
    for row in rows:
        result = _send_push(str(row.get("token", "")), "Medication reminder", "Please check your due medication.")
        attempts = int(row.get("attempts", 0)) + 1
        retried += 1
        if bool(result["ok"]):
            row.update(
                {
                    "attempts": attempts,
                    "status": "sent",
                    "dispatched_at": now_utc(),
                    "last_error_code": None,
                    "last_error": None,
                    "updated_at": now_utc(),
                }
            )
            sent += 1
        else:
            stale_token = bool(result["stale_token"])
            row.update(
                {
                    "attempts": attempts,
                    "stale_token": stale_token,
                    "status": "skipped" if stale_token else ("failed" if attempts >= MAX_RETRIES else "pending"),
                    "last_error_code": str(result["error_code"]) if result["error_code"] else None,
                    "last_error": str(result["error"]) if result["error"] else "push rejected",
                    "updated_at": now_utc(),
                }
            )
            if stale_token:
                toks = store.query_eq(store.device_tokens, "token", row["token"])
                for tok in toks:
                    if tok.get("user_id") == row.get("user_id"):
                        store.delete(store.device_tokens, tok["id"])
        store.set(store.dispatches, row["id"], row)
    return {"retried": retried, "sent": sent}
