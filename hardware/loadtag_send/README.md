# loadtag_send: button -> signed 23-byte load event -> Kinéis KIM1

Seeed Grove Beginner Kit (Arduino Uno) + Kinéis KIM1 shield. Press the button (D6): the sketch builds the same 23 bytes
as `kineis.py encode()`, shows them on the OLED, prints `LOADEVENT ... hex=<46 hex>` on USB serial (115200) and sends
`AT+TX=<hex>` 3 times, 65 s apart (the KIM1 manual: never below 60 s). Paste the serial output into the
**Kinéis load events -> Paste from serial** box of the LoadProof app.

- Arduino IDE: install library **U8g2**, board "Arduino Uno", open `loadtag_send.ino` (needs `loadtag_codec.h` beside it).
- Edit the `#define`s at the top: `PLOT_CODE` (2 = plot A), `LOAD_DM3`, `REPEATS`, `SPACING_S`.
- No GPS, no clock: lat/lon = 0,0 (the server then relies on the Kinéis Doppler fix). Time starts at the compile time;
  set it exactly by sending `T<unix seconds>` in the serial monitor within 5 s of reset.
- seq is kept in EEPROM (address 0 = 0xA5 marker, 1-2 = seq). Erasing the EEPROM restarts seq at 1.
- Only documented KIM1 commands are used: `AT+ID=?` and `AT+TX=`. Sources are listed in the header of the `.ino`.

Tests live in `hardware/loadtag_send_tests/` (kept outside this folder because the Arduino IDE compiles every .c/.cpp next to the sketch). Run from the repo, no hardware needed:
- `python hardware/loadtag_send_tests/test_codec.py`: the same `loadtag_codec.h` compiled on the PC must equal `kineis.encode()` for 2000+ events.
- `sh hardware/loadtag_send_tests/test_avr.sh`: the same header on a simulated ATmega328P (simavr) for 6 events.
