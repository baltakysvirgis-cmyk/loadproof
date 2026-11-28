# Forest OS: static front-end prototype

One platform for the whole forest lifecycle (plan & health → harvest → transport/supply (LoadProof) → market & compliance → replanting), plus an Authority (B2G) view. Pure HTML/CSS/JS, no build step.

    python site/build_data.py          # refresh site/data.json + data.js + assets/ from the Python modules
    python -m http.server 8600 -d site # then open http://localhost:8600/

* `#alert/W-1001` opens the phone-friendly detail for the QR code. `?still=1` skips the live replay.
* Every number comes from data.js (exported from ledger/wallet/harvest/beetle/kineis/real_cases). Alerts tagged "demo" have no real data behind them yet.
* The evidence-chain toggle re-computes a SHA-256 chain in the browser (crypto.subtle).
* Real Sentinel data · synthetic waybills · demo.

## Kinéis IoT (v3)
The Overview hero and the "Sensors" page show the first REAL Kinéis packet (device 217538, KIM1 kit, received 28 Nov 2026, window 17:31-18:31 Vilnius):
temperature -1 °C, humidity 58 %, pressure 1035 hPa, light 0 (dark), sound 120, potentiometer 255. Constant lives in `build_data.py` (`iot`).
Kinéis facts (25 LEO nanosatellites at 650 km, 20 ground stations, global coverage, no cellular needed, ~20 min average latency) come from kineis.com and a CNES poster.
Fire-heat and log-pile alerts are demo. Cost per sensor is TBD (no pricing invented).

## Landing page (v4)
`site/index.html` is now the landing page; the alert console moved to `site/app.html` (logo links back home).
- Hero globe: three.js 0.170 from jsDelivr (no build step), `landing/globe.js`. Texture and tree points from Natural Earth 1:110m land (`build_landing.py`).
- 01 Satellite IoT: the one REAL Kinéis packet (from `data.json` → `iot`).
- 02 Timber flows: REAL Eurostat Comext DS-045409, HS 4403 wood in the rough, intra-EU imports 2024 as reported by the importer
  (raw extract in `landing/eurostat_4403_2024_raw.json`; 32.6 Mt total, top 18 flows drawn). The "least-haul point" is a simple
  model (weighted geometric median of origin/destination country points), not a business case.
- 03 B2G: REAL Sentinel-2/-1 LT1 before/after; waybills are synthetic and the permit registry is not connected (demo).
Rebuild: `python site/build_landing.py` (needs shapely + Pillow, and the two Natural Earth GeoJSONs in /tmp, URLs in the script header).

## v5
- Hero orbit: a true circle, R = 1.62 Earth radii, centred on the Earth's centre, constant angular speed (16 s period),
  one fixed inclination of 30° about a line of nodes. Leaf, orbit ring and trail use the depth buffer, so the planet hides them behind it.
  `?t=<s>` freezes time; `window.__globe.setTime(s)` for screenshots.
- Leaf: procedural birch leaf (`landing/leaf.js`): double-serrated outline, petiole, midrib and veins, curl, back-light translucency.
- IoT: `landing/kit.js` is a three.js model of the Kinéis KIM1 shield on an Arduino Uno, built from public photos (approximate).
  Map: device at Tech-Park Kaunas (Nominatim, approximate). The satellite pass and the 4×4 sensor grid are illustrative (demo). Tiles © Esri.
- Flows: road legs are real OSRM routes between country hub points (`landing/routes/`); Baltic legs are drawn as sea arcs (modelled).
  LT1 hauls (LT1 → Kaunas 37 km, → Klaipėda 249 km) are OSRM roads; waybill volumes are synthetic.
- Protect: 5 real cases. LT1 close-up (Sentinel-2 L2A, 9 Sep 2025 / 30 Sep 2026), LT1 4 km wide (`build_wide.py`, S2C 7 Sep 2025 / S2A 29 Jun 2026,
  Earth Search STAC), and three Peru OSINFOR cases (Landsat 8 / Sentinel-2).
- Console (`app.html`): reskinned (serif greeting, airy cards, small charts); all functions unchanged.

## v6
- Hero: all three floating cards kept, placed at the sides (and in a row under the tagline on small screens) so they never cover the title.
- IoT: the Kaunas uplink map no longer shows a tight “grid”. A second map, “Planned sensor network”, places an illustrative planned network in real forest across Europe (Hansen GFC v1.12 treecover2000 ≥ 30 %), with a denser cluster in Lithuania. None in Russia or Belarus, and none within 15 km of those borders.
- Packet and console sensor tiles: only temperature, humidity and pressure (the meaningful channels). Light, sound and potentiometer raw readings are no longer shown.
- Follow the wood: Europe-wide, 2024, Eurostat Comext DS-045409, HS 4403 / 4407 / 4401, intra-EU and extra-EU European partners, every flow of at least 100,000 tonnes (167 lines, 27 countries, 69.2 Mt drawn). Product toggle. Roads via OSRM; sea legs drawn. FAOSTAT FT and UN Comtrade were consulted for non-EU–non-EU gaps but could not be retrieved here. No RU/BY flow reached the 100 kt threshold (sanctions already in force).
- Catch clearance: Sentinel-2 NDVI + NBR differencing, Hansen forest mask, morphological cleanup, polygons ≥ 0.4 ha. Kazlų Rūda 16 km: 31 clearings, 35.2 ha (2 Sep 2025 / 27 Jun 2026). Dainava (Varėna) 14 km: 19 clearings, 31.6 ha (2 Sep 2025 / 26 Jul 2026). Gallery with a map, before/after slider, per-clearing area. VMT permits: not checked (no queryable layer from this environment). Peru cases kept and explained as laundering.
- Motion: sections fade in (opacity, translate, slight blur); hover glows on cards and buttons.
