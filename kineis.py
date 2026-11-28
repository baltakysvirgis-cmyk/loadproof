"""Kineis load events: a 23-byte satellite message that becomes a sensor-verified wood-wallet withdrawal.

"Copernicus sees the cut. Kineis hears the load."

Kineis KIM1 (and the Verhaert Connect / AllThingsTalk path) takes a payload of exactly 23 bytes
(single-message delivery is only ~23%, latency ~45 min, Doppler location ~150 m). This module understands three layouts:

  v23 (our first codec)  23 bytes, no version byte:
    0-1 seq u16 · 2-3 plot u16 · 4-5 volume dm3 u16 · 6-8 lat u24 · 9-11 lon u24 · 12-15 unix u32 ·
    16-22 HMAC-SHA256(key, bytes 0-15) truncated to 7 bytes. Demo key: loadproof-demo-key-1

  v1 (teammate kit, hardware/loadtag_kineis as first flashed)  19 bytes, kept as a decoder for already-sent messages:
    [0] 0x81 demo position (no GNSS) or 0x01 GNSS · [1-2] seq u16 · [3-4] plot u16 (1 = LT1) ·
    [5-6] volume in 0.1 m3 (312 = 31.2) · [7-10] lat x1e5 i32 · [11-14] lon x1e5 i32 ·
    [15-18] HMAC-SHA256(key, bytes 0-14) truncated to 4 bytes. Key: loadproof-demo-key-LT-TAG-01
    No time field: event time is the portal receive time, or now if the hex is pasted by hand.
    19 bytes is likely rejected by the 23-byte Kinéis/Verhaert path; do not send this on the air.

  v82 (same teammate sketch, padded to 23 bytes; version 0x82)  — use this on the kit:
    [0..14] as v1 (but [0] = 0x82) · [15-18] unix time u32 · [19-22] HMAC-SHA256(key, bytes 0-18), 4 bytes.
    Same key and plot map as v1. HMAC is the rweather Arduino Crypto SHA256 HMAC (standard RFC 2104:
    resetHMAC(key, len) / update / finalizeHMAC with the SAME key; sizeof(DEVICE_KEY)-1 excludes the C NUL).

ASSUMPTIONS (not Kineis facts): the device id comes from the Kineis portal/API envelope, not from the payload;
the tag's lat/lon is its own GPS reading (if the kit has no GPS, send the plot's centre or zeros and rely only on
the Doppler fix); the Doppler fix and its accuracy come from the portal. The portal export field names are
UNKNOWN to us, so PORTAL_FIELD_MAP below is a configurable placeholder, not the real schema.
The demo keys below are public: replace them with per-device secrets before any real use.
"""
import csv
import hashlib
import hmac
import io
import json
import math
import re
import struct
from datetime import datetime, timezone

import pandas as pd
from shapely.geometry import Point, Polygon, shape

import wallet

PAYLOAD_BYTES = 23
SIG_BYTES = 7
BODY_BYTES = PAYLOAD_BYTES - SIG_BYTES  # 16 signed bytes

# --- configuration (edit here; all are assumptions to confirm with the real kit) -------------------------------
DEVICE_KEYS = {  # device id -> secret. DEMO ONLY, replace with real keys.
    "DEMO-TAG-1": b"loadproof-demo-key-1",               # our v23 format
    "LT-TAG-01": b"loadproof-demo-key-LT-TAG-01",        # teammate v1 / v82 (hardware/loadtag_kineis.ino)
}
# When the device id is unknown (portal id not yet in DEVICE_KEYS), try this key for the detected format.
FORMAT_DEFAULT_KEYS = {"v23": DEVICE_KEYS["DEMO-TAG-1"], "v1": DEVICE_KEYS["LT-TAG-01"], "v82": DEVICE_KEYS["LT-TAG-01"]}
PLOT_CODES = {1: "LT1", 2: "A", 3: "B", 4: "C", 5: "D"}  # u16 plot code -> plot id; teammate sketch uses 1 = LT1
V1_BYTES, V1_BODY, V1_SIG = 19, 15, 4
V82_BYTES, V82_BODY, V82_SIG = 23, 19, 4
V1_VERSION_DEMO, V1_VERSION_GNSS, V82_VERSION = 0x81, 0x01, 0x82
# Exact v1 seq=1 payload the teammate sketch prints (plot 1, 31.2 m3, demo lat/lon inside LT1). See selftest().
V1_SEQ1_HEX = "81000100010138005383880023F91028588785"
DOPPLER_ACCURACY_M = 150.0   # Kineis Doppler fix accuracy used when the export gives none
LANDING_MARGIN_M = 100.0     # extra tolerance: loads sit on a roadside landing, usually just outside the polygon
PORTAL_FIELD_MAP = {         # our name -> column name in a Kineis portal export. PLACEHOLDERS, edit to match.
    "device": "deviceId", "payload": "payload", "rx_time": "timestamp",
    "fix_lat": "latitude", "fix_lon": "longitude", "fix_accuracy_m": "locationAccuracy",
}
SOURCE_LABEL = "sensor-verified (Kinéis)"


# --- codec -----------------------------------------------------------------------------------------------------
def _u24(v):
    return int(v).to_bytes(3, "big")


def _tag(key, body):
    return hmac.new(key, body, hashlib.sha256).digest()[:SIG_BYTES]


def encode(seq, plot_code, volume_m3, lat, lon, unix_time, key):
    """Build the 23-byte payload. Raises ValueError if a field does not fit."""
    dm3 = round(volume_m3 * 1000)
    if not (0 <= seq < 1 << 16 and 0 <= plot_code < 1 << 16 and 0 <= dm3 < 1 << 16 and 0 <= unix_time < 1 << 32):
        raise ValueError("field out of range (seq/plot u16, volume <= 65.5 m3, time u32)")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("lat/lon out of range")
    la = round((lat + 90) / 180 * (2 ** 24 - 1))
    lo = round((lon + 180) / 360 * (2 ** 24 - 1))
    body = struct.pack(">HHH", seq, plot_code, dm3) + _u24(la) + _u24(lo) + struct.pack(">I", unix_time)
    out = body + _tag(key, body)
    assert len(out) == PAYLOAD_BYTES
    return out


def encode_v1(seq, plot_code, volume_m3, lat, lon, key, version=V1_VERSION_DEMO):
    """19-byte teammate v1 payload (hardware/loadtag_kineis buildPayload as first flashed)."""
    vol = round(volume_m3 * 10)  # 0.1 m3 units
    lat_i, lon_i = round(lat * 1e5), round(lon * 1e5)
    if not (0 <= seq < 1 << 16 and 0 <= plot_code < 1 << 16 and 0 <= vol < 1 << 16):
        raise ValueError("v1 field out of range")
    if version not in (V1_VERSION_DEMO, V1_VERSION_GNSS):
        raise ValueError("v1 version must be 0x81 (demo) or 0x01 (GNSS)")
    body = struct.pack(">BHHHii", version, seq, plot_code, vol, lat_i, lon_i)
    out = body + hmac.new(key, body, hashlib.sha256).digest()[:V1_SIG]
    assert len(out) == V1_BYTES
    return out


def encode_v82(seq, plot_code, volume_m3, lat, lon, unix_time, key, version=V82_VERSION):
    """23-byte teammate v82 payload: v1 fields + unix time u32 + 4-byte HMAC over bytes 0..18."""
    vol = round(volume_m3 * 10)
    lat_i, lon_i = round(lat * 1e5), round(lon * 1e5)
    if not (0 <= seq < 1 << 16 and 0 <= plot_code < 1 << 16 and 0 <= vol < 1 << 16 and 0 <= unix_time < 1 << 32):
        raise ValueError("v82 field out of range")
    if version != V82_VERSION:
        raise ValueError("v82 version must be 0x82")
    body = struct.pack(">BHHHiiI", version, seq, plot_code, vol, lat_i, lon_i, unix_time)
    out = body + hmac.new(key, body, hashlib.sha256).digest()[:V82_SIG]
    assert len(out) == V82_BYTES == PAYLOAD_BYTES
    return out


def _as_bytes(payload):
    if isinstance(payload, str):
        payload = bytes.fromhex(payload.strip().replace(" ", "").replace(":", ""))
    return payload


def detect_format(payload):
    """'v1' (19 B, byte0 0x81/0x01), 'v82' (23 B, byte0 0x82), 'v23' (23 B otherwise)."""
    p = _as_bytes(payload)
    if len(p) == V1_BYTES and p[0] in (V1_VERSION_DEMO, V1_VERSION_GNSS):
        return "v1"
    if len(p) == V82_BYTES and p[0] == V82_VERSION:
        return "v82"
    if len(p) == PAYLOAD_BYTES:
        return "v23"
    raise ValueError(f"payload is {len(p)} bytes; expected 19 (v1) or 23 (v82/v23)")


def _key_for(device, fmt, keys=None):
    keys = DEVICE_KEYS if keys is None else keys
    return keys.get(device) or FORMAT_DEFAULT_KEYS.get(fmt)


def _unix_from_rx(rx_time, now=None):
    """Portal receive time, or now if the hex was pasted by hand / rx_time is missing."""
    if rx_time in (None, ""):
        return int((now or datetime.now(timezone.utc)).timestamp())
    if isinstance(rx_time, (int, float)):
        return int(rx_time)
    s = str(rx_time).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return int((now or datetime.now(timezone.utc)).timestamp())
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def _stamp(unix_time):
    return datetime.fromtimestamp(unix_time, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def decode(payload, key=None, rx_time=None, now=None):
    """Parse a v1 (19 B), v82 (23 B) or v23 (23 B) payload (bytes or hex). 'sig_valid' is None without a key.

    For v1 (no time field) unix_time is the portal receive time, or now if rx_time is omitted.
    """
    payload = _as_bytes(payload)
    fmt = detect_format(payload)
    if fmt == "v23":
        body, sig = payload[:BODY_BYTES], payload[BODY_BYTES:]
        seq, plot_code, dm3 = struct.unpack(">HHH", body[:6])
        la, lo = int.from_bytes(body[6:9], "big"), int.from_bytes(body[9:12], "big")
        (t,) = struct.unpack(">I", body[12:16])
        return {
            "format": fmt, "seq": seq, "plot_code": plot_code, "volume_m3": dm3 / 1000,
            "lat": la / (2 ** 24 - 1) * 180 - 90, "lon": lo / (2 ** 24 - 1) * 360 - 180,
            "unix_time": t, "time_utc": _stamp(t),
            "sig_valid": None if key is None else hmac.compare_digest(_tag(key, body), sig),
            "body_hex": body.hex(), "hex": payload.hex(),
        }
    if fmt == "v1":
        body, sig = payload[:V1_BODY], payload[V1_BODY:]
        version, seq, plot_code, vol, lat_i, lon_i = struct.unpack(">BHHHii", body)
        t = _unix_from_rx(rx_time, now=now)
        mac = hmac.new(key, body, hashlib.sha256).digest()[:V1_SIG] if key is not None else None
        return {
            "format": fmt, "version": version, "seq": seq, "plot_code": plot_code, "volume_m3": vol / 10,
            "lat": lat_i / 1e5, "lon": lon_i / 1e5, "unix_time": t, "time_utc": _stamp(t),
            "demo_position": version == V1_VERSION_DEMO,
            "sig_valid": None if key is None else hmac.compare_digest(mac, sig),
            "body_hex": body.hex(), "hex": payload.hex(),
        }
    # v82
    body, sig = payload[:V82_BODY], payload[V82_BODY:]
    version, seq, plot_code, vol, lat_i, lon_i, t = struct.unpack(">BHHHiiI", body)
    mac = hmac.new(key, body, hashlib.sha256).digest()[:V82_SIG] if key is not None else None
    return {
        "format": fmt, "version": version, "seq": seq, "plot_code": plot_code, "volume_m3": vol / 10,
        "lat": lat_i / 1e5, "lon": lon_i / 1e5, "unix_time": t, "time_utc": _stamp(t),
        "demo_position": True,  # 0x82 keeps the kit's demo lat/lon (no GNSS)
        "sig_valid": None if key is None else hmac.compare_digest(mac, sig),
        "body_hex": body.hex(), "hex": payload.hex(),
    }


def extract_hex(text):
    """Payloads found in pasted text, in order: 23-byte (46 hex) v23/v82, or 19-byte (38 hex) v1 starting 81/01.

    Accepts plain hex, hardware/loadtag_send lines (`LOADEVENT ... hex=`), and the teammate sketch JSON
    `{"tx_attempt":1,"seq":1,"hex":"..."}` from hardware/loadtag_kineis. Repeats are counted once by ingest().
    """
    t = text.strip()
    if re.fullmatch(r"[0-9A-Fa-f:\s]+", t):  # plain hex pasted with spaces/colons between bytes
        t = re.sub(r"[:\s]", "", t)
    found = []
    def add(h):
        h = h.lower()
        if h not in found:
            found.append(h)
    for m in re.finditer(r'"hex"\s*:\s*"([0-9A-Fa-f]{38,46})"', t, re.I):
        add(m.group(1))
    for m in re.finditer(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{46}(?![0-9A-Fa-f])", t):
        add(m.group(0))
    for m in re.finditer(r"(?<![0-9A-Fa-f])(?:81|01)[0-9A-Fa-f]{36}(?![0-9A-Fa-f])", t, re.I):
        add(m.group(0))
    return found


# --- location check --------------------------------------------------------------------------------------------
def distance_to_plot_m(plot, lat, lon):
    """Metres from a point to the plot polygon (0 if inside). Local flat-earth scale, fine below ~10 km."""
    ring = shape(plot["geometry"]).exterior.coords
    lat0, lon0 = ring[0][1], ring[0][0]
    kx, ky = 111_320 * math.cos(math.radians(lat0)), 110_540
    poly = Polygon([((x - lon0) * kx, (y - lat0) * ky) for x, y in ring])
    return poly.distance(Point((lon - lon0) * kx, (lat - lat0) * ky))


def location_check(plot, event, fix=None):
    """Compare the independent Kineis Doppler fix (and the tag's own position) with the plot polygon.

    status: OK (within accuracy + landing margin), FLAG (outside), UNVERIFIED (no independent Doppler fix).
    A tag-reported position is cheap to fake, so without a Doppler fix the result is never OK.
    """
    no_gps = (event.get("demo_position")  # v1 0x81 / v82: kit has no GNSS, lat/lon are a demo claim
              or event.get("version") in (V1_VERSION_DEMO, V82_VERSION)
              or (abs(event["lat"]) < 1e-3 and abs(event["lon"]) < 1e-3))  # v23: 0,0 = no GPS
    tag_d = None if no_gps else distance_to_plot_m(plot, event["lat"], event["lon"])
    if not fix:
        txt = ("no Doppler fix and no GPS position in the payload" if tag_d is None else
               f"no Doppler fix; tag-reported position is {tag_d:,.0f} m from the plot (self-reported)")
        return {"status": "UNVERIFIED", "tag_dist_m": tag_d, "fix_dist_m": None, "tolerance_m": None, "text": txt}
    acc = float(fix.get("accuracy_m") or DOPPLER_ACCURACY_M)
    tol = acc + LANDING_MARGIN_M
    fix_d = distance_to_plot_m(plot, fix["lat"], fix["lon"])
    ok = fix_d <= tol
    txt = (f"Doppler fix is {fix_d:,.0f} m from the plot ({'inside tolerance' if ok else 'OUTSIDE tolerance'} "
           f"{tol:,.0f} m = {acc:,.0f} m accuracy + {LANDING_MARGIN_M:,.0f} m landing margin)")
    if tag_d is not None and tag_d > tol:
        txt += f"; tag-reported position is {tag_d:,.0f} m away"
        ok = False
    return {"status": "OK" if ok else "FLAG", "tag_dist_m": tag_d, "fix_dist_m": fix_d, "tolerance_m": tol,
            "text": txt}


# --- ingest ----------------------------------------------------------------------------------------------------
def ingest(messages, plots, waybills, keys=None):
    """Turn received Kineis messages into wallet withdrawals.

    messages: list of dicts {device, payload (hex or bytes), rx_time (optional), fix (optional:
              {lat, lon, accuracy_m})} in arrival order.
    Returns (rows, new_waybills): one report row per message, and `waybills` extended with one withdrawal per
    accepted NEW event (columns source / flag feed wallet.build_wallet).

    Repeats: the tag sends each event 3-5 times (single-message reliability ~23%). The same (device, seq) with an
    identical body is a DUPLICATE and is ignored; the same (device, seq) with a different body is a CONFLICT and
    is rejected for review (a replay or a counter reset). The first copy that arrives wins.
    Signature or plot errors are REJECTED and never touch the wallet.
    """
    keys = DEVICE_KEYS if keys is None else keys
    by_id = {p["id"]: p for p in plots}
    seen, rows, new = {}, [], []
    for m in messages:
        dev = m.get("device", "?")
        row = {"device": dev, "seq": None, "plot": None, "m3": None, "time_utc": None, "result": "",
               "signature": "", "location": "", "note": "", "hex": ""}
        rows.append(row)
        try:
            fmt = detect_format(m["payload"])
            ev = decode(m["payload"], _key_for(dev, fmt, keys), rx_time=m.get("rx_time"))
        except (ValueError, KeyError) as e:
            row.update(result="REJECTED", note=f"undecodable: {e}")
            continue
        row.update(seq=ev["seq"], m3=ev["volume_m3"], time_utc=ev["time_utc"], hex=ev["hex"],
                   plot=PLOT_CODES.get(ev["plot_code"], f"code {ev['plot_code']}"))
        if _key_for(dev, ev["format"], keys) is None:
            row.update(result="REJECTED", signature="no key", note=f"unknown device {dev}")
            continue
        row["signature"] = "valid" if ev["sig_valid"] else "INVALID"
        if not ev["sig_valid"]:
            row.update(result="REJECTED", note="signature does not match: forged or corrupted")
            continue
        k = (dev, ev["seq"])
        if k in seen:
            same = seen[k] == ev["body_hex"]
            row.update(result="DUPLICATE" if same else "CONFLICT",
                       note="repeat of an event already counted" if same
                       else "same seq, different content: rejected for review")
            continue
        seen[k] = ev["body_hex"]
        plot = by_id.get(PLOT_CODES.get(ev["plot_code"]))
        if plot is None:
            row.update(result="REJECTED", note="unknown plot code")
            continue
        loc = location_check(plot, ev, m.get("fix"))
        d = loc["fix_dist_m"] if loc["fix_dist_m"] is not None else loc["tag_dist_m"]
        row["location"] = f"{loc['status']} ({d:,.0f} m)" if d is not None else loc["status"]
        row["note"] = loc["text"]
        day = datetime.fromtimestamp(ev["unix_time"], timezone.utc).date()
        new.append({"waybill_id": f"K-{dev}-{ev['seq']}", "plot_id": plot["id"], "date": day,
                    "volume_m3": ev["volume_m3"], "species": "n/a", "truck": f"KINEIS {dev} #{ev['seq']}",
                    "buyer": "(not stated by tag)", "synthetic": False, "source": SOURCE_LABEL,
                    "flag": "" if loc["status"] == "OK" else f"location {loc['status'].lower()}: {loc['text']}"})
        row["result"] = "NEW"
    if new:
        waybills = pd.concat([waybills, pd.DataFrame(new)], ignore_index=True)
    return rows, waybills


def wallet_before_after(plot, waybills_before, waybills_after):
    """(entries before, entries after) for one plot."""
    return wallet.build_wallet(plot, waybills_before), wallet.build_wallet(plot, waybills_after)


# --- portal export import (STUB: field names are guesses) -------------------------------------------------------
def parse_portal_export(data, fmt="csv", field_map=None):
    """Read a Kineis portal export (CSV text/bytes or JSON list) into ingest() messages.

    field_map overrides PORTAL_FIELD_MAP. We have not seen a real export, so column names and the
    payload encoding (hex assumed) must be checked against one. Rows without a payload are skipped.
    """
    fm = {**PORTAL_FIELD_MAP, **(field_map or {})}
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig")
    recs = list(csv.DictReader(io.StringIO(data))) if fmt == "csv" else json.loads(data)
    msgs = []
    for r in recs:
        if not r.get(fm["payload"]):
            continue
        msg = {"device": str(r.get(fm["device"], "?")), "payload": str(r[fm["payload"]]),
               "rx_time": r.get(fm["rx_time"])}
        lat, lon = r.get(fm["fix_lat"]), r.get(fm["fix_lon"])
        if lat not in (None, "") and lon not in (None, ""):
            acc = r.get(fm["fix_accuracy_m"])
            msg["fix"] = {"lat": float(lat), "lon": float(lon), "accuracy_m": float(acc) if acc not in (None, "") else None}
        msgs.append(msg)
    return msgs


# --- demo samples ----------------------------------------------------------------------------------------------
def sample_messages(plots):
    """Synthetic demo traffic for plot A (balance left after its waybills): good event x3 repeats, a forged one,
    one whose Doppler fix is 2 km away, and a different event arriving later."""
    key = DEVICE_KEYS["DEMO-TAG-1"]
    a = next(p for p in plots if p["id"] == "A")
    ring = a["geometry"]["coordinates"][0]
    lon0, lat0 = sum(c[0] for c in ring[:-1]) / (len(ring) - 1), sum(c[1] for c in ring[:-1]) / (len(ring) - 1)
    t = int(datetime(2026, 3, 20, 9, 30, tzinfo=timezone.utc).timestamp())
    good = encode(101, 2, 31.5, lat0, lon0, t, key)
    far = encode(102, 2, 29.0, lat0, lon0, t + 3600, key)
    later = encode(103, 2, 30.2, lat0 + 0.0003, lon0 + 0.0004, t + 7200, key)
    forged = bytearray(encode(104, 2, 12.0, lat0, lon0, t + 9000, key))
    forged[5] ^= 0x40  # change the volume after signing
    fix = lambda dlat=0.0004, dlon=0.0003, acc=150.0: {"lat": lat0 + dlat, "lon": lon0 + dlon, "accuracy_m": acc}
    far_fix = {"lat": lat0 + 0.018, "lon": lon0, "accuracy_m": 150.0}  # ~2 km north
    mk = lambda p, f=None: {"device": "DEMO-TAG-1", "payload": p.hex(), "fix": f}
    return [mk(good, fix()), mk(good, fix(-0.0003, 0.0002)), mk(forged, fix()), mk(far, far_fix),
            mk(good, fix(0.0002, -0.0004)), mk(later, fix(0.0005, 0.0001)), mk(later)]


# Constants of the teammate sketch (hardware/loadtag_kineis/loadtag_kineis.ino) used by the v1/v82 samples.
V1_SKETCH_PLOT = 1          # LT1
V1_SKETCH_VOLUME_M3 = 31.2  # VOLUME_DM3x100 = 312
V1_SKETCH_LAT = 54.73160    # DEMO_LAT = 5473160
V1_SKETCH_LON = 23.57520    # DEMO_LON = 2357520


def sample_v1_messages(rx_time="2026-11-28T13:00:00+00:00"):
    """Synthetic v1 traffic: the exact seq=1 payload the teammate sketch prints, then a repeat and a forged copy."""
    key = DEVICE_KEYS["LT-TAG-01"]
    good = encode_v1(1, V1_SKETCH_PLOT, V1_SKETCH_VOLUME_M3, V1_SKETCH_LAT, V1_SKETCH_LON, key)
    forged = bytearray(good); forged[6] ^= 1
    mk = lambda p: {"device": "LT-TAG-01", "payload": p.hex() if isinstance(p, (bytes, bytearray)) else p,
                    "rx_time": rx_time}
    return [mk(good), mk(good), mk(bytes(forged))]


def sample_v82_messages(unix_time=1_780_000_000):
    """Synthetic v82 traffic for the padded 23-byte sketch (same fields as v1 plus a unix time)."""
    key = DEVICE_KEYS["LT-TAG-01"]
    good = encode_v82(1, V1_SKETCH_PLOT, V1_SKETCH_VOLUME_M3, V1_SKETCH_LAT, V1_SKETCH_LON, unix_time, key)
    forged = bytearray(good); forged[6] ^= 1
    mk = lambda p: {"device": "LT-TAG-01", "payload": bytes(p).hex()}
    return [mk(good), mk(good), mk(forged)]


# --- self-test -------------------------------------------------------------------------------------------------
def selftest():
    import ledger
    key = b"k" * 16
    p = encode(65535, 5, 33.123, 54.95123, 23.95234, 1_780_000_000, key)
    assert len(p) == PAYLOAD_BYTES == 23
    d = decode(p, key)
    assert d["sig_valid"] and d["seq"] == 65535 and d["plot_code"] == 5 and abs(d["volume_m3"] - 33.123) < 1e-9
    assert abs(d["lat"] - 54.95123) < 2e-5 and abs(d["lon"] - 23.95234) < 3e-5 and d["unix_time"] == 1_780_000_000
    assert decode(p, b"wrong-key" * 2)["sig_valid"] is False
    bad = bytearray(p); bad[4] ^= 1
    assert decode(bytes(bad), key)["sig_valid"] is False          # any changed body byte breaks the signature
    bad = bytearray(p); bad[-1] ^= 1
    assert decode(bytes(bad), key)["sig_valid"] is False          # and so does a changed signature byte
    for lat, lon in [(-90, -180), (90, 180), (0, 0), (-33.9, 151.2)]:  # resolution ~ metres everywhere
        q = decode(encode(1, 1, 1, lat, lon, 1, key))
        assert distance_m(lat, lon, q["lat"], q["lon"]) < 2.5, (lat, lon)
    for args in [(1 << 16, 1, 1, 0, 0, 1), (1, 1, 66, 0, 0, 1), (1, 1, 1, 91, 0, 1)]:
        try:
            encode(*args, key); raise SystemExit("expected ValueError")
        except ValueError:
            pass
    try:
        decode(b"\0" * 22); raise SystemExit("expected ValueError")
    except ValueError:
        pass
    # ingest: duplicates, forgery, location, wallet effect
    plots, wb = ledger.load_plots(), ledger.load_waybills()
    a = next(x for x in plots if x["id"] == "A")
    rows, wb2 = ingest(sample_messages(plots), plots, wb)
    res = [r["result"] for r in rows]
    assert res == ["NEW", "DUPLICATE", "REJECTED", "NEW", "DUPLICATE", "NEW", "DUPLICATE"], res
    assert rows[2]["signature"] == "INVALID"
    assert "FLAG" in rows[3]["location"] and rows[1]["location"] == "" and rows[5]["location"].startswith("OK")
    before, after = wallet_before_after(a, wb, wb2)
    assert len(after) == len(before) + 3 and wallet.verify(after) is None
    ks = [e for e in after if e.get("source") == SOURCE_LABEL]
    assert len(ks) == 3 and [e["status"] for e in ks] == ["OK", "YELLOW", "OK"], [e["status"] for e in ks]
    assert round(before[-1]["balance"] - after[-1]["balance"], 1) == round(31.5 + 29.0 + 30.2, 1)
    assert wallet.verify(before) is None
    log = ("{\"hello\":\"LoadTag send\"}\nLOADEVENT seq=1 plot=2 dm3=31500 time=1780000000 hex=000100027B0C8000008000006A18A5003E11F1D1BADDC6\n"
           "TX 1/3 ok +TX=0,0001 hex=000100027B0C8000008000006A18A5003E11F1D1BADDC6\nKIM1 off\n")
    assert extract_hex(log) == ["000100027b0c8000008000006a18a5003e11f1d1baddc6"]  # repeats of the same hex are listed once; ingest also counts them once
    assert extract_hex("00 01 00 02 7B 0C 80 00 00 80 00 00 6A 18 A5 00 3E 11 F1 D1 BA DD C6") == extract_hex(log)[:1]
    assert extract_hex("nothing here") == []
    nogps = decode(encode(1, 2, 31.5, 0.0, 0.0, 1_780_000_000, key))   # LoadTag without GPS: lat/lon = 0
    a2 = next(x for x in ledger.load_plots() if x["id"] == "A")
    ring = a2["geometry"]["coordinates"][0]
    near = {"lat": ring[0][1] + 0.0003, "lon": ring[0][0], "accuracy_m": 150.0}
    assert location_check(a2, nogps, near)["status"] == "OK" and location_check(a2, nogps)["status"] == "UNVERIFIED"
    nofix = ingest([{"device": "DEMO-TAG-1", "payload": sample_messages(plots)[5]["payload"]}], plots, wb)
    assert nofix[0][0]["location"].startswith("UNVERIFIED") and nofix[1].iloc[-1]["flag"].startswith("location unverified")
    # conflict: same seq, different body
    k = DEVICE_KEYS["DEMO-TAG-1"]
    m1 = {"device": "DEMO-TAG-1", "payload": encode(7, 2, 10, 54.95, 23.95, 1_770_000_000, k)}
    m2 = {"device": "DEMO-TAG-1", "payload": encode(7, 2, 11, 54.95, 23.95, 1_770_000_000, k)}
    assert [r["result"] for r in ingest([m1, m2], plots, wb)[0]] == ["NEW", "CONFLICT"]
    # portal export stub with default and remapped columns
    good_hex = sample_messages(plots)[0]["payload"]
    csv_txt = f"deviceId,payload,timestamp,latitude,longitude,locationAccuracy\nDEMO-TAG-1,{good_hex},2026-03-20T10:15:00Z,54.9514,23.9523,150\n"
    msgs = parse_portal_export(csv_txt)
    assert msgs[0]["fix"]["accuracy_m"] == 150.0 and ingest(msgs, plots, wb)[0][0]["result"] == "NEW"
    js = json.dumps([{"id": "DEMO-TAG-1", "data": good_hex}])
    assert parse_portal_export(js, "json", {"device": "id", "payload": "data"})[0]["device"] == "DEMO-TAG-1"

    # --- teammate v1 (19-byte) and v82 (23-byte) -------------------------------------------------------------
    # Port of hardware/loadtag_kineis/loadtag_kineis.ino buildPayload() for seq=1, faithfully:
    #   payload[0]=0x81; put16(seq=1), put16(plot=1), put16(volume=312), put32(lat=5473160), put32(lon=2357520);
    #   SHA256 sha; sha.resetHMAC(DEVICE_KEY, sizeof(DEVICE_KEY)-1); sha.update(payload, 15);
    #   sha.finalizeHMAC(DEVICE_KEY, sizeof(DEVICE_KEY)-1, mac, 32); memcpy(payload+15, mac, 4);
    # The rweather Arduino Crypto HMAC is standard RFC 2104: formatHMACKey() calls reset() before the outer pad,
    # and sizeof(DEVICE_KEY)-1 excludes the trailing C NUL, so hmac.HMAC-SHA256(key, body) matches the sketch.
    v1_key = DEVICE_KEYS["LT-TAG-01"]
    body = struct.pack(">BHHHii", 0x81, 1, 1, 312, 5473160, 2357520)
    assert len(body) == 15
    want = body + hmac.new(v1_key, body, hashlib.sha256).digest()[:4]
    got = encode_v1(1, 1, 31.2, 54.73160, 23.57520, v1_key)
    assert got == want and got.hex().upper() == V1_SEQ1_HEX, (got.hex().upper(), V1_SEQ1_HEX)
    d = decode(V1_SEQ1_HEX, v1_key, rx_time="2026-11-28T13:00:00Z")
    assert d["format"] == "v1" and d["sig_valid"] and d["seq"] == 1 and d["plot_code"] == 1
    assert d["volume_m3"] == 31.2 and d["lat"] == 54.73160 and d["lon"] == 23.57520
    assert d["unix_time"] == int(datetime(2026, 11, 28, 13, 0, tzinfo=timezone.utc).timestamp())
    assert d["demo_position"] is True
    # a wrong key, or a flipped body byte, fails the tag
    assert decode(V1_SEQ1_HEX, b"wrong-key")["sig_valid"] is False
    bad = bytearray(want); bad[5] ^= 1
    assert decode(bytes(bad), v1_key)["sig_valid"] is False
    # pasted by hand (no rx_time): time is 'now'
    frozen = datetime(2026, 11, 28, 14, 0, tzinfo=timezone.utc)
    assert decode(V1_SEQ1_HEX, v1_key, now=frozen)["unix_time"] == int(frozen.timestamp())
    # teammate serial JSON (38-char hex); repeats counted once
    v1_log = ('{"hello":"LoadTag Kineis, press button to transmit"}\n'
              '{"tx_attempt":1,"seq":1,"hex":"' + V1_SEQ1_HEX + '"}\n'
              '  <- +TX=0,' + V1_SEQ1_HEX + '\n'
              '{"tx_done":true,"left":4,"total":1}\n'
              '{"tx_attempt":2,"seq":1,"hex":"' + V1_SEQ1_HEX + '"}\n')
    hx = extract_hex(v1_log)
    assert hx == [V1_SEQ1_HEX.lower()]  # unique; the two JSON lines and the +TX line are the same event
    rows, wb_v1 = ingest(sample_v1_messages(), plots, wb)
    assert [r["result"] for r in rows] == ["NEW", "DUPLICATE", "REJECTED"]
    assert rows[0]["plot"] == "LT1" and rows[0]["m3"] == 31.2
    # no Doppler: demo position is not treated as a GPS witness
    assert rows[0]["location"] == "UNVERIFIED"
    lt1 = next(x for x in plots if x["id"] == "LT1")
    _, wb_v1b = ingest(sample_v1_messages(), plots, wb)
    before_lt, after_lt = wallet_before_after(lt1, wb, wb_v1b)
    assert len(after_lt) == len(before_lt) + 1 and wallet.verify(after_lt) is None
    added = [e for e in after_lt if e.get("source") == SOURCE_LABEL]
    assert len(added) == 1 and added[0]["m3"] == 31.2

    # v82: 23 bytes, time in the payload, HMAC over bytes 0..18
    t82 = 1_780_000_000
    body82 = struct.pack(">BHHHiiI", 0x82, 1, 1, 312, 5473160, 2357520, t82)
    want82 = body82 + hmac.new(v1_key, body82, hashlib.sha256).digest()[:4]
    got82 = encode_v82(1, 1, 31.2, 54.73160, 23.57520, t82, v1_key)
    assert got82 == want82 and len(got82) == 23 and detect_format(got82) == "v82"
    d82 = decode(got82, v1_key)
    assert d82["sig_valid"] and d82["format"] == "v82" and d82["unix_time"] == t82 and d82["volume_m3"] == 31.2
    assert d82["plot_code"] == 1 and d82["demo_position"] is True
    bad = bytearray(got82); bad[-1] ^= 1
    assert decode(bytes(bad), v1_key)["sig_valid"] is False
    rows82, _ = ingest(sample_v82_messages(t82), plots, wb)
    assert [r["result"] for r in rows82] == ["NEW", "DUPLICATE", "REJECTED"]
    assert rows82[0]["plot"] == "LT1" and rows82[0]["time_utc"] == _stamp(t82)
    v82_log = '{"tx_attempt":1,"seq":1,"hex":"' + got82.hex().upper() + '"}\n'
    assert extract_hex(v82_log) == [got82.hex()]
    # auto-detect does not confuse v23 with v82 (v23 starts with seq, not 0x82)
    assert detect_format(encode(1, 2, 31.5, 0, 0, t82, k)) == "v23"
    print("kineis selftest OK: codec, signature, duplicates, conflict, location, wallet chain, export stub, v1, v82")


def distance_m(lat1, lon1, lat2, lon2):
    return math.hypot((lon2 - lon1) * 111_320 * math.cos(math.radians((lat1 + lat2) / 2)), (lat2 - lat1) * 110_540)


if __name__ == "__main__":
    selftest()
