"""Glass on the Gemini sheets lets the magenta background show through as a grey-lilac tint.
Turns those pixels into a light blue glass of the same brightness.

    python3 tools/art/fix_glass.py [min_share]      (all assets/buildings/g_*_[123].png)"""
import glob
import sys

import numpy as np
from PIL import Image


def fix(path, apply=True):
    a = np.asarray(Image.open(path).convert("RGBA")).astype(float)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    tint = np.minimum(r, b) - g
    m = (al > 40) & (tint > 3) & (tint < 60) & (np.abs(r - b) < 26) & (g > 70)
    share = m.sum() / max(1, (al > 200).sum())
    if apply and m.any():
        lum = (r + g + b) / 3.0
        k = np.clip((tint - 2) / 10.0, 0, 1) * m
        for i, d in enumerate((-16.0, 2.0, 20.0)):
            a[..., i] = a[..., i] * (1 - k) + np.clip(lum + d, 0, 255) * k
        Image.fromarray(a.astype(np.uint8), "RGBA").save(path)
    return share


if __name__ == "__main__":
    lim = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0
    for f in sorted(glob.glob("assets/buildings/g_*_[123].png")):
        s = fix(f, apply=False)
        if s > lim:
            fix(f)
            print("%.3f %s" % (s, f))
