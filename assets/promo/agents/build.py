"""raw/<pose>.png (the blue contestant, from gen.sh) -> sprites/<pose>_<color>.png in the four agent colours.

Only the head colour moves (recolor.py of the thesis poster); sweat and tear drops on the screen keep their blue.
Run from the repository root:
    uv run --no-project --with pillow --with numpy --with scipy python assets/promo/agents/build.py [pose ...]
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[2] / "docs/poster/thesis_20261105/figs/tracksuit"))
from recolor import TARGETS, head_mask, recolor  # noqa: E402


def drops(rgba: np.ndarray) -> np.ndarray:
    """Light blue marks on the white screen or flying off the head (sweat, tears): not part of the head colour."""
    a = rgba.astype(np.float64) / 255
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    loose = ~ndimage.binary_dilation(head_mask(rgba), iterations=12) & (b > 0.8) & (r < 0.6) & (g > 0.55) & (a[..., 3] > 0.5)
    white = (r > 0.93) & (g > 0.93) & (b > 0.93) & (a[..., 3] > 0.5) & head_mask(rgba)
    labels, n = ndimage.label(white)
    if not n:
        return loose
    screen = ndimage.binary_fill_holes(labels == 1 + np.argmax(ndimage.sum(white, labels, range(1, n + 1))))
    screen = ndimage.binary_erosion(screen, iterations=6)
    return loose | (screen & (b > 0.8) & (r < 0.75) & (g > 0.55))


def main(names):
    out = HERE / "sprites"
    out.mkdir(exist_ok=True)
    for src in sorted((HERE / "raw").glob("*.png")):
        if names and src.stem not in names:
            continue
        arr = np.array(Image.open(src).convert("RGBA"))
        arr[arr[..., 3] <= 8] = 0  # the model leaves glow colours under fully transparent pixels
        keep = drops(arr)
        bbox = Image.fromarray(arr).getchannel("A").getbbox()
        for color, hx in TARGETS.items():
            res = recolor(arr, hx, auto_head=True)
            res[keep] = arr[keep]
            Image.fromarray(res).crop(bbox).save(out / f"{src.stem}_{color}.png")
        print(src.stem, bbox[2] - bbox[0], "x", bbox[3] - bbox[1])


if __name__ == "__main__":
    main(sys.argv[1:])
