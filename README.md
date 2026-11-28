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

Its 64 waybills (W-1001 to W-1064) are **synthetic**. They describe a fictional laundering scenario: about 2,100 m³
is claimed against a capacity of 566–990 m³, and two loads are dated before the cut. The result is RED.

Sentinel-1 radar (Copernicus, free via Microsoft Planetary Computer, no key) fills the cloudy winter gap.
VH backscatter on the plot, compared with the surrounding forest, drops by about 2.3 dB between **2025-12-18 and
2025-12-21**. This is shown as supporting evidence. The RED rules still use the more cautious optical dates.

## Data honesty

- Plots A–D and all waybills are **synthetic** and are labelled that way on screen and in print.
- Only plots processed by `satellite.py` are shown as real Sentinel-2 data.
- Yield is always a range (200–350 m³/ha), never a single number.
- Satellite data: Copernicus Sentinel-2 via Earth Search (Element84), free and needs no key.
