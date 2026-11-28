// LoadTag step 3: press the button -> one signed 23-byte LOAD EVENT -> sent to Kineis satellites 3 times.
// Seeed Grove Beginner Kit (Arduino Uno) + Kineis KIM1 shield. Same bytes as kineis.py encode() (see loadtag_codec.h).
//
// What it does on a button press (D6):
//   1. seq = seq + 1 (kept in EEPROM, survives power loss), builds the 23-byte payload, signs it (HMAC-SHA256, 7 bytes)
//   2. shows seq / volume / hex on the OLED and prints it on USB serial (115200):  LOADEVENT hex=<46 hex chars>
//      -> paste that line (or the whole log) into the "Kineis load events" tab of the LoadProof app
//   3. powers the KIM1 on, sends AT+TX=<hex> REPEATS times, SPACING_S seconds apart, then powers it off.
//      The same payload is repeated on purpose: one message arrives only ~23% of the time, and the server counts
//      repeats of the same (device, seq) once.
//
// KIM1 interface: ONLY documented commands are used, AT+ID=? and AT+TX=<hex>. Sources:
//   [A] Kineis ArduinoKim library (official, MIT): https://github.com/Kineis/ArduinoKim  (src/KIM.h, src/KIM.cpp,
//       examples/Example_KIM). Uno shield v2 pins: ON/OFF = D4 (HIGH = on), module RX = D7, module TX = D8
//       (SoftwareSerial(RX_KIM=7, TX_KIM=8)); commands end with <CR>; baud 4800 8N1; on power-up the module sends a
//       serial-number line; AT+TX=<hex> is acknowledged with a "+TX..." line (the library checks response[2]=='X').
//   [B] KIM1 Integration manual v2.4 (Kineis, KINEIS-NT-19-0018, 14/06/2023), section 3 "UART Communication" and
//       3.3.3.c "TX": https://fccid.ai/m/2f9887da07a2a763d9a13368391c4c6178019d2a4ffa4982e142de0fd623656b_optim.pdf
//       and the KIM1 product sheet https://www.argos-system.org/wp-content/uploads/2023/01/KIM1-Module-Kineis-Product-Sheet.pdf
//       - UART 9600 baud 8N1 (the manual says 9600; the older library says 4800: this sketch tries 4800 then 9600)
//       - AT+ID=? -> +ID=<7 hex digits>;  AT+TX=<data> -> +TX=0,<data> after the transmission; errors: +ERROR=<n>
//       - data is a hex string; 23 bytes (184 bits) is a valid length in both Raw and Kineis standard format, so
//         nothing is padded or truncated
//       - never transmit twice within 60 seconds; init the UART before KIM1 power-on and de-init after power-off
//   Also used: our own probe sketch hardware/kim_probe (D3 = user wake-up on newer firmware is NOT used here).
// No transmit parameters (AT+PWR, AT+AFMT, ...) are changed: factory defaults are used, nothing is saved to flash.
//
// No GPS and no real-time clock on this kit:
//   * lat/lon = 0,0 (TAG_LAT_E6/TAG_LON_E6): the server relies on the Kineis Doppler fix for the location check.
//   * time: starts from the compile time (assuming BUILD_UTC_OFFSET_H) and counts millis(). Set it exactly over USB
//     serial by sending  T<unix seconds>  (e.g. T1780000000) within 5 s of reset or any time while idle.
//     A reset loses the clock and falls back to compile time.
//
// Demo key is public (same as kineis.py DEVICE_KEYS["DEMO-TAG-1"]). Replace it on both sides for real use.
#include <EEPROM.h>
#include <SoftwareSerial.h>
#include <Wire.h>
#include <U8x8lib.h>
#include "loadtag_codec.h"

// ---- configuration ---------------------------------------------------------------------------------------------
#define PLOT_CODE 2                // kineis.PLOT_CODES: 1=LT1 2=A 3=B 4=C 5=D
#define LOAD_DM3 31500UL           // volume of the load in dm3 (31.5 m3), max 65535
#define TAG_LAT_E6 0L              // micro-degrees; 0,0 = "no GPS, use the Doppler fix"
#define TAG_LON_E6 0L
#define REPEATS 3                  // 3-5 copies of the same event
#define SPACING_S 65UL             // seconds between copies; the KIM1 manual says never below 60 s
#define BUILD_UTC_OFFSET_H 2       // PC time zone when compiling (Vilnius winter = UTC+2)
#define TX_TIMEOUT_MS 15000UL      // wait for the +TX line (a message lasts ~1 s on air)
static const uint8_t KEY[] = "loadproof-demo-key-1";

// ---- hardware (Grove Beginner Kit + KIM1 shield v2, see [A]) -----------------------------------------------------
const int KIM_ON = 4, KIM_RX = 7, KIM_TX = 8, BUTTON_PIN = 6;   // D4 is also the kit's red LED: on while KIM1 is on
const int EE_MAGIC_ADDR = 0, EE_SEQ_ADDR = 1;                    // EEPROM: 0xA5, then seq u16
SoftwareSerial kim(KIM_RX, KIM_TX);
U8X8_SSD1306_128X64_NONAME_HW_I2C oled(U8X8_PIN_NONE);

uint16_t seq = 0;
uint32_t clockBase = 0, clockAtMs = 0;   // unix time = clockBase + (millis() - clockAtMs) / 1000
char eventHex[2 * LT_PAYLOAD_BYTES + 1];

// ---- compile time -> unix seconds (UTC) --------------------------------------------------------------------------
uint32_t buildUnix() {
  static const char mon[] PROGMEM = "JanFebMarAprMayJunJulAugSepOctNovDec";
  const char *d = __DATE__, *t = __TIME__;                       // "Nov 28 2026", "15:30:00"
  int m = 1;
  while (m < 12 && strncmp_P(d, mon + 3 * (m - 1), 3) != 0) m++;
  int day = (d[4] == ' ' ? 0 : d[4] - '0') * 10 + (d[5] - '0');
  int y = atoi(d + 7);
  int hh = atoi(t), mi = atoi(t + 3), ss = atoi(t + 6);
  y -= m <= 2;                                                   // days since 1970-01-01 (Howard Hinnant's algorithm)
  long era = y / 400, yoe = y - era * 400;
  long doy = (153L * (m + (m > 2 ? -3 : 9)) + 2) / 5 + day - 1;
  long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  long days = era * 146097L + doe - 719468L;
  return (uint32_t)(days * 86400L + hh * 3600L + mi * 60L + ss - BUILD_UTC_OFFSET_H * 3600L);
}

uint32_t nowUnix() { return clockBase + (millis() - clockAtMs) / 1000; }

void setClock(uint32_t t) { clockBase = t; clockAtMs = millis(); }

// ---- OLED helpers (16 x 8 characters) ----------------------------------------------------------------------------
void line(uint8_t row, const char *s) {
  char b[17];
  snprintf(b, sizeof b, "%-16s", s);
  oled.drawString(0, row, b);
}

void showEvent() {
  char b[17];
  snprintf(b, sizeof b, "seq %u plot %u", seq, (unsigned)PLOT_CODE); line(1, b);
  snprintf(b, sizeof b, "%lu.%03lu m3", LOAD_DM3 / 1000, LOAD_DM3 % 1000); line(2, b);
  memcpy(b, eventHex, 16); b[16] = 0; line(3, b);           // 46 hex chars over 3 rows
  memcpy(b, eventHex + 16, 16); line(4, b);
  memcpy(b, eventHex + 32, 14); b[14] = 0; line(5, b);
}

// ---- KIM1 -------------------------------------------------------------------------------------------------------
// Read one line (without CR/LF) into buf; returns length, 0 on timeout.
uint8_t kimLine(char *buf, uint8_t cap, unsigned long timeoutMs) {
  unsigned long t0 = millis();
  uint8_t n = 0;
  while (millis() - t0 < timeoutMs) {
    while (kim.available()) {
      char c = kim.read();
      if (c == '\n') { if (n) { buf[n] = 0; return n; } }
      else if (c != '\r' && n < cap - 1) buf[n++] = c;
    }
  }
  buf[n] = 0;
  return n;
}

void kimFlush() { while (kim.available()) kim.read(); }

// Power on at the given baud (UART first, then power, as the manual advises). Returns true if AT+ID=? answers "+ID...".
bool kimPowerOn(long baud, char *idOut) {
  kim.begin(baud);
  kimFlush();
  digitalWrite(KIM_ON, HIGH);               // [A]: module prints its serial number line after power-up
  char buf[40];
  kimLine(buf, sizeof buf, 2000);
  kimFlush();
  kim.print(F("AT+ID=?\r"));                // [A][B]
  uint8_t n = kimLine(buf, sizeof buf, 1500);
  if (n && buf[0] == '+' && buf[1] == 'I') { strncpy(idOut, buf, 15); idOut[15] = 0; return true; }
  return false;
}

void kimPowerOff() {
  kim.flush();
  digitalWrite(KIM_ON, LOW);
  kim.end();                                 // de-init UART after power-off ([B] latch-up warning)
  pinMode(KIM_TX, INPUT);
  pinMode(KIM_RX, INPUT);
}

// AT+TX=<hex>; returns true on a "+TX" acknowledgement. The answer comes after the transmission.
bool kimSend(const char *hex, char *answer) {
  kimFlush();
  kim.print(F("AT+TX="));
  kim.print(hex);
  kim.print('\r');
  unsigned long t0 = millis();
  char buf[40];
  while (millis() - t0 < TX_TIMEOUT_MS) {
    if (!kimLine(buf, sizeof buf, 1000)) continue;
    strncpy(answer, buf, 15); answer[15] = 0;
    if (buf[1] == 'T' && buf[2] == 'X') return true;          // +TX=0,<data> (or +TX_INFO on old firmware)
    if (buf[1] == 'E') return false;                          // +ERROR=<n>
  }
  strcpy(answer, "timeout");
  return false;
}

void sendEvent() {
  char b[17], id[16] = "", ans[16] = "";
  line(6, "KIM1 power on...");
  bool ok = kimPowerOn(4800, id);
  if (!ok) { kimPowerOff(); delay(500); ok = kimPowerOn(9600, id); }
  Serial.print(F("KIM1 ")); Serial.println(ok ? id : "no answer to AT+ID=? (4800/9600 baud)");
  if (!ok) {
    kimPowerOff();
    line(6, "KIM1 no answer");
    line(7, "check jumpers/ant");
    return;
  }
  line(6, id);
  uint8_t good = 0;
  for (uint8_t i = 1; i <= REPEATS; i++) {
    snprintf(b, sizeof b, "TX %u/%u ...", i, REPEATS); line(7, b);
    bool sent = kimSend(eventHex, ans);
    good += sent;
    Serial.print(F("TX ")); Serial.print(i); Serial.print('/'); Serial.print(REPEATS);
    Serial.print(sent ? F(" ok ") : F(" FAIL ")); Serial.print(ans); Serial.print(F(" hex=")); Serial.println(eventHex);
    snprintf(b, sizeof b, "TX %u/%u %s", i, REPEATS, sent ? "ok" : "FAIL"); line(7, b);
    if (i < REPEATS) {
      for (unsigned long s = SPACING_S; s > 0; s--) {         // >= 60 s between transmissions ([B])
        snprintf(b, sizeof b, "TX %u ok, next %2lus", i, s); line(7, b);
        delay(1000);
      }
    }
  }
  kimPowerOff();
  snprintf(b, sizeof b, "Done %u/%u sent", good, REPEATS); line(6, b);
  line(7, "press for next");
  Serial.println(F("KIM1 off"));
}

// ---- main -------------------------------------------------------------------------------------------------------
void checkSerialClock() {                    // "T1780000000\n" sets the clock
  if (Serial.available() && Serial.peek() == 'T') {
    Serial.read();
    uint32_t t = Serial.parseInt();
    if (t > 1700000000UL) { setClock(t); Serial.print(F("clock set ")); Serial.println(t); }
  }
  while (Serial.available()) Serial.read();
}

void newEvent() {
  seq++;
  EEPROM.update(EE_SEQ_ADDR, seq & 0xFF);
  EEPROM.update(EE_SEQ_ADDR + 1, seq >> 8);
  uint8_t p[LT_PAYLOAD_BYTES];
  uint32_t t = nowUnix();
  lt_build(p, seq, PLOT_CODE, LOAD_DM3, TAG_LAT_E6, TAG_LON_E6, t, KEY, sizeof(KEY) - 1);
  lt_hex(p, LT_PAYLOAD_BYTES, eventHex);
  Serial.print(F("LOADEVENT seq=")); Serial.print(seq);
  Serial.print(F(" plot=")); Serial.print(PLOT_CODE);
  Serial.print(F(" dm3=")); Serial.print(LOAD_DM3);
  Serial.print(F(" time=")); Serial.print(t);
  Serial.print(F(" hex=")); Serial.println(eventHex);
}

void setup() {
  pinMode(KIM_ON, OUTPUT);
  digitalWrite(KIM_ON, LOW);                 // module off until a button press
  pinMode(BUTTON_PIN, INPUT);
  Serial.begin(115200);
  oled.begin();
  oled.setFont(u8x8_font_chroma48medium8_r);
  if (EEPROM.read(EE_MAGIC_ADDR) != 0xA5) {  // first run: start the counter
    EEPROM.update(EE_MAGIC_ADDR, 0xA5);
    EEPROM.update(EE_SEQ_ADDR, 0); EEPROM.update(EE_SEQ_ADDR + 1, 0);
  }
  seq = EEPROM.read(EE_SEQ_ADDR) | (EEPROM.read(EE_SEQ_ADDR + 1) << 8);
  setClock(buildUnix());
  line(0, "LoadTag send");
  Serial.println(F("{\"hello\":\"LoadTag send\"}"));
  Serial.print(F("seq ")); Serial.print(seq); Serial.println(F(" (EEPROM). Send T<unix> within 5 s to set the clock."));
  line(1, "Send T<unix> now");
  unsigned long t0 = millis();
  while (millis() - t0 < 5000) checkSerialClock();
  Serial.print(F("clock ")); Serial.println(nowUnix());
  line(1, "Press button");
  line(2, "to send a load");
}

void loop() {
  checkSerialClock();
  if (digitalRead(BUTTON_PIN) == HIGH) {
    delay(30);
    if (digitalRead(BUTTON_PIN) == HIGH) {
      while (digitalRead(BUTTON_PIN) == HIGH) {}   // wait for release
      for (uint8_t r = 1; r < 8; r++) line(r, "");
      newEvent();
      showEvent();
      sendEvent();
    }
  }
}
