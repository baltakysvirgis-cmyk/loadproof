// LoadTag codec: builds the 23-byte signed load event. Must stay byte-for-byte identical to kineis.py encode().
// No Arduino dependencies, so the same file is compiled on a PC by test_codec.c / test_codec.py.
//
//   bytes  0-1   seq        u16 big-endian
//   bytes  2-3   plot code  u16
//   bytes  4-5   volume     u16, dm3
//   bytes  6-8   lat        u24  round((lat + 90)  / 180 * (2^24 - 1))
//   bytes  9-11  lon        u24  round((lon + 180) / 360 * (2^24 - 1))
//   bytes 12-15  time       u32 unix seconds
//   bytes 16-22  signature  first 7 bytes of HMAC-SHA256(key, bytes 0-15)
// Lat/lon come in as integer micro-degrees and are scaled with integer maths (rounding half to even, like Python's
// round()), because an Uno's 32-bit float cannot hold a 24-bit position exactly.
#ifndef LOADTAG_CODEC_H
#define LOADTAG_CODEC_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#ifdef ARDUINO
#include <avr/pgmspace.h>
#define LT_PROGMEM PROGMEM
#define LT_K(i) pgm_read_dword(&LT_K256[i])
#else
#define LT_PROGMEM
#define LT_K(i) LT_K256[i]
#endif

#define LT_PAYLOAD_BYTES 23
#define LT_BODY_BYTES 16
#define LT_SIG_BYTES 7

static const uint32_t LT_K256[64] LT_PROGMEM = {
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};

typedef struct { uint32_t h[8]; uint8_t buf[64]; uint8_t idx; uint32_t len; } lt_sha256;

static inline uint32_t lt_ror(uint32_t x, uint8_t n) { return (x >> n) | (x << (32 - n)); }

static void lt_sha_block(lt_sha256 *c) {
  uint32_t w[16], a, b, d, e, f, g, h, cc;  // rolling 16-word schedule keeps RAM at ~64 bytes
  for (uint8_t i = 0; i < 16; i++)
    w[i] = ((uint32_t)c->buf[4 * i] << 24) | ((uint32_t)c->buf[4 * i + 1] << 16) |
           ((uint32_t)c->buf[4 * i + 2] << 8) | c->buf[4 * i + 3];
  a = c->h[0]; b = c->h[1]; cc = c->h[2]; d = c->h[3]; e = c->h[4]; f = c->h[5]; g = c->h[6]; h = c->h[7];
  for (uint8_t i = 0; i < 64; i++) {
    uint32_t wi;
    if (i < 16) wi = w[i];
    else {
      uint32_t w15 = w[(i + 1) & 15], w2 = w[(i + 14) & 15];
      uint32_t s0 = lt_ror(w15, 7) ^ lt_ror(w15, 18) ^ (w15 >> 3);
      uint32_t s1 = lt_ror(w2, 17) ^ lt_ror(w2, 19) ^ (w2 >> 10);
      wi = w[i & 15] = w[i & 15] + s0 + w[(i + 9) & 15] + s1;
    }
    uint32_t S1 = lt_ror(e, 6) ^ lt_ror(e, 11) ^ lt_ror(e, 25);
    uint32_t t1 = h + S1 + ((e & f) ^ (~e & g)) + LT_K(i) + wi;
    uint32_t S0 = lt_ror(a, 2) ^ lt_ror(a, 13) ^ lt_ror(a, 22);
    uint32_t t2 = S0 + ((a & b) ^ (a & cc) ^ (b & cc));
    h = g; g = f; f = e; e = d + t1; d = cc; cc = b; b = a; a = t1 + t2;
  }
  c->h[0] += a; c->h[1] += b; c->h[2] += cc; c->h[3] += d; c->h[4] += e; c->h[5] += f; c->h[6] += g; c->h[7] += h;
}

static void lt_sha_init(lt_sha256 *c) {
  static const uint32_t iv[8] LT_PROGMEM = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                           0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
  for (uint8_t i = 0; i < 8; i++)
#ifdef ARDUINO
    c->h[i] = pgm_read_dword(&iv[i]);
#else
    c->h[i] = iv[i];
#endif
  c->idx = 0; c->len = 0;
}

static void lt_sha_update(lt_sha256 *c, const uint8_t *d, size_t n) {
  while (n--) {
    c->buf[c->idx++] = *d++; c->len++;
    if (c->idx == 64) { lt_sha_block(c); c->idx = 0; }
  }
}

static void lt_sha_final(lt_sha256 *c, uint8_t out[32]) {
  uint32_t bits = c->len * 8;  // messages here are < 512 MB, so 32 bits of length are enough
  uint8_t pad = 0x80;
  lt_sha_update(c, &pad, 1);
  pad = 0;
  while (c->idx != 56) lt_sha_update(c, &pad, 1);
  for (int i = 0; i < 4; i++) lt_sha_update(c, &pad, 1);  // high 32 bits of the 64-bit length
  for (int i = 3; i >= 0; i--) { uint8_t b = (uint8_t)(bits >> (8 * i)); lt_sha_update(c, &b, 1); }
  for (uint8_t i = 0; i < 8; i++) {
    out[4 * i] = c->h[i] >> 24; out[4 * i + 1] = c->h[i] >> 16; out[4 * i + 2] = c->h[i] >> 8; out[4 * i + 3] = c->h[i];
  }
}

// HMAC-SHA256 (RFC 2104); key up to 64 bytes.
static void lt_hmac(const uint8_t *key, size_t klen, const uint8_t *msg, size_t mlen, uint8_t out[32]) {
  lt_sha256 c; uint8_t pad[64], inner[32];
  memset(pad, 0, 64); memcpy(pad, key, klen);
  for (uint8_t i = 0; i < 64; i++) pad[i] ^= 0x36;
  lt_sha_init(&c); lt_sha_update(&c, pad, 64); lt_sha_update(&c, msg, mlen); lt_sha_final(&c, inner);
  for (uint8_t i = 0; i < 64; i++) pad[i] ^= 0x36 ^ 0x5c;
  lt_sha_init(&c); lt_sha_update(&c, pad, 64); lt_sha_update(&c, inner, 32); lt_sha_final(&c, out);
}

// round(num / den) with ties to even, for num >= 0, den > 0 (matches Python round()).
static uint32_t lt_div_round_even(uint64_t num, uint64_t den) {
  uint64_t q = num / den, r2 = (num % den) * 2;
  if (r2 > den || (r2 == den && (q & 1))) q++;
  return (uint32_t)q;
}

static void lt_put(uint8_t *p, uint32_t v, uint8_t n) { for (uint8_t i = 0; i < n; i++) p[i] = v >> (8 * (n - 1 - i)); }

// Build the 23-byte event. lat/lon in micro-degrees (54.95123 deg = 54951230). Returns 0 on success, -1 if a field is out of range.
static int lt_build(uint8_t out[LT_PAYLOAD_BYTES], uint16_t seq, uint16_t plot, uint16_t volume_dm3,
                    int32_t lat_e6, int32_t lon_e6, uint32_t unix_time, const uint8_t *key, size_t klen) {
  if (lat_e6 < -90000000L || lat_e6 > 90000000L || lon_e6 < -180000000L || lon_e6 > 180000000L) return -1;
  uint32_t la = lt_div_round_even((uint64_t)(lat_e6 + 90000000L) * 16777215ULL, 180000000ULL);
  uint32_t lo = lt_div_round_even((uint64_t)(lon_e6 + 180000000L) * 16777215ULL, 360000000ULL);
  lt_put(out, seq, 2); lt_put(out + 2, plot, 2); lt_put(out + 4, volume_dm3, 2);
  lt_put(out + 6, la, 3); lt_put(out + 9, lo, 3); lt_put(out + 12, unix_time, 4);
  uint8_t mac[32];
  lt_hmac(key, klen, out, LT_BODY_BYTES, mac);
  memcpy(out + LT_BODY_BYTES, mac, LT_SIG_BYTES);
  return 0;
}

static void lt_hex(const uint8_t *b, uint8_t n, char *out) {  // out needs 2n+1 bytes, upper-case hex for AT+TX
  static const char d[] = "0123456789ABCDEF";
  for (uint8_t i = 0; i < n; i++) { out[2 * i] = d[b[i] >> 4]; out[2 * i + 1] = d[b[i] & 15]; }
  out[2 * n] = 0;
}
#endif
