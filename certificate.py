"""Draws the pass certificate as a printable A4 landscape PDF (Pillow only)."""
import hashlib
import io
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 2339, 1654          # A4 landscape at 200 dpi
DPI = 200

CREAM = (253, 250, 242)
NAVY = (22, 39, 84)
GOLD = (184, 142, 52)
GOLD_LIGHT = (232, 205, 140)
GREY = (95, 99, 110)

FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _font(names, size):
    for name in names:
        try:
            return ImageFont.truetype(os.path.join(FONT_DIR, name), size)
        except OSError:
            continue
    return ImageFont.load_default(size)


SERIF_BOLD = ["georgiab.ttf", "timesbd.ttf", "arialbd.ttf"]
SERIF = ["georgia.ttf", "times.ttf", "arial.ttf"]
SCRIPT = ["georgiaz.ttf", "georgiai.ttf", "timesbi.ttf", "ariali.ttf"]
SANS = ["segoeui.ttf", "arial.ttf"]
SANS_BOLD = ["segoeuib.ttf", "arialbd.ttf"]


def certificate_id(result):
    """Stable ID for one exam, so a resent certificate has the same number."""
    raw = f"{result['username']}|{result['start']:%Y%m%d%H%M%S}|{result.get('quiz_type', '')}"
    return "AM-" + hashlib.sha1(raw.encode()).hexdigest()[:8].upper()


def _star(draw, cx, cy, r, fill):
    import math
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.45
        a = math.pi / 2 + i * math.pi / 5
        pts.append((cx + rad * math.cos(a), cy - rad * math.sin(a)))
    draw.polygon(pts, fill=fill)


def _center(draw, y, text, font, fill):
    w = draw.textlength(text, font=font)
    draw.text(((W - w) / 2, y), text, font=font, fill=fill)


def make_certificate_pdf(result):
    """Returns the certificate as PDF bytes."""
    buf = io.BytesIO()
    draw_certificate(result).save(buf, "PDF", resolution=DPI)
    return buf.getvalue()


def draw_certificate(result):
    """Returns the certificate as a Pillow image."""
    img = Image.new("RGB", (W, H), CREAM)
    d = ImageDraw.Draw(img)

    # ---- borders ----
    d.rectangle([40, 40, W - 40, H - 40], outline=NAVY, width=18)
    d.rectangle([80, 80, W - 80, H - 80], outline=GOLD, width=6)
    d.rectangle([100, 100, W - 100, H - 100], outline=GOLD_LIGHT, width=2)
    for cx, cy in [(80, 80), (W - 80, 80), (80, H - 80), (W - 80, H - 80)]:  # corner jewels
        d.regular_polygon((cx, cy, 34), 4, rotation=45, fill=GOLD, outline=NAVY)

    # ---- heading ----
    _center(d, 190, "CERTIFICATE", _font(SERIF_BOLD, 150), NAVY)
    _center(d, 365, "OF  ACHIEVEMENT", _font(SERIF, 62), GOLD)
    d.line([(W / 2 - 330, 460), (W / 2 + 330, 460)], fill=GOLD, width=4)

    _center(d, 520, "This certificate is proudly presented to", _font(SERIF, 48), GREY)

    # ---- name ----
    name = result["username"]
    size = 150
    while size > 70 and d.textlength(name, font=_font(SCRIPT, size)) > W - 600:
        size -= 10
    _center(d, 610, name, _font(SCRIPT, size), NAVY)
    d.line([(W / 2 - 600, 800), (W / 2 + 600, 800)], fill=NAVY, width=3)

    # ---- achievement ----
    quiz = result.get("quiz_type", "Quiz")
    pct = round(100 * result["score"] / result["total"])
    _center(d, 840, f"for successfully passing the {quiz} quiz", _font(SERIF, 52), GREY)
    _center(d, 925, f"with a score of {result['score']} / {result['total']}  ({pct}%)",
            _font(SERIF_BOLD, 64), NAVY)
    _center(d, 1030, "completed under live attention monitoring", _font(SANS, 38), GREY)

    # ---- bottom row: date | seal | issuer ----
    base_y = 1330
    small = _font(SANS, 36)
    label = _font(SANS_BOLD, 34)

    left_x = 560
    date_text = result["end"].strftime("%d %B %Y")
    dw = d.textlength(date_text, font=_font(SERIF_BOLD, 46))
    d.text((left_x - dw / 2, base_y - 70), date_text, font=_font(SERIF_BOLD, 46), fill=NAVY)
    d.line([(left_x - 250, base_y), (left_x + 250, base_y)], fill=GREY, width=3)
    lw = d.textlength("DATE", font=label)
    d.text((left_x - lw / 2, base_y + 16), "DATE", font=label, fill=GREY)

    right_x = W - 560
    issuer = "Attention Monitor"
    iw = d.textlength(issuer, font=_font(SCRIPT, 56))
    d.text((right_x - iw / 2, base_y - 80), issuer, font=_font(SCRIPT, 56), fill=NAVY)
    d.line([(right_x - 250, base_y), (right_x + 250, base_y)], fill=GREY, width=3)
    lw = d.textlength("ISSUED BY", font=label)
    d.text((right_x - lw / 2, base_y + 16), "ISSUED BY", font=label, fill=GREY)

    # seal
    sx, sy, r = W / 2, base_y - 30, 150
    for i, (col, rad) in enumerate([(GOLD, r), (NAVY, r - 18), (GOLD, r - 30)]):
        d.ellipse([sx - rad, sy - rad, sx + rad, sy + rad], fill=col if i != 1 else None,
                  outline=col, width=10 if i == 1 else 0)
    d.ellipse([sx - r + 44, sy - r + 44, sx + r - 44, sy + r - 44], outline=CREAM, width=4)
    seal_font = _font(SERIF_BOLD, 40)
    tw = d.textlength("PASSED", font=seal_font)
    d.text((sx - tw / 2, sy - 22), "PASSED", font=seal_font, fill=CREAM)
    for dx in (-42, 0, 42):  # three stars above the word
        _star(d, sx + dx, sy - 52, 16, CREAM)
    for dx in (-42, 0, 42):  # and three below
        _star(d, sx + dx, sy + 52, 12, CREAM)

    # ---- certificate id ----
    cid = f"Certificate ID: {certificate_id(result)}"
    cw = d.textlength(cid, font=small)
    d.text(((W - cw) / 2, H - 175), cid, font=small, fill=GREY)
    return img
