"""Genera masterclip.ico (logo de Master Clip) en varios tamaños."""
import os
from PIL import Image, ImageDraw

here = os.path.dirname(os.path.abspath(__file__))
S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([0, 0, S - 1, S - 1], radius=58, fill=(200, 255, 61, 255))
d.line([(60, 190), (60, 72), (128, 140), (196, 72), (196, 190)], fill=(11, 12, 15, 255),
       width=30, joint="curve")
for x, y in [(60, 190), (196, 190), (60, 72), (196, 72)]:
    d.ellipse([x - 15, y - 15, x + 15, y + 15], fill=(11, 12, 15, 255))
img.save(os.path.join(here, "masterclip.ico"),
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.save(os.path.join(here, "masterclip.png"))
print("ok")
