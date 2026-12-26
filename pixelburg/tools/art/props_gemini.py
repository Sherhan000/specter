"""Street props from the Gemini sheet (message 21, image 2): lamps, traffic light, sale sign.

    python3 tools/art/props_gemini.py art_src/buildings/m21_2.jpg

Each new picture is as tall as the old prop and stands on the same foot point; it is kept at 2x and drawn at
"s": 0.5. The old night glow and shadow layers stay. The traffic light points (red/yellow/green) are found on
the picture. Writes assets/units/<name>.png and updates assets/units/meta.json (props)."""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from buildings_gemini import cells  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "assets", "units")
K = 2.0
CELLS = {6: ["lamp_classic"], 7: ["lamp_modern"], 8: ["lamp_lantern"], 9: ["tlight_x", "tlight_y"], 10: ["sale_sign"]}


def lights(im):
    """Centres of the red, yellow and green lamps of a traffic light (picture pixels)."""
    a = np.asarray(im).astype(float)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    masks = [(r > 170) & (g < 110) & (b < 110), (r > 170) & (g > 140) & (b < 110), (g > 140) & (r < 140) & (b < 160)]
    out = []
    for m in masks:
        m &= al > 128
        if m.sum() < 3:
            return None
        lab, n = ndimage.label(m)
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        k = int(np.argmax(sizes)) + 1
        ys, xs = np.nonzero(lab == k)
        out.append((xs.mean(), ys.mean()))
    return out


def main(sheet):
    meta_path = os.path.join(OUT, "meta.json")
    meta = json.load(open(meta_path))
    props = meta["props"]
    for r, c, im, _ in cells(sheet, 4, 4):
        i = r * 4 + c
        if i not in CELLS or im is None:
            continue
        for n, name in enumerate(CELLS[i]):
            old = props[name]
            ow, oh = old["w"]
            foot = (old["o"][0] + ow / 2.0, old["o"][1] + oh)     # bottom centre, world units from the anchor
            pic = im.transpose(Image.FLIP_LEFT_RIGHT) if n == 1 else im
            k = oh * K / pic.height
            pic = pic.resize((max(1, round(pic.width * k)), max(1, round(pic.height * k))), Image.LANCZOS)
            pic.save(os.path.join(OUT, name + ".png"))
            w, h = pic.width / K, pic.height / K
            old["o"] = [round((foot[0] - w / 2.0) * K, 1), round((foot[1] - h) * K, 1)]
            old["w"] = [pic.width, pic.height]
            old["s"] = 1.0 / K
            if name.startswith("tlight"):
                pts = lights(pic)
                if pts:
                    for key, (x, y) in zip(("red", "yellow", "green"), pts):
                        old["points"][key] = [round(old["o"][0] / K + x / K, 1), round(old["o"][1] / K + y / K, 1)]
            if name.startswith("lamp"):
                # the lamp head is the brightest warm blob near the top
                a = np.asarray(pic).astype(float)
                warm = (a[..., 0] > 200) & (a[..., 1] > 170) & (a[..., 3] > 128)
                if warm.sum() > 3:
                    ys, xs = np.nonzero(warm)
                    old["points"]["light"] = [round(old["o"][0] / K + xs.mean() / K, 1), round(old["o"][1] / K + ys.mean() / K, 1)]
            print(name, pic.size, old["points"])
    json.dump(meta, open(meta_path, "w"), separators=(",", ":"))


if __name__ == "__main__":
    main(sys.argv[1])
