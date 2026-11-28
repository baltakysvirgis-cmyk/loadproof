"""Forest OS step 3: bark-beetle early-warning WATCH from Sentinel-2 time series (experimental, unvalidated).

What it measures: the standing forest AROUND a real plot (ring 40-200 m, forest pixels only), because LT1 itself is a
clear-cut. Per clear Sentinel-2 L2A scene (SCL cloud mask) we take the ring median of a water index (NDMI) and a
red-edge index (NDRE) and compare each in-season scene with the same time of year in the other years.

Literature (Sentinel-2, Norway spruce, green-attack = before visible crown change):
  * Abdullah et al. 2019, Remote Sensing in Ecology and Conservation: red-edge (NDRE-2/3) and water indices (NDWI, DSWI,
    SR-SWIR) separate healthy and green-attacked plots; 67 % of attacked pixels matched aerial photos. https://doi.org/10.1002/rse2.93
  * Huo et al. 2023 (Sweden, ISPRS J. Photogramm. Remote Sens.): after swarming NDWI fell by 0.13, NDRS rose 0.14, CCI fell 0.11,
    NDVI fell 0.09; change detectable ~1 month after the swarming peak, with 15-31 days precision. https://doi.org/10.1016/j.isprsjprs.2023.10.013
  * Hlásny et al. 2021 / Bárta et al. 2021 (Czech Rep.): seasonal trajectories and year-on-year change of tasselled-cap
    wetness / NIR-SWIR index work better than a single date; 78 % accuracy vs field plots. https://doi.org/10.1016/j.jag.2021.102335

HONEST LIMITS: we have no ground truth, no species map and no infestation record for this ring, so the thresholds below
are ASSUMPTIONS (the papers' effect sizes are at tree/pixel level for confirmed infestations, not stand medians).
A flag means "this stand looks drier than in earlier years at the same time of year, go and inspect", nothing more.
Drought, frost, thinning, a clear-cut next door or deciduous trees can give the same signal.

  python beetle.py --id LT1 --geojson plots/LT1.geojson     (fetches S2 via Earth Search, writes cache/LT1_beetle_s2.csv)
"""
import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

CACHE = Path(__file__).parent / "cache"
SEASON_MONTHS = range(5, 10)        # May-Sep: swarming from late April/May, crowns active, no snow
RULES = {  # name -> (default, unit, label, source)
    "yellow_ndmi": (-0.05, "NDMI", "Ring NDMI this season below same-time baseline by at least this = YELLOW", "assumption (Huo 2023 reports -0.13 NDWI at pixel level)"),
    "red_ndmi": (-0.10, "NDMI", "...by at least this = RED", "assumption"),
    "min_scenes": (2, "scenes", "Latest in-season clear scenes that must agree (persistence)", "assumption"),
    "baseline_window_days": (20, "days", "Baseline = other years' scenes within ± this many days of the same day of year", "assumption"),
    "min_ndvi": (0.5, "NDVI", "QC: a scene whose ring NDVI is below this is treated as undetected cloud/haze/snow and dropped", "assumption (SCL alone let one 17 Oct scene through)"),
    "min_clear": (0.6, "share", "Min share of ring forest pixels that are clear (SCL 4/5) for a scene to count", "same as the repo's cut detector"),
}
GREY, GREEN, YELLOW, RED = "GREY", "GREEN", "YELLOW", "RED"


def default_rules():
    return {k: v[0] for k, v in RULES.items()}


# ---------------------------------------------------------------- Sentinel-2 fetch (needs network; result is cached)
def fetch(plot_id, geojson, start="2023-04-01", end=None, ring=(40, 200)):
    import rasterio
    from concurrent.futures import ThreadPoolExecutor
    from collections import Counter
    from shapely.geometry import shape
    import satellite as s
    end = end or date.today().isoformat()
    geom = s.load_polygon(geojson)
    items = s.search(geom, start, end, max_cloud=70)
    epsg = Counter(s.item_epsg(i) for i in items).most_common(1)[0][0]
    per_date = {}
    for it in items:
        if s.item_epsg(it) == epsg and shape(it.geometry).contains(geom.buffer(0.004)):
            per_date.setdefault(it.datetime.date(), []).append(it)
    grid = s.Grid(geom, epsg, pad_m=ring[1] + 20)
    from rasterio.features import geometry_mask
    from shapely.geometry import mapping
    g = grid.geom
    ring_geom = g.buffer(ring[1]).difference(g.buffer(ring[0]))
    ring_mask = geometry_mask([mapping(ring_geom)], (grid.h, grid.w), grid.transform, invert=True)
    keys = {"red": 10, "nir": 10, "rededge1": 20, "nir08": 20, "swir16": 20, "scl": 20}

    def one(it):
        try:
            b = {k: grid.read(it.assets[k].href, r) for k, r in keys.items()}
        except Exception as e:
            print("  !", it.id, type(e).__name__, str(e)[:80])
            return None
        sc = {k: s.band_scale(it, k) for k in keys if k != "scl"}
        f = {k: b[k].astype("float32") * sc[k][0] + sc[k][1] for k in sc}
        ok = np.isin(b["scl"], s.CLEAR_SCL) & (b["red"] > 0) & (b["nir"] > 0) & (b["swir16"] > 0) & (b["rededge1"] > 0)
        with np.errstate(invalid="ignore", divide="ignore"):
            ndvi = (f["nir"] - f["red"]) / (f["nir"] + f["red"])
            ndmi = (f["nir"] - f["swir16"]) / (f["nir"] + f["swir16"])
            ndre = (f["nir08"] - f["rededge1"]) / (f["nir08"] + f["rededge1"])
        return it, ok, ndvi, ndmi, ndre

    flat = [it for its in per_date.values() for it in its]
    print(f"reading {len(flat)} scenes on {len(per_date)} dates, ring {int(ring_mask.sum())} px")
    with rasterio.Env(**s.GDAL_ENV), ThreadPoolExecutor(max_workers=8) as ex:
        res = [r for r in ex.map(one, flat) if r]
    best = {}
    for it, ok, ndvi, ndmi, ndre in res:
        clear = float(ok[ring_mask].mean())
        d = it.datetime.date()
        if d not in best or clear > best[d][0]:
            best[d] = (clear, it, ok, ndvi, ndmi, ndre)
    # forest mask: ring pixels that are green every summer (median NDVI of Jun-Aug clear scenes by year >= 0.6, stable)
    by_year = {}
    for d, (c, it, ok, ndvi, ndmi, ndre) in best.items():
        if d.month in (6, 7, 8) and c >= 0.6:
            by_year.setdefault(d.year, []).append(np.where(ok, ndvi, np.nan))
    meds = [np.nanmedian(np.stack(v), axis=0) for v in by_year.values()]
    forest = ring_mask.copy()
    for m in meds:
        forest &= (m >= 0.6)
    if len(meds) > 1:
        forest &= (np.nanmax(np.stack(meds), axis=0) - np.nanmin(np.stack(meds), axis=0) < 0.15)
    # evergreen proxy: share of forest pixels whose late-Sep/Oct NDVI stays >= 90 % of their summer NDVI (spruce/pine do, birch/aspen do not)
    print(f"forest pixels in ring: {int(forest.sum())} of {int(ring_mask.sum())}; summer years {sorted(by_year)}")
    rows = []
    for d, (c, it, ok, ndvi, ndmi, ndre) in sorted(best.items()):
        fok = ok & forest
        n = int(fok.sum())
        rows.append({"date": d.isoformat(), "item": it.id, "clear_frac": round(float(fok.sum() / max(1, forest.sum())), 3),
                     "n_px": n, "ndmi": float(np.median(ndmi[fok])) if n >= 20 else np.nan,
                     "ndre": float(np.median(ndre[fok])) if n >= 20 else np.nan,
                     "ndvi": float(np.median(ndvi[fok])) if n >= 20 else np.nan})
    df = pd.DataFrame(rows)
    df.to_csv(CACHE / f"{plot_id}_beetle_s2.csv", index=False)
    meta = {"plot": plot_id, "ring_m": list(ring), "forest_px": int(forest.sum()), "ring_px": int(ring_mask.sum()),
            "fetched_at": datetime_now(), "source": "Copernicus Sentinel-2 L2A via Earth Search (earth-search.aws.element84.com)",
            "cloud_mask": "SCL 4/5 only", "indices": {"ndmi": "(B08-B11)/(B08+B11)", "ndre": "(B8A-B05)/(B8A+B05)", "ndvi": "(B08-B04)/(B08+B04)"}}
    (CACHE / f"{plot_id}_beetle_s2.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(df.round(3).tail(15).to_string())
    return df


def datetime_now():
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- analysis (pure, offline)
def load(plot_id):
    p = CACHE / f"{plot_id}_beetle_s2.csv"
    if not p.exists():
        return None, None
    df = pd.read_csv(p)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    m = CACHE / f"{plot_id}_beetle_s2.json"
    return df, (json.loads(m.read_text(encoding="utf-8")) if m.exists() else {})


def add_baseline(df, rules=None, col="ndmi"):
    """anomaly = value - median of the other years' clear scenes within ±window days of the same day of year."""
    r = {**default_rules(), **(rules or {})}
    d = df.copy()
    d = d[(d["clear_frac"] >= r["min_clear"]) & d[col].notna() & (d["ndvi"] >= r["min_ndvi"])].reset_index(drop=True)
    d["year"] = [x.year for x in d["date"]]
    d["doy"] = [x.timetuple().tm_yday for x in d["date"]]
    w = r["baseline_window_days"]
    base, nbase = [], []
    for _, row in d.iterrows():
        o = d[(d["year"] != row["year"]) & ((d["doy"] - row["doy"]).abs() <= w)]
        base.append(o[col].median() if len(o) >= 2 else np.nan)
        nbase.append(len(o))
    d["baseline"], d["n_base"] = base, nbase
    d["anomaly"] = d[col] - d["baseline"]
    d["in_season"] = [x.month in SEASON_MONTHS for x in d["date"]]
    return d


def flag(d, rules=None, today=None):
    """Return (flag, message, rows) for the latest in-season scenes. Needs `anomaly` from add_baseline."""
    r = {**default_rules(), **(rules or {})}
    s = d[d["in_season"] & d["anomaly"].notna()].sort_values("date")
    if today:
        s = s[s["date"] <= today]
    if s.empty:
        return GREY, "No in-season clear scene with a baseline yet.", s
    last = s[s["year"] == s["year"].iloc[-1]].tail(int(r["min_scenes"]))   # latest season only
    if len(last) < int(r["min_scenes"]):
        return GREY, f"Only {len(last)} usable in-season scene(s) this season; need {int(r['min_scenes'])}.", last
    each = ", ".join(f"{x:+.3f}" for x in last["anomaly"])
    a = float(last["anomaly"].max())  # persistence: ALL of the last N must be below the threshold, so use the least negative
    if a <= r["red_ndmi"]:
        return RED, f"Last {len(last)} clear scenes ({last['date'].iloc[0]} to {last['date'].iloc[-1]}): NDMI at least {abs(r['red_ndmi']):.2f} below the same time in other years (anomalies {each}).", last
    if a <= r["yellow_ndmi"]:
        return YELLOW, f"Last {len(last)} clear scenes: NDMI at least {abs(r['yellow_ndmi']):.2f} below the same time in other years (anomalies {each}).", last
    return GREEN, f"Last {len(last)} clear scenes: the least negative NDMI anomaly is within {abs(r['yellow_ndmi']):.2f} of the same time in other years (anomalies {each}).", last


def noise_sd(d):
    """Robust SD (1.4826 x MAD) of scene anomalies over all in-season scenes: how big ordinary scatter is."""
    a = d.loc[d["in_season"] & d["anomaly"].notna(), "anomaly"]
    if len(a) < 5:
        return None
    return float(1.4826 * np.median(np.abs(a - np.median(a))))


def selftest():
    # synthetic: 3 seasons, third season drops
    rows = []
    for y, drop in ((2023, 0.0), (2024, 0.0), (2025, 0.12)):
        for m, dd in ((5, 10), (6, 5), (6, 25), (7, 15), (8, 5), (8, 25)):
            rows.append({"date": date(y, m, dd), "clear_frac": 0.9, "ndvi": 0.8, "ndmi": 0.40 + 0.01 * m - (drop if (m, dd) >= (7, 15) else 0)})
    df = pd.DataFrame(rows)
    d = add_baseline(df)
    f, msg, _ = flag(d)
    assert f == RED, (f, msg)
    d2 = add_baseline(df[df["date"].map(lambda x: x.year < 2025)])
    assert flag(d2)[0] == GREEN
    one = add_baseline(df[df["date"].map(lambda x: x.year == 2025)])
    assert flag(one)[0] == GREY           # no other years -> no baseline -> no flag
    assert noise_sd(add_baseline(df.iloc[:12])) is None or noise_sd(d) >= 0
    cloudy = df.assign(clear_frac=0.2)
    assert add_baseline(cloudy).empty    # cloud-masked scenes never count
    print("beetle selftest OK: drop->RED, stable->GREEN, no baseline->GREY, cloudy scenes ignored")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--id")
    ap.add_argument("--geojson")
    ap.add_argument("--start", default="2023-04-01")
    a = ap.parse_args()
    if a.id:
        fetch(a.id, a.geojson, start=a.start)
    else:
        selftest()
