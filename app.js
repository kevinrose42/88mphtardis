(async function () {
  const DATA_BASE = (window.HISTORIC_PHOTO_DATA_BASE || "https://kevinrose42.github.io/historic-photo-data/").replace(
    /\/?$/,
    "/"
  );
  const dataUrl = (path) =>
    /^https?:\/\//i.test(path) ? path : `${DATA_BASE}${String(path).replace(/^\/+/, "")}`;

  const [data, sfData, alignmentsData] = await Promise.all([
    fetch(dataUrl("data/photos.json")).then((r) => r.json()),
    fetch(dataUrl("data/opensfhistory.json"))
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null),
    window.STREETVIEW_ALIGNMENTS
      ? Promise.resolve(window.STREETVIEW_ALIGNMENTS)
      : fetch(dataUrl("data/alignments.json"))
          .then((r) => (r.ok ? r.json() : null))
          .catch(() => null),
  ]);

  const SF_BASE_URL = "https://www.opensfhistory.org";
  const SF_RIGHTS =
    (sfData && sfData.rights) ||
    "Courtesy of a Private Collector / Western Neighborhoods Project. Watermarked web copies via OpenSFHistory.org. Responsibility for observance of copyright protections rests exclusively with the user.";

  const externalArchiveMeta = new Map();
  const loadedArchiveSlugs = new Set();

  const COLLECTION_META = {
    all: { label: "All Archives", center: { lat: 22.0, lng: 5.0 }, zoom: 2 },
    pastvu: { label: "PastVu — 27 World Historical Cities", center: { lat: 48.8566, lng: 2.3522 }, zoom: 5 },
    opensfhistory: { label: "OpenSFHistory — San Francisco", center: { lat: 37.768, lng: -122.435 }, zoom: 12 },
    oldsf: { label: "OldSF — SF Public Library", center: { lat: 37.768, lng: -122.435 }, zoom: 12 },
    "menlo-park": { label: "Menlo Park Historical Archive", center: { lat: 37.4529, lng: -122.1842 }, zoom: 14 },
    "santa-cruz": { label: "Santa Cruz Public Libraries", center: { lat: 37.015, lng: -122.055 }, zoom: 11 },
    oldphilly: { label: "OldPhilly — Philadelphia City Archives", center: { lat: 39.9526, lng: -75.1652 }, zoom: 12 },
    floridaaerials: { label: "Florida Historic Aerials — UFDC / GeoPlan (1937–1985)", center: { lat: 27.95, lng: -82.45 }, zoom: 7 },
    photogrammar: { label: "Photogrammar — US FSA/OWI (1935–1944)", center: { lat: 39.5, lng: -98.35 }, zoom: 4 },
    oldnyc: { label: "OldNYC — New York Public Library", center: { lat: 40.7306, lng: -73.9866 }, zoom: 12 },
    oldto: { label: "OldTO — City of Toronto Archives", center: { lat: 43.6532, lng: -79.3832 }, zoom: 12 },
    digitalcommonwealth: { label: "Digital Commonwealth — Boston & Massachusetts", center: { lat: 42.3555, lng: -71.0655 }, zoom: 11 },
    yesterdays: { label: "Yesterdays — VA & Inland Empire", center: { lat: 37.5407, lng: -77.4360 }, zoom: 12 },
    habshaer: { label: "HABS / HAER / HALS — Historic America Survey", center: { lat: 39.5, lng: -98.35 }, zoom: 4 },
    montrealaerials: { label: "Ville de Montréal — Historical Aerials (1930–2004)", center: { lat: 45.5088, lng: -73.5878 }, zoom: 11 },
    cuboulder: { label: "CU Boulder — Colorado Historic Air Photos (1936–1950s)", center: { lat: 39.15, lng: -104.8 }, zoom: 7 },
    naraarchives: { label: "U.S. National Archives (NARA) & EPA DOCUMERICA", center: { lat: 39.5, lng: -98.35 }, zoom: 4 },
    seattlearchives: { label: "Seattle Municipal Archives — Historic Seattle (1900–2004)", center: { lat: 47.6062, lng: -122.3321 }, zoom: 12 },
    loccommons: { label: "Library of Congress — World Views, Photochroms & Color", center: { lat: 38.0, lng: 12.0 }, zoom: 3 },
    germanarchives: { label: "Bundesarchiv & Deutsche Fotothek — Germany", center: { lat: 51.5, lng: 11.8 }, zoom: 6 },
    curatescape: { label: "Curatescape — 15 Historic Cities", center: { lat: 38.9072, lng: -77.0369 }, zoom: 5 },
    smapshot: { label: "sMapshot — Switzerland & Central Europe", center: { lat: 46.8182, lng: 8.2275 }, zoom: 8 },
    danmarkluftfoto: { label: "Royal Danish Library — Danmark set fra luften (1890–1945)", center: { lat: 56.15, lng: 10.6 }, zoom: 7 },
    fortepan: { label: "Fortepan — Budapest & Hungary", center: { lat: 47.4979, lng: 19.0402 }, zoom: 12 },
    oldams: { label: "OldAMS — Stadsarchief Amsterdam", center: { lat: 52.3676, lng: 4.9041 }, zoom: 13 },
    dimu: { label: "DigitaltMuseum — Norway Historical Photos", center: { lat: 60.8, lng: 9.8 }, zoom: 6 },
    akonpostcards: { label: "Austrian National Library — AKON Historic Postcards (1827–1925)", center: { lat: 47.55, lng: 14.5 }, zoom: 6 },
    ajapaik: { label: "Ajapaik — Estonia, Finland & Baltics", center: { lat: 59.437, lng: 24.7536 }, zoom: 6 },
    europeana: { label: "Europeana — Open European Heritage", center: { lat: 47.2, lng: 14.5 }, zoom: 5 },
    rcenetherlands: { label: "Netherlands Heritage — RCE Monuments Archive (1860–2004)", center: { lat: 52.15, lng: 5.29 }, zoom: 8 },
    geographhistoric: { label: "Geograph Britain & Ireland — Vintage Street Archive (1900–1989)", center: { lat: 54.4, lng: -2.8 }, zoom: 6 },
    kypbristol: { label: "Know Your Place — Bristol Historic Archives", center: { lat: 51.4545, lng: -2.5879 }, zoom: 13 },
    kypwest: { label: "Know Your Place — West of England Historic Archives", center: { lat: 51.3811, lng: -2.359 }, zoom: 9 },
    hautsdeseine: { label: "Hauts-de-Seine — Greater Paris Vintage Postcards", center: { lat: 48.842, lng: 2.248 }, zoom: 12 },
    layersoflondon: { label: "Layers of London — Greater London Archive", center: { lat: 51.5099, lng: -0.1181 }, zoom: 12 },
    stockholmskallan: { label: "Stockholmskällan — Stockholm City Museum", center: { lat: 59.3293, lng: 18.0686 }, zoom: 12 },
    helsinkimuseum: { label: "Helsinki City Museum — Historic Helsinki (1860s–2004)", center: { lat: 60.1699, lng: 24.9384 }, zoom: 12 },
    romaniapostcards: { label: "Romania National Heritage — Vintage Postcards (INP)", center: { lat: 45.94, lng: 24.97 }, zoom: 7 },
    veriamacedonia: { label: "Veria Public Library — Northern Greece & Macedonia", center: { lat: 40.45, lng: 21.85 }, zoom: 8 },
    athensmuseum: { label: "Athens City Museum — Historic Athens & Attica (1958–1970)", center: { lat: 37.9838, lng: 23.7275 }, zoom: 12 },
    swedenheritage: { label: "Swedish National Heritage Board — Riksantikvarieämbetet (1860–2004)", center: { lat: 59.8, lng: 15.6 }, zoom: 5 },
    ourtownstories: { label: "Our Town Stories — Edinburgh City Libraries", center: { lat: 55.9533, lng: -3.1883 }, zoom: 13 },
    nliireland: { label: "National Library of Ireland — Historic Ireland (1860–1985)", center: { lat: 53.35, lng: -7.8 }, zoom: 7 },
    saintmaur: { label: "Saint-Maur-des-Fossés — Greater Paris Postcards", center: { lat: 48.7995, lng: 2.4935 }, zoom: 13 },
    fondspochard: { label: "Fonds Pochard — Stereoscopic Glass Plates (France)", center: { lat: 47.2, lng: 2.2 }, zoom: 6 },
    albertkahn: { label: "Archives de la Planète — Musée Albert-Kahn", center: { lat: 36.0, lng: 18.0 }, zoom: 3 },
    portadelaide: { label: "Port Adelaide Enfield — South Australia", center: { lat: -34.8436, lng: 138.5066 }, zoom: 13 },
    archivalidaho: { label: "Archival Idaho — University of Idaho Library", center: { lat: 45.4, lng: -114.8 }, zoom: 6 },
    imaginerio: { label: "imagineRio — Rio de Janeiro", center: { lat: -22.9122, lng: -43.1800 }, zoom: 13 },
    smvk: { label: "K-samsök — World Culture Museums (Sweden & Asia)", center: { lat: 39.92, lng: 116.39 }, zoom: 4 },
    gaaerials: { label: "Geoscience Australia — Historical Aerials (1928–1945)", center: { lat: -26.5, lng: 134.5 }, zoom: 4 },
    retrolens: { label: "Retrolens New Zealand — LINZ Historic Aerials (1936–1949)", center: { lat: -41.3, lng: 173.2 }, zoom: 6 },
    natlibnz: { label: "National Library of New Zealand — Alexander Turnbull Library", center: { lat: -41.2, lng: 174.0 }, zoom: 6 },
    slvcua: { label: "State Library Victoria — Melbourne & Victoria", center: { lat: -37.8136, lng: 144.9631 }, zoom: 12 },
    oldperth: { label: "OldPerth — State Library of Western Australia", center: { lat: -31.9523, lng: 115.8613 }, zoom: 13 },
    ecan: { label: "Canterbury Maps — New Zealand Oblique Archive", center: { lat: -43.5321, lng: 172.6362 }, zoom: 9 },
    saaerials: { label: "South Australia Historical Aerial Photography (1948–1969)", center: { lat: -34.6, lng: 138.6 }, zoom: 6 },
    ontarioair: { label: "Western University Libraries — Southern Ontario Air Photos (1922–1974)", center: { lat: 42.9849, lng: -81.2453 }, zoom: 11 },
    quabbin: { label: "Quabbin Reservoir & Ware River Drowned Towns (1927–1950)", center: { lat: 42.39, lng: -72.25 }, zoom: 10 },
    kyotopostcards: { label: "Kyoto University — Vintage Postcards of Japan (1900s–1930s)", center: { lat: 36.2, lng: 137.8 }, zoom: 5 },
    dijonpostcards: { label: "Archives Municipales de Dijon — Burgundy Postcards (1900–1940s)", center: { lat: 47.322, lng: 5.0415 }, zoom: 13 },
    tasmaniaaerials: { label: "Land Tasmania — Historical Aerial Photography (1940–1979)", center: { lat: -42.05, lng: 146.6 }, zoom: 7 },
    francemh: { label: "France Ministère de la Culture — Monuments Historiques (1851–1914)", center: { lat: 46.7, lng: 2.4 }, zoom: 6 },
    aomoriarchive: { label: "Aomori Prefectural History Digital Archive — Northern Japan", center: { lat: 40.82, lng: 140.74 }, zoom: 9 },
    huntsvilleal: { label: "City of Huntsville — Historic Huntsville & Urban Renewal (1860s–2004)", center: { lat: 34.7304, lng: -86.5861 }, zoom: 13 },
    slqqueensland: { label: "State Library of Queensland — Historic Queensland & Brisbane (1860s–2004)", center: { lat: -24.5, lng: 149.0 }, zoom: 5 },
    maineaerials: { label: "Maine Geological Survey — Historic Aerial Photography (1938–1979)", center: { lat: 45.25, lng: -69.15 }, zoom: 7 },
    tichnorpostcards: { label: "Boston Public Library — Tichnor Brothers Postcards (1930–1945)", center: { lat: 39.5, lng: -96.0 }, zoom: 4 },
    basqueaerials: { label: "Basque Country (geoEuskadi) — Fototeca Digital Aerials (1942–2004)", center: { lat: 43.05, lng: -2.62 }, zoom: 9 },
    brucksohn: { label: "Brück & Sohn Kunstverlag — Central Europe Postcards (1897–1989)", center: { lat: 51.1, lng: 13.45 }, zoom: 7 },
    tekniskamuseet: { label: "Tekniska museet — Swedish Science & Industry Archive (1870s–2004)", center: { lat: 59.33, lng: 16.5 }, zoom: 5 },
    ndaerials: { label: "North Dakota GIS Hub — USDA Historic Aerials (1957–1962)", center: { lat: 47.55, lng: -100.45 }, zoom: 7 },
    delawareaerials: { label: "Delaware FirstMap — USDA Historic Aerials (1937–1968)", center: { lat: 39.15, lng: -75.48 }, zoom: 9 },
    canterburyflood: { label: "Environment Canterbury — Historic Flood & River Aerials (1940s–2004)", center: { lat: -43.65, lng: 171.9 }, zoom: 8 },
    fairfaxaerials: { label: "Fairfax County GIS — Historic Aerial Photography (1937–2004)", center: { lat: 38.84, lng: -77.27 }, zoom: 10 },
    wishoreline: { label: "Wisconsin Great Lakes Oblique Shoreline Photos (1976 & 1978)", center: { lat: 44.95, lng: -89.2 }, zoom: 7 },
    fergussonindia: { label: "Boston Public Library — Fergusson Indian Architecture (1850s–1880s)", center: { lat: 21.5, lng: 78.5 }, zoom: 5 },
    montanaaerials: { label: "Montana DNRC — Water Resources Survey Aerials (1940s–1960s)", center: { lat: 46.85, lng: -110.35 }, zoom: 6 },
    southlandnz: { label: "Environment Southland — Historic Aerial Photography (1964–2004)", center: { lat: -46.0, lng: 168.1 }, zoom: 8 },
    guilfordaerials: { label: "Guilford County GIS — Historic Aerial Photography (1937–2002)", center: { lat: 36.07, lng: -79.79 }, zoom: 10 },
    wisconsin1930s: { label: "Wisconsin DNR / SCO — 1937–1941 Historic Aerials (WHAIFinder)", center: { lat: 44.5, lng: -89.8 }, zoom: 7 },
    laccanada: { label: "Library and Archives Canada — Historic Documentary Archive (1850–2004)", center: { lat: 48.5, lng: -86.0 }, zoom: 4 },
    hawaiiaerials: { label: "State of Hawaii GIS — Historic Aerial Photography (1950–2000)", center: { lat: 20.65, lng: -157.3 }, zoom: 7 },
    nationaalarchief: { label: "Nationaal Archief (Netherlands) — Historic Documentary Archive (1860s–2004)", center: { lat: 52.15, lng: 5.25 }, zoom: 7 },
    loudounaerials: { label: "Loudoun County, Virginia (LOGIS) — Historic Aerial Photography (1937–2004)", center: { lat: 39.09, lng: -77.64 }, zoom: 10 },
    arkansasaerials: { label: "Arkansas GIS Office — Statewide Historic Aerial Photography (1980–2001)", center: { lat: 34.75, lng: -92.30 }, zoom: 7 },
    alaskaahap: { label: "USDA NRCS — Alaska High Altitude Photography (AHAP, 1977–1986)", center: { lat: 64.2, lng: -150.0 }, zoom: 4 },
    connecticutaerials: { label: "Connecticut ECO / UConn MAGIC — Statewide Historic Aerials (1934–2004)", center: { lat: 41.60, lng: -72.70 }, zoom: 8 },
    oregonaerials: { label: "Oregon Explorer (OSU / Oregon GEO) — Statewide Historic Aerials (1995–2000)", center: { lat: 44.0, lng: -120.55 }, zoom: 6 },
    dakotamnaerials: { label: "Dakota County, Minnesota — Historic Aerial Photography (1927–1974)", center: { lat: 44.71, lng: -93.07 }, zoom: 10 },
    floridamemory: { label: "State Archives of Florida — Florida Photographic Collection (1860–2004)", center: { lat: 28.2, lng: -82.0 }, zoom: 6 },
    anmmaustralia: { label: "Australian National Maritime Museum — Historic Harbour & Maritime Archive (1865–1955)", center: { lat: -33.855, lng: 151.215 }, zoom: 12 },
    bulgariaarchives: { label: "Bulgarian Archives State Agency (BASA) — Historic Balkans Photography (1880–1974)", center: { lat: 42.70, lng: 25.20 }, zoom: 7 },
    quedenfeldt: { label: "ULB Düsseldorf — Erwin Quedenfeldt Historic Rhineland Photography (1909–1915)", center: { lat: 51.25, lng: 6.75 }, zoom: 8 },
    umbriaaerials: { label: "Regione Umbria — Historic Italian Orthophoto Archive (1954–2000)", center: { lat: 42.98, lng: 12.45 }, zoom: 9 },
    oaklandmiaerials: { label: "Oakland County GIS — Detroit North Metro Historic Aerials (1940–2002)", center: { lat: 42.66, lng: -83.38 }, zoom: 10 },
    annearundelaerials: { label: "Anne Arundel County GIS — Annapolis & Chesapeake Bay Historic Aerials (1952–2002)", center: { lat: 38.98, lng: -76.56 }, zoom: 10 },
    montgomerymdaerials: { label: "Montgomery County GIS — Bethesda, Rockville & DC Suburbs Historic Aerials (1951–2004)", center: { lat: 39.12, lng: -77.20 }, zoom: 10 },
    pinellasaerials: { label: "Pinellas County GIS — St. Petersburg & Clearwater Historic Aerials (1980–2004)", center: { lat: 27.88, lng: -82.73 }, zoom: 10 },
    henricoaerials: { label: "Henrico County GIS — Greater Richmond Historic Aerials (1998–2003)", center: { lat: 37.55, lng: -77.40 }, zoom: 11 },
    oregonprdaerials: { label: "Oregon Parks & Recreation — Columbia Gorge & Coast Historic Aerials (1935–1984)", center: { lat: 45.05, lng: -123.15 }, zoom: 7 },
    browncountywi: { label: "Brown County GIS — Green Bay & Fox Valley Historic Aerials (1948–2000)", center: { lat: 44.48, lng: -88.00 }, zoom: 10 },
    swfwmdaerials: { label: "Southwest Florida Water Mgmt. District — Historic Regional Aerials (1970s–1984)", center: { lat: 28.05, lng: -82.05 }, zoom: 8 },
    santaclara1995: { label: "Santa Clara County GIS — Silicon Valley 1995 Historic Orthophotos", center: { lat: 37.25, lng: -121.85 }, zoom: 10 },
    nlwwales: { label: "National Library of Wales — Historic Wales Photography (1868–2004)", center: { lat: 52.40, lng: -3.75 }, zoom: 7 },
    fondstrutat: { label: "Bibliothèque de Toulouse — Fonds Eugène Trutat Glass Plates (1858–1910)", center: { lat: 43.55, lng: 1.55 }, zoom: 7 },
    kansasaerials: { label: "Kansas GIS (DASC / KGS) — Statewide Historic Aerials (1985–2004)", center: { lat: 38.50, lng: -98.35 }, zoom: 7 },
    idahoaerials: { label: "University of Idaho (INSIDE Idaho) — Statewide Historic Aerials (1938–2004)", center: { lat: 44.50, lng: -114.50 }, zoom: 6 },
    montana1990s: { label: "Montana State Library — 1990s Statewide Orthophoto Quads (DOQQ)", center: { lat: 46.90, lng: -109.70 }, zoom: 6 },
    raleighnc: { label: "City of Raleigh / Wake County GIS — Research Triangle Historic Aerials (1981–2004)", center: { lat: 35.79, lng: -78.64 }, zoom: 10 },
    mississaugaaerials: { label: "City of Mississauga — Historic Aerial Photography (1954–2003)", center: { lat: 43.59, lng: -79.64 }, zoom: 11 },
    stlouismn1939: { label: "St. Louis County, Minnesota — 1939 Duluth & Iron Range Historic Aerials", center: { lat: 47.55, lng: -92.45 }, zoom: 8 },
    washingtonaerials: { label: "Washington State Geospatial Portal (WaTech) — Historic Aerials (2002–2004)", center: { lat: 47.45, lng: -120.70 }, zoom: 7 },
    carvermnaerials: { label: "Carver County GIS — Twin Cities West Historic Aerials (1937–2002)", center: { lat: 44.82, lng: -93.79 }, zoom: 10 },
    uvaalbemarle: { label: "University of Virginia Library — Charlottesville & Albemarle Aerials (1937–1996)", center: { lat: 38.03, lng: -78.49 }, zoom: 10 },
    willcountyil: { label: "Will County GIS — South Chicagoland Historic Aerials (1975–1995)", center: { lat: 41.45, lng: -87.98 }, zoom: 10 },
    slnsw: { label: "State Library of New South Wales — Historic Sydney & NSW Photography (1845–2004)", center: { lat: -33.86, lng: 151.20 }, zoom: 9 },
    orleansarchives: { label: "Orléans Métropole Archives — WWII Orléans Photography (1940–1944)", center: { lat: 47.902, lng: 1.906 }, zoom: 13 },
    lavalquebec: { label: "Université Laval Library — Historic Québec Architecture & Heritage (1880s–2004)", center: { lat: 46.81, lng: -71.22 }, zoom: 7 },
    trondheimarchives: { label: "Trondheim Municipal Archives — Historic Trondheim Streetscapes (1870s–2004)", center: { lat: 63.4305, lng: 10.3951 }, zoom: 12 },
    catalunyadigital: { label: "Memòria Digital de Catalunya — Historic Catalonia Photography (1870s–2004)", center: { lat: 41.65, lng: 1.85 }, zoom: 8 },
    uknationalarchives: { label: "The National Archives (UK) — Africa, Caribbean & Commonwealth (CO 1069)", center: { lat: 4.0, lng: 20.0 }, zoom: 3 },
    hastingsontario: { label: "Community Archives of Belleville & Hastings County — Historic Ontario (1870s–2004)", center: { lat: 44.22, lng: -77.40 }, zoom: 9 },
    nasjonalbibno: { label: "National Library of Norway (Nasjonalbiblioteket) — Historic Norway (1870s–1990s)", center: { lat: 61.5, lng: 9.5 }, zoom: 6 },
    linzamrhein: { label: "Stadtarchiv Linz am Rhein — Historic Middle Rhine Photography (1880s–2004)", center: { lat: 50.566, lng: 7.281 }, zoom: 12 },
    banqquebec: { label: "Bibliothèque et Archives nationales du Québec (BAnQ) — Historic Québec (1860s–2004)", center: { lat: 45.51, lng: -73.56 }, zoom: 8 },
    alkmaararchief: { label: "Regionaal Archief Alkmaar — Historic North Holland Photography (1870s–2004)", center: { lat: 52.632, lng: 4.748 }, zoom: 11 },
    uwlibraries: { label: "University of Washington Libraries — Historic Pacific Northwest (1870s–2004)", center: { lat: 47.61, lng: -122.33 }, zoom: 8 },
    maineolibrary: { label: "Maine GeoLibrary — Coastal & Regional Historic Orthophotos (1982–2004)", center: { lat: 44.25, lng: -69.65 }, zoom: 7 },
    baltimoreaerials: { label: "Baltimore County GIS — Historic Aerial Photography (1938–2001)", center: { lat: 39.42, lng: -76.62 }, zoom: 10 },
    austinaerials: { label: "City of Austin GIS — Historic Aerial Photography (1940–2003)", center: { lat: 30.28, lng: -97.74 }, zoom: 10 },
    buncombeaerials: { label: "Buncombe County GIS — Asheville & Blue Ridge Historic Aerials (1982–1998)", center: { lat: 35.60, lng: -82.55 }, zoom: 10 },
    yukonaerials: { label: "Government of Yukon Geomatics — Historic Sub-Arctic Aerials (1987–2004)", center: { lat: 61.5, lng: -135.5 }, zoom: 6 },
    sonomaaerials: { label: "Sonoma County GIS — Wine Country & Coast Historic Aerials (1993 & 2004)", center: { lat: 38.48, lng: -122.82 }, zoom: 10 },
    whaifinder: { label: "UW-Madison Robinson Map Library — Wisconsin Historic Aerials (1947–2001)", center: { lat: 44.55, lng: -89.85 }, zoom: 7 },
    miamidadeaerials: { label: "Miami-Dade County GIS — Miami, Beaches & Everglades Historic Aerials (1999–2003)", center: { lat: 25.76, lng: -80.25 }, zoom: 10 },
    isgsillinois: { label: "Illinois State Geological Survey (ISGS) — Chicago & Illinois Historic Aerials (1938–2004)", center: { lat: 40.85, lng: -88.95 }, zoom: 7 },
    thurstonaerials: { label: "Thurston County GIS — Olympia & South Puget Sound Historic Aerials (1996–2003)", center: { lat: 46.97, lng: -122.86 }, zoom: 10 },
    elpasoaerials: { label: "City of El Paso GIS — Borderland & Franklin Mountains Historic Aerials (1956–2003)", center: { lat: 31.80, lng: -106.42 }, zoom: 10 },
    rockcountywi: { label: "Rock County GIS — Janesville & Beloit Historic Aerials (1950–1996)", center: { lat: 42.67, lng: -89.04 }, zoom: 10 },
    deserontoarchives: { label: "Deseronto Archives — Historic Bay of Quinte, WWI Aviation & Ontario (1875–2001)", center: { lat: 44.20, lng: -77.05 }, zoom: 11 },
    bramptonaerials: { label: "City of Brampton GIS — Greater Toronto Area Historic Aerials (1994 & 2002)", center: { lat: 43.72, lng: -79.76 }, zoom: 11 },
    landesarchivbw: { label: "Landesarchiv Baden-Württemberg — Historic Southwest Germany Archive (1910–2003)", center: { lat: 48.78, lng: 9.18 }, zoom: 7 },
    texastsla: { label: "Texas State Library & Archives Commission (TSLAC) — Historic Texas (1905–1975)", center: { lat: 30.35, lng: -97.70 }, zoom: 6 },
    niagaraaerials: { label: "Niagara Region GIS — Niagara Falls & Peninsula Historic Aerials (2000)", center: { lat: 43.08, lng: -79.22 }, zoom: 10 },
    paolomonti: { label: "BEIC Fondo Paolo Monti — Historic Italy Architecture & Street Views (1950–1982)", center: { lat: 44.65, lng: 10.95 }, zoom: 6 },
    victoriabc: { label: "City of Victoria Archives — Property Assessment Photos (1959–1974)", center: { lat: 48.426, lng: -123.362 }, zoom: 13 },
    cornelllibrary: { label: "Cornell University Library — Historic World Architecture & Views (1850–1960)", center: { lat: 46.5, lng: 5.0 }, zoom: 3 },
    bopnzaerials: { label: "Bay of Plenty Regional Council — Historic Aerials (1959–1995, New Zealand)", center: { lat: -37.90, lng: 176.45 }, zoom: 9 },
    ontariony: { label: "Ontario County NY (OnCOR) — Finger Lakes Historic Aerials (1954–1990)", center: { lat: 42.85, lng: -77.26 }, zoom: 10 },
    leonflaerials: { label: "Tallahassee–Leon County GIS — Florida Capital Historic Aerials (1937–2001)", center: { lat: 30.455, lng: -84.275 }, zoom: 10 },
    nconemapaerials: { label: "NC OneMap — North Carolina Statewide Historic Orthophotos (1995–2004)", center: { lat: 35.55, lng: -79.35 }, zoom: 7 },
    iowaaerials: { label: "Iowa State University GIS — Statewide Historic Orthophotos (1930–2004)", center: { lat: 42.02, lng: -93.50 }, zoom: 7 },
    walloniaaerials: { label: "Géoportail de la Wallonie (SPW) — Belgium Historic Orthophotos (1971–2000)", center: { lat: 50.32, lng: 4.90 }, zoom: 8 },
    montgomeryhp: { label: "Montgomery Planning — Historic Preservation 35mm Slide Archive (1961–2003)", center: { lat: 39.11, lng: -77.16 }, zoom: 10 },
    greenvillesc: { label: "Greenville County GIS — Upstate South Carolina Historic Aerials (1989 & 2003)", center: { lat: 34.87, lng: -82.38 }, zoom: 10 },
    lincolnne: { label: "City of Lincoln & Lancaster County GIS — Nebraska Historic Aerials (1941–2002)", center: { lat: 40.81, lng: -96.69 }, zoom: 10 },
    brazostx: { label: "City of Bryan / Brazos County GIS — Texas Historic Aerials (1936–1988)", center: { lat: 30.65, lng: -96.34 }, zoom: 10 },
    jeffersonla: { label: "Jefferson Parish GIS — Pre-Katrina Greater New Orleans Historic Aerials (1995–2003)", center: { lat: 29.88, lng: -90.14 }, zoom: 10 },
    qhrqueensland: { label: "Queensland Heritage Register — Historic Queensland Places (1964–2004)", center: { lat: -23.50, lng: 147.80 }, zoom: 5 },
    chartrespostcards: { label: "Chartres Métropole — Vintage Postcards of Chartres (1900s–1930s)", center: { lat: 48.447, lng: 1.489 }, zoom: 14 },
    rigisri: { label: "Rhode Island GIS (RIGIS) — Statewide Historic Aerials (1939–2004)", center: { lat: 41.68, lng: -71.50 }, zoom: 9 },
    taipeiaerials: { label: "Taipei City Government HistoryGIS — Historic Taipei Orthophotos (1973–2000)", center: { lat: 25.055, lng: 121.545 }, zoom: 12 },
    nashvilletn: { label: "Metro Nashville GIS — Davidson County Historic Aerials (1996–2004)", center: { lat: 36.165, lng: -86.78 }, zoom: 10 },
    capetownaerials: { label: "City of Cape Town — Historic Aerial Photography (1926–2004, South Africa)", center: { lat: -33.96, lng: 18.49 }, zoom: 10 },
    marlboroughnz: { label: "Marlborough District Council — Historic Marlborough Aerials (1938–2004, NZ)", center: { lat: -41.48, lng: 173.88 }, zoom: 9 },
    puertoricoaerials: { label: "USDA NRCS — Puerto Rico & U.S. Virgin Islands Historic Aerials (1963–2004)", center: { lat: 18.22, lng: -66.20 }, zoom: 9 },
    qldstatearchives: { label: "Queensland State Archives — Historic Queensland Photography (1870s–2004)", center: { lat: -23.50, lng: 147.80 }, zoom: 5 },
    naumannpostcards: { label: "Holger Naumann Collection — Pre-WWII Dresden & Saxony Postcards (1898–1944)", center: { lat: 51.052, lng: 13.742 }, zoom: 12 },
    eastridinguk: { label: "East Riding Archives — Historic East Yorkshire Photography (1880s–1990s)", center: { lat: 53.88, lng: -0.45 }, zoom: 10 },
    waterarchives: { label: "CSU Water Archives — Vintage Western U.S. Dams & Rivers Postcards (1900s–1960s)", center: { lat: 42.50, lng: -112.50 }, zoom: 6 },
    ignfrance: { label: "IGN France Géoplateforme — Nationwide Historic Orthophotos (1950–1980)", center: { lat: 46.60, lng: 2.35 }, zoom: 6 },
    spainpnoa: { label: "IGN Spain (PNOA Histórico) — Nationwide Historic Aerials of Spain (1956–2004)", center: { lat: 40.10, lng: -3.70 }, zoom: 6 },
    swisstopo46: { label: "swisstopo — 1946 Historical Aerial Survey of Switzerland (SWISSIMAGE 1946)", center: { lat: 46.82, lng: 8.22 }, zoom: 8 },
    cataloniaicgc: { label: "ICGC Catalonia — Historic Aerial Orthophotos of Catalonia (1945–2004)", center: { lat: 41.55, lng: 2.05 }, zoom: 8 },
    kingcowa: { label: "King County GIS — Seattle & King County Historic Aerials (1936–2002)", center: { lat: 47.56, lng: -122.25 }, zoom: 10 },
    njcoastal20: { label: "New Jersey GIS — 1920 Coastal Historic B&W Aerials", center: { lat: 39.65, lng: -74.28 }, zoom: 9 },
    pasdapa: { label: "PASDA Penn State — Pennsylvania Historic Aerials (1990–2004)", center: { lat: 40.60, lng: -77.60 }, zoom: 7 },
    boulderco: { label: "Boulder County GIS — Boulder & Front Range Historic Aerials (1977–2000)", center: { lat: 40.08, lng: -105.28 }, zoom: 10 },
    hillsb38: { label: "Hillsborough County GIS — 1938 Tampa Bay Historic Aerials", center: { lat: 27.94, lng: -82.36 }, zoom: 10 },
    powerhouseau: { label: "Powerhouse Museum (MAAS) — Historic Sydney & NSW Photography (1870s–1940s)", center: { lat: -33.868, lng: 151.209 }, zoom: 12 },
    warsawaerials: { label: "City of Warsaw GIS — Historic Aerials of Warsaw (1935–2001)", center: { lat: 52.23, lng: 21.01 }, zoom: 12 },
    helsinkiaerials: { label: "City of Helsinki Open Data — Historic Orthophotos of Helsinki (1932–2004)", center: { lat: 60.19, lng: 24.96 }, zoom: 11 },
    berlin1928: { label: "Geoportal Berlin — 1928 Weimar & 1953 Postwar Divided Berlin Aerials", center: { lat: 52.52, lng: 13.40 }, zoom: 11 },
    czechia1950s: { label: "CENIA Czechia — 1950s Nationwide Historical Orthophoto (1952–1954)", center: { lat: 49.80, lng: 15.47 }, zoom: 7 },
    tuscany1954: { label: "Regione Toscana (Geoscopio) — Historic Orthophotos of Tuscany (1954–1996)", center: { lat: 43.55, lng: 11.15 }, zoom: 8 },
    luxembourg67: { label: "Géoportail Luxembourg (ACT) — Nationwide Historic Orthophotos (1967–2004)", center: { lat: 49.75, lng: 6.13 }, zoom: 10 },
    ohiolakeerie: { label: "Ohio DNR Office of Coastal Management — Lake Erie Historic Aerials (1937–1980)", center: { lat: 41.60, lng: -82.05 }, zoom: 9 },
    saopaulo2004: { label: "GeoSampa Prefeitura de São Paulo — 2004 Historic Orthophoto (MDC 2004)", center: { lat: -23.56, lng: -46.64 }, zoom: 11 },
    lombardy1954: { label: "Regione Lombardia (Geoportale) — Historic Orthophotos of Lombardy (1954–2003)", center: { lat: 45.55, lng: 9.65 }, zoom: 9 },
    italypostcards: { label: "Historic Vintage Postcards of Italy (1860s–1970s)", center: { lat: 43.00, lng: 12.20 }, zoom: 6 },
    vorarlbergaerials: { label: "Land Vorarlberg (VoGIS) — Historic Aerials of Vorarlberg, Austria (1930s–2001)", center: { lat: 47.34, lng: 9.78 }, zoom: 10 },
    nrwaerials: { label: "Geobasis NRW — Historic Aerial Orthophotos of North Rhine-Westphalia, Germany (1951–2003)", center: { lat: 51.35, lng: 7.18 }, zoom: 9 },
    emiliaaerials: { label: "Regione Emilia-Romagna — Historic Aerials of Emilia-Romagna (1936–1992)", center: { lat: 44.52, lng: 11.45 }, zoom: 9 },
    ottawaaerials: { label: "City of Ottawa (GeoOttawa) — Historic Aerials of Ottawa, Canada (1928–2002)", center: { lat: 45.415, lng: -75.695 }, zoom: 12 },
    bogotaaerials: { label: "IDECA Catastro Bogotá — Historic Orthophotos of Bogotá, Colombia (1998–2004)", center: { lat: 4.635, lng: -74.095 }, zoom: 12 },
    bavariaaerials: { label: "Bavaria Open Data (LDBV) — Historic Orthophotos of Bavaria, Germany (2003–2004)", center: { lat: 48.28, lng: 11.65 }, zoom: 8 },
    vermontaerials: { label: "Vermont Center for Geographic Information (VCGI) — Statewide Historic B&W Orthophotos (1974–2000)", center: { lat: 44.05, lng: -72.72 }, zoom: 8 },
    nysgisaerials: { label: "New York State ITS GIS — Statewide Historic Orthophotos of New York (1994–2004)", center: { lat: 42.65, lng: -75.60 }, zoom: 7 },
    francepostcards: { label: "Historic Vintage Postcards of France (1880s–1970s)", center: { lat: 46.85, lng: 2.35 }, zoom: 6 },
    belgiumpostcards: { label: "Historic Vintage Postcards of Belgium (1890s–1970s)", center: { lat: 50.65, lng: 4.45 }, zoom: 8 },
    gsijapanaerials: { label: "Geospatial Information Authority of Japan (GSI) — Nationwide Historic Aerials (1945–1990)", center: { lat: 35.68, lng: 137.50 }, zoom: 6 },
    viennaaerials: { label: "City of Vienna (Stadt Wien Open Data) — Historic Aerials of Vienna, Austria (1938–1992)", center: { lat: 48.208, lng: 16.374 }, zoom: 12 },
    sydney1943: { label: "NSW Spatial Services (SIX Maps) — 1943 WWII Historic Aerial Survey of Sydney, Australia", center: { lat: -33.868, lng: 151.209 }, zoom: 12 },
    portugal1995: { label: "Direção-Geral do Território (DGT) — 1995 Nationwide Historic Orthophotos of Portugal", center: { lat: 39.55, lng: -8.35 }, zoom: 7 },
    torontoaerials: { label: "City of Toronto Open Data — Historic Aerials of Toronto, Canada (1931–2003)", center: { lat: 43.662, lng: -79.385 }, zoom: 12 },
    southtyrolaerials: { label: "Autonomous Province of Bolzano – South Tyrol — Historic Alpine Orthophotos (1982–2003)", center: { lat: 46.63, lng: 11.42 }, zoom: 9 },
    minnesotaaerials: { label: "Minnesota Geospatial Information Office (MnGeo) — Statewide Historic Aerials (1938–2004)", center: { lat: 45.25, lng: -93.80 }, zoom: 7 },
    virginia2002: { label: "Virginia Geographic Information Network (VGIN) — 2002 Statewide VBMP Historic Orthophotos", center: { lat: 37.55, lng: -78.10 }, zoom: 7 },
    ukpostcards: { label: "Historic Vintage Postcards of the United Kingdom (1890s–1970s)", center: { lat: 53.40, lng: -2.20 }, zoom: 6 },
    bnfgallica: { label: "Bibliothèque nationale de France (BnF / Gallica) — Historic Photography Archive (1850s–1950s)", center: { lat: 48.856, lng: 2.352 }, zoom: 7 },
    coronaatlas: { label: "CORONA Atlas of the Middle East & Eurasia — Cold War Spy Satellite Imagery (1963–1972)", center: { lat: 34.50, lng: 44.50 }, zoom: 4 },
    cyprusaerials: { label: "Cyprus Department of Lands & Surveys (DLS) — Historic Aerial Orthophotos (1963 & 1993)", center: { lat: 35.02, lng: 33.28 }, zoom: 9 },
    sloveniaaerials: { label: "Surveying and Mapping Authority of Slovenia (GURS) — Historic Aerial Orthophotos (1994–2004)", center: { lat: 46.12, lng: 14.82 }, zoom: 8 },
    taiwancorona: { label: "Academia Sinica Taiwan — 1966 & 1969 CORONA Satellite Imagery Archive", center: { lat: 24.35, lng: 120.95 }, zoom: 8 },
    lazioaerials: { label: "Regione Lazio & Rome — Historic Aerial Orthophotos (1954, 1998–1999 & 2002–2003)", center: { lat: 41.89, lng: 12.50 }, zoom: 9 },
    navarraaerials: { label: "Navarra IDENA / SITNA — Historic Aerial Orthophotos of Navarre, Spain (1929–2000)", center: { lat: 42.68, lng: -1.66 }, zoom: 9 },
    balearicsaerials: { label: "Balearic Islands IDEIB — Historic Aerial Orthophotos (Mallorca, Menorca, Ibiza & Formentera, 1956–2002)", center: { lat: 39.55, lng: 2.85 }, zoom: 9 },
    portlandaerials: { label: "PortlandMaps / City of Portland, Oregon — Historic Aerial Photography (1936–2004)", center: { lat: 45.532, lng: -122.668 }, zoom: 12 },
    germanypostcards: { label: "Historic Vintage Postcards of Germany (1890s–1970s)", center: { lat: 51.16, lng: 10.45 }, zoom: 6 },
    slsaustralia: { label: "State Library of South Australia — Historic Photography Archive (1860s–1970s)", center: { lat: -34.92, lng: 138.60 }, zoom: 7 },
    leodis: { label: "Leodis — Leeds Libraries & Wetherby Historical Trust Photographic Archive (1860s–2004)", center: { lat: 53.91, lng: -1.42 }, zoom: 11 },
    britainfromabove: { label: "Britain From Above — Aerofilms Historic Oblique Aerials (1919–1953)", center: { lat: 53.93, lng: -1.39 }, zoom: 6 },
    tuckdbpostcards: { label: "TuckDB Postcards — Raphael Tuck & Sons Real Photograph Postcards (Yorkshire & Northern England, 1905–1955)", center: { lat: 53.93, lng: -1.39 }, zoom: 8 },
    whatwashere: { label: "What Was Here? — East Riding Archives & York Historic Street Views (1880s–1990s)", center: { lat: 53.95, lng: -0.70 }, zoom: 9 },
    kypworcester: { label: "Know Your Place — Worcester City Historic Archives (1865–2004)", center: { lat: 52.192, lng: -2.221 }, zoom: 13 },
    hongkongaerials: { label: "Hong Kong Lands Department — Historic Aerial Orthophotos (1963, 1976 & 1982)", center: { lat: 22.305, lng: 114.175 }, zoom: 12 },
    flandersortho: { label: "Digitaal Vlaanderen — Flanders & Brussels Historic Aerial Orthophotos (1971, 1979–1990 & 2000–2003)", center: { lat: 51.05, lng: 4.15 }, zoom: 9 },
    brandenburg1953: { label: "GeoBasis-BB — Brandenburg 1953 Postwar Historic Aerial Survey", center: { lat: 52.39, lng: 13.55 }, zoom: 8 },
    polandgeoportal: { label: "Poland Geoportal (GUGiK) — Nationwide Archival Orthophotos (1995–2004)", center: { lat: 52.00, lng: 19.30 }, zoom: 6 },
    massgis: { label: "MassGIS — Massachusetts Statewide Historic Aerials (1990s B&W & 2001 Color)", center: { lat: 42.26, lng: -71.35 }, zoom: 8 },
    cantabriaaerials: { label: "Gobierno de Cantabria (Mapas Cantabria) — Historic Aerial Orthophotos of Cantabria, Spain (1945–2001)", center: { lat: 43.25, lng: -4.02 }, zoom: 9 },
    alsaceaerials: { label: "DataGrandEst / CIGAL — Historic Aerial Orthophotos of Alsace, France (1950–1998)", center: { lat: 48.28, lng: 7.48 }, zoom: 9 },
    dcgisaerials: { label: "DC GIS (OCTO) — Historic Aerial Orthophotos of Washington, D.C. (1927–2002)", center: { lat: 38.905, lng: -77.02 }, zoom: 12 },
    murciaaerials: { label: "Región de Murcia (SitMurcia / Cartomur) — Historic Aerial Orthophotos of Murcia, Spain (1928–2002)", center: { lat: 37.90, lng: -1.25 }, zoom: 9 },
    brnoaerials: { label: "GIS města Brna — Historic Aerial Orthophotos of Brno, Czechia (1953–2003)", center: { lat: 49.195, lng: 16.607 }, zoom: 12 },
    lancashireaerials: { label: "Lancashire County Council — Historic Aerial Photography of Lancashire, UK (1940s–2000)", center: { lat: 53.80, lng: -2.62 }, zoom: 9 },
    taiwanaerials: { label: "Academia Sinica Taiwan — Historic Cities Aerial Archive (1945–1998)", center: { lat: 23.85, lng: 120.75 }, zoom: 8 },
    burnabyaerials: { label: "City of Burnaby GIS — Historic Aerial Orthophotos (1930–1999, Metro Vancouver)", center: { lat: 49.2488, lng: -122.97 }, zoom: 12 },
    puglia1997: { label: "Regione Puglia (SIT Puglia) — 1997 Historic Aerial Orthophotos of Puglia, Italy", center: { lat: 40.95, lng: 16.85 }, zoom: 8 },
    uruguay1966: { label: "IDE Uruguay (IGM) — 1966 Nationwide Historical Aerial Survey of Uruguay", center: { lat: -33.25, lng: -56.0 }, zoom: 7 },
    bwaerials: { label: "LGL Baden-Württemberg — Historic Aerial Orthophotos (1950–1999, Germany)", center: { lat: 48.62, lng: 8.95 }, zoom: 8 },
    cuzkczechia: { label: "ČÚZK Czechia — Archival Nationwide Orthophotos (1998–2004)", center: { lat: 49.82, lng: 15.47 }, zoom: 7 },
    sandiegoaerials: { label: "County of San Diego GIS — La Mesa, Lemon Grove & East County Historic Aerials (1995–1997)", center: { lat: 32.756, lng: -117.024 }, zoom: 13 },
    aucklandaerials: { label: "Auckland Council (GeoMaps) — Historic Aerial Photography of Auckland (1940s–1990s, New Zealand)", center: { lat: -36.85, lng: 174.76 }, zoom: 11 },
    estoniaaerials: { label: "Estonian Land Board (Maa-amet) — Historic Nationwide Orthophotos of Estonia (1994–2003)", center: { lat: 58.75, lng: 25.0 }, zoom: 7 },
    maricopaaerials: { label: "Maricopa County GIS — Phoenix & Valley of the Sun Historic Aerials (1930–1997, Arizona)", center: { lat: 33.46, lng: -112.01 }, zoom: 10 },
    durbanaerials: { label: "eThekwini Municipality — Historic Aerial Photography of Durban (1994–1999, South Africa)", center: { lat: -29.858, lng: 30.97 }, zoom: 11 },
    adelaidearchives: { label: "City of Adelaide Archives — Historic Photos of Adelaide (1837–1980s, South Australia)", center: { lat: -34.9285, lng: 138.6007 }, zoom: 14 },
    craigaura: { label: "CRAIG — Auvergne-Rhône-Alpes Historic Aerial Orthophotos (1948–1999, France)", center: { lat: 45.65, lng: 4.45 }, zoom: 8 },
    frenchantilles: { label: "IGN France Géoplateforme — French Caribbean Islands Historic Orthophotos (1950–1965)", center: { lat: 16.15, lng: -61.55 }, zoom: 8 },
    bermudaaerials: { label: "Government of Bermuda GIS — Historic Aerial Photography of Bermuda (1941–1997)", center: { lat: 32.315, lng: -64.77 }, zoom: 12 },
    sjplarbuckle: { label: "San José Public Library — Historic Photograph Collection (Public Domain, 1849–1970)", center: { lat: 37.3352, lng: -121.8910 }, zoom: 13 },
    sjplpostcards: { label: "San José Public Library — Historic Postcard Collection (Public Domain, 1880s–1920s)", center: { lat: 37.3352, lng: -121.8910 }, zoom: 13 },
    bancrofteqf1906: { label: "UC Berkeley Bancroft Library — 1906 Earthquake & Fire Photographs", center: { lat: 37.7830, lng: -122.4150 }, zoom: 13 },
    bancroftpostcards: { label: "UC Berkeley Bancroft Library — Edward H. Mitchell Postcards (1898–1919)", center: { lat: 37.7749, lng: -122.4194 }, zoom: 7 },
    uscchs: { label: "California Historical Society Collection — USC Libraries (1860–1930, Public Domain)", center: { lat: 34.0522, lng: -118.2437 }, zoom: 6 },
    leowehrli: { label: "ETH-Bibliothek Zürich — Leo Wehrli Expeditions (Africa, South America, Middle East & Europe, 1890s–1940s)", center: { lat: 24.0, lng: 5.0 }, zoom: 3 },
    timeatlaspostcards: { label: "EPFL TimeAtlas — AI-Geolocated Historical Postcards (Europe, Egypt & Turkey, 1890s–1970s)", center: { lat: 47.5, lng: 14.0 }, zoom: 4 },
    lyongadagne: { label: "Musée Gadagne (Ville de Lyon) — Vintage Postcards of Lyon (1900s–1930s)", center: { lat: 45.7640, lng: 4.8357 }, zoom: 13 },
    schwarzenbach: { label: "Swiss National Library (CH-NB) — Annemarie Schwarzenbach Global Archive (1933–1942)", center: { lat: 30.0, lng: 26.0 }, zoom: 3 },
    mittelholzer: { label: "ETH-Bibliothek Zürich — Walter Mittelholzer Expeditions & Flights (1923–1934)", center: { lat: 24.0, lng: 14.0 }, zoom: 3 },
    kitlv: { label: "KITLV / Leiden University Libraries — Southeast Asia, India & Caribbean (1860s–1940s)", center: { lat: 2.0, lng: 108.0 }, zoom: 4 },
    matson: { label: "Library of Congress — G. Eric & Edith Matson Collection (Middle East & East Africa, 1898–1946)", center: { lat: 31.5, lng: 36.5 }, zoom: 5 },
    nacpoland: { label: "Narodowe Archiwum Cyfrowe — National Digital Archives of Poland (1910–1989)", center: { lat: 52.0, lng: 20.5 }, zoom: 5 },
    tropenmuseum: { label: "Wereldmuseum Amsterdam (Tropenmuseum) — Indonesia, SE Asia, Africa & Caribbean (1860s–1980s)", center: { lat: -2.5, lng: 110.0 }, zoom: 4 },
    margolies: { label: "Library of Congress — John Margolies Roadside America Archive (1972–1998)", center: { lat: 39.5, lng: -98.35 }, zoom: 4 },
    utrechtsarchief: { label: "Het Utrechts Archief — Utrecht & Dutch Railways Historic Archive (1860s–1993)", center: { lat: 52.0907, lng: 5.1214 }, zoom: 8 },
    mppfrance: { label: "Médiathèque du patrimoine et de la photographie — France, Morocco, Cameroon & Greece (1851–1994)", center: { lat: 39.5, lng: 6.5 }, zoom: 4 },
    bundesarchiv: { label: "Bundesarchiv — German Federal Archive Cities, Architecture & Views (1867–1991)", center: { lat: 51.8, lng: 11.9 }, zoom: 6 },
    ethfriedli: { label: "ETH-Bibliothek Zürich — Werner Friedli Swissair Aerials (1939–1975)", center: { lat: 46.82, lng: 8.23 }, zoom: 8 },
    kingstonaerials: { label: "City of Kingston GIS — Historic Aerial Photography of Kingston, Ontario (1953–1998)", center: { lat: 44.238, lng: -76.505 }, zoom: 12 },
    nswhape: { label: "NSW Spatial Services — Historic Aerial Photography Archive (HAPE, 1947–1998, Australia)", center: { lat: -33.86, lng: 151.08 }, zoom: 9 },
    canterburyaerials: { label: "Environment Canterbury (Canterbury Maps) — Historic Decadal Aerial Mosaics (1940–1999, NZ)", center: { lat: -43.55, lng: 172.58 }, zoom: 9 },
  };

  const PIN_COLORS = {
    pastvu: { background: "#6d28d9", borderColor: "#4c1d95", glyphColor: "#fff" },
    opensfhistory: { background: "#c2410c", borderColor: "#9a3412", glyphColor: "#fff" },
    oldsf: { background: "#be123c", borderColor: "#881337", glyphColor: "#fff" },
    oldphilly: { background: "#4338ca", borderColor: "#312e81", glyphColor: "#fff" },
    floridaaerials: { background: "#0284c7", borderColor: "#075985", glyphColor: "#fff" },
    photogrammar: { background: "#92400e", borderColor: "#78350f", glyphColor: "#fff" },
    oldnyc: { background: "#1d4ed8", borderColor: "#1e3a8a", glyphColor: "#fff" },
    oldto: { background: "#0f766e", borderColor: "#115e59", glyphColor: "#fff" },
    digitalcommonwealth: { background: "#175cd3", borderColor: "#103e94", glyphColor: "#fff" },
    oldams: { background: "#ea580c", borderColor: "#9a3412", glyphColor: "#fff" },
    yesterdays: { background: "#15803d", borderColor: "#14532d", glyphColor: "#fff" },
    habshaer: { background: "#1e40af", borderColor: "#172554", glyphColor: "#fff" },
    montrealaerials: { background: "#1d4ed8", borderColor: "#1e3a8a", glyphColor: "#fff" },
    cuboulder: { background: "#a16207", borderColor: "#713f12", glyphColor: "#fff" },
    naraarchives: { background: "#1e3a8a", borderColor: "#172554", glyphColor: "#fff" },
    seattlearchives: { background: "#0f766e", borderColor: "#115e59", glyphColor: "#fff" },
    loccommons: { background: "#5b21b6", borderColor: "#3b0764", glyphColor: "#fff" },
    germanarchives: { background: "#b91c1c", borderColor: "#7f1d1d", glyphColor: "#fff" },
    curatescape: { background: "#1e40af", borderColor: "#1e3a8a", glyphColor: "#fff" },
    smapshot: { background: "#0d9488", borderColor: "#115e59", glyphColor: "#fff" },
    danmarkluftfoto: { background: "#b91c1c", borderColor: "#7f1d1d", glyphColor: "#fff" },
    fortepan: { background: "#9f1239", borderColor: "#881337", glyphColor: "#fff" },
    dimu: { background: "#1d4f91", borderColor: "#133663", glyphColor: "#fff" },
    akonpostcards: { background: "#be123c", borderColor: "#881337", glyphColor: "#fff" },
    ajapaik: { background: "#0369a1", borderColor: "#0c4a6e", glyphColor: "#fff" },
    europeana: { background: "#3730a3", borderColor: "#262075", glyphColor: "#fff" },
    rcenetherlands: { background: "#c2410c", borderColor: "#9a3412", glyphColor: "#fff" },
    geographhistoric: { background: "#15803d", borderColor: "#14532d", glyphColor: "#fff" },
    kypbristol: { background: "#b93815", borderColor: "#7c2d12", glyphColor: "#fff" },
    kypwest: { background: "#b45309", borderColor: "#78350f", glyphColor: "#fff" },
    hautsdeseine: { background: "#be185d", borderColor: "#831843", glyphColor: "#fff" },
    layersoflondon: { background: "#a21caf", borderColor: "#701a75", glyphColor: "#fff" },
    stockholmskallan: { background: "#a16207", borderColor: "#713f12", glyphColor: "#fff" },
    helsinkimuseum: { background: "#1d4ed8", borderColor: "#1e3a8a", glyphColor: "#fff" },
    romaniapostcards: { background: "#a16207", borderColor: "#713f12", glyphColor: "#fff" },
    veriamacedonia: { background: "#0369a1", borderColor: "#0c4a6e", glyphColor: "#fff" },
    athensmuseum: { background: "#0284c7", borderColor: "#075985", glyphColor: "#fff" },
    swedenheritage: { background: "#a16207", borderColor: "#713f12", glyphColor: "#fff" },
    ourtownstories: { background: "#7e22ce", borderColor: "#581c87", glyphColor: "#fff" },
    nliireland: { background: "#15803d", borderColor: "#14532d", glyphColor: "#fff" },
    saintmaur: { background: "#b91c3c", borderColor: "#88132c", glyphColor: "#fff" },
    fondspochard: { background: "#047857", borderColor: "#064e3b", glyphColor: "#fff" },
    albertkahn: { background: "#0369a1", borderColor: "#0c4a6e", glyphColor: "#fff" },
    portadelaide: { background: "#047857", borderColor: "#064e3b", glyphColor: "#fff" },
    archivalidaho: { background: "#b45309", borderColor: "#78350f", glyphColor: "#fff" },
    gaaerials: { background: "#b45309", borderColor: "#78350f", glyphColor: "#fff" },
    retrolens: { background: "#047857", borderColor: "#064e3b", glyphColor: "#fff" },
    natlibnz: { background: "#0f766e", borderColor: "#115e59", glyphColor: "#fff" },
    slvcua: { background: "#047857", borderColor: "#065f46", glyphColor: "#fff" },
    oldperth: { background: "#b45309", borderColor: "#78350f", glyphColor: "#fff" },
    ecan: { background: "#0e7490", borderColor: "#155e75", glyphColor: "#fff" },
    imaginerio: { background: "#be185d", borderColor: "#831843", glyphColor: "#fff" },
    smvk: { background: "#0284c7", borderColor: "#075985", glyphColor: "#fff" },
    saaerials: { background: "#b45309", borderColor: "#78350f", glyphColor: "#fff" },
    ontarioair: { background: "#047857", borderColor: "#064e3b", glyphColor: "#fff" },
    quabbin: { background: "#0369a1", borderColor: "#0c4a6e", glyphColor: "#fff" },
    kyotopostcards: { background: "#b91c1c", borderColor: "#7f1d1d", glyphColor: "#fff" },
    dijonpostcards: { background: "#9f1239", borderColor: "#881337", glyphColor: "#fff" },
    tasmaniaaerials: { background: "#0f766e", borderColor: "#115e59", glyphColor: "#fff" },
    francemh: { background: "#3730a3", borderColor: "#1e1b4b", glyphColor: "#fff" },
    aomoriarchive: { background: "#be123c", borderColor: "#881337", glyphColor: "#fff" },
    huntsvilleal: { background: "#c2410c", borderColor: "#7c2d12", glyphColor: "#fff" },
    slqqueensland: { background: "#9f1239", borderColor: "#881337", glyphColor: "#fff" },
    maineaerials: { background: "#1a7347", borderColor: "#135434", glyphColor: "#fff" },
    tichnorpostcards: { background: "#1c57b0", borderColor: "#133d7d", glyphColor: "#fff" },
    basqueaerials: { background: "#a61d24", borderColor: "#78141a", glyphColor: "#fff" },
    brucksohn: { background: "#183b94", borderColor: "#102866", glyphColor: "#fff" },
    tekniskamuseet: { background: "#a36014", borderColor: "#73420c", glyphColor: "#fff" },
    ndaerials: { background: "#8f6713", borderColor: "#63460b", glyphColor: "#fff" },
    delawareaerials: { background: "#176897", borderColor: "#0f496b", glyphColor: "#fff" },
    canterburyflood: { background: "#127687", borderColor: "#0c525e", glyphColor: "#fff" },
    fairfaxaerials: { background: "#217739", borderColor: "#165227", glyphColor: "#fff" },
    wishoreline: { background: "#1258a6", borderColor: "#0c3d75", glyphColor: "#fff" },
    fergussonindia: { background: "#ad3815", borderColor: "#7a260d", glyphColor: "#fff" },
    montanaaerials: { background: "#92561b", borderColor: "#663b12", glyphColor: "#fff" },
    southlandnz: { background: "#147a66", borderColor: "#0d5446", glyphColor: "#fff" },
    guilfordaerials: { background: "#991f31", borderColor: "#6b1421", glyphColor: "#fff" },
    wisconsin1930s: { background: "#273a9b", borderColor: "#1a286e", glyphColor: "#fff" },
    laccanada: { background: "#a82219", borderColor: "#751711", glyphColor: "#fff" },
    hawaiiaerials: { background: "#117d9c", borderColor: "#0b576e", glyphColor: "#fff" },
    nationaalarchief: { background: "#b34e0f", borderColor: "#7d360a", glyphColor: "#fff" },
    loudounaerials: { background: "#a61c4f", borderColor: "#731336", glyphColor: "#fff" },
    arkansasaerials: { background: "#a83319", borderColor: "#752311", glyphColor: "#fff" },
    alaskaahap: { background: "#135d9c", borderColor: "#0d406b", glyphColor: "#fff" },
    connecticutaerials: { background: "#1d3d99", borderColor: "#132969", glyphColor: "#fff" },
    oregonaerials: { background: "#187a44", borderColor: "#10542e", glyphColor: "#fff" },
    dakotamnaerials: { background: "#5b2ca1", borderColor: "#3e1d6e", glyphColor: "#fff" },
    floridamemory: { background: "#128279", borderColor: "#0c5953", glyphColor: "#fff" },
    anmmaustralia: { background: "#10679c", borderColor: "#0a466b", glyphColor: "#fff" },
    bulgariaarchives: { background: "#1b7a52", borderColor: "#125438", glyphColor: "#fff" },
    quedenfeldt: { background: "#91551b", borderColor: "#633a12", glyphColor: "#fff" },
    umbriaaerials: { background: "#1d7a47", borderColor: "#12522f", glyphColor: "#fff" },
    oaklandmiaerials: { background: "#185ca3", borderColor: "#0f3f73", glyphColor: "#fff" },
    annearundelaerials: { background: "#13779c", borderColor: "#0c526b", glyphColor: "#fff" },
    montgomerymdaerials: { background: "#4338a6", borderColor: "#2d2573", glyphColor: "#fff" },
    pinellasaerials: { background: "#118791", borderColor: "#0b5c63", glyphColor: "#fff" },
    henricoaerials: { background: "#a31e39", borderColor: "#701326", glyphColor: "#fff" },
    oregonprdaerials: { background: "#167859", borderColor: "#0e523c", glyphColor: "#fff" },
    browncountywi: { background: "#1d7524", borderColor: "#124f17", glyphColor: "#fff" },
    swfwmdaerials: { background: "#1564a6", borderColor: "#0d4473", glyphColor: "#fff" },
    santaclara1995: { background: "#ab4817", borderColor: "#75300e", glyphColor: "#fff" },
    nlwwales: { background: "#ab231a", borderColor: "#751710", glyphColor: "#fff" },
    fondstrutat: { background: "#782899", borderColor: "#511a69", glyphColor: "#fff" },
    kansasaerials: { background: "#a36c14", borderColor: "#70490c", glyphColor: "#fff" },
    idahoaerials: { background: "#147a66", borderColor: "#0c5244", glyphColor: "#fff" },
    montana1990s: { background: "#186b99", borderColor: "#104969", glyphColor: "#fff" },
    raleighnc: { background: "#a61c24", borderColor: "#731318", glyphColor: "#fff" },
    mississaugaaerials: { background: "#194da6", borderColor: "#103473", glyphColor: "#fff" },
    stlouismn1939: { background: "#137385", borderColor: "#0c4e5b", glyphColor: "#fff" },
    washingtonaerials: { background: "#187537", borderColor: "#104f25", glyphColor: "#fff" },
    carvermnaerials: { background: "#5c2ca3", borderColor: "#3f1d70", glyphColor: "#fff" },
    uvaalbemarle: { background: "#ab4d16", borderColor: "#75340d", glyphColor: "#fff" },
    willcountyil: { background: "#3c7a1f", borderColor: "#285414", glyphColor: "#fff" },
    slnsw: { background: "#126d99", borderColor: "#0b4a69", glyphColor: "#fff" },
    orleansarchives: { background: "#1f3fa3", borderColor: "#142a70", glyphColor: "#fff" },
    lavalquebec: { background: "#164da3", borderColor: "#0e3470", glyphColor: "#fff" },
    trondheimarchives: { background: "#a61b2d", borderColor: "#73121e", glyphColor: "#fff" },
    catalunyadigital: { background: "#a66312", borderColor: "#73440c", glyphColor: "#fff" },
    uknationalarchives: { background: "#3827a6", borderColor: "#251a70", glyphColor: "#fff" },
    hastingsontario: { background: "#147a66", borderColor: "#0c5244", glyphColor: "#fff" },
    nasjonalbibno: { background: "#166497", borderColor: "#0e4366", glyphColor: "#fff" },
    linzamrhein: { background: "#9c1d4b", borderColor: "#6b1333", glyphColor: "#fff" },
    banqquebec: { background: "#1f3fa8", borderColor: "#142a73", glyphColor: "#fff" },
    alkmaararchief: { background: "#b04b12", borderColor: "#7a330c", glyphColor: "#fff" },
    uwlibraries: { background: "#622ba3", borderColor: "#421d70", glyphColor: "#fff" },
    maineolibrary: { background: "#167848", borderColor: "#0e5231", glyphColor: "#fff" },
    baltimoreaerials: { background: "#a35516", borderColor: "#703a0e", glyphColor: "#fff" },
    austinaerials: { background: "#a34014", borderColor: "#702b0d", glyphColor: "#fff" },
    buncombeaerials: { background: "#235e94", borderColor: "#173f66", glyphColor: "#fff" },
    yukonaerials: { background: "#13758f", borderColor: "#0c4f61", glyphColor: "#fff" },
    sonomaaerials: { background: "#942366", borderColor: "#661746", glyphColor: "#fff" },
    whaifinder: { background: "#a31b2c", borderColor: "#70111d", glyphColor: "#fff" },
    miamidadeaerials: { background: "#0e7c86", borderColor: "#08545c", glyphColor: "#fff" },
    isgsillinois: { background: "#b84b14", borderColor: "#80330c", glyphColor: "#fff" },
    thurstonaerials: { background: "#17734c", borderColor: "#0e4f34", glyphColor: "#fff" },
    elpasoaerials: { background: "#ad4318", borderColor: "#782d0f", glyphColor: "#fff" },
    rockcountywi: { background: "#324b9e", borderColor: "#21326b", glyphColor: "#fff" },
    deserontoarchives: { background: "#1c5ca3", borderColor: "#113d70", glyphColor: "#fff" },
    bramptonaerials: { background: "#8c2473", borderColor: "#61174f", glyphColor: "#fff" },
    landesarchivbw: { background: "#9e6b11", borderColor: "#6e4a0b", glyphColor: "#fff" },
    texastsla: { background: "#243d8c", borderColor: "#17285e", glyphColor: "#fff" },
    niagaraaerials: { background: "#0e6f9c", borderColor: "#084c6b", glyphColor: "#fff" },
    paolomonti: { background: "#a63a1c", borderColor: "#702612", glyphColor: "#fff" },
    victoriabc: { background: "#155e99", borderColor: "#0d3f69", glyphColor: "#fff" },
    cornelllibrary: { background: "#a61c1c", borderColor: "#701212", glyphColor: "#fff" },
    bopnzaerials: { background: "#13857d", borderColor: "#0c5953", glyphColor: "#fff" },
    ontariony: { background: "#1f4d99", borderColor: "#143366", glyphColor: "#fff" },
    leonflaerials: { background: "#991f3b", borderColor: "#661427", glyphColor: "#fff" },
    nconemapaerials: { background: "#127391", borderColor: "#0c4e63", glyphColor: "#fff" },
    iowaaerials: { background: "#997013", borderColor: "#664a0c", glyphColor: "#fff" },
    walloniaaerials: { background: "#9e6213", borderColor: "#6e420a", glyphColor: "#fff" },
    montgomeryhp: { background: "#a61d31", borderColor: "#701120", glyphColor: "#fff" },
    greenvillesc: { background: "#1b7d4e", borderColor: "#105232", glyphColor: "#fff" },
    lincolnne: { background: "#a82b1b", borderColor: "#731c10", glyphColor: "#fff" },
    brazostx: { background: "#851f46", borderColor: "#59122d", glyphColor: "#fff" },
    jeffersonla: { background: "#6b279c", borderColor: "#471869", glyphColor: "#fff" },
    qhrqueensland: { background: "#167c85", borderColor: "#0e5259", glyphColor: "#fff" },
    chartrespostcards: { background: "#1b44b0", borderColor: "#102c78", glyphColor: "#fff" },
    rigisri: { background: "#175296", borderColor: "#0e3766", glyphColor: "#fff" },
    taipeiaerials: { background: "#14856b", borderColor: "#0c5947", glyphColor: "#fff" },
    nashvilletn: { background: "#a65a12", borderColor: "#703b0a", glyphColor: "#fff" },
    capetownaerials: { background: "#a81c42", borderColor: "#73112b", glyphColor: "#fff" },
    marlboroughnz: { background: "#137587", borderColor: "#0c4f5c", glyphColor: "#fff" },
    puertoricoaerials: { background: "#10789e", borderColor: "#09516b", glyphColor: "#fff" },
    qldstatearchives: { background: "#911b44", borderColor: "#63112e", glyphColor: "#fff" },
    naumannpostcards: { background: "#1d3ea6", borderColor: "#122970", glyphColor: "#fff" },
    eastridinguk: { background: "#782b99", borderColor: "#501b66", glyphColor: "#fff" },
    waterarchives: { background: "#146399", borderColor: "#0c4269", glyphColor: "#fff" },
    ignfrance: { background: "#1640a3", borderColor: "#0e2b6e", glyphColor: "#fff" },
    spainpnoa: { background: "#a82b18", borderColor: "#731c0e", glyphColor: "#fff" },
    swisstopo46: { background: "#b51828", borderColor: "#7a0e1a", glyphColor: "#fff" },
    cataloniaicgc: { background: "#9e6210", borderColor: "#6b4209", glyphColor: "#fff" },
    kingcowa: { background: "#147a5e", borderColor: "#0c523f", glyphColor: "#fff" },
    njcoastal20: { background: "#185d94", borderColor: "#0f3e63", glyphColor: "#fff" },
    pasdapa: { background: "#1d2e99", borderColor: "#121e66", glyphColor: "#fff" },
    boulderco: { background: "#a14916", borderColor: "#6e300d", glyphColor: "#fff" },
    hillsb38: { background: "#117987", borderColor: "#0a515c", glyphColor: "#fff" },
    powerhouseau: { background: "#5a249e", borderColor: "#3b1669", glyphColor: "#fff" },
    warsawaerials: { background: "#a81932", borderColor: "#730e20", glyphColor: "#fff" },
    helsinkiaerials: { background: "#13609e", borderColor: "#0c406b", glyphColor: "#fff" },
    berlin1928: { background: "#995715", borderColor: "#66390c", glyphColor: "#fff" },
    czechia1950s: { background: "#1c3ca6", borderColor: "#12276e", glyphColor: "#fff" },
    tuscany1954: { background: "#a63a1c", borderColor: "#702510", glyphColor: "#fff" },
    luxembourg67: { background: "#127191", borderColor: "#0a4c63", glyphColor: "#fff" },
    ohiolakeerie: { background: "#147a73", borderColor: "#0c524d", glyphColor: "#fff" },
    saopaulo2004: { background: "#147a42", borderColor: "#0c522b", glyphColor: "#fff" },
    lombardy1954: { background: "#1a7f5b", borderColor: "#10543c", glyphColor: "#fff" },
    italypostcards: { background: "#96215c", borderColor: "#63133c", glyphColor: "#fff" },
    vorarlbergaerials: { background: "#a61c2b", borderColor: "#70111b", glyphColor: "#fff" },
    nrwaerials: { background: "#175496", borderColor: "#0e3766", glyphColor: "#fff" },
    emiliaaerials: { background: "#a33c17", borderColor: "#6e270d", glyphColor: "#fff" },
    ottawaaerials: { background: "#a11b3b", borderColor: "#6b1026", glyphColor: "#fff" },
    bogotaaerials: { background: "#9e7510", borderColor: "#6b4f08", glyphColor: "#fff" },
    bavariaaerials: { background: "#13749c", borderColor: "#0b4e6b", glyphColor: "#fff" },
    vermontaerials: { background: "#177839", borderColor: "#0e5225", glyphColor: "#fff" },
    nysgisaerials: { background: "#1c389e", borderColor: "#11246b", glyphColor: "#fff" },
    francepostcards: { background: "#432ba3", borderColor: "#2c1b6e", glyphColor: "#fff" },
    belgiumpostcards: { background: "#a35317", borderColor: "#6e370d", glyphColor: "#fff" },
    gsijapanaerials: { background: "#a81938", borderColor: "#700f24", glyphColor: "#fff" },
    viennaaerials: { background: "#b01c26", borderColor: "#751118", glyphColor: "#fff" },
    sydney1943: { background: "#146e99", borderColor: "#0c4966", glyphColor: "#fff" },
    portugal1995: { background: "#178249", borderColor: "#0e5730", glyphColor: "#fff" },
    torontoaerials: { background: "#1754a3", borderColor: "#0e376e", glyphColor: "#fff" },
    southtyrolaerials: { background: "#188071", borderColor: "#0f574c", glyphColor: "#fff" },
    minnesotaaerials: { background: "#1f47a3", borderColor: "#142f6e", glyphColor: "#fff" },
    virginia2002: { background: "#5326a3", borderColor: "#37186e", glyphColor: "#fff" },
    ukpostcards: { background: "#a31f5c", borderColor: "#6e133d", glyphColor: "#fff" },
    bnfgallica: { background: "#996617", borderColor: "#66430d", glyphColor: "#fff" },
    coronaatlas: { background: "#1c2d9e", borderColor: "#111c6b", glyphColor: "#fff" },
    cyprusaerials: { background: "#ad4c15", borderColor: "#73300a", glyphColor: "#fff" },
    sloveniaaerials: { background: "#1a8a52", borderColor: "#105c36", glyphColor: "#fff" },
    taiwancorona: { background: "#157f99", borderColor: "#0d5566", glyphColor: "#fff" },
    lazioaerials: { background: "#a61b2f", borderColor: "#6e101e", glyphColor: "#fff" },
    navarraaerials: { background: "#b02d1c", borderColor: "#751d11", glyphColor: "#fff" },
    balearicsaerials: { background: "#1668ad", borderColor: "#0d4473", glyphColor: "#fff" },
    portlandaerials: { background: "#1f853b", borderColor: "#135926", glyphColor: "#fff" },
    germanypostcards: { background: "#997114", borderColor: "#664a0b", glyphColor: "#fff" },
    slsaustralia: { background: "#7d269c", borderColor: "#531869", glyphColor: "#fff" },
    leodis: { background: "#174d97", borderColor: "#0e3266", glyphColor: "#fff" },
    britainfromabove: { background: "#186295", borderColor: "#0e4063", glyphColor: "#fff" },
    tuckdbpostcards: { background: "#9a1e2e", borderColor: "#66121d", glyphColor: "#fff" },
    whatwashere: { background: "#97215c", borderColor: "#63143c", glyphColor: "#fff" },
    kypworcester: { background: "#1f7a4a", borderColor: "#124f2f", glyphColor: "#fff" },
    hongkongaerials: { background: "#168478", borderColor: "#0d574f", glyphColor: "#fff" },
    flandersortho: { background: "#9a6413", borderColor: "#66410b", glyphColor: "#fff" },
    brandenburg1953: { background: "#25379e", borderColor: "#172369", glyphColor: "#fff" },
    polandgeoportal: { background: "#a62319", borderColor: "#6e1610", glyphColor: "#fff" },
    massgis: { background: "#7d2890", borderColor: "#52185f", glyphColor: "#fff" },
    cantabriaaerials: { background: "#b54217", borderColor: "#782b0e", glyphColor: "#fff" },
    alsaceaerials: { background: "#1f42a6", borderColor: "#142a6b", glyphColor: "#fff" },
    dcgisaerials: { background: "#167a96", borderColor: "#0d5163", glyphColor: "#fff" },
    murciaaerials: { background: "#b35c12", borderColor: "#753c0b", glyphColor: "#fff" },
    brnoaerials: { background: "#1f6e52", borderColor: "#134735", glyphColor: "#fff" },
    lancashireaerials: { background: "#9e1f4d", borderColor: "#681433", glyphColor: "#fff" },
    taiwanaerials: { background: "#18806d", borderColor: "#0f5448", glyphColor: "#fff" },
    burnabyaerials: { background: "#207948", borderColor: "#144f2f", glyphColor: "#fff" },
    puglia1997: { background: "#195fa8", borderColor: "#103f70", glyphColor: "#fff" },
    uruguay1966: { background: "#1472a3", borderColor: "#0d4c6e", glyphColor: "#fff" },
    bwaerials: { background: "#a16c16", borderColor: "#6b470d", glyphColor: "#fff" },
    cuzkczechia: { background: "#a31f30", borderColor: "#6b131f", glyphColor: "#fff" },
    sandiegoaerials: { background: "#4d7c0f", borderColor: "#365314", glyphColor: "#fff" },
    aucklandaerials: { background: "#0e7490", borderColor: "#155e75", glyphColor: "#fff" },
    estoniaaerials: { background: "#0284c7", borderColor: "#075985", glyphColor: "#fff" },
    maricopaaerials: { background: "#c2410c", borderColor: "#9a3412", glyphColor: "#fff" },
    durbanaerials: { background: "#178c6d", borderColor: "#0e5945", glyphColor: "#fff" },
    adelaidearchives: { background: "#b21a58", borderColor: "#741039", glyphColor: "#fff" },
    craigaura: { background: "#2c46b5", borderColor: "#1c2d75", glyphColor: "#fff" },
    frenchantilles: { background: "#167f8c", borderColor: "#0d525b", glyphColor: "#fff" },
    bermudaaerials: { background: "#b42240", borderColor: "#761529", glyphColor: "#fff" },
    sjplarbuckle: { background: "#25489d", borderColor: "#183069", glyphColor: "#fff" },
    sjplpostcards: { background: "#926916", borderColor: "#61450e", glyphColor: "#fff" },
    bancrofteqf1906: { background: "#b34419", borderColor: "#782b0f", glyphColor: "#fff" },
    bancroftpostcards: { background: "#187195", borderColor: "#0e4a63", glyphColor: "#fff" },
    uscchs: { background: "#991b22", borderColor: "#631015", glyphColor: "#fff" },
    leowehrli: { background: "#904b14", borderColor: "#5e300b", glyphColor: "#fff" },
    timeatlaspostcards: { background: "#60259d", borderColor: "#3d1765", glyphColor: "#fff" },
    lyongadagne: { background: "#972040", borderColor: "#631328", glyphColor: "#fff" },
    schwarzenbach: { background: "#1b6774", borderColor: "#10434c", glyphColor: "#fff" },
    mittelholzer: { background: "#264987", borderColor: "#172d57", glyphColor: "#fff" },
    kitlv: { background: "#1b745a", borderColor: "#114b3a", glyphColor: "#fff" },
    matson: { background: "#a7591b", borderColor: "#6f3a10", glyphColor: "#fff" },
    nacpoland: { background: "#9d2535", borderColor: "#681722", glyphColor: "#fff" },
    tropenmuseum: { background: "#166874", borderColor: "#0d424a", glyphColor: "#fff" },
    margolies: { background: "#9d2468", borderColor: "#681644", glyphColor: "#fff" },
    utrechtsarchief: { background: "#845e0e", borderColor: "#543b08", glyphColor: "#fff" },
    mppfrance: { background: "#1f5a8a", borderColor: "#133a59", glyphColor: "#fff" },
    bundesarchiv: { background: "#4a5568", borderColor: "#2d3748", glyphColor: "#fff" },
    ethfriedli: { background: "#1e6f5c", borderColor: "#124539", glyphColor: "#fff" },
    kingstonaerials: { background: "#1c57a6", borderColor: "#113769", glyphColor: "#fff" },
    nswhape: { background: "#1c7d4d", borderColor: "#115030", glyphColor: "#fff" },
    canterburyaerials: { background: "#167c96", borderColor: "#0d5061", glyphColor: "#fff" },
  };

  function fillArchiveTemplate(tpl, imgKey, pid) {
    if (!tpl) return "";
    let out = tpl;
    if (out.includes("{v0}") || out.includes("{v1}") || out.includes("{v2}")) {
      const parts = imgKey.split("|");
      for (let i = 0; i < parts.length; i++) {
        out = out.replace(new RegExp(`\\{v${i}\\}`, "g"), parts[i]);
      }
    }
    return out.replace(/\{v\}/g, imgKey).replace(/\{id\}/g, pid);
  }

  class ExternalMapPhoto {
    constructor(col, filename, catalogId, lat, lng, title, description, date, ruleKey, pageToken) {
      this._col = col;
      this.filename = filename;
      this.catalogId = catalogId;
      this.lat = lat;
      this.lng = lng;
      this.title = title;
      this.description = description;
      this.date = date;
      this._r = ruleKey;
      this._pt = pageToken;
      this._alignment = null;
    }

    get _ext() {
      return true;
    }

    get id() {
      return this._col === "opensfhistory" ? `osfh:${this.filename}` : `${this._col}:${this.catalogId}`;
    }

    get album() {
      const a = externalArchiveMeta.get(this._col);
      return (a && a.shortTitle) || this._col;
    }

    get locationName() {
      if (this._col === "pastvu" && this.description) {
        const city = this.description.split(" · ")[0].trim();
        if (city) return `${city} (PastVu)`;
      }
      if (this._col === "curatescape" && this.description) {
        const site = this.description.split(" · ")[0].trim();
        if (site) return site;
      }
      if (this._col === "photogrammar" && this.description) {
        const parts = this.description.split(" · ");
        if (parts.length > 1 && parts[1].trim()) return parts[1].trim();
      }
      if (
        (this._col === "dimu" ||
          this._col === "europeana" ||
          this._col === "slvcua" ||
          this._col === "ecan" ||
          this._col === "saintmaur" ||
          this._col === "hautsdeseine" ||
          this._col === "fondspochard" ||
          this._col === "albertkahn" ||
          this._col === "portadelaide" ||
          this._col === "archivalidaho" ||
          this._col === "digitalcommonwealth" ||
          this._col === "ajapaik" ||
          this._col === "habshaer" ||
          this._col === "loccommons" ||
          this._col === "germanarchives" ||
          this._col === "kypwest" ||
          this._col === "floridaaerials" ||
          this._col === "retrolens" ||
          this._col === "natlibnz" ||
          this._col === "montrealaerials" ||
          this._col === "romaniapostcards" ||
          this._col === "gaaerials" ||
          this._col === "rcenetherlands" ||
          this._col === "cuboulder" ||
          this._col === "veriamacedonia" ||
          this._col === "seattlearchives" ||
          this._col === "nliireland" ||
          this._col === "danmarkluftfoto" ||
          this._col === "akonpostcards" ||
          this._col === "helsinkimuseum" ||
          this._col === "athensmuseum" ||
          this._col === "swedenheritage" ||
          this._col === "saaerials" ||
          this._col === "ontarioair" ||
          this._col === "quabbin" ||
          this._col === "kyotopostcards" ||
          this._col === "dijonpostcards" ||
          this._col === "tasmaniaaerials" ||
          this._col === "francemh" ||
          this._col === "aomoriarchive" ||
          this._col === "huntsvilleal" ||
          this._col === "slqqueensland" ||
          this._col === "maineaerials" ||
          this._col === "tichnorpostcards" ||
          this._col === "basqueaerials" ||
          this._col === "brucksohn" ||
          this._col === "tekniskamuseet" ||
          this._col === "ndaerials" ||
          this._col === "delawareaerials" ||
          this._col === "canterburyflood" ||
          this._col === "fairfaxaerials" ||
          this._col === "wishoreline" ||
          this._col === "fergussonindia" ||
          this._col === "montanaaerials" ||
          this._col === "southlandnz" ||
          this._col === "guilfordaerials" ||
          this._col === "wisconsin1930s" ||
          this._col === "laccanada" ||
          this._col === "hawaiiaerials" ||
          this._col === "nationaalarchief" ||
          this._col === "loudounaerials" ||
          this._col === "arkansasaerials" ||
          this._col === "alaskaahap" ||
          this._col === "connecticutaerials" ||
          this._col === "oregonaerials" ||
          this._col === "dakotamnaerials" ||
          this._col === "floridamemory" ||
          this._col === "anmmaustralia" ||
          this._col === "bulgariaarchives" ||
          this._col === "quedenfeldt" ||
          this._col === "umbriaaerials" ||
          this._col === "oaklandmiaerials" ||
          this._col === "annearundelaerials" ||
          this._col === "montgomerymdaerials" ||
          this._col === "pinellasaerials" ||
          this._col === "henricoaerials" ||
          this._col === "oregonprdaerials" ||
          this._col === "browncountywi" ||
          this._col === "swfwmdaerials" ||
          this._col === "santaclara1995" ||
          this._col === "nlwwales" ||
          this._col === "fondstrutat" ||
          this._col === "kansasaerials" ||
          this._col === "idahoaerials" ||
          this._col === "montana1990s" ||
          this._col === "raleighnc" ||
          this._col === "mississaugaaerials" ||
          this._col === "stlouismn1939" ||
          this._col === "washingtonaerials" ||
          this._col === "carvermnaerials" ||
          this._col === "uvaalbemarle" ||
          this._col === "willcountyil" ||
          this._col === "slnsw" ||
          this._col === "orleansarchives" ||
          this._col === "lavalquebec" ||
          this._col === "trondheimarchives" ||
          this._col === "catalunyadigital" ||
          this._col === "uknationalarchives" ||
          this._col === "hastingsontario" ||
          this._col === "nasjonalbibno" ||
          this._col === "linzamrhein" ||
          this._col === "banqquebec" ||
          this._col === "alkmaararchief" ||
          this._col === "uwlibraries" ||
          this._col === "maineolibrary" ||
          this._col === "baltimoreaerials" ||
          this._col === "austinaerials" ||
          this._col === "buncombeaerials" ||
          this._col === "yukonaerials" ||
          this._col === "sonomaaerials" ||
          this._col === "whaifinder" ||
          this._col === "miamidadeaerials" ||
          this._col === "isgsillinois" ||
          this._col === "thurstonaerials" ||
          this._col === "elpasoaerials" ||
          this._col === "rockcountywi" ||
          this._col === "deserontoarchives" ||
          this._col === "bramptonaerials" ||
          this._col === "landesarchivbw" ||
          this._col === "texastsla" ||
          this._col === "niagaraaerials" ||
          this._col === "paolomonti" ||
          this._col === "victoriabc" ||
          this._col === "cornelllibrary" ||
          this._col === "bopnzaerials" ||
          this._col === "ontariony" ||
          this._col === "leonflaerials" ||
          this._col === "nconemapaerials" ||
          this._col === "iowaaerials" ||
          this._col === "walloniaaerials" ||
          this._col === "montgomeryhp" ||
          this._col === "greenvillesc" ||
          this._col === "lincolnne" ||
          this._col === "brazostx" ||
          this._col === "jeffersonla" ||
          this._col === "qhrqueensland" ||
          this._col === "chartrespostcards" ||
          this._col === "rigisri" ||
          this._col === "taipeiaerials" ||
          this._col === "nashvilletn" ||
          this._col === "capetownaerials" ||
          this._col === "marlboroughnz" ||
          this._col === "puertoricoaerials" ||
          this._col === "qldstatearchives" ||
          this._col === "naumannpostcards" ||
          this._col === "eastridinguk" ||
          this._col === "waterarchives" ||
          this._col === "ignfrance" ||
          this._col === "spainpnoa" ||
          this._col === "swisstopo46" ||
          this._col === "cataloniaicgc" ||
          this._col === "kingcowa" ||
          this._col === "njcoastal20" ||
          this._col === "pasdapa" ||
          this._col === "boulderco" ||
          this._col === "hillsb38" ||
          this._col === "powerhouseau" ||
          this._col === "warsawaerials" ||
          this._col === "helsinkiaerials" ||
          this._col === "berlin1928" ||
          this._col === "czechia1950s" ||
          this._col === "tuscany1954" ||
          this._col === "luxembourg67" ||
          this._col === "ohiolakeerie" ||
          this._col === "saopaulo2004" ||
          this._col === "lombardy1954" ||
          this._col === "italypostcards" ||
          this._col === "vorarlbergaerials" ||
          this._col === "nrwaerials" ||
          this._col === "emiliaaerials" ||
          this._col === "ottawaaerials" ||
          this._col === "bogotaaerials" ||
          this._col === "bavariaaerials" ||
          this._col === "vermontaerials" ||
          this._col === "nysgisaerials" ||
          this._col === "francepostcards" ||
          this._col === "belgiumpostcards" ||
          this._col === "gsijapanaerials" ||
          this._col === "viennaaerials" ||
          this._col === "sydney1943" ||
          this._col === "portugal1995" ||
          this._col === "torontoaerials" ||
          this._col === "southtyrolaerials" ||
          this._col === "minnesotaaerials" ||
          this._col === "virginia2002" ||
          this._col === "ukpostcards" ||
          this._col === "bnfgallica" ||
          this._col === "coronaatlas" ||
          this._col === "cyprusaerials" ||
          this._col === "sloveniaaerials" ||
          this._col === "taiwancorona" ||
          this._col === "lazioaerials" ||
          this._col === "navarraaerials" ||
          this._col === "balearicsaerials" ||
          this._col === "portlandaerials" ||
          this._col === "germanypostcards" ||
          this._col === "slsaustralia" ||
          this._col === "leodis" ||
          this._col === "britainfromabove" ||
          this._col === "tuckdbpostcards" ||
          this._col === "whatwashere" ||
          this._col === "kypworcester" ||
          this._col === "hongkongaerials" ||
          this._col === "flandersortho" ||
          this._col === "brandenburg1953" ||
          this._col === "polandgeoportal" ||
          this._col === "massgis" ||
          this._col === "cantabriaaerials" ||
          this._col === "alsaceaerials" ||
          this._col === "dcgisaerials" ||
          this._col === "murciaaerials" ||
          this._col === "brnoaerials" ||
          this._col === "lancashireaerials" ||
          this._col === "taiwanaerials" ||
          this._col === "burnabyaerials" ||
          this._col === "puglia1997" ||
          this._col === "uruguay1966" ||
          this._col === "bwaerials" ||
          this._col === "cuzkczechia" ||
          this._col === "sandiegoaerials" ||
          this._col === "aucklandaerials" ||
          this._col === "estoniaaerials" ||
          this._col === "maricopaaerials" ||
          this._col === "durbanaerials" ||
          this._col === "adelaidearchives" ||
          this._col === "craigaura" ||
          this._col === "frenchantilles" ||
          this._col === "bermudaaerials" ||
          this._col === "sjplarbuckle" ||
          this._col === "sjplpostcards" ||
          this._col === "bancrofteqf1906" ||
          this._col === "bancroftpostcards" ||
          this._col === "uscchs" ||
          this._col === "leowehrli" ||
          this._col === "timeatlaspostcards" ||
          this._col === "lyongadagne" ||
          this._col === "schwarzenbach" ||
          this._col === "mittelholzer" ||
          this._col === "kitlv" ||
          this._col === "matson" ||
          this._col === "nacpoland" ||
          this._col === "tropenmuseum" ||
          this._col === "margolies" ||
          this._col === "utrechtsarchief" ||
          this._col === "mppfrance" ||
          this._col === "bundesarchiv" ||
          this._col === "ethfriedli" ||
          this._col === "kingstonaerials" ||
          this._col === "nswhape" ||
          this._col === "canterburyaerials") &&
        this.description
      ) {
        const place = this.description.split(" · ")[0].trim();
        if (place) return place;
      }
      const a = externalArchiveMeta.get(this._col);
      return getLocationLabel(this._col, this.lat, this.lng, a && a.city);
    }

    _rule() {
      const a = externalArchiveMeta.get(this._col);
      const rules = (a && a.urlRules) || {};
      return rules[this._r || "default"] || rules.default || {};
    }

    get url() {
      const r = this._rule();
      return fillArchiveTemplate(r.preview || r.thumb, this.filename, this.catalogId);
    }

    get fullUrl() {
      const r = this._rule();
      return fillArchiveTemplate(r.full || r.preview || r.thumb, this.filename, this.catalogId);
    }

    get pageUrl() {
      const a = externalArchiveMeta.get(this._col);
      if (this._pt) {
        if (/^https?:\/\//i.test(this._pt)) return this._pt;
        if (a && a.pageTemplate) {
          return a.pageTemplate.replace(/\{p\}/g, this._pt).replace(/\{id\}/g, this.catalogId);
        }
      }
      return (
        fillArchiveTemplate(this._rule().page, this.filename, this.catalogId) ||
        (a && a.sourceUrl) ||
        ""
      );
    }
  }

  function getArchivePageLabel(col) {
    switch (col) {
      case "opensfhistory": return "OpenSFHistory Page";
      case "oldsf": return "OldSF Page";
      case "oldphilly": return "PhillyHistory Record";
      case "oldnyc": return "NYPL / OldNYC Record";
      case "oldto": return "Toronto Archives Record";
      case "oldams": return "Stadsarchief Record";
      case "yesterdays": return "Yesterdays.today Page";
      case "smapshot": return "sMapshot 3D View";
      case "oldperth": return "OldPerth / SLWA Page";
      case "imaginerio": return "imagineRio Atlas";
      case "smvk": return "Kringla / SMVK Record";
      case "pastvu": return "PastVu Photo Page";
      case "photogrammar": return "Library of Congress Record";
      case "fortepan": return "Fortepan Photo Page";
      case "curatescape": return "Curatescape Story Page";
      case "dimu": return "DigitaltMuseum Record";
      case "europeana": return "Europeana Record";
      case "slvcua": return "State Library Victoria Viewer";
      case "ecan": return "Canterbury Maps Portal";
      case "ourtownstories": return "Our Town Stories Page";
      case "saintmaur": return "Saint-Maur Open Data";
      case "albertkahn": return "Albert-Kahn Open Data";
      case "portadelaide": return "PAE Local History Flickr";
      case "archivalidaho": return "U of Idaho Digital Page";
      case "digitalcommonwealth": return "Digital Commonwealth Record";
      case "ajapaik": return "Ajapaik Photo Page";
      case "kypbristol": return "Know Your Place Bristol";
      case "kypwest": return "Know Your Place West";
      case "layersoflondon": return "Layers of London Record";
      case "stockholmskallan": return "Stockholmskällan Record";
      case "habshaer": return "HABS/HAER/HALS Commons Record";
      case "loccommons": return "LOC / Wikimedia Commons Record";
      case "germanarchives": return "Bundesarchiv / Fotothek Record";
      case "hautsdeseine": return "Hauts-de-Seine Open Data";
      case "fondspochard": return "Fonds Pochard Open Data";
      case "floridaaerials": return "UFDC Aerial Viewer";
      case "retrolens": return "Retrolens NZ Portal";
      case "natlibnz": return "National Library NZ";
      case "geographhistoric": return "Geograph / Commons";
      case "montrealaerials": return "Montréal Open Data";
      case "romaniapostcards": return "Europeana / INP";
      case "gaaerials": return "Geoscience Australia";
      case "rcenetherlands": return "Europeana / RCE";
      case "cuboulder": return "CU Boulder LUNA";
      case "veriamacedonia": return "Europeana / Veria";
      case "naraarchives": return "NARA / Commons";
      case "seattlearchives": return "Seattle / Commons";
      case "nliireland": return "NLI Ireland / Commons";
      case "danmarkluftfoto": return "Royal Danish Library";
      case "akonpostcards": return "ÖNB AKON Postcard";
      case "helsinkimuseum": return "Helsinki Museum / Commons";
      case "athensmuseum": return "Europeana / Athens Museum";
      case "swedenheritage": return "RAÄ Sweden / Commons";
      case "saaerials": return "South Australia Aerials";
      case "ontarioair": return "Western Libraries Ontario";
      case "quabbin": return "MA DCR / Digital Commonwealth";
      case "kyotopostcards": return "Kyoto Univ. Postcard DB";
      case "dijonpostcards": return "Archives de Dijon Map";
      case "tasmaniaaerials": return "Land Tasmania LISTmap";
      case "francemh": return "POP Mémoire (France)";
      case "aomoriarchive": return "Aomori Digital Archive";
      case "huntsvilleal": return "City of Huntsville Archives";
      case "slqqueensland": return "State Library QLD / Commons";
      case "maineaerials": return "DigitalMaine / MGS Record";
      case "tichnorpostcards": return "Boston Public Library / DC";
      case "basqueaerials": return "geoEuskadi Fototeca";
      case "brucksohn": return "Brück & Sohn / Commons";
      case "tekniskamuseet": return "Tekniska museet / Commons";
      case "ndaerials": return "North Dakota GIS Hub";
      case "delawareaerials": return "Delaware FirstMap";
      case "canterburyflood": return "Canterbury Maps (ECan)";
      case "fairfaxaerials": return "Fairfax County Historic Imagery";
      case "wishoreline": return "Wisconsin Shoreline Viewer";
      case "fergussonindia": return "Boston Public Library / DC";
      case "montanaaerials": return "Montana DNRC Imagery";
      case "southlandnz": return "Environment Southland Maps";
      case "guilfordaerials": return "Guilford County GIS";
      case "wisconsin1930s": return "Wisconsin WHAIFinder";
      case "laccanada": return "Library & Archives Canada";
      case "hawaiiaerials": return "Hawaii Statewide GIS";
      case "nationaalarchief": return "Nationaal Archief / Commons";
      case "loudounaerials": return "Loudoun County LOGIS";
      case "arkansasaerials": return "Arkansas GIS Office";
      case "alaskaahap": return "USDA NRCS Alaska AHAP";
      case "connecticutaerials": return "Connecticut ECO / MAGIC";
      case "oregonaerials": return "Oregon Explorer / OSU";
      case "dakotamnaerials": return "Dakota County MN GIS";
      case "floridamemory": return "Florida Memory / Commons";
      case "anmmaustralia": return "Australian Maritime Museum";
      case "bulgariaarchives": return "Bulgarian State Archives";
      case "quedenfeldt": return "ULB Düsseldorf / Commons";
      case "umbriaaerials": return "Regione Umbria SIAT";
      case "oaklandmiaerials": return "Oakland County GIS";
      case "annearundelaerials": return "Anne Arundel County GIS";
      case "montgomerymdaerials": return "Montgomery County GeoHub";
      case "pinellasaerials": return "Pinellas County EGIS";
      case "henricoaerials": return "Henrico County GIS";
      case "oregonprdaerials": return "Oregon Parks & Recreation";
      case "browncountywi": return "Brown County WI GIS";
      case "swfwmdaerials": return "SWFWMD Open Data";
      case "santaclara1995": return "Santa Clara County GIS";
      case "nlwwales": return "National Library of Wales";
      case "fondstrutat": return "Bibliothèque de Toulouse";
      case "kansasaerials": return "Kansas GIS (DASC / KGS)";
      case "idahoaerials": return "INSIDE Idaho / U of I Library";
      case "montana1990s": return "Montana State Library GIS";
      case "raleighnc": return "City of Raleigh Open GIS";
      case "mississaugaaerials": return "City of Mississauga Open Data";
      case "stlouismn1939": return "St. Louis County MN GIS";
      case "washingtonaerials": return "Washington WaTech GIS";
      case "carvermnaerials": return "Carver County MN GIS";
      case "uvaalbemarle": return "UVA Library Geospatial Portal";
      case "willcountyil": return "Will County IL GIS";
      case "slnsw": return "State Library of NSW / Commons";
      case "orleansarchives": return "Archives d’Orléans Métropole";
      case "lavalquebec": return "Université Laval Library / Commons";
      case "trondheimarchives": return "Trondheim byarkiv / Commons";
      case "catalunyadigital": return "Memòria Digital de Catalunya";
      case "uknationalarchives": return "The National Archives (UK)";
      case "hastingsontario": return "Belleville & Hastings Archives";
      case "nasjonalbibno": return "Nasjonalbiblioteket (Norway)";
      case "linzamrhein": return "Stadtarchiv Linz am Rhein";
      case "banqquebec": return "BAnQ Québec / Commons";
      case "alkmaararchief": return "Regionaal Archief Alkmaar";
      case "uwlibraries": return "UW Libraries / Commons";
      case "maineolibrary": return "Maine GeoLibrary GIS";
      case "baltimoreaerials": return "Baltimore County MD GIS";
      case "austinaerials": return "City of Austin Open GIS";
      case "buncombeaerials": return "Buncombe County NC GIS";
      case "yukonaerials": return "Government of Yukon Geomatics";
      case "sonomaaerials": return "Sonoma County CA GIS";
      case "whaifinder": return "UW-Madison WHAIFinder";
      case "miamidadeaerials": return "Miami-Dade County Open GIS";
      case "isgsillinois": return "ISGS Illinois Clearinghouse";
      case "thurstonaerials": return "Thurston County GeoData";
      case "elpasoaerials": return "City of El Paso Open GIS";
      case "rockcountywi": return "Rock County WI GIS";
      case "deserontoarchives": return "Deseronto Archives / Commons";
      case "bramptonaerials": return "City of Brampton GeoHub";
      case "landesarchivbw": return "Landesarchiv Baden-Württemberg";
      case "texastsla": return "Texas State Archives / Commons";
      case "niagaraaerials": return "Niagara Region Open GIS";
      case "paolomonti": return "BEIC Fondo Paolo Monti / Commons";
      case "victoriabc": return "City of Victoria Archives";
      case "cornelllibrary": return "Cornell University Library / Commons";
      case "bopnzaerials": return "Bay of Plenty Regional Council GIS";
      case "ontariony": return "Ontario County NY OnCOR GIS";
      case "leonflaerials": return "Tallahassee–Leon County GIS";
      case "nconemapaerials": return "NC OneMap Open GIS";
      case "iowaaerials": return "Iowa State University GIS";
      case "walloniaaerials": return "Géoportail de la Wallonie (SPW)";
      case "montgomeryhp": return "Montgomery Planning Historic Preservation";
      case "greenvillesc": return "Greenville County SC Open GIS";
      case "lincolnne": return "Lincoln & Lancaster County GIS";
      case "brazostx": return "City of Bryan & Brazos County GIS";
      case "jeffersonla": return "Jefferson Parish Open GIS";
      case "qhrqueensland": return "Queensland Heritage Register / Commons";
      case "chartrespostcards": return "Chartres Métropole Archives";
      case "rigisri": return "Rhode Island GIS (RIGIS)";
      case "taipeiaerials": return "Taipei City HistoryGIS";
      case "nashvilletn": return "Metro Nashville Open GIS";
      case "capetownaerials": return "City of Cape Town Corporate GIS";
      case "marlboroughnz": return "Marlborough Smart Maps GIS";
      case "puertoricoaerials": return "USDA NRCS Geospatial Gateway";
      case "qldstatearchives": return "Queensland State Archives / Commons";
      case "naumannpostcards": return "Holger Naumann Collection / Commons";
      case "eastridinguk": return "East Riding Archives / Commons";
      case "waterarchives": return "CSU Water Archives / Commons";
      case "ignfrance": return "IGN France Géoplateforme";
      case "spainpnoa": return "IGN Spain (PNOA Histórico)";
      case "swisstopo46": return "swisstopo (geo.admin.ch)";
      case "cataloniaicgc": return "ICGC Catalonia Open GIS";
      case "kingcowa": return "King County GIS Center";
      case "njcoastal20": return "New Jersey Office of GIS (NJGIN)";
      case "pasdapa": return "PASDA / Penn State Open GIS";
      case "boulderco": return "Boulder County Open GIS";
      case "hillsb38": return "Hillsborough County Open GIS";
      case "powerhouseau": return "Powerhouse Museum (MAAS) / Commons";
      case "warsawaerials": return "City of Warsaw GIS";
      case "helsinkiaerials": return "City of Helsinki Open Data";
      case "berlin1928": return "Geoportal Berlin";
      case "czechia1950s": return "CENIA Czechia Open GIS";
      case "tuscany1954": return "Regione Toscana (Geoscopio)";
      case "luxembourg67": return "Géoportail Luxembourg (ACT)";
      case "ohiolakeerie": return "Ohio DNR Coastal Management";
      case "saopaulo2004": return "GeoSampa (São Paulo)";
      case "lombardy1954": return "Regione Lombardia (Geoportale)";
      case "italypostcards": return "Wikimedia Commons Vintage Postcards";
      case "vorarlbergaerials": return "Land Vorarlberg VoGIS";
      case "nrwaerials": return "Geobasis NRW OpenGeodata";
      case "emiliaaerials": return "Regione Emilia-Romagna Geoportale";
      case "ottawaaerials": return "City of Ottawa (GeoOttawa)";
      case "bogotaaerials": return "IDECA Catastro Bogotá";
      case "bavariaaerials": return "Bavaria Open Data (LDBV)";
      case "vermontaerials": return "Vermont VCGI Open Geodata";
      case "nysgisaerials": return "New York State ITS GIS";
      case "francepostcards": return "Wikimedia Commons Vintage Postcards";
      case "belgiumpostcards": return "Wikimedia Commons Vintage Postcards";
      case "gsijapanaerials": return "GSI Japan Open Maps";
      case "viennaaerials": return "City of Vienna Open Data";
      case "sydney1943": return "NSW Spatial Services SIX Maps";
      case "portugal1995": return "DGT Portugal Open Data";
      case "torontoaerials": return "City of Toronto Open Data";
      case "southtyrolaerials": return "South Tyrol Geoportal";
      case "minnesotaaerials": return "Minnesota MnGeo WMS";
      case "virginia2002": return "Virginia VGIN Open GIS";
      case "ukpostcards": return "Wikimedia Commons Vintage Postcards";
      case "bnfgallica": return "BnF / Gallica (Wikimedia Commons)";
      case "coronaatlas": return "CORONA Atlas (CAST Univ. of Arkansas)";
      case "cyprusaerials": return "Cyprus DLS Open Data Portal";
      case "sloveniaaerials": return "Slovenia GURS e-Prostor";
      case "taiwancorona": return "Academia Sinica Taiwan GIS";
      case "lazioaerials": return "Regione Lazio Geoportale";
      case "navarraaerials": return "Navarra IDENA / SITNA";
      case "balearicsaerials": return "Balearic Islands IDEIB";
      case "portlandaerials": return "PortlandMaps Open Data";
      case "germanypostcards": return "Wikimedia Commons Vintage Postcards";
      case "slsaustralia": return "State Library of South Australia (Commons)";
      case "leodis": return "Leodis (Leeds Libraries / Wetherby)";
      case "britainfromabove": return "Britain From Above (Aerofilms)";
      case "tuckdbpostcards": return "TuckDB Postcards (Raphael Tuck)";
      case "whatwashere": return "What Was Here? (East Riding & York)";
      case "kypworcester": return "Know Your Place (Worcester)";
      case "hongkongaerials": return "HK GeoTiles (Lands Dept.)";
      case "flandersortho": return "Digitaal Vlaanderen (Geopunt)";
      case "brandenburg1953": return "GeoBasis-BB (LGB Brandenburg)";
      case "polandgeoportal": return "Poland Geoportal (GUGiK)";
      case "massgis": return "MassGIS Open Data";
      case "cantabriaaerials": return "Mapas Cantabria (INSPIRE)";
      case "alsaceaerials": return "DataGrandEst / CIGAL";
      case "dcgisaerials": return "Open Data DC (DC GIS)";
      case "murciaaerials": return "SitMurcia / Cartomur (CC BY 4.0)";
      case "brnoaerials": return "GIS města Brna (Historická ortofota)";
      case "lancashireaerials": return "Lancashire Heritage Mapping";
      case "taiwanaerials": return "Academia Sinica Taiwan GIS";
      case "burnabyaerials": return "City of Burnaby GIS (BurnabyMap)";
      case "puglia1997": return "SIT Regione Puglia";
      case "uruguay1966": return "IDE Uruguay (Visualizador IGM)";
      case "bwaerials": return "LGL Baden-Württemberg Open Data";
      case "cuzkczechia": return "ČÚZK Geoportal Czechia (CC BY 4.0)";
      case "sandiegoaerials": return "County of San Diego GIS (LUEG)";
      case "aucklandaerials": return "Auckland Council GeoMaps (CC BY 4.0)";
      case "estoniaaerials": return "Estonian Land Board (Maa-amet)";
      case "maricopaaerials": return "Maricopa County GIS Historical Aerials";
      case "durbanaerials": return "eThekwini Corporate GIS ImageServer";
      case "adelaidearchives": return "City of Adelaide Open Data (CC BY)";
      case "craigaura": return "CRAIG Open Data (Licence Ouverte)";
      case "frenchantilles": return "IGN France Remonter le Temps (Licence Ouverte)";
      case "bermudaaerials": return "Government of Bermuda GIS Portal";
      case "sjplarbuckle":
      case "sjplpostcards": return "SJPL Record";
      case "bancrofteqf1906":
      case "bancroftpostcards": return "Bancroft Record";
      case "uscchs": return "USC CHS (Commons)";
      case "leowehrli": return "ETH-Bibliothek (Commons)";
      case "timeatlaspostcards": return "Europeana / TimeAtlas";
      case "lyongadagne": return "Musée Gadagne / GrandLyon";
      case "schwarzenbach": return "Swiss National Library (Commons)";
      case "mittelholzer": return "ETH-Bibliothek (Commons)";
      case "kitlv": return "KITLV / Leiden (Commons)";
      case "matson": return "LOC Matson (Commons)";
      case "nacpoland": return "NAC Poland (Commons)";
      case "tropenmuseum": return "Tropenmuseum (Commons)";
      case "margolies": return "LOC Margolies (Commons)";
      case "utrechtsarchief": return "Het Utrechts Archief (Commons)";
      case "mppfrance": return "MPP French Heritage (Commons)";
      case "bundesarchiv": return "Bundesarchiv (Commons)";
      case "ethfriedli": return "ETH-Bibliothek Friedli (Commons)";
      case "kingstonaerials": return "City of Kingston GIS Open Data";
      case "nswhape": return "NSW Spatial Services (CC BY 4.0)";
      case "canterburyaerials": return "Canterbury Maps Open Data (CC BY 4.0)";
      default: return "Library Record";
    }
  }

  function getLocationLabel(slug, lat, lng, fallbackCity) {
    if (slug === "opensfhistory") {
      const inSf = lat >= 37.65 && lat <= 37.85 && lng >= -122.55 && lng <= -122.35;
      return inSf ? "San Francisco, CA" : "California (OpenSFHistory)";
    }
    if (slug === "yesterdays") {
      if (lat >= 33.0 && lat <= 35.0 && lng >= -118.5 && lng <= -116.0) return "Inland Empire, CA";
      if (lat >= 37.85 && lat <= 38.25 && lng >= -78.75 && lng <= -78.25) return "Charlottesville, VA";
      if (lat >= 37.2 && lat <= 37.85 && lng >= -77.9 && lng <= -77.1) return "Richmond, VA";
      return fallbackCity || "Virginia & California (Yesterdays)";
    }
    if (slug === "smapshot") {
      if (lat >= 49.4 && lat <= 50.2 && lng >= 5.7 && lng <= 6.6) return "Luxembourg";
      if (lat >= 48.0 && lng >= 7.5 && lng <= 11.5) return "Germany (sMapshot)";
      if (lat >= 47.0 && lng >= 10.6 && lng <= 17.2) return "Austria (sMapshot)";
      if (lat >= 45.8 && lat <= 47.9 && lng >= 5.9 && lng <= 10.6) return "Switzerland & Alps";
      return fallbackCity || "Europe (sMapshot)";
    }
    if (slug === "smvk") {
      if (lat >= 55.0 && lat <= 69.5 && lng >= 10.5 && lng <= 24.5) return "Sweden (SMVK)";
      if (lat >= 18.0 && lat <= 54.0 && lng >= 73.0 && lng <= 135.0) return "China & East Asia (SMVK)";
      if (lat >= 24.0 && lat <= 46.0 && lng >= 122.0 && lng <= 146.0) return "Japan (SMVK)";
      if (lat >= -35.0 && lat <= 37.0 && lng >= -18.0 && lng <= 52.0) return "Africa (SMVK)";
      return fallbackCity || "World Culture Museums (SMVK)";
    }
    if (slug === "pastvu") {
      if (lat >= 51.2 && lat <= 51.8 && lng >= -0.6 && lng <= 0.3) return "London, UK (PastVu)";
      if (lat >= 48.6 && lat <= 49.1 && lng >= 2.0 && lng <= 2.7) return "Paris, France (PastVu)";
      if (lat >= 52.3 && lat <= 52.7 && lng >= 13.0 && lng <= 13.8) return "Berlin, Germany (PastVu)";
      if (lat >= 49.9 && lat <= 50.3 && lng >= 14.2 && lng <= 14.7) return "Prague, Czechia (PastVu)";
      if (lat >= 41.7 && lat <= 42.1 && lng >= 12.2 && lng <= 12.7) return "Rome, Italy (PastVu)";
      if (lat >= 48.0 && lat <= 48.4 && lng >= 16.1 && lng <= 16.6) return "Vienna, Austria (PastVu)";
      if (lat >= 41.6 && lat <= 42.1 && lng >= -88.0 && lng <= -87.4) return "Chicago, IL (PastVu)";
      if (lat >= 33.7 && lat <= 34.4 && lng >= -118.7 && lng <= -117.9) return "Los Angeles, CA (PastVu)";
      if (lat >= 35.4 && lat <= 35.9 && lng >= 139.3 && lng <= 140.0) return "Tokyo, Japan (PastVu)";
      return fallbackCity || "World Cities (PastVu)";
    }
    if (slug === "fortepan") {
      if (lat >= 47.34 && lat <= 47.62 && lng >= 18.9 && lng <= 19.34) return "Budapest, Hungary (Fortepan)";
      return "Hungary (Fortepan)";
    }
    return fallbackCity || "Historical Archive";
  }

  const albumTitleBySlug = new Map(
    (Array.isArray(data.albums) ? data.albums : []).map((a) => [a.slug, a.title || a.shortTitle || a.slug])
  );
  const allPhotos = (data.photos || []).slice();
  const seenIds = new Set();
  for (const p of allPhotos) {
    seenIds.add(p.id);
    if (!p.url && p.baseUrl) p.url = p.baseUrl;
    if (!p.description && (p.notes || p.title)) p.description = p.notes || p.title;
    if (!p.date && (p.yearLabel || p.year)) p.date = p.yearLabel || String(p.year);
    const alb = String(p.album || "");
    if (alb.toLowerCase().includes("menlo")) p._col = "menlo-park";
    else p._col = "santa-cruz";
    if (albumTitleBySlug.has(alb)) p.album = albumTitleBySlug.get(alb);
  }

  let totalCatalogCount = Number(data.total || data.totalAlbumPhotos || allPhotos.length);

  if (sfData && Array.isArray(sfData.locations)) {
    externalArchiveMeta.set("opensfhistory", {
      slug: "opensfhistory",
      title: "OpenSFHistory — Western Neighborhoods Project",
      shortTitle: "OpenSFHistory",
      city: "San Francisco, CA",
      sourceUrl: `${SF_BASE_URL}/`,
      publisher: "Western Neighborhoods Project (501(c)(3) Nonprofit)",
      rights: SF_RIGHTS,
      urlRules: {
        default: {
          thumb: `${SF_BASE_URL}/Image/400/{v}`,
          preview: `${SF_BASE_URL}/Image/800/{v}`,
          full: `${SF_BASE_URL}/Download/{v}`,
          page: `${SF_BASE_URL}/Display/{v}`,
        },
      },
    });
    totalCatalogCount += Number(sfData.totalCatalogPhotos || sfData.geolocatedCount || 0);
    for (let li = 0; li < sfData.locations.length; li++) {
      const loc = sfData.locations[li];
      const lat = loc[0];
      const lng = loc[1];
      const items = loc[2];
      if (!Array.isArray(items) || items.length === 0) continue;

      for (let i = 0; i < items.length; i++) {
        const row = items[i];
        const filename = row[0];
        const id = `osfh:${filename}`;
        if (seenIds.has(id)) continue;
        seenIds.add(id);

        const title = row[1] || filename;
        const yearLabel = row[2] || "Undated";
        const notes = row[4] || "";
        const slashPos = filename.lastIndexOf("/");
        const baseName = slashPos >= 0 ? filename.slice(slashPos + 1) : filename;
        const catalogId = baseName.replace(/\.(jpg|jpeg|png|gif)$/i, "");

        allPhotos.push(
          new ExternalMapPhoto(
            "opensfhistory",
            filename,
            catalogId,
            lat,
            lng,
            title,
            notes,
            yearLabel,
            null,
            null
          )
        );
      }
    }
    sfData.locations = null;
  }

  const basePhotos = allPhotos;
  let archiveCacheVersion = "20261222c";
  const MAX_LOADED_EXTERNAL_PHOTOS = 260000;
  const LAZY_LOAD_MIN_ZOOM = 8;

  const colPhotoCounts = new Map();
  for (let i = 0; i < basePhotos.length; i++) {
    const c = basePhotos[i]._col;
    colPhotoCounts.set(c, (colPhotoCounts.get(c) || 0) + 1);
  }

  function addPhotoToGroupIndex(mapByCoord, groups, p) {
    const k = `${p.lat.toFixed(6)},${p.lng.toFixed(6)}`;
    let g = mapByCoord.get(k);
    if (!g) {
      const sinLat = Math.sin((p.lat * Math.PI) / 180);
      const wy = 256 * (0.5 - Math.log((1 + sinLat) / (1 - sinLat)) / (4 * Math.PI));
      const wx = 256 * ((p.lng + 180) / 360);
      g = {
        lat: p.lat,
        lng: p.lng,
        wx,
        wy,
        photos: [],
        hasAligned: false,
        col: p._col,
      };
      mapByCoord.set(k, g);
      groups.push(g);
    }
    g.photos.push(p);
    if (p._alignment) g.hasAligned = true;
  }

  // Lazy / on-demand external archive & spatial shard registry
  const manifestBySlug = new Map();
  const unitsBySlug = new Map(); // slug -> unitMeta[]
  const unitMetaById = new Map(); // unitId -> { id, slug, file, bbox, count, locs, sizeBytes }
  const loadedUnits = new Map(); // unitId -> { id, slug, photos, groups, photoCount, lastUsedAt }
  const loadingUnits = new Set();
  const failedUnits = new Set();
  const pendingUnitQueue = [];
  const pendingUnitSet = new Set();
  let overviewCells = [];
  let manifestTotalPhotos = 0;
  let manifestTotalLocations = 0;
  let manifestLoaded = false;
  let totalLoadedExternalPhotos = 0;
  let activeFetchWorkers = 0;
  let lazyLoadTimer = null;
  let lazyRefreshTimer = null;

  function bboxIntersects(bbox, south, west, north, east, spansWorld) {
    if (!bbox) return true;
    if (bbox[2] < south || bbox[0] > north) return false;
    if (spansWorld) return true;
    return bbox[3] >= west && bbox[1] <= east;
  }

  function hydrateArchiveUnit(unitId, arc) {
    if (!arc || !arc.slug || !Array.isArray(arc.locations)) return 0;
    if (loadedUnits.has(unitId)) {
      loadedUnits.get(unitId).lastUsedAt = Date.now();
      return 0;
    }
    const slug = arc.slug;
    loadedArchiveSlugs.add(slug);
    const rawLocations = arc.locations;
    const { locations: _dropLocations, ...arcMeta } = arc;
    if (!externalArchiveMeta.has(slug)) {
      externalArchiveMeta.set(slug, arcMeta);
    }
    if (!COLLECTION_META[slug]) {
      COLLECTION_META[slug] = {
        label: arcMeta.title || arcMeta.shortTitle || slug,
        center: arcMeta.center ? { lat: arcMeta.center[0], lng: arcMeta.center[1] } : { lat: 22.0, lng: 5.0 },
        zoom: arcMeta.zoom || 12,
      };
    }

    const photos = [];
    const mapByCoord = new Map();
    const groups = [];
    const seenInUnit = new Set();

    for (let li = 0; li < rawLocations.length; li++) {
      const loc = rawLocations[li];
      const lat = loc[0];
      const lng = loc[1];
      const items = loc[2];
      if (!Array.isArray(items) || items.length === 0) continue;

      for (let i = 0; i < items.length; i++) {
        const row = items[i];
        const pid = String(row[0]);
        if (seenInUnit.has(pid)) continue;
        seenInUnit.add(pid);

        const title = row[1] || pid;
        const yearLabel = row[2] || "Undated";
        const notes = row[4] || "";
        const imgKey = row[7] != null && row[7] !== "" ? String(row[7]) : pid;
        const ruleKey = row[8] || null;
        const pageToken = row[9] || null;

        const photo = new ExternalMapPhoto(
          slug,
          imgKey,
          pid,
          lat,
          lng,
          title,
          notes,
          yearLabel,
          ruleKey,
          pageToken
        );
        photos.push(photo);
        addPhotoToGroupIndex(mapByCoord, groups, photo);
      }
    }

    loadedUnits.set(unitId, {
      id: unitId,
      slug,
      photos,
      groups,
      photoCount: photos.length,
      lastUsedAt: Date.now(),
    });
    totalLoadedExternalPhotos += photos.length;
    return photos.length;
  }

  const rawAlignments = (alignmentsData && alignmentsData.byPhotoId) || {};
  const alignmentByPhotoId = new Map(Object.entries(rawAlignments));
  const alignmentByCatalogId = new Map(
    Object.values(rawAlignments)
      .filter((a) => a && a.catalogId && (!a.photoId || !seenIds.has(a.photoId)))
      .map((a) => [String(a.catalogId), a])
  );
  seenIds.clear();

  for (const p of allPhotos) {
    const ident = (p.info && p.info.identifier ? String(p.info.identifier) : null) || p.catalogId || null;
    const isSecondarySide = Boolean(p.info && Number(p.info.file_index) > 1);
    p._alignment =
      alignmentByPhotoId.get(p.id) ||
      (!isSecondarySide && ident ? alignmentByCatalogId.get(ident) : null) ||
      null;
  }

  const alignedPhotos = allPhotos.filter((p) => Boolean(p._alignment));
  const alignedCountEl = document.getElementById("aligned-count");
  if (alignedCountEl) alignedCountEl.textContent = String(alignedPhotos.length);

  document.getElementById("title").textContent = "Historical Photo Map";
  document.title = "Historical Photo Map — Global Archival Explorer";

  function getInfo(p) {
    if (p.info && typeof p.info === "object") return p.info;
    if (p._col === "opensfhistory") {
      return {
        title: p.title,
        description: p.description,
        date: p.date,
        coverage: p.locationName,
        identifier: p.catalogId,
        collection: "OpenSFHistory — Western Neighborhoods Project",
        source: "Courtesy of a Private Collector",
        publisher: "Western Neighborhoods Project (501(c)(3) Nonprofit)",
        citation: `OpenSFHistory / ${p.catalogId}`,
        rights: SF_RIGHTS,
        item_page_url: p.pageUrl,
        original_image_url: p.fullUrl,
      };
    }
    const arc = externalArchiveMeta.get(p._col);
    if (arc) {
      return {
        title: p.title,
        description: p.description,
        date: p.date,
        coverage: p.locationName,
        identifier: p.catalogId,
        collection: arc.title,
        publisher: arc.publisher,
        citation: `${arc.shortTitle} / ${p.catalogId}`,
        rights: arc.rights,
        item_page_url: p.pageUrl,
        original_image_url: p.fullUrl,
      };
    }
    return null;
  }

  // Image URL helpers (Google Photos accepts =wN; external archives supply direct CDN URLs)
  const sized = (p, w) => (p._ext ? p.url : `${p.url}=w${w}`);
  const fullImg = (p) => (p._ext ? p.fullUrl : `${p.url}=w2048-h2048`);
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const caption = (p) => (p.info && p.info.title) || p.title || p.description || "";

  // Format structured archival metadata if present on a photo.
  function renderInfoDetails(p) {
    const info = getInfo(p);
    if (!info || typeof info !== "object") {
      return caption(p) ? `<p class="cap">${esc(caption(p))}</p>` : "";
    }

    const parts = [];
    if (info.title) {
      parts.push(`<h3 class="info-title">${esc(info.title)}</h3>`);
    }
    if (info.description) {
      parts.push(`<p class="cap">${esc(info.description)}</p>`);
    }

    const fieldOrder = [
      ["date", "Date"],
      ["coverage", "Coverage"],
      ["creator", "Creator"],
      ["collection", "Collection"],
      ["subjects", "Subjects"],
      ["tags", "Tags"],
      ["relation", "Relation"],
      ["source", "Source"],
      ["publisher", "Publisher"],
      ["citation", "Citation"],
      ["type", "Type"],
      ["item_type", "Item Type"],
      ["original_format", "Original Format"],
      ["physical_dimensions", "Physical Dimensions"],
      ["dimensions", "Image Dimensions"],
      ["identifier", "Identifier"],
      ["item_id", "Item ID"],
      ["page", "Page"],
      ["location_confidence", "Location Confidence"],
      ["how_location_was_determined", "How Location Was Determined"],
      ["year_confidence", "Year Confidence"],
      ["how_year_was_determined", "How Year Was Determined"],
      ["rights", "Rights"],
    ];

    const shownKeys = new Set([
      "title",
      "description",
      "item_page_url",
      "original_image_url",
      "square_thumbnail_url",
      ...fieldOrder.map(([k]) => k),
    ]);

    const rows = [];
    const formatVal = (val) => {
      if (val === null || val === undefined || val === "") return "";
      if (Array.isArray(val)) {
        return esc(
          val
            .map((v) => (v && typeof v === "object" ? v.display || JSON.stringify(v) : String(v)))
            .join(", ")
        );
      }
      if (typeof val === "object") {
        if (val.display) return esc(val.display);
        return esc(JSON.stringify(val));
      }
      return esc(String(val));
    };

    for (const [key, label] of fieldOrder) {
      const formatted = formatVal(info[key]);
      if (formatted) {
        rows.push(`<div class="info-row"><dt>${esc(label)}</dt><dd>${formatted}</dd></div>`);
      }
    }

    for (const [key, val] of Object.entries(info)) {
      if (shownKeys.has(key)) continue;
      const formatted = formatVal(val);
      if (formatted) {
        const label = key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
        rows.push(`<div class="info-row"><dt>${esc(label)}</dt><dd>${formatted}</dd></div>`);
      }
    }

    if (rows.length) {
      parts.push(`<dl class="info-dl">${rows.join("")}</dl>`);
    }

    const isOsfh = p._col === "opensfhistory";
    const links = [];
    if (p._alignment && p._alignment.streetViewPanoUrl) {
      links.push(`<a href="${esc(p._alignment.streetViewPanoUrl)}" target="_blank" rel="noopener">Matched 360&deg; Street View &#8599;</a>`);
    }
    if (info.item_page_url) {
      links.push(`<a href="${esc(info.item_page_url)}" target="_blank" rel="noopener">${esc(getArchivePageLabel(p._col))} &#8599;</a>`);
    }
    if (info.original_image_url) {
      links.push(`<a href="${esc(info.original_image_url)}" target="_blank" rel="noopener">${isOsfh ? "Watermarked Copy" : "Original Image"} &#8599;</a>`);
    }
    if (links.length) {
      parts.push(`<div class="info-links">${links.join(" &middot; ")}</div>`);
    }

    return parts.join("");
  }

  // Group photos sharing exact coordinates into location records with precomputed Web Mercator world coords
  function buildGroupIndex(photoList) {
    const mapByCoord = new Map();
    const groups = [];
    for (let i = 0; i < photoList.length; i++) {
      addPhotoToGroupIndex(mapByCoord, groups, photoList[i]);
    }
    for (let i = 0; i < groups.length; i++) {
      const list = groups[i].photos;
      if (list.length > 1) {
        list.sort((a, b) => Number(Boolean(b._alignment)) - Number(Boolean(a._alignment)));
      }
    }
    return { mapByCoord, groups };
  }

  function buildGroups(photoList) {
    return buildGroupIndex(photoList).groups;
  }

  // Interactive Lightbox & Past-in-Present Street View State
  const lb = document.getElementById("lightbox");
  const lbTopbar = document.getElementById("lb-topbar");
  const lbModeTabs = document.getElementById("lb-mode-tabs");
  const lbPanoLink = document.getElementById("lb-pano-link");
  const lbPipStage = document.getElementById("lb-pip-stage");
  const lbPipCanvas = document.getElementById("lb-pip-canvas");
  const lbSvImg = document.getElementById("lb-sv-img");
  const lbInsetFrame = document.getElementById("lb-inset-frame");
  const lbInsetImg = document.getElementById("lb-inset-img");
  const lbWipeDivider = document.getElementById("lb-wipe-divider");
  const lbTagPast = document.getElementById("lb-tag-past");
  const lbTagNow = document.getElementById("lb-tag-now");
  const lbImg = document.getElementById("lb-img");
  const lbPipDock = document.getElementById("lb-pip-dock");
  const lbPipSlider = document.getElementById("lb-pip-slider");
  const lbPipVal = document.getElementById("lb-pip-val");
  const lbPresetNow = document.getElementById("lb-preset-now");
  const lbPresetGhost = document.getElementById("lb-preset-ghost");
  const lbPresetThen = document.getElementById("lb-preset-then");
  const lbFrameBtn = document.getElementById("lb-frame-btn");
  const lbCap = document.getElementById("lb-cap");
  const prev = lb.querySelector(".lb-prev"), next = lb.querySelector(".lb-next");

  let lbList = [], lbIdx = 0;
  let pipMode = "pip";
  let pipOpacity = 100;
  let pipWipe = 50;
  let pipFramed = false;

  function syncLbPip() {
    const p = lbList[lbIdx];
    const al = p && p._alignment;
    if (!al) {
      lbTopbar.hidden = true;
      lbPipStage.hidden = true;
      lbPipDock.hidden = true;
      lbImg.hidden = false;
      return;
    }

    lbTopbar.hidden = false;
    lbPanoLink.href = al.streetViewPanoUrl;

    lbModeTabs.querySelectorAll(".lb-mode-btn").forEach((btn) => {
      const active = btn.dataset.mode === pipMode;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    if (pipMode === "original") {
      lbPipStage.hidden = true;
      lbPipDock.hidden = true;
      lbImg.hidden = false;
      return;
    }

    lbImg.hidden = true;
    lbPipStage.hidden = false;
    lbPipDock.hidden = false;

    lbInsetFrame.classList.toggle("framed", pipFramed);
    lbFrameBtn.setAttribute("aria-pressed", pipFramed ? "true" : "false");
    lbFrameBtn.classList.toggle("active", pipFramed);

    const isWipe = pipMode === "wipe";
    lbPipCanvas.classList.toggle("wipe-mode", isWipe);
    lbWipeDivider.hidden = !isWipe;

    if (isWipe) {
      const w = Math.max(0, Math.min(100, pipWipe));
      lbInsetImg.style.opacity = "1";
      lbPipCanvas.style.setProperty("--wipe-frac", (w / 100).toFixed(4));
      lbPipCanvas.style.setProperty("--wipe-pct", `${w.toFixed(2)}%`);
      lbWipeDivider.setAttribute("aria-valuenow", String(Math.round(w)));
      lbPipSlider.value = String(Math.round(w));
      lbPipVal.textContent = `${Math.round(w)}%`;
      lbPresetNow.classList.toggle("active", Math.round(w) === 0);
      lbPresetGhost.classList.toggle("active", Math.round(w) === 50);
      lbPresetGhost.textContent = "50%";
      lbPresetThen.classList.toggle("active", Math.round(w) === 100);
    } else {
      const o = Math.max(0, Math.min(100, pipOpacity));
      lbInsetImg.style.opacity = (o / 100).toFixed(3);
      lbPipSlider.value = String(Math.round(o));
      lbPipVal.textContent = `${Math.round(o)}%`;
      lbPresetNow.classList.toggle("active", Math.round(o) === 0);
      lbPresetGhost.classList.toggle("active", Math.round(o) === 55);
      lbPresetGhost.textContent = "55%";
      lbPresetThen.classList.toggle("active", Math.round(o) === 100);
    }
  }

  function showLb() {
    const p = lbList[lbIdx];
    lbImg.src = fullImg(p);
    lbImg.alt = caption(p);

    const al = p._alignment;
    if (al) {
      const svSrc = dataUrl(al.svImage);
      if (lbSvImg.getAttribute("src") !== svSrc) {
        lbSvImg.src = svSrc;
      }
      lbInsetImg.src = dataUrl(al.insetImage);
      lbPipCanvas.style.setProperty("--inset-left", `${al.rectPct.left}%`);
      lbPipCanvas.style.setProperty("--inset-top", `${al.rectPct.top}%`);
      lbPipCanvas.style.setProperty("--inset-width", `${al.rectPct.width}%`);
      lbPipCanvas.style.setProperty("--inset-height", `${al.rectPct.height}%`);
      lbTagPast.textContent = al.historicalLabel || "Archival";
      lbTagNow.textContent = al.modernLabel || "Street View";
    }
    syncLbPip();

    const info = getInfo(p);
    let baseCap =
      info && (info.title || info.description)
        ? [info.title, info.date && p._ext ? `(${info.date})` : "", info.description]
            .filter(Boolean)
            .join(" — ")
        : caption(p);
    if (p._ext && info && info.citation) {
      baseCap = `${baseCap}  [${info.citation}]`;
    }
    lbCap.textContent = al
      ? `${baseCap}  [${al.inliers} LoFTR inliers · ${al.reprojErrorPx} px Street View registration]`
      : baseCap;

    prev.hidden = lbIdx === 0;
    next.hidden = lbIdx === lbList.length - 1;
  }

  function openLightbox(list, i, preferredMode) {
    lbList = list;
    lbIdx = i;
    if (preferredMode) {
      pipMode = preferredMode;
    } else if (list[i] && list[i]._alignment && pipMode === "original") {
      pipMode = "pip";
    }
    showLb();
    lb.hidden = false;
  }

  const closeLb = () => { lb.hidden = true; lbImg.src = ""; };
  lb.querySelector(".lb-close").onclick = closeLb;
  prev.onclick = (e) => { e.stopPropagation(); if (lbIdx > 0) { lbIdx--; showLb(); } };
  next.onclick = (e) => { e.stopPropagation(); if (lbIdx < lbList.length - 1) { lbIdx++; showLb(); } };
  lb.addEventListener("click", (e) => { if (e.target === lb) closeLb(); });

  lbModeTabs.addEventListener("click", (e) => {
    const btn = e.target.closest(".lb-mode-btn");
    if (!btn || !btn.dataset.mode) return;
    pipMode = btn.dataset.mode;
    syncLbPip();
  });

  lbPipSlider.addEventListener("input", (e) => {
    const v = Number(e.target.value);
    if (pipMode === "wipe") pipWipe = v;
    else pipOpacity = v;
    syncLbPip();
  });

  lbPresetNow.onclick = () => { if (pipMode === "wipe") pipWipe = 0; else pipOpacity = 0; syncLbPip(); };
  lbPresetGhost.onclick = () => { if (pipMode === "wipe") pipWipe = 50; else pipOpacity = 55; syncLbPip(); };
  lbPresetThen.onclick = () => { if (pipMode === "wipe") pipWipe = 100; else pipOpacity = 100; syncLbPip(); };
  lbFrameBtn.onclick = () => { pipFramed = !pipFramed; syncLbPip(); };

  let draggingWipe = false;
  const setWipeFromPointer = (clientX) => {
    const rect = lbInsetFrame.getBoundingClientRect();
    if (rect.width <= 0) return;
    pipWipe = Math.max(0, Math.min(100, ((clientX - rect.left) / rect.width) * 100));
    syncLbPip();
  };
  lbPipCanvas.addEventListener("pointerdown", (e) => {
    if (pipMode !== "wipe") return;
    draggingWipe = true;
    if (lbPipCanvas.setPointerCapture) {
      try { lbPipCanvas.setPointerCapture(e.pointerId); } catch (_) {}
    }
    setWipeFromPointer(e.clientX);
  });
  lbPipCanvas.addEventListener("pointermove", (e) => {
    if (!draggingWipe || pipMode !== "wipe") return;
    setWipeFromPointer(e.clientX);
  });
  lbPipCanvas.addEventListener("pointerup", () => { draggingWipe = false; });
  lbPipCanvas.addEventListener("pointercancel", () => { draggingWipe = false; });

  document.addEventListener("keydown", (e) => {
    if (lb.hidden) return;
    if (e.target && e.target.matches("input, textarea, select")) return;
    if (e.key === "Escape") closeLb();
    if (e.key === "ArrowLeft" && lbIdx > 0) { lbIdx--; showLb(); }
    if (e.key === "ArrowRight" && lbIdx < lbList.length - 1) { lbIdx++; showLb(); }
  });

  const showcaseBtn = document.getElementById("open-showcase-btn");
  if (showcaseBtn) {
    showcaseBtn.addEventListener("click", () => {
      if (alignedPhotos.length > 0) {
        openLightbox(alignedPhotos, 0, "pip");
      }
    });
  }

  // Filter state
  let selectedCol = "all";
  let showingAlignedOnly = false;
  let archivesStillLoading = 0;
  const baseGroupsIndex = buildGroupIndex(basePhotos);
  const baseGroups = baseGroupsIndex.groups;
  let activeGroups = baseGroups;

  const statsEl = document.getElementById("stats");
  const colSelectEl = document.getElementById("collection-select");
  const filterAlignedBtn = document.getElementById("filter-aligned-btn");

  function getAtlasTotalPhotos() {
    return basePhotos.length + manifestTotalPhotos;
  }

  function getAtlasTotalLocations() {
    return baseGroups.length + manifestTotalLocations;
  }

  function updateDropdownCounts() {
    if (!colSelectEl) return;
    let counts;
    let poolLen;
    if (showingAlignedOnly) {
      counts = new Map();
      poolLen = alignedPhotos.length;
      for (let i = 0; i < alignedPhotos.length; i++) {
        const c = alignedPhotos[i]._col;
        counts.set(c, (counts.get(c) || 0) + 1);
      }
    } else {
      counts = colPhotoCounts;
      poolLen = getAtlasTotalPhotos();
    }
    for (let i = 0; i < colSelectEl.options.length; i++) {
      const opt = colSelectEl.options[i];
      const slug = opt.value;
      const meta = COLLECTION_META[slug];
      const base = (meta && meta.label) || slug;
      if (slug === "all") {
        const suffix = !manifestLoaded && archivesStillLoading > 0 ? "…" : "";
        opt.textContent = `${base} (${poolLen.toLocaleString()}${suffix})`;
      } else {
        const n = counts.get(slug) || 0;
        if (n === 0 && !manifestLoaded && !showingAlignedOnly && slug !== "menlo-park" && slug !== "santa-cruz" && slug !== "opensfhistory") {
          opt.textContent = `${base} (loading…)`;
        } else {
          opt.textContent = `${base} (${n.toLocaleString()})`;
        }
      }
    }
  }

  function updateStats(photoCount, locCount) {
    if (!statsEl) return;
    let loadingNote = "";
    if (!manifestLoaded && archivesStillLoading > 0) {
      loadingNote = " · loading archive index…";
    } else if (loadingUnits.size > 0) {
      loadingNote = ` · loading ${loadingUnits.size} local archive${loadingUnits.size === 1 ? "" : "s"}…`;
    }
    if (selectedCol === "all" && !showingAlignedOnly) {
      statsEl.textContent = `${photoCount.toLocaleString()} geolocated photos across ${locCount.toLocaleString()} locations (of ${totalCatalogCount.toLocaleString()} cataloged)${loadingNote}`;
    } else {
      statsEl.textContent = `Showing ${photoCount.toLocaleString()} photos across ${locCount.toLocaleString()} locations${loadingNote}`;
    }
  }
  updateDropdownCounts();
  updateStats(getAtlasTotalPhotos(), getAtlasTotalLocations());

  await loadMaps(window.GOOGLE_MAPS_API_KEY);
  const { Map: GoogleMap, InfoWindow } = await google.maps.importLibrary("maps");
  const { AdvancedMarkerElement, PinElement } = await google.maps.importLibrary("marker");

  const map = new GoogleMap(document.getElementById("map"), {
    mapId: "DEMO_MAP_ID",
    center: { lat: 22.0, lng: 5.0 },
    zoom: 2,
    gestureHandling: "greedy",
  });
  const info = new InfoWindow();

  function getCurrentPaddedBounds(padRatio = 0.2) {
    const mapBounds = map.getBounds();
    if (!mapBounds) return null;
    const ne = mapBounds.getNorthEast();
    const sw = mapBounds.getSouthWest();
    const latPad = Math.max((ne.lat() - sw.lat()) * padRatio, 0.002);
    const south = sw.lat() - latPad;
    const north = ne.lat() + latPad;
    const rawLngSpan = ne.lng() - sw.lng();
    const spansWorld = sw.lng() > ne.lng() || rawLngSpan >= 340;
    const lngPad = Math.max(Math.abs(rawLngSpan) * padRatio, 0.002);
    const west = sw.lng() - lngPad;
    const east = ne.lng() + lngPad;
    return { south, north, west, east, spansWorld };
  }

  function evictLruUnitsIfNeeded() {
    if (totalLoadedExternalPhotos <= MAX_LOADED_EXTERNAL_PHOTOS) return;
    const vb = getCurrentPaddedBounds(0.35);

    while (totalLoadedExternalPhotos > MAX_LOADED_EXTERNAL_PHOTOS && loadedUnits.size > 1) {
      let oldestOffscreen = null;
      let oldestAny = null;

      loadedUnits.forEach((u) => {
        const isSelected = selectedCol !== "all" && u.slug === selectedCol;
        const meta = unitMetaById.get(u.id);
        const inView =
          vb && meta && meta.bbox
            ? bboxIntersects(meta.bbox, vb.south, vb.west, vb.north, vb.east, vb.spansWorld)
            : false;

        if (!inView && !isSelected) {
          if (!oldestOffscreen || u.lastUsedAt < oldestOffscreen.lastUsedAt) {
            oldestOffscreen = u;
          }
        } else if (!inView) {
          if (!oldestAny || u.lastUsedAt < oldestAny.lastUsedAt) {
            oldestAny = u;
          }
        }
      });

      const victim = oldestOffscreen || oldestAny;
      if (!victim) break;
      loadedUnits.delete(victim.id);
      totalLoadedExternalPhotos = Math.max(0, totalLoadedExternalPhotos - victim.photoCount);
    }
  }

  let renderedMarkers = [];
  function clearRenderedMarkers() {
    for (let i = 0; i < renderedMarkers.length; i++) {
      renderedMarkers[i].map = null;
    }
    renderedMarkers = [];
  }

  function formatClusterCount(n) {
    if (n >= 10000) return `${Math.round(n / 1000)}k`;
    if (n >= 1000) return `${(n / 1000).toFixed(1).replace(/\.0$/, "")}k`;
    return String(n);
  }

  function addPinMarker(g) {
    const photos = g.photos;
    const el = document.createElement("div");
    el.className = g.hasAligned ? "pin pin-aligned" : "pin";
    const pinStyle = g.hasAligned
      ? { background: "#d97706", borderColor: "#92400e", glyphColor: "#fff" }
      : PIN_COLORS[g.col] || { background: "#d93025", borderColor: "#a50e0e", glyphColor: "#fff" };
    el.appendChild(new PinElement(pinStyle).element);
    if (photos.length > 1) {
      const b = document.createElement("span");
      b.className = "badge";
      b.textContent = photos.length > 999 ? formatClusterCount(photos.length) : String(photos.length);
      el.appendChild(b);
    }
    const marker = new AdvancedMarkerElement({
      map,
      position: { lat: g.lat, lng: g.lng },
      content: el,
      title: (g.hasAligned ? "[Then & Now] " : "") + (caption(photos[0]) || "Photo"),
      zIndex: g.hasAligned ? 600 : photos.length > 1 ? 200 : 100,
    });
    marker.addListener("click", () => openInfo(marker, photos, 0));
    renderedMarkers.push(marker);
  }

  function addClusterMarker(cell) {
    const count = cell.photoCount;
    const sizeClass =
      count >= 5000 ? "size-xl" : count >= 500 ? "size-lg" : count >= 50 ? "size-md" : "size-sm";
    const el = document.createElement("div");
    el.className = `cluster-pin ${sizeClass}${cell.hasAligned ? " has-aligned" : ""}`;
    el.textContent = formatClusterCount(count);
    const centerLat = cell.sumLat / count;
    const centerLng = cell.sumLng / count;
    const locTotal = cell.locTotal || cell.groups.length;
    const marker = new AdvancedMarkerElement({
      map,
      position: { lat: centerLat, lng: centerLng },
      content: el,
      title: `${count.toLocaleString()} photos across ${locTotal.toLocaleString()} locations (click to zoom in)`,
      zIndex: cell.hasAligned ? 500 : 150,
    });
    marker.addListener("click", () => {
      const spanLat = cell.maxLat - cell.minLat;
      const spanLng = cell.maxLng - cell.minLng;
      const targetZoom =
        cell.overviewCount > 0
          ? Math.min(18, Math.max((map.getZoom() || 2) + 3, 11))
          : Math.min(18, (map.getZoom() || 12) + 2);
      if (spanLat < 0.002 && spanLng < 0.002) {
        map.panTo({ lat: centerLat, lng: centerLng });
        map.setZoom(targetZoom);
      } else {
        const b = new google.maps.LatLngBounds(
          { lat: cell.minLat, lng: cell.minLng },
          { lat: cell.maxLat, lng: cell.maxLng }
        );
        map.fitBounds(b, 60);
      }
    });
    renderedMarkers.push(marker);
  }

  // Viewport-culled spatial grid clustering (merging loaded groups + unloaded overview summary cells)
  function renderViewportMarkers() {
    clearRenderedMarkers();
    const vb = getCurrentPaddedBounds(0.2);
    if (!vb) return;

    const { south, north, west, east, spansWorld } = vb;
    const zoom = map.getZoom() || 3;

    const visible = [];
    for (let i = 0; i < activeGroups.length; i++) {
      const g = activeGroups[i];
      if (
        g.lat >= south &&
        g.lat <= north &&
        (spansWorld || (g.lng >= west && g.lng <= east))
      ) {
        visible.push(g);
      }
    }

    const visibleOverview = [];
    if (!showingAlignedOnly && overviewCells.length > 0) {
      for (let i = 0; i < overviewCells.length; i++) {
        const oc = overviewCells[i];
        if (loadedUnits.has(oc.unitId)) continue;
        if (selectedCol !== "all" && oc.slug !== selectedCol) continue;
        if (oc.maxLat < south || oc.minLat > north) continue;
        if (!spansWorld && (oc.maxLng < west || oc.minLng > east)) continue;
        visibleOverview.push(oc);
      }
    }

    if (visible.length === 0 && visibleOverview.length === 0) return;

    if (visibleOverview.length === 0 && (visible.length <= 180 || zoom >= 17)) {
      for (let i = 0; i < visible.length; i++) {
        addPinMarker(visible[i]);
      }
      return;
    }

    const scale = Math.pow(2, zoom);
    const CELL_PX = 66;
    const cells = new Map();

    for (let i = 0; i < visible.length; i++) {
      const g = visible[i];
      const cx = Math.floor((g.wx * scale) / CELL_PX);
      const cy = Math.floor((g.wy * scale) / CELL_PX);
      const key = `${cx}:${cy}`;
      let cell = cells.get(key);
      if (!cell) {
        cell = {
          groups: [],
          overviewCount: 0,
          locTotal: 0,
          photoCount: 0,
          sumLat: 0,
          sumLng: 0,
          minLat: g.lat,
          maxLat: g.lat,
          minLng: g.lng,
          maxLng: g.lng,
          hasAligned: false,
        };
        cells.set(key, cell);
      }
      const w = g.photos.length;
      cell.groups.push(g);
      cell.locTotal += 1;
      cell.photoCount += w;
      cell.sumLat += g.lat * w;
      cell.sumLng += g.lng * w;
      if (g.lat < cell.minLat) cell.minLat = g.lat;
      if (g.lat > cell.maxLat) cell.maxLat = g.lat;
      if (g.lng < cell.minLng) cell.minLng = g.lng;
      if (g.lng > cell.maxLng) cell.maxLng = g.lng;
      if (g.hasAligned) cell.hasAligned = true;
    }

    for (let i = 0; i < visibleOverview.length; i++) {
      const oc = visibleOverview[i];
      const cx = Math.floor((oc.wx * scale) / CELL_PX);
      const cy = Math.floor((oc.wy * scale) / CELL_PX);
      const key = `${cx}:${cy}`;
      let cell = cells.get(key);
      if (!cell) {
        cell = {
          groups: [],
          overviewCount: 0,
          locTotal: 0,
          photoCount: 0,
          sumLat: 0,
          sumLng: 0,
          minLat: oc.minLat,
          maxLat: oc.maxLat,
          minLng: oc.minLng,
          maxLng: oc.maxLng,
          hasAligned: false,
        };
        cells.set(key, cell);
      }
      cell.overviewCount += 1;
      cell.locTotal += oc.locs;
      cell.photoCount += oc.count;
      cell.sumLat += oc.lat * oc.count;
      cell.sumLng += oc.lng * oc.count;
      if (oc.minLat < cell.minLat) cell.minLat = oc.minLat;
      if (oc.maxLat > cell.maxLat) cell.maxLat = oc.maxLat;
      if (oc.minLng < cell.minLng) cell.minLng = oc.minLng;
      if (oc.maxLng > cell.maxLng) cell.maxLng = oc.maxLng;
    }

    cells.forEach((cell) => {
      if (cell.overviewCount === 0 && cell.groups.length === 1) {
        addPinMarker(cell.groups[0]);
      } else {
        addClusterMarker(cell);
      }
    });
  }

  function scheduleLazyRefresh() {
    if (lazyRefreshTimer !== null) return;
    lazyRefreshTimer = setTimeout(() => {
      lazyRefreshTimer = null;
      applyCollectionAndFilters(false, false);
    }, 120);
  }

  function scheduleLazyLoadForView(delayMs = 130) {
    if (lazyLoadTimer !== null) clearTimeout(lazyLoadTimer);
    lazyLoadTimer = setTimeout(() => {
      lazyLoadTimer = null;
      ensureArchivesForCurrentView();
    }, delayMs);
  }

  function enqueueUnits(unitIds, prioritize = false) {
    let addedAny = false;
    for (let i = 0; i < unitIds.length; i++) {
      const uid = unitIds[i];
      if (!unitMetaById.has(uid)) continue;
      if (loadedUnits.has(uid)) {
        loadedUnits.get(uid).lastUsedAt = Date.now();
        continue;
      }
      if (loadingUnits.has(uid) || failedUnits.has(uid)) continue;
      if (pendingUnitSet.has(uid)) {
        if (prioritize) {
          const idx = pendingUnitQueue.indexOf(uid);
          if (idx > 0) {
            pendingUnitQueue.splice(idx, 1);
            pendingUnitQueue.unshift(uid);
          }
        }
        continue;
      }
      pendingUnitSet.add(uid);
      if (prioritize) {
        pendingUnitQueue.unshift(uid);
      } else {
        pendingUnitQueue.push(uid);
      }
      addedAny = true;
    }
    if (addedAny) {
      drainUnitQueue();
    }
  }

  function drainUnitQueue() {
    const MAX_CONCURRENCY = 4;
    while (activeFetchWorkers < MAX_CONCURRENCY && pendingUnitQueue.length > 0) {
      const uid = pendingUnitQueue.shift();
      pendingUnitSet.delete(uid);
      if (loadedUnits.has(uid) || loadingUnits.has(uid) || failedUnits.has(uid)) continue;
      const meta = unitMetaById.get(uid);
      if (!meta || !meta.file) continue;

      activeFetchWorkers++;
      loadingUnits.add(uid);
      updateStats(lastDisplayPhotoCount, lastDisplayLocCount);

      fetch(`${dataUrl(meta.file)}?v=${encodeURIComponent(archiveCacheVersion)}`)
        .then((r) => {
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          return r.json();
        })
        .then((arc) => {
          hydrateArchiveUnit(uid, arc);
          evictLruUnitsIfNeeded();
          scheduleLazyRefresh();
        })
        .catch((err) => {
          failedUnits.add(uid);
          console.warn(`Archive unit ${uid} failed to load:`, err);
        })
        .finally(() => {
          loadingUnits.delete(uid);
          activeFetchWorkers--;
          updateStats(lastDisplayPhotoCount, lastDisplayLocCount);
          if (pendingUnitQueue.length > 0) {
            drainUnitQueue();
          } else if (loadingUnits.size === 0) {
            scheduleLazyRefresh();
          }
        });
    }
  }

  function ensureArchivesForCurrentView() {
    if (!manifestLoaded) return;
    const now = Date.now();
    const vb = getCurrentPaddedBounds(0.18);
    const zoom = map.getZoom() || 2;

    loadedUnits.forEach((u) => {
      if (selectedCol !== "all" && u.slug === selectedCol) {
        u.lastUsedAt = now;
        return;
      }
      const meta = unitMetaById.get(u.id);
      if (vb && meta && meta.bbox && bboxIntersects(meta.bbox, vb.south, vb.west, vb.north, vb.east, vb.spansWorld)) {
        u.lastUsedAt = now;
      }
    });

    if (showingAlignedOnly) return;

    // 1. Explicitly selected external archive
    if (selectedCol !== "all" && unitsBySlug.has(selectedCol)) {
      const slugUnits = unitsBySlug.get(selectedCol);
      if (slugUnits.length === 1) {
        enqueueUnits([slugUnits[0].id], true);
        return;
      }
      const inViewIds = [];
      for (let i = 0; i < slugUnits.length; i++) {
        const u = slugUnits[i];
        if (!vb || bboxIntersects(u.bbox, vb.south, vb.west, vb.north, vb.east, vb.spansWorld)) {
          inViewIds.push(u.id);
        }
      }
      if (inViewIds.length > 0 && inViewIds.length <= 8) {
        enqueueUnits(inViewIds, true);
      } else if (inViewIds.length === 0) {
        const hasAnyLoaded = slugUnits.some((u) => loadedUnits.has(u.id));
        if (!hasAnyLoaded) {
          const mEntry = manifestBySlug.get(selectedCol);
          const cLat = mEntry && mEntry.center ? mEntry.center[0] : 0;
          const cLng = mEntry && mEntry.center ? mEntry.center[1] : 0;
          const sorted = slugUnits.slice().sort((a, b) => {
            const da = Math.hypot((a.bbox[0] + a.bbox[2]) / 2 - cLat, (a.bbox[1] + a.bbox[3]) / 2 - cLng);
            const db = Math.hypot((b.bbox[0] + b.bbox[2]) / 2 - cLat, (b.bbox[1] + b.bbox[3]) / 2 - cLng);
            return da - db;
          });
          enqueueUnits(sorted.slice(0, 2).map((u) => u.id), true);
        }
      }
      return;
    }

    // 2. Viewport-driven lazy loading in "All Archives" mode when zoomed in
    if (selectedCol === "all" && vb && zoom >= LAZY_LOAD_MIN_ZOOM && overviewCells.length > 0) {
      const candidateCounts = new Map();
      for (let i = 0; i < overviewCells.length; i++) {
        const oc = overviewCells[i];
        if (loadedUnits.has(oc.unitId) || loadingUnits.has(oc.unitId) || failedUnits.has(oc.unitId)) {
          continue;
        }
        if (oc.maxLat < vb.south || oc.minLat > vb.north) continue;
        if (!vb.spansWorld && (oc.maxLng < vb.west || oc.minLng > vb.east)) continue;
        candidateCounts.set(oc.unitId, (candidateCounts.get(oc.unitId) || 0) + oc.count);
      }

      if (candidateCounts.size > 0) {
        const ranked = Array.from(candidateCounts.entries()).sort((a, b) => b[1] - a[1]);
        const minCount = zoom >= 12 ? 1 : zoom >= 10 ? 5 : 20;
        const maxBurst = zoom >= 12 ? 18 : zoom >= 10 ? 10 : 6;
        const toLoad = [];
        for (let i = 0; i < ranked.length && toLoad.length < maxBurst; i++) {
          const [uid, visCnt] = ranked[i];
          const meta = unitMetaById.get(uid);
          if (visCnt >= minCount || (zoom >= 10 && meta && meta.sizeBytes <= 1500000)) {
            toLoad.push(uid);
          }
        }
        if (toLoad.length > 0) {
          enqueueUnits(toLoad, false);
        }
      }
    }
  }

  map.addListener("idle", () => {
    renderViewportMarkers();
    scheduleLazyLoadForView(130);
  });

  let lastDisplayPhotoCount = getAtlasTotalPhotos();
  let lastDisplayLocCount = getAtlasTotalLocations();

  function applyCollectionAndFilters(flyToRegion = false, closePopup = true) {
    if (closePopup) info.close();
    let displayPhotos;
    let displayLocs;

    if (selectedCol === "all" && !showingAlignedOnly) {
      const merged = baseGroups.slice();
      loadedUnits.forEach((u) => {
        for (let i = 0; i < u.groups.length; i++) merged.push(u.groups[i]);
      });
      activeGroups = merged;
      displayPhotos = getAtlasTotalPhotos();
      displayLocs = getAtlasTotalLocations();
    } else if (!showingAlignedOnly && manifestBySlug.has(selectedCol)) {
      const slugUnits = unitsBySlug.get(selectedCol) || [];
      const merged = [];
      for (let ui = 0; ui < slugUnits.length; ui++) {
        const u = loadedUnits.get(slugUnits[ui].id);
        if (!u) continue;
        for (let i = 0; i < u.groups.length; i++) merged.push(u.groups[i]);
      }
      activeGroups = merged;
      const mEntry = manifestBySlug.get(selectedCol);
      displayPhotos = mEntry ? mEntry.geolocatedCount : 0;
      displayLocs = mEntry ? mEntry.uniqueLocationCount : merged.length;
    } else {
      const filtered = basePhotos.filter((p) => {
        if (showingAlignedOnly && !p._alignment) return false;
        if (selectedCol !== "all" && p._col !== selectedCol) return false;
        return true;
      });
      activeGroups = buildGroups(filtered);
      displayPhotos = filtered.length;
      displayLocs = activeGroups.length;
    }

    lastDisplayPhotoCount = displayPhotos;
    lastDisplayLocCount = displayLocs;
    updateDropdownCounts();
    updateStats(displayPhotos, displayLocs);

    if (flyToRegion) {
      if (showingAlignedOnly && activeGroups.length > 0) {
        const ab = new google.maps.LatLngBounds();
        for (const g of activeGroups) ab.extend({ lat: g.lat, lng: g.lng });
        map.fitBounds(ab, 60);
      } else {
        const meta = COLLECTION_META[selectedCol] || COLLECTION_META.all;
        map.panTo(meta.center);
        map.setZoom(selectedCol === "all" && window.innerWidth <= 768 ? 2 : meta.zoom);
      }
    }
    renderViewportMarkers();
  }

  if (colSelectEl) {
    colSelectEl.addEventListener("change", (e) => {
      selectedCol = e.target.value || "all";
      if (
        showingAlignedOnly &&
        selectedCol !== "all" &&
        !alignedPhotos.some((p) => p._col === selectedCol)
      ) {
        showingAlignedOnly = false;
        if (filterAlignedBtn) filterAlignedBtn.setAttribute("aria-pressed", "false");
      }
      applyCollectionAndFilters(true);
      ensureArchivesForCurrentView();
    });
  }

  if (filterAlignedBtn) {
    filterAlignedBtn.addEventListener("click", () => {
      showingAlignedOnly = !showingAlignedOnly;
      filterAlignedBtn.setAttribute("aria-pressed", showingAlignedOnly ? "true" : "false");
      if (
        showingAlignedOnly &&
        selectedCol !== "all" &&
        !alignedPhotos.some((p) => p._col === selectedCol)
      ) {
        selectedCol = "all";
        if (colSelectEl) colSelectEl.value = "all";
      }
      applyCollectionAndFilters(true);
    });
  }

  // Load lightweight spatial manifest + overview cluster index (< 1.2 MB raw, ~320 KB gzipped)
  // Full archive/shard JSONs load lazily on demand as the user zooms into regions or selects archives.
  async function loadExternalArchives() {
    archivesStillLoading = 1;
    updateDropdownCounts();
    updateStats(lastDisplayPhotoCount, lastDisplayLocCount);

    try {
      const [mResp, ovResp] = await Promise.all([
        fetch(dataUrl("data/archives/manifest.json")),
        fetch(dataUrl("data/archives/overview.json")).catch(() => null),
      ]);
      if (!mResp.ok) {
        archivesStillLoading = 0;
        updateStats(lastDisplayPhotoCount, lastDisplayLocCount);
        return;
      }
      const manifest = await mResp.json();
      if (manifest && manifest.generatedAt) {
        archiveCacheVersion = manifest.generatedAt;
      }
      const entries = Array.isArray(manifest && manifest.archives) ? manifest.archives : [];

      manifestTotalPhotos = 0;
      manifestTotalLocations = 0;

      for (let i = 0; i < entries.length; i++) {
        const entry = entries[i];
        const slug = entry.slug;
        if (!slug) continue;
        manifestBySlug.set(slug, entry);
        manifestTotalPhotos += entry.geolocatedCount || 0;
        manifestTotalLocations += entry.uniqueLocationCount || 0;
        totalCatalogCount += Number(entry.totalCatalogPhotos || entry.geolocatedCount || 0);
        colPhotoCounts.set(slug, entry.geolocatedCount || 0);
        if (!COLLECTION_META[slug]) {
          COLLECTION_META[slug] = {
            label: entry.title || entry.shortTitle || slug,
            center: entry.center ? { lat: entry.center[0], lng: entry.center[1] } : { lat: 22.0, lng: 5.0 },
            zoom: entry.zoom || 12,
          };
        }

        const slugUnits = [];
        if (entry.sharded && Array.isArray(entry.shards) && entry.shards.length > 0) {
          for (let si = 0; si < entry.shards.length; si++) {
            const s = entry.shards[si];
            const uMeta = {
              id: s.id,
              slug,
              file: s.file,
              bbox: s.bbox || entry.bbox,
              count: s.count || 0,
              locs: s.locs || 0,
              sizeBytes: s.sizeBytes || 0,
            };
            slugUnits.push(uMeta);
            unitMetaById.set(uMeta.id, uMeta);
          }
        } else if (entry.file) {
          const uMeta = {
            id: slug,
            slug,
            file: entry.file,
            bbox: entry.bbox,
            count: entry.geolocatedCount || 0,
            locs: entry.uniqueLocationCount || 0,
            sizeBytes: entry.sizeBytes || 0,
          };
          slugUnits.push(uMeta);
          unitMetaById.set(uMeta.id, uMeta);
        }
        unitsBySlug.set(slug, slugUnits);
      }

      if (ovResp && ovResp.ok) {
        const ov = await ovResp.json();
        const ovUnits = Array.isArray(ov.units) ? ov.units : [];
        const ovSlugs = Array.isArray(ov.unitSlug) ? ov.unitSlug : [];
        const rawCells = Array.isArray(ov.cells) ? ov.cells : [];
        const parsed = new Array(rawCells.length);
        for (let i = 0; i < rawCells.length; i++) {
          const c = rawCells[i];
          const lat = c[1];
          const lng = c[2];
          const sinLat = Math.sin((lat * Math.PI) / 180);
          const wy = 256 * (0.5 - Math.log((1 + sinLat) / (1 - sinLat)) / (4 * Math.PI));
          const wx = 256 * ((lng + 180) / 360);
          parsed[i] = {
            unitId: ovUnits[c[0]],
            slug: ovSlugs[c[0]],
            lat,
            lng,
            wx,
            wy,
            count: c[3],
            locs: c[4],
            minLat: c[5],
            minLng: c[6],
            maxLat: c[7],
            maxLng: c[8],
          };
        }
        overviewCells = parsed;
      }

      manifestLoaded = true;
      archivesStillLoading = 0;
      applyCollectionAndFilters(false, false);
      ensureArchivesForCurrentView();
    } catch (err) {
      archivesStillLoading = 0;
      console.warn("External archives manifest unavailable:", err);
    }
  }
  loadExternalArchives();

  function openInfo(marker, photos, i) {
    const p = photos[i];
    const firstAlignedIdx = photos.findIndex((item) => Boolean(item._alignment));
    const box = document.createElement("div");
    box.className = getInfo(p) ? "iw iw-rich" : "iw";
    box.innerHTML = `
      ${photos.length > 1 ? `<div class="nav nav-top"><button data-d="-1" ${i === 0 ? "disabled" : ""}>&lsaquo; Prev</button>
        <span>${(i + 1).toLocaleString()} / ${photos.length.toLocaleString()} at this spot</span>
        <button data-d="1" ${i === photos.length - 1 ? "disabled" : ""}>Next &rsaquo;</button></div>` : ""}
      <img src="${sized(p, 600)}" alt="${esc(caption(p))}" title="Click to view full size" />
      ${p._alignment
        ? `<button type="button" class="iw-pip-cta" data-pip="open">Compare Past-in-Present Street View</button>`
        : firstAlignedIdx >= 0
          ? `<button type="button" class="iw-pip-jump" data-jump="${firstAlignedIdx}">View aligned Then &amp; Now photo at this spot</button>`
          : ""}
      <div class="iw-body">
        ${renderInfoDetails(p)}
        <div class="meta">${p.album ? `${esc(p.album)} &middot; ` : ""}${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}</div>
      </div>`;
    box.querySelector("img").addEventListener("click", () => openLightbox(photos, i));
    const pipBtn = box.querySelector('button[data-pip="open"]');
    if (pipBtn) {
      pipBtn.addEventListener("click", () => openLightbox(photos, i, "pip"));
    }
    const jumpBtn = box.querySelector("button[data-jump]");
    if (jumpBtn) {
      jumpBtn.addEventListener("click", () => openInfo(marker, photos, Number(jumpBtn.dataset.jump)));
    }
    box.querySelectorAll("button[data-d]").forEach((b) =>
      b.addEventListener("click", () => openInfo(marker, photos, i + Number(b.dataset.d))));
    info.setContent(box);
    info.open({ map, anchor: marker });
  }

  function loadMaps(key) {
    return new Promise((resolve, reject) => {
      window.__mapsReady = resolve;
      const s = document.createElement("script");
      s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&loading=async&callback=__mapsReady`;
      s.async = true;
      s.onerror = reject;
      document.head.appendChild(s);
    });
  }
})();
