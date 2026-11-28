"""DEMO bundle in EUDR shape, per plot: one click, one zip. NOT an official due-diligence statement or TRACES filing.

Contents
  <plot>_eudr.geojson   FeatureCollection: the production-place polygon (WGS84, as EUDR Art. 9(1)(d) asks for
                        plots > 4 ha; we always send the polygon) + one feature property block per waybill
                        (date, volume, species, HS heading 4403 = wood in the rough) and the satellite verdict.
  <plot>_chain.json     the wood-wallet statement: every entry with prev hash and SHA-256, plus the anchor check.
  manifest.json         SHA-256 of each file above, so the bundle itself is tamper evident.

This is a DEMO in EUDR shape: NOT an official due-diligence statement, NOT a TRACES filing, not the official schema.
"""
import datetime as dt
import hashlib
import io
import json
import zipfile

import ledger
import wallet


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def build_geojson(plot, waybills, entries, ok=None):
    sat = plot["satellite"]
    pw = waybills[waybills["plot_id"] == plot["id"]].sort_values("date")
    loads = [{"waybill": str(w["waybill_id"]), "date": str(w["date"]), "volume_m3": float(w["volume_m3"]),
              "species": str(w.get("species", "")), "buyer": str(w.get("buyer", "")),
              "synthetic": bool(str(w.get("synthetic", True)).lower() == "true")} for _, w in pw.iterrows()]
    verdict = ledger.judge_plot(plot, waybills)["verdict"]
    props = {
        "commodity": "wood", "hs_heading": "4403",
        "production_place_id": plot["id"], "production_place_name": plot["name"],
        "country_of_production": plot.get("country", "LT" if plot["id"].startswith("LT") else "unknown"),
        "area_ha_declared": plot.get("area_ha"),
        "harvest_window": {"last_intact": sat.get("last_intact_date"), "first_cut_seen": sat.get("cut_date")},
        "satellite_cut_ha": sat.get("cut_ha"), "satellite_source": sat.get("source"),
        "satellite_evidence_sha256": wallet.evidence_hash(plot),
        "wallet": {"deposit_m3": entries[0]["m3"], "withdrawn_m3": round(sum(e["m3"] for e in entries[1:]), 1),
                   "balance_m3": entries[-1]["balance"], "chain_head_sha256": entries[-1]["hash"]},
        "loadproof_verdict": "RED" if ok is False else verdict, "ledger_anchor_ok": ok, "loads": loads,
        "data_labels": ("REAL Sentinel-2 + SYNTHETIC waybills" if str(plot.get("synthetic", True)).lower() != "true"
                        else "SYNTHETIC plot + SYNTHETIC waybills"),
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "document_type": "LoadProof DEMO bundle in EUDR shape",
        "disclaimer": "DEMO only: NOT an official EUDR due-diligence statement or TRACES filing. Leads, not proof of illegality.",
    }
    return {"type": "FeatureCollection",
            "features": [{"type": "Feature", "geometry": plot["geometry"], "properties": props}]}


def bundle_for(plot, waybills, entries=None):
    """Return (filename, zip bytes). Pass the entries shown on screen so a forged view exports as forged."""
    entries = wallet.build_wallet(plot, waybills) if entries is None else entries
    ok, idx, msg = wallet.verify_anchor(plot["id"], entries)
    gj = json.dumps(build_geojson(plot, waybills, entries, ok), indent=1, ensure_ascii=False, default=str).encode("utf-8")
    chain = json.dumps({"plot": plot["id"], "anchor_check": {"ok": ok, "first_bad_entry": idx, "message": msg},
                        "entries": entries}, indent=1, ensure_ascii=False, default=str).encode("utf-8")
    files = {f"{plot['id']}_eudr.geojson": gj, f"{plot['id']}_chain.json": chain}
    manifest = json.dumps({"files": {k: _sha(v) for k, v in files.items()},
                           "chain_head_sha256": entries[-1]["hash"]}, indent=1).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, v)
        z.writestr("manifest.json", manifest)
    return f"loadproof_eudr_{plot['id']}.zip", buf.getvalue()


if __name__ == "__main__":  # offline self-test
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    for p in plots:
        name, blob = bundle_for(p, wb)
        z = zipfile.ZipFile(io.BytesIO(blob))
        man = json.loads(z.read("manifest.json"))
        assert all(_sha(z.read(k)) == h for k, h in man["files"].items())
        gj = json.loads(z.read(f"{p['id']}_eudr.geojson"))
        assert gj["features"][0]["geometry"]["type"] in ("Polygon", "MultiPolygon")
        print(f"{name}: {len(blob):,} bytes, verdict {gj['features'][0]['properties']['loadproof_verdict']}, OK")
