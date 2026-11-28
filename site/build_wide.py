"""Wide-context Sentinel-2 true-colour before/after for LT1 (4 km x 4 km), for the landing page.
Data: Copernicus Sentinel-2 L2A via Earth Search STAC (Element84, AWS, no key), same source as satellite.py.
Picks the clearest summer scene before the cut (2025) and after it (2026) using the SCL band over the whole box.
Writes site/assets/lt1_wide_before.jpg, lt1_wide_after.jpg and prints the chosen dates.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import satellite as S
from shapely.geometry import shape, box
import rasterio
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]
geom = shape(json.load(open(ROOT / "plots" / "LT1.geojson"))["features"][0]["geometry"])
c = geom.centroid
HALF = 2000  # m -> 4 km box
STOP = False

def grid_for(epsg):
    g = S.to_crs(c, epsg); return g.x - HALF, g.y + HALF

def read(href, minx, maxy, res, n):
    with rasterio.open(href) as src:
        col = round((minx - src.transform.c) / res); row = round((src.transform.f - maxy) / res)
        return src.read(1, window=Window(col, row, n, n), boundless=True, fill_value=0)

def best(start, end):
    dl = 0.03
    items = S.search(box(c.x - dl, c.y - dl, c.x + dl, c.y + dl), start, end, max_cloud=20)
    scored = []
    for it in items:
        epsg = S.item_epsg(it); minx, maxy = grid_for(epsg)
        try:
            scl = read(it.assets["scl"].href, minx, maxy, 20, 2 * HALF // 20)
        except Exception as e:
            print("skip", it.id, e); continue
        clear = float(1 - np.isin(scl, (0, 1, 3, 8, 9, 10)).mean())
        scored.append((clear, it.datetime.date(), it)); print(it.datetime.date(), it.id, round(clear, 3))
        if clear > 0.995 and STOP: break
    return max(scored, key=lambda x: (x[0], x[1]))

def rgb(it):
    epsg = S.item_epsg(it); minx, maxy = grid_for(epsg); n = 2 * HALF // 10
    bands = []
    for k in ("red", "green", "blue"):
        s, o = S.band_scale(it, k); bands.append(read(it.assets[k].href, minx, maxy, 10, n) * s + o)
    a = np.clip(np.dstack(bands) / 0.13, 0, 1) ** 0.85
    im = Image.fromarray((a * 255).astype("uint8")).resize((800, 800), Image.LANCZOS)
    g = S.to_crs(geom, epsg); dr = ImageDraw.Draw(im)
    pts = [((x - minx) / 10 * 2, (maxy - y) / 10 * 2) for x, y in g.exterior.coords]
    dr.line(pts + [pts[0]], fill=(0, 255, 255), width=3)
    return im

with rasterio.Env(**S.GDAL_ENV):
    b = best("2025-06-01", "2025-09-30"); a = best("2026-05-15", "2026-09-30")
    for tag, (cl, d, it) in (("before", b), ("after", a)):
        rgb(it).save(ROOT / "site" / "assets" / f"lt1_wide_{tag}.jpg", quality=86)
        print(tag, d, it.id, "clear", round(cl, 3))
