// Runs the codec on a simulated ATmega328P (simavr) to prove the AVR build (PROGMEM, 8-bit ints, 64-bit maths)
// gives the same bytes as the PC build. Build/run: see test_avr.sh. Not part of the Arduino sketch.
#define ARDUINO 1
#include <avr/io.h>
#include <avr/pgmspace.h>
#include <avr/interrupt.h>
#include <avr/sleep.h>
#include "../loadtag_send/loadtag_codec.h"
static const uint8_t KEY[] = "loadproof-demo-key-1";
static void out(const char *s) { while (*s) { while (!(UCSR0A & (1 << UDRE0))) {} UDR0 = *s++; } }
int main(void) {
  UCSR0B = 1 << TXEN0;  // simavr's UART model prints each byte through the host harness (test_avr_host.c)
  static const struct { uint16_t seq, plot, dm3; int32_t lat, lon; uint32_t t; } C[] = {
    {1, 2, 31500, 0, 0, 1780000000UL},
    {65535, 1, 65535, 54951230L, 23952340L, 1780000123UL},
    {101, 2, 31500, 54951250L, 23952000L, 1773999000UL},
    {0, 0, 0, -90000000L, -180000000L, 0UL},
    {7, 5, 1, 90000000L, 180000000L, 4294967295UL},
    {300, 3, 29000, -33900000L, 151200000L, 1790000000UL}};
  for (uint8_t i = 0; i < 6; i++) {
    uint8_t p[LT_PAYLOAD_BYTES]; char h[2 * LT_PAYLOAD_BYTES + 2];
    lt_build(p, C[i].seq, C[i].plot, C[i].dm3, C[i].lat, C[i].lon, C[i].t, KEY, sizeof(KEY) - 1);
    lt_hex(p, LT_PAYLOAD_BYTES, h); h[2 * LT_PAYLOAD_BYTES] = '\n'; h[2 * LT_PAYLOAD_BYTES + 1] = 0;
    out(h);
  }
  while (!(UCSR0A & (1 << UDRE0))) {}
  cli();
  sleep_enable();
  sleep_cpu();  // simavr ends the run when the CPU sleeps with interrupts off
  while (1) {}
}
