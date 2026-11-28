"""Country-level origin check from FREE public databases (no keys).

Same idea as the plot check, one level up: can the claimed origin COUNTRY have produced the wood?

Sources
  - Eurostat Comext DS-045409 (EU trade by HS code): EU27 imports per partner country, tonnes.
    https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/  (open, no key)
  - FAOSTAT Forestry (bulk file): per country production / imports / exports in m3.
    https://bulks-faostat.fao.org/production/Forestry_E_All_Data_(Normalized).zip  (open, no key)

Checks per country and year (all volumes m3, FAOSTAT):
  WOOD BALANCE  logs needed for the reported sawnwood + plywood (yield RANGE) vs
                log supply = industrial roundwood production + imports
                RED    even the most generous yields need more logs than the country had
                YELLOW only the least generous yields need more
  RE-EXPORT     exports of a product vs its production
                RED    exports > 0 but production is zero -> origin is elsewhere
                YELLOW exports > production -> part of it is re-export
Eurostat Comext adds what the EU actually imported from that country (tonnes) for the chart.

  python trade.py --refresh        download both sources into cache/ (run once, online)
  python trade.py KZ               print the check for one country (offline, from cache)
"""
import argparse
import io
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
COMEXT = ("https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/DS-045409/"
          "A.EU27_2020.{partners}.{products}.1.QUANTITY_IN_100KG?startPeriod=2018&format=SDMX-CSV")
FAO_ZIP = "https://bulks-faostat.fao.org/production/Forestry_E_All_Data_(Normalized).zip"

COUNTRIES = {  # ISO2 -> (display name, FAOSTAT area code)
    "KZ": ("Kazakhstan", 108), "GE": ("Georgia", 73), "TR": ("Türkiye", 223), "KG": ("Kyrgyzstan", 113),
    "UZ": ("Uzbekistan", 235), "AM": ("Armenia", 1), "AE": ("United Arab Emirates", 225),
    "CN": ("China (mainland)", 41), "UA": ("Ukraine", 230), "RU": ("Russia", 185), "BY": ("Belarus", 57),
}
PRODUCTS = {  # name -> (HS code, FAOSTAT item code, yield range m3 product per m3 log)
    "plywood": ("4412", 1640, (0.35, 0.55)),
    "sawnwood": ("4407", 1872, (0.45, 0.65)),
}
LOGS = 1865  # FAOSTAT "Industrial roundwood" (some countries book all logs as "other industrial")
SANCTIONED = ("RU", "BY")


# ---------------------------------------------------------------- download (online, once)
def refresh_comext():
    url = COMEXT.format(partners="+".join(COUNTRIES), products="+".join(p[0] for p in PRODUCTS.values()))
    d = pd.read_csv(url)
    out = pd.DataFrame({"partner": d["partner"], "hs": d["product"].astype(str), "year": d["TIME_PERIOD"],
                        "tonnes": d["OBS_VALUE"] / 10})
    out.to_csv(CACHE / "trade_eu_imports.csv", index=False)
    print(f"Comext: {len(out)} rows -> cache/trade_eu_imports.csv")


def refresh_faostat():
    import urllib.request
    print("FAOSTAT: downloading forestry bulk file (~18 MB)...")
    raw = urllib.request.urlopen(FAO_ZIP, timeout=300).read()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = next(n for n in z.namelist() if "All_Data" in n)
        d = pd.read_csv(z.open(name), encoding="utf-8",
                        usecols=["Area Code", "Area", "Item Code", "Item", "Element", "Year", "Unit", "Value", "Flag"])
    items = [LOGS] + [p[1] for p in PRODUCTS.values()]
    d = d[d["Area Code"].isin([c[1] for c in COUNTRIES.values()]) & d["Item Code"].isin(items) & (d["Year"] >= 2015)
          & d["Element"].isin(["Production", "Import quantity", "Export quantity"])]
    d.to_csv(CACHE / "faostat_wood.csv", index=False)
    print(f"FAOSTAT: {len(d)} rows -> cache/faostat_wood.csv")


# ---------------------------------------------------------------- check (offline)
def load():
    fao = pd.read_csv(CACHE / "faostat_wood.csv")
    eu = pd.read_csv(CACHE / "trade_eu_imports.csv", dtype={"hs": str})
    return fao, eu


def country_check(iso, fao=None):
    """One row per year: verdict, reasons and the numbers behind them."""
    if fao is None:
        fao, _ = load()
    f = fao[fao["Area Code"] == COUNTRIES[iso][1]]

    def val(code, element, year):
        v = f[(f["Item Code"] == code) & (f["Element"] == element) & (f["Year"] == year)]["Value"]
        return float(v.iloc[0]) if len(v) else 0.0

    rows = []
    for year in sorted(f["Year"].unique()):
        supply = val(LOGS, "Production", year) + val(LOGS, "Import quantity", year)
        need_lo = need_hi = 0.0
        reasons, verdict = [], "GREEN"
        row = {"year": int(year), "log_supply_m3": supply}
        for name, (_, code, (y_lo, y_hi)) in PRODUCTS.items():
            prod, exp, imp = (val(code, e, year) for e in ("Production", "Export quantity", "Import quantity"))
            row.update({f"{name}_production_m3": prod, f"{name}_exports_m3": exp, f"{name}_imports_m3": imp})
            need_lo += prod / y_hi
            need_hi += prod / y_lo
            if exp > 0 and prod == 0:
                verdict = "RED"
                reasons.append(f"exports {exp:,.0f} m³ of {name} but produces none: re-export, origin is elsewhere")
            elif exp > prod:
                verdict = "RED" if verdict == "RED" else "YELLOW"
                reasons.append(f"{name} exports {exp:,.0f} m³ exceed production {prod:,.0f} m³: part is re-export")
        row.update(logs_needed_min_m3=need_lo, logs_needed_max_m3=need_hi)
        if supply > 0 and need_lo > supply:
            verdict = "RED"
            reasons.append(f"its sawnwood + plywood need at least {need_lo:,.0f} m³ of logs, but it only had "
                           f"{supply:,.0f} m³ ({need_lo / supply:.1f}x)")
        elif supply > 0 and need_hi > supply:
            verdict = "RED" if verdict == "RED" else "YELLOW"
            reasons.append(f"its sawnwood + plywood may need up to {need_hi:,.0f} m³ of logs, "
                           f"more than the {supply:,.0f} m³ it had")
        if not reasons:
            reasons.append(f"wood balance fits: needs {need_lo:,.0f}–{need_hi:,.0f} m³ of logs, had {supply:,.0f} m³")
        row.update(verdict=verdict, reasons=reasons)
        rows.append(row)
    return pd.DataFrame(rows)


def eu_imports(product="plywood", eu=None):
    if eu is None:
        _, eu = load()
    hs = PRODUCTS[product][0]
    t = eu[eu["hs"] == hs].pivot_table(index="year", columns="partner", values="tonnes", aggfunc="sum")
    return t.fillna(0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("country", nargs="?", default="KZ")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    CACHE.mkdir(exist_ok=True)
    if a.refresh:
        refresh_comext()
        refresh_faostat()
    pd.set_option("display.width", 200)
    print(country_check(a.country, a.product)[["year", "verdict", "reason"]].to_string(index=False))
    print("\nEU27 imports, tonnes:")
    print(eu_imports(a.product).round(0).astype(int).to_string())
