"""Writes docs/GEMINI_PROMPTS.md (every Gemini prompt for the buildings, ready to paste) and
tools/art/gemini_sheets.json (which ids are on which sheet, for buildings_gemini.py).

    python3 tools/art/gemini_prompts.py

Sheets: one building type per row, its 3 levels in the columns. Three images per Gemini message,
then one message asking for the night versions of them. Tall buildings go on portrait sheets."""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
DONE = {"house_small", "house_american", "house_tajik", "house_log", "house_adobe", "house_brick", "house_aframe",
        "house_container", "house_med", "house_duplex", "house_asian", "cottage"}
# trees of the decor tab reuse the redrawn wild trees, the lamp is its own sprite
SKIP = {"tree", "tree_birch", "tree_pine", "tree_poplar", "tree_apple", "tree_autumn", "tree_willow", "tree_sakura",
        "tree_palm", "tree_chinar", "lamp"}
CAT = {"home": "home", "shop": "business building", "service": "city service building", "ind": "industrial building",
       "fun": "leisure place", "decor": "park and street decoration", "brand": "brand shop"}
# hand-written looks where the name alone says too little (rest: the name in English and Russian)
LOOK = {
    "bungalow": "modern house, white and dark grey cubes, flat roof, big glass windows, wooden accents",
    "dacha": "Russian dacha, small wooden country house painted green, carved window frames, veranda, vegetable beds",
    "townhouse": "row of three joined narrow terraced houses in different pastel colors, pitched roofs",
    "khrushchevka": "Soviet five-storey panel apartment block, light beige panels, small balconies",
    "dorm": "student dormitory, long brick building with many identical windows",
    "villa": "luxury villa, white walls, wide terraces, a small swimming pool",
    "apartments": "modern apartment building, 6-8 floors, warm brick and glass",
    "panel_block": "tall Soviet panel high-rise block, 9-12 floors, grey-white panels with colored balconies",
    "condo": "modern residential complex, several connected blocks, glass balconies, green roof garden",
    "dushanbe_home": "modern Dushanbe apartment building, white stone facade, Persian arches, turquoise ornaments",
    "tower": "glass skyscraper, blue mirror glass, steel frame",
    "highrise": "residential tower, cream walls, balconies on every floor, rooftop garden",
    "sky_home": "massive residential skyscraper on a very wide base, three linked tower blocks",
    "sky_villa": "tower of sky villas, stacked two-storey glass houses with trees on terraces",
    "round_tower": "round cylindrical tower, white bands and glass, round balconies",
    "deco_tower": "Art Deco tower, golden beige stone, stepped setbacks, decorative golden crown",
    "stack_tower": "cascade tower, offset stacked boxes like a staircase with green terraces",
    "twin_towers": "twin towers on a wide base joined by a glass skybridge",
    "bench": "small cosy square with benches, flower pots and a lamp on paving stones",
    "site_small": "construction site: a low brick wall being laid, bricks on pallets, a cement mixer",
    "site_house": "unfinished house: brick walls without a roof, scaffolding, stacks of planks",
    "site_crane": "big construction site with a yellow tower crane, concrete frame, fences",
}
EMBLEM = {"ezhik": "a heart", "kot": "a coffee cup", "listik": "a green leaf", "zaryadik": "a lightning bolt",
          "nitka": "a diamond", "pixelburger": "a star"}
BRAND_KIND = {"kiosk": "small street kiosk", "shop": "brand shop on the corner",
              "flag": "big flagship store with a small parking lot and a tall advertising pylon (no letters)"}

STYLE = ("Use the attached screenshot as the style reference: soft 3D city-builder render, warm sunny light from "
         "the top-left, rich colors, clean details.")
RULES = ("Flat solid pure magenta #FF00FF background everywhere, NO shadows on the ground, no ground tile, no grass "
         "plate, no road, no text, no letters or numbers on signs, no logos with words, no magenta or pink in the "
         "buildings. Camera: classic 2:1 isometric game view (about 30 degrees from above), the same angle for every "
         "building; the front corner of each building points straight down, the main entrance is on the LEFT front "
         "wall. Each building is centered in its own equal cell with empty magenta space around it, nothing touches "
         "the cell borders. Small details only right next to the walls.")
LEVELS = ("Each ROW is one building type and its 3 upgrade levels from left to right: level 1 basic, level 2 the same "
          "building improved (more details, plants, nicer materials), level 3 the same building grown bigger and "
          "grander. Keep the same colors and style across a row.")
NIGHT = ("Now make a night version of each of these {n} images: exactly the same buildings in the same positions, "
         "same magenta background. Dark blue night light on the walls and roofs, warm yellow light glowing in every "
         "window and lamp. Change nothing else.")


def buildings():
    src = open(os.path.join(ROOT, "scripts", "data.gd"), encoding="utf-8").read()
    out = []
    for bid, ru, en, cat, rest in re.findall(r'^\t"(\w+)": \{"name": \["([^"]*)", "([^"]*)"\], "cat": "(\w+)"(.*)$', src, re.M):
        size = re.search(r'"size": (\d)', rest)
        if bid in DONE or bid in SKIP or not size or size.group(1) == "0":
            continue
        out.append({"id": bid, "ru": ru, "en": en, "cat": cat, "size": int(size.group(1))})
    order = re.search(r'const ORDER := \[(.*?)\]', src, re.S).group(1)
    pos = {k: i for i, k in enumerate(re.findall(r'"(\w+)"', order))}
    out.sort(key=lambda b: (["home", "shop", "service", "ind", "fun", "decor"].index(b["cat"]) if b["cat"] in CAT else 9,
                            pos.get(b["id"], 999)))
    brands = re.findall(r'^\t"(\w+)": \{"name": \["([^"]*)", "([^"]*)"\], "sells": \["[^"]*", "([^"]*)"\].*"color": "(\w+)"', src, re.M)
    return out, brands


def tall(bid):
    meta = json.load(open(os.path.join(ROOT, "assets", "buildings", "meta.json")))
    m = meta.get("%s_1_0" % bid) or meta.get("%s_3_0" % bid) or {}
    return m.get("w", [0, 0])[1] * float(m.get("s", 1.0)) > 430


def row_text(b):
    look = LOOK.get(b["id"]) or "%s (%s), a %s" % (b["en"], b["ru"], CAT.get(b["cat"], "building"))
    big = {2: ", a large building for a 2x2 lot", 3: ", a very large building for a 3x3 lot", 4: ", a huge landmark for a 4x4 lot"}
    return look + big.get(b["size"], "")


def main():
    blds, brands = buildings()
    sheets = []
    wide = [b for b in blds if not tall(b["id"])]
    high = [b for b in blds if tall(b["id"])]
    for group, portrait in ((wide, False), (high, True)):
        per = 2 if portrait else 3
        for i in range(0, len(group), per):
            part = group[i:i + per]
            sheets.append({"ids": [b["id"] for b in part], "rows": [row_text(b) for b in part], "portrait": portrait})
    for bid, ru, en, sells, color in brands:
        rows = ["%s of the brand selling %s, brand color #%s, emblem %s" % (BRAND_KIND[k], sells, color, EMBLEM.get(bid, "a star"))
                for k in ("kiosk", "shop", "flag")]
        sheets.append({"ids": ["%s_%s" % (bid, k) for k in ("kiosk", "shop", "flag")], "rows": rows, "portrait": False, "brand": en})
    # messages of 3 images (portrait sheets together)
    msgs = []
    for portrait in (False, True):
        group = [s for s in sheets if s["portrait"] == portrait]
        for i in range(0, len(group), 3):
            msgs.append(group[i:i + 3])
    lines = ["# Промпты Gemini для всех зданий Пиксельбурга", "",
             "Как отправлять: одно сообщение = 3 картинки. К каждому сообщению прикладывайте фото-референс",
             "(`docs/style_ref.webp`). Сразу после ответа Gemini, в том же чате, отправьте сообщение «Ночь» под ним.",
             "Скачивайте картинки кнопкой загрузки (полный размер). Присылайте мне картинки и номер сообщения.",
             "", "Готово: 12 домов (листы домов 1–4). Ниже всё остальное, %d листов в %d сообщениях." % (len(sheets), len(msgs)), ""]
    plan = []
    n = 0
    for mi, msg in enumerate(msgs, 1):
        portrait = msg[0]["portrait"]
        size_txt = ("portrait 1536x2048, grid 3 columns x 2 rows, each tall cell shows the whole building from base to top"
                    if portrait else "square 2048x2048, grid 3 columns x 3 rows")
        body = [STYLE, "", "Generate %d SEPARATE images, %s. In every image: %s" % (len(msg), size_txt, RULES), "", LEVELS, ""]
        for ii, sh in enumerate(msg, 1):
            body.append("IMAGE %d:" % ii)
            for ri, r in enumerate(sh["rows"], 1):
                body.append("Row %d: %s." % (ri, r))
            body.append("")
            n += 1
            plan.append({"message": mi, "image": ii, "grid": "3x2" if portrait else "3x3", "ids": sh["ids"]})
        title = ", ".join(sorted({c for sh in msg for c in [sh.get("brand") and "бренд " + sh["brand"] or None] if c}))
        names = "; ".join(", ".join(sh["ids"]) for sh in msg)
        lines += ["## Сообщение %d%s" % (mi, " (высокие здания)" if portrait else ""), "", "Здания: `%s`" % names, "",
                  "```", "\n".join(body).strip(), "```", "", "**Ночь (в том же чате):**", "", "```", NIGHT.format(n=len(msg)), "```", ""]
    open(os.path.join(ROOT, "docs", "GEMINI_PROMPTS.md"), "w", encoding="utf-8").write("\n".join(lines))
    json.dump(plan, open(os.path.join(HERE, "gemini_sheets.json"), "w"), indent=1, ensure_ascii=False)
    print(len(blds), "buildings +", len(brands), "brands ->", len(sheets), "sheets in", len(msgs), "messages")


if __name__ == "__main__":
    main()
