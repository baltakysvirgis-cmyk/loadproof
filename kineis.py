"""Kineis load events: a 23-byte satellite message that becomes a sensor-verified wood-wallet withdrawal.

"Copernicus sees the cut. Kineis hears the load."

Kineis KIM1 carries 23 bytes of payload per message (31 at most; single-message delivery is only ~23%, latency
~45 min, Doppler location ~150 m). One load event fits in 23 bytes, big-endian:

  bytes  0-1   seq        u16   per-device counter; every repeat of the same event carries the SAME seq
  bytes  2-3   plot       u16   plot code (PLOT_CODES below maps it to a wallet plot id)
  bytes  4-5   volume     u16   dm3 (1 m3 = 1000 dm3; max 65.5 m3 per event, a truck carries ~33 m3)
  bytes  6-8   lat        u24   (lat + 90)  / 180 x 2^24 - 1   -> ~1.2 m resolution
  bytes  9-11  lon        u24   (lon + 180) / 360 x 2^24 - 1   -> ~2.4 m resolution at the equator
  bytes 12-15  time       u32   unix seconds (tag clock)
  bytes 16-22  signature  7 B   HMAC-SHA256(device key, bytes 0-15) truncated to 56 bits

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
DEVICE_KEYS = {"DEMO-TAG-1": b"loadproof-demo-key-1"}  # device id -> secret. DEMO ONLY, replace with real keys.
PLOT_CODES = {1: "LT1", 2: "A", 3: "B", 4: "C", 5: "D"}  # u16 plot code -> plot id in data/plots.json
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


def decode(payload, key=None):
    """Parse 23 bytes (or hex string). Returns a dict; 'sig_valid' is None when no key is given."""
    if isinstance(payload, str):
        payload = bytes.fromhex(payload.strip().replace(" ", "").replace(":", ""))
    if len(payload) != PAYLOAD_BYTES:
        raise ValueError(f"payload is {len(payload)} bytes, expected {PAYLOAD_BYTES}")
    body, sig = payload[:BODY_BYTES], payload[BODY_BYTES:]
    seq, plot_code, dm3 = struct.unpack(">HHH", body[:6])
    la, lo = int.from_bytes(body[6:9], "big"), int.from_bytes(body[9:12], "big")
    (t,) = struct.unpack(">I", body[12:16])
    return {
        "seq": seq, "plot_code": plot_code, "volume_m3": dm3 / 1000,
        "lat": la / (2 ** 24 - 1) * 180 - 90, "lon": lo / (2 ** 24 - 1) * 360 - 180,
        "unix_time": t, "time_utc": datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "sig_valid": None if key is None else hmac.compare_digest(_tag(key, body), sig),
        "body_hex": body.hex(), "hex": payload.hex(),
    }


def extract_hex(text):
    """All 23-byte (46 hex digit) payloads found in pasted text, in order. Accepts the plain hex or the serial log
    of hardware/loadtag_send ("LOADEVENT seq=.. hex=<46 hex>", "TX 1/3 ok .. hex=<46 hex>"): the repeats it prints
    are the same event, and ingest() counts them once."""
    t = text.strip()
    if re.fullmatch(r"[0-9A-Fa-f:\s]+", t):  # plain hex pasted with spaces/colons between bytes
        t = re.sub(r"[:\s]", "", t)
    return [m.group(0).lower() for m in re.finditer(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{46}(?![0-9A-Fa-f])", t)]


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
    no_gps = abs(event["lat"]) < 1e-3 and abs(event["lon"]) < 1e-3  # 0,0 = tag without GPS (LoadTag default)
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
            ev = decode(m["payload"], keys.get(dev))
        except (ValueError, KeyError) as e:
            row.update(result="REJECTED", note=f"undecodable: {e}")
            continue
        row.update(seq=ev["seq"], m3=ev["volume_m3"], time_utc=ev["time_utc"], hex=ev["hex"],
                   plot=PLOT_CODES.get(ev["plot_code"], f"code {ev['plot_code']}"))
        if dev not in keys:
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
    assert extract_hex(log) == ["000100027b0c8000008000006a18a5003e11f1d1baddc6"] * 2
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
    print("kineis selftest OK: codec, signature, duplicates, conflict, location, wallet chain, export stub")


def distance_m(lat1, lon1, lat2, lon2):
    return math.hypot((lon2 - lon1) * 111_320 * math.cos(math.radians((lat1 + lat2) / 2)), (lat2 - lat1) * 110_540)


if __name__ == "__main__":
    selftest()
