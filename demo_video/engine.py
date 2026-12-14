"""Drawing engine for the SupplyChainIQ demo video.

Everything is drawn in a 1920x1080 logical space and supersampled, so shapes
stay smooth. A canvas carries a transform (for camera moves) and an opacity
(for fades), and every primitive respects both.
"""

from __future__ import annotations

import math
from contextlib import contextmanager

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FONT_UI = "/System/Library/Fonts/SFNS.ttf"
FONT_MONO = "/System/Library/Fonts/SFNSMono.ttf"

# Palette: deep navy and teal for the product, amber for the shipping alert.
BG = (6, 19, 33)
PANEL = (13, 34, 54)
PANEL2 = (20, 47, 72)
LINE = (40, 72, 100)
TEXT = (240, 246, 250)
MUTED = (152, 174, 194)
DIM = (96, 120, 142)
TEAL = (46, 224, 200)
TEAL_D = (18, 110, 108)
AMBER = (255, 184, 92)
AMBER_D = (120, 82, 34)
GRAY = (128, 142, 156)
WHITE = (255, 255, 255)
LABEL_WHITE = (238, 244, 248)


# ---------------------------------------------------------------- easing

def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def prog(t, t0, t1):
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp((t - t0) / (t1 - t0))


def ease(p):
    p = clamp(p)
    return p * p * (3 - 2 * p)


def eio(t, t0, t1):
    return ease(prog(t, t0, t1))


def pop(p):
    """Ease out with a small overshoot, for objects that appear."""
    p = clamp(p)
    c1 = 1.1
    return 1 + (c1 + 1) * (p - 1) ** 3 + c1 * (p - 1) ** 2


def lerp(a, b, p):
    return a + (b - a) * p


def lerp_pt(a, b, p):
    return (lerp(a[0], b[0], p), lerp(a[1], b[1], p))


def lerp_col(a, b, p):
    return tuple(int(round(lerp(a[i], b[i], p))) for i in range(3))


def lerp_rect(a, b, p):
    return tuple(lerp(a[i], b[i], p) for i in range(4))


def shade(col, f):
    return tuple(int(clamp(c * f, 0, 255)) for c in col[:3])


# ---------------------------------------------------------------- paths

def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        u = i / n
        v = 1 - u
        pts.append((
            v ** 3 * p0[0] + 3 * v * v * u * p1[0] + 3 * v * u * u * p2[0] + u ** 3 * p3[0],
            v ** 3 * p0[1] + 3 * v * v * u * p1[1] + 3 * v * u * u * p2[1] + u ** 3 * p3[1],
        ))
    return pts


def path_len(pts):
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def point_at(pts, frac):
    """Point at a fraction of the arc length along a polyline."""
    frac = clamp(frac)
    target = path_len(pts) * frac
    run = 0.0
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        if run + seg >= target and seg > 0:
            return lerp_pt(pts[i], pts[i + 1], (target - run) / seg)
        run += seg
    return pts[-1]


def partial(pts, f0, f1):
    """Sub-polyline between two arc-length fractions."""
    f0, f1 = clamp(f0), clamp(f1)
    if f1 <= f0:
        return []
    total = path_len(pts)
    a, b = total * f0, total * f1
    out = []
    run = 0.0
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        s0, s1 = run, run + seg
        if seg > 0 and s1 >= a and s0 <= b:
            u0 = clamp((a - s0) / seg)
            u1 = clamp((b - s0) / seg)
            p_a = lerp_pt(pts[i], pts[i + 1], u0)
            p_b = lerp_pt(pts[i], pts[i + 1], u1)
            if not out or math.dist(out[-1], p_a) > 1e-6:
                out.append(p_a)
            out.append(p_b)
        run = s1
    return out


def resample(pts, n):
    return [point_at(pts, i / (n - 1)) for i in range(n)]


def rrect_path(x, y, w, h, r, steps=6):
    r = min(r, w / 2, h / 2)
    pts = []
    corners = [
        (x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
        (x + r, y + h - r, 90), (x + r, y + r, 180),
    ]
    for cx, cy, a0 in corners:
        for i in range(steps + 1):
            ang = math.radians(a0 + 90 * i / steps)
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    pts.append(pts[0])
    return pts


# ---------------------------------------------------------------- fonts

_fonts: dict = {}


def font(size_px, weight="Regular", mono=False):
    key = (max(1, int(round(size_px))), weight, mono)
    f = _fonts.get(key)
    if f is None:
        f = ImageFont.truetype(FONT_MONO if mono else FONT_UI, key[0])
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
        if len(_fonts) > 800:
            _fonts.clear()
        _fonts[key] = f
    return f


def text_width(s, size, weight="Regular", mono=False):
    return font(size * 4, weight, mono).getlength(s) / 4


def wrap(s, size, max_w, weight="Regular", mono=False):
    lines, cur = [], ""
    for word in s.split():
        trial = (cur + " " + word).strip()
        if cur and text_width(trial, size, weight, mono) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- canvas

class Canvas:
    def __init__(self, ss=2, background=None):
        self.ss = ss
        if background is not None:
            self.img = background.copy()
        else:
            self.img = Image.new("RGB", (W * ss, H * ss), BG)
        self.d = ImageDraw.Draw(self.img, "RGBA")
        self.a = 1.0
        self.s = 1.0
        self.tx = 0.0
        self.ty = 0.0
        self.labels: list = []

    # transform helpers
    def X(self, x):
        return (x * self.s + self.tx) * self.ss

    def Y(self, y):
        return (y * self.s + self.ty) * self.ss

    def L(self, v):
        return v * self.s * self.ss

    def P(self, p):
        return (self.X(p[0]), self.Y(p[1]))

    def C(self, color, a=1.0):
        al = self.a * a
        return (color[0], color[1], color[2], int(round(clamp(al) * 255)))

    def hidden(self, a=1.0):
        return self.a * a <= 0.004

    @contextmanager
    def fade(self, a):
        old = self.a
        self.a = old * clamp(a)
        try:
            yield
        finally:
            self.a = old

    @contextmanager
    def xf(self, scale=1.0, dx=0.0, dy=0.0, origin=(0.0, 0.0)):
        old = (self.s, self.tx, self.ty)
        ox, oy = origin
        self.tx = old[0] * (ox - ox * scale + dx) + old[1]
        self.ty = old[0] * (oy - oy * scale + dy) + old[2]
        self.s = old[0] * scale
        try:
            yield
        finally:
            self.s, self.tx, self.ty = old

    def camera(self, cx, cy, zoom):
        return self.xf(scale=zoom, origin=(cx, cy), dx=W / 2 - cx, dy=H / 2 - cy)

    # primitives
    def rect(self, x, y, w, h, fill=None, outline=None, width=1.5, r=0, a=1.0):
        if self.hidden(a) or w <= 0 or h <= 0:
            return
        x0, y0, x1, y1 = self.X(x), self.Y(y), self.X(x + w), self.Y(y + h)
        if x1 - x0 < 1 or y1 - y0 < 1:
            return
        rr = min(self.L(r), (x1 - x0) / 2, (y1 - y0) / 2)
        lw = max(1, int(round(self.L(width))))
        self.d.rounded_rectangle(
            (x0, y0, x1, y1), radius=rr,
            fill=self.C(fill, a) if fill else None,
            outline=self.C(outline, a) if outline else None,
            width=lw,
        )

    def dash_path(self, pts, color, width=1.5, dash=10, gap=8, a=1.0, offset=0.0):
        if self.hidden(a) or len(pts) < 2:
            return
        total = path_len(pts)
        if total <= 0:
            return
        period = dash + gap
        pos = -(offset % period)
        while pos < total:
            a0, a1 = max(pos, 0), min(pos + dash, total)
            if a1 > a0:
                seg = partial(pts, a0 / total, a1 / total)
                if len(seg) >= 2:
                    self.line(seg, color, width, a=a, cap=False)
            pos += period

    def dash_rect(self, x, y, w, h, color, width=1.5, r=0, dash=10, gap=8, a=1.0):
        self.dash_path(rrect_path(x, y, w, h, r), color, width, dash, gap, a)

    def line(self, pts, fill, width=2, a=1.0, cap=True):
        if self.hidden(a) or len(pts) < 2:
            return
        dev = [self.P(p) for p in pts]
        lw = max(1, int(round(self.L(width))))
        col = self.C(fill, a)
        self.d.line(dev, fill=col, width=lw, joint="curve")
        if cap and lw >= 4 and col[3] >= 250:
            rad = lw / 2
            for px, py in (dev[0], dev[-1]):
                self.d.ellipse((px - rad, py - rad, px + rad, py + rad), fill=col)

    def poly(self, pts, fill=None, outline=None, width=1.5, a=1.0):
        if self.hidden(a) or len(pts) < 3:
            return
        dev = [self.P(p) for p in pts]
        if fill:
            self.d.polygon(dev, fill=self.C(fill, a))
        if outline:
            lw = max(1, int(round(self.L(width))))
            self.d.line(dev + [dev[0]], fill=self.C(outline, a), width=lw, joint="curve")

    def circle(self, x, y, r, fill=None, outline=None, width=1.5, a=1.0):
        if self.hidden(a) or r <= 0:
            return
        cx, cy, rr = self.X(x), self.Y(y), self.L(r)
        if rr < 0.5:
            return
        lw = max(1, int(round(self.L(width))))
        self.d.ellipse(
            (cx - rr, cy - rr, cx + rr, cy + rr),
            fill=self.C(fill, a) if fill else None,
            outline=self.C(outline, a) if outline else None,
            width=lw,
        )

    def arc(self, x, y, r, start, end, color, width=2, a=1.0):
        if self.hidden(a) or r <= 0:
            return
        cx, cy, rr = self.X(x), self.Y(y), self.L(r)
        lw = max(1, int(round(self.L(width))))
        self.d.arc((cx - rr, cy - rr, cx + rr, cy + rr), start, end, fill=self.C(color, a), width=lw)

    def text(self, x, y, s, size=24, fill=TEXT, weight="Regular", anchor="la", mono=False, a=1.0):
        if self.hidden(a) or not s:
            return
        px = self.L(size)
        if px < 2:
            return
        self.d.text(
            (self.X(x), self.Y(y)), s, font=font(px, weight, mono),
            fill=self.C(fill, a), anchor=anchor,
        )

    def cover(self, color, a):
        """Wash the whole frame with a color, ignoring the transform."""
        if a <= 0.004:
            return
        self.d.rectangle((0, 0, W * self.ss, H * self.ss), fill=(color[0], color[1], color[2], int(clamp(a) * 255)))

    def output(self):
        return self.img.reduce(self.ss) if self.ss > 1 else self.img


_bg_cache: dict = {}


def background(ss):
    """Navy backdrop with a soft lighter band behind the stage."""
    img = _bg_cache.get(ss)
    if img is None:
        small = Image.new("RGB", (1, 256))
        px = small.load()
        for i in range(256):
            v = i / 255
            glow = math.exp(-((v - 0.42) / 0.38) ** 2)
            px[0, i] = tuple(int(BG[k] + (10, 16, 24)[k] * glow) for k in range(3))
        img = small.resize((W * ss, H * ss), Image.BILINEAR)
        _bg_cache[ss] = img
    return img
