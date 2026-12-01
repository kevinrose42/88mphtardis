# 88mphtardis – Historical Photo Map

A static website that shows geotagged historical photographs across **San Francisco** ([OpenSFHistory / Western Neighborhoods Project](https://www.opensfhistory.org/) — 47,880 mapped photos), **Menlo Park**, and **Santa Cruz Public Libraries** (4,128 mapped photos) — **52,008 geolocated photos across 9,060 unique locations** — on a Google Map with Past-in-Present Street View alignments.

Click a cluster to zoom in, or click any pin to see the photo, archival metadata, attribution, and Prev/Next navigation for co-located photos. Click a photo to open it full size.

## Setup

1. Get a Google Maps JavaScript API key
   (https://console.cloud.google.com/google/maps-apis/credentials). Enable the
   **Maps JavaScript API**, and restrict the key to your site's domain.
2. Put the key in [`config.js`](config.js).
3. Serve the folder with any static host (GitHub Pages works). To run it locally:

   ```sh
   python3 -m http.server 8000   # then open http://localhost:8000
   ```

## Refreshing the photo data

- **Google Photos albums** (`data/photos.json`):
  ```sh
  pip install exifread
  python3 scripts/fetch_album.py
  ```
- **OpenSFHistory** (`data/opensfhistory.json` — incrementally reuses cached metadata):
  ```sh
  python3 scripts/fetch_opensfhistory.py --format json
  ```