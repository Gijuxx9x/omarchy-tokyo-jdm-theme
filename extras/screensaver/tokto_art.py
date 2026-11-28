#!/usr/bin/python3
"""Tokto JDM pixel-art screensaver: Hi-Bit 4K-ready artwork (PIL + numpy, no display needed).

Canvas: 360 visible art rows on 16:9 (640x360 art px -> exact integer scaling:
  1920x1080 = 3x, 2560x1440 = 4x, 3840x2160 4K = 6x).
H0 = 384 allows slightly taller aspect ratios while anchoring the world to the bottom.

Two kinds of sprites packed into one crisp nearest-neighbour texture atlas:
  * body  : premultiplied RGBA, drawn with normal blending and tinted by the mood
  * light : RGB with alpha 0, drawn additively (windows, neon, lamps, crisp stepped halos)

Palette follows omarchy-tokto-jdm-theme (Neon x City Pop):
  deep midnight violet, neon cyan, electric violet, lavender, peach, coral, warm gold, mint, cream.
"""
import math
import random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

H0 = 384             # full canvas height in art pixels (16:9 shows bottom 360 rows)
HORIZ = 228          # distant skyline / Mount Fuji horizon row
RAIL = 204           # top of the rail viaduct deck
WALL = 248           # top of the Shuto Expressway sound barrier
ASPH = 258           # first asphalt row of the expressway
LANES = (278, 300, 322)  # wheel-bottom row of each lane, far to near
EDGE = 330           # near edge line of the expressway
DECK_BOT = 340       # bottom of the elevated expressway guardrail/deck
GROUND = 356         # low foreground rooftop parapet (completely below all car lanes)
SEED = 8634

# Tokto JDM Neon x City Pop palette
CREAM = (0xff, 0xf1, 0xe6)
CYAN = (0x00, 0xf0, 0xff)
VIOLET = (0x8a, 0x5c, 0xff)
LAV = (0xb7, 0x9c, 0xff)
PEACH = (0xff, 0xa3, 0x6c)
CORAL = (0xff, 0x5e, 0x5b)
YELLOW = (0xff, 0xd3, 0x6e)
BLUE = (0x7a, 0xa2, 0xff)
GREEN = (0x7e, 0xe0, 0xa5)
RED = (0xe2, 0x30, 0x2a)
WARM = (255, 234, 176)
NEONS = (CYAN, VIOLET, LAV, PEACH, CORAL, YELLOW, CYAN, GREEN)

BAYER = np.array([
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
], dtype=np.float32) / 16.0


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def scale(c, k):
    return tuple(max(0, min(255, int(round(v * k)))) for v in c)


def h32(*vals):
    """Small deterministic integer hash -> float in [0, 1)."""
    x = 0x9E3779B9
    for v in vals:
        x ^= (int(v) + 0x7F4A7C15 + (x << 6) + (x >> 2)) & 0xFFFFFFFF
        x = (x * 0x85EBCA6B) & 0xFFFFFFFF
        x ^= x >> 13
    return (x & 0xFFFFFF) / float(0x1000000)


def new(w, h):
    return Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))


def A(c, a=255):
    return tuple(c[:3]) + (int(a),)


def prem(img):
    """Straight-alpha PIL image -> premultiplied uint8 array."""
    a = np.asarray(img.convert("RGBA"), dtype=np.float32)
    out = a.copy()
    out[..., :3] = np.rint(a[..., :3] * a[..., 3:4] / 255.0)
    return out.astype(np.uint8)


def light(e, radius=2.0, levels=3, k=0.42, gain=1.5):
    """Emissive drawing -> additive sprite: crisp pixel core + posterised pixel halo."""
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
    if y1 <= y0:
        y0, y1 = 0, 1
    return y0, [im.crop((0, y0, im.width, y1)) for im in imgs]


# ----------------------------------------------------------------------------
# Clean 4x5 pixel font + crisp geometric pictos for neon signs
FONT = {
    "A": ["0110", "1001", "1111", "1001", "1001"],
    "B": ["1110", "1001", "1110", "1001", "1110"],
    "C": ["0111", "1000", "1000", "1000", "0111"],
    "D": ["1110", "1001", "1001", "1001", "1110"],
    "E": ["1111", "1000", "1110", "1000", "1111"],
    "F": ["1111", "1000", "1110", "1000", "1000"],
    "G": ["0111", "1000", "1011", "1001", "0111"],
    "H": ["1001", "1001", "1111", "1001", "1001"],
    "I": ["111", "010", "010", "010", "111"],
    "J": ["0011", "0001", "0001", "1001", "0110"],
    "K": ["1001", "1010", "1100", "1010", "1001"],
    "L": ["1000", "1000", "1000", "1000", "1111"],
    "M": ["10001", "11011", "10101", "10001", "10001"],
    "N": ["1001", "1101", "1011", "1001", "1001"],
    "O": ["0110", "1001", "1001", "1001", "0110"],
    "P": ["1110", "1001", "1110", "1000", "1000"],
    "R": ["1110", "1001", "1110", "1010", "1001"],
    "S": ["0111", "1000", "0110", "0001", "1110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["1001", "1001", "1001", "1001", "0110"],
    "V": ["1001", "1001", "1001", "0110", "0110"],
    "W": ["10001", "10001", "10101", "11011", "10001"],
    "X": ["1001", "0110", "0110", "0110", "1001"],
    "Y": ["101", "101", "010", "010", "010"],
    "0": ["0110", "1001", "1001", "1001", "0110"],
    "2": ["1110", "0001", "0110", "1000", "1111"],
    "3": ["1110", "0001", "0110", "0001", "1110"],
    "4": ["1001", "1001", "1111", "0001", "0001"],
    "6": ["0111", "1000", "1110", "1001", "0110"],
    "7": ["1111", "0001", "0010", "0100", "0100"],
    "8": ["0110", "1001", "0110", "1001", "0110"],
    " ": ["00", "00", "00", "00", "00"],
}

PICTOS = {
    "arrow": ["0001000", "0001100", "1111110", "1111111", "1111110", "0001100", "0001000"],
    "star": ["0001000", "0001000", "1111111", "0111110", "0011100", "0110110", "0100010"],
    "bolt": ["0000110", "0001100", "0011000", "0111110", "0001100", "0011000", "0110000"],
    "note": ["0011111", "0010001", "0010001", "0010001", "0110011", "1110111", "0100010"],
    "cup": ["0101000", "0010100", "1111110", "1111101", "1111110", "0111100", "1111110"],
    "wheel": ["0011100", "0110110", "1010101", "1111111", "1010101", "0110110", "0011100"],
    "diamond": ["0001000", "0011100", "0111110", "1111111", "0111110", "0011100", "0001000"],
    "wave": ["0000000", "0110011", "1001100", "0000000", "0110011", "1001100", "0000000"],
}


def draw_bitmap(d, x, y, rows, col, s=1):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch == "1":
                d.rectangle([x + i * s, y + j * s, x + i * s + s - 1, y + j * s + s - 1], fill=col)


def draw_text(d, x, y, text, col, s=1):
    for ch in text:
        g = FONT.get(ch, FONT[" "])
        draw_bitmap(d, x, y, g, col, s)
        x += (len(g[0]) + 1) * s
    return x


def text_w(text, s=1):
    if not text:
        return 0
    return sum((len(FONT.get(ch, FONT[" "])[0]) + 1) * s for ch in text) - s


# ----------------------------------------------------------------------------
# Sky, stars, sun, moon, sculpted pixel clouds, Mount Fuji
SKY = {
    "sunset": [
        (0.00, "#000000"), (0.28, "#000000"), (0.42, "#0c0620"),
        (0.55, "#261254"), (0.67, "#5a2880"), (0.77, "#a83e6c"),
        (0.86, "#ff5e5b"), (0.94, "#ffa36c"), (1.00, "#ffd36e"),
    ],
    "dusk": [
        (0.00, "#000000"), (0.36, "#000000"), (0.52, "#09041e"),
        (0.68, "#21104a"), (0.81, "#4a247e"), (0.92, "#7e48a6"),
        (1.00, "#e68872"),
    ],
    "midnight": [
        (0.00, "#000000"), (0.46, "#000000"), (0.68, "#070319"),
        (0.84, "#130a34"), (0.95, "#221358"), (1.00, "#311b74"),
    ],
    "deep": [
        (0.00, "#000000"), (0.54, "#000000"), (0.76, "#04091b"),
        (0.90, "#091838"), (1.00, "#102a56"),
    ],
}


def sky(name, w=128):
    """Periodic 4-px-aligned dithered sky strip extending down to WALL+4 (no horizon gap)."""
    stops = [(a, np.array(hexc(c), dtype=np.float32)) for a, c in SKY[name]]
    rows = WALL + 4
    out = np.zeros((rows, w, 4), dtype=np.float32)
    bands = 52
    for r in range(rows):
        t = min(1.0, r / float(HORIZ + 6))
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


def stars(w=2048, h=212):
    rng = random.Random(SEED + 5)
    img = np.zeros((h, w, 4), dtype=np.uint8)
    twinkle = []
    for _ in range(1400):
        x = rng.randrange(w)
        y = int((rng.random() ** 1.45) * h)
        b, ph = rng.random(), rng.random()
        c = (CREAM, LAV, (195, 238, 255))[int(ph * 3)]
        k = (0.14 + 0.86 * (b ** 3)) * (1.0 - (y / float(h)) ** 2 * 0.88)
        img[y, x, :3] = scale(c, k)
        if b > 0.945 and 18 <= y < 168:
            twinkle.append((x, y, ph))
            if b > 0.98 and 1 <= x < w - 1 and 1 <= y < h - 1:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    img[y + dy, x + dx, :3] = scale(c, 0.28)
    return img, twinkle


def sun():
    """City-Pop retro sun with crisp pixel gradient and clean horizontal slice bars."""
    r = 52
    s = 2 * r + 1
    img = new(s, s)
    d = ImageDraw.Draw(img)
    for yy in range(s):
        dy = yy - r
        if abs(dy) > r:
            continue
        hw = int(math.sqrt(max(0, r * r - dy * dy)))
        t = yy / float(2 * r)
        if t > 0.34:
            ph = (t - 0.34) / 0.66
            band = ph * 7.5
            if (band - int(band)) < 0.14 + ph * 0.36:
                continue
        col = mix(YELLOW, PEACH, min(1.0, t * 1.4)) if t < 0.55 else mix(PEACH, CORAL, min(1.0, (t - 0.55) / 0.45))
        d.line([r - hw, yy, r + hw, yy], fill=A(col))
    return prem(img)


def moon():
    """Sculpted pixel-art anime moon with organic maria, crisp rim, and gentle dithered glow."""
    r = 38
    s = 2 * r + 1
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    dx, dy = xx - r, yy - r
    dist = np.hypot(dx, dy)
    inside = dist <= r + 0.2

    out = np.zeros((s, s, 4), dtype=np.uint8)
    # Soft 3-tone cel shading lit from top-left
    light_dot = (-dx * 0.65 - dy * 0.55) / float(r)
    for y in range(s):
        for x in range(s):
            if not inside[y, x]:
                continue
            ld = light_dot[y, x]
            # subtle Bayer transition between shade and lit face
            th = BAYER[y % 4, x % 4] * 0.14
            if ld > 0.35 + th:
                c = (248, 244, 255)
            elif ld > -0.22 + th:
                c = (232, 224, 252)
            else:
                c = (198, 188, 234)
            # distinct pixel-art lunar maria (classic rabbit-in-the-moon patches, not one blob)
            mx, my = (x - r) / float(r), (y - r) / float(r)
            s1 = math.exp(-((mx + 0.34) ** 2 / 0.055 + (my + 0.24) ** 2 / 0.045))
            s2 = math.exp(-((mx - 0.16) ** 2 / 0.045 + (my + 0.36) ** 2 / 0.032))
            s3 = math.exp(-((mx + 0.06) ** 2 / 0.070 + (my - 0.14) ** 2 / 0.038))
            s4 = math.exp(-((mx - 0.42) ** 2 / 0.035 + (my - 0.04) ** 2 / 0.055))
            s5 = math.exp(-((mx + 0.22) ** 2 / 0.030 + (my - 0.38) ** 2 / 0.025))
            sea = max(s1, s2 * 0.92, s3 * 0.88, s4 * 0.85, s5 * 0.78)
            if sea > 0.62:
                c = scale(c, 0.83)
            elif sea > 0.48 and BAYER[y % 4, x % 4] < 0.45:
                c = scale(c, 0.90)
            # small crisp crater accents
            for cx_, cy_, cr_ in ((-0.12, 0.46, 0.07), (0.30, -0.34, 0.06), (-0.46, 0.06, 0.05)):
                if math.hypot(mx - cx_, my - cy_) < cr_:
                    c = scale(c, 0.86)
            # crisp bright top-left rim
            if dist[y, x] > r - 1.2 and ld > 0.15:
                c = (255, 252, 255)
            out[y, x] = A(c)

    # Subtle dithered pixel glow (no harsh target rings)
    hr = r + 34
    hs = 2 * hr + 1
    hy, hx = np.mgrid[0:hs, 0:hs].astype(np.float32)
    hd = np.hypot(hx - hr, hy - hr)
    halo = np.zeros((hs, hs, 4), dtype=np.uint8)
    fall = np.clip(1.0 - (hd - r + 2.0) / 36.0, 0.0, 1.0) ** 2.2
    bayer_tile = np.tile(BAYER, (hs // 4 + 1, hs // 4 + 1))[:hs, :hs]
    q = np.floor(fall * 6.0 + bayer_tile * 0.85) / 6.0
    for ch, val in enumerate(LAV):
        halo[..., ch] = np.clip(np.rint(q * val * 0.24), 0, 255).astype(np.uint8)
    return out, halo


def cloud(seed, w, h):
    """Sculpted pixel-art cumulus: soft organic billows, 3 cel tones + directional top rim.

    Returns (light, shade, rim) uint8 sprites (white-ish so moods tint them cleanly).
    """
    rng = random.Random(SEED * 7 + seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    field = np.zeros((h, w), dtype=np.float32)
    lit_field = np.zeros((h, w), dtype=np.float32)

    # Build connected, graceful anime cloud silhouette (wide horizontal belly + rounded billows)
    # Continuous horizontal wispy base band so puffs never break into detached islands
    env_x = np.clip(np.sin(np.clip((xx / float(w)), 0.0, 1.0) * math.pi), 0.0, 1.0) ** 0.65
    belly = np.clip(1.0 - ((yy - (h - 12.0)) / (7.5 * env_x + 2.5)) ** 2, 0.0, 1.0) * env_x
    field = np.maximum(field, belly * 0.72)

    n = max(6, w // 24)
    for i in range(n):
        u = (i + 0.5 + rng.uniform(-0.15, 0.15)) / float(n)
        env = math.sin(max(0.08, min(0.92, u)) * math.pi) ** 0.85
        cx = u * w
        base_y = h - 11.0
        max_rise = (h - 22.0) * env * rng.uniform(0.68, 1.0)
        y = base_y
        rad = rng.uniform(12.0, 17.0) * (0.62 + 0.55 * env)
        while y > h - 12.0 - max_rise and rad >= 7.0:
            dx = (xx - cx) / (rad * 1.24)
            dy = (yy - y) / rad
            d2 = dx * dx + dy * dy
            field = np.maximum(field, np.clip(1.0 - d2, 0.0, 1.0))
            dx2 = (xx - (cx - rad * 0.18)) / (rad * 0.92)
            dy2 = (yy - (y - rad * 0.24)) / (rad * 0.78)
            lit_field = np.maximum(lit_field, np.clip(1.0 - (dx2 * dx2 + dy2 * dy2), 0.0, 1.0))
            y -= rad * rng.uniform(0.50, 0.72)
            cx += rng.uniform(-4.0, 4.0)
            rad *= rng.uniform(0.76, 0.88)

    base_cut = np.clip((h - 5.0 - yy) / 5.5, 0.0, 1.0)
    field *= base_cut
    mask = field > 0.28

    bayer = np.tile(BAYER, (h // 4 + 1, w // 4 + 1))[:h, :w]
    under_fade = (yy > h - 9) & (bayer < (yy - (h - 9.0)) / 4.5)
    mask &= ~under_fade

    # 3 tones: light upper billows, mid body, deep underside shadow
    is_light = mask & ((lit_field > 0.36) | ((lit_field > 0.26) & (bayer < 0.45))) & (yy < h - 10)
    is_deep = mask & ~is_light & ((yy > h - 15) | ((yy > h - 19) & (bayer < 0.4)))

    # Selective sunlit top rim ONLY on the lit upper contour (never a full uniform outline!)
    above = np.zeros_like(mask)
    above[1:, :] = mask[:-1, :]
    above_l = np.zeros_like(mask)
    above_l[1:, 1:] = mask[:-1, :-1]
    rim = is_light & (~above | ~above_l) & (yy < h - 14)

    lightm = np.zeros((h, w, 4), dtype=np.uint8)
    shadem = np.zeros((h, w, 4), dtype=np.uint8)
    rimm = np.zeros((h, w, 4), dtype=np.uint8)
    lightm[is_light] = 255
    shadem[mask & ~is_light & ~is_deep] = (235, 235, 235, 255)
    shadem[is_deep] = (145, 145, 145, 255)
    rimm[rim] = 255
    return lightm, shadem, rimm


def fuji():
    """Majestic Mount Fuji: graceful concave flanks, sculpted snow cap, soft atmospheric base."""
    w, h = 760, 138
    body = np.zeros((h, w, 4), dtype=np.uint8)
    snow = np.zeros((h, w, 4), dtype=np.uint8)
    cx = w // 2
    for d in range(h):
        hwl = 12 + 1.25 * d + 0.0112 * d * d
        hwr = 12 + 1.32 * d + 0.0118 * d * d
        if 48 <= d <= 66:  # Hoei crater shoulder on right flank
            hwr += 5.0 - abs(d - 57) * 0.52
        x0, x1 = int(round(cx - hwl)), int(round(cx + hwr))
        for x in range(max(0, x0), min(w, x1 + 1)):
            if d < 3 and h32(x // 3, 71) < (0.45 if d == 0 else 0.18 if d == 1 else 0.0):
                continue
            if d > 96 and BAYER[d % 4, x % 4] < (d - 96) / 40.0:
                continue
            ridge = cx - 8 - d * 0.24 + math.sin(d * 0.11) * 3.0
            lit = x < ridge
            v = 216 if lit else 148
            # subtle volcanic gullies
            gully = math.sin((x - cx) * (0.28 / (1.0 + d * 0.018)))
            if gully > 0.72 and d > 22:
                v = int(v * 0.88)
            if x == x0 and lit and d < 92:
                v = 248
            body[d, x] = (v, v, v, 255)

            # organic jagged snow line running down the gullies
            ang = (x - cx) / max(1.0, float(hwl if x < cx else hwr))
            line = 31 + 14 * abs(math.sin(ang * 9.5 + 0.4)) + 7 * abs(math.cos(ang * 19.0)) + 4 * h32(x // 3, 9)
            if d < line:
                sv = 255 if lit else 178
                if d > line - 3 and BAYER[d % 4, x % 4] < 0.45:
                    continue
                snow[d, x] = (sv, sv, sv, 255)
    return body, snow


# ----------------------------------------------------------------------------
# Tokyo Skyline (3 clean depths, architectural silhouettes, legible pixel neons)
CITY_PERIOD = (1280, 2240, 2240)
TOWER_X = 280
CASTLE_X = 1520   # far apart from Tokyo Tower and Mount Fuji!
TORII_X = 620


def draw_windows(d, e, rng, x, y, w, h, px, py, sw, sh, lit, warm=0.62):
    for wy in range(y + 4, y + h - sh - 2, py):
        row_on = rng.random() < 0.85
        for wx in range(x + 3, x + w - sw - 2, px):
            r, r2 = rng.random(), rng.random()
            d.rectangle([wx, wy, wx + sw - 1, wy + sh - 1], fill=(224, 218, 244, 255))
            if row_on and r < lit:
                if r2 < warm * 0.55:
                    c = YELLOW
                elif r2 < warm:
                    c = PEACH
                elif r2 < warm + 0.20:
                    c = (196, 238, 255)
                elif r2 < warm + 0.32:
                    c = LAV
                else:
                    c = CYAN
                e.rectangle([wx, wy, wx + sw - 1, wy + sh - 1], fill=A(scale(c, 0.58 + 0.42 * rng.random())))


def sign_vertical(d, e, rng, x, y, w, h, col):
    """Vertical Japanese-style neon board with clean geometric glyphs."""
    d.rectangle([x, y, x + w - 1, y + h - 1], fill=(42, 36, 58, 255))
    e.rectangle([x, y, x + w - 1, y + h - 1], outline=A(col))
    col2 = NEONS[rng.randrange(len(NEONS))]
    s = max(3, w - 4)
    cy = y + 3
    while cy + s <= y + h - 3:
        k = rng.randrange(5)
        if k == 0:
            e.rectangle([x + 2, cy, x + 1 + s, cy + s - 1], outline=A(col2))
            e.point((x + 2 + s // 2, cy + s // 2), fill=A(CREAM))
        elif k == 1:
            e.line([x + 2, cy + 1, x + 1 + s, cy + 1], fill=A(col2))
            e.line([x + 2, cy + s - 2, x + 1 + s, cy + s - 2], fill=A(col2))
            e.line([x + 2 + s // 2, cy, x + 2 + s // 2, cy + s - 1], fill=A(col2))
        elif k == 2:
            e.ellipse([x + 2, cy, x + 1 + s, cy + s - 1], outline=A(col2))
        elif k == 3:
            e.line([x + 2, cy, x + 1 + s, cy], fill=A(col2))
            e.line([x + 1 + s, cy, x + 2, cy + s - 1], fill=A(col2))
            e.line([x + 2, cy + s - 1, x + 1 + s, cy + s - 1], fill=A(col2))
        else:
            e.rectangle([x + 2, cy + 1, x + 1 + s, cy + s - 2], fill=A(scale(col2, 0.85)))
        cy += s + 2


def sign_board(d, e, rng, x, y, col, kind):
    """Clean horizontal neon sign: legible 4x5 pixel font or crisp picto."""
    if kind in PICTOS:
        s = rng.choice((1, 2))
        w, h = 7 * s + 8, 7 * s + 6
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=(38, 34, 54, 255))
        e.rectangle([x, y, x + w - 1, y + h - 1], outline=A(col))
        draw_bitmap(e, x + 4, y + 3, PICTOS[kind], A(NEONS[rng.randrange(len(NEONS))]), s)
    else:
        s = 1 if len(kind) > 5 else rng.choice((1, 2))
        w, h = text_w(kind, s) + 8, 5 * s + 6
        d.rectangle([x, y, x + w - 1, y + h - 1], fill=(38, 34, 54, 255))
        e.rectangle([x, y, x + w - 1, y + h - 1], outline=A(col))
        tc = CREAM if rng.random() < 0.45 else NEONS[rng.randrange(len(NEONS))]
        draw_text(e, x + 4, y + 3, kind, A(tc), s)
    return w, h


def city(which):
    """which: 0 far skyline, 1 mid Tokyo towers, 2 near neon district buildings."""
    rng = random.Random(SEED * 31 + which + 7)
    period = CITY_PERIOD[which]
    img, emi = new(period, H0), new(period, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    beacons, flickers = [], []
    base_ref = HORIZ + 6 if which < 2 else WALL + 2
    foot = WALL + 2
    face, edge, side = (200, 200, 200, 255), (255, 255, 255, 255), (146, 146, 146, 255)
    words = ["JDM", "WANGAN", "TOKTO", "24H", "DRIFT", "BAR", "CAFE", "TUNE", "RAMEN", "FM 86", "OPEN", "NIGHT"]
    pict = list(PICTOS)
    holes = {
        0: (),
        1: ((TOWER_X - 16, TOWER_X + 104), (CASTLE_X - 20, CASTLE_X + 148)),
        2: ((TORII_X - 28, TORII_X + 126),),
    }[which]

    x = 0
    while x < period:
        if which == 0:
            w, h, gap = rng.randint(16, 40), rng.randint(24, 88), rng.choice((0, 0, 2, 4, 8))
        elif which == 1:
            w, h, gap = rng.randint(28, 62), rng.randint(38, 106), rng.choice((2, 6, 12, 24, 38))
        else:
            w, h, gap = rng.randint(46, 88), rng.randint(48, 108), rng.choice((18, 42, 84, 130, 175))

        hole = [hh for hh in holes if x + w > hh[0] and x < hh[1]]
        if hole:
            if which == 1:
                d.rectangle([x, base_ref - rng.randint(14, 22), hole[0][1], foot + 1], fill=side)
            x = hole[0][1] + rng.choice((6, 14))
            continue
        if x + w > period:
            w = period - x
            if w < 14:
                break

        top = base_ref - h
        # Main building silhouette extending cleanly down to the expressway barrier (no floating gap)
        d.rectangle([x, top, x + w - 1, foot + 1], fill=face)
        d.line([x, top, x + w - 1, top], fill=edge)
        d.rectangle([x + w - 3, top + 1, x + w - 1, foot + 1], fill=side)
        roof_kind = rng.randrange(4)
        if roof_kind == 0 and w >= 24:  # stepped setback penthouse
            sw_r = w // 2
            sx_r = x + (w - sw_r) // 2
            sh_r = rng.randint(6, 14)
            d.rectangle([sx_r, top - sh_r, sx_r + sw_r - 1, top], fill=face)
            d.line([sx_r, top - sh_r, sx_r + sw_r - 1, top - sh_r], fill=edge)
            d.rectangle([sx_r + sw_r - 2, top - sh_r + 1, sx_r + sw_r - 1, top], fill=side)
            top_beacon_y = top - sh_r
        elif roof_kind == 1 and w >= 28:  # sloped modernist roof (Shinjuku style)
            sh_r = rng.randint(8, 15)
            d.polygon([(x, top), (x + w - 1, top), (x + w - 1, top - sh_r)], fill=face)
            d.line([x, top, x + w - 1, top - sh_r], fill=edge)
            top_beacon_y = top - sh_r
        else:
            top_beacon_y = top

        style = rng.randrange(4)
        if which == 0:
            # Sparse micro-windows on distant skyline
            for wy in range(top + 4, foot - 6, 4):
                if rng.random() < 0.7:
                    for wx in range(x + 2, x + w - 4, 3):
                        if rng.random() < 0.24:
                            c = rng.choice((YELLOW, PEACH, CYAN, LAV))
                            e.rectangle([wx, wy, wx + 1, wy + 1], fill=A(scale(c, 0.7)))
            if rng.random() < 0.22 and h > 56:
                bx = x + w // 2
                d.line([bx, top_beacon_y - 10, bx, top_beacon_y], fill=edge)
                beacons.append((bx, top_beacon_y - 11, rng.random()))
        elif which == 1:
            px, py, sw, sh = ((4, 5, 2, 3), (5, 5, 3, 2), (4, 4, 2, 2), (6, 6, 3, 3))[style]
            draw_windows(d, e, rng, x, top, w - 3, (foot - top) - 6, px, py, sw, sh, 0.34)
            r = rng.random()
            if r < 0.30:
                d.rectangle([x + 4, top - 6, x + 13, top - 1], fill=side)
                d.line([x + 4, top - 6, x + 13, top - 6], fill=edge)
            elif r < 0.55:
                bx = x + w // 2
                d.line([bx, top_beacon_y - 14, bx, top_beacon_y], fill=edge)
                beacons.append((bx, top_beacon_y - 15, rng.random()))
            if rng.random() < 0.28 and h > 64:
                sw_s = rng.choice((7, 8))
                sign_vertical(d, e, rng, x + rng.choice((2, w - sw_s - 4)), top + 8, sw_s, rng.randint(24, 42), NEONS[rng.randrange(len(NEONS))])
            if rng.random() < 0.22:
                e.line([x + 2, top + 2, x + w - 4, top + 2], fill=A(NEONS[rng.randrange(len(NEONS))]))
        else:
            px, py, sw, sh = ((6, 7, 3, 4), (7, 7, 4, 4), (6, 6, 3, 3), (8, 8, 4, 4))[style]
            draw_windows(d, e, rng, x, top, w - 3, h - 22, px, py, sw, sh, 0.32, warm=0.68)
            col = NEONS[rng.randrange(len(NEONS))]
            # Lower neon cornice band
            d.rectangle([x + 2, foot - 24, x + w - 4, foot - 16], fill=(54, 48, 72, 255))
            e.line([x + 2, foot - 25, x + w - 4, foot - 25], fill=A(col))
            if rng.random() < 0.45:
                d.rectangle([x + 5, top - 7, x + 18, top - 1], fill=side)
                d.line([x + 5, top - 7, x + 18, top - 7], fill=edge)
                bx = x + w - 10
                d.line([bx, top - 18, bx, top], fill=edge)
                beacons.append((bx, top - 19, rng.random()))
            if rng.random() < 0.60 and h > 68:
                col = NEONS[rng.randrange(len(NEONS))]
                sw_s = rng.choice((10, 11, 12))
                sh_s = rng.randint(28, max(30, min(56, h - 34)))
                sx = x + rng.choice((2, w - sw_s - 4))
                sy = top + rng.randint(8, 16)
                sign_vertical(d, e, rng, sx, sy, sw_s, sh_s, col)
                if rng.random() < 0.22:
                    flickers.append((sx - 1, sy - 1, sw_s + 2, sh_s + 2, rng.random()))
            if rng.random() < 0.65:
                col = NEONS[rng.randrange(len(NEONS))]
                kind = rng.choice(pict) if rng.random() < 0.35 else rng.choice(words)
                est_w = (text_w(kind, 1) + 8) if kind not in PICTOS else 22
                bx = x + max(2, (w - est_w) // 2 + rng.randint(-4, 4))
                if rng.random() < 0.55:
                    by = top - 20
                    d.line([bx + 3, by + 10, bx + 3, top], fill=edge)
                    d.line([bx + max(8, est_w - 6), by + 10, bx + max(8, est_w - 6), top], fill=edge)
                else:
                    by = top + rng.randint(14, max(16, h - 54))
                bw2, bh2 = sign_board(d, e, rng, bx, by, col, kind)
                if rng.random() < 0.18:
                    flickers.append((bx - 1, by - 1, bw2 + 2, bh2 + 2, rng.random()))
        x += w + gap

    row0, (img, emi) = crop_rows(img, emi)
    lt = light(emi, (1.1, 1.6, 2.2)[which], 3, (0.28, 0.38, 0.46)[which])
    return dict(body=prem(img), light=lt, row0=row0, period=period, beacons=beacons, flickers=flickers)


def make_wet_reflection(mid_light, near_light, district_light, period):
    """Pre-build a crisp horizontally-sliced wet-asphalt reflection strip from skyline & district neons.

    Vertically smears neon light columns and slices them into shimmering horizontal wet-tarmac bands
    so colourful city reflections ripple across the entire highway (never a raw upside-down mirror).
    """
    h_ref = EDGE - ASPH - 4
    src = np.zeros((76, period, 3), dtype=np.float32)

    def blend_layer(arr, gain):
        if arr is None:
            return
        al = arr[..., :3].astype(np.float32) * gain
        ah, aw = min(76, al.shape[0]), al.shape[1]
        for x0 in range(0, period, aw):
            n = min(aw, period - x0)
            src[76 - ah:, x0:x0 + n, :] = np.maximum(src[76 - ah:, x0:x0 + n, :], al[al.shape[0] - ah:, :n, :])

    blend_layer(mid_light, 0.65)
    blend_layer(near_light, 1.05)
    blend_layer(district_light, 0.90)

    # Flip vertically (top of reflection = nearest to expressway wall)
    flipped = src[::-1]
    out = np.zeros((h_ref, period, 4), dtype=np.uint8)
    acc = np.zeros((period, 3), dtype=np.float32)
    for y in range(h_ref):
        sy = min(75, int(y * 76 / float(h_ref)))
        acc = acc * 0.78 + flipped[sy] * 0.40
        shift = int(round(math.sin(y * 0.62) * (1.4 + y * 0.045)))
        row = np.roll(acc, shift, axis=0)
        fade = (1.0 - y / float(h_ref)) ** 1.05
        ripple = 0.68 + 0.32 * (1.0 if (y % 2 == 0) else 0.42)
        col = row * fade * ripple * 0.56
        col = np.floor(col / 10.0) * 10.0
        out[y, :, :3] = col.clip(0, 255).astype(np.uint8)
    return out


# ----------------------------------------------------------------------------
# Iconic Japanese Landmarks (Hi-Bit crisp detail)
def tokyo_tower():
    w, h = 88, 158
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    cx = w // 2
    orange, white = (238, 72, 42), (246, 240, 238)
    glow = (255, 148, 62)

    def hw(i):
        t = i / float(h - 34)
        return 40.0 * max(0.0, 1.0 - t) ** 2.15 + 1.4

    top_lattice = h - 34
    for i in range(top_lattice):
        y = h - 1 - i
        a = hw(i)
        band = orange if (i // 16) % 2 == 0 else white
        for sgn in (-1, 1):
            x = int(round(cx + sgn * a))
            d.point((x, y), fill=A(band))
            e.point((x, y), fill=A(glow, 190))
            if a > 7:
                d.point((x - sgn, y), fill=A(scale(band, 0.75)))
        if i % 7 == 0 and a > 2:
            d.line([cx - a, y, cx + a, y], fill=A(scale(band, 0.85)))
            e.line([cx - a, y, cx + a, y], fill=A(glow, 100))
        if a > 3 and i > 24:
            ph = (i % 7) / 7.0
            for sgn in (-1, 1):
                x = int(round(cx + sgn * a * (1 - 2 * ph) * (1 if (i // 7) % 2 else -1)))
                d.point((x, y), fill=A(scale(band, 0.72)))
                e.point((x, y), fill=A(glow, 65))
        elif a > 4 and i > 4:
            inner = a - 6 - (24 - i) * 0.55
            if inner > 1:
                for sgn in (-1, 1):
                    x = int(round(cx + sgn * inner))
                    d.point((x, y), fill=A(scale(band, 0.8)))
                    e.point((x, y), fill=A(glow, 110))
    d.line([cx - hw(24) + 6, h - 25, cx + hw(24) - 6, h - 25], fill=A(orange))
    # Main & top observation decks
    for i0, half, hh in ((54, 12, 8), (94, 5, 5)):
        y = h - 1 - i0
        d.rectangle([cx - half, y - hh, cx + half, y], fill=A(white))
        d.line([cx - half, y, cx + half, y], fill=A(scale(white, 0.6)))
        for x in range(cx - half + 1, cx + half, 2):
            e.rectangle([x, y - hh + 2, x, y - 2], fill=A(YELLOW))
        e.line([cx - half, y - hh, cx + half, y - hh], fill=A(glow))
    # Spire mast
    for i in range(top_lattice, h):
        y = h - 1 - i
        band = orange if ((i - top_lattice) // 7) % 2 == 0 else white
        ww = 1 if i < top_lattice + 16 else 0
        d.line([cx - ww, y, cx + ww, y], fill=A(band))
        e.line([cx - ww, y, cx + ww, y], fill=A(glow, 140))
    return dict(body=prem(img), light=light(emi, 2.0, 3, 0.38), beacon=(cx, 0), w=w, h=h)


def osaka_castle():
    w, h = 128, 112
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    cx = w // 2
    stone, stone2 = (146, 142, 162), (104, 100, 124)
    wall, wall2 = (242, 238, 230), (188, 182, 192)
    roof, roof2 = (54, 140, 120), (30, 88, 80)
    gold = (255, 206, 96)
    bh = 26
    for i in range(bh):
        y = h - 1 - i
        half = 60 - i * 0.62
        d.line([cx - half, y, cx + half, y], fill=A(stone))
        if i % 4 == 0:
            for x in range(int(cx - half), int(cx + half), 7):
                ox = (i // 4 % 2) * 3
                d.line([x + ox, y, min(int(cx + half), x + ox + 4), y], fill=A(stone2))
        d.point((int(cx - half), y), fill=A(scale(stone, 1.2)))
    e.rectangle([cx - 50, h - 5, cx + 50, h - 4], fill=A(WARM, 85))
    y = h - bh
    tiers = ((46, 11, 7), (38, 10, 7), (31, 9, 7), (23, 8, 6), (15, 9, 8))
    for n, (half, wh, rh) in enumerate(tiers):
        d.rectangle([cx - half, y - wh, cx + half, y - 1], fill=A(wall))
        d.rectangle([cx + half - 3, y - wh, cx + half, y - 1], fill=A(wall2))
        e.rectangle([cx - half, y - wh, cx + half, y - 1], fill=A(CREAM, 96))
        for x in range(cx - half + 4, cx + half - 3, 6):
            d.rectangle([x, y - wh + 3, x + 2, y - wh + 6], fill=(38, 34, 58, 255))
            e.rectangle([x, y - wh + 3, x + 2, y - wh + 6], fill=A((36, 26, 18)))
        if n == 4:
            d.line([cx - half, y - 2, cx + half, y - 2], fill=A(gold))
            e.line([cx - half, y - 2, cx + half, y - 2], fill=A(gold))
        y -= wh
        ev = half + 7
        for j in range(rh):
            t = j / float(rh)
            hw = ev - (ev - half + 6) * (t ** 0.72) if n < 4 else ev - (ev - 3) * (t ** 0.85)
            yy = y - 1 - j
            d.line([cx - hw, yy, cx + hw, yy], fill=A(roof if j % 2 == 0 else roof2))
        for sgn in (-1, 1):
            d.line([cx + sgn * ev, y - 2, cx + sgn * (ev + 3), y - 5], fill=A(roof))
            d.point((cx + sgn * (ev + 3), y - 5), fill=A(gold))
            e.point((cx + sgn * (ev + 3), y - 5), fill=A(gold))
        d.line([cx - ev, y, cx + ev, y], fill=A(roof2))
        d.line([cx - ev + 1, y - 1, cx + ev - 1, y - 1], fill=A(mix(roof, (255, 255, 255), 0.3)))
        if n in (0, 2):
            g = 11 if n == 0 else 8
            d.polygon([(cx - g, y - 1), (cx + g, y - 1), (cx, y - 1 - g * 0.8)], fill=A(wall))
            d.line([cx - g - 1, y - 1, cx, y - 2 - g * 0.8], fill=A(roof))
            d.line([cx + g + 1, y - 1, cx, y - 2 - g * 0.8], fill=A(roof))
            d.point((cx, y - 2 - g * 0.8), fill=A(gold))
            e.polygon([(cx - g + 2, y - 2), (cx + g - 2, y - 2), (cx, y - g * 0.8 + 1)], fill=A(CREAM, 100))
        y -= rh
    d.line([cx - 11, y, cx + 11, y], fill=A(roof2))
    for sgn in (-1, 1):
        d.rectangle([cx + sgn * 11 - (1 if sgn < 0 else 0), y - 3, cx + sgn * 11 + (1 if sgn > 0 else 0), y - 1], fill=A(gold))
        e.rectangle([cx + sgn * 11 - (1 if sgn < 0 else 0), y - 3, cx + sgn * 11 + (1 if sgn > 0 else 0), y - 1], fill=A(gold))
    return dict(body=prem(img), light=light(emi, 1.8, 3, 0.32), w=w, h=h)


def torii():
    """Crimson torii shrine behind the expressway wall, with cedar trees and warm stone lanterns."""
    w, h = 114, 78
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    cx = w // 2
    red, red2, dark = RED, (148, 24, 30), (30, 22, 42)
    tree, tree2 = (34, 68, 60), (20, 42, 46)
    rng = random.Random(SEED + 41)
    for _ in range(32):
        tx, ty, tr = rng.randint(8, w - 9), rng.randint(24, 56), rng.randint(7, 13)
        if abs(tx - cx) < 18 and ty > 30:
            continue
        d.ellipse([tx - tr, ty - tr, tx + tr, ty + tr], fill=A(tree2))
        d.ellipse([tx - tr + 1, ty - tr, tx + tr - 3, ty + tr - 4], fill=A(tree))
    d.rectangle([0, h - 14, w - 1, h - 1], fill=A(tree2))
    for i, (half, c) in enumerate(((36, (118, 114, 134)), (32, (138, 134, 152)), (28, (158, 154, 170)))):
        d.rectangle([cx - half, h - 4 - i * 3, cx + half, h - 2 - i * 3], fill=A(c))
        d.line([cx - half, h - 2 - i * 3, cx + half, h - 2 - i * 3], fill=A(scale(c, 0.6)))
    gy = h - 12
    top = gy - 52
    for sgn in (-1, 1):
        for i in range(48):
            x = cx + sgn * (20 - i * 0.05)
            d.line([x - 2, gy - i, x + 2, gy - i], fill=A(red))
            d.point((x + 2, gy - i), fill=A(red2))
            d.point((x - 2, gy - i), fill=A(mix(red, (255, 255, 255), 0.25)))
        d.rectangle([cx + sgn * 20 - 3, gy - 4, cx + sgn * 20 + 3, gy], fill=A(dark))
    d.rectangle([cx - 26, top + 15, cx + 26, top + 18], fill=A(red))
    d.line([cx - 26, top + 18, cx + 26, top + 18], fill=A(red2))
    d.rectangle([cx - 2, top + 8, cx + 2, top + 15], fill=A(red))
    d.rectangle([cx - 30, top + 5, cx + 30, top + 8], fill=A(red))
    for x in range(-35, 36):
        lift = int(round((abs(x) / 35.0) ** 2.2 * 5))
        d.line([cx + x, top - lift, cx + x, top + 4 - lift], fill=A(dark))
        d.point((cx + x, top + 4 - lift), fill=A(red))
        d.point((cx + x, top - lift), fill=A((86, 72, 108)))
    for sgn in (-1, 1):
        lx = cx + sgn * 40
        st = (150, 146, 162)
        d.rectangle([lx - 1, gy - 11, lx + 1, gy], fill=A(st))
        d.rectangle([lx - 3, gy - 17, lx + 3, gy - 11], fill=A(st))
        d.polygon([(lx - 6, gy - 17), (lx + 6, gy - 17), (lx, gy - 22)], fill=A(scale(st, 0.8)))
        d.rectangle([lx - 3, gy, lx + 3, gy + 1], fill=A(scale(st, 0.8)))
        e.rectangle([lx - 1, gy - 16, lx + 1, gy - 12], fill=A(YELLOW))
    for sgn in (-1, 1):
        e.rectangle([cx + sgn * 20 - 2, gy - 26, cx + sgn * 20 + 2, gy - 4], fill=A(red, 110))
    e.rectangle([cx - 30, top + 5, cx + 30, top + 8], fill=A(red, 65))
    return dict(body=prem(img), light=light(emi, 2.2, 3, 0.45), w=w, h=h)


# ----------------------------------------------------------------------------
# Rail viaduct + Shinkansen & Yamanote Commuter Train
VIA_PERIOD = 240


def viaduct():
    img, emi = new(VIA_PERIOD, H0), new(VIA_PERIOD, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    con, con2, hi = (122, 116, 152), (76, 70, 104), (182, 176, 214)
    for px in (0, 120):
        d.rectangle([px + 24, RAIL + 6, px + 34, HORIZ + 8], fill=A(con2))
        d.line([px + 24, RAIL + 6, px + 24, HORIZ + 8], fill=A(con))
        d.polygon([(px + 18, RAIL + 6), (px + 40, RAIL + 6), (px + 34, RAIL + 11), (px + 24, RAIL + 11)], fill=A(con2))
    d.rectangle([0, RAIL, VIA_PERIOD - 1, RAIL + 5], fill=A(con))
    d.line([0, RAIL, VIA_PERIOD - 1, RAIL], fill=A(hi))
    d.line([0, RAIL + 5, VIA_PERIOD - 1, RAIL + 5], fill=A(con2))
    for x in range(0, VIA_PERIOD, 10):
        d.point((x, RAIL + 3), fill=A(con2))
    for mx in (12, 92, 172):
        d.line([mx, RAIL - 24, mx, RAIL - 1], fill=A(con2))
        d.line([mx, RAIL - 22, mx + 7, RAIL - 22], fill=A(con2))
        d.point((mx, RAIL - 24), fill=A(hi))
    d.line([0, RAIL - 20, VIA_PERIOD - 1, RAIL - 20], fill=A((68, 62, 94)))
    e.point((52, RAIL + 2), fill=A(CYAN))
    e.point((172, RAIL + 2), fill=A(PEACH))
    row0, (img, emi) = crop_rows(img, emi)
    return dict(body=prem(img), light=light(emi, 1.2, 2, 0.35), row0=row0, period=VIA_PERIOD)


def shinkansen():
    """Sleek N700S Shinkansen: crisp dual blue stripes, illuminated cabin windows."""
    hh = 16
    white, grey, blue, dark = (244, 246, 252), (192, 196, 214), (36, 92, 224), (32, 32, 50)
    win = (255, 236, 184)
    out = {}
    w = 78
    img, emi = new(w, hh), new(w, hh)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    d.rectangle([0, 2, w - 1, 13], fill=A(white))
    d.line([1, 1, w - 2, 1], fill=A(white))
    d.line([0, 2, w - 1, 2], fill=A((255, 255, 255)))
    d.rectangle([0, 9, w - 1, 10], fill=A(blue))
    d.line([0, 11, w - 1, 11], fill=A(grey))
    d.rectangle([0, 12, w - 1, 13], fill=A(grey))
    d.rectangle([1, 14, w - 2, 15], fill=A(dark))
    for x in range(7, w - 9, 6):
        d.rectangle([x, 4, x + 3, 7], fill=A((54, 56, 86)))
        e.rectangle([x, 4, x + 3, 7], fill=A(win))
    for x in (2, w - 4):
        d.rectangle([x, 4, x + 1, 11], fill=A(grey))
    d.line([w - 1, 2, w - 1, 13], fill=A(grey))
    for bx in (10, w - 20):
        d.rectangle([bx, 14, bx + 9, 15], fill=A((68, 68, 94)))
    out["shin.mid"] = (prem(img), light(emi, 1.2, 2, 0.32))

    w = 94
    img, emi = new(w, hh), new(w, hh)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    top = [(0, 1), (42, 1), (50, 2), (60, 4), (72, 8), (84, 10), (93, 12)]
    for x in range(w):
        for (x0, y0), (x1, y1) in zip(top, top[1:]):
            if x0 <= x <= x1:
                yt = int(round(y0 + (y1 - y0) * (x - x0) / float(max(1, x1 - x0))))
                break
        d.line([x, yt, x, 13], fill=A(white))
        d.point((x, yt), fill=A((255, 255, 255)))
        if yt <= 9:
            d.line([x, max(9, yt + 1), x, 10], fill=A(blue))
        d.line([x, max(12, yt + 1), x, 13], fill=A(grey))
    d.rectangle([1, 14, w - 8, 15], fill=A(dark))
    for x in range(6, 42, 6):
        d.rectangle([x, 4, x + 3, 7], fill=A((54, 56, 86)))
        e.rectangle([x, 4, x + 3, 7], fill=A(win))
    d.polygon([(50, 4), (58, 4), (63, 7), (50, 7)], fill=A((36, 40, 68)))
    d.line([51, 4, 57, 4], fill=A((120, 170, 230)))
    d.rectangle([83, 11, 86, 12], fill=A((255, 250, 220)))
    e.rectangle([83, 11, 86, 12], fill=A((255, 250, 220)))
    out["shin.nose"] = (prem(img), light(emi, 1.4, 2, 0.38))
    return out


def commuter():
    hh = 17
    silver, sil2, band, dark = (206, 210, 224), (146, 150, 174), GREEN, (32, 32, 50)
    win = (255, 240, 196)
    out = {}
    for name, w, cab in (("com.mid", 72, False), ("com.cab", 72, True)):
        img, emi = new(w, hh), new(w, hh)
        d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
        d.rectangle([0, 2, w - 2, 14], fill=A(silver))
        d.line([0, 2, w - 2, 2], fill=A((240, 242, 250)))
        d.rectangle([0, 3, w - 2, 4], fill=A(band))
        d.rectangle([0, 11, w - 2, 12], fill=A(band))
        d.rectangle([0, 13, w - 2, 14], fill=A(sil2))
        d.rectangle([2, 15, w - 4, 16], fill=A(dark))
        d.rectangle([6, 0, 18, 1], fill=A(sil2))
        xs = 4
        for k in range(4):
            dx = xs + k * 17
            if dx + 5 < w - (12 if cab else 2):
                d.rectangle([dx, 5, dx + 4, 13], fill=A(sil2))
                d.rectangle([dx + 1, 6, dx + 3, 9], fill=A((54, 56, 86)))
                e.rectangle([dx + 1, 6, dx + 3, 9], fill=A(win))
            if dx + 15 < w - (12 if cab else 2):
                d.rectangle([dx + 6, 6, dx + 14, 9], fill=A((54, 56, 86)))
                e.rectangle([dx + 6, 6, dx + 14, 9], fill=A(win))
        if cab:
            d.rectangle([w - 11, 2, w - 2, 14], fill=A(silver))
            d.rectangle([w - 5, 3, w - 2, 14], fill=A(band))
            d.rectangle([w - 9, 5, w - 4, 9], fill=A((36, 40, 68)))
            d.rectangle([w - 4, 12, w - 2, 13], fill=A((255, 250, 220)))
            e.rectangle([w - 4, 12, w - 2, 13], fill=A((255, 250, 220)))
        out[name] = (prem(img), light(emi, 1.2, 2, 0.32))
    return out


# ----------------------------------------------------------------------------
# Elevated Tokyo Night Street District (cleanly BEHIND the expressway wall!)
# Integrates Konbini, Ramen Yatai, Vending Machines & Swaying Lanterns with zero car occlusion.
DISTRICT_PERIOD = 2240
VEND_POS = ((140, (0, 1, 2)), (1140, (2, 0)), (1920, (1, 0, 2)))
STALL_X = 860
KONBINI_X = 1420


def lantern_sprite():
    w, h = 9, 13
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    d.rectangle([3, 0, 5, 1], fill=(28, 22, 36, 255))
    d.ellipse([0, 1, 8, 11], fill=A(RED))
    d.rectangle([3, 11, 5, 12], fill=(28, 22, 36, 255))
    for y in (3, 6, 9):
        d.line([1, y, 7, y], fill=A((162, 28, 34)))
    d.line([2, 3, 2, 8], fill=A((255, 124, 98)))
    e.ellipse([1, 2, 7, 10], fill=A((255, 96, 60), 150))
    e.rectangle([3, 4, 5, 8], fill=A((255, 178, 96)))
    return prem(img), light(emi, 2.2, 3, 0.50)


def _vending(d, e, x, y1, kind):
    y0 = y1 - 24
    body = ((232, 232, 242), (212, 46, 52), (50, 96, 224))[kind % 3]
    d.rectangle([x, y0, x + 13, y1], fill=A(body))
    d.line([x, y0, x + 13, y0], fill=A(mix(body, (255, 255, 255), 0.55)))
    d.line([x + 13, y0, x + 13, y1], fill=A(scale(body, 0.6)))
    d.rectangle([x + 1, y0 + 2, x + 12, y0 + 14], fill=(204, 224, 240, 255))
    e.rectangle([x + 1, y0 + 2, x + 12, y0 + 14], fill=A((210, 238, 255), 220))
    cols = (CORAL, YELLOW, CYAN, GREEN, PEACH, VIOLET, (255, 255, 255), BLUE)
    for r in range(3):
        for c in range(5):
            cc = cols[(r * 3 + c + kind) % len(cols)]
            d.rectangle([x + 2 + c * 2, y0 + 3 + r * 4, x + 2 + c * 2, y0 + 5 + r * 4], fill=A(cc))
            e.rectangle([x + 2 + c * 2, y0 + 3 + r * 4, x + 2 + c * 2, y0 + 5 + r * 4], fill=A(cc))
    d.rectangle([x + 2, y0 + 17, x + 8, y0 + 21], fill=(22, 20, 34, 255))
    e.point((x + 11, y0 + 16), fill=A(GREEN))


def district():
    """Low Japanese street-life strip tucked right behind the expressway concrete barrier."""
    period = DISTRICT_PERIOD
    img, emi = new(period, H0), new(period, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    meta = dict(lanterns=[])
    y1 = WALL + 1

    # Vending machine clusters
    for vx, kinds in VEND_POS:
        for k, kind in enumerate(kinds):
            _vending(d, e, vx + k * 16, y1, kind)

    # Warm Yatai / Ramen stall
    sx, sw, sh = STALL_X, 92, 42
    y0 = y1 - sh
    wood, wood2 = (94, 62, 52), (56, 36, 36)
    d.rectangle([sx, y0 + 6, sx + sw, y1], fill=A(wood2))
    d.rectangle([sx + 4, y0 + 12, sx + sw - 4, y1 - 10], fill=(252, 198, 124, 255))
    e.rectangle([sx + 4, y0 + 12, sx + sw - 4, y1 - 10], fill=A((255, 190, 112), 215))
    for k in range(3):
        hx = sx + 20 + k * 24
        d.ellipse([hx, y1 - 24, hx + 6, y1 - 18], fill=(38, 26, 36, 255))
        d.rectangle([hx - 2, y1 - 18, hx + 8, y1 - 10], fill=(38, 26, 36, 255))
        e.ellipse([hx, y1 - 24, hx + 6, y1 - 18], fill=(36, 20, 12, 255))
        e.rectangle([hx - 2, y1 - 18, hx + 8, y1 - 10], fill=(36, 20, 12, 255))
    d.rectangle([sx + 2, y1 - 10, sx + sw - 2, y1], fill=A(wood))
    d.line([sx + 2, y1 - 10, sx + sw - 2, y1 - 10], fill=A(mix(wood, (255, 255, 255), 0.35)))
    e.rectangle([sx + 2, y1 - 10, sx + sw - 2, y1], fill=(28, 14, 8, 255))
    d.polygon([(sx - 6, y0 + 6), (sx + sw + 6, y0 + 6), (sx + sw, y0), (sx, y0)], fill=A(wood))
    d.line([sx, y0, sx + sw, y0], fill=A(mix(wood, (255, 255, 255), 0.38)))
    noren = (42, 58, 152)
    for k in range(6):
        nx = sx + 5 + k * 14
        d.rectangle([nx, y0 + 7, nx + 11, y0 + 19], fill=A(noren))
        d.ellipse([nx + 4, y0 + 11, nx + 7, y0 + 14], fill=A(CREAM))
        e.rectangle([nx, y0 + 7, nx + 11, y0 + 19], fill=A(noren, 65))
    for lx in (sx - 4, sx + sw // 2 - 4, sx + sw - 5):
        meta["lanterns"].append((lx, y0 + 6))

    # Glowing 24H Konbini storefront (tastefully balanced cool glow so it blends with night neons)
    kx, kw, kh = KONBINI_X, 136, 48
    y0 = y1 - kh
    d.rectangle([kx, y0, kx + kw, y1], fill=(168, 174, 198, 255))
    d.line([kx, y0, kx + kw, y0], fill=(214, 222, 240, 255))
    for k, c in enumerate((CYAN, CREAM, PEACH)):
        d.rectangle([kx, y0 + 2 + k * 3, kx + kw, y0 + 4 + k * 3], fill=A(c))
        e.rectangle([kx, y0 + 2 + k * 3, kx + kw, y0 + 4 + k * 3], fill=A(c, 195))
    gy0, gy1 = y0 + 13, y1 - 4
    d.rectangle([kx + 3, gy0, kx + kw - 3, gy1], fill=(164, 198, 224, 255))
    e.rectangle([kx + 3, gy0, kx + kw - 3, gy1], fill=A((138, 186, 218), 155))
    prod = (CORAL, YELLOW, CYAN, GREEN, PEACH, VIOLET, BLUE, CREAM)
    for s in range(4):
        shx = kx + 8 + s * 32
        if 52 < shx - kx < 82:
            continue
        for r in range(4):
            yy = gy0 + 4 + r * 7
            d.rectangle([shx, yy + 4, shx + 22, yy + 5], fill=(116, 120, 148, 255))
            e.rectangle([shx, yy + 4, shx + 22, yy + 5], fill=(64, 68, 92, 255))
            for c in range(7):
                cc = prod[(s * 5 + r * 3 + c) % len(prod)]
                d.rectangle([shx + c * 3, yy, shx + c * 3 + 1, yy + 3], fill=A(cc))
                e.rectangle([shx + c * 3, yy, shx + c * 3 + 1, yy + 3], fill=A(scale(cc, 0.78)))
    for mx in (kx + 3, kx + 35, kx + 59, kx + 75, kx + 91, kx + kw - 3):
        d.line([mx, gy0, mx, gy1], fill=(68, 72, 96, 255))
        e.line([mx, gy0, mx, gy1], fill=(28, 30, 44, 255))
    # Pole sign
    px = kx - 22
    d.rectangle([px, y0 - 28, px + 1, y1], fill=(78, 70, 108, 255))
    d.rectangle([px - 9, y0 - 44, px + 10, y0 - 27], fill=(28, 26, 42, 255))
    for k, c in enumerate((CYAN, CREAM, PEACH)):
        d.rectangle([px - 7, y0 - 42 + k * 5, px + 8, y0 - 39 + k * 5], fill=A(c))
        e.rectangle([px - 7, y0 - 42 + k * 5, px + 8, y0 - 39 + k * 5], fill=A(c))

    row0, (img, emi) = crop_rows(img, emi)
    return dict(body=prem(img), light=light(emi, 2.0, 3, 0.42), row0=row0, period=period, meta=meta)


# ----------------------------------------------------------------------------
# Shuto / Wangan Elevated Expressway
ROAD_PERIOD = 520


def road():
    """Crisp wet elevated expressway with widely spaced streetlights and clean lane markings."""
    period = ROAD_PERIOD
    img, emi = new(period, H0), new(period, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    asph = (20, 13, 38)
    wall = mix(asph, (120, 102, 186), 0.28)
    lampc = mix(PEACH, YELLOW, 0.52)
    lamp_top = 166

    # Sleek expressway streetlights (only 2 per 520 px -> clean rhythm, never cluttered)
    for lx in (90, 350):
        pole = mix(asph, (148, 138, 198), 0.38)
        d.line([lx, lamp_top + 4, lx, WALL], fill=A(pole))
        d.line([lx + 1, lamp_top + 8, lx + 1, WALL], fill=A(scale(pole, 0.68)))
        # Graceful curved arm reaching out over the highway
        d.line([lx, lamp_top + 4, lx + 4, lamp_top], fill=A(pole))
        d.line([lx + 4, lamp_top, lx + 18, lamp_top - 2], fill=A(pole))
        d.rectangle([lx + 14, lamp_top - 1, lx + 20, lamp_top], fill=A(mix(pole, CREAM, 0.3)))
        e.rectangle([lx + 14, lamp_top, lx + 20, lamp_top + 1], fill=A(lampc))
        e.line([lx + 8, lamp_top, lx + 26, lamp_top], fill=A(lampc, 95))

    # Concrete sound barrier wall
    d.rectangle([0, WALL, period - 1, ASPH - 1], fill=A(wall))
    d.line([0, WALL, period - 1, WALL], fill=A(mix(wall, (206, 194, 255), 0.48)))
    d.line([0, WALL + 1, period - 1, WALL + 1], fill=A(mix(wall, (160, 148, 210), 0.25)))
    d.line([0, ASPH - 1, period - 1, ASPH - 1], fill=A(scale(wall, 0.52)))
    for px in range(0, period, 32):
        d.line([px, WALL + 2, px, ASPH - 2], fill=A(scale(wall, 0.68)))
    for px in range(16, period, 32):
        e.rectangle([px, WALL + 5, px + 1, WALL + 5], fill=A(PEACH))

    # Smooth wet dark asphalt gradient (clean longitudinal sheen, zero noisy dots!)
    for r in range(ASPH, DECK_BOT):
        t = (r - ASPH) / float(DECK_BOT - ASPH)
        base_c = mix(scale(asph, 1.32), scale(asph, 0.52), t)
        d.line([0, r, period - 1, r], fill=A(base_c))
        # Subtle horizontal wet sheen streaks
        if r < EDGE and (r % 3 == 0):
            for sx in range((r * 37) % 40, period, 46):
                ln = 10 + (sx * 7 % 14)
                d.line([sx, r, min(period - 1, sx + ln), r], fill=A(scale(base_c, 1.18)))

    # Crisp Japanese highway lane markings
    mark = scale(CREAM, 0.68)
    d.line([0, ASPH + 2, period - 1, ASPH + 2], fill=A(scale(YELLOW, 0.58)))
    d.line([0, EDGE, period - 1, EDGE], fill=A(mark))
    d.line([0, EDGE + 1, period - 1, EDGE + 1], fill=A(scale(mark, 0.5)))
    for i, ln in enumerate(LANES[:-1]):
        ly = ln + 11
        for dx in range(i * 26, period, 52):
            d.rectangle([dx, ly, dx + 17, ly + 1], fill=A(mark))

    # Clean elevated deck guardrail & dark concrete underside
    d.rectangle([0, EDGE + 2, period - 1, DECK_BOT], fill=A((12, 9, 22)))
    d.line([0, EDGE + 3, period - 1, EDGE + 3], fill=A(mix(wall, (206, 194, 255), 0.34)))
    d.line([0, EDGE + 4, period - 1, EDGE + 4], fill=A(scale(wall, 0.6)))
    for px in range(8, period, 26):
        d.rectangle([px, EDGE + 3, px + 1, DECK_BOT - 1], fill=A(scale(wall, 0.85)))
    d.line([0, DECK_BOT, period - 1, DECK_BOT], fill=A((6, 4, 12)))

    row0, (img, emi) = crop_rows(img, emi)
    # Soft stepped sodium light cones falling onto the wet asphalt
    add = np.zeros((H0, period, 3), dtype=np.float32)
    yy, xx = np.mgrid[0:H0, 0:period].astype(np.float32)
    for lx in (90, 350):
        cx, cy = lx + 17, lamp_top + 1
        dy = yy - cy
        dxn = (xx - cx) / (8.0 + np.maximum(dy, 0.0) * 0.46)
        cone = np.clip(1.0 - dxn * dxn, 0.0, 1.0) * np.clip(dy / 8.0, 0.0, 1.0) * np.clip(1.0 - dy / 172.0, 0.0, 1.0)
        cone = np.floor(cone * 6.0) / 6.0
        add += cone[..., None] * np.array(lampc, dtype=np.float32) * 0.14
    add[EDGE + 2:] = 0.0
    lt = light(emi, 2.0, 3, 0.45).astype(np.float32)
    lt[..., :3] = np.maximum(lt[..., :3], add[row0:row0 + lt.shape[0]])
    return dict(body=prem(img), light=lt.clip(0, 255).astype(np.uint8), row0=row0, period=period)


def gantry():
    """Clean Japanese Wangan Expressway green overhead highway sign gantry."""
    w, h = 210, 114
    img, emi = new(w, h), new(w, h)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    gcol = (76, 72, 112)
    ghi = (128, 122, 174)
    # Truss post & beam
    d.rectangle([198, 26, 202, h - 1], fill=A(gcol))
    d.line([198, 26, 198, h - 1], fill=A(ghi))
    d.rectangle([4, 24, 202, 27], fill=A(gcol))
    d.line([4, 24, 202, 24], fill=A(ghi))
    d.line([4, 31, 198, 31], fill=A(scale(gcol, 0.72)))
    for tx in range(10, 196, 12):
        d.line([tx, 27, tx + 6, 31], fill=A(scale(gcol, 0.8)))
    for bx, word, sub, bw in ((12, "WANGAN", "BAYSHORE", 92), (114, "TOKYO", "ROUTE 86", 76)):
        board = (16, 92, 74)
        d.rectangle([bx, 2, bx + bw, 30], fill=A(board))
        d.rectangle([bx, 2, bx + bw, 30], outline=A(mix(board, CREAM, 0.72)))
        draw_text(d, bx + 6, 6, word, A(CREAM), 2)
        draw_text(e, bx + 6, 6, word, A(scale(CREAM, 0.45)), 2)
        draw_text(d, bx + 6, 20, sub, A(scale(CREAM, 0.85)), 1)
        draw_bitmap(d, bx + bw - 14, 19, PICTOS["arrow"][1:6], A(YELLOW), 1)
        draw_bitmap(e, bx + bw - 14, 19, PICTOS["arrow"][1:6], A(scale(YELLOW, 0.55)), 1)
    return dict(body=prem(img), light=light(emi, 1.4, 2, 0.30), w=w, h=h)


# ----------------------------------------------------------------------------
# Iconic JDM & Liberty Walk Cars (Hi-Bit 4K Pixel Art: L ~ 88..102 art px, clean 3-tone shading)
# Side view facing right; x from rear bumper, y up from ground.
CAR_H = 40
CAR_OX = 12
WD = 14               # wheel diameter in art px
INK = (14, 11, 26)
AERO = (20, 17, 30)
AERO2 = (76, 68, 102)
CAR_GLASS = (38, 34, 82)


def _gt_wing(x0, x1, y, posts, col=None, ph=4):
    """Clean bolt-on GT wing with swan-neck uprights and endplate."""
    def f(d, P, body):
        c = body if col is None else col
        for px, py in posts:
            d.line(P([(px, py), (px - 1, y - 1)]), fill=A(AERO))
            d.line(P([(px + 1, py), (px, y - 1)]), fill=A(AERO2))
        # Main wing plane
        d.rectangle(P([(x0, y + 1)])[0] + P([(x1, y)])[0], fill=A(scale(c, 0.65)))
        d.line(P([(x0 - 1, y + 1), (x1 + 1, y + 1)]), fill=A(mix(c, (255, 255, 255), 0.35)))
        # Side endplate
        d.polygon(P([(x0 - 1, y + 3), (x0 - 1, y - ph + 2), (x0 + 2, y - ph + 2), (x0 + 4, y + 3)]), fill=A(scale(c, 0.85)))
        d.line(P([(x0 - 1, y + 3), (x0 + 4, y + 3)]), fill=A(mix(c, (255, 255, 255), 0.55)))
    return f


def _duck(pts, col=None):
    def f(d, P, body):
        c = body if col is None else col
        d.polygon(P(pts), fill=A(c))
        d.line(P([pts[0], pts[1]]), fill=A(mix(c, (255, 255, 255), 0.45)))
    return f


def _hoop_wing(x0, x1, y_base, y_top, col=None):
    """Iconic Toyota Supra MK4 high-arch hoop wing."""
    def f(d, P, body):
        c = body if col is None else col
        d.line(P([(x0 + 1, y_base), (x0 - 2, y_top - 1)]), fill=A(scale(c, 0.72)), width=2)
        d.line(P([(x1, y_base + 1), (x1 - 1, y_top - 1)]), fill=A(scale(c, 0.58)), width=2)
        d.rectangle(P([(x0 - 3, y_top + 1)])[0] + P([(x1 + 1, y_top - 1)])[0], fill=A(c))
        d.line(P([(x0 - 3, y_top + 1), (x1 + 1, y_top + 1)]), fill=A(mix(c, (255, 255, 255), 0.5)))
        d.line(P([(x0 - 3, y_top - 1), (x1 + 1, y_top - 1)]), fill=A(scale(c, 0.6)))
    return f


JDM_CARS = {
    # 1. Nissan Skyline GT-R R34 (Midnight Purple/Violet, taut 2-door coupe, twin round tails)
    "r34": dict(
        L=96, body=(134, 88, 246), glow=CYAN, rim=(214, 198, 168), wheels=(20, 76), belt=18,
        profile=[
            (0, 5), (0, 16), (2, 18.5), (18, 19), (30, 26.5), (50, 27), (56, 25.5),
            (68, 19), (88, 17.5), (94, 15.5), (96, 12.5), (96, 3.5),
        ],
        glass=[
            [(24, 19), (32, 25.4), (42, 25.6), (42, 19)],
            [(44, 19), (44, 25.6), (54, 24.8), (64, 19)],
        ],
        ink=[[(86, 5), (94, 5), (94, 9), (86, 9)]],
        lines=[([(4, 16.5), (86, 16)], "hi2"), ([(43, 6), (43, 17)], "dk"), ([(65, 6), (64, 17)], "dk")],
        over=[_gt_wing(-4, 11, 24, ((4, 18.5), (11, 18.5)), None, 4)],
        head=[(91, 14), (92, 14), (93, 14), (94, 13), (92, 13), (93, 13)],
        tail=[(0, 15), (1, 15), (0, 14), (1, 14), (0, 11), (1, 11), (0, 10), (1, 10)],
        mirror=(62, 19.5),
    ),
    # 2. Mazda RX-7 FD3S (Vibrant Coral-Red, true low teardrop fastback coupe)
    "rx7": dict(
        L=94, body=(242, 74, 86), glow=PEACH, rim=(206, 204, 218), wheels=(18, 73), belt=16,
        profile=[
            (0, 5), (0, 13.5), (4, 16.5), (17, 18.5), (32, 23.5), (46, 23.8), (54, 22.2),
            (66, 16), (84, 13.8), (91, 11.5), (94, 8.5), (94, 3.5),
        ],
        glass=[
            [(22, 17), (33, 22.4), (45, 22.6), (52, 21.4), (63, 16.2)],
        ],
        ink=[[(63, 6), (67, 6), (68, 11), (64, 11)]],
        lines=[([(6, 15), (82, 13)], "hi2"), ([(44, 5), (44, 15)], "dk"), ([(62, 5), (61, 15)], "dk")],
        over=[_gt_wing(-4, 9, 21, ((3, 16.5), (9, 17)), None, 3)],
        head=[(87, 10), (88, 10), (89, 10), (90, 9), (89, 9)],
        tail=[(0, 13), (1, 13), (2, 13), (0, 12), (1, 12), (2, 12)],
        mirror=(60, 17),
    ),
    # 3. Toyota Supra MK4 (Warm City-Pop Gold, flowing fastback glass + iconic high hoop wing)
    "supra": dict(
        L=94, body=(248, 202, 102), glow=VIOLET, rim=(176, 172, 192), wheels=(19, 74), belt=17,
        profile=[
            (0, 5), (0, 14.5), (5, 17.5), (18, 19.5), (33, 24.5), (48, 24.8), (55, 23.5),
            (67, 17), (85, 15.2), (92, 13), (94, 9.5), (94, 3.5),
        ],
        glass=[
            [(22, 18), (34, 23.4), (47, 23.6), (54, 22.6), (64, 17.4)],
        ],
        ink=[[(34, 6), (39, 6), (40, 11), (36, 11)]],
        lines=[([(6, 16), (84, 14.5)], "hi2"), ([(46, 5), (46, 16)], "dk"), ([(64, 5), (63, 16)], "dk")],
        over=[_hoop_wing(3, 15, 17, 26, None)],
        head=[(88, 12), (89, 12), (90, 11), (91, 11), (90, 10)],
        tail=[(0, 14), (1, 14), (2, 14), (0, 13), (1, 13), (2, 13)],
        mirror=(62, 18),
    ),
    # 4. Nissan GT-R R35 LB-Works (Electric Cyan, muscular widebody + tall swan-neck GT wing)
    "r35": dict(
        L=98, body=(18, 224, 246), glow=CORAL, rim=(198, 196, 214), wheels=(21, 77), belt=19,
        profile=[
            (0, 5), (0, 17), (3, 19.5), (16, 20), (29, 26.8), (49, 27.2), (57, 25.8),
            (69, 19.2), (88, 18), (95, 16.2), (98, 13), (98, 3.5),
        ],
        glass=[
            [(24, 19.8), (32, 25.8), (44, 26), (44, 19.8)],
            [(46, 19.8), (46, 26), (55, 25.2), (66, 19.5)],
        ],
        ink=[[(64, 9), (67, 9), (68, 14), (65, 14)]],
        lines=[([(4, 18), (88, 17)], "hi2"), ([(45, 6), (45, 18)], "dk"), ([(66, 6), (65, 18)], "dk")],
        over=[_gt_wing(-6, 12, 29, ((5, 19.5), (13, 19.5)), None, 5)],
        head=[(92, 15), (93, 15), (94, 14), (95, 14), (94, 13), (95, 13)],
        tail=[(0, 16), (1, 16), (0, 15), (1, 15), (0, 11), (1, 11), (0, 10), (1, 10)],
        mirror=(64, 20),
    ),
    # 5. Honda NSX NA1 (Sunset Orange + iconic jet-fighter black roof canopy + integrated wing)
    "nsx": dict(
        L=96, body=(252, 142, 82), glow=YELLOW, rim=(184, 180, 198), wheels=(18, 74), belt=15,
        black_roof=16,
        profile=[
            (0, 5), (0, 14), (3, 16), (25, 16.8), (36, 22.5), (50, 22.8), (57, 21.5),
            (70, 14.8), (86, 12.2), (93, 9.8), (96, 7.8), (96, 3.5),
        ],
        glass=[
            [(28, 16.5), (36, 21.8), (50, 21.8), (56, 20.8), (68, 15)],
        ],
        ink=[[(30, 6), (37, 6), (39, 13), (32, 13)]],
        lines=[([(3, 14.5), (86, 11.8)], "hi2"), ([(42, 5), (42, 14.5)], "dk"), ([(64, 5), (63, 14)], "dk")],
        over=[_hoop_wing(0, 14, 15.5, 19.5, None)],
        head=[(90, 9), (91, 9), (92, 9), (93, 8), (92, 8)],
        tail=[(0, 13), (1, 13), (2, 13), (0, 12), (1, 12), (2, 12)],
        mirror=(64, 15.5),
    ),
    # 6. Porsche 964 RWB (Neon Lavender, iconic 911 sloped flyline + thick ducktail)
    "964": dict(
        L=88, body=(184, 156, 250), glow=LAV, rim=(214, 210, 228), wheels=(20, 69), belt=17,
        profile=[
            (0, 5), (0, 12.5), (3, 15.5), (12, 19), (24, 23.6), (36, 25.8), (45, 26),
            (51, 24.6), (60, 18), (78, 17.4), (84, 16), (87, 13), (88, 9), (88, 3.5),
        ],
        glass=[
            [(26, 18.5), (34, 24.2), (41, 24.8), (42, 24.8), (42, 18.5)],
            [(44, 18.5), (44, 24.8), (49, 24), (57, 18.5)],
        ],
        ink=[],
        lines=[([(43, 6), (43, 17)], "dk"), ([(59, 6), (58, 17)], "dk"), ([(3, 9), (12, 9)], "dk")],
        over=[_duck([(-3, 21.5), (10, 20.5), (7, 17), (0, 16)], None)],
        head=[(83, 14), (84, 14), (85, 14), (83, 13), (84, 13), (85, 13)],
        round_head=True,
        tail=[(0, 13), (1, 13), (2, 13), (3, 13), (0, 12), (1, 12), (2, 12)],
        mirror=(56, 19),
    ),
    # 7. Toyota AE86 Trueno (Classic Panda White/Black two-tone, boxy hatch, ducktail)
    "ae86": dict(
        L=90, body=(236, 234, 244), glow=CYAN, rim=(164, 158, 180), wheels=(18, 70), belt=17,
        two_tone=(28, 25, 42),
        profile=[
            (0, 5), (0, 15.5), (2, 17.5), (9, 18.5), (23, 25.5), (44, 26), (49, 25),
            (60, 18), (80, 16.4), (88, 14.5), (90, 11.5), (90, 3.5),
        ],
        glass=[
            [(13, 19), (24, 24.5), (34, 24.8), (34, 19)],
            [(36, 19), (36, 24.8), (46, 24.8), (57, 18.8)],
        ],
        ink=[],
        lines=[([(35, 6), (35, 17)], "dk"), ([(58, 6), (57, 17)], "dk")],
        over=[_duck([(-2, 19.5), (8, 19), (2, 17)], (28, 25, 42))],
        head=[(85, 13), (86, 13), (87, 13), (86, 12), (87, 12)],
        tail=[(0, 14), (1, 14), (0, 13), (1, 13), (0, 12), (1, 12)],
        mirror=(55, 19),
    ),
}
CAR_ORDER = ("r34", "rx7", "supra", "r35", "nsx", "964", "ae86")


def car_sprite(spec):
    """Build crisp Hi-Bit JDM car body + emissive lights sprite. Zero jaggies, zero noisy rivets."""
    L = spec["L"]
    W = L + CAR_OX + 6
    H = CAR_H
    img, emi = new(W, H), new(W, H)
    d = ImageDraw.Draw(img)

    def P(pts):
        return [(CAR_OX + int(round(x)), H - 1 - int(round(y))) for x, y in pts]

    body = spec["body"]
    hi = mix(body, (255, 255, 255), 0.45)
    hi2 = mix(body, (255, 255, 255), 0.22)
    cols = {"hi": hi, "hi2": hi2, "dk": scale(body, 0.56), "dk2": scale(body, 0.78)}

    d.polygon(P(spec["profile"]), fill=A(body))
    a = np.asarray(img).copy()
    belt = spec["belt"]
    tt = spec.get("two_tone")
    br = spec.get("black_roof")
    for x in range(W):
        col = np.nonzero(a[:, x, 3])[0]
        if len(col) == 0:
            continue
        top_yy = H - 1 - col[0]
        if br and top_yy > br:
            a[col[0], x, :3] = (82, 74, 114)
        else:
            a[col[0], x, :3] = hi
            if len(col) > 1:
                a[col[1], x, :3] = hi2
        for y in col[1:]:
            yy = H - 1 - y
            if br and yy > br:
                a[y, x, :3] = (24, 20, 38)
            elif tt and yy <= 10:
                a[y, x, :3] = tt if yy < 10 else mix(tt, (255, 255, 255), 0.25)
            elif yy <= 5:
                a[y, x, :3] = scale(body, 0.54)
            elif yy <= 8:
                a[y, x, :3] = scale(body, 0.74)
            elif yy <= 11:
                a[y, x, :3] = scale(body, 0.90)
            elif yy == belt - 2 and y > col[1]:
                a[y, x, :3] = hi2
    img = Image.fromarray(a, "RGBA")
    d = ImageDraw.Draw(img)

    # Glass cabin with crisp diagonal sky reflection
    for g in spec["glass"]:
        d.polygon(P(g), fill=A(CAR_GLASS))
        xs = [q[0] for q in g]
        ys = [q[1] for q in g]
        gx = (min(xs) + max(xs)) / 2.0
        d.line(P([(gx - 2, min(ys) + 1), (gx + 1, max(ys) - 1)]), fill=A(mix(CAR_GLASS, CYAN, 0.46)))
        d.line(P([(gx + 1, min(ys) + 1), (gx + 3, max(ys) - 1)]), fill=A(mix(CAR_GLASS, LAV, 0.25)))

    for pts in spec.get("ink", ()):
        d.polygon(P(pts), fill=A(INK))
    for pts, c in spec.get("lines", ()):
        d.line(P(pts), fill=A(cols.get(c, c) if isinstance(c, str) else c))

    mx, my = spec["mirror"]
    d.rectangle(P([(mx, my + 2)])[0] + P([(mx + 2, my)])[0], fill=A(scale(body, 0.72)))
    d.point(P([(mx + 1, my + 2)])[0], fill=A(hi))

    # Sleek aero splitter, side skirts, compact rear diffuser & titanium exhaust tip (no comb teeth!)
    wr, wf = spec["wheels"]
    d.rectangle(P([(wf + 9, 4)])[0] + P([(L + 2, 3)])[0], fill=A(AERO))
    d.line(P([(wf + 9, 4), (L + 1, 4)]), fill=A(AERO2))
    d.rectangle(P([(wr + 9, 4)])[0] + P([(wf - 9, 3)])[0], fill=A(AERO))
    d.line(P([(wr + 9, 4), (wf - 9, 4)]), fill=A(AERO2))
    d.rectangle(P([(0, 4)])[0] + P([(wr - 9, 3)])[0], fill=A(AERO))
    d.line(P([(0, 4), (wr - 9, 4)]), fill=A(AERO2))
    d.rectangle(P([(-2, 6)])[0] + P([(0, 5)])[0], fill=A((182, 188, 214)))

    # Clean wheel arches (smooth subtle fender flare, NO bright rivet dots!)
    arr = np.asarray(img).copy()
    R = WD / 2.0
    flare = scale(body, 0.78)
    flare_hi = mix(body, (255, 255, 255), 0.22)
    for wx in (wr, wf):
        cxp, cyp = CAR_OX + wx - 0.5, H - 1 - (R - 0.5)
        for y in range(H):
            for x in range(W):
                dist = math.hypot(x - cxp, y - cyp)
                up = cyp - y
                if dist <= R + 0.9 and up <= R - 1.5:
                    arr[y, x] = (0, 0, 0, 0)
                elif dist <= R + 1.0 and arr[y, x, 3]:
                    arr[y, x, :3] = (10, 8, 18)
                elif R + 1.0 < dist <= R + 2.8 and up >= -1.0 and arr[y, x, 3]:
                    arr[y, x, :3] = flare_hi if (dist > R + 2.0 and up > R * 0.45) else flare
    img = Image.fromarray(arr, "RGBA")
    d = ImageDraw.Draw(img)

    for f in spec.get("over", ()):
        f(d, P, body)

    # Crisp headlights & iconic taillights
    ed = ImageDraw.Draw(emi)
    for tx, ty in spec["tail"]:
        (px, py), = P([(tx, ty)])
        d.point((px, py), fill=(255, 58, 58, 255))
        ed.point((px, py), fill=(255, 48, 48, 255))
    for hx, hy in spec["head"]:
        (px, py), = P([(hx, hy)])
        d.point((px, py), fill=(255, 248, 214, 255))
        ed.point((px, py), fill=(255, 244, 198, 255))
    if spec.get("round_head"):
        (px, py), = P([spec["head"][1]])
        d.arc([px - 2, py - 2, px + 2, py + 2], 0, 360, fill=A(scale(body, 0.55)))

    tx, ty = spec["tail"][0]
    hx, hy = spec["head"][0]
    meta = dict(
        w=W, h=H, ox=CAR_OX, L=L, wheels=spec["wheels"], wd=WD,
        tail=(CAR_OX + tx, H - 1 - int(round(ty))),
        head=(CAR_OX + hx, H - 1 - int(round(hy))),
        glow=spec["glow"],
    )
    return prem(img), light(emi, 1.3, 2, 0.45), meta


def car_wheel(rim, frame):
    """Tasteful 14px deep-dish JDM wheel: dark tyre, satin metallic lip, 5 rotating spokes, subtle caliper."""
    s = WD
    c = (s - 1) / 2.0
    arr = np.zeros((s, s, 4), dtype=np.uint8)
    # Tame rim luminance so wheels look realistic metallic instead of blinding white rings
    lip = scale(mix(rim, (255, 255, 255), 0.25), 0.82)
    spoke = scale(rim, 0.72)
    dish = (26, 22, 40)
    tyre = (15, 13, 24)
    tyre_hi = (32, 28, 48)
    for y in range(s):
        for x in range(s):
            dist = math.hypot(x - c, y - c)
            if dist > s / 2.0 + 0.15:
                continue
            ang = (math.degrees(math.atan2(y - c, x - c)) - frame * 18.0 + 10.0) % 72.0
            if dist > 5.3:
                arr[y, x] = (tyre_hi if y < c - 2 else tyre) + (255,)
            elif dist > 4.2:
                arr[y, x] = lip + (255,)
            elif dist > 1.6:
                if ang < 18.0:
                    arr[y, x] = spoke + (255,)
                else:
                    # Subtle brake disc / caliper hint behind spokes
                    arr[y, x] = ((96, 36, 42) if (x < c - 1 and abs(y - c) < 2.2) else dish) + (255,)
            else:
                arr[y, x] = scale(spoke, 0.85) + (255,)
    return prem(Image.fromarray(arr, "RGBA"))


# ----------------------------------------------------------------------------
# Quiet Foreground Rooftop Vignette (Girl with headphones + Cat, strictly BELOW the highway)
PALC = {
    "k": (66, 46, 118), "h": (126, 96, 198), "w": (228, 222, 242), "W": CREAM, "g": (166, 156, 192),
    "c": CYAN, "j": LAV, "J": (118, 94, 188), "r": CORAL, "R": (184, 54, 68),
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
    led = np.zeros((5, 5, 4), dtype=np.uint8)
    led[2, 2, :3] = CYAN
    for dx, dy in ((1, 2), (3, 2), (2, 1), (2, 3)):
        led[dy, dx, :3] = scale(CYAN, 0.35)
    out["led"] = led
    return out


FG_PERIOD = 2880
ROOF_X, ROOF_W = 540, 230


def foreground():
    """Minimal low foreground rooftop parapet strictly below the highway deck (never covers cars)."""
    period = FG_PERIOD
    img, emi = new(period, H0), new(period, H0)
    d, e = ImageDraw.Draw(img), ImageDraw.Draw(emi)
    rx, rw, rt = ROOF_X, ROOF_W, GROUND
    roof, roof_hi = (10, 8, 18), (96, 84, 146)
    d.rectangle([rx, rt, rx + rw, H0 - 1], fill=A(roof))
    d.line([rx, rt, rx + rw, rt], fill=A(roof_hi))
    d.line([rx, rt + 1, rx + rw, rt + 1], fill=(44, 38, 72, 255))
    d.line([rx, rt, rx, H0 - 1], fill=(44, 38, 72, 255))
    for wx in range(rx + 14, rx + rw - 16, 22):
        lit = h32(wx, rt + 10, 3) < 0.32
        d.rectangle([wx, rt + 10, wx + 10, rt + 17], fill=(28, 22, 48, 255))
        if lit:
            e.rectangle([wx, rt + 10, wx + 10, rt + 17], fill=A(PEACH, 185))
    # Subtle AC unit on left end of parapet
    ax = rx + 16
    d.rectangle([ax, rt - 10, ax + 16, rt - 1], fill=(34, 28, 56, 255))
    d.line([ax, rt - 10, ax + 16, rt - 10], fill=(84, 74, 128, 255))
    d.ellipse([ax + 3, rt - 8, ax + 10, rt - 2], outline=(72, 64, 112, 255))
    meta = dict(girl=(rx + 96, rt), cat=(rx + 132, rt))
    row0, (img, emi) = crop_rows(img, emi)
    return dict(body=prem(img), light=light(emi, 2.0, 3, 0.38), row0=row0, period=period, meta=meta)


# ----------------------------------------------------------------------------
# Small crisp effect sprites (glows, headlight beam, taillight trail, road pool, haze, bottom fade)
def fx():
    out = {}
    out["white"] = np.full((4, 4, 4), 255, dtype=np.uint8)

    def disc(r, steps):
        s = 2 * r + 1
        g = np.zeros((s, s, 4), dtype=np.uint8)
        yy, xx = np.mgrid[0:s, 0:s]
        v = np.clip(1.0 - np.hypot(xx - r, yy - r) / (r + 0.5), 0.0, 1.0)
        g[..., :3] = (np.floor(v * steps) / steps * 255)[..., None]
        return g

    out["glow3"] = disc(3, 3)
    out["glow7"] = disc(7, 4)

    # Crisp stepped headlight beam cone
    L, h = 76, 15
    b = np.zeros((h, L, 4), dtype=np.uint8)
    for x in range(L):
        fall = (1.0 - x / float(L)) ** 1.45
        spread = 1.0 + x * (h / 2.1) / float(L)
        for y in range(h):
            v = max(0.0, 1.0 - abs(y - 4.0) / spread)
            b[y, x, :3] = int(math.floor(fall * v * 5.0) / 5.0 * 140)
    out["beam"] = b

    # Clean tapered taillight streak
    tr = np.zeros((3, 64, 4), dtype=np.uint8)
    t = np.floor((np.linspace(0.0, 1.0, 64) ** 1.7) * 6.0) / 6.0
    tr[0, :, :3] = (t * 140)[:, None]
    tr[1, :, :3] = (t * 255)[:, None]
    tr[2, :, :3] = (t * 120)[:, None]
    out["trail"] = tr

    # Subtle stepped pool of light on wet road
    pw, ph = 80, 9
    p = np.zeros((ph, pw, 4), dtype=np.uint8)
    for y in range(ph):
        for x in range(pw):
            v = max(0.0, 1.0 - ((x - pw / 2.0) / (pw / 2.0)) ** 2) * (1.0 - y / float(ph))
            p[y, x, :3] = int(math.floor(v * 4.0) / 4.0 * 240)
    out["pool"] = p

    # Star sparkle cross
    sp = np.zeros((7, 7, 4), dtype=np.uint8)
    for k in range(7):
        v = 255 if k == 3 else 145 if k in (2, 4) else 65
        sp[3, k, :3] = np.maximum(sp[3, k, :3], v)
        sp[k, 3, :3] = np.maximum(sp[k, 3, :3], v)
    out["sparkle"] = sp

    # Atmospheric horizon haze band
    hz = np.zeros((64, 8, 4), dtype=np.uint8)
    for y in range(64):
        hz[y, :, :3] = int(math.floor(((y / 63.0) ** 1.55) * 7.0) / 7.0 * 255)
    out["haze"] = hz

    # Very fine, light pixel-art diagonal rain streaks (1 art-px thin, crisp)
    rf = np.zeros((9, 3, 4), dtype=np.uint8)
    for y in range(9):
        x = 2 - (y * 2) // 8
        v = int(round((0.28 + 0.72 * (y / 8.0)) * 255))
        rf[y, x, :3] = v
    out["rain.far"] = rf

    rn = np.zeros((13, 4, 4), dtype=np.uint8)
    for y in range(13):
        x = 3 - (y * 3) // 12
        v = int(round((0.22 + 0.78 * (y / 12.0)) * 255))
        rn[y, x, :3] = v
    out["rain.near"] = rn

    # Tiny horizontal wet-asphalt raindrop ripple glint
    spl = np.zeros((1, 5, 4), dtype=np.uint8)
    spl[0, :, :3] = ((70, 70, 70), (165, 165, 165), (255, 255, 255), (165, 165, 165), (70, 70, 70))
    out["splash"] = spl

    # Subtle bottom OLED black fade strip (tiled horizontally, 128 px wide -> zero overflow!)
    vb = np.zeros((16, 128, 4), dtype=np.uint8)
    for y in range(16):
        cov = min(1.0, (y + 1) / 14.0)
        for x in range(128):
            if BAYER[y % 4, x % 4] < cov:
                vb[y, x, 3] = 255
    out["vigB"] = vb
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
    for i, (w, h) in enumerate(((260, 76), (180, 56), (310, 88), (150, 48), (220, 68), (190, 58))):
        l, s, r = cloud(i, w, h)
        S["cloud%d.l" % i], S["cloud%d.s" % i], S["cloud%d.r" % i] = l, s, r
        M["clouds"].append((w, h))
    S["fuji.b"], S["fuji.s"] = fuji()
    city_lights = {}
    for i, name in enumerate(("far", "mid", "near")):
        c = city(i)
        S[name + ".b"], S[name + ".l"] = c["body"], c["light"]
        city_lights[name] = c["light"]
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
    dist = district()
    S["dist.b"], S["dist.l"] = dist["body"], dist["light"]
    M["dist"] = dict(row0=dist["row0"], period=dist["period"], **dist["meta"])
    S["wetref"] = make_wet_reflection(city_lights["mid"], city_lights["near"], dist["light"], CITY_PERIOD[2])
    r = road()
    S["road.b"], S["road.l"] = r["body"], r["light"]
    M["road"] = dict(row0=r["row0"], period=r["period"])
    g = gantry()
    S["gantry.b"], S["gantry.l"] = g["body"], g["light"]
    M["gantry"] = dict(w=g["w"], h=g["h"])
    M["cars"] = {}
    for name in CAR_ORDER:
        b, l, meta = car_sprite(JDM_CARS[name])
        S["car." + name + ".b"], S["car." + name + ".l"] = b, l
        for f in range(4):
            S["wheel.%s.%d" % (name, f)] = car_wheel(JDM_CARS[name]["rim"], f)
        M["cars"][name] = meta
    S.update(people())
    S["lantern.b"], S["lantern.l"] = lantern_sprite()
    fg = foreground()
    S["fg.b"], S["fg.l"] = fg["body"], fg["light"]
    M["fg"] = dict(row0=fg["row0"], period=fg["period"], **fg["meta"])
    S.update(fx())
    return S, M


if __name__ == "__main__":
    import sys
    S, M = build()
    names = sys.argv[2:] or [n for n in S if n.startswith(("car.", "girl", "cat", "tower.b", "castle.b", "torii.b", "shin", "com.", "lantern"))]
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
