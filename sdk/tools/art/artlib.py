"""Shared helpers of the art route: the manifest and its colour roles, Lab colour, the nearest-role
snap, connected pieces, cells and rows, the round mask and the review contact sheets.

    import artlib

A set is described by a manifest (JSON): the palette, the role names, and per sheet its class,
cell, canvas, roles and check values. Nothing here knows a game; every number comes from the
manifest.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw

BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


# ---------------------------------------------------------------- manifest

def load(path):
    """The manifest: `sheets` keyed by sheet name, the rest as written."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sheet(manifest, name):
    if name not in manifest["sheets"]:
        raise KeyError(f"no sheet {name} in the manifest")
    return manifest["sheets"][name]


def role_hexes(manifest, spec):
    """Hex colours a sheet snaps to: its own role list, or the master palette when it
    names none - a sheet drawn on the whole master palette is snapped to exactly that."""
    if "roles" not in spec:
        return [c.lower() for c in manifest["palette"]]
    roles = manifest["roles"]
    return [roles[r].lower() for r in spec["roles"]]


def class_of(manifest, name):
    return sheet(manifest, name)["class"]


# ---------------------------------------------------------------- colour

def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_lab(rgb):
    """sRGB (0..1, last axis 3) -> CIE L*a*b* (D65)."""
    a = np.asarray(rgb, dtype=np.float64)
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126722, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], -1)


def luma(rgb):
    """Rec. 601 luma, 0..255, of an (..., 3) uint8 array."""
    a = np.asarray(rgb, dtype=np.float64)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def nearest_indices(rgb, colours):
    """Index into `colours` (hex list) of the nearest colour for each RGB pixel, in Lab."""
    lab = rgb_to_lab(np.asarray(rgb, dtype=np.float64) / 255.0)
    plab = rgb_to_lab(np.array([hex_rgb(c) for c in colours], dtype=np.float64) / 255.0)
    return ((lab[..., None, :] - plab) ** 2).sum(-1).argmin(-1)


def nearest_distance(rgb, colours):
    """CIE76 distance from each opaque pixel to the nearest of `colours`."""
    lab = rgb_to_lab(np.asarray(rgb, dtype=np.float64) / 255.0)
    plab = rgb_to_lab(np.array([hex_rgb(c) for c in colours], dtype=np.float64) / 255.0)
    return np.sqrt(((lab[:, None, :] - plab[None, :, :]) ** 2).sum(-1)).min(-1)


def mean_lab(rgb):
    return rgb_to_lab(np.asarray(rgb, dtype=np.float64).mean(0) / 255.0)


def index_image(idx, op, colours):
    """Index array + opaque mask -> an RGBA image on exactly `colours`, hard alpha."""
    pal = np.array([hex_rgb(c) for c in colours], np.uint8)
    out = np.zeros(idx.shape + (4,), np.uint8)
    out[op, :3] = pal[idx[op]]
    out[..., 3] = np.where(op, 255, 0)
    return Image.fromarray(out, "RGBA")


def snap(im, colours, alpha=128):
    """RGBA image -> (RGBA image on exactly `colours` with hard alpha, index array, opaque mask)."""
    a = np.asarray(im.convert("RGBA"))
    op = a[..., 3] >= alpha
    idx = nearest_indices(a[..., :3], colours)
    return index_image(idx, op, colours), idx, op


# ---------------------------------------------------------------- pieces

def components(mask, diagonal=True):
    """Connected pieces of a boolean mask as (x0, y0, x1, y1, count), left to right, top to bottom."""
    m = np.asarray(mask, bool).copy()
    h, w = m.shape
    steps = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
    if not diagonal:
        steps = steps[1:6:2]
    out = []
    ys, xs = np.nonzero(m)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if not m[y0, x0]:
            continue
        stack, pts = [(y0, x0)], []
        m[y0, x0] = False
        while stack:
            y, x = stack.pop()
            pts.append((x, y))
            for dx, dy in steps:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and m[ny, nx]:
                    m[ny, nx] = False
                    stack.append((ny, nx))
        xs_, ys_ = zip(*pts)
        out.append((min(xs_), min(ys_), max(xs_) + 1, max(ys_) + 1, len(pts)))
    return sorted(out, key=lambda b: (b[0], b[1]))


def bbox(mask):
    """(x0, y0, x1, y1) of a boolean mask, or None when it is empty."""
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def opaque(im):
    return np.asarray(im.convert("RGBA"))[..., 3] >= 128


def neighbours(op, idx):
    """(count of opaque 8-neighbours, count of those sharing the pixel's colour) per pixel."""
    po = np.pad(op, 1).astype(np.int8)
    pi = np.pad(idx, 1, constant_values=-1)
    around = np.zeros(op.shape, np.int8)
    same = np.zeros(op.shape, np.int8)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            if dy == 1 and dx == 1:
                continue
            around += po[dy:dy + op.shape[0], dx:dx + op.shape[1]]
            o = po[dy:dy + op.shape[0], dx:dx + op.shape[1]].astype(bool)
            same += o & (pi[dy:dy + op.shape[0], dx:dx + op.shape[1]] == idx)
    return around, same


def lint(im, ignore=()):
    """The three pixel lints of an RGBA image: detached pieces (beyond the first), lone pixels
    (no opaque neighbour), orphan pixels (a colour none of its opaque neighbours has), with
    coordinates. Pixels in `ignore` are left out of the orphan list."""
    a = np.asarray(im.convert("RGBA"))
    op = a[..., 3] >= 128
    rgb = a[..., :3]
    idx = np.zeros(op.shape, np.int32)
    if op.any():
        _, inv = np.unique(rgb[op].reshape(-1, 3), axis=0, return_inverse=True)
        idx[op] = np.asarray(inv).reshape(-1)
    pieces = components(op)
    around, same = neighbours(op, idx)
    lone = [(int(x), int(y)) for y, x in zip(*np.nonzero(op & (around == 0)))]
    orphan = [(int(x), int(y)) for y, x in zip(*np.nonzero(op & (around > 0) & (same == 0)))
              if (int(x), int(y)) not in ignore]
    return {"detached": [(b[0], b[1], b[4]) for b in pieces[1:]],
            "lone": lone, "orphan": orphan, "pieces": len(pieces)}


def clean_orphans(idx, op, colours, min_share=6):
    """Replace an opaque pixel whose colour none of its 8 neighbours shares with the colour most of
    its opaque neighbours have (at least min_share of them). A real 1 px detail - an eye dot - is an
    orphan too, so sprites are linted before this is used on them."""
    idx, op = idx.copy(), op.copy()
    for _ in range(2):
        around, same = neighbours(op, idx)
        ys, xs = np.nonzero(op & (around > 0) & (same == 0))
        changed = False
        for y, x in zip(ys.tolist(), xs.tolist()):
            nb = idx[max(0, y - 1):y + 2, max(0, x - 1):x + 2]
            nbop = op[max(0, y - 1):y + 2, max(0, x - 1):x + 2]
            others = nb[nbop & (nb != idx[y, x])]
            if not len(others):
                continue
            vals, counts = np.unique(others, return_counts=True)
            if counts.max() >= min_share:
                idx[y, x] = vals[counts.argmax()]
                changed = True
        if not changed:
            break
    return idx, op


# ---------------------------------------------------------------- cells

def place(im, w, h):
    """The opaque content of `im`, cropped and centred on a transparent w x h cell (shrunk to fit)."""
    op = opaque(im)
    if not op.any():
        return Image.new("RGBA", (w, h), (0, 0, 0, 0))
    c = im.convert("RGBA").crop(bbox(op))
    if c.width > w or c.height > h:
        k = min(w / c.width, h / c.height)
        c = c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.NEAREST)
    cell = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cell.alpha_composite(c, ((w - c.width) // 2, (h - c.height) // 2))
    return cell


def row(cells):
    """Cells side by side in one horizontal row."""
    s = Image.new("RGBA", (sum(c.width for c in cells), max(c.height for c in cells)), (0, 0, 0, 0))
    x = 0
    for c in cells:
        s.alpha_composite(c, (x, 0))
        x += c.width
    return s


def split_row(sheet, cell):
    """The cells of a one-row sheet."""
    return [sheet.crop((i * cell[0], 0, (i + 1) * cell[0], cell[1])) for i in range(sheet.width // cell[0])]


def round_mask(size, radius=None, centre=None):
    """Boolean mask of the inscribed circle: True inside."""
    r = size / 2.0 if radius is None else radius
    c = (size / 2.0, size / 2.0) if centre is None else centre
    yy, xx = np.mgrid[0:size, 0:size]
    return np.hypot(xx + 0.5 - c[0], yy + 0.5 - c[1]) <= r


def save_png(im, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path, optimize=True)
    return os.path.getsize(path)


# ---------------------------------------------------------------- backgrounds

def modal_colour(idx, box=None):
    """The most common index of the whole index array or of a box (x, y, w, h)."""
    part = idx if box is None else idx[box[1]:box[1] + box[3], box[0]:box[0] + box[2]]
    return int(np.bincount(part.ravel()).argmax())


def flatten_zones(idx, zones, fill, feather=0):
    """Boxes (x, y, w, h) set to one flat colour: nothing sharp sits under them. With `feather`
    the box's inner edges dissolve over that many pixels through the 4x4 dither, so a dressed
    picture around it does not end on a straight cut; the canvas edges stay sharp."""
    idx = idx.copy()
    h, w = idx.shape
    yy, xx = np.mgrid[0:h, 0:w]
    thr = (np.array(BAYER4)[yy % 4, xx % 4] + 0.5) / 16.0
    for x, y, zw, zh in zones:
        inside = np.zeros((h, w), bool)
        inside[y:y + zh, x:x + zw] = True
        if not feather:
            idx[inside] = fill
            continue
        # the distance to the box's border in pixels, not counting the canvas's own edge
        dist = np.zeros((h, w), int)
        dist[y:y + zh, x:x + zw] = _border_distance(zh, zw, feather)
        idx[inside & (dist >= feather)] = fill
        band = inside & (dist < feather)
        # nearer the border more of the picture survives
        idx[band & (thr <= (dist + 0.5) / (feather + 1))] = fill
    return idx


def _border_distance(h, w, n):
    """For every pixel of an h x w box, how far it is from the box's border, capped at n; a
    border lying on the canvas edge (the first or last row or column of the picture) is not one."""
    yy, xx = np.mgrid[0:h, 0:w]
    out = np.minimum(np.where(yy > 0, yy, n), np.where(yy < h - 1, h - 1 - yy, n))
    out = np.minimum(out, np.minimum(np.where(xx > 0, xx, n), np.where(xx < w - 1, w - 1 - xx, n)))
    return np.minimum(out, n)


def vignette(idx, col, r0, r1, strength, exponent=1.3, centre=None):
    """Darken toward the round rim with an ordered dither: the fraction of the way to `col` at
    radius r, decided per pixel by a 4x4 Bayer threshold. Inside r0 nothing changes."""
    idx = idx.copy()
    h, w = idx.shape
    c = (w / 2.0, h / 2.0) if centre is None else centre
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(xx + 0.5 - c[0], yy + 0.5 - c[1])
    v = np.clip((r - r0) / (r1 - r0), 0, 1) ** exponent * strength
    thr = np.array(BAYER4)[yy % 4, xx % 4] / 16.0 + 1 / 32.0
    idx[v > thr] = col
    return idx


def checker(size, cell=8, colours=((60, 60, 60), (90, 90, 90))):
    w, h = size
    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=colours[((x // cell) + (y // cell)) % 2])
    return im


# ---------------------------------------------------------------- review

def upscale(im, s):
    return im.convert("RGBA").resize((im.width * s, im.height * s), Image.NEAREST)


def contact(items, path, scale=6, bg=(46, 66, 40, 255), cols=1, label=True, gap=6, back=None):
    """One review image out of (label, RGBA image) items, nearest-neighbour upscaled. `back` is a
    background mode for each tile: a colour tuple, "black" or "checker"."""
    tiles = []
    for lab, im in items:
        t = upscale(im, scale)
        if back == "checker":
            b = checker(t.size, 2 * scale).convert("RGBA")
        else:
            b = Image.new("RGBA", t.size, (0, 0, 0, 255) if back == "black" else back)
        b.alpha_composite(t)
        tiles.append((lab, b))
    cw = max(t.width for _, t in tiles) + gap * 2
    ch = max(t.height for _, t in tiles) + gap * 2 + (14 if label else 0)
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * cw, rows * ch), bg)
    d = ImageDraw.Draw(sheet)
    for i, (lab, t) in enumerate(tiles):
        x, y = (i % cols) * cw, (i // cols) * ch
        if label:
            d.text((x + gap, y + 1), lab, fill=(255, 255, 255, 255))
        sheet.alpha_composite(t, (x + gap, y + gap + (14 if label else 0)))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    sheet.save(path)
    return sheet.size
