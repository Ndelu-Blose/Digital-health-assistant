"""
Audit Firestore facilities: email fields, in-app email booking eligibility, and phones.

Uses the same in-app booking rule as the API (`accepts_email_booking` plus a non-empty
`booking_email` or `email` after normalization).

Run from `apps/api` with Firebase credentials configured:

    python scripts/report_facility_email_booking_coverage.py

Optional CSV (all rows, one file per collection):

    python scripts/report_facility_email_booking_coverage.py --csv ./facility_audit_out
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

# Allow `python scripts/...py` from `apps/api` (sys.path[0] is the script dir by default).
_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.services.firestore_repositories import _normalize_facility_email_fields
from app.services.firestore_store import FirestoreStore


@dataclass(frozen=True)
class RowAudit:
    id: str
    name: str
    collection: str
    has_general_email: bool
    has_booking_email: bool
    accepts_email_booking: bool
    in_app_email_booking_ok: bool
    has_phone: bool


def audit_row(collection: str, row: dict) -> RowAudit:
    r = _normalize_facility_email_fields(dict(row))
    ge = bool(str(r.get("email") or "").strip())
    be = bool(str(r.get("booking_email") or "").strip())
    accepts = bool(r.get("accepts_email_booking"))
    in_app = bool(accepts and (ge or be))
    phone = bool(str(r.get("phone") or "").strip())
    return RowAudit(
        id=str(r.get("id", "")),
        name=str(r.get("name", "")),
        collection=collection,
        has_general_email=ge,
        has_booking_email=be,
        accepts_email_booking=accepts,
        in_app_email_booking_ok=in_app,
        has_phone=phone,
    )


def print_collection_report(label: str, audits: list[RowAudit]) -> None:
    n = len(audits)
    if n == 0:
        print(f"\n== {label} (0 rows) ==")
        return

    any_email = sum(1 for a in audits if a.has_general_email or a.has_booking_email)
    only_general = sum(1 for a in audits if a.has_general_email and not a.has_booking_email)
    only_booking = sum(1 for a in audits if a.has_booking_email and not a.has_general_email)
    both_emails = sum(1 for a in audits if a.has_general_email and a.has_booking_email)
    no_email = n - any_email

    accepts_true = sum(1 for a in audits if a.accepts_email_booking)
    accepts_false = n - accepts_true

    in_app_ok = sum(1 for a in audits if a.in_app_email_booking_ok)
    in_app_no = n - in_app_ok

    has_phone = sum(1 for a in audits if a.has_phone)
    no_phone = n - has_phone

    phone_no_email = sum(1 for a in audits if a.has_phone and not (a.has_general_email or a.has_booking_email))
    email_no_phone = sum(1 for a in audits if not a.has_phone and (a.has_general_email or a.has_booking_email))
    neither = sum(1 for a in audits if not a.has_phone and not (a.has_general_email or a.has_booking_email))

    print(f"\n{'=' * 72}")
    print(f"  {label.upper()}  ({n} facilities)")
    print(f"{'=' * 72}")

    print("\n  --- Email fields (raw / normalized) ---")
    print(f"  Has general `email` (non-empty):     {sum(1 for a in audits if a.has_general_email):5d}")
    print(f"  Has `booking_email` (non-empty):     {sum(1 for a in audits if a.has_booking_email):5d}")
    print(f"  Has either email field:              {any_email:5d}")
    print(f"    both general + booking:            {both_emails:5d}")
    print(f"    general only:                      {only_general:5d}")
    print(f"    booking only:                      {only_booking:5d}")
    print(f"  No email on record:                  {no_email:5d}")

    print("\n  --- `accepts_email_booking` flag ---")
    print(f"  True:                                {accepts_true:5d}")
    print(f"  False:                               {accepts_false:5d}")

    print("\n  --- In-app email booking (API rule) ---")
    print(f"  OK (can POST /appointments/request): {in_app_ok:5d}")
    print(f"  Not OK (use phone / other channel):  {in_app_no:5d}")

    print("\n  --- Phone ---")
    print(f"  Has phone (non-empty):               {has_phone:5d}")
    print(f"  No phone on record:                  {no_phone:5d}")

    print("\n  --- Cross-check ---")
    print(f"  Phone but no email fields:           {phone_no_email:5d}")
    print(f"  Email field(s) but no phone:         {email_no_phone:5d}")
    print(f"  Neither phone nor email:             {neither:5d}")

    def sample(title: str, pred, limit: int = 15) -> None:
        picked = [a for a in audits if pred(a)][:limit]
        if not picked:
            return
        print(f"\n  Sample - {title} (up to {limit}):")
        for a in picked:
            flags = []
            if a.has_general_email:
                flags.append("email")
            if a.has_booking_email:
                flags.append("booking_email")
            if a.accepts_email_booking:
                flags.append("accepts")
            if a.in_app_email_booking_ok:
                flags.append("in_app_OK")
            flag_s = ",".join(flags) if flags else "no-email-flags"
            ph = "has phone" if a.has_phone else "NO phone"
            print(f"    [{a.id[:10]}…] {a.name} | {ph} | {flag_s}")

    sample("no phone on file", lambda a: not a.has_phone)
    sample("no email fields", lambda a: not a.has_general_email and not a.has_booking_email)
    sample("in-app email OK", lambda a: a.in_app_email_booking_ok)


def write_csv(out_dir: Path, label: str, audits: list[RowAudit]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{label}_facility_audit.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "id",
                "name",
                "collection",
                "has_general_email",
                "has_booking_email",
                "accepts_email_booking",
                "in_app_email_booking_ok",
                "has_phone",
            ]
        )
        for a in audits:
            w.writerow(
                [
                    a.id,
                    a.name,
                    a.collection,
                    a.has_general_email,
                    a.has_booking_email,
                    a.accepts_email_booking,
                    a.in_app_email_booking_ok,
                    a.has_phone,
                ]
            )
    print(f"  Wrote {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit facility email and phone coverage in Firestore.")
    parser.add_argument(
        "--csv",
        type=str,
        default="",
        help="Directory to write per-collection CSV files (optional).",
    )
    args = parser.parse_args()

    store = FirestoreStore()
    if store._memory:
        print("Skipping: store is in-memory (set Firebase credentials to query production data).")
        return

    collections: list[tuple[str, object]] = [
        ("clinics", store.clinics),
        ("hospitals", store.hospitals),
        ("pharmacies", store.pharmacies),
    ]

    all_audits: list[RowAudit] = []
    csv_dir = Path(args.csv).resolve() if args.csv.strip() else None

    for label, col in collections:
        rows = store.query_all(col, order_by="name")
        audits = [audit_row(label, row) for row in rows]
        all_audits.extend(audits)
        print_collection_report(label, audits)
        if csv_dir is not None:
            write_csv(csv_dir, label, audits)

    n = len(all_audits)
    print(f"\n{'=' * 72}")
    print(f"  ALL COLLECTIONS COMBINED  ({n} facilities)")
    print(f"{'=' * 72}")
    if n:
        print(f"  In-app email booking OK:             {sum(1 for a in all_audits if a.in_app_email_booking_ok):5d}")
        print(f"  Has any email field:                 {sum(1 for a in all_audits if a.has_general_email or a.has_booking_email):5d}")
        print(f"  Has phone:                           {sum(1 for a in all_audits if a.has_phone):5d}")
        print(f"  No phone:                            {sum(1 for a in all_audits if not a.has_phone):5d}")
        print(f"  Neither phone nor email:             {sum(1 for a in all_audits if not a.has_phone and not (a.has_general_email or a.has_booking_email)):5d}")


if __name__ == "__main__":
    main()
