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
        # normalise line endings so a Windows checkout (git autocrlf) hashes the same as Linux/macOS
        raw = (ROOT / plot["satellite_cache"]).read_bytes().replace(b"\r\n", b"\n")
        return hashlib.sha256(raw).hexdigest()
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
                   "date": str(w["date"]), "truck": w["truck"],
                   "buyer": str(w.get("buyer", "")), "species": str(w.get("species", ""))}
        if isinstance(flag, str) and flag:
            payload["flag"] = flag  # inside the hash: a warning cannot be quietly removed afterwards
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


# ---------------------------------------------------------------- persisted ledger anchor
# The chain alone only proves the entries are consistent with EACH OTHER: whoever edits the CSV can simply
# rebuild the chain. The anchor is the published copy of every entry hash (in production: timestamped /
# written to a public log). Re-checking today's paperwork against it catches any edit, deletion or
# insertion made after anchoring.
ANCHOR = ROOT / "data" / "ledger_anchor.json"


def load_anchor():
    try:
        return json.loads(ANCHOR.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def write_anchor(plots, waybills, path=ANCHOR):
    """Anchor the current statement of every plot (run once when the paperwork is accepted)."""
    import datetime as _dt
    out = {}
    for p in plots:
        entries = build_wallet(p, waybills)
        out[p["id"]] = {"anchored_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                        "n_entries": len(entries), "head": entries[-1]["hash"],
                        "hashes": [e["hash"] for e in entries]}
    Path(path).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


def verify_anchor(plot_id, entries, anchor=None):
    """Compare a freshly built statement with the anchored one.

    Returns (ok, index, message). ok is None when the plot was never anchored (a warning, never green).
    Fails closed: entries appended after anchoring also fail until someone re-anchors on purpose.
    """
    anchor = load_anchor() if anchor is None else anchor
    a = anchor.get(plot_id)
    if not a:
        return None, None, "not anchored yet"
    broken = verify(entries)
    if broken is not None:
        return False, broken, f"entry #{broken} no longer matches its own hash"
    hashes = a["hashes"]
    for i, h in enumerate(hashes):
        if i >= len(entries):
            return False, i, f"entry #{i} was deleted (anchored {len(hashes)} entries, now {len(entries)})"
        if entries[i]["hash"] != h:
            return False, i, f"entry #{i} ({entries[i].get('waybill', 'deposit')}) differs from the anchored ledger"
    if len(entries) > len(hashes):
        i = len(hashes)
        return False, i, (f"entry #{i} ({entries[i].get('waybill', '?')}) was added after anchoring "
                          f"(anchored {len(hashes)} entries, now {len(entries)})")
    return True, None, "matches the anchored ledger"


if __name__ == "__main__":
    import sys
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    if "--anchor" in sys.argv:
        write_anchor(plots, wb)
        print(f"anchored {len(plots)} plots -> {ANCHOR}")
    for p in plots:
        st = build_wallet(p, wb)
        bad = [e for e in st if e["status"] == "RED"]
        print(f"{p['id']:>4}: deposit {st[0]['m3']:7.0f} m³, final balance {st[-1]['balance']:8.0f} m³, "
              f"{len(bad)} RED entries, chain {'intact' if verify(st) is None else 'BROKEN'}, "
              f"anchor {verify_anchor(p['id'], st)[2]}, head {st[-1]['hash'][:12]}")
