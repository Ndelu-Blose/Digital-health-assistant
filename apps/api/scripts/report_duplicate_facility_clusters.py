"""
Report likely duplicate healthcare facility rows using multi-signal heuristics.

1) Phone clusters (default): same normalized phone, 2+ documents in one collection.
2) Optional weak geo+name clusters (--weak-geo): very close coordinates + similar name;
   only rows without a usable phone digit bucket are considered (expensive O(n^2)).

Does not delete by default. Use output to review, then cleanup scripts or manual deletes.

Run from `apps/api`:

    python scripts/report_duplicate_facility_clusters.py
    python scripts/report_duplicate_facility_clusters.py --weak-geo
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.services.facility_dedupe import (
    cluster_by_normalized_phone,
    cluster_geo_name_weak,
    pair_duplicate_strength,
    pick_cluster_keeper,
)
from app.services.facility_trust import compute_verification_score, verification_tier
from app.services.firestore_store import FirestoreStore


def _print_phone_clusters(label: str, rows: list[dict]) -> int:
    clusters = cluster_by_normalized_phone(rows)
    shown = 0
    for phone, cluster in sorted(clusters.items(), key=lambda x: (-len(x[1]), x[0])):
        keeper = pick_cluster_keeper(cluster, same_phone=True)
        k_id = str(keeper.get("id", ""))
        k_name = str(keeper.get("name", ""))
        print(f"\n[{label}] phone={phone}  count={len(cluster)}")
        print(f"  KEEP?  [{k_id}] {k_name}  score={compute_verification_score(keeper)} tier={verification_tier(compute_verification_score(keeper))}")
        for r in sorted(cluster, key=lambda x: str(x.get("name", ""))):
            rid = str(r.get("id", ""))
            nm = str(r.get("name", ""))
            if rid == k_id:
                continue
            strength = pair_duplicate_strength(keeper, r, same_phone=True)
            print(f"  maybe-dup [{rid}] {nm}  pair_strength={strength:.2f}")
        shown += 1
    return shown


def _print_weak_geo_clusters(label: str, rows: list[dict]) -> int:
    # Only rows without 9+ digit phone (otherwise phone clustering should catch them)
    from app.services.facility_validation import normalize_sa_phone_digits

    candidates = [r for r in rows if len(normalize_sa_phone_digits(str(r.get("phone") or ""))) < 9]
    clusters = cluster_geo_name_weak(candidates)
    for idx, cluster in enumerate(clusters, start=1):
        keeper = pick_cluster_keeper(cluster, same_phone=False)
        print(f"\n[{label}] weak-geo cluster #{idx}  count={len(cluster)}")
        print(f"  KEEP?  [{keeper.get('id')}] {keeper.get('name')}")
        for r in cluster:
            if str(r.get("id")) == str(keeper.get("id")):
                continue
            s = pair_duplicate_strength(keeper, r, same_phone=False)
            print(f"  maybe-dup [{r.get('id')}] {r.get('name')}  pair_strength={s:.2f}")
    return len(clusters)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--weak-geo",
        action="store_true",
        help="Also scan for very-close / similar-name clusters among rows without a strong phone key.",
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
    phone_groups = 0
    weak_groups = 0
    for label, col in collections:
        rows = store.query_all(col, order_by="name")
        phone_groups += _print_phone_clusters(label, rows)
        if args.weak_geo:
            weak_groups += _print_weak_geo_clusters(label, rows)

    print(f"\n=== Summary ===\nPhone duplicate groups: {phone_groups}")
    if args.weak_geo:
        print(f"Weak geo+name duplicate groups: {weak_groups}")


if __name__ == "__main__":
    main()
