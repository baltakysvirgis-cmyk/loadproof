# loadtag_kineis (the kit sketch)

This is the sketch that already runs on the team's Seeed Grove + Kinéis KIM1 kit (firmware KIM1_V2.1, 9600 baud).
Do not replace it with `hardware/loadtag_send`. The 0x82 change here is a **proposed** patch: 23-byte payload
(required by Kinéis / Verhaert Connect), unix time in bytes 15–18, HMAC over bytes 0–18.

- Flash only after the team agrees. Install the Arduino **Crypto** library (rweather) and **U8g2**.
- After reset, send `T<unix seconds>` in the serial monitor (115200) to set the clock, then press the button.
- Paste the serial JSON (`{"tx_attempt":1,"seq":1,"hex":"..."}`) into the LoadProof **Kinéis load events** tab.
- AllThingsTalk / Verhaert Connect: paste `abcl_decoder_v82.json` as the device decoder and create the assets it names
  (`version`, `seq`, `plot`, `volume`, `lat`, `lon`, `time`, `tag`). ABCL syntax:
  https://docs.allthingstalk.com/developers/custom-payload-conversion/
- Optional: `ATT_TOKEN` + `ATT_DEVICE` (+ `ATT_BASE` if not api.allthingstalk.io) with `python att.py` / `att.fetch_messages()`.
