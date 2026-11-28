"""Europe-wide timber map for the landing page, 2024.

Primary source: Eurostat Comext DS-045409 (cache/flows_trade.csv):
monthly, EU-reported intra-EU and extra-EU trade with European partners,
HS 4403 / 4407 / 4401. Tonnes = QUANTITY_IN_100KG / 10.

Default view: flows ≥ 100,000 t. A 10,000 t toggle is included in the data.
Roads: OSRM / OpenStreetMap between national timber hubs.
Sea legs: searoute-py (maritime network) between real ports, so the line
stays on water and does not cross land. Inland hubs are joined to their
port by an OSRM road, then the sea leg begins.
"""
import json, math, time, urllib.request, hashlib
from pathlib import Path

import pandas as pd
import searoute as sr

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "cache"
OUT = ROOT / "site" / "landing" / "europe.js"
HERE = ROOT / "site"
SEA_CACHE = CACHE / "searoutes"
SEA_CACHE.mkdir(parents=True, exist_ok=True)

THRESH_HI, THRESH_LO = 100_000, 10_000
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
# Real commercial ports used for sea legs (lon, lat)
PORTS = {
    "LT": (21.147, 55.703, "Klaipėda"),
    "LV": (24.105, 56.947, "Riga"),
    "EE": (24.753, 59.437, "Tallinn"),
    "FI": (26.94, 60.47, "Kotka"),
    "SE_W": (11.958, 57.701, "Gothenburg"),
    "SE_E": (18.078, 59.329, "Stockholm"),
    "DK": (10.227, 56.156, "Aarhus"),
    "NO": (10.736, 59.904, "Oslo"),
    "PL": (18.670, 54.352, "Gdańsk"),
    "DE_B": (12.133, 54.180, "Rostock"),
    "DE_N": (9.968, 53.546, "Hamburg"),
    "NL": (4.482, 51.903, "Rotterdam"),
    "BE": (4.390, 51.247, "Antwerp"),
    "GB": (-0.187, 53.627, "Immingham"),
    "IE": (-6.226, 53.349, "Dublin"),
    "FR_N": (2.377, 51.034, "Dunkirk"),
    "FR_W": (-1.153, 46.158, "La Rochelle"),
    "PT": (-8.690, 41.186, "Leixões"),
    "ES": (-8.722, 42.240, "Vigo"),
    "RU": (30.30, 59.94, "St Petersburg"),
}
# Baltic east-coast partners use Sweden's east port; North Sea / Kattegat use Gothenburg
BALTIC_E = {"FI", "EE", "LV", "LT", "PL", "RU", "DE"}  # DE uses Rostock when paired with these

NAMES = {"AT":"Austria","BE":"Belgium","BG":"Bulgaria","HR":"Croatia","CZ":"Czechia","DK":"Denmark","EE":"Estonia","FI":"Finland","FR":"France","DE":"Germany","GR":"Greece","HU":"Hungary","IE":"Ireland","IT":"Italy","LV":"Latvia","LT":"Lithuania","NL":"Netherlands","PL":"Poland","PT":"Portugal","RO":"Romania","SK":"Slovakia","SI":"Slovenia","ES":"Spain","SE":"Sweden","NO":"Norway","GB":"United Kingdom","CH":"Switzerland","UA":"Ukraine","BY":"Belarus","RU":"Russia","RS":"Serbia","BA":"Bosnia","MK":"North Macedonia","AL":"Albania","MD":"Moldova","TR":"Turkey","CY":"Cyprus","LU":"Luxembourg","MT":"Malta"}

SEA = {
    ("FI","SE"),("SE","FI"),("LV","FI"),("FI","LV"),("LT","FI"),("FI","LT"),("LT","SE"),("SE","LT"),
    ("LV","SE"),("SE","LV"),("EE","SE"),("SE","EE"),("FI","EE"),("EE","FI"),("NO","DK"),("DK","NO"),
    ("NO","GB"),("GB","NO"),("NO","NL"),("NL","NO"),("NO","DE"),("DE","NO"),("NO","BE"),("BE","NO"),
    ("SE","GB"),("GB","SE"),("FI","GB"),("GB","FI"),("LV","GB"),("GB","LV"),("EE","GB"),("GB","EE"),
    ("LT","GB"),("GB","LT"),("LT","DK"),("DK","LT"),("DK","LV"),("LV","DK"),("DK","EE"),("EE","DK"),
    ("DK","FI"),("FI","DK"),("DE","FI"),("FI","DE"),("DE","SE"),("SE","DE"),("DE","EE"),("EE","DE"),
    ("DE","LV"),("LV","DE"),("DE","LT"),("LT","DE"),("NL","GB"),("GB","NL"),("BE","GB"),("GB","BE"),
    ("FR","GB"),("GB","FR"),("IE","GB"),("GB","IE"),("IE","FR"),("FR","IE"),("IE","NL"),("NL","IE"),
    ("SE","NL"),("NL","SE"),("SE","BE"),("BE","SE"),("PL","SE"),("SE","PL"),("PL","FI"),("FI","PL"),
    ("PL","DK"),("DK","PL"),("FI","NL"),("NL","FI"),("EE","NL"),("NL","EE"),("LV","NL"),("NL","LV"),
}


L0, P0 = math.radians(10), math.radians(52)
def laea(lon, lat):
    l, p = math.radians(lon), math.radians(lat)
    k = math.sqrt(2 / (1 + math.sin(P0)*math.sin(p) + math.cos(P0)*math.cos(p)*math.cos(l-L0)))
    return k*math.cos(p)*math.sin(l-L0), k*(math.cos(P0)*math.sin(p) - math.sin(P0)*math.cos(p)*math.cos(l-L0))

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

def osrm(a, b):
    """Road path between two (lon,lat) or two ISO codes in HUBS."""
    if isinstance(a, str) and isinstance(b, str):
        key = f"{a}-{b}"
        ax, ay = HUBS[a]; bx, by = HUBS[b]
        f = CACHE / "routes" / f"{key}.json"
        if f.exists():
            return json.loads(f.read_text())
        url = f"https://router.project-osrm.org/route/v1/driving/{ax},{ay};{bx},{by}?overview=simplified&geometries=geojson"
    else:
        ax, ay = a[:2]; bx, by = b[:2]
        key = f"xy_{ax:.3f}_{ay:.3f}_{bx:.3f}_{by:.3f}"
        f = CACHE / "routes" / f"{key}.json"
        if f.exists():
            return json.loads(f.read_text())
        url = f"https://router.project-osrm.org/route/v1/driving/{ax},{ay};{bx},{by}?overview=simplified&geometries=geojson"
    try:
        r = json.loads(urllib.request.urlopen(url, timeout=45).read())
        res = {"path": r["routes"][0]["geometry"]["coordinates"], "km": round(r["routes"][0]["distance"]/1000), "source": "osrm"}
        if isinstance(a, str) and res["km"] > 3.5 * haversine(HUBS[a], HUBS[b]) + 300:
            res = {"path": None, "km": 0, "source": "fail"}
    except Exception as e:
        print("  OSRM fail", a, b, e)
        res = {"path": None, "km": 0, "source": "fail"}
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(res))
    time.sleep(0.85)
    return res

def sea_route(p1, p2):
    """Maritime network path between two (lon,lat). Cached."""
    k = f"{p1[0]:.3f}_{p1[1]:.3f}__{p2[0]:.3f}_{p2[1]:.3f}"
    f = SEA_CACHE / f"{k}.json"
    if f.exists():
        return json.loads(f.read_text())
    r = sr.searoute([p1[0], p1[1]], [p2[0], p2[1]])
    coords = r["geometry"]["coordinates"]
    # unwrap if MultiLine? usually LineString list of [lon,lat]
    if coords and isinstance(coords[0][0], (list, tuple)):
        coords = [c for part in coords for c in part]
    km = r["properties"].get("length") or 0
    if km and km < 50:  # length might already be km
        pass
    out = {"path": [[round(x, 4), round(y, 4)] for x, y in coords], "km": round(float(km) if km else 0), "source": "searoute"}
    f.write_text(json.dumps(out))
    return out

def port_for(iso, other):
    if iso == "SE":
        return PORTS["SE_E"] if other in BALTIC_E else PORTS["SE_W"]
    if iso == "DE":
        return PORTS["DE_B"] if other in (BALTIC_E | {"SE", "DK", "NO"}) and other != "NL" else PORTS["DE_N"]
        # tweak: DE-NL/BE/GB/FR use Hamburg; DE-Baltic use Rostock
    if iso == "FR":
        return PORTS["FR_N"] if other in {"GB", "IE", "BE", "NL", "NO", "SE", "DK"} else PORTS["FR_W"]
    return PORTS.get(iso)

def pick_de_port(other):
    if other in {"FI", "EE", "LV", "LT", "PL", "RU", "SE", "DK"}:
        return PORTS["DE_B"]
    return PORTS["DE_N"]

def port_for(iso, other):
    if iso == "SE":
        return PORTS["SE_E"] if other in {"FI", "EE", "LV", "LT", "PL", "RU", "DE"} else PORTS["SE_W"]
    if iso == "DE":
        return pick_de_port(other)
    if iso == "FR":
        return PORTS["FR_N"] if other in {"GB", "IE", "BE", "NL", "NO", "SE", "DK"} else PORTS["FR_W"]
    return PORTS.get(iso)

def compose_sea(o, d):
    po, pd_ = port_for(o, d), port_for(d, o)
    if not po or not pd_:
        return None
    sea = sea_route(po, pd_)
    path = list(sea["path"])
    # join hub to port by road if the hub is clearly inland (> 40 km from the port)
    def maybe_join(iso, port, at="start"):
        hub = HUBS[iso]
        if haversine(hub, port) < 40:
            # just pin the endpoint to the port (searoute snaps to the network)
            return
        road = osrm(hub, (port[0], port[1]))
        if road.get("path"):
            rp = road["path"]
            if at == "start":
                path[:0] = rp
            else:
                path.extend(rp)
    maybe_join(o, po, "start")
    maybe_join(d, pd_, "end")
    return {"path": path, "km": sea["km"], "source": "searoute", "ports": [po[2], pd_[2]]}

def dpath(ll):
    return "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in (sv(lo, la) for lo, la in ll))

def main():
    from shapely.geometry import shape, box, Polygon
    tr = pd.read_csv(CACHE / "flows_trade.csv", dtype={"hs": str})
    tr["year"] = tr["month"].astype(str).str[:4]
    a = tr[(tr.year == "2024") & (tr.hs.isin(PRODUCTS)) & tr.origin.isin(HUBS) & tr.dest.isin(HUBS)]
    g = a.groupby(["origin", "dest", "hs"], as_index=False)["tonnes"].sum()
    g = g[g.tonnes >= THRESH_LO].sort_values("tonnes", ascending=False)
    print("flows >=10kt", len(g), ">=100kt", int((g.tonnes >= THRESH_HI).sum()))

    used = sorted(set(g.origin) | set(g.dest) | {"LT"})
    countries = json.load(open("/tmp/ne50.geojson"))
    BB = box(-25, 34, 45, 72)
    paths = []
    for f in countries["features"]:
        pr = f["properties"]; iso = pr.get("ISO_A2_EH") or pr.get("ISO_A2")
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
    for i, r in enumerate(g.itertuples()):
        o, d, hs, t = r.origin, r.dest, r.hs, float(r.tonnes)
        mode, ports, ll, src = "road", None, None, "osrm"
        if (o, d) in SEA and port_for(o, d) and port_for(d, o):
            sea = compose_sea(o, d)
            if sea and sea.get("path") and len(sea["path"]) >= 2:
                mode, ll, src, ports = "sea", sea["path"], "searoute", sea.get("ports")
        if ll is None:
            rt = osrm(o, d)
            if rt.get("path"):
                ll, src = rt["path"], "osrm"
            else:
                # last resort: if both have ports, use searoute rather than a land-crossing arc
                sea = compose_sea(o, d) if port_for(o, d) and port_for(d, o) else None
                if sea and sea.get("path"):
                    mode, ll, src, ports = "sea", sea["path"], "searoute", sea.get("ports")
                else:
                    print("  skip, no path", o, d); continue
        flows.append({
            "from": o, "to": d, "t": round(t), "hs": hs, "prod": PRODUCTS[hs],
            "mode": mode, "lt": "LT" in (o, d), "src": src,
            "ports": ports,
            "d": dpath(ll),
        })
        if i % 25 == 0:
            print("  routed", i+1, "/", len(g), o, d, hs, int(t), mode, src)

    lt_exp = float(a[a.origin == "LT"].tonnes.sum())
    lt_imp = float(a[a.dest == "LT"].tonnes.sum())
    by_hs_hi = {k: float(g[(g.hs == k) & (g.tonnes >= THRESH_HI)].tonnes.sum()) for k in PRODUCTS}
    drawn_hi = float(g[g.tonnes >= THRESH_HI].tonnes.sum())
    drawn_lo = float(g.tonnes.sum())
    EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())
    intra_4403 = float(a[(a.hs=="4403") & a.origin.isin(EU) & a.dest.isin(EU)].tonnes.sum())

    pts, wts = [], []
    for r in g[g.tonnes >= THRESH_HI].itertuples():
        pts += [HUBS[r.origin], HUBS[r.dest]]; wts += [r.tonnes, r.tonnes]
    x = sum(p[0]*w for p,w in zip(pts,wts))/sum(wts)
    y = sum(p[1]*w for p,w in zip(pts,wts))/sum(wts)
    for _ in range(30):
        ds = [max(math.hypot(x-p[0], y-p[1]), 1e-6) for p in pts]
        x = sum(p[0]*w/d for p,w,d in zip(pts,wts,ds)) / sum(w/d for w,d in zip(wts,ds))
        y = sum(p[1]*w/d for p,w,d in zip(pts,wts,ds)) / sum(w/d for w,d in zip(wts,ds))
    bx, by = sv(x, y)

    lt1 = json.loads((HERE / "landing" / "lt1_routes_osrm.json").read_text()) if (HERE / "landing" / "lt1_routes_osrm.json").exists() else None

    n_hi = int((g.tonnes >= THRESH_HI).sum())
    data = {
        "year": 2024, "w": VW, "h": VH,
        "countries": paths, "eu": list(EU),
        "cent": {k: [round(sv(*HUBS[k])[0],1), round(sv(*HUBS[k])[1],1)] for k in used if k in HUBS},
        "names": {k: NAMES.get(k,k) for k in used},
        "flows": flows,
        "n_drawn_hi": n_hi, "n_drawn_lo": len(flows),
        "threshold_hi": THRESH_HI, "threshold_lo": THRESH_LO,
        "totals_t": {k: round(v) for k,v in by_hs_hi.items()},
        "drawn_t": round(drawn_hi), "drawn_t_lo": round(drawn_lo),
        "intra_4403_t": round(intra_4403),
        "lt": {"exports_t": round(lt_exp), "imports_t": round(lt_imp)},
        "best": {"x": round(bx,1), "y": round(by,1), "lon": round(x,1), "lat": round(y,1)},
        "sources": [
            "Eurostat Comext DS-045409, 2024 (all 12 months), HS 4403 / 4407 / 4401, EU-reported intra-EU and extra-EU trade with European partners. Tonnes = QUANTITY_IN_100KG / 10.",
            "Roads: OSRM on OpenStreetMap between national timber hubs.",
            "Sea legs: searoute maritime network between real ports (Klaipėda, Riga, Gdańsk, Rostock, Gothenburg, Oslo, Immingham and others), so the line stays on water.",
            "FAOSTAT Forestry Trade Flows (domain FT) and UN Comtrade were consulted for non-EU–non-EU gaps; no additional bilateral extract could be retrieved in this environment, so those routes are not shown.",
            "EU sanctions already restricted timber imports from Russia and Belarus in 2024; reported volumes on those routes are residual.",
        ],
    }
    if lt1:
        data["lt1"] = lt1
    OUT.write_text("window.EUROPE=" + json.dumps(data, separators=(",", ":")) + ";\n")
    print("wrote", OUT, "flows", len(flows), "hi", n_hi, "sea", sum(1 for f in flows if f["mode"]=="sea"), "size", OUT.stat().st_size)

if __name__ == "__main__":
    main()
