"""The six scenes of the SupplyChainIQ demo video, plus the frame around them.

Scene timings, on-screen text, figures, and labels follow `marketting.md`.
Animation is cued from the narration timing so pictures land with the words.
Each scene ends by handing one supply chain object to the next scene.
"""

from __future__ import annotations

import math

import narration
from art import (
    arrow_head, checkmark, conveyor, cursor, factory, glow_rect, house, number, order_box,
    panel, parcel, parcel_label_center, pill, ripple, tote, truck_flat, truck_iso, warehouse,
)
from engine import (
    AMBER, AMBER_D, BG, DIM, GRAY, LABEL_WHITE, LINE, MUTED, PANEL, PANEL2, TEAL, TEAL_D, TEXT,
    Canvas, H, W, background, bezier, clamp, eio, lerp, lerp_col, lerp_pt, lerp_rect, point_at,
    pop, prog, resample, text_width, wrap,
)

STARTS = [0, 18, 38, 68, 102, 145]
DURS = [18, 20, 30, 34, 43, 35]
TOTAL = 180.0
STOPS = ["Decision", "Data", "Replay", "Pipeline", "Incident", "Outcomes"]

# Narration cues, as seconds from the start of each scene. The fallback values
# keep still frames renderable before the voiceover has been synthesized.
_FALLBACK = [
    [(0.7, 3.26), (4.06, 7.34), (8.14, 16.26)],
    [(-0.8, 2.72), (3.25, 11.66), (12.19, 19.4)],
    [(0.6, 4.56), (5.56, 13.13), (14.13, 16.16), (17.16, 22.71), (23.71, 27.39)],
    [(0.9, 3.26), (5.39, 12.03), (14.16, 19.06), (21.19, 24.31), (26.44, 32.6)],
    [(0.6, 7.21), (11.01, 17.64), (21.44, 27.39), (31.19, 35.78)],
    [(0.8, 5.55), (7.75, 19.98), (22.18, 27.34)],
]
_timing = narration.load_timing()
if _timing:
    CUES = [[(s["start"] - sc["start"], s["end"] - sc["start"]) for s in sc["sentences"]]
            for sc in _timing["scenes"]]
    CAPTIONS = _timing["captions"]
else:
    CUES, CAPTIONS = _FALLBACK, []


def cue(scene, sentence):
    return CUES[scene][sentence][0]


def cue_end(scene, sentence):
    return CUES[scene][sentence][1]


def locate(t):
    t = clamp(t, 0, TOTAL - 1e-6)
    i = max(k for k in range(6) if STARTS[k] <= t)
    return i, t - STARTS[i]


def sfx_ticks():
    """Moments that get a soft scanner tick in the soundtrack."""
    return [
        STARTS[0] + 10.4,                # the manager selects the alert
        STARTS[2] + cue(2, 4) + 1.7,     # the checkpoint locks
        STARTS[3] + cue(3, 1) + 1.6,     # a record passes validation
        STARTS[4] + cue(4, 3) + 2.8,     # the manager approves
    ]


# ================================================================ frame

def headline(c, text, a=1.0):
    c.text(64, 128 + (1 - a) * 12, text, 46, TEXT, "Bold", "lm", a=a)


def chrome(c, t):
    i, lt = locate(t)
    # Corner tag: the project name and what it is, in every scene.
    c.rect(64, 38, 40, 40, fill=TEAL, r=10)
    cx, cy, r = 84, 58, 12
    hexagon = [(cx, cy - r), (cx + r * 0.87, cy - r / 2), (cx + r * 0.87, cy + r / 2),
               (cx, cy + r), (cx - r * 0.87, cy + r / 2), (cx - r * 0.87, cy - r / 2)]
    c.poly(hexagon, outline=BG, width=2.4)
    for p in (hexagon[1], hexagon[3], hexagon[5]):
        c.line([(cx, cy), p], BG, 2.4, cap=False)
    x = 120
    c.text(x, 58, "SupplyChain", 30, TEXT, "Semibold", "lm")
    x += text_width("SupplyChain", 30, "Semibold")
    c.text(x, 58, "IQ", 30, TEAL, "Semibold", "lm")
    x += text_width("IQ", 30, "Semibold") + 14
    c.text(x, 59, "·  Supply chain control tower", 23, MUTED, "Regular", "lm")

    x = 1856
    for text, color in reversed(c.labels):
        x -= pill(c, x, 58, text, color, anchor="r") + 10

    # Route line: a truck reaches one stop per scene.
    x0, x1, y = 110, 1810, 1014

    def stop_x(k):
        return x0 + (x1 - x0) * k / 6

    tx = lerp(stop_x(i), stop_x(i + 1), lt / DURS[i])
    c.line([(x0, y), (x1, y)], LINE, 3)
    c.line([(x0, y), (tx, y)], TEAL, 3)
    c.circle(x0, y, 4, fill=TEAL)
    for k in range(1, 7):
        sx = stop_x(k)
        reached = tx >= sx - 0.5
        current = k == i + 1
        c.circle(sx, y, 7, fill=TEAL if reached else BG,
                 outline=TEAL if (reached or current) else DIM, width=2)
        c.text(sx, y + 27, STOPS[k - 1], 16,
               TEXT if current else MUTED if reached else DIM,
               "Semibold" if current else "Regular", "mm")
    truck_flat(c, tx - 24, y - 3, 0.95)


def captions(c, t):
    active = None
    for k, cap in enumerate(CAPTIONS):
        if cap["start"] <= t:
            active = k
        else:
            break
    if active is None:
        return
    cap = CAPTIONS[active]
    a = 1.0
    if active == 0 or CAPTIONS[active - 1]["end"] < cap["start"] - 0.2:
        a = prog(t, cap["start"], cap["start"] + 0.12)
    last = active == len(CAPTIONS) - 1
    if last or CAPTIONS[active + 1]["start"] > cap["end"] + 0.2:
        a *= 1 - prog(t, cap["end"] + 0.15, cap["end"] + 0.4)
    if a <= 0:
        return
    lines = wrap(cap["text"], 32, 1500, "Medium")
    w = max(text_width(line, 32, "Medium") for line in lines) + 56
    h = len(lines) * 44 + 22
    c.rect(960 - w / 2, 916 - h / 2, w, h, fill=(3, 10, 20), r=12, a=0.8 * a)
    for k, line in enumerate(lines):
        c.text(960, 916 + (k - (len(lines) - 1) / 2) * 44, line, 32, TEXT, "Medium", "mm", a=a)


# ================================================================ network map

SUPPLIERS = [(270, 400), (270, 650)]
HUB = (700, 535)
CARRIER = (1110, 535)
CUSTOMERS = [(1640, 310), (1640, 455), (1640, 600), (1640, 745)]
MODES = ["Same Day", "First Class", "Second Class", "Standard Class"]


def _routes():
    out = []
    for sx, sy in SUPPLIERS:
        out.append(bezier((sx + 70, sy), (sx + 240, sy), (HUB[0] - 260, HUB[1]), (HUB[0] - 95, HUB[1])))
    out.append([(HUB[0] + 95, 535), (CARRIER[0] - 80, 535)])
    for cx, cy in CUSTOMERS:
        out.append(bezier((CARRIER[0] + 80, 535), (CARRIER[0] + 300, 535), (cx - 320, cy), (cx - 55, cy)))
    return out


ROUTES = _routes()           # 0-1 suppliers, 2 trunk, 3-6 shipping modes; 6 is Standard Class
ROUTES_N = [resample(r, 30) for r in ROUTES]
AMBER_ROUTE = resample(ROUTES[6], 40)
UNDERLINE = (640, 1280, 588)  # the closing wordmark's underline: x0, x1, y


def draw_network(c, t, amber=1.0, conv=0.0):
    """The supplier-to-customer map. `conv` gathers the routes into the closing underline."""
    rest = 1 - clamp(conv * 1.8)
    if rest > 0:
        with c.fade(rest):
            for gx in range(40, 1920, 52):
                for gy in range(196, 880, 52):
                    c.circle(gx, gy, 1.7, fill=(28, 54, 78))
    seg = (UNDERLINE[1] - UNDERLINE[0]) / len(ROUTES)
    for k, route in enumerate(ROUTES):
        late = k == 6
        if conv > 0:
            sx = UNDERLINE[0] + k * seg
            target = [(sx + 3 + (seg - 6) * j / 29, UNDERLINE[2]) for j in range(30)]
            pts = [lerp_pt(p, q, conv) for p, q in zip(ROUTES_N[k], target)]
        else:
            pts = route
        al = 1.0
        if late:
            al = amber * (1.0 if conv > 0 else 0.72 + 0.28 * math.sin(t * 4.2))
        c.line(pts, AMBER if late else (30, 140, 134), width=lerp(5 if late else 4, 7, conv), a=al)
    if rest <= 0:
        return
    with c.fade(rest):
        for k, route in enumerate(ROUTES):
            late = k == 6
            for j in range(2):
                u = (t * (0.05 if late else 0.13) + j / 2 + k * 0.37) % 1
                px, py = point_at(route, u)
                edge = clamp(min(u, 1 - u) * 7)
                parcel(c, px, py + 10, 0.8, "amber" if late else "teal",
                       a=edge * (amber if late else 1.0))
        for j, (cx, cy) in enumerate(CUSTOMERS):
            px, py = point_at(ROUTES[3 + j], 0.7)
            pill(c, px, py - 28, MODES[j], AMBER if j == 3 else MUTED, size=15, anchor="m")
        for sx, sy in SUPPLIERS:
            factory(c, sx, sy + 34)
        warehouse(c, HUB[0], HUB[1] + 48, 1.15)
        warehouse(c, CARRIER[0] - 10, CARRIER[1] + 34, 0.78, base=(40, 90, 126), doors=2)
        truck_iso(c, CARRIER[0] + 58, CARRIER[1] + 62)
        for cx, cy in CUSTOMERS:
            house(c, cx, cy + 24)
        for x, name in ((270, "SUPPLIER"), (700, "WAREHOUSE"), (1110, "CARRIER"), (1640, "CUSTOMER")):
            c.text(x, 842, name, 16, MUTED, "Semibold", "mm")


# ================================================================ scene 1

CARD_W, CARD_H, CARD_Y = 540, 200, 232
CARD1_START = (250, CARD_Y, CARD_W, CARD_H)   # where scene 2 picks up the transaction card

S1_Y0, S1_YTOP = 770.0, 350.0


def _rate_y(v):
    return S1_Y0 - v / 70 * (S1_Y0 - S1_YTOP)


def _trend_y(x):
    yb, ya = _rate_y(38.73), _rate_y(55.94)
    p = clamp((x - 780) / 140)
    return lerp(yb, ya, p * p * (3 - 2 * p))


def scene1(c, t):
    c.labels = [("Illustration", MUTED)] if t < 4.3 else [("Product preview", AMBER), ("Simulated replay", AMBER)]
    tr = eio(t, 17.1, 17.95)

    # Establishing shot, then a push-in on the Standard Class route.
    na = eio(t, 0.0, 0.7) * (1 - eio(t, 3.5, 4.4))
    cam = eio(t, 3.0, 4.5)
    zoom, cx, cy = 1 + 0.7 * cam, lerp(960, 1380, cam), lerp(540, 640, cam)
    m = eio(t, 3.3, 4.6)
    if na > 0:
        with c.fade(na), c.camera(cx, cy, zoom):
            draw_network(c, t, amber=0.0 if m > 0 else 1.0)

    da = eio(t, 3.9, 4.8) * (1 - eio(t, 17.15, 17.6))
    lx, ly = parcel_label_center(1254, 812, 0.8)
    if da > 0:
        with c.fade(da), c.xf(scale=1 + 1.8 * tr, origin=(lx, ly)):
            _s1_dashboard(c, t, m)

    # The amber route becomes the baseline of the trend line.
    if 0 < m < 1:
        base = [(170 + 330 * k / 39, _trend_y(170)) for k in range(40)]
        src = [((p[0] - cx) * zoom + W / 2, (p[1] - cy) * zoom + H / 2) for p in AMBER_ROUTE]
        pts = [lerp_pt(p, q, m) for p, q in zip(src, base)]
        c.line(pts, lerp_col(AMBER, TEAL, m), width=5)

    headline(c, "Late shipping is rising. Where should we investigate?",
             eio(t, 4.4, 5.1) * (1 - eio(t, 16.75, 17.1)))

    # Hand-off: the parcel's shipping label grows into the transaction source card.
    if t >= 17.1:
        rect = lerp_rect((lx - 6.5, ly - 4.5, 13, 9), CARD1_START, tr)
        c.rect(*rect, fill=lerp_col(LABEL_WHITE, PANEL, eio(t, 17.3, 17.9)),
               outline=LINE, r=lerp(1.5, 18, tr))


def _s1_dashboard(c, t, m):
    panel(c, 64, 225, 1116, 625)
    c.text(96, 262, "STANDARD CLASS", 16, TEAL, "Semibold", "lm")
    c.text(96, 300, "Late source-record rate", 30, TEXT, "Semibold", "lm")
    pill(c, 1152, 268, "Injected test scenario · source-record rate", AMBER, anchor="r")
    for v in (0, 20, 40, 60):
        y = _rate_y(v)
        c.line([(170, y), (1130, y)], LINE, 1.5, a=0.7, cap=False)
        c.text(150, y, f"{v}%", 17, DIM, "Regular", "rm")
    c.text(1130, 806, "Replay steps →", 17, DIM, "Regular", "rm")

    xe = 500 if t < 4.7 else lerp(500, 1130, eio(t, 4.7, 7.3))
    if m >= 1:
        xs = [170 + k * 6 for k in range(int((xe - 170) / 6) + 1)] + [xe]
        teal_part = [(x, _trend_y(x)) for x in xs if x <= 780]
        amber_part = [(x, _trend_y(x)) for x in xs if x >= 780]
        c.line(teal_part, TEAL, 5)
        if len(amber_part) >= 2:
            c.line(amber_part, AMBER, 5)
        if xe < 1130:
            c.circle(xe, _trend_y(xe), 7, fill=AMBER if xe > 780 else TEAL)
    c.text(475, _rate_y(38.73) - 30, "38.73%", 28, TEAL, "Bold", "mm", a=eio(t, 4.9, 5.4))
    mark = eio(t, 5.6, 6.0)
    c.dash_path([(780, 362), (780, S1_Y0)], DIM, 1.5, 7, 7, a=mark)
    c.text(790, 374, "Injected batch", 16, DIM, "Regular", "lm", a=mark)
    c.text(1025, _rate_y(55.94) - 32, "55.94%", 32, AMBER, "Bold", "mm", a=eio(t, 7.1, 7.6))
    # The alert marker pulses once.
    ya = _rate_y(55.94)
    c.circle(920, ya, 10 * pop(prog(t, 7.2, 7.6)), fill=AMBER, outline=BG, width=3, a=prog(t, 7.2, 7.4))
    p = prog(t, 7.4, 8.6)
    if 0 < p < 1:
        c.circle(920, ya, 10 + 48 * p, outline=AMBER, width=4, a=1 - p)

    ap = eio(t, 7.5, 8.2)
    with c.fade(ap), c.xf(dx=(1 - ap) * 70):
        panel(c, 1204, 225, 652, 290, outline=AMBER_D)
        pill(c, 1232, 266, "ALERT · STANDARD CLASS", AMBER)
        c.text(1232, 342, "+17.21 pp", 68, AMBER, "Bold", "lm")
        c.text(1232, 402, "Change in late source-record rate", 22, MUTED, "Regular", "lm")
        hit = eio(t, 10.4, 10.6)
        c.rect(1232, 436, 596, 56, fill=lerp_col((16, 58, 70), (30, 112, 112), hit), outline=TEAL, r=12)
        c.text(1530, 464, "Review affected segment →", 22, lerp_col(TEAL, TEXT, hit), "Semibold", "mm")

    dp = eio(t, 10.8, 11.6)
    with c.fade(dp), c.xf(dx=(1 - dp) * 140):
        panel(c, 1204, 535, 652, 315)
        c.text(1232, 568, "AFFECTED SEGMENT · SHIPPING MODE", 16, TEAL, "Semibold", "lm")
        for k, mode in enumerate(MODES):
            y0 = 592 + k * 60
            ra = eio(t, 11.2 + k * 0.18, 11.6 + k * 0.18)
            if k == 3:
                c.rect(1222, y0, 616, 52, fill=lerp_col(PANEL, AMBER, 0.15), outline=AMBER_D, r=10, a=ra)
                parcel(c, 1254, y0 + 40, 0.8, "amber", a=ra)
                c.text(1290, y0 + 26, mode, 22, TEXT, "Semibold", "lm", a=ra)
                c.text(1822, y0 + 26, "38.73% → 55.94%", 22, AMBER, "Bold", "rm", a=ra)
            else:
                c.circle(1254, y0 + 26, 5, fill=DIM, a=ra)
                c.text(1290, y0 + 26, mode, 22, MUTED, "Regular", "lm", a=ra)
                c.text(1822, y0 + 26, "No alert", 20, DIM, "Regular", "rm", a=ra)

    ca = eio(t, 8.7, 9.0) * (1 - eio(t, 11.6, 12.2))
    if ca > 0:
        pos = lerp_pt((1010, 700), (1568, 470), eio(t, 9.0, 10.2))
        ripple(c, pos[0], pos[1], prog(t, 10.4, 10.95))
        cursor(c, pos[0], pos[1], ca)


# ================================================================ scene 2

SLOT = [1316, 690, 64]   # transactions arrive first, so they ride furthest along the belt
LANE_UP, LANE_DN = 455, 560
BOX3 = (1500, LANE_UP + 10)                  # where scene 3 picks up the order box
LANE_RECT = (410, LANE_UP - 2, 1400, 4)

SOURCES = [
    ("TRANSACTIONS", "Historical transactions", "Order items with later shipping outcomes", "180,519", "rows"),
    ("ACCESS LOGS", "Website access logs", "Optional signal for future demand analysis", "469,977", "rows"),
    ("REFERENCE", "Data dictionary", "Explains the source fields", "52", "fields"),
]
CREDIT_SHORT = "Dataset: DataCo Smart Supply Chain · Constante, Silva, Pereira · Mendeley Data, version 5"


def _source_card(c, x, k, content=1.0, glow=0.0):
    tag, title, sub, count, unit = SOURCES[k]
    panel(c, x, CARD_Y, CARD_W, CARD_H)
    if glow > 0:
        glow_rect(c, x, CARD_Y, CARD_W, CARD_H, TEAL, a=glow)
    with c.fade(content):
        c.text(x + 28, CARD_Y + 36, tag, 16, TEAL, "Semibold", "lm")
        c.text(x + 28, CARD_Y + 78, title, 30, TEXT, "Semibold", "lm")
        c.text(x + 28, CARD_Y + 116, sub, 19, MUTED, "Regular", "lm")
        c.text(x + 28, CARD_Y + 162, count, 34, TEXT, "Bold", "lm")
        c.text(x + 40 + text_width(count, 34, "Bold"), CARD_Y + 166, unit, 20, MUTED, "Regular", "lm")
        ix, iy = x + CARD_W - 62, CARD_Y + 58
        if k == 0:
            parcel(c, ix, iy + 14, 1.15)
        elif k == 1:
            for j, wl in enumerate((34, 24, 30)):
                c.circle(ix - 22, iy - 12 + j * 13, 2.5, fill=TEAL)
                c.line([(ix - 14, iy - 12 + j * 13), (ix - 14 + wl, iy - 12 + j * 13)], MUTED, 3)
        else:
            c.rect(ix - 22, iy - 22, 44, 46, outline=MUTED, width=2.5, r=6)
            c.line([(ix - 10, iy - 22), (ix - 10, iy + 24)], MUTED, 2.5, cap=False)
            for j in range(3):
                c.line([(ix - 2, iy - 10 + j * 11), (ix + 14, iy - 10 + j * 11)], TEAL, 2.5, cap=False)


def _window(t, t0, t1, edge=0.3):
    return eio(t, t0, t0 + edge) * (1 - eio(t, t1 - edge, t1))


def scene2(c, t):
    c.labels = [("Source profile · documented", TEAL), ("Synthetic records", AMBER)]
    q1, q2 = cue(1, 1), cue(1, 2)
    t_open = max(q1 - 0.3, 2.9)
    out = eio(t, 19.1, 19.6)
    tb = eio(t, 19.1, 19.95)

    with c.fade(1 - out):
        conveyor(c, -40, 1960, CARD_Y + CARD_H + 10, phase=760 * eio(t, -0.6, 3.2), a=eio(t, 0.0, 0.5))
        xs = [lerp(250, SLOT[0], eio(t, 0.1, 1.7)),
              lerp(-600, SLOT[1], eio(t, 0.7, 2.3)),
              lerp(-600, SLOT[2], eio(t, 1.3, 2.9))]
        glows = [_window(t, t_open, q2 - 0.2), _window(t, q2 + 3.1, cue_end(1, 2)), _window(t, q2, q2 + 3.0)]
        for k in (2, 1, 0):
            _source_card(c, xs[k], k, eio(t, 0.0, 0.5) if k == 0 else 1.0, glows[k])

        # The transaction card unfolds into one order and its items.
        u = eio(t, t_open, t_open + 0.7)
        if u > 0:
            c.line([(SLOT[0] + 270, CARD_Y + CARD_H + 30), (SLOT[0] + 270, 490)], TEAL, 2.5, a=u)
            panel(c, 64, 490, 1792, 360 * u)
        with c.fade(eio(t, t_open + 0.5, t_open + 1.0)):
            c.text(96, 526, "INSIDE THE TRANSACTION FILE", 16, TEAL, "Semibold", "lm")
            pill(c, 96 + text_width("INSIDE THE TRANSACTION FILE", 16, "Semibold") + 18, 526,
                 "Synthetic example", AMBER, size=15)
            for k in range(3):
                y = 556 + k * 72
                ia = eio(t, t_open + 0.8 + k * 0.22, t_open + 1.2 + k * 0.22)
                c.rect(96, y, 480, 58, fill=PANEL2, outline=LINE, r=12, a=ia)
                parcel(c, 124, y + 45, 0.72, a=ia)
                c.text(158, y + 29, f"Order item {k + 1}", 21, TEXT, "Semibold", "lm", a=ia)
                c.text(326, y + 30, f"SYN-ITEM-00{k + 1}", 17, MUTED, "Regular", "lm", mono=True, a=ia)
                c.text(556, y + 29, f"qty {(2, 1, 3)[k]}", 18, MUTED, "Regular", "rm", a=ia)
            c.text(96, 806, CREDIT_SHORT, 15, DIM, "Regular", "lm")

            # Counts tick up to the profiled totals.
            p = eio(t, t_open + 0.6, t_open + 2.4)
            c.text(1300, 580, number(180519 * p), 64, TEXT, "Bold", "lm")
            c.text(1300, 628, "order items", 22, MUTED, "Regular", "lm")
            c.text(1300, 694, number(65752 * p), 64, TEAL, "Bold", "lm")
            c.text(1300, 742, "distinct orders", 22, MUTED, "Regular", "lm")
            c.text(1300, 794, "45,902 orders hold more than one item", 19, MUTED, "Regular", "lm",
                   a=eio(t, t_open + 4.4, t_open + 4.9))

    packed = 0
    box_a = eio(t, t_open + 1.0, t_open + 1.5)
    box_x, box_y = lerp(900, BOX3[0], tb), lerp(806, BOX3[1], tb)
    if tb <= 0:
        conveyor(c, 760, 1240, 806, phase=0, a=box_a)
    else:
        rect = lerp_rect((760, 806, 480, 20), LANE_RECT, tb)
        c.rect(*rect, fill=lerp_col((15, 40, 62), LINE, tb), r=lerp(10, 2, tb))
    order_box(c, box_x, box_y, 1.0, closed=eio(t, 18.3, 18.9), a=box_a)
    for k in range(3):
        start = t_open + 2.0 + k * 0.5
        p = eio(t, start, start + 0.9)
        if p >= 1:
            packed += 1
        elif p > 0:
            x = lerp(590, 900, p)
            y = lerp(556 + k * 72 + 46, 762, p) - 90 * math.sin(math.pi * p)
            parcel(c, x, y, 1.0)
    with c.fade(box_a * (1 - eio(t, 18.6, 19.05))):
        c.text(990, 716, f"{packed} of 3 items packed", 18, TEAL, "Semibold", "lm")
        c.text(990, 750, "One order", 28, TEXT, "Semibold", "lm")
        c.text(990, 784, "SYN-ORDER-0001", 17, MUTED, "Regular", "lm", mono=True)

    swap = eio(t, t_open - 0.1, t_open + 0.5)
    headline(c, "The DataCo Smart Supply Chain dataset", eio(t, 0.2, 0.8) * (1 - swap))
    headline(c, "180,519 order items · 65,752 distinct orders", swap * (1 - out))


# ================================================================ scene 3

STEPS = ["Profile the files", "Define KPIs", "Specify the batch contract", "Replay historical events"]
ORDER_X = [520, 720, 920, 1120, 1320]
ENVELOPE = [
    ("batch_id", "transactions_order_2015-01-01_0001"),
    ("checksum", "sha256:4be1a7d0…c09a2f"),
    ("event time", "2015-01-01 00:00  →  2015-01-06 23:59"),
    ("ingestion time", "2026-12-12 11:41 UTC"),
]


def scene3(c, t):
    c.labels = [("Simulated replay", AMBER), ("Documented milestone", TEAL)]
    e = eio(t, 29.1, 29.95)
    with c.xf(dx=-1920 * e):
        _s3_body(c, t)
    # Hand-off: the camera pans right and the sealed batch reaches the Bronze dock.
    tote_from = (1500, LANE_UP + 10)
    if e > 0:
        with c.xf(dx=1920 * (1 - e)):
            _s4_body(c, 0.0, with_tote=False)
        pos = lerp_pt(tote_from, TOTE4, e)
        tote(c, pos[0], pos[1], 1.2)
    elif t >= 28.3:
        k = prog(t, 28.3, 28.7)
        tote(c, tote_from[0], tote_from[1], 1.2 * pop(k), a=k)
    if t < 1.0:
        k = prog(t, 0.0, 0.95)
        order_box(c, lerp(BOX3[0], 2080, k * k), BOX3[1], 1.0, closed=1.0)
    headline(c, "Profile → Define → Replay → Resume", eio(t, 0.2, 0.8) * (1 - eio(t, 29.0, 29.5)))


def _s3_body(c, t):
    q = [cue(2, k) for k in range(5)]
    intro = eio(t, 0.0, 0.6)

    with c.fade(intro):
        for k, name in enumerate(STEPS):
            x = 64 + k * 454
            lit = eio(t, q[0] + 0.2 + k * 0.9, q[0] + 0.6 + k * 0.9)
            c.rect(x, 225, 430, 78, fill=lerp_col(PANEL, (14, 52, 66), lit),
                   outline=lerp_col(LINE, TEAL, lit), r=16)
            c.circle(x + 44, 264, 19, fill=lerp_col(PANEL2, TEAL, lit), outline=lerp_col(DIM, TEAL, lit))
            c.text(x + 44, 264, str(k + 1), 20, lerp_col(MUTED, BG, lit), "Bold", "mm")
            c.text(x + 80, 264, name, 22, lerp_col(MUTED, TEXT, lit), "Semibold", "lm")
            if k < 3:
                c.text(x + 442, 264, "→", 20, lerp_col(DIM, TEAL, lit), "Semibold", "mm")
        panel(c, 64, 325, 1792, 315)
        c.text(96, 357, "HISTORICAL REPLAY · EVENT TIME", 16, TEAL, "Semibold", "lm")
        c.text(1828, 357, "Right of the watermark: not yet available", 17, DIM, "Regular", "rm")
        c.text(96, LANE_UP, "ORDER CREATED", 16, MUTED, "Semibold", "lm")
        c.text(96, LANE_DN - 11, "SHIPPING OUTCOME", 16, MUTED, "Semibold", "lm")
        c.text(96, LANE_DN + 11, "AVAILABLE LATER", 16, MUTED, "Semibold", "lm")
        c.text(96, 614, "181 order batches · 181 outcome batches · 362 release steps · leakage check PASS",
               17, MUTED, "Regular", "lm")
        c.text(1828, 614, "Event time →", 17, DIM, "Regular", "rm")
        c.rect(410, LANE_DN - 2, 1400, 4, fill=LINE, r=2)
    c.rect(*LANE_RECT, fill=LINE, r=2)

    # Orders are released first. Each shipping outcome only appears once the watermark reaches it.
    px = lerp(450, 1500, eio(t, q[1] - 0.3, q[1] + 7.4))
    with c.fade(intro):
        for ox in ORDER_X:
            k = clamp((px - ox) / 40)
            sk = clamp((px - ox - 270) / 40)
            if k <= 0:
                continue
            c.dash_path([(ox + 16, LANE_UP + 12), (ox + 256, LANE_DN - 14)],
                        lerp_col(DIM, TEAL_D, sk), 2, 7, 7, a=k)
            parcel(c, ox, LANE_UP + 10, 1.15 * pop(k), a=k)
            if sk < 1:
                c.circle(ox + 270, LANE_DN, 16, fill=PANEL, a=k)
                c.dash_path([(ox + 270 + 16 * math.cos(a / 12 * math.tau),
                              LANE_DN + 16 * math.sin(a / 12 * math.tau)) for a in range(13)],
                            DIM, 2, 6, 5, a=k * (1 - sk))
                c.text(ox + 270, LANE_DN, "?", 18, DIM, "Semibold", "mm", a=k * (1 - sk))
            if sk > 0:
                checkmark(c, ox + 270, LANE_DN, 16 * pop(sk), TEAL, a=sk)
        c.rect(px, 412, 1836 - px, 182, fill=PANEL, a=0.55)
        c.line([(px, 412), (px, 594)], TEAL, 3)
        pill(c, px, 392, "Simulation watermark", TEAL, size=15, anchor="m")

    # Both lower cards wait dimmed, then light up when the voiceover reaches them.
    ea = eio(t, q[2] - 0.5, q[2] + 0.1)
    with c.fade(intro * lerp(0.45, 1.0, ea)):
        panel(c, 64, 660, 870, 190, outline=lerp_col(LINE, TEAL_D, ea))
        c.text(96, 692, "SAMPLE BATCH ENVELOPE", 16, TEAL, "Semibold", "lm")
        pill(c, 906, 692, "Synthetic values", AMBER, size=15, anchor="r")
        reveal = [q[2] + 0.3, q[2] + 1.15, q[3] + 0.2, q[3] + 2.5]
        for k, (key, value) in enumerate(ENVELOPE):
            y = 730 + k * 30
            ra = eio(t, reveal[k], reveal[k] + 0.35)
            c.rect(82, y - 11, 3, 22, fill=TEAL, a=ra * (1 - 0.6 * eio(t, reveal[k] + 0.8, reveal[k] + 1.6)))
            c.text(96, y, key, 18, MUTED, "Regular", "lm", mono=True, a=ra)
            c.text(290, y, value, 18, TEXT, "Regular", "lm", mono=True, a=ra)

    # The documented checkpoint demo: three steps, stop, then two more from the checkpoint.
    ka = eio(t, q[4] - 0.6, q[4])
    fill_at = [q[4] + 0.3, q[4] + 0.75, q[4] + 1.2, q[4] + 2.9, q[4] + 3.35]
    t_flag, t_resume = q[4] + 1.7, q[4] + 2.6
    with c.fade(intro * lerp(0.45, 1.0, ka)):
        panel(c, 958, 660, 898, 190, outline=lerp_col(LINE, TEAL_D, ka))
        c.text(990, 692, "CHECKPOINT DEMO", 16, TEAL, "Semibold", "lm")
        pill(c, 1828, 692, "Documented run", TEAL, size=15, anchor="r")
        c.line([(1022, 760), (1342, 760)], LINE, 3)
        done = sum(1 for f in fill_at if t >= f + 0.3)
        if done:
            c.line([(1022, 760), (1022 + 80 * (done - 1), 760)], TEAL, 3)
        for k in range(5):
            f = eio(t, fill_at[k], fill_at[k] + 0.3)
            c.circle(1022 + k * 80, 760, 17, fill=lerp_col(PANEL2, TEAL, f), outline=lerp_col(DIM, TEAL, f), width=2)
            c.text(1022 + k * 80, 760, str(k + 1), 18, lerp_col(MUTED, BG, f), "Bold", "mm")
        fl = prog(t, t_flag, t_flag + 0.35)
        if fl > 0:
            fx = 1022 + 2 * 80 + 40
            c.line([(fx, 790), (fx, 790 - 62 * pop(fl))], TEXT, 2.5, a=fl)
            c.poly([(fx, 728), (fx + 24, 737), (fx, 746)], fill=TEAL, a=fl)
        c.text(1022, 818, "5 of 362 release steps", 17, MUTED, "Regular", "lm", mono=True,
               a=eio(t, fill_at[4] + 0.3, fill_at[4] + 0.7))
        lines = [("Release 3 steps, then stop", q[4] - 0.2),
                 ("Checkpoint saved at step 3", t_flag),
                 ("Resume with steps 4 and 5 only", t_resume)]
        for k, (text, when) in enumerate(lines):
            la = eio(t, when, when + 0.4)
            c.circle(1436, 740 + k * 34, 4, fill=TEAL, a=la)
            c.text(1452, 740 + k * 34, text, 19, TEXT, "Regular", "lm", a=la)


# ================================================================ scene 4

STATION_X = [182, 441, 701, 960, 1219, 1479, 1738]
STATIONS = [
    ("Historical replay", "Orders, then outcomes", False),
    ("Airflow", "Schedules and retries", True),
    ("Bronze", "Receiving dock", False),
    ("Silver", "Inspection and sorting", True),
    ("Gold", "Dispatch shelf", True),
    ("FastAPI", "Serves published results", True),
    ("Next.js", "Dashboard", True),
]
BELT4 = 652
TOTE4 = (606, BELT4 + 10)                      # where the batch tote reaches the Bronze dock
SHELF_TILES = [(1169, 530), (1205, 530), (1241, 530), (1169, 576), (1205, 576)]
KPI_RECTS = [(64 + k * 363, 225, 340, 118) for k in range(5)]
BOOTSTRAP = [("order_items", 180519), ("access_logs", 469977), ("data_dictionary", 52)]


def scene4(c, t):
    c.labels = [("Illustration", MUTED), ("Dashed outline = planned", AMBER)]
    e = eio(t, 33.15, 33.95)
    with c.fade(1 - eio(t, 33.15, 33.6)):
        _s4_body(c, t)
    # Hand-off: tiles leave the Gold shelf and become the Executive Overview KPI tiles.
    if e > 0:
        for (sx, sy), target in zip(SHELF_TILES, KPI_RECTS):
            rect = lerp_rect((sx, sy, 30, 16), target, e)
            c.rect(*rect, fill=lerp_col(TEAL, PANEL, eio(t, 33.3, 33.9)), outline=LINE, r=lerp(3, 16, e))
    headline(c, "Bronze preserves · Silver validates · Gold serves",
             eio(t, 0.2, 0.8) * (1 - eio(t, 33.1, 33.5)))


def _s4_body(c, t, with_tote=True):
    q = [cue(3, k) for k in range(5)]
    appear = [0.0, 1.5, 0.0, 1.9, 2.3, 2.7, 3.1]

    panel(c, 64, 225, 1792, 76)
    pill(c, 92, 263, "Documented", TEAL, size=15)
    c.text(222, 263, "Bronze bootstrap", 24, TEXT, "Semibold", "lm")
    p = eio(t, 0.4, 2.2)
    for k, (name, total) in enumerate(BOOTSTRAP):
        x = 560 + k * 430
        c.text(x, 264, name, 18, MUTED, "Regular", "lm", mono=True)
        c.text(x + text_width(name, 18, "Regular", True) + 16, 263, number(total * p), 26, TEXT, "Bold", "lm")

    conveyor(c, 64, lerp(800, 1856, eio(t, 1.2, 3.4)), BELT4, phase=t * 46)

    glow = [0.0,
            _window(t, q[3], q[3] + 3.4),
            _window(t, q[0], q[0] + 2.6),
            _window(t, q[1], q[1] + 6.6),
            _window(t, q[2], q[2] + 4.9),
            _window(t, q[4] + 0.6, q[4] + 3.0),
            _window(t, q[4] + 1.8, q[4] + 6.0)]
    for k, (name, sub, planned) in enumerate(STATIONS):
        a = eio(t, appear[k], appear[k] + 0.5)
        x = STATION_X[k] - 118
        with c.fade(a), c.xf(dy=(1 - a) * 18):
            c.rect(x, 322, 236, 112, fill=PANEL, r=16)
            if planned:
                c.dash_rect(x, 322, 236, 112, DIM, 1.8, 16, 9, 7)
            else:
                c.rect(x, 322, 236, 112, outline=TEAL_D, width=2, r=16)
            if glow[k] > 0:
                glow_rect(c, x, 322, 236, 112, TEAL, 16, a=glow[k])
            c.text(x + 20, 354, name, 23, TEXT, "Semibold", "lm")
            c.text(x + 20, 384, sub, 16, MUTED, "Regular", "lm")
            label = "Planned" if planned else "Bootstrap documented" if k == 2 else "Documented"
            c.text(x + 20, 412, label, 14, AMBER if planned else TEAL, "Semibold", "lm")
            _station_art(c, k, t, q)

    # Quarantine bay and its chute, under the Silver sorting line.
    a = eio(t, appear[3], appear[3] + 0.5)
    with c.fade(a):
        c.line([(938, BELT4 + 20), (938, 712)], DIM, 1.5, cap=False)
        c.line([(982, BELT4 + 20), (982, 712)], DIM, 1.5, cap=False)
        c.rect(860, 712, 200, 118, fill=(18, 30, 44), r=14)
        c.dash_rect(860, 712, 200, 118, GRAY, 1.8, 14, 9, 7)
        c.text(960, 792, "Quarantine", 19, GRAY, "Semibold", "mm")
        c.text(960, 814, "Held for review", 14, DIM, "Regular", "mm")

    # A valid record and a malformed one travel through the layers.
    vx = lerp(lerp(lerp(770, 960, eio(t, q[1] - 0.4, q[1] + 1.4)), 1050, eio(t, q[1] + 2.4, q[1] + 3.2)),
              1150, eio(t, q[2], q[2] + 1.4))
    va = eio(t, q[1] - 0.6, q[1] - 0.2) * (1 - eio(t, q[2] + 1.3, q[2] + 1.7))
    twin = _window(t, q[1] + 1.3, q[1] + 3.1, 0.4)
    if twin > 0:
        parcel(c, 938, BELT4 + 2, 1.1, a=0.45 * twin)
        c.text(960, BELT4 - 86, "Duplicate removed", 15, MUTED, "Regular", "mm", a=twin)
    parcel(c, vx, BELT4 + 10, 1.1, a=va)
    ck = prog(t, q[1] + 1.6, q[1] + 1.95)
    checkmark(c, vx + 2, BELT4 - 44, 13 * pop(ck), TEAL, a=ck * va)

    bx = lerp(770, 960, eio(t, q[1] + 2.6, q[1] + 4.3))
    drop = eio(t, q[1] + 4.7, q[1] + 5.7)
    ba = eio(t, q[1] + 2.4, q[1] + 2.8)
    parcel(c, bx, lerp(BELT4 + 10, 770, drop), 1.1, "gray", a=ba)
    if ba > 0:
        c.text(bx + 1, lerp(BELT4 - 22, 738, drop), "!", 20, TEXT, "Bold", "mm", a=ba)

    # Gold also feeds analytics, as a planned branch.
    for k, name in enumerate(("Anomaly detection", "Risk scoring", "Evidence retrieval")):
        a = eio(t, q[2] + 2.6 + k * 0.35, q[2] + 3.0 + k * 0.35)
        y = 712 + k * 46
        with c.fade(a), c.xf(dy=(1 - a) * -14):
            c.rect(1112, y, 214, 38, fill=PANEL, r=10)
            c.dash_rect(1112, y, 214, 38, DIM, 1.6, 10, 8, 6)
            c.text(1219, y + 19, name, 17, TEXT, "Regular", "mm")
    c.line([(1219, BELT4 + 20), (1219, 712)], DIM, 1.5, a=eio(t, q[2] + 2.4, q[2] + 2.8), cap=False)

    # Retry: the same batch passes the dock again and the totals do not move.
    ra = eio(t, q[3] + 0.5, q[3] + 1.0)
    with c.fade(ra), c.xf(dy=(1 - ra) * 18):
        c.rect(64, 712, 540, 118, fill=PANEL, r=14)
        c.dash_rect(64, 712, 540, 118, DIM, 1.8, 14, 9, 7)
        c.text(92, 742, "RETRY CHECK", 15, TEAL, "Semibold", "lm")
        pill(c, 576, 742, "Planned acceptance check", AMBER, size=14, anchor="r")
        c.text(92, 782, "Same batch, second pass", 20, TEXT, "Regular", "lm")
        ok = eio(t, q[3] + 2.7, q[3] + 3.1)
        c.text(92, 810, "order_items", 16, MUTED, "Regular", "lm", mono=True)
        c.text(222, 810, "180,519", 18, TEXT, "Bold", "lm")
        c.text(312, 810, "=  180,519  totals unchanged", 18, TEAL, "Semibold", "lm", a=ok)
    rx = lerp(480, 694, eio(t, q[3] + 1.2, q[3] + 2.6))
    tote(c, rx, BELT4 + 10, 1.1, a=eio(t, q[3] + 1.0, q[3] + 1.3) * (1 - eio(t, q[3] + 2.5, q[3] + 2.9)))

    # Published results reach the app, and batch health stays visible.
    pulse = prog(t, q[4] + 0.4, q[4] + 2.6)
    if 0 < pulse < 1:
        c.circle(lerp(1279, 1738, pulse), BELT4 + 10, 8, fill=TEAL)
        c.circle(lerp(1279, 1738, pulse), BELT4 + 10, 15, outline=TEAL, width=2, a=0.5)
    da = eio(t, q[4] + 3.2, q[4] + 3.7)
    with c.fade(da), c.xf(dy=(1 - da) * 18):
        c.rect(1361, 712, 495, 118, fill=PANEL, r=14)
        c.dash_rect(1361, 712, 495, 118, DIM, 1.8, 14, 9, 7)
        c.text(1389, 742, "DATA OPERATIONS CENTER", 15, TEAL, "Semibold", "lm")
        pill(c, 1828, 742, "Planned", AMBER, size=14, anchor="r")
        c.text(1389, 782, "Batch health", 20, TEXT, "Regular", "lm")
        for k in range(8):
            ok = eio(t, q[4] + 3.6 + k * 0.12, q[4] + 3.9 + k * 0.12)
            c.rect(1389 + k * 34, 800, 26, 14, fill=lerp_col(PANEL2, TEAL, ok), r=4)

    if with_tote:
        go = eio(t, q[0] + 0.4, q[0] + 1.5)
        tote(c, lerp(TOTE4[0], 694, go), TOTE4[1], 1.2, a=1 - eio(t, q[0] + 1.2, q[0] + 1.6))


def _station_art(c, k, t, q):
    x, by = STATION_X[k], BELT4 - 8
    if k == 0:
        tote(c, x - 26, by - 4, 1.2)
        tote(c, x + 26, by + 2, 1.2)
        tote(c, x, by - 30, 1.2)
    elif k == 1:
        c.circle(x, by - 52, 36, fill=PANEL)
        c.dash_path([(x + 36 * math.cos(a / 24 * math.tau), by - 52 + 36 * math.sin(a / 24 * math.tau))
                     for a in range(25)], MUTED, 2, 8, 6)
        ang = -math.pi / 2 + (t * 0.5 if q[3] <= t <= q[3] + 3.4 else 0.0) * math.tau
        c.line([(x, by - 52), (x + 24 * math.cos(ang), by - 52 + 24 * math.sin(ang))], TEAL, 3)
        c.line([(x, by - 52), (x + 13, by - 52)], MUTED, 3)
        c.circle(x, by - 52, 4, fill=TEXT)
    elif k == 2:
        fx = warehouse(c, x, by, 1.0, base=(44, 104, 140), doors=2, w=128, d=86, h=74)
        lit = _window(t, q[0], q[0] + 2.6)
        if lit > 0:
            for d in range(2):
                u0 = 128 * (0.08 + d * 0.42)
                c.poly([(fx + 0.866 * u0, by - 0.5 * u0), (fx + 0.866 * (u0 + 38.7), by - 0.5 * (u0 + 38.7)),
                        (fx + 0.866 * (u0 + 38.7), by - 0.5 * (u0 + 38.7) - 41),
                        (fx + 0.866 * u0, by - 0.5 * u0 - 41)], fill=TEAL, a=0.4 * lit)
    elif k == 3:
        warehouse(c, x, by, 1.0, base=(36, 76, 104), doors=0, w=128, d=64, h=34)
        scan = _window(t, q[1] + 1.0, q[1] + 2.0, 0.25) + _window(t, q[1] + 4.0, q[1] + 4.9, 0.25)
        for px in (x - 34, x + 34):
            c.line([(px, BELT4 + 20), (px, BELT4 - 66)], MUTED, 4, cap=False)
        c.line([(x - 36, BELT4 - 66), (x + 36, BELT4 - 66)], MUTED, 5, cap=False)
        c.line([(x - 30, BELT4 - 58), (x + 30, BELT4 - 58)], TEAL, 3, a=0.35 + 0.65 * clamp(scan), cap=False)
        arm = eio(t, q[1] + 4.3, q[1] + 4.7) * (1 - eio(t, q[1] + 6.0, q[1] + 6.5))
        ang = math.radians(lerp(-90, -178, arm))
        pivot = (x + 44, BELT4 - 4)
        c.line([pivot, (pivot[0] + 52 * math.cos(ang), pivot[1] + 52 * math.sin(ang))], GRAY, 5)
        c.circle(pivot[0], pivot[1], 6, fill=TEXT)
    elif k == 4:
        c.rect(x - 62, by - 142, 124, 142, fill=(12, 30, 48), r=8)
        c.dash_rect(x - 62, by - 142, 124, 142, MUTED, 2, 8, 8, 6)
        for sy in (546, 592):
            c.line([(x - 56, sy), (x + 56, sy)], MUTED, 3, cap=False)
        for j, (sx, sy) in enumerate(SHELF_TILES):
            a = eio(t, q[2] + 1.4 + j * 0.3, q[2] + 1.7 + j * 0.3)
            c.rect(sx, sy, 30, 16, fill=TEAL, r=3, a=a)
    elif k == 5:
        c.rect(x - 52, by - 84, 104, 64, fill=PANEL, r=12)
        c.dash_rect(x - 52, by - 84, 104, 64, MUTED, 2, 12, 8, 6)
        c.text(x, by - 52, "API", 24, TEAL, "Bold", "mm", mono=True)
        c.line([(x, by - 20), (x, by)], MUTED, 3, cap=False)
    else:
        c.rect(x - 62, by - 106, 124, 82, fill=PANEL, r=10)
        c.dash_rect(x - 62, by - 106, 124, 82, MUTED, 2, 10, 8, 6)
        grow = eio(t, q[4] + 2.4, q[4] + 3.2)
        for j, hgt in enumerate((22, 38, 28, 50)):
            c.rect(x - 44 + j * 24, by - 36 - hgt * grow, 16, hgt * grow, fill=TEAL, r=3)
        c.line([(x, by - 24), (x, by - 6)], MUTED, 4, cap=False)
        c.line([(x - 26, by - 4), (x + 26, by - 4)], MUTED, 4, cap=False)


# ================================================================ scene 5

KPIS = [
    ("ORDERS", "65,752"),
    ("UNITS", "384,079"),
    ("NET REVENUE", "33.05M"),
    ("PROFIT", "3.97M"),
    ("LATE SHIPPING RATE", "54.83%"),
]
ACTION5 = (1188, 366, 668, 484)
ENTRY6 = (1216, 609, 612, 70)
QUEUE = [("SYN-ORD-1042", 0.46), ("SYN-ORD-1017", 0.92), ("SYN-ORD-1063", 0.30),
         ("SYN-ORD-1008", 0.72), ("SYN-ORD-1055", 0.60)]


def scene5(c, t):
    q = [cue(4, k) for k in range(4)]
    t_b = q[2] - 0.6
    slide = eio(t, t_b, t_b + 0.8)
    c.labels = [("Product preview", AMBER), ("Simulated replay", AMBER)]
    if slide > 0.5:
        c.labels = [("Product preview", AMBER), ("Planned AI workflow", AMBER)]
    out = eio(t, 42.15, 42.6)
    e = eio(t, 42.15, 42.95)

    with c.fade(1 - out):
        for k, (name, value) in enumerate(KPIS):
            x, y, w, h = KPI_RECTS[k]
            picked = k == 4 and t >= 1.1
            c.rect(x, y, w, h, fill=PANEL, outline=TEAL if picked else LINE, width=2 if picked else 1.5, r=16)
            with c.fade(eio(t, 0.0, 0.5)):
                c.text(x + 24, y + 28, name, 15, MUTED, "Semibold", "lm")
                c.text(x + 24, y + 66, value, 36, TEXT, "Bold", "lm")
                c.text(x + 24, y + 98, "Full-history reference", 14, DIM, "Regular", "lm")
        if slide < 1:
            va = eio(t, 1.3, 2.1)
            with c.fade(va), c.xf(dx=-1920 * slide, dy=(1 - va) * 30):
                _s5_logistics(c, t, q)
        if slide > 0:
            with c.xf(dx=1920 * (1 - slide)):
                _s5_decision(c, t, q, t_b, action=out <= 0)
        ca = eio(t, 0.2, 0.5) * (1 - eio(t, 1.6, 2.0))
        if ca > 0:
            pos = lerp_pt((1380, 520), (1700, 300), eio(t, 0.3, 1.0))
            ripple(c, pos[0], pos[1], prog(t, 1.1, 1.6))
            cursor(c, pos[0], pos[1], ca)

    # Hand-off: the approved action slides down into the audit trail as a new batch arrives.
    if out > 0:
        rect = lerp_rect(ACTION5, ENTRY6, e)
        c.rect(*rect, fill=lerp_col(PANEL, PANEL2, e), outline=lerp_col(TEAL, LINE, e), r=lerp(18, 12, e))
        conveyor(c, 96, 1132, 790, phase=t * 60, a=e)
        tote(c, lerp(-60, 180, e), 800, 1.3)
    headline(c, "38.73% → 55.94% late source-record rate", eio(t, 2.4, 3.0) * (1 - out))


def _s5_logistics(c, t, q):
    panel(c, 64, 366, 1100, 484)
    c.text(96, 402, "ORDER & LOGISTICS INTELLIGENCE  ·  STANDARD CLASS", 16, TEAL, "Semibold", "lm")
    pill(c, 96, 444, "Injected test scenario · source-record rate", AMBER)
    late = lerp(225, 325, eio(t, 3.6, 6.2))
    rate = f"{late / 581 * 100:.2f}%"
    c.text(96, 524, rate, 76, AMBER, "Bold", "lm")
    c.text(112 + text_width("55.94%", 76, "Bold"), 540, "late source-record rate", 24, MUTED, "Regular", "lm")
    flag = eio(t, q[1] + 0.3, q[1] + 0.8)
    with c.fade(flag), c.xf(dx=(1 - flag) * -20):
        pill(c, 1132, 524, "Flagged: above the baseline", AMBER, size=19, anchor="r")

    bx, bw, by, bh = 96, 1036, 596, 62
    c.rect(bx, by, bw, bh, fill=(18, 62, 78), r=12)
    c.rect(bx, by, bw * late / 581, bh, fill=AMBER, r=12)
    band = eio(t, 2.5, 3.2)
    x0, x1 = bx + bw * 0.36, bx + bw * 0.415
    c.rect(x0, by - 10, x1 - x0, bh + 20, fill=TEXT, a=0.16 * band)
    c.rect(x0, by - 10, x1 - x0, bh + 20, outline=TEXT, width=1.5, a=0.7 * band)
    c.text((x0 + x1) / 2, by + bh + 30, "Historical baseline (illustrative)", 16, MUTED, "Regular", "mm", a=band)
    c.text(bx, by + bh + 72, f"Late records: {int(round(late))}", 26, AMBER, "Bold", "lm")
    c.text(bx + bw, by + bh + 72, "Total records: 581, unchanged", 22, MUTED, "Regular", "rm")

    seg = eio(t, q[1] + 2.3, q[1] + 2.8)
    with c.fade(seg), c.xf(dy=(1 - seg) * 14):
        c.text(96, 800, "Affected segment", 18, MUTED, "Regular", "lm")
        w = pill(c, 262, 800, "Shipping mode: Standard Class", AMBER, size=18)
        pill(c, 262 + w + 12, 800, "581 source records", MUTED, size=18)

    # Open orders are ranked for review once the planned risk scores are in.
    panel(c, 1188, 366, 668, 484)
    c.text(1216, 402, "REVIEW QUEUE", 16, TEAL, "Semibold", "lm")
    pill(c, 1828, 402, "Planned risk ranking", AMBER, size=15, anchor="r")
    rank = eio(t, q[1] + 4.3, q[1] + 5.3)
    order = sorted(range(5), key=lambda k: -QUEUE[k][1])
    for k, (oid, score) in enumerate(QUEUE):
        y = lerp(440 + k * 70, 440 + order.index(k) * 70, rank)
        c.rect(1216, y, 612, 58, fill=PANEL2, outline=LINE, r=12)
        c.text(1242, y + 29, str(order.index(k) + 1), 20, TEAL, "Bold", "mm", a=rank)
        c.text(1272, y + 30, oid, 18, TEXT, "Regular", "lm", mono=True)
        c.rect(1452, y + 22, 350, 14, fill=(12, 30, 48), r=7)
        c.rect(1452, y + 22, 350 * score, 14, fill=lerp_col(DIM, TEAL, rank), r=7)
    c.text(1216, 818, "Synthetic open orders. Scores come from the planned risk model.", 15, DIM, "Regular", "lm")


def _s5_decision(c, t, q, t_b, action=True):
    panel(c, 64, 366, 1100, 484)
    c.text(96, 402, "AI DECISION CENTER  ·  INCIDENT REPORT", 16, TEAL, "Semibold", "lm")
    ta = eio(t, t_b + 0.6, t_b + 1.1)
    c.text(96, 446, "Standard Class late records: 38.73% → 55.94%", 30, TEXT, "Semibold", "lm", a=ta)
    c.text(96, 490, "Supporting evidence", 18, MUTED, "Regular", "lm", a=ta)
    evidence = [("Late records", "225 → 325"), ("Total records", "581 → 581"), ("Affected segment", "Standard Class")]
    for k, (name, value) in enumerate(evidence):
        a = eio(t, t_b + 1.4 + k * 0.7, t_b + 1.9 + k * 0.7)
        x = 96 + k * 350
        seen = eio(t, q[3] + 0.5 + k * 0.45, q[3] + 0.8 + k * 0.45)
        with c.fade(a), c.xf(dx=(1 - a) * -40, dy=(1 - a) * 18):
            c.rect(x, 510, 334, 110, fill=PANEL2, outline=lerp_col(LINE, TEAL, seen), r=14)
            c.text(x + 22, 544, name, 17, MUTED, "Regular", "lm")
            c.text(x + 22, 586, value, 30, TEXT, "Bold", "lm")
            checkmark(c, x + 304, 540, 12 * pop(seen), TEAL, a=seen)
    ha = eio(t, t_b + 4.2, t_b + 4.8)
    with c.fade(ha), c.xf(dy=(1 - ha) * 18):
        c.rect(96, 644, 1036, 182, fill=lerp_col(PANEL, AMBER, 0.06), r=14)
        c.dash_rect(96, 644, 1036, 182, AMBER, 1.8, 14, 10, 7)
        pill(c, 120, 680, "Hypothesis · unverified", AMBER, size=16)
        c.text(120, 730, "Investigate whether the affected segment has a processing bottleneck.",
               25, TEXT, "Semibold", "lm")
        c.text(120, 782, "Proposed by the planned AI workflow. A person checks the evidence.",
               18, MUTED, "Regular", "lm")

    t_click, t_owner = q[3] + 2.8, q[3] + 3.8
    done = eio(t, t_click, t_click + 0.3)
    if action:
        x, y, w, h = ACTION5
        c.rect(x, y, w, h, fill=PANEL, outline=lerp_col(LINE, TEAL, done), r=18)
        pa = eio(t, t_b + 4.8, t_b + 5.3)
        with c.fade(pa):
            c.text(1216, 402, "PROPOSED ACTION", 16, TEAL, "Semibold", "lm")
            c.text(1216, 452, "Open an investigation", 32, TEXT, "Semibold", "lm")
            c.text(1216, 496, "Standard Class late records", 20, MUTED, "Regular", "lm")
            c.text(1216, 556, "Status", 17, MUTED, "Regular", "lm")
            c.text(1828, 556, "Awaiting manager decision", 19, TEXT, "Regular", "rm", a=1 - done)
            c.text(1828, 556, "Approved by manager", 19, TEAL, "Semibold", "rm", a=done)
            c.rect(1216, 596, 612, 64, fill=lerp_col((16, 58, 70), TEAL, done), outline=TEAL, r=14)
            c.text(1522, 628, "Approve investigation", 23, TEAL, "Semibold", "mm", a=1 - done)
            c.text(1536, 628, "Approved", 23, BG, "Bold", "mm", a=done)
            checkmark(c, 1462, 628, 13, BG, a=done, ink=TEAL)
            oa = eio(t, t_owner, t_owner + 0.7)
            c.dash_rect(1216, 690, 612, 64, DIM, 1.6, 14, 9, 7, a=1 - oa)
            c.text(1522, 722, "Owner: unassigned", 20, DIM, "Regular", "mm", a=1 - oa)
            if oa > 0:
                with c.fade(oa), c.xf(dx=(1 - oa) * -160):
                    c.rect(1216, 690, 612, 64, fill=PANEL2, outline=TEAL, r=14)
                    c.circle(1256, 722, 17, fill=TEAL)
                    c.circle(1256, 716, 6, fill=BG)
                    c.rect(1245, 725, 22, 10, fill=BG, r=5)
                    c.text(1290, 722, "Owner assigned", 20, TEXT, "Semibold", "lm")
                    c.text(1804, 722, "Logistics lead", 20, MUTED, "Regular", "rm")
            c.text(1216, 800, "Recorded in the audit trail", 18, MUTED, "Regular", "lm",
                   a=eio(t, t_owner + 1.4, t_owner + 1.9))
    ca = eio(t, q[3], q[3] + 0.3) * (1 - eio(t, t_owner + 2.2, t_owner + 2.8))
    if ca > 0:
        pos = lerp_pt((300, 600), (1000, 600), eio(t, q[3] + 0.2, q[3] + 1.8))
        pos = lerp_pt(pos, (1640, 634), eio(t, q[3] + 1.9, q[3] + 2.7))
        ripple(c, pos[0], pos[1], prog(t, t_click, t_click + 0.55))
        cursor(c, pos[0], pos[1], ca)


# ================================================================ scene 6

AUDIT = [
    ("Alert raised", "Standard Class · late source-record rate"),
    ("Segment inspected", "Shipping mode: Standard Class"),
    ("Evidence reviewed", "Late records 225 → 325 of 581"),
    ("Hypothesis recorded", "Unverified"),
    ("Investigation approved · owner assigned", "Approved by: manager · Owner: logistics lead"),
    ("Later replay batch received", "Review what changed"),
]
OUTCOMES = [
    ("Traceable KPIs", "Published KPIs reconcile with the source", "reconciling"),
    ("Recoverable data processing", "Failures recover without duplicate rows", "recovering"),
    ("Evaluated shipping-risk scores", "Scores compared with a simple baseline", "evaluating"),
    ("Recorded decisions", "A record of who approved each action", "and recording"),
]
CREDIT = ("Dataset: DataCo Smart Supply Chain · Fabian Constante, Fernando Silva, António Pereira · "
          "Mendeley Data, version 5 · DOI 10.17632/8gx2fvg2k6.5")


def _outcome_times():
    start, end = CUES[5][1]
    text = narration.SCENES[5]["lines"][1][0]
    return [start + (end - start) * text.index(key) / len(text) - 0.25 for _, _, key in OUTCOMES]


def scene6(c, t):
    q = [cue(5, k) for k in range(3)]
    t_out = q[1] - 0.6
    t_road = cue_end(5, 1) + 0.2
    t_close = min(28.0, q[2] + 2.8)
    t_conv = t_close + 2.8
    closing = eio(t, t_close, t_close + 0.6)
    c.labels = [("Product preview", AMBER), ("Simulated replay", AMBER)]
    if t > t_out + 0.4:
        c.labels = [("Expected outcomes", TEAL)]
    if t > t_close + 0.4:
        c.labels = [("Illustration", MUTED)] if t < t_conv + 0.6 else []

    slide = eio(t, t_out, t_out + 0.8)
    if slide < 1:
        with c.xf(dx=-1920 * slide):
            _s6_dashboard(c, t)
    if slide > 0 and closing < 1:
        with c.fade(1 - closing), c.xf(dx=1920 * (1 - slide)):
            _s6_outcomes(c, t, t_road)

    # Pull back to the network map, then gather the routes under the wordmark.
    if t > t_close:
        back = eio(t, t_close + 0.2, t_close + 1.7)
        conv = eio(t, t_conv, t_conv + 1.4)
        with c.fade(back), c.camera(lerp(1380, 960, back), lerp(640, 540, back), lerp(1.7, 1.0, back)):
            draw_network(c, t, conv=conv)
        end = eio(t, t_conv + 0.5, t_conv + 1.5)
        with c.fade(end), c.xf(dy=(1 - end) * 14):
            w1 = text_width("SupplyChain", 124, "Bold")
            w2 = text_width("IQ", 124, "Bold")
            x = 960 - (w1 + w2) / 2
            c.text(x, 486, "SupplyChain", 124, TEXT, "Bold", "lm")
            c.text(x + w1, 486, "IQ", 124, TEAL, "Bold", "lm")
            c.text(960, 648, "Supply chain control tower", 40, MUTED, "Medium", "mm")
            label = "Explore the SupplyChainIQ project demo"
            w = text_width(label, 28, "Semibold") + 64
            c.rect(960 - w / 2, 708, w, 62, fill=(12, 44, 56), outline=TEAL, width=2, r=31)
            c.text(960, 739, label, 28, TEXT, "Semibold", "mm")
            c.text(960, 826, CREDIT, 17, MUTED, "Regular", "mm")

    headline(c, "From historical data to a decision the team can explain",
             eio(t, 0.3, 0.9) * (1 - closing))


def _s6_dashboard(c, t):
    panel(c, 64, 225, 1100, 625)
    c.text(96, 262, "EXECUTIVE OVERVIEW", 16, TEAL, "Semibold", "lm")
    sweep = lerp(64, 1164, eio(t, 1.7, 2.9))
    done = eio(t, 2.8, 3.3)
    with c.fade(done):
        pill(c, 1132, 262, "Refreshed by a later replay batch", TEAL, size=15, anchor="r")
    for k, name in enumerate(("ORDERS", "UNITS", "NET REVENUE", "LATE SHIPPING RATE")):
        x, y = 96 + (k % 2) * 522, 292 + (k // 2) * 148
        hit = clamp((sweep - x - 80) / 160)
        c.rect(x, y, 498, 130, fill=PANEL2, outline=lerp_col(LINE, TEAL_D, hit), r=14)
        c.text(x + 24, y + 32, name, 15, MUTED, "Semibold", "lm")
        c.rect(x + 24, y + 62, 230, 30, fill=lerp_col((30, 60, 86), (38, 110, 120), hit), r=8)
        c.rect(x + 24, y + 104, 130, 10, fill=(30, 60, 86), r=5)
        with c.fade(hit):
            pill(c, x + 474, y + 32, "Updated", TEAL, size=14, anchor="r")
    if 64 < sweep < 1164:
        c.rect(max(64, sweep - 70), 226, min(140, 1164 - sweep + 70), 623, fill=TEAL, a=0.10)
    c.text(96, 618, "As of the simulation watermark", 18, MUTED, "Regular", "lm", a=1 - done)
    c.text(96, 618, "The simulation watermark advanced with the new batch", 18, TEAL, "Regular", "lm", a=done)

    tx = lerp(180, 620, eio(t, 0.0, 1.5))
    conveyor(c, 96, 1132, 790, phase=440 * eio(t, -0.4, 1.5))
    tote(c, tx, 800, 1.3)
    with c.fade(eio(t, 1.4, 1.9)):
        c.text(tx + 52, 748, "New replay batch", 20, TEXT, "Semibold", "lm")
        c.text(tx + 52, 774, "Simulated", 15, DIM, "Regular", "lm")

    panel(c, 1188, 225, 668, 625)
    c.text(1216, 262, "ASSIGNED ACTION · AUDIT TRAIL", 16, TEAL, "Semibold", "lm")
    for k, (title, sub) in enumerate(AUDIT):
        y = 285 + k * 81
        if k == 4:
            a, content = 1.0, eio(t, 0.0, 0.5)
        elif k == 5:
            a = content = eio(t, 3.0, 3.6)
        else:
            a = content = eio(t, 0.1 + k * 0.1, 0.6 + k * 0.1)
        new = k == 5
        with c.xf(dy=(1 - a) * (20 if new else 0)):
            c.rect(1216, y, 612, 70, fill=PANEL2, outline=TEAL if new else LINE, r=12, a=a)
            with c.fade(content):
                c.circle(1244, y + 35, 6, fill=TEAL)
                c.text(1268, y + 25, title, 20, TEXT, "Semibold", "lm")
                c.text(1268, y + 50, sub, 16, MUTED, "Regular", "lm")


def _s6_outcomes(c, t, t_road):
    for k, ((title, sub, _), when) in enumerate(zip(OUTCOMES, _outcome_times())):
        a = eio(t, when, when + 0.6)
        x = 64 + k * 454
        with c.fade(a), c.xf(dy=(1 - a) * 26):
            panel(c, x, 235, 430, 390)
            c.circle(x + 215, 345, 70, fill=(14, 48, 62), outline=TEAL_D, width=2)
            _outcome_icon(c, k, x + 215, 345, t)
            c.text(x + 215, 462, title, 26, TEXT, "Semibold", "mm")
            for j, line in enumerate(wrap(sub, 20, 360)):
                c.text(x + 215, 512 + j * 30, line, 20, MUTED, "Regular", "mm")
    ra = eio(t, t_road, t_road + 0.7)
    with c.fade(ra), c.xf(dx=(1 - ra) * -80):
        c.rect(64, 655, 1792, 170, fill=PANEL, r=18)
        c.dash_rect(64, 655, 1792, 170, DIM, 1.8, 18, 10, 8)
        pill(c, 96, 700, "Roadmap", AMBER, size=17)
        c.text(96, 760, "Planned next", 22, MUTED, "Regular", "lm")
        for k, name in enumerate(("Demand forecasting", "Scenario testing")):
            x = 420 + k * 700
            c.rect(x, 690, 640, 100, fill=PANEL2, r=14)
            c.dash_rect(x, 690, 640, 100, DIM, 1.6, 14, 9, 7)
            if k == 0:
                c.line([(x + 34, 762), (x + 58, 744), (x + 78, 752), (x + 104, 722)], TEAL, 4)
                c.dash_path([(x + 104, 722), (x + 132, 708)], TEAL, 4, 6, 5)
            else:
                for j, knob in enumerate((0.3, 0.75, 0.5)):
                    yy = 720 + j * 20
                    c.line([(x + 34, yy), (x + 130, yy)], MUTED, 3, cap=False)
                    c.circle(x + 34 + 96 * knob, yy, 7, fill=TEAL)
            c.text(x + 166, 740, name, 28, TEXT, "Semibold", "lm")


def _outcome_icon(c, k, x, y, t):
    if k == 0:      # shipping label tag
        pts = [(x - 44, y - 6), (x - 16, y - 34), (x + 42, y - 34), (x + 42, y + 34), (x - 16, y + 34), (x - 44, y + 6)]
        c.poly(pts, fill=LABEL_WHITE)
        c.circle(x - 24, y, 6, fill=(14, 48, 62))
        for j, wl in enumerate((5, 2, 4, 2, 6, 3, 2)):
            xx = x - 4 + sum((5, 2, 4, 2, 6, 3, 2)[:j]) + j * 3
            c.rect(xx, y - 20, wl, 26, fill=BG)
        c.rect(x - 4, y + 14, 38, 6, fill=TEAL, r=2)
    elif k == 1:    # looping conveyor
        c.rect(x - 48, y + 12, 96, 20, fill=(15, 40, 62), outline=MUTED, width=2, r=10)
        for wx in (x - 34, x, x + 34):
            c.circle(wx, y + 22, 5, fill=MUTED)
        parcel(c, x, y + 10, 1.0)
        c.arc(x, y - 6, 44, 200, 340, TEAL, 4)
        ang = math.radians(340)
        arrow_head(c, (x + 44 * math.cos(ang), y - 6 + 44 * math.sin(ang)), (0.35, 1), 14, TEAL)
    elif k == 2:    # gauge against a baseline
        c.arc(x, y + 22, 46, 180, 360, (40, 80, 108), 10)
        c.arc(x, y + 22, 46, 180, 292, TEAL, 10)
        ang = math.radians(292)
        c.line([(x, y + 22), (x + 36 * math.cos(ang), y + 22 + 36 * math.sin(ang))], TEXT, 4)
        c.circle(x, y + 22, 7, fill=TEXT)
        base = math.radians(238)
        c.line([(x + 34 * math.cos(base), y + 22 + 34 * math.sin(base)),
                (x + 58 * math.cos(base), y + 22 + 58 * math.sin(base))], MUTED, 3, cap=False)
    else:           # signed clipboard
        c.rect(x - 34, y - 40, 68, 84, fill=LABEL_WHITE, r=8)
        c.rect(x - 16, y - 48, 32, 16, fill=MUTED, r=5)
        for j in range(2):
            c.rect(x - 22, y - 18 + j * 14, 44, 5, fill=(150, 168, 184), r=2)
        c.line([(x - 22, y + 24), (x - 14, y + 14), (x - 6, y + 26), (x + 2, y + 16), (x + 8, y + 24)], BG, 3)
        checkmark(c, x + 30, y + 34, 15, TEAL)


# ================================================================ rendering

SCENE_FUNCS = [scene1, scene2, scene3, scene4, scene5, scene6]


def render_frame(t, ss=2):
    c = Canvas(ss, background(ss))
    i, lt = locate(t)
    SCENE_FUNCS[i](c, lt)
    chrome(c, t)
    captions(c, t)
    c.cover((2, 8, 14), 1 - eio(t, 0.0, 0.6))
    c.cover((2, 8, 14), eio(t, TOTAL - 0.7, TOTAL - 0.05))
    return c.output()


def render_thumbnail(ss=2):
    c = Canvas(ss, background(ss))
    # The title sits above the network map, so the supply chain stays in view.
    with c.xf(scale=0.78, origin=(960, 540), dy=215):
        draw_network(c, 1.4)
    w1 = text_width("SupplyChain", 136, "Bold")
    w2 = text_width("IQ", 136, "Bold")
    x = 960 - (w1 + w2) / 2
    c.text(x, 170, "SupplyChain", 136, TEXT, "Bold", "lm")
    c.text(x + w1, 170, "IQ", 136, TEAL, "Bold", "lm")
    seg = 640 / 7
    for k in range(7):
        c.rect(640 + k * seg + 3, 262, seg - 6, 8, fill=AMBER if k == 6 else (30, 140, 134), r=4)
    c.text(960, 338, "From Data Pipeline to Decision", 60, TEXT, "Semibold", "mm")
    c.text(960, 410, "Supply chain control tower", 30, MUTED, "Regular", "mm")
    return c.output()
