"""Sample planned sensor locations inside Lithuanian forest.

Forest mask: Hansen / UMD Global Forest Change v1.12 treecover2000 ≥ 30 %,
tile 60N_020E, windowed reads via /vsicurl. Points are placed with Poisson-disc
sampling: ~24 nationwide points, one per large forest block (min spacing 52 km).

Every point must sit inside Lithuania and at least 15 km from the Lithuania–
Belarus and Lithuania–Kaliningrad borders. Illustrative network in real forest.
"""
import json, math, random, urllib.request
from pathlib import Path
import numpy as np
from shapely.geometry import shape, Point
from shapely.ops import transform
import pyproj

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "landing" / "sensors.js"
BORDER_DIR = ROOT / "cache" / "borders"
HANSEN = "/vsicurl/https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/Hansen_GFC-2024-v1.12_treecover2000_60N_020E.tif"
LT_W, LT_S, LT_E, LT_N = 21.05, 53.90, 26.82, 56.42
# Existing nationwide points that already satisfy the in-country / 15 km rule
# (lat, lon). Kept so the network only moves where it has to.
KEEP = [
    (55.8983, 24.6844),
    (55.9403, 21.5732),
    (56.0229, 23.5919),
    (54.6010, 23.6888),
    (55.6837, 25.8980),
    (55.0275, 24.2771),
    (56.1299, 22.8049),
    (55.4152, 22.4522),
    (55.0802, 25.2202),
    (54.4644, 24.4819),
    (55.5801, 23.3130),
]
BUFFER_M = 15000
TARGET_N = 24
MIN_KM = 52
UA = "ForestOS/1.0 (CASSINI hackathon; border mask for sensor placement)"


def to_m(lon, lat):
    return lon * 111320 * math.cos(math.radians(54.5)), lat * 110540


def _get(url, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 500:
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    dest.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return dest


def _load_poly(path):
    j = json.loads(Path(path).read_text())
    return shape(j["features"][0]["geometry"])


def load_masks():
    ltu_p = _get(
        "https://github.com/wmgeolab/geoBoundaries/raw/main/releaseData/gbOpen/LTU/ADM0/geoBoundaries-LTU-ADM0.geojson",
        BORDER_DIR / "ltu.geojson",
    )
    blr_p = _get(
        "https://github.com/wmgeolab/geoBoundaries/raw/main/releaseData/gbOpen/BLR/ADM0/geoBoundaries-BLR-ADM0.geojson",
        BORDER_DIR / "blr.geojson",
    )
    kgd_p = _get(
        "https://nominatim.openstreetmap.org/search?state=Kaliningrad%20Oblast&country=Russia&format=geojson&polygon_geojson=1&limit=1&polygon_threshold=0.002",
        BORDER_DIR / "kgd_nom.geojson",
    )
    wgs = pyproj.CRS("EPSG:4326")
    ltm = pyproj.CRS("EPSG:3346")
    to_m_proj = pyproj.Transformer.from_crs(wgs, ltm, always_xy=True).transform
    ltu_m = transform(to_m_proj, _load_poly(ltu_p))
    blr_m = transform(to_m_proj, _load_poly(blr_p))
    kgd_m = transform(to_m_proj, _load_poly(kgd_p))
    return ltu_m, blr_m, kgd_m, to_m_proj


def allowed(lon, lat, ltu_m, blr_m, kgd_m, to_m_proj):
    pt = transform(to_m_proj, Point(lon, lat))
    if not (ltu_m.contains(pt) or ltu_m.covers(pt)):
        return False
    if pt.distance(blr_m) < BUFFER_M or pt.distance(kgd_m) < BUFFER_M:
        return False
    return True


def poisson_fill(existing, r_km, n_target, rng, forest_fn, ok_fn, bounds, max_tries=20000):
    (w, s, e, n) = bounds
    pts = list(existing)  # (lon, lat)
    tries = 0
    while len(pts) < n_target and tries < max_tries:
        tries += 1
        lon = w + rng.random() * (e - w)
        lat = s + rng.random() * (n - s)
        if not ok_fn(lon, lat):
            continue
        if not forest_fn(lon, lat):
            continue
        mx, my = to_m(lon, lat)
        if any(math.hypot(mx - to_m(p[0], p[1])[0], my - to_m(p[0], p[1])[1]) < r_km * 1000 for p in pts):
            continue
        pts.append((lon, lat))
    return pts


def main():
    import rasterio
    from rasterio.windows import from_bounds

    ltu_m, blr_m, kgd_m, to_m_proj = load_masks()
    ok_fn = lambda lon, lat: allowed(lon, lat, ltu_m, blr_m, kgd_m, to_m_proj)

    env = dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", VSI_CACHE="TRUE")
    with rasterio.Env(**env):
        src = rasterio.open(HANSEN)
        win = from_bounds(LT_W, LT_S, LT_E, LT_N, src.transform)
        data = src.read(1, window=win, boundless=True, fill_value=0, out_dtype="uint8")
        tf = src.window_transform(win)
        src.close()
    print("hansen window", data.shape, "forest share", float((data >= 30).mean()))

    def is_forest(lon, lat):
        col = int((lon - tf.c) / tf.a)
        row = int((lat - tf.f) / tf.e)
        if row < 0 or col < 0 or row >= data.shape[0] or col >= data.shape[1]:
            return False
        r0, r1 = max(0, row - 1), min(data.shape[0], row + 2)
        c0, c1 = max(0, col - 1), min(data.shape[1], col + 2)
        patch = data[r0:r1, c0:c1]
        return float((patch >= 30).mean()) >= 0.5 and data[row, col] >= 30

    kept = []
    for lat, lon in KEEP:
        if not ok_fn(lon, lat):
            print("WARNING drop keep", lat, lon)
            continue
        kept.append((lon, lat))
    print("kept", len(kept))

    existing = list(kept)
    chosen = None
    for r_km, seed in ((52, 11), (48, 11), (45, 23), (42, 7), (42, 3), (40, 19), (40, 41), (38, 5)):
        rng = random.Random(seed)
        pts = poisson_fill(existing, r_km, TARGET_N, rng, is_forest, ok_fn, (LT_W, LT_S, LT_E, LT_N))
        print(f"  try r={r_km} seed={seed} n={len(pts)}")
        if len(pts) >= TARGET_N:
            chosen = pts[:TARGET_N]
            break
        if chosen is None or len(pts) > len(chosen):
            chosen = pts
    if chosen is None:
        raise SystemExit("no points")
    print("final n", len(chosen))

    # verify
    for lon, lat in chosen:
        assert ok_fn(lon, lat), (lat, lon)
        assert is_forest(lon, lat), (lat, lon)

    points = [[round(lat, 4), round(lon, 4), "nation"] for lon, lat in chosen]
    out = {
        "points": points,
        "n": len(points),
        "source": "Hansen / UMD Global Forest Change v1.12, treecover2000 ≥ 30 % (tile 60N_020E). One planned sensor per forest block, inside Lithuania and at least 15 km from the Belarus and Kaliningrad borders. Illustrative.",
    }
    OUT.write_text("window.SENSORS=" + json.dumps(out, separators=(",", ":")) + ";\n")
    print("wrote", OUT, "n", len(points))
    for lat, lon, _ in points:
        print(f"  {lat:.4f}  {lon:.4f}")


if __name__ == "__main__":
    main()
