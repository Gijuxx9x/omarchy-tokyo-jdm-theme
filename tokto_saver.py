#!/usr/bin/python3
"""Tokto JDM pixel-art screensaver: one fullscreen window per monitor.

The scene engine (tokto_scene.py) hands over a short list of textured quads for the
current instant; the GPU scrolls and composites them from one texture atlas with
nearest-neighbour filtering, so pixels stay crisp and the CPU stays quiet.
Every monitor runs at the same fixed 60 frames per second, whatever its refresh rate.
Quits on any key, click, real mouse movement, or when a window that is not a
screensaver takes the focus -- like Omarchy's own screensaver.

The window's app id is org.omarchy.screensaver so Omarchy's window rules
(fullscreen, special workspace) and its idle service treat it as the stock one.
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
from PySide6.QtGui import (QGuiApplication, QImage, QCursor, QSurfaceFormat, QOpenGLContext, QOffscreenSurface,
                           QVector2D, QVector4D)
from PySide6.QtOpenGL import (QOpenGLWindow, QOpenGLTexture, QOpenGLShaderProgram, QOpenGLShader, QOpenGLBuffer,
                              QOpenGLVertexArrayObject, QOpenGLFramebufferObject)

import numpy as np

import tokto_scene as ts

CLASS = "org.omarchy.screensaver"
FPS = ts.FPS
LOG = os.path.expanduser("~/.cache/tokto-screensaver.log")

GL_TRIANGLES, GL_FLOAT, GL_BLEND, GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_COLOR_BUFFER_BIT = 4, 0x1406, 0x0BE2, 1, 0x0303, 0x4000
GL_FRAMEBUFFER, GL_TEXTURE_2D, GL_TEXTURE0, GL_SCISSOR_TEST, GL_NEAREST, GL_CLAMP_TO_EDGE = 0x8D40, 0x0DE1, 0x84C0, 0x0C11, 0x2600, 0x812F
GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T = 0x2801, 0x2800, 0x2802, 0x2803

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

# ---- block pass: the scene cut into 2x2 art-pixel cells that each live their own life --------
# The scene always reaches the screen through this mesh. While it stands, most cells simply sit
# at home, and the cells of a few pieces (a building, a sign, the tower, a cloud...) play an
# effect of their own; during a transition every cell does.
# One static mesh covers the whole world (every monitor), so a block can leave one screen and
# arrive on the next. Cells of this monitor read the full-resolution scene, cells of the other
# monitors read a small render of their slice. All motion is computed here, per cell, from the
# cell's random numbers and the progress of the effect: Python moves nothing.
FX_V = """
#ifdef GL_ES
precision highp float;
#endif
attribute vec2 a_home;     // world art px of the cell's top-left corner
attribute vec2 a_corner;   // 0/1, 0/1
attribute vec4 a_rnd;      // 4 random numbers of the cell
attribute vec4 a_grp;      // 4 random numbers shared by the 8x8 art px chunk around it
uniform vec4 u_a;   // effect id (0: the scene stands), progress 0..1, seconds into the effect, pass (0 settled blocks, 1 moving blocks)
uniform vec4 u_b;   // x0 (world art px of this slice), device px per art px, viewport w, h
uniform vec4 u_c;   // world w, canvas rows, own slice first x, own slice end x
uniform vec4 u_d;   // first visible row of this monitor, horizon row, scanner direction, window wave direction
uniform vec4 u_s;   // 4 random numbers of this transition
uniform vec4 u_e;   // lines of light while the scene stands: scanner x, window wave x, laser row, 0 (-9999: resting)
uniform vec4 u_er[6];   // pieces falling apart / being rebuilt: centre x, y, half w, half h (world art px)
uniform vec4 u_ep[6];   // their effect id (0: none), progress, seconds, shape (0 box, 1 ellipse) + seed 0..1
varying vec2 v_uv;
varying vec2 v_uw;
varying vec4 v_tint;
varying vec3 v_par;

vec2 pos;          // where the block is, relative to the origin of what is being animated
float vis;         // block scale; 0 hides it
float mv;          // 1: in motion, drawn in the second pass above the settled blocks
vec4 tint;         // colour, and how much of it replaces the block's own colour
float lf;          // light given to a tinted block whatever its own colour (black cells show up)
float br;
const float PI = 3.14159265;

float h12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
vec3 pal(float i) {
    if (i < 1.0) return vec3(0.0, 0.94, 1.0);       // cyan
    if (i < 2.0) return vec3(0.54, 0.36, 1.0);      // violet
    if (i < 3.0) return vec3(0.72, 0.61, 1.0);      // lavender
    if (i < 4.0) return vec3(1.0, 0.64, 0.42);      // peach
    if (i < 5.0) return vec3(1.0, 0.37, 0.36);      // coral
    if (i < 6.0) return vec3(1.0, 0.83, 0.43);      // yellow
    return vec3(1.0, 0.945, 0.9);                   // cream
}

// One effect on one block. h: the block's home relative to the origin of the animated area,
// E: size of that area (the whole world, or one piece of the scene), F: how far blocks may travel,
// us: 4 random numbers of this run, hz: horizon row inside the area.
// An appearing effect hides everything at p = 0; a vanishing one has hidden everything at p = 1.
void effect(float fx, float p, float tt, vec2 h, vec2 E, vec2 F, vec4 us, vec4 r, vec4 g, float hz) {
    vec2 n = h / E;
    pos = h;
    if (fx < 1.5) {
        // pour: blocks drop from above and pile up, bottom rows first
        float d = (1.0 - n.y) * 0.45 + g.x * 0.22 + r.x * 0.06;
        float q = clamp((p - d) / 0.26, 0.0, 1.0);
        if (q <= 0.0) vis = 0.0;
        else if (q < 1.0) {
            mv = 1.0;
            pos.y = mix(-12.0 - g.y * 70.0, h.y, q * q);
            tint = vec4(pal(floor(g.z * 7.0)), 0.55);
            lf = 0.3 * step(r.w, 0.15);
        } else if (p - d - 0.26 < 0.03) br = 1.5;
    } else if (fx < 2.5) {
        // swarm: five swarms pour out of five points and fly home on curved paths
        float k = floor(g.y * 5.0);
        vec2 o = vec2(F.x * fract(us.x + k * 0.21 + 0.1), F.y * (0.15 + 0.5 * fract(us.y + k * 0.37))) - (F - E) * 0.5;
        float d = k * 0.05 + g.x * 0.3 + r.x * 0.08;
        float q = clamp((p - d) / 0.37, 0.0, 1.0);
        if (q <= 0.0) vis = 0.0;
        else if (q < 1.0) {
            mv = 1.0;
            float e = q * q * (3.0 - 2.0 * q);
            vec2 st = o + (r.yz - 0.5) * 26.0;
            vec2 dl = h - st;
            vec2 perp = vec2(-dl.y, dl.x) / max(length(dl), 1.0);
            pos = mix(st, h, e) + perp * sin(e * PI) * (g.z - 0.5) * 90.0
                + vec2(sin(tt * 9.0 + r.w * 6.28), cos(tt * 8.0 + r.x * 6.28)) * 3.0 * (1.0 - e);
            tint = vec4(pal(k), 0.65 * (1.0 - e));
            lf = 0.5 * step(r.w, 0.3);
        }
    } else if (fx < 3.5) {
        // scatter: every block starts somewhere else and finds its place
        float d = r.z * 0.38;
        float q = clamp((p - d) / 0.6, 0.0, 1.0);
        if (p < r.w * 0.06 + 0.001) vis = 0.0;
        else if (q < 1.0) {
            mv = 1.0;
            float e = 1.0 - (1.0 - q) * (1.0 - q) * (1.0 - q);
            pos = mix(h + (r.xy - 0.5) * vec2(F.x * 0.45, F.y * 1.1), h, e);
            tint = vec4(pal(floor(r.x * 7.0)), 0.5 * (1.0 - e));
            lf = 0.4 * step(r.w, 0.2);
        }
    } else if (fx < 4.5) {
        // beams: bright heads sweep the rows from one end to the other and etch the picture behind them
        float band = floor(h.y / 10.0);
        float hb = h12(vec2(band, 3.0 + floor(us.x * 50.0)));
        float dir = step(0.5, fract(band * 0.5));
        float head = mix(-8.0, E.x + 40.0, clamp(p * 1.45 - hb * 0.4, 0.0, 1.0));
        float behind = head - (dir > 0.5 ? h.x : E.x - h.x);
        if (behind < 0.0) vis = 0.0;
        else if (behind < 34.0) {
            mv = 1.0;
            if (behind < 6.0) { tint = vec4(pal(6.0), 1.0); lf = 1.0; }
            else { tint = vec4(pal(dir > 0.5 ? 0.0 : 2.0), 0.75 * floor((1.0 - (behind - 6.0) / 28.0) * 4.0 + 1.0) / 4.0); br = 1.3; }
        }
    } else if (fx < 5.5) {
        // decrypt: blocks flicker through the palette, then lock on their real colour
        float d = 0.22 + r.x * 0.5 + n.x * 0.2;
        if (p < d - 0.22) vis = 0.0;
        else if (p < d) {
            mv = 1.0;
            float tk = floor(tt * 14.0);
            tint = vec4(pal(floor(h12(h + vec2(tk * 7.0, tk * 13.0)) * 7.0)), 1.0);
            lf = 0.5 * step(r.w, 0.1);
        } else if (p < d + 0.025) br = 1.6;
    } else if (fx < 6.5) {
        // expand: everything bursts out of one point on the horizon
        vec2 C = vec2(E.x * (0.3 + 0.4 * us.x), hz - 20.0);
        float d = length(h - C) / length(E) * 0.66 + g.x * 0.12;
        float q = clamp((p - d) / 0.34, 0.0, 1.0);
        if (q <= 0.0) vis = 0.0;
        else if (q < 1.0) {
            mv = 1.0;
            float e = 1.0 - (1.0 - q) * (1.0 - q) * (1.0 - q);
            pos = mix(C + (r.xy - 0.5) * 10.0, h, e);
            tint = vec4(pal(floor(g.z * 3.0)), 0.6 * (1.0 - e));
            lf = 0.4 * step(r.w, 0.2);
        }
    } else if (fx < 7.5) {
        // crumble: chunks shiver, come loose and fall, a wave running from one side to the other
        float s = p - (0.06 + g.x * 0.36 + n.x * 0.22);
        if (s > 0.0) {
            mv = 1.0;
            pos.y = h.y + s * s * F.y * 10.5 * (0.7 + 0.6 * g.y);
            pos.x = h.x + (g.z - 0.5) * s * 150.0 + (r.x - 0.5) * s * 40.0;
            tint = vec4(pal(3.0 + floor(g.w * 2.0)), 0.35);
        } else if (s > -0.05) {
            mv = 1.0;
            pos.x += floor(h12(floor(h / 8.0) + floor(tt * 30.0)) * 3.0) - 1.0;
            tint = vec4(pal(4.0), 0.45);
            br = 1.25;
        }
    } else if (fx < 8.5) {
        // black hole: everything spirals into one point and is gone
        vec2 C = vec2(E.x * (0.35 + 0.3 * us.x), hz - 54.0);
        vec2 v = h - C;
        float q = clamp(p * 1.5 - 0.32 * length(v) / (length(E) * 0.75) - g.x * 0.14, 0.0, 1.0);
        if (q > 0.0) {
            mv = 1.0;
            float a = q * q * (5.0 + 3.0 * g.y);
            float sh = (1.0 - q) * (1.0 - q);
            pos = C + vec2(v.x * cos(a) - v.y * sin(a), v.x * sin(a) + v.y * cos(a)) * sh;
            tint = vec4(pal(1.0), 0.7 * q);
            lf = 0.3 * step(r.w, 0.25);
            vis = q > 0.9 ? 0.0 : (q > 0.75 ? 0.5 : 1.0);
        }
    } else if (fx < 9.5) {
        // smoke: blocks lift off, wobble away on the wind and shrink
        float s = p - (g.x * 0.3 + n.y * 0.3 + r.x * 0.05);
        if (s > 0.0) {
            mv = 1.0;
            pos.y = h.y - s * F.y * (1.2 + 1.6 * r.y);
            pos.x = h.x + sin(s * 16.0 + r.z * 6.28) * 60.0 * s + s * 280.0 * (us.x - 0.5);
            tint = vec4(pal(2.0), min(1.0, s * 3.0));
            vis = s > 0.30 ? 0.0 : (s > 0.2 ? 0.5 : 1.0);
        }
    } else if (fx < 10.5) {
        // vhs: rows tear sideways, a tracking bar rolls down, lines drop out
        float band = floor(h.y / 6.0);
        float tk = floor(tt * 20.0);
        float act = step(0.85 - p * 0.85, h12(vec2(band * 1.7 + 5.0, tk + 9.0)));
        mv = 1.0;
        pos.x = mod(h.x + floor((h12(vec2(band, tk)) - 0.5) * 2.0 * (4.0 + p * p * E.x * 0.3)) * act, E.x);
        tint = vec4(pal(h12(vec2(band, 77.0)) < 0.5 ? 0.0 : 4.0), 0.3 * act);
        if (abs(h.y - fract(tt * 0.45) * E.y) < 5.0) { br = 1.6; pos.x += 6.0; }
        if (p > 0.45 + h12(vec2(band, 99.0 + floor(us.x * 20.0))) * 0.5) vis = 0.0;
    } else if (fx < 11.5) {
        // slice: horizontal slices slide out, left and right, through the other screens
        float band = floor(h.y / (E.y > 200.0 ? 30.0 : 10.0));
        float dir = step(0.5, fract(band * 0.5)) * 2.0 - 1.0;
        float q = clamp((p - h12(vec2(band, 5.0 + floor(us.y * 30.0))) * 0.3) / 0.66, 0.0, 1.0);
        if (q > 0.0) {
            mv = 1.0;
            pos.x = h.x + dir * q * q * (F.x + 8.0);
            tint = vec4(pal(dir > 0.0 ? 0.0 : 3.0), 0.3 * q);
        }
    } else if (fx < 12.5) {
        // burn: a ragged front crosses the area; blocks glow yellow, peach, coral, then embers rise
        float s = p - (n.x * 0.42 + (1.0 - n.y) * 0.12 + g.x * 0.12 + r.x * 0.04);
        if (s > 0.0) {
            mv = 1.0;
            if (r.w < 0.05) {
                pos.y = h.y - s * F.y * (1.5 + r.y);
                pos.x += sin(s * 20.0 + r.z * 6.28) * 6.0;
                tint = vec4(pal(s < 0.1 ? 5.0 : 3.0), 1.0);
                lf = 1.0;
                vis = s > 0.28 ? 0.0 : 1.0;
            } else if (s < 0.03) { tint = vec4(pal(6.0), 0.9); lf = 0.7; }
            else if (s < 0.07) { tint = vec4(pal(5.0), 0.9); lf = 0.5; }
            else if (s < 0.12) { tint = vec4(pal(3.0), 0.9); lf = 0.25; }
            else if (s < 0.18) { tint = vec4(pal(4.0), 0.9); lf = 0.05; br = 0.6; }
            else vis = 0.0;
        }
    } else if (fx < 13.5) {
        // error correct: packets of blocks swap places, sideways then up and down, then blink out
        float row = floor(h.y / 4.0);
        float nx = 4.0 + floor(h12(vec2(row, 11.0 + floor(us.x * 40.0))) * 5.0) * 4.0;
        float par = step(1.0, mod(floor(h.x / nx), 2.0));
        float q1 = clamp((p - h12(vec2(floor(h.x / (2.0 * nx)), row)) * 0.45) / 0.1, 0.0, 1.0);
        float sg = 1.0 - 2.0 * par;
        pos.x = h.x + sg * nx * q1 * q1 * (3.0 - 2.0 * q1);
        pos.y = h.y - sin(q1 * PI) * 3.0 * sg;
        float col = floor(h.x / 4.0);
        float ny = 4.0 + floor(h12(vec2(col, 23.0)) * 4.0) * 4.0;
        float sg2 = 1.0 - 2.0 * step(1.0, mod(floor(h.y / ny), 2.0));
        float q2 = clamp((p - 0.38 - h12(vec2(col, floor(h.y / (2.0 * ny)) + 40.0)) * 0.3) / 0.1, 0.0, 1.0);
        pos.y += sg2 * ny * q2 * q2 * (3.0 - 2.0 * q2);
        pos.x += sin(q2 * PI) * 3.0 * sg2;
        if (q1 > 0.0) mv = 1.0;
        if ((q1 > 0.0 && q1 < 1.0) || (q2 > 0.0 && q2 < 1.0)) {
            tint = vec4(pal(par > 0.5 ? 0.0 : 4.0), 0.6);
            lf = 0.3 * step(r.w, 0.35);
        }
        float gone = 0.8 + r.x * 0.17;
        if (p > gone) vis = 0.0;
        else if (p > gone - 0.03) { mv = 1.0; tint = vec4(pal(r.y < 0.5 ? 4.0 : 0.0), 0.8); lf = 0.5 * step(r.w, 0.1); }
    } else if (fx < 14.5) {
        // synth grid: the picture drains away from the horizon and leaves a neon grid, which goes out square by square
        float gx = step(mod(h.x, 16.0), 1.5);
        float gy = step(mod(h.y, 16.0), 1.5);
        float d = abs(h.y - hz) / E.y * 0.5 + r.x * 0.08 + n.x * 0.1;
        if (p > d) {
            if (max(gx, gy) < 0.5) vis = 0.0;
            else {
                mv = 1.0;
                tint = vec4(pal(gx * gy > 0.5 ? 0.0 : 1.0), 1.0);
                lf = h.y > hz - 8.0 ? 0.7 : 0.22;
                if (p > 0.66 + h12(floor(h / 16.0) + 3.0) * 0.3) vis = 0.0;
            }
        } else if (p > d - 0.03) { mv = 1.0; tint = vec4(pal(2.0), 0.5); br = 1.5; }
    } else if (fx < 15.5) {
        // rings: three rings of light open up and leave the picture inside them
        float d = 9.0;
        vec2 Cn = vec2(0.0);
        float ci = 0.0;
        for (int i = 0; i < 3; i++) {
            float fi = float(i);
            vec2 C = vec2(E.x * fract(us.x + fi * 0.37 + 0.13), E.y * (0.3 + 0.5 * fract(us.y + fi * 0.29)));
            float di = length(h - C) / length(E) * 1.5 + fi * 0.07;
            if (di < d) { d = di; Cn = C; ci = fi; }
        }
        float q = clamp((p - min(d, 0.72) - g.x * 0.06) / 0.2, 0.0, 1.0);
        if (q <= 0.0) vis = 0.0;
        else if (q < 1.0) {
            mv = 1.0;
            vec2 dv = normalize(h - Cn + vec2(0.01, 0.02));
            pos = h + dv * (1.0 - q) * (1.0 - q) * 28.0;
            tint = vec4(pal(q < 0.3 ? 6.0 : ci * 2.0), 0.8 * (1.0 - q));
            lf = 0.6 * step(r.w, 0.4) * (1.0 - q);
            br = 1.3;
        }
    } else if (fx < 16.5) {
        // middle out: columns slide in from above and below, the middle first
        float d = abs(n.x - 0.5) * 1.2 + g.x * 0.1;
        float q = clamp((p - d) / 0.28, 0.0, 1.0);
        if (q <= 0.0) vis = 0.0;
        else if (q < 1.0) {
            mv = 1.0;
            float e = 1.0 - (1.0 - q) * (1.0 - q) * (1.0 - q);
            float sg = step(1.0, mod(floor(h.x / 8.0), 2.0)) * 2.0 - 1.0;
            pos.y = mix(h.y + sg * F.y * 0.8, h.y, e);
            tint = vec4(pal(sg > 0.0 ? 0.0 : 2.0), 0.6 * (1.0 - e));
            lf = 0.35 * step(r.w, 0.2);
        }
    } else if (fx < 17.5) {
        // matrix: columns of flickering blocks run down and leave the picture behind them
        float col = floor(h.x / 4.0);
        float hc = h12(vec2(col, 7.0 + floor(us.x * 40.0)));
        float behind = (p * 1.75 - hc * 0.6) * (E.y + 50.0) - h.y;
        if (behind < 0.0) vis = 0.0;
        else if (behind < 40.0) {
            mv = 1.0;
            if (behind < 3.0) { tint = vec4(pal(6.0), 1.0); lf = 1.0; }
            else {
                float tk = floor(tt * 12.0);
                float on = step(h12(h + vec2(tk * 3.0, tk * 5.0)), 0.55);
                float k = floor((1.0 - behind / 40.0) * 4.0 + 1.0) / 4.0;
                tint = vec4(pal(hc < 0.5 ? 0.0 : 2.0), 0.85 * k);
                lf = 0.5 * on * k;
            }
        }
    } else if (fx < 18.5) {
        // spray: four nozzles on the ground spray the blocks to their places in arcs
        float k = floor(g.y * 4.0);
        vec2 st = vec2(E.x * (k + 0.5) / 4.0, E.y * 0.94);
        float d = g.x * 0.5 + r.x * 0.1;
        float q = clamp((p - d) / 0.4, 0.0, 1.0);
        if (q <= 0.0) vis = 0.0;
        else if (q < 1.0) {
            mv = 1.0;
            float e = q * (2.0 - q);
            pos = mix(st + (r.yz - 0.5) * 8.0, h, e) - vec2(0.0, sin(e * PI) * F.y * 0.4 * (0.4 + r.y));
            tint = vec4(pal(mod(k, 2.0) < 0.5 ? 3.0 : 0.0), 0.7 * (1.0 - e));
            lf = 0.5 * step(r.w, 0.3);
        }
    } else if (fx < 19.5) {
        // waves: the picture starts to roll like a sea, then the blocks wash away
        mv = 1.0;
        float amp = min(p * 2.2, 1.0);
        amp = amp * amp * 16.0 * (0.5 + r.y);
        float a = h.x * 0.05 - tt * 4.0 + n.y * 3.0;
        pos = h + vec2(cos(a) * 0.5, sin(a)) * amp;
        tint = vec4(pal(0.0), 0.25 * min(1.0, p * 2.0));
        float s = p - (0.25 + g.x * 0.25 + n.x * 0.2);
        if (s > 0.0) {
            pos.y += s * s * F.y * 9.0;
            tint = vec4(pal(2.0), 0.5);
            if (s > 0.25) vis = 0.0;
        }
    } else if (fx < 20.5) {
        // bubbles: round pieces swell, float up and pop
        vec2 id = floor(h / 24.0);
        vec2 c = (id + 0.5) * 24.0;
        float s = p - h12(id + 3.0 + floor(us.x * 30.0)) * 0.6;
        if (s > 0.0) {
            mv = 1.0;
            vec2 v = h - c;
            float rad = length(v);
            float rim = step(9.5, rad);
            if (rad > 12.5) {
                if (s > 0.05) vis = 0.0;
                else { tint = vec4(pal(2.0), 0.6); br = 1.4; }
            } else if (s < 0.24) {
                pos = c + v * (1.0 + s * 1.6) + vec2(sin(s * 30.0 + id.x) * 16.0 * s, -s * s * F.y * 3.0);
                tint = vec4(pal(mod(id.x + id.y, 2.0) < 0.5 ? 0.0 : 2.0), 0.25 + 0.5 * rim);
                lf = 0.3 * rim;
            } else if (s < 0.32) {
                float u = (s - 0.24) / 0.08;
                pos = c + v * (1.38 + u * 3.0) + vec2(sin(7.2 + id.x) * 3.84, -0.0576 * F.y * 3.0);
                tint = vec4(pal(6.0), 0.8);
                lf = 0.4 * rim;
                vis = u > 0.5 ? 0.5 : 1.0;
            } else vis = 0.0;
        }
    } else if (fx < 21.5) {
        // fireworks: pieces pull together to a point, then burst in every direction and fall
        vec2 id = floor(h / 40.0);
        vec2 c = (id + 0.5) * 40.0;
        float s = p - h12(id + 11.0 + floor(us.y * 30.0)) * 0.52;
        if (s > 0.0) {
            mv = 1.0;
            if (s < 0.09) {
                float q = s / 0.09;
                pos = mix(h, c, q * q);
                tint = vec4(pal(6.0), q * 0.8);
                lf = 0.3 * q;
            } else {
                float u = s - 0.09;
                float a = r.x * 6.2832;
                pos = c + vec2(cos(a), sin(a)) * (30.0 + r.y * 110.0) * (1.0 - exp(-u * 9.0)) + vec2(0.0, u * u * F.y * 2.2);
                tint = vec4(pal(floor(h12(id + 5.0) * 7.0)), 0.9);
                lf = 0.7 * step(r.w, 0.5);
                vis = u > 0.33 ? 0.0 : (u > 0.24 ? 0.5 : 1.0);
            }
        }
    } else if (fx < 22.5) {
        // thunder: four flashes; at each one a quarter of the pieces shatters and drops
        vec2 id = floor(h / 16.0);
        float k = floor(h12(id + 17.0 + floor(us.x * 20.0)) * 4.0);
        for (int i = 0; i < 4; i++) {
            float fi = 0.10 + float(i) * 0.24;
            if (p > fi && p < fi + 0.035) { tint = vec4(0.85, 0.85, 1.0, 0.5); br = 1.7; mv = 1.0; }
        }
        float s = p - (0.10 + k * 0.24);
        if (s > 0.0) {
            mv = 1.0;
            pos = h + (r.xy - 0.5) * vec2(480.0, 160.0) * s + vec2(0.0, s * s * F.y * 14.0);
            tint = vec4(pal(2.0), 0.6);
            if (s > 0.1) vis = 0.0;
        }
    } else {
        // glitch: rows of blocks jump sideways for a few frames (nothing appears or vanishes)
        float band = floor(h.y / 3.0);
        float tk = floor(tt * 30.0);
        mv = 1.0;
        pos.x = h.x + floor((h12(vec2(band, tk + floor(us.x * 50.0))) - 0.5) * 14.0);
        tint = vec4(pal(h12(vec2(band, tk + 5.0)) < 0.5 ? 0.0 : 4.0), 0.35);
        br = 1.25;
    }
}

void main() {
    vec2 W = u_c.xy;
    vec2 home = a_home;
    vec4 r = a_rnd;
    vec4 g = a_grp;
    pos = home;
    vis = 1.0;
    mv = 0.0;
    tint = vec4(0.0);
    lf = 0.0;
    br = 1.0;
    float fx = u_a.x;
    float p = u_a.y;
    float tt = u_a.z;
    vec2 O = vec2(0.0);
    vec2 E = W;
    vec2 F = W;
    vec4 us = u_s;
    float hz = u_d.y;
    float loc = 0.0;
    if (fx < 0.5) {
        // the scene stands: is this block inside a piece that is falling apart or being rebuilt?
        for (int i = 0; i < 6; i++) {
            vec4 R = u_er[i];
            vec4 P = u_ep[i];
            if (P.x > 0.5 && loc < 0.5) {
                vec2 d = abs(home + 1.0 - R.xy) / R.zw;
                float m = floor(P.w) > 0.5 ? length(d) : max(d.x, d.y);
                if (m < 1.0 - g.w * 0.22) {            // ragged outline, chunk by chunk
                    loc = 1.0;
                    fx = P.x;
                    p = P.y;
                    tt = P.z;
                    O = R.xy - R.zw;
                    E = R.zw * 2.0;
                    F = max(E, vec2(260.0, 200.0));
                    hz = E.y * 0.5 + 20.0;
                    float sd = fract(P.w) * 913.0;
                    us = vec4(h12(vec2(sd, 1.0)), h12(vec2(sd, 2.0)), h12(vec2(sd, 3.0)), h12(vec2(sd, 4.0)));
                }
            }
        }
    }
    if (fx > 0.5) {
        effect(fx, p, tt, home - O, E, F, us, r, g, hz);
        pos += O;
        // a piece must be completely gone before it is rebuilt
        if (loc > 0.5 && p > 0.965 && ((fx > 6.5 && fx < 14.5) || (fx > 18.5 && fx < 22.5))) vis = 0.0;
    } else {
        // lines of light sweeping the standing scene
        float b = (u_e.x - home.x) * u_d.z;                  // scanner: a column of blocks and its wake
        if (b >= 0.0 && b < 2.0) { if (r.w < 0.8) { tint = vec4(pal(6.0), 0.85); lf = 0.35; } }
        else if (b >= 2.0 && b < 30.0) {
            float k = floor((1.0 - b / 30.0) * 4.0 + 1.0) / 4.0;
            tint = vec4(pal(0.0), 0.35 * k);
            br = 1.0 + 0.7 * k;
        }
        b = u_e.z - home.y;                                  // laser: a row of blocks going down
        if (b >= 0.0 && b < 2.0) { if (r.z < 0.8) { tint = vec4(pal(2.0), 0.85); lf = 0.3; } }
        else if (b >= 2.0 && b < 14.0) br = max(br, 1.45);
        if (home.y > hz - 96.0 && home.y < hz + 6.0) {       // windows and neons go out, then flare, chunk by chunk
            float f = (u_e.y - (floor(home.x / 8.0) * 8.0 + g.z * 24.0)) * u_d.w / 40.0;
            if (f > 0.0 && f < 1.0) br *= f < 0.35 ? 0.3 : (f < 0.6 ? 2.0 : 1.4);
        }
    }

    float own = step(u_c.z, home.x + 0.5) * step(home.x + 0.5, u_c.w);
    if (own > 0.5 && home.y + 1.0 < u_d.x) vis = 0.0;       // rows this monitor never shows
    if (abs(mv - u_a.w) > 0.5) vis = 0.0;
    vec2 sz = a_corner * 2.0 * vis;
    vec2 dev = floor(vec2(pos.x + sz.x - u_b.x, pos.y + sz.y) * u_b.y + 0.5);    // whole device pixels: crisp blocks
    gl_Position = vec4(dev.x * 2.0 / u_b.z - 1.0, (W.y * u_b.y - dev.y) * 2.0 / u_b.w - 1.0, 0.0, 1.0);
    vec2 src = home + sz;
    v_uv = vec2((src.x - u_c.z) * u_b.y / u_b.z, (W.y - src.y) * u_b.y / u_b.w);
    v_uw = vec2(src.x / W.x, (W.y - src.y) / W.y);
    v_tint = tint;
    v_par = vec3(own, lf, br);
}
"""
FX_F = """
#ifdef GL_ES
precision highp float;
#endif
uniform sampler2D u_scene;
uniform sampler2D u_world;
varying vec2 v_uv;
varying vec2 v_uw;
varying vec4 v_tint;
varying vec3 v_par;
void main() {
    vec3 c = v_par.x > 0.5 ? texture2D(u_scene, v_uv).rgb : texture2D(u_world, v_uw).rgb;
    float lum = max(c.r, max(c.g, c.b));
    vec3 col = mix(c, v_tint.rgb * clamp(v_par.y + lum * 1.8, 0.0, 1.0), v_tint.a) * v_par.z;
    if (max(col.r, max(col.g, col.b)) < 0.006) discard;      // black blocks are not drawn: OLED black stays black
    gl_FragColor = vec4(min(col, vec3(1.0)), 1.0);
}
"""

# ---- loose blocks: motes drifting everywhere, swarms crossing the world from screen to screen,
# blocks that fall into the sky, gather into a shape (star, crescent, car, TOKTO) and scatter.
# One static buffer; every position is worked out here from the launch clock: Python moves nothing.
PT_V = """
#ifdef GL_ES
precision highp float;
#endif
attribute vec2 a_corner;
attribute vec4 a_k;        // kind (0 mote, 1 swarm, 2 shape), group, size in art px, 0
attribute vec4 a_rnd;
attribute vec4 a_t0;       // shape targets 0 and 1, art px around the shape's centre (-9999: unused)
attribute vec4 a_t1;       // shape targets 2 and 3
uniform vec4 u_b;   // x0 (world art px of this slice), device px per art px, viewport w, h
uniform vec4 u_c;   // world w, canvas rows, seconds since the launch, seed of this launch
uniform vec4 u_d;   // first visible row of this monitor, brightness, 0, 0
varying vec3 v_col;
const float PI = 3.14159265;
float h12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
vec3 pal(float i) {
    if (i < 1.0) return vec3(0.0, 0.94, 1.0);
    if (i < 2.0) return vec3(0.54, 0.36, 1.0);
    if (i < 3.0) return vec3(0.72, 0.61, 1.0);
    if (i < 4.0) return vec3(1.0, 0.64, 0.42);
    if (i < 5.0) return vec3(1.0, 0.37, 0.36);
    if (i < 6.0) return vec3(1.0, 0.83, 0.43);
    return vec3(1.0, 0.945, 0.9);
}
void main() {
    vec2 W = u_c.xy;
    float t = u_c.z;
    float sd = u_c.w;
    vec4 r = a_rnd;
    float grp = a_k.y;
    float sz = a_k.z;
    vec2 pos = vec2(0.0);
    float k = 0.0;
    vec3 col = vec3(1.0);
    if (a_k.x < 0.5) {
        // motes: drift, rise, turn in small circles, blink in steps
        float dir = r.w < 0.5 ? 1.0 : -1.0;
        pos.x = mod(r.x * W.x + t * (3.0 + 9.0 * r.z) * dir + 14.0 * sin(t * 0.3 + r.w * 40.0), W.x);
        float life = fract(r.y - t * (2.0 + 7.0 * fract(r.w * 7.0)) / 210.0);
        pos.y = 12.0 + life * 210.0;
        pos += vec2(cos(t * (0.5 + r.z) + r.x * 30.0), sin(t * (0.7 + r.z) + r.x * 30.0)) * 5.0;
        float tw = floor(fract(t * (0.25 + 0.5 * r.z) + r.w) * 4.0);
        k = tw < 1.0 ? 0.2 : (tw < 2.0 ? 0.5 : (tw < 3.0 ? 1.0 : 0.5));
        k *= min(1.0, min(life, 1.0 - life) * 8.0);
        if (pos.y > 150.0) k *= 0.6;
        col = pal(floor(fract(r.x * 91.0) * 7.0));
    } else if (a_k.x < 1.5) {
        // swarms: each one crosses the whole world, its blocks circling a moving centre
        float P = 11.0 + 2.0 * grp;
        float ph = (t + grp * 4.7) / P - r.x * 0.05;
        float c = floor(ph);
        float u = fract(ph);
        float h1 = h12(vec2(c, grp * 7.0 + sd));
        float h2 = h12(vec2(c + 3.0, grp * 5.0 + sd));
        vec2 C = vec2(mix(-70.0, W.x + 70.0, h1 < 0.5 ? u : 1.0 - u), 40.0 + 70.0 * h2 + 26.0 * sin(u * 9.0 + grp * 2.0 + h1 * 6.0));
        float a = t * (1.2 + 2.2 * r.y) * (r.z < 0.5 ? 1.0 : -1.0) + r.z * 6.2832;
        float rad = (3.0 + 20.0 * r.w * r.w) * (0.7 + 0.3 * sin(t * 0.9 + r.x * 20.0));
        pos = C + vec2(cos(a) * rad * 1.6, sin(a) * rad);
        k = 0.4 + 0.6 * step(0.6, fract(r.w * 13.0 + t * 1.5));
        col = fract(r.y * 17.0) < 0.15 ? pal(6.0) : pal(mod(grp * 2.0 + floor(h2 * 7.0), 7.0));
    } else {
        // shapes: blocks fall into the sky, gather into a constellation, hold, then scatter
        float ph = t / 15.0 + grp * 0.5;
        float c = floor(ph);
        float u = fract(ph);
        float shp = floor(h12(vec2(c * 1.7 + grp * 31.0, sd + 2.0)) * 4.0);
        vec2 tg = shp < 1.0 ? a_t0.xy : (shp < 2.0 ? a_t0.zw : (shp < 3.0 ? a_t1.xy : a_t1.zw));
        vec2 C = vec2(W.x * (0.33 + 0.17 * h12(vec2(c + grp * 13.0, sd + 5.0)) + grp * 0.33), 54.0 + 20.0 * h12(vec2(c, grp + sd + 9.0)));
        C.x = clamp(C.x, 92.0, W.x - 92.0);
        vec2 T = C + tg;
        if (tg.x < -900.0) k = 0.0;
        else if (u < 0.22) {
            float q = clamp((u / 0.22 - r.z * 0.45) / 0.55, 0.0, 1.0);
            pos = mix(vec2(T.x + (r.x - 0.5) * 90.0, -8.0 - r.y * 60.0), T, q * q * (3.0 - 2.0 * q));
            k = q <= 0.0 ? 0.0 : 0.8;
        } else if (u < 0.66) {
            pos = T;
            k = 0.75 + 0.25 * step(0.7, fract(r.w * 9.0 + t * 0.8));
        } else if (u < 0.84) {
            float e = (u - 0.66) / 0.18;
            float a = r.x * 6.2832;
            pos = T + vec2(cos(a), sin(a)) * e * (30.0 + 90.0 * r.y) + vec2(0.0, e * e * 50.0);
            k = floor((1.0 - e) * 4.0 + 1.0) / 4.0 * 0.8;
        }
        col = r.w < 0.2 ? pal(6.0) : pal(mod(floor(h12(vec2(c, grp + sd)) * 7.0), 7.0));
    }
    // the OLED frame stays: nothing at the outer ends, nothing below the street, nothing above the screen
    k *= clamp(floor(min(pos.x, W.x - pos.x) / 14.0) / 4.0, 0.0, 1.0);
    if (pos.y > 222.0 || pos.y < u_d.x) k = 0.0;
    k *= u_d.y;
    if (k < 0.01) sz = 0.0;
    vec2 dev = floor(vec2(pos.x + a_corner.x * sz - u_b.x, pos.y + a_corner.y * sz) * u_b.y + 0.5);
    gl_Position = vec4(dev.x * 2.0 / u_b.z - 1.0, (W.y * u_b.y - dev.y) * 2.0 / u_b.w - 1.0, 0.0, 1.0);
    v_col = col * k;
}
"""
PT_F = """
#ifdef GL_ES
precision highp float;
#endif
varying vec3 v_col;
void main() {
    gl_FragColor = vec4(v_col, 1.0);
}
"""


def log(msg):
    """Short diagnostics (why it left, measured fps, errors) in ~/.cache/tokto-screensaver.log."""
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
    """Everything GL. Must be created and used with a current context.

    A frame: the scene's quads go into a full-resolution texture; the block mesh draws it on
    the screen as thousands of independent cells (all of them in motion during a transition,
    a few pieces of the scene otherwise); the loose blocks are added on top."""

    def __init__(self, scene, px, others=()):
        self.scene, self.px, self.others = scene, px, list(others)
        atlas = scene.atlas
        h, w = atlas.shape[:2]
        self.ts = (1.0 / w, 1.0 / h)
        self.prog = self.program(VERT, FRAG, ("a_pos", "a_uv", "a_col"))
        self.pt = self.program(PT_V, PT_F, ("a_corner", "a_k", "a_rnd", "a_t0", "a_t1"))
        self.fx = self.program(FX_V, FX_F, ("a_home", "a_corner", "a_rnd", "a_grp"))
        self.vao = QOpenGLVertexArrayObject()
        self.vao.create()                       # only exists on core profiles; harmless otherwise
        self.vbo = self.buffer(QOpenGLBuffer.StreamDraw)
        self.parts = self.buffer(QOpenGLBuffer.StaticDraw)
        m = particle_mesh(scene)
        self.parts_n = len(m)
        self.parts.bind()
        self.parts.allocate(m.tobytes(), m.nbytes)
        self.parts.release()
        self.frame = 0
        self.loose = True        # test hook: False leaves the loose blocks out
        self.loc = {}
        self.mesh = self.buffer(QOpenGLBuffer.StaticDraw)
        m = block_mesh(scene.world_w)
        self.mesh_n = len(m)
        self.mesh.bind()
        self.mesh.allocate(m.tobytes(), m.nbytes)
        self.mesh.release()
        self._img = QImage(atlas.data, w, h, w * 4, QImage.Format_RGBA8888)
        self.tex = QOpenGLTexture(self._img, QOpenGLTexture.DontGenerateMipMaps)
        if not self.tex.isCreated():
            raise RuntimeError("texture creation failed")
        self.tex.setMinMagFilters(QOpenGLTexture.Nearest, QOpenGLTexture.Nearest)
        self.tex.setWrapMode(QOpenGLTexture.ClampToEdge)
        self.fbo = None          # the scene at full resolution, remade when the window size changes
        self.wfbo = None         # the other monitors' slices, one texel per art pixel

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

    @staticmethod
    def buffer(usage):
        b = QOpenGLBuffer(QOpenGLBuffer.VertexBuffer)
        if not b.create():
            raise RuntimeError("vertex buffer creation failed")
        b.setUsagePattern(usage)
        return b

    @staticmethod
    def target(f, w, h):
        fbo = QOpenGLFramebufferObject(QSize(w, h))
        if not fbo.isValid():
            raise RuntimeError("framebuffer %dx%d is not valid" % (w, h))
        f.glBindTexture(GL_TEXTURE_2D, fbo.texture())
        for k, v in ((GL_TEXTURE_MIN_FILTER, GL_NEAREST), (GL_TEXTURE_MAG_FILTER, GL_NEAREST),
                     (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)):
            f.glTexParameteri(GL_TEXTURE_2D, k, v)
        f.glBindTexture(GL_TEXTURE_2D, 0)
        return fbo

    def uni(self, p, name, *v):
        """Set a vec4 uniform; locations are looked up once."""
        k = (id(p), name)
        loc = self.loc.get(k)
        if loc is None:
            loc = self.loc[k] = p.uniformLocation(name)
        p.setUniformValue(loc, QVector4D(*v))

    def attribs(self, p, vbo, layout, stride):
        vbo.bind()
        for i, (off, n) in enumerate(layout):
            p.enableAttributeArray(i)
            p.setAttributeBuffer(i, GL_FLOAT, off, n, stride)

    def draw_scene(self, f, scene, t, px, vw, vh):
        """The quads of one slice into the current framebuffer and viewport (px device px per art px)."""
        v = ts.vertices(scene.quads(t), px)
        f.glEnable(GL_BLEND)
        f.glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        p = self.prog
        p.bind()
        self.vbo.bind()
        self.vbo.allocate(v.tobytes(), v.nbytes)
        self.attribs(p, self.vbo, ((0, 2), (8, 2), (16, 4)), 32)
        # art px -> clip space; whole device pixels per art pixel, anchored to the bottom edge
        p.setUniformValue("u_xf", QVector4D(2.0 * px / vw, -2.0 * px / vh, -1.0, -1.0 + ts.H0 * px * 2.0 / vh))
        p.setUniformValue("u_ts", QVector2D(self.ts[0], self.ts[1]))
        p.setUniformValue1i(p.uniformLocation("u_tex"), 0)
        f.glActiveTexture(GL_TEXTURE0)
        self.tex.bind(0)
        f.glDrawArrays(GL_TRIANGLES, 0, len(v))
        self.tex.release()
        for i in range(3):
            p.disableAttributeArray(i)
        self.vbo.release()
        p.release()

    def draw(self, f, t, vw, vh, out=0):
        """f: QOpenGLFunctions of the current context; vw, vh: viewport in device pixels;
        out: the framebuffer to end up in (the window's, or a test framebuffer)."""
        px, sc = self.px, self.scene
        ph = sc.phase(t)
        mode = ph["mode"]
        self.frame += 1
        f.glDisable(GL_SCISSOR_TEST)
        if self.vao.isCreated():
            self.vao.bind()
        if mode != "black":
            if self.fbo is None or self.fbo.width() != vw or self.fbo.height() != vh:
                self.fbo = self.target(f, vw, vh)
            self.fbo.bind()
            f.glViewport(0, 0, vw, vh)
            f.glClearColor(0.0, 0.0, 0.0, 1.0)
            f.glClear(GL_COLOR_BUFFER_BIT)
            self.draw_scene(f, sc, t, px, vw, vh)
            if self.others:
                # The other monitors' slices, for the blocks that fly in from them. One slice is
                # refreshed per frame during a transition, one every 12 frames while the scene stands.
                n = len(self.others)
                if self.wfbo is None:
                    self.wfbo = self.target(f, sc.world_w, ts.H0)
                    self.wfbo.bind()
                    f.glViewport(0, 0, sc.world_w, ts.H0)
                    f.glClear(GL_COLOR_BUFFER_BIT)
                    todo = self.others
                elif mode == "fx":
                    todo = [self.others[self.frame % n]]
                elif self.frame % 12 == 0:
                    todo = [self.others[(self.frame // 12) % n]]
                else:
                    todo = []
                if todo:
                    self.wfbo.bind()
                    f.glEnable(GL_SCISSOR_TEST)
                    for o in todo:                     # each slice in its own columns, only the rows its monitor shows
                        f.glViewport(o.x0, 0, o.w, ts.H0)
                        f.glScissor(o.x0, 0, o.w, o.h)
                        f.glClear(GL_COLOR_BUFFER_BIT)
                        self.draw_scene(f, o, t, 1, o.w, ts.H0)
                    f.glDisable(GL_SCISSOR_TEST)
        f.glBindFramebuffer(GL_FRAMEBUFFER, out)
        f.glViewport(0, 0, vw, vh)
        f.glClearColor(0.0, 0.0, 0.0, 1.0)
        f.glClear(GL_COLOR_BUFFER_BIT)
        f.glDisable(GL_BLEND)
        uni = self.uni
        if mode != "black":
            p = self.fx
            p.bind()
            self.attribs(p, self.mesh, ((0, 2), (8, 2), (16, 4), (32, 4)), 48)
            key = ph.get("key", 0)
            if mode == "fx":
                evs, amb = (), (-9999.0, 1.0, -9999.0, 1.0, -9999.0)
                fid, pp, tt = ts.FX_ID[ph["fx"]], min(1.0, max(0.0, ph["p"])), ph.get("tt", 0.0)
            else:
                evs, amb = sc.events(t, ph), sc.ambient(t)
                fid, pp, tt = 0.0, 0.0, 0.0
            uni(p, "u_b", sc.x0, px, vw, vh)
            uni(p, "u_c", sc.world_w, ts.H0, sc.x0, sc.x0 + sc.w)
            uni(p, "u_d", sc.top, ts.HORIZ, amb[1], amb[3])
            uni(p, "u_e", amb[0], amb[2], amb[4], 0.0)
            uni(p, "u_s", *[ts.h32(key, sc.bseed, 80 + i) for i in range(4)])
            for i in range(6):
                if i < len(evs):
                    e = evs[i]
                    uni(p, "u_er[%d]" % i, e[0], e[1], e[2], e[3])
                    uni(p, "u_ep[%d]" % i, e[4], e[5], e[6], e[7])
                else:
                    uni(p, "u_ep[%d]" % i, 0.0, 0.0, 0.0, 0.0)
            p.setUniformValue1i(p.uniformLocation("u_scene"), 0)
            p.setUniformValue1i(p.uniformLocation("u_world"), 1)
            f.glActiveTexture(GL_TEXTURE0 + 1)
            f.glBindTexture(GL_TEXTURE_2D, self.wfbo.texture() if self.wfbo is not None else self.fbo.texture())
            f.glActiveTexture(GL_TEXTURE0)
            f.glBindTexture(GL_TEXTURE_2D, self.fbo.texture())
            for k in (0.0, 1.0):                   # settled blocks first, the ones in flight above them
                uni(p, "u_a", fid, pp, tt, k)
                f.glDrawArrays(GL_TRIANGLES, 0, self.mesh_n)
            f.glActiveTexture(GL_TEXTURE0 + 1)
            f.glBindTexture(GL_TEXTURE_2D, 0)
            f.glActiveTexture(GL_TEXTURE0)
            f.glBindTexture(GL_TEXTURE_2D, 0)
            for i in range(4):
                p.disableAttributeArray(i)
            self.mesh.release()
            p.release()
        # loose blocks, added as light on top of everything (also while the screen is black)
        f.glEnable(GL_BLEND)
        f.glBlendFunc(GL_ONE, GL_ONE)
        p = self.pt
        p.bind()
        self.attribs(p, self.parts, ((0, 2), (8, 4), (24, 4), (40, 4), (56, 4)), 72)
        uni(p, "u_b", sc.x0, px, vw, vh)
        uni(p, "u_c", sc.world_w, ts.H0, t - sc.born, float(sc.bseed % 997))
        uni(p, "u_d", sc.top, 1.0, 0.0, 0.0)
        if self.loose:
            f.glDrawArrays(GL_TRIANGLES, 0, self.parts_n)
        for i in range(5):
            p.disableAttributeArray(i)
        self.parts.release()
        p.release()
        f.glDisable(GL_BLEND)
        if self.vao.isCreated():
            self.vao.release()


FONT = {"T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
        "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
        "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001")}


def shape_points(scene):
    """The four constellations -> 4 lists of (x, y) in art px around the shape's centre:
    a star, a crescent moon, a car (the R35's outline) and the word TOKTO."""
    def dots(mask, pitch):
        ys, xs = np.nonzero(mask)
        return [((x - mask.shape[1] / 2.0) * pitch, (y - mask.shape[0] / 2.0) * pitch) for y, x in zip(ys, xs)]
    yy, xx = np.mgrid[0:21, 0:21]
    dx, dy = xx - 10.0, yy - 10.0
    th = np.abs((np.arctan2(dx, -dy) + math.pi / 5) % (2 * math.pi / 5) - math.pi / 5)
    R, r = 10.3, 4.3
    c, sn = math.cos(math.pi / 5), math.sin(math.pi / 5)
    star = np.hypot(dx, dy) <= r * sn * R / (r * sn * np.cos(th) + (R - r * c) * np.sin(th))
    yy, xx = np.mgrid[0:19, 0:19]
    moon = (np.hypot(xx - 9.0, yy - 9.0) <= 9.2) & (np.hypot(xx - 12.6, yy - 7.6) > 7.6)
    u, v, w, h = scene.R["car.r35.b"]
    a = scene.atlas[v:v + h, u:u + w, 3] > 0
    a = np.pad(a, ((0, h % 2), (0, w % 2)))
    car = a.reshape(a.shape[0] // 2, 2, a.shape[1] // 2, 2).any(axis=(1, 3))
    word = []
    for i, ch in enumerate("TOKTO"):
        for ry, row in enumerate(FONT[ch]):
            for rx, bit in enumerate(row):
                if bit == "1":
                    for ox, oy in ((0, 0), (3, 0), (0, 3), (3, 3)):
                        word.append(((i * 6 + rx) * 5 + ox - 72.0, ry * 5 + oy - 17.0))
    return [dots(star, 3), dots(moon, 3), dots(car, 3), word]


def particle_mesh(scene):
    """Static buffer of the loose blocks -> float32 (blocks * 6, 18): corner x, y, then kind,
    group, size, 0, then 4 random numbers, then the 4 shape targets (x, y each).
    Same numbers in every monitor's process (fixed seed)."""
    rs = np.random.RandomState(ts.SEED + 91)
    rows = []

    def add(kind, grp, n, size, t=None):
        a = np.zeros((n, 18), dtype=np.float32)
        a[:, 2], a[:, 3], a[:, 4] = kind, grp, size
        a[:, 6:10] = rs.rand(n, 4)
        a[:, 10:18] = -9999.0 if t is None else t
        rows.append(a)
    n = int(scene.world_w * 1.1)
    add(0, 0, n, np.where(rs.rand(n) < 0.4, 2.0, 1.0))
    for g in range(3):
        add(1, g, 110, np.where(rs.rand(110) < 0.7, 2.0, 1.0))
    n = 272
    shapes = shape_points(scene)
    for g in range(2):
        t = np.full((n, 8), -9999.0, dtype=np.float32)
        for i, pts in enumerate(shapes):
            pts = np.array(pts, dtype=np.float32)
            if len(pts) > n:
                pts = pts[np.sort(rs.choice(len(pts), n, replace=False))]
            idx = rs.permutation(n)[:len(pts)]
            t[idx, i * 2:i * 2 + 2] = np.round(pts)
        add(2, g, n, 2.0, t)
    cell = np.concatenate(rows)
    v = np.repeat(cell[:, None, :], 6, axis=1)
    v[:, :, 0:2] = np.array(((0, 0), (1, 0), (0, 1), (1, 0), (1, 1), (0, 1)), dtype=np.float32)
    return np.ascontiguousarray(v.reshape(-1, 18))


def block_mesh(world_w):
    """Static mesh of the whole world in 2x2 art-pixel cells -> float32 (cells * 6, 12):
    home x, y, corner x, y, 4 random numbers of the cell, 4 of its 8x8 art px chunk.
    Same numbers in every monitor's process (fixed seed, world coordinates)."""
    nx, ny = (int(world_w) + 1) // 2, ts.H0 // 2
    rs = np.random.RandomState(ts.SEED + 77)
    rnd = rs.rand(ny, nx, 4).astype(np.float32)
    grp = rs.rand(ny // 4 + 1, nx // 4 + 1, 4).astype(np.float32)
    cy, cx = np.mgrid[0:ny, 0:nx]
    cell = np.zeros((ny, nx, 12), dtype=np.float32)
    cell[..., 0], cell[..., 1] = cx * 2, cy * 2
    cell[..., 4:8] = rnd
    cell[..., 8:12] = grp[cy // 4, cx // 4]
    v = np.repeat(cell[:, :, None, :], 6, axis=2)
    v[:, :, :, 2:4] = np.array(((0, 0), (1, 0), (0, 1), (1, 0), (1, 1), (0, 1)), dtype=np.float32)
    return np.ascontiguousarray(v.reshape(-1, 12))


def make_scene(a, monitor, dev_w, dev_h):
    """-> (Scene, device px per art px, monitor refresh rate, the other monitors' Scenes)
    for a monitor name, or a stand-alone slice."""
    mons = []
    try:
        mons = json.loads(hypr("monitors", "-j") or "[]")
    except Exception:
        pass
    lay, world = ts.layout(mons) if mons else ({}, 0)
    me = lay.get(monitor)
    if a.window or me is None:
        px = max(1, int(round(dev_h / float(ts.ROWS))))
        me = dict(x=a.x, w=int(math.ceil(dev_w / px)), h=int(math.ceil(dev_h / px)), px=px)
        world = max(world, me["x"] + me["w"]) if a.x else me["w"]
    hz = 0.0
    for m in mons:
        if m.get("name") == monitor:
            hz = float(m.get("refreshRate") or 0)
    scene = ts.Scene(me["x"], me["w"], me["h"], world, a.scene, born=a.born)
    others = []
    if not a.window and monitor in lay:
        assets = (scene.atlas, scene.R, scene.M)
        others = [ts.Scene(v["x"], v["w"], v["h"], world, a.scene, assets, a.born) for n, v in lay.items() if n != monitor]
    return scene, me["px"], hz, others


class Saver(QOpenGLWindow):
    def __init__(self, a):
        super().__init__()
        self.args = a
        self.r = None
        self.started = time.monotonic()
        self.mouse0 = None
        self.quitting = False
        self.strikes = 0
        self.pending_leave = None      # set by signal handlers, acted on from the event loop
        self.vsync_driven = False
        self.clock = None              # smoothed scene clock (see frame_time)
        self.last_paint = 0.0
        self.last_tick = -1
        self.stats = dict(n=0, t0=None, busy=0.0, worst=0.0, late=0, last=None, logged=False)
        self.setTitle("Tokto JDM screensaver")
        self.setCursor(QCursor(Qt.BlankCursor))
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.tick)
        self.watch = QTimer(self)      # carries the signal flag and restarts a stalled frame loop
        self.watch.timeout.connect(self.watchdog)
        self.watch.start(50)
        self.focus_timer = QTimer(self)
        self.focus_timer.timeout.connect(self.check_focus)
        self.focus_timer.start(1000)
        self.frameSwapped.connect(self.swapped)

    # -- GL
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
        scene, px, hz, others = make_scene(self.args, self.args.monitor, self.width() * dpr, self.height() * dpr)
        self.r = Renderer(scene, px, others)
        if hz < 20:                                # unknown monitor (test window): ask Qt
            hz = self.screen().refreshRate() if self.screen() else 60.0
        # A 60 Hz monitor is paced by its own vsync (no beat between a timer and the display);
        # faster monitors are paced by a 60 Hz timer on the wall clock.
        self.vsync_driven = (not self.args.window) and 57.0 <= hz <= 62.5
        self.nominal = 1.0 / hz if self.vsync_driven else 1.0 / FPS
        log("start %s: %dx%d art px, %d device px per art px, %.0f Hz monitor, %s-paced at %d fps" % (
            self.args.monitor or "window", scene.w, scene.h, px, hz, "vsync" if self.vsync_driven else "timer", round(1 / self.nominal)))

    def frame_time(self):
        """Scene clock for this frame: steps of exactly one frame, gently locked to the wall
        clock. Uniform steps keep the scrolling even; the lock keeps the monitors together."""
        now = time.time() + self.args.offset
        if not self.vsync_driven:
            return round(now * FPS) / FPS          # timer ticks sit on shared wall-clock boundaries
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
        # Qt can deliver an expose/paint while the window has no usable GL context (seen at
        # startup and while sibling screensavers are being torn down). Touching GL objects
        # then segfaults inside Qt, so skip the frame; the next tick paints again.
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
            log("fps %s (%s): %.1f frames/s over %.1f s, %.2f ms of Python+GL per frame (worst %.1f ms), %d late frames" % (
                when, self.args.monitor or "window", s["n"] / (s["last"] - s["t0"]), s["last"] - s["t0"],
                s["busy"] / s["n"] * 1000, s["worst"] * 1000, s["late"]))

    # -- pacing
    def schedule(self):
        # wake up on the next wall-clock frame boundary: every monitor shows the same instants
        t = time.time() + self.args.offset
        nxt = (math.floor(t * FPS + 0.25) + 1) / FPS
        self.timer.start(max(1, int(round((nxt - t) * 1000))))

    def tick(self):
        if self.quitting or self.pending_leave:
            return
        n = round((time.time() + self.args.offset) * FPS)
        if self.isExposed() and not self.vsync_driven and n != self.last_tick:
            self.last_tick = n                     # one frame per wall-clock tick, never two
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

    # -- leaving
    def leave(self, why="?"):
        if self.quitting:
            return
        self.quitting = True
        self.log_stats("at exit")
        log("leave: %s (%s)" % (why, self.args.monitor or "window"))
        set_cursor_invisible(False)
        if not self.args.window:
            # take the other monitors' screensavers down too (same as the stock one)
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
        # The launcher walks the focus over every monitor while it opens the windows, so a
        # foreign window can hold the focus for a moment: wait for the launch to settle and
        # ask for two checks in a row before leaving.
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
    """Render through the real GPU path into a PNG, without showing any window (self-test)."""
    app = QGuiApplication(sys.argv[:1])
    ctx = QOpenGLContext()
    surf = QOffscreenSurface()
    surf.create()
    if not ctx.create() or not ctx.makeCurrent(surf):
        print("no GL context")
        return 1
    w, h = a.w or 1920, a.h or 1080
    scene, px, _, others = make_scene(a, a.monitor, w, h)
    r = Renderer(scene, px, others)
    fbo = QOpenGLFramebufferObject(QSize(w, h))
    fbo.bind()
    f = ctx.functions()
    t = (a.t if a.t is not None else time.time()) + a.offset
    if a.fx:                                       # bench and picture of one effect, half way through
        scene.force = dict(mode="fx", fx=a.fx, p=0.5, tt=2.0, seg=0, key=1)
        for o in others:
            o.force = scene.force
    out = fbo.handle()
    r.draw(f, t, w, h, out)
    f.glFinish()
    n = 600
    c0 = time.perf_counter()
    for i in range(n):
        r.draw(f, t + i / 60.0, w, h, out)
    f.glFinish()
    dt = (time.perf_counter() - c0) / n
    r.draw(f, t, w, h, out)
    img = fbo.toImage()
    fbo.release()
    img.save(a.offscreen)
    print("%s: %dx%d, px %d, %.2f ms per frame (Python + GL) -> %.0f%% of one core at 60 fps; GL %s" % (
        a.monitor or "slice", w, h, px, dt * 1000, dt * 60 * 100, ctx.format().version()))
    ctx.doneCurrent()
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--class", dest="cls", default=CLASS)
    ap.add_argument("--monitor", default="")
    ap.add_argument("--x", type=int, default=0, help="world offset in art px (test window only)")
    ap.add_argument("--w", type=int, default=0)
    ap.add_argument("--h", type=int, default=0)
    ap.add_argument("--scene", default=None, help="sunset | dusk | midnight | deep (default: they rotate)")
    ap.add_argument("--offset", type=float, default=0.0, help="seconds added to the clock (testing)")
    ap.add_argument("--t", type=float, default=None, help="fixed clock for --offscreen")
    ap.add_argument("--born", type=float, default=0.0, help="launch time (epoch seconds), the same for every monitor: "
                    "the build / fall apart / rebuild cycle and its random effects are counted from it")
    ap.add_argument("--fx", default=None, help="with --offscreen: bench this effect (pour, crumble, ...)")
    ap.add_argument("--window", action="store_true", help="plain test window: no fullscreen, no cursor hiding")
    ap.add_argument("--offscreen", default=None, metavar="PNG", help="GPU render to a PNG without any window")
    a = ap.parse_args()
    if not a.born:
        # no launcher: count from now (rounded, so windows started by hand together still agree)
        a.born = math.floor(time.time() / 4.0) * 4.0 if not (a.offscreen and a.t is not None) else 0.0
        if a.window:
            a.born = time.time() - 1.2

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
        # only raise a flag here: a handler can run in the middle of a paint, and leaving from
        # there is not safe. The watchdog timer (20 times a second) does the actual leaving.
        signal.signal(sig, lambda s, *_: setattr(win, "pending_leave", "signal %d" % s))
    if a.window:
        win.resize(a.w or 960, a.h or 540)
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
