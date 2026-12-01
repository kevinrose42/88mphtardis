# 88mphtardis – Historical Photo Map

A static Google Maps explorer uniting **203,848 geolocated historical photographs across ~56,700 locations** from open historical archives around the world, plus 116 Past-in-Present Google Street View alignments:

- **OpenSFHistory (Western Neighborhoods Project)** ([opensfhistory.org](https://www.opensfhistory.org/)) — 47,880 San Francisco photos
- **OldSF (San Francisco Public Library)** ([oldsf.org](https://www.oldsf.org/)) — 13,162 San Francisco photos
- **OldNYC (New York Public Library Milstein Collection)** ([oldnyc.org](https://www.oldnyc.org/)) — 49,101 New York City photos
- **OldTO (City of Toronto Archives)** ([oldto.org](https://www.oldto.org/)) — 33,212 Toronto photos
- **OldAMS (Stadsarchief Amsterdam)** ([archief.amsterdam/beeldbank](https://archief.amsterdam/beeldbank/)) — 38,568 Amsterdam photos
- **Yesterdays.today** ([yesterdays.today](https://yesterdays.today/)) — 17,797 photos (Richmond & Charlottesville VA, Inland Empire CA, and partners)
- **Menlo Park & Santa Cruz Public Libraries** — 4,128 geolocated photos, postcards & snapshots

Use the archive dropdown in the header to filter and fly to any city, click any cluster to zoom in, or click any pin to view archival metadata, attribution, Prev/Next navigation, and full-size scans.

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
- **External open-data archives** (`data/archives/*.json` — OldSF, OldNYC, OldTO, OldAMS, Yesterdays):
  ```sh
  python3 scripts/fetch_archives.py
  ```