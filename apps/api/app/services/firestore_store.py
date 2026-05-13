from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
import os
from uuid import uuid4

import firebase_admin
from firebase_admin import credentials, firestore
from google.api_core.exceptions import FailedPrecondition

from app.core.config import settings

logger = logging.getLogger(__name__)

_COL_USERS = "users"
_COL_TIPS = "health_tips"
_COL_SYMPTOMS = "symptom_checks"
_COL_CHAT = "chat_messages"
_COL_CLINICS = "clinics"
_COL_HOSPITALS = "hospitals"
_COL_PHARMACIES = "pharmacies"
_COL_APPOINTMENTS = "appointments"
_COL_APPOINTMENT_REQUESTS = "appointment_requests"
_COL_MEDICATIONS = "medications"
_COL_MED_LOGS = "medication_logs"
_COL_DEVICE_TOKENS = "device_tokens"
_COL_DISPATCHES = "notification_dispatches"
_COL_PROFILES = "user_profiles"
_COL_EVENTS = "health_events"
_IN_MEMORY_DB: dict[str, dict[str, dict[str, Any]]] = {
    _COL_USERS: {},
    _COL_TIPS: {},
    _COL_SYMPTOMS: {},
    _COL_CHAT: {},
    _COL_CLINICS: {},
    _COL_HOSPITALS: {},
    _COL_PHARMACIES: {},
    _COL_APPOINTMENTS: {},
    _COL_APPOINTMENT_REQUESTS: {},
    _COL_MEDICATIONS: {},
    _COL_MED_LOGS: {},
    _COL_DEVICE_TOKENS: {},
    _COL_DISPATCHES: {},
    _COL_PROFILES: {},
    _COL_EVENTS: {},
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _build_credential() -> credentials.Certificate:
    path = settings.firebase_service_account_path.strip()
    if path:
        return credentials.Certificate(path)
    raw = settings.firebase_service_account_json.strip()
    if raw:
        import json

        return credentials.Certificate(json.loads(raw))
    raise RuntimeError("Firebase credentials not configured")


def ensure_firestore() -> firestore.Client:
    if not firebase_admin._apps:
        firebase_admin.initialize_app(_build_credential())
    return firestore.client()


def _to_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if hasattr(value, "to_datetime"):
        dt = value.to_datetime()
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return now_utc()


def _doc_to_dict(doc: firestore.DocumentSnapshot) -> dict[str, Any]:
    data = doc.to_dict() or {}
    data["id"] = doc.id
    if "created_at" in data:
        data["created_at"] = _to_dt(data["created_at"])
    if "updated_at" in data:
        data["updated_at"] = _to_dt(data["updated_at"])
    if "dispatched_at" in data and data["dispatched_at"] is not None:
        data["dispatched_at"] = _to_dt(data["dispatched_at"])
    if "responded_at" in data and data["responded_at"] is not None:
        data["responded_at"] = _to_dt(data["responded_at"])
    if "occurred_at" in data and data["occurred_at"] is not None:
        data["occurred_at"] = _to_dt(data["occurred_at"])
    return data


class FirestoreStore:
    def __init__(self) -> None:
        self._memory = False
        self.db = None
        if os.getenv("PYTEST_CURRENT_TEST"):
            self._memory = True
            return
        try:
            self.db = ensure_firestore()
        except Exception:
            self._memory = True

    @property
    def users(self):
        return _COL_USERS if self._memory else self.db.collection(_COL_USERS)

    @property
    def tips(self):
        return _COL_TIPS if self._memory else self.db.collection(_COL_TIPS)

    @property
    def symptoms(self):
        return _COL_SYMPTOMS if self._memory else self.db.collection(_COL_SYMPTOMS)

    @property
    def chat(self):
        return _COL_CHAT if self._memory else self.db.collection(_COL_CHAT)

    @property
    def clinics(self):
        return _COL_CLINICS if self._memory else self.db.collection(_COL_CLINICS)

    @property
    def hospitals(self):
        return _COL_HOSPITALS if self._memory else self.db.collection(_COL_HOSPITALS)

    @property
    def pharmacies(self):
        return _COL_PHARMACIES if self._memory else self.db.collection(_COL_PHARMACIES)

    @property
    def appointments(self):
        return _COL_APPOINTMENTS if self._memory else self.db.collection(_COL_APPOINTMENTS)

    @property
    def appointment_requests(self):
        return _COL_APPOINTMENT_REQUESTS if self._memory else self.db.collection(_COL_APPOINTMENT_REQUESTS)

    @property
    def medications(self):
        return _COL_MEDICATIONS if self._memory else self.db.collection(_COL_MEDICATIONS)

    @property
    def medication_logs(self):
        return _COL_MED_LOGS if self._memory else self.db.collection(_COL_MED_LOGS)

    @property
    def device_tokens(self):
        return _COL_DEVICE_TOKENS if self._memory else self.db.collection(_COL_DEVICE_TOKENS)

    @property
    def dispatches(self):
        return _COL_DISPATCHES if self._memory else self.db.collection(_COL_DISPATCHES)

    @property
    def profiles(self):
        return _COL_PROFILES if self._memory else self.db.collection(_COL_PROFILES)

    @property
    def events(self):
        return _COL_EVENTS if self._memory else self.db.collection(_COL_EVENTS)

    def get(self, collection, doc_id: str) -> dict[str, Any] | None:
        if self._memory:
            row = _IN_MEMORY_DB[str(collection)].get(doc_id)
            return None if row is None else {"id": doc_id, **row}
        doc = collection.document(doc_id).get()
        if not doc.exists:
            return None
        return _doc_to_dict(doc)

    def set(self, collection, doc_id: str, payload: dict[str, Any], merge: bool = True) -> dict[str, Any]:
        if self._memory:
            existing = _IN_MEMORY_DB[str(collection)].get(doc_id, {})
            _IN_MEMORY_DB[str(collection)][doc_id] = ({**existing, **payload} if merge else payload)
            return {"id": doc_id, **_IN_MEMORY_DB[str(collection)][doc_id]}
        collection.document(doc_id).set(payload, merge=merge)
        return self.get(collection, doc_id) or {"id": doc_id, **payload}

    def add(self, collection, payload: dict[str, Any], doc_id: str | None = None) -> dict[str, Any]:
        if self._memory:
            key = doc_id or uuid4().hex
            _IN_MEMORY_DB[str(collection)][key] = payload
            return {"id": key, **payload}
        if doc_id:
            collection.document(doc_id).set(payload, merge=False)
            return self.get(collection, doc_id) or {"id": doc_id, **payload}
        ref = collection.document()
        ref.set(payload, merge=False)
        return self.get(collection, ref.id) or {"id": ref.id, **payload}

    def delete(self, collection, doc_id: str) -> None:
        if self._memory:
            _IN_MEMORY_DB[str(collection)].pop(doc_id, None)
            return
        collection.document(doc_id).delete()

    def query_eq(self, collection, field: str, value: Any, order_by: str | None = None, desc: bool = False, limit: int | None = None) -> list[dict[str, Any]]:
        if self._memory:
            rows = [{"id": k, **v} for k, v in _IN_MEMORY_DB[str(collection)].items() if v.get(field) == value]
            if order_by:
                rows = sorted(rows, key=lambda x: x.get(order_by, now_utc()), reverse=desc)
            return rows[:limit] if limit is not None else rows
        q = collection.where(field, "==", value)
        if order_by:
            q = q.order_by(order_by, direction=firestore.Query.DESCENDING if desc else firestore.Query.ASCENDING)
        if limit is not None:
            q = q.limit(limit)
        try:
            return [_doc_to_dict(doc) for doc in q.stream()]
        except FailedPrecondition:
            # Composite index for (field + order_by) not created yet. Fall back to filter-only
            # and sort in Python so the API stays usable while the index is being built.
            if not order_by:
                raise
            logger.warning(
                "Firestore composite index missing for collection=%s field=%s order_by=%s; "
                "falling back to client-side sort.",
                getattr(collection, "id", str(collection)),
                field,
                order_by,
            )
            fallback = collection.where(field, "==", value)
            rows = [_doc_to_dict(doc) for doc in fallback.stream()]
            rows.sort(key=lambda x: x.get(order_by) or now_utc(), reverse=desc)
            if limit is not None:
                rows = rows[:limit]
            return rows

    def query_all(self, collection, order_by: str | None = None, desc: bool = False, limit: int | None = None) -> list[dict[str, Any]]:
        if self._memory:
            rows = [{"id": k, **v} for k, v in _IN_MEMORY_DB[str(collection)].items()]
            if order_by:
                rows = sorted(rows, key=lambda x: x.get(order_by, now_utc()), reverse=desc)
            return rows[:limit] if limit is not None else rows
        q = collection
        if order_by:
            q = q.order_by(order_by, direction=firestore.Query.DESCENDING if desc else firestore.Query.ASCENDING)
        if limit is not None:
            q = q.limit(limit)
        try:
            return [_doc_to_dict(doc) for doc in q.stream()]
        except FailedPrecondition:
            if not order_by:
                raise
            logger.warning(
                "Firestore index missing for collection=%s order_by=%s; falling back to client-side sort.",
                getattr(collection, "id", str(collection)),
                order_by,
            )
            rows = [_doc_to_dict(doc) for doc in collection.stream()]
            rows.sort(key=lambda x: x.get(order_by) or now_utc(), reverse=desc)
            if limit is not None:
                rows = rows[:limit]
            return rows
