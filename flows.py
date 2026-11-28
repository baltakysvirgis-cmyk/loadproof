"""How timber moves through Europe: monthly flows, routes, prices, seasons, hotspots.

All sources are free and official, no keys:
  - Eurostat Comext DS-045409 (monthly trade by HS code): tonnes + EUR per country pair and month.
    EUR / tonnes = average unit price (EUR/t) per route and month.
  - Eurostat Comext DS-059334 (extra-EU trade by mode of transport): sea / rail / road split.
  - Eurostat for_remov (roundwood removals per country): where the wood is harvested (hotspots).
  - OSRM public demo router (OpenStreetMap): road path between national timber hubs.
    Routes are MODELLED (hub-to-hub road paths); volumes, prices and months are REAL statistics.

  python flows.py --refresh     online, once (~5 min): writes cache/flows_*.csv and static/flows_data.json
  python flows.py               rebuild static/flows_data.json from cache (offline)
"""
import argparse
import io
import json
import math
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
STATIC = ROOT / "static"
COMEXT = "https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/"
START = "2024-01"
TOP_ROUTES = 70  # per product

PRODUCTS = {
    "4403": "Logs (roundwood)",
    "4407": "Sawn wood",
    "4401": "Fuelwood, chips, pellets",
    "4412": "Plywood",
}
EU = ["AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV",
      "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"]
NON_EU = ["NO", "GB", "CH", "UA", "BY", "RU", "RS", "BA", "ME", "MK", "AL", "MD", "TR"]
COMEXT_CODE = {"RS": "XS", "ME": "XM"}  # Comext uses its own codes for Serbia and Montenegro
TO_ISO = {v: k for k, v in COMEXT_CODE.items()}


def cx(codes):
    return "+".join(COMEXT_CODE.get(c, c) for c in codes)
# One "timber hub" per country (forest-industry region or main wood port). Routes start/end here.
HUBS = {
    "AT": (14.30, 47.80, "Upper Austria"), "BE": (4.40, 51.22, "Antwerp"), "BG": (23.32, 42.70, "Sofia"),
    "HR": (15.98, 45.81, "Zagreb"), "CY": (33.04, 34.68, "Limassol"), "CZ": (15.59, 49.40, "Vysočina"),
    "DK": (10.20, 56.15, "Aarhus"), "EE": (24.50, 58.38, "Pärnu"), "FI": (26.95, 60.47, "Kotka"),
    "FR": (-0.75, 44.20, "Landes"), "DE": (9.48, 51.31, "Kassel"), "GR": (22.94, 40.64, "Thessaloniki"),
    "HU": (19.04, 47.50, "Budapest"), "IE": (-7.70, 53.00, "Midlands"), "IT": (12.00, 45.65, "Veneto"),
    "LV": (24.11, 56.95, "Riga"), "LT": (23.90, 54.90, "Kaunas"), "LU": (6.13, 49.61, "Luxembourg"),
    "MT": (14.50, 35.90, "Malta"), "NL": (4.48, 51.92, "Rotterdam"), "PL": (19.00, 52.10, "Central Poland"),
    "PT": (-8.65, 40.64, "Aveiro"), "RO": (25.60, 45.65, "Brașov"), "SK": (19.15, 48.74, "Banská Bystrica"),
    "SI": (14.50, 46.05, "Ljubljana"), "ES": (-7.55, 43.01, "Galicia"), "SE": (14.60, 57.80, "Småland"),
    "NO": (10.75, 59.91, "Oslo"), "GB": (-1.50, 53.00, "Midlands"), "CH": (8.20, 46.90, "Bern"),
    "UA": (24.03, 49.84, "Lviv"), "BY": (27.56, 53.90, "Minsk"), "RU": (30.30, 59.94, "St Petersburg"),
    "RS": (20.46, 44.80, "Belgrade"), "BA": (17.19, 44.77, "Banja Luka"), "ME": (19.26, 42.44, "Podgorica"),
    "MK": (21.43, 41.99, "Skopje"), "AL": (19.82, 41.33, "Tirana"), "MD": (28.86, 47.01, "Chișinău"),
    "TR": (28.97, 41.01, "Istanbul"),
}
MODES = {"1": "sea", "2": "rail", "3": "road", "8": "inland waterway"}


def get_csv(url, tries=3):
    for i in range(tries):
        try:
            raw = urllib.request.urlopen(url, timeout=300).read()
            return pd.read_csv(io.BytesIO(raw))
        except Exception as e:
            print(f"  retry {i + 1}: {type(e).__name__}: {e}")
            time.sleep(3)
    raise RuntimeError(f"failed: {url}")


# ---------------------------------------------------------------- download (online)
def refresh_trade():
    """Monthly tonnes + EUR. Imports reported by EU members (any European partner), plus EU exports
    to non-EU European countries, so every arrow is counted once, by the EU side."""
    frames = []
    for hs in PRODUCTS:
        for flow, partners in (("1", EU + NON_EU), ("2", NON_EU)):
            url = (f"{COMEXT}DS-045409/M.{cx(EU)}.{cx(partners)}.{hs}.{flow}."
                   f"QUANTITY_IN_100KG+VALUE_IN_EUROS?startPeriod={START}&format=SDMX-CSV")
            d = get_csv(url)
            print(f"  {hs} flow {flow}: {len(d)} rows")
            frames.append(d)
    d = pd.concat(frames)
    d["partner"] = d["partner"].replace(TO_ISO)
    d = d.pivot_table(index=["reporter", "partner", "product", "flow", "TIME_PERIOD"],
                      columns="indicators", values="OBS_VALUE", aggfunc="sum").reset_index()
    imp = d["flow"] == 1
    out = pd.DataFrame({
        "origin": d["partner"].where(imp, d["reporter"]),
        "dest": d["reporter"].where(imp, d["partner"]),
        "hs": d["product"].astype(str), "month": d["TIME_PERIOD"],
        "tonnes": d["QUANTITY_IN_100KG"] / 10, "eur": d["VALUE_IN_EUROS"],
    })
    out = out[out["origin"] != out["dest"]]
    out.to_csv(CACHE / "flows_trade.csv", index=False)
    print(f"Comext monthly flows: {len(out)} rows -> cache/flows_trade.csv")


def refresh_modes():
    url = (f"{COMEXT}DS-059334/A.{cx(EU)}.{cx(NON_EU)}.{'+'.join(PRODUCTS)}.1."
           f"{'+'.join(MODES)}.QUANTITY_KG?startPeriod=2024&format=SDMX-CSV")
    d = get_csv(url)
    d["partner"] = d["partner"].replace(TO_ISO)
    out = pd.DataFrame({"origin": d["partner"], "dest": d["reporter"], "hs": d["product"].astype(str),
                        "mode": d["transport_mode"].astype(str).map(MODES), "year": d["TIME_PERIOD"],
                        "tonnes": d["OBS_VALUE"] / 1000})
    out.to_csv(CACHE / "flows_modes.csv", index=False)
    print(f"Comext transport modes: {len(out)} rows -> cache/flows_modes.csv")


def refresh_removals():
    url = ("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/for_remov?"
           "treespec=TOTAL&prod_wd=RW&unit=THS_M3&bark=UNBK&lang=EN&sinceTimePeriod=2019")
    d = json.loads(urllib.request.urlopen(url, timeout=120).read())
    geo = {v: k for k, v in d["dimension"]["geo"]["category"]["index"].items()}
    years = {v: k for k, v in d["dimension"]["time"]["category"]["index"].items()}
    ny = len(years)
    rows = [{"country": geo[int(i) // ny], "year": int(years[int(i) % ny]), "removals_1000m3": v}
            for i, v in d["value"].items()]
    pd.DataFrame(rows).to_csv(CACHE / "flows_removals.csv", index=False)
    print(f"Eurostat removals: {len(rows)} rows -> cache/flows_removals.csv")


def osrm_route(a, b):
    """Road path hub a -> hub b from the public OSRM demo server (cached forever)."""
    f = CACHE / "routes" / f"{a}-{b}.json"
    if f.exists():
        return json.loads(f.read_text())
    (ax, ay, _), (bx, by, _) = HUBS[a], HUBS[b]
    url = (f"https://router.project-osrm.org/route/v1/driving/{ax},{ay};{bx},{by}"
           "?overview=simplified&geometries=geojson")
    try:
        r = json.loads(urllib.request.urlopen(url, timeout=60).read())
        res = {"path": r["routes"][0]["geometry"]["coordinates"],
               "km": round(r["routes"][0]["distance"] / 1000), "source": "osrm"}
    except Exception as e:
        print(f"  OSRM {a}-{b} failed ({e}); straight line")
        res = None
    if res is None or res["km"] > 3.5 * haversine(HUBS[a], HUBS[b]) + 300:
        # no sensible road (islands, sea crossings): draw a sea/air arc instead
        res = {"path": arc(HUBS[a], HUBS[b]), "km": round(haversine(HUBS[a], HUBS[b])), "source": "sea"}
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(res))
    time.sleep(1.1)  # be polite to the free demo server
    return res


def haversine(p, q):
    r = math.radians
    dlat, dlon = r(q[1] - p[1]), r(q[0] - p[0])
    h = math.sin(dlat / 2) ** 2 + math.cos(r(p[1])) * math.cos(r(q[1])) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def arc(p, q, n=40):
    """Gently curved line between two points (for sea routes)."""
    (x0, y0), (x1, y1) = p[:2], q[:2]
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    nx, ny = -(y1 - y0), (x1 - x0)
    cx, cy = mx + 0.15 * nx, my + 0.15 * ny
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append([(1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1,
                    (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1])
    return pts


# ---------------------------------------------------------------- build (offline)
def build(fetch_routes=True):
    tr = pd.read_csv(CACHE / "flows_trade.csv", dtype={"hs": str})
    tr = tr[tr["origin"].isin(HUBS) & tr["dest"].isin(HUBS)].fillna(0)
    months = sorted(tr["month"].unique())
    modes = pd.read_csv(CACHE / "flows_modes.csv", dtype={"hs": str}) if (CACHE / "flows_modes.csv").exists() else None
    rem = pd.read_csv(CACHE / "flows_removals.csv")
    rem = rem[rem["country"].isin(HUBS)].sort_values("year").groupby("country").last()

    data = {"months": months, "hubs": {k: {"lon": v[0], "lat": v[1], "name": v[2]} for k, v in HUBS.items()},
            "products": {}, "countries": {}, "sources": {
                "flows": "Eurostat Comext DS-045409 (monthly, EU-reported)",
                "modes": "Eurostat Comext DS-059334 (extra-EU, by transport mode)",
                "removals": "Eurostat for_remov (roundwood removals)",
                "routes": "OSRM / OpenStreetMap road paths between national hubs (modelled)"}}
    for hs, name in PRODUCTS.items():
        p = tr[tr["hs"] == hs]
        tot = p.groupby(["origin", "dest"])["tonnes"].sum().sort_values(ascending=False)
        routes = []
        for (o, d), t in tot.head(TOP_ROUTES).items():
            pm = p[(p["origin"] == o) & (p["dest"] == d)].set_index("month").reindex(months).fillna(0)
            r = osrm_route(o, d) if fetch_routes or (CACHE / "routes" / f"{o}-{d}.json").exists() else \
                {"path": arc(HUBS[o], HUBS[d]), "km": round(haversine(HUBS[o], HUBS[d])), "source": "sea"}
            mode = None
            if modes is not None:
                m = modes[(modes["origin"] == o) & (modes["dest"] == d) & (modes["hs"] == hs)]
                if len(m):
                    mode = m.groupby("mode")["tonnes"].sum().idxmax()
            routes.append({
                "from": o, "to": d, "km": r["km"], "geom": r["source"], "mode": mode or "intra-EU (mostly road)",
                "path": [[round(x, 4), round(y, 4)] for x, y in r["path"]],
                "t": [round(v, 1) for v in pm["tonnes"]],
                "eur_t": [round(e / t, 1) if t > 1 else None for e, t in zip(pm["eur"], pm["tonnes"])],
            })
        season = p.groupby("month")["tonnes"].sum().reindex(months).fillna(0)
        price = (p.groupby("month")["eur"].sum() / p.groupby("month")["tonnes"].sum()).reindex(months)
        data["products"][hs] = {"name": name, "routes": routes,
                                "monthly_t": [round(v) for v in season],
                                "monthly_eur_t": [round(v, 1) if v == v else None for v in price]}
        print(f"{hs} {name}: {len(routes)} routes, {tot.sum() / 1e6:.1f} Mt total since {START}")
    for c in HUBS:
        exp = tr[tr["origin"] == c]["tonnes"].sum()
        imp = tr[tr["dest"] == c]["tonnes"].sum()
        data["countries"][c] = {"exports_t": round(exp), "imports_t": round(imp),
                                "removals_1000m3": float(rem.loc[c, "removals_1000m3"]) if c in rem.index else None,
                                "removals_year": int(rem.loc[c, "year"]) if c in rem.index else None}
    STATIC.mkdir(exist_ok=True)
    (STATIC / "flows_data.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote static/flows_data.json ({(STATIC / 'flows_data.json').stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    CACHE.mkdir(exist_ok=True)
    if a.refresh:
        refresh_trade()
        refresh_modes()
        refresh_removals()
    build(fetch_routes=True)
