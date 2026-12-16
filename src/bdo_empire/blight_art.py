# blight_art.py
"""Blight, the raccoon mascot of the goals wizard, as pixel art drawn at runtime.

Each sprite is a grid of palette letters; `render` scales it up with hard edges.
Moods share the body and swap the eyes, mouth and props.
"""

from PIL import Image

PALETTE = {
    ".": (0, 0, 0, 0),
    "k": (28, 24, 30, 255),  # outline
    "g": (122, 118, 128, 255),  # grey fur
    "l": (176, 172, 180, 255),  # light fur
    "w": (240, 238, 236, 255),  # white
    "m": (84, 76, 92, 255),  # mask
    "e": (255, 255, 255, 255),  # eye shine
    "n": (20, 16, 20, 255),  # nose
    "p": (232, 140, 150, 255),  # pink
    "y": (242, 196, 76, 255),  # gold
    "o": (210, 140, 50, 255),  # dark gold
    "b": (110, 190, 255, 255),  # blue
    "r": (229, 72, 77, 255),  # red
    "t": (120, 82, 50, 255),  # wood
}

BASE = [
    "........................",
    "...kk..............kk...",
    "..kgpk............kpgk..",
    "..kgppk..........kppgk..",
    "..kggggkkkkkkkkkkggggk..",
    "...kggggggggggggggggk...",
    "..kgggggggwwwwgggggggk..",
    "..kggwwggwwwwwwggwwggk..",
    ".kgwwwwwwwwwwwwwwwwwwgk.",
    ".kmmmmmmmwwwwwwmmmmmmmk.",
    "kmmmmmmmmmwwwwmmmmmmmmmk",
    "kmmEEEEmmmwwwwmmmEEEEmmk",
    "kmmEEEEmmmwwwwmmmEEEEmmk",
    "kmmmmmmmmwwwwwwmmmmmmmmk",
    ".kmmmmmmwwwwwwwwmmmmmmk.",
    ".kgwwwwwwwwnnwwwwwwwwgk.",
    "..kgwwwwwwnnnnwwwwwwgk..",
    "..kgwwwwwwwMMwwwwwwwgk..",
    "...kgwwwwwMMMMwwwwwgk...",
    "....kggwwwwwwwwwwggk....",
    ".....kkggggggggggkk.....",
    ".......kkkkkkkkkk.......",
    "........................",
    "........................",
]

# 4x2 blocks: eyes at rows 11-12 (cols 3-6 and 17-20), mouth at rows 17-18 (cols 10-13).
EYES = {
    "normal": [".ke.", ".kk."],
    "happy": [".kk.", "k..k"],
    "wink": [".ke.", ".kk."],
    "wow": ["kkkk", "keek"],
    "judge": ["kkkk", ".ke."],
    "blink": ["....", "kkkk"],
}
MOUTH = {
    "normal": [".kk.", "k..k"],
    "happy": ["kkkk", ".pp."],
    "wink": ["k..k", ".kk."],
    "wow": [".kk.", ".kk."],
    "judge": ["....", ".kkk"],
    "blink": [".kk.", "k..k"],
}

# Props drawn over the sprite: (row, col, text).
PROPS = {
    "happy": [(19, 0, "y.y"), (20, 1, "y"), (2, 21, "y"), (1, 20, "y.y")],
    "wow": [(0, 10, "yyyy"), (1, 9, "yoyyoy"), (2, 9, "yyyyyy")],
    "judge": [(0, 20, "b"), (1, 21, "bb"), (3, 22, "b")],
}


def _blit(rows: list[list[str]], r0: int, c0: int, block: list[str], blank: str):
    for dr, line in enumerate(block):
        for dc, ch in enumerate(line):
            rows[r0 + dr][c0 + dc] = blank if ch == "." else ch


def sprite(mood: str = "normal") -> list[str]:
    rows = [list(r.replace("E", "m").replace("M", "w")) for r in BASE]
    eyes, mouth = EYES.get(mood, EYES["normal"]), MOUTH.get(mood, MOUTH["normal"])
    _blit(rows, 11, 3, eyes, "m")
    _blit(rows, 11, 17, ["....", "kkkk"] if mood == "wink" else eyes, "m")
    _blit(rows, 17, 10, mouth, "w")
    for r, c, text in PROPS.get(mood, []):
        for i, ch in enumerate(text):
            if ch != "." and 0 <= c + i < 24:
                rows[r][c + i] = ch
    return ["".join(r) for r in rows]


def render(mood: str = "normal", scale: int = 4) -> Image.Image:
    grid = sprite(mood)
    img = Image.new("RGBA", (len(grid[0]), len(grid)))
    for y, row in enumerate(grid):
        for x, ch in enumerate(row):
            img.putpixel((x, y), PALETTE.get(ch, PALETTE["."]))
    return img.resize((img.width * scale, img.height * scale), Image.NEAREST)


if __name__ == "__main__":
    sheet = Image.new("RGBA", (24 * 8 * 5 + 40, 24 * 8 + 20), (40, 40, 44, 255))
    for i, m in enumerate(EYES):
        sheet.paste(render(m, 8), (10 + i * (24 * 8 + 6), 10), render(m, 8))
    sheet.save("/tmp/blight_sheet.png")
