#!/bin/sh
# Compare the codec running on a simulated ATmega328P (simavr) with kineis.encode().
# Needs: avr-gcc (from the Arduino AVR core), gcc, libsimavr-dev (apt install simavr libsimavr-dev), python3.
set -e
cd "$(dirname "$0")"
AVRGCC=${AVRGCC:-$(ls -d ~/.arduino15/packages/arduino/tools/avr-gcc/*/bin | head -1)/avr-gcc}
$AVRGCC -mmcu=atmega328p -Os -Wall -I. -o test_avr.elf test_avr.c
gcc -O1 -o test_avr_host test_avr_host.c -lsimavr -lelf
./test_avr_host test_avr.elf | grep -E '^[0-9A-F]{46}$' > test_avr.out
"${PYTHON:-python3}" - <<"PY"
import sys; sys.path.insert(0, "../..")
import kineis
K = kineis.DEVICE_KEYS["DEMO-TAG-1"]
cases = [(1,2,31500,0,0,1780000000),(65535,1,65535,54951230,23952340,1780000123),(101,2,31500,54951250,23952000,1773999000),
         (0,0,0,-90000000,-180000000,0),(7,5,1,90000000,180000000,4294967295),(300,3,29000,-33900000,151200000,1790000000)]
got = open("test_avr.out").read().split()
assert len(got) == len(cases), got
for c, g in zip(cases, got):
    w = kineis.encode(c[0], c[1], c[2]/1000, c[3]/1e6, c[4]/1e6, c[5], K).hex().upper()
    assert g == w, (c, g, w)
print(f"AVR (simavr, atmega328p): {len(cases)}/{len(cases)} payloads identical to kineis.encode")
PY
rm -f test_avr.elf test_avr.out test_avr_host
