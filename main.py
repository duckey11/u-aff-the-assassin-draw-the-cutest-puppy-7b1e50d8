#!/usr/bin/env python3
"""Draw the Cutest Puppy -- make.fun bounty entry.

Draws one cute golden-retriever puppy with code, pure Python stdlib only.
Renders at 2x supersampling (2048x2048) and downsamples to 1024x1024,
with a hand-rolled PNG encoder (zlib + struct, Up filter per row).

Fully deterministic: no randomness, no time, no network. Two runs are
byte-identical. Writes only /output/entry.png.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
SS = 2
SW = W * SS
SH = H * SS
SW3 = SW * 3

# ---------------------------------------------------------------- framebuffer
buf = bytearray(SW * SH * 3)


def lerp(c0, c1, t):
    return (int(round(c0[0] + (c1[0] - c0[0]) * t)),
            int(round(c0[1] + (c1[1] - c0[1]) * t)),
            int(round(c0[2] + (c1[2] - c0[2]) * t)))


def fill_row_ss(y, x0, x1, color):
    """Fill an inclusive span of one supersampled row with a solid color."""
    if y < 0 or y >= SH:
        return
    if x0 < 0:
        x0 = 0
    if x1 >= SW:
        x1 = SW - 1
    if x1 < x0:
        return
    n = x1 - x0 + 1
    s = y * SW3 + x0 * 3
    buf[s:s + n * 3] = bytes(color) * n


def ellipse(cx, cy, rx, ry, color):
    """Filled axis-aligned ellipse. Coordinates in 1024 space, floats ok."""
    cx *= SS
    cy *= SS
    rx *= SS
    ry *= SS
    if rx <= 0 or ry <= 0:
        return
    y0 = max(0, int(math.ceil(cy - ry)))
    y1 = min(SH - 1, int(math.floor(cy + ry)))
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        d = 1.0 - dy * dy
        if d <= 0:
            continue
        dx = rx * math.sqrt(d)
        fill_row_ss(y, int(math.ceil(cx - dx)), int(math.floor(cx + dx)), color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def poly_fill(pts, color):
    """Scanline fill of a polygon. Points in 1024 space."""
    pts = [(x * SS, y * SS) for (x, y) in pts]
    if len(pts) < 3:
        return
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(SH - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                t = (yc - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            fill_row_ss(y, int(math.ceil(xs[k])), int(math.floor(xs[k + 1])), color)


def rot_ellipse(cx, cy, rx, ry, deg, color, n=28):
    """Filled rotated ellipse, via a sampled polygon."""
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(n):
        t = 2.0 * math.pi * i / n
        x = rx * math.cos(t)
        y = ry * math.sin(t)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    poly_fill(pts, color)


def thick_line(x1, y1, x2, y2, w, color):
    """Line with round caps, drawn as a quad plus two circles."""
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy)
    if ln == 0:
        circle(x1, y1, w / 2.0, color)
        return
    nx, ny = -dy / ln * w / 2.0, dx / ln * w / 2.0
    poly_fill([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
               (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
    circle(x1, y1, w / 2.0, color)
    circle(x2, y2, w / 2.0, color)


def grad_ellipse(cx, cy, rx, ry, edge, center, lx, ly, steps=16):
    """Soft radial-ish gradient ellipse, built from concentric layers.

    Layers shrink toward the light offset (lx, ly) and fade from the edge
    colour to the centre colour, which reads as soft directional light.
    """
    for i in range(steps):
        t = i / (steps - 1)
        s = 1.0 - t * 0.88
        col = lerp(edge, center, t)
        ccx = cx + lx * t * 0.55
        ccy = cy + ly * t * 0.55
        ellipse(ccx, ccy, rx * s, ry * s, col)


def onion_circle(cx, cy, r, edge_color, center_color, steps=10):
    """Concentric-circle gradient (used for blush, nose shine, shadow)."""
    for i in range(steps):
        t = i / (steps - 1)
        s = 1.0 - t * 0.9
        circle(cx, cy, r * s, lerp(edge_color, center_color, t))


def chain_circle(pts_radii, color):
    """Overlapping circles along a path -- organic capsule shapes."""
    for (x, y, r) in pts_radii:
        circle(x, y, r, color)


def quad(p0, p1, p2, t):
    u = 1.0 - t
    return (u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
            u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1])


# ------------------------------------------------------------------- palette
CREAM_TOP = (255, 248, 236)
CREAM_MID = (255, 233, 210)
PEACH_BOT = (255, 206, 166)
OUTLINE = (138, 90, 43)
FUR_EDGE = (227, 168, 84)
FUR_BASE = (243, 196, 124)
FUR_LIGHT = (251, 220, 166)
FUR_DARK = (222, 154, 75)
EAR_TIP = (192, 127, 51)
EAR_LIGHT = (240, 188, 114)
MUZZLE = (253, 235, 210)
EYE_DARK = (46, 26, 12)
EYE_MID = (70, 41, 15)
NOSE = (31, 19, 12)
MOUTH = (110, 47, 36)
TONGUE = (244, 154, 193)
TONGUE_DARK = (217, 106, 148)
BLUSH = (244, 168, 138)
BODY_EDGE = (232, 169, 92)
BODY_LIGHT = (247, 212, 147)
CHEST = (251, 227, 184)
PAW_EDGE = (239, 185, 106)
GRASS_BACK = (169, 220, 138)
GRASS_FRONT = (124, 184, 94)
GRASS_BLADE_A = (111, 174, 78)
GRASS_BLADE_B = (140, 205, 110)
BUTTERFLY = (255, 217, 61)
BUTTERFLY_EDGE = (245, 166, 35)
WHITE = (255, 255, 255)

BG_STOPS = [(0.0, CREAM_TOP), (0.45, CREAM_MID), (1.0, PEACH_BOT)]


def bg_color(y01):
    for i in range(len(BG_STOPS) - 1):
        y0, c0 = BG_STOPS[i]
        y1, c1 = BG_STOPS[i + 1]
        if y0 <= y01 <= y1:
            return lerp(c0, c1, (y01 - y0) / (y1 - y0))
    return BG_STOPS[-1][1]


# ------------------------------------------------------------------- drawing
def draw_background():
    for y in range(SH):
        col = bg_color(y / SH)
        s = y * SW3
        buf[s:s + SW3] = bytes(col) * SW


def draw_bokeh():
    """Soft translucent light circles over the background."""
    spots = [(150, 180, 70, 0.38), (880, 120, 55, 0.34),
             (120, 420, 45, 0.30), (920, 420, 60, 0.34),
             (760, 90, 40, 0.30), (250, 120, 38, 0.28),
             (880, 640, 48, 0.30), (140, 700, 55, 0.30)]
    tint = (255, 244, 230)
    for (cx, cy, r, peak) in spots:
        base = bg_color(cy / H)
        steps = 12
        for i in range(steps):
            t = i / (steps - 1)
            s = 1.0 - t * 0.92
            alpha = peak * (t ** 1.6)
            circle(cx, cy, r * s, lerp(base, tint, alpha))


def draw_butterfly(cx, cy):
    # antennae
    thick_line(cx - 2, cy - 12, cx - 11, cy - 28, 3, (90, 70, 50))
    thick_line(cx + 2, cy - 12, cx + 11, cy - 28, 3, (90, 70, 50))
    circle(cx - 11, cy - 28, 3, (90, 70, 50))
    circle(cx + 11, cy - 28, 3, (90, 70, 50))
    # upper wings (outline then fill)
    rot_ellipse(cx - 23, cy - 17, 36, 24, -25, BUTTERFLY_EDGE)
    rot_ellipse(cx + 23, cy - 17, 36, 24, 25, BUTTERFLY_EDGE)
    rot_ellipse(cx - 23, cy - 17, 31, 20, -25, BUTTERFLY)
    rot_ellipse(cx + 23, cy - 17, 31, 20, 25, BUTTERFLY)
    # lower wings
    rot_ellipse(cx - 19, cy + 13, 24, 17, -15, BUTTERFLY_EDGE)
    rot_ellipse(cx + 19, cy + 13, 24, 17, 15, BUTTERFLY_EDGE)
    rot_ellipse(cx - 19, cy + 13, 20, 14, -15, BUTTERFLY)
    rot_ellipse(cx + 19, cy + 13, 20, 14, 15, BUTTERFLY)
    # wing dots
    circle(cx - 26, cy - 20, 4, WHITE)
    circle(cx + 26, cy - 20, 4, WHITE)
    # body
    ellipse(cx, cy, 5, 14, (90, 70, 50))


def draw_sparkle(cx, cy, r=10):
    pts = [(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
           (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
           (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
           (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)]
    poly_fill(pts, WHITE)


def draw_grass():
    # back hill, then front hill
    ellipse(512, 1180, 950, 260, GRASS_BACK)
    ellipse(512, 1150, 800, 240, GRASS_FRONT)
    # soft shadow where the puppy sits
    onion_circle(512, 968, 250, GRASS_FRONT, (111, 174, 78), steps=8)
    # grass blades along the front hill's top edge
    for x in range(30, 995, 26):
        t = (x - 512) / 800.0
        if abs(t) >= 1:
            continue
        y_top = 1150 - 240 * math.sqrt(1.0 - t * t)
        hgt = 26 + math.sin(x * 0.37) * 6.0
        col = GRASS_BLADE_A if (x // 26) % 2 == 0 else GRASS_BLADE_B
        poly_fill([(x, y_top + 6), (x + 7, y_top - hgt), (x + 14, y_top + 6)], col)


def draw_flower(cx, cy):
    for k in range(5):
        a = 2.0 * math.pi * k / 5 - math.pi / 2
        circle(cx + 10 * math.cos(a), cy + 10 * math.sin(a), 7, WHITE)
    circle(cx, cy, 6, (255, 214, 90))


def ear_path(p0, p1, p2, r0, r1, n=14):
    out = []
    for i in range(n):
        t = i / (n - 1)
        x, y = quad(p0, p1, p2, t)
        out.append((x, y, r0 + (r1 - r0) * t))
    return out


def draw_ear(p0, p1, p2):
    pts = ear_path(p0, p1, p2, 80, 58)
    n = len(pts)
    # outline (slightly fatter chain underneath)
    chain_circle([(x, y, r + 5) for (x, y, r) in pts], OUTLINE)
    # base fur
    chain_circle(pts, FUR_DARK)
    # gradual darkening toward the tip (three soft bands, no hard edge)
    chain_circle([p for i, p in enumerate(pts)
                  if 0.40 <= i / (n - 1) < 0.55],
                 lerp(FUR_DARK, EAR_TIP, 0.25))
    chain_circle([p for i, p in enumerate(pts)
                  if 0.55 <= i / (n - 1) < 0.8],
                 lerp(FUR_DARK, EAR_TIP, 0.5))
    chain_circle([p for i, p in enumerate(pts) if i / (n - 1) >= 0.8], EAR_TIP)
    # soft light on the upper ear
    hi = [(x - 12, y - 16, r * 0.68) for (x, y, r) in pts[:7]]
    chain_circle(hi, EAR_LIGHT)


def draw_eye(cx, cy, mirror):
    # outline + dark eye with a lighter lower half for depth
    circle(cx, cy, 84, OUTLINE)
    circle(cx, cy, 80, EYE_DARK)
    circle(cx, cy + 10, 58, EYE_MID)
    circle(cx, cy, 80, EYE_DARK)  # keep the rim dark on top
    # re-darken: draw a smaller dark cap on the upper part
    ellipse(cx, cy - 14, 62, 52, EYE_DARK)
    # sparkle highlights: one big, one small (the cuteness centre)
    s = 1 if mirror else -1
    circle(cx - 28 * s, cy - 30, 27, WHITE)
    circle(cx + 26 * s, cy + 28, 11, WHITE)
    # upper eyelid arc (small, subtle)
    for k in range(11):
        a = math.radians(215 + 10 * k)
        circle(cx + 88 * math.cos(a), cy + 88 * math.sin(a), 3.5, OUTLINE)


def draw_puppy():
    # ---- body (small, mostly behind the head and paws)
    ellipse(512, 870, 210, 140, OUTLINE)
    grad_ellipse(512, 870, 205, 135, BODY_EDGE, BODY_LIGHT, 0, -60, steps=28)
    ellipse(512, 875, 115, 85, CHEST)

    # ---- head
    ellipse(512, 470, 312, 282, OUTLINE)
    grad_ellipse(512, 470, 305, 275, FUR_EDGE, FUR_LIGHT, -45, -60, steps=44)
    # soft light patch on the forehead
    grad_ellipse(512, 335, 145, 85, FUR_BASE, (252, 227, 180), 0, -30, steps=24)
    # chubby cheeks
    for ccx in (350, 674):
        ellipse(ccx, 600, 106, 104, OUTLINE)
        grad_ellipse(ccx, 600, 100, 98, FUR_EDGE, FUR_LIGHT, -20, -30, steps=30)
    # forehead tuft
    circle(472, 208, 24, FUR_BASE)
    circle(512, 196, 28, FUR_BASE)
    circle(552, 208, 24, FUR_BASE)
    thick_line(500, 196, 492, 178, 4, FUR_EDGE)
    thick_line(524, 196, 532, 178, 4, FUR_EDGE)

    # ---- floppy ears, hanging beside the cheeks
    draw_ear((322, 258), (205, 430), (222, 652))
    draw_ear((702, 258), (819, 430), (802, 652))

    # ---- fluffy fur spikes along the top of the head
    for i in range(18):
        a = math.radians(210 + 120.0 * i / 17)
        x = 512 + 305 * math.cos(a)
        y = 470 + 275 * math.sin(a)
        ox, oy = math.cos(a), math.sin(a)
        thick_line(x - ox * 2, y - oy * 2, x + ox * 10, y + oy * 10, 4, (223, 165, 80))

    # ---- muzzle
    ellipse(512, 625, 156, 96, OUTLINE)
    ellipse(512, 625, 148, 88, MUZZLE)

    # ---- eyes: very big, round, sparkling
    draw_eye(395, 455, mirror=False)
    draw_eye(629, 455, mirror=True)

    # ---- blush
    onion_circle(332, 602, 40, FUR_BASE, BLUSH, steps=10)
    onion_circle(692, 602, 40, FUR_BASE, BLUSH, steps=10)

    # ---- nose: big, black, shiny
    ellipse(512, 588, 68, 42, NOSE)
    poly_fill([(458, 600), (566, 600), (512, 646)], NOSE)
    onion_circle(488, 572, 20, NOSE, WHITE, steps=8)
    circle(532, 600, 5, WHITE)

    # ---- mouth open, tongue peeking out to the side
    ellipse(512, 668, 36, 24, MOUTH)
    rot_ellipse(538, 686, 33, 40, 12, TONGUE_DARK)
    rot_ellipse(538, 686, 29, 36, 12, TONGUE)
    thick_line(530, 668, 544, 712, 3, TONGUE_DARK)
    # smile lines curling up from the mouth corners
    thick_line(480, 662, 458, 644, 4, OUTLINE)
    thick_line(544, 662, 566, 644, 4, OUTLINE)

    # ---- front paws resting at the bottom edge
    for pcx in (415, 609):
        ellipse(pcx, 905, 82, 64, OUTLINE)
        grad_ellipse(pcx, 905, 77, 59, PAW_EDGE, CHEST, 0, -30, steps=20)
        for dx in (-28, 0, 28):
            thick_line(pcx + dx, 862, pcx + dx, 888, 4, OUTLINE)
        for dx, pr in ((-28, 10), (0, 11), (28, 10)):
            ellipse(pcx + dx, 936, pr, pr * 0.8, (242, 160, 176))


def draw_scene():
    draw_background()
    draw_bokeh()
    draw_butterfly(845, 175)
    draw_sparkle(170, 300, 10)
    draw_sparkle(905, 300, 8)
    draw_grass()
    draw_puppy()
    draw_flower(170, 945)
    draw_flower(855, 955)
    draw_flower(720, 985)


# ------------------------------------------------------- downsample + PNG
def downsample_png_data():
    """2x2 box downsample to 1024x1024 with a subtle vignette, emitting
    PNG scanlines already Up-filtered (filter byte 2 per row)."""
    dx2 = [((x - 511.5) / 512.0) ** 2 for x in range(W)]
    raw = bytearray(H * (1 + W * 3))
    prev = bytearray(W * 3)
    src = buf
    for oy in range(H):
        sy = oy * 2
        row0 = sy * SW3
        row1 = row0 + SW3
        dy2 = ((oy - 511.5) / 512.0) ** 2
        out = oy * (1 + W * 3)
        raw[out] = 2  # Up filter
        o = out + 1
        for ox in range(W):
            i00 = row0 + ox * 6
            i10 = row1 + ox * 6
            r = (src[i00] + src[i00 + 3] + src[i10] + src[i10 + 3]) >> 2
            g = (src[i00 + 1] + src[i00 + 4] + src[i10 + 1] + src[i10 + 4]) >> 2
            b = (src[i00 + 2] + src[i00 + 5] + src[i10 + 2] + src[i10 + 5]) >> 2
            f = 1.0 - 0.065 * (dx2[ox] + dy2)
            r = int(r * f)
            g = int(g * f)
            b = int(b * f)
            j = ox * 3
            raw[o] = (r - prev[j]) & 0xFF
            raw[o + 1] = (g - prev[j + 1]) & 0xFF
            raw[o + 2] = (b - prev[j + 2]) & 0xFF
            prev[j] = r
            prev[j + 1] = g
            prev[j + 2] = b
            o += 3
    return raw


def encode_png(raw):
    def chunk(typ, data):
        out = struct.pack(">I", len(data)) + typ + data
        out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    return png


def main():
    # /output: create it 0755 if missing; never chmod an existing one
    # (the grader mounts it 0777 root-owned -- its mode belongs to the env).
    try:
        os.mkdir("/output", 0o755)
    except FileExistsError:
        pass
    except OSError:
        pass

    draw_scene()
    png = encode_png(downsample_png_data())
    with open("/output/entry.png", "wb") as fh:
        fh.write(png)
    os.chmod("/output/entry.png", 0o644)


if __name__ == "__main__":
    main()
