# blight_art.py
"""Blight, the grumpy raccoon, painted with Pillow: a Belle Epoque bust in chiaroscuro.

Brief: grumpy anthropomorphic raccoon, half-closed judgmental eyes, smirk of contempt, black
velvet waistcoat with aged gold filigree, small monocle on a chain, painterly fur, dramatic
light from the upper left, muted aged gold and deep black. No arms: a bust.

Everything is drawn from shapes and strokes (no external art), supersampled and scaled down.
`render(mood, height)` returns an RGBA image with aspect BASE_W x BASE_H on a transparent ground.

Moods: normal (half-closed, contemptuous smirk), judge (one eye squinting, one brow up),
happy (wider smug smirk), wow (eyes wide open), wink and blink.
"""

import math
import random
from functools import cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

BASE_W, BASE_H = 256, 288
SS = 4  # supersampling factor
W, H = BASE_W * SS, BASE_H * SS

# Fur: cool greys warmed a touch so they sit in the gold light
FUR = (138, 133, 127)
FUR_DARK = (88, 83, 79)
FUR_DEEP = (52, 48, 46)
FUR_LIGHT = (196, 189, 178)
CREAM = (236, 228, 212)
MASK = (30, 27, 26)
INK = (14, 12, 12)
EAR_IN_C = (40, 33, 31)
# Clothes
COAT = (24, 22, 21)
VELVET = (16, 13, 15)
VELVET_SHEEN = (62, 50, 58)
SHIRT = (226, 218, 200)
SILK = (10, 9, 9)
GOLD = (190, 152, 80)
GOLD_DARK = (110, 84, 40)
GOLD_LIGHT = (236, 206, 138)
IRIS = (190, 138, 48)
IRIS_DARK = (110, 66, 20)
KEY_LIGHT = (240, 206, 140)

MOODS = ("normal", "judge", "happy", "wow", "wink", "blink")


# ---------- primitives ----------
def _p(points):
    return [(x * SS, y * SS) for x, y in points]


def _box(x0, y0, x1, y1):
    return [x0 * SS, y0 * SS, x1 * SS, y1 * SS]


def _mirror(points):
    return [(BASE_W - x, y) for x, y in points]


def _same(points):
    return points


def _ell(d, cx, cy, rx, ry, fill, outline=None, width=0):
    d.ellipse(_box(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill, outline=outline, width=int(width * SS))


def _mask(draw_fn) -> Image.Image:
    m = Image.new("L", (W, H), 0)
    draw_fn(ImageDraw.Draw(m))
    return m


def _paint(img, mask, color, alpha=255):
    layer = Image.new("RGBA", img.size, color + (0,))
    layer.putalpha(mask if alpha == 255 else mask.point(lambda v: v * alpha // 255))
    img.alpha_composite(layer)


def _soft(mask, r):
    return mask.filter(ImageFilter.GaussianBlur(r * SS))


def _rim(img, mask, color, radius, strength=1.0):
    """Darken a shape's inside edge: volume."""
    rim = ImageChops.subtract(mask, _soft(mask, radius)).point(lambda v: min(255, int(v * 2.2 * strength)))
    _paint(img, rim, color)


def _spot(img, mask, cx, cy, rx, ry, color, alpha):
    """A soft light clipped to a shape."""
    s = _soft(_mask(lambda d: _ell(d, cx, cy, rx, ry, 255)), rx * 0.45)
    _paint(img, ImageChops.multiply(s, mask), color, alpha)


def _strokes(img, mask, seed, tones, count, center, length=(3, 8), alpha=110, width=(1, 2), flow=1.0, swirl=0.0):
    """Painterly fur: tapered hairs inside a mask, flowing outward from `center`."""
    rnd = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = center[0] * SS, center[1] * SS
    px = mask.load()
    for _ in range(count):
        x, y = rnd.randrange(W), rnd.randrange(H)
        if px[x, y] < 128:
            continue
        out = math.atan2(y - cy, x - cx)
        ang = out * flow + (math.pi / 2) * (1 - flow) + swirl + rnd.uniform(-0.32, 0.32)
        ln = rnd.uniform(*length) * SS
        tone = rnd.choice(tones)
        wd = rnd.uniform(*width) * SS * 0.5
        # Tapered: a thick root and a thin tip, as two segments
        mx, my = x + math.cos(ang) * ln * 0.55, y + math.sin(ang) * ln * 0.55
        ex, ey = x + math.cos(ang) * ln, y + math.sin(ang) * ln
        d.line([(x, y), (mx, my)], fill=tone + (alpha,), width=max(1, int(wd * 1.6)))
        d.line([(mx, my), (ex, ey)], fill=tone + (alpha * 2 // 3,), width=max(1, int(wd * 0.8)))
    clipped = Image.new("RGBA", img.size, (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), mask)
    img.alpha_composite(clipped)


def _fringe(img, cx, cy, rx, ry, a0, a1, n, length, tones, seed, alpha=200):
    """Hairs breaking the silhouette along an elliptical edge (angles in degrees)."""
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img)
    for _ in range(n):
        t = math.radians(rnd.uniform(a0, a1))
        ex, ey = cx + rx * math.cos(t), cy + ry * math.sin(t)
        ang = t + rnd.uniform(-0.35, 0.35)
        ln = length * rnd.uniform(0.5, 1.2)
        sx, sy = ex - math.cos(t) * 4, ey - math.sin(t) * 4
        d.line(_p([(sx, sy), (ex + math.cos(ang) * ln, ey + math.sin(ang) * ln)]), fill=rnd.choice(tones) + (alpha,), width=SS)



def _smooth(mask, r):
    """Round a polygon mask's corners: blur, then threshold."""
    return mask.filter(ImageFilter.GaussianBlur(r * SS)).point(lambda v: 255 if v > 127 else 0)


def _edge_hairs(img, mask, center, seed, n, length, tones, alpha=190, spread=0.45, width=1.0):
    """Hairs that start just inside a silhouette and break out of it, pointing away from `center`."""
    edge = ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(5)))
    pts = [i for i, v in enumerate(edge.tobytes()) if v > 128]
    if not pts:
        return
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img)
    cx, cy = center[0] * SS, center[1] * SS
    for _ in range(n):
        i = rnd.choice(pts)
        x, y = i % W, i // W
        ang = math.atan2(y - cy, x - cx) + rnd.uniform(-spread, spread)
        ln = length * rnd.uniform(0.45, 1.15) * SS
        sx, sy = x - math.cos(ang) * ln * 0.4, y - math.sin(ang) * ln * 0.4
        mx, my = x + math.cos(ang) * ln * 0.25, y + math.sin(ang) * ln * 0.25
        ex, ey = x + math.cos(ang + rnd.uniform(-0.2, 0.2)) * ln * 0.75, y + math.sin(ang + rnd.uniform(-0.2, 0.2)) * ln * 0.75
        tone = rnd.choice(tones)
        d.line([(sx, sy), (mx, my)], fill=tone + (alpha,), width=max(1, int(SS * width * 1.3)))
        d.line([(mx, my), (ex, ey)], fill=tone + (alpha // 2,), width=max(1, int(SS * width * 0.7)))


# ---------- clothes ----------
def _scroll(d, cx, cy, r, flip, color, width=1.0):
    """An Art Nouveau / Deco filigree scroll: a spiral with a leaf tail."""
    pts = []
    for i in range(40):
        t = i / 39
        a = t * math.pi * 2.6
        rr = r * (1 - t * 0.82)
        x = cx + rr * math.cos(a) * (-1 if flip else 1)
        y = cy + rr * math.sin(a)
        pts.append((x, y))
    d.line(_p(pts), fill=color, width=max(1, int(width * SS)), joint="curve")
    tail = [(cx + r * (-1 if flip else 1), cy), (cx + r * 1.6 * (-1 if flip else 1), cy - r * 0.9), (cx + r * 2.3 * (-1 if flip else 1), cy - r * 0.6)]
    d.line(_p(tail), fill=color, width=max(1, int(width * SS)), joint="curve")


def _clothes(img):
    d = ImageDraw.Draw(img)
    # Coat shoulders
    coat = _smooth(_mask(lambda m: m.polygon(_p([(6, 300), (14, 240), (44, 208), (96, 190), (160, 190), (212, 208), (242, 240), (250, 300)]), fill=255)), 7)
    _paint(img, coat, COAT)
    _spot(img, coat, 64, 232, 46, 30, (70, 64, 58), 170)
    _rim(img, coat, INK, 10, 0.9)
    # Fur at the throat, between the cheek ruffs and the collar
    neck = _mask(lambda m: _ell(m, 128, 184, 62, 22, 255))
    _paint(img, neck, (120, 114, 106))
    _strokes(img, neck, 77, [FUR, FUR_DARK, (176, 168, 156)], 4000, (128, 150), length=(4, 9), alpha=140)
    _edge_hairs(img, neck, (128, 160), 78, 300, 6, [FUR, FUR_DARK, (176, 168, 156)], alpha=160)
    _spot(img, neck, 128, 204, 50, 10, FUR_DEEP, 200)
    # Waistcoat: black velvet, filigree along its edges
    vest_pts = [(78, 214), (104, 194), (128, 246), (152, 194), (178, 214), (186, 288), (70, 288)]
    vest = _mask(lambda m: m.polygon(_p(vest_pts), fill=255))
    _paint(img, vest, VELVET)
    _spot(img, vest, 96, 262, 26, 22, VELVET_SHEEN, 190)
    _spot(img, vest, 162, 270, 16, 14, VELVET_SHEEN, 80)
    d.line(_p([(104, 194), (128, 246), (152, 194)]), fill=GOLD_DARK, width=3 * SS, joint="curve")
    d.line(_p([(106, 196), (128, 242), (150, 196)]), fill=GOLD, width=SS, joint="curve")
    for side in (_same, _mirror):
        edge = side([(104, 194), (78, 214), (70, 288)])
        d.line(_p(edge), fill=GOLD_DARK, width=2 * SS)
    for x, y, r, flip in ((100, 236, 6, False), (156, 236, 6, True), (94, 262, 7, False), (162, 262, 7, True), (100, 282, 5, False), (156, 282, 5, True)):
        _scroll(d, x, y, r, flip, GOLD_DARK, 2)
        _scroll(d, x - 0.4, y - 0.4, r, flip, GOLD, 0.9)
    for y in (256, 272):
        _ell(d, 128, y, 4.2, 4.2, GOLD_DARK)
        _ell(d, 127.4, y - 0.6, 3, 3, GOLD)
        _ell(d, 126.6, y - 1.4, 1.1, 1.1, GOLD_LIGHT)
    # Shirt front and wing collar
    d.polygon(_p([(104, 190), (152, 190), (128, 244)]), fill=SHIRT)
    for side in (_same, _mirror):
        d.polygon(_p(side([(104, 184), (124, 190), (112, 204)])), fill=(240, 233, 218))
        d.line(_p(side([(104, 184), (112, 204), (124, 190)])), fill=(170, 160, 142), width=SS)
    # Black silk cravat with a gold diamond pin
    d.polygon(_p([(118, 192), (138, 192), (134, 202), (122, 202)]), fill=SILK)
    d.polygon(_p([(122, 200), (134, 200), (140, 236), (128, 244), (116, 236)]), fill=SILK)
    silk = _mask(lambda m: m.polygon(_p([(122, 200), (134, 200), (140, 236), (128, 244), (116, 236)]), fill=255))
    _spot(img, silk, 123, 212, 5, 14, (78, 72, 70), 160)
    d.polygon(_p([(128, 212), (133, 218), (128, 224), (123, 218)]), fill=GOLD_DARK)
    d.polygon(_p([(128, 214), (131.5, 218), (128, 222), (124.5, 218)]), fill=GOLD_LIGHT)


# ---------- head ----------
HEAD = (128, 106, 76, 62)
EAR = [(52, 92), (60, 22), (74, 14), (112, 52)]
EAR_IN = [(64, 80), (68, 34), (76, 30), (100, 56)]
RUFF = [(60, 112), (24, 128), (8, 148), (30, 148), (14, 168), (40, 166), (34, 186), (66, 172), (96, 170)]


def _head(img):
    cx, cy, rx, ry = HEAD
    # Ears: rounded, fluffy rims, dark inside with pale hairs
    ears = _smooth(_mask(lambda m: [m.polygon(_p(s(EAR)), fill=255) for s in (_same, _mirror)]), 5)
    _paint(img, ears, FUR_DARK)
    _strokes(img, ears, 21, [FUR, FUR_LIGHT, FUR_DEEP], 2600, (128, 96), length=(3, 6), alpha=120)
    inner = _smooth(_mask(lambda m: [m.polygon(_p(s(EAR_IN)), fill=255) for s in (_same, _mirror)]), 4)
    _paint(img, _soft(inner, 2.5), EAR_IN_C)
    _strokes(img, inner, 22, [(206, 198, 186), (160, 152, 140)], 420, (128, 110), length=(5, 10), alpha=110, flow=0.0, swirl=-math.pi / 2)
    _edge_hairs(img, ears, (128, 96), 23, 260, 5, [FUR, FUR_LIGHT, FUR_DARK], alpha=170)
    # Cheek ruffs: rounded tufts, painted, with hairs breaking the edge
    ruffs = _smooth(_mask(lambda m: [m.polygon(_p(s(RUFF)), fill=255) for s in (_same, _mirror)]), 3)
    _paint(img, ruffs, (196, 189, 176))
    _spot(img, ruffs, 52, 160, 40, 18, (140, 133, 122), 180)
    _strokes(img, ruffs, 4, [CREAM, (160, 152, 140), (226, 220, 208), FUR], 9000, (128, 120), length=(4, 10), alpha=120, width=(1, 2))
    _edge_hairs(img, ruffs, (128, 118), 41, 900, 7, [CREAM, (200, 192, 180), (150, 142, 130)], alpha=170)
    # Skull
    head = _mask(lambda m: _ell(m, cx, cy, rx, ry, 255))
    _paint(img, head, FUR)
    _spot(img, head, 100, 62, 54, 30, FUR_LIGHT, 150)
    _rim(img, head, FUR_DEEP, 9, 0.7)
    _strokes(img, head, 2, [FUR_DARK, FUR_LIGHT, FUR_DEEP, (170, 164, 156)], 26000, (cx, cy + 40), length=(2, 5), alpha=95, width=(1, 1.8))
    _edge_hairs(img, head, (cx, cy + 20), 12, 520, 6, [FUR, FUR_LIGHT, FUR_DARK], alpha=180)
    # Forehead stripe
    stripe = _soft(_mask(lambda m: m.polygon(_p([(119, 46), (137, 46), (133, 98), (123, 98)]), fill=255)), 3)
    _paint(img, stripe, FUR_DEEP, 200)
    _strokes(img, stripe.point(lambda v: 255 if v > 120 else 0), 9, [FUR_DEEP, INK, FUR_DARK], 1200, (128, 130), length=(2, 5), alpha=110)


def _mask_shape(side):
    return side([(46, 120), (60, 98), (90, 90), (121, 100), (127, 125), (113, 144), (80, 146), (54, 140)])


def _face(img, mood):
    d = ImageDraw.Draw(img)
    # Bandit mask, soft-edged with a darker core around the eyes
    mask = _mask(lambda m: [m.polygon(_p(_mask_shape(s)), fill=255) for s in (_same, _mirror)])
    _paint(img, _soft(mask, 2.4), MASK)
    _strokes(img, mask, 31, [INK, (54, 50, 48)], 2500, (128, 118), length=(3, 7), alpha=120)
    core = _soft(_mask(lambda m: [_ell(m, x, 116, 24, 18, 255) for x in (94, 162)]), 5)
    _paint(img, core, INK, 210)
    # Muzzle
    muzzle = _mask(lambda m: (_ell(m, 128, 150, 39, 28, 255), m.polygon(_p([(108, 124), (148, 124), (138, 102), (118, 102)]), fill=255)))
    _paint(img, _soft(muzzle, 1.2), CREAM)
    _rim(img, muzzle, (150, 142, 130), 8, 1.0)
    _spot(img, muzzle, 128, 176, 34, 10, (128, 120, 110), 200)
    _spot(img, muzzle, 150, 156, 12, 14, (160, 152, 140), 140)
    _strokes(img, muzzle, 5, [(214, 206, 192), (245, 240, 230)], 3000, (128, 152), length=(2, 5), alpha=100)

    # Brows: pale tufts of fur over the mask; tilt > 0 means the inner end drops (grumpy)
    brow = {"normal": (9, 9), "judge": (11, -8), "happy": (7, 7), "wow": (-7, -7), "wink": (7, 3), "blink": (7, 7)}[mood]
    for side, tilt in ((_same, brow[0]), (_mirror, brow[1])):
        shape = side([(66, 94), (86, 82 - tilt / 2), (116, 90 + tilt), (114, 96 + tilt), (86, 89 - tilt / 2), (68, 99)])
        bm = _smooth(_mask(lambda m, s=shape: m.polygon(_p(s), fill=255)), 1.6)
        _paint(img, _soft(bm, 1.4), (214, 206, 190), 200)
        inner = side([(116, 92 + tilt)])[0]
        _strokes(img, bm, int(60 + tilt), [CREAM, (186, 178, 164), (240, 234, 222)], 900, inner, length=(3, 7), alpha=150)

    # Eyes: (openness 0..1, inner lid drop)
    eyes = {
        "normal": ((0.42, 6), (0.42, 6)),
        "judge": ((0.26, 7), (0.7, 0)),
        "happy": ((0.36, 4), (0.36, 4)),
        "wow": ((1.0, 0), (1.0, 0)),
        "wink": ((0.0, 0), (0.5, 4)),
        "blink": ((0.0, 0), (0.0, 0)),
    }[mood]
    for (cx, mirror), (open_, drop) in zip(((96, False), (160, True)), eyes):
        if open_ <= 0.01:
            box = _box(cx - 14, 108, cx + 14, 126)
            d.arc(box, 200, 340, fill=INK, width=4 * SS)
            d.arc(box, 205, 335, fill=(130, 122, 112), width=SS)
            continue
        d.ellipse(_box(cx - 14, 104, cx + 14, 128), fill=INK)
        _ell(d, cx, 116, 13, 11, (226, 216, 196))
        px = cx + (2 if not mirror else -2)
        _ell(d, px, 117, 8.5, 9, IRIS_DARK)
        _ell(d, px, 117.5, 7, 7.5, IRIS)
        iris = _mask(lambda m, x=px: _ell(m, x, 117.5, 7, 7.5, 255))
        _spot(img, iris, px, 122, 6, 4, GOLD_LIGHT, 210)
        for k in range(10):
            a = k * math.pi / 5
            d.line(_p([(px + 3.5 * math.cos(a), 117.5 + 3.5 * math.sin(a)), (px + 6.5 * math.cos(a), 117.5 + 6.5 * math.sin(a))]), fill=IRIS_DARK, width=1)
        _ell(d, px, 117, 4, 4.8, INK)
        _ell(d, px + 3, 113.5, 2.2, 2.2, (255, 252, 240))
        # Heavy upper lid, lower on the inner side: the judgmental look
        lid_y = 105 + (1 - open_) * 20
        inner_x = cx + (14 if not mirror else -14)
        outer_x = cx - (14 if not mirror else -14)
        eye = _mask(lambda m, x=cx: _ell(m, x, 116, 14.5, 12.5, 255))
        lid = _mask(lambda m: m.polygon(_p([(outer_x - 4, 96), (inner_x + (4 if not mirror else -4), 96), (inner_x, lid_y + drop), (outer_x, lid_y - drop / 2)]), fill=255))
        lid = ImageChops.multiply(lid, eye)
        _paint(img, lid, (44, 40, 38))
        _spot(img, lid, cx, lid_y - 4, 10, 4, (90, 84, 80), 120)
        line = _mask(lambda m: m.line(_p([(outer_x, lid_y - drop / 2), (inner_x, lid_y + drop)]), fill=255, width=3 * SS))
        _paint(img, ImageChops.multiply(line, eye), INK)
        shade = _mask(lambda m: m.line(_p([(outer_x, lid_y - drop / 2 + 2.6), (inner_x, lid_y + drop + 2.6)]), fill=255, width=2 * SS))
        _paint(img, _soft(ImageChops.multiply(shade, eye), 0.8), (70, 46, 22), 150)
        # Puffy lower lid of someone who has seen your spreadsheet
        d.arc(_box(cx - 13, 112, cx + 13, 132), 25, 155, fill=(60, 56, 54), width=2 * SS)

    # Nose
    _ell(d, 128, 138, 13, 8.5, INK)
    nose = _mask(lambda m: _ell(m, 128, 138, 13, 8.5, 255))
    _spot(img, nose, 122, 134, 6, 3, (128, 122, 122), 230)
    _ell(d, 121.5, 135, 2.4, 1.4, (184, 178, 176))
    d.line(_p([(128, 146), (128, 154)]), fill=INK, width=2 * SS)

    # Mouth: a contemptuous smirk, one corner pulled up
    if mood == "wow":
        _ell(d, 128, 163, 6, 7, INK)
        _ell(d, 128, 166, 3.5, 3, (116, 52, 50))
    else:
        lift = {"happy": 9, "wink": 7}.get(mood, 5)
        pts = []
        for i in range(25):
            t = i / 24
            x = 115 + 29 * t
            y = 160 + 2.2 * math.sin(t * math.pi) - lift * 0.7 * t**2.2
            pts.append((x, y))
        d.line(_p(pts), fill=INK, width=int(2.2 * SS), joint="curve")
        d.arc(_box(140, 147 - lift * 0.7, 149, 156 - lift * 0.7), 300, 60, fill=INK, width=SS)  # dimple
        d.line(_p([(113, 158), (115, 160)]), fill=INK, width=SS)
        lip = _mask(lambda m: m.arc(_box(118, 158, 140, 170), 20, 160, fill=255, width=2 * SS))
        _paint(img, _soft(lip, 1), (150, 140, 128), 160)
    # Whisker pores and whiskers
    for side in (_same, _mirror):
        for x, y in ((108, 150), (112, 156), (106, 158)):
            _ell(d, *(side([(x, y)])[0]), 1, 1, (140, 132, 122))
        for dy, ang in ((0, -10), (5, 0), (10, 10)):
            d.line(_p(side([(100, 148 + dy), (52, 144 + dy + ang)])), fill=(232, 224, 208, 200), width=SS)


def _monocle(img, mood):
    """A small gold monocle over Blight's left eye (viewer's right), chain to the waistcoat."""
    d = ImageDraw.Draw(img)
    cx, cy, r = 160, 116, 16
    # Chain first (behind the ring): a sagging curve of small links down to the waistcoat
    a, c, b = (174, 126), (206, 196), (152, 252)
    for i in range(46):
        t = i / 45
        x = (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t**2 * b[0]
        y = (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t**2 * b[1]
        if i % 2:
            _ell(d, x, y, 1.9, 1.2, GOLD_DARK)
        else:
            _ell(d, x, y, 1.3, 1.9, GOLD)
    # Glass: a faint warm tint and a glint
    glass = _mask(lambda m: _ell(m, cx, cy, r - 1, r - 1, 255))
    _paint(img, glass, (230, 210, 160), 26)
    d.arc(_box(cx - r + 4, cy - r + 4, cx + r - 4, cy + r - 4), 200, 250, fill=(255, 248, 228, 200), width=2 * SS)
    d.arc(_box(cx - r + 7, cy - r + 7, cx + r - 7, cy + r - 7), 210, 230, fill=(255, 248, 228, 160), width=SS)
    # Ring
    _ell(d, cx, cy, r + 1.5, r + 1.5, None, GOLD_DARK, 3)
    _ell(d, cx, cy, r, r, None, GOLD, 1.4)
    d.arc(_box(cx - r, cy - r, cx + r, cy + r), 190, 280, fill=GOLD_LIGHT, width=SS)
    _ell(d, a[0], a[1], 2.4, 2.4, GOLD)


# ---------- light ----------
def _chiaroscuro(img):
    """Dramatic light from the upper left: shadow falls to the right and below, a warm rim lights the edge."""
    alpha = img.getchannel("A")
    # Shadow gradient across the figure
    grad = Image.new("L", (W, H))
    gp = []
    for y in range(0, H, SS):
        for x in range(0, W, SS):
            v = max(0.0, (x / SS - 96) / 160) * 190 + max(0.0, (y / SS - 150) / 140) * 90
            gp.append(min(205, int(v)))
    small = Image.new("L", (BASE_W, BASE_H))
    small.putdata(gp)
    grad = small.resize((W, H), Image.BILINEAR).filter(ImageFilter.GaussianBlur(6 * SS))
    _paint(img, ImageChops.multiply(grad, alpha), (6, 5, 6))
    # Warm key light pooling on the upper-left of the head
    _spot(img, alpha, 86, 84, 70, 56, KEY_LIGHT, 46)
    # Rim light on the upper-left edges
    shifted = ImageChops.offset(alpha, 4 * SS, 3 * SS)
    rim = ImageChops.multiply(alpha, ImageChops.invert(shifted))
    _paint(img, ImageChops.multiply(_soft(rim, 2.2), alpha), KEY_LIGHT, 70)


@cache
def _base():
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _clothes(img)
    _head(img)
    return img


@cache
def render(mood: str = "normal", height: int = BASE_H) -> Image.Image:
    mood = mood if mood in MOODS else "normal"
    img = _base().copy()
    _face(img, mood)
    _monocle(img, mood)
    _chiaroscuro(img)
    img = img.filter(ImageFilter.GaussianBlur(SS * 0.18))
    width = round(BASE_W * height / BASE_H)
    return img.resize((width, height), Image.LANCZOS)


if __name__ == "__main__":
    import sys

    sheet = Image.new("RGBA", (BASE_W * len(MOODS), BASE_H), (12, 11, 9, 255))
    for i, m in enumerate(MOODS):
        sheet.alpha_composite(render(m), (i * BASE_W, 0))
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else "blight_sheet.png")
    print("ok")
