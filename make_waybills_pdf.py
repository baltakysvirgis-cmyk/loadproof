"""Printable SYNTHETIC waybills with QR codes pointing at the phone page.

  python make_waybills_pdf.py --base-url http://192.168.1.23:8501            (all waybills)
  python make_waybills_pdf.py --base-url http://192.168.1.23:8501 --ids W-0026 W-0005
Default base URL = this laptop's LAN IP on port 8501. Output: out/waybills.pdf (4 per A4 page).
"""
import argparse
import socket
from pathlib import Path

import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

import ledger

OUT = Path(__file__).parent / "out"
FONT, BOLD = "Helvetica", "Helvetica-Bold"


def setup_fonts():
    """Use a TTF with Lithuanian letters (ų, ū...) when available; Helvetica cannot draw them."""
    global FONT, BOLD
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for reg, bold in [("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
                      ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                       "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                      ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf")]:
        if Path(reg).exists() and Path(bold).exists():
            pdfmetrics.registerFont(TTFont("LP", reg))
            pdfmetrics.registerFont(TTFont("LP-Bold", bold))
            FONT, BOLD = "LP", "LP-Bold"
            return


def txt(s):
    if FONT != "Helvetica":
        return str(s)
    import unicodedata
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def draw(c, x, y, w, h, row, plot_name, url):
    c.setLineWidth(1)
    c.rect(x, y, w, h)
    c.setFont(BOLD, 16)
    c.drawString(x + 8 * mm, y + h - 12 * mm, f"TIMBER WAYBILL {row['waybill_id']}")
    c.setFont(FONT, 10)
    lines = [f"Origin plot: {plot_name}", f"Date: {row['date']}",
             f"Volume: {row['volume_m3']} m3   Species: {row['species']}",
             f"Truck: {row['truck']}", f"Buyer: {row['buyer']}"]
    for i, t in enumerate(lines):
        c.drawString(x + 8 * mm, y + h - (22 + 6 * i) * mm, txt(t))
    c.setFillColorRGB(0.75, 0, 0)
    c.setFont(BOLD, 9)
    if row.get("synthetic", True):
        c.drawString(x + 8 * mm, y + 8 * mm, "SYNTHETIC DEMO DOCUMENT - NOT A REAL WAYBILL")
    c.setFillColorRGB(0, 0, 0)
    img = qrcode.make(url, box_size=8, border=1).get_image()
    q = 48 * mm
    c.drawImage(ImageReader(img), x + w - q - 6 * mm, y + h - q - 8 * mm, q, q)
    c.setFont(FONT, 7)
    c.drawRightString(x + w - 6 * mm, y + h - q - 12 * mm, "Scan to verify with LoadProof")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=f"http://{lan_ip()}:8501")
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--demo", action="store_true", help="8 waybills covering every verdict (2 pages)")
    ap.add_argument("--out", default=str(OUT / "waybills.pdf"))
    a = ap.parse_args()
    setup_fonts()
    plots = {p["id"]: p["name"] for p in ledger.load_plots()}
    wb = ledger.load_waybills()
    if a.demo:
        # LT1 real plot (backdated + over capacity), then one per synthetic scenario
        a.ids = ["W-1001", "W-1030", "W-1064", "W-0001", "W-0022", "W-0026", "W-0046", "W-0062"]
        if a.out == str(OUT / "waybills.pdf"):
            a.out = str(OUT / "waybills_demo.pdf")
    if a.ids:
        wb = wb.set_index("waybill_id").loc[[i for i in a.ids if i in set(wb["waybill_id"])]].reset_index()
    Path(a.out).parent.mkdir(exist_ok=True)
    c = canvas.Canvas(a.out, pagesize=A4)
    W, H = A4
    m, gap = 10 * mm, 6 * mm
    w, h = W - 2 * m, (H - 2 * m - 3 * gap) / 4
    for i, (_, row) in enumerate(wb.iterrows()):
        if i and i % 4 == 0:
            c.showPage()
        slot = i % 4
        url = f"{a.base_url.rstrip('/')}/?waybill={row['waybill_id']}"
        draw(c, m, H - m - (slot + 1) * h - slot * gap, w, h, row, plots.get(row["plot_id"], row["plot_id"]), url)
    c.save()
    print(f"Wrote {len(wb)} waybills to {a.out}  (QR -> {a.base_url}/?waybill=...)")


if __name__ == "__main__":
    main()
