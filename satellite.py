"""Satellite ledger: when was a plot cut, and how many hectares? (Copernicus Sentinel-2 L2A)

Data: Earth Search STAC (Element84, free, no key) -> Sentinel-2 L2A COGs on AWS.
Method:
  1. STAC search by polygon over a 12-24 month range.
  2. Pick one UTM CRS (the most common among scenes) and build a fixed 10 m grid around the
     plot, so every scene lands on the same pixels (scenes from other UTM zones are skipped;
     every acquisition is also delivered in a same-zone tile when the plot lies inside one).
  3. Per scene: read red (B04), nir (B08) at 10 m and SCL at 20 m -> 2x2 upsampled to 10 m.
     Keep pixels with SCL = vegetation(4) / bare soil(5); drop scenes < MIN_CLEAR clear.
     When a date is split across tiles, keep the tile with the most clear pixels.
  4. Per pixel NDVI time series -> a pixel is "cut" when it was forest (NDVI >= HIGH) and
     then drops below LOW for two clear growing-season observations in a row.
  5. Plot result: cut hectares (cut pixels x 0.01 ha), first date cutting is seen, last
     date the plot was seen intact.

Usage:
  python satellite.py --id LT1 --geojson plots/LT1.geojson --start 2025-04-01 --end 2026-11-28
  python satellite.py --id LT1 --geojson plots/LT1.geojson --from-cache     (re-run detection only)
Writes cache/<id>_cut.json, cache/<id>_ndvi.csv, cache/<id>_pixels.npz, cache/<id>_before_after.png
"""
import argparse
import json
import math
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
EARTH_SEARCH = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"

CLEAR_SCL = (4, 5)          # vegetation, not-vegetated (bare soil)
MIN_CLEAR = 0.6             # min share of plot pixels clear for a scene to count
MAX_SCENE_CLOUD = 80        # STAC pre-filter on whole-tile cloud cover (%)
HIGH, LOW = 0.6, 0.4        # NDVI: forest vs cut
DROP = 0.25                 # ...or NDVI fell this much below the pixel's recent forest level
GROWING_MONTHS = range(3, 12)  # Mar-Nov: Dec-Feb has snow and very low sun
SUMMER_MONTHS = range(5, 10)   # May-Sep: a cut must still be visible here (rules out leaf-off birch)
MIN_CUT_HA = 0.3
PIXEL_HA = 0.01             # one 10 m x 10 m pixel

GDAL_ENV = dict(
    AWS_NO_SIGN_REQUEST="YES",
    GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
    CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.TIF",
    GDAL_HTTP_MAX_RETRY="4",
    GDAL_HTTP_RETRY_DELAY="1",
    VSI_CACHE="TRUE",
)


# ------------------------------------------------------------------ geometry helpers
def load_polygon(path):
    from shapely.geometry import shape
    gj = json.loads(Path(path).read_text(encoding="utf-8"))
    if gj.get("type") == "FeatureCollection":
        gj = gj["features"][0]
    if gj.get("type") == "Feature":
        gj = gj["geometry"]
    return shape(gj)


def to_crs(geom, epsg):
    from pyproj import Transformer
    from shapely.ops import transform
    t = Transformer.from_crs(4326, epsg, always_xy=True)
    return transform(t.transform, geom)


def area_ha(geom):
    """Area of a lon/lat polygon in hectares (via its UTM zone)."""
    c = geom.centroid
    zone = int((c.x + 180) // 6) + 1
    return to_crs(geom, 32600 + zone if c.y >= 0 else 32700 + zone).area / 10_000


def item_epsg(item):
    p = item.properties
    if p.get("proj:epsg"):
        return int(p["proj:epsg"])
    code = p.get("proj:code") or item.assets["red"].extra_fields.get("proj:code", "")
    return int(str(code).split(":")[-1])


class Grid:
    """Fixed 10 m grid around the plot, snapped to 20 m so 10 m and 20 m bands align exactly."""

    def __init__(self, geom_ll, epsg, pad_m=60):
        from rasterio.features import geometry_mask
        from rasterio.transform import from_origin
        from shapely.geometry import mapping
        self.epsg = epsg
        self.geom = to_crs(geom_ll, epsg)
        minx, miny, maxx, maxy = self.geom.buffer(pad_m).bounds
        self.minx = math.floor(minx / 20) * 20
        self.maxy = math.ceil(maxy / 20) * 20
        self.w = int(math.ceil((maxx - self.minx) / 20)) * 2
        self.h = int(math.ceil((self.maxy - miny) / 20)) * 2
        self.transform = from_origin(self.minx, self.maxy, 10, 10)
        self.inside = geometry_mask([mapping(self.geom)], (self.h, self.w), self.transform, invert=True)

    def read(self, href, res):
        """Read a band on this grid (res = 10 or 20 m). 20 m bands are upsampled by 2x2 repeat."""
        import rasterio
        from rasterio.windows import Window
        f = 1 if res == 10 else 2
        with rasterio.open(href) as src:
            col = round((self.minx - src.transform.c) / res)
            row = round((src.transform.f - self.maxy) / res)
            win = Window(col, row, self.w // f, self.h // f)
            arr = src.read(1, window=win, boundless=True, fill_value=0)
        if f == 2:
            arr = arr.repeat(2, axis=0).repeat(2, axis=1)
        return arr


# ------------------------------------------------------------------ STAC + reading
def search(geom_ll, start, end, max_cloud=MAX_SCENE_CLOUD):
    from pystac_client import Client
    client = Client.open(EARTH_SEARCH)
    s = client.search(collections=[COLLECTION], intersects=geom_ll.__geo_interface__,
                      datetime=f"{start}/{end}", query={"eo:cloud_cover": {"lt": max_cloud}},
                      max_items=2000)
    items = list(s.items())
    print(f"STAC: {len(items)} Sentinel-2 L2A scenes {start}..{end} with tile cloud < {max_cloud}%")
    return items


def band_scale(item, key):
    """Reflectance = DN * scale + offset (handles the -0.1 offset of processing baseline >= 04.00)."""
    rb = item.assets[key].extra_fields.get("raster:bands", [{}])[0]
    # Earth Search already removed the offset when earthsearch:boa_offset_applied is True,
    # but still lists offset=-0.1 in raster:bands. Applying it twice gives negative red.
    if item.properties.get("earthsearch:boa_offset_applied"):
        return rb.get("scale", 0.0001), 0.0
    return rb.get("scale", 0.0001), rb.get("offset", 0.0)


def read_scene(item, grid):
    """Return (date, ndvi array on grid with NaN for unclear, clear fraction) or None."""
    try:
        red = grid.read(item.assets["red"].href, 10).astype("float32")
        nir = grid.read(item.assets["nir"].href, 10).astype("float32")
        scl = grid.read(item.assets["scl"].href, 20)
    except Exception as e:  # network hiccup on one scene should not kill the run
        print(f"  ! {item.id}: {type(e).__name__}: {e}")
        return None
    rs, ro = band_scale(item, "red")
    ns, no = band_scale(item, "nir")
    valid = np.isin(scl, CLEAR_SCL) & (red > 0) & (nir > 0)
    r, n = red * rs + ro, nir * ns + no
    with np.errstate(invalid="ignore", divide="ignore"):
        ndvi = np.where(valid, (n - r) / (n + r), np.nan).astype("float32")
    clear = float(valid[grid.inside].mean())
    return item.datetime.date(), ndvi, clear


def build_stack(geom_ll, start, end):
    from shapely.geometry import shape
    items = search(geom_ll, start, end)
    if not items:
        raise SystemExit("No scenes found - check polygon (lon/lat order?) and date range.")
    epsg = Counter(item_epsg(i) for i in items).most_common(1)[0][0]
    # Keep scenes in the chosen CRS whose footprint fully contains the plot; one per date.
    per_date = {}
    for it in items:
        if item_epsg(it) == epsg and shape(it.geometry).contains(geom_ll):
            per_date.setdefault(it.datetime.date(), []).append(it)
    grid = Grid(geom_ll, epsg)
    print(f"Grid EPSG:{epsg}, {grid.w}x{grid.h} px, plot {grid.inside.sum()} px "
          f"({grid.inside.sum() * PIXEL_HA:.2f} ha). Reading {sum(map(len, per_date.values()))} "
          f"scenes on {len(per_date)} dates...")

    import rasterio
    flat = [it for its in per_date.values() for it in its]
    with rasterio.Env(**GDAL_ENV):
        with ThreadPoolExecutor(max_workers=8) as ex:
            results = list(ex.map(lambda it: (it, read_scene(it, grid)), flat))

    best = {}  # date -> (clear, ndvi, item)  (split tiles: keep the clearest)
    for it, res in results:
        if res is None:
            continue
        d, ndvi, clear = res
        if d not in best or clear > best[d][0]:
            best[d] = (clear, ndvi, it)
    rows = [{"date": d, "item": v[2].id, "clear_frac": round(v[0], 3),
             "ndvi_median": float(np.nanmedian(v[1][grid.inside])) if v[0] > 0 else np.nan}
            for d, v in sorted(best.items())]
    summary = pd.DataFrame(rows)
    keep = [d for d, v in sorted(best.items()) if v[0] >= MIN_CLEAR]
    stack = np.stack([best[d][1] for d in keep]) if keep else np.empty((0, grid.h, grid.w))
    print(f"{len(keep)} of {len(best)} dates are >= {MIN_CLEAR:.0%} clear over the plot")
    return grid, summary, keep, stack, {d: best[d][2] for d in keep}


# ------------------------------------------------------------------ detection
def detect_cut(dates, stack, inside):
    """Per-pixel cut detection. dates: list[date]; stack: (T, H, W) NDVI with NaN = unclear."""
    T = len(dates)
    season = np.array([d.month in GROWING_MONTHS for d in dates])
    px = stack[:, inside]  # (T, N)
    N = px.shape[1]
    cut_idx = np.full(N, -1)
    summer = np.array([d.month in SUMMER_MONTHS for d in dates])
    for j in range(N):
        v = px[:, j]
        obs = [t for t in range(T) if season[t] and not np.isnan(v[t])]
        forest = []  # recent forest-level NDVI values
        for k, t in enumerate(obs):
            if v[t] >= HIGH:
                forest = (forest + [v[t]])[-3:]
                continue
            if not forest:
                continue
            level = float(np.median(forest))
            is_cut = lambda x: x < LOW or level - x >= DROP
            if not is_cut(v[t]):
                continue
            later = obs[k + 1:]
            nxt_ok = not later or is_cut(v[later[0]])
            summer_after = [u for u in later if summer[u]]
            summer_ok = not summer_after or is_cut(v[summer_after[0]])
            if nxt_ok and summer_ok:
                cut_idx[j] = t
                break
    cut = cut_idx >= 0
    cut_ha = round(float(cut.sum() * PIXEL_HA), 2)
    out = {"cut_detected": cut_ha >= MIN_CUT_HA, "cut_ha": cut_ha if cut_ha >= MIN_CUT_HA else 0.0,
           "cut_pixels": int(cut.sum()), "plot_pixels": int(N)}
    if out["cut_detected"]:
        first = int(np.percentile(cut_idx[cut], 10))   # cutting has clearly started
        done = int(np.percentile(cut_idx[cut], 90))    # cutting essentially finished
        before = [t for t in range(first) if season[t]] or list(range(first))
        out.update(cut_date=dates[first].isoformat(),
                   last_intact_date=dates[before[-1]].isoformat() if before else None,
                   cut_complete_date=dates[done].isoformat())
    else:
        out.update(cut_date=None, last_intact_date=None, cut_complete_date=None)
    out["cut_map"] = cut_idx
    return out


# ------------------------------------------------------------------ image export
def export_before_after(pid, grid, dates, stack, items, res):
    """2x2 PNG: true colour + NDVI, before vs after, plot outline drawn."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import rasterio

    clear = [(np.isfinite(stack[t][grid.inside]).mean(), t) for t in range(len(dates))]
    if res["cut_detected"]:
        b_lim = date.fromisoformat(res["last_intact_date"] or res["cut_date"])
        a_lim = date.fromisoformat(res["cut_complete_date"])
        pre = [(c + (dates[t].month in SUMMER_MONTHS), t) for c, t in clear if dates[t] <= b_lim]
        post = [(c + (dates[t].month in SUMMER_MONTHS), t) for c, t in clear if dates[t] >= a_lim]
    else:
        pre, post = clear[: len(clear) // 2], clear[len(clear) // 2:]
    if not pre or not post:
        print("Not enough clear scenes for a before/after image.")
        return None
    tb, ta = max(pre)[1], max(post)[1]

    def rgb(t):
        with rasterio.Env(**GDAL_ENV):
            bands = []
            for key in ("red", "green", "blue"):
                s, o = band_scale(items[dates[t]], key)
                bands.append(grid.read(items[dates[t]].assets[key].href, 10) * s + o)
        return np.clip(np.dstack(bands) / 0.15, 0, 1)  # simple stretch for forest scenes

    inv = ~grid.transform
    ring = [inv * xy for xy in grid.geom.exterior.coords]
    fig, ax = plt.subplots(2, 2, figsize=(9, 9))
    for col, t, label in ((0, tb, "BEFORE"), (1, ta, "AFTER")):
        ax[0, col].imshow(rgb(t))
        ax[1, col].imshow(stack[t], cmap="RdYlGn", vmin=0, vmax=0.9)
        for row in (0, 1):
            ax[row, col].plot(*zip(*ring), color="cyan" if row == 0 else "black", lw=2)
            ax[row, col].set_axis_off()
        ax[0, col].set_title(f"{label}  {dates[t]}  (true colour)")
        ax[1, col].set_title(f"{label}  {dates[t]}  (NDVI)")
    fig.suptitle(f"Plot {pid}: {res['cut_ha']} ha cut, first seen {res['cut_date']}\n"
                 "Contains modified Copernicus Sentinel-2 data", fontsize=11)
    fig.tight_layout()
    out = CACHE / f"{pid}_before_after.png"
    fig.savefig(out, dpi=110)
    plt.close(fig)
    print(f"Saved {out}")
    return out


class fetch_items(dict):
    """date -> STAC item, fetched lazily by id (only the two image dates get downloaded)."""

    def __getitem__(self, d):
        v = super().__getitem__(d)
        if isinstance(v, str):
            from pystac_client import Client
            v = Client.open(EARTH_SEARCH).get_collection(COLLECTION).get_item(v)
            self[d] = v
        return v


# ------------------------------------------------------------------ main
def run(pid, geojson, start, end, from_cache=False):
    CACHE.mkdir(exist_ok=True)
    geom = load_polygon(geojson)
    npz = CACHE / f"{pid}_pixels.npz"
    if from_cache and npz.exists():
        z = np.load(npz, allow_pickle=True)
        grid = Grid(geom, int(z["epsg"]))
        dates = [date.fromisoformat(d) for d in z["dates"]]
        stack = z["stack"]
        items = fetch_items(dict(zip(dates, z["item_ids"]))) if "item_ids" in z else None
    else:
        grid, summary, dates, stack, items = build_stack(geom, start, end)
        summary.to_csv(CACHE / f"{pid}_ndvi.csv", index=False)
        np.savez_compressed(npz, stack=stack, dates=np.array([d.isoformat() for d in dates]),
                            epsg=grid.epsg, item_ids=np.array([items[d].id for d in dates]))

    res = detect_cut(dates, stack, grid.inside)
    res.pop("cut_map")
    res.update(source="Copernicus Sentinel-2 L2A (Earth Search), NDVI drop", plot_id=pid,
               polygon_area_ha=round(area_ha(geom), 2), date_range=[str(start), str(end)],
               n_clear_scenes=len(dates), method=dict(HIGH=HIGH, LOW=LOW, MIN_CLEAR=MIN_CLEAR,
                                                      clear_scl=list(CLEAR_SCL)))
    (CACHE / f"{pid}_cut.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    if items is not None:
        export_before_after(pid, grid, dates, stack, items, res)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--geojson", required=True)
    ap.add_argument("--start", default="2025-01-01")
    ap.add_argument("--end", default=date.today().isoformat())
    ap.add_argument("--from-cache", action="store_true")
    a = ap.parse_args()
    os.environ.update(GDAL_ENV)
    run(a.id, a.geojson, a.start, a.end, a.from_cache)
