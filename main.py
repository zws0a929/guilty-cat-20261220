#!/usr/bin/env python3
"""Gravity Did It. I Was Asleep.

A dramatically guilty orange tabby sits beside a freshly knocked-over
coffee mug, one paw still hovering over the evidence, the other raised
in a "who, me?" gesture. Pure Python 3 standard library only: the PNG
is encoded by hand with zlib + struct, and every shape is rasterised
with scanline span fills (no per-pixel full-canvas loops).

Run:  python3 main.py   ->   writes /output/entry.png (1024x1024)
"""
import math
import os
import struct
import zlib

W = 1024
H = 1024
SS = 2                      # supersample factor for anti-aliasing
CW = W * SS
CH = H * SS

# ---- palette -------------------------------------------------------------
INK = (43, 32, 28)          # warm near-black for outlines
CREAM = (255, 243, 214)
WALL = (250, 222, 178)
WALL_D = (240, 203, 145)
FLOOR = (176, 118, 74)
FLOOR_D = (150, 96, 58)
TABLE = (196, 138, 86)
TABLE_D = (160, 104, 60)
CAT = (244, 141, 52)        # orange tabby
CAT_D = (214, 105, 32)      # stripes / shading
CAT_L = (255, 190, 110)
BELLY = (255, 228, 184)
PINK = (244, 140, 150)
NOSE = (214, 84, 96)
WHITE = (255, 255, 255)
EYE = (255, 255, 255)
PUPIL = (35, 28, 26)
IRIS = (92, 160, 74)
MUG = (46, 140, 168)        # teal mug, pops against the orange cat
MUG_D = (32, 104, 128)
MUG_L = (110, 190, 214)
COFFEE = (92, 52, 28)
COFFEE_L = (140, 88, 48)
SWEAT = (110, 190, 235)
RED = (208, 64, 56)

canvas = [bytearray(CW * 3) for _ in range(CH)]


def _span(y, x0, x1, col):
    if y < 0 or y >= CH:
        return
    if x0 > x1:
        x0, x1 = x1, x0
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    row = canvas[y]
    seg = bytes(col) * (x1 - x0 + 1)
    row[x0 * 3:(x1 + 1) * 3] = seg


def fill_rect(x, y, w, h, col):
    """Axis-aligned rectangle in output coordinates."""
    x0, y0 = int(x * SS), int(y * SS)
    x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
    for yy in range(y0, y1 + 1):
        _span(yy, x0, x1, col)


def fill_ellipse(cx, cy, rx, ry, col):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0 = int(math.ceil(cy - ry))
    y1 = int(math.floor(cy + ry))
    for yy in range(y0, y1 + 1):
        t = (yy - cy) / ry
        if t < -1.0 or t > 1.0:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        _span(yy, int(math.ceil(cx - dx)), int(math.floor(cx + dx)), col)


def fill_circle(cx, cy, r, col):
    fill_ellipse(cx, cy, r, r, col)


def ring_ellipse(cx, cy, rx, ry, thick, col):
    """Ellipse outline: outer fill minus inner fill is wasteful, so walk
    scanlines and paint only the two side bands plus top/bottom caps."""
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    th = thick * SS
    irx, iry = max(1.0, rx - th), max(1.0, ry - th)
    y0 = int(math.ceil(cy - ry))
    y1 = int(math.floor(cy + ry))
    for yy in range(y0, y1 + 1):
        t = (yy - cy) / ry
        dx = rx * math.sqrt(max(0.0, 1.0 - t * t))
        ti = (yy - cy) / iry
        if -1.0 <= ti <= 1.0:
            dxi = irx * math.sqrt(1.0 - ti * ti)
            _span(yy, int(math.ceil(cx - dx)), int(math.floor(cx - dxi)), col)
            _span(yy, int(math.ceil(cx + dxi)), int(math.floor(cx + dx)), col)
        else:
            _span(yy, int(math.ceil(cx - dx)), int(math.floor(cx + dx)), col)


def fill_poly(pts, col):
    """Scanline polygon fill; pts are (x, y) in output coordinates."""
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    y0 = int(math.ceil(min(ys)))
    y1 = int(math.floor(max(ys)))
    n = len(p)
    for yy in range(y0, y1 + 1):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1e = p[i]
            x2, y2e = p[(i + 1) % n]
            if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])), col)


def thick_line(x1, y1, x2, y2, thick, col):
    """A capsule: stamp circles along the segment."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(2.0, thick * 0.4)))
    for i in range(steps + 1):
        t = i / steps
        fill_circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, thick / 2.0, col)


def poly_outline(pts, thick, col):
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        thick_line(x1, y1, x2, y2, thick, col)


def ellipse_outline(cx, cy, rx, ry, thick, col):
    ring_ellipse(cx, cy, rx, ry, thick, col)


def arc(cx, cy, rx, ry, a0, a1, thick, col):
    """Elliptical arc, angles in degrees, 0 = east, going clockwise
    (screen y grows downward)."""
    sweep = abs(a1 - a0)
    steps = max(8, int(sweep / 3.0))
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        x = cx + rx * math.cos(a)
        y = cy + ry * math.sin(a)
        if prev is not None:
            thick_line(prev[0], prev[1], x, y, thick, col)
        prev = (x, y)


def fill_rot_ellipse(cx, cy, rx, ry, deg, col):
    """Ellipse rotated by deg degrees, rasterised by scanline: for each
    row solve the quadratic for the x interval."""
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    # coefficients of A x^2 + B x y + C y^2 <= 1 in centred coords
    A = (c / rx) ** 2 + (s / ry) ** 2
    B = 2.0 * c * s * (1.0 / rx ** 2 - 1.0 / ry ** 2)
    C = (s / rx) ** 2 + (c / ry) ** 2
    ext = math.sqrt(rx * rx + ry * ry)
    y_lo = int(math.floor((cy - ext) * SS))
    y_hi = int(math.ceil((cy + ext) * SS))
    for yy in range(y_lo, y_hi + 1):
        dy = yy / SS - cy
        # A dx^2 + (B dy) dx + (C dy^2 - 1) <= 0
        b = B * dy
        cc = C * dy * dy - 1.0
        disc = b * b - 4.0 * A * cc
        if disc < 0:
            continue
        root = math.sqrt(disc)
        dx0 = (-b - root) / (2.0 * A)
        dx1 = (-b + root) / (2.0 * A)
        _span(yy, int(math.ceil((cx + dx0) * SS)),
              int(math.floor((cx + dx1) * SS)), col)


def rot_ellipse_outline(cx, cy, rx, ry, deg, thick, col):
    th = math.radians(deg)
    steps = 72
    prev = None
    first = None
    for i in range(steps + 1):
        a = 2.0 * math.pi * i / steps
        lx, ly = rx * math.cos(a), ry * math.sin(a)
        x = cx + lx * math.cos(th) - ly * math.sin(th)
        y = cy + lx * math.sin(th) + ly * math.cos(th)
        if first is None:
            first = (x, y)
        if prev is not None:
            thick_line(prev[0], prev[1], x, y, thick, col)
        prev = (x, y)


def teardrop(cx, cy, r, col, flip=1):
    """Sweat drop: circle with a pointed top."""
    fill_circle(cx, cy + r * 0.35, r * 0.78, col)
    fill_poly([(cx - r * 0.62, cy + r * 0.45),
               (cx + r * 0.62, cy + r * 0.45),
               (cx, cy - r * flip)], col)
    fill_circle(cx - r * 0.28, cy + r * 0.35, r * 0.2, WHITE)


# ---- tiny 5x7 bitmap font (only the glyphs the caption needs) ------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    ",": [".....", ".....", ".....", ".....", ".##..", ".##..", ".#..."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": [".....", ".....", ".....", ".....", ".....", ".....", "....."],
}


def draw_text(cx, cy, text, scale, col):
    """Centred bitmap text; scale = size of one font pixel."""
    char_w = 6 * scale
    total = char_w * len(text) - scale
    x = cx - total / 2.0
    y = cy - 3.5 * scale
    for ch in text.upper():
        glyph = FONT.get(ch, FONT[" "])
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "#":
                    fill_rect(x + c * scale, y + r * scale,
                              scale + 0.6, scale + 0.6, col)
        x += char_w
    return total


def rounded_rect(x, y, w, h, r, col):
    fill_rect(x + r, y, w - 2 * r, h, col)
    fill_rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        fill_circle(cx, cy, r, col)


def rounded_rect_outline(x, y, w, h, r, thick, col):
    thick_line(x + r, y, x + w - r, y, thick, col)
    thick_line(x + r, y + h, x + w - r, y + h, thick, col)
    thick_line(x, y + r, x, y + h - r, thick, col)
    thick_line(x + w, y + r, x + w, y + h - r, thick, col)
    arc(x + r, y + r, r, r, 180, 270, thick, col)
    arc(x + w - r, y + r, r, r, 270, 360, thick, col)
    arc(x + w - r, y + h - r, r, r, 0, 90, thick, col)
    arc(x + r, y + h - r, r, r, 90, 180, thick, col)


def draw_background():
    # warm kitchen wall
    fill_rect(0, 0, W, 672, WALL)
    for x in range(0, W, 128):                     # subtle wall panels
        fill_rect(x, 0, 5, 672, WALL_D)
    fill_rect(0, 636, W, 36, WALL_D)               # skirting shadow line

    # window, upper right, morning light
    rounded_rect(742, 56, 226, 252, 18, (196, 232, 244))
    fill_circle(902, 122, 34, (255, 214, 92))      # sun
    fill_ellipse(812, 150, 52, 22, WHITE)
    fill_ellipse(852, 138, 40, 20, WHITE)
    fill_ellipse(920, 228, 46, 18, WHITE)
    fill_rect(848, 56, 12, 252, (150, 102, 62))
    fill_rect(742, 172, 226, 12, (150, 102, 62))
    rounded_rect_outline(742, 56, 226, 252, 18, 12, (150, 102, 62))
    fill_rect(728, 308, 254, 16, (170, 116, 70))   # sill

    # crooked picture of a fish, upper left -- knocked askew, of course
    fill_poly([(64, 92), (268, 66), (282, 212), (78, 238)], (150, 102, 62))
    fill_poly([(82, 104), (254, 82), (266, 198), (94, 220)], CREAM)
    fill_ellipse(168, 152, 56, 26, MUG)            # fish body
    fill_poly([(216, 152), (250, 126), (250, 180)], MUG_D)   # tail
    fill_circle(134, 144, 6, INK)
    arc(120, 158, 16, 10, 300, 60, 5, MUG_D)

    # hanging pendant lamp, top centre-left
    thick_line(512, 0, 512, 66, 7, INK)
    fill_poly([(452, 128), (572, 128), (532, 62), (492, 62)], RED)
    fill_ellipse(512, 132, 60, 13, (160, 44, 38))
    fill_circle(512, 140, 17, (255, 226, 140))

    # tabletop the crime happened on
    fill_rect(0, 672, W, H - 672, TABLE)
    fill_rect(0, 672, W, 14, TABLE_D)
    for y in (756, 844, 932):                      # plank seams
        fill_rect(0, y, W, 6, TABLE_D)
    for x, y, ln in ((90, 716, 150), (560, 806, 190), (140, 892, 170),
                     (700, 716, 120), (820, 896, 140)):
        thick_line(x, y, x + ln, y, 5, (178, 120, 72))   # grain
    # soft contact shadow where the cat sits
    fill_ellipse(392, 848, 268, 46, (168, 108, 62))


def draw_tail():
    # tail curling round the left side, tip twitching up
    pts = [(196, 826), (118, 812), (76, 748), (84, 668), (128, 618)]
    for i in range(len(pts) - 1):
        thick_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                   58, INK)
    for i in range(len(pts) - 1):
        thick_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                   44, CAT)
    # tabby rings on the tail
    for x, y, a in ((104, 776, 18), (88, 706, 6), (104, 644, -24)):
        fill_rot_ellipse(x, y, 25, 11, a, CAT_D)
    fill_circle(128, 618, 24, CAT_L)               # pale tip
    ring_ellipse(128, 618, 24, 24, 6, INK)


def draw_body():
    # sitting haunches: one big pear shape
    body = [(392, 452), (520, 540), (574, 690), (566, 812),
            (486, 856), (300, 856), (218, 812), (212, 686), (266, 540)]
    fill_poly(body, CAT)
    fill_ellipse(392, 668, 182, 196, CAT)
    # cream belly
    fill_ellipse(392, 712, 112, 142, BELLY)
    # haunch curves
    fill_ellipse(252, 776, 74, 84, CAT)
    fill_ellipse(532, 776, 74, 84, CAT)
    arc(252, 776, 74, 84, 96, 238, 9, INK)
    arc(532, 776, 74, 84, -58, 84, 9, INK)
    # body outline (top hidden behind the head, drawn later)
    arc(392, 668, 182, 196, 18, 162, 10, INK)
    # (flank outlines come from the haunch arcs above)
    # tabby stripes on the flanks
    for x, y, a in ((252, 612, 32), (238, 668, 18), (532, 612, -32),
                    (546, 668, -18)):
        fill_rot_ellipse(x, y, 42, 12, a, CAT_D)
    # back feet poking out at the base, toes up
    for cx in (268, 516):
        fill_ellipse(cx, 848, 62, 30, CAT)
        ellipse_outline(cx, 848, 62, 30, 8, INK)
        for dx in (-28, 0, 28):
            thick_line(cx + dx, 826, cx + dx, 846, 6, INK)
        fill_ellipse(cx, 856, 30, 13, PINK)        # toe beans


def draw_paw(cx, cy, r, beans=True):
    fill_circle(cx, cy, r, CAT)
    ring_ellipse(cx, cy, r, r, 8, INK)
    for dx, dy in ((-0.55, -0.72), (0.0, -0.88), (0.55, -0.72)):
        fill_ellipse(cx + dx * r, cy + dy * r, r * 0.24, r * 0.3, CAT)
        ring_ellipse(cx + dx * r, cy + dy * r, r * 0.24, r * 0.3, 5, INK)
    if beans:
        fill_ellipse(cx, cy + r * 0.28, r * 0.42, r * 0.34, PINK)
        for dx in (-0.52, 0.0, 0.52):
            fill_ellipse(cx + dx * r, cy - r * 0.3, r * 0.17, r * 0.22, PINK)


def draw_arms():
    # LEFT foreleg raised high: "who, me?" -- paw up beside the head
    thick_line(292, 620, 168, 500, 74, INK)
    thick_line(292, 620, 168, 500, 58, CAT)
    fill_rot_ellipse(224, 556, 34, 12, 54, CAT_D)  # stripe
    draw_paw(152, 462, 52)

    # RIGHT foreleg stretched out, paw still hovering over the mug it
    # definitely did not just push. Caught mid-retreat.
    thick_line(492, 628, 636, 700, 74, INK)
    thick_line(492, 628, 636, 700, 58, CAT)
    fill_rot_ellipse(556, 662, 34, 12, 26, CAT_D)  # stripe
    # coffee drip falling from the guilty paw
    fill_circle(676, 756, 9, COFFEE)
    fill_poly([(668, 748), (684, 748), (676, 724)], COFFEE)
    draw_paw(676, 712, 50, beans=False)
    # wet coffee smear on the paw pads
    fill_ellipse(676, 726, 30, 18, COFFEE)
    fill_ellipse(650, 700, 12, 10, COFFEE_L)


def draw_head():
    hx, hy = 392, 372
    # flattened "airplane" ears, pressed sideways in guilt
    left_ear = [(268, 268), (118, 300), (196, 392), (282, 372)]
    right_ear = [(516, 268), (666, 300), (588, 392), (502, 372)]
    for ear in (left_ear, right_ear):
        fill_poly(ear, CAT)
        poly_outline(ear, 10, INK)
    fill_poly([(252, 296), (166, 314), (216, 366)], PINK)
    fill_poly([(532, 296), (618, 314), (568, 366)], PINK)

    # big round head
    fill_ellipse(hx, hy, 208, 182, CAT)
    ellipse_outline(hx, hy, 208, 182, 11, INK)
    # forehead tabby stripes
    for dx, a in ((-78, -14), (-28, -5), (28, 5), (78, 14)):
        fill_rot_ellipse(hx + dx, hy - 138, 13, 40, a, CAT_D)
    # cheek stripes
    for sx, sy, a in ((-168, 30, 16), (-176, 74, 26),
                      (168, 30, -16), (176, 74, -26)):
        fill_rot_ellipse(hx + sx, hy + sy, 38, 11, a, CAT_D)

    # cream muzzle
    fill_ellipse(hx, hy + 104, 108, 66, BELLY)
    fill_ellipse(hx - 52, hy + 84, 56, 44, BELLY)
    fill_ellipse(hx + 52, hy + 84, 56, 44, BELLY)

    # ---- huge wide guilty eyes, staring hard AWAY from the mug ----
    for ex in (hx - 84, hx + 84):
        fill_ellipse(ex, hy - 28, 62, 72, EYE)
        ellipse_outline(ex, hy - 28, 62, 72, 9, INK)
        # iris + pupil shoved to the far left: "I see nothing."
        fill_circle(ex - 30, hy - 44, 27, IRIS)
        ring_ellipse(ex - 30, hy - 44, 27, 27, 5, INK)
        fill_ellipse(ex - 32, hy - 44, 11, 19, PUPIL)
        fill_circle(ex - 40, hy - 56, 7, WHITE)
    # raised, slanted guilty brows
    thick_line(hx - 150, hy - 118, hx - 40, hy - 138, 13, INK)
    thick_line(hx + 150, hy - 118, hx + 40, hy - 138, 13, INK)

    # nose and a tight, wobbly "not me" mouth
    fill_poly([(hx - 24, hy + 62), (hx + 24, hy + 62), (hx, hy + 92)], NOSE)
    poly_outline([(hx - 24, hy + 62), (hx + 24, hy + 62), (hx, hy + 92)],
                 6, INK)
    thick_line(hx, hy + 92, hx, hy + 108, 7, INK)
    arc(hx - 34, hy + 100, 34, 24, 20, 160, 8, INK)    # left mouth curl
    arc(hx + 34, hy + 100, 34, 24, 20, 160, 8, INK)    # right mouth curl
    # one fang poking out, mid-lie
    fill_poly([(hx + 44, hy + 116), (hx + 66, hy + 112), (hx + 54, hy + 142)],
              WHITE)
    poly_outline([(hx + 44, hy + 116), (hx + 66, hy + 112),
                  (hx + 54, hy + 142)], 5, INK)
    # blush of shame
    fill_ellipse(hx - 148, hy + 66, 34, 17, (250, 170, 140))
    fill_ellipse(hx + 148, hy + 66, 34, 17, (250, 170, 140))

    # drooping whiskers
    for sx, sy, exx, eyy in ((-96, 76, -238, 58), (-100, 100, -242, 116),
                              (-92, 122, -222, 168), (96, 76, 238, 58),
                              (100, 100, 242, 116), (92, 122, 222, 168)):
        thick_line(hx + sx, hy + sy, hx + exx, hy + eyy, 6, INK)


def draw_panic():
    # sweat drops flying off the guilty head
    for x, y, r in ((84, 238, 20), (616, 192, 26),
                    (706, 238, 20), (298, 122, 20)):
        teardrop(x, y, r, SWEAT)
        ring_ellipse(x, y + r * 0.35, r * 0.78, r * 0.78, 4, MUG_D)
    # tremble marks around the raised paw and the hovering paw
    for x, y, a in ((66, 398, -30), (58, 462, 0), (74, 526, 30),
                    (744, 640, -40), (762, 700, 0)):
        dx = 30 * math.cos(math.radians(a))
        dy = 30 * math.sin(math.radians(a))
        thick_line(x - dx, y - dy, x + dx, y + dy, 9, INK)


def paw_print(cx, cy, s, deg, col):
    fill_rot_ellipse(cx, cy, 20 * s, 16 * s, deg, col)
    th = math.radians(deg)
    for dx, dy in ((-24, -20), (-8, -28), (8, -28), (24, -20)):
        x = cx + (dx * math.cos(th) - dy * math.sin(th)) * s
        y = cy + (dx * math.sin(th) + dy * math.cos(th)) * s
        fill_circle(x, y, 7.5 * s, col)


def draw_spill():
    # the spreading coffee puddle, creeping toward the cat's feet
    fill_ellipse(806, 856, 196, 52, COFFEE)
    fill_ellipse(660, 838, 120, 38, COFFEE)
    fill_ellipse(902, 824, 104, 40, COFFEE)
    fill_ellipse(756, 812, 130, 34, COFFEE)
    fill_ellipse(560, 862, 62, 22, COFFEE)
    # glossy highlights on the puddle
    fill_ellipse(730, 842, 74, 13, COFFEE_L)
    fill_ellipse(880, 850, 52, 10, COFFEE_L)
    fill_ellipse(622, 828, 34, 8, COFFEE_L)
    # splash droplets flung outward
    for x, y, r in ((598, 796, 11), (640, 772, 8), (946, 782, 10),
                    (978, 824, 8), (520, 830, 8), (700, 902, 9),
                    (952, 884, 11), (586, 884, 7)):
        fill_circle(x, y, r, COFFEE)
    # a drip running off toward the bottom edge
    thick_line(846, 892, 852, 952, 17, COFFEE)
    fill_circle(853, 960, 13, COFFEE)
    # incriminating coffee paw prints, marching away from the scene
    paw_print(612, 920, 0.95, -32, COFFEE)
    paw_print(500, 952, 0.95, -18, COFFEE)
    paw_print(398, 924, 0.9, -38, COFFEE)


def draw_mug():
    # knocked clean over on its side, mouth facing the cat, base to the
    # right; axis tilted so it still looks like it is settling.
    ang = -16
    th = math.radians(ang)
    cx, cy = 828, 762          # centre of the mug body
    half_len, half_h = 92, 74  # along axis / across

    def pt(along, across):
        return (cx + along * math.cos(th) - across * math.sin(th),
                cy + along * math.sin(th) + across * math.cos(th))

    # handle, now sticking up off the top side
    hx, hy = pt(38, -half_h - 6)
    ring_ellipse(hx, hy - 26, 46, 40, 19, INK)
    ring_ellipse(hx, hy - 26, 46, 40, 11, MUG)

    # body
    corners = [pt(-half_len, -half_h), pt(half_len, -half_h),
               pt(half_len, half_h), pt(-half_len, half_h)]
    fill_poly(corners, MUG)
    # shaded underside + top highlight stripe
    fill_poly([pt(-half_len, 26), pt(half_len, 26),
               pt(half_len, half_h), pt(-half_len, half_h)], MUG_D)
    fill_poly([pt(-half_len, -half_h), pt(half_len, -half_h),
               pt(half_len, -half_h + 26), pt(-half_len, -half_h + 26)],
              MUG_L)
    # a white stripe and a little fish logo, now sideways
    fill_poly([pt(-16, -half_h), pt(6, -half_h), pt(6, half_h),
               pt(-16, half_h)], WHITE)
    fx, fy = pt(48, 2)
    fill_rot_ellipse(fx, fy, 30, 15, ang, WHITE)
    tx, ty = pt(80, 2)
    fill_poly([(tx, ty), pt(96, -16), pt(96, 20)], WHITE)
    ex, ey = pt(34, -4)
    fill_circle(ex, ey, 4.5, MUG_D)
    poly_outline(corners, 10, INK)

    # base of the mug (right end)
    bx, by = pt(half_len, 0)
    fill_rot_ellipse(bx, by, 26, half_h, ang, MUG_D)
    rot_ellipse_outline(bx, by, 26, half_h, ang, 9, INK)
    fill_rot_ellipse(bx, by, 13, half_h - 20, ang, MUG)

    # open mouth (left end) with the last of the coffee pouring out
    mx, my = pt(-half_len, 0)
    fill_rot_ellipse(mx, my, 30, half_h, ang, WHITE)
    rot_ellipse_outline(mx, my, 30, half_h, ang, 10, INK)
    fill_rot_ellipse(mx, my, 19, half_h - 16, ang, COFFEE)
    fill_rot_ellipse(mx - 4, my - 26, 8, 24, ang, COFFEE_L)
    # stream + dribble from the lip down into the puddle
    thick_line(mx - 18, my + 44, mx - 42, my + 104, 20, COFFEE)
    thick_line(mx - 6, my + 62, mx - 18, my + 108, 11, COFFEE)
    fill_circle(mx - 44, my + 112, 14, COFFEE)
    # (no motion arcs: the handle and the pouring coffee say it fell)


def draw_caption():
    # the alibi, delivered deadpan on a little plaque
    rounded_rect(74, 938, 876, 66, 20, CREAM)
    rounded_rect_outline(74, 938, 876, 66, 20, 8, INK)
    draw_text(512, 972, "IT WAS LIKE THAT WHEN I GOT HERE.", 4.3, INK)


def downsample():
    """Box-downsample the supersampled canvas to W x H RGB rows."""
    rows = []
    n = SS * SS
    half = n // 2
    for y in range(H):
        src = [canvas[y * SS + dy] for dy in range(SS)]
        out = bytearray(W * 3)
        for x in range(W):
            base = x * SS * 3
            for ch in range(3):
                total = 0
                for dy in range(SS):
                    row = src[dy]
                    for dx in range(SS):
                        total += row[base + dx * 3 + ch]
                out[x * 3 + ch] = (total + half) // n
        rows.append(bytes(out))
    return rows


def _chunk(tag, data):
    body = tag + data
    return (struct.pack(">I", len(data)) + body +
            struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))


def encode_png(rows):
    raw = b"".join(b"\x00" + row for row in rows)
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" +
            _chunk(b"IHDR", ihdr) +
            _chunk(b"IDAT", zlib.compress(raw, 9)) +
            _chunk(b"IEND", b""))


def render():
    draw_background()
    draw_spill()
    draw_tail()
    draw_body()
    draw_arms()
    draw_mug()
    draw_head()
    draw_panic()
    draw_caption()
    return encode_png(downsample())


def main():
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    parent = os.path.dirname(os.path.abspath(out))
    os.makedirs(parent, exist_ok=True)
    data = render()
    with open(out, "wb") as fh:
        fh.write(data)
    os.chmod(out, 0o644)
    print("wrote %s (%d bytes, %dx%d)" % (out, len(data), W, H))


if __name__ == "__main__":
    main()
