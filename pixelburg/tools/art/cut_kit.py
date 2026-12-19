"""Cuts a hand-made UI sheet (a grid of parts on a magenta #FF00FF background) into single PNGs.

    python3 tools/art/cut_kit.py SHEET COLSxROWS OUT_DIR name1,name2,...  [size=256 | size=0 keeps the size] [square]

Names go left to right, top to bottom; "-" skips a cell. Each part is keyed out and trimmed to its own
shape (not squared, so panels keep their proportions) and scaled so the longer side is `size` px.
With `square` the part is centred on a transparent square instead (emblems, buttons)."""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cut_icons import key_magenta  # noqa: E402


def cut(sheet, cols, rows, out_dir, names, size=256, square=False):
    img = np.asarray(Image.open(sheet).convert("RGB")).astype(float)
    h, w = img.shape[:2]
    rgb, alpha = key_magenta(img)
    os.makedirs(out_dir, exist_ok=True)
    for i, name in enumerate(names):
        if name == "-" or i >= cols * rows:
            continue
        r, c = divmod(i, cols)
        y0, y1 = int(h * r / rows), int(h * (r + 1) / rows)
        x0, x1 = int(w * c / cols), int(w * (c + 1) / cols)
        a = alpha[y0:y1, x0:x1]
        lab, n = ndimage.label(a > 0.5)
        if n == 0:
            print("empty cell", name)
            continue
        sizes = ndimage.sum(np.ones_like(a), lab, range(1, n + 1))
        keep = np.isin(lab, [k + 1 for k, s in enumerate(sizes) if s > sizes.max() * 0.02])
        a = a * ndimage.binary_dilation(keep, iterations=3)
        ys, xs = np.where(a > 0.05)
        part = np.dstack([rgb[y0:y1, x0:x1], a * 255])[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        im = Image.fromarray(np.clip(part, 0, 255).astype(np.uint8), "RGBA")
        if square:
            side = max(im.size)
            sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
            im = sq
        k = size / max(im.size) if size > 0 else 1.0
        if k != 1.0:
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        im.save(os.path.join(out_dir, name + ".png"))
        print(name, im.size)


if __name__ == "__main__":
    sheet, grid, out_dir, names = sys.argv[1:5]
    cols, rows = (int(v) for v in grid.lower().split("x"))
    size, square = 256, False
    for opt in sys.argv[5:]:
        if opt.startswith("size="):
            size = int(opt[5:])
        elif opt == "square":
            square = True
    cut(sheet, cols, rows, out_dir, names.split(","), size, square)
