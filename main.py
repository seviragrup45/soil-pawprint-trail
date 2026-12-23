#!/usr/bin/env python3
"""Soil Pawprint Trail: a proud cat beside an overturned flowerpot.

One wordless 1024x1024 picture to /output/entry.png (MAKEFUN_OUTPUT_DIR
honoured, ./entry.png fallback). Pure PIL, deterministic, no text.
"""
import math
import os

from PIL import Image, ImageDraw

S = 3
W = 1024 * S
TEAL = (16, 96, 104)
TEAL_D = (10, 70, 80)
FLOOR = (250, 228, 178)
FLOOR_D = (238, 205, 145)
ORANGE = (246, 150, 48)
ORANGE_D = (214, 108, 24)
CREAM = (255, 242, 218)
PINK = (244, 130, 140)
TERRA = (196, 82, 44)
TERRA_D = (150, 54, 28)
TERRA_L = (226, 120, 70)
SOIL = (62, 38, 22)
SOIL_L = (96, 62, 36)
GREEN = (42, 168, 92)
GREEN_D = (24, 122, 64)
GREEN_L = (96, 205, 120)
INK = (44, 28, 18)
WHITE = (255, 255, 255)


def sc(v):
    return v * S


def box(x0, y0, x1, y1):
    return [sc(x0), sc(y0), sc(x1), sc(y1)]


def ell(d, x0, y0, x1, y1, fill, outline=None, width=0):
    d.ellipse(box(x0, y0, x1, y1), fill=fill, outline=outline,
              width=sc(width) if width else 1)


def poly(d, pts, fill, outline=None, width=0):
    p = [(sc(x), sc(y)) for x, y in pts]
    d.polygon(p, fill=fill)
    if outline:
        d.line(p + [p[0]], fill=outline, width=sc(width), joint="curve")


def line(d, pts, fill, width):
    d.line([(sc(x), sc(y)) for x, y in pts], fill=fill,
           width=sc(width), joint="curve")


def arc(d, x0, y0, x1, y1, a0, a1, fill, width):
    d.arc(box(x0, y0, x1, y1), a0, a1, fill=fill, width=sc(width))


def leaf(d, cx, cy, length, width, angle_deg, fill, vein=GREEN_D):
    """One pointed leaf centred near (cx, cy), tip toward angle."""
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux
    tip = (cx + ux * length / 2, cy + uy * length / 2)
    base = (cx - ux * length / 2, cy - uy * length / 2)
    pts = []
    for t in [i / 20 for i in range(21)]:
        w = math.sin(math.pi * t) * width / 2
        x = base[0] + (tip[0] - base[0]) * t
        y = base[1] + (tip[1] - base[1]) * t
        pts.append((x + px * w, y + py * w))
    for t in [i / 20 for i in range(20, -1, -1)]:
        w = math.sin(math.pi * t) * width / 2
        x = base[0] + (tip[0] - base[0]) * t
        y = base[1] + (tip[1] - base[1]) * t
        pts.append((x - px * w, y - py * w))
    poly(d, pts, fill, outline=INK, width=5)
    line(d, [base, tip], vein, 5)


def pawprint(d, cx, cy, size, angle_deg, fill=SOIL):
    """Soil pawprint: one pad + four toes, rotated by angle."""
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux

    def rot(dx, dy):
        return (cx + ux * dx + px * dy, cy + uy * dx + py * dy)

    # main pad (ellipse approximated by polygon so it can rotate)
    pts = []
    for i in range(28):
        t = 2 * math.pi * i / 28
        pts.append(rot(math.cos(t) * size * 0.62, math.sin(t) * size * 0.5))
    poly(d, pts, fill)
    for dx, dy, r in [(0.72, -0.62, 0.30), (0.95, -0.22, 0.33),
                      (0.95, 0.22, 0.33), (0.72, 0.62, 0.30)]:
        tx, ty = rot(dx * size, dy * size)
        ell(d, tx - r * size, ty - r * size, tx + r * size, ty + r * size, fill)


def blob(d, cx, cy, rx, ry, wobble, fill, seed=0):
    pts = []
    for i in range(40):
        t = 2 * math.pi * i / 40
        r = 1 + wobble * math.sin(3 * t + seed) + wobble * 0.6 * math.sin(5 * t + seed * 2)
        pts.append((cx + math.cos(t) * rx * r, cy + math.sin(t) * ry * r))
    poly(d, pts, fill)


def draw():
    img = Image.new("RGB", (W, W), TEAL)
    d = ImageDraw.Draw(img)

    # wall + floor
    d.rectangle(box(0, 0, 1024, 700), fill=TEAL)
    d.rectangle(box(0, 700, 1024, 1024), fill=FLOOR)
    d.rectangle(box(0, 688, 1024, 712), fill=TEAL_D)
    for x in range(60, 1024, 190):
        line(d, [(x, 1024), (x + 90, 712)], FLOOR_D, 7)
    # soft wall circles (decoration only, no text)
    for cx, cy, r in [(905, 130, 85), (95, 105, 55)]:
        ell(d, cx - r, cy - r, cx + r, cy + r, TEAL_D)

    # ---- soil spill (under everything on the floor) ----
    blob(d, 735, 872, 285, 90, 0.10, SOIL, seed=1)
    blob(d, 700, 858, 215, 66, 0.12, SOIL_L, seed=3)
    blob(d, 745, 888, 185, 48, 0.10, SOIL, seed=5)
    for cx, cy, r in [(905, 960, 26), (960, 880, 18), (850, 800, 15),
                      (640, 820, 13), (800, 955, 17)]:
        ell(d, cx - r, cy - r * 0.6, cx + r, cy + r * 0.6, SOIL)
    # light speckles so the soil reads as soil, not a black slab
    for cx, cy, r in [(620, 880, 9), (700, 925, 11), (790, 860, 8),
                      (860, 915, 10), (660, 955, 8), (760, 965, 9),
                      (905, 845, 7), (585, 920, 7)]:
        ell(d, cx - r, cy - r * 0.6, cx + r, cy + r * 0.6, SOIL_L)

    # pawprint trail on the CREAM floor: from the soil to the dirty paw,
    # toes pointing toward the cat (the way it walked away from the pot)
    pawprint(d, 565, 978, 33, 150)
    pawprint(d, 482, 988, 31, 140)
    # one pale print pressed into the dark soil itself
    pawprint(d, 625, 905, 32, 185, fill=SOIL_L)

    # ---- cat body (sitting very upright, chest out) ----
    # tail curling around the side, tip up proudly
    line(d, [(150, 880), (86, 800), (92, 660), (148, 598)], ORANGE, 62)
    ell(d, 117, 567, 179, 629, ORANGE)  # round tail tip
    arc(d, 78, 640, 178, 730, 200, 330, ORANGE_D, 13)
    arc(d, 72, 720, 172, 810, 200, 330, ORANGE_D, 13)
    # haunches
    ell(d, 108, 690, 330, 945, ORANGE, outline=INK, width=7)
    ell(d, 330, 690, 540, 945, ORANGE, outline=INK, width=7)
    # torso
    poly(d, [(185, 920), (205, 520), (265, 420), (400, 420),
             (470, 540), (480, 920)], ORANGE, outline=INK, width=7)
    # cream chest, puffed out
    ell(d, 240, 500, 440, 900, CREAM)
    # stripes on haunches
    for x0, y0, x1, y1 in [(150, 760, 230, 790), (150, 820, 235, 845),
                           (440, 760, 520, 790), (435, 820, 520, 845)]:
        line(d, [(x0, y0), (x1, y1)], ORANGE_D, 14)
    # front legs, perfectly parallel and neat
    for x in (266, 366):
        poly(d, [(x, 700), (x + 64, 700), (x + 64, 905), (x, 905)],
             ORANGE, outline=INK, width=6)
        ell(d, x - 16, 866, x + 80, 950, CREAM, outline=INK, width=7)
        for tx in (x + 12, x + 32, x + 52):
            line(d, [(tx, 884), (tx, 920)], INK, 6)
    # right front paw (near the pot) caked in soil, big and obvious
    ell(d, 350, 858, 452, 956, SOIL, outline=INK, width=7)
    for tx in (378, 401, 424):
        line(d, [(tx, 880), (tx, 924)], SOIL_L, 7)
    for cx, cy, r in [(372, 838, 15), (410, 826, 12), (436, 850, 10),
                      (392, 862, 9)]:
        ell(d, cx - r, cy - r, cx + r, cy + r, SOIL)

    # ---- head, chin lifted high ----
    # ears
    poly(d, [(178, 300), (196, 128), (300, 220)], ORANGE, outline=INK, width=7)
    poly(d, [(492, 300), (474, 128), (370, 220)], ORANGE, outline=INK, width=7)
    poly(d, [(202, 262), (212, 168), (272, 222)], PINK)
    poly(d, [(468, 262), (458, 168), (398, 222)], PINK)
    # face
    ell(d, 150, 190, 520, 540, ORANGE, outline=INK, width=8)
    # muzzle / chin raised
    ell(d, 235, 380, 445, 545, CREAM)
    # forehead stripes
    for x in (285, 335, 385):
        line(d, [(x, 212), (x, 268)], ORANGE_D, 15)
    # eyes shut in proud satisfaction, chin up: thick smug closed lids
    arc(d, 200, 292, 312, 382, 18, 162, INK, 16)
    arc(d, 362, 292, 474, 382, 18, 162, INK, 16)
    # raised brows above the closed eyes
    arc(d, 205, 252, 307, 318, 205, 335, ORANGE_D, 12)
    arc(d, 367, 252, 469, 318, 205, 335, ORANGE_D, 12)
    # nose high on the raised muzzle + asymmetric smug smirk
    poly(d, [(312, 398), (362, 398), (337, 432)], PINK, outline=INK, width=5)
    line(d, [(337, 432), (337, 452)], INK, 8)
    arc(d, 282, 418, 340, 482, 20, 145, INK, 10)
    arc(d, 334, 412, 404, 478, 25, 150, INK, 10)
    # blush
    ell(d, 182, 400, 258, 448, PINK)
    ell(d, 420, 400, 496, 448, PINK)
    # whiskers
    for y0, y1 in [(415, 400), (440, 445), (462, 488)]:
        line(d, [(245, y0), (128, y1)], WHITE, 7)
        line(d, [(432, y0), (548, y1)], WHITE, 7)
    # the guilty leaf stuck on the forehead
    leaf(d, 430, 205, 150, 74, -38, GREEN_L)

    # ---- overturned flowerpot, huge, right foreground ----
    # plant sprawling out of the mouth: long visible stems to each leaf
    line(d, [(660, 660), (565, 565)], GREEN_D, 17)
    line(d, [(655, 720), (585, 775)], GREEN_D, 17)
    line(d, [(700, 620), (795, 525)], GREEN_D, 17)
    line(d, [(720, 660), (855, 605)], GREEN_D, 17)
    leaf(d, 540, 540, 195, 95, 208, GREEN)
    leaf(d, 555, 800, 185, 90, 168, GREEN_L)
    leaf(d, 830, 490, 190, 92, -60, GREEN)
    leaf(d, 915, 595, 170, 84, -16, GREEN_L)
    # pot body on its side: wide mouth left, narrow base right-down
    poly(d, [(655, 565), (905, 660), (880, 905), (640, 845)],
         TERRA, outline=INK, width=8)
    poly(d, [(655, 565), (905, 660), (895, 745), (648, 680)], TERRA_L)
    # thick rim at the mouth, lighter so the pot shape reads at a glance
    poly(d, [(618, 540), (700, 562), (678, 878), (600, 852)],
         TERRA_L, outline=INK, width=8)
    # dark mouth opening with soil inside, spilling toward the floor
    ell(d, 585, 552, 688, 862, SOIL, outline=INK, width=7)
    ell(d, 608, 600, 668, 800, SOIL_L)
    blob(d, 620, 875, 95, 42, 0.14, SOIL, seed=7)
    # cracks on the pot
    line(d, [(790, 700), (820, 760), (800, 815)], TERRA_D, 8)
    line(d, [(820, 760), (862, 790)], TERRA_D, 8)
    # a fallen leaf on the soil
    leaf(d, 760, 945, 150, 70, 12, GREEN)

    return img.resize((1024, 1024), Image.LANCZOS)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        draw().save(path, "PNG", optimize=True)
    except OSError:
        draw().save("entry.png", "PNG", optimize=True)


if __name__ == "__main__":
    main()
