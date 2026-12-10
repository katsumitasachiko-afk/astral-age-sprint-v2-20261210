"""ASTRAL AGE — Dawn of the Vesperglass Moth.

Original procedural paintings, geometric lettering and synthesized sound.
The production canvas is 1080 x 1920, 24 fps, eight sustained 7.5-second shots.
No downloaded assets, fonts, models, network calls or sampling-time branches.

Adapted from our first Astral Age renderer's streaming/gradient/audio machinery;
the creature, mask, poses, materials, paintings and eight-shot staging are new.
The sandbox runs main.py, never this offline production program.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import threading
import time
import wave

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "_render"
SEED = 739411
ART_VERSION = "vesper-02"
FPS = 24
SHOT_SECONDS = 7.5
SHOT_FRAMES = 180
DURATION = 60
TAU = math.tau
CYAN = (125, 244, 249)
MAGENTA = (244, 114, 202)
PEARL = (239, 245, 250)
GOLD = (255, 218, 156)


def tint(color, gain):
    return tuple(max(0, min(255, round(c * gain))) for c in color)


def curve(points, steps=10, closed=False):
    """Hand-shaped Catmull-Rom contours instead of angular polygon silhouettes."""
    a = list(points)
    source = [a[-1]] + a + [a[0], a[1]] if closed else [a[0]] + a + [a[-1]]
    result = []
    for i in range(1, len(source) - 2):
        p0, p1, p2, p3 = (np.array(source[j], dtype=float) for j in range(i-1, i+3))
        for u in np.linspace(0, 1, steps, endpoint=False):
            q = .5 * ((2*p1) + (-p0+p2)*u + (2*p0-5*p1+4*p2-p3)*u*u
                      + (-p0+3*p1-3*p2+p3)*u*u*u)
            result.append(tuple(q))
    result.append(a[0] if closed else a[-1])
    return result


def ellipse(cx, cy, rx, ry, rotation=0, start=0, end=TAU, count=140):
    c, s = math.cos(rotation), math.sin(rotation)
    return [(cx + rx*math.cos(a)*c - ry*math.sin(a)*s,
             cy + rx*math.cos(a)*s + ry*math.sin(a)*c)
            for a in np.linspace(start, end, count)]


class Paint:
    """Reference coordinates are always 1080 x 1920; work locally for materials."""

    def __init__(self, width, image=None):
        self.w, self.h, self.s = width, width*16//9, width/1080
        self.im = image if image is not None else Image.new("RGB", (self.w, self.h))
        self.draw = ImageDraw.Draw(self.im)

    def points(self, points):
        return [(round(x*self.s), round(y*self.s)) for x, y in points]

    def line(self, points, color, width=2):
        self.draw.line(self.points(points), fill=color, width=max(1, round(width*self.s)), joint="curve")

    def poly(self, points, color, outline=None, width=1):
        self.draw.polygon(self.points(points), fill=color)
        if outline:
            self.line(list(points) + [points[0]], outline, width)

    def oval(self, box, fill=None, outline=None, width=1):
        self.draw.ellipse(tuple(round(v*self.s) for v in box), fill=fill,
                          outline=outline, width=max(1, round(width*self.s)))

    def glow(self, painter, radius=18, gain=.65):
        small = Paint(max(4, self.w//4))
        painter(small)
        light = small.im.filter(ImageFilter.GaussianBlur(max(.5, radius*self.s/4)))
        if gain != 1:
            light = light.point(lambda v: min(255, round(v*gain)))
        self.im = ImageChops.add(self.im, light.resize(self.im.size, Image.Resampling.BILINEAR))
        self.draw = ImageDraw.Draw(self.im)

    def aura(self, x, y, rx, ry, color, strength=.55):
        box = (max(0, round((x-rx)*self.s)), max(0, round((y-ry)*self.s)),
               min(self.w, round((x+rx)*self.s)), min(self.h, round((y+ry)*self.s)))
        w, h = box[2]-box[0], box[3]-box[1]
        if w < 1 or h < 1:
            return
        xx = (np.arange(box[0], box[2], dtype=np.float32)/self.s-x)/rx
        yy = (np.arange(box[1], box[3], dtype=np.float32)/self.s-y)/ry
        alpha = np.exp(-4*(xx[None, :]**2+yy[:, None]**2))*np.float32(strength)
        light = Image.fromarray(np.clip(alpha[:, :, None]*np.array(color, dtype=np.float32), 0, 255).astype(np.uint8))
        self.im.paste(ImageChops.add(self.im.crop(box), light), box)
        self.draw = ImageDraw.Draw(self.im)

    def material(self, points, colors, vertical=False, texture=.0, phase=0, edge=None):
        """Soft reflected bands and fine woven/ridged variation inside a contour."""
        pts = self.points(points)
        left, top = max(0, min(x for x, _ in pts)), max(0, min(y for _, y in pts))
        right = min(self.w, max(x for x, _ in pts)+1)
        bottom = min(self.h, max(y for _, y in pts)+1)
        if right <= left or bottom <= top:
            return
        w, h = right-left, bottom-top
        mask = Image.new("L", (w, h))
        ImageDraw.Draw(mask).polygon([(x-left, y-top) for x, y in pts], fill=255)
        n = h if vertical else w
        position = np.linspace(0, 1, n, dtype=np.float32)
        row = np.stack([np.interp(position, np.linspace(0, 1, len(colors)),
                                  [c[k] for c in colors]) for k in range(3)], axis=-1).astype(np.float32)
        if texture:
            # Material-local deterministic shimmer; no frame-wise random flicker.
            ww, hh = max(2, w//2), max(2, h//2)
            xx = np.linspace(0, 1, ww, dtype=np.float32)[None, :]
            yy = np.linspace(0, 1, hh, dtype=np.float32)[:, None]
            weave = (np.sin(xx*38 + yy*7 + phase)*2.0 + np.sin(yy*113+xx*18)*.65
                     + np.cos(xx*119-yy*34)*.45)*texture
            grad = Image.fromarray(np.clip(row[:, None] if vertical else row[None], 0, 255).astype(np.uint8))
            rgb = np.asarray(grad.resize((ww, hh), Image.Resampling.BILINEAR), dtype=np.float32).copy()
            rgb += weave[:, :, None]
            image = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((w, h), Image.Resampling.BICUBIC)
        else:
            image = Image.fromarray(np.clip(row[:, None] if vertical else row[None], 0, 255).astype(np.uint8)).resize((w, h))
        self.im.paste(image, (left, top), mask)
        if edge:
            self.line(list(points)+[points[0]], edge, 2)

    def chrome(self, points, color=(124, 197, 221), vertical=False):
        self.material(points, [tint(color, .1), tint(color, .45), PEARL,
                               tint(color, .38), (18, 27, 49), tint(color, .72), tint(color, .16)],
                      vertical, texture=.45, edge=tint(color, .8))


def noise(rng, width, height, scales=((3, .26), (7, .25), (16, .22), (38, .15), (89, .08), (190, .04))):
    result = np.zeros((height, width), dtype=np.float32)
    for n, weight in scales:
        tiny = rng.integers(0, 256, (n*2, n), dtype=np.uint8)
        large = Image.fromarray(tiny).resize((width, height), Image.Resampling.BICUBIC)
        result += np.asarray(large, dtype=np.float32)*np.float32(weight/255)
    return result


def nebula(width, scene):
    """Three turbulent cloud banks, absorption lanes, broad light, very fine grain."""
    w, h = width//2, width*8//9
    rng = np.random.default_rng(SEED+scene*173)
    x = np.linspace(-1, 1, w, dtype=np.float32)[None, :]
    y = np.linspace(-1, 1, h, dtype=np.float32)[:, None]
    n, m, q = noise(rng, w, h), noise(rng, w, h), noise(rng, w, h)
    curve1 = -.42 + .32*np.sin(x*2.5+scene*.19) + .18*x
    d = y-curve1-(n-.5)*.72
    billow = np.exp(-(d/(.13+.4*m))**2)*np.clip((n-.26)*2.5, 0, 1)
    ridge = np.exp(-((d+.055)/(.035+.12*q))**2)*np.clip((m-.39)*4, 0, 1)
    bank = np.exp(-((y+.1+.68*x+(m-.5)*.6)/.33)**2)*(q*.9+.15)
    wisps = np.clip((q-.30)*2.0, 0, 1)*np.exp(-((y-.45+.45*x)/.6)**2)
    curl = np.exp(-((x-.5)**2/.7+(y+.55)**2/.27))
    filaments = np.sin(d*65+n*13)*billow*2.8
    if scene >= 5:
        cloud_color = (175, 126, 130) if scene != 6 else (115, 134, 157)
        bank_color, base = (43, 124, 131), (14, 21, 45)
        warmth = np.exp(-((x-.32)**2/.8+(y+.32)**2/.5))
    else:
        cloud_color = (147, 56, 161) if scene != 4 else (177, 54, 110)
        bank_color, base = (26, 98, 115), (9, 11, 29)
        warmth = np.zeros_like(billow)
    rgb = np.empty((h, w, 3), dtype=np.float32)
    for k in range(3):
        rgb[:, :, k] = (base[k]+billow*cloud_color[k]+bank*bank_color[k]+wisps*(43, 26, 74)[k]
                         + curl*(38, 49, 71)[k]+warmth*(48, 31, 11)[k]-ridge*(42, 31, 44)[k]+filaments)
    # Absorption prevents the layered airbrush from becoming uniform luminous fog.
    absorption = np.clip((.51-m)*3, 0, .38)*np.exp(-((d-.12)/.16)**2)
    rgb *= (1-absorption[:, :, None])
    rgb += rng.normal(0, .60, (h, w, 1)).astype(np.float32)
    rgb *= np.clip(1.07-.13*x*x-.11*y*y, .73, 1)[:, :, None]
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize(
        (width, width*16//9), Image.Resampling.LANCZOS)


def star(p, x, y, r=3, color=PEARL):
    p.oval((x-r*.36, y-r*.36, x+r*.36, y+r*.36), fill=color)
    if r >= 3.8:
        p.line([(x-r*1.7, y), (x+r*1.7, y)], tint(color, .85), 1.3)
        p.line([(x, y-r*2.4), (x, y+r*2.4)], color, 1.4)


def stars(p, scene):
    rng = np.random.default_rng(SEED+scene*19)
    for _ in range(460):
        x, y = rng.uniform(15, 1065), rng.uniform(20, 1830)
        r = rng.choice([.8, 1.3, 1.8, 2.8, 4.1], p=[.23, .35, .27, .13, .02])
        brightness = rng.uniform(.35, .83)
        star(p, x, y, r, tint(PEARL, brightness))


def planet(p, x=740, y=500, radius=265, dawn=False):
    rot = -.32
    ring_color = GOLD if dawn else (136, 170, 218)
    for k in range(16):
        p.line(ellipse(x, y, radius*(1.37+k*.027), radius*(.29+k*.0055), rot),
               tint(ring_color, .32+k*.025), 2)
    r = round(radius*p.s)
    yy, xx = np.mgrid[-r:r, -r:r].astype(np.float32)/r
    rr = xx*xx+yy*yy
    z = np.sqrt(np.maximum(0, 1-rr))
    light = np.clip(.25-.48*xx-.40*yy+.61*z, .055, 1)
    clouds = .5+.5*np.sin(yy*22+np.sin(xx*5+yy*7)*1.4)
    fine = np.sin(yy*79+xx*6)*2
    rgb = np.empty((r*2, r*2, 3), dtype=np.uint8)
    for k, (base, stripe) in enumerate(((170, 48), (103 if dawn else 65, 58), (171, 54))):
        limb = np.exp(-((np.sqrt(rr)-.98)/.018)**2)
        channel = (base+stripe*clouds+fine)*light+limb*(110, 191, 219)[k]
        rgb[:, :, k] = np.clip(channel, 0, 255)
    mask = Image.fromarray((np.clip((1-rr)*r, 0, 1)*255).astype(np.uint8))
    p.im.paste(Image.fromarray(rgb), (round(x*p.s)-r, round(y*p.s)-r), mask)
    p.draw = ImageDraw.Draw(p.im)
    for k in range(17):
        p.line(ellipse(x, y, radius*(1.37+k*.027), radius*(.29+k*.0055), rot, 0, math.pi),
               tint(ring_color, .65+k*.017), 2.3)


def haze(p, y, depth=160, color=(91, 124, 166), seed=0, strength=.3):
    """A separate cloud bank can occlude terrain, making foreground/midground depth."""
    w, h = max(2, p.w//3), max(2, round(depth*3*p.s/3))
    rng = np.random.default_rng(SEED+seed)
    xx = np.linspace(0, TAU, w, dtype=np.float32)[None, :]
    yy = np.linspace(-1.5, 1.5, h, dtype=np.float32)[:, None]
    field = noise(rng, w, h, ((4, .6), (13, .3), (40, .1)))
    alpha = np.clip(np.exp(-((yy-.21*np.sin(xx*1.6)-.5*(field-.5))/.47)**2)
                    *field*strength*255, 0, 255).astype(np.uint8)
    mist = Image.new("RGB", (w, h), color).resize((p.w, h*3), Image.Resampling.BILINEAR)
    mask = Image.fromarray(alpha).resize(mist.size, Image.Resampling.BILINEAR)
    p.im.paste(mist, (0, round((y-depth*1.5)*p.s)), mask)


def landscape(p, dawn=False):
    for layer in range(3):
        contour = [(x, 1390+layer*102-90*math.sin(x*.004+layer*.8)-38*math.sin(x*.012+layer))
                   for x in range(-40, 1130, 12)]
        col = [(38, 48, 79), (22, 36, 62), (13, 22, 43)][layer]
        p.material(contour+[(1130, 1920), (-40, 1920)], [col, tint(col, 1.6), col], True, .9)
        p.line(contour, (78, 112, 143) if dawn else (69, 79, 122), 2)
    haze(p, 1480, 140, (104, 150, 166) if dawn else (97, 104, 160), 31, .48)
    rim = [(x, 1695+((x-490)/700)**2*92+16*math.sin(x*.008)) for x in range(-20, 1100, 10)]
    p.chrome(rim+[(1100, 1940), (-20, 1940)], (157, 164, 189) if dawn else (128, 126, 181), True)
    p.line(rim, GOLD if dawn else CYAN, 3)
    for k in range(9):
        p.line([(x, y+18+k*25) for x, y in rim], (76+k*3, 84+k*4, 117+k*4), 1.2)


def crystal(p, x, foot, height, width, color=CYAN, lean=0):
    tip, left, right = (x+lean, foot-height), (x-width*.53, foot-height*.65), (x+width*.5, foot-height*.69)
    base, split = (x-width*.11, foot), (x+width*.08, foot-height*.59)
    p.material([tip, left, base, split], [tint(color, .07), tint(color, .35), tint(color, .12)], texture=1.1)
    p.material([tip, split, base, (x+width*.32, foot-20), right],
               [tint(color, .14), tint(color, .66), tint(color, .18)], texture=1.0)
    p.line([base, left, tip, right, (x+width*.32, foot-20)], tint(color, .8), 2.6)
    p.line([tip, split, base], PEARL, 2)
    p.line([left, split, right], tint(color, .72), 1.7)
    star(p, tip[0], tip[1], 3.9, color)


# Each wing is a single lobed glass membrane, with six broad, sparse panels.
# This one template is transformed, never redrawn with different proportions.
WING_EDGE = [(-.025, -.12), (-.17, -.29), (-.36, -.43), (-.48, -.42),
             (-.50, -.31), (-.455, -.12), (-.43, .08), (-.34, .30),
             (-.235, .355), (-.13, .275), (-.055, .13), (-.025, -.02)]
WING_PANELS = [
    [(-.04, -.09), (-.17, -.27), (-.355, -.40), (-.32, -.20)],
    [(-.17, -.27), (-.355, -.40), (-.47, -.39), (-.455, -.23), (-.32, -.20)],
    [(-.04, -.07), (-.32, -.20), (-.455, -.23), (-.43, -.05), (-.22, .015)],
    [(-.045, -.025), (-.22, .015), (-.43, -.05), (-.405, .105), (-.265, .14)],
    [(-.04, .02), (-.265, .14), (-.405, .105), (-.325, .28), (-.23, .325), (-.16, .24)],
    [(-.04, .05), (-.16, .24), (-.23, .325), (-.135, .265), (-.066, .13)],
]


def moth(p, x, y, span, rotation=0, fold=1, warm=False, shadow=False):
    c, s = math.cos(rotation), math.sin(rotation)
    def pt(u, v):
        u *= fold
        return x+span*(u*c-v*s), y+span*(u*s+v*c)
    def pts(path, side):
        return [pt(u*side, v) for u, v in path]
    for side in (1, -1):
        edge = pts(curve(WING_EDGE, 12, True), side)
        if shadow:
            p.material(edge, [(14, 21, 43), (28, 33, 64), (13, 17, 34)], texture=.6)
            # Keep the opening silhouette dark, but give the glass membrane a readable rim.
            p.glow(lambda g: g.line(edge, (73, 157, 190), 10), 24, .62)
            p.line(edge, (72, 125, 157), 3.2)
            p.line(pts(curve([(-.04, -.10), (-.19, -.28), (-.36, -.40), (-.47, -.38)], 10), side),
                   (113, 108, 164), 2.2)
            continue
        p.material(edge, [(12, 30, 51), (62, 108, 132), (24, 45, 77), (81, 65, 111), (15, 27, 49)], texture=1.6)
        for i, panel in enumerate(WING_PANELS):
            color = [(97, 178, 183), (146, 119, 180), (72, 155, 169),
                     (139, 121, 178), (64, 138, 158), (143, 165, 174)][i]
            if warm:
                color = [(174, 184, 164), (214, 162, 161), (100, 180, 173),
                         (197, 158, 154), (98, 161, 163), (208, 190, 152)][i]
            poly = pts(panel, side)
            p.material(poly, [tint(color, .16), tint(color, .72), tint(color, .30), tint(color, .9)], texture=1.4, phase=i)
            p.line(poly+[poly[0]], (150, 205, 205) if warm else (114, 183, 202), 2.9)
        p.line(edge, (21, 29, 48), 10)
        p.line(edge, (199, 222, 211) if warm else (158, 212, 224), 3.7)
        p.line(pts(curve([(-.045, -.11), (-.20, -.28), (-.36, -.41), (-.47, -.39)]), side), PEARL, 3)
        # Large open lozenge is legible at sheet size; no dense decorative mesh.
        lozenge = [(-.30, -.115), (-.355, -.035), (-.30, .045), (-.25, -.028), (-.30, -.115)]
        p.line(pts(lozenge, side), GOLD if warm else CYAN, 6)
        p.line(pts([(-.30, -.085), (-.325, -.034), (-.30, .015)], side), PEARL, 2)
        for u, v in ((-.43, -.30), (-.345, .235), (-.155, .20)):
            xx, yy = pt(u*side, v)
            star(p, xx, yy, max(2.7, span*.004), GOLD if warm else CYAN)
    body = curve([(-.018, -.13), (-.045, -.055), (-.035, .09), (0, .18),
                  (.035, .09), (.045, -.055), (.018, -.13)], 10, True)
    p.material([pt(u, v) for u, v in body], [(20, 28, 45), (105, 150, 161),
               (246, 220, 163) if warm else (168, 215, 215), (32, 55, 72)], texture=1.2)
    p.line([pt(u, v) for u, v in body], PEARL if not shadow else (45, 55, 80), 2.6)
    if not shadow:
        seed = [pt(0, -.075), pt(.023, .015), pt(0, .12), pt(-.023, .015)]
        p.poly(seed, GOLD if warm else CYAN, PEARL, 2)
        for side in (-1, 1):
            antenna = curve([(side*.012, -.125), (side*.035, -.19),
                             (side*.068, -.224), (side*.079, -.205)], 12)
            p.line([pt(u, v) for u, v in antenna], GOLD if warm else CYAN, 2.7)
        p.aura(x, y+span*.01, span*.10, span*.16, GOLD if warm else CYAN, .32)


def diamond(p, x, y, r, color=CYAN):
    a = [(x, y-r), (x+r*.7, y), (x, y+r), (x-r*.7, y)]
    p.material(a, [tint(color, .36), PEARL, tint(color, .6)], texture=.35)
    p.line(a+[a[0]], color, 2.5)
    p.poly([(x, y-r*.47), (x+r*.29, y), (x, y+r*.47), (x-r*.29, y)], tint(color, .34))


def gauntlet(p, x, y, scale=1, mirror=False, upward=False):
    """A cupped glove with a clear palm, thumb and four articulated fingers."""
    def pt(u, v):
        return x+u*scale*(-1 if mirror else 1), y+v*scale
    def path(a):
        return [pt(u, v) for u, v in a]
    palm = curve([(-57, 11), (-39, -16), (-14, -26), (24, -15), (53, 16),
                  (35, 48), (-10, 57), (-47, 36)], 8, True)
    p.material(path(palm), [(48, 61, 88), (157, 178, 191), (73, 98, 124)], texture=.6)
    p.line(path(palm), (178, 218, 228), 2.8*scale)
    for k, (start, end) in enumerate(((20, 54), (1, 34), (-19, 13), (-37, -10))):
        pts = curve([(start, 10+k*4), (end+12, -3-k*3), (end+19, -25-k*3),
                     (end+10, -38-k*2)], 6)
        p.line(path(pts), (25, 39, 60), 15*scale)
        p.line(path(pts), (158+k*8, 188+k*6, 202+k*6), 9*scale)
        q = path([(end+12, -12-k*3), (end+20, -15-k*3)])
        p.line(q, (61, 103, 128), 2*scale)
    thumb = curve([(-43, 29), (-65, 9), (-66, -12), (-49, -26), (-31, -24)], 7)
    p.line(path(thumb), (35, 48, 68), 21*scale)
    p.line(path(thumb), (177, 198, 208), 13*scale)
    p.line(path([(-37, 40), (5, 48), (35, 31)]), CYAN, 2.5*scale)


def nacre(p, x, foot, height, pose="cup", back=False, rim=False):
    """Shared hood, split chromatic seams, diamond clasp and ring staff."""
    top = foot-height
    def pt(u, v):
        return x+u*height, top+v*height
    def pts(a):
        return [pt(u, v) for u, v in a]
    def smooth(a):
        return pts(curve(a, 10, True))
    h = height
    if pose != "portrait":
        p.oval((x-h*.24, foot-12, x+h*.30, foot+30), fill=(8, 13, 28))
        for u in (-.065, .075):
            p.chrome(pts([(u-.04, .9), (u+.025, .9), (u+.045, 1.0), (u-.065, 1.0)]), (111, 153, 178), True)
    cloak = smooth([(-.12, .24), (-.205, .30), (-.213, .47), (-.27, .73),
                    (-.32, .95), (-.20, .974), (-.07, .946), (.065, .98),
                    (.20, .95), (.30, .97), (.235, .70), (.18, .34), (.09, .25)])
    p.material(cloak, [(9, 18, 36), (44, 69, 94), (26, 38, 69),
                      (58, 38, 83), (17, 22, 48)], texture=1.8, edge=(91, 133, 160))
    left = smooth([(-.12, .28), (-.19, .34), (-.18, .52), (-.26, .92),
                   (-.19, .947), (-.10, .64), (-.065, .35)])
    p.material(left, [(30, 53, 80), (73, 100, 125), (21, 40, 69)], texture=1.4)
    panel = smooth([(.065, .30), (.145, .34), (.105, .51), (.24, .937),
                    (.15, .947), (.04, .64)])
    p.material(panel, [(46, 23, 64), (166, 56, 123), (78, 33, 89), (197, 79, 148)], texture=1.4)
    for i, fold in enumerate([
        [(-.14, .40), (-.15, .63), (-.23, .92)], [(-.07, .36), (-.06, .67), (-.10, .93)],
        [(-.015, .45), (.007, .70), (.055, .95)], [(.11, .49), (.14, .70), (.205, .93)]
    ]):
        p.line(pts(curve(fold, 20)), (70+i*9, 87-i*5, 121), max(1.8, h*.0022))
        p.line(pts(curve([(u+.007, v) for u, v in fold], 20)), (17, 25, 49), max(2, h*.004))
    seam = pts(curve([(-.115, .27), (-.202, .34), (-.204, .51), (-.295, .94), (-.20, .963)], 18))
    p.glow(lambda g: g.line(seam, (61, 149, 169), h*.009), 14, .65)
    p.line(seam, CYAN, h*.0036)
    p.line(pts(curve([(.075, .31), (.066, .53), (.174, .943)], 20)), MAGENTA, h*.0035)
    p.line(pts(curve([(-.27, .948), (-.19, .963), (-.07, .935), (.065, .969), (.20, .939)], 14)), (133, 166, 185), h*.002)
    # Sparse woven chevrons run with the cloth, never over the face.
    for i in range(8):
        v = .47+i*.049
        u = -.152-(v-.47)*.18
        p.line(pts([(u-.008, v), (u+.008, v+.007), (u+.023, v-.005)]), (88, 153, 173), h*.0016)
    hood = smooth([(0, -.005), (-.104, .044), (-.151, .144), (-.124, .248),
                   (-.026, .292), (.099, .251), (.144, .149), (.103, .049)])
    p.material(hood, [(31, 47, 72), (85, 111, 131), (33, 45, 77), (15, 22, 48)], texture=1.7, edge=(139, 184, 204))
    p.line(pts(curve([(-.005, .008), (-.073, .09), (-.105, .18), (-.064, .264)], 18)), CYAN, h*.0035)
    p.line(pts(curve([(.033, .025), (.104, .099), (.11, .192)], 18)), (191, 132, 189), h*.0028)
    if not back:
        aperture = smooth([(.015, .066), (-.066, .123), (-.070, .211), (.010, .262),
                           (.091, .210), (.100, .132)])
        p.poly(aperture, (6, 14, 31), (106, 148, 178), h*.003)
        # A nonhuman folded-glass mask: no skin, eyes or human likeness.
        face = pts([(.021, .095), (-.035, .139), (-.040, .203), (.015, .241), (.063, .19), (.067, .132)])
        p.material(face, [(31, 53, 76), (123, 155, 166), (40, 66, 91), (13, 28, 50)], texture=.5)
        p.line(pts([(.021, .096), (.008, .166), (.015, .241)]), (175, 201, 209), h*.0024)
        p.line(pts([(-.045, .161), (-.013, .175), (.006, .154)]), CYAN, h*.005)
        p.line(pts([(.027, .154), (.056, .143)]), CYAN, h*.0039)
        p.line(pts([(-.011, .211), (.012, .220), (.041, .199)]), MAGENTA, h*.003)
    cx, cy = pt(-.005, .318)
    diamond(p, cx, cy, h*.027, CYAN)
    if rim:
        cloak_rim = pts(curve([(-.12, .24), (-.205, .30), (-.213, .47), (-.27, .73),
                               (-.32, .95), (-.20, .974), (-.07, .946), (.065, .98),
                               (.20, .95), (.30, .97), (.235, .70), (.18, .34), (.09, .25)], 14, True))
        hood_rim = pts(curve([(0, -.005), (-.104, .044), (-.151, .144), (-.124, .248),
                              (-.026, .292), (.099, .251), (.144, .149), (.103, .049)], 14, True))
        def draw_rim(g):
            g.line(cloak_rim, (72, 184, 208), max(7, h*.011))
            g.line(hood_rim, (113, 203, 216), max(6, h*.009))
        p.glow(draw_rim, 24, .72)
        p.line(cloak_rim, (143, 216, 224), max(2, h*.0042))
        p.line(hood_rim, (185, 229, 229), max(2, h*.0035))
    if pose == "portrait":
        return
    if pose == "cast":
        arm = smooth([(.12, .30), (.22, .285), (.30, .10), (.356, .11), (.32, .37), (.21, .47), (.14, .41)])
        p.material(arm, [(18, 29, 54), (73, 91, 120), (36, 39, 75)], texture=1)
        p.line(pts([(.177, .32), (.235, .35), (.32, .12)]), CYAN, h*.003)
        sx, sy = pt(.338, .115)
        gauntlet(p, sx, sy, h/1100, mirror=True)
        staff_top, staff_foot = pt(.39, -.115), pt(.18, .98)
    else:
        # Sleeve under the cupped, foreground glove.
        arm = smooth([(.13, .33), (.20, .40), (.29, .418), (.31, .48),
                      (.215, .535), (.12, .46), (.078, .37)])
        p.material(arm, [(27, 39, 69), (74, 91, 120), (36, 34, 70)], texture=1.1)
        p.line(pts([(.145, .368), (.19, .455), (.28, .455)]), (143, 184, 203), h*.003)
        gx, gy = pt(.27, .425)
        gauntlet(p, gx, gy, h/1050, mirror=False)
        staff_top, staff_foot = pt(-.24, .23), pt(-.22, .985)
        p.line(pts([(-.15, .35), (-.25, .43), (-.25, .50)]), (96, 119, 147), h*.035)
        p.oval((x-.265*h, top+.44*h, x-.215*h, top+.49*h), fill=(146, 173, 187), outline=CYAN, width=h*.002)
    p.line([staff_top, staff_foot], (39, 55, 79), h*.012)
    p.line([staff_top, staff_foot], (174, 200, 209), h*.005)
    tx, ty = staff_top
    p.glow(lambda g: g.oval((tx-h*.034, ty-h*.034, tx+h*.034, ty+h*.034), outline=CYAN, width=h*.009), 16, .8)
    p.oval((tx-h*.031, ty-h*.031, tx+h*.031, ty+h*.031), fill=(18, 34, 55), outline=PEARL, width=h*.004)
    diamond(p, tx, ty, h*.014, CYAN)


def star_shard(p, x, y, r=90, healed=False, dim=False):
    color = GOLD if healed else CYAN
    p.aura(x, y, r*2.4, r*2.8, color, .42 if not dim else .15)
    outline = [(0, -1), (.19, -.32), (.68, -.48), (.43, -.02), (.79, .35),
               (.23, .30), (0, 1), (-.22, .35), (-.63, .44), (-.40, -.05), (-.69, -.44), (-.19, -.30)]
    pts = [(x+u*r, y+v*r) for u, v in outline]
    p.material(pts, [(50, 91, 115) if dim else tint(color, .49), PEARL, tint(color, .65)], texture=.4)
    p.line(pts+[pts[0]], PEARL if not dim else (145, 185, 195), 2.6)
    p.line([(x, y-r), (x-r*.10, y), (x, y+r)], color, 3)
    if not healed:
        p.line([(x-r*.47, y-r*.25), (x+r*.06, y-r*.08), (x-r*.14, y+r*.11),
                (x+r*.39, y+r*.31)], (12, 30, 54), 9)
        p.line([(x-r*.45, y-r*.28), (x+r*.06, y-r*.10), (x-r*.14, y+r*.09)], MAGENTA, 2)
        p.poly([(x+r*.75, y-r*.62), (x+r*.91, y-r*.43), (x+r*.69, y-r*.36)], (184, 220, 227), MAGENTA, 2)
    else:
        star(p, x, y, r*.11, PEARL)


GLYPHS = {
    "A": [[(0, 1), (.48, 0), (.55, 0), (1, 1)], [(.22, .60), (.78, .60)]],
    "B": [[(0, 1), (0, 0), (.7, 0), (1, .15), (1, .35), (.7, .5), (0, .5)],
          [(.7, .5), (1, .65), (1, .85), (.7, 1), (0, 1)]],
    "C": [[(1, .12), (.78, 0), (.20, 0), (0, .20), (0, .8), (.20, 1), (.8, 1), (1, .88)]],
    "D": [[(0, 1), (0, 0), (.64, 0), (1, .24), (1, .76), (.64, 1), (0, 1)]],
    "E": [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, .5), (.82, .5)]],
    "G": [[(1, .16), (.78, 0), (.2, 0), (0, .2), (0, .8), (.2, 1), (1, 1), (1, .55), (.58, .55)]],
    "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, .5), (1, .5)]],
    "I": [[(.14, 0), (.86, 0)], [(.5, 0), (.5, 1)], [(.14, 1), (.86, 1)]],
    "K": [[(0, 0), (0, 1)], [(1, 0), (0, .56), (1, 1)]],
    "L": [[(0, 0), (0, 1), (1, 1)]],
    "M": [[(0, 1), (0, 0), (.5, .58), (1, 0), (1, 1)]],
    "N": [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    "O": [[(.2, 0), (.8, 0), (1, .2), (1, .8), (.8, 1), (.2, 1), (0, .8), (0, .2), (.2, 0)]],
    "R": [[(0, 1), (0, 0), (.72, 0), (1, .18), (1, .36), (.72, .52), (0, .52)], [(.5, .52), (1, 1)]],
    "S": [[(1, .10), (.80, 0), (.18, 0), (0, .18), (0, .38), (.18, .5), (.80, .5), (1, .65), (1, .83), (.82, 1), (.16, 1), (0, .90)]],
    "T": [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]],
    "U": [[(0, 0), (0, .80), (.2, 1), (.8, 1), (1, .80), (1, 0)]],
    "W": [[(0, 0), (.19, 1), (.50, .45), (.81, 1), (1, 0)]],
}


def lettering(p, text, y=160, height=53, max_width=890, small=False):
    """All letter outlines are original paths; no font file is ever loaded."""
    units = sum(.55 if c == " " else 1.34 for c in text)-.34
    cw = min(height*.66, max_width/units)
    ch = height
    total = units*cw
    x = (1080-total)/2
    paths = []
    for letter in text:
        if letter == " ":
            x += cw*.55
            continue
        for path in GLYPHS[letter]:
            paths.append([(x+u*cw, y+v*ch) for u, v in path])
        x += cw*1.34
    # Thin translucent dark backing holds the words against variable cloud detail.
    mask = Image.new("L", p.im.size)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle((round((540-total/2-34)*p.s), round((y-23)*p.s),
                         round((540+total/2+34)*p.s), round((y+ch+24)*p.s)),
                        radius=round(9*p.s), fill=148 if small else 178)
    p.im.paste((7, 14, 31), (0, 0), mask)
    p.draw = ImageDraw.Draw(p.im)
    for path in paths:
        p.line(path, (10, 19, 36), 11)
        p.line(path, (226, 239, 243), 5.7 if small else 6.5)
    p.line([(540-total/2, y+ch+35), (540-total/2+73, y+ch+35)], CYAN, 2)
    p.line([(540+total/2-73, y+ch+35), (540+total/2, y+ch+35)], MAGENTA, 2)


def disc(p):
    center = (540, 1010)
    outer = ellipse(*center, 492, 520, -.18)
    p.chrome(outer, (144, 169, 195))
    inner = ellipse(*center, 452, 478, -.18)
    p.material(inner, [(24, 55, 86), (93, 119, 151), (39, 83, 119), (98, 78, 139), (26, 53, 88)], texture=2.0, phase=.7)
    # A mirror should carry the sky, rather than read as a second black void.
    reflection = Image.blend(p.im, nebula(p.w, 2), .48)
    mirror_mask = Image.new("L", p.im.size)
    ImageDraw.Draw(mirror_mask).polygon(p.points(inner), fill=174)
    p.im.paste(reflection, (0, 0), mirror_mask)
    p.draw = ImageDraw.Draw(p.im)
    ribbons = [
        (curve([(190, 785), (368, 705), (596, 760), (862, 688)], 18), (107, 194, 211)),
        (curve([(166, 1090), (358, 1160), (615, 1100), (892, 1194)], 18), (182, 108, 194)),
        (curve([(270, 1362), (474, 1292), (720, 1362), (866, 1288)], 18), (95, 166, 199)),
    ]
    def reflection_glow(g):
        for path, color in ribbons:
            g.line(path, color, 17)
    p.glow(reflection_glow, 34, .55)
    for path, color in ribbons:
        p.line(path, tint(color, .82), 4.5)
    p.line(ellipse(*center, 459, 486, -.18), (184, 222, 228), 3.2)
    p.aura(460, 880, 450, 430, (85, 127, 149), .35)
    # A darker reflected shard adds depth without taking over the brighter sky layers.
    p.poly(curve([(587, 1080), (665, 1110), (749, 1260), (691, 1340),
                  (617, 1220), (570, 1140)], 9, True), (38, 62, 89))
    for i in range(28):
        a = i*TAU/28
        p.line([(540+470*math.cos(a), 1010+498*math.sin(a)),
                (540+485*math.cos(a), 1010+511*math.sin(a))], (111, 170, 188), 3)


def broken_sigil(p, t):
    segments = []
    inner_segments = []
    nodes = []
    for k in range(7):
        a = TAU*k/7+.12+t*.015
        separation = 18+9*math.sin(t*.45+k*.6)
        cx, cy = 540+separation*math.cos(a), 1010+separation*math.sin(a)
        arc = ellipse(cx, cy, 355, 370, 0, a-.30, a+.30, 40)
        inner = ellipse(cx, cy, 329, 345, 0, a-.27, a+.27, 30)
        segments.append(arc)
        inner_segments.append(inner)
        xx, yy = cx+390*math.cos(a), cy+409*math.sin(a)
        crack = [(xx-12, yy+22), (xx+19, yy+44)]
        nodes.append((xx, yy, crack))
    def sigil_glow(g):
        for arc in segments:
            g.line(arc, (255, 79, 210), 16)
        for inner in inner_segments:
            g.line(inner, (83, 194, 218), 8)
        for xx, yy, crack in nodes:
            g.oval((xx-18, yy-18, xx+18, yy+18), outline=(255, 87, 214), width=9)
            g.line(crack, (255, 112, 216), 8)
    p.glow(sigil_glow, 38, .84)
    for arc, inner in zip(segments, inner_segments):
        p.line(arc, (255, 122, 216), 8.0)
        p.line(inner, (147, 221, 227), 3.3)
    for xx, yy, crack in nodes:
        diamond(p, xx, yy, 18, MAGENTA)
        p.line(crack, (255, 164, 222), 3.2)


def portal_rift(p):
    # The opening is a diagonal fissure, not a repeated circular doorway.
    outer = curve([(264, -30), (905, 320), (962, 725), (770, 1300),
                   (735, 1930), (102, 1800), (188, 1160), (128, 630)], 12, True)
    p.material(outer, [(8, 22, 45), (67, 96, 115), (19, 48, 68), (124, 151, 151), (8, 25, 47)], texture=1.5)
    p.line(outer, (47, 88, 105), 13)
    p.line(outer, (184, 214, 211), 3.5)
    inner = curve([(450, 55), (852, 400), (800, 869), (577, 1390),
                   (552, 1810), (253, 1630), (359, 1030), (306, 550)], 16, True)
    p.material(inner, [(7, 26, 52), (25, 78, 91), (86, 142, 135), (31, 82, 94), (7, 24, 49)], True, 1.6)
    # Chrome edge, then a colored bloom that falls into the darker aperture.
    p.glow(lambda g: g.line(inner, (74, 205, 196), 24), 52, .76)
    p.line(inner, (224, 239, 229), 7)
    p.line(inner, (91, 182, 184), 3.2)
    for dx in (-19, 19):
        p.line([(x+dx, y) for x, y in inner], (91, 177, 181), 2.2)
    for i in range(10):
        y = 1850-i*133
        x = 180+(1850-y)*.25
        p.chrome([(x-115, y), (x+158, y-26), (x+122, y-57), (x-83, y-25)], (132, 177, 185))


def scene_painting(scene, width):
    p = Paint(width, nebula(width, scene))
    stars(p, scene)
    if scene in (0, 7):
        dawn = scene == 7
        planet(p, dawn=dawn)
        p.aura(738, 510, 450, 400, GOLD if dawn else (74, 102, 145), .18)
        moth(p, 550, 700 if not dawn else 825, 1110 if not dawn else 1030,
             rotation=-.09 if not dawn else .04, warm=dawn, shadow=not dawn)
        landscape(p, dawn)
        nacre(p, 390, 1810, 1030, "cup")
        star_shard(p, 668, 1167, 96, healed=dawn)
        crystal(p, 94, 1940, 285, 125, CYAN, 25)
        crystal(p, 1014, 1930, 380, 153, MAGENTA if not dawn else GOLD, -28)
        haze(p, 1730, 80, (125, 166, 175), 85, .12)
        lettering(p, "ASTRAL AGE" if not dawn else "DAWN RETURNS", y=165,
                  height=45 if not dawn else 55, small=not dawn)
    elif scene == 1:
        p.aura(530, 845, 640, 780, (65, 91, 123), .32)
        # Portrait fills the frame; the shoulders continue beyond the bottom crop.
        nacre(p, 502, 2830, 2500, "portrait")
        p.line(curve([(0, 1810), (160, 1670), (250, 1440), (291, 1410)], 20), (22, 36, 64), 190)
        p.line(curve([(1080, 1770), (935, 1630), (838, 1430), (792, 1410)], 20), (42, 39, 72), 190)
        p.line(curve([(25, 1740), (165, 1640), (232, 1460)], 16), CYAN, 6)
        p.line(curve([(1044, 1698), (921, 1608), (850, 1450)], 16), MAGENTA, 6)
        gauntlet(p, 314, 1390, 2.05)
        gauntlet(p, 768, 1390, 2.05, mirror=True)
        p.line(ellipse(541, 1325, 254, 161, -.08, .13, math.pi-.13), (127, 194, 209), 3)
        p.line(ellipse(541, 1325, 254, 161, -.08, math.pi+.12, TAU-.12), (127, 194, 209), 3)
        star_shard(p, 541, 1290, 125, dim=True)
        lettering(p, "SILENCE IN ORBIT", height=54)
    elif scene == 2:
        p.aura(540, 950, 630, 790, (54, 83, 120), .33)
        disc(p)
        # Small overhead traveller, visibly perched on the mirror's near-left half.
        nacre(p, 424, 1398, 720, "cup", back=True, rim=True)
        star_shard(p, 555, 984, 40, dim=True)
        for x, y, h, w, lean in [(90, 500, 150, 65, 45), (915, 1560, 245, 92, -50), (157, 1760, 208, 73, 30)]:
            crystal(p, x, y, h, w, MAGENTA, lean)
    elif scene == 3:
        p.aura(540, 820, 580, 650, (54, 123, 153), .42)
        moth(p, 540, 797, 990, rotation=-.045)
        haze(p, 1120, 180, (133, 144, 181), 97, .48)
        landscape(p)
        p.chrome([(-20, 1810), (390, 1670), (760, 1720), (1100, 1890), (1100, 1940), (-20, 1940)], (108, 153, 181), True)
        nacre(p, 435, 1775, 530, "cup", back=True)
        star_shard(p, 578, 1444, 44, dim=True)
        crystal(p, 103, 1920, 345, 115, CYAN, 25)
        crystal(p, 970, 1960, 495, 155, MAGENTA, -34)
        lettering(p, "WINGS IN THE DARK", height=54)
    elif scene == 4:
        planet(p, 220, 380, 132)
        moth(p, 795, 606, 1050, rotation=.23)
        haze(p, 1060, 180, (165, 89, 136), 55, .38)
        landscape(p)
        nacre(p, 302, 1938, 1080, "cast")
        crystal(p, -4, 1990, 500, 240, MAGENTA, 90)
        crystal(p, 1029, 1980, 330, 185, CYAN, -20)
    elif scene == 5:
        p.aura(620, 875, 640, 780, (122, 144, 124), .4)
        moth(p, 620, 855, 1060, rotation=.045, fold=.74, warm=True)
        haze(p, 1220, 160, (150, 167, 162), 43, .24)
        landscape(p, True)
        nacre(p, 331, 1810, 960, "cup")
        star_shard(p, 590, 1210, 100, healed=True)
        crystal(p, 1033, 1970, 350, 165, (179, 220, 201), -20)
        lettering(p, "A STAR REMEMBERS", height=54)
    elif scene == 6:
        portal_rift(p)
        moth(p, 697, 640, 840, rotation=.31, warm=True)
        nacre(p, 416, 1640, 790, "cup", back=True, rim=True)
        star_shard(p, 630, 1146, 66, healed=True)
        for a in [(22, 2020, 970, 280, CYAN, 110), (1050, 1400, 1150, 285, MAGENTA, -165),
                  (991, 1990, 600, 210, GOLD, -45)]:
            crystal(p, *a)
        haze(p, 1650, 110, (121, 167, 175), 79, .22)
    return p.im


def load_painting(scene, width, repaint=False):
    path = CACHE / f"painting-{ART_VERSION}-{scene}-{width}.png"
    if repaint or not path.exists():
        started = time.perf_counter()
        image = scene_painting(scene, width)
        image.save(path)
        print(f"paint scene {scene}: {time.perf_counter()-started:.3f}s", flush=True)
        return image
    with Image.open(path) as image:
        return image.convert("RGB")


def energy_path(scene):
    if scene == 4:
        # Exact ring-staff location -> a glass panel of the moth's left wing.
        return curve([(723, 734), (693, 672), (640, 621), (552, 566), (493, 487)], 18)
    if scene == 5:
        return curve([(590, 1200), (709, 1145), (734, 1013), (647, 937), (620, 864)], 18)
    if scene == 6:
        return curve([(630, 1146), (617, 1020), (689, 851), (706, 685)], 18)
    return None


def animate(base, scene, local_time, width):
    """All shot times share these continuous functions, including preview times."""
    p = Paint(width, base.copy())
    progress = local_time/SHOT_SECONDS
    if scene == 2:
        broken_sigil(p, local_time)
    path = energy_path(scene)
    if path:
        color = GOLD if scene >= 5 else CYAN
        p.glow(lambda g: g.line(path, color, 10), 20, .65)
        p.line(path, tint(color, .85), 2.8)
        for k in range(5):
            u = (local_time*.16+k/5) % 1
            i = min(len(path)-1, int(u*(len(path)-1)))
            x, y = path[i]
            star(p, x, y, 4.8, PEARL)
        p.aura(path[-1][0], path[-1][1], 100, 120, color, .18+.06*math.sin(local_time))
    rng = np.random.default_rng(SEED+scene*31+90)
    for k in range(28):
        x = rng.uniform(40, 1040)
        y = rng.uniform(310, 1820)
        x += math.sin(local_time*.35+k)*7
        y = 290+(y-290-local_time*rng.uniform(3, 9)) % 1510
        b = .47+.3*math.sin(local_time*.7+k)**2
        star(p, x, y, rng.uniform(1.3, 3.4), tint(GOLD if scene >= 5 else CYAN, b))
    if scene in (3, 4, 5, 6, 7):
        # The stardust ribbon moves for the entire shot, away from the lantern body.
        x0, y0 = {3: (540, 980), 4: (795, 790), 5: (620, 1040),
                  6: (697, 770), 7: (550, 1000)}[scene]
        for k in range(26):
            u = (k/26+local_time*.037) % 1
            x = x0+230*u+55*math.sin(u*5+local_time*.23)
            y = y0+610*u
            star(p, x, y, 1.4+(1-u)*2.4, tint(GOLD if scene >= 5 else CYAN, .75*(1-u)+.15))
    # Local light breathing and a continuous push/drift; never a fade to black.
    if scene in (0, 1, 5, 7):
        x, y = {0: (668, 1167), 1: (541, 1290), 5: (590, 1210), 7: (668, 1167)}[scene]
        p.aura(x, y, 130, 155, GOLD if scene >= 5 else CYAN, .065+.025*math.sin(local_time*1.4))
    zoom = 1.006+.027*progress
    crop_w, crop_h = p.w/zoom, p.h/zoom
    cx = p.w*(.5+.0025*math.sin(progress*math.pi)*(1 if scene % 2 else -1))
    cy = p.h*(.5+(.003 if scene in (1, 4) else -.002)*progress)
    box = (cx-crop_w/2, cy-crop_h/2, cx+crop_w/2, cy+crop_h/2)
    return p.im.resize((p.w, p.h), Image.Resampling.BICUBIC, box=box)


def make_audio(seconds=60):
    """Slow original pad chords, bell arpeggio, bass drone, all oscillators."""
    rate = 44100
    chords = [(45, 52, 55, 59, 64, 71), (41, 48, 52, 57, 60, 64),
              (48, 55, 59, 62, 64, 67), (47, 50, 55, 57, 62, 67)]
    path = CACHE / ("audio.wav" if seconds == 60 else "trial-audio.wav")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(rate)
        for second in range(seconds):
            t = np.arange(rate, dtype=np.float32)/np.float32(rate)+np.float32(second)
            stereo = np.zeros((rate, 2), dtype=np.float32)
            for chord_index, chord in enumerate(chords):
                start, end = chord_index*15, chord_index*15+15
                attack = np.clip((t-start+1.8)/3.5, 0, 1)
                release = np.clip((end+1.8-t)/3.5, 0, 1)
                envelope = np.sin(attack*np.float32(math.pi/2))**2*np.sin(release*np.float32(math.pi/2))**2
                for voice, midi in enumerate(chord):
                    frequency = 440*2**((midi-69)/12)
                    for channel, detune in enumerate((-.0012, .0012)):
                        phase = np.float32(TAU*frequency*(1+detune))*t
                        osc = (np.sin(phase+.16*np.sin(t*.29+voice))+.22*np.sin(phase*2+.4)
                               +.08*np.sin(phase*3+voice))
                        stereo[:, channel] += osc*envelope*np.float32(.027)
            beat = .625
            for note in range(max(0, int(second/beat)-4), int((second+1)/beat)+1):
                onset = note*beat
                elapsed = t-onset
                chord = chords[min(3, int(onset/15))]
                midi = chord[(note*2+note//6) % len(chord)]+24
                frequency = 440*2**((midi-69)/12)
                envelope = np.clip(elapsed/.025, 0, 1)*np.exp(-np.maximum(elapsed, 0)*2.5)*(elapsed >= 0)
                tone = (np.sin(np.float32(TAU*frequency)*elapsed)
                        +.16*np.sin(np.float32(TAU*frequency*2.003)*elapsed))*envelope*.044
                pan = .5+.32*math.sin(note*.8)
                stereo[:, 0] += tone*(1-pan)
                stereo[:, 1] += tone*pan
                for delay, gain in ((.3125, .23), (.625, .12)):
                    dt = elapsed-delay
                    de = np.clip(dt/.025, 0, 1)*np.exp(-np.maximum(dt, 0)*2.5)*(dt >= 0)
                    stereo[:, note % 2] += np.sin(np.float32(TAU*frequency)*dt)*de*.044*gain
            stereo += (np.sin(t*np.float32(TAU*55))*.025+np.sin(t*np.float32(TAU*110))*.009)[:, None]
            master = np.clip(t/1.8, 0, 1)*np.clip((seconds-t)/min(3.5, seconds/2), 0, 1)
            stereo = np.tanh(stereo*1.35)*master[:, None]
            out.writeframes((stereo*30000).astype("<i2").tobytes())
    return path


def ffmpeg_command(width, frames, target):
    return ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
            "-video_size", f"{width}x{width*16//9}", "-framerate", str(FPS), "-i", "pipe:0",
            "-an", "-frames:v", str(frames), "-vf", "scale=1080:1920:flags=lanczos,setsar=1",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "5M", "-bufsize", "10M",
            "-threads", "2", "-x264-params", "rc-lookahead=10:sync-lookahead=0", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-g", "48", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
            "-movflags", "+faststart", str(target)]


def resident_mib(pid):
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])/1024
    except (FileNotFoundError, ProcessLookupError):
        pass
    return 0


def encode_scene(scene, width, frames=SHOT_FRAMES, start_frame=0, target=None, repaint=False):
    started = time.perf_counter()
    encoder = None
    peaks = [0.0, 0.0, 0.0]
    stop = threading.Event()
    def monitor():
        while not stop.wait(.015):
            own = resident_mib(os.getpid())
            child = resident_mib(encoder.pid) if encoder else 0
            peaks[0] = max(peaks[0], own)
            peaks[1] = max(peaks[1], child)
            peaks[2] = max(peaks[2], own+child)
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    target = target or CACHE / f"scene-{scene}.mp4"
    try:
        base = load_painting(scene, width, repaint)
        paint_elapsed = time.perf_counter()-started
        encoder = subprocess.Popen(ffmpeg_command(width, frames, target), stdin=subprocess.PIPE)
        stream_start = time.perf_counter()
        for frame_index in range(start_frame, start_frame+frames):
            image = animate(base, scene, frame_index/FPS, width)
            encoder.stdin.write(image.tobytes())
            del image
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise RuntimeError("ffmpeg shot encoding failed")
        stream_seconds = time.perf_counter()-stream_start
    except BaseException:
        if encoder:
            encoder.kill()
            encoder.wait()
        raise
    finally:
        stop.set()
        thread.join()
    info = {"scene": scene, "frames": frames, "start_frame": start_frame, "width": width,
            "painting_seconds": round(paint_elapsed, 3), "wall_seconds": round(time.perf_counter()-started, 3),
            "stream_seconds": round(stream_seconds, 3), "seconds_per_frame": round(stream_seconds/frames, 5),
            "python_sampled_peak_rss_mib": round(peaks[0], 1), "encoder_sampled_peak_rss_mib": round(peaks[1], 1),
            "combined_sampled_peak_rss_mib": round(peaks[2], 1),
            "estimated_1440_frame_seconds": round(stream_seconds/frames*1440, 1),
            "bytes": target.stat().st_size, "art_version": ART_VERSION}
    target.with_suffix(".json").write_text(json.dumps(info, indent=2)+"\n")
    print(json.dumps(info), flush=True)
    del base
    gc.collect()
    return target, info


def preview(scenes, width, repaint=False):
    results = []
    for scene in scenes:
        # Frames 78..101 are an ordinary one-second excerpt. Frame 90 = 3.75 s.
        target, info = encode_scene(scene, width, frames=24, start_frame=78,
                                    target=CACHE/f"preview-clip-{scene}.mp4", repaint=repaint)
        image = CACHE/f"preview-{scene}.png"
        panel = CACHE/f"panel-{scene}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.500", "-i", str(target),
                        "-frames:v", "1", str(image)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.500", "-i", str(target),
                        "-frames:v", "1", "-vf",
                        "scale=248:441:force_original_aspect_ratio=decrease,pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
                        str(panel)], check=True)
        info["full_video_time_seconds"] = scene*SHOT_SECONDS+3.75
        info["preview_source"] = target.name
        info["preview_frame_in_clip"] = 12
        results.append(info)
    (CACHE/"preview-pass.json").write_text(json.dumps(results, indent=2)+"\n")
    return results


def benchmark(width, scene=0, repaint=False):
    target, info = encode_scene(scene, width, frames=72, target=CACHE/"benchmark-video.mp4", repaint=repaint)
    audio = make_audio(3)
    trial = CACHE/"trial.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(target), "-i", str(audio),
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-ar", "44100", "-ac", "2", "-t", "3", "-map_metadata", "-1", "-fflags", "+bitexact",
                    "-flags:a", "+bitexact", "-movflags", "+faststart", str(trial)], check=True)
    info["trial_sha256"] = hashlib.sha256(trial.read_bytes()).hexdigest()
    info["trial_bytes"] = trial.stat().st_size
    (ROOT/"TRIAL.json").write_text(json.dumps(info, indent=2)+"\n")


def assemble():
    parts = [CACHE/f"scene-{i}.mp4" for i in range(8)]
    missing = [p.name for p in parts if not p.exists()]
    if missing:
        raise SystemExit(f"Missing complete production shots: {missing}")
    # Reject partial previews or stale segments even if somebody renamed one.
    for i, part in enumerate(parts):
        record = json.loads(part.with_suffix(".json").read_text())
        if (record["frames"], record["start_frame"], record["art_version"]) != (180, 0, ART_VERSION):
            raise SystemExit(f"Scene {i} is partial or stale; render it again")
    listing = CACHE/"concat.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts))
    audio = make_audio()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-ar", "44100", "-ac", "2", "-t", "60", "-map_metadata", "-1",
                    "-fflags", "+bitexact", "-flags:a", "+bitexact", "-movflags", "+faststart",
                    str(ROOT/"video.mp4")], check=True)
    print(f"video.mp4: {(ROOT/'video.mp4').stat().st_size} bytes", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--benchmark", action="store_true", help="Encode only 3 seconds and synthesize trial audio")
    mode.add_argument("--preview", action="store_true", help="Encode 1 second per shot and extract honest inspection frames")
    mode.add_argument("--render-scene", action="store_true", help="Phase 2: encode one complete 7.5-second shot")
    mode.add_argument("--full", action="store_true", help="Phase 2: encode all 60 seconds and mux the score")
    mode.add_argument("--assemble", action="store_true", help="Phase 2: assemble eight complete production shots")
    parser.add_argument("--scene", type=int, choices=range(8), help="Select a benchmark/preview/production scene")
    parser.add_argument("--width", type=int, choices=(720, 1080), default=1080)
    parser.add_argument("--repaint", action="store_true")
    args = parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    if args.benchmark:
        benchmark(args.width, args.scene or 0, args.repaint)
    elif args.preview:
        preview(range(8) if args.scene is None else [args.scene], args.width, args.repaint)
    elif args.render_scene:
        if args.scene is None:
            parser.error("--render-scene requires --scene 0..7")
        encode_scene(args.scene, args.width, repaint=args.repaint)
    elif args.full:
        for scene in range(8):
            encode_scene(scene, args.width, repaint=args.repaint)
        assemble()
    elif args.assemble:
        assemble()


if __name__ == "__main__":
    main()
