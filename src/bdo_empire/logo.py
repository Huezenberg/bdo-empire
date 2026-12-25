# logo.py
"""The BDO Empire mark: an art-deco gold "H" (for Huezenberg) set in a black faceted gem.

Drawn with Pillow from the bundled Marcellus SC font. `render(size)` returns a
transparent RGBA square; `save_ico(path)` writes a Windows icon with simpler
artwork at the small sizes so it stays legible at 16-32 px.
"""

import math
from functools import cache
from itertools import pairwise
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from bdo_empire.deco import assets_dir

S = 1024  # drawing size
GOLD_HI = (240, 214, 150)
GOLD = (190, 152, 84)
GOLD_LO = (110, 84, 40)
GOLD_DEEP = (64, 48, 24)
BLACK = (12, 11, 10)
BLACK_HI = (30, 27, 24)

# vertical gem: pointed top and bottom, stepped shoulders
GEM = [
    (512, 22),
    (640, 132),
    (786, 132),
    (786, 254),
    (902, 354),
    (902, 670),
    (786, 770),
    (786, 892),
    (640, 892),
    (512, 1002),
    (384, 892),
    (238, 892),
    (238, 770),
    (122, 670),
    (122, 354),
    (238, 254),
    (238, 132),
    (384, 132),
]


def _inset(points, d):
    """Shrink a polygon towards the centre by roughly d px."""
    cx = sum(x for x, _ in points) / len(points)
    cy = sum(y for _, y in points) / len(points)
    out = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy) or 1
        k = (ln - d) / ln
        out.append((cx + dx * k, cy + dy * k))
    return out


def _mask(points):
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).polygon(points, fill=255)
    return m


def _vgrad(stops):
    """Vertical gradient image from [(t, rgb), ...]."""
    col = Image.new("RGB", (1, S))
    px = col.load()
    for y in range(S):
        t = y / (S - 1)
        for (t0, c0), (t1, c1) in pairwise(stops):
            if t0 <= t <= t1:
                f = (t - t0) / ((t1 - t0) or 1)
                px[0, y] = tuple(
                    round(a + (b - a) * f) for a, b in zip(c0, c1, strict=False)
                )
                break
    return col.resize((S, S))


GOLD_GRAD = [(0, GOLD_HI), (0.35, GOLD), (0.55, GOLD_HI), (0.8, GOLD_LO), (1, GOLD)]


def _glyph_mask(size_px, y_off=0):
    font = ImageFont.truetype(
        str(assets_dir() / "fonts" / "MarcellusSC-Regular.ttf"), size_px
    )
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)
    box = d.textbbox((0, 0), "H", font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    d.text(
        ((S - w) / 2 - box[0], (S - h) / 2 - box[1] + y_off), "H", font=font, fill=255
    )
    return m


def _gold(mask):
    layer = _vgrad(GOLD_GRAD).convert("RGBA")
    layer.putalpha(mask)
    return layer


@cache
def _full():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    outer = _mask(GEM)
    rim_in = _mask(_inset(GEM, 30))
    line_out = _mask(_inset(GEM, 52))
    line_in = _mask(_inset(GEM, 62))
    # drop shadow
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    shadow.putalpha(outer.filter(ImageFilter.GaussianBlur(18)).point(lambda v: v * 0.6))
    img.alpha_composite(shadow, (0, 10))
    # gold rim and black body
    img.alpha_composite(_gold(outer))
    body = _vgrad([(0, BLACK_HI), (0.5, BLACK), (1, (6, 5, 5))]).convert("RGBA")
    body.putalpha(rim_in)
    img.alpha_composite(body)
    # sunburst rising from the bottom point, clipped to the body
    rays = Image.new("L", (S, S), 0)
    rd = ImageDraw.Draw(rays)
    ox, oy = 512, 940
    for k in range(-8, 9):
        a = math.radians(-90 + k * 9.5)
        a0, a1 = a - math.radians(1.6), a + math.radians(1.6)
        rd.polygon(
            [
                (ox, oy),
                (ox + math.cos(a0) * 1100, oy + math.sin(a0) * 1100),
                (ox + math.cos(a1) * 1100, oy + math.sin(a1) * 1100),
            ],
            fill=70 if k % 2 else 40,
        )
    fade = _vgrad([(0, (0, 0, 0)), (0.3, (60, 60, 60)), (1, (255, 255, 255))]).convert(
        "L"
    )
    rays = ImageChops.multiply(ImageChops.multiply(rays, fade), line_in)
    glow = Image.new("RGBA", (S, S), (*GOLD, 0))
    glow.putalpha(rays)
    img.alpha_composite(glow)
    # thin inner gold line
    img.alpha_composite(_gold(ImageChops.subtract(line_out, line_in)))
    # deco bars at the waist of the H
    bars = Image.new("L", (S, S), 0)
    bd = ImageDraw.Draw(bars)
    for y, h in ((486, 10), (512, 18), (546, 10)):
        bd.rectangle([150, y, 300, y + h], fill=255)
        bd.rectangle([S - 300, y, S - 150, y + h], fill=255)
    bars = ImageChops.multiply(bars, line_in)
    img.alpha_composite(_gold(bars))
    # tip jewels
    jew = Image.new("L", (S, S), 0)
    jd = ImageDraw.Draw(jew)
    for cy in (118, 906):
        jd.polygon([(512, cy - 34), (540, cy), (512, cy + 34), (484, cy)], fill=255)
    img.alpha_composite(_gold(jew))
    # the H: dark outline, gold gradient fill, thin bright inline
    glyph = _glyph_mask(600, 6)
    out = glyph.filter(ImageFilter.MaxFilter(25))
    edge = Image.new("RGBA", (S, S), (*GOLD_DEEP, 0))
    edge.putalpha(out)
    img.alpha_composite(edge)
    sep = Image.new("RGBA", (S, S), (*BLACK, 0))
    sep.putalpha(glyph.filter(ImageFilter.MaxFilter(13)))
    img.alpha_composite(sep)
    img.alpha_composite(_gold(glyph))
    inner = ImageChops.subtract(
        glyph.filter(ImageFilter.MinFilter(15)), glyph.filter(ImageFilter.MinFilter(23))
    )
    hi = Image.new("RGBA", (S, S), (*GOLD_HI, 0))
    hi.putalpha(inner.point(lambda v: v * 0.8))
    img.alpha_composite(hi)
    return img


@cache
def _small():
    """Fewer details for 16-48 px: gem, thick rim and a bold H."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    outer = _mask(GEM)
    img.alpha_composite(_gold(outer))
    body = Image.new("RGBA", (S, S), (*BLACK, 0))
    body.putalpha(_mask(_inset(GEM, 64)))
    img.alpha_composite(body)
    glyph = _glyph_mask(580, 6).filter(ImageFilter.MaxFilter(31))
    img.alpha_composite(_gold(glyph))
    return img


def render(size: int = 256, simple: bool | None = None) -> Image.Image:
    if simple is None:
        simple = size <= 48
    return (_small() if simple else _full()).resize((size, size), Image.LANCZOS)


def save_ico(path) -> Path:
    path = Path(path)
    sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    imgs = [render(s) for s in sizes]
    imgs[-1].save(path, sizes=[(s, s) for s in sizes], append_images=imgs[:-1])
    return path


if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "installer/logo.ico"
    print(save_ico(target))
