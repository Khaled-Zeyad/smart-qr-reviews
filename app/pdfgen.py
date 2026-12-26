"""A6 (105 x 148 mm) print-ready PDF generator. The QR is drawn as vectors so it prints sharp."""
import io
import math
import os
from functools import lru_cache

import arabic_reshaper
import qrcode
from bidi.algorithm import get_display
from PIL import Image
from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from . import config

NAVY = HexColor("#0F172A")
GOLD = HexColor("#B45309")
GOLD_LIGHT = HexColor("#D9A441")
CREAM = HexColor("#FBF8F3")
MUTED = HexColor("#64748B")
W, H = 105 * mm, 148 * mm

_REG = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf", "C:/Windows/Fonts/tahoma.ttf", "/Library/Fonts/Arial Unicode.ttf"]
_BOLD = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/tahomabd.ttf"]


@lru_cache(maxsize=1)
def _fonts():
    reg = next((p for p in [config.ARABIC_FONT, *_REG] if p and os.path.exists(p)), None)
    bold = next((p for p in [config.ARABIC_FONT_BOLD, *_BOLD] if p and os.path.exists(p)), reg)
    if not reg:
        raise RuntimeError("مفيش خط عربي. ثبّت fonts-dejavu-core أو حدّد ARABIC_FONT_PATH في .env")
    pdfmetrics.registerFont(TTFont("AR", reg))
    pdfmetrics.registerFont(TTFont("AR-B", bold))
    return "AR", "AR-B"


def ar(text):
    return get_display(arabic_reshaper.reshape(text))


def _fit(c, text, font, max_w, start, minimum=11):
    size = start
    while size > minimum and c.stringWidth(text, font, size) > max_w:
        size -= 0.5
    return size


def _wrap(c, text, font, size, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if c.stringWidth(ar(t), font, size) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _star(c, cx, cy, r, fill):
    pts = []
    for i in range(10):
        ang = math.pi / 2 + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.40
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    p = c.beginPath()
    p.moveTo(*pts[0])
    for x, y in pts[1:]:
        p.lineTo(x, y)
    p.close()
    c.setFillColor(fill)
    c.setStrokeColor(fill)
    c.drawPath(p, fill=1, stroke=0)


def _nfc_icon(c, cx, cy, s, color):
    """NFC wave icon: three arcs and a dot."""
    c.setStrokeColor(color)
    c.setFillColor(color)
    c.setLineWidth(s * 0.09)
    c.setLineCap(1)
    for i, r in enumerate((s * 0.28, s * 0.52, s * 0.76)):
        c.arc(cx - r - s * 0.4, cy - r, cx + r - s * 0.4, cy + r, startAng=-40, extent=80)
    c.circle(cx - s * 0.4, cy, s * 0.07, stroke=0, fill=1)


def _qr_matrix(url):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, border=0, box_size=1)
    qr.add_data(url)
    qr.make(fit=True)
    return qr.get_matrix()


def build_print_pdf(shop_name, url, logo_path=None):
    font, bold = _fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"A6 - {shop_name}")

    # background and double border
    c.setFillColor(CREAM)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setStrokeColor(NAVY)
    c.setLineWidth(1.6)
    c.roundRect(6 * mm, 6 * mm, W - 12 * mm, H - 12 * mm, 4 * mm, stroke=1, fill=0)
    c.setStrokeColor(GOLD)
    c.setLineWidth(0.5)
    c.roundRect(8 * mm, 8 * mm, W - 16 * mm, H - 16 * mm, 3 * mm, stroke=1, fill=0)

    y = H - 14 * mm
    # optional logo
    if logo_path and os.path.exists(logo_path):
        try:
            img = Image.open(logo_path).convert("RGBA")
            lh = 14 * mm
            lw = min(img.width / img.height * lh, 40 * mm)
            lh = lw / (img.width / img.height)
            c.drawImage(ImageReader(img), (W - lw) / 2, y - lh, lw, lh, mask="auto")
            y -= lh + 3 * mm
        except Exception:
            pass

    # shop name (max two lines)
    max_w = W - 28 * mm
    size = 22
    lines = _wrap(c, shop_name, bold, size, max_w)
    while len(lines) > 2 and size > 14:
        size -= 1
        lines = _wrap(c, shop_name, bold, size, max_w)
    lines = lines[:2]
    c.setFillColor(NAVY)
    for ln in lines:
        txt = ar(ln)
        s2 = _fit(c, txt, bold, max_w, size)
        c.setFont(bold, s2)
        y -= s2 * 1.05
        c.drawCentredString(W / 2, y, txt)
        y -= 1.5 * mm
    y -= 2 * mm

    # five gold stars
    r = 4.3 * mm
    gap = 2.2 * mm
    total = 5 * 2 * r + 4 * gap
    x0 = (W - total) / 2 + r
    cy = y - r
    for i in range(5):
        _star(c, x0 + i * (2 * r + gap), cy, r, GOLD_LIGHT)
    y = cy - r - 4 * mm

    # fixed bottom area (instructions + NFC); the QR takes the remaining space
    card_bottom_min = 40 * mm
    pad = 4 * mm
    avail = y - card_bottom_min
    qr_size = max(30 * mm, min(52 * mm, avail - 2 * pad))
    card = qr_size + 2 * pad
    cx = (W - card) / 2
    cy_card = y - card
    c.setFillColor(white)
    c.setStrokeColor(NAVY)
    c.setLineWidth(1.2)
    c.roundRect(cx, cy_card, card, card, 3 * mm, stroke=1, fill=1)
    m = _qr_matrix(url)
    n = len(m)
    cell = qr_size / n
    c.setFillColor(NAVY)
    ox, oy = cx + pad, cy_card + pad
    for r_i, row in enumerate(m):
        for c_i, v in enumerate(row):
            if v:
                c.rect(ox + c_i * cell, oy + (n - 1 - r_i) * cell, cell + 0.15, cell + 0.15, stroke=0, fill=1)

    c.setFillColor(NAVY)
    c.setFont(bold, 13)
    c.drawCentredString(W / 2, 32 * mm, ar("امسح الكود أو قرّب موبايلك"))
    c.setFillColor(GOLD)
    c.setFont(font, 10)
    c.drawCentredString(W / 2, 26.5 * mm, ar("وقيّمنا على خرائط جوجل في 10 ثواني"))
    _nfc_icon(c, W / 2 + 4 * mm, 18.5 * mm, 9 * mm, GOLD)
    c.setFillColor(MUTED)
    c.setFont(font, 7)
    c.drawCentredString(W / 2, 11.5 * mm, "NFC  |  QR")

    c.showPage()
    c.save()
    return buf.getvalue()
