"""LoadProof dashboard. "Banks audit money. We audit wood."

  streamlit run app.py                      -> dashboard
  http://<host>:8501/?waybill=W-0026        -> phone page for one waybill (QR target)
"""
import os
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

import ledger
from make_waybills_pdf import lan_ip

ROOT = Path(__file__).parent
COLORS = {"RED": "#d62828", "YELLOW": "#f2b705", "GREEN": "#2a9d4b"}
RGB = {"RED": [214, 40, 40, 150], "YELLOW": [242, 183, 5, 150], "GREEN": [42, 157, 75, 150]}

waybill = st.query_params.get("waybill")
st.set_page_config(page_title="LoadProof", page_icon="🌲", layout="centered" if waybill else "wide")

# Phone page: no Streamlit chrome, tight margins, so the verdict fills the first screen.
PHONE_CSS = """<style>
header, footer, [data-testid="stToolbar"], [data-testid="stDecoration"] {display: none !important;}
.block-container {padding-top: 0.8rem !important; padding-left: 0.8rem !important; padding-right: 0.8rem !important;}
</style>"""


@st.cache_data
def _judge(_stamp):
    return ledger.judge_all()


def get_data():
    """Cached verdicts; recomputed whenever a data/ or cache/ file changes."""
    files = list((ROOT / "data").glob("*")) + list((ROOT / "cache").glob("*.json"))
    plots, wb, results = _judge(tuple(sorted((f.name, f.stat().st_mtime) for f in files)))
    return plots, wb, _fail_closed(plots, wb, results)


def _fail_closed(plots, wb, results):
    """Ledger integrity overrides the verdict: a broken anchor is RED, a missing anchor is never GREEN."""
    import copy
    import wallet
    results = copy.deepcopy(results)
    anchor = wallet.load_anchor()
    for p in plots:
        r = results[p["id"]]
        ok, _, msg = wallet.verify_anchor(p["id"], wallet.build_wallet(p, wb), anchor)
        r["anchor_ok"], r["anchor_msg"] = ok, msg
        if ok is False:
            r["verdict"] = "RED"
            r["reasons"] = [f"⛔ Ledger tampered: {msg} (data/ledger_anchor.json)"] + list(r["reasons"])
        elif ok is None and r["verdict"] == "GREEN":
            r["verdict"] = "YELLOW"
            r["reasons"] = ["Ledger not anchored yet: integrity unverified"] + list(r["reasons"])
    return results


def is_synthetic(plot):
    return bool(plot.get("synthetic", True))


def source_badge(plot):
    if is_synthetic(plot):
        return "<span style='background:#666;color:#fff;padding:2px 8px;border-radius:6px'>SYNTHETIC DEMO DATA</span>"
    return ("<span style='background:#1d4e89;color:#fff;padding:2px 8px;border-radius:6px'>REAL SENTINEL-2</span>"
            " <span style='background:#666;color:#fff;padding:2px 8px;border-radius:6px'>+ SYNTHETIC WAYBILLS</span>")


def verdict_banner(verdict, title, big=True):
    size = "64px" if big else "32px"
    st.markdown(
        f"<div style='background:{COLORS[verdict]};color:white;border-radius:14px;padding:18px;"
        f"text-align:center'><div style='font-size:{size};font-weight:800;line-height:1'>{verdict}</div>"
        f"<div style='font-size:18px;margin-top:6px'>{title}</div></div>",
        unsafe_allow_html=True)


def capacity_bar(r):
    """Claimed volume against the capacity RANGE (min-max), with the warning zone shaded."""
    cmin, cmax, claimed = r["cap_min_m3"], r["cap_max_m3"], r["claimed_m3"]
    warn = r["cut_ha"] * ledger.YIELD_WARN
    scale = max(claimed, cmax, 1) * 1.15
    pct = lambda v: 100 * v / scale
    claim_color = COLORS[r["verdict"]]
    st.markdown(
        f"""
<div style='font-size:15px;margin:8px 0 4px'>Claimed <b>{claimed:,.0f} m³</b> vs possible
<b>{cmin:,.0f}–{cmax:,.0f} m³</b> ({r['cut_ha']:.2f} ha × {ledger.YIELD_MIN}–{ledger.YIELD_MAX} m³/ha)</div>
<div style='position:relative;height:34px;background:#eee;border-radius:8px;overflow:hidden'>
  <div style='position:absolute;left:{pct(cmin)}%;width:{pct(warn) - pct(cmin)}%;height:100%;background:#b7e4c7'></div>
  <div style='position:absolute;left:{pct(warn)}%;width:{pct(cmax) - pct(warn)}%;height:100%;background:#ffe8a3'></div>
  <div style='position:absolute;left:0;top:11px;width:{pct(claimed)}%;height:12px;background:{claim_color};border-radius:6px'></div>
  <div style='position:absolute;left:{pct(cmax)}%;top:0;width:3px;height:100%;background:#333'></div>
</div>
<div style='font-size:12px;color:#666'>green = plausible range · yellow = near the top · black line = maximum · bar = claimed</div>
""", unsafe_allow_html=True)


def satellite_lines(plot):
    sat = plot["satellite"]
    st.markdown(f"**Satellite ledger** — {sat['source']}")
    if sat.get("cut_detected"):
        st.markdown(f"Cut detected: **{sat['cut_ha']:.2f} ha**. Seen intact **{sat['last_intact_date']}**, "
                    f"seen cut **{sat['cut_date']}**")
        if not is_synthetic(plot):
            st.caption(f"{sat['n_clear_scenes']} cloud-free Sentinel-2 scenes, "
                       f"{sat['date_range'][0]} to {sat['date_range'][1]}. Plot polygon {sat['polygon_area_ha']} ha.")
    else:
        st.markdown("**No cutting detected** on this plot.")
    radar = plot.get("radar")
    if radar and radar.get("confirmed"):
        st.markdown(f"**Radar check** (Sentinel-1, sees through clouds): canopy loss between "
                    f"**{radar['last_radar_before']}** and **{radar['first_radar_after']}** "
                    f"(VH −{radar['vh_drop_db']} dB vs surrounding forest)")
        chart = ROOT / "cache" / f"{plot['id']}_s1.png"
        if chart.exists():
            st.image(str(chart), width="stretch")


def before_after(plot):
    img = ROOT / "cache" / f"{plot['id']}_before_after.png"
    if img.exists():
        st.image(str(img), caption="Sentinel-2 before / after (Copernicus)", width="stretch")


def wallet_card(plot, wb, waybill_id=None):
    """Bank-style summary of the plot's wood wallet; highlights one waybill when given."""
    import wallet
    entries = wallet.build_wallet(plot, wb)
    dep = entries[0]["m3"]
    withdrawn = sum(e["m3"] for e in entries[1:])
    bal = entries[-1]["balance"]
    bal_col = COLORS["RED"] if bal < 0 else COLORS["GREEN"]
    anchored, _, anchor_msg = wallet.verify_anchor(plot["id"], entries)
    intact = wallet.verify(entries) is None and anchored is not False
    st.markdown(
        f"""<div style='border:2px solid #ddd;border-radius:14px;padding:14px;margin:10px 0'>
<div style='font-size:15px;font-weight:700'>💳 Wood wallet: plot {plot['id']}</div>
<div style='display:flex;justify-content:space-between;gap:8px;margin-top:8px;flex-wrap:wrap'>
 <div><div style='font-size:12px;color:#777'>Deposited by satellite</div><div style='font-size:22px;font-weight:700'>{dep:,.0f} m³</div></div>
 <div><div style='font-size:12px;color:#777'>Withdrawn by waybills</div><div style='font-size:22px;font-weight:700'>{withdrawn:,.0f} m³</div></div>
 <div><div style='font-size:12px;color:#777'>Balance</div><div style='font-size:22px;font-weight:800;color:{bal_col}'>{bal:,.0f} m³</div></div>
</div>
<div style='font-size:12px;color:#777;margin-top:6px'>{'🔗 Ledger chain intact' if intact else '⛔ Ledger chain BROKEN'} ({anchor_msg}) ·
head {entries[-1]['hash'][:12]}… · deposit = {entries[0]['basis']}</div></div>""",
        unsafe_allow_html=True)
    if not intact:
        st.error(f"⛔ LEDGER CHAIN BROKEN for plot {plot['id']}: {anchor_msg}. Do not accept this paperwork.")
    elif anchored is None:
        st.warning(f"Ledger for plot {plot['id']} is not anchored: integrity unverified.")
    if waybill_id:
        idx = next((i for i, e in enumerate(entries) if e.get("waybill") == waybill_id), None)
        if idx:
            e = entries[idx]
            col = COLORS.get(e["status"], COLORS["GREEN"]) if e["status"] != "OK" else COLORS["GREEN"]
            st.markdown(
                f"<div style='font-size:17px;border-left:6px solid {col};padding:6px 10px'>"
                f"This load is withdrawal #{idx}: −{e['m3']} m³ → balance after <b>{e['balance']:,.0f} m³</b>"
                f"{'<br><b>' + e['note'] + '</b>' if e['note'] else ''}"
                f"<div style='font-size:11px;color:#777'>entry hash {e['hash'][:16]}…</div></div>",
                unsafe_allow_html=True)
    return entries


def wallet_statement(plot, wb):
    import wallet
    st.subheader("💳 Wood wallet statement")
    st.caption("The satellite deposits the most wood this plot can ever yield. Every waybill withdraws from it. "
               "Entries are hash-chained: editing any old line breaks every line after it.")
    entries = wallet_card(plot, wb)
    bal = pd.DataFrame({"entry": range(len(entries)), "balance m³": [e["balance"] for e in entries],
                        "zero": 0.0}).set_index("entry")
    st.line_chart(bal, color=["#1d4e89", "#d62828"], height=220)

    anchored, broken_at, anchor_msg = wallet.verify_anchor(plot["id"], entries)
    if anchored is False:
        st.error(f"⛔ Ledger check FAILED against the anchored copy (data/ledger_anchor.json): {anchor_msg}. "
                 "The paperwork was changed after it was anchored.")
    forged = st.toggle("🧪 Simulate a forgery: quietly lower one old waybill by 10 m³", key=f"forge_{plot['id']}")
    if forged and len(entries) > 3:
        entries = [dict(e) for e in entries]
        k = min(5, len(entries) - 1)
        entries[k]["m3"] = round(entries[k]["m3"] - 10, 1)
        broken = wallet.verify(entries)
        st.error(f"Chain check failed at entry #{broken} ({entries[broken].get('waybill', 'deposit')}): its hash no "
                 f"longer matches its content, so every later entry is invalid too. A changed document is detected.")
    elif len(entries) > 1 and anchored is not False:
        st.success("Chain check passed: every entry matches its hash and the previous one"
                   + (", and the ledger matches the anchored copy." if anchored else "."))
    try:
        import eudr_export
        name, blob = eudr_export.bundle_for(plot, wb, entries=entries)  # forged view -> forged (ok:false) bundle
        st.download_button("⬇️ Demo bundle in EUDR shape (GeoJSON + SHA-256 chain)", blob, file_name=name,
                           mime="application/zip", key=f"eudr_{plot['id']}")
        st.caption("DEMO bundle shaped after EUDR (Reg. (EU) 2023/1115 Art. 9: geolocation polygon, production dates, "
                   "volumes) + the hash chain and anchor check. NOT an official due-diligence statement or TRACES filing.")
    except Exception as e:  # never break the wallet demo
        st.caption(f"EUDR export unavailable: {type(e).__name__}: {e}")

    table = pd.DataFrame([{"#": i, "date": e["date"], "entry": e.get("waybill", "DEPOSIT (satellite)"),
                           "m³": e["m3"] if i == 0 else -e["m3"], "balance": e["balance"],
                           "status": e["status"] if e["status"] != "OK" else "", "why": e["note"],
                           "hash": e["hash"][:10] + "…"} for i, e in enumerate(entries)])
    st.dataframe(table.style.format({"m³": "{:+,.1f}", "balance": "{:,.1f}"}).map(
        lambda v: f"background-color:{COLORS[v]};color:white" if v in COLORS else "", subset=["status"]),
        hide_index=True, width="stretch", height=280)


# ---------------------------------------------------------------- phone page
def phone_page(waybill_id):
    plots, wb, results = get_data()
    row = wb[wb["waybill_id"] == waybill_id]
    if row.empty:
        st.error(f"Waybill {waybill_id} not found.")
        return
    row = row.iloc[0]
    plot = next(p for p in plots if p["id"] == row["plot_id"])
    r = results[plot["id"]]
    flags = r["waybill_flags"].get(waybill_id, [])

    st.markdown(f"### Waybill {waybill_id}")
    verdict_banner(r["verdict"], f"Origin plot {plot['name']}")
    st.markdown(source_badge(plot) + ("&nbsp;" + "<span style='background:#666;color:#fff;padding:2px 8px;"
                "border-radius:6px'>SYNTHETIC WAYBILL</span>" if row.get("synthetic", True) else ""),
                unsafe_allow_html=True)
    for reason in r["reasons"]:
        st.markdown(f"<div style='font-size:20px;margin-top:10px'>• {reason}</div>", unsafe_allow_html=True)
    if flags:
        st.markdown(f"<div style='font-size:18px;margin-top:10px'><b>This load:</b> {', '.join(flags)}</div>",
                    unsafe_allow_html=True)
    wallet_card(plot, wb, waybill_id)
    capacity_bar(r)
    satellite_lines(plot)
    before_after(plot)
    st.markdown(
        f"Load: {row['volume_m3']} m³ {row['species']}, {row['date']}, truck {row['truck']}, to {row['buyer']}")


# ---------------------------------------------------------------- dashboard
def phone_url(waybill_id):
    """URL the QR codes point to. Override with env LOADPROOF_URL (e.g. the final demo URL)."""
    base = os.environ.get("LOADPROOF_URL") or f"http://{lan_ip()}:{st.get_option('server.port')}"
    return f"{base.rstrip('/')}/?waybill={waybill_id}"


def qr_image(url):
    import io
    import qrcode
    buf = io.BytesIO()
    qrcode.make(url, box_size=8, border=2).save(buf, format="PNG")
    return buf.getvalue()


def plot_map(plots, results, focus):
    features = [{"name": p["name"], "verdict": results[p["id"]]["verdict"],
                 "polygon": p["geometry"]["coordinates"][0], "color": RGB[results[p["id"]]["verdict"]]}
                for p in plots]
    ring = focus["geometry"]["coordinates"][0]
    lon = sum(c[0] for c in ring) / len(ring)
    lat = sum(c[1] for c in ring) / len(ring)
    st.pydeck_chart(pdk.Deck(
        map_style="light",  # Carto basemap when online; polygons still draw offline
        initial_view_state=pdk.ViewState(longitude=lon, latitude=lat, zoom=14.5),
        layers=[pdk.Layer("PolygonLayer", features, get_polygon="polygon", get_fill_color="color",
                          get_line_color=[0, 0, 0], line_width_min_pixels=2, pickable=True)],
        tooltip={"text": "{name}: {verdict}"}), height=320)
    if is_synthetic(focus):
        st.caption("Synthetic plot: outline and position are illustrative only.")


def country_tab():
    import trade
    try:
        fao, eu = trade.load()
    except FileNotFoundError:
        st.info("No trade data cached yet. Run once while online: `python trade.py --refresh`")
        return
    st.markdown("**Can the claimed origin country have produced this wood?** Same capacity logic as the plots, "
                "one level up. Sources: FAOSTAT Forestry (production, trade in m³) and Eurostat Comext "
                "(EU imports in tonnes). Both are free, official, real data.")
    iso = st.selectbox("Claimed origin country", [c for c in trade.COUNTRIES if c not in trade.SANCTIONED],
                       format_func=lambda c: trade.COUNTRIES[c][0])
    chk = trade.country_check(iso, fao)
    last = chk.iloc[-1]
    verdict_banner(last["verdict"], f"{trade.COUNTRIES[iso][0]}, {last['year']} (latest FAOSTAT year)", big=False)
    for reason in last["reasons"]:
        st.markdown(f"<div style='font-size:19px;margin-top:8px'>• {reason}</div>", unsafe_allow_html=True)

    st.markdown("**EU plywood imports (tonnes): sanctioned origins vs the claimed one**")
    imp = trade.eu_imports("plywood", eu)
    cols = [c for c in ["RU", "BY", iso] if c in imp.columns]
    chart = imp[cols].rename(columns={c: trade.COUNTRIES[c][0] for c in cols})
    chart.index = chart.index.astype(str)
    st.line_chart(chart)
    st.caption("EU import ban on Russian and Belarusian wood products: from July 2022.")

    show = chk[["year", "verdict", "log_supply_m3", "logs_needed_min_m3", "logs_needed_max_m3",
                "plywood_production_m3", "plywood_exports_m3", "plywood_imports_m3"]].copy()
    show.columns = ["Year", "Verdict", "Log supply m³", "Logs needed min", "Logs needed max",
                    "Plywood made m³", "Plywood exported m³", "Plywood imported m³"]
    st.dataframe(show.style.format({c: "{:,.0f}" for c in show.columns[2:]}).map(
        lambda v: f"background-color:{COLORS[v]};color:white" if v in COLORS else "", subset=["Verdict"]),
        hide_index=True, width="stretch")
    st.caption(f"Yield ranges: plywood {trade.PRODUCTS['plywood'][2][0]}–{trade.PRODUCTS['plywood'][2][1]}, "
               f"sawnwood {trade.PRODUCTS['sawnwood'][2][0]}–{trade.PRODUCTS['sawnwood'][2][1]} m³ per m³ of logs. "
               "Country statistics can contain estimates (FAOSTAT flags); treat a RED here as a lead to "
               "investigate, not as proof.")


def flows_tab():
    if not (ROOT / "static" / "flows_data.json").exists():
        st.info("No flow data cached yet. Run once while online: `python flows.py --refresh`")
        return
    st.markdown("How wood moves between European countries, month by month. Volumes and €/t are official "
                "Eurostat Comext trade statistics. Paths are modelled road or sea routes between one hub per country. "
                "[Open full screen](/app/static/flows.html)")
    v = int(max((ROOT / "static" / f).stat().st_mtime for f in ("flows.html", "flows_data.json")))
    st.iframe(f"/app/static/flows.html?v={v}", height=760)


def dashboard():
    plots, wb, results = get_data()
    names = {p["name"]: p for p in plots}
    demo = next((p for p in plots if not is_synthetic(p) and results[p["id"]]["verdict"] == "RED"), plots[0])

    if "plot" not in st.session_state:
        st.session_state.plot = demo["name"] if st.query_params.get("demo") else list(names)[0]

    top_l, top_r = st.columns([3, 1])
    top_l.title("🌲 LoadProof")
    top_l.caption("Banks audit money. We audit wood. Satellite ledger (Copernicus Sentinel-2 + Sentinel-1) "
                  "vs paperwork ledger (waybills).")
    top_r.write("")
    if top_r.button(f"▶ Demo: {demo['id']} laundering", type="primary", width="stretch"):
        st.session_state.plot = demo["name"]

    tab_plots, tab_real, tab_clear, tab_country, tab_flows, tab_kineis, tab_harvest, tab_beetle, tab_sensors = st.tabs(
        ["💳 Wood Wallet (satellite plots)", "✅ Verified real cases (Peru)", "🏦 Clearinghouse (all plots)",
         "🌍 Country origin (trade data)",
         "🚛 Timber flows (Europe)", "📡 Kinéis load events", "🌲 Harvest window · Module 2 (Beta)",
         "🪲 Beetle watch · Module 2 (Beta)", "📡 Sensor network · Module 2 (Beta)"])
    with tab_plots:
        plots_tab(plots, wb, results, names)
    with tab_real:
        import real_cases
        real_cases.render()
    with tab_clear:
        try:
            import clearinghouse_tab
            clearinghouse_tab.render()
        except Exception as e:  # keep the other tabs alive for the demo
            st.error(f"Clearinghouse unavailable: {type(e).__name__}: {e}")
    with tab_country:
        country_tab()
    with tab_flows:
        flows_tab()
    with tab_kineis:
        import kineis_tab
        kineis_tab.render()
    for tab, mod, label in ((tab_harvest, "harvest_tab", "Harvest window"), (tab_beetle, "beetle_tab", "Beetle watch"),
                            (tab_sensors, "sensornet_tab", "Sensor network")):
        with tab:
            st.info("🧪 Module 2 (Beta): Forest OS, the same plots and satellite pipeline used before the cut. "
                    "Thresholds are labelled assumptions unless sourced.")
            try:  # keep the other tabs alive for the demo
                __import__(mod).render()
            except Exception as e:
                st.error(f"{label} unavailable: {type(e).__name__}: {e}")


def plots_tab(plots, wb, results, names):
    table = pd.DataFrame([{
        "Plot": p["name"],
        "Data": "all synthetic" if is_synthetic(p) else "REAL Sentinel-2 · synthetic waybills",
        "Verdict": results[p["id"]]["verdict"],
        "Cut ha": f"{results[p['id']]['cut_ha']:.2f}",
        "Claimed m³": round(results[p["id"]]["claimed_m3"]),
        "Capacity m³": f"{results[p['id']]['cap_min_m3']:,.0f}–{results[p['id']]['cap_max_m3']:,.0f}",
        "Waybills": results[p["id"]]["n_waybills"],
    } for p in plots])
    st.dataframe(table.style.map(lambda v: f"background-color:{COLORS[v]};color:white"
                                 if v in COLORS else "", subset=["Verdict"]),
                 hide_index=True, width="stretch")

    plot = names[st.selectbox("Plot", list(names), key="plot")]
    r = results[plot["id"]]
    left, right = st.columns([3, 2])
    with left:
        st.markdown(source_badge(plot), unsafe_allow_html=True)
        verdict_banner(r["verdict"], plot["name"], big=False)
        for reason in r["reasons"]:
            st.markdown(f"<div style='font-size:19px;margin-top:8px'>• {reason}</div>", unsafe_allow_html=True)
        capacity_bar(r)
        satellite_lines(plot)
    with right:
        plot_map(plots, results, plot)
        pw = wb[wb["plot_id"] == plot["id"]].sort_values("date")
        if len(pw):
            flagged = [w for w in pw["waybill_id"] if r["waybill_flags"].get(w)]
            wid = (flagged or list(pw["waybill_id"]))[0]
            url = phone_url(wid)
            st.image(qr_image(url), width=180)
            st.caption(f"Scan to check waybill {wid} on your phone · {url}")
    before_after(plot)
    wallet_statement(plot, wb)

    st.subheader("Paperwork ledger")
    if not is_synthetic(plot):
        st.warning("The satellite data for this plot is real. The waybills are SYNTHETIC: a fictional "
                   "laundering scenario made for this demo, not real documents or companies.")
    pw = wb[wb["plot_id"] == plot["id"]].sort_values("date").copy()
    pw["flags"] = pw["waybill_id"].map(lambda w: ", ".join(r["waybill_flags"].get(w, [])))
    st.dataframe(pw, hide_index=True, width="stretch")


if waybill:
    st.markdown(PHONE_CSS, unsafe_allow_html=True)
    phone_page(waybill)
elif (st.query_params.get("pitch") or st.query_params.get("demo")) and st.query_params.get("full") is None:
    import pitch_mode  # ?pitch=1 or ?demo=1 -> keynote screens; ?demo=1&full=1 -> full dashboard
    pitch_mode.render(phone_url)
else:
    dashboard()
