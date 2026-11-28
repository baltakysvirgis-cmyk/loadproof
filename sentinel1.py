"""Sentinel-1 radar fallback: confirm/narrow the cut date through clouds and winter darkness.

Data: Copernicus Sentinel-1 RTC (radiometrically terrain corrected gamma0, 10 m, VV + VH),
hosted free by Microsoft Planetary Computer (no key; URLs are signed anonymously).

Method: C-band backscatter from a forest canopy is higher than from a bare clear-cut, most
clearly in VH (volume scattering). Weather (frost, wet snow, rain) moves the whole landscape,
so we compare the plot with a ring of surrounding forest: diff = plot dB - ring dB.
Inside the optical window (last seen intact .. first seen cut) we pick the split date where
the diff drops most (mean of the scenes before vs after). The cut happened between the last
radar scene before and the first radar scene after that split.

  python sentinel1.py --id LT1 --geojson plots/LT1.geojson
Needs cache/<id>_cut.json (from satellite.py). Writes cache/<id>_s1.csv, _s1.json, _s1.png.
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import satellite as s

CACHE = Path(__file__).parent / "cache"
PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
RING = (40, 200)      # metres around the plot used as intact-forest reference
PAD_DAYS = 60         # radar context before/after the optical window
MIN_DROP_DB = 1.0     # VH drop (plot vs ring) needed to call it a confirmed cut


def read_scene(item, geom_ll):
    """Mean VV and VH (dB) inside the plot and in the forest ring."""
    import rasterio
    from rasterio.features import geometry_mask
    from rasterio.windows import from_bounds
    from shapely.geometry import mapping
    out = {"date": item.datetime.date(), "time": item.datetime.isoformat(),
           "orbit": f"{item.properties.get('sat:orbit_state', '')[:3]}{item.properties.get('sat:relative_orbit', '')}"}
    try:
        for pol in ("vv", "vh"):
            with rasterio.open(item.assets[pol].href) as src:
                epsg = src.crs.to_epsg()
                plot = s.to_crs(geom_ll, epsg)
                ring = plot.buffer(RING[1]).difference(plot.buffer(RING[0]))
                win = from_bounds(*ring.bounds, transform=src.transform).round_offsets().round_lengths()
                a = src.read(1, window=win, boundless=True, fill_value=src.nodata)
                t = src.window_transform(win)
            valid = np.isfinite(a) & (a > 0) & (a != src.nodata)
            m_plot = geometry_mask([mapping(plot)], a.shape, t, invert=True) & valid
            m_ring = geometry_mask([mapping(ring)], a.shape, t, invert=True) & valid
            if m_plot.sum() < 50 or m_ring.sum() < 50:
                return None
            out[f"{pol}_plot"] = 10 * np.log10(np.mean(a[m_plot]))  # average in linear power, then dB
            out[f"{pol}_ring"] = 10 * np.log10(np.mean(a[m_ring]))
    except Exception as e:
        print(f"  ! {item.id}: {type(e).__name__}: {e}")
        return None
    return out


def find_split(df, lo, hi):
    """Best split date inside [lo, hi]: largest drop of mean(diff) before vs after."""
    best = None
    for i in range(1, len(df)):
        d_after = df["date"].iloc[i]
        if not (lo < d_after <= hi + timedelta(days=1)):
            continue
        before, after = df["vh_diff"].iloc[:i], df["vh_diff"].iloc[i:]
        if len(before) < 3 or len(after) < 3:
            continue
        drop = before.mean() - after.mean()
        if best is None or drop > best[0]:
            best = (drop, i)
    return best


def run(pid, geojson):
    import planetary_computer as pc
    from pystac_client import Client
    geom = s.load_polygon(geojson)
    cut = json.loads((CACHE / f"{pid}_cut.json").read_text(encoding="utf-8"))
    if not cut.get("cut_detected"):
        raise SystemExit("No optical cut detected - nothing to confirm.")
    lo, hi = date.fromisoformat(cut["last_intact_date"]), date.fromisoformat(cut["cut_date"])
    start, end = lo - timedelta(days=PAD_DAYS), hi + timedelta(days=PAD_DAYS)

    client = Client.open(PC_STAC, modifier=pc.sign_inplace)
    items = list(client.search(collections=["sentinel-1-rtc"], intersects=geom.__geo_interface__,
                               datetime=f"{start}/{end}").items())
    print(f"Sentinel-1 RTC: {len(items)} scenes {start}..{end}")
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = [r for r in ex.map(lambda it: read_scene(it, geom), items) if r]
    df = pd.DataFrame(rows).sort_values("time").reset_index(drop=True)
    df["vh_diff"] = df["vh_plot"] - df["vh_ring"]
    df["vv_diff"] = df["vv_plot"] - df["vv_ring"]
    df.to_csv(CACHE / f"{pid}_s1.csv", index=False)

    best = find_split(df, lo, hi)
    res = {"source": "Copernicus Sentinel-1 RTC (Microsoft Planetary Computer), VH plot vs forest ring",
           "n_scenes": len(df), "optical_window": [str(lo), str(hi)], "confirmed": False}
    if best:
        drop, i = best
        res.update(vh_drop_db=round(float(drop), 2),
                   vv_drop_db=round(float(df["vv_diff"].iloc[:i].mean() - df["vv_diff"].iloc[i:].mean()), 2),
                   last_radar_before=str(df["date"].iloc[i - 1]), first_radar_after=str(df["date"].iloc[i]),
                   confirmed=bool(drop >= MIN_DROP_DB))
    (CACHE / f"{pid}_s1.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    plot_series(pid, df, res, lo, hi)
    return res


def plot_series(pid, df, res, lo, hi):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 3.6))
    t = pd.to_datetime(df["date"])
    ax.axvspan(pd.Timestamp(lo), pd.Timestamp(hi), color="#ddd", label="optical gap (clouds/snow)")
    if res.get("confirmed"):
        ax.axvspan(pd.Timestamp(res["last_radar_before"]), pd.Timestamp(res["first_radar_after"]),
                   color="#d62828", alpha=0.35, label="radar: cut happened here")
    ax.plot(t, df["vh_diff"], "o-", ms=3, color="#1d4e89", label="VH plot − surrounding forest (dB)")
    ax.axhline(0, color="#999", lw=0.8)
    ax.set_ylabel("dB")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_title(f"Plot {pid}: Sentinel-1 radar sees through clouds\n"
                 "Contains modified Copernicus Sentinel-1 data", fontsize=10)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(CACHE / f"{pid}_s1.png", dpi=110)
    plt.close(fig)
    print(f"Saved {CACHE / f'{pid}_s1.png'}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--geojson", required=True)
    a = ap.parse_args()
    run(a.id, a.geojson)
