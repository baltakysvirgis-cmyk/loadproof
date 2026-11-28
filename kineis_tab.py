"""Kinéis load events tab: paste a 23-byte satellite message, see it become a wood-wallet withdrawal."""
import pandas as pd
import streamlit as st

import kineis
import ledger
import wallet

COLORS = {"RED": "#d62828", "YELLOW": "#f2b705", "GREEN": "#2a9d4b"}
RESULT_COLOR = {"NEW": "#2a9d4b", "DUPLICATE": "#888888", "REJECTED": "#d62828", "CONFLICT": "#d62828"}


def render():
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    st.subheader("📡 Kinéis load events: Copernicus sees the cut, Kinéis hears the load")
    st.caption("A tag on the truck or log pile sends one signed 23-byte message by satellite (no mobile coverage "
               "needed). Each message that passes the signature and location checks becomes a withdrawal in the "
               "plot's wood wallet, labelled **sensor-verified (Kinéis)**. Demo data below is synthetic.")
    with st.expander("Message layout (23 bytes) and assumptions"):
        st.code("seq u16 | plot u16 | volume dm³ u16 | lat u24 | lon u24 | unix time u32 | HMAC-SHA256 tag, 7 bytes\n"
                "2 + 2 + 2 + 3 + 3 + 4 + 7 = 23 bytes (Kinéis KIM1 payload limit)", language="text")
        st.markdown(
            "- The tag sends every event 3–5 times because a single message arrives only ~23% of the time; repeats "
            "with the same sequence number are counted once.\n"
            "- The Doppler fix (~150 m) and device id come from the Kinéis portal, not from the payload. "
            f"Tolerance = fix accuracy + {kineis.LANDING_MARGIN_M:.0f} m landing margin; without a Doppler fix the "
            "location is only *unverified* (a tag can claim any position).\n"
            "- The device key below is a public demo key. The portal export columns are **placeholders**: we have "
            "not seen a real export.")

    if "kineis_inbox" not in st.session_state:
        st.session_state.kineis_inbox = []
    inbox = st.session_state.kineis_inbox

    b1, b2, b3 = st.columns(3)
    if b1.button("▶ Load sample traffic (plot A)", type="primary", width="stretch"):
        st.session_state.kineis_inbox = inbox = kineis.sample_messages(plots)
    if b2.button("Clear inbox", width="stretch"):
        st.session_state.kineis_inbox = inbox = []
    b3.caption(f"{len(inbox)} message(s) received")

    with st.expander("➕ Paste from serial (the LoadTag sketch output, or plain hex)", expanded=not inbox):
        st.caption("Open the Arduino serial monitor (115200), press the button on the tag, then copy the lines that "
                   "contain `hex=` (or the whole log) and paste them here. Every 46-hex-digit payload is added; the "
                   "repeats the tag prints are the same event and are counted once.")
        hexin = st.text_area("Serial output / hex", key="k_hex", height=110,
                             placeholder="LOADEVENT seq=1 plot=2 dm3=31500 time=1780000000 hex=000100027B0C80…")
        c = st.columns([2, 1, 1, 1])
        dev = c[0].text_input("Device id (from the Kinéis portal)", value="DEMO-TAG-1", key="k_dev")
        flat = c[1].text_input("Doppler fix lat", key="k_flat")
        flon = c[2].text_input("Doppler fix lon", key="k_flon")
        facc = c[3].text_input("Fix ±m", value="150", key="k_facc")
        if st.button("Add message(s)"):
            found = kineis.extract_hex(hexin)
            if not found:
                st.error("No 23-byte payload (46 hex digits) found in the pasted text.")
            else:
                try:
                    fix = {"lat": float(flat), "lon": float(flon), "accuracy_m": float(facc or 150)} if flat and flon else None
                except ValueError:
                    st.error("Fix lat/lon/accuracy must be numbers.")
                    return
                for h in found:
                    inbox.append({"device": dev, "payload": h, **({"fix": fix} if fix else {})})
                st.rerun()

    with st.expander("📥 Import a Kinéis portal export (CSV or JSON): column names are placeholders"):
        st.caption("Edit the right-hand names to match your real export. Payload is assumed to be hex.")
        fm = {k: st.text_input(k, value=v, key=f"k_fm_{k}") for k, v in kineis.PORTAL_FIELD_MAP.items()}
        up = st.file_uploader("Export file", type=["csv", "json"], key="k_up")
        if up is not None and st.button("Import file"):
            try:
                msgs = kineis.parse_portal_export(up.getvalue(), "json" if up.name.endswith(".json") else "csv", fm)
                inbox.extend(msgs)
                st.success(f"Imported {len(msgs)} message(s).")
                st.rerun()
            except Exception as e:  # unknown schema: show the problem instead of crashing the tab
                st.error(f"Could not read the export with this mapping: {e!r}")

    if not inbox:
        st.info("Inbox is empty. Load the sample traffic to see the flow.")
        return

    rows, wb_after = kineis.ingest(inbox, plots, wb)
    table = pd.DataFrame(rows)[["seq", "plot", "m3", "time_utc", "signature", "result", "location", "note"]]
    st.markdown("#### Messages received")
    st.dataframe(table.style.format({"m3": "{:.1f}"}, na_rep="").map(
        lambda v: f"background-color:{RESULT_COLOR[v]};color:white" if v in RESULT_COLOR else "", subset=["result"]),
        hide_index=True, width="stretch")
    n = pd.Series([r["result"] for r in rows]).value_counts()
    st.caption(f"{n.get('NEW', 0)} new withdrawal(s), {n.get('DUPLICATE', 0)} repeat(s) ignored, "
               f"{n.get('REJECTED', 0) + n.get('CONFLICT', 0)} rejected.")

    used = sorted({r["plot"] for r in rows if r["result"] == "NEW"})
    if not used:
        st.warning("No message was accepted, so no wallet changed.")
        return
    pid = st.selectbox("Wallet to inspect", used)
    plot = next(p for p in plots if p["id"] == pid)
    before, after = kineis.wallet_before_after(plot, wb, wb_after)
    m1, m2, m3 = st.columns(3)
    m1.metric("Balance before", f"{before[-1]['balance']:,.1f} m³")
    m2.metric("Balance after", f"{after[-1]['balance']:,.1f} m³",
              f"{after[-1]['balance'] - before[-1]['balance']:+,.1f} m³", delta_color="off")
    broken = wallet.verify(after)
    m3.metric("Hash chain", "intact" if broken is None else f"BROKEN at #{broken}")

    ks = [(i, e) for i, e in enumerate(after) if e.get("source") == kineis.SOURCE_LABEL]
    st.markdown(f"#### Sensor-verified withdrawals on plot {pid}")
    st.dataframe(pd.DataFrame([{"#": i, "date": e["date"], "event": e["waybill"], "source": e["source"],
                                "m³": -e["m3"], "balance": e["balance"],
                                "status": e["status"] if e["status"] != "OK" else "", "why": e["note"],
                                "hash": e["hash"][:10] + "…"} for i, e in ks]).style.format(
        {"m³": "{:+,.1f}", "balance": "{:,.1f}"}).map(
        lambda v: f"background-color:{COLORS[v]};color:white" if v in COLORS else "", subset=["status"]),
        hide_index=True, width="stretch")

    st.markdown("#### Decode one message")
    pick = st.selectbox("Message", range(len(inbox)), format_func=lambda i: f"#{i + 1}  seq {rows[i]['seq']}  "
                        f"{rows[i]['result']}")
    d = kineis.decode(inbox[pick]["payload"], kineis.DEVICE_KEYS.get(inbox[pick].get("device")))
    st.code(d["hex"], language="text")
    st.json({k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items() if k not in ("hex", "body_hex")})
