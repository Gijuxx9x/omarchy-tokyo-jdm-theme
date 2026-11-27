#!/usr/bin/python3
"""Tokto JDM pixel-art screensaver: clean 4K Hi-Bit scene engine.

One continuous Tokyo / Wangan night-drive world spanning every monitor seamlessly.
Pure function of the wall clock and fixed seed so per-monitor processes stay 100% in sync
without talking to each other.

Resolution: ROWS = 360 visible art rows on 16:9 (640x360 art px):
  - 1920x1080 (1080p) -> 3x exact integer pixels
  - 2560x1440 (1440p) -> 4x exact integer pixels
  - 3840x2160 (4K)    -> 6x exact integer pixels

Zero noisy block explosions, zero scanning lasers, zero floating particle clutter.
Only calm, atmospheric Tokyo JDM animations: smooth 60 fps parallax, iconic JDM cars on
wet tarmac, Shinkansen & commuter trains, gentle twilight-to-midnight cycle, subtle neon
flicker, and very fine light diagonal rain with wet asphalt shimmer.
"""
import functools
import hashlib
import math
import os
import pickle
import numpy as np

import tokto_art as art
from tokto_art import (
    H0, HORIZ, RAIL, WALL, ASPH, LANES, EDGE, DECK_BOT, GROUND, SEED, WD, h32,
)

ROWS = 360            # art rows on a standard 16:9 screen (640x360 -> 6x exact = 4K 3840x2160)
hc = functools.lru_cache(maxsize=16384)(h32)
FPS = 60              # target frame rate, uniform across monitors
CAM = 44.0            # expressway scroll speed in art px/s (smooth, unhurried night cruise)
SCENES = ("sunset", "dusk", "midnight", "deep")

# Calm continuous mood cycle: hold each mood for 42 s, silky 12 s cross-fade to the next
MOOD_HOLD = 42.0
MOOD_FADE = 12.0
MOOD_STEP = MOOD_HOLD + MOOD_FADE


def _c(c, k=1.0):
    return (c[0] / 255.0 * k, c[1] / 255.0 * k, c[2] / 255.0 * k)


def _t(c):
    """Tint that turns near-white city silhouettes (face value 200) into this colour."""
    return (c[0] / 200.0, c[1] / 200.0, c[2] / 200.0)


MOODS = {
    "sunset": dict(
        sky=(1.0, 0.0, 0.0, 0.0), star=0.25, sun=1.0, moon=0.0, meteor=0.45,
        cl_l=_c((242, 118, 102)), cl_s=_c((92, 42, 108)), cl_r=_c((255, 214, 152)),
        fuji_b=_c((96, 44, 108)), fuji_s=_c((255, 182, 152)),
        far=_t((98, 52, 134)), mid=_t((54, 26, 94)), near=_t((26, 13, 52)),
        lm=(0.82, 0.54, 0.58), lm_lit=0.35, lit=0.52, neon=0.82,
        haze=_c((255, 122, 92)), hazek=0.28, via=(0.42, 0.28, 0.46),
        dist=(0.76, 0.58, 0.68), dist_lit=0.72,
        road=(1.22, 0.98, 1.04), lamp=0.58, wet=0.46, obj=(1.0, 0.88, 0.86),
        fg=(0.68, 0.52, 0.62), fg_lit=0.72,
        rain_col=_c((255, 198, 182)), rain_k=0.72,
    ),
    "midnight": dict(
        sky=(0.0, 0.0, 1.0, 0.0), star=1.0, sun=0.0, moon=1.0, meteor=0.75,
        cl_l=_c((58, 48, 118)), cl_s=_c((18, 12, 48)), cl_r=_c((188, 168, 248)),
        fuji_b=_c((26, 18, 64)), fuji_s=_c((172, 166, 232)),
        far=_t((36, 22, 80)), mid=_t((22, 13, 52)), near=_t((12, 7, 30)),
        lm=(0.38, 0.34, 0.58), lm_lit=1.0, lit=1.0, neon=1.0,
        haze=_c((86, 54, 196)), hazek=0.18, via=(0.26, 0.22, 0.42),
        dist=(0.60, 0.56, 0.80), dist_lit=1.0,
        road=(1.0, 1.0, 1.0), lamp=1.0, wet=0.68, obj=(0.86, 0.84, 0.98),
        fg=(0.56, 0.52, 0.78), fg_lit=1.0,
        rain_col=_c((164, 214, 255)), rain_k=1.0,
    ),
}


def lerp_mood(a, b, f):
    out = {}
    for k, va in a.items():
        vb = b[k]
        if isinstance(va, tuple):
            out[k] = tuple(x + (y - x) * f for x, y in zip(va, vb))
        else:
            out[k] = va + (vb - va) * f
    return out


def _variant(a, b, f, **over):
    m = lerp_mood(MOODS[a], MOODS[b], f)
    m.update(over)
    return m


MOODS["dusk"] = _variant(
    "sunset", "midnight", 0.56,
    sky=(0.0, 1.0, 0.0, 0.0), sun=0.0, moon=0.75, star=0.62,
    cl_l=_c((144, 92, 170)), cl_s=_c((48, 24, 88)), cl_r=_c((248, 192, 174)),
    fuji_s=_c((210, 168, 218)), haze=_c((164, 86, 196)), hazek=0.22,
    rain_col=_c((212, 186, 255)), rain_k=0.88,
)
MOODS["deep"] = _variant(
    "midnight", "midnight", 0.0,
    sky=(0.0, 0.0, 0.0, 1.0),
    cl_l=_c((32, 42, 92)), cl_s=_c((10, 12, 36)), cl_r=_c((118, 168, 228)),
    fuji_b=_c((15, 19, 48)), fuji_s=_c((128, 158, 218)),
    far=_t((22, 20, 60)), mid=_t((14, 11, 38)), near=_t((8, 6, 22)),
    lm=(0.30, 0.32, 0.52), haze=_c((36, 86, 184)), hazek=0.14,
    rain_col=_c((128, 226, 255)), rain_k=1.05,
)


# ----------------------------------------------------------------------------
# Texture Atlas Cache
CACHE_DIR = os.path.expanduser("~/.cache/tokto-screensaver")
ATLAS_W = 4096


def _pack(sprites):
    """Shelf packing with 1 px gutter -> (atlas uint8 HxWx4, rects name -> (u, v, w, h))."""
    order = sorted(sprites, key=lambda n: (-sprites[n].shape[0], n))
    rects, x, y, shelf = {}, 1, 1, 0
    for n in order:
        h, w = sprites[n].shape[:2]
        if w + 2 > ATLAS_W:
            raise ValueError("sprite %s too wide (%d)" % (n, w))
        if x + w + 1 > ATLAS_W:
            x, y, shelf = 1, y + shelf + 1, 0
        rects[n] = (x, y, w, h)
        x += w + 1
        shelf = max(shelf, h)
    hh = (y + shelf + 1 + 3) // 4 * 4
    atlas = np.zeros((hh, ATLAS_W, 4), dtype=np.uint8)
    for n, (u, v, w, h) in rects.items():
        atlas[v:v + h, u:u + w] = sprites[n]
    return atlas, rects


def load_atlas():
    """Build the atlas once and cache it in ~/.cache (shared by per-monitor processes)."""
    here = os.path.dirname(os.path.abspath(__file__))
    hsh = hashlib.sha1()
    for f in ("tokto_art.py", "tokto_scene.py"):
        with open(os.path.join(here, f), "rb") as fh:
            hsh.update(fh.read())
    key = hsh.hexdigest()[:14]
    base = os.path.join(CACHE_DIR, "atlas-" + key)
    try:
        with open(base + ".pkl", "rb") as fh:
            rects, meta = pickle.load(fh)
        atlas = np.load(base + ".npy")
        return atlas, rects, meta
    except Exception:
        pass
    sprites, meta = art.build()
    atlas, rects = _pack(sprites)
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        for old in os.listdir(CACHE_DIR):
            if old.startswith("atlas-") and key not in old:
                os.remove(os.path.join(CACHE_DIR, old))
        tmp = "%s.%d.tmp" % (base, os.getpid())
        with open(tmp, "wb") as fh:
            np.save(fh, atlas)
        os.replace(tmp, base + ".npy")
        with open(tmp, "wb") as fh:
            pickle.dump((rects, meta), fh)
        os.replace(tmp, base + ".pkl")
    except Exception:
        pass
    return atlas, rects, meta


def layout(monitors):
    """hyprctl monitors -j -> ({name: dict(x, w, h, px, pw, ph)}, world_w) in art pixels.

    Uses exact integer device pixels per art pixel (3x for 1080p, 4x for 1440p, 6x for 4K)
    while respecting physical monitor heights when available so pixels stay crisp everywhere.
    """
    mons = []
    for m in sorted(monitors, key=lambda m: (m.get("x", 0), m.get("y", 0))):
        pw, ph = int(m["width"]), int(m["height"])
        mm = float(m.get("physicalHeight") or 0)
        if int(m.get("transform", 0) or 0) % 2:
            pw, ph = ph, pw
            mm = float(m.get("physicalWidth") or 0)
        mons.append((m["name"], pw, ph, mm))
    physical = all(mm > 50 for _, _, _, mm in mons)
    target = min(mm for _, _, _, mm in mons) / float(ROWS) if physical and mons else 0.0
    out, x = {}, 0
    for name, pw, ph, mm in mons:
        px = max(1, int(round(target / (mm / ph)))) if physical else max(1, int(round(ph / float(ROWS))))
        while math.ceil(ph / float(px)) > H0:
            px += 1
        w, h = int(math.ceil(pw / float(px))), int(math.ceil(ph / float(px)))
        out[name] = dict(x=x, w=w, h=h, px=px, pw=pw, ph=ph)
        x += w
    return out, x


# 7 Iconic JDM cars distributed cleanly across the 3 unobstructed highway lanes
# (model, lane 0..2, phase 0..1)
TRAFFIC = [
    ("ae86", 0, 0.08),
    ("964", 0, 0.56),
    ("rx7", 1, 0.22),
    ("supra", 1, 0.72),
    ("r34", 2, 0.14),
    ("nsx", 2, 0.48),
    ("r35", 2, 0.84),
]
LANE_SPEED = (-8.0, 5.5, 14.0)  # relative to camera, art px/s
FACTOR = dict(far=0.05, mid=0.14, near=0.34, via=0.52, dist=0.68, road=1.0, fg=1.35)
TRAIN_SLOT = 38.0


class Scene:
    def __init__(self, x0=0, w=640, h=360, world_w=None, fixed_scene=None, assets=None, born=0.0):
        """All coordinates in art pixels. Scene is anchored to the bottom of H0."""
        self.born = float(born)
        self.bseed = int(self.born) % 99991
        self.m0 = int(hc(self.bseed, 5) * len(SCENES)) if born else 2  # default to midnight when unseeded
        self.x0 = int(x0)
        self.w = int(w)
        self.h = max(8, min(H0, int(h)))
        self.top = H0 - self.h
        self.world_w = int(world_w or w)
        self.fixed_scene = fixed_scene if fixed_scene in MOODS else None
        self.atlas, self.R, self.M = assets or load_atlas()

        Wd = self.world_w
        self.loop = max(Wd + 420, 1180)
        self.sun_x = int(Wd * 0.20)
        self.moon_x = int(Wd * 0.20)
        self.fuji_x = int(Wd * 0.54)
        self.cloud_loop = Wd + 520
        self.cloud_pos = [
            (0.05, 174), (0.24, 146), (0.43, 182),
            (0.62, 138), (0.78, 170), (0.93, 152),
        ]
        # Tile twinkle star positions across the visible slice
        star_w = self.R["stars"][2]
        self.twinkle = []
        base_tile = (self.x0 // star_w) * star_w
        for tx in range(base_tile, self.x0 + self.w + star_w, star_w):
            for (sx, sy, ph) in self.M["twinkle"]:
                lx = tx + sx - self.x0
                if 4 <= lx < self.w - 4:
                    self.twinkle.append((lx, sy, ph))
        self.q = []

    def mood(self, t):
        """Smooth continuous mood interpolation across sunset -> dusk -> midnight -> deep."""
        if self.fixed_scene:
            return MOODS[self.fixed_scene]
        tau = max(0.0, t - self.born)
        idx = int(tau // MOOD_STEP)
        rem = tau - idx * MOOD_STEP
        m_a = MOODS[SCENES[(self.m0 + idx) % len(SCENES)]]
        if rem < MOOD_HOLD:
            return m_a
        f = (rem - MOOD_HOLD) / MOOD_FADE
        # Smoothstep cross-fade
        f = f * f * (3.0 - 2.0 * f)
        m_b = MOODS[SCENES[(self.m0 + idx + 1) % len(SCENES)]]
        return lerp_mood(m_a, m_b, f)

    # -- Quad helpers (each quad: x, y, w, h, u0, v0, u1, v1, r, g, b, a)
    def spr(self, name, x, y, col=(1.0, 1.0, 1.0), a=1.0, k=1.0, flip=False, w=None, h=None, vflip=False):
        u, v, sw, sh = self.R[name]
        w = sw if w is None else w
        h = sh if h is None else h
        if x >= self.w or x + w <= 0:
            return
        u0, u1 = (u + sw, u) if flip else (u, u + sw)
        v0, v1 = (v + sh, v) if vflip else (v, v + sh)
        self.q.append((x, y, w, h, u0, v0, u1, v1, col[0] * k, col[1] * k, col[2] * k, a * k))

    def layer(self, name, off, y, col, a=1.0, rows=None, dh=None, vflip=False):
        """Periodic layer tiled seamlessly to any screen width (never overflows atlas UV)."""
        u, v, pw, sh = self.R[name]
        if rows:
            v, sh = v + rows[0], rows[1]
        h = sh if dh is None else dh
        v0, v1 = (v + sh, v) if vflip else (v, v + sh)
        o = (self.x0 + off) % pw
        oi = int(o)
        x = -(o - oi)
        c = oi
        W = self.w
        r, g, b = col
        while x < W:
            n = min(pw - c, int(W - x) + 2)
            self.q.append((x, y, n, h, u + c, v0, u + c + n, v1, r, g, b, a))
            x += n
            c = 0

    def lx(self, name, pos, off, ow):
        """Screen x of something sitting at layer coordinate `pos` of a periodic layer."""
        pw = self.R[name][2]
        x = (pos - self.x0 - off) % pw
        if x + ow > pw:
            x -= pw
        return x

    def quads(self, t):
        """Build all scene quads back-to-front for wall-clock time t -> float32 (n, 12)."""
        self.q = q = []
        m = self.mood(t)
        W, x0, R, M = self.w, self.x0, self.R, self.M
        spr, layer = self.spr, self.layer
        cam = t * CAM
        white = (1.0, 1.0, 1.0)

        # --- 1. Sky (tiled seamlessly -> zero UV bleed at any width!)
        for name, k in zip(SCENES, m["sky"]):
            if k > 0.003:
                layer("sky." + name, 0.0, 0, (k, k, k), 0.0)

        # Stars (tiled seamlessly) + gentle twinkle
        sk = m["star"]
        if sk > 0.01:
            layer("stars", 0.0, 0, (sk, sk, sk), 0.0)
            for (sx, sy, ph) in self.twinkle:
                tw = 0.5 + 0.5 * math.sin(t * (1.2 + 1.8 * ph) + ph * 40.0)
                if tw > 0.62:
                    spr("sparkle", sx - 3, sy - 3, white, 0.0, sk * (tw - 0.62) * 2.1)

        # Sun / Moon
        if m["sun"] > 0.003:
            spr("sun", self.sun_x - 52 - x0, HORIZ - 104, white, 1.0, m["sun"])
        if m["moon"] > 0.003:
            spr("moon.halo", self.moon_x - 72 - x0, 92 - 72, white, 0.0, m["moon"])
            spr("moon", self.moon_x - 38 - x0, 92 - 38, white, 1.0, min(1.0, m["moon"] * 1.4))

        # Rare, delicate pixel shooting star (clean 1-px tapered streak, no chunky blocks)
        wu, wv = R["white"][0] + 1, R["white"][1] + 1
        slot = int(t // 7.5)
        for s in (slot, slot - 1):
            if hc(s, 7) < m["meteor"] * 0.45:
                tau = t - s * 7.5 - hc(s, 8) * 4.5
                if 0.0 <= tau < 0.55:
                    d = 1 if hc(s, 9) < 0.5 else -1
                    mx = 100 + hc(s, 10) * max(120, self.world_w - 200) + d * 240 * (tau - 0.25) - x0
                    my = 36 + hc(s, 11) * 34 + 95 * tau
                    k = min(1.0, tau * 9.0, (0.55 - tau) * 5.0)
                    for j in range(18):
                        tj = tau - j * 0.006
                        if tj < 0.0:
                            break
                        bx = round(mx - d * 240 * (tau - tj))
                        by = round(my - 95 * (tau - tj))
                        kk = k * ((1.0 - j / 18.0) ** 1.6)
                        c = (1.0, 0.96, 0.92) if j < 3 else (0.72, 0.88, 1.0)
                        q.append((bx, by, 1, 1, wu, wv, wu + 1, wv + 1, c[0] * kk, c[1] * kk, c[2] * kk, 0.0))

        # Sculpted pixel cumulus clouds drifting slowly
        cl, cs, cr = m["cl_l"], m["cl_s"], m["cl_r"]
        for i, (fx, by) in enumerate(self.cloud_pos):
            cw, ch = M["clouds"][i]
            cx = (fx * self.cloud_loop - t * (1.1 + 0.22 * (i % 3))) % self.cloud_loop - 240 - x0
            if cx < W and cx + cw > 0:
                spr("cloud%d.s" % i, cx, by - ch, cs)
                spr("cloud%d.l" % i, cx, by - ch, cl)
                spr("cloud%d.r" % i, cx, by - ch, cr)

        # Mount Fuji
        fx = self.fuji_x - 380 - x0
        spr("fuji.b", fx, HORIZ - 134, m["fuji_b"])
        spr("fuji.s", fx, HORIZ - 134, m["fuji_s"])

        # --- 2. Layered Tokyo Skyline (far, mid + Tower/Castle, near + Torii)
        lit, neon, lm, lml = m["lit"], m["neon"], m["lm"], m["lm_lit"]
        hz, hk = m["haze"], m["hazek"]
        blink = (t * 0.65) % 1.0 < 0.45

        for idx, name in enumerate(("far", "mid", "near")):
            off = cam * FACTOR[name]
            info = M[name]
            layer(name + ".b", off, info["row0"], m[name])
            k = lit * (0.78, 0.90, 1.0)[idx] if name != "near" else neon
            layer(name + ".l", off, info["row0"], (k, k, k), 0.0)

            if name == "mid":
                for lmk, pos in (("tower", art.TOWER_X), ("castle", art.CASTLE_X)):
                    ow, oh = M[lmk]["w"], M[lmk]["h"]
                    x = self.lx("mid.b", pos, off, ow)
                    if x < W:
                        spr(lmk + ".b", x, HORIZ + 6 - oh, lm)
                        spr(lmk + ".l", x, HORIZ + 6 - oh, white, 0.0, lml)
                        if lmk == "tower" and blink:
                            spr("glow3", x + ow // 2 - 3, HORIZ + 6 - oh - 3, (1.0, 0.22, 0.16), 0.0)

            if name == "near":
                ow, oh = M["torii"]["w"], M["torii"]["h"]
                x = self.lx("near.b", art.TORII_X, off, ow)
                if x < W:
                    spr("torii.b", x, WALL + 2 - oh, (lm[0] * 1.12, lm[1] * 1.12, lm[2] * 1.12))
                    spr("torii.l", x, WALL + 2 - oh, white, 0.0, 0.25 + 0.75 * lml)
                # Subtle realistic neon tube shimmer on just a couple of signs (gentle dip, never chaotic)
                lu, lv = R["near.l"][0], R["near.l"][1]
                for (fx_, fy_, fw_, fh_, ph) in info["flickers"]:
                    # brief subtle pulse every ~9s
                    cyc = (t + ph * 17.0) % 9.3
                    if 0.0 <= cyc < 0.14 and int(t * 24) % 2 == 0:
                        sx = self.lx("near.b", fx_, off, fw_)
                        if sx < W:
                            q.append((sx, fy_, fw_, fh_, lu + fx_, lv + (fy_ - info["row0"]),
                                      lu + fx_ + fw_, lv + (fy_ - info["row0"]) + fh_,
                                      0.22 * k, 0.22 * k, 0.22 * k, 0.0))

            # Slow red aviation beacons on tall towers
            for (bx, by, ph) in info["beacons"]:
                if (blink if name != "near" else ((t * 0.75 + ph) % 1.0) < 0.42):
                    x = self.lx(name + ".b", bx, off, 3)
                    if -3 < x < W:
                        spr("glow3", x - 3, by - 3, (1.0, 0.22, 0.18), 0.0)

            # Atmospheric horizon haze separating skyline depths
            if name != "near":
                kh = hk * (1.0 if name == "far" else 0.48)
                u, v, sw, sh = R["haze"]
                q.append((0, HORIZ + 8 - 64, W, 64, u + 1, v, u + 2, v + sh,
                          hz[0] * kh, hz[1] * kh, hz[2] * kh, 0.0))

        # --- 3. Rail Viaduct & Smooth Trains (Shinkansen / Yamanote)
        off = cam * FACTOR["via"]
        layer("via.b", off, M["via"]["row0"], m["via"])
        layer("via.l", off, M["via"]["row0"], white, 0.0)
        self.train(t, m)

        # --- 4. Elevated Tokyo Street District (BEHIND the expressway barrier!)
        self.district(t, m, cam)

        # --- 5. Shuto / Wangan Expressway + Wet Shimmer Reflections
        off = cam
        rrow = M["road"]["row0"]
        # Occasional Wangan green highway overhead gantry
        gx = (1900 - x0 - off) % 3600
        if gx + M["gantry"]["w"] > 3600:
            gx -= 3600
        if gx < W:
            gtint = (0.78, 0.78, 0.92) if m["lamp"] > 0.8 else (1.0, 0.9, 0.9)
            spr("gantry.b", gx, WALL - M["gantry"]["h"] + 1, gtint)
            spr("gantry.l", gx, WALL - M["gantry"]["h"] + 1, white, 0.0, 0.65 + 0.35 * m["lamp"])

        layer("road.b", off, rrow, m["road"])
        k_lamp = m["lamp"]
        layer("road.l", off, rrow, (k_lamp, k_lamp, k_lamp), 0.0)

        # Wet asphalt neon reflections (pre-sliced shimmer strips + gentle horizontal wave animation)
        wet = m["wet"]
        ref_k = 0.64 * wet * neon
        ref_h = R["wetref"][3]
        ref_off = cam * FACTOR["near"]
        band_h = 4
        for y0 in range(0, ref_h, band_h):
            bh = min(band_h, ref_h - y0)
            wobble = math.sin(t * 2.1 + y0 * 0.35) * (0.8 + y0 * 0.015)
            layer("wetref", ref_off + wobble, ASPH + 2 + y0, (ref_k, ref_k, ref_k), 0.0, rows=(y0, bh), dh=bh)

        # Distant oncoming headlights gliding smoothly behind the far concrete wall
        for i in range(6):
            xw = (hc(i, 55) * self.loop - t * (82 + 20 * (i % 3))) % self.loop - 240 - x0
            if -70 < xw < W:
                spr("trail", xw + 4, WALL - 3, (1.0, 0.92, 0.74), 0.0, 0.42, flip=True, w=38, h=2)
                spr("glow3", xw - 2, WALL - 5, (1.0, 0.95, 0.84), 0.0, 0.85)

        # --- 6. Iconic JDM Traffic (100% unobstructed, far lane to near lane)
        for (model, lane, phase) in sorted(TRAFFIC, key=lambda c: c[1]):
            self.car(model, lane, phase, t, m)

        # --- 7. Minimal Low Foreground Rooftop (strictly BELOW the expressway deck)
        self.foreground(t, m, cam)

        # --- 8. Very Fine, Light Pixel Rain + Subtle Wet-Road Splash Glints
        self.rain(t, m)

        # --- 9. Subtle Bottom OLED Black Fade (tiled seamlessly, NO side checkerboard!)
        layer("vigB", 0.0, H0 - R["vigB"][3], white, 1.0)
        return np.array(q, dtype=np.float32).reshape(-1, 12)

    def district(self, t, m, cam):
        """Konbini, ramen yatai, vending machines and softly swaying lanterns behind the barrier."""
        M = self.M["dist"]
        off = cam * FACTOR["dist"]
        amb, sl = m["dist"], m["dist_lit"]
        white = (1.0, 1.0, 1.0)
        self.layer("dist.b", off, M["row0"], amb)
        self.layer("dist.l", off, M["row0"], (sl, sl, sl), 0.0)
        for i, (px, py) in enumerate(M["lanterns"]):
            x = self.lx("dist.b", px, off, 12)
            if x < self.w:
                sway = int(round(math.sin(t * 1.15 + i * 1.7) * 0.7))
                self.spr("lantern.b", x + sway, py, (min(1.0, amb[0] * 1.35), min(1.0, amb[1] * 1.35), min(1.0, amb[2] * 1.35)))
                self.spr("lantern.l", x + sway, py, white, 0.0, (0.55 + 0.45 * sl) * (0.88 + 0.12 * math.sin(t * 2.0 + i)))

    def train(self, t, m):
        """Smooth Shinkansen and Yamanote trains gliding along the viaduct."""
        slot = int(t // TRAIN_SLOT)
        tau = t - slot * TRAIN_SLOT
        shin = (slot % 2 == 0)
        d = 1 if (slot // 2) % 2 == 0 else -1
        if shin:
            cars, speed = ["shin.nose"] + ["shin.mid"] * 6 + ["shin.nose"], 260.0
        else:
            cars, speed = ["com.cab"] + ["com.mid"] * 5 + ["com.cab"], 145.0
        widths = [self.R[c + ".b"][2] for c in cars]
        length = sum(widths)
        if tau * speed > self.world_w + length + 160:
            return
        amb = m["obj"]
        amb = (amb[0] * 0.90, amb[1] * 0.90, amb[2] * 0.96)
        hh = self.R[cars[0] + ".b"][3]
        y = RAIL - hh
        if d > 0:
            head = -60 + tau * speed - self.x0
            x = head
            for i, c in enumerate(cars):
                x -= widths[i]
                fl = (i == len(cars) - 1)
                self.spr(c + ".b", x, y, amb, flip=fl)
                self.spr(c + ".l", x, y, (1.0, 1.0, 1.0), 0.0, flip=fl)
            self.spr("glow7", head - 10, y + 4, (1.0, 0.95, 0.82), 0.0, 0.65)
        else:
            head = self.world_w + 60 - tau * speed - self.x0
            x = head
            for i, c in enumerate(cars):
                fl = (i != len(cars) - 1)
                self.spr(c + ".b", x, y, amb, flip=fl)
                self.spr(c + ".l", x, y, (1.0, 1.0, 1.0), 0.0, flip=fl)
                x += widths[i]
            self.spr("glow7", head - 6, y + 4, (1.0, 0.95, 0.82), 0.0, 0.65)

    def car(self, model, lane, phase, t, m):
        """Crisp Hi-Bit JDM car with clean reflection, underglow, rotating wheels & focused lamps."""
        info = self.M["cars"][model]
        spr = self.spr
        v = LANE_SPEED[lane]
        x = (phase * self.loop + t * v) % self.loop - 160 - self.x0
        base = LANES[lane]
        cw, ch, ox, L, wd = info["w"], info["h"], info["ox"], info["L"], info["wd"]
        if x > self.w + 90 or x + cw < -90:
            return
        wet = m["wet"]
        amb = m["obj"]
        # Subtle suspension micro-bob
        bob = 1 if hc(int(t * 6.0), lane, int(phase * 100)) < 0.035 else 0
        y = base - ch + 1
        glow = (info["glow"][0] / 255.0, info["glow"][1] / 255.0, info["glow"][2] / 255.0)

        # Neon underglow pool on wet tarmac
        spr("pool", x + ox - 5, base - 1, glow, 0.0, 0.34 + 0.28 * wet, w=L + 10, h=7)
        # Subtle wet road body reflection (soft, grounded)
        ref_k = 0.11 + 0.14 * wet
        spr("car.%s.b" % model, x, base + 1, amb, 1.0, ref_k, h=ch // 2 - 4, vflip=True)

        # Rotating deep-dish JDM wheels
        f = int((CAM + v) * t / (math.pi * wd) * 14.0) % 4
        for wx in info["wheels"]:
            spr("wheel.%s.%d" % (model, f), x + ox + wx - wd // 2, base - wd + 1, amb)

        # Car body & emissive lamps
        spr("car.%s.b" % model, x, y - bob, amb)
        spr("car.%s.l" % model, x, y - bob, (1.0, 1.0, 1.0), 0.0)

        tx, ty = info["tail"]
        hx, hy = info["head"]
        # Clean tapered red taillight trail + subtle bloom (zero floating blocks!)
        spr("trail", x + tx - 52, y + ty - 1, (1.0, 0.16, 0.18), 0.0, 0.52, w=52, h=3)
        spr("glow3", x + tx - 3, y + ty - 3, (1.0, 0.16, 0.16), 0.0, 0.72)
        # Warm crisp headlight cone + wet asphalt pool ahead
        spr("beam", x + hx + 2, y + hy - 4, (1.0, 0.93, 0.70), 0.0, 0.72, w=68, h=13)
        spr("glow3", x + hx - 2, y + hy - 3, (1.0, 0.94, 0.74), 0.0, 0.78)
        spr("pool", x + hx + 6, base - 1, (1.0, 0.93, 0.72), 0.0, 0.14 + 0.20 * wet, w=54, h=6)

    def foreground(self, t, m, cam):
        """Quiet foreground rooftop parapet strictly below the highway deck."""
        M = self.M["fg"]
        off = cam * FACTOR["fg"]
        amb, sl = m["fg"], m["fg_lit"]
        white = (1.0, 1.0, 1.0)
        self.layer("fg.b", off, M["row0"], amb)
        self.layer("fg.l", off, M["row0"], (sl, sl, sl), 0.0)
        pamb = (min(1.0, amb[0] * 1.45), min(1.0, amb[1] * 1.45), min(1.0, amb[2] * 1.38))

        gx, gy = M["girl"]
        x = self.lx("fg.b", gx, off, 40)
        if x < self.w:
            y = gy - 25
            fr = (0, 1, 2, 1)[int(t * 2.8) % 4]
            self.spr("scarf%d" % fr, x - 9, y + 12, pamb)
            self.spr("hair%d" % (0, 1, 2, 1)[int(t * 2.2) % 4], x - 1, y + 9, pamb)
            self.spr("girl", x, y - (1 if (t % 4.6) < 0.22 else 0), pamb)
            k = 0.65 + 0.35 * math.sin(t * 2.6)
            self.spr("led", x + 1, y + 4, white, 0.0, k)
            self.spr("led", x + 16, y + 4, white, 0.0, k)

        cx, cy = M["cat"]
        x = self.lx("fg.b", cx, off, 20)
        if x < self.w:
            self.spr("tail%d" % (0, 1, 2, 1)[int(t * 1.8) % 4], x + 6, cy - 5, pamb)
            self.spr("cat", x, cy - 12, pamb)

    def rain(self, t, m):
        """Very fine, light diagonal pixel-art rain + subtle wet-road splash glints."""
        rk = m["rain_k"]
        rc = m["rain_col"]
        W, x0 = self.w, self.x0
        span = H0 + 24

        # Subtle tiled cell width so rain density scales evenly across single or multi-monitor widths
        cell = 640
        c0 = (x0 // cell) - 1
        c1 = ((x0 + W) // cell) + 1

        # Far drizzle: ultra-fine, delicate neon mist streaks
        for ci in range(c0, c1 + 1):
            bx = ci * cell - x0
            for i in range(44):
                rx = hc(ci, i, 201) * cell
                ry0 = hc(ci, i, 202) * span
                spd = 195.0 + hc(ci, i, 203) * 55.0
                y = (ry0 + t * spd) % span - 12
                x = bx + (rx - (y + 12) * 0.24) % cell
                if -6 < x < W + 6 and self.top <= y < DECK_BOT:
                    alpha = (0.16 + 0.12 * hc(ci, i, 204)) * rk
                    if y < 95:
                        alpha *= max(0.32, (y - self.top) / max(1.0, 95.0 - self.top))
                    self.spr("rain.far", round(x), round(y), rc, 0.0, alpha)

        # Near drizzle: sparse, crisp fine streaks catching city lights
        for ci in range(c0, c1 + 1):
            bx = ci * cell - x0
            for i in range(24):
                rx = hc(ci, i, 211) * cell
                ry0 = hc(ci, i, 212) * span
                spd = 280.0 + hc(ci, i, 213) * 70.0
                y = (ry0 + t * spd) % span - 16
                x = bx + (rx - (y + 16) * 0.25) % cell
                if -6 < x < W + 6 and self.top <= y < DECK_BOT + 10:
                    alpha = (0.24 + 0.16 * hc(ci, i, 214)) * rk
                    if y < 95:
                        alpha *= max(0.38, (y - self.top) / max(1.0, 95.0 - self.top))
                    self.spr("rain.near", round(x), round(y), rc, 0.0, alpha)

        # Tiny wet-asphalt splash glints on the expressway surface
        slot = int(t * 5.0)
        frac = t * 5.0 - slot
        env = math.sin(frac * math.pi)
        for ci in range(c0, c1 + 1):
            bx = ci * cell - x0
            for i in range(10):
                sx = bx + hc(slot, ci, i, 221) * cell
                sy = ASPH + 4 + hc(slot, ci, i, 222) * (EDGE - ASPH - 7)
                if 0 <= sx < W - 5:
                    self.spr("splash", round(sx), round(sy), rc, 0.0, 0.30 * rk * env)


# ----------------------------------------------------------------------------
# Quads -> GPU vertices + numpy software rasteriser
def vertices(q, px):
    """(n, 12) quads -> (n * 6, 8) float32: x, y, u, v, r, g, b, a. Snapped to integer device px."""
    n = len(q)
    if n == 0:
        return np.zeros((0, 8), dtype=np.float32)
    x0 = np.round(q[:, 0] * px) / px
    y0 = np.round(q[:, 1] * px) / px
    x1 = np.round((q[:, 0] + q[:, 2]) * px) / px
    y1 = np.round((q[:, 1] + q[:, 3]) * px) / px
    v = np.empty((n, 6, 8), dtype=np.float32)
    for i, (xa, ya, ua, va) in enumerate((
        (x0, y0, 4, 5), (x1, y0, 6, 5), (x0, y1, 4, 7),
        (x1, y0, 6, 5), (x1, y1, 6, 7), (x0, y1, 4, 7),
    )):
        v[:, i, 0], v[:, i, 1], v[:, i, 2], v[:, i, 3] = xa, ya, q[:, ua], q[:, va]
        v[:, i, 4:8] = q[:, 8:12]
    return v.reshape(-1, 8)


def raster(q, atlas, W, H, s=1, top=0):
    """Software equivalent of the GPU pass: uint8 (H*s, W*s, 3), crisp nearest-neighbour."""
    out = np.zeros((H * s, W * s, 3), dtype=np.float32)
    A = atlas
    ah, aw = A.shape[:2]
    for (x, y, w, h, u0, v0, u1, v1, r, g, b, a) in q.tolist():
        X0, X1 = int(round(x * s)), int(round((x + w) * s))
        Y0, Y1 = int(round((y - top) * s)), int(round((y + h - top) * s))
        cx0, cx1, cy0, cy1 = max(X0, 0), min(X1, W * s), max(Y0, 0), min(Y1, H * s)
        if cx1 <= cx0 or cy1 <= cy0 or X1 <= X0 or Y1 <= Y0:
            continue
        us = np.floor(u0 + (np.arange(cx0, cx1) + 0.5 - X0) / float(X1 - X0) * (u1 - u0)).astype(np.int64)
        vs = np.floor(v0 + (np.arange(cy0, cy1) + 0.5 - Y0) / float(Y1 - Y0) * (v1 - v0)).astype(np.int64)
        us = np.clip(us, 0, aw - 1)
        vs = np.clip(vs, 0, ah - 1)
        tex = A[vs[:, None], us[None, :]].astype(np.float32)
        dst = out[cy0:cy1, cx0:cx1]
        if a:
            dst *= 1.0 - tex[..., 3:4] * (a / 255.0)
        dst += tex[..., :3] * np.array((r, g, b), dtype=np.float32)
    return out.clip(0, 255).astype(np.uint8)


if __name__ == "__main__":
    import argparse
    import time
    from PIL import Image

    ap = argparse.ArgumentParser(description="Render Tokto JDM 4K pixel-art frames to PNG (no display needed)")
    ap.add_argument("--out", default="frame.png")
    ap.add_argument("--t", type=float, default=30.0)
    ap.add_argument("--scene", default="midnight")
    ap.add_argument("--4k", dest="uhd", action="store_true", help="render a crisp 3840x2160 (4K UHD) single-screen frame")
    ap.add_argument("--monitors", default="DP-1,0,3840,2160,340",
                    help="name,x,width,height (device px),height in mm; ...")
    ap.add_argument("--scale", type=int, default=6, help="output device px per art px (6 -> 3840x2160 for 640x360)")
    ap.add_argument("--crop", default=None, help="x,y,w,h in art px")
    ap.add_argument("--sprites", action="store_true", help="sheet of the 7 JDM cars")
    ap.add_argument("--bench", action="store_true")
    a = ap.parse_args()

    assets = load_atlas()
    if a.sprites:
        cw, chh, k = 122, 48, max(a.scale, 8)
        sc = Scene(0, cw, chh, cw, "midnight", assets)
        ims = []
        for name in art.CAR_ORDER:
            sc.q = []
            sc.spr("white", 0, H0 - chh, (0.06, 0.04, 0.13), w=cw, h=chh)
            sc.spr("white", 0, H0 - 5, (0.03, 0.02, 0.07), w=cw, h=5)
            info = sc.M["cars"][name]
            for wx in info["wheels"]:
                sc.spr("wheel.%s.0" % name, 6 + info["ox"] + wx - info["wd"] // 2, H0 - 5 - info["wd"])
            sc.spr("car.%s.b" % name, 6, H0 - 5 - info["h"])
            sc.spr("car.%s.l" % name, 6, H0 - 5 - info["h"], (1.0, 1.0, 1.0), 0.0)
            ims.append(raster(np.array(sc.q, dtype=np.float32), assets[0], cw, chh, k, H0 - chh))
        if len(ims) % 2:
            ims.append(np.zeros_like(ims[0]))
        sheet = np.concatenate([np.concatenate(ims[i:i + 2], axis=1) for i in range(0, len(ims), 2)], axis=0)
        Image.fromarray(sheet, "RGB").save(a.out)
        raise SystemExit

    if a.uhd:
        sc = Scene(0, 640, 360, 640, a.scene, assets)
        img = raster(sc.quads(a.t), assets[0], 640, 360, 6, sc.top)
        Image.fromarray(img, "RGB").save(a.out)
        raise SystemExit

    mons = [
        dict(zip(("name", "x", "width", "height", "physicalHeight"),
                 [mm.split(",")[0]] + [int(v) for v in mm.split(",")[1:]]))
        for mm in a.monitors.split(";")
    ]
    lay, world = layout(mons)
    hmax = max(v["h"] for v in lay.values())
    pano = Image.new("RGB", (world * a.scale, hmax * a.scale), (0, 0, 0))
    for name, v in lay.items():
        sc = Scene(v["x"], v["w"], v["h"], world, a.scene, assets)
        if a.bench:
            t0 = time.perf_counter()
            for i in range(600):
                vertices(sc.quads(a.t + i / 60.0), v["px"])
            dt = (time.perf_counter() - t0) / 600.0
            print("%s: %.3f ms/frame to build %d quads (%dx%d, px %d)" % (
                name, dt * 1000, len(sc.quads(a.t)), sc.w, sc.h, v["px"]))
        img = raster(sc.quads(a.t), assets[0], sc.w, sc.h, a.scale, sc.top)
        pano.paste(Image.fromarray(img, "RGB"), (v["x"] * a.scale, (hmax - v["h"]) * a.scale))
    if a.crop:
        cx, cy, cw, ch = [int(v) * a.scale for v in a.crop.split(",")]
        pano = pano.crop((cx, cy, cx + cw, cy + ch))
    pano.save(a.out)
