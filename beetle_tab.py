"""Forest OS tab: 🪲 Beetle watch (Sentinel-2 stress index vs the stand's own baseline). Experimental, unvalidated."""
import altair as alt
import pandas as pd
import streamlit as st

import beetle

COLORS = {"GREEN": "#2a9d4b", "YELLOW": "#f2b705", "RED": "#d62828", "GREY": "#888888"}
ICON = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴", "GREY": "⚪"}
TITLE = {"GREEN": "No early-warning signal", "YELLOW": "Watch: stand looks drier than usual",
         "RED": "Inspect: strong drying signal", "GREY": "Not enough clear data"}


def render():
    st.subheader("🪲 Beetle watch: is the standing forest drying out earlier than usual?")
    st.caption("Forest OS step 3 (early warning). Spruce bark beetle (*Ips typographus*) kills stressed spruce; the first weeks "
               "(green attack) look healthy from the ground but change water content and red-edge reflectance. "
               "**Experimental and unvalidated here**: no ground truth, no species map, no infestation record. A flag means 'go and look', not 'infested'.")
    df, meta = beetle.load("LT1")
    if df is None:
        st.error("No cached Sentinel-2 series (cache/LT1_beetle_s2.csv). Run `python beetle.py --id LT1 --geojson plots/LT1.geojson` once online.")
        return
    with st.expander("Rule and thresholds (editable assumptions)", expanded=False):
        rules = {}
        cols = st.columns(2)
        for i, (k, (dflt, unit, label, src)) in enumerate(beetle.RULES.items()):
            with cols[i % 2]:
                if isinstance(dflt, int):
                    rules[k] = int(st.number_input(f"{label} [{unit}]", value=dflt, step=1, key=f"bw_{k}", help=f"Source: {src}"))
                else:
                    rules[k] = float(st.number_input(f"{label} [{unit}]", value=float(dflt), step=0.01, format="%.2f", key=f"bw_{k}", help=f"Source: {src}"))
        st.markdown(
            "**How it works.** (1) Take the standing forest in a 40–200 m ring around LT1 (LT1 itself is a clear-cut, so the plot says nothing). "
            "(2) Keep only clear Sentinel-2 L2A scenes: the SCL scene classification must say vegetation or bare soil, at least the share above of ring "
            "pixels clear, and ring NDVI above the QC floor. (3) Per scene take the ring median of **NDMI** = (B08 − B11)/(B08 + B11), a water index. "
            "(4) Baseline = median NDMI of the other years' scenes within ± the window of the same day of year. (5) Anomaly = value − baseline. "
            "(6) Only May–Sep scenes count. Flag = the **least negative** anomaly of the last N in-season scenes (so all N must agree) against the thresholds.")
        st.markdown(
            "**Literature (Sentinel-2, Norway spruce green attack).** "
            "[Abdullah et al. 2019](https://doi.org/10.1002/rse2.93): red-edge (NDRE-2/3) and water indices (NDWI, DSWI, SR-SWIR) separate healthy from green-attacked plots; "
            "67 % of attacked pixels matched aerial photos. "
            "[Huo et al. 2023](https://doi.org/10.1016/j.isprsjprs.2023.10.013) (Sweden): NDWI fell 0.13 after infestation, change detectable about a month after the swarming peak (15–31 days precision). "
            "[Czech study 2021](https://doi.org/10.1016/j.jag.2021.102335): year-on-year change of wetness/NIR-SWIR indices beat single dates, 78 % accuracy against field plots. "
            "These effects are for confirmed infested pixels; our **thresholds are assumptions**, not taken from them.")

    d = beetle.add_baseline(df, rules)
    f, msg, last = beetle.flag(d, rules)
    sd = beetle.noise_sd(d)
    st.markdown(f"<div style='background:{COLORS[f]};color:#fff;border-radius:10px;padding:14px 18px;font-size:22px;font-weight:700;margin:6px 0'>"
                f"{ICON[f]} {TITLE[f]}</div>", unsafe_allow_html=True)
    st.write(msg)
    c1, c2, c3 = st.columns(3)
    if not last.empty:
        c1.metric("Latest in-season scene", str(last["date"].iloc[-1]), help="Last clear May–Sep scene")
        c2.metric("NDMI there vs baseline", f"{last['ndmi'].iloc[-1]:.3f}", f"{last['anomaly'].iloc[-1]:+.3f}")
    if sd is not None:
        c3.metric("Ordinary scene-to-scene scatter", f"± {sd:.3f}", help="Robust SD of all in-season anomalies. A signal smaller than a few of these is noise.")
    ring_info = f"{meta.get('forest_px', '?')} forest pixels (10 m) in the ring" if meta else ""
    st.caption(f"Data: Copernicus Sentinel-2 L2A via Earth Search, {len(df)} scenes {df['date'].min()} → {df['date'].max()}, "
               f"{len(d)} passed the cloud/QC filter; {ring_info}. Cloud masking: SCL classes 4/5 only + NDVI floor. Cached offline in cache/LT1_beetle_s2.*.")

    # chart: NDMI by day of year, one line per year
    plot = d[d["in_season"]].copy()
    plot["Year"] = plot["year"].astype(str)
    plot["Date"] = pd.to_datetime(plot["date"])
    plot["Day of year"] = plot["doy"]
    chart = alt.Chart(plot).mark_line(point=True).encode(
        x=alt.X("Day of year:Q", scale=alt.Scale(domain=[120, 275])),
        y=alt.Y("ndmi:Q", title="Ring NDMI (median)", scale=alt.Scale(zero=False)),
        color=alt.Color("Year:N", scale=alt.Scale(scheme="tableau10")),
        tooltip=["date:N", "ndmi:Q", "baseline:Q", "anomaly:Q"]).properties(height=260)
    st.altair_chart(chart, width="stretch")
    st.caption("Same stand, one line per year, May (day 121) to Sep (day 273). The flag fires when the newest year falls below the others.")

    with st.expander("Scene table (in-season, newest first)"):
        t = plot.sort_values("date", ascending=False)[["date", "clear_frac", "ndvi", "ndmi", "baseline", "anomaly", "ndre"]].round(3)
        t.columns = ["Date", "Clear share", "NDVI", "NDMI", "Baseline NDMI", "Anomaly", "NDRE (info only)"]
        st.dataframe(t, hide_index=True, width="stretch")
        st.caption("NDRE = (B8A − B05)/(B8A + B05) is shown for information; it is our simple red-edge choice, not one of the paper's NDRE-2/3 definitions, and does not drive the flag.")

    st.info("**Honest limits.** Green attack is hard to see: Sentinel-2 pixels are 10–20 m, and a stand median hides single trees. "
            "We have no species map for the ring (it may be mixed forest), and drought, frost, thinning or a neighbouring cut give the same signal. "
            "Nothing here is validated against a real infestation. Next: validate on a known outbreak area and add a spruce mask.")
    st.caption("Why it matters (context only): early warning lets owners cut infested trees sooner, and gives insurers a satellite trigger idea for parametric cover.")
