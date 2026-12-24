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


# no levels and no windows: one picture serves all three levels, no night version needed
SINGLE = ["flowerbed", "bench", "gazebo", "picnic", "flag_pole", "bike_rental", "art_sculpture", "playground", "fountain",
          "park", "pond", "plaza", "statue", "beach_umbrella", "lifeguard_tower", "clock_tower", "triumph_arch", "minaret",
          "site_small", "site_house", "site_crane"]
PROPS = [("bus_stop", "bus stop shelter with a bench and a glass roof"), ("lamp_classic", "classic black cast-iron street lamp"),
         ("lamp_modern", "modern slim grey street lamp with an LED head"), ("lamp_lantern", "old lantern street lamp on a carved post"),
         ("tlight", "traffic light on a pole"), ("sale_sign", "small A-frame sale sign board without letters"),
         ("scaffold_1", "construction scaffolding with green safety net for a small 1x1 lot"),
         ("scaffold_2", "construction scaffolding with green safety net and a small crane for a 2x2 lot"),
         ("scaffold_3", "big construction site with scaffolding and a tower crane for a 3x3 lot"),
         ("scaffold_4", "huge construction site with two tower cranes for a 4x4 lot"), ("placards", "a few protest placards on sticks without letters")]
CARS = ["sedan", "hatch", "suv", "minivan", "pickup", "van", "taxi", "police", "ambulance", "fire", "garbage", "bus", "micro",
        "cabrio", "sports", "limo", "retro", "icecream", "delivery", "mixer", "truck"]
CAR_LOOK = {"hatch": "small hatchback", "micro": "tiny city microcar", "cabrio": "open convertible", "fire": "red fire engine",
            "garbage": "garbage truck", "icecream": "ice cream van", "delivery": "delivery van", "mixer": "concrete mixer truck",
            "bus": "yellow city bus", "retro": "retro car from the 1960s", "limo": "black limousine", "sports": "red sports car"}
SINGLES_TXT = ("Each cell is ONE separate object (no upgrade levels), all at the same scale as they would stand in one "
               "city, centered in its own equal square cell.")


def main():
    blds, brands = buildings()
    blds = [b for b in blds if b["id"] not in SINGLE]
    rows = [{"id": b["id"], "text": row_text(b), "tall": tall(b["id"])} for b in blds]
    for bid, ru, en, sells, color in brands:
        for k in ("kiosk", "shop", "flag"):
            rows.append({"id": "%s_%s" % (bid, k), "text": "%s of the brand selling %s, brand color #%s, emblem %s"
                         % (BRAND_KIND[k], sells, color, EMBLEM.get(bid, "a star")), "tall": False})
    sheets = []
    wide = [r for r in rows if not r["tall"]]
    high = [r for r in rows if r["tall"]]
    for i in range(0, len(wide), 4):
        sheets.append({"kind": "levels", "grid": "3x4", "rows": wide[i:i + 4]})
    for i in range(0, len(high), 2):
        sheets.append({"kind": "tall", "grid": "3x2", "rows": high[i:i + 2]})
    singles = [{"id": b, "text": LOOK.get(b) or next(("%s (%s)" % (x["en"], x["ru"]) for x in buildings()[0] if x["id"] == b), b)}
               for b in SINGLE]
    singles += [{"id": k, "text": t} for k, t in PROPS]
    for i in range(0, len(singles), 16):
        sheets.append({"kind": "single", "grid": "4x4", "cells": singles[i:i + 16]})
    cells = []
    for c in CARS:
        look = CAR_LOOK.get(c, c)
        cells.append({"id": "car_%s_a" % c, "text": "%s driving towards the bottom-left (we see its front and left side)" % look})
        cells.append({"id": "car_%s_b" % c, "text": "the same %s driving towards the top-left (we see its back and left side)" % look})
    for i in range(0, len(cells), 16):
        sheets.append({"kind": "cars", "grid": "4x4", "cells": cells[i:i + 16]})
    # messages: up to 3 images of the same kind; night only for buildings with windows
    msgs = []
    for kind in ("levels", "tall", "single", "cars"):
        group = [s for s in sheets if s["kind"] == kind]
        for i in range(0, len(group), 3):
            msgs.append(group[i:i + 3])
    head = {"levels": "square 2048x2048, grid 3 columns x 4 rows (12 equal square cells)",
            "tall": "portrait 1536x2048, grid 3 columns x 2 rows, each tall cell shows the whole building from base to top",
            "single": "square 2048x2048, grid 4 columns x 4 rows (16 equal square cells)",
            "cars": "square 2048x2048, grid 4 columns x 4 rows (16 equal square cells)"}
    total_imgs = sum(len(m) * (2 if m[0]["kind"] in ("levels", "tall") else 1) for m in msgs)
    lines = ["# Промпты Gemini для всего Пиксельбурга", "",
             "Одно сообщение = до 3 картинок. К каждому сообщению прикладывайте фото-референс (`docs/style_ref.webp`).",
             "Где есть блок «Ночь», отправьте его в том же чате сразу после ответа Gemini. Где его нет, ночь не нужна.",
             "Скачивайте кнопкой загрузки (полный размер). Присылайте мне картинки и номер сообщения.", "",
             "Чтобы лимит картинок кончался медленнее: на листе 4 здания вместо 3, украшения и фонари одной картинкой на все",
             "уровни и без ночи, машины без ночи (фары рисует игра). Всего %d картинок вместо примерно 160." % total_imgs, "",
             "Уже готово или уже у вас: 12 домов (листы домов 1–4) и 18 домов из прошлых промптов. Если вы их уже",
             "сгенерировали, присылайте; если нет, они есть ниже в новом, более экономном виде.", ""]
    plan = []
    for mi, msg in enumerate(msgs, 1):
        kind = msg[0]["kind"]
        body = [STYLE if kind != "cars" else STYLE.replace("building", "vehicle"), "",
                "Generate %d SEPARATE images, %s. In every image: %s" % (len(msg), head[kind],
                RULES if kind != "cars" else RULES.replace("the main entrance is on the LEFT front wall", "every vehicle is about the same scale as a real car next to a small house")),
                ""]
        body.append(LEVELS if kind in ("levels", "tall") else SINGLES_TXT)
        body.append("")
        for ii, sh in enumerate(msg, 1):
            body.append("IMAGE %d:" % ii)
            if kind in ("levels", "tall"):
                for ri, r in enumerate(sh["rows"], 1):
                    body.append("Row %d: %s." % (ri, r["text"]))
                ids = [r["id"] for r in sh["rows"]]
            else:
                for ci, c in enumerate(sh["cells"], 1):
                    body.append("%d %s;" % (ci, c["text"]))
                ids = [c["id"] for c in sh["cells"]]
            body.append("")
            plan.append({"message": mi, "image": ii, "kind": kind, "grid": sh["grid"], "ids": ids})
        title = {"levels": "", "tall": " (высокие здания)", "single": " (украшения, фонари, стройки — без ночи)",
                 "cars": " (машины — без ночи)"}[kind]
        lines += ["## Сообщение %d%s" % (mi, title), "", "```", "\n".join(body).strip(), "```", ""]
        if kind in ("levels", "tall"):
            lines += ["**Ночь (в том же чате):**", "", "```", NIGHT.format(n=len(msg)), "```", ""]
    lines += ["## На будущее: новое здание", "",
              "Когда в игре появится новое здание, я пришлю его строку. Шаблон — как в сообщениях выше, только с одной",
              "строкой; лучше копить по 4 новых здания и отправлять одним листом.", "",
              "## На будущее: новые иконки", "", "```",
              "Make a new sticker sheet in exactly the same format as the second attached image (free-standing glossy icons "
              "on a flat magenta background). Use the first attached image only as the color and mood reference. Square "
              "image 2048x2048, flat solid pure magenta #FF00FF background, 16 free-standing icons in 4 rows of 4, evenly "
              "spaced, all the same size. Style: glossy soft 3D cartoon icons like stickers, rounded chunky shapes, thin "
              "dark outline. Forbidden: square tiles, plates, frames, white background, text, letters, numbers, magenta "
              "inside the icons. Icons, left to right, top to bottom: <список>",
              "```", "", "Не нарисуют нейросетью нормально (оставляю как есть): анимированные человечки и звери", "(у них по 12 кадров движения), облака и эффекты.", ""]
    open(os.path.join(ROOT, "docs", "GEMINI_PROMPTS.md"), "w", encoding="utf-8").write("\n".join(lines))
    json.dump(plan, open(os.path.join(HERE, "gemini_sheets.json"), "w"), indent=1, ensure_ascii=False)
    print(len(rows), "rows,", len(sheets), "sheets,", len(msgs), "messages,", total_imgs, "images with nights")


if __name__ == "__main__":
    main()
