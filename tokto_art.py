#!/usr/bin/python3
"""Tokto JDM pixel-art screensaver: the artwork (PIL + numpy, no display needed).

Everything is drawn once, at art-pixel size, into named sprites that tokto_scene.py
packs into one texture atlas. Two kinds of sprites:
  * body  : premultiplied RGBA, drawn with normal blending and tinted by the mood
  * light : RGB with alpha 0, drawn additively (windows, neon, lamps, stepped halos)
No Japanese characters anywhere: signs are shapes, colour bands, pictos, a few latin words.
No blur on screen: halos are posterised into flat steps.
"""
import math
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

H0 = 240           # canvas height in art pixels (screens show the bottom rows)
HORIZ = 150        # city base row
WALL = 146         # top of the expressway wall
ASPH = 154         # first asphalt row
LANES = (176, 191, 206)  # wheel-bottom row of each lane, far to near
EDGE = 212         # near edge line of the expressway
GROUND = 222       # pavement of the near street
RAIL = 134         # top of the rail viaduct deck (trains run on it)
SEED = 8634

CREAM = (0xff, 0xf1, 0xe6)
CYAN = (0x00, 0xf0, 0xff)
VIOLET = (0x8a, 0x5c, 0xff)
LAV = (0xb7, 0x9c, 0xff)
PEACH = (0xff, 0xa3, 0x6c)
CORAL = (0xff, 0x5e, 0x5b)
YELLOW = (0xff, 0xd3, 0x6e)
BLUE = (0x7a, 0xa2, 0xff)
GREEN = (0x7e, 0xe0, 0xa5)
RED = (0xe2, 0x30, 0x2a)       # torii / lanterns / tower: scene colour, not UI
NEONS = (CYAN, VIOLET, LAV, PEACH, CORAL, YELLOW, CYAN, LAV)
WARM = (255, 236, 170)

BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def scale(c, k):
    return tuple(max(0, min(255, int(round(v * k)))) for v in c)


def h32(*vals):
    """Small deterministic integer hash -> float in [0,1)."""
    x = 0x9E3779B9
    for v in vals:
        x ^= (int(v) + 0x7F4A7C15 + (x << 6) + (x >> 2)) & 0xFFFFFFFF
        x = (x * 0x85EBCA6B) & 0xFFFFFFFF
        x ^= x >> 13
    return (x & 0xFFFFFF) / float(0x1000000)


def new(w, h):
    return Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))


def A(c, a=255):
    return tuple(c[:3]) + (a,)


def prem(img):
    """Straight-alpha PIL image -> premultiplied uint8 array."""
    a = np.asarray(img.convert("RGBA"), dtype=np.float32)
    out = a.copy()
    out[..., :3] = np.rint(a[..., :3] * a[..., 3:4] / 255.0)
    return out.astype(np.uint8)


def light(e, radius=2.0, levels=3, k=0.5, gain=1.6):
    """Emissive drawing -> additive sprite: crisp core + a halo posterised into flat steps."""
    a = np.asarray(e.convert("RGBA"), dtype=np.float32)
    core = a[..., :3] * a[..., 3:4] / 255.0
    out = core
    if radius > 0 and k > 0:
        pm = Image.fromarray(np.dstack([core, a[..., 3]]).clip(0, 255).astype(np.uint8), "RGBA")
        b = np.asarray(pm.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32)
        al = b[..., 3:4] / 255.0
        q = np.floor(np.clip(al * gain, 0, 1) * levels) / levels
        halo = np.where(al > 2e-3, b[..., :3] / np.maximum(al, 2e-3), 0.0) * q * k
        out = np.maximum(core, halo)
    res = np.zeros(a.shape, dtype=np.uint8)
    res[..., :3] = np.rint(out).clip(0, 255)
    return res


def ascii_img(rows, pal, width=None):
    """Pixel map from text rows ('.' = empty); rows are centred to the widest one."""
    width = width or max(len(r) for r in rows)
    img = new(width, len(rows))
    for y, r in enumerate(rows):
        x0 = (width - len(r)) // 2
        for i, ch in enumerate(r):
            if ch != "." and ch != " ":
                img.putpixel((x0 + i, y), A(pal[ch]))
    return img


def crop_rows(*imgs):
    """Common vertical bounding box of full-height layer images -> (row0, cropped...)."""
    y0, y1 = H0, 0
    for im in imgs:
        bb = im.getbbox()
        if bb:
            y0, y1 = min(y0, bb[1]), max(y1, bb[3])
    return y0, [im.crop((0, y0, im.width, y1)) for im in imgs]


# ----------------------------------------------------------------------------
# Tiny 3x5 latin font + pictos (no Japanese, ever)
FONT = {
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
    "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "H": "101101111101101",
    "I": "111010010010111", "J": "001001001101010", "K": "101101110101101", "L": "100100100100111",
    "M": "101111111101101", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
    "R": "110101110101101", "S": "011100010001110", "T": "111010010010010", "U": "101101101101111",
    "V": "101101101101010", "W": "101101111111101", "X": "101101010101101", "Y": "101101010010010",
    "2": "110001010100111", "4": "101101111001001", "8": "111101111101111", "6": "011100111101111",
    "0": "111101101101111", "3": "110001010001110", " ": "000000000000000",
}
PICTOS = {
    "arrow": ["0001000", "0001100", "1111110", "1111111", "1111110", "0001100", "0001000"],
    "star": ["0001000", "0001000", "1111111", "0111110", "0011100", "0110110", "0100010"],
    "ring": ["0011100", "0100010", "1000001", "1000001", "1000001", "0100010", "0011100"],
    "bolt": ["0000110", "0001100", "0011000", "0111110", "0001100", "0011000", "0110000"],
    "note": ["0011111", "0010001", "0010001", "0010001", "0110011", "1110111", "0100010"],
    "cup": ["0101000", "0010100", "1111110", "1111101", "1111110", "0111100", "1111110"],
    "play": ["0100000", "0110000", "0111000", "0111100", "0111000", "0110000", "0100000"],
    "bars": ["0000010", "0000010", "0010010", "0010110", "1010110", "1110111", "1110111"],
    "wheel": ["0011100", "0110110", "1010101", "1111111", "1010101", "0110110", "0011100"],
    "diamond": ["0001000", "0011100", "0111110", "1111111", "0111110", "0011100", "0001000"],
}


def draw_bitmap(d, x, y, rows, col, s=1):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch == "1":
                d.rectangle([x + i * s, y + j * s, x + i * s + s - 1, y + j * s + s - 1], fill=col)


def draw_text(d, x, y, text, col, s=1):
    for ch in text:
        g = FONT.get(ch, FONT[" "])
        draw_bitmap(d, x, y, [g[r * 3:r * 3 + 3] for r in range(5)], col, s)
        x += 4 * s
    return x


def text_w(text, s=1):
    return len(text) * 4 * s - s


# ----------------------------------------------------------------------------
# Sky
SKY = {
    # (position 0..1 from the top of the canvas to the horizon, colour): pure black on top (OLED)
    "sunset": [(0.0, "#000000"), (0.30, "#000000"), (0.42, "#0d0620"), (0.52, "#2a1458"), (0.62, "#5c2c8c"),
               (0.70, "#9a4070"), (0.78, "#ff5e5b"), (0.88, "#ffa36c"), (1.0, "#ffd36e")],
    "midnight": [(0.0, "#000000"), (0.50, "#000000"), (0.72, "#07031a"), (0.88, "#130a38"), (1.0, "#2a1668")],
    "dusk": [(0.0, "#000000"), (0.40, "#000000"), (0.56, "#0a0524"), (0.70, "#24104e"), (0.82, "#4c2684"),
             (0.92, "#7c48a8"), (1.0, "#ff9a6c")],
    "deep": [(0.0, "#000000"), (0.62, "#000000"), (0.84, "#030a1c"), (1.0, "#0a2040")],
}


def sky(name, w=512):
    stops = [(a, np.array(hexc(c), dtype=np.float32)) for a, c in SKY[name]]
    rows = HORIZ + 8
    out = np.zeros((rows, w, 4), dtype=np.float32)
    bands = 40
    for r in range(rows):
        t = min(1.0, r / float(HORIZ))
        for xb in range(4):
            tq = min(1.0, max(0.0, math.floor(t * bands + BAYER[r % 4, xb]) / bands))
            col = stops[-1][1]
            for i in range(len(stops) - 1):
                if tq <= stops[i + 1][0]:
                    a0, c0 = stops[i]
                    a1, c1 = stops[i + 1]
                    col = c0 + (c1 - c0) * ((tq - a0) / max(1e-6, a1 - a0))
                    break
            out[r, xb::4, :3] = col
    out[..., 3] = 255
    return np.rint(out).astype(np.uint8)


def stars(w=2048, h=142):
    rng = random.Random(SEED + 5)
    img = np.zeros((h, w, 4), dtype=np.uint8)
    twinkle = []
    for _ in range(1500):
        x, y, b, ph = rng.randrange(w), int(rng.random() ** 1.5 * h), rng.random(), rng.random()
        c = (CREAM, LAV, (200, 240, 255))[int(ph * 3)]
        k = (0.16 + 0.84 * b ** 3) * (1 - (y / float(h)) ** 2 * 0.85)
        img[y, x, :3] = scale(c, k)
        if b > 0.93 and y < 112:
            twinkle.append((x, y, ph))
            if b > 0.975 and 1 <= x < w - 1 and 1 <= y:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    img[y + dy, x + dx, :3] = scale(c, 0.3)
    return img, twinkle


def sun():
    r = 46
    img = new(2 * r + 1, 2 * r + 1)
    d = ImageDraw.Draw(img)
    for yy in range(2 * r + 1):
        hw = int(math.sqrt(max(0, r * r - (yy - r) ** 2)))
        t = yy / (2.0 * r)
        if t > 0.2:                      # city pop sun: gaps that get thicker toward the bottom
            ph = (t - 0.2) / 0.8
            if (ph * 9 - int(ph * 9)) < 0.16 + ph * 0.4:
                continue
        d.line([r - hw, yy, r + hw, yy], fill=A(mix(YELLOW, CORAL, min(1.0, t * 1.25))))
    return prem(img)


def moon():
    """Giant anime moon: flat cel tones, crisp edge, stepped halo (returned separately)."""
    r = 31
    s = 2 * r + 1
    img = new(s, s)
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, s - 1, s - 1], fill=A((208, 196, 246)))            # shade tone
    d.ellipse([0, 0, s - 6, s - 6], fill=A((240, 232, 255)))            # lit tone (light from top-left)
    m = Image.new("L", (s, s), 0)
    ImageDraw.Draw(m).ellipse([0, 0, s - 1, s - 1], fill=255)
    seas = new(s, s)
    ds = ImageDraw.Draw(seas)
    for cx, cy, rx, ry in ((20, 20, 9, 7), (36, 15, 6, 5), (27, 36, 10, 6), (44, 32, 5, 7), (14, 38, 4, 3), (40, 47, 6, 3)):
        ds.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=A((186, 172, 232)))
    for cx, cy, rr in ((24, 22, 2), (33, 38, 2), (45, 30, 1), (17, 30, 1)):
        ds.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=A((162, 148, 214)))
    img.paste(seas, (0, 0), Image.composite(seas.split()[3], Image.new("L", (s, s), 0), m))
    d = ImageDraw.Draw(img)
    d.arc([0, 0, s - 1, s - 1], 150, 300, fill=A((255, 250, 255)))      # bright rim on the lit side
    hr = r + 30
    hs = 2 * hr + 1
    halo = np.zeros((hs, hs, 4), dtype=np.uint8)
    yy, xx = np.mgrid[0:hs, 0:hs]
    dist = np.hypot(xx - hr, yy - hr)
    for rad, k in ((r + 30, 0.05), (r + 19, 0.10), (r + 10, 0.17), (r + 4, 0.28)):
        halo[dist <= rad, :3] = scale(LAV, k)
    return prem(img), halo


def cloud(seed, w, h):
    """Anime cumulus: stacked puffs, 3 flat tones with crisp edges + a 1 px bright rim.

    Returns (light, shade, rim) sprites; each is white-ish so the mood can tint it.
    """
    rng = random.Random(SEED * 7 + seed)
    tone = Image.new("L", (w, h), 0)          # 0 none, 90 deep shade, 170 shade, 255 light
    d = ImageDraw.Draw(tone)
    puffs = []
    n = max(5, w // 16)
    for i in range(n):
        cx = (i + 0.5 + rng.uniform(-0.3, 0.3)) / n * w
        env = max(0.0, 1 - abs(cx / w - 0.5 + rng.uniform(-0.1, 0.1)) * 2) ** 0.7
        top = h - 8 - (h - 22) * env * rng.uniform(0.55, 1.0)
        y = h - 6.0
        r = rng.uniform(10, 16) + 4 * env
        while True:
            puffs.append((cx + rng.uniform(-5, 5), y - r * 0.2, r))
            y -= r * rng.uniform(0.75, 1.05)
            r *= rng.uniform(0.78, 0.95)
            if y - r < top or r < 5:
                break
    puffs.sort(key=lambda p: p[1])
    for cx, cy, r in puffs:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=170)
        r2 = r * 0.72
        ox = -r * 0.26
        d.ellipse([cx + ox - r2, cy + ox - r2, cx + ox + r2, cy + ox + r2], fill=255)
    a = np.asarray(tone).copy()
    a[h - 5:, :] = 0                                           # flat base
    # deep shade: the underside
    rows = np.arange(h)[:, None]
    under = (a == 170) & (rows > h - 15)
    a[under] = 90
    mask = a > 0
    # ragged, dithered base so the cloud melts into the black instead of being cut
    cut = np.zeros_like(mask)
    for y in range(h - 9, h - 4):
        for x in range(w):
            if BAYER[y % 4, x % 4] < (y - (h - 10)) / 6.0:
                cut[y, x] = True
    mask &= ~cut
    a[~mask] = 0
    sh = np.zeros_like(mask)
    sh[1:, 1:] = mask[:-1, :-1]
    rim = mask & ~sh
    lightm = np.zeros((h, w, 4), dtype=np.uint8)
    shadem = np.zeros((h, w, 4), dtype=np.uint8)
    rimm = np.zeros((h, w, 4), dtype=np.uint8)
    lightm[a == 255] = 255
    shadem[a == 170] = 255
    shadem[a == 90] = (150, 150, 150, 255)
    rimm[rim] = 255
    return lightm, shadem, rimm


def fuji():
    """Mount Fuji: concave flanks, flat crater, jagged snow cap. (body, snow), white-ish for tinting."""
    w, h = 620, 106
    body = np.zeros((h, w, 4), dtype=np.uint8)
    snow = np.zeros((h, w, 4), dtype=np.uint8)
    cx = w // 2
    for d in range(h):
        hwl = 9 + 1.12 * d + 0.0150 * d * d
        hwr = 9 + 1.18 * d + 0.0158 * d * d
        if 38 <= d <= 50:                                        # small shoulder on the right flank
            hwr += 4 - abs(d - 44) * 0.66
        x0, x1 = int(round(cx - hwl)), int(round(cx + hwr))
        for x in range(max(0, x0), min(w, x1 + 1)):
            if d < 3 and h32(x // 2, 71) < (0.5 if d == 0 else 0.25 if d == 1 else 0.0):
                continue                                         # crater teeth
            if d > 70 and BAYER[d % 4, x % 4] < (d - 70) / 34.0:
                continue                                         # melts into the haze
            ridge = cx - 6 + (x - cx) * 0.0 - d * 0.22
            lit = x < ridge
            v = 214 if lit else 150
            if h32(x // 3, 5) < 0.2 and d > 20:
                v = int(v * 0.86)                                # ridges running down
            if x == x0 and lit:
                v = 255
            body[d, x] = (v, v, v, 255)
            line = 24 + 11 * abs(math.sin(x * 0.31)) + 8 * h32(x // 2, 9) + abs(x - cx) * 0.06
            if d < line:
                sv = 255 if lit else 176
                if d > line - 2 and h32(x, d, 3) < 0.4:
                    continue
                snow[d, x] = (sv, sv, sv, 255)
    return body, snow


# ----------------------------------------------------------------------------
# City layers
def windows(d, e, rng, x, y, w, h, pitch, size, lit, warm=0.6):
    for wy in range(y + 3, y + h - pitch, pitch):
        row_on = rng.random() < 0.9
        for wx in range(x + 2, x + w - size - 1, pitch):
            r, r2 = rng.random(), rng.random()
            if row_on and r < lit:
                if r2 < warm * 0.55:
                    c = YELLOW
                elif r2 < warm:
                    c = PEACH
                elif r2 < warm + 0.2:
                    c = (200, 240, 255)
                elif r2 < warm + 0.3:
                    c = LAV
                else:
                    c = CYAN
                e.rectangle([wx, wy, wx + size - 1, wy + size - 1], fill=A(scale(c, 0.62 + 0.38 * rng.random())))
            else:
                rng.random()
            d.rectangle([wx, wy, wx + size - 1, wy + size - 1], fill=(232, 226, 250, 255))


def sign_vertical(d, e, rng, x, y, w, h, col):
    """Vertical neon board: frame + abstract geometric glyphs (blocks, rings, bars)."""
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=(60, 56, 70, 255))
    e.rectangle([x, y, x + w - 1, y + h - 1], outline=A(col))
    cy = y + 3
    col2 = NEONS[rng.randrange(len(NEONS))]
    while cy + w - 4 <= y + h - 3:
        k = rng.randrange(5)
        s = w - 4
        if k == 0:
            e.rectangle([x + 2, cy, x + 1 + s, cy + s - 1], fill=A(col2))
        elif k == 1:
            e.ellipse([x + 2, cy, x + 1 + s, cy + s - 1], outline=A(col2))
        elif k == 2:
            for j in range(0, s, 2):
                e.line([x + 2, cy + j, x + 1 + s, cy + j], fill=A(col2))
        elif k == 3:
            e.polygon([(x + 2, cy + s - 1), (x + 1 + s, cy + s - 1), (x + 2 + s // 2, cy)], fill=A(col2))
        else:
            e.line([x + 2 + s // 2, cy, x + 2 + s // 2, cy + s - 1], fill=A(col2))
            e.line([x + 2, cy + s // 2, x + 1 + s, cy + s // 2], fill=A(col2))
        cy += s + 2


def sign_board(d, e, rng, x, y, col, kind):
    """Horizontal sign: a picto or a short latin word in a neon frame. Returns (w, h)."""
    if kind in PICTOS:
        s = rng.choice((1, 1, 2))
        w, h = 7 * s + 6, 7 * s + 6
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=(56, 52, 66, 255))
        e.rectangle([x, y, x + w - 1, y + h - 1], outline=A(col))
        draw_bitmap(e, x + 3, y + 3, PICTOS[kind], A(NEONS[rng.randrange(len(NEONS))]), s)
    else:
        s = rng.choice((1, 2))
        w, h = text_w(kind, s) + 6, 5 * s + 6
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=(56, 52, 66, 255))
        e.rectangle([x, y, x + w - 1, y + h - 1], outline=A(col))
        draw_text(e, x + 3, y + 3, kind, A(CREAM) if rng.random() < 0.4 else A(NEONS[rng.randrange(len(NEONS))]), s)
    return w, h


CITY_PERIOD = (960, 1440, 1680)
TOWER_X, CASTLE_X, TORII_X = 250, 980, 820          # layer coordinates of the landmarks


def city(which):
    """which: 0 far skyline, 1 mid, 2 near. Bodies are near-white: the mood tints them.

    Returns dict(body, light, row0, period, beacons, flickers).
    """
    rng = random.Random(SEED * 31 + which)
    period = CITY_PERIOD[which]
    img, emi = new(period, H0), new(period, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    beacons, flickers = [], []
    base = HORIZ + 6
    face, edge, side = (200, 200, 200, 255), (255, 255, 255, 255), (150, 150, 150, 255)
    words = ["JDM", "BAR", "24H", "CAFE", "HOTEL", "GAS", "DRIFT", "TOKTO", "CITY POP", "WANGAN", "FM 86", "TUNE"]
    pict = list(PICTOS)
    # room kept free for the landmarks (drawn as separate sprites on top of the layer)
    holes = {0: (), 1: ((TOWER_X - 8, TOWER_X + 78), (CASTLE_X - 10, CASTLE_X + 112)), 2: ((TORII_X - 26, TORII_X + 96),)}[which]
    x = 0
    while x < period:
        if which == 0:
            w, h, gap = rng.randint(10, 26), rng.randint(12, 40), rng.choice((0, 0, 1, 2))
        elif which == 1:
            w, h, gap = rng.randint(20, 42), rng.randint(26, 64), rng.choice((0, 2, 5, 9, 16))
        else:
            w, h, gap = rng.randint(38, 70), rng.randint(34, 70), rng.choice((10, 26, 60, 110, 150))
        hole = [hh for hh in holes if x + w > hh[0] and x < hh[1]]
        if hole:
            if which == 1:                                       # low roofs so the landmark stands clear
                d.rectangle([x, base - rng.randint(10, 16), hole[0][1], base + 1], fill=side)
            x = hole[0][1] + rng.choice((2, 6))
            continue
        if x + w > period:
            w = period - x
            if w < 10:
                break
        top = base - h
        d.rectangle([x, top, x + w - 1, base + 1], fill=face)
        d.line([x, top, x + w - 1, top], fill=edge)
        d.rectangle([x + w - 2, top + 1, x + w - 1, base + 1], fill=side)
        style = rng.randrange(4)
        if which == 0:
            for _ in range(int(w * h * 0.04)):
                wx, wy = rng.randint(x + 1, x + w - 2), rng.randint(top + 2, base - 4)
                if rng.random() < 0.55:
                    e.point((wx, wy), fill=A(scale(rng.choice((YELLOW, PEACH, CYAN, LAV)), 0.8)))
            if rng.random() < 0.18 and h > 28:
                beacons.append((x + w // 2, top - 2, rng.random()))
                d.line([x + w // 2, top - 1, x + w // 2, top], fill=edge)
        elif which == 1:
            pitch, size = ((3, 2), (4, 2), (3, 1), (5, 3))[style]
            windows(d, e, rng, x, top, w - 2, h, pitch, size, 0.40)
            r = rng.random()
            if r < 0.3:
                d.rectangle([x + 3, top - 4, x + 9, top - 1], fill=side)                 # water tank
            elif r < 0.55:
                d.line([x + w // 2, top - 10, x + w // 2, top], fill=edge)                 # antenna
                beacons.append((x + w // 2, top - 11, rng.random()))
            if rng.random() < 0.3 and h > 44:
                sw = rng.choice((5, 6))
                sign_vertical(d, e, rng, x + rng.choice((1, w - sw - 3)), top + 6, sw, rng.randint(16, 30), NEONS[rng.randrange(len(NEONS))])
            if rng.random() < 0.2:
                e.line([x + 1, top + 1, x + w - 3, top + 1], fill=A(NEONS[rng.randrange(len(NEONS))]))
        else:
            pitch, size = ((5, 3), (6, 4), (5, 2), (7, 4))[style]
            windows(d, e, rng, x, top, w - 2, h, pitch, size, 0.36, warm=0.7)
            col = NEONS[rng.randrange(len(NEONS))]
            d.rectangle([x + 2, base - 22, x + w - 4, base - 15], fill=(70, 66, 80, 255))  # shop floor
            e.line([x + 2, base - 23, x + w - 4, base - 23], fill=A(col))
            if rng.random() < 0.5:
                d.rectangle([x + 4, top - 6, x + 14, top - 1], fill=side)
                d.line([x + w - 8, top - 14, x + w - 8, top], fill=edge)
                beacons.append((x + w - 8, top - 15, rng.random()))
            if rng.random() < 0.65 and h > 56:
                col = NEONS[rng.randrange(len(NEONS))]
                sw = rng.choice((8, 9, 10))
                sh = rng.randint(22, max(23, min(44, h - 28)))
                sx = x + rng.choice((2, w - sw - 4))
                sy = top + rng.randint(6, 14)
                sign_vertical(d, e, rng, sx, sy, sw, sh, col)
                if rng.random() < 0.3:
                    flickers.append((sx - 1, sy - 1, sw + 2, sh + 2, rng.random()))
            if rng.random() < 0.7:
                col = NEONS[rng.randrange(len(NEONS))]
                kind = rng.choice(pict) if rng.random() < 0.6 else rng.choice(words)
                bw = (text_w(kind, 2) + 6) if kind not in PICTOS else 20
                bx = x + max(2, (w - bw) // 2 + rng.randint(-4, 4))
                if rng.random() < 0.5:
                    by = top - 19
                    d.line([bx + 3, by + 10, bx + 3, top], fill=edge)
                    d.line([bx + bw - 6, by + 10, bx + bw - 6, top], fill=edge)
                else:
                    by = top + rng.randint(14, max(15, h - 56))
                bw2, bh2 = sign_board(d, e, rng, bx, by, col, kind)
                if rng.random() < 0.2:
                    flickers.append((bx - 1, by - 1, bw2 + 2, bh2 + 2, rng.random()))
        x += w + gap
    row0, (img, emi) = crop_rows(img, emi)
    return dict(body=prem(img), light=light(emi, (1.2, 1.8, 2.6)[which], 3, (0.3, 0.42, 0.5)[which]),
                row0=row0, period=period, beacons=beacons, flickers=flickers)


# ----------------------------------------------------------------------------
# Landmarks (own colours; each returns body + light, anchored on its bottom row)
def tokyo_tower():
    w, h = 70, 126
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    cx = w // 2
    orange, white = (236, 74, 40), (244, 238, 236)
    glow = (255, 150, 60)

    def hw(i):                                   # half width at i rows above the ground
        t = i / float(h - 26)
        return 33 * max(0.0, 1 - t) ** 2.15 + 1.2

    top_lattice = h - 26
    for i in range(top_lattice):
        y = h - 1 - i
        a = hw(i)
        band = orange if (i // 13) % 2 == 0 else white
        for sgn in (-1, 1):
            x = int(round(cx + sgn * a))
            d.point((x, y), fill=A(band))
            e.point((x, y), fill=A(glow, 200))
            if a > 8:
                d.point((x - sgn, y), fill=A(scale(band, 0.75)))
        if i % 6 == 0 and a > 2:                  # horizontal members
            d.line([cx - a, y, cx + a, y], fill=A(scale(band, 0.85)))
            e.line([cx - a, y, cx + a, y], fill=A(glow, 110))
        if a > 3 and i > 20:                      # X bracing
            ph = (i % 6) / 6.0
            for sgn in (-1, 1):
                x = int(round(cx + sgn * a * (1 - 2 * ph) * (1 if (i // 6) % 2 else -1)))
                d.point((x, y), fill=A(scale(band, 0.7)))
                e.point((x, y), fill=A(glow, 70))
        elif a > 3 and i > 4:                     # the arch between the legs
            arch = 20 - (20 - i) * 0.0
            inner = a - 5 - (20 - i) * 0.55
            if inner > 1:
                for sgn in (-1, 1):
                    x = int(round(cx + sgn * inner))
                    d.point((x, y), fill=A(scale(band, 0.8)))
                    e.point((x, y), fill=A(glow, 120))
    d.line([cx - hw(20) + 5, h - 21, cx + hw(20) - 5, h - 21], fill=A(orange))
    # main deck and top deck
    for i0, half, hh in ((44, 9, 6), (76, 4, 4)):
        y = h - 1 - i0
        d.rectangle([cx - half, y - hh, cx + half, y], fill=A(white))
        d.line([cx - half, y, cx + half, y], fill=A(scale(white, 0.6)))
        for x in range(cx - half + 1, cx + half, 2):
            e.rectangle([x, y - hh + 2, x, y - 2], fill=A(YELLOW))
        e.line([cx - half, y - hh, cx + half, y - hh], fill=A(glow))
    # antenna mast
    for i in range(top_lattice, h):
        y = h - 1 - i
        band = orange if ((i - top_lattice) // 6) % 2 == 0 else white
        ww = 1 if i < top_lattice + 12 else 0
        d.line([cx - ww, y, cx + ww, y], fill=A(band))
        e.line([cx - ww, y, cx + ww, y], fill=A(glow, 150))
    return dict(body=prem(img), light=light(emi, 2.2, 3, 0.42), beacon=(cx, 0), w=w, h=h)


def osaka_castle():
    w, h = 104, 92
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    cx = w // 2
    stone, stone2 = (150, 146, 160), (112, 108, 126)
    wall, wall2 = (244, 240, 232), (196, 190, 196)
    roof, roof2 = (58, 142, 122), (34, 92, 84)
    gold = (255, 206, 96)
    # stone base (ishigaki): flared
    bh = 22
    for i in range(bh):
        y = h - 1 - i
        half = 50 - i * 0.55
        d.line([cx - half, y, cx + half, y], fill=A(stone))
        for x in range(int(cx - half), int(cx + half), 6):
            if (i % 4) == 0:
                d.line([x + (i // 4 % 2) * 3, y, x + (i // 4 % 2) * 3 + 4, y], fill=A(stone2))
        d.point((int(cx - half), y), fill=A(scale(stone, 1.25)))
    e.rectangle([cx - 44, h - 5, cx + 44, h - 4], fill=A(WARM, 90))           # uplights
    y = h - bh
    tiers = ((38, 9, 6), (32, 8, 6), (26, 8, 6), (19, 7, 5), (12, 7, 7))        # half width, wall h, roof h
    for n, (half, wh, rh) in enumerate(tiers):
        # white wall with a row of small windows, floodlit at night
        d.rectangle([cx - half, y - wh, cx + half, y - 1], fill=A(wall))
        d.rectangle([cx + half - 2, y - wh, cx + half, y - 1], fill=A(wall2))
        e.rectangle([cx - half, y - wh, cx + half, y - 1], fill=A(CREAM, 110))
        for x in range(cx - half + 3, cx + half - 2, 5):
            d.rectangle([x, y - wh + 3, x + 1, y - wh + 5], fill=(40, 36, 60, 255))
            e.rectangle([x, y - wh + 3, x + 1, y - wh + 5], fill=A((40, 30, 20)))
        if n == 4:
            d.line([cx - half, y - 2, cx + half, y - 2], fill=A(gold))             # gilded top storey
            e.line([cx - half, y - 2, cx + half, y - 2], fill=A(gold))
        y -= wh
        # curved roof: wider than the wall, eaves turning up at the ends
        ev = half + 6
        for j in range(rh):
            t = j / float(rh)
            hw = ev - (ev - half + 5) * t ** 0.7 if n < 4 else ev - (ev - 2) * t ** 0.85
            yy = y - 1 - j
            d.line([cx - hw, yy, cx + hw, yy], fill=A(roof if j % 2 == 0 else roof2))
        for sgn in (-1, 1):                                                       # upturned tips
            d.line([cx + sgn * ev, y - 2, cx + sgn * (ev + 2), y - 4], fill=A(roof))
            d.point((cx + sgn * (ev + 2), y - 4), fill=A(gold))
            e.point((cx + sgn * (ev + 2), y - 4), fill=A(gold))
        d.line([cx - ev, y, cx + ev, y], fill=A(roof2))
        d.line([cx - ev + 1, y - 1, cx + ev - 1, y - 1], fill=A(mix(roof, (255, 255, 255), 0.35)))
        if n in (0, 2):                                                           # triangular gable
            g = 9 if n == 0 else 7
            d.polygon([(cx - g, y - 1), (cx + g, y - 1), (cx, y - 1 - g * 0.8)], fill=A(wall))
            d.line([cx - g - 1, y - 1, cx, y - 2 - g * 0.8], fill=A(roof))
            d.line([cx + g + 1, y - 1, cx, y - 2 - g * 0.8], fill=A(roof))
            d.point((cx, y - 2 - g * 0.8), fill=A(gold))
            e.polygon([(cx - g + 2, y - 2), (cx + g - 2, y - 2), (cx, y - g * 0.8 + 1)], fill=A(CREAM, 110))
        y -= rh
    d.line([cx - 9, y, cx + 9, y], fill=A(roof2))                                   # ridge + golden fish
    for sgn in (-1, 1):
        d.rectangle([cx + sgn * 9 - (1 if sgn < 0 else 0), y - 2, cx + sgn * 9 + (1 if sgn > 0 else 0), y - 1], fill=A(gold))
        e.rectangle([cx + sgn * 9 - (1 if sgn < 0 else 0), y - 2, cx + sgn * 9 + (1 if sgn > 0 else 0), y - 1], fill=A(gold))
    return dict(body=prem(img), light=light(emi, 2.0, 3, 0.35), w=w, h=h)


def torii():
    """Red torii on stone steps with two stone lanterns and trees behind."""
    w, h = 96, 66
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    cx = w // 2
    red, red2, dark = RED, (150, 26, 30), (34, 26, 44)
    tree, tree2 = (36, 70, 62), (24, 46, 48)
    rng = random.Random(SEED + 41)
    for _ in range(26):                                             # trees behind
        tx, ty, tr = rng.randint(6, w - 7), rng.randint(22, 46), rng.randint(6, 11)
        if abs(tx - cx) < 15 and ty > 26:
            continue
        d.ellipse([tx - tr, ty - tr, tx + tr, ty + tr], fill=A(tree2))
        d.ellipse([tx - tr + 1, ty - tr, tx + tr - 3, ty + tr - 4], fill=A(tree))
    d.rectangle([0, h - 12, w - 1, h - 1], fill=A(tree2))
    for i, (half, c) in enumerate(((30, (120, 116, 134)), (27, (140, 136, 152)), (24, (160, 156, 170)))):   # steps
        d.rectangle([cx - half, h - 4 - i * 3, cx + half, h - 2 - i * 3], fill=A(c))
        d.line([cx - half, h - 2 - i * 3, cx + half, h - 2 - i * 3], fill=A(scale(c, 0.6)))
    gy = h - 11                                                      # ground under the pillars
    top = gy - 44
    for sgn in (-1, 1):                                             # pillars, leaning in slightly
        for i in range(40):
            x = cx + sgn * (17 - i * 0.05)
            d.line([x - 2, gy - i, x + 2, gy - i], fill=A(red))
            d.point((x + 2, gy - i), fill=A(red2))
            d.point((x - 2, gy - i), fill=A(mix(red, (255, 255, 255), 0.25)))
        d.rectangle([cx + sgn * 17 - 3, gy - 3, cx + sgn * 17 + 3, gy], fill=A(dark))
    d.rectangle([cx - 22, top + 13, cx + 22, top + 16], fill=A(red))                 # nuki (lower beam)
    d.line([cx - 22, top + 16, cx + 22, top + 16], fill=A(red2))
    d.rectangle([cx - 2, top + 7, cx + 2, top + 13], fill=A(red))                    # central strut
    d.rectangle([cx - 25, top + 4, cx + 25, top + 7], fill=A(red))                   # shimaki
    for x in range(-29, 30):                                                         # kasagi: curved, dark top
        lift = int(round((abs(x) / 29.0) ** 2.2 * 4))
        d.line([cx + x, top - lift, cx + x, top + 3 - lift], fill=A(dark))
        d.point((cx + x, top + 3 - lift), fill=A(red))
        d.point((cx + x, top - lift), fill=A((84, 70, 104)))
    for sgn in (-1, 1):                                             # stone lanterns
        lx = cx + sgn * 34
        st = (150, 146, 160)
        d.rectangle([lx - 1, gy - 9, lx + 1, gy], fill=A(st))
        d.rectangle([lx - 3, gy - 14, lx + 3, gy - 9], fill=A(st))
        d.polygon([(lx - 5, gy - 14), (lx + 5, gy - 14), (lx, gy - 18)], fill=A(scale(st, 0.8)))
        d.rectangle([lx - 3, gy, lx + 3, gy + 1], fill=A(scale(st, 0.8)))
        e.rectangle([lx - 1, gy - 13, lx + 1, gy - 10], fill=A(YELLOW))
    for sgn in (-1, 1):                                             # warm light catching the pillars
        e.rectangle([cx + sgn * 17 - 2, gy - 22, cx + sgn * 17 + 2, gy - 4], fill=A(red, 120))
    e.rectangle([cx - 25, top + 4, cx + 25, top + 7], fill=A(red, 70))
    return dict(body=prem(img), light=light(emi, 2.4, 3, 0.5), w=w, h=h)


# ----------------------------------------------------------------------------
# Rail viaduct + trains
VIA_PERIOD = 192


def viaduct():
    img, emi = new(VIA_PERIOD, H0), new(VIA_PERIOD, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    con, con2, hi = (128, 122, 156), (84, 78, 112), (190, 184, 220)
    for px in (0, 96):                                             # pillars
        d.rectangle([px + 20, RAIL + 5, px + 29, HORIZ + 4], fill=A(con2))
        d.line([px + 20, RAIL + 5, px + 20, HORIZ + 4], fill=A(con))
        d.polygon([(px + 14, RAIL + 5), (px + 35, RAIL + 5), (px + 29, RAIL + 9), (px + 20, RAIL + 9)], fill=A(con2))
    d.rectangle([0, RAIL, VIA_PERIOD - 1, RAIL + 4], fill=A(con))               # deck
    d.line([0, RAIL, VIA_PERIOD - 1, RAIL], fill=A(hi))
    d.line([0, RAIL + 4, VIA_PERIOD - 1, RAIL + 4], fill=A(con2))
    for x in range(0, VIA_PERIOD, 8):
        d.point((x, RAIL + 2), fill=A(con2))
    for mx in (10, 74, 138):                                        # catenary masts and wire
        d.line([mx, RAIL - 22, mx, RAIL - 1], fill=A(con2))
        d.line([mx, RAIL - 20, mx + 6, RAIL - 20], fill=A(con2))
        d.point((mx, RAIL - 22), fill=A(hi))
    d.line([0, RAIL - 18, VIA_PERIOD - 1, RAIL - 18], fill=A((70, 64, 96)))
    e.point((42, RAIL + 2), fill=A(CYAN))
    e.point((138, RAIL + 2), fill=A(PEACH))
    row0, (img, emi) = crop_rows(img, emi)
    return dict(body=prem(img), light=light(emi, 1.2, 2, 0.4), row0=row0, period=VIA_PERIOD)


def shinkansen():
    """Nose car (facing right) and middle car; the tail is the nose mirrored."""
    hh = 14
    white, grey, blue, dark = (244, 246, 252), (196, 200, 216), (36, 84, 214), (36, 36, 54)
    win = (255, 236, 180)
    out = {}
    # middle car
    w = 62
    img, emi = new(w, hh), new(w, hh)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    d.rectangle([0, 2, w - 1, 11], fill=A(white))
    d.line([1, 1, w - 2, 1], fill=A(white))
    d.line([0, 2, w - 1, 2], fill=A((255, 255, 255)))
    d.rectangle([0, 8, w - 1, 9], fill=A(blue))
    d.rectangle([0, 10, w - 1, 11], fill=A(grey))
    d.rectangle([1, 12, w - 2, 13], fill=A(dark))
    for x in range(6, w - 8, 5):
        d.rectangle([x, 4, x + 2, 6], fill=A((60, 60, 90)))
        e.rectangle([x, 4, x + 2, 6], fill=A(win))
    for x in (2, w - 4):
        d.rectangle([x, 4, x + 1, 10], fill=A(grey))
    d.line([w - 1, 2, w - 1, 11], fill=A(grey))
    for bx in (8, w - 16):
        d.rectangle([bx, 12, bx + 7, 13], fill=A((70, 70, 96)))
    out["shin.mid"] = (prem(img), light(emi, 1.2, 2, 0.35))
    # nose car: long duck-bill nose
    w = 74
    img, emi = new(w, hh), new(w, hh)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    top = [(0, 1), (34, 1), (40, 2), (48, 4), (58, 7), (67, 9), (73, 10)]
    for x in range(w):
        for (x0, y0), (x1, y1) in zip(top, top[1:]):
            if x0 <= x <= x1:
                yt = int(round(y0 + (y1 - y0) * (x - x0) / float(max(1, x1 - x0))))
                break
        d.line([x, yt, x, 11], fill=A(white))
        d.point((x, yt), fill=A((255, 255, 255)))
        if yt <= 8:
            d.line([x, max(8, yt + 1), x, 9], fill=A(blue))
        d.line([x, max(10, yt + 1), x, 11], fill=A(grey))
    d.rectangle([1, 12, w - 6, 13], fill=A(dark))
    for x in range(5, 34, 5):
        d.rectangle([x, 4, x + 2, 6], fill=A((60, 60, 90)))
        e.rectangle([x, 4, x + 2, 6], fill=A(win))
    d.polygon([(41, 4), (47, 4), (51, 6), (41, 6)], fill=A((40, 44, 70)))       # cockpit glass
    d.line([42, 4, 46, 4], fill=A((120, 160, 220)))
    d.rectangle([66, 10, 68, 10], fill=A((255, 250, 220)))
    e.rectangle([66, 10, 68, 10], fill=A((255, 250, 220)))
    out["shin.nose"] = (prem(img), light(emi, 1.4, 2, 0.4))
    return out


def commuter():
    hh = 15
    silver, sil2, band, dark = (206, 210, 224), (150, 154, 176), (110, 214, 150), (36, 36, 54)
    win = (255, 240, 196)
    out = {}
    for name, w, cab in (("com.mid", 58, False), ("com.cab", 58, True)):
        img, emi = new(w, hh), new(w, hh)
        d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
        d.rectangle([0, 1, w - 2, 12], fill=A(silver))
        d.line([0, 1, w - 2, 1], fill=A((240, 242, 250)))
        d.rectangle([0, 2, w - 2, 3], fill=A(band))
        d.rectangle([0, 10, w - 2, 10], fill=A(band))
        d.rectangle([0, 11, w - 2, 12], fill=A(sil2))
        d.rectangle([2, 13, w - 4, 14], fill=A(dark))
        d.rectangle([4, 0, 14, 0], fill=A(sil2))
        xs = 3
        for k in range(4):                                         # doors and wide windows
            dx = xs + k * 14
            if dx + 4 < w - (10 if cab else 2):
                d.rectangle([dx, 4, dx + 3, 11], fill=A(sil2))
                d.rectangle([dx + 1, 5, dx + 2, 8], fill=A((60, 60, 90)))
                e.rectangle([dx + 1, 5, dx + 2, 8], fill=A(win))
            if dx + 12 < w - (10 if cab else 2):
                d.rectangle([dx + 5, 5, dx + 12, 8], fill=A((60, 60, 90)))
                e.rectangle([dx + 5, 5, dx + 12, 8], fill=A(win))
        if cab:
            d.rectangle([w - 9, 1, w - 2, 12], fill=A(silver))
            d.rectangle([w - 4, 2, w - 2, 12], fill=A(band))
            d.rectangle([w - 7, 4, w - 3, 8], fill=A((40, 44, 70)))
            d.rectangle([w - 3, 11, w - 2, 11], fill=A((255, 250, 220)))
            e.rectangle([w - 3, 11, w - 2, 11], fill=A((255, 250, 220)))
        out[name] = (prem(img), light(emi, 1.2, 2, 0.35))
    return out


# ----------------------------------------------------------------------------
# Expressway
ROAD_PERIOD = 480


def road():
    period = ROAD_PERIOD
    img, emi = new(period, H0), new(period, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    rng = random.Random(SEED + 77)
    asph = (22, 15, 40)
    wall = mix(asph, (120, 100, 190), 0.26)
    lampc = mix(PEACH, YELLOW, 0.5)
    lamp_top = 92
    for lx in range(40, period, 160):
        pole = mix(asph, (150, 140, 200), 0.36)
        d.line([lx, lamp_top, lx, WALL], fill=A(pole))
        d.line([lx + 1, lamp_top + 4, lx + 1, WALL], fill=A(scale(pole, 0.7)))
        d.line([lx, lamp_top, lx + 3, lamp_top - 3], fill=A(pole))
        d.line([lx + 3, lamp_top - 3, lx + 12, lamp_top - 4], fill=A(pole))
        e.rectangle([lx + 9, lamp_top - 3, lx + 13, lamp_top - 2], fill=A(lampc))
        e.line([lx + 3, lamp_top - 3, lx + 19, lamp_top - 3], fill=A(lampc, 110))      # stylised flare
        e.line([lx + 11, lamp_top - 7, lx + 11, lamp_top + 2], fill=A(lampc, 90))
    d.rectangle([0, WALL, period - 1, ASPH - 1], fill=A(wall))
    d.line([0, WALL, period - 1, WALL], fill=A(mix(wall, (200, 190, 255), 0.5)))
    d.line([0, ASPH - 1, period - 1, ASPH - 1], fill=A(scale(wall, 0.55)))
    for px in range(0, period, 24):
        d.line([px, WALL + 1, px, ASPH - 2], fill=A(scale(wall, 0.7)))
    for px in range(12, period, 24):
        e.point((px, WALL + 4), fill=A(PEACH))
    for r in range(ASPH, EDGE + 7):
        t = (r - ASPH) / float(EDGE + 7 - ASPH)
        d.line([0, r, period - 1, r], fill=A(mix(scale(asph, 1.3), scale(asph, 0.5), t)))
    for _ in range(1500):
        sx, sy = rng.randrange(period), rng.randrange(ASPH, EDGE)
        c = img.getpixel((sx, sy))
        d.point((sx, sy), fill=A(scale(c[:3], rng.choice((0.8, 1.3, 1.5)))))
    mark = scale(CREAM, 0.6)
    d.line([0, ASPH + 2, period - 1, ASPH + 2], fill=A(scale(YELLOW, 0.5)))
    d.line([0, EDGE, period - 1, EDGE], fill=A(mark))
    for i, ln in enumerate(LANES[:-1]):
        for dx in range(i * 20, period, 40):
            d.rectangle([dx, ln + 7, dx + 11, ln + 7 + (1 if i else 0)], fill=A(mark))
    # edge of the elevated deck: kerb, guard rail, then nothing (black) below
    d.rectangle([0, EDGE + 2, period - 1, EDGE + 6], fill=A(scale(asph, 0.6)))
    d.line([0, EDGE + 3, period - 1, EDGE + 3], fill=A(mix(wall, (200, 190, 255), 0.35)))
    for px in range(6, period, 20):
        d.rectangle([px, EDGE + 3, px + 1, EDGE + 6], fill=A(scale(wall, 0.9)))
    d.line([0, EDGE + 7, period - 1, EDGE + 7], fill=A(scale(asph, 0.35)))
    row0, (img, emi) = crop_rows(img, emi)
    # light pools under the lamps, in flat steps
    add = np.zeros((H0, period, 3), dtype=np.float32)
    yy, xx = np.mgrid[0:H0, 0:period].astype(np.float32)
    for lx in range(40, period, 160):
        cx, cy = lx + 11, lamp_top - 2
        dy = yy - cy
        dxn = (xx - cx) / (6 + np.maximum(dy, 0) * 0.42)
        cone = np.clip(1 - dxn * dxn, 0, 1) * np.clip(dy / 6.0, 0, 1) * np.clip(1 - dy / 124.0, 0, 1)
        cone = np.floor(cone * 5) / 5.0
        add += cone[..., None] * np.array(lampc, dtype=np.float32) * 0.15
    add[EDGE + 2:] = 0
    lt = light(emi, 2.0, 3, 0.5).astype(np.float32)
    lt[..., :3] = np.maximum(lt[..., :3], add[row0:row0 + lt.shape[0]])
    return dict(body=prem(img), light=lt.clip(0, 255).astype(np.uint8), row0=row0, period=period)


def gantry():
    """Overhead sign gantry: arrows and latin words only."""
    w, h = 160, 78
    img, emi = new(w, h), new(w, h)
    d = ImageDraw.Draw(img)
    gcol = (86, 80, 122)
    d.rectangle([152, 20, 154, h - 1], fill=A(gcol))
    d.rectangle([2, 20, 154, 22], fill=A(gcol))
    d.line([2, 25, 152, 25], fill=A(scale(gcol, 0.7)))
    for bx, word, sub, arrow in ((12, "WANGAN", "86 KM", True), (74, "BAY", "34", False)):
        bw = 54 if arrow else 44
        board = (16, 84, 76)
        d.rectangle([bx, 0, bx + bw, 24], fill=A(board))
        d.rectangle([bx, 0, bx + bw, 24], outline=A(mix(board, CREAM, 0.7)))
        draw_text(d, bx + 4, 4, word, A(scale(CREAM, 0.95)), 2)
        draw_bitmap(d, bx + bw - 12, 16, PICTOS["arrow"][1:6], A(YELLOW), 1)
        draw_text(d, bx + 4, 17, sub, A(scale(CREAM, 0.8)), 1)
    return dict(body=prem(img), w=w, h=h)


# ----------------------------------------------------------------------------
# The big parked car (near street, next to the girl). Side view facing right; x from the rear bumper, y up from the ground.
GLASS = (22, 18, 48)
WR = 8                      # wheel radius
CAR_H = 48                  # sprite height
CAR_OX = 10                 # room at the rear for the wing


def _wing_gt(x0, x1, y, posts, col, plate):
    def f(d, P):
        for px, py in posts:                                            # swan-neck uprights
            d.line(P([(px, py), (px - 1, y - 1)]), fill=A((30, 28, 40)))
            d.line(P([(px + 1, py), (px, y - 1)]), fill=A((60, 56, 76)))
        d.polygon(P([(x0, y + 3), (x0 + 3, y - 3), (x1 - 4, y - 3), (x1, y + 3)]), fill=A(plate))       # end plate
        d.line(P([(x0, y + 3), (x1, y + 3)]), fill=A(mix(plate, (255, 255, 255), 0.5)))
        d.line(P([(x0 + 1, y), (x1 + 3, y)]), fill=A(col))                                               # the plane
        d.line(P([(x0 + 2, y - 1), (x1 + 2, y - 1)]), fill=A(scale(col, 0.6)))
        for rx in (x0 + 3, x1 - 4):
            d.point(P([(rx, y + 1)])[0], fill=A((20, 18, 28)))
    return f


def _duck(pts, col):
    def f(d, P):
        d.polygon(P(pts), fill=A(col))
        d.line(P([pts[0], pts[1]]), fill=A(mix(col, (255, 255, 255), 0.5)))
        d.line(P([pts[1], pts[2]]), fill=A(scale(col, 0.6)))
    return f


CARS = {}
CARS["ae86"] = dict(    # parked by the konbini: boxy hatch, panda two-tone
    L=104, body=(240, 238, 246), accent=CYAN, glow=CYAN, rim=(70, 64, 84), two_tone=(30, 28, 44),
    profile=[(0, 6), (0, 17), (2, 20.5), (9, 21.5), (25, 30), (50, 30.5), (54, 29.5), (66, 21.5), (90, 19.5), (101, 18),
             (104, 14.5), (104, 3)],
    glass=[[(13, 22.5), (26, 28.8), (36, 29.2), (36, 22.5)], [(38, 22.5), (38, 29.2), (50, 29.2), (53, 28.2), (62, 22.5)]],
    wheels=(21, 82), belt=21, door=(37, 66), tail=(0, 16), head=(100, 15), mirror=(63, 23),
    wing=_duck([(-2, 22.5), (9, 22), (1, 19.5)], (30, 28, 44)), stripe=None)
CAR_ORDER = ("ae86",)


def car_sprite(spec):
    """-> (body sprite, light sprite, meta). Wheels are separate sprites drawn underneath."""
    L = spec["L"]
    W = L + CAR_OX + 6
    img, emi = new(W, CAR_H), new(W, CAR_H)
    d = ImageDraw.Draw(img)

    def P(pts):
        return [(CAR_OX + int(round(x)), CAR_H - 1 - int(round(y))) for x, y in pts]

    body = spec["body"]
    hi = mix(body, (255, 255, 255), 0.55)
    d.polygon(P(spec["profile"] + [(0, 3)]), fill=A(body))
    a = np.asarray(img).copy()
    belt = spec["belt"]
    tt = spec.get("two_tone")
    for x in range(W):
        col = np.nonzero(a[:, x, 3])[0]
        if len(col) == 0:
            continue
        a[col[0], x, :3] = hi
        for y in col[1:]:
            yy = CAR_H - 1 - y
            if tt and yy <= 12:
                a[y, x, :3] = tt if yy < 12 else mix(tt, (255, 255, 255), 0.3)
            elif yy <= 7:
                a[y, x, :3] = scale(body, 0.55)
            elif yy <= 10:
                a[y, x, :3] = scale(body, 0.74)
            elif yy <= belt - 6:
                a[y, x, :3] = scale(body, 0.88)
            elif yy == belt:
                a[y, x, :3] = mix(body, (255, 255, 255), 0.32)
            elif yy == belt - 1:
                a[y, x, :3] = mix(body, (255, 255, 255), 0.12)
    img = Image.fromarray(a, "RGBA")
    d = ImageDraw.Draw(img)
    # glass, pillars, glints
    for gi, g in enumerate(spec["glass"]):
        d.polygon(P(g), fill=A(GLASS))
        xs = [q[0] for q in g]
        ys = [q[1] for q in g]
        gx = (min(xs) + max(xs)) / 2.0
        for k in (0, 3):
            d.line(P([(gx - 4 + k, min(ys) + 1), (gx + k, max(ys) - 1.5)]), fill=A(mix(GLASS, CYAN, 0.45 if k == 0 else 0.22)))
    # livery: a clean stripe along the flank, lower sill in the accent colour
    st = spec.get("stripe")
    wr, wf = spec["wheels"]
    if st:
        d.line(P([(wr + 14, 12), (wf - 14, 12)]), fill=A(st))
        d.line(P([(wr + 14, 11), (wf - 16, 11)]), fill=A(scale(st, 0.7)))
    # door seams, handle, mirror
    dx0, dx1 = spec["door"]
    d.line(P([(dx0, 6), (dx0, belt - 1)]), fill=A(scale(body, 0.6)))
    d.line(P([(dx1, 6), (dx1 - 1, belt - 1)]), fill=A(scale(body, 0.6)))
    d.line(P([(dx0 + 4, belt - 3), (dx0 + 7, belt - 3)]), fill=A(scale(body, 0.5)))
    mx, my = spec["mirror"]
    d.rectangle(P([(mx, my + 2)])[0] + P([(mx + 3, my)])[0], fill=A(scale(body, 0.75)))
    d.point(P([(mx, my + 2)])[0], fill=A(hi))
    if "vent" in spec:
        vx, vy = spec["vent"]
        for k in range(3):
            d.line(P([(vx + k * 2, vy), (vx + k * 2 + 1, vy + 3)]), fill=A(scale(body, 0.5)))
    # aero: splitter, canard, side skirt, diffuser, exhaust
    aero, aero2 = (18, 16, 26), (64, 58, 84)
    d.rectangle(P([(wf + 12, 4)])[0] + P([(L + 4, 3)])[0], fill=A(aero))
    d.line(P([(wf + 12, 4), (L + 4, 4)]), fill=A(aero2))
    d.line(P([(L - 6, 9), (L + 1, 7)]), fill=A(aero))
    d.line(P([(L - 6, 12), (L, 10.5)]), fill=A(aero))
    d.rectangle(P([(wr + 12, 4)])[0] + P([(wf - 12, 3)])[0], fill=A(aero))
    d.line(P([(wr + 12, 5), (wf - 12, 5)]), fill=A(aero2))
    d.rectangle(P([(-3, 5)])[0] + P([(wr - 12, 3)])[0], fill=A(aero))
    for k in range(-2, wr - 12, 3):
        d.line(P([(k, 6), (k, 3)]), fill=A(aero2))
    d.rectangle(P([(-2, 8)])[0] + P([(0, 7)])[0], fill=A((190, 190, 210)))
    # wheel wells + bolted over-fenders
    arr = np.asarray(img).copy()
    flare = mix(body, (255, 255, 255), 0.18)
    for wx in (wr, wf):
        cxp, cyp = CAR_OX + wx, CAR_H - 1 - WR
        for y in range(CAR_H):
            for x in range(W):
                dist = math.hypot(x - cxp, y - cyp)
                up = cyp - y
                if dist <= WR + 1.3 and up <= WR - 2:
                    arr[y, x] = (0, 0, 0, 0)                           # the well (wheel shows through)
                elif dist <= WR + 1.6 and up > WR - 2 and arr[y, x, 3]:
                    arr[y, x, :3] = (10, 8, 16)                        # shadow under the arch: tucked wheel
                elif WR + 1.6 < dist <= WR + 4.6 and up >= -1:
                    if dist > WR + 3.7:
                        arr[y, x] = scale(body, 0.5) + (255,) if up < WR + 3 else hi + (255,)
                    else:
                        arr[y, x] = flare + (255,)
        for k in range(7):                                             # rivets
            ang = math.radians(8 + k * 27.3)
            rx, ry = cxp - math.cos(ang) * (WR + 2.7), cyp - math.sin(ang) * (WR + 2.7)
            arr[int(round(ry)), int(round(rx))] = (24, 20, 34, 255)
    img = Image.fromarray(arr, "RGBA")
    d = ImageDraw.Draw(img)
    # wing
    wing = spec.get("wing")
    if wing == "hoop":
        col = spec["body"]
        d.line(P([(3, 23), (-3, 34)]), fill=A(scale(col, 0.7)), width=2)
        d.line(P([(15, 25), (13, 34)]), fill=A(scale(col, 0.55)), width=2)
        d.rectangle(P([(-5, 36)])[0] + P([(15, 34)])[0], fill=A(col))
        d.line(P([(-5, 36), (15, 36)]), fill=A(mix(col, (255, 255, 255), 0.6)))
        d.line(P([(-5, 34), (15, 34)]), fill=A(scale(col, 0.55)))
    elif wing:
        wing(d, P)
    # lamps
    ed = ImageDraw.Draw(emi)
    tails = spec.get("tails") or [spec["tail"]]
    for tx, ty in tails:
        (px, py), = P([(tx, ty)])
        d.rectangle([px, py - 1, px + 2, py + 1], fill=(255, 60, 60, 255))
        ed.rectangle([px, py - 1, px + 2, py + 1], fill=(255, 50, 50, 255))
    hx, hy = spec["head"]
    (px, py), = P([(hx, hy)])
    if spec.get("round_head"):
        d.ellipse([px - 3, py - 3, px + 2, py + 2], fill=(255, 248, 214, 255))
        d.arc([px - 4, py - 4, px + 3, py + 3], 0, 360, fill=A(scale(body, 0.6)))
        ed.ellipse([px - 2, py - 2, px + 1, py + 1], fill=(255, 246, 200, 255))
    else:
        d.rectangle([px - 3, py - 1, px + 2, py + 1], fill=(255, 248, 214, 255))
        d.point((px - 4, py - 1), fill=(190, 230, 255, 255))
        ed.rectangle([px - 2, py - 1, px + 2, py + 1], fill=(255, 246, 200, 255))
    meta = dict(w=W, h=CAR_H, ox=CAR_OX, L=L, wheels=spec["wheels"],
                tail=(CAR_OX + spec["tail"][0], CAR_H - 1 - spec["tail"][1]),
                head=(CAR_OX + hx, CAR_H - 1 - hy), glow=spec["glow"])
    return prem(img), light(emi, 1.6, 2, 0.5), meta


def wheel_sprite(rim, frame):
    """Deep-dish wheel, stretched tyre, 5 spokes; 4 frames make one spoke step."""
    s = 2 * WR + 3
    c = WR + 1
    img = new(s, s)
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, s - 1, s - 1], fill=(6, 5, 12, 255))                      # dark well behind
    d.ellipse([1, 1, s - 2, s - 2], fill=(16, 14, 24, 255))                    # tyre
    d.ellipse([3, 3, s - 4, s - 4], fill=A(mix(rim, (255, 255, 255), 0.5)))    # polished lip
    d.ellipse([4, 4, s - 5, s - 5], fill=A(scale(rim, 0.34)))                  # the dish
    for k in range(5):
        ang = math.radians(k * 72 + frame * 18)
        d.line([c, c, c + math.cos(ang) * (WR - 3.2), c + math.sin(ang) * (WR - 3.2)], fill=A(rim))
    d.ellipse([c - 1, c - 1, c + 1, c + 1], fill=A(scale(rim, 0.6)))
    d.point((c, c), fill=A((30, 28, 40)))
    d.point((3, c - 3), fill=(60, 56, 80, 255))
    return prem(img)


# >>> LB-SECTION
# ----------------------------------------------------------------------------
# Liberty Walk (LB-Works) traffic: small sprites, about 1/6 of a 1080p screen long (14 art px per metre).
# Side view facing right; x from the rear bumper, y up from the ground. No logo, no text, ever.
# Each model is told by its silhouette first: profile polygon, glass, intakes, wing, lamp shapes.
LB_H = 28                   # sprite height (room for the tallest wing)
LB_OX = 8                   # room at the rear for the wing
LB_D = 10                   # wheel diameter
INK = (12, 9, 22)           # intakes, deep shadow
AERO = (18, 16, 26)         # splitter, skirts, diffuser, wing planes
AERO2 = (70, 64, 92)
LB_GLASS = (40, 34, 86)     # lighter than the big car's glass: the cabin must read against the night road


def _gt_wing(x0, x1, y, posts, plate=None, ph=3):
    """Big bolt-on GT wing: dark plane from x0 to x1 at height y, uprights, end plate."""
    def f(d, P, body):
        pc = plate or body
        for px, py in posts:
            d.line(P([(px, py), (px - 1, y - 1)]), fill=A(AERO2))
        d.line(P([(x0, y), (x1, y)]), fill=A(scale(pc, 0.5)))
        d.line(P([(x0 - 1, y + 1), (x1 + 1, y + 1)]), fill=A(mix(pc, (255, 255, 255), 0.35)))
        d.polygon(P([(x0 - 1, y + 2), (x0 - 1, y - ph + 2), (x0 + 1, y - ph + 2), (x0 + 3, y + 2)]), fill=A(scale(pc, 0.8)))
        d.line(P([(x0 - 1, y + 2), (x0 + 3, y + 2)]), fill=A(mix(pc, (255, 255, 255), 0.6)))
    return f


def _poly(pts, col, top=True):
    """Body-colour add-on (ducktail, F40 wing slab) with a lit top edge."""
    def f(d, P, body):
        c = body if col is None else col
        d.polygon(P(pts), fill=A(c))
        if top:
            d.line(P([pts[0], pts[1]]), fill=A(mix(c, (255, 255, 255), 0.55)))
    return f


LB_CARS = {
    # Nissan GT-R R35: front engine three-box. Tall square nose, flat roof that drops hard at a kinked C-pillar,
    # short high boot, blunt tail with two round lamps
    "r35": dict(
        L=66, body=VIOLET, glow=CYAN, rim=(236, 232, 248), wheels=(14, 53),
        profile=[(0, 3), (0, 13), (1, 14.6), (6, 15.4), (13, 15.6), (17, 18.6), (22, 19.8), (36, 20.2), (39, 19.6), (47, 14.4),
                 (60, 13.8), (65, 12.8), (66, 11), (66, 3)],
        glass=[[(18, 15.4), (21, 18.6), (31, 19), (31, 15.4)], [(33, 15.4), (33, 19), (38, 18.6), (44, 15)]],
        ink=[[(43, 8), (44, 8), (45, 11), (44, 11)]],
        lines=[([(3, 14), (59, 13)], "hi2"), ([(31, 5), (31, 13)], "dk"), ([(45, 5), (44, 13)], "dk")],
        over=[_gt_wing(-5, 8, 23, ((4, 15), (9, 15)), None, 4)],
        head=[(63, 12), (64, 12), (64, 11), (65, 10)], tail=[(0, 12), (1, 12), (0, 11), (1, 11), (0, 8), (1, 8), (0, 7), (1, 7)],
        mirror=(43, 15)),
    # Ferrari F40: low wedge nose, flat louvred deck, the body-colour wing slab at roof height, black waist line, NACA duct
    "f40": dict(
        L=61, body=mix(CORAL, RED, 0.5), glow=PEACH, rim=(240, 236, 226), wheels=(12, 46),
        profile=[(0, 3), (0, 11.5), (6, 12), (14, 12.4), (22, 13), (26, 15.2), (33, 15.5), (43, 10.8), (52, 9),
                 (58, 7.2), (61, 6), (61, 2)],
        glass=[[(27, 11.4), (27, 14.8), (33, 14.8), (42, 10.8)], [(21, 12), (24, 13.6), (25, 14.2), (25, 12)]],
        ink=[[(20, 5), (23, 5), (24, 10), (22, 10)]],
        lines=[([(1, 7), (59, 7)], INK), ([(31, 9), (35, 10)], INK), ([(32, 8), (35, 9)], "dk"),
               ([(26, 4), (26, 11)], "dk"), ([(42, 4), (41, 10)], "dk"),
               ([(8, 11), (8, 11)], INK), ([(11, 11), (11, 11)], INK), ([(14, 11), (14, 11)], INK), ([(17, 11), (17, 11)], INK)],
        over=[_poly([(-3, 17), (6, 17), (9, 12), (0, 11)], None)],
        head=[(58, 6), (59, 6), (59, 5), (60, 5)], tail=[(0, 10), (0, 8)], mirror=(40, 12)),
    # Lamborghini Murcielago: one unbroken soft arc from the nose tip over a forward cabin down to a high cut tail,
    # tall slanted slot behind the door, raised shoulder flap, low wide wing
    "murci": dict(
        L=64, body=YELLOW, glow=VIOLET, rim=(52, 46, 70), wheels=(13, 50),
        profile=[(0, 4), (0, 10.5), (2, 12.2), (10, 13.4), (16, 14.2), (17, 15.2), (23, 15.6), (28, 16), (33, 16.2), (38, 15.2),
                 (44, 12.9), (50, 10.9), (57, 8.7), (62, 7), (64, 5.8), (64, 2)],
        glass=[[(25, 12.6), (28, 15.2), (34, 15.2), (43, 12)]],
        ink=[[(22, 4), (25, 4), (27, 10), (24, 10)], [(17, 12.6), (22, 12.6), (23, 14), (18, 14)]],
        lines=[([(43, 4), (42, 11)], "dk")],
        over=[_gt_wing(-3, 8, 16, ((3, 12.6), (7, 13)), None, 2)],
        head=[(59, 7), (60, 7), (61, 6), (60, 6)], tail=[(0, 10), (1, 10)], mirror=(41, 12.6)),
    # Lamborghini Aventador: straight facets, chiselled 2 px nose face, sharp roof peak, one big slanted hexagon intake
    # plus a shoulder slit, Y tail lamp, the huge tall LB wing
    "aventador": dict(
        L=64, body=CYAN, glow=CORAL, rim=(250, 246, 255), wheels=(13, 50),
        profile=[(1, 3), (0, 7), (0, 10), (3, 12.6), (13, 13), (24, 14.6), (31, 15.6), (35, 15.6), (46, 11.2), (58, 8),
                 (63, 6.3), (64, 5.4), (64, 2)],
        glass=[[(26, 12.6), (31, 14.8), (35, 14.8), (44, 11.2)]],
        ink=[[(19, 4), (26, 4), (29, 7), (26, 10), (21, 10), (18, 7)]],
        lines=[([(17, 12), (23, 12)], INK), ([(43, 9), (30, 10)], "hi2"), ([(43, 4), (43, 9)], "dk"),
               ([(3, 11), (15, 11)], "hi2")],
        over=[_gt_wing(-6, 9, 22, ((5, 13), (10, 13)), None, 5)],
        head=[(59, 7), (60, 7), (61, 6), (62, 6)], tail=[(0, 10), (1, 11), (1, 9)], mirror=(42, 12)),
    # McLaren 650S: round drooping nose with a crescent lamp, teardrop cabin, short round tail, one clean door
    # scallop curving up into a tall intake, LB ducktail instead of a strut wing
    "650s": dict(
        L=62, body=mix(PEACH, (255, 120, 20), 0.55), glow=YELLOW, rim=(44, 40, 60), wheels=(11, 48),
        profile=[(0, 5), (0, 10), (1, 12), (6, 13.2), (16, 15), (25, 16.6), (31, 16.6), (36, 15.2), (44, 11.6), (51, 11),
                 (56, 10), (60, 8.4), (62, 6.4), (62, 2)],
        glass=[[(23, 12.6), (26, 15.5), (32, 15.5), (36, 14.2), (42, 11.8)]],
        ink=[[(18, 5), (23, 5), (25, 11), (21, 11)]],
        lines=[([(42, 5), (34, 6), (28, 8), (26, 11)], "dk"), ([(43, 4), (43, 10)], "dk2")],
        over=[_poly([(-3, 15.4), (5, 14), (3, 12.4), (0, 12)], None)],
        head=[(60, 6), (59, 6), (60, 7), (59, 7), (58, 8), (57, 9)], tail=[(0, 10), (1, 10), (2, 11)], mirror=(40, 12.6)),
    # Ferrari 488: raised rear haunch carrying a deep two-level scoop split by a blade, lamp running up the front wing,
    # round tail lamp, ducktail + mid-height wing
    "488": dict(
        L=64, body=GREEN, glow=CYAN, rim=(250, 250, 255), wheels=(12, 49),
        profile=[(0, 4), (0, 10), (1, 12.6), (5, 13.6), (12, 14), (18, 14.2), (23, 15.2), (29, 16.5), (35, 16.5), (39, 15.4),
                 (47, 11.6), (55, 10.8), (60, 9.4), (63, 7.6), (64, 5.8), (64, 2)],
        glass=[[(26, 13), (29, 15.4), (35, 15.4), (39, 14.4), (45, 11.8)]],
        ink=[[(17, 5), (25, 5), (30, 8.5), (27, 12), (19, 12)]],
        lines=[([(18, 8), (28, 8)], "hi"), ([(43, 8), (31, 9)], "dk"), ([(44, 4), (44, 10)], "dk")],
        over=[_poly([(-2, 15), (5, 13.8), (2, 12), (0, 11.5)], None), _gt_wing(-4, 6, 19, ((3, 13.6), (7, 14)), None, 3)],
        head=[(60, 8), (59, 9), (58, 9), (57, 10), (56, 10)], tail=[(0, 10), (0, 11), (1, 10), (1, 11)], mirror=(43, 12.6)),
    # Porsche 964: the humped 911 flyline falling in one slope to the tail, flat front wing ending in an upright round
    # headlamp, short thick LB ducktail
    "964": dict(
        L=59, body=LAV, glow=LAV, rim=(255, 255, 255), wheels=(15, 47),
        profile=[(0, 4), (0, 9), (1, 11), (4, 12.5), (9, 14.4), (16, 16.6), (23, 18), (30, 18.5), (34, 17.6), (40, 13),
                 (53, 12.6), (56, 12), (58, 10), (59, 7), (59, 2)],
        glass=[[(18, 13.4), (22, 16), (27, 17.4), (28, 17.4), (28, 13.4)], [(30, 13.4), (30, 17.5), (33, 17), (38, 13.4)]],
        ink=[],
        lines=[([(29, 4), (29, 12)], "dk"), ([(39, 4), (38, 12)], "dk"), ([(2, 6), (8, 6)], "dk")],
        over=[_poly([(-2, 15.4), (6, 14.8), (4, 12.5), (0, 12)], None)],
        head=[(56, 10), (57, 10), (56, 11), (57, 11)], round_head=True, tail=[(0, 10), (1, 10), (2, 10)], mirror=(37, 13.5),
        blinker=(58, 6)),
}
LB_ORDER = ("964", "r35", "f40", "murci", "aventador", "650s", "488")


def lb_sprite(spec):
    """-> (body sprite, light sprite, meta). Wheels are separate sprites drawn underneath."""
    L = spec["L"]
    W = L + LB_OX + 4
    H = LB_H
    img, emi = new(W, H), new(W, H)
    d = ImageDraw.Draw(img)

    def P(pts):
        return [(LB_OX + int(round(x)), H - 1 - int(round(y))) for x, y in pts]

    body = spec["body"]
    hi = mix(body, (255, 255, 255), 0.55)
    cols = {"hi": hi, "hi2": mix(body, (255, 255, 255), 0.28), "dk": scale(body, 0.55), "dk2": scale(body, 0.78)}
    d.polygon(P(spec["profile"]), fill=A(body))
    a = np.asarray(img).copy()
    for x in range(W):
        col = np.nonzero(a[:, x, 3])[0]
        if len(col) == 0:
            continue
        a[col[0], x, :3] = hi
        for y in col[1:]:
            yy = H - 1 - y
            if yy <= 3:
                a[y, x, :3] = scale(body, 0.5)
            elif yy <= 5:
                a[y, x, :3] = scale(body, 0.72)
            elif yy <= 7:
                a[y, x, :3] = scale(body, 0.88)
    img = Image.fromarray(a, "RGBA")
    d = ImageDraw.Draw(img)
    for g in spec["glass"]:
        d.polygon(P(g), fill=A(LB_GLASS))
        xs = [q[0] for q in g]
        ys = [q[1] for q in g]
        gx = (min(xs) + max(xs)) / 2.0
        d.line(P([(gx - 1, min(ys) + 1), (gx + 1, max(ys) - 1)]), fill=A(mix(LB_GLASS, CYAN, 0.55)))
    for pts in spec.get("ink", ()):
        d.polygon(P(pts), fill=A(INK))
    for pts, c in spec.get("lines", ()):
        d.line(P(pts), fill=A(cols.get(c, c) if isinstance(c, str) else c))
    mx, my = spec["mirror"]
    d.line(P([(mx, my), (mx + 1, my)]), fill=A(scale(body, 0.7)))
    d.point(P([(mx + 1, my + 1)])[0], fill=A(hi))
    # aero: splitter, side skirt, diffuser, exhaust
    wr, wf = spec["wheels"]
    d.line(P([(wf + 6, 2), (L + 2, 2)]), fill=A(AERO))
    d.line(P([(wf + 6, 3), (L + 1, 3)]), fill=A(AERO2))
    d.line(P([(L - 2, 6), (L + 1, 5)]), fill=A(AERO))                       # canard
    d.rectangle(P([(wr + 6, 3)])[0] + P([(wf - 7, 2)])[0], fill=A(AERO))
    d.line(P([(wr + 6, 3), (wf - 7, 3)]), fill=A(AERO2))
    d.rectangle(P([(-1, 4)])[0] + P([(wr - 7, 2)])[0], fill=A(AERO))
    for k in range(0, wr - 6, 2):
        d.point(P([(k, 3)])[0], fill=A(AERO2))
    d.point(P([(-1, 5)])[0], fill=A((190, 190, 210)))
    # wheel wells + bolted over-fenders
    arr = np.asarray(img).copy()
    flare = scale(body, 0.74)
    R = LB_D / 2.0
    for wx in (wr, wf):
        cxp, cyp = LB_OX + wx - 0.5, H - 1 - (R - 0.5)
        for y in range(H):
            for x in range(W):
                dist = math.hypot(x - cxp, y - cyp)
                up = cyp - y
                if dist <= R + 0.7 and up <= R - 1.5:
                    arr[y, x] = (0, 0, 0, 0)                           # the well (wheel shows through)
                elif dist <= R + 0.7 and arr[y, x, 3]:
                    arr[y, x, :3] = (10, 8, 16)                        # tyre tucked under the arch
                elif R + 0.7 < dist <= R + 2.6 and up >= -1.5:
                    arr[y, x] = (mix(body, (255, 255, 255), 0.3) if (dist > R + 1.75 and up > R + 0.4) else flare) + (255,)
        for k in range(4):                                             # rivets: bright bolt heads
            ang = math.radians(22 + k * 45.3)
            rx, ry = cxp - math.cos(ang) * (R + 1.3), cyp - math.sin(ang) * (R + 1.3)
            arr[int(round(ry)), int(round(rx))] = mix(body, (255, 255, 255), 0.75) + (255,)
    img = Image.fromarray(arr, "RGBA")
    d = ImageDraw.Draw(img)
    for f in spec.get("over", ()):
        f(d, P, body)
    # lamps
    ed = ImageDraw.Draw(emi)
    for tx, ty in spec["tail"]:
        (px, py), = P([(tx, ty)])
        d.point((px, py), fill=(255, 60, 60, 255))
        ed.point((px, py), fill=(255, 50, 50, 255))
    for hx, hy in spec["head"]:
        (px, py), = P([(hx, hy)])
        d.point((px, py), fill=(255, 248, 214, 255))
        ed.point((px, py), fill=(255, 246, 200, 255))
    if spec.get("round_head"):
        (px, py), = P([spec["head"][0]])
        d.arc([px - 1, py - 2, px + 2, py + 1], 0, 360, fill=A(scale(body, 0.55)))
    if "blinker" in spec:
        d.point(P([spec["blinker"]])[0], fill=A(PEACH))
    tx, ty = spec["tail"][0]
    hx, hy = spec["head"][0]
    meta = dict(w=W, h=H, ox=LB_OX, L=L, wheels=spec["wheels"], small=True, wd=LB_D,
                tail=(LB_OX + tx, H - 1 - int(round(ty))), head=(LB_OX + hx, H - 1 - int(round(hy))), glow=spec["glow"])
    return prem(img), light(emi, 1.2, 2, 0.45), meta


def lb_wheel(rim, frame):
    """Wide deep-dish rim on a thin stretched tyre, 10 px across, 4 spokes; 4 frames make one spoke step."""
    s = LB_D
    c = (s - 1) / 2.0
    arr = np.zeros((s, s, 4), dtype=np.uint8)
    lip = mix(rim, (255, 255, 255), 0.5)
    dish = (30, 26, 44)
    if sum(rim) <= 300:
        lip, rim = (150, 144, 176), (104, 98, 130)
    for y in range(s):
        for x in range(s):
            dist = math.hypot(x - c, y - c)
            if dist > s / 2.0 + 0.1:
                continue
            ang = (math.degrees(math.atan2(y - c, x - c)) - frame * 22.5 + 10.0) % 90.0
            if dist > 3.9:
                arr[y, x] = (14, 12, 22, 255)                           # tyre
            elif dist > 2.9:
                arr[y, x] = lip + (255,)                                # polished lip
            elif dist > 1.2:
                arr[y, x] = (rim if ang < 20 else dish) + (255,)        # deep dish, 4 spokes
            else:
                arr[y, x] = rim + (255,)                                # hub
    return prem(Image.fromarray(arr, "RGBA"))


# <<< LB-SECTION
# ----------------------------------------------------------------------------
# Characters, cat, crows
PALC = {
    "k": (70, 48, 124), "h": (132, 100, 204), "w": (232, 226, 244), "W": CREAM, "g": (170, 160, 196),
    "c": CYAN, "j": LAV, "J": (124, 100, 196), "r": CORAL, "R": (190, 58, 72), "s": (255, 206, 170),
    "S": (226, 160, 130), "p": (44, 38, 78), "P": (30, 26, 56), "C": (0, 214, 230), "y": YELLOW, "o": PEACH,
    "n": (28, 22, 44), "N": (92, 78, 140), "b": (255, 190, 80),
}

GIRL_BACK = [
    "wwwwww",
    "wwkkkkkkww",
    "wkkkhhkkkkkw",
    "wkkhhkkkkkkkkw",
    "WWkkhkkkkkkkkkWW",
    "WWWkkkkkkkkkkkkWWW",
    "WcWkkkkkkkkkkkkWcW",
    "WWWkkkkkkkkkkkkWWW",
    "ggkkkkkkkkkkkkgg",
    "kkkkkkkkkkkkkk",
    "kkkkkkkkkkkkkk",
    "kkkkkkkkkkkk",
    "rrrrrrrrrrrrrr",
    "rrrrrrrrrrrrrrrr",
    "RRRRRRRRRRRRRRRR",
    "jjjjjjjjjjjjjjjjjj",
    "jjjjjjjjjjjjjjjjjjjj",
    "jjjjjjjjjjjjjjjjjjjj",
    "jjJjjjjjjjjjjjjjjjJjjj",
    "jjJjjjjjjjjjjjjjjjJjjj",
    "jjJjjjjjjjjjjjjjjjJjjj",
    "jjJjjjjjjjjjjjjjjjJjjj",
    "jjJjjjjjjjjjjjjjjjJjjj",
    "jjJjjjjjjjjjjjjjjjJjjj",
    "jjJJjjjjjjjjjjjjjJJjjj",
    "JJJJJJJJJJJJJJJJJJJJ",
]
SCARF = [
    ["....rrrrr...", ".rrrrrrrrrrr", "rrr...RRrrrr", ".........RRr"],
    [".rrrr.......", "rrrrrrrrr...", "....RRrrrrrr", "........RRrr"],
    ["............", "..rrrrrr....", "rrrrRRrrrrrr", "rr......RRrr"],
]
HAIR = [["kk..", ".kkk", "..kk"], ["k...", "kkk.", ".kkk"], ["....", "kkkk", "..kk"]]

CAT = [
    "W.....W..",
    "WW...WW..",
    "WWWWWWW..",
    "WWWWWWg..",
    "WWWWWWg..",
    ".WWWWg...",
    "WWWWWWg..",
    "WWWWWWWg.",
    "WWWWWWWg.",
    "WWWWWWWg.",
    "WWWWWWWg.",
    ".WWWWWg..",
]
CAT_TAIL = [
    ["....WW", "...WW.", "..WW..", ".WW...", "WW...."],
    [".....W", "....WW", "...WW.", ".WWW..", "WW...."],
    ["......", "......", "....WW", ".WWWW.", "WW...."],
]

GIRL_SIDE = [
    "....kkwwkkk...",
    "...kkkwwkkkk..",
    "..kkkkwwkkkkk.",
    "..kkkkWWkkkss.",
    "..kkkWWWWkssss",
    "..kkkWcWWsssss",
    "..kkkWWWWssss.",
    "..kkkkWWksss..",
    "..kkkkkkkss...",
    "...kkkkk.ss...",
    "...kkk.rrrr...",
    "....rrrrrrrr..",
    "...jjRRRRRjj..",
    "..jjjjjjjjjjj.",
    "..jjjjjjjjjjj.",
    "..jjJjjjjjjjj.",
    "..jjJjjjjjjjj.",
    "..jjJjjjjjssCC",
    "..jjJJJJJJssCC",
    "..jjjjjjjjj.CC",
    "..jjjjjjjjj...",
    "..jjjjjjjjj...",
    "..jjjjjjjjj...",
    "..jjjjjjjjj...",
    "..JJJJJJJJJ...",
    "..ppppppppp...",
    "..ppppppppp...",
    "..pppp.pppp...",
    "..pppp.pppp...",
    "..pppp.pppp...",
    "..pppp..pppp..",
    "..pppp..pppp..",
    "..pppp..pppp..",
    "..pppp...pppp.",
    "..pppp...pppp.",
    "..pppp...pppp.",
    "..PPPP...PPPP.",
    "..WWWW...WWWW.",
    ".WWWWW...WWWWW",
    ".ggggg...ggggg",
]
HAIR_SIDE = [["kk.", ".kk", "..k"], ["k..", "kkk", "..k"], ["...", "kkk", ".kk"]]

CROW = ["..nn....", ".nnNn...", "bnnnn...", ".nnnnn..", ".nnnnnn.", "..nnnnnn", "...n.n.."]
CROW_FLY = [
    ["n.........n", "nn.......nn", ".nnn...nnn.", "..nnNnnnn..", "...nnnnb...", "....nn....."],
    ["...........", "...........", "..nnNnnnb..", ".nnnnnnnn..", "nnn.nn.nnn.", "n.......nn."],
]


def people():
    out = {}
    out["girl"] = prem(ascii_img(GIRL_BACK, PALC))
    for i, f in enumerate(SCARF):
        out["scarf%d" % i] = prem(ascii_img(f, PALC))
    for i, f in enumerate(HAIR):
        out["hair%d" % i] = prem(ascii_img(f, PALC))
    out["cat"] = prem(ascii_img(CAT, PALC))
    for i, f in enumerate(CAT_TAIL):
        out["tail%d" % i] = prem(ascii_img(f, PALC))
    out["girl2"] = prem(ascii_img(GIRL_SIDE, PALC))
    for i, f in enumerate(HAIR_SIDE):
        out["hairs%d" % i] = prem(ascii_img(f, PALC))
    out["crow"] = prem(ascii_img(CROW, PALC))
    for i, f in enumerate(CROW_FLY):
        out["crowfly%d" % i] = prem(ascii_img(f, PALC))
    led = np.zeros((5, 5, 4), dtype=np.uint8)                     # headphone light
    led[2, 2, :3] = CYAN
    for dx, dy in ((1, 2), (3, 2), (2, 1), (2, 3)):
        led[dy, dx, :3] = scale(CYAN, 0.35)
    out["led"] = led
    return out


# ----------------------------------------------------------------------------
# Near street: utility poles and sagging wires, vending machines, level crossing, lanterns,
# konbini, a rooftop to sit on. One long periodic layer in front of the expressway.
STREET_PERIOD = 2560
POLE_STEP = 160
POLE_TOP = 118
ROOF_X, ROOF_W, ROOF_TOP = 430, 190, 190
CROSS_X = 930
STALL_X = 1290
KONBINI_X = 1730
PARK_X = 1880                 # parked car (layer x of its sprite)


def wire_y(x, sag, y0):
    """Height of a wire hanging between two consecutive poles."""
    u = (x % POLE_STEP) / float(POLE_STEP)
    return y0 + sag * 4 * u * (1 - u)


WIRES = ((POLE_TOP + 4, 9), (POLE_TOP + 5, 13), (POLE_TOP + 12, 7), (POLE_TOP + 13, 11), (POLE_TOP + 25, 5))


def lantern_sprite():
    w, h = 9, 12
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    d.rectangle([3, 0, 5, 1], fill=(30, 24, 36, 255))
    d.ellipse([0, 1, 8, 10], fill=A(RED))
    d.rectangle([3, 10, 5, 11], fill=(30, 24, 36, 255))
    for y in (3, 5, 7):
        d.line([1, y, 7, y], fill=A((168, 30, 34)))
    d.line([2, 3, 2, 7], fill=A((255, 120, 96)))
    e.ellipse([1, 2, 7, 9], fill=A((255, 96, 60), 150))
    e.rectangle([3, 4, 5, 7], fill=A((255, 170, 90)))
    return prem(img), light(emi, 2.4, 3, 0.55)


def vending(d, e, x, kind):
    """One vending machine standing on the pavement (13 wide, 23 tall)."""
    y1 = GROUND - 1
    y0 = y1 - 22
    body = ((236, 236, 244), (214, 44, 48), (52, 96, 226))[kind % 3]
    d.rectangle([x, y0, x + 12, y1], fill=A(body))
    d.line([x, y0, x + 12, y0], fill=A(mix(body, (255, 255, 255), 0.6)))
    d.line([x + 12, y0, x + 12, y1], fill=A(scale(body, 0.6)))
    d.rectangle([x + 1, y0 + 2, x + 11, y0 + 13], fill=(200, 220, 235, 255))
    e.rectangle([x + 1, y0 + 2, x + 11, y0 + 13], fill=A((214, 240, 255), 235))
    cols = (CORAL, YELLOW, CYAN, GREEN, PEACH, VIOLET, (255, 255, 255), BLUE)
    for r in range(3):
        for c in range(5):
            cc = cols[(r * 3 + c + kind) % len(cols)]
            d.rectangle([x + 2 + c * 2, y0 + 3 + r * 4, x + 2 + c * 2, y0 + 5 + r * 4], fill=A(cc))
            e.rectangle([x + 2 + c * 2, y0 + 3 + r * 4, x + 2 + c * 2, y0 + 5 + r * 4], fill=A(cc))
    d.rectangle([x + 2, y0 + 16, x + 8, y0 + 20], fill=(24, 22, 34, 255))
    d.rectangle([x + 10, y0 + 15, x + 11, y0 + 17], fill=(40, 40, 60, 255))
    e.point((x + 10, y0 + 15), fill=A(GREEN))
    # light spilled on the pavement
    for k, ww in enumerate((9, 6, 3)):
        e.line([x + 6 - ww, y1 + 2 + k, x + 6 + ww, y1 + 2 + k], fill=A((150, 190, 220), 110 - 30 * k))


def street():
    period = STREET_PERIOD
    img, emi = new(period, H0), new(period, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    meta = dict(lanterns=[], crows=[])
    pole, pole_hi, pole_dk = (86, 78, 116), (150, 138, 190), (44, 38, 66)
    wire = (64, 56, 96)
    # pavement: a kerb line, then black
    d.rectangle([0, GROUND, period - 1, H0 - 1], fill=(8, 6, 14, 255))
    d.line([0, GROUND, period - 1, GROUND], fill=(74, 66, 104, 255))
    for x in range(0, period, 16):
        d.point((x, GROUND + 2), fill=(40, 36, 60, 255))
    # wires first (behind everything)
    for y0, sag in WIRES:
        for x in range(period):
            y = int(round(wire_y(x, sag, y0)))
            d.point((x, y), fill=A(wire))
    npoles = period // POLE_STEP
    for i in range(npoles):
        x = i * POLE_STEP
        d.rectangle([x - 1, POLE_TOP, x + 1, GROUND - 1], fill=A(pole))
        d.line([x - 1, POLE_TOP, x - 1, GROUND - 1], fill=A(pole_hi))
        d.line([x + 1, POLE_TOP, x + 1, GROUND - 1], fill=A(pole_dk))
        for ay, half in ((POLE_TOP + 4, 11), (POLE_TOP + 12, 8)):                 # cross-arms + insulators
            d.rectangle([x - half, ay, x + half, ay + 1], fill=A(pole))
            d.line([x - half, ay, x + half, ay], fill=A(pole_hi))
            for ix in (-half, -half // 2, half // 2, half):
                d.rectangle([x + ix, ay - 2, x + ix, ay - 1], fill=(210, 204, 230, 255))
        if i % 3 == 0:                                                              # transformer
            d.rectangle([x + 2, POLE_TOP + 17, x + 8, POLE_TOP + 27], fill=A(pole))
            d.line([x + 2, POLE_TOP + 17, x + 8, POLE_TOP + 17], fill=A(pole_hi))
            d.line([x + 8, POLE_TOP + 18, x + 8, POLE_TOP + 27], fill=A(pole_dk))
        if i % 2 == 1:                                                              # street lamp
            ly = POLE_TOP + 36
            d.line([x + 1, ly, x + 10, ly - 2], fill=A(pole))
            d.rectangle([x + 8, ly - 1, x + 12, ly - 1], fill=A(pole_hi))
            e.rectangle([x + 8, ly, x + 12, ly], fill=A((210, 240, 255)))
            for k in range(1, 60):                                                   # stepped light cone
                hw = 2 + k * 0.33
                al = int(math.floor(max(0.0, 1 - k / 60.0) * 4) / 4.0 * 34)
                if al:
                    e.line([x + 10 - hw, ly + k, x + 10 + hw, ly + k], fill=A((170, 200, 255), al))
        d.line([x, POLE_TOP + 25, x - 14, GROUND - 1], fill=A(pole_dk)) if i % 4 == 2 else None   # guy wire
    # vending machines
    for vx, kinds in ((96, (0, 1, 2)), (1100, (2, 0)), (2330, (1, 0, 2))):
        for k, kind in enumerate(kinds):
            vending(d, e, vx + k * 15, kind)
    # level crossing: striped post, crossbuck, two lamps (they blink: drawn by the scene), barrier
    cx = CROSS_X
    yb = GROUND - 1
    blk, yel = (44, 40, 58), (255, 216, 92)

    def both(box, c, glowa=0):
        d.rectangle(box, fill=A(c))
        if glowa:
            e.rectangle(box, fill=A(c, glowa))
    for i in range(0, 52):
        c = yel if (i // 5) % 2 == 0 else blk
        both([cx, yb - i, cx + 1, yb - i], c, 70 if c == yel else 0)
    ccy = yb - 47
    for k in range(-11, 12):                                         # crossbuck: two thick striped bars
        c = yel if (abs(k) // 3) % 2 == 0 else blk
        for sg in (-1, 1):
            yy = ccy + int(round(sg * k * 0.62))
            both([cx + k, yy - 1, cx + k + 1, yy + 1], c, 80 if c == yel else 0)
    d.rectangle([cx - 10, yb - 35, cx + 11, yb - 26], fill=A(blk))
    d.rectangle([cx - 10, yb - 35, cx + 11, yb - 26], outline=(110, 102, 140, 255))
    for lx in (cx - 8, cx + 5):
        d.ellipse([lx, yb - 33, lx + 4, yb - 29], fill=(120, 26, 30, 255))
    meta["cross_lamps"] = ((cx - 8, yb - 33), (cx + 5, yb - 33))
    d.rectangle([cx - 5, yb - 18, cx + 6, yb - 8], fill=(78, 72, 104, 255))        # barrier motor box
    d.line([cx - 5, yb - 18, cx + 6, yb - 18], fill=(140, 130, 180, 255))
    for k in range(0, 86):                                           # the barrier, lowered
        c = yel if (k // 7) % 2 == 0 else blk
        both([cx + 6 + k, yb - 15, cx + 6 + k, yb - 13], c, 80 if c == yel else 0)
    for k in range(20, 86, 22):
        d.line([cx + 6 + k, yb - 12, cx + 6 + k, yb - 8], fill=A(yel))
    d.rectangle([cx + 92, yb - 17, cx + 94, yb], fill=(78, 72, 104, 255))
    # rails across the pavement
    d.rectangle([cx + 18, GROUND, cx + 80, GROUND + 1], fill=(150, 142, 186, 255))
    # yatai / izakaya stall: plain noren, warm light, three lanterns
    sx = STALL_X
    sw, sh = 78, 42
    y0 = GROUND - sh
    wood, wood2 = (92, 60, 50), (58, 38, 36)
    d.rectangle([sx, y0 + 6, sx + sw, GROUND - 1], fill=A(wood2))
    d.rectangle([sx + 4, y0 + 12, sx + sw - 4, GROUND - 12], fill=(250, 196, 120, 255))
    e.rectangle([sx + 4, y0 + 12, sx + sw - 4, GROUND - 12], fill=A((255, 190, 110), 230))
    for k in range(3):                                               # silhouettes at the counter
        hx = sx + 16 + k * 20
        d.ellipse([hx, GROUND - 26, hx + 6, GROUND - 20], fill=(40, 28, 36, 255))
        d.rectangle([hx - 2, GROUND - 20, hx + 8, GROUND - 12], fill=(40, 28, 36, 255))
        e.ellipse([hx, GROUND - 26, hx + 6, GROUND - 20], fill=(40, 22, 12, 255))
        e.rectangle([hx - 2, GROUND - 20, hx + 8, GROUND - 12], fill=(40, 22, 12, 255))
    d.rectangle([sx + 2, GROUND - 12, sx + sw - 2, GROUND - 1], fill=A(wood))
    d.line([sx + 2, GROUND - 12, sx + sw - 2, GROUND - 12], fill=A(mix(wood, (255, 255, 255), 0.35)))
    e.rectangle([sx + 2, GROUND - 12, sx + sw - 2, GROUND - 1], fill=(30, 16, 8, 255))
    d.polygon([(sx - 6, y0 + 6), (sx + sw + 6, y0 + 6), (sx + sw, y0), (sx, y0)], fill=A(wood))   # roof
    d.line([sx - 6, y0 + 6, sx + sw + 6, y0 + 6], fill=A(wood2))
    d.line([sx, y0, sx + sw, y0], fill=A(mix(wood, (255, 255, 255), 0.4)))
    noren = (44, 58, 150)
    for k in range(5):                                               # noren: plain cloth, one dot each
        nx = sx + 5 + k * 14
        d.rectangle([nx, y0 + 7, nx + 11, y0 + 19], fill=A(noren))
        d.line([nx, y0 + 19, nx + 11, y0 + 19], fill=A(scale(noren, 0.6)))
        d.ellipse([nx + 4, y0 + 11, nx + 7, y0 + 14], fill=A(CREAM))
        e.rectangle([nx, y0 + 7, nx + 11, y0 + 19], fill=A(noren, 70))
    for lx in (sx - 4, sx + sw // 2 - 4, sx + sw - 5):
        meta["lanterns"].append((lx, y0 + 7))
    for k, ww in enumerate((40, 30, 18)):
        e.line([sx + sw // 2 - ww, GROUND + 2 + k, sx + sw // 2 + ww, GROUND + 2 + k], fill=A((255, 180, 110), 120 - 34 * k))
    # a string of lanterns between two poles, right of the stall
    x0s = 1440
    for k in range(1, 8):
        lx = x0s + k * 20
        ly = int(round(wire_y(lx, 16, POLE_TOP + 40)))
        meta["lanterns"].append((lx - 4, ly + 1))
    for x in range(x0s, x0s + POLE_STEP):
        d.point((x, int(round(wire_y(x, 16, POLE_TOP + 40)))), fill=A(wire))
    # konbini: lit glass front, three colour bands instead of a name
    kx = KONBINI_X
    kw, kh = 124, 50
    y0 = GROUND - kh
    d.rectangle([kx, y0, kx + kw, GROUND - 1], fill=(206, 208, 220, 255))
    d.line([kx, y0, kx + kw, y0], fill=(255, 255, 255, 255))
    for k, c in enumerate((CYAN, CREAM, PEACH)):
        d.rectangle([kx, y0 + 2 + k * 3, kx + kw, y0 + 4 + k * 3], fill=A(c))
        e.rectangle([kx, y0 + 2 + k * 3, kx + kw, y0 + 4 + k * 3], fill=A(c, 230))
    gy0, gy1 = y0 + 13, GROUND - 4
    d.rectangle([kx + 3, gy0, kx + kw - 3, gy1], fill=(236, 246, 255, 255))
    e.rectangle([kx + 3, gy0, kx + kw - 3, gy1], fill=A((226, 244, 255), 240))
    prod = (CORAL, YELLOW, CYAN, GREEN, PEACH, VIOLET, BLUE, CREAM)
    for s in range(4):                                               # shelves
        shx = kx + 8 + s * 30
        if 50 < shx - kx < 76:
            continue
        for r in range(4):
            yy = gy0 + 4 + r * 7
            d.rectangle([shx, yy + 4, shx + 20, yy + 5], fill=(120, 124, 150, 255))
            e.rectangle([shx, yy + 4, shx + 20, yy + 5], fill=(70, 74, 96, 255))
            for c in range(7):
                cc = prod[(s * 5 + r * 3 + c) % len(prod)]
                d.rectangle([shx + c * 3, yy, shx + c * 3 + 1, yy + 3], fill=A(cc))
                e.rectangle([shx + c * 3, yy, shx + c * 3 + 1, yy + 3], fill=A(scale(cc, 0.8)))
    for mx in (kx + 3, kx + 33, kx + 56, kx + 70, kx + 84, kx + kw - 3):          # mullions; door in the middle
        d.line([mx, gy0, mx, gy1], fill=(70, 74, 96, 255))
        e.line([mx, gy0, mx, gy1], fill=(30, 32, 44, 255))
    d.rectangle([kx, gy1 + 1, kx + kw, GROUND - 1], fill=(120, 124, 150, 255))
    for k, ww in enumerate((66, 54, 38, 20)):
        e.line([kx + kw // 2 - ww, GROUND + 1 + k, kx + kw // 2 + ww, GROUND + 1 + k], fill=A((190, 220, 255), 130 - 28 * k))
    px = kx - 20                                                     # pole sign with the same bands
    d.rectangle([px, y0 - 30, px + 1, GROUND - 1], fill=A(pole))
    d.rectangle([px - 8, y0 - 46, px + 9, y0 - 29], fill=(30, 30, 44, 255))
    for k, c in enumerate((CYAN, CREAM, PEACH)):
        d.rectangle([px - 6, y0 - 44 + k * 5, px + 7, y0 - 41 + k * 5], fill=A(c))
        e.rectangle([px - 6, y0 - 44 + k * 5, px + 7, y0 - 41 + k * 5], fill=A(c))
    bx = kx + kw + 6                                                  # bins
    for k, c in enumerate(((70, 110, 200), (200, 80, 70))):
        d.rectangle([bx + k * 8, GROUND - 11, bx + k * 8 + 6, GROUND - 1], fill=A(c))
        d.line([bx + k * 8, GROUND - 11, bx + k * 8 + 6, GROUND - 11], fill=A(mix(c, (255, 255, 255), 0.5)))
    # rooftop in the foreground (the girl and the cat sit on its edge)
    rx, rw, rt = ROOF_X, ROOF_W, ROOF_TOP
    roof, roof_hi = (12, 9, 20), (120, 104, 176)
    d.rectangle([rx, rt, rx + rw, H0 - 1], fill=A(roof))
    d.line([rx, rt, rx + rw, rt], fill=A(roof_hi))
    d.line([rx, rt + 1, rx + rw, rt + 1], fill=(52, 44, 84, 255))
    d.line([rx, rt, rx, H0 - 1], fill=(52, 44, 84, 255))
    for wx in range(rx + 10, rx + rw - 12, 18):                      # a few dim windows below
        for wy in (rt + 12, rt + 26):
            lit = h32(wx, wy, 3) < 0.3
            d.rectangle([wx, wy, wx + 8, wy + 6], fill=(34, 28, 56, 255))
            if lit:
                e.rectangle([wx, wy, wx + 8, wy + 6], fill=A(PEACH, 200))
    tx = rx + 140                                                     # water tank on legs
    d.rectangle([tx, rt - 26, tx + 22, rt - 8], fill=(58, 50, 92, 255))
    for k in range(3):
        d.line([tx + 1, rt - 22 + k * 5, tx + 21, rt - 22 + k * 5], fill=(40, 34, 64, 255))
    d.line([tx, rt - 26, tx + 22, rt - 26], fill=A(roof_hi))
    d.line([tx, rt - 26, tx, rt - 8], fill=(86, 76, 130, 255))
    for lx in (tx + 2, tx + 20):
        d.line([lx, rt - 8, lx, rt - 1], fill=(52, 44, 84, 255))
    ax = rx + 14                                                      # AC units
    for k in range(2):
        d.rectangle([ax + k * 20, rt - 11, ax + k * 20 + 15, rt - 1], fill=(40, 34, 64, 255))
        d.line([ax + k * 20, rt - 11, ax + k * 20 + 15, rt - 11], fill=(100, 88, 150, 255))
        d.ellipse([ax + k * 20 + 3, rt - 9, ax + k * 20 + 10, rt - 2], outline=(86, 76, 130, 255))
    d.line([rx + 176, rt - 40, rx + 176, rt - 1], fill=(64, 56, 100, 255))              # antenna
    for k in range(3):
        d.line([rx + 170, rt - 38 + k * 5, rx + 182, rt - 38 + k * 5], fill=(64, 56, 100, 255))
    meta["antenna"] = (rx + 176, rt - 41)
    meta["girl"] = (rx + 70, rt)                                       # she sits on the parapet
    meta["cat"] = (rx + 104, rt)
    # crows: (x, wire index) -> they sit on the wires
    for cxw, wi in ((250, 0), (266, 0), (1030, 2), (1600, 1), (1618, 1), (2150, 0)):
        y0w, sag = WIRES[wi]
        meta["crows"].append((cxw, int(round(wire_y(cxw + 3, sag, y0w)))))
    row0, (img, emi) = crop_rows(img, emi)
    return dict(body=prem(img), light=light(emi, 2.6, 3, 0.45), row0=row0, period=period, meta=meta)


# ----------------------------------------------------------------------------
# Small effect sprites
def fx():
    out = {}
    out["white"] = np.full((4, 4, 4), 255, dtype=np.uint8)

    def disc(r, steps):
        s = 2 * r + 1
        g = np.zeros((s, s, 4), dtype=np.uint8)
        yy, xx = np.mgrid[0:s, 0:s]
        v = np.clip(1 - np.hypot(xx - r, yy - r) / (r + 0.5), 0, 1)
        g[..., :3] = (np.floor(v * steps) / steps * 255)[..., None]
        return g
    out["glow3"] = disc(3, 3)
    out["glow7"] = disc(7, 4)
    out["glow14"] = disc(14, 4)
    # headlight beam: stepped cone
    L, h = 60, 13
    b = np.zeros((h, L, 4), dtype=np.uint8)
    for x in range(L):
        fall = (1 - x / float(L)) ** 1.4
        spread = 0.8 + x * (h / 2.0) / L
        for y in range(h):
            v = max(0.0, 1 - abs(y - 3) / spread)
            b[y, x, :3] = int(math.floor(fall * v * 5) / 5.0 * 150)
    out["beam"] = b
    # tail-light trail: steps fading to the left
    tr = np.zeros((3, 72, 4), dtype=np.uint8)
    t = np.floor(np.linspace(0, 1, 72) ** 1.6 * 7) / 7.0
    tr[0, :, :3] = (t * 255)[:, None]
    tr[1, :, :3] = (t * 255)[:, None]
    tr[2, :, :3] = (t * 120)[:, None]
    out["trail"] = tr
    # pool of light on the road (underglow, lamps)
    pw, ph = 64, 9
    p = np.zeros((ph, pw, 4), dtype=np.uint8)
    for y in range(ph):
        for x in range(pw):
            v = max(0.0, 1 - ((x - pw / 2.0) / (pw / 2.0)) ** 2) * (1 - y / float(ph))
            p[y, x, :3] = int(math.floor(v * 4) / 4.0 * 255)
    out["pool"] = p
    sp = np.zeros((7, 7, 4), dtype=np.uint8)                     # star sparkle
    for k in range(7):
        v = 255 if k == 3 else 150 if k in (2, 4) else 70
        sp[3, k, :3] = np.maximum(sp[3, k, :3], v)
        sp[k, 3, :3] = np.maximum(sp[k, 3, :3], v)
    out["sparkle"] = sp
    me = np.zeros((14, 28, 4), dtype=np.uint8)                   # shooting star, head at the right-bottom
    for k in range(28):
        y = k // 2
        v = int((k / 27.0) ** 1.5 * 255)
        me[y, k, :3] = v
        if k > 20:
            me[min(13, y + 1), k, :3] = v // 2
    out["meteor"] = me
    for i in range(2):                                           # lightning bolts (dry thunder effect)
        rng = random.Random(SEED + 300 + i)
        b = new(40, 96)
        d = ImageDraw.Draw(b)
        x, y = 20.0, 0.0
        while y < 92:
            nx, ny = x + rng.uniform(-6, 6), y + rng.uniform(5, 11)
            d.line([x, y, nx, ny], fill=(255, 255, 255, 255))
            if rng.random() < 0.25:
                d.line([nx, ny, nx + rng.uniform(-10, 10), ny + rng.uniform(6, 14)], fill=(170, 170, 170, 255))
            x, y = nx, ny
        arr = np.asarray(b).copy()
        arr[..., 3] = 0
        out["bolt%d" % i] = arr
    # horizon glow: flat bands, no dithering needed
    hz = np.zeros((48, 8, 4), dtype=np.uint8)
    for y in range(48):
        hz[y, :, :3] = int(math.floor((y / 47.0) ** 1.5 * 6) / 6.0 * 255)
    out["haze"] = hz
    # OLED frame: ordered-dither fades to pure black (crisp pixels, no blur)

    def fade_h(wd, power=1.0):
        v = np.zeros((H0, wd, 4), dtype=np.uint8)
        for x in range(wd):
            cov = (1 - x / float(wd)) ** power
            for y in range(H0):
                if BAYER[y % 4, x % 4] < cov:
                    v[y, x, 3] = 255
        return v
    out["vigL"] = fade_h(104, 1.25)
    out["vigJ"] = fade_h(8, 1.0)
    vb = np.zeros((16, 512, 4), dtype=np.uint8)
    for y in range(16):
        cov = min(1.0, (y + 1) / 12.0)
        for x in range(512):
            if BAYER[y % 4, x % 4] < cov:
                vb[y, x, 3] = 255
    out["vigB"] = vb
    red = np.zeros((7, 7, 4), dtype=np.uint8)                    # crossing lamp, lit
    yy, xx = np.mgrid[0:7, 0:7]
    dd = np.hypot(xx - 3, yy - 3)
    red[dd <= 3.2, :3] = (120, 16, 12)
    red[dd <= 2.3, :3] = (255, 60, 44)
    out["xlamp"] = red
    return out


def build():
    """-> (sprites: name -> uint8 premultiplied array, meta dict)."""
    S, M = {}, {}
    for name in ("sunset", "dusk", "midnight", "deep"):
        S["sky." + name] = sky(name)
    S["stars"], M["twinkle"] = stars()
    S["sun"] = sun()
    S["moon"], S["moon.halo"] = moon()
    M["clouds"] = []
    for i, (w, h) in enumerate(((230, 74), (150, 52), (280, 88), (120, 44), (200, 64), (170, 56))):
        l, s, r = cloud(i, w, h)
        S["cloud%d.l" % i], S["cloud%d.s" % i], S["cloud%d.r" % i] = l, s, r
        M["clouds"].append((w, h))
    S["fuji.b"], S["fuji.s"] = fuji()
    for i, name in enumerate(("far", "mid", "near")):
        c = city(i)
        S[name + ".b"], S[name + ".l"] = c["body"], c["light"]
        M[name] = dict(row0=c["row0"], period=c["period"], beacons=c["beacons"], flickers=c["flickers"])
    for name, f in (("tower", tokyo_tower), ("castle", osaka_castle), ("torii", torii)):
        r = f()
        S[name + ".b"], S[name + ".l"] = r["body"], r["light"]
        M[name] = dict(w=r["w"], h=r["h"])
    v = viaduct()
    S["via.b"], S["via.l"] = v["body"], v["light"]
    M["via"] = dict(row0=v["row0"], period=v["period"])
    for k, (b, l) in list(shinkansen().items()) + list(commuter().items()):
        S[k + ".b"], S[k + ".l"] = b, l
    r = road()
    S["road.b"], S["road.l"] = r["body"], r["light"]
    M["road"] = dict(row0=r["row0"], period=r["period"])
    S["gantry"] = gantry()["body"]
    M["cars"] = {}
    for name in CAR_ORDER:
        b, l, meta = car_sprite(CARS[name])
        S["car." + name + ".b"], S["car." + name + ".l"] = b, l
        for f in range(4):
            S["wheel.%s.%d" % (name, f)] = wheel_sprite(CARS[name]["rim"], f)
        M["cars"][name] = meta
    for name in LB_ORDER:
        b, l, meta = lb_sprite(LB_CARS[name])
        S["car." + name + ".b"], S["car." + name + ".l"] = b, l
        for f in range(4):
            S["wheel.%s.%d" % (name, f)] = lb_wheel(LB_CARS[name]["rim"], f)
        M["cars"][name] = meta
    S.update(people())
    S["lantern.b"], S["lantern.l"] = lantern_sprite()
    st = street()
    S["street.b"], S["street.l"] = st["body"], st["light"]
    M["street"] = dict(row0=st["row0"], period=st["period"], **st["meta"])
    S.update(fx())
    return S, M


if __name__ == "__main__":
    import sys
    S, M = build()
    names = sys.argv[2:] or [n for n in S if n.startswith(("car.", "girl", "cat", "crow", "tower.b", "castle.b", "torii.b", "shin", "com.", "lantern"))]
    k = 6
    ims = []
    for n in names:
        a = S[n].astype(np.float32)
        if a[..., 3].max() == 0:
            a[..., 3] = a[..., :3].max(axis=2)
        ims.append(Image.fromarray(a.astype(np.uint8), "RGBA"))
    sheet = Image.new("RGBA", (max(i.width for i in ims) + 4, sum(i.height + 3 for i in ims) + 3), (0, 0, 0, 255))
    y = 3
    for im in ims:
        sheet.alpha_composite(im, (2, y))
        y += im.height + 3
    sheet.resize((sheet.width * k, sheet.height * k), Image.NEAREST).save(sys.argv[1] if len(sys.argv) > 1 else "sprites.png")
