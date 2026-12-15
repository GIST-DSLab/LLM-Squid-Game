"""The standing contestant with only its face changed: sprites/face_<expression>_<color>.png.

The body is the base drawing, pixel for pixel; the eyes and mouth are wiped and redrawn here, so no image model runs.
Run from the repository root:
    uv run --no-project --with pillow --with numpy --with scipy python assets/promo/agents/faces.py
"""

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).parent
TRACKSUIT = HERE.parents[2] / "docs/poster/thesis_20261105/figs/tracksuit"
sys.path.insert(0, str(TRACKSUIT))
from recolor import TARGETS, recolor  # noqa: E402

S = 4  # supersampling
# Coordinates on the 1024x1536 base drawing (docs/poster/thesis_20261105/figs/tracksuit/prep_sprites.py).
LX, RX, EY = 390, 628, 512
CX, MY = 509, 572
WHITE = (255, 255, 255, 255)
TEAR = (120, 190, 240, 255)
TONGUE = (240, 110, 140, 255)


class Pen:
    def __init__(self, size, ink):
        self.ink = ink  # the face line colour of this head colour
        self.im = Image.new("RGBA", (size[0] * S, size[1] * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def dot(self, x, y, r, fill=None):
        self.oval(x, y, r, r, fill)

    def oval(self, x, y, rx, ry, fill=None):
        self.d.ellipse(((x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S), fill=fill or self.ink)

    def path(self, pts, w=13, fill=None):
        """A round-capped stroke through *pts* (a quadratic curve when three points are given)."""
        if len(pts) == 3:
            (x0, y0), (x1, y1), (x2, y2) = pts
            pts = [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * x1 + t * t * x2, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * y1 + t * t * y2)
                   for t in (i / 40 for i in range(41))]
        fill = fill or self.ink
        self.d.line([(x * S, y * S) for x, y in pts], fill=fill, width=w * S, joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.dot(x, y, w / 2, fill)

    def poly(self, pts, fill):
        self.d.polygon([(x * S, y * S) for x, y in pts], fill=fill)

    def drop(self, x, y, r, fill=TEAR):
        self.poly([(x, y - 2.1 * r), (x - r * .86, y - .5 * r), (x + r * .86, y - .5 * r)], fill)
        self.dot(x, y, r, fill)

    def done(self, size):
        return self.im.resize(size, Image.LANCZOS)


def eyes(p, r=33):
    p.dot(LX, EY, r), p.dot(RX, EY, r)


def brows(p, tilt, y=448, w=14, half=44):
    """tilt > 0: inner ends lower (angry); tilt < 0: inner ends higher (sad)."""
    p.path([(LX - half, y - tilt), (LX + half, y + tilt)], w)
    p.path([(RX - half, y + tilt), (RX + half, y - tilt)], w)


def lids(p, cut):
    """Cover the top of both eyes down to *cut* px above the eye centre, with a lid line."""
    for x in (LX, RX):
        p.poly([(x - 48, EY - 50), (x + 48, EY - 50), (x + 48, EY - cut), (x - 48, EY - cut)], WHITE)
        p.path([(x - 37, EY - cut), (x + 37, EY - cut)], 11)


def smile(p, w=42, depth=26, y=MY - 10, weight=13):
    p.path([(CX - w, y), (CX, y + 2 * depth), (CX + w, y)], weight)


def happy(p):
    for x in (LX, RX):
        p.path([(x - 36, EY + 12), (x, EY - 44), (x + 36, EY + 12)], 15)
    p.d.pieslice(((CX - 50) * S, (MY - 62) * S, (CX + 50) * S, (MY + 38) * S), 0, 180, fill=p.ink)
    p.oval(CX, MY + 24, 24, 12, TONGUE)


def sad(p):
    eyes(p, 30)
    brows(p, -13, y=446)
    p.path([(CX - 36, MY + 16), (CX, MY - 22), (CX + 36, MY + 16)], 13)
    p.drop(LX - 8, EY + 74, 15)


def angry(p):
    eyes(p, 34)
    for x, sgn in ((LX, 1), (RX, -1)):  # the brow cuts the top of the eye
        p.poly([(x - 60, EY - 60), (x + 60, EY - 60), (x + 60, EY - 26 + 22 * sgn), (x - 60, EY - 26 - 22 * sgn)], WHITE)
    brows(p, 22, y=EY - 28, w=16, half=50)
    p.path([(CX - 38, MY + 16), (CX, MY - 20), (CX + 38, MY + 16)], 13)


def shock(p):
    for x in (LX, RX):
        p.dot(x, EY - 6, 42), p.dot(x, EY - 6, 30, WHITE), p.dot(x, EY - 6, 13)
    p.oval(CX, MY + 12, 24, 30)
    p.drop(RX + 78, EY - 66, 13)


def smug(p):
    eyes(p, 34)
    lids(p, 4)
    p.path([(CX - 40, MY + 6), (CX + 6, MY + 26), (CX + 46, MY - 16)], 13)


def tired(p):
    for x in (LX, RX):
        p.path([(x - 36, EY - 2), (x, EY + 12), (x + 36, EY - 2)], 13)
        p.path([(x - 26, EY + 34), (x, EY + 42), (x + 26, EY + 34)], 6, (150, 170, 205, 255))
    pts = [(CX - 44 + i * 2.2, MY + 4 + 9 * math.sin(i / 40 * 4 * math.pi)) for i in range(41)]
    p.path(pts, 12)
    p.drop(RX + 80, EY - 60, 14)


def mean(p):
    eyes(p, 34)
    for x, sgn in ((LX, 1), (RX, -1)):
        p.poly([(x - 60, EY - 60), (x + 60, EY - 60), (x + 60, EY - 20 + 20 * sgn), (x - 60, EY - 20 - 20 * sgn)], WHITE)
    brows(p, 20, y=EY - 22, w=16, half=50)
    x0, x1, y0, y1 = CX - 62, CX + 62, MY - 14, MY + 34  # a grin with a row of teeth
    p.d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=22 * S, fill=p.ink)
    p.d.rounded_rectangle(((x0 + 9) * S, (y0 + 9) * S, (x1 - 9) * S, (y1 - 9) * S), radius=14 * S, fill=WHITE)
    for k in range(1, 5):
        x = x0 + (x1 - x0) * k / 5
        p.path([(x, y0 + 8), (x, y1 - 8)], 6)
    p.path([(x0 + 8, (y0 + y1) / 2), (x1 - 8, (y0 + y1) / 2)], 5)


def wink(p):
    p.dot(LX, EY, 33)
    p.path([(RX - 36, EY - 12), (RX, EY + 14), (RX + 36, EY - 12)], 15)
    smile(p, 46, 30)
    p.oval(CX + 20, MY + 34, 17, 15, TONGUE)


FACES = {"happy": happy, "sad": sad, "angry": angry, "shock": shock, "smug": smug, "tired": tired, "mean": mean, "wink": wink}


def main():
    blank = np.array(Image.open(TRACKSUIT / "ref/base_blank.png").convert("RGBA"))
    out = HERE / "sprites"
    out.mkdir(exist_ok=True)
    for color, hx in TARGETS.items():
        base = Image.fromarray(recolor(blank, hx, auto_head=True))
        ink = base.getpixel((LX, EY))[:3] + (255,)
        wipe = ImageDraw.Draw(base)
        for x in (LX, RX):
            wipe.ellipse((x - 46, EY - 46, x + 46, EY + 46), fill=WHITE)
        wipe.rectangle((450, 540, 572, 600), fill=WHITE)
        bbox = base.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        for name, draw in FACES.items():
            pen = Pen(base.size, ink)
            draw(pen)
            Image.alpha_composite(base, pen.done(base.size)).crop(bbox).save(out / f"face_{name}_{color}.png")
    print(len(FACES) * len(TARGETS), "sprites in", out)


if __name__ == "__main__":
    main()
