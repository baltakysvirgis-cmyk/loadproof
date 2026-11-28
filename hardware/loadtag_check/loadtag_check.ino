// LoadTag step 1: is the board alive? (Seeed Grove Beginner Kit, Arduino Uno compatible)
// Shows on the OLED and prints to USB serial (115200): accelerometer, temperature/humidity,
// light, sound, button. Does NOT talk to the Kineis module and sends nothing to satellites.
//
// Grove Beginner Kit wiring (fixed on the board): LED D4, button D6, light A6, sound A2,
// OLED 0x3C, accelerometer LIS3DHTR 0x19, temp/humidity DHT20 0x38, all on I2C.
#include <Wire.h>
#include <U8x8lib.h>

const int LED_PIN = 4, BUTTON_PIN = 6, LIGHT_PIN = A6, SOUND_PIN = A2;
const uint8_t ACC = 0x19, DHT = 0x38;

U8X8_SSD1306_128X64_NONAME_HW_I2C oled(U8X8_PIN_NONE);
unsigned long presses = 0;
bool lastButton = false;

bool present(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

void accInit() {
  Wire.beginTransmission(ACC);
  Wire.write(0x20); Wire.write(0x57);  // CTRL_REG1: 100 Hz, x/y/z on
  Wire.endTransmission();
  Wire.beginTransmission(ACC);
  Wire.write(0x23); Wire.write(0x08);  // CTRL_REG4: high resolution, +-2 g
  Wire.endTransmission();
}

bool accRead(float &x, float &y, float &z) {
  Wire.beginTransmission(ACC);
  Wire.write(0x28 | 0x80);  // OUT_X_L, auto-increment
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(ACC, (uint8_t)6) != 6) return false;
  int16_t v[3];
  for (int i = 0; i < 3; i++) { uint8_t lo = Wire.read(), hi = Wire.read(); v[i] = (int16_t)(hi << 8 | lo) >> 4; }
  x = v[0] / 1000.0; y = v[1] / 1000.0; z = v[2] / 1000.0;  // 1 mg per digit in high-res +-2 g
  return true;
}

bool dhtRead(float &t, float &h) {
  Wire.beginTransmission(DHT);
  Wire.write(0xAC); Wire.write(0x33); Wire.write(0x00);
  if (Wire.endTransmission() != 0) return false;
  delay(85);
  if (Wire.requestFrom(DHT, (uint8_t)7) != 7) return false;
  uint8_t b[7];
  for (int i = 0; i < 7; i++) b[i] = Wire.read();
  if (b[0] & 0x80) return false;  // still busy
  uint32_t rh = ((uint32_t)b[1] << 12) | ((uint32_t)b[2] << 4) | (b[3] >> 4);
  uint32_t rt = ((uint32_t)(b[3] & 0x0F) << 16) | ((uint32_t)b[4] << 8) | b[5];
  h = rh * 100.0 / 1048576.0;
  t = rt * 200.0 / 1048576.0 - 50;
  return true;
}

void setup() {
  pinMode(LED_PIN, OUTPUT);
  pinMode(BUTTON_PIN, INPUT);
  Serial.begin(115200);
  Wire.begin();
  oled.begin();
  oled.setFont(u8x8_font_chroma48medium8_r);
  oled.drawString(0, 0, "LoadProof");
  oled.drawString(0, 1, "LoadTag ready");
  Serial.println(F("{\"hello\":\"LoadTag check\"}"));
  Serial.print(F("{\"i2c\":{\"oled\":")); Serial.print(present(0x3C));
  Serial.print(F(",\"acc\":")); Serial.print(present(ACC));
  Serial.print(F(",\"dht20\":")); Serial.print(present(DHT));
  Serial.print(F(",\"bmp280\":")); Serial.print(present(0x77));
  Serial.println(F("}}"));
  accInit();
  delay(100);
}

void loop() {
  float x = 0, y = 0, z = 0, t = NAN, h = NAN;
  bool accOk = accRead(x, y, z);
  bool dhtOk = dhtRead(t, h);
  int light = analogRead(LIGHT_PIN), sound = analogRead(SOUND_PIN);
  bool button = digitalRead(BUTTON_PIN) == HIGH;
  if (button && !lastButton) presses++;
  lastButton = button;
  digitalWrite(LED_PIN, button ? HIGH : LOW);

  char line[17];
  char a[7], b[7], c[7];
  dtostrf(x, 5, 2, a); dtostrf(y, 5, 2, b); dtostrf(z, 5, 2, c);
  snprintf(line, sizeof line, "%s%s%s", a, b, c); oled.drawString(0, 3, line);
  dtostrf(t, 4, 1, a); dtostrf(h, 3, 0, b);
  snprintf(line, sizeof line, "T%sC H%s%%  ", a, b); oled.drawString(0, 4, line);
  snprintf(line, sizeof line, "L%4d S%4d   ", light, sound); oled.drawString(0, 5, line);
  snprintf(line, sizeof line, "Button: %lu    ", presses); oled.drawString(0, 7, line);

  Serial.print(F("{\"acc\":["));
  if (accOk) { Serial.print(x, 2); Serial.print(','); Serial.print(y, 2); Serial.print(','); Serial.print(z, 2); }
  Serial.print(F("],\"temp\":")); if (dhtOk) Serial.print(t, 1); else Serial.print(F("null"));
  Serial.print(F(",\"hum\":")); if (dhtOk) Serial.print(h, 0); else Serial.print(F("null"));
  Serial.print(F(",\"light\":")); Serial.print(light);
  Serial.print(F(",\"sound\":")); Serial.print(sound);
  Serial.print(F(",\"button\":")); Serial.print(button);
  Serial.print(F(",\"presses\":")); Serial.print(presses);
  Serial.println('}');
  delay(250);
}
