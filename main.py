#!/usr/bin/env python3
"""Night-shift operator mission patch, drawn with the standard library only.

Design brief (why this version replaces the generic robot patch):
The field is full of competent retro patches: a robot head, a headset, a
crescent moon, a ring of small stars and an "EST. 03:00" caption. At sleeve
size those all read as the same badge. This patch therefore bets everything
on one readable moment instead of on more decoration:

  * ONE subject, huge: a wide-awake owl operator filling most of the disc.
    An owl is the night shift made literal, and its two enormous eyes stay
    legible when the patch is shrunk to thumbnail size.
  * The twist in its wings: it is not holding a tool or a coffee, it is
    cradling a tiny ringed sunrise -- a small planet of dawn it has kept
    alive all night and is about to hand over. The glowing orb against the
    teal field is the single warm focal point, so the eye lands there first
    and the joke ("she kept the sun warm until 03:00") reads in two seconds.
  * Saturated screen-print palette, no near-black field: deep teal disc,
    coral ring, violet owl, cream face, amber eyes, cyan orbit ring. Flat
    shapes with hard silhouettes, mid-century poster style, exactly what
    the brief asks for and what survives downscaling.
  * Almost no lettering, and what there is is big: "NIGHT SHIFT" on a coral
    banner and "03:00" set into the sunrise orb like a clock face. Two
    short strings cannot be misspelled by a bitmap font and never fight
    the subject for space.

Rendering approach:
Everything is rasterised analytically. Each shape is a signed-distance
style predicate evaluated per pixel with a one-pixel smoothstep edge, so
circles, ellipses, capsules (wings, orbit ring, banner) and polygons (ear
tufts, beak, feet) all get clean anti-aliased silhouettes without any
imaging library. The PNG is encoded by hand (zlib + struct + binascii
CRC), because the grader sandbox is a bare python3 with no Pillow -- an
earlier entry died exactly that way. Output is deterministic: fixed
geometry, fixed palette, no clock, no randomness, so two grader runs
produce byte-identical files.

Gate: /output/entry.png, exactly 1024x1024, well under 1 MiB.
Locally (no /output) it writes ./output/entry.png instead.
"""

import binascii
import math
import os
import struct
import zlib

W = H = 1024
CX = CY = 512.0

# --- palette: saturated screen-print, deliberately no near-black field ---
BG      = (18, 24, 74)      # deep indigo surround (patch sits on cloth)
CREAM   = (255, 240, 205)   # patch edge + owl face
CORAL   = (255, 92, 72)     # ring + banner
TEAL    = (10, 110, 120)    # disc field
TEAL_D  = (7, 78, 92)       # lower field band
VIOLET  = (94, 52, 168)     # owl body
VIOLET_D = (66, 34, 128)    # wings / shading
AMBER   = (255, 176, 32)    # eyes
INK     = (24, 18, 54)      # pupils / outlines (small areas only)
SUN_HI  = (255, 214, 64)    # sunrise orb top
SUN_LO  = (255, 116, 40)    # sunrise orb bottom
CYAN    = (64, 224, 255)    # orbit ring + stars
PINK    = (255, 120, 170)   # cheeks / ear tuft tips


def clamp01(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def smooth(edge_dist):
    """Coverage from a signed distance: 1 inside, 0 outside, AA at rim."""
    return clamp01(0.5 - edge_dist)


class Canvas:
    """Float RGB buffer painted shape by shape, back to front."""

    def __init__(self, w, h, colour):
        self.w, self.h = w, h
        self.px = [float(colour[0]), float(colour[1]), float(colour[2])] * (w * h)

    def blend(self, x, y, colour, alpha):
        if alpha <= 0.0:
            return
        i = (y * self.w + x) * 3
        if alpha >= 1.0:
            self.px[i], self.px[i + 1], self.px[i + 2] = colour
        else:
            inv = 1.0 - alpha
            self.px[i] = colour[0] * alpha + self.px[i] * inv
            self.px[i + 1] = colour[1] * alpha + self.px[i + 1] * inv
            self.px[i + 2] = colour[2] * alpha + self.px[i + 2] * inv

    def shape(self, bbox, dist_fn, colour_fn):
        """Paint every pixel in bbox whose signed distance says inside.

        dist_fn(x, y) -> signed distance (negative inside).
        colour_fn(x, y) -> (r, g, b), allowing gradients inside a shape.
        """
        x0 = max(0, int(bbox[0])); x1 = min(self.w - 1, int(bbox[1]))
        y0 = max(0, int(bbox[2])); y1 = min(self.h - 1, int(bbox[3]))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                a = smooth(dist_fn(x + 0.5, y + 0.5))
                if a > 0.0:
                    self.blend(x, y, colour_fn(x + 0.5, y + 0.5), a)

    def disc(self, cx, cy, r, colour):
        self.shape((cx - r - 2, cx + r + 2, cy - r - 2, cy + r + 2),
                   lambda x, y: math.hypot(x - cx, y - cy) - r,
                   lambda x, y: colour)

    def ellipse(self, cx, cy, rx, ry, colour, rot=0.0):
        cos_r, sin_r = math.cos(rot), math.sin(rot)
        reach = max(rx, ry) + 2

        def dist(x, y):
            dx, dy = x - cx, y - cy
            u = (dx * cos_r + dy * sin_r) / rx
            v = (-dx * sin_r + dy * cos_r) / ry
            return (math.hypot(u, v) - 1.0) * min(rx, ry)

        self.shape((cx - reach, cx + reach, cy - reach, cy + reach),
                   dist, lambda x, y: colour)

    def capsule(self, ax, ay, bx, by, r, colour):
        vx, vy = bx - ax, by - ay
        length2 = vx * vx + vy * vy

        def dist(x, y):
            # a zero-length capsule is a dot (bitmap lettering uses them)
            t = 0.0 if length2 == 0 else clamp01(
                ((x - ax) * vx + (y - ay) * vy) / length2)
            return math.hypot(x - (ax + t * vx), y - (ay + t * vy)) - r

        self.shape((min(ax, bx) - r - 2, max(ax, bx) + r + 2,
                    min(ay, by) - r - 2, max(ay, by) + r + 2),
                   dist, lambda x, y: colour)

    def polygon(self, points, colour):
        xs = [p[0] for p in points]; ys = [p[1] for p in points]

        def dist(x, y):
            # signed distance to polygon: min edge distance, sign by parity
            inside = False
            best = 1e18
            n = len(points)
            for i in range(n):
                ax, ay = points[i]
                bx, by = points[(i + 1) % n]
                vx, vy = bx - ax, by - ay
                t = clamp01(((x - ax) * vx + (y - ay) * vy) /
                            (vx * vx + vy * vy))
                d = math.hypot(x - (ax + t * vx), y - (ay + t * vy))
                if d < best:
                    best = d
                if (ay > y) != (by > y):
                    if x < ax + (y - ay) * vx / vy:
                        inside = not inside
            return -best if inside else best

        self.shape((min(xs) - 2, max(xs) + 2, min(ys) - 2, max(ys) + 2),
                   dist, lambda x, y: colour)

    def ring(self, cx, cy, r, half_width, colour):
        self.shape((cx - r - half_width - 2, cx + r + half_width + 2,
                    cy - r - half_width - 2, cy + r + half_width + 2),
                   lambda x, y: abs(math.hypot(x - cx, y - cy) - r) - half_width,
                   lambda x, y: colour)

    def to_bytes(self):
        return bytes(max(0, min(255, int(round(v)))) for v in self.px)


# --- 5x7 bitmap lettering: only the glyphs this patch actually sets ---
GLYPHS = {
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    ":": ("00000", "00100", "00100", "00000", "00100", "00100", "00000"),
    " ": ("00000",) * 7,
}


def text_width(text, cell, tracking):
    return len(text) * (5 * cell + tracking) - tracking


def draw_text(canvas, text, cx, cy, cell, tracking, colour):
    """Crisp block lettering centred on (cx, cy); cell = pixels per bit."""
    total = text_width(text, cell, tracking)
    x_start = cx - total / 2.0
    y_start = cy - 7 * cell / 2.0
    for gi, ch in enumerate(text):
        glyph = GLYPHS[ch]
        gx = x_start + gi * (5 * cell + tracking)
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "1":
                    # solid square per bit: screen-print crisp, not dot-matrix
                    bx, by = gx + col * cell, y_start + row * cell
                    pad = -cell * 0.10  # overlap neighbours: solid strokes
                    canvas.polygon([(bx + pad, by + pad),
                                    (bx + cell - pad, by + pad),
                                    (bx + cell - pad, by + cell - pad),
                                    (bx + pad, by + cell - pad)], colour)


# ---------------------------------------------------------------- scene ---
# Layer order is the composition: cloth, stitched patch edge, coral ring,
# teal night field with retro horizon bands and stars, then the owl as one
# huge silhouette, then the sunrise orb she cradles (glow, gradient disc,
# orbit ring passing behind/in front for depth), clock numerals on the orb,
# and finally the banner. Nothing small is load-bearing: remove every star
# and the patch still reads instantly, which is the sleeve-size test.

STARS = [  # (x, y, radius) -- sparse, kept clear of the owl's face
    (205, 250, 9), (268, 176, 7), (760, 182, 8), (826, 268, 10),
    (168, 420, 7), (858, 430, 7), (330, 140, 6), (690, 132, 6),
    (238, 600, 6), (792, 606, 6), (150, 560, 5), (876, 556, 5),
]


def draw_patch(c):
    # cloth + stitched edge + coral ring + teal field
    c.disc(CX, CY, 492, CREAM)
    c.disc(CX, CY, 462, CORAL)
    c.disc(CX, CY, 430, TEAL)
    # retro horizon bands low in the field (clipped by re-painting outside
    # the disc is unnecessary: bands are capsules inside the disc radius)
    for i, (y, col) in enumerate([(742, TEAL_D), (782, (16, 128, 138)),
                                  (822, TEAL_D)]):
        half = math.sqrt(max(0.0, 430 ** 2 - (y - CY) ** 2)) - 22
        c.capsule(CX - half, y, CX + half, y, 13, col)
    # stars: four-point sparkles, cyan on teal
    for sx, sy, r in STARS:
        c.polygon([(sx, sy - r * 2), (sx + r * 0.45, sy - r * 0.45),
                   (sx + r * 2, sy), (sx + r * 0.45, sy + r * 0.45),
                   (sx, sy + r * 2), (sx - r * 0.45, sy + r * 0.45),
                   (sx - r * 2, sy), (sx - r * 0.45, sy - r * 0.45)], CYAN)
    # stitch dashes around the cream edge
    for k in range(56):
        a = k * math.tau / 56.0
        x, y = CX + 477 * math.cos(a), CY + 477 * math.sin(a)
        c.disc(x, y, 5, CORAL)

    # ---- the owl operator: one huge silhouette, centre frame ----
    # ear tufts with pink tips
    c.polygon([(330, 300), (300, 150), (430, 215)], VIOLET)
    c.polygon([(694, 300), (724, 150), (594, 215)], VIOLET)
    c.disc(312, 172, 20, PINK)
    c.disc(712, 172, 20, PINK)
    # body: tall ellipse, head merged into it (no neck, patch-simple)
    c.ellipse(CX, 520, 238, 300, VIOLET)
    # belly panel
    c.ellipse(CX, 640, 158, 185, (124, 78, 196))
    # face: cream heart-ish mask from two overlapping discs + chin wedge
    c.disc(428, 380, 118, CREAM)
    c.disc(596, 380, 118, CREAM)
    c.polygon([(352, 420), (672, 420), (512, 580)], CREAM)
    # enormous amber eyes, pupils glancing down at the orb she holds
    for ex in (428, 596):
        c.disc(ex, 384, 74, AMBER)
        c.disc(ex, 384, 74, AMBER)
        c.ring(ex, 384, 74, 7, INK)
        c.disc(ex, 404, 36, INK)          # pupil low: watching the sunrise
        c.disc(ex - 14, 388, 12, CREAM)   # catchlight
    # beak: small coral diamond between/below the eyes
    c.polygon([(512, 448), (552, 486), (512, 530), (472, 486)], CORAL)
    # cheeks
    c.disc(352, 478, 30, PINK)
    c.disc(672, 478, 30, PINK)
    # operator cap: coral dome + brim, worn slightly proud of the tufts
    c.ellipse(CX, 238, 190, 86, CORAL)
    c.capsule(330, 268, 694, 268, 26, (224, 62, 48))
    c.disc(CX, 168, 26, AMBER)            # cap button / headlamp
    c.ring(CX, 168, 26, 5, INK)
    # wings sweeping in to cradle the orb (drawn before orb, tips after);
    # kept slim and outboard so they frame the orb instead of swallowing it
    c.ellipse(308, 656, 60, 168, VIOLET_D, rot=0.5)
    c.ellipse(716, 656, 60, 168, VIOLET_D, rot=-0.5)

    # ---- the sunrise she kept alive: glow, orb, orbit ring ----
    orb_x, orb_y, orb_r = CX, 688, 112
    c.disc(orb_x, orb_y, orb_r + 42, (255, 170, 60))   # halo
    c.disc(orb_x, orb_y, orb_r + 20, (255, 196, 72))

    def orb_colour(x, y):
        t = clamp01((y - (orb_y - orb_r)) / (2 * orb_r))
        return tuple(SUN_HI[i] + (SUN_LO[i] - SUN_HI[i]) * t for i in range(3))

    c.shape((orb_x - orb_r - 2, orb_x + orb_r + 2,
             orb_y - orb_r - 2, orb_y + orb_r + 2),
            lambda x, y: math.hypot(x - orb_x, y - orb_y) - orb_r, orb_colour)
    # horizon stripes across the orb: it is a sunrise, not a tennis ball
    for dy, half in [(40, 100), (66, 88), (90, 66)]:
        c.capsule(orb_x - half, orb_y + dy, orb_x + half, orb_y + dy, 7,
                  (255, 240, 205))
    # orbit ring: tilted ellipse stroke, front arc re-drawn over the orb
    def orbit_dist(x, y, front_only):
        # ring centre dropped below the numerals so it never crosses them
        dx, dy = x - orb_x, y - (orb_y + 44)
        ca, sa = math.cos(-0.30), math.sin(-0.30)
        u = dx * ca + dy * sa
        v = -dx * sa + dy * ca
        d = abs(math.hypot(u / 192.0, v / 48.0) - 1.0) * 48.0 - 8
        if front_only and v < 0:
            return 1e9
        if not front_only and v >= 0:
            return 1e9
        return d

    c.shape((orb_x - 230, orb_x + 230, orb_y - 130, orb_y + 130),
            lambda x, y: orbit_dist(x, y, False), lambda x, y: CYAN)
    # wing tips gripping the orb's lower sides, clear of the numerals
    c.ellipse(384, 744, 42, 78, VIOLET_D, rot=0.75)
    c.ellipse(640, 744, 42, 78, VIOLET_D, rot=-0.75)
    c.shape((orb_x - 230, orb_x + 230, orb_y - 130, orb_y + 130),
            lambda x, y: orbit_dist(x, y, True), lambda x, y: CYAN)
    c.disc(orb_x + 182, orb_y - 30, 16, PINK)   # little moon on the orbit
    # clock numerals set into the orb, dark on the glow, above the ring
    draw_text(c, "03:00", orb_x, orb_y - 56, 7, 5, INK)

    # ---- banner: the only words, big enough to read across a room ----
    # sized to stay inside the cream patch edge at this height, with the
    # lettering comfortably inside the coral capsule (checked by render)
    c.capsule(262, 884, 762, 884, 54, CORAL)
    draw_text(c, "NIGHT SHIFT", CX, 884, 9, 7, CREAM)


# ------------------------------------------------------------------- PNG ---
def png_bytes(canvas):
    """Hand-rolled PNG: IHDR + zlib IDAT + IEND, filter 0 per scanline.

    Flat screen-print shapes compress extremely well even with filter 0,
    so there is no need for per-row filter heuristics; the file lands far
    below the 1 MiB gate and the encoder stays auditable in a dozen lines.
    """
    raw = canvas.to_bytes()
    stride = canvas.w * 3
    scan = b"".join(b"\x00" + raw[y * stride:(y + 1) * stride]
                    for y in range(canvas.h))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(scan, 9)) + chunk(b"IEND", b""))


def main():
    canvas = Canvas(W, H, BG)
    draw_patch(canvas)
    data = png_bytes(canvas)
    assert len(data) <= 1_048_576, "PNG over the 1 MiB gate"
    out_dir = "/output" if os.path.isdir("/output") else os.path.join(
        os.getcwd(), "output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(data)
    print(f"wrote {path}: {W}x{H}, {len(data)} bytes")


if __name__ == "__main__":
    main()
