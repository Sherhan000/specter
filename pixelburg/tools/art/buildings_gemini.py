"""Buildings redrawn by Gemini: one picture per level, mirrored for the other side.

    python3 tools/art/buildings_gemini.py SHEET COLSxROWS id1,id2,... [levels=3] [fill=0.92] [night=NIGHT_SHEET]

The sheet has one building type per row and its levels in the columns (art_src/buildings/*.jpg).
For every level it writes assets/buildings/g_<id>_<lvl>.png (2x the world size, drawn at scale 0.5),
the shadow for both sides (_sh, _shf, thrown to the right like the sun of the game) and the lit windows
for the night (_glow), and puts the four rotations of every level into meta.json: rotations 0 and 2 use the
picture as it is, 1 and 3 mirrored. The old sprites of these ids are removed (base, rooms and door
animation points are dropped; the logical door and entry stay as they were)."""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cut_icons import key_magenta  # noqa: E402
from nature_gemini import despill  # noqa: E402

OUT = os.path.join(HERE, "..", "..", "assets", "buildings")
K = 2.0          # texture pixels per world pixel
TILE_W = 320.0   # world width of one tile (Iso.TW)
HY = 80.0


SR_MODEL = os.environ.get("SR_MODEL")   # LapSRN_x2.pb: big buildings get a neural x2 so they also reach K
_sr = None


def sr_x2(im):
    global _sr
    import cv2
    from upscale_buildings import bleed
    if _sr is None:
        _sr = cv2.dnn_superres.DnnSuperResImpl_create()
        _sr.readModel(SR_MODEL)
        _sr.setModel("lapsrn", 2)
    rgba = np.asarray(im.convert("RGBA"))
    big = _sr.upsample(np.ascontiguousarray(bleed(rgba)[..., ::-1]))[..., ::-1]
    alpha = np.asarray(im.getchannel("A").resize((big.shape[1], big.shape[0]), Image.BICUBIC))
    return Image.fromarray(np.dstack([big, alpha]).astype(np.uint8), "RGBA")


def load_sheet(path, size=None):
    """RGB of a sheet, cropped to the magenta area (a screenshot may carry a frame around it)."""
    img = np.asarray(Image.open(path).convert("RGB")).astype(float)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    mag = (r > 180) & (b > 180) & (g < 90)
    rows = np.nonzero(mag.mean(1) > 0.2)[0]
    cols = np.nonzero(mag.mean(0) > 0.2)[0]
    img = img[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
    # thin darker magenta grid lines between the cells count as background
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    line = (np.minimum(r, b) - g > 90) & (np.abs(r - b) < 70)
    img[line] = (255, 0, 255)
    if size and (img.shape[1], img.shape[0]) != size:
        img = np.asarray(Image.fromarray(img.astype(np.uint8)).resize(size, Image.LANCZOS)).astype(float)
    return img


def cells(sheet, cols, rows, night=None):
    """Yields (row, col, keyed building, its night picture lined up with it or None)."""
    img = load_sheet(sheet)
    h, w = img.shape[:2]
    rgb, alpha = key_magenta(img)
    nrgb = nalpha = None
    if night:
        nimg = load_sheet(night, (w, h))
        nrgb, nalpha = key_magenta(nimg)
    for r in range(rows):
        for c in range(cols):
            y0, y1 = int(h * r / rows), int(h * (r + 1) / rows)
            x0, x1 = int(w * c / cols), int(w * (c + 1) / cols)
            a = alpha[y0:y1, x0:x1]
            lab, n = ndimage.label(a > 0.5)
            if n == 0:
                yield r, c, None, None
                continue
            sizes = ndimage.sum(np.ones_like(a), lab, range(1, n + 1))
            keep = np.isin(lab, [k + 1 for k, s in enumerate(sizes) if s > sizes.max() * 0.01])
            a = a * ndimage.binary_dilation(keep, iterations=3)
            ys, xs = np.where(a > 0.05)
            by0, by1, bx0, bx1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
            part = np.dstack([rgb[y0:y1, x0:x1], a * 255])[by0:by1, bx0:bx1]
            im = despill(Image.fromarray(np.clip(part, 0, 255).astype(np.uint8), "RGBA"))
            npart = None
            if nrgb is not None:
                # the night picture is redrawn by Gemini: find the small shift that lines it up
                best, bd = (0, 0), 1e9
                ref = a[by0:by1, bx0:bx1] > 0.5
                for dy in range(-12, 13, 2):
                    for dx in range(-12, 13, 2):
                        yy0, xx0 = y0 + by0 + dy, x0 + bx0 + dx
                        if yy0 < 0 or xx0 < 0 or yy0 + ref.shape[0] > h or xx0 + ref.shape[1] > w:
                            continue
                        d = np.mean(ref != (nalpha[yy0:yy0 + ref.shape[0], xx0:xx0 + ref.shape[1]] > 0.5))
                        if d < bd:
                            bd, best = d, (dx, dy)
                for dy in range(best[1] - 1, best[1] + 2):
                    for dx in range(best[0] - 1, best[0] + 2):
                        yy0, xx0 = y0 + by0 + dy, x0 + bx0 + dx
                        if yy0 < 0 or xx0 < 0 or yy0 + ref.shape[0] > h or xx0 + ref.shape[1] > w:
                            continue
                        d = np.mean(ref != (nalpha[yy0:yy0 + ref.shape[0], xx0:xx0 + ref.shape[1]] > 0.5))
                        if d < bd:
                            bd, best = d, (dx, dy)
                yy0, xx0 = y0 + by0 + best[1], x0 + bx0 + best[0]
                npart = nrgb[yy0:yy0 + ref.shape[0], xx0:xx0 + ref.shape[1]]
                print("   night %d,%d shift %s mismatch %.3f" % (r, c, best, bd))
            yield r, c, im, npart


def night_windows(day, night):
    """Lit windows: warm bright pixels of the night picture that are not just as bright by day."""
    d = np.asarray(day).astype(float)
    n = night
    lum_d = d[..., :3] @ [0.3, 0.59, 0.11]
    lum_n = n @ [0.3, 0.59, 0.11]
    warm = (n[..., 0] > 165) & (n[..., 1] > 105) & (n[..., 0] > n[..., 2] + 45)
    lit = warm & (lum_n > 120) & (lum_n > lum_d * 0.8) & (d[..., 3] > 128)
    lit = ndimage.binary_opening(lit, iterations=1)
    out = np.zeros(d.shape, np.uint8)
    out[..., :3] = np.clip(n * 1.05, 0, 255).astype(np.uint8)
    out[..., 3] = (ndimage.gaussian_filter(lit.astype(float), 0.7) * 240).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA"), int(lit.sum())


def shadow(im, anchor, flip, kt):
    """Ground shadow: the silhouette thrown up-right and flattened. Returns (image, offset to anchor)."""
    if flip:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
        anchor = (im.width - anchor[0], anchor[1])
    a = np.asarray(im)[..., 3].astype(float) / 255.0
    ys, xs = np.nonzero(a > 0.3)
    hgt = np.maximum(0.0, anchor[1] - ys - 0.25 * HY * kt)   # height above the ground (roughly)
    sx = xs + hgt * 0.55
    sy = ys + hgt * 0.62
    pad = int(a.shape[0] * 0.6)
    W, H = a.shape[1] + pad, a.shape[0] + 8
    out = np.zeros((H, W))
    xi = np.clip(sx.round().astype(int), 0, W - 1)
    yi = np.clip(sy.round().astype(int), 0, H - 1)
    out[yi, xi] = 1.0
    out = np.maximum(out, np.pad(a, ((0, H - a.shape[0]), (0, W - a.shape[1])), constant_values=0) > 0.3)
    img = Image.fromarray((out * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(5))
    sh = np.zeros((H, W, 4), np.uint8)
    sh[..., :3] = (22, 30, 20)
    sh[..., 3] = (np.asarray(img).astype(float) * 0.38).astype(np.uint8)
    res = Image.fromarray(sh, "RGBA")
    ys2, xs2 = np.nonzero(sh[..., 3] > 3)
    box = (xs2.min(), ys2.min(), xs2.max() + 1, ys2.max() + 1)
    return res.crop(box), (box[0] - anchor[0], box[1] - anchor[1])


def windows(im):
    """Night windows: glassy pixels (blue-grey, lighter than the wall around) turn warm yellow."""
    a = np.asarray(im).astype(float)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1)
    glass = (b > r + 12) & (b >= g - 4) & (sat > 0.12) & (mx > 90) & (al > 200)
    glass = ndimage.binary_opening(glass, iterations=1)
    lab, n = ndimage.label(glass)
    if n:
        sizes = ndimage.sum(glass, lab, range(1, n + 1))
        # windows are small blobs; big blue areas are roofs or pools
        drop = [k + 1 for k, s in enumerate(sizes) if s > glass.size * 0.01 or s < 6]
        # a window has a light frame around the glass; blue siding or a blue roof does not
        light = (mn > 175) & (sat < 0.18)
        objs = ndimage.find_objects(lab)
        for k, sl in enumerate(objs):
            if k + 1 in drop or sl is None:
                continue
            blob = lab[sl] == k + 1
            ring = ndimage.binary_dilation(blob, iterations=2) & ~blob
            if ring.sum() == 0 or light[sl][ring].mean() < 0.35:
                drop.append(k + 1)
        glass &= ~np.isin(lab, drop)
    out = np.zeros(a.shape, np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = 255, 206, 120
    out[..., 3] = (ndimage.gaussian_filter(glass.astype(float), 0.8) * 235).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA"), int(glass.sum())


def door(im, anchor, kt, size, fill):
    """Door corners a (bottom left), b (bottom right), t (top left) in world units from the anchor:
    a brown upright blob low on the left wall, else a door in the middle of the left wall."""
    a = np.asarray(im).astype(float)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1)
    wood = (r > g) & (g > b) & (r - b > 30) & (mx > 55) & (mx < 175) & (sat > 0.3) & (al > 200)
    lab, n = ndimage.label(ndimage.binary_opening(wood, iterations=1))
    H, W = wood.shape
    best = None
    for k, sl in enumerate(ndimage.find_objects(lab)):
        if sl is None:
            continue
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        area = int((lab[sl] == k + 1).sum())
        cx, cy = (sl[1].start + sl[1].stop) / 2, (sl[0].start + sl[0].stop) / 2
        if h > w * 1.1 and area > W * H * 0.002 and cy > H * 0.45 and cx < W * 0.55 and h < H * 0.3:
            if best is None or area > best[0]:
                best = (area, k + 1, sl)
    if best:
        blob = lab == best[1]
        ys, xs = np.nonzero(blob)
        x0, x1 = xs.min(), xs.max()
        pa = (x0, ys[xs == x0].max())
        # the left wall runs down to the right at the iso slope 1:2; the blob's right column can be cut short
        pb = (x1, pa[1] + 0.5 * (x1 - x0))
        pt = (x0, ys[xs == x0].min())
        to_w = lambda p: [round((p[0] - anchor[0]) / kt, 1), round((p[1] - anchor[1]) / kt, 1)]
        return to_w(pa), to_w(pb), to_w(pt)
    mx_, my_ = -80.0 * size * fill, -40.0 * size * fill
    return [mx_ - 9, my_ - 4.5], [mx_ + 9, my_ + 4.5], [mx_ - 9, my_ - 30.5]


def main(sheet, grid, ids, levels=3, fill=0.92, night=None, single=False):
    cols, rows = (int(v) for v in grid.lower().split("x"))
    meta_path = os.path.join(OUT, "meta.json")
    meta = json.load(open(meta_path))
    sizes = {}
    data_src = open(os.path.join(HERE, "..", "..", "scripts", "data.gd")).read()
    for bid in ids:
        if bid == "-":
            continue
        if '"%s": {' % bid not in data_src:
            # brand branches are made in code: kiosk and shop 1x1, flagship 2x2
            sizes[bid] = 2 if bid.endswith("_flag") else 1
            continue
        i = data_src.index('"%s": {' % bid)
        j = data_src.index('"size": ', i)
        sizes[bid] = int(data_src[j + 8:j + 9])
    old_meta = dict(meta)
    old_path = os.environ.get("OLD_META")
    if old_path:
        old_meta = json.load(open(old_path))
    for r, c, im, npart in cells(sheet, cols, rows, night):
        if single:
            # one object per cell, the same picture for all three levels; "-" skips a cell
            i = r * cols + c
            if im is None or i >= len(ids) or ids[i] == "-":
                continue
            bid, lvl = ids[i], 1
        elif im is None or r >= len(ids) or c >= levels:
            continue
        else:
            bid, lvl = ids[r], c + 1
        size = sizes[bid]
        # texture pixels per world pixel: up to K, but never blown up from a small picture
        world_w = fill * size * TILE_W
        if single and im.height > im.width:
            # tall thin objects (flagpole, clock tower, minaret): as tall as the old sprite, not as wide as the lot
            old0 = old_meta.get("%s_1_0" % bid, {})
            if old0.get("w"):
                world_w = min(world_w, im.width * old0["w"][1] * float(old0.get("s", 1.0)) / im.height * 1.1)
        glow, nwin = night_windows(im, npart) if npart is not None else (None, 0)
        if SR_MODEL and im.width / world_w < K * 0.95:
            # too small for 2x even from the sharp sheet: one more neural x2 before the resize
            im = sr_x2(im)
        kt = min(K, max(1.0, im.width / world_w))
        k = world_w * kt / im.width
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        # anchor = the front corner of the footprint: middle of the picture, a little below its lowest point
        anchor = (im.width / 2.0, im.height - 1 + 0.05 * size * HY * kt)
        base = "g_%s_%d" % (bid, lvl)
        im.save(os.path.join(OUT, base + ".png"))
        if glow is not None:
            glow = glow.resize(im.size, Image.LANCZOS)
        if nwin:
            glow.save(os.path.join(OUT, base + "_glow.png"))
        sh_img, sh_o = shadow(im, anchor, False, kt)
        sh_img.save(os.path.join(OUT, base + "_sh.png"))
        shf_img, shf_o = shadow(im, anchor, True, kt)
        shf_img.save(os.path.join(OUT, base + "_shf.png"))
        o = [-anchor[0], -anchor[1]]
        da, db, dt = door(im, anchor, kt, size, fill)
        for rot, lv in [(r_, l_) for l_ in ((1, 2, 3) if single else (lvl,)) for r_ in range(4)]:
            name = "%s_%d_%d" % (bid, lv, rot)
            old = meta.get(name, {})
            flip = rot in (1, 3)
            m = {"size": size, "tex": base, "flip": flip, "s": 1.0 / kt, "o": [round(o[0], 1), round(o[1], 1)],
                 "w": [im.width, im.height], "height": old.get("height", 0)}
            mir = (lambda p: [-p[0], p[1]]) if flip else (lambda p: list(p))
            m["points"] = {"door_a": mir(da), "door_b": mir(db), "door_t": mir(dt)}
            for key in ("door_g", "entry_g"):
                if key in old:
                    m[key] = old[key]
            if nwin:
                m["glow2"] = {"tex": base + "_glow", "o": m["o"], "w": m["w"], "flip": flip}
            so = shf_o if flip else sh_o
            st = shf_img if flip else sh_img
            # the shadow file is already drawn for its side: never mirrored, offset kept as it is
            m["sh2"] = {"tex": base + ("_shf" if flip else "_sh"), "o": [so[0], so[1]], "w": [st.width, st.height], "flip": False}
            meta[name] = m
        print(bid, lvl, im.size, "x%.2f" % kt, "windows", nwin)
    # the old pictures of these buildings go away
    removed = 0
    for bid in ids:
        if bid == "-":
            continue
        for f in glob.glob(os.path.join(OUT, "%s_[0-9]_[0-9]*" % bid)):
            os.remove(f)
            removed += 1
    json.dump(meta, open(meta_path, "w"), separators=(",", ":"))
    print("removed old files:", removed)


if __name__ == "__main__":
    opts = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
    main(sys.argv[1], sys.argv[2], sys.argv[3].split(","), int(opts.get("levels", 3)), float(opts.get("fill", 0.92)),
         opts.get("night"), opts.get("single") == "1")
