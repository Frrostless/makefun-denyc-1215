#!/usr/bin/env python3
"""Deny Everything: a golden retriever, an exploded sofa, zero remorse.

Pure standard library only (no third-party imaging library): shapes are
rasterised by scanline spans at 2x supersampling, box-downsampled, and
encoded as a PNG by hand with zlib + struct.
"""
import math
import os
import struct
import sys
import zlib

S = 2                 # supersampling factor
W = H = 1024          # final size
IW, IH = W * S, H * S
px = bytearray(IW * IH * 3)

INK = (43, 36, 48)
WALL = (247, 231, 199)
WALL2 = (241, 218, 175)
FLOOR = (196, 120, 74)
FLOOR2 = (178, 104, 62)
RUG = (168, 62, 66)
RUG2 = (146, 50, 56)
SOFA = (31, 111, 120)
SOFA_L = (47, 138, 148)
SOFA_D = (22, 82, 92)
SOFA_XD = (14, 54, 64)
FLUFF = (255, 253, 247)
FLUFF_SH = (214, 220, 226)
GOLD = (232, 168, 76)
GOLD_L = (246, 196, 110)
GOLD_D = (196, 124, 48)
CREAM = (252, 236, 205)
NOSE = (52, 40, 44)
COLLAR = (196, 48, 56)
TAG = (250, 205, 80)


def span(y, x0, x1, c):
    if y < 0 or y >= IH:
        return
    x0 = max(0, int(x0)); x1 = min(IW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * IW + x0) * 3
    px[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)


def rect(x0, y0, x1, y1, c):
    for y in range(int(y0 * S), int(y1 * S) + 1):
        span(y, x0 * S, x1 * S, c)


def ellipse(cx, cy, rx, ry, c):
    for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
        t = ((yy / S) - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, (cx - dx) * S, (cx + dx) * S, c)


def rrect(x0, y0, x1, y1, r, c):
    for yy in range(int(y0 * S), int(y1 * S) + 1):
        y = yy / S
        if y < y0 + r:
            dy = (y0 + r) - y
        elif y > y1 - r:
            dy = y - (y1 - r)
        else:
            dy = 0
        inset = r - math.sqrt(max(0.0, r * r - dy * dy)) if dy else 0
        span(yy, (x0 + inset) * S, (x1 - inset) * S, c)


def poly(pts, c):
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S
        nodes = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(yy, nodes[i] * S, nodes[i + 1] * S, c)


def line(x1, y1, x2, y2, w, c):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * S))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, w / 2, c)


def polyline(pts, w, c):
    for a, b in zip(pts, pts[1:]):
        line(a[0], a[1], b[0], b[1], w, c)


def puff(cx, cy, r):
    ellipse(cx + r * 0.12, cy + r * 0.22, r, r * 0.82, FLUFF_SH)
    ellipse(cx, cy, r, r * 0.82, FLUFF)
    ellipse(cx - r * 0.45, cy + r * 0.18, r * 0.55, r * 0.45, FLUFF)
    ellipse(cx + r * 0.45, cy + r * 0.15, r * 0.6, r * 0.48, FLUFF)


def cloud(cx, cy, r, seed):
    for i in range(7):
        a = seed + i * 2.39996
        d = r * (0.25 + 0.55 * ((i * 37 % 10) / 10))
        puff(cx + math.cos(a) * d, cy + math.sin(a) * d * 0.55,
             r * (0.42 + 0.1 * (i % 3)))


# 5x7 bitmap font, only the glyphs the bubble needs
FONT = {
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'S': ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    'O': ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    'F': ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    'A': ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    'R': ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    'D': ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    '.': ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ' ': ["00000"] * 7,
}


def text(x, y, s, scale, c):
    for ch in s:
        g = FONT[ch]
        for row in range(7):
            for col in range(5):
                if g[row][col] == '1':
                    rect(x + col * scale, y + row * scale,
                         x + (col + 1) * scale - 1, y + (row + 1) * scale - 1, c)
        x += 6 * scale
    return x


def scene():
    # room
    rect(0, 0, W, 800, WALL)
    for i in range(9):                      # wallpaper stripes
        rect(40 + i * 120, 0, 78 + i * 120, 800, WALL2)
    rect(0, 800, W, H, FLOOR)
    for i in range(6):
        line(0, 838 + i * 36, W, 826 + i * 36, 4, FLOOR2)
    ellipse(512, 940, 470, 95, RUG)
    ellipse(512, 940, 400, 74, RUG2)
    ellipse(512, 940, 330, 55, RUG)
    # crooked picture, knocked by the blast
    poly([(78, 96), (300, 66), (322, 252), (100, 282)], INK)
    poly([(96, 112), (288, 86), (306, 238), (114, 264)], (150, 196, 210))
    ellipse(200, 150, 34, 34, TAG)
    poly([(110, 258), (190, 178), (250, 240), (300, 200), (304, 244)], SOFA)
    line(190, 66, 196, 20, 5, INK)

    # sofa back + cushions
    rrect(104, 344, 920, 730, 70, INK)
    rrect(114, 354, 910, 722, 62, SOFA_D)
    rrect(146, 388, 428, 648, 46, INK)
    rrect(154, 396, 420, 640, 40, SOFA_L)
    rrect(596, 388, 878, 648, 46, INK)
    rrect(604, 396, 870, 640, 40, SOFA_L)
    # the exploded middle: dark burst hole with jagged torn rim
    burst = [(512, 372), (566, 428), (636, 412), (612, 486), (668, 540),
             (596, 576), (622, 652), (540, 624), (512, 690), (470, 622),
             (392, 656), (420, 574), (350, 536), (412, 486), (386, 414),
             (458, 430)]
    poly(burst, SOFA_XD)
    # torn fabric flaps curling outward
    poly([(420, 430), (352, 372), (402, 500), (448, 470)], SOFA)
    poly([(604, 430), (678, 366), (626, 504), (578, 472)], SOFA)
    poly([(428, 610), (344, 668), (452, 668)], SOFA_D)
    poly([(596, 610), (686, 672), (572, 668)], SOFA_D)
    # stuffing erupting from the hole (behind the dog)
    cloud(420, 470, 95, 1.3)
    cloud(612, 460, 95, 4.1)
    cloud(512, 400, 80, 2.2)

    # seat + arms
    rrect(104, 648, 920, 856, 46, INK)
    rrect(114, 656, 910, 848, 40, SOFA)
    rrect(140, 668, 446, 792, 36, INK)
    rrect(148, 676, 438, 784, 30, SOFA_L)
    rrect(578, 668, 884, 792, 36, INK)
    rrect(586, 676, 876, 784, 30, SOFA_L)
    # ripped seat seam, stuffing spilling over the front edge
    poly([(446, 700), (512, 668), (578, 700), (548, 800), (512, 762),
          (476, 800)], SOFA_XD)
    rrect(56, 512, 224, 852, 58, INK)
    rrect(66, 522, 214, 844, 50, SOFA)
    ellipse(140, 548, 66, 40, SOFA_L)
    rrect(800, 512, 968, 852, 58, INK)
    rrect(810, 522, 958, 844, 50, SOFA)
    ellipse(884, 548, 66, 40, SOFA_L)
    rect(150, 852, 186, 896, INK)
    rect(838, 852, 874, 896, INK)

    # fluff drifts on the seat, either side of the throne
    cloud(268, 700, 105, 0.6)
    cloud(756, 696, 105, 3.4)
    cloud(196, 596, 62, 5.0)
    cloud(832, 590, 62, 1.9)
    # ripped seams on both back cushions, stuffing escaping sideways
    poly([(392, 430), (428, 470), (398, 510), (434, 552), (404, 600),
          (446, 622), (420, 640), (372, 600), (396, 548), (362, 500),
          (392, 462), (362, 428)], SOFA_XD)
    poly([(632, 430), (596, 470), (626, 510), (590, 552), (620, 600),
          (578, 622), (604, 640), (652, 600), (628, 548), (662, 500),
          (632, 462), (662, 428)], SOFA_XD)
    cloud(392, 530, 66, 2.6)
    cloud(634, 530, 66, 5.9)
    # visible rips on the outer cushions too: this sofa lost everywhere
    poly([(212, 452), (262, 492), (226, 532), (278, 574), (240, 614),
          (292, 630), (252, 644), (196, 596), (228, 548), (188, 500),
          (222, 472), (190, 448)], SOFA_XD)
    poly([(812, 452), (762, 492), (798, 532), (746, 574), (784, 614),
          (732, 630), (772, 644), (828, 596), (796, 548), (836, 500),
          (802, 472), (834, 448)], SOFA_XD)
    cloud(238, 548, 58, 1.4)
    cloud(788, 548, 58, 4.4)
    # torn seat-front flaps hanging open
    poly([(196, 792), (268, 792), (232, 852)], SOFA_D)
    poly([(756, 792), (828, 792), (792, 852)], SOFA_D)
    puff(232, 806, 26)
    puff(792, 806, 26)

    # ---- the accused, enthroned in the wreckage ----
    # tail, wagging with total innocence
    polyline([(632, 826), (724, 852), (806, 838), (856, 786)], 62, INK)
    polyline([(632, 826), (724, 852), (806, 838), (856, 786)], 48, GOLD)
    ellipse(858, 780, 40, 34, INK)
    ellipse(858, 778, 34, 28, GOLD_L)
    # haunches + body
    ellipse(378, 792, 104, 92, INK)
    ellipse(646, 792, 104, 92, INK)
    ellipse(382, 788, 96, 85, GOLD)
    ellipse(642, 788, 96, 85, GOLD)
    ellipse(512, 656, 168, 212, INK)
    ellipse(512, 652, 158, 203, GOLD)
    ellipse(512, 690, 104, 158, CREAM)          # chest bib
    poly([(448, 560), (512, 640), (576, 560), (560, 700), (512, 760),
          (464, 700)], CREAM)
    # front legs, planted like pillars of innocence
    for x0 in (436, 532):
        rrect(x0 - 6, 692, x0 + 62, 884, 26, INK)
        rrect(x0, 698, x0 + 56, 878, 22, GOLD)
        ellipse(x0 + 28, 884, 46, 30, INK)
        ellipse(x0 + 28, 880, 40, 25, GOLD_L)
        line(x0 + 12, 862, x0 + 12, 892, 5, GOLD_D)
        line(x0 + 44, 862, x0 + 44, 892, 5, GOLD_D)
    # ears first (behind head), long and floppy
    poly([(402, 300), (330, 330), (316, 500), (352, 586), (420, 560),
          (436, 400)], INK)
    poly([(404, 312), (344, 340), (332, 492), (360, 566), (412, 544),
          (424, 404)], GOLD_D)
    poly([(622, 300), (694, 330), (708, 500), (672, 586), (604, 560),
          (588, 400)], INK)
    poly([(620, 312), (680, 340), (692, 492), (664, 566), (612, 544),
          (600, 404)], GOLD_D)
    # head
    ellipse(512, 392, 162, 148, INK)
    ellipse(512, 388, 153, 140, GOLD)
    ellipse(512, 340, 118, 92, GOLD_L)
    # forehead tuft, slightly exploded
    poly([(466, 272), (492, 232), (508, 262), (532, 228), (546, 260),
          (568, 240), (560, 284), (512, 266)], GOLD)
    # muzzle
    ellipse(512, 468, 96, 68, INK)
    ellipse(512, 464, 89, 62, CREAM)
    ellipse(512, 436, 40, 27, NOSE)
    ellipse(498, 426, 13, 8, (140, 120, 124))
    line(512, 460, 512, 486, 6, INK)
    # the smirk: one corner up, total denial
    polyline([(512, 486), (486, 500), (458, 498)], 7, INK)
    polyline([(512, 486), (540, 502), (574, 490)], 7, INK)
    # deadpan half-lidded eyes, gaze sliding sideways
    for cx in (446, 578):
        ellipse(cx, 392, 34, 30, INK)
        ellipse(cx, 394, 28, 24, FLUFF)
        ellipse(cx - 13, 398, 13, 15, INK)       # pupils look away, left
        ellipse(cx - 17, 392, 4, 5, FLUFF)
        poly([(cx - 36, 372), (cx + 36, 372), (cx + 30, 392),
              (cx - 30, 392)], GOLD)             # heavy lids
        line(cx - 34, 388, cx + 34, 388, 7, INK)
    # innocent raised brows
    polyline([(410, 338), (446, 324), (482, 336)], 9, GOLD_D)
    polyline([(542, 336), (578, 324), (614, 338)], 9, GOLD_D)
    # collar + tag (a respectable citizen)
    poly([(428, 524), (596, 524), (588, 562), (436, 562)], COLLAR)
    ellipse(512, 578, 21, 21, INK)
    ellipse(512, 578, 16, 16, TAG)
    # evidence: fluff on head, ear, nose, paw
    puff(452, 262, 30)
    puff(668, 430, 26)
    puff(548, 452, 17)
    puff(466, 856, 24)
    puff(360, 540, 22)

    # foreground fluff mound he is sitting in + floor drifts
    cloud(512, 908, 128, 2.8)
    cloud(300, 912, 104, 0.2)
    cloud(730, 914, 108, 4.7)
    cloud(140, 934, 78, 1.1)
    cloud(892, 936, 80, 5.6)
    # front paws planted on top of the fluff, unbothered
    for cx in (464, 560):
        ellipse(cx, 884, 48, 31, INK)
        ellipse(cx, 880, 42, 26, GOLD_L)
        line(cx - 14, 862, cx - 14, 894, 5, GOLD_D)
        line(cx + 14, 862, cx + 14, 894, 5, GOLD_D)
    puff(512, 928, 42)
    # airborne stuffing, still settling
    for (x, y, r) in [(238, 300, 34), (150, 430, 26), (876, 300, 30),
                      (928, 452, 24), (330, 176, 22), (700, 150, 20),
                      (96, 640, 28), (940, 660, 26), (262, 512, 20),
                      (770, 508, 20)]:
        puff(x, y, r)
    # speech bubble: the official statement
    poly([(664, 196), (600, 292), (714, 214)], INK)
    poly([(670, 192), (618, 276), (708, 208)], FLUFF)
    rrect(552, 40, 986, 214, 44, INK)
    rrect(560, 48, 978, 206, 38, FLUFF)
    text(652, 72, "THE SOFA", 6, INK)
    text(574, 132, "STARTED IT.", 6, INK)


def encode(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        top = (2 * y) * IW * 3
        bot = (2 * y + 1) * IW * 3
        for x in range(W):
            i = top + 6 * x
            j = bot + 6 * x
            raw += bytes(((px[i] + px[i + 3] + px[j] + px[j + 3]) >> 2,
                          (px[i + 1] + px[i + 4] + px[j + 1] + px[j + 4]) >> 2,
                          (px[i + 2] + px[i + 5] + px[j + 2] + px[j + 5]) >> 2))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    scene()
    if len(sys.argv) > 1:
        out = sys.argv[1]
    elif os.path.isdir("/output") and os.access("/output", os.W_OK):
        out = "/output/entry.png"
    else:
        out = "entry.png"
    n = encode(out)
    print(f"wrote {out} {W}x{H} {n} bytes")


if __name__ == "__main__":
    main()
