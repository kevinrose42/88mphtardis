# 88mphtardis – Historical Photo Map

A static Google Maps explorer uniting **868,002 geolocated historical photographs across 324,246 locations on all 6 inhabited continents**, plus 116 Past-in-Present Google Street View alignments:

- **OldPhilly (Philadelphia City Archives / PhillyHistory.org)** ([oldphilly.org](https://oldphilly.org/)) — 128,812 Philadelphia photos
- **PastVu (World Historical Cities)** ([pastvu.com](https://pastvu.com/)) — 125,029 photos across 27 iconic world cities (London, Paris, Berlin, Prague, Rome, Vienna, Venice, Madrid, Barcelona, Dublin, Edinburgh, Athens, Istanbul, Jerusalem, Cairo, Chicago, Los Angeles, Boston, Seattle, Montreal, Mexico City, Buenos Aires, Tokyo, Kyoto, Hong Kong, Sydney & Melbourne)
- **sMapshot (swisstopo, ETH Library, ZBZ, Zurich/Bern/Fribourg Archives & European Partners)** ([smapshot.heig-vd.ch](https://smapshot.heig-vd.ch/)) — 108,686 Swiss, Alpine & European 3D-georeferenced photos
- **Photogrammar (Library of Congress FSA-OWI 1935–1944)** ([photogrammar.org](https://photogrammar.org/)) — 83,608 captioned Public Domain US photographs nationwide (Dorothea Lange, Walker Evans, Gordon Parks, Russell Lee, Jack Delano & peers)
- **Archives de la Planète (Musée Albert-Kahn)** ([opendata.hauts-de-seine.fr](https://opendata.hauts-de-seine.fr/explore/dataset/archives-de-la-planete/information/)) — 53,194 open-licensed (CC0 / CC-BY 4.0) 1909–1937 color Autochromes & archival photographs across 50+ countries worldwide
- **OldNYC (New York Public Library Milstein Collection)** ([oldnyc.org](https://www.oldnyc.org/)) — 49,101 New York City photos
- **OpenSFHistory (Western Neighborhoods Project)** ([opensfhistory.org](https://opensfhistory.org/)) — 47,880 San Francisco photos
- **Fortepan (Budapest & Hungary CC-BY-SA Photo Map)** ([fortepan.hu/en/map](https://fortepan.hu/en/map/)) — 45,748 Budapest & Hungary photographs (1900–1990)
- **DigitaltMuseum (Norway Historical Photos)** ([digitaltmuseum.no](https://digitaltmuseum.no/)) — 39,764 open-access Norwegian historical photographs (Oslo, Bergen, Trondheim & across Norway)
- **OldAMS (Stadsarchief Amsterdam)** ([archief.amsterdam/beeldbank](https://archief.amsterdam/beeldbank/)) — 38,568 Amsterdam photos
- **OldTO (City of Toronto Archives)** ([oldto.org](https://www.oldto.org/)) — 33,212 Toronto photos
- **Europeana (Open European Historical Photography)** ([europeana.eu](https://www.europeana.eu/)) — 28,486 open-reusability dated historical photographs across Italy (BEIC Paolo Monti), Greece (ELIA), Germany (Allied Museum & museum-digital), Croatia (MUO Zagreb), Netherlands (Nationaal Archief), Finland, Spain, Austria & Europeana 1914–1918 WWI
- **State Library Victoria — Melbourne & Victoria Streetscapes (1970s CUA)** ([lab.slv.vic.gov.au](https://lab.slv.vic.gov.au/articles/geolocating-photos-cua)) — 18,601 geolocated 1970s Melbourne & Victoria streetscape photographs
- **Yesterdays.today** ([yesterdays.today](https://yesterdays.today/)) — 17,797 photos (Richmond & Charlottesville VA, Inland Empire CA, and partners)
- **OldSF (San Francisco Public Library)** ([oldsf.org](https://www.oldsf.org/)) — 13,162 San Francisco photos
- **OldPerth (State Library of Western Australia & Curtin HIVE)** ([oldperth.org.au](https://www.oldperth.org.au/)) — 8,948 Perth & Western Australia photos
- **Curatescape Historic Cities Network** ([curatescape.org](https://curatescape.org/)) — 8,204 historic landmarks across 15 city & regional preservation sites (Washington D.C., Cleveland, New Orleans, Baltimore, Spokane, Saint Paul, Kentucky, Nebraska, Intermountain West, Arlington, East Texas, Raleigh, Phoenix/Salt River, Tampa & Munich)
- **imagineRio (Rice University & Instituto Moreira Salles)** ([imaginerio.org](https://www.imaginerio.org/)) — 4,549 Rio de Janeiro historical views
- **Port Adelaide Enfield Local History Photo Collection** ([data.sa.gov.au](https://data.sa.gov.au/data/dataset/historical-photos-of-the-city-of-port-adelaide-enfield)) — 2,889 CC-BY 4.0 historical photographs of Port Adelaide & Enfield, South Australia
- **Canterbury Maps — New Zealand Historic Oblique Archive (1926–2004)** ([canterburymaps.govt.nz](https://canterburymaps.govt.nz/)) — 2,245 CC-BY 3.0 NZ oblique aerial photographs of Christchurch, Banks Peninsula, Canterbury Plains & Southern Alps
- **K-samsök / Swedish National Museums of World Culture** ([kringla.nu](https://www.kringla.nu/)) — 1,788 Sweden, China/Asia & worldwide expedition photos
- **Our Town Stories (Edinburgh City Libraries)** ([ourtownstories.co.uk](https://www.ourtownstories.co.uk/)) — 1,367 historical photographs & Then & Now views of Edinburgh, Scotland
- **University of Idaho Library — Archival Idaho Photographs** ([lib.uidaho.edu](https://www.lib.uidaho.edu/digital/archivalidaho/)) — 1,166 Public Domain Mark 1.0 historical photographs (1870s–1990s) of Idaho & U.S. Forest Service regions
- **Archives Municipales de Saint-Maur-des-Fossés** ([Opendatasoft](https://data.opendatasoft.com/explore/dataset/photos-archives-municipales-regule@saint-maur/information/)) — 1,070 Greater Paris vintage postcards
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
- **External open-data archives** (`data/archives/*.json` — 23 global open-data archives):
  ```sh
  python3 scripts/fetch_archives.py
  ```