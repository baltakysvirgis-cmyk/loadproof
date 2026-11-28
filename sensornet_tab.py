"""Forest OS tab: 📡 Sensor network. Proposed 23-byte v0x83 ground-node payload and how it feeds the harvest-window rules."""
import time

import pandas as pd
import streamlit as st

import harvest
import sensornet


def render():
    st.subheader("📡 Sensor network: ground nodes that correct the forecast, per plot")
    st.caption("Forest OS step 2 (**proposal, nothing flashed**). A small node in the forest reports soil temperature, soil moisture and air "
               "by Kinéis satellite (exactly 23 bytes). The harvest-window rules then use the real soil values instead of a weather-model guess. "
               "Over time the readings make a data set nobody else has.")
    st.warning("**What exists today:** the Grove kit has **air temperature and humidity only**. Soil temperature and soil moisture probes are "
               "**roadmap**: they are not in the kit, not wired, not tested. Fields a node cannot measure are sent as 'not measured'. No bill of materials "
               "is shown because we have no sourced prices.")

    with st.expander("Payload v0x83 (23 bytes)", expanded=True):
        layout = pd.DataFrame([
            ("0", "1", "version", "0x83", ""), ("1–2", "2", "node id", "u16", ""), ("3–4", "2", "seq", "u16", "dedupe"),
            ("5–6", "2", "soil temp 10 cm", "i16 × 0.01 °C", "0x8000 = not measured"),
            ("7–8", "2", "soil temp 20 cm", "i16 × 0.01 °C", "0x8000 = not measured"),
            ("9–10", "2", "soil moisture", "u16 × 0.01 % VWC", "0xFFFF = not measured"),
            ("11–12", "2", "air temp", "i16 × 0.01 °C", "0x8000 = not measured"),
            ("13", "1", "air humidity", "u8 × 0.5 %", "0xFF = not measured"),
            ("14", "1", "battery", "u8 × 20 mV", ""), ("15–18", "4", "unix time", "u32", "same place as v82"),
            ("19–22", "4", "HMAC-SHA256", "first 4 bytes over bytes 0–18", "demo key is public"),
        ], columns=["Bytes", "Size", "Field", "Encoding", "Note"])
        st.dataframe(layout, hide_index=True, width="stretch", height=(len(layout) + 1) * 35 + 3)
        st.caption("Decoder for Verhaert Connect / AllThingsTalk: `hardware/loadtag_kineis/abcl_decoder_v83.json` (ABCL, syntax from docs.allthingstalk.com; "
                   "its offsets are checked against the Python decoder with a golden vector, but it is **not loaded into the platform yet**). "
                   "No firmware was changed. Python: `sensornet.py` (`python sensornet.py` runs the self-test).")

    key = sensornet.NODE_KEYS[1]
    st.markdown("**Try it: one reading, encoded and decoded**")
    kind = st.radio("Node type", ["Node with soil probes (roadmap) — SAMPLE values", "Today's kit (air + humidity only) — SAMPLE values", "Paste a v83 hex payload"],
                    key="sn_kind")
    if kind.startswith("Paste"):
        hx = st.text_input("23-byte hex (46 hex chars)", value=sensornet.GOLDEN, key="sn_hex")
        try:
            rd = sensornet.decode(hx, key)
            payload_hex = rd["hex"]
        except Exception as e:
            st.error(f"Cannot decode: {e}")
            return
        origin = "pasted payload"
    else:
        vals = sensornet.SAMPLE_FULL if kind.startswith("Node with") else sensornet.SAMPLE_KIT
        c = st.columns(5)
        v = {}
        v["soil10"] = c[0].number_input("Soil 10 cm °C", value=vals["soil10"] if vals["soil10"] is not None else 0.0, step=0.1, disabled=vals["soil10"] is None, key=f"sn_s10_{kind[:6]}")
        v["soil20"] = c[1].number_input("Soil 20 cm °C", value=vals["soil20"] if vals["soil20"] is not None else 0.0, step=0.1, disabled=vals["soil20"] is None, key=f"sn_s20_{kind[:6]}")
        v["moisture_pct"] = c[2].number_input("Moisture % VWC", value=vals["moisture_pct"] if vals["moisture_pct"] is not None else 0.0, step=1.0, disabled=vals["moisture_pct"] is None, key=f"sn_m_{kind[:6]}")
        v["air"] = c[3].number_input("Air °C", value=vals["air"], step=0.1, key=f"sn_a_{kind[:6]}")
        v["humidity"] = c[4].number_input("Humidity %", value=vals["humidity"], step=1.0, key=f"sn_h_{kind[:6]}")
        for k in ("soil10", "soil20", "moisture_pct"):
            if vals[k] is None:
                v[k] = None
        p = sensornet.encode(1, 1, int(time.time()), key, battery_v=vals["battery_v"], **v)
        rd = sensornet.decode(p, key)
        payload_hex = rd["hex"]
        origin = "SAMPLE (not a measurement)"
    st.code(f"{payload_hex}   ({len(payload_hex) // 2} bytes)", language="text")
    st.write(f"Decoded ({origin}): node {rd['node']}, seq {rd['seq']}, time {rd['time'][:19]} UTC, signature "
             + ("✅ valid" if rd["sig_valid"] else "❌ INVALID"))
    show = pd.DataFrame([{
        "Soil 10 cm °C": rd["soil10_c"], "Soil 20 cm °C": rd["soil20_c"], "Soil moisture %": rd["moisture_pct"],
        "Air °C": rd["air_c"], "Humidity %": rd["humidity"], "Battery V": rd["battery_v"]}]).fillna("not measured")
    st.dataframe(show, hide_index=True, width="stretch")

    st.markdown("**How it feeds the Harvest window rules**")
    st.markdown(
        "- Soil temperature (10 cm) **replaces today's modelled 0–7 cm soil temperature** in the frozen / thaw rules. Depth differs (10 vs 0–7 cm), so it is the closest proxy, slightly damped.\n"
        "- Soil moisture (VWC) **replaces today's modelled moisture** in the wet / dry rules. VWC from a probe and the model's 0–7 cm value are not calibrated against each other, so the thresholds stay assumptions.\n"
        "- Air temperature cross-checks the weather model (3 °C tolerance). Only today is corrected, the forecast days still come from the model.")
    if not rd["sig_valid"]:
        st.error("Signature invalid: this reading cannot be sent to the Harvest window.")
        return
    usable = rd["soil10_c"] is not None or rd["moisture_pct"] is not None
    if st.button("Send this reading to the Harvest window", disabled=not usable, key="sn_apply"):
        sensor = sensornet.to_harvest_sensor(rd)
        sensor["note"] = "Payload decoded and signature checked; values are " + ("SAMPLE, not measured." if origin.startswith("SAMPLE") else "from the pasted payload.")
        st.session_state["gn_sensor"] = sensor
        st.session_state["gn_sent"] = True
        st.rerun()   # the Harvest window tab is drawn before this one, so rerun to let it see the reading
    if st.session_state.get("gn_sent"):
        st.success("Sent. Open the 🌲 Harvest window tab → Ground sensor → 'Ground node reading (v83)'.")
    if not usable:
        st.caption("This node has no soil probes, so there is nothing to override (air temperature only cross-checks the model).")
