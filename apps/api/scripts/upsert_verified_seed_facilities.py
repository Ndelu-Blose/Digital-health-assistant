"""
Upsert a small set of verified canonical facilities from JSON into Firestore.

This is the **intended** way to seed baseline healthcare rows alongside manual Firestore edits.
Do not use generated suburb/name clones; each row should reflect a real verified facility.

Default input: `apps/api/data/verified_facilities.seed.json`

Each record must include `collection` (clinics|hospitals|pharmacies) and `id`.
Rows are validated with `app.services.facility_validation` before write.

Run from `apps/api` (dry-run by default; add `--apply` to write):

    python scripts/upsert_verified_seed_facilities.py
    python scripts/upsert_verified_seed_facilities.py --apply
    python scripts/upsert_verified_seed_facilities.py --input ./data/custom.json --apply
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.services.facility_trust import compute_verification_score, verification_tier
from app.services.facility_validation import validate_facility_row
from app.services.firestore_store import FirestoreStore, now_utc


def _collection_ref(store: FirestoreStore, name: str):
    mapping = {
        "clinics": store.clinics,
        "hospitals": store.hospitals,
        "pharmacies": store.pharmacies,
    }
    key = name.strip().lower()
    if key not in mapping:
        raise ValueError(f"Unknown collection: {name}")
    return mapping[key]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        type=str,
        default=str(_API_ROOT / "data" / "verified_facilities.seed.json"),
        help="Path to JSON array of facility objects.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write to Firestore after validation (default is dry-run only).",
    )
    args = parser.parse_args()

    store = FirestoreStore()
    if store._memory:
        print("Skipping: in-memory store (no Firestore).")
        return

    path = Path(args.input).resolve()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise SystemExit("Input JSON must be an array of facility objects.")

    for item in raw:
        if not isinstance(item, dict):
            print("SKIP: non-object entry")
            continue
        coll = str(item.get("collection") or "").strip()
        doc_id = str(item.get("id") or "").strip()
        if not coll or not doc_id:
            print("SKIP: missing collection or id", item.get("name"))
            continue
        payload = {k: v for k, v in item.items() if k not in {"collection", "id"}}
        errs = validate_facility_row(payload, reject_synthetic_names=False)
        if errs:
            print(f"SKIP {coll}/{doc_id} {payload.get('name')}: ", "; ".join(errs))
            continue
        score = compute_verification_score(payload)
        payload["verification_score"] = score
        payload["verification_tier"] = verification_tier(score)
        col = _collection_ref(store, coll)
        existing = store.get(col, doc_id)
        created = existing.get("created_at") if existing else now_utc()
        payload["created_at"] = created
        payload["updated_at"] = now_utc()
        print(f"{'WRITE' if args.apply else 'DRY-RUN'} {coll}/{doc_id} -> {payload.get('name')}")
        if args.apply:
            store.set(col, doc_id, payload, merge=False)

    if not args.apply:
        print("\nDry-run only. Re-run with --apply to write validated rows to Firestore.")


if __name__ == "__main__":
    main()
