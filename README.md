# LoadProof

**Banks audit money. We audit wood.**
CASSINI Hackathon Kaunas, "EU Space for Peace and Resilience", Challenge 3 (crime / fraud).

For each forest plot LoadProof compares two ledgers:

- **Satellite ledger**: when the plot was cut and how many hectares (Copernicus Sentinel-2 L2A, NDVI drop).
- **Paperwork ledger**: every timber waybill that claims the plot as its origin.

| Verdict | Rule |
|---|---|
| RED | claimed volume > plot capacity (cut ha × 200–350 m³/ha, max end) |
| RED | waybills claim a plot where no cutting is visible |
| RED | loads dated before the forest was cut |
| YELLOW | implied yield > 300 m³/ha (near the top of the range) |
| GREEN | otherwise |

The use case: timber with a faked origin, such as sanctioned Russian or Belarusian wood laundered through
paperwork for a real plot, and EUDR origin proof for importers.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe make_sample_data.py
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0
```

- Dashboard: http://localhost:8501
- Phone page for one waybill (the QR target): http://<laptop-LAN-IP>:8501/?waybill=W-0026

### Live demo (3 minutes)

```powershell
.\run_demo.ps1
```

1. Open http://localhost:8501/?demo=1, or press **▶ Demo: LT1 laundering**. LT1 shows RED with the reasons, the capacity bar, the map, and the Sentinel-2 before/after and Sentinel-1 radar images.
2. The audience scans the QR next to the map. Their phone shows the same verdict for waybill W-1001.
3. Everything runs from `data/` and `cache/`, with no satellite downloads during the pitch. Only the basemap
   needs internet; without it the plot outlines still draw.

**Wi-Fi check:** guest networks (such as "KTU guest") often block devices from reaching each other. If a phone can't open the
QR link, connect the laptop to a phone hotspot (or turn on Windows Mobile Hotspot) and put the phones on that.
To point the QR codes somewhere else: `.\run_demo.ps1 -Url https://your-demo-url`.

### Printed waybills

```powershell
.\.venv\Scripts\python.exe make_waybills_pdf.py --demo
```

This writes `out/waybills_demo.pdf`: 8 waybills on 2 pages, covering every verdict (LT1 backdated, normal and over capacity,
plus GREEN, YELLOW, RED pre-cut and RED no-cut). Drop `--demo` to print all 135. The QR codes use the laptop's current
Wi-Fi IP, which changes at the venue or on a hotspot, so **re-run this once you're on the demo network** and
then print. To use a fixed URL instead: `--base-url http://<ip>:8501`.

## Files

| File | What it does |
|---|---|
| `make_sample_data.py` | SYNTHETIC plots A–D and 71 synthetic waybills (`data/`) |
| `ledger.py` | verdict engine (`python ledger.py` prints all verdicts) |
| `app.py` | Streamlit dashboard and phone page |
| `satellite.py` | Sentinel-2 cut detection for a real polygon → `cache/<id>_cut.json`, `_ndvi.csv`, `_before_after.png` |
| `sentinel1.py` | Sentinel-1 radar check through clouds → `cache/<id>_s1.json`, `_s1.png` |
| `scout.py` | finds candidate clear-cuts in a forest box |
| `make_waybills_pdf.py` | printable waybills with QR codes → `out/waybills.pdf` |

## Real plot LT1 (Kazlų Rūda forest)

Found with `scout.py` and measured with `satellite.py` on live Sentinel-2 data. It shows **2.83 ha cut, seen
intact 2025-11-04 and seen cut 2026-03-11** (75 cloud-free scenes, Apr 2025 – Nov 2026). The results are cached in
`cache/LT1_*`, so the demo runs offline. Re-run detection without downloading anything:
`python satellite.py --id LT1 --geojson plots/LT1.geojson --from-cache`.

Its 65 waybills (W-1001 to W-1065) are **synthetic**. They describe a fictional laundering scenario: about 2,100 m³
is claimed against a capacity of 566–990 m³, two loads are dated before the cut, and W-1065 reuses the paperwork of
W-1030 (a double spend). The result is RED.

Sentinel-1 radar (Copernicus, free via Microsoft Planetary Computer, no key) fills the cloudy winter gap.
VH backscatter on the plot, compared with the surrounding forest, drops by about 2.3 dB between **2025-12-18 and
2025-12-21**. This is shown as supporting evidence. The RED rules still use the more cautious optical dates.

## Wood wallet (the innovation)

"Banks audit money. We audit wood." Here that is literal: every plot is a **bank account funded by the satellite**.

- **Deposit:** the satellite-measured cut × 350 m³/ha, the most wood the plot can ever yield (the generous end of the range).
  It is dated when the cut window opens, and its hash covers the satellite evidence file.
- **Withdrawals:** each waybill takes its volume out of the balance.
- **Bank-style rules:** overdraft (more wood than the forest held), withdrawal before deposit (backdated), double spend
  (the same load's paperwork presented twice), and low balance (YELLOW).
- **Tamper evidence:** entries are SHA-256 hash-chained, so editing one old waybill breaks every later entry. The dashboard
  has a "Simulate a forgery" toggle to show this live.
- On the phone, a scanned waybill shows the plot's balance and the balance after this load.

Why it's new: deforestation tools check whether a plot was cleared. The wallet checks whether the paperwork can add up,
across every document that ever claimed the plot, in real time.

```powershell
.\.venv\Scripts\python.exe wallet.py   # print every plot's balance and chain status
```

## Country origin check (free trade databases)

`trade.py` applies the same capacity logic at country level, using two free official sources with no keys:

- **FAOSTAT Forestry** (bulk file): production, imports and exports of logs, sawnwood and plywood, in m³
- **Eurostat Comext** DS-045409: EU27 imports by origin country and HS code (4407 sawnwood, 4412 plywood), in tonnes

The wood balance asks whether the logs a country had (production + imports) are enough to make the sawnwood and plywood it
reports, using a yield range. The re-export check flags exports that exceed production.
Example: in 2023 **Kazakhstan** reports production that needs at least 633,000 m³ of logs but had 524,000 m³,
while its plywood exports to the EU went from about 0 to 101,555 t after the 2022 ban on Russian and Belarusian wood.
**Georgia** exports plywood but produces none. These are leads to investigate, not proof.

```powershell
.\.venv\Scripts\python.exe trade.py --refresh    # online, once: writes cache/faostat_wood.csv, cache/trade_eu_imports.csv
.\.venv\Scripts\python.exe trade.py KZ           # offline
```

Not connected: the Lithuanian forest cadastre (State Forest Service) refused automated access, and the official EU
sanctions list needs a registered account.

## Timber flows in Europe (animated map)

The **🚛 Timber flows** tab, or `static/flows.html` full screen, animates how wood moves between countries month by month.
Each moving dot is a fixed number of tonnes. Route colour shows the average price (€/t). Countries are tinted as net wood
sources or sinks, and circles show the annual harvest. A seasonal chart and the busiest routes update with the timeline.

| Data | Source (free, no key) |
|---|---|
| Monthly tonnes and € per country pair (logs 4403, sawn 4407, fuel/chips/pellets 4401, plywood 4412) | Eurostat Comext DS-045409 |
| Price €/t | Comext value ÷ quantity (customs unit value) |
| Sea / rail / road split (extra-EU imports) | Eurostat Comext DS-059334 |
| Harvest per country | Eurostat `for_remov` |
| Road paths between national timber hubs | OSRM demo router (OpenStreetMap), cached |
| Offline basemap | Natural Earth 1:50m, simplified |

```powershell
.\.venv\Scripts\python.exe flows.py --refresh   # online, about 10 minutes
.\.venv\Scripts\python.exe flows.py             # rebuild from cache
```

Limits: trade statistics are per country, not per truck, so the paths are **modelled** (one hub per country).
Volumes, prices and months are official. Intra-EU trade has no transport mode, so it is shown as road.

## Kinéis load events

`kineis.py` decodes three signed layouts and writes a `sensor-verified (Kinéis)` withdrawal into the wood wallet,
ignoring 3–5 repeats and checking the Doppler fix against the plot polygon:

- **v82** (23 bytes, what the kit should send): version 0x82, teammate field layout plus a unix time, 4-byte HMAC. This
  is the format Kinéis / Verhaert Connect will accept (payload must be exactly 23 bytes).
- **v1** (19 bytes, first flash of `hardware/loadtag_kineis`): same fields without a time (event time = portal receive
  time, or now if pasted). Kept as a decoder only; do not transmit 19-byte frames.
- **v23** (our first codec): 23 bytes with a 7-byte HMAC.

The **Kinéis load events** tab has samples for all three and accepts a paste of the kit serial JSON. AllThingsTalk /
Verhaert Connect ABCL decoder: `hardware/loadtag_kineis/abcl_decoder_v82.json`. Optional state fetch: `att.py`
(`ATT_TOKEN`, `ATT_DEVICE`).

```powershell
.\.venv\Scripts\python.exe kineis.py   # self-test
```

Assumptions, not Kinéis facts: device id and Doppler fix come from the portal; the portal export column names in
`kineis.PORTAL_FIELD_MAP` are placeholders; the device key in `DEVICE_KEYS` is a public demo key.

## Data honesty

- Plots A–D and all waybills are **synthetic** and are labelled that way on screen and in print.
- Only plots processed by `satellite.py` are shown as real Sentinel-2 data.
- Yield is always a range (200–350 m³/ha), never a single number. The range is an unsourced engine setting (source TBD; 358 m³/ha Lithuanian mature-stand average to confirm); override it in `data/config.json` (`yield_min`, `yield_max`, `yield_warn`).
- Satellite data: Copernicus Sentinel-2 via Earth Search (Element84), free and needs no key.
