"""
Process OpenStreetMap healthcare GeoJSON files into clean candidate facilities
for **manual verification** before any of them reach Firestore.

Source files (default — both are read and merged):
    apps/api/data/durban_osm_health_facilities.geojson
    apps/api/data/ethekwini_osm_health_facilities.geojson

Export file (default):
    apps/api/data/durban_osm_verified_candidates.json

Run (from `apps/api`):

    python scripts/process_osm_healthcare.py
    python scripts/process_osm_healthcare.py --input ./data/durban_osm_health_facilities.geojson
    python scripts/process_osm_healthcare.py --input ./data/a.geojson --input ./data/b.geojson
    python scripts/process_osm_healthcare.py --output ./data/custom_candidates.json --dry-run

Pipeline:
  1. Read every input GeoJSON feature collection.
  2. Keep only real healthcare features (amenity/healthcare ∈ hospital/clinic/pharmacy/doctors).
  3. Normalize `type`, address fields, coordinates, phone/email/website, opening hours.
  4. Drop unnamed rows, rows without coords, and rows outside a plausible SA bounding box.
  5. Deduplicate **across all input files** by OSM id, then by
     (normalized name, rounded coords), then by (normalized name, normalized address).
  6. Write the cleaned list to JSON for review. Nothing is pushed to Firestore here;
     verified rows are promoted manually into `verified_facilities.seed.json`.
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

DEFAULT_INPUTS: list[Path] = [
    _API_ROOT / "data" / "durban_osm_health_facilities.geojson",
    _API_ROOT / "data" / "ethekwini_osm_health_facilities.geojson",
]
DEFAULT_OUTPUT = _API_ROOT / "data" / "durban_osm_verified_candidates.json"

# Map OSM tag value -> our normalized facility type. Anything not in here is rejected.
TYPE_MAP: dict[str, str] = {
    "hospital": "hospital",
    "clinic": "clinic",
    "doctors": "clinic",
    "doctor": "clinic",  # singular, just in case
    "pharmacy": "pharmacy",
}

# Loose SA bounding box; rejects rows whose lat/lng look broken or in the wrong country.
SA_LAT_MIN, SA_LAT_MAX = -35.0, -22.0
SA_LNG_MIN, SA_LNG_MAX = 16.0, 33.5

# Strip these from address values; OSM tags are usually clean but trailing commas slip in.
_WHITESPACE_RE = re.compile(r"\s+")
_TRAILING_PUNCT_RE = re.compile(r"[\s,;]+$")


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


def _clean_address_field(value: Any) -> str:
    text = _norm_text(value)
    return _TRAILING_PUNCT_RE.sub("", text)


def _pick(props: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        raw = props.get(key)
        if raw is None:
            continue
        text = _norm_text(raw)
        if text:
            return text
    return None


def _normalize_url(value: str | None) -> str | None:
    if not value:
        return None
    v = value.strip()
    if not v:
        return None
    if not v.startswith(("http://", "https://")):
        v = "https://" + v.lstrip("/")
    return v


def _is_public_email(addr: str) -> bool:
    if not addr:
        return False
    addr = addr.strip().lower()
    if "@" not in addr or " " in addr:
        return False
    local, _, domain = addr.partition("@")
    if not local or "." not in domain:
        return False
    if local.startswith(("noreply", "no-reply", "donotreply", "mailer-daemon", "postmaster")):
        return False
    return True


def _build_address(props: dict[str, Any]) -> str:
    housenumber = _clean_address_field(props.get("addr:housenumber"))
    street = _clean_address_field(props.get("addr:street"))
    suburb = _clean_address_field(props.get("addr:suburb"))
    city = _clean_address_field(props.get("addr:city"))
    postcode = _clean_address_field(props.get("addr:postcode"))

    line_one_parts = [p for p in (housenumber, street) if p]
    line_one = " ".join(line_one_parts).strip()

    pieces = [p for p in (line_one, suburb, city, postcode) if p]
    return ", ".join(pieces)


def _city_from_props(props: dict[str, Any]) -> str:
    raw_city = _clean_address_field(props.get("addr:city"))
    if raw_city:
        # OSM commonly stores "Suburb, Durban, Kwazulu-Natal" in addr:city.
        first = raw_city.split(",")[0].strip()
        if first:
            return first
    return "Durban"


def _coords_from_feature(feature: dict[str, Any]) -> tuple[float, float] | None:
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) < 2:
        return None
    try:
        lng = float(coords[0])
        lat = float(coords[1])
    except (TypeError, ValueError):
        return None
    if not (SA_LAT_MIN < lat < SA_LAT_MAX and SA_LNG_MIN < lng < SA_LNG_MAX):
        return None
    return lat, lng


def _osm_id(feature: dict[str, Any]) -> str:
    props = feature.get("properties") or {}
    raw = feature.get("id") or props.get("@id") or ""
    return _norm_text(raw)


def _services_from_speciality(props: dict[str, Any]) -> list[str]:
    speciality = props.get("healthcare:speciality")
    if not isinstance(speciality, str):
        return []
    tokens = re.split(r"[;,]", speciality)
    out: list[str] = []
    for token in tokens:
        cleaned = _norm_text(token.replace("_", " "))
        if cleaned and cleaned.lower() not in {x.lower() for x in out}:
            out.append(cleaned.title())
    return out


def _normalize_feature(feature: dict[str, Any]) -> dict[str, Any] | None:
    props = feature.get("properties") or {}

    osm_type = (props.get("healthcare") or props.get("amenity") or "").strip().lower()
    facility_type = TYPE_MAP.get(osm_type)
    if not facility_type:
        return None

    name = _norm_text(props.get("name") or props.get("official_name"))
    if not name:
        return None

    coords = _coords_from_feature(feature)
    if coords is None:
        return None
    lat, lng = coords

    phone = _pick(props, "phone", "contact:phone", "telephone")
    website = _pick(props, "website", "contact:website", "url")
    website = _normalize_url(website)
    email_raw = _pick(props, "email", "contact:email")
    email = email_raw.lower() if email_raw and _is_public_email(email_raw) else None
    opening_hours = _pick(props, "opening_hours", "service_times") or ""

    return {
        "id": _osm_id(feature),
        "name": name,
        "type": facility_type,
        "province": "KwaZulu-Natal",
        "city": _city_from_props(props),
        "address": _build_address(props),
        "phone": phone,
        "email": email,
        "website": website,
        "accepts_email_booking": bool(email),
        "latitude": lat,
        "longitude": lng,
        "services": _services_from_speciality(props),
        "opening_hours": opening_hours,
        "source": "openstreetmap",
        "verified": False,
    }


def _coord_key(row: dict[str, Any]) -> str:
    return f"{round(float(row['latitude']), 5)},{round(float(row['longitude']), 5)}"


def deduplicate(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Return (unique_rows, dropped_duplicate_count)."""
    by_id: dict[str, dict[str, Any]] = {}
    no_id: list[dict[str, Any]] = []
    duplicates = 0

    for row in rows:
        rid = row.get("id") or ""
        if rid:
            if rid in by_id:
                duplicates += 1
                continue
            by_id[rid] = row
        else:
            no_id.append(row)

    candidates = list(by_id.values()) + no_id

    seen_name_coord: set[tuple[str, str]] = set()
    seen_name_addr: set[tuple[str, str]] = set()
    final: list[dict[str, Any]] = []

    for row in candidates:
        name_key = _norm_name(row.get("name"))
        coord_key = _coord_key(row)
        addr_key = _norm_addr(row.get("address"))

        coord_fp = (name_key, coord_key)
        if name_key and coord_fp in seen_name_coord:
            duplicates += 1
            continue
        addr_fp = (name_key, addr_key)
        if name_key and addr_key and addr_fp in seen_name_addr:
            duplicates += 1
            continue

        if name_key:
            seen_name_coord.add(coord_fp)
            if addr_key:
                seen_name_addr.add(addr_fp)
        final.append(row)

    final.sort(key=lambda r: (r.get("type", ""), _norm_name(r.get("name"))))
    return final, duplicates


def _process_single_file(input_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return (accepted_rows, per_file_diagnostics) for one GeoJSON input."""
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    features = raw.get("features") or []

    accepted: list[dict[str, Any]] = []
    rejected_no_name = 0
    rejected_no_type = 0
    rejected_no_coords = 0

    for feature in features:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") or {}
        osm_type = (props.get("healthcare") or props.get("amenity") or "").strip().lower()
        if osm_type not in TYPE_MAP:
            rejected_no_type += 1
            continue
        name = _norm_text(props.get("name") or props.get("official_name"))
        if not name:
            rejected_no_name += 1
            continue
        coords = _coords_from_feature(feature)
        if coords is None:
            rejected_no_coords += 1
            continue
        row = _normalize_feature(feature)
        if row is not None:
            row["_source_file"] = input_path.name
            accepted.append(row)

    per_file = {
        "file": input_path.name,
        "path": str(input_path),
        "raw_feature_count": len(features),
        "rejected_no_type": rejected_no_type,
        "rejected_no_name": rejected_no_name,
        "rejected_no_coords": rejected_no_coords,
        "accepted_from_file": len(accepted),
    }
    return accepted, per_file


def process(input_paths: list[Path], output_path: Path, *, dry_run: bool) -> dict[str, Any]:
    if not input_paths:
        raise SystemExit("At least one input GeoJSON path is required.")

    per_file_diagnostics: list[dict[str, Any]] = []
    accepted_all: list[dict[str, Any]] = []

    for input_path in input_paths:
        rows, per_file = _process_single_file(input_path)
        per_file_diagnostics.append(per_file)
        accepted_all.extend(rows)

    unique, duplicates_removed = deduplicate(accepted_all)

    # _source_file was only needed during merging; strip it from the exported payload.
    for row in unique:
        row.pop("_source_file", None)

    counts_by_type = {"hospital": 0, "clinic": 0, "pharmacy": 0}
    for row in unique:
        t = row.get("type")
        if t in counts_by_type:
            counts_by_type[t] += 1

    diagnostics = {
        "inputs": [str(p) for p in input_paths],
        "output": str(output_path),
        "per_file": per_file_diagnostics,
        "total_raw_feature_count": sum(d["raw_feature_count"] for d in per_file_diagnostics),
        "accepted_before_dedupe": len(accepted_all),
        "duplicates_removed": duplicates_removed,
        "accepted_count": len(unique),
        "by_type": counts_by_type,
    }

    payload = {
        "_meta": {
            "description": (
                "OpenStreetMap healthcare candidates for Durban / eThekwini. "
                "Data is for manual review only — promote verified rows into "
                "apps/api/data/verified_facilities.seed.json, then upsert."
            ),
            "input_files": [p.name for p in input_paths],
            "diagnostics": diagnostics,
        },
        "facilities": unique,
    }

    if not dry_run:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    return diagnostics


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean OSM healthcare GeoJSON into review candidates.")
    parser.add_argument(
        "--input",
        type=Path,
        action="append",
        default=None,
        help=(
            "GeoJSON input path. May be passed multiple times. "
            "Defaults to durban + ethekwini OSM files under apps/api/data."
        ),
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="JSON output path.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print diagnostics without writing the output file.",
    )
    args = parser.parse_args()

    inputs: list[Path] = args.input if args.input else list(DEFAULT_INPUTS)
    missing = [str(p) for p in inputs if not p.exists()]
    if missing:
        for m in missing:
            print(f"Input file not found: {m}", file=sys.stderr)
        sys.exit(1)

    diagnostics = process(inputs, args.output, dry_run=args.dry_run)

    print("OSM healthcare extraction diagnostics:")
    print(f"  output:                      {diagnostics['output']}")
    print("  per-file:")
    for d in diagnostics["per_file"]:
        print(
            f"    - {d['file']}: raw={d['raw_feature_count']}, "
            f"accepted={d['accepted_from_file']}, "
            f"rejected (no_type/no_name/no_coords)="
            f"{d['rejected_no_type']}/{d['rejected_no_name']}/{d['rejected_no_coords']}"
        )
    print(f"  total_raw_feature_count:     {diagnostics['total_raw_feature_count']}")
    print(f"  accepted_before_dedupe:      {diagnostics['accepted_before_dedupe']}")
    print(f"  duplicates_removed:          {diagnostics['duplicates_removed']}")
    print(f"  accepted_count:              {diagnostics['accepted_count']}")
    by_type = diagnostics["by_type"]
    print(f"  hospitals / clinics / pharmacies: {by_type['hospital']} / {by_type['clinic']} / {by_type['pharmacy']}")
    if args.dry_run:
        print("(dry-run: no file written)")


if __name__ == "__main__":
    main()
