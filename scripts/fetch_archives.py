#!/usr/bin/env python3
"""
Fetches and compiles open-data geolocated historical photograph archives into
compact, self-describing location-grouped JSON files under data/archives/:

  1. oldsf      — OldSF.org (San Francisco Public Library, ~13,256 photos)
  2. oldnyc     — OldNYC.org (New York Public Library Milstein Collection, ~49,101 photos)
  3. oldto      — OldTO.org (City of Toronto Archives, ~33,225 live GCS photos)
  4. oldams     — OldAMS (Stadsarchief Amsterdam, ~38,568 photos)
  5. yesterdays — Yesterdays.today (Richmond & Charlottesville VA + Inland Empire CA, ~17,800 photos)

Usage:
  python3 scripts/fetch_archives.py [--archives oldsf oldnyc oldto oldams yesterdays]
                                    [--out-dir data/archives]
                                    [--raw-cache /path/to/raw]
"""

import argparse
import datetime
import html as html_lib
import io
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

USER_AGENT = "Mozilla/5.0"

OLDSF_LATLONS_URL = "https://raw.githubusercontent.com/danvk/oldsf.github.io/master/lat-lons.js"
OLDSF_RECORDS_URL = "https://raw.githubusercontent.com/danvk/oldsf.github.io/master/records.js.zip"
OLDNYC_DATA_URL = "https://raw.githubusercontent.com/oldnyc/oldnyc.github.io/master/data.json"
OLDTO_GEOJSON_URL = "https://raw.githubusercontent.com/sidewalklabs/oldto/master/data/images.geojson"
OLDAMS_PLACES_URL = "https://raw.githubusercontent.com/oldams-nl/oldams/main/data/places.ndjson"
OLDAMS_PHOTOS_URL = "https://raw.githubusercontent.com/oldams-nl/oldams/main/data/photos.ndjson"
YESTERDAYS_GEOREFS_URL = "https://yesterdays.today/api/v2/georeferences/?page_size=100"
YESTERDAYS_IMAGES_URL = "https://yesterdays.today/api/v2/images/?georeferenced=true&page_size=100"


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


BUILDERS = {
    "oldsf": build_oldsf,
    "oldnyc": build_oldnyc,
    "oldto": build_oldto,
    "oldams": build_oldams,
    "yesterdays": build_yesterdays,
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
