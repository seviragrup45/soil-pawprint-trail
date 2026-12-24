#!/usr/bin/env python3
"""Cat Crime Scene: Wordless Comedy.

Pure Python standard-library renderer that draws a 1024x1024 RGB cartoon
illustration of a smug orange tabby cat sitting beside an overturned
terracotta flowerpot, leaving behind spilled soil, paw prints, soil-smudged
paws, and a single incriminating leaf stuck on its forehead.

No third-party packages are used. All rasterization (with 2x supersampled
anti-aliasing) and PNG encoding are implemented directly with the stdlib.
"""

from __future__ import annotations

import math
import os
import random
import struct
import zlib
from typing import List, Sequence, Tuple

# ---------------------------------------------------------------------------
# Output configuration
# ---------------------------------------------------------------------------

OUT_SIZE = 1024
SUPERSAMPLE = 2
CANVAS_SIZE = OUT_SIZE * SUPERSAMPLE

DEFAULT_OUTPUT_PATH = "/output/entry.png"
ENV_OUTPUT_DIR = "MAKEFUN_OUTPUT_DIR"
OUTPUT_FILENAME = "entry.png"

# ---------------------------------------------------------------------------
# Named colour palette (RGB)
# ---------------------------------------------------------------------------

# Ink & shadows
INK = (34, 24, 23)
SHADOW_WALL = (19, 64, 74)
SHADOW_FLOOR = (196, 174, 140)
SHADOW_SOIL = (32, 20, 15)
SHADOW_DARK = (52, 39, 30)

# Wall & baseboard
WALL_TEAL_TOP = (24, 83, 97)
WALL_TEAL = (29, 98, 113)
WALL_TEAL_LOW = (34, 110, 125)
WALL_LIGHT_WASH = (68, 148, 156)
BASEBOARD_LIGHT = (232, 214, 184)
BASEBOARD_MAIN = (212, 189, 154)
BASEBOARD_SHADE = (176, 151, 117)

# Floor
FLOOR_CREAM = (243, 227, 196)
FLOOR_CREAM_ALT = (237, 219, 185)
FLOOR_CREAM_WARM = (250, 238, 214)
FLOOR_SEAM = (198, 172, 134)
FLOOR_GRAIN = (218, 196, 160)

# Terracotta flowerpot
POT_DARK = (146, 54, 34)
POT_MAIN = (199, 86, 52)
POT_LIGHT = (229, 118, 76)
POT_HIGHLIGHT = (242, 152, 108)
POT_RIM_MAIN = (211, 95, 58)
POT_RIM_SHADE = (159, 61, 38)
POT_INTERIOR = (68, 37, 27)
POT_INTERIOR_DEEP = (42, 22, 16)

# Soil & paw prints
SOIL_DEEP = (48, 30, 22)
SOIL_MAIN = (72, 46, 34)
SOIL_LIGHT = (99, 65, 48)
SOIL_SPECK = (128, 88, 66)
SOIL_SMUDGE = (64, 41, 30)
PAW_PRINT_DARK = (62, 39, 29)
PAW_PRINT_EDGE = (92, 62, 47)

# Plant & leaves
LEAF_DARK = (38, 102, 52)
LEAF_MAIN = (62, 154, 78)
LEAF_LIGHT = (104, 194, 96)
LEAF_VEIN = (34, 86, 44)
STEM_GREEN = (54, 128, 62)

# Orange tabby cat
CAT_ORANGE = (242, 141, 53)
CAT_ORANGE_LIGHT = (250, 174, 88)
CAT_ORANGE_SHADE = (206, 106, 32)
CAT_STRIPE = (182, 82, 22)
CAT_CREAM = (253, 237, 209)
CAT_CREAM_SHADE = (232, 208, 174)
CAT_EAR_PINK = (235, 144, 134)
CAT_EAR_SHADE = (212, 112, 106)
CAT_NOSE_PINK = (228, 116, 126)
CAT_NOSE_LIGHT = (246, 160, 168)
CAT_EYE_WHITE = (252, 249, 240)
CAT_EYE_IRIS = (154, 186, 68)
CAT_PUPIL = (28, 22, 20)
CAT_WHISKER = (44, 32, 28)

Color = Tuple[int, int, int]
Point = Tuple[float, float]


# ---------------------------------------------------------------------------
# Geometry & curve helpers
# ---------------------------------------------------------------------------

def clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(c0: Color, c1: Color, t: float) -> Color:
    t = clamp(t, 0.0, 1.0)
    return (
        int(round(c0[0] + (c1[0] - c0[0]) * t)),
        int(round(c0[1] + (c1[1] - c0[1]) * t)),
        int(round(c0[2] + (c1[2] - c0[2]) * t)),
    )


def rotate_point(x: float, y: float, cx: float, cy: float, angle: float) -> Point:
    ca = math.cos(angle)
    sa = math.sin(angle)
    dx = x - cx
    dy = y - cy
    return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)


def transform_points(
    points: Sequence[Point],
    tx: float = 0.0,
    ty: float = 0.0,
    angle: float = 0.0,
    sx: float = 1.0,
    sy: float = 1.0,
) -> List[Point]:
    ca = math.cos(angle)
    sa = math.sin(angle)
    out: List[Point] = []
    for px, py in points:
        x = px * sx
        y = py * sy
        out.append((tx + x * ca - y * sa, ty + x * sa + y * ca))
    return out


def sample_quad(p0: Point, p1: Point, p2: Point, steps: int = 16) -> List[Point]:
    pts: List[Point] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def sample_bezier(
    p0: Point, p1: Point, p2: Point, p3: Point, steps: int = 24
) -> List[Point]:
    pts: List[Point] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        mt2 = mt * mt
        t2 = t * t
        x = (
            mt2 * mt * p0[0]
            + 3.0 * mt2 * t * p1[0]
            + 3.0 * mt * t2 * p2[0]
            + t2 * t * p3[0]
        )
        y = (
            mt2 * mt * p0[1]
            + 3.0 * mt2 * t * p1[1]
            + 3.0 * mt * t2 * p2[1]
            + t2 * t * p3[1]
        )
        pts.append((x, y))
    return pts


def ellipse_points(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    angle: float = 0.0,
    steps: int = 48,
) -> List[Point]:
    ca = math.cos(angle)
    sa = math.sin(angle)
    pts: List[Point] = []
    for i in range(steps):
        theta = (2.0 * math.pi * i) / steps
        lx = rx * math.cos(theta)
        ly = ry * math.sin(theta)
        pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return pts


def make_leaf_polygon(
    length: float, width: float, bend: float = 0.0, steps: int = 18
) -> List[Point]:
    """Local leaf extending from (0, 0) to (length, 0) with optional curve."""
    upper = sample_bezier(
        (0.0, 0.0),
        (length * 0.28, -width * 0.92 + bend * 0.35),
        (length * 0.72, -width * 0.78 + bend * 0.85),
        (length, bend),
        steps=steps,
    )
    lower = sample_bezier(
        (length, bend),
        (length * 0.70, width * 0.76 + bend * 0.85),
        (length * 0.28, width * 0.88 + bend * 0.35),
        (0.0, 0.0),
        steps=steps,
    )
    return upper + lower[1:-1]


# ---------------------------------------------------------------------------
# Pure-Python RGB Canvas rasterizer
# ---------------------------------------------------------------------------

class Canvas:
    """RGB bytearray canvas operating in logical coordinates (scaled by SS)."""

    def __init__(self, logical_w: int, logical_h: int, scale: int = 1) -> None:
        self.logical_w = logical_w
        self.logical_h = logical_h
        self.scale = scale
        self.w = logical_w * scale
        self.h = logical_h * scale
        self.stride = self.w * 3
        self.buf = bytearray(self.stride * self.h)

    def clear(self, color: Color) -> None:
        row = bytes(color) * self.w
        stride = self.stride
        buf = self.buf
        for y in range(self.h):
            off = y * stride
            buf[off : off + stride] = row

    def _fill_span(
        self, y: int, x0: int, x1: int, color: Color, alpha: float = 1.0
    ) -> None:
        if y < 0 or y >= self.h:
            return
        if x0 < 0:
            x0 = 0
        if x1 > self.w:
            x1 = self.w
        span = x1 - x0
        if span <= 0:
            return
        buf = self.buf
        start = y * self.stride + x0 * 3
        end = start + span * 3
        if alpha >= 0.999:
            buf[start:end] = bytes(color) * span
            return
        if alpha <= 0.001:
            return
        inv = 1.0 - alpha
        cr = color[0] * alpha
        cg = color[1] * alpha
        cb = color[2] * alpha
        i = start
        while i < end:
            buf[i] = int(buf[i] * inv + cr + 0.5)
            buf[i + 1] = int(buf[i + 1] * inv + cg + 0.5)
            buf[i + 2] = int(buf[i + 2] * inv + cb + 0.5)
            i += 3

    def fill_rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        s = self.scale
        ix0 = max(0, int(round(min(x0, x1) * s)))
        ix1 = min(self.w, int(round(max(x0, x1) * s)))
        iy0 = max(0, int(round(min(y0, y1) * s)))
        iy1 = min(self.h, int(round(max(y0, y1) * s)))
        if ix1 <= ix0 or iy1 <= iy0:
            return
        if alpha >= 0.999:
            row = bytes(color) * (ix1 - ix0)
            span_bytes = (ix1 - ix0) * 3
            stride = self.stride
            buf = self.buf
            for y in range(iy0, iy1):
                off = y * stride + ix0 * 3
                buf[off : off + span_bytes] = row
        else:
            for y in range(iy0, iy1):
                self._fill_span(y, ix0, ix1, color, alpha)

    def fill_vertical_gradient(
        self,
        y0: float,
        y1: float,
        c_top: Color,
        c_bot: Color,
    ) -> None:
        s = self.scale
        iy0 = max(0, int(round(y0 * s)))
        iy1 = min(self.h, int(round(y1 * s)))
        span_y = max(1, iy1 - iy0 - 1)
        stride = self.stride
        buf = self.buf
        w = self.w
        for y in range(iy0, iy1):
            t = (y - iy0) / span_y
            col = lerp_color(c_top, c_bot, t)
            off = y * stride
            buf[off : off + stride] = bytes(col) * w

    def fill_circle(
        self, cx: float, cy: float, r: float, color: Color, alpha: float = 1.0
    ) -> None:
        self.fill_ellipse(cx, cy, r, r, color, alpha=alpha, angle=0.0)

    def fill_ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        color: Color,
        alpha: float = 1.0,
        angle: float = 0.0,
    ) -> None:
        if rx <= 0.0 or ry <= 0.0:
            return
        s = self.scale
        scx = cx * s
        scy = cy * s
        srx = rx * s
        sry = ry * s

        if abs(angle) < 1e-6:
            y0 = max(0, int(math.floor(scy - sry)))
            y1 = min(self.h - 1, int(math.ceil(scy + sry)))
            inv_ry2 = 1.0 / (sry * sry)
            for y in range(y0, y1 + 1):
                dy = (y + 0.5) - scy
                t = 1.0 - dy * dy * inv_ry2
                if t <= 0.0:
                    continue
                hw = srx * math.sqrt(t)
                ix0 = int(round(scx - hw))
                ix1 = int(round(scx + hw))
                self._fill_span(y, ix0, ix1, color, alpha)
            return

        # Rotated ellipse solved analytically per scanline
        ca = math.cos(angle)
        sa = math.sin(angle)
        irx2 = 1.0 / (srx * srx)
        iry2 = 1.0 / (sry * sry)
        a_coef = ca * ca * irx2 + sa * sa * iry2
        b_coef = 2.0 * ca * sa * (irx2 - iry2)
        c_coef = sa * sa * irx2 + ca * ca * iry2
        extent_y = math.sqrt((srx * sa) ** 2 + (sry * ca) ** 2)
        y0 = max(0, int(math.floor(scy - extent_y - 1.0)))
        y1 = min(self.h - 1, int(math.ceil(scy + extent_y + 1.0)))
        inv_2a = 1.0 / (2.0 * a_coef)
        b2_4ac = b_coef * b_coef - 4.0 * a_coef * c_coef
        for y in range(y0, y1 + 1):
            dy = (y + 0.5) - scy
            disc = b2_4ac * dy * dy + 4.0 * a_coef
            if disc <= 0.0:
                continue
            sd = math.sqrt(disc)
            mid = -b_coef * dy * inv_2a
            half = sd * inv_2a
            ix0 = int(round(scx + mid - half))
            ix1 = int(round(scx + mid + half))
            self._fill_span(y, ix0, ix1, color, alpha)

    def fill_round_rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        r: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        r = max(0.0, min(r, (x1 - x0) * 0.5, (y1 - y0) * 0.5))
        if r <= 0.01:
            self.fill_rect(x0, y0, x1, y1, color, alpha)
            return
        self.fill_rect(x0 + r, y0, x1 - r, y1, color, alpha)
        self.fill_rect(x0, y0 + r, x0 + r, y1 - r, color, alpha)
        self.fill_rect(x1 - r, y0 + r, x1, y1 - r, color, alpha)
        self.fill_circle(x0 + r, y0 + r, r, color, alpha)
        self.fill_circle(x1 - r, y0 + r, r, color, alpha)
        self.fill_circle(x0 + r, y1 - r, r, color, alpha)
        self.fill_circle(x1 - r, y1 - r, r, color, alpha)

    def fill_polygon(
        self, points: Sequence[Point], color: Color, alpha: float = 1.0
    ) -> None:
        n = len(points)
        if n < 3:
            return
        s = self.scale
        scaled = [(p[0] * s, p[1] * s) for p in points]
        ys = [p[1] for p in scaled]
        min_y = max(0, int(math.floor(min(ys))))
        max_y = min(self.h - 1, int(math.ceil(max(ys))))
        if max_y < min_y:
            return

        # Build non-horizontal edge list: (y0, y1, x_at_y0, inv_slope)
        edges: List[Tuple[float, float, float, float]] = []
        for i in range(n):
            x0, y0 = scaled[i]
            x1, y1 = scaled[(i + 1) % n]
            if abs(y1 - y0) < 1e-7:
                continue
            if y0 < y1:
                edges.append((y0, y1, x0, (x1 - x0) / (y1 - y0)))
            else:
                edges.append((y1, y0, x1, (x0 - x1) / (y0 - y1)))

        for y in range(min_y, max_y + 1):
            sy = y + 0.5
            xs: List[float] = []
            for ey0, ey1, ex0, inv_m in edges:
                if ey0 <= sy < ey1:
                    xs.append(ex0 + (sy - ey0) * inv_m)
            if len(xs) < 2:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                ix0 = int(round(xs[k]))
                ix1 = int(round(xs[k + 1]))
                if ix1 > ix0:
                    self._fill_span(y, ix0, ix1, color, alpha)

    def draw_line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        width: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        r = width * 0.5
        if r <= 0.0:
            return
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-5:
            self.fill_circle(x0, y0, r, color, alpha)
            return
        nx = -dy / length * r
        ny = dx / length * r
        quad = [
            (x0 + nx, y0 + ny),
            (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny),
            (x0 - nx, y0 - ny),
        ]
        self.fill_polygon(quad, color, alpha)
        self.fill_circle(x0, y0, r, color, alpha)
        self.fill_circle(x1, y1, r, color, alpha)

    def draw_polyline(
        self,
        points: Sequence[Point],
        width: float,
        color: Color,
        alpha: float = 1.0,
        closed: bool = False,
    ) -> None:
        n = len(points)
        if n == 0:
            return
        if n == 1:
            self.fill_circle(points[0][0], points[0][1], width * 0.5, color, alpha)
            return
        count = n if closed else n - 1
        r = width * 0.5
        for i in range(count):
            p0 = points[i]
            p1 = points[(i + 1) % n]
            dx = p1[0] - p0[0]
            dy = p1[1] - p0[1]
            length = math.hypot(dx, dy)
            if length < 1e-5:
                continue
            nx = -dy / length * r
            ny = dx / length * r
            self.fill_polygon(
                [
                    (p0[0] + nx, p0[1] + ny),
                    (p1[0] + nx, p1[1] + ny),
                    (p1[0] - nx, p1[1] - ny),
                    (p0[0] - nx, p0[1] - ny),
                ],
                color,
                alpha,
            )
            self.fill_circle(p0[0], p0[1], r, color, alpha)
        if not closed:
            self.fill_circle(points[-1][0], points[-1][1], r, color, alpha)

    def stroke_polygon(
        self,
        points: Sequence[Point],
        width: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        self.draw_polyline(points, width, color, alpha=alpha, closed=True)

    def stroke_ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        width: float,
        color: Color,
        alpha: float = 1.0,
        angle: float = 0.0,
        steps: int = 56,
    ) -> None:
        pts = ellipse_points(cx, cy, rx, ry, angle=angle, steps=steps)
        self.draw_polyline(pts, width, color, alpha=alpha, closed=True)

    def draw_bezier(
        self,
        p0: Point,
        p1: Point,
        p2: Point,
        p3: Point,
        width: float,
        color: Color,
        alpha: float = 1.0,
        steps: int = 24,
    ) -> None:
        pts = sample_bezier(p0, p1, p2, p3, steps=steps)
        self.draw_polyline(pts, width, color, alpha=alpha, closed=False)

    def draw_outlined_polygon(
        self,
        points: Sequence[Point],
        fill: Color,
        outline: Color = INK,
        stroke_w: float = 6.0,
    ) -> None:
        self.fill_polygon(points, fill)
        if stroke_w > 0.0:
            self.stroke_polygon(points, stroke_w, outline)

    def draw_outlined_ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        fill: Color,
        outline: Color = INK,
        stroke_w: float = 6.0,
        angle: float = 0.0,
    ) -> None:
        self.fill_ellipse(cx, cy, rx, ry, fill, angle=angle)
        if stroke_w > 0.0:
            self.stroke_ellipse(cx, cy, rx, ry, stroke_w, outline, angle=angle)

    def downsample_2x(self) -> bytearray:
        """Box-filter 2x2 downsample to logical RGB bytearray."""
        if self.scale != 2:
            raise ValueError("downsample_2x expects scale == 2")
        out_w = self.logical_w
        out_h = self.logical_h
        src = self.buf
        stride = self.stride
        out = bytearray(out_w * out_h * 3)
        dst_idx = 0
        for y in range(out_h):
            row0 = y * 2 * stride
            row1 = row0 + stride
            i0 = row0
            i1 = row1
            for _ in range(out_w):
                out[dst_idx] = (
                    src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3] + 2
                ) >> 2
                out[dst_idx + 1] = (
                    src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4] + 2
                ) >> 2
                out[dst_idx + 2] = (
                    src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5] + 2
                ) >> 2
                dst_idx += 3
                i0 += 6
                i1 += 6
        return out


# ---------------------------------------------------------------------------
# Pure-Python PNG encoder
# ---------------------------------------------------------------------------

def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def encode_png_rgb(rgb: bytes | bytearray, width: int, height: int) -> bytes:
    """Encode packed RGB24 scanlines into a valid PNG byte stream."""
    expected = width * height * 3
    if len(rgb) != expected:
        raise ValueError(f"Expected {expected} RGB bytes, got {len(rgb)}")

    stride = width * 3
    raw = bytearray((stride + 1) * height)
    dst = 0
    for y in range(height):
        raw[dst] = 0  # Filter type 0 (None)
        src_off = y * stride
        raw[dst + 1 : dst + 1 + stride] = rgb[src_off : src_off + stride]
        dst += stride + 1

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def resolve_output_path() -> str:
    """Choose writable output path per competition contract."""
    candidates: List[str] = [DEFAULT_OUTPUT_PATH]
    env_dir = os.environ.get(ENV_OUTPUT_DIR, "").strip()
    if env_dir:
        candidates.append(os.path.join(env_dir, OUTPUT_FILENAME))
    candidates.append(os.path.abspath(OUTPUT_FILENAME))

    for path in candidates:
        parent = os.path.dirname(path) or "."
        try:
            os.makedirs(parent, exist_ok=True)
            if os.access(parent, os.W_OK):
                return path
        except OSError:
            continue
    return os.path.abspath(OUTPUT_FILENAME)


# ---------------------------------------------------------------------------
# Scene drawing helpers (logical 1024 x 1024 coordinates)
# ---------------------------------------------------------------------------

def draw_background(c: Canvas) -> None:
    """Deep teal wall (~61%), crisp baseboard, warm sunlit cream floor."""
    # Smooth vertical teal gradient with zero harsh ellipse banding
    c.fill_vertical_gradient(0, 586, WALL_TEAL_TOP, WALL_TEAL_LOW)

    # Smooth diagonal sunlight wash across the wall (fast single polygon)
    wash_poly = [(-40.0, 0.0), (540.0, 0.0), (930.0, 582.0), (140.0, 582.0)]
    c.fill_polygon(wash_poly, WALL_LIGHT_WASH, alpha=0.085)
    soft_ray = [(160.0, 0.0), (430.0, 0.0), (760.0, 582.0), (340.0, 582.0)]
    c.fill_polygon(soft_ray, WALL_LIGHT_WASH, alpha=0.045)

    # Baseboard molding separating wall and floor
    c.fill_rect(0, 582, 1024, 597, BASEBOARD_LIGHT)
    c.fill_rect(0, 597, 1024, 624, BASEBOARD_MAIN)
    c.fill_rect(0, 624, 1024, 634, BASEBOARD_SHADE)
    c.draw_line(0, 582, 1024, 582, 4.5, INK)
    c.draw_line(0, 598, 1024, 598, 2.5, BASEBOARD_SHADE)
    c.draw_line(0, 634, 1024, 634, 5.0, INK)

    # Warm cream floor
    c.fill_vertical_gradient(634, 1024, FLOOR_CREAM, FLOOR_CREAM_ALT)

    # Soft sunlit floor patch aligned with the wall daylight wash
    sun_poly = [(120, 634), (580, 634), (960, 1024), (210, 1024)]
    c.fill_polygon(sun_poly, FLOOR_CREAM_WARM, alpha=0.38)

    # Crisp baseboard contact shadow strip along top edge of floor
    c.fill_rect(0, 634, 1024, 646, SHADOW_FLOOR, alpha=0.42)

    # Clean perspective floorboard seams
    vanish_x, vanish_y = 512.0, -45.0
    for bottom_x in (-110, 150, 405, 660, 915, 1170):
        t = (634.0 - vanish_y) / (1024.0 - vanish_y)
        top_x = vanish_x + (bottom_x - vanish_x) * t
        c.draw_line(top_x, 635, bottom_x, 1024, 2.8, FLOOR_SEAM, alpha=0.50)

    # Subtle horizontal plank joints for grounded scale
    joints = [
        (0, 744, 215, 744),
        (560, 774, 815, 774),
        (175, 892, 468, 892),
        (695, 922, 995, 922),
    ]
    for x0, y0, x1, y1 in joints:
        c.draw_line(x0, y0, x1, y1, 2.5, FLOOR_GRAIN, alpha=0.68)


def draw_shadows(c: Canvas) -> None:
    """Grounded soft shadows under pot, spilled soil, shards, and cat."""
    c.fill_ellipse(196, 720, 134, 34, SHADOW_FLOOR, alpha=0.62, angle=0.05)
    c.fill_ellipse(412, 770, 186, 56, SHADOW_FLOOR, alpha=0.52, angle=0.04)
    c.fill_ellipse(252, 796, 30, 9, SHADOW_FLOOR, alpha=0.46, angle=-0.12)
    c.fill_ellipse(736, 822, 166, 46, SHADOW_FLOOR, alpha=0.72)
    c.fill_ellipse(646, 842, 92, 26, SHADOW_FLOOR, alpha=0.62)
    c.fill_ellipse(866, 804, 64, 20, SHADOW_FLOOR, alpha=0.52, angle=-0.18)


def draw_pot(c: Canvas) -> None:
    """Overturned terracotta flowerpot lying on its side with seamless rim."""
    # Main tapered cylinder body flaring smoothly toward the mouth on the right
    body = sample_bezier((76, 594), (56, 628), (56, 672), (82, 704), steps=16)
    body += sample_bezier((82, 704), (138, 720), (194, 730), (242, 738), steps=10)
    body += [(268, 534)]
    body += sample_bezier((268, 534), (206, 554), (138, 574), (76, 594), steps=10)
    c.draw_outlined_polygon(body, POT_MAIN, INK, 6.5)

    # Shaded lower belly band following cylinder taper
    belly = [
        (74, 666),
        (246, 702),
        (242, 738),
        (82, 704),
    ]
    c.fill_polygon(belly, POT_DARK, alpha=0.88)

    # Warm sunlit upper highlight band
    top_band = [
        (82, 596),
        (262, 548),
        (256, 586),
        (72, 626),
    ]
    c.fill_polygon(top_band, POT_LIGHT, alpha=0.92)
    c.draw_line(106, 608, 240, 572, 9.0, POT_HIGHLIGHT, alpha=0.72)

    # Soft inner cylinder groove shadow behind the rolled collar lip
    c.draw_line(240, 548, 222, 734, 8.0, POT_DARK, alpha=0.55)
    c.stroke_polygon(body, 6.5, INK)

    # Rolled collar rim wrapping seamlessly around the mouth
    rim_cx, rim_cy = 278.0, 636.0
    rim_rx, rim_ry = 58.0, 110.0
    rim_angle = 0.12

    collar_back = sample_bezier((244, 536), (258, 528), (274, 526), (290, 528), steps=8)
    collar_back += sample_bezier((290, 528), (282, 636), (276, 690), (268, 742), steps=12)
    collar_back += sample_bezier((268, 742), (252, 746), (236, 744), (226, 738), steps=8)
    collar_back += sample_bezier((226, 738), (232, 636), (238, 582), (244, 536), steps=12)
    c.draw_outlined_polygon(collar_back, POT_RIM_MAIN, INK, 6.5)

    # Collar top highlight & bottom shade
    c.fill_polygon([(244, 536), (286, 532), (282, 574), (240, 576)], POT_LIGHT, alpha=0.9)
    c.fill_polygon([(228, 692), (272, 696), (266, 740), (226, 736)], POT_RIM_SHADE, alpha=0.95)
    c.stroke_polygon(collar_back, 6.5, INK)

    # Front rim face ellipse
    c.draw_outlined_ellipse(
        rim_cx, rim_cy, rim_rx, rim_ry, POT_RIM_MAIN, INK, 6.5, rim_angle
    )
    # Bright specular highlight along upper rim lip
    c.fill_ellipse(
        rim_cx - 4,
        rim_cy - 68,
        28,
        18,
        POT_HIGHLIGHT,
        alpha=0.62,
        angle=rim_angle - 0.15,
    )

    # Dark hollow mouth interior facing right-and-forward
    c.draw_outlined_ellipse(
        rim_cx + 5, rim_cy + 1, 41.0, 90.0, POT_INTERIOR, INK, 5.5, rim_angle
    )
    c.fill_ellipse(
        rim_cx - 3, rim_cy - 4, 29.0, 78.0, POT_INTERIOR_DEEP, angle=rim_angle
    )

    # Subtle soil lining along lower lip of the hollow interior
    c.fill_ellipse(rim_cx + 12, rim_cy + 58, 28, 24, SOIL_DEEP, angle=rim_angle)

    # Two crisp broken terracotta shards lying cleanly on the cream floor
    shard1 = [(228, 782), (262, 766), (282, 784), (254, 798), (226, 794)]
    c.draw_outlined_polygon(shard1, POT_MAIN, INK, 4.5)
    c.fill_polygon([(236, 782), (260, 771), (268, 779), (242, 788)], POT_LIGHT)
    c.stroke_polygon(shard1, 4.5, INK)

    shard2 = [(186, 770), (208, 764), (216, 778), (192, 782)]
    c.draw_outlined_polygon(shard2, POT_RIM_SHADE, INK, 4.0)
    c.fill_polygon([(190, 770), (206, 766), (209, 773), (193, 775)], POT_MAIN)
    c.stroke_polygon(shard2, 4.0, INK)


def _irregular_clump(
    rng: random.Random, cx: float, cy: float, r: float, squash: float = 0.72
) -> List[Point]:
    """Generate a jagged multi-point soil crumb polygon."""
    pts: List[Point] = []
    sides = rng.randint(6, 8)
    base_ang = rng.uniform(0.0, math.pi * 2.0)
    for i in range(sides):
        ang = base_ang + (2.0 * math.pi * i) / sides + rng.uniform(-0.18, 0.18)
        rad = r * rng.uniform(0.76, 1.18)
        pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad * squash))
    return pts


def draw_soil(c: Canvas) -> None:
    """Messy, jagged spilled soil mound fanning out from the pot toward the cat."""
    rng = random.Random(77)

    # Multi-lobed, crumbly organic spill contour (no smooth oval!)
    spill_pts: List[Point] = [
        (256, 670),
        (278, 646),
        (308, 650),
        (334, 636),
        (366, 652),
        (398, 648),
        (424, 668),
        (456, 676),
        (478, 698),
        (514, 706),
        (534, 728),
        (560, 738),
        (552, 756),
        (568, 772),
        (540, 786),
        (516, 792),
        (492, 804),
        (458, 798),
        (430, 812),
        (398, 802),
        (368, 812),
        (338, 796),
        (304, 792),
        (282, 772),
        (264, 754),
        (254, 722),
    ]
    c.draw_outlined_polygon(spill_pts, SOIL_MAIN, INK, 5.5)

    # Secondary lower shadow tier across the front fanned edge
    front_shadow = [
        (268, 740),
        (312, 762),
        (344, 756),
        (386, 774),
        (426, 766),
        (474, 778),
        (522, 766),
        (554, 772),
        (536, 788),
        (492, 802),
        (430, 810),
        (368, 810),
        (304, 790),
    ]
    c.fill_polygon(front_shadow, SOIL_DEEP, alpha=0.88)

    # Peaked lighter crumbly soil mounds spilling right out of the pot opening
    mound_a = [
        (266, 678), (298, 654), (336, 646), (376, 668), (398, 696),
        (366, 718), (318, 722), (274, 708),
    ]
    c.fill_polygon(mound_a, SOIL_LIGHT, alpha=0.82)

    mound_b = [
        (378, 700), (420, 686), (464, 706), (484, 734),
        (444, 748), (396, 742),
    ]
    c.fill_polygon(mound_b, SOIL_LIGHT, alpha=0.68)

    # Re-stroke outer jagged silhouette cleanly
    c.stroke_polygon(spill_pts, 5.5, INK)

    # Dark internal crease strokes suggesting tumbled clumps inside the heap
    creases = [
        [(306, 712), (344, 732), (382, 726)],
        [(378, 750), (416, 766), (456, 758)],
        [(286, 684), (324, 678), (354, 694)],
    ]
    for cr in creases:
        c.draw_polyline(cr, 4.0, SOIL_DEEP, alpha=0.85)

    # Fine soil pebble specks across the mound
    for _ in range(52):
        sx = rng.uniform(272, 535)
        sy = rng.uniform(664, 794)
        sr = rng.uniform(2.0, 5.0)
        col = SOIL_SPECK if rng.random() > 0.42 else SOIL_DEEP
        c.fill_polygon(_irregular_clump(rng, sx, sy, sr, 0.78), col, alpha=0.90)

    # Irregular chunky scattered soil clumps fanning toward the cat
    clump_specs = [
        (578, 736, 13.5),
        (596, 766, 11.0),
        (556, 804, 15.0),
        (522, 822, 10.5),
        (482, 828, 12.0),
        (414, 832, 11.5),
        (352, 824, 10.0),
        (308, 814, 13.0),
        (572, 698, 8.5),
        (548, 712, 9.0),
        (506, 696, 8.0),
        (594, 794, 7.5),
    ]
    for cx, cy, rad in clump_specs:
        poly = _irregular_clump(rng, cx, cy, rad, squash=0.72)
        c.draw_outlined_polygon(poly, SOIL_MAIN, INK, 3.8)
        c.fill_ellipse(cx - rad * 0.2, cy - rad * 0.16, rad * 0.36, rad * 0.24, SOIL_LIGHT)

    # Tiny loose dirt crumbs fanned near the cat's muddy front paws
    for fx, fy, fr in [(606, 820, 4.2), (618, 846, 3.6), (764, 832, 4.0), (778, 818, 3.2)]:
        c.fill_polygon(_irregular_clump(rng, fx, fy, fr, 0.76), SOIL_MAIN)


def _draw_styled_leaf(
    c: Canvas,
    base_x: float,
    base_y: float,
    length: float,
    width: float,
    angle: float,
    bend: float = 0.0,
    stroke_w: float = 5.0,
    flip_highlight: bool = False,
) -> None:
    """Draw a bold outlined cartoon leaf with highlight lobe and center vein."""
    local = make_leaf_polygon(length, width, bend=bend, steps=16)
    world = transform_points(local, tx=base_x, ty=base_y, angle=angle)
    c.draw_outlined_polygon(world, LEAF_MAIN, INK, stroke_w)

    hl_side = -1.0 if not flip_highlight else 1.0
    hl_local = sample_bezier(
        (length * 0.10, hl_side * 1.0),
        (length * 0.32, hl_side * width * 0.65 + bend * 0.35),
        (length * 0.68, hl_side * width * 0.50 + bend * 0.80),
        (length * 0.90, bend),
        steps=12,
    )
    hl_local += sample_bezier(
        (length * 0.90, bend),
        (length * 0.60, bend * 0.65),
        (length * 0.32, bend * 0.25),
        (length * 0.10, 0.0),
        steps=10,
    )
    c.fill_polygon(transform_points(hl_local, base_x, base_y, angle), LEAF_LIGHT, alpha=0.82)
    c.stroke_polygon(world, stroke_w, INK)

    vein = sample_bezier(
        (length * 0.06, 0.0),
        (length * 0.38, bend * 0.26),
        (length * 0.72, bend * 0.76),
        (length * 0.91, bend),
        steps=12,
    )
    c.draw_polyline(transform_points(vein, base_x, base_y, angle), 3.0, LEAF_VEIN)


def draw_plant(c: Canvas) -> None:
    """Lush uprooted green plant stems and leaves sprawling from inside the pot."""
    # Curved stems emerging cleanly from inside the dark pot interior
    stems = [
        ((272, 610), (316, 540), (358, 514), (402, 534)),
        ((278, 626), (344, 588), (408, 578), (466, 612)),
        ((280, 646), (348, 628), (420, 640), (476, 672)),
    ]
    for p0, p1, p2, p3 in stems:
        c.draw_bezier(p0, p1, p2, p3, 9.5, INK)
        c.draw_bezier(p0, p1, p2, p3, 5.2, STEM_GREEN)

    # Upper arching leaves
    _draw_styled_leaf(c, 332, 548, 128, 38, -0.92, bend=16, stroke_w=5.0)
    _draw_styled_leaf(c, 366, 528, 134, 38, -0.18, bend=-18, stroke_w=5.0, flip_highlight=True)
    _draw_styled_leaf(c, 316, 594, 118, 34, -1.24, bend=12, stroke_w=5.0)

    # Mid sprawled leaves extending rightward over the spilled mound
    _draw_styled_leaf(c, 404, 594, 140, 40, 0.22, bend=16, stroke_w=5.0)
    _draw_styled_leaf(c, 434, 650, 122, 34, 0.56, bend=-14, stroke_w=5.0, flip_highlight=True)


def _draw_paw_print(
    c: Canvas, cx: float, cy: float, angle: float, scale: float = 1.0, alpha: float = 0.94
) -> None:
    """Single unmistakable feline paw print (main pad + 4 oval toe beans)."""
    # Subtle soft soil smudge halo
    pad_world = transform_points(
        ellipse_points(0, 4 * scale, 15 * scale, 11.5 * scale, steps=20),
        tx=cx,
        ty=cy,
        angle=angle,
    )
    c.fill_polygon(pad_world, PAW_PRINT_EDGE, alpha=alpha * 0.42)

    # Heart/bean-shaped main pad (3 overlapping lobes for crisp cat-paw read)
    c.fill_ellipse(cx, cy + 2.0 * scale, 11.8 * scale, 8.8 * scale, PAW_PRINT_DARK, alpha, angle)
    l1 = rotate_point(cx - 5.8 * scale, cy - 2.0 * scale, cx, cy, angle)
    l2 = rotate_point(cx + 5.8 * scale, cy - 2.0 * scale, cx, cy, angle)
    c.fill_circle(l1[0], l1[1], 5.6 * scale, PAW_PRINT_DARK, alpha)
    c.fill_circle(l2[0], l2[1], 5.6 * scale, PAW_PRINT_DARK, alpha)

    # 4 plump toe beans ahead of the main pad (along local -Y)
    toes = [
        (-12.2 * scale, -11.0 * scale, 4.8 * scale, 6.2 * scale, -0.38),
        (-4.2 * scale, -16.4 * scale, 4.9 * scale, 6.6 * scale, -0.10),
        (4.6 * scale, -16.2 * scale, 4.9 * scale, 6.6 * scale, 0.12),
        (12.2 * scale, -10.6 * scale, 4.7 * scale, 6.1 * scale, 0.38),
    ]
    for lx, ly, rx, ry, lang in toes:
        wx, wy = rotate_point(cx + lx, cy + ly, cx, cy, angle)
        c.fill_ellipse(wx, wy, rx, ry, PAW_PRINT_DARK, alpha=alpha, angle=angle + lang)


def draw_paw_trail(c: Canvas) -> None:
    """Clear curving trail of 5 muddy paw prints from spilled dirt to cat."""
    prints = [
        (442, 858, 1.32, 0.94, 0.92),
        (492, 898, 1.24, 0.98, 0.95),
        (542, 868, 1.18, 1.00, 0.96),
        (594, 902, 1.12, 1.02, 0.96),
        (648, 868, 1.06, 0.98, 0.93),
    ]
    for px, py, ang, sc, al in prints:
        _draw_paw_print(c, px, py, ang, scale=sc, alpha=al)


def draw_cat_tail(c: Canvas) -> None:
    """Seamless striped orange tabby tail curling up jauntily with cream tip."""
    spine = sample_bezier(
        (812, 768),
        (932, 772),
        (962, 636),
        (902, 548),
        steps=32,
    )
    n = len(spine)
    upper: List[Point] = []
    lower: List[Point] = []
    for i, (x, y) in enumerate(spine):
        t = i / (n - 1)
        nx_p, ny_p = spine[min(n - 1, i + 1)]
        px_p, py_p = spine[max(0, i - 1)]
        dx = nx_p - px_p
        dy = ny_p - py_p
        length = max(1e-5, math.hypot(dx, dy))
        nx = -dy / length
        ny = dx / length
        half_w = lerp(25.0, 18.0, t)
        upper.append((x + nx * half_w, y + ny * half_w))
        lower.append((x - nx * half_w, y - ny * half_w))

    # Build a single closed tail polygon including a smooth semicircular tip cap
    tip_x, tip_y = spine[-1]
    px_p, py_p = spine[-2]
    t_ang = math.atan2(tip_y - py_p, tip_x - px_p)
    tip_r = 18.0
    tip_cap: List[Point] = []
    for k in range(1, 12):
        a = t_ang + math.pi * 0.5 - (math.pi * k) / 12.0
        tip_cap.append((tip_x + math.cos(a) * tip_r, tip_y + math.sin(a) * tip_r))

    tail_poly = upper + tip_cap + list(reversed(lower))
    c.draw_outlined_polygon(tail_poly, CAT_ORANGE, INK, 6.5)

    # Tabby stripes wrapped cleanly inside tail band
    for idx in (5, 10, 15, 20, 25):
        x, y = spine[idx]
        nx_p, ny_p = spine[min(n - 1, idx + 1)]
        px_p, py_p = spine[max(0, idx - 1)]
        dx = nx_p - px_p
        dy = ny_p - py_p
        length = max(1e-5, math.hypot(dx, dy))
        nx = -dy / length
        ny = dx / length
        hw = lerp(21.5, 15.0, idx / (n - 1))
        c.draw_line(x - nx * hw, y - ny * hw, x + nx * hw, y + ny * hw, 10.5, CAT_STRIPE)

    # Soft cream tail tip seamlessly inside the cap (no inner outline ring!)
    c.fill_circle(tip_x, tip_y, 13.5, CAT_CREAM)
    c.fill_ellipse(
        spine[-3][0], spine[-3][1], 16.0, 13.0, CAT_CREAM, angle=t_ang
    )
    # Re-stroke outer tail silhouette crisply on top
    c.stroke_polygon(tail_poly, 6.5, INK)


def draw_cat_body(c: Canvas) -> None:
    """Proud plump upright cat torso with puffed chest and curved tabby stripes."""
    # Main cozy pear-shaped sitting silhouette merging haunch seamlessly into torso
    body = sample_bezier((646, 434), (602, 506), (586, 616), (618, 742), steps=20)
    body += sample_bezier((618, 742), (636, 808), (708, 828), (788, 818), steps=18)
    body += sample_bezier((788, 818), (874, 806), (900, 718), (868, 610), steps=20)
    body += sample_bezier((868, 610), (842, 524), (808, 456), (776, 418), steps=16)
    c.draw_outlined_polygon(body, CAT_ORANGE, INK, 6.5)

    # Warm shadow crescent along lower-right haunch
    haunch_shade = sample_bezier((828, 560), (868, 646), (864, 756), (792, 810), steps=16)
    haunch_shade += sample_bezier((792, 810), (832, 748), (824, 646), (794, 578), steps=14)
    c.fill_polygon(haunch_shade, CAT_ORANGE_SHADE, alpha=0.42)

    # Bold curved tabby stripes along right back/flank
    curved_stripes = [
        ((806, 496), (774, 506), (746, 514), 14.5),
        ((832, 558), (792, 568), (754, 578), 15.5),
        ((854, 628), (808, 638), (766, 650), 16.5),
        ((862, 702), (816, 712), (774, 722), 16.0),
        ((618, 536), (638, 540), (656, 546), 11.5),
        ((606, 594), (628, 598), (652, 606), 12.0),
    ]
    for p0, p1, p2, w in curved_stripes:
        c.draw_polyline(sample_quad(p0, p1, p2, steps=12), w, CAT_STRIPE, alpha=0.92)

    # Fluffy scalloped cream chest ruff overlapping shoulders naturally
    bib = sample_bezier((648, 434), (608, 486), (606, 556), (636, 606), steps=16)
    bib += [
        (652, 626),
        (666, 616),
        (684, 638),
        (704, 616),
        (722, 628),
    ]
    bib += sample_bezier((722, 628), (752, 576), (760, 496), (732, 436), steps=16)
    c.draw_outlined_polygon(bib, CAT_CREAM, INK, 5.5)

    # Soft shadow beneath chin onto cream chest bib
    c.fill_ellipse(696, 456, 52, 24, CAT_CREAM_SHADE, alpha=0.72, angle=-0.12)

    # Clear dark soil smudges on the proud puffed cream chest (evidence!)
    c.fill_ellipse(656, 548, 22, 12, SOIL_SMUDGE, alpha=0.84, angle=0.32)
    c.fill_ellipse(682, 568, 14, 8, SOIL_SMUDGE, alpha=0.72, angle=-0.22)
    c.fill_ellipse(640, 568, 9, 6, SOIL_LIGHT, alpha=0.70, angle=0.14)
    c.fill_circle(668, 528, 4.5, SOIL_SMUDGE, alpha=0.74)

    # Re-stroke outer body silhouette crisply
    c.stroke_polygon(body, 6.5, INK)


def draw_cat_paws(c: Canvas) -> None:
    """Softly tapered front legs melting from chest into soil-caked statue paws."""
    # Left front leg (viewer left) with gentle curved shoulder-to-wrist taper
    left_leg = sample_bezier((632, 604), (622, 658), (626, 738), (632, 804), steps=16)
    left_leg += [(682, 808)]
    left_leg += sample_bezier((682, 808), (684, 742), (686, 672), (684, 616), steps=16)
    c.fill_polygon(left_leg, CAT_ORANGE)
    c.draw_polyline(left_leg[:17], 6.0, INK)
    c.draw_polyline(left_leg[17:], 5.5, INK)

    # Right front leg (viewer right)
    right_leg = sample_bezier((684, 616), (684, 672), (684, 742), (686, 808), steps=16)
    right_leg += [(736, 804)]
    right_leg += sample_bezier((736, 804), (744, 738), (748, 658), (736, 604), steps=16)
    c.fill_polygon(right_leg, CAT_ORANGE)
    c.draw_polyline(right_leg[17:], 6.0, INK)

    # Subtle rounded chest-tuft overlap so top of legs feels soft, NOT boxy!
    c.fill_ellipse(654, 602, 26, 20, CAT_CREAM)
    c.fill_ellipse(684, 610, 26, 22, CAT_CREAM)
    c.fill_ellipse(716, 602, 26, 20, CAT_CREAM)
    tuft_edge = sample_bezier((632, 606), (650, 628), (664, 618), (684, 636), steps=12)
    tuft_edge += sample_bezier((684, 636), (706, 616), (722, 628), (740, 606), steps=12)
    c.draw_polyline(tuft_edge, 5.2, INK)

    # Subtle tabby wrist bands
    c.draw_line(630, 694, 668, 698, 9.5, CAT_STRIPE, alpha=0.88)
    c.draw_line(698, 698, 736, 694, 9.5, CAT_STRIPE, alpha=0.88)

    # Plump, neat side-by-side statue paws
    c.draw_outlined_ellipse(649, 815, 36, 23, CAT_CREAM, INK, 6.0)
    c.draw_outlined_ellipse(712, 815, 36, 23, CAT_CREAM, INK, 6.0)

    # Heavy dark soil socks/smudges coating front paws (unmistakable guilt!)
    c.fill_ellipse(646, 816, 31, 18, SOIL_SMUDGE, alpha=0.93, angle=-0.06)
    c.fill_ellipse(648, 796, 24, 14, SOIL_SMUDGE, alpha=0.78, angle=0.10)
    c.fill_ellipse(642, 774, 12, 9, SOIL_SMUDGE, alpha=0.62, angle=-0.2)
    c.fill_ellipse(712, 816, 29, 17, SOIL_SMUDGE, alpha=0.86, angle=0.05)
    c.fill_ellipse(706, 798, 19, 11, SOIL_SMUDGE, alpha=0.66, angle=-0.12)

    # Tiny soil flecks scattered up both ankles
    for sx, sy, sr in [(634, 756, 5.0), (656, 766, 4.6), (696, 770, 4.8), (724, 760, 4.2)]:
        c.fill_circle(sx, sy, sr, SOIL_SMUDGE, alpha=0.80)

    # Crisp re-stroke on paws and plump toe dividers
    c.stroke_ellipse(649, 815, 36, 23, 6.0, INK)
    c.stroke_ellipse(712, 815, 36, 23, 6.0, INK)
    c.draw_line(636, 812, 636, 834, 4.2, INK)
    c.draw_line(656, 814, 656, 836, 4.2, INK)
    c.draw_line(699, 812, 699, 834, 4.2, INK)
    c.draw_line(719, 814, 719, 836, 4.2, INK)


def draw_cat_head_and_face(c: Canvas) -> None:
    """Proud lifted cat head with fluffy cheeks and ultra-smug sideways glance."""
    hx, hy = 708.0, 344.0
    tilt = -0.14  # Chin lifted high, pretending nothing happened

    # Upright pointed ears with slight natural curve
    left_ear = transform_points(
        sample_bezier((-96, -34), (-112, -98), (-116, -148), (-108, -168), steps=10)
        + sample_bezier((-108, -168), (-82, -150), (-48, -122), (-22, -98), steps=10),
        tx=hx, ty=hy, angle=tilt,
    )
    right_ear = transform_points(
        sample_bezier((20, -100), (50, -124), (82, -152), (108, -172), steps=10)
        + sample_bezier((108, -172), (114, -142), (108, -94), (96, -32), steps=10),
        tx=hx, ty=hy, angle=tilt,
    )
    c.draw_outlined_polygon(left_ear, CAT_ORANGE, INK, 6.5)
    c.draw_outlined_polygon(right_ear, CAT_ORANGE, INK, 6.5)

    # Salmon-pink inner ears + soft cream ear tufts
    left_inner = transform_points(
        [(-84, -56), (-96, -138), (-36, -94)], tx=hx, ty=hy, angle=tilt
    )
    right_inner = transform_points(
        [(36, -94), (92, -142), (82, -56)], tx=hx, ty=hy, angle=tilt
    )
    c.fill_polygon(left_inner, CAT_EAR_PINK)
    c.fill_polygon(right_inner, CAT_EAR_PINK)
    c.fill_polygon(
        transform_points([(-78, -66), (-88, -112), (-54, -90)], hx, hy, tilt),
        CAT_EAR_SHADE, alpha=0.52,
    )
    c.fill_polygon(
        transform_points([(54, -90), (84, -114), (76, -66)], hx, hy, tilt),
        CAT_EAR_SHADE, alpha=0.52,
    )
    c.fill_polygon(
        transform_points([(-80, -68), (-56, -86), (-68, -56)], hx, hy, tilt),
        CAT_CREAM, alpha=0.88,
    )
    c.fill_polygon(
        transform_points([(56, -86), (80, -68), (68, -56)], hx, hy, tilt),
        CAT_CREAM, alpha=0.88,
    )

    # Main plush cat head with subtle fluffy side cheek tufts
    head_base = ellipse_points(0, 0, 128, 108, steps=48)
    head_world = transform_points(head_base, tx=hx, ty=hy, angle=tilt)
    c.draw_outlined_polygon(head_world, CAT_ORANGE, INK, 6.5)

    # Soft cheek tufts extending out left/right
    left_tuft = transform_points(
        [(-116, -2), (-142, 16), (-120, 26), (-136, 44), (-106, 48)],
        hx, hy, tilt,
    )
    right_tuft = transform_points(
        [(114, -4), (140, 14), (118, 24), (134, 42), (104, 46)],
        hx, hy, tilt,
    )
    c.fill_polygon(left_tuft, CAT_ORANGE)
    c.draw_polyline(left_tuft, 6.0, INK)
    c.fill_polygon(right_tuft, CAT_ORANGE)
    c.draw_polyline(right_tuft, 6.0, INK)
    # Re-fill head interior cleanly to hide inner seam lines of cheek tufts
    c.fill_polygon(transform_points(ellipse_points(0, 0, 124, 104, steps=48), hx, hy, tilt), CAT_ORANGE)

    # Warm sunlit cheek highlight (soft so eyebrows stay crisp)
    c.fill_ellipse(hx - 48, hy - 26, 42, 22, CAT_ORANGE_LIGHT, alpha=0.22, angle=tilt)

    # Side cheek tabby stripes
    for p0, p1 in [
        ((-112, -4), (-76, 2)),
        ((-116, 18), (-80, 22)),
        ((76, 0), (114, -6)),
        ((80, 22), (116, 18)),
    ]:
        wp0 = rotate_point(hx + p0[0], hy + p0[1], hx, hy, tilt)
        wp1 = rotate_point(hx + p1[0], hy + p1[1], hx, hy, tilt)
        c.draw_line(wp0[0], wp0[1], wp1[0], wp1[1], 9.0, CAT_STRIPE)

    # Forehead tabby stripes peeking out beneath the stuck leaf
    for lx, ly in [(-16, -86), (4, -90), (24, -86)]:
        wp0 = rotate_point(hx + lx, hy + ly, hx, hy, tilt)
        wp1 = rotate_point(hx + lx * 0.85, hy + ly + 32, hx, hy, tilt)
        c.draw_line(wp0[0], wp0[1], wp1[0], wp1[1], 8.5, CAT_STRIPE)

    # Fluffy cream muzzle pads shifted slightly right (glancing away from mess)
    ml = rotate_point(hx - 14, hy + 36, hx, hy, tilt)
    mr = rotate_point(hx + 36, hy + 36, hx, hy, tilt)
    mc = rotate_point(hx + 11, hy + 50, hx, hy, tilt)
    c.fill_ellipse(ml[0], ml[1], 38, 28, CAT_CREAM, angle=tilt)
    c.fill_ellipse(mr[0], mr[1], 38, 28, CAT_CREAM, angle=tilt)
    c.fill_ellipse(mc[0], mc[1], 40, 24, CAT_CREAM, angle=tilt)

    # Cute lifted pink nose
    nose = transform_points([(-4, 16), (26, 16), (11, 34)], tx=hx, ty=hy, angle=tilt)
    c.draw_outlined_polygon(nose, CAT_NOSE_PINK, INK, 4.2)
    nh = rotate_point(hx + 7, hy + 21, hx, hy, tilt)
    c.fill_ellipse(nh[0], nh[1], 5.5, 3.2, CAT_NOSE_LIGHT, angle=tilt)

    # Smug satisfied ":3" smile
    s_left = transform_points(
        sample_bezier((11, 34), (4, 52), (-16, 56), (-26, 44), steps=12), hx, hy, tilt
    )
    s_right = transform_points(
        sample_bezier((11, 34), (20, 52), (42, 56), (52, 42), steps=12), hx, hy, tilt
    )
    c.draw_polyline(s_left, 4.8, INK)
    c.draw_polyline(s_right, 4.8, INK)

    # Half-closed smug eyes glancing clearly RIGHT away from the overturned pot
    for ex_l, ey_l in [(-38.0, -14.0), (56.0, -14.0)]:
        ex, ey = rotate_point(hx + ex_l, hy + ey_l, hx, hy, tilt)
        c.fill_ellipse(ex, ey, 28, 18, CAT_EYE_WHITE, angle=tilt)
        # Lime iris & dark pupil tucked to the far right edge
        ix, iy = rotate_point(hx + ex_l + 11, hy + ey_l + 2, hx, hy, tilt)
        c.fill_ellipse(ix, iy, 12.5, 13.5, CAT_EYE_IRIS, angle=tilt)
        c.fill_ellipse(ix + 2.5, iy + 1, 6.8, 9.8, CAT_PUPIL, angle=tilt)
        # Tiny glossy eye highlight glint
        c.fill_circle(ix - 2.0, iy - 3.0, 2.6, CAT_EYE_WHITE)

        # Heavy orange upper eyelid drooping halfway over the eye
        lid_poly = transform_points(
            [
                (ex_l - 32, ey_l - 24),
                (ex_l + 32, ey_l - 24),
                (ex_l + 32, ey_l + 3),
                (ex_l - 32, ey_l + 0),
            ],
            hx, hy, tilt,
        )
        c.fill_polygon(lid_poly, CAT_ORANGE)

        # Bold arched smug eyelid line with tiny outer flick
        lid_line = transform_points(
            sample_bezier(
                (ex_l - 30, ey_l - 2),
                (ex_l - 10, ey_l + 6),
                (ex_l + 14, ey_l + 6),
                (ex_l + 32, ey_l - 4),
                steps=14,
            ),
            hx, hy, tilt,
        )
        c.draw_polyline(lid_line, 7.0, INK)

        # Lower cheek squint crease
        low_line = transform_points(
            sample_bezier(
                (ex_l - 22, ey_l + 16),
                (ex_l, ey_l + 20),
                (ex_l + 18, ey_l + 18),
                (ex_l + 26, ey_l + 13),
                steps=10,
            ),
            hx, hy, tilt,
        )
        c.draw_polyline(low_line, 3.2, INK)

    # Raised innocent tabby eyebrows
    for brow in (
        [(-66, -46), (-44, -56), (-20, -48)],
        [(36, -48), (58, -58), (80, -46)],
    ):
        c.draw_polyline(transform_points(brow, hx, hy, tilt), 5.0, CAT_STRIPE)

    # Dynamic curved whiskers
    for p0, p1, p2 in (
        ((-20, 34), (-78, 24), (-128, 20)),
        ((-22, 44), (-80, 46), (-132, 54)),
        ((-20, 52), (-74, 66), (-114, 80)),
        ((42, 34), (102, 22), (154, 16)),
        ((44, 44), (104, 44), (156, 52)),
        ((42, 52), (96, 64), (138, 78)),
    ):
        c.draw_polyline(
            transform_points(sample_quad(p0, p1, p2, steps=14), hx, hy, tilt),
            3.8,
            CAT_WHISKER,
        )


def draw_head_leaf(c: Canvas) -> None:
    """The smoking gun: one vivid green leaf stuck squarely on its forehead."""
    # Soft contact shadow directly on the orange forehead fur
    sh_pts = transform_points(
        make_leaf_polygon(96, 31, bend=12, steps=14),
        tx=650,
        ty=258,
        angle=-0.46,
    )
    c.fill_polygon(sh_pts, CAT_STRIPE, alpha=0.48)

    # Cute little brown/green stem poking up innocently
    c.draw_bezier((652, 248), (642, 256), (634, 260), (626, 256), 8.0, INK)
    c.draw_bezier((652, 248), (642, 256), (634, 260), (626, 256), 4.0, STEM_GREEN)

    # Larger unmistakable green leaf perched across the brow between the ears
    _draw_styled_leaf(c, 650, 248, 100, 32, -0.48, bend=12, stroke_w=5.5)


def draw_scene(c: Canvas) -> None:
    draw_background(c)
    draw_shadows(c)
    draw_paw_trail(c)
    draw_pot(c)
    draw_plant(c)
    draw_soil(c)
    # Two foreground leaves draped naturally over the tumbled soil edge
    _draw_styled_leaf(c, 376, 668, 114, 32, 0.50, bend=-10, stroke_w=5.0, flip_highlight=True)
    _draw_styled_leaf(c, 474, 792, 66, 22, 0.28, bend=8, stroke_w=4.5)
    draw_cat_tail(c)
    draw_cat_body(c)
    draw_cat_paws(c)
    draw_cat_head_and_face(c)
    draw_head_leaf(c)


def main() -> None:
    canvas = Canvas(OUT_SIZE, OUT_SIZE, scale=SUPERSAMPLE)
    draw_scene(canvas)
    rgb = canvas.downsample_2x()
    png_bytes = encode_png_rgb(rgb, OUT_SIZE, OUT_SIZE)

    out_path = resolve_output_path()
    with open(out_path, "wb") as f:
        f.write(png_bytes)
    print(f"Wrote {out_path} ({OUT_SIZE}x{OUT_SIZE} RGB, {len(png_bytes)} bytes)")


if __name__ == "__main__":
    main()
