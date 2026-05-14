"""
One-time helper: query Google Places API (New) near Durban/eThekwini for hospitals,
pharmacies, and clinic-type places; enrich with Place Details; optionally probe
public contact emails from official websites; export JSON for **manual review only**.

Does **not** write to Firestore or production collections.

Prerequisites:
  - `GOOGLE_PLACES_API_KEY` in `apps/api/.env` (same as `google_places_api_key` / Settings),
    or export the key in the environment.
  - Places API (New) enabled for the key's Google Cloud project.
  - Billing enabled (Places usage is billable beyond free tier).

Run from `apps/api`:

    python scripts/find_durban_facilities.py

Output:
    apps/api/data/durban_facility_candidates.json
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from app.core.config import settings

PLACES_NEARBY = "https://places.googleapis.com/v1/places:searchNearby"
PLACES_BASE = "https://places.googleapis.com/v1"

# Metro coverage: several anchors so Nearby (max 20/req) does not miss whole areas.
DURBAN_ANCHORS: list[tuple[float, float, str]] = [
    (-29.8587, 31.0218, "Durban CBD"),
    (-29.7264, 31.0684, "Umhlanga / north coast corridor"),
    (-29.9050, 30.9750, "West / Pinetown side"),
    (-29.9200, 31.0350, "South / Chatsworth corridor"),
]

# (Places includedType, export `type` field)
SEARCH_TYPES: tuple[tuple[str, str], ...] = (
    ("hospital", "hospital"),
    ("pharmacy", "pharmacy"),
    ("doctor", "clinic"),  # GP-style practices
    ("medical_clinic", "clinic"),  # walk-in / medical clinic when Places returns this type
)

RADIUS_METERS = 18_000
NEARBY_FIELD_MASK = (
    "places.id,places.name,places.displayName,places.formattedAddress,places.location,"
    "places.nationalPhoneNumber,places.types"
)
DETAIL_FIELD_MASK = (
    "id,name,displayName,formattedAddress,nationalPhoneNumber,internationalPhoneNumber,"
    "websiteUri,location,regularOpeningHours,types,adrFormatAddress,addressComponents"
)

EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+\.[A-Za-z]{2,}\b"
)

DISALLOWED_LOCAL = frozenset(
    {
        "noreply",
        "no-reply",
        "donotreply",
        "postmaster",
        "abuse",
        "bounce",
        "mailer-daemon",
        "newsletter",
        "notifications",
        "automated",
        "support+",
    }
)

DISALLOWED_DOMAIN_SUFFIXES = (
    "google.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "youtube.com",
    "example.com",
    "test.com",
    "schema.org",
    "gstatic.com",
    "googleapis.com",
    "w3.org",
)


def _api_key(cli: str | None) -> str:
    key = (cli or "").strip() or settings.google_places_api_key.strip()
    if not key:
        print(
            "Missing Google Places API key. Set `google_places_api_key` in apps/api/.env "
            "or pass --api-key.",
            file=sys.stderr,
        )
        sys.exit(1)
    return key


def normalize_google_place_id(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip()
    if s.startswith("places/"):
        return s.split("/", 1)[1]
    return s


def _place_id_from_place_obj(place: dict[str, Any]) -> str:
    rid = str(place.get("id") or "").strip()
    if rid:
        return normalize_google_place_id(rid)
    name = str(place.get("name") or "").strip()
    return normalize_google_place_id(name)


def _norm_name(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _norm_addr(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _norm_phone(s: str | None) -> str:
    if not s:
        return ""
    return re.sub(r"\D", "", s)


def _headers(api_key: str, field_mask: str) -> dict[str, str]:
    return {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": field_mask,
        "Content-Type": "application/json",
    }


def search_nearby(
    client: httpx.Client,
    api_key: str,
    lat: float,
    lng: float,
    radius_m: int,
    included_type: str,
) -> list[dict[str, Any]]:
    body = {
        "includedTypes": [included_type],
        "maxResultCount": 20,
        "locationRestriction": {
            "circle": {
                "center": {"latitude": lat, "longitude": lng},
                "radius": float(radius_m),
            }
        },
    }
    r = client.post(PLACES_NEARBY, headers=_headers(api_key, NEARBY_FIELD_MASK), json=body)
    r.raise_for_status()
    return list(r.json().get("places") or [])


def fetch_place_details(client: httpx.Client, api_key: str, place_id: str) -> dict[str, Any]:
    # New API: GET https://places.googleapis.com/v1/places/{place_id}
    from urllib.parse import quote

    path_id = quote(place_id, safe="")
    url = f"{PLACES_BASE}/places/{path_id}"
    r = client.get(url, headers=_headers(api_key, DETAIL_FIELD_MASK))
    r.raise_for_status()
    return r.json()


def _format_opening_hours(detail: dict[str, Any]) -> str:
    roh = detail.get("regularOpeningHours") or {}
    desc = roh.get("weekdayDescriptions")
    if isinstance(desc, list) and desc:
        return " | ".join(str(x) for x in desc if str(x).strip())
    if isinstance(roh.get("openNow"), bool):
        return "Open now" if roh["openNow"] else "Check hours with facility"
    return ""


def _infer_city_province(formatted_address: str, adr: str) -> tuple[str, str]:
    blob = f"{formatted_address} {adr}".lower()
    province = "KwaZulu-Natal"
    if "kwazulu" in blob or "kzn" in blob:
        province = "KwaZulu-Natal"
    city = "Durban"
    if "pinetown" in blob:
        city = "Pinetown"
    elif "umhlanga" in blob:
        city = "Umhlanga"
    elif "westville" in blob:
        city = "Westville"
    elif "chatsworth" in blob:
        city = "Chatsworth"
    elif "amanzimtoti" in blob:
        city = "Amanzimtoti"
    elif "ballito" in blob:
        city = "Ballito"
    return city, province


def _is_public_contact_email(addr: str) -> bool:
    addr = addr.strip().lower().rstrip(".,);:]\"'")
    m = EMAIL_RE.fullmatch(addr)
    if not m:
        m2 = EMAIL_RE.search(addr)
        if not m2:
            return False
        addr = m2.group(0).lower()
    local, _, domain = addr.partition("@")
    if not local or not domain:
        return False
    for p in DISALLOWED_LOCAL:
        if local.startswith(p) or local == p.rstrip("+"):
            return False
    for suf in DISALLOWED_DOMAIN_SUFFIXES:
        if domain == suf or domain.endswith("." + suf):
            return False
    if len(addr) > 120:
        return False
    return True


def _score_email(addr: str) -> int:
    local = addr.split("@", 1)[0].lower()
    score = 0
    for kw, pts in (
        ("appointments", 40),
        ("booking", 35),
        ("reception", 30),
        ("info", 25),
        ("contact", 25),
        ("enquiries", 20),
        ("enquiry", 20),
        ("hello", 15),
        ("office", 10),
    ):
        if kw in local:
            score += pts
    return score


def _extract_emails_from_text(text: str) -> list[str]:
    text = html_lib.unescape(text)
    found = EMAIL_RE.findall(text)
    out: list[str] = []
    seen: set[str] = set()
    for e in found:
        el = e.lower()
        if el in seen:
            continue
        seen.add(el)
        if _is_public_contact_email(el):
            out.append(el)
    return out


def _pick_best_email(candidates: list[str]) -> str | None:
    best: str | None = None
    best_score = -1
    for e in candidates:
        s = _score_email(e)
        if s > best_score:
            best_score = s
            best = e
    return best


def _fetch_html(client: httpx.Client, url: str) -> str | None:
    try:
        r = client.get(
            url,
            follow_redirects=True,
            timeout=12.0,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; DHA-facility-research/1.0; +https://github.com/)",
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            },
        )
        if r.status_code >= 400:
            return None
        if len(r.content) > 800_000:
            return None
        return r.text
    except Exception:
        return None


def discover_public_email(client: httpx.Client, website_uri: str | None) -> str | None:
    if not website_uri or not str(website_uri).strip():
        return None
    base = str(website_uri).strip()
    if not base.startswith(("http://", "https://")):
        base = "https://" + base.lstrip("/")
    parsed = urlparse(base)
    if not parsed.netloc:
        return None

    paths_to_try = ["", "/contact", "/contact-us", "/en/contact", "/contact-us.html", "/about/contact"]
    collected: list[str] = []
    for path in paths_to_try:
        url = base if path == "" else urljoin(base.rstrip("/") + "/", path.lstrip("/"))
        html = _fetch_html(client, url)
        if not html:
            continue
        collected.extend(_extract_emails_from_text(html))
        time.sleep(0.15)

    return _pick_best_email(collected)


def dedupe_records(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_pid: dict[str, dict[str, Any]] = {}
    for row in rows:
        pid = str(row.get("google_place_id") or "").strip()
        if pid:
            by_pid.setdefault(pid, row)
            continue
        # Should not happen if Places always returns id
        key = (_norm_name(str(row.get("name", ""))), _norm_addr(str(row.get("address", ""))), _norm_phone(row.get("phone")))
        noid = "__noid__:" + "|".join(key)
        by_pid.setdefault(noid, row)

    deduped = list(by_pid.values())
    seen_fuzzy: set[tuple[str, str, str]] = set()
    final: list[dict[str, Any]] = []
    for row in deduped:
        fuzzy = (
            _norm_name(str(row.get("name", ""))),
            _norm_addr(str(row.get("address", ""))),
            _norm_phone(row.get("phone")),
        )
        if fuzzy in seen_fuzzy:
            continue
        seen_fuzzy.add(fuzzy)
        final.append(row)
    final.sort(key=lambda r: (_norm_name(str(r.get("name", ""))), str(r.get("type", ""))))
    return final


def run(*, api_key: str | None, dry_run: bool) -> Path:
    key = _api_key(api_key)
    out_path = _API_ROOT / "data" / "durban_facility_candidates.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    raw_places: list[tuple[dict[str, Any], str]] = []  # (place_summary, export_type)
    seen_search: set[str] = set()

    with httpx.Client(timeout=30.0) as client:
        for lat, lng, label in DURBAN_ANCHORS:
            for included, export_type in SEARCH_TYPES:
                try:
                    places = search_nearby(client, key, lat, lng, RADIUS_METERS, included)
                except httpx.HTTPStatusError as e:
                    print(f"searchNearby failed ({label}, {included}): {e.response.status_code} {e.response.text[:200]}", file=sys.stderr)
                    raise
                for p in places:
                    pid = _place_id_from_place_obj(p)
                    if pid in seen_search:
                        continue
                    seen_search.add(pid)
                    raw_places.append((p, export_type))
                time.sleep(0.2)

        rows: list[dict[str, Any]] = []
        for i, (p, export_type) in enumerate(raw_places):
            pid = _place_id_from_place_obj(p)
            try:
                detail = fetch_place_details(client, key, pid)
            except httpx.HTTPStatusError as e:
                print(f"details failed for {pid}: {e.response.status_code}", file=sys.stderr)
                time.sleep(0.3)
                continue

            canonical_id = normalize_google_place_id(str(detail.get("id") or detail.get("name") or "")) or pid

            name = str(detail.get("displayName", {}).get("text") or p.get("displayName", {}).get("text") or "").strip()
            address = str(detail.get("formattedAddress") or p.get("formattedAddress") or "").strip()
            phone = detail.get("nationalPhoneNumber") or detail.get("internationalPhoneNumber") or p.get("nationalPhoneNumber")
            phone = str(phone).strip() if phone else None

            loc = detail.get("location") or {}
            lat_v = loc.get("latitude")
            lng_v = loc.get("longitude")
            if lat_v is None and isinstance(p.get("location"), dict):
                lat_v = p["location"].get("latitude")
                lng_v = p["location"].get("longitude")

            website = detail.get("websiteUri")
            website = str(website).strip() if website else None

            adr_fmt = str(detail.get("adrFormatAddress") or "")
            city, province = _infer_city_province(address, adr_fmt)
            opening_hours = _format_opening_hours(detail)

            email: str | None = None
            if website:
                email = discover_public_email(client, website)
                time.sleep(0.12)

            accepts = bool(email)

            rows.append(
                {
                    "name": name,
                    "type": export_type,
                    "address": address,
                    "city": city,
                    "province": province,
                    "phone": phone,
                    "email": email,
                    "website": website,
                    "latitude": float(lat_v) if lat_v is not None else None,
                    "longitude": float(lng_v) if lng_v is not None else None,
                    "opening_hours": opening_hours,
                    "google_place_id": canonical_id,
                    "source": "google_places",
                    "verified": False,
                    "accepts_email_booking": accepts,
                }
            )
            if (i + 1) % 10 == 0:
                print(f"Processed {i + 1}/{len(raw_places)} places…")
            time.sleep(0.08)

    final_rows = dedupe_records(rows)

    payload = {
        "_meta": {
            "description": "Google Places candidates near Durban/eThekwini for manual review. Do not import verbatim without verification.",
            "anchors": [{"lat": a[0], "lng": a[1], "label": a[2]} for a in DURBAN_ANCHORS],
            "search_types": [{"places_included_type": a[0], "export_type": a[1]} for a in SEARCH_TYPES],
            "radius_meters": RADIUS_METERS,
            "count": len(final_rows),
        },
        "facilities": final_rows,
    }

    if dry_run:
        print(json.dumps({"count": len(final_rows), "sample": final_rows[:3]}, indent=2))
        return out_path

    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(final_rows)} facilities to {out_path}")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Google Places healthcare candidates near Durban.")
    parser.add_argument(
        "--api-key",
        default=None,
        help="Override API key (otherwise uses google_places_api_key from apps/api/.env).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print summary only; do not write JSON file.",
    )
    args = parser.parse_args()
    run(api_key=args.api_key, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
