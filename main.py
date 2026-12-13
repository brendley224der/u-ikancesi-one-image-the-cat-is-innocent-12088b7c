#!/usr/bin/env python3
"""One Image: The Cat Is Innocent -- "The Pink Pawprint Alibi".

Pure-stdlib flat-vector renderer (2x supersampled, zlib/struct PNG writer).
Writes a 1024x1024 PNG to /output/entry.png.

The gag: a big orange tabby sits statue-still with eyes serenely closed and
front paws primly together, bathed in a saintly halo of light -- while a
trail of hot-pink pawprints marches from a tipped-over paint pot straight
to the cat, whose one front paw is still dripping pink and whose white
chest bears a perfect pink pawprint stamp. No words; the clue solves it.
"""
import math
import os
import struct
import sys
import zlib

S = 2
W = H = 1024
CW, CH = W * S, H * S
buf = bytearray(CW * CH * 3)

INK = (38, 32, 54)          # outline
WALL = (253, 238, 205)      # warm cream
WALL_D = (246, 220, 172)
FLOOR = (64, 145, 150)      # teal boards
FLOOR_D = (50, 122, 128)
RUG = (255, 251, 240)
RUG_RING = (240, 178, 84)
ORANGE = (245, 146, 52)
ORANGE_D = (214, 104, 32)
CREAM = (255, 244, 224)
PINK = (236, 64, 140)       # the paint: hot pink, unmissable
PINK_D = (199, 36, 112)
NOSE = (240, 110, 130)
HALO = (255, 214, 110)
POT = (70, 90, 170)
POT_D = (48, 64, 128)
METAL = (196, 205, 218)


def span(y, x0, x1, col, alpha=255):
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    if alpha >= 255:
        row = bytes(col) * (x1 - x0 + 1)
        buf[i:i + len(row)] = row
    else:
        a = alpha / 255.0
        r, g, b = col
        for x in range(x0, x1 + 1):
            j = (y * CW + x) * 3
            buf[j] = int(buf[j] * (1 - a) + r * a)
            buf[j + 1] = int(buf[j + 1] * (1 - a) + g * a)
            buf[j + 2] = int(buf[j + 2] * (1 - a) + b * a)


def rect(x, y, w, h, col, alpha=255):
    y0, y1 = int(y * S), int((y + h) * S) - 1
    x0, x1 = int(x * S), int((x + w) * S) - 1
    for yy in range(y0, y1 + 1):
        span(yy, x0, x1, col, alpha)


def ellipse(cx, cy, rx, ry, col, alpha=255):
    y0, y1 = int((cy - ry) * S), int((cy + ry) * S)
    for yy in range(y0, y1 + 1):
        t = ((yy / S) - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, int((cx - dx) * S), int((cx + dx) * S), col, alpha)


def ellipse_rot(cx, cy, rx, ry, ang, col, alpha=255):
    """Rotated ellipse via bounding-box scan (small shapes only)."""
    ca, sa = math.cos(ang), math.sin(ang)
    ext = math.sqrt(rx * rx + ry * ry)
    x0, x1 = int((cx - ext) * S), int((cx + ext) * S)
    y0, y1 = int((cy - ext) * S), int((cy + ext) * S)
    for yy in range(max(0, y0), min(CH - 1, y1) + 1):
        py = yy / S - cy
        run_start = None
        for xx in range(max(0, x0), min(CW - 1, x1) + 1):
            px = xx / S - cx
            u = (px * ca + py * sa) / rx
            v = (-px * sa + py * ca) / ry
            inside = u * u + v * v <= 1.0
            if inside and run_start is None:
                run_start = xx
            elif not inside and run_start is not None:
                span(yy, run_start, xx - 1, col, alpha)
                run_start = None
        if run_start is not None:
            span(yy, run_start, min(CW - 1, x1), col, alpha)


def polygon(pts, col, alpha=255):
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys) * S), int(max(ys) * S)
    n = len(pts)
    for yy in range(y0, y1 + 1):
        py = yy / S
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= py < y2p) or (y2p <= py < y1p):
                xs.append(x1 + (py - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, int(xs[i] * S), int(xs[i + 1] * S), col, alpha)


def disc(cx, cy, r, col, alpha=255):
    ellipse(cx, cy, r, r, col, alpha)


def thick_line(x1, y1, x2, y2, w, col, alpha=255):
    length = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(length * S / 2))
    for i in range(steps + 1):
        t = i / steps
        disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col, alpha)


def bezier(p0, p1, p2, p3, w, col, alpha=255):
    prev = p0
    for i in range(1, 81):
        t = i / 80
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        thick_line(prev[0], prev[1], x, y, w, col, alpha)
        prev = (x, y)


def arc(cx, cy, rx, ry, a0, a1, w, col, alpha=255):
    steps = 60
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            thick_line(prev[0], prev[1], p[0], p[1], w, col, alpha)
        prev = p


def outlined_ellipse(cx, cy, rx, ry, col, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, col)


def pawprint(cx, cy, scale, ang, col):
    """One clear pawprint: big pad + four toes, rotated by ang (radians)."""
    ca, sa = math.cos(ang), math.sin(ang)

    def place(dx, dy, rx, ry):
        ellipse_rot(cx + dx * ca - dy * sa, cy + dx * sa + dy * ca,
                    rx, ry, ang, col)

    place(0, 10 * scale, 17 * scale, 14 * scale)          # main pad
    for dx, dy in ((-20, -8), (-7, -15), (7, -15), (20, -8)):
        place(dx * scale, dy * scale, 6.5 * scale, 8.5 * scale)


def draw():
    # ---- room -------------------------------------------------------------
    rect(0, 0, W, 700, WALL)
    rect(0, 700, W, H - 700, FLOOR)
    rect(0, 688, W, 14, WALL_D)                            # skirting
    for i in range(6):                                     # floor boards
        y = 736 + i * 52
        rect(0, y, W, 5, FLOOR_D)
    # crooked framed fish picture on the left wall, pink pawprint stamped on it
    pcx, pcy, pang = 208, 318, -0.13
    pca, psa = math.cos(pang), math.sin(pang)

    def pcorn(dx, dy):
        return (pcx + dx * pca - dy * psa, pcy + dx * psa + dy * pca)

    disc(pcx + 6, 168, 9, INK)                             # nail
    thick_line(pcx + 6, 168, pcx - 118, 222, 5, INK)       # hanging wire
    thick_line(pcx + 6, 168, pcx + 132, 196, 5, INK)
    polygon([pcorn(-158, -118), pcorn(158, -118), pcorn(158, 118),
             pcorn(-158, 118)], INK)
    polygon([pcorn(-146, -106), pcorn(146, -106), pcorn(146, 106),
             pcorn(-146, 106)], (176, 108, 58))
    polygon([pcorn(-126, -86), pcorn(126, -86), pcorn(126, 86),
             pcorn(-126, 86)], (214, 238, 240))
    # the fish in the picture
    fx, fy = pcorn(-12, 6)
    ellipse_rot(fx, fy, 74, 36, pang, (96, 165, 205))
    polygon([pcorn(52, 6), pcorn(104, -34), pcorn(104, 46)], (96, 165, 205))
    ex, ey = pcorn(-56, -8)
    disc(ex, ey, 7, INK)
    arc(fx - 34, fy, 20, 30, -1.1, 1.1, 6, (64, 128, 172))
    pawprint(pcx + 34, pcy + 18, 1.5, pang, PINK)          # the stamp

    # saintly halo glow behind the cat's head
    ellipse(640, 330, 300, 300, HALO, alpha=70)
    ellipse(640, 330, 225, 225, HALO, alpha=80)
    # round rug under the cat
    ellipse(640, 905, 360, 92, RUG_RING)
    ellipse(640, 905, 330, 80, RUG)

    # ---- tipped paint pot, bottom-left (lying on its side) ----------------
    # paint spill puddle first
    ellipse(255, 912, 185, 44, PINK)
    ellipse(345, 884, 85, 28, PINK)
    ellipse(140, 888, 70, 24, PINK)
    for dx, dy, r in ((428, 922, 12), (72, 938, 10), (380, 946, 8)):
        disc(dx, dy, r, PINK)
    # pot body on its side: back at left, open mouth facing right
    polygon([(78, 772), (212, 788), (212, 884), (78, 900)], INK)
    polygon([(86, 780), (204, 794), (204, 878), (86, 892)], POT)
    polygon([(122, 784), (166, 789), (166, 883), (122, 888)], CREAM)  # label
    pawprint(144, 836, 0.66, math.pi / 2, PINK)            # label paw, sideways
    ellipse(84, 836, 20, 64, INK)                          # pot back
    ellipse(84, 836, 13, 56, POT_D)
    ellipse(212, 836, 30, 56, INK)                         # open mouth rim
    ellipse(212, 836, 22, 47, METAL)
    ellipse(214, 838, 16, 39, PINK)                        # paint inside
    # paint pouring out of the mouth into the puddle
    bezier((222, 856), (268, 866), (286, 884), (322, 898), 34, PINK)
    bezier((218, 824), (250, 832), (262, 850), (288, 868), 16, PINK)
    # wire handle flopped onto the floor
    arc(150, 912, 74, 30, math.pi * 0.05, math.pi * 0.95, 7, METAL)

    # ---- the cat (big, centre-right, statue-calm) --------------------------
    cx = 655
    # tail curled around the right side, tip dipped in pink
    bezier((cx + 185, 880), (cx + 320, 880), (cx + 330, 740), (cx + 258, 700),
           62, INK)
    bezier((cx + 185, 880), (cx + 320, 880), (cx + 330, 740), (cx + 258, 700),
           48, ORANGE)
    bezier((cx + 306, 748), (cx + 306, 720), (cx + 286, 702), (cx + 262, 700),
           44, PINK)                                       # pink-dipped tip
    for tx, ty in ((cx + 300, 812), (cx + 312, 772)):
        thick_line(tx - 20, ty, tx + 20, ty - 8, 13, ORANGE_D)

    # haunches
    outlined_ellipse(cx - 168, 838, 105, 92, ORANGE)
    outlined_ellipse(cx + 168, 838, 105, 92, ORANGE)
    # body (pear)
    ellipse(cx, 705, 168, 215, INK)
    ellipse(cx, 705, 160, 207, ORANGE)
    # white chest bib
    ellipse(cx, 700, 92, 150, CREAM)
    # body stripes
    for sx, sy, ln in ((-138, 620, 52), (138, 620, 52),
                       (-148, 700, 48), (148, 700, 48)):
        thick_line(cx + sx - ln // 2, sy, cx + sx + ln // 2, sy + 10, 15,
                   ORANGE_D)
    # THE stamp: perfect pink pawprint on the white chest
    pawprint(cx, 632, 1.55, -0.12, PINK)

    # hind paws peeking out
    outlined_ellipse(cx - 190, 922, 58, 30, CREAM)
    outlined_ellipse(cx + 190, 922, 58, 30, CREAM)
    for sgn in (-1, 1):
        for off in (-24, 0, 24):
            thick_line(cx + sgn * 190 + off, 906, cx + sgn * 190 + off, 924,
                       6, INK)

    # front legs, primly together; the left one is pink to the wrist
    outlined_ellipse(cx - 46, 828, 40, 92, ORANGE)
    outlined_ellipse(cx + 46, 828, 40, 92, ORANGE)
    ellipse(cx - 46, 878, 40, 46, PINK)                    # dipped leg
    outlined_ellipse(cx - 46, 918, 46, 30, PINK)           # pink paw
    outlined_ellipse(cx + 46, 918, 46, 30, CREAM)          # clean paw
    disc(cx - 46, 958, 9, PINK)                            # one last drip
    thick_line(cx - 46, 940, cx - 46, 954, 9, PINK)

    # pawprint trail across the foreground: puddle -> rug -> pink paw
    for px, py, sc, ang in ((418, 948, 1.3, 1.25), (548, 968, 1.3, 1.35)):
        pawprint(px, py, sc, ang, PINK)

    # ears
    for sgn in (-1, 1):
        polygon([(cx + sgn * 78, 300), (cx + sgn * 168, 128),
                 (cx + sgn * 196, 322)], INK)
        polygon([(cx + sgn * 90, 292), (cx + sgn * 162, 158),
                 (cx + sgn * 182, 306)], ORANGE)
        polygon([(cx + sgn * 112, 282), (cx + sgn * 156, 196),
                 (cx + sgn * 168, 288)], NOSE)
    # head
    outlined_ellipse(cx, 372, 205, 172, ORANGE, ow=8)
    # forehead stripes
    for off in (-56, 0, 56):
        thick_line(cx + off, 222, cx + off, 272, 16, ORANGE_D)
    for sgn in (-1, 1):                                    # cheek stripes
        thick_line(cx + sgn * 168, 400, cx + sgn * 122, 412, 14, ORANGE_D)
        thick_line(cx + sgn * 162, 448, cx + sgn * 120, 452, 14, ORANGE_D)
    # white muzzle
    ellipse(cx, 452, 104, 66, CREAM)
    # serenely closed eyes (calm arcs) + raised innocent brows
    for sgn in (-1, 1):
        arc(cx + sgn * 88, 378, 42, 30, math.pi * 0.12, math.pi * 0.88,
            13, INK)
        arc(cx + sgn * 88, 330, 40, 24, math.pi * 1.15, math.pi * 1.85,
            9, ORANGE_D)
    # nose + tiny smug smile
    polygon([(cx - 20, 434), (cx + 20, 434), (cx, 458)], NOSE)
    arc(cx - 24, 458, 26, 20, math.pi * 0.05, math.pi * 0.95, 9, INK)
    arc(cx + 24, 458, 26, 20, math.pi * 0.05, math.pi * 0.95, 9, INK)
    # blush of pure innocence
    ellipse(cx - 148, 452, 34, 20, NOSE, alpha=110)
    ellipse(cx + 148, 452, 34, 20, NOSE, alpha=110)
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in ((-16, -14), (4, 0), (24, 14)):
            thick_line(cx + sgn * 78, 448 + dy, cx + sgn * 218,
                       448 + dy + tilt, 6, INK)
    # halo ring floating above the ears
    arc(cx, 118, 96, 26, 0, math.pi * 2, 17, INK)
    arc(cx, 118, 96, 26, 0, math.pi * 2, 10, HALO)


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        row = bytearray(W * 3)
        base0 = (2 * y) * CW * 3
        base1 = (2 * y + 1) * CW * 3
        for x in range(W):
            i0 = base0 + 2 * x * 3
            i1 = base1 + 2 * x * 3
            for c in range(3):
                row[x * 3 + c] = (buf[i0 + c] + buf[i0 + 3 + c] +
                                  buf[i1 + c] + buf[i1 + 3 + c]) // 4
        raw += row

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    size = write_png(out)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
