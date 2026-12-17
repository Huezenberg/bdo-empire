"""Writes installer/blight.ico from the Blight portrait (square, several sizes)."""

import sys
from pathlib import Path

from PIL import Image

from bdo_empire.blight_art import render

out = Path(sys.argv[1] if len(sys.argv) > 1 else "installer/blight.ico")
face = render("normal", 288)
# head and collar only, so the face still reads at 16-32 px
square = face.crop((20, 4, 236, 220)).resize((256, 256), Image.LANCZOS)
square.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(out)
