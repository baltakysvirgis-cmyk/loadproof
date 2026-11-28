"""Forest OS tab: 🌲 Harvest window. Traffic light per day for a plot, rules shown and editable."""
from datetime import date, datetime

import pandas as pd
import streamlit as st

import harvest
import ledger

COLORS = {"GREEN": "#2a9d4b", "YELLOW": "#f2b705", "RED": "#d62828"}
ICON = {"GREEN": "🟢", "YELLOW": "🟡", "RED": "🔴"}
WORD = {"GREEN": "firm", "YELLOW": "marginal", "RED": "soft"}


def _card(row, past):
    c = COLORS[row["status"]]
    ring = "outline:3px solid #111;" if row["is_today"] else ""
    op = "opacity:0.45;" if past else ""
    return (f"<div style='background:{c};{ring}{op}border-radius:10px;padding:8px 4px;text-align:center;color:#fff;"
            f"min-height:92px;line-height:1.25'><div style='font-size:12px'>{row['date'].strftime('%a')}"
            f"{' · today' if row['is_today'] else ''}</div><div style='font-size:20px;font-weight:700'>{row['date'].day}</div>"
            f"<div style='font-size:11px'>{row['date'].strftime('%b')}</div>"
            f"<div style='font-size:12px;font-weight:600'>{WORD[row['status']]}</div>"
            f"<div style='font-size:11px'>soil {row['soil_t']:.1f}°</div></div>")


def render():
    plots = ledger.load_plots()
    by_name = {p["name"]: p for p in plots}
    st.subheader("🌲 Harvest window: when can the machines go in?")
    st.caption("Forest OS step 1. A traffic light per day: **green** frozen or dry ground, safe to cut and forward · "
               "**yellow** marginal · **red** wet or thawing, rutting risk. Right window = less soil damage, fewer idle machine days.")

    c1, c2 = st.columns([3, 1])
    name = c1.selectbox("Plot", list(by_name), key="hw_plot")
    plot = by_name[name]
    synthetic = bool(plot.get("synthetic"))
    if c2.button("↻ Refresh weather", key="hw_refresh", width="stretch"):
        st.session_state["hw_force"] = True
    force = st.session_state.pop("hw_force", False)

    # ---- rules (editable)
    with st.expander("Rules and thresholds (editable assumptions)", expanded=False):
        st.markdown("Everything below is a **named, editable assumption** except where the source column says otherwise. "
                    "They are starting points, not calibrated: soil type per plot is not known yet.")
        rules = {}
        cols = st.columns(2)
        for i, (k, (dflt, unit, label, src)) in enumerate(harvest.RULES.items()):
            with cols[i % 2]:
                if isinstance(dflt, int):
                    rules[k] = st.number_input(f"{label} [{unit}]", value=dflt, step=1, key=f"hw_{k}", help=f"Source: {src}")
                else:
                    rules[k] = st.number_input(f"{label} [{unit}]", value=float(dflt), step=0.05 if dflt < 1 else 0.5,
                                               format="%.2f", key=f"hw_{k}", help=f"Source: {src}")
        st.markdown(
            "**Order of rules:** (1) soil frozen for N days or deep snow → green · (2) soil above 0 °C right after frost → red "
            "(thaw) · (3) soil ≤ 0 °C but not frozen long enough → yellow · (4) unfrozen: wet soil or heavy rain → red, "
            "dry and little rain → green, else yellow.")
        st.markdown(
            "**Sources.** Winter rule (soil frozen or snow > 40 cm = good winter conditions): Finnish Forest Centre / FMI "
            "[Harvester Seasons](https://harvesterseasons.com/). Frost depth needed depends on soil, from about 2 cm in clay to "
            "over 30 cm in mud for a loaded forwarder (model, not field validated): "
            "[Eur. J. Forest Res. 2026](https://link.springer.com/article/10.1007/s10342-026-01928-z). Rut depth rises sharply "
            "above ~80 % saturation in fine soils: [Ann. For. Sci. 2020](https://link.springer.com/article/10.1007/s13595-020-00948-y). "
            "Frost depth 7–15 cm prevents most rutting on mineral soils: "
            "[FPInnovations](https://library.fpinnovations.ca/media/FOP/ADV4N7.PDF). Wet and dry limits are **our assumptions**.")
    rules = {k: (int(v) if isinstance(harvest.RULES[k][0], int) else float(v)) for k, v in rules.items()}

    # ---- weather
    try:
        data, status = harvest.load_weather(plot, refresh=force)
    except Exception as e:  # never crash the demo
        data, status = None, f"error: {type(e).__name__}: {e}"
    if not data:
        st.error(f"No weather available and no offline snapshot: {status}. Press Refresh when online.")
        return
    daily = harvest.daily_table(data)
    last_day = daily["date"].iloc[-1]
    real_today = date.today()
    today = real_today if daily["date"].iloc[0] <= real_today <= last_day else datetime.fromisoformat(
        data["_meta"]["fetched_at"]).date()
    st.caption(f"Weather: Open-Meteo, {status}. Today in this view: {harvest.fmt_day(today)}."
               + (" **This plot's position is synthetic**, so its weather is for a made-up location." if synthetic else ""))

    # ---- ground sensor
    with st.expander("Ground sensor (Grove kit via Kinéis, or soil probe)", expanded=False):
        opts = ["None", "SAMPLE values (not a measurement)", "Manual entry"]
        gn = st.session_state.get("gn_sensor")
        if gn:
            opts.append("Ground node reading (v83, from the 📡 Sensor network tab)")
        mode = st.radio("Sensor reading", opts, horizontal=True, key="hw_smode")
        sensor = None
        if mode.startswith("Ground node"):
            sensor = dict(gn)
            st.warning(f"{sensor['label']}. {gn.get('note', '')}")
        elif mode.startswith("SAMPLE"):
            sensor = dict(harvest.SAMPLE_SENSOR)
            st.warning(f"SAMPLE: air {sensor['air_c']} °C, humidity {sensor['humidity']:.0f} %. Illustrative numbers, not from a real tag.")
        elif mode == "Manual entry":
            a, b, c = st.columns(3)
            air = a.number_input("Air temperature [°C]", value=-2.0, step=0.5, key="hw_sair")
            hum = b.number_input("Humidity [%]", value=85.0, step=1.0, key="hw_shum")
            use_soil = c.checkbox("I have a soil probe", key="hw_ssoil_on")
            soil = c.number_input("Soil temperature [°C]", value=-1.0, step=0.5, key="hw_ssoil") if use_soil else None
            sensor = {"air_c": air, "humidity": hum, "soil_c": soil, "label": "manual entry"}
        st.caption("The current kit (DHT22-style temperature and humidity) measures **air**, so it cross-checks the weather model. "
                   "A soil probe corrects today's soil temperature. Next payload version: add soil temperature and moisture bytes.")

    today_row = daily[daily["date"] == today]
    model_air_now = None
    if not today_row.empty:
        h = pd.DataFrame(data["hourly"]); h["time"] = pd.to_datetime(h["time"])
        near = h.iloc[(h["time"] - datetime.now().replace(minute=0, second=0, microsecond=0)).abs().argsort()[:1]]
        model_air_now = float(near["temperature_2m"].iloc[0]) if not near.empty else None
        if model_air_now is None or abs((near["time"].iloc[0] - datetime.now()).total_seconds()) > 86400 * 2:
            model_air_now = float(today_row["air_min"].iloc[0] + today_row["air_max"].iloc[0]) / 2
    override = (today, float(sensor["soil_c"])) if sensor and sensor.get("soil_c") is not None else None
    mo_ov = (today, float(sensor["moisture_vwc"])) if sensor and sensor.get("moisture_vwc") is not None else None
    classified = harvest.classify(daily, rules, today, soil_override=override, moisture_override=mo_ov)

    # ---- window shown: 3 past days + today + 9 days
    ti = classified.index[classified["date"] == today]
    ti = int(ti[0]) if len(ti) else 0
    view = classified.iloc[max(0, ti - 3): ti + 10].reset_index(drop=True)
    future = classified.iloc[ti: ti + 10].reset_index(drop=True)

    rec = harvest.recommendation(future)
    kind = "GREEN" if rec.startswith("Best") else ("YELLOW" if rec.startswith("No fully") else "RED")
    st.markdown(f"<div style='background:{COLORS[kind]};color:#fff;border-radius:10px;padding:14px 18px;font-size:22px;"
                f"font-weight:700;margin:6px 0'>{ICON[kind]} {rec}</div>", unsafe_allow_html=True)
    warn = []
    if (future["status"] == "GREEN").any() and (future.loc[future["status"] == "GREEN", "soil_t"] > 0).sum() == 0 \
            and (future.loc[future["status"] == "GREEN", "snow"] < rules["snow_deep_m"]).all():
        warn.append("Frozen-ground days rest on a thin crust forecast from 0–7 cm soil temperature. Needed frost depth is about "
                    "2 cm in clay, 5 cm in silt, 15–31 cm in peat and mud for a loaded forwarder. Check the soil type before loaded forwarding.")
    if warn:
        st.info(warn[0])

    # ---- calendar strip
    cols = st.columns(len(view))
    for col, (_, row) in zip(cols, view.iterrows()):
        col.markdown(_card(row, row["date"] < today), unsafe_allow_html=True)
    st.caption("Faded = past days (history from the same model). Black outline = today.")

    # ---- reasons
    table = pd.DataFrame({
        "Day": [harvest.fmt_day(d) + (" (past)" if d < today else "") for d in view["date"]],
        "Light": [ICON[s] + " " + s.title() for s in view["status"]],
        "Why": view["reason"],
        "Soil °C": view["soil_t"].round(1), "Soil moist.": view["moisture"].round(2),
        "Rain 48 h mm": view["rain48"].round(1), "Snow cm": (view["snow"] * 100).round(0),
        "Air min/max °C": [f"{a:.0f} / {b:.0f}" for a, b in zip(view["air_min"], view["air_max"])],
    })
    st.dataframe(table, hide_index=True, width="stretch", height=(len(table) + 1) * 35 + 3)

    # ---- sentinel-1 + sensor cross-check
    left, right = st.columns(2)
    with left:
        st.markdown("**🛰️ Sentinel-1 radar indicator**")
        ind = harvest.s1_indicator(plot["id"], today) if not synthetic else None
        if synthetic:
            st.caption("Synthetic plot: no real radar data. Only the real plot LT1 has Sentinel-1.")
        elif not ind:
            st.caption("No cached Sentinel-1 scenes for this plot.")
        else:
            st.metric("VV backscatter vs this plot's own norm", f"{ind['anomaly_db']:+.1f} dB",
                      help="Mean of the last 3 scenes minus the median of the same relative orbit over the cached window.")
            st.write(f"Latest scene {ind['last_date']}: **{ind['label']}**.")
            st.line_chart(ind["series"].set_index(pd.to_datetime(ind["series"]["date"]))["anom"], height=140)
            st.caption(f"{ind['n_scenes']} real Sentinel-1 scenes {ind['window'][0]} → {ind['window'][1]} (Copernicus, via Microsoft "
                       "Planetary Computer). **Indicator only**: backscatter also reacts to snow, roughness and vegetation. "
                       "It is shown next to the weather rules and does not change the lights.")
    with right:
        st.markdown("**📡 Ground sensor cross-check**")
        chk = harvest.sensor_check(sensor, model_air_now)
        if not sensor:
            st.caption("No sensor reading selected.")
        else:
            st.write(f"{sensor['label']}: air {sensor['air_c']:.1f} °C"
                     + (f", humidity {sensor['humidity']:.0f} %" if sensor.get("humidity") is not None else "")
                     + (f", soil {sensor['soil_c']:.1f} °C" if sensor.get("soil_c") is not None else ""))
            if chk:
                st.write(f"Weather model air now ≈ {model_air_now:.1f} °C → difference {chk['delta']:+.1f} °C: "
                         + ("✅ sensor and model agree" if chk["agrees"] else "⚠️ more than 3 °C apart, trust the local sensor and re-check the plan"))
            if override:
                st.write("Soil probe value replaced today's modelled soil temperature.")
            if mo_ov:
                st.write(f"Soil probe moisture {mo_ov[1]:.2f} m³/m³ replaced today's modelled moisture.")
        st.caption("Roadmap: Kinéis tags on machines and piles become a sensor network that corrects forecasts per plot (data moat).")
