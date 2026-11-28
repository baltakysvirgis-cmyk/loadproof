"""Forest OS step 2 (proposal): ground-node payload v0x83 for the Kineis sensor network. NOT flashed, NOT in any firmware.

The current Grove kit measures air temperature and humidity only. Soil temperature and soil moisture need probes that are
NOT in the kit: they are roadmap / bill of materials. Missing fields are sent as the sentinel below.

v83 layout, exactly 23 bytes (Kineis / Verhaert Connect need 23), big endian, same tail as v82 (unix time at 15-18,
4-byte HMAC-SHA256 over bytes 0..18):
  0      version 0x83
  1-2    node id            u16
  3-4    seq                u16
  5-6    soil temp 10 cm    i16  0.01 C   (0x8000 = not measured)
  7-8    soil temp 20 cm    i16  0.01 C   (0x8000 = not measured)
  9-10   soil moisture      u16  0.01 % volumetric water content (0xFFFF = not measured)
  11-12  air temp           i16  0.01 C   (0x8000 = not measured)
  13     air humidity       u8   0.5 %    (0xFF = not measured)
  14     battery            u8   20 mV    (0 .. 5.1 V)
  15-18  unix time          u32
  19-22  HMAC-SHA256(key, bytes 0..18)[:4]
Demo keys are public (DEMO ONLY). 4-byte MAC = 1 in 4.3 billion forgery chance per try, enough for a demo, replace for production.
"""
import hmac
import hashlib
import struct
from datetime import datetime, timezone

VERSION = 0x83
LENGTH = 23
SIG = 4
NA_I16, NA_U16, NA_U8 = -32768, 0xFFFF, 0xFF
NODE_KEYS = {1: b"loadproof-demo-key-GN-0001"}  # DEMO ONLY
NODE_NAMES = {1: "GN-0001 (demo ground node)"}


def _tag(key, body):
    return hmac.new(key, body, hashlib.sha256).digest()[:SIG]


def _i16(v, scale):
    return NA_I16 if v is None else max(-32767, min(32767, round(v * scale)))


def encode(node, seq, unix_time, key, soil10=None, soil20=None, moisture_pct=None, air=None, humidity=None, battery_v=None):
    """Return 23 bytes. Any measurement may be None (sent as the not-measured sentinel)."""
    mo = NA_U16 if moisture_pct is None else max(0, min(10000, round(moisture_pct * 100)))
    hu = NA_U8 if humidity is None else max(0, min(200, round(humidity * 2)))
    ba = 0 if battery_v is None else max(0, min(255, round(battery_v * 1000 / 20)))
    body = struct.pack(">BHHhhHhBBI", VERSION, node & 0xFFFF, seq & 0xFFFF, _i16(soil10, 100), _i16(soil20, 100), mo,
                       _i16(air, 100), hu, ba, int(unix_time))
    assert len(body) == LENGTH - SIG
    return body + _tag(key, body)


def decode(payload, key=None):
    """Decode 23 bytes (bytes or hex). Returns dict; sig_valid is None when no key is given."""
    if isinstance(payload, str):
        payload = bytes.fromhex(payload.strip().replace(" ", "").removeprefix("0x"))
    if len(payload) != LENGTH or payload[0] != VERSION:
        raise ValueError(f"not a v83 payload (need {LENGTH} bytes starting 0x83, got {len(payload)} bytes, first 0x{payload[:1].hex()})")
    body, sig = payload[:LENGTH - SIG], payload[LENGTH - SIG:]
    _, node, seq, s10, s20, mo, air, hu, ba, ts = struct.unpack(">BHHhhHhBBI", body)
    return {
        "format": "v83", "node": node, "seq": seq,
        "soil10_c": None if s10 == NA_I16 else s10 / 100, "soil20_c": None if s20 == NA_I16 else s20 / 100,
        "moisture_pct": None if mo == NA_U16 else mo / 100, "air_c": None if air == NA_I16 else air / 100,
        "humidity": None if hu == NA_U8 else hu / 2, "battery_v": ba * 20 / 1000, "unix": ts,
        "time": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(),
        "sig_valid": None if key is None else hmac.compare_digest(_tag(key, body), sig), "hex": payload.hex(),
    }


def to_harvest_sensor(rd):
    """Map a decoded reading to the harvest-window sensor dict (soil_c overrides today's soil temperature, moisture_vwc the model moisture).

    Depth caveat: the model soil layer is 0-7 cm, the probe reads 10 cm, so the 10 cm value is used as the closest and slightly damped proxy.
    """
    return {"air_c": rd["air_c"], "humidity": rd["humidity"], "soil_c": rd["soil10_c"],
            "moisture_vwc": None if rd["moisture_pct"] is None else rd["moisture_pct"] / 100,
            "label": f"ground node {rd['node']} seq {rd['seq']} (v83, sig {'OK' if rd['sig_valid'] else 'unchecked/BAD'})"}


# Labelled samples. NOT measurements.
SAMPLE_FULL = dict(soil10=-1.8, soil20=-0.4, moisture_pct=33.0, air=-5.5, humidity=90.0, battery_v=3.62)   # a node WITH soil probes (roadmap)
SAMPLE_KIT = dict(soil10=None, soil20=None, moisture_pct=None, air=-2.5, humidity=88.0, battery_v=3.9)    # today's kit: air only


def selftest():
    key = NODE_KEYS[1]
    p = encode(1, 7, 1_780_000_000, key, **SAMPLE_FULL)
    assert len(p) == 23 and p[0] == 0x83
    d = decode(p, key)
    assert d["sig_valid"] and d["node"] == 1 and d["seq"] == 7 and d["unix"] == 1_780_000_000
    assert d["soil10_c"] == -1.8 and d["soil20_c"] == -0.4 and d["moisture_pct"] == 33.0
    assert d["air_c"] == -5.5 and d["humidity"] == 90.0 and abs(d["battery_v"] - 3.62) < 0.011
    k = decode(encode(1, 8, 1_780_000_001, key, **SAMPLE_KIT), key)
    assert k["soil10_c"] is None and k["moisture_pct"] is None and k["air_c"] == -2.5 and k["sig_valid"]
    assert decode(p, b"wrong key")["sig_valid"] is False
    bad = bytearray(p); bad[5] ^= 1
    assert decode(bytes(bad), key)["sig_valid"] is False                  # tamper detection
    assert decode(p.hex(), key)["hex"] == p.hex()
    # rounding of negatives and extremes
    e = decode(encode(65535, 65535, 4_000_000_000, key, soil10=-40.0, soil20=40.0, moisture_pct=100.0, air=-50.0, humidity=100.0, battery_v=5.1), key)
    assert e["soil10_c"] == -40.0 and e["moisture_pct"] == 100.0 and e["air_c"] == -50.0 and e["humidity"] == 100.0 and e["node"] == 65535
    for bad_in in (p[:22], b"\x82" + p[1:]):
        try:
            decode(bad_in)
            raise AssertionError("should reject")
        except ValueError:
            pass
    # golden vector so the decoder JSON / future firmware can be checked byte by byte
    gold = encode(1, 7, 1_780_000_000, key, **SAMPLE_FULL).hex()
    assert gold == GOLDEN, gold
    import json
    from pathlib import Path
    jp = Path(__file__).parent / "hardware" / "loadtag_kineis" / "abcl_decoder_v83.json"
    if jp.exists():                                   # mini ABCL interpreter: the JSON offsets must reproduce the Python decode
        dec, got = json.loads(jp.read_text(encoding="utf-8")), {}
        raw = bytes.fromhex(gold)

        def rd(v):
            b = raw[v["byte"]:v["byte"] + v["bytelength"]]
            if v["type"] == "hexstring":
                return b.hex()
            x = int.from_bytes(b, "big", signed=v.get("signed", True) if v["type"] == "integer" else False)
            return eval(v["calculation"].replace("val", repr(x)), {}, {}) if "calculation" in v else x
        for e in dec["sense"]:
            if "asset" in e:
                got[e["asset"]] = rd(e["value"])
            else:
                for c in e["on"]:
                    if c["case"] == got["version"]:
                        got.update({d["asset"]: rd(d["value"]) for d in c["do"]})
        ref = decode(gold)
        assert (got["soil_temp_10cm"], got["soil_temp_20cm"], got["soil_moisture"], got["air_temp"], got["humidity"], got["time"], got["tag"]) == \
            (ref["soil10_c"], ref["soil20_c"], ref["moisture_pct"], ref["air_c"], ref["humidity"], ref["unix"], gold[-8:])
        assert got["battery_mv"] == 3620 and got["node"] == 1 and got["seq"] == 7
    print("sensornet selftest OK: round trip, missing fields, HMAC valid/invalid/tamper, bounds, golden vector", gold)


GOLDEN = "8300010007ff4cffd80ce4fddab4b56a18a50049f8d837"  # checked independently with openssl HMAC-SHA256


if __name__ == "__main__":
    import sys
    if GOLDEN == "":
        print(encode(1, 7, 1_780_000_000, NODE_KEYS[1], **SAMPLE_FULL).hex())
        sys.exit(0)
    selftest()
