"""Europe-wide timber map for the landing page, 2024.

Primary source: Eurostat Comext DS-045409, already cached in cache/flows_trade.csv
(monthly, EU-reported intra-EU and extra-EU trade with European partners,
HS 4403 roundwood, 4407 sawnwood, 4401 fuelwood/chips/pellets).
Tonnes = QUANTITY_IN_100KG / 10. Each arrow is counted once, from the EU side
(imports from any European partner, plus EU exports to non-EU Europe).

Threshold: draw every product flow of at least 100,000 tonnes in 2024.
Roads: OSRM / OpenStreetMap between national timber hubs (cached).
Sea legs: Baltic and other crossings where a road path is not meaningful.

Year: 2024, the latest complete year in the Comext extract (all 12 months).
EU sanctions on imports of timber from Russia and Belarus were already in force;
2024 EU-reported volumes on those routes are therefore residual.
"""
import json, math, time, urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache"
OUT = ROOT / "site" / "landing" / "europe.js"
HERE = ROOT / "site"

THRESH = 100_000  # tonnes
PRODUCTS = {"4403": "roundwood", "4407": "sawnwood", "4401": "chips"}
HUBS = {
    "AT": (14.30, 47.80), "BE": (4.40, 51.22), "BG": (23.32, 42.70), "HR": (15.98, 45.81),
    "CZ": (15.59, 49.40), "DK": (10.20, 56.15), "EE": (24.50, 58.38), "FI": (26.95, 60.47),
    "FR": (-0.75, 44.20), "DE": (9.48, 51.31), "GR": (22.94, 40.64), "HU": (19.04, 47.50),
    "IE": (-7.70, 53.00), "IT": (12.00, 45.65), "LV": (24.11, 56.95), "LT": (23.90, 54.90),
    "NL": (4.48, 51.92), "PL": (19.00, 52.10), "PT": (-8.65, 40.64), "RO": (25.60, 45.65),
    "SK": (19.15, 48.74), "SI": (14.50, 46.05), "ES": (-7.55, 43.01), "SE": (14.60, 57.80),
    "NO": (10.75, 59.91), "GB": (-1.50, 53.00), "CH": (8.20, 46.90), "UA": (24.03, 49.84),
    "BY": (27.56, 53.90), "RU": (30.30, 59.94), "RS": (20.46, 44.80), "BA": (17.19, 44.77),
    "MK": (21.43, 41.99), "AL": (19.82, 41.33), "MD": (28.86, 47.01), "TR": (28.97, 41.01),
}
NAMES = {"AT":"Austria","BE":"Belgium","BG":"Bulgaria","HR":"Croatia","CZ":"Czechia","DK":"Denmark","EE":"Estonia","FI":"Finland","FR":"France","DE":"Germany","GR":"Greece","HU":"Hungary","IE":"Ireland","IT":"Italy","LV":"Latvia","LT":"Lithuania","NL":"Netherlands","PL":"Poland","PT":"Portugal","RO":"Romania","SK":"Slovakia","SI":"Slovenia","ES":"Spain","SE":"Sweden","NO":"Norway","GB":"United Kingdom","CH":"Switzerland","UA":"Ukraine","BY":"Belarus","RU":"Russia","RS":"Serbia","BA":"Bosnia","MK":"North Macedonia","AL":"Albania","MD":"Moldova","TR":"Turkey","CY":"Cyprus","LU":"Luxembourg","MT":"Malta"}
SEA = {("FI","SE"),("SE","FI"),("LV","FI"),("LT","FI"),("LT","SE"),("LV","SE"),("EE","SE"),
       ("NO","SE"),("SE","NO"),("NO","DK"),("DK","NO"),("NO","GB"),("GB","NO"),("NO","NL"),("NL","NO"),
       ("SE","GB"),("GB","SE"),("FI","GB"),("GB","FI"),("LV","GB"),("GB","LV"),("EE","GB"),("IE","GB"),("GB","IE"),
       ("NL","GB"),("GB","NL"),("BE","GB"),("GB","BE"),("FR","GB"),("GB","FR"),("IE","FR"),("IE","NL"),
       ("FI","EE"),("EE","FI")}

# Lambert azimuthal equal-area, centre 10E 52N
L0, P0 = math.radians(10), math.radians(52)
def laea(lon, lat):
    l, p = math.radians(lon), math.radians(lat)
    k = math.sqrt(2 / (1 + math.sin(P0)*math.sin(p) + math.cos(P0)*math.cos(p)*math.cos(l-L0)))
    return k*math.cos(p)*math.sin(l-L0), k*(math.cos(P0)*math.sin(p) - math.sin(P0)*math.cos(p)*math.cos(l-L0))

# view window chosen to include Ireland, Portugal, northern Norway, western Turkey, Ukraine, St Petersburg
X0, X1, Y0, Y1 = -0.42, 0.48, -0.34, 0.38
VW, VH = 1100, round(1100 * (Y1-Y0)/(X1-X0))
def sv(lon, lat):
    x, y = laea(lon, lat)
    return (x-X0)/(X1-X0)*VW, (Y1-y)/(Y1-Y0)*VH

def haversine(a, b):
    r = math.radians
    dlat, dlon = r(b[1]-a[1]), r(b[0]-a[0])
    h = math.sin(dlat/2)**2 + math.cos(r(a[1]))*math.cos(r(b[1]))*math.sin(dlon/2)**2
    return 6371*2*math.asin(math.sqrt(h))

def arc(p, q, n=36, k=0.08):
    (x0,y0), (x1,y1) = p, q
    cx, cy = (x0+x1)/2 - k*(y1-y0), (y0+y1)/2 + k*(x1-x0)
    return [[(1-t)**2*x0 + 2*(1-t)*t*cx + t*t*x1, (1-t)**2*y0 + 2*(1-t)*t*cy + t*t*y1] for t in (i/n for i in range(n+1))]

def osrm(a, b):
    f = CACHE / "routes" / f"{a}-{b}.json"
    if f.exists():
        return json.loads(f.read_text())
    ax, ay = HUBS[a]; bx, by = HUBS[b]
    url = f"https://router.project-osrm.org/route/v1/driving/{ax},{ay};{bx},{by}?overview=simplified&geometries=geojson"
    try:
        r = json.loads(urllib.request.urlopen(url, timeout=45).read())
        res = {"path": r["routes"][0]["geometry"]["coordinates"], "km": round(r["routes"][0]["distance"]/1000), "source": "osrm"}
        if res["km"] > 3.5 * haversine(HUBS[a], HUBS[b]) + 300:
            res = {"path": arc(HUBS[a], HUBS[b]), "km": round(haversine(HUBS[a], HUBS[b])), "source": "sea"}
    except Exception as e:
        print("  OSRM", a, b, e)
        res = {"path": arc(HUBS[a], HUBS[b]), "km": round(haversine(HUBS[a], HUBS[b])), "source": "sea"}
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(res))
    time.sleep(1.05)
    return res

def dpath(ll):
    return "M" + "L".join(f"{x:.1f},{y:.1f}" for x,y in (sv(lo, la) for lo, la in ll))

def main():
    from shapely.geometry import shape, box, Polygon, MultiPolygon
    tr = pd.read_csv(CACHE / "flows_trade.csv", dtype={"hs": str})
    tr["year"] = tr["month"].astype(str).str[:4]
    a = tr[(tr.year == "2024") & (tr.hs.isin(PRODUCTS)) & tr.origin.isin(HUBS) & tr.dest.isin(HUBS)]
    # annual by pair x product
    g = a.groupby(["origin", "dest", "hs"], as_index=False)["tonnes"].sum()
    g = g[g.tonnes >= THRESH].sort_values("tonnes", ascending=False)
    print("flows >=100kt", len(g), "pairs", g.groupby(["origin","dest"]).ngroups, "Mt by hs")
    print((g.groupby("hs").tonnes.sum()/1e6).round(2).to_string())

    # countries present
    used = sorted(set(g.origin) | set(g.dest))
    # always include LT
    if "LT" not in used: used.append("LT")

    # country outlines
    countries = json.load(open("/tmp/ne50.geojson"))
    BB = box(-25, 34, 45, 72)
    paths = []
    for f in countries["features"]:
        pr = f["properties"]; iso = pr.get("ISO_A2_EH") or pr.get("ISO_A2")
        if iso == "GB": iso = "GB"
        if iso == "GR": iso = "GR"
        g0 = shape(f["geometry"]).intersection(BB)
        if g0.is_empty: continue
        g0 = g0.simplify(0.07, preserve_topology=True)
        polys = [g0] if isinstance(g0, Polygon) else [x for x in getattr(g0, "geoms", []) if isinstance(x, Polygon)]
        d = ""
        for p in polys:
            if p.area < 0.04: continue
            d += "M" + "L".join(f"{x:.1f},{y:.1f}" for x,y in (sv(*c) for c in p.exterior.coords)) + "Z"
        if d:
            paths.append({"iso": iso, "d": d})

    flows = []
    needed = {(r.origin, r.dest) for r in g.itertuples()}
    # also keep existing LT1 routes later
    cache_hits = 0
    for i, r in enumerate(g.itertuples()):
        o, d, hs, t = r.origin, r.dest, r.hs, float(r.tonnes)
        mode = "sea" if (o, d) in SEA else "road"
        if mode == "road":
            rt = osrm(o, d)
            if rt["source"] == "sea":
                mode = "sea"
                ll = rt["path"]
            else:
                ll = rt["path"]
        else:
            if (CACHE / "routes" / f"{o}-{d}.json").exists():
                rt = json.loads((CACHE / "routes" / f"{o}-{d}.json").read_text())
                ll = rt["path"] if rt.get("source") == "osrm" and False else arc(HUBS[o], HUBS[d], k=0.06)
            else:
                ll = arc(HUBS[o], HUBS[d], k=0.06)
            rt = {"km": round(haversine(HUBS[o], HUBS[d])), "source": "sea"}
        flows.append({
            "from": o, "to": d, "t": round(t), "hs": hs, "prod": PRODUCTS[hs],
            "mode": mode, "lt": "LT" in (o, d),
            "d": dpath(ll),
        })
        if i % 20 == 0:
            print("  routed", i+1, "/", len(g), o, d, hs, int(t))

    # LT annual 4403 (hero-compatible intra+extra will be reported separately)
    lt_exp = float(a[a.origin == "LT"].tonnes.sum())
    lt_imp = float(a[a.dest == "LT"].tonnes.sum())
    by_hs = {k: float(g[g.hs == k].tonnes.sum()) if (g.hs == k).any() else 0 for k in PRODUCTS}
    total = float(g.tonnes.sum())
    # intra-EU 4403 (for reference, the 32.6 Mt figure)
    EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())
    intra_4403 = float(a[(a.hs=="4403") & a.origin.isin(EU) & a.dest.isin(EU)].tonnes.sum())

    ru_by = g[g.origin.isin(["RU","BY"]) | g.dest.isin(["RU","BY"])]
    print("RU/BY flows >=100kt", len(ru_by), ru_by[["origin","dest","hs","tonnes"]].to_string() if len(ru_by) else "none")

    # least-haul on drawn flows (weighted geometric median of endpoints, reuse simple weiszfeld on hubs)
    # Use same approach as build_landing: unweighted? They used flow-weighted country points.
    # Keep it simple: leave LANDING.stats.best as is; we can recompute.
    pts = []
    wts = []
    for r in g.itertuples():
        pts.append(HUBS[r.origin]); wts.append(r.tonnes)
        pts.append(HUBS[r.dest]); wts.append(r.tonnes)
    x = sum(p[0]*w for p,w in zip(pts,wts))/sum(wts)
    y = sum(p[1]*w for p,w in zip(pts,wts))/sum(wts)
    for _ in range(30):
        ds = [max(math.hypot(x-p[0], y-p[1]), 1e-6) for p in pts]
        x = sum(p[0]*w/d for p,w,d in zip(pts,wts,ds)) / sum(w/d for w,d in zip(wts,ds))
        y = sum(p[1]*w/d for p,w,d in zip(pts,wts,ds)) / sum(w/d for w,d in zip(wts,ds))
    bx, by = sv(x, y)

    # LT1 routes already in landing
    lt1 = json.loads((HERE / "landing" / "lt1_routes_osrm.json").read_text()) if (HERE / "landing" / "lt1_routes_osrm.json").exists() else None

    data = {
        "year": 2024,
        "w": VW, "h": VH,
        "countries": paths,
        "eu": list(EU),
        "cent": {k: [round(sv(*HUBS[k])[0],1), round(sv(*HUBS[k])[1],1)] for k in used if k in HUBS},
        "names": {k: NAMES.get(k,k) for k in used},
        "flows": flows,
        "n_all_pairs": int(a.groupby(["origin","dest","hs"]).ngroups),
        "n_drawn": len(flows),
        "threshold_t": THRESH,
        "totals_t": {k: round(v) for k,v in by_hs.items()},
        "drawn_t": round(total),
        "intra_4403_t": round(intra_4403),
        "lt": {"exports_t": round(lt_exp), "imports_t": round(lt_imp)},
        "best": {"x": round(bx,1), "y": round(by,1), "lon": round(x,1), "lat": round(y,1)},
        "sources": [
            "Eurostat Comext DS-045409, 2024 (all 12 months), HS 4403 / 4407 / 4401, EU-reported intra-EU and extra-EU trade with European partners. Tonnes = QUANTITY_IN_100KG / 10.",
            "Roads: OSRM on OpenStreetMap between national timber hubs. Sea legs are drawn crossings where a road path is not meaningful.",
            "FAOSTAT Forestry Trade Flows (domain FT) and UN Comtrade were consulted for non-EU–non-EU gaps; no additional bilateral extract could be retrieved in this environment, so those routes are not shown.",
            "EU sanctions already restricted timber imports from Russia and Belarus in 2024; reported volumes on those routes are residual.",
        ],
    }
    if lt1:
        data["lt1"] = lt1
    OUT.write_text("window.EUROPE=" + json.dumps(data, separators=(",", ":")) + ";\n")
    print("wrote", OUT, "flows", len(flows), "countries", len(used), "drawn Mt", round(total/1e6,1), "intra 4403 Mt", round(intra_4403/1e6,1))

if __name__ == "__main__":
    main()
