"""Sample a planned sensor network in European forest.

Forest mask: Hansen / UMD Global Forest Change v1.12 treecover2000 ≥ 30 %,
windowed reads via /vsicurl, cached at ~2 km.

Coverage: EU, EEA, UK, Switzerland, the western Balkans and Ukraine.
Every point sits in forest, and at least 15 km from the Russia (including
Kaliningrad) and Belarus borders. Lithuania’s existing points are kept.
Illustrative network in real forest — not a purchased deployment.
"""
import json, math, random, urllib.request, time
from pathlib import Path
import numpy as np
from shapely.geometry import shape, Point, MultiPolygon, Polygon
from shapely.ops import transform, unary_union
import pyproj

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "landing" / "sensors.js"
BORDER_DIR = ROOT / "cache" / "borders"
HANSEN_DIR = ROOT / "cache" / "hansen_coarse"
HANSEN_DIR.mkdir(parents=True, exist_ok=True)
BORDER_DIR.mkdir(parents=True, exist_ok=True)

# Keep the current Lithuanian network as a denser cluster.
KEEP_LT = [
    (24.6844, 55.8983), (21.5732, 55.9403), (23.5919, 56.0229), (23.6888, 54.6010),
    (25.8980, 55.6837), (24.2771, 55.0275), (22.8049, 56.1299), (22.4522, 55.4152),
    (25.2202, 55.0802), (24.4819, 54.4644), (23.3130, 55.5801), (24.6703, 56.2882),
    (25.2589, 54.6256), (25.8993, 55.1083), (23.3181, 55.1768), (25.1278, 55.5027),
    (22.2787, 56.3548), (22.1885, 55.7973), (21.5637, 55.4679), (24.0053, 55.5109),
    (25.5914, 56.0409), (24.0077, 54.1785), (23.1179, 54.3701), (23.3158, 56.3802),
]

# ISO A3 of countries the network may cover.
ALLOW_ISO = {
    # EU
    "AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU",
    "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT",
    "ROU", "SVK", "SVN", "ESP", "SWE",
    # EEA + UK + Switzerland
    "ISL", "NOR", "LIE", "GBR", "CHE",
    # western Balkans + Ukraine
    "SRB", "BIH", "MNE", "MKD", "ALB", "UKR",
}
# Natural Earth sometimes uses -99 for Kosovo; also match by name.
ALLOW_NAME = {"Kosovo"}

BUFFER_M = 15000
TARGET_N = 96          # 24 in Lithuania + ~72 across the rest of Europe
MIN_KM_EURO = 180      # spacing among new points
MIN_KM_FROM_LT = 80    # keep a clear edge around the Lithuanian cluster
UA = "ForestOS/1.0 (CASSINI hackathon; planned sensor network)"
NE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson"
HANSEN_TMPL = "/vsicurl/https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/Hansen_GFC-2024-v1.12_treecover2000_{lat}_{lon}.tif"

# 10° Hansen tiles that cover Europe (north edge, west edge).
TILES = []
for north in (80, 70, 60, 50, 40):
    for west in (-20, -10, 0, 10, 20, 30):
        TILES.append((north, west))


def tile_tag(north, west):
    lat = f"{north:02d}N"
    lon = f"{abs(west):03d}{'W' if west < 0 else 'E'}"
    return lat, lon


def _get(url, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 500:
        return dest
    print("download", dest.name)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    dest.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    return dest


def load_masks():
    ne_p = _get(NE_URL, BORDER_DIR / "ne_50m_admin_0_countries.geojson")
    feats = json.loads(ne_p.read_text())["features"]
    allow, rus, blr = [], None, None
    for f in feats:
        p = f["properties"]
        iso = (p.get("ISO_A3") or p.get("ADM0_A3") or "").upper()
        name = p.get("NAME") or p.get("ADMIN") or ""
        if iso == "RUS" or name in {"Russia", "Russian Federation"}:
            rus = shape(f["geometry"])
        elif iso == "BLR" or name == "Belarus":
            blr = shape(f["geometry"])
        if iso in ALLOW_ISO or name in ALLOW_NAME or (p.get("ADM0_A3") or "").upper() in ALLOW_ISO:
            allow.append(shape(f["geometry"]))
        # Kosovo fallback
        if name in ALLOW_NAME or (p.get("ADM0_A3") or "").upper() in {"KOS", "XKX"}:
            allow.append(shape(f["geometry"]))
    if rus is None or blr is None:
        raise SystemExit(f"missing RU/BY polygons rus={rus is not None} blr={blr is not None}")
    allowed = unary_union(allow)
    print("allowed countries geom ok, area deg²", round(allowed.area, 1), "n parts", len(allow))
    wgs = pyproj.CRS("EPSG:4326")
    laea = pyproj.CRS("EPSG:3035")
    to_m = pyproj.Transformer.from_crs(wgs, laea, always_xy=True).transform
    to_ll = pyproj.Transformer.from_crs(laea, wgs, always_xy=True).transform
    allowed_m = transform(to_m, allowed)
    # 15 km forbidden zone around RU and BY (including Kaliningrad, a Russian exclave)
    forbidden_m = transform(to_m, rus.union(blr)).buffer(BUFFER_M)
    safe_m = allowed_m.difference(forbidden_m)
    # keep it valid
    if not safe_m.is_valid:
        safe_m = safe_m.buffer(0)
    print("safe area km²", round(safe_m.area / 1e6))
    return safe_m, to_m, to_ll


def load_forest():
    """Download a ~2 km Hansen mosaic for Europe and return a lookup."""
    import rasterio
    from rasterio.windows import from_bounds
    env = dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", VSI_CACHE="TRUE")
    cells = {}
    with rasterio.Env(**env):
        for north, west in TILES:
            lat, lon = tile_tag(north, west)
            cache = HANSEN_DIR / f"{lat}_{lon}.npz"
            if cache.exists():
                z = np.load(cache)
                arr, x0, y1, dx, dy = z["arr"], float(z["x0"]), float(z["y1"]), float(z["dx"]), float(z["dy"])
                print(" cache", cache.name, arr.shape, "forest%", round(float((arr >= 30).mean()) * 100, 1))
            else:
                url = HANSEN_TMPL.format(lat=lat, lon=lon)
                t0 = time.time()
                try:
                    src = rasterio.open(url)
                except Exception as e:
                    print(" skip", lat, lon, e)
                    continue
                # 10° tile; read at 400 px ≈ 2.8 km
                W, S, E, N = west, north - 10, west + 10, north
                # clip to a generous Europe box to skip empty arctic/atlantic corners a bit
                W, S, E, N = max(W, -25), max(S, 34), min(E, 42), min(N, 73)
                if E <= W or N <= S:
                    src.close()
                    continue
                win = from_bounds(W, S, E, N, src.transform)
                h = max(40, int(round((N - S) / 10 * 400)))
                w = max(40, int(round((E - W) / 10 * 400)))
                arr = src.read(1, window=win, boundless=True, fill_value=0, out_dtype="uint8", out_shape=(h, w))
                src.close()
                dx = (E - W) / arr.shape[1]
                dy = (N - S) / arr.shape[0]
                x0, y1 = W, N
                np.savez_compressed(cache, arr=arr, x0=x0, y1=y1, dx=dx, dy=dy)
                print(f"  {lat}_{lon} {arr.shape} forest% {float((arr>=30).mean())*100:.1f} in {time.time()-t0:.1f}s")
            cells[(x0, y1, dx, dy)] = arr
    return cells


def is_forest(lon, lat, cells):
    for (x0, y1, dx, dy), arr in cells.items():
        col = int((lon - x0) / dx)
        row = int((y1 - lat) / dy)
        if 0 <= row < arr.shape[0] and 0 <= col < arr.shape[1]:
            h, w = arr.shape
            r0, r1 = max(0, row - 1), min(h, row + 2)
            c0, c1 = max(0, col - 1), min(w, col + 2)
            patch = arr[r0:r1, c0:c1]
            return float((patch >= 30).mean()) >= 0.5 and arr[row, col] >= 30
    return False


def main():
    safe_m, to_m, to_ll = load_masks()
    cells = load_forest()
    minx, miny, maxx, maxy = safe_m.bounds

    def ok_ll(lon, lat):
        x, y = to_m(lon, lat)
        return safe_m.covers(Point(x, y)) or safe_m.contains(Point(x, y))

    kept = []
    for lon, lat in KEEP_LT:
        if not ok_ll(lon, lat):
            print("WARNING drop LT keep", lat, lon)
            continue
        kept.append((lon, lat))
    print("kept LT", len(kept))

    # spacing helpers in metres (EPSG:3035)
    def xy(lon, lat):
        return to_m(lon, lat)

    lt_xy = [xy(lon, lat) for lon, lat in kept]

    def far_enough(lon, lat, others, min_m):
        x, y = xy(lon, lat)
        return all((x - ox) ** 2 + (y - oy) ** 2 >= min_m ** 2 for ox, oy in others)

    existing = list(kept)
    existing_xy = list(lt_xy)
    chosen = None
    need = TARGET_N
    for r_km, seed in ((180, 11), (160, 11), (150, 23), (140, 7), (130, 19), (120, 3), (110, 41)):
        rng = random.Random(seed)
        pts = list(existing)
        pts_xy = list(existing_xy)
        tries = 0
        max_tries = 80000
        while len(pts) < need and tries < max_tries:
            tries += 1
            x = rng.uniform(minx, maxx)
            y = rng.uniform(miny, maxy)
            if not (safe_m.covers(Point(x, y)) or safe_m.contains(Point(x, y))):
                continue
            lon, lat = to_ll(x, y)
            if not is_forest(lon, lat, cells):
                continue
            # distance to other new points (and not on top of LT)
            min_m = r_km * 1000
            # vs LT cluster: slightly looser
            if not far_enough(lon, lat, lt_xy, MIN_KM_FROM_LT * 1000):
                continue
            if not far_enough(lon, lat, pts_xy[len(lt_xy):], min_m):
                continue
            pts.append((lon, lat))
            pts_xy.append((x, y))
        print(f"  try r={r_km} seed={seed} n={len(pts)} tries={tries}")
        if chosen is None or len(pts) > len(chosen):
            chosen = pts
        if len(pts) >= need:
            chosen = pts[:need]
            break

    print("final n", len(chosen), "of which LT", len(kept))
    # verify. Lithuanian points were already checked on the 30 m Hansen tile in v11;
    # the coarse Europe mosaic can miss a small forest patch, so do not drop them.
    lt_set = {(round(lon, 4), round(lat, 4)) for lon, lat in kept}
    bad = 0
    for lon, lat in chosen:
        if not ok_ll(lon, lat):
            print("FAIL country/buffer", lat, lon); bad += 1
        if (round(lon, 4), round(lat, 4)) in lt_set:
            continue
        if not is_forest(lon, lat, cells):
            print("FAIL forest", lat, lon); bad += 1
    if bad:
        raise SystemExit(f"{bad} points failed checks")

    # tag LT points so the map can style them the same (all are planned sensors)
    lt_set = {(round(lat, 4), round(lon, 4)) for lon, lat in kept}
    points = []
    for lon, lat in chosen:
        la, lo = round(lat, 4), round(lon, 4)
        kind = "nation" if (la, lo) in lt_set else "europe"
        points.append([la, lo, kind])
    # stable order: Lithuania first, then west-to-east
    points.sort(key=lambda p: (0 if p[2] == "nation" else 1, p[1], p[0]))

    out = {
        "points": points,
        "n": len(points),
        "source": "Hansen / UMD Global Forest Change v1.12, treecover2000 ≥ 30 %. Planned sensors in forest across Europe (EU, EEA, United Kingdom, Switzerland, the western Balkans and Ukraine). None inside Russia or Belarus, and none within 15 km of those borders. Lithuania keeps a denser cluster. Illustrative.",
    }
    OUT.write_text("window.SENSORS=" + json.dumps(out, separators=(",", ":")) + ";\n")
    print("wrote", OUT, "n", len(points))
    for lat, lon, k in points:
        print(f"  {lat:.4f}  {lon:.4f}  {k}")


if __name__ == "__main__":
    main()
