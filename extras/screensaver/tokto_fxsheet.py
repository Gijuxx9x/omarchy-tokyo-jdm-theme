#!/usr/bin/python3
"""Preview sheets, 4K exports, and GPU benchmarks for Tokto JDM screensaver.

  /usr/bin/python3 tokto_fxsheet.py --all --out moods.png          # 4-mood contact sheet
  /usr/bin/python3 tokto_fxsheet.py --scene midnight --out 4k.png  # crisp 3840x2160 (4K) GPU render
  /usr/bin/python3 tokto_fxsheet.py --bench                        # 4K GPU ms/frame benchmark
"""
import argparse
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import QSize
from PySide6.QtGui import QGuiApplication, QOpenGLContext, QOffscreenSurface, QSurfaceFormat, QImage
from PySide6.QtOpenGL import QOpenGLFramebufferObject

import tokto_scene as ts
import tokto_saver as sv


def render_gpu(ctx, scene, px, pw, ph, t):
    f = ctx.functions()
    r = sv.Renderer(scene, px)
    fbo = QOpenGLFramebufferObject(QSize(pw, ph))
    fbo.bind()
    r.draw(f, t, pw, ph, fbo.handle())
    q = fbo.toImage().convertToFormat(QImage.Format_RGB888)
    arr = np.frombuffer(q.constBits(), dtype=np.uint8).reshape(q.height(), q.bytesPerLine())[:, :q.width() * 3]
    im = Image.fromarray(np.ascontiguousarray(arr.reshape(q.height(), q.width(), 3)), "RGB")
    fbo.release()
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default="midnight")
    ap.add_argument("--out", default="preview_4k.png")
    ap.add_argument("--t", type=float, default=30.0)
    ap.add_argument("--w", type=int, default=3840)
    ap.add_argument("--h", type=int, default=2160)
    ap.add_argument("--all", action="store_true", help="render a 2x2 contact sheet of all 4 moods")
    ap.add_argument("--bench", action="store_true", help="benchmark GPU frame time at 4K")
    a = ap.parse_args()

    app = QGuiApplication(sys.argv[:1])
    ctx, surf = QOpenGLContext(), QOffscreenSurface()
    surf.create()
    if not ctx.create() or not ctx.makeCurrent(surf):
        print("no GL context")
        return 1
    assets = ts.load_atlas()

    if a.bench:
        px = max(1, int(round(a.h / float(ts.ROWS))))
        sc = ts.Scene(0, a.w // px, a.h // px, a.w // px, a.scene, assets, 0.0)
        r = sv.Renderer(sc, px)
        fbo = QOpenGLFramebufferObject(QSize(a.w, a.h))
        fbo.bind()
        f = ctx.functions()
        r.draw(f, a.t, a.w, a.h, fbo.handle())
        f.glFinish()
        n = 300
        c0 = time.perf_counter()
        for i in range(n):
            r.draw(f, a.t + i / 60.0, a.w, a.h, fbo.handle())
        f.glFinish()
        dt = (time.perf_counter() - c0) / n
        print("4K %dx%d (px=%d): %.2f ms/frame (%.1f%% of 16.67ms budget)" % (
            a.w, a.h, px, dt * 1000, dt / (1.0 / 60.0) * 100))
        fbo.release()
        return 0

    if a.all:
        pw, ph, px = 1920, 1080, 3
        ims = []
        for name in ts.SCENES:
            sc = ts.Scene(0, pw // px, ph // px, pw // px, name, assets, 0.0)
            im = render_gpu(ctx, sc, px, pw, ph, a.t)
            ImageDraw.Draw(im).text((18, 14), name.upper(), fill=(230, 224, 255))
            ims.append(im)
        sheet = Image.new("RGB", (pw * 2, ph * 2), (0, 0, 0))
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % 2) * pw, (i // 2) * ph))
        sheet.save(a.out)
        return 0

    px = max(1, int(round(a.h / float(ts.ROWS))))
    sc = ts.Scene(0, a.w // px, a.h // px, a.w // px, a.scene, assets, 0.0)
    im = render_gpu(ctx, sc, px, a.w, a.h, a.t)
    im.save(a.out)
    return 0


if __name__ == "__main__":
    QSurfaceFormat.setDefaultFormat(QSurfaceFormat())
    sys.exit(main())
