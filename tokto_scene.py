#!/usr/bin/python3
"""Tokto JDM pixel-art screensaver: scene engine.

One continuous night-drive world (Tokyo / Osaka expressway) that spans every monitor.
The world is a pure function of the wall clock and a fixed seed, so one process per
monitor draws its own slice and they stay in sync without talking to each other.

How a frame is made: the artwork (tokto_art.py) is drawn once into a texture atlas.
Each frame is only a short list of textured quads (position, atlas rectangle, tint),
built in Python in well under a millisecond. The GPU scrolls and composites them
(tokto_saver.py); raster() below does the same thing in numpy for PNG renders
without a display. Normal and additive sprites share one blend mode (premultiplied
alpha: an additive sprite simply has alpha 0).

Units: art pixels. Every monitor shows the bottom rows of a 240-row canvas with a
whole number of device pixels per art pixel; positions are real-time floats snapped
to device pixels, so motion stays smooth at 60 fps.
OLED look: the top of the sky, the outer edges and the bottom are pure black.
"""
import functools
import hashlib
import math
import os
import pickle
import random
import numpy as np

import tokto_art as art
from tokto_art import H0, HORIZ, WALL, ASPH, LANES, EDGE, GROUND, RAIL, SEED, h32, WR

ROWS = 216          # art rows the smallest monitor shows
hc = functools.lru_cache(maxsize=16384)(h32)     # h32 with a memory: most hashes are asked again every frame
FPS = 60            # target frame rate, the same on every monitor
CAM = 32.0          # road scroll, art px per second
SCENES = ("sunset", "dusk", "midnight", "deep")     # golden hour, violet dusk, midnight, deep night

# Timeline, in seconds since the launch ("born", shared by every monitor's process):
# black until FX_T0, the scene builds itself out of blocks, then every 15 to 25 seconds it
# falls apart (FX_OUT), stays black for FX_HOLD and is rebuilt in the next mood (FX_IN).
# Between two of these, a piece of the scene falls apart and is rebuilt every EV_SLOT seconds.
FX_T0, FX_IN, FX_OUT, FX_HOLD = 2.0, 3.6, 3.2, 0.3
SEG, JIT = 20.0, 5.0
EV_SLOT = 1.0
ALL_FX = ("pour", "swarm", "scatter", "beams", "decrypt", "expand",
          "crumble", "blackhole", "smoke", "vhs", "slice", "burn", "errorcorrect", "synthgrid",
          "rings", "middleout", "matrix", "spray", "waves", "bubbles", "fireworks", "thunder", "glitch")
FX_ID = dict((n, i + 1) for i, n in enumerate(ALL_FX))             # ids used by the block shader
IN_FX = ("pour", "swarm", "scatter", "beams", "decrypt", "expand", "rings", "middleout", "matrix", "spray")
OUT_FX = ("crumble", "blackhole", "smoke", "vhs", "slice", "burn", "errorcorrect", "synthgrid",
          "waves", "bubbles", "fireworks", "thunder")
# effects that also work on one piece of the scene
LOC_IN = ("pour", "scatter", "decrypt", "expand", "swarm", "beams", "rings", "matrix", "middleout", "spray")
LOC_OUT = ("crumble", "smoke", "burn", "blackhole", "errorcorrect", "slice", "vhs", "fireworks", "bubbles", "waves")
THUNDER = (0.10, 0.34, 0.58, 0.82)                                  # the flashes of the thunder effect (progress)
PALETTE = [(0.0, 0.94, 1.0), (0.54, 0.36, 1.0), (0.72, 0.61, 1.0), (1.0, 0.64, 0.42), (1.0, 0.37, 0.36),
           (1.0, 0.83, 0.43), (1.0, 0.945, 0.9)]                    # cyan violet lavender peach coral yellow cream


def _c(c, k=1.0):
    return (c[0] / 255.0 * k, c[1] / 255.0 * k, c[2] / 255.0 * k)


def _t(c):
    """Tint that turns the near-white layer bodies (face value 200) into this colour."""
    return (c[0] / 200.0, c[1] / 200.0, c[2] / 200.0)


MOODS = {
    "sunset": dict(
        sky=(1.0, 0.0, 0.0, 0.0), star=0.30, sun=1.0, moon=0.0, meteor=0.8,
        cl_l=_c((238, 112, 100)), cl_s=_c((94, 40, 104)), cl_r=_c((255, 214, 150)),
        fuji_b=_c((104, 48, 112)), fuji_s=_c((255, 178, 150)),
        far=_t((106, 58, 140)), mid=_t((58, 28, 100)), near=_t((30, 15, 58)),
        lm=(0.80, 0.52, 0.56), lm_lit=0.30, lit=0.5, neon=0.8,
        haze=_c((255, 120, 90)), hazek=0.30, via=(0.42, 0.28, 0.44),
        road=(1.3, 1.0, 1.05), lamp=0.55, wet=0.40, obj=(1.0, 0.88, 0.86),
        street=(0.72, 0.54, 0.62), st_lit=0.75),
    "midnight": dict(
        sky=(0.0, 0.0, 1.0, 0.0), star=1.0, sun=0.0, moon=1.0, meteor=1.0,
        cl_l=_c((62, 52, 126)), cl_s=_c((20, 14, 52)), cl_r=_c((196, 176, 255)),
        fuji_b=_c((30, 22, 70)), fuji_s=_c((176, 170, 236)),
        far=_t((40, 26, 86)), mid=_t((24, 14, 56)), near=_t((13, 7, 32)),
        lm=(0.36, 0.33, 0.56), lm_lit=1.0, lit=1.0, neon=1.0,
        haze=_c((90, 58, 200)), hazek=0.18, via=(0.26, 0.22, 0.42),
        road=(1.0, 1.0, 1.0), lamp=1.0, wet=0.55, obj=(0.82, 0.80, 0.96),
        street=(0.62, 0.58, 0.82), st_lit=1.0),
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


# two more moods so the cycle does not repeat too soon: violet dusk and deep blue night
MOODS["dusk"] = _variant(
    "sunset", "midnight", 0.55, sky=(0.0, 1.0, 0.0, 0.0), sun=0.0, moon=0.7, star=0.6,
    cl_l=_c((150, 96, 176)), cl_s=_c((52, 26, 92)), cl_r=_c((255, 196, 170)),
    fuji_s=_c((214, 170, 220)), haze=_c((170, 90, 200)), hazek=0.24)
MOODS["deep"] = _variant(
    "midnight", "midnight", 0.0, sky=(0.0, 0.0, 0.0, 1.0),
    cl_l=_c((34, 44, 96)), cl_s=_c((10, 12, 38)), cl_r=_c((120, 170, 230)),
    fuji_b=_c((16, 20, 52)), fuji_s=_c((130, 160, 220)),
    far=_t((24, 22, 64)), mid=_t((15, 12, 42)), near=_t((8, 6, 24)),
    lm=(0.28, 0.30, 0.50), haze=_c((40, 90, 190)), hazek=0.14)


# ----------------------------------------------------------------------------
# Atlas
CACHE_DIR = os.path.expanduser("~/.cache/tokto-screensaver")
ATLAS_W = 4096


def _pack(sprites):
    """Shelf packing, 1 px gutter. -> (atlas uint8 HxWx4, rects name -> (u, v, w, h))."""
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
    """Build the atlas once and keep it in ~/.cache (shared by the per-monitor processes)."""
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
    """hyprctl monitors -j  ->  ({name: dict(x, w, h, px)}, world_w), sizes in art pixels.

    px = device pixels per art pixel on that monitor, always a whole number (crisp pixels).
    It is chosen so one art pixel has about the same PHYSICAL size on every monitor (from the
    millimetres the monitors report), the smallest monitor showing ROWS rows. Without physical
    sizes every monitor simply shows about ROWS rows. Monitors are chained left to right in
    desktop order, each continuing the world where the previous one ends.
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
    target = min(mm for _, _, _, mm in mons) / ROWS if physical and mons else 0.0
    out, x = {}, 0
    for name, pw, ph, mm in mons:
        px = max(1, int(round(target / (mm / ph)))) if physical else max(1, int(round(ph / float(ROWS))))
        while math.ceil(ph / px) > H0:
            px += 1
        w, h = int(math.ceil(pw / px)), int(math.ceil(ph / px))
        out[name] = dict(x=x, w=w, h=h, px=px, pw=pw, ph=ph)
        x += w
    return out, x


# (model, lane, phase 0..1); lane speeds are relative to the camera, art px per second
TRAFFIC = [("f40", 0, 0.06), ("964", 0, 0.52), ("murci", 1, 0.24), ("650s", 1, 0.70),
           ("r35", 2, 0.12), ("aventador", 2, 0.44), ("488", 2, 0.83)]
LANE_SPEED = (-6.0, 4.0, 11.0)
FACTOR = dict(far=0.06, mid=0.16, near=0.40, via=0.62, road=1.0, street=1.45)
TRAIN_SLOT = 40.0


class Scene:
    def __init__(self, x0=0, w=384, h=216, world_w=None, fixed_scene=None, assets=None, born=0.0):
        """All sizes in art pixels (see layout()). The scene is anchored to the bottom."""
        self.born = float(born)
        self.bseed = int(self.born) % 99991          # seed of this launch: same on every monitor
        self.m0 = int(hc(self.bseed, 5) * len(SCENES)) if born else 0
        self.force = None                            # test hook: a phase() result to use as is
        self._blk = {}
        self._evc = {}
        self.x0 = int(x0)
        self.w = int(w)
        self.h = max(8, min(H0, int(h)))
        self.top = H0 - self.h
        self.world_w = int(world_w or w)
        self.fixed_scene = fixed_scene if fixed_scene in MOODS else None
        self.atlas, self.R, self.M = assets or load_atlas()
        Wd = self.world_w
        self.loop = Wd + 300                         # traffic loop length
        self.sun_x = int(Wd * 0.21)
        self.moon_x = int(Wd * 0.215)
        self.fuji_x = int(Wd * 0.52)
        self.cloud_loop = Wd + 420
        self.cloud_pos = [(0.03, 118), (0.22, 96), (0.40, 126), (0.60, 90), (0.76, 116), (0.91, 100)]
        self.twinkle = [(x - self.x0, y, ph) for (x, y, ph) in self.M["twinkle"] if 4 <= x - self.x0 < self.w - 4]
        self.q = []

    # -- clock -> where we are in the build / fall apart / rebuild cycle
    def _bound(self, k):
        return FX_T0 + k * SEG + (hc(k, self.bseed, 61) - 0.5) * JIT

    def phase(self, t):
        """-> dict(mode = black | idle | fx, seg = how many moods went by; for fx: fx (name),
        p (0..1), tt (seconds into the effect), key (seed of this transition))."""
        if self.force:
            return self.force
        tau = t - self.born
        if tau < FX_T0:
            return dict(mode="black", seg=0)
        k = int(round((tau - FX_T0) / SEG))
        seg, start = 0, FX_T0
        if k >= 1:
            b = self._bound(k)
            if tau < b:
                if tau >= b - FX_OUT:
                    name = OUT_FX[int(hc(k, self.bseed, 62) * len(OUT_FX))]
                    return dict(mode="fx", fx=name, p=(tau - (b - FX_OUT)) / FX_OUT, tt=tau - (b - FX_OUT), seg=k - 1, key=k * 2)
                return dict(mode="idle", seg=k - 1)
            if tau < b + FX_HOLD:
                return dict(mode="black", seg=k)
            seg, start = k, b + FX_HOLD
        if tau < start + FX_IN:
            name = IN_FX[int(hc(seg, self.bseed, 63) * len(IN_FX))]
            return dict(mode="fx", fx=name, p=(tau - start) / FX_IN, tt=tau - start, seg=seg, key=seg * 2 + 1)
        return dict(mode="idle", seg=seg)

    def idle_window(self, seg):
        """Seconds since the launch between which the scene of mood number `seg` stands whole."""
        a = FX_T0 + FX_IN if seg == 0 else self._bound(seg) + FX_HOLD + FX_IN
        return a, self._bound(seg + 1) - FX_OUT

    def mood_of(self, seg):
        if self.fixed_scene:
            return MOODS[self.fixed_scene]
        return MOODS[SCENES[(self.m0 + seg) % len(SCENES)]]

    def mood(self, t):
        """The mood changes while the screen is black, between a fall and a rebuild."""
        return self.mood_of(self.phase(t)["seg"])

    # -- pieces of the scene that fall apart and are rebuilt while the rest stands
    def canon(self, name, pos, t, ow):
        """World x (the same in every monitor's process) of layer coordinate `pos` at wall clock t."""
        pw = self.R[name + ".b"][2]
        x = (pos - t * CAM * FACTOR[name]) % pw
        if x + ow > pw:
            x -= pw
        return x

    def _event(self, j, seg):
        """Slot j of the launch clock -> None, or (start, duration, target, out fx, in fx, seed, is a sign)."""
        key = (j, seg)
        if key in self._evc:
            return self._evc[key]
        if len(self._evc) > 200:
            self._evc.clear()
        b, Wd, M = self.bseed, self.world_w, self.M
        w0, w1 = self.idle_window(seg)
        st = j * EV_SLOT + hc(j, b, 101) * 0.9
        ev = None
        if st >= w0 + 0.1:
            tb = self.born + st
            m = self.mood_of(seg)
            r = hc(j, b, 103)
            spec, sign = None, False
            if r < 0.22:                                   # a neon sign: it glitches, then is decoded again
                fl = M["near"]["flickers"]
                for i in range(6):
                    if not fl:
                        break
                    fx_, fy, fw, fh, _ = fl[int(hc(j, b, 110 + i) * len(fl))]
                    if 30 < self.canon("near", fx_, tb, fw) < Wd - fw - 30:
                        spec, sign = ("layer", "near", fx_ - 3, fy - 3, fw + 6, fh + 6, 0), True
                        break
            elif r < 0.36:                                 # Tokyo Tower, Osaka castle, torii
                lms = (("tower", "mid", art.TOWER_X), ("castle", "mid", art.CASTLE_X), ("torii", "near", art.TORII_X))
                for i in range(3):
                    n, lay, pos = lms[(int(hc(j, b, 104) * 3) + i) % 3]
                    ow, oh = M[n]["w"], M[n]["h"]
                    if -ow * 0.3 < self.canon(lay, pos, tb, ow) < Wd - ow * 0.7:
                        spec = ("layer", lay, pos - 4, HORIZ + 5 - oh - 4, ow + 8, oh + 6, 0)
                        break
            elif r < 0.44:                                 # the top of Mount Fuji
                spec = ("fixed", self.fuji_x - 115, 42, 230, 78, 0)
            elif r < 0.52:                                 # sun or moon
                if m["sun"] > 0.5:
                    spec = ("fixed", self.sun_x - 50, HORIZ - 80, 100, 84, 1)
                elif m["moon"] > 0.3:
                    spec = ("fixed", self.moon_x - 36, 62 - 36, 72, 72, 1)
            elif r < 0.64:                                 # a cloud
                spec = ("cloud", int(hc(j, b, 105) * len(self.cloud_pos)))
            elif r < 0.70:                                 # a stretch of the rail viaduct
                vh = min(44, self.R["via.b"][3])
                pos = (30 + hc(j, b, 106) * (Wd - 220) + tb * CAM * FACTOR["via"]) % self.R["via.b"][2]
                spec = ("layer", "via", pos, M["via"]["row0"], 160, vh, 0)
            elif r < 0.76:                                 # the girl on the roof
                gx, gy = M["street"]["girl"]
                if 260 < self.canon("street", gx, tb, 40) < Wd - 60:
                    spec = ("layer", "street", gx - 14, gy - 34, 70, 40, 0)
            elif r < 0.82:                                 # a stretch of the expressway
                pos = (40 + hc(j, b, 107) * (Wd - 220) + tb * CAM) % self.R["road.b"][2]
                spec = ("layer", "road", pos, WALL - 4, 130, EDGE - WALL + 6, 0)
            if spec is None:                               # a piece of skyline
                lay = ("far", "mid", "near", "near")[int(hc(j, b, 108) * 4)]
                w = 60 + hc(j, b, 109) * 110
                h = 44 + hc(j, b, 115) * 56
                pos = (30 + hc(j, b, 116) * (Wd - 60 - w) + tb * CAM * FACTOR[lay]) % self.R[lay + ".b"][2]
                spec = ("layer", lay, pos, HORIZ + 5 - h, w, h, 0)
            dur = (1.5 + hc(j, b, 102) * 1.2) if sign else (3.2 + hc(j, b, 102) * 1.8)
            dur = min(dur, w1 - 0.05 - st)
            if dur >= (1.0 if sign else 2.0):
                ev = (st, dur, spec, LOC_OUT[int(hc(j, b, 117) * len(LOC_OUT))], LOC_IN[int(hc(j, b, 118) * len(LOC_IN))],
                      hc(j, b, 119), sign)
        self._evc[key] = ev
        return ev

    def events(self, t, ph=None):
        """-> up to 6 pieces in motion right now: (centre x, y, half w, half h in world art px,
        effect id, progress, seconds into it, shape (0 box, 1 ellipse) + seed)."""
        ph = ph or self.phase(t)
        if self.force or ph["mode"] != "idle":
            return []
        tau = t - self.born
        out = []
        j1 = int(tau // EV_SLOT)
        for j in range(j1 - 6, j1 + 1):
            ev = self._event(j, ph["seg"]) if j >= 0 else None
            if ev is None:
                continue
            st, dur, spec, fo, fi, seed, sign = ev
            e = (tau - st) / dur
            if not 0.0 <= e < 1.0:
                continue
            if spec[0] == "layer":
                _, lay, pos, y, w, h, shape = spec
                x = self.canon(lay, pos, t, w)
            elif spec[0] == "cloud":
                i = spec[1]
                fx_, by = self.cloud_pos[i]
                w, h = self.M["clouds"][i]
                x = (fx_ * self.cloud_loop - t * (1.2 + 0.25 * (i % 3))) % self.cloud_loop - 210
                y, shape = by - h, 1
                x, y, w, h = x - 6, y - 6, w + 12, h + 12
            else:
                _, x, y, w, h, shape = spec
            if sign:
                if e < 0.14:
                    name, p, tt = "glitch", e / 0.14, e * dur
                else:
                    name, p, tt = "decrypt", (e - 0.14) / 0.86, (e - 0.14) * dur
            elif e < 0.5:
                name, p, tt = fo, min(1.0, e / 0.42), e * dur
            else:
                name, p, tt = fi, (e - 0.5) / 0.5, (e - 0.5) * dur
            out.append((x + w * 0.5, y + h * 0.5, w * 0.5, h * 0.5, float(FX_ID[name]), p, tt, shape + seed * 0.999))
            if len(out) == 6:
                break
        return out

    def ambient(self, t):
        """Lines of light that sweep the whole world: -> (scanner x, its direction, window wave x,
        its direction, laser row); -9999 when one is resting. World art px."""
        tau, Wd, b = t - self.born, self.world_w, self.bseed
        sx = wx = ly = -9999.0
        s = int(tau // 6.0)
        sd = 1.0 if hc(s, b, 122) < 0.5 else -1.0
        u = (tau - s * 6.0 - hc(s, b, 121) * 2.0) / 3.4
        if 0.0 <= u < 1.0:
            sx = -30.0 + u * (Wd + 60.0) if sd > 0 else Wd + 30.0 - u * (Wd + 60.0)
        s = int(tau // 4.5)
        wd = 1.0 if hc(s, b, 123) < 0.5 else -1.0
        u = (tau - s * 4.5) / 3.8
        if 0.0 <= u < 1.0:
            wx = -40.0 + u * (Wd + 80.0) if wd > 0 else Wd + 40.0 - u * (Wd + 80.0)
        s = int(tau // 9.0)
        u = (tau - s * 9.0 - hc(s, b, 124) * 5.0) / 2.6
        if 0.0 <= u < 1.0:
            ly = 16.0 + u * 205.0
        return sx, sd, wx, wd, ly

    # -- sprites that assemble out of 4x4 blocks (traffic and trains at the ends of the world)
    def edge_appear(self, xs, lo=40.0, span=130.0):
        """0 at an outer end of the world, 1 once `span` art px inside. xs: screen x of the object's centre."""
        wx = xs + self.x0
        if self.world_w < 800:                       # a single monitor: keep the zone near the edges
            lo, span = lo * 0.6, span * 0.6
        return max(0.0, min(1.0, (min(wx, self.world_w - wx) - lo) / span))

    def _blocks(self, name):
        c = self._blk.get(name)
        if c is None:
            u, v, sw, sh = self.R[name]
            key = sum(ord(ch) for ch in name)
            c = []
            for by in range(0, sh, 4):
                for bx in range(0, sw, 4):
                    bw, bh = min(4, sw - bx), min(4, sh - by)
                    if self.atlas[v + by:v + by + bh, u + bx:u + bx + bw].any():
                        c.append((bx, by, bw, bh, hc(bx, by, key, 1), hc(bx, by, key, 2), hc(bx, by, key, 3)))
            self._blk[name] = c
        return c

    def spr_mat(self, name, x, y, col, a, k, flip, ap, glow=None):
        """Sprite as blocks flying into place. ap 0..1 = how much of it is there (1: whole)."""
        u, v, sw, sh = self.R[name]
        if x >= self.w + 24 or x + sw <= -24:
            return
        q = self.q
        r, g, b, al = col[0] * k, col[1] * k, col[2] * k, a * k
        wu, wv = self.R["white"][0] + 1, self.R["white"][1] + 1
        for (bx, by, bw, bh, h1, h2, h3) in self._blocks(name):
            s = (ap - h1 * 0.7) / 0.3
            if s <= 0.0:
                continue
            px = x + (sw - bx - bw if flip else bx)
            py = y + by
            if s < 1.0:
                e = 1.0 - s
                px += round((h2 - 0.5) * 44.0 * e)
                py -= round((5.0 + h3 * 34.0) * e * e)
            u0, u1 = (u + bx + bw, u + bx) if flip else (u + bx, u + bx + bw)
            q.append((px, py, bw, bh, u0, v + by, u1, v + by + bh, r, g, b, al))
            if s < 1.0 and glow:
                kk = 0.7 * (1.0 - s)
                q.append((px, py, bw, bh, wu, wv, wu + 1, wv + 1, glow[0] * kk, glow[1] * kk, glow[2] * kk, 0.0))

    # -- quad helpers. A quad: x, y, w, h (art px, canvas rows), u0, v0, u1, v1 (atlas texels), r, g, b, a
    def spr(self, name, x, y, col=(1.0, 1.0, 1.0), a=1.0, k=1.0, flip=False, w=None, h=None, vflip=False):
        """Sprite at (x, y). a = 0 draws it additively. k scales the brightness/opacity."""
        u, v, sw, sh = self.R[name]
        w = sw if w is None else w
        h = sh if h is None else h
        if x >= self.w or x + w <= 0:
            return
        u0, u1 = (u + sw, u) if flip else (u, u + sw)
        v0, v1 = (v + sh, v) if vflip else (v, v + sh)
        self.q.append((x, y, w, h, u0, v0, u1, v1, col[0] * k, col[1] * k, col[2] * k, a * k))

    def layer(self, name, off, y, col, a=1.0, rows=None, dh=None, vflip=False):
        """Periodic layer scrolled by `off` art px (float). rows = (first, count) inside the sprite."""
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

    # -- one frame
    def quads(self, t):
        """t: wall clock seconds -> float32 array (n, 12) of quads, back to front."""
        self.q = q = []
        pz = self.phase(t)
        m = self.mood_of(pz["seg"])
        W, x0, R, M = self.w, self.x0, self.R, self.M
        spr, layer = self.spr, self.layer
        cam = t * CAM
        white = (1.0, 1.0, 1.0)

        # --- sky: black on top, a band of colour at the horizon
        for name, k in zip(SCENES, m["sky"]):
            if k > 0.003:
                u, v, sw, sh = R["sky." + name]
                q.append((0, 0, W, sh, u + x0 % 4, v, u + x0 % 4 + W, v + sh, k, k, k, 0.0))
        sk = m["star"]
        u, v, sw, sh = R["stars"]
        q.append((0, 0, W, sh, u + x0 % sw, v, u + x0 % sw + W, v + sh, sk, sk, sk, 0.0))
        for (sx, sy, ph) in self.twinkle:
            tw = 0.5 + 0.5 * math.sin(t * (1.5 + 2.5 * ph) + ph * 40.0)
            if tw > 0.55:
                spr("sparkle", sx - 3, sy - 3, white, 0.0, sk * (tw - 0.55) * 2.0)
        if m["sun"] > 0.003:
            spr("sun", self.sun_x - 46 - x0, HORIZ - 76, white, 1.0, m["sun"])
        if m["moon"] > 0.003:
            spr("moon.halo", self.moon_x - 61 - x0, 62 - 61, white, 0.0, m["moon"])
            spr("moon", self.moon_x - 31 - x0, 62 - 31, white, 1.0, min(1.0, m["moon"] * 1.5))
        # shooting stars: a cream head and a long trail of blocks, every couple of seconds
        wu, wv = R["white"][0] + 1, R["white"][1] + 1
        slot = int(t // 2.2)
        for s in (slot, slot - 1):
            if hc(s, 7) < m["meteor"]:
                tau = t - s * 2.2 - hc(s, 8) * 1.5
                if 0.0 <= tau < 0.7:
                    d = 1 if hc(s, 9) < 0.5 else -1
                    mx = 120 + hc(s, 10) * (self.world_w - 240) + d * 260 * (tau - 0.35) - x0
                    my = 26 + hc(s, 11) * 22 + 110 * tau
                    k = min(1.0, tau * 10.0, (0.7 - tau) * 6.0)
                    for j in range(28):                    # the head first
                        tj = tau - j * 0.008
                        if tj < 0.0:
                            break
                        bx = round(mx - d * 260 * (tau - tj))
                        by = round(my - 110 * (tau - tj)) + (0 if j < 2 else int(hc(s, j, int(t * 20)) * 5) - 2)
                        sz = 2 if j < 9 else 1
                        c = PALETTE[6] if j < 2 else PALETTE[0] if j % 2 else PALETTE[2]
                        kk = k * max(0.08, 1.0 - j / 28.0) ** 1.3
                        q.append((bx, by, sz, sz, wu, wv, wu + 1, wv + 1, c[0] * kk, c[1] * kk, c[2] * kk, 0.0))
                    if int(t * 24) % 2:
                        spr("sparkle", mx - 3, my - 3, white, 0.0, k)
        # anime clouds: light tone, shade tone, bright rim; they drift slowly
        cl, cs, cr = m["cl_l"], m["cl_s"], m["cl_r"]
        for i, (fx, by) in enumerate(self.cloud_pos):
            cw, ch = M["clouds"][i]
            cx = (fx * self.cloud_loop - t * (1.2 + 0.25 * (i % 3))) % self.cloud_loop - 210 - x0
            if cx < W and cx + cw > 0:
                spr("cloud%d.s" % i, cx, by - ch, cs)
                spr("cloud%d.l" % i, cx, by - ch, cl)
                spr("cloud%d.r" % i, cx, by - ch, cr)
        # dry lightning, only while the thunder effect takes the scene apart
        flash = 0.0
        if pz["mode"] == "fx" and pz.get("fx") == "thunder":
            for i, f0 in enumerate(THUNDER):
                f = (pz["p"] - f0) / 0.05
                if 0.0 <= f < 1.0:
                    flash = (1.0, 0.25, 0.8, 0.3)[min(3, int(f * 4))]
                    u, v, sw, sh = R["haze"]              # lights the horizon band only: the top stays black
                    q.append((0, 30, W, HORIZ - 24, u + 1, v, u + 2, v + sh, 0.34 * flash, 0.32 * flash, 0.56 * flash, 0.0))
                    for b in range(3):
                        bx = 60 + hc(pz.get("key", 0), i, b, 92) * (self.world_w - 160)
                        spr("bolt%d" % ((i + b) % 2), bx - x0, 44, (0.8, 0.8, 1.0), 0.0, flash)
        # Mount Fuji
        fx = self.fuji_x - 310 - x0
        spr("fuji.b", fx, 46, m["fuji_b"])
        spr("fuji.s", fx, 46, m["fuji_s"])
        if flash:
            spr("fuji.s", fx, 46, (0.3, 0.3, 0.45), 0.0, flash)

        # --- skyline: far, mid (tower, castle), near (torii)
        lit, neon, lm, lml = m["lit"], m["neon"], m["lm"], m["lm_lit"]
        hz, hk = m["haze"], m["hazek"]
        blink = (t * 0.8) % 1.0 < 0.5
        for name in ("far", "mid", "near"):
            off = cam * FACTOR[name]
            info = M[name]
            layer(name + ".b", off, info["row0"], m[name])
            k = lit * (0.8, 0.9, 1.0)[("far", "mid", "near").index(name)] if name != "near" else neon
            layer(name + ".l", off, info["row0"], (k, k, k), 0.0)
            if name == "mid":
                for lmk, pos in (("tower", art.TOWER_X), ("castle", art.CASTLE_X)):
                    ow, oh = M[lmk]["w"], M[lmk]["h"]
                    x = self.lx("mid.b", pos, off, ow)
                    if x < W:
                        spr(lmk + ".b", x, HORIZ + 5 - oh, lm)
                        spr(lmk + ".l", x, HORIZ + 5 - oh, white, 0.0, lml)
                        if lmk == "tower" and blink:
                            spr("glow3", x + ow // 2 - 3, HORIZ + 5 - oh - 3, (1.0, 0.2, 0.15), 0.0)
            if name == "near":
                ow, oh = M["torii"]["w"], M["torii"]["h"]
                x = self.lx("near.b", art.TORII_X, off, ow)
                if x < W:
                    spr("torii.b", x, HORIZ + 5 - oh, (lm[0] * 1.15, lm[1] * 1.15, lm[2] * 1.15))
                    spr("torii.l", x, HORIZ + 5 - oh, white, 0.0, 0.25 + 0.75 * lml)
            # windows and neons twinkle: small blocks of the light layer flare up for an instant
            lu, lv, lw, lh = R[name + ".l"]
            tick = int(t * 9.0)
            li = ("far", "mid", "near").index(name)
            for i in range(22 + 8 * li):
                tx = int(hc(tick, i, li, 1) * (lw - 4)) // 2 * 2
                ty = int(hc(tick, i, li, 2) * (lh - 4)) // 2 * 2
                x = self.lx(name + ".b", tx, off, 4)
                if x < W:
                    q.append((x, info["row0"] + ty, 4, 4, lu + tx, lv + ty, lu + tx + 4, lv + ty + 4, k, k, k, 0.0))
            # aircraft warning lights
            for (bx, by, ph) in info["beacons"]:
                if (blink if name != "near" else ((t * 0.9 + ph) % 1.0) < 0.45):
                    x = self.lx(name + ".b", bx, off, 3)
                    if -3 < x < W:
                        spr("glow3", x - 3, by - 3, (1.0, 0.22, 0.18), 0.0)
            if name != "near":
                k = hk * (1.0 if name == "far" else 0.5)
                u, v, sw, sh = R["haze"]
                q.append((0, HORIZ + 6 - 56, W, 56, u + 1, v, u + 2, v + sh, hz[0] * k, hz[1] * k, hz[2] * k, 0.0))

        # --- rail viaduct and trains
        off = cam * FACTOR["via"]
        layer("via.b", off, M["via"]["row0"], m["via"])
        layer("via.l", off, M["via"]["row0"], white, 0.0)
        self.train(t, m)

        # --- expressway
        off = cam
        rrow = M["road"]["row0"]
        gx = (2200 - x0 - off) % 3840                 # one sign gantry now and then
        if gx + 160 > 3840:
            gx -= 3840
        if gx < W:
            spr("gantry", gx, WALL - 78, (0.75, 0.75, 0.9) if m["lamp"] > 0.8 else (1.0, 0.9, 0.9))
        layer("road.b", off, rrow, m["road"])
        k = m["lamp"]
        layer("road.l", off, rrow, (k, k, k), 0.0)
        wet = m["wet"]
        # the city lights mirrored on the wet asphalt
        nrow0 = M["near"]["row0"]
        k = 0.34 * wet * neon
        layer("near.l", cam * FACTOR["near"], ASPH + 3, (k, k, k), 0.0, rows=(HORIZ - 44 - nrow0, 44), dh=40, vflip=True)
        # oncoming traffic behind the wall: only the lights
        for i in range(7):
            xw = (hc(i, 55) * self.loop - t * (70 + 18 * (i % 3))) % self.loop - 260 - x0
            if -80 < xw < W:
                spr("trail", xw + 3, WALL - 3, (1.0, 0.92, 0.7), 0.0, 0.5, flip=True, w=40)
                spr("glow3", xw - 2, WALL - 5, (1.0, 0.95, 0.8), 0.0)
        # --- cars, far lane first
        for (model, lane, phase) in sorted(TRAFFIC, key=lambda c: c[1]):
            self.car(model, lane, phase, t, m)

        # --- near street: poles, wires, konbini, crossing, lanterns, the girl and the cat
        self.street(t, m, cam)

        # --- OLED frame: dithered fades to pure black
        u, v, sw, sh = R["vigB"]
        q.append((0, H0 - sh, W, sh, u + x0 % 4, v, u + x0 % 4 + W, v + sh, 1.0, 1.0, 1.0, 1.0))
        left_outer, right_outer = x0 <= 0, x0 + W >= self.world_w
        spr("vigL" if left_outer else "vigJ", 0, 0)
        name = "vigL" if right_outer else "vigJ"
        spr(name, W - R[name][2], 0, flip=True)
        return np.array(q, dtype=np.float32).reshape(-1, 12)

    def train(self, t, m):
        slot = int(t // TRAIN_SLOT)
        tau = t - slot * TRAIN_SLOT
        shin = slot % 2 == 0
        d = 1 if (slot // 2) % 2 == 0 else -1
        if shin:
            cars, speed = ["shin.nose"] + ["shin.mid"] * 6 + ["shin.nose"], 210.0
        else:
            cars, speed = ["com.cab"] + ["com.mid"] * 5 + ["com.cab"], 120.0
        widths = [self.R[c + ".b"][2] for c in cars]
        length = sum(widths)
        if tau * speed > self.world_w + length + 80:
            return
        amb = m["obj"]
        amb = (amb[0] * 0.9, amb[1] * 0.9, amb[2] * 0.95)
        hh = self.R[cars[0] + ".b"][3]
        y = RAIL - hh
        if d > 0:
            head = -40 + tau * speed - self.x0             # right end of the train
            x = head
            for i, c in enumerate(cars):
                x -= widths[i]
                self.train_car(c, x, y, amb, i == len(cars) - 1, widths[i])   # the last car looks backwards
            self.spr("glow7", head - 9, y + 3, (1.0, 0.95, 0.8), 0.0, 0.7 * self.edge_appear(head, 30.0, 170.0))
        else:
            head = self.world_w + 40 - tau * speed - self.x0   # left end
            x = head
            for i, c in enumerate(cars):
                self.train_car(c, x, y, amb, i != len(cars) - 1, widths[i])
                x += widths[i]
            self.spr("glow7", head - 6, y + 3, (1.0, 0.95, 0.8), 0.0, 0.7 * self.edge_appear(head, 30.0, 170.0))

    def train_car(self, c, x, y, amb, fl, cw):
        """Train cars materialise out of blocks at one end of the world and dissolve at the other."""
        if x >= self.w + 24 or x + cw <= -24:
            return
        ap = self.edge_appear(x + cw * 0.5, 30.0, 170.0)
        if ap >= 1.0:
            self.spr(c + ".b", x, y, amb, flip=fl)
            self.spr(c + ".l", x, y, (1.0, 1.0, 1.0), 0.0, flip=fl)
        elif ap > 0.0:
            self.spr_mat(c + ".b", x, y, amb, 1.0, 1.0, fl, ap, PALETTE[0])
            self.spr_mat(c + ".l", x, y, (1.0, 1.0, 1.0), 0.0, 1.0, fl, ap)

    def car(self, model, lane, phase, t, m, x=None, base=None, parked=False, amb=None):
        info = self.M["cars"][model]
        spr = self.spr
        v = LANE_SPEED[lane]
        ap = 1.0
        traffic = x is None
        if traffic:
            x = (phase * self.loop + t * v) % self.loop - 150 - self.x0
            base = LANES[lane]
        cw, ch, ox, L = info["w"], info["h"], info["ox"], info["L"]
        if x > self.w + 80 or x + cw < -90:
            return
        if traffic:                                # cars assemble as they enter the world, dissolve as they leave
            ap = self.edge_appear(x + cw * 0.5)
            if ap <= 0.0:
                return
        wet = m["wet"]
        amb = amb or m["obj"]
        bob = 0 if parked else (1 if hc(int(t * 7), lane, int(phase * 100)) < 0.05 else 0)
        y = base - ch + 1
        if info.get("small"):
            return self.car_small(model, info, x, y, base, bob, lane, t, m, amb, ap)
        glow = (info["glow"][0] / 255.0, info["glow"][1] / 255.0, info["glow"][2] / 255.0)
        # neon underglow + reflection on the wet road
        spr("pool", x + ox - 4, base - 1, glow, 0.0, 0.42 + 0.3 * wet, w=L + 8, h=8)
        if not parked:
            k = 0.16 + 0.2 * wet
            spr("car.%s.b" % model, x, base + 1, amb, 1.0, k, h=ch // 2, vflip=True)
        f = 0 if parked else int((CAM + v) * t / (2 * math.pi * WR) * 20.0) % 4
        for wx in info["wheels"]:
            spr("wheel.%s.%d" % (model, f), x + ox + wx - WR - 1, base - 2 * WR - 1, amb)
        spr("car.%s.b" % model, x, y - bob, amb)
        if parked:
            return
        spr("car.%s.l" % model, x, y - bob, (1.0, 1.0, 1.0), 0.0)
        tx, ty = info["tail"]
        hx, hy = info["head"]
        spr("trail", x + tx - 70, y + ty - 1, (1.0, 0.16, 0.16), 0.0, 0.55)
        spr("glow7", x + tx - 6, y + ty - 7, (1.0, 0.14, 0.14), 0.0, 0.55)
        spr("beam", x + hx + 2, y + hy - 3, (1.0, 0.93, 0.68), 0.0, 0.8)
        spr("glow7", x + hx - 6, y + hy - 7, (1.0, 0.93, 0.68), 0.0, 0.6)
        spr("pool", x + hx + 4, base, (1.0, 0.93, 0.68), 0.0, 0.16 + 0.2 * wet, w=58, h=8)

    def car_small(self, model, info, x, y, base, bob, lane, t, m, amb, ap=1.0):
        """The Liberty Walk traffic: same recipe as the big car, lights and reflections sized down."""
        spr = self.spr
        cw, ch, ox, L, wd = info["w"], info["h"], info["ox"], info["L"], info["wd"]
        wet = m["wet"]
        glow = (info["glow"][0] / 255.0, info["glow"][1] / 255.0, info["glow"][2] / 255.0)
        if ap < 1.0:                                          # still made of loose blocks
            kq = int(ap * 4.0) / 4.0
            spr("pool", x + ox - 3, base, glow, 0.0, (0.42 + 0.3 * wet) * kq, w=L + 6, h=5)
            if ap > 0.7:
                for wx in info["wheels"]:
                    spr("wheel.%s.%d" % (model, 0), x + ox + wx - wd // 2, base - wd + 1, amb)
            self.spr_mat("car.%s.b" % model, x, y, amb, 1.0, 1.0, False, ap, glow)
            self.spr_mat("car.%s.l" % model, x, y, (1.0, 1.0, 1.0), 0.0, 1.0, False, ap)
            tx, ty = info["tail"]
            hx, hy = info["head"]
            spr("glow3", x + tx - 4, y + ty - 3, (1.0, 0.14, 0.14), 0.0, 0.7 * kq)
            spr("glow3", x + hx - 2, y + hy - 3, (1.0, 0.93, 0.68), 0.0, 0.8 * kq)
            return
        spr("pool", x + ox - 3, base, glow, 0.0, 0.42 + 0.3 * wet, w=L + 6, h=5)
        spr("car.%s.b" % model, x, base + 1, amb, 1.0, 0.16 + 0.2 * wet, h=ch // 2, vflip=True)
        f = int((CAM + LANE_SPEED[lane]) * t / (math.pi * wd) * 16.0) % 4
        for wx in info["wheels"]:
            spr("wheel.%s.%d" % (model, f), x + ox + wx - wd // 2, base - wd + 1, amb)
        spr("car.%s.b" % model, x, y - bob, amb)
        spr("car.%s.l" % model, x, y - bob, (1.0, 1.0, 1.0), 0.0)
        tx, ty = info["tail"]
        hx, hy = info["head"]
        spr("trail", x + tx - 38, y + ty, (1.0, 0.16, 0.16), 0.0, 0.5, w=38, h=2)
        spr("glow3", x + tx - 4, y + ty - 3, (1.0, 0.14, 0.14), 0.0, 0.7)
        spr("beam", x + hx + 2, y + hy - 2, (1.0, 0.93, 0.68), 0.0, 0.8, w=34, h=8)
        spr("glow3", x + hx - 2, y + hy - 3, (1.0, 0.93, 0.68), 0.0, 0.8)
        spr("pool", x + hx + 3, base, (1.0, 0.93, 0.68), 0.0, 0.16 + 0.2 * wet, w=32, h=5)
        # a stream of glowing blocks behind the car, and sparks at the rear wheel
        q = self.q
        wu, wv = self.R["white"][0] + 1, self.R["white"][1] + 1
        ck = sum(ord(ch) for ch in model)
        for j in range(9):
            a = t * 1.4 + j / 9.0 + ck * 0.37
            life = a % 1.0
            hh = hc(int(a), j, ck)
            bx = round(x + tx - 2 - life * (34 + 30 * hh))
            by = round(y + ty - 1 + (hh - 0.5) * 7 - life * life * 7)
            sz = 2 if life < 0.5 else 1
            kk = (1.0 - life) * 0.95
            q.append((bx, by, sz, sz, wu, wv, wu + 1, wv + 1, glow[0] * kk, glow[1] * kk, glow[2] * kk, 0.0))
        tk = int(t * 12.0)
        f = t * 12.0 - tk
        for j in range(4):
            if hc(tk, j, ck, 3) < 0.55:
                bx = round(x + ox + info["wheels"][0] - 2 - f * (5 + 16 * hc(tk, j, ck, 4)))
                by = round(base - 1 - f * (1 + 7 * hc(tk, j, ck, 5)))
                c = PALETTE[5] if j % 2 else PALETTE[6]
                kk = 1.0 - f * 0.7
                q.append((bx, by, 1, 1, wu, wv, wu + 1, wv + 1, c[0] * kk, c[1] * kk, c[2] * kk, 0.0))

    def street(self, t, m, cam):
        spr = self.spr
        M = self.M["street"]
        off = cam * FACTOR["street"]
        amb, sl = m["street"], m["st_lit"]
        white = (1.0, 1.0, 1.0)
        W = self.w
        self.layer("street.b", off, M["row0"], amb)
        self.layer("street.l", off, M["row0"], (sl, sl, sl), 0.0)

        def at(pos, ow):
            return self.lx("street.b", pos, off, ow)
        # level crossing: the two lamps blink in turn
        which = int(t * 2.2) % 2
        lx_, ly_ = M["cross_lamps"][which]
        x = at(lx_, 8)
        if x < W:
            spr("xlamp", x - 1, ly_ - 1, white, 0.0)
            spr("glow7", x - 5, ly_ - 5, (1.0, 0.2, 0.15), 0.0, 0.5)
        # lanterns: gentle sway, warm breathing light
        for i, (px, py) in enumerate(M["lanterns"]):
            x = at(px, 12)
            if x < W:
                sway = int(round(math.sin(t * 1.1 + i * 1.7) * 0.8))
                spr("lantern.b", x + sway, py, (amb[0] * 1.5, amb[1] * 1.5, amb[2] * 1.5))
                spr("lantern.l", x + sway, py, white, 0.0, (0.55 + 0.45 * sl) * (0.86 + 0.14 * math.sin(t * 2.3 + i)))
        # rooftop: red light on the antenna, the girl with headphones, the cat
        ax, ay = M["antenna"]
        x = at(ax, 4)
        if x < W and (t * 0.7) % 1.0 < 0.5:
            spr("glow3", x - 3, ay - 3, (1.0, 0.22, 0.18), 0.0)
        pamb = (min(1.0, amb[0] * 1.5), min(1.0, amb[1] * 1.5), min(1.0, amb[2] * 1.4))
        gx, gy = M["girl"]
        x = at(gx, 40)
        if x < W:
            y = gy - 26
            fr = (0, 1, 2, 1)[int(t * 3.2) % 4]
            spr("scarf%d" % fr, x - 9, y + 12, pamb)
            spr("hair%d" % (0, 1, 2, 1)[int(t * 2.6) % 4], x - 1, y + 9, pamb)
            spr("girl", x, y - (1 if (t % 4.2) < 0.25 else 0), pamb)
            k = 0.6 + 0.4 * math.sin(t * 3.0)
            spr("led", x + 1, y + 4, white, 0.0, k)
            spr("led", x + 16, y + 4, white, 0.0, k)
        cx, cy = M["cat"]
        x = at(cx, 20)
        if x < W:
            spr("tail%d" % (0, 1, 2, 1)[int(t * 2.0) % 4], x + 6, cy - 5, pamb)
            spr("cat", x, cy - 12, pamb)
        # parked car + the girl leaning on it, by the konbini
        x = at(art.PARK_X, 140)
        if x < W:
            self.car("ae86", 1, 0.0, t, m, x=x, base=GROUND - 1, parked=True, amb=pamb)
            gx2 = x + 50
            spr("hairs%d" % (0, 1, 2, 1)[int(t * 2.4) % 4], gx2 - 1, GROUND - 40 + 8, pamb)
            spr("girl2", gx2, GROUND - 40, pamb)
            spr("led", gx2 + 4, GROUND - 40 + 3, white, 0.0, 0.6 + 0.4 * math.sin(t * 3.0 + 1.0))
        # crows on the wires; now and then one flies off and comes back
        for i, (px, py) in enumerate(M["crows"]):
            x = at(px, 60)
            if x >= W + 80:
                continue
            cyc = (t + hc(i, 31) * 47.0) % (34.0 + 9.0 * i)
            away = 9.0
            if cyc < away:
                u = cyc / away                                   # leaves, loops out, lands again
                if u < 0.45:
                    s = u / 0.45
                    fxp, fyp = x - 70 * s, py - 7 - 46 * math.sin(s * math.pi * 0.5)
                elif u < 0.55:
                    continue
                else:
                    s = (1 - u) / 0.45
                    fxp, fyp = x + 60 * s, py - 7 - 50 * math.sin(s * math.pi * 0.5)
                spr("crowfly%d" % (int(t * 7) % 2), fxp, fyp, white, flip=u >= 0.55)
            else:
                spr("crow", x, py - 7 + (1 if (cyc % 5.0) < 0.2 else 0), white, flip=(i % 2 == 1))


# ----------------------------------------------------------------------------
# Quads -> triangles for the GPU, and a numpy rasteriser for PNG renders
def vertices(q, px):
    """(n, 12) quads -> (n * 6, 8) float32: x, y, u, v, r, g, b, a. Positions snap to device px."""
    n = len(q)
    x0 = np.round(q[:, 0] * px) / px
    y0 = np.round(q[:, 1] * px) / px
    x1 = np.round((q[:, 0] + q[:, 2]) * px) / px
    y1 = np.round((q[:, 1] + q[:, 3]) * px) / px
    v = np.empty((n, 6, 8), dtype=np.float32)
    for i, (xa, ya, ua, va) in enumerate(((x0, y0, 4, 5), (x1, y0, 6, 5), (x0, y1, 4, 7), (x1, y0, 6, 5), (x1, y1, 6, 7), (x0, y1, 4, 7))):
        v[:, i, 0], v[:, i, 1], v[:, i, 2], v[:, i, 3] = xa, ya, q[:, ua], q[:, va]
        v[:, i, 4:8] = q[:, 8:12]
    return v.reshape(-1, 8)


def raster(q, atlas, W, H, s=1, top=0):
    """Software version of the GPU pass: uint8 (H*s, W*s, 3)."""
    out = np.zeros((H * s, W * s, 3), dtype=np.float32)
    A = atlas
    for (x, y, w, h, u0, v0, u1, v1, r, g, b, a) in q.tolist():
        X0, X1 = int(round(x * s)), int(round((x + w) * s))
        Y0, Y1 = int(round((y - top) * s)), int(round((y + h - top) * s))
        cx0, cx1, cy0, cy1 = max(X0, 0), min(X1, W * s), max(Y0, 0), min(Y1, H * s)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        us = np.floor(u0 + (np.arange(cx0, cx1) + 0.5 - X0) / (X1 - X0) * (u1 - u0)).astype(np.int64)
        vs = np.floor(v0 + (np.arange(cy0, cy1) + 0.5 - Y0) / (Y1 - Y0) * (v1 - v0)).astype(np.int64)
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
    ap = argparse.ArgumentParser(description="Render Tokto JDM screensaver frames to PNG (no display needed)")
    ap.add_argument("--out", default="frame.png")
    ap.add_argument("--t", type=float, default=30.0)
    ap.add_argument("--scene", default=None)
    ap.add_argument("--monitors", default="DP-1,0,2560,1440,340;DP-2,2048,1920,1080,300;HDMI-A-1,3584,1920,1080,290",
                    help="name,x,width,height (device px),height in mm; ...")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--crop", default=None, help="x,y,w,h in art px of the panorama")
    ap.add_argument("--sprites", action="store_true", help="sheet of the cars and characters")
    ap.add_argument("--bench", action="store_true")
    a = ap.parse_args()
    assets = load_atlas()
    if a.sprites:
        cw, chh, k = 86, 36, max(a.scale, 10)       # the 7 Liberty Walk cars, 2 columns, no lights
        sc = Scene(0, cw, chh, cw, "midnight", assets)
        ims = []
        for name in art.LB_ORDER:
            sc.q = []
            sc.spr("white", 0, H0 - chh, (0.07, 0.04, 0.14), w=cw, h=chh)
            sc.spr("white", 0, H0 - 4, (0.03, 0.02, 0.07), w=cw, h=4)
            info = sc.M["cars"][name]
            for wx in info["wheels"]:
                sc.spr("wheel.%s.0" % name, 4 + info["ox"] + wx - info["wd"] // 2, H0 - 4 - info["wd"])
            sc.spr("car.%s.b" % name, 4, H0 - 4 - info["h"])
            sc.spr("car.%s.l" % name, 4, H0 - 4 - info["h"], (1.0, 1.0, 1.0), 0.0)
            ims.append(raster(np.array(sc.q, dtype=np.float32), assets[0], cw, chh, k, H0 - chh))
        if len(ims) % 2:
            ims.append(np.zeros_like(ims[0]))
        sheet = np.concatenate([np.concatenate(ims[i:i + 2], axis=1) for i in range(0, len(ims), 2)], axis=0)
        Image.fromarray(sheet, "RGB").save(a.out)
        raise SystemExit
    mons = [dict(zip(("name", "x", "width", "height", "physicalHeight"), [mm.split(",")[0]] + [int(v) for v in mm.split(",")[1:]]))
            for mm in a.monitors.split(";")]
    lay, world = layout(mons)
    hmax = max(v["h"] for v in lay.values())
    pano = Image.new("RGB", (world * a.scale, hmax * a.scale), (0, 0, 0))
    for name, v in lay.items():
        sc = Scene(v["x"], v["w"], v["h"], world, a.scene, assets)
        if a.bench:
            t0 = time.perf_counter()
            for i in range(600):
                vertices(sc.quads(a.t + i / 60.0), v["px"])
            dt = (time.perf_counter() - t0) / 600
            print("%s: %.3f ms/frame to build %d quads (%dx%d, px %d)" % (name, dt * 1000, len(sc.quads(a.t)), sc.w, sc.h, v["px"]))
        img = raster(sc.quads(a.t), assets[0], sc.w, sc.h, a.scale, sc.top)
        pano.paste(Image.fromarray(img, "RGB"), (v["x"] * a.scale, (hmax - v["h"]) * a.scale))
    if a.crop:
        cx, cy, cw, ch = [int(v) * a.scale for v in a.crop.split(",")]
        pano = pano.crop((cx, cy, cx + cw, cy + ch))
    pano.save(a.out)
