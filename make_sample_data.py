"""Generate SYNTHETIC demo data: plots A-D and 71 waybills.

Everything written here is fake and is labelled synthetic=True.
Real satellite plots are added separately (see satellite.py, data/real_plots.json).

Scenarios:
  A  GREEN   claimed volume well inside the capacity range
  B  YELLOW  claimed volume near the top of the range
  C  RED     claimed volume far above capacity + loads dated before the cut (laundering)
  D  RED     waybills claim a plot where no cutting is visible
"""
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).parent / "data"
random.seed(42)

# Small fictitious polygons in central Lithuania (positions are illustrative only).
def square(lon, lat, size_deg=0.0025):
    d = size_deg
    return {"type": "Polygon", "coordinates": [[
        [lon, lat], [lon + d * 1.6, lat], [lon + d * 1.6, lat + d], [lon, lat + d], [lon, lat]]]}

PLOTS = [
    # id, name, lon, lat, area_ha, cut_detected, cut_ha, last_intact, cut_date, n_loads, mean_load_m3
    ("A", "Plot A (synthetic)", 23.95, 54.95, 2.8, True, 2.5, "2026-02-18", "2026-03-04", 20, 30.0),
    ("C", "Plot C (synthetic)", 24.10, 54.85, 1.4, True, 1.2, "2026-05-02", "2026-05-12", 25, 30.0),
    ("B", "Plot B (synthetic)", 24.02, 55.05, 1.8, True, 1.6, "2026-01-20", "2026-02-09", 16, 31.0),
    ("D", "Plot D (synthetic)", 23.85, 54.80, 2.0, False, 0.0, None, None, 10, 30.0),
]

SPECIES = ["pine", "spruce", "birch"]
BUYERS = ["Sawmill Alfa (synthetic)", "Pellet Plant Beta (synthetic)", "Export Terminal Gamma (synthetic)"]


def main():
    DATA.mkdir(exist_ok=True)
    plots, waybills = [], []
    n = 0
    for pid, name, lon, lat, area, detected, cut_ha, intact, cut, n_loads, mean_load in PLOTS:
        plots.append({
            "id": pid,
            "name": name,
            "synthetic": True,
            "area_ha": area,
            "geometry": square(lon, lat),
            "satellite": {
                "source": "SYNTHETIC (no satellite data, demo values)",
                "cut_detected": detected,
                "cut_ha": cut_ha,
                "last_intact_date": intact,
                "cut_date": cut,
            },
        })
        start = date.fromisoformat(cut) if cut else date(2026, 4, 1)
        for i in range(n_loads):
            n += 1
            day = start + timedelta(days=2 + i)
            # Plot C: the first 3 loads are dated BEFORE the forest was cut.
            if pid == "C" and i < 3:
                day = date.fromisoformat(intact) - timedelta(days=12 - i)
            waybills.append({
                "waybill_id": f"W-{n:04d}",
                "plot_id": pid,
                "date": day.isoformat(),
                "volume_m3": round(random.uniform(mean_load - 4, mean_load + 4), 1),
                "species": random.choice(SPECIES),
                "truck": f"SYN-{random.randint(100, 999)}",
                "buyer": random.choice(BUYERS),
                "synthetic": True,
            })

    (DATA / "plots.json").write_text(json.dumps(plots, indent=2), encoding="utf-8")
    with open(DATA / "waybills.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(waybills[0].keys()))
        w.writeheader()
        w.writerows(waybills)
    print(f"Wrote {len(plots)} synthetic plots and {len(waybills)} synthetic waybills to {DATA}")


if __name__ == "__main__":
    main()
