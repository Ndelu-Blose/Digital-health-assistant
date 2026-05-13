"""
Remove obvious synthetic "suburb clone" healthcare rows from Firestore.

Uses `looks_like_synthetic_name_clone` in `app.services.facility_validation` — any name that
starts with a known canonical base plus extra tokens (e.g. "Scala Pharmacy Sydenham 3") is
removed; the exact canonical name (e.g. "Scala Pharmacy") is kept.

Default is dry-run. Pass --execute to delete.

Run from `apps/api`:

    python scripts/cleanup_synthetic_healthcare.py
    python scripts/cleanup_synthetic_healthcare.py --execute
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.services.facility_validation import looks_like_synthetic_name_clone
from app.services.firestore_store import FirestoreStore


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually delete documents (default is dry-run listing only).",
    )
    args = parser.parse_args()

    store = FirestoreStore()
    if store._memory:
        print("Skipping: in-memory store (no Firestore).")
        return

    collections = [
        ("clinics", store.clinics),
        ("hospitals", store.hospitals),
        ("pharmacies", store.pharmacies),
    ]
    total = 0
    for label, col in collections:
        rows = store.query_all(col, order_by="name")
        victims = [r for r in rows if looks_like_synthetic_name_clone(str(r.get("name", "")))]
        if not victims:
            print(f"{label}: 0 synthetic-name rows")
            continue
        print(f"\n{label}: {len(victims)} synthetic-name row(s)")
        for r in victims:
            rid = str(r.get("id", ""))
            print(f"  - [{rid}] {r.get('name')}")
        total += len(victims)
        if args.execute:
            for r in victims:
                rid = str(r.get("id", ""))
                if rid:
                    store.delete(col, rid)
            print(f"  Deleted {len(victims)} document(s).")

    print(f"\nTotal synthetic-name rows: {total}")
    if not args.execute and total:
        print("Dry-run only. Re-run with --execute to delete these documents from Firestore.")


if __name__ == "__main__":
    main()
