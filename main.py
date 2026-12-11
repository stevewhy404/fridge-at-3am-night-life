#!/usr/bin/env python3
"""One Image: The Fridge at 3 A.M. — make.fun entry #624.

A program that draws ONE image, in pure Python 3.13 stdlib, and writes it to
/output/entry.png: the inside of a fridge at 3 a.m., where the food is living
its secret night life.

The scene (one frame, one joke): the leftover containers are holding a secret
midnight meeting around the fridge light, the milk carton stands guard at the
door, and the cake is hiding behind the butter. Big simple shapes, warm bulb
glow against dark blue night, faces that tell the story with no words at all.
No text anywhere in the image (the little wall clock shows 3:00 with its
hands alone).

Deterministic: no clock, no environment, no randomness — the same bytes every
run. No network, no external files, no embedded images: every pixel is drawn
by the code below.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
OUT = "/output/entry.png"


# ---------------------------------------------------------------------------
# Tiny raster canvas (RGB, 8 bit per channel)
# ---------------------------------------------------------------------------

class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.rows = [bytearray(w * 3) for _ in range(h)]

    def px(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = x * 3
            r = self.rows[y]
            r[i] = rgb[0]
            r[i + 1] = rgb[1]
            r[i + 2] = rgb[2]

    def blend(self, x, y, rgb, a):
        """Blend rgb over the pixel with alpha a (0..255)."""
        if a <= 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        if a >= 255:
            self.px(x, y, rgb)
            return
        i = x * 3
        r = self.rows[y]
        r[i] = (rgb[0] * a + r[i] * (255 - a)) // 255
        r[i + 1] = (rgb[1] * a + r[i + 1] * (255 - a)) // 255
        r[i + 2] = (rgb[2] * a + r[i + 2] * (255 - a)) // 255

    def rect(self, x0, y0, x1, y1, rgb, a=255):
        x0 = max(0, int(x0))
        y0 = max(0, int(y0))
        x1 = min(self.w, int(x1))
        y1 = min(self.h, int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        if a >= 255:
            fill = bytes(rgb) * (x1 - x0)
            for y in range(y0, y1):
                self.rows[y][x0 * 3:x1 * 3] = fill
        else:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    self.blend(x, y, rgb, a)

    def hline(self, x0, x1, y, rgb, a=255):
        self.rect(x0, y, x1, y + 1, rgb, a)

    def circle(self, cx, cy, r, rgb, a=255):
        r = int(r)
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.rect(cx - dx, cy + dy, cx + dx + 1, cy + dy + 1, rgb, a)

    def ring(self, cx, cy, r0, r1, rgb, a=255):
        for dy in range(-r1, r1 + 1):
            x1 = int(math.sqrt(max(0, r1 * r1 - dy * dy)))
            x0 = int(math.sqrt(max(0, r0 * r0 - dy * dy))) if abs(dy) < r0 else -1
            if x0 >= 0:
                self.rect(cx - x1, cy + dy, cx - x0 + 1, cy + dy + 1, rgb, a)
                self.rect(cx + x0, cy + dy, cx + x1 + 1, cy + dy + 1, rgb, a)
            else:
                self.rect(cx - x1, cy + dy, cx + x1 + 1, cy + dy + 1, rgb, a)

    def ellipse(self, cx, cy, rx, ry, rgb, a=255):
        for dy in range(-int(ry), int(ry) + 1):
            t = 1.0 - (dy * dy) / (ry * ry)
            if t < 0:
                continue
            dx = int(rx * math.sqrt(t))
            self.rect(cx - dx, cy + dy, cx + dx + 1, cy + dy + 1, rgb, a)

    def polygon(self, pts, rgb, a=255):
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(pts)
        for y in range(max(0, y0), min(self.h, y1)):
            xs = []
            for i in range(n):
                x0, y0p = pts[i]
                x1, y1p = pts[(i + 1) % n]
                if (y0p <= y < y1p) or (y1p <= y < y0p):
                    t = (y - y0p) / (y1p - y0p)
                    xs.append(x0 + t * (x1 - x0))
            if len(xs) >= 2:
                xs.sort()
                self.rect(xs[0], y, xs[-1] + 1, y + 1, rgb, a)

    def rounded_rect(self, x0, y0, x1, y1, r, rgb, a=255):
        self.rect(x0 + r, y0, x1 - r, y1, rgb, a)
        self.rect(x0, y0 + r, x1, y1 - r, rgb, a)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, rgb, a)

    def thick_line(self, x0, y0, x1, y1, w, rgb, a=255):
        steps = int(max(abs(x1 - x0), abs(y1 - y0), 1)) + 1
        for i in range(steps + 1):
            t = i / steps
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            self.circle(int(x), int(y), w // 2, rgb, a)

    def arc(self, cx, cy, r, a0, a1, w, rgb, a=255):
        steps = max(2, int(abs(a1 - a0) * r / 6))
        prev = None
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(t), cy + r * math.sin(t))
            if prev is not None:
                self.thick_line(prev[0], prev[1], p[0], p[1], w, rgb, a)
            prev = p

    def radial_glow(self, cx, cy, r, rgb, peak):
        """Soft radial glow: alpha falls off quadratically to 0 at radius r."""
        for dy in range(-r, r + 1):
            y = cy + dy
            if not (0 <= y < self.h):
                continue
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            for x in range(max(0, cx - dx), min(self.w, cx + dx + 1)):
                d2 = (x - cx) ** 2 + dy * dy
                f = 1.0 - d2 / (r * r)
                self.blend(x, y, rgb, int(peak * f * f))

    def vgrad_rect(self, x0, y0, x1, y1, top, bottom):
        for y in range(int(y0), int(y1)):
            t = (y - y0) / max(1, y1 - y0)
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.rect(x0, y, x1, y + 1, c)


# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

NIGHT = (10, 19, 34)          # outside the fridge
WALL_TOP = (96, 122, 143)     # back wall, lit near the bulb
WALL_BOT = (52, 71, 92)
SHELF = (38, 54, 72)
SHELF_EDGE = (84, 112, 136)
BULB = (255, 243, 196)
GLOW = (255, 214, 122)
WARM = (255, 223, 138)
INK = (24, 33, 45)            # outlines / pupils / mouths
WHITE = (244, 246, 247)
EYE_WHITE = (250, 252, 253)


def face(c, cx, cy, dx, r, look=(0, 0), brows=None, smile=True):
    """Two big eyes (looking toward `look`) and a small smile."""
    for sx in (-1, 1):
        ex = cx + sx * dx
        c.circle(ex, cy, r, EYE_WHITE)
        c.circle(ex + look[0], cy + look[1], max(3, r // 2), INK)
        c.circle(ex + look[0] + 1, cy + look[1] - 2, max(2, r // 5), WHITE)
    if brows:
        for sx in (-1, 1):
            ex = cx + sx * dx
            c.thick_line(ex - r + 2, cy - r - 4 + brows * sx,
                         ex + r - 2, cy - r - 6 + brows * sx, 5, INK)
    if smile:
        c.arc(cx, cy + r + 4, r, 0.25 * math.pi, 0.75 * math.pi, 5, INK)


def tub(c, x, y, w, h, body, lid, lid_dx=0, lid_tilt=0):
    """A leftover container: rounded body + lid, sitting with base at y."""
    c.ellipse(x + w // 2, y - 6, w // 2 + 8, 14, (0, 0, 0), 60)
    c.rounded_rect(x, y - h, x + w, y, 16, body)
    c.rect(x, y - h + 12, x + w, y - h + 22, _shade(body, -18))
    # lid, slightly askew like it was opened in a hurry
    lx = x - 8 + lid_dx
    ly = y - h - 12 + lid_tilt
    c.rounded_rect(lx, ly, lx + w + 16, ly + 20, 9, lid)
    c.rect(lx + 6, ly + 4, lx + w + 10, ly + 8, _shade(lid, 22))


def _shade(rgb, d):
    return tuple(max(0, min(255, v + d)) for v in rgb)


# ---------------------------------------------------------------------------
# The scene
# ---------------------------------------------------------------------------

def draw_scene():
    c = Canvas(W, H)

    # --- night outside the fridge -------------------------------------------
    c.rect(0, 0, W, H, NIGHT)

    # --- fridge interior -----------------------------------------------------
    c.vgrad_rect(70, 70, 954, 954, WALL_TOP, WALL_BOT)
    # side walls in shadow
    c.rect(70, 70, 130, 954, (34, 48, 64), 90)
    c.rect(894, 70, 954, 954, (30, 43, 58), 110)
    # door frame / seal
    c.rect(58, 58, 966, 70, (16, 26, 40))
    c.rect(58, 954, 966, 966, (16, 26, 40))
    c.rect(58, 58, 70, 966, (16, 26, 40))
    c.rect(954, 58, 966, 966, (16, 26, 40))

    # --- bulb + glow (top centre) --------------------------------------------
    c.radial_glow(512, 168, 430, GLOW, 120)
    c.radial_glow(512, 168, 220, GLOW, 150)
    # light cone down to the meeting
    c.polygon([(478, 190), (546, 190), (700, 640), (324, 640)], WARM, 26)
    # fixture + bulb
    c.rect(486, 96, 538, 122, (40, 48, 58))
    c.rect(498, 122, 526, 138, (90, 96, 104))
    c.circle(512, 168, 36, BULB)
    c.circle(512, 168, 24, (255, 250, 220))
    c.circle(504, 160, 8, WHITE)

    # --- little wall clock, hands at 3:00, no numbers, no text ---------------
    c.circle(178, 168, 44, (28, 38, 50))
    c.circle(178, 168, 38, (226, 234, 238))
    c.thick_line(178, 168, 178, 138, 6, INK)   # minute hand -> 12
    c.thick_line(178, 168, 206, 168, 6, INK)   # hour hand -> 3
    c.circle(178, 168, 5, INK)

    # --- top shelf (dim jars, set dressing) ----------------------------------
    c.rect(70, 296, 954, 314, SHELF)
    c.rect(70, 296, 954, 300, SHELF_EDGE)
    # jam jar, left
    c.rounded_rect(250, 218, 310, 296, 10, (122, 52, 62))
    c.rect(264, 206, 296, 220, (210, 190, 160))
    # tall bottle, right
    c.rounded_rect(820, 196, 862, 296, 10, (52, 96, 70))
    c.rect(832, 180, 850, 198, (200, 180, 140))

    # --- middle shelf: the meeting -------------------------------------------
    c.rect(70, 640, 954, 660, SHELF)
    c.rect(70, 640, 954, 644, SHELF_EDGE)
    # warm pool of bulb light on the shelf
    c.ellipse(512, 648, 330, 22, WARM, 70)

    # the "table": an upturned lid they gather around
    c.ellipse(512, 612, 216, 30, (214, 196, 160))
    c.ellipse(512, 606, 216, 28, (232, 216, 182))

    # leftover A — green tub, lid tipped, leaning in from the left
    tub(c, 268, 606, 132, 118, (110, 168, 96), (140, 196, 120), lid_dx=-14, lid_tilt=-6)
    face(c, 334, 540, 26, 15, look=(6, 2))
    # raised arm, mid-sentence
    c.thick_line(392, 560, 428, 512, 12, (110, 168, 96))
    c.circle(430, 508, 9, (110, 168, 96))

    # leftover B — orange tub, spoon raised like a hand
    tub(c, 424, 606, 132, 126, (214, 112, 58), (232, 140, 84), lid_dx=10, lid_tilt=-4)
    face(c, 490, 528, 26, 15, look=(4, 0))
    c.thick_line(548, 556, 566, 500, 12, (214, 112, 58))
    c.thick_line(566, 500, 578, 462, 6, (200, 204, 210))  # spoon handle
    c.ellipse(580, 450, 10, 16, (200, 204, 210))  # the spoon

    # leftover C — cream tub, both arms on the table, listening hard
    tub(c, 580, 606, 132, 112, (238, 228, 204), (250, 242, 222), lid_dx=-6, lid_tilt=4)
    face(c, 646, 544, 26, 15, look=(-6, 1))
    c.thick_line(596, 580, 560, 600, 12, (238, 228, 204))
    c.thick_line(696, 580, 724, 600, 12, (238, 228, 204))

    # leftover D — small blue tub, lid tipped like a hat, on the right
    tub(c, 700, 606, 108, 96, (84, 136, 196), (112, 164, 220), lid_dx=16, lid_tilt=-10)
    face(c, 754, 556, 22, 13, look=(-6, 2))

    # --- milk carton standing guard at the door -------------------------------
    # door edge, slightly ajar, on the right
    c.rect(906, 70, 954, 954, (20, 30, 46))
    c.rect(898, 70, 906, 954, (52, 68, 86))
    # shadow under the guard
    c.ellipse(862, 646, 62, 12, (0, 0, 0), 70)
    # carton body
    c.polygon([(812, 640), (912, 640), (900, 470), (824, 470)], (236, 240, 242))
    c.polygon([(824, 470), (900, 470), (886, 428), (838, 428)], (214, 222, 226))
    c.rect(838, 412, 886, 432, (44, 102, 168))  # cap
    c.rect(812, 560, 912, 596, (44, 102, 168))  # label band
    c.circle(862, 578, 12, WHITE)
    # stern guard face + arms crossed on the white chest
    face(c, 862, 505, 22, 13, look=(-5, 0), brows=1, smile=False)
    c.thick_line(828, 534, 896, 558, 10, (168, 182, 196))
    c.thick_line(896, 534, 828, 558, 10, (168, 182, 196))

    # --- bottom shelf: cake hiding behind the butter --------------------------
    c.rect(70, 930, 954, 950, SHELF)
    c.rect(70, 930, 954, 934, SHELF_EDGE)

    # pickle jar, far left (quiet set dressing)
    c.rounded_rect(120, 830, 196, 930, 12, (58, 104, 66))
    c.ellipse(158, 838, 34, 10, (140, 190, 120))
    c.ellipse(142, 886, 12, 30, (96, 158, 74))
    c.ellipse(172, 890, 12, 28, (110, 172, 84))

    # the cake, peeking out from behind the butter
    # slice: pink triangle with frosting, cherry on top
    c.polygon([(556, 930), (556, 800), (672, 930)], (240, 150, 178))
    c.polygon([(556, 800), (672, 930), (672, 904)], (250, 240, 244))
    c.circle(556, 792, 12, (206, 44, 52))
    # one wide eye above the butter, watching the meeting
    c.circle(606, 852, 13, EYE_WHITE)
    c.circle(609, 853, 6, INK)

    # the butter block it hides behind
    c.rounded_rect(392, 838, 576, 930, 8, (246, 210, 70))
    c.rect(392, 838, 576, 862, (250, 228, 110))
    c.rect(420, 872, 548, 884, (214, 170, 40), 90)
    # tiny hand gripping the butter's edge
    c.circle(580, 894, 9, (240, 150, 178))

    # eggs, plain, on the right
    for i, ex in enumerate((724, 782, 840)):
        c.ellipse(ex, 912, 24, 30, (240, 236, 228))
        c.ellipse(ex - 6, 900, 8, 10, WHITE)

    # --- vignette: dark corners so the bulb glow reads ------------------------
    for cx, cy in ((40, 40), (984, 40), (40, 984), (984, 984)):
        for dy in range(-160, 161):
            y = cy + dy
            if not (0 <= y < H):
                continue
            dx = int(math.sqrt(max(0, 160 * 160 - dy * dy)))
            for x in range(max(0, cx - dx), min(W, cx + dx + 1)):
                d2 = (x - cx) ** 2 + dy * dy
                f = 1.0 - d2 / (160.0 * 160.0)
                c.blend(x, y, (6, 10, 20), int(110 * f * f))

    return c


# ---------------------------------------------------------------------------
# PNG encoding (pure stdlib)
# ---------------------------------------------------------------------------

def png_bytes(c):
    raw = bytearray()
    for row in c.rows:
        raw.append(0)  # filter: none
        raw += row
    compressed = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", compressed)
        + chunk(b"IEND", b"")
    )


def main():
    canvas = draw_scene()
    data = png_bytes(canvas)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "wb") as f:
        f.write(data)
    print("wrote %s (%d bytes)" % (OUT, len(data)))


if __name__ == "__main__":
    main()
