"""Cuts every Gemini building again from the sharp sheets in art_src/hd/ (Real-ESRGAN, see hd_sheets.sh).

    OLD_META=old_meta.json SR_MODEL=/opt/sr/LapSRN_x2.pb python3 tools/art/recut_hd.py

Day sheets come from art_src/hd/<name>.png, night sheets stay the originals (art_src/buildings/<name>_night.jpg,
scaled to the day sheet). Then the scaffolds and the glass fix run again. Do NOT run upscale_buildings.py after it:
the textures are already 2x from a sharp source (big buildings get one LapSRN x2 inside buildings_gemini)."""
import glob
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
HD = os.path.join(ROOT, "art_src", "hd")
SRC = os.path.join(ROOT, "art_src", "buildings")
HOMES = {
    "homes_1": "house_small,house_american,house_tajik",
    "homes_2": "house_log,house_adobe,house_brick",
    "homes_3": "house_aframe,house_container,house_med",
    "homes_4": "house_duplex,house_asian,cottage",
}
DECOR = {
    "m21_1": "flowerbed,bench,gazebo,picnic,flag_pole,bike_rental,art_sculpture,playground,fountain,park,pond,plaza,"
             "statue,beach_umbrella,lifeguard_tower,clock_tower",
    "m21_2": "triumph_arch,minaret,site_small,site_house,site_crane" + ",-" * 11,
}
SKIP = {"m11_2", "m11_3", "m12_1", "m12_2"}   # repeated brands
GLASS = re.compile(r"g_(bus_stop|bus_stop_modern|bus_stop_ad|metro_station|parking_tower|parking_spiral|airport|bike_rental|"
                   r"police_post|greenhouse|mall|tower_\w+|tower|sky_\w+|tv_tower|tv_center|flag_pole|hotel_sail|office|"
                   r"round_tower|condo|twin_towers|sport_tower|car_plant|recycling_plant|zoo|ev_station)_[123]\.png$")


def run(args):
    out = subprocess.run([sys.executable, os.path.join(HERE, "buildings_gemini.py")] + args, capture_output=True, text=True,
                         cwd=ROOT)
    built = [l for l in out.stdout.splitlines() if "windows" in l]
    print(os.path.basename(args[0]), len(built), "built", out.stderr[-300:].strip())


def main():
    jobs = [(n, "3x3", ids, True) for n, ids in HOMES.items()]
    for s in json.load(open(os.path.join(HERE, "gemini_sheets.json"))):
        n = "m%d_%d" % (s["message"], s["image"])
        if n in SKIP or s["message"] >= 21:
            continue
        ids = ["skate_park"] if n == "m11_1" else s["ids"]
        jobs.append((n, s["grid"], ",".join(ids), True))
    for n, ids in DECOR.items():
        jobs.append((n, "4x4", ids, False))
    for n, grid, ids, night in jobs:
        sheet = os.path.join(HD, n + ".png")
        args = [sheet, grid, ids]
        if night:
            args.append("night=" + os.path.join(SRC, n + "_night.jpg"))
        else:
            args.append("single=1")
        run(args)
    subprocess.run([sys.executable, os.path.join(HERE, "scaffold_gemini.py"), os.path.join(HD, "m21_2.png")], cwd=ROOT)
    sys.path.insert(0, HERE)
    import fix_glass
    n = 0
    for f in sorted(glob.glob(os.path.join(ROOT, "assets", "buildings", "g_*_[123].png"))):
        if GLASS.search(f) and fix_glass.fix(f, False) > 0.01:
            fix_glass.fix(f)
            n += 1
    print("glass fixed:", n)


if __name__ == "__main__":
    main()
