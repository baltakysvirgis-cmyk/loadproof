"""Clearinghouse: run the wood wallet over EVERY plot at once and look across buyers.

A single buyer only sees its own waybills, so one load can be sold twice to two buyers and neither notices.
The clearinghouse sees the whole market: the same physical load (truck, date, volume) on more than one
waybill is a double spend, and it is worse when the copies went to different buyers or claim different plots.
"""
import pandas as pd

import ledger
import wallet


def portfolio(plots, waybills, anchor=None):
    anchor = wallet.load_anchor() if anchor is None else anchor
    rows = []
    for p in plots:
        e = wallet.build_wallet(p, waybills)
        ok, _, msg = wallet.verify_anchor(p["id"], e, anchor)
        rows.append({"plot": p["id"], "name": p["name"],
                     "data": ("SYNTHETIC plot + waybills" if str(p.get("synthetic", True)).lower() == "true"
                              else "REAL Sentinel-2 + SYNTHETIC waybills"),
                     "real": str(p.get("synthetic", True)).lower() != "true",
                     "deposit m³": e[0]["m3"], "withdrawn m³": round(sum(x["m3"] for x in e[1:]), 1),
                     "balance m³": e[-1]["balance"], "waybills": len(e) - 1,
                     "RED entries": sum(x["status"] == "RED" for x in e),
                     "verdict": "RED" if ok is False else (lambda v: "YELLOW" if ok is None and v == "GREEN" else v)(
                         ledger.judge_plot(p, waybills)["verdict"]),
                     "anchor": "✅ " + msg if ok else ("⛔ " + msg if ok is False else "– " + msg)})
    return pd.DataFrame(rows)


def double_spends(waybills):
    """Every physical load presented on more than one waybill, across all plots and buyers.

    DEMO HEURISTIC: a "load" is keyed by truck + date + volume. Real matching would use the signed Kineis
    load-tag ID / StanForD harvester records; this key can miss re-typed volumes and flag coincidences."""
    wb = waybills.copy()
    wb["load"] = wb["truck"].astype(str) + " · " + wb["date"].astype(str) + " · " + wb["volume_m3"].astype(str) + " m³"
    out = []
    for load, g in wb.groupby("load"):
        if len(g) < 2:
            continue
        buyers, plots = sorted(g["buyer"].astype(str).unique()), sorted(g["plot_id"].astype(str).unique())
        kind = ("CROSS-BUYER" if len(buyers) > 1 else "same buyer") + (" + CROSS-PLOT" if len(plots) > 1 else "")
        out.append({"load (truck · date · volume)": load, "waybills": ", ".join(g["waybill_id"]),
                    "plots": ", ".join(plots), "buyers": " | ".join(buyers), "kind": kind,
                    "m³ sold twice": float(g["volume_m3"].iloc[0]) * (len(g) - 1)})
    return pd.DataFrame(out)


def resell_to_second_buyer(waybills, waybill_id, buyer="Sawmill Delta (synthetic)"):
    """Demo: the same load is shown to a second buyer under a new waybill number."""
    match = waybills[waybills["waybill_id"] == waybill_id]
    if match.empty:  # nothing to resell: leave the market unchanged
        return waybills
    row = match.iloc[[0]].copy()
    row["waybill_id"] = waybill_id + "-B"
    row["buyer"] = buyer
    return pd.concat([waybills, row], ignore_index=True)


if __name__ == "__main__":  # offline self-test
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    pf = portfolio(plots, wb)
    print(pf[["plot", "deposit m³", "balance m³", "RED entries", "verdict", "anchor"]].to_string(index=False))
    ds = double_spends(wb)
    print(ds.to_string(index=False))
    ds2 = double_spends(resell_to_second_buyer(wb, "W-1001"))
    assert (ds2["kind"].str.startswith("CROSS-BUYER")).any()
    print("cross-buyer resale detected: OK")
