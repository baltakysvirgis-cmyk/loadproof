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
