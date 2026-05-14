"""
Single-record checks for healthcare facility rows before Firestore import / upsert.

**Data policy:** do not seed healthcare with generated suburb/name clones. Add facilities only
through `apps/api/data/verified_facilities.seed.json` (plus `upsert_verified_seed_facilities.py`)
or manually verified Firestore documents.

Use this module in import pipelines to reject obviously bad or synthetic-expanded rows.
"""

from __future__ import annotations

import re
from typing import Any

# Canonical facility names whose *suffix* rows (e.g. "... Berea 19") are synthetic demo clones,
# not separate real branches. Exact match = real row; same prefix + extra tokens = clone.
_SYNTHETIC_NAME_PREFIXES: tuple[str, ...] = (
    "addington hospital",
    "ahmed al-kadi private hospital",
    "beatrice street clinic",
    "daynite pharmacy",
    "inkosi albert luthuli central hospital",
    "life westville hospital",
    "overport medical clinic",
    "scala pharmacy",
    "sparkport city pharmacy",
    "unjani clinic durban",
    "victoria mxenge hospital",
)


def normalize_sa_phone_digits(phone: str | None) -> str:
    if not phone or not isinstance(phone, str):
        return ""
    return re.sub(r"\D", "", phone.strip())


def looks_like_synthetic_name_clone(name: str | None) -> bool:
    """
    True when `name` is clearly a generated variant of a known base facility
    (e.g. 'Addington Hospital Musgrave 5'), not the canonical single name.
    """
    n = (name or "").strip()
    if not n:
        return False
    nl = n.lower()
    for base in _SYNTHETIC_NAME_PREFIXES:
        if nl == base:
            return False
        if nl.startswith(f"{base} "):
            return True
    return False


def coordinates_in_rough_sa_bbox(lat: Any, lng: Any) -> bool:
    try:
        la = float(lat)
        lo = float(lng)
    except (TypeError, ValueError):
        return False
    return -35.0 < la < -22.0 and 16.0 < lo < 33.5


def validate_facility_row(row: dict[str, Any], *, reject_synthetic_names: bool = True) -> list[str]:
    """Return human-readable validation errors (empty list = OK)."""
    errors: list[str] = []
    name = str(row.get("name") or "").strip()
    if not name:
        errors.append("name is required")
    elif reject_synthetic_names and looks_like_synthetic_name_clone(name):
        errors.append("name looks like a synthetic suburb clone; use the official facility name only")

    lat = row.get("latitude")
    lng = row.get("longitude")
    if lat is None or lng is None:
        errors.append("latitude and longitude are required")
    elif not coordinates_in_rough_sa_bbox(lat, lng):
        errors.append("latitude/longitude are outside a plausible South Africa bounding box")

    phone_digits = normalize_sa_phone_digits(row.get("phone") if isinstance(row.get("phone"), str) else None)
    if len(phone_digits) < 9:
        errors.append("phone must contain enough digits for a South African-style number")

    accepts = bool(row.get("accepts_email_booking"))
    if accepts:
        em = str(row.get("booking_email") or row.get("email") or "").strip()
        if not em:
            errors.append("accepts_email_booking is true but booking_email/email is empty")

    return errors
