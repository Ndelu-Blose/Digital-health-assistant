"""
Promote manually reviewed OSM healthcare candidates into the verified seed file.

Input (read-only):
    apps/api/data/durban_osm_verified_candidates.json

Output (read/append):
    apps/api/data/verified_facilities.seed.json

Workflow:
  1. Open `durban_osm_verified_candidates.json`, flip `"verified": true` on each
     row you have manually reviewed.
  2. Run this script. It promotes only those rows into
     `verified_facilities.seed.json`, mapping them to that file's schema,
     deduplicating against rows already present.
  3. Run the upsert script to push the seed file to Firestore:

        python scripts/upsert_verified_seed_facilities.py --apply

This script does NOT write to Firestore.

Run (from `apps/api`):

    python scripts/promote_osm_candidates.py
    python scripts/promote_osm_candidates.py --dry-run
    python scripts/promote_osm_candidates.py --candidates ./data/durban_osm_verified_candidates.json --seed ./data/verified_facilities.seed.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

DEFAULT_CANDIDATES = _API_ROOT / "data" / "durban_osm_verified_candidates.json"
DEFAULT_SEED = _API_ROOT / "data" / "verified_facilities.seed.json"

CATEGORY_TO_COLLECTION = {
    "clinic": "clinics",
    "hospital": "hospitals",
    "pharmacy": "pharmacies",
}

CATEGORY_TO_TYPE_LABEL = {
    "clinic": "Clinic",
    "hospital": "Hospital",
    "pharmacy": "Pharmacy",
}

CATEGORY_FALLBACK_SERVICES = {
    "clinic": "General clinic services",
    "hospital": "Hospital services",
    "pharmacy": "Retail pharmacy",
}

_WHITESPACE_RE = re.compile(r"\s+")
_NON_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _norm_text(value: Any) -> str:
    if value is None:
        return ""
    return _WHITESPACE_RE.sub(" ", str(value).strip())


def _norm_name(value: Any) -> str:
    return _norm_text(value).lower()


def _norm_addr(value: Any) -> str:
    return _norm_text(value).lower()


def _norm_phone_digits(value: Any) -> str:
    if not value:
        return ""
    return re.sub(r"\D", "", str(value))


def _slugify(value: str) -> str:
    s = _NON_SLUG_RE.sub("-", value.lower()).strip("-")
    return s or "facility"


def _format_phone_e164(value: str | None) -> str | None:
    """Best-effort E.164-ish formatting for SA numbers; strips spaces/dashes.

    OSM sometimes stores multiple numbers separated by `;` / `,` / `|`; in that
    case we keep only the first one so the digit blob doesn't get concatenated.
    """
    if not value:
        return None
    first = re.split(r"[;,|/]", str(value), maxsplit=1)[0].strip()
    digits = _norm_phone_digits(first)
    if not digits:
        return None
    if digits.startswith("27") and len(digits) >= 11:
        return f"+{digits}"
    if digits.startswith("0") and len(digits) == 10:
        return f"+27{digits[1:]}"
    if first.startswith("+"):
        return f"+{digits}"
    return f"+{digits}" if len(digits) > 10 else digits


def _services_string(candidate: dict[str, Any]) -> str:
    services = candidate.get("services")
    if isinstance(services, list) and services:
        cleaned = [_norm_text(s) for s in services if _norm_text(s)]
        if cleaned:
            return ", ".join(cleaned)
    category = (candidate.get("type") or "").lower()
    return CATEGORY_FALLBACK_SERVICES.get(category, "Healthcare services")


def _opening_hours_string(value: Any) -> str:
    text = _norm_text(value)
    return text or "Contact facility for hours"


def _osm_source_url(candidate_id: str) -> str | None:
    if not candidate_id:
        return None
    if "/" in candidate_id:
        return f"https://www.openstreetmap.org/{candidate_id}"
    return None


def _seed_fingerprints(seed_rows: list[dict[str, Any]]) -> tuple[set[str], set[str], set[str], set[str]]:
    names: set[str] = set()
    addrs: set[str] = set()
    phones: set[str] = set()
    ids: set[str] = set()
    for row in seed_rows:
        n = _norm_name(row.get("name"))
        a = _norm_addr(row.get("address"))
        p = _norm_phone_digits(row.get("phone"))
        rid = _norm_text(row.get("id")).lower()
        if n:
            names.add(n)
        if a:
            addrs.add(a)
        if p:
            phones.add(p)
        if rid:
            ids.add(rid)
    return names, addrs, phones, ids


def _unique_seed_id(base: str, taken: set[str]) -> str:
    candidate = base
    suffix = 2
    while candidate in taken:
        candidate = f"{base}-{suffix}"
        suffix += 1
    taken.add(candidate)
    return candidate


def _candidate_to_seed(candidate: dict[str, Any], taken_ids: set[str]) -> dict[str, Any] | None:
    category = (candidate.get("type") or "").lower()
    collection = CATEGORY_TO_COLLECTION.get(category)
    if not collection:
        return None

    name = _norm_text(candidate.get("name"))
    if not name:
        return None

    city = _norm_text(candidate.get("city")) or "Durban"
    province = _norm_text(candidate.get("province")) or "KwaZulu-Natal"
    address = _norm_text(candidate.get("address"))
    phone = _format_phone_e164(candidate.get("phone"))
    email_raw = candidate.get("email")
    email = _norm_text(email_raw).lower() if email_raw else None
    accepts_email_booking = bool(candidate.get("accepts_email_booking") and email)
    booking_email = email if accepts_email_booking else None
    opening_hours = _opening_hours_string(candidate.get("opening_hours"))
    open_24_hours = "24/7" in opening_hours or "24 hour" in opening_hours.lower()
    booking_method = "email" if accepts_email_booking else "phone"

    base_id = _slugify(f"{name}-{city}")
    seed_id = _unique_seed_id(base_id, taken_ids)

    source_urls: list[str] = []
    osm_url = _osm_source_url(_norm_text(candidate.get("id")))
    if osm_url:
        source_urls.append(osm_url)
    website = _norm_text(candidate.get("website"))
    if website and website not in source_urls:
        source_urls.append(website)

    seed_row: dict[str, Any] = {
        "collection": collection,
        "id": seed_id,
        "name": name,
        "type": CATEGORY_TO_TYPE_LABEL[category],
        "category": category,
        "province": province,
        "city": city,
        "address": address,
        "phone": phone,
        "email": email,
        "booking_email": booking_email,
        "accepts_email_booking": accepts_email_booking,
        "latitude": candidate.get("latitude"),
        "longitude": candidate.get("longitude"),
        "services": _services_string(candidate),
        "opening_hours": opening_hours,
        "open_24_hours": open_24_hours,
        "emergency_capable": False,
        "active": True,
        "verified": True,
        "booking_method": booking_method,
        "source": "OpenStreetMap (manually verified)",
        "source_urls": source_urls,
    }
    return seed_row


def promote(
    candidates_path: Path,
    seed_path: Path,
    *,
    dry_run: bool,
) -> dict[str, Any]:
    raw = json.loads(candidates_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        candidates = raw.get("facilities") or []
    elif isinstance(raw, list):
        candidates = raw
    else:
        raise SystemExit("Candidates JSON must be an array or {'facilities': [...]} object.")

    if seed_path.exists():
        seed_rows = json.loads(seed_path.read_text(encoding="utf-8"))
        if not isinstance(seed_rows, list):
            raise SystemExit("Seed JSON must be an array of facility objects.")
    else:
        seed_rows = []

    seen_names, seen_addrs, seen_phones, seen_ids = _seed_fingerprints(seed_rows)

    candidates_read = len(candidates)
    skipped_unverified = 0
    skipped_invalid = 0
    skipped_duplicate = 0
    added = 0

    new_rows: list[dict[str, Any]] = []
    for cand in candidates:
        if not isinstance(cand, dict):
            skipped_invalid += 1
            continue
        if not cand.get("verified"):
            skipped_unverified += 1
            continue

        name_key = _norm_name(cand.get("name"))
        addr_key = _norm_addr(cand.get("address"))
        phone_key = _norm_phone_digits(cand.get("phone"))

        is_dupe = False
        if name_key and name_key in seen_names:
            is_dupe = True
        if not is_dupe and addr_key and addr_key in seen_addrs:
            is_dupe = True
        if not is_dupe and phone_key and phone_key in seen_phones:
            is_dupe = True
        if is_dupe:
            skipped_duplicate += 1
            continue

        seed_row = _candidate_to_seed(cand, seen_ids)
        if seed_row is None:
            skipped_invalid += 1
            continue

        new_rows.append(seed_row)
        if name_key:
            seen_names.add(name_key)
        if addr_key:
            seen_addrs.add(addr_key)
        if phone_key:
            seen_phones.add(phone_key)
        added += 1

    merged = seed_rows + new_rows

    if not dry_run and new_rows:
        seed_path.parent.mkdir(parents=True, exist_ok=True)
        seed_path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "candidates_read": candidates_read,
        "verified_candidates": added + skipped_duplicate,
        "skipped_unverified": skipped_unverified,
        "skipped_invalid": skipped_invalid,
        "skipped_duplicate": skipped_duplicate,
        "added": added,
        "seed_total_before": len(seed_rows),
        "seed_total_after": len(seed_rows) + (0 if dry_run else len(new_rows)),
        "preview_added_names": [r["name"] for r in new_rows[:10]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Promote verified OSM candidates into the seed file.")
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES, help="Reviewed OSM candidates JSON.")
    parser.add_argument("--seed", type=Path, default=DEFAULT_SEED, help="Verified seed JSON to update.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute the merge and print diagnostics without writing the seed file.",
    )
    args = parser.parse_args()

    if not args.candidates.exists():
        print(f"Candidates file not found: {args.candidates}", file=sys.stderr)
        sys.exit(1)

    diag = promote(args.candidates, args.seed, dry_run=args.dry_run)

    print("OSM -> verified-seed promotion diagnostics:")
    print(f"  candidates_read:        {diag['candidates_read']}")
    print(f"  verified_candidates:    {diag['verified_candidates']}")
    print(f"  skipped_unverified:     {diag['skipped_unverified']}")
    print(f"  skipped_invalid:        {diag['skipped_invalid']}")
    print(f"  skipped_duplicate:      {diag['skipped_duplicate']}")
    print(f"  added:                  {diag['added']}")
    print(f"  seed_total_before:      {diag['seed_total_before']}")
    print(f"  seed_total_after:       {diag['seed_total_after']}")
    if diag["preview_added_names"]:
        print("  newly added (first 10):")
        for n in diag["preview_added_names"]:
            print(f"    - {n}")
    if args.dry_run:
        print("(dry-run: seed file not modified)")
    elif diag["added"]:
        print("\nNext step:")
        print("  python scripts/upsert_verified_seed_facilities.py --apply")
    else:
        print("\nNothing new to promote. Mark candidates with \"verified\": true and rerun.")


if __name__ == "__main__":
    main()
