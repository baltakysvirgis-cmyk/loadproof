"""Export the data the static alert console (site/index.html) needs into site/data.json + site/assets/.

Run from the repo root:  python site/build_data.py
Every number comes from the existing Python modules / caches. Things without real data are flagged demo=True.
"""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

import hashlib  # noqa: E402

import beetle  # noqa: E402
import harvest  # noqa: E402
import kineis  # noqa: E402
import ledger  # noqa: E402
import wallet  # noqa: E402


def real(p):
    return str(p.get("synthetic", True)).lower() != "true"


def crop_before_after():
    """True-colour BEFORE / AFTER panels from cache/LT1_before_after.png (satellite.py output)."""
    from PIL import Image
    src = ROOT / "cache" / "LT1_before_after.png"
    if not src.exists():
        return None
    im = Image.open(src).convert("RGB")
    out = {}
    for name, box in (("before", (117, 97, 431, 515)), ("after", (559, 97, 873, 515)),
                      ("ndvi_before", (117, 555, 431, 973)), ("ndvi_after", (559, 555, 873, 973))):
        im.crop(box).resize((471, 627), Image.NEAREST).save(SITE / "assets" / f"lt1_{name}.png")
        out[name] = f"assets/lt1_{name}.png"
    return out


def plot_record(p, wb, results, anchor):
    r = results[p["id"]]
    e = wallet.build_wallet(p, wb)
    ok, _, msg = wallet.verify_anchor(p["id"], e, anchor)
    sat = p["satellite"]
    return {
        "id": p["id"], "name": p["name"], "real_satellite": real(p), "area_ha": p.get("area_ha"),
        "geometry": p["geometry"], "verdict": r["verdict"], "reasons": [x.replace("m3", "m³") for x in r["reasons"]],
        "claimed_m3": round(r["claimed_m3"], 1), "cap_min_m3": round(r["cap_min_m3"]), "cap_max_m3": round(r["cap_max_m3"]),
        "cut_ha": sat.get("cut_ha"), "cut_detected": bool(sat.get("cut_detected")),
        "last_intact": sat.get("last_intact_date"), "cut_seen": sat.get("cut_date"), "sat_source": sat.get("source"),
        "deposit_m3": e[0]["m3"], "withdrawn_m3": round(sum(x["m3"] for x in e[1:]), 1), "balance_m3": e[-1]["balance"],
        "n_waybills": len(e) - 1, "red_entries": sum(x["status"] == "RED" for x in e),
        "anchor_ok": ok, "anchor_msg": msg, "chain_head": e[-1]["hash"],
        "entries": [{"i": i, "date": str(x["date"]), "waybill": x.get("waybill", "DEPOSIT"), "m3": x["m3"],
                     "balance": x["balance"], "status": x["status"], "note": x["note"], "hash": x["hash"],
                     "prev": x["prev"], "buyer": x.get("buyer", ""), "truck": x.get("truck", ""),
                     "species": x.get("species", "")} for i, x in enumerate(e)],
    }


def web_chain(entries):
    """A browser-checkable copy of the chain: h_i = sha256(h_{i-1} + "date|entry|m3|buyer|truck").
    The site recomputes it with crypto.subtle, so the tamper toggle is a real hash check, not an animation."""
    prev = "0" * 64
    for e in entries:
        fp = f"{e['date']}|{e['waybill']}|{float(e['m3']):.1f}|{e['buyer']}|{e['truck']}"
        prev = hashlib.sha256((prev + fp).encode("utf-8")).hexdigest()
        e["web_hash"] = prev
    return entries


def _s1_last():
    p = ROOT / "cache" / "LT1_s1_recent.csv"
    return str(pd.read_csv(p)["date"].max())[:10] if p.exists() else None


def beetle_lt1():
    df, meta = beetle.load("LT1")
    if df is None:
        return None
    f, msg, rows = beetle.flag(beetle.add_baseline(df))
    return {"flag": f, "message": msg, "n_scenes": int(len(df)),
            "first": str(df["date"].min()), "last": str(df["date"].max())}


def harvest_window(plot):
    data, status = harvest.load_weather(plot, refresh=False, max_age_h=1e9)
    if not data:
        return None
    today = date.today()
    d = harvest.classify(harvest.daily_table(data), None, today)
    return {"source": data.get("_meta", {}).get("source", "Open-Meteo"), "fetched_at": data.get("_meta", {}).get("fetched_at"),
            "recommendation": harvest.recommendation(d[d["date"] >= today]),
            "days": [{"date": str(r["date"]), "status": r["status"], "reason": r["reason"],
                      "soil_t": round(float(r["soil_t"]), 1), "today": bool(r["is_today"])} for _, r in d.iterrows()]}


def ndvi_series():
    p = ROOT / "cache" / "LT1_ndvi.csv"
    df = pd.read_csv(p)
    df = df[df["clear_frac"] >= 0.6]
    return [{"date": r["date"], "ndvi": round(float(r["ndvi_median"]), 3)} for _, r in df.iterrows()]


def peru_cases():
    d = json.loads((ROOT / "data" / "real_cases" / "demo_data.json").read_text(encoding="utf-8"))
    out = []
    for c in d["cases"]:
        imgs = {}
        for k, v in (c.get("images") or {}).items():
            if not isinstance(v, str) or not (ROOT / "data" / "real_cases" / v).is_file():
                continue
            shutil.copy(ROOT / "data" / "real_cases" / v, SITE / "assets" / v)
            imgs[k] = f"assets/{v}"
        moved = (c.get("claim_vs_field") or {}).get("moved_without_authorisation_m3") or {}
        out.append({"id": c.get("id"), "verdict": c.get("verdict"), "country": c.get("country"), "official_status": c.get("official_status"),
                    "permit_title": (c.get("permit") or {}).get("title"), "holder": (c.get("permit") or {}).get("holder"),
                    "satellite_reading": c.get("satellite_reading"), "images": imgs,
                    "moved_without_authorisation_m3": moved, "map_center": c.get("map_center"),
                    "field_supervision": (c.get("claim_vs_field") or {}).get("field_supervision")})
    return out


def kineis_demo(plots, wb):
    rows, _ = kineis.ingest(kineis.sample_messages(plots), plots, wb)
    return [{k: (str(v) if v is not None else None) for k, v in r.items() if k != "hex"} for r in rows]


def main():
    plots, wb, results = ledger.judge_all()
    anchor = wallet.load_anchor()
    recs = [plot_record(p, wb, results, anchor) for p in plots]
    for r in recs:
        web_chain(r["entries"])
    lt1p = next(p for p in plots if p["id"] == "LT1")
    lt1 = next(r for r in recs if r["id"] == "LT1")
    radar = lt1p.get("radar", {})
    flags = results["LT1"]["waybill_flags"]
    red_wb = [e for r in recs for e in r["entries"][1:] if e["status"] == "RED"]
    # FIRST REAL Kinéis reading, read by hand from the Verhaert/Kinéis dashboard (CHARTS tab) on 28 Nov 2026.
    # One packet only; everything else about the sensors on the site is demo.
    iot = {"device_id": "217538", "kit": "KIM1 kit", "sketch": "official Cassini_Example_Sketch",
           "payload_bytes": 23, "interval_s": 60, "packets_confirmed": 1, "received": "2026-11-28",
           "window": "17:31-18:31 Europe/Vilnius", "temp_c": -1, "humidity_pct": 58, "pressure_hpa": 1035,
           "light": 0, "sound": 120, "pot": 255}
    data = {
        "iot": iot,
        "generated": date.today().isoformat(),
        "labels": "Real Sentinel data · synthetic waybills · demo",
        "plots": recs,
        "lt1": {"images": crop_before_after(), "radar": radar, "ndvi": ndvi_series(),
                "n_clear_scenes": lt1p["satellite"].get("n_clear_scenes"),
                "waybill_flags": {k: v for k, v in flags.items() if v},
                "harvest": harvest_window(lt1p), "beetle": beetle_lt1(),
                "s1_last": _s1_last()},
        "waybills": [{"waybill": str(w["waybill_id"]), "plot": w["plot_id"], "date": str(w["date"]),
                      "m3": float(w["volume_m3"]), "species": w["species"], "truck": w["truck"], "buyer": w["buyer"],
                      "flags": results[w["plot_id"]]["waybill_flags"].get(w["waybill_id"], [])} for _, w in wb.iterrows()],
        "peru": peru_cases(),
        "kineis_demo": kineis_demo(plots, wb),
        "kpis": {"loads_checked": int(len(wb)), "plots_monitored": len(recs),
                 "red_waybills": len(red_wb), "m3_flagged": round(sum(e["m3"] for e in red_wb)),
                 "lt1_overdraft_m3": lt1["balance_m3"],
                 "overdrawn_plots": sum(r["balance_m3"] < 0 for r in recs)},
    }
    (SITE / "data.json").write_text(json.dumps(data, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
    (SITE / "data.js").write_text("window.LP_DATA = " + json.dumps(data, ensure_ascii=False, default=str) + ";\n",
                                  encoding="utf-8")
    print(f"site/data.json: {len(recs)} plots, {len(wb)} waybills, {len(data['peru'])} Peru cases, kpis {data['kpis']}")


if __name__ == "__main__":
    main()
