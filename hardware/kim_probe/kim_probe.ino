// LoadTag step 2: talk to the Kineis KIM1 module WITHOUT transmitting.
// Powers the module on, asks for its identity and settings, then powers it off.
// This sketch never sends AT+TX, so nothing goes to satellites and no credits are used.
//
// KIM1 shield on Arduino Uno (from the official Kineis libraries):
//   D4 = KIM ON/OFF (HIGH = on)   D7 = KIM RX (Arduino receives)   D8 = KIM TX (Arduino sends)
//   D3 = user wake-up (newer firmware)   UART 4800 baud (KIM1 SW1) or 9600 (SW2): both are tried.
// Note: on the Grove kit D4 is also the red LED, so the LED is on while the module is powered.
#include <SoftwareSerial.h>
#include <Wire.h>
#include <U8x8lib.h>

const int KIM_ON = 4, KIM_RX = 7, KIM_TX = 8, KIM_WAKE = 3;
SoftwareSerial kim(KIM_RX, KIM_TX);
U8X8_SSD1306_128X64_NONAME_HW_I2C oled(U8X8_PIN_NONE);

const char *QUERIES[] = {"AT+ID=?", "AT+SN=?", "AT+FW=?", "AT+SW=?", "AT+PWR=?", "AT+BAND=?", "AT+FRQ=?"};

void readFor(unsigned long ms, const char *tag) {
  unsigned long t0 = millis();
  char buf[64];
  uint8_t n = 0;
  while (millis() - t0 < ms) {
    while (kim.available()) {
      char c = kim.read();
      if (c == '\n' || n == sizeof(buf) - 1) {
        buf[n] = 0;
        if (n > 0) { Serial.print(F("  <- ")); Serial.print(tag); Serial.print(F(" ")); Serial.println(buf); }
        n = 0;
      } else if (c != '\r') {
        buf[n++] = c;
      }
    }
  }
  if (n) { buf[n] = 0; Serial.print(F("  <- ")); Serial.print(tag); Serial.print(F(" ")); Serial.println(buf); }
}

void probe(long baud) {
  Serial.print(F("== trying ")); Serial.print(baud); Serial.println(F(" baud"));
  digitalWrite(KIM_ON, LOW);
  delay(500);
  kim.begin(baud);
  digitalWrite(KIM_ON, HIGH);            // power on: module may print its serial number
  readFor(1500, "boot");
  digitalWrite(KIM_WAKE, HIGH); delay(50); digitalWrite(KIM_WAKE, LOW);
  readFor(300, "wake");
  for (const char *q : QUERIES) {
    Serial.print(F("  -> ")); Serial.println(q);
    kim.print(q);
    kim.print('\r');
    readFor(700, "");
  }
  kim.end();
  digitalWrite(KIM_ON, LOW);             // power off again
}

void setup() {
  pinMode(KIM_ON, OUTPUT);
  pinMode(KIM_WAKE, OUTPUT);
  digitalWrite(KIM_ON, LOW);
  digitalWrite(KIM_WAKE, LOW);
  Serial.begin(115200);
  oled.begin();
  oled.setFont(u8x8_font_chroma48medium8_r);
  oled.drawString(0, 0, "LoadTag step 2");
  oled.drawString(0, 2, "Asking KIM1...");
  Serial.println(F("{\"hello\":\"KIM probe, no transmit\"}"));
  probe(4800);
  probe(9600);
  Serial.println(F("== done, module powered off"));
  oled.drawString(0, 2, "Done. See laptop");
}

void loop() {}
