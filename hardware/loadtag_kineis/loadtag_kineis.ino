// LoadTag step 3: send ONE signed LoadProof load event to Kineis satellites when the button is pressed.
//
// Board: Seeed Grove Beginner Kit (Arduino Uno) + Kineis KIM1 shield V3 (firmware KIM1_V2.1, 9600 baud).
// KIM pins: D4 ON/OFF (also the red LED), D7 RX, D8 TX, D3 wake-up. Button D6. OLED on I2C.
//
// Satellites do not acknowledge, so one press repeats the SAME message (same sequence number)
// up to TX_REPEATS times, TX_INTERVAL_MS apart, to catch a pass. Press again to cancel.
// Hard cap: MAX_TX_PER_BOOT transmissions per power-up. Nothing is sent without a button press.
//
// Kinéis / Verhaert Connect requires a payload of EXACTLY 23 bytes. Version 0x82 (current):
//   [0]      type   0x82 = load event with DEMO position + unix time (no GNSS on this kit)
//   [1..2]   seq    counter kept in EEPROM (replays are visible on the server side)
//   [3..4]   plot   1 = LT1 (Kazlu Ruda, real Sentinel-2 cut)
//   [5..6]   volume in 0.1 m3 (312 = 31.2 m3)
//   [7..10]  lat    x 1e5, signed
//   [11..14] lon    x 1e5, signed
//   [15..18] time   unix seconds, unsigned (set with T<unix> over USB serial, else compile time)
//   [19..22] tag    first 4 bytes of HMAC-SHA256(DEVICE_KEY, bytes 0..18)
// The older 19-byte layout (version 0x81, HMAC over bytes 0..14, no time) is still decoded by kineis.py
// but must not be transmitted: the platform will reject a length other than 23.
// ABCL decoder for AllThingsTalk / Verhaert Connect: abcl_decoder_v82.json (same folder).
#include <SoftwareSerial.h>
#include <EEPROM.h>
#include <Wire.h>
#include <U8x8lib.h>
#include <SHA256.h>

const int KIM_ON = 4, KIM_RX = 7, KIM_TX = 8, KIM_WAKE = 3, BUTTON = 6;
const uint8_t TX_REPEATS = 5;
const unsigned long TX_INTERVAL_MS = 60000UL;
const uint8_t MAX_TX_PER_BOOT = 10;

const uint16_t PLOT_ID = 1;            // LT1
const uint16_t VOLUME_DM3x100 = 312;   // 31.2 m3 (demo: the kit has no load cell)
const long DEMO_LAT = 5473160L;        // 54.73160  inside the real LT1 cut
const long DEMO_LON = 2357520L;        // 23.57520
const char DEVICE_KEY[] = "loadproof-demo-key-LT-TAG-01";  // demo key; real tags use a secure element

SoftwareSerial kim(KIM_RX, KIM_TX);
U8X8_SSD1306_128X64_NONAME_HW_I2C oled(U8X8_PIN_NONE);

uint8_t payload[23];
char hexmsg[47];
uint16_t seq = 0;
uint8_t txLeft = 0, txTotal = 0;
unsigned long nextTx = 0;
bool lastBtn = false;
uint32_t clockBase = 0, clockAtMs = 0;   // unix time = clockBase + (millis()-clockAtMs)/1000
#define BUILD_UTC_OFFSET_H 2             // Vilnius winter; send T<unix> to set exactly

uint32_t nowUnix() { return clockBase + (millis() - clockAtMs) / 1000; }
void setClock(uint32_t t) { clockBase = t; clockAtMs = millis(); }

// Compile-time UTC, assuming BUILD_UTC_OFFSET_H. Send T<unix> over serial (115200) to correct it.
uint32_t buildUnix() {
  static const char mon[] PROGMEM = "JanFebMarAprMayJunJulAugSepOctNovDec";
  const char *d = __DATE__, *t = __TIME__;
  int m = 1;
  while (m < 12 && strncmp_P(d, mon + 3 * (m - 1), 3) != 0) m++;
  int day = (d[4] == ' ' ? 0 : d[4] - '0') * 10 + (d[5] - '0');
  int y = atoi(d + 7);
  int hh = atoi(t), mi = atoi(t + 3), ss = atoi(t + 6);
  y -= m <= 2;
  long era = y / 400, yoe = y - era * 400;
  long doy = (153L * (m + (m > 2 ? -3 : 9)) + 2) / 5 + day - 1;
  long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  long days = era * 146097L + doe - 719468L;
  return (uint32_t)(days * 86400L + hh * 3600L + mi * 60L + ss - BUILD_UTC_OFFSET_H * 3600L);
}

void checkClock() {                      // "T1764342000\n" sets the clock
  if (Serial.available() && Serial.peek() == 'T') {
    Serial.read();
    unsigned long t = Serial.parseInt();
    if (t > 1700000000UL) {
      setClock(t);
      Serial.print(F("{\"clock\":")); Serial.print(t); Serial.println('}');
    }
  }
}

void show(uint8_t row, const char *s) {
  char line[17];
  snprintf(line, sizeof line, "%-16s", s);
  oled.drawString(0, row, line);
}

void put16(uint8_t *p, uint16_t v) { p[0] = v >> 8; p[1] = v; }
void put32(uint8_t *p, long v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }

void buildPayload() {
  payload[0] = 0x82;
  put16(payload + 1, seq);
  put16(payload + 3, PLOT_ID);
  put16(payload + 5, VOLUME_DM3x100);
  put32(payload + 7, DEMO_LAT);
  put32(payload + 11, DEMO_LON);
  put32(payload + 15, (long)nowUnix());
  SHA256 sha;
  uint8_t mac[32];
  sha.resetHMAC(DEVICE_KEY, sizeof(DEVICE_KEY) - 1);
  sha.update(payload, 19);              // HMAC covers type..time (bytes 0..18)
  sha.finalizeHMAC(DEVICE_KEY, sizeof(DEVICE_KEY) - 1, mac, sizeof mac);
  memcpy(payload + 19, mac, 4);
  for (uint8_t i = 0; i < sizeof payload; i++) sprintf(hexmsg + 2 * i, "%02X", payload[i]);
}

// Read KIM replies for up to ms; returns true if a "+TX" line arrived.
bool readKim(unsigned long ms) {
  unsigned long t0 = millis();
  char buf[48];
  uint8_t n = 0;
  bool txSeen = false;
  while (millis() - t0 < ms) {
    while (kim.available()) {
      char c = kim.read();
      if (c == '\n' || n == sizeof(buf) - 1) {
        buf[n] = 0;
        if (n) {
          Serial.print(F("  <- ")); Serial.println(buf);
          if (strstr(buf, "+TX")) txSeen = true;
          if (strstr(buf, "ERROR")) { show(5, buf); }
        }
        n = 0;
      } else if (c != '\r') buf[n++] = c;
    }
    if (txSeen) break;
  }
  return txSeen;
}

void transmitOnce() {
  char line[17];
  uint8_t attempt = TX_REPEATS - txLeft + 1;
  snprintf(line, sizeof line, "TX %u/%u seq %u", attempt, TX_REPEATS, seq);
  show(3, line);
  show(4, "sending...");
  Serial.print(F("{\"tx_attempt\":")); Serial.print(attempt);
  Serial.print(F(",\"seq\":")); Serial.print(seq);
  Serial.print(F(",\"hex\":\"")); Serial.print(hexmsg); Serial.println(F("\"}"));

  digitalWrite(KIM_ON, HIGH);       // power the module (red LED lights up)
  readKim(1500);
  digitalWrite(KIM_WAKE, HIGH); delay(50); digitalWrite(KIM_WAKE, LOW);
  readKim(200);
  kim.print(F("AT+TX="));
  kim.print(hexmsg);
  kim.print('\r');
  bool done = readKim(15000);       // module replies +OK, then +TX=... when the radio burst is done
  digitalWrite(KIM_ON, LOW);

  txTotal++;
  txLeft--;
  show(4, done ? "radio burst done" : "no TX reply!");
  Serial.print(F("{\"tx_done\":")); Serial.print(done ? F("true") : F("false"));
  Serial.print(F(",\"left\":")); Serial.print(txLeft);
  Serial.print(F(",\"total\":")); Serial.print(txTotal); Serial.println('}');
  if (txLeft) nextTx = millis() + TX_INTERVAL_MS;
  else show(6, "Series finished");
}

void setup() {
  pinMode(KIM_ON, OUTPUT); digitalWrite(KIM_ON, LOW);
  pinMode(KIM_WAKE, OUTPUT); digitalWrite(KIM_WAKE, LOW);
  pinMode(BUTTON, INPUT);
  Serial.begin(115200);
  kim.begin(9600);
  oled.begin();
  oled.setFont(u8x8_font_chroma48medium8_r);
  EEPROM.get(0, seq);
  if (seq == 0xFFFF) seq = 0;
  show(0, "LoadTag>Kineis");
  show(1, "Plot LT1 31.2m3");
  show(3, "Press button to");
  show(4, "send to sat");
  setClock(buildUnix());
  Serial.println(F("{\"hello\":\"LoadTag Kineis v82, 23 bytes. Send T<unix> to set the clock, then press the button\"}"));
  Serial.print(F("{\"clock\":")); Serial.print(nowUnix()); Serial.println('}');
}

void loop() {
  checkClock();
  bool btn = digitalRead(BUTTON) == HIGH;
  if (btn && !lastBtn) {
    if (txLeft) {                    // cancel a running series
      txLeft = 0;
      show(4, "cancelled");
      show(6, "");
      Serial.println(F("{\"cancelled\":true}"));
    } else if (txTotal >= MAX_TX_PER_BOOT) {
      show(4, "TX limit reached");
    } else {
      seq++;
      EEPROM.put(0, seq);
      buildPayload();
      txLeft = min((int)TX_REPEATS, (int)(MAX_TX_PER_BOOT - txTotal));
      show(6, "press = cancel");
      transmitOnce();
    }
    delay(300);
  }
  lastBtn = btn;

  if (txLeft && (long)(millis() - nextTx) >= 0) transmitOnce();

  if (txLeft) {
    char line[17];
    snprintf(line, sizeof line, "next in %lus", (nextTx - millis()) / 1000);
    show(5, line);
  }
  delay(50);
}
