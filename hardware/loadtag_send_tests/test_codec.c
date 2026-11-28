// PC test driver: reads "seq plot dm3 lat_e6 lon_e6 time" lines on stdin, prints the payload hex (demo key).
// Built and compared against kineis.encode() by test_codec.py. Not part of the Arduino sketch.
#include <stdio.h>
#include "../loadtag_send/loadtag_codec.h"
static const uint8_t KEY[] = "loadproof-demo-key-1";  // same demo key as kineis.DEVICE_KEYS["DEMO-TAG-1"]
int main() {
  unsigned seq, plot, dm3; long lat, lon; unsigned long t;
  while (scanf("%u %u %u %ld %ld %lu", &seq, &plot, &dm3, &lat, &lon, &t) == 6) {
    uint8_t out[LT_PAYLOAD_BYTES]; char hex[2 * LT_PAYLOAD_BYTES + 1];
    if (lt_build(out, seq, plot, dm3, lat, lon, t, KEY, sizeof(KEY) - 1) != 0) { puts("ERR"); continue; }
    lt_hex(out, LT_PAYLOAD_BYTES, hex); puts(hex);
  }
}
