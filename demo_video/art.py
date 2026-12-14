"""Supply chain artwork and interface widgets for the demo video.

Goods are drawn in a flat isometric style: parcels are records, totes are
batches, and buildings are the stops along the chain. All of it is generic
illustration with no real carriers, logos, or locations.
"""

from __future__ import annotations

import math

from engine import (
    AMBER, BG, LABEL_WHITE, LINE, PANEL, TEAL, TEXT, WHITE,
    clamp, lerp_col, shade, text_width,
)

AX = (0.866, -0.5)   # isometric axis running up and to the right
BX = (-0.866, -0.5)  # isometric axis running up and to the left

PARCEL = {
    "teal": (70, 194, 184),
    "amber": AMBER,
    "gray": (132, 144, 158),
}


def iso_pt(x, y, a=0.0, b=0.0, up=0.0):
    return (x + AX[0] * a + BX[0] * b, y + AX[1] * a + BX[1] * b - up)


def iso_box(c, x, y, w, d, h, base, a=1.0):
    """Box whose nearest bottom corner sits at (x, y)."""
    left, right = shade(base, 0.74), shade(base, 0.54)

    def p(aa, bb, uu):
        return iso_pt(x, y, aa, bb, uu)

    c.poly([p(0, 0, 0), p(0, d, 0), p(0, d, h), p(0, 0, h)], fill=left, a=a)
    c.poly([p(0, 0, 0), p(w, 0, 0), p(w, 0, h), p(0, 0, h)], fill=right, a=a)
    c.poly([p(0, 0, h), p(w, 0, h), p(w, d, h), p(0, d, h)], fill=base, a=a)


def face_right(c, x, y, u0, u1, v0, v1, fill, a=1.0):
    """Parallelogram on the right-hand face of a box at (x, y)."""
    c.poly([iso_pt(x, y, u0, 0, v0), iso_pt(x, y, u1, 0, v0),
            iso_pt(x, y, u1, 0, v1), iso_pt(x, y, u0, 0, v1)], fill=fill, a=a)


def face_left(c, x, y, u0, u1, v0, v1, fill, a=1.0):
    c.poly([iso_pt(x, y, 0, u0, v0), iso_pt(x, y, 0, u1, v0),
            iso_pt(x, y, 0, u1, v1), iso_pt(x, y, 0, u0, v1)], fill=fill, a=a)


# ---------------------------------------------------------------- goods

def parcel(c, cx, by, s=1.0, kind="teal", label=True, a=1.0):
    """A record. (cx, by) is the nearest bottom corner."""
    if s <= 0.02:
        return
    w = d = 24 * s
    h = 20 * s
    base = PARCEL[kind]
    iso_box(c, cx, by, w, d, h, base, a)
    c.poly([iso_pt(cx, by, 0, d * 0.4, h), iso_pt(cx, by, w, d * 0.4, h),
            iso_pt(cx, by, w, d * 0.6, h), iso_pt(cx, by, 0, d * 0.6, h)],
           fill=shade(base, 1.22), a=a)
    if label:
        face_right(c, cx, by, w * 0.2, w * 0.82, h * 0.25, h * 0.72, LABEL_WHITE, a)


def parcel_label_center(cx, by, s=1.0):
    return iso_pt(cx, by, 24 * s * 0.51, 0, 20 * s * 0.485)


def tote(c, cx, by, s=1.0, a=1.0):
    """A sealed batch."""
    if s <= 0.02:
        return
    w = d = 32 * s
    h = 20 * s
    iso_box(c, cx, by, w, d, h, (30, 132, 158), a)
    lx, ly = iso_pt(cx, by, -1.5 * s, -1.5 * s, h)
    iso_box(c, lx, ly, w + 3 * s, d + 3 * s, 5 * s, TEAL, a)
    face_right(c, cx, by, w * 0.3, w * 0.72, h * 0.2, h * 0.7, LABEL_WHITE, a)


def order_box(c, cx, by, s=1.0, closed=0.0, a=1.0):
    """The box that gathers several order items into one order."""
    w = d = 64 * s
    h = 46 * s
    base = (62, 146, 172)
    iso_box(c, cx, by, w, d, h, base, a)
    m = 5 * s
    c.poly([iso_pt(cx, by, m, m, h), iso_pt(cx, by, w - m, m, h),
            iso_pt(cx, by, w - m, d - m, h), iso_pt(cx, by, m, d - m, h)],
           fill=(8, 24, 40), a=a * (1 - closed))
    if closed > 0:
        c.poly([iso_pt(cx, by, 0, d * 0.42, h), iso_pt(cx, by, w, d * 0.42, h),
                iso_pt(cx, by, w, d * 0.58, h), iso_pt(cx, by, 0, d * 0.58, h)],
               fill=shade(base, 1.3), a=a * closed)
    face_right(c, cx, by, w * 0.22, w * 0.78, h * 0.28, h * 0.7, LABEL_WHITE, a)


# ---------------------------------------------------------------- buildings

def _front(cx, w, d):
    """Front corner x that centers a w-by-d footprint on cx."""
    return cx + 0.866 * (d - w) / 2


def warehouse(c, cx, by, s=1.0, a=1.0, base=(44, 98, 134), doors=3, w=150, d=100, h=68):
    w, d, h = w * s, d * s, h * s
    x = _front(cx, w, d)
    iso_box(c, x, by, w, d, h, base, a)
    c.poly([iso_pt(x, by, 0, 0, h), iso_pt(x, by, w, 0, h),
            iso_pt(x, by, w, d * 0.12, h), iso_pt(x, by, 0, d * 0.12, h)],
           fill=TEAL, a=a * 0.85)
    span = 0.84 / max(1, doors)
    for i in range(doors):
        u0 = w * (0.08 + i * span)
        face_right(c, x, by, u0, u0 + w * span * 0.72, 0, h * 0.56, (10, 28, 44), a)
    face_left(c, x, by, d * 0.15, d * 0.85, h * 0.52, h * 0.74, shade(base, 1.5), a * 0.8)
    return x


def factory(c, cx, by, s=1.0, a=1.0):
    w, d, h = 112 * s, 84 * s, 52 * s
    base = (40, 88, 122)
    x = _front(cx, w, d)
    iso_box(c, x, by, w, d, h, base, a)
    for i in range(3):
        face_right(c, x, by, w * (0.1 + i * 0.3), w * (0.3 + i * 0.3), h * 0.35, h * 0.72,
                   shade(base, 1.7), a * 0.85)
    px, py = iso_pt(x, by, w * 0.62, d * 0.55, h)
    iso_box(c, px, py, 16 * s, 16 * s, 46 * s, (58, 112, 146), a)
    px, py = iso_pt(x, by, w * 0.3, d * 0.55, h)
    iso_box(c, px, py, 16 * s, 16 * s, 30 * s, (58, 112, 146), a)


def house(c, cx, by, s=1.0, a=1.0, roof=(58, 150, 160)):
    w, d, h, rh = 54 * s, 48 * s, 32 * s, 24 * s
    base = (52, 104, 138)
    x = _front(cx, w, d)
    iso_box(c, x, by, w, d, h, base, a)
    r0 = iso_pt(x, by, 0, d / 2, h + rh)
    r1 = iso_pt(x, by, w, d / 2, h + rh)
    c.poly([r0, r1, iso_pt(x, by, w, d, h), iso_pt(x, by, 0, d, h)], fill=shade(roof, 0.7), a=a)
    c.poly([iso_pt(x, by, 0, 0, h), iso_pt(x, by, 0, d, h), r0], fill=shade(base, 0.74), a=a)
    c.poly([iso_pt(x, by, 0, 0, h), iso_pt(x, by, w, 0, h), r1, r0], fill=roof, a=a)
    face_right(c, x, by, w * 0.38, w * 0.62, 0, h * 0.62, (10, 28, 44), a)


def truck_iso(c, cx, by, s=1.0, a=1.0, body=(214, 226, 234)):
    tw, td, th = 44 * s, 20 * s, 22 * s
    cw, ch = 13 * s, 16 * s
    x = _front(cx, tw + cw, td)
    kx, ky = iso_pt(x, by, tw + 2 * s, 0, 0)
    iso_box(c, kx, ky, cw, td, ch, TEAL, a)
    iso_box(c, x, by, tw, td, th, body, a)
    for u in (9 * s, tw - 7 * s, tw + 9 * s):
        wx, wy = iso_pt(x, by, u, 0, 1 * s)
        c.circle(wx, wy, 4.6 * s, fill=(8, 18, 30), a=a)


def truck_flat(c, x, y, s=1.0, col=TEAL, a=1.0):
    """Side-view truck for the progress line. (x, y) is the middle of the wheelbase."""
    c.rect(x - 24 * s, y - 25 * s, 30 * s, 19 * s, fill=col, r=3 * s, a=a)
    c.rect(x + 8 * s, y - 20 * s, 15 * s, 14 * s, fill=shade(col, 0.72), r=3 * s, a=a)
    c.rect(x + 14 * s, y - 17.5 * s, 7 * s, 6 * s, fill=BG, r=1.5 * s, a=a)
    for wx in (x - 14 * s, x + 14 * s):
        c.circle(wx, y - 4.5 * s, 5 * s, fill=TEXT, a=a)
        c.circle(wx, y - 4.5 * s, 2 * s, fill=BG, a=a)


# ---------------------------------------------------------------- widgets

def panel(c, x, y, w, h, fill=PANEL, outline=LINE, r=18, a=1.0, width=1.5):
    c.rect(x, y, w, h, fill=fill, outline=outline, width=width, r=r, a=a)


def pill(c, x, y, text, color=AMBER, size=17, anchor="l", a=1.0, weight="Semibold"):
    """Rounded label centered on y. Returns its width."""
    w = text_width(text, size, weight) + 28
    h = size + 15
    x0 = x if anchor == "l" else x - w if anchor == "r" else x - w / 2
    c.rect(x0, y - h / 2, w, h, fill=lerp_col(BG, color, 0.13), outline=color, width=1.5, r=h / 2, a=a)
    c.text(x0 + w / 2, y, text, size, color, weight, "mm", a=a)
    return w


def glow_rect(c, x, y, w, h, color, r=18, a=1.0):
    for i, k in enumerate((0.5, 0.26, 0.12)):
        g = 3 + i * 5
        c.rect(x - g, y - g, w + 2 * g, h + 2 * g, outline=color, width=2.5, r=r + g, a=a * k)
    c.rect(x, y, w, h, outline=color, width=2, r=r, a=a)


def checkmark(c, x, y, r, color=TEAL, a=1.0, ink=BG):
    c.circle(x, y, r, fill=color, a=a)
    c.line([(x - 0.45 * r, y + 0.02 * r), (x - 0.12 * r, y + 0.36 * r), (x + 0.48 * r, y - 0.32 * r)],
           ink, width=max(2, r * 0.24), a=a, cap=False)


def cursor(c, x, y, a=1.0, s=1.0):
    pts = [(0, 0), (0, 27), (7, 21), (12, 32), (17, 30), (12, 19), (21, 19)]
    dev = [(x + px * s, y + py * s) for px, py in pts]
    c.poly(dev, fill=WHITE, outline=(6, 16, 28), width=2, a=a)


def ripple(c, x, y, p, color=TEAL):
    if 0 < p < 1:
        c.circle(x, y, 10 + 36 * p, outline=color, width=3, a=1 - p)


def conveyor(c, x0, x1, y, phase=0.0, h=20, a=1.0):
    """A belt whose chevrons travel to the right."""
    if x1 - x0 < 8:
        return
    c.rect(x0, y, x1 - x0, h, fill=(15, 40, 62), outline=LINE, width=1.5, r=h / 2, a=a)
    step = 38
    xx = x0 + 16 + (phase % step)
    while xx < x1 - 14:
        edge = clamp(min(xx - x0 - 10, x1 - xx - 10) / 30)
        c.line([(xx - 4, y + 5.5), (xx + 2, y + h / 2), (xx - 4, y + h - 5.5)],
               (62, 104, 136), width=2, a=a * edge, cap=False)
        xx += step


def arrow_head(c, tip, direction, size, color, a=1.0):
    ang = math.atan2(direction[1], direction[0])
    pts = [tip]
    for off in (2.55, -2.55):
        pts.append((tip[0] + size * math.cos(ang + off), tip[1] + size * math.sin(ang + off)))
    c.poly(pts, fill=color, a=a)


def number(v):
    return f"{int(round(v)):,}"
