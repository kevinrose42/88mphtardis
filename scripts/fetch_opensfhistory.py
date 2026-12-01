#!/usr/bin/env python3
"""
Fetches all geolocated historical photographs from OpenSFHistory
(https://www.opensfhistory.org/, Western Neighborhoods Project).

How it works:
  1. Downloads https://www.opensfhistory.org/maps/cpclocs.js (1 request) to get
     every mapped coordinate and image filename (~47,880 geolocated photos across
     ~7,894 unique locations).
  2. Reuses cached metadata from the existing output file when available so weekly
     syncs only query newly added photos (pass --full to refresh all metadata).
  3. Batch-queries https://www.opensfhistory.org/include/maps_thumbs.php in polite
     chunks of 150 IDs to retrieve titles, dates, descriptions, and aspect ratios.
  4. Writes a compact location-grouped dataset (~6-8 MB) to either:
       - data/opensfhistory.js   (window.OPENSFHISTORY_DATA = ...; for timemachine)
       - data/opensfhistory.json (pure JSON for 88mphtardis)

Usage:
  python3 scripts/fetch_opensfhistory.py [--format js|json|both] [--full] [--from-cache FILE]
"""

import argparse
import datetime
import html as html_lib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CPCLOCS_URL = "https://www.opensfhistory.org/maps/cpclocs.js"
THUMBS_URL = "https://www.opensfhistory.org/include/maps_thumbs.php"
SEARCH_COUNT_URL = (
    "https://www.opensfhistory.org/search/index.php"
    "?q=&_ds=1&bn=0&bs=1&so0=contains&so1=contains"
)

USER_AGENT = "Mozilla/5.0"

BATCH_SIZE = 150
REQUEST_DELAY_SEC = 0.08
MAX_RETRIES = 4


def http_request(url: str, data: bytes | None = None, timeout: int = 30):
    headers = {"User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), dict(resp.headers)


def fetch_total_catalog_count() -> int | None:
    try:
        body, _ = http_request(SEARCH_COUNT_URL, timeout=20)
        text = body.decode("utf-8", errors="replace")
        m = re.search(r"(\d[\d,]*)\s+image results", text, re.I)
        if m:
            return int(m.group(1).replace(",", ""))
    except Exception as exc:
        print(f"Warning: could not fetch total catalog count: {exc}", file=sys.stderr)
    return None


def fetch_cpclocs():
    print(f"Downloading {CPCLOCS_URL} ...")
    last_err = None
    for attempt in range(MAX_RETRIES):
        try:
            body, headers = http_request(CPCLOCS_URL, timeout=60)
            last_modified = headers.get("Last-Modified") or headers.get("last-modified")
            text = body.decode("utf-8", errors="replace")
            m = re.search(r"var\s+allMarkers\s*=\s*(\[.*\])\s*;?", text, re.S)
            if not m:
                raise RuntimeError("Could not parse var allMarkers from cpclocs.js")
            markers = json.loads(m.group(1))
            print(
                f"  -> Parsed {len(markers)} locations from cpclocs.js "
                f"(Last-Modified: {last_modified})"
            )
            return markers, last_modified
        except Exception as exc:
            last_err = exc
            time.sleep(0.8 * (2**attempt))
    raise RuntimeError(f"Failed to download {CPCLOCS_URL}: {last_err}")


def clean_text(val: str) -> str:
    if not val:
        return ""
    s = html_lib.unescape(val)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def extract_year(text: str) -> int | None:
    if not text:
        return None
    m = re.search(r"\b(18[4-9]\d|19\d{2}|20[0-2]\d)s?\b", text)
    if m:
        yr = int(m.group(1))
        if 1840 <= yr <= 2026:
            return yr
    return None


def split_title_and_date(link_text: str, img_alt: str, description: str, photo_id: str):
    link_clean = clean_text(link_text)
    alt_clean = clean_text(img_alt)

    title = alt_clean
    date_label = ""

    if alt_clean and link_clean.startswith(alt_clean):
        remainder = link_clean[len(alt_clean) :].strip()
        if remainder.startswith(","):
            date_label = remainder[1:].strip()
        elif remainder:
            date_label = remainder
    elif link_clean:
        if "," in link_clean:
            head, tail = link_clean.rsplit(",", 1)
            tail_s = tail.strip()
            if (
                extract_year(tail_s) is not None
                or re.match(r"^(n\.?d\.?|undated|unknown|circa|c\.?|ca\.?)", tail_s, re.I)
            ):
                title = title or head.strip()
                date_label = tail_s
            else:
                title = title or link_clean
        else:
            title = title or link_clean

    if not title:
        stem = photo_id.rsplit("/", 1)[-1]
        stem = re.sub(r"\.(jpg|jpeg|png|gif)$", "", stem, flags=re.I)
        title = f"OpenSFHistory {stem}"

    # Normalize missing/n.d. date labels
    if not date_label or re.match(r"^n\.?\s*d\.?$", date_label, re.I):
        date_label = ""

    year = extract_year(date_label)
    if year is None:
        year = extract_year(title)
    if year is None and description:
        year = extract_year(description)

    if not date_label:
        date_label = str(year) if year is not None else "Undated"

    return title, date_label, year


THUMB_BLOCK_RE = re.compile(
    r'<p><a\s+href="/Display/([^"]+)"\s+title="(.*?)"\s*target="new">(.*?)</a></p>',
    re.S | re.I,
)
THUMB_IMG_RE = re.compile(
    r'<img\b[^>]*\bsrc="/Image/\d+/([^"]+)"[^>]*\balt="(.*?)"[^>]*\bwidth="([^"]*)"[^>]*\bheight="([^"]*)"',
    re.S | re.I,
)


def parse_thumbs_html(html_text: str) -> dict[str, dict]:
    parsed: dict[str, dict] = {}
    blocks = html_text.split('<div class="thumbnail">')
    for blk in blocks[1:]:
        m_link = THUMB_BLOCK_RE.search(blk)
        m_img = THUMB_IMG_RE.search(blk)
        if not m_link:
            continue
        photo_id = m_link.group(1).strip()
        desc = clean_text(m_link.group(2))
        link_text = m_link.group(3)
        img_alt = m_img.group(2) if m_img else ""
        try:
            w = int(m_img.group(3)) if (m_img and m_img.group(3).isdigit()) else 400
        except Exception:
            w = 400
        try:
            h = int(m_img.group(4)) if (m_img and m_img.group(4).isdigit()) else 300
        except Exception:
            h = 300
        if w <= 0:
            w = 400
        if h <= 0:
            h = 300

        title, year_label, year = split_title_and_date(link_text, img_alt, desc, photo_id)
        parsed[photo_id] = {
            "title": title,
            "yearLabel": year_label,
            "year": year,
            "notes": desc,
            "w": w,
            "h": h,
        }
    return parsed


def fetch_thumbs_batch(id_list: list[str]) -> dict[str, dict]:
    """Fetch metadata for a list of photo IDs with automatic split-on-error."""
    if not id_list:
        return {}
    payload = urllib.parse.urlencode({"l": ":".join(id_list) + ":"}).encode("utf-8")
    last_err = None
    for attempt in range(MAX_RETRIES):
        try:
            body, _ = http_request(THUMBS_URL, data=payload, timeout=35)
            html_text = body.decode("utf-8", errors="replace")
            return parse_thumbs_html(html_text)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            # On HTTP 5xx (like Cloudflare 520), split batch if > 10 items
            if isinstance(exc, urllib.error.HTTPError) and exc.code >= 500 and len(id_list) > 10:
                mid = len(id_list) // 2
                time.sleep(0.4)
                left = fetch_thumbs_batch(id_list[:mid])
                time.sleep(0.2)
                right = fetch_thumbs_batch(id_list[mid:])
                left.update(right)
                return left
            wait = 0.6 * (2**attempt)
            print(
                f"  Retry {attempt + 1}/{MAX_RETRIES} for batch of {len(id_list)} "
                f"after {exc} (sleeping {wait:.1f}s)...",
                file=sys.stderr,
            )
            time.sleep(wait)

    # Final fallback: split in half if possible
    if len(id_list) > 1:
        mid = len(id_list) // 2
        left = fetch_thumbs_batch(id_list[:mid])
        right = fetch_thumbs_batch(id_list[mid:])
        left.update(right)
        return left

    print(f"  Warning: failed to fetch metadata for {id_list[0]}: {last_err}", file=sys.stderr)
    return {}


def load_existing_cache(paths: list[Path]) -> tuple[dict[str, dict], str | None]:
    """Load previously fetched metadata tuples from json or js cache file."""
    for path in paths:
        if not path.exists():
            continue
        try:
            raw = path.read_text(encoding="utf-8")
            if path.suffix == ".js":
                m = re.search(r"window\.OPENSFHISTORY_DATA\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
                if not m:
                    continue
                data = json.loads(m.group(1))
            else:
                data = json.loads(raw)
            cache: dict[str, dict] = {}
            for loc in data.get("locations", []):
                items = loc[2] if len(loc) > 2 else []
                for it in items:
                    if not it or len(it) < 7:
                        continue
                    pid = it[0]
                    cache[pid] = {
                        "title": it[1],
                        "yearLabel": it[2],
                        "year": it[3],
                        "notes": it[4],
                        "w": it[5],
                        "h": it[6],
                    }
            print(f"Loaded {len(cache)} cached metadata records from {path}")
            return cache, data.get("cpclocsLastModified")
        except Exception as exc:
            print(f"Warning: could not read cache {path}: {exc}", file=sys.stderr)
    return {}, None


def build_opensfhistory_dataset(
    out_dir: Path,
    fmt: str = "js",
    full_refresh: bool = False,
    cache_path: Path | None = None,
):
    cache_candidates = []
    if cache_path:
        cache_candidates.append(cache_path)
    cache_candidates.extend([out_dir / "opensfhistory.json", out_dir / "opensfhistory.js"])

    existing_meta: dict[str, dict] = {}
    if not full_refresh:
        existing_meta, _ = load_existing_cache(cache_candidates)

    markers, last_modified = fetch_cpclocs()
    total_catalog = fetch_total_catalog_count()

    # Collect valid locations and deduplicated photo IDs
    coord_buckets: dict[tuple[float, float], list[str]] = {}
    seen_ids: set[str] = set()
    ordered_ids: list[str] = []

    for loc in markers:
        try:
            lat = round(float(loc["lat"]), 6)
            lng = round(float(loc["lng"]), 6)
        except Exception:
            continue
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0) or (lat == 0.0 and lng == 0.0):
            continue
        for c in loc.get("content", []):
            pid = str(c.get("url") or "").strip()
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)
            ordered_ids.append(pid)
            coord_buckets.setdefault((lat, lng), []).append(pid)

    print(f"Unique valid geolocated photos: {len(ordered_ids)} across {len(coord_buckets)} locations")

    missing_ids = [pid for pid in ordered_ids if pid not in existing_meta]
    print(
        f"Metadata status: {len(ordered_ids) - len(missing_ids)} cached, "
        f"{len(missing_ids)} to fetch from maps_thumbs.php"
    )

    t_start = time.time()
    fetched_count = 0
    total_batches = (len(missing_ids) + BATCH_SIZE - 1) // BATCH_SIZE
    for batch_idx, start in enumerate(range(0, len(missing_ids), BATCH_SIZE), start=1):
        chunk = missing_ids[start : start + BATCH_SIZE]
        res = fetch_thumbs_batch(chunk)
        existing_meta.update(res)
        fetched_count += len(res)
        if batch_idx % 20 == 0 or batch_idx == total_batches:
            elapsed = time.time() - t_start
            rate = (start + len(chunk)) / max(elapsed, 0.1)
            print(
                f"  Batch {batch_idx}/{total_batches} "
                f"({start + len(chunk)}/{len(missing_ids)} requested, "
                f"{fetched_count} parsed, {elapsed:.1f}s elapsed, {rate:.0f} items/s)",
                flush=True,
            )
        if batch_idx < total_batches:
            time.sleep(REQUEST_DELAY_SEC)

    # Assemble compact location-grouped output
    locations_out = []
    fallback_count = 0
    for (lat, lng), pids in sorted(
        coord_buckets.items(), key=lambda kv: (-len(kv[1]), kv[0][0], kv[0][1])
    ):
        items_out = []
        for pid in pids:
            meta = existing_meta.get(pid)
            if not meta:
                fallback_count += 1
                stem = re.sub(r"\.(jpg|jpeg|png|gif)$", "", pid.rsplit("/", 1)[-1], flags=re.I)
                meta = {
                    "title": f"OpenSFHistory {stem}",
                    "yearLabel": "Undated",
                    "year": None,
                    "notes": "",
                    "w": 400,
                    "h": 300,
                }
            items_out.append(
                [
                    pid,
                    meta["title"],
                    meta["yearLabel"],
                    meta["year"],
                    meta["notes"],
                    meta["w"],
                    meta["h"],
                ]
            )
        # Sort photos within each location chronologically, then by ID
        items_out.sort(key=lambda row: (row[3] if row[3] is not None else 9999, row[0]))
        locations_out.append([lat, lng, items_out])

    geolocated_count = sum(len(loc[2]) for loc in locations_out)
    if geolocated_count == 0:
        raise RuntimeError("Fetched 0 geolocated OpenSFHistory photos; aborting write.")

    payload = {
        "source": "OpenSFHistory",
        "sourceTitle": "OpenSFHistory — Western Neighborhoods Project",
        "sourceShortTitle": "OpenSFHistory",
        "sourceUrl": "https://www.opensfhistory.org/",
        "publisher": "Western Neighborhoods Project",
        "rights": (
            "Courtesy of a Private Collector / Western Neighborhoods Project. "
            "Watermarked web copies via OpenSFHistory.org. Responsibility for "
            "observance of copyright protections rests exclusively with the user."
        ),
        "generatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cpclocsLastModified": last_modified,
        "totalCatalogPhotos": total_catalog or geolocated_count,
        "geolocatedCount": geolocated_count,
        "uniqueLocationCount": len(locations_out),
        "fields": ["id", "title", "yearLabel", "year", "notes", "w", "h"],
        "locations": locations_out,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)

    if fmt in ("json", "both"):
        json_path = out_dir / "opensfhistory.json"
        json_path.write_text(serialized + "\n", encoding="utf-8")
        print(
            f"Wrote {json_path} ({json_path.stat().st_size / (1024 * 1024):.2f} MB) — "
            f"{geolocated_count} photos across {len(locations_out)} locations "
            f"({fallback_count} metadata fallbacks)"
        )

    if fmt in ("js", "both"):
        js_path = out_dir / "opensfhistory.js"
        js_path.write_text(f"window.OPENSFHISTORY_DATA = {serialized};\n", encoding="utf-8")
        print(
            f"Wrote {js_path} ({js_path.stat().st_size / (1024 * 1024):.2f} MB) — "
            f"{geolocated_count} photos across {len(locations_out)} locations "
            f"({fallback_count} metadata fallbacks)"
        )


def main():
    parser = argparse.ArgumentParser(description="Fetch geolocated OpenSFHistory dataset")
    parser.add_argument(
        "--format",
        choices=["js", "json", "both"],
        default="js",
        help="Output format (default: js)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data",
        help="Output directory (default: ../data)",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Re-fetch metadata for all photos instead of using cached metadata",
    )
    parser.add_argument(
        "--from-cache",
        type=Path,
        default=None,
        help="Optional path to an existing opensfhistory.json/.js cache file",
    )
    args = parser.parse_args()
    build_opensfhistory_dataset(
        out_dir=args.out_dir,
        fmt=args.format,
        full_refresh=args.full,
        cache_path=args.from_cache,
    )


if __name__ == "__main__":
    main()
