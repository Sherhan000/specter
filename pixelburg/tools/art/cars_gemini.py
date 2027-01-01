"""Cars from Gemini 16-view sheets (4x4, the same car turning clockwise from "facing the viewer").

    python3 tools/art/cars_gemini.py KIND SHEET.jpg

Writes assets/units/car_<KIND>.png: 16 heading columns (grid angle k*22.5 deg from +x towards +y, as Iso.dir16),
rows 0 body, 1 paint (light grey body, tinted in the game unless the kind is "fixed"), 2 lights (head/tail lamps,
shown at night), 3-4 siren (kept from the old atlas if the kind has one). The atlas is kept at 2x and drawn at
meta "s": 0.5. Each game heading takes the sheet view whose screen direction is nearest; the car is scaled to the
length of the old sprite so traffic spacing stays the same."""
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from buildings_gemini import cells  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "assets", "units")
K = 2
HX, HY = 160.0, 80.0


def screen_angle(k):
    t = math.radians(k * 22.5)
    gx, gy = math.cos(t), math.sin(t)
    return math.degrees(math.atan2((gx + gy) * HY, (gx - gy) * HX)) % 360.0


def bbox(a):
    ys, xs = np.nonzero(a > 40)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def main(kind, sheet):
    meta_path = os.path.join(OUT, "meta.json")
    meta = json.load(open(meta_path))
    m = meta["cars"][kind]
    old = np.asarray(Image.open(os.path.join(OUT, "car_%s.png" % kind)).convert("RGBA"))
    cw, ch = m["cell"]
    rows_old = old.shape[0] // ch
    # old screen length of the car going along +x: the width of frame 0
    ox0, oy0, ox1, oy1 = bbox(old[0:ch, 0:cw, 3])
    old_w0 = ox1 - ox0
    views = [im for _, _, im, _ in cells(sheet, 4, 4)]
    # sheet cell i faces screen angle 90 + 22.5 i (down, then clockwise: left, up, right)
    pick = []
    for k in range(16):
        a = screen_angle(k)
        best = min(range(16), key=lambda i: abs((90 + 22.5 * i - a + 180) % 360 - 180))
        pick.append(best)
    # scale so that the +x view is as wide as the old sprite
    s = old_w0 * K / views[pick[0]].width
    frames = [views[i].resize((max(1, round(views[i].width * s)), max(1, round(views[i].height * s))), Image.LANCZOS)
              for i in pick]
    CW = max(f.width for f in frames) + 4
    CH = max(f.height for f in frames) + 4
    # anchor: the old frame 0 sits around its anchor the same way the new one does
    ax, ay = m["anchor"]
    dx, dy = (ox0 + ox1) / 2 - ax, (oy0 + oy1) / 2 - ay
    anchor = (CW / 2 - dx * K, CH / 2 - dy * K)
    atlas = Image.new("RGBA", (CW * 16, CH * 5), (0, 0, 0, 0))
    for k, f in enumerate(frames):
        a = np.asarray(f).astype(float)
        r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
        mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
        sat = (mx - mn) / np.maximum(mx, 1)
        lum = (r + g + b) / 3
        # warm head lamps (yellowish white) and red tail lamps; neutral white highlights of the paint are not lamps
        lamp = ((r > 225) & (g > 200) & (b < g - 25)) | ((r > 170) & (g < 110) & (b < 110))
        body = (sat < 0.24) & (lum > 110) & (np.abs(r - b) < 40) & (al > 128) & ~lamp
        body = ndimage.binary_closing(body, iterations=2) & (lum > 100) & (al > 128) & ~lamp
        if m.get("fixed", False):
            body[:] = False
        x = (CW - f.width) // 2
        y = (CH - f.height) // 2
        layer_body = a.copy()
        layer_paint = np.zeros_like(a)
        layer_paint[body] = a[body]
        layer_lamp = np.zeros_like(a)
        layer_lamp[lamp & (al > 128)] = a[lamp & (al > 128)]
        for row, layer in ((0, layer_body), (1, layer_paint), (2, layer_lamp)):
            atlas.alpha_composite(Image.fromarray(layer.astype(np.uint8), "RGBA"), (k * CW + x, row * CH + y))
    if m.get("siren") and rows_old >= 5:
        # siren flashes: the old ones, scaled up to the new cell and centred
        for row in (3, 4):
            for k in range(16):
                part = Image.fromarray(old[row * ch:(row + 1) * ch, k * cw:(k + 1) * cw])
                part = part.resize((cw * K, ch * K), Image.NEAREST)
                atlas.alpha_composite(part, (k * CW + round(anchor[0] - ax * K), row * CH + round(anchor[1] - ay * K)))
    atlas.save(os.path.join(OUT, "car_%s.png" % kind))
    m["anchor"] = [round(anchor[0], 1), round(anchor[1], 1)]
    m["cell"] = [CW, CH]
    m["s"] = 1.0 / K
    json.dump(meta, open(meta_path, "w"), separators=(",", ":"))
    print(kind, "cell", m["cell"], "views", pick)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
