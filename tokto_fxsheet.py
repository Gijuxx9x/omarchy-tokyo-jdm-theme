#!/usr/bin/python3
"""Contact sheets of the Tokto screensaver's block effects, through the real GPU path, no window.

  /usr/bin/python3 tokto_fxsheet.py --fx crumble --out crumble.png            # 10 instants of one effect
  /usr/bin/python3 tokto_fxsheet.py --fx pour --scene sunset --n 12 --cols 3
  /usr/bin/python3 tokto_fxsheet.py --idle --t 100 --out idle.png             # one plain panorama
  /usr/bin/python3 tokto_fxsheet.py --bench                                   # ms per frame of every effect
  /usr/bin/python3 tokto_fxsheet.py --cycle 0,60,2 --cols 3 --out cycle.png   # the real timeline, one picture every 2 s
  /usr/bin/python3 tokto_fxsheet.py --frames DIR --cycle 20,30 --fps 30       # numbered PNGs for ffmpeg

Every monitor of the layout is rendered by its own Renderer, as the per-monitor processes do,
and the pictures are put side by side: what crosses a seam here crosses it on the desk.
"""
import argparse
import sys
import time

import numpy as np
from PIL import Image
from PySide6.QtCore import QSize
from PySide6.QtGui import QGuiApplication, QOpenGLContext, QOffscreenSurface, QSurfaceFormat, QImage
from PySide6.QtOpenGL import QOpenGLFramebufferObject

import tokto_scene as ts
import tokto_saver as sv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fx", default="crumble")
    ap.add_argument("--out", default="fx.png")
    ap.add_argument("--scene", default="midnight")
    ap.add_argument("--t", type=float, default=100.0)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--p", default=None, help="explicit progress values, comma separated")
    ap.add_argument("--idle", action="store_true")
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--check", action="store_true", help="every effect is empty at its hidden end")
    ap.add_argument("--scale", type=int, default=1, help="output px per art px")
    ap.add_argument("--cycle", default=None, help="from,to[,step] in seconds since the launch: the real timeline, nothing forced")
    ap.add_argument("--frames", default=None, metavar="DIR", help="with --cycle: write every frame as a PNG there")
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--born", type=float, default=0.0, help="launch time for --cycle (its second seeds the effects)")
    ap.add_argument("--monitors", default="DP-1,0,2560,1440,340;DP-2,2048,1920,1080,300;HDMI-A-1,3584,1920,1080,290")
    a = ap.parse_args()
    app = QGuiApplication(sys.argv[:1])
    ctx, surf = QOpenGLContext(), QOffscreenSurface()
    surf.create()
    if not ctx.create() or not ctx.makeCurrent(surf):
        print("no GL context")
        return 1
    f = ctx.functions()
    mons = [dict(zip(("name", "x", "width", "height", "physicalHeight"), [m.split(",")[0]] + [int(v) for v in m.split(",")[1:]]))
            for m in a.monitors.split(";")]
    lay, world = ts.layout(mons)
    assets = ts.load_atlas()
    if a.cycle and not a.born:
        a.born = 1763480000.0
    scenes = dict((n, ts.Scene(v["x"], v["w"], v["h"], world, None if a.cycle else a.scene, assets, a.born))
                  for n, v in lay.items())
    rend = {}
    for n, v in lay.items():
        r = sv.Renderer(scenes[n], v["px"], [s for k, s in scenes.items() if k != n])
        rend[n] = (r, QOpenGLFramebufferObject(QSize(v["pw"], v["ph"])))
    hmax = max(v["h"] for v in lay.values())

    def force(ph):
        for s in scenes.values():
            s.force = ph

    def pano(t):
        im = Image.new("RGB", (world, hmax), (0, 0, 0))
        for n, v in lay.items():
            r, fbo = rend[n]
            fbo.bind()
            r.draw(f, t, v["pw"], v["ph"], fbo.handle())
            q = fbo.toImage().convertToFormat(QImage.Format_RGB888)
            arr = np.frombuffer(q.constBits(), dtype=np.uint8).reshape(q.height(), q.bytesPerLine())[:, :q.width() * 3]
            arr = arr.reshape(q.height(), q.width(), 3)[v["px"] // 2::v["px"], v["px"] // 2::v["px"]]
            im.paste(Image.fromarray(np.ascontiguousarray(arr), "RGB"), (v["x"], hmax - arr.shape[0]))
        return im

    if a.check:
        # an appearing effect must show nothing at p = 0, a vanishing one nothing at p = 1
        bad = 0
        for r, _ in rend.values():
            r.loose = False
        for name in ts.IN_FX + ts.OUT_FX:
            pp = 0.0 if name in ts.IN_FX else 1.0
            force(dict(mode="fx", fx=name, p=pp, tt=pp * 3.0, seg=0, key=1))
            mx = int(np.asarray(pano(a.t)).max())
            bad += mx > 0
            print("%-13s p=%.0f  brightest pixel %d %s" % (name, pp, mx, "" if mx == 0 else "<-- NOT EMPTY"))
        print("check: %d effect(s) wrong" % bad)
        return 1 if bad else 0
    if a.cycle:
        import os
        from PIL import ImageDraw
        c = [float(x) for x in a.cycle.split(",")]
        s0 = scenes[next(iter(scenes))]
        if a.frames:
            os.makedirs(a.frames, exist_ok=True)
            n = int(round((c[1] - c[0]) * a.fps))
            for i in range(n):
                im = pano(a.born + c[0] + i / a.fps)
                if a.scale > 1:
                    im = im.resize((im.width * a.scale, im.height * a.scale), Image.NEAREST)
                im.save(os.path.join(a.frames, "f%05d.png" % i))
            return 0
        if a.bench:                                    # the real timeline, every frame, per monitor
            for n, v in lay.items():
                r, fbo = rend[n]
                fbo.bind()
                r.draw(f, a.born + c[0], v["pw"], v["ph"], fbo.handle())
                f.glFinish()
                k, worst, tot = int((c[1] - c[0]) * 60), 0.0, 0.0
                for i in range(k):
                    c0 = time.perf_counter()
                    r.draw(f, a.born + c[0] + i / 60.0, v["pw"], v["ph"], fbo.handle())
                    d = time.perf_counter() - c0
                    if i % 60 == 59:
                        f.glFinish()                   # not counted: the real window waits for vsync here
                        tot += time.perf_counter() - c0 - d
                    tot, worst = tot + d, max(worst, d)
                print("%s: %.2f ms per frame on average, worst %.2f ms, over %d frames (%.0f%% of one core at 60 fps)" % (
                    n, tot / k * 1000, worst * 1000, k, tot / k * 6000))
            return 0
        step = c[2] if len(c) > 2 else 2.0
        ims, tau = [], c[0]
        while tau < c[1] - 1e-6:
            im = pano(a.born + tau)
            ph = s0.phase(a.born + tau)
            ev = len(s0.events(a.born + tau, ph))
            lab = "%5.1f s  %s%s" % (tau, ph["mode"] + (" " + ph["fx"] if ph["mode"] == "fx" else ""), "  pieces: %d" % ev if ph["mode"] == "idle" else "")
            ImageDraw.Draw(im).text((4, 2), lab, fill=(150, 150, 150))
            ims.append(im)
            tau += step
        rows = (len(ims) + a.cols - 1) // a.cols
        gap = 6
        sheet = Image.new("RGB", (a.cols * world + (a.cols - 1) * gap, rows * hmax + (rows - 1) * gap), (40, 40, 40))
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % a.cols) * (world + gap), (i // a.cols) * (hmax + gap)))
        if a.scale > 1:
            sheet = sheet.resize((sheet.width * a.scale, sheet.height * a.scale), Image.NEAREST)
        sheet.save(a.out)
        return 0
    if a.bench:
        for name in tuple(n for n in ts.ALL_FX if n != "glitch") + ("idle",):
            res = []
            for n, v in lay.items():
                r, fbo = rend[n]
                fbo.bind()
                r.draw(f, a.t, v["pw"], v["ph"], fbo.handle())
                f.glFinish()
                c0 = time.perf_counter()
                for i in range(240):
                    force(dict(mode="idle", seg=0) if name == "idle" else
                          dict(mode="fx", fx=name, p=(i % 240) / 240.0, tt=i / 60.0, seg=0, key=1))
                    r.draw(f, a.t + i / 60.0, v["pw"], v["ph"], fbo.handle())
                f.glFinish()
                res.append("%s %.2f ms" % (n, (time.perf_counter() - c0) / 240 * 1000))
            print("%-13s %s" % (name, "   ".join(res)))
        return 0
    if a.idle:
        force(dict(mode="idle", seg=0))
        im = pano(a.t)
        im.resize((im.width * a.scale, im.height * a.scale), Image.NEAREST).save(a.out)
        return 0
    ps = [float(x) for x in a.p.split(",")] if a.p else [(i + 0.5) / a.n for i in range(a.n)]
    dur = ts.FX_IN if a.fx in ts.IN_FX else ts.FX_OUT
    ims = []
    for pp in ps:
        force(dict(mode="fx", fx=a.fx, p=pp, tt=pp * dur, seg=0, key=1))
        ims.append(pano(a.t + pp * dur))
    rows = (len(ims) + a.cols - 1) // a.cols
    gap = 6
    sheet = Image.new("RGB", (a.cols * world + (a.cols - 1) * gap, rows * hmax + (rows - 1) * gap), (40, 40, 40))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % a.cols) * (world + gap), (i // a.cols) * (hmax + gap)))
    if a.scale > 1:
        sheet = sheet.resize((sheet.width * a.scale, sheet.height * a.scale), Image.NEAREST)
    sheet.save(a.out)
    return 0


if __name__ == "__main__":
    QSurfaceFormat.setDefaultFormat(QSurfaceFormat())
    sys.exit(main())
