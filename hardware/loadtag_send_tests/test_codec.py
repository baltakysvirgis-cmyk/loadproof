"""Byte-for-byte check: the Arduino codec (loadtag_codec.h, compiled with gcc) must equal kineis.encode()."""
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1]))
import kineis  # noqa: E402

KEY = kineis.DEVICE_KEYS["DEMO-TAG-1"]
exe = HERE / "test_codec_bin"
subprocess.run(["gcc", "-O1", "-Wall", "-Wextra", "-o", str(exe), str(HERE / "test_codec.c")], check=True)

cases = [  # seq, plot, dm3, lat_e6, lon_e6, time
    (1, 2, 31500, 0, 0, 1_780_000_000),                      # no-GPS default: lat/lon = 0
    (65535, 1, 65535, 54_951_230, 23_952_340, 1_780_000_123),
    (101, 2, 31500, 54_951_250, 23_952_000, 1_773_999_000),  # like the kineis_tab sample event
    (0, 0, 0, -90_000_000, -180_000_000, 0),
    (7, 5, 1, 90_000_000, 180_000_000, 4_294_967_295),
    (300, 3, 29000, -33_900_000, 151_200_000, 1_790_000_000),
]
rnd = random.Random(1)
for _ in range(2000):
    cases.append((rnd.randrange(65536), rnd.randrange(65536), rnd.randrange(65536),
                  rnd.randint(-90_000_000, 90_000_000), rnd.randint(-180_000_000, 180_000_000),
                  rnd.randrange(1 << 32)))
inp = "\n".join(" ".join(map(str, c)) for c in cases) + "\n"
out = subprocess.run([str(exe)], input=inp, capture_output=True, text=True, check=True).stdout.split()
assert len(out) == len(cases), (len(out), len(cases))
bad = 0
for c, got in zip(cases, out):
    want = kineis.encode(c[0], c[1], c[2] / 1000, c[3] / 1e6, c[4] / 1e6, c[5], KEY).hex().upper()
    if got != want:
        bad += 1
        if bad <= 5:
            print("MISMATCH", c, "\n  arduino", got, "\n  python ", want)
d = kineis.decode(out[0], KEY)
assert d["sig_valid"] and d["lat"] == d["lat"] and abs(d["volume_m3"] - 31.5) < 1e-9
print(f"{len(cases) - bad}/{len(cases)} payloads identical to kineis.encode; first: {out[0]}")
sys.exit(1 if bad else 0)
