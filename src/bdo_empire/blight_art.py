# blight_art.py
"""Blight, the grumpy raccoon, drawn with Pillow: a dapper bust in a black tailcoat and gold bow tie.

Everything is drawn from shapes (no external art), supersampled and scaled down for smooth
edges. Fur is layered: flat base, soft rim shading, a top-left light, directional strokes and
tufted silhouettes. `render(mood, height)` returns an RGBA image (aspect BASE_W x BASE_H).

Moods: normal (grumpy, half-closed lids), judge (one eye squinting, one brow up),
happy (smug smirk), wow (eyes wide open), wink and blink.
"""

import math
import random
from functools import cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

BASE_W, BASE_H = 256, 288
SS = 4  # supersampling factor

FUR = (150, 146, 141)
FUR_DARK = (96, 92, 88)
FUR_DEEP = (66, 62, 60)
FUR_LIGHT = (204, 199, 190)
WHITE = (240, 235, 224)
MASK = (33, 30, 29)
INK = (18, 16, 16)
EAR_IN = (52, 44, 42)
PAW = (56, 52, 50)
JACKET = (20, 18, 17)
JACKET_SHEEN = (64, 59, 52)
SHIRT = (232, 226, 212)
GOLD = (198, 162, 86)
GOLD_DARK = (116, 90, 42)
GOLD_LIGHT = (240, 212, 140)
IRIS = (196, 146, 52)
IRIS_DARK = (120, 74, 22)

MOODS = ("normal", "judge", "happy", "wow", "wink", "blink")

W, H = BASE_W * SS, BASE_H * SS


def _p(points):
    return [(x * SS, y * SS) for x, y in points]


def _box(x0, y0, x1, y1):
    return [x0 * SS, y0 * SS, x1 * SS, y1 * SS]


def _mirror(points):
    return [(BASE_W - x, y) for x, y in points]


def _same(points):
    return points


def _ell(d, cx, cy, rx, ry, fill, outline=None, width=0):
    d.ellipse(_box(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill, outline=outline, width=width * SS)


def _mask(draw_fn) -> Image.Image:
    m = Image.new("L", (W, H), 0)
    draw_fn(ImageDraw.Draw(m))
    return m


def _paint(img, mask, color, alpha=255):
    """Fill `color` through a greyscale mask (optionally scaled by alpha)."""
    layer = Image.new("RGBA", img.size, color + (0,))
    a = mask if alpha == 255 else mask.point(lambda v: v * alpha // 255)
    layer.putalpha(a)
    img.alpha_composite(layer)


def _rim(img, mask, color, radius, strength=1.0):
    """Darken the inside edge of a shape: soft shading that gives it volume."""
    blurred = mask.filter(ImageFilter.GaussianBlur(radius * SS))
    rim = ImageChops.subtract(mask, blurred).point(lambda v: min(255, int(v * 2.2 * strength)))
    _paint(img, rim, color)


def _light(img, mask, cx, cy, rx, ry, color, alpha):
    """A soft light spot clipped to a shape."""
    spot = _mask(lambda d: _ell(d, cx, cy, rx, ry, 255)).filter(ImageFilter.GaussianBlur(rx * SS * 0.45))
    _paint(img, ImageChops.multiply(spot, mask), color, alpha)


def _strokes(img, mask, seed, tones, count, center, length=(3, 7), alpha=105, flow=1.0):
    """Short hairs inside a mask, flowing outward from `center`: a hand-drawn fur texture."""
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
        ang = out * flow + (math.pi / 2) * (1 - flow) + rnd.uniform(-0.35, 0.35)
        ln = rnd.uniform(*length) * SS
        tone = rnd.choice(tones)
        d.line(
            [(x, y), (x + math.cos(ang) * ln, y + math.sin(ang) * ln)],
            fill=tone + (alpha,),
            width=max(1, SS - 1),
        )
    clipped = Image.new("RGBA", img.size, (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), mask)
    img.alpha_composite(clipped)


def _tufts(d, cx, cy, rx, ry, a0, a1, n, size, fill, seed):
    """Little pointed tufts along an elliptical edge, from angle a0 to a1 (degrees)."""
    rnd = random.Random(seed)
    for i in range(n):
        t = math.radians(a0 + (a1 - a0) * (i + rnd.uniform(0.2, 0.8)) / n)
        ex, ey = cx + rx * math.cos(t), cy + ry * math.sin(t)
        s = size * rnd.uniform(0.7, 1.25)
        nx, ny = math.cos(t), math.sin(t)
        tx, ty = -ny, nx
        tip = (ex + nx * s * 1.4 + tx * s * 0.35, ey + ny * s * 1.4 + ty * s * 0.35)
        d.polygon(
            _p([(ex - tx * s * 0.6 - nx * 2, ey - ty * s * 0.6 - ny * 2), tip, (ex + tx * s * 0.6 - nx * 2, ey + ty * s * 0.6 - ny * 2)]),
            fill=fill,
        )


# ---------- body: tail, tailcoat, shirt, bow tie, arms ----------


def _tail(img):
    d = ImageDraw.Draw(img)
    pts = []
    for i in range(16):
        t = i / 15
        pts.append((206 + 34 * math.sin(t * 2.1), 284 - 150 * t, 21 - 7 * t))
    for x, y, r in pts:
        _ell(d, x, y, r + 1.5, r + 1.5, INK)
    for i, (x, y, r) in enumerate(pts):
        _ell(d, x, y, r, r, MASK if (i // 3) % 2 else FUR)
    m = _mask(lambda md: [_ell(md, x, y, r, r, 255) for x, y, r in pts])
    _rim(img, m, FUR_DEEP, 6)
    _strokes(img, m, 7, [FUR_LIGHT, FUR_DARK], 3000, (180, 200), flow=0.4)
    tip = pts[-1]
    _tufts(ImageDraw.Draw(img), tip[0], tip[1], tip[2], tip[2], 180, 360, 7, 4, MASK, 8)


def _coat(img):
    d = ImageDraw.Draw(img)
    # Shoulders and tailcoat
    coat = _mask(lambda m: _ell(m, 128, 286, 118, 92, 255))
    _paint(img, coat, JACKET)
    _light(img, coat, 70, 230, 50, 40, JACKET_SHEEN, 150)
    _light(img, coat, 190, 232, 40, 34, JACKET_SHEEN, 90)
    # Shirt front (a V under the chin) with a pleated bib
    d.polygon(_p([(98, 190), (158, 190), (128, 268)]), fill=SHIRT)
    for x in (120, 128, 136):
        d.line(_p([(x, 204), (128 + (x - 128) * 0.4, 258)]), fill=(206, 199, 184), width=SS)
    # Satin lapels: two shapes per side, the upper one catching the light
    for side, sheen in ((_same, 120), (_mirror, 70)):
        lapel = _mask(lambda m, s=side: m.polygon(_p(s([(60, 214), (98, 188), (124, 262), (104, 288), (74, 288)])), fill=255))
        _paint(img, lapel, (30, 27, 25))
        _light(img, lapel, 84 if side is _same else 172, 214, 20, 30, (96, 88, 76), sheen)
        d.line(_p(side([(98, 188), (124, 262)])), fill=INK, width=2 * SS)
    # Gold bow tie with art deco pleats
    for side in (_same, _mirror):
        wing = side([(128, 196), (100, 182), (96, 200), (100, 214), (128, 202)])
        d.polygon(_p(wing), fill=GOLD_DARK)
        inner = side([(126, 197), (103, 186), (100, 200), (103, 210), (126, 201)])
        d.polygon(_p(inner), fill=GOLD)
        for k in (0, 1):
            y0 = 192 + k * 8
            d.line(_p(side([(104, y0), (120, 197 + k * 2)])), fill=GOLD_DARK, width=SS)
        d.line(_p(side([(103, 187), (114, 192)])), fill=GOLD_LIGHT, width=SS)
    d.rounded_rectangle(_box(121, 193, 135, 206), radius=2 * SS, fill=GOLD_DARK)
    d.rounded_rectangle(_box(123, 194, 133, 204), radius=2 * SS, fill=GOLD_LIGHT)
    # Boutonniere: a small gold diamond pin on the left lapel
    d.polygon(_p([(84, 224), (90, 232), (84, 240), (78, 232)]), fill=GOLD_DARK)
    d.polygon(_p([(84, 227), (88, 232), (84, 237), (80, 232)]), fill=GOLD_LIGHT)


def _limb(d, a, c, b, w0, w1, fill, n=22):
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t**2 * b[0]
        y = (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t**2 * b[1]
        r = (w0 + (w1 - w0) * t) / 2
        _ell(d, x, y, r, r, fill)


def _paw(img, x, y, flip):
    """A dark paw seen from above, fingers curled over the opposite sleeve."""
    d = ImageDraw.Draw(img)
    _ell(d, x, y, 17, 13, INK)
    _ell(d, x, y, 15.5, 11.5, PAW)
    m = _mask(lambda md: _ell(md, x, y, 15.5, 11.5, 255))
    _light(img, m, x - 4, y - 6, 10, 5, (124, 118, 110), 150)
    _strokes(img, m, int(x), [(120, 114, 106), (40, 36, 34)], 500, (x, y - 20), length=(2, 4), alpha=110)
    for dx in (-7, 0, 7):
        d.line(_p([(x + dx, y - 2), (x + dx + (2 if flip else -2), y + 10)]), fill=INK, width=SS)
    for dx in (-10, -3.5, 3.5, 10):
        _ell(d, x + dx, y + 11, 1.6, 1.2, (190, 184, 172))


def _point(a, c, b, t):
    return (
        (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t**2 * b[0],
        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t**2 * b[1],
    )


def _sleeve(img, a, c, b, w0, w1):
    d = ImageDraw.Draw(img)
    _limb(d, a, c, b, w0 + 4, w1 + 4, (78, 70, 60))  # satin piping catches the light
    m = _mask(lambda md: _limb(md, a, c, b, w0, w1, 255))
    _paint(img, m, JACKET)
    mid = _point(a, c, b, 0.55)
    _light(img, m, mid[0], mid[1] - w0 * 0.3, 30, 8, JACKET_SHEEN, 190)
    # Fold creases
    for t in (0.35, 0.62):
        x, y = _point(a, c, b, t)
        d.arc(_box(x - 8, y - 10, x + 8, y + 6), 200, 300, fill=(48, 44, 40), width=SS)
    # White cuff band with a gold cufflink, then the paw on top
    cx, cy = _point(a, c, b, 0.9)
    _ell(d, cx, cy, w1 / 2 - 1, w1 / 2 + 1, (150, 144, 132))
    _ell(d, cx, cy, w1 / 2 - 2.5, w1 / 2, SHIRT)
    _ell(d, cx, cy + w1 / 2 - 4, 3, 3, GOLD_DARK)
    _ell(d, cx - 0.5, cy + w1 / 2 - 4.5, 1.8, 1.8, GOLD_LIGHT)


def _arms(img):
    # Crossed arms: back arm (left shoulder -> right), then the front arm on top.
    # Each paw rests on the other arm, so both paws are drawn last.
    _sleeve(img, (52, 224), (108, 258), (166, 242), 36, 26)
    _sleeve(img, (204, 222), (148, 266), (90, 252), 38, 28)
    _paw(img, 76, 250, True)
    _paw(img, 176, 238, False)


# ---------- head ----------

HEAD = (128, 112, 86, 68)


def _head_base(img):
    d = ImageDraw.Draw(img)
    cx, cy, rx, ry = HEAD
    # Ears: dark rim, pale fur, deep inner ear with a few hairs
    for side in (_same, _mirror):
        d.polygon(_p(side([(46, 94), (56, 10), (116, 56)])), fill=INK)
        d.polygon(_p(side([(51, 88), (59, 19), (108, 57)])), fill=FUR)
        d.line(_p(side([(52, 86), (59, 21), (106, 57)])), fill=FUR_LIGHT, width=3 * SS)
        d.polygon(_p(side([(59, 78), (63, 32), (98, 58)])), fill=EAR_IN)
        for k in range(5):
            d.line(_p(side([(64 + k * 4, 70 - k * 2), (70 + k * 3, 50 + k * 2)])), fill=(200, 194, 184), width=SS)
    # Cheek ruffs, tufted
    for side in (_same, _mirror):
        d.polygon(_p(side([(46, 110), (4, 154), (34, 150), (14, 176), (66, 164)])), fill=INK)
        d.polygon(_p(side([(49, 114), (10, 152), (38, 148), (21, 171), (67, 160)])), fill=(220, 214, 203))
    # Skull with a tufted silhouette
    for a0, a1 in ((180, 360),):
        _tufts(d, cx, cy, rx - 2, ry - 2, a0, a1, 18, 4, FUR_DARK, 11)
    _ell(d, cx, cy, rx, ry, FUR)
    head = _mask(lambda m: _ell(m, cx, cy, rx - 1, ry - 1, 255))
    _light(img, head, 100, 70, 60, 34, FUR_LIGHT, 150)
    _rim(img, head, FUR_DEEP, 9, 0.9)
    _strokes(img, head, 2, [FUR_DARK, FUR_LIGHT, FUR_DEEP], 16000, (cx, cy + 28), length=(3, 8))
    ruffs = _mask(lambda m: [m.polygon(_p(s([(49, 114), (10, 152), (38, 148), (21, 171), (67, 160)])), fill=255) for s in (_same, _mirror)])
    _rim(img, ruffs, (150, 144, 136), 5, 0.9)
    _strokes(img, ruffs, 4, [(240, 236, 226), (170, 164, 154)], 3000, (128, 140), length=(3, 7))


def _mask_shape(side):
    return side([(36, 120), (56, 98), (90, 90), (121, 101), (127, 125), (113, 146), (78, 148), (48, 140)])


def _head_features(img, mood):
    d = ImageDraw.Draw(img)
    # Forehead stripe, soft-edged
    stripe = _mask(lambda m: m.polygon(_p([(119, 42), (137, 42), (133, 100), (123, 100)]), fill=255)).filter(ImageFilter.GaussianBlur(2 * SS))
    _paint(img, stripe, FUR_DEEP, 220)
    # Bandit mask with soft edges and a darker core
    mask = _mask(lambda m: [m.polygon(_p(_mask_shape(s)), fill=255) for s in (_same, _mirror)])
    _paint(img, mask.filter(ImageFilter.GaussianBlur(2.2 * SS)), MASK)
    core = _mask(lambda m: [_ell(m, x, 118, 24, 18, 255) for x in (94, 162)]).filter(ImageFilter.GaussianBlur(5 * SS))
    _paint(img, core, INK, 200)
    # White muzzle with a little volume
    muzzle = _mask(lambda m: (_ell(m, 128, 152, 39, 28, 255), m.polygon(_p([(108, 126), (148, 126), (138, 104), (118, 104)]), fill=255)))
    _paint(img, muzzle.filter(ImageFilter.GaussianBlur(1.2 * SS)), WHITE)
    _rim(img, muzzle, (196, 189, 176), 6, 0.8)
    _strokes(img, muzzle, 5, [(214, 207, 196)], 2200, (128, 150), length=(2, 5), alpha=90)

    # Brows (pale fur over the mask). Tilt: inner ends low = grumpy.
    brow = {"normal": (8, 8), "judge": (10, -7), "happy": (6, 6), "wow": (-7, -7), "wink": (6, 2), "blink": (6, 6)}[mood]
    for side, tilt in ((_same, brow[0]), (_mirror, brow[1])):
        shape = side([(62, 92), (82, 79 - tilt / 2), (117, 90 + tilt), (115, 98 + tilt), (84, 89 - tilt / 2), (64, 99)])
        d.polygon(_p(shape), fill=WHITE)
        for k in range(6):
            t = k / 5
            x = 66 + 46 * t
            y = 92 - 10 * math.sin(t * math.pi) + tilt * t
            d.line(_p(side([(x, y + 3), (x + 5, y - 1)])), fill=(208, 202, 190), width=SS)

    # Eyes: (openness 0..1, inner lid drop) per side
    eyes = {
        "normal": ((0.55, 5), (0.55, 5)),
        "judge": ((0.32, 6), (0.78, 0)),
        "happy": ((0.45, 3), (0.45, 3)),
        "wow": ((1.0, 0), (1.0, 0)),
        "wink": ((0.0, 0), (0.62, 3)),
        "blink": ((0.0, 0), (0.0, 0)),
    }[mood]
    for (cx, mirror), (open_, drop) in zip(((96, False), (160, True)), eyes):
        if open_ <= 0.01:
            box = _box(cx - 14, 110, cx + 14, 128)
            d.arc(box, 200, 340, fill=INK, width=4 * SS)
            d.arc(box, 205, 335, fill=(150, 144, 134), width=SS)
            for k in (-8, -2, 4):
                d.line(_p([(cx + k, 117), (cx + k - 2, 121)]), fill=INK, width=SS)
            continue
        d.ellipse(_box(cx - 14, 106, cx + 14, 130), fill=INK)
        _ell(d, cx, 118, 13, 11, (236, 228, 212))
        px = cx + (2 if not mirror else -2)
        # Amber iris with a darker ring, then the pupil
        _ell(d, px, 119, 8.5, 9, IRIS_DARK)
        _ell(d, px, 119.5, 7, 7.5, IRIS)
        iris = _mask(lambda m, x=px: _ell(m, x, 119.5, 7, 7.5, 255))
        _light(img, iris, px, 124, 6, 4, GOLD_LIGHT, 200)
        _ell(d, px, 119, 4.2, 5, INK)
        _ell(d, px + 3, 115.5, 2.2, 2.2, (255, 255, 255))
        _ell(d, px - 2.5, 122.5, 1, 1, (255, 248, 230))
        # Upper lid covers the top of the eye, lower on the inner side (grumpy)
        lid_y = 107 + (1 - open_) * 20
        inner_x = cx + (14 if not mirror else -14)
        outer_x = cx - (14 if not mirror else -14)
        d.polygon(
            _p([(outer_x - 2, 103), (inner_x + (2 if not mirror else -2), 103), (inner_x, lid_y + drop), (outer_x, lid_y - drop / 2)]),
            fill=MASK,
        )
        d.line(_p([(outer_x, lid_y - drop / 2), (inner_x, lid_y + drop)]), fill=INK, width=3 * SS)
        d.line(_p([(outer_x + 2, lid_y - drop / 2 + 3), (inner_x - 2, lid_y + drop + 3)]), fill=(70, 50, 30), width=SS)
        # Lower lid crease
        d.arc(_box(cx - 12, 116, cx + 12, 133), 25, 155, fill=(58, 54, 52), width=SS)

    # Nose: glossy
    _ell(d, 128, 140, 13, 8.5, INK)
    nose = _mask(lambda m: _ell(m, 128, 140, 13, 8.5, 255))
    _light(img, nose, 123, 136, 6, 3, (120, 116, 118), 220)
    _ell(d, 122, 137, 2.6, 1.6, (170, 166, 168))
    d.line(_p([(128, 148), (128, 156)]), fill=INK, width=2 * SS)

    # Mouth
    if mood == "wow":
        _ell(d, 128, 164, 6, 7, INK)
        _ell(d, 128, 167, 3.5, 3, (120, 54, 52))
    elif mood in ("happy", "wink"):
        d.arc(_box(114, 146, 148, 166), 20, 120, fill=INK, width=2 * SS)  # smirk to one side
        d.line(_p([(116, 158), (128, 156)]), fill=INK, width=2 * SS)
        _ell(d, 146, 152, 1.6, 1.6, INK)
    else:
        d.arc(_box(112, 157, 144, 177), 210, 330, fill=INK, width=2 * SS)  # frown
    # Whisker dots and whiskers
    for side in (_same, _mirror):
        for x, y in ((108, 152), (112, 158), (106, 160)):
            _ell(d, *(side([(x, y)])[0]), 1, 1, (150, 142, 132))
        for dy, ang in ((0, -9), (5, 0), (10, 9)):
            d.line(_p(side([(100, 150 + dy), (44, 145 + dy + ang)])), fill=(236, 230, 218), width=SS)


@cache
def _layers():
    """Static parts (tail, coat, arms, head base) drawn once."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _tail(img)
    _coat(img)
    _arms(img)
    _head_base(img)
    return img


@cache
def render(mood: str = "normal", height: int = BASE_H) -> Image.Image:
    mood = mood if mood in MOODS else "normal"
    img = _layers().copy()
    _head_features(img, mood)
    img = img.filter(ImageFilter.GaussianBlur(SS * 0.2))
    width = round(BASE_W * height / BASE_H)
    return img.resize((width, height), Image.LANCZOS)


if __name__ == "__main__":
    import sys

    sheet = Image.new("RGBA", (BASE_W * len(MOODS), BASE_H), (14, 12, 10, 255))
    for i, m in enumerate(MOODS):
        sheet.alpha_composite(render(m), (i * BASE_W, 0))
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else "blight_sheet.png")
    print("ok")
