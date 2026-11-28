"""Verified real cases tab. All figures are loaded from data/real_cases/demo_data.json."""
from pathlib import Path

import pandas as pd
import pydeck as pdk
import streamlit as st

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "real_cases"
COLORS = {"RED": "#d62828", "YELLOW": "#f2b705", "GREEN": "#2a9d4b"}
RGB = {"RED": [214, 40, 40, 150], "YELLOW": [242, 183, 5, 150], "GREEN": [42, 157, 75, 150]}

# Map each case to the banner colour and a short verdict line (the long text stays in the JSON).
CARD = {
    "peru-vq-arco-iris": {"color": "RED", "short": "Papers say harvested — satellite shows no logging"},
    "peru-atahualpa": {"color": "RED", "short": "Papers say harvested — satellite shows no logging"},
    "peru-control-logged": {"color": "GREEN", "short": "Papers say harvested — satellite confirms logging"},
}


def load():
    import json
    return json.loads((DATA / "demo_data.json").read_text(encoding="utf-8"))


def load_plots():
    import json
    return json.loads((DATA / "plots.geojson").read_text(encoding="utf-8"))


def _link(label, url):
    return f"[{label}]({url})"


def _banner(color, title, subtitle):
    st.markdown(
        f"<div style='background:{COLORS[color]};color:white;border-radius:14px;padding:18px;"
        f"text-align:center'><div style='font-size:32px;font-weight:800;line-height:1'>{color}</div>"
        f"<div style='font-size:18px;margin-top:6px'>{title}</div>"
        f"<div style='font-size:15px;margin-top:4px;opacity:.95'>{subtitle}</div></div>",
        unsafe_allow_html=True,
    )


def _src(url, text="Source"):
    st.caption(f"{text}: {url}")


def _centroid(geom):
    ring = geom["coordinates"][0] if geom["type"] == "Polygon" else geom["coordinates"][0][0]
    return sum(c[0] for c in ring) / len(ring), sum(c[1] for c in ring) / len(ring)


def overview_and_focus(plots, cases, focus_id):
    """Country-scale dots for all three plots, plus a zoomed polygon map of the focus plot."""
    color_of = {cid: CARD[cid]["color"] for cid in CARD}
    dots, polygons = [], []
    for f in plots["features"]:
        cid = f["properties"]["case_id"]
        lon, lat = _centroid(f["geometry"])
        name = next(c for c in cases if c["id"] == cid)
        title = name.get("permit", {}).get("title") or name["id"]
        dots.append({"lon": lon, "lat": lat, "name": title, "verdict": color_of[cid],
                     "color": RGB[color_of[cid]]})
        if cid == focus_id:
            polygons.append({"polygon": f["geometry"]["coordinates"][0], "name": title,
                             "verdict": color_of[cid], "color": RGB[color_of[cid]]})
            flon, flat = lon, lat
    left, right = st.columns([1, 2])
    with left:
        st.caption("The three official Peru polygons (dots). Click a card below for the close-up.")
        st.pydeck_chart(pdk.Deck(
            map_style="light",
            initial_view_state=pdk.ViewState(longitude=-73.5, latitude=-6.5, zoom=5.2),
            layers=[pdk.Layer("ScatterplotLayer", dots, get_position="[lon, lat]",
                              get_fill_color="color", get_radius=40000, pickable=True)],
            tooltip={"text": "{name}: {verdict}"}), height=280)
    with right:
        st.caption("Selected plot, as filed (OSINFOR).")
        st.pydeck_chart(pdk.Deck(
            map_style="light",
            initial_view_state=pdk.ViewState(longitude=flon, latitude=flat, zoom=11.5),
            layers=[pdk.Layer("PolygonLayer", polygons, get_polygon="polygon",
                              get_fill_color="color", get_line_color=[0, 0, 0],
                              line_width_min_pixels=2, pickable=True)],
            tooltip={"text": "{name}: {verdict}"}), height=280)


def _volume_table(moved: dict):
    rows = [{"Species": k, "Moved without authorisation, m³": v}
            for k, v in moved.items() if k != "total"]
    if "total" in moved:
        rows.append({"Species": "Total", "Moved without authorisation, m³": moved["total"]})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)


def _scene(label, scene):
    sensor = "Landsat 8" if scene["src"] == "pc-ls" else "Sentinel-2"
    cloud = scene.get("cloud")
    cloud_s = f", {cloud:.2f}% cloud" if isinstance(cloud, (int, float)) else ""
    return (f"{label}: {sensor} {scene['date']} (`{scene['id']}`{cloud_s}) — "
            + _link("STAC item", scene["stac_item"]))


def satellite_block(sat, reading, mixed_note=None, landsat_pair=None):
    st.markdown("**Satellite evidence**")
    st.markdown(_scene("Before", sat["before"]))
    st.markdown(_scene("After", sat["after"]))
    inside = sat["pct_pixels_canopy_loss_inside"]
    ring = sat["pct_pixels_canopy_loss_ring_1km"]
    st.markdown(
        f"Canopy-loss pixels (NBR drop > 0.10): **{inside:.1f}% inside** the plot vs "
        f"**{ring:.1f}%** in the 100–1,000 m ring around it "
        f"({sat['polygon_area_ha']:.1f} ha, {sat['pixel_m']:.0f} m pixels, "
        f"{sat.get('clear_fraction_inside', 1)*100:.0f}% cloud-free inside)."
    )
    extras = []
    if "pct_pixels_ndvi_drop_inside" in sat and "pct_pixels_ndvi_drop_ring_1km" in sat:
        extras.append(
            f"NDVI-loss pixels: {sat['pct_pixels_ndvi_drop_inside']:.1f}% inside vs "
            f"{sat['pct_pixels_ndvi_drop_ring_1km']:.1f}% in the ring."
        )
    if "median_dNBR_inside" in sat:
        ring_n = sat.get("median_dNBR_ring")
        extras.append(
            f"Median dNBR: {sat['median_dNBR_inside']:+.3f} inside"
            + (f" vs {ring_n:+.3f} in the ring" if ring_n is not None else "") + "."
        )
    if "median_dNDVI_inside" in sat:
        ring_n = sat.get("median_dNDVI_ring")
        extras.append(
            f"Median dNDVI: {sat['median_dNDVI_inside']:+.3f} inside"
            + (f" vs {ring_n:+.3f} in the ring" if ring_n is not None else "") + "."
        )
    if extras:
        st.markdown(" ".join(extras))
    st.markdown(reading)
    if mixed_note:
        st.info(mixed_note)
    if landsat_pair:
        st.markdown(
            f"Same-sensor check (Landsat 8 {landsat_pair['before']['date']} → "
            f"{landsat_pair['after']['date']}, {landsat_pair['pixel_m']:.0f} m): "
            f"{landsat_pair['pct_pixels_canopy_loss_inside']:.1f}% inside vs "
            f"{landsat_pair['pct_pixels_canopy_loss_ring_1km']:.1f}% in the ring, "
            f"{landsat_pair['scattered_small_disturbance_ha_inside']} ha scattered. "
            + _link("Before STAC", landsat_pair["before"]["stac_item"]) + ", "
            + _link("after STAC", landsat_pair["after"]["stac_item"]) + ". "
            + (landsat_pair.get("note") or "")
        )
    st.caption(sat["source"])


def image_row(images):
    cols = st.columns(3)
    captions = [
        ("before", "Before"),
        ("after", "After"),
        ("change", "Change (dNBR; red = canopy loss)"),
    ]
    for col, (key, cap) in zip(cols, captions):
        path = DATA / images[key]
        if path.exists():
            col.image(str(path), caption=cap, use_container_width=True)


def card_vq(c):
    p, f, sat = c["permit"], c["claim_vs_field"], c["satellite"]
    _banner("RED", c["country"], CARD[c["id"]]["short"])
    st.markdown(f"**{p['holder']}** · permit `{p['title']}` · {p['plan']} · {c['official_status']}")
    left, right = st.columns(2)
    with left:
        st.markdown("**Paperwork (OSINFOR red list)**")
        st.markdown(
            f"Plan volume **{p['plan_volume_m3']:,.2f} m³**, harvest season {p['harvest_season']}, "
            f"valid from {p['plan_valid_from']}. Approval {p['approval_resolution']}."
        )
        st.markdown(
            f"Field supervision {f['field_supervision']}. "
            f"**{f['moved_without_authorisation_m3']['total']:,.3f} m³** moved without authorisation. "
            f"Fine **{f['fine_UIT']} UIT**. Resolutions: {', '.join(f['resolutions'])}."
        )
        _volume_table(f["moved_without_authorisation_m3"])
        st.markdown(
            "Share of moved volume unauthorised: "
            + ", ".join(f"{k} {v}%" for k, v in f["pct_of_moved_volume_unauthorised"].items()) + "."
        )
        st.markdown(
            "Trees not found within 50 m of the declared UTM coordinates (OSINFOR's definition): "
            + "; ".join(f"{k} {v}" for k, v in f["non_existent_trees"].items()) + "."
        )
        st.markdown(
            f"Plot polygon: {c['polygon']['what']}, "
            f"**{c['polygon']['area_ha_computed']} ha**. "
            + _link("OSINFOR polygon", c["polygon"]["source"]) + ". "
            + c["polygon"]["parent_unit"]["what"] + " — "
            + _link("SERFOR unit", c["polygon"]["parent_unit"]["source"]) + "."
        )
        _src(p["source"], "Permit, volumes, trees and fine")
    with right:
        satellite_block(
            sat, c["satellite_reading"],
            mixed_note=sat.get("mixed_sensor_note"),
            landsat_pair=sat.get("same_sensor_landsat_pair"),
        )
        if sat.get("why_landsat_before"):
            st.caption(sat["why_landsat_before"])
    image_row(c["images"])


def card_atahualpa(c):
    p, f, sat = c["permit"], c["claim_vs_field"], c["satellite"]
    _banner("RED", c["country"], CARD[c["id"]]["short"])
    st.markdown(f"**{p['holder']}** · permit `{p['title']}` · {p['plan']} · {c['official_status']}")
    left, right = st.columns(2)
    with left:
        st.markdown("**Paperwork (OSINFOR red list; permit revoked)**")
        st.markdown(
            f"Plan volume **{p['plan_volume_m3']:,.2f} m³**, zafra {p['harvest_season_label']}, "
            f"valid from {p['plan_valid_from']}. Approval {p['approval_resolution']}."
        )
        st.markdown(
            f"Field supervision {f['field_supervision']}. "
            f"**{f['moved_without_authorisation_m3']['total']:,.2f} m³** moved without authorisation "
            f"({f['pct_of_moved_volume_unauthorised']}; "
            f"{f['approved_m3_these_species']:,.3f} m³ had been approved for these five species). "
            f"Fine **{f['fine_UIT']} UIT**. Outcome: {f['outcome']}."
        )
        st.markdown(f"Infractions: {f['infractions']}")
        _volume_table(f["moved_without_authorisation_m3"])
        st.markdown(
            f"Plot polygon: {c['polygon']['what']}, **{c['polygon']['area_ha_computed']:,.0f} ha**. "
            + _link("OSINFOR polygon", c["polygon"]["source"]) + "."
        )
        _src(p["source"], "Permit, volumes, fine and revocation")
    with right:
        satellite_block(sat, c["satellite_reading"])
    image_row(c["images"])


def card_control(c):
    p, sat = c["permit"], c["satellite"]
    _banner("GREEN", c["country"], CARD[c["id"]]["short"])
    st.markdown(
        f"Permit `{p['title']}` · {p['plan']} · parcel **{p['parcel']}** · {c['official_status']}"
    )
    st.caption(p["holder_note"])
    left, right = st.columns(2)
    with left:
        st.markdown("**Paperwork (OSINFOR green list)**")
        st.markdown(
            f"Plan period {p['plan_period']}. Parcel area **{p['parcel_area_ha']:,.3f} ha**. "
            f"Approved **{p['approved_m3']:,.3f} m³**, moved **{p['moved_m3']:,.3f} m³**, "
            f"supervised **{p['supervised_m3']:,.3f} m³**, justified **{p['justified_m3']:,.3f} m³**, "
            f"unjustified **{p['unjustified_m3']} m³** "
            f"({p['pct_justified_of_supervised']}% of supervised volume justified)."
        )
        st.markdown(_link("OSINFOR plan record (OBJECTID 15564)", p["source"]) + ".")
    with right:
        satellite_block(sat, c["satellite_reading"])
    image_row(c["images"])


def compact_para(c):
    st.markdown("##### Pará, Brazil — EIA / CCCA (published satellite finding)")
    st.markdown(
        f"**{c['verdict']}**. {c['country']}. The permit polygons were not obtained for this demo. "
        + c["polygon_status"]
    )
    for s in c["sites"]:
        bits = [f"**{s['name']}**"]
        if s.get("autef"):
            bits.append(f"AUTEF {s['autef']}")
        if "authorised_m3" in s:
            bits.append(f"{s['authorised_m3']:,} m³ authorised")
        if "moved_m3" in s:
            when = f" ({s['moved_when']})" if s.get("moved_when") else ""
            bits.append(f"{s['moved_m3']:,} m³ moved{when}")
        if "moved_m3_approx" in s:
            bits.append(f"about {s['moved_m3_approx']:,} m³ moved")
        if s.get("area_ha"):
            bits.append(f"{s['area_ha']} ha")
        if s.get("satellite"):
            bits.append(s["satellite"])
        if s.get("eu_importer"):
            bits.append("EU importer named: " + s["eu_importer"])
        st.markdown(" · ".join(bits))
    img = c.get("images", {})
    fig = DATA / img.get("eia_figure", "")
    if fig.exists():
        st.image(str(fig), caption="EIA imagery. " + img.get("eia_figure_caption", ""),
                 use_container_width=True)
    st.caption(
        "Report: " + c["source"] + " · Follow-up: " + c["source_followup"]
    )


def compact_vilis(c):
    n = c["numbers"]
    st.markdown("##### Irkutsk, Russia — Earthsight / Vilis (method precedent)")
    st.markdown(
        f"**{c['verdict']}**. Declared **{n['declared_ha']:,} ha** logged vs about "
        f"**{n['satellite_ha']:,} ha** seen by satellite; **{n['unexplained_m3']:,} m³** unexplained "
        f"of the **{n['declared_m3']:,} m³** Vilis declared (excluding thinning). "
        f"A nearby control lease came within **{n['control_lease_error_pct']}%** of its reported area. "
        f"Buyer chain: {c['buyer']}."
    )
    st.caption("Source: " + c["source"])


def compact_qazaq(c):
    n = c["numbers"]
    st.markdown("##### Kazakhstan — Qazaq Veneer (sanctions angle)")
    st.markdown(
        f"**{c['verdict']}**. Declared source about **{n['plot_ha']} ha** vs roughly "
        f"**{n['volume_m3_approx']:,} m³** traded."
    )
    st.info("New application: no public satellite check of Kazakh plots exists.")
    st.caption("Source: " + c["source"] + " · Context: " + c["context_source"])


def render():
    data = load()
    plots = load_plots()
    by_id = {c["id"]: c for c in data["cases"]}

    st.subheader("Verified real cases")
    st.markdown(
        "Official harvest-plan paperwork compared with satellite change **inside the official plot "
        "polygon** and in a 100–1,000 m ring of surrounding forest. These are not the synthetic "
        "waybills on the Plots tab. "
        + data["method"]["summary"]
    )
    st.markdown(
        f"Under the EU Deforestation Regulation, operators must hold the plot geolocation "
        f"(a polygon if the plot is over 4 ha) from 30 Dec 2026 (large and medium) and "
        f"30 Jun 2027 (micro and small). "
        + _link("Reg. (EU) 2025/2650", data["regulation"]["source"]) + "."
    )

    st.warning(
        "**How to read this, in plain language.** "
        "10–30 m satellite imagery sees roads, log landings and canopy gaps, not single trees. "
        "A ‘no visible harvest’ result is triage, not proof, and it is strongest when hundreds "
        "or thousands of cubic metres were moved on the papers. "
        "A 16-plot batch of other OSINFOR plans (8 red-list, 8 green-list) did not separate "
        "red from green cleanly: canopy can recover within about a year, and some red-list "
        "plots were logged but over-declared. Treat this as a triage list, not a classifier."
    )
    with st.expander("Method (NBR / NDVI, in brief)"):
        st.caption(data["method"]["index"])
        st.caption(data["method"]["decision_rule_demo"])
        for line in data["method"]["limits"]:
            st.caption("• " + line)

    focus = st.radio(
        "Map focus",
        ["peru-vq-arco-iris", "peru-atahualpa", "peru-control-logged"],
        format_func=lambda i: {
            "peru-vq-arco-iris": "VQ Arco Iris (RED)",
            "peru-atahualpa": "CN Atahualpa (RED)",
            "peru-control-logged": "PC 16 control (GREEN)",
        }[i],
        horizontal=True,
    )
    overview_and_focus(plots, data["cases"], focus)

    st.markdown("---")
    card_vq(by_id["peru-vq-arco-iris"])
    st.markdown("---")
    card_atahualpa(by_id["peru-atahualpa"])
    st.markdown("---")
    card_control(by_id["peru-control-logged"])

    st.markdown("---")
    st.markdown("#### Related cases (compact)")
    compact_para(by_id["brazil-para-eia"])
    compact_vilis(by_id["russia-vilis-earthsight"])
    compact_qazaq(by_id["kazakhstan-qazaq-veneer"])
