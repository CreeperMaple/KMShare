"""Draws assets/kmshare.ico: a monitor and a tablet joined by an arrow.
Run again after changing the drawing: python assets/make_icon.py"""
from pathlib import Path
from PIL import Image, ImageDraw

S = 1024                                   # draw big, downsample for smooth edges
BLUE, WHITE, DARK = (91, 159, 227, 255), (255, 255, 255, 255), (29, 33, 40, 255)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=200, fill=BLUE)
# monitor (left)
d.rounded_rectangle((150, 300, 560, 600), radius=40, fill=WHITE)
d.rounded_rectangle((185, 335, 525, 565), radius=18, fill=BLUE)
d.rectangle((330, 600, 380, 690), fill=WHITE)
d.rounded_rectangle((250, 680, 460, 725), radius=20, fill=WHITE)
# tablet (right)
d.rounded_rectangle((650, 360, 880, 690), radius=40, fill=WHITE)
d.rounded_rectangle((680, 395, 850, 655), radius=16, fill=BLUE)
# arrow from monitor to tablet, above them
d.line((330, 220, 690, 220), fill=DARK, width=44)
d.polygon([(690, 165), (780, 220), (690, 275)], fill=DARK)

out = Path(__file__).with_name("kmshare.ico")
img.resize((256, 256), Image.LANCZOS).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", out)
