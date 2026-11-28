"""Verdict engine: compare the satellite ledger with the paperwork ledger.

Plot capacity is a RANGE: cut hectares x YIELD_MIN..YIELD_MAX m3/ha.
  RED    claimed volume > max capacity
  RED    waybills exist but the satellite shows no cutting
  RED    loads dated before the forest was cut (before the last intact observation)
  YELLOW claimed volume implies more than YIELD_WARN m3/ha (near the top of the range)
  GREEN  otherwise
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
DATA = ROOT / "data"
CACHE = ROOT / "cache"

YIELD_MIN = 200  # m3 per hectare, low end for a Lithuanian clear-cut
YIELD_MAX = 350  # m3 per hectare, high end
YIELD_WARN = 300  # above this implied yield -> YELLOW

RED, YELLOW, GREEN = "RED", "YELLOW", "GREEN"


def load_plots():
    """Synthetic plots (data/plots.json) + real satellite plots (data/real_plots.json)."""
    plots = json.loads((DATA / "plots.json").read_text(encoding="utf-8"))
    real = DATA / "real_plots.json"
    if real.exists():
        plots = json.loads(real.read_text(encoding="utf-8")) + plots
    for p in plots:
        if "satellite_cache" in p:  # real plot: result written by satellite.py
            p["satellite"] = json.loads((ROOT / p["satellite_cache"]).read_text(encoding="utf-8"))
        s1 = CACHE / f"{p['id']}_s1.json"
        if s1.exists():  # Sentinel-1 radar: supporting evidence only, verdict rules use optical dates
            p["radar"] = json.loads(s1.read_text(encoding="utf-8"))
    return plots


def load_waybills():
    frames = [pd.read_csv(DATA / "waybills.csv")]
    extra = DATA / "real_waybills.csv"
    if extra.exists():
        frames.insert(0, pd.read_csv(extra))
    wb = pd.concat(frames, ignore_index=True)
    wb["date"] = pd.to_datetime(wb["date"]).dt.date
    return wb


def judge_plot(plot, waybills):
    """Return a dict with verdict, reasons and the numbers behind them."""
    sat = plot["satellite"]
    wb = waybills[waybills["plot_id"] == plot["id"]].sort_values("date")
    claimed = float(wb["volume_m3"].sum())
    cut_ha = float(sat.get("cut_ha") or 0.0)
    cap_min, cap_max = cut_ha * YIELD_MIN, cut_ha * YIELD_MAX
    reasons, verdict = [], GREEN

    if len(wb) and not sat.get("cut_detected"):
        verdict = RED
        reasons.append(f"{len(wb)} waybills claim this plot, but the satellite shows no cutting.")
    if sat.get("cut_detected") and claimed > cap_max:
        verdict = RED
        reasons.append(
            f"Claimed {claimed:,.0f} m3 but {cut_ha:.2f} ha can yield at most {cap_max:,.0f} m3 "
            f"({claimed / cap_max:.1f}x the maximum).")

    early = []
    if sat.get("cut_detected") and sat.get("last_intact_date"):
        intact = pd.to_datetime(sat["last_intact_date"]).date()
        early = wb[wb["date"] < intact]
        if len(early):
            verdict = RED
            reasons.append(
                f"{len(early)} load(s) dated before {intact} - the forest was still standing then.")

    dup = wb[wb.duplicated(["truck", "date", "volume_m3"], keep="first")]
    if len(dup):
        verdict = RED
        reasons.append(f"{len(dup)} waybill(s) reuse the paperwork of an earlier load (same truck, date and volume).")

    implied = claimed / cut_ha if cut_ha else None
    if verdict == GREEN and implied and implied > YIELD_WARN:
        verdict = YELLOW
        reasons.append(f"Implied yield {implied:.0f} m3/ha is near the top of the "
                       f"{YIELD_MIN}-{YIELD_MAX} m3/ha range.")
    if verdict == GREEN:
        reasons.append(
            f"Claimed {claimed:,.0f} m3 fits the capacity range {cap_min:,.0f}-{cap_max:,.0f} m3."
            if len(wb) else "No waybills claim this plot.")

    # Per-waybill flags: dated before the cut, or pushing the running total over max capacity.
    running = wb["volume_m3"].cumsum()
    flags = {}
    for (_, row), total in zip(wb.iterrows(), running):
        f = []
        if len(early) and row["waybill_id"] in set(early["waybill_id"]):
            f.append("dated before the cut")
        if not sat.get("cut_detected"):
            f.append("no cutting visible on this plot")
        elif total > cap_max:
            f.append("over plot capacity (running total)")
        if row["waybill_id"] in set(dup["waybill_id"]):
            f.append("duplicate of an earlier load")
        flags[row["waybill_id"]] = f

    return {
        "plot_id": plot["id"],
        "verdict": verdict,
        "reasons": reasons,
        "claimed_m3": claimed,
        "cut_ha": cut_ha,
        "cap_min_m3": cap_min,
        "cap_max_m3": cap_max,
        "implied_yield": implied,
        "n_waybills": int(len(wb)),
        "waybill_flags": flags,
    }


def judge_all():
    plots, wb = load_plots(), load_waybills()
    return plots, wb, {p["id"]: judge_plot(p, wb) for p in plots}


if __name__ == "__main__":
    plots, wb, results = judge_all()
    for p in plots:
        r = results[p["id"]]
        print(f"{p['id']:>10} {r['verdict']:<6} claimed={r['claimed_m3']:7.0f} "
              f"cap={r['cap_min_m3']:.0f}-{r['cap_max_m3']:.0f}  {r['reasons'][0]}")
