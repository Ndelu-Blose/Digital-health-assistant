"""
Print every facility in Firestore grouped by collection so you can compare with
your own list. Run from `apps/api`:

    python scripts/list_facilities.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.services.firestore_store import FirestoreStore


def main() -> None:
    store = FirestoreStore()
    if store._memory:
        print("Skipping: in-memory store (no Firestore service account configured).")
        return

    pairs = [
        ("clinics", store.clinics),
        ("hospitals", store.hospitals),
        ("pharmacies", store.pharmacies),
    ]
    grand_total = 0
    for label, col in pairs:
        rows = store.query_all(col, order_by="name")
        print(f"\n--- {label} ({len(rows)}) ---")
        for row in rows:
            name = row.get("name") or "(no name)"
            doc_id = row.get("id") or "(no id)"
            city = row.get("city") or ""
            province = row.get("province") or ""
            location = " · ".join(p for p in (city, province) if p)
            suffix = f" — {location}" if location else ""
            print(f"  [{doc_id}] {name}{suffix}")
        grand_total += len(rows)

    print(f"\nTotal facilities: {grand_total}")


if __name__ == "__main__":
    main()
