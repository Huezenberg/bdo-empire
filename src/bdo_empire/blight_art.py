# blight_art.py
"""Blight, the grumpy raccoon: a soft illustrated portrait drawn with Pillow.

Everything is drawn from shapes (no external art), supersampled and scaled down
for smooth edges. `render(mood)` returns an RGBA image of BASE_W x BASE_H.

Moods: normal (grumpy, half-closed lids), judge (one eye squinting, one brow up),
happy (smug smirk), wow (eyes wide open), wink and blink.
"""

import math
import random
from functools import cache

from PIL import Image, ImageDraw, ImageFilter

BASE_W, BASE_H = 256, 288
SS = 4  # supersampling factor

FUR = (168, 167, 174)
FUR_DARK = (128, 127, 134)
FUR_LIGHT = (214, 213, 218)
WHITE = (244, 243, 246)
MASK = (46, 45, 52)
INK = (30, 29, 34)
OUTLINE = (84, 83, 90)
EAR_IN = (58, 56, 62)
PAW = (62, 60, 66)

MOODS = ("normal", "judge", "happy", "wow", "wink", "blink")


def _p(points):
    return [(x * SS, y * SS) for x, y in points]


def _box(x0, y0, x1, y1):
    return [x0 * SS, y0 * SS, x1 * SS, y1 * SS]


def _mirror(points):
    return [(BASE_W - x, y) for x, y in points]


def _ellipse_center(d, cx, cy, rx, ry, fill, outline=None, width=0):
    d.ellipse(
        _box(cx - rx, cy - ry, cx + rx, cy + ry),
        fill=fill,
        outline=outline,
        width=width * SS,
    )


def _thick(d, a, b, width, fill):
    d.line(_p([a, b]), fill=fill, width=width * SS)
    for x, y in (a, b):
        _ellipse_center(d, x, y, width / 2, width / 2, fill)


def _fur(img, region_mask, seed, tones, count):
    """Short random strokes inside a mask: a cheap hand-drawn fur texture."""
    rnd = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = img.size
    for _ in range(count):
        x, y = rnd.randrange(w), rnd.randrange(h)
        if not region_mask.getpixel((x, y)):
            continue
        ang = rnd.uniform(-0.6, 0.6) + math.pi / 2
        ln = rnd.uniform(3, 7) * SS
        tone = rnd.choice(tones)
        d.line(
            [(x, y), (x + math.cos(ang) * ln, y + math.sin(ang) * ln)],
            fill=tone + (110,),
            width=SS,
        )
    clipped = Image.new("RGBA", img.size, (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), region_mask)
    img.alpha_composite(clipped)


def _shape_mask(draw_fn):
    m = Image.new("L", (BASE_W * SS, BASE_H * SS), 0)
    draw_fn(ImageDraw.Draw(m))
    return m


def _tail(d):
    # Curved tail behind the body, bottom right, with dark rings.
    pts = []
    for i in range(14):
        t = i / 13
        x = 168 + 56 * math.sin(t * 1.3)
        y = 280 - 110 * t
        pts.append((x, y, 19 - 3 * t))
    for i, (x, y, r) in enumerate(pts):
        color = MASK if (i // 2) % 2 else FUR_LIGHT
        _ellipse_center(d, x, y, r + 2, r + 2, OUTLINE)
        _ellipse_center(d, x, y, r, r, color)


def _body(d):
    _ellipse_center(d, 128, 246, 76, 72, FUR, OUTLINE, 2)
    _ellipse_center(d, 128, 258, 48, 50, FUR_LIGHT)


def _limb(d, a, c, b, w0, w1, fill):
    """A tapered, slightly curved limb along a quadratic curve a -> b (control c)."""
    n = 18
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t**2 * b[0]
        y = (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t**2 * b[1]
        r = (w0 + (w1 - w0) * t) / 2
        _ellipse_center(d, x, y, r, r, fill)


def _paw(d, x, y, flip):
    _ellipse_center(d, x, y, 15, 12, OUTLINE)
    _ellipse_center(d, x, y, 13.5, 10.5, PAW)
    for dx in (-6, 0, 6):
        d.line(
            _p([(x + dx, y - 4), (x + dx + (2 if flip else -2), y + 8)]),
            fill=INK,
            width=SS,
        )


def _arms(d):
    # Crossed arms over the chest: back arm (left shoulder -> right), then front arm on top.
    _limb(d, (62, 214), (110, 250), (166, 236), 38, 28, OUTLINE)
    _limb(d, (62, 214), (110, 250), (166, 236), 34, 24, FUR_DARK)
    _paw(d, 170, 234, False)
    _limb(d, (194, 212), (146, 256), (92, 244), 40, 30, OUTLINE)
    _limb(d, (194, 212), (146, 256), (92, 244), 36, 26, FUR)
    _paw(d, 86, 242, True)


def _head_base(d):
    # Ears
    for side in (lambda p: p, _mirror):
        d.polygon(_p(side([(48, 92), (58, 14), (114, 56)])), fill=OUTLINE)
        d.polygon(_p(side([(53, 86), (61, 22), (106, 57)])), fill=WHITE)
        d.polygon(_p(side([(60, 76), (64, 34), (96, 58)])), fill=EAR_IN)
    # Cheek fluff
    for side in (lambda p: p, _mirror):
        d.polygon(
            _p(side([(44, 112), (6, 152), (36, 150), (18, 172), (64, 162)])),
            fill=OUTLINE,
        )
        d.polygon(
            _p(side([(48, 116), (12, 150), (40, 148), (24, 168), (66, 158)])),
            fill=WHITE,
        )
    _ellipse_center(d, 128, 112, 88, 70, FUR, OUTLINE, 2)


def _head_features(d, mood):
    # Forehead stripe
    d.polygon(_p([(120, 44), (136, 44), (132, 98), (124, 98)]), fill=FUR_DARK)
    # Bandit mask
    for side in (lambda p: p, _mirror):
        d.polygon(
            _p(
                side(
                    [
                        (40, 118),
                        (58, 98),
                        (90, 92),
                        (120, 102),
                        (126, 124),
                        (112, 144),
                        (78, 146),
                        (50, 138),
                    ]
                )
            ),
            fill=MASK,
        )
    # White muzzle
    _ellipse_center(d, 128, 150, 38, 28, WHITE)
    d.polygon(_p([(108, 124), (148, 124), (138, 104), (118, 104)]), fill=WHITE)

    # Brows (white fur over the mask): angry = inner ends low
    brow = {
        "normal": (8, 8),
        "judge": (10, -6),
        "happy": (6, 6),
        "wow": (-6, -6),
        "wink": (6, 2),
        "blink": (6, 6),
    }[mood]
    for side, tilt in ((lambda p: p, brow[0]), (_mirror, brow[1])):
        d.polygon(
            _p(
                side(
                    [
                        (64, 92 - 0),
                        (82, 80 - tilt / 2),
                        (116, 90 + tilt),
                        (114, 98 + tilt),
                        (84, 90 - tilt / 2),
                        (66, 98),
                    ]
                )
            ),
            fill=WHITE,
        )

    # Eyes: (openness 0..1, inner lid drop) per side
    eyes = {
        "normal": ((0.55, 5), (0.55, 5)),
        "judge": ((0.35, 6), (0.75, 0)),
        "happy": ((0.45, 3), (0.45, 3)),
        "wow": ((1.0, 0), (1.0, 0)),
        "wink": ((0.0, 0), (0.6, 3)),
        "blink": ((0.0, 0), (0.0, 0)),
    }[mood]
    for (cx, mirror), (open_, drop) in zip(((96, False), (160, True)), eyes):
        if open_ <= 0.01:
            # closed: a curved lash line
            box = _box(cx - 13, 112, cx + 13, 126)
            d.arc(box, 200, 340, fill=WHITE, width=3 * SS)
            continue
        _ellipse_center(d, cx, 118, 13, 11, WHITE)
        _ellipse_center(d, cx + (2 if not mirror else -2), 119, 6.5, 7.5, INK)
        _ellipse_center(d, cx + (4 if not mirror else 0), 116, 2, 2, (255, 255, 255))
        # Upper lid: covers the top of the eye, lower on the inner side (grumpy)
        lid_y = 107 + (1 - open_) * 20
        inner_x = cx + (13 if not mirror else -13)
        outer_x = cx - (13 if not mirror else -13)
        d.polygon(
            _p(
                [
                    (outer_x - 2, 104),
                    (inner_x + (2 if not mirror else -2), 104),
                    (inner_x, lid_y + drop),
                    (outer_x, lid_y - drop / 2),
                ]
            ),
            fill=MASK,
        )
        d.line(
            _p([(outer_x, lid_y - drop / 2), (inner_x, lid_y + drop)]),
            fill=INK,
            width=2 * SS,
        )

    # Nose
    _ellipse_center(d, 128, 140, 12, 8, INK)
    _ellipse_center(d, 124, 137, 3, 2, (110, 110, 118))
    d.line(_p([(128, 147), (128, 155)]), fill=INK, width=2 * SS)

    # Mouth
    if mood == "wow":
        _ellipse_center(d, 128, 163, 5, 6, INK)
    elif mood in ("happy", "wink"):
        d.arc(
            _box(116, 146, 146, 164), 20, 120, fill=INK, width=2 * SS
        )  # smirk to one side
        d.line(_p([(118, 158), (128, 156)]), fill=INK, width=2 * SS)
    else:
        d.arc(_box(114, 156, 142, 176), 210, 330, fill=INK, width=2 * SS)  # frown

    # Whiskers
    for side in (lambda p: p, _mirror):
        for dy, ang in ((0, -8), (5, 0), (10, 8)):
            d.line(
                _p(side([(100, 150 + dy), (52, 146 + dy + ang)])),
                fill=(225, 225, 230),
                width=SS,
            )


@cache
def _layers():
    """Static parts (tail, body, arms, head base) with fur texture, drawn once."""
    img = Image.new("RGBA", (BASE_W * SS, BASE_H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    _tail(d)
    _body(d)
    body_mask = _shape_mask(lambda m: _ellipse_center(m, 128, 246, 74, 70, 255))
    _fur(img, body_mask, 1, [FUR_DARK, FUR_LIGHT], 9000)
    _arms(d)
    _head_base(d)
    head_mask = _shape_mask(lambda m: _ellipse_center(m, 128, 112, 86, 68, 255))
    _fur(img, head_mask, 2, [FUR_DARK, FUR_LIGHT], 9000)
    return img


@cache
def render(mood: str = "normal", height: int = BASE_H) -> Image.Image:
    mood = mood if mood in MOODS else "normal"
    img = _layers().copy()
    _head_features(ImageDraw.Draw(img), mood)
    img = img.filter(ImageFilter.GaussianBlur(SS * 0.25))
    width = round(BASE_W * height / BASE_H)
    return img.resize((width, height), Image.LANCZOS)


if __name__ == "__main__":
    sheet = Image.new("RGBA", (BASE_W * len(MOODS), BASE_H), (40, 36, 30, 255))
    for i, m in enumerate(MOODS):
        sheet.alpha_composite(render(m), (i * BASE_W, 0))
    sheet.save("/tmp/blight_sheet.png")
    print("ok")
