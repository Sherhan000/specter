"""Doubles the resolution of the redrawn buildings (assets/buildings/g_*), so they stay sharp up close.

    python3 tools/art/upscale_buildings.py MODEL.pb [id1,id2,...]

The body picture goes through a neural upscaler (OpenCV dnn_superres, LapSRN x2: opencv-contrib-python-headless 4.x,
model LapSRN_x2.pb from github.com/fannymonori/TF-LapSRN); shadows and night windows are soft and only resized.
meta.json is updated (s halved, o/w and the sh2/glow2 layers doubled) and marked "up": 2, so a second run skips them."""
import glob
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "assets", "buildings")


def bleed(rgba):
    """Transparent pixels take the colour of the nearest opaque one, so the upscaler sees no dark rim."""
    a = rgba[..., 3]
    solid = a > 128
    if solid.all() or not solid.any():
        return rgba[..., :3]
    _, (iy, ix) = ndimage.distance_transform_edt(~solid, return_indices=True)
    return rgba[iy, ix, :3]


def upscale_body(sr, path):
    rgba = np.asarray(Image.open(path).convert("RGBA"))
    rgb = bleed(rgba)
    big = sr.upsample(np.ascontiguousarray(rgb[..., ::-1]))[..., ::-1]
    alpha = cv2.resize(rgba[..., 3], (big.shape[1], big.shape[0]), interpolation=cv2.INTER_CUBIC)
    Image.fromarray(np.dstack([big, alpha]).astype(np.uint8), "RGBA").save(path)


def resize2(path):
    im = Image.open(path).convert("RGBA")
    im.resize((im.width * 2, im.height * 2), Image.BICUBIC).save(path)


def main(model, only=None):
    sr = cv2.dnn_superres.DnnSuperResImpl_create()
    sr.readModel(model)
    sr.setModel("lapsrn", 2)
    meta_path = os.path.join(OUT, "meta.json")
    meta = json.load(open(meta_path))
    texs = sorted({m["tex"] for m in meta.values() if str(m.get("tex", "")).startswith("g_") and m.get("up", 1) == 1})
    if only:
        texs = [t for t in texs if any(t.startswith("g_%s_" % i) for i in only)]
    for n, tex in enumerate(texs):
        upscale_body(sr, os.path.join(OUT, tex + ".png"))
        for extra in ("_glow", "_sh", "_shf"):
            p = os.path.join(OUT, tex + extra + ".png")
            if os.path.exists(p):
                resize2(p)
        for m in meta.values():
            if m.get("tex") != tex or m.get("up", 1) != 1:
                continue
            m["s"] = float(m.get("s", 1.0)) / 2.0
            m["o"] = [v * 2 for v in m["o"]]
            m["w"] = [v * 2 for v in m["w"]]
            for key in ("sh2", "glow2"):
                if key in m:
                    m[key]["o"] = [v * 2 for v in m[key]["o"]]
                    m[key]["w"] = [v * 2 for v in m[key]["w"]]
            m["up"] = 2
        # meta after every picture: an interrupted run never doubles a picture twice
        json.dump(meta, open(meta_path, "w"), separators=(",", ":"))
        if n % 20 == 0:
            print(n, "/", len(texs), tex, flush=True)
    json.dump(meta, open(meta_path, "w"), separators=(",", ":"))
    print("done", len(texs))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2].split(",") if len(sys.argv) > 2 else None)
