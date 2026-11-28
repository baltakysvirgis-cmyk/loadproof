"""LoadProof dashboard. "Banks audit money. We audit wood."

  streamlit run app.py                      -> dashboard
  http://<host>:8501/?waybill=W-0026        -> phone page for one waybill (QR target)
"""
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

import ledger

ROOT = Path(__file__).parent
COLORS = {"RED": "#d62828", "YELLOW": "#f2b705", "GREEN": "#2a9d4b"}
RGB = {"RED": [214, 40, 40, 150], "YELLOW": [242, 183, 5, 150], "GREEN": [42, 157, 75, 150]}

st.set_page_config(page_title="LoadProof", page_icon="🌲", layout="centered")


@st.cache_data
def _judge(_stamp):
    return ledger.judge_all()


def get_data():
    """Cached verdicts; recomputed whenever a data/ or cache/ file changes."""
    files = list((ROOT / "data").glob("*")) + list((ROOT / "cache").glob("*.json"))
    return _judge(tuple(sorted((f.name, f.stat().st_mtime) for f in files)))


def is_synthetic(plot):
    return bool(plot.get("synthetic", True))


def source_badge(plot):
    if is_synthetic(plot):
        return "<span style='background:#666;color:#fff;padding:2px 8px;border-radius:6px'>SYNTHETIC DEMO DATA</span>"
    return "<span style='background:#1d4e89;color:#fff;padding:2px 8px;border-radius:6px'>REAL SENTINEL-2 DATA</span>"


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
            st.image(str(chart), use_container_width=True)


def before_after(plot):
    img = ROOT / "cache" / f"{plot['id']}_before_after.png"
    if img.exists():
        st.image(str(img), caption="Sentinel-2 before / after (Copernicus)", use_container_width=True)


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
    capacity_bar(r)
    satellite_lines(plot)
    before_after(plot)
    st.markdown(
        f"Load: {row['volume_m3']} m³ {row['species']}, {row['date']}, truck {row['truck']}, to {row['buyer']}")


# ---------------------------------------------------------------- dashboard
def dashboard():
    plots, wb, results = get_data()
    st.title("🌲 LoadProof")
    st.caption("Banks audit money. We audit wood. Satellite ledger (Copernicus Sentinel-2) vs paperwork ledger (waybills).")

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
                 hide_index=True, use_container_width=True)

    features = [{"name": p["name"], "verdict": results[p["id"]]["verdict"],
                 "polygon": p["geometry"]["coordinates"][0], "color": RGB[results[p["id"]]["verdict"]]}
                for p in plots]
    lons = [c[0] for f in features for c in f["polygon"]]
    lats = [c[1] for f in features for c in f["polygon"]]
    st.pydeck_chart(pdk.Deck(
        map_style="light",  # Carto basemap when online; polygons still draw offline
        initial_view_state=pdk.ViewState(longitude=sum(lons) / len(lons), latitude=sum(lats) / len(lats), zoom=9),
        layers=[pdk.Layer("PolygonLayer", features, get_polygon="polygon", get_fill_color="color",
                          get_line_color=[0, 0, 0], line_width_min_pixels=2, pickable=True)],
        tooltip={"text": "{name}: {verdict}"}))
    st.caption("Synthetic plot outlines are illustrative positions only.")

    names = {p["name"]: p for p in plots}
    plot = names[st.selectbox("Plot", list(names))]
    r = results[plot["id"]]
    st.markdown(source_badge(plot), unsafe_allow_html=True)
    verdict_banner(r["verdict"], plot["name"], big=False)
    for reason in r["reasons"]:
        st.markdown(f"- {reason}")
    capacity_bar(r)
    satellite_lines(plot)
    before_after(plot)

    st.subheader("Paperwork ledger")
    if not is_synthetic(plot):
        st.warning("The satellite data for this plot is real. The waybills are SYNTHETIC: a fictional "
                   "laundering scenario made for this demo, not real documents or companies.")
    pw = wb[wb["plot_id"] == plot["id"]].sort_values("date").copy()
    pw["flags"] = pw["waybill_id"].map(lambda w: ", ".join(r["waybill_flags"].get(w, [])))
    st.dataframe(pw, hide_index=True, use_container_width=True)


waybill = st.query_params.get("waybill")
if waybill:
    phone_page(waybill)
else:
    dashboard()
