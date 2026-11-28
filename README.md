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

## Files

| File | What it does |
|---|---|
| `make_sample_data.py` | SYNTHETIC plots A–D and 71 synthetic waybills (`data/`) |
| `ledger.py` | verdict engine (`python ledger.py` prints all verdicts) |
| `app.py` | Streamlit dashboard and phone page |
| `satellite.py` | Sentinel-2 cut detection for a real polygon → `cache/<id>_cut.json`, `_ndvi.csv`, `_before_after.png` |
| `make_waybills_pdf.py` | printable waybills with QR codes → `out/waybills.pdf` |

## Data honesty

- Plots A–D and all waybills are **synthetic** and are labelled that way on screen and in print.
- Only plots processed by `satellite.py` are shown as real Sentinel-2 data.
- Yield is always a range (200–350 m³/ha), never a single number.
- Satellite data: Copernicus Sentinel-2 via Earth Search (Element84), free and needs no key.
