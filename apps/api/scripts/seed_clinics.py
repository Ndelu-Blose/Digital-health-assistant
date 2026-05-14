"""
Legacy entry point — **disabled**.

Do **not** bulk-seed healthcare facilities from generated or hand-curated lists in code.

Allowed ways to add facilities:

1. **Verified JSON** — edit `apps/api/data/verified_facilities.seed.json`, then from `apps/api`:

       python scripts/upsert_verified_seed_facilities.py
       python scripts/upsert_verified_seed_facilities.py --apply

2. **Manual Firestore** — create or edit documents in `clinics`, `hospitals`, or `pharmacies`
   only after real-world verification (name, address, phone, coordinates).

Never add "suburb + number" name permutations or other synthetic clones; the API rejects them
via `app.services.facility_validation` and `scripts/cleanup_synthetic_healthcare.py` can remove
mistakes from Firestore.
"""

from __future__ import annotations

import sys


def main() -> None:
    print(
        "seed_clinics.py is disabled — it no longer writes to Firestore.\n\n"
        "Add facilities only through:\n"
        "  • apps/api/data/verified_facilities.seed.json\n"
        "    → cd apps/api && python scripts/upsert_verified_seed_facilities.py --apply\n"
        "  • Manual verified documents in Firestore (Console or Admin SDK).\n",
        file=sys.stderr,
    )
    sys.exit(1)


if __name__ == "__main__":
    main()
