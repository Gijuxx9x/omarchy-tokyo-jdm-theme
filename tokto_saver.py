#!/usr/bin/python3
"""Tokto JDM pixel-art screensaver: clean, ultra-light 4K OpenGL renderer (one fullscreen window per monitor).

The scene engine (tokto_scene.py) produces a short list of nearest-neighbour textured quads
at 640x360 Hi-Bit pixel resolution (6x exact integer scaling on 4K UHD 3840x2160, 4x on 1440p,
3x on 1080p). The GPU composites them in a single pass with zero extra framebuffer overhead,
zero noisy block shaders, and razor-sharp pixels at 60 fps.

Quits on any key, click, real mouse movement, or when a non-screensaver window takes focus
(matching Omarchy's stock screensaver contract: app id org.omarchy.screensaver).
"""
import argparse
import json
import math
import os
import signal
import subprocess
import sys
import time

from PySide6.QtCore import QTimer, Qt, QSize
from PySide6.QtGui import (
    QGuiApplication, QImage, QCursor, QSurfaceFormat, QOpenGLContext,
    QOffscreenSurface, QVector2D, QVector4D,
)
from PySide6.QtOpenGL import (
    QOpenGLWindow, QOpenGLTexture, QOpenGLShaderProgram, QOpenGLShader,
    QOpenGLBuffer, QOpenGLVertexArrayObject, QOpenGLFramebufferObject,
)

import tokto_scene as ts

CLASS = "org.omarchy.screensaver"
FPS = ts.FPS
LOG = os.path.expanduser("~/.cache/tokto-screensaver.log")

GL_TRIANGLES = 4
GL_FLOAT = 0x1406
GL_BLEND = 0x0BE2
GL_ONE = 1
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_COLOR_BUFFER_BIT = 0x4000
GL_FRAMEBUFFER = 0x8D40
GL_TEXTURE0 = 0x84C0
GL_SCISSOR_TEST = 0x0C11

VERT = """
#ifdef GL_ES
precision highp float;
#endif
attribute vec2 a_pos;
attribute vec2 a_uv;
attribute vec4 a_col;
uniform vec4 u_xf;
uniform vec2 u_ts;
varying vec2 v_uv;
varying vec4 v_col;
void main() {
    gl_Position = vec4(a_pos.x * u_xf.x + u_xf.z, a_pos.y * u_xf.y + u_xf.w, 0.0, 1.0);
    v_uv = a_uv * u_ts;
    v_col = a_col;
}
"""

FRAG = """
#ifdef GL_ES
precision highp float;
#endif
uniform sampler2D u_tex;
varying vec2 v_uv;
varying vec4 v_col;
void main() {
    vec4 t = texture2D(u_tex, v_uv);
    gl_FragColor = vec4(t.rgb * v_col.rgb, t.a * v_col.a);
}
"""


def log(msg):
    """Short diagnostics (fps, exit reason, errors) in ~/.cache/tokto-screensaver.log."""
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 200000:
            os.remove(LOG)
        with open(LOG, "a") as f:
            f.write("%s [%d] %s\n" % (time.strftime("%F %T"), os.getpid(), msg))
    except Exception:
        pass


def hypr(*args):
    try:
        return subprocess.run(["hyprctl", *args], capture_output=True, text=True, timeout=2).stdout
    except Exception:
        return ""


def set_cursor_invisible(on):
    v = "true" if on else "false"
    r = hypr("eval", "hl.config({ cursor = { invisible = %s } })" % v)
    if "ok" not in r:
        hypr("keyword", "cursor:invisible", v)


class Renderer:
    """Single-pass nearest-neighbour GPU quad renderer. Must be used with a current GL context."""

    def __init__(self, scene, px):
        self.scene = scene
        self.px = px
        atlas = scene.atlas
        h, w = atlas.shape[:2]
        self.ts = (1.0 / w, 1.0 / h)
        self.prog = self.program(VERT, FRAG, ("a_pos", "a_uv", "a_col"))
        self.u_xf = self.prog.uniformLocation("u_xf")
        self.u_ts = self.prog.uniformLocation("u_ts")
        self.u_tex = self.prog.uniformLocation("u_tex")
        self.vao = QOpenGLVertexArrayObject()
        self.vao.create()
        self.vbo = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        if not self.vbo.create():
            raise RuntimeError("vertex buffer creation failed")
        self.vbo.setUsagePattern(QOpenGLBuffer.StreamDraw)
        self._img = QImage(atlas.data, w, h, w * 4, QImage.Format_RGBA8888)
        self.tex = QOpenGLTexture(self._img, QOpenGLTexture.DontGenerateMipMaps)
        if not self.tex.isCreated():
            raise RuntimeError("texture creation failed")
        self.tex.setMinMagFilters(QOpenGLTexture.Nearest, QOpenGLTexture.Nearest)
        self.tex.setWrapMode(QOpenGLTexture.ClampToEdge)

    @staticmethod
    def program(vs, fs, attrs):
        p = QOpenGLShaderProgram()
        ok = p.addShaderFromSourceCode(QOpenGLShader.Vertex, vs)
        ok = p.addShaderFromSourceCode(QOpenGLShader.Fragment, fs) and ok
        for i, n in enumerate(attrs):
            p.bindAttributeLocation(n, i)
        if not (ok and p.link()):
            raise RuntimeError("shader: " + p.log())
        return p

    def draw(self, f, t, vw, vh, out=0):
        px, sc = self.px, self.scene
        v = ts.vertices(sc.quads(t), px)
        f.glBindFramebuffer(GL_FRAMEBUFFER, out)
        f.glDisable(GL_SCISSOR_TEST)
        f.glViewport(0, 0, vw, vh)
        f.glClearColor(0.0, 0.0, 0.0, 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT)
        if len(v) == 0:
            return
        if self.vao.isCreated():
            self.vao.bind()
        f.glEnable(GL_BLEND)
        f.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        p = self.prog
        p.bind()
        self.vbo.bind()
        self.vbo.allocate(v.tobytes(), v.nbytes)
        for i, (off, n) in enumerate(((0, 2), (8, 2), (16, 4))):
            p.enableAttributeArray(i)
            p.setAttributeBuffer(i, GL_FLOAT, off, n, 32)
        p.setUniformValue(self.u_xf, QVector4D(2.0 * px / vw, -2.0 * px / vh, -1.0, -1.0 + ts.H0 * px * 2.0 / vh))
        p.setUniformValue(self.u_ts, QVector2D(self.ts[0], self.ts[1]))
        p.setUniformValue1i(self.u_tex, 0)
        f.glActiveTexture(GL_TEXTURE0)
        self.tex.bind(0)
        f.glDrawArrays(GL_TRIANGLES, 0, len(v))
        self.tex.release()
        for i in range(3):
            p.disableAttributeArray(i)
        self.vbo.release()
        p.release()
        f.glDisable(GL_BLEND)
        if self.vao.isCreated():
            self.vao.release()


def make_scene(a, monitor, dev_w, dev_h):
    """-> (Scene, device px per art px, monitor refresh rate)."""
    mons = []
    try:
        mons = json.loads(hypr("monitors", "-j") or "[]")
    except Exception:
        pass
    lay, world = ts.layout(mons) if mons else ({}, 0)
    me = lay.get(monitor)
    if a.window or me is None:
        px = max(1, int(round(dev_h / float(ts.ROWS))))
        while math.ceil(dev_h / float(px)) > ts.H0:
            px += 1
        me = dict(x=a.x, w=int(math.ceil(dev_w / float(px))), h=int(math.ceil(dev_h / float(px))), px=px)
        world = max(world, me["x"] + me["w"]) if a.x else me["w"]
    hz = 0.0
    for m in mons:
        if m.get("name") == monitor:
            hz = float(m.get("refreshRate") or 0)
    scene = ts.Scene(me["x"], me["w"], me["h"], world, a.scene, born=a.born)
    return scene, me["px"], hz


class Saver(QOpenGLWindow):
    def __init__(self, a):
        super().__init__()
        self.args = a
        self.r = None
        self.started = time.monotonic()
        self.mouse0 = None
        self.quitting = False
        self.strikes = 0
        self.pending_leave = None
        self.vsync_driven = False
        self.clock = None
        self.last_paint = 0.0
        self.last_tick = -1
        self.stats = dict(n=0, t0=None, busy=0.0, worst=0.0, late=0, last=None, logged=False)
        self.setTitle("Tokto JDM screensaver")
        self.setCursor(QCursor(Qt.BlankCursor))
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.tick)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.watchdog)
        self.watch.start(50)
        self.focus_timer = QTimer(self)
        self.focus_timer.timeout.connect(self.check_focus)
        self.focus_timer.start(1000)
        self.frameSwapped.connect(self.swapped)

    def initializeGL(self):
        try:
            self.ensure_renderer()
        except Exception:
            import traceback
            log("scene setup error:\n" + traceback.format_exc())
        self.schedule()

    def ensure_renderer(self):
        if self.r is not None:
            return
        dpr = self.devicePixelRatio()
        scene, px, hz = make_scene(self.args, self.args.monitor, self.width() * dpr, self.height() * dpr)
        self.r = Renderer(scene, px)
        if hz < 20:
            hz = self.screen().refreshRate() if self.screen() else 60.0
        self.vsync_driven = (not self.args.window) and 57.0 <= hz <= 62.5
        self.nominal = 1.0 / hz if self.vsync_driven else 1.0 / FPS
        log("start %s: %dx%d art px, %d device px per art px, %.0f Hz monitor, %s-paced at %d fps" % (
            self.args.monitor or "window", scene.w, scene.h, px, hz,
            "vsync" if self.vsync_driven else "timer", round(1.0 / self.nominal)))

    def frame_time(self):
        now = time.time() + self.args.offset
        if not self.vsync_driven:
            return round(now * FPS) / FPS
        if self.clock is None or abs(now - (self.clock + self.nominal)) > 0.05:
            self.clock = now
        else:
            self.clock += self.nominal
            self.clock += (now - self.clock) * 0.02
        return self.clock

    def paintGL(self):
        try:
            self.paint()
        except Exception:
            import traceback
            log("render error:\n" + traceback.format_exc())
            self.leave("render error")

    def paint(self):
        if self.quitting or self.pending_leave or QOpenGLContext.currentContext() is None:
            return
        self.ensure_renderer()
        c0 = time.perf_counter()
        dpr = self.devicePixelRatio()
        vw, vh = int(round(self.width() * dpr)), int(round(self.height() * dpr))
        self.r.draw(self.context().functions(), self.frame_time(), vw, vh, self.defaultFramebufferObject())
        c1 = time.perf_counter()
        s = self.stats
        if s["t0"] is None:
            s["t0"] = c1
        else:
            s["n"] += 1
            s["busy"] += c1 - c0
            s["worst"] = max(s["worst"], c1 - c0)
            if c1 - s["last"] > 1.6 * self.nominal:
                s["late"] += 1
        s["last"] = c1
        self.last_paint = time.monotonic()
        if not s["logged"] and c1 - s["t0"] > 10.0:
            s["logged"] = True
            self.log_stats("after 10 s")

    def log_stats(self, when):
        s = self.stats
        if s["n"] > 5 and s["last"] > s["t0"]:
            log("fps %s (%s): %.1f frames/s over %.1f s, %.2f ms/frame (worst %.1f ms), %d late" % (
                when, self.args.monitor or "window", s["n"] / (s["last"] - s["t0"]),
                s["last"] - s["t0"], s["busy"] / s["n"] * 1000, s["worst"] * 1000, s["late"]))

    def schedule(self):
        t = time.time() + self.args.offset
        nxt = (math.floor(t * FPS + 0.25) + 1) / FPS
        self.timer.start(max(1, int(round((nxt - t) * 1000))))

    def tick(self):
        if self.quitting or self.pending_leave:
            return
        n = round((time.time() + self.args.offset) * FPS)
        if self.isExposed() and not self.vsync_driven and n != self.last_tick:
            self.last_tick = n
            self.update()
        self.schedule()

    def swapped(self):
        if self.vsync_driven and not self.quitting and not self.pending_leave and self.isExposed():
            self.update()

    def watchdog(self):
        if self.quitting:
            return
        if self.pending_leave:
            self.leave(self.pending_leave)
            return
        if not self.timer.isActive():
            self.schedule()
        if self.isExposed() and time.monotonic() - self.last_paint > 0.2:
            self.update()

    def leave(self, why="?"):
        if self.quitting:
            return
        self.quitting = True
        self.log_stats("at exit")
        log("leave: %s (%s)" % (why, self.args.monitor or "window"))
        set_cursor_invisible(False)
        if not self.args.window:
            subprocess.Popen(["pkill", "-f", "[o]rg.omarchy.screensaver"])
        QGuiApplication.quit()

    def armed(self):
        return time.monotonic() - self.started > 1.2

    def keyPressEvent(self, e):
        self.leave("key")

    def mousePressEvent(self, e):
        self.leave("click")

    def wheelEvent(self, e):
        self.leave("wheel")

    def mouseMoveEvent(self, e):
        p = e.globalPosition()
        if not self.armed() or self.mouse0 is None:
            self.mouse0 = (p.x(), p.y())
            return
        if abs(p.x() - self.mouse0[0]) + abs(p.y() - self.mouse0[1]) > 6:
            self.leave("mouse moved")

    def check_focus(self):
        if self.args.window or time.monotonic() - self.started < 5.0:
            return
        try:
            cls = json.loads(hypr("activewindow", "-j") or "{}").get("class")
        except Exception:
            cls = CLASS
        if cls is None or cls == CLASS:
            self.strikes = 0
            return
        self.strikes += 1
        if self.strikes >= 2:
            self.leave("focus went to %s" % cls)


def offscreen(a):
    """Render through the real GPU path into a PNG (defaults to 4K 3840x2160)."""
    app = QGuiApplication(sys.argv[:1])
    ctx = QOpenGLContext()
    surf = QOffscreenSurface()
    surf.create()
    if not ctx.create() or not ctx.makeCurrent(surf):
        print("no GL context")
        return 1
    w, h = a.w or 3840, a.h or 2160
    scene, px, _ = make_scene(a, a.monitor, w, h)
    r = Renderer(scene, px)
    fbo = QOpenGLFramebufferObject(QSize(w, h))
    fbo.bind()
    f = ctx.functions()
    t = (a.t if a.t is not None else time.time()) + a.offset
    out = fbo.handle()
    r.draw(f, t, w, h, out)
    f.glFinish()
    n = 300
    c0 = time.perf_counter()
    for i in range(n):
        r.draw(f, t + i / 60.0, w, h, out)
    f.glFinish()
    dt = (time.perf_counter() - c0) / n
    r.draw(f, t, w, h, out)
    img = fbo.toImage()
    fbo.release()
    img.save(a.offscreen)
    print("%s: %dx%d, px %d, %.2f ms/frame -> %.0f%% of one core at 60 fps; GL %s" % (
        a.monitor or "4K", w, h, px, dt * 1000, dt * 60 * 100, ctx.format().version()))
    ctx.doneCurrent()
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--class", dest="cls", default=CLASS)
    ap.add_argument("--monitor", default="")
    ap.add_argument("--x", type=int, default=0, help="world offset in art px (test window only)")
    ap.add_argument("--w", type=int, default=0)
    ap.add_argument("--h", type=int, default=0)
    ap.add_argument("--scene", default=None, help="sunset | dusk | midnight | deep (default: continuous cycle)")
    ap.add_argument("--offset", type=float, default=0.0, help="seconds added to the clock (testing)")
    ap.add_argument("--t", type=float, default=None, help="fixed clock for --offscreen")
    ap.add_argument("--born", type=float, default=0.0, help="launch time (epoch seconds), shared across monitors")
    ap.add_argument("--window", action="store_true", help="plain test window: no fullscreen, no cursor hiding")
    ap.add_argument("--offscreen", default=None, metavar="PNG", help="GPU render to PNG (default 3840x2160 4K)")
    a = ap.parse_args()
    if not a.born:
        a.born = math.floor(time.time() / 4.0) * 4.0 if not (a.offscreen and a.t is not None) else 0.0

    os.environ.setdefault("QT_QPA_PLATFORM", "wayland")
    fmt = QSurfaceFormat()
    fmt.setSwapInterval(1)
    QSurfaceFormat.setDefaultFormat(fmt)
    if a.offscreen:
        sys.exit(offscreen(a))
    app = QGuiApplication(sys.argv[:1])
    app.setDesktopFileName(a.cls if not a.window else "org.tokto.screensaver-test")
    win = Saver(a)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
        signal.signal(sig, lambda s, *_: setattr(win, "pending_leave", "signal %d" % s))
    if a.window:
        win.resize(a.w or 1280, a.h or 720)
        win.show()
    else:
        set_cursor_invisible(True)
        if a.monitor:
            for s in app.screens():
                if s.name() == a.monitor:
                    win.setScreen(s)
        win.showFullScreen()
    try:
        rc = app.exec()
    except Exception as e:
        log("crash: %r" % (e,))
        raise
    finally:
        if not a.window:
            set_cursor_invisible(False)
    sys.exit(rc)


if __name__ == "__main__":
    main()
