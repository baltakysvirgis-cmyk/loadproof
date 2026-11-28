"""Build data for the Forest OS landing page (site/index.html).

Inputs (downloaded once, see README):
  /tmp/ne50.geojson   Natural Earth 1:50m admin-0 countries (public domain), https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson
  /tmp/ne110.geojson  Natural Earth 1:110m land (public domain), https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson
  site/landing/eurostat_4403_2024_raw.json  Eurostat Comext DS-045409, HS 4403 (wood in the rough),
      intra-EU imports 2024 as reported by the importer: [partner(origin), reporter(destination), QUANTITY_IN_100KG, VALUE_IN_EUROS]
Outputs: site/landing/landing.js (window.LANDING) and site/landing/earth.png
"""
import json, math, random
from pathlib import Path
from PIL import Image, ImageDraw
from shapely.geometry import shape, box, mapping, MultiPolygon, Polygon
HERE = Path(__file__).parent
OUT = HERE / "landing"

# ---------- globe texture + tree points
W, H = 2048, 1024
land = json.load(open("/tmp/ne110.geojson"))
img = Image.new("RGB", (W, H), (10, 34, 44)); dr = ImageDraw.Draw(img)
mask = Image.new("L", (W, H), 0); dm = ImageDraw.Draw(mask)
def px(lon, lat): return ((lon + 180) / 360 * W, (90 - lat) / 180 * H)
for f in land["features"]:
    g = shape(f["geometry"]); polys = g.geoms if isinstance(g, MultiPolygon) else [g]
    for p in polys:
        pts = [px(*c) for c in p.exterior.coords]
        dr.polygon(pts, fill=(30, 88, 60)); dm.polygon(pts, fill=255)
img.save(OUT / "earth.png", optimize=True)
random.seed(7); trees = []
while len(trees) < 700:
    lon, lat = random.uniform(-180, 180), math.degrees(math.asin(random.uniform(-0.82, 0.93)))
    if lat < -50: continue
    forest = (40 <= lat <= 68) or (-18 <= lat <= 10) or (-45 <= lat <= -30 and (lon < -60 or lon > 140))
    desert = (12 <= lat <= 38 and -20 <= lon <= 75) or (-32 <= lat <= -18 and 115 <= lon <= 145) or (lat >= 58 and -75 <= lon <= -10) or (36 <= lat <= 50 and 50 <= lon <= 120 and not 40 <= lat <= 50 or 35 <= lat <= 45 and 75 <= lon <= 105)
    if not forest or desert: continue
    if mask.getpixel((int(px(lon, lat)[0]) % W, min(H - 1, int(px(lon, lat)[1])))) > 0: trees.append([round(lon, 1), round(lat, 1)])

# ---------- Europe map (Lambert azimuthal equal-area, centre 10E 52N, like EPSG:3035)
L0, P0 = math.radians(10), math.radians(52)
def laea(lon, lat):
    l, p = math.radians(lon), math.radians(lat)
    k = math.sqrt(2 / (1 + math.sin(P0) * math.sin(p) + math.cos(P0) * math.cos(p) * math.cos(l - L0)))
    return k * math.cos(p) * math.sin(l - L0), k * (math.cos(P0) * math.sin(p) - math.sin(P0) * math.cos(p) * math.cos(l - L0))
BB = box(-40, 25, 75, 82)
X0, X1, Y0, Y1 = -0.36, 0.40, -0.33, 0.33          # view window in projected units
VW, VH = 1000, round(1000 * (Y1 - Y0) / (X1 - X0))
def sv(lon, lat):
    x, y = laea(lon, lat); return (x - X0) / (X1 - X0) * VW, (Y1 - y) / (Y1 - Y0) * VH
countries = json.load(open("/tmp/ne50.geojson"))
paths, cent = [], {}
for f in countries["features"]:
    pr = f["properties"]; iso = pr.get("ISO_A2_EH") or pr.get("ISO_A2")
    if iso == "GR": iso = "EL"
    g = shape(f["geometry"]).intersection(BB)
    if g.is_empty: continue
    g = g.simplify(0.06, preserve_topology=True)
    polys = [g] if isinstance(g, Polygon) else [x for x in getattr(g, "geoms", []) if isinstance(x, Polygon)]
    d = ""
    for p in polys:
        if p.area < 0.05: continue
        d += "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in (sv(*c) for c in p.exterior.coords)) + "Z"
    if d: paths.append({"iso": iso, "d": d})
    if polys: big = max(polys, key=lambda p: p.area); c = big.representative_point(); cent[iso] = sv(c.x, c.y)
# nicer anchors for a few countries (representative points can land on the coast)
for iso, ll in {"FR": (2.5, 46.6), "SE": (15.5, 60.5), "FI": (25.5, 62.5), "NO": (9, 61), "DE": (10.3, 51.1), "IT": (12.5, 43.0),
                "ES": (-3.6, 40.2), "PT": (-8.1, 39.6), "PL": (19.3, 52.1), "HR": (16.0, 45.4), "EL": (22.0, 39.5), "DK": (9.3, 56.0)}.items():
    cent[iso] = sv(*ll)

raw = json.load(open(OUT / "eurostat_4403_2024_raw.json"))
# national timber hubs, the same points the OSRM routes in cache/routes were built between (flows.py HUBS)
HUBS = {"AT": (14.30, 47.80), "BE": (4.40, 51.22), "BG": (23.32, 42.70), "HR": (15.98, 45.81), "CZ": (15.59, 49.40), "DK": (10.20, 56.15),
        "EE": (24.50, 58.38), "FI": (26.95, 60.47), "FR": (-0.75, 44.20), "DE": (9.48, 51.31), "EL": (22.94, 40.64), "HU": (19.04, 47.50),
        "IE": (-7.70, 53.00), "IT": (12.00, 45.65), "LV": (24.11, 56.95), "LT": (23.90, 54.90), "LU": (6.13, 49.61), "NL": (4.48, 51.92),
        "PL": (19.00, 52.10), "PT": (-8.65, 40.64), "RO": (25.60, 45.65), "SK": (19.15, 48.74), "SI": (14.50, 46.05), "ES": (-7.55, 43.01), "SE": (14.60, 57.80)}
SEA = {("FI", "SE"), ("SE", "FI"), ("LV", "FI"), ("LT", "FI"), ("LT", "SE"), ("LV", "SE"), ("EE", "SE")}  # Baltic timber mostly ships
def sea_arc(p, q, n=40):
    (x0, y0), (x1, y1) = p, q; cx, cy = (x0 + x1) / 2 - 0.06 * (y1 - y0), (y0 + y1) / 2 + 0.06 * (x1 - x0)
    return [[(1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1] for t in (i / n for i in range(n + 1))]
def dpath(ll): return "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in (sv(lo, la) for lo, la in ll))
for k, (lo, la) in HUBS.items(): cent[k] = sv(lo, la)
flows = [{"from": o, "to": d, "t": round(q / 10), "eur": round(v)} for o, d, q, v in raw if o in HUBS and d in HUBS]
flows.sort(key=lambda f: -f["t"])
total_t = sum(f["t"] for f in flows)
imp, exp = {}, {}
for f in flows: imp[f["to"]] = imp.get(f["to"], 0) + f["t"]; exp[f["from"]] = exp.get(f["from"], 0) + f["t"]
shown = flows[:18] + [f for f in flows if "LT" in (f["from"], f["to"])][:8]
seen, draw = set(), []
for f in shown:
    if (f["from"], f["to"]) in seen: continue
    seen.add((f["from"], f["to"]))
    o, d = ("GR" if f["from"] == "EL" else f["from"]), ("GR" if f["to"] == "EL" else f["to"])
    rf = OUT / "routes" / f"{o}-{d}.json"
    r = json.loads(rf.read_text()) if rf.exists() else None
    if (f["from"], f["to"]) in SEA or r is None or r["source"] != "osrm":
        path, mode = sea_arc(HUBS[f["from"]], HUBS[f["to"]]), "sea"
    else:
        path, mode = r["path"], "road"
    draw.append({**f, "d": dpath(path), "mode": mode, "lt": "LT" in (f["from"], f["to"]), "km": r["km"] if r and mode == "road" else None})
lt1r = json.load(open(OUT / "lt1_routes_osrm.json"))
lt1 = {"pt": [round(v, 1) for v in sv(23.575, 54.731)], "routes": [{"name": k, "d": dpath(v["path"]), "km": v["km"]} for k, v in lt1r.items()]}
lt_tot = {"exports_t": exp.get("LT", 0), "imports_t": imp.get("LT", 0)}
# simple model: weighted geometric median (Weiszfeld) of where cross-border roundwood is shipped from and to
pts = [(cent[k], w) for k, w in exp.items()] + [(cent[k], w) for k, w in imp.items()]
x = sum(p[0] * w for p, w in pts) / sum(w for _, w in pts); y = sum(p[1] * w for p, w in pts) / sum(w for _, w in pts)
for _ in range(300):
    num_x = num_y = den = 0
    for (px_, py_), w in pts:
        dd = max(1e-6, math.hypot(px_ - x, py_ - y)); num_x += w * px_ / dd; num_y += w * py_ / dd; den += w / dd
    x, y = num_x / den, num_y / den
def inv(xs, ys):  # crude inverse via search, only for the label
    best = None
    for lo in [i / 10 for i in range(-100, 400)]:
        for la in [j / 10 for j in range(400, 650, 2)]:
            a, b = sv(lo, la); e = (a - xs) ** 2 + (b - ys) ** 2
            if best is None or e < best[0]: best = (e, lo, la)
    return best[1], best[2]
blon, blat = inv(x, y)
NAMES = {"AT": "Austria", "BE": "Belgium", "BG": "Bulgaria", "CZ": "Czechia", "DE": "Germany", "DK": "Denmark", "EE": "Estonia", "EL": "Greece", "ES": "Spain",
         "FI": "Finland", "FR": "France", "HR": "Croatia", "HU": "Hungary", "IE": "Ireland", "IT": "Italy", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia",
         "NL": "Netherlands", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SE": "Sweden", "SI": "Slovenia", "SK": "Slovakia"}
top_imp = max(imp, key=imp.get)
site = json.load(open(HERE / "data.json"))
lt1p = next(p for p in site["plots"] if p["id"] == "LT1")
data = {
    "iot": site["iot"],
    "lt1plot": {k: lt1p[k] for k in ("cut_ha", "claimed_m3", "deposit_m3", "balance_m3") if k in lt1p},
    "radar": {k: site["lt1"]["radar"][k] for k in ("last_radar_before", "first_radar_after")},
    "trees": trees,
    "map": {"w": VW, "h": VH, "countries": paths, "eu": list(NAMES), "cent": {k: [round(a, 1), round(b, 1)] for k, (a, b) in cent.items() if k in NAMES}},
    "flows": draw, "lt1": lt1, "lt": lt_tot,
    "names": NAMES,
    "stats": {"total_t": total_t, "n_flows": len(flows), "top": flows[0], "top_importer": [top_imp, imp[top_imp]],
              "best": {"x": round(x, 1), "y": round(y, 1), "lon": blon, "lat": blat}},
    "source": "Eurostat Comext DS-045409, HS 4403 wood in the rough, intra-EU imports 2024 as reported by the importing country (tonnes). Road paths: OSRM on OpenStreetMap between national timber hubs; Baltic sea legs drawn as arcs (modelled).",
}
(OUT / "landing.js").write_text("window.LANDING=" + json.dumps(data, separators=(",", ":"), ensure_ascii=False) + ";\n")
print("trees", len(trees), "countries", len(paths), "flows", len(flows), "total t", total_t, "best", blon, blat, "top", flows[0], "imp", top_imp, imp[top_imp])
print("size", (OUT / "landing.js").stat().st_size, (OUT / "earth.png").stat().st_size)
