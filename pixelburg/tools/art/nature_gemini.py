"""Wild trees, forest clumps and small nature details from the Gemini sheets (art_src/nature).

    python3 tools/art/cut_kit.py art_src/nature/trees.jpg 4x4 CUT/trees t0,...,t15 size=0
    python3 tools/art/cut_kit.py art_src/nature/under.jpg 4x4 CUT/under u0,...,u15 size=0
    python3 tools/art/nature_gemini.py CUT

Writes assets/nature/tree_0..15, under_0..15, clump_0..19 (+ their entries in meta.json). Textures are kept
at 2x the world size and drawn at scale 0.5 (meta "s"), so they stay sharp when the camera zooms in.
Shadows are made here from the silhouette, cast to the right like the sun of the game."""
import json
import os
import random
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "assets", "nature")
K = 2.0  # texture pixels per world pixel

# world height of each tree (old sprites for reference: an oak is about 105 px on a 320 px wide tile)
TREE_H = [110, 80, 100, 95, 130, 100, 88, 105, 100, 130, 125, 72, 82, 95, 150, 110]
# small details: 0-3 bushes, 4-7 flower patches, 8-9 grass, 10-11 rocks, 12 stump, 13 log, 14 mushrooms, 15 reeds
UNDER_H = [32, 32, 32, 28, 22, 22, 24, 22, 26, 26, 24, 24, 20, 17, 16, 34]
# forest clumps: which single trees they mix; 14..19 lean to spruce and pine (towards the mountains)
DECID = [0, 1, 3, 5, 6, 7, 2, 15, 0, 3, 6, 10]
CONIF = [4, 4, 9, 4, 9, 2]


def despill(im, band=5, everywhere=True):
    """Magenta left by the JPEG: pull red and blue down to the green. Green, brown and white objects
    never have both red and blue above green, so it is safe everywhere; pink things only on the rim."""
    a = np.asarray(im).astype(float)
    alpha = a[..., 3] > 20
    from scipy import ndimage
    rim = alpha if everywhere else alpha & ~ndimage.binary_erosion(alpha, iterations=band)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    tint = np.clip((np.minimum(r, b) - g) / 60.0, 0, 1) * rim
    a[..., 0] = r - (r - np.minimum(r, g * 1.05 + 10)) * tint
    a[..., 2] = b - (b - np.minimum(b, g)) * tint
    a[..., 3] = a[..., 3] * (1 - 0.6 * np.clip((np.minimum(r, b) - g - 60) / 80.0, 0, 1) * rim)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")


PINK = {"t12", "u5"}   # sakura and the pink-purple flowers keep their colour inside


def load(cut, name, h):
    im = despill(Image.open(os.path.join(cut, name + ".png")).convert("RGBA"), everywhere=name not in PINK)
    k = h * K / im.height
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


def foot_of(im):
    a = np.asarray(im)[..., 3]
    ys, xs = np.where(a > 128)
    y = ys.max()
    band = xs[ys >= y - max(2, int(im.height * 0.04))]
    return float(band.mean()), float(y)


def shadow_layer(im, foot, size, origin, strength=0.33):
    """Silhouette flattened onto the ground and thrown to the right (sun from the upper left)."""
    a = np.asarray(im)[..., 3].astype(float) / 255.0
    h, w = a.shape
    fx, fy = foot
    out = np.zeros((size[1], size[0]))
    ys, xs = np.nonzero(a > 0.05)
    hgt = fy - ys                       # height above the foot
    sx = (xs - fx) + hgt * 0.8 + origin[0]
    sy = origin[1] - hgt * 0.18
    sxi = np.clip(sx.round().astype(int), 0, size[0] - 1)
    syi = np.clip(sy.round().astype(int), 0, size[1] - 1)
    # flatten: rows squeeze into a thin band around the foot line
    np.maximum.at(out, (syi, sxi), a[ys, xs])
    img = Image.fromarray((out * 255).astype(np.uint8), "L")
    img = img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(4 * K / 2))
    sh = np.zeros((size[1], size[0], 4), np.uint8)
    sh[..., 0], sh[..., 1], sh[..., 2] = 22, 40, 14
    sh[..., 3] = (np.asarray(img).astype(float) * strength).astype(np.uint8)
    return Image.fromarray(sh, "RGBA")


def compose(items, pad=8):
    """items: [(image, foot_x, foot_y in a common frame)] back to front. Returns (image, anchor)."""
    boxes = []
    for im, x, y in items:
        fx, fy = foot_of(im)
        ox, oy = x - fx, y - fy
        boxes.append((im, ox, oy, (fx, fy)))
    # room for the shadows to the right
    x0 = min(ox for im, ox, oy, f in boxes) - pad
    y0 = min(oy for im, ox, oy, f in boxes) - pad
    x1 = max(ox + im.width + im.height * 0.9 for im, ox, oy, f in boxes) + pad
    y1 = max(oy + im.height for im, ox, oy, f in boxes) + pad
    W, H = int(x1 - x0), int(y1 - y0)
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shade = np.zeros((H, W), float)
    for im, ox, oy, (fx, fy) in boxes:
        s = shadow_layer(im, (fx, fy), (W, H), (ox + fx - x0, oy + fy - y0), 1.0)
        shade = np.maximum(shade, np.asarray(s)[..., 3] / 255.0)
    sh = np.zeros((H, W, 4), np.uint8)
    sh[..., 0], sh[..., 1], sh[..., 2] = 22, 40, 14
    sh[..., 3] = (shade * 0.33 * 255).astype(np.uint8)
    canvas.alpha_composite(Image.fromarray(sh, "RGBA"))
    for im, ox, oy, f in boxes:
        canvas.alpha_composite(im, (int(round(ox - x0)), int(round(oy - y0))))
    # trim
    a = np.asarray(canvas)[..., 3]
    ys, xs = np.nonzero(a > 2)
    cx0, cy0 = xs.min(), ys.min()
    canvas = canvas.crop((cx0, cy0, xs.max() + 1, ys.max() + 1))
    return canvas, (-x0 - cx0, -y0 - cy0)


def save(name, canvas, anchor, meta):
    canvas.save(os.path.join(OUT, name + ".png"))
    # the game draws offset + (0, HY) at scale 1/K: the anchor lands on the tile point
    meta[name] = {"o": [-round(anchor[0]), -round(anchor[1]) - 80], "w": [canvas.width, canvas.height], "s": 1.0 / K}


def main(cut):
    meta_path = os.path.join(OUT, "meta.json")
    meta = json.load(open(meta_path))
    trees = [load(os.path.join(cut, "trees"), "t%d" % i, h) for i, h in enumerate(TREE_H)]
    for i, im in enumerate(trees):
        fx, fy = foot_of(im)
        canvas, anchor = compose([(im, fx, fy)])
        save("tree_%d" % i, canvas, anchor, meta)
    for i, h in enumerate(UNDER_H):
        im = load(os.path.join(cut, "under"), "u%d" % i, h)
        fx, fy = foot_of(im)
        canvas, anchor = compose([(im, fx, fy)])
        save("under_%d" % i, canvas, anchor, meta)
    # clumps: 3 to 6 trees on a small isometric patch, smaller ones mixed in
    for c in range(20):
        rnd = random.Random(1000 + c)
        pool = CONIF if c >= 14 else DECID
        n = rnd.randint(4, 7)
        items = []
        for j in range(n):
            t = trees[rnd.choice(pool)]
            k = rnd.uniform(0.7, 1.0)
            t = t.resize((max(1, int(t.width * k)), max(1, int(t.height * k))), Image.LANCZOS)
            gx, gy = rnd.uniform(-1, 1), rnd.uniform(-1, 1)
            # a patch about 1.3 tiles wide (tile = 320 x 160 world px)
            x = (gx - gy) * 75 * K
            y = (gx + gy) * 38 * K
            fx, fy = foot_of(t)
            items.append((t, x, y))
        items.sort(key=lambda it: it[2])
        canvas, anchor = compose(items)
        save("clump_%d" % c, canvas, anchor, meta)
    json.dump(meta, open(meta_path, "w"), indent=1)
    print("trees, under, clumps written")


if __name__ == "__main__":
    main(sys.argv[1])
