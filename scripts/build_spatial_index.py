#!/usr/bin/env python3
"""
Build spatial shards, enriched manifest.json, and pre-aggregated overview.json
for lazy/on-demand archive loading on GitHub Pages.

- Archives whose monolithic JSON exceeds SHARD_THRESHOLD_BYTES (8 MB) are
  spatially partitioned using recursive 2D KD-tree median bisection into
  compact geographic shards (<= TARGET_SHARD_BYTES, ~3.5 MB each) under
  `data/archives/shards/<slug>_<k>.json`.
- Monolithic JSON files for sharded archives are replaced by their shards so
  total repository size does not increase and every file stays well below 10 MB.
- Generates `data/archives/overview.json` containing compact pre-aggregated
  spatial summary cells (with per-era counts & exact bounding boxes) for every
  loadable unit (single-file archive or spatial shard) so zoomed-out map views
  render all 2.19M+ photos instantaneously with < 1 MB initial transfer.
- Enriches `data/archives/manifest.json` with exact `bbox`, `minYear`, `maxYear`,
  `eraCounts`, and `shards` metadata for every archive.

Python 3.12 standard library only (compatible with GitHub Actions workflows).
"""

import argparse
import gzip
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SHARD_THRESHOLD_BYTES = 8 * 1024 * 1024  # Split archives >= 8 MB
TARGET_SHARD_BYTES = 3_500_000           # Target <= ~3.5 MB per spatial shard
MIN_SHARD_LOCATIONS = 80                 # Avoid over-fragmenting tiny point sets
OVERVIEW_CELL_DEG = 0.75                 # 0.75-degree spatial summary grid

ERA_KEYS = ("1800s", "1900s", "1920s", "1940s", "1960s", "1980s", "unknown")


def era_index(year: Any) -> int:
    if year is None:
        return 6
    try:
        y = int(year)
    except (TypeError, ValueError):
        return 6
    if y <= 0:
        return 6
    if y < 1900:
        return 0
    if y < 1920:
        return 1
    if y < 1940:
        return 2
    if y < 1960:
        return 3
    if y < 1980:
        return 4
    return 5


def compute_locations_stats(locations: list) -> dict:
    min_lat = 90.0
    max_lat = -90.0
    min_lng = 180.0
    max_lng = -180.0
    min_year = None
    max_year = None
    era_counts = [0, 0, 0, 0, 0, 0, 0]
    photo_count = 0
    loc_count = 0

    for loc in locations:
        lat, lng, items = loc[0], loc[1], loc[2]
        if not items:
            continue
        loc_count += 1
        if lat < min_lat:
            min_lat = lat
        if lat > max_lat:
            max_lat = lat
        if lng < min_lng:
            min_lng = lng
        if lng > max_lng:
            max_lng = lng
        for row in items:
            photo_count += 1
            y = row[3] if len(row) > 3 else None
            eidx = era_index(y)
            era_counts[eidx] += 1
            if y is not None:
                try:
                    yi = int(y)
                    if yi > 0:
                        if min_year is None or yi < min_year:
                            min_year = yi
                        if max_year is None or yi > max_year:
                            max_year = yi
                except (TypeError, ValueError):
                    pass

    if loc_count == 0:
        bbox = [0.0, 0.0, 0.0, 0.0]
    else:
        bbox = [round(min_lat, 5), round(min_lng, 5), round(max_lat, 5), round(max_lng, 5)]

    return {
        "bbox": bbox,
        "photoCount": photo_count,
        "locCount": loc_count,
        "minYear": min_year,
        "maxYear": max_year,
        "eraCounts": era_counts,
    }


def estimate_location_bytes(loc: list) -> int:
    # Fast byte-size estimator (matches compact JSON serialization within ~10%)
    return len(json.dumps(loc, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def kd_split_locations(
    loc_records: list[tuple[list, int]],
    target_bytes: int,
    depth: int = 0,
) -> list[list[list]]:
    """Recursively bisect locations along the wider geographic axis until <= target_bytes."""
    total_bytes = sum(b for _, b in loc_records)
    if total_bytes <= target_bytes or len(loc_records) <= MIN_SHARD_LOCATIONS or depth >= 8:
        return [[loc for loc, _ in loc_records]]

    min_lat = min(loc[0] for loc, _ in loc_records)
    max_lat = max(loc[0] for loc, _ in loc_records)
    min_lng = min(loc[1] for loc, _ in loc_records)
    max_lng = max(loc[1] for loc, _ in loc_records)
    mid_lat = 0.5 * (min_lat + max_lat)
    cos_lat = max(math.cos(math.radians(mid_lat)), 0.2)

    lat_span = max_lat - min_lat
    lng_span = (max_lng - min_lng) * cos_lat

    # Choose axis with larger projected geographic span
    axis = 0 if lat_span >= lng_span else 1
    loc_records.sort(key=lambda pair: (pair[0][axis], pair[0][1 - axis]))

    # Find weighted-by-bytes median split index
    half_bytes = total_bytes / 2.0
    acc = 0
    split_idx = len(loc_records) // 2
    for i, (_, b) in enumerate(loc_records):
        acc += b
        if acc >= half_bytes:
            split_idx = max(1, min(len(loc_records) - 1, i + 1))
            break

    left = loc_records[:split_idx]
    right = loc_records[split_idx:]
    if not left or not right:
        return [[loc for loc, _ in loc_records]]

    return kd_split_locations(left, target_bytes, depth + 1) + kd_split_locations(
        right, target_bytes, depth + 1
    )


def build_overview_cells_for_unit(unit_idx: int, locations: list, cell_deg: float) -> list[list]:
    """Aggregate locations into compact spatial summary cells for overview.json."""
    buckets: dict[tuple[int, int], list] = {}
    inv_deg = 1.0 / cell_deg

    for loc in locations:
        lat, lng, items = loc[0], loc[1], loc[2]
        n = len(items)
        if n == 0:
            continue
        gx = math.floor(lng * inv_deg)
        gy = math.floor(lat * inv_deg)
        key = (gy, gx)
        b = buckets.get(key)
        if b is None:
            # [sumLat, sumLng, photoCount, locCount, minLat, minLng, maxLat, maxLng, minY, maxY, e0..e6]
            b = [0.0, 0.0, 0, 0, lat, lng, lat, lng, None, None, 0, 0, 0, 0, 0, 0, 0]
            buckets[key] = b
        b[0] += lat * n
        b[1] += lng * n
        b[2] += n
        b[3] += 1
        if lat < b[4]:
            b[4] = lat
        if lng < b[5]:
            b[5] = lng
        if lat > b[6]:
            b[6] = lat
        if lng > b[7]:
            b[7] = lng
        for row in items:
            y = row[3] if len(row) > 3 else None
            eidx = era_index(y)
            b[10 + eidx] += 1
            if y is not None:
                try:
                    yi = int(y)
                    if yi > 0:
                        if b[8] is None or yi < b[8]:
                            b[8] = yi
                        if b[9] is None or yi > b[9]:
                            b[9] = yi
                except (TypeError, ValueError):
                    pass

    rows = []
    for b in buckets.values():
        n = b[2]
        clat = round(b[0] / n, 3)
        clng = round(b[1] / n, 3)
        rows.append([
            unit_idx,
            clat,
            clng,
            n,
            b[3],
            round(b[4], 3),
            round(b[5], 3),
            round(b[6], 3),
            round(b[7], 3),
            b[8],
            b[9],
            b[10],
            b[11],
            b[12],
            b[13],
            b[14],
            b[15],
            b[16],
        ])
    return rows


def build_spatial_index(
    out_dir: Path,
    shard_threshold: int = SHARD_THRESHOLD_BYTES,
    target_shard_bytes: int = TARGET_SHARD_BYTES,
    cell_deg: float = OVERVIEW_CELL_DEG,
) -> dict:
    manifest_path = out_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"manifest.json not found in {out_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    archives = manifest.get("archives", [])
    shards_dir = out_dir / "shards"
    shards_dir.mkdir(parents=True, exist_ok=True)

    overview_units: list[str] = []
    overview_unit_slugs: list[str] = []
    overview_cells: list[list] = []

    updated_archives: list[dict] = []
    sharded_archive_count = 0
    total_shard_files = 0
    max_file_bytes = 0

    for entry in archives:
        slug = entry["slug"]
        mono_path = out_dir / f"{slug}.json"
        existing_shards = sorted(shards_dir.glob(f"{slug}_*.json"))

        # Determine whether to shard from monolithic file, read existing shards, or keep single file
        if mono_path.exists():
            mono_size = mono_path.stat().st_size
            raw_arc = json.loads(mono_path.read_text(encoding="utf-8"))
            locations = raw_arc.get("locations", [])

            if mono_size >= shard_threshold and len(locations) > MIN_SHARD_LOCATIONS * 2:
                # Split into spatial shards & replace monolithic file
                # Remove any stale shard files for this slug first
                for old_s in existing_shards:
                    old_s.unlink()

                meta_header = {k: v for k, v in raw_arc.items() if k != "locations"}
                loc_records = [(loc, estimate_location_bytes(loc)) for loc in locations]
                shard_groups = kd_split_locations(loc_records, target_shard_bytes)

                shard_entries = []
                total_photos = 0
                total_locs = 0
                total_bytes = 0
                all_min_lat, all_min_lng = 90.0, 180.0
                all_max_lat, all_max_lng = -90.0, -180.0
                all_min_year, all_max_year = None, None
                all_eras = [0, 0, 0, 0, 0, 0, 0]

                shard_count = len(shard_groups)
                for k, s_locs in enumerate(shard_groups):
                    shard_id = f"{slug}_{k}"
                    s_stats = compute_locations_stats(s_locs)
                    shard_obj = dict(meta_header)
                    shard_obj["shardId"] = shard_id
                    shard_obj["shardIndex"] = k
                    shard_obj["shardCount"] = shard_count
                    shard_obj["bbox"] = s_stats["bbox"]
                    shard_obj["geolocatedCount"] = s_stats["photoCount"]
                    shard_obj["uniqueLocationCount"] = s_stats["locCount"]
                    shard_obj["locations"] = s_locs

                    shard_file = shards_dir / f"{shard_id}.json"
                    payload = json.dumps(shard_obj, separators=(",", ":"), ensure_ascii=False)
                    shard_file.write_text(payload, encoding="utf-8")
                    s_bytes = shard_file.stat().st_size
                    if s_bytes > max_file_bytes:
                        max_file_bytes = s_bytes

                    rel_file = f"data/archives/shards/{shard_id}.json"
                    shard_entries.append({
                        "id": shard_id,
                        "file": rel_file,
                        "bbox": s_stats["bbox"],
                        "count": s_stats["photoCount"],
                        "locs": s_stats["locCount"],
                        "sizeBytes": s_bytes,
                        "minYear": s_stats["minYear"],
                        "maxYear": s_stats["maxYear"],
                        "eraCounts": s_stats["eraCounts"],
                    })

                    unit_idx = len(overview_units)
                    overview_units.append(shard_id)
                    overview_unit_slugs.append(slug)
                    overview_cells.extend(build_overview_cells_for_unit(unit_idx, s_locs, cell_deg))

                    total_photos += s_stats["photoCount"]
                    total_locs += s_stats["locCount"]
                    total_bytes += s_bytes
                    sb = s_stats["bbox"]
                    if sb[0] < all_min_lat:
                        all_min_lat = sb[0]
                    if sb[1] < all_min_lng:
                        all_min_lng = sb[1]
                    if sb[2] > all_max_lat:
                        all_max_lat = sb[2]
                    if sb[3] > all_max_lng:
                        all_max_lng = sb[3]
                    if s_stats["minYear"] is not None:
                        if all_min_year is None or s_stats["minYear"] < all_min_year:
                            all_min_year = s_stats["minYear"]
                    if s_stats["maxYear"] is not None:
                        if all_max_year is None or s_stats["maxYear"] > all_max_year:
                            all_max_year = s_stats["maxYear"]
                    for ei in range(7):
                        all_eras[ei] += s_stats["eraCounts"][ei]

                # Verify exact conservation before removing monolithic file
                orig_stats = compute_locations_stats(locations)
                if total_photos != orig_stats["photoCount"] or total_locs != orig_stats["locCount"]:
                    raise RuntimeError(
                        f"Shard conservation mismatch for {slug}: "
                        f"photos {total_photos}!={orig_stats['photoCount']}, "
                        f"locs {total_locs}!={orig_stats['locCount']}"
                    )

                mono_path.unlink()
                sharded_archive_count += 1
                total_shard_files += shard_count

                new_entry = dict(entry)
                new_entry["sharded"] = True
                new_entry["file"] = None
                new_entry["geolocatedCount"] = total_photos
                new_entry["uniqueLocationCount"] = total_locs
                new_entry["sizeBytes"] = total_bytes
                new_entry["bbox"] = [
                    round(all_min_lat, 5),
                    round(all_min_lng, 5),
                    round(all_max_lat, 5),
                    round(all_max_lng, 5),
                ]
                new_entry["minYear"] = all_min_year
                new_entry["maxYear"] = all_max_year
                new_entry["eraCounts"] = all_eras
                new_entry["shards"] = shard_entries
                updated_archives.append(new_entry)
            else:
                # Single-file archive (clean up any legacy shards if archive shrank)
                for old_s in existing_shards:
                    old_s.unlink()

                if mono_size > max_file_bytes:
                    max_file_bytes = mono_size
                stats = compute_locations_stats(locations)
                unit_idx = len(overview_units)
                overview_units.append(slug)
                overview_unit_slugs.append(slug)
                overview_cells.extend(build_overview_cells_for_unit(unit_idx, locations, cell_deg))

                new_entry = dict(entry)
                new_entry["sharded"] = False
                new_entry["file"] = f"data/archives/{slug}.json"
                new_entry["geolocatedCount"] = stats["photoCount"]
                new_entry["uniqueLocationCount"] = stats["locCount"]
                new_entry["sizeBytes"] = mono_size
                new_entry["bbox"] = stats["bbox"]
                new_entry["minYear"] = stats["minYear"]
                new_entry["maxYear"] = stats["maxYear"]
                new_entry["eraCounts"] = stats["eraCounts"]
                new_entry.pop("shards", None)
                updated_archives.append(new_entry)
        elif existing_shards:
            # Already sharded from a previous run; index existing shard files
            # Sort numerically by shard suffix
            existing_shards.sort(key=lambda p: int(p.stem.rsplit("_", 1)[-1]))
            shard_entries = []
            total_photos = 0
            total_locs = 0
            total_bytes = 0
            all_min_lat, all_min_lng = 90.0, 180.0
            all_max_lat, all_max_lng = -90.0, -180.0
            all_min_year, all_max_year = None, None
            all_eras = [0, 0, 0, 0, 0, 0, 0]

            for shard_file in existing_shards:
                shard_id = shard_file.stem
                s_bytes = shard_file.stat().st_size
                if s_bytes > max_file_bytes:
                    max_file_bytes = s_bytes
                s_obj = json.loads(shard_file.read_text(encoding="utf-8"))
                s_locs = s_obj.get("locations", [])
                s_stats = compute_locations_stats(s_locs)
                rel_file = f"data/archives/shards/{shard_id}.json"
                shard_entries.append({
                    "id": shard_id,
                    "file": rel_file,
                    "bbox": s_stats["bbox"],
                    "count": s_stats["photoCount"],
                    "locs": s_stats["locCount"],
                    "sizeBytes": s_bytes,
                    "minYear": s_stats["minYear"],
                    "maxYear": s_stats["maxYear"],
                    "eraCounts": s_stats["eraCounts"],
                })

                unit_idx = len(overview_units)
                overview_units.append(shard_id)
                overview_unit_slugs.append(slug)
                overview_cells.extend(build_overview_cells_for_unit(unit_idx, s_locs, cell_deg))

                total_photos += s_stats["photoCount"]
                total_locs += s_stats["locCount"]
                total_bytes += s_bytes
                sb = s_stats["bbox"]
                if sb[0] < all_min_lat:
                    all_min_lat = sb[0]
                if sb[1] < all_min_lng:
                    all_min_lng = sb[1]
                if sb[2] > all_max_lat:
                    all_max_lat = sb[2]
                if sb[3] > all_max_lng:
                    all_max_lng = sb[3]
                if s_stats["minYear"] is not None:
                    if all_min_year is None or s_stats["minYear"] < all_min_year:
                        all_min_year = s_stats["minYear"]
                if s_stats["maxYear"] is not None:
                    if all_max_year is None or s_stats["maxYear"] > all_max_year:
                        all_max_year = s_stats["maxYear"]
                for ei in range(7):
                    all_eras[ei] += s_stats["eraCounts"][ei]

            sharded_archive_count += 1
            total_shard_files += len(existing_shards)

            new_entry = dict(entry)
            new_entry["sharded"] = True
            new_entry["file"] = None
            new_entry["geolocatedCount"] = total_photos
            new_entry["uniqueLocationCount"] = total_locs
            new_entry["sizeBytes"] = total_bytes
            new_entry["bbox"] = [
                round(all_min_lat, 5),
                round(all_min_lng, 5),
                round(all_max_lat, 5),
                round(all_max_lng, 5),
            ]
            new_entry["minYear"] = all_min_year
            new_entry["maxYear"] = all_max_year
            new_entry["eraCounts"] = all_eras
            new_entry["shards"] = shard_entries
            updated_archives.append(new_entry)
        else:
            raise FileNotFoundError(f"Missing archive data for {slug}: neither {mono_path} nor shards found")

    # Write compact overview.json
    overview = {
        "v": 2,
        "cellDeg": cell_deg,
        "units": overview_units,
        "unitSlug": overview_unit_slugs,
        "cells": overview_cells,
    }
    overview_path = out_dir / "overview.json"
    overview_str = json.dumps(overview, separators=(",", ":"), ensure_ascii=False)
    overview_path.write_text(overview_str, encoding="utf-8")
    overview_bytes = overview_path.stat().st_size
    overview_gz_bytes = len(gzip.compress(overview_str.encode("utf-8"), compresslevel=9))

    # Write enriched manifest.json
    new_manifest = {
        "indexVersion": 2,
        "generatedAt": manifest.get("generatedAt") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overviewFile": "data/archives/overview.json",
        "totalGeolocated": sum(a["geolocatedCount"] for a in updated_archives),
        "totalLocations": sum(a["uniqueLocationCount"] for a in updated_archives),
        "totalCatalog": sum(int(a.get("totalCatalogPhotos") or a["geolocatedCount"]) for a in updated_archives),
        "unitCount": len(overview_units),
        "archives": updated_archives,
    }
    manifest_str = json.dumps(new_manifest, separators=(",", ":"), ensure_ascii=False)
    manifest_path.write_text(manifest_str + "\n", encoding="utf-8")
    manifest_bytes = manifest_path.stat().st_size

    summary = {
        "archives": len(updated_archives),
        "shardedArchives": sharded_archive_count,
        "shardFiles": total_shard_files,
        "totalUnits": len(overview_units),
        "overviewCells": len(overview_cells),
        "totalGeolocated": new_manifest["totalGeolocated"],
        "totalLocations": new_manifest["totalLocations"],
        "maxFileBytes": max_file_bytes,
        "manifestBytes": manifest_bytes,
        "overviewBytes": overview_bytes,
        "overviewGzBytes": overview_gz_bytes,
    }
    print(
        f"Spatial index built in {out_dir}:\n"
        f"  Archives: {summary['archives']} ({summary['shardedArchives']} sharded into {summary['shardFiles']} shards, "
        f"{summary['totalUnits']} total loadable units)\n"
        f"  Photos:   {summary['totalGeolocated']:,} across {summary['totalLocations']:,} locations\n"
        f"  Max file: {summary['maxFileBytes'] / (1024 * 1024):.2f} MB\n"
        f"  manifest.json: {summary['manifestBytes'] / 1024:.1f} KB\n"
        f"  overview.json: {summary['overviewBytes'] / 1024:.1f} KB raw ({summary['overviewGzBytes'] / 1024:.1f} KB gzipped), "
        f"{summary['overviewCells']:,} cells"
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description="Build spatial shards and overview cluster index")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "archives",
        help="Archives directory (default: ../data/archives)",
    )
    parser.add_argument(
        "--shard-threshold-mb",
        type=float,
        default=8.0,
        help="Shard archives >= this size in MB (default: 8.0)",
    )
    parser.add_argument(
        "--target-shard-mb",
        type=float,
        default=3.5,
        help="Target max shard size in MB (default: 3.5)",
    )
    parser.add_argument(
        "--cell-deg",
        type=float,
        default=OVERVIEW_CELL_DEG,
        help="Overview spatial summary cell size in degrees (default: 0.75)",
    )
    args = parser.parse_args()
    build_spatial_index(
        args.out_dir,
        shard_threshold=int(args.shard_threshold_mb * 1024 * 1024),
        target_shard_bytes=int(args.target_shard_mb * 1024 * 1024),
        cell_deg=args.cell_deg,
    )


if __name__ == "__main__":
    main()
