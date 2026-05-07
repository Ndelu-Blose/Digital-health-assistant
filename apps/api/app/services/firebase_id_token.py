"""Verify Firebase Auth ID tokens from the mobile app (firebase-admin)."""

import json
from pathlib import Path

import firebase_admin
from firebase_admin import auth, credentials

from app.core.config import settings


def _build_credential() -> credentials.Certificate:
    path = settings.firebase_service_account_path.strip()
    if path:
        return credentials.Certificate(Path(path).expanduser())
    raw = settings.firebase_service_account_json.strip()
    if not raw:
        raise RuntimeError("Firebase credentials are not configured")
    return credentials.Certificate(json.loads(raw))


def ensure_firebase_app() -> None:
    if firebase_admin._apps:
        return
    firebase_admin.initialize_app(_build_credential())


def verify_firebase_id_token(id_token: str) -> dict[str, object]:
    ensure_firebase_app()
    return auth.verify_id_token(id_token)
