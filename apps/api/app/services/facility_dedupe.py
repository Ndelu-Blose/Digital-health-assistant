"""
Multi-signal helpers to find likely duplicate healthcare facility rows.

Primary signal: same normalized phone within a collection (very strong for SA listings).
Secondary: pairwise geographic distance when coordinates exist; name similarity token overlap.

Used by reporting scripts; import pipelines can reuse `pick_cluster_keeper`.
"""

from __future__ import annotations

import math
import re
from typing import Any

from app.services.facility_trust import compute_verification_score
from app.services.facility_validation import looks_like_synthetic_name_clone, normalize_sa_phone_digits


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def normalize_name_tokens(name: str | None) -> set[str]:
    if not name or not isinstance(name, str):
        return set()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    return {t for t in cleaned.split() if len(t) > 2}


def name_token_jaccard(a: str | None, b: str | None) -> float:
    sa, sb = normalize_name_tokens(a), normalize_name_tokens(b)
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / union if union else 0.0


def _to_lat_lng(row: dict[str, Any]) -> tuple[float, float] | None:
    try:
        la = float(row.get("latitude"))
        lo = float(row.get("longitude"))
    except (TypeError, ValueError):
        return None
    return la, lo


def cluster_by_normalized_phone(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group rows by digit-only phone (minimum 9 digits). Empty phone rows are skipped."""
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        digits = normalize_sa_phone_digits(row.get("phone") if isinstance(row.get("phone"), str) else None)
        if len(digits) < 9:
            continue
        buckets.setdefault(digits, []).append(row)
    return {k: v for k, v in buckets.items() if len(v) > 1}


def pair_duplicate_strength(a: dict[str, Any], b: dict[str, Any], *, same_phone: bool) -> float:
    """
    Heuristic 0..1 duplicate likelihood (same collection assumed).
    same_phone=True when already bucketed by phone.
    """
    score = 0.0
    if same_phone:
        score += 0.55

    j = name_token_jaccard(str(a.get("name")), str(b.get("name")))
    score += 0.25 * j

    aa, bb = _to_lat_lng(a), _to_lat_lng(b)
    if aa and bb:
        d = haversine_km(aa[0], aa[1], bb[0], bb[1])
        if d < 0.15:
            score += 0.25
        elif d < 0.5:
            score += 0.12
        elif d > 5.0:
            score -= 0.15

    addr_a = str(a.get("address") or "").strip().lower()
    addr_b = str(b.get("address") or "").strip().lower()
    if addr_a and addr_b and addr_a == addr_b:
        score += 0.15

    web_a = str(a.get("website") or "").strip().lower()
    web_b = str(b.get("website") or "").strip().lower()
    if web_a and web_b and web_a == web_b:
        score += 0.08

    em_a = str(a.get("booking_email") or a.get("email") or "").strip().lower()
    em_b = str(b.get("booking_email") or b.get("email") or "").strip().lower()
    if em_a and em_b and em_a == em_b:
        score += 0.08

    return max(0.0, min(1.0, score))


def pick_cluster_keeper(cluster: list[dict[str, Any]], *, same_phone: bool = True) -> dict[str, Any]:
    """
    Pick one row to keep. Higher verification score, non-synthetic name, shorter official name, stable id.
    """
    def sort_key(r: dict[str, Any]) -> tuple[int, int, int, str]:
        sid = str(r.get("id", ""))
        name = str(r.get("name", "")).strip()
        synthetic = 1 if looks_like_synthetic_name_clone(name) else 0
        v = compute_verification_score(r)
        # Sort ascending: lower synthetic first (0), higher -v first -> use (-v) in key... we want max v first
        return (synthetic, len(name), -v, sid)

    return sorted(cluster, key=sort_key)[0]


def cluster_geo_name_weak(
    rows: list[dict[str, Any]],
    *,
    max_km: float = 0.12,
    min_name_jaccard: float = 0.55,
) -> list[list[dict[str, Any]]]:
    """
    Optional weaker clustering for rows *without* usable phone buckets:
    O(n^2) union-find style merge when very close and names similar.
    Only for modest n (e.g. < 500); call from scripts after filtering.
    """
    n = len(rows)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        pi, pj = find(i), find(j)
        if pi != pj:
            parent[pi] = pj

    for i in range(n):
        for j in range(i + 1, n):
            a, b = rows[i], rows[j]
            if normalize_sa_phone_digits(str(a.get("phone") or "")) and normalize_sa_phone_digits(str(b.get("phone") or "")):
                continue
            aa, bb = _to_lat_lng(a), _to_lat_lng(b)
            if not aa or not bb:
                continue
            if haversine_km(aa[0], aa[1], bb[0], bb[1]) > max_km:
                continue
            if name_token_jaccard(str(a.get("name")), str(b.get("name"))) < min_name_jaccard:
                continue
            union(i, j)

    groups: dict[int, list[dict[str, Any]]] = {}
    for i in range(n):
        root = find(i)
        groups.setdefault(root, []).append(rows[i])
    return [g for g in groups.values() if len(g) > 1]
