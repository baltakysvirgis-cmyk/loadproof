"""Tight Sentinel-2 before/after crops for the three Kazlų Rūda cases on the landing page."""
import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
CLR = ROOT / "site" / "landing" / "clearings.js"
ASSET = ROOT / "site" / "assets" / "clear"
OUT = ASSET

BBOX = [23.44672, 54.65679, 23.70405, 54.80571]  # w, s, e, n
W0, H0 = 1400, 1400
OUT_W, OUT_H = 1200, 960  # 5:4
# Minimum half-size in metres so a compact cut still has forest around it.
MIN_HALF_M = 700
PAD = 1.15  # extra pad around the polygon bbox

CASES = [
    {"file": "case_lt1", "cid": "kruuda-2"},
    {"file": "case_294", "cid": "kruuda-1"},
    {"file": "case_203", "cid": "kruuda-4"},
]


def lonlat_to_px(lon, lat):
    w, s, e, n = BBOX
    x = (lon - w) / (e - w) * (W0 - 1)
    y = (n - lat) / (n - s) * (H0 - 1)
    return x, y


def main():
    data = json.loads(CLR.read_text()[len("window.CLEARINGS="):].rstrip().rstrip(";"))
    by_id = {c["id"]: c for r in data["regions"] for c in r["clearings"]}
    before = Image.open(ASSET / "kruuda_before.jpg").convert("RGB")
    after = Image.open(ASSET / "kruuda_after.jpg").convert("RGB")
    assert before.size == (W0, H0) and after.size == (W0, H0)

    w, s, e, n = BBOX
    m_per_px_x = (e - w) * 111320 * 0.578 / (W0 - 1)
    m_per_px_y = (n - s) * 110540 / (H0 - 1)
    min_hx = MIN_HALF_M / m_per_px_x
    min_hy = MIN_HALF_M / m_per_px_y
    aspect = OUT_W / OUT_H
    print(f"m/px ≈ {m_per_px_x:.1f} x, {m_per_px_y:.1f} y")

    for case in CASES:
        c = by_id[case["cid"]]
        ring = [lonlat_to_px(lon, lat) for lon, lat in c["ll"]]
        xs, ys = zip(*ring)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        hx = max((max(xs) - min(xs)) / 2 * (1 + PAD), min_hx)
        hy = max((max(ys) - min(ys)) / 2 * (1 + PAD), min_hy)
        # Fit a 5:4 window around the polygon, keeping at least MIN_HALF_M.
        if hx / hy > aspect:
            hy = hx / aspect
        else:
            hx = hy * aspect
        x0, x1 = cx - hx, cx + hx
        y0, y1 = cy - hy, cy + hy
        if x0 < 0:
            x1 -= x0; x0 = 0
        if y0 < 0:
            y1 -= y0; y0 = 0
        if x1 > W0:
            x0 = max(0, x0 - (x1 - W0)); x1 = W0
        if y1 > H0:
            y0 = max(0, y0 - (y1 - H0)); y1 = H0
        box = (int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1)))
        print(case["file"], case["cid"], "box", box, "px", box[2]-box[0], "x", box[3]-box[1],
              f"~{(box[2]-box[0])*m_per_px_x/1000:.2f} km")

        def crop(im, outline=False):
            tile = im.crop(box).resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
            if outline:
                draw = ImageDraw.Draw(tile)
                sx = OUT_W / (box[2] - box[0])
                sy = OUT_H / (box[3] - box[1])
                pts = [((x - box[0]) * sx, (y - box[1]) * sy) for x, y in ring]
                if pts[0] != pts[-1]:
                    pts = pts + [pts[0]]
                draw.line(pts, fill=(252, 211, 77), width=4)
            return tile

        crop(before, False).save(OUT / f"{case['file']}_before.jpg", quality=88, optimize=True, subsampling=0)
        crop(after, True).save(OUT / f"{case['file']}_after.jpg", quality=88, optimize=True, subsampling=0)

    # contact sheet
    rows = []
    for case, label in zip(CASES, ["LT1 2.83 ha", "2.94 ha", "2.03 ha"]):
        b = Image.open(ASSET / f"{case['file']}_before.jpg").resize((480, 384))
        a = Image.open(ASSET / f"{case['file']}_after.jpg").resize((480, 384))
        pair = Image.new("RGB", (960, 412), (8, 14, 12))
        pair.paste(b, (0, 28)); pair.paste(a, (480, 28))
        ImageDraw.Draw(pair).text((12, 6), f"{label}  before | after", fill=(232, 239, 233))
        rows.append(pair)
    sheet = Image.new("RGB", (960, 412 * 3), (8, 14, 12))
    for i, r in enumerate(rows):
        sheet.paste(r, (0, i * 412))
    sheet.save("/tmp/v12_cases.jpg", quality=85)
    print("contact /tmp/v12_cases.jpg")


if __name__ == "__main__":
    main()
