# deco.py
"""The visual world of the drawn art and of the original optimizer window: Art Deco,
aged gold on lacquer black.

Palette, bundled fonts, the customtkinter theme, and every ornament and icon, drawn with
Pillow in one gold line so nothing depends on emoji or installed fonts.
"""

import math
import sys
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

# ---------- palette ----------
INK = "#0c0b09"  # window ground
PANEL = "#15130f"  # plates and lists
RAISED = "#1d1a15"  # cards, inputs
RAISED_HOVER = "#27231b"
LINE = "#3a3226"  # quiet hairlines
GOLD = "#b8964f"  # aged gold: lines, primary fills
GOLD_HI = "#dcc07e"  # lit gold: current step, key numbers
GOLD_LO = "#6e5a30"  # oxidised gold: inactive lines
GOLD_DEEP = "#4a3c20"
IVORY = "#ece3cf"  # primary text
TAUPE = "#a2967e"  # secondary text
DIM = "#6f6656"  # disabled, placeholders
GAIN = "#8fb39a"  # verdigris
LOSS = "#c8644e"  # garnet
AMBER = "#d2a54a"

EASE_COLORS = (GAIN, AMBER, LOSS)
# Item grades keep their game meaning, toned to sit on black and gold.
GRADE_COLORS = ["#7d7566", "#8fb36e", "#6f9fd8", "#d9b24c", "#d98a4a", "#c8564a"]

DISPLAY = "Marcellus SC"
BODY = "Jost"


def rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def assets_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "bdo_empire" / "assets"


# ---------- fonts and theme ----------
def load_fonts() -> None:
    import customtkinter as ctk

    for f in ("MarcellusSC-Regular.ttf", "Jost-Regular.ttf", "Jost-Bold.ttf"):
        path = assets_dir() / "fonts" / f
        if path.is_file():
            ctk.FontManager.load_font(str(path))


def apply_theme() -> None:
    """Restyle every customtkinter widget before any is created."""
    import customtkinter as ctk

    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    t = ctk.ThemeManager.theme

    def c(v):
        return [v, v]

    t["CTk"]["fg_color"] = c(INK)
    t["CTkToplevel"]["fg_color"] = c(INK)
    t["CTkFrame"].update(corner_radius=0, border_width=0, fg_color=c(PANEL), top_fg_color=c(RAISED), border_color=c(LINE))
    t["CTkButton"].update(
        corner_radius=0,
        border_width=1,
        fg_color=c(RAISED),
        hover_color=c(RAISED_HOVER),
        border_color=c(GOLD_LO),
        text_color=c(IVORY),
        text_color_disabled=c(DIM),
    )
    t["CTkLabel"].update(corner_radius=0, fg_color="transparent", text_color=c(IVORY))
    t["CTkEntry"].update(
        corner_radius=0,
        border_width=1,
        fg_color=c(INK),
        border_color=c(GOLD_LO),
        text_color=c(IVORY),
        placeholder_text_color=c(DIM),
    )
    t["CTkCheckBox"].update(
        corner_radius=0,
        border_width=1,
        fg_color=c(GOLD),
        border_color=c(GOLD),
        hover_color=c(GOLD_HI),
        checkmark_color=c(INK),
        text_color=c(IVORY),
        text_color_disabled=c(DIM),
    )
    t["CTkSwitch"].update(
        corner_radius=0,
        border_width=2,
        button_length=6,
        fg_color=c(LINE),
        progress_color=c(GOLD),
        button_color=c(IVORY),
        button_hover_color=c(GOLD_HI),
        text_color=c(IVORY),
        text_color_disabled=c(DIM),
    )
    t["CTkRadioButton"].update(fg_color=c(GOLD), border_color=c(GOLD_LO), hover_color=c(GOLD_HI), text_color=c(IVORY))
    t["CTkProgressBar"].update(corner_radius=0, border_width=0, fg_color=c(LINE), progress_color=c(GOLD), border_color=c(LINE))
    t["CTkSlider"].update(
        corner_radius=0,
        button_corner_radius=0,
        border_width=6,
        button_length=6,
        fg_color=c(LINE),
        progress_color=c(GOLD),
        button_color=c(GOLD_HI),
        button_hover_color=c(IVORY),
    )
    t["CTkOptionMenu"].update(
        corner_radius=0,
        fg_color=c(RAISED),
        button_color=c(GOLD_DEEP),
        button_hover_color=c(GOLD_LO),
        text_color=c(IVORY),
        text_color_disabled=c(DIM),
    )
    t["CTkComboBox"].update(
        corner_radius=0,
        border_width=1,
        fg_color=c(INK),
        border_color=c(GOLD_LO),
        button_color=c(GOLD_LO),
        button_hover_color=c(GOLD),
        text_color=c(IVORY),
        text_color_disabled=c(DIM),
    )
    t["CTkScrollbar"].update(corner_radius=0, border_spacing=4, fg_color="transparent", button_color=c("#2c261c"), button_hover_color=c(GOLD_LO))
    t["CTkSegmentedButton"].update(
        corner_radius=0,
        border_width=1,
        fg_color=c(GOLD_LO),
        selected_color=c(GOLD_LO),
        selected_hover_color=c(GOLD),
        unselected_color=c(RAISED),
        unselected_hover_color=c(RAISED_HOVER),
        text_color=c(IVORY),
        text_color_disabled=c(DIM),
    )
    t["CTkTextbox"].update(corner_radius=0, fg_color=c(PANEL), border_color=c(LINE), text_color=c(IVORY))
    t["CTkScrollableFrame"]["label_fg_color"] = c(PANEL)
    t["DropdownMenu"].update(fg_color=c(PANEL), hover_color=c(GOLD_DEEP), text_color=c(IVORY))
    t["CTkFont"].update(family=BODY, size=14, weight="normal")


def font(size: int = 14, bold: bool = False):
    import customtkinter as ctk

    return ctk.CTkFont(family=BODY, size=size, weight="bold" if bold else "normal")


def display(size: int = 16):
    import customtkinter as ctk

    return ctk.CTkFont(family=DISPLAY, size=size)


def dark_title_bar(window) -> None:
    """Black caption with gold text on Windows 11 (silently ignored elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        dwm = ctypes.windll.dwmapi

        def setattr_(attr, value):
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))

        def colorref(h):
            r, g, b = rgb(h)
            return r | (g << 8) | (b << 16)

        setattr_(20, 1)  # immersive dark mode
        setattr_(35, colorref(INK))  # caption colour
        setattr_(36, colorref(GOLD_HI))  # caption text
        setattr_(34, colorref(GOLD_LO))  # border colour
    except (AttributeError, OSError):
        pass


# ---------- drawing helpers ----------
SS = 4


def _canvas(w, h):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def _down(img, w, h):
    return img.resize((w, h), Image.LANCZOS)


def _diamond(d, cx, cy, r, fill=None, outline=None, width=1):
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill, outline=outline, width=width * SS if outline else 0)


@cache
def diamond(size: int = 10, color: str = GOLD, filled: bool = True) -> Image.Image:
    img = _canvas(size, size)
    d = ImageDraw.Draw(img)
    r = size / 2 - 0.5
    if filled:
        _diamond(d, size / 2, size / 2, r, fill=rgb(color))
    else:
        _diamond(d, size / 2, size / 2, r, outline=rgb(color), width=1)
    return _down(img, size, size)


@cache
def divider(width: int, color: str = GOLD) -> Image.Image:
    """A hairline with a centre diamond flanked by two small ones, stepped at both ends."""
    h = 14
    img = _canvas(width, h)
    d = ImageDraw.Draw(img)
    col = rgb(color)
    cy = h / 2
    c = width / 2

    def line(x0, x1, y, w=1):
        d.line([(x0 * SS, y * SS), (x1 * SS, y * SS)], fill=col, width=w * SS // 2 + 1)

    line(2, c - 18, cy)
    line(c + 18, width - 2, cy)
    line(c - 60, c - 24, cy - 3)
    line(c + 24, c + 60, cy - 3)
    line(c - 60, c - 24, cy + 3)
    line(c + 24, c + 60, cy + 3)
    _diamond(d, c, cy, 6, fill=col)
    _diamond(d, c - 13, cy, 2.6, fill=col)
    _diamond(d, c + 13, cy, 2.6, fill=col)
    for x in (2, width - 2):
        _diamond(d, x, cy, 2.2, fill=col)
    return _down(img, width, h)


@cache
def corner(size: int = 18, color: str = GOLD, rotate: int = 0) -> Image.Image:
    """Stepped Art Deco corner bracket (top-left; rotate by 90/180/270)."""
    img = _canvas(size, size)
    d = ImageDraw.Draw(img)
    col = rgb(color)
    w = SS
    s = size * SS
    d.line([(0, s - 1), (0, 0), (s - 1, 0)], fill=col, width=w * 2)
    d.line([(5 * SS, s * 0.62), (5 * SS, 5 * SS), (s * 0.62, 5 * SS)], fill=col, width=w)
    _diamond(d, 9.5, 9.5, 2.2, fill=col)
    img = img.rotate(-rotate, expand=False)
    return _down(img, size, size)


@cache
def sunburst(w: int, h: int, color: str = GOLD, alpha: int = 46) -> Image.Image:
    """Fan of rays rising from the bottom centre, the Art Deco sunrise."""
    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    cx, cy = w * SS / 2, h * SS * 1.02
    r = math.hypot(w, h) * SS
    col = rgb(color)
    n = 22
    for i in range(n):
        a0 = math.pi + math.pi * i / n
        a1 = a0 + math.pi / n * 0.55
        pts = [(cx, cy), (cx + r * math.cos(a0), cy + r * math.sin(a0)), (cx + r * math.cos(a1), cy + r * math.sin(a1))]
        d.polygon(pts, fill=col + (alpha,))
    for k, rr in enumerate((0.34, 0.5)):
        rad = h * SS * rr * 2
        d.arc([cx - rad, cy - rad, cx + rad, cy + rad], 180, 360, fill=col + (alpha + 30 - k * 10,), width=SS)
    # Fade towards the sides and the top, so the fan has no rectangular edge.
    fade = Image.new("L", img.size, 0)
    fd = ImageDraw.Draw(fade)
    fr = min(w * 0.48, h * 1.15) * SS
    fd.ellipse([cx - fr, cy - fr, cx + fr, cy + fr], fill=255)
    fade = fade.filter(ImageFilter.GaussianBlur(fr * 0.22))
    a = img.getchannel("A")
    img.putalpha(Image.composite(a, Image.new("L", img.size, 0), fade).point(lambda v: v))
    from PIL import ImageChops

    img.putalpha(ImageChops.multiply(a, fade))
    return _down(img, w, h)


@cache
def medallion(mood: str, w: int = 150, h: int = 172) -> Image.Image:
    """Blight framed in a stepped arch, a sunburst behind him: the dialogue portrait."""
    from bdo_empire.blight_art import render

    img = _canvas(w, h)
    d = ImageDraw.Draw(img)
    S = SS
    gold, gold_lo, ink = rgb(GOLD), rgb(GOLD_LO), rgb("#100e0b")

    def arch(inset):
        x0, x1 = inset, w - inset
        top = inset
        r = (x1 - x0) / 2
        return x0, x1, top, r

    # Ground of the arch
    x0, x1, top, r = arch(6)
    shape = Image.new("L", img.size, 0)
    sd = ImageDraw.Draw(shape)
    sd.rectangle([x0 * S, (top + r) * S, x1 * S, h * S], fill=255)
    sd.pieslice([x0 * S, top * S, x1 * S, (top + 2 * r) * S], 180, 360, fill=255)
    ground = Image.new("RGBA", img.size, ink + (255,))
    img.paste(ground, (0, 0), shape)
    rays = sunburst(w, h, GOLD, 40).resize(img.size, Image.LANCZOS)
    clipped = Image.new("RGBA", img.size, (0, 0, 0, 0))
    clipped.paste(rays, (0, 0), shape)
    img.alpha_composite(clipped)
    glow = Image.new("L", img.size, 0)
    ImageDraw.Draw(glow).ellipse([w * 0.2 * S, h * 0.25 * S, w * 0.8 * S, h * 0.8 * S], fill=70)
    glow = glow.filter(ImageFilter.GaussianBlur(14 * S))
    warm = Image.new("RGBA", img.size, rgb(GOLD_LO) + (0,))
    warm.putalpha(Image.composite(glow, Image.new("L", img.size, 0), shape))
    img.alpha_composite(warm)

    # Blight, cut by the arch
    portrait = render(mood, int(h * 0.9 * S))
    px = (img.width - portrait.width) // 2
    py = img.height - portrait.height
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    layer.alpha_composite(portrait, (px, py))
    cut = Image.new("RGBA", img.size, (0, 0, 0, 0))
    cut.paste(layer, (0, 0), shape)
    img.alpha_composite(cut)

    # Stepped frame: outer and inner gold lines
    for inset, col, wd in ((2, gold, 2), (6, gold_lo, 1), (9, gold, 1)):
        x0, x1, top, r = arch(inset)
        d.line([(x0 * S, h * S), (x0 * S, (top + r) * S)], fill=col, width=wd * S)
        d.line([(x1 * S, h * S), (x1 * S, (top + r) * S)], fill=col, width=wd * S)
        d.arc([x0 * S, top * S, x1 * S, (top + 2 * r) * S], 180, 360, fill=col, width=wd * S)
    # Keystone
    _diamond(d, w / 2, 3.5, 4.5, fill=rgb(GOLD_HI))
    return _down(img, w, h)


# ---------- icons: one gold stroke, 24-unit grid ----------
def _icon_draw(name: str, d: ImageDraw.ImageDraw, u: float, col, sw: int):
    def P(*pts):
        return [(x * u, y * u) for x, y in pts]

    def L(*pts):
        d.line(P(*pts), fill=col, width=sw, joint="curve")

    def R(x0, y0, x1, y1):
        d.rectangle(P((x0, y0), (x1, y1)), outline=col, width=sw)

    def C(cx, cy, r):
        d.ellipse(P((cx - r, cy - r), (cx + r, cy + r)), outline=col, width=sw)

    def D(cx, cy, r, fill=True):
        pts = P((cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy))
        d.polygon(pts, fill=col if fill else None, outline=None if fill else col, width=0 if fill else sw)

    if name == "mochila":  # backpack
        R(5, 7, 19, 21)
        L((5, 12), (19, 12))
        R(9, 14, 15, 18)
        L((9, 7), (9, 4), (15, 4), (15, 7))
    elif name == "ritmo":  # hourglass
        L((6, 3), (18, 3))
        L((6, 21), (18, 21))
        L((7, 3), (7, 6), (12, 12), (7, 18), (7, 21))
        L((17, 3), (17, 6), (12, 12), (17, 18), (17, 21))
        D(12, 17.5, 2)
    elif name == "caravana":  # trade crate
        R(4, 8, 20, 20)
        L((4, 8), (7, 4), (17, 4), (20, 8))
        L((4, 8), (20, 20))
        L((20, 8), (4, 20))
    elif name == "compras":  # ledger
        R(5, 3, 19, 21)
        for y in (8, 12, 16):
            L((8, y), (16, y))
        D(19, 21, 3)
    elif name == "pergaminho":  # scroll
        R(6, 5, 18, 19)
        C(6, 4, 2.5)
        C(18, 20, 2.5)
        L((9, 9), (15, 9))
        L((9, 12), (15, 12))
        L((9, 15), (13, 15))
    elif name == "busca":
        C(10, 10, 6)
        L((14.5, 14.5), (20, 20))
    elif name == "moeda":
        C(12, 12, 9)
        C(12, 12, 6)
        D(12, 12, 2.5)
    elif name == "oficina":  # anvil
        L((3, 8), (21, 8), (21, 11), (16, 11), (14, 15), (17, 20), (7, 20), (10, 15), (8, 11), (5, 11), (3, 8))
    elif name == "rota":  # route arrow
        for x in (3, 7):
            L((x, 12), (x + 2, 12))
        L((11, 12), (20, 12))
        L((16, 7), (21, 12), (16, 17))
    elif name == "perda":  # falling trend
        L((3, 6), (9, 12), (13, 9), (20, 17))
        L((14, 17), (20, 17), (20, 11))
    elif name == "loja":  # market stall
        L((3, 9), (5, 4), (19, 4), (21, 9))
        for x in (3, 7.5, 12, 16.5):
            d.arc(P((x, 6.5), (x + 4.5, 11.5)), 0, 180, fill=col, width=sw)
        R(5, 11, 19, 20)
        R(9, 14, 13, 20)
    elif name == "picareta":  # pickaxe: a node
        d.arc(P((3, 3), (21, 15)), 200, 340, fill=col, width=sw)
        L((12, 4), (12, 21))
    elif name == "selo":  # wax seal: save
        for i in range(12):
            a = i * math.pi / 6
            L((12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), (12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))
        C(12, 12, 6)
        D(12, 12, 2.5)
    elif name == "abrir":  # open in another window
        R(4, 8, 16, 20)
        L((11, 13), (20, 4))
        L((14, 4), (20, 4), (20, 10))
    elif name == "mais":
        L((12, 5), (12, 19))
        L((5, 12), (19, 12))
    elif name == "fechar":
        L((6, 6), (18, 18))
        L((18, 6), (6, 18))
    elif name == "check":
        L((5, 12.5), (10, 17.5), (19, 7))
    elif name == "voltar":
        L((15, 5), (8, 12), (15, 19))
    elif name == "avancar":
        L((9, 5), (16, 12), (9, 19))
    elif name == "pasta":
        L((3, 6), (9, 6), (11, 8), (21, 8), (21, 19), (3, 19), (3, 6))
    elif name == "medalha":
        L((8, 3), (12, 10), (16, 3))
        C(12, 15, 6)
        D(12, 15, 2.5)
    elif name == "ampulheta":
        L((6, 3), (18, 3))
        L((6, 21), (18, 21))
        L((7, 3), (7, 6), (12, 12), (7, 18), (7, 21))
        L((17, 3), (17, 6), (12, 12), (17, 18), (17, 21))
        L((9.5, 19), (14.5, 19))
    elif name == "alerta":
        L((12, 3), (22, 20), (2, 20), (12, 3))
        L((12, 9), (12, 14))
        D(12, 17, 1.2)


@cache
def icon(name: str, size: int = 20, color: str = GOLD) -> Image.Image:
    px = size * SS
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    stroke = max(SS, round(px / 24 * 1.6))
    _icon_draw(name, d, px / 24, rgb(color) + (255,), stroke)
    return _down(img, size, size)


def ctk_image(img: Image.Image, size: tuple[int, int] | None = None):
    import customtkinter as ctk

    return ctk.CTkImage(light_image=img, dark_image=img, size=size or img.size)


ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]
