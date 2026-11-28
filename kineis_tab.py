"""Kinéis load events tab: paste a satellite message, see it become a wood-wallet withdrawal."""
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
    st.caption("A tag on the truck or log pile sends one signed **23-byte** message by satellite "
               "(Kinéis / Verhaert Connect requires exactly 23 bytes). Each message that passes the signature "
               "and location checks becomes a withdrawal in the plot's wood wallet, labelled "
               "**sensor-verified (Kinéis)**. This tab decodes three layouts: the kit's current v82, the older "
               "19-byte v1 already sent, and our first v23 codec.")
    with st.expander("Message layouts and assumptions"):
        st.code("v82 (kit, 23 bytes): 0x82 | seq u16 | plot u16 | vol 0.1m3 u16 | lat i32 x1e5 | lon i32 x1e5 |\n"
                "                     unix u32 | HMAC-SHA256(key, bytes 0..18) 4 bytes\n"
                "v1  (old kit, 19 B): 0x81 | same fields through lon | HMAC over bytes 0..14 (no time; do not TX)\n"
                "v23 (our first):     seq u16 | plot u16 | vol dm3 u16 | lat u24 | lon u24 | unix u32 | HMAC 7 B",
                language="text")
        st.markdown(
            "- Auto-detect is by length and the first byte (19 B + 0x81/0x01 = v1; 23 B + 0x82 = v82; else 23 B = v23). "
            "Plot code **1 = LT1**. Device `LT-TAG-01` uses key `loadproof-demo-key-LT-TAG-01`; `DEMO-TAG-1` uses the v23 key.\n"
            "- The tag sends every event 3–5 times because a single message arrives only ~23% of the time; repeats "
            "with the same sequence number are counted once.\n"
            "- The Doppler fix (~150 m) and device id come from the portal / AllThingsTalk, not from the payload. "
            f"Tolerance = fix accuracy + {kineis.LANDING_MARGIN_M:.0f} m landing margin. Demo lat/lon (v1 0x81, v82) "
            "is not treated as a GPS witness.\n"
            "- For a 19-byte v1 paste, event time is now (or the portal receive time if you import an export). "
            "ABCL decoder: `hardware/loadtag_kineis/abcl_decoder_v82.json`. Portal export columns are placeholders.")

    if "kineis_inbox" not in st.session_state:
        st.session_state.kineis_inbox = []
    inbox = st.session_state.kineis_inbox

    b1, b2, b3, b4 = st.columns(4)
    if b1.button("▶ Sample v23 (plot A)", type="primary", width="stretch"):
        st.session_state.kineis_inbox = inbox = kineis.sample_messages(plots)
    if b2.button("▶ Sample v82 (LT1, kit)", width="stretch"):
        st.session_state.kineis_inbox = inbox = kineis.sample_v82_messages()
    if b3.button("▶ Sample v1 (19-byte)", width="stretch"):
        st.session_state.kineis_inbox = inbox = kineis.sample_v1_messages()
    if b4.button("Clear inbox", width="stretch"):
        st.session_state.kineis_inbox = inbox = []
    st.caption(f"{len(inbox)} message(s) received")

    with st.expander("➕ Paste from serial (the LoadTag sketch output, or plain hex)", expanded=not inbox):
        st.caption("Open the Arduino serial monitor (115200), press the button, copy the whole log and paste it here. "
                   "Accepts the kit JSON `{\"tx_attempt\":1,\"seq\":1,\"hex\":\"...\"}` (38 or 46 hex chars) "
                   "and our `LOADEVENT ... hex=` lines. Repeats of the same payload are counted once. For v1 (no time "
                   "in the payload) the event time is now, unless you import a portal export with a timestamp.")
        hexin = st.text_area("Serial output / hex", key="k_hex", height=110,
                             placeholder='{"tx_attempt":1,"seq":1,"hex":"8200…"}')
        c = st.columns([2, 1, 1, 1])
        dev = c[0].text_input("Device id (from the portal / AllThingsTalk)", value="LT-TAG-01", key="k_dev")
        flat = c[1].text_input("Doppler fix lat", key="k_flat")
        flon = c[2].text_input("Doppler fix lon", key="k_flon")
        facc = c[3].text_input("Fix ±m", value="150", key="k_facc")
        if st.button("Add message(s)"):
            found = kineis.extract_hex(hexin)
            if not found:
                st.error("No load-event payload found (46 hex digits for v82/v23, or 38 hex digits starting 81/01 for v1).")
            else:
                try:
                    fix = {"lat": float(flat), "lon": float(flon), "accuracy_m": float(facc or 150)} if flat and flon else None
                except ValueError:
                    st.error("Fix lat/lon/accuracy must be numbers.")
                    return
                use_dev = dev
                try:
                    if kineis.detect_format(found[0]) in ("v1", "v82") and dev in ("", "DEMO-TAG-1"):
                        use_dev = "LT-TAG-01"
                except ValueError:
                    pass
                for h in found:
                    inbox.append({"device": use_dev, "payload": h, **({"fix": fix} if fix else {})})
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
        st.info("Inbox is empty. Load a sample (v82 is what the kit should send after the 23-byte patch) to see the flow.")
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
    raw = inbox[pick]["payload"]
    fmt = kineis.detect_format(raw)
    d = kineis.decode(raw, kineis._key_for(inbox[pick].get("device"), fmt),
                      rx_time=inbox[pick].get("rx_time"))
    st.code(d["hex"], language="text")
    st.json({k: (round(v, 6) if isinstance(v, float) else v) for k, v in d.items() if k not in ("hex", "body_hex")})
