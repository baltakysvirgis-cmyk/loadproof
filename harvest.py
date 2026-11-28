"""Forest OS step 1: harvest window. A traffic light per plot and day for the next ~10 days.

"Ground frozen Thu-Fri, safe to cut": fewer idle machine days, less rutting and soil damage.

Inputs
  1. Weather: Open-Meteo (free, no key) hourly air temperature, soil temperature 0-7 cm, soil moisture 0-7 cm,
     precipitation, snow depth, 14 days of history + 10 days of forecast. Cached in cache/openmeteo_<plot>.json so the
     demo works offline. https://open-meteo.com/en/docs
  2. Sentinel-1 radar (LT1 only): VV backscatter of the plot against its own per-orbit norm, an INDICATOR of wetter or
     drier ground. cache/LT1_s1_recent.csv (Copernicus Sentinel-1 RTC via Microsoft Planetary Computer, see sentinel1.py).
  3. Ground sensor: air temperature / humidity (Grove kit via Kineis) or a soil probe, manual or SAMPLE values.

Rules are plain and editable (RULES). Winter rule follows the Finnish Forest Centre / FMI "Harvester Seasons" service
(frozen soil or snow depth > 40 cm = good winter conditions) https://harvesterseasons.com/ ; everything else is a labelled
ASSUMPTION. Frost depth needed depends on soil type (Finnish model: 2 cm clay ... 31 cm mud, loaded forwarder,
https://link.springer.com/article/10.1007/s10342-026-01928-z) and we do not know the soil type per plot yet.
"""
import json
import time
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
HOURLY = "temperature_2m,soil_temperature_0_to_7cm,soil_moisture_0_to_7cm,precipitation,snow_depth"
GREEN, YELLOW, RED = "GREEN", "YELLOW", "RED"

# name -> (default, unit, label, source). Source "Harvester Seasons" = taken from that service, else assumption.
RULES = {
    "frost_temp_c": (-1.0, "°C", "Soil (0-7 cm) daily mean at or below this = frozen", "assumption (Harvester Seasons uses < 0 °C at 20 cm)"),
    "frost_days": (2, "days", "...for this many days in a row (incl. the day itself)", "assumption"),
    "snow_deep_m": (0.40, "m", "Snow depth above this = good winter conditions", "Harvester Seasons"),
    "dry_moisture": (0.30, "m³/m³", "Unfrozen soil moisture (0-7 cm) at or below this = dry", "assumption (soil type unknown)"),
    "wet_moisture": (0.40, "m³/m³", "Unfrozen soil moisture (0-7 cm) at or above this = soft", "assumption (soil type unknown)"),
    "rain48_yellow_mm": (5.0, "mm", "Rain in 48 h above this = marginal", "assumption"),
    "rain48_red_mm": (10.0, "mm", "Rain in 48 h above this (unfrozen) = soft", "assumption"),
    "thaw_lookback_days": (3, "days", "Thaw check: soil was frozen within this many days and is now above 0 °C", "assumption (SLU: thaw = lowest bearing capacity)"),
}


def default_rules():
    return {k: v[0] for k, v in RULES.items()}


# ---------------------------------------------------------------- weather (Open-Meteo, cached)
def cache_path(plot_id):
    return CACHE / f"openmeteo_{plot_id}.json"


def plot_centroid(plot):
    ring = plot["geometry"]["coordinates"][0]
    n = len(ring) - 1 if ring[0] == ring[-1] else len(ring)
    return sum(c[1] for c in ring[:n]) / n, sum(c[0] for c in ring[:n]) / n  # lat, lon


def fetch_weather(plot, past_days=14, forecast_days=10, timeout=8):
    """Download from Open-Meteo and write the cache. Raises on any network problem."""
    lat, lon = plot_centroid(plot)
    q = {"latitude": round(lat, 4), "longitude": round(lon, 4), "hourly": HOURLY, "past_days": past_days,
         "forecast_days": forecast_days, "timezone": "Europe/Vilnius"}
    url = OPEN_METEO + "?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "LoadProof-ForestOS"}), timeout=timeout) as r:
        data = json.loads(r.read().decode())
    if "hourly" not in data:
        raise RuntimeError(data.get("reason", "no hourly data"))
    data["_meta"] = {"plot": plot["id"], "fetched_at": datetime.now().isoformat(timespec="seconds"), "url": url,
                     "source": "Open-Meteo (https://open-meteo.com), CC BY 4.0"}
    CACHE.mkdir(exist_ok=True)
    cache_path(plot["id"]).write_text(json.dumps(data), encoding="utf-8")
    return data


def load_weather(plot, refresh=False, max_age_h=3.0):
    """(data, status). Uses the cache; tries a refresh when it is old or forced; falls back to the cache offline."""
    p = cache_path(plot["id"])
    cached = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    age_h = None
    if cached:  # age from the fetch time stored in the file (file mtime changes on git checkout)
        try:
            age_h = (datetime.now() - datetime.fromisoformat(cached["_meta"]["fetched_at"])).total_seconds() / 3600
        except Exception:
            age_h = (time.time() - p.stat().st_mtime) / 3600
    if cached and not refresh and age_h < max_age_h:
        return cached, f"cached {age_h:.1f} h ago"
    try:
        return fetch_weather(plot), "live from Open-Meteo"
    except Exception as e:  # offline, rate limit, API change: keep the demo alive
        if cached:
            return cached, f"OFFLINE snapshot from {cached['_meta']['fetched_at']} ({type(e).__name__})"
        return None, f"no weather data: {type(e).__name__}: {e}"


def daily_table(data):
    """Hourly -> one row per day: soil temp mean/min, moisture mean, precipitation sum, snow max, air min/max."""
    h = pd.DataFrame(data["hourly"])
    h["time"] = pd.to_datetime(h["time"])
    h["date"] = h["time"].dt.date
    g = h.groupby("date")
    d = pd.DataFrame({
        "air_min": g["temperature_2m"].min(), "air_max": g["temperature_2m"].max(),
        "soil_t": g["soil_temperature_0_to_7cm"].mean(), "soil_t_min": g["soil_temperature_0_to_7cm"].min(),
        "moisture": g["soil_moisture_0_to_7cm"].mean(), "rain": g["precipitation"].sum(),
        "snow": g["snow_depth"].max(),
    }).reset_index()
    d["rain48"] = d["rain"] + d["rain"].shift(1).fillna(0)
    return d


# ---------------------------------------------------------------- rules
def classify(d, rules, today, soil_override=None, moisture_override=None):
    """Add status/reason columns to the daily table. soil_override = (date, °C) and moisture_override = (date, m3/m3) from a real soil probe."""
    r = {**default_rules(), **(rules or {})}
    d = d.copy()
    if soil_override:
        d.loc[d["date"] == soil_override[0], "soil_t"] = soil_override[1]
    if moisture_override:
        d.loc[d["date"] == moisture_override[0], "moisture"] = moisture_override[1]
    n = int(r["frost_days"])
    frozen_run = (d["soil_t"] <= r["frost_temp_c"]).astype(int).rolling(n, min_periods=n).sum() >= n
    look = int(r["thaw_lookback_days"])
    status, reason = [], []
    for i, row in d.iterrows():
        recent_frost = (d["soil_t"].iloc[max(0, i - look):i] <= r["frost_temp_c"]).any()
        t, m, rain, snow = row["soil_t"], row["moisture"], row["rain48"], row["snow"]
        if frozen_run.iloc[i]:
            s, why = GREEN, f"ground frozen: soil {t:.1f} °C, at or below {r['frost_temp_c']:.0f} °C for {n}+ days"
        elif snow >= r["snow_deep_m"] and t <= 1.0:
            s, why = GREEN, f"deep snow {snow * 100:.0f} cm (above {r['snow_deep_m'] * 100:.0f} cm) on cold ground"
        elif t > 0 and recent_frost:
            s, why = RED, f"thawing from the surface (soil {t:.1f} °C after frost): wet soil on frozen layer, lowest bearing capacity"
        elif t <= 0:
            s, why = YELLOW, f"freezing started (soil {t:.1f} °C) but not {n} days at {r['frost_temp_c']:.0f} °C yet: thin crust"
        elif m >= r["wet_moisture"] or rain >= r["rain48_red_mm"]:
            s, why = RED, (f"wet unfrozen ground: soil moisture {m:.2f} m³/m³" if m >= r["wet_moisture"]
                           else f"{rain:.0f} mm rain in 48 h") + ", rutting risk"
        elif m <= r["dry_moisture"] and rain < r["rain48_yellow_mm"]:
            s, why = GREEN, f"dry ground: soil moisture {m:.2f} m³/m³, {rain:.1f} mm rain in 48 h"
        else:
            s, why = YELLOW, f"marginal: soil moisture {m:.2f} m³/m³, {rain:.1f} mm rain in 48 h, soil {t:.1f} °C"
        status.append(s)
        reason.append(why)
    d["status"], d["reason"] = status, reason
    d["is_today"] = d["date"] == today
    return d


def best_window(days):
    """Longest run of consecutive GREEN days in `days` (rows with date/status), else longest YELLOW-or-better run."""
    def runs(ok):
        best, cur = None, None
        for i, flag in enumerate(ok):
            if flag:
                cur = (cur[0], i) if cur else (i, i)
                if best is None or cur[1] - cur[0] > best[1] - best[0]:
                    best = cur
            else:
                cur = None
        return best
    st = list(days["status"])
    g = runs([s == GREEN for s in st])
    if g:
        return "GREEN", days.iloc[g[0]]["date"], days.iloc[g[1]]["date"], g[1] - g[0] + 1
    y = runs([s in (GREEN, YELLOW) for s in st])
    if y:
        return "YELLOW", days.iloc[y[0]]["date"], days.iloc[y[1]]["date"], y[1] - y[0] + 1
    return None


def fmt_day(d):
    return d.strftime("%a ") + str(d.day) + d.strftime(" %b")


def recommendation(days):
    w = best_window(days)
    if not w:
        return "No safe window in the next days: wet or thawing ground. Keep machines off the plot."
    kind, a, b, n = w
    span = fmt_day(a) if a == b else f"{fmt_day(a)} – {fmt_day(b)}"
    if kind == "GREEN":
        return f"Best window: {span} ({n} day{'s' if n > 1 else ''} of firm ground)."
    return f"No fully safe day. Least bad: {span} (marginal, {n} day{'s' if n > 1 else ''}); avoid heavy loaded forwarding."


# ---------------------------------------------------------------- Sentinel-1 indicator (LT1)
def s1_indicator(plot_id, today, recent_scenes=3):
    """Wetness indicator from cache/<id>_s1_recent.csv. Returns dict or None.

    anomaly = VV(plot) of a scene minus the median VV(plot) of the same relative orbit over the cached window
    (same orbit = same viewing geometry). Backscatter over bare or cleared ground rises with soil moisture and drops
    when the soil freezes, but it is also moved by roughness, snow and vegetation: an INDICATOR, not calibrated.
    """
    p = CACHE / f"{plot_id}_s1_recent.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p)
    if df.empty:
        return None
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df = df[df["date"] <= today].sort_values("date")
    if df.empty:
        return None
    df["anom"] = df["vv_plot"] - df.groupby("orbit")["vv_plot"].transform("median")
    df["anom_ring"] = df["vv_ring"] - df.groupby("orbit")["vv_ring"].transform("median")
    last = df.tail(recent_scenes)
    a = float(last["anom"].mean())
    if a >= 1.0:
        label = "wetter than this plot's norm"
    elif a <= -1.0:
        label = "drier or frozen vs this plot's norm"
    else:
        label = "near this plot's norm"
    return {"anomaly_db": a, "label": label, "last_date": last["date"].iloc[-1], "n_scenes": len(df),
            "window": (df["date"].iloc[0], df["date"].iloc[-1]), "series": df[["date", "orbit", "vv_plot", "anom", "anom_ring"]]}


# ---------------------------------------------------------------- sensor
SAMPLE_SENSOR = {"air_c": -2.5, "humidity": 88.0, "soil_c": None, "label": "SAMPLE (not a measurement)"}


def sensor_check(sensor, model_air_now):
    """Compare the ground sensor's air temperature with the model's current 2 m temperature."""
    if not sensor or sensor.get("air_c") is None or model_air_now is None:
        return None
    delta = sensor["air_c"] - model_air_now
    return {"delta": delta, "agrees": abs(delta) <= 3.0}


def selftest():
    """Offline check of the rules with a synthetic cold snap then thaw."""
    days = pd.date_range("2026-12-01", periods=10).date
    d = pd.DataFrame({"date": days,
                      "air_min": [-8] * 6 + [1] * 4, "air_max": [-3] * 6 + [4] * 4,
                      "soil_t": [0.5, -0.5, -1.5, -2.5, -3.0, -2.0, 0.8, 1.5, 2.0, 2.5],
                      "soil_t_min": [0] * 10,
                      "moisture": [0.38, 0.38, 0.37, 0.37, 0.37, 0.37, 0.41, 0.42, 0.41, 0.38],
                      "rain": [0, 0, 0, 0, 0, 0, 4, 6, 5, 0], "snow": [0] * 6 + [0, 0, 0, 0]})
    d["rain48"] = d["rain"] + d["rain"].shift(1).fillna(0)
    c = classify(d, None, days[0])
    s = list(c["status"])
    assert s[0] == YELLOW and s[1] == YELLOW                      # unfrozen but moisture 0.38 (marginal), then freezing starts
    assert s[3:6] == [GREEN] * 3, s                                # frozen 2+ days
    assert s[6] == RED and s[7] == RED, s                          # thaw after frost (lookback 3 d)
    assert s[9] == YELLOW or s[9] == RED, s                        # still wet after the thaw
    w = best_window(c)
    assert w[0] == "GREEN" and w[1] == days[3] and w[2] == days[5] and w[3] == 3, w
    assert recommendation(c).startswith("Best window: ")
    dry = pd.DataFrame({"date": days[:3], "air_min": 5, "air_max": 12, "soil_t": 8.0, "soil_t_min": 7.0,
                        "moisture": [0.25, 0.25, 0.33], "rain": 0.0, "snow": 0.0, "rain48": 0.0})
    assert list(classify(dry, None, days[0])["status"]) == [GREEN, GREEN, YELLOW]
    snow = dry.assign(soil_t=0.5, snow=0.5, moisture=0.4)
    assert list(classify(snow, None, days[0])["status"]) == [GREEN] * 3
    ov = classify(dry, None, days[0], soil_override=(days[0], -4.0))  # a real soil probe overrides the model
    assert ov["soil_t"].iloc[0] == -4.0
    mo = classify(dry, None, days[0], moisture_override=(days[0], 0.45))
    assert mo["status"].iloc[0] == RED and mo["moisture"].iloc[0] == 0.45   # a wet probe reading turns a dry day red
    print("harvest selftest OK: frost, thaw, dry, snow, probe override, best window")


if __name__ == "__main__":
    selftest()
