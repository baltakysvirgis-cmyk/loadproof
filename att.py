"""Stub: pull Kinéis / Verhaert Connect messages out of AllThingsTalk asset states.

The kit lands on Verhaert Connect, which is AllThingsTalk. After the ABCL decoder
(hardware/loadtag_kineis/abcl_decoder_v82.json) has written version/seq/plot/volume/lat/lon/time/tag
assets, this module reads their current state and (when complete) turns them into a kineis.ingest()
message. It does not send anything.

Auth and URLs (do not log the token):
  ATT_TOKEN   Bearer token (device or ground token)
  ATT_DEVICE  AllThingsTalk device id
  ATT_BASE    API host, default https://api.allthingstalk.io
              Verhaert Connect may use a different base; set ATT_BASE if so.

Sources:
  https://docs.allthingstalk.com/developers/api/authentication/
  https://docs.allthingstalk.com/developers/api/get-started/
  https://docs.allthingstalk.com/developers/api/get-started/first-device/
    GET  {base}/device/{id}
    GET  {base}/device/{id}/assets
    GET  {base}/device/{id}/asset/{name}/state
    Authorization: Bearer {token}
  MQTT (not implemented here): host api.allthingstalk.io, topic device/{id}/asset/{name}/state
"""
import json
import os
import urllib.error
import urllib.request

DEFAULT_BASE = "https://api.allthingstalk.io"
V82_ASSETS = ("version", "seq", "plot", "volume", "lat", "lon", "time", "tag")


def _cfg(device_id=None, token=None, base=None):
    return (
        device_id or os.environ.get("ATT_DEVICE") or "",
        token or os.environ.get("ATT_TOKEN") or "",
        (base or os.environ.get("ATT_BASE") or DEFAULT_BASE).rstrip("/"),
    )


def _get(url, token, timeout=15):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def asset_state_url(device_id, asset, base=DEFAULT_BASE):
    return f"{base.rstrip('/')}/device/{device_id}/asset/{asset}/state"


def fetch_asset_states(device_id=None, token=None, base=None, assets=V82_ASSETS):
    """Return {asset_name: state_body} for each requested asset. Missing assets are omitted.

    state_body is the AllThingsTalk JSON, typically {"value": ..., "at": "ISO-8601"}.
    """
    device_id, token, base = _cfg(device_id, token, base)
    if not device_id or not token:
        raise RuntimeError("set ATT_DEVICE and ATT_TOKEN (or pass device_id and token)")
    out = {}
    for name in assets:
        try:
            out[name] = _get(asset_state_url(device_id, name, base), token)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                continue
            raise
    return out


def states_to_message(states, device="LT-TAG-01"):
    """If seq, plot, volume, lat, lon, time, tag are all present, rebuild a v82 hex payload as an ingest message.

    The HMAC is taken from the `tag` asset (hex); kineis.ingest() re-verifies it. Returns None if a field is missing.
    This is a convenience for a snapshot of current asset states, not a historical feed.
    """
    val = lambda k: (states.get(k) or {}).get("value")
    need = ("seq", "plot", "volume", "lat", "lon", "time", "tag")
    if any(val(k) in (None, "") for k in need):
        return None
    import kineis
    # `time` may be a unix int or an ISO string (ABCL type datetime).
    t = val("time")
    unix = kineis._unix_from_rx(t)
    body = kineis.encode_v82(int(val("seq")), int(val("plot")), float(val("volume")),
                             float(val("lat")), float(val("lon")), unix, b"\0")  # placeholder key
    tag = bytes.fromhex(str(val("tag")).strip())
    if len(tag) != 4:
        return None
    payload = body[:19] + tag  # replace the placeholder HMAC with the one AllThingsTalk stored
    at = (states.get("time") or {}).get("at") or (states.get("seq") or {}).get("at")
    return {"device": device, "payload": payload.hex(), "rx_time": at}


def fetch_messages(device_id=None, token=None, base=None, device="LT-TAG-01"):
    """One-shot: read current v82 asset states and return a 0-or-1 list of ingest messages."""
    states = fetch_asset_states(device_id, token, base)
    msg = states_to_message(states, device=device)
    return [msg] if msg else []


if __name__ == "__main__":
    # Offline self-check of URL building and state-to-payload mapping (no network).
    import kineis
    assert asset_state_url("dev1", "seq") == "https://api.allthingstalk.io/device/dev1/asset/seq/state"
    key = kineis.DEVICE_KEYS["LT-TAG-01"]
    raw = kineis.encode_v82(1, 1, 31.2, 54.73160, 23.57520, 1_780_000_000, key)
    ev = kineis.decode(raw, key)
    states = {
        "version": {"value": 0x82},
        "seq": {"value": ev["seq"], "at": "2026-11-28T13:00:00Z"},
        "plot": {"value": ev["plot_code"]},
        "volume": {"value": ev["volume_m3"]},
        "lat": {"value": ev["lat"]},
        "lon": {"value": ev["lon"]},
        "time": {"value": ev["unix_time"], "at": "2026-11-28T13:00:00Z"},
        "tag": {"value": ev["hex"][-8:]},  # last 4 bytes as hex
    }
    msg = states_to_message(states)
    assert msg and kineis.decode(msg["payload"], key)["sig_valid"]
    assert kineis.decode(msg["payload"], key)["seq"] == 1
    print("att stub self-check OK (no network)")
    device, token, base = _cfg()
    if device and token:
        print("ATT_DEVICE is set; not fetching in this self-check.")
    else:
        print("ATT_DEVICE / ATT_TOKEN not set: live fetch skipped.")
