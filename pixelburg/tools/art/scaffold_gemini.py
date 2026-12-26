"""Construction scaffolds scaffold_1..4 from the Gemini sheet (message 21, image 2, cells 12-15).

    python3 tools/art/scaffold_gemini.py art_src/buildings/m21_2.jpg

Each fills its lot like a building (one picture, no rotations), kept at 2x; shadow from the silhouette."""
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from buildings_gemini import cells, shadow, OUT, TILE_W, HY  # noqa: E402

K = 2.0
CELL = {11: 1, 12: 2, 13: 3, 14: 4}
OLD_H = {1: 198, 2: 359, 3: 549, 4: 730}   # heights of the old scaffold sprites (world px)


def main(sheet):
    meta_path = os.path.join(OUT, "meta.json")
    meta = json.load(open(meta_path))
    for r, c, im, _ in cells(sheet, 4, 4):
        size = CELL.get(r * 4 + c)
        if not size or im is None:
            continue
        old_h = OLD_H[size]
        k = min(0.92 * size * TILE_W * K / im.width, old_h * 1.25 * K / im.height)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        anchor = (im.width / 2.0, im.height - 1 + 0.05 * size * HY * K)
        base = "g_scaffold_%d" % size
        im.save(os.path.join(OUT, base + ".png"))
        sh, so = shadow(im, anchor, False, K)
        sh.save(os.path.join(OUT, base + "_sh.png"))
        meta["scaffold_%d" % size] = {"size": size, "tex": base, "flip": False, "s": 1.0 / K, "up": 2,
            "o": [-anchor[0], -anchor[1]], "w": [im.width, im.height], "height": 0, "points": {},
            "sh2": {"tex": base + "_sh", "o": [so[0], so[1]], "w": [sh.width, sh.height], "flip": False}}
        for f in ("scaffold_%d.png", "scaffold_%d_base.png", "scaffold_%d_sh.png"):
            p = os.path.join(OUT, f % size)
            if os.path.exists(p):
                os.remove(p)
                if os.path.exists(p + ".import"):
                    os.remove(p + ".import")
        print("scaffold", size, im.size)
    json.dump(meta, open(meta_path, "w"), separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1])
