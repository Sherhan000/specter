"""Shadows (sh2) and night windows (glow2) of the redrawn buildings are soft, so they are stored smaller than the body.

    python3 tools/art/shrink_layers.py [sh=4] [glow=2]

Every layer picture is shrunk once by its factor; meta gets "k" (Assets.place_layer draws it k times bigger)
and its o/w are divided by k. Layers that already have "k" are left alone, so a second run changes nothing."""
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "assets", "buildings")


def main(fs, fg):
    p = os.path.join(OUT, "meta.json")
    meta = json.load(open(p))
    done = {}
    for v in meta.values():
        if not isinstance(v, dict):
            continue
        for key, f in (("sh2", fs), ("glow2", fg)):
            d = v.get(key)
            if not d or "k" in d or f <= 1:
                continue
            t = d["tex"]
            if t not in done:
                path = os.path.join(OUT, t + ".png")
                im = Image.open(path)
                w, h = max(1, round(im.width / f)), max(1, round(im.height / f))
                im.resize((w, h), Image.LANCZOS).save(path)
                done[t] = (im.width / w, im.height / h)
            kx, _ = done[t]
            d["k"] = round(kx, 4)
            d["o"] = [round(d["o"][0] / kx, 2), round(d["o"][1] / kx, 2)]
            d["w"] = [round(d["w"][0] / kx), round(d["w"][1] / kx)]
    json.dump(meta, open(p, "w"), separators=(",", ":"))
    print("shrunk pictures:", len(done))


if __name__ == "__main__":
    opts = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    main(float(opts.get("sh", 4)), float(opts.get("glow", 2)))
