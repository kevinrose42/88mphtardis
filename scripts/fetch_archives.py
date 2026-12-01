#!/usr/bin/env python3
"""
Fetches and compiles open-data geolocated historical photograph archives into
compact, self-describing location-grouped JSON files under data/archives/:

  1. oldsf      — OldSF.org (San Francisco Public Library, ~13,162 photos)
  2. oldnyc     — OldNYC.org (New York Public Library Milstein Collection, ~49,101 photos)
  3. oldto      — OldTO.org (City of Toronto Archives, ~33,212 live GCS photos)
  4. oldams     — OldAMS (Stadsarchief Amsterdam, ~38,568 photos)
  5. yesterdays — Yesterdays.today (Richmond & Charlottesville VA + Inland Empire CA, ~17,797 photos)
  6. oldphilly  — OldPhilly.org (Philadelphia City Archives / PhillyHistory.org, ~128,812 photos)
  7. smapshot   — sMapshot (ETH Library, swisstopo, Zurich/Bern/Fribourg Archives, Germany, Austria, Luxembourg, ~112,200 photos)
  8. oldperth   — OldPerth.org.au (State Library of Western Australia & Curtin HIVE, ~8,948 photos)
  9. imaginerio   — imagineRio (Rice University & Instituto Moreira Salles, Rio de Janeiro, ~4,549 views)
 10. smvk         — Swedish National Museums of World Culture (via K-samsök / Kringla, ~1,788 photos)
 11. pastvu       — PastVu World Cities (27 iconic cities across 6 continents, ~125,000 photos)
 12. photogrammar — Photogrammar / Library of Congress FSA-OWI (1935–1944 US nationwide, ~83,600 photos)
 13. fortepan     — Fortepan Hungary & Budapest (CC-BY-SA 1900–1990, ~45,700 photos)
 14. curatescape  — Curatescape Historic Cities Network (15 preservation city maps, ~8,200 landmarks)

Usage:
  python3 scripts/fetch_archives.py [--archives oldsf oldnyc ...]
                                    [--out-dir data/archives]
                                    [--raw-cache /path/to/raw]
"""

import argparse
import datetime
import html as html_lib
import io
import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

OLDSF_LATLONS_URL = "https://raw.githubusercontent.com/danvk/oldsf.github.io/master/lat-lons.js"
OLDSF_RECORDS_URL = "https://raw.githubusercontent.com/danvk/oldsf.github.io/master/records.js.zip"
OLDNYC_DATA_URL = "https://raw.githubusercontent.com/oldnyc/oldnyc.github.io/master/data.json"
OLDTO_GEOJSON_URL = "https://raw.githubusercontent.com/sidewalklabs/oldto/master/data/images.geojson"
OLDAMS_PLACES_URL = "https://raw.githubusercontent.com/oldams-nl/oldams/main/data/places.ndjson"
OLDAMS_PHOTOS_URL = "https://raw.githubusercontent.com/oldams-nl/oldams/main/data/photos.ndjson"
YESTERDAYS_GEOREFS_URL = "https://yesterdays.today/api/v2/georeferences/?page_size=100"
YESTERDAYS_IMAGES_URL = "https://yesterdays.today/api/v2/images/?georeferenced=true&page_size=100"
OLDPHILLY_BASE_URL = "https://oldphilly.org"
SMAPSHOT_API_URL = "https://smapshot.heig-vd.ch/api/v1"
OLDPERTH_BASE_URL = "https://www.oldperth.org.au"
IMAGINERIO_DOCS_URL = "https://search.imaginerio.org/documents"
KSAMSOK_API_URL = "https://kulturarvsdata.se/ksamsok/api"
PASTVU_API_URL = "https://api.pastvu.com/api2"
PHOTOGRAMMAR_SQL_URL = "https://digitalscholarshiplab.cartodb.com/api/v2/sql"
FORTEPAN_ELASTIC_URL = "https://fortepan.hu/api/elastic/prod/media/_search"


def fetch_bytes(url: str, cache_file: Path | None = None, timeout: int = 90) -> bytes:
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        return cache_file.read_bytes()
    print(f"  Downloading {url} ...")
    last_err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                if cache_file:
                    cache_file.parent.mkdir(parents=True, exist_ok=True)
                    cache_file.write_bytes(data)
                return data
        except Exception as exc:
            last_err = exc
            time.sleep(0.8 * (2**attempt))
    raise RuntimeError(f"Failed to download {url}: {last_err}")


def clean_str(val, max_len: int = 0) -> str:
    if val is None:
        return ""
    s = html_lib.unescape(str(val))
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    if max_len and len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def extract_year(text) -> int | None:
    if text is None:
        return None
    if isinstance(text, int):
        return text if 1820 <= text <= 2026 else None
    m = re.search(r"\b(18[2-9]\d|19\d{2}|20[0-2]\d)s?\b", str(text))
    if m:
        yr = int(m.group(1))
        if 1820 <= yr <= 2026:
            return yr
    return None


def extract_year_from_title(title: str) -> int | None:
    """Extract a year from a photo title only when clearly a date, avoiding street numbers like '1834 Monument Ave.'."""
    if not title:
        return None
    # Match (1929), [1929], c. 1929, ca. 1929, circa 1929, or trailing ', 1929' / ' 1929.'
    for pat in (
        r"[\(\[]\s*(?:c\.?|ca\.?|circa)?\s*(18[2-9]\d|19\d{2}|20[0-2]\d)s?\s*[\)\]]",
        r"\b(?:circa|ca\.|c\.|in|year)\s+(18[2-9]\d|19\d{2}|20[0-2]\d)s?\b",
        r",\s*(18[2-9]\d|19\d{2}|20[0-2]\d)s?\.?\s*$",
    ):
        m = re.search(pat, title, re.I)
        if m:
            yr = int(m.group(1))
            if 1820 <= yr <= 2026:
                return yr
    return None


def trim_row(row: list) -> list:
    """Trim trailing None/empty elements beyond the base 7 fields to keep JSON ultra-compact."""
    out = list(row)
    while len(out) > 7 and (out[-1] is None or out[-1] == ""):
        out.pop()
    return out


def pack_locations(coord_buckets: dict) -> list:
    locations_out = []
    for (lat, lng), items in sorted(
        coord_buckets.items(), key=lambda kv: (-len(kv[1]), kv[0][0], kv[0][1])
    ):
        items.sort(key=lambda r: (r[3] if r[3] is not None else 9999, r[0]))
        locations_out.append([lat, lng, [trim_row(r) for r in items]])
    return locations_out


def write_archive(out_dir: Path, payload: dict) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = payload["slug"]
    out_path = out_dir / f"{slug}.json"
    serialized = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    out_path.write_text(serialized + "\n", encoding="utf-8")
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(
        f"  -> Wrote {out_path.name} ({size_mb:.2f} MB): "
        f"{payload['geolocatedCount']:,} photos across {payload['uniqueLocationCount']:,} locations"
    )
    return {
        "slug": slug,
        "file": f"data/archives/{slug}.json",
        "title": payload["title"],
        "shortTitle": payload["shortTitle"],
        "badge": payload["badge"],
        "city": payload["city"],
        "sourceUrl": payload["sourceUrl"],
        "center": payload["center"],
        "zoom": payload["zoom"],
        "totalCatalogPhotos": payload["totalCatalogPhotos"],
        "geolocatedCount": payload["geolocatedCount"],
        "uniqueLocationCount": payload["uniqueLocationCount"],
        "sizeBytes": out_path.stat().st_size,
    }


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# 1. OldSF (San Francisco Public Library via OldSF.org)
# ---------------------------------------------------------------------------
def build_oldsf(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[1/5] Building OldSF (San Francisco Public Library)...")
    ll_bytes = fetch_bytes(
        OLDSF_LATLONS_URL, raw_cache / "oldsf_latlons.js" if raw_cache else None
    )
    rec_zip = fetch_bytes(
        OLDSF_RECORDS_URL, raw_cache / "oldsf_records.js.zip" if raw_cache else None
    )

    ll_text = ll_bytes.decode("utf-8", errors="replace")
    m = re.search(r"var\s+lat_lons\s*=\s*(\{.*\})\s*;?", ll_text, re.S)
    lat_lons = json.loads(m.group(1))

    zf = zipfile.ZipFile(io.BytesIO(rec_zip))
    records = json.loads(zf.read("records.js").decode("utf-8", errors="replace"))
    rec_by_id = {r["id"]: r for r in records if isinstance(r, dict) and r.get("id")}

    buckets = defaultdict(list)
    seen = set()

    for coord_str, items in lat_lons.items():
        try:
            lat_s, lng_s = coord_str.split(",", 1)
            lat, lng = round(float(lat_s), 6), round(float(lng_s), 6)
        except Exception:
            continue
        if not (37.6 <= lat <= 37.9 and -122.6 <= lng <= -122.3):
            continue
        for entry in items:
            if not isinstance(entry, list) or len(entry) < 3:
                continue
            y0, y1, pid = entry[0], entry[1], str(entry[2]).strip()
            if not pid or pid in seen:
                continue
            seen.add(pid)
            rec = rec_by_id.get(pid) or {}
            title = clean_str(rec.get("title")) or f"San Francisco ({pid})"
            raw_date = clean_str(rec.get("date"))
            year = extract_year(raw_date)
            if year is None and isinstance(y0, int) and isinstance(y1, int) and y0 == y1 and 1840 <= y0 <= 2010:
                year = y0
            if year is None:
                year = extract_year_from_title(title)
            year_label = raw_date or (str(year) if year else "Undated")

            notes_parts = [clean_str(rec.get("note")), clean_str(rec.get("folder")), clean_str(rec.get("description"))]
            notes = " · ".join(p for p in notes_parts if p)

            # [id, title, yearLabel, year, notes, w, h]
            buckets[(lat, lng)].append(
                [pid, title, year_label, year, notes, 600, 450]
            )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "oldsf",
        "title": "OldSF — San Francisco Public Library",
        "shortTitle": "OldSF (SFPL)",
        "badge": "SFPL",
        "city": "San Francisco, CA",
        "sourceUrl": "https://www.oldsf.org/",
        "publisher": "San Francisco Public Library (via OldSF.org)",
        "rights": (
            "Photographs from the San Francisco Public Library Historical Photograph Collection, "
            "geocoded by OldSF.org (Apache 2.0 metadata). Responsibility for copyright compliance "
            "rests with the user."
        ),
        "center": [37.768, -122.435],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": len(records),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://s3-us-west-1.amazonaws.com/oldsf/thumb/{v}.jpg",
                "preview": "https://s3-us-west-1.amazonaws.com/oldsf/images/{v}.jpg",
                "full": "https://s3-us-west-1.amazonaws.com/oldsf/images/{v}.jpg",
                "page": "https://www.oldsf.org/#g:{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 2. OldNYC (New York Public Library Milstein Collection via OldNYC.org)
# ---------------------------------------------------------------------------
def build_oldnyc(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[2/5] Building OldNYC (New York Public Library)...")
    raw_bytes = fetch_bytes(
        OLDNYC_DATA_URL, raw_cache / "oldnyc_data.json" if raw_cache else None, timeout=120
    )
    data = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    photos = data.get("photos", [])

    buckets = defaultdict(list)
    seen = set()

    for p in photos:
        pid = str(p.get("photo_id") or "").strip()
        loc = p.get("location") or {}
        lat, lng = loc.get("lat"), loc.get("lon")
        if not pid or pid in seen or lat is None or lng is None:
            continue
        try:
            lat, lng = round(float(lat), 6), round(float(lng), 6)
        except Exception:
            continue
        if not (40.4 <= lat <= 41.0 and -74.35 <= lng <= -73.6):
            continue

        img_url = str(p.get("image_url") or "")
        if not img_url:
            continue

        rule_key = None
        img_key = None
        if img_url.startswith("https://oldnyc-assets.nypl.org/600px/") and img_url.endswith(".jpg"):
            stem = img_url[len("https://oldnyc-assets.nypl.org/600px/") : -4]
            if stem != pid:
                img_key = stem
        elif img_url.startswith("https://www.oldnyc.org/rotated-assets/600px/") and img_url.endswith(".jpg"):
            rule_key = "rot"
            stem = img_url[len("https://www.oldnyc.org/rotated-assets/600px/") : -4]
            if stem != pid:
                img_key = stem
        elif img_url.startswith("https://images.nypl.org/?id="):
            rule_key = "nypl"
            m_id = re.search(r"id=([^&]+)", img_url)
            stem = m_id.group(1) if m_id else pid
            if stem != pid:
                img_key = stem
        else:
            continue

        seen.add(pid)
        title = clean_str(p.get("title") or p.get("original_title"))
        if not title:
            geo_src = (p.get("geocode") or {}).get("source")
            title = clean_str(geo_src) or f"New York City ({pid})"

        raw_date = clean_str(p.get("date"))
        year = extract_year(raw_date)
        if year is None:
            year = extract_year_from_title(title) or extract_year(p.get("text"))
        year_label = raw_date or (str(year) if year else "Undated")

        notes = clean_str(p.get("text"), max_len=360)
        w = int(p.get("width") or 600)
        h = int(p.get("height") or 450)

        nypl_url = str(p.get("nypl_url") or "")
        page_token = None
        if nypl_url.startswith("https://digitalcollections.nypl.org/items/"):
            page_token = nypl_url[len("https://digitalcollections.nypl.org/items/") :].strip("/")
        elif nypl_url:
            page_token = nypl_url

        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, page_token]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "oldnyc",
        "title": "OldNYC — New York Public Library",
        "shortTitle": "OldNYC (NYPL)",
        "badge": "NYC",
        "city": "New York City, NY",
        "sourceUrl": "https://www.oldnyc.org/",
        "publisher": "New York Public Library Milstein Collection (via OldNYC.org)",
        "rights": (
            "Photographs from the New York Public Library Milstein Division of United States History, "
            "Local History and Genealogy, mapped by OldNYC.org (Apache 2.0)."
        ),
        "center": [40.7306, -73.9866],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": len(photos),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "pageTemplate": "https://digitalcollections.nypl.org/items/{p}",
        "urlRules": {
            "default": {
                "thumb": "https://oldnyc-assets.nypl.org/thumb/{v}.jpg",
                "preview": "https://oldnyc-assets.nypl.org/600px/{v}.jpg",
                "full": "https://oldnyc-assets.nypl.org/600px/{v}.jpg",
                "page": "https://www.oldnyc.org/#{id}",
            },
            "rot": {
                "thumb": "https://www.oldnyc.org/rotated-assets/thumb/{v}.jpg",
                "preview": "https://www.oldnyc.org/rotated-assets/600px/{v}.jpg",
                "full": "https://www.oldnyc.org/rotated-assets/600px/{v}.jpg",
                "page": "https://www.oldnyc.org/#{id}",
            },
            "nypl": {
                "thumb": "https://images.nypl.org/?id={v}&t=w",
                "preview": "https://images.nypl.org/?id={v}&t=w",
                "full": "https://images.nypl.org/?id={v}&t=w",
                "page": "https://www.oldnyc.org/#{id}",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 3. OldTO (City of Toronto Archives via OldTO.org / Sidewalk Labs)
# ---------------------------------------------------------------------------
def build_oldto(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[3/5] Building OldTO (City of Toronto Archives)...")
    raw_bytes = fetch_bytes(
        OLDTO_GEOJSON_URL, raw_cache / "oldto_images.geojson" if raw_cache else None, timeout=120
    )
    fc = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    features = fc.get("features", [])

    GCS_PREFIX = "https://storage.googleapis.com/sidewalk-old-toronto/images/"
    buckets = defaultdict(list)
    seen = set()

    for feat in features:
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates")
        props = feat.get("properties") or {}
        img = props.get("image") or {}
        img_url = str(img.get("url") or "")

        # Keep only live City of Toronto Archives GCS images (skip dead TPL links)
        if not coords or len(coords) < 2 or not img_url.startswith(GCS_PREFIX):
            continue

        pid = str(feat.get("id") or "").strip()
        if not pid or pid in seen:
            continue
        try:
            lng, lat = round(float(coords[0]), 6), round(float(coords[1]), 6)
        except Exception:
            continue
        if not (43.5 <= lat <= 44.0 and -79.8 <= lng <= -79.0):
            continue

        seen.add(pid)
        img_file = img_url[len(GCS_PREFIX) :]
        title = clean_str(props.get("title")) or f"Toronto Archives #{pid}"
        af = props.get("archives_fields") or {}
        raw_date = clean_str(props.get("date") or af.get("date"))
        year = extract_year(raw_date) or extract_year_from_title(title)
        year_label = raw_date or (str(year) if year else "Undated")

        notes_parts = [
            clean_str(af.get("citation")),
            clean_str(af.get("physical_desc")),
        ]
        notes = " · ".join(p for p in notes_parts if p)
        w = int(img.get("width") or 800)
        h = int(img.get("height") or 600)

        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, w, h, img_file]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "oldto",
        "title": "OldTO — City of Toronto Archives",
        "shortTitle": "OldTO (Toronto)",
        "badge": "TO",
        "city": "Toronto, ON",
        "sourceUrl": "https://www.oldto.org/",
        "publisher": "City of Toronto Archives (via OldTO / Sidewalk Labs)",
        "rights": (
            "Digitized historical photographs from the City of Toronto Archives, mapped by "
            "OldTO (Apache 2.0). Please credit the City of Toronto Archives with citation."
        ),
        "center": [43.6532, -79.3832],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": len(features),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://storage.googleapis.com/sidewalk-old-toronto/thumbnails/{v}",
                "preview": "https://storage.googleapis.com/sidewalk-old-toronto/images/{v}",
                "full": "https://storage.googleapis.com/sidewalk-old-toronto/images/{v}",
                "page": "https://gencat.eloquent-systems.com/city-of-toronto-archives-m-permalink.html?key={id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 4. OldAMS (Stadsarchief Amsterdam via oldams-nl/oldams)
# ---------------------------------------------------------------------------
def build_oldams(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[4/5] Building OldAMS (Stadsarchief Amsterdam)...")
    places_bytes = fetch_bytes(
        OLDAMS_PLACES_URL, raw_cache / "oldams_places.ndjson" if raw_cache else None
    )
    photos_bytes = fetch_bytes(
        OLDAMS_PHOTOS_URL, raw_cache / "oldams_photos.ndjson" if raw_cache else None
    )

    places = {}
    for line in places_bytes.decode("utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        p = json.loads(line)
        lat, lng = p.get("lat"), p.get("lng")
        if lat is not None and lng is not None and 52.2 < lat < 52.5 and 4.6 < lng < 5.1:
            places[p["id"]] = (round(float(lat), 6), round(float(lng), 6), clean_str(p.get("address")))

    buckets = defaultdict(list)
    seen = set()
    total_rows = 0

    for line in photos_bytes.decode("utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        total_rows += 1
        row = json.loads(line)
        place = places.get(row.get("place_id"))
        enc = clean_str(row.get("enclosure_url"))
        guid = clean_str(row.get("guid") or row.get("id"))
        if not place or not enc or not guid or guid in seen:
            continue
        seen.add(guid)
        lat, lng, addr = place

        title = clean_str(row.get("title") or row.get("subject") or addr) or f"Amsterdam ({guid})"
        raw_date = clean_str(row.get("dt"))
        year = extract_year(row.get("year")) or extract_year(raw_date)
        year_label = raw_date or (str(year) if year else "Undated")

        notes_parts = [
            clean_str(row.get("description"), max_len=240),
            f"Address: {addr}" if addr and addr.lower() not in title.lower() else "",
            clean_str(row.get("creator")),
        ]
        notes = " · ".join(x for x in notes_parts if x)
        w = int(row.get("width") or 500)
        h = int(row.get("height") or 500)

        buckets[(lat, lng)].append([guid, title, year_label, year, notes, w, h, enc])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "oldams",
        "title": "OldAMS — Stadsarchief Amsterdam",
        "shortTitle": "OldAMS (Amsterdam)",
        "badge": "AMS",
        "city": "Amsterdam, NL",
        "sourceUrl": "https://github.com/oldams-nl/oldams",
        "publisher": "Stadsarchief Amsterdam (via OldAMS)",
        "rights": (
            "Photographs belong to Stadsarchief Amsterdam (Amsterdam City Archive) and credited "
            "photographers/collections. Linked via Stadsarchief's public image service."
        ),
        "center": [52.3676, 4.9041],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": total_rows,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://images.memorix.nl/ams/thumb/350x350/{v}",
                "preview": "https://images.memorix.nl/ams/thumb/1000x1000/{v}",
                "full": "https://images.memorix.nl/ams/thumb/1000x1000/{v}",
                "page": "https://archief.amsterdam/beeldbank/detail/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 5. Yesterdays.today (Richmond & Charlottesville VA + Inland Empire CA)
# ---------------------------------------------------------------------------
def fetch_paginated_yesterdays(start_url: str, item_key: str, label: str, workers: int = 6) -> list:
    import math
    from concurrent.futures import ThreadPoolExecutor, as_completed

    def fetch_one(url: str) -> dict:
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except Exception as exc:
                last_err = exc
                time.sleep(0.8 * (2**attempt))
        raise RuntimeError(f"Failed fetching {url}: {last_err}")

    t0 = time.time()
    first = fetch_one(start_url)
    first_batch = first.get(item_key, [])
    total = int(first.get("count") or len(first_batch))
    page_size = max(1, len(first_batch))
    total_pages = max(1, math.ceil(total / page_size))
    print(
        f"  [{label}] page 1/{total_pages}: {len(first_batch)} / {total:,} ({time.time() - t0:.1f}s)",
        flush=True,
    )

    pages: dict[int, list] = {1: first_batch}
    if total_pages > 1:
        sep = "&" if "?" in start_url else "?"
        done = 1
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {
                pool.submit(fetch_one, f"{start_url}{sep}page={p}"): p
                for p in range(2, total_pages + 1)
            }
            for fut in as_completed(futs):
                p = futs[fut]
                data = fut.result()
                pages[p] = data.get(item_key, [])
                done += 1
                if done % 30 == 0 or done == total_pages:
                    fetched = sum(len(v) for v in pages.values())
                    print(
                        f"  [{label}] {done}/{total_pages} pages: {fetched:,} / {total:,} "
                        f"({time.time() - t0:.1f}s)",
                        flush=True,
                    )

    items = []
    for p in range(1, total_pages + 1):
        items.extend(pages.get(p, []))
    return items


def build_yesterdays(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[5/5] Building Yesterdays.today (Richmond VA, Inland Empire CA, Charlottesville VA)...")
    georef_cache = raw_cache / "yesterdays_georefs.json" if raw_cache else None
    images_cache = raw_cache / "yesterdays_images.json" if raw_cache else None

    if georef_cache and georef_cache.exists():
        print(f"  Using cached {georef_cache.name}")
        georefs = json.loads(georef_cache.read_text(encoding="utf-8"))
    else:
        georefs = fetch_paginated_yesterdays(YESTERDAYS_GEOREFS_URL, "features", "georefs")
        if georef_cache:
            georef_cache.parent.mkdir(parents=True, exist_ok=True)
            georef_cache.write_text(json.dumps(georefs, separators=(",", ":")), encoding="utf-8")

    if images_cache and images_cache.exists():
        print(f"  Using cached {images_cache.name}")
        images = json.loads(images_cache.read_text(encoding="utf-8"))
    else:
        images = fetch_paginated_yesterdays(YESTERDAYS_IMAGES_URL, "results", "images")
        if images_cache:
            images_cache.parent.mkdir(parents=True, exist_ok=True)
            images_cache.write_text(json.dumps(images, separators=(",", ":")), encoding="utf-8")

    img_meta = {img["id"]: img for img in images if isinstance(img, dict) and img.get("id") is not None}

    buckets = defaultdict(list)
    seen_img_ids = set()

    for feat in georefs:
        geom = feat.get("geometry") or {}
        coords = geom.get("coordinates")
        props = feat.get("properties") or {}
        img_id = props.get("image_id")
        if not coords or len(coords) < 2 or img_id is None or img_id in seen_img_ids:
            continue
        try:
            lng, lat = round(float(coords[0]), 6), round(float(coords[1]), 6)
        except Exception:
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            continue

        seen_img_ids.add(img_id)
        meta = img_meta.get(img_id) or {}
        title = clean_str(meta.get("title") or props.get("image_title")) or f"Yesterdays #{img_id}"
        raw_date = clean_str(meta.get("date_display") or meta.get("original_date"))
        year = extract_year(raw_date) or extract_year_from_title(title)
        year_label = raw_date or (str(year) if year else "Undated")

        col = meta.get("collection") or {}
        notes_parts = [
            clean_str(col.get("source_name")),
            clean_str(col.get("name")),
            clean_str(meta.get("creator")),
        ]
        notes = " · ".join(x for x in notes_parts if x)

        # Extract thumbnail revision number if not /1/
        thumb_url = str(meta.get("thumbnail") or props.get("image_thumbnail") or "")
        m_rev = re.search(r"/images/\d+/(\d+)/thumbnail\.webp", thumb_url)
        img_key = f"{img_id}/{m_rev.group(1)}" if m_rev and m_rev.group(1) != "1" else None
        rule_key = "rev" if img_key else None

        buckets[(lat, lng)].append(
            [str(img_id), title, year_label, year, notes, 600, 450, img_key, rule_key]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "yesterdays",
        "title": "Yesterdays — Richmond, Charlottesville & Inland Empire",
        "shortTitle": "Yesterdays (VA & CA)",
        "badge": "YEST",
        "city": "Richmond, VA & Inland Empire, CA",
        "sourceUrl": "https://yesterdays.today/",
        "publisher": "Yesterdays / MapRVA & Partner Historical Archives",
        "rights": (
            "Community-georeferenced historical photographs via Yesterdays.today (open data). "
            "Individual photo rights belong to the credited archival institutions."
        ),
        "center": [37.5407, -77.4360],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(images), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://cdn.yesterdays.maprva.org/images/{v}/1/thumbnail.webp",
                "preview": "https://cdn.yesterdays.maprva.org/images/{v}/original.jpg",
                "full": "https://cdn.yesterdays.maprva.org/images/{v}/original.jpg",
                "page": "https://yesterdays.today/{id}/",
            },
            "rev": {
                "thumb": "https://cdn.yesterdays.maprva.org/images/{v}/thumbnail.webp",
                "preview": "https://cdn.yesterdays.maprva.org/images/{id}/original.jpg",
                "full": "https://cdn.yesterdays.maprva.org/images/{id}/original.jpg",
                "page": "https://yesterdays.today/{id}/",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 6. OldPhilly (Philadelphia City Archives / PhillyHistory.org via OldPhilly.org)
# ---------------------------------------------------------------------------
def build_oldphilly(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[6/10] Building OldPhilly (Philadelphia City Archives / PhillyHistory.org)...")
    markers_bytes = fetch_bytes(
        f"{OLDPHILLY_BASE_URL}/markers.json",
        raw_cache / "oldphilly_markers.json" if raw_cache else None,
    )
    markers = json.loads(markers_bytes.decode("utf-8"))

    # Collect all unique chunk IDs (chunkId = int(id) // 500)
    chunk_ids = sorted(
        {
            int(pid) // 500
            for m in markers
            if isinstance(m, list) and len(m) >= 3 and isinstance(m[2], list)
            for pid in m[2]
            if str(pid).isdigit()
        }
    )

    chunks_cache = raw_cache / "oldphilly_chunks.json" if raw_cache else None
    if chunks_cache and chunks_cache.exists():
        print(f"  Using cached {chunks_cache.name} ({chunks_cache.stat().st_size / (1024*1024):.2f} MB)")
        meta_by_id = json.loads(chunks_cache.read_text(encoding="utf-8"))
    else:
        meta_by_id = {}
        t0 = time.time()

        def fetch_chunk(cid: int) -> dict:
            url = f"{OLDPHILLY_BASE_URL}/chunks/{cid}.json"
            last_err = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        return json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as exc:
                    if exc.code == 404:
                        return {}
                    last_err = exc
                    time.sleep(0.5 * (2**attempt))
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.5 * (2**attempt))
            raise RuntimeError(f"Failed fetching OldPhilly chunk {cid}: {last_err}")

        done = 0
        with ThreadPoolExecutor(max_workers=12) as pool:
            futs = {pool.submit(fetch_chunk, cid): cid for cid in chunk_ids}
            for fut in as_completed(futs):
                chunk_data = fut.result()
                if isinstance(chunk_data, dict):
                    meta_by_id.update(chunk_data)
                done += 1
                if done % 60 == 0 or done == len(chunk_ids):
                    print(
                        f"  [oldphilly] {done}/{len(chunk_ids)} chunks: "
                        f"{len(meta_by_id):,} records ({time.time() - t0:.1f}s)",
                        flush=True,
                    )
        if chunks_cache:
            chunks_cache.parent.mkdir(parents=True, exist_ok=True)
            chunks_cache.write_text(
                json.dumps(meta_by_id, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )

    buckets = defaultdict(list)
    seen = set()
    skipped_no_img = 0

    for entry in markers:
        if not isinstance(entry, list) or len(entry) < 3:
            continue
        try:
            lat, lng = round(float(entry[0]), 6), round(float(entry[1]), 6)
        except Exception:
            continue
        if not (39.70 <= lat <= 40.30 and -75.50 <= lng <= -74.80):
            continue
        id_list = entry[2]
        if not isinstance(id_list, list):
            continue

        for raw_pid in id_list:
            pid = str(raw_pid).strip()
            if not pid or pid in seen:
                continue
            rec = meta_by_id.get(pid)
            if not isinstance(rec, dict):
                continue
            thumb_u = str(rec.get("thumb") or "")
            prev_u = str(rec.get("preview") or "")
            mt = re.search(r"mediaId=(\d+)", thumb_u)
            mp = re.search(r"mediaId=(\d+)", prev_u)
            if not mt and not mp:
                skipped_no_img += 1
                continue
            t_id = mt.group(1) if mt else mp.group(1)
            p_id = mp.group(1) if mp else t_id
            img_key = f"{t_id}|{p_id}" if t_id != p_id else t_id

            seen.add(pid)
            title = clean_str(rec.get("title"), max_len=180)
            addr = clean_str(rec.get("address"), max_len=100)
            if addr.lower() in ("search this location", "unknown", "none"):
                addr = ""
            if not title:
                title = addr or f"Philadelphia (#{pid})"

            raw_date = clean_str(rec.get("date"), max_len=40)
            year = extract_year(raw_date) or extract_year_from_title(title)
            year_label = raw_date or (str(year) if year else "Undated")

            desc = clean_str(rec.get("description"), max_len=200)
            col = clean_str(rec.get("collection"), max_len=80)
            notes_parts = []
            if addr and addr.lower() not in title.lower():
                notes_parts.append(addr)
            if col:
                notes_parts.append(col)
            if desc and desc.rstrip(". ").lower() != title.rstrip(". ").lower():
                notes_parts.append(desc)
            notes = clean_str(" · ".join(notes_parts), max_len=220)

            buckets[(lat, lng)].append(
                [pid, title, year_label, year, notes, 600, 450, img_key]
            )

    if skipped_no_img:
        print(f"  [oldphilly] skipped {skipped_no_img:,} records without mediaId")

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "oldphilly",
        "title": "OldPhilly — Philadelphia City Archives",
        "shortTitle": "OldPhilly (PhillyHistory)",
        "badge": "PHL",
        "city": "Philadelphia, PA",
        "sourceUrl": "https://oldphilly.org/",
        "publisher": "Philadelphia Department of Records / PhillyHistory.org (via OldPhilly.org)",
        "rights": (
            "Historical photographs from the Philadelphia City Archives and partner collections via "
            "PhillyHistory.org, geocoded by OldPhilly.org. Images link directly to PhillyHistory.org; "
            "respect archive terms of use for any reuse."
        ),
        "center": [39.9526, -75.1652],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(meta_by_id), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://www.phillyhistory.org/PhotoArchive/MediaStream.ashx?mediaId={v0}",
                "preview": "https://www.phillyhistory.org/PhotoArchive/MediaStream.ashx?mediaId={v1}",
                "full": "https://www.phillyhistory.org/PhotoArchive/MediaStream.ashx?mediaId={v1}",
                "page": "https://www.phillyhistory.org/PhotoArchive/detail.aspx?ImageId={id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 7. sMapshot (Swiss, Alpine & European 3D-Georeferenced Historical Photos)
# ---------------------------------------------------------------------------
SMAPSHOT_EXTRA_COLLECTIONS = (
    4,   # Swiss aerial images by Walter Mittelholzer (1919–1937)
    50,  # Esslingen District Archive (Germany)
    67,  # Grand Duchy of Luxembourg
    53,  # Historical image of the city of Linz (Austria)
)


def fetch_smapshot_query(query_params: str, label: str, page_size: int = 2000, workers: int = 5) -> list:
    def fetch_page(offset: int) -> dict:
        url = f"{SMAPSHOT_API_URL}/images?{query_params}&limit={page_size}&offset={offset}"
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (2**attempt))
        raise RuntimeError(f"Failed fetching sMapshot {label} offset={offset}: {last_err}")

    t0 = time.time()
    first = fetch_page(0)
    total = int(first.get("count") or 0)
    rows_by_off = {0: first.get("rows", [])}
    offsets = list(range(page_size, total, page_size))
    print(
        f"  [smapshot/{label}] page 1/{len(offsets)+1}: {len(rows_by_off[0]):,} / {total:,} "
        f"({time.time() - t0:.1f}s)",
        flush=True,
    )

    if offsets:
        done = 1
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(fetch_page, off): off for off in offsets}
            for fut in as_completed(futs):
                off = futs[fut]
                rows_by_off[off] = fut.result().get("rows", [])
                done += 1
                if done % 10 == 0 or done == len(offsets) + 1:
                    fetched = sum(len(v) for v in rows_by_off.values())
                    print(
                        f"  [smapshot/{label}] {done}/{len(offsets)+1} pages: "
                        f"{fetched:,} / {total:,} ({time.time() - t0:.1f}s)",
                        flush=True,
                    )

    out = []
    for off in sorted(rows_by_off):
        out.extend(rows_by_off[off])
    return out


def build_smapshot(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[7/10] Building sMapshot (Switzerland, Alps, Germany, Austria & Luxembourg)...")
    owners_raw = json.loads(
        fetch_bytes(
            f"{SMAPSHOT_API_URL}/owners",
            raw_cache / "smapshot_owners.json" if raw_cache else None,
        ).decode("utf-8")
    )
    cols_raw = json.loads(
        fetch_bytes(
            f"{SMAPSHOT_API_URL}/collections?lang=en",
            raw_cache / "smapshot_collections.json" if raw_cache else None,
        ).decode("utf-8")
    )
    owner_name = {o["id"]: clean_str(o.get("name") or o.get("slug")) for o in owners_raw if isinstance(o, dict)}
    col_name = {c["id"]: clean_str(c.get("name")) for c in cols_raw if isinstance(c, dict)}

    rows_cache = raw_cache / "smapshot_rows.json" if raw_cache else None
    if rows_cache and rows_cache.exists():
        print(f"  Using cached {rows_cache.name} ({rows_cache.stat().st_size / (1024*1024):.2f} MB)")
        all_rows = json.loads(rows_cache.read_text(encoding="utf-8"))
    else:
        all_rows = fetch_smapshot_query("state[]=validated&view_type[]=terrestrial", "terrestrial")
        for cid in SMAPSHOT_EXTRA_COLLECTIONS:
            all_rows.extend(
                fetch_smapshot_query(f"state[]=validated&collection_id={cid}", f"col-{cid}")
            )
        if rows_cache:
            rows_cache.parent.mkdir(parents=True, exist_ok=True)
            rows_cache.write_text(
                json.dumps(all_rows, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )

    buckets = defaultdict(list)
    seen = set()
    raw_fallback_cnt = 0

    for rec in all_rows:
        if not isinstance(rec, dict):
            continue
        # Skip imagineRio owner_id=11 (all 4,551 Rio views are included in the dedicated imaginerio archive)
        if rec.get("owner_id") == 11:
            continue
        img_id = rec.get("id")
        if img_id is None or img_id in seen:
            continue
        lat_v = rec.get("latitude")
        lng_v = rec.get("longitude")
        if lat_v is None or lng_v is None:
            continue
        try:
            lat, lng = round(float(lat_v), 5), round(float(lng_v), 5)
        except Exception:
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            continue

        media_url = str((rec.get("media") or {}).get("image_url") or "")
        cid = rec.get("collection_id")
        img_key = None
        rule_key = None

        # Skip e-rara.ch records whose IIIF endpoint returns HTTP 403 Forbidden
        if "e-rara.ch/" in media_url:
            continue

        m_sm = re.search(r"smapshot\.heig-vd\.ch/api/v1/data/collections/(\d+)/images/", media_url)
        m_em = re.search(r"e-manuscripta\.ch/zuzneb/i3f/v20/([^/]+)/", media_url)
        m_eth = re.search(r"iiif\.library\.ethz\.ch/iiif/2/([^/]+)/", media_url)
        m_bso = re.search(r"bso-iiif\.swissartresearch\.net/iiif/2/([^/]+)/", media_url)
        m_unil = re.search(r"iiif\.vherens50\.unil\.ch/iiif/3/([^/]+)/", media_url)
        if m_sm:
            img_key = m_sm.group(1)
            rule_key = None
        elif m_em:
            img_key = m_em.group(1)
            rule_key = "emanu"
        elif m_eth:
            img_key = m_eth.group(1)
            rule_key = "ethz"
        elif m_bso:
            img_key = m_bso.group(1)
            rule_key = "bso"
        elif m_unil:
            img_key = m_unil.group(1)
            rule_key = "unil"
        elif media_url.startswith("https://"):
            img_key = media_url
            rule_key = "raw"
            raw_fallback_cnt += 1
        elif cid is not None:
            img_key = str(cid)
            rule_key = None
        else:
            continue

        seen.add(img_id)
        title = clean_str(rec.get("title"), max_len=160)
        if not title:
            orig_id = clean_str(rec.get("original_id"))
            title = f"{col_name.get(cid, 'sMapshot')} ({orig_id or img_id})"

        dmin = str(rec.get("date_shot_min") or "")
        dmax = str(rec.get("date_shot_max") or "")
        y_min = extract_year(dmin[:10]) if dmin else None
        y_max = extract_year(dmax[:10]) if dmax else None
        year = y_min or y_max or extract_year_from_title(title)
        if y_min and y_max and y_min != y_max:
            year_label = f"{y_min}–{y_max}"
        elif year:
            year_label = str(year)
        else:
            year_label = "Undated"

        oname = owner_name.get(rec.get("owner_id"), "")
        cname = col_name.get(cid, "")
        notes_parts = [p for p in (oname, cname if cname.lower() != oname.lower() else "") if p]
        notes = clean_str(" · ".join(notes_parts), max_len=150)

        w = int(rec.get("width") or 1024)
        h = int(rec.get("height") or 768)
        if w > 1200:
            h = max(1, round(h * 1024 / w))
            w = 1024

        buckets[(lat, lng)].append(
            [str(img_id), title, year_label, year, notes, w, h, img_key, rule_key]
        )

    if raw_fallback_cnt:
        print(f"  [smapshot] {raw_fallback_cnt:,} records using raw external image_url fallback")

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "smapshot",
        "title": "sMapshot — Swiss, Alpine & European 3D Photo Archive",
        "shortTitle": "sMapshot (Switzerland & Europe)",
        "badge": "ALPS",
        "city": "Switzerland & Central Europe",
        "sourceUrl": "https://smapshot.heig-vd.ch/",
        "publisher": "HEIG-VD sMapshot with swisstopo, ETH Library, ZBZ, Zurich/Bern/Fribourg Archives & Partners",
        "rights": (
            "Community 3D-georeferenced historical photographs via sMapshot (HEIG-VD open API). "
            "Copyright and reuse licenses belong to the respective archival institutions credited on each record."
        ),
        "center": [46.8182, 8.2275],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(all_rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://smapshot.heig-vd.ch/api/v1/data/collections/{v}/images/thumbnails/{id}.jpg",
                "preview": "https://smapshot.heig-vd.ch/api/v1/data/collections/{v}/images/500/{id}.jpg",
                "full": "https://smapshot.heig-vd.ch/api/v1/data/collections/{v}/images/1024/{id}.jpg",
                "page": "https://smapshot.heig-vd.ch/visit/{id}",
            },
            "emanu": {
                "thumb": "https://www.e-manuscripta.ch/zuzneb/i3f/v20/{v}/full/200,/0/default.jpg",
                "preview": "https://www.e-manuscripta.ch/zuzneb/i3f/v20/{v}/full/600,/0/default.jpg",
                "full": "https://www.e-manuscripta.ch/zuzneb/i3f/v20/{v}/full/1200,/0/default.jpg",
                "page": "https://smapshot.heig-vd.ch/visit/{id}",
            },
            "ethz": {
                "thumb": "https://iiif.library.ethz.ch/iiif/2/{v}/full/200,/0/default.jpg",
                "preview": "https://iiif.library.ethz.ch/iiif/2/{v}/full/600,/0/default.jpg",
                "full": "https://iiif.library.ethz.ch/iiif/2/{v}/full/1200,/0/default.jpg",
                "page": "https://smapshot.heig-vd.ch/visit/{id}",
            },
            "bso": {
                "thumb": "https://bso-iiif.swissartresearch.net/iiif/2/{v}/full/200,/0/default.jpg",
                "preview": "https://bso-iiif.swissartresearch.net/iiif/2/{v}/full/600,/0/default.jpg",
                "full": "https://bso-iiif.swissartresearch.net/iiif/2/{v}/full/1200,/0/default.jpg",
                "page": "https://smapshot.heig-vd.ch/visit/{id}",
            },
            "unil": {
                "thumb": "https://iiif.vherens50.unil.ch/iiif/3/{v}/full/200,/0/default.jpg",
                "preview": "https://iiif.vherens50.unil.ch/iiif/3/{v}/full/600,/0/default.jpg",
                "full": "https://iiif.vherens50.unil.ch/iiif/3/{v}/full/1200,/0/default.jpg",
                "page": "https://smapshot.heig-vd.ch/visit/{id}",
            },
            "raw": {
                "thumb": "{v}",
                "preview": "{v}",
                "full": "{v}",
                "page": "https://smapshot.heig-vd.ch/visit/{id}",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 8. OldPerth (State Library of Western Australia & Curtin HIVE)
# ---------------------------------------------------------------------------
def build_oldperth(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[8/10] Building OldPerth (State Library of Western Australia)...")
    ll_bytes = fetch_bytes(
        f"{OLDPERTH_BASE_URL}/lat-lon-counts.js",
        raw_cache / "oldperth_latlon_counts.js" if raw_cache else None,
    )
    pop_bytes = fetch_bytes(
        f"{OLDPERTH_BASE_URL}/ll_to_popups.js",
        raw_cache / "oldperth_popups.js" if raw_cache else None,
    )
    m_ll = re.search(r"var\s+lat_lons\s*=\s*(\{.*\})", ll_bytes.decode("utf-8", errors="replace"), re.S)
    lat_lons = json.loads(m_ll.group(1).rstrip("; \n\r"))
    m_pop = re.search(r"var\s+ll_to_popups\s*=\s*(\{.*\})", pop_bytes.decode("utf-8", errors="replace"), re.S)
    popups = json.loads(m_pop.group(1).rstrip("; \n\r")) if m_pop else {}

    loc_cache = raw_cache / "oldperth_locations.json" if raw_cache else None
    if loc_cache and loc_cache.exists():
        print(f"  Using cached {loc_cache.name} ({loc_cache.stat().st_size / (1024*1024):.2f} MB)")
        loc_data = json.loads(loc_cache.read_text(encoding="utf-8"))
    else:
        keys = list(lat_lons.keys())
        loc_data = {}
        t0 = time.time()

        def fetch_loc(coord_key: str):
            slug = coord_key.replace(",", "")
            url = f"{OLDPERTH_BASE_URL}/by-location/{slug}.json"
            last_err = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=25) as resp:
                        return coord_key, json.loads(resp.read().decode("utf-8", errors="replace"))
                except urllib.error.HTTPError as exc:
                    if exc.code == 404:
                        return coord_key, {}
                    last_err = exc
                    time.sleep(0.5 * (2**attempt))
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.5 * (2**attempt))
            raise RuntimeError(f"Failed fetching OldPerth {coord_key}: {last_err}")

        done = 0
        with ThreadPoolExecutor(max_workers=16) as pool:
            futs = [pool.submit(fetch_loc, k) for k in keys]
            for fut in as_completed(futs):
                ck, data = fut.result()
                if data:
                    loc_data[ck] = data
                done += 1
                if done % 250 == 0 or done == len(keys):
                    print(
                        f"  [oldperth] {done}/{len(keys)} locations ({time.time() - t0:.1f}s)",
                        flush=True,
                    )
        if loc_cache:
            loc_cache.parent.mkdir(parents=True, exist_ok=True)
            loc_cache.write_text(
                json.dumps(loc_data, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )

    buckets = defaultdict(list)
    seen = set()

    for coord_key, photos_map in loc_data.items():
        try:
            lat_s, lng_s = coord_key.split(",", 1)
            lat, lng = round(float(lat_s), 6), round(float(lng_s), 6)
        except Exception:
            continue
        if not (-36.0 <= lat <= -13.0 and 112.0 <= lng <= 130.0):
            continue
        popup_addr = clean_str(popups.get(coord_key), max_len=120)
        if not isinstance(photos_map, dict):
            continue

        for pid, rec in photos_map.items():
            if not isinstance(rec, dict):
                continue
            pid_s = str(pid).strip()
            if not pid_s or pid_s in seen:
                continue
            img_u = str(rec.get("image_url") or "").strip()
            thumb_u = str(rec.get("thumb_url") or "").strip()
            if not img_u and not thumb_u:
                continue
            if img_u.startswith("http://"):
                img_u = "https://" + img_u[len("http://"):]
            if thumb_u.startswith("http://"):
                thumb_u = "https://" + thumb_u[len("http://"):]

            m_slwa = re.match(r"^https://purl\.slwa\.wa\.gov\.au/([^/?#]+)\.jpg$", img_u, re.I)
            if m_slwa:
                stem = m_slwa.group(1)
                img_key = stem
                rule_key = None if thumb_u.lower().endswith(f"/{stem.lower()}.png") else "jpg"
            else:
                img_key = img_u or thumb_u
                rule_key = "raw"

            seen.add(pid_s)
            raw_title = str(rec.get("title") or rec.get("original_title") or "")
            raw_title = re.sub(r"<font\b.*$", "", raw_title, flags=re.I | re.S)
            raw_title = re.sub(r"<[^>]+>", " ", raw_title)
            title = clean_str(raw_title, max_len=200) or popup_addr or f"Perth ({pid_s})"

            raw_date = clean_str(rec.get("date"), max_len=40)
            year = extract_year(raw_date)
            if year is None and isinstance(rec.get("years"), list) and rec["years"]:
                year = extract_year(rec["years"][0])
            if year is None:
                year = extract_year_from_title(title)
            year_label = raw_date or (str(year) if year else "Undated")

            notes_parts = []
            if popup_addr and popup_addr.lower() not in title.lower():
                notes_parts.append(popup_addr.title())
            txt = clean_str(rec.get("text"), max_len=160)
            if txt:
                notes_parts.append(txt)
            notes = clean_str(" · ".join(notes_parts), max_len=200)

            buckets[(lat, lng)].append(
                [pid_s, title, year_label, year, notes, 600, 450, img_key, rule_key]
            )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "oldperth",
        "title": "OldPerth — State Library of Western Australia",
        "shortTitle": "OldPerth (SLWA)",
        "badge": "PER",
        "city": "Perth, Western Australia",
        "sourceUrl": "https://www.oldperth.org.au/",
        "publisher": "State Library of Western Australia & Curtin University HIVE (via OldPerth.org.au)",
        "rights": (
            "Historical photographs from the State Library of Western Australia, geocoded by "
            "Curtin University HIVE / OldPerth.org.au. Images link directly to SLWA persistent URLs."
        ),
        "center": [-31.9523, 115.8613],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://purl.slwa.wa.gov.au/{v}.png",
                "preview": "https://purl.slwa.wa.gov.au/{v}.jpg",
                "full": "https://purl.slwa.wa.gov.au/{v}.jpg",
                "page": "https://www.oldperth.org.au/#g:{id}",
            },
            "jpg": {
                "thumb": "https://purl.slwa.wa.gov.au/{v}.jpg",
                "preview": "https://purl.slwa.wa.gov.au/{v}.jpg",
                "full": "https://purl.slwa.wa.gov.au/{v}.jpg",
                "page": "https://www.oldperth.org.au/#g:{id}",
            },
            "raw": {
                "thumb": "{v}",
                "preview": "{v}",
                "full": "{v}",
                "page": "https://www.oldperth.org.au/#g:{id}",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 9. imagineRio (Rice University & Instituto Moreira Salles — Rio de Janeiro)
# ---------------------------------------------------------------------------
def build_imaginerio(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[9/10] Building imagineRio (Rio de Janeiro Historical Atlas)...")
    docs_bytes = fetch_bytes(
        IMAGINERIO_DOCS_URL,
        raw_cache / "imaginerio_docs.json" if raw_cache else None,
    )
    groups = json.loads(docs_bytes.decode("utf-8"))

    def val_str(field) -> str:
        if not field:
            return ""
        if isinstance(field, list):
            parts = [val_str(x) for x in field]
            return ", ".join(p for p in parts if p)
        if isinstance(field, dict):
            return val_str(field.get("value"))
        return clean_str(field)

    buckets = defaultdict(list)
    seen = set()

    for grp in groups:
        if not isinstance(grp, dict) or grp.get("title") not in ("Views", "Aerials"):
            continue
        for doc in grp.get("Documents") or []:
            if not isinstance(doc, dict):
                continue
            ssid = str(doc.get("ssid") or "").strip()
            if not ssid or ssid in seen:
                continue
            lat_v = doc.get("latitude")
            lng_v = doc.get("longitude")
            if lat_v is None or lng_v is None:
                continue
            try:
                lat, lng = round(float(lat_v), 6), round(float(lng_v), 6)
            except Exception:
                continue
            if not (-24.0 <= lat <= -21.5 and -44.5 <= lng <= -42.0):
                continue

            thumb = str(doc.get("thumbnail") or "").strip()
            m_iiif = re.match(r"^https://iiif\.imaginerio\.org/iiif/(.+)/0/default\.jpg$", thumb)
            if not m_iiif:
                continue
            img_key = m_iiif.group(1)

            w, h = 600, 450
            m_dim = re.search(r"/full/(\d+),(\d+)$", img_key)
            if m_dim:
                w, h = int(m_dim.group(1)), int(m_dim.group(2))

            seen.add(ssid)
            title = clean_str(doc.get("title"), max_len=200) or f"Rio de Janeiro ({ssid})"
            raw_date = clean_str(doc.get("date"), max_len=40)
            y1 = extract_year(doc.get("firstyear"))
            y2 = extract_year(doc.get("lastyear"))
            year = extract_year(raw_date) or y1 or y2 or extract_year_from_title(title)
            if raw_date:
                year_label = raw_date
            elif y1 and y2 and y1 != y2:
                year_label = f"{y1}–{y2}"
            elif year:
                year_label = str(year)
            else:
                year_label = "Undated"

            creator = val_str(doc.get("creator"))
            source = val_str(doc.get("source"))
            fab = val_str(doc.get("fabrication"))
            notes = clean_str(" · ".join(p for p in (creator, source, fab) if p), max_len=200)

            page_token = None
            see = doc.get("see")
            if isinstance(see, dict):
                links = see.get("link")
                if isinstance(links, str):
                    links = [links]
                for lk in links or []:
                    m_map = re.match(r"^https?://(?:www\.)?imaginerio\.org/map#(.+)$", str(lk))
                    if m_map:
                        page_token = m_map.group(1)
                        break

            buckets[(lat, lng)].append(
                [ssid, title, year_label, year, notes, w, h, img_key, None, page_token]
            )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "imaginerio",
        "title": "imagineRio — Rio de Janeiro Historical Views",
        "shortTitle": "imagineRio (Rio de Janeiro)",
        "badge": "RIO",
        "city": "Rio de Janeiro, Brazil",
        "sourceUrl": "https://www.imaginerio.org/",
        "publisher": "Rice University Humanities Research Center & Instituto Moreira Salles (imagineRio)",
        "rights": (
            "Geolocated historical photographs and views of Rio de Janeiro curated by imagineRio "
            "(Rice University) with Instituto Moreira Salles and partner Brazilian archives. "
            "Images link directly to iiif.imaginerio.org."
        ),
        "center": [-22.9122, -43.1800],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "pageTemplate": "https://www.imaginerio.org/map#{p}",
        "urlRules": {
            "default": {
                "thumb": "https://iiif.imaginerio.org/iiif/{v}/0/default.jpg",
                "preview": "https://iiif.imaginerio.org/iiif/{v}/0/default.jpg",
                "full": "https://iiif.imaginerio.org/iiif/{v}/0/default.jpg",
                "page": "https://www.imaginerio.org/map",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 10. Swedish National Museums of World Culture (via K-samsök / Kringla)
# ---------------------------------------------------------------------------
def build_smvk(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[10/10] Building Swedish National Museums of World Culture (K-samsök / Kringla)...")
    raw_file = raw_cache / "smvk_records.json" if raw_cache else None
    if raw_file and raw_file.exists():
        print(f"  Using cached {raw_file.name} ({raw_file.stat().st_size / (1024*1024):.2f} MB)")
        records = json.loads(raw_file.read_text(encoding="utf-8"))
    else:
        records = []
        start = 1
        page_size = 500
        total = None
        while total is None or start <= total:
            url = KSAMSOK_API_URL + "?" + urllib.parse.urlencode(
                {
                    "method": "search",
                    "hitsPerPage": page_size,
                    "startRecord": start,
                    "recordSchema": "presentation",
                    "query": "serviceOrganization=smvk* AND itemType=Foto AND thumbnailExists=j AND geoDataExists=j",
                    "x-api": "test",
                }
            )
            req = urllib.request.Request(
                url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            res = data.get("result") or {}
            if total is None:
                total = int(res.get("totalHits") or 0)
            batch = (res.get("records") or {}).get("record") or []
            if isinstance(batch, dict):
                batch = [batch]
            if not batch:
                break
            records.extend(batch)
            print(f"  [smvk] fetched {len(records):,} / {total:,}", flush=True)
            start += page_size
        if raw_file:
            raw_file.parent.mkdir(parents=True, exist_ok=True)
            raw_file.write_text(
                json.dumps(records, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )

    def text_of(v) -> str:
        if not v:
            return ""
        if isinstance(v, list):
            return clean_str(" ".join(text_of(x) for x in v if x))
        if isinstance(v, dict):
            return clean_str(v.get("content") or "")
        return clean_str(v)

    buckets = defaultdict(list)
    seen = set()

    for rec in records:
        it = rec.get("pres:item") if isinstance(rec, dict) else None
        if not isinstance(it, dict):
            continue
        uri = str(it.get("pres:entityUri") or "").strip()
        ref = re.sub(r"^https?://kulturarvsdata\.se/", "", uri)
        pid = str(it.get("pres:id") or ref).strip()
        if not pid or pid in seen:
            continue

        # Coordinates in K-samsök GML are lon,lat
        where = it.get("georss:where")
        if not isinstance(where, dict):
            continue
        pt = where.get("gml:Point")
        if isinstance(pt, list):
            pt = pt[0]
        coords_raw = (pt.get("gml:coordinates") if isinstance(pt, dict) else None)
        c_str = text_of(coords_raw)
        if "," not in c_str:
            continue
        try:
            lon_s, lat_s = c_str.split(",", 1)
            lng, lat = round(float(lon_s.strip()), 6), round(float(lat_s.strip()), 6)
        except Exception:
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            continue

        im = it.get("pres:image")
        if isinstance(im, list):
            im = im[0]
        if not isinstance(im, dict):
            continue
        srcs = im.get("pres:src") or []
        if isinstance(srcs, dict):
            srcs = [srcs]
        src_map = {s.get("type"): str(s.get("content") or "") for s in srcs if isinstance(s, dict)}
        thumb_u = src_map.get("thumbnail") or src_map.get("lowres") or ""
        prev_u = src_map.get("lowres") or src_map.get("highres") or thumb_u
        prefix = "https://collections.smvk.se/"
        if not (thumb_u.startswith(prefix) and prev_u.startswith(prefix)):
            continue
        t_rel = thumb_u[len(prefix):]
        p_rel = prev_u[len(prefix):]
        img_key = f"{t_rel}|{p_rel}" if t_rel != p_rel else t_rel

        seen.add(pid)
        desc = text_of(it.get("pres:description"))
        label = text_of(it.get("pres:itemLabel"))
        ctx = it.get("pres:context")
        if isinstance(ctx, dict):
            ctx = [ctx]
        places = []
        times = []
        names = []
        for c in ctx or []:
            if not isinstance(c, dict):
                continue
            pl = text_of(c.get("pres:placeLabel"))
            if pl and pl not in places:
                places.append(pl)
            tm = text_of(c.get("pres:timeLabel"))
            if tm and tm not in times:
                times.append(tm)
            nm = text_of(c.get("pres:nameLabel"))
            if nm and nm not in names:
                names.append(nm)

        first_line = desc.split("\n")[0].strip() if desc else ""
        if len(first_line) > 150:
            first_line = first_line[:149].rstrip() + "…"
        title = first_line or (f"{label} — {places[0]}" if label and places else label) or (places[0] if places else f"SMVK #{pid}")
        title = clean_str(title, max_len=180)

        raw_time = times[0] if times else ""
        year = extract_year(raw_time) or extract_year_from_title(title) or extract_year_from_title(desc[:200])
        year_label = clean_str(raw_time, max_len=36) or (str(year) if year else "Undated")

        org = text_of(it.get("pres:organization"))
        byline = text_of(im.get("pres:byline"))
        notes_parts = []
        if places:
            notes_parts.append(places[0])
        if byline:
            notes_parts.append(byline)
        elif names:
            notes_parts.append(names[0])
        if org:
            notes_parts.append(org)
        notes = clean_str(" · ".join(notes_parts), max_len=200)

        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, 900, 650, img_key, None, ref or None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "smvk",
        "title": "K-samsök — Swedish National Museums of World Culture",
        "shortTitle": "World Culture Museums (Sweden & Asia)",
        "badge": "SMVK",
        "city": "Sweden, China & World Expeditions",
        "sourceUrl": "https://www.kringla.nu/",
        "publisher": "National Museums of World Culture (Statens museer för världskultur) via Swedish National Heritage Board K-samsök",
        "rights": (
            "Open cultural heritage photographs aggregated via Riksantikvarieämbetet K-samsök / Kringla "
            "from Statens museer för världskultur (Museum of Far Eastern Antiquities, Museum of Ethnography, "
            "Museum of World Culture). Individual image licenses (CC0 / CC-BY / Public Domain) are credited on Kringla."
        ),
        "center": [39.92, 116.39],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "pageTemplate": "https://www.kringla.nu/kringla/objekt?referens={p}",
        "urlRules": {
            "default": {
                "thumb": "https://collections.smvk.se/{v0}",
                "preview": "https://collections.smvk.se/{v1}",
                "full": "https://collections.smvk.se/{v1}",
                "page": "https://www.kringla.nu/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 11. PastVu — World Historical Cities (https://pastvu.com/)
# ---------------------------------------------------------------------------
PASTVU_CITIES = [
    # (label, lat, lng, half_dlat, half_dlng)
    ("London", 51.5074, -0.1278, 0.14, 0.22),
    ("Paris", 48.8566, 2.3522, 0.08, 0.12),
    ("Berlin", 52.5200, 13.4050, 0.10, 0.18),
    ("Prague", 50.0755, 14.4378, 0.08, 0.12),
    ("Rome", 41.9028, 12.4964, 0.08, 0.12),
    ("Vienna", 48.2082, 16.3738, 0.08, 0.12),
    ("Venice", 45.4408, 12.3155, 0.05, 0.08),
    ("Madrid", 40.4168, -3.7038, 0.08, 0.12),
    ("Barcelona", 41.3874, 2.1686, 0.08, 0.12),
    ("Dublin", 53.3498, -6.2603, 0.08, 0.12),
    ("Edinburgh", 55.9533, -3.1883, 0.06, 0.10),
    ("Athens", 37.9838, 23.7275, 0.07, 0.10),
    ("Istanbul", 41.0082, 28.9784, 0.10, 0.14),
    ("Jerusalem", 31.7683, 35.2137, 0.06, 0.08),
    ("Cairo", 30.0444, 31.2357, 0.10, 0.14),
    ("Chicago", 41.8781, -87.6298, 0.14, 0.14),
    ("Los Angeles", 34.0522, -118.2437, 0.16, 0.22),
    ("Boston", 42.3601, -71.0589, 0.09, 0.12),
    ("Seattle", 47.6062, -122.3321, 0.10, 0.10),
    ("Montreal", 45.5017, -73.5673, 0.10, 0.14),
    ("Mexico City", 19.4326, -99.1332, 0.10, 0.12),
    ("Buenos Aires", -34.6037, -58.3816, 0.10, 0.12),
    ("Tokyo", 35.6762, 139.6503, 0.12, 0.16),
    ("Kyoto", 35.0116, 135.7681, 0.08, 0.10),
    ("Hong Kong", 22.3193, 114.1694, 0.08, 0.12),
    ("Sydney", -33.8688, 151.2093, 0.10, 0.14),
    ("Melbourne", -37.8136, 144.9631, 0.10, 0.14),
]

PASTVU_DIR_MAP = {
    "n": "N",
    "ne": "NE",
    "e": "E",
    "se": "SE",
    "s": "S",
    "sw": "SW",
    "w": "W",
    "nw": "NW",
}


def build_pastvu(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[11/15] Building PastVu (27 World Historical Cities)...")
    cache_file = raw_cache / "pastvu_cities.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        raw_items = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        raw_items = []
        seen_cids = set()

        def fetch_tile(city_name: str, lat0: float, lat1: float, lon0: float, lon1: float) -> list[dict]:
            ring = [[[lon0, lat0], [lon1, lat0], [lon1, lat1], [lon0, lat1], [lon0, lat0]]]
            params = json.dumps(
                {"z": 17, "localWork": True, "geometry": {"type": "Polygon", "coordinates": ring}},
                separators=(",", ":"),
            )
            url = f"{PASTVU_API_URL}?method=photo.getByBounds&params={urllib.parse.quote(params)}"
            last_err = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=45) as resp:
                        d = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if d.get("error"):
                        raise RuntimeError(str(d["error"]))
                    photos = d.get("result", {}).get("photos") or []
                    for ph in photos:
                        ph["_city"] = city_name
                    return photos
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.8 * (2**attempt))
            print(f"    WARN: PastVu tile failed for {city_name} ({lat0:.3f},{lon0:.3f}): {last_err}")
            return []

        tiles = []
        max_step_lat = 0.08
        max_step_lon = 0.12
        for city_name, clat, clon, dlat, dlng in PASTVU_CITIES:
            lat_s, lat_n = clat - dlat, clat + dlat
            lon_w, lon_e = clon - dlng, clon + dlng
            nx = max(1, math.ceil((lon_e - lon_w) / max_step_lon))
            ny = max(1, math.ceil((lat_n - lat_s) / max_step_lat))
            for ix in range(nx):
                x0 = round(lon_w + ix * (lon_e - lon_w) / nx, 5)
                x1 = round(lon_w + (ix + 1) * (lon_e - lon_w) / nx, 5)
                for iy in range(ny):
                    y0 = round(lat_s + iy * (lat_n - lat_s) / ny, 5)
                    y1 = round(lat_s + (iy + 1) * (lat_n - lat_s) / ny, 5)
                    tiles.append((city_name, y0, y1, x0, x1))

        print(f"  Fetching {len(tiles)} PastVu tiles across {len(PASTVU_CITIES)} world cities (polite 3 workers)...")
        done_tiles = 0
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(fetch_tile, *t) for t in tiles]
            for fut in as_completed(futs):
                done_tiles += 1
                for ph in fut.result():
                    cid = ph.get("cid")
                    if cid is None or cid in seen_cids:
                        continue
                    seen_cids.add(cid)
                    raw_items.append(ph)
                if done_tiles % 25 == 0 or done_tiles == len(tiles):
                    print(f"    PastVu progress: {done_tiles}/{len(tiles)} tiles ({len(raw_items):,} photos)")

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_items, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()

    for ph in raw_items:
        cid = ph.get("cid")
        if cid is None:
            continue
        pid = str(cid)
        if pid in seen:
            continue
        geo = ph.get("geo")
        if not isinstance(geo, list) or len(geo) < 2:
            continue
        try:
            lat = round(float(geo[0]), 6)
            lng = round(float(geo[1]), 6)
        except Exception:
            continue
        if not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0) or (lat == 0.0 and lng == 0.0):
            continue
        file_rel = str(ph.get("file") or "").strip().lstrip("/")
        if not file_rel:
            continue

        seen.add(pid)
        city_name = clean_str(ph.get("_city"))
        title = clean_str(ph.get("title"), max_len=150) or (f"{city_name} #{pid}" if city_name else f"PastVu #{pid}")

        y1 = ph.get("year")
        y2 = ph.get("year2")
        year = y1 if isinstance(y1, int) and 1820 <= y1 <= 2026 else None
        year2 = y2 if isinstance(y2, int) and 1820 <= y2 <= 2026 else None
        if year and year2 and year2 > year:
            year_label = f"{year}–{year2}"
        elif year:
            year_label = str(year)
        else:
            year_label = "Undated"

        notes_parts = []
        if city_name:
            notes_parts.append(city_name)
        cdir = PASTVU_DIR_MAP.get(str(ph.get("dir") or "").lower())
        if cdir:
            notes_parts.append(f"Facing {cdir}")
        notes = clean_str(" · ".join(notes_parts), max_len=120)

        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 720, 540, file_rel, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "pastvu",
        "title": "PastVu — World Historical Cities",
        "shortTitle": "PastVu (World Cities)",
        "badge": "PVU",
        "city": "London, Paris, Berlin, Prague, Rome, Chicago, LA & 20+ Cities",
        "sourceUrl": "https://pastvu.com/",
        "publisher": "PastVu Community Historical Photo Map (Open-Source AGPLv3)",
        "rights": (
            "Crowdsourced geolocated historical photographs via PastVu (pastvu.com). "
            "All image copyrights remain with the original photographers, estates, and archives credited on each PastVu photo page."
        ),
        "center": [48.8566, 2.3522],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(raw_items), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://img.pastvu.com/h/{v}",
                "preview": "https://img.pastvu.com/d/{v}",
                "full": "https://img.pastvu.com/a/{v}",
                "page": "https://pastvu.com/p/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 12. Photogrammar — US FSA-OWI 1935–1944 Archive (Yale / Univ. of Richmond / LOC)
# ---------------------------------------------------------------------------
MONTH_ABBR = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def build_photogrammar(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[12/15] Building Photogrammar (Library of Congress FSA-OWI 1935–1944)...")
    cache_file = raw_cache / "photogrammar_rows.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        raw_rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        raw_rows = []
        last_id = 0
        batch_size = 10000
        where_clause = (
            "the_geom IS NOT NULL AND img_thumb_img IS NOT NULL AND img_thumb_img <> 'NA' "
            "AND caption IS NOT NULL AND caption <> '' "
            "AND photographer_name IS NOT NULL AND photographer_name <> ''"
        )
        while True:
            sql = (
                "SELECT cartodb_id, loc_item_link, photographer_name, caption, "
                "year, month, city, county, state, img_thumb_img, img_medium_path, img_large_path, "
                "ST_Y(the_geom) AS lat, ST_X(the_geom) AS lng "
                f"FROM photogrammar_photos WHERE cartodb_id > {last_id} AND {where_clause} "
                f"ORDER BY cartodb_id ASC LIMIT {batch_size}"
            )
            url = f"{PHOTOGRAMMAR_SQL_URL}?format=JSON&q={urllib.parse.quote(sql)}"
            last_err = None
            rows = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        rows = json.loads(resp.read().decode("utf-8", errors="replace")).get("rows", [])
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.0 * (2**attempt))
            if rows is None:
                raise RuntimeError(f"Photogrammar SQL failed at cartodb_id>{last_id}: {last_err}")
            if not rows:
                break
            raw_rows.extend(rows)
            last_id = rows[-1]["cartodb_id"]
            print(f"    Photogrammar fetched {len(raw_rows):,} rows (last cartodb_id={last_id})")
            if len(rows) < batch_size:
                break

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()

    for r in raw_rows:
        loc_link = str(r.get("loc_item_link") or "").strip()
        if not loc_link.endswith("/PP"):
            continue
        pid = loc_link[:-3]
        if not pid or pid in seen:
            continue
        thumb = str(r.get("img_thumb_img") or "").strip()
        if not thumb.endswith("_150px.jpg"):
            continue
        stem = thumb[:-10]
        med = str(r.get("img_medium_path") or "").strip()
        lrg = str(r.get("img_large_path") or "").strip()
        if not lrg or lrg != f"{stem}v.jpg":
            continue
        rule_key = None if med == f"{stem}r.jpg" else "large"

        try:
            lat = round(float(r["lat"]), 5)
            lng = round(float(r["lng"]), 5)
        except Exception:
            continue
        if not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0) or (lat == 0.0 and lng == 0.0):
            continue

        seen.add(pid)
        title = clean_str(r.get("caption"), max_len=145)
        if not title:
            continue

        yr_raw = r.get("year")
        year = yr_raw if isinstance(yr_raw, int) and 1930 <= yr_raw <= 1950 else None
        mo_raw = r.get("month")
        if year and isinstance(mo_raw, int) and 1 <= mo_raw <= 12:
            year_label = f"{MONTH_ABBR[mo_raw]} {year}"
        elif year:
            year_label = str(year)
        else:
            year_label = "1935–1944"

        photog = clean_str(r.get("photographer_name"), max_len=50)
        city = clean_str(r.get("city"), max_len=40)
        county = clean_str(r.get("county"), max_len=40)
        state = clean_str(r.get("state"), max_len=30)
        place = ", ".join(p for p in [city or (f"{county} County" if county else ""), state] if p)
        notes = clean_str(" · ".join(p for p in [photog, place] if p), max_len=115)

        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1024, 768, stem, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "photogrammar",
        "title": "Photogrammar — US FSA/OWI Archive (1935–1944)",
        "shortTitle": "Photogrammar (LOC FSA-OWI)",
        "badge": "FSA",
        "city": "United States (All 50 States, DC & Puerto Rico)",
        "sourceUrl": "https://photogrammar.org/",
        "publisher": "Library of Congress Prints & Photographs Division via Photogrammar (University of Richmond DSL / Yale)",
        "rights": (
            "Public Domain U.S. Federal Government photographs created by the Farm Security Administration and "
            "Office of War Information (1935–1944). Digitized by the Library of Congress; geocoded and curated by Photogrammar."
        ),
        "center": [39.5, -98.35],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": 176212,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://s3.amazonaws.com/dsl-general/photogrammar/{v}_150px.jpg",
                "preview": "https://tile.loc.gov/storage-services/service/pnp/{v}r.jpg",
                "full": "https://tile.loc.gov/storage-services/service/pnp/{v}v.jpg",
                "page": "https://www.loc.gov/pictures/item/{id}/PP/",
            },
            "large": {
                "thumb": "https://s3.amazonaws.com/dsl-general/photogrammar/{v}_150px.jpg",
                "preview": "https://tile.loc.gov/storage-services/service/pnp/{v}v.jpg",
                "full": "https://tile.loc.gov/storage-services/service/pnp/{v}v.jpg",
                "page": "https://www.loc.gov/pictures/item/{id}/PP/",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 13. Fortepan — Budapest & Hungary Historical Photo Map (https://fortepan.hu/en/map/)
# ---------------------------------------------------------------------------
def build_fortepan(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[13/14] Building Fortepan (Budapest & Hungary CC-BY-SA Photo Map)...")
    cache_file = raw_cache / "fortepan_geo.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        raw_docs = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        raw_docs = []
        search_after = None
        source_fields = [
            "mid", "year", "description", "varos_en", "varos_name",
            "helyszin_en", "helyszin_name", "orszag_en", "cimke_en",
            "adomanyozo_en", "adomanyozo_name", "latlon", "shooting_location",
        ]
        while True:
            body = {
                "size": 1000,
                "track_total_hits": True,
                "sort": [{"mid": "asc"}],
                "query": {"exists": {"field": "latlon"}},
                "_source": source_fields,
            }
            if search_after is not None:
                body["search_after"] = search_after
            data = json.dumps(body).encode("utf-8")
            last_err = None
            resp_json = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(
                        FORTEPAN_ELASTIC_URL,
                        data=data,
                        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        resp_json = json.loads(resp.read().decode("utf-8", errors="replace"))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.8 * (2**attempt))
            if resp_json is None:
                raise RuntimeError(f"Fortepan search failed at search_after={search_after}: {last_err}")
            hits = resp_json.get("hits", {}).get("hits") or []
            if not hits:
                break
            for h in hits:
                raw_docs.append(h["_source"])
            search_after = hits[-1].get("sort")
            if len(raw_docs) % 10000 == 0 or len(hits) < 1000:
                print(f"    Fortepan fetched {len(raw_docs):,} geolocated photos...")
            if len(hits) < 1000 or not search_after:
                break

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_docs, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    def first_val(v):
        if isinstance(v, list):
            return v[0] if v else ""
        return v or ""

    buckets = defaultdict(list)
    seen = set()

    for doc in raw_docs:
        mid_val = first_val(doc.get("mid"))
        if mid_val == "" or mid_val is None:
            continue
        pid = str(mid_val).strip()
        if not pid.isdigit() or pid in seen:
            continue

        latlons = doc.get("latlon") or []
        if isinstance(latlons, str):
            latlons = [latlons]
        if not latlons:
            continue
        shoot_flags = doc.get("shooting_location") or []
        chosen = latlons[0]
        if len(latlons) > 1 and len(latlons) == len(shoot_flags):
            for ll, flag in zip(latlons, shoot_flags):
                if flag is True or flag == 1:
                    chosen = ll
                    break
        try:
            lat_s, lng_s = str(chosen).split(",", 1)
            lat = round(float(lat_s.strip()), 6)
            lng = round(float(lng_s.strip()), 6)
        except Exception:
            continue
        if not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0) or (lat == 0.0 and lng == 0.0):
            continue

        seen.add(pid)
        desc = clean_str(first_val(doc.get("description")), max_len=150)
        city = clean_str(first_val(doc.get("varos_en")) or first_val(doc.get("varos_name")), max_len=50)
        place = clean_str(first_val(doc.get("helyszin_en")) or first_val(doc.get("helyszin_name")), max_len=60)
        tags_en = [clean_str(t, max_len=30) for t in (doc.get("cimke_en") or []) if t]
        donor = clean_str(first_val(doc.get("adomanyozo_en")) or first_val(doc.get("adomanyozo_name")), max_len=55)

        if desc:
            title = desc
        elif place or city:
            title = ", ".join(p for p in [place, city] if p)
            if tags_en:
                title = clean_str(f"{title} — {', '.join(tags_en[:3])}", max_len=150)
        elif tags_en:
            title = clean_str(", ".join(tags_en[:4]), max_len=150)
        else:
            title = f"Fortepan #{pid}"

        yr_val = first_val(doc.get("year"))
        year = int(yr_val) if isinstance(yr_val, int) and 1850 <= yr_val <= 2026 else None
        year_label = str(year) if year else "Undated"

        notes_parts = []
        loc_str = ", ".join(p for p in [place, city] if p and p.lower() not in title.lower())
        if loc_str:
            notes_parts.append(loc_str)
        top_tags = [t for t in tags_en if t.lower() not in ("budapest", "hungary")][:3]
        if top_tags:
            notes_parts.append(", ".join(top_tags))
        if donor:
            notes_parts.append(f"FOTO: FORTEPAN / {donor}")
        else:
            notes_parts.append("FOTO: FORTEPAN")
        notes = clean_str(" · ".join(notes_parts), max_len=150)

        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1600, 1067, "", None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "fortepan",
        "title": "Fortepan — Budapest & Hungary Historical Photo Map",
        "shortTitle": "Fortepan (Budapest & Hungary)",
        "badge": "HU",
        "city": "Budapest & Hungary",
        "sourceUrl": "https://fortepan.hu/en/map/",
        "publisher": "Fortepan Community Photo Archive (CC-BY-SA 3.0)",
        "rights": (
            "Free community-curated historical photographs (1900–1990) published under Creative Commons Attribution-ShareAlike 3.0 "
            "(CC-BY-SA 3.0) via Fortepan (fortepan.hu). Required credit: FOTO: FORTEPAN / donor name."
        ),
        "center": [47.4979, 19.0402],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(raw_docs), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://fortepan.download/_photo/480/fortepan_{id}.jpg",
                "preview": "https://fortepan.download/_photo/1600/fortepan_{id}.jpg",
                "full": "https://fortepan.download/_photo/1600/fortepan_{id}.jpg",
                "page": "https://fortepan.hu/en/photos/?id={id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 15. Curatescape — Historic Cities Network (15 Preservation City Maps)
# ---------------------------------------------------------------------------
CURATESCAPE_SITES = [
    ("dc", "historicsites.dcpreservation.org", "DC Historic Sites (Washington, D.C.)"),
    ("intermtn", "intermountainhistories.org", "Intermountain Histories (UT/CO/NV/ID/WY)"),
    ("kentucky", "explorekyhistory.ky.gov", "Explore Kentucky History"),
    ("cleveland", "clevelandhistorical.org", "Cleveland Historical (OH)"),
    ("spokane", "spokanehistorical.org", "Spokane Historical (WA)"),
    ("nola", "neworleanshistorical.org", "New Orleans Historical (LA)"),
    ("baltimore", "explore.baltimoreheritage.org", "Explore Baltimore Heritage (MD)"),
    ("nebraska", "mynehistory.com", "Explore Nebraska History"),
    ("arlington", "arlingtonhistorical.com", "Arlington Historical (VA)"),
    ("easttexas", "easttexashistory.org", "East Texas History"),
    ("stpaul", "saintpaulhistorical.com", "Saint Paul Historical (MN)"),
    ("munich", "municharttogo.zikg.eu", "Munich Art To Go (Germany)"),
    ("raleigh", "raleighhistoric.org", "Raleigh Historic (NC)"),
    ("saltriver", "saltriverstories.org", "Salt River Stories (Phoenix, AZ)"),
    ("tampa", "tampahistorical.org", "Tampa Historical (FL)"),
]


def build_curatescape(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[15/15] Building Curatescape Historic Cities Network (15 Preservation Maps)...")
    cache_file = raw_cache / "curatescape_sites.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        site_data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        site_data = {}

        def fetch_site(rule_key: str, host: str):
            url = f"https://{host}/items/browse?output=mobile-json"
            last_err = None
            for attempt in range(3):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=25) as resp:
                        d = json.loads(resp.read().decode("utf-8", errors="replace"))
                    return rule_key, d.get("items") or []
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.8 * (2**attempt))
            print(f"    WARN: Curatescape site {rule_key} ({host}) failed: {last_err}")
            return rule_key, []

        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = [pool.submit(fetch_site, rk, host) for rk, host, _ in CURATESCAPE_SITES]
            for fut in as_completed(futs):
                rk, items = fut.result()
                site_data[rk] = items
                print(f"    Curatescape {rk:10s}: {len(items):,} items")

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(site_data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    url_rules = {}
    label_by_key = {}
    for rk, host, label in CURATESCAPE_SITES:
        label_by_key[rk] = label
        url_rules[rk] = {
            "thumb": f"https://{host}/files/thumbnails/{{v1}}",
            "preview": f"https://{host}/files/fullsize/{{v1}}",
            "full": f"https://{host}/files/fullsize/{{v1}}",
            "page": f"https://{host}/items/show/{{v0}}",
        }
    url_rules["default"] = url_rules["dc"]

    buckets = defaultdict(list)
    seen = set()
    total_raw = 0

    for rk, host, label in CURATESCAPE_SITES:
        items = site_data.get(rk) or []
        total_raw += len(items)
        for it in items:
            raw_id = it.get("id")
            if raw_id is None:
                continue
            item_id = str(raw_id).strip()
            pid = f"{rk}_{item_id}"
            if pid in seen:
                continue
            try:
                lat = round(float(it.get("latitude")), 6)
                lng = round(float(it.get("longitude")), 6)
            except Exception:
                continue
            if not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0) or (lat == 0.0 and lng == 0.0):
                continue

            full_url = str(it.get("fullsize") or it.get("thumbnail") or "").strip()
            img_file = ""
            for marker in ("/files/fullsize/", "/files/thumbnails/", "/files/square_thumbnails/"):
                if marker in full_url:
                    img_file = full_url.split(marker, 1)[1].strip()
                    break
            if not img_file or "/" in img_file:
                continue

            seen.add(pid)
            title = clean_str(it.get("title"), max_len=155) or f"{label} #{item_id}"
            subtitle = clean_str(it.get("subtitle"), max_len=140)
            address = clean_str(it.get("address"), max_len=70)

            year = extract_year_from_title(title) or extract_year_from_title(subtitle)
            year_label = str(year) if year else "Undated"

            notes_parts = [label]
            if address:
                notes_parts.append(address)
            if subtitle and subtitle.lower() != title.lower():
                notes_parts.append(subtitle)
            notes = clean_str(" · ".join(notes_parts), max_len=185)

            img_key = f"{item_id}|{img_file}"
            buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1000, 720, img_key, rk, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "curatescape",
        "title": "Curatescape — Historic Cities Preservation Network",
        "shortTitle": "Curatescape (15 Historic Cities)",
        "badge": "CITY",
        "city": "Washington D.C., Cleveland, New Orleans, Baltimore, Spokane, Munich & 9 More",
        "sourceUrl": "https://curatescape.org/",
        "publisher": "Curatescape Partner Preservation Organizations & Historical Societies (CSU Center for Public History)",
        "rights": (
            "Geolocated historical landmark entries and photographs published by 15 local preservation societies and university "
            "public history projects via Curatescape (curatescape.org). Rights remain with each partner institution credited on the linked story page."
        ),
        "center": [38.9072, -77.0369],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_raw, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


BUILDERS = {
    "oldsf": build_oldsf,
    "oldnyc": build_oldnyc,
    "oldto": build_oldto,
    "oldams": build_oldams,
    "yesterdays": build_yesterdays,
    "oldphilly": build_oldphilly,
    "smapshot": build_smapshot,
    "oldperth": build_oldperth,
    "imaginerio": build_imaginerio,
    "smvk": build_smvk,
    "pastvu": build_pastvu,
    "photogrammar": build_photogrammar,
    "fortepan": build_fortepan,
    "curatescape": build_curatescape,
}


def main():
    parser = argparse.ArgumentParser(description="Fetch external geolocated historical photo archives")
    parser.add_argument(
        "--archives",
        nargs="+",
        choices=list(BUILDERS.keys()),
        default=list(BUILDERS.keys()),
        help="Archives to fetch (default: all)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "archives",
        help="Output directory (default: ../data/archives)",
    )
    parser.add_argument(
        "--raw-cache",
        type=Path,
        default=None,
        help="Optional directory to cache raw upstream downloads",
    )
    args = parser.parse_args()

    manifest_path = args.out_dir / "manifest.json"
    existing_by_slug = {}
    if manifest_path.exists():
        try:
            old_m = json.loads(manifest_path.read_text(encoding="utf-8"))
            for a in old_m.get("archives", []):
                existing_by_slug[a["slug"]] = a
        except Exception:
            pass

    for slug in args.archives:
        summary = BUILDERS[slug](args.out_dir, args.raw_cache)
        existing_by_slug[slug] = summary

    ordered = [existing_by_slug[s] for s in BUILDERS.keys() if s in existing_by_slug]
    manifest = {
        "generatedAt": now_iso(),
        "totalGeolocated": sum(a["geolocatedCount"] for a in ordered),
        "totalLocations": sum(a["uniqueLocationCount"] for a in ordered),
        "archives": ordered,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nWrote {manifest_path}: {manifest['totalGeolocated']:,} total geolocated photos "
        f"across {manifest['totalLocations']:,} locations in {len(ordered)} archives."
    )


if __name__ == "__main__":
    main()
