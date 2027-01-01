"""Draws the redrawn buildings smaller on their lot (like the style reference: a house with a yard around it).

    python3 tools/art/lot_scale.py K          (e.g. 0.6; meta keeps "lot": K, a second run first undoes the old one)

Only meta.json changes: body and layer scales are multiplied by K around the lot centre, door points follow.
Parks, plazas and other decor that fill their lot are left as they are."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "assets", "buildings")
HY = 80.0
KEEP = {"flowerbed", "bench", "gazebo", "picnic", "flag_pole", "bike_rental", "art_sculpture", "playground", "fountain",
        "park", "pond", "plaza", "statue", "beach_umbrella", "lifeguard_tower", "clock_tower", "triumph_arch", "minaret",
        "site_small", "site_house", "site_crane"}


def apply(v, k):
    """Scales one sprite entry by k around the lot centre (k < 1 shrinks, 1/k undoes)."""
    sy = v["size"] * HY            # lot centre -> front corner (BuildingView._shift)
    s1 = v["s"] * k
    # texture offset so that the anchor lands at shift*k from the centre instead of shift
    v["o"] = [v["o"][0], round(v["o"][1] + sy * (k - 1) / s1, 2)]
    v["s"] = s1
    for key in ("sh2", "glow2"):
        d = v.get(key)
        if d:
            lk = float(d.get("k", 1.0))
            d["o"] = [d["o"][0], round(d["o"][1] + sy * (k - 1) / (s1 * lk), 2)]
    pts = v.get("points", {})
    for name, p in pts.items():
        pts[name] = [round(p[0] * k, 1), round(p[1] * k + sy * (k - 1), 1)]


def main(k):
    p = os.path.join(OUT, "meta.json")
    meta = json.load(open(p))
    n = 0
    for name, v in meta.items():
        if not isinstance(v, dict) or not str(v.get("tex", "")).startswith("g_"):
            continue
        bid = name.rsplit("_", 2)[0]
        if bid in KEEP:
            continue
        old = float(v.get("lot", 1.0))
        if old != 1.0:
            apply(v, 1.0 / old)
        if k != 1.0:
            apply(v, k)
            v["lot"] = k
        else:
            v.pop("lot", None)
        n += 1
    json.dump(meta, open(p, "w"), separators=(",", ":"))
    print("scaled", n, "sprites by", k)


if __name__ == "__main__":
    main(float(sys.argv[1]))
