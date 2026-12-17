#!/usr/bin/env python3
"""Night Shift Operator: a retro-futuristic mission patch.

One original square 1024x1024 illustration card, drawn
procedurally with the Python standard library only and written to
/output/entry.png (an optional first argument overrides the path
for local testing). Gate: whole PNG, 1024x1024, at most 1 MiB.

Design, built to read at sleeve-patch size:
  * One huge circular patch fills the frame on a cream card with
    mid-century corner stripes. The patch edge is a thick orange
    ring with cream stitch dashes, so it reads as sewn cloth, not
    a sticker.
  * Inside, on deep navy: a giant cream crescent moon cradles the
    operator -- a round robot head in profile-three-quarter with a
    glowing teal visor, a headset with boom microphone, and one
    antenna topped with a star. The silhouette is one bold shape.
  * A retro striped sun/horizon band and a perspective grid ground
    the bottom of the patch; an orbit ring with a tiny satellite
    and scattered four-point stars fill the sky without clutter.
  * Lettering is crisp block capitals, correctly spelled: a coral
    ribbon across the lower third reads NIGHT SHIFT, and a cream
    line under it reads OPERATOR - EST 03:00. Nothing else is
    written, so nothing can be misread at small size.
  * Palette is deliberate screen-print: navy, orange, coral,
    cream and teal only -- high contrast, no gradients inside the
    patch, every shape flat with ink outlines.

Rendering: RGB buffer at 2x supersampling, scanline span fills,
circle-stamped thick lines, 2x2 box downsample, hand-written PNG
encoder (zlib + struct). Deterministic bytes on every run; star
placement is a seeded LCG.
"""

import math
import os
import struct
import sys
import zlib

W = H = 1024
SS = 2
BW, BH = W * SS, H * SS

INK = (24, 22, 48)
NAVY = (18, 32, 84)
NAVY_D = (12, 22, 62)
CREAM = (255, 240, 210)
CARD = (248, 232, 200)
ORANGE = (255, 138, 42)
CORAL = (255, 84, 72)
TEAL = (0, 200, 190)
TEAL_D = (0, 150, 150)
GOLD = (255, 200, 64)
STEEL = (214, 228, 238)

buf = bytearray(BW * BH * 3)


def _span(y, x0, x1, col):
    if y < 0 or y >= BH:
        return
    x0 = max(0, int(x0))
    x1 = min(BW - 1, int(x1))
    if x1 < x0:
        return
    row = (y * BW + x0) * 3
    buf[row:row + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, col):
    for y in range(int(y0 * SS), int(y1 * SS) + 1):
        _span(y, x0 * SS, x1 * SS, col)


def ell(cx, cy, rx, ry, col, outline=0):
    if outline:
        ell(cx, cy, rx + outline, ry + outline, INK)
    for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
        t = (yy / SS - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _span(yy, (cx - dx) * SS, (cx + dx) * SS, col)


def poly(points, col, outline=0):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, xs[i], xs[i + 1], col)
    if outline:
        for i in range(len(points)):
            line(points[i], points[(i + 1) % len(points)], outline, INK)


def line(p, q, width, col):
    steps = max(2, int(math.hypot(q[0] - p[0], q[1] - p[1]) * SS))
    for i in range(steps + 1):
        t = i / steps
        ell(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t,
            width / 2, width / 2, col)


def rrect(x0, y0, x1, y1, r, col, outline=0):
    if outline:
        rrect(x0 - outline, y0 - outline, x1 + outline, y1 + outline,
              r + outline, INK)
    rect(x0 + r, y0, x1 - r, y1, col)
    rect(x0, y0 + r, x1, y1 - r, col)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        ell(cx, cy, r, r, col)


def arc(cx, cy, rx, ry, a0, a1, width, col):
    steps = 64
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev, p, width, col)
        prev = p


def ring(cx, cy, r, width, col):
    arc(cx, cy, r, r, 0, 360, width, col)


def star4(cx, cy, r, col):
    poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
          (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
          (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
          (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], col)


FONT = {
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    ":": ["00000", "00100", "00100", "00000", "00100", "00100", "00000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    " ": ["00000"] * 7,
}


def text(cx, cy, s, scale, col):
    width = len(s) * 6 * scale - scale
    x = cx - width / 2
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    rect(x + gx * scale, cy + gy * scale,
                         x + (gx + 1) * scale - 1,
                         cy + (gy + 1) * scale - 1, col)
        x += 6 * scale


CX = CY = 512
R_PATCH = 452


def clip_to_patch(draw):
    """Run draw() then repaint everything outside the patch circle
    is wasteful; instead scene shapes are placed inside the circle
    and the ring is drawn last, covering any spill."""
    draw()


def card():
    rect(0, 0, 1024, 1024, CARD)
    # Mid-century corner stripes.
    for i, col in enumerate((CORAL, ORANGE, GOLD, TEAL)):
        off = i * 34
        poly([(0, 150 - off), (150 - off, 0), (196 - off, 0),
              (0, 196 - off)], col)
        poly([(1024, 874 + off), (874 + off, 1024), (828 + off, 1024),
              (1024, 828 + off)], col)
    # Soft drop shadow of the patch on the card.
    ell(CX + 14, CY + 22, R_PATCH, R_PATCH, (222, 198, 158))


def sky():
    ell(CX, CY, R_PATCH, R_PATCH, NAVY)
    # Stars, seeded, kept inside the patch and off the moon.
    state = 20261217
    placed = 0
    while placed < 46:
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        x = 110 + (state % 10000) / 10000 * 804
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        y = 110 + (state % 10000) / 10000 * 560
        if math.hypot(x - CX, y - CY) > R_PATCH - 56:
            continue
        if math.hypot(x - 392, y - 392) < 252:
            continue
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        r = 7 + (state % 100) / 100 * 13
        star4(x, y, r, CREAM if placed % 3 else GOLD)
        placed += 1
    # Giant crescent moon, left of centre.
    ell(392, 392, 238, 238, CREAM)
    ell(478, 348, 208, 208, NAVY)
    ell(238, 356, 20, 20, (238, 220, 182))
    ell(252, 470, 15, 15, (238, 220, 182))
    # Orbit ring sweeping behind the operator, with a satellite.
    arc(CX, 470, 392, 150, 168, 372, 9, TEAL)
    sx, sy = 806, 356
    rrect(sx - 26, sy - 18, sx + 26, sy + 18, 8, STEEL, outline=5)
    poly([(sx - 26, sy - 12), (sx - 86, sy - 30), (sx - 86, sy + 6),
          (sx - 26, sy + 12)], TEAL_D, outline=4)
    poly([(sx + 26, sy - 12), (sx + 86, sy - 30), (sx + 86, sy + 6),
          (sx + 26, sy + 12)], TEAL_D, outline=4)
    ell(sx, sy, 9, 9, CORAL, outline=3)


def operator():
    # Shoulders / suit collar.
    poly([(372, 742), (652, 742), (700, 830), (324, 830)], TEAL_D,
         outline=7)
    poly([(452, 742), (572, 742), (512, 822)], CREAM, outline=5)
    ell(512, 782, 17, 17, CORAL, outline=4)
    # Robot head: one bold rounded silhouette.
    rrect(362, 300, 662, 640, 118, STEEL, outline=9)
    ell(424, 356, 44, 26, (238, 246, 250))   # forehead highlight
    ell(618, 580, 26, 40, (186, 206, 220))   # cheek shade
    # Antenna with a star tip.
    line((512, 300), (512, 206), 14, INK)
    star4(512, 178, 42, GOLD)
    ell(512, 178, 11, 11, CORAL)
    # Visor: glowing teal band, two calm eyes, small smile.
    rrect(398, 386, 626, 526, 62, NAVY_D, outline=7)
    arc(466, 462, 34, 28, 195, 345, 13, TEAL)
    arc(558, 462, 34, 28, 195, 345, 13, TEAL)
    arc(512, 478, 30, 24, 30, 150, 10, TEAL)
    ell(430, 500, 20, 12, CORAL)
    ell(594, 500, 20, 12, CORAL)
    # Cheek vents and chin light.
    for i in range(3):
        line((424 + i * 26, 574), (424 + i * 26, 602), 9, TEAL_D)
        line((548 + i * 26, 574), (548 + i * 26, 602), 9, TEAL_D)
    ell(512, 592, 13, 13, GOLD, outline=4)
    # Headset: band over the top, ear cups, boom microphone.
    arc(512, 470, 176, 196, 180, 360, 22, CORAL)
    arc(512, 470, 176, 196, 180, 360, 12, ORANGE)
    rrect(322, 442, 388, 552, 28, CORAL, outline=7)
    rrect(636, 442, 702, 552, 28, CORAL, outline=7)
    ell(355, 497, 16, 26, GOLD)
    ell(669, 497, 16, 26, GOLD)
    arc(669, 540, 108, 96, 8, 96, 13, INK)
    ell(580, 628, 19, 19, CORAL, outline=5)
    ell(580, 628, 8, 8, CREAM)


def ground_and_ribbon():
    # Coral ribbon with the name, across the lower third.
    poly([(150, 664), (874, 664), (874, 816), (150, 816)], CORAL,
         outline=8)
    poly([(150, 664), (92, 696), (122, 740), (92, 784), (150, 816)],
         (204, 52, 56), outline=7)
    poly([(874, 664), (932, 696), (902, 740), (932, 784), (874, 816)],
         (204, 52, 56), outline=7)
    rect(150, 664, 874, 682, ORANGE)
    text(512, 692, "NIGHT SHIFT", 9, CREAM)
    # Second line inside the ribbon, clear of the patch ring.
    text(512, 768, "OPERATOR - EST 03:00", 4, CREAM)
    # Retro horizon stripes under the ribbon.
    bands = [(828, ORANGE), (848, GOLD), (868, TEAL)]
    for y, col in bands:
        rect(96, y, 928, y + 18, col)
    # Perspective grid at the very bottom of the patch.
    rect(96, 888, 928, 964, NAVY_D)
    for i in range(-6, 7):
        line((512 + i * 46, 888), (512 + i * 118, 964), 5, TEAL_D)
    for y in (912, 940):
        rect(96, y, 928, y + 5, TEAL_D)


def patch_ring():
    # Repaint the card outside the patch to clip scene spill,
    # by drawing the ring stack and corner wedges is complex;
    # instead: thick rings cover the rim, and spill was placed
    # inside R_PATCH. Verify by construction in render().
    ring(CX, CY, R_PATCH - 6, 26, ORANGE)
    ring(CX, CY, R_PATCH - 26, 7, INK)
    ring(CX, CY, R_PATCH + 8, 8, INK)
    # Cream stitch dashes around the orange ring.
    for i in range(56):
        a = math.radians(i * 360 / 56)
        x = CX + (R_PATCH - 6) * math.cos(a)
        y = CY + (R_PATCH - 6) * math.sin(a)
        dx = -math.sin(a) * 13
        dy = math.cos(a) * 13
        line((x - dx, y - dy), (x + dx, y + dy), 7, CREAM)


def clip_outside_patch():
    """Restore card colour outside the patch circle (scene spill
    from horizon bands / ribbon tails), preserving corner stripes
    by redrawing them afterwards in render()."""
    for yy in range(BH):
        y = yy / SS
        dy = y - CY
        if abs(dy) >= R_PATCH + 14:
            _span(yy, 0, BW - 1, CARD)
            continue
        dx = math.sqrt((R_PATCH + 14) ** 2 - dy * dy)
        _span(yy, 0, (CX - dx) * SS, CARD)
        _span(yy, (CX + dx) * SS, BW - 1, CARD)


def render():
    card()
    sky()
    ground_and_ribbon()
    operator()
    # Ribbon must sit over the operator's shoulders: redraw it.
    ground_and_ribbon()
    clip_outside_patch()
    # Corner stripes back on top of the clipped card.
    for i, col in enumerate((CORAL, ORANGE, GOLD, TEAL)):
        off = i * 34
        poly([(0, 150 - off), (150 - off, 0), (196 - off, 0),
              (0, 196 - off)], col)
        poly([(1024, 874 + off), (874 + off, 1024), (828 + off, 1024),
              (1024, 828 + off)], col)
    patch_ring()


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            acc = [0, 0, 0]
            for dy in range(SS):
                base = ((y * SS + dy) * BW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc[0] += buf[i]
                    acc[1] += buf[i + 1]
                    acc[2] += buf[i + 2]
            raw += bytes((acc[0] // 4, acc[1] // 4, acc[2] // 4))

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    assert len(png) <= 1024 * 1024, len(png)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    print(f"wrote {W}x{H} PNG, {len(png)} bytes to {path}")


def main():
    render()
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    write_png(out)


if __name__ == "__main__":
    main()
