# 88mphtardis – Historical Photo Map

A static Google Maps explorer uniting **456,631 geolocated historical photographs across ~144,500 locations on 5 continents**, plus 116 Past-in-Present Google Street View alignments:

- **OldPhilly (Philadelphia City Archives / PhillyHistory.org)** ([oldphilly.org](https://oldphilly.org/)) — 128,812 Philadelphia photos
- **sMapshot (swisstopo, ETH Library, ZBZ, Zurich/Bern/Fribourg Archives & European Partners)** ([smapshot.heig-vd.ch](https://smapshot.heig-vd.ch/)) — 108,686 Swiss, Alpine & European 3D-georeferenced photos
- **OldNYC (New York Public Library Milstein Collection)** ([oldnyc.org](https://www.oldnyc.org/)) — 49,101 New York City photos
- **OpenSFHistory (Western Neighborhoods Project)** ([opensfhistory.org](https://www.opensfhistory.org/)) — 47,880 San Francisco photos
- **OldAMS (Stadsarchief Amsterdam)** ([archief.amsterdam/beeldbank](https://archief.amsterdam/beeldbank/)) — 38,568 Amsterdam photos
- **OldTO (City of Toronto Archives)** ([oldto.org](https://www.oldto.org/)) — 33,212 Toronto photos
- **Yesterdays.today** ([yesterdays.today](https://yesterdays.today/)) — 17,797 photos (Richmond & Charlottesville VA, Inland Empire CA, and partners)
- **OldSF (San Francisco Public Library)** ([oldsf.org](https://www.oldsf.org/)) — 13,162 San Francisco photos
- **OldPerth (State Library of Western Australia & Curtin HIVE)** ([oldperth.org.au](https://www.oldperth.org.au/)) — 8,948 Perth & Western Australia photos
- **imagineRio (Rice University & Instituto Moreira Salles)** ([imaginerio.org](https://www.imaginerio.org/)) — 4,549 Rio de Janeiro historical views
- **K-samsök / Swedish National Museums of World Culture** ([kringla.nu](https://www.kringla.nu/)) — 1,788 Sweden, China/Asia & worldwide expedition photos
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
- **External open-data archives** (`data/archives/*.json` — 10 global open-data archives):
  ```sh
  python3 scripts/fetch_archives.py
  ```