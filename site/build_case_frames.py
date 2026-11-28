"""Tight Sentinel-2 before/after crops + change-mask outlines for the landing page.

Polygons are recomputed from the visible change between the two RGB mosaics
(brightness rise + greenness drop; NIR is not in the cached JPEGs) and stored
in image-pixel space of the 5:4 crop so the SVG overlay maps 1:1.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage
from skimage import measure

ROOT = Path(__file__).resolve().parents[1]
CLR = ROOT / "site" / "landing" / "clearings.js"
ASSET = ROOT / "site" / "assets" / "clear"
OUT = ASSET
CASES_JS = ROOT / "site" / "landing" / "cases.js"
SHEET = Path("/workspace/loadproof_site_shots/v13_cases.png")

OUT_W, OUT_H = 1200, 960  # 5:4
# Official figures already used on the site / in the clearance video.
# LT1 uses the 2.83 ha measurement (detected polygon is 2.76 ha).
# Fines: up to round((round(ha*350)*115 + 4300)/1000) k€
#   ANK Art. 272 (€3,000–4,300) + €115/m³ (D1-249 group IV) on 200–350 m³/ha (VMT 2024).

CASES = [
    {"file": "case_lt1", "id": "lt1", "cid": "kruuda-2", "tab": "LT1",
     "ha": 2.83, "place": "Kazlų Rūda forest, Lithuania"},
    {"file": "case_294", "id": "c294", "cid": "kruuda-1", "tab": "2.94 ha",
     "ha": 2.94, "place": "Kazlų Rūda forest, Lithuania"},
    {"file": "case_238", "id": "c238", "cid": "kruuda-3", "tab": "2.38 ha",
     "ha": 2.38, "place": "Kazlų Rūda forest, Lithuania"},
    {"file": "case_203", "id": "c203", "cid": "kruuda-4", "tab": "2.03 ha",
     "ha": 2.03, "place": "Kazlų Rūda forest, Lithuania"},
    {"file": "case_d409", "id": "d409", "cid": "dainava-2", "tab": "4.09 ha",
     "ha": 4.09, "place": "Dainava forest, Lithuania"},
    {"file": "case_d372", "id": "d372", "cid": "dainava-3", "tab": "3.72 ha",
     "ha": 3.72, "place": "Dainava forest, Lithuania"},
]


def fine_up_to_k(ha: float) -> str:
    v1 = round(ha * 350)
    return "€%dk" % round((v1 * 115 + 4300) / 1000)


def rdp(points: np.ndarray, eps: float) -> np.ndarray:
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    ab = b - a
    lab = np.hypot(*ab) or 1.0
    d = np.abs(np.cross(np.append(ab, 0), np.column_stack([points - a, np.zeros(len(points))]))[:, 2]) / lab
    i = int(np.argmax(d))
    if d[i] > eps:
        return np.vstack([rdp(points[: i + 1], eps)[:-1], rdp(points[i:], eps)])
    return np.vstack([a, b])


def load_regions():
    data = json.loads(CLR.read_text()[len("window.CLEARINGS=") :].rstrip().rstrip(";"))
    regs = {r["id"]: r for r in data["regions"]}
    by_id = {}
    for r in data["regions"]:
        for c in r["clearings"]:
            by_id[c["id"]] = (c, r)
    return regs, by_id


def metres_per_px(reg):
    w, s, e, n = reg["bbox"]
    W, H = reg["img"]
    # same approximation as the previous crop script / mid-lat cosine
    lat0 = (s + n) / 2
    m_x = (e - w) * 111320 * np.cos(np.radians(lat0)) / (W - 1)
    m_y = (n - s) * 110540 / (H - 1)
    return m_x, m_y


def change_score(before: np.ndarray, after: np.ndarray) -> np.ndarray:
    """Brightness rise + greenness drop on Sentinel-2 true-colour JPEGs."""
    bf = before.astype(np.float32)
    af = after.astype(np.float32)
    bl = bf.mean(axis=2)
    al = af.mean(axis=2)
    # Visible-band greenness (VARI-like); forest is green, a fresh cut is tan.
    def greenness(im):
        r, g, b = im[..., 0], im[..., 1], im[..., 2]
        return (g - r) / (g + r + 1.0)

    dL = al - bl
    dG = greenness(bf) - greenness(af)
    # robust z-score
    def z(x):
        med = np.median(x)
        mad = np.median(np.abs(x - med)) + 1e-6
        return (x - med) / (1.4826 * mad)

    return z(dL) + z(dG)


def raster_ring(ring_px, shape):
    from skimage.draw import polygon as draw_poly
    seed = np.zeros(shape, dtype=bool)
    rr, cc = draw_poly(ring_px[:, 1], ring_px[:, 0], shape=shape)
    seed[rr, cc] = True
    return seed


def mask_from_score(score: np.ndarray, ring_px, official_ha: float, m_x: float, m_y: float, after: np.ndarray):
    """Seeded growth: start inside the official ring, expand only through
    high-change pixels so the outline can hug the visible patch without
    jumping to neighbouring cuts."""
    sm = ndimage.gaussian_filter(score, 1.0)
    official = raster_ring(np.asarray(ring_px, float), sm.shape)
    seed = ndimage.binary_dilation(official, iterations=2)
    # Allow the outline to grow just far enough to hug the visible
    # patch (~12 px ≈ 140 m) without leaping to a neighbouring cut.
    dist = ndimage.distance_transform_edt(~official)
    max_grow = 8
    af = after.astype(np.float32)
    al = af.mean(axis=2)
    greenness = (af[..., 1] - af[..., 0]) / (af[..., 1] + af[..., 0] + 1.0)
    # Fresh cuts are bright and tan, not green forest.
    tan = (al > 110) & (greenness < 0.04)
    target_px = official_ha * 10000.0 / (m_x * m_y)
    best = None
    best_cost = 1e9
    best_t = None
    for t in np.linspace(3.4, 1.15, 24):
        eligible = (sm > t) & (dist <= max_grow) & tan
        start = seed & eligible
        if not start.any():
            # ring slightly inside the patch: allow seed pixels that are merely "changed enough"
            start = seed & (sm > (t - 0.4))
        if not start.any():
            continue
        rec = ndimage.binary_propagation(start, mask=eligible)
        rec = ndimage.binary_fill_holes(rec)
        rec = ndimage.binary_opening(rec, iterations=1)
        rec = ndimage.binary_fill_holes(rec)
        area = int(rec.sum())
        if area < target_px * 0.5:
            continue
        ratio = area / target_px
        cost = abs(ratio - 1.08)
        if ratio > 1.45:
            cost += (ratio - 1.45) * 3
        if cost < best_cost:
            best_cost = cost
            best, best_t = rec, float(t)
    if best is None:
        return None, None
    return best, best_t


def contour_of(mask: np.ndarray, simplify: float):
    # pad so contours at the mosaic edge still close
    pad = np.pad(mask.astype(np.uint8), 1, mode="constant")
    cs = measure.find_contours(pad, 0.5)
    if not cs:
        return None
    # longest closed-ish contour, in x,y of the unpadded image
    c = max(cs, key=len)
    c = c - 1.0  # undo pad; still (row, col)
    pts = np.column_stack([c[:, 1], c[:, 0]])  # x, y
    # close
    if np.hypot(*(pts[0] - pts[-1])) > 1:
        pts = np.vstack([pts, pts[0]])
    simp = rdp(pts, simplify)
    if len(simp) < 4:
        simp = pts[:: max(1, len(pts) // 40)]
        if np.any(simp[0] != simp[-1]):
            simp = np.vstack([simp, simp[0]])
    return simp


def crop_window(mask, W, H, aspect, m_x, m_y):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        raise RuntimeError("empty mask")
    minx, maxx = xs.min(), xs.max()
    miny, maxy = ys.min(), ys.max()
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    bw, bh = max(maxx - minx, 8), max(maxy - miny, 8)
    # Clearing should fill a good part of the frame (~42–55% of the width).
    target_frac = 0.48
    hx = (bw / 2) / target_frac
    hy = (bh / 2) / target_frac
    # at least ~180 m of forest around the cut, but don't pull the cut small
    min_hx = 180 / m_x
    min_hy = 180 / m_y
    hx, hy = max(hx, min_hx), max(hy, min_hy)
    if hx / hy > aspect:
        hy = hx / aspect
    else:
        hx = hy * aspect
    x0, x1 = cx - hx, cx + hx
    y0, y1 = cy - hy, cy + hy
    if x0 < 0:
        x1 -= x0
        x0 = 0
    if y0 < 0:
        y1 -= y0
        y0 = 0
    if x1 > W:
        x0 = max(0, x0 - (x1 - W))
        x1 = W
    if y1 > H:
        y0 = max(0, y0 - (y1 - H))
        y1 = H
    # if the mosaic is narrower than the window, just take what's there
    box = (int(np.floor(x0)), int(np.floor(y0)), int(np.ceil(x1)), int(np.ceil(y1)))
    if box[2] <= box[0] + 8 or box[3] <= box[1] + 8:
        raise RuntimeError(f"bad box {box}")
    return box


def main():
    _regs, by_id = load_regions()
    mosaics = {}
    out_cases = []
    previews = []

    for spec in CASES:
        c, reg = by_id[spec["cid"]]
        key = reg["id"]
        if key not in mosaics:
            mosaics[key] = (
                np.array(Image.open(ROOT / "site" / reg["before"]).convert("RGB")),
                np.array(Image.open(ROOT / "site" / reg["after"]).convert("RGB")),
            )
        before, after = mosaics[key]
        H, W = before.shape[:2]
        assert list(reg["img"]) == [W, H], (reg["img"], W, H)
        m_x, m_y = metres_per_px(reg)
        ring = np.array(c["ring"], dtype=float)  # already in mosaic pixel x,y
        seed_yx = (c["ring"] and np.mean(ring[:, 1]), np.mean(ring[:, 0]))
        # official ha -> expected px (for min size only; we do not replace official ha)
        score = change_score(before, after)
        mask, thr = mask_from_score(score, ring, spec["ha"], m_x, m_y, after)
        if mask is None:
            raise SystemExit(f"no mask for {spec['cid']}")
        area_ha = float(mask.sum()) * m_x * m_y / 10000
        poly_m = contour_of(mask, simplify=1.6)
        if poly_m is None:
            raise SystemExit(f"no contour for {spec['cid']}")

        box = crop_window(mask, W, H, OUT_W / OUT_H, m_x, m_y)
        x0, y0, x1, y1 = box
        sx, sy = OUT_W / (x1 - x0), OUT_H / (y1 - y0)
        poly = [((x - x0) * sx, (y - y0) * sy) for x, y in poly_m]
        # clip tiny numeric overflow
        poly = [(float(np.clip(x, 0, OUT_W)), float(np.clip(y, 0, OUT_H))) for x, y in poly]

        b_tile = Image.fromarray(before).crop(box).resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
        a_tile = Image.fromarray(after).crop(box).resize((OUT_W, OUT_H), Image.Resampling.LANCZOS)
        b_tile.save(OUT / f"{spec['file']}_before.jpg", quality=88, optimize=True, subsampling=0)
        a_tile.save(OUT / f"{spec['file']}_after.jpg", quality=88, optimize=True, subsampling=0)

        fill = fine_up_to_k(spec["ha"])
        rec = {
            "id": spec["id"],
            "cid": spec["cid"],
            "tab": spec["tab"],
            "ha": spec["ha"],
            "place": spec["place"],
            "before": f"assets/clear/{spec['file']}_before.jpg",
            "after": f"assets/clear/{spec['file']}_after.jpg",
            "dates": list(reg["dates"]),
            "fine": fill,
            "img": [OUT_W, OUT_H],
            "poly": [[round(x, 1), round(y, 1)] for x, y in poly],
        }
        out_cases.append(rec)
        print(
            f"{spec['cid']:12s} thr={thr:.2f} mask={area_ha:.2f} ha (card {spec['ha']} ha) "
            f"fine {fill} box {box} verts {len(poly)} crop_km {(x1-x0)*m_x/1000:.2f}x{(y1-y0)*m_y/1000:.2f}"
        )

        # preview pair with outline on BOTH
        def stamped(im, label):
            im = im.copy().resize((600, 480))
            dr = ImageDraw.Draw(im)
            pts = [(x * 0.5, y * 0.5) for x, y in poly]
            if pts[0] != pts[-1]:
                pts = pts + [pts[0]]
            # light fill + stroke
            try:
                dr.polygon(pts, outline=(252, 211, 77), width=3)
            except TypeError:
                dr.line(pts, fill=(252, 211, 77), width=3)
            # also draw fill via a second pass? polygon outline is enough for the sheet
            dr.line(pts, fill=(252, 211, 77), width=3)
            dr.rectangle((0, 0, 599, 26), fill=(8, 14, 12))
            dr.text((8, 6), label, fill=(232, 239, 233))
            return im

        pair = Image.new("RGB", (1200, 508), (8, 14, 12))
        pair.paste(stamped(b_tile, f"{spec['tab']}  {spec['place']}  {spec['ha']} ha  before"), (0, 28))
        pair.paste(stamped(a_tile, f"{spec['tab']}  after  up to {fill}"), (600, 28))
        ImageDraw.Draw(pair).text(
            (8, 6),
            f"{spec['cid']}  card {spec['ha']} ha  mask {area_ha:.2f} ha  {reg['dates'][0]} → {reg['dates'][1]}",
            fill=(232, 239, 233),
        )
        previews.append(pair)

    CASES_JS.write_text(
        "window.PROTECT_CASES=" + json.dumps(out_cases, ensure_ascii=False) + ";\n"
    )
    print("wrote", CASES_JS)

    sheet = Image.new("RGB", (1200, 508 * len(previews)), (8, 14, 12))
    for i, r in enumerate(previews):
        sheet.paste(r, (0, i * 508))
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(SHEET, quality=90)
    # also a jpg preview
    sheet.save("/tmp/v13_cases.jpg", quality=85)
    print("contact", SHEET)


if __name__ == "__main__":
    main()
