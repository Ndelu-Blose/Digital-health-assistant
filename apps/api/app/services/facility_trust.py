"""
Heuristic trust / verification signals for healthcare facility rows.

Used for ranking duplicate-cluster keepers and for future search ranking.
Not a clinical certification — scores reflect data completeness and anti-spoof heuristics.
"""

from __future__ import annotations

import re
from typing import Any

from app.services.facility_validation import looks_like_synthetic_name_clone, normalize_sa_phone_digits


def verification_tier(score: int) -> str:
    if score >= 75:
        return "VERIFIED"
    if score >= 50:
        return "IMPORTED"
    if score >= 30:
        return "NEEDS_REVIEW"
    return "LOW_SIGNAL"


def compute_verification_score(row: dict[str, Any]) -> int:
    """
    Rough 0–100 score from fields already on facility documents.
    Adjust weights as your ingestion pipeline adds stronger provenance.
    """
    score = 0
    if bool(row.get("verified")):
        score += 40

    urls = row.get("source_urls")
    if isinstance(urls, list) and len(urls) >= 2:
        score += 15
    elif isinstance(urls, list) and len(urls) == 1:
        score += 8

    src = str(row.get("source") or "").strip()
    if len(src) > 12:
        score += 10

    if normalize_sa_phone_digits(row.get("phone") if isinstance(row.get("phone"), str) else None):
        score += 10

    lat, lng = row.get("latitude"), row.get("longitude")
    try:
        if lat is not None and lng is not None and float(lat) != 0 and float(lng) != 0:
            score += 10
    except (TypeError, ValueError):
        pass

    em = str(row.get("booking_email") or row.get("email") or "").strip()
    if em:
        score += 8

    if looks_like_synthetic_name_clone(str(row.get("name", ""))):
        score -= 35

    return max(0, min(100, score))
