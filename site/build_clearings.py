"""Detect all forest clearings in wide Sentinel-2 windows (Lithuania).

Method: NBR + NDVI differencing on two clear summer Sentinel-2 L2A scenes
(Earth Search STAC, Element84 / AWS, no key), masked to Hansen GFC
treecover2000 >= 30% (GFC-2024-v1.12), morphological opening/closing,
minimum area 0.4 ha, then polygonize. Hansen lossyear (through 2024) is
attached as a cross-check; 2025–2026 cuts will not appear in Hansen.

Permit status is left as 'not checked': the VMT cutting-permit map is public
(https://atvira.amvmt.lt/) but no machine-readable layer could be queried here.
"""
import json, math, sys
from pathlib import Path
from datetime import date

import numpy as np

def _erode(m, r=1):
    m = m.astype(bool)
    out = m.copy()
    for dy in range(-r, r+1):
        for dx in range(-r, r+1):
            if dx==0 and dy==0: continue
            out &= np.roll(np.roll(m, dy, 0), dx, 1)
    return out
def _dilate(m, r=1):
    m = m.astype(bool)
    out = m.copy()
    for dy in range(-r, r+1):
        for dx in range(-r, r+1):
            if dx==0 and dy==0: continue
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out
def binary_opening(m, iterations=1):
    for _ in range(iterations):
        m = _erode(m); m = _dilate(m)
    return m
def binary_closing(m, iterations=1):
    for _ in range(iterations):
        m = _dilate(m); m = _erode(m)
    return m

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import satellite as S

from shapely.geometry import box, shape, mapping, Point
from shapely.ops import transform as shp_transform
from pyproj import Transformer
from rasterio.features import shapes, geometry_mask
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[1]
OUT_IMG = ROOT / "site" / "assets" / "clear"
OUT_JS = ROOT / "site" / "landing" / "clearings.js"
OUT_IMG.mkdir(parents=True, exist_ok=True)

HANSEN = "https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/Hansen_GFC-2024-v1.12_{layer}_60N_020E.tif"
MIN_HA = 0.4
NDVI_FOREST, NDVI_DROP, NBR_DROP, NDVI_AFTER = 0.55, 0.22, 0.18, 0.50

AOIS = [
    dict(id="kruuda", name="Kazlų Rūda forest", center=(23.57517, 54.73131), half_m=8000,
         before=("2025-08-15", "2025-09-20"), after=("2026-06-10", "2026-07-20")),
    dict(id="dainava", name="Dainava forest, Varėna", center=(24.48, 54.06), half_m=7000,
         before=("2025-06-01", "2025-09-20"), after=("2026-06-01", "2026-08-15")),
]


def aoi_geom(lon, lat, half_m):
    fwd = Transformer.from_crs(4326, 32634, always_xy=True)
    inv = Transformer.from_crs(32634, 4326, always_xy=True)
    x, y = fwd.transform(lon, lat)
    return shp_transform(inv.transform, box(x - half_m, y - half_m, x + half_m, y + half_m))


def pick(items, geom, start, end, label):
    """Clearest scene over the whole box, penalising SCL 0/1/3/8/9/10."""
    from shapely.geometry import shape as sh
    scored = []
    with __import__("rasterio").Env(**S.GDAL_ENV):
        for it in items:
            if not (date.fromisoformat(start) <= it.datetime.date() <= date.fromisoformat(end)):
                continue
            if S.item_epsg(it) != 32634:
                continue
            try:
                epsg = S.item_epsg(it)
                # light 20 m SCL read over the box via a temporary grid
            except Exception:
                continue
            scored.append(it)
    # We'll score properly with a grid once we have a candidate list; coarse STAC cloud first
    items = [it for it in items if date.fromisoformat(start) <= it.datetime.date() <= date.fromisoformat(end) and S.item_epsg(it) == 32634]
    items.sort(key=lambda it: (it.properties.get("eo:cloud_cover", 100), it.datetime))
    print(label, "candidates", len(items), "lowest cloud", [(it.datetime.date().isoformat(), it.id, round(it.properties.get("eo:cloud_cover", -1), 1)) for it in items[:6]])
    return items


def score_scl(it, grid):
    import rasterio
    try:
        scl = grid.read(it.assets["scl"].href, 20)
    except Exception as e:
        print("  scl fail", it.id, e)
        return -1
    bad = np.isin(scl, (0, 1, 3, 8, 9, 10))
    return float(1 - bad.mean())


def read_ref(it, grid, key, res):
    s, o = S.band_scale(it, key)
    return grid.read(it.assets[key].href, res).astype("float32") * s + o


def rgb_img(r, g, b, size):
    a = np.clip(np.dstack([r, g, b]) / 0.13, 0, 1) ** 0.85
    im = Image.fromarray((a * 255).astype("uint8"))
    if size != im.size:
        im = im.resize(size, Image.LANCZOS)
    return im


def hansen_window(bounds, layer):
    """Read a Hansen GFC window (WGS84). bounds = (w,s,e,n)."""
    import rasterio
    from rasterio.windows import from_bounds
    url = f"/vsicurl/{HANSEN.format(layer=layer)}"
    with rasterio.Env(**S.GDAL_ENV):
        with rasterio.open(url) as src:
            win = from_bounds(*bounds, src.transform)
            arr = src.read(1, window=win, boundless=True, fill_value=0)
            tf = src.window_transform(win)
    return arr, tf


def detect(ndvi_b, ndvi_a, nbr_b, nbr_a, scl_b, scl_a, forest, transform, min_ha=MIN_HA):
    clear = np.isin(scl_b, (4, 5, 6, 7)) & np.isin(scl_a, (4, 5, 6, 7))
    valid = clear & forest & np.isfinite(ndvi_b) & np.isfinite(ndvi_a)
    drop_n = (ndvi_b - ndvi_a) >= NDVI_DROP
    drop_b = np.isfinite(nbr_b) & np.isfinite(nbr_a) & ((nbr_b - nbr_a) >= NBR_DROP)
    mask = valid & (ndvi_b >= NDVI_FOREST) & (ndvi_a <= NDVI_AFTER) & (drop_n | drop_b)
    mask = binary_opening(mask, iterations=1)
    mask = binary_closing(mask, iterations=2)
    # polygonize
    polys = []
    for geom, val in shapes(mask.astype(np.uint8), mask=mask, transform=transform):
        g = shape(geom)
        ha = g.area / 10_000
        if ha < min_ha:
            continue
        g = g.simplify(15, preserve_topology=True)
        if g.is_empty:
            continue
        polys.append((g, ha))
    return polys


def process(aoi):
    import rasterio
    lon, lat = aoi["center"]
    geom = aoi_geom(lon, lat, aoi["half_m"])
    print("\n===", aoi["name"], "box", aoi["half_m"] * 2 / 1000, "km")
    items = S.search(geom, aoi["before"][0], aoi["after"][1], max_cloud=40)
    grid = S.Grid(geom, 32634, pad_m=0)
    print("grid", grid.w, "x", grid.h)
    before_cands = pick(items, geom, *aoi["before"], "before")
    after_cands = pick(items, geom, *aoi["after"], "after")

    def best(cands, tag):
        import rasterio
        scored = []
        with rasterio.Env(**S.GDAL_ENV):
            for it in cands[:12]:
                sc = score_scl(it, grid)
                print(f"  {tag}", it.datetime.date(), it.id, "clear", round(sc, 3), "cloud", round(it.properties.get("eo:cloud_cover", -1), 1))
                scored.append((sc, it))
        if not scored:
            raise RuntimeError(f"no {tag} scenes for {aoi['id']}")
        return max(scored, key=lambda x: x[0])

    import rasterio
    with rasterio.Env(**S.GDAL_ENV):
        bsc, bit = best(before_cands, "before")
        asc, ait = best(after_cands, "after")
        print("picked", bit.datetime.date(), bsc, "->", ait.datetime.date(), asc)
        bands = {}
        for tag, it in (("b", bit), ("a", ait)):
            for k, res in (("red", 10), ("green", 10), ("blue", 10), ("nir", 10), ("swir22", 20), ("scl", 20)):
                if k == "scl":
                    bands[f"{tag}_{k}"] = grid.read(it.assets[k].href, res)
                else:
                    bands[f"{tag}_{k}"] = read_ref(it, grid, k, res)

    def ndvi(r, n):
        with np.errstate(invalid="ignore", divide="ignore"):
            return (n - r) / (n + r)

    def nbr(n, s):
        with np.errstate(invalid="ignore", divide="ignore"):
            return (n - s) / (n + s)

    ndvi_b, ndvi_a = ndvi(bands["b_red"], bands["b_nir"]), ndvi(bands["a_red"], bands["a_nir"])
    nbr_b, nbr_a = nbr(bands["b_nir"], bands["b_swir22"]), nbr(bands["a_nir"], bands["a_swir22"])

    # Hansen forest prior, resampled onto the 10 m grid
    w, s, e, n = geom.bounds
    tc, tf_h = hansen_window((w, s, e, n), "treecover2000")
    ly, _ = hansen_window((w, s, e, n), "lossyear")
    # map each 10 m pixel to Hansen
    inv = Transformer.from_crs(32634, 4326, always_xy=True)
    rows, cols = np.indices((grid.h, grid.w))
    xs = grid.minx + (cols + 0.5) * 10
    ys = grid.maxy - (rows + 0.5) * 10
    lons, lats = inv.transform(xs, ys)
    # Hansen affine
    # x = tf.a * col + tf.c ; y = tf.e * row + tf.f
    hcol = np.int32(np.floor((lons - tf_h.c) / tf_h.a))
    hrow = np.int32(np.floor((lats - tf_h.f) / tf_h.e))
    hcol = np.clip(hcol, 0, tc.shape[1] - 1)
    hrow = np.clip(hrow, 0, tc.shape[0] - 1)
    forest = tc[hrow, hcol] >= 30
    lossy = ly[hrow, hcol]

    polys = detect(ndvi_b, ndvi_a, nbr_b, nbr_a, bands["b_scl"], bands["a_scl"], forest, grid.transform)
    print("detected", len(polys), "clearings,", round(sum(h for _, h in polys), 1), "ha")

    # output size
    side = 1400
    scale = side / grid.w
    img_w = side
    img_h = int(round(grid.h * scale))

    before_im = rgb_img(bands["b_red"], bands["b_green"], bands["b_blue"], (img_w, img_h))
    after_im = rgb_img(bands["a_red"], bands["a_green"], bands["a_blue"], (img_w, img_h))

    # LT1 reference
    lt1 = shape(json.load(open(ROOT / "plots" / "LT1.geojson"))["features"][0]["geometry"])
    fwd = Transformer.from_crs(4326, 32634, always_xy=True)
    lt1_utm = shp_transform(fwd.transform, lt1)

    def to_px(g):
        pts = []
        if g.geom_type == "MultiPolygon":
            g = max(g.geoms, key=lambda x: x.area)
        for x, y in g.exterior.coords:
            px = (x - grid.minx) / 10 * scale
            py = (grid.maxy - y) / 10 * scale
            pts.append([round(px, 1), round(py, 1)])
        return pts

    inv = Transformer.from_crs(32634, 4326, always_xy=True)
    clearings = []
    for i, (g, ha) in enumerate(sorted(polys, key=lambda t: -t[1]), 1):
        cx, cy = g.representative_point().x, g.representative_point().y
        clon, clat = inv.transform(cx, cy)
        # hansen mode inside polygon
        mask_p = geometry_mask([mapping(g)], (grid.h, grid.w), grid.transform, invert=True)
        years = lossy[mask_p]
        years = years[years > 0]
        hansen = int(np.bincount(years).argmax()) + 2000 if len(years) > 5 and (years.size / max(mask_p.sum(), 1) > 0.2) else None
        is_lt1 = g.intersects(lt1_utm) and aoi["id"] == "kruuda"
        clearings.append({
            "id": f"{aoi['id']}-{i}",
            "ha": round(ha, 2),
            "lon": round(clon, 5), "lat": round(clat, 5),
            "ring": to_px(g),
            "ll": [[round(inv.transform(x, y)[0], 5), round(inv.transform(x, y)[1], 5)] for x, y in (g.exterior.coords if g.geom_type == "Polygon" else max(g.geoms, key=lambda x: x.area).exterior.coords)],
            "hansen": hansen,
            "permit": "not_checked",
            "lt1": is_lt1,
        })

    # draw a preview with all outlines
    prev = after_im.copy()
    dr = ImageDraw.Draw(prev)
    for c in clearings:
        col = (255, 80, 80) if c["lt1"] else (0, 255, 255)
        dr.line([tuple(p) for p in c["ring"]], fill=col, width=3 if c["lt1"] else 2)
    prev.save(OUT_IMG / f"{aoi['id']}_preview.jpg", quality=85)

    before_im.save(OUT_IMG / f"{aoi['id']}_before.jpg", quality=86)
    after_im.save(OUT_IMG / f"{aoi['id']}_after.jpg", quality=86)

    return {
        "id": aoi["id"], "name": aoi["name"],
        "before": f"assets/clear/{aoi['id']}_before.jpg",
        "after": f"assets/clear/{aoi['id']}_after.jpg",
        "dates": [bit.datetime.date().isoformat(), ait.datetime.date().isoformat()],
        "scenes": [bit.id, ait.id],
        "clear_frac": [round(bsc, 3), round(asc, 3)],
        "bbox": [round(w, 5), round(s, 5), round(e, 5), round(n, 5)],
        "width_km": round(aoi["half_m"] * 2 / 1000, 1),
        "img": [img_w, img_h],
        "n": len(clearings),
        "ha": round(sum(c["ha"] for c in clearings), 1),
        "clearings": clearings,
    }


def main():
    regions = []
    for aoi in AOIS:
        try:
            regions.append(process(aoi))
        except Exception as e:
            print("AOI FAILED", aoi["id"], type(e), e)
            import traceback; traceback.print_exc()
    data = {
        "method": "Sentinel-2 L2A NBR and NDVI differencing between two clear summer scenes, masked to Hansen GFC treecover2000 ≥ 30 %, morphological opening/closing, polygons ≥ 0.4 ha.",
        "sources": [
            "Copernicus Sentinel-2 L2A via Earth Search STAC (Element84, AWS)",
            "Hansen / UMD Global Forest Change v1.12 (treecover2000 and lossyear through 2024), Hansen et al. 2013",
        ],
        "permit": "not_checked",
        "permit_note": "Lithuania’s forest service (VMT) publishes a public cutting-permit map at atvira.amvmt.lt. No machine-readable permit layer could be queried from this environment, so clearings are not classified against permits.",
        "regions": regions,
    }
    OUT_JS.write_text("window.CLEARINGS=" + json.dumps(data, separators=(",", ":")) + ";\n")
    print("wrote", OUT_JS, "regions", [(r["id"], r["n"], r["ha"], r["dates"]) for r in regions])


if __name__ == "__main__":
    main()
