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
 14. curatescape    — Curatescape Historic Cities Network (15 preservation city maps, ~8,200 landmarks)
 15. dimu           — DigitaltMuseum Norway Historical Photos (via Arts & Culture Norway / Europeana, ~35,000 photos)
 16. europeana      — Europeana Open Historical Photography (Italy, Germany, Netherlands, Greece, Croatia, Finland, Spain, Austria & WWI, ~35,000 photos)
 17. slvcua         — State Library Victoria — Melbourne & Victoria Streetscapes (1970s CUA, ~18,603 photos)
 18. ecan           — Canterbury Maps / Environment Canterbury Historic Oblique Archive (New Zealand, CC-BY 3.0 NZ, ~3,500+ photos)
 19. ourtownstories — Our Town Stories — Edinburgh City Libraries (Scotland, ~1,380 photos)
 20. saintmaur      — Archives Municipales de Saint-Maur-des-Fossés (Greater Paris Postcards, ~1,072 photos)

Usage:
  python3 scripts/fetch_archives.py [--archives oldsf oldnyc ...]
                                    [--out-dir data/archives]
                                    [--raw-cache /path/to/raw]
"""

import argparse
import csv
import datetime
import html as html_lib
import io
import json
import math
import re
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
APP_USER_AGENT = "HistoricalPhotoTimeMachine/1.0 (+https://github.com/kevinrose42/timemachine)"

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
EUROPEANA_API_URL = "https://api.europeana.eu/record/v2/search.json"
SLV_CUA_PHOTOS_URL = "https://raw.githubusercontent.com/StateLibraryVictoria-SLVLAB/geo-maps-residency/main/cua-photos.json"
ECAN_OBLIQUE_URL = "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Flood_Photos/MapServer/3/query"
OTS_BASE_URL = "https://www.ourtownstories.co.uk"
SAINTMAUR_ODS_URL = "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets/photos-archives-municipales-regule@saint-maur/records"

DIGITALCOMMONWEALTH_SEARCH_URL = "https://www.digitalcommonwealth.org/search.json"
AJAPAIK_NEAREST_URL = "https://ajapaik.ee/api/v1/album/nearest/"
KYPBRISTOL_MAPSERVER_URL = "https://maps2.bristol.gov.uk/server2/rest/services/ext/her_2025/MapServer"
LAYERSOFLONDON_GQL_URL = "https://api.humap.site/v1/graphql"
STOCKHOLMSKALLAN_BASE_URL = "https://stockholmskallan.stockholm.se"
COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
KYPWEST_BASE_URL = "https://maps2.bristol.gov.uk/server2/rest/services/ext"
HAUTSDESEINE_ODS_BASE = (
    "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "fr-229200506-cartes-postales@hauts-de-seine"
)
FONDSPOCHARD_ODS_BASE = (
    "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "fonds-pochard@saint-maur"
)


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


# ---------------------------------------------------------------------------
# Shared Europeana API helpers (used by DigitaltMuseum Norway & Europeana)
# ---------------------------------------------------------------------------
_EUROPEANA_CENTROIDS = (
    (62.0, 10.0),      # Norway country centroid
    (60.472, 8.469),   # Norway alt centroid
    (42.833, 12.833),  # Italy country centroid
    (41.872, 12.567),  # Italy alt centroid
    (39.0, 22.0),      # Greece country centroid
    (39.074, 21.824),  # Greece alt centroid
    (52.5, 5.75),      # Netherlands country centroid
    (52.133, 5.291),   # Netherlands alt centroid
    (51.5, 10.5),      # Germany country centroid
    (51.166, 10.452),  # Germany alt centroid
    (64.0, 26.0),      # Finland country centroid
    (61.924, 25.748),  # Finland alt centroid
    (45.167, 15.5),    # Croatia country centroid
    (45.1, 15.2),      # Croatia alt centroid
    (40.0, -4.0),      # Spain country centroid
    (47.333, 13.333),  # Austria country centroid
    (46.0, 2.0),       # France country centroid
    (47.0, 2.0),       # France alt centroid
    (52.0, 20.0),      # Poland country centroid
)


def _pick_europeana_coord(it: dict) -> tuple[float, float] | None:
    lats = it.get("edmPlaceLatitude") or []
    lngs = it.get("edmPlaceLongitude") or []
    if not lats or not lngs:
        return None
    best = None
    best_score = -1
    for la_raw, lo_raw in zip(lats, lngs):
        la_s = str(la_raw).strip()
        lo_s = str(lo_raw).strip()
        try:
            lat = float(la_s)
            lng = float(lo_s)
        except Exception:
            continue
        if not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0):
            continue
        if lat == 0.0 and lng == 0.0:
            continue
        # Skip whole-degree country centroids like (59.0, 26.0) or (51.0, 10.0)
        if abs(lat - round(lat)) < 1e-6 and abs(lng - round(lng)) < 1e-6:
            continue
        # Skip known generic national centroids
        is_centroid = any(abs(lat - clat) < 0.01 and abs(lng - clng) < 0.01 for clat, clng in _EUROPEANA_CENTROIDS)
        if is_centroid:
            continue
        dec_lat = len(la_s.split(".")[1].rstrip("0")) if "." in la_s else 0
        dec_lng = len(lo_s.split(".")[1].rstrip("0")) if "." in lo_s else 0
        if max(dec_lat, dec_lng) < 2:
            continue
        score = dec_lat + dec_lng
        if score > best_score:
            best_score = score
            best = (round(lat, 6), round(lng, 6))
    return best


def _pick_europeana_place(it: dict, country_fallback: str = "") -> str:
    la = it.get("edmPlaceLabelLangAware")
    candidates = []
    if isinstance(la, dict):
        for lang in ("en", "no", "nb", "it", "de", "nl", "fi", "fr", "es", "hr", "el", "def"):
            vals = la.get(lang)
            if isinstance(vals, list):
                candidates.extend(vals)
                if candidates:
                    break
    if not candidates:
        pl = it.get("edmPlaceLabel") or []
        if isinstance(pl, list):
            for p in pl:
                if isinstance(p, dict) and p.get("def"):
                    candidates.append(p["def"])
                elif isinstance(p, str):
                    candidates.append(p)
    # Pick the most specific non-country label
    generic = {
        "norway", "norge", "italy", "italia", "germany", "deutschland", "netherlands",
        "nederland", "greece", "ελλάδα", "croatia", "hrvatska", "finland", "suomi",
        "spain", "españa", "austria", "österreich", "france", "europe", "sweden", "sverige",
    }
    cleaned = []
    for raw in candidates:
        s = clean_str(raw, max_len=80)
        if not s:
            continue
        if "," in s:
            parts = [p.strip() for p in s.split(",") if p.strip()]
            # Deduplicate repeated endings like "Norge, Oslo, Oslo" -> "Oslo"
            dedup = []
            for p in parts:
                if p.lower() not in generic and (not dedup or p.lower() != dedup[-1].lower()):
                    dedup.append(p)
            if dedup:
                cleaned.append(", ".join(dedup[-2:]))
                continue
        if s.lower() not in generic:
            cleaned.append(s)
    if cleaned:
        # Prefer shortest meaningful specific place or last entry
        return clean_str(cleaned[-1], max_len=65)
    return country_fallback


def _slim_europeana_item(it: dict) -> dict:
    """Keep only fields needed for archive compilation (~10x lower RAM and cache size)."""
    place_la = it.get("edmPlaceLabelLangAware")
    slim_la = {}
    if isinstance(place_la, dict):
        for lang in ("en", "no", "nb", "it", "de", "nl", "fi", "fr", "es", "hr", "el", "def"):
            if place_la.get(lang):
                slim_la[lang] = place_la[lang][:4]
                break
    return {
        "id": it.get("id"),
        "title": (it.get("title") or [])[:1],
        "year": (it.get("year") or [])[:2],
        "dcCreator": (it.get("dcCreator") or [])[:1],
        "dataProvider": (it.get("dataProvider") or [])[:1],
        "country": (it.get("country") or [])[:1],
        "edmPlaceLatitude": (it.get("edmPlaceLatitude") or [])[:6],
        "edmPlaceLongitude": (it.get("edmPlaceLongitude") or [])[:6],
        "edmPlaceLabelLangAware": slim_la or None,
        "edmPreview": (it.get("edmPreview") or [])[:1],
        "edmIsShownBy": (it.get("edmIsShownBy") or [])[:1],
        "edmIsShownAt": (it.get("edmIsShownAt") or [])[:1],
    }


def _fetch_europeana_cursor(query: str, qfs: list[str], max_items: int, label: str) -> list[dict]:
    items = []
    cursor = "*"
    pages = 0
    while cursor and len(items) < max_items:
        params = [
            ("wskey", "api2demo"),
            ("query", query),
            ("reusability", "open"),
            ("rows", "100"),
            ("cursor", cursor),
            ("profile", "standard"),
        ]
        for qf in qfs:
            params.append(("qf", qf))
        url = EUROPEANA_API_URL + "?" + urllib.parse.urlencode(params)
        last_err = None
        data = None
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=35) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                break
            except Exception as exc:
                last_err = exc
                time.sleep(0.8 * (2**attempt))
        if data is None:
            print(f"    WARN: Europeana {label} page {pages} failed: {last_err}", flush=True)
            break
        batch = data.get("items") or []
        if not batch:
            break
        items.extend(_slim_europeana_item(x) for x in batch)
        pages += 1
        next_cursor = data.get("nextCursor")
        if pages % 25 == 0 or not next_cursor or len(items) >= max_items:
            print(
                f"    Europeana [{label}]: {len(items):,} / "
                f"{min(max_items, data.get('totalResults', len(items))):,} fetched ({pages} pages)",
                flush=True,
            )
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    return items[:max_items]


# ---------------------------------------------------------------------------
# 16. DigitaltMuseum — Norway Historical Photos (https://digitaltmuseum.no/)
# ---------------------------------------------------------------------------
def build_dimu(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[16/21] Building DigitaltMuseum — Norway Historical Photos...", flush=True)
    cache_file = raw_cache / "dimu_norway_raw.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        raw_items = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        raw_items = _fetch_europeana_cursor(
            query="pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:*",
            qfs=[
                'PROVIDER:"Arts and Culture Norway"',
                "TYPE:IMAGE",
                'proxy_dc_type:"Photograph"',
            ],
            max_items=40000,
            label="DigitaltMuseum Norway",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_items, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    dimu_img_re = re.compile(r"https?://(?:pdms|ems)\.dimu\.org/image/([A-Za-z0-9_-]+)")
    dimu_page_re = re.compile(r"https?://digitaltmuseum\.(?:org|no|se)/([A-Za-z0-9._-]+)")
    no_decade_re = re.compile(r"\b(18[4-9]0|19\d0)\s*[-]?\s*(?:årene|tallet)\b", re.I)

    for it in raw_items:
        shown_list = it.get("edmIsShownBy") or []
        shown = shown_list[0] if shown_list else ""
        m_img = dimu_img_re.search(str(shown))
        if not m_img:
            continue
        media_id = m_img.group(1)

        at_list = it.get("edmIsShownAt") or []
        m_page = dimu_page_re.search(str(at_list[0])) if at_list else None
        raw_id = str(it.get("id") or "")
        pid = m_page.group(1) if m_page else raw_id.split("/")[-1].lstrip("_")
        if not pid or pid in seen:
            continue

        coord = _pick_europeana_coord(it)
        if not coord:
            continue
        lat, lng = coord

        title_raw = (it.get("title") or [""])[0]
        title_clean = clean_str(title_raw, max_len=155)
        low_title = title_clean.lower()
        if "mangler negativ" in low_title or "negativ mangler" in low_title or "mangler bilde" in low_title:
            continue

        dp = clean_str((it.get("dataProvider") or [""])[0], max_len=70)
        place = _pick_europeana_place(it, "")
        if not title_clean or low_title in ("fotografi", "photograph", "foto", "bilde"):
            if place:
                title_clean = f"{place} ({dp})" if dp else place
            elif dp:
                title_clean = f"{dp} #{pid}"
            else:
                title_clean = f"DigitaltMuseum #{pid}"

        year = None
        year_label = "Undated"
        yr_list = it.get("year") or []
        for yv in yr_list:
            y = extract_year(yv)
            if y:
                year = y
                year_label = str(y)
                break
        if year is None:
            m_dec = no_decade_re.search(title_clean)
            if m_dec:
                year = int(m_dec.group(1))
                year_label = f"{year}s"
            else:
                y2 = extract_year_from_title(title_clean)
                if y2:
                    year = y2
                    year_label = str(y2)

        creator = clean_str((it.get("dcCreator") or [""])[0], max_len=60)
        notes_parts = []
        if place:
            notes_parts.append(f"{place}, Norway")
        else:
            notes_parts.append("Norway")
        if (
            creator
            and not creator.startswith(("#", "http://", "https://"))
            and not re.match(r"^[0-9A-Fa-f-]{16,}$", creator)
            and creator.lower() not in ("ukjent", "unknown")
        ):
            notes_parts.append(creator)
        if dp:
            notes_parts.append(dp)
        notes = clean_str(" · ".join(notes_parts), max_len=165)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title_clean, year_label, year, notes, 1200, 900, media_id, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "dimu",
        "title": "DigitaltMuseum — Norway Historical Photos",
        "shortTitle": "DigitaltMuseum (Norway)",
        "badge": "NO",
        "city": "Oslo, Bergen, Trondheim & Norway",
        "sourceUrl": "https://digitaltmuseum.no/",
        "publisher": "Arts and Culture Norway / KulturIT DigitaltMuseum Partner Museums (via Europeana Open Access)",
        "rights": (
            "Open-access historical photographs from Norwegian museums published on DigitaltMuseum (digitaltmuseum.no) "
            "and aggregated via Europeana with open reusability (Public Domain / CC0 / CC-BY / CC-BY-SA). "
            "See the linked DigitaltMuseum record for exact institutional credit and license."
        ),
        "center": [60.8, 9.8],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(raw_items), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://pdms.dimu.org/image/{v}?dimension=400x400",
                "preview": "https://pdms.dimu.org/image/{v}?dimension=800x800",
                "full": "https://pdms.dimu.org/image/{v}?dimension=1200x1200",
                "page": "https://digitaltmuseum.org/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 17. Europeana — Open European Historical Photography (10+ European Nations)
# ---------------------------------------------------------------------------
EUROPEANA_SLICES = [
    (
        "italy_beic",
        "Italy",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:*",
        ['DATA_PROVIDER:"European Library of Information and Culture"', "TYPE:IMAGE", "YEAR:[1840 TO 1995]"],
        10200,
    ),
    (
        "nl_na",
        "Netherlands",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:*",
        ['DATA_PROVIDER:"National Archives of the Netherlands"', "TYPE:IMAGE", "YEAR:[1840 TO 1995]"],
        6500,
    ),
    (
        "greece_elia",
        "Greece",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:* AND (φωτογραφία OR photograph OR καρτ)",
        [
            'DATA_PROVIDER:"Hellenic Literary and Historical Archive - Cultural Foundation of the National Bank Of Greece"',
            "TYPE:IMAGE",
            "YEAR:[1840 TO 1995]",
        ],
        5000,
    ),
    (
        "germany",
        "Germany",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:* AND (Fotografie OR Foto OR Ansichtskarte)",
        ['COUNTRY:"Germany"', "TYPE:IMAGE", '-PROVIDER:"OpenUp!"', "YEAR:[1840 TO 1995]"],
        4600,
    ),
    (
        "croatia",
        "Croatia",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:* AND (fotografija OR razglednica OR photograph)",
        ['COUNTRY:"Croatia"', "TYPE:IMAGE", '-PROVIDER:"OpenUp!"', "YEAR:[1840 TO 1995]"],
        4500,
    ),
    (
        "finland",
        "Finland",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:* AND (valokuva OR photograph)",
        ['COUNTRY:"Finland"', "TYPE:IMAGE", "YEAR:[1840 TO 1995]"],
        3300,
    ),
    (
        "wwi",
        "Europe (WWI)",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:*",
        ['DATA_PROVIDER:"Europeana 1914-1918"', "TYPE:IMAGE"],
        1200,
    ),
    (
        "spain",
        "Spain",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:* AND (fotografía OR fotografia OR postal OR photograph)",
        ['COUNTRY:"Spain"', "TYPE:IMAGE", '-PROVIDER:"OpenUp!"', "YEAR:[1840 TO 1995]"],
        650,
    ),
    (
        "austria",
        "Austria",
        "pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:* AND (Fotografie OR Foto OR Ansichtskarte)",
        ['COUNTRY:"Austria"', "TYPE:IMAGE", '-PROVIDER:"OpenUp!"', "YEAR:[1840 TO 1995]"],
        500,
    ),
]


def build_europeana(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[17/21] Building Europeana — Open European Historical Photography...", flush=True)
    cache_file = raw_cache / "europeana_open_raw.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        slice_data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        slice_data = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = {
                pool.submit(_fetch_europeana_cursor, query, qfs, max_items, f"{skey}/{country_lbl}"): skey
                for skey, country_lbl, query, qfs, max_items in EUROPEANA_SLICES
            }
            for fut in as_completed(futs):
                skey = futs[fut]
                slice_data[skey] = fut.result()
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(slice_data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    total_raw = 0
    uri_param_re = re.compile(r"[?&]uri=([^&]+)")

    for skey, country_lbl, _, _, _ in EUROPEANA_SLICES:
        rows = slice_data.get(skey) or []
        total_raw += len(rows)
        for it in rows:
            rec_id = str(it.get("id") or "").strip()
            pid = rec_id.lstrip("/")
            if not pid or pid in seen:
                continue

            coord = _pick_europeana_coord(it)
            if not coord:
                continue
            lat, lng = coord

            dp = clean_str((it.get("dataProvider") or [""])[0], max_len=70)
            rec_country = clean_str((it.get("country") or [country_lbl])[0], max_len=40) or country_lbl
            # Fix upstream Allied Museum / German records where lon/lat were inverted (e.g. Berlin 13.28, 52.42)
            if (dp == "Allied Museum" or rec_country == "Germany") and 5.0 <= lat <= 16.0 and 47.0 <= lng <= 55.5:
                lat, lng = lng, lat

            prev_list = it.get("edmPreview") or []
            prev_url = str(prev_list[0]) if prev_list else ""
            m_uri = uri_param_re.search(prev_url)
            if not m_uri:
                continue
            enc_uri = m_uri.group(1)

            shown_list = it.get("edmIsShownBy") or []
            shown_url = str(shown_list[0]).strip() if shown_list else ""
            if shown_url.startswith("https://") and "|" not in shown_url and " " not in shown_url and len(shown_url) < 220:
                img_key = f"{enc_uri}|{shown_url[8:]}"
                rule_key = "https_full"
            else:
                img_key = enc_uri
                rule_key = None

            title_raw = (it.get("title") or [""])[0]
            title_clean = clean_str(title_raw, max_len=155)
            place = _pick_europeana_place(it, "")
            if not title_clean:
                title_clean = f"{place or rec_country} — {dp}" if dp else f"Europeana #{pid}"

            year = None
            year_label = "Undated"
            for yv in it.get("year") or []:
                y = extract_year(yv)
                if y:
                    year = y
                    year_label = str(y)
                    break
            if year is None:
                y2 = extract_year_from_title(title_clean)
                if y2:
                    year = y2
                    year_label = str(y2)

            creator = clean_str((it.get("dcCreator") or [""])[0], max_len=55)
            # Use specific place directly to avoid pairing foreign photo locations with the holding museum's country
            loc_str = place if place else rec_country
            notes_parts = [loc_str]
            if (
                creator
                and not creator.startswith(("#", "http://", "https://"))
                and not re.match(r"^[0-9A-Fa-f-]{16,}$", creator)
                and creator.lower() not in ("unknown", "unidentified", "anonym", "anonimo")
            ):
                notes_parts.append(creator)
            if dp:
                notes_parts.append(dp)
            notes = clean_str(" · ".join(notes_parts), max_len=170)

            seen.add(pid)
            buckets[(lat, lng)].append([pid, title_clean, year_label, year, notes, 800, 600, img_key, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "europeana",
        "title": "Europeana — Open European Historical Photography",
        "shortTitle": "Europeana (European Heritage)",
        "badge": "EU",
        "city": "Italy, Netherlands, Greece, Germany, Croatia, Finland, Spain & Austria",
        "sourceUrl": "https://www.europeana.eu/",
        "publisher": "Europeana Foundation & Partner Heritage Institutions (BEIC Paolo Monti, Nationaal Archief, ELIA, DDB/museum-digital, MUO Zagreb, Finnish Heritage Agency & Europeana 1914–1918)",
        "rights": (
            "Open-reusability historical photographs (Public Domain / CC0 / CC-BY / CC-BY-SA) aggregated via the Europeana "
            "Search API (api.europeana.eu). See each linked Europeana item page for exact institutional attribution and license."
        ),
        "center": [47.2, 14.5],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_raw, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "preview": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "full": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "page": "https://www.europeana.eu/item/{id}",
            },
            "https_full": {
                "thumb": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v0}&type=IMAGE",
                "preview": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v0}&type=IMAGE",
                "full": "https://{v1}",
                "page": "https://www.europeana.eu/item/{id}",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 18. State Library Victoria — Melbourne & Victoria Streetscapes (1970s CUA)
# ---------------------------------------------------------------------------
def build_slvcua(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[18/21] Building State Library Victoria — Melbourne & Victoria Streetscapes (CUA)...")
    cache_file = raw_cache / "slv_cua_photos.json" if raw_cache else None
    raw_bytes = fetch_bytes(SLV_CUA_PHOTOS_URL, cache_file=cache_file, timeout=90)
    segments = json.loads(raw_bytes.decode("utf-8"))

    side_offsets = {
        "north": (0.000045, 0.0),
        "south": (-0.000045, 0.0),
        "east": (0.0, 0.000055),
        "west": (0.0, -0.000055),
        "north-east": (0.000035, 0.00004),
        "north-west": (0.000035, -0.00004),
        "south-east": (-0.000035, 0.00004),
        "south-west": (-0.000035, -0.00004),
    }

    buckets = defaultdict(list)
    seen = set()
    total_raw = 0

    for seg in segments:
        paths = seg.get("paths") or []
        pts = []
        for path in paths:
            if isinstance(path, list):
                for pt in path:
                    if isinstance(pt, list) and len(pt) >= 2:
                        pts.append(pt)
        if not pts:
            continue
        mid = pts[len(pts) // 2]
        try:
            base_lng = float(mid[0])
            base_lat = float(mid[1])
        except Exception:
            continue
        if not (-40.0 <= base_lat <= -33.5 and 140.5 <= base_lng <= 150.5):
            continue

        seg_title = clean_str(seg.get("title"), max_len=150)
        # Extract suburb from "Street Name, Suburb, from CrossA to CrossB"
        parts = [p.strip() for p in seg_title.split(",") if p.strip()]
        suburb = parts[1] if len(parts) >= 2 and not parts[1].lower().startswith("from ") else "Melbourne"
        suburb = clean_str(suburb, max_len=45)

        for side in seg.get("sides") or []:
            side_name = clean_str(side.get("side") or "", max_len=30)
            side_title = clean_str(side.get("title") or seg_title, max_len=155)
            dlat, dlng = 0.0, 0.0
            sl = side_name.lower()
            for k, (oy, ox) in side_offsets.items():
                if k in sl:
                    dlat, dlng = oy, ox
                    break
            lat = round(base_lat + dlat, 6)
            lng = round(base_lng + dlng, 6)

            imgs = side.get("images") or []
            total_raw += len(imgs)
            for idx, im in enumerate(imgs, start=1):
                ie_id = str(im.get("ie_id") or "").strip()
                image_id = str(im.get("image_id") or "").strip()
                if not ie_id or not image_id:
                    continue
                pid = str(im.get("file_id") or ie_id).strip()
                if pid in seen:
                    continue
                seen.add(pid)

                title = side_title if len(imgs) == 1 else clean_str(f"{side_title} ({idx}/{len(imgs)})", max_len=160)
                notes = clean_str(
                    f"{suburb}, Victoria · Committee for Urban Action 1970s Streetscape Survey · State Library Victoria",
                    max_len=175,
                )
                img_key = f"{ie_id}|{image_id}"
                buckets[(lat, lng)].append([pid, title, "1970s", 1970, notes, 1200, 800, img_key, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "slvcua",
        "title": "State Library Victoria — Melbourne & Victoria Streetscapes (1970s CUA)",
        "shortTitle": "State Library Victoria (Melbourne)",
        "badge": "MEL",
        "city": "Melbourne & Victoria, Australia",
        "sourceUrl": "https://lab.slv.vic.gov.au/articles/geolocating-photos-cua",
        "publisher": "State Library Victoria (Committee for Urban Action Collection; geolocated by Tim Sherratt, SLV LAB)",
        "rights": (
            "1970s streetscape photographs from the Committee for Urban Action collection at State Library Victoria, "
            "geolocated to OpenStreetMap street segments by Tim Sherratt (SLV LAB) and served via State Library Victoria IIIF. "
            "Click through to the SLV viewer for item rights and reproduction details."
        ),
        "center": [-37.8136, 144.9631],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_raw, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://rosetta.slv.vic.gov.au/iiif/2/{v0}:{v1}.jpg/full/,400/0/default.jpg",
                "preview": "https://rosetta.slv.vic.gov.au/iiif/2/{v0}:{v1}.jpg/full/,800/0/default.jpg",
                "full": "https://rosetta.slv.vic.gov.au/iiif/2/{v0}:{v1}.jpg/full/1600,/0/default.jpg",
                "page": "https://viewer.slv.vic.gov.au/?entity={v0}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 19. Canterbury Maps — New Zealand Historic Oblique Archive (1926–2004, CC-BY)
# ---------------------------------------------------------------------------
def build_ecan(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[19/21] Building Canterbury Maps — New Zealand Historic Oblique Archive (CC-BY 3.0 NZ)...")
    cache_file = raw_cache / "ecan_oblique_raw.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        features = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        features = []
        offset = 0
        page_size = 1000
        where_clause = "DISPLAY IS NOT NULL AND LICENSE LIKE '%creativecommons%' AND DATE_TAKEN < TIMESTAMP '2005-01-01 00:00:00'"
        while True:
            params = urllib.parse.urlencode({
                "where": where_clause,
                "outFields": "OBJECTID,PHOTO_ID,DATE_TAKEN,DESCRIPTION,TAKEN_BY,DIRECTION,CATCHMENT,THUMBNAIL,DISPLAY",
                "outSR": "4326",
                "orderByFields": "OBJECTID ASC",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_size),
                "f": "json",
            })
            url = f"{ECAN_OBLIQUE_URL}?{params}"
            last_err = None
            data = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=35) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.8 * (2**attempt))
            if data is None:
                raise RuntimeError(f"ECan fetch failed at offset {offset}: {last_err}")
            batch = data.get("features") or []
            if not batch:
                break
            features.extend(batch)
            print(f"    ECan NZ fetched {len(features):,} CC-BY oblique photos...")
            if len(batch) < page_size and not data.get("exceededTransferLimit"):
                break
            offset += len(batch)

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(features, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    marker = "\\Historic_Flood_Imagery\\"
    buckets = defaultdict(list)
    seen = set()

    for ft in features:
        attrs = ft.get("attributes") or {}
        geom = ft.get("geometry") or {}
        oid = attrs.get("OBJECTID")
        if oid is None:
            continue
        pid = str(oid)
        if pid in seen:
            continue

        paths = geom.get("paths") or []
        pts = paths[0] if paths and isinstance(paths[0], list) else []
        if not pts:
            continue
        mid = pts[len(pts) // 2]
        try:
            lng = round(float(mid[0]), 6)
            lat = round(float(mid[1]), 6)
        except Exception:
            continue
        if not (-47.5 <= lat <= -41.0 and 168.0 <= lng <= 175.5):
            continue

        disp_raw = str(attrs.get("DISPLAY") or "").strip()
        thumb_raw = str(attrs.get("THUMBNAIL") or disp_raw).strip()
        if marker not in disp_raw:
            continue
        disp_rel = disp_raw.split(marker, 1)[1].split("&")[0].strip()
        thumb_rel = thumb_raw.split(marker, 1)[1].split("&")[0].strip() if marker in thumb_raw else disp_rel
        # Skip known missing date folder on ECan proxy and extra-dot filenames rejected by IIS
        if disp_rel.startswith("19800601\\"):
            continue
        disp_base = disp_rel.split("\\")[-1]
        thumb_base = thumb_rel.split("\\")[-1]
        if disp_base.count(".") != 1 or thumb_base.count(".") != 1:
            continue
        if not disp_base.lower().endswith((".jpg", ".jpeg", ".png")):
            continue

        seen.add(pid)
        t_enc = urllib.parse.quote(thumb_rel, safe="")
        d_enc = urllib.parse.quote(disp_rel, safe="")
        img_key = f"{t_enc}|{d_enc}"

        desc = clean_str(attrs.get("DESCRIPTION"), max_len=155)
        catchment = clean_str(attrs.get("CATCHMENT"), max_len=55)
        taken_by = clean_str(attrs.get("TAKEN_BY"), max_len=55)
        direction = clean_str(attrs.get("DIRECTION"), max_len=25)
        photo_code = clean_str(attrs.get("PHOTO_ID"), max_len=30)

        title = desc or (f"{catchment} Oblique Aerial #{photo_code or pid}" if catchment else f"Canterbury Oblique #{photo_code or pid}")
        dt_ms = attrs.get("DATE_TAKEN")
        year = None
        year_label = "Undated"
        if isinstance(dt_ms, (int, float)):
            try:
                dt = datetime.datetime.fromtimestamp(dt_ms / 1000.0, datetime.timezone.utc)
                if 1900 <= dt.year <= 2026:
                    year = dt.year
                    year_label = dt.strftime("%Y-%m-%d")
            except Exception:
                pass

        notes_parts = [f"{catchment}, Canterbury, NZ" if catchment else "Canterbury, New Zealand"]
        if direction:
            notes_parts.append(f"Facing {direction}")
        if taken_by:
            notes_parts.append(taken_by)
        notes_parts.append("CC-BY 3.0 NZ")
        notes = clean_str(" · ".join(notes_parts), max_len=170)

        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1001, 806, img_key, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "ecan",
        "title": "Canterbury Maps — New Zealand Historic Oblique Archive (1926–2004)",
        "shortTitle": "Canterbury Maps (New Zealand)",
        "badge": "NZ",
        "city": "Christchurch & Canterbury, New Zealand",
        "sourceUrl": "https://canterburymaps.govt.nz/",
        "publisher": "Environment Canterbury Regional Council / Canterbury Maps (CC-BY 3.0 NZ)",
        "rights": (
            "Geolocated historical oblique aerial photographs (1926–2004) of Christchurch, Banks Peninsula, Canterbury Plains "
            "and Southern Alps published by Environment Canterbury under Creative Commons Attribution 3.0 New Zealand (CC-BY 3.0 NZ)."
        ),
        "center": [-43.5321, 172.6362],
        "zoom": 9,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(features), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://apps.canterburymaps.govt.nz/FileHandler/proxy.ashx?url=nothing&filename=%5CHistoric_Flood_Imagery%5C{v0}",
                "preview": "https://apps.canterburymaps.govt.nz/FileHandler/proxy.ashx?url=nothing&filename=%5CHistoric_Flood_Imagery%5C{v1}&ccby=Environment%20Canterbury",
                "full": "https://apps.canterburymaps.govt.nz/FileHandler/proxy.ashx?url=nothing&filename=%5CHistoric_Flood_Imagery%5C{v1}&ccby=Environment%20Canterbury",
                "page": "https://canterburymaps.govt.nz/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 20. Our Town Stories — Edinburgh City Libraries (Scotland)
# ---------------------------------------------------------------------------
def build_ourtownstories(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[20/21] Building Our Town Stories — Edinburgh City Libraries (Scotland)...")
    img_cache = raw_cache / "ots_images.json" if raw_cache else None
    nt_cache = raw_cache / "ots_nowandthen.json" if raw_cache else None

    def fetch_ots(endpoint: str, cfile: Path | None) -> dict:
        if cfile and cfile.exists():
            print(f"  Using cached {cfile.name} ({cfile.stat().st_size / (1024*1024):.2f} MB)")
            return json.loads(cfile.read_text(encoding="utf-8"))
        url = f"{OTS_BASE_URL}{endpoint}"
        print(f"  Downloading {url} ...")
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "HistoricalPhotoTimeMachine/1.0 (+https://github.com/kevinrose42/timemachine)",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        if cfile:
            cfile.parent.mkdir(parents=True, exist_ok=True)
            cfile.write_bytes(data)
        return json.loads(data.decode("utf-8"))

    imgs_raw = fetch_ots("/wp-json/otsmap/v1/image", img_cache)
    nt_raw = fetch_ots("/wp-json/otsmap/v1/nowandthen", nt_cache)

    img_prefix = "https://www.ourtownstories.co.uk/wp-content/uploads/otsmaps/images/"

    def rel_img(u: str) -> str:
        s = str(u or "").strip()
        if not s:
            return ""
        if s.startswith(img_prefix):
            return s[len(img_prefix):]
        if s.startswith("http://") or s.startswith("https://") or s.startswith("/"):
            return ""
        return s

    buckets = defaultdict(list)
    seen = set()

    combined = [("image", o) for o in (imgs_raw.get("objects") or [])] + [
        ("nowandthen", o) for o in (nt_raw.get("objects") or [])
    ]

    for kind, o in combined:
        oid = o.get("id")
        if oid is None:
            continue
        pid = f"{'nt' if kind == 'nowandthen' else 'img'}_{oid}"
        if pid in seen:
            continue
        try:
            lat = round(float(o.get("lat")), 6)
            lng = round(float(o.get("long")), 6)
        except Exception:
            continue
        if not (55.75 <= lat <= 56.10 and -3.60 <= lng <= -2.95):
            continue

        if kind == "nowandthen":
            full_rel = rel_img(o.get("old_image_url_1000") or o.get("old_image"))
            thumb_rel = rel_img(o.get("old_image_url_300")) or full_rel
        else:
            full_rel = rel_img(o.get("image_url_1000") or o.get("image"))
            thumb_rel = rel_img(o.get("image_url_300") or o.get("image_url_240")) or full_rel

        if not full_rel or "|" in full_rel or "|" in thumb_rel:
            continue

        seen.add(pid)
        title = clean_str(o.get("title"), max_len=155) or f"Edinburgh #{oid}"
        year = extract_year(o.get("year")) or extract_year_from_title(title)
        year_label = str(year) if year else "Undated"
        if kind == "nowandthen" and o.get("year_new"):
            year_label = f"{year_label} (Then & Now)" if year else "Then & Now"

        author = clean_str(o.get("author"), max_len=60)
        desc = clean_str(o.get("description"), max_len=150)
        notes_parts = ["Edinburgh, Scotland"]
        if author and author.lower() not in ("unknown", "unidentified", "n/a"):
            notes_parts.append(author)
        if desc:
            notes_parts.append(desc)
        notes = clean_str(" · ".join(notes_parts), max_len=185)

        slug = clean_str(o.get("slug"), max_len=100) or str(oid)
        img_key = f"{thumb_rel}|{full_rel}" if thumb_rel != full_rel else full_rel
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1000, 750, img_key, None, slug])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "ourtownstories",
        "title": "Our Town Stories — Edinburgh City Libraries",
        "shortTitle": "Our Town Stories (Edinburgh)",
        "badge": "EDI",
        "city": "Edinburgh, Scotland",
        "sourceUrl": "https://www.ourtownstories.co.uk/",
        "publisher": "Edinburgh City Libraries — Capital Collections (Our Town Stories)",
        "rights": (
            "Geolocated historical photographs and Then & Now landmarks of Edinburgh from Edinburgh City Libraries' "
            "Capital Collections via Our Town Stories (ourtownstories.co.uk). Rights remain with Edinburgh Libraries and credited photographers."
        ),
        "center": [55.9533, -3.1883],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(combined), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "pageTemplate": "https://www.ourtownstories.co.uk/image/{p}",
        "urlRules": {
            "default": {
                "thumb": "https://www.ourtownstories.co.uk/wp-content/uploads/otsmaps/images/{v0}",
                "preview": "https://www.ourtownstories.co.uk/wp-content/uploads/otsmaps/images/{v1}",
                "full": "https://www.ourtownstories.co.uk/wp-content/uploads/otsmaps/images/{v1}",
                "page": "https://www.ourtownstories.co.uk/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 21. Archives Municipales de Saint-Maur-des-Fossés — Greater Paris Postcards
# ---------------------------------------------------------------------------
def build_saintmaur(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[21/21] Building Archives Municipales de Saint-Maur-des-Fossés (Greater Paris Postcards)...")
    cache_file = raw_cache / "saintmaur_raw.json" if raw_cache else None

    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = []
        offset = 0
        limit = 100
        while True:
            params = urllib.parse.urlencode({
                "where": "geopoint IS NOT NULL",
                "limit": str(limit),
                "offset": str(offset),
            })
            url = f"{SAINTMAUR_ODS_URL}?{params}"
            last_err = None
            data = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=25) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.8 * (2**attempt))
            if data is None:
                raise RuntimeError(f"Saint-Maur fetch failed at offset {offset}: {last_err}")
            batch = data.get("results") or []
            if not batch:
                break
            records.extend(batch)
            if len(batch) < limit or len(records) >= int(data.get("total_count") or 0):
                break
            offset += len(batch)

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()

    for rec in records:
        gp = rec.get("geopoint")
        fobj = rec.get("file")
        if not isinstance(gp, dict) or not isinstance(fobj, dict):
            continue
        file_id = str(fobj.get("id") or "").strip()
        if not file_id:
            continue
        try:
            lat = round(float(gp.get("lat")), 6)
            lng = round(float(gp.get("lon")), 6)
        except Exception:
            continue
        if not (48.75 <= lat <= 48.86 and 2.43 <= lng <= 2.55):
            continue

        cote = rec.get("cote")
        pid = f"3fi{cote}" if cote is not None else file_id[:12]
        if pid in seen:
            pid = f"{pid}_{file_id[:6]}"
        if pid in seen:
            continue
        seen.add(pid)

        nom = clean_str(rec.get("nom"), max_len=150)
        lieu = clean_str(rec.get("lieu"), max_len=90)
        quartier = clean_str(rec.get("quartier"), max_len=55)
        adresse = clean_str(rec.get("adresse"), max_len=80)
        theme = clean_str(rec.get("theme"), max_len=55)
        source = clean_str(rec.get("source"), max_len=65)

        title = nom or lieu or (f"{quartier} — Carte postale #{pid}" if quartier else f"Saint-Maur-des-Fossés #{pid}")
        year = extract_year(rec.get("date")) or extract_year_from_title(title)
        year_label = clean_str(rec.get("date"), max_len=24) or (str(year) if year else "Early 1900s")

        notes_parts = [f"{quartier}, Saint-Maur-des-Fossés (Greater Paris)" if quartier else "Saint-Maur-des-Fossés (Greater Paris)"]
        if lieu and lieu.lower() not in title.lower():
            notes_parts.append(lieu)
        if adresse:
            notes_parts.append(adresse)
        if theme:
            notes_parts.append(theme)
        if source:
            notes_parts.append(source)
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        w = int(fobj.get("width") or 800)
        h = int(fobj.get("height") or 600)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, w, h, file_id, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "saintmaur",
        "title": "Archives Municipales de Saint-Maur-des-Fossés — Greater Paris Postcards",
        "shortTitle": "Saint-Maur-des-Fossés (Greater Paris)",
        "badge": "IDF",
        "city": "Saint-Maur-des-Fossés (Greater Paris), France",
        "sourceUrl": "https://data.opendatasoft.com/explore/dataset/photos-archives-municipales-regule@saint-maur/information/",
        "publisher": "Archives Municipales de la Ville de Saint-Maur-des-Fossés (Licence Ouverte / Open Data France)",
        "rights": (
            "Geolocated historical postcards and photographs from the Municipal Archives of Saint-Maur-des-Fossés "
            "(Val-de-Marne, Greater Paris) published as open data via Opendatasoft."
        ),
        "center": [48.7995, 2.4935],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets/photos-archives-municipales-regule@saint-maur/files/{v}",
                "preview": "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets/photos-archives-municipales-regule@saint-maur/files/{v}",
                "full": "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets/photos-archives-municipales-regule@saint-maur/files/{v}",
                "page": "https://data.opendatasoft.com/explore/dataset/photos-archives-municipales-regule@saint-maur/table/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 21. Archives de la Planete — Musee Albert-Kahn (Global, 1909–1937 Autochromes)
# ---------------------------------------------------------------------------
def build_albertkahn(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[21/23] Building Archives de la Planète (Musée Albert-Kahn)...")
    base_api = "https://data.opendatasoft.com/api/explore/v2.1/catalog/datasets/archives-de-la-planete@hauts-de-seine"
    select_cols = (
        "identifiant_fakir,numero_d_inventaire,legende_originale_titre,legende_revisee,"
        "lieu,date_de_prise_de_vue,operateur,mission_serie,procede_technique,pays,ville,"
        "geo_point,photo_ftp,licence_reutilisation_1"
    )
    export_url = (
        f"{base_api}/exports/jsonl?"
        + urllib.parse.urlencode(
            {
                "select": select_cols,
                "where": "geo_point is not null and photo_ftp is not null",
            }
        )
    )
    raw_bytes = fetch_bytes(
        export_url,
        raw_cache / "albertkahn_exports.jsonl" if raw_cache else None,
        timeout=180,
    )

    total_catalog = 54998
    try:
        meta = json.loads(fetch_bytes(f"{base_api}/records?limit=0", timeout=20).decode("utf-8"))
        if isinstance(meta.get("total_count"), int) and meta["total_count"] > 0:
            total_catalog = meta["total_count"]
    except Exception:
        pass

    def tidy(val, max_len: int = 0) -> str:
        if val is None:
            return ""
        s = re.sub(r"<[^>]+>", " ", str(val))
        s = re.sub(r"https?://\S+", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        return clean_str(s, max_len)

    buckets = defaultdict(list)
    seen = set()

    for line in raw_bytes.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue

        lic = str(rec.get("licence_reutilisation_1") or "")
        if "Librement réutilisable" not in lic:
            continue

        gp = rec.get("geo_point") or {}
        if not isinstance(gp, dict):
            continue
        try:
            lat = round(float(gp.get("lat")), 6)
            lng = round(float(gp.get("lon")), 6)
        except Exception:
            continue
        if (abs(lat) < 0.01 and abs(lng) < 0.01) or not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            continue

        pf = rec.get("photo_ftp") or {}
        if not isinstance(pf, dict):
            continue
        img_id = str(pf.get("id") or "").strip()
        if not img_id and pf.get("url"):
            img_id = str(pf.get("url")).rstrip("/").rsplit("/", 1)[-1]
        if not re.fullmatch(r"[a-f0-9]{16,64}", img_id):
            continue

        pid = tidy(rec.get("identifiant_fakir"), 32) or img_id[:16]
        if pid in seen:
            continue
        seen.add(pid)

        try:
            w = int(pf.get("width") or 800)
            h = int(pf.get("height") or 600)
        except Exception:
            w, h = 800, 600
        if w <= 0 or h <= 0:
            w, h = 800, 600

        rev = tidy(rec.get("legende_revisee"), 160)
        orig = tidy(rec.get("legende_originale_titre"), 160)
        lieu_str = tidy(rec.get("lieu"), 100)
        ville = tidy(rec.get("ville"), 50)
        pays = tidy(rec.get("pays"), 40)

        title = rev or orig or lieu_str or ville or pays or f"Archives de la Planète {pid}"

        date_raw = tidy(rec.get("date_de_prise_de_vue"), 32)
        yr = None
        year_label = ""
        m_compact = re.match(r"^(19[0-3]\d)(\d{2})(\d{2})$", date_raw)
        if m_compact:
            y_s, m_s, d_s = m_compact.groups()
            yr = int(y_s)
            year_label = f"{y_s}-{m_s}-{d_s}"
        else:
            m_yr = re.search(r"\b(19[0-4]\d)\b", date_raw)
            if m_yr:
                cand_yr = int(m_yr.group(1))
                if 1900 <= cand_yr <= 1945:
                    yr = cand_yr
                    year_label = date_raw
        if yr is None:
            mission_str = tidy(rec.get("mission_serie"), 80)
            m_mis = re.search(r"\b(19[0-3]\d)\b", mission_str)
            if m_mis:
                yr = int(m_mis.group(1))
                year_label = f"c. {yr}"
            elif not date_raw or re.fullmatch(r"[\d\s\-/?.]+", date_raw) or re.match(r"^sans date", date_raw, re.I) or re.search(r"\b20\d{2,6}\b", date_raw):
                year_label = "1909–1931"
            else:
                year_label = date_raw

        if ville and pays:
            loc_label = f"{ville}, {pays}"
        elif lieu_str:
            loc_label = lieu_str
        else:
            loc_label = pays or "Archives de la Planète"

        op_raw = rec.get("operateur")
        if isinstance(op_raw, list):
            op_str = ", ".join(tidy(x, 40) for x in op_raw if x)
        else:
            op_str = tidy(op_raw, 50)
        tech = tidy(rec.get("procede_technique"), 40)
        inv = tidy(rec.get("numero_d_inventaire"), 24)
        lic_short = "CC0 Public Domain" if "CC-00" in lic else "CC-BY 4.0"

        note_parts = [loc_label]
        for extra in (op_str, tech, inv, lic_short):
            if extra and extra not in note_parts:
                note_parts.append(extra)
        notes = clean_str(" · ".join(note_parts), 160)

        buckets[(lat, lng)].append([pid, title, year_label, yr, notes, w, h, img_id])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "albertkahn",
        "title": "Archives de la Planète — Musée Albert-Kahn",
        "shortTitle": "Archives de la Planète (Albert-Kahn)",
        "badge": "AKM",
        "city": "Boulogne-Billancourt & 50+ Countries Worldwide",
        "sourceUrl": "https://opendata.hauts-de-seine.fr/explore/dataset/archives-de-la-planete/information/",
        "publisher": "Musée départemental Albert-Kahn — Département des Hauts-de-Seine (CC0 / CC-BY 4.0)",
        "rights": (
            "Color Autochromes and historical photographs (1909–1937) from the Archives de la Planète, "
            "Musée départemental Albert-Kahn (Département des Hauts-de-Seine). Records included are published "
            "under CC0 Public Domain or CC-BY 4.0."
        ),
        "center": [36.0, 18.0],
        "zoom": 3,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_catalog, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{base_api}/files/{{v}}",
                "preview": f"{base_api}/files/{{v}}",
                "full": f"{base_api}/files/{{v}}",
                "page": "https://opendata.hauts-de-seine.fr/explore/dataset/archives-de-la-planete/table/?q={id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 22. Port Adelaide Enfield Local History Photo Collection (South Australia)
# ---------------------------------------------------------------------------
def build_portadelaide(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[22/23] Building Port Adelaide Enfield Historical Photos (South Australia)...")
    import io
    import zipfile

    zip_url = (
        "https://data.sa.gov.au/data/dataset/18cd3523-a1fc-4b21-b4a8-0f3f3e267a6c/"
        "resource/b383f560-3361-4967-af31-5c83338a39a8/download/paehistoricalphotos.zip"
    )
    zip_bytes = fetch_bytes(
        zip_url,
        raw_cache / "paehistoricalphotos.zip" if raw_cache else None,
        timeout=90,
    )

    known_suburbs = (
        "Semaphore South", "Semaphore Park", "Port Adelaide", "Mansfield Park",
        "Hampstead Gardens", "Windsor Gardens", "Woodville Gardens", "Ferryden Park",
        "Walkley Heights", "Regency Park", "North Haven", "Outer Harbor",
        "Croydon Park", "Dudley Park", "Largs North", "Largs Bay", "Blair Athol",
        "Holden Hill", "Gepps Cross", "Angle Park", "Devon Park", "Dry Creek",
        "Sefton Park", "Valley View", "Birkenhead", "Alberton", "Enfield",
        "Ethelton", "Glanville", "Rosewater", "Peterhead", "Queenstown", "Kilburn",
        "Klemzig", "Northfield", "Northgate", "Osborne", "Wingfield", "Taperoo",
        "Clearview", "Broadview", "Dernancourt", "Greenacres", "Hillcrest",
        "Lightsview", "Manningham", "Oakden", "Exeter", "Gillman",
    )

    def tidy(val, max_len: int = 0) -> str:
        if val is None:
            return ""
        s = re.sub(r"<[^>]+>", " ", str(val))
        s = re.sub(r"https?://\S+", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        return clean_str(s, max_len)

    def extract_orig_date(desc: str, title: str, upload_y) -> tuple[str, int | None]:
        m_orig = re.search(r"Date of [Oo]riginal\s*[:\-]\s*([^<\n.;]+)", desc)
        if m_orig:
            cand = tidy(m_orig.group(1), 32)
            m_yr = re.search(r"\b(18[3-9]\d|19\d\d)\b", cand)
            if m_yr:
                return cand, int(m_yr.group(1))
        try:
            y_int = int(upload_y)
            if 1830 <= y_int <= 1999:
                return str(y_int), y_int
        except Exception:
            pass
        for txt in (desc, title):
            m_yr = re.search(r"\b(18[3-9]\d|19\d\d)\b", txt)
            if m_yr:
                return m_yr.group(1), int(m_yr.group(1))
        return "Undated", None

    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    merged = {}
    topics = defaultdict(list)

    for fname in sorted(zf.namelist()):
        if not fname.endswith(".geojson"):
            continue
        stem = Path(fname).stem.replace("_-_", " — ").replace("_", " ").strip()
        try:
            gj = json.loads(zf.read(fname).decode("utf-8", errors="replace"))
        except Exception:
            continue
        for feat in gj.get("features") or []:
            pid = str(feat.get("id") or "").strip()
            props = feat.get("properties") or {}
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") if isinstance(geom, dict) else None
            sv = str(props.get("sv") or "").strip()
            sec = str(props.get("s") or "").strip()
            if not (pid and sv and sec and isinstance(coords, list) and len(coords) >= 2):
                continue
            if stem not in ("All Photos", "1880 to 1899") and stem not in topics[pid]:
                topics[pid].append(stem)
            if pid not in merged:
                merged[pid] = (coords[1], coords[0], props)

    buckets = defaultdict(list)
    for pid, (raw_lat, raw_lng, props) in merged.items():
        try:
            lat = round(float(raw_lat), 6)
            lng = round(float(raw_lng), 6)
        except Exception:
            continue
        if not (-35.5 <= lat <= -34.0 and 138.0 <= lng <= 139.2):
            continue

        title = tidy(props.get("t"), 180) or f"Port Adelaide Enfield Photo {pid}"
        desc = tidy(props.get("d"), 240)
        year_label, yr = extract_orig_date(desc, title, props.get("y"))

        combined_text = f"{title} {desc} {' '.join(topics.get(pid, []))}"
        suburb = ""
        for sub in known_suburbs:
            if re.search(rf"\b{re.escape(sub)}\b", combined_text, re.I):
                suburb = sub
                break
        if suburb and suburb != "Port Adelaide":
            loc_str = f"{suburb}, Port Adelaide Enfield, SA"
        else:
            loc_str = "Port Adelaide, SA"

        note_parts = [loc_str]
        tag_list = [t for t in topics.get(pid, [])[:2] if t.lower() != suburb.lower()]
        if tag_list:
            note_parts.append(", ".join(tag_list))
        clean_desc = re.sub(
            r"Date of [Oo]riginal\s*:\s*(?:Unknown|nd|n\.d\.|no date)\.?", "", desc, flags=re.I
        ).strip(" .·")
        if clean_desc and clean_desc.lower() != title.lower():
            note_parts.append(clean_desc)
        note_parts.append("CC-BY 4.0")
        notes = clean_str(" · ".join(note_parts), 240)

        img_key = f"{props['sv']}/{pid}_{props['s']}"
        buckets[(lat, lng)].append([pid, title, year_label, yr, notes, 640, 480, img_key])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "portadelaide",
        "title": "Port Adelaide Enfield Local History Photo Collection",
        "shortTitle": "Port Adelaide Enfield (South Australia)",
        "badge": "ADL",
        "city": "Port Adelaide & Enfield, South Australia",
        "sourceUrl": "https://data.sa.gov.au/data/dataset/historical-photos-of-the-city-of-port-adelaide-enfield",
        "publisher": "City of Port Adelaide Enfield Local History Collection (via Data.SA, CC-BY 4.0)",
        "rights": (
            "Geolocated historical photographs from the City of Port Adelaide Enfield Local History Collection "
            "published under Creative Commons Attribution 4.0 (CC-BY 4.0) via Data.SA and Flickr."
        ),
        "center": [-34.8436, 138.5066],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(merged), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://live.staticflickr.com/{v}.jpg",
                "preview": "https://live.staticflickr.com/{v}_z.jpg",
                "full": "https://live.staticflickr.com/{v}_z.jpg",
                "page": "https://www.flickr.com/photos/paelocalhistory/{id}/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 23. University of Idaho Library Digital Collections — Archival Idaho Photos
# ---------------------------------------------------------------------------
def build_archivalidaho(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[23/23] Building University of Idaho Archival Photographs...")
    query_base = (
        "https://services.arcgis.com/WLhB60Nqwp4NnHz3/arcgis/rest/services/"
        "Enriched_CB_test_archival_idaho/FeatureServer/0/query"
    )
    out_fields = (
        "OBJECTID,title,creator,date,description,subject,location,latitude,"
        "longitude,publisher,format_original,format,standardized_rights,object_id"
    )

    feats = []
    cache_path = raw_cache / "archivalidaho_raw.json" if raw_cache else None
    if cache_path and cache_path.exists():
        feats = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        offset = 0
        while True:
            u = f"{query_base}?" + urllib.parse.urlencode(
                {
                    "where": "1=1",
                    "outFields": out_fields,
                    "resultOffset": offset,
                    "resultRecordCount": 1000,
                    "f": "json",
                }
            )
            page = json.loads(fetch_bytes(u, timeout=60).decode("utf-8"))
            batch = page.get("features") or []
            if not batch:
                break
            feats.extend(batch)
            if not page.get("exceededTransferLimit"):
                break
            offset += len(batch)
        if cache_path:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(feats), encoding="utf-8")

    def tidy(val, max_len: int = 0) -> str:
        if val is None:
            return ""
        s = re.sub(r"<[^>]+>", " ", str(val))
        s = re.sub(r"https?://\S+", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        return clean_str(s, max_len)

    buckets = defaultdict(list)
    seen = set()

    for feat in feats:
        a = feat.get("attributes") or {}
        oid = tidy(a.get("object_id"), 48)
        if not oid or oid in seen:
            continue
        fmt = str(a.get("format") or "").lower()
        if fmt and "image" not in fmt:
            continue
        rights_url = str(a.get("standardized_rights") or "").lower()
        if rights_url and not any(
            k in rights_url for k in ("publicdomain", "creativecommons.org/licenses/by")
        ):
            continue

        try:
            lat = round(float(a.get("latitude")), 6)
            lng = round(float(a.get("longitude")), 6)
        except Exception:
            continue
        if not (41.0 <= lat <= 49.5 and -118.0 <= lng <= -110.5):
            continue

        seen.add(oid)
        title = tidy(a.get("title"), 180) or f"Archival Idaho {oid}"
        date_str = tidy(a.get("date"), 32)
        yr = extract_year(date_str)
        if yr is not None and yr >= 2000:
            yr = None
        year_label = date_str or "Undated"

        loc_parts = [
            tidy(p, 40)
            for p in str(a.get("location") or "").split(";")
            if p.strip() and p.strip().lower() not in ("united states", "u.s.", "usa")
        ]
        loc_name = tidy(", ".join(loc_parts), 80)
        if loc_name:
            if not re.search(r"\b(ID|Idaho|OR|Oregon|WA|Washington|MT|Montana|WY|Wyoming|UT|Utah|NV|Nevada)\b", loc_name):
                loc_str = f"{loc_name}, ID"
            else:
                loc_str = loc_name
        else:
            loc_str = "Idaho"

        creator = tidy(a.get("creator"), 60)
        publisher = tidy(a.get("publisher"), 60)
        orig_fmt = tidy(a.get("format_original"), 40)
        desc = tidy(a.get("description"), 160)
        subj = ", ".join(
            tidy(x, 30) for x in str(a.get("subject") or "").split(";") if x.strip()
        )
        subj = tidy(subj, 90)

        note_parts = [loc_str]
        for extra in (creator, publisher, orig_fmt, desc if desc.lower() != title.lower() else "", subj, "Public Domain"):
            if extra and extra not in note_parts:
                note_parts.append(extra)
        notes = clean_str(" · ".join(note_parts), 240)

        buckets[(lat, lng)].append([oid, title, year_label, yr, notes, 800, 600, oid])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "archivalidaho",
        "title": "University of Idaho Library — Archival Idaho Photographs",
        "shortTitle": "Archival Idaho (U of Idaho Library)",
        "badge": "ID",
        "city": "Idaho & U.S. Forest Service Pacific Northwest",
        "sourceUrl": "https://www.lib.uidaho.edu/digital/archivalidaho/",
        "publisher": "University of Idaho Library Special Collections & Archives (Public Domain Mark 1.0)",
        "rights": (
            "Geolocated historical photographs of Idaho towns, timberland, mining, and U.S. Forest Service "
            "stations (1870s–1990s) digitized by University of Idaho Library Digital Collections under Public Domain Mark 1.0."
        ),
        "center": [45.4, -114.8],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(feats), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://objects.lib.uidaho.edu/archivalidaho/thumbs/{v}_th.jpg",
                "preview": "https://objects.lib.uidaho.edu/archivalidaho/small/{v}_sm.jpg",
                "full": "https://objects.lib.uidaho.edu/archivalidaho/{v}.jpg",
                "page": "https://www.lib.uidaho.edu/digital/archivalidaho/items/{v}.html",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)




# ---------------------------------------------------------------------------
# Helper for Turn 6 APIs + Coordinate Transforms
# ---------------------------------------------------------------------------
def _fetch_json_app(
    url: str,
    *,
    headers: dict | None = None,
    data: bytes | None = None,
    timeout: int = 30,
    retries: int = 4,
):
    hdr = {"User-Agent": APP_USER_AGENT, "Accept": "application/json"}
    if headers:
        hdr.update(headers)
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=hdr)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            last_err = exc
            time.sleep(0.8 * (2**attempt))
    raise RuntimeError(f"Failed JSON request {url}: {last_err}")


def _strip_html(val) -> str:
    if not val:
        return ""
    s = html_lib.unescape(str(val))
    s = re.sub(r"<[^>]+>", " ", s)
    return clean_str(s)


def _sweref99_1800_to_wgs84(northing: float, easting: float) -> tuple[float, float]:
    """Exact Gauss-Krüger inverse projection from SWEREF 99 18 00 (EPSG:3011) to WGS84 (lat, lng)."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = f * (2.0 - f)
    n = f / (2.0 - f)
    a_roof = a / (1.0 + n) * (1.0 + n * n / 4.0 + (n**4) / 64.0)
    delta1 = n / 2.0 - 2.0 * n * n / 3.0 + 37.0 * (n**3) / 96.0 - (n**4) / 360.0
    delta2 = n * n / 48.0 + (n**3) / 15.0 - 437.0 * (n**4) / 1440.0
    delta3 = 17.0 * (n**3) / 480.0 - 37.0 * (n**4) / 840.0
    delta4 = 4397.0 * (n**4) / 161280.0
    a_star = e2 + e2**2 + e2**3 + e2**4
    b_star = -(7.0 * e2**2 + 17.0 * e2**3 + 30.0 * e2**4) / 6.0
    c_star = (224.0 * e2**3 + 889.0 * e2**4) / 120.0
    d_star = -(4279.0 * e2**4) / 1260.0

    xi = northing / a_roof
    eta = (easting - 150000.0) / a_roof
    xi_p = (
        xi
        - delta1 * math.sin(2.0 * xi) * math.cosh(2.0 * eta)
        - delta2 * math.sin(4.0 * xi) * math.cosh(4.0 * eta)
        - delta3 * math.sin(6.0 * xi) * math.cosh(6.0 * eta)
        - delta4 * math.sin(8.0 * xi) * math.cosh(8.0 * eta)
    )
    eta_p = (
        eta
        - delta1 * math.cos(2.0 * xi) * math.sinh(2.0 * eta)
        - delta2 * math.cos(4.0 * xi) * math.sinh(4.0 * eta)
        - delta3 * math.cos(6.0 * xi) * math.sinh(6.0 * eta)
        - delta4 * math.cos(8.0 * xi) * math.sinh(8.0 * eta)
    )
    phi_star = math.asin(math.sin(xi_p) / math.cosh(eta_p))
    d_lam = math.atan(math.sinh(eta_p) / math.cos(xi_p))
    lon = 18.0 + math.degrees(d_lam)
    lat = math.degrees(
        phi_star
        + math.sin(phi_star)
        * math.cos(phi_star)
        * (
            a_star
            + b_star * (math.sin(phi_star) ** 2)
            + c_star * (math.sin(phi_star) ** 4)
            + d_star * (math.sin(phi_star) ** 6)
        )
    )
    return round(lat, 6), round(lon, 6)


# ---------------------------------------------------------------------------
# 21. Digital Commonwealth (Boston Public Library & Massachusetts Archives)
# ---------------------------------------------------------------------------
DIGITALCOMMONWEALTH_COLLECTIONS = [
    ("Needham Historical House Collection", "Needham Historical Houses"),
    ("Samuel Chamberlain Photograph Negatives Collection, 1928-1971, undated", "Samuel Chamberlain Negatives"),
    ("Boston Pictorial Archive", "Boston Pictorial Archive"),
    ("Stereograph Collection", "BPL Stereograph Collection"),
    ("Leon Abdalian Collection", "Leon Abdalian Collection"),
]


def _dc_parse_best_geo(attrs: dict) -> tuple[float | None, float | None, str]:
    """Select the highest-precision WGS84 point and matching placename from Digital Commonwealth attributes."""
    best_lat = None
    best_lng = None
    best_prec = -1
    best_place = ""

    # Prefer subject_geojson_facet_ssim because each Feature pairs exact coordinates with placename
    for raw_gj in attrs.get("subject_geojson_facet_ssim") or []:
        try:
            feat = json.loads(raw_gj) if isinstance(raw_gj, str) else raw_gj
            geom = feat.get("geometry") or {}
            if geom.get("type") != "Point":
                continue
            coords = geom.get("coordinates") or []
            if len(coords) < 2:
                continue
            lng_f = float(coords[0])
            lat_f = float(coords[1])
            if not (-85.0 <= lat_f <= 85.0 and -180.0 <= lng_f <= 180.0):
                continue
            if abs(lat_f) < 0.01 and abs(lng_f) < 0.01:
                continue
            prec = len(str(coords[0]).split(".")[-1]) + len(str(coords[1]).split(".")[-1])
            place = clean_str((feat.get("properties") or {}).get("placename"), max_len=85)
            # Street/house coords have 6+ decimals; deprioritize coarse 4-decimal town centroids
            if prec > best_prec or (prec == best_prec and len(place) > len(best_place)):
                best_prec = prec
                best_lat = round(lat_f, 6)
                best_lng = round(lng_f, 6)
                best_place = place
        except Exception:
            continue

    # Also check subject_coordinates_geospatial in case an even higher-precision point is listed
    for raw_c in attrs.get("subject_coordinates_geospatial") or []:
        parts = str(raw_c).split(",")
        if len(parts) != 2:
            continue
        try:
            lat_f = float(parts[0].strip())
            lng_f = float(parts[1].strip())
        except Exception:
            continue
        if not (-85.0 <= lat_f <= 85.0 and -180.0 <= lng_f <= 180.0):
            continue
        if abs(lat_f) < 0.01 and abs(lng_f) < 0.01:
            continue
        prec = len(parts[0].strip().split(".")[-1]) + len(parts[1].strip().split(".")[-1])
        if prec > best_prec:
            best_prec = prec
            best_lat = round(lat_f, 6)
            best_lng = round(lng_f, 6)

    return best_lat, best_lng, best_place


def build_digitalcommonwealth(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[21/25] Building Digital Commonwealth (Boston Public Library & Massachusetts Archives) ...")
    cache_file = raw_cache / "digitalcommonwealth_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        records = []

        def fetch_dc_page(col_name: str, page_num: int):
            qs = urllib.parse.urlencode(
                [
                    ("f[genre_basic_ssim][]", "Photographs"),
                    ("f[reuse_allowed_ssi][]", "no restrictions"),
                    ("f[collection_name_ssim][]", col_name),
                    ("q", "subject_coordinates_geospatial:*"),
                    ("per_page", "100"),
                    ("page", str(page_num)),
                ]
            )
            return _fetch_json_app(f"{DIGITALCOMMONWEALTH_SEARCH_URL}?{qs}", timeout=30)

        for col_name, short_col in DIGITALCOMMONWEALTH_COLLECTIONS:
            first = fetch_dc_page(col_name, 1)
            pages_info = (first.get("meta") or {}).get("pages") or {}
            total_pages = min(int(pages_info.get("total_pages") or 1), 150)
            total_count = int(pages_info.get("total_count") or 0)
            print(f"  DC '{short_col}': {total_count:,} records across {total_pages} pages")

            def _slim_dc(item: dict) -> dict | None:
                a = item.get("attributes") or {}
                eid = str(a.get("exemplary_image_ssi") or "").strip()
                if not eid:
                    return None
                lat, lng, place = _dc_parse_best_geo(a)
                if lat is None or lng is None:
                    return None
                return {
                    "id": str(item.get("id") or "").strip(),
                    "eid": eid,
                    "t": clean_str(a.get("title_info_primary_tsi"), max_len=160),
                    "d": (a.get("date_tsim") or [None])[0],
                    "y": (a.get("date_facet_yearly_itim") or [None])[0],
                    "cr": (a.get("name_tsim") or [None])[0],
                    "inst": clean_str(a.get("institution_name_ssi"), max_len=65),
                    "col": short_col,
                    "pl": place,
                    "lat": lat,
                    "lng": lng,
                }

            for it in first.get("data") or []:
                s = _slim_dc(it)
                if s:
                    records.append(s)

            if total_pages > 1:
                with ThreadPoolExecutor(max_workers=6) as pool:
                    futs = {pool.submit(fetch_dc_page, col_name, p): p for p in range(2, total_pages + 1)}
                    for fut in as_completed(futs):
                        try:
                            d = fut.result()
                            for it in d.get("data") or []:
                                s = _slim_dc(it)
                                if s:
                                    records.append(s)
                        except Exception as exc:
                            print(f"    DC page {futs[fut]} warning: {exc}")

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = r.get("id") or ""
        eid = r.get("eid") or ""
        if not pid or not eid or pid in seen:
            continue
        seen.add(pid)
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None:
            continue

        year = extract_year(r.get("y")) or extract_year(r.get("d")) or extract_year_from_title(r.get("t") or "")
        if year and year > 2005:
            continue
        year_label = clean_str(r.get("d"), max_len=24) or (str(year) if year else "Undated")
        title = clean_str(r.get("t"), max_len=155) or f"Digital Commonwealth #{pid}"
        place = clean_str(r.get("pl"), max_len=80) or "Massachusetts, USA"
        col = clean_str(r.get("col"), max_len=55)
        inst = clean_str(r.get("inst"), max_len=60)
        creator = clean_str(r.get("cr"), max_len=65)

        notes_parts = [place]
        if col:
            notes_parts.append(col)
        if inst and inst.lower() not in col.lower():
            notes_parts.append(inst)
        if creator and creator.lower() not in (inst or "").lower():
            notes_parts.append(creator)
        notes = clean_str(" · ".join(notes_parts), max_len=180)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 800, 600, eid, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "digitalcommonwealth",
        "title": "Digital Commonwealth — Boston Public Library & Massachusetts Archives",
        "shortTitle": "Digital Commonwealth (Boston & MA)",
        "badge": "BOS",
        "city": "Boston & Massachusetts, USA",
        "sourceUrl": "https://www.digitalcommonwealth.org/",
        "publisher": "Boston Public Library, Peabody Essex Museum, Needham Free Public Library & Digital Commonwealth",
        "rights": (
            "Geolocated historical photographs marked 'No known restrictions on use' (Public Domain / open access) "
            "from Digital Commonwealth member institutions, served via Boston Public Library IIIF."
        ),
        "center": [42.3555, -71.0655],
        "zoom": 11,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://iiif.digitalcommonwealth.org/iiif/2/{v}/full/,400/0/default.jpg",
                "preview": "https://iiif.digitalcommonwealth.org/iiif/2/{v}/full/,800/0/default.jpg",
                "full": "https://iiif.digitalcommonwealth.org/iiif/2/{v}/full/,1400/0/default.jpg",
                "page": "https://www.digitalcommonwealth.org/search/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 22. Ajapaik (Estonia, Finland & Baltics Crowdsourced Rephotography)
# ---------------------------------------------------------------------------
AJAPAIK_SEEDS = [
    # (label, lat, lon, range_m, dlat, dlon, max_photos)
    ("Tallinn, Estonia", 59.4370, 24.7536, 18000, 0.16, 0.30, 6000),
    ("Tartu, Estonia", 58.3780, 26.7290, 20000, 0.18, 0.32, 4000),
    ("Pärnu, Estonia", 58.3859, 24.4971, 20000, 0.18, 0.32, 2500),
    ("Narva, Estonia", 59.3772, 28.1903, 20000, 0.18, 0.32, 2500),
    ("Viljandi, Estonia", 58.3639, 25.5900, 25000, 0.22, 0.38, 1500),
    ("Haapsalu, Estonia", 58.9431, 23.5414, 25000, 0.22, 0.38, 1500),
    ("Kuressaare, Estonia", 58.2528, 22.4856, 35000, 0.32, 0.55, 1500),
    ("Rakvere, Estonia", 59.3464, 26.3558, 25000, 0.22, 0.38, 1500),
    ("Võru & Valga, Estonia", 57.8440, 26.9930, 35000, 0.32, 0.55, 1000),
    ("Helsinki, Finland", 60.1699, 24.9384, 20000, 0.18, 0.32, 5000),
    ("Turku, Finland", 60.4518, 22.2666, 20000, 0.18, 0.32, 2500),
    ("Tampere, Finland", 61.4978, 23.7610, 25000, 0.22, 0.38, 1000),
    ("Viipuri / Vyborg", 60.7105, 28.7495, 20000, 0.18, 0.32, 1500),
    ("Riga, Latvia", 56.9496, 24.1052, 20000, 0.18, 0.32, 2000),
    ("Vilnius, Lithuania", 54.6872, 25.2797, 20000, 0.18, 0.32, 1500),
    ("Kaunas, Lithuania", 54.8985, 23.9036, 20000, 0.18, 0.32, 1000),
]


def build_ajapaik(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[22/25] Building Ajapaik (Estonia, Finland & Baltics Historical Rephotography) ...")
    cache_file = raw_cache / "ajapaik_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        records = []

        def fetch_seed(seed):
            label, slat, slon, rng, dlat, dlon, cap = seed
            got = []
            start = 0
            page_sz = 1000
            while len(got) < cap:
                u = (
                    f"{AJAPAIK_NEAREST_URL}?latitude={slat}&longitude={slon}"
                    f"&range={rng}&limit={page_sz}&start={start}"
                )
                d = _fetch_json_app(u, timeout=30)
                batch = d.get("photos") or []
                if not batch:
                    break
                in_box = 0
                for p in batch:
                    la = p.get("latitude")
                    lo = p.get("longitude")
                    if la is None or lo is None:
                        continue
                    if abs(la - slat) <= dlat and abs(lo - slon) <= dlon:
                        in_box += 1
                        src = p.get("source") or {}
                        got.append(
                            {
                                "id": p.get("id"),
                                "t": clean_str(p.get("title"), max_len=155),
                                "d": clean_str(p.get("date"), max_len=28),
                                "au": clean_str(p.get("author"), max_len=65),
                                "sn": clean_str(src.get("name"), max_len=75),
                                "lat": round(float(la), 6),
                                "lng": round(float(lo), 6),
                                "w": int(p.get("width") or 800),
                                "h": int(p.get("height") or 600),
                                "reg": label,
                            }
                        )
                        if len(got) >= cap:
                            break
                start += len(batch)
                # Since results are sorted by distance from (slat, slon), stop once a full batch falls outside bbox
                if in_box == 0 or len(batch) < page_sz:
                    break
            print(f"  Ajapaik {label:22s}: {len(got):5,} photos")
            return got

        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(fetch_seed, seed) for seed in AJAPAIK_SEEDS]
            for fut in as_completed(futs):
                records.extend(fut.result())

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("id") or "").strip()
        if not pid or pid in seen:
            continue
        seen.add(pid)
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue

        title = clean_str(r.get("t"), max_len=150) or f"Ajapaik #{pid}"
        raw_d = clean_str(r.get("d"), max_len=28)
        m_rng = re.match(r"^\[\s*(\d{4})\s*,\s*(\d{4})\s*\]$", raw_d)
        if m_rng:
            raw_d = f"{m_rng.group(1)}–{m_rng.group(2)}" if m_rng.group(1) != m_rng.group(2) else m_rng.group(1)
        year = extract_year(raw_d) or extract_year_from_title(title)
        if year and year > 2005:
            continue
        year_label = raw_d if (raw_d and raw_d not in ("?", "-", "[]")) else (str(year) if year else "Undated")

        notes_parts = [r.get("reg") or "Baltics & Finland"]
        if r.get("sn"):
            notes_parts.append(r["sn"])
        if r.get("au"):
            notes_parts.append(r["au"])
        notes = clean_str(" · ".join(notes_parts), max_len=180)
        w = int(r.get("w") or 800)
        h = int(r.get("h") or 600)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, w, h, None, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "ajapaik",
        "title": "Ajapaik — Estonia, Finland & Baltics Historical Rephotography",
        "shortTitle": "Ajapaik (Estonia, Finland & Baltics)",
        "badge": "EE",
        "city": "Estonia, Finland & Baltics",
        "sourceUrl": "https://ajapaik.ee/",
        "publisher": "Ajapaik.ee & Partner Museums (Estonian Museums MuIS, National Archives Fotis, Helsinki City Museum)",
        "rights": (
            "Crowdsourced volunteer-geolocated historical photographs from Estonian, Finnish, Latvian & Lithuanian "
            "public museums and archives shared via the open Ajapaik platform."
        ),
        "center": [59.437, 24.7536],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://ajapaik.ee/photo-thumb/{id}/400/",
                "preview": "https://ajapaik.ee/photo-thumb/{id}/800/",
                "full": "https://ajapaik.ee/photo-thumb/{id}/1600/",
                "page": "https://ajapaik.ee/photo/{id}/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 23. Know Your Place — Bristol Historic Archives (United Kingdom)
# ---------------------------------------------------------------------------
KYPBRISTOL_LAYERS = [
    (20, "Vaughan Postcards"),
    (11, "Hartley Photographs"),
    (16, "Public Relations Photographs"),
    (19, "Trelawny-Ross Photographs"),
    (18, "Town Planning Photographs"),
    (12, "Housing Department Photographs"),
    (24, "Lewis Collection Photographs"),
    (15, "Port of Bristol Photographs"),
    (17, "Tarring Collection"),
    (13, "Bristol Library Collections"),
    (9, "British Library Collection"),
    (8, "Bristol Municipal Charities"),
    (7, "Bristol From Above"),
    (52, "Facey Photographs"),
    (6, "Braikenridge Drawings"),
    (14, "Loxton Ink Drawings"),
    (43, "Community Layer"),
]
KYPBRISTOL_ATT_PREFIX = (
    "https://utility.arcgis.com/usrsvcs/servers/4333a8e65abc4468a15494c84992b49e/"
    "rest/services/ext/kyp_new_contributions_bristol/FeatureServer/0/"
)
_BAD_IMG_EXT_RE = re.compile(r"\.(pdf|mp3|mp4|wav|m4a|mov|avi|doc|docx|xls|xlsx|zip|htm|html|txt)$", re.I)


def build_kypbristol(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[23/25] Building Know Your Place — Bristol Historic Archives (UK) ...")
    cache_file = raw_cache / "kypbristol_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        records = []

        def fetch_layer(lid: int, lname: str):
            out = []
            offset = 0
            page_sz = 1000
            while True:
                qs = urllib.parse.urlencode(
                    {
                        "where": "PICTURE LIKE 'http%'",
                        "outFields": "*",
                        "outSR": "4326",
                        "resultOffset": str(offset),
                        "resultRecordCount": str(page_sz),
                        "f": "json",
                    }
                )
                d = _fetch_json_app(f"{KYPBRISTOL_MAPSERVER_URL}/{lid}/query?{qs}", timeout=35, retries=4)
                feats = d.get("features") or []
                if not feats:
                    break
                for f in feats:
                    g = f.get("geometry") or {}
                    a = f.get("attributes") or {}
                    x = g.get("x")
                    y = g.get("y")
                    pic = str(a.get("PICTURE") or "").strip()
                    if x is None or y is None or not pic:
                        continue
                    out.append(
                        {
                            "lid": lid,
                            "ln": lname,
                            "oid": a.get("OBJECTID"),
                            "ref": clean_str(a.get("HC_REF") or a.get("ORIG_REF"), max_len=40),
                            "t": clean_str(a.get("TITLE") or a.get("ORIG_TITLE"), max_len=160),
                            "desc": clean_str(a.get("DESCRIPTION") or a.get("ORIG_DESC"), max_len=200),
                            "au": clean_str(a.get("ASSET_AUTHOR") or a.get("SUBMITTER_ORG"), max_len=70),
                            "dt": clean_str(a.get("ASSET_DATE"), max_len=32),
                            "pic": pic,
                            "lat": round(float(y), 6),
                            "lng": round(float(x), 6),
                        }
                    )
                offset += len(feats)
                if not d.get("exceededTransferLimit") and len(feats) < page_sz:
                    break
            print(f"  KYP Bristol L{lid:2d} ({lname:28s}): {len(out):5,} records")
            return out

        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(fetch_layer, lid, lname) for lid, lname in KYPBRISTOL_LAYERS]
            for fut in as_completed(futs):
                records.extend(fut.result())

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen_pics = set()
    seen_ids = set()

    for r in records:
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None:
            continue
        if not (51.30 <= lat <= 51.62 and -2.85 <= lng <= -2.35):
            continue

        pic = str(r.get("pic") or "").strip()
        if not pic.lower().startswith("http"):
            continue
        if pic.lower().startswith("http://"):
            pic = "https://" + pic[7:]
        # Percent-encode spaces cleanly while preserving existing %20
        pic_enc = urllib.parse.quote(urllib.parse.unquote(pic), safe=":/?#[]@!$&'()*+,;=-._~")
        if _BAD_IMG_EXT_RE.search(pic_enc.split("?")[0]):
            continue
        if pic_enc in seen_pics:
            continue
        seen_pics.add(pic_enc)

        # Map URL to compact ruleKey + imgKey
        if pic_enc.startswith("https://maps.bristol.gov.uk/her_pc/"):
            rule_key = None
            img_key = pic_enc[len("https://maps.bristol.gov.uk/her_pc/") :]
        elif pic_enc.startswith(KYPBRISTOL_ATT_PREFIX):
            rule_key = "att"
            img_key = pic_enc[len(KYPBRISTOL_ATT_PREFIX) :]
        elif pic_enc.startswith("https://maps.bristol.gov.uk/"):
            rule_key = "bristol"
            img_key = pic_enc[len("https://maps.bristol.gov.uk/") :]
        elif pic_enc.startswith("https://"):
            rule_key = "https"
            img_key = pic_enc[len("https://") :]
        else:
            continue

        raw_t = _strip_html(r.get("t"))
        desc = _strip_html(r.get("desc"))
        if raw_t:
            title = clean_str(raw_t, max_len=150)
        elif desc:
            first_sent = re.split(r"(?<=[.!?])\s+|\n", desc, maxsplit=1)[0].strip()
            title = clean_str(first_sent or desc, max_len=125)
        else:
            title = f"Bristol Archive #{r.get('oid')}"
        raw_dt = clean_str(r.get("dt"), max_len=24)
        if raw_dt.lower() in ("?", "??", "unknown", "undated", "n/a", "none", "-", "not known"):
            raw_dt = ""
        year = extract_year(raw_dt) or extract_year_from_title(title) or extract_year(desc)
        if year and year > 2005:
            continue
        year_label = raw_dt or (str(year) if year else "Historic")

        pid = clean_str(r.get("ref"), max_len=36) or f"kyp{r.get('lid')}_{r.get('oid')}"
        if pid in seen_ids:
            pid = f"{pid}_{r.get('lid')}_{r.get('oid')}"
        if pid in seen_ids:
            continue
        seen_ids.add(pid)

        notes_parts = ["Bristol, UK", r.get("ln") or "Know Your Place"]
        au = _strip_html(r.get("au"))
        if au and not au.isdigit():
            notes_parts.append(clean_str(au, max_len=65))
        desc_short = clean_str(desc, max_len=115)
        if desc_short and desc_short.lower() != title.lower() and not desc_short.lower().startswith(title.rstrip("…").lower()):
            notes_parts.append(desc_short)
        notes = clean_str(" · ".join(notes_parts), max_len=185)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1000, 750, img_key, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "kypbristol",
        "title": "Know Your Place — Bristol Historic Archives",
        "shortTitle": "Know Your Place (Bristol, UK)",
        "badge": "BRS",
        "city": "Bristol, United Kingdom",
        "sourceUrl": "https://maps.bristol.gov.uk/kyp/",
        "publisher": "Bristol City Council, Bristol Archives & Know Your Place Contributors",
        "rights": (
            "Geolocated historical photographs, postcards, and archival illustrations of Bristol published via "
            "Bristol City Council's Know Your Place heritage map service."
        ),
        "center": [51.4545, -2.5879],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://maps.bristol.gov.uk/her_pc/{v}",
                "preview": "https://maps.bristol.gov.uk/her_pc/{v}",
                "full": "https://maps.bristol.gov.uk/her_pc/{v}",
                "page": "https://maps.bristol.gov.uk/kyp/",
            },
            "att": {
                "thumb": KYPBRISTOL_ATT_PREFIX + "{v}",
                "preview": KYPBRISTOL_ATT_PREFIX + "{v}",
                "full": KYPBRISTOL_ATT_PREFIX + "{v}",
                "page": "https://maps.bristol.gov.uk/kyp/",
            },
            "bristol": {
                "thumb": "https://maps.bristol.gov.uk/{v}",
                "preview": "https://maps.bristol.gov.uk/{v}",
                "full": "https://maps.bristol.gov.uk/{v}",
                "page": "https://maps.bristol.gov.uk/kyp/",
            },
            "https": {
                "thumb": "https://{v}",
                "preview": "https://{v}",
                "full": "https://{v}",
                "page": "https://maps.bristol.gov.uk/kyp/",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 24. Layers of London — University of London IHR (Greater London, UK)
# ---------------------------------------------------------------------------
def build_layersoflondon(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[24/25] Building Layers of London — Greater London Historical Archive ...")
    cache_file = raw_cache / "layersoflondon_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        records = []
        hdrs = {
            "Content-Type": "application/json",
            "x-hasura-tenant-id": "64",
            "Referer": "https://www.layersoflondon.org/",
        }
        gql_query = """
        query ($limit: Int!, $offset: Int!) {
          results: card_item_results(
            args: {}
            limit: $limit
            offset: $offset
            order_by: {id: asc}
            where: {
              type: {_eq: "record"}
              hero_attachment_type: {_eq: "image"}
              image_url: {_is_null: false}
              lonlat: {_is_null: false}
            }
          ) {
            id
            name
            excerpt
            slug
            lonlat
            date_from
            date_to
            image_url
          }
        }
        """
        offset = 0
        limit = 500
        while True:
            body = json.dumps({"query": gql_query, "variables": {"limit": limit, "offset": offset}}).encode("utf-8")
            d = _fetch_json_app(LAYERSOFLONDON_GQL_URL, headers=hdrs, data=body, timeout=30)
            batch = (d.get("data") or {}).get("results") or []
            if not batch:
                break
            records.extend(batch)
            offset += len(batch)
            if offset % 2500 == 0:
                print(f"  Layers of London fetched {offset:,} records ...")
            if len(batch) < limit:
                break
        print(f"  Layers of London fetched {len(records):,} total records")
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    humap_prefix = "https://assets-production.humap.site/"

    for rec in records:
        pid = str(rec.get("id") or "").strip()
        if not pid or pid in seen:
            continue
        seen.add(pid)
        ll = rec.get("lonlat") or {}
        coords = ll.get("coordinates") or []
        if len(coords) < 2:
            continue
        try:
            lng = round(float(coords[0]), 6)
            lat = round(float(coords[1]), 6)
        except Exception:
            continue
        if not (51.10 <= lat <= 51.85 and -0.75 <= lng <= 0.50):
            continue

        img_url = str(rec.get("image_url") or "").strip()
        if not img_url.startswith("http"):
            continue
        if img_url.startswith(humap_prefix):
            img_key = img_url[len(humap_prefix) :]
            rule_key = None
        elif img_url.startswith("https://"):
            img_key = img_url[len("https://") :]
            rule_key = "https"
        else:
            continue

        title = _strip_html(rec.get("name"))[:155] or f"London Record #{pid}"
        excerpt = _strip_html(rec.get("excerpt"))
        date_from = str(rec.get("date_from") or "")
        date_to = str(rec.get("date_to") or "")
        yr_from = int(date_from[:4]) if len(date_from) >= 4 and date_from[:4].isdigit() else None
        yr_to = int(date_to[:4]) if len(date_to) >= 4 and date_to[:4].isdigit() else None
        year = yr_from if (yr_from and 1600 <= yr_from <= 2026) else extract_year_from_title(title)
        if year and year > 2005:
            continue
        if yr_from and yr_to and yr_to != yr_from and 1600 <= yr_from <= 2005 and 1600 <= yr_to <= 2026:
            year_label = f"{yr_from}–{yr_to}"
        elif year:
            year_label = str(year)
        else:
            year_label = "Historic"

        notes_parts = ["London, UK"]
        if excerpt and excerpt.lower() != title.lower() and excerpt.strip().lower() not in ("placeholder", "test", "none", "n/a"):
            notes_parts.append(clean_str(excerpt, max_len=145))
        notes = clean_str(" · ".join(notes_parts), max_len=180)
        slug = clean_str(rec.get("slug"), max_len=120) or None

        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1200, 900, img_key, rule_key, slug])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "layersoflondon",
        "title": "Layers of London — Greater London Historical Archive",
        "shortTitle": "Layers of London (UK)",
        "badge": "LON",
        "city": "London, United Kingdom",
        "sourceUrl": "https://www.layersoflondon.org/",
        "publisher": "Institute of Historical Research (University of London) & Layers of London Partners",
        "rights": (
            "Geolocated historical photographs, architectural records, and local heritage imagery across Greater London "
            "published by the Institute of Historical Research (University of London) via Layers of London."
        ),
        "center": [51.5099, -0.1181],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "pageTemplate": "https://www.layersoflondon.org/map/records/{p}",
        "urlRules": {
            "default": {
                "thumb": "https://assets-production.humap.site/{v}",
                "preview": "https://assets-production.humap.site/{v}",
                "full": "https://assets-production.humap.site/{v}",
                "page": "https://www.layersoflondon.org/map",
            },
            "https": {
                "thumb": "https://{v}",
                "preview": "https://{v}",
                "full": "https://{v}",
                "page": "https://www.layersoflondon.org/map",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 25. Stockholmskällan — Stockholm City Museum & Archives (Sweden)
# ---------------------------------------------------------------------------
def build_stockholmskallan(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[25/25] Building Stockholmskällan — Stockholm City Museum & Archives (Sweden) ...")
    cache_file = raw_cache / "stockholmskallan_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)")
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        hdrs = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"}
        pin_data = _fetch_json_app(
            f"{STOCKHOLMSKALLAN_BASE_URL}/sok/mappinquery/?cstids=12", headers=hdrs, timeout=45
        )
        pins = pin_data.get("MapPins") or []
        print(f"  Stockholmskällan mapped photograph pins: {len(pins):,}")

        pin_coords = {}
        for p in pins:
            pid = str(p.get("Id") or "").strip()
            cs = p.get("Coordinates") or []
            if not pid or not cs:
                continue
            c0 = cs[0]
            try:
                lat, lng = _sweref99_1800_to_wgs84(float(c0["X"]), float(c0["Y"]))
            except Exception:
                continue
            if 59.10 <= lat <= 59.60 and 17.50 <= lng <= 18.60:
                pin_coords[pid] = (lat, lng, clean_str(p.get("Title"), max_len=160))

        art_re = re.compile(r'<article class="post-container[^"]*">(.*?)</article>', re.S)
        img_re = re.compile(r'<img\s+src="(/skblobs/[^"?]+)')
        id_re = re.compile(r'href="/post/(\d+)"')
        title_re = re.compile(r'<h3 class="post-caption">\s*(.*?)\s*</h3>', re.S)
        era_re = re.compile(r'<dd class="era">\s*(.*?)\s*</dd>', re.S)

        def fetch_search_page(skip: int, size: int = 1000) -> str:
            url = f"{STOCKHOLMSKALLAN_BASE_URL}/sok/?cstids=12&size={size}&skip={skip}"
            last_err = None
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                    with urllib.request.urlopen(req, timeout=35) as resp:
                        return resp.read().decode("utf-8", "ignore")
                except Exception as exc:
                    last_err = exc
                    time.sleep(0.8 * (2**attempt))
            raise RuntimeError(f"Failed Stockholmskällan page skip={skip}: {last_err}")

        def parse_cards(html: str, out_map: dict):
            for m in art_re.finditer(html):
                blk = m.group(1)
                m_id = id_re.search(blk)
                if not m_id:
                    continue
                pid = m_id.group(1)
                if pid not in pin_coords or pid in out_map:
                    continue
                m_img = img_re.search(blk)
                if not m_img:
                    continue
                m_t = title_re.search(blk)
                m_e = era_re.search(blk)
                out_map[pid] = (
                    m_img.group(1).strip(),
                    clean_str(_strip_html(m_t.group(1)), max_len=160) if m_t else "",
                    clean_str(_strip_html(m_e.group(1)), max_len=40) if m_e else "",
                )

        card_meta = {}
        first_html = fetch_search_page(0, 1000)
        parse_cards(first_html, card_meta)
        m_tot = re.search(r"(\d[\d\s]*)\s*tr(?:ä|&#xE4;)ffar", first_html, re.I)
        total_hits = int(re.sub(r"\s+", "", m_tot.group(1))) if m_tot else 24000
        skips = list(range(1000, total_hits, 1000))
        print(f"  Stockholmskällan catalog has {total_hits:,} photos ({len(skips) + 1} batch pages) ...")

        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(fetch_search_page, sk, 1000): sk for sk in skips}
            for fut in as_completed(futs):
                parse_cards(fut.result(), card_meta)

        records = []
        for pid, (img_path, card_title, era_str) in card_meta.items():
            lat, lng, pin_title = pin_coords[pid]
            yrs = [int(y) for y in re.findall(r"\b(1[6-9]\d{2}|20[0-2]\d)\b", era_str)]
            sy = yrs[0] if yrs else 0
            ey = yrs[1] if len(yrs) >= 2 else 0
            records.append(
                {
                    "id": pid,
                    "t": card_title or pin_title,
                    "img": img_path,
                    "sy": sy,
                    "ey": ey,
                    "era": era_str,
                    "lat": lat,
                    "lng": lng,
                }
            )
        print(f"  Stockholmskällan matched {len(records):,}/{len(pin_coords):,} mapped photos with images")
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("id") or "").strip()
        img_raw = str(r.get("img") or "").strip()
        if not pid or not img_raw or pid in seen:
            continue
        seen.add(pid)
        if not img_raw.startswith("/"):
            continue
        img_enc = urllib.parse.quote(urllib.parse.unquote(img_raw), safe="/:@!$&'()*+,;=-._~")
        if _BAD_IMG_EXT_RE.search(img_enc.split("?")[0]):
            continue

        sy = int(r.get("sy") or 0)
        ey = int(r.get("ey") or 0)
        year = sy if 1840 <= sy <= 2026 else (ey if 1840 <= ey <= 2026 else extract_year_from_title(r.get("t") or ""))
        if year and year > 2005:
            continue
        if 1840 <= sy <= 2005 and 1840 <= ey <= 2026 and ey > sy:
            year_label = f"{sy}–{ey}"
        elif year:
            year_label = str(year)
        else:
            year_label = "Historic"

        title = clean_str(r.get("t"), max_len=155) or f"Stockholm #{pid}"
        notes = "Stockholm, Sweden · Stockholmskällan (Stockholm City Museum & Archives)"
        buckets[(r["lat"], r["lng"])].append([pid, title, year_label, year, notes, 1200, 900, img_enc, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "stockholmskallan",
        "title": "Stockholmskällan — Stockholm City Museum & Archives",
        "shortTitle": "Stockholmskällan (Stockholm)",
        "badge": "STO",
        "city": "Stockholm, Sweden",
        "sourceUrl": "https://stockholmskallan.stockholm.se/",
        "publisher": "City of Stockholm — Stockholm City Museum (Stadsmuseet) & Stockholm City Archives",
        "rights": (
            "Geolocated historical photographs of Stockholm from Stockholmskällan (Stockholm City Museum, "
            "Stockholm City Archives, and partner institutions)."
        ),
        "center": [59.3293, 18.0686],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://stockholmskallan.stockholm.se{v}?preset=pl-340",
                "preview": "https://stockholmskallan.stockholm.se{v}",
                "full": "https://stockholmskallan.stockholm.se{v}",
                "page": "https://stockholmskallan.stockholm.se/post/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# Shared Wikimedia Commons Archival MediaWiki API Helpers (Turn 7)
# ---------------------------------------------------------------------------
WM_THUMB_PREFIX = "https://thumb.wikimedia.org/wikipedia/commons/thumb/"
WM_ORIG_PREFIX = "https://upload.wikimedia.org/wikipedia/commons/"
WM_URL_RULES = {
    "default": {
        "thumb": f"{WM_THUMB_PREFIX}{{v0}}/{{v1}}/500px-{{v1}}",
        "preview": f"{WM_THUMB_PREFIX}{{v0}}/{{v1}}/960px-{{v1}}",
        "full": f"{WM_THUMB_PREFIX}{{v0}}/{{v1}}/1280px-{{v1}}",
        "page": "https://commons.wikimedia.org/?curid={id}",
    },
    "tif": {
        "thumb": f"{WM_THUMB_PREFIX}{{v}}/lossy-page1-500px-thumbnail.tif.jpg",
        "preview": f"{WM_THUMB_PREFIX}{{v}}/lossy-page1-960px-thumbnail.tif.jpg",
        "full": f"{WM_THUMB_PREFIX}{{v}}/lossy-page1-1280px-thumbnail.tif.jpg",
        "page": "https://commons.wikimedia.org/?curid={id}",
    },
    "long": {
        "thumb": f"{WM_THUMB_PREFIX}{{v}}/500px-thumbnail.jpg",
        "preview": f"{WM_THUMB_PREFIX}{{v}}/960px-thumbnail.jpg",
        "full": f"{WM_THUMB_PREFIX}{{v}}/1280px-thumbnail.jpg",
        "page": "https://commons.wikimedia.org/?curid={id}",
    },
    "thumb": {
        "thumb": f"{WM_THUMB_PREFIX}{{v}}",
        "preview": f"{WM_THUMB_PREFIX}{{v}}",
        "full": f"{WM_THUMB_PREFIX}{{v}}",
        "page": "https://commons.wikimedia.org/?curid={id}",
    },
}

_WM_HIDDEN_RE = re.compile(
    r"<(?:div|span)\b[^>]*display\s*:\s*none[^>]*>.*?</(?:div|span)>",
    re.I | re.S,
)
_WM_EXT_RE = re.compile(r"\.(jpe?g|png|tiff?|webp|gif)$", re.I)
_WM_SHEET_RE = re.compile(
    r"\(\s*sheet\s+\d+\s+of\s+\d+\s*\)|\bmeasured\s+drawing\b|\bfloor\s+plan\b|\belevation\s+drawing\b|\bsheet\s+\d+\s+of\s+\d+\b",
    re.I,
)
_WM_HABS_CODE_RE = re.compile(
    r"[\s_-]+(?:HABS|HAER|HALS)[\s_-]+[A-Z0-9.,/+-]+(?:\s*\([^)]*\))?$",
    re.I,
)
_WM_HABS_LEAD_RE = re.compile(
    r"^(?:Historic American (?:Buildings Survey|Engineering Record|Landscapes Survey))[\s,:-]+",
    re.I,
)
_WM_US_PLACE_RE = re.compile(
    r",\s*([^,]{2,45}),\s*([^,]{2,45}\s+(?:County|Parish|Borough|Census Area|City|District of Columbia)),\s*([A-Z]{2})\b"
)
_WM_US_STATE_RE = re.compile(r",\s*([^,]{2,40}),\s*([A-Z]{2})\b")
_WM_BARCH_PREFIX_RE = re.compile(
    r"^(?:Bundesarchiv[\s_]+(?:Bild|B\s*\d+[\s_]+Bild|N\s*\d+[\s_]+Bild)?[\s_]*[A-Za-z0-9-]+(?:[\s_]*-[\s_]*[A-Za-z0-9]+)*)\s*[,:-]?\s*",
    re.I,
)
_WM_FOTOTHEK_PREFIX_RE = re.compile(
    r"^Fotothek[\s_]+df[\s_]+[a-z0-9-]+(?:[\s_]+\d+){1,3}\s*[-,:]*\s*",
    re.I,
)
_WM_BROWSER_MIMES = ("image/jpeg", "image/png", "image/webp")


def _clean_wm_html(val: str | None, max_len: int = 200) -> str:
    if not val:
        return ""
    s = _WM_HIDDEN_RE.sub(" ", str(val))
    s = _strip_html(s)
    s = re.sub(r"\bdate\s+QS:[^\s,;]+", "", s, flags=re.I)
    s = re.sub(r"\bUnknown author\s*Unknown author\b", "", s, flags=re.I)
    s = re.sub(r"\bAnonymous\s*Anonymous\b", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" ·,;:-")
    return clean_str(s, max_len=max_len)


def _parse_wm_image(tu: str, ou: str, mime: str) -> tuple[str, str | None] | None:
    """Map Wikimedia Commons imageinfo URLs into compact (img_key, rule_key) on thumb.wikimedia.org."""
    tu = (tu or "").split("?", 1)[0].strip()
    ou = (ou or "").split("?", 1)[0].strip()
    if not tu:
        return None
    mime_low = (mime or "").lower()
    if mime_low in ("image/svg+xml", "application/pdf", "image/vnd.djvu", "image/gif"):
        return None

    if tu.startswith(WM_THUMB_PREFIX):
        rel = tu[len(WM_THUMB_PREFIX) :]
        low_rel = rel.lower()
        if not low_rel.endswith((".jpg", ".jpeg", ".png", ".webp")):
            return None
        parts = rel.split("/")
        if len(parts) == 4 and parts[3] == "lossy-page1-960px-thumbnail.tif.jpg":
            return f"{parts[0]}/{parts[1]}/{parts[2]}", "tif"
        if mime_low in _WM_BROWSER_MIMES:
            if len(parts) == 4 and parts[3] == f"960px-{parts[2]}" and "|" not in parts[2]:
                return f"{parts[0]}/{parts[1]}|{parts[2]}", None
            if len(parts) == 4 and parts[3] == "960px-thumbnail.jpg":
                return f"{parts[0]}/{parts[1]}/{parts[2]}", "long"
        return rel, "thumb"

    # Unscaled originals (<= 960px) returned on upload.wikimedia.org: route through thumb.wikimedia.org
    # so browsers never hit upload.wikimedia.org's hotlink Varnish 429 rate limit.
    if tu.startswith(WM_ORIG_PREFIX) and mime_low in _WM_BROWSER_MIMES:
        rel = tu[len(WM_ORIG_PREFIX) :]
        if not rel.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            return None
        parts = rel.split("/", 2)
        if len(parts) == 3 and "|" not in parts[2]:
            if len(parts[2]) > 155 and rel.lower().endswith((".jpg", ".jpeg")):
                return rel, "long"
            return f"{parts[0]}/{parts[1]}|{parts[2]}", None

    return None


def _fetch_commons_search(query: str, label: str, max_results: int = 10000, use_thumb: bool = True, pace_sec: float = 0.06, desc_max_len: int = 200) -> list[dict]:
    """Paginate Wikimedia Commons MediaWiki generator=search with full coordinates + imageinfo."""
    out = []
    offset = 0
    seen_pids = set()
    while offset < max_results:
        params = {
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": query,
            "gsrlimit": "50",
            "gsroffset": str(offset),
            "prop": "coordinates|imageinfo",
            "colimit": "max",
            "iiprop": "url|size|mime|extmetadata",
            "iiextmetadatafilter": "DateTimeOriginal|Artist|ImageDescription|LicenseShortName|Categories",
            "format": "json",
        }
        if use_thumb:
            params["iiurlwidth"] = "960"
        url = f"{COMMONS_API_URL}?{urllib.parse.urlencode(params)}"
        data = None
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=35) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                break
            except urllib.error.HTTPError as exc:
                last_err = exc
                if exc.code == 429:
                    ra = exc.headers.get("Retry-After")
                    wait_s = float(ra) if (ra and ra.isdigit()) else min(30.0, 4.0 * (attempt + 1))
                    time.sleep(wait_s)
                elif exc.code in (500, 502, 503, 504):
                    time.sleep(1.5 * (2**attempt))
                else:
                    raise
            except Exception as exc:
                last_err = exc
                time.sleep(1.5 * (2**attempt))
        if data is None:
            print(f"    Commons [{label}] stopped at offset={offset}: {last_err}", flush=True)
            break

        pages = (data.get("query") or {}).get("pages") or {}
        if not pages:
            break
        for page in pages.values():
            pid = page.get("pageid")
            if not pid or pid in seen_pids:
                continue
            coords = page.get("coordinates") or []
            if not coords:
                continue
            lat = coords[0].get("lat")
            lon = coords[0].get("lon")
            if lat is None or lon is None:
                continue
            ii_list = page.get("imageinfo") or []
            if not ii_list:
                continue
            ii = ii_list[0]
            ou = (ii.get("url") or "").split("?", 1)[0]
            tu = (ii.get("thumburl") or ou).split("?", 1)[0]
            if not tu:
                continue
            em = ii.get("extmetadata") or {}
            seen_pids.add(pid)
            out.append(
                {
                    "pid": int(pid),
                    "t": page.get("title") or "",
                    "lat": round(float(lat), 6),
                    "lng": round(float(lon), 6),
                    "w": int(ii.get("width") or 960),
                    "h": int(ii.get("height") or 720),
                    "mime": ii.get("mime") or "",
                    "tu": tu,
                    "ou": ou,
                    "dt": _clean_wm_html((em.get("DateTimeOriginal") or {}).get("value"), max_len=90),
                    "art": _clean_wm_html((em.get("Artist") or {}).get("value"), max_len=75),
                    "desc": _clean_wm_html((em.get("ImageDescription") or {}).get("value"), max_len=desc_max_len),
                    "lic": _clean_wm_html((em.get("LicenseShortName") or {}).get("value"), max_len=40),
                    "cats": ((em.get("Categories") or {}).get("value") or "")[:300],
                }
            )

        cont = data.get("continue") or {}
        next_off = cont.get("gsroffset")
        if next_off is None:
            break
        offset = int(next_off)
        if offset % 1500 == 0:
            print(f"    Commons [{label}]: offset {offset:,}, kept {len(out):,}", flush=True)
        time.sleep(pace_sec)

    print(f"  Commons [{label:24s}]: {len(out):6,} geolocated files", flush=True)
    return out


# ---------------------------------------------------------------------------
# 26. HABS / HAER / HALS — Historic America Survey (Library of Congress & NPS)
# ---------------------------------------------------------------------------
HABSHAER_QUERIES = [
    ("HABS Northeast", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:700km,42.5,-73.0', "HABS"),
    ("HABS Mid-Atlantic", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:650km,38.8,-77.5', "HABS"),
    ("HABS Southeast", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:900km,32.5,-83.5', "HABS"),
    ("HABS Midwest", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:900km,41.5,-87.5', "HABS"),
    ("HABS South Central", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:1000km,32.5,-96.5', "HABS"),
    ("HABS Plains & Rockies", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:1200km,42.0,-106.0', "HABS"),
    ("HABS Southwest", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:900km,34.5,-112.5', "HABS"),
    ("HABS West Coast", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:1100km,39.5,-121.0', "HABS"),
    ("HABS Alaska", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:2000km,63.0,-151.0', "HABS"),
    ("HABS Hawaii & PR", 'filetype:bitmap intitle:"HABS" -intitle:"sheet" nearcoord:1000km,20.5,-157.0', "HABS"),
    ("HAER All US", 'filetype:bitmap intitle:"HAER" -intitle:"sheet" nearcoord:6000km,39.0,-98.0', "HAER"),
    ("HALS All US", 'filetype:bitmap intitle:"HALS" -intitle:"sheet" nearcoord:6000km,39.0,-98.0', "HALS"),
]


def build_habshaer(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[26/31] Building HABS/HAER/HALS — Historic America Survey (Wikimedia Commons / LOC) ...", flush=True)
    cache_file = raw_cache / "habshaer_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        by_pid = {}
        q_cache_dir = (raw_cache / "habshaer_parts") if raw_cache else None
        if q_cache_dir:
            q_cache_dir.mkdir(parents=True, exist_ok=True)

        def run_q(cfg):
            label, q, survey = cfg
            slug_k = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
            qcache = (q_cache_dir / f"{slug_k}.json") if q_cache_dir else None
            if qcache and qcache.exists():
                rows = json.loads(qcache.read_text(encoding="utf-8"))
                print(f"  Commons [{label:24s}]: {len(rows):6,} geolocated files (cached)", flush=True)
                return rows
            rows = _fetch_commons_search(q, label, max_results=10000)
            for row in rows:
                row["sv"] = survey
            if qcache:
                qcache.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
            return rows

        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(run_q, cfg) for cfg in HABSHAER_QUERIES]
            for fut in as_completed(futs):
                for row in fut.result():
                    pid = row["pid"]
                    if pid not in by_pid:
                        by_pid[pid] = row
        records = list(by_pid.values())
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (17.0 <= lat <= 72.0 and -180.0 <= lng <= -64.0):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        desc = r.get("desc") or ""
        if _WM_SHEET_RE.search(raw_t) or _WM_SHEET_RE.search(desc[:160]):
            continue

        full_clean = _WM_HABS_CODE_RE.sub("", raw_t).strip(" -,;:")
        m_pl = _WM_US_PLACE_RE.search(full_clean)
        if m_pl:
            place = f"{m_pl.group(1).strip()}, {m_pl.group(3)}"
        else:
            m_st = _WM_US_STATE_RE.search(full_clean)
            place = f"{m_st.group(1).strip()}, {m_st.group(2)}" if m_st else "United States"

        title_clean = _WM_HABS_LEAD_RE.sub("", full_clean).strip(" -,;:")
        title = clean_str(title_clean or full_clean or raw_t, max_len=155) or f"Historic American Survey #{pid}"

        raw_dt = r.get("dt") or ""
        is_post1933 = raw_dt.lower().startswith("documentation compiled after")
        exact_year = extract_year_from_title(full_clean) or (None if is_post1933 else extract_year(raw_dt))
        if exact_year is None and is_post1933:
            exact_year = extract_year(desc) or 1933
        if exact_year and exact_year > 2005:
            continue
        if exact_year is None:
            exact_year = extract_year(raw_dt)
        if exact_year and exact_year > 2005:
            continue

        if is_post1933 and exact_year == 1933:
            year_label = "Post-1933"
        elif raw_dt and not is_post1933 and len(raw_dt) <= 24:
            year_label = raw_dt
        elif exact_year:
            year_label = str(exact_year)
        else:
            year_label = "HABS/HAER"

        sv = r.get("sv") or "HABS"
        sv_label = {
            "HABS": "HABS (Historic American Buildings Survey)",
            "HAER": "HAER (Historic American Engineering Record)",
            "HALS": "HALS (Historic American Landscapes Survey)",
        }.get(sv, sv)
        notes = clean_str(f"{place} · {sv_label} · Library of Congress / NPS (Public Domain)", max_len=185)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, exact_year, notes, int(r.get("w") or 960), int(r.get("h") or 720), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "habshaer",
        "title": "HABS / HAER / HALS — Historic America Survey",
        "shortTitle": "HABS/HAER/HALS (USA)",
        "badge": "HABS",
        "city": "United States (All 50 States, DC, PR & USVI)",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Historic_American_Buildings_Survey",
        "publisher": "Library of Congress & National Park Service via Wikimedia Commons (Public Domain)",
        "rights": (
            "Public Domain U.S. government archival photographs from the Historic American Buildings Survey (HABS), "
            "Historic American Engineering Record (HAER), and Historic American Landscapes Survey (HALS), courtesy of "
            "the Library of Congress / National Park Service via Wikimedia Commons."
        ),
        "center": [39.5, -98.35],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 27. Library of Congress — Historic World Views, Photochroms & Color (Commons)
# ---------------------------------------------------------------------------
LOCCOMMONS_QUERIES = [
    (
        "LOC USA Historic",
        'filetype:bitmap hastemplate:"LOC-image" -intitle:"HABS" -intitle:"HAER" -intitle:"HALS" -intitle:"sheet" -"Highsmith" -"Farm Security Administration" nearcoord:5000km,39.0,-98.0',
        "Library of Congress Historic USA",
    ),
    (
        "LOC Europe",
        'filetype:bitmap hastemplate:"LOC-image" -"Highsmith" nearcoord:3200km,48.0,15.0',
        "Library of Congress Europe",
    ),
    (
        "LOC Middle East & Africa",
        'filetype:bitmap hastemplate:"LOC-image" -"Highsmith" nearcoord:4500km,15.0,28.0',
        "Library of Congress Middle East & Africa",
    ),
    (
        "LOC Asia & Pacific",
        'filetype:bitmap hastemplate:"LOC-image" -"Highsmith" nearcoord:5500km,22.0,118.0',
        "Library of Congress Asia & Pacific",
    ),
    (
        "Photochrom Europe",
        'filetype:bitmap deepcat:"Photochrom_pictures" nearcoord:3500km,48.0,15.0',
        "Photochrom Color Prints (1890–1905)",
    ),
    (
        "Photochrom Americas",
        'filetype:bitmap deepcat:"Photochrom_pictures" nearcoord:5000km,39.0,-98.0',
        "Photochrom Color Prints (1890–1905)",
    ),
    (
        "Photochrom ME/Africa/Asia",
        'filetype:bitmap deepcat:"Photochrom_pictures" nearcoord:6000km,25.0,55.0',
        "Photochrom Color Prints (1890–1905)",
    ),
    (
        "Prokudin-Gorsky Color",
        'filetype:bitmap deepcat:"Photographs_by_Sergey_Prokudin-Gorsky" nearcoord:5000km,55.0,45.0',
        "Prokudin-Gorsky Color Archive (1905–1915)",
    ),
]
_WM_MAP_REJECT_RE = re.compile(
    r"\b(sanborn\s+fire|bird'?s[- ]eye\s+view\s+map|topographic\s+map|nautical\s+chart|atlas\s+of|cadastral\s+map|railroad\s+map|street\s+map|measured\s+drawing|floor\s+plan)\b",
    re.I,
)


def build_loccommons(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[27/31] Building Library of Congress — Historic World Views, Photochroms & Color (Commons) ...", flush=True)
    cache_file = raw_cache / "loccommons_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        by_pid = {}

        def run_q(cfg):
            label, q, coll = cfg
            rows = _fetch_commons_search(q, label, max_results=10000)
            for row in rows:
                row["cl"] = coll
            return rows

        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(run_q, cfg) for cfg in LOCCOMMONS_QUERIES]
            for fut in as_completed(futs):
                for row in fut.result():
                    pid = row["pid"]
                    if pid not in by_pid:
                        by_pid[pid] = row
        records = list(by_pid.values())
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        if not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        desc = r.get("desc") or ""
        art = r.get("art") or ""
        cats = r.get("cats") or ""
        combo_low = f"{raw_t} {art} {cats}".lower()

        if "highsmith" in combo_low or "farm security administration" in combo_low or "fsa/owi" in combo_low:
            continue
        if re.search(r"\b(habs|haer|hals)\b", raw_t, re.I) or _WM_SHEET_RE.search(raw_t):
            continue
        if _WM_MAP_REJECT_RE.search(raw_t) or _WM_MAP_REJECT_RE.search(desc[:140]):
            continue

        title_clean = re.sub(r"\s+LCCN\d{6,12}\b", "", raw_t, flags=re.I).strip(" -,;:")
        title = clean_str(title_clean or raw_t, max_len=155) or f"LOC World Archive #{pid}"

        raw_dt = r.get("dt") or ""
        year = extract_year(raw_dt) or extract_year_from_title(title) or extract_year(desc)
        if year and year > 2005:
            continue
        coll = r.get("cl") or "Library of Congress"
        if year is None:
            if "Photochrom" in coll:
                year = 1898
            elif "Prokudin-Gorsky" in coll:
                year = 1910
        if (
            raw_dt
            and len(raw_dt) <= 28
            and not raw_dt.lower().startswith(("documentation", "unknown", "undated", "n/a", "none"))
        ):
            year_label = raw_dt
        elif year:
            year_label = str(year)
        elif "Photochrom" in coll:
            year_label = "c. 1890–1905"
        elif "Prokudin-Gorsky" in coll:
            year_label = "1905–1915"
        else:
            year_label = "Historic"

        notes_parts = [coll]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "library of congress"):
            notes_parts.append(clean_str(art, max_len=55))
        notes_parts.append("Library of Congress / Wikimedia Commons (Public Domain)")
        notes = clean_str(" · ".join(notes_parts), max_len=185)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 960), int(r.get("h") or 720), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "loccommons",
        "title": "Library of Congress — World Views, Photochroms & Color",
        "shortTitle": "LOC World & Photochroms",
        "badge": "LOC",
        "city": "USA, Europe, Middle East, Africa, Russia & Asia",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_the_Library_of_Congress",
        "publisher": "Library of Congress Prints & Photographs Division via Wikimedia Commons (Public Domain)",
        "rights": (
            "Public Domain historical photographs from the Library of Congress via Wikimedia Commons, including "
            "1890–1905 full-color Photochrom prints, Sergey Prokudin-Gorsky color plates (1905–1915), panoramas, "
            "and 19th–20th century world cityscapes."
        ),
        "center": [38.0, 12.0],
        "zoom": 3,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 28. Bundesarchiv & Deutsche Fotothek — German Historical Archives (Commons)
# ---------------------------------------------------------------------------
GERMANARCHIVES_QUERIES = [
    (
        "Bundesarchiv",
        'filetype:bitmap intitle:"Bundesarchiv" nearcoord:3000km,51.0,10.0',
        "Bundesarchiv (German Federal Archives)",
    ),
    (
        "Deutsche Fotothek",
        'filetype:bitmap intitle:"Fotothek" nearcoord:2500km,51.0,10.0',
        "Deutsche Fotothek (SLUB Dresden)",
    ),
]


def build_germanarchives(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[28/31] Building Bundesarchiv & Deutsche Fotothek — German Historical Archives ...", flush=True)
    cache_file = raw_cache / "germanarchives_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        by_pid = {}

        def run_q(cfg):
            label, q, inst = cfg
            rows = _fetch_commons_search(q, label, max_results=10000)
            for row in rows:
                row["inst"] = inst
            return rows

        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = [pool.submit(run_q, cfg) for cfg in GERMANARCHIVES_QUERIES]
            for fut in as_completed(futs):
                for row in fut.result():
                    pid = row["pid"]
                    if pid not in by_pid:
                        by_pid[pid] = row
        records = list(by_pid.values())
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (35.0 <= lat <= 71.0 and -12.0 <= lng <= 45.0):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        desc = r.get("desc") or ""
        art = r.get("art") or ""
        inst = r.get("inst") or "German Historical Archives"

        # Strip catalog prefix to get clean descriptive caption; fall back to ImageDescription when filename is code-only
        cleaned_fn = _WM_BARCH_PREFIX_RE.sub("", raw_t)
        cleaned_fn = _WM_FOTOTHEK_PREFIX_RE.sub("", cleaned_fn).strip(" -,;:")
        if len(cleaned_fn) >= 6 and not cleaned_fn.isdigit():
            title = clean_str(cleaned_fn, max_len=155)
        elif desc:
            first_sent = re.split(r"(?<=[.!?])\s+|\n", desc, maxsplit=1)[0].strip()
            title = clean_str(first_sent or desc, max_len=145)
        else:
            title = clean_str(raw_t, max_len=155) or f"German Archive #{pid}"

        raw_dt = r.get("dt") or ""
        year = extract_year(raw_dt) or extract_year_from_title(title) or extract_year(desc)
        if year and year > 2005:
            continue
        if raw_dt and len(raw_dt) <= 24:
            year_label = raw_dt
        elif year:
            year_label = str(year)
        else:
            year_label = "Historic"

        notes_parts = [inst]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "o.ang.", "unbekannt"):
            notes_parts.append(clean_str(art, max_len=55))
        lic = r.get("lic") or "CC BY-SA 3.0 de"
        notes_parts.append(lic)
        notes = clean_str(" · ".join(notes_parts), max_len=185)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 800), int(r.get("h") or 600), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "germanarchives",
        "title": "Bundesarchiv & Deutsche Fotothek — Germany Historical Archives",
        "shortTitle": "Bundesarchiv & Fotothek (Germany)",
        "badge": "DE",
        "city": "Berlin, Dresden, Leipzig, Munich, Hamburg & Central Europe",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Commons:Bundesarchiv",
        "publisher": "German Federal Archives (Bundesarchiv) & Deutsche Fotothek (SLUB Dresden) via Wikimedia Commons",
        "rights": (
            "Geolocated historical photographs (1890s–1995) from the German Federal Archives (Bundesarchiv) and "
            "Deutsche Fotothek (SLUB Dresden), published under open Creative Commons licenses (CC BY-SA 3.0 de) via Wikimedia Commons."
        ),
        "center": [51.5, 11.8],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 28. Know Your Place — West of England Historic Archives (6 UK Counties)
# ---------------------------------------------------------------------------
KYPWEST_LAYERS = [
    ("banes_hist_2024", 2, "Bath & NE Somerset", "Community Layer", "att"),
    ("som_hist_2022", 2, "Somerset", "Community Layer", "att"),
    ("som_hist_2022", 29, "Somerset", "Braikenridge Collection", "att"),
    ("glo_hist_2021", 2, "Gloucestershire", "Community Layer", "att"),
    ("wilts_her_2022_v2", 2, "Wiltshire", "Community Layer", "att"),
    ("wilts_her_2022_v2", 23, "Wiltshire", "Wilkinson Postcards", "att"),
    ("wilts_her_2022_v2", 25, "Wiltshire", "Tomkins & Barrett Postcards", "att"),
    ("wilts_her_2022_v2", 26, "Wiltshire", "Loxton Drawings", "att"),
    ("nsom_hist_2022_v2", 2, "North Somerset", "Community Layer", "att"),
    ("nsom_hist_2022_v2", 16, "North Somerset", "Braikenridge Collection", "att"),
    ("sgc_hist_2020_v2", 16, "South Gloucestershire", "Hartley Photographs", "pic"),
    ("sgc_hist_2020_v2", 17, "South Gloucestershire", "Vaughan Postcards", "pic"),
]
_VALID_IMG_CT = ("image/jpeg", "image/jpg", "image/png", "image/webp")
_VALID_IMG_EXT_RE = re.compile(r"\.(jpe?g|png|webp)$", re.I)


def build_kypwest(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[28/30] Building Know Your Place — West of England Historic Archives (6 Counties) ...", flush=True)
    cache_file = raw_cache / "kypwest_raw.json" if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))

    if records is None:
        records = []
        layer_cache_dir = (raw_cache / "kypwest_layers") if raw_cache else None
        if layer_cache_dir:
            layer_cache_dir.mkdir(parents=True, exist_ok=True)

        def fetch_county_layer(cfg):
            svc, lid, county, lname, mode = cfg
            lcache = (layer_cache_dir / f"{svc}_L{lid}.json") if layer_cache_dir else None
            if lcache and lcache.exists():
                cached_out = json.loads(lcache.read_text(encoding="utf-8"))
                print(
                    f"  KYP West {county:21s} L{lid:2d} ({lname:25s}): {len(cached_out):5,} photos (cached)",
                    flush=True,
                )
                return cached_out

            base = f"{KYPWEST_BASE_URL}/{svc}/MapServer/{lid}"
            feats_all = []
            offset = 0
            page_sz = 1000
            where = "PICTURE LIKE 'http%'" if mode == "pic" else "1=1"
            while True:
                qs = urllib.parse.urlencode(
                    {
                        "where": where,
                        "outFields": "*",
                        "outSR": "4326",
                        "resultOffset": str(offset),
                        "resultRecordCount": str(page_sz),
                        "f": "json",
                    }
                )
                d = _fetch_json_app(f"{base}/query?{qs}", timeout=40, retries=4)
                batch = d.get("features") or []
                if not batch:
                    break
                feats_all.extend(batch)
                offset += len(batch)
                if not d.get("exceededTransferLimit") and len(batch) < page_sz:
                    break

            att_by_oid = {}
            if mode == "att" and feats_all:
                oids = [
                    str(f["attributes"]["OBJECTID"])
                    for f in feats_all
                    if (f.get("attributes") or {}).get("OBJECTID") is not None
                ]

                def query_att_chunk(id_list: list[str]):
                    if not id_list:
                        return {}
                    chunk = ",".join(id_list)
                    try:
                        ad = _fetch_json_app(
                            f"{base}/queryAttachments?objectIds={chunk}&f=json",
                            timeout=20,
                            retries=2,
                        )
                    except Exception:
                        if len(id_list) > 20:
                            mid = len(id_list) // 2
                            res = {}
                            res.update(query_att_chunk(id_list[:mid]))
                            res.update(query_att_chunk(id_list[mid:]))
                            return res
                        return {}
                    found = {}
                    for grp in ad.get("attachmentGroups") or []:
                        poid = grp.get("parentObjectId")
                        for info in grp.get("attachmentInfos") or []:
                            ct = str(info.get("contentType") or "").lower().split(";")[0].strip()
                            aname = str(info.get("name") or "")
                            if ct in _VALID_IMG_CT or (not ct and _VALID_IMG_EXT_RE.search(aname)):
                                found[poid] = (info.get("id"), aname)
                                break
                    return found

                chunks = [oids[i : i + 40] for i in range(0, len(oids), 40)]
                with ThreadPoolExecutor(max_workers=2) as apool:
                    for found in apool.map(query_att_chunk, chunks):
                        att_by_oid.update(found)

            out = []
            for f in feats_all:
                g = f.get("geometry") or {}
                a = f.get("attributes") or {}
                x = g.get("x")
                y = g.get("y")
                oid = a.get("OBJECTID")
                if x is None or y is None or oid is None:
                    continue
                if mode == "pic":
                    pic = str(a.get("PICTURE") or "").strip()
                    if not pic:
                        continue
                    aname = ""
                else:
                    att = att_by_oid.get(oid)
                    if not att:
                        continue
                    aid, aname = att
                    pic = f"att:{svc}/MapServer/{lid}/{oid}/attachments/{aid}"
                out.append(
                    {
                        "svc": svc,
                        "lid": lid,
                        "cnty": county,
                        "ln": lname,
                        "oid": oid,
                        "ref": clean_str(a.get("HC_REF") or a.get("ORIG_REF"), max_len=40),
                        "t": clean_str(a.get("TITLE") or a.get("ORIG_TITLE"), max_len=160),
                        "desc": clean_str(a.get("DESCRIPTION") or a.get("ORIG_DESC"), max_len=210),
                        "au": clean_str(a.get("ASSET_AUTHOR") or a.get("SUBMITTER_ORG"), max_len=70),
                        "dt": clean_str(a.get("ASSET_DATE"), max_len=32),
                        "an": clean_str(a.get("ATTACHMENT_NAME") or aname, max_len=90),
                        "pic": pic,
                        "lat": round(float(y), 6),
                        "lng": round(float(x), 6),
                    }
                )
            if lcache:
                lcache.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
            print(f"  KYP West {county:21s} L{lid:2d} ({lname:25s}): {len(out):5,} photos", flush=True)
            return out

        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = [pool.submit(fetch_county_layer, cfg) for cfg in KYPWEST_LAYERS]
            for fut in as_completed(futs):
                records.extend(fut.result())

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen_pics = set()
    seen_ids = set()

    for r in records:
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None:
            continue
        if not (50.65 <= lat <= 52.15 and -3.90 <= lng <= -1.45):
            continue

        pic = str(r.get("pic") or "").strip()
        if not pic:
            continue
        if pic.startswith("att:"):
            rule_key = "att"
            img_key = pic[4:]
        else:
            if pic.lower().startswith("http://"):
                pic = "https://" + pic[7:]
            pic_enc = urllib.parse.quote(urllib.parse.unquote(pic), safe=":/?#[]@!$&'()*+,;=-._~")
            if _BAD_IMG_EXT_RE.search(pic_enc.split("?")[0]):
                continue
            if pic_enc.startswith("https://maps.bristol.gov.uk/her_pc/"):
                rule_key = None
                img_key = pic_enc[len("https://maps.bristol.gov.uk/her_pc/") :]
            elif pic_enc.startswith("https://"):
                rule_key = "https"
                img_key = pic_enc[8:]
            else:
                continue

        dedup_k = f"{rule_key or 'd'}:{img_key}"
        if dedup_k in seen_pics:
            continue
        seen_pics.add(dedup_k)

        raw_t = _strip_html(r.get("t"))
        desc = _strip_html(r.get("desc"))
        if raw_t:
            title = clean_str(raw_t, max_len=150)
        elif desc:
            first_sent = re.split(r"(?<=[.!?])\s+|\n", desc, maxsplit=1)[0].strip()
            title = clean_str(first_sent or desc, max_len=125)
        else:
            title = f"{r.get('cnty') or 'West of England'} Archive #{r.get('oid')}"

        raw_dt = clean_str(r.get("dt"), max_len=24)
        if raw_dt.lower() in ("?", "??", "unknown", "undated", "n/a", "none", "-", "not known"):
            raw_dt = ""
        year = (
            extract_year(raw_dt)
            or extract_year_from_title(title)
            or extract_year(desc)
            or extract_year(r.get("an"))
        )
        if year and year > 2005:
            continue
        year_label = raw_dt or (str(year) if year else "Historic")

        pid = clean_str(r.get("ref"), max_len=36) or f"{r.get('svc')[:4]}_{r.get('lid')}_{r.get('oid')}"
        if pid in seen_ids:
            pid = f"{pid}_{r.get('lid')}_{r.get('oid')}"
        if pid in seen_ids:
            continue
        seen_ids.add(pid)

        county = r.get("cnty") or "West of England"
        notes_parts = [f"{county}, England", r.get("ln") or "Know Your Place"]
        au = _strip_html(r.get("au"))
        if au and not au.isdigit():
            notes_parts.append(clean_str(au, max_len=65))
        desc_short = clean_str(desc, max_len=115)
        if desc_short and desc_short.lower() != title.lower() and not desc_short.lower().startswith(title.rstrip("…").lower()):
            notes_parts.append(desc_short)
        notes = clean_str(" · ".join(notes_parts), max_len=185)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1200, 900, img_key, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "kypwest",
        "title": "Know Your Place — West of England Historic Archives",
        "shortTitle": "Know Your Place (West of England)",
        "badge": "KYPW",
        "city": "Bath, Somerset, Gloucestershire, Wiltshire & North/South Glos, UK",
        "sourceUrl": "https://www.kypwest.org.uk/",
        "publisher": "Know Your Place West of England Partner Councils & Heritage Archives",
        "rights": (
            "Geolocated historical photographs, postcards, and archival drawings across Bath & North East Somerset, "
            "Somerset, Gloucestershire, Wiltshire, North Somerset, and South Gloucestershire via Know Your Place West of England."
        ),
        "center": [51.3811, -2.359],
        "zoom": 9,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://maps.bristol.gov.uk/her_pc/{v}",
                "preview": "https://maps.bristol.gov.uk/her_pc/{v}",
                "full": "https://maps.bristol.gov.uk/her_pc/{v}",
                "page": "https://www.kypwest.org.uk/",
            },
            "att": {
                "thumb": f"{KYPWEST_BASE_URL}/{{v}}",
                "preview": f"{KYPWEST_BASE_URL}/{{v}}",
                "full": f"{KYPWEST_BASE_URL}/{{v}}",
                "page": "https://www.kypwest.org.uk/",
            },
            "https": {
                "thumb": "https://{v}",
                "preview": "https://{v}",
                "full": "https://{v}",
                "page": "https://www.kypwest.org.uk/",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 29. Archives Départementales des Hauts-de-Seine — Vintage Postcards (Paris)
# ---------------------------------------------------------------------------
def build_hautsdeseine(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[29/30] Building Archives des Hauts-de-Seine — Greater Paris Vintage Postcards ...", flush=True)
    export_url = (
        f"{HAUTSDESEINE_ODS_BASE}/exports/jsonl?"
        + urllib.parse.urlencode(
            {
                "select": "identifiant,commune,titre,date,themes_associes,localisation,geo_point_2d,fichier_image",
                "where": "geo_point_2d is not null and fichier_image is not null",
            }
        )
    )
    raw_bytes = fetch_bytes(
        export_url,
        raw_cache / "hautsdeseine_exports.jsonl" if raw_cache else None,
        timeout=120,
    )

    buckets = defaultdict(list)
    seen = set()
    total_raw = 0
    for line in raw_bytes.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        total_raw += 1

        gp = rec.get("geo_point_2d")
        fi = rec.get("fichier_image")
        if not isinstance(gp, dict) or not isinstance(fi, dict):
            continue
        img_id = str(fi.get("id") or "").strip()
        if not re.fullmatch(r"[a-f0-9]{16,64}", img_id):
            continue
        try:
            lat = round(float(gp.get("lat")), 6)
            lng = round(float(gp.get("lon")), 6)
        except Exception:
            continue
        if not (48.65 <= lat <= 49.05 and 2.00 <= lng <= 2.55):
            continue

        pid = clean_str(rec.get("identifiant"), max_len=36) or img_id[:16]
        if pid in seen:
            pid = f"{pid}_{img_id[:6]}"
        if pid in seen:
            continue

        commune = clean_str(rec.get("commune"), max_len=55)
        loc_str = clean_str(rec.get("localisation"), max_len=90)
        if re.match(r"^-?\d+\.\d+\s*,\s*-?\d+\.\d+$", loc_str):
            loc_str = ""
        titre = clean_str(rec.get("titre"), max_len=155)
        theme = clean_str(rec.get("themes_associes"), max_len=75)
        title = titre or loc_str or (f"{commune} — Carte postale {pid}" if commune else f"Hauts-de-Seine {pid}")

        raw_dt = clean_str(rec.get("date"), max_len=24)
        year = extract_year(raw_dt) or extract_year_from_title(title)
        if year and year > 2005:
            continue
        year_label = raw_dt if (raw_dt and raw_dt.lower() not in ("s.d.", "s.d", "sans date", "?", "none")) else (str(year) if year else "Early 1900s")

        loc_prefix = f"{commune} (Greater Paris)" if commune else "Hauts-de-Seine (Greater Paris)"
        notes_parts = [loc_prefix]
        if loc_str and loc_str.lower() not in title.lower():
            notes_parts.append(loc_str)
        if theme:
            notes_parts.append(theme.replace(">", " / "))
        notes_parts.append("Archives des Hauts-de-Seine (Licence Ouverte)")
        notes = clean_str(" · ".join(notes_parts), max_len=185)

        w = int(fi.get("width") or 1600)
        h = int(fi.get("height") or 1050)
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, w, h, img_id, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "hautsdeseine",
        "title": "Archives des Hauts-de-Seine — Greater Paris Vintage Postcards",
        "shortTitle": "Hauts-de-Seine (Greater Paris)",
        "badge": "HDS",
        "city": "36 Greater Paris Communes (Hauts-de-Seine), France",
        "sourceUrl": "https://opendata.hauts-de-seine.fr/explore/dataset/fr-229200506-cartes-postales/information/",
        "publisher": "Archives Départementales des Hauts-de-Seine (Licence Ouverte / Etalab)",
        "rights": (
            "Geolocated vintage postcards (1900–1960) across 36 Greater Paris communes published by the "
            "Archives Départementales des Hauts-de-Seine under Licence Ouverte (Etalab)."
        ),
        "center": [48.842, 2.248],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_raw, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{HAUTSDESEINE_ODS_BASE}/files/{{v}}/300",
                "preview": f"{HAUTSDESEINE_ODS_BASE}/files/{{v}}",
                "full": f"{HAUTSDESEINE_ODS_BASE}/files/{{v}}",
                "page": "https://opendata.hauts-de-seine.fr/explore/dataset/fr-229200506-cartes-postales/table/?q={id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 30. Fonds Pochard — Stereoscopic Glass Plates of France (1903–1943)
# ---------------------------------------------------------------------------
def build_fondspochard(out_dir: Path, raw_cache: Path | None) -> dict:
    print("[30/30] Building Fonds Pochard — Stereoscopic Glass Plates of France (1903–1943) ...", flush=True)
    export_url = (
        f"{FONDSPOCHARD_ODS_BASE}/exports/jsonl?"
        + urllib.parse.urlencode(
            {
                "select": "id,cote,titre,sujet_final,ville,dpt,reg,pays,date,geo_point,latitude,longitude,file",
                "where": "geo_point is not null and file is not null",
            }
        )
    )
    raw_bytes = fetch_bytes(
        export_url,
        raw_cache / "fondspochard_exports.jsonl" if raw_cache else None,
        timeout=90,
    )

    buckets = defaultdict(list)
    seen = set()
    total_raw = 0
    for line in raw_bytes.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        total_raw += 1

        fi = rec.get("file")
        if not isinstance(fi, dict):
            continue
        img_id = str(fi.get("id") or "").strip()
        if not re.fullmatch(r"[a-f0-9]{16,64}", img_id):
            continue
        gp = rec.get("geo_point")
        try:
            if isinstance(gp, dict) and gp.get("lat") is not None:
                lat = round(float(gp["lat"]), 6)
                lng = round(float(gp["lon"]), 6)
            else:
                lat = round(float(rec.get("latitude")), 6)
                lng = round(float(rec.get("longitude")), 6)
        except Exception:
            continue
        if not (35.0 <= lat <= 60.0 and -10.0 <= lng <= 25.0):
            continue

        pid = clean_str(rec.get("cote") or rec.get("id"), max_len=36) or img_id[:16]
        if pid in seen:
            pid = f"{pid}_{img_id[:6]}"
        if pid in seen:
            continue

        ville = clean_str(rec.get("ville"), max_len=55)
        dpt = clean_str(rec.get("dpt"), max_len=45)
        reg = clean_str(rec.get("reg"), max_len=45)
        pays = clean_str(rec.get("pays"), max_len=35) or "France"
        titre = clean_str(rec.get("titre"), max_len=145)
        sujet = clean_str(rec.get("sujet_final"), max_len=55)

        if titre and ville and ville.lower() not in titre.lower() and len(titre) < 50:
            title = clean_str(f"{ville} — {titre}", max_len=155)
        else:
            title = titre or (f"{ville} ({dpt or pays})" if ville else f"Fonds Pochard {pid}")

        raw_dt = clean_str(rec.get("date"), max_len=24)
        year = extract_year(raw_dt) or extract_year_from_title(title)
        if year and year > 2005:
            continue
        if raw_dt and raw_dt.lower() not in ("s.d.", "s.d", "sans date", "?", "none"):
            year_label = raw_dt
        elif year:
            year_label = str(year)
        else:
            year_label = "1903–1943"

        place_bits = [p for p in (ville, reg or dpt, pays) if p]
        place = ", ".join(dict.fromkeys(place_bits)) or "France"
        notes_parts = [place]
        if sujet:
            notes_parts.append(sujet)
        notes_parts.append("Fonds Pochard Stereoscopic Glass Plates (CC BY-NC-SA 4.0)")
        notes = clean_str(" · ".join(notes_parts), max_len=185)

        w = int(fi.get("width") or 2400)
        h = int(fi.get("height") or 1024)
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, w, h, img_id, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "fondspochard",
        "title": "Fonds Pochard — Stereoscopic Glass Plates of France (1903–1943)",
        "shortTitle": "Fonds Pochard (France 1903–1943)",
        "badge": "FR",
        "city": "Normandy, Brittany, Alps, Paris & All of France",
        "sourceUrl": "https://data.opendatasoft.com/explore/dataset/fonds-pochard@saint-maur/information/",
        "publisher": "Archives Municipales de Saint-Maur-des-Fossés — Fonds Pochard (CC BY-NC-SA 4.0)",
        "rights": (
            "Geolocated stereoscopic glass-plate photographs (1903–1943) across France and neighboring Europe from the "
            "Fonds Pochard collection, published by Archives Municipales de Saint-Maur-des-Fossés under CC BY-NC-SA 4.0."
        ),
        "center": [47.2, 2.2],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_raw, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{FONDSPOCHARD_ODS_BASE}/files/{{v}}/300",
                "preview": f"{FONDSPOCHARD_ODS_BASE}/files/{{v}}",
                "full": f"{FONDSPOCHARD_ODS_BASE}/files/{{v}}",
                "page": "https://data.opendatasoft.com/explore/dataset/fonds-pochard@saint-maur/table/?q={id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 35. University of Florida GeoPlan / UFDC — Historic Aerials of Florida (1937–1985)
# ---------------------------------------------------------------------------
FL_AERIALS_BASE = "https://services.arcgis.com/LBbVDC0hKPAnLRpO/arcgis/rest/services/Historic_Aerials/FeatureServer"
FL_AERIALS_LAYERS = [
    (5, "1930s"),
    (4, "1940s"),
    (3, "1950s"),
    (2, "1960s"),
    (1, "1970s"),
    (0, "1980s"),
]
_FL_UFDC_IMG_PREFIX = "https://ufdcimages.uflib.ufl.edu/"
_FL_UFDC_VIEWER_PREFIX = "https://ufdc.ufl.edu/"


def _fetch_arcgis_layer_all(
    layer_url: str,
    where: str,
    out_fields: str,
    order_field: str = "OBJECTID",
    page_size: int = 2000,
    label: str = "ArcGIS",
) -> list[dict]:
    """Paginate an ArcGIS FeatureServer/MapServer layer cleanly with retries."""
    features = []
    offset = 0
    while True:
        params = urllib.parse.urlencode(
            {
                "where": where,
                "outFields": out_fields,
                "outSR": "4326",
                "orderByFields": f"{order_field} ASC",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_size),
                "f": "json",
            }
        )
        url = f"{layer_url}/query?{params}"
        data = None
        last_err = None
        for attempt in range(4):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if "error" in data:
                    raise RuntimeError(str(data["error"]))
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (2**attempt))
        if data is None:
            raise RuntimeError(f"{label} fetch failed at offset {offset}: {last_err}")
        batch = data.get("features") or []
        if not batch:
            break
        features.extend(batch)
        if len(features) % 10000 < len(batch) or len(batch) < page_size:
            print(f"    [{label}] fetched {len(features):,} rows...", flush=True)
        if len(batch) < page_size and not data.get("exceededTransferLimit"):
            break
        offset += len(batch)
        time.sleep(0.05)
    return features


def build_floridaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[35/40] Building University of Florida GeoPlan — Historic Aerials of Florida (1937–1985)...", flush=True)
    layer_cache_dir = (raw_cache / "floridaaerials_layers") if raw_cache else None
    if layer_cache_dir:
        layer_cache_dir.mkdir(parents=True, exist_ok=True)

    all_features = []
    out_fields = "OBJECTID,FNAME3,FLT_CNTY,FLT_YR,FLT_NUM_TEXT,FLT_NUM,TILE_NUM,VIEWER,JPEGS,LAT_DD,LONG_DD"

    def load_layer(cfg):
        lid, decade_lbl = cfg
        cfile = (layer_cache_dir / f"fl_L{lid}_{decade_lbl}.json") if layer_cache_dir else None
        if cfile and cfile.exists():
            rows = json.loads(cfile.read_text(encoding="utf-8"))
            print(f"  Using cached FL {decade_lbl} (L{lid}): {len(rows):,} features", flush=True)
            return rows
        rows = _fetch_arcgis_layer_all(
            f"{FL_AERIALS_BASE}/{lid}",
            where="JPEGS IS NOT NULL",
            out_fields=out_fields,
            order_field="OBJECTID",
            page_size=2000,
            label=f"FL {decade_lbl}",
        )
        if cfile:
            cfile.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        return rows

    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [pool.submit(load_layer, cfg) for cfg in FL_AERIALS_LAYERS]
        for fut in as_completed(futs):
            all_features.extend(fut.result())

    buckets = defaultdict(list)
    seen = set()
    for ft in all_features:
        attrs = ft.get("attributes") or {}
        geom = ft.get("geometry") or {}
        jpg_url = str(attrs.get("JPEGS") or "").strip()
        if not jpg_url.startswith(_FL_UFDC_IMG_PREFIX):
            continue
        jpg_rel = jpg_url[len(_FL_UFDC_IMG_PREFIX) :]
        if "|" in jpg_rel or " " in jpg_rel:
            continue

        viewer_url = str(attrs.get("VIEWER") or "").strip()
        viewer_rel = viewer_url[len(_FL_UFDC_VIEWER_PREFIX) :] if viewer_url.startswith(_FL_UFDC_VIEWER_PREFIX) else ""

        x = geom.get("x")
        y = geom.get("y")
        if x is None or y is None:
            x = attrs.get("LONG_DD")
            y = attrs.get("LAT_DD")
        if x is None or y is None:
            continue
        try:
            lat = round(float(y), 6)
            lng = round(float(x), 6)
        except Exception:
            continue
        if not (24.0 <= lat <= 31.2 and -87.8 <= lng <= -79.8):
            continue

        yr_raw = attrs.get("FLT_YR")
        year = None
        if isinstance(yr_raw, (int, float)) and 1930 <= int(yr_raw) <= 2004:
            year = int(yr_raw)
        else:
            year = extract_year(str(yr_raw or ""))
        if year is not None and year > 2004:
            continue
        year_label = str(year) if year else "Historic"

        fname = str(attrs.get("FNAME3") or "").strip()
        pid = fname or f"fl_{attrs.get('OBJECTID')}"
        if pid in seen:
            continue

        # Prefer compact template when JPEG ends with /{fname}.jpg and viewer ends with ?file={fname}
        rule_key = None
        expected_tail = f"/{pid}.jpg"
        viewer_file_tail = f"?file={pid}"
        if jpg_rel.endswith(expected_tail) and viewer_rel.endswith(viewer_file_tail):
            dir_part = jpg_rel[: -len(expected_tail)]
            viewer_part = viewer_rel[: -len(viewer_file_tail)]
            img_key = f"{dir_part}|{viewer_part}"
        elif jpg_rel.lower().endswith(".jpg"):
            base_no_ext = jpg_rel[:-4]
            img_key = f"{base_no_ext}|{viewer_rel}"
            rule_key = "raw"
        else:
            continue

        county_raw = str(attrs.get("FLT_CNTY") or "").strip()
        county = county_raw.title().replace("Dade", "Miami-Dade") if county_raw else "Florida"
        if county.startswith("St "):
            county = "St. " + county[3:]
        elif county == "Desoto":
            county = "DeSoto"
        flt_num = str(attrs.get("FLT_NUM_TEXT") or attrs.get("FLT_NUM") or "").strip()
        tile_num = str(attrs.get("TILE_NUM") or "").strip()
        parts = [f"{county} County Aerial"]
        if flt_num and flt_num != "0":
            parts.append(f"Flight {flt_num}")
        if tile_num:
            parts.append(f"Tile {tile_num}")
        title = clean_str(" — ".join(parts), max_len=140)
        notes = clean_str(
            f"{county} County, FL · USDA Aerial ({year_label}) · UFDC / GeoPlan · Public Domain",
            max_len=145,
        )

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 630, 630, img_key, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "floridaaerials",
        "title": "University of Florida GeoPlan — Historic Aerials of Florida (1937–1985)",
        "shortTitle": "Florida Historic Aerials (UFDC)",
        "badge": "FL",
        "city": "All 67 Counties of Florida, USA",
        "sourceUrl": "https://ufdc.ufl.edu/collections/aerials",
        "publisher": "University of Florida George A. Smathers Libraries (UFDC) & UF GeoPlan Center (USDA Public Domain)",
        "rights": (
            "Geolocated historical USDA aerial photographs (1937–1985) covering all 67 Florida counties, digitized by the "
            "University of Florida George A. Smathers Libraries Map & Imagery Library and indexed by the UF GeoPlan Center. "
            "Public Domain (U.S. federal USDA photography)."
        ),
        "center": [27.95, -82.45],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(all_features), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://ufdcimages.uflib.ufl.edu/{v0}/{id}thm.jpg",
                "preview": "https://ufdcimages.uflib.ufl.edu/{v0}/{id}.jpg",
                "full": "https://ufdcimages.uflib.ufl.edu/{v0}/{id}.jpg",
                "page": "https://ufdc.ufl.edu/{v1}?file={id}",
            },
            "raw": {
                "thumb": "https://ufdcimages.uflib.ufl.edu/{v0}thm.jpg",
                "preview": "https://ufdcimages.uflib.ufl.edu/{v0}.jpg",
                "full": "https://ufdcimages.uflib.ufl.edu/{v0}.jpg",
                "page": "https://ufdc.ufl.edu/{v1}",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 36. Retrolens New Zealand — LINZ Historic Aerial Archive (1936–1949)
# ---------------------------------------------------------------------------
RETROLENS_URL = "https://services1.arcgis.com/ligOmcZkuYGDjlNm/arcgis/rest/services/Retrolens_Refresh_Data/FeatureServer/0"


def build_retrolens(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[36/40] Building Retrolens New Zealand — LINZ Historic Aerial Archive (1936–1949)...", flush=True)
    cache_file = (raw_cache / "retrolens_30s40s_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        features = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        features = _fetch_arcgis_layer_all(
            RETROLENS_URL,
            where="Scanned='Y' AND Released_Filename IS NOT NULL AND Decade IN ('1930s','1940s')",
            out_fields="OBJECTID,sufi,Survey,Run,Photo_Number,Date,Decade,Region,Altitude,Scale,Camera,Photo_Type,Released_Filename,Photo_Centre_Lat,Photo_Centre_Long",
            order_field="OBJECTID",
            page_size=2000,
            label="Retrolens NZ 1936-1949",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(features, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    epoch = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)

    for ft in features:
        attrs = ft.get("attributes") or {}
        geom = ft.get("geometry") or {}
        survey = str(attrs.get("Survey") or "").strip()
        rel_fn = str(attrs.get("Released_Filename") or "").strip()
        if not survey or not rel_fn or "|" in rel_fn or " " in rel_fn:
            continue

        pid = str(attrs.get("sufi") or rel_fn or attrs.get("OBJECTID") or "").strip()
        if not pid or pid in seen:
            continue

        x = geom.get("x")
        y = geom.get("y")
        if x is None or y is None:
            x = attrs.get("Photo_Centre_Long")
            y = attrs.get("Photo_Centre_Lat")
        if x is None or y is None:
            continue
        try:
            lat = round(float(y), 6)
            lng = round(float(x), 6)
        except Exception:
            continue
        if not (-48.0 <= lat <= -33.5 and 165.0 <= lng <= 179.5):
            continue

        dt_ms = attrs.get("Date")
        year = None
        year_label = str(attrs.get("Decade") or "1940s")
        if isinstance(dt_ms, (int, float)):
            try:
                dt = epoch + datetime.timedelta(milliseconds=float(dt_ms))
                if 1930 <= dt.year <= 2004:
                    year = dt.year
                    year_label = dt.strftime("%Y-%m-%d")
            except Exception:
                pass
        if year is None:
            year = extract_year(year_label)
        if year is not None and year > 2004:
            continue

        region = clean_str(attrs.get("Region"), max_len=45) or "New Zealand"
        run = str(attrs.get("Run") or "").strip()
        pno = str(attrs.get("Photo_Number") or "").strip()
        title = clean_str(f"{region} — Survey SN{survey}, Run {run}, Frame {pno}", max_len=145)

        notes_parts = [f"{region}, New Zealand" if region.lower() != "new zealand" else "New Zealand"]
        scale = attrs.get("Scale")
        alt = attrs.get("Altitude")
        if isinstance(scale, (int, float)) and scale > 0:
            notes_parts.append(f"Scale 1:{int(scale):,}")
        if isinstance(alt, (int, float)) and alt > 0:
            notes_parts.append(f"Alt {int(alt):,} ft")
        cam = clean_str(attrs.get("Camera"), max_len=35)
        if cam:
            notes_parts.append(cam)
        notes_parts.append("Retrolens · LINZ CC-BY 3.0 NZ")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        img_key = f"{survey}|{rel_fn}"
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 2275, 2275, img_key, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "retrolens",
        "title": "Retrolens New Zealand — LINZ Historic Aerial Archive (1936–1949)",
        "shortTitle": "Retrolens NZ (1936–1949 Aerials)",
        "badge": "RLNZ",
        "city": "All 16 Regions of New Zealand",
        "sourceUrl": "https://retrolens.co.nz/",
        "publisher": "Land Information New Zealand (LINZ) & Local Government Geospatial Alliance (Retrolens)",
        "rights": (
            "Geolocated historical Crown aerial survey photographs (1936–1949) covering all 16 regions of New Zealand, "
            "sourced from Retrolens (retrolens.co.nz) and licensed by Toitū Te Whenua Land Information New Zealand "
            "under Creative Commons Attribution 3.0 New Zealand (CC-BY 3.0 NZ)."
        ),
        "center": [-41.3, 173.2],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(features), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://files.interpret.co.nz/Retrolens/Imagery/SN{v0}/{v1}/thumbnail.jpg",
                "preview": "https://files.interpret.co.nz/Retrolens/Imagery/SN{v0}/{v1}/Med.jpg",
                "full": "https://files.interpret.co.nz/Retrolens/Imagery/SN{v0}/{v1}/Med.jpg",
                "page": "https://retrolens.co.nz/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 37. National Library of New Zealand — Alexander Turnbull Library (via DigitalNZ)
# ---------------------------------------------------------------------------
DIGITALNZ_API_URL = "https://api.digitalnz.org/v3/records.json"
NATLIBNZ_SLICES = (
    [("decade", str(d)) for d in (1860, 1880, 1890, 1900, 1910, 1920, 1930, 1940)]
    + [("year", str(y)) for y in range(1950, 1960)]
    + [("decade", str(d)) for d in (1960, 1970, 1980, 1990)]
)
_NLNZ_PID_RE = re.compile(r"dps_pid=(IE\d+)")


def _fetch_digitalnz_slice(kind: str, val: str) -> list[dict]:
    out = []
    page = 1
    while page <= 100:
        params = [
            ("and[category][]", "Images"),
            ("and[usage][]", "Share"),
            ("and[content_partner][]", "Alexander Turnbull Library"),
            (f"and[{kind}][]", val),
            ("geo_bbox", "-34.0,165.0,-47.5,179.5"),
            ("per_page", "100"),
            ("page", str(page)),
            (
                "fields",
                "id,title,display_date,date,creator,collection,locations,large_thumbnail_url,landing_url",
            ),
        ]
        url = f"{DIGITALNZ_API_URL}?{urllib.parse.urlencode(params)}"
        data = None
        last_err = None
        for attempt in range(4):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                break
            except Exception as exc:
                last_err = exc
                time.sleep(0.8 * (2**attempt))
        if data is None:
            print(f"    DigitalNZ [{kind}={val}] stopped at page={page}: {last_err}", flush=True)
            break
        search = data.get("search") or {}
        batch = search.get("results") or []
        if not batch:
            break
        out.extend(batch)
        total = int(search.get("result_count") or 0)
        if len(out) >= total or len(batch) < 100:
            break
        page += 1
        time.sleep(0.3)
    print(f"  DigitalNZ ATL [{kind}={val:4s}]: {len(out):5,} records", flush=True)
    return out


def build_natlibnz(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[37/40] Building National Library of New Zealand — Alexander Turnbull Library...", flush=True)
    parts_dir = (raw_cache / "natlibnz_parts") if raw_cache else None
    if parts_dir:
        parts_dir.mkdir(parents=True, exist_ok=True)

    def load_slice(cfg):
        kind, val = cfg
        cfile = (parts_dir / f"atl_{kind}_{val}.json") if parts_dir else None
        if cfile and cfile.exists():
            rows = json.loads(cfile.read_text(encoding="utf-8"))
            print(f"  DigitalNZ ATL [{kind}={val:4s}]: {len(rows):5,} records (cached)", flush=True)
            return rows
        rows = _fetch_digitalnz_slice(kind, val)
        if cfile:
            cfile.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        return rows

    all_rows = []
    with ThreadPoolExecutor(max_workers=1) as pool:
        futs = [pool.submit(load_slice, cfg) for cfg in NATLIBNZ_SLICES]
        for fut in as_completed(futs):
            all_rows.extend(fut.result())

    buckets = defaultdict(list)
    seen = set()
    for r in all_rows:
        rid = str(r.get("id") or "").strip()
        if not rid or rid in seen:
            continue

        lg = str(r.get("large_thumbnail_url") or "")
        m_pid = _NLNZ_PID_RE.search(lg)
        if not m_pid:
            continue
        dps_pid = m_pid.group(1)

        lat = lng = None
        placename = ""
        for loc in r.get("locations") or []:
            if loc.get("lat") is not None and loc.get("lng") is not None:
                try:
                    la = round(float(loc["lat"]), 6)
                    lo = round(float(loc["lng"]), 6)
                except Exception:
                    continue
                if -48.0 <= la <= -33.5 and 165.0 <= lo <= 179.5:
                    lat, lng = la, lo
                    placename = clean_str(loc.get("placename"), max_len=65)
                    break
        if lat is None or lng is None:
            continue

        title = clean_str(r.get("title"), max_len=155) or (f"{placename} — Alexander Turnbull Library" if placename else f"Alexander Turnbull Library #{rid}")

        disp_dt = clean_str(r.get("display_date"), max_len=36)
        year = extract_year(disp_dt)
        if year is None:
            for d_item in r.get("date") or []:
                year = extract_year(str(d_item))
                if year:
                    break
        if year is None:
            year = extract_year_from_title(title)
        if year is not None and year > 2004:
            continue
        year_label = disp_dt if disp_dt and len(disp_dt) <= 28 else (str(year) if year else "Historic")

        creators = [
            clean_str(c, max_len=55)
            for c in (r.get("creator") or [])
            if c and clean_str(c, max_len=55).lower() not in (
                "not specified", "unknown", "photographer unknown", "unidentified", "anonymous", "none",
            )
        ]
        colls = [clean_str(c, max_len=60) for c in (r.get("collection") or []) if c and c not in ("TAPUHI", "Photographic Archive")]
        notes_parts = []
        if placename and not placename.lower().endswith("new zealand"):
            notes_parts.append(f"{placename}, New Zealand")
        elif placename:
            notes_parts.append(placename)
        else:
            notes_parts.append("New Zealand")
        if creators:
            notes_parts.append(creators[0])
        elif colls:
            notes_parts.append(colls[0])
        notes_parts.append("Alexander Turnbull Library (NLNZ)")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(rid)
        buckets[(lat, lng)].append([rid, title, year_label, year, notes, 700, 525, dps_pid, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "natlibnz",
        "title": "National Library of New Zealand — Alexander Turnbull Library (1860s–1990s)",
        "shortTitle": "National Library NZ (Turnbull)",
        "badge": "NLNZ",
        "city": "Auckland, Wellington, Christchurch & All New Zealand",
        "sourceUrl": "https://natlib.govt.nz/",
        "publisher": "Alexander Turnbull Library, National Library of New Zealand Te Puna Mātauranga o Aotearoa (via DigitalNZ)",
        "rights": (
            "Open-share historical photographs (1860s–1990s), including the Whites Aviation nationwide collection and "
            "Alexander Turnbull Library archival photographs across New Zealand, indexed via the DigitalNZ Open API "
            "(usage: Share). See each linked National Library record for exact credit and terms."
        ),
        "center": [-41.2, 174.0],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(all_rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://ndhadeliver.natlib.govt.nz/NLNZStreamGate/get?dps_pid={v}",
                "preview": "https://ndhadeliver.natlib.govt.nz/NLNZStreamGate/get?dps_pid={v}",
                "full": "https://ndhadeliver.natlib.govt.nz/NLNZStreamGate/get?dps_pid={v}",
                "page": "https://natlib.govt.nz/records/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 38. Geograph Britain & Ireland — Vintage Street Archive (1900–1989)
# ---------------------------------------------------------------------------
GEOGRAPH_YEARS = [str(y) for y in range(1950, 1983)]
_GEOGRAPH_SUFFIX_RE = re.compile(r"\s*[-–]\s*geograph\.org\.uk\s*[-–]\s*\d+\s*$", re.I)


def build_geographhistoric(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[38/40] Building Geograph Britain & Ireland — Vintage Street Archive (1900–1989)...", flush=True)
    parts_dir = (raw_cache / "geographhistoric_parts") if raw_cache else None
    if parts_dir:
        parts_dir.mkdir(parents=True, exist_ok=True)

    def load_year(yr: str) -> list[dict]:
        cfile = (parts_dir / f"geograph_{yr}.json") if parts_dir else None
        if cfile and cfile.exists():
            rows = json.loads(cfile.read_text(encoding="utf-8"))
            print(f"  Commons [Geograph {yr}]: {len(rows):5,} geolocated files (cached)", flush=True)
            return rows
        q = f'filetype:bitmap nearcoord:1000km,54,-2 hastemplate:"Geograph" "{yr}"'
        rows = _fetch_commons_search(q, f"Geograph {yr}", max_results=1200)
        if cfile:
            cfile.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        return rows

    by_pid = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [pool.submit(load_year, yr) for yr in GEOGRAPH_YEARS]
        for fut in as_completed(futs):
            for row in fut.result():
                pid = row["pid"]
                if pid not in by_pid:
                    by_pid[pid] = row

    buckets = defaultdict(list)
    seen = set()
    for r in by_pid.values():
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (49.0 <= lat <= 61.2 and -11.0 <= lng <= 2.2):
            continue

        # Gate 1 strict check: require an explicit pre-1990 DateTimeOriginal so contemporary photos are never admitted
        raw_dt = (r.get("dt") or "").strip()
        if not raw_dt or raw_dt.lower().startswith(("unknown", "undated")):
            continue
        year = extract_year(raw_dt)
        if year is None or not (1880 <= year <= 1989):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _GEOGRAPH_SUFFIX_RE.sub("", raw_t).strip(" -,;:")
        title = clean_str(raw_t, max_len=155) or f"Geograph Britain & Ireland #{pid}"

        year_label = raw_dt if len(raw_dt) <= 22 else str(year)
        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=35) or "CC BY-SA 2.0"
        notes_parts = ["Geograph Britain & Ireland"]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous"):
            notes_parts.append(art)
        notes_parts.append(lic)
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 800), int(r.get("h") or 600), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "geographhistoric",
        "title": "Geograph Britain & Ireland — Vintage Street Archive (1900–1989)",
        "shortTitle": "Geograph UK & Ireland (Pre-1990)",
        "badge": "GBI",
        "city": "England, Scotland, Wales & Northern Ireland",
        "sourceUrl": "https://www.geograph.org.uk/",
        "publisher": "Geograph Britain & Ireland Contributors (via Wikimedia Commons CC BY-SA 2.0)",
        "rights": (
            "Geolocated pre-1990 historical street, railway, harbour, townscape, and countryside photographs across "
            "Great Britain and Ireland from the Geograph Britain & Ireland project, licensed under Creative Commons "
            "Attribution-ShareAlike 2.0 (CC BY-SA 2.0) via Wikimedia Commons."
        ),
        "center": [54.4, -2.8],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(by_pid), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 39. Ville de Montréal — Historical Aerial Photo Archive (1930–2004)
# ---------------------------------------------------------------------------
MONTREAL_AERIALS_URL = "https://services1.arcgis.com/cDXczVv5LUqant4Y/arcgis/rest/services/phototheque/FeatureServer/0"
_MTL_VIGNETTE_RE = re.compile(r'src=["\']https?://depot\.ville\.montreal\.qc\.ca/geomatique/photo_aerienne/([^"\']+)["\']', re.I)


def build_montrealaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[39/40] Building Ville de Montréal — Historical Aerial Photo Archive (1930–2004)...", flush=True)
    cache_file = (raw_cache / "montrealaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        features = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        features = _fetch_arcgis_layer_all(
            MONTREAL_AERIALS_URL,
            where="vignette LIKE '%depot.ville.montreal.qc.ca%' AND annee >= '1930' AND annee <= '2004'",
            out_fields="FID,numero,annee,rouleau,ligne,photo,echelle,societe,date,bande_spec,vignette",
            order_field="FID",
            page_size=2000,
            label="Montréal 1930-2004",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(features, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for ft in features:
        attrs = ft.get("attributes") or {}
        geom = ft.get("geometry") or {}
        vig = str(attrs.get("vignette") or "")
        m_img = _MTL_VIGNETTE_RE.search(vig)
        if not m_img:
            continue
        rel_path = m_img.group(1).strip()
        fname_part = rel_path.rsplit("/", 1)[-1]
        if not rel_path.lower().endswith((".jpg", ".jpeg", ".png")) or len(fname_part) <= 4 or fname_part.startswith("."):
            continue

        rings = geom.get("rings") or []
        if not rings or not rings[0]:
            continue
        pts = rings[0]
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        if not pts:
            continue
        try:
            lng = round(sum(float(pt[0]) for pt in pts) / len(pts), 6)
            lat = round(sum(float(pt[1]) for pt in pts) / len(pts), 6)
        except Exception:
            continue
        if not (45.2 <= lat <= 45.85 and -74.1 <= lng <= -73.3):
            continue

        year = extract_year(str(attrs.get("annee") or attrs.get("date") or ""))
        if year is None or not (1930 <= year <= 2004) or year == 1993:
            # Ville de Montréal's 1993/vignette/ directory returns HTTP 404 upstream
            continue
        raw_dt = clean_str(attrs.get("date"), max_len=20)
        year_label = raw_dt if raw_dt and "?" not in raw_dt else str(year)

        numero = clean_str(attrs.get("numero"), max_len=45)
        pid = numero or f"mtl_{attrs.get('FID')}"
        if pid in seen:
            continue

        title = clean_str(f"Montréal Aerial Survey ({year}) — {numero}" if numero else f"Montréal Aerial Survey ({year})", max_len=145)
        notes_parts = ["Montréal, Québec, Canada"]
        echelle = str(attrs.get("echelle") or "").strip()
        if echelle and echelle.isdigit():
            notes_parts.append(f"Scale 1:{int(echelle):,}")
        soc = clean_str(attrs.get("societe"), max_len=45)
        if soc and soc.lower() not in ("inconnue", "inconnu", "unknown", "n/a", "none", "aucune"):
            notes_parts.append(soc)
        notes_parts.append("Ville de Montréal · CC-BY 4.0")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 600, 600, rel_path, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "montrealaerials",
        "title": "Ville de Montréal — Historical Aerial Photo Archive (1930–2004)",
        "shortTitle": "Montréal Historic Aerials (1930–2004)",
        "badge": "MTL",
        "city": "Montréal, Québec, Canada",
        "sourceUrl": "https://donnees.montreal.ca/dataset/vues-aeriennes-archives",
        "publisher": "Ville de Montréal — Division de la géomatique & Données Québec",
        "rights": (
            "Geolocated historical aerial photographs of Montréal (1930–2004, including the 1960s and Expo '67 eras) "
            "published by Ville de Montréal / Données Québec under Creative Commons Attribution 4.0 (CC-BY 4.0)."
        ),
        "center": [45.5088, -73.5878],
        "zoom": 11,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(features), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://depot.ville.montreal.qc.ca/geomatique/photo_aerienne/{v}",
                "preview": "https://depot.ville.montreal.qc.ca/geomatique/photo_aerienne/{v}",
                "full": "https://depot.ville.montreal.qc.ca/geomatique/photo_aerienne/{v}",
                "page": "https://donnees.montreal.ca/dataset/vues-aeriennes-archives",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 40. National Heritage Institute of Romania — Vintage Postcards (via Europeana)
# ---------------------------------------------------------------------------
def build_romaniapostcards(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[40/40] Building National Heritage Institute of Romania — Vintage Postcards...", flush=True)
    cache_file = (raw_cache / "romaniapostcards_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        raw_items = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        raw_items = _fetch_europeana_cursor(
            query="pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:*",
            qfs=[
                'DATA_PROVIDER:"National Heritage Institute, Bucharest"',
                "TYPE:IMAGE",
                "YEAR:[1840 TO 2004]",
            ],
            max_items=6000,
            label="Romania National Heritage Postcards",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_items, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    uri_param_re = re.compile(r"[?&]uri=([^&]+)")

    for it in raw_items:
        rec_id = str(it.get("id") or "").strip()
        pid = rec_id.lstrip("/")
        if not pid or pid in seen:
            continue

        coord = _pick_europeana_coord(it)
        if not coord:
            continue
        lat, lng = coord
        if not (43.0 <= lat <= 49.0 and 19.5 <= lng <= 30.5):
            continue

        prev_list = it.get("edmPreview") or []
        prev_url = str(prev_list[0]) if prev_list else ""
        m_uri = uri_param_re.search(prev_url)
        if not m_uri:
            continue
        enc_uri = m_uri.group(1)

        title_raw = (it.get("title") or [""])[0]
        title = clean_str(title_raw, max_len=155)
        place = _pick_europeana_place(it, "")
        if not title:
            title = f"{place} Vintage Postcard" if place else f"Romania Postcard #{pid}"

        year = None
        year_label = "Historic"
        for yv in it.get("year") or []:
            y = extract_year(yv)
            if y:
                year = y
                year_label = str(y)
                break
        if year is None:
            y2 = extract_year_from_title(title)
            if y2:
                year = y2
                year_label = str(y2)
        if year is not None and year > 2004:
            continue

        if place and place.lower() not in ("romania", "românia") and not place.lower().endswith(("romania", "românia")):
            notes_parts = [f"{place}, Romania"]
        elif place and place.lower() not in ("romania", "românia"):
            notes_parts = [place]
        else:
            notes_parts = ["Romania"]
        creator = clean_str((it.get("dcCreator") or [""])[0], max_len=55)
        if creator and not creator.startswith(("http://", "https://")) and creator.lower() not in ("unknown", "anonim", "necunoscut"):
            notes_parts.append(creator)
        notes_parts.append("National Heritage Institute, Bucharest (INP)")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 640, 420, enc_uri, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "romaniapostcards",
        "title": "National Heritage Institute of Romania — Vintage Postcards (1895–1965)",
        "shortTitle": "Romania Vintage Postcards (INP)",
        "badge": "RO",
        "city": "Bucharest, Timișoara, Arad, Cluj, Brașov, Constanța & Romania",
        "sourceUrl": "https://www.europeana.eu/en/search?query=DATA_PROVIDER%3A%22National%20Heritage%20Institute%2C%20Bucharest%22",
        "publisher": "National Heritage Institute, Bucharest (Institutul Național al Patrimoniului / CIMEC via Europeana)",
        "rights": (
            "Open-access historical Romanian postcards (1895–1965) published by the National Heritage Institute, Bucharest "
            "(Institutul Național al Patrimoniului) and aggregated via Europeana Open Access. See each linked Europeana "
            "record for exact institutional credit and license."
        ),
        "center": [45.94, 24.97],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(raw_items), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "preview": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "full": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "page": "https://www.europeana.eu/item/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 41. Geoscience Australia — Historical Aerial Photography (1928–1945, CC BY 4.0)
# ---------------------------------------------------------------------------
GA_HAP_LAYER_URL = (
    "https://services-ap1.arcgis.com/ypkPEy1AmwPKGNNv/arcgis/rest/services/"
    "HAP_DAA_DIST_Mar26_gdb/FeatureServer/0"
)
GA_HAP_STATES = {
    "1": "New South Wales",
    "2": "Victoria",
    "3": "Queensland",
    "4": "South Australia",
    "5": "Western Australia",
    "6": "Tasmania",
    "7": "Northern Territory",
    "8": "Australian Capital Territory",
    "11": "Papua New Guinea",
    "12": "Australian External Territories",
    "13": "Samoa",
    "14": "Tonga",
}
GA_HAP_SLICES = [
    ("1928_1939", "1928", "1939"),
    ("1940_1943", "1940", "1943"),
    ("1944_1945", "1944", "1945"),
]


def build_gaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[41/47] Building Geoscience Australia — Historical Aerial Photography (1928–1945)...", flush=True)
    parts_dir = (raw_cache / "gaaerials_parts") if raw_cache else None
    if parts_dir:
        parts_dir.mkdir(parents=True, exist_ok=True)

    out_fields = (
        "OBJECTID,FILM_NUMBER,RUN,FRAME,STATE,YEAR_START,CAMERA,"
        "AVE_HEIGHT,AVE_SCALE,FILM_FORM,PHOTO_SERIES,NAA_ITEM_ID,AWS_FOLDER,AWS_FILENAME"
    )

    def load_slice(cfg: tuple[str, str, str]) -> list[dict]:
        tag, y0, y1 = cfg
        cfile = (parts_dir / f"ga_hap_{tag}.json") if parts_dir else None
        if cfile and cfile.exists():
            rows = json.loads(cfile.read_text(encoding="utf-8"))
            print(f"  Using cached GA HAP {tag}: {len(rows):,} features", flush=True)
            return rows
        where = (
            f"SCANNED='1' AND AWS_FILENAME IS NOT NULL AND AWS_FOLDER IS NOT NULL "
            f"AND YEAR_START >= '{y0}' AND YEAR_START <= '{y1}'"
        )
        rows = _fetch_arcgis_layer_all(
            GA_HAP_LAYER_URL,
            where=where,
            out_fields=out_fields,
            order_field="OBJECTID",
            page_size=2000,
            label=f"GA HAP {y0}-{y1}",
        )
        if cfile:
            cfile.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        return rows

    all_features = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [pool.submit(load_slice, cfg) for cfg in GA_HAP_SLICES]
        for fut in as_completed(futs):
            all_features.extend(fut.result())

    buckets = defaultdict(list)
    seen = set()
    for ft in all_features:
        attrs = ft.get("attributes") or {}
        geom = ft.get("geometry") or {}
        x = geom.get("x")
        y = geom.get("y")
        if x is None or y is None:
            continue
        try:
            lng = round(float(x), 6)
            lat = round(float(y), 6)
        except Exception:
            continue
        if not (-55.0 <= lat <= 5.0 and (105.0 <= lng <= 180.0 or -180.0 <= lng <= -165.0)):
            continue

        folder = str(attrs.get("AWS_FOLDER") or "").strip().strip("/")
        fname = str(attrs.get("AWS_FILENAME") or "").strip().strip("/")
        if not folder or not fname:
            continue
        if fname.lower().endswith((".tif", ".tiff", ".jpg", ".jpeg")):
            fname = re.sub(r"\.(?:tiff?|jpe?g)$", "", fname, flags=re.I)

        year = extract_year(str(attrs.get("YEAR_START") or ""))
        if year is None or not (1925 <= year <= 1945):
            continue

        pid = fname
        if pid in seen:
            continue
        seen.add(pid)

        state_code = str(attrs.get("STATE") or "").strip()
        state_name = GA_HAP_STATES.get(state_code, "Australia")
        place = f"{state_name}, Australia" if state_name not in ("Australia", "Papua New Guinea", "Samoa", "Tonga") else state_name

        film = clean_str(attrs.get("FILM_NUMBER"), max_len=28)
        run = clean_str(attrs.get("RUN"), max_len=14)
        frame = clean_str(attrs.get("FRAME"), max_len=16)
        parts_t = [state_name]
        if film:
            parts_t.append(f"Film {film}")
        if run and run not in ("0", "None", "null"):
            parts_t.append(f"Run {run}")
        if frame:
            parts_t.append(f"Frame {frame}")
        title = clean_str(" — ".join(parts_t), max_len=140)

        notes_parts = [place]
        cam = clean_str(attrs.get("CAMERA"), max_len=30)
        if cam and cam.lower() not in ("unknown", "none", "null"):
            notes_parts.append(cam)
        alt = clean_str(attrs.get("AVE_HEIGHT"), max_len=18)
        if alt and alt.lower() not in ("unknown", "none", "null", "0"):
            notes_parts.append(f"Alt {alt}")
        notes_parts.append("Geoscience Australia · CC-BY 4.0")
        notes = clean_str(" · ".join(notes_parts), max_len=145)

        img_key = f"{folder}|{fname}"
        buckets[(lat, lng)].append([pid, title, str(year), year, notes, 1200, 1200, img_key, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "gaaerials",
        "title": "Geoscience Australia — Historical Aerial Photography (1928–1945)",
        "shortTitle": "Australia Historic Aerials (1928–1945)",
        "badge": "AU",
        "city": "All States & Territories, Australia",
        "sourceUrl": "https://aerialphotography-geoscience-au.hub.arcgis.com/",
        "publisher": "Geoscience Australia & National Archives of Australia (Commonwealth of Australia)",
        "rights": (
            "Geolocated historical Commonwealth aerial survey photographs (1928–1945) digitized by Geoscience Australia "
            "and the National Archives of Australia, licensed under Creative Commons Attribution 4.0 International (CC BY 4.0)."
        ),
        "center": [-26.5, 134.5],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(all_features), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://aerialphotography.ga.gov.au/Scanned/{v0}/Thumbnail/{v1}_thumbnail.jpg",
                "preview": "https://aerialphotography.ga.gov.au/Scanned/{v0}/Preview/{v1}_preview.jpg",
                "full": "https://aerialphotography.ga.gov.au/Scanned/{v0}/Preview/{v1}_preview.jpg",
                "page": "https://aerialphotography-geoscience-au.hub.arcgis.com/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 42. Cultural Heritage Agency of the Netherlands (RCE, 1860–2004, CC BY-SA 3.0)
# ---------------------------------------------------------------------------
UH4D_API_BASE = "https://4dbrowser.urbanhistory4d.org/api"
_RCE_ID_RE = re.compile(r"_2058632([0-9a-f_]+_media_[0-9a-f_]+)$", re.I)
_EUR_V3_HASH_RE = re.compile(r"/thumbnail/v3/\d+/([0-9a-f]{32})\.jpg", re.I)


def build_rcenetherlands(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[42/47] Building Cultural Heritage Agency of the Netherlands (RCE Historic Monuments)...", flush=True)
    cache_file = (raw_cache / "rcenetherlands_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        raw_records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        cov_req = urllib.request.Request(
            f"{UH4D_API_BASE}/images/coverage",
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        with urllib.request.urlopen(cov_req, timeout=35) as resp:
            cov = json.loads(resp.read().decode("utf-8", errors="replace"))
        cells = set()
        for it in cov:
            iid = str(it.get("id") or "")
            if "2058632" not in iid:
                continue
            lat = it.get("lat")
            lon = it.get("lon")
            if lat is None or lon is None:
                continue
            if 50.65 <= lat <= 53.65 and 3.25 <= lon <= 7.30:
                # 0.062 deg lat (~6.9 km) x 0.098 deg lon (~6.7 km at 52N) => max corner dist ~4.8 km < 5000m radius
                ci = round(lat / 0.062)
                cj = round(lon / 0.098)
                cells.add((ci, cj))
        cell_list = sorted(cells)
        print(f"  UH4D RCE Netherlands grid cells to query (r=5000m): {len(cell_list)}", flush=True)

        def fetch_cell(cell: tuple[int, int]) -> list[dict]:
            ci, cj = cell
            clat = round(ci * 0.062, 5)
            clon = round(cj * 0.098, 5)
            url = f"{UH4D_API_BASE}/images?lat={clat}&lon={clon}&r=5000"
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                    with urllib.request.urlopen(req, timeout=25) as r:
                        data = json.loads(r.read().decode("utf-8", errors="replace"))
                    out = []
                    for row in data:
                        if "Cultural Heritage Agency of the Netherlands" not in str(row.get("owner") or ""):
                            continue
                        if row.get("restrictedAccess"):
                            continue
                        cam = row.get("camera") or {}
                        finfo = row.get("file") or {}
                        dt = row.get("date") or {}
                        out.append(
                            {
                                "id": row.get("id"),
                                "t": row.get("title"),
                                "a": row.get("author"),
                                "df": dt.get("from"),
                                "dv": dt.get("value"),
                                "lat": cam.get("latitude"),
                                "lon": cam.get("longitude"),
                                "p": finfo.get("preview") or finfo.get("thumb"),
                                "w": finfo.get("width") or 400,
                                "h": finfo.get("height") or 300,
                            }
                        )
                    return out
                except Exception:
                    time.sleep(0.6 * (2**attempt))
            return []

        by_id = {}
        done = 0
        with ThreadPoolExecutor(max_workers=5) as pool:
            futs = [pool.submit(fetch_cell, c) for c in cell_list]
            for fut in as_completed(futs):
                done += 1
                for row in fut.result():
                    rid = row.get("id")
                    if rid and rid not in by_id:
                        by_id[rid] = row
                if done % 60 == 0 or done == len(cell_list):
                    print(f"    RCE grid {done}/{len(cell_list)} -> {len(by_id):,} unique RCE items", flush=True)

        raw_records = list(by_id.values())
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in raw_records:
        raw_id = str(r.get("id") or "").strip()
        m_id = _RCE_ID_RE.search(raw_id)
        if not m_id:
            continue
        pid = m_id.group(1)
        if pid in seen:
            continue

        prev_url = str(r.get("p") or "")
        m_h = _EUR_V3_HASH_RE.search(prev_url)
        if not m_h:
            continue
        img_hash = m_h.group(1).lower()

        lat = r.get("lat")
        lon = r.get("lon")
        if lat is None or lon is None:
            continue
        try:
            lat_f = round(float(lat), 6)
            lng_f = round(float(lon), 6)
        except Exception:
            continue
        if not (50.65 <= lat_f <= 53.65 and 3.25 <= lng_f <= 7.30):
            continue

        dt_str = str(r.get("df") or r.get("dv") or "").strip()
        year = extract_year(dt_str)
        if year is None or not (1850 <= year <= 2004):
            continue
        dv = clean_str(r.get("dv"), max_len=24)
        year_label = dv if dv and len(dv) <= 20 else str(year)

        raw_t = clean_str(r.get("t"), max_len=150).rstrip(" ;,:")
        if raw_t and raw_t[0].islower():
            raw_t = raw_t[0].upper() + raw_t[1:]
        title = raw_t or f"Netherlands Heritage Photograph ({year})"

        notes_parts = ["Netherlands"]
        auth = clean_str(r.get("a"), max_len=55)
        if auth and auth.lower() not in ("unknown", "onbekend", "none", "null", "anoniem"):
            notes_parts.append(auth)
        notes_parts.append("Rijksdienst voor het Cultureel Erfgoed (RCE) · CC BY-SA 3.0")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat_f, lng_f)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 400), int(r.get("h") or 300), img_hash, None, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "rcenetherlands",
        "title": "Cultural Heritage Agency of the Netherlands — RCE Monuments Archive (1860–2004)",
        "shortTitle": "Netherlands Heritage (RCE 1860–2004)",
        "badge": "NL",
        "city": "Utrecht, Rotterdam, The Hague, Delft, Haarlem, Leiden, Groningen & Netherlands",
        "sourceUrl": "https://www.europeana.eu/en/search?query=edm_datasetName%3A2058632_Ag_EU_LoCloud_RCE",
        "publisher": "Rijksdienst voor het Cultureel Erfgoed (RCE via Europeana & UrbanHistory4D)",
        "rights": (
            "Street-level geolocated historical architectural and townscape photographs across all 12 provinces of the "
            "Netherlands from the Cultural Heritage Agency of the Netherlands (RCE, Europeana dataset 2058632_Ag_EU_LoCloud_RCE), "
            "licensed under Creative Commons Attribution-ShareAlike 3.0 (CC BY-SA 3.0)."
        ),
        "center": [52.15, 5.29],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(raw_records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://api.europeana.eu/thumbnail/v3/200/{v}.jpg",
                "preview": "https://api.europeana.eu/thumbnail/v3/400/{v}.jpg",
                "full": "https://api.europeana.eu/thumbnail/v3/400/{v}.jpg",
                "page": "https://www.europeana.eu/item/2058632/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 43. University of Colorado Boulder — Colorado Historic Air Photos (1936–1950s)
# ---------------------------------------------------------------------------
CU_BOULDER_LAYER_URL = (
    "https://services.arcgis.com/b3fMqPOmotX6SV4k/arcgis/rest/services/"
    "HistoricAirPhotoFrames/FeatureServer/0"
)
_CU_LUNA_PATH_RE = re.compile(r"mediafile=/Size\d+/([^&]+)$", re.I)
_CU_DETAIL_ID_RE = re.compile(r"/detail/([^/?#]+)$", re.I)


def build_cuboulder(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[43/47] Building CU Boulder Libraries — Colorado Historic Air Photos (1936–1950s)...", flush=True)
    cache_file = (raw_cache / "cuboulder_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        features = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        features = _fetch_arcgis_layer_all(
            CU_BOULDER_LAYER_URL,
            where="lnexp_IMAGEURL_1 IS NOT NULL",
            out_fields=(
                "OBJECTID,Project_Roll_Frame,Year,Date2,Publisher,Scale,County_1,State_1,"
                "USGS_Topo_1_24000_Quad_Name,Landmark,DDLat,DDLon,lnexp_IMAGEURL_1,lnexp_PAGEURL"
            ),
            order_field="OBJECTID",
            page_size=2000,
            label="CU Boulder Colorado Aerials",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(features, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for ft in features:
        attrs = ft.get("attributes") or {}
        geom = ft.get("geometry") or {}

        img_raw = str(attrs.get("lnexp_IMAGEURL_1") or "").strip()
        m_img = _CU_LUNA_PATH_RE.search(img_raw)
        if not m_img:
            continue
        luna_path = m_img.group(1).strip()

        page_raw = str(attrs.get("lnexp_PAGEURL") or "").strip()
        m_det = _CU_DETAIL_ID_RE.search(page_raw)
        pid = m_det.group(1).strip() if m_det else f"cu_{attrs.get('OBJECTID')}"
        if pid in seen:
            continue

        lat_f = attrs.get("DDLat")
        lng_f = attrs.get("DDLon")
        if lat_f is None or lng_f is None:
            rings = geom.get("rings") or []
            if rings and rings[0]:
                pts = rings[0][:-1] if len(rings[0]) > 1 and rings[0][0] == rings[0][-1] else rings[0]
                if pts:
                    lng_f = sum(float(pt[0]) for pt in pts) / len(pts)
                    lat_f = sum(float(pt[1]) for pt in pts) / len(pts)
        if lat_f is None or lng_f is None:
            continue
        try:
            lat = round(float(lat_f), 6)
            lng = round(float(lng_f), 6)
        except Exception:
            continue
        if not (36.8 <= lat <= 41.2 and -109.2 <= lng <= -101.9):
            continue

        year = extract_year(str(attrs.get("Year") or attrs.get("Date2") or ""))
        if year is None or not (1925 <= year <= 2004):
            continue
        dt2 = clean_str(attrs.get("Date2"), max_len=20)
        year_label = dt2 if dt2 else str(year)

        county = clean_str(attrs.get("County_1"), max_len=35)
        quad = clean_str(attrs.get("USGS_Topo_1_24000_Quad_Name"), max_len=45)
        lmark = clean_str(attrs.get("Landmark"), max_len=45)
        prf = clean_str(attrs.get("Project_Roll_Frame"), max_len=32)

        t_parts = []
        if county:
            t_parts.append(f"{county} County Aerial")
        else:
            t_parts.append("Colorado Historic Aerial")
        if lmark and lmark.lower() != (county or "").lower():
            t_parts.append(lmark)
        elif quad:
            t_parts.append(f"{quad} Quad")
        if prf:
            t_parts.append(prf)
        title = clean_str(" — ".join(t_parts), max_len=150)

        place = f"{county} County, CO" if county else "Colorado, USA"
        notes_parts = [place]
        pub = clean_str(attrs.get("Publisher"), max_len=40)
        if pub:
            notes_parts.append(pub)
        sc = clean_str(attrs.get("Scale"), max_len=18)
        if sc:
            notes_parts.append(f"Scale {sc}")
        notes_parts.append("CU Boulder Libraries · Public Domain")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 768, 768, luna_path, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "cuboulder",
        "title": "University of Colorado Boulder — Colorado Historic Air Photos (1936–1950s)",
        "shortTitle": "Colorado Historic Aerials (CU Boulder)",
        "badge": "CO",
        "city": "Colorado Front Range, Rockies & Plains, USA",
        "sourceUrl": "https://cudl.colorado.edu/luna/servlet/UCBOULDERCB1~17~17",
        "publisher": "University of Colorado Boulder Libraries & USDA Soil Conservation Service (Public Domain)",
        "rights": (
            "Public Domain USDA Soil Conservation Service and U.S. Forest Service historical aerial survey photographs "
            "(1936–1950s) across 10 Colorado counties, digitized by the University of Colorado Boulder Libraries."
        ),
        "center": [39.15, -104.8],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(features), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://cudl.colorado.edu/MediaManager/srvr?mediafile=/Size1/{v}",
                "preview": "https://cudl.colorado.edu/MediaManager/srvr?mediafile=/Size3/{v}",
                "full": "https://cudl.colorado.edu/MediaManager/srvr?mediafile=/Size3/{v}",
                "page": "https://cudl.colorado.edu/luna/servlet/detail/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 44. Veria Central Public Library — Historic Northern Greece & Macedonia (CC BY 4.0)
# ---------------------------------------------------------------------------
def build_veriamacedonia(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[44/47] Building Veria Central Public Library — Historic Northern Greece & Macedonia...", flush=True)
    cache_file = (raw_cache / "veriamacedonia_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        raw_items = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        raw_items = _fetch_europeana_cursor(
            query="pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:*",
            qfs=[
                'DATA_PROVIDER:"Veria Central Public Library"',
                "TYPE:IMAGE",
                'what:("Φωτογραφία" OR photograph)',
                "YEAR:[1850 TO 2004]",
            ],
            max_items=5000,
            label="Veria Central Public Library",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_items, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    uri_param_re = re.compile(r"[?&]uri=([^&]+)")
    doc_filter_re = re.compile(
        r"(?:λογοδοσία|ισολογισμός|κανονισμός|πρακτικά|έγγραφο|εγκύκλιος|απόφαση|νόμος|"
        r"εφημερίδ|περιοδικό|répertoire|family booklet|report by the|minutes of|ledger|"
        r"manuscript|statute|bylaws|catalogue de manuscrits|account book)",
        re.I,
    )

    for it in raw_items:
        rec_id = str(it.get("id") or "").strip()
        pid = rec_id.lstrip("/")
        if not pid or pid in seen:
            continue

        coord = _pick_europeana_coord(it)
        if not coord:
            continue
        lat, lng = coord
        if not (34.5 <= lat <= 42.5 and 19.0 <= lng <= 29.0):
            continue

        prev_list = it.get("edmPreview") or []
        prev_url = str(prev_list[0]) if prev_list else ""
        m_uri = uri_param_re.search(prev_url)
        if not m_uri:
            continue
        enc_uri = m_uri.group(1)

        title_raw = (it.get("title") or [""])[0]
        title = clean_str(title_raw, max_len=155).rstrip(" ;,:")
        if title and doc_filter_re.search(title):
            continue
        place = _pick_europeana_place(it, "")
        if not title:
            title = f"{place} Historical Photograph" if place else f"Northern Greece Photo #{pid}"

        year = None
        year_label = "Historic"
        for yv in it.get("year") or []:
            y = extract_year(yv)
            if y:
                year = y
                year_label = str(y)
                break
        if year is None:
            y2 = extract_year_from_title(title)
            if y2:
                year = y2
                year_label = str(y2)
        if year is not None and year > 2004:
            continue

        pl_low = (place or "").lower()
        if not place or pl_low in ("greece", "ελλάδα"):
            notes_parts = ["Northern Greece"]
        elif any(k in pl_low for k in ("istanbul", "constantinople", "turkey", "bulgaria", "albania", "serbia", "egypt")) or (lng > 28.0 and lat > 40.5):
            notes_parts = [place]
        elif not pl_low.endswith("greece"):
            notes_parts = [f"{place}, Greece"]
        else:
            notes_parts = [place]
        creator = clean_str((it.get("dcCreator") or [""])[0], max_len=55)
        if creator and not creator.startswith(("http://", "https://")) and creator.lower() not in ("unknown", "άγνωστος", "anon"):
            notes_parts.append(creator)
        notes_parts.append("Veria Central Public Library · CC BY 4.0")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 500, 380, enc_uri, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "veriamacedonia",
        "title": "Veria Central Public Library — Historic Northern Greece & Macedonia (1890s–1980s)",
        "shortTitle": "Northern Greece & Macedonia (Veria)",
        "badge": "GR",
        "city": "Veria, Samarina, Avdella, Grevena, Thessaloniki & Northern Greece",
        "sourceUrl": "https://www.europeana.eu/en/search?query=DATA_PROVIDER%3A%22Veria%20Central%20Public%20Library%22",
        "publisher": "Veria Central Public Library — Medusa Digital Repository (via Europeana)",
        "rights": (
            "Geolocated historical photographs of Veria, Western Macedonia, Pindus villages, and Northern Greece "
            "(1890s–1980s) published by Veria Central Public Library under Creative Commons Attribution 4.0 (CC BY 4.0) "
            "via Europeana Open Access."
        ),
        "center": [40.45, 21.85],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(raw_items), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "preview": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "full": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "page": "https://www.europeana.eu/item/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 45. U.S. National Archives (NARA), EPA DOCUMERICA & Detroit Publishing (Commons)
# ---------------------------------------------------------------------------
_NARA_PREFIX_RE = re.compile(r"^(?:NARA\s*[-–:]\s*|DOCUMERICA\s*[-–:]\s*)", re.I)
_NARA_SUFFIX_RE = re.compile(r"\s*[-–]\s*(?:NARA|DPLA)\s*[-–]\s*[0-9a-zA-Z_-]+\s*$", re.I)


def build_naraarchives(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[45/47] Building U.S. National Archives (NARA), EPA DOCUMERICA & Detroit Publishing...", flush=True)
    cache_file = (raw_cache / "naraarchives_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        queries = [
            ("NARA US National Archives", 'filetype:bitmap nearcoord:20000km,0,0 "National Archives and Records Administration"', "U.S. National Archives (NARA)"),
            ("EPA DOCUMERICA (1971-77)", 'filetype:bitmap nearcoord:20000km,0,0 "DOCUMERICA"', "EPA DOCUMERICA (NARA)"),
            ("Detroit Publishing Co", 'filetype:bitmap nearcoord:20000km,0,0 "Detroit Publishing"', "Detroit Publishing Co. (1880–1920)"),
        ]
        by_pid = {}
        for label, q, src in queries:
            rows = _fetch_commons_search(q, label, max_results=5000)
            for r in rows:
                r["src"] = src
                pid = r["pid"]
                if pid not in by_pid:
                    by_pid[pid] = r
        records = list(by_pid.values())
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0):
            continue

        raw_dt = (r.get("dt") or "").strip()
        if not raw_dt or raw_dt.lower().startswith(("unknown", "undated")):
            continue
        year = extract_year(raw_dt)
        if year is None or not (1850 <= year <= 1989):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _NARA_SUFFIX_RE.sub("", _NARA_PREFIX_RE.sub("", raw_t)).strip(" -,;:")
        raw_t = re.sub(r"\s*\(\d{7,12}\)\s*$", "", raw_t).strip(" -,;:")
        if re.search(r"\b(?:map|plan|chart|diagram|blueprint|sheet|signature|letter|document|certificate|memo)\b", raw_t, re.I):
            continue
        title = clean_str(raw_t, max_len=155) or clean_str(r.get("desc"), max_len=155) or f"U.S. National Archives #{pid}"

        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        year_label = raw_dt_clean if len(raw_dt_clean) <= 22 else str(year)
        src = r.get("src") or "U.S. National Archives (NARA)"
        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain"
        notes_parts = [src]
        if art and art.lower() not in (
            "unknown",
            "unknown author",
            "anonymous",
            "the u.s. national archives",
            "u.s. national archives",
            "national archives and records administration",
        ):
            notes_parts.append(art)
        notes_parts.append(lic)
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 960), int(r.get("h") or 720), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "naraarchives",
        "title": "U.S. National Archives (NARA), EPA DOCUMERICA & Detroit Publishing (1860s–1989)",
        "shortTitle": "U.S. National Archives & DOCUMERICA",
        "badge": "NARA",
        "city": "Nationwide USA & World (NARA / DOCUMERICA / Detroit Publishing)",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Commons:National_Archives_and_Records_Administration",
        "publisher": "U.S. National Archives and Records Administration (NARA), EPA DOCUMERICA & Detroit Publishing Co. (via Wikimedia Commons)",
        "rights": (
            "Public Domain U.S. Federal archival photographs (1860s–1989), including National Archives (NARA) holdings, "
            "1971–1977 EPA DOCUMERICA color documentary photography, and Detroit Publishing Company views via Wikimedia Commons."
        ),
        "center": [39.5, -98.35],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 46. Seattle Municipal Archives — Historic Seattle (1900–2004, CC BY 2.0)
# ---------------------------------------------------------------------------
_SEATTLE_SUFFIX_RE = re.compile(r"\s*\(\d{7,12}\)\s*$")


def build_seattlearchives(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[46/47] Building Seattle Municipal Archives — Historic Seattle (1900–2004)...", flush=True)
    cache_file = (raw_cache / "seattlearchives_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap nearcoord:400km,47.6,-122.3 "Seattle Municipal Archives"',
            "Seattle Municipal Archives",
            max_results=5000,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (46.5 <= lat <= 49.0 and -124.5 <= lng <= -120.5):
            continue

        raw_dt = (r.get("dt") or "").strip()
        year = extract_year(raw_dt) if raw_dt else None
        if year is None:
            year = extract_year_from_title(str(r.get("t") or ""))
        if year is None or not (1860 <= year <= 2004):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = re.sub(r"\s*[-–]\s*Flickr\s*[-–]\s*Seattle Municipal Archives\s*$", "", raw_t, flags=re.I)
        raw_t = _SEATTLE_SUFFIX_RE.sub("", raw_t).strip(" -,;:")
        title = clean_str(raw_t, max_len=155) or f"Seattle Municipal Archives #{pid}"

        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        year_label = raw_dt_clean if raw_dt_clean and len(raw_dt_clean) <= 22 else str(year)
        lic = clean_str(r.get("lic"), max_len=35) or "CC BY 2.0"
        notes = clean_str(f"Seattle, WA · Seattle Municipal Archives · {lic}", max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 960), int(r.get("h") or 720), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "seattlearchives",
        "title": "Seattle Municipal Archives — Historic Seattle (1900–2004)",
        "shortTitle": "Seattle Municipal Archives (1900–2004)",
        "badge": "SEA",
        "city": "Seattle & Puget Sound, WA",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Photographs_from_the_Seattle_Municipal_Archives",
        "publisher": "Seattle Municipal Archives — City of Seattle (via Wikimedia Commons CC BY 2.0)",
        "rights": (
            "Geolocated historical photographs of Seattle streets, transit, waterfront, bridges, parks, and civic life "
            "(1900–2004) from the Seattle Municipal Archives, licensed under Creative Commons Attribution 2.0 (CC BY 2.0) "
            "or Public Domain via Wikimedia Commons."
        ),
        "center": [47.6062, -122.3321],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 47. National Library of Ireland — Historic Ireland Archive (1860–1985)
# ---------------------------------------------------------------------------
_NLI_SUFFIX_RE = re.compile(r"\s*\(\d{7,12}\)\s*$")


def build_nliireland(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[47/47] Building National Library of Ireland — Historic Ireland Archive (1860–1985)...", flush=True)
    cache_file = (raw_cache / "nliireland_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap nearcoord:600km,53.3,-8 "National Library of Ireland"',
            "National Library of Ireland",
            max_results=5000,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (51.3 <= lat <= 55.5 and -10.8 <= lng <= -5.3):
            continue

        raw_dt = (r.get("dt") or "").strip()
        if not raw_dt or raw_dt.lower().startswith(("unknown", "undated")):
            continue
        year = extract_year(raw_dt)
        if year is None or not (1850 <= year <= 1989):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _NLI_SUFFIX_RE.sub("", raw_t).strip(" -,;:")
        title = clean_str(raw_t, max_len=155) or f"National Library of Ireland #{pid}"

        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        year_label = raw_dt_clean if len(raw_dt_clean) <= 22 else str(year)
        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=35) or "No known copyright restrictions"
        notes_parts = ["Ireland"]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "national library of ireland on the commons"):
            notes_parts.append(art)
        notes_parts.append(f"National Library of Ireland · {lic}")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 960), int(r.get("h") or 720), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "nliireland",
        "title": "National Library of Ireland — Historic Ireland Archive (1860–1985)",
        "shortTitle": "National Library of Ireland (1860–1985)",
        "badge": "IE",
        "city": "Dublin, Cork, Galway, Limerick, Belfast & Ireland",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Photographs_from_the_National_Library_of_Ireland",
        "publisher": "National Library of Ireland (Leabharlann Náisiúnta na hÉireann via Wikimedia Commons)",
        "rights": (
            "Geolocated historical photographs of Dublin, Cork, Galway, Belfast, and towns across Ireland (1860–1985) "
            "from the National Library of Ireland (including the Lawrence and Eason collections), published with no known "
            "copyright restrictions or Public Domain via Wikimedia Commons."
        ),
        "center": [53.35, -7.8],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 48. Royal Danish Library — Danmark set fra luften (1890–1945 Oblique Aerials)
# ---------------------------------------------------------------------------
KB_LUFTFOTO_RSS_URL = (
    "https://www.kb.dk/cop/syndication/images/luftfo/2011/maj/luftfoto/subject203/"
)
_KB_IIIF_RE = re.compile(r"https?://kb-images\.kb\.dk/DAMJP2/([^\"'<\s]+)/info\.json")
_KB_IMGSVC_RE = re.compile(r"https?://www\.kb\.dk/imageService/([^\"'<\s]+?)\.(?:jpg|jpeg|tif|tiff)", re.I)
_KB_OBJID_RE = re.compile(r"/object(\d+)/")
_KB_DATE_DASH_RE = re.compile(r"^(?:[\s\-–—]*)(?:\d{4}(?:\s*[-–]\s*\d{4})?)\s*[-–—]*\s*")
_KB_TRAIL_DATE_RE = re.compile(r"\s*[-–—]+\s*\d{4}(?:\s*[-–]\s*\d{4})?\s*[-–—]*\s*$")


def build_danmarkluftfoto(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[48/52] Building Royal Danish Library — Danmark set fra luften (1890–1945)...", flush=True)
    cache_file = (raw_cache / "danmarkluftfoto_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        ns = {
            "geo": "http://www.w3.org/2003/01/geo/wgs84_pos#",
            "md": "http://www.loc.gov/mods/v3",
            "os": "http://a9.com/-/spec/opensearch/1.1/",
        }

        def fetch_kb_page(page_num: int, per_page: int = 200) -> tuple[int, list[dict]]:
            qs = urllib.parse.urlencode(
                {
                    "format": "rss",
                    "type": "1",
                    "notBefore": "1890-01-01",
                    "notAfter": "1945-12-31",
                    "itemsPerPage": str(per_page),
                    "page": str(page_num),
                }
            )
            url = f"{KB_LUFTFOTO_RSS_URL}?{qs}"
            last_err = None
            raw_xml = None
            for attempt in range(5):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT})
                    with urllib.request.urlopen(req, timeout=35) as resp:
                        raw_xml = resp.read()
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.0 * (2**attempt))
            if raw_xml is None:
                raise RuntimeError(f"KB Denmark RSS page {page_num} failed: {last_err}")

            root = ET.fromstring(raw_xml)
            tot_text = root.findtext(".//os:totalResults", namespaces=ns)
            total_res = int(tot_text) if (tot_text and tot_text.isdigit()) else 0
            out = []
            for it in root.findall(".//item"):
                lat_s = it.findtext("geo:lat", namespaces=ns)
                lon_s = it.findtext("geo:long", namespaces=ns)
                if not lat_s or not lon_s:
                    continue
                try:
                    lat = round(float(lat_s), 6)
                    lng = round(float(lon_s), 6)
                except ValueError:
                    continue
                link = (it.findtext("link") or "").strip()
                m_id = _KB_OBJID_RE.search(link)
                if not m_id:
                    continue
                oid = m_id.group(1)

                raw_it = ET.tostring(it, encoding="unicode")
                m_img = _KB_IIIF_RE.search(raw_it)
                if m_img:
                    img_path = m_img.group(1).strip()
                else:
                    m_svc = _KB_IMGSVC_RE.search(raw_it)
                    if not m_svc:
                        continue
                    img_path = m_svc.group(1).strip()
                    # Strip leading w150/h150/ if thumbnail matched first
                    img_path = re.sub(r"^w\d+/h\d+/", "", img_path)

                title_raw = (it.findtext("title") or "").strip()
                dc = (it.findtext(".//md:dateCreated", namespaces=ns) or "").strip()
                geo_txt = (it.findtext(".//md:geographic", namespaces=ns) or "").strip(" ,;")
                city = (it.findtext(".//md:hierarchicalGeographic/md:city", namespaces=ns) or "").strip()
                bldg = ""
                parish = ""
                street = ""
                for area in it.findall(".//md:hierarchicalGeographic/md:area", ns):
                    at = area.attrib.get("areaType") or ""
                    if at == "building" and area.text and not bldg:
                        bldg = area.text.strip()
                    elif at == "parish" and area.text and not parish:
                        parish = area.text.strip()
                for cs in it.findall(".//md:hierarchicalGeographic/md:citySection", ns):
                    if cs.attrib.get("citySectionType") == "street" and cs.text and not street:
                        street = cs.text.strip()

                creator = ""
                for nm in it.findall(".//md:name", ns):
                    role = nm.findtext(".//md:roleTerm", namespaces=ns)
                    if role == "creator":
                        part = (nm.findtext("md:namePart", namespaces=ns) or "").strip()
                        if part:
                            creator = part
                            break

                out.append(
                    {
                        "id": oid,
                        "lat": lat,
                        "lng": lng,
                        "img": img_path,
                        "t": title_raw,
                        "dc": dc,
                        "geo": geo_txt,
                        "city": city,
                        "bldg": bldg,
                        "parish": parish,
                        "street": street,
                        "cr": creator,
                    }
                )
            return total_res, out

        total_res, page1 = fetch_kb_page(1, 200)
        total_pages = max(1, math.ceil(total_res / 200))
        print(f"  KB Denmark totalResults={total_res:,} ({total_pages} RSS pages @ 200/page)...", flush=True)
        records = list(page1)
        done_pages = 1
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(fetch_kb_page, p, 200): p for p in range(2, total_pages + 1)}
            for fut in as_completed(futs):
                _, rows = fut.result()
                records.extend(rows)
                done_pages += 1
                if done_pages % 40 == 0 or done_pages == total_pages:
                    print(f"  KB Denmark RSS progress: {done_pages}/{total_pages} pages ({len(records):,} items)", flush=True)

        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("id") or "").strip()
        img_path = str(r.get("img") or "").strip()
        if not pid or not img_path or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (54.4 <= lat <= 58.0 and 7.8 <= lng <= 15.5):
            continue

        dc = clean_str(r.get("dc"), max_len=24)
        year = extract_year(dc) or extract_year(r.get("t"))
        if year is None or not (1890 <= year <= 1945):
            continue
        year_label = dc if dc else str(year)

        # Clean geographic place parts (e.g. "Danmark, Sjælland, Hundested" -> "Hundested, Sjælland, Denmark")
        geo_raw = clean_str(r.get("geo"), max_len=100)
        geo_parts = [p.strip() for p in geo_raw.split(",") if p.strip() and p.strip().lower() != "danmark"]
        city = clean_str(r.get("city"), max_len=55)
        parish = clean_str(r.get("parish"), max_len=55)
        bldg = clean_str(r.get("bldg"), max_len=65)
        street = clean_str(r.get("street"), max_len=65)

        place_parts = []
        if city:
            place_parts.append(city)
        for gp in reversed(geo_parts):
            if gp.lower() not in [x.lower() for x in place_parts]:
                place_parts.append(gp)
        if not place_parts and parish:
            place_parts.append(parish)
        place_str = ", ".join(place_parts[:2]) + (", Denmark" if place_parts else "Denmark")

        # Clean KB title ("- 1939 - Bækholm, Tommerup Stby." -> "Bækholm, Tommerup Stby.")
        t_clean = clean_str(r.get("t"), max_len=150)
        t_clean = _KB_DATE_DASH_RE.sub("", t_clean).strip(" -–—,")
        t_clean = _KB_TRAIL_DATE_RE.sub("", t_clean).strip(" -–—,")
        if len(t_clean) < 2 or re.fullmatch(r"[\d\s\-–—.,/?]+", t_clean):
            fallback = bldg or street or (", ".join(place_parts[:2]) if place_parts else parish)
            t_clean = f"{fallback} (Oblique Aerial)" if fallback else f"Denmark Oblique Aerial #{pid}"
        title = clean_str(t_clean, max_len=150)

        notes_parts = [place_str]
        cr = clean_str(r.get("cr"), max_len=55)
        if cr:
            notes_parts.append(cr)
        notes_parts.append("Royal Danish Library · Danmark set fra luften")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 900, 620, img_path, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "danmarkluftfoto",
        "title": "Royal Danish Library — Danmark set fra luften (1890–1945 Oblique Aerials)",
        "shortTitle": "Denmark Historic Aerials (1890–1945)",
        "badge": "DK",
        "city": "Copenhagen, Funen, Jutland, Zealand & All Denmark",
        "sourceUrl": "https://www.kb.dk/danmarksetfraluften/",
        "publisher": "Det Kgl. Bibliotek (Royal Danish Library) — Sylvest Jensen & Historic Danish Aerial Surveys",
        "rights": (
            "Pre-1946 oblique historical aerial photographs of farms, villages, harbors, and towns across Denmark "
            "(1890–1945, 80+ years old) from the Royal Danish Library (Det Kgl. Bibliotek — Danmark set fra luften) "
            "with CC0 1.0 open metadata and IIIF imagery."
        ),
        "center": [56.15, 10.6],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://kb-images.kb.dk/DAMJP2/{v}/full/300,/0/native.jpg",
                "preview": "https://kb-images.kb.dk/DAMJP2/{v}/full/900,/0/native.jpg",
                "full": "https://kb-images.kb.dk/DAMJP2/{v}/full/1400,/0/native.jpg",
                "page": "https://www.kb.dk/images/luftfo/2011/maj/luftfoto/object{id}/da/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 49. Austrian National Library (ÖNB) — AKON Historic Postcards (1827–1925, PDM 1.0)
# ---------------------------------------------------------------------------
AKON_DUMP_URL = "https://lod.onb.ac.at/downloads/metadata_akon.tar.bz2"
GEONAMES_DUMP_BASE = "https://download.geonames.org/export/dump"
AKON_GEONAMES_ZIPS = [
    "cities500",
    "AT", "CZ", "HU", "SI", "HR", "SK", "IT", "DE", "PL", "CH", "RO", "UA",
    "FR", "BA", "NL", "GB", "ES", "DK", "NO", "SE", "GR", "TR", "EG", "TN",
    "RS", "BG", "BE", "ME",
]
_AKON_ID_RE = re.compile(rb"<dc:identifier>([^<]+)</dc:identifier>")
_AKON_GN_RE = re.compile(rb"sws\.geonames\.org/(\d+)")
_AKON_IIIF_RE = re.compile(rb"iiif\.onb\.ac\.at/images/AKON/([^/\"'<]+/[^/\"'<]+)/full/")
_AKON_DATE_RE = re.compile(rb"<dc:date>([^<]+)</dc:date>")
_AKON_TITLE_RE = re.compile(rb"<dc:title>([^<]+)</dc:title>")
_AKON_SPATIAL_RE = re.compile(rb"<dcterms:spatial>([^<]+)</dcterms:spatial>")
_AKON_PUB_RE = re.compile(rb"<dc:publisher>([^<]+)</dc:publisher>")


def build_akonpostcards(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[49/52] Building Austrian National Library (ÖNB) — AKON Historic Postcards (1827–1925)...", flush=True)
    tmp_ctx = None
    if raw_cache:
        akon_tar = raw_cache / "metadata_akon.tar.bz2"
        gn_dir = raw_cache / "geonames"
    else:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="akon_gn_")
        akon_tar = Path(tmp_ctx.name) / "metadata_akon.tar.bz2"
        gn_dir = Path(tmp_ctx.name) / "geonames"
    gn_dir.mkdir(parents=True, exist_ok=True)

    try:
        if not akon_tar.exists():
            fetch_bytes(AKON_DUMP_URL, cache_file=akon_tar, timeout=120)
        else:
            print(f"  Using cached {akon_tar.name} ({akon_tar.stat().st_size / (1024*1024):.2f} MB)", flush=True)

        # Download & load GeoNames (CC BY 4.0) coordinates for accurate place lookup
        def ensure_gn(code: str) -> Path:
            zp = gn_dir / f"{code}.zip"
            if not zp.exists():
                fetch_bytes(f"{GEONAMES_DUMP_BASE}/{code}.zip", cache_file=zp, timeout=90)
            return zp

        with ThreadPoolExecutor(max_workers=4) as pool:
            zpaths = list(pool.map(ensure_gn, AKON_GEONAMES_ZIPS))

        gn_coords: dict[str, tuple[float, float, str]] = {}
        for zp in zpaths:
            with zipfile.ZipFile(zp) as zf:
                for nm in zf.namelist():
                    if not nm.endswith(".txt") or "readme" in nm.lower():
                        continue
                    with zf.open(nm) as fh:
                        for raw_line in fh:
                            parts = raw_line.split(b"\t")
                            if len(parts) < 9:
                                continue
                            gid = parts[0].decode("ascii", "ignore")
                            if not gid or gid in gn_coords:
                                continue
                            try:
                                lat = round(float(parts[4]), 6)
                                lng = round(float(parts[5]), 6)
                            except ValueError:
                                continue
                            cc = parts[8].decode("ascii", "ignore")
                            gn_coords[gid] = (lat, lng, cc)
        print(f"  Loaded {len(gn_coords):,} GeoNames coordinates across {len(zpaths)} tables", flush=True)

        buckets = defaultdict(list)
        seen = set()
        total_pdm = 0
        with tarfile.open(akon_tar, "r:bz2") as tf:
            for member in tf:
                if not member.isfile():
                    continue
                fh = tf.extractfile(member)
                if fh is None:
                    continue
                raw = fh.read()
                if b"creativecommons.org/publicdomain/mark/1.0" not in raw:
                    continue
                m_iiif = _AKON_IIIF_RE.search(raw)
                m_gn = _AKON_GN_RE.search(raw)
                m_id = _AKON_ID_RE.search(raw)
                if not (m_iiif and m_gn and m_id):
                    continue
                total_pdm += 1

                pid = m_id.group(1).decode("utf-8", "ignore").strip()
                if not pid or pid in seen:
                    continue
                gid = m_gn.group(1).decode("ascii", "ignore")
                coord = gn_coords.get(gid)
                if not coord:
                    continue
                lat, lng, cc = coord
                if not (-85.0 <= lat <= 85.0 and -180.0 <= lng <= 180.0) or (abs(lat) < 0.01 and abs(lng) < 0.01):
                    continue

                iiif_path = m_iiif.group(1).decode("utf-8", "ignore").strip()
                m_dt = _AKON_DATE_RE.search(raw)
                raw_dt = clean_str(m_dt.group(1).decode("utf-8", "replace"), max_len=24) if m_dt else ""
                year = extract_year(raw_dt)
                if year is not None and year > 2004:
                    continue
                year_label = raw_dt if raw_dt else (str(year) if year else "Historic")

                m_ti = _AKON_TITLE_RE.search(raw)
                m_sp = _AKON_SPATIAL_RE.search(raw)
                m_pb = _AKON_PUB_RE.search(raw)
                sp = clean_str(m_sp.group(1).decode("utf-8", "replace"), max_len=75) if m_sp else ""
                ti = clean_str(m_ti.group(1).decode("utf-8", "replace"), max_len=150) if m_ti else ""
                pub = clean_str(m_pb.group(1).decode("utf-8", "replace"), max_len=55) if m_pb else ""
                title = ti or sp or f"ÖNB AKON Postcard {pid}"

                place_label = f"{sp} ({cc})" if (sp and cc) else (sp or cc or "Austria & Central Europe")
                notes_parts = [place_label]
                if pub and pub.lower() not in ("unknown", "unbekannt", "o. a.", "o.a."):
                    notes_parts.append(pub)
                notes_parts.append("Austrian National Library (ÖNB) · Public Domain")
                notes = clean_str(" · ".join(notes_parts), max_len=175)

                seen.add(pid)
                buckets[(lat, lng)].append([pid, title, year_label, year, notes, 900, 580, iiif_path, None, None])
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "akonpostcards",
        "title": "Austrian National Library (ÖNB) — AKON Historic Postcards (1827–1925)",
        "shortTitle": "Austria & Central Europe Postcards (ÖNB AKON)",
        "badge": "AT",
        "city": "Vienna, Graz, Salzburg, Prague, Budapest, Alps & World",
        "sourceUrl": "https://akon.onb.ac.at/",
        "publisher": "Österreichische Nationalbibliothek (Austrian National Library — AKON Ansichtskarten Online)",
        "rights": (
            "Public Domain Mark 1.0 (PDM 1.0) historical picture postcards (1827–1925) from the Austrian National "
            "Library (Österreichische Nationalbibliothek — AKON Linked Open Data & IIIF), geolocated via GeoNames (CC BY 4.0)."
        ),
        "center": [47.55, 14.5],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_pdm, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://iiif.onb.ac.at/images/AKON/{v}/full/300,/0/default.jpg",
                "preview": "https://iiif.onb.ac.at/images/AKON/{v}/full/900,/0/default.jpg",
                "full": "https://iiif.onb.ac.at/images/AKON/{v}/full/1400,/0/default.jpg",
                "page": "https://akon.onb.ac.at/?id=AKON_{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 51. Helsinki City Museum — Historic Helsinki (1860s–2004, CC BY 4.0 via Commons)
# ---------------------------------------------------------------------------
_HKM_SUFFIX_RE = re.compile(
    r"(?:\s*[-–]\s*[A-Za-z0-9_./]+)?\s*[-–]\s*hkm\.HKMS[A-Za-z0-9_-]+.*$",
    re.I,
)
_HKM_NONPHOTO_RE = re.compile(
    r"\b(?:kartta|asemakaava|pohjapiirros|piirustus|map|floor\s*plan|blueprint|diagram|logo)\b",
    re.I,
)


def build_helsinkimuseum(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[50/52] Building Helsinki City Museum — Historic Helsinki (1860s–2004)...", flush=True)
    cache_file = (raw_cache / "helsinkimuseum_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        shards = [
            "188*", "189*", "190*", "191*", "192*", "193*", "194*",
            "195*", "196*", "1970", "1971", "1972", "1973", "1974",
            "1975", "1976", "1977", "1978", "1979", "198*", "199*",
        ]
        parts_dir = (raw_cache / "helsinkimuseum_parts") if raw_cache else None
        if parts_dir:
            parts_dir.mkdir(parents=True, exist_ok=True)
        def fetch_shard(tok: str) -> list[dict]:
            part_file = (parts_dir / f"{tok.replace('*', 'x')}.json") if parts_dir else None
            if part_file and part_file.exists():
                return json.loads(part_file.read_text(encoding="utf-8"))
            rows = _fetch_commons_search(
                f'filetype:bitmap nearcoord:300km,60.2,24.9 "Helsingin kaupunginmuseo" {tok}',
                f"Helsinki {tok}",
                max_results=1500,
                use_thumb=False,
                pace_sec=0.4,
            )
            if part_file:
                part_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
            return rows

        by_pid = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for rows in pool.map(fetch_shard, shards):
                for r in rows:
                    pid = r.get("pid")
                    if pid and pid not in by_pid:
                        by_pid[pid] = r
        records = list(by_pid.values())
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (59.95 <= lat <= 60.50 and 24.40 <= lng <= 25.50):
            continue

        raw_dt = (r.get("dt") or "").strip()
        year = extract_year(raw_dt) if raw_dt else None
        if year is None:
            year = extract_year_from_title(str(r.get("t") or ""))
        if year is None or not (1850 <= year <= 2004):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _HKM_SUFFIX_RE.sub("", raw_t).strip(" -,;:")
        raw_t = re.sub(r"\s*[-–]\s*(?:N|G|ser|X|IV)\d{4,8}\s*$", "", raw_t).strip(" -,;:")
        if _HKM_NONPHOTO_RE.search(raw_t):
            continue
        title = clean_str(raw_t, max_len=155) or f"Helsinki City Museum #{pid}"

        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        raw_dt_clean = re.sub(r"\s*-luku$", "s", raw_dt_clean)
        raw_dt_clean = re.sub(r"\s+n\.$", " (c.)", raw_dt_clean)
        year_label = raw_dt_clean if (raw_dt_clean and len(raw_dt_clean) <= 22) else str(year)
        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=30) or "CC BY 4.0"
        notes_parts = ["Helsinki, Finland"]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "tuntematon", "helsingin kaupunginmuseo"):
            notes_parts.append(art)
        notes_parts.append(f"Helsinki City Museum (HKM) · {lic}")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 960), int(r.get("h") or 720), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "helsinkimuseum",
        "title": "Helsinki City Museum — Historic Helsinki Streetscapes (1860s–2004)",
        "shortTitle": "Helsinki City Museum (1860s–2004)",
        "badge": "HEL",
        "city": "Helsinki & Southern Finland",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Files_from_the_Helsinki_City_Museum",
        "publisher": "Helsinki City Museum (Helsingin kaupunginmuseo via Finna & Wikimedia Commons)",
        "rights": (
            "Geolocated historical streetscapes, architecture, harbors, and daily life photographs of Helsinki "
            "(1860s–2004) from the Helsinki City Museum (Helsingin kaupunginmuseo), published under Creative Commons "
            "Attribution 4.0 (CC BY 4.0) or Public Domain via Wikimedia Commons."
        ),
        "center": [60.1699, 24.9384],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 51. Athens City Museum — Historic Athens & Attica (1958–1970, CC0 1.0)
# ---------------------------------------------------------------------------
_ATHENS_65_70_RE = re.compile(r"'?65\s*[-–]\s*'?70")


def build_athensmuseum(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[51/52] Building Athens City Museum — Historic Athens & Attica (1958–1970)...", flush=True)
    cache_file = (raw_cache / "athensmuseum_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        raw_items = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        raw_items = _fetch_europeana_cursor(
            query="pl_wgs84_pos_lat:* AND pl_wgs84_pos_long:*",
            qfs=[
                'DATA_PROVIDER:"Athens City Museum – Vouros-Eutaxias Foundation"',
                "TYPE:IMAGE",
                'what:("Φωτογραφία" OR photograph)',
            ],
            max_items=3000,
            label="Athens City Museum",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw_items, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    uri_param_re = re.compile(r"[?&]uri=([^&]+)")

    for it in raw_items:
        rec_id = str(it.get("id") or "").strip()
        pid = rec_id.lstrip("/")
        if not pid or pid in seen:
            continue

        coord = _pick_europeana_coord(it)
        if not coord:
            continue
        lat, lng = coord
        if not (37.4 <= lat <= 38.5 and 23.1 <= lng <= 24.3):
            continue

        prev_list = it.get("edmPreview") or []
        prev_url = str(prev_list[0]) if prev_list else ""
        m_uri = uri_param_re.search(prev_url)
        if not m_uri:
            continue
        enc_uri = m_uri.group(1)

        title_raw = (it.get("title") or [""])[0]
        title = clean_str(title_raw, max_len=150).rstrip(" ;,:")
        if "panoramablatt" in title.lower():
            continue
        place = _pick_europeana_place(it, "")
        if not title:
            title = f"{place} Historical Photograph" if place else f"Athens City Museum #{pid}"

        year = None
        year_label = "1965–1970"
        for yv in it.get("year") or []:
            y = extract_year(yv)
            if y:
                year = y
                year_label = str(y)
                break
        if year is None:
            y2 = extract_year_from_title(title)
            if y2:
                year = y2
                year_label = str(y2)
        if year is None and _ATHENS_65_70_RE.search(title):
            year = 1965
            year_label = "1965–1970"
        if year is not None and (year < 1900 or year > 2004):
            continue

        pl_low = (place or "").lower()
        if not place or pl_low in ("greece", "ελλάδα", "athens", "αθήνα"):
            loc_str = "Athens, Greece"
        elif "greece" not in pl_low and "athens" not in pl_low:
            loc_str = f"{place}, Athens, Greece"
        else:
            loc_str = place
        notes = clean_str(f"{loc_str} · Athens City Museum (Vouros-Eutaxias Foundation) · CC0 1.0", max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 450, 340, enc_uri, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "athensmuseum",
        "title": "Athens City Museum — Historic Athens & Attica Streetscapes (1958–1970)",
        "shortTitle": "Historic Athens (Athens City Museum)",
        "badge": "ATH",
        "city": "Athens, Piraeus, Kolonaki, Neo Faliro & Attica, Greece",
        "sourceUrl": "https://www.europeana.eu/en/search?query=DATA_PROVIDER%3A%22Athens%20City%20Museum%20%E2%80%93%20Vouros-Eutaxias%20Foundation%22",
        "publisher": "Athens City Museum – Vouros-Eutaxias Foundation (via SearchCulture.gr & Europeana)",
        "rights": (
            "Geolocated historical photographs of Athens, Piraeus, Kolonaki, and Attica neighborhoods (1958–1970) "
            "from the Athens City Museum – Vouros-Eutaxias Foundation, dedicated to the Public Domain (CC0 1.0) via Europeana."
        ),
        "center": [37.9838, 23.7275],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(raw_items), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "preview": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "full": "https://api.europeana.eu/thumbnail/v2/url.json?uri={v}&type=IMAGE",
                "page": "https://www.europeana.eu/item/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 52. Swedish National Heritage Board — Riksantikvarieämbetet (1860–2004, Commons)
# ---------------------------------------------------------------------------
_RAA_SUFFIX_RE = re.compile(r"\s*(?:\(\d{7,12}\)|-\s*KMB\s*-\s*[A-Za-z0-9_-]+)\s*$", re.I)
_RAA_NONPHOTO_RE = re.compile(
    r"\b(?:map|plan|drawing|blueprint|sketch|painting|engraving|karta|ritning|teckning|målning|gravyr)\b",
    re.I,
)


def build_swedenheritage(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[52/52] Building Swedish National Heritage Board — Riksantikvarieämbetet (1860–2004)...", flush=True)
    cache_file = (raw_cache / "swedenheritage_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap nearcoord:1200km,60,15 "Riksantikvarieämbetet"',
            "Swedish National Heritage Board",
            max_results=5000,
            use_thumb=False,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (55.2 <= lat <= 69.2 and 10.8 <= lng <= 24.3):
            continue

        raw_dt = (r.get("dt") or "").strip()
        year = extract_year(raw_dt) if raw_dt else None
        if year is None:
            year = extract_year_from_title(str(r.get("t") or ""))
        if year is None or not (1850 <= year <= 2004):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _RAA_SUFFIX_RE.sub("", raw_t).strip(" -,;:")
        if _RAA_NONPHOTO_RE.search(raw_t):
            continue
        title = clean_str(raw_t, max_len=155) or f"Swedish National Heritage #{pid}"

        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        year_label = raw_dt_clean if (raw_dt_clean and len(raw_dt_clean) <= 22) else str(year)
        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain / CC BY"
        notes_parts = ["Sweden"]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "okänd", "riksantikvarieämbetet"):
            notes_parts.append(art)
        notes_parts.append(f"Swedish National Heritage Board (RAÄ) · {lic}")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append(
            [pid, title, year_label, year, notes, int(r.get("w") or 960), int(r.get("h") or 720), img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "swedenheritage",
        "title": "Swedish National Heritage Board — Riksantikvarieämbetet (1860–2004)",
        "shortTitle": "Sweden Heritage Archive (RAÄ)",
        "badge": "RAA",
        "city": "Gotland, Skåne, Uppland, Västergötland, Dalarna & All Sweden",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_Riksantikvarie%C3%A4mbetet",
        "publisher": "Riksantikvarieämbetet — Swedish National Heritage Board (KMB via Wikimedia Commons)",
        "rights": (
            "Geolocated historical architectural, village, church, and archaeological heritage photographs across "
            "Sweden (1860–2004) from the Swedish National Heritage Board (Riksantikvarieämbetet / KMB), published "
            "under Creative Commons Attribution (CC BY) or Public Domain via Wikimedia Commons."
        ),
        "center": [59.8, 15.6],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# Shared ArcGIS Helpers for Turn 11 (No-Geometry Paging, Centroids & Attachments)
# ---------------------------------------------------------------------------
def _fetch_arcgis_query_pages(
    layer_url: str,
    where: str,
    out_fields: str,
    order_field: str = "OBJECTID",
    page_size: int = 2000,
    return_geometry: bool = False,
    return_centroid: bool = False,
    label: str = "ArcGIS",
) -> list[dict]:
    """Paginate an ArcGIS FeatureServer layer with retries (supports returnCentroid/no-geom)."""
    features = []
    offset = 0
    while True:
        qparams = {
            "where": where,
            "outFields": out_fields,
            "orderByFields": f"{order_field} ASC",
            "resultOffset": str(offset),
            "resultRecordCount": str(page_size),
            "returnGeometry": "true" if return_geometry else "false",
            "f": "json",
        }
        if return_geometry or return_centroid:
            qparams["outSR"] = "4326"
        if return_centroid:
            qparams["returnCentroid"] = "true"
        url = f"{layer_url}/query?{urllib.parse.urlencode(qparams)}"
        data = None
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if "error" in data:
                    raise RuntimeError(str(data["error"]))
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (2**attempt))
        if data is None:
            raise RuntimeError(f"{label} fetch failed at offset {offset}: {last_err}")
        batch = data.get("features") or []
        if not batch:
            break
        features.extend(batch)
        if len(features) % 10000 < len(batch) or len(batch) < page_size:
            print(f"    [{label}] fetched {len(features):,} rows...", flush=True)
        if len(batch) < page_size and not data.get("exceededTransferLimit"):
            break
        offset += len(batch)
        time.sleep(0.05)
    return features


def _fetch_arcgis_attachments_map(
    layer_url: str,
    object_ids: list[int],
    prefer_name_substr: str = "",
    batch_size: int = 120,
    label: str = "ArcGIS-Att",
) -> dict[int, tuple[int, str]]:
    """Batch-fetch primary image/jpeg attachment (att_id, name) keyed by parentObjectId."""
    out: dict[int, tuple[int, str]] = {}
    for start in range(0, len(object_ids), batch_size):
        chunk = object_ids[start : start + batch_size]
        url = f"{layer_url}/queryAttachments?" + urllib.parse.urlencode(
            {"objectIds": ",".join(str(i) for i in chunk), "f": "json"}
        )
        data = None
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if "error" in data:
                    raise RuntimeError(str(data["error"]))
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (2**attempt))
        if data is None:
            raise RuntimeError(f"{label} attachment fetch failed at {start}: {last_err}")
        for grp in data.get("attachmentGroups") or []:
            oid = int(grp.get("parentObjectId") or 0)
            infos = [
                ai
                for ai in (grp.get("attachmentInfos") or [])
                if "image/" in str(ai.get("contentType") or "").lower()
                or str(ai.get("name") or "").lower().endswith((".jpg", ".jpeg", ".png"))
            ]
            if not oid or not infos:
                continue
            pick = None
            if prefer_name_substr:
                for ai in infos:
                    if prefer_name_substr.lower() in str(ai.get("name") or "").lower():
                        pick = ai
                        break
            if pick is None:
                pick = max(infos, key=lambda x: int(x.get("size") or 0))
            out[oid] = (int(pick["id"]), str(pick.get("name") or ""))
        if (start + batch_size) % 600 < batch_size or start + batch_size >= len(object_ids):
            print(f"    [{label}] mapped {len(out):,}/{len(object_ids):,} attachments...", flush=True)
        time.sleep(0.05)
    return out


# ---------------------------------------------------------------------------
# 53. South Australia Historical Aerial Photography (1935–1969, DEW SA CC BY 4.0)
# ---------------------------------------------------------------------------
SA_AERIALS_LAYER = (
    "https://services-ap1.arcgis.com/G7iVcvOu3F7YCq11/arcgis/rest/services/PhotoCentres/FeatureServer/0"
)
_SA_FNAME_RE = re.compile(r"^[A-Za-z0-9_-]{4,40}$")


def build_saaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[53/57] Building South Australia Historical Aerial Photography (DEW SA, CC BY 4.0)...", flush=True)
    cache_file = (raw_cache / "saaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        feats = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        feats = _fetch_arcgis_query_pages(
            SA_AERIALS_LAYER,
            where="THUMBNAIL='Y' AND PHOTO_YEAR>=1935 AND PHOTO_YEAR<=1969",
            out_fields="OBJECTID,FILE_NAME,SURVEY_NO,FRAME_NO,LATITUDE,LONGITUDE,PHOTO_DATE,PHOTO_YEAR,SCALE,PROJECT",
            order_field="OBJECTID",
            page_size=2000,
            return_geometry=False,
            label="SA-Aerials",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(feats, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    def _pack_for_max_year(max_yr: int):
        buckets = defaultdict(list)
        seen = set()
        for f in feats:
            a = f.get("attributes") or {}
            fname = str(a.get("FILE_NAME") or "").strip()
            if not fname or fname in seen or not _SA_FNAME_RE.match(fname):
                continue
            try:
                yr = int(a.get("PHOTO_YEAR"))
            except Exception:
                continue
            if not (1935 <= yr <= max_yr):
                continue
            try:
                lat = round(float(a.get("LATITUDE")), 5)
                lng = round(float(a.get("LONGITUDE")), 5)
            except Exception:
                continue
            if not (-38.5 <= lat <= -25.8 and 128.5 <= lng <= 141.5):
                continue

            proj = clean_str(a.get("PROJECT"), max_len=75)
            survey = clean_str(a.get("SURVEY_NO"), max_len=16)
            frame = clean_str(a.get("FRAME_NO"), max_len=16)
            scale_raw = a.get("SCALE")
            try:
                scale_int = int(float(scale_raw)) if scale_raw else 0
            except Exception:
                scale_int = 0

            dt_label = str(yr)
            pdate = a.get("PHOTO_DATE")
            if isinstance(pdate, (int, float)):
                try:
                    dt_obj = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(
                        milliseconds=float(pdate)
                    )
                    if 1935 <= dt_obj.year <= max_yr:
                        dt_label = dt_obj.strftime("%Y-%m-%d")
                except Exception:
                    pass

            if proj:
                title = clean_str(f"{proj} — Aerial Frame {survey}/{frame}" if (survey and frame) else f"{proj} — Aerial {fname}", max_len=130)
                place = f"{proj}, South Australia" if "south australia" not in proj.lower() else proj
            else:
                title = clean_str(f"South Australia Aerial Survey {survey}/{frame}" if (survey and frame) else f"South Australia Aerial {fname}", max_len=130)
                place = "South Australia"

            notes_bits = [place]
            if 500 <= scale_int <= 250000:
                notes_bits.append(f"1:{scale_int:,}")
            notes_bits.append("SA DEW (CC BY 4.0)")
            notes = clean_str(" · ".join(notes_bits), max_len=145)

            seen.add(fname)
            buckets[(lat, lng)].append([fname, title, dt_label, yr, notes, 920, 920, None, None, None])

        locs = pack_locations(buckets)
        cnt = sum(len(loc[2]) for loc in locs)
        return locs, cnt

    max_year = 1969
    locations, count = _pack_for_max_year(max_year)
    est_bytes = len(json.dumps(locations, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    if est_bytes > 24_200_000:
        print(f"  [SA-Aerials] 1935–1969 size {est_bytes/(1024*1024):.2f} MiB > 23.1 MiB budget; trimming cleanly to 1935–1965...", flush=True)
        max_year = 1965
        locations, count = _pack_for_max_year(max_year)

    payload = {
        "slug": "saaerials",
        "title": f"South Australia Historical Aerial Photography (1948–{max_year})",
        "shortTitle": f"South Australia Aerials (1948–{max_year})",
        "badge": "SA",
        "city": "Adelaide, Barossa, Flinders Ranges, Kangaroo Island & South Australia",
        "sourceUrl": "https://experience.arcgis.com/experience/1db9627ffe734dbdaca6b99f8b720f83",
        "publisher": "Department for Environment and Water, Government of South Australia (CC BY 4.0)",
        "rights": (
            f"Geolocated historical aerial survey frames across South Australia (1948–{max_year}) published by the "
            "Department for Environment and Water (Government of South Australia) via data.sa.gov.au & WaterConnect "
            "under Creative Commons Attribution 4.0 International (CC BY 4.0)."
        ),
        "center": [-34.6, 138.6],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(feats), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://apps.waterconnect.sa.gov.au/Photography/{v}_qv.jpg",
                "preview": "https://apps.waterconnect.sa.gov.au/Photography/{v}_qv.jpg",
                "full": "https://apps.waterconnect.sa.gov.au/Photography/{v}_qv.jpg",
                "page": "https://experience.arcgis.com/experience/1db9627ffe734dbdaca6b99f8b720f83",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 54. Western University Libraries — Southern Ontario Historic Air Photos (1922–1974)
# ---------------------------------------------------------------------------
UWO_AIR_LAYER = (
    "https://services.arcgis.com/rGKxabTU9mcXMw7k/arcgis/rest/services/"
    "Western_Libraries_Air_Photo_Collection_Public_View/FeatureServer/0"
)
_UWO_FAST_YEARS = ("1922", "1942", "1945", "1946", "1950", "1955", "1960", "1974")
_UWO_URL_RE = re.compile(r"^https?://www\.lib\.uwo\.ca/madgic/projects/ldn_airphotos/(.+\.jpg)$", re.I)


def build_ontarioair(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[54/57] Building Western University Libraries — Southern Ontario Historic Air Photos (1922–1974)...", flush=True)
    cache_file = (raw_cache / "ontarioair_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        feats = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        yr_sql = ",".join(f"'{y}'" for y in _UWO_FAST_YEARS)
        feats = _fetch_arcgis_query_pages(
            UWO_AIR_LAYER,
            where=f"Download_Photo IS NOT NULL AND Capture_Year IN ({yr_sql})",
            out_fields="ObjectId,County,Roll_Number,Line_Number,Photo_Number,Latitude,Longitude,Download_Photo,Photo_Scale,Capture_Year,Capture_Season,Source",
            order_field="ObjectId",
            page_size=2000,
            return_geometry=False,
            label="UWO-OntarioAir",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(feats, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for f in feats:
        a = f.get("attributes") or {}
        dp = str(a.get("Download_Photo") or "").strip()
        m = _UWO_URL_RE.match(dp)
        if not m:
            continue
        rel_path = urllib.parse.quote(m.group(1).strip(), safe="/-_.")
        try:
            lat = round(float(a.get("Latitude")), 5)
            lng = round(float(a.get("Longitude")), 5)
        except Exception:
            continue
        if not (42.5 <= lat <= 43.6 and -82.2 <= lng <= -80.4):
            continue
        yr = extract_year(str(a.get("Capture_Year") or ""))
        if yr is None or not (1920 <= yr <= 2004):
            continue

        oid = str(a.get("ObjectId") or "").strip()
        roll = clean_str(a.get("Roll_Number"), max_len=24)
        line = clean_str(a.get("Line_Number"), max_len=24)
        pnum = clean_str(a.get("Photo_Number"), max_len=24)
        pid = clean_str(f"{yr}_{roll or line or oid}_{pnum}" if pnum else f"{yr}_{oid}", max_len=40)
        if pid in seen:
            pid = f"{pid}_{oid}"
        if pid in seen:
            continue

        county = clean_str(a.get("County"), max_len=36) or "Middlesex"
        scale = clean_str(a.get("Photo_Scale"), max_len=24)
        season = clean_str(a.get("Capture_Season"), max_len=24)
        src = clean_str(a.get("Source"), max_len=55)

        ref_tag = f"{roll or line} #{pnum}".strip() if (roll or line or pnum) else f"#{oid}"
        title = clean_str(f"London & {county} County, ON — Air Photo {ref_tag} ({yr})", max_len=140)
        year_label = f"{season} {yr}" if (season and season.lower() not in ("unknown", "none", "n/a")) else str(yr)

        notes_bits = [f"London & {county} County, Ontario, Canada"]
        if scale and scale.lower() not in ("unknown", "none", "0"):
            notes_bits.append(f"Scale {scale}")
        if src:
            notes_bits.append(src)
        notes_bits.append("Western Libraries Map & Data Centre (CC BY 4.0)")
        notes = clean_str(" · ".join(notes_bits), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, yr, notes, 1200, 1200, rel_path, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "ontarioair",
        "title": "Western University Libraries — Southern Ontario Historic Air Photos (1922–1974)",
        "shortTitle": "Southern Ontario Air Photos (Western U)",
        "badge": "ON",
        "city": "London & Middlesex County, Ontario, Canada",
        "sourceUrl": "https://www.lib.uwo.ca/madgic/airphotos.html",
        "publisher": "Western University Libraries Map & Data Centre (CC BY 4.0)",
        "rights": (
            "Geolocated historical vertical aerial photographs (1922–1974) of London and Middlesex County, Ontario, "
            "published by Western University Libraries Map & Data Centre under Creative Commons Attribution 4.0 International (CC BY 4.0)."
        ),
        "center": [42.9849, -81.2453],
        "zoom": 11,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(feats), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://www.lib.uwo.ca/madgic/projects/ldn_airphotos/{v}",
                "preview": "https://www.lib.uwo.ca/madgic/projects/ldn_airphotos/{v}",
                "full": "https://www.lib.uwo.ca/madgic/projects/ldn_airphotos/{v}",
                "page": "https://www.lib.uwo.ca/madgic/airphotos.html",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 55. Quabbin Reservoir & Ware River Drowned Towns Archive (1927–1950, MA DCR / BPL)
# ---------------------------------------------------------------------------
QUABBIN_PARCELS_LAYER = (
    "https://services1.arcgis.com/7iJyYTjCtKsZS1LR/arcgis/rest/services/"
    "Quabbin_Reservation_Acquisition_Parcels_(Public_View)/FeatureServer/0"
)
WARE_PARCELS_LAYER = (
    "https://services1.arcgis.com/7iJyYTjCtKsZS1LR/arcgis/rest/services/"
    "Ware_River_Reservation_Acquisition_Parcels/FeatureServer/0"
)
QUABBIN_PHOTOS_LAYER = (
    "https://services1.arcgis.com/7iJyYTjCtKsZS1LR/arcgis/rest/services/MDWSC_Photo_Links/FeatureServer/0"
)
WARE_PHOTOS_LAYER = (
    "https://services1.arcgis.com/7iJyYTjCtKsZS1LR/arcgis/rest/services/MDWSC_Ware_River_Photo_Links/FeatureServer/0"
)
_QUABBIN_DC_COLLECTIONS = [
    (
        "quabbin",
        "Massachusetts Metropolitan District Water Supply Commission, Quabbin Reservoir, Photographs of Real Estate in the Swift River Valley, and of General Engineering of Quabbin Reservoir, 1927-1950",
    ),
    (
        "wareriver",
        "Massachusetts Metropolitan District Water Supply Commission, Quabbin Reservoir, Photographs of Real Estate, Sanitary Conditions, and Flooding in the Ware River Watershed, and of General Engineering, 1928-1948",
    ),
]
_DC_ID_RE = re.compile(r"(commonwealth:[a-z0-9]+)", re.I)


def _fetch_dc_collection_iiif_map(col_name: str, label: str) -> dict[str, str]:
    """Fetch Digital Commonwealth collection JSON pages to map commonwealth:<id> -> exemplary_image_ssi."""
    img_map: dict[str, str] = {}
    page = 1
    total_pages = 1
    while page <= total_pages:
        url = "https://www.digitalcommonwealth.org/search.json?" + urllib.parse.urlencode(
            {"f[collection_name_ssim][]": col_name, "per_page": "100", "page": str(page)}
        )
        data = None
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (2**attempt))
        if data is None:
            raise RuntimeError(f"Digital Commonwealth {label} page {page} failed: {last_err}")
        pages_meta = (data.get("meta") or {}).get("pages") or {}
        total_pages = int(pages_meta.get("total_pages") or 1)
        docs = data.get("data") or []
        for d in docs:
            cid = str(d.get("id") or "").strip()
            attrs = d.get("attributes") or {}
            ex_img = str(attrs.get("exemplary_image_ssi") or "").strip()
            if cid and ex_img:
                img_map[cid] = ex_img
        if page % 10 == 0 or page == total_pages:
            print(f"    [DC-{label}] page {page}/{total_pages} ({len(img_map):,} IIIF IDs)...", flush=True)
        page += 1
        time.sleep(0.08)
    return img_map


def build_quabbin(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[55/57] Building Quabbin Reservoir & Ware River Drowned Towns Archive (1927–1950)...", flush=True)
    cache_file = (raw_cache / "quabbin_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        bundle = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        q_parcels = _fetch_arcgis_query_pages(
            QUABBIN_PARCELS_LAYER,
            where="Unique_Id IS NOT NULL",
            out_fields="OBJECTID,Unique_Id,Town,County,Owner,TakenYear",
            order_field="OBJECTID",
            page_size=2000,
            return_geometry=False,
            return_centroid=True,
            label="Quabbin-Parcels",
        )
        w_parcels = _fetch_arcgis_query_pages(
            WARE_PARCELS_LAYER,
            where="Unique_Id IS NOT NULL",
            out_fields="OBJECTID_1,Unique_Id,Town,Owner,TakenYear",
            order_field="OBJECTID_1",
            page_size=2000,
            return_geometry=False,
            return_centroid=True,
            label="WareRiver-Parcels",
        )
        q_links = _fetch_arcgis_query_pages(
            QUABBIN_PHOTOS_LAYER,
            where="URL IS NOT NULL AND Parcel_ID IS NOT NULL",
            out_fields="OBJECTID,URL,Parcel_ID,File_name,Primary_title,Other_title_information,Photographer_Name,Photo_Date,DPLA_rights_statement",
            order_field="OBJECTID",
            page_size=2000,
            return_geometry=False,
            label="Quabbin-Links",
        )
        w_links = _fetch_arcgis_query_pages(
            WARE_PHOTOS_LAYER,
            where="URL IS NOT NULL AND Parcel_ID IS NOT NULL",
            out_fields="FID,URL,Parcel_ID,File_name,Primary_title,Other_title_information,Photographer_Name,Photo_Date,DPLA_rights_statement",
            order_field="FID",
            page_size=2000,
            return_geometry=False,
            label="WareRiver-Links",
        )
        iiif_map: dict[str, str] = {}
        for lbl, cname in _QUABBIN_DC_COLLECTIONS:
            iiif_map.update(_fetch_dc_collection_iiif_map(cname, lbl))
        bundle = {
            "q_parcels": q_parcels,
            "w_parcels": w_parcels,
            "q_links": q_links,
            "w_links": w_links,
            "iiif_map": iiif_map,
        }
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(bundle, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    # Avoid duplicating any commonwealth:<id> already present in digitalcommonwealth.json
    existing_dc_ids = set()
    dc_path = out_dir / "digitalcommonwealth.json"
    if dc_path.exists():
        try:
            dc_data = json.loads(dc_path.read_text(encoding="utf-8"))
            for loc in dc_data.get("locations") or []:
                for item in loc[2]:
                    existing_dc_ids.add(str(item[0]))
        except Exception:
            pass

    def _index_parcels(rows: list[dict]) -> dict[str, tuple[float, float, str, str]]:
        idx = {}
        for r in rows:
            a = r.get("attributes") or {}
            c = r.get("centroid") or {}
            uid = str(a.get("Unique_Id") or "").strip()
            if not uid or c.get("x") is None or c.get("y") is None:
                continue
            lat = round(float(c["y"]), 5)
            lng = round(float(c["x"]), 5)
            if not (42.1 <= lat <= 42.75 and -72.6 <= lng <= -71.7):
                continue
            town = clean_str(a.get("Town"), max_len=40)
            owner = clean_str(a.get("Owner"), max_len=60)
            idx[uid] = (lat, lng, town, owner)
        return idx

    q_idx = _index_parcels(bundle.get("q_parcels") or [])
    w_idx = _index_parcels(bundle.get("w_parcels") or [])
    iiif_map = bundle.get("iiif_map") or {}

    buckets = defaultdict(list)
    seen = set()
    total_raw = len(bundle.get("q_links") or []) + len(bundle.get("w_links") or [])

    for region_lbl, links, p_idx in [
        ("Quabbin Reservoir / Swift River Valley", bundle.get("q_links") or [], q_idx),
        ("Ware River Watershed", bundle.get("w_links") or [], w_idx),
    ]:
        for f in links:
            a = f.get("attributes") or {}
            pid_key = str(a.get("Parcel_ID") or "").strip()
            pinfo = p_idx.get(pid_key)
            if not pinfo:
                continue
            m = _DC_ID_RE.search(str(a.get("URL") or ""))
            if not m:
                continue
            cid = m.group(1)
            if cid in seen or cid in existing_dc_ids:
                continue
            ex_img = iiif_map.get(cid)
            if not ex_img:
                continue
            # Ensure NoC-US / Public Domain rights
            rights_u = str(a.get("DPLA_rights_statement") or "").lower()
            if rights_u and "noc-us" not in rights_u and "publicdomain" not in rights_u and "nkcr" not in rights_u:
                continue

            lat, lng, town, owner = pinfo
            title = clean_str(a.get("Primary_title"), max_len=155)
            if not title:
                title = f"Parcel {pid_key} — {town or region_lbl}"

            year = None
            year_label = "1927–1950"
            pdate = a.get("Photo_Date")
            if isinstance(pdate, (int, float)):
                try:
                    dt_obj = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(
                        milliseconds=float(pdate)
                    )
                    if 1920 <= dt_obj.year <= 1960:
                        year = dt_obj.year
                        year_label = dt_obj.strftime("%Y-%m-%d")
                except Exception:
                    pass
            elif isinstance(pdate, str) and pdate.strip():
                yr_s = extract_year(pdate)
                if yr_s and 1920 <= yr_s <= 1960:
                    year = yr_s
                    year_label = pdate.strip()[:16]
            if year is None:
                yr_t = extract_year_from_title(title)
                if yr_t and 1920 <= yr_t <= 1960:
                    year = yr_t
                    year_label = str(yr_t)

            photog_raw = str(a.get("Photographer_Name") or "")
            photog_parts = [p.strip() for p in photog_raw.split("||") if p.strip() and "Metropolitan District" not in p]
            photog = clean_str(photog_parts[0], max_len=45) if photog_parts else ""

            place_str = f"{town}, MA ({region_lbl.split(' / ')[0]})" if town else f"{region_lbl}, MA"
            notes_bits = [place_str, f"Parcel {pid_key}"]
            if photog:
                notes_bits.append(photog)
            notes_bits.append("MA DCR Archives / Digital Commonwealth (NoC-US)")
            notes = clean_str(" · ".join(notes_bits), max_len=185)

            seen.add(cid)
            buckets[(lat, lng)].append([cid, title, year_label, year, notes, 1200, 900, ex_img, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "quabbin",
        "title": "Quabbin Reservoir & Ware River Drowned Towns Archive (1927–1950)",
        "shortTitle": "Quabbin Drowned Towns (MA DCR)",
        "badge": "QBN",
        "city": "Dana, Enfield, Greenwich, Prescott & Ware River Valley, MA",
        "sourceUrl": "https://www.digitalcommonwealth.org/collections/commonwealth:qr46v2804",
        "publisher": "Massachusetts Department of Conservation & Recreation (DCR) Archives & Digital Commonwealth (NoC-US)",
        "rights": (
            "Parcel-level geolocated real-estate and engineering photographs (1927–1950) documenting the four disincorporated "
            "Swift River Valley towns (Dana, Enfield, Greenwich, Prescott) and Ware River Watershed prior to flooding for "
            "Quabbin Reservoir. No Known Copyright Restrictions (NoC-US 1.0) via MA DCR & Boston Public Library IIIF."
        ),
        "center": [42.39, -72.25],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_raw, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://iiif.digitalcommonwealth.org/iiif/2/{v}/full/300,/0/default.jpg",
                "preview": "https://iiif.digitalcommonwealth.org/iiif/2/{v}/full/900,/0/default.jpg",
                "full": "https://iiif.digitalcommonwealth.org/iiif/2/{v}/full/1400,/0/default.jpg",
                "page": "https://www.digitalcommonwealth.org/search/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 56. Kyoto University Dept. of Geography — Vintage Postcards of Japan (1900s–1930s)
# ---------------------------------------------------------------------------
KYOTO_POSTCARDS_LAYER = (
    "https://services.arcgis.com/wlVTGRSYTzAbjjiC/arcgis/rest/services/kyotouniv_postcard/FeatureServer/0"
)
_JP_KANJI_DIGITS = {"〇": 0, "零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_JP_ERA_RE = re.compile(r"(明治|大正|昭和)\s*(元|[0-9０-９一二三四五六七八九十〇零]{1,3})\s*年")
_KYOTO_COPY_RE = re.compile(r"\(c\)\s*Department of Geography.*$", re.I)


def _parse_jp_era_year(text: str) -> int | None:
    """Extract Western year from Meiji/Taishō/Shōwa Japanese era notation (<= 1945)."""
    if not text:
        return None
    m = _JP_ERA_RE.search(text)
    if not m:
        return None
    era, raw_num = m.group(1), m.group(2)
    base = {"明治": 1867, "大正": 1911, "昭和": 1925}[era]
    if raw_num == "元":
        n = 1
    else:
        # Fullwidth digits to ASCII
        asc = raw_num.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
        if asc.isdigit():
            n = int(asc)
        else:
            n = 0
            if "十" in asc:
                parts = asc.split("十", 1)
                tens = _JP_KANJI_DIGITS.get(parts[0], 1) if parts[0] else 1
                ones = _JP_KANJI_DIGITS.get(parts[1], 0) if parts[1] else 0
                n = tens * 10 + ones
            else:
                for ch in asc:
                    if ch in _JP_KANJI_DIGITS:
                        n = n * 10 + _JP_KANJI_DIGITS[ch]
    if n <= 0:
        return None
    yr = base + n
    return yr if 1885 <= yr <= 1945 else None


def build_kyotopostcards(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[56/57] Building Kyoto University Dept. of Geography — Vintage Postcards of Japan (1900s–1930s)...", flush=True)
    cache_file = (raw_cache / "kyotopostcards_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        bundle = json.loads(cache_file.read_text(encoding="utf-8"))
        feats = bundle["features"]
        att_map = {int(k): tuple(v) for k, v in bundle["attachments"].items()}
    else:
        feats = _fetch_arcgis_query_pages(
            KYOTO_POSTCARDS_LAYER,
            where="Hidden=0 OR Hidden IS NULL",
            out_fields="FID,Name,Description,LocationName,Hidden",
            order_field="FID",
            page_size=2000,
            return_geometry=True,
            label="Kyoto-Postcards",
        )
        oids = [int((f.get("attributes") or {}).get("FID") or 0) for f in feats if (f.get("attributes") or {}).get("FID")]
        att_map = _fetch_arcgis_attachments_map(
            KYOTO_POSTCARDS_LAYER,
            oids,
            prefer_name_substr="PrimaryPhoto",
            batch_size=120,
            label="Kyoto-Att",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps({"features": feats, "attachments": att_map}, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )

    buckets = defaultdict(list)
    seen = set()
    for f in feats:
        a = f.get("attributes") or {}
        g = f.get("geometry") or {}
        fid = int(a.get("FID") or 0)
        if not fid or fid in seen or fid not in att_map:
            continue
        if g.get("x") is None or g.get("y") is None:
            continue
        lat = round(float(g["y"]), 5)
        lng = round(float(g["x"]), 5)
        if not (-60.0 <= lat <= 75.0 and -180.0 <= lng <= 180.0) or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue

        att_id, _ = att_map[fid]
        raw_name = clean_str(a.get("Name"), max_len=110)
        raw_desc = html_lib.unescape(str(a.get("Description") or ""))
        desc_lines = [clean_str(re.sub(r"<[^>]+>", " ", ln), max_len=120) for ln in re.split(r"<br\s*/?>|\r?\n", raw_desc)]
        desc_lines = [ln for ln in desc_lines if ln and not _KYOTO_COPY_RE.match(ln)]

        first_caption = ""
        for ln in desc_lines:
            if not ln.startswith(("NO：", "NO:", "種別：", "発行所：")):
                first_caption = ln
                break

        if raw_name and first_caption and first_caption not in raw_name:
            title = clean_str(f"{raw_name} — {first_caption}", max_len=150)
        else:
            title = clean_str(raw_name or first_caption or f"Kyoto University Vintage Postcard #{fid}", max_len=150)

        full_text = f"{raw_name} {' '.join(desc_lines)}"
        year = _parse_jp_era_year(full_text)
        if year is None:
            m_yr = re.search(r"\b(189\d|19[0-3]\d|194[0-5])\b", full_text)
            if m_yr:
                year = int(m_yr.group(1))
        year_label = str(year) if year else "1900s–1930s"

        place_str = raw_name or "Japan"
        if 24.0 <= lat <= 46.0 and 122.0 <= lng <= 146.5 and "japan" not in place_str.lower():
            place_str = f"{place_str}, Japan"

        extra_desc = " / ".join(ln for ln in desc_lines[1:3] if not ln.startswith(("NO：", "NO:", "種別：")))
        notes_bits = [place_str]
        if extra_desc:
            notes_bits.append(clean_str(extra_desc, max_len=85))
        notes_bits.append("Dept. of Geography, Kyoto University (Esri Japan)")
        notes = clean_str(" · ".join(notes_bits), max_len=185)

        seen.add(fid)
        img_key = f"{fid}|{att_id}"
        buckets[(lat, lng)].append([str(fid), title, year_label, year, notes, 1200, 820, img_key, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "kyotopostcards",
        "title": "Kyoto University Dept. of Geography — Vintage Postcards of Japan (1900s–1930s)",
        "shortTitle": "Japan Vintage Postcards (Kyoto Univ.)",
        "badge": "JP",
        "city": "Hokkaido, Honshu, Kyoto, Tokyo, Shikoku, Kyushu & Japan",
        "sourceUrl": "https://www.bun.kyoto-u.ac.jp/geography/the-postcard-collection/",
        "publisher": "Department of Geography, Graduate School of Letters, Kyoto University (with Esri Japan)",
        "rights": (
            "Geolocated early 20th-century Meiji, Taishō, and early Shōwa vintage postcards (pre-1938) archived for over 80 years "
            "by the Department of Geography, Graduate School of Letters, Kyoto University and released publicly for historical and "
            "geographical exploration with Esri Japan."
        ),
        "center": [36.2, 137.8],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(feats), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{KYOTO_POSTCARDS_LAYER}/{{v0}}/attachments/{{v1}}?w=400",
                "preview": f"{KYOTO_POSTCARDS_LAYER}/{{v0}}/attachments/{{v1}}?w=1200",
                "full": f"{KYOTO_POSTCARDS_LAYER}/{{v0}}/attachments/{{v1}}?w=1200",
                "page": "https://www.bun.kyoto-u.ac.jp/geography/the-postcard-collection/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 57. Archives Municipales de Dijon — Vintage Postcards of Burgundy (1900–1940s)
# ---------------------------------------------------------------------------
DIJON_POSTCARDS_LAYER = (
    "https://services1.arcgis.com/5e9nT6GAayqss4ni/arcgis/rest/services/CARTES_POSTALES/FeatureServer/0"
)
DIJON_APP_URL = (
    "https://dijon-metropole.maps.arcgis.com/apps/instant/attachmentviewer/index.html"
    "?appid=c042e22098894d02b78a6d17a85f2358"
)


def build_dijonpostcards(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[57/57] Building Archives Municipales de Dijon — Vintage Postcards of Burgundy (1900–1940s)...", flush=True)
    cache_file = (raw_cache / "dijonpostcards_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        bundle = json.loads(cache_file.read_text(encoding="utf-8"))
        feats = bundle["features"]
        att_map = {int(k): tuple(v) for k, v in bundle["attachments"].items()}
    else:
        feats = _fetch_arcgis_query_pages(
            DIJON_POSTCARDS_LAYER,
            where="1=1",
            out_fields="OBJECTID,NOM,ID,DESCRIPTION,DATE,X,Y",
            order_field="OBJECTID",
            page_size=2000,
            return_geometry=True,
            label="Dijon-Postcards",
        )
        oids = [int((f.get("attributes") or {}).get("OBJECTID") or 0) for f in feats if (f.get("attributes") or {}).get("OBJECTID")]
        att_map = _fetch_arcgis_attachments_map(
            DIJON_POSTCARDS_LAYER,
            oids,
            prefer_name_substr="",
            batch_size=120,
            label="Dijon-Att",
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps({"features": feats, "attachments": att_map}, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )

    buckets = defaultdict(list)
    seen = set()
    seen_pids = set()
    for f in feats:
        a = f.get("attributes") or {}
        g = f.get("geometry") or {}
        oid = int(a.get("OBJECTID") or 0)
        if not oid or oid in seen or oid not in att_map:
            continue
        try:
            lat = round(float(g["y"] if g.get("y") is not None else a.get("Y")), 5)
            lng = round(float(g["x"] if g.get("x") is not None else a.get("X")), 5)
        except Exception:
            continue
        if not (47.15 <= lat <= 47.5 and 4.85 <= lng <= 5.25):
            continue

        raw_dt = a.get("DATE")
        year = None
        if isinstance(raw_dt, (int, float)):
            y_int = int(raw_dt)
            if y_int > 2004:
                continue
            if 1880 <= y_int <= 2004:
                year = y_int
        elif raw_dt:
            y_s = extract_year(str(raw_dt))
            if y_s and y_s > 2004:
                continue
            if y_s and 1880 <= y_s <= 2004:
                year = y_s

        nom = clean_str(a.get("NOM"), max_len=100)
        if year is None and nom:
            y_n = extract_year_from_title(nom.replace("_", " "))
            if y_n and 1880 <= y_n <= 2004:
                year = y_n

        ref_id = clean_str(a.get("ID"), max_len=30) or f"6 Fi {oid}"
        desc = clean_str(a.get("DESCRIPTION"), max_len=150).rstrip(" .;,:")
        if not desc:
            fallback = re.sub(r"^6\s*Fi\s*\d+_?", "", nom, flags=re.I).replace("_", " ").strip()
            desc = clean_str(fallback.capitalize(), max_len=140) or f"Dijon Carte Postale ({ref_id})"
        title = clean_str(desc, max_len=150)

        year_label = str(year) if year else "Early 1900s"
        notes = clean_str(
            f"Dijon, Burgundy, France · Cote {ref_id} · Archives Municipales de Dijon (Série 6 Fi)",
            max_len=175,
        )

        att_id, _ = att_map[oid]
        seen.add(oid)
        img_key = f"{oid}|{att_id}"
        base_pid = clean_str(ref_id.replace(" ", "_"), max_len=30) or str(oid)
        pid = base_pid if base_pid not in seen_pids else f"{base_pid}_{oid}"
        seen_pids.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1200, 760, img_key, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "dijonpostcards",
        "title": "Archives Municipales de Dijon — Vintage Postcards of Burgundy (1900–1940s)",
        "shortTitle": "Dijon Vintage Postcards (Burgundy)",
        "badge": "DIJ",
        "city": "Dijon, Burgundy (Côte-d'Or), France",
        "sourceUrl": DIJON_APP_URL,
        "publisher": "Dijon Métropole — Archives Municipales de Dijon (Série 6 Fi)",
        "rights": (
            "Geolocated historical postcards of Dijon and Burgundy (Série 6 Fi, early 20th century) digitized and mapped "
            "by Dijon Métropole & Archives Municipales de Dijon (public municipal archival collection)."
        ),
        "center": [47.322, 5.0415],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(feats), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{DIJON_POSTCARDS_LAYER}/{{v0}}/attachments/{{v1}}?w=400",
                "preview": f"{DIJON_POSTCARDS_LAYER}/{{v0}}/attachments/{{v1}}?w=1200",
                "full": f"{DIJON_POSTCARDS_LAYER}/{{v0}}/attachments/{{v1}}?w=1200",
                "page": DIJON_APP_URL,
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# Turn 12 Shared Helpers (Stdlib-only UTM Zone 55S & Base32 Geohash decoders)
# ---------------------------------------------------------------------------
def _utm55s_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """Convert GDA94 / MGA Zone 55 (UTM 55S, Tasmania) coordinates to WGS84 (lat, lng)."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    k0 = 0.9996
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    x = easting - 500000.0
    y = northing - 10000000.0
    m_val = y / k0
    mu = m_val / (a * (1.0 - e2 / 4.0 - 3.0 * e2 * e2 / 64.0 - 5.0 * e2 * e2 * e2 / 256.0))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * (e1**3) / 32.0) * math.sin(2.0 * mu)
        + (21.0 * (e1**2) / 16.0 - 55.0 * (e1**4) / 32.0) * math.sin(4.0 * mu)
        + (151.0 * (e1**3) / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * (e1**4) / 512.0) * math.sin(8.0 * mu)
    )
    sinp = math.sin(phi1)
    cosp = math.cos(phi1)
    tanp = math.tan(phi1)
    n1 = a / math.sqrt(1.0 - e2 * sinp * sinp)
    t1 = tanp * tanp
    c1 = ep2 * cosp * cosp
    r1 = a * (1.0 - e2) / ((1.0 - e2 * sinp * sinp) ** 1.5)
    d = x / (n1 * k0)
    lat = phi1 - (n1 * tanp / r1) * (
        d * d / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 * c1 - 9.0 * ep2) * (d**4) / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 * t1 - 252.0 * ep2 - 3.0 * c1 * c1) * (d**6) / 720.0
    )
    lon = math.radians(147.0) + (
        d
        - (1.0 + 2.0 * t1 + c1) * (d**3) / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 * c1 + 8.0 * ep2 + 24.0 * t1 * t1) * (d**5) / 120.0
    ) / cosp
    return round(math.degrees(lat), 5), round(math.degrees(lon), 5)


_GEOHASH_B32 = "0123456789bcdefghjkmnpqrstuvwxyz"
_GEOHASH_MAP = {ch: idx for idx, ch in enumerate(_GEOHASH_B32)}


def _decode_geohash(gh: str) -> tuple[float, float] | None:
    """Decode a Base32 geohash string into (lat, lng)."""
    s = (gh or "").strip().lower()
    if not s:
        return None
    lat_lo, lat_hi = -90.0, 90.0
    lng_lo, lng_hi = -180.0, 180.0
    even_bit = True
    for ch in s:
        val = _GEOHASH_MAP.get(ch)
        if val is None:
            return None
        for mask in (16, 8, 4, 2, 1):
            if even_bit:
                mid = (lng_lo + lng_hi) * 0.5
                if val & mask:
                    lng_lo = mid
                else:
                    lng_hi = mid
            else:
                mid = (lat_lo + lat_hi) * 0.5
                if val & mask:
                    lat_lo = mid
                else:
                    lat_hi = mid
            even_bit = not even_bit
    return round((lat_lo + lat_hi) * 0.5, 5), round((lng_lo + lng_hi) * 0.5, 5)


# ---------------------------------------------------------------------------
# 58. Land Tasmania (LISTmap) — Historical Aerial Photography (1940–1979)
# ---------------------------------------------------------------------------
TAS_INDEX_BASE = "https://services.thelist.tas.gov.au/arcgis/rest/services/Public/Indexes/MapServer"
TAS_IMG_PREFIX = "https://apimages.nre.tas.gov.au/images/LandTasFilms/"
TAS_LAYERS = [
    (68, "1940s", 1945),
    (69, "1950s", 1955),
    (70, "1960s", 1965),
    (72, "1970s", 1975),
]


def build_tasmaniaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[58/62] Building Land Tasmania (LISTmap) Historical Aerial Photography (1940–1979)...", flush=True)
    cache_file = (raw_cache / "tasmaniaaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        layer_rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        layer_rows = []
        for lid, dec_lbl, fallback_yr in TAS_LAYERS:
            feats = _fetch_arcgis_query_pages(
                f"{TAS_INDEX_BASE}/{lid}",
                where="THUMBNAIL_LINK IS NOT NULL AND EASTING IS NOT NULL AND NORTHING IS NOT NULL",
                out_fields="OBJECTID,FILM_NO,FRAME,RUN_NO,FLY_DATE,FLY_SEASON,SCALE,PROJ_NAME,IMAGE_TYPE,THUMBNAIL_LINK,EASTING,NORTHING",
                order_field="OBJECTID",
                page_size=2000,
                return_geometry=False,
                label=f"Tasmania-{dec_lbl}",
            )
            for f in feats:
                a = f.get("attributes") or {}
                a["_fb_yr"] = fallback_yr
                a["_lid"] = lid
                layer_rows.append(a)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(layer_rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    def _pack_for_max_year(max_yr: int):
        buckets = defaultdict(list)
        seen_pids = set()
        seen_img = set()
        for a in layer_rows:
            thumb_url = str(a.get("THUMBNAIL_LINK") or "").strip()
            if not thumb_url.startswith(TAS_IMG_PREFIX):
                continue
            rel = thumb_url[len(TAS_IMG_PREFIX):]
            # Fix upstream zero-padding omissions on 1- or 2-digit alphanumeric frame numbers
            # (e.g. "0686/Thumbnails/0686_98A_thumb.jpg" -> ".../0686_098A_thumb.jpg").
            rel = re.sub(
                r"_(\d{1,2})([A-Za-z]*)_thumb\.jpg$",
                lambda m: f"_{int(m.group(1)):03d}{m.group(2)}_thumb.jpg",
                rel,
                flags=re.I,
            )
            if not rel or rel in seen_img or not rel.lower().endswith(".jpg"):
                continue
            try:
                east = float(a.get("EASTING"))
                north = float(a.get("NORTHING"))
                if east < 100000 or north < 5000000:
                    continue
                lat, lng = _utm55s_to_wgs84(east, north)
            except Exception:
                continue
            if not (-44.0 <= lat <= -39.3 and 143.5 <= lng <= 149.0):
                continue

            yr = None
            dt_label = ""
            fdate = a.get("FLY_DATE")
            if isinstance(fdate, (int, float)):
                try:
                    dt_obj = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(
                        milliseconds=float(fdate)
                    )
                    if 1938 <= dt_obj.year <= 2004:
                        yr = dt_obj.year
                        dt_label = dt_obj.strftime("%Y-%m-%d")
                except Exception:
                    pass
            fseason = clean_str(a.get("FLY_SEASON"), max_len=16)
            if yr is None and fseason:
                yr = extract_year(fseason)
            if yr is None:
                yr = int(a.get("_fb_yr") or 1960)
            if not (1938 <= yr <= max_yr):
                continue
            if not dt_label:
                dt_label = fseason or str(yr)

            film = clean_str(a.get("FILM_NO"), max_len=16)
            frame = clean_str(a.get("FRAME"), max_len=16)
            proj = clean_str(a.get("PROJ_NAME"), max_len=70)
            if proj and proj.isupper():
                proj = proj.title()
            run_no = clean_str(a.get("RUN_NO"), max_len=16)
            img_type = clean_str(a.get("IMAGE_TYPE"), max_len=24)
            scale_raw = a.get("SCALE")
            try:
                scale_int = int(float(scale_raw)) if scale_raw else 0
            except Exception:
                scale_int = 0

            tag = f"{film}/{frame}" if (film and frame) else (film or frame or str(a.get("OBJECTID")))
            if proj:
                title = clean_str(f"{proj} — Aerial Frame {tag}", max_len=130)
                place = f"{proj}, Tasmania" if "tasmania" not in proj.lower() else proj
            else:
                title = clean_str(f"Tasmania Aerial Survey Frame {tag}", max_len=130)
                place = "Tasmania, Australia"

            notes_bits = [place]
            if run_no:
                notes_bits.append(f"Run {run_no}")
            if 500 <= scale_int <= 250000:
                notes_bits.append(f"1:{scale_int:,}")
            if img_type:
                notes_bits.append(img_type)
            notes_bits.append("Land Tasmania LISTmap (CC BY 3.0 AU)")
            notes = clean_str(" · ".join(notes_bits), max_len=150)

            oid = int(a.get("OBJECTID") or 0)
            base_pid = f"{film}_{frame}" if (film and frame) else str(oid)
            pid = base_pid if base_pid not in seen_pids else f"{base_pid}_{a.get('_lid', 0)}_{oid}"
            seen_pids.add(pid)
            seen_img.add(rel)
            buckets[(lat, lng)].append([pid, title, dt_label, yr, notes, 1600, 1600, rel, None, None])

        locs = pack_locations(buckets)
        cnt = sum(len(loc[2]) for loc in locs)
        return locs, cnt

    max_year = 1979
    locations, count = _pack_for_max_year(max_year)
    est_bytes = len(json.dumps(locations, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    if est_bytes > 24_000_000:
        for try_yr in (1975, 1969):
            print(
                f"  [Tasmania] 1940–{max_year} size {est_bytes/(1024*1024):.2f} MiB > 22.9 MiB budget; trimming to 1940–{try_yr}...",
                flush=True,
            )
            max_year = try_yr
            locations, count = _pack_for_max_year(max_year)
            est_bytes = len(json.dumps(locations, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
            if est_bytes <= 24_000_000:
                break

    payload = {
        "slug": "tasmaniaaerials",
        "title": f"Land Tasmania — Historical Aerial Photography (1940–{max_year})",
        "shortTitle": f"Tasmania Historic Aerials (1940–{max_year})",
        "badge": "TAS",
        "city": "Hobart, Launceston, Cradle Mountain, Port Arthur & All Tasmania, Australia",
        "sourceUrl": "https://maps.thelist.tas.gov.au/listmap/app/list/map",
        "publisher": "Land Tasmania — Department of Natural Resources and Environment Tasmania (LISTmap, CC BY 3.0 AU)",
        "rights": (
            f"Geolocated analogue historical aerial survey frames across Tasmania (1940–{max_year}) published by "
            "Land Tasmania / Department of Natural Resources and Environment Tasmania via The LIST (LISTmap) "
            "under Creative Commons Attribution 3.0 Australia (CC BY 3.0 AU)."
        ),
        "center": [-42.05, 146.6],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(layer_rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{TAS_IMG_PREFIX}{{v}}",
                "preview": f"{TAS_IMG_PREFIX}{{v}}",
                "full": f"{TAS_IMG_PREFIX}{{v}}",
                "page": "https://maps.thelist.tas.gov.au/listmap/app/list/map",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 59. France Ministère de la Culture — Monuments Historiques (1851–1914, POP Mémoire)
# ---------------------------------------------------------------------------
FRANCE_MH_CSV_URL = (
    "https://static.data.gouv.fr/resources/photographies-serie-monuments-historiques-de-1851-a-1914-3/"
    "20250827-122142/photographies-serie-monuments-historiques-de-1851-a-1914.csv"
)
POP_OVH_BASE = "https://popcorn-prd-perf-assets.s3.gra.io.cloud.ovh.net/memoire"
_FR_VIDEO_V_RE = re.compile(r"_v(\.[A-Za-z0-9]+)$", re.I)


def build_francemh(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[59/62] Building France Ministère de la Culture — Monuments Historiques (1851–1914)...", flush=True)
    cache_file = (raw_cache / "francemh_1851_1914.csv") if raw_cache else None
    raw_bytes = fetch_bytes(FRANCE_MH_CSV_URL, cache_file=cache_file, timeout=90)
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    first_line = text.splitlines()[0] if text else ""
    delim = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)

    buckets = defaultdict(list)
    seen = set()
    total_rows = 0
    for row in reader:
        total_rows += 1
        ref = clean_str(row.get("REF"), max_len=32)
        if not ref or ref in seen:
            continue
        vid_v = str(row.get("VIDEO-v") or "").strip()
        if not vid_v or "/" not in vid_v:
            continue
        fname = vid_v.rsplit("/", 1)[-1].strip()
        if not fname:
            continue
        fname_p = _FR_VIDEO_V_RE.sub(r"_p\1", fname)
        if not fname_p.lower().endswith((".jpg", ".jpeg", ".png")):
            continue

        geoloc = str(row.get("geoloc") or "").strip()
        if "," not in geoloc:
            continue
        try:
            lat_s, lng_s = geoloc.split(",", 1)
            lat = round(float(lat_s.strip()), 5)
            lng = round(float(lng_s.strip()), 5)
        except Exception:
            continue
        if not (-22.0 <= lat <= 51.6 and -62.0 <= lng <= 56.0) or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue

        datpv = clean_str(row.get("DATPV"), max_len=32)
        year = extract_year(datpv) if datpv else None
        if year is not None and year > 2004:
            continue
        if year is not None and year < 1840:
            year = None
        year_label = datpv if (datpv and year and len(datpv) <= 18) else (str(year) if year else "1851–1914")

        edif = clean_str(row.get("EDIF"), max_len=70)
        com = clean_str(row.get("COMMUNE"), max_len=55)
        leg = clean_str(row.get("LEG"), max_len=110)
        obj = clean_str(row.get("OBJ"), max_len=70)
        dept = clean_str(row.get("Département") or row.get("Code DPT"), max_len=45)
        autp = clean_str(row.get("AUTP"), max_len=60)
        autp = re.sub(r"\s*\(photographe\)\s*$", "", autp, flags=re.I).strip()
        serie = clean_str(row.get("SERIE"), max_len=55)

        head = ", ".join(p for p in (edif, com) if p) or obj or f"Monument historique ({ref})"
        if leg and leg.lower() not in head.lower():
            title = clean_str(f"{head} — {leg}", max_len=150)
        else:
            title = clean_str(head, max_len=150)

        loc_str = ", ".join(p for p in (com, dept, "France") if p)
        notes_bits = [loc_str]
        if autp and autp.lower() not in ("anonyme", "auteur inconnu"):
            notes_bits.append(autp)
        if serie:
            notes_bits.append(serie)
        notes_bits.append("Ministère de la Culture / POP Mémoire (Licence Ouverte)")
        notes = clean_str(" · ".join(notes_bits), max_len=175)

        seen.add(ref)
        buckets[(lat, lng)].append([ref, title, year_label, year, notes, 1024, 768, fname_p, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "francemh",
        "title": "France Ministère de la Culture — Monuments Historiques (1851–1914)",
        "shortTitle": "France Monuments Historiques (1851–1914)",
        "badge": "MH",
        "city": "Paris, Reims, Rouen, Poitiers, Dijon, Lyon, Provence & All France",
        "sourceUrl": "https://www.data.gouv.fr/datasets/photographies-serie-monuments-historiques-de-1851-a-1914-3/",
        "publisher": "Ministère de la Culture (France) — Médiathèque du Patrimoine et de la Photographie (POP Mémoire)",
        "rights": (
            "Early French heritage photographs (1851–1914) from the Série « Monuments historiques » — including the "
            "1851 Mission Héliographique and works by Médéric Mieusement, Eugène Atget, Édouard Baldus, Gustave Le Gray, "
            "and Félix Martin-Sabon — published by the French Ministry of Culture under Licence Ouverte / Etalab v2.0."
        ),
        "center": [46.7, 2.4],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(total_rows, count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{POP_OVH_BASE}/{{id}}/{{v}}",
                "preview": f"{POP_OVH_BASE}/{{id}}/{{v}}",
                "full": f"{POP_OVH_BASE}/{{id}}/{{v}}",
                "page": "https://pop.culture.gouv.fr/notice/memoire/{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 60. Aomori Prefectural History Digital Archive — Northern Japan (Japan Search SPARQL, CC BY-SA 4.0)
# ---------------------------------------------------------------------------
JPSEARCH_SPARQL_URL = "https://jpsearch.go.jp/rdf/sparql"
AOMORI_IMG_PREFIX = "https://kenshi-archives.pref.aomori.lg.jp/il/cont/01/G0000004pic/"
AOMORI_PAGE_PREFIX = "https://kenshi-archives.pref.aomori.lg.jp/il/meta_pub/"


def build_aomoriarchive(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[60/62] Building Aomori Prefectural History Digital Archive (Japan Search SPARQL, CC BY-SA 4.0)...", flush=True)
    cache_file = (raw_cache / "aomoriarchive_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        bindings = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        bindings = []
        offset = 0
        page_size = 2000
        while True:
            sparql = f"""
PREFIX schema: <http://schema.org/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX jps: <https://jpsearch.go.jp/term/property#>
PREFIX type: <https://jpsearch.go.jp/term/type/>
SELECT ?s ?label ?type ?img ?geo
       (SAMPLE(?temporal) AS ?t_desc)
       (SAMPLE(?start) AS ?t_start)
       (SAMPLE(?url) AS ?page_url)
       (SAMPLE(?sdesc) AS ?place)
WHERE {{
  VALUES ?type {{ type:写真 type:絵葉書 }}
  ?s a ?type ;
     rdfs:label ?label ;
     jps:spatial ?sp ;
     schema:image ?img ;
     jps:accessInfo ?ai .
  ?sp schema:geo ?geo .
  OPTIONAL {{ ?sp schema:description ?sdesc . }}
  ?ai schema:provider <https://jpsearch.go.jp/entity/chname/青森県史デジタルアーカイブシステム> ;
      schema:license <http://creativecommons.org/licenses/by-sa/4.0/> .
  OPTIONAL {{ ?ai schema:url ?url . }}
  OPTIONAL {{ ?s jps:temporal/schema:description ?temporal . }}
  OPTIONAL {{ ?s jps:temporal/jps:start ?start . }}
}}
GROUP BY ?s ?label ?type ?img ?geo
ORDER BY ?s
LIMIT {page_size}
OFFSET {offset}
"""
            qurl = JPSEARCH_SPARQL_URL + "?" + urllib.parse.urlencode({"query": sparql})
            data = None
            last_err = None
            for attempt in range(5):
                try:
                    req = urllib.request.Request(
                        qurl,
                        headers={"User-Agent": APP_USER_AGENT, "Accept": "application/sparql-results+json"},
                    )
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.5 * (2**attempt))
            if data is None:
                raise RuntimeError(f"Aomori SPARQL failed at offset {offset}: {last_err}")
            batch = (data.get("results") or {}).get("bindings") or []
            if not batch:
                break
            bindings.extend(batch)
            print(f"    [Aomori] fetched {len(bindings):,} SPARQL rows...", flush=True)
            if len(batch) < page_size:
                break
            offset += page_size
            time.sleep(0.2)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(bindings, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen_subjects = set()
    seen_pids = set()
    for row in bindings:
        subj = (row.get("s") or {}).get("value") or ""
        if not subj or subj in seen_subjects:
            continue
        img_u = (row.get("img") or {}).get("value") or ""
        if not img_u.startswith(AOMORI_IMG_PREFIX):
            continue
        img_rel = img_u[len(AOMORI_IMG_PREFIX):]
        if not img_rel.lower().endswith((".jpg", ".jpeg", ".png")):
            continue

        geo_u = (row.get("geo") or {}).get("value") or ""
        gh = geo_u.rsplit("/", 1)[-1]
        coords = _decode_geohash(gh)
        if not coords:
            continue
        lat, lng = coords
        if not (24.0 <= lat <= 46.0 and 122.0 <= lng <= 146.5):
            continue

        t_desc = clean_str((row.get("t_desc") or {}).get("value"), max_len=60)
        t_start = clean_str((row.get("t_start") or {}).get("value"), max_len=24)
        combined_t = f"{t_desc} {t_start}".strip()
        year = extract_year(combined_t)
        if year is None:
            year = _parse_jp_era_year(combined_t)
        if year is not None and year > 2004:
            continue
        if year is not None and year < 1860:
            year = None

        typ_u = (row.get("type") or {}).get("value") or ""
        is_postcard = "絵葉書" in typ_u
        if year:
            year_label = str(year)
        elif "近代" in t_desc:
            year_label = "Meiji–Early Shōwa"
        else:
            year_label = "1880s–1980s"

        label = clean_str((row.get("label") or {}).get("value"), max_len=145)
        if not label:
            continue
        place_raw = clean_str((row.get("place") or {}).get("value"), max_len=80)
        place_clean = re.sub(r"^(?:撮影地|地名|場所)\s*[:：]\s*", "", place_raw).strip()

        page_u = (row.get("page_url") or {}).get("value") or ""
        if page_u.startswith(AOMORI_PAGE_PREFIX):
            base_pid = page_u[len(AOMORI_PAGE_PREFIX):].strip()
        else:
            base_pid = subj.rsplit("/", 1)[-1]
        pid = base_pid if base_pid not in seen_pids else f"{base_pid}_{len(seen_pids)}"
        seen_pids.add(pid)
        seen_subjects.add(subj)

        kind_lbl = "Vintage Postcard (絵葉書)" if is_postcard else "Historical Photograph (写真)"
        notes_bits = []
        if place_clean:
            notes_bits.append(f"{place_clean}, Aomori, Japan")
        else:
            notes_bits.append("Aomori Prefecture, Japan")
        notes_bits.append(kind_lbl)
        notes_bits.append("Aomori Prefectural History Digital Archive (CC BY-SA 4.0)")
        notes = clean_str(" · ".join(notes_bits), max_len=180)

        buckets[(lat, lng)].append([pid, label, year_label, year, notes, 1500, 1000, img_rel, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "aomoriarchive",
        "title": "Aomori Prefectural History Digital Archive — Northern Japan (1880s–1980s)",
        "shortTitle": "Aomori Digital Archive (Northern Japan)",
        "badge": "AOM",
        "city": "Aomori, Hirosaki, Hachinohe, Mutsu, Tsugaru & Northern Honshu, Japan",
        "sourceUrl": "https://kenshi-archives.pref.aomori.lg.jp/",
        "publisher": "Aomori Prefectural History Digital Archive (青森県史デジタルアーカイブシステム via Japan Search)",
        "rights": (
            "Geolocated historical photographs (写真) and vintage postcards (絵葉書) of Aomori Prefecture and Northern "
            "Japan (1880s–1980s) from the Aomori Prefectural History Digital Archive (青森県史デジタルアーカイブシステム), "
            "indexed via Japan Search under Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)."
        ),
        "center": [40.82, 140.74],
        "zoom": 9,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(bindings), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{AOMORI_IMG_PREFIX}{{v}}",
                "preview": f"{AOMORI_IMG_PREFIX}{{v}}",
                "full": f"{AOMORI_IMG_PREFIX}{{v}}",
                "page": f"{AOMORI_PAGE_PREFIX}{{id}}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 61. City of Huntsville — Historic Huntsville & Urban Renewal Archive (1860s–2004)
# ---------------------------------------------------------------------------
HUNTSVILLE_LAYER = "https://services1.arcgis.com/FsRunHWuiGXWVv3B/arcgis/rest/services/HistoricImages/FeatureServer/0"
HUNTSVILLE_IMG_BASE = "https://maps.huntsvilleal.gov/historicimages"
_HSV_HREF_RE = re.compile(r'HREF="[^"]+/([^"/]+)\.jpg"', re.I)


def build_huntsvilleal(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[61/62] Building City of Huntsville — Historic Huntsville & Urban Renewal (1860s–2004)...", flush=True)
    cache_file = (raw_cache / "huntsvilleal_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        bundle = json.loads(cache_file.read_text(encoding="utf-8"))
        feats = bundle["features"]
        hh_files = set(bundle["hh_files"])
        ur_files = set(bundle["ur_files"])
    else:
        feats = _fetch_arcgis_query_pages(
            HUNTSVILLE_LAYER,
            where="Collection IN ('Historic Huntsville', 'Urban Renewal') AND Latitude IS NOT NULL AND Longitude IS NOT NULL",
            out_fields="OBJECTID,Collection,Subject,Year,Decade,Community,County,Address,Tags,PhotoID,Latitude,Longitude",
            order_field="OBJECTID",
            page_size=2000,
            return_geometry=False,
            label="Huntsville-AL",
        )
        # Verify live image existence from public directory listings so 0% 404s enter the catalog
        hh_html = fetch_bytes(f"{HUNTSVILLE_IMG_BASE}/HistoricHuntsville/Images/", timeout=30).decode("utf-8", errors="ignore")
        ur_html = fetch_bytes(f"{HUNTSVILLE_IMG_BASE}/UrbanRenewal/Images/", timeout=30).decode("utf-8", errors="ignore")
        hh_files = {m.lower() for m in _HSV_HREF_RE.findall(hh_html)}
        ur_files = {m.lower() for m in _HSV_HREF_RE.findall(ur_html)}
        print(f"    [Huntsville-AL] verified live files: HistoricHuntsville={len(hh_files):,}, UrbanRenewal={len(ur_files):,}", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps(
                    {"features": feats, "hh_files": sorted(hh_files), "ur_files": sorted(ur_files)},
                    separators=(",", ":"),
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

    buckets = defaultdict(list)
    seen_pids = set()
    for f in feats:
        a = f.get("attributes") or {}
        pid = clean_str(a.get("PhotoID"), max_len=64)
        if not pid or pid in seen_pids:
            continue
        col = clean_str(a.get("Collection"), max_len=40)
        is_ur = col == "Urban Renewal"
        if is_ur:
            if pid.lower() not in ur_files:
                continue
            rule_key = "ur"
        else:
            if pid.lower() not in hh_files:
                continue
            rule_key = None

        try:
            lat = round(float(a.get("Latitude")), 5)
            lng = round(float(a.get("Longitude")), 5)
        except Exception:
            continue
        if not (34.45 <= lat <= 35.05 and -86.95 <= lng <= -86.25):
            continue

        raw_yr = clean_str(a.get("Year"), max_len=30)
        raw_dec = clean_str(a.get("Decade"), max_len=20)
        if raw_dec in ("2010s", "2020s"):
            continue
        year = extract_year(raw_yr)
        if year is not None and year > 2004:
            continue
        if year is None and raw_dec and raw_dec[0:4].isdigit():
            d_yr = int(raw_dec[0:4])
            if d_yr > 2000:
                continue
            if 1800 <= d_yr <= 2000:
                year = d_yr
        if year is not None and year < 1850:
            year = None

        if raw_yr and raw_yr.lower() not in ("unknown", "none", "null"):
            year_label = raw_yr
        elif raw_dec and raw_dec.lower() not in ("unknown", "none", "null"):
            year_label = raw_dec
        elif year:
            year_label = str(year)
        else:
            year_label = "1860s–1990s"

        subj = clean_str(a.get("Subject"), max_len=135)
        addr = clean_str(a.get("Address"), max_len=70)
        comm = clean_str(a.get("Community"), max_len=45)
        title = subj or (f"Historic Huntsville — {addr}" if addr else f"Historic Huntsville #{a.get('OBJECTID')}")

        place_parts = [p for p in (addr, comm, "Huntsville, AL") if p and p.lower() != "huntsville"]
        notes_bits = [", ".join(place_parts)]
        notes_bits.append(f"{col} · City of Huntsville Archives")
        notes = clean_str(" · ".join(notes_bits), max_len=175)

        seen_pids.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, 1200, 900, None, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "huntsvilleal",
        "title": "City of Huntsville — Historic Huntsville & Urban Renewal Archive (1860s–2004)",
        "shortTitle": "Historic Huntsville (Alabama)",
        "badge": "HSV",
        "city": "Huntsville & Madison County, Alabama, USA",
        "sourceUrl": "https://maps.huntsvilleal.gov/welcome/historic",
        "publisher": "City of Huntsville GIS & Historic Preservation Archives (Huntsville, Alabama)",
        "rights": (
            "Geolocated historical photographs of Huntsville and Madison County, Alabama (1860s–2004, Historic "
            "Huntsville and 1950s–1960s Urban Renewal collections) published openly by the City of Huntsville GIS "
            "and municipal archives for public historical exploration."
        ),
        "center": [34.7304, -86.5861],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(feats), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{HUNTSVILLE_IMG_BASE}/HistoricHuntsville/Thumbnails/{{id}}_thumbnail.jpg",
                "preview": f"{HUNTSVILLE_IMG_BASE}/HistoricHuntsville/Images/{{id}}.jpg",
                "full": f"{HUNTSVILLE_IMG_BASE}/HistoricHuntsville/Images/{{id}}.jpg",
                "page": "https://maps.huntsvilleal.gov/welcome/historic",
            },
            "ur": {
                "thumb": f"{HUNTSVILLE_IMG_BASE}/UrbanRenewal/Thumbnails/{{id}}_thumbnail.jpg",
                "preview": f"{HUNTSVILLE_IMG_BASE}/UrbanRenewal/Images/{{id}}.jpg",
                "full": f"{HUNTSVILLE_IMG_BASE}/UrbanRenewal/Images/{{id}}.jpg",
                "page": "https://maps.huntsvilleal.gov/welcome/historic",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 62. State Library of Queensland — Historic Queensland & Brisbane (1860s–2004, Commons)
# ---------------------------------------------------------------------------
_SLQ_PREFIX_RE = re.compile(r"^StateLibQld\s+\d+\s+\d+\s+", re.I)
_SLQ_FLICKR_RE = re.compile(r"\s*\(\d{7,12}\)\s*$")
_SLQ_NONPHOTO_RE = re.compile(
    r"\b(?:map|plan|division|electoral|parish|cadastral|blueprint|sketch|drawing|engraving|lithograph|diagram|chart|poster|coat of arms)\b",
    re.I,
)


def build_slqqueensland(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[62/62] Building State Library of Queensland — Historic Queensland & Brisbane (1860s–2004)...", flush=True)
    cache_file = (raw_cache / "slqqueensland_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap incategory:"Images from the State Library of Queensland" nearcoord:3000km,-23.0,146.0',
            "State Library of Queensland",
            max_results=5000,
            use_thumb=False,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (-29.5 <= lat <= -9.0 and 137.5 <= lng <= 154.0):
            continue
        w = int(r.get("w") or 0)
        h = int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _SLQ_PREFIX_RE.sub("", raw_t).strip()
        raw_t = _SLQ_FLICKR_RE.sub("", raw_t).strip(" -,;:")
        if not raw_t or _SLQ_NONPHOTO_RE.search(raw_t):
            continue

        raw_dt = (r.get("dt") or "").strip()
        yr_dt = extract_year(raw_dt) if raw_dt else None
        yr_ti = extract_year_from_title(raw_t)
        if yr_dt is not None and 1850 <= yr_dt <= 2004:
            year = yr_dt
        elif yr_ti is not None and 1850 <= yr_ti <= 2004:
            year = yr_ti
        else:
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=155) or f"State Library of Queensland #{pid}"
        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        if yr_dt == year and raw_dt_clean and len(raw_dt_clean) <= 22:
            year_label = raw_dt_clean
        else:
            year_label = str(year)

        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain / No Restrictions"
        notes_parts = ["Queensland, Australia"]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "unidentified", "state library of queensland"):
            notes_parts.append(art)
        notes_parts.append(f"State Library of Queensland · {lic}")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, year, notes, w, h, img_key, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "slqqueensland",
        "title": "State Library of Queensland — Historic Queensland & Brisbane (1860s–2004)",
        "shortTitle": "State Library of Queensland (Australia)",
        "badge": "QLD",
        "city": "Brisbane, Cairns, Townsville, Toowoomba, Rockhampton & Queensland, Australia",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_the_State_Library_of_Queensland",
        "publisher": "State Library of Queensland — John Oxley Library (via Wikimedia Commons)",
        "rights": (
            "Geolocated historical photographs across Brisbane and Queensland (1860s–2004) from the State Library of "
            "Queensland (John Oxley Library), published under Public Domain / No Known Copyright Restrictions via "
            "Wikimedia Commons."
        ),
        "center": [-24.5, 149.0],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# Turn 13 Shared Helper (Stdlib-only ETRS89 / UTM Zone 30N -> WGS84)
# ---------------------------------------------------------------------------
def _utm30n_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """Convert ETRS89 / UTM Zone 30N (EPSG:25830, Northern Spain / Basque Country) to WGS84 (lat, lng)."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    k0 = 0.9996
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    x = easting - 500000.0
    y = northing
    m_val = y / k0
    mu = m_val / (a * (1.0 - e2 / 4.0 - 3.0 * e2 * e2 / 64.0 - 5.0 * e2 * e2 * e2 / 256.0))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * (e1**3) / 32.0) * math.sin(2.0 * mu)
        + (21.0 * (e1**2) / 16.0 - 55.0 * (e1**4) / 32.0) * math.sin(4.0 * mu)
        + (151.0 * (e1**3) / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * (e1**4) / 512.0) * math.sin(8.0 * mu)
    )
    sinp = math.sin(phi1)
    cosp = math.cos(phi1)
    tanp = math.tan(phi1)
    n1 = a / math.sqrt(1.0 - e2 * sinp * sinp)
    t1 = tanp * tanp
    c1 = ep2 * cosp * cosp
    r1 = a * (1.0 - e2) / ((1.0 - e2 * sinp * sinp) ** 1.5)
    d = x / (n1 * k0)
    lat = phi1 - (n1 * tanp / r1) * (
        d * d / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 * c1 - 9.0 * ep2) * (d**4) / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 * t1 - 252.0 * ep2 - 3.0 * c1 * c1) * (d**6) / 720.0
    )
    lon = math.radians(-3.0) + (
        d
        - (1.0 + 2.0 * t1 + c1) * (d**3) / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 * c1 + 8.0 * ep2 + 24.0 * t1 * t1) * (d**5) / 120.0
    ) / cosp
    return round(math.degrees(lat), 5), round(math.degrees(lon), 5)


# ---------------------------------------------------------------------------
# 63. Maine Geological Survey — Historic Aerial Photography (1938–1979)
# ---------------------------------------------------------------------------
MAINE_MGS_LAYER = "https://services1.arcgis.com/RbMX0mRVOFNTdLzd/ArcGIS/rest/services/MGS_Aerial_Photos/FeatureServer/1"
DIGITALMAINE_BASE = "https://digitalmaine.com/mgs_aerial_photos"
_DM_PID_RE = re.compile(r"/mgs_aerial_photos/(\d+)/?$")
_DM_ART_RE = re.compile(r"digitalmaine\.com/mgs_aerial_photos/(\d+)/preview\.jpg", re.I)


def _discover_digitalmaine_steps(min_pid: int, max_pid: int) -> tuple[int, list[list[int]]]:
    """Discover the exact monotonic page_id -> (article_id - page_id) step table via binary search."""
    diff_cache: dict[int, int | None] = {}

    def get_diff(pid: int) -> int | None:
        if pid in diff_cache:
            return diff_cache[pid]
        for attempt in range(4):
            try:
                req = urllib.request.Request(f"{DIGITALMAINE_BASE}/{pid}", headers={"User-Agent": APP_USER_AGENT})
                with urllib.request.urlopen(req, timeout=18) as resp:
                    html = resp.read().decode("utf-8", errors="ignore")
                m = _DM_ART_RE.search(html)
                if m:
                    diff_cache[pid] = int(m.group(1)) - pid
                    return diff_cache[pid]
                diff_cache[pid] = None
                return None
            except Exception:
                time.sleep(0.5 * (attempt + 1))
        diff_cache[pid] = None
        return None

    def get_valid(pid: int) -> tuple[int, int | None]:
        for delta in (0, 1, -1, 2, -2, 3, -3):
            p = pid + delta
            if p < 1:
                continue
            d = get_diff(p)
            if d is not None:
                return p, d
        return pid, None

    p_lo, d_lo = get_valid(min_pid)
    p_hi, d_hi = get_valid(max_pid)
    if d_lo is None or d_hi is None:
        raise RuntimeError(f"DigitalMaine endpoint probe failed for [{min_pid}, {max_pid}]")

    steps: list[list[int]] = []

    def recurse(lo: int, hi: int, dl: int, dh: int) -> None:
        if dl == dh or hi - lo <= 1:
            if dl != dh:
                steps.append([hi, dh])
            return
        mid = (lo + hi) // 2
        mp, dm = get_valid(mid)
        if dm is None or mp <= lo or mp >= hi:
            steps.append([hi, dh])
            return
        if dm != dl:
            recurse(lo, mp, dl, dm)
        if dm != dh:
            recurse(mp, hi, dm, dh)

    recurse(p_lo, p_hi, d_lo, d_hi)
    steps.sort(key=lambda x: x[0])
    print(f"    [Maine-MGS] mapped DigitalMaine offset steps ({len(steps)} jumps in {len(diff_cache)} probes): base={d_lo}, steps={steps}", flush=True)
    return d_lo, steps


def build_maineaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[63/67] Building Maine Geological Survey — Historic Aerial Photography (1938–1979)...", flush=True)
    cache_file = (raw_cache / "maineaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        bundle = json.loads(cache_file.read_text(encoding="utf-8"))
        rows = bundle["rows"]
        base_diff = int(bundle["base_diff"])
        steps = bundle["steps"]
    else:
        feats = _fetch_arcgis_query_pages(
            MAINE_MGS_LAYER,
            where="Digital_Location_MSL IS NOT NULL AND Photo_Date IS NOT NULL AND Photo_Date < DATE '1980-01-01'",
            out_fields="OBJECTID,Source_Name,Client,Flown_By,Photo_Scale,Photo_Date,Flight_Line,Flight_Line_Photo_Number,Digital_Location_MSL",
            order_field="OBJECTID",
            page_size=2000,
            return_geometry=False,
            return_centroid=True,
            label="Maine-MGS",
        )
        rows = []
        min_pid, max_pid = 999999999, 0
        for f in feats:
            a = f.get("attributes") or {}
            dm_url = str(a.get("Digital_Location_MSL") or "").strip()
            m_pid = _DM_PID_RE.search(dm_url)
            if not m_pid:
                continue
            pid_num = int(m_pid.group(1))
            cent = f.get("centroid") or {}
            cx = cent.get("x")
            cy = cent.get("y")
            if cx is None or cy is None:
                continue
            min_pid = min(min_pid, pid_num)
            max_pid = max(max_pid, pid_num)
            rows.append(
                {
                    "pid": pid_num,
                    "lat": round(float(cy), 5),
                    "lng": round(float(cx), 5),
                    "src": clean_str(a.get("Source_Name"), max_len=30),
                    "cli": clean_str(a.get("Client"), max_len=55),
                    "fly": clean_str(a.get("Flown_By"), max_len=45),
                    "sc": clean_str(a.get("Photo_Scale"), max_len=20),
                    "dt": a.get("Photo_Date"),
                    "fl": clean_str(a.get("Flight_Line"), max_len=24),
                    "fn": clean_str(a.get("Flight_Line_Photo_Number"), max_len=16),
                }
            )
        base_diff, steps = _discover_digitalmaine_steps(max(1, min_pid), max_pid)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(
                json.dumps({"rows": rows, "base_diff": base_diff, "steps": steps}, separators=(",", ":"), ensure_ascii=False),
                encoding="utf-8",
            )

    def _pid_to_art(pid_num: int) -> int:
        d = base_diff
        for sp, d_new in steps:
            if pid_num >= sp:
                d = d_new
        return pid_num + d

    def _pack_for_max_year(max_yr: int):
        buckets = defaultdict(list)
        seen = set()
        for r in rows:
            pid_num = int(r["pid"])
            pid = str(pid_num)
            if pid in seen:
                continue
            lat, lng = float(r["lat"]), float(r["lng"])
            if not (42.8 <= lat <= 47.65 and -71.3 <= lng <= -66.75):
                continue
            dt_ms = r.get("dt")
            if not isinstance(dt_ms, (int, float)):
                continue
            try:
                dt_obj = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(
                    milliseconds=float(dt_ms)
                )
            except Exception:
                continue
            yr = dt_obj.year
            if not (1935 <= yr <= max_yr):
                continue
            dt_label = dt_obj.strftime("%Y-%m-%d")

            src = r.get("src") or ""
            fl = r.get("fl") or ""
            fn = r.get("fn") or ""
            tag = "-".join(p for p in (src, fl, fn) if p) or f"Frame #{pid}"
            title = clean_str(f"Maine Aerial Survey — {tag}", max_len=130)

            notes_bits = ["Maine, USA"]
            if r.get("sc"):
                notes_bits.append(r["sc"])
            if r.get("cli"):
                notes_bits.append(r["cli"])
            elif r.get("fly"):
                notes_bits.append(r["fly"])
            notes_bits.append("Maine Geological Survey / DigitalMaine")
            notes = clean_str(" · ".join(notes_bits), max_len=165)

            art_id = str(_pid_to_art(pid_num))
            seen.add(pid)
            buckets[(lat, lng)].append([pid, title, dt_label, yr, notes, 400, 400, art_id, None, None])

        locs = pack_locations(buckets)
        cnt = sum(len(loc[2]) for loc in locs)
        return locs, cnt

    max_year = 1979
    locations, count = _pack_for_max_year(max_year)
    est_bytes = len(json.dumps(locations, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    if est_bytes > 24_000_000:
        for try_yr in (1975, 1972, 1969):
            print(f"  [Maine-MGS] size {est_bytes/(1024*1024):.2f} MiB > 22.9 MiB budget; trimming to 1938–{try_yr}...", flush=True)
            max_year = try_yr
            locations, count = _pack_for_max_year(max_year)
            est_bytes = len(json.dumps(locations, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
            if est_bytes <= 24_000_000:
                break

    payload = {
        "slug": "maineaerials",
        "title": f"Maine Geological Survey — Historic Aerial Photography (1938–{max_year})",
        "shortTitle": f"Maine Historic Aerials (1938–{max_year})",
        "badge": "ME",
        "city": "Portland, Acadia, Bangor, Augusta, Aroostook & All Maine, USA",
        "sourceUrl": "https://digitalmaine.com/mgs_aerial_photos/",
        "publisher": "Maine Geological Survey & Maine State Library (DigitalMaine / USDA)",
        "rights": (
            f"Geolocated historical vertical aerial survey frames across all 16 counties of Maine (1938–{max_year}) "
            "from USDA and Maine DOT / Maine Geological Survey collections published publicly via MGS ArcGIS and "
            "DigitalMaine (Maine State Library)."
        ),
        "center": [45.25, -69.15],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{DIGITALMAINE_BASE}/{{v}}/thumbnail.jpg",
                "preview": f"{DIGITALMAINE_BASE}/{{v}}/preview.jpg",
                "full": f"{DIGITALMAINE_BASE}/{{v}}/preview.jpg",
                "page": f"{DIGITALMAINE_BASE}/{{id}}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 64. Boston Public Library — Tichnor Brothers Postcard Collection (1930–1945)
# ---------------------------------------------------------------------------
def build_tichnorpostcards(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[64/67] Building Boston Public Library — Tichnor Brothers Postcard Collection (1930–1945)...", flush=True)
    cache_file = (raw_cache / "tichnorpostcards_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        def fetch_tich_page(page_num: int) -> dict:
            qs = urllib.parse.urlencode(
                [
                    ("f[reuse_allowed_ssi][]", "no restrictions"),
                    ("f[collection_name_ssim][]", "Tichnor Brothers Postcard Collection"),
                    ("q", "subject_coordinates_geospatial:*"),
                    ("per_page", "100"),
                    ("page", str(page_num)),
                ]
            )
            return _fetch_json_app(f"{DIGITALCOMMONWEALTH_SEARCH_URL}?{qs}", timeout=30)

        def _slim_tich(item: dict) -> dict | None:
            a = item.get("attributes") or {}
            eid = str(a.get("exemplary_image_ssi") or "").strip()
            if not eid:
                return None
            lat, lng, place = _dc_parse_best_geo(a)
            if lat is None or lng is None:
                return None
            return {
                "id": str(item.get("id") or "").strip(),
                "eid": eid,
                "t": clean_str(a.get("title_info_primary_tsi"), max_len=160),
                "d": (a.get("date_tsim") or [None])[0],
                "y": (a.get("date_start_tsim") or [None])[0],
                "pl": clean_str(place, max_len=90),
                "lat": lat,
                "lng": lng,
            }

        first = fetch_tich_page(1)
        pages_info = (first.get("meta") or {}).get("pages") or {}
        total_pages = int(pages_info.get("total_pages") or 1)
        total_count = int(pages_info.get("total_count") or 0)
        print(f"  [Tichnor] {total_count:,} geolocated postcards across {total_pages} pages", flush=True)

        records = []
        for item in first.get("data") or []:
            slim = _slim_tich(item)
            if slim:
                records.append(slim)

        if total_pages > 1:
            with ThreadPoolExecutor(max_workers=6) as ex:
                futs = {ex.submit(fetch_tich_page, p): p for p in range(2, total_pages + 1)}
                done = 1
                for fut in as_completed(futs):
                    done += 1
                    try:
                        res = fut.result()
                        for item in res.get("data") or []:
                            slim = _slim_tich(item)
                            if slim:
                                records.append(slim)
                    except Exception as exc:
                        print(f"    [Tichnor] page {futs[fut]} failed: {exc}", flush=True)
                    if done % 50 == 0 or done == total_pages:
                        print(f"    [Tichnor] fetched {done}/{total_pages} pages ({len(records):,} items)...", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        raw_id = str(r.get("id") or "").strip()
        raw_eid = str(r.get("eid") or "").strip()
        if not raw_id or not raw_eid:
            continue
        pid = raw_id.replace("commonwealth:", "")
        eid = raw_eid.replace("commonwealth:", "")
        if not pid or not eid or pid in seen:
            continue
        lat, lng = round(float(r["lat"]), 5), round(float(r["lng"]), 5)
        if not (-60.0 <= lat <= 72.0 and -170.0 <= lng <= 180.0) or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue

        raw_d = clean_str(r.get("d"), max_len=36)
        raw_y = clean_str(r.get("y"), max_len=16)
        yr = extract_year(raw_y) or extract_year(raw_d)
        if yr is not None and yr > 2004:
            continue
        if yr is not None and yr < 1880:
            yr = None
        if raw_d:
            year_label = raw_d.strip("[]")
        elif yr:
            year_label = str(yr)
        else:
            year_label = "ca. 1930–1945"

        title = clean_str(r.get("t"), max_len=155) or f"Tichnor Brothers Postcard ({pid})"
        place = clean_str(r.get("pl"), max_len=85)
        notes_bits = [p for p in (place, "Tichnor Brothers Postcard Collection · Boston Public Library (Public Domain)") if p]
        notes = clean_str(" · ".join(notes_bits), max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, yr, notes, 1400, 890, eid, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "tichnorpostcards",
        "title": "Boston Public Library — Tichnor Brothers Postcard Collection (1930–1945)",
        "shortTitle": "Tichnor Brothers Postcards (BPL)",
        "badge": "TICH",
        "city": "All 50 U.S. States, Canada, Cuba & Caribbean",
        "sourceUrl": "https://www.digitalcommonwealth.org/collections/commonwealth:4t64gn25x",
        "publisher": "Boston Public Library — Print Department (via Digital Commonwealth IIIF)",
        "rights": (
            "Full-color vintage linen postcards (ca. 1930–1945) produced by Tichnor Brothers, Inc. of Boston and "
            "held by the Boston Public Library Print Department, published via Digital Commonwealth under "
            "No Known Copyright Restrictions / Public Domain."
        ),
        "center": [39.5, -96.0],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:{v}/full/400,/0/default.jpg",
                "preview": "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:{v}/full/800,/0/default.jpg",
                "full": "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:{v}/full/1400,/0/default.jpg",
                "page": "https://www.digitalcommonwealth.org/search/commonwealth:{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 65. Basque Country Government (Spain) — geoEuskadi Fototeca Digital (1942–2004)
# ---------------------------------------------------------------------------
GEOEUSKADI_IMG_SRV = "https://www.geo.euskadi.eus/server/rest/services/Fototeca/MD_Master_Fototeca_EJIE/ImageServer"


def build_basqueaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[65/67] Building Basque Country Government (geoEuskadi) — Fototeca Digital (1942–2004)...", flush=True)
    cache_file = (raw_cache / "basqueaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        offset = 0
        page_size = 1000
        while True:
            qparams = {
                "where": "Fecha IS NOT NULL AND Fecha < DATE '2005-01-01'",
                "outFields": "OBJECTID,Name,Dataset_ID,Fecha,CenterX,CenterY",
                "orderByFields": "OBJECTID ASC",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_size),
                "returnGeometry": "true",
                "outSR": "25830",
                "f": "json",
            }
            url = f"{GEOEUSKADI_IMG_SRV}/query?{urllib.parse.urlencode(qparams)}"
            data = None
            last_err = None
            for attempt in range(5):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                    with urllib.request.urlopen(req, timeout=45) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if "error" in data:
                        raise RuntimeError(str(data["error"]))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.0 * (2**attempt))
            if data is None:
                raise RuntimeError(f"geoEuskadi fetch failed at offset {offset}: {last_err}")
            batch = data.get("features") or []
            if not batch:
                break
            for f in batch:
                a = f.get("attributes") or {}
                oid = a.get("OBJECTID")
                cx = a.get("CenterX")
                cy = a.get("CenterY")
                rings = (f.get("geometry") or {}).get("rings") or []
                if oid is None or cx is None or cy is None or not rings:
                    continue
                xs = [pt[0] for ring in rings for pt in ring]
                ys = [pt[1] for ring in rings for pt in ring]
                if not xs or not ys:
                    continue
                rows.append(
                    {
                        "id": int(oid),
                        "nm": clean_str(a.get("Name"), max_len=36),
                        "ds": clean_str(a.get("Dataset_ID"), max_len=70),
                        "dt": a.get("Fecha"),
                        "cx": float(cx),
                        "cy": float(cy),
                        "bb": f"{min(xs):.0f},{min(ys):.0f},{max(xs):.0f},{max(ys):.0f}",
                    }
                )
            if len(rows) % 5000 < len(batch) or len(batch) < page_size:
                print(f"    [geoEuskadi] fetched {len(rows):,} pre-2005 frames...", flush=True)
            if len(batch) < page_size and not data.get("exceededTransferLimit"):
                break
            offset += len(batch)
            time.sleep(0.05)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = str(r["id"])
        if pid in seen:
            continue
        try:
            lat, lng = _utm30n_to_wgs84(float(r["cx"]), float(r["cy"]))
        except Exception:
            continue
        if not (42.3 <= lat <= 43.6 and -3.65 <= lng <= -1.6):
            continue
        dt_ms = r.get("dt")
        if not isinstance(dt_ms, (int, float)):
            continue
        try:
            dt_obj = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(
                milliseconds=float(dt_ms)
            )
        except Exception:
            continue
        yr = dt_obj.year
        if not (1935 <= yr <= 2004):
            continue
        dt_label = dt_obj.strftime("%Y-%m-%d") if (dt_obj.month != 1 or dt_obj.day != 1) else str(yr)

        ds_raw = r.get("ds") or ""
        ds_clean = re.sub(r"^Mosaico_\d{4}_(?:C_COG_)?", "", ds_raw, flags=re.I).replace("_", " ").strip()
        nm = r.get("nm") or pid
        title = clean_str(f"Euskadi Aerial {yr} ({ds_clean}) — Frame {nm}" if ds_clean else f"Basque Country Aerial {yr} — Frame {nm}", max_len=135)
        notes = clean_str(f"Basque Country (Euskadi), Spain · {ds_raw or 'Fototeca Digital'} · geoEuskadi / Gobierno Vasco (CC BY 4.0)", max_len=175)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, dt_label, yr, notes, 1000, 1000, r["bb"], None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "basqueaerials",
        "title": "Basque Country Government (geoEuskadi) — Fototeca Digital (1942–2004)",
        "shortTitle": "Basque Country Aerials (Spain)",
        "badge": "EUS",
        "city": "Bilbao, San Sebastián (Donostia), Vitoria-Gasteiz, Guernica & Basque Country, Spain",
        "sourceUrl": "https://www.geo.euskadi.eus/geoeuskadi-fototeca-digital/webgeo00-dataset/es/",
        "publisher": "Eusko Jaurlaritza / Gobierno Vasco — geoEuskadi Fototeca Digital (CC BY 4.0)",
        "rights": (
            "Geolocated historical aerial photogrammetric frames across the Basque Country, Northern Spain (1942–2004) "
            "— including the 1942 San Sebastián, 1945 Bilbao/Gipuzkoa, and 1956–57 American Flight surveys — published "
            "by the Basque Government (geoEuskadi) under Creative Commons Attribution 4.0 (CC BY 4.0)."
        ),
        "center": [43.05, -2.62],
        "zoom": 9,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{GEOEUSKADI_IMG_SRV}/{{id}}/thumbnail",
                "preview": f"{GEOEUSKADI_IMG_SRV}/{{id}}/image?bbox={{v}}&size=800,800&format=jpg&f=image",
                "full": f"{GEOEUSKADI_IMG_SRV}/{{id}}/image?bbox={{v}}&size=1200,1200&format=jpg&f=image",
                "page": "https://www.geo.euskadi.eus/geoeuskadi-fototeca-digital/webgeo00-dataset/es/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 66. Brück & Sohn Kunstverlag Meissen — Central Europe Vintage Postcards (1897–1989)
# ---------------------------------------------------------------------------
_BS_TITLE_RE = re.compile(r"^\d{3,6}[A-Za-z]?-(.+?)-((?:18|19|20)\d{2})-(.+?)(?:-Brück\s*&\s*Sohn.*)?$", re.I)
_BS_CAT_YEAR_RE = re.compile(r"^Category:(\d{4}) postcards published by Brück & Sohn$")


def _fetch_commons_category_geo(cat_title: str, pace_sec: float = 0.12) -> list[dict]:
    """Fetch all geolocated bitmap files in a Commons category via generator=categorymembers (500/req)."""
    pages_by_id: dict[int, dict] = {}
    cont: dict[str, str] = {}
    while True:
        params = {
            "action": "query",
            "generator": "categorymembers",
            "gcmtitle": cat_title,
            "gcmtype": "file",
            "gcmlimit": "500",
            "prop": "coordinates|imageinfo",
            "colimit": "max",
            "iiprop": "url|size|mime",
            "format": "json",
            "formatversion": "2",
        }
        params.update(cont)
        url = f"{COMMONS_API_URL}?{urllib.parse.urlencode(params)}"
        data = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                break
            except Exception:
                time.sleep(0.8 * (2**attempt))
        if not data:
            break
        for p in (data.get("query") or {}).get("pages") or []:
            pid = p.get("pageid")
            if not pid:
                continue
            rec = pages_by_id.setdefault(int(pid), {"pid": str(pid), "t": p.get("title") or ""})
            coords = p.get("coordinates") or []
            if coords and "lat" not in rec:
                c0 = coords[0]
                if c0.get("lat") is not None and c0.get("lon") is not None:
                    rec["lat"] = float(c0["lat"])
                    rec["lng"] = float(c0["lon"])
            iis = p.get("imageinfo") or []
            if iis and "ou" not in rec:
                ii = iis[0]
                rec["ou"] = ii.get("url") or ""
                rec["w"] = int(ii.get("width") or 0)
                rec["h"] = int(ii.get("height") or 0)
                rec["mime"] = ii.get("mime") or ""
        nxt = data.get("continue")
        if not nxt:
            break
        cont = {k: str(v) for k, v in nxt.items()}
        time.sleep(pace_sec)
    return [r for r in pages_by_id.values() if "lat" in r and r.get("ou")]


def build_brucksohn(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[66/67] Building Brück & Sohn Kunstverlag Meissen — Central Europe Vintage Postcards (1897–1989)...", flush=True)
    cache_file = (raw_cache / "brucksohn_raw.json") if raw_cache else None
    records = None
    if cache_file and cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if cached:
            print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
            records = cached
    if records is None:
        cat_url = f"{COMMONS_API_URL}?" + urllib.parse.urlencode(
            {
                "action": "query",
                "list": "categorymembers",
                "cmtitle": "Category:Postcards published by Brück & Sohn by year",
                "cmtype": "subcat",
                "cmlimit": "500",
                "format": "json",
            }
        )
        cat_data = _fetch_json_app(cat_url, timeout=30)
        year_cats = []
        for cm in (cat_data.get("query") or {}).get("categorymembers") or []:
            ct = str(cm.get("title") or "")
            m = _BS_CAT_YEAR_RE.match(ct)
            if m and 1897 <= int(m.group(1)) <= 1989:
                year_cats.append((int(m.group(1)), ct))
        year_cats.sort()
        print(f"    [BruckSohn] scanning {len(year_cats)} year subcategories (1897–1989)...", flush=True)

        records = []
        seen_pids = set()
        for idx, (yr_cat, cat_title) in enumerate(year_cats, 1):
            batch = _fetch_commons_category_geo(cat_title, pace_sec=0.1)
            added = 0
            for r in batch:
                pid = str(r.get("pid") or "").strip()
                if pid and pid not in seen_pids:
                    r["cat_yr"] = yr_cat
                    seen_pids.add(pid)
                    records.append(r)
                    added += 1
            if idx % 10 == 0 or idx == len(year_cats):
                print(f"    [BruckSohn] {idx}/{len(year_cats)} years (through {yr_cat}): {len(records):,} geolocated postcards", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or not (35.0 <= lat <= 62.0 and -10.0 <= lng <= 30.0):
            continue
        w = int(r.get("w") or 0)
        h = int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()

        place = ""
        year = None
        m = _BS_TITLE_RE.match(raw_t)
        if m:
            place = m.group(1).strip(" -,")
            year = int(m.group(2))
            subj = m.group(3).strip(" -,")
            title = clean_str(f"{subj} — {place}" if (subj and place and place.lower() not in subj.lower()) else (subj or place), max_len=155)
        else:
            year = r.get("cat_yr") or extract_year_from_title(raw_t)
            title = clean_str(re.sub(r"-Brück\s*&\s*Sohn.*$", "", raw_t, flags=re.I).strip(" -"), max_len=155)

        if year is None or not (1895 <= int(year) <= 1989):
            continue
        year = int(year)
        if not title:
            title = f"Brück & Sohn Postcard ({year})"

        parsed = _parse_wm_image(r.get("tu") or r.get("ou") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        notes_parts = [p for p in (place or "Central Europe", "Kunstverlag Brück & Sohn (Meißen) · CC0 / CC BY-SA 3.0") if p]
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, str(year), year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "brucksohn",
        "title": "Brück & Sohn Kunstverlag Meissen — Central Europe Postcards (1897–1989)",
        "shortTitle": "Brück & Sohn Postcards (Central Europe)",
        "badge": "B&S",
        "city": "Saxony, Meissen, Dresden, Berlin, Leipzig, Silesia/Poland & Bohemia",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Commons:Br%C3%BCck_%26_Sohn",
        "publisher": "Kunstverlag Brück & Sohn (Meißen, Saxony) via Wikimedia Commons",
        "rights": (
            "Geolocated historical topographical postcards (1897–1989) from Kunstverlag Brück & Sohn of Meissen "
            "(founded 1793), spanning 1,300+ towns across Germany, Poland, Czechia, and Central Europe and released "
            "openly via Wikimedia Commons under CC0 / CC BY-SA 3.0 / Public Domain."
        ),
        "center": [51.1, 13.45],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 67. Swedish National Museum of Science & Technology — Tekniska museet (1870s–2004)
# ---------------------------------------------------------------------------
_TEK_FLICKR_RE = re.compile(r"\s*\(\d{7,12}\)\s*$")
_TEK_NONPHOTO_RE = re.compile(
    r"\b(?:drawing|ritning|sketch|blueprint|diagram|map|karta|patent|poster|affisch|logo)\b",
    re.I,
)


def build_tekniskamuseet(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[67/67] Building Tekniska museet — Swedish Museum of Science & Technology (1870s–2004)...", flush=True)
    cache_file = (raw_cache / "tekniskamuseet_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap incategory:"Images from Tekniska museet" nearcoord:4000km,58.0,15.0',
            "Tekniska museet",
            max_results=2000,
            use_thumb=False,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w = int(r.get("w") or 0)
        h = int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _TEK_FLICKR_RE.sub("", raw_t).strip(" -,;:")
        if not raw_t or _TEK_NONPHOTO_RE.search(raw_t):
            continue

        raw_dt = (r.get("dt") or "").strip()
        yr_dt = extract_year(raw_dt) if raw_dt else None
        yr_ti = extract_year_from_title(raw_t)
        if yr_dt is not None and 1850 <= yr_dt <= 2004:
            year = yr_dt
        elif yr_ti is not None and 1850 <= yr_ti <= 2004:
            year = yr_ti
        else:
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=155) or f"Tekniska museet #{pid}"
        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        year_label = raw_dt_clean if (yr_dt == year and raw_dt_clean and len(raw_dt_clean) <= 20) else str(year)

        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=35) or "CC BY 2.0"
        notes_parts = ["Sweden & Europe"]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "tekniska museet"):
            notes_parts.append(art)
        notes_parts.append(f"Tekniska museet · {lic}")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "tekniskamuseet",
        "title": "Tekniska museet — Swedish Museum of Science & Technology (1870s–2004)",
        "shortTitle": "Tekniska museet (Sweden)",
        "badge": "TEK",
        "city": "Stockholm, Gothenburg, Malmö, Industrial Heritage & Railways across Sweden",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_Tekniska_museet",
        "publisher": "Tekniska museet — National Museum of Science and Technology (Sweden, via Commons)",
        "rights": (
            "Geolocated historical photographs of Swedish and European canals, railways, bridges, industry, aviation, "
            "and engineering landmarks (1870s–2004) from Tekniska museet (Swedish National Museum of Science and "
            "Technology), published under CC BY 2.0 / CC BY 4.0 / Public Domain via Wikimedia Commons."
        ),
        "center": [59.33, 16.5],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 68. North Dakota GIS Hub / USDA-FSA — Historical Aerial Photography (1957–1962)
# ---------------------------------------------------------------------------
ND_AERIALS_SRV = "https://ndgishub.nd.gov/arcgis/rest/services/Imagery/AerialImage_ND_19571962/ImageServer"
_ND_ROLL_YEAR_RE = re.compile(r"^[A-Za-z]{2,4}(5[789]|6[012])(?:[_\-\s]|$)")


def _ring_centroid_and_bbox(rings: list) -> tuple[float, float, str] | None:
    xs = [float(pt[0]) for ring in rings for pt in ring if len(pt) >= 2]
    ys = [float(pt[1]) for ring in rings for pt in ring if len(pt) >= 2]
    if not xs or not ys:
        return None
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    lat = round((miny + maxy) / 2.0, 5)
    lng = round((minx + maxx) / 2.0, 5)
    bbox = f"{minx:.5f},{miny:.5f},{maxx:.5f},{maxy:.5f}"
    return lat, lng, bbox


def build_ndaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[68/73] Building North Dakota GIS Hub / USDA-FSA — Historical Aerial Photography (1957–1962)...", flush=True)
    cache_file = (raw_cache / "ndaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        offset = 0
        page_size = 1000
        while True:
            # Query with where=1=1 (Category is unindexed on ND ImageServer) and filter Category==1 client-side
            qparams = {
                "where": "1=1",
                "outFields": "OBJECTID,Name,Category",
                "orderByFields": "OBJECTID ASC",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_size),
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "json",
            }
            url = f"{ND_AERIALS_SRV}/query?{urllib.parse.urlencode(qparams)}"
            data = None
            last_err = None
            for attempt in range(5):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                    with urllib.request.urlopen(req, timeout=45) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if "error" in data:
                        raise RuntimeError(str(data["error"]))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.0 * (2**attempt))
            if data is None:
                raise RuntimeError(f"ND Aerials fetch failed at offset {offset}: {last_err}")
            batch = data.get("features") or []
            if not batch:
                break
            for f in batch:
                a = f.get("attributes") or {}
                if a.get("Category") != 1:
                    continue
                oid = a.get("OBJECTID")
                rings = (f.get("geometry") or {}).get("rings") or []
                if oid is None or not rings:
                    continue
                parsed = _ring_centroid_and_bbox(rings)
                if not parsed:
                    continue
                lat, lng, bbox = parsed
                rows.append(
                    {
                        "id": int(oid),
                        "nm": clean_str(a.get("Name"), max_len=36),
                        "lat": lat,
                        "lng": lng,
                        "bb": bbox,
                    }
                )
            if len(rows) % 5000 < len(batch) or len(batch) < page_size:
                print(f"    [ND Aerials] fetched {len(rows):,} primary frames (offset {offset + len(batch):,})...", flush=True)
            if len(batch) < page_size and not data.get("exceededTransferLimit"):
                break
            offset += len(batch)
            time.sleep(0.05)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = str(r["id"])
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (45.85 <= lat <= 49.05 and -104.15 <= lng <= -96.45):
            continue
        nm = r.get("nm") or pid
        m = _ND_ROLL_YEAR_RE.match(nm)
        if m:
            yr = 1900 + int(m.group(1))
            yr_label = str(yr)
        else:
            yr = 1959
            yr_label = "1957–1962"
        title = clean_str(f"North Dakota Aerial {yr_label} — Frame {nm}", max_len=130)
        notes = "North Dakota, USA · USDA-APFO 1:20,000 Vertical Aerial Survey · ND GIS Hub / State Water Commission (Public Domain)"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, yr_label, yr, notes, 1000, 1000, r["bb"], None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "ndaerials",
        "title": "North Dakota GIS Hub — USDA Historic Aerial Photography (1957–1962)",
        "shortTitle": "North Dakota Aerials (1957–1962)",
        "badge": "ND",
        "city": "Bismarck, Fargo, Grand Forks, Minot, Badlands & Statewide North Dakota",
        "sourceUrl": "https://www.gis.nd.gov/",
        "publisher": "North Dakota GIS Hub / State Water Commission & USDA-APFO (Public Domain)",
        "rights": (
            "Statewide 1:20,000 panchromatic vertical aerial photography flown across North Dakota (1957–1962) by "
            "the USDA Aerial Photography Field Office (APFO) and digitized in partnership with the North Dakota "
            "State Water Commission and GIS Technical Committee (U.S. Federal Public Domain / Open State Data)."
        ),
        "center": [47.55, -100.45],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{ND_AERIALS_SRV}/{{id}}/thumbnail",
                "preview": f"{ND_AERIALS_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=800,800&format=jpg&f=image",
                "full": f"{ND_AERIALS_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
                "page": "https://www.gis.nd.gov/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 69. Delaware FirstMap — USDA Statewide Historic Aerial Photography (1937–1968)
# ---------------------------------------------------------------------------
DE_AERIALS_BASE = "https://imagery.firstmap.delaware.gov/imagery/rest/services/DE_Imagery"
DE_AERIALS_YEARS = [1937, 1954, 1961, 1968]


def _de_county_from_lat(lat: float) -> str:
    if lat >= 39.28:
        return "New Castle County"
    if lat >= 38.82:
        return "Kent County"
    return "Sussex County"


def build_delawareaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[69/73] Building Delaware FirstMap — USDA Historic Aerial Photography (1937–1968)...", flush=True)
    cache_file = (raw_cache / "delawareaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for yr in DE_AERIALS_YEARS:
            srv = f"{DE_AERIALS_BASE}/DE_Imagery_{yr}/ImageServer"
            offset = 0
            page_size = 1000
            yr_count = 0
            while True:
                qparams = {
                    "where": "Category=1",
                    "outFields": "OBJECTID,Name,Category",
                    "orderByFields": "OBJECTID ASC",
                    "resultOffset": str(offset),
                    "resultRecordCount": str(page_size),
                    "returnGeometry": "true",
                    "outSR": "4326",
                    "f": "json",
                }
                url = f"{srv}/query?{urllib.parse.urlencode(qparams)}"
                data = None
                last_err = None
                for attempt in range(5):
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                        with urllib.request.urlopen(req, timeout=45) as resp:
                            data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        if "error" in data:
                            raise RuntimeError(str(data["error"]))
                        break
                    except Exception as exc:
                        last_err = exc
                        time.sleep(1.0 * (2**attempt))
                if data is None:
                    raise RuntimeError(f"DE Aerials {yr} fetch failed at offset {offset}: {last_err}")
                batch = data.get("features") or []
                if not batch:
                    break
                for f in batch:
                    a = f.get("attributes") or {}
                    oid = a.get("OBJECTID")
                    rings = (f.get("geometry") or {}).get("rings") or []
                    if oid is None or not rings:
                        continue
                    parsed = _ring_centroid_and_bbox(rings)
                    if not parsed:
                        continue
                    lat, lng, bbox = parsed
                    rows.append(
                        {
                            "yr": yr,
                            "oid": int(oid),
                            "nm": clean_str(a.get("Name"), max_len=36),
                            "lat": lat,
                            "lng": lng,
                            "bb": bbox,
                        }
                    )
                    yr_count += 1
                if len(batch) < page_size and not data.get("exceededTransferLimit"):
                    break
                offset += len(batch)
                time.sleep(0.05)
            print(f"    [DE Aerials] {yr}: {yr_count:,} orthophoto tiles", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        yr = int(r["yr"])
        oid = int(r["oid"])
        pid = f"{yr}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (38.40 <= lat <= 39.88 and -75.85 <= lng <= -74.95):
            continue
        county = _de_county_from_lat(lat)
        nm = r.get("nm") or f"Tile {oid}"
        title = clean_str(f"Delaware {yr} Aerial — {county} ({nm})", max_len=135)
        notes = f"{county}, Delaware, USA · {yr} USDA ASCS Panchromatic Aerial Survey · Delaware FirstMap (Public Domain)"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, f"y{yr}", None])

    url_rules = {}
    for yr in DE_AERIALS_YEARS:
        srv = f"{DE_AERIALS_BASE}/DE_Imagery_{yr}/ImageServer"
        url_rules[f"y{yr}"] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=320,320&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://firstmap.delaware.gov/",
        }
    url_rules["default"] = url_rules["y1937"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "delawareaerials",
        "title": "Delaware FirstMap — USDA Statewide Historic Aerial Photography (1937–1968)",
        "shortTitle": "Delaware Historic Aerials (1937–1968)",
        "badge": "DE",
        "city": "Wilmington, Dover, Newark, Lewes, Rehoboth & Statewide Delaware",
        "sourceUrl": "https://firstmap.delaware.gov/",
        "publisher": "Delaware FirstMap / USDA Agricultural Stabilization and Conservation Service (Public Domain)",
        "rights": (
            "Statewide 1937, 1954, 1961, and 1968 1-meter panchromatic historical aerial orthophotography flown by "
            "the USDA Agricultural Stabilization and Conservation Service (ASCS) and published openly via Delaware "
            "FirstMap (U.S. Federal Public Domain)."
        ),
        "center": [39.15, -75.48],
        "zoom": 9,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 70. Environment Canterbury (NZ) — Historic Flood & River Aerial Photography (1940s–2004)
# ---------------------------------------------------------------------------
ECAN_FLOOD_BASE = "https://gis.ecan.govt.nz/arcgis/rest/services/Public/Flood_Photos/MapServer"
ECAN_FLOOD_PROXY = "https://apps.canterburymaps.govt.nz/FileHandler/proxy.ashx"
_ECAN_FLOOD_SPLIT_RE = re.compile(
    r"filename=\\+Historic_Flood_Imagery\\+([^\\&]+)\\+(?:Thumbnail|Display|Original)\\+([^&]+)",
    re.I,
)


def _geom_centroid_xy(geom: dict) -> tuple[float, float] | None:
    if not isinstance(geom, dict):
        return None
    if geom.get("x") is not None and geom.get("y") is not None:
        return round(float(geom["y"]), 5), round(float(geom["x"]), 5)
    pts = []
    for key in ("paths", "rings"):
        for seq in geom.get(key) or []:
            for pt in seq:
                if len(pt) >= 2:
                    pts.append((float(pt[0]), float(pt[1])))
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return round((min(ys) + max(ys)) / 2.0, 5), round((min(xs) + max(xs)) / 2.0, 5)


def build_canterburyflood(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[70/73] Building Environment Canterbury (NZ) — Historic Flood & River Aerial Photography (1940s–2004)...", flush=True)
    cache_file = (raw_cache / "canterburyflood_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for lid, ptype, prefix in [(3, "Oblique", "ob"), (4, "Vertical", "vt")]:
            feats = _fetch_arcgis_layer_all(
                f"{ECAN_FLOOD_BASE}/{lid}",
                where="DATE_TAKEN < DATE '2005-01-01'",
                out_fields="OBJECTID,PHOTO_ID,DATE_TAKEN,PHOTO_TYPE,DESCRIPTION,TAKEN_BY,DIRECTION,FLOOD_TYPE,CATCHMENT,THUMBNAIL,DISPLAY,ORIGINAL,LICENSE",
                order_field="OBJECTID",
                page_size=1000,
                label=f"CanterburyFlood-{ptype}",
            )
            for f in feats:
                a = f.get("attributes") or {}
                oid = a.get("OBJECTID")
                xy = _geom_centroid_xy(f.get("geometry") or {})
                if oid is None or not xy:
                    continue
                lat, lng = xy
                rows.append(
                    {
                        "pfx": prefix,
                        "oid": int(oid),
                        "pid": clean_str(a.get("PHOTO_ID"), max_len=24),
                        "dt": a.get("DATE_TAKEN"),
                        "pt": clean_str(a.get("PHOTO_TYPE"), max_len=24) or ptype,
                        "desc": clean_str(a.get("DESCRIPTION"), max_len=165),
                        "by": clean_str(a.get("TAKEN_BY"), max_len=60),
                        "dir": clean_str(a.get("DIRECTION"), max_len=30),
                        "ft": clean_str(a.get("FLOOD_TYPE"), max_len=45),
                        "cat": clean_str(a.get("CATCHMENT"), max_len=55),
                        "th": str(a.get("THUMBNAIL") or "").strip(),
                        "dp": str(a.get("DISPLAY") or a.get("ORIGINAL") or "").strip(),
                        "lic": str(a.get("LICENSE") or "").strip(),
                        "lat": lat,
                        "lng": lng,
                    }
                )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = f"{r['pfx']}_{r['oid']}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (-45.1 <= lat <= -41.8 and 169.5 <= lng <= 174.3):
            continue
        lic = (r.get("lic") or "").lower()
        if lic and "creativecommons" not in lic and "cc" not in lic:
            continue

        dt_ms = r.get("dt")
        if not isinstance(dt_ms, (int, float)):
            continue
        try:
            dt_obj = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(
                milliseconds=float(dt_ms)
            )
        except Exception:
            continue
        yr = dt_obj.year
        if not (1925 <= yr <= 2004):
            continue
        dt_label = dt_obj.strftime("%Y-%m-%d")

        th_url = r.get("th") or ""
        dp_url = r.get("dp") or ""
        if not dp_url:
            continue
        m_th = _ECAN_FLOOD_SPLIT_RE.search(th_url)
        m_dp = _ECAN_FLOOD_SPLIT_RE.search(dp_url)
        if m_th and m_dp and m_th.group(1) == m_dp.group(1) and m_th.group(2) == m_dp.group(2):
            enc_dir = urllib.parse.quote(m_dp.group(1).strip(), safe="-_.()")
            enc_fn = urllib.parse.quote(m_dp.group(2).strip(), safe="-_.()")
            img_key = f"{enc_dir}|{enc_fn}"
            rule_key = None
        else:
            # Fallback: preserve full encoded proxy query string for thumb|display
            q_th = th_url.split("proxy.ashx?", 1)[1] if "proxy.ashx?" in th_url else ""
            q_dp = dp_url.split("proxy.ashx?", 1)[1] if "proxy.ashx?" in dp_url else ""
            if not q_dp:
                continue
            q_th = q_th or q_dp
            enc_th = urllib.parse.quote(q_th, safe="=&:-_.()")
            enc_dp = urllib.parse.quote(q_dp, safe="=&:-_.()")
            img_key = f"{enc_th}|{enc_dp}"
            rule_key = "raw"

        desc = clean_str(r.get("desc"), max_len=145)
        ptype = r.get("pt") or "Aerial"
        cat = clean_str(r.get("cat"), max_len=50)
        if desc:
            title = desc
        elif cat:
            title = f"{cat} — Historic {ptype} Flood Photo ({yr})"
        else:
            title = f"Canterbury Historic {ptype} Flood Photo ({dt_label})"

        notes_bits = ["Canterbury, New Zealand", f"{ptype} Flood Aerial"]
        if cat and cat.lower() not in title.lower():
            notes_bits.append(cat)
        if r.get("ft"):
            notes_bits.append(r["ft"])
        if r.get("by"):
            notes_bits.append(r["by"])
        notes_bits.append("Environment Canterbury (CC BY 3.0 NZ)")
        notes = clean_str(" · ".join(notes_bits), max_len=185)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, dt_label, yr, notes, 1200, 900, img_key, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "canterburyflood",
        "title": "Environment Canterbury — Historic Flood & River Aerial Archive (1940s–2004)",
        "shortTitle": "Canterbury Historic Flood Aerials (NZ)",
        "badge": "ECFL",
        "city": "Christchurch, Waimakariri, Rakaia, Selwyn, Waitaki & Canterbury, NZ",
        "sourceUrl": "https://canterburymaps.govt.nz/",
        "publisher": "Environment Canterbury Regional Council (CC BY 3.0 NZ)",
        "rights": (
            "Geolocated historical oblique and vertical flood and river aerial photographs across Canterbury, "
            "South Island, New Zealand (1940s–2004), published by Environment Canterbury under Creative Commons "
            "Attribution 3.0 New Zealand (CC BY 3.0 NZ)."
        ),
        "center": [-43.65, 171.9],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{ECAN_FLOOD_PROXY}?url=nothing&filename=%5CHistoric_Flood_Imagery%5C{{v0}}%5CThumbnail%5C{{v1}}",
                "preview": f"{ECAN_FLOOD_PROXY}?url=nothing&filename=%5CHistoric_Flood_Imagery%5C{{v0}}%5CDisplay%5C{{v1}}&ccby=Environment%20Canterbury",
                "full": f"{ECAN_FLOOD_PROXY}?url=nothing&filename=%5CHistoric_Flood_Imagery%5C{{v0}}%5CDisplay%5C{{v1}}&ccby=Environment%20Canterbury",
                "page": "https://canterburymaps.govt.nz/",
            },
            "raw": {
                "thumb": f"{ECAN_FLOOD_PROXY}?{{v0}}",
                "preview": f"{ECAN_FLOOD_PROXY}?{{v1}}",
                "full": f"{ECAN_FLOOD_PROXY}?{{v1}}",
                "page": "https://canterburymaps.govt.nz/",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 71. Fairfax County, Virginia (Washington D.C. Metro) — Historic Aerials (1937–2004)
# ---------------------------------------------------------------------------
FAIRFAX_BASE = "https://www.fairfaxcounty.gov/gisimagery/rest/services/AerialPhotography"
FAIRFAX_SERVICES = [
    (1937, "Scanned1937AerialPhotography", "1937 Scanned Film"),
    (1943, "Scanned1943AerialPhotography", "1943 Scanned Film"),
    (1953, "Scanned1953AerialPhotography", "1953 Scanned Film"),
    (1972, "Scanned1972AerialPhotography", "1972 Scanned Film"),
    (1980, "Scanned1980AerialPhotography", "1980 Scanned Film"),
    (1990, "Scanned1990AerialPhotography", "1990 Scanned Film"),
    (1997, "1997AerialPhotography6inch", "1997 6-inch Aerial"),
    (2002, "2002AerialPhotography1ft", "2002 1-ft Orthophoto"),
    (2003, "2003AerialPhotography6in", "2003 6-inch Orthophoto"),
    (2004, "2004AerialPhotography6inch", "2004 6-inch Orthophoto"),
]


def build_fairfaxaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[71/73] Building Fairfax County, Virginia (DC Metro) — Historic Aerial Photography (1937–2004)...", flush=True)
    cache_file = (raw_cache / "fairfaxaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for yr, svc, label in FAIRFAX_SERVICES:
            srv = f"{FAIRFAX_BASE}/{svc}/ImageServer"
            offset = 0
            page_size = 500
            yr_count = 0
            while True:
                qparams = {
                    "where": "Category=1",
                    "outFields": "OBJECTID,Name,Category",
                    "orderByFields": "OBJECTID ASC",
                    "resultOffset": str(offset),
                    "resultRecordCount": str(page_size),
                    "returnGeometry": "true",
                    "outSR": "4326",
                    "f": "json",
                }
                url = f"{srv}/query?{urllib.parse.urlencode(qparams)}"
                data = None
                last_err = None
                for attempt in range(5):
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                        with urllib.request.urlopen(req, timeout=45) as resp:
                            data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        if "error" in data:
                            raise RuntimeError(str(data["error"]))
                        break
                    except Exception as exc:
                        last_err = exc
                        time.sleep(1.0 * (2**attempt))
                if data is None:
                    raise RuntimeError(f"Fairfax {yr} fetch failed at offset {offset}: {last_err}")
                batch = data.get("features") or []
                if not batch:
                    break
                for f in batch:
                    a = f.get("attributes") or {}
                    oid = a.get("OBJECTID")
                    rings = (f.get("geometry") or {}).get("rings") or []
                    if oid is None or not rings:
                        continue
                    parsed = _ring_centroid_and_bbox(rings)
                    if not parsed:
                        continue
                    lat, lng, bbox = parsed
                    rows.append(
                        {
                            "yr": yr,
                            "lbl": label,
                            "oid": int(oid),
                            "nm": clean_str(a.get("Name"), max_len=45),
                            "lat": lat,
                            "lng": lng,
                            "bb": bbox,
                        }
                    )
                    yr_count += 1
                if len(batch) < page_size and not data.get("exceededTransferLimit"):
                    break
                offset += len(batch)
                time.sleep(0.05)
            print(f"    [Fairfax Aerials] {yr} ({svc}): {yr_count:,} frames", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        yr = int(r["yr"])
        oid = int(r["oid"])
        pid = f"{yr}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (38.55 <= lat <= 39.12 and -77.60 <= lng <= -76.95):
            continue
        nm = r.get("nm") or f"Frame {oid}"
        lbl = r.get("lbl") or f"{yr} Aerial"
        title = clean_str(f"Fairfax County {yr} Aerial — {nm}", max_len=135)
        notes = f"Fairfax County & Northern Virginia (Washington D.C. Metro), USA · {lbl} · Fairfax County GIS Open Data"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, f"y{yr}", None])

    url_rules = {}
    for yr, svc, _ in FAIRFAX_SERVICES:
        srv = f"{FAIRFAX_BASE}/{svc}/ImageServer"
        url_rules[f"y{yr}"] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://www.fairfaxcounty.gov/maps/historic-imagery-viewer",
        }
    url_rules["default"] = url_rules["y1937"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "fairfaxaerials",
        "title": "Fairfax County GIS — Historic Aerial Photography (1937–2004)",
        "shortTitle": "Fairfax County / DC Metro Aerials",
        "badge": "FFX",
        "city": "Fairfax, Tysons, Reston, McLean, Mount Vernon & Northern Virginia",
        "sourceUrl": "https://www.fairfaxcounty.gov/maps/historic-imagery-viewer",
        "publisher": "Fairfax County, Virginia — Geographic Information Systems (Open Public Data)",
        "rights": (
            "Geolocated historical scanned aerial film frames and orthophotos across Fairfax County and Northern "
            "Virginia (Washington D.C. metro area) spanning 10 surveys from 1937 to 2004, published openly by "
            "Fairfax County GIS."
        ),
        "center": [38.84, -77.27],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 72. Wisconsin Coastal Management Program — Great Lakes Oblique Shoreline Photos (1976 & 1978)
# ---------------------------------------------------------------------------
WI_SHORELINE_LAYER = (
    "https://services3.arcgis.com/PwSEIra0zgvwmApz/arcgis/rest/services/"
    "Wisconsin_Shoreline_Inventory_and_Oblique_Photo_Viewer__WCMP__WFL1/FeatureServer/1"
)
WI_SHORELINE_S3 = "https://web.s3.wisc.edu/shorelinephotos/1976_2007_inventories"
_WI_FIPS_COUNTIES = {
    "55003": "Ashland County",
    "55007": "Bayfield County",
    "55009": "Brown County",
    "55029": "Door County",
    "55031": "Douglas County",
    "55051": "Iron County",
    "55059": "Kenosha County",
    "55061": "Kewaunee County",
    "55071": "Manitowoc County",
    "55075": "Marinette County",
    "55079": "Milwaukee County",
    "55083": "Oconto County",
    "55089": "Ozaukee County",
    "55101": "Racine County",
    "55117": "Sheboygan County",
}


def build_wishoreline(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[72/73] Building Wisconsin Coastal Management Program — Great Lakes Oblique Shoreline Photos (1976 & 1978)...", flush=True)
    cache_file = (raw_cache / "wishoreline_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        feats = _fetch_arcgis_layer_all(
            WI_SHORELINE_LAYER,
            where="Year <= 2004",
            out_fields="OBJECTID_1,File_Name,Year,URL,URL_pop",
            order_field="OBJECTID_1",
            page_size=2000,
            label="WIShoreline",
        )
        rows = []
        for f in feats:
            a = f.get("attributes") or {}
            g = f.get("geometry") or {}
            x, y = g.get("x"), g.get("y")
            oid = a.get("OBJECTID_1")
            if x is None or y is None or oid is None:
                continue
            rows.append(
                {
                    "id": int(oid),
                    "fn": clean_str(a.get("File_Name"), max_len=80),
                    "yr": a.get("Year"),
                    "u": str(a.get("URL") or "").strip(),
                    "up": str(a.get("URL_pop") or "").strip(),
                    "lat": round(float(y), 5),
                    "lng": round(float(x), 5),
                }
            )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = str(r["id"])
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (42.45 <= lat <= 47.20 and -92.30 <= lng <= -86.70):
            continue
        try:
            yr = int(r["yr"])
        except Exception:
            continue
        if not (1970 <= yr <= 2004):
            continue
        u = r.get("u") or ""
        if "/LakeMichigan/1976/orig/" in u:
            rule_key, lake = "lm76", "Lake Michigan"
            base = u.rsplit("/orig/", 1)[1]
        elif "/LakeSuperior/1976/orig/" in u:
            rule_key, lake = "ls76", "Lake Superior"
            base = u.rsplit("/orig/", 1)[1]
        elif "/LakeSuperior/1978/orig/" in u:
            rule_key, lake = "ls78", "Lake Superior"
            base = u.rsplit("/orig/", 1)[1]
        else:
            continue
        if not base.lower().endswith(".jpg"):
            continue
        stem = base[:-4]

        # Build rich descriptive title from county FIPS or island filename
        parts = stem.split("_")
        county = _WI_FIPS_COUNTIES.get(parts[2], "") if len(parts) >= 3 else ""
        if county:
            seq = parts[-1]
            title = f"{lake} Shoreline — {county}, WI ({yr}) #{seq}"
        else:
            # e.g. MadelineIsland_057 -> Madeline Island #057
            pretty = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem.replace("_", " #", 1).replace("_", " "))
            title = clean_str(f"{lake} Shoreline — {pretty} ({yr})", max_len=135)
        place = f"{county}, Wisconsin" if county else "Apostle Islands / Lake Superior, Wisconsin"
        notes = f"{place} · {yr} Historic Oblique Shoreline Aerial · Wisconsin Coastal Management Program / NOAA / UW-Madison"

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1489, 1000, stem, rule_key, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "wishoreline",
        "title": "Wisconsin Coastal Management Program — Great Lakes Oblique Shoreline Photos (1976 & 1978)",
        "shortTitle": "Wisconsin Great Lakes Shoreline (1976–78)",
        "badge": "WI",
        "city": "Milwaukee, Door County, Apostle Islands, Sheboygan, Bayfield & Great Lakes WI",
        "sourceUrl": "https://wisconsinshoreline.org/",
        "publisher": "Wisconsin Coastal Management Program, NOAA Office for Coastal Management & UW-Madison",
        "rights": (
            "Geolocated 1976 and 1978 historic oblique coastal aerial photographs along Wisconsin's Lake Michigan "
            "and Lake Superior shorelines, produced by the Wisconsin Coastal Management Program, Wisconsin DNR, "
            "NOAA Office for Coastal Management, and University of Wisconsin–Madison."
        ),
        "center": [44.95, -89.2],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{WI_SHORELINE_S3}/LakeMichigan/1976/pop/{{v}}_pop.jpg",
                "preview": f"{WI_SHORELINE_S3}/LakeMichigan/1976/orig/{{v}}.jpg",
                "full": f"{WI_SHORELINE_S3}/LakeMichigan/1976/orig/{{v}}.jpg",
                "page": "https://wisconsinshoreline.org/",
            },
            "lm76": {
                "thumb": f"{WI_SHORELINE_S3}/LakeMichigan/1976/pop/{{v}}_pop.jpg",
                "preview": f"{WI_SHORELINE_S3}/LakeMichigan/1976/orig/{{v}}.jpg",
                "full": f"{WI_SHORELINE_S3}/LakeMichigan/1976/orig/{{v}}.jpg",
                "page": "https://wisconsinshoreline.org/",
            },
            "ls76": {
                "thumb": f"{WI_SHORELINE_S3}/LakeSuperior/1976/pop/{{v}}_pop.jpg",
                "preview": f"{WI_SHORELINE_S3}/LakeSuperior/1976/orig/{{v}}.jpg",
                "full": f"{WI_SHORELINE_S3}/LakeSuperior/1976/orig/{{v}}.jpg",
                "page": "https://wisconsinshoreline.org/",
            },
            "ls78": {
                "thumb": f"{WI_SHORELINE_S3}/LakeSuperior/1978/pop/{{v}}_pop.jpg",
                "preview": f"{WI_SHORELINE_S3}/LakeSuperior/1978/orig/{{v}}.jpg",
                "full": f"{WI_SHORELINE_S3}/LakeSuperior/1978/orig/{{v}}.jpg",
                "page": "https://wisconsinshoreline.org/",
            },
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 73. Boston Public Library — James Fergusson Collection of Indian Architecture (1850s–1880s)
# ---------------------------------------------------------------------------
def build_fergussonindia(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[73/73] Building Boston Public Library — James Fergusson Collection of Indian Architecture (1850s–1880s)...", flush=True)
    cache_file = (raw_cache / "fergussonindia_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        def fetch_ferg_page(page_num: int) -> dict:
            qs = urllib.parse.urlencode(
                [
                    ("f[reuse_allowed_ssi][]", "no restrictions"),
                    ("f[collection_name_ssim][]", "James Fergusson Collection of Photographs of Indian Architecture"),
                    ("q", "subject_coordinates_geospatial:*"),
                    ("per_page", "100"),
                    ("page", str(page_num)),
                ]
            )
            return _fetch_json_app(f"{DIGITALCOMMONWEALTH_SEARCH_URL}?{qs}", timeout=30)

        def _slim_ferg(item: dict) -> dict | None:
            a = item.get("attributes") or {}
            eid = str(a.get("exemplary_image_ssi") or "").strip()
            if not eid:
                return None
            lat, lng, place = _dc_parse_best_geo(a)
            if lat is None or lng is None:
                return None
            names = a.get("name_tsim") or []
            maker = clean_str(names[0], max_len=65) if names else ""
            return {
                "id": str(item.get("id") or "").strip(),
                "eid": eid,
                "t": clean_str(a.get("title_info_primary_tsi"), max_len=160),
                "d": (a.get("date_tsim") or [None])[0],
                "y": (a.get("date_start_dtsi") or ""),
                "pl": clean_str(place, max_len=90),
                "mk": maker,
                "lat": lat,
                "lng": lng,
            }

        first = fetch_ferg_page(1)
        pages_info = (first.get("meta") or {}).get("pages") or {}
        total_pages = int(pages_info.get("total_pages") or 1)
        total_count = int(pages_info.get("total_count") or 0)
        print(f"  [Fergusson India] {total_count:,} geolocated 19th-c. prints across {total_pages} pages", flush=True)

        records = []
        for item in first.get("data") or []:
            slim = _slim_ferg(item)
            if slim:
                records.append(slim)

        if total_pages > 1:
            with ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(fetch_ferg_page, p): p for p in range(2, total_pages + 1)}
                for fut in as_completed(futs):
                    res = fut.result()
                    for item in res.get("data") or []:
                        slim = _slim_ferg(item)
                        if slim:
                            records.append(slim)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        raw_id = str(r.get("id") or "").strip()
        raw_eid = str(r.get("eid") or "").strip()
        if not raw_id or not raw_eid:
            continue
        pid = raw_id.replace("commonwealth:", "")
        eid = raw_eid.replace("commonwealth:", "")
        if not pid or not eid or pid in seen:
            continue
        lat, lng = round(float(r["lat"]), 5), round(float(r["lng"]), 5)
        # Keep South/Southeast Asian sites and skip coarse integer-only country centroids (e.g. 20.0, 77.0 India)
        if not (5.0 <= lat <= 37.5 and 65.0 <= lng <= 108.0):
            continue
        if abs(lat - round(lat)) < 1e-4 and abs(lng - round(lng)) < 1e-4:
            continue

        raw_d = clean_str(r.get("d"), max_len=36)
        raw_y = clean_str(r.get("y"), max_len=16)
        yr = extract_year(raw_y) or extract_year(raw_d)
        if yr is not None and yr > 1940:
            continue
        if yr is not None and yr < 1840:
            yr = None
        if raw_d:
            year_label = raw_d.strip("[]")
        elif yr:
            year_label = str(yr)
        else:
            year_label = "ca. 1850–1886"

        title = clean_str(r.get("t"), max_len=155) or f"Indian Architecture Print ({pid})"
        place = clean_str(r.get("pl"), max_len=85)
        maker = clean_str(r.get("mk"), max_len=60)
        notes_bits = [p for p in (place, maker, "James Fergusson Collection · Boston Public Library (Public Domain)") if p]
        notes = clean_str(" · ".join(notes_bits), max_len=185)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, year_label, yr, notes, 1400, 1100, eid, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "fergussonindia",
        "title": "Boston Public Library — James Fergusson Collection of Indian Architecture (1850s–1880s)",
        "shortTitle": "Fergusson Indian Architecture (1850s–80s)",
        "badge": "IND",
        "city": "Ellora, Ajanta, Bhubaneswar, Mahabalipuram, Delhi, Agra, Hampi & India",
        "sourceUrl": "https://www.digitalcommonwealth.org/collections/commonwealth:0c486p88k",
        "publisher": "Boston Public Library — Fine Arts Department (via Digital Commonwealth IIIF)",
        "rights": (
            "19th-century albumen photographs of historic rock-cut caves, temples, mosques, forts, and monuments "
            "across India and South Asia (1850s–1880s) assembled by architectural historian James Fergusson and "
            "preserved at the Boston Public Library under No Known Copyright Restrictions / Public Domain."
        ),
        "center": [21.5, 78.5],
        "zoom": 5,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:{v}/full/400,/0/default.jpg",
                "preview": "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:{v}/full/800,/0/default.jpg",
                "full": "https://iiif.digitalcommonwealth.org/iiif/2/commonwealth:{v}/full/1400,/0/default.jpg",
                "page": "https://www.digitalcommonwealth.org/search/commonwealth:{id}",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 74. Montana DNRC — Water Resources Survey Historic Aerials (1940s–1960s)
# ---------------------------------------------------------------------------
MT_WRS_SRV = "https://gis.dnrc.mt.gov/imagery/rest/services/Historic/DNRC_WaterResourcesSurvey/ImageServer"


def build_montanaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[74/80] Building Montana DNRC — Water Resources Survey Historic Aerial Photography (1940s–1960s)...", flush=True)
    cache_file = (raw_cache / "montanaaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        offset = 0
        page_size = 1000
        while True:
            qparams = {
                "where": "Category=1",
                "outFields": "OBJECTID,Name,Category",
                "orderByFields": "OBJECTID ASC",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_size),
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "json",
            }
            url = f"{MT_WRS_SRV}/query?{urllib.parse.urlencode(qparams)}"
            data = None
            last_err = None
            for attempt in range(5):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                    with urllib.request.urlopen(req, timeout=45) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if "error" in data:
                        raise RuntimeError(str(data["error"]))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.0 * (2**attempt))
            if data is None:
                raise RuntimeError(f"Montana DNRC fetch failed at offset {offset}: {last_err}")
            batch = data.get("features") or []
            if not batch:
                break
            for f in batch:
                a = f.get("attributes") or {}
                oid = a.get("OBJECTID")
                rings = (f.get("geometry") or {}).get("rings") or []
                if oid is None or not rings:
                    continue
                parsed = _ring_centroid_and_bbox(rings)
                if not parsed:
                    continue
                lat, lng, bbox = parsed
                rows.append(
                    {
                        "id": int(oid),
                        "nm": clean_str(a.get("Name"), max_len=36),
                        "lat": lat,
                        "lng": lng,
                        "bb": bbox,
                    }
                )
            if len(rows) % 5000 < len(batch) or len(batch) < page_size:
                print(f"    [Montana DNRC] fetched {len(rows):,} frames...", flush=True)
            if len(batch) < page_size and not data.get("exceededTransferLimit"):
                break
            offset += len(batch)
            time.sleep(0.05)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = str(r["id"])
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (44.30 <= lat <= 49.05 and -116.15 <= lng <= -104.00):
            continue
        nm = r.get("nm") or pid
        title = clean_str(f"Montana Water Resources Survey (1940s–1960s) — Frame {nm}", max_len=130)
        notes = "Montana, USA · Water Resources Survey Scanned Aerial Negative · Montana DNRC (Open State Data)"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, "1940s–1960s", 1952, notes, 1200, 1200, r["bb"], None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "montanaaerials",
        "title": "Montana DNRC — Water Resources Survey Historic Aerial Photography (1940s–1960s)",
        "shortTitle": "Montana Historic Aerials (1940s–60s)",
        "badge": "MT",
        "city": "Helena, Bozeman, Missoula, Billings, Great Falls & Statewide Montana",
        "sourceUrl": "https://dnrc.mt.gov/",
        "publisher": "Montana Department of Natural Resources and Conservation (Open State Data)",
        "rights": (
            "High-resolution scanned historical aerial photography spanning the early 1940s through the early 1960s "
            "collected for the Montana Water Resources Survey (WRS) and published openly by the Montana Department "
            "of Natural Resources and Conservation (DNRC)."
        ),
        "center": [46.85, -110.35],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{MT_WRS_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=320,320&format=jpg&f=image",
                "preview": f"{MT_WRS_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=800,800&format=jpg&f=image",
                "full": f"{MT_WRS_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
                "page": "https://dnrc.mt.gov/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 75. Environment Southland (NZ) — Historic Aerial Photography Archive (1940s–2004)
# ---------------------------------------------------------------------------
SOUTHLAND_NZ_LAYER = "https://maps.es.govt.nz/server/rest/services/Public/General/MapServer/34"
SOUTHLAND_NZ_PREFIX = "https://southmaps.es.govt.nz/apps/historic-imagery/photos/"


def build_southlandnz(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[75/80] Building Environment Southland (NZ) — Historic Aerial Photography Archive (1940s–2004)...", flush=True)
    cache_file = (raw_cache / "southlandnz_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        feats = _fetch_arcgis_layer_all(
            SOUTHLAND_NZ_LAYER,
            where="1=1",
            out_fields="OBJECTID,Name,Description,DateTaken,Scale",
            order_field="OBJECTID",
            page_size=1000,
            label="SouthlandNZ",
        )
        rows = []
        for f in feats:
            a = f.get("attributes") or {}
            oid = a.get("OBJECTID")
            xy = _geom_centroid_xy(f.get("geometry") or {})
            if oid is None or not xy:
                continue
            lat, lng = xy
            rows.append(
                {
                    "id": int(oid),
                    "nm": str(a.get("Name") or "").strip(),
                    "desc": clean_str(a.get("Description"), max_len=140),
                    "dt": clean_str(a.get("DateTaken"), max_len=32),
                    "sc": a.get("Scale"),
                    "lat": lat,
                    "lng": lng,
                }
            )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = str(r["id"])
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (-47.5 <= lat <= -44.2 and 166.0 <= lng <= 169.8):
            continue
        raw_dt = r.get("dt") or ""
        yr = extract_year(raw_dt)
        if yr is None or not (1930 <= yr <= 2004):
            continue
        raw_u = (r.get("nm") or "").replace("\\", "/").strip()
        if not raw_u.lower().startswith(SOUTHLAND_NZ_PREFIX):
            continue
        rel = raw_u[len(SOUTHLAND_NZ_PREFIX) :].lstrip("/")
        if not rel.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        enc_rel = urllib.parse.quote(rel, safe="/-_.()")

        desc = clean_str(r.get("desc"), max_len=130)
        fname = rel.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        if desc:
            title = clean_str(f"{desc} — Southland Aerial ({yr})", max_len=145)
        else:
            title = clean_str(f"Southland Historic Aerial {yr} — {fname}", max_len=145)

        sc = r.get("sc")
        notes_bits = ["Southland, New Zealand"]
        if desc:
            notes_bits.append(desc)
        if isinstance(sc, (int, float)) and sc > 0:
            notes_bits.append(f"Scale 1:{int(sc):,}")
        notes_bits.append(f"Frame {fname}")
        notes_bits.append("Environment Southland Regional Council (Public Aerial Archive)")
        notes = clean_str(" · ".join(notes_bits), max_len=185)

        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, raw_dt or str(yr), yr, notes, 1600, 1280, enc_rel, None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "southlandnz",
        "title": "Environment Southland — Historic Aerial Photography Archive (1964–2004)",
        "shortTitle": "Southland Historic Aerials (NZ)",
        "badge": "SLNZ",
        "city": "Invercargill, Fiordland, Stewart Island, Gore, Bluff & Southland, NZ",
        "sourceUrl": "https://maps.es.govt.nz/",
        "publisher": "Environment Southland Regional Council (New Zealand)",
        "rights": (
            "Geolocated historical aerial survey photography across Southland, Fiordland, and Stewart Island, "
            "South Island, New Zealand (1964–2004), published openly via Environment Southland's public historic "
            "imagery service."
        ),
        "center": [-46.0, 168.1],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{SOUTHLAND_NZ_PREFIX}{{v}}",
                "preview": f"{SOUTHLAND_NZ_PREFIX}{{v}}",
                "full": f"{SOUTHLAND_NZ_PREFIX}{{v}}",
                "page": "https://maps.es.govt.nz/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 76. Guilford County GIS (North Carolina) — Historic Aerials (1937–2002)
# ---------------------------------------------------------------------------
GUILFORD_BASE = "https://gcgis.guilfordcountync.gov/imagery/rest/services/Imagery"
GUILFORD_SERVICES = [
    (1937, "1937_Guilford_Aerial", "1937 Abrams Aerial Survey"),
    (1951, "1951_Guilford_Aerial", "1951 Historic Aerial"),
    (1955, "1955_Guilford_Aerial", "1955 Historic Aerial"),
    (1962, "1962_Guilford_Aerial", "1962 Historic Aerial"),
    (1964, "1964_Guilford_Aerial", "1964 Historic Aerial"),
    (1967, "1967_Guilford_Aerial", "1967 Historic Aerial"),
    (1970, "1970_Guilford_Aerial", "1970 Historic Aerial"),
    (1974, "1974_Guilford_Aerial", "1974 Historic Aerial"),
    (1977, "1977_Guilford_Aerial", "1977 Historic Aerial"),
    (1983, "1983_Guilford_Aerial", "1983 Historic Aerial"),
    (1995, "1995_Orthos", "1995 Orthophoto"),
    (1997, "1997_Guilford_Aerial", "1997 Historic Aerial"),
    (1998, "1998_Ortho_HP", "1998 High Point Orthophoto"),
    (2002, "2002_Orthos", "2002 Orthophoto"),
]


def build_guilfordaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[76/80] Building Guilford County GIS (North Carolina) — Historic Aerial Photography (1937–2002)...", flush=True)
    cache_file = (raw_cache / "guilfordaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for yr, svc, label in GUILFORD_SERVICES:
            srv = f"{GUILFORD_BASE}/{svc}/ImageServer"
            offset = 0
            page_size = 500
            yr_count = 0
            while True:
                qparams = {
                    "where": "Category=1",
                    "outFields": "OBJECTID,Name,Category",
                    "orderByFields": "OBJECTID ASC",
                    "resultOffset": str(offset),
                    "resultRecordCount": str(page_size),
                    "returnGeometry": "true",
                    "outSR": "4326",
                    "f": "json",
                }
                url = f"{srv}/query?{urllib.parse.urlencode(qparams)}"
                data = None
                last_err = None
                for attempt in range(5):
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                        with urllib.request.urlopen(req, timeout=45) as resp:
                            data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        if "error" in data:
                            raise RuntimeError(str(data["error"]))
                        break
                    except Exception as exc:
                        last_err = exc
                        time.sleep(1.0 * (2**attempt))
                if data is None:
                    raise RuntimeError(f"Guilford {yr} fetch failed at offset {offset}: {last_err}")
                batch = data.get("features") or []
                if not batch:
                    break
                for f in batch:
                    a = f.get("attributes") or {}
                    oid = a.get("OBJECTID")
                    rings = (f.get("geometry") or {}).get("rings") or []
                    if oid is None or not rings:
                        continue
                    parsed = _ring_centroid_and_bbox(rings)
                    if not parsed:
                        continue
                    lat, lng, bbox = parsed
                    rows.append(
                        {
                            "yr": yr,
                            "lbl": label,
                            "oid": int(oid),
                            "nm": clean_str(a.get("Name"), max_len=40),
                            "lat": lat,
                            "lng": lng,
                            "bb": bbox,
                        }
                    )
                    yr_count += 1
                if len(batch) < page_size and not data.get("exceededTransferLimit"):
                    break
                offset += len(batch)
                time.sleep(0.05)
            print(f"    [Guilford NC] {yr} ({svc}): {yr_count:,} frames", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        yr = int(r["yr"])
        oid = int(r["oid"])
        pid = f"{yr}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (35.85 <= lat <= 36.30 and -80.15 <= lng <= -79.48):
            continue
        nm = r.get("nm") or f"Frame {oid}"
        lbl = r.get("lbl") or f"{yr} Aerial"
        title = clean_str(f"Guilford County {yr} Aerial — {nm}", max_len=135)
        notes = f"Greensboro, High Point & Guilford County, North Carolina · {lbl} · Guilford County GIS Open Data"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, f"y{yr}", None])

    url_rules = {}
    for yr, svc, _ in GUILFORD_SERVICES:
        srv = f"{GUILFORD_BASE}/{svc}/ImageServer"
        url_rules[f"y{yr}"] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://www.guilfordcountync.gov/our-county/information-services/geographic-information-systems",
        }
    url_rules["default"] = url_rules["y1937"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "guilfordaerials",
        "title": "Guilford County GIS — Historic Aerial Photography (1937–2002)",
        "shortTitle": "Guilford County NC Aerials (1937–2002)",
        "badge": "GNC",
        "city": "Greensboro, High Point, Jamestown & Guilford County, North Carolina",
        "sourceUrl": "https://www.guilfordcountync.gov/our-county/information-services/geographic-information-systems",
        "publisher": "Guilford County, North Carolina — Geographic Information Systems (Open Public Data)",
        "rights": (
            "Geolocated historical aerial photography across Greensboro, High Point, and Guilford County, North "
            "Carolina spanning 14 surveys from the 1937 Abrams Aerial Survey through 2002, published openly by "
            "Guilford County GIS."
        ),
        "center": [36.07, -79.79],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 77. Wisconsin DNR / SCO — 1937–1941 Statewide Historic Aerials (WHAIFinder)
# ---------------------------------------------------------------------------
WI_1930S_SRV = "https://dnrmaps.wi.gov/arcgis_image/rest/services/DW_Imagery/EN_Image_Basemap_1930s_Leaf_On/ImageServer"


def build_wisconsin1930s(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[77/80] Building Wisconsin DNR / State Cartographer's Office — 1937–1941 Historic Aerials...", flush=True)
    cache_file = (raw_cache / "wisconsin1930s_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        offset = 0
        page_size = 1000
        while True:
            qparams = {
                "where": "Category=1",
                "outFields": "OBJECTID,Name,Category",
                "orderByFields": "OBJECTID ASC",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_size),
                "returnGeometry": "true",
                "outSR": "4326",
                "f": "json",
            }
            url = f"{WI_1930S_SRV}/query?{urllib.parse.urlencode(qparams)}"
            data = None
            last_err = None
            for attempt in range(5):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                    with urllib.request.urlopen(req, timeout=45) as resp:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if "error" in data:
                        raise RuntimeError(str(data["error"]))
                    break
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.0 * (2**attempt))
            if data is None:
                raise RuntimeError(f"Wisconsin 1930s fetch failed at offset {offset}: {last_err}")
            batch = data.get("features") or []
            if not batch:
                break
            for f in batch:
                a = f.get("attributes") or {}
                oid = a.get("OBJECTID")
                rings = (f.get("geometry") or {}).get("rings") or []
                if oid is None or not rings:
                    continue
                parsed = _ring_centroid_and_bbox(rings)
                if not parsed:
                    continue
                lat, lng, bbox = parsed
                rows.append(
                    {
                        "id": int(oid),
                        "nm": clean_str(a.get("Name"), max_len=60),
                        "lat": lat,
                        "lng": lng,
                        "bb": bbox,
                    }
                )
            if len(batch) < page_size and not data.get("exceededTransferLimit"):
                break
            offset += len(batch)
            time.sleep(0.05)
        print(f"    [WI 1930s] fetched {len(rows):,} frames", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = str(r["id"])
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (42.45 <= lat <= 47.15 and -93.00 <= lng <= -86.70):
            continue
        nm = r.get("nm") or pid
        # Format e.g. 01N09E02_Avon_NW_Rock -> Avon NW, Rock County
        parts = [p for p in nm.split("_") if p]
        if len(parts) >= 3 and re.match(r"^\d{2}[NS]\d{2}[EW]", parts[0]):
            county = parts[-1].replace("-", " ")
            place = " ".join(parts[1:-1])
            loc_str = f"{place}, {county} County, Wisconsin"
            title = clean_str(f"Wisconsin 1937–1941 Aerial — {place} ({county} County)", max_len=135)
        else:
            loc_str = "Wisconsin, USA"
            title = clean_str(f"Wisconsin 1937–1941 Aerial — {nm}", max_len=135)
        notes = clean_str(f"{loc_str} · 1937–1941 USDA / WHAIFinder Film Negative · Wisconsin SCO & DNR (Public Domain)", max_len=185)
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, "1937–1941", 1938, notes, 1200, 1200, r["bb"], None, None])

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "wisconsin1930s",
        "title": "Wisconsin DNR & State Cartographer's Office — 1937–1941 Historic Aerials",
        "shortTitle": "Wisconsin 1937–41 Aerials (WHAIFinder)",
        "badge": "WI37",
        "city": "Madison, Milwaukee, Green Bay, Driftless Area & Statewide Wisconsin",
        "sourceUrl": "https://maps.sco.wisc.edu/WHAIFinder/",
        "publisher": "Wisconsin State Cartographer's Office & Wisconsin DNR (Public Domain USDA)",
        "rights": (
            "Georeferenced 1937–1941 Depression-era USDA historical aerial photographs across Wisconsin sourced "
            "from the Wisconsin Historic Aerial Image Finder (WHAIFinder) at the State Cartographer's Office and "
            "published openly by the Wisconsin Department of Natural Resources (Public Domain)."
        ),
        "center": [44.5, -89.8],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{WI_1930S_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=360,360&format=jpg&f=image",
                "preview": f"{WI_1930S_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=800,800&format=jpg&f=image",
                "full": f"{WI_1930S_SRV}/{{id}}/image?bbox={{v}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
                "page": "https://maps.sco.wisc.edu/WHAIFinder/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 78. Library and Archives Canada — Historic Documentary Archive (1860s–2004)
# ---------------------------------------------------------------------------
_LAC_NONPHOTO_RE = re.compile(
    r"\b(?:map|carte|plan|painting|peinture|watercolour|watercolor|aquarelle|drawing|dessin|sketch|esquisse|"
    r"lithograph|engraving|gravure|etching|poster|affiche|cartoon|caricature|illustration|coat of arms|"
    r"manuscript|letter|lettre|charter|document|diagram|stamp|timbre|medal|coin|flag|emblem)\b",
    re.I,
)
_LAC_ART_COLL_RE = re.compile(
    r"(?:\bAcc\.\s*No\.|\b(?:Peter Winkworth|Documentary Art|Prints? and Drawings?|Posters? Collection|"
    r"oil on canvas|watercolour|watercolor|aquarelle|engraving|lithograph|woodcut|chromolithograph|"
    r"etching|pen and ink|graphite on paper)\b)",
    re.I,
)
_LAC_DATE_FIELD_RE = re.compile(
    r"Date(?:\(s\))?\s*(?:/\s*Date(?:\(s\))?)?\s*:\s*([^\n]{3,90}?)(?:\s+Reference|\s+Ref\.|\s+Location|\s+Lieu|\s+Credit|\s+Creator|\s+MIKAN|\s+ITEM|\s+Copyright|\s+http|$)",
    re.I,
)
_LAC_LOC_FIELD_RE = re.compile(
    r"Location\s*(?:/\s*Lieu)?\s*:\s*([^\n]{2,90}?)(?:\s+Credit|\s+Mention|\s+Reference|\s+Copyright|\s+Restrictions|\s+http|$)",
    re.I,
)
_LAC_CREATOR_RE = re.compile(r"Creator(?:\(s\))?\s*(?:/\s*Créateur(?:\(s\))?)?\s*:\s*([^/\n]{2,70}?)(?:\s+Date|\s+Reference|\s+Copyright|$)", re.I)


def build_laccanada(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[78/80] Building Library and Archives Canada — Historic Documentary Archive (1850–2004)...", flush=True)
    cache_file = (raw_cache / "laccanada_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"Images from Library and Archives Canada" nearcoord:20000km,45.4,-75.7',
            "Library and Archives Canada",
            max_results=2000,
            use_thumb=False,
            desc_max_len=650,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w = int(r.get("w") or 0)
        h = int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = re.sub(r"\s*\(\d{8,12}\)\s*$", "", raw_t).strip(" -,;:")
        desc = str(r.get("desc") or "")
        cats = str(r.get("cats") or "")
        if not raw_t or _LAC_NONPHOTO_RE.search(raw_t) or _LAC_NONPHOTO_RE.search(cats):
            continue
        # Exclude fine-art prints, lithographs, paintings & documentary art collections (Acc. No. / Peter Winkworth)
        if _LAC_ART_COLL_RE.search(desc):
            continue

        # Extract authentic archival year: prefer explicit Date(s) field in LAC description, then title, then pre-2005 DateTimeOriginal
        year = None
        year_label = None
        m_df = _LAC_DATE_FIELD_RE.search(desc)
        if m_df:
            df_raw = m_df.group(1).split(" / ")[0].strip(" .,;:-")
            df_val = clean_str(df_raw, max_len=28)
            yrs_found = [int(y) for y in re.findall(r"\b(18\d\d|19\d\d|200[0-4])\b", df_val) if 1850 <= int(y) <= 2004]
            if yrs_found:
                # For dates like "[1849], 1909", pick the later photographic year when bracketed earlier year precedes it
                year = yrs_found[-1] if df_val.startswith("[") and len(yrs_found) >= 2 else yrs_found[0]
                year_label = df_val if (len(df_val) <= 24 and not re.search(r"\b(?:http|mikan|item|ref)", df_val, re.I)) else str(year)
        if year is None:
            yr_ti = extract_year_from_title(raw_t)
            if yr_ti is not None and 1850 <= yr_ti <= 2004:
                year = yr_ti
                year_label = str(yr_ti)
        if year is None:
            raw_dt = (r.get("dt") or "").strip()
            if "taken on" in raw_dt.lower():
                yr_dt = extract_year(raw_dt.split("200", 1)[0] if "200" in raw_dt[12:] else raw_dt)
            elif not re.search(r"\b20\d\d-\d\d-\d\d\s+\d\d:\d\d", raw_dt):
                yr_dt = extract_year(raw_dt)
            else:
                yr_dt = None
            if yr_dt is not None and 1850 <= yr_dt <= 2004:
                year = yr_dt
                year_label = str(yr_dt)
        if year is None:
            desc_head = desc.split("Copyright")[0].split("Restrictions")[0]
            cleaned_desc = re.sub(r"\b1[789]\d\d\s*[-–]\s*19\d\d\b", "", desc_head.split("Reference")[0])
            yr_d = extract_year(cleaned_desc)
            if yr_d is not None and 1850 <= yr_d <= 2004:
                year = yr_d
                year_label = str(yr_d)
        if year is None:
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        # Prefer clean English title from LAC "Title / Titre : <English> / <French>" when available
        title = clean_str(raw_t, max_len=150)
        m_lt = re.search(r"Title\s*(?:/\s*Titre)?\s*:\s*([^/\n]{6,135}?)(?:\s*/\s*|\s+Creator|\s+Date|$)", desc, re.I)
        if m_lt:
            en_t = clean_str(m_lt.group(1), max_len=145)
            if en_t and len(en_t) >= 8:
                title = en_t

        # Extract real geographic place from LAC "Location / Lieu : ..."
        place = "Canada & Overseas Archives"
        m_loc = _LAC_LOC_FIELD_RE.search(desc)
        if m_loc:
            loc_clean = clean_str(m_loc.group(1).split(" / ")[0].strip(" .,;:-"), max_len=65)
            if loc_clean and len(loc_clean) >= 3 and not loc_clean.lower().startswith(("unknown", "inconnu")):
                place = loc_clean

        art = clean_str(r.get("art"), max_len=55)
        art_low = art.lower()
        if not art or any(k in art_low for k in ("unknown", "anonymous", "inconnu", "biblioarchives", "libraryarchives", "library and archives canada")):
            art = ""
            m_cr = _LAC_CREATOR_RE.search(desc)
            if m_cr:
                cand = clean_str(m_cr.group(1), max_len=55)
                if cand and not any(k in cand.lower() for k in ("unknown", "anonymous", "inconnu", "biblioarchives", "library and archives")):
                    art = cand
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain / CC BY 2.0"

        notes_parts = [place]
        if art:
            notes_parts.append(art)
        notes_parts.append(f"Library and Archives Canada · {lic}")
        notes = clean_str(" · ".join(notes_parts), max_len=185)

        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, year_label or str(year), year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "laccanada",
        "title": "Library and Archives Canada — Historic Documentary Archive (1850–2004)",
        "shortTitle": "Library & Archives Canada",
        "badge": "LAC",
        "city": "Ottawa, Montréal, Toronto, Québec, Vancouver, Prairies & WWII Overseas",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_Library_and_Archives_Canada",
        "publisher": "Library and Archives Canada / Bibliothèque et Archives Canada (via Wikimedia Commons)",
        "rights": (
            "Geolocated historical documentary, daguerreotype, railway, civic, Indigenous heritage, and wartime "
            "photographs (1850–2004) from Library and Archives Canada (Bibliothèque et Archives Canada), released "
            "openly under Public Domain / CC BY 2.0 via Wikimedia Commons."
        ),
        "center": [48.5, -86.0],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 79. State of Hawaii Office of Planning — Historic Aerial Photography (1950–2000)
# ---------------------------------------------------------------------------
HAWAII_BASE = "https://geodata.hawaii.gov/arcgis/rest/services/SoH_Imagery"
HAWAII_SERVICES = [
    ("y1950", 1950, "Maui1950BW", "1950 USGS B&W Aerial"),
    ("y1965", 1965, "NRCS_1965", "1965 USDA NRCS Aerial"),
    ("y1977", 1977, "BW_1977", "1976–1977 B&W Aerial DOQ"),
    ("y2000c", 2000, "coastal_2000", "2000 Coastal Aerial"),
    ("y2000d", 2000, "doqq_2000", "2000 Natural Color DOQQ"),
]


def _hawaii_island_name(lat: float, lng: float) -> str:
    if lng < -159.0:
        return "Kauaʻi / Niʻihau"
    if lng < -157.5:
        return "Oʻahu"
    if lat > 21.02 and lng < -156.65:
        return "Molokaʻi"
    if lat < 20.95 and lng < -156.75:
        return "Lānaʻi"
    if lat < 20.62 and lng < -156.50:
        return "Kahoʻolawe"
    if lng < -155.92:
        return "Maui"
    return "Hawaiʻi Island (Big Island)"


def build_hawaiiaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[79/80] Building State of Hawaii Office of Planning — Historic Aerial Photography (1950–2000)...", flush=True)
    cache_file = (raw_cache / "hawaiiaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, svc, label in HAWAII_SERVICES:
            srv = f"{HAWAII_BASE}/{svc}/ImageServer"
            offset = 0
            page_size = 500
            yr_count = 0
            while True:
                qparams = {
                    "where": "Category=1",
                    "outFields": "OBJECTID,Name,Category",
                    "orderByFields": "OBJECTID ASC",
                    "resultOffset": str(offset),
                    "resultRecordCount": str(page_size),
                    "returnGeometry": "true",
                    "outSR": "4326",
                    "f": "json",
                }
                url = f"{srv}/query?{urllib.parse.urlencode(qparams)}"
                data = None
                last_err = None
                for attempt in range(5):
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                        with urllib.request.urlopen(req, timeout=45) as resp:
                            data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        if "error" in data:
                            raise RuntimeError(str(data["error"]))
                        break
                    except Exception as exc:
                        last_err = exc
                        time.sleep(1.0 * (2**attempt))
                if data is None:
                    raise RuntimeError(f"Hawaii {svc} fetch failed at offset {offset}: {last_err}")
                batch = data.get("features") or []
                if not batch:
                    break
                for f in batch:
                    a = f.get("attributes") or {}
                    oid = a.get("OBJECTID")
                    rings = (f.get("geometry") or {}).get("rings") or []
                    if oid is None or not rings:
                        continue
                    parsed = _ring_centroid_and_bbox(rings)
                    if not parsed:
                        continue
                    lat, lng, bbox = parsed
                    rows.append(
                        {
                            "rk": rkey,
                            "yr": yr,
                            "lbl": label,
                            "oid": int(oid),
                            "nm": clean_str(a.get("Name"), max_len=55),
                            "lat": lat,
                            "lng": lng,
                            "bb": bbox,
                        }
                    )
                    yr_count += 1
                if len(batch) < page_size and not data.get("exceededTransferLimit"):
                    break
                offset += len(batch)
                time.sleep(0.05)
            print(f"    [Hawaii Aerials] {svc}: {yr_count:,} frames", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        yr = int(r["yr"])
        oid = int(r["oid"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (18.80 <= lat <= 22.35 and -160.35 <= lng <= -154.70):
            continue
        island = _hawaii_island_name(lat, lng)
        nm = r.get("nm") or f"Frame {oid}"
        lbl = r.get("lbl") or f"{yr} Aerial"
        title = clean_str(f"{island} {yr} Aerial — {nm}", max_len=135)
        notes = f"{island}, Hawaii, USA · {lbl} · Hawaii Statewide GIS Program (Public Domain)"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, rk, None])

    url_rules = {}
    for rkey, _, svc, _ in HAWAII_SERVICES:
        srv = f"{HAWAII_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://geoportal.hawaii.gov/",
        }
    url_rules["default"] = url_rules["y1977"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "hawaiiaerials",
        "title": "State of Hawaii GIS — Historic Aerial Photography (1950–2000)",
        "shortTitle": "Hawaii Historic Aerials (1950–2000)",
        "badge": "HI",
        "city": "Oʻahu, Maui, Kauaʻi, Molokaʻi, Lānaʻi & Hawaiʻi Island (Big Island)",
        "sourceUrl": "https://geoportal.hawaii.gov/",
        "publisher": "State of Hawaii Office of Planning — Statewide GIS Program (USGS / USDA NRCS)",
        "rights": (
            "Historic aerial photography spanning the Hawaiian Islands from 1950 through 2000 (1950 Maui USGS B&W, "
            "1965 USDA NRCS, 1976–1977 statewide B&W DOQ, and 2000 coastal & natural-color DOQQ surveys), "
            "published openly via the Hawaii Statewide GIS Program."
        ),
        "center": [20.65, -157.3],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 80. Nationaal Archief (National Archives of the Netherlands) — Historic Photos (1880s–2004)
# ---------------------------------------------------------------------------
_NA_NONPHOTO_RE = re.compile(
    r"\b(?:kaart|map|plattegrond|drawing|tekening|poster|affiche|brief|letter|document|manuscript|charter|logo|coat of arms|wapen)\b",
    re.I,
)


def build_nationaalarchief(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[80/80] Building Nationaal Archief (Netherlands) — Historic Documentary Archive (1880s–2004)...", flush=True)
    cache_file = (raw_cache / "nationaalarchief_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap incategory:"Images from Nationaal Archief" nearcoord:20000km,52.0,5.0',
            "Nationaal Archief",
            max_results=1000,
            use_thumb=False,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat = r.get("lat")
        lng = r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w = int(r.get("w") or 0)
        h = int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = re.sub(r",?\s*Bestanddeelnr\s+[\w\-\.]+(?:\s*\([^)]*\))?\s*$", "", raw_t, flags=re.I).strip(" -,;:")
        if not raw_t or _NA_NONPHOTO_RE.search(raw_t):
            continue

        raw_dt = (r.get("dt") or "").strip()
        yr_dt = extract_year(raw_dt) if raw_dt else None
        yr_ti = extract_year_from_title(raw_t)
        if yr_dt is not None and 1850 <= yr_dt <= 2004:
            year = yr_dt
        elif yr_ti is not None and 1850 <= yr_ti <= 2004:
            year = yr_ti
        else:
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=155) or f"Nationaal Archief #{pid}"
        raw_dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
        year_label = raw_dt_clean if (yr_dt == year and raw_dt_clean and len(raw_dt_clean) <= 20) else str(year)

        art = clean_str(r.get("art"), max_len=55)
        lic = clean_str(r.get("lic"), max_len=35) or "CC0 1.0"
        notes_parts = ["Netherlands & Europe"]
        if art and art.lower() not in ("unknown", "unknown author", "anonymous", "nationaal archief", "fotograaf onbekend / anefo"):
            notes_parts.append(art)
        notes_parts.append(f"Nationaal Archief (Netherlands) · {lic}")
        notes = clean_str(" · ".join(notes_parts), max_len=175)

        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "nationaalarchief",
        "title": "Nationaal Archief (Netherlands) — Historic Press & Documentary Archive (1860s–2004)",
        "shortTitle": "Nationaal Archief (Netherlands)",
        "badge": "NLNA",
        "city": "Amsterdam, Rotterdam, The Hague, Europe, Indonesia & Suriname",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_Nationaal_Archief",
        "publisher": "Nationaal Archief — National Archives of the Netherlands (via Wikimedia Commons)",
        "rights": (
            "Geolocated historical documentary, press (Anefo / Spaarnestad), street, and architectural photographs "
            "(1860s–2004) from the National Archives of the Netherlands (Nationaal Archief), released openly under "
            "CC0 1.0 / CC BY-SA 3.0 nl / Public Domain via Wikimedia Commons."
        ),
        "center": [52.15, 5.25],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 81. Loudoun County, Virginia (LOGIS) — Historic Aerial Photography (1937–2004)
# ---------------------------------------------------------------------------
_USDA_DATE_RE = re.compile(r"_(19[789]\d)(\d{2})(\d{2})_")
LOUDOUN_VA_BASE = "https://logis.loudoun.gov/image/rest/services/Aerial"
LOUDOUN_VA_SERVICES = [
    ("y1937", 1937, "B_W_1937", "1937 USDA B&W Historic Aerial"),
    ("y1979", 1979, "COLOR_1979", "1979 True-Color Aerial Survey"),
    ("y1986", 1986, "COLOR_1986", "1986 True-Color Aerial Survey"),
    ("y1988", 1988, "COLOR_1988", "1988 True-Color Aerial Survey"),
    ("y1990", 1990, "COLOR_1990", "1990 True-Color Aerial Survey"),
    ("y1995", 1995, "B_W_1995", "1995 County B&W Orthophoto"),
    ("y2000", 2000, "B_W_2000", "2000 County B&W Orthophoto"),
    ("y2004", 2004, "B_W_2004", "2004 County B&W Orthophoto"),
]


def _query_arcgis_imageserver_oid(
    srv: str,
    label: str,
    out_fields: str = "OBJECTID,Name,Category",
    page_size: int = 1000,
    min_fill_ratio: float = 0.0,
) -> list[dict]:
    """Fetch an ArcGIS ImageServer raster catalog cleanly using returnIdsOnly + concurrent OID ranges."""
    def _fetch_json(url: str) -> dict:
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if "error" in data:
                    raise RuntimeError(str(data["error"]))
                return data
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (2**attempt))
        raise RuntimeError(f"{label} query failed ({url[:120]}): {last_err}")

    def _parse_batch(features: list) -> list[dict]:
        out = []
        for f in features:
            a = f.get("attributes") or {}
            oid = a.get("OBJECTID")
            if oid is None:
                oid = a.get("objectid")
            if oid is None:
                continue
            rings = (f.get("geometry") or {}).get("rings") or []
            if not rings:
                continue
            parsed = _ring_centroid_and_bbox(rings)
            if not parsed:
                continue
            lat, lng, bbox = parsed
            if min_fill_ratio > 0.0:
                ring0 = rings[0]
                if len(ring0) >= 3:
                    area2 = 0.0
                    for idx in range(len(ring0)):
                        x1, y1 = float(ring0[idx][0]), float(ring0[idx][1])
                        x2, y2 = float(ring0[(idx + 1) % len(ring0)][0]), float(ring0[(idx + 1) % len(ring0)][1])
                        area2 += x1 * y2 - x2 * y1
                    poly_area = abs(area2) * 0.5
                    parts = [float(v) for v in bbox.split(",")]
                    bbox_area = max((parts[2] - parts[0]) * (parts[3] - parts[1]), 1e-12)
                    if (poly_area / bbox_area) < min_fill_ratio:
                        continue
            nm_val = a.get("Name") if a.get("Name") is not None else a.get("name")
            rec = {
                "id": int(oid),
                "nm": clean_str(nm_val, max_len=48),
                "lat": lat,
                "lng": lng,
                "bb": bbox,
            }
            grp_val = a.get("GroupName") if a.get("GroupName") is not None else a.get("groupname")
            if grp_val:
                rec["g"] = clean_str(grp_val, max_len=24)
            out.append(rec)
        return out

    id_url = f"{srv}/query?{urllib.parse.urlencode({'where': 'Category=1', 'returnIdsOnly': 'true', 'f': 'json'})}"
    id_data = _fetch_json(id_url)
    oid_field = id_data.get("objectIdFieldName") or "OBJECTID"
    eff_out_fields = out_fields.lower() if oid_field.islower() else out_fields
    oids = sorted(int(x) for x in (id_data.get("objectIds") or []))
    if not oids:
        return []
    print(f"    [{label}] catalog has {len(oids):,} Category=1 rasters; fetching in {page_size}-row batches...", flush=True)

    chunks = [(oids[i], oids[min(i + page_size - 1, len(oids) - 1)]) for i in range(0, len(oids), page_size)]

    def _fetch_range(bounds: tuple[int, int]) -> list[dict]:
        lo, hi = bounds
        qparams = {
            "where": f"Category=1 AND {oid_field}>={lo} AND {oid_field}<={hi}",
            "outFields": eff_out_fields,
            "orderByFields": f"{oid_field} ASC",
            "resultRecordCount": str(page_size),
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        }
        data = _fetch_json(f"{srv}/query?{urllib.parse.urlencode(qparams)}")
        return _parse_batch(data.get("features") or [])

    rows = []
    done = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        for batch in pool.map(_fetch_range, chunks):
            rows.extend(batch)
            done += 1
            if done % 5 == 0 or done == len(chunks):
                print(f"    [{label}] fetched {len(rows):,} frames ({done}/{len(chunks)} batches)...", flush=True)
    rows.sort(key=lambda r: r["id"])
    return rows


def build_loudounaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[81/90] Building Loudoun County, Virginia (LOGIS) — Historic Aerial Photography (1937–2004)...", flush=True)
    cache_file = (raw_cache / "loudounaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, svc, label in LOUDOUN_VA_SERVICES:
            srv = f"{LOUDOUN_VA_BASE}/{svc}/ImageServer"
            sub = _query_arcgis_imageserver_oid(srv, f"Loudoun VA {yr}", out_fields="OBJECTID,Name,Category", page_size=500)
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["lbl"] = label
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        yr = int(r["yr"])
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        raw_nm = str(r.get("nm") or "").strip()
        if raw_nm.startswith("Ov_"):
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (38.80 <= lat <= 39.38 and -77.98 <= lng <= -77.30):
            continue
        nm = raw_nm or f"Frame {oid}"
        lbl = r.get("lbl") or f"{yr} Aerial"
        title = clean_str(f"Loudoun County VA {yr} Aerial — {nm}", max_len=130)
        notes = f"Loudoun County & Northern Virginia, USA · {lbl} · Loudoun County LOGIS (Open County Data)"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, rk, None])

    url_rules = {}
    for rkey, _, svc, _ in LOUDOUN_VA_SERVICES:
        srv = f"{LOUDOUN_VA_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://www.loudoun.gov/gis",
        }
    url_rules["default"] = url_rules["y1937"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "loudounaerials",
        "title": "Loudoun County, Virginia (LOGIS) — Historic Aerial Photography (1937–2004)",
        "shortTitle": "Loudoun County VA Aerials (1937–2004)",
        "badge": "LDN",
        "city": "Leesburg, Dulles, Sterling, Ashburn, Purcellville & Potomac River, VA",
        "sourceUrl": "https://www.loudoun.gov/gis",
        "publisher": "Loudoun County Office of Mapping & Geographic Information (LOGIS)",
        "rights": (
            "Eight landmark historical B&W and true-color aerial surveys (1937, 1979, 1986, 1988, 1990, 1995, 2000, "
            "and 2004) documenting Loudoun County and the Washington D.C. / Dulles corridor, published openly by "
            "Loudoun County LOGIS."
        ),
        "center": [39.09, -77.64],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 81b. Arkansas GIS Office — Statewide Historic Aerial Photography (1980–2001)
# ---------------------------------------------------------------------------
AR_GIS_BASE = "https://gis.arkansas.gov/arcgis/rest/services/ImageServices"
AR_GIS_SERVICES = [
    ("y1980", 1983, "IMAGERY_NHAP_1980_1986", "1980–1986 USDA NHAP Color-IR Aerial"),
    ("y1994", 1994, "IMAGERY_1M_1994", "1994 Statewide 1m B&W Orthophoto"),
    ("y2001", 2001, "IMAGERY_1M_2001", "2001 Statewide 1m Orthophoto"),
]


def _arkansas_region_name(lat: float, lng: float) -> str:
    if lat >= 35.4 and lng <= -92.3:
        return "Ozark Plateau & Northwest Arkansas"
    if lat >= 35.4:
        return "Northeast Arkansas & Crowley's Ridge"
    if lng <= -92.6:
        return "Ouachita Mountains & Western Arkansas"
    if lng >= -91.6:
        return "Arkansas Delta & Mississippi Valley"
    if lat <= 33.8:
        return "South Arkansas Timberlands"
    return "Central Arkansas & Little Rock"


def build_arkansasaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[90/90] Building Arkansas GIS Office — Statewide Historic Aerial Photography (1980–2001)...", flush=True)
    cache_file = (raw_cache / "arkansasaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, svc, label in AR_GIS_SERVICES:
            srv = f"{AR_GIS_BASE}/{svc}/ImageServer"
            sub = _query_arcgis_imageserver_oid(srv, f"Arkansas {yr}", out_fields="OBJECTID,Name,Category", page_size=500)
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["lbl"] = label
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        yr = int(r["yr"])
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        raw_nm = str(r.get("nm") or "").strip()
        if raw_nm.startswith("Ov_"):
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (32.95 <= lat <= 36.58 and -94.70 <= lng <= -89.60):
            continue
        # Parse exact year from NHAP_ABBOTT_1980 when present
        m_y = re.search(r"\b(19[789]\d|200[0-4])\b", raw_nm)
        if rk == "y1980" and m_y:
            yr_use = int(m_y.group(1))
            dt_lbl = str(yr_use)
        elif rk == "y1980":
            yr_use = 1983
            dt_lbl = "1980–1986"
        else:
            yr_use = yr
            dt_lbl = str(yr_use)
        quad = re.sub(r"^NHAP_", "", raw_nm, flags=re.I)
        quad = re.sub(r"_(?:19\d\d|200\d)$", "", quad).replace("_", " ").strip().title() or f"Quad {oid}"
        region = _arkansas_region_name(lat, lng)
        lbl = r.get("lbl") or f"{yr_use} Aerial"
        title = clean_str(f"{region} {dt_lbl} Aerial — {quad}", max_len=130)
        notes = f"{region}, Arkansas, USA · {lbl} · Arkansas GIS Office (Open State Data)"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, dt_lbl, yr_use, notes, 1200, 1200, img_key, rk, None])

    url_rules = {}
    for rkey, _, svc, _ in AR_GIS_SERVICES:
        srv = f"{AR_GIS_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://gis.arkansas.gov/",
        }
    url_rules["default"] = url_rules["y1994"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "arkansasaerials",
        "title": "Arkansas GIS Office — Statewide Historic Aerial Photography (1980–2001)",
        "shortTitle": "Arkansas Historic Aerials (1980–2001)",
        "badge": "AR",
        "city": "Little Rock, Fayetteville, Ozarks, Hot Springs, Arkansas Delta & Statewide AR",
        "sourceUrl": "https://gis.arkansas.gov/",
        "publisher": "Arkansas GIS Office — Arkansas Spatial Data Infrastructure (ASDI)",
        "rights": (
            "Statewide historical aerial quadrangle photography spanning the 1980–1986 USDA NHAP color-infrared "
            "survey and the 1994 & 2001 1-meter statewide orthophoto surveys across all 75 counties of Arkansas, "
            "published openly by the Arkansas GIS Office."
        ),
        "center": [34.75, -92.30],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 82. USDA FPAC / NRCS — Alaska High Altitude Photography (AHAP, 1977–1986)
# ---------------------------------------------------------------------------
USDA_AHAP_SRV = "https://apps.geo.fpac.usda.gov/nrcs-imagery/rest/services/ortho_imagery/ahap_1978_to_1986_150cm/ImageServer"


def _alaska_region_name(lat: float, lng: float) -> str:
    if lng > -141.0:
        return "Southeast Alaska"
    if lat >= 67.5:
        return "Arctic Alaska & North Slope"
    if lat >= 63.0 and lng >= -154.0:
        return "Interior Alaska"
    if lng < -156.0 and lat < 60.5:
        return "Southwest Alaska & Aleutians"
    if lng < -156.0:
        return "Western Alaska"
    return "Southcentral Alaska"


def build_alaskaahap(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[82/89] Building USDA NRCS — Alaska High Altitude Photography (AHAP, 1977–1986)...", flush=True)
    cache_file = (raw_cache / "alaskaahap_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = _query_arcgis_imageserver_oid(USDA_AHAP_SRV, "USDA AHAP Alaska", out_fields="OBJECTID,Name,Category", page_size=1000)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        pid = str(r["id"])
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (51.0 <= lat <= 71.6 and (-179.99 <= lng <= -129.5 or 172.0 <= lng <= 179.99)):
            continue
        nm = str(r.get("nm") or pid)
        quad = nm.split("_")[0] if "_" in nm else nm
        m_dt = _USDA_DATE_RE.search(nm)
        if m_dt:
            yr = int(m_dt.group(1))
            if not (1977 <= yr <= 1988):
                yr = 1981
                date_lbl = "1977–1986"
            else:
                date_lbl = f"{yr}-{m_dt.group(2)}-{m_dt.group(3)}"
        else:
            yr = 1981
            date_lbl = "1977–1986"
        region = _alaska_region_name(lat, lng)
        title = clean_str(f"{region} {yr} AHAP Color-Infrared Aerial — {quad}", max_len=125)
        notes = f"{region}, Alaska, USA · USDA AHAP 150cm Color-IR · USDA-NRCS / USGS (Public Domain)"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, date_lbl, yr, notes, 1200, 1200, r["bb"], None, None])

    lock_rule = "%7B%22mosaicMethod%22%3A%22esriMosaicLockRaster%22%2C%22lockRasterIds%22%3A%5B{id}%5D%7D"
    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "alaskaahap",
        "title": "USDA NRCS — Alaska High Altitude Photography (AHAP, 1977–1986)",
        "shortTitle": "Alaska AHAP Aerials (1977–86)",
        "badge": "AK",
        "city": "Anchorage, Fairbanks, Juneau, Denali, Kodiak & Statewide Alaska",
        "sourceUrl": "https://apps.geo.fpac.usda.gov/nrcs-imagery/rest/services/ortho_imagery/ahap_1978_to_1986_150cm/ImageServer",
        "publisher": "USDA Natural Resources Conservation Service (NGCE) & USGS",
        "rights": (
            "Statewide Alaska High Altitude Photography (AHAP) color-infrared historic aerial frames (1977–1986) "
            "covering glaciers, coastlines, rivers, tundra, and settlements across Alaska, published openly in the "
            "U.S. Federal Public Domain by USDA FPAC / NRCS & USGS."
        ),
        "center": [64.2, -150.0],
        "zoom": 4,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{USDA_AHAP_SRV}/exportImage?bbox={{v}}&bboxSR=4326&imageSR=4326&size=360,360&format=jpg&mosaicRule={lock_rule}&f=image",
                "preview": f"{USDA_AHAP_SRV}/exportImage?bbox={{v}}&bboxSR=4326&imageSR=4326&size=800,800&format=jpg&mosaicRule={lock_rule}&f=image",
                "full": f"{USDA_AHAP_SRV}/exportImage?bbox={{v}}&bboxSR=4326&imageSR=4326&size=1200,1200&format=jpg&mosaicRule={lock_rule}&f=image",
                "page": "https://www.nrcs.usda.gov/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 83. Connecticut ECO / UConn MAGIC — Statewide Historic Aerials (1934–2004)
# ---------------------------------------------------------------------------
CT_ECO_BASE = "https://cteco.uconn.edu/ctraster/rest/services/images"
CT_ECO_SERVICES = [
    ("y1934", 1934, "Historic_1934", "1934 Fairchild Aerial Survey"),
    ("y1990", 1990, "Ortho_1990", "1990 Statewide B&W Orthophoto"),
    ("y2004", 2004, "Ortho_2004", "2004 Statewide B&W Orthophoto"),
]


def _ct_region_name(lat: float, lng: float) -> str:
    if lng < -73.08 and lat < 41.48:
        return "Fairfield County"
    if lng < -73.00 and lat >= 41.48:
        return "Litchfield Hills"
    if lng < -72.42 and lat < 41.52:
        return "New Haven & South Central CT"
    if lng < -72.38:
        return "Hartford & Capitol Region"
    if lat < 41.58:
        return "New London & Southeastern CT"
    return "Eastern Connecticut"


def build_connecticutaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[83/89] Building Connecticut ECO / UConn MAGIC — Statewide Historic Aerials (1934–2004)...", flush=True)
    cache_file = (raw_cache / "connecticutaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, svc, label in CT_ECO_SERVICES:
            srv = f"{CT_ECO_BASE}/{svc}/ImageServer"
            sub = _query_arcgis_imageserver_oid(srv, f"CT {yr}", out_fields="OBJECTID,Name,Category", page_size=500)
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["lbl"] = label
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        yr = int(r["yr"])
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        raw_nm = str(r.get("nm") or "").strip()
        # Exclude ArcGIS mosaic overview pyramid tiles (Ov_...) mislabeled Category=1 in Historic_1934
        if raw_nm.startswith("Ov_"):
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (40.95 <= lat <= 42.10 and -73.78 <= lng <= -71.75):
            continue
        region = _ct_region_name(lat, lng)
        nm = raw_nm or f"Frame {oid}"
        lbl = r.get("lbl") or f"{yr} Aerial"
        title = clean_str(f"{region} {yr} Aerial — {nm}", max_len=130)
        notes = f"{region}, Connecticut, USA · {lbl} · UConn MAGIC / CT ECO (Open State Data)"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, rk, None])

    url_rules = {}
    for rkey, _, svc, _ in CT_ECO_SERVICES:
        srv = f"{CT_ECO_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://cteco.uconn.edu/",
        }
    url_rules["default"] = url_rules["y1934"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "connecticutaerials",
        "title": "Connecticut ECO / UConn MAGIC — Statewide Historic Aerials (1934–2004)",
        "shortTitle": "Connecticut Aerials (1934–2004)",
        "badge": "CT",
        "city": "Hartford, New Haven, Bridgeport, Stamford, New London & Statewide CT",
        "sourceUrl": "https://cteco.uconn.edu/",
        "publisher": "Connecticut Environmental Conditions Online (CT ECO) & UConn MAGIC / CT State Library",
        "rights": (
            "Statewide historical aerial photography of Connecticut spanning the landmark 1934 Fairchild Aerial "
            "Survey alongside 1990 and 2004 statewide B&W orthophoto surveys, published openly by CT ECO, "
            "Connecticut State Library, and UConn MAGIC."
        ),
        "center": [41.60, -72.70],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 84. Oregon Explorer (OSU / Oregon GEO) — Statewide Historic Aerials (1995–2000)
# ---------------------------------------------------------------------------
OR_EXP_BASE = "https://imagery.oregonexplorer.info/arcgis/rest/services"
OR_EXP_SERVICES = [
    ("y1995", 1995, "NAIP_1995/NAIP_1995_WM", "1995 Statewide B&W Orthophoto Quad"),
    ("y2000", 2000, "NAIP_2000/NAIP_2000_WM", "2000 Statewide Orthophoto Quad"),
]


def _oregon_region_name(lat: float, lng: float) -> str:
    if lng < -123.55:
        return "Oregon Coast"
    if lng < -121.8 and lat >= 43.7:
        return "Willamette Valley & Portland Metro"
    if lng < -121.5 and lat < 43.7:
        return "Southern Oregon & Cascades"
    if lng < -119.5 and lat >= 44.8:
        return "Columbia Gorge & North Central OR"
    if lng < -119.5:
        return "Central Oregon"
    return "Eastern Oregon"


def build_oregonaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[84/89] Building Oregon Explorer — Statewide Historic Aerials (1995–2000)...", flush=True)
    cache_file = (raw_cache / "oregonaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, svc, label in OR_EXP_SERVICES:
            srv = f"{OR_EXP_BASE}/{svc}/ImageServer"
            sub = _query_arcgis_imageserver_oid(srv, f"Oregon {yr}", out_fields="OBJECTID,Name,Category", page_size=500)
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["lbl"] = label
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        yr = int(r["yr"])
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (41.85 <= lat <= 46.35 and -124.75 <= lng <= -116.40):
            continue
        region = _oregon_region_name(lat, lng)
        nm = r.get("nm") or f"Quad {oid}"
        lbl = r.get("lbl") or f"{yr} Aerial"
        title = clean_str(f"{region} {yr} Aerial — Quad {nm}", max_len=130)
        notes = f"{region}, Oregon, USA · {lbl} · Oregon Explorer / OSU Libraries (Open State Data)"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, rk, None])

    url_rules = {}
    for rkey, _, svc, _ in OR_EXP_SERVICES:
        srv = f"{OR_EXP_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://oregonexplorer.info/",
        }
    url_rules["default"] = url_rules["y1995"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "oregonaerials",
        "title": "Oregon Explorer (OSU / Oregon GEO) — Statewide Historic Aerials (1995–2000)",
        "shortTitle": "Oregon Historic Aerials (1995–2000)",
        "badge": "OR",
        "city": "Portland, Eugene, Salem, Bend, Oregon Coast & Statewide Oregon",
        "sourceUrl": "https://oregonexplorer.info/",
        "publisher": "Oregon State University Libraries & Oregon Geospatial Enterprise Office (Oregon Explorer)",
        "rights": (
            "Statewide 1995 and 2000 historic orthophoto quadrangle frames covering all of Oregon, published openly "
            "via the Oregon Explorer Imagery Service by OSU Libraries and the Oregon Geospatial Enterprise Office."
        ),
        "center": [44.0, -120.55],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 85. Dakota County, Minnesota — Historic Aerial Photography (1927–1974)
# ---------------------------------------------------------------------------
DAKOTA_MN_BASE = "https://gisimg.co.dakota.mn.us/arcgis/rest/services/AerialPhotography"
DAKOTA_MN_SERVICES = [
    ("y1927", 1927, "1927AirPhotoLeafOn", "1927 Twin Cities / Dakota County Survey"),
    ("y1937", 1937, "1937AirPhotoLeafOn", "1937 USDA AAA Historic Aerial"),
    ("y1951", 1951, "1951AirPhotoLeafOn", "1951 Historic Leaf-On Aerial"),
    ("y1957", 1957, "1957AirPhotoLeafOn", "1957 Historic Leaf-On Aerial"),
    ("y1964", 1964, "1964AirPhotoLeafOn", "1964 Historic Leaf-On Aerial"),
    ("y1970", 1970, "1970AirPhotoLeafOn", "1970 Historic Leaf-On Aerial"),
    ("y1974", 1974, "1974AirPhotoLeafOn", "1974 Historic Leaf-On Aerial"),
]


def build_dakotamnaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[85/89] Building Dakota County, Minnesota — Historic Aerial Photography (1927–1974)...", flush=True)
    cache_file = (raw_cache / "dakotamnaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, svc, label in DAKOTA_MN_SERVICES:
            srv = f"{DAKOTA_MN_BASE}/{svc}/ImageServer"
            sub = _query_arcgis_imageserver_oid(srv, f"Dakota MN {yr}", out_fields="OBJECTID,Name,Category", page_size=500)
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["lbl"] = label
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        yr = int(r["yr"])
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (44.40 <= lat <= 45.05 and -93.45 <= lng <= -92.60):
            continue
        raw_nm = str(r.get("nm") or "").strip()
        if not raw_nm or raw_nm.lower().startswith("rectify"):
            nm = f"Frame {oid}"
        else:
            nm = re.sub(r"^(?:19\d\d)\s+", "", raw_nm).strip() or raw_nm
        lbl = r.get("lbl") or f"{yr} Aerial"
        title = clean_str(f"Dakota County & St. Paul Metro {yr} Aerial — {nm}", max_len=130)
        notes = f"Dakota County, Minnesota, USA · {lbl} · Dakota County GIS (Open County Data)"
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, title, str(yr), yr, notes, 1200, 1200, img_key, rk, None])

    url_rules = {}
    for rkey, _, svc, _ in DAKOTA_MN_SERVICES:
        srv = f"{DAKOTA_MN_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": "https://www.co.dakota.mn.us/",
        }
    url_rules["default"] = url_rules["y1937"]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "dakotamnaerials",
        "title": "Dakota County, Minnesota — Historic Aerial Photography (1927–1974)",
        "shortTitle": "Dakota County MN Aerials (1927–74)",
        "badge": "DKMN",
        "city": "St. Paul Riverfront, Hastings, Mendota, Eagan, Farmington & Lakeville, MN",
        "sourceUrl": "https://www.co.dakota.mn.us/",
        "publisher": "Dakota County GIS, Minnesota (Open County Data)",
        "rights": (
            "Seven decades of individual georectified historical aerial survey negatives (1927, 1937, 1951, 1957, "
            "1964, 1970, and 1974) covering Dakota County and the Mississippi River / Twin Cities south metro, "
            "published openly by Dakota County GIS."
        ),
        "center": [44.71, -93.07],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 86. State Archives of Florida — Florida Photographic Collection (1860–2004)
# ---------------------------------------------------------------------------
_FL_NONPHOTO_RE = re.compile(
    r"\b(?:advertisement|poster|map|drawing|cartoon|sheet music|illustration|lithograph|engraving|woodcut|etching|brochure|pamphlet|flyer|letterhead|envelope|stamp|logo|menu|sketch|painting|watercolor|blueprint|plan of|receipt|receipts|newspaper ad|ad offering|bill of sale|broadside|manuscript|postcard back|verso|selling a freedman|purchase of a slave|sale of slaves|slave purchase)\b",
    re.I,
)
_FL_TITLE_FIELD_RE = re.compile(
    r"Title\s*:\s*(.+?)(?:\s+Personal\s+[Aa]uthor\s*:|\s+Date(?:/place|\s+of\s+image|\s*:|\s+\d{3,4})|\s+Publication\s+info|\s+Physical\s+descrip|\s+General\s+note|\s+Series|\s+Repository|\s+\[graphic\]|$)",
    re.I,
)
_FL_DATE_FIELD_RE = re.compile(
    r"Date(?:/place\s+captured|\s+of\s+image)?\s*:\s*([^;\n]{3,65}?)(?:\s+Physical\s+descrip|\s+General\s+note|\s+Series|\s+Repository|\s+Credit|\s+Personal\s+[Aa]uthor|$)",
    re.I,
)


def build_floridamemory(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[86/90] Building State Archives of Florida — Florida Photographic Collection (1860–2004)...", flush=True)
    cache_file = (raw_cache / "floridamemory_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"Images from the Florida Photographic Collection" nearcoord:20000km,28.0,-82.0',
            "Florida Photographic Collection",
            max_results=3000,
            use_thumb=False,
            desc_max_len=700,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = re.sub(r"\s*\(\d{8,12}\)\s*$", "", raw_t).strip(" -,;:")
        desc = str(r.get("desc") or "")
        cats = str(r.get("cats") or "")
        if not raw_t or _FL_NONPHOTO_RE.search(raw_t) or _FL_NONPHOTO_RE.search(cats):
            continue
        if re.search(r"Physical\s+descrip[^:]*:\s*(?:\d+\s+)?(?:drawing|engraving|lithograph|broadside|woodcut|etching|map|manuscript)", desc, re.I):
            continue

        # Prefer explicit archival Date: field in Florida Memory description before DateTimeOriginal
        year = None
        year_label = None
        m_df = _FL_DATE_FIELD_RE.search(desc)
        if m_df:
            df_val = re.sub(r"^Photographed\s+(?:in|on|at)\s+", "", m_df.group(1).strip(), flags=re.I)
            df_val = clean_str(df_val.strip(" .,;:-"), max_len=36)
            yrs_found = [int(y) for y in re.findall(r"\b(18\d\d|19\d\d|200[0-4])\b", df_val) if 1850 <= int(y) <= 2004]
            if yrs_found:
                year = yrs_found[0]
                if len(yrs_found) >= 2 and yrs_found[-1] > yrs_found[0]:
                    year_label = f"{yrs_found[0]}–{yrs_found[-1]}"
                else:
                    year_label = df_val if (len(df_val) <= 22 and not re.search(r"Florida", df_val, re.I)) else str(year)
        if year is None:
            raw_dt = (r.get("dt") or "").strip()
            # Ignore Flickr batch upload timestamps >= 2005
            if not re.search(r"\b20(?:0[5-9]|[12]\d)-\d\d-\d\d", raw_dt):
                yr_dt = extract_year(raw_dt)
                if yr_dt is not None and 1850 <= yr_dt <= 2004:
                    year = yr_dt
                    dt_clean = re.sub(r"^(?:Taken\s+(?:on|in)\s+)", "", raw_dt, flags=re.I)
                    dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", dt_clean).strip()
                    year_label = dt_clean if (dt_clean and len(dt_clean) <= 20) else str(year)
        if year is None:
            yr_ti = extract_year_from_title(raw_t)
            if yr_ti is not None and 1850 <= yr_ti <= 2004:
                year = yr_ti
                year_label = str(yr_ti)
        if year is None:
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=150)
        m_tf = _FL_TITLE_FIELD_RE.search(desc)
        if m_tf:
            t_cand = m_tf.group(1).strip()
            if t_cand.startswith("[") and t_cand.endswith("]"):
                t_cand = t_cand[1:-1].strip()
            t_cand = re.sub(r"\s*\[graphic\]\s*$", "", t_cand, flags=re.I).strip(" []")
            t_cand = clean_str(t_cand, max_len=150)
            if t_cand and len(t_cand) >= 8:
                if _FL_NONPHOTO_RE.search(t_cand):
                    continue
                title = t_cand

        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain"
        notes = clean_str(f"Florida, USA · State Archives of Florida (Florida Memory) · {lic}", max_len=175)
        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, year_label or str(year), year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "floridamemory",
        "title": "State Archives of Florida — Florida Photographic Collection (1860–2004)",
        "shortTitle": "Florida Memory Archives",
        "badge": "FLM",
        "city": "St. Augustine, Miami, Tampa, Jacksonville, Daytona Beach, Key West & Tallahassee",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_the_Florida_Photographic_Collection",
        "publisher": "State Library and Archives of Florida — Florida Memory (via Wikimedia Commons)",
        "rights": (
            "Geolocated historical documentary, coastal, agricultural, civic, and street photographs of Florida "
            "(1860–2004) from the State Archives of Florida (Florida Memory), in the Public Domain via Wikimedia Commons."
        ),
        "center": [28.2, -82.0],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 87. Australian National Maritime Museum — Historic Harbour & Maritime Archive (1865–1955)
# ---------------------------------------------------------------------------
_ANMM_NONPHOTO_RE = re.compile(
    r"\b(?:painting|watercolour|watercolor|drawing|lithograph|engraving|poster|menu|ticket|medal|badge|brochure|pamphlet|document|letter|certificate|map|chart|plan of|postcard back|illustration|sketch|model of)\b",
    re.I,
)
_ANMM_TITLE_YEAR_RE = re.compile(
    r"(?:(?:c\.?|ca\.?|circa)\s*)?\b(18[5-9]\d|19[0-9]\d)(?:\s*[-–/]\s*(18[5-9]\d|19[0-9]\d|\d{2}))?\b",
    re.I,
)
_ANMM_BIO_YEAR_RE = re.compile(
    r"(?:Sam(?:uel)?\s+(?:J\.?\s+)?Hood|William\s+Hall|Allan\s+C\.?\s+Green|founded\s+in|formed\s+in|built\s+in|launched\s+in|established\s+in)[^.;]{0,28}\b(?:18|19)\d\d(?:\s*[-–]\s*(?:18|19)\d\d)?",
    re.I,
)
_ANMM_DESC_DATE_RE = re.compile(
    r"\b(?:photographed|taken|captured|dated|circa|c\.|during\s+its|regatta\s+on|held\s+on|visit\s+in|in\s+Sydney\s+Harbour\s+in)\b[^.]{0,36}?\b(18[5-9]\d|19[0-9]\d)\b",
    re.I,
)


def build_anmmaustralia(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[87/90] Building Australian National Maritime Museum — Historic Harbour & Maritime Archive (1865–1955)...", flush=True)
    cache_file = (raw_cache / "anmmaustralia_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"Images from the Australian National Maritime Museum" nearcoord:20000km,-33.86,151.21',
            "Australian National Maritime Museum",
            max_results=2500,
            use_thumb=False,
            desc_max_len=500,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = re.sub(r"\s*\(\d{8,12}\)\s*$", "", raw_t).strip(" -,;:")
        desc = str(r.get("desc") or "")
        cats = str(r.get("cats") or "")
        if not raw_t or _ANMM_NONPHOTO_RE.search(raw_t) or _ANMM_NONPHOTO_RE.search(cats):
            continue

        raw_dt = re.sub(r"\s*date\s+QS:.*$", "", (r.get("dt") or "").strip(), flags=re.I).strip()
        # Reject 2000+ flatbed scanner EXIF timestamps (YYYY-MM-DD HH:MM:SS) in favor of archival title/desc dates
        is_scanner_ts = bool(re.search(r"\b20\d\d-\d\d-\d\d\s+\d\d:\d\d", raw_dt))
        yr_dt = None if is_scanner_ts else (extract_year(raw_dt) if raw_dt else None)
        year = None
        year_label = None
        if yr_dt is not None and 1850 <= yr_dt <= 1999:
            year = yr_dt
            dt_clean = re.sub(r"^(?:Taken\s+(?:on|in)\s+)", "", raw_dt, flags=re.I)
            dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", dt_clean).strip()
            year_label = dt_clean if (dt_clean and len(dt_clean) <= 22) else str(year)
        else:
            m_ty = _ANMM_TITLE_YEAR_RE.search(raw_t)
            if m_ty:
                y1 = int(m_ty.group(1))
                y2_s = m_ty.group(2)
                if y2_s:
                    y2 = int(y2_s) if len(y2_s) == 4 else (y1 // 100) * 100 + int(y2_s)
                    if 1850 <= y1 <= 1999 and y1 <= y2 <= 1999:
                        year = y1
                        year_label = f"{y1}–{y2}"
                elif 1850 <= y1 <= 1999:
                    year = y1
                    year_label = f"c. {y1}" if re.match(r"^(?:c|ca|circa)\b", m_ty.group(0), re.I) else str(y1)
            if year is None:
                # Strip photographer life dates (e.g. Sam Hood 1872-1953) & vessel/club founding years
                clean_desc = _ANMM_BIO_YEAR_RE.sub("", desc.split("ID number")[0])
                m_dd = _ANMM_DESC_DATE_RE.search(clean_desc)
                if m_dd:
                    yd = int(m_dd.group(1))
                    if 1850 <= yd <= 1999:
                        year = yd
                        year_label = str(yd)
        if year is None:
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=150) or f"ANMM Photograph #{pid}"
        lic = clean_str(r.get("lic"), max_len=35) or "No known copyright restrictions"
        notes = clean_str(f"Australia & Sydney Harbour · Australian National Maritime Museum · {lic}", max_len=175)
        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "anmmaustralia",
        "title": "Australian National Maritime Museum — Historic Harbour & Maritime Archive (1865–1955)",
        "shortTitle": "Australian Maritime Museum",
        "badge": "ANMM",
        "city": "Sydney Harbour, Port Jackson, New South Wales & Australian Ports",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_the_Australian_National_Maritime_Museum",
        "publisher": "Australian National Maritime Museum (via Flickr Commons & Wikimedia Commons)",
        "rights": (
            "Geolocated historic glass-plate and film photographs (1865–1955) of Sydney Harbour, vessels, wharves, "
            "regattas, and waterfront streets from the Australian National Maritime Museum, released with no known "
            "copyright restrictions / Public Domain via Wikimedia Commons."
        ),
        "center": [-33.855, 151.215],
        "zoom": 12,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 88. Bulgarian Archives State Agency (BASA) — Historic Balkans Photography (1880–1974)
# ---------------------------------------------------------------------------
_BASA_PREFIX_RE = re.compile(r"^BASA-[\w\-]+?-(?=[A-Za-z\u0400-\u04FF])", re.I)
_BASA_NONPHOTO_RE = re.compile(
    r"(?:map|карта|document|документ|letter|писмо|бюджет|ведомост|печат|отговор|протокол|списък|беседа|устав|удостоверение|заповед|доклад|решение|молба|телеграма|декларация|manuscript|charter|seal|coat of arms|герб|painting|drawing|sketch|poster|stamp|diagram|blueprint|\bback\b|back\.|verso|гръб|conférence|\bp\.\d|стр\.|извлечение|рапорт|свидетелство|разписка|квитанция|приказ|окружно|сметка|книга|вестник|newspaper)",
    re.I,
)


def build_bulgariaarchives(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[88/89] Building Bulgarian Archives State Agency (BASA) — Historic Balkans Photography (1880–1974)...", flush=True)
    cache_file = (raw_cache / "bulgariaarchives_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"Images from the Bulgarian Archives State Agency" nearcoord:20000km,42.7,25.5',
            "Bulgarian Archives State Agency",
            max_results=1000,
            use_thumb=False,
            desc_max_len=500,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        desc = str(r.get("desc") or "").strip()
        cats = str(r.get("cats") or "")
        if _BASA_NONPHOTO_RE.search(raw_t) or _BASA_NONPHOTO_RE.search(desc) or _BASA_NONPHOTO_RE.search(cats):
            continue
        clean_t = _BASA_PREFIX_RE.sub("", raw_t).strip(" -,;:")
        # Skip pure numeric archival folio scans (e.g., BASA-246K-1-78.54) which are text documents/correspondence
        if not clean_t or clean_t.upper().startswith("BASA-"):
            continue
        # Enrich generic city-only filenames (e.g., "Sofia, Bulgaria") with specific landmark description when cleaner
        if clean_t.lower() in ("sofia, bulgaria", "bulgaria", "plovdiv, bulgaria", "varna, bulgaria") and desc:
            d_clean = clean_str(re.sub(r"\s+([,.;])", r"\1", desc).rstrip(" ."), max_len=145)
            if d_clean and len(d_clean) > len(clean_t) + 3:
                clean_t = d_clean

        raw_dt = re.sub(r"\s*date\s+QS:.*$", "", (r.get("dt") or "").strip(), flags=re.I).strip()
        yr_dt = extract_year(raw_dt) if raw_dt else None
        yr_ti = extract_year_from_title(clean_t)
        if yr_dt is not None and 1850 <= yr_dt <= 2004:
            year = yr_dt
            dt_clean = raw_dt.capitalize() if raw_dt.lower().startswith("before ") else re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
            year_label = dt_clean if (dt_clean and len(dt_clean) <= 22) else str(year)
        elif yr_ti is not None and 1850 <= yr_ti <= 2004:
            year = yr_ti
            year_label = str(yr_ti)
        else:
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(clean_t, max_len=150) or f"Bulgarian State Archives #{pid}"
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain"
        notes = clean_str(f"Bulgaria & the Balkans · Bulgarian Archives State Agency (BASA) · {lic}", max_len=175)
        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "bulgariaarchives",
        "title": "Bulgarian Archives State Agency (BASA) — Historic Balkans Photography (1880–1974)",
        "shortTitle": "Bulgarian State Archives",
        "badge": "BASA",
        "city": "Sofia, Plovdiv, Varna, Veliko Tarnovo, Rila, Pirin & the Balkans",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_from_the_Bulgarian_Archives_State_Agency",
        "publisher": "Archives State Agency of Bulgaria (Държавна агенция „Архиви“, via Wikimedia Commons)",
        "rights": (
            "Geolocated historical architectural, civic, mountain, and street photographs (1880–1974) across "
            "Bulgaria and the Balkans from the Bulgarian Archives State Agency (BASA), released openly in the "
            "Public Domain / CC BY-SA via Wikimedia Commons."
        ),
        "center": [42.70, 25.20],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 89. ULB Düsseldorf — Erwin Quedenfeldt Historic Rhineland Photography (1909–1915)
# ---------------------------------------------------------------------------
_QUED_NONPHOTO_RE = re.compile(
    r"\b(?:karte|map|zeichnung|drawing|stich|engraving|lithograph|grundriss|plan|book|buch|manuscript|handschrift|urkunde|wappen)\b",
    re.I,
)


def build_quedenfeldt(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[89/89] Building ULB Düsseldorf — Erwin Quedenfeldt Historic Rhineland Photography (1909–1915)...", flush=True)
    cache_file = (raw_cache / "quedenfeldt_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"Collections of the Universitäts- und Landesbibliothek Düsseldorf" nearcoord:20000km,51.22,6.78',
            "ULB Düsseldorf Quedenfeldt",
            max_results=600,
            use_thumb=False,
            desc_max_len=500,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        desc = str(r.get("desc") or "").strip()
        cats = str(r.get("cats") or "")
        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()

        # Extract authentic architectural title & modern town name from ULB Düsseldorf description
        place = "Rhineland, Germany"
        if desc and "Ortsname" in desc:
            parts = re.split(r"\s*Ortsname(?:\s+\d{4})?\s*:\s*", desc, maxsplit=1)
            title = clean_str(parts[0].strip(" .,;:-"), max_len=150)
            if len(parts) > 1 and parts[1].strip():
                town = clean_str(parts[1].split(";")[0].split("|")[0].strip(" .,;:-"), max_len=55)
                if town:
                    place = f"{town}, Rhineland, Germany"
        elif desc and len(desc) >= 6:
            title = clean_str(desc, max_len=150)
        else:
            title = clean_str(re.sub(r"^\d+\.\s*", "", raw_t), max_len=150)

        if not title or _QUED_NONPHOTO_RE.search(title) or _QUED_NONPHOTO_RE.search(cats):
            continue

        raw_dt = re.sub(r"\s*date\s+QS:.*$", "", (r.get("dt") or "").strip(), flags=re.I).strip()
        yr_dt = extract_year(raw_dt) if raw_dt else None
        if yr_dt is None or not (1850 <= yr_dt <= 2004):
            continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        art = clean_str(r.get("art"), max_len=50) or "Erwin Quedenfeldt"
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain"
        notes = clean_str(f"{place} · {art} · ULB Düsseldorf · {lic}", max_len=175)
        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, str(yr_dt), yr_dt, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "quedenfeldt",
        "title": "ULB Düsseldorf — Erwin Quedenfeldt Historic Rhineland Photography (1909–1915)",
        "shortTitle": "ULB Düsseldorf Rhineland (1909–15)",
        "badge": "ULBD",
        "city": "Düsseldorf, Cologne, Kleve, Wesel, Aachen, Bonn & the Rhineland",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Collections_of_the_Universit%C3%A4ts-_und_Landesbibliothek_D%C3%BCsseldorf",
        "publisher": "Universitäts- und Landesbibliothek Düsseldorf — Erwin Quedenfeldt Archive (via Wikimedia Commons)",
        "rights": (
            "Geolocated early-20th-century glass-plate street and architectural photographs (1909–1915) across the "
            "Rhineland by photographer Erwin Quedenfeldt, digitized by Universitäts- und Landesbibliothek Düsseldorf "
            "and released in the Public Domain via Wikimedia Commons."
        ),
        "center": [51.25, 6.75],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# Shared helper for multi-survey ArcGIS ImageServer historical aerial archives
# ---------------------------------------------------------------------------
def _build_arcgis_survey_archive(
    *,
    out_dir: Path,
    raw_cache: Path | None,
    idx_label: str,
    slug: str,
    title: str,
    short_title: str,
    badge: str,
    city: str,
    source_url: str,
    page_url: str,
    publisher: str,
    rights: str,
    center: list[float],
    zoom: int,
    base_url: str,
    services: list[tuple[str, int, str, str, str]],
    lat_bounds: tuple[float, float],
    lng_bounds: tuple[float, float],
    region_fn,
    notes_suffix: str,
    page_size: int = 500,
    min_fill_ratio: float = 0.35,
    max_aspect: float = 2.0,
    parse_name_year: bool = False,
) -> dict:
    """Generic builder for open multi-survey ArcGIS ImageServer historic aerial collections.
    Each tuple in services is (rule_key, year_int, date_label, service_path_or_full_url, survey_label).
    """
    print(f"\n[{idx_label}] Building {title}...", flush=True)
    cache_file = (raw_cache / f"{slug}_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, date_lbl, svc, label in services:
            srv = svc if svc.startswith("http") else f"{base_url}/{svc}/ImageServer"
            sub = _query_arcgis_imageserver_oid(
                srv,
                f"{badge} {date_lbl}",
                out_fields="OBJECTID,Name,Category",
                page_size=page_size,
                min_fill_ratio=min_fill_ratio,
            )
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["dl"] = date_lbl
                r["lbl"] = label
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    valid_rks = {s[0] for s in services}
    min_lat, max_lat = lat_bounds
    min_lng, max_lng = lng_bounds
    for r in rows:
        rk = r["rk"]
        if rk not in valid_rks:
            continue
        yr = int(r["yr"])
        date_lbl = str(r.get("dl") or yr)
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        raw_nm = str(r.get("nm") or "").strip()
        if raw_nm.startswith("Ov_") or raw_nm.lower().startswith("overview"):
            continue
        if parse_name_year:
            nm_sp = raw_nm.replace("_", " ")
            m_yr = re.search(r"(?<!\d)(19\d\d|20\d\d)(?!\d)", nm_sp) or re.search(r"(?<!\d)(19\d\d|20\d\d)\d{4}(?!\d)", nm_sp)
            if not m_yr:
                continue
            yr = int(m_yr.group(1))
            if not (1920 <= yr <= 2004):
                continue
            date_lbl = str(yr)
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (min_lat <= lat <= max_lat and min_lng <= lng <= max_lng):
            continue
        if max_aspect > 0 and r.get("bb"):
            try:
                x0, y0, x1, y1 = (float(v) for v in str(r["bb"]).split(","))
                dx = abs(x1 - x0) * math.cos(math.radians(lat))
                dy = abs(y1 - y0)
                if dx <= 0 or dy <= 0 or max(dx / dy, dy / dx) > max_aspect:
                    continue
            except Exception:
                pass
        region = region_fn(lat, lng, rk)
        nm = re.sub(r"^(?:ProjectRaster|Clip_ProjectR|Clip)_+", "", raw_nm)
        nm = re.sub(r"(?:_Clip)?_ProjectR(?:aster|as)?$", "", nm, flags=re.I)
        nm = re.sub(r"\.(?:tif|tiff|sid|jp2|ecw|img)$", "", nm, flags=re.I)
        if parse_name_year:
            nm = nm.replace("_", " ")
        nm = re.sub(r"\s+", " ", nm).strip(" _-") or f"Frame {oid}"
        lbl = r.get("lbl") or f"{date_lbl} Aerial"
        if parse_name_year:
            item_title = clean_str(f"{nm} — {region} Historic Aerial", max_len=130)
        else:
            item_title = clean_str(f"{region} {date_lbl} Aerial — {nm}", max_len=130)
        notes = clean_str(f"{region} · {lbl} · {notes_suffix}", max_len=175)
        img_key = f"{oid}|{r['bb']}"
        seen.add(pid)
        buckets[(lat, lng)].append([pid, item_title, date_lbl, yr, notes, 1200, 1200, img_key, rk, None])

    url_rules = {}
    for rkey, _, _, svc, _ in services:
        srv = svc if svc.startswith("http") else f"{base_url}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=360,360&format=jpg&f=image",
            "preview": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=800,800&format=jpg&f=image",
            "full": f"{srv}/{{v0}}/image?bbox={{v1}}&bboxSR=4326&size=1200,1200&format=jpg&f=image",
            "page": page_url,
        }
    url_rules["default"] = url_rules[services[0][0]]

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": slug,
        "title": title,
        "shortTitle": short_title,
        "badge": badge,
        "city": city,
        "sourceUrl": source_url,
        "publisher": publisher,
        "rights": rights,
        "center": center,
        "zoom": zoom,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(rows), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 91. Regione Umbria (Italy) — Historic Orthophoto Archive (1954–2000)
# ---------------------------------------------------------------------------
UMBRIA_BASE = "https://maps.regione.umbria.it/server/rest/services/ORTOFOTO"
UMBRIA_SERVICES = [
    ("y1954", 1954, "1954–1955", "ORTOFOTO_1954_55", "1954–55 Volo GAI Historic Aerial Survey"),
    ("y1977", 1977, "1977", "ORTOFOTO1977", "1977 Regional B&W Orthophoto"),
    ("y1997", 1997, "1997", "ORTOFOTO1997", "1997 Regional Orthophoto"),
    ("y2000", 2000, "2000", "ORTOFOTO2000", "2000 Regional Color Orthophoto"),
]


def _umbria_region_name(lat: float, lng: float, _rk: str) -> str:
    if lat >= 43.25 and lng < 12.30:
        return "Lake Trasimeno & Città di Castello"
    if lat >= 43.25:
        return "Gubbio & Upper Tiber Valley"
    if lat >= 42.95 and lng < 12.50:
        return "Perugia & Lake Trasimeno"
    if lat >= 42.85:
        return "Assisi, Foligno & Spoleto"
    if lng < 12.40:
        return "Orvieto & Todi"
    return "Terni, Narni & Valnerina"


def build_umbriaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="91/102",
        slug="umbriaaerials",
        title="Regione Umbria — Historic Italian Orthophoto Archive (1954–2000)",
        short_title="Umbria Italy Aerials (1954–2000)",
        badge="UMB",
        city="Perugia, Assisi, Terni, Orvieto, Spoleto, Gubbio & Lake Trasimeno, Italy",
        source_url="https://maps.regione.umbria.it/server/rest/services/ORTOFOTO",
        page_url="https://siat.regione.umbria.it/",
        publisher="Regione Umbria — Sistema Informativo Ambientale e Territoriale (SIAT)",
        rights=(
            "Regional historical aerial orthophotography of Umbria, Italy spanning the landmark 1954–55 Volo GAI "
            "(Gruppo Aereo Italiano) postwar survey along with 1977, 1997, and 2000 regional surveys, published "
            "openly by Regione Umbria."
        ),
        center=[42.98, 12.45],
        zoom=9,
        base_url=UMBRIA_BASE,
        services=UMBRIA_SERVICES,
        lat_bounds=(42.30, 43.70),
        lng_bounds=(11.80, 13.35),
        region_fn=_umbria_region_name,
        notes_suffix="Umbria, Italy · Regione Umbria SIAT (Open Regional Data)",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 92. Oakland County GIS (Michigan) — Detroit North Metro Historic Aerials (1940–2002)
# ---------------------------------------------------------------------------
OAKLAND_MI_BASE = "https://gisservices.oakgov.com/arcgis/rest/services/ImageServices"
OAKLAND_MI_SERVICES = [
    ("y1940", 1940, "1940", "EnterpriseOrthoBW1940ImageService", "1940 County B&W Aerial Survey"),
    ("y1949", 1949, "1949", "EnterpriseOrthoBW1949ImageService", "1949 County B&W Aerial Survey"),
    ("y1963", 1963, "1963", "EnterpriseOrthoBW1963ImageService", "1963 County B&W Aerial Survey"),
    ("y1974", 1974, "1974", "EnterpriseOrthoBW1974ImageService", "1974 County B&W Aerial Survey"),
    ("y1980", 1980, "1980", "EnterpriseOrthoBW1980ImageService", "1980 County B&W Aerial Survey"),
    ("y1990", 1990, "1990", "EnterpriseOrthoBW1990ImageService", "1990 County B&W Orthophoto"),
    ("y2000", 2000, "2000", "EnterpriseOrthoCIR2000ImageService", "2000 Color-Infrared Orthophoto"),
    ("y2002", 2002, "2002", "EnterpriseOrthoTC2002ImageService", "2002 True-Color Orthophoto"),
]


def _oakland_mi_region(lat: float, lng: float, _rk: str) -> str:
    if lat < 42.44:
        return "Metro Detroit & Wayne County"
    if lng > -83.09:
        return "Macomb County & Metro Detroit East"
    if lat < 42.54 and lng >= -83.28:
        return "Royal Oak, Ferndale & Southfield"
    if lat < 42.56:
        return "Novi & Farmington Hills"
    if lat < 42.68 and lng >= -83.25:
        return "Troy, Birmingham & Bloomfield Hills"
    if lat < 42.69 and lng >= -83.42:
        return "Pontiac & West Bloomfield"
    if lat < 42.70:
        return "Milford, Commerce & Highland"
    if lng >= -83.24:
        return "Rochester, Auburn Hills & Oxford"
    return "Clarkston, Holly & Northern Oakland"


def build_oaklandmiaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="92/102",
        slug="oaklandmiaerials",
        title="Oakland County GIS — Detroit North Metro Historic Aerials (1940–2002)",
        short_title="Oakland County MI Aerials (1940–2002)",
        badge="OAK",
        city="Pontiac, Royal Oak, Troy, Bloomfield Hills, Rochester, Novi & Metro Detroit, MI",
        source_url="https://gisservices.oakgov.com/arcgis/rest/services/ImageServices",
        page_url="https://accessoakland.oakgov.com/",
        publisher="Oakland County, Michigan — Information Technology / GIS Utility",
        rights=(
            "Multi-decade historical aerial orthophotography across Oakland County and Metro Detroit, "
            "spanning 8 surveys from 1940 through 2002, published openly by Oakland County GIS."
        ),
        center=[42.66, -83.38],
        zoom=10,
        base_url=OAKLAND_MI_BASE,
        services=OAKLAND_MI_SERVICES,
        lat_bounds=(42.05, 42.95),
        lng_bounds=(-83.75, -82.55),
        region_fn=_oakland_mi_region,
        notes_suffix="Oakland County & Metro Detroit, Michigan, USA · Oakland County GIS (Open County Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 93. Anne Arundel County GIS (Maryland) — Annapolis & Chesapeake Bay Aerials (1952–2002)
# ---------------------------------------------------------------------------
ANNE_ARUNDEL_BASE = "https://gis.aacounty.org/image/rest/services/Ortho"
ANNE_ARUNDEL_SERVICES = [
    ("y1952", 1952, "1952", "Georef_1952", "1952 County B&W Aerial Survey"),
    ("y1962", 1962, "1961–1963", "Georef_1961_1962_1963", "1961–63 County B&W Aerial Survey"),
    ("y1970", 1970, "1970", "Georef_1970", "1970 County B&W Aerial Survey"),
    ("y1977", 1977, "1977", "Georef_1977", "1977 County B&W Aerial Survey"),
    ("y1980", 1980, "1980", "Georef_1980", "1980 County B&W Aerial Survey"),
    ("y1984", 1984, "1984", "Georef_1984", "1984 County B&W Aerial Survey"),
    ("y1988", 1988, "1988", "Georef_1988", "1988 County B&W Aerial Survey"),
    ("y1990", 1990, "1990", "Georef_1990_ColorIR", "1990 Color-Infrared Aerial Survey"),
    ("y1995", 1995, "1995", "BW_1995", "1995 County B&W Orthophoto"),
    ("y1998", 1998, "1998", "Color_1998", "1998 Color Orthophoto"),
    ("y2000", 2000, "2000", "Color_2000", "2000 Color Orthophoto"),
    ("y2002", 2002, "2002", "Color_2002", "2002 Color Orthophoto"),
]


def _anne_arundel_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 39.13 and lng < -76.57:
        return "Glen Burnie, BWI & Northern Anne Arundel"
    if lat >= 39.09:
        return "Pasadena & Magothy River"
    if lat >= 39.02 and lng >= -76.60:
        return "Severna Park & Arnold"
    if lat >= 39.00 and lng < -76.62:
        return "Odenton, Fort Meade & Crofton"
    if lat >= 38.94:
        return "Annapolis & Severn River"
    if lat >= 38.86:
        return "Edgewater, Mayo & South River"
    return "Deale, Shady Side & Southern Chesapeake Bay"


def build_annearundelaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="93/102",
        slug="annearundelaerials",
        title="Anne Arundel County GIS — Annapolis & Chesapeake Bay Historic Aerials (1952–2002)",
        short_title="Anne Arundel MD Aerials (1952–2002)",
        badge="AAMD",
        city="Annapolis, U.S. Naval Academy, Glen Burnie, Severna Park & Chesapeake Bay, MD",
        source_url="https://gis.aacounty.org/image/rest/services/Ortho",
        page_url="https://www.aacounty.org/office-of-information-technology/gis",
        publisher="Anne Arundel County, Maryland — Office of Information Technology / GIS",
        rights=(
            "Twelve historical aerial photography surveys spanning 1952–2002 across Annapolis, the Severn River, "
            "and Chesapeake Bay, published openly by Anne Arundel County GIS."
        ),
        center=[38.98, -76.56],
        zoom=10,
        base_url=ANNE_ARUNDEL_BASE,
        services=ANNE_ARUNDEL_SERVICES,
        lat_bounds=(38.68, 39.29),
        lng_bounds=(-76.88, -76.30),
        region_fn=_anne_arundel_region,
        notes_suffix="Anne Arundel County, Maryland, USA · Anne Arundel County GIS (Open County Data)",
        page_size=500,
        min_fill_ratio=0.35,
        max_aspect=3.0,
    )


# ---------------------------------------------------------------------------
# 94. Montgomery County GIS (Maryland) — Bethesda, Rockville & DC Suburbs Aerials (1951–2004)
# ---------------------------------------------------------------------------
MONTGOMERY_MD_BASE = "https://geohub.montgomerycountymd.gov/imageserver/rest/services/Images"
MONTGOMERY_MD_SERVICES = [
    ("y1951", 1951, "1951", "SID1951", "1951 County B&W Aerial Survey"),
    ("y1970", 1970, "1970", "SID1970", "1970 County B&W Aerial Survey"),
    ("y1979", 1979, "1979", "SID1979", "1979 County B&W Aerial Survey"),
    ("y1993", 1993, "1993", "SID1993", "1993 County B&W Orthophoto"),
    ("y1998", 1998, "1998", "SID1998", "1998 County Orthophoto"),
    ("y2002", 2002, "2002", "SID2002", "2002 County Orthophoto"),
    ("y2004", 2004, "2004", "SID2004", "2004 County Color Orthophoto"),
]


def _montgomery_md_region(lat: float, lng: float, _rk: str) -> str:
    if lat < 39.04 and lng >= -77.08:
        return "Silver Spring, Takoma Park & Wheaton"
    if lat < 39.05:
        return "Bethesda, Chevy Chase & Potomac"
    if lat < 39.13 and lng >= -77.22:
        return "Rockville & North Bethesda"
    if lng < -77.31:
        return "Poolesville, Darnestown & Agricultural Reserve"
    if lat >= 39.21:
        return "Damascus, Clarksburg & Northern Montgomery"
    if lng >= -77.12:
        return "Olney, Sandy Spring & Eastern Montgomery"
    return "Gaithersburg & Germantown"


def build_montgomerymdaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="94/102",
        slug="montgomerymdaerials",
        title="Montgomery County GIS — Bethesda, Rockville & DC Suburbs Historic Aerials (1951–2004)",
        short_title="Montgomery County MD Aerials (1951–2004)",
        badge="MCMD",
        city="Bethesda, Silver Spring, Rockville, Gaithersburg & Potomac, MD",
        source_url="https://geohub.montgomerycountymd.gov/imageserver/rest/services/Images",
        page_url="https://gisdata.montgomerycountymd.gov/",
        publisher="Montgomery County, Maryland — TEBS / GIS Open Data GeoHub",
        rights=(
            "Seven countywide historical aerial surveys (1951–2004) documenting the transformation of Bethesda, "
            "Silver Spring, Rockville, Gaithersburg, and the Potomac corridor, published openly by Montgomery County GIS."
        ),
        center=[39.12, -77.20],
        zoom=10,
        base_url=MONTGOMERY_MD_BASE,
        services=MONTGOMERY_MD_SERVICES,
        lat_bounds=(38.90, 39.38),
        lng_bounds=(-77.58, -76.85),
        region_fn=_montgomery_md_region,
        notes_suffix="Montgomery County, Maryland, USA · Montgomery County GIS (Open County Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 95. Pinellas County GIS (Florida) — St. Petersburg & Clearwater Aerials (1980–2004)
# ---------------------------------------------------------------------------
PINELLAS_FL_BASE = "https://egis.pinellas.gov/gis/rest/services/Aerials"
# Intentionally exclude Aerials1984 to maintain 0% year overlap with UFDC floridaaerials in Pinellas County.
PINELLAS_FL_SERVICES = [
    ("y1980", 1980, "1980", "Aerials1980", "1980 County B&W Aerial Survey"),
    ("y1990", 1990, "1990", "Aerials1990", "1990 County B&W Aerial Survey"),
    ("y1994", 1994, "1994", "Aerials1994", "1994 County Orthophoto"),
    ("y1997", 1997, "1997", "Aerials1997", "1997 County Orthophoto"),
    ("y2002", 2002, "2002", "Aerials2002", "2002 County Color Orthophoto"),
    ("y2004", 2004, "2004", "Aerials2004", "2004 County Color Orthophoto"),
]


def _pinellas_fl_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 28.10:
        return "Tarpon Springs & Northern Pinellas"
    if lat >= 28.00:
        return "Dunedin, Palm Harbor & Safety Harbor"
    if lat >= 27.93:
        return "Clearwater & Clearwater Beach"
    if lat >= 27.84:
        return "Largo, Seminole & Pinellas Park"
    if lng < -82.74:
        return "St. Pete Beach, Treasure Island & Gulf Beaches"
    return "St. Petersburg & Tampa Bay"


def build_pinellasaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="95/102",
        slug="pinellasaerials",
        title="Pinellas County GIS — St. Petersburg & Clearwater Historic Aerials (1980–2004)",
        short_title="Pinellas County FL Aerials (1980–2004)",
        badge="PIN",
        city="St. Petersburg, Clearwater, Dunedin, Largo & Tarpon Springs, FL",
        source_url="https://egis.pinellas.gov/gis/rest/services/Aerials",
        page_url="https://pinellas-egis.opendata.arcgis.com/",
        publisher="Pinellas County, Florida — Enterprise GIS (EGIS)",
        rights=(
            "Six countywide historical aerial surveys (1980, 1990, 1994, 1997, 2002, and 2004) covering St. Petersburg, "
            "Clearwater, and the Pinellas Gulf barrier islands, published openly by Pinellas County Enterprise GIS."
        ),
        center=[27.88, -82.73],
        zoom=10,
        base_url=PINELLAS_FL_BASE,
        services=PINELLAS_FL_SERVICES,
        lat_bounds=(27.60, 28.20),
        lng_bounds=(-82.90, -82.58),
        region_fn=_pinellas_fl_region,
        notes_suffix="Pinellas County, Florida, USA · Pinellas County EGIS (Open County Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 96. Henrico County GIS (Virginia) — Greater Richmond Historic Aerials (1998–2003)
# ---------------------------------------------------------------------------
HENRICO_VA_BASE = "https://portal.henrico.gov/mapping/rest/services/Imagery"
HENRICO_VA_SERVICES = [
    ("y1998", 1998, "1998", "AerialPhotos1998", "1998 County True-Color Orthophoto"),
    ("y2002", 2002, "2002", "AerialPhotos2002", "2002 County True-Color Orthophoto"),
    ("y2003", 2003, "2003", "AerialPhotos2003", "2003 County True-Color Orthophoto"),
]


def _henrico_va_region(lat: float, lng: float, _rk: str) -> str:
    if lat > 37.73 or lat < 37.35 or lng < -77.68 or lng > -77.12:
        return "Greater Richmond Metro & Central Virginia"
    if lng < -77.56:
        return "Short Pump & Far West End"
    if lng < -77.48 and lat < 37.62:
        return "Tuckahoe & Near West End"
    if lng < -77.44:
        return "Glen Allen & Lakeside"
    if lat >= 37.58:
        return "Brookland & North Richmond Suburbs"
    if lat >= 37.49:
        return "Highland Springs, Sandston & RIC Airport"
    return "Varina & James River Corridor"


def build_henricoaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="96/102",
        slug="henricoaerials",
        title="Henrico County GIS — Greater Richmond Historic Aerials (1998–2003)",
        short_title="Henrico County VA Aerials (1998–2003)",
        badge="HEN",
        city="Greater Richmond, Short Pump, Glen Allen, Tuckahoe & Varina, VA",
        source_url="https://portal.henrico.gov/mapping/rest/services/Imagery",
        page_url="https://data-henrico.opendata.arcgis.com/",
        publisher="Henrico County, Virginia — Information Technology / GIS",
        rights=(
            "High-resolution true-color historic orthophoto surveys (1998, 2002, and 2003) across Greater Richmond "
            "and Henrico County, Virginia, published openly by Henrico County GIS."
        ),
        center=[37.55, -77.40],
        zoom=11,
        base_url=HENRICO_VA_BASE,
        services=HENRICO_VA_SERVICES,
        lat_bounds=(36.95, 38.05),
        lng_bounds=(-78.20, -76.70),
        region_fn=_henrico_va_region,
        notes_suffix="Henrico County & Greater Richmond, Virginia, USA · Henrico County GIS (Open County Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 97. Oregon Parks & Recreation Dept. — Columbia Gorge & Coast Historic Aerials (1935–1984)
# ---------------------------------------------------------------------------
OREGON_PRD_BASE = "https://gis.prd.state.or.us/arcgis/rest/services/Aerial_Imagery"
OREGON_PRD_SERVICES = [
    ("y1935", 1935, "1935", "USACE_ColumbiaGorge_1935", "1935 USACE Pre-Bonneville Dam Columbia Gorge Survey"),
    ("y1939", 1939, "1939", "USACE_ColumbiaGorge_1939", "1939 USACE Columbia River Gorge Survey"),
    ("y1967", 1967, "1967", "OC3_1967", "1967 Oregon Ocean Shore Historic Aerial Survey"),
    ("y1976", 1976, "1976", "WillametteRiver_1976", "1976 Willamette River Historic Aerial Survey"),
    ("y1979", 1979, "1979–1980", "OC_22_1980_1979_DRAFT", "1979–80 Oregon Coast Aerial Survey"),
    ("y1984", 1984, "1984", "OC_23_1984_DRAFT", "1984 Oregon Coast Aerial Survey"),
]


def _oregon_prd_region(lat: float, lng: float, rk: str) -> str:
    if rk in ("y1935", "y1939"):
        return "Columbia River Gorge (Hood River & The Dalles)" if lng > -121.75 else "Columbia River Gorge (Bonneville & Bridal Veil)"
    if rk == "y1976":
        return "Willamette River Corridor"
    if lat >= 45.20:
        return "North Oregon Coast (Astoria & Cannon Beach)"
    if lat >= 43.80:
        return "Central Oregon Coast (Newport & Lincoln City)"
    return "South Oregon Coast (Coos Bay & Gold Beach)"


def build_oregonprdaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="97/102",
        slug="oregonprdaerials",
        title="Oregon Parks & Recreation — Columbia Gorge & Coast Historic Aerials (1935–1984)",
        short_title="Oregon Gorge & Coast Aerials (1935–84)",
        badge="OPRD",
        city="Columbia River Gorge, Cannon Beach, Newport, Coos Bay & Willamette River, OR",
        source_url="https://gis.prd.state.or.us/arcgis/rest/services/Aerial_Imagery",
        page_url="https://stateparks.oregon.gov/",
        publisher="Oregon Parks and Recreation Department (OPRD) & U.S. Army Corps of Engineers",
        rights=(
            "Historic pre-Bonneville Dam USACE Columbia River Gorge aerial photography (1935 & 1939), "
            "Oregon Ocean Shore coastal surveys (1967, 1979–80, 1984), and the 1976 Willamette River survey, "
            "published openly by Oregon Parks and Recreation Department."
        ),
        center=[45.05, -123.15],
        zoom=7,
        base_url=OREGON_PRD_BASE,
        services=OREGON_PRD_SERVICES,
        lat_bounds=(41.95, 46.30),
        lng_bounds=(-124.70, -120.50),
        region_fn=_oregon_prd_region,
        notes_suffix="Oregon, USA · Oregon Parks & Recreation Dept. (Open State Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 98. Brown County GIS (Wisconsin) — Green Bay & Fox Valley Historic Aerials (1948–2000)
# ---------------------------------------------------------------------------
BROWN_WI_BASE = "https://bcgis.browncountywi.gov/arcgis/rest/services/AerialImagery"
# Intentionally exclude 1938 to guarantee 0% overlap with statewide wisconsin1930s (WHAIFinder 1937-1941).
BROWN_WI_SERVICES = [
    ("y1948", 1948, "1948", "AerialPhotos_1948", "1948 County B&W Aerial Survey"),
    ("y1960", 1960, "1960", "AerialPhotos_1960", "1960 County B&W Aerial Survey"),
    ("y1967", 1967, "1967", "AerialPhotos_1967", "1967 County B&W Aerial Survey"),
    ("y1978", 1978, "1978", "AerialPhotos_1978", "1978 County B&W Aerial Survey"),
    ("y1990", 1990, "1990", "AerialPhotos_1990", "1990 County B&W Aerial Survey"),
    ("y1992", 1992, "1992", "AerialPhotos_1992", "1992 County B&W Orthophoto"),
    ("y2000", 2000, "2000", "AerialPhotos_2000April", "April 2000 County Orthophoto"),
]


def _brown_wi_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 44.56 and lng < -88.02:
        return "Howard, Suamico & Green Bay West Shore"
    if lat >= 44.55:
        return "New Franken & Green Bay East Shore"
    if lat >= 44.48 and lng >= -88.08 and lng <= -87.92:
        return "Green Bay & Fox River Mouth"
    if lat >= 44.41 and lng >= -88.14 and lng <= -87.98:
        return "De Pere & Ashwaubenon"
    if lng < -88.10:
        return "Pulaski, Hobart & Western Brown County"
    return "Denmark, Wrightstown & Southern Brown County"


def build_browncountywi(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="98/102",
        slug="browncountywi",
        title="Brown County GIS — Green Bay & Fox Valley Historic Aerials (1948–2000)",
        short_title="Green Bay / Brown Co. WI (1948–2000)",
        badge="GBWI",
        city="Green Bay, De Pere, Ashwaubenon, Howard & Fox River Valley, WI",
        source_url="https://bcgis.browncountywi.gov/arcgis/rest/services/AerialImagery",
        page_url="https://www.browncountywi.gov/departments/planning-and-land-services/land-information-office/",
        publisher="Brown County, Wisconsin — Planning & Land Services / GIS",
        rights=(
            "Seven historic countywide aerial photography surveys (1948, 1960, 1967, 1978, 1990, 1992, and 2000) "
            "across Green Bay, De Pere, and the Fox River Valley, published openly by Brown County GIS."
        ),
        center=[44.48, -88.00],
        zoom=10,
        base_url=BROWN_WI_BASE,
        services=BROWN_WI_SERVICES,
        lat_bounds=(44.20, 44.72),
        lng_bounds=(-88.30, -87.70),
        region_fn=_brown_wi_region,
        notes_suffix="Brown County, Wisconsin, USA · Brown County GIS (Open County Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 99. Southwest Florida Water Management District (SWFWMD) — Regional Aerials (1970s–1984)
# ---------------------------------------------------------------------------
SWFWMD_BASE = "https://www45.swfwmd.state.fl.us/arcgisimg/rest/services/Imagery"
SWFWMD_SERVICES = [
    ("y1974", 1974, "1970s", "District_1970s_BW", "1970s SWFWMD Regional B&W Aerial Survey"),
    ("y1984", 1984, "1984", "swfwmd_1984_NHAP_CIR", "1984 USGS NHAP Color-Infrared Regional Survey"),
]


def _swfwmd_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 28.85:
        return "Ocala, Citrus & Withlacoochee River"
    if lat >= 28.40 and lng < -82.25:
        return "Hernando, Pasco & Nature Coast"
    if lat >= 27.80 and lng < -82.10:
        return "Tampa Bay & Hillsborough"
    if lat >= 27.65:
        return "Lakeland, Polk Ridge & Green Swamp"
    if lng < -82.25:
        return "Sarasota, Bradenton & Manatee"
    return "Arcadia, Charlotte Harbor & Peace River"


def build_swfwmdaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="99/102",
        slug="swfwmdaerials",
        title="Southwest Florida Water Mgmt. District — Historic Regional Aerials (1970s–1984)",
        short_title="SW Florida Regional Aerials (1970s–84)",
        badge="SWFL",
        city="Tampa Bay, Sarasota, Bradenton, Lakeland, Ocala & Peace River, FL",
        source_url="https://www45.swfwmd.state.fl.us/arcgisimg/rest/services/Imagery",
        page_url="https://data-swfwmd.opendata.arcgis.com/",
        publisher="Southwest Florida Water Management District (SWFWMD) & USGS NHAP",
        rights=(
            "Regional 1970s black-and-white and 1984 USGS NHAP false-color infrared aerial orthophotos spanning "
            "16 counties across Southwest Florida, published openly by SWFWMD."
        ),
        center=[28.05, -82.05],
        zoom=8,
        base_url=SWFWMD_BASE,
        services=SWFWMD_SERVICES,
        lat_bounds=(26.70, 29.60),
        lng_bounds=(-82.95, -80.90),
        region_fn=_swfwmd_region,
        notes_suffix="Southwest Florida, USA · SWFWMD (Open Public Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 100. Santa Clara County GIS (California) — Silicon Valley 1995 Historic Orthophotos
# ---------------------------------------------------------------------------
SANTA_CLARA_BASE = "https://maps.santaclaracounty.gov/image/rest/services/Imagery"
SANTA_CLARA_SERVICES = [
    ("y1995", 1995, "1995", "OrthoImagery1995", "1995 USGS-Scale Silicon Valley Orthophoto Quad"),
]


def _santa_clara_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 37.36 and lng < -122.05:
        return "Palo Alto, Mountain View & Los Altos"
    if lat >= 37.30 and lng < -121.95:
        return "Sunnyvale, Santa Clara & Cupertino"
    if lat >= 37.38:
        return "North San Jose & Milpitas"
    if lat >= 37.28 and lng < -121.78:
        return "Downtown San Jose & Central Silicon Valley"
    if lat >= 37.18 and lng < -121.90:
        return "Saratoga, Los Gatos & Campbell"
    if lat >= 37.16:
        return "South San Jose, Evergreen & Diablo Range"
    return "Morgan Hill, Gilroy & South Santa Clara Valley"


def build_santaclara1995(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="100/102",
        slug="santaclara1995",
        title="Santa Clara County GIS — Silicon Valley 1995 Historic Orthophotos",
        short_title="Silicon Valley 1995 Aerials (SCC)",
        badge="SV95",
        city="San Jose, Palo Alto, Mountain View, Sunnyvale, Cupertino, Morgan Hill & Gilroy, CA",
        source_url="https://maps.santaclaracounty.gov/image/rest/services/Imagery/OrthoImagery1995/ImageServer",
        page_url="https://data.sccgov.org/",
        publisher="County of Santa Clara, California — Information Services / GIS",
        rights=(
            "1995 countywide USGS-scale black-and-white historic orthophoto quads capturing Silicon Valley and "
            "Santa Clara County at the dawn of the dot-com era, published openly by Santa Clara County GIS."
        ),
        center=[37.25, -121.85],
        zoom=10,
        base_url=SANTA_CLARA_BASE,
        services=SANTA_CLARA_SERVICES,
        lat_bounds=(36.85, 37.52),
        lng_bounds=(-122.25, -121.15),
        region_fn=_santa_clara_region,
        notes_suffix="Santa Clara County, California, USA · Santa Clara County GIS (Open County Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 101. National Library of Wales (NLW / WMUK) — Historic Wales Photography (1870s–2004)
# ---------------------------------------------------------------------------
_NLW_NONPHOTO_RE = re.compile(
    r"\b(?:painting|watercolour|watercolor|drawing|lithograph|engraving|etching|woodcut|aquatint|mezzotint|"
    r"manuscript|charter|map of|plan of|coat of arms|title page|frontispiece|book cover|poster|leaflet|"
    r"pamphlet|document|letter |certificate|seal of|sketch|caricature|cartoon|illustration|print of|diagram)\b",
    re.I,
)
_NLW_TRAILING_ID_RE = re.compile(r"\s*\(\d{5,12}\)\s*$")
_NLW_HIST_COLLECTION_RE = re.compile(
    r"(?:Geoff\s+Charles|Martin\s+Ridley|John\s+Thomas|PBW|Llyfrgell\s+Genedlaethol|National\s+Library\s+of\s+Wales)",
    re.I,
)


def build_nlwwales(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[101/102] Building National Library of Wales — Historic Wales Photography (1870s–2004)...", flush=True)
    cache_file = (raw_cache / "nlwwales_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"Images uploaded as part of NLW - WMUK collaboration" nearcoord:20000km,52.4,-3.8',
            "National Library of Wales",
            max_results=2000,
            use_thumb=False,
            desc_max_len=500,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _NLW_TRAILING_ID_RE.sub("", raw_t).strip(" -,;:")
        if raw_t.startswith("(") and raw_t.endswith(")") and raw_t.count("(") == 1:
            raw_t = raw_t[1:-1].strip()
        desc = str(r.get("desc") or "").strip()
        cats = str(r.get("cats") or "")
        art = clean_str(r.get("art"), max_len=65)
        if not raw_t or _NLW_NONPHOTO_RE.search(raw_t) or _NLW_NONPHOTO_RE.search(cats) or _NLW_NONPHOTO_RE.search(desc[:220]):
            continue

        raw_dt = re.sub(r"\s*date\s+QS:.*$", "", (r.get("dt") or "").strip(), flags=re.I).strip()
        raw_dt = re.sub(r"^(?:Taken\s+(?:on|in)\s+)", "", raw_dt, flags=re.I).strip()
        yr_dt = extract_year(raw_dt) if raw_dt else None
        is_modern_exif = bool(yr_dt and yr_dt >= 2005 and re.search(r"\b20\d\d[-/]\d\d[-/]\d\d\s+\d\d:\d\d", raw_dt))

        year = None
        year_label = None
        if yr_dt is not None and 1850 <= yr_dt <= 2004:
            year = yr_dt
            dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
            year_label = dt_clean if (dt_clean and len(dt_clean) <= 22) else str(year)
        elif yr_dt is not None and yr_dt >= 2005:
            # Allow only if it is an archival Flickr scan timestamp AND title/desc provides a confirmed pre-2005 date
            if not is_modern_exif or not _NLW_HIST_COLLECTION_RE.search(art + " " + desc):
                continue
            m_hist = re.search(r"\b(18[5-9]\d|19\d\d|200[0-4])\b", raw_t + " " + desc[:300])
            if not m_hist:
                continue
            year = int(m_hist.group(1))
            year_label = str(year)
        else:
            m_hist = re.search(r"\b(18[5-9]\d|19\d\d|200[0-4])\b", raw_t + " " + desc[:300])
            if not m_hist:
                continue
            year = int(m_hist.group(1))
            year_label = str(year)

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=150) or f"National Library of Wales #{pid}"
        lic = clean_str(r.get("lic"), max_len=35) or "CC BY-SA 4.0"
        credit = f"{art} · " if (art and "llyfrgell" not in art.lower() and "national library" not in art.lower()) else ""
        notes = clean_str(f"Wales, UK · {credit}National Library of Wales (NLW) · {lic}", max_len=175)
        seen.add(pid)
        buckets[(round(float(lat), 5), round(float(lng), 5))].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "nlwwales",
        "title": "National Library of Wales — Historic Wales Photography (1868–2004)",
        "shortTitle": "National Library of Wales",
        "badge": "NLW",
        "city": "Cardiff, Aberystwyth, Caerphilly, Snowdonia, Anglesey & Historic Wales",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Images_uploaded_as_part_of_NLW_-_WMUK_collaboration",
        "publisher": "Llyfrgell Genedlaethol Cymru / The National Library of Wales (via Wikimedia Commons)",
        "rights": (
            "Geolocated historical photographs of Wales (1868–2004), including the Geoff Charles photojournalism "
            "archive and Martin Ridley South Wales views from The National Library of Wales, released under CC0, "
            "Public Domain, and CC BY-SA licenses via Wikimedia Commons."
        ),
        "center": [52.40, -3.75],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 102. Bibliothèque de Toulouse — Fonds Eugène Trutat Glass Plates (1858–1910)
# ---------------------------------------------------------------------------
_TRUTAT_NONPHOTO_RE = re.compile(
    r"\b(?:carte|map|plan de|gravure|engraving|dessin|drawing|lithograph|estampe|manuscrit|affiche|poster|"
    r"couverture|frontispice|diplôme|lettre|portrait de studio)\b",
    re.I,
)
_TRUTAT_YEAR_RE = re.compile(r"\b(18[5-9]\d|190\d|1910)\b")


def build_fondstrutat(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[102/102] Building Bibliothèque de Toulouse — Fonds Eugène Trutat Glass Plates (1858–1910)...", flush=True)
    cache_file = (raw_cache / "fondstrutat_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"Fonds Trutat - Bibliothèque municipale de Toulouse" nearcoord:20000km,43.6,1.4',
            "Fonds Eugène Trutat Toulouse",
            max_results=1000,
            use_thumb=False,
            desc_max_len=500,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _NLW_TRAILING_ID_RE.sub("", raw_t).strip(" -,;:")
        desc = str(r.get("desc") or "").strip()
        cats = str(r.get("cats") or "")
        if not raw_t or _TRUTAT_NONPHOTO_RE.search(raw_t) or _TRUTAT_NONPHOTO_RE.search(cats):
            continue

        # Eugène Trutat (1840-1910): ignore 2008-2015 Flickr upload timestamps; parse real 1858-1910 plate date
        raw_dt = re.sub(r"\s*date\s+QS:.*$", "", (r.get("dt") or "").strip(), flags=re.I).strip()
        raw_dt = re.sub(r"^(?:Taken\s+(?:on|in)\s+)", "", raw_dt, flags=re.I).strip()
        is_flickr_ts = bool(re.search(r"\b20\d\d-\d\d-\d\d\s+\d\d:\d\d", raw_dt))
        yr_dt = None if is_flickr_ts else (extract_year(raw_dt) if raw_dt else None)

        m_ty = _TRUTAT_YEAR_RE.search(raw_t)
        m_dy = _TRUTAT_YEAR_RE.search(desc)
        if m_ty:
            year = int(m_ty.group(1))
            year_label = str(year)
        elif yr_dt is not None and 1858 <= yr_dt <= 1910:
            year = yr_dt
            dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
            year_label = dt_clean if (dt_clean and len(dt_clean) <= 20) else str(year)
        elif m_dy:
            year = int(m_dy.group(1))
            year_label = str(year)
        else:
            year = 1890
            year_label = "c. 1880–1910"

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=150) or f"Fonds Trutat #{pid}"
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain"
        lat_f, lng_f = float(lat), float(lng)
        if lat_f > 55.0:
            place_lbl = "Stockholm & Uppsala, Sweden"
        elif lat_f < 41.5 and lng_f > 11.0:
            place_lbl = "Sorrento & Southern Italy"
        else:
            place_lbl = "Toulouse & Pyrenees, France"
        notes = clean_str(
            f"{place_lbl} · Eugène Trutat · Bibliothèque municipale de Toulouse · {lic}",
            max_len=175,
        )
        seen.add(pid)
        buckets[(round(lat_f, 5), round(lng_f, 5))].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "fondstrutat",
        "title": "Bibliothèque de Toulouse — Fonds Eugène Trutat Glass Plates (1858–1910)",
        "shortTitle": "Fonds Trutat Toulouse (1858–1910)",
        "badge": "TRUT",
        "city": "Toulouse, Pyrenees, Ariège, Cantal, Tarn & European Travels",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:Fonds_Trutat_-_Biblioth%C3%A8que_municipale_de_Toulouse",
        "publisher": "Bibliothèque municipale de Toulouse — Fonds Eugène Trutat (via Flickr & Wikimedia Commons)",
        "rights": (
            "Geolocated 19th-century glass-plate photographs (1858–1910) by naturalist and pioneer French photographer "
            "Eugène Trutat across Toulouse, the Pyrenees, Southern France, and European travels, released with no known "
            "copyright restrictions / Public Domain via Bibliothèque municipale de Toulouse and Wikimedia Commons."
        ),
        "center": [43.55, 1.55],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 103. Kansas GIS (DASC / KGS) — Statewide Historic Aerials (1985–2004)
# ---------------------------------------------------------------------------
KANSAS_SERVICES = [
    (
        "ks1985",
        1985,
        "1985",
        "https://services.kgs.ku.edu/arcgis13/rest/services/IMAGERY_STATEWIDE/NHAP_1985_CIR/ImageServer",
        "1985 NHAP Color-Infrared Survey",
    ),
    (
        "ks2002",
        2002,
        "2002",
        "https://services.kansasgis.org/arcgis7/rest/services/IMAGERY_STATEWIDE/Kansas_DOQQ_2002/ImageServer",
        "2002 Statewide B&W DOQQ Orthophoto",
    ),
    (
        "ks2003",
        2003,
        "2003",
        "https://services.kansasgis.org/arcgis7/rest/services/IMAGERY_STATEWIDE/FSA_NAIP_2003/ImageServer",
        "2003 FSA NAIP Statewide Aerial",
    ),
    (
        "ks2004",
        2004,
        "2004",
        "https://services.kansasgis.org/arcgis7/rest/services/IMAGERY_STATEWIDE/FSA_NAIP_2004/ImageServer",
        "2004 FSA NAIP Statewide Aerial",
    ),
]


def _kansas_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 38.75 and lng >= -95.05:
        return "Kansas City & Overland Park"
    if lat >= 38.80 and -96.00 <= lng < -95.05:
        return "Topeka & Lawrence"
    if lat >= 38.95 and -97.10 <= lng < -96.00:
        return "Manhattan & Flint Hills"
    if lat < 38.05 and -97.80 <= lng <= -96.80:
        return "Wichita & South-Central Kansas"
    if lat < 38.10 and lng > -96.00:
        return "Pittsburg & Southeast Kansas"
    if lng < -99.80 and lat < 38.50:
        return "Dodge City & Garden City"
    if lng < -99.00:
        return "Hays & Northwest Kansas"
    if 38.40 <= lat < 39.20 and -98.20 <= lng < -97.10:
        return "Salina & Central Kansas"
    return "Kansas Plains"


def build_kansasaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="103/114",
        slug="kansasaerials",
        title="Kansas GIS (DASC / KGS) — Statewide Historic Aerials (1985–2004)",
        short_title="Kansas Statewide Aerials (1985–2004)",
        badge="KS",
        city="Wichita, Kansas City, Topeka, Lawrence, Manhattan, Salina, Dodge City & Statewide Kansas",
        source_url="https://www.kansasgis.org/",
        page_url="https://www.kansasgis.org/",
        publisher="Kansas Data Access and Support Center (DASC) & Kansas Geological Survey (KU)",
        rights=(
            "Statewide historical aerial surveys across Kansas (1985 NHAP color-infrared, 2002 USGS B&W DOQQs, "
            "and 2003–2004 FSA NAIP imagery), published openly by Kansas DASC and the Kansas Geological Survey."
        ),
        center=[38.50, -98.35],
        zoom=7,
        base_url="https://services.kansasgis.org/arcgis7/rest/services/IMAGERY_STATEWIDE",
        services=KANSAS_SERVICES,
        lat_bounds=(36.90, 40.10),
        lng_bounds=(-102.20, -94.50),
        region_fn=_kansas_region,
        notes_suffix="Kansas, USA · Kansas GIS (DASC / KGS Open Data)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 104. University of Idaho Library (INSIDE Idaho) — Statewide Historic Aerials (1938–2004)
# ---------------------------------------------------------------------------
IDAHO_BASE = "https://insideidaho.org/arcgis/rest/services/imagery"
IDAHO_SERVICES = [
    ("id38t", 1938, "1938–1939", "treasurevalley_19381939", "1938–1939 Treasure Valley Historic Aerial"),
    ("id38p", 1943, "1938–1949", "payettevalley_193819431949", "1938–1949 Payette Valley Historic Aerial"),
    ("id64b", 1965, "1964–1966", "blackfootriverarea_19641966", "1964–1966 Blackfoot River Historic Aerial"),
    ("id92", 1992, "1992", "multilocation_doq_1992", "1992 Idaho USGS DOQ Survey"),
    ("id923", 1992, "1992–1993", "multilocation_doq_19921993", "1992–1993 Idaho USGS DOQ Survey"),
    ("id924", 1993, "1992–1994", "multilocation_doq_19921994", "1992–1994 Idaho USGS DOQ Survey"),
    ("id925", 1994, "1992–1995", "multilocation_doq_19921995", "1992–1995 Idaho USGS DOQ Survey"),
    ("id927", 1995, "1992–1997", "multilocation_doq_19921997", "1992–1997 Idaho USGS DOQ Survey"),
    ("id94t", 1994, "1994", "treasurevalley_1994", "1994 Treasure Valley Aerial Survey"),
    ("id96", 1996, "1996", "multilocation_doq_1996", "1996 Idaho USGS DOQ Survey"),
    ("id97p", 1997, "1997", "payettevalley_1997", "1997 Payette Valley Aerial Survey"),
    ("id978", 1998, "1997–1998", "multilocation_doq_19971998", "1997–1998 Idaho USGS DOQ Survey"),
    ("id979", 1998, "1997–1999", "multilocation_doq_199719981999", "1997–1999 Idaho USGS DOQ Survey"),
    ("id970", 1999, "1997–2000", "multilocation_doq_1997199819992000", "1997–2000 Idaho USGS DOQ Survey"),
    ("id981", 1999, "1998–2001", "multilocation_doq_1998199920002001", "1998–2001 Idaho USGS DOQ Survey"),
    ("id00t", 2000, "2000", "treasurevalley_2000", "2000 Treasure Valley Aerial Survey"),
    ("id03b", 2003, "2003", "boise_2003", "2003 Boise Metropolitan Aerial"),
    ("id03s", 2003, "2003", "southeastidaho_2003", "2003 Southeast Idaho Aerial"),
    ("id04", 2004, "2004", "idaho_2004", "2004 Statewide NAIP Aerial"),
]


def _idaho_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 47.40:
        return "Coeur d'Alene & North Idaho Panhandle"
    if lat >= 46.20:
        return "Moscow & Lewiston Palouse"
    if 43.25 <= lat <= 44.10 and lng <= -115.65:
        return "Boise & Treasure Valley"
    if 44.10 < lat <= 45.20 and lng <= -115.70:
        return "Payette Valley & McCall"
    if lat < 43.10 and -115.40 <= lng <= -113.40:
        return "Twin Falls & Magic Valley"
    if lat >= 43.15 and lng >= -112.90:
        return "Idaho Falls & Upper Snake River"
    if lat < 43.15 and lng >= -113.10:
        return "Pocatello & Southeast Idaho"
    return "Sawtooth & Central Idaho"


def build_idahoaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="104/114",
        slug="idahoaerials",
        title="University of Idaho Library (INSIDE Idaho) — Statewide Historic Aerials (1938–2004)",
        short_title="INSIDE Idaho Aerials (1938–2004)",
        badge="ID",
        city="Boise, Treasure Valley, Payette Valley, Coeur d'Alene, Idaho Falls, Pocatello & Statewide Idaho",
        source_url="https://insideidaho.org/",
        page_url="https://insideidaho.org/",
        publisher="University of Idaho Library — INSIDE Idaho Geospatial Data Clearinghouse",
        rights=(
            "Historic aerial surveys across Idaho (1938–1949 Treasure & Payette Valleys, 1964–1966 Blackfoot River, "
            "1992–2001 statewide USGS DOQs, and 2003–2004 Boise/statewide surveys), served openly by University of Idaho Library."
        ),
        center=[44.50, -114.50],
        zoom=6,
        base_url=IDAHO_BASE,
        services=IDAHO_SERVICES,
        lat_bounds=(41.90, 49.10),
        lng_bounds=(-117.40, -110.90),
        region_fn=_idaho_region,
        notes_suffix="Idaho, USA · INSIDE Idaho / University of Idaho Library",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 105. Montana State Library — 1990s Statewide Orthophoto Quads (DOQQ)
# ---------------------------------------------------------------------------
MONTANA90_BASE = "https://gisservice.mt.gov/arcgis/rest/services/MSL"
MONTANA90_SERVICES = [
    ("mt90", 1995, "1990s", "DOQQ_1990s", "1990s USGS Statewide B&W DOQQ Orthophoto"),
]


def _montana90_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 47.95 and lng <= -113.30:
        return "Kalispell & Glacier Country"
    if 46.55 <= lat < 47.95 and lng <= -113.20:
        return "Missoula & Bitterroot Valley"
    if 45.35 <= lat < 46.55 and -113.20 <= lng <= -110.30:
        return "Bozeman, Butte & Helena"
    if lat >= 47.10 and -112.50 <= lng <= -109.70:
        return "Great Falls & North-Central Montana"
    if lat < 46.40 and -109.70 <= lng <= -107.20:
        return "Billings & Yellowstone Valley"
    if lng > -107.20:
        return "Miles City, Glendive & Eastern Montana"
    return "Big Sky Country, Montana"


def build_montana1990s(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="105/114",
        slug="montana1990s",
        title="Montana State Library — 1990s Statewide Orthophoto Quads (DOQQ)",
        short_title="Montana 1990s DOQQ Aerials",
        badge="MT90",
        city="Billings, Missoula, Bozeman, Helena, Great Falls, Kalispell & Statewide Montana",
        source_url="https://msl.mt.gov/geoinfo/",
        page_url="https://msl.mt.gov/geoinfo/",
        publisher="Montana State Library — Geographic Information Services (MSL / USGS)",
        rights=(
            "1990s statewide USGS 1-meter black-and-white Digital Orthophoto Quarter Quads (DOQQs) across Montana, "
            "published in the Public Domain by the Montana State Library."
        ),
        center=[46.90, -109.70],
        zoom=6,
        base_url=MONTANA90_BASE,
        services=MONTANA90_SERVICES,
        lat_bounds=(44.20, 49.10),
        lng_bounds=(-116.20, -103.90),
        region_fn=_montana90_region,
        notes_suffix="Montana, USA · Montana State Library (Public Domain USGS DOQQ)",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 106. City of Mississauga — Historic Aerial Photography (1954–2003, Canada)
# ---------------------------------------------------------------------------
MISSISSAUGA_BASE = "https://exwai.maps.mississauga.ca/img/rest/services/Imagery"
MISSISSAUGA_SERVICES = [
    ("ms1954", 1954, "1954", "1954_Aerial_Imagery", "1954 Historic B&W Aerial Survey"),
    ("ms1966", 1966, "1966", "1966_Aerial_Imagery", "1966 Historic B&W Aerial Survey"),
    ("ms1975", 1975, "1975", "1975_Aerial_Imagery", "1975 Historic B&W Aerial Survey"),
    ("ms1980", 1980, "1980", "1980_Aerial_Imagery", "1980 Historic B&W Aerial Survey"),
    ("ms1985", 1985, "1985", "1985_Aerial_Imagery", "1985 Historic B&W Aerial Survey"),
    ("ms1989", 1989, "1989", "1989_Aerial_Imagery", "1989 Historic Aerial Survey"),
    ("ms1995", 1995, "1995", "1995_Aerial_Imagery", "1995 Historic Aerial Survey"),
    ("ms2000", 2000, "2000", "2000_Aerial_Imagery", "2000 Municipal Orthoimagery"),
    ("ms2002", 2002, "2002", "2002_Aerial_Imagery", "2002 Municipal Orthoimagery"),
    ("ms2003", 2003, "2003", "2003_Aerial_Imagery", "2003 Municipal Orthoimagery"),
]


def _mississauga_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 43.67 and lng >= -79.67:
        return "Pearson Airport & Malton"
    if lat >= 43.62 and lng <= -79.68:
        return "Streetsville & Meadowvale"
    if lat <= 43.56 and lng >= -79.62:
        return "Port Credit & Lakeview"
    if lat <= 43.56 and lng < -79.62:
        return "Clarkson & Lorne Park"
    if 43.57 <= lat <= 43.62 and -79.67 <= lng <= -79.60:
        return "Mississauga City Centre & Cooksville"
    return "Mississauga, Ontario"


def build_mississaugaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="106/114",
        slug="mississaugaaerials",
        title="City of Mississauga — Historic Aerial Photography (1954–2003)",
        short_title="Mississauga Aerials (1954–2003)",
        badge="MISS",
        city="Port Credit, Streetsville, Meadowvale, Cooksville, Pearson Airport & Mississauga, ON, Canada",
        source_url="https://data.mississauga.ca/",
        page_url="https://data.mississauga.ca/",
        publisher="City of Mississauga — Open Data & Geomatics (Ontario, Canada)",
        rights=(
            "Ten municipal aerial photography surveys (1954, 1966, 1975, 1980, 1985, 1989, 1995, 2000, 2002, 2003) "
            "documenting the transformation of Toronto Township into Mississauga, published under the City of Mississauga Open Data Licence."
        ),
        center=[43.59, -79.64],
        zoom=11,
        base_url=MISSISSAUGA_BASE,
        services=MISSISSAUGA_SERVICES,
        lat_bounds=(43.48, 43.78),
        lng_bounds=(-79.86, -79.50),
        region_fn=_mississauga_region,
        notes_suffix="Mississauga, Ontario, Canada · City of Mississauga Open Data",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 107. Washington State Geospatial Portal (WaTech) — Historic Aerials (2002–2004)
# ---------------------------------------------------------------------------
WATECH_BASE = "https://imagery-public.watech.wa.gov/arcgis/rest/services"
WATECH_SERVICES = [
    ("wa2002sn", 2002, "2002", "County/SnohomishCo_2002_1ft_color_wsps_83h_img", "2002 Snohomish County 1ft Color Aerial"),
    ("wa2002ww", 2002, "2002", "County/WallaWalla_2002_12in_color_wsps_83h_img", "2002 Walla Walla County 1ft Color Aerial"),
    ("wa2004sj", 2004, "2004", "County/SanJuanCo_2004_18in_color_wsps_83h_img", "2004 San Juan Islands 18in Color Aerial"),
]


def _washington_region(lat: float, lng: float, rk: str) -> str:
    if rk == "wa2004sj" or (lat >= 48.38 and -123.30 <= lng <= -122.70):
        return "San Juan Islands"
    if rk == "wa2002sn" or (47.77 <= lat <= 48.32 and -122.45 <= lng <= -121.00):
        return "Everett & Snohomish County"
    if rk == "wa2002ww" or (lat <= 46.45 and -119.15 <= lng <= -117.90):
        return "Walla Walla Valley"
    return "Washington State"


def build_washingtonaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="107/114",
        slug="washingtonaerials",
        title="Washington State Geospatial Portal (WaTech) — Historic Aerials (2002–2004)",
        short_title="Washington State Aerials (2002–2004)",
        badge="WA",
        city="Everett, Snohomish County, San Juan Islands & Walla Walla Valley, WA",
        source_url="https://geo.wa.gov/",
        page_url="https://geo.wa.gov/",
        publisher="Washington State Technology Solutions (WaTech) — Geospatial Open Data Portal",
        rights=(
            "High-resolution historical county aerial orthophotos across Washington State (2002 Snohomish County 1ft "
            "color, 2002 Walla Walla Valley 1ft color, and 2004 San Juan Islands 18in color), published openly via geo.wa.gov."
        ),
        center=[47.45, -120.70],
        zoom=7,
        base_url=WATECH_BASE,
        services=WATECH_SERVICES,
        lat_bounds=(45.45, 49.08),
        lng_bounds=(-124.85, -116.85),
        region_fn=_washington_region,
        notes_suffix="Washington, USA · WaTech Geospatial Open Data",
        page_size=50,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 108. University of Virginia Library — Charlottesville & Albemarle Aerials (1937–1996)
# ---------------------------------------------------------------------------
UVA_BASE = "https://geoportal.lib.virginia.edu/arcgis/rest/services/Aerials"
UVA_SERVICES = [
    ("uva1937", 1937, "1937", "Aerials_1937", "1937 Historic B&W Aerial Survey"),
    ("uva1957", 1957, "1957", "Aerials_1957", "1957 Historic B&W Aerial Survey"),
    ("uva1966", 1966, "1966", "Aerials_1966", "1966 Historic B&W Aerial Survey"),
    ("uva1974", 1974, "1974", "Aerials_1974", "1974 Historic B&W Aerial Survey"),
    ("uva1980", 1980, "1980", "Aerials_1980", "1980 Historic Aerial Survey"),
    ("uva1990", 1990, "1990", "Aerials_1990", "1990 Historic Aerial Survey"),
    ("uva1996", 1996, "1996", "Aerials_1996", "1996 Historic Aerial Survey"),
]


def _uva_region(lat: float, lng: float, _rk: str) -> str:
    if 37.98 <= lat <= 38.09 and -78.55 <= lng <= -78.42:
        return "Charlottesville & UVA Grounds"
    if lat < 37.98 and lng >= -78.55:
        return "Monticello & Scottsville"
    if lng < -78.60:
        return "Crozet & Blue Ridge Foothills"
    if lat >= 38.12:
        return "Earlysville & Northern Albemarle"
    return "Albemarle County, Virginia"


def build_uvaalbemarle(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="108/114",
        slug="uvaalbemarle",
        title="University of Virginia Library — Charlottesville & Albemarle Aerials (1937–1996)",
        short_title="UVA Albemarle Aerials (1937–1996)",
        badge="UVA",
        city="Charlottesville, UVA Grounds, Monticello, Crozet, Scottsville & Albemarle County, VA",
        source_url="https://geoportal.lib.virginia.edu/",
        page_url="https://geoportal.lib.virginia.edu/",
        publisher="University of Virginia Library — Scholars' Lab / Geospatial Data Portal",
        rights=(
            "Seven historic aerial surveys (1937, 1957, 1966, 1974, 1980, 1990, 1996) covering Charlottesville, "
            "the University of Virginia, Monticello, and Albemarle County, openly served by UVA Library."
        ),
        center=[38.03, -78.49],
        zoom=10,
        base_url=UVA_BASE,
        services=UVA_SERVICES,
        lat_bounds=(37.70, 38.35),
        lng_bounds=(-78.90, -78.15),
        region_fn=_uva_region,
        notes_suffix="Albemarle County, Virginia, USA · University of Virginia Library",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 109. Carver County GIS — Twin Cities West Historic Aerials (1937–2002)
# ---------------------------------------------------------------------------
CARVER_BASE = "https://gis.co.carver.mn.us/arcgis_ea/rest/services/OpenAccess"
CARVER_SERVICES = [
    ("cv1937", 1937, "1937", "CC_Imagery_1937", "1937 USDA Historic B&W Aerial Survey"),
    ("cv1969", 1969, "1969", "CC_Imagery_1969", "1969 Historic B&W Aerial Survey"),
    ("cv1979", 1979, "1979", "CC_Imagery_1979", "1979 Historic B&W Aerial Survey"),
    ("cv1991", 1991, "1991", "CC_Imagery_1991", "1991 Historic Aerial Survey"),
    ("cv1997", 1997, "1997", "CC_Imagery_1997", "1997 Historic Aerial Survey"),
    ("cv2000", 2000, "2000", "CC_Imagery_2000", "2000 Countywide Orthoimagery"),
    ("cv2002", 2002, "2002", "CC_Imagery_2002", "2002 Countywide Orthoimagery"),
]


def _carver_region(lat: float, lng: float, _rk: str) -> str:
    if lng >= -93.64 and lat >= 44.82:
        return "Chanhassen & Victoria"
    if lng >= -93.66 and lat < 44.82:
        return "Chaska & Carver"
    if 44.80 <= lat <= 44.92 and -93.85 <= lng < -93.66:
        return "Waconia & Lake Waconia"
    if lat >= 44.90 and lng < -93.75:
        return "Watertown & Mayer"
    return "Norwood Young America & Carver County"


def build_carvermnaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="109/114",
        slug="carvermnaerials",
        title="Carver County GIS — Twin Cities West Historic Aerials (1937–2002)",
        short_title="Carver County MN Aerials (1937–2002)",
        badge="CARV",
        city="Chaska, Chanhassen, Waconia, Victoria, Watertown & Carver County, MN",
        source_url="https://data-carver.opendata.arcgis.com/",
        page_url="https://data-carver.opendata.arcgis.com/",
        publisher="Carver County, Minnesota — Geographic Information Systems (Open Access)",
        rights=(
            "Seven historic aerial surveys (1937, 1969, 1979, 1991, 1997, 2000, 2002) covering western Twin Cities "
            "and the Minnesota River Valley, published as open public data by Carver County GIS."
        ),
        center=[44.82, -93.79],
        zoom=10,
        base_url=CARVER_BASE,
        services=CARVER_SERVICES,
        lat_bounds=(44.60, 45.02),
        lng_bounds=(-94.08, -93.48),
        region_fn=_carver_region,
        notes_suffix="Carver County, Minnesota, USA · Carver County GIS (Open Data)",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 110. State Library of New South Wales — Historic Sydney & NSW Photography (1845–2004)
# ---------------------------------------------------------------------------
_SLNSW_NONPHOTO_RE = re.compile(
    r"\b(?:painting|watercolour|watercolor|oil on canvas|drawing|sketch|lithograph|engraving|etching|woodcut|"
    r"aquatint|manuscript|diary|journal|letter |map of|plan of|chart of|subdivision plan|poster|broadside|"
    r"cartoon|caricature|illustration|book cover|title page|frontispiece|sheet music|medal|coin|stamp|"
    r"blueprint|architectural drawing|coat of arms|emblem)\b",
    re.I,
)
_SLNSW_TRAILING_ID_RE = re.compile(r"\s*\((?:SLNSW|FL\d+|\d{5,12})\)\s*$", re.I)


def _slnsw_place(lat: float, lng: float) -> str:
    if -34.05 <= lat <= -33.70 and 151.05 <= lng <= 151.35:
        return "Sydney Harbour & CBD, NSW"
    if -34.10 <= lat <= -33.65 and 150.65 <= lng < 151.05:
        return "Parramatta & Western Sydney, NSW"
    if -33.90 <= lat <= -33.40 and 150.00 <= lng < 150.65:
        return "Blue Mountains, NSW"
    if -33.20 <= lat <= -32.60 and 151.30 <= lng <= 152.00:
        return "Newcastle & Hunter Valley, NSW"
    if -34.70 <= lat < -34.05 and 150.60 <= lng <= 151.15:
        return "Wollongong & Illawarra, NSW"
    if -37.60 <= lat <= -28.10 and 140.90 <= lng <= 153.70:
        return "New South Wales, Australia"
    if -44.0 <= lat <= -9.0 and 112.0 <= lng <= 180.0:
        return "Australia & Pacific"
    return "International Views (SLNSW)"


def build_slnsw(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[110/114] Building State Library of New South Wales — Historic Sydney & NSW Photography (1845–2004)...", flush=True)
    cache_file = (raw_cache / "slnsw_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = _fetch_commons_search(
            'filetype:bitmap deepcategory:"State Library of New South Wales" nearcoord:20000km,-33.8,151.2',
            "State Library of New South Wales",
            max_results=2000,
            use_thumb=False,
            desc_max_len=500,
        )
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _SLNSW_TRAILING_ID_RE.sub("", raw_t).strip(" -,;:")
        raw_t = re.sub(r"\s*[-–—]\s*SLNSW\s*$", "", raw_t, flags=re.I).strip()
        raw_t = re.sub(r"^SLNSW\s+FL\d+\s*", "", raw_t, flags=re.I).strip(" -,;:")
        desc = str(r.get("desc") or "").strip()
        cats = str(r.get("cats") or "")
        art = clean_str(r.get("art"), max_len=65)
        if not raw_t or _SLNSW_NONPHOTO_RE.search(raw_t) or _SLNSW_NONPHOTO_RE.search(cats) or _SLNSW_NONPHOTO_RE.search(desc[:240]):
            continue

        raw_dt = re.sub(r"\s*date\s+QS:.*$", "", (r.get("dt") or "").strip(), flags=re.I).strip()
        raw_dt = re.sub(r"^(?:Taken\s+(?:on|in)\s+|Photographed\s+(?:in|on)\s+)", "", raw_dt, flags=re.I).strip()
        is_modern_exif = bool(re.search(r"\b20\d\d[-/]\d\d[-/]\d\d\s+\d\d:\d\d", raw_dt))
        yr_dt = None if is_modern_exif else (extract_year(raw_dt) if raw_dt else None)

        year = None
        year_label = None
        if yr_dt is not None and 1845 <= yr_dt <= 2004:
            year = yr_dt
            dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
            year_label = dt_clean if (dt_clean and len(dt_clean) <= 22) else str(year)
        elif yr_dt is not None and yr_dt >= 2005:
            continue
        else:
            m_hist = re.search(r"\b(18[4-9]\d|19\d\d|200[0-4])\b", raw_t + " " + desc[:300])
            if not m_hist:
                continue
            year = int(m_hist.group(1))
            year_label = str(year)

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed

        title = clean_str(raw_t, max_len=150) or f"State Library of NSW #{pid}"
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain"
        credit = f"{art} · " if (art and "state library" not in art.lower() and "unknown" not in art.lower()) else ""
        lat_f, lng_f = float(lat), float(lng)
        lat_r, lng_r = round(lat_f, 5), round(lng_f, 5)
        # Skip generic Sydney CBD bulk-geocoded centroid (-33.87077, 151.20724) to preserve street-level precision
        if abs(lat_r - (-33.87077)) < 0.0001 and abs(lng_r - 151.20724) < 0.0001:
            continue
        place_lbl = _slnsw_place(lat_f, lng_f)
        notes = clean_str(f"{place_lbl} · {credit}State Library of New South Wales · {lic}", max_len=175)
        seen.add(pid)
        buckets[(lat_r, lng_r)].append(
            [pid, title, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "slnsw",
        "title": "State Library of New South Wales — Historic Sydney & NSW Photography (1845–2004)",
        "shortTitle": "State Library of NSW",
        "badge": "SLNSW",
        "city": "Sydney, Parramatta, Newcastle, Blue Mountains, Wollongong & Historic New South Wales, Australia",
        "sourceUrl": "https://commons.wikimedia.org/wiki/Category:State_Library_of_New_South_Wales",
        "publisher": "State Library of New South Wales (Mitchell Library, via Wikimedia Commons)",
        "rights": (
            "Geolocated historical photographs of Sydney, Sydney Harbour Bridge, and New South Wales (1845–2004) "
            "from the State Library of New South Wales collections, released in the Public Domain / No Known "
            "Copyright Restrictions via Wikimedia Commons."
        ),
        "center": [-33.86, 151.20],
        "zoom": 9,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 111. Will County GIS — South Chicagoland Historic Aerials (1975–1995)
# ---------------------------------------------------------------------------
WILL_BASE = "https://gis.willcountyillinois.com/image/rest/services/Orthoimagery"
WILL_SERVICES = [
    ("wc1975", 1975, "1975", "AerialBW1975_FT", "1975 Historic B&W Aerial Survey"),
    ("wc1980", 1980, "1980", "AerialBW1980_FT", "1980 Historic B&W Aerial Survey"),
    ("wc1985", 1985, "1985", "AerialBW1985_FT", "1985 Historic B&W Aerial Survey"),
    ("wc1990", 1990, "1990", "AerialBW1990_FT", "1990 Historic B&W Aerial Survey"),
    ("wc1995", 1995, "1995", "AerialBW1995_FT", "1995 Historic B&W Aerial Survey"),
]


def _will_region(lat: float, lng: float, _rk: str) -> str:
    if lat >= 41.62 and lng <= -88.02:
        return "Bolingbrook, Plainfield & Romeoville"
    if lat >= 41.57 and lng > -88.02:
        return "Lockport, Homer Glen & Mokena"
    if 41.45 <= lat < 41.62 and -88.20 <= lng <= -87.95:
        return "Joliet & Des Plaines River"
    if lat < 41.45 and lng <= -88.00:
        return "Wilmington & Braidwood"
    if lng > -87.85:
        return "Frankfort, Monee & Crete"
    return "Will County, Illinois"


def build_willcountyil(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="111/114",
        slug="willcountyil",
        title="Will County GIS — South Chicagoland Historic Aerials (1975–1995)",
        short_title="Will County IL Aerials (1975–1995)",
        badge="WILL",
        city="Joliet, Bolingbrook, Plainfield, Lockport, Romeoville, Frankfort & Will County, IL",
        source_url="https://gis.willcountyillinois.com/",
        page_url="https://gis.willcountyillinois.com/",
        publisher="Will County, Illinois — Geographic Information Systems Division",
        rights=(
            "Five countywide black-and-white historical aerial photography surveys (1975, 1980, 1985, 1990, 1995) "
            "across Joliet and southern suburban Chicagoland, published openly by Will County GIS."
        ),
        center=[41.45, -87.98],
        zoom=10,
        base_url=WILL_BASE,
        services=WILL_SERVICES,
        lat_bounds=(41.15, 41.75),
        lng_bounds=(-88.35, -87.48),
        region_fn=_will_region,
        notes_suffix="Will County, Illinois, USA · Will County GIS (Open County Data)",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 112. City of Raleigh / Wake County GIS — Research Triangle Historic Aerials (1981–2004)
# ---------------------------------------------------------------------------
RALEIGH_BASE = "https://maps.raleighnc.gov/images/rest/services"
RALEIGH_SERVICES = [
    ("ral1981", 1981, "1981", "Orthos1981", "1981 Historic B&W Aerial Survey"),
    ("ral1988", 1988, "1988", "Orthos1988", "1988 Historic B&W Aerial Survey"),
    ("ral2004", 2004, "2004", "Orthos2004", "2004 High-Resolution Color Orthoimagery"),
]


def _raleigh_region(lat: float, lng: float, _rk: str) -> str:
    if 35.75 <= lat <= 35.84 and -78.70 <= lng <= -78.58:
        return "Downtown Raleigh & NC State"
    if lat >= 35.84 and lng >= -78.60:
        return "Wake Forest & North Raleigh"
    if lat >= 35.84 and lng < -78.60:
        return "RDU Airport & Northwest Raleigh"
    if 35.70 <= lat < 35.84 and lng < -78.70:
        return "Cary, Apex & Morrisville"
    if lat < 35.72 and lng >= -78.70:
        return "Garner & Fuquay-Varina"
    if lng > -78.52:
        return "Knightdale, Wendell & Zebulon"
    return "Wake County, North Carolina"


def build_raleighnc(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="112/114",
        slug="raleighnc",
        title="City of Raleigh / Wake County GIS — Research Triangle Historic Aerials (1981–2004)",
        short_title="Raleigh & Wake County Aerials (1981–2004)",
        badge="RAL",
        city="Raleigh, Cary, Apex, Wake Forest, Garner, Morrisville & Wake County, NC",
        source_url="https://maps.raleighnc.gov/images/rest/services",
        page_url="https://data-ral.opendata.arcgis.com/",
        publisher="City of Raleigh & Wake County GIS (North Carolina Open Data)",
        rights=(
            "Three countywide historical aerial orthophoto surveys (1981 B&W, 1988 B&W, and 2004 color) "
            "capturing Raleigh and Wake County's Research Triangle growth, published openly by City of Raleigh GIS."
        ),
        center=[35.79, -78.64],
        zoom=10,
        base_url=RALEIGH_BASE,
        services=RALEIGH_SERVICES,
        lat_bounds=(35.50, 36.10),
        lng_bounds=(-79.00, -78.20),
        region_fn=_raleigh_region,
        notes_suffix="Wake County, North Carolina, USA · City of Raleigh Open GIS",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 113. Orléans Métropole Archives — WWII & Historic Orléans Photography (1936–1944, France)
# ---------------------------------------------------------------------------
ORLEANS_FS = "https://mapo.orleans-metropole.fr/arcgis/rest/services/Portal/projets_geomatique/FeatureServer/106"


def build_orleansarchives(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[113/114] Building Orléans Métropole Archives — WWII & Historic Orléans Photography (1936–1944)...", flush=True)
    cache_file = (raw_cache / "orleansarchives_raw.json") if raw_cache else None
    att_cache_file = (raw_cache / "orleansarchives_atts.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        features = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        qurl = f"{ORLEANS_FS}/query?where=1%3D1&outFields=*&outSR=4326&f=json&resultRecordCount=1000"
        data = json.loads(fetch_bytes(qurl, timeout=45).decode("utf-8"))
        features = data.get("features") or []
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(features, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    if att_cache_file and att_cache_file.exists():
        att_by_oid = json.loads(att_cache_file.read_text(encoding="utf-8"))
    else:
        all_oids = [str(f["attributes"]["OBJECTID"]) for f in features if (f.get("attributes") or {}).get("OBJECTID")]
        aurl = f"{ORLEANS_FS}/queryAttachments?objectIds={','.join(all_oids)}&f=json"
        adata = json.loads(fetch_bytes(aurl, timeout=45).decode("utf-8"))
        att_by_oid = {}
        for grp in adata.get("attachmentGroups") or []:
            p_oid = str(grp.get("parentObjectId") or "")
            imgs = [
                str(ai["id"])
                for ai in (grp.get("attachmentInfos") or [])
                if str(ai.get("contentType") or "").lower().startswith("image/") and int(ai.get("size") or 0) > 2000
            ]
            if p_oid and imgs:
                att_by_oid[p_oid] = imgs
        if att_cache_file:
            att_cache_file.parent.mkdir(parents=True, exist_ok=True)
            att_cache_file.write_text(json.dumps(att_by_oid, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for feat in features:
        attrs = feat.get("attributes") or {}
        geom = feat.get("geometry") or {}
        lng, lat = geom.get("x"), geom.get("y")
        if lat is None or lng is None:
            continue
        lat_f, lng_f = round(float(lat), 5), round(float(lng), 5)
        if not (47.75 <= lat_f <= 48.05 and 1.75 <= lng_f <= 2.15):
            continue

        f_oid = str(attrs.get("OBJECTID") or "")
        att_ids = att_by_oid.get(f_oid) or []
        if not att_ids:
            continue

        annee_raw = str(attrs.get("ANNEE") or "").strip()
        leg = str(attrs.get("LEG") or "").strip()
        # Exclude 1936 civil-defense shelter floor plans and handwritten basement inventories (Cave/Carrière/Tranchée)
        if leg in {"Cave", "Carrière", "Tranchée"}:
            continue
        nom = str(attrs.get("NOM") or "").strip().rstrip(".")
        comm = str(attrs.get("COMMENTAIRE") or "").strip()

        # Determine historical year strictly <= 2004
        year = None
        year_label = None
        if annee_raw:
            m_a = re.search(r"\b(19\d\d|20\d\d)\b", annee_raw)
            if m_a:
                yr_cand = int(m_a.group(1))
                if yr_cand > 2004:
                    continue
                year = yr_cand
                year_label = str(year)
        if year is None:
            if "1944" in leg or "américaine" in leg.lower():
                year = 1944
                year_label = "1944"
            elif "1941-1944" in leg:
                year = 1942
                year_label = "1941–1944"
            elif "1940" in leg or "allemande" in leg.lower() or "remblai" in leg.lower():
                year = 1940
                year_label = "1940"
            else:
                m_c = re.search(r"\b(19[0-4]\d)\b", comm)
                if m_c:
                    year = int(m_c.group(1))
                    year_label = str(year)
                else:
                    year = 1940
                    year_label = "1940–1944"

        if not nom:
            if "américaine" in leg.lower():
                base_title = "Libération d'Orléans — Troupes américaines"
            elif leg:
                base_title = f"{leg} — Orléans"
            else:
                base_title = "Orléans pendant la Seconde Guerre mondiale"
        else:
            base_title = nom

        theme = leg or "Archives photographiques"
        comm_clean = re.sub(r"\s+", " ", comm).strip()
        comm_bit = f"{comm_clean[:100].rstrip(' .,;')} · " if comm_clean else ""
        notes = clean_str(
            f"Orléans, Loiret, France · {theme} · {comm_bit}Archives municipales et métropolitaines d'Orléans",
            max_len=175,
        )

        for idx, att_id in enumerate(att_ids, start=1):
            pid = f"orl_{f_oid}_{att_id}"
            if pid in seen:
                continue
            seen.add(pid)
            title = clean_str(f"{base_title} (vue {idx})" if len(att_ids) > 1 else base_title, max_len=140)
            img_key = f"{f_oid}|{att_id}"
            buckets[(lat_f, lng_f)].append(
                [pid, title, year_label, year, notes, 1200, 900, img_key, "default", None]
            )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "orleansarchives",
        "title": "Orléans Métropole Archives — WWII Orléans Photography (1940–1944)",
        "shortTitle": "Orléans WWII Archives (1940–1944)",
        "badge": "ORL",
        "city": "Place du Martroi, Rue Royale, Pont George-V, Gare des Aubrais & Orléans, France",
        "sourceUrl": "https://archives.orleans-metropole.fr/",
        "publisher": "Archives municipales et métropolitaines d'Orléans (Orléans Métropole Open GIS)",
        "rights": (
            "Geolocated World War II archival street photographs of Orléans (1940–1944), documenting the June 1940 "
            "Battle of Orléans, ruins and reconstruction, 1944 Allied bombings, and the August 1944 Liberation, "
            "published openly by Orléans Métropole."
        ),
        "center": [47.902, 1.906],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{ORLEANS_FS}/{{v0}}/attachments/{{v1}}",
                "preview": f"{ORLEANS_FS}/{{v0}}/attachments/{{v1}}",
                "full": f"{ORLEANS_FS}/{{v0}}/attachments/{{v1}}",
                "page": "https://archives.orleans-metropole.fr/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 114. St. Louis County, Minnesota — 1939 Duluth, Iron Range & Boundary Waters Aerials
# ---------------------------------------------------------------------------
STLOUISMN_BASE = "https://gis.stlouiscountymn.gov/portal/sharing/servers/ec3d8d2fcb434522a6495350bd495c8b/rest/services/GeneralUse"
STLOUISMN_SERVICES = [
    ("slm1939", 1939, "1939", "Imagery1939", "1939 USDA Historic B&W Aerial Survey"),
]


def _stlouismn_region(lat: float, lng: float, _rk: str) -> str:
    if lat <= 46.92 and lng >= -92.35:
        return "Duluth & Lake Superior North Shore"
    if lat <= 47.05 and lng < -92.35:
        return "Floodwood & Southern St. Louis County"
    if 47.25 <= lat <= 47.65 and lng <= -92.75:
        return "Hibbing, Chisholm & Western Iron Range"
    if 47.35 <= lat <= 47.68 and lng > -92.75:
        return "Virginia, Eveleth & Central Iron Range"
    if lat >= 47.75 and lng >= -92.25:
        return "Ely & Boundary Waters Canoe Area"
    if lat >= 48.10:
        return "Voyageurs National Park & Rainy Lake"
    return "Lake Vermilion & Arrowhead Region, MN"


def build_stlouismn1939(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="114/114",
        slug="stlouismn1939",
        title="St. Louis County, Minnesota — 1939 Duluth & Iron Range Historic Aerials",
        short_title="St. Louis County MN 1939 Aerials",
        badge="DUL",
        city="Duluth, Hibbing, Virginia, Ely, Lake Vermilion, Mesabi Iron Range & Voyageurs, MN",
        source_url="https://gis.stlouiscountymn.gov/portal/sharing/servers/ec3d8d2fcb434522a6495350bd495c8b/rest/services/GeneralUse/Imagery1939/ImageServer",
        page_url="https://www.stlouiscountymn.gov/departments-a-z/planning-development/gis",
        publisher="St. Louis County, Minnesota — GIS & Land Records (1939 USDA Survey)",
        rights=(
            "1939 Depression-era USDA black-and-white historical aerial film frames covering Duluth, the Mesabi "
            "Iron Range, Lake Vermilion, Ely, and Voyageurs National Park, served openly by St. Louis County GIS."
        ),
        center=[47.55, -92.45],
        zoom=8,
        base_url=STLOUISMN_BASE,
        services=STLOUISMN_SERVICES,
        lat_bounds=(46.60, 48.70),
        lng_bounds=(-93.20, -91.70),
        region_fn=_stlouismn_region,
        notes_suffix="St. Louis County, Minnesota, USA · St. Louis County GIS (1939 USDA)",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# Reusable Wikimedia Commons GLAM street-level historical archive builder
# ---------------------------------------------------------------------------
_GLAM_NONPHOTO_RE = re.compile(
    r"\b(?:painting|watercolour|watercolor|engraving|lithograph|etching|woodcut|"
    r"sketch|drawing|blueprint|floor\s*plan|site\s*plan|survey\s*plan|map\s+of|cadastral|"
    r"coat\s+of\s+arms|crest|logo|herbarium|specimen|microscope|scan-a-thon|"
    r"edit-a-thon|wikiproject|wikimeetup|manuscript|charter|title\s+page|"
    r"book\s+cover|poster|advertisement|diagram|chart|medal|coin\s+obverse|"
    r"stained\s+glass\s+detail|anatomical\s+pathology|botanical\s+collection|"
    r"portrait\s+of\s+a\s+painting|grafik|zeichnung|kupferstich|holzschnitt|gem[aä]lde|"
    r"tekening|prent|gravure|aquarel(?:le)?|schilderij|dessin|estampe|peinture|croquis)\b",
    re.I,
)
_GLAM_FLICKR_ID_RE = re.compile(r"\s*\(\d{6,13}\)\s*$")
_GLAM_DESC_DATE_RE = re.compile(
    r"(?:Specific\s+Date|Dato\s*/\s*Date|Datering|Date\s+d['’]origine|Date\s+de\s+cr[eé]ation|Date|Dato|Fecha|Data)\s*[:=]\s*([^\n|<]{2,48})",
    re.I,
)


def _existing_commons_keys(out_dir: Path, exclude_slug: str) -> tuple[set[str], set[str]]:
    """Collect existing Wikimedia Commons pageids and image keys from prior archives for 0% overlap."""
    pids: set[str] = set()
    imgs: set[str] = set()
    if not out_dir.exists():
        return pids, imgs
    for fp in sorted(out_dir.glob("*.json")):
        if fp.stem in (exclude_slug, "manifest", "discovery_log"):
            continue
        try:
            head = fp.read_text(encoding="utf-8", errors="ignore")[:2500]
            if "commons.wikimedia.org" not in head and "upload.wikimedia.org" not in head and "thumb.wikimedia.org" not in head:
                continue
            d = json.loads(fp.read_text(encoding="utf-8"))
            for _, _, items in d.get("locations", []):
                for row in items:
                    pids.add(str(row[0]))
                    if len(row) > 7 and row[7]:
                        imgs.add(str(row[7]))
        except Exception:
            continue
    return pids, imgs


def _build_commons_glam_archive(
    *,
    out_dir: Path,
    raw_cache: Path | None,
    idx_label: str,
    slug: str,
    title: str,
    short_title: str,
    badge: str,
    city: str,
    source_url: str,
    publisher: str,
    rights: str,
    center: list[float],
    zoom: int,
    queries: list[tuple[str, int]],
    place_fn,
    institution_label: str,
    title_clean_fn=None,
    exclude_centroids: list[tuple[float, float, float]] | None = None,
    prefer_desc_date: bool = False,
    allow_undated_match_re: re.Pattern | None = None,
    undated_label: str = "Historical",
    extra_nonphoto_re: re.Pattern | None = None,
    suppress_credit_re: re.Pattern | None = None,
    max_per_folder_at_coord: int | None = None,
    reject_modern_exif: bool = False,
    min_year: int = 1840,
    max_year: int = 2004,
    pace_sec: float = 0.06,
) -> dict:
    print(f"\n[{idx_label}] Building {title}...", flush=True)
    cache_file = (raw_cache / f"{slug}_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        records = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        records = []
        seen_raw = set()
        parts_dir = (raw_cache / f"{slug}_parts") if raw_cache else None
        if parts_dir:
            parts_dir.mkdir(parents=True, exist_ok=True)
        for qidx, (qstr, qmax) in enumerate(queries):
            part_file = (parts_dir / f"q{qidx}.json") if parts_dir else None
            if part_file and part_file.exists():
                sub = json.loads(part_file.read_text(encoding="utf-8"))
                print(f"  Using cached shard {part_file.name} ({len(sub):,} rows)", flush=True)
            else:
                sub = _fetch_commons_search(
                    qstr,
                    f"{short_title} [{qidx + 1}/{len(queries)}]",
                    max_results=qmax,
                    use_thumb=False,
                    pace_sec=pace_sec,
                    desc_max_len=520,
                )
                if part_file:
                    part_file.write_text(json.dumps(sub, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
            for rec in sub:
                pid = str(rec.get("pid") or "").strip()
                if pid and pid not in seen_raw:
                    seen_raw.add(pid)
                    records.append(rec)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(records, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    exist_pids, exist_imgs = _existing_commons_keys(out_dir, slug)
    buckets = defaultdict(list)
    folder_coord_counts: dict[tuple[float, float, str], int] = defaultdict(int)
    seen = set()
    for r in records:
        pid = str(r.get("pid") or "").strip()
        if not pid or pid in seen or pid in exist_pids:
            continue
        lat, lng = r.get("lat"), r.get("lng")
        if lat is None or lng is None or (abs(float(lat)) < 0.01 and abs(float(lng)) < 0.01):
            continue
        w, h = int(r.get("w") or 0), int(r.get("h") or 0)
        if w < 300 or h < 200:
            continue

        raw_t = str(r.get("t") or "")
        if raw_t.startswith("File:"):
            raw_t = raw_t[5:]
        raw_t = _WM_EXT_RE.sub("", raw_t).replace("_", " ").strip()
        raw_t = _GLAM_FLICKR_ID_RE.sub("", raw_t).strip(" -,;:")
        desc = str(r.get("desc") or "").strip()
        cats = str(r.get("cats") or "")
        art = clean_str(r.get("art"), max_len=65)

        if not raw_t:
            continue
        if _GLAM_NONPHOTO_RE.search(raw_t) or _GLAM_NONPHOTO_RE.search(cats) or _GLAM_NONPHOTO_RE.search(desc[:260]):
            continue
        if extra_nonphoto_re and (
            extra_nonphoto_re.search(raw_t) or extra_nonphoto_re.search(cats) or extra_nonphoto_re.search(desc[:420])
        ):
            continue

        # Parse historical date carefully (handling Flickr upload timestamps in DateTimeOriginal)
        raw_dt = re.sub(r"\s*date\s+QS:.*$", "", (r.get("dt") or "").strip(), flags=re.I).strip()
        raw_dt = re.sub(r"^(?:Taken\s+(?:on|in)\s+|Photographed\s+(?:in|on)\s+)", "", raw_dt, flags=re.I).strip()
        m_mod_exif = re.search(r"\b(20\d\d)[-/]\d\d[-/]\d\d(?:\s+\d\d:\d\d)?", raw_dt)
        if reject_modern_exif and m_mod_exif and int(m_mod_exif.group(1)) > max_year:
            continue
        is_modern_exif = bool(m_mod_exif)
        yr_dt = None if is_modern_exif else (extract_year(raw_dt) if raw_dt else None)

        year = None
        year_label = None

        # Option 1: explicit Date/Dato/Datering field inside description (critical for Flickr Commons archives)
        if prefer_desc_date or is_modern_exif or yr_dt is None:
            m_dd = _GLAM_DESC_DATE_RE.search(desc)
            if m_dd:
                dd_str = m_dd.group(1).strip(" .,;:-")
                dd_yr = extract_year(dd_str)
                if dd_yr is not None:
                    if min_year <= dd_yr <= max_year:
                        year = dd_yr
                        year_label = dd_str if len(dd_str) <= 22 else str(dd_yr)
                    elif dd_yr > max_year:
                        continue

        # Option 2: clean DateTimeOriginal
        if year is None and yr_dt is not None:
            if min_year <= yr_dt <= max_year:
                year = yr_dt
                dt_clean = re.sub(r"\s+\d{2}:\d{2}(?::\d{2})?$", "", raw_dt).strip()
                dt_clean = re.sub(r"^(\d{4})-01-01$", r"\1", dt_clean)
                year_label = dt_clean if (dt_clean and len(dt_clean) <= 22) else str(year)
            elif yr_dt > max_year:
                continue

        # Option 3: explicit historical year in title or categories (skip prose desc when prefer_desc_date=True to avoid historical/birth-year false dates)
        if year is None:
            search_haystack = (raw_t + " " + cats[:240]) if prefer_desc_date else (raw_t + " " + desc[:340] + " " + cats[:240])
            m_hist = None
            for cand_m in re.finditer(r"\b(18[4-9]\d|19\d\d|200[0-4])\b", search_haystack):
                cy = int(cand_m.group(1))
                if min_year <= cy <= max_year:
                    m_hist = cand_m
                    break
            if m_hist:
                year = int(m_hist.group(1))
                year_label = str(year)
            elif allow_undated_match_re and (
                allow_undated_match_re.search(raw_t) or allow_undated_match_re.search(desc) or allow_undated_match_re.search(cats)
            ):
                if re.search(r"\b20(?:0[5-9]|[12]\d)\b", raw_t + " " + cats[:240]):
                    continue
                year = None
                year_label = undated_label
            else:
                continue

        parsed = _parse_wm_image(r.get("tu") or "", r.get("ou") or "", r.get("mime") or "")
        if not parsed:
            continue
        img_key, rule_key = parsed
        if img_key in exist_imgs:
            continue

        lat_f, lng_f = float(lat), float(lng)
        lat_r, lng_r = round(lat_f, 5), round(lng_f, 5)
        if exclude_centroids:
            skip_c = False
            for clat, clng, tol in exclude_centroids:
                if abs(lat_r - clat) < tol and abs(lng_r - clng) < tol:
                    skip_c = True
                    break
            if skip_c:
                continue

        if title_clean_fn:
            clean_t, extra_place = title_clean_fn(raw_t, desc, cats)
            if clean_t is None:
                continue
        else:
            clean_t, extra_place = raw_t, ""

        if max_per_folder_at_coord is not None:
            fkey = (lat_r, lng_r, raw_t.lower())
            if folder_coord_counts[fkey] >= max_per_folder_at_coord:
                continue
            folder_coord_counts[fkey] += 1

        title_s = clean_str(clean_t, max_len=150) or f"{short_title} #{pid}"
        lic = clean_str(r.get("lic"), max_len=35) or "Public Domain"
        show_art = bool(
            art
            and institution_label.split()[0].lower() not in art.lower()
            and "unknown" not in art.lower()
            and "ukjent" not in art.lower()
            and "anonyme" not in art.lower()
            and not (suppress_credit_re and suppress_credit_re.search(art))
        )
        credit = f"{art} · " if show_art else ""
        place_lbl = extra_place or place_fn(lat_f, lng_f, desc)
        notes = clean_str(f"{place_lbl} · {credit}{institution_label} · {lic}", max_len=180)
        seen.add(pid)
        exist_imgs.add(img_key)
        buckets[(lat_r, lng_r)].append(
            [pid, title_s, year_label, year, notes, w, h, img_key, rule_key, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": slug,
        "title": title,
        "shortTitle": short_title,
        "badge": badge,
        "city": city,
        "sourceUrl": source_url,
        "publisher": publisher,
        "rights": rights,
        "center": center,
        "zoom": zoom,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(records), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": WM_URL_RULES,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 115. Université Laval Library — Historic Québec Architecture & Heritage
# ---------------------------------------------------------------------------
_LAVAL_CODE_RE = re.compile(r"\s+\d{1,2}-[a-z]\.[a-z0-9.\-]+\s*[\d\s\-]*$", re.I)


def _laval_place(lat: float, lng: float, _desc: str) -> str:
    if 46.72 <= lat <= 46.92 and -71.40 <= lng <= -71.08:
        return "Québec City, Québec, Canada"
    if 45.40 <= lat <= 45.70 and -73.98 <= lng <= -73.42:
        return "Montréal, Québec, Canada"
    if 47.20 <= lat <= 47.90 and -70.60 <= lng <= -69.60:
        return "Charlevoix & Côte-de-Beaupré, Québec"
    if 48.30 <= lat <= 48.65 and -68.85 <= lng <= -68.25:
        return "Rimouski & Bas-Saint-Laurent, Québec"
    if 45.25 <= lat <= 45.55 and -72.10 <= lng <= -71.65:
        return "Sherbrooke & Estrie, Québec"
    if 46.25 <= lat <= 46.45 and -72.70 <= lng <= -72.40:
        return "Trois-Rivières & Mauricie, Québec"
    if lat >= 53.0:
        return "Caniapiscau & Northern Québec, Canada"
    return "Québec, Canada"


def _laval_title(raw_t: str, _desc: str, _cats: str) -> tuple[str, str]:
    t = _LAVAL_CODE_RE.sub("", raw_t).strip(" -,;:")
    return t or raw_t, ""


def build_lavalquebec(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="115/130",
        slug="lavalquebec",
        title="Université Laval Library — Historic Québec Architecture & Heritage (1880s–2004)",
        short_title="Université Laval Québec Heritage",
        badge="LAV",
        city="Québec City, Montréal, Charlevoix, Rimouski, Trois-Rivières, Caniapiscau & Québec, Canada",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_en_art_et_architecture_du_Qu%C3%A9bec_collection",
        publisher="Bibliothèque de l’Université Laval (via Wikimedia Commons)",
        rights=(
            "Geolocated historical architectural, civic, and heritage photographs across Québec City, Montréal, "
            "and regional Québec from Université Laval Library Digital Collections (CC BY / Public Domain via Wikimedia Commons)."
        ),
        center=[46.81, -71.22],
        zoom=7,
        queries=[
            ('filetype:bitmap deepcategory:"Images en art et architecture du Québec collection" nearcoord:20000km,0,0', 6000),
            ('filetype:bitmap deepcategory:"Images de Caniapiscau : exploration et construction, 1975-1977" nearcoord:20000km,0,0', 300),
            ('filetype:bitmap deepcategory:"Images of the North and the Arctic of Université Laval Library" nearcoord:20000km,0,0', 100),
        ],
        place_fn=_laval_place,
        institution_label="Bibliothèque de l’Université Laval",
        title_clean_fn=_laval_title,
        extra_nonphoto_re=re.compile(r"\b(?:botan|flore|herbarium|vitrail|stained\s+glass|sculpture|autel|tableau)\b", re.I),
    )


# ---------------------------------------------------------------------------
# 116. Trondheim Municipal Archives — Historic Trondheim Streetscapes (Norway)
# ---------------------------------------------------------------------------
def _trondheim_place(lat: float, lng: float, desc: str) -> str:
    m = re.search(r"Sted\s*/\s*Place\s*:\s*([^\n|<]{3,70})", desc, re.I)
    if m:
        p = clean_str(
            re.sub(
                r"\s*(?:Fotograf|Photographer|Eier|Owner|Dato|Date|Arkiv|Kilde|Source|Lisens|License|Ref\.?|ID|Oppbevaringssted|Beskrivelse|NRK)\b.*$",
                "",
                m.group(1),
                flags=re.I,
            ),
            max_len=65,
        ).strip(" ,;:-")
        if p and len(p) >= 2 and "ukjent" not in p.lower() and "http" not in p.lower() and ":" not in p:
            return f"{p}, Trondheim, Norway" if "trondheim" not in p.lower() else f"{p}, Norway"
    if 63.35 <= lat <= 63.48 and 10.25 <= lng <= 10.55:
        return "Trondheim, Trøndelag, Norway"
    return "Trøndelag, Norway"


def build_trondheimarchives(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="116/130",
        slug="trondheimarchives",
        title="Trondheim Municipal Archives — Historic Trondheim Streetscapes (1870s–2004)",
        short_title="Trondheim Municipal Archives",
        badge="TRD",
        city="Trondheim, Bakklandet, Midtbyen, Nidaros, Lade & Trøndelag, Norway",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_The_Municipal_Archives_of_Trondheim",
        publisher="Trondheim byarkiv / Municipal Archives of Trondheim (via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Trondheim streetscapes, wooden wharves, trams, and civic "
            "architecture from Trondheim byarkiv (CC BY 2.0 / Public Domain via Wikimedia Commons)."
        ),
        center=[63.4305, 10.3951],
        zoom=12,
        queries=[
            ('filetype:bitmap deepcategory:"Images from The Municipal Archives of Trondheim" nearcoord:20000km,0,0', 2500),
        ],
        place_fn=_trondheim_place,
        institution_label="Trondheim byarkiv",
        prefer_desc_date=True,
    )


# ---------------------------------------------------------------------------
# 117. Memòria Digital de Catalunya — Historic Catalonia Photography (Spain)
# ---------------------------------------------------------------------------
_CAT_CODE_RE = re.compile(r"\s*\((?:SaP|AFCEC|MDC|AF\w*)[\s\d\-]+\)\s*$", re.I)


def _catalunya_place(lat: float, lng: float, _desc: str) -> str:
    if 41.30 <= lat <= 41.52 and 2.00 <= lng <= 2.30:
        return "Barcelona, Catalonia, Spain"
    if 41.90 <= lat <= 42.45 and 2.40 <= lng <= 3.35:
        return "Girona & Costa Brava, Catalonia, Spain"
    if 41.05 <= lat <= 41.35 and 1.00 <= lng <= 1.50:
        return "Tarragona, Catalonia, Spain"
    if 41.50 <= lat <= 41.72 and 1.75 <= lng <= 2.00:
        return "Montserrat & Bages, Catalonia, Spain"
    if lat >= 42.15 and lng < 2.40:
        return "Catalan Pyrenees, Spain"
    if 40.50 <= lat <= 42.90 and 0.10 <= lng <= 3.40:
        return "Catalonia, Spain"
    return "Spain & Europe (MDC)"


def _catalunya_title(raw_t: str, _desc: str, _cats: str) -> tuple[str, str]:
    t = _CAT_CODE_RE.sub("", raw_t).strip(" -,;:")
    return t or raw_t, ""


def build_catalunyadigital(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="117/130",
        slug="catalunyadigital",
        title="Memòria Digital de Catalunya — Historic Catalonia Photography (1870s–2004)",
        short_title="Memòria Digital de Catalunya",
        badge="CAT",
        city="Barcelona, Girona, Tarragona, Montserrat, Pyrenees & Historic Catalonia, Spain",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_Mem%C3%B2ria_Digital_de_Catalunya",
        publisher="Memòria Digital de Catalunya (CSUC, via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Barcelona, Montserrat, Catalan Romanesque heritage, and the "
            "Pyrenees from Memòria Digital de Catalunya (Public Domain / CC BY-SA via Wikimedia Commons)."
        ),
        center=[41.65, 1.85],
        zoom=8,
        queries=[
            ('filetype:bitmap deepcategory:"Images from Memòria Digital de Catalunya" nearcoord:20000km,0,0', 2000),
        ],
        place_fn=_catalunya_place,
        institution_label="Memòria Digital de Catalunya",
        title_clean_fn=_catalunya_title,
    )


# ---------------------------------------------------------------------------
# 118. The National Archives (UK) — Colonial Office Africa & Commonwealth
# ---------------------------------------------------------------------------
_TNA_DESC_RE = re.compile(r"Description\s*:\s*(.+?)(?:\s+Location\s*:|\s+Date\s*:|\s+Our\s+Catalogue|\s+Caption\s*:|$)", re.I | re.S)
_TNA_LOC_RE = re.compile(r"Location\s*:\s*(.+?)(?:\s+Date\s*:|\s+Our\s+Catalogue|\s+Description\s*:|$)", re.I | re.S)
_TNA_CO1069_RE = re.compile(r"\bCO[\s_\-]?1069\b", re.I)


def _tna_title(raw_t: str, desc: str, _cats: str) -> tuple[str, str]:
    loc_m = _TNA_LOC_RE.search(desc)
    loc_str = clean_str(loc_m.group(1), max_len=65) if loc_m else ""
    desc_m = _TNA_DESC_RE.search(desc)
    cap = clean_str(desc_m.group(1), max_len=145) if desc_m else ""
    if cap and len(cap) >= 6:
        return cap, loc_str
    if loc_str:
        return f"{loc_str} ({raw_t})", loc_str
    return raw_t, loc_str


def _tna_place(lat: float, lng: float, _desc: str) -> str:
    if -35.0 <= lat <= 37.0 and -20.0 <= lng <= 52.0:
        return "Africa (Colonial Office Archive)"
    if 10.0 <= lat <= 28.0 and -90.0 <= lng <= -58.0:
        return "Caribbean & West Indies (UK National Archives)"
    if 49.5 <= lat <= 60.0 and -8.5 <= lng <= 2.0:
        return "United Kingdom (The National Archives)"
    if -10.0 <= lat <= 38.0 and 65.0 <= lng <= 130.0:
        return "Asia & Commonwealth (UK National Archives)"
    return "Global Commonwealth (UK National Archives)"


def build_uknationalarchives(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="118/130",
        slug="uknationalarchives",
        title="The National Archives (UK) — Africa, Caribbean & Commonwealth Archive (1860s–1960s)",
        short_title="UK National Archives (CO 1069)",
        badge="TNA",
        city="Kenya, Nigeria, Ghana, Tanzania, Malawi, South Africa, Jamaica, Hong Kong & Commonwealth",
        source_url="https://commons.wikimedia.org/wiki/Category:Photographs_in_the_National_Archives_(United_Kingdom)",
        publisher="The National Archives (United Kingdom — Colonial Office CO 1069, via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs from the UK National Archives Colonial Office Photographic "
            "Collection (CO 1069, 1860s–1960s), released under Open Government Licence / No Known Copyright Restrictions."
        ),
        center=[4.0, 20.0],
        zoom=3,
        queries=[
            ('filetype:bitmap deepcategory:"Photographs in the National Archives (United Kingdom)" nearcoord:20000km,0,0', 2000),
        ],
        place_fn=_tna_place,
        institution_label="The National Archives (UK)",
        title_clean_fn=_tna_title,
        prefer_desc_date=True,
        allow_undated_match_re=_TNA_CO1069_RE,
        undated_label="1860s–1960s",
    )


# ---------------------------------------------------------------------------
# 119. Community Archives of Belleville & Hastings County — Historic Ontario
# ---------------------------------------------------------------------------
_HASTINGS_PREFIX_RE = re.compile(r"^\d{3,4}(?:-\d+)?\.?\s*(?:[A-Z]\.\s*)?")
_HASTINGS_CODE_ONLY_RE = re.compile(r"^(?:Hastings\s+County\s+Archives\s+)?HC[\w\-]+$", re.I)


def _hastings_place(lat: float, lng: float, _desc: str) -> str:
    if 44.10 <= lat <= 44.23 and -77.46 <= lng <= -77.30:
        return "Belleville, Ontario, Canada"
    if 44.20 <= lat <= 45.35 and -78.10 <= lng <= -77.15:
        return "Hastings County, Ontario, Canada"
    if 45.35 <= lat <= 45.50 and -75.80 <= lng <= -75.60:
        return "Ottawa, Ontario, Canada"
    if 44.24 <= lat <= 44.36 and -78.40 <= lng <= -78.25:
        return "Peterborough, Ontario, Canada"
    return "Eastern Ontario, Canada"


def _hastings_title(raw_t: str, desc: str, _cats: str) -> tuple[str | None, str]:
    t = _HASTINGS_PREFIX_RE.sub("", raw_t).strip(" -,;:")
    if _HASTINGS_CODE_ONLY_RE.match(t) and desc:
        first_sent = re.split(r"(?<=[.!?])\s+", desc.strip(), maxsplit=1)[0].strip(" -,;:")
        first_sent = re.sub(r"\s*Donated\s+by.*$", "", first_sent, flags=re.I).strip(" -,;:")
        if len(first_sent) >= 10:
            return clean_str(first_sent, max_len=145), ""
    return (t if len(t) >= 4 else raw_t), ""


def build_hastingsontario(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="119/130",
        slug="hastingsontario",
        title="Community Archives of Belleville & Hastings County — Historic Ontario (1870s–2004)",
        short_title="Belleville & Hastings County Archives",
        badge="BEL",
        city="Belleville, Trenton, Tweed, Madoc, Bancroft, Peterborough & Eastern Ontario, Canada",
        source_url="https://commons.wikimedia.org/wiki/Category:Media_from_Community_Archives_of_Belleville_and_Hastings_County",
        publisher="Community Archives of Belleville and Hastings County (via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Belleville, Hastings County, and Eastern Ontario "
            "from the Community Archives of Belleville and Hastings County (Public Domain / CC0 via Wikimedia Commons)."
        ),
        center=[44.22, -77.40],
        zoom=9,
        queries=[
            ('filetype:bitmap deepcategory:"Media from Community Archives of Belleville and Hastings County" nearcoord:20000km,0,0', 1600),
        ],
        place_fn=_hastings_place,
        institution_label="Community Archives of Belleville & Hastings County",
        title_clean_fn=_hastings_title,
        suppress_credit_re=re.compile(r"community\s+archives|hastings\s+county|belleville", re.I),
        # Exclude single generic Belleville archive centroid (44.1506, -77.4036)
        exclude_centroids=[(44.1506, -77.4036, 0.0005)],
    )


# ---------------------------------------------------------------------------
# 120. National Library of Norway (Nasjonalbiblioteket) — Historic Norway
# ---------------------------------------------------------------------------
_NBNO_CODE_RE = re.compile(r"^(?:\d{4,7}\.?|\d{2}-\d{3,4})\s+")
_NBNO_TAIL_RE = re.compile(r"\s*-\s*no-nb\s+digifoto[\s\d_]+$", re.I)


def _nbno_place(lat: float, lng: float, desc: str) -> str:
    m = re.search(r"Sted\s*/\s*Place\s*:\s*([^\n|<]{3,70})", desc, re.I)
    if m:
        p = clean_str(
            re.sub(
                r"\s*(?:Fotograf|Photographer|Eier|Owner|Dato|Date|Arkiv|Kilde|Source|Lisens|License|Ref\.?|ID|Oppbevaringssted|Beskrivelse)\b.*$",
                "",
                m.group(1),
                flags=re.I,
            ),
            max_len=65,
        ).strip(" ,;:-")
        if p and len(p) >= 2 and "ukjent" not in p.lower() and "http" not in p.lower() and ":" not in p:
            pl = p.lower()
            if (
                57.5 <= lat <= 71.5
                and 4.0 <= lng <= 32.0
                and not re.search(r"\b(?:norway|norge|sverige|sweden|danmark|denmark|finland|suomi|russland|russia|svalbard|island|iceland|tyskland|germany|frankrike|france|england|scotland|skottland|italia|italy|spania|spain|sveits|switzerland|usa|canada|japan|china|kina)\b", pl)
            ):
                return f"{p}, Norway"
            return p
    if 59.80 <= lat <= 60.05 and 10.55 <= lng <= 10.95:
        return "Oslo, Norway"
    if 60.30 <= lat <= 60.48 and 5.20 <= lng <= 5.45:
        return "Bergen, Norway"
    if 67.5 <= lat <= 71.5 and 10.0 <= lng <= 32.0:
        return "Lofoten & Northern Norway"
    if 57.5 <= lat <= 71.5 and 4.0 <= lng <= 32.0:
        return "Norway"
    return "Expedition & World Archive (Nasjonalbiblioteket)"


def _nbno_title(raw_t: str, _desc: str, _cats: str) -> tuple[str, str]:
    t = _NBNO_CODE_RE.sub("", raw_t).strip(" -,;:")
    t = _NBNO_TAIL_RE.sub("", t).strip(" -,;:")
    return (t if len(t) >= 4 else raw_t), ""


def build_nasjonalbibno(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="120/130",
        slug="nasjonalbibno",
        title="National Library of Norway (Nasjonalbiblioteket) — Historic Norway (1870s–1990s)",
        short_title="National Library of Norway",
        badge="NBNO",
        city="Oslo, Bergen, Lillehammer, Lofoten, Tromsø, Fjords & Nationwide Norway",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_Nasjonalbiblioteket",
        publisher="Nasjonalbiblioteket — National Library of Norway (via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs, vintage postcards, and Widerøe aerials across Norway "
            "from Nasjonalbiblioteket (Public Domain / CC BY 2.0 via Wikimedia Commons)."
        ),
        center=[61.5, 9.5],
        zoom=6,
        queries=[
            ('filetype:bitmap deepcategory:"Images from Nasjonalbiblioteket" nearcoord:20000km,0,0', 1200),
        ],
        place_fn=_nbno_place,
        institution_label="Nasjonalbiblioteket (Norway)",
        title_clean_fn=_nbno_title,
        extra_nonphoto_re=re.compile(r"\b(?:tegning(?:er)?|digibok|litografi|taflor)\b", re.I),
        suppress_credit_re=re.compile(r"national\s+library\s+of\s+norway|nasjonalbiblioteket", re.I),
        prefer_desc_date=True,
    )


# ---------------------------------------------------------------------------
# 121. Stadtarchiv Linz am Rhein — Historic Middle Rhine Photography (Germany)
# ---------------------------------------------------------------------------
_LINZ_CODE_RE = re.compile(r"^StAL(?:\s+BA)?\s+[\d\-]+$", re.I)


def _linz_place(lat: float, lng: float, _desc: str) -> str:
    if 50.54 <= lat <= 50.60 and 7.25 <= lng <= 7.32:
        return "Linz am Rhein, Rhineland-Palatinate, Germany"
    if 50.30 <= lat <= 50.80 and 7.00 <= lng <= 7.75:
        return "Middle Rhine Valley, Germany"
    return "Germany & Europe (Stadtarchiv Linz am Rhein)"


def _linz_title(raw_t: str, desc: str, _cats: str) -> tuple[str | None, str]:
    d = clean_str(desc, max_len=145)
    if _LINZ_CODE_RE.match(raw_t.strip()):
        if not d or _LINZ_CODE_RE.match(d) or len(d) < 4:
            return None, ""
        return d, ""
    return raw_t, ""


def build_linzamrhein(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="121/130",
        slug="linzamrhein",
        title="Stadtarchiv Linz am Rhein — Historic Middle Rhine Photography (1880s–2004)",
        short_title="Stadtarchiv Linz am Rhein",
        badge="LINZ",
        city="Linz am Rhein, Remagen, Bonn, Koblenz & Middle Rhine Valley, Germany",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_Stadtarchiv_Linz_am_Rhein",
        publisher="Stadtarchiv Linz am Rhein (via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Linz am Rhein and the Middle Rhine Valley (1880s–2004) "
            "from Stadtarchiv Linz am Rhein (Public Domain / CC BY-SA via Wikimedia Commons)."
        ),
        center=[50.566, 7.281],
        zoom=12,
        queries=[
            ('filetype:bitmap deepcategory:"Images from Stadtarchiv Linz am Rhein" nearcoord:20000km,0,0', 1200),
        ],
        place_fn=_linz_place,
        institution_label="Stadtarchiv Linz am Rhein",
        title_clean_fn=_linz_title,
        suppress_credit_re=re.compile(r"stadtarchiv\s+linz", re.I),
        max_per_folder_at_coord=3,
    )


# ---------------------------------------------------------------------------
# 122. Bibliothèque et Archives nationales du Québec (BAnQ) — Historic Québec
# ---------------------------------------------------------------------------
_BANQ_CODE_RE = re.compile(r"\s*,?\s*BAnQ[\s,]+(?:P|E|CP)[\w\.\-]+.*$", re.I)


def _banq_place(lat: float, lng: float, _desc: str) -> str:
    if 45.40 <= lat <= 45.70 and -73.98 <= lng <= -73.42:
        return "Montréal, Québec, Canada"
    if 46.72 <= lat <= 46.92 and -71.40 <= lng <= -71.08:
        return "Québec City, Québec, Canada"
    return "Québec, Canada"


def _banq_title(raw_t: str, _desc: str, _cats: str) -> tuple[str, str]:
    t = _BANQ_CODE_RE.sub("", raw_t).strip(" -,;:")
    return (t if len(t) >= 4 else raw_t), ""


def build_banqquebec(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="122/130",
        slug="banqquebec",
        title="Bibliothèque et Archives nationales du Québec (BAnQ) — Historic Québec (1860s–2004)",
        short_title="BAnQ Québec Archives",
        badge="BANQ",
        city="Montréal, Québec City, Laurentians, Eastern Townships & Québec, Canada",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_Biblioth%C3%A8que_et_Archives_nationales_du_Qu%C3%A9bec",
        publisher="Bibliothèque et Archives nationales du Québec — BAnQ (via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Montréal, Québec City, and Québec (1860s–2004) "
            "from Bibliothèque et Archives nationales du Québec (Public Domain / CC BY via Wikimedia Commons)."
        ),
        center=[45.51, -73.56],
        zoom=8,
        queries=[
            ('filetype:bitmap deepcategory:"Images from Bibliothèque et Archives nationales du Québec" nearcoord:20000km,0,0', 800),
        ],
        place_fn=_banq_place,
        institution_label="BAnQ Québec",
        title_clean_fn=_banq_title,
        suppress_credit_re=re.compile(r"banq|biblioth[eè]que\s+et\s+archives\s+nationales", re.I),
    )


# ---------------------------------------------------------------------------
# 123. Regionaal Archief Alkmaar — Historic North Holland Photography
# ---------------------------------------------------------------------------
def _alkmaar_place(lat: float, lng: float, _desc: str) -> str:
    if 52.60 <= lat <= 52.67 and 4.70 <= lng <= 4.80:
        return "Alkmaar, North Holland, Netherlands"
    if 52.64 <= lat <= 52.72 and 4.60 <= lng <= 4.72:
        return "Bergen & Bergen aan Zee, North Holland"
    if lat >= 52.85:
        return "Den Helder & Texel, North Holland"
    return "North Holland, Netherlands"


def build_alkmaararchief(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="123/130",
        slug="alkmaararchief",
        title="Regionaal Archief Alkmaar — Historic North Holland Photography (1870s–2004)",
        short_title="Regionaal Archief Alkmaar",
        badge="ALK",
        city="Alkmaar, Bergen aan Zee, Heerhugowaard, Schagen, Den Helder & North Holland, Netherlands",
        source_url="https://commons.wikimedia.org/wiki/Category:Media_from_Regionaal_Archief_Alkmaar",
        publisher="Regionaal Archief Alkmaar (via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Alkmaar, Bergen aan Zee, and North Holland (1870s–2004) "
            "from Regionaal Archief Alkmaar (Public Domain / CC0 via Wikimedia Commons)."
        ),
        center=[52.632, 4.748],
        zoom=11,
        queries=[
            ('filetype:bitmap deepcategory:"Media from Regionaal Archief Alkmaar" nearcoord:20000km,0,0', 800),
        ],
        place_fn=_alkmaar_place,
        institution_label="Regionaal Archief Alkmaar",
        extra_nonphoto_re=re.compile(r"Catalogusnummer\s*:\s*PR\b", re.I),
        suppress_credit_re=re.compile(r"archief\s+alkmaar", re.I),
        prefer_desc_date=True,
    )


# ---------------------------------------------------------------------------
# 124. University of Washington Libraries — Historic Pacific Northwest
# ---------------------------------------------------------------------------
def _uwlib_place(lat: float, lng: float, _desc: str) -> str:
    if 47.48 <= lat <= 47.74 and -122.44 <= lng <= -122.24:
        return "Seattle, Washington, USA"
    if 46.70 <= lat <= 47.00 and -121.95 <= lng <= -121.50:
        return "Mount Rainier, Washington, USA"
    if lat >= 54.0:
        return "Alaska & Yukon (UW Libraries)"
    if 45.50 <= lat <= 49.00 and -124.80 <= lng <= -116.90:
        return "Washington State, USA"
    return "Pacific Northwest (UW Libraries)"


def build_uwlibraries(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="124/130",
        slug="uwlibraries",
        title="University of Washington Libraries — Historic Pacific Northwest (1870s–2004)",
        short_title="UW Libraries Pacific Northwest",
        badge="UW",
        city="Seattle, Mount Rainier, Olympic Peninsula, Puget Sound, Washington & Alaska",
        source_url="https://commons.wikimedia.org/wiki/Category:Photographs_by_University_of_Washington_Libraries_Digital_Collections",
        publisher="University of Washington Libraries Special Collections (via Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Seattle, the 1909 Alaska-Yukon-Pacific Exposition, Mount Rainier, "
            "and Alaska by Asahel Curtis and peers from University of Washington Libraries (Public Domain via Wikimedia Commons)."
        ),
        center=[47.61, -122.33],
        zoom=8,
        queries=[
            ('filetype:bitmap deepcategory:"Photographs by University of Washington Libraries Digital Collections" nearcoord:20000km,0,0', 600),
        ],
        place_fn=_uwlib_place,
        institution_label="University of Washington Libraries",
        suppress_credit_re=re.compile(r"uw\s+digital|university\s+of\s+washington", re.I),
        # Exclude single generic Seattle city-hall centroid (47.6036, -122.3294)
        exclude_centroids=[(47.6036, -122.3294, 0.0005)],
    )


# ---------------------------------------------------------------------------
# 125. Maine GeoLibrary — Coastal & Regional Historic Orthophotos (1982–2004)
# ---------------------------------------------------------------------------
MEGEO_BASE = "https://gis.maine.gov/image/rest/services"
MEGEO_SERVICES = [
    ("meg82", 1982, "1982–1983", "Coastal/orthoCoastalPenobscotBay1982And1983", "1982–1983 Penobscot Bay Coastal Survey"),
    ("meg91", 1991, "1991", "Municipal/orthoMunicipalBangor1991", "1991 Bangor Municipal Aerial Survey"),
    ("meg96", 1997, "1996–1998", "Regional/orthoRegionalDoq1996_1998", "1996–1998 Maine Regional DOQQ Survey"),
    ("meg97", 1997, "1997", "Municipal/orthoMunicipalLewiston1997", "1997 Lewiston Municipal Aerial Survey"),
    ("meg98", 1998, "1998", "Municipal/orthoMunicipalAuburn1998", "1998 Auburn Municipal Aerial Survey"),
    ("meg01c", 2001, "2001", "Coastal/orthoCoastalCentralCoast2001", "2001 Maine Central Coast Aerial Survey"),
    ("meg01cu", 2001, "2001", "Regional/orthoRegionalCumberlandCounty2001", "2001 Cumberland County High-Res Orthos"),
    ("meg03c", 2003, "2003", "Coastal/orthoCoastalMaineCoastalProgram2003", "2003 Maine Coastal Program Aerial Survey"),
    ("meg03f", 2003, "2003", "Municipal/orthoMunicipalFortFairfield2003", "2003 Fort Fairfield Aerial Survey"),
    ("meg04b", 2004, "2004", "Conservation/orthoConservationBaxterStatePark2004", "2004 Baxter State Park & Katahdin Aerials"),
    ("meg04bh", 2004, "2004", "Municipal/orthoMunicipalBarHarbor2004", "2004 Bar Harbor & Mount Desert Island Aerials"),
    ("meg04h", 2004, "2004", "Municipal/orthoMunicipalHoulton2004", "2004 Houlton & Aroostook Aerial Survey"),
]


def _megeo_region(lat: float, lng: float, rk: str) -> str:
    if rk == "meg04bh" or (44.20 <= lat <= 44.50 and -68.45 <= lng <= -68.10):
        return "Bar Harbor & Acadia / Mount Desert Island"
    if rk == "meg04b" or (45.75 <= lat <= 46.25 and -69.20 <= lng <= -68.70):
        return "Baxter State Park & Mount Katahdin"
    if rk in ("meg97", "meg98") or (43.95 <= lat <= 44.20 and -70.40 <= lng <= -70.05):
        return "Lewiston & Auburn, Maine"
    if rk == "meg91" or (44.70 <= lat <= 44.95 and -69.00 <= lng <= -68.60):
        return "Bangor & Penobscot River"
    if rk == "meg82":
        return "Penobscot Bay & Midcoast Maine"
    if rk in ("meg03f", "meg04h") or lat >= 46.0:
        return "Aroostook County, Northern Maine"
    if 43.55 <= lat <= 43.95 and -70.65 <= lng <= -69.90:
        return "Portland & Casco Bay, Maine"
    if lat < 43.55:
        return "Southern Maine Coast & York County"
    return "Coastal & Regional Maine"


def build_maineolibrary(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="125/130",
        slug="maineolibrary",
        title="Maine GeoLibrary — Coastal & Regional Historic Orthophotos (1982–2004)",
        short_title="Maine GeoLibrary Orthophotos (1982–2004)",
        badge="ME82",
        city="Portland, Casco Bay, Bar Harbor/Acadia, Baxter State Park, Bangor, Lewiston/Auburn & Maine Coast",
        source_url="https://www.maine.gov/geolib/",
        page_url="https://www.maine.gov/geolib/",
        publisher="Maine Office of GIS & Maine GeoLibrary",
        rights=(
            "Open state GIS historical coastal, municipal, and regional orthophotos (1982–2004) "
            "covering Portland, Acadia/Bar Harbor, Baxter State Park, Bangor, Lewiston/Auburn, and coastal Maine."
        ),
        center=[44.25, -69.65],
        zoom=7,
        base_url=MEGEO_BASE,
        services=MEGEO_SERVICES,
        lat_bounds=(42.95, 47.50),
        lng_bounds=(-71.15, -66.90),
        region_fn=_megeo_region,
        notes_suffix="Maine, USA · Maine GeoLibrary / Maine Office of GIS",
        page_size=400,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 126. Baltimore County GIS — Historic Aerial Photography (1938–2001)
# ---------------------------------------------------------------------------
BALT_BASE = "https://bcgisimagery.baltimorecountymd.gov/arcgis/rest/services"
BALT_SERVICES = [
    ("balt38", 1938, "1938", "Orthos1938", "1938 USDA Historic B&W Aerial Survey"),
    ("balt96", 1996, "1996", "Orthos1996", "1996 Baltimore County Orthophoto Survey"),
    ("balt97", 1997, "1997", "Orthos1997", "1997 Baltimore County Orthophoto Survey"),
    ("balt00", 2000, "2000", "Orthos2000", "2000 Baltimore County High-Res Orthophotos"),
    ("balt01", 2001, "2001", "Orthos2001", "2001 Baltimore County Orthophoto Survey"),
]


def _balt_region(lat: float, lng: float, _rk: str) -> str:
    if 39.36 <= lat <= 39.46 and -76.68 <= lng <= -76.54:
        return "Towson & Loch Raven, MD"
    if lat >= 39.48:
        return "Hunt Valley, Cockeysville & Northern Baltimore Co."
    if lat < 39.34 and lng >= -76.52:
        return "Dundalk, Essex & Chesapeake Bay Shore"
    if lat < 39.35 and lng <= -76.70:
        return "Catonsville, Woodlawn & Patapsco Valley"
    if lng <= -76.72:
        return "Owings Mills, Pikesville & Reisterstown"
    return "Baltimore County, Maryland"


def build_baltimoreaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="126/130",
        slug="baltimoreaerials",
        title="Baltimore County GIS — Historic Aerial Photography (1938–2001)",
        short_title="Baltimore County MD Aerials (1938–2001)",
        badge="BALT",
        city="Towson, Dundalk, Catonsville, Owings Mills, Hunt Valley & Baltimore County, Maryland",
        source_url="https://bcgisimagery.baltimorecountymd.gov/arcgis/rest/services",
        page_url="https://www.baltimorecountymd.gov/departments/information-technology/gis",
        publisher="Baltimore County Government — Office of Information Technology (GIS)",
        rights=(
            "Open county GIS historical aerial surveys (1938, 1996, 1997, 2000 & 2001) covering Towson, "
            "Dundalk, Catonsville, Hunt Valley, and Chesapeake Bay shorelines in Baltimore County, Maryland."
        ),
        center=[39.42, -76.62],
        zoom=10,
        base_url=BALT_BASE,
        services=BALT_SERVICES,
        lat_bounds=(39.18, 39.74),
        lng_bounds=(-76.92, -76.30),
        region_fn=_balt_region,
        notes_suffix="Baltimore County, Maryland, USA · Baltimore County GIS",
        page_size=400,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 127. City of Austin GIS — Historic Aerial Photography (1940–2003)
# ---------------------------------------------------------------------------
AUSTIN_BASE = "https://maps.austintexas.gov/image/rest/services/AerialMosaics"
AUSTIN_SERVICES = [
    ("atx40", 1940, "1940", "Aerials1940", "1940 Historic B&W Aerial Survey"),
    ("atx58", 1958, "1958", "Aerials1958", "1958 Historic B&W Aerial Survey"),
    ("atx65", 1965, "1965", "Aerials1965", "1965 Historic B&W Aerial Survey"),
    ("atx77", 1977, "1977", "Aerials1977", "1977 Historic Aerial Survey"),
    ("atx83", 1983, "1983", "Aerials1983", "1983 Historic Aerial Survey"),
    ("atx84", 1984, "1984", "Aerials1984", "1984 Historic Aerial Survey"),
    ("atx87", 1987, "1987", "Aerials1987", "1987 Historic Aerial Survey"),
    ("atx97", 1997, "1997", "Aerials1997", "1997 Historic Orthophoto Survey"),
    ("atx03", 2003, "2003", "Aerials2003", "2003 High-Res Color Orthophotos"),
]


def _austin_region(lat: float, lng: float, _rk: str) -> str:
    if 30.24 <= lat <= 30.31 and -97.78 <= lng <= -97.71:
        return "Downtown Austin, UT & Lady Bird Lake"
    if lat >= 30.36 and lng <= -97.75:
        return "Northwest Austin & Lake Travis Corridor"
    if lat >= 30.36:
        return "North Austin, Round Rock & Pflugerville"
    if lat <= 30.22 and lng <= -97.78:
        return "South Austin, Oak Hill & Barton Creek"
    if lng >= -97.68:
        return "East Austin, Bergstrom & Colorado River"
    if lng <= -97.80:
        return "Westlake Hills & Lake Austin"
    return "Austin & Travis County, Texas"


def build_austinaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="127/130",
        slug="austinaerials",
        title="City of Austin GIS — Historic Aerial Photography (1940–2003)",
        short_title="Austin TX Historic Aerials (1940–2003)",
        badge="ATX",
        city="Downtown Austin, UT Austin, Lady Bird Lake, Zilker, Lake Austin & Travis County, Texas",
        source_url="https://maps.austintexas.gov/image/rest/services/AerialMosaics",
        page_url="https://data.austintexas.gov/",
        publisher="City of Austin — Communications & Technology Management (GIS)",
        rights=(
            "Open municipal GIS historical aerial photography spanning 9 surveys from 1940 to 2003 "
            "across Austin and Travis County, Texas."
        ),
        center=[30.28, -97.74],
        zoom=10,
        base_url=AUSTIN_BASE,
        services=AUSTIN_SERVICES,
        lat_bounds=(30.00, 30.65),
        lng_bounds=(-98.20, -97.35),
        region_fn=_austin_region,
        notes_suffix="Austin, Texas, USA · City of Austin Open GIS",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 128. Buncombe County GIS — Asheville & Blue Ridge Historic Aerials (1982–1998)
# ---------------------------------------------------------------------------
BUNCOMBE_BASE = "https://gis.buncombecounty.org/arcgis/rest/services"
BUNCOMBE_SERVICES = [
    ("avl82", 1982, "1982", "images_1982", "1982 Historic B&W Aerial Survey"),
    ("avl85", 1985, "1985", "images_1985", "1985 Historic B&W Aerial Survey"),
    ("avl98", 1998, "1998", "images_1998", "1998 High-Res Orthophoto Survey"),
]


def _buncombe_region(lat: float, lng: float, _rk: str) -> str:
    if 35.53 <= lat <= 35.64 and -82.61 <= lng <= -82.50:
        return "Asheville & Biltmore Estate, NC"
    if lng >= -82.42:
        return "Black Mountain, Swannanoa & Blue Ridge"
    if lat >= 35.67:
        return "Weaverville, Barnardsville & Craggy Mountains"
    if lat <= 35.50:
        return "Arden, Skyland & French Broad Valley"
    if lng <= -82.66:
        return "Candler, Leicester & Pisgah Ridge"
    return "Buncombe County & Blue Ridge, NC"


def build_buncombeaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="128/130",
        slug="buncombeaerials",
        title="Buncombe County GIS — Asheville & Blue Ridge Historic Aerials (1982–1998)",
        short_title="Asheville & Buncombe Co. Aerials (1982–1998)",
        badge="AVL",
        city="Asheville, Biltmore Estate, Black Mountain, Weaverville & Blue Ridge Mountains, NC",
        source_url="https://gis.buncombecounty.org/arcgis/rest/services",
        page_url="https://www.buncombecounty.org/governing/depts/gis/",
        publisher="Buncombe County GIS (North Carolina)",
        rights=(
            "Open county GIS historical aerial surveys (1982, 1985 & 1998) covering Asheville, Biltmore Estate, "
            "Black Mountain, and the Blue Ridge Mountains in Buncombe County, North Carolina."
        ),
        center=[35.60, -82.55],
        zoom=10,
        base_url=BUNCOMBE_BASE,
        services=BUNCOMBE_SERVICES,
        lat_bounds=(35.40, 35.85),
        lng_bounds=(-82.90, -82.20),
        region_fn=_buncombe_region,
        notes_suffix="Buncombe County, North Carolina, USA · Buncombe County GIS",
        page_size=400,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 129. Government of Yukon Geomatics — Historic Sub-Arctic Aerials (1987–2004)
# ---------------------------------------------------------------------------
YUKON_SRV = "https://mapservices.gov.yk.ca/imagery/rest/services/Aerial/Aerial_Imagery/ImageServer"


def _yukon_region(lat: float, lng: float) -> str:
    if 60.55 <= lat <= 60.90 and -135.45 <= lng <= -134.80:
        return "Whitehorse & Yukon River Valley"
    if 63.80 <= lat <= 64.25 and -139.85 <= lng <= -138.80:
        return "Dawson City & Klondike Goldfields"
    if 60.00 <= lat <= 60.35 and -129.10 <= lng <= -128.40:
        return "Watson Lake & Liard River"
    if 60.60 <= lat <= 61.20 and -138.90 <= lng <= -137.00:
        return "Haines Junction & Kluane Ranges"
    if lat >= 65.5:
        return "Old Crow & Arctic Yukon"
    return "Yukon Territory, Canada"


def build_yukonaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[129/130] Building Government of Yukon Geomatics — Historic Sub-Arctic Aerials (1987–2004)...", flush=True)
    cache_file = (raw_cache / "yukonaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        feats = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        qurl = YUKON_SRV + "/query?" + urllib.parse.urlencode({
            "where": "Category=1 AND AcquisitionDate < DATE '2005-01-01'",
            "outFields": "OBJECTID,Name,AcquisitionDate",
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        })
        data = json.loads(fetch_bytes(qurl, timeout=45).decode("utf-8", errors="replace"))
        feats = data.get("features") or []
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(feats, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for f in feats:
        a = f.get("attributes") or {}
        oid = a.get("OBJECTID")
        ad = a.get("AcquisitionDate")
        if oid is None or ad is None:
            continue
        yr = datetime.datetime.fromtimestamp(float(ad) / 1000.0, tz=datetime.timezone.utc).year
        if yr < 1940 or yr > 2004:
            continue
        rings = (f.get("geometry") or {}).get("rings") or []
        parsed = _ring_centroid_and_bbox(rings) if rings else None
        if not parsed:
            continue
        lat, lng, bbox = parsed
        if not (59.9 <= lat <= 69.8 and -141.1 <= lng <= -123.5):
            continue
        min_x, min_y, max_x, max_y = [float(v) for v in bbox.split(",")]
        span_x, span_y = max_x - min_x, max_y - min_y
        if span_x <= 0.0005 or span_y <= 0.0005 or span_x > 1.5 or span_y > 1.5:
            continue
        # Fill-ratio check
        ring0 = rings[0]
        if len(ring0) >= 3:
            area2 = sum(
                float(ring0[i][0]) * float(ring0[(i + 1) % len(ring0)][1])
                - float(ring0[(i + 1) % len(ring0)][0]) * float(ring0[i][1])
                for i in range(len(ring0))
            )
            fill = (abs(area2) * 0.5) / (span_x * span_y)
            if fill < 0.35:
                continue
        pid = f"yk{yr}_{oid}"
        if pid in seen:
            continue
        seen.add(pid)
        raw_name = clean_str(a.get("Name") or f"Frame {oid}", max_len=70)
        place = _yukon_region(lat, lng)
        title = clean_str(f"{place} {yr} Aerial — {raw_name}", max_len=145)
        notes = clean_str(
            f"{place} · {yr} Historic Sub-Arctic Aerial Survey · Frame {raw_name} · Geomatics Yukon (Open Government Licence)",
            max_len=185,
        )
        img_key = f"{bbox}|{oid}"
        buckets[(round(lat, 5), round(lng, 5))].append(
            [pid, title, str(yr), yr, notes, 1200, 1200, img_key, "yk", None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "yukonaerials",
        "title": "Government of Yukon Geomatics — Historic Sub-Arctic Aerials (1987–2004)",
        "shortTitle": "Yukon Historic Aerials (1987–2004)",
        "badge": "YK",
        "city": "Whitehorse, Dawson City, Klondike, Kluane, Watson Lake & Yukon Territory, Canada",
        "sourceUrl": "https://geomaticsyukon.ca/",
        "publisher": "Government of Yukon — Geomatics Yukon",
        "rights": (
            "Open Government Licence — Yukon historical aerial photography frames (1987–2004) covering "
            "Whitehorse, Dawson City, the Klondike, and Yukon river valleys via Geomatics Yukon."
        ),
        "center": [61.5, -135.5],
        "zoom": 6,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(feats), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "yk": {
                "thumb": f"{YUKON_SRV}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=4326&size=360,360&format=jpg&f=image&mosaicRule=%7B%22mosaicMethod%22%3A%22esriMosaicLockRaster%22%2C%22lockRasterIds%22%3A%5B{{v1}}%5D%7D",
                "preview": f"{YUKON_SRV}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=4326&size=800,800&format=jpg&f=image&mosaicRule=%7B%22mosaicMethod%22%3A%22esriMosaicLockRaster%22%2C%22lockRasterIds%22%3A%5B{{v1}}%5D%7D",
                "full": f"{YUKON_SRV}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=4326&size=1200,1200&format=jpg&f=image&mosaicRule=%7B%22mosaicMethod%22%3A%22esriMosaicLockRaster%22%2C%22lockRasterIds%22%3A%5B{{v1}}%5D%7D",
                "page": "https://geomaticsyukon.ca/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 130. Sonoma County GIS — Wine Country & Coast Historic Aerials (1993 & 2004)
# ---------------------------------------------------------------------------
SONOMA_BASE = "https://socogis.sonomacounty.ca.gov/image/rest/services/Rasters"
SONOMA_SERVICES = [
    ("son93", 1993, "1993", "Ortho_SoCo_USGS_DOQ_1993_WM", "1993 USGS Digital Orthophoto Quadrangles"),
    ("son04", 2004, "2004", "Ortho_SoCo_AirPhotoUSA_2004_WM", "2004 High-Res Color Aerial Survey"),
]


def _sonoma_region(lat: float, lng: float, _rk: str) -> str:
    if 38.39 <= lat <= 38.50 and -122.78 <= lng <= -122.64:
        return "Santa Rosa, Sonoma County, CA"
    if 38.20 <= lat <= 38.36 and -122.70 <= lng <= -122.55:
        return "Petaluma & Southern Sonoma Valley"
    if 38.24 <= lat <= 38.42 and -122.55 <= lng <= -122.38:
        return "Sonoma Valley & Glen Ellen"
    if lat >= 38.56 and lng >= -122.98:
        return "Healdsburg, Cloverdale & Dry Creek Valley"
    if lng <= -122.98:
        return "Bodega Bay, Sea Ranch & Sonoma Coast"
    if 38.46 <= lat <= 38.56 and -123.02 <= lng <= -122.84:
        return "Russian River & Guerneville"
    return "Sonoma County, California"


def build_sonomaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="130/130",
        slug="sonomaaerials",
        title="Sonoma County GIS — Wine Country & Coast Historic Aerials (1993 & 2004)",
        short_title="Sonoma County CA Aerials (1993–2004)",
        badge="SON",
        city="Santa Rosa, Sonoma Valley, Petaluma, Healdsburg, Russian River & Bodega Bay, California",
        source_url="https://socogis.sonomacounty.ca.gov/image/rest/services/Rasters",
        page_url="https://gis-sonomacounty.hub.arcgis.com/",
        publisher="County of Sonoma — Information Systems Department (GIS Central)",
        rights=(
            "Open county GIS 1993 USGS DOQQ and 2004 color historical orthophotos covering Santa Rosa, "
            "Sonoma Valley, Petaluma, Russian River, and the Sonoma Coast in California."
        ),
        center=[38.48, -122.82],
        zoom=10,
        base_url=SONOMA_BASE,
        services=SONOMA_SERVICES,
        lat_bounds=(38.08, 38.90),
        lng_bounds=(-123.60, -122.30),
        region_fn=_sonoma_region,
        notes_suffix="Sonoma County, California, USA · Sonoma County GIS Central",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 131. UW-Madison Robinson Map Library — Wisconsin Historic Aerials (WHAIFinder, 1947–2001)
# ---------------------------------------------------------------------------
WHAI_FS = "https://services.arcgis.com/HRPe58bUyBqyyiCt/arcgis/rest/services/Wisconsin_Historic_Aerial_Imagery/FeatureServer/0"
WHAI_S3_PREFIX = "https://web.s3.wisc.edu/rml-aerial-imagery/counties/WI/"


def build_whaifinder(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[131/141] Building UW-Madison Robinson Map Library — Wisconsin Historic Aerials (1947–2001)...", flush=True)
    cache_file = (raw_cache / "whaifinder_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        features = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        features = []
        offset = 0
        page_sz = 2000
        where = (
            "acquisition_year>=1942 AND acquisition_year<=2004 "
            "AND jpeg_download_url IS NOT NULL AND jpeg_download_url <> '' "
            "AND jpeg_filesize_MB<=8"
        )
        out_fields = (
            "OBJECTID,county_centerpoint_location,acquisition_year,acquisition_date_start,"
            "photo_common_name,exposure_type,source_organization,roll_number,frame_number,"
            "map_scale_denom,jpeg_download_url,jpeg_filesize_MB"
        )
        while True:
            qurl = WHAI_FS + "/query?" + urllib.parse.urlencode({
                "where": where,
                "outFields": out_fields,
                "returnGeometry": "true",
                "outSR": "4326",
                "orderByFields": "OBJECTID ASC",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_sz),
                "f": "json",
            })
            data = json.loads(fetch_bytes(qurl, timeout=60).decode("utf-8", errors="replace"))
            batch = data.get("features") or []
            if not batch:
                break
            features.extend(batch)
            print(f"  [whaifinder] fetched {len(features):,} frames...", flush=True)
            if len(batch) < page_sz and not data.get("exceededTransferLimit"):
                break
            offset += len(batch)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(features, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for f in features:
        a = f.get("attributes") or {}
        geom = f.get("geometry") or {}
        lng, lat = geom.get("x"), geom.get("y")
        if lat is None or lng is None:
            continue
        lat_f, lng_f = float(lat), float(lng)
        if not (42.40 <= lat_f <= 47.25 and -93.05 <= lng_f <= -86.65):
            continue
        yr = a.get("acquisition_year")
        if yr is None:
            continue
        yr_i = int(yr)
        if not (1942 <= yr_i <= 2004):
            continue
        jurl = str(a.get("jpeg_download_url") or "").strip()
        if not jurl.startswith(WHAI_S3_PREFIX):
            continue
        img_key = jurl[len(WHAI_S3_PREFIX):]
        if not img_key or not img_key.lower().endswith((".jpg", ".jpeg")):
            continue
        oid = a.get("OBJECTID")
        pid = f"whai_{oid}"
        if pid in seen:
            continue
        seen.add(pid)
        county = clean_str(a.get("county_centerpoint_location") or "", max_len=40)
        place = f"{county} County, Wisconsin" if county else "Wisconsin, USA"
        raw_name = clean_str(a.get("photo_common_name") or "", max_len=120)
        roll = clean_str(a.get("roll_number") or "", max_len=24)
        frame = clean_str(a.get("frame_number") or "", max_len=24)
        if raw_name:
            title = clean_str(f"{raw_name} — Historic Aerial", max_len=145)
        elif roll or frame:
            rf = "-".join(x for x in (roll, frame) if x)
            title = clean_str(f"{place} ({yr_i}) Aerial — Frame {rf}", max_len=145)
        else:
            title = clean_str(f"{place} ({yr_i}) Historic Aerial #{oid}", max_len=145)
        dt_start = clean_str(a.get("acquisition_date_start") or "", max_len=16)
        year_label = dt_start if re.match(r"^\d{4}-\d{2}-\d{2}$", dt_start) else str(yr_i)
        exp_t = clean_str(a.get("exposure_type") or "", max_len=40)
        src_org = clean_str(a.get("source_organization") or "", max_len=50)
        scale = a.get("map_scale_denom")
        parts = [place]
        if exp_t:
            parts.append(exp_t)
        if scale and int(scale) > 0:
            parts.append(f"1:{int(scale):,}")
        if src_org:
            parts.append(src_org)
        parts.append("UW-Madison Robinson Map Library (WHAIFinder)")
        notes = clean_str(" · ".join(parts), max_len=190)
        buckets[(round(lat_f, 5), round(lng_f, 5))].append(
            [pid, title, year_label, yr_i, notes, 1200, 1200, img_key, None, None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "whaifinder",
        "title": "UW-Madison Robinson Map Library — Wisconsin Historic Aerials (1947–2001)",
        "shortTitle": "Wisconsin Historic Aerials (WHAIFinder 1947–2001)",
        "badge": "WHA",
        "city": "Statewide Wisconsin — 72 Counties (UW-Madison Robinson Map Library & Wisconsin SCO)",
        "sourceUrl": "https://maps.sco.wisc.edu/WHAIFinder/",
        "publisher": "Arthur H. Robinson Map Library (UW-Madison) & Wisconsin State Cartographer's Office",
        "rights": (
            "Public domain postwar USDA, WDNR, and Wisconsin historic aerial photography prints (1947–2001, <=8 MB web JPEGs, "
            "zero overlap with 1937–1941 WHAIFinder flights) digitized by the UW-Madison Robinson Map Library."
        ),
        "center": [44.55, -89.85],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": max(len(features), count),
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{WHAI_S3_PREFIX}{{v}}",
                "preview": f"{WHAI_S3_PREFIX}{{v}}",
                "full": f"{WHAI_S3_PREFIX}{{v}}",
                "page": "https://maps.sco.wisc.edu/WHAIFinder/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 132. Miami-Dade County GIS — Miami, Beaches & Everglades Historic Aerials (1999–2003)
# ---------------------------------------------------------------------------
MIAMIDADE_BASE = "https://imageserverintra.miamidade.gov/arcgis/rest/services"
MIAMIDADE_SERVICES = [
    ("mia99", 1999, "1999", "Woolpert1999", "1999 Miami-Dade County High-Res Orthophotos"),
    ("mia01", 2001, "2001", "Woolpert2001", "2001 Miami-Dade County High-Res Orthophotos"),
    ("mia03", 2003, "2003", "Woolpert2003", "2003 Miami-Dade County High-Res Orthophotos"),
]


def _miamidade_region(lat: float, lng: float, _rk: str) -> str:
    if 25.74 <= lat <= 25.88 and lng >= -80.16:
        return "Miami Beach & Biscayne Bay Islands"
    if 25.73 <= lat <= 25.82 and -80.24 <= lng <= -80.16:
        return "Downtown Miami, Brickell & PortMiami"
    if 25.67 <= lat <= 25.77 and -80.32 <= lng <= -80.22:
        return "Coral Gables, Coconut Grove & South Miami"
    if lat >= 25.84 and lng >= -80.38:
        return "Hialeah, North Miami & Aventura"
    if 25.60 <= lat <= 25.73 and -80.44 <= lng <= -80.28:
        return "Kendall, Pinecrest & Palmetto Bay"
    if lat <= 25.55 and lng >= -80.58:
        return "Homestead, Redland & Biscayne National Park"
    if lng <= -80.46:
        return "Everglades & Western Miami-Dade"
    return "Miami-Dade County, Florida"


def build_miamidadeaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="132/141",
        slug="miamidadeaerials",
        title="Miami-Dade County GIS — Miami, Beaches & Everglades Historic Aerials (1999–2003)",
        short_title="Miami-Dade FL Aerials (1999–2003)",
        badge="MIA",
        city="Miami, Miami Beach, Coral Gables, Hialeah, Kendall, Homestead & Everglades, Florida",
        source_url="https://imageserverintra.miamidade.gov/arcgis/rest/services",
        page_url="https://gis-mdc.opendata.arcgis.com/",
        publisher="Miami-Dade County — Information Technology Department (Enterprise GIS)",
        rights=(
            "Open county GIS historical orthophoto surveys (1999, 2001 & 2003) covering Downtown Miami, "
            "Miami Beach, Coral Gables, Hialeah, Homestead, Biscayne Bay, and the Everglades."
        ),
        center=[25.76, -80.25],
        zoom=10,
        base_url=MIAMIDADE_BASE,
        services=MIAMIDADE_SERVICES,
        lat_bounds=(25.10, 26.02),
        lng_bounds=(-80.95, -80.05),
        region_fn=_miamidade_region,
        notes_suffix="Miami-Dade County, Florida, USA · Miami-Dade Open GIS",
        page_size=500,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 133. Illinois State Geological Survey (ISGS) — Chicago & Illinois Historic Aerials (1938–2004)
# ---------------------------------------------------------------------------
ISGS_IL_BASE = "https://data.isgs.illinois.edu/arcgis/rest/services/Imagery"
ISGS_IL_SERVICES = [
    ("ilcook38", 1938, "1938–1939", "IL_Cook_1938_39", "1938–1939 USDA Cook County & Chicago B&W Aerials"),
    ("illas39", 1939, "1939", "IL_LaSalle_1939", "1939 USDA LaSalle County & Illinois Valley B&W Aerials"),
    ("illake85", 1985, "1984–1986", "IL_Lake_1984_86", "1984–1986 Lake County & North Shore Aerials"),
    ("ilcua88", 1988, "1988", "IL_CUA_1988", "1988 Chicago Urban Area Aerial Survey"),
    ("ilnaip04", 2004, "2004", "IL_NAIP_2004", "2004 Statewide Illinois Color-Infrared Aerials"),
]


def _isgs_il_region(lat: float, lng: float, rk: str) -> str:
    if rk in ("ilcook38", "ilcua88") or (41.60 <= lat <= 42.16 and -88.30 <= lng <= -87.50):
        return "Chicago & Cook County, Illinois"
    if rk == "illake85" or (lat >= 42.15 and lng >= -88.22):
        return "Lake County & North Shore, Illinois"
    if rk == "illas39" or (41.10 <= lat <= 41.65 and -89.20 <= lng <= -88.55):
        return "LaSalle County & Illinois River Valley"
    if lat >= 41.95 and lng < -88.30:
        return "Rockford & Northern Illinois"
    if 40.45 <= lat <= 41.10 and -90.00 <= lng <= -88.90:
        return "Peoria, Bloomington & Central Illinois"
    if 39.60 <= lat <= 40.25 and -90.00 <= lng <= -89.20:
        return "Springfield & Sangamon Valley, IL"
    if 39.80 <= lat <= 40.40 and lng >= -88.60:
        return "Champaign-Urbana & East Central Illinois"
    if 38.30 <= lat <= 39.00 and lng <= -89.70:
        return "Metro East & Mississippi River Valley, IL"
    if lat < 38.30:
        return "Southern Illinois & Shawnee Hills"
    return "Illinois, USA"


def build_isgsillinois(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="133/141",
        slug="isgsillinois",
        title="Illinois State Geological Survey (ISGS) — Chicago & Illinois Historic Aerials (1938–2004)",
        short_title="Illinois & Chicago Historic Aerials (1938–2004)",
        badge="IL38",
        city="Chicago, Cook County, Lake County, LaSalle, Springfield, Peoria & Statewide Illinois",
        source_url="https://clearinghouse.isgs.illinois.edu/",
        page_url="https://clearinghouse.isgs.illinois.edu/",
        publisher="Illinois State Geological Survey (ISGS) — Prairie Research Institute, UIUC",
        rights=(
            "Public domain USDA and state historical aerial surveys (1938–39 Chicago/Cook County, 1939 LaSalle, "
            "1984–86 Lake County, 1988 Chicago Urban Area, and 2004 Statewide Illinois) via ISGS Clearinghouse."
        ),
        center=[40.85, -88.95],
        zoom=7,
        base_url=ISGS_IL_BASE,
        services=ISGS_IL_SERVICES,
        lat_bounds=(36.90, 42.55),
        lng_bounds=(-91.55, -87.45),
        region_fn=_isgs_il_region,
        notes_suffix="Illinois, USA · Illinois State Geological Survey (ISGS)",
        page_size=400,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 134. Thurston County GIS — Olympia & South Puget Sound Historic Aerials (1996–2003)
# ---------------------------------------------------------------------------
THURSTON_BASE = "https://tconline.co.thurston.wa.us/imageserver/rest/services/Public"
THURSTON_SERVICES = [
    ("oly96", 1996, "1996", "Photos1996_Public", "1996 Thurston County High-Res Orthophotos"),
    ("oly00", 2000, "2000", "Photos2000_Public", "2000 Thurston County Orthophoto Survey"),
    ("oly03", 2003, "2003", "Photos2003_Public", "2003 Thurston County Orthophoto Survey"),
]


def _thurston_region(lat: float, lng: float, _rk: str) -> str:
    if 47.01 <= lat <= 47.09 and -122.95 <= lng <= -122.84:
        return "Olympia & Budd Inlet, WA"
    if 47.00 <= lat <= 47.12 and lng >= -122.84:
        return "Lacey & Nisqually Reach, WA"
    if 46.94 <= lat <= 47.02 and -122.96 <= lng <= -122.84:
        return "Tumwater & Deschutes Valley, WA"
    if lng >= -122.72:
        return "Yelm, Rainier & Nisqually Valley"
    if lat <= 46.88 and lng <= -122.92:
        return "Rochester, Grand Mound & Black River"
    if lat <= 46.92:
        return "Tenino, Bucoda & South Thurston Co."
    if lat >= 47.09:
        return "South Puget Sound Peninsulas & Inlets"
    return "Thurston County, Washington"


def build_thurstonaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="134/141",
        slug="thurstonaerials",
        title="Thurston County GIS — Olympia & South Puget Sound Historic Aerials (1996–2003)",
        short_title="Olympia & Thurston Co. WA Aerials (1996–2003)",
        badge="OLY",
        city="Olympia, Lacey, Tumwater, Yelm, Tenino & South Puget Sound, Washington",
        source_url="https://tconline.co.thurston.wa.us/imageserver/rest/services/Public",
        page_url="https://www.thurstoncountywa.gov/departments/geodata",
        publisher="Thurston County GeoData Center (Washington)",
        rights=(
            "Open county GIS historical orthophoto surveys (1996, 2000 & 2003) covering Olympia, "
            "Lacey, Tumwater, Yelm, and South Puget Sound in Thurston County, Washington."
        ),
        center=[46.97, -122.86],
        zoom=10,
        base_url=THURSTON_BASE,
        services=THURSTON_SERVICES,
        lat_bounds=(46.72, 47.22),
        lng_bounds=(-123.25, -122.15),
        region_fn=_thurston_region,
        notes_suffix="Thurston County, Washington, USA · Thurston GeoData",
        page_size=400,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 135. City of El Paso GIS — Borderland & Franklin Mountains Historic Aerials (1956–2003)
# ---------------------------------------------------------------------------
ELPASO_BASE = "https://gis.elpasotexas.gov/imagery/rest/services"
ELPASO_SERVICES = [
    ("elp56", 1956, "1956", "Imagery1956", "1956 Historic B&W Borderland Aerial Survey"),
    ("elp96", 1996, "1996", "Imagery1996", "1996 El Paso Historic Aerial Survey"),
    ("elp97", 1997, "1997", "Imagery1997", "1997 El Paso Historic Orthophoto Survey"),
    ("elp02", 2002, "2002", "Imagery2002", "2002 El Paso Color Orthophoto Survey"),
    ("elp03", 2003, "2003", "Imagery2003", "2003 El Paso High-Res Orthophotos"),
]


def _elpaso_region(lat: float, lng: float, _rk: str) -> str:
    if 31.74 <= lat <= 31.80 and -106.52 <= lng <= -106.44:
        return "Downtown El Paso, UTEP & Rio Grande"
    if lat >= 31.82 and lng <= -106.48:
        return "West El Paso & Upper Rio Grande Valley"
    if lat >= 31.82 and lng > -106.48:
        return "Northeast El Paso, Fort Bliss & Franklin Mtns."
    if lat <= 31.73 and lng >= -106.38:
        return "Lower Valley, Ysleta & Socorro, TX"
    if lng >= -106.38:
        return "East El Paso & Horizon Corridor"
    return "El Paso & Borderland, Texas"


def build_elpasoaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="135/141",
        slug="elpasoaerials",
        title="City of El Paso GIS — Borderland & Franklin Mountains Historic Aerials (1956–2003)",
        short_title="El Paso TX Historic Aerials (1956–2003)",
        badge="ELP",
        city="Downtown El Paso, Fort Bliss, Franklin Mountains, Ysleta & Rio Grande Valley, Texas",
        source_url="https://gis.elpasotexas.gov/imagery/rest/services",
        page_url="https://www.elpasotexas.gov/",
        publisher="City of El Paso — Information Technology & GIS Services",
        rights=(
            "Open municipal GIS historical aerial photography spanning 5 surveys (1956, 1996, 1997, 2002 & 2003) "
            "across El Paso, the Franklin Mountains, Fort Bliss, and the Rio Grande borderland in Texas."
        ),
        center=[31.80, -106.42],
        zoom=10,
        base_url=ELPASO_BASE,
        services=ELPASO_SERVICES,
        lat_bounds=(31.45, 32.02),
        lng_bounds=(-106.68, -105.95),
        region_fn=_elpaso_region,
        notes_suffix="El Paso, Texas, USA · City of El Paso Open GIS",
        page_size=400,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 136. Rock County GIS — Janesville & Beloit Historic Aerials (1950–1996)
# ---------------------------------------------------------------------------
ROCKWI_BASE = "https://rockgis.co.rock.wi.us/rockpub/rest/services/Imagery"
ROCKWI_SERVICES = [
    ("rwi50", 1950, "1950", "Scanned_1950_RockCounty", "1950 USDA Historic B&W Aerial Survey"),
    ("rwi66", 1966, "1966", "Scanned_1966_RockCounty", "1966 Historic B&W Aerial Survey"),
    ("rwi69", 1969, "1969", "Scanned_1969_RockCounty", "1969 Historic B&W Aerial Survey"),
    ("rwi78", 1978, "1978", "Scanned_1978_RockCounty", "1978 Historic B&W Aerial Survey"),
    ("rwi90", 1990, "1990", "Scanned_1990_RockCounty", "1990 Historic Orthophoto Survey"),
    ("rwi96", 1996, "1996", "Ortho_1996_Janesville", "1996 Janesville High-Res Orthophotos"),
]


def _rockwi_region(lat: float, lng: float, rk: str) -> str:
    if rk == "rwi96" or (42.63 <= lat <= 42.73 and -89.08 <= lng <= -88.95):
        return "Janesville & Rock River, WI"
    if lat <= 42.57 and -89.10 <= lng <= -88.95:
        return "Beloit & Wisconsin-Illinois Stateline"
    if lat >= 42.75 and lng >= -89.02:
        return "Milton & Lake Koshkonong, WI"
    if lat >= 42.74 and lng < -89.02:
        return "Edgerton & Evansville, WI"
    if lng >= -88.92:
        return "Clinton & Eastern Rock County, WI"
    return "Rock County, Southern Wisconsin"


def build_rockcountywi(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="136/141",
        slug="rockcountywi",
        title="Rock County GIS — Janesville & Beloit Historic Aerials (1950–1996)",
        short_title="Rock County WI Aerials (1950–1996)",
        badge="RWI",
        city="Janesville, Beloit, Milton, Edgerton, Evansville & Rock River Valley, Wisconsin",
        source_url="https://rockgis.co.rock.wi.us/rockpub/rest/services/Imagery",
        page_url="https://www.co.rock.wi.us/departments/planning-economic-community-development/gis",
        publisher="Rock County Planning & Development — GIS Services (Wisconsin)",
        rights=(
            "Open county GIS historical aerial surveys across 6 decades (1950, 1966, 1969, 1978, 1990 & 1996) "
            "covering Janesville, Beloit, Milton, and the Rock River Valley in southern Wisconsin."
        ),
        center=[42.67, -89.04],
        zoom=10,
        base_url=ROCKWI_BASE,
        services=ROCKWI_SERVICES,
        lat_bounds=(42.48, 42.87),
        lng_bounds=(-89.38, -88.76),
        region_fn=_rockwi_region,
        notes_suffix="Rock County, Wisconsin, USA · Rock County GIS",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 137. Deseronto Archives — Historic Bay of Quinte, WWI Aviation & Ontario (1880–2001)
# ---------------------------------------------------------------------------
_DES_CODE_RE = re.compile(
    r"^(?:RATHCO|DPL|20\d\d\.\d+|19\d\d\.\d+|IMG[_\s-]?\d+|DSC|Photo\s+\d+|Album\s+\d+|No\.\s*\d+|Scan\s*\d+)",
    re.I,
)
_DES_NONPHOTO_RE = re.compile(
    r"(?:^(?:Illustration\s+of|Cross-section\s+of|Plan\s+of\s+the|Letter\s+from|Marriage\s+certificate\s+of)\b|\bfire\s+insurance\s+plan\b)",
    re.I,
)


def _deseronto_title(raw_t: str, desc: str, _cats: str) -> tuple[str | None, str]:
    t = _GLAM_FLICKR_ID_RE.sub("", raw_t).strip().strip('"').strip()
    if _DES_CODE_RE.match(t) or len(t) < 8:
        d1 = re.split(r"[\n\r]+", desc.strip())[0].strip() if desc else ""
        d1 = re.sub(r"^(?:Title|Caption|Description)\s*:\s*", "", d1, flags=re.I).strip().strip('"')
        if len(d1) >= 10:
            t = d1[:145]
    if _DES_NONPHOTO_RE.search(t):
        return None, ""
    return (t or raw_t), ""


def _deseronto_place(lat: float, lng: float, desc: str) -> str:
    txt = desc[:320]
    for name in [
        "Camp Mohawk", "Camp Rathbun", "Camp Borden", "Sandbanks", "Picton",
        "Napanee", "Belleville", "Kingston", "Trenton", "Shannonville",
        "Tyendinaga", "Amherst Island", "Toronto", "Ottawa", "Montreal",
    ]:
        if re.search(rf"\b{re.escape(name)}\b", txt, re.I):
            return f"{name}, Ontario, Canada"
    if 44.16 <= lat <= 44.24 and -77.12 <= lng <= -76.98:
        return "Deseronto & Bay of Quinte, Ontario"
    if 43.80 <= lat <= 44.50 and -77.60 <= lng <= -76.40:
        return "Bay of Quinte & Prince Edward County, Ontario"
    if 41.5 <= lat <= 56.8 and -95.2 <= lng <= -74.0:
        return "Ontario, Canada"
    return "Canada (Deseronto Archives)"


def build_deserontoarchives(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="137/141",
        slug="deserontoarchives",
        title="Deseronto Archives — Historic Bay of Quinte, WWI Aviation & Ontario (1875–2001)",
        short_title="Deseronto Archives Ontario",
        badge="DES",
        city="Deseronto, Bay of Quinte, Camp Mohawk, Camp Rathbun, Napanee & Prince Edward County, Ontario",
        source_url="https://commons.wikimedia.org/wiki/Category:Photographs_in_the_Deseronto_Archives",
        publisher="Deseronto Archives, Town of Deseronto (via Flickr Commons / Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Deseronto, the Rathbun lumber & shipbuilding era, "
            "WWI Royal Flying Corps airfields (Camp Mohawk & Camp Rathbun), and Ontario streetscapes (Public Domain / No Known Copyright)."
        ),
        center=[44.20, -77.05],
        zoom=11,
        queries=[
            ('filetype:bitmap incategory:"Photographs in the Deseronto Archives" nearcoord:20000km,0,0', 1200),
        ],
        place_fn=_deseronto_place,
        institution_label="Deseronto Archives",
        title_clean_fn=_deseronto_title,
        extra_nonphoto_re=_DES_NONPHOTO_RE,
        reject_modern_exif=True,
        suppress_credit_re=re.compile(r"deseronto\s+archives", re.I),
    )


# ---------------------------------------------------------------------------
# 138. City of Brampton GIS — Greater Toronto Area Historic Aerials (1994 & 2002)
# ---------------------------------------------------------------------------
BRAMPTON_BASE = "https://maps1.brampton.ca/image/rest/services/Imagery"
BRAMPTON_SERVICES = [
    ("brm94", 1994, "1994", "BRAM1994S_SID_MOSAIC", "1994 Spring Color Orthophoto Survey"),
    ("brm02", 2002, "2002", "BRAM2002S_SID_MOSAIC", "2002 Spring Color Orthophoto Survey"),
]


def _brampton_region(lat: float, lng: float, _rk: str) -> str:
    if 43.67 <= lat <= 43.71 and -79.79 <= lng <= -79.73:
        return "Downtown Brampton & Etobicoke Creek, ON"
    if 43.69 <= lat <= 43.76 and -79.74 <= lng <= -79.67:
        return "Bramalea, Brampton, Ontario"
    if lat >= 43.73 and -79.82 <= lng <= -79.74:
        return "Heart Lake & North Brampton, ON"
    if lng <= -79.80:
        return "Mount Pleasant & Credit Valley, Brampton"
    if lng >= -79.67:
        return "Goreway, Clairville & East Brampton, ON"
    return "Brampton, Greater Toronto Area, Ontario"


def build_bramptonaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="138/141",
        slug="bramptonaerials",
        title="City of Brampton GIS — Greater Toronto Area Historic Aerials (1994 & 2002)",
        short_title="Brampton ON Historic Aerials (1994–2002)",
        badge="BRM",
        city="Downtown Brampton, Bramalea, Heart Lake, Credit Valley & Greater Toronto Area, Ontario",
        source_url="https://maps1.brampton.ca/image/rest/services/Imagery",
        page_url="https://geohub.brampton.ca/",
        publisher="City of Brampton — GeoHub & Enterprise GIS (Ontario)",
        rights=(
            "Open municipal GIS spring color historical orthophotos (1994 & 2002) covering Brampton, "
            "Bramalea, Heart Lake, and the Credit River Valley in the Greater Toronto Area, Ontario."
        ),
        center=[43.72, -79.76],
        zoom=11,
        base_url=BRAMPTON_BASE,
        services=BRAMPTON_SERVICES,
        lat_bounds=(43.60, 43.84),
        lng_bounds=(-79.92, -79.58),
        region_fn=_brampton_region,
        notes_suffix="Brampton, Ontario, Canada · City of Brampton GeoHub",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 139. Landesarchiv Baden-Württemberg — Historic Southwest Germany Archive (1910–2003)
# ---------------------------------------------------------------------------
_LABW_SUFFIX_RE = re.compile(r"\s*-\s*LABW\s*-.*$", re.I)


def _labw_title(raw_t: str, desc: str, _cats: str) -> tuple[str | None, str]:
    m_frame = re.search(r"Nr\.\s*\d+\s*-(\d+)\s*$", raw_t)
    t = _LABW_SUFFIX_RE.sub("", raw_t).strip()
    t = re.sub(r"\s+-\s+", ": ", t, count=1) if re.match(r"^[A-ZÄÖÜ][a-zäöüß]+-\s", t) else t
    t = re.sub(r"^([A-ZÄÖÜ][a-zäöüß\s]+)-\s+", r"\1: ", t)
    if t.lower().startswith("bildflug "):
        loc_txt = ""
        if desc:
            m_loc = re.search(r"Bildnummer\s+[\d-]+\s*[-–.]\s*(.+)", desc)
            if m_loc:
                loc_txt = re.sub(r"\s*Bild\s+ist\s+ges[üu]det!?\s*", "", m_loc.group(1), flags=re.I).strip(" .")
        if len(loc_txt) >= 8:
            t = f"Aerial Survey (Bildflug): {loc_txt[:115]}"
        else:
            m_bf = re.match(r"Bildflug\s+(\d+),\s*Streifen\s+(\d+),\s*Bildnummer\s+([\d-]+)", t, re.I)
            if m_bf:
                fr = f" #{m_frame.group(1)}" if m_frame else ""
                t = f"Aerial Survey — Bildflug {m_bf.group(1)}, Strip {m_bf.group(2)} (Frames {m_bf.group(3)}{fr})"
    return (t or raw_t), ""


def _labw_place(lat: float, lng: float, desc: str) -> str:
    txt = desc[:300]
    for city in [
        "Stuttgart", "Freiburg", "Karlsruhe", "Mannheim", "Heidelberg", "Ulm",
        "Konstanz", "Tübingen", "Reutlingen", "Heilbronn", "Pforzheim", "Baden-Baden",
        "Bad Mergentheim", "Sigmaringen", "Rottweil", "Nürnberg", "Würzburg", "Berlin",
        "München", "Augsburg", "Esslingen", "Ludwigsburg", "Münsingen", "Adelsheim",
        "Buchen", "Walldürn", "Wertheim", "Mosbach", "Köln", "Cologne", "Frankfurt",
        "Düsseldorf", "Hamburg", "Offenburg", "Ravensburg", "Friedrichshafen",
        "Schwäbisch Hall", "Aalen", "Bruchsal", "Rastatt", "Lahr", "Lörrach",
        "Mainz", "Wiesbaden", "Speyer", "Worms", "Darmstadt",
    ]:
        if re.search(rf"\b{re.escape(city)}\b", txt, re.I):
            return f"{city}, Germany"
    if 47.50 <= lat <= 49.80 and 7.50 <= lng <= 10.50:
        return "Baden-Württemberg, Germany"
    if 47.20 <= lat <= 55.10 and 5.80 <= lng <= 15.10:
        return "Germany (Landesarchiv Baden-Württemberg)"
    return "Central Europe (Landesarchiv Baden-Württemberg)"


def build_landesarchivbw(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="139/141",
        slug="landesarchivbw",
        title="Landesarchiv Baden-Württemberg — Historic Southwest Germany Archive (1910–2003)",
        short_title="Landesarchiv Baden-Württemberg",
        badge="LABW",
        city="Stuttgart, Freiburg, Karlsruhe, Bad Mergentheim, Reutlingen, Ulm, Würzburg & Nuremberg, Germany",
        source_url="https://commons.wikimedia.org/wiki/Category:Files_from_Landesarchiv_Baden-W%C3%BCrttemberg_uploaded_by_CuratorBot",
        publisher="Landesarchiv Baden-Württemberg (Hauptstaatsarchiv Stuttgart / Staatsarchive Freiburg, Karlsruhe & Sigmaringen)",
        rights=(
            "Geolocated historical photographs, Willy Pragher streetscapes, and 1953 aerial surveys from "
            "Landesarchiv Baden-Württemberg (CC BY / Public Domain via Wikimedia Commons)."
        ),
        center=[48.78, 9.18],
        zoom=7,
        queries=[
            ('filetype:bitmap incategory:"Files from Landesarchiv Baden-Württemberg uploaded by CuratorBot" nearcoord:20000km,0,0', 600),
        ],
        place_fn=_labw_place,
        institution_label="Landesarchiv Baden-Württemberg",
        title_clean_fn=_labw_title,
        suppress_credit_re=re.compile(r"landesarchiv|staatsarchiv", re.I),
    )


# ---------------------------------------------------------------------------
# 140. Texas State Library & Archives Commission (TSLAC) — Historic Texas (1905–1975)
# ---------------------------------------------------------------------------
_TSLAC_NONPHOTO_RE = re.compile(
    r"(?:\bSP\.?\s*\d|\b(?:draftsman|pencil\s+on|ink\s+on|elevation\s+plans?|section\s+plans?|"
    r"front\s+elevation|side\s+elevation|rear\s+elevation|floor\s+plan|waxed\s+paper|"
    r"tissue\s+paper|tracing\s+paper|linen\s+drawing|blueprint|architectural\s+drawing|"
    r"pen\s+and\s+ink|watercolor|watercolour|oil\s+on|sketch|plat\s+of|map\s+of|"
    r"detail\s+sheet|cross\s+section|structural\s+plan|framing\s+plan|roof\s+plan|"
    r"electrical\s+plan|plumbing\s+plan|topographic\s+map|broadside|certificate|letter|"
    r"manuscript|diary|ledger|diagram|schematic|render(?:ing)?|master\s+plan|"
    r"development\s+plan|utilit(?:y|ies)\s+plan|site\s+map|brown\s+line|white\s+tissue|"
    r"tan\s+front\s+paper|paper\s+copy|linen\s+copy|sepia\s+line|black\s+line|blue\s+line|"
    r"ozalid|photostat|vellum|mylar|thumb)\b|\b(?:LN|HT|LD|WD)\s*:\s*\d|artist(?:/designer)?\s*:)",
    re.I,
)
_TSLAC_CODE_RE = re.compile(
    r"^(?:Fannie\s+Ratchford|Hornaday|19\d\d|20\d\d|TSLAC|SP[\.\s-]?\d|Prints?\s+and\s+Photos)",
    re.I,
)
_TSLAC_LOC_RE = re.compile(
    r"Location\s*:\s*(.+?)(?=\s*(?:Specific\s+Date|Early\s+Date|Late\s+Date|Date|Remarks|Collection|Creator|Artist|Photographer|Title|Description)\s*:|\n|\||$)",
    re.I,
)


def _tslac_title(raw_t: str, desc: str, _cats: str) -> tuple[str | None, str]:
    t = _GLAM_FLICKR_ID_RE.sub("", raw_t).strip()
    if _TSLAC_NONPHOTO_RE.search(t) or _TSLAC_NONPHOTO_RE.search(desc[:420]):
        return None, ""
    m_loc = _TSLAC_LOC_RE.search(desc)
    extra_place = re.sub(r"\s+", " ", m_loc.group(1)).strip(" .,;") if m_loc else ""
    m_title = re.search(
        r"Title\s*:\s*(.+?)(?=\s*(?:Location|Specific\s+Date|Early\s+Date|Date|Remarks|Collection)\s*:|\n|\||$)",
        desc,
        re.I,
    )
    if m_title and (_TSLAC_CODE_RE.match(t) or len(t) < 10):
        cand = re.sub(r"\s+", " ", m_title.group(1)).strip(" .,;")
        if cand:
            t = cand
    elif _TSLAC_CODE_RE.match(t) and desc:
        d1 = re.split(r"[\n\r]+", desc.strip())[0].strip()
        d1 = re.sub(r"^(?:Title|Caption|Description)\s*:\s*", "", d1, flags=re.I).strip()
        if len(d1) >= 8 and not re.match(r"^(?:Location|Date|Remarks|Collection)\s*:", d1, re.I):
            t = d1[:140]
    # Strip trailing inline metadata fields ("Location: Austin, Texas Date: 1935") from promoted titles
    t = re.sub(
        r"\s*(?:Location|Specific\s+Date|Early\s+Date|Date|Remarks|Collection)\s*:.*$",
        "",
        t,
        flags=re.I,
    ).strip(" .,;-")
    return (t or raw_t), extra_place


def _tslac_place(lat: float, lng: float, desc: str) -> str:
    m_loc = _TSLAC_LOC_RE.search(desc)
    if m_loc:
        loc = re.sub(r"\s+", " ", m_loc.group(1)).strip(" .,;")
        if loc and "http" not in loc.lower():
            return loc if "texas" in loc.lower() or ", tx" in loc.lower() else f"{loc}, Texas"
    if 30.15 <= lat <= 30.45 and -97.90 <= lng <= -97.60:
        return "Austin, Texas"
    if 29.30 <= lat <= 29.60 and -98.70 <= lng <= -98.35:
        return "San Antonio, Texas"
    if 29.55 <= lat <= 29.95 and -95.70 <= lng <= -95.10:
        return "Houston, Texas"
    if 32.60 <= lat <= 33.00 and -97.50 <= lng <= -96.60:
        return "Dallas–Fort Worth, Texas"
    return "Texas, USA"


def build_texastsla(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="140/141",
        slug="texastsla",
        title="Texas State Library & Archives Commission (TSLAC) — Historic Texas (1905–1975)",
        short_title="Texas State Archives (TSLAC)",
        badge="TXA",
        city="Austin, San Antonio, Galveston, Bastrop, Brazoria, Jefferson & Historic Texas Towns",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_the_Texas_State_Library_and_Archives_Commission_Flickr_stream",
        publisher="Texas State Library and Archives Commission (via Flickr Commons / Wikimedia Commons)",
        rights=(
            "Geolocated historical photographs of Texas architecture, courthouses, historic homes, and towns "
            "(1905–1975; architectural drawings/blueprints excluded) from the Texas State Library & Archives Commission."
        ),
        center=[30.35, -97.70],
        zoom=6,
        queries=[
            ('filetype:bitmap incategory:"Images from the Texas State Library and Archives Commission Flickr stream" nearcoord:20000km,0,0', 1200),
        ],
        place_fn=_tslac_place,
        institution_label="Texas State Library & Archives Commission",
        title_clean_fn=_tslac_title,
        prefer_desc_date=True,
        extra_nonphoto_re=_TSLAC_NONPHOTO_RE,
        suppress_credit_re=re.compile(r"texas\s+state\s+(?:library|archives)", re.I),
    )


# ---------------------------------------------------------------------------
# 141. Niagara Region GIS — Niagara Falls & Peninsula Historic Aerials (2000)
# ---------------------------------------------------------------------------
NIAGARA_BASE = "https://navigator.niagararegion.ca/image/rest/services/imagery"
NIAGARA_SERVICES = [
    ("nia00", 2000, "2000", "Ortho_2000_WGS84", "2000 Niagara Region High-Res Orthophotos"),
]


def _niagara_region(lat: float, lng: float, _rk: str) -> str:
    if 43.04 <= lat <= 43.16 and -79.16 <= lng <= -79.02:
        return "Niagara Falls & Niagara Gorge, ON"
    if 43.13 <= lat <= 43.22 and -79.31 <= lng <= -79.17:
        return "St. Catharines & Port Dalhousie, ON"
    if 43.16 <= lat <= 43.27 and lng >= -79.17:
        return "Niagara-on-the-Lake, Ontario"
    if 42.94 <= lat <= 43.05 and -79.31 <= lng <= -79.16:
        return "Welland & Welland Canal, Ontario"
    if lat <= 42.96 and lng >= -79.08:
        return "Fort Erie & Upper Niagara River, ON"
    if lat <= 42.95 and lng < -79.15:
        return "Port Colborne, Wainfleet & Lake Erie Shore"
    if lng <= -79.35:
        return "Grimsby, Lincoln & Niagara Escarpment, ON"
    return "Niagara Region, Ontario, Canada"


def build_niagaraaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="141/141",
        slug="niagaraaerials",
        title="Niagara Region GIS — Niagara Falls & Peninsula Historic Aerials (2000)",
        short_title="Niagara Region ON Aerials (2000)",
        badge="NIA",
        city="Niagara Falls, St. Catharines, Niagara-on-the-Lake, Welland Canal & Fort Erie, Ontario",
        source_url="https://navigator.niagararegion.ca/image/rest/services/imagery",
        page_url="https://niagaraopendata.ca/",
        publisher="Regional Municipality of Niagara — Enterprise GIS (Niagara Open Data)",
        rights=(
            "Open regional GIS 2000 historical orthophotography covering Niagara Falls, St. Catharines, "
            "Niagara-on-the-Lake, the Welland Canal, Fort Erie, and the Niagara Peninsula, Ontario."
        ),
        center=[43.08, -79.22],
        zoom=10,
        base_url=NIAGARA_BASE,
        services=NIAGARA_SERVICES,
        lat_bounds=(42.80, 43.30),
        lng_bounds=(-79.72, -78.88),
        region_fn=_niagara_region,
        notes_suffix="Niagara Region, Ontario, Canada · Niagara Open Data GIS",
        page_size=250,
        min_fill_ratio=0.35,
    )


# ---------------------------------------------------------------------------
# 142. BEIC Fondo Paolo Monti — Historic Italy Architecture & Street Views (1950–1982)
# ---------------------------------------------------------------------------
_PMO_PREFIX_RE = re.compile(
    r"^\s*Paolo\s+Monti\s*[-–—]\s*(?:Serie\s+fotografica|Servizio\s+fotografico)\s*",
    re.I,
)
_PMO_BEIC_RE = re.compile(r"\s*[-–—]\s*BEIC\s*(\d+)\s*$", re.I)
_PMO_CITY_YR_RE = re.compile(r"\(([^(),]{2,42})(?:,\s*(?:19\d\d|ca\.?\s*19\d\d))?\)")
_PMO_SERV_RE = re.compile(r"\b(?:Servizio|Serie)\s+fotografic[oa]\s*:.*$", re.I | re.S)


def _paolomonti_place(lat: float, lng: float, desc: str) -> str:
    if 45.38 <= lat <= 45.55 and 9.05 <= lng <= 9.32:
        return "Milan (Milano), Lombardy, Italy"
    if 44.44 <= lat <= 44.56 and 11.25 <= lng <= 11.42:
        return "Bologna, Emilia-Romagna, Italy"
    if 45.38 <= lat <= 45.52 and 12.22 <= lng <= 12.42:
        return "Venice (Venezia), Veneto, Italy"
    if 43.72 <= lat <= 43.84 and 11.16 <= lng <= 11.34:
        return "Florence (Firenze), Tuscany, Italy"
    if 41.80 <= lat <= 42.00 and 12.38 <= lng <= 12.62:
        return "Rome (Roma), Lazio, Italy"
    if 44.36 <= lat <= 44.47 and 8.82 <= lng <= 9.04:
        return "Genoa (Genova), Liguria, Italy"
    if 40.78 <= lat <= 40.92 and 14.16 <= lng <= 14.34:
        return "Naples (Napoli), Campania, Italy"
    if 45.00 <= lat <= 45.14 and 7.58 <= lng <= 7.78:
        return "Turin (Torino), Piedmont, Italy"
    if 45.38 <= lat <= 45.49 and 10.92 <= lng <= 11.06:
        return "Verona, Veneto, Italy"
    if 44.78 <= lat <= 44.88 and 11.56 <= lng <= 11.68:
        return "Ferrara, Emilia-Romagna, Italy"
    if 44.75 <= lat <= 44.85 and 10.26 <= lng <= 10.39:
        return "Parma, Emilia-Romagna, Italy"
    if 44.60 <= lat <= 44.70 and 10.86 <= lng <= 10.99:
        return "Modena, Emilia-Romagna, Italy"
    if 45.49 <= lat <= 45.59 and 10.15 <= lng <= 10.29:
        return "Brescia, Lombardy, Italy"
    if 45.66 <= lat <= 45.74 and 9.61 <= lng <= 9.73:
        return "Bergamo, Lombardy, Italy"
    if lat >= 45.00 and lng < 8.60:
        return "Piedmont & Liguria, Italy"
    if lat >= 45.00 and lng < 10.70:
        return "Lombardy, Italy"
    if lat >= 45.00:
        return "Veneto & Friuli-Venezia Giulia, Italy"
    if 44.00 <= lat < 45.00:
        return "Emilia-Romagna, Italy"
    if 42.70 <= lat < 44.00 and lng < 12.10:
        return "Tuscany, Italy"
    if 42.30 <= lat < 44.00:
        return "Umbria, Marche & Central Italy"
    if 40.20 <= lat < 42.30:
        return "Lazio, Campania & Apulia, Italy"
    if lat < 38.50 and lng < 15.80:
        return "Sicily (Sicilia), Italy"
    if lng < 10.00 and lat < 41.50:
        return "Sardinia (Sardegna), Italy"
    return "Italy"


def _paolomonti_title(raw_t: str, desc: str, cats: str) -> tuple[str | None, str]:
    blob = f"{raw_t} {desc} {cats}".lower()
    if "paolo monti" not in blob:
        return None, ""
    beic_m = _PMO_BEIC_RE.search(raw_t)
    beic_id = beic_m.group(1) if beic_m else ""
    city_m = _PMO_CITY_YR_RE.search(raw_t)
    city_hint = city_m.group(1).strip(" .,;-") if city_m else ""
    # Prefer rich architectural caption before "Servizio fotografico :" boilerplate
    d_clean = re.sub(r"\s+", " ", desc).strip()
    d_head = _PMO_SERV_RE.sub("", d_clean).strip(" .,;:-/")
    d_head = re.sub(r"^(?:Description|Descrizione|Titolo)\s*:\s*", "", d_head, flags=re.I).strip()
    if len(d_head) >= 12 and not d_head.lower().startswith(("strisce:", "foglio:", "negativo", "diapositiva")):
        title_out = d_head[:142].rstrip(" .,;-")
    else:
        base = _PMO_BEIC_RE.sub("", _PMO_PREFIX_RE.sub("", raw_t)).strip(" ()-,;:")
        if city_hint:
            title_out = f"{city_hint} — Architectural & Street Study" + (f" (BEIC {beic_id})" if beic_id else "")
        elif base:
            title_out = base + (f" (BEIC {beic_id})" if beic_id else "")
        else:
            title_out = f"Paolo Monti Study (BEIC {beic_id})" if beic_id else raw_t
    extra_place = f"{city_hint}, Italy" if (city_hint and len(city_hint) <= 32 and not re.search(r"\d{4}", city_hint)) else ""
    return title_out, extra_place


def build_paolomonti(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="142/150",
        slug="paolomonti",
        title="BEIC Fondo Paolo Monti — Historic Italy Architecture & Street Views (1950–1982)",
        short_title="BEIC Paolo Monti Italy (1950–1982)",
        badge="PMO",
        city="Milan, Bologna, Venice, Florence, Rome, Genoa, Naples, Verona, Ferrara & All Italy",
        source_url="https://commons.wikimedia.org/wiki/Category:Photographs_by_Paolo_Monti",
        publisher="BEIC — Biblioteca Europea di Informazione e Cultura · Fondo Paolo Monti (CC BY-SA 4.0 via Commons)",
        rights=(
            "Geolocated 1950–1982 Italian architectural and urban documentary photographs by master photographer "
            "Paolo Monti (1908–1982), digitized from Fondo Paolo Monti by BEIC (CC BY-SA 4.0 via Wikimedia Commons)."
        ),
        center=[44.65, 10.95],
        zoom=6,
        queries=[
            ('filetype:bitmap nearcoord:900km,42.30,12.50 "Paolo Monti" "BEIC" intitle:/195[0-9]/', 800),
            ('filetype:bitmap nearcoord:900km,42.30,12.50 "Paolo Monti" "BEIC" intitle:/196[0-4]/', 1500),
            ('filetype:bitmap nearcoord:900km,42.30,12.50 "Paolo Monti" "BEIC" intitle:/196[5-9]/', 1800),
            ('filetype:bitmap nearcoord:900km,42.30,12.50 "Paolo Monti" "BEIC" intitle:/197[0-3]/', 1800),
            ('filetype:bitmap nearcoord:900km,42.30,12.50 "Paolo Monti" "BEIC" intitle:/197[4-7]/', 1200),
            ('filetype:bitmap nearcoord:900km,42.30,12.50 "Paolo Monti" "BEIC" intitle:/197[89]|198[0-2]/', 1800),
            ('filetype:bitmap nearcoord:900km,42.30,12.50 "Paolo Monti" "BEIC" -intitle:/19[4-8][0-9]/', 2500),
        ],
        place_fn=_paolomonti_place,
        institution_label="BEIC Fondo Paolo Monti",
        title_clean_fn=_paolomonti_title,
        prefer_desc_date=False,
        allow_undated_match_re=re.compile(r"Paolo\s+Monti|BEIC", re.I),
        undated_label="1950s–1982",
        suppress_credit_re=re.compile(r"beic|biblioteca\s+europea", re.I),
        min_year=1945,
        max_year=1982,
        pace_sec=0.25,
    )


# ---------------------------------------------------------------------------
# 143. City of Victoria Archives — Property Assessment Photos (1959–1974, BC, Canada)
# ---------------------------------------------------------------------------
VICTORIA_BC_LAYER = "https://maps.victoria.ca/server/rest/services/Archives/AssessmentPhotos/MapServer/0"
VICTORIA_BC_IMG_BASE = "https://maps.victoria.ca/CustomMaps/images/ArchivesAssessmentPhotos"


def _victoria_neighborhood(lat: float, lng: float) -> str:
    if 48.420 <= lat <= 48.432 and -123.374 <= lng <= -123.356:
        return "Downtown & Old Town Victoria"
    if lat < 48.420 and lng < -123.362:
        return "James Bay, Victoria"
    if lat < 48.420 and lng >= -123.362:
        return "Fairfield & Cook Street Village, Victoria"
    if lat >= 48.425 and lng < -123.374:
        return "Victoria West & Inner Harbour"
    if lat >= 48.432 and lng < -123.355:
        return "Burnside & North Park, Victoria"
    if lng >= -123.345:
        return "Fernwood, Oaklands & Jubilee, Victoria"
    return "Victoria, British Columbia"


def build_victoriabc(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[143/150] Building City of Victoria Archives — Property Assessment Photos (1959–1974)...", flush=True)
    cache_file = (raw_cache / "victoriabc_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        features = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        features = []
        offset = 0
        while True:
            qparams = {
                "where": "1=1",
                "outFields": "OBJECTID,fullAddres,X,Y,Notes,ScanMaster,Photo,Descriptio,Date_",
                "returnGeometry": "false",
                "orderByFields": "OBJECTID ASC",
                "resultOffset": str(offset),
                "resultRecordCount": "1000",
                "f": "json",
            }
            qurl = f"{VICTORIA_BC_LAYER}/query?{urllib.parse.urlencode(qparams)}"
            data = json.loads(fetch_bytes(qurl, timeout=45).decode("utf-8"))
            batch = data.get("features") or []
            if not batch:
                break
            features.extend(batch)
            print(f"  Fetched {len(features):,} Victoria BC assessment photos...", flush=True)
            if len(batch) < 1000 and not data.get("exceededTransferLimit"):
                break
            offset += len(batch)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(features, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for feat in features:
        a = feat.get("attributes") or {}
        oid = a.get("OBJECTID")
        photo = str(a.get("Photo") or "").strip()
        if not oid or not photo or not photo.lower().endswith(".jpg"):
            continue
        x_val, y_val = a.get("X"), a.get("Y")
        if x_val is None or y_val is None:
            continue
        lat_f, lng_f = round(float(y_val), 5), round(float(x_val), 5)
        if not (48.39 <= lat_f <= 48.47 and -123.42 <= lng_f <= -123.30):
            continue
        raw_dt = str(a.get("Date_") or "").strip(" []()")
        if re.fullmatch(r"19[5-7]\d\d", raw_dt):
            raw_dt = raw_dt[:4]
        year = extract_year(raw_dt)
        if year is not None and not (1900 <= year <= 2004):
            continue
        year_label = raw_dt if (raw_dt and len(raw_dt) <= 12 and not re.search(r"\d{5}", raw_dt)) else (str(year) if year else "1959–1974")

        addr = re.sub(r"\s+", " ", str(a.get("fullAddres") or "")).strip(" ,")
        short_addr = re.sub(r",\s*Victoria,\s*BC\s*$", "", addr, flags=re.I).strip()
        desc = re.sub(r"\s+", " ", str(a.get("Descriptio") or "")).strip(" ,")
        extra_note = re.sub(r"\s+", " ", str(a.get("Notes") or "")).strip(" ,")
        scan_id = str(a.get("ScanMaster") or "").strip()

        if desc and short_addr and desc.lower() != short_addr.lower():
            title_s = clean_str(f"{desc} — {short_addr}", max_len=145)
        elif desc:
            title_s = clean_str(desc, max_len=145)
        elif short_addr:
            title_s = clean_str(f"{short_addr}, Victoria", max_len=145)
        else:
            title_s = f"Victoria Property Assessment #{oid}"

        nbhd = _victoria_neighborhood(lat_f, lng_f)
        note_parts = [addr or nbhd]
        if nbhd not in (addr or ""):
            note_parts.append(nbhd)
        if extra_note:
            note_parts.append(extra_note[:65])
        if scan_id:
            note_parts.append(f"Archive {scan_id}")
        note_parts.append("City of Victoria Archives")
        notes = clean_str(" · ".join(note_parts), max_len=180)

        pid = f"vic_{oid}"
        if pid in seen:
            continue
        seen.add(pid)
        buckets[(lat_f, lng_f)].append(
            [pid, title_s, year_label, year, notes, 550, 380, urllib.parse.quote(photo), "default", None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "victoriabc",
        "title": "City of Victoria Archives — Property Assessment Photos (1959–1974)",
        "shortTitle": "Victoria BC Assessment Photos (1959–1974)",
        "badge": "VIC",
        "city": "Downtown, Old Town, James Bay, Fairfield, Fernwood & Victoria West, BC, Canada",
        "sourceUrl": "https://maps.victoria.ca/server/rest/services/Archives/AssessmentPhotos/MapServer",
        "publisher": "City of Victoria Archives — Property Assessment Photography (Open GIS)",
        "rights": (
            "Address-geolocated 1959–1974 municipal property assessment street photographs documenting historic "
            "storefronts, hotels, homes, and streetscapes across Victoria, British Columbia, published openly by the City of Victoria."
        ),
        "center": [48.426, -123.362],
        "zoom": 13,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{VICTORIA_BC_IMG_BASE}/{{v}}",
                "preview": f"{VICTORIA_BC_IMG_BASE}/{{v}}",
                "full": f"{VICTORIA_BC_IMG_BASE}/{{v}}",
                "page": "https://archives.victoria.ca/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 144. Cornell University Library — Historic World Architecture & Views (1850–1960)
# ---------------------------------------------------------------------------
_CORNELL_NONPHOTO_RE = re.compile(
    r"\b(?:elevation|cross\s*section|ground\s*plan|floor\s*plan|site\s*plan|architectural\s+drawing|"
    r"watercolor|watercolour|engraving|etching|lithograph|woodcut|manuscript|atlas|map\s+of|"
    r"charter|broadside|frontispiece|title\s+page|bookplate|panoramio)\b",
    re.I,
)
_CORNELL_COLL_PREFIX_RE = re.compile(
    r"^(?:Collection\s*[-:]\s*(?:A\.?\s*D\.?\s*White\s+Architectural\s+Photographs|[^-]{3,65}\s+Photographs(?:,\s*ca\.?\s*\d{4}\s*[-–]\s*\d{4})?)\s*[-:,.]?\s*|"
    r"A\.?\s*D\.?\s*White\s+Architectural\s+Photographs\s*[-:,.]?\s*|"
    r"Cornell\s+University\s+Library\s*[-:,.]?\s*)",
    re.I,
)


def _cornell_place(lat: float, lng: float, desc: str) -> str:
    if 63.0 <= lat <= 67.0 and -25.0 <= lng <= -13.0:
        return "Iceland"
    if 61.2 <= lat <= 62.5 and -8.0 <= lng <= -6.0:
        return "Faroe Islands"
    if 49.5 <= lat <= 61.0 and -11.0 <= lng <= 2.0:
        return "United Kingdom & Ireland"
    if 42.0 <= lat <= 51.5 and -5.0 <= lng <= 8.5:
        return "France"
    if 36.5 <= lat <= 47.2 and 6.5 <= lng <= 18.8:
        return "Italy"
    if 47.0 <= lat <= 55.2 and 5.5 <= lng <= 15.5:
        return "Germany & Central Europe"
    if 35.5 <= lat <= 44.0 and -10.0 <= lng <= 4.5:
        return "Spain & Portugal"
    if 34.5 <= lat <= 42.5 and 19.0 <= lng <= 30.0:
        return "Greece & Aegean"
    if 22.0 <= lat <= 37.5 and 25.0 <= lng <= 45.0:
        return "Egypt, Turkey & Middle East"
    if 33.0 <= lat <= 43.0 and 124.0 <= lng <= 131.5:
        return "Korea"
    if 20.0 <= lat <= 45.0 and 95.0 <= lng <= 124.0:
        return "China & East Asia"
    if 30.0 <= lat <= 46.0 and 129.0 <= lng <= 146.5:
        return "Japan"
    if 6.0 <= lat <= 35.0 and 68.0 <= lng <= 95.0:
        return "India & South Asia"
    if 42.2 <= lat <= 42.7 and -76.8 <= lng <= -76.2:
        return "Ithaca & Finger Lakes, New York"
    if 24.0 <= lat <= 50.0 and -125.0 <= lng <= -66.0:
        return "United States"
    if 42.0 <= lat <= 70.0 and -141.0 <= lng <= -52.0:
        return "Canada"
    return "Historic World Views"


def _cornell_title(raw_t: str, desc: str, cats: str) -> tuple[str | None, str]:
    blob = f"{desc} {cats}".lower()
    if "cornell university library" not in blob:
        return None, ""
    if "own work" in blob:
        return None, ""
    t = re.sub(r"\s*\((?:cropped|crop|detail|restored)\)\s*", " ", raw_t, flags=re.I)
    t = re.sub(r"\s*\(\d{6,13}\)\s*", " ", t)
    t = _CORNELL_COLL_PREFIX_RE.sub("", t)
    t = re.sub(r"\s*[-–]\s*\d{6,12}\s*$", "", t).strip(" ()-,;:")
    if not t or t.lower() in ("cornell university library", "a. d. white architectural photographs"):
        m_dt = re.search(r"Title\s*:\s*([^\n]{5,140}?)(?:\s+(?:Creator|Date|Location|Persistent|Accession|Collection)\s*:|$)", desc, re.I)
        if m_dt:
            t = m_dt.group(1).strip(" .,;:-()")
        else:
            t = re.sub(r"^Collection\s*[-:]\s*", "", raw_t, flags=re.I).strip(" .,;:-()")
            t = re.sub(r"\s*\(\d{6,13}\)\s*", " ", t).strip(" .,;:-()")
    if t.endswith(")") and "(" not in t:
        t = t[:-1].strip()
    return (t or raw_t), ""


def build_cornelllibrary(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="144/150",
        slug="cornelllibrary",
        title="Cornell University Library — Historic World Architecture & Views (1850–1960)",
        short_title="Cornell Univ. Library World Views",
        badge="COR",
        city="France, Italy, England, Iceland, Faroe Islands, Korea, China, Egypt & North America",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_the_Cornell_University_Library_Flickr_stream",
        publisher="Cornell University Library Digital Collections (via Flickr Commons / Wikimedia Commons)",
        rights=(
            "Geolocated 19th- and 20th-century architectural and travel photographs from Cornell University Library "
            "(including the A. D. White Architectural Photographs, Frederick W. W. Howell Icelandic & Faroese Collection, "
            "and Willard Straight East Asia Collection; Public Domain / No Known Copyright Restrictions)."
        ),
        center=[46.5, 5.0],
        zoom=3,
        queries=[
            ('filetype:bitmap nearcoord:4500km,46.0,14.0 "Cornell University Library"', 2000),
            ('filetype:bitmap nearcoord:5000km,40.0,-92.0 "Cornell University Library"', 1000),
            ('filetype:bitmap nearcoord:5500km,26.0,90.0 "Cornell University Library"', 600),
        ],
        place_fn=_cornell_place,
        institution_label="Cornell University Library",
        title_clean_fn=_cornell_title,
        prefer_desc_date=True,
        extra_nonphoto_re=_CORNELL_NONPHOTO_RE,
        suppress_credit_re=re.compile(r"cornell\s+university\s+library", re.I),
        reject_modern_exif=True,
        min_year=1840,
        max_year=2004,
    )


# ---------------------------------------------------------------------------
# 145. Bay of Plenty Regional Council — Historic Aerials (1959–1995, New Zealand)
# ---------------------------------------------------------------------------
BOPNZ_MAPSERVER = "https://gis.boprc.govt.nz/image/rest/services/aerial/HistoricAerialPhoto/MapServer"
# 24 postwar surveys (1959–1995) — zero overlap with Retrolens (1936–1949)
BOPNZ_SURVEYS = [
    (96, 97, 1959, "1959–1963", "Thames–Tauranga (SN1218)"),
    (91, 92, 1961, "1961–1963", "Tauranga–Whakatāne (SN1409)"),
    (87, 88, 1961, "1961", "Maketū Coast (SN1328)"),
    (83, 84, 1966, "1966–1969", "Rotorua–Ōpōtiki (SN1906)"),
    (79, 80, 1966, "1966", "Whakarewarewa State Forest (SN1818)"),
    (75, 76, 1968, "1968", "Lake Rotoiti Shoreline (SN2114)"),
    (71, 72, 1969, "1969", "Rotorua & Lake Rotoiti (SN3190)"),
    (67, 68, 1969, "1969", "Waihī & Waihī Beach (SN3181)"),
    (63, 64, 1970, "1970", "Edgecumbe Railway Yards (SN2346)"),
    (59, 60, 1974, "1974", "Matatā, Lake Tarawera & Ōpōtiki (SN3580)"),
    (55, 56, 1975, "1975", "Katikati–Waihī (SN3798)"),
    (51, 52, 1975, "1975", "Kawerau (SN2909)"),
    (47, 48, 1976, "1976", "Waioeka–Ōtara Flood Control (SN5011)"),
    (42, 43, 1979, "1979", "Te Puna–Tauranga (SN5327)"),
    (38, 39, 1981, "1981", "Karapiro, Rotorua & Mangakino (SN5945)"),
    (34, 35, 1981, "1981", "Maketū–Whakatāne (SN5977)"),
    (30, 31, 1981, "1981", "Ōpōtiki Tablelands (SN5913)"),
    (26, 27, 1982, "1982", "Waihī Beach–Matamata (SN5944)"),
    (22, 23, 1983, "1983", "Maketū, Kawerau & Ōpōtiki (SN8240)"),
    (18, 19, 1985, "1985", "Kawerau Geothermal Field (SN8525)"),
    (14, 15, 1985, "1985", "Ōpōtiki & Ōtara River (SN8546)"),
    (10, 11, 1992, "1992", "Tauranga & Te Puke (SN9213)"),
    (6, 7, 1994, "1994", "Tauranga Urban (SN9383)"),
    (2, 3, 1995, "1995", "Karapiro, Mangakino & Rotorua (SN9445)"),
]


def _nztm2000_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """Exact inverse Transverse Mercator from NZTM2000 (EPSG:2193, GRS80) to WGS84 (lat, lng)."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = 2.0 * f - f * f
    k0 = 0.9996
    fe = 1600000.0
    fn = 10000000.0
    lon0 = math.radians(173.0)

    n = f / (2.0 - f)
    A = (a / (1.0 + n)) * (1.0 + n * n / 4.0 + (n**4) / 64.0)
    m = (northing - fn) / k0
    sigma = m / A
    phi_p = (
        sigma
        + (3.0 * n / 2.0 - 27.0 * (n**3) / 32.0) * math.sin(2.0 * sigma)
        + (21.0 * (n**2) / 16.0 - 55.0 * (n**4) / 32.0) * math.sin(4.0 * sigma)
        + (151.0 * (n**3) / 96.0) * math.sin(6.0 * sigma)
        + (1097.0 * (n**4) / 512.0) * math.sin(8.0 * sigma)
    )
    sin_p = math.sin(phi_p)
    cos_p = math.cos(phi_p)
    tan_p = math.tan(phi_p)
    rho = a * (1.0 - e2) / ((1.0 - e2 * sin_p * sin_p) ** 1.5)
    nu = a / math.sqrt(1.0 - e2 * sin_p * sin_p)
    psi = nu / rho
    x = (easting - fe) / (k0 * nu)

    lat = (
        phi_p
        - (tan_p / (k0 * rho)) * ((easting - fe) * x / 2.0)
        + (tan_p / (k0 * rho)) * ((easting - fe) * (x**3) / 24.0)
        * (-4.0 * psi * psi + 9.0 * psi * (1.0 - tan_p * tan_p) + 12.0 * tan_p * tan_p)
        - (tan_p / (k0 * rho)) * ((easting - fe) * (x**5) / 720.0)
        * (
            8.0 * (psi**4) * (11.0 - 24.0 * tan_p * tan_p)
            - 12.0 * (psi**3) * (21.0 - 71.0 * tan_p * tan_p)
            + 15.0 * (psi**2) * (15.0 - 98.0 * tan_p * tan_p + 15.0 * (tan_p**4))
            + 180.0 * psi * (5.0 * tan_p * tan_p - 3.0 * (tan_p**4))
            + 360.0 * (tan_p**4)
        )
    )
    lng = (
        lon0
        + (x / cos_p)
        - ((x**3) / (6.0 * cos_p)) * (psi + 2.0 * tan_p * tan_p)
        + ((x**5) / (120.0 * cos_p))
        * (
            -4.0 * (psi**3) * (1.0 - 6.0 * tan_p * tan_p)
            + (psi**2) * (9.0 - 68.0 * tan_p * tan_p)
            + 72.0 * psi * tan_p * tan_p
            + 24.0 * (tan_p**4)
        )
        - ((x**7) / (5040.0 * cos_p)) * (61.0 + 662.0 * tan_p * tan_p + 1320.0 * (tan_p**4) + 720.0 * (tan_p**6))
    )
    return math.degrees(lat), math.degrees(lng)


def _bopnz_region(lat: float, lng: float) -> str:
    if -37.82 <= lat <= -37.55 and 176.00 <= lng <= 176.35:
        return "Tauranga & Mount Maunganui, Bay of Plenty"
    if -38.30 <= lat <= -37.98 and 176.10 <= lng <= 176.50:
        return "Rotorua, Lake Rotoiti & Lake Tarawera"
    if -38.05 <= lat <= -37.85 and 176.85 <= lng <= 177.15:
        return "Whakatāne & Edgecumbe, Bay of Plenty"
    if -38.18 <= lat <= -37.92 and 177.15 <= lng <= 177.55:
        return "Ōpōtiki & Eastern Bay of Plenty"
    if -38.18 <= lat <= -37.98 and 176.55 <= lng <= 176.85:
        return "Kawerau & Matatā, Bay of Plenty"
    if -37.65 <= lat <= -37.25 and 175.75 <= lng <= 176.10:
        return "Waihī Beach, Katikati & Western Bay of Plenty"
    if -37.92 <= lat <= -37.70 and 176.30 <= lng <= 176.68:
        return "Te Puke & Maketū, Bay of Plenty"
    if lng < 175.80:
        return "Waikato, Karapiro & Thames Corridor, NZ"
    return "Bay of Plenty, North Island, New Zealand"


def build_bopnzaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[146/150] Building Bay of Plenty Regional Council — Historic Aerials (1959–1995, NZ)...", flush=True)
    cache_file = (raw_cache / "bopnzaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for fp_id, im_id, yr, dlbl, sname in BOPNZ_SURVEYS:
            survey_pts = []
            offset = 0
            while True:
                qparams = {
                    "where": "Category=1",
                    "outFields": "OBJECTID,Name,CenterX,CenterY",
                    "returnGeometry": "false",
                    "orderByFields": "OBJECTID ASC",
                    "resultOffset": str(offset),
                    "resultRecordCount": "1000",
                    "f": "json",
                }
                qurl = f"{BOPNZ_MAPSERVER}/{fp_id}/query?{urllib.parse.urlencode(qparams)}"
                data = json.loads(fetch_bytes(qurl, timeout=45).decode("utf-8"))
                feats = data.get("features") or []
                if not feats:
                    break
                for f in feats:
                    a = f.get("attributes") or {}
                    cx, cy = a.get("CenterX"), a.get("CenterY")
                    oid = a.get("OBJECTID")
                    if oid is None or cx is None or cy is None:
                        continue
                    survey_pts.append({
                        "oid": int(oid),
                        "nm": clean_str(a.get("Name"), max_len=48),
                        "cx": float(cx),
                        "cy": float(cy),
                    })
                if len(feats) < 1000 and not data.get("exceededTransferLimit"):
                    break
                offset += len(feats)
            # Estimate native frame half-size from median nearest-neighbor spacing on a sample
            half_m = 480.0
            if len(survey_pts) >= 4:
                sample_p = survey_pts[:120]
                dists = []
                for i, p1 in enumerate(sample_p):
                    best = 1e12
                    for j, p2 in enumerate(sample_p):
                        if i == j:
                            continue
                        d = math.hypot(p1["cx"] - p2["cx"], p1["cy"] - p2["cy"])
                        if 50.0 < d < best:
                            best = d
                    if best < 5000.0:
                        dists.append(best)
                if dists:
                    dists.sort()
                    med = dists[len(dists) // 2]
                    half_m = max(220.0, min(550.0, round(med * 0.52)))
            print(f"    [BOP {dlbl}] {sname}: {len(survey_pts):,} frames (half={half_m:.0f}m)", flush=True)
            for p in survey_pts:
                p["im"] = im_id
                p["yr"] = yr
                p["dl"] = dlbl
                p["sn"] = sname
                p["hm"] = half_m
                rows.append(p)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        im_id = int(r["im"])
        oid = int(r["oid"])
        pid = f"bop_{im_id}_{oid}"
        if pid in seen:
            continue
        cx, cy = float(r["cx"]), float(r["cy"])
        lat, lng = _nztm2000_to_wgs84(cx, cy)
        if not (-39.0 <= lat <= -36.8 and 175.0 <= lng <= 178.2):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        hm = float(r.get("hm") or 480.0)
        bbox = f"{cx - hm:.1f},{cy - hm:.1f},{cx + hm:.1f},{cy + hm:.1f}"
        yr = int(r["yr"])
        dlbl = str(r["dl"])
        sname = str(r["sn"])
        nm = str(r.get("nm") or "").strip()
        region = _bopnz_region(lat, lng)
        title_s = clean_str(f"{region} — {dlbl} Aerial ({sname})", max_len=145)
        nm_bit = f"Frame {nm} · " if nm else ""
        notes = clean_str(f"{region} · {nm_bit}Bay of Plenty Regional Council Historic Aerials", max_len=180)
        img_key = f"{bbox}|{im_id}"
        seen.add(pid)
        buckets[(lat_r, lng_r)].append(
            [pid, title_s, dlbl, yr, notes, 800, 800, img_key, "default", None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "bopnzaerials",
        "title": "Bay of Plenty Regional Council — Historic Aerials (1959–1995, New Zealand)",
        "shortTitle": "Bay of Plenty NZ Aerials (1959–1995)",
        "badge": "BOP",
        "city": "Tauranga, Rotorua, Lake Rotoiti, Lake Tarawera, Whakatāne, Kawerau, Ōpōtiki & Waihī Beach, NZ",
        "sourceUrl": "https://gis.boprc.govt.nz/image/rest/services/aerial/HistoricAerialPhoto/MapServer",
        "publisher": "Bay of Plenty Regional Council — Toi Moana Open GIS (New Zealand)",
        "rights": (
            "24 postwar historical aerial photography surveys (1959–1995, distinct from Retrolens 1936–1949) "
            "covering Tauranga, Rotorua, the Rotorua Lakes, Whakatāne, Kawerau, Ōpōtiki, and Waihī Beach, "
            "served openly by Bay of Plenty Regional Council."
        ),
        "center": [-37.90, 176.45],
        "zoom": 9,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{BOPNZ_MAPSERVER}/export?bbox={{v0}}&bboxSR=2193&imageSR=2193&size=320,320&format=jpg&layers=show:{{v1}}&f=image",
                "preview": f"{BOPNZ_MAPSERVER}/export?bbox={{v0}}&bboxSR=2193&imageSR=2193&size=800,800&format=jpg&layers=show:{{v1}}&f=image",
                "full": f"{BOPNZ_MAPSERVER}/export?bbox={{v0}}&bboxSR=2193&imageSR=2193&size=1200,1200&format=jpg&layers=show:{{v1}}&f=image",
                "page": "https://www.boprc.govt.nz/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 147. Ontario County NY — Finger Lakes Historic Aerials (1954–1990)
# ---------------------------------------------------------------------------
ONTARIONY_FS = "https://oncorng.co.ontario.ny.us/arcgis/rest/services/OnCOR/Historic_Photos/FeatureServer"
# Layers 1..8 (1954–1990); skip layer 0 (1938 soil-survey index sheets with white page borders)
ONTARIONY_LAYERS = [
    (1, 1954, "1954", "1954 USDA Aerial Survey"),
    (2, 1963, "1963", "1963 Aerial Survey"),
    (3, 1968, "1968", "1968 Aerial Survey"),
    (4, 1972, "1971–1972", "1971–1972 Aerial Survey"),
    (5, 1979, "1979", "1979 Aerial Survey"),
    (6, 1980, "1980", "1980 Aerial Survey"),
    (7, 1985, "1985", "1985 Aerial Survey"),
    (8, 1990, "1990", "1990 Aerial Survey"),
]


def _ontariony_region(lat: float, lng: float) -> str:
    if 42.84 <= lat <= 42.93 and -77.35 <= lng <= -77.22:
        return "Canandaigua & Canandaigua Lake, NY"
    if 42.82 <= lat <= 42.92 and -77.05 <= lng <= -76.93:
        return "Geneva & Seneca Lake, NY"
    if lat >= 42.94 and lng <= -77.32:
        return "Victor & Farmington, NY"
    if lat >= 42.92 and -77.32 < lng <= -77.12:
        return "Manchester, Shortsville & Clifton Springs, NY"
    if lat >= 42.92 and lng > -77.12:
        return "Phelps & Northern Ontario County, NY"
    if lat <= 42.78 and lng <= -77.45:
        return "Honeoye, Honeoye Lake & Richmond, NY"
    if lat <= 42.73 and -77.45 < lng <= -77.28:
        return "Naples, Bristol Hills & South Canandaigua Lake, NY"
    if lat <= 42.83 and lng >= -77.18:
        return "Gorham, Rushville & Seneca Lake West Shore, NY"
    return "Ontario County, Finger Lakes, NY"


def build_ontariony(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[147/150] Building Ontario County NY — Finger Lakes Historic Aerials (1954–1990)...", flush=True)
    cache_file = (raw_cache / "ontariony_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for lid, yr, dlbl, slbl in ONTARIONY_LAYERS:
            feats = []
            offset = 0
            while True:
                qparams = {
                    "where": "1=1",
                    "outFields": "OBJECTID,Link_direc,Link",
                    "returnGeometry": "true",
                    "outSR": "4326",
                    "orderByFields": "OBJECTID ASC",
                    "resultOffset": str(offset),
                    "resultRecordCount": "500",
                    "f": "json",
                }
                qurl = f"{ONTARIONY_FS}/{lid}/query?{urllib.parse.urlencode(qparams)}"
                data = json.loads(fetch_bytes(qurl, timeout=45).decode("utf-8"))
                batch = data.get("features") or []
                if not batch:
                    break
                feats.extend(batch)
                if len(batch) < 500 and not data.get("exceededTransferLimit"):
                    break
                offset += len(batch)

            oid_geom = {}
            for f in feats:
                a = f.get("attributes") or {}
                oid = a.get("OBJECTID")
                rings = (f.get("geometry") or {}).get("rings") or []
                if oid is None or not rings:
                    continue
                parsed = _ring_centroid_and_bbox(rings)
                if not parsed:
                    continue
                lat, lng, _ = parsed
                nm = clean_str(a.get("Link") or a.get("Link_direc"), max_len=48)
                oid_geom[int(oid)] = (lat, lng, nm)

            all_oids = sorted(oid_geom.keys())
            chunks = [all_oids[i : i + 80] for i in range(0, len(all_oids), 80)]

            def _fetch_att_chunk(chunk_oids: list[int], _lid: int = lid) -> dict[int, tuple[int, str]]:
                aurl = f"{ONTARIONY_FS}/{_lid}/queryAttachments?objectIds={','.join(str(x) for x in chunk_oids)}&f=json"
                adata = json.loads(fetch_bytes(aurl, timeout=45).decode("utf-8"))
                res = {}
                for grp in adata.get("attachmentGroups") or []:
                    poid = grp.get("parentObjectId")
                    if poid is None:
                        continue
                    for ai in grp.get("attachmentInfos") or []:
                        if str(ai.get("contentType") or "").lower().startswith("image/") and int(ai.get("size") or 0) > 5000:
                            res[int(poid)] = (int(ai["id"]), str(ai.get("name") or ""))
                            break
                return res

            att_map = {}
            with ThreadPoolExecutor(max_workers=5) as pool:
                for sub in pool.map(_fetch_att_chunk, chunks):
                    att_map.update(sub)

            layer_cnt = 0
            for oid, (att_id, att_nm) in sorted(att_map.items()):
                lat, lng, nm = oid_geom[oid]
                rows.append({
                    "lid": lid,
                    "oid": oid,
                    "aid": att_id,
                    "nm": clean_str(att_nm or nm, max_len=48),
                    "lat": lat,
                    "lng": lng,
                    "yr": yr,
                    "dl": dlbl,
                    "sl": slbl,
                })
                layer_cnt += 1
            print(f"    [ONT {dlbl}] layer {lid}: {layer_cnt:,}/{len(all_oids):,} frames with JPEG attachments", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        lid, oid, aid = int(r["lid"]), int(r["oid"]), int(r["aid"])
        pid = f"ont_{lid}_{oid}_{aid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (42.55 <= lat <= 43.10 and -77.70 <= lng <= -76.85):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        yr = int(r["yr"])
        dlbl = str(r["dl"])
        slbl = str(r["sl"])
        nm = re.sub(r"\.jpg$", "", str(r.get("nm") or ""), flags=re.I).strip()
        region = _ontariony_region(lat, lng)
        title_s = clean_str(f"{region} — {dlbl} Aerial Frame", max_len=145)
        nm_bit = f"Frame {nm} · " if nm else ""
        notes = clean_str(f"{region} · {slbl} · {nm_bit}Ontario County NY OnCOR GIS", max_len=180)
        img_key = f"{lid}|{oid}|{aid}"
        seen.add(pid)
        buckets[(lat_r, lng_r)].append(
            [pid, title_s, dlbl, yr, notes, 1200, 1200, img_key, "default", None]
        )

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "ontariony",
        "title": "Ontario County NY (OnCOR) — Finger Lakes Historic Aerials (1954–1990)",
        "shortTitle": "Ontario County NY Finger Lakes Aerials",
        "badge": "ONT",
        "city": "Canandaigua, Geneva, Seneca Lake, Canandaigua Lake, Honeoye, Victor & Naples, NY",
        "sourceUrl": "https://oncorng.co.ontario.ny.us/arcgis/rest/services/OnCOR/Historic_Photos/FeatureServer",
        "publisher": "Ontario County, New York — OnCOR Open GIS Historic Aerial Archive",
        "rights": (
            "Eight scanned historical aerial film photography surveys (1954, 1963, 1968, 1971–1972, 1979, 1980, 1985, 1990) "
            "covering Canandaigua Lake, Seneca Lake, Geneva, Honeoye Lake, and Ontario County in the Finger Lakes of New York."
        ),
        "center": [42.85, -77.26],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": {
            "default": {
                "thumb": f"{ONTARIONY_FS}/{{v0}}/{{v1}}/attachments/{{v2}}?w=360",
                "preview": f"{ONTARIONY_FS}/{{v0}}/{{v1}}/attachments/{{v2}}?w=900",
                "full": f"{ONTARIONY_FS}/{{v0}}/{{v1}}/attachments/{{v2}}",
                "page": "https://www.ontariocountyny.gov/",
            }
        },
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# 148. Leon County & Tallahassee FL — Historic Aerials (1937–2001)
# ---------------------------------------------------------------------------
LEONFL_BASE = "https://interraster.leoncountyfl.gov/interraster/rest/services/ImageryServices"
LEONFL_SERVICES = [
    ("leo37", 1937, "1937", "TLC_Imagery1937_D_WM", "1937 USDA B&W Aerial Survey"),
    ("leo41", 1941, "1941", "TLC_Imagery1941_D_WM", "1941 B&W Aerial Survey"),
    ("leo49", 1949, "1949", "TLC_Imagery1949_D_WM", "1949 B&W Aerial Survey"),
    ("leo54", 1954, "1954", "TLC_Imagery1954_D_WM", "1954 B&W Aerial Survey"),
    ("leo66", 1966, "1966", "TLC_Imagery1966_D_WM", "1966 B&W Aerial Survey"),
    ("leo70", 1970, "1970", "TLC_Imagery1970_D_WM", "1970 B&W Aerial Survey"),
    ("leo83", 1983, "1983", "TLC_Imagery1983_D_WM", "1983 Aerial Orthophotos"),
    ("leo90", 1990, "1990", "TLC_Imagery1990_D_WM", "1990 Aerial Orthophotos"),
    ("leo96", 1996, "1996", "TLC_Imagery1996_D_WM", "1996 High-Res Orthophotos"),
    ("leo01", 2001, "2001", "TLC_Imagery2001_D_WM", "2001 High-Res Orthophotos"),
]


def _leonfl_region(lat: float, lng: float, _rk: str) -> str:
    if 30.40 <= lat <= 30.49 and -84.34 <= lng <= -84.22:
        return "Downtown Tallahassee, State Capitol & FSU"
    if 30.49 <= lat <= 30.60 and -84.38 <= lng <= -84.26:
        return "Lake Jackson & North Tallahassee, FL"
    if 30.50 <= lat <= 30.63 and -84.26 < lng <= -84.13:
        return "Killearn, Bradfordville & Lake Iamonia, FL"
    if lat >= 30.48 and lng > -84.13:
        return "Lake Miccosukee & Eastern Leon County, FL"
    if lat < 30.40 and lng <= -84.34:
        return "Apalachicola National Forest & Southwest Leon County"
    if lat < 30.40 and -84.34 < lng <= -84.18:
        return "South Tallahassee & Woodville, FL"
    if lat < 30.48 and lng > -84.18:
        return "Chaires, Capitola & Southeast Leon County, FL"
    return "Tallahassee & Leon County, Florida"


def build_leonflaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="148/150",
        slug="leonflaerials",
        title="Tallahassee–Leon County GIS — Florida Capital Historic Aerials (1937–2001)",
        short_title="Tallahassee & Leon County FL Aerials",
        badge="LEO",
        city="Downtown Tallahassee, State Capitol, FSU, Lake Jackson, Lake Miccosukee & Leon County, FL",
        source_url="https://interraster.leoncountyfl.gov/interraster/rest/services/ImageryServices",
        page_url="https://www.tlcgis.org/",
        publisher="Tallahassee–Leon County GIS (TLCGIS Open Imagery Archive)",
        rights=(
            "Ten multi-decade historical aerial photography surveys (1937, 1941, 1949, 1954, 1966, 1970, 1983, 1990, 1996, 2001) "
            "documenting Florida's state capital Tallahassee and Leon County, served openly by Tallahassee–Leon County GIS."
        ),
        center=[30.455, -84.275],
        zoom=10,
        base_url=LEONFL_BASE,
        services=LEONFL_SERVICES,
        lat_bounds=(30.28, 30.67),
        lng_bounds=(-84.68, -83.99),
        region_fn=_leonfl_region,
        notes_suffix="Leon County, Florida, USA · Tallahassee–Leon County GIS",
        page_size=250,
        min_fill_ratio=0.55,
    )


# ---------------------------------------------------------------------------
# 149. NC OneMap — North Carolina Statewide Historic Orthophotos (1995–2004)
# ---------------------------------------------------------------------------
NCONEMAP_BASE = "https://services.nconemap.gov/secure/rest/services/Imagery"
# Verified crisp surveys (1995, 1998, 2000, 2004); excludes blank 1993 DOQQ & slow 1998 CIR
NCONEMAP_SERVICES = [
    ("nc95", 1995, "1995", "Orthoimagery_1995", "1995 NC Statewide Orthophotos"),
    ("nc98", 1998, "1998", "Orthoimagery_1998", "1998 NC Statewide Orthophotos"),
    ("nc00", 2000, "2000", "Orthoimagery_2000", "2000 NC Statewide Orthophotos"),
    ("nc04", 2004, "2004", "Orthoimagery_2004", "2004 NC Statewide Orthophotos"),
]


def _nconemap_region(lat: float, lng: float, _rk: str) -> str:
    if lng <= -81.50:
        return "Blue Ridge Mountains & Western North Carolina"
    if -81.50 < lng <= -80.25 and lat <= 35.65:
        return "Charlotte, Metrolina & Southern Piedmont, NC"
    if -81.50 < lng <= -79.40 and lat > 35.65:
        return "Piedmont Triad & Foothills, NC"
    if -79.40 < lng <= -78.10 and lat >= 35.40:
        return "Research Triangle & Central Piedmont, NC"
    if -79.80 < lng <= -78.30 and lat < 35.40:
        return "Fayetteville & North Carolina Sandhills"
    if lng > -78.30 and lat < 34.55:
        return "Wilmington & Cape Fear Coast, NC"
    if lng > -77.15 and lat >= 35.55:
        return "Outer Banks & Albemarle Sound, NC"
    if lng > -77.50 and 34.55 <= lat < 35.55:
        return "New Bern, Pamlico Sound & Crystal Coast, NC"
    return "Eastern North Carolina Coastal Plain"


def build_nconemapaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_arcgis_survey_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="149/150",
        slug="nconemapaerials",
        title="NC OneMap — North Carolina Statewide Historic Orthophotos (1995–2004)",
        short_title="NC OneMap Statewide Aerials (1995–2004)",
        badge="NCO",
        city="Outer Banks, Wilmington, Charlotte, Piedmont, Sandhills, Coastal Plain & Blue Ridge, NC",
        source_url="https://services.nconemap.gov/secure/rest/services/Imagery",
        page_url="https://www.nconemap.gov/",
        publisher="North Carolina Center for Geographic Information and Analysis — NC OneMap",
        rights=(
            "Four statewide historical aerial orthophoto surveys (1995, 1998, 2000, and 2004) spanning North Carolina "
            "from the Blue Ridge Mountains across the Piedmont to the Outer Banks, published openly by NC OneMap."
        ),
        center=[35.55, -79.35],
        zoom=7,
        base_url=NCONEMAP_BASE,
        services=NCONEMAP_SERVICES,
        lat_bounds=(33.80, 36.62),
        lng_bounds=(-84.35, -75.40),
        region_fn=_nconemap_region,
        notes_suffix="North Carolina, USA · NC OneMap Open Imagery Archive",
        page_size=250,
        min_fill_ratio=0.45,
    )


# ---------------------------------------------------------------------------
# 150. Iowa State University GIS — Statewide Historic Orthophotos (1930–2004)
# ---------------------------------------------------------------------------
IOWA_BASE = "https://ortho.gis.iastate.edu/arcgis/rest/services/ortho"
# 8 distinct statewide decade surveys (skips B&W re-renders of identical 1980/2002 CIR flights)
IOWA_SERVICES = [
    ("ia30", 1930, "1930s", "ortho_1930", "1930s USDA Statewide B&W Aerials"),
    ("ia50", 1950, "1950s", "ortho_1950", "1950s USDA Statewide B&W Aerials"),
    ("ia60", 1960, "1960s", "ortho_1960", "1960s USDA Statewide B&W Aerials"),
    ("ia70", 1970, "1970s", "ortho_1970", "1970s Statewide B&W Aerials"),
    ("ia80", 1980, "1980s", "ortho_1980_cir", "1980s NHAP Color-Infrared Aerials"),
    ("ia90", 1990, "1990s", "ortho_1990", "1990s USGS DOQQ B&W Orthophotos"),
    ("ia02", 2002, "2002", "ortho_2002_cir", "2002 Statewide Color-Infrared Orthos"),
    ("ia04", 2004, "2004", "naip_2004_nc", "2004 NAIP Natural-Color Orthophotos"),
]

_IOWA_COUNTIES_BY_ALPHA = [
    "Adair", "Adams", "Allamakee", "Appanoose", "Audubon", "Benton", "Black Hawk", "Boone", "Bremer",
    "Buchanan", "Buena Vista", "Butler", "Calhoun", "Carroll", "Cass", "Cedar", "Cerro Gordo", "Cherokee",
    "Chickasaw", "Clarke", "Clay", "Clayton", "Clinton", "Crawford", "Dallas", "Davis", "Decatur",
    "Delaware", "Des Moines", "Dickinson", "Dubuque", "Emmet", "Fayette", "Floyd", "Franklin", "Fremont",
    "Greene", "Grundy", "Guthrie", "Hamilton", "Hancock", "Hardin", "Harrison", "Henry", "Howard",
    "Humboldt", "Ida", "Iowa", "Jackson", "Jasper", "Jefferson", "Johnson", "Jones", "Keokuk",
    "Kossuth", "Lee", "Linn", "Louisa", "Lucas", "Lyon", "Madison", "Mahaska", "Marion",
    "Marshall", "Mills", "Mitchell", "Monona", "Monroe", "Montgomery", "Muscatine", "O'Brien", "Osceola",
    "Page", "Palo Alto", "Plymouth", "Pocahontas", "Polk", "Pottawattamie", "Poweshiek", "Ringgold", "Sac",
    "Scott", "Shelby", "Sioux", "Story", "Tama", "Taylor", "Union", "Van Buren", "Wapello",
    "Warren", "Washington", "Wayne", "Webster", "Winnebago", "Winneshiek", "Woodbury", "Worth", "Wright",
]


def _iowa_county_from_name(raw_nm: str, lat: float, lng: float) -> str:
    m_fips = re.search(r"ia(\d{3})", raw_nm, re.I)
    if m_fips:
        fips = int(m_fips.group(1))
        idx = (fips - 1) // 2
        if fips % 2 == 1 and 0 <= idx < len(_IOWA_COUNTIES_BY_ALPHA):
            return f"{_IOWA_COUNTIES_BY_ALPHA[idx]} County, Iowa"
    m_num = re.search(r"_(\d{2})$", raw_nm)
    if m_num:
        idx = int(m_num.group(1)) - 1
        if 0 <= idx < len(_IOWA_COUNTIES_BY_ALPHA):
            return f"{_IOWA_COUNTIES_BY_ALPHA[idx]} County, Iowa"
    if 41.4 <= lat <= 41.8 and -94.0 <= lng <= -93.3:
        return "Des Moines & Central Iowa"
    if lng >= -91.6 and lat >= 41.4:
        return "Eastern Iowa & Mississippi Valley"
    if lng <= -95.2:
        return "Western Iowa & Loess Hills"
    if lat >= 42.6:
        return "Northern Iowa"
    if lat <= 41.2:
        return "Southern Iowa"
    return "Central Iowa"


def build_iowaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[150/150] Building Iowa State University GIS — Statewide Historic Orthophotos (1930–2004)...", flush=True)
    cache_file = (raw_cache / "iowaaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, dlbl, svc, slbl in IOWA_SERVICES:
            srv = f"{IOWA_BASE}/{svc}/ImageServer"
            sub = _query_arcgis_imageserver_oid(
                srv,
                f"IOW {dlbl}",
                out_fields="OBJECTID,Name,Category",
                page_size=200,
                min_fill_ratio=0.35,
            )
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["dl"] = dlbl
                r["sl"] = slbl
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        raw_nm = str(r.get("nm") or "").strip()
        if raw_nm.startswith("Ov_") or raw_nm.lower().startswith("overview"):
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (40.35 <= lat <= 43.55 and -96.65 <= lng <= -90.10):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        # Focused ~6 km x 6 km county-center crop so farmsteads, roads & towns render crisply
        bbox = f"{lng - 0.036:.5f},{lat - 0.027:.5f},{lng + 0.036:.5f},{lat + 0.027:.5f}"
        yr = int(r["yr"])
        dlbl = str(r["dl"])
        slbl = str(r["sl"])
        county = _iowa_county_from_name(raw_nm, lat, lng)
        title_s = clean_str(f"{county} — {dlbl} Historic Aerial", max_len=145)
        notes = clean_str(f"{county}, USA · {slbl} · Iowa State University GIS Facility", max_len=180)
        img_key = f"{bbox}|{oid}"
        seen.add(pid)
        buckets[(lat_r, lng_r)].append(
            [pid, title_s, dlbl, yr, notes, 800, 800, img_key, rk, None]
        )

    url_rules = {}
    for rkey, _yr, _dlbl, svc, _slbl in IOWA_SERVICES:
        srv = f"{IOWA_BASE}/{svc}/ImageServer"
        mr = urllib.parse.quote('{"mosaicMethod":"esriMosaicLockRaster","lockRasterIds":[', safe="")
        mr_end = urllib.parse.quote("]}", safe="")
        url_rules[rkey] = {
            "thumb": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=4326&size=320,320&format=jpg&mosaicRule={mr}{{v1}}{mr_end}&f=image",
            "preview": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=4326&size=800,800&format=jpg&mosaicRule={mr}{{v1}}{mr_end}&f=image",
            "full": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=4326&size=1200,1200&format=jpg&mosaicRule={mr}{{v1}}{mr_end}&f=image",
            "page": "https://ortho.gis.iastate.edu/",
        }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "iowaaerials",
        "title": "Iowa State University GIS — Statewide Historic Orthophotos (1930–2004)",
        "shortTitle": "Iowa Statewide Historic Aerials (1930–2004)",
        "badge": "IOW",
        "city": "All 99 Iowa Counties — Des Moines, Cedar Rapids, Davenport, Sioux City, Iowa City & Ames, IA",
        "sourceUrl": "https://ortho.gis.iastate.edu/arcgis/rest/services/ortho",
        "publisher": "Iowa State University Geographic Information Systems Facility (Iowa Geographic Map Server)",
        "rights": (
            "Eight statewide historical aerial orthophoto surveys (1930s, 1950s, 1960s, 1970s, 1980s CIR, 1990s, 2002 CIR, and 2004 NAIP) "
            "spanning all 99 Iowa counties, published openly by the Iowa State University GIS Facility."
        ),
        "center": [42.02, -93.50],
        "zoom": 7,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


# ---------------------------------------------------------------------------
# Turn 22 helpers & builders (Wallonia BE, Montgomery MD HP, Greenville SC,
# Lincoln NE, Brazos TX, Jefferson LA, Queensland Heritage Register, Chartres)
# ---------------------------------------------------------------------------

def _mercator_square_bbox(lat: float, lng: float, bb_str: str, inset: float = 0.94, max_deg_lat: float | None = None) -> str:
    """Return a Mercator-square WGS84 bbox centered on (lat, lng) sized to the tile's narrower Mercator span."""
    parts = [float(v) for v in bb_str.split(",")]
    cos_lat = max(math.cos(math.radians(lat)), 0.15)
    span_lat = max(parts[3] - parts[1], 1e-4)
    span_lng_eq = max(parts[2] - parts[0], 1e-4) * cos_lat
    side_lat = min(span_lat, span_lng_eq) * inset
    if max_deg_lat is not None and side_lat > max_deg_lat:
        side_lat = max_deg_lat
    half_lat = side_lat * 0.5
    half_lng = half_lat / cos_lat
    return f"{lng - half_lng:.5f},{lat - half_lat:.5f},{lng + half_lng:.5f},{lat + half_lat:.5f}"


def _filter_interior_grid_tiles(items: list[dict], bucket_deg: float = 0.03) -> list[dict]:
    """Keep only regular-grid tiles that have all 4 cardinal neighbors (N/S/E/W), eliminating border nodata tiles."""
    bmap: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for r in items:
        bx = int(math.floor(float(r["lng"]) / bucket_deg))
        by = int(math.floor(float(r["lat"]) / bucket_deg))
        bmap[(bx, by)].append(r)
    out = []
    for r in items:
        parts = [float(v) for v in r["bb"].split(",")]
        slng = max(parts[2] - parts[0], 1e-4)
        slat = max(parts[3] - parts[1], 1e-4)
        lat, lng = float(r["lat"]), float(r["lng"])
        bx = int(math.floor(lng / bucket_deg))
        by = int(math.floor(lat / bucket_deg))
        cands = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                cands.extend(bmap.get((bx + dx, by + dy), ()))
        has_n = any(0.5 * slat < (float(c["lat"]) - lat) < 1.5 * slat and abs(float(c["lng"]) - lng) < 0.6 * slng for c in cands)
        has_s = any(0.5 * slat < (lat - float(c["lat"])) < 1.5 * slat and abs(float(c["lng"]) - lng) < 0.6 * slng for c in cands)
        has_e = any(0.5 * slng < (float(c["lng"]) - lng) < 1.5 * slng and abs(float(c["lat"]) - lat) < 0.6 * slat for c in cands)
        has_w = any(0.5 * slng < (lng - float(c["lng"])) < 1.5 * slng and abs(float(c["lat"]) - lat) < 0.6 * slat for c in cands)
        if has_n and has_s and has_e and has_w:
            out.append(r)
    return out


def _query_arcgis_by_objectids(
    url_base: str,
    label: str,
    where: str = "1=1",
    out_fields: str = "*",
    batch_size: int = 120,
    min_fill_ratio: float = 0.0,
) -> list[dict]:
    """Fetch ArcGIS MapServer/ImageServer polygon features via returnIdsOnly + batched objectIds (WAF-safe)."""
    def _fetch_json(u: str) -> dict:
        last_err = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(u, headers={"User-Agent": APP_USER_AGENT, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if "error" in data:
                    raise RuntimeError(str(data["error"]))
                return data
            except Exception as exc:
                last_err = exc
                time.sleep(1.0 * (2**attempt))
        raise RuntimeError(f"{label} query failed ({u[:120]}): {last_err}")

    id_q = urllib.parse.urlencode({"where": where, "returnIdsOnly": "true", "f": "json"})
    id_data = _fetch_json(f"{url_base}/query?{id_q}")
    oids = sorted(int(x) for x in (id_data.get("objectIds") or []))
    if not oids:
        return []
    print(f"    [{label}] catalog has {len(oids):,} features; fetching in {batch_size}-OID batches...", flush=True)
    batches = [oids[i : i + batch_size] for i in range(0, len(oids), batch_size)]

    def _fetch_batch(oid_list: list[int]) -> list[dict]:
        q = urllib.parse.urlencode({
            "objectIds": ",".join(str(x) for x in oid_list),
            "outFields": out_fields,
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "json",
        })
        data = _fetch_json(f"{url_base}/query?{q}")
        out = []
        for f in data.get("features") or []:
            a = f.get("attributes") or {}
            oid = a.get("OBJECTID")
            if oid is None:
                oid = a.get("objectid")
            if oid is None:
                continue
            rings = (f.get("geometry") or {}).get("rings") or []
            if not rings:
                continue
            parsed = _ring_centroid_and_bbox(rings)
            if not parsed:
                continue
            lat, lng, bbox = parsed
            if min_fill_ratio > 0.0:
                ring0 = rings[0]
                if len(ring0) >= 3:
                    area2 = 0.0
                    for idx in range(len(ring0)):
                        x1, y1 = float(ring0[idx][0]), float(ring0[idx][1])
                        x2, y2 = float(ring0[(idx + 1) % len(ring0)][0]), float(ring0[(idx + 1) % len(ring0)][1])
                        area2 += x1 * y2 - x2 * y1
                    poly_area = abs(area2) * 0.5
                    parts = [float(v) for v in bbox.split(",")]
                    bbox_area = max((parts[2] - parts[0]) * (parts[3] - parts[1]), 1e-12)
                    if (poly_area / bbox_area) < min_fill_ratio:
                        continue
            out.append({"id": int(oid), "a": a, "lat": lat, "lng": lng, "bb": bbox})
        return out

    rows = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for batch in pool.map(_fetch_batch, batches):
            rows.extend(batch)
    print(f"    [{label}] collected {len(rows):,} valid polygons", flush=True)
    return rows


WALLONIA_BASE = "https://geoservices.wallonie.be/arcgis/rest/services/IMAGERIE"
WALLONIA_SURVEYS = [
    ("w71", 1971, 1971, "1971", "ORTHO_MAILLAGE_TUILAGE_1971/MapServer/1", "ORTHO_1971", "1971 B&W 1 m Orthophoto Survey"),
    ("w78", 1978, 1990, "1978–1990", "ORTHO_MAILLAGE_TUILAGE_1978_1990/MapServer/1", "ORTHO_1978_1990", "1978–1990 Color 50 cm Orthophoto Survey"),
    ("w94", 1994, 2000, "1994–2000", "ORTHO_MAILLAGE_1994_2000/MapServer/0", "ORTHO_1994_2000", "1994–2000 PPNC Color 40 cm Orthophoto Survey"),
]

_WALLONIA_HUBS = [
    (50.633, 5.567, "Liège, Belgium"),
    (50.467, 4.867, "Namur, Belgium"),
    (50.411, 4.444, "Charleroi, Hainaut"),
    (50.454, 3.952, "Mons, Hainaut"),
    (50.606, 3.388, "Tournai, Hainaut"),
    (50.745, 3.214, "Mouscron, Hainaut"),
    (50.630, 3.778, "Ath, Hainaut"),
    (50.579, 4.071, "Soignies, Hainaut"),
    (50.478, 4.188, "La Louvière, Hainaut"),
    (50.598, 4.328, "Nivelles & Brabant wallon"),
    (50.715, 4.399, "Waterloo & Brabant wallon"),
    (50.717, 4.611, "Wavre & Brabant wallon"),
    (50.519, 5.239, "Huy & Meuse Valley"),
    (50.589, 5.862, "Verviers & Pays de Herve"),
    (50.492, 5.864, "Spa & Ardennes liégeoises"),
    (50.628, 6.031, "Eupen & Hautes Fagnes"),
    (50.427, 6.026, "Malmedy & High Fens"),
    (50.261, 4.912, "Dinant & Meuse Valley"),
    (50.227, 5.344, "Marche-en-Famenne, Luxembourg"),
    (50.000, 5.718, "Bastogne & Ardennes"),
    (49.683, 5.816, "Arlon & Gaume, Luxembourg"),
    (49.567, 5.533, "Virton & Gaume"),
    (49.794, 5.067, "Bouillon & Semois Valley"),
    (50.119, 4.316, "Chimay & Entre-Sambre-et-Meuse"),
    (50.197, 4.544, "Philippeville & Namur"),
    (50.684, 5.249, "Waremme & Hesbaye"),
]


def _wallonia_place(lat: float, lng: float) -> str:
    best_d = 999.0
    best_lbl = "Wallonia, Belgium"
    for hlat, hlng, lbl in _WALLONIA_HUBS:
        d = ((lat - hlat) ** 2 + ((lng - hlng) * 0.64) ** 2) ** 0.5
        if d < best_d:
            best_d = d
            best_lbl = lbl
    if best_d <= 0.16:
        return best_lbl
    if lng < 4.45:
        return "Hainaut, Wallonia, Belgium"
    if lat > 50.56 and lng < 5.05:
        return "Brabant wallon, Belgium"
    if lat > 50.32 and lng >= 5.15:
        return "Liège Province, Wallonia, Belgium"
    if lng < 5.25:
        return "Namur Province, Wallonia, Belgium"
    return "Belgian Ardennes, Luxembourg Province"


def build_walloniaaerials(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[150/157] Building Géoportail de la Wallonie (SPW) — Belgium Historic Orthophotos (1971–2000)...", flush=True)
    cache_file = (raw_cache / "walloniaaerials_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, lo_yr, hi_yr, dlbl, poly_layer, _img_svc, slbl in WALLONIA_SURVEYS:
            sub = _query_arcgis_by_objectids(
                f"{WALLONIA_BASE}/{poly_layer}",
                f"WAL {dlbl}",
                where="1=1",
                out_fields="OBJECTID,IMAGE_NAME,DATE_FIRST,DATE_LAST,PROVIDER",
                batch_size=120,
                min_fill_ratio=0.80,
            )
            for r in sub:
                a = r["a"]
                yr = None
                for fld in ("DATE_FIRST", "DATE_LAST"):
                    val = a.get(fld)
                    if isinstance(val, (int, float)) and val != 0:
                        try:
                            y = datetime.datetime.fromtimestamp(val / 1000.0, tz=datetime.timezone.utc).year
                            if lo_yr <= y <= hi_yr:
                                yr = y
                                break
                        except Exception:
                            pass
                has_exact_yr = yr is not None
                if yr is None:
                    yr = lo_yr if lo_yr == hi_yr else (lo_yr + hi_yr) // 2
                rows.append({
                    "rk": rkey,
                    "id": r["id"],
                    "nm": clean_str(a.get("IMAGE_NAME"), max_len=44),
                    "yr": yr,
                    "dl": str(yr) if has_exact_yr or lo_yr == hi_yr else dlbl,
                    "sl": slbl,
                    "lat": r["lat"],
                    "lng": r["lng"],
                    "bb": r["bb"],
                })
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    # Keep only interior tiles (all 4 cardinal grid neighbors present) to eliminate white border nodata edges
    by_survey: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_survey[r["rk"]].append(r)
    filtered_rows: list[dict] = []
    for rk, sub in by_survey.items():
        bdeg = 0.05 if rk == "w71" else 0.03
        filtered_rows.extend(_filter_interior_grid_tiles(sub, bucket_deg=bdeg))

    buckets = defaultdict(list)
    seen = set()
    for r in filtered_rows:
        rk = r["rk"]
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (49.48 <= lat <= 50.82 and 2.82 <= lng <= 6.42):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        bbox = _mercator_square_bbox(lat, lng, r["bb"], inset=0.90)
        yr = int(r["yr"])
        dlbl = str(r["dl"])
        slbl = str(r["sl"])
        place = _wallonia_place(lat, lng)
        tile_ref = re.sub(r"^ORTHO_\d+(?:_\d+)?_+", "", str(r.get("nm") or "")).strip("_")
        title_s = clean_str(f"{place} — {dlbl} Historic Orthophoto", max_len=145)
        ref_txt = f"Tile {tile_ref} · " if tile_ref else ""
        notes = clean_str(f"{place} · {ref_txt}{slbl} · Service Public de Wallonie (SPW)", max_len=180)
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, dlbl, yr, notes, 800, 800, bbox, rk, None])

    url_rules = {}
    for rkey, _lo, _hi, _dlbl, _poly, img_svc, _slbl in WALLONIA_SURVEYS:
        srv = f"{WALLONIA_BASE}/{img_svc}/MapServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/export?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=320,320&format=jpg&f=image",
            "preview": f"{srv}/export?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=800,800&format=jpg&f=image",
            "full": f"{srv}/export?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=1200,1200&format=jpg&f=image",
            "page": "https://geoportail.wallonie.be/",
        }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "walloniaaerials",
        "title": "Géoportail de la Wallonie (SPW) — Belgium Historic Orthophotos (1971–2000)",
        "shortTitle": "Wallonia Belgium Historic Orthophotos (1971–2000)",
        "badge": "WAL",
        "city": "Wallonia, Belgium — Liège, Namur, Charleroi, Mons, Waterloo, Dinant, Bastogne & Tournai",
        "sourceUrl": "https://geoservices.wallonie.be/arcgis/rest/services/IMAGERIE",
        "publisher": "Service Public de Wallonie (SPW) — Géoportail de la Wallonie",
        "rights": (
            "Open historic orthophoto mosaics covering Wallonia across three regional aerial surveys "
            "(1971 B&W, 1978–1990 color, and 1994–2000 PPNC color), published openly by Service Public de Wallonie."
        ),
        "center": [50.32, 4.90],
        "zoom": 8,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


MHP_SERVICE = "https://montgomeryplans.org/server/rest/services/Overlays/Assorted_HP_Photos/MapServer/0"
MHP_IMG_PREFIX = "https://mcatlas.org/tiles/06_HistoricPreservation_PhotoArchives/"

_MHP_COMMUNITIES = [
    (38.9847, -77.0947, "Bethesda, MD"),
    (38.9896, -77.0714, "Chevy Chase, MD"),
    (38.9779, -77.0075, "Takoma Park, MD"),
    (38.9907, -77.0261, "Silver Spring, MD"),
    (39.0257, -77.0764, "Kensington, MD"),
    (39.0376, -77.0933, "Garrett Park, MD"),
    (38.9662, -77.1394, "Glen Echo, MD"),
    (39.0840, -77.1528, "Rockville, MD"),
    (39.1434, -77.2014, "Gaithersburg, MD"),
    (39.0182, -77.2086, "Potomac, MD"),
    (39.1459, -77.4169, "Poolesville, MD"),
    (39.2884, -77.2039, "Damascus, MD"),
    (39.1532, -77.0669, "Olney, MD"),
    (39.1501, -77.0286, "Sandy Spring, MD"),
    (39.1795, -77.0589, "Brookeville, MD"),
    (39.1859, -77.3164, "Boyds, MD"),
    (39.2387, -77.2794, "Clarksburg, MD"),
    (39.1032, -77.2953, "Darnestown, MD"),
    (39.1732, -77.2717, "Germantown, MD"),
    (39.0398, -77.0553, "Wheaton, MD"),
    (39.2087, -77.3769, "Barnesville, MD"),
    (39.1995, -77.1169, "Laytonsville, MD"),
]


def _mhp_place(lat: float, lng: float) -> str:
    best_d = 999.0
    best_lbl = "Montgomery County, MD"
    for clat, clng, lbl in _MHP_COMMUNITIES:
        d = ((lat - clat) ** 2 + ((lng - clng) * 0.78) ** 2) ** 0.5
        if d < best_d:
            best_d = d
            best_lbl = lbl
    return best_lbl if best_d <= 0.065 else "Montgomery County, MD"


def _parse_mhp_filename(fname: str) -> tuple[str, int | None, str]:
    """Parse Montgomery HP slide filename into (clean_title, year_or_none, date_label)."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", fname).strip()
    stem = re.sub(r"_img\d+[A-Za-z0-9-]*$", "", stem, flags=re.I).strip("_ ")
    parts = [p.strip() for p in stem.split("_") if p.strip()]

    year = None
    date_label = "1970s–2002"

    # Extract date ONLY from final date token (never from Atlas site codes like 12-21 or 11-24)
    if parts:
        dt_tok = parts[-1]
        if re.fullmatch(r"NO\s*DATE|ND|N\.?D\.?|UNDATED", dt_tok, re.I):
            parts.pop()
        else:
            m4 = re.search(r"\b(19[6-9]\d|200[0-4])\b", dt_tok)
            m_bldg = re.search(r"\b(18\d\d|19[0-5]\d)\b", dt_tok)
            m_post = re.search(r"\b(200[5-9]|20[12]\d)\b", dt_tok)
            m_mmyy = re.fullmatch(r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec|[01]?\d)[-./](\d{2})", dt_tok, re.I)
            m_mdyy = re.fullmatch(r"\d{1,2}[-./]\d{1,2}[-./](\d{2})", dt_tok)
            m_mon = re.fullmatch(r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*", dt_tok, re.I)
            if m_post:
                return ("", 9999, "")
            elif m4:
                year = int(m4.group(1))
                date_label = dt_tok if len(dt_tok) <= 18 else str(year)
                parts.pop()
            elif m_bldg:
                # Pre-1960 year in final token is the building's construction date, not the 35mm slide photo date
                parts.pop()
            elif m_mmyy or m_mdyy:
                yy = int((m_mmyy or m_mdyy).group(1))
                if yy <= 4 or yy >= 60:
                    y_full = (2000 + yy) if yy <= 4 else (1900 + yy)
                    if 1960 <= y_full <= 2004:
                        year = y_full
                        date_label = dt_tok if len(dt_tok) <= 18 else str(year)
                parts.pop()
            elif m_mon:
                parts.pop()

    # Drop generic/internal Atlas area & site code prefixes while preserving meaningful titles
    cleaned = []
    for idx, p in enumerate(parts):
        if re.fullmatch(r"NO\s*(?:ADDR|AREA|SITE|NAME|TITLE|DESC|DATA)", p, re.I):
            continue
        if idx == 0 and re.fullmatch(
            r"PA\s*\d+(?:[A-Za-z]?|-\d+[A-Za-z]?)|Loose\s+Slides?|Architecture of Montgomery County|Assorted|HP\d*|Misc",
            p,
            re.I,
        ):
            continue
        if idx <= 2 and re.fullmatch(r"\d{1,3}[-/]\d{1,3}[A-Za-z]?|\d{1,4}", p):
            continue
        cleaned.append(p)

    # Merge cleaned tokens nicely: Subject — Address when both present
    cleaned = [re.sub(r"\s+", " ", c).strip(" -,;:") for c in cleaned if c.strip(" -,;:")]
    if len(cleaned) >= 2 and re.match(r"^\d+\s+[A-Za-z]", cleaned[0]):
        # First token is street address, remaining tokens are subject
        addr = cleaned[0]
        subj = " — ".join(cleaned[1:])
        if re.fullmatch(r"\(\d{4}s?\)", subj):
            title = f"{addr} {subj}"
        else:
            title = f"{subj} ({addr})"
    elif cleaned:
        title = " — ".join(cleaned)
    else:
        title = "Historic Preservation 35mm Slide"

    title = re.sub(r"\bw-([a-z])", r"with \1", title)
    return (title, year, date_label)


def build_montgomeryhp(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[151/157] Building Montgomery Planning — Historic Preservation 35mm Slide Archive (1961–2003)...", flush=True)
    cache_file = (raw_cache / "montgomeryhp_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        offset = 0
        page_size = 2000
        while True:
            q = urllib.parse.urlencode({
                "where": "1=1",
                "outFields": "OBJECTID,PIC_URL",
                "outSR": "4326",
                "resultOffset": str(offset),
                "resultRecordCount": str(page_size),
                "f": "json",
            })
            req = urllib.request.Request(f"{MHP_SERVICE}/query?{q}", headers={"User-Agent": APP_USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            feats = data.get("features") or []
            if not feats:
                break
            for f in feats:
                g = f.get("geometry") or {}
                a = f.get("attributes") or {}
                x, y = g.get("x"), g.get("y")
                pic = str(a.get("PIC_URL") or "").strip()
                oid = a.get("OBJECTID")
                if x is None or y is None or not pic or oid is None:
                    continue
                # Exclude the Fairfax VA fallback dummy centroid (~10,874 unlocated NO ADDR slides)
                if abs(float(y) - 38.929095) < 0.0025 and abs(float(x) - (-77.394881)) < 0.0025:
                    continue
                if not (38.93 <= float(y) <= 39.36 and -77.54 <= float(x) <= -76.88):
                    continue
                rows.append({"id": int(oid), "lat": float(y), "lng": float(x), "u": pic})
            print(f"    [MHP] fetched offset={offset:,} (+{len(feats):,} raw, {len(rows):,} geolocated)", flush=True)
            if not data.get("exceededTransferLimit") and len(feats) < page_size:
                break
            offset += len(feats)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        oid = int(r["id"])
        pid = f"mhp_{oid}"
        if pid in seen:
            continue
        pic = r["u"]
        if pic.startswith("http://mcatlas.org/"):
            pic = "https://" + pic[len("http://"):]
        if not pic.startswith(MHP_IMG_PREFIX):
            continue
        rel = pic[len(MHP_IMG_PREFIX):].lstrip("/")
        if not rel or not re.search(r"\.(?:jpe?g|png|webp)$", rel, re.I):
            continue
        fname = rel.split("/")[-1]
        title_raw, yr, dlbl = _parse_mhp_filename(fname)
        if yr is not None and yr > 2004:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        place = _mhp_place(lat, lng)
        title_s = clean_str(title_raw, max_len=148) or f"Historic Slide — {place}"
        notes = clean_str(f"{place} · 35mm Archival Slide · Montgomery County Planning Historic Preservation", max_len=180)
        enc_rel = urllib.parse.quote(rel, safe="/:%")
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, dlbl, yr, notes, 1000, 700, enc_rel, "hp", None])

    url_rules = {
        "hp": {
            "thumb": f"{MHP_IMG_PREFIX}{{v0}}",
            "preview": f"{MHP_IMG_PREFIX}{{v0}}",
            "full": f"{MHP_IMG_PREFIX}{{v0}}",
            "page": "https://montgomeryplanning.org/planning/historic/",
        }
    }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "montgomeryhp",
        "title": "Montgomery Planning — Historic Preservation 35mm Slide Archive (1961–2003)",
        "shortTitle": "Montgomery County MD Historic Slides (1961–2003)",
        "badge": "MHP",
        "city": "Montgomery County, Maryland — Bethesda, Takoma Park, Rockville, Silver Spring, Glen Echo & Poolesville",
        "sourceUrl": MHP_SERVICE,
        "publisher": "Montgomery County Planning Department — Historic Preservation Office (M-NCPPC)",
        "rights": (
            "Digitized 35mm archival slides and historic architectural survey photographs across Montgomery County, Maryland "
            "(1961–2003), published openly by the Montgomery County Planning Department."
        ),
        "center": [39.11, -77.16],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


GREENVILLE_BASE = "https://www.gcgis.org/arcgisim/rest/services/Imagery"
_GREENVILLE_HUBS = [
    (34.8526, -82.3940, "Downtown Greenville, SC"),
    (34.9387, -82.2271, "Greer, SC"),
    (34.7787, -82.3101, "Mauldin, SC"),
    (34.7371, -82.2543, "Simpsonville, SC"),
    (34.6935, -82.2001, "Fountain Inn, SC"),
    (34.9679, -82.4432, "Travelers Rest, SC"),
    (34.8893, -82.4540, "Berea & West Greenville, SC"),
    (34.9204, -82.3107, "Taylors & Wade Hampton, SC"),
    (34.8051, -82.2382, "Five Forks, SC"),
    (35.0332, -82.5015, "Marietta & Slater, SC"),
    (35.1065, -82.6251, "Caesar's Head & Blue Ridge Escarpment, SC"),
    (35.1462, -82.3712, "Gowensville & Northern Greenville County, SC"),
    (34.6029, -82.3390, "Fork Shoals & Southern Greenville County, SC"),
    (34.7254, -82.3735, "Piedmont & Saluda River, SC"),
]


def _greenville_place(lat: float, lng: float) -> str:
    best_d = 999.0
    best_lbl = "Greenville County, SC"
    for hlat, hlng, lbl in _GREENVILLE_HUBS:
        d = ((lat - hlat) ** 2 + ((lng - hlng) * 0.82) ** 2) ** 0.5
        if d < best_d:
            best_d = d
            best_lbl = lbl
    if best_d <= 0.085:
        return best_lbl
    if lat >= 35.02:
        return "Blue Ridge Foothills, Greenville County, SC"
    if lat <= 34.68:
        return "Southern Greenville County, SC"
    return "Greenville County, SC"


def build_greenvillesc(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[152/157] Building Greenville County GIS — Upstate South Carolina Historic Aerials (1989 & 2003)...", flush=True)
    cache_file = (raw_cache / "greenvillesc_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        raw = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows89 = _query_arcgis_imageserver_oid(
            f"{GREENVILLE_BASE}/HIST1989/ImageServer",
            "GSC 1989",
            out_fields="OBJECTID,Name,Category",
            page_size=500,
            min_fill_ratio=0.70,
        )
        rows03 = _query_arcgis_imageserver_oid(
            f"{GREENVILLE_BASE}/ORTHO2003/ImageServer",
            "GSC 2003",
            out_fields="OBJECTID,Name,Category",
            page_size=1000,
            min_fill_ratio=0.70,
        )
        raw = {"1989": rows89, "2003": rows03}
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(raw, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()

    # 1. All interior 1989 1.55 km x 1.55 km B&W survey tiles (exclude outer county-edge nodata tiles)
    for r in _filter_interior_grid_tiles(raw["1989"], bucket_deg=0.025):
        oid = int(r["id"])
        pid = f"g89_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (34.45 <= lat <= 35.25 and -82.80 <= lng <= -82.05):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        bbox = _mercator_square_bbox(lat, lng, r["bb"], inset=0.95)
        place = _greenville_place(lat, lng)
        nm = str(r.get("nm") or "").strip()
        title_s = clean_str(f"{place} — 1989 Historic Aerial", max_len=145)
        ref_txt = f"Tile {nm} · " if nm else ""
        notes = clean_str(f"{place} · {ref_txt}1989 B&W Orthophoto Survey · Greenville County GIS", max_len=180)
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, "1989", 1989, notes, 800, 800, bbox, "g89", None])

    # 2. Group 16,480 tiny 0.39 km 2003 6-inch tiles into interior 2x2 (~0.78 km) macro-tiles (full 4 subtiles + 4 cardinal neighbors)
    cells: dict[tuple[int, int], list[dict]] = defaultdict(list)
    dlat_cell, dlng_cell = 0.0070, 0.0084
    for r in raw["2003"]:
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (34.45 <= lat <= 35.25 and -82.80 <= lng <= -82.05):
            continue
        gx = int(math.floor((lng + 83.0) / dlng_cell))
        gy = int(math.floor((lat - 34.4) / dlat_cell))
        cells[(gx, gy)].append(r)

    full_cells = {k for k, v in cells.items() if len(v) >= 4}
    for (gx, gy), items in sorted(cells.items()):
        if (gx, gy) not in full_cells:
            continue
        if not all((gx + dx, gy + dy) in full_cells for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            continue
        xs0, ys0, xs1, ys1 = [], [], [], []
        for it in items:
            p = [float(v) for v in it["bb"].split(",")]
            xs0.append(p[0]); ys0.append(p[1]); xs1.append(p[2]); ys1.append(p[3])
        lat = (min(ys0) + max(ys1)) * 0.5
        lng = (min(xs0) + max(xs1)) * 0.5
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        union_bb = f"{min(xs0):.5f},{min(ys0):.5f},{max(xs1):.5f},{max(ys1):.5f}"
        bbox = _mercator_square_bbox(lat, lng, union_bb, inset=0.96)
        pid = f"g03_{gx}_{gy}"
        if pid in seen:
            continue
        place = _greenville_place(lat, lng)
        title_s = clean_str(f"{place} — 2003 Color Orthophoto", max_len=145)
        notes = clean_str(f"{place} · 2003 6-inch Color Orthophoto Survey · Greenville County GIS", max_len=180)
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, "2003", 2003, notes, 800, 800, bbox, "g03", None])

    url_rules = {
        "g89": {
            "thumb": f"{GREENVILLE_BASE}/HIST1989/ImageServer/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=320,320&format=jpg&f=image",
            "preview": f"{GREENVILLE_BASE}/HIST1989/ImageServer/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=800,800&format=jpg&f=image",
            "full": f"{GREENVILLE_BASE}/HIST1989/ImageServer/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=1200,1200&format=jpg&f=image",
            "page": "https://www.gcgis.org/",
        },
        "g03": {
            "thumb": f"{GREENVILLE_BASE}/ORTHO2003/ImageServer/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=320,320&format=jpg&f=image",
            "preview": f"{GREENVILLE_BASE}/ORTHO2003/ImageServer/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=800,800&format=jpg&f=image",
            "full": f"{GREENVILLE_BASE}/ORTHO2003/ImageServer/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=1200,1200&format=jpg&f=image",
            "page": "https://www.gcgis.org/",
        },
    }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "greenvillesc",
        "title": "Greenville County GIS — Upstate South Carolina Historic Aerials (1989 & 2003)",
        "shortTitle": "Greenville County SC Historic Aerials (1989–2003)",
        "badge": "GSC",
        "city": "Greenville County, South Carolina — Greenville, Greer, Mauldin, Simpsonville, Travelers Rest & Blue Ridge Foothills",
        "sourceUrl": GREENVILLE_BASE,
        "publisher": "Greenville County Geographic Information Systems (GCGIS)",
        "rights": (
            "Countywide historical aerial orthophoto surveys of Greenville County and Upstate South Carolina "
            "(1989 B&W and 2003 6-inch color), published openly by Greenville County GIS."
        ),
        "center": [34.87, -82.38],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


LINCOLN_BASE = "https://gis.lincoln.ne.gov/image/rest/services/Aerials"
LINCOLN_SERVICES = [
    ("l41", 1941, "1941", "Aerial1941", "1941 B&W Historic Aerial Survey"),
    ("l57", 1957, "1957", "Aerial1957", "1957 B&W Lancaster County Aerial Survey"),
    ("l64", 1964, "1964", "Aerial1964", "1964 B&W Historic Aerial Survey"),
    ("l93", 1993, "1993", "Aerial1993", "1993 B&W Orthophoto Survey"),
    ("l97", 1997, "1997", "Aerial1997", "1997 B&W Orthophoto Survey"),
    ("l99", 1999, "1999", "Aerial1999", "1999 Orthophoto Survey"),
    ("l02", 2002, "2002", "Aerial2002", "2002 Color Orthophoto Survey"),
]

_LINCOLN_HUBS = [
    (40.8136, -96.7026, "Downtown Lincoln & Haymarket, NE"),
    (40.8202, -96.7005, "UNL & Central Lincoln, NE"),
    (40.8297, -96.6660, "East Campus & University Place, Lincoln, NE"),
    (40.8586, -96.6336, "Havelock & Northeast Lincoln, NE"),
    (40.8510, -96.7592, "Lincoln Airport & Air Park, NE"),
    (40.7689, -96.6850, "South Lincoln & Country Club, NE"),
    (40.7600, -96.7300, "Wilderness Park & Southwest Lincoln, NE"),
    (40.9153, -96.5292, "Waverly, NE"),
    (40.6219, -96.6289, "Hickman, NE"),
    (40.9078, -96.8639, "Malcolm, NE"),
    (40.6808, -96.5072, "Bennet, NE"),
    (40.9564, -96.7833, "Raymond, NE"),
    (40.7378, -96.8439, "Denton, NE"),
    (40.5381, -96.7867, "Hallam & Southern Lancaster County, NE"),
    (40.5381, -96.5789, "Firth & Panama, NE"),
]


def _lincoln_place(lat: float, lng: float) -> str:
    best_d = 999.0
    best_lbl = "Lancaster County, NE"
    for hlat, hlng, lbl in _LINCOLN_HUBS:
        d = ((lat - hlat) ** 2 + ((lng - hlng) * 0.76) ** 2) ** 0.5
        if d < best_d:
            best_d = d
            best_lbl = lbl
    if best_d <= 0.065:
        return best_lbl
    if lat >= 40.92:
        return "Northern Lancaster County, NE"
    if lat <= 40.65:
        return "Southern Lancaster County, NE"
    return "Lincoln & Lancaster County, NE"


def build_lincolnne(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[153/157] Building City of Lincoln & Lancaster County GIS — Nebraska Historic Aerials (1941–2002)...", flush=True)
    cache_file = (raw_cache / "lincolnne_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, dlbl, svc, slbl in LINCOLN_SERVICES:
            sub = _query_arcgis_imageserver_oid(
                f"{LINCOLN_BASE}/{svc}/ImageServer",
                f"LNE {dlbl}",
                out_fields="OBJECTID,Name,Category",
                page_size=250,
                min_fill_ratio=0.45,
            )
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["dl"] = dlbl
                r["sl"] = slbl
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (40.48 <= lat <= 41.10 and -97.00 <= lng <= -96.40):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        yr = int(r["yr"])
        inset = 0.88 if yr <= 1964 else 0.94
        bbox = _mercator_square_bbox(lat, lng, r["bb"], inset=inset)
        dlbl = str(r["dl"])
        slbl = str(r["sl"])
        place = _lincoln_place(lat, lng)
        nm = str(r.get("nm") or "").strip()
        title_s = clean_str(f"{place} — {dlbl} Historic Aerial", max_len=145)
        ref_txt = f"Frame {nm} · " if nm else ""
        notes = clean_str(f"{place} · {ref_txt}{slbl} · City of Lincoln & Lancaster County GIS", max_len=180)
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, dlbl, yr, notes, 800, 800, bbox, rk, None])

    url_rules = {}
    for rkey, _yr, _dlbl, svc, _slbl in LINCOLN_SERVICES:
        srv = f"{LINCOLN_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=320,320&format=jpg&f=image",
            "preview": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=800,800&format=jpg&f=image",
            "full": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=1200,1200&format=jpg&f=image",
            "page": "https://www.lincoln.ne.gov/City/Departments/LTU/GIS",
        }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "lincolnne",
        "title": "City of Lincoln & Lancaster County GIS — Nebraska Historic Aerials (1941–2002)",
        "shortTitle": "Lincoln & Lancaster County NE Aerials (1941–2002)",
        "badge": "LNE",
        "city": "Lincoln & Lancaster County, Nebraska — Downtown Lincoln, UNL, Havelock, Waverly, Hickman & Malcolm",
        "sourceUrl": LINCOLN_BASE,
        "publisher": "City of Lincoln & Lancaster County Geographic Information Systems",
        "rights": (
            "Seven multi-decade historical aerial photography surveys across Lincoln and Lancaster County, Nebraska "
            "(1941, 1957, 1964, 1993, 1997, 1999, and 2002), published openly by Lincoln-Lancaster County GIS."
        ),
        "center": [40.81, -96.69],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


BRAZOS_BASE = "https://maps.bryantx.gov/image/rest/services/Imagery"
BRAZOS_SERVICES = [
    ("b36", 1936, "1936", "BRAZOS_1936_cached", "1936 B&W Historic Aerial Survey"),
    ("b40", 1940, "1940", "BRAZOS_1940_cached", "1940 USDA B&W Aerial Survey"),
    ("b64", 1964, "1964", "BRAZOS_1964_cached", "1964 B&W Historic Aerial Survey"),
    ("b71", 1971, "1971", "BRAZOS_1971_cached", "1971 B&W Historic Aerial Survey"),
    ("b73", 1973, "1973", "BRAZOS_1973_cached", "1973 B&W Historic Aerial Survey"),
    ("b79", 1979, "1979", "BRAZOS_1979", "1979 B&W Historic Aerial Survey"),
    ("b88", 1988, "1988", "BRAZOS_1988_cached", "1988 B&W Historic Aerial Survey"),
]

_BRAZOS_HUBS = [
    (30.6744, -96.3700, "Downtown Bryan, TX"),
    (30.6187, -96.3365, "Texas A&M & College Station, TX"),
    (30.5886, -96.3638, "Easterwood & West College Station, TX"),
    (30.7156, -96.3314, "North Bryan & Coulter Field, TX"),
    (30.7935, -96.2669, "Kurten & Northeast Brazos County, TX"),
    (30.5335, -96.3016, "Wellborn & South College Station, TX"),
    (30.4649, -96.2044, "Millican & Navasota Valley, TX"),
    (30.6300, -96.4750, "Brazos River Valley, TX"),
    (30.8650, -96.4250, "Benchley & Northern Brazos County, TX"),
]


def _brazos_place(lat: float, lng: float) -> str:
    best_d = 999.0
    best_lbl = "Brazos County, TX"
    for hlat, hlng, lbl in _BRAZOS_HUBS:
        d = ((lat - hlat) ** 2 + ((lng - hlng) * 0.86) ** 2) ** 0.5
        if d < best_d:
            best_d = d
            best_lbl = lbl
    if best_d <= 0.085:
        return best_lbl
    if lat >= 30.76:
        return "Northern Brazos County, TX"
    if lat <= 30.50:
        return "Southern Brazos County, TX"
    return "Bryan–College Station, Brazos County, TX"


def build_brazostx(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[154/157] Building City of Bryan / Brazos County GIS — Texas Historic Aerials (1936–1988)...", flush=True)
    cache_file = (raw_cache / "brazostx_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, dlbl, svc, slbl in BRAZOS_SERVICES:
            sub = _query_arcgis_imageserver_oid(
                f"{BRAZOS_BASE}/{svc}/ImageServer",
                f"BRZ {dlbl}",
                out_fields="OBJECTID,Name,Category",
                page_size=250,
                min_fill_ratio=0.45,
            )
            for r in sub:
                r["rk"] = rkey
                r["yr"] = yr
                r["dl"] = dlbl
                r["sl"] = slbl
                rows.append(r)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (30.30 <= lat <= 31.05 and -96.70 <= lng <= -96.00):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        yr = int(r["yr"])
        inset = 0.88 if yr <= 1973 else 0.92
        bbox = _mercator_square_bbox(lat, lng, r["bb"], inset=inset)
        dlbl = str(r["dl"])
        slbl = str(r["sl"])
        place = _brazos_place(lat, lng)
        nm = str(r.get("nm") or "").strip()
        if nm.lower().startswith("band_"):
            nm = ""
        title_s = clean_str(f"{place} — {dlbl} Historic Aerial", max_len=145)
        ref_txt = f"Frame {nm} · " if nm else ""
        notes = clean_str(f"{place} · {ref_txt}{slbl} · City of Bryan & Brazos County GIS", max_len=180)
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, dlbl, yr, notes, 800, 800, bbox, rk, None])

    url_rules = {}
    for rkey, _yr, _dlbl, svc, _slbl in BRAZOS_SERVICES:
        srv = f"{BRAZOS_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=320,320&format=jpg&f=image",
            "preview": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=800,800&format=jpg&f=image",
            "full": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=1200,1200&format=jpg&f=image",
            "page": "https://www.bryantx.gov/geographic-information-systems/",
        }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "brazostx",
        "title": "City of Bryan / Brazos County GIS — Texas Historic Aerials (1936–1988)",
        "shortTitle": "Bryan–College Station TX Aerials (1936–1988)",
        "badge": "BRZ",
        "city": "Brazos County, Texas — Bryan, College Station, Texas A&M, Wellborn, Kurten & Brazos River Valley",
        "sourceUrl": BRAZOS_BASE,
        "publisher": "City of Bryan & Brazos County Geographic Information Systems",
        "rights": (
            "Seven pre-1990 historical B&W aerial photography surveys covering Bryan, College Station, Texas A&M, "
            "and Brazos County (1936, 1940, 1964, 1971, 1973, 1979, and 1988), published openly by City of Bryan GIS."
        ),
        "center": [30.65, -96.34],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


JEFFERSON_BASE = "https://jpgis.jeffparish.net/imagery/rest/services/AERIALS"
JEFFERSON_SERVICES = [
    ("j95", 1995, "1995", "AERIALS_1995_IMG", "1995 Pre-Katrina Orthophoto Survey"),
    ("j00", 2000, "2000", "AERIALS_2000_IMG", "2000 Pre-Katrina Color Orthophoto Survey"),
    ("j03", 2003, "2003", "AERIALS_2003_IMG", "2003 Pre-Katrina Color Orthophoto Survey"),
]

_JEFFERSON_HUBS = [
    (29.9941, -90.1778, "Metairie & Lake Pontchartrain, LA"),
    (29.9941, -90.2417, "Kenner & New Orleans Airport, LA"),
    (29.9410, -90.2034, "Harahan & River Ridge, LA"),
    (29.9635, -90.1650, "Old Jefferson & Elmwood, LA"),
    (29.9146, -90.0539, "Gretna & Mississippi River, LA"),
    (29.9035, -90.0773, "Harvey & Terrytown, LA"),
    (29.8994, -90.1003, "Marrero, LA"),
    (29.9060, -90.1423, "Westwego, LA"),
    (29.9122, -90.2037, "Avondale & Bridge City, LA"),
    (29.7366, -90.1112, "Jean Lafitte & Barataria, LA"),
    (29.2366, -89.9873, "Grand Isle & Gulf Coast, LA"),
]


def _jefferson_place(lat: float, lng: float) -> str:
    best_d = 999.0
    best_lbl = "Jefferson Parish, Greater New Orleans, LA"
    for hlat, hlng, lbl in _JEFFERSON_HUBS:
        d = ((lat - hlat) ** 2 + ((lng - hlng) * 0.87) ** 2) ** 0.5
        if d < best_d:
            best_d = d
            best_lbl = lbl
    if best_d <= 0.065:
        return best_lbl
    if lat < 29.45:
        return "Grand Isle & Barataria Bay, LA"
    if lat < 29.82:
        return "Barataria Basin, Jefferson Parish, LA"
    return "Jefferson Parish, Greater New Orleans, LA"


def build_jeffersonla(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[155/157] Building Jefferson Parish GIS — Pre-Katrina Greater New Orleans Historic Aerials (1995–2003)...", flush=True)
    cache_file = (raw_cache / "jeffersonla_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        rows = []
        for rkey, yr, dlbl, svc, slbl in JEFFERSON_SERVICES:
            sub = _query_arcgis_by_objectids(
                f"{JEFFERSON_BASE}/{svc}/ImageServer",
                f"JLA {dlbl}",
                where="CATEGORY=1",
                out_fields="OBJECTID,NAME,CATEGORY",
                batch_size=80,
                min_fill_ratio=0.55,
            )
            for r in sub:
                a = r["a"]
                nm = a.get("NAME") or a.get("Name") or a.get("name") or ""
                rows.append({
                    "rk": rkey,
                    "id": r["id"],
                    "nm": clean_str(nm, max_len=40),
                    "yr": yr,
                    "dl": dlbl,
                    "sl": slbl,
                    "lat": r["lat"],
                    "lng": r["lng"],
                    "bb": r["bb"],
                })
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        rk = r["rk"]
        oid = int(r["id"])
        pid = f"{rk}_{oid}"
        if pid in seen:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (29.15 <= lat <= 30.12 and -90.40 <= lng <= -89.85):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        bbox = _mercator_square_bbox(lat, lng, r["bb"], inset=0.94)
        yr = int(r["yr"])
        dlbl = str(r["dl"])
        slbl = str(r["sl"])
        place = _jefferson_place(lat, lng)
        nm = str(r.get("nm") or "").strip()
        title_s = clean_str(f"{place} — {dlbl} Pre-Katrina Aerial", max_len=145)
        ref_txt = f"Tile {nm} · " if nm else ""
        notes = clean_str(f"{place} · {ref_txt}{slbl} · Jefferson Parish GIS", max_len=180)
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, dlbl, yr, notes, 800, 800, bbox, rk, None])

    url_rules = {}
    for rkey, _yr, _dlbl, svc, _slbl in JEFFERSON_SERVICES:
        srv = f"{JEFFERSON_BASE}/{svc}/ImageServer"
        url_rules[rkey] = {
            "thumb": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=320,320&format=jpg&f=image",
            "preview": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=800,800&format=jpg&f=image",
            "full": f"{srv}/exportImage?bbox={{v0}}&bboxSR=4326&imageSR=3857&size=1200,1200&format=jpg&f=image",
            "page": "https://www.jeffparish.gov/",
        }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "jeffersonla",
        "title": "Jefferson Parish GIS — Pre-Katrina Greater New Orleans Historic Aerials (1995–2003)",
        "shortTitle": "Greater New Orleans Pre-Katrina Aerials (1995–2003)",
        "badge": "JLA",
        "city": "Jefferson Parish, Greater New Orleans, Louisiana — Metairie, Kenner, Gretna, Harvey, Barataria & Grand Isle",
        "sourceUrl": JEFFERSON_BASE,
        "publisher": "Jefferson Parish Geographic Information Systems (JPGIS)",
        "rights": (
            "Pre-Hurricane Katrina aerial orthophoto surveys (1995, 2000, and 2003) across Metairie, Kenner, "
            "West Bank, Barataria Basin, and Grand Isle, published openly by Jefferson Parish GIS."
        ),
        "center": [29.88, -90.14],
        "zoom": 10,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
        "geolocatedCount": count,
        "uniqueLocationCount": len(locations),
        "urlRules": url_rules,
        "locations": locations,
    }
    return write_archive(out_dir, payload)


_QHR_HUBS = [
    (-27.4698, 153.0251, "Brisbane, Queensland"),
    (-19.2590, 146.8169, "Townsville, Queensland"),
    (-16.9186, 145.7781, "Cairns, Queensland"),
    (-23.3791, 150.5100, "Rockhampton, Queensland"),
    (-27.5598, 151.9507, "Toowoomba, Queensland"),
    (-27.6167, 152.7667, "Ipswich, Queensland"),
    (-25.5372, 152.7019, "Maryborough, Queensland"),
    (-24.8661, 152.3489, "Bundaberg, Queensland"),
    (-21.1411, 149.1860, "Mackay, Queensland"),
    (-20.0769, 146.2614, "Charters Towers, Queensland"),
    (-20.7256, 139.4927, "Mount Isa, Queensland"),
    (-15.4758, 145.2471, "Cooktown, Queensland"),
    (-28.2153, 152.0353, "Warwick, Queensland"),
    (-26.1897, 152.6657, "Gympie, Queensland"),
    (-28.0167, 153.4000, "Gold Coast, Queensland"),
    (-26.6500, 153.0667, "Sunshine Coast, Queensland"),
    (-17.6706, 141.0792, "Normanton & Gulf Country, Queensland"),
    (-23.4422, 144.2489, "Longreach & Outback Queensland"),
    (-26.5733, 148.7869, "Roma & Darling Downs, Queensland"),
]


def _qhr_place(lat: float, lng: float, _desc: str) -> str:
    best_d = 999.0
    best_lbl = "Queensland, Australia"
    for hlat, hlng, lbl in _QHR_HUBS:
        d = ((lat - hlat) ** 2 + (lng - hlng) ** 2) ** 0.5
        if d < best_d:
            best_d = d
            best_lbl = lbl
    if best_d <= 0.65:
        return best_lbl
    if lat > -18.5:
        return "Far North Queensland, Australia"
    if lng < 146.0:
        return "Outback Queensland, Australia"
    if lat > -24.5:
        return "Central Queensland, Australia"
    return "South East Queensland, Australia"


def _qhr_clean_title(raw_t: str, _desc: str, cats: str) -> tuple[str | None, str]:
    if re.search(r"\b20(?:0[5-9]|[12]\d)\b", raw_t + " " + cats):
        return (None, "")
    if re.match(r"^\d{4}\s+playshed\b", raw_t, re.I):
        return (None, "")
    t = re.sub(r"\s*\((?:18\d\d|19\d\d|200[0-4])\)\s*$", "", raw_t).strip()
    t = re.sub(r",\s*(?:18\d\d|19\d\d|200[0-4])\s*$", "", t).strip()
    t = re.sub(r"\s*\(QHR\s*\d+\)\s*", " ", t, flags=re.I).strip()
    t = re.sub(r"\s+", " ", t).strip(" -,;:")
    return (t or raw_t, "")


def build_qhrqueensland(out_dir: Path, raw_cache: Path | None) -> dict:
    return _build_commons_glam_archive(
        out_dir=out_dir,
        raw_cache=raw_cache,
        idx_label="156/157",
        slug="qhrqueensland",
        title="Queensland Heritage Register — Historic Queensland Places (1964–2004)",
        short_title="Queensland Heritage Register (1964–2004)",
        badge="QHR",
        city="Queensland, Australia — Brisbane, Townsville, Cairns, Rockhampton, Toowoomba, Charters Towers & Outback",
        source_url="https://commons.wikimedia.org/wiki/Category:Images_from_the_Queensland_Heritage_Register",
        publisher="State of Queensland (Department of Environment, Science and Innovation) via Wikimedia Commons",
        rights=(
            "Geolocated pre-2005 architectural and heritage survey photographs from the Queensland Heritage Register "
            "(1964–2004, CC BY 3.0 AU) via Wikimedia Commons."
        ),
        center=[-23.5, 147.8],
        zoom=5,
        queries=[
            ('filetype:bitmap deepcategory:"Images from the Queensland Heritage Register" nearcoord:20000km,0,0', 3000),
        ],
        place_fn=_qhr_place,
        institution_label="Queensland Heritage Register",
        title_clean_fn=_qhr_clean_title,
        prefer_desc_date=False,
        allow_undated_match_re=None,
        reject_modern_exif=True,
        min_year=1850,
        max_year=2004,
        pace_sec=0.14,
    )


CHARTRES_LAYER = (
    "https://services9.arcgis.com/LdgARIbBHgoBPTKs/arcgis/rest/services/"
    "survey123_281d9d999062492dbe74f529219c7e1a/FeatureServer/0"
)
_CHARTRES_MODERN_RE = re.compile(
    r"^(?:IMG_|PXL_|DSC_|DCIM|202\d|201\d|photo_?20)|actuel|comparaison|\b202[0-6]\b",
    re.I,
)
_CHARTRES_ABBR = [
    (r"^Bd\b", "Boulevard"),
    (r"^Pl\b", "Place"),
    (r"^Fbg\b", "Faubourg"),
    (r"^Fg\b", "Faubourg"),
    (r"^Av\b", "Avenue"),
    (r"^Sq\b", "Square"),
    (r"^Carref\b", "Carrefour"),
    (r"^Imp\b", "Impasse"),
    (r"^Quai\b", "Quai"),
    (r"^Porte\b", "Porte"),
    (r"^Vue\b", "Vue"),
    (r"\bSt-", "Saint-"),
    (r"\bSte-", "Sainte-"),
    (r"\bSt\b", "Saint"),
    (r"\bSte\b", "Sainte"),
    (r"\bfg-", "du Faubourg "),
]


def _chartres_clean_title(fname: str) -> str:
    stem = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", fname).strip()
    # Remove trailing duplicate/index numbers like _1, -369, (1)
    stem = re.sub(r"\s*\(\d+\)\s*$", "", stem)
    stem = re.sub(r"[_-]\d{1,4}$", "", stem)
    stem = stem.replace("_", " ").strip(" -")
    # Convert hyphenated slugs (when mostly lowercase) to spaces while keeping Saint-X / Hotel-Dieu
    if " " not in stem and "-" in stem:
        stem = re.sub(r"(?<!St)(?<!Ste)(?<!Saint)(?<!Sainte)-", " ", stem)
    for pat, repl in _CHARTRES_ABBR:
        stem = re.sub(pat, repl, stem, flags=re.I)
    # Polish common Chartres street names
    stem = re.sub(r"^Rue ([a-zà-ÿ])", lambda m: "Rue " + m.group(1).upper(), stem)
    stem = re.sub(r"^Boulevard ([A-Za-zÀ-ÿ])", lambda m: "Boulevard " + m.group(1).upper(), stem)
    stem = re.sub(r"^Place ([A-Za-zÀ-ÿ])", lambda m: "Place " + m.group(1).upper(), stem)
    stem = re.sub(r"^Faubourg ([A-Za-zÀ-ÿ])", lambda m: "Faubourg " + m.group(1).upper(), stem)
    stem = re.sub(r"\bhotel dieu\b", "Hôtel-Dieu", stem, flags=re.I)
    stem = re.sub(r"\bcathedrale\b", "Cathédrale", stem, flags=re.I)
    stem = re.sub(r"\bmarche\b", "Marché", stem, flags=re.I)
    stem = re.sub(r"\bcloître\b|\bcloitre\b", "Cloître", stem, flags=re.I)
    stem = re.sub(r"\bSaint-andre\b", "Saint-André", stem, flags=re.I)
    stem = re.sub(r"\bSaint-cheron\b", "Saint-Chéron", stem, flags=re.I)
    stem = re.sub(r"\bSaint-brice\b", "Saint-Brice", stem, flags=re.I)
    stem = re.sub(r"\bSaint-jean\b", "Saint-Jean", stem, flags=re.I)
    stem = re.sub(r"\bSaint-pierre\b", "Saint-Pierre", stem, flags=re.I)
    stem = re.sub(r"\bSainte-foy\b", "Sainte-Foy", stem, flags=re.I)
    stem = re.sub(r"\bSaint-aignan\b", "Saint-Aignan", stem, flags=re.I)
    stem = re.sub(r"\bSaint-michel\b", "Saint-Michel", stem, flags=re.I)
    stem = re.sub(r"\bPlace Gare\b", "Place de la Gare", stem, flags=re.I)
    stem = re.sub(r"\bdassises\b", "d'Assises", stem, flags=re.I)
    stem = re.sub(r"\bentree\b", "Entrée", stem, flags=re.I)
    stem = re.sub(r"\s+", " ", stem).strip(" -,;:")
    if stem and stem[0].islower():
        stem = stem[0].upper() + stem[1:]
    if not stem:
        return "Vue ancienne de Chartres"
    if "chartres" not in stem.lower():
        return f"{stem}, Chartres"
    return stem


def build_chartrespostcards(out_dir: Path, raw_cache: Path | None) -> dict:
    print("\n[157/157] Building Chartres Métropole — Vintage Postcards of Chartres (1900s–1930s)...", flush=True)
    cache_file = (raw_cache / "chartrespostcards_raw.json") if raw_cache else None
    if cache_file and cache_file.exists():
        print(f"  Using cached {cache_file.name} ({cache_file.stat().st_size / (1024*1024):.2f} MB)", flush=True)
        rows = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        q = urllib.parse.urlencode({
            "where": "1=1",
            "outFields": "objectid",
            "outSR": "4326",
            "resultRecordCount": "2000",
            "f": "json",
        })
        req = urllib.request.Request(f"{CHARTRES_LAYER}/query?{q}", headers={"User-Agent": APP_USER_AGENT})
        with urllib.request.urlopen(req, timeout=45) as resp:
            feats = json.loads(resp.read().decode("utf-8", errors="replace")).get("features") or []
        coords_by_oid = {}
        for f in feats:
            g = f.get("geometry") or {}
            oid = (f.get("attributes") or {}).get("objectid")
            if oid is None or g.get("x") is None or g.get("y") is None:
                continue
            coords_by_oid[int(oid)] = (float(g["y"]), float(g["x"]))
        oids = sorted(coords_by_oid.keys())
        rows = []
        for i in range(0, len(oids), 60):
            batch = oids[i : i + 60]
            aq = urllib.parse.urlencode({"objectIds": ",".join(str(x) for x in batch), "f": "json"})
            areq = urllib.request.Request(f"{CHARTRES_LAYER}/queryAttachments?{aq}", headers={"User-Agent": APP_USER_AGENT})
            with urllib.request.urlopen(areq, timeout=45) as resp:
                att_data = json.loads(resp.read().decode("utf-8", errors="replace"))
            for grp in att_data.get("attachmentGroups") or []:
                oid = int(grp["parentObjectId"])
                lat, lng = coords_by_oid[oid]
                for info in grp.get("attachmentInfos") or []:
                    ctype = str(info.get("contentType") or "").lower()
                    if not ctype.startswith("image/"):
                        continue
                    rows.append({
                        "oid": oid,
                        "aid": int(info["id"]),
                        "nm": str(info.get("name") or "").strip(),
                        "sz": int(info.get("size") or 0),
                        "lat": lat,
                        "lng": lng,
                    })
        print(f"    [CHR] fetched {len(coords_by_oid):,} points and {len(rows):,} image attachments", flush=True)
        if cache_file:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")

    buckets = defaultdict(list)
    seen = set()
    for r in rows:
        oid, aid = int(r["oid"]), int(r["aid"])
        pid = f"chr_{oid}_{aid}"
        if pid in seen:
            continue
        nm = r["nm"]
        if not nm or _CHARTRES_MODERN_RE.search(nm):
            continue
        if int(r.get("sz") or 0) < 15000:
            continue
        lat, lng = float(r["lat"]), float(r["lng"])
        if not (48.35 <= lat <= 48.55 and 1.35 <= lng <= 1.65):
            continue
        lat_r, lng_r = round(lat, 5), round(lng, 5)
        title_s = clean_str(_chartres_clean_title(nm), max_len=145)
        notes = clean_str("Chartres, Eure-et-Loir, France · Belle Époque Vintage Postcard · Chartres Métropole Archives", max_len=180)
        img_key = f"{oid}|{aid}"
        seen.add(pid)
        buckets[(lat_r, lng_r)].append([pid, title_s, "c. 1900–1930", None, notes, 1200, 770, img_key, "chr", None])

    url_rules = {
        "chr": {
            "thumb": f"{CHARTRES_LAYER}/{{v0}}/attachments/{{v1}}?w=600",
            "preview": f"{CHARTRES_LAYER}/{{v0}}/attachments/{{v1}}?w=1200",
            "full": f"{CHARTRES_LAYER}/{{v0}}/attachments/{{v1}}",
            "page": "https://www.chartres.fr/",
        }
    }

    locations = pack_locations(buckets)
    count = sum(len(loc[2]) for loc in locations)
    payload = {
        "slug": "chartrespostcards",
        "title": "Chartres Métropole — Vintage Postcards of Chartres (1900s–1930s)",
        "shortTitle": "Chartres France Vintage Postcards (1900s–1930s)",
        "badge": "CHR",
        "city": "Chartres, Eure-et-Loir, France — Cathedral Quarter, Eure River, Boulevards & Historic Faubourgs",
        "sourceUrl": CHARTRES_LAYER,
        "publisher": "Chartres Métropole — Ville de Chartres (SIG Agglomération)",
        "rights": (
            "Geolocated early 20th-century Belle Époque postcards of Chartres streets, boulevards, bridges, and "
            "the Cathedral quarter, published openly by Chartres Métropole."
        ),
        "center": [48.447, 1.489],
        "zoom": 14,
        "generatedAt": now_iso(),
        "totalCatalogPhotos": count,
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
    "dimu": build_dimu,
    "europeana": build_europeana,
    "slvcua": build_slvcua,
    "ecan": build_ecan,
    "ourtownstories": build_ourtownstories,
    "saintmaur": build_saintmaur,
    "albertkahn": build_albertkahn,
    "portadelaide": build_portadelaide,
    "archivalidaho": build_archivalidaho,
    "digitalcommonwealth": build_digitalcommonwealth,
    "ajapaik": build_ajapaik,
    "kypbristol": build_kypbristol,
    "layersoflondon": build_layersoflondon,
    "stockholmskallan": build_stockholmskallan,
    "habshaer": build_habshaer,
    "loccommons": build_loccommons,
    "germanarchives": build_germanarchives,
    "kypwest": build_kypwest,
    "hautsdeseine": build_hautsdeseine,
    "fondspochard": build_fondspochard,
    "floridaaerials": build_floridaaerials,
    "retrolens": build_retrolens,
    "natlibnz": build_natlibnz,
    "geographhistoric": build_geographhistoric,
    "montrealaerials": build_montrealaerials,
    "romaniapostcards": build_romaniapostcards,
    "gaaerials": build_gaaerials,
    "rcenetherlands": build_rcenetherlands,
    "cuboulder": build_cuboulder,
    "veriamacedonia": build_veriamacedonia,
    "naraarchives": build_naraarchives,
    "seattlearchives": build_seattlearchives,
    "nliireland": build_nliireland,
    "danmarkluftfoto": build_danmarkluftfoto,
    "akonpostcards": build_akonpostcards,
    "helsinkimuseum": build_helsinkimuseum,
    "athensmuseum": build_athensmuseum,
    "swedenheritage": build_swedenheritage,
    "saaerials": build_saaerials,
    "ontarioair": build_ontarioair,
    "quabbin": build_quabbin,
    "kyotopostcards": build_kyotopostcards,
    "dijonpostcards": build_dijonpostcards,
    "tasmaniaaerials": build_tasmaniaaerials,
    "francemh": build_francemh,
    "aomoriarchive": build_aomoriarchive,
    "huntsvilleal": build_huntsvilleal,
    "slqqueensland": build_slqqueensland,
    "maineaerials": build_maineaerials,
    "tichnorpostcards": build_tichnorpostcards,
    "basqueaerials": build_basqueaerials,
    "brucksohn": build_brucksohn,
    "tekniskamuseet": build_tekniskamuseet,
    "ndaerials": build_ndaerials,
    "delawareaerials": build_delawareaerials,
    "canterburyflood": build_canterburyflood,
    "fairfaxaerials": build_fairfaxaerials,
    "wishoreline": build_wishoreline,
    "fergussonindia": build_fergussonindia,
    "montanaaerials": build_montanaaerials,
    "southlandnz": build_southlandnz,
    "guilfordaerials": build_guilfordaerials,
    "wisconsin1930s": build_wisconsin1930s,
    "laccanada": build_laccanada,
    "hawaiiaerials": build_hawaiiaerials,
    "nationaalarchief": build_nationaalarchief,
    "loudounaerials": build_loudounaerials,
    "arkansasaerials": build_arkansasaerials,
    "alaskaahap": build_alaskaahap,
    "connecticutaerials": build_connecticutaerials,
    "oregonaerials": build_oregonaerials,
    "dakotamnaerials": build_dakotamnaerials,
    "floridamemory": build_floridamemory,
    "anmmaustralia": build_anmmaustralia,
    "bulgariaarchives": build_bulgariaarchives,
    "quedenfeldt": build_quedenfeldt,
    "umbriaaerials": build_umbriaaerials,
    "oaklandmiaerials": build_oaklandmiaerials,
    "annearundelaerials": build_annearundelaerials,
    "montgomerymdaerials": build_montgomerymdaerials,
    "pinellasaerials": build_pinellasaerials,
    "henricoaerials": build_henricoaerials,
    "oregonprdaerials": build_oregonprdaerials,
    "browncountywi": build_browncountywi,
    "swfwmdaerials": build_swfwmdaerials,
    "santaclara1995": build_santaclara1995,
    "nlwwales": build_nlwwales,
    "fondstrutat": build_fondstrutat,
    "kansasaerials": build_kansasaerials,
    "idahoaerials": build_idahoaerials,
    "montana1990s": build_montana1990s,
    "mississaugaaerials": build_mississaugaaerials,
    "washingtonaerials": build_washingtonaerials,
    "uvaalbemarle": build_uvaalbemarle,
    "carvermnaerials": build_carvermnaerials,
    "slnsw": build_slnsw,
    "willcountyil": build_willcountyil,
    "raleighnc": build_raleighnc,
    "orleansarchives": build_orleansarchives,
    "stlouismn1939": build_stlouismn1939,
    "lavalquebec": build_lavalquebec,
    "trondheimarchives": build_trondheimarchives,
    "catalunyadigital": build_catalunyadigital,
    "uknationalarchives": build_uknationalarchives,
    "hastingsontario": build_hastingsontario,
    "nasjonalbibno": build_nasjonalbibno,
    "linzamrhein": build_linzamrhein,
    "banqquebec": build_banqquebec,
    "alkmaararchief": build_alkmaararchief,
    "uwlibraries": build_uwlibraries,
    "maineolibrary": build_maineolibrary,
    "baltimoreaerials": build_baltimoreaerials,
    "austinaerials": build_austinaerials,
    "buncombeaerials": build_buncombeaerials,
    "yukonaerials": build_yukonaerials,
    "sonomaaerials": build_sonomaaerials,
    "whaifinder": build_whaifinder,
    "miamidadeaerials": build_miamidadeaerials,
    "isgsillinois": build_isgsillinois,
    "thurstonaerials": build_thurstonaerials,
    "elpasoaerials": build_elpasoaerials,
    "rockcountywi": build_rockcountywi,
    "deserontoarchives": build_deserontoarchives,
    "bramptonaerials": build_bramptonaerials,
    "landesarchivbw": build_landesarchivbw,
    "texastsla": build_texastsla,
    "niagaraaerials": build_niagaraaerials,
    "paolomonti": build_paolomonti,
    "victoriabc": build_victoriabc,
    "cornelllibrary": build_cornelllibrary,
    "bopnzaerials": build_bopnzaerials,
    "ontariony": build_ontariony,
    "leonflaerials": build_leonflaerials,
    "nconemapaerials": build_nconemapaerials,
    "iowaaerials": build_iowaaerials,
    "walloniaaerials": build_walloniaaerials,
    "montgomeryhp": build_montgomeryhp,
    "greenvillesc": build_greenvillesc,
    "lincolnne": build_lincolnne,
    "brazostx": build_brazostx,
    "jeffersonla": build_jeffersonla,
    "qhrqueensland": build_qhrqueensland,
    "chartrespostcards": build_chartrespostcards,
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
