"""Sample planned sensor locations inside Lithuanian forest.

Forest mask: Hansen / UMD Global Forest Change v1.12 treecover2000 ≥ 30 %,
tile 60N_020E, windowed reads via /vsicurl. Points are placed with Poisson-disc
sampling: ~20 nationwide (min spacing 40 km) plus a denser cluster near LT1
Kazlų Rūda (min spacing 3.5 km, within 18 km). Illustrative network, real forest.
"""
import json, math, random
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "landing" / "sensors.js"
HANSEN = "/vsicurl/https://storage.googleapis.com/earthenginepartners-hansen/GFC-2024-v1.12/Hansen_GFC-2024-v1.12_treecover2000_60N_020E.tif"
LT_W, LT_S, LT_E, LT_N = 21.05, 53.90, 26.82, 56.42
LT1 = (23.5751, 54.7313)  # lon, lat

# rough metres
def to_m(lon, lat):
    return lon * 111320 * math.cos(math.radians(54.5)), lat * 110540

def poisson(bounds, r_km, n_target, rng, forest_fn, around=None, around_km=None):
    (w, s, e, n) = bounds
    r = r_km
    pts, tries = [], 0
    while len(pts) < n_target and tries < 4000:
        tries += 1
        if around:
            # disc around a point
            ang = rng.random() * 2 * math.pi
            rad = math.sqrt(rng.random()) * around_km
            dlat = (rad * math.sin(ang)) / 110.54
            dlon = (rad * math.cos(ang)) / (111.32 * math.cos(math.radians(around[1])))
            lat, lon = around[1] + dlat, around[0] + dlon
        else:
            lon = w + rng.random() * (e - w)
            lat = s + rng.random() * (n - s)
        if not (w <= lon <= e and s <= lat <= n):
            continue
        if not forest_fn(lon, lat):
            continue
        mx, my = to_m(lon, lat)
        if any(math.hypot(mx - to_m(p[0], p[1])[0], my - to_m(p[0], p[1])[1]) < r * 1000 for p in pts):
            continue
        pts.append((lon, lat))
    return pts


def main():
    import rasterio
    env = dict(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", VSI_CACHE="TRUE")
    with rasterio.Env(**env):
        src = rasterio.open(HANSEN)
        # read a coarsened Lithuania window (every 20th 30 m pixel ~ 600 m)
        from rasterio.windows import from_bounds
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
        # also check a 3x3 neighbourhood majority
        r0, r1 = max(0, row - 1), min(data.shape[0], row + 2)
        c0, c1 = max(0, col - 1), min(data.shape[1], col + 2)
        patch = data[r0:r1, c0:c1]
        return float((patch >= 30).mean()) >= 0.5 and data[row, col] >= 30

    rng = random.Random(11)
    nation = poisson((LT_W, LT_S, LT_E, LT_N), 42, 22, rng, is_forest)
    cluster = poisson((LT_W, LT_S, LT_E, LT_N), 3.6, 8, rng, is_forest, around=LT1, around_km=18)
    # drop cluster points too close to a nationwide one (keep cluster)
    def too_close(p, others, km):
        mx, my = to_m(p[0], p[1])
        return any(math.hypot(mx - to_m(o[0], o[1])[0], my - to_m(o[0], o[1])[1]) < km * 1000 for o in others)
    nation = [p for p in nation if not too_close(p, cluster, 8)]
    points = [[round(lat, 4), round(lon, 4), "nation"] for lon, lat in nation] + \
             [[round(lat, 4), round(lon, 4), "cluster"] for lon, lat in cluster]
    out = {
        "points": points,
        "n": len(points),
        "source": "Hansen / UMD Global Forest Change v1.12, treecover2000 ≥ 30 % (tile 60N_020E). Locations are a planned, illustrative network.",
    }
    OUT.write_text("window.SENSORS=" + json.dumps(out, separators=(",", ":")) + ";\n")
    print("wrote", OUT, "n", len(points), "nation", len(nation), "cluster", len(cluster))


if __name__ == "__main__":
    main()
