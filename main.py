#!/usr/bin/env python3
"""Night Shift Miso: a very tired cat cashier at 3 a.m.

One square picture, pure standard library. A hand-written PNG encoder
(zlib + struct) and scanline drawing primitives, rendered at 2x and
downsampled for anti-aliasing. The joke in one glance: a small orange
tabby in a tiny uniform and name tag, half asleep behind the till,
scanning a tin of fish for a yawning mouse customer while the clock
says three and the neon sign still says OPEN.
"""
import math
import os
import struct
import zlib

SS = 2
W = H = 1024
SW, SH = W * SS, H * SS

# palette -------------------------------------------------------------
INK = (43, 36, 52)
WALL_T = (24, 42, 74)
WALL_B = (38, 74, 96)
TEAL = (24, 140, 140)
TEAL_D = (16, 104, 112)
TEAL_L = (64, 184, 178)
MINT = (168, 240, 216)
CREAM = (255, 243, 214)
WOOD = (214, 150, 88)
WOOD_D = (176, 112, 62)
WOOD_L = (240, 188, 122)
CAT = (244, 164, 76)
CAT_L = (252, 200, 128)
CAT_D = (208, 116, 48)
PINK = (248, 140, 160)
PINK_D = (226, 92, 124)
NEON = (255, 110, 180)
NEON_C = (110, 230, 255)
RED = (228, 70, 70)
YELLOW = (255, 206, 74)
WHITE = (255, 255, 255)
GREY = (150, 156, 172)
GREY_D = (96, 102, 122)
GREY_L = (205, 210, 224)
SKY = (16, 26, 58)
SKY_L = (34, 52, 98)
GLASS = (150, 224, 238)
GLASS_D = (96, 190, 216)
GREEN = (96, 196, 120)
PURPLE = (150, 110, 220)
BLUE = (80, 140, 240)
ORANGE = (250, 140, 60)
BROWN = (120, 76, 48)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(SW * SH * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        if x1 < x0:
            return
        i = (y * SW + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def _blend_span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW - 1, x1)
        ia = 1.0 - alpha
        for x in range(x0, x1 + 1):
            i = (y * SW + x) * 3
            self.buf[i] = int(self.buf[i] * ia + color[0] * alpha)
            self.buf[i + 1] = int(self.buf[i + 1] * ia + color[1] * alpha)
            self.buf[i + 2] = int(self.buf[i + 2] * ia + color[2] * alpha)

    def rect(self, x, y, w, h, color):
        x0, x1 = int(x * SS), int((x + w) * SS) - 1
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color, alpha=None):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            x0, x1 = int((cx - dx) * SS), int((cx + dx) * SS)
            if alpha is None:
                self._span(yy, x0, x1, color)
            else:
                self._blend_span(yy, x0, x1, color, alpha)

    def circle(self, cx, cy, r, color, alpha=None):
        self.ellipse(cx, cy, r, r, color, alpha)

    def rrect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def poly(self, pts, color):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), color)

    def line(self, x1, y1, x2, y2, w, color):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, color)

    def arc(self, cx, cy, rx, ry, a0, a1, w, color):
        steps = max(8, int(abs(a1 - a0) * 60))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], w, color)
            prev = p


FONT = {
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    " ": ["00000"] * 7,
}


def text(c, s, x, y, scale, color):
    cx = x
    for ch in s:
        glyph = FONT.get(ch, FONT[" "])
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == "1":
                    c.rect(cx + col * scale, y + row * scale, scale, scale, color)
        cx += 6 * scale
    return cx - x


def text_w(s, scale):
    return len(s) * 6 * scale - scale


def snack(c, x, y, w, h, body, stripe):
    c.rrect(x, y, w, h, 7, body)
    c.rect(x, y + h * 0.38, w, h * 0.24, stripe)
    c.circle(x + w / 2, y + h * 0.5, min(w, h) * 0.16, WHITE)
    c.rect(x + 3, y + 3, w - 6, 5, mix(body, WHITE, 0.45))


def can(c, x, y, w, h, body):
    c.rrect(x, y, w, h, 5, body)
    c.rect(x + 2, y + 2, w - 4, 6, GREY_L)
    c.rect(x, y + h * 0.45, w, h * 0.2, WHITE)
    c.rect(x + 4, y + 10, 5, h - 18, mix(body, WHITE, 0.5))


def bottle(c, x, y, w, h, body):
    c.rrect(x, y + h * 0.28, w, h * 0.72, 7, body)
    c.rect(x + w * 0.32, y + 8, w * 0.36, h * 0.24, body)
    c.rect(x + w * 0.28, y, w * 0.44, 10, RED)
    c.rect(x + 4, y + h * 0.5, w - 8, h * 0.22, CREAM)


def draw(c):
    # ---- room: night wall, warm ceiling glow -----------------------
    for yy in range(0, 1024, 4):
        c.rect(0, yy, 1024, 4, mix(WALL_T, WALL_B, yy / 1024))
    # wall tiles hint
    for x in range(0, 1025, 128):
        c.rect(x, 0, 2, 700, mix(WALL_B, WHITE, 0.08))
    c.rect(0, 0, 1024, 64, (18, 32, 58))
    c.rect(0, 64, 1024, 8, TEAL_D)
    for lx in (250, 512, 774):
        c.line(lx, 0, lx, 52, 6, INK)
        c.poly([(lx - 52, 92), (lx + 52, 92), (lx + 26, 50), (lx - 26, 50)], TEAL_D)
        c.ellipse(lx, 96, 34, 12, YELLOW)
        c.ellipse(lx, 150, 150, 90, YELLOW, alpha=0.10)
        c.ellipse(lx, 140, 95, 58, YELLOW, alpha=0.10)

    # ---- fridge (left), glowing drinks -----------------------------
    c.rrect(34, 150, 204, 528, 18, GREY_D)
    c.rrect(48, 190, 176, 466, 12, GLASS_D)
    for yy in range(190, 656, 6):
        c.rect(48, yy, 176, 6, mix(GLASS, GLASS_D, (yy - 190) / 466))
    c.rrect(48, 150, 176, 34, 10, TEAL)
    c.circle(84, 167, 10, WHITE)
    c.rect(104, 160, 92, 6, MINT)
    c.rect(104, 171, 64, 6, MINT)
    drink_cols = [RED, ORANGE, GREEN, BLUE, PURPLE, PINK_D, YELLOW, TEAL_L]
    for shelf in range(4):
        sy = 300 + shelf * 92
        for i in range(4):
            col = drink_cols[(shelf * 4 + i) % len(drink_cols)]
            if (shelf + i) % 3 == 0:
                bottle(c, 62 + i * 42, sy - 72, 30, 72, col)
            else:
                can(c, 64 + i * 42, sy - 58, 28, 58, col)
        c.rect(54, sy, 164, 8, WHITE)
        c.rect(54, sy + 8, 164, 4, GLASS_D)
    c.rect(214, 300, 8, 190, GREY_L)          # door handle
    c.ellipse(120, 430, 130, 240, NEON_C, alpha=0.10)

    # ---- snack shelves (centre back) -------------------------------
    c.rrect(262, 168, 500, 360, 14, (30, 58, 84))
    snack_cols = [(RED, YELLOW), (ORANGE, CREAM), (GREEN, YELLOW),
                  (PURPLE, PINK), (BLUE, MINT), (PINK_D, CREAM),
                  (YELLOW, RED), (TEAL_L, CREAM)]
    for shelf in range(3):
        sy = 282 + shelf * 112
        for i in range(7):
            body, stripe = snack_cols[(shelf * 3 + i) % len(snack_cols)]
            snack(c, 282 + i * 66, sy - 82, 54, 82, body, stripe)
        c.rect(272, sy, 480, 12, WOOD)
        c.rect(272, sy + 12, 480, 6, WOOD_D)
    # price dots row
    for i in range(7):
        c.circle(309 + i * 66, 548, 9, YELLOW)
        c.circle(309 + i * 66, 548, 4, ORANGE)

    # ---- window (right): moon, stars, OPEN neon --------------------
    c.rrect(786, 150, 204, 378, 16, INK)
    c.rrect(798, 162, 180, 354, 10, SKY)
    for yy in range(162, 516, 6):
        c.rect(798, yy, 180, 6, mix(SKY_L, SKY, (yy - 162) / 354))
    stars = [(824, 196), (872, 182), (946, 200), (830, 262), (958, 286),
             (906, 244), (852, 330), (940, 360), (820, 420), (962, 452)]
    for sx, sy in stars:
        c.circle(sx, sy, 4, CREAM)
        c.line(sx - 9, sy, sx + 9, sy, 3, mix(CREAM, SKY, 0.4))
        c.line(sx, sy - 9, sx, sy + 9, 3, mix(CREAM, SKY, 0.4))
    c.circle(922, 222, 34, CREAM)             # crescent moon
    c.circle(940, 210, 30, SKY_L)
    c.rect(884, 162, 8, 354, INK)
    c.rect(798, 330, 180, 8, INK)
    # neon OPEN sign hanging in the window
    c.line(838, 338, 838, 362, 4, GREY)
    c.line(938, 338, 938, 362, 4, GREY)
    c.rrect(816, 362, 144, 62, 14, (24, 20, 44))
    c.rrect(822, 368, 132, 50, 10, (36, 26, 66))
    ow = text_w("OPEN", 5)
    text(c, "OPEN", 888 - ow / 2 + 3, 380, 5, NEON_C)
    text(c, "OPEN", 888 - ow / 2, 377, 5, NEON)
    c.ellipse(888, 393, 105, 52, NEON, alpha=0.12)
    # sleepy streetlamp dot outside
    c.circle(838, 470, 10, YELLOW)
    c.ellipse(838, 470, 34, 34, YELLOW, alpha=0.18)

    # ---- clock: exactly 3 a.m. --------------------------------------
    c.circle(512, 118, 56, INK)
    c.circle(512, 118, 48, CREAM)
    for k in range(12):
        a = k * math.pi / 6
        r1 = 38 if k % 3 else 34
        c.line(512 + r1 * math.cos(a), 118 + r1 * math.sin(a),
               512 + 43 * math.cos(a), 118 + 43 * math.sin(a), 5, INK)
    c.line(512, 118, 512, 84, 8, INK)         # minute hand up
    c.line(512, 118, 540, 118, 10, RED)       # hour hand on 3
    c.circle(512, 118, 7, INK)

    # ---- cat body behind the counter --------------------------------
    # tail curling up beside the till, tip twitching
    c.arc(330, 640, 66, 120, math.pi * 0.95, math.pi * 1.75, 34, CAT)
    c.arc(330, 640, 66, 120, math.pi * 1.55, math.pi * 1.75, 36, CAT_D)
    # torso in uniform vest
    c.ellipse(512, 700, 185, 190, TEAL_D)
    c.ellipse(512, 690, 165, 175, TEAL)
    c.poly([(452, 540), (572, 540), (512, 700)], CREAM)   # shirt front
    c.poly([(452, 540), (512, 700), (470, 712), (428, 560)], TEAL_D)
    c.poly([(572, 540), (512, 700), (554, 712), (596, 560)], TEAL_D)
    for by in (612, 652, 692):                # buttons
        c.circle(512, by, 7, YELLOW)
    # name tag: MISO
    c.rrect(556, 596, 96, 40, 8, WHITE)
    c.rrect(556, 596, 96, 40, 8, WHITE)
    c.rect(556, 596, 96, 5, RED)
    tw = text_w("MISO", 4)
    text(c, "MISO", 604 - tw / 2, 608, 4, INK)
    c.circle(566, 606, 4, YELLOW)

    # ---- cat head ----------------------------------------------------
    # ears
    c.poly([(382, 392), (402, 252), (486, 330)], CAT)
    c.poly([(642, 392), (622, 252), (538, 330)], CAT)
    c.poly([(404, 362), (414, 292), (458, 334)], PINK)
    c.poly([(620, 362), (610, 292), (566, 334)], PINK)
    c.ellipse(512, 442, 178, 156, CAT)
    c.ellipse(512, 470, 150, 128, CAT_L)
    # tabby stripes on forehead and cheeks
    for sx, sy, ex, ey in ((470, 302, 466, 344), (512, 294, 512, 340),
                           (554, 302, 558, 344), (352, 440, 396, 452),
                           (672, 440, 628, 452), (360, 486, 400, 490),
                           (664, 486, 624, 490)):
        c.line(sx, sy, ex, ey, 13, CAT_D)
    # muzzle
    c.ellipse(512, 522, 92, 62, CREAM)
    c.ellipse(468, 512, 46, 38, WHITE)
    c.ellipse(556, 512, 46, 38, WHITE)
    # tiny uniform cap, tilted, ears poking past it
    c.ellipse(512, 318, 118, 62, TEAL_D)
    c.ellipse(512, 306, 104, 52, TEAL)
    c.ellipse(512, 348, 132, 26, TEAL_D)      # brim
    c.ellipse(512, 342, 132, 22, TEAL_L)
    c.circle(512, 306, 17, CREAM)             # paw badge on cap
    for px, py in ((498, 288), (512, 282), (526, 288)):
        c.circle(px, py, 7, CREAM)
    # sleepy half-lidded eyes, glancing sideways at the scanner
    for ex in (440, 584):
        c.ellipse(ex, 448, 42, 40, WHITE)
        c.ellipse(ex + 14, 456, 20, 26, INK)  # pupils dragged right
        c.circle(ex + 20, 446, 7, WHITE)
        c.ellipse(ex, 424, 46, 30, CAT)       # heavy eyelid
        c.arc(ex, 448, 42, 38, math.pi * 1.08, math.pi * 1.92, 8, INK)
        c.line(ex - 40, 492, ex - 22, 500, 6, CAT_D)   # eye bags
        c.line(ex + 40, 492, ex + 22, 500, 6, CAT_D)
    # brows raised in weary resignation
    c.arc(440, 404, 40, 22, math.pi * 1.15, math.pi * 1.8, 8, CAT_D)
    c.arc(584, 404, 40, 22, math.pi * 1.2, math.pi * 1.85, 8, CAT_D)
    # nose + flat tired mouth, one fang
    c.poly([(492, 500), (532, 500), (512, 522)], PINK_D)
    c.line(512, 522, 512, 536, 6, INK)
    c.arc(488, 532, 26, 16, math.pi * 0.15, math.pi * 0.85, 7, INK)
    c.arc(536, 532, 26, 16, math.pi * 0.15, math.pi * 0.85, 7, INK)
    c.poly([(540, 544), (554, 544), (547, 566)], WHITE)
    # blush + whiskers
    c.ellipse(392, 516, 30, 16, PINK, alpha=0.55)
    c.ellipse(632, 516, 30, 16, PINK, alpha=0.55)
    for wy, tilt in ((500, -14), (522, 0), (544, 14)):
        c.line(430, wy, 322, wy + tilt, 5, WHITE)
        c.line(594, wy, 702, wy + tilt, 5, WHITE)
    # floating Zzz
    text(c, "Z", 700, 300, 6, NEON_C)
    text(c, "Z", 742, 252, 8, NEON_C)
    text(c, "Z", 798, 192, 11, MINT)

    # ---- counter -----------------------------------------------------
    c.poly([(0, 712), (1024, 712), (1024, 772), (0, 772)], WOOD_L)
    c.rect(0, 758, 1024, 16, WOOD_D)
    c.rect(0, 774, 1024, 250, TEAL_D)
    c.rect(0, 774, 1024, 26, TEAL)
    c.rect(0, 800, 1024, 8, YELLOW)
    for px in (70, 330, 590, 850):            # front panels
        c.rrect(px, 838, 210, 150, 14, mix(TEAL_D, INK, 0.25))
        c.rrect(px + 12, 850, 186, 126, 10, TEAL_D)
    # paw logo on the counter front
    c.ellipse(512, 916, 40, 32, MINT)
    for px, py in ((462, 876), (496, 862), (530, 862), (562, 876)):
        c.ellipse(px, py, 15, 20, MINT)
    c.ellipse(512, 740, 330, 26, INK, alpha=0.14)   # soft shadow under cat

    # ---- till (left on counter) --------------------------------------
    c.rrect(120, 612, 196, 104, 14, GREY_D)
    c.rrect(132, 624, 172, 80, 10, GREY)
    for r in range(3):
        for col in range(5):
            c.rrect(146 + col * 32, 638 + r * 22, 24, 15, 4,
                    [MINT, CREAM, PINK, YELLOW, NEON_C][(r + col) % 5])
    c.rect(196, 560, 16, 56, GREY_D)          # screen neck
    c.rrect(128, 452, 196, 118, 14, INK)
    c.rrect(140, 464, 172, 94, 10, (24, 66, 66))
    tw = text_w("3.00", 9)
    text(c, "3.00", 226 - tw / 2, 492, 9, MINT)
    c.rect(156, 478, 60, 7, TEAL_L)
    c.rect(156, 492, 42, 7, TEAL_L)
    # receipt curling out, very long night
    c.poly([(292, 470), (330, 462), (352, 560), (318, 640), (292, 560)], WHITE)
    for i in range(6):
        c.line(304 + i * 3, 492 + i * 24, 330 + i * 3, 488 + i * 24, 5, GREY_L)

    # ---- cat arms: coffee in one paw, scanner in the other ----------
    # left arm down to coffee mug
    c.line(392, 620, 330, 700, 52, CAT)
    c.line(392, 620, 356, 668, 56, TEAL_D)    # sleeve
    c.ellipse(322, 706, 34, 26, CAT_L)        # paw
    for tx in (302, 322, 342):
        c.line(tx, 692, tx, 706, 5, CAT_D)
    # mug with steam
    c.rrect(238, 664, 74, 58, 10, RED)
    c.arc(320, 693, 22, 20, -math.pi / 2, math.pi / 2, 10, RED)
    c.ellipse(275, 668, 34, 9, BROWN)
    c.circle(275, 694, 13, CREAM)             # paw print on mug
    for px, py in ((260, 680), (275, 676), (290, 680)):
        c.circle(px, py, 5, CREAM)
    for sx in (256, 282):
        c.arc(sx, 636, 12, 22, math.pi * 0.4, math.pi * 1.5, 6,
              mix(WHITE, WALL_B, 0.35))
    # right arm stretched out with the scanner gun
    c.line(632, 616, 742, 664, 52, CAT)
    c.line(632, 616, 676, 636, 56, TEAL_D)    # sleeve
    c.ellipse(748, 668, 36, 27, CAT_L)        # paw gripping scanner
    # scanner gun
    c.poly([(726, 612), (800, 600), (812, 640), (742, 656)], INK)
    c.poly([(742, 656), (776, 650), (786, 706), (756, 712)], GREY_D)
    c.rrect(788, 606, 26, 34, 6, RED)
    c.circle(752, 626, 9, YELLOW)
    for tx in (730, 750, 770):
        c.line(tx, 652, tx - 2, 668, 5, CAT_D)
    # red scan beam onto the fish tin
    c.poly([(814, 624), (872, 700), (796, 712)], RED)
    c.ellipse(834, 706, 52, 14, RED, alpha=0.45)
    for bx, by in ((792, 668), (876, 660), (862, 726)):   # beep sparkles
        c.line(bx - 14, by, bx + 14, by, 6, YELLOW)
        c.line(bx, by - 14, bx, by + 14, 6, YELLOW)
    # the tin of fish being scanned
    can(c, 800, 664, 66, 52, BLUE)
    c.ellipse(833, 692, 20, 11, CREAM)        # little fish label
    c.poly([(848, 692), (862, 682), (862, 702)], CREAM)
    c.circle(824, 690, 3, INK)
    for i in range(5):                        # barcode it can barely reach
        c.rect(806 + i * 7, 700, 3 if i % 2 else 5, 12, INK)

    # ---- mouse customer, in pyjamas, paying with one coin -----------
    mx, my = 932, 716                          # feet on the counter
    c.ellipse(mx, my - 52, 44, 54, GREY)      # body
    c.ellipse(mx, my - 44, 30, 40, GREY_L)    # belly / pyjama front
    for sy in (my - 78, my - 58, my - 38):    # pyjama stripes
        c.line(mx - 34, sy, mx + 34, sy, 7, BLUE)
    c.circle(mx - 30, my - 128, 24, GREY)      # ears
    c.circle(mx + 30, my - 128, 24, GREY)
    c.circle(mx - 30, my - 128, 13, PINK)
    c.circle(mx + 30, my - 128, 13, PINK)
    c.ellipse(mx, my - 112, 42, 38, GREY)      # head
    c.ellipse(mx - 26, my - 96, 24, 17, GREY_L)  # snout toward cat
    c.circle(mx - 48, my - 100, 7, PINK_D)     # nose
    c.arc(mx - 8, my - 122, 15, 12, math.pi * 0.1, math.pi * 0.9, 6, INK)  # closed eye
    c.ellipse(mx - 30, my - 84, 12, 15, INK)   # big yawn
    c.ellipse(mx - 30, my - 78, 8, 7, PINK)
    for wy in (-108, -98):                     # whiskers
        c.line(mx - 44, my + wy + 8, mx - 78, my + wy, 4, WHITE)
    c.poly([(mx - 6, my - 148), (mx + 44, my - 158), (mx + 58, my - 118),
            (mx + 16, my - 132)], BLUE)        # nightcap flopping over
    c.circle(mx + 60, my - 114, 11, YELLOW)
    c.line(mx - 30, my - 66, mx - 72, my - 52, 20, GREY)   # arm offering coin
    c.circle(mx - 82, my - 50, 17, YELLOW)
    c.circle(mx - 82, my - 50, 11, ORANGE)
    c.ellipse(mx - 24, my - 2, 20, 9, PINK)    # feet
    c.ellipse(mx + 24, my - 2, 20, 9, PINK)
    c.arc(mx + 40, my - 20, 34, 44, math.pi * 1.1, math.pi * 1.9, 7, PINK)  # tail
    text(c, "Z", mx + 34, my - 196, 5, NEON_C)

    # ---- counter clutter: bell, candy jar, tip jar ------------------
    c.ellipse(96, 714, 34, 10, GREY_D)         # service bell
    c.ellipse(96, 700, 28, 20, GREY_L)
    c.circle(96, 678, 8, RED)
    c.rrect(392, 640, 62, 76, 12, mix(GLASS, WHITE, 0.35))  # candy jar
    for cx, cy, col in ((410, 668, RED), (432, 660, YELLOW), (420, 690, GREEN),
                        (442, 686, PURPLE), (406, 700, PINK_D), (434, 706, BLUE)):
        c.circle(cx, cy, 11, col)
    c.rrect(386, 628, 74, 16, 7, RED)
    c.rrect(560, 656, 54, 60, 10, mix(GLASS, WHITE, 0.4))   # tip jar
    c.circle(578, 700, 12, YELLOW)
    c.circle(598, 706, 10, ORANGE)
    c.circle(588, 686, 9, YELLOW)
    c.rect(566, 664, 42, 6, WHITE)
    # a second snack waiting its turn
    snack(c, 640, 656, 48, 60, PURPLE, PINK)

    polish(c)


def polish(c):
    """Second pass after inspecting render 1: un-bury the clock, free the
    name tag from the sleeve, shrink the till readout, declutter the
    scanner / fish tin / mouse coin, and keep the Zzz out of the window."""
    # repaint the top band (render 1 had a black strip over it):
    # two lamps only, so the 3 a.m. clock owns the centre
    for yy in range(0, 116, 4):
        c.rect(0, yy, 1024, 4, mix(WALL_T, WALL_B, yy / 1024))
    c.rect(0, 0, 1024, 64, (18, 32, 58))
    c.rect(0, 64, 1024, 8, TEAL_D)
    for lx in (250, 774):
        c.line(lx, 0, lx, 52, 6, INK)
        c.poly([(lx - 52, 92), (lx + 52, 92), (lx + 26, 50), (lx - 26, 50)], TEAL_D)
        c.ellipse(lx, 96, 34, 12, YELLOW)
        c.ellipse(lx, 140, 130, 76, YELLOW, alpha=0.10)
    c.circle(512, 118, 56, INK)
    c.circle(512, 118, 48, CREAM)
    for k in range(12):
        a = k * math.pi / 6
        r1 = 38 if k % 3 else 34
        c.line(512 + r1 * math.cos(a), 118 + r1 * math.sin(a),
               512 + 43 * math.cos(a), 118 + 43 * math.sin(a), 5, INK)
    c.line(512, 118, 512, 84, 8, INK)
    c.line(512, 118, 540, 118, 10, RED)
    c.circle(512, 118, 7, INK)

    # repaint the window clean, then smaller Zzz drifting from the ear
    c.rrect(786, 150, 204, 378, 16, INK)
    for yy in range(162, 516, 6):
        c.rect(798, yy, 180, 6, mix(SKY_L, SKY, (yy - 162) / 354))
    for sx, sy in ((824, 196), (872, 182), (946, 200), (830, 262),
                   (958, 286), (906, 244), (852, 330), (940, 360)):
        c.circle(sx, sy, 4, CREAM)
        c.line(sx - 9, sy, sx + 9, sy, 3, mix(CREAM, SKY, 0.4))
        c.line(sx, sy - 9, sx, sy + 9, 3, mix(CREAM, SKY, 0.4))
    c.circle(922, 222, 34, CREAM)
    c.circle(940, 210, 30, SKY_L)
    c.rect(884, 162, 8, 354, INK)
    c.rect(798, 330, 180, 8, INK)
    c.line(838, 338, 838, 362, 4, GREY)
    c.line(938, 338, 938, 362, 4, GREY)
    c.rrect(816, 362, 144, 62, 14, (24, 20, 44))
    c.rrect(822, 368, 132, 50, 10, (36, 26, 66))
    ow = text_w("OPEN", 5)
    text(c, "OPEN", 888 - ow / 2 + 3, 380, 5, NEON_C)
    text(c, "OPEN", 888 - ow / 2, 377, 5, NEON)
    c.ellipse(888, 393, 105, 52, NEON, alpha=0.12)
    c.circle(838, 470, 10, YELLOW)
    c.ellipse(838, 470, 34, 34, YELLOW, alpha=0.18)
    c.rect(688, 288, 76, 52, (30, 58, 84))     # erase stray Z on shelf edge
    c.rect(688, 282, 76, 12, WOOD)
    snack(c, 612, 200, 54, 82, YELLOW, RED)    # snacks the old Zzz sat on
    snack(c, 678, 200, 54, 82, TEAL_L, CREAM)
    c.rect(602, 282, 160, 12, WOOD)
    text(c, "Z", 664, 128, 6, NEON_C)          # Zzz in clear dark wall
    text(c, "Z", 712, 88, 8, MINT)

    # taller ears poking past the cap, cap redrawn over their bases
    c.poly([(368, 404), (384, 232), (484, 324)], CAT)
    c.poly([(656, 404), (640, 232), (540, 324)], CAT)
    c.poly([(394, 366), (402, 282), (456, 330)], PINK)
    c.poly([(630, 366), (622, 282), (568, 330)], PINK)
    c.ellipse(512, 318, 118, 62, TEAL_D)
    c.ellipse(512, 306, 104, 52, TEAL)
    c.ellipse(512, 348, 132, 26, TEAL_D)
    c.ellipse(512, 342, 132, 22, TEAL_L)
    c.circle(512, 306, 17, CREAM)
    for px, py in ((498, 288), (512, 282), (526, 288)):
        c.circle(px, py, 7, CREAM)

    # till readout fits its screen; receipt stops being a bedsheet
    c.rrect(140, 464, 172, 94, 10, (24, 66, 66))
    c.rect(156, 480, 56, 7, TEAL_L)
    text(c, "3.", 168, 500, 6, MINT)
    for zx in (248, 286):                      # hand-drawn zeros
        c.ellipse(zx, 521, 15, 21, MINT)
        c.ellipse(zx, 521, 8, 14, (24, 66, 66))
    c.poly([(288, 572), (356, 572), (356, 716), (288, 716)], TEAL_D)
    c.rect(288, 612, 34, 104, GREY_D)
    c.rect(0, 712, 420, 46, WOOD_L)
    c.rect(0, 758, 420, 16, WOOD_D)
    c.ellipse(96, 714, 34, 10, GREY_D)         # bell back on the counter
    c.ellipse(96, 700, 28, 20, GREY_L)
    c.circle(96, 678, 8, RED)
    c.rrect(238, 664, 74, 58, 10, RED)         # mug back too
    c.arc(320, 693, 22, 20, -math.pi / 2, math.pi / 2, 10, RED)
    c.ellipse(275, 668, 34, 9, BROWN)
    c.circle(275, 694, 13, CREAM)
    for px, py in ((260, 680), (275, 676), (290, 680)):
        c.circle(px, py, 5, CREAM)

    # name tag moves to centre chest where no sleeve can eat it
    c.rect(548, 588, 112, 54, TEAL_D)
    c.rrect(458, 640, 100, 42, 8, WHITE)
    c.rect(458, 640, 100, 6, RED)
    tw = text_w("MISO", 4)
    text(c, "MISO", 508 - tw / 2, 653, 4, INK)
    c.circle(468, 650, 4, YELLOW)

    # declutter the scan: bigger scanner, tin left, coin clear of it
    c.rect(696, 566, 196, 146, WALL_B)
    for yy in range(566, 712, 6):
        c.rect(696, yy, 196, 6, mix(WALL_T, WALL_B, yy / 1024))
    c.rect(696, 712, 196, 46, WOOD_L)
    c.rect(696, 758, 196, 16, WOOD_D)
    snack(c, 640, 656, 48, 60, PURPLE, PINK)   # waiting snack, restored
    c.line(632, 616, 736, 658, 52, CAT)
    c.line(632, 616, 674, 634, 56, TEAL_D)
    c.poly([(712, 596), (796, 582), (810, 630), (730, 648)], INK)
    c.poly([(730, 648), (768, 640), (780, 704), (746, 710)], GREY_D)
    c.rrect(788, 588, 28, 40, 6, RED)
    c.circle(740, 616, 10, YELLOW)
    c.ellipse(736, 636, 37, 27, CAT_L)         # paw gripping the scanner
    for tx in (718, 738, 758):
        c.line(tx, 620, tx - 2, 640, 5, CAT_D)
    c.rect(0, 718, 1024, 40, WOOD_L)           # even counter-top strip
    c.ellipse(512, 736, 340, 18, INK, alpha=0.12)
    c.poly([(816, 608), (858, 688), (788, 700)], RED)   # beam
    c.ellipse(822, 700, 46, 13, RED, alpha=0.45)
    can(c, 788, 656, 68, 60, BLUE)             # fish tin under the beam
    c.ellipse(822, 684, 21, 12, CREAM)
    c.poly([(838, 684), (852, 673), (852, 695)], CREAM)
    c.circle(812, 682, 3, INK)
    for i in range(5):
        c.rect(796 + i * 7, 698, 3 if i % 2 else 5, 13, INK)
    for bx, by in ((782, 636), (868, 644), (862, 722)):
        c.line(bx - 13, by, bx + 13, by, 6, YELLOW)
        c.line(bx, by - 13, bx, by + 13, 6, YELLOW)
    c.line(902, 650, 876, 662, 20, GREY)       # mouse arm, coin clear
    c.circle(868, 664, 16, YELLOW)
    c.circle(868, 664, 10, ORANGE)

    # counter front: three even panels, paw logo on the middle one
    c.rect(0, 826, 1024, 198, TEAL_D)
    for px in (70, 412, 754):
        c.rrect(px, 846, 200, 148, 14, mix(TEAL_D, INK, 0.25))
        c.rrect(px + 12, 858, 176, 124, 10, TEAL_D)
    c.ellipse(512, 936, 38, 30, MINT)
    for px, py in ((464, 898), (496, 884), (528, 884), (560, 898)):
        c.ellipse(px, py, 14, 19, MINT)


def save_png(c, path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * SW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += c.buf[i]
                    g += c.buf[i + 1]
                    b += c.buf[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return out

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    c = Canvas()
    draw(c)
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    size = save_png(c, out)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
