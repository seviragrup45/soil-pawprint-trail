#!/usr/bin/env python3
"""Wordless comedy entry: proud orange cat beside an overturned flowerpot.

Deterministically renders a 1024x1024 RGB PNG to /output/entry.png
(respecting MAKEFUN_OUTPUT_DIR, falling back to ./entry.png if needed).
Pure Python standard library + Pillow. No network, no assets, no text.
"""

import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

LOGICAL_SIZE = 1024
SCALE = 3

# Palette engineered for instant thumbnail contrast:
# cool deep teal wall | warm cream floor | vibrant orange cat |
# earthy terracotta pot | rich dark chocolate soil | lush plant greens
PALETTE = {
    "teal_top": (11, 76, 86),
    "teal_mid": (19, 114, 122),
    "teal_hi": (38, 146, 152),
    "teal_trim": (8, 58, 66),
    "teal_trim_hi": (34, 134, 140),
    "floor_top": (248, 226, 180),
    "floor_bot": (255, 241, 208),
    "floor_seam": (228, 198, 142),
    "floor_grain": (240, 214, 162),
    "shadow": (44, 30, 18),
    "orange": (246, 142, 38),
    "orange_hi": (255, 182, 88),
    "orange_sh": (214, 104, 24),
    "stripe": (184, 76, 16),
    "cream": (255, 246, 228),
    "cream_sh": (236, 214, 180),
    "pink": (240, 128, 138),
    "pink_soft": (248, 152, 156),
    "terra": (202, 86, 44),
    "terra_hi": (234, 128, 76),
    "terra_sh": (146, 50, 24),
    "terra_deep": (104, 32, 16),
    "soil_deep": (40, 23, 13),
    "soil_mid": (68, 42, 24),
    "soil_hi": (112, 72, 42),
    "soil_speck": (142, 98, 60),
    "green": (38, 164, 84),
    "green_hi": (88, 210, 114),
    "green_sh": (22, 118, 58),
    "green_stem": (34, 132, 66),
    "ink": (36, 20, 12),
    "white": (255, 255, 255),
}


def lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def with_alpha(rgb, alpha):
    return (rgb[0], rgb[1], rgb[2], int(max(0, min(255, alpha))))


def bezier_quad(p0, p1, p2, steps=28):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        pts.append((
            u * u * p0[0] + 2.0 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2.0 * u * t * p1[1] + t * t * p2[1],
        ))
    return pts


def bezier_cubic(p0, p1, p2, p3, steps=34):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        pts.append((
            u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1],
        ))
    return pts


def rotate_pt(px, py, cx, cy, angle_deg):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    dx, dy = px - cx, py - cy
    return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)


def ellipse_pts(cx, cy, rx, ry, angle_deg=0.0, steps=72):
    pts = []
    for i in range(steps):
        t = 2.0 * math.pi * i / steps
        x = cx + math.cos(t) * rx
        y = cy + math.sin(t) * ry
        pts.append(rotate_pt(x, y, cx, cy, angle_deg) if angle_deg else (x, y))
    return pts


def organic_blob_pts(cx, cy, rx, ry, wobble=0.10, seed=0.0, steps=76):
    pts = []
    for i in range(steps):
        t = 2.0 * math.pi * i / steps
        r = (
            1.0
            + wobble * math.sin(3.0 * t + seed)
            + wobble * 0.50 * math.sin(5.0 * t + seed * 1.9)
            + wobble * 0.22 * math.cos(7.0 * t - seed * 1.3)
        )
        pts.append((cx + math.cos(t) * rx * r, cy + math.sin(t) * ry * r))
    return pts


def tapered_ribbon_pts(center_pts, w_start, w_end, bulge=0.0):
    n = len(center_pts)
    left, right = [], []
    for i, (x, y) in enumerate(center_pts):
        t = i / max(1, n - 1)
        if i == 0:
            dx, dy = center_pts[1][0] - x, center_pts[1][1] - y
        elif i == n - 1:
            dx, dy = x - center_pts[i - 1][0], y - center_pts[i - 1][1]
        else:
            dx = center_pts[i + 1][0] - center_pts[i - 1][0]
            dy = center_pts[i + 1][1] - center_pts[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        hw = 0.5 * (w_start + (w_end - w_start) * t + bulge * math.sin(math.pi * t))
        left.append((x + nx * hw, y + ny * hw))
        right.append((x - nx * hw, y - ny * hw))
    return left + list(reversed(right))


class LayerCanvas:
    """Supersampled RGBA canvas where translucent layers ALWAYS alpha-composite properly."""

    def __init__(self, logical_size=LOGICAL_SIZE, scale=SCALE):
        self.logical = logical_size
        self.scale = scale
        self.size = logical_size * scale
        self.image = Image.new("RGBA", (self.size, self.size), (0, 0, 0, 255))

    def new_layer(self):
        return Image.new("RGBA", (self.size, self.size), (0, 0, 0, 0))

    def composite(self, layer):
        self.image = Image.alpha_composite(self.image, layer)

    def paint_alpha(self, draw_fn):
        """Run draw_fn(draw) on a fresh transparent layer and alpha-composite it cleanly."""
        layer = self.new_layer()
        draw_fn(ImageDraw.Draw(layer))
        self.composite(layer)

    def sc(self, val):
        return val * self.scale

    def spts(self, pts):
        s = self.scale
        return [(x * s, y * s) for x, y in pts]

    def sbox(self, x0, y0, x1, y1):
        s = self.scale
        return [x0 * s, y0 * s, x1 * s, y1 * s]

    def poly(self, draw, pts, fill=None, outline=None, width=0.0):
        sp = self.spts(pts)
        if fill is not None:
            draw.polygon(sp, fill=fill)
        if outline is not None and width > 0:
            self.stroke_closed(draw, pts, outline, width)

    def stroke_closed(self, draw, pts, color, width):
        sp = self.spts(pts)
        w = max(1, int(round(self.sc(width))))
        # Use joint="curve" with circular vertex caps only where needed; avoid wraparound spikes
        r = w / 2.0
        for px, py in sp:
            pass
        draw.line(sp + [sp[0]], fill=color, width=w, joint="curve")
        p0 = sp[0]
        draw.ellipse([p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r], fill=color)

    def stroke(self, draw, pts, color, width, rounded_caps=True):
        sp = self.spts(pts)
        w = max(1, int(round(self.sc(width))))
        draw.line(sp, fill=color, width=w, joint="curve")
        if rounded_caps and sp:
            r = w / 2.0
            for px, py in (sp[0], sp[-1]):
                draw.ellipse([px - r, py - r, px + r, py + r], fill=color)

    def stroke_tapered(self, draw, center_pts, w_start, w_end, color, bulge=0.0):
        pts = tapered_ribbon_pts(center_pts, w_start, w_end, bulge=bulge)
        self.poly(draw, pts, fill=color)
        # Round both ends nicely
        for pt, w in ((center_pts[0], w_start), (center_pts[-1], w_end)):
            if w > 0.5:
                self.ellipse(draw, pt[0], pt[1], w * 0.5, w * 0.5, fill=color)

    def ellipse(self, draw, cx, cy, rx, ry, fill=None, outline=None, width=0.0, angle=0.0):
        pts = ellipse_pts(cx, cy, rx, ry, angle_deg=angle, steps=76)
        self.poly(draw, pts, fill=fill, outline=outline, width=width)

    def draw_soft_shadow(self, shapes, alpha=66, blur=10.0):
        layer = self.new_layer()
        d = ImageDraw.Draw(layer)
        col = with_alpha(PALETTE["shadow"], alpha)
        for kind, data in shapes:
            if kind == "ellipse":
                cx, cy, rx, ry, ang = data
                self.ellipse(d, cx, cy, rx, ry, fill=col, angle=ang)
            elif kind == "poly":
                self.poly(d, data, fill=col)
        if blur > 0:
            layer = layer.filter(ImageFilter.GaussianBlur(radius=self.sc(blur)))
        self.composite(layer)

    def export_rgb(self):
        small = self.image.resize((self.logical, self.logical), Image.LANCZOS)
        return small.convert("RGB")


def apply_masked_fill(target_layer, mask_img, draw_fn):
    """Draw shapes onto a fresh layer and paste them clipped strictly to mask_img."""
    overlay = Image.new("RGBA", target_layer.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(overlay))
    clipped = Image.new("RGBA", target_layer.size, (0, 0, 0, 0))
    clipped.paste(overlay, (0, 0), mask_img)
    return Image.alpha_composite(target_layer, clipped)


def make_mask(size, draw_fn):
    m = Image.new("L", (size, size), 0)
    draw_fn(ImageDraw.Draw(m))
    return m


def draw_background(cv, rng):
    """Clean editorial teal wall with warm sunlit spotlight & bright cream floor."""
    wall_h = 636
    wall_px = int(cv.sc(wall_h))

    base = Image.new("RGBA", (cv.size, cv.size), PALETTE["floor_top"] + (255,))
    bd = ImageDraw.Draw(base)
    for y in range(0, wall_px, 4):
        t = y / max(1, wall_px)
        col = lerp_color(PALETTE["teal_top"], PALETTE["teal_mid"], t ** 0.85)
        bd.rectangle([0, y, cv.size, y + 4], fill=col + (255,))
    for y in range(wall_px, cv.size, 4):
        t = (y - wall_px) / max(1, cv.size - wall_px)
        col = lerp_color(PALETTE["floor_top"], PALETTE["floor_bot"], t ** 0.9)
        bd.rectangle([0, y, cv.size, y + 4], fill=col + (255,))
    cv.image = base

    # Soft radial wall glow behind the cat to make the orange silhouette SING
    glow = cv.new_layer()
    gd = ImageDraw.Draw(glow)
    for rx, ry, a in [(450, 420, 22), (340, 320, 32), (235, 225, 34)]:
        cv.ellipse(gd, 320, 385, rx, ry, fill=with_alpha(PALETTE["teal_hi"], a))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=cv.sc(28)))
    wall_mask = make_mask(cv.size, lambda m: m.rectangle([0, 0, cv.size, wall_px], fill=255))
    clipped_glow = Image.new("RGBA", (cv.size, cv.size), (0, 0, 0, 0))
    clipped_glow.paste(glow, (0, 0), wall_mask)
    cv.composite(clipped_glow)

    # Subtle diagonal warm light beam from upper left across the teal wall
    cv.paint_alpha(lambda d: cv.poly(
        d, [(0, 0), (265, 0), (505, wall_h), (85, wall_h)],
        fill=with_alpha(PALETTE["floor_bot"], 13)
    ))

    # Crisp wainscoting baseboard molding
    def draw_trim(d):
        d.rectangle(cv.sbox(0, wall_h - 18, 1024, wall_h + 12), fill=PALETTE["teal_trim"] + (255,))
        d.rectangle(cv.sbox(0, wall_h - 18, 1024, wall_h - 11), fill=PALETTE["teal_trim_hi"] + (255,))
        d.rectangle(cv.sbox(0, wall_h + 12, 1024, wall_h + 20), fill=with_alpha(PALETTE["shadow"], 48))

        # Quiet perspective floorboard seams (kept light so dark pawprints rule!)
        vp_x, vp_y = 512, 260
        for bx in (-150, 70, 295, 520, 745, 970, 1190):
            t = (wall_h + 12 - vp_y) / (1024 - vp_y)
            tx = vp_x + (bx - vp_x) * t
            cv.stroke(d, [(tx, wall_h + 12), (bx, 1024)],
                      with_alpha(PALETTE["floor_seam"], 125), 2.8, rounded_caps=False)

        # Gentle floor wood grain hints
        for _ in range(14):
            fy = rng.uniform(wall_h + 26, 1004)
            fx = rng.uniform(20, 900)
            fw = rng.uniform(55, 130)
            cv.stroke(d, [(fx, fy), (fx + fw, fy + rng.uniform(-1.5, 1.5))],
                      with_alpha(PALETTE["floor_grain"], 95), 2.4)

        cv.stroke(d, [(0, wall_h + 12), (1024, wall_h + 12)],
                  with_alpha(PALETTE["ink"], 80), 3.0, rounded_caps=False)

    cv.paint_alpha(draw_trim)


def draw_leaf(cv, draw, base_x, base_y, length, width, angle_deg,
              color_light=None, color_dark=None, vein_color=None,
              curve=0.14, outline_w=5.2, stem_len=0.0, shadow_only=False):
    """Draw a clean two-tone botanical pointed leaf with properly clamped side veins."""
    c_hi = color_light or PALETTE["green_hi"]
    c_sh = color_dark or PALETTE["green"]
    c_vein = vein_color or PALETTE["green_sh"]

    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux

    mid_offset = length * curve
    p0 = (base_x, base_y)
    p1 = (base_x + ux * length * 0.46 + px * mid_offset,
          base_y + uy * length * 0.46 + py * mid_offset)
    p2 = (base_x + ux * length, base_y + uy * length)
    spine = bezier_quad(p0, p1, p2, steps=26)

    if stem_len > 0 and not shadow_only:
        sb = (base_x - ux * stem_len, base_y - uy * stem_len)
        cv.stroke(draw, [sb, p0], PALETTE["ink"], outline_w + 6.5)
        cv.stroke(draw, [sb, p0], PALETTE["green_stem"], max(4.2, outline_w + 0.8))

    upper_edge, lower_edge = [], []
    n = len(spine)
    for i, (sx, sy) in enumerate(spine):
        t = i / (n - 1)
        if i == 0:
            dx, dy = spine[1][0] - sx, spine[1][1] - sy
        elif i == n - 1:
            dx, dy = sx - spine[i - 1][0], sy - spine[i - 1][1]
        else:
            dx, dy = spine[i + 1][0] - spine[i - 1][0], spine[i + 1][1] - spine[i - 1][1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln, dx / ln
        hw = 0.5 * width * math.sin(math.pi * (t ** 0.78))
        upper_edge.append((sx + nx * hw, sy + ny * hw))
        lower_edge.append((sx - nx * hw, sy - ny * hw))

    full_leaf = upper_edge + list(reversed(lower_edge))
    if shadow_only:
        cv.poly(draw, full_leaf, fill=c_sh)
        return

    upper_half = upper_edge + list(reversed(spine))
    lower_half = spine + list(reversed(lower_edge))

    # Solid two-tone fill
    cv.poly(draw, lower_half, fill=c_sh)
    cv.poly(draw, upper_half, fill=c_hi)

    # Central midrib + properly interpolated side veins (guaranteed strictly inside leaf!)
    cv.stroke(draw, spine[:-2], c_vein, max(2.6, outline_w * 0.62))
    for frac in (0.30, 0.52, 0.72):
        idx = int(frac * (n - 1))
        vx, vy = spine[idx]
        target_idx = min(n - 2, idx + 3)
        ux_t, uy_t = upper_edge[target_idx]
        lx_t, ly_t = lower_edge[target_idx]
        cv.stroke(draw, [(vx, vy), (vx + (ux_t - vx) * 0.66, vy + (uy_t - vy) * 0.66)],
                  c_vein, max(2.0, outline_w * 0.36))
        cv.stroke(draw, [(vx, vy), (vx + (lx_t - vx) * 0.66, vy + (ly_t - vy) * 0.66)],
                  c_vein, max(2.0, outline_w * 0.36))

    # Clean ink outline
    cv.stroke_closed(draw, full_leaf, PALETTE["ink"], outline_w)


def draw_soil_pawprint(cv, draw, cx, cy, size, angle_deg,
                       fill=None, edge_fill=None):
    """Unmistakable cat pawprint (heart-shaped main pad + 4 oval toes)."""
    body_col = fill or PALETTE["soil_deep"]
    rim_col = edge_fill or PALETTE["soil_mid"]
    a = math.radians(angle_deg)
    ux, uy = math.cos(a), math.sin(a)
    px, py = -uy, ux

    def place(fx, fy):
        return (cx + (ux * fx + px * fy) * size, cy + (uy * fx + py * fy) * size)

    # Main metacarpal pad
    pad_pts = []
    for i in range(44):
        t = 2.0 * math.pi * i / 44
        rx = 0.58 + 0.09 * math.cos(2.0 * t)
        ry = 0.64 - 0.14 * math.cos(t)
        pad_pts.append(place(math.cos(t) * rx * 0.78 - 0.16, math.sin(t) * ry * 0.88))

    halo_pts = [place(math.cos(2 * math.pi * i / 36) * 0.51 - 0.16,
                      math.sin(2 * math.pi * i / 36) * 0.64) for i in range(36)]
    cv.poly(draw, halo_pts, fill=rim_col)
    cv.poly(draw, pad_pts, fill=body_col)

    # Four splayed oval toes
    for fx, fy, rx, ry, tang in [
        (0.50, -0.58, 0.25, 0.19, -24),
        (0.77, -0.21, 0.27, 0.20, -8),
        (0.77, 0.21, 0.27, 0.20, 8),
        (0.50, 0.58, 0.25, 0.19, 24),
    ]:
        tx, ty = place(fx, fy)
        cv.ellipse(draw, tx, ty, rx * size * 1.12, ry * size * 1.12,
                   fill=rim_col, angle=angle_deg + tang)
        cv.ellipse(draw, tx, ty, rx * size, ry * size,
                   fill=body_col, angle=angle_deg + tang)


def draw_soil_spill(cv, rng):
    """Spilled rich dark potting soil radiating out of the overturned pot mouth."""
    layer = cv.new_layer()
    d = ImageDraw.Draw(layer)

    cv.poly(d, organic_blob_pts(760, 822, 238, 86, wobble=0.11, seed=1.1), fill=PALETTE["soil_deep"])
    cv.poly(d, organic_blob_pts(645, 838, 128, 52, wobble=0.13, seed=2.7), fill=PALETTE["soil_deep"])
    cv.poly(d, organic_blob_pts(850, 855, 130, 56, wobble=0.12, seed=4.2), fill=PALETTE["soil_deep"])

    cv.poly(d, organic_blob_pts(748, 814, 188, 60, wobble=0.13, seed=3.4), fill=PALETTE["soil_mid"])
    cv.poly(d, organic_blob_pts(652, 826, 94, 34, wobble=0.12, seed=0.8), fill=PALETTE["soil_mid"])

    cv.poly(d, organic_blob_pts(695, 800, 88, 22, wobble=0.14, seed=5.1), fill=PALETTE["soil_hi"])
    cv.poly(d, organic_blob_pts(825, 836, 68, 18, wobble=0.14, seed=1.9), fill=PALETTE["soil_hi"])

    clods = [
        (560, 840, 11, 7), (594, 878, 9, 6), (632, 896, 11, 6),
        (706, 910, 14, 8), (790, 922, 16, 9), (898, 912, 13, 8),
        (960, 876, 17, 10), (988, 824, 12, 8), (940, 902, 9, 6),
        (586, 796, 9, 6), (648, 888, 7, 5), (748, 916, 9, 6),
    ]
    for cx, cy, rx, ry in clods:
        cv.ellipse(d, cx, cy, rx, ry, fill=PALETTE["soil_deep"], angle=rng.uniform(-25, 25))
        cv.ellipse(d, cx - rx * 0.2, cy - ry * 0.25, rx * 0.48, ry * 0.42, fill=PALETTE["soil_hi"])

    for _ in range(56):
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(0.08, 0.90)
        sx = 758 + math.cos(ang) * 212 * rad
        sy = 824 + math.sin(ang) * 66 * rad
        sr = rng.uniform(3.0, 8.0)
        col = rng.choice([PALETTE["soil_deep"], PALETTE["soil_hi"], PALETTE["soil_speck"]])
        cv.ellipse(d, sx, sy, sr, sr * 0.65, fill=col, angle=rng.uniform(0, 180))

    cv.composite(layer)


def draw_pawprint_trail(cv, rng):
    """Unmistakable curved trail of dark soil pawprints on the bright cream floor."""
    # One dusty lighter print pressed directly in the dark spill edge
    cv.paint_alpha(lambda d: draw_soil_pawprint(
        cv, d, 650, 854, 28, 165,
        fill=PALETTE["soil_hi"], edge_fill=PALETTE["soil_mid"]
    ))

    # Three bold, crisp, well-separated prints arching cleanly across the cream floor
    # directly toward the cat's muddy right front paw at (~386, 822)
    trail = [
        (584, 914, 34, 174, 255),
        (502, 944, 33, 152, 248),
        (424, 902, 30, 128, 232),
    ]
    for cx, cy, sz, ang, alp in trail:
        def _stamp(d, cx=cx, cy=cy, sz=sz, ang=ang, alp=alp):
            draw_soil_pawprint(cv, d, cx, cy, sz, ang,
                               fill=with_alpha(PALETTE["soil_deep"], alp),
                               edge_fill=with_alpha(PALETTE["soil_mid"], int(alp * 0.85)))
        cv.paint_alpha(_stamp)

    # Tiny crumbs trailing off the dirty paw
    crumbs = cv.new_layer()
    cd = ImageDraw.Draw(crumbs)
    for cx, cy, r in [(448, 864, 5.2), (468, 882, 3.8), (542, 900, 4.4),
                      (408, 860, 5.8), (620, 892, 4.5), (376, 866, 4.0),
                      (466, 922, 3.6), (544, 946, 3.6)]:
        cv.ellipse(cd, cx, cy, r, r * 0.72, fill=PALETTE["soil_mid"], angle=rng.uniform(0, 180))
    cv.composite(crumbs)


def draw_cat(cv, rng):
    """Giant upright orange tabby: proud puffed chest, closed smug eyes, dirty right paw, forehead leaf."""
    cat_layer = cv.new_layer()
    d = ImageDraw.Draw(cat_layer)

    # ---- Proud upright curling tail (viewer's left) ----
    tail_spine = bezier_cubic((164, 792), (62, 756), (48, 568), (122, 506), steps=42)
    tail_poly = tapered_ribbon_pts(tail_spine, 58, 42, bulge=10)
    cv.poly(d, tail_poly, fill=PALETTE["orange"])
    cv.ellipse(d, 122, 506, 22, 22, fill=PALETTE["orange"])
    # Subtle warm shadow along inner-lower edge of tail
    for idx in (8, 15, 22, 29, 36):
        tx, ty = tail_spine[idx]
        nx = tail_spine[min(len(tail_spine) - 1, idx + 1)][0] - tail_spine[max(0, idx - 1)][0]
        ny = tail_spine[min(len(tail_spine) - 1, idx + 1)][1] - tail_spine[max(0, idx - 1)][1]
        ln = math.hypot(nx, ny) or 1.0
        px, py = -ny / ln, nx / ln
        cv.stroke(d, [(tx - px * 20, ty - py * 20), (tx + px * 20, ty + py * 20)],
                  PALETTE["stripe"], 11.5)
    cv.stroke_closed(d, tapered_ribbon_pts(tail_spine, 59, 43, bulge=10), PALETTE["ink"], 6.6)

    # ---- Plump sitting haunches ----
    for cx, cy, rx, ry, ang, sh_side in [
        (204, 756, 108, 110, -8, -1),
        (430, 760, 104, 106, 10, 1),
    ]:
        cv.ellipse(d, cx, cy, rx, ry, fill=PALETTE["orange"], angle=ang)
        # Solid layered shading (NO alpha bugs!)
        cv.ellipse(d, cx + sh_side * 16, cy + 16, rx * 0.80, ry * 0.82,
                   fill=PALETTE["orange_sh"], angle=ang)
        cv.ellipse(d, cx - sh_side * 9, cy - 12, rx * 0.81, ry * 0.77,
                   fill=PALETTE["orange"], angle=ang)
        for off in (-28, 12, 48):
            cv.stroke(d, [(cx + sh_side * 58, cy + off), (cx + sh_side * 14, cy + off + 7)],
                      PALETTE["stripe"], 10.5)
        cv.ellipse(d, cx, cy, rx, ry, outline=PALETTE["ink"], width=6.6, angle=ang)

    # ---- Upright puffed torso (clipped cleanly so right shadow never bleeds!) ----
    torso_pts = (
        bezier_quad((176, 822), (168, 558), (214, 424), steps=22)
        + bezier_quad((214, 424), (318, 384), (426, 428), steps=16)
        + bezier_quad((426, 428), (476, 560), (464, 822), steps=22)
        + bezier_quad((464, 822), (320, 858), (176, 822), steps=16)
    )
    torso_mask = make_mask(cv.size, lambda m: cv.poly(m, torso_pts, fill=255))
    cv.poly(d, torso_pts, fill=PALETTE["orange"])
    # Apply right-side warm shadow clipped cleanly to torso
    cat_layer = apply_masked_fill(
        cat_layer, torso_mask,
        lambda sd: cv.ellipse(sd, 456, 620, 74, 235, fill=with_alpha(PALETTE["orange_sh"], 165))
    )
    d = ImageDraw.Draw(cat_layer)
    # Left sunlit rim glow clipped cleanly
    cat_layer = apply_masked_fill(
        cat_layer, torso_mask,
        lambda sd: cv.ellipse(sd, 192, 575, 42, 165, fill=with_alpha(PALETTE["orange_hi"], 120))
    )
    d = ImageDraw.Draw(cat_layer)
    cv.stroke_closed(d, torso_pts, PALETTE["ink"], 6.8)

    # ---- Fluffy puffed cream chest ruff ----
    chest_pts = (
        bezier_cubic((216, 462), (192, 548), (208, 650), (236, 704), steps=22)
        + bezier_quad((236, 704), (322, 762), (408, 704), steps=18)
        + bezier_cubic((408, 704), (436, 646), (452, 544), (424, 460), steps=22)
        + bezier_quad((424, 460), (322, 488), (216, 462), steps=16)
    )
    cv.poly(d, chest_pts, fill=PALETTE["cream"])
    # Soft warm shadow directly beneath the lifted chin
    chest_mask = make_mask(cv.size, lambda m: cv.poly(m, chest_pts, fill=255))
    cat_layer = apply_masked_fill(
        cat_layer, chest_mask,
        lambda sd: cv.ellipse(sd, 322, 464, 108, 52, fill=PALETTE["cream_sh"])
    )
    d = ImageDraw.Draw(cat_layer)
    # Subtle puffed lower chest shading curves
    cv.stroke(d, bezier_quad((238, 560), (266, 598), (306, 582), 14), PALETTE["cream_sh"], 6.0)
    cv.stroke(d, bezier_quad((406, 558), (378, 596), (338, 580), 14), PALETTE["cream_sh"], 6.0)
    cv.stroke(d, bezier_quad((286, 616), (322, 640), (358, 614), 14), PALETTE["cream_sh"], 5.8)

    # ---- Soft organic parallel front legs (emerging seamlessly from shoulders!) ----
    def draw_front_leg(cx_top, cx_bot, is_dirty):
        left_edge = bezier_cubic(
            (cx_top - 36, 584), (cx_top - 42, 640), (cx_bot - 36, 735), (cx_bot - 36, 800), steps=20
        )
        right_edge = bezier_cubic(
            (cx_top + 36, 584), (cx_top + 42, 640), (cx_bot + 36, 735), (cx_bot + 36, 800), steps=20
        )
        leg_poly = left_edge + list(reversed(right_edge))
        cv.poly(d, leg_poly, fill=PALETTE["orange"])

        # Cute rounded tabby stripes curving softly along outer side of each leg
        s_dir = -1 if not is_dirty else 1
        for sy in (644, 686, 728):
            ex = cx_bot + s_dir * 34
            ix = cx_bot + s_dir * 4
            cv.stroke(d, [(ex, sy), (ix, sy + 5)], PALETTE["stripe"], 9.5)

        # Open shoulder edge — only ink the sides so the legs feel smoothly attached to chest!
        cv.stroke(d, left_edge[2:], PALETTE["ink"], 6.2)
        cv.stroke(d, right_edge[2:], PALETTE["ink"], 6.2)

        # Soft cream chest fluff tuft overlapping the top of each leg seamlessly!
        cv.ellipse(d, cx_top, 594, 44, 24, fill=PALETTE["cream"])
        tuft_pts = [
            (cx_top - 40, 596), (cx_top - 16, 612), (cx_top + 4, 599),
            (cx_top + 22, 612), (cx_top + 42, 596),
        ]
        cv.stroke(d, tuft_pts, PALETTE["cream"], 18.0)
        cv.stroke(d, tuft_pts, PALETTE["cream_sh"], 5.2)

        if not is_dirty:
            # SPOTLESS BRIGHT CREAM PAW (hilarious contrast next to dirty paw!)
            cv.ellipse(d, cx_bot, 818, 46, 35, fill=PALETTE["cream"], outline=PALETTE["ink"], width=6.6)
            # Soft warm underside shadow on paw
            cv.ellipse(d, cx_bot, 834, 34, 14, fill=PALETTE["cream_sh"])
            # Short cute curved toe-divider lines from bottom edge!
            cv.stroke(d, [(cx_bot - 16, 822), (cx_bot - 19, 850)], PALETTE["ink"], 5.2)
            cv.stroke(d, [(cx_bot + 16, 822), (cx_bot + 19, 850)], PALETTE["ink"], 5.2)
            cv.stroke(d, [(cx_bot, 825), (cx_bot, 852)], PALETTE["ink"], 5.0)
        else:
            # DIRTY MUD-CAKED PAW (the smoking gun!)
            # Organic dripping mud climbing up the orange ankle!
            mud_cuff = (
                [(cx_bot - 39, 810)]
                + bezier_quad((cx_bot - 39, 756), (cx_bot - 22, 728), (cx_bot - 14, 760), 12)
                + bezier_quad((cx_bot - 14, 760), (cx_bot + 2, 712), (cx_bot + 16, 756), 12)
                + bezier_quad((cx_bot + 16, 756), (cx_bot + 30, 734), (cx_bot + 40, 764), 12)
                + [(cx_bot + 40, 810)]
            )
            cv.poly(d, mud_cuff, fill=PALETTE["soil_mid"])
            cv.stroke(d, mud_cuff[1:-1], PALETTE["ink"], 4.8)

            # Plump soil-coated paw
            cv.ellipse(d, cx_bot, 818, 49, 37, fill=PALETTE["soil_deep"], outline=PALETTE["ink"], width=6.6)
            cv.ellipse(d, cx_bot - 6, 804, 28, 15, fill=PALETTE["soil_mid"])
            # Chunky wet soil clods clinging around paw rim
            for mx, my, rx, ry in [
                (cx_bot - 32, 788, 11, 7),
                (cx_bot + 20, 780, 10, 7),
                (cx_bot + 38, 808, 9, 6),
                (cx_bot - 40, 818, 8, 6),
                (cx_bot + 8, 764, 7, 5),
            ]:
                cv.ellipse(d, mx, my, rx, ry, fill=PALETTE["soil_deep"])
                cv.ellipse(d, mx - 2, my - 2, rx * 0.45, ry * 0.42, fill=PALETTE["soil_hi"])
            # Short highlighted toe dividers so toes stay readable inside the mud
            cv.stroke(d, [(cx_bot - 17, 822), (cx_bot - 20, 851)], PALETTE["soil_hi"], 5.4)
            cv.stroke(d, [(cx_bot + 17, 822), (cx_bot + 20, 851)], PALETTE["soil_hi"], 5.4)
            cv.stroke(d, [(cx_bot, 825), (cx_bot, 853)], PALETTE["soil_hi"], 5.2)

    draw_front_leg(264, 262, is_dirty=False)
    draw_front_leg(378, 382, is_dirty=True)

    # ---- Head (tilted proudly upward!) ----
    # Slightly softened ears
    left_ear = (
        bezier_quad((160, 276), (154, 146), (170, 96), 14)
        + bezier_quad((170, 96), (222, 128), (288, 184), 14)
    )
    right_ear = (
        bezier_quad((484, 270), (482, 140), (466, 90), 14)
        + bezier_quad((466, 90), (414, 124), (350, 182), 14)
    )
    cv.poly(d, left_ear, fill=PALETTE["orange"], outline=PALETTE["ink"], width=6.8)
    cv.poly(d, right_ear, fill=PALETTE["orange"], outline=PALETTE["ink"], width=6.8)
    # Inner pink ears + soft cream tufts
    cv.poly(d, [(186, 238), (186, 134), (258, 192)], fill=PALETTE["pink"])
    cv.poly(d, [(456, 232), (448, 130), (382, 190)], fill=PALETTE["pink"])
    cv.poly(d, [(190, 242), (218, 212), (242, 236)], fill=PALETTE["cream"])
    cv.poly(d, [(452, 236), (424, 206), (400, 232)], fill=PALETTE["cream"])

    # Main head silhouette
    head_cx, head_cy = 322, 326
    head_pts = ellipse_pts(head_cx, head_cy, 198, 162, angle_deg=-2, steps=80)
    head_mask = make_mask(cv.size, lambda m: cv.poly(m, head_pts, fill=255))
    cv.poly(d, head_pts, fill=PALETTE["orange"])

    # Clipped sunlit forehead glow & subtle warm cheek underside shadow (PURE ORANGE TONES!)
    cat_layer = apply_masked_fill(
        cat_layer, head_mask,
        lambda sd: cv.ellipse(sd, head_cx - 28, head_cy - 54, 128, 66,
                              fill=with_alpha(PALETTE["orange_hi"], 145), angle=-4)
    )
    cat_layer = apply_masked_fill(
        cat_layer, head_mask,
        lambda sd: cv.ellipse(sd, head_cx + 26, head_cy + 104, 168, 64,
                              fill=with_alpha(PALETTE["orange_sh"], 115), angle=-2)
    )
    d = ImageDraw.Draw(cat_layer)

    # Cream raised muzzle & proud chin puff
    cv.ellipse(d, head_cx + 2, 396, 112, 78, fill=PALETTE["cream"], angle=-2)
    cv.ellipse(d, head_cx + 2, 424, 88, 52, fill=PALETTE["cream_sh"], angle=-2)
    cv.ellipse(d, head_cx + 2, 404, 92, 54, fill=PALETTE["cream"], angle=-2)

    # Soft rosy alpha-blended blush ovals on cheeks (properly composited!)
    cat_layer = apply_masked_fill(
        cat_layer, head_mask,
        lambda sd: (
            cv.ellipse(sd, 196, 356, 36, 20, fill=with_alpha(PALETTE["pink_soft"], 165), angle=-4),
            cv.ellipse(sd, 448, 350, 36, 20, fill=with_alpha(PALETTE["pink_soft"], 165), angle=2),
        )
    )
    d = ImageDraw.Draw(cat_layer)

    # Classic tabby forehead M-stripes + cheek stripes
    cv.stroke(d, [(282, 180), (292, 228)], PALETTE["stripe"], 12.0)
    cv.stroke(d, [(320, 174), (320, 238)], PALETTE["stripe"], 13.5)
    cv.stroke(d, [(358, 180), (348, 226)], PALETTE["stripe"], 12.0)
    for y_off in (298, 334):
        cv.stroke(d, [(142, y_off), (186, y_off + 10)], PALETTE["stripe"], 10.5)
        cv.stroke(d, [(500, y_off - 4), (456, y_off + 8)], PALETTE["stripe"], 10.5)

    # Crisp outer ink contour around head
    cv.stroke_closed(d, head_pts, PALETTE["ink"], 7.2)

    # ---- Proud smug closed eyes & raised eyebrows ----
    l_eye = bezier_cubic((196, 294), (224, 338), (272, 336), (296, 292), steps=28)
    r_eye = bezier_cubic((350, 290), (374, 334), (422, 332), (448, 288), steps=28)
    cv.stroke(d, l_eye, PALETTE["ink"], 11.8)
    cv.stroke(d, r_eye, PALETTE["ink"], 11.8)
    # Jaunty smug upturned corner flicks
    cv.stroke(d, [(198, 294), (184, 278)], PALETTE["ink"], 7.6)
    cv.stroke(d, [(446, 288), (460, 272)], PALETTE["ink"], 7.6)

    # Raised proud eyebrows
    cv.stroke(d, bezier_quad((198, 250), (242, 218), (286, 244), 20), PALETTE["stripe"], 9.5)
    cv.stroke(d, bezier_quad((358, 242), (402, 212), (446, 240), 20), PALETTE["stripe"], 9.5)

    # ---- High pink nose & deliciously smug asymmetric smirk ----
    nose_pts = bezier_quad((300, 338), (324, 330), (348, 338), steps=12) + [(324, 364)]
    cv.poly(d, nose_pts, fill=PALETTE["pink"], outline=PALETTE["ink"], width=5.0)
    cv.ellipse(d, 316, 342, 6.5, 4.0, fill=PALETTE["white"])

    # Asymmetric satisfied smirk (viewer-right lifts wickedly high!)
    cv.stroke(d, [(324, 364), (324, 390)], PALETTE["ink"], 6.2)
    cv.stroke(d, bezier_quad((324, 390), (298, 408), (270, 386), 20), PALETTE["ink"], 6.8)
    cv.stroke(d, bezier_cubic((324, 390), (350, 410), (382, 402), (398, 368), 22), PALETTE["ink"], 6.8)
    cv.stroke(d, [(393, 362), (404, 369)], PALETTE["ink"], 5.2)

    # Proud white whiskers fanning wide with subtle warm shadow contour
    whiskers = [
        ((232, 356), (144, 334), (82, 338)),
        ((230, 376), (140, 378), (76, 394)),
        ((234, 396), (154, 416), (104, 438)),
        ((416, 350), (506, 326), (566, 330)),
        ((418, 370), (510, 370), (572, 386)),
        ((414, 390), (498, 408), (548, 430)),
    ]
    for p0, p1, p2 in whiskers:
        wpts = bezier_quad(p0, p1, p2, steps=18)
        cv.stroke(d, wpts, with_alpha(PALETTE["ink"], 85), 8.2)
        cv.stroke(d, wpts, PALETTE["white"], 5.0)

    # Tiny whisker pad freckles
    for wx, wy in [(262, 368), (272, 380), (252, 382), (384, 364), (374, 376), (396, 378)]:
        cv.ellipse(d, wx, wy, 2.5, 2.5, fill=PALETTE["stripe"])

    cv.composite(cat_layer)

    # ---- THE INCRIMINATING GREEN LEAF STUCK ON THE FOREHEAD ----
    # Properly alpha-composited soft contact shadow under the leaf
    cv.paint_alpha(lambda sd: draw_leaf(
        cv, sd, 344, 198, 138, 66, -24,
        color_light=with_alpha(PALETTE["shadow"], 68),
        color_dark=with_alpha(PALETTE["shadow"], 68),
        curve=0.18, outline_w=0.0, shadow_only=True
    ))

    def draw_forehead_leaf(ld):
        # Little smudge of dark potting soil holding the stem onto the forehead!
        cv.ellipse(ld, 338, 194, 16, 10, fill=PALETTE["soil_mid"], angle=-18)
        cv.ellipse(ld, 330, 200, 7, 5, fill=PALETTE["soil_deep"])
        draw_leaf(cv, ld, 340, 190, 144, 68, -26,
                  color_light=PALETTE["green_hi"],
                  color_dark=PALETTE["green"],
                  vein_color=PALETTE["green_sh"],
                  curve=0.18, outline_w=5.4, stem_len=24.0)
        # Tiny soil speck sitting right on the green leaf!
        cv.ellipse(ld, 396, 166, 6.0, 4.2, fill=PALETTE["soil_deep"], angle=15)

    cv.paint_alpha(draw_forehead_leaf)


def draw_pot_and_plant(cv, rng):
    """Overturned terracotta flowerpot at front right with stems pouring out of the mouth."""
    # Back sprawling plant stems/leaves emerging cleanly from INSIDE the pot mouth (~662, 668)
    back = cv.new_layer()
    bd = ImageDraw.Draw(back)

    stems = [
        # Arching high upper-left (clean gap right of cat's whiskers!)
        bezier_cubic((666, 646), (650, 536), (628, 462), (612, 418), steps=24),
        # Arching boldly up-right over the overturned pot body
        bezier_cubic((672, 636), (696, 520), (754, 466), (808, 452), steps=24),
        # Reaching right past the rim
        bezier_cubic((680, 652), (760, 560), (838, 534), (888, 532), steps=24),
    ]
    for st in stems:
        cv.stroke(bd, st, PALETTE["ink"], 20.0)
        cv.stroke(bd, st, PALETTE["green_stem"], 12.0)

    draw_leaf(cv, bd, 612, 420, 132, 64, -118, PALETTE["green_hi"], PALETTE["green"], curve=0.16, outline_w=5.2)
    draw_leaf(cv, bd, 804, 454, 174, 86, -34, PALETTE["green_hi"], PALETTE["green"], curve=0.16, outline_w=5.4)
    draw_leaf(cv, bd, 884, 532, 146, 72, 4, PALETTE["green_hi"], PALETTE["green"], curve=0.13, outline_w=5.2)
    cv.composite(back)

    # ---- Overturned Terracotta Pot Body ----
    pot_layer = cv.new_layer()
    pd = ImageDraw.Draw(pot_layer)

    base_cap = bezier_quad((926, 620), (976, 732), (940, 844), steps=26)
    pot_silhouette = [(678, 532)] + base_cap + [(660, 816)]
    pot_mask = make_mask(cv.size, lambda m: cv.poly(m, pot_silhouette, fill=255))
    cv.poly(pd, pot_silhouette, fill=PALETTE["terra"])

    # Cylindrical warm terracotta shading bands clipped strictly inside pot
    hi_band = [(678, 532), (928, 622), (942, 682), (674, 608)]
    sh_band = [(664, 732), (944, 778), (940, 844), (660, 816)]
    cv.poly(pd, hi_band, fill=PALETTE["terra_hi"])
    cv.poly(pd, sh_band, fill=PALETTE["terra_sh"])

    # Subtle authentic matte clay speckles (properly alpha-composited!)
    def draw_clay_specks(sd):
        for _ in range(34):
            tx = rng.uniform(705, 922)
            ty = rng.uniform(585, 805)
            tr = rng.uniform(2.2, 5.2)
            col = PALETTE["terra_deep"] if rng.random() < 0.72 else PALETTE["terra_hi"]
            cv.ellipse(sd, tx, ty, tr, tr * 0.7, fill=with_alpha(col, 85))

    pot_layer = apply_masked_fill(pot_layer, pot_mask, draw_clay_specks)
    pd = ImageDraw.Draw(pot_layer)

    # Crisp jagged cracks with warm edge highlight for ceramic depth
    crack1 = [(776, 592), (804, 654), (784, 706), (824, 756)]
    crack2 = [(804, 654), (858, 678), (878, 718)]
    cv.stroke(pd, [(x + 3.5, y + 2.0) for x, y in crack1], PALETTE["terra_hi"], 4.0)
    cv.stroke(pd, crack1, PALETTE["terra_deep"], 6.6)
    cv.stroke(pd, crack2, PALETTE["terra_deep"], 5.8)

    # Pot body contour
    cv.stroke_closed(pd, pot_silhouette, PALETTE["ink"], 7.2)

    # Thick classic collar rim around the mouth
    rim_outer = [(656, 506), (722, 526), (708, 842), (644, 828)]
    cv.poly(pd, rim_outer, fill=PALETTE["terra"])
    cv.poly(pd, [(656, 508), (720, 528), (717, 594), (652, 578)], fill=PALETTE["terra_hi"])
    cv.poly(pd, [(647, 756), (710, 770), (707, 840), (644, 826)], fill=PALETTE["terra_sh"])
    cv.stroke_closed(pd, rim_outer, PALETTE["ink"], 7.0)

    # Open elliptical mouth facing left-front
    cv.ellipse(pd, 654, 668, 56, 160, fill=PALETTE["terra_hi"], outline=PALETTE["ink"], width=7.0, angle=4)
    cv.ellipse(pd, 660, 668, 42, 138, fill=PALETTE["terra_deep"], angle=4)

    # Dark potting soil mound packed inside mouth pouring forward onto spill
    cv.poly(pd, organic_blob_pts(658, 702, 36, 102, wobble=0.10, seed=6.0), fill=PALETTE["soil_deep"])
    cv.ellipse(pd, 646, 720, 22, 58, fill=PALETTE["soil_mid"], angle=6)
    cv.ellipse(pd, 638, 748, 12, 26, fill=PALETTE["soil_hi"], angle=8)

    # Cascading soil ribbon tumbling right over the lower lip
    cv.poly(pd, organic_blob_pts(638, 814, 62, 34, wobble=0.14, seed=4.5), fill=PALETTE["soil_deep"])
    cv.ellipse(pd, 626, 804, 34, 14, fill=PALETTE["soil_mid"], angle=12)

    # Hero foreground stems emerging directly from inside the dark soil mouth!
    # Positioned cleanly RIGHT of the cat's muddy paw so nothing covers the punchline!
    fg_stem_1 = bezier_cubic((652, 658), (602, 646), (566, 616), (548, 588), steps=22)
    fg_stem_2 = bezier_cubic((648, 712), (602, 724), (566, 720), (538, 702), steps=20)
    for st in (fg_stem_1, fg_stem_2):
        cv.stroke(pd, st, PALETTE["ink"], 19.0)
        cv.stroke(pd, st, PALETTE["green_stem"], 11.5)

    draw_leaf(cv, pd, 550, 590, 124, 60, -158, PALETTE["green_hi"], PALETTE["green"], curve=0.17, outline_w=5.2)
    draw_leaf(cv, pd, 542, 702, 118, 56, 174, PALETTE["green_hi"], PALETTE["green"], curve=-0.16, outline_w=5.0)

    # Broken terracotta shard resting prominently on front edge of spill
    shard_pts = [(840, 876), (898, 852), (918, 894), (860, 900)]
    cv.poly(pd, shard_pts, fill=PALETTE["terra"], outline=PALETTE["ink"], width=5.6)
    cv.poly(pd, [(846, 876), (896, 856), (900, 874), (854, 886)], fill=PALETTE["terra_hi"])

    # Fallen leaf lying naturally across the spilled soil in right foreground
    draw_leaf(cv, pd, 700, 890, 146, 66, 15, PALETTE["green_hi"], PALETTE["green"], curve=-0.16, outline_w=5.2)

    cv.composite(pot_layer)


def render_scene():
    rng = random.Random(20261224)
    cv = LayerCanvas()

    draw_background(cv, rng)

    # Soft grounded contact shadows
    cv.draw_soft_shadow([
        ("ellipse", (320, 842, 224, 54, 0)),     # giant cat
        ("ellipse", (796, 838, 198, 58, 4)),     # overturned pot
        ("ellipse", (752, 862, 246, 48, 0)),     # soil spill
    ], alpha=66, blur=10.0)

    draw_soil_spill(cv, rng)
    draw_pawprint_trail(cv, rng)
    draw_cat(cv, rng)
    draw_pot_and_plant(cv, rng)

    return cv.export_rgb()


def save_output(image):
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, "entry.png")
        image.save(out_path, "PNG", optimize=True)
        return out_path
    except OSError:
        fallback = "entry.png"
        image.save(fallback, "PNG", optimize=True)
        return fallback


def main():
    img = render_scene()
    save_output(img)


if __name__ == "__main__":
    main()
