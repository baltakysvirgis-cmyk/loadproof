"""Wood wallet: every forest plot is a bank account funded by the satellite.

  DEPOSIT     the satellite measures the cut: cut ha x YIELD_MAX m3/ha is the most wood that can
              ever leave this plot (the generous end of the range, so the benefit of the doubt
              goes to the seller). Dated when the cut window opens (last date seen intact).
  WITHDRAWAL  every waybill that claims the plot takes its volume out of the balance.

  Rules (like a bank refusing a bad payment):
    OVERDRAFT     withdrawal takes the balance below zero          -> RED
    BACKDATED     withdrawal dated before the forest was cut        -> RED  (spent before deposit)
    DOUBLE SPEND  the same load (truck, date, volume) presented again -> RED
    LOW BALANCE   implied yield already above YIELD_WARN m3/ha       -> YELLOW

  Tamper evidence: entries form a hash chain (each entry's SHA-256 covers the previous hash), like a
  bank statement where changing one old line breaks every line after it. The genesis entry hashes the
  satellite evidence file itself, so the deposit cannot be quietly inflated either.
"""
import hashlib
import json
from pathlib import Path

import ledger

ROOT = Path(__file__).parent
GENESIS = "0" * 64


def _h(prev, payload):
    blob = prev + json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def evidence_hash(plot):
    """Hash of the satellite evidence: the cache file for real plots, the inline record for synthetic."""
    if "satellite_cache" in plot:
        return hashlib.sha256((ROOT / plot["satellite_cache"]).read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(plot["satellite"], sort_keys=True).encode()).hexdigest()


def build_wallet(plot, waybills):
    """Return the plot's statement: list of entries (deposit first, then withdrawals by date)."""
    sat = plot["satellite"]
    cut_ha = float(sat.get("cut_ha") or 0.0)
    deposit = cut_ha * ledger.YIELD_MAX
    warn_level = deposit - cut_ha * ledger.YIELD_WARN  # balance below this = YELLOW zone
    intact = sat.get("last_intact_date")
    entries = []
    payload = {"type": "DEPOSIT", "plot": plot["id"], "m3": round(deposit, 1),
               "date": sat.get("last_intact_date") or sat.get("cut_date"),  # cut window opens
               "evidence_sha256": evidence_hash(plot),
               "basis": f"{cut_ha:.2f} ha x {ledger.YIELD_MAX} m3/ha ({sat['source']})"}
    h = _h(GENESIS, payload)
    entries.append({**payload, "balance": round(deposit, 1), "status": "OK", "note": "", "prev": GENESIS, "hash": h})

    balance, seen = deposit, {}
    wb = waybills[waybills["plot_id"] == plot["id"]].sort_values(["date", "waybill_id"])
    for _, w in wb.iterrows():
        vol = float(w["volume_m3"])
        balance -= vol
        key = (w["truck"], str(w["date"]), vol)
        notes, status = [], "OK"
        if not sat.get("cut_detected"):
            status, notes = "RED", ["no deposit: satellite sees no cut"]
        if intact and str(w["date"]) < intact:
            status = "RED"
            notes.append(f"backdated: forest still standing on {w['date']}")
        if key in seen:
            status = "RED"
            notes.append(f"double spend: same load as {seen[key]}")
        seen.setdefault(key, w["waybill_id"])
        if balance < 0:
            status = "RED"
            notes.append(f"overdraft {balance:,.0f} m³")
        elif status == "OK" and balance < warn_level:
            status = "YELLOW"
            notes.append("low balance: near the top of the yield range")
        flag = w.get("flag")  # optional column: extra evidence checks (e.g. Kineis location) raise a warning
        if isinstance(flag, str) and flag:
            status = "YELLOW" if status == "OK" else status
            notes.append(flag)
        payload = {"type": "WITHDRAWAL", "plot": plot["id"], "waybill": w["waybill_id"], "m3": vol,
                   "date": str(w["date"]), "truck": w["truck"]}
        source = w.get("source")  # optional column: who witnessed the load, e.g. "sensor-verified (Kineis)"
        if isinstance(source, str) and source:
            payload["source"] = source  # inside the hash: the witness label cannot be changed afterwards
        prev = h
        h = _h(prev, payload)
        entries.append({**payload, "balance": round(balance, 1), "status": status,
                        "note": "; ".join(notes), "prev": prev, "hash": h})
    return entries


def verify(entries):
    """Recompute the chain. Returns index of the first broken entry, or None if intact."""
    prev = GENESIS
    for i, e in enumerate(entries):
        payload = {k: v for k, v in e.items() if k not in ("balance", "status", "note", "prev", "hash")}
        if e["prev"] != prev or _h(prev, payload) != e["hash"]:
            return i
        prev = e["hash"]
    return None


if __name__ == "__main__":
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    for p in plots:
        st = build_wallet(p, wb)
        bad = [e for e in st if e["status"] == "RED"]
        print(f"{p['id']:>4}: deposit {st[0]['m3']:7.0f} m³, final balance {st[-1]['balance']:8.0f} m³, "
              f"{len(bad)} RED entries, chain {'intact' if verify(st) is None else 'BROKEN'}, head {st[-1]['hash'][:12]}")
