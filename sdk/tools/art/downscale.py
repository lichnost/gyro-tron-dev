"""A large picture to an init draft of an exact size: the art pixel grid is detected and snapped,
the background is keyed off by its border colour, the content is cropped and resampled, and the
result is centred on a transparent canvas (or, in the opaque mode, the whole picture is
resampled by area to the canvas).

    python tools/art/downscale.py <in.png> <out.png> --mode sprite --width W --height H [--fill N]
    python tools/art/downscale.py <in.png> <out.png> --mode strip --cells N --width W --height H
    python tools/art/downscale.py <in.png> <out.png> --mode opaque --width W --height H

`--key auto` (the border's colour, when it covers 75 % of the border), `none` or a hex colour;
`--grid auto`, a block size in picture pixels or `none`; `--fill` is the longest side the content
is brought to (a number or `min,max`), by default 85 % of the cell's short side.
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artlib  # noqa: E402

MAX_GRID = 64.0
EDGE_DE = 4.0            # a CIE76 change between neighbours that counts as an edge
GRID_ERROR = 0.15        # the lattice error above which a picture has no pixel grid
KEY_SHARE = 0.75         # the share of the border a colour must cover to be the key


def cie76(a, b):
    return np.sqrt(((a - b) ** 2).sum(-1))


def lab_of(a):
    return artlib.rgb_to_lab(a.astype(np.float64) / 255.0)


# ---------------------------------------------------------------- grid
# The art pixel grid is found the way a pixel-art extractor does it: a profile of colour changes
# along each axis, its peaks, and the spacing that puts the most prominent peaks on a lattice with
# the fewest missing edges. It holds for a fractional and a slightly uneven grid, which is what a
# diffusion model draws; a search for the most uniform block does not.

def edge_profile(lab, threshold=EDGE_DE):
    """Fraction of the rows that change colour between x and x + 1, scaled to 1."""
    prof = np.append((cie76(lab[:, 1:], lab[:, :-1]) > threshold).mean(0), 0.0)
    return prof / prof.max() if prof.max() > 0 else prof


def peaks_and_prominences(p):
    """Local maxima of a 1-D profile and their prominences: the height above the higher of the two
    valleys that enclose them."""
    out = []
    for i in range(1, len(p) - 1):
        if not (p[i] > p[i - 1] and p[i] >= p[i + 1] and p[i] > 0):
            continue
        valleys = []
        for seg in (p[i - 1::-1], p[i + 1:]):
            m = p[i]
            for v in seg:
                m = min(m, v)
                if v > p[i]:
                    break
            valleys.append(m)
        out.append((i, p[i] - max(valleys)))
    if not out:
        return np.zeros(0), np.zeros(0)
    return np.array([o[0] for o in out], float), np.array([o[1] for o in out])


def spacing_errors(spacings, sorted_x, min_x, max_x):
    """Per candidate spacing: the rms miss of the gaps between the peaks from whole spacings, over
    the spacing, plus the share of the lattice's edges that are missing."""
    d = np.diff(sorted_x)[:, None]
    exp = np.maximum(1, np.round(d / spacings[None, :]))
    rmse = np.sqrt(((d - exp * spacings[None, :]) ** 2).mean(0)) / spacings
    missing = np.round((max(0.0, sorted_x.min() - min_x) + max(0.0, max_x - sorted_x.max())) / spacings)
    gaps = np.maximum(0, exp - 1).sum(0) + missing
    return rmse + gaps / np.maximum(exp.sum(0) + missing, 1)


def find_spacing(peaks, prominences, length, min_fraction=0.2, smallest=2.5, largest=MAX_GRID):
    """(spacing, error) of the lattice that fits the most prominent peaks."""
    if len(peaks) < 5:
        return None, 1.0
    peaks = peaks[np.argsort(-prominences)]
    min_peaks = max(3, int(len(peaks) * min_fraction))
    spacings = np.exp(np.arange(np.log(smallest), np.log(largest), 0.01))
    best = (1.0, None)
    for count in range(min_peaks, len(peaks) + 1):
        err = spacing_errors(spacings, np.sort(peaks[:count]), 0.0, float(length))
        i = int(err.argmin())
        if err[i] < best[0]:
            best = (float(err[i]), float(spacings[i]))
    return best[1], best[0]


def find_edges(peaks, prominences, spacing, trim=0.7, gap_fraction=1.5):
    """Pixel edges: the peaks left after dropping the lesser of two within `trim` of a spacing,
    with the missing edges of a gap spread evenly over it."""
    kept = []
    for x in peaks[np.argsort(-prominences)]:
        if all(abs(x - k) > spacing * trim for k in kept):
            kept.append(x)
    kept = sorted(kept)
    if not kept:
        return None
    edges = [kept[0] - spacing]
    for a, b in zip(kept, kept[1:]):
        edges.append(a)
        if b - a > spacing * gap_fraction:
            n = max(1, int(round((b - a) / spacing) - 1))
            edges.extend(a + (b - a) * (i + 1) / (n + 1) for i in range(n))
    edges.append(kept[-1] + spacing)
    return np.array(edges, np.float64) + 0.5


def detect_grid(a, max_grid=MAX_GRID):
    """(x spacing, y spacing, error) of the art pixel grid, or (None, None, error) when the picture
    has none: too few peaks a side, or a lattice whose edges mostly do not exist."""
    lab = lab_of(a)
    px, mx, sx, ex = axis_lattice(lab)
    py, my, sy, ey = axis_lattice(np.swapaxes(lab, 0, 1))
    error = max(ex, ey)
    if sx is None or sy is None or error > GRID_ERROR or sx / sy > 1.6 or sy / sx > 1.6:
        return None, None, error
    return sx, sy, error


def axis_lattice(lab, spacing=None):
    """(peaks, prominences, spacing, error) along x of a Lab picture."""
    peaks, prom = peaks_and_prominences(edge_profile(lab))
    s, e = (spacing, 0.0) if spacing else find_spacing(peaks, prom, lab.shape[1])
    return peaks, prom, s, e


def to_grid(a, sx, sy):
    """The picture snapped to its grid: one pixel per cell, the colour at the cell's centre."""
    lab = lab_of(a)
    edges = []
    for along_x, s in ((True, sx), (False, sy)):
        peaks, prom, _, _ = axis_lattice(lab if along_x else np.swapaxes(lab, 0, 1), s)
        e = find_edges(peaks, prom, s)
        if e is None:
            return None
        edges.append(e)
    ex, ey = edges
    cx = np.clip(np.round((ex[:-1] + ex[1:]) / 2 - 0.5).astype(int), 0, a.shape[1] - 1)
    cy = np.clip(np.round((ey[:-1] + ey[1:]) / 2 - 0.5).astype(int), 0, a.shape[0] - 1)
    return a[cy][:, cx]


# ---------------------------------------------------------------- key

def lab_to_rgb(mean):
    f = [(mean[0] + 16) / 116, mean[1] / 500 + (mean[0] + 16) / 116, (mean[0] + 16) / 116 - mean[2] / 200]
    xyz = [v ** 3 if v ** 3 > 0.008856 else (v - 16 / 116) / 7.787 for v in (f[1], f[0], f[2])]
    xyz = np.array(xyz) * [0.95047, 1.0, 1.08883]
    m = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560],
                  [0.0556434, -0.2040259, 1.0572252]])
    lin = np.maximum(xyz @ m.T, 0)
    rgb = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    return np.clip(np.round(rgb * 255), 0, 255)


def edge_colour(a, threshold=10.0):
    """The most common colour along the picture's border (a band of 2 % of the height) and the share
    of the border it covers, colours within a CIE76 of `threshold` counted as one."""
    lab = lab_of(a)
    depth = int(lab.shape[0] * 0.02) + 1
    edge = np.vstack([lab[:depth].reshape(-1, 3), lab[-depth:].reshape(-1, 3),
                      lab[:, :depth].reshape(-1, 3), lab[:, -depth:].reshape(-1, 3)])
    total = len(edge)
    best = (lab[0, 0], 0.0)
    while len(edge):
        same = cie76(edge[0], edge) < threshold
        if same.sum() / total > best[1]:
            best = (edge[same].mean(0), same.sum() / total)
        edge = edge[~same]
    return lab_to_rgb(best[0]), best[1]


def keyed_mask(a, key_rgb, tol, hole=64):
    """Transparent where the picture is the key colour: everything joined to the border (a flood
    from it) and the enclosed holes of the key colour (a slot, a cut-out) of `hole` px or more."""
    near = np.sqrt(((a.astype(np.float64) - key_rgb) ** 2).sum(-1)) <= tol
    m = np.zeros(near.shape, bool)
    m[0, :] = near[0, :]
    m[-1, :] = near[-1, :]
    m[:, 0] |= near[:, 0]
    m[:, -1] |= near[:, -1]
    while True:
        g = m.copy()
        g[1:, :] |= m[:-1, :]
        g[:-1, :] |= m[1:, :]
        g[:, 1:] |= m[:, :-1]
        g[:, :-1] |= m[:, 1:]
        g &= near
        if (g == m).all():
            m = g
            for x0, y0, x1, y1, n in artlib.components(near & ~m):
                if n >= hole:
                    m[y0:y1 + 1, x0:x1 + 1] = True
            return m
        m = g


def defringe(im, rounds=2):
    """An edge pixel (touching transparency) whose colour none of its opaque neighbours has takes
    the colour most of them have: the mixed rim the key leaves behind goes."""
    a = np.asarray(im.convert("RGBA")).copy()
    for _ in range(rounds):
        op = a[..., 3] >= 128
        pal, inv = np.unique(a[..., :3][op].reshape(-1, 3), axis=0, return_inverse=True)
        idx = np.zeros(op.shape, np.int32)
        idx[op] = np.asarray(inv).reshape(-1)
        around, same = artlib.neighbours(op, idx)
        pad = np.pad(op, 1)
        edge = op & ((pad[:-2, 1:-1] & ~op) | (pad[2:, 1:-1] & ~op) | (pad[1:-1, :-2] & ~op)
                     | (pad[1:-1, 2:] & ~op))
        ys, xs = np.nonzero(edge & (around > 0) & (same == 0))
        if not len(ys):
            break
        for y, x in zip(ys.tolist(), xs.tolist()):
            nb = idx[max(0, y - 1):y + 2, max(0, x - 1):x + 2]
            nbop = op[max(0, y - 1):y + 2, max(0, x - 1):x + 2]
            others = nb[nbop & (nb != idx[y, x])]
            if len(others):
                vals, counts = np.unique(others, return_counts=True)
                a[y, x, :3] = pal[vals[counts.argmax()]]
    return Image.fromarray(a, "RGBA")


def drop_islands(im, island=2, reach=1):
    """Opaque pieces of at most `island` pixels that lie farther than `reach` pixels from a larger
    piece are removed: the specks a key leaves around a subject."""
    a = np.asarray(im.convert("RGBA")).copy()
    op = a[..., 3] >= 128
    pieces = artlib.components(op)
    if len(pieces) < 2:
        return im
    big = np.zeros(op.shape, bool)
    for p in pieces:
        if p[4] > island:
            big[p[1]:p[3], p[0]:p[2]] |= op[p[1]:p[3], p[0]:p[2]]
    near = big.copy()
    for _ in range(reach):
        n = near.copy()
        n[1:, :] |= near[:-1, :]
        n[:-1, :] |= near[1:, :]
        n[:, 1:] |= near[:, :-1]
        n[:, :-1] |= near[:, 1:]
        n[1:, 1:] |= near[:-1, :-1]
        near = n
    for p in pieces:
        m = op[p[1]:p[3], p[0]:p[2]]
        if p[4] <= island and not near[p[1]:p[3], p[0]:p[2]][m].all():
            a[p[1]:p[3], p[0]:p[2]][m] = 0
    return Image.fromarray(a, "RGBA")


# ---------------------------------------------------------------- resample

def _hard(im):
    """An area resample softens the alpha of a keyed picture too: cut it back to 0/255."""
    a = np.asarray(im.convert("RGBA")).copy()
    a[..., 3] = np.where(a[..., 3] >= 128, 255, 0)
    return Image.fromarray(a, "RGBA")


def fit_size(w, h, t):
    k = t / max(w, h)
    return max(1, round(w * k)), max(1, round(h * k))


def _snap_to(out, colours):
    if colours:
        # an average of flat colours is a new colour: put it back on the ones the content has
        a = np.asarray(out)
        op = a[..., 3] >= 128
        idx = artlib.nearest_indices(a[..., :3], colours)
        pal = np.array([artlib.hex_rgb(c) for c in colours], np.uint8)
        a[op, :3] = pal[idx[op]]
        a[..., 3] = np.where(op, 255, 0)
        out = Image.fromarray(a, "RGBA")
    return out


def resample(im, t, colours=None, gridded=False):
    """The content brought so its longest side is `t` pixels. A gridded picture is already in art
    pixels: it is taken as it is when within a pixel of the target, otherwise area-averaged down or
    nearest-upscaled by a whole factor. An ungridded one is always area-averaged: it has no art
    pixels to keep."""
    w, h = im.size
    long_ = max(w, h)
    if abs(long_ - t) <= 1:
        return im
    if gridded:
        if long_ > t:
            out = _hard(im.resize(fit_size(w, h, t), Image.BOX))
        else:
            n = max(1, round(t / long_))
            if abs(long_ * n - t) > 1:
                return im.resize(fit_size(w, h, t), Image.NEAREST)
            return im.resize((w * n, h * n), Image.NEAREST)
    else:
        # a soft picture has no art pixels to keep: every pixel is the mean of its source area,
        # whatever the factor (nearest sampling of anti-aliased edges is salt and pepper)
        out = _hard(im.resize(fit_size(w, h, t), Image.BOX))
    return _snap_to(out, colours)


# ---------------------------------------------------------------- modes

def load(path):
    return np.asarray(Image.open(path).convert("RGB"))


def artlib_fit(im, width, height):
    k = min(width / im.width, height / im.height)
    return max(1, round(im.width * k)), max(1, round(im.height * k))


def strip_cells(im, width, height, cells, t, gridded=False):
    """A keyed picture holding `cells` items in a row: each is cropped and centred in its slot."""
    groups = []
    for p in artlib.components(artlib.opaque(im)):
        if groups and p[0] - groups[-1][2] <= 2:
            g = groups[-1]
            groups[-1] = (min(g[0], p[0]), min(g[1], p[1]), max(g[2], p[2]), max(g[3], p[3]), g[4] + p[4])
        else:
            groups.append(p)
    if len(groups) > cells:
        gaps = sorted(((groups[i + 1][0] - groups[i][2], i) for i in range(len(groups) - 1)), reverse=True)
        cuts = set(i for _, i in gaps[:cells - 1])
        merged, cur = [], []
        for i, g in enumerate(groups):
            cur.append(g)
            if i in cuts:
                merged.append(cur)
                cur = []
        merged.append(cur)
        groups = [(min(g[0] for g in c), min(g[1] for g in c), max(g[2] for g in c),
                   max(g[3] for g in c), sum(g[4] for g in c)) for c in merged]
    out = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    slot = width // cells
    for i, g in enumerate(groups[:cells]):
        item = resample(im.crop(g[:4]), t, gridded=gridded)
        if item.width > slot or item.height > height:
            item = item.resize(artlib_fit(item, slot, height), Image.NEAREST)
        out.alpha_composite(item, (i * slot + (slot - item.width) // 2, (height - item.height) // 2))
    return out, len(groups)


def downscale(src, mode, width, height, cells=1, key="auto", tol=60.0, grid="auto", fill=None,
               anchor=False):
    """The draft: an RGBA image of width x height and a dict of what was done."""
    a = load(src)
    info = {"source": "%dx%d" % (a.shape[1], a.shape[0])}
    # a generated picture often carries a thin dark line along its edge; left in, the key's flood
    # from the border never starts
    t = max(1, int(round(min(a.shape[:2]) * 0.004)))
    a = a[t:-t, t:-t]
    full = a
    key_rgb = None
    if mode != "opaque":
        if key == "auto":
            key_rgb, share = edge_colour(a)
            key_rgb = key_rgb if share >= KEY_SHARE else None
            info["key share"] = round(share, 2)
        elif key != "none":
            key_rgb = np.array(artlib.hex_rgb(key), np.float64)
        info["key"] = "none" if key_rgb is None else "#%02x%02x%02x" % tuple(int(v) for v in key_rgb)
        if key_rgb is not None:
            # the lattice is looked for on the subject alone: a flat mat around it would count as
            # missing edges
            far = np.sqrt(((a.astype(np.float64) - key_rgb) ** 2).sum(-1)) > tol
            cols = np.nonzero(far.sum(0) >= max(3, a.shape[0] // 100))[0]
            rows = np.nonzero(far.sum(1) >= max(3, a.shape[1] // 100))[0]
            if len(cols) and len(rows):
                px, py = max(2, a.shape[1] // 50), max(2, a.shape[0] // 50)
                x0, x1 = max(0, cols[0] - px), min(a.shape[1], cols[-1] + px + 1)
                y0, y1 = max(0, rows[0] - py), min(a.shape[0], rows[-1] + py + 1)
                a = a[y0:y1, x0:x1]
                info["subject box"] = [int(x0), int(y0), int(x1), int(y1)]
    sx, sy, err, k = None, None, 1.0, None
    if grid == "auto":
        sx, sy, err = detect_grid(a)
    elif grid != "none":
        sx = sy = float(grid)
    info["grid"] = "none (error %.3f)" % err if sx is None else "%.2fx%.2f (error %.3f)" % (sx, sy, err)
    if sx is not None:
        small = to_grid(a, sx, sy)
        if small is not None and min(small.shape[:2]) >= 2:
            a = small
            k = sx
            info["logical"] = "%dx%d" % (a.shape[1], a.shape[0])
        else:
            info["grid"] = "none (too few cells)"
    if mode == "opaque":
        im = Image.fromarray(np.dstack([a, np.full(a.shape[:2], 255, np.uint8)]), "RGBA")
        im = im.resize((width, height), Image.BOX)
        info["key"] = "none"
        return im, info
    if anchor:
        # the lattice was looked for on the subject; the picture itself stays whole
        a = full
    if key_rgb is not None:
        bg = keyed_mask(a, key_rgb, tol)
        im = Image.fromarray(np.dstack([a, np.where(bg, 0, 255).astype(np.uint8)]), "RGBA")
        im = drop_islands(defringe(im))
    else:
        im = Image.fromarray(np.dstack([a, np.full(a.shape[:2], 255, np.uint8)]), "RGBA")
    op = artlib.opaque(im)
    if not op.any():
        sys.exit("nothing left after the key: the key colour is in the subject, or the tolerance is too wide")
    if anchor:
        # the whole canvas, not the subject's box: a part positioned for the game (a barrel that
        # turns about the canvas centre) keeps its place
        im = _hard(im.convert("RGBA").resize((width, height), Image.BOX))
        info["content"] = "anchored"
        return _snap_to(im, None), info
    im = im.convert("RGBA").crop(artlib.bbox(op))
    t = fill if fill is not None else round(0.85 * min(width // max(1, cells), height))
    if cells > 1:
        im, n = strip_cells(im, width, height, cells, t, k is not None)
        info["items"] = n
        return im, info
    im = resample(im, t, gridded=k is not None)
    if im.width > width or im.height > height:
        im = im.resize(artlib_fit(im, width, height), Image.NEAREST)
    out = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    out.alpha_composite(im, ((width - im.width) // 2, (height - im.height) // 2))
    info["content"] = "%dx%d" % im.size
    return out, info


def main():
    ap = argparse.ArgumentParser(description="a large picture to an init draft of an exact size")
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--mode", choices=("sprite", "strip", "opaque"), default="sprite")
    ap.add_argument("--width", type=int, required=True)
    ap.add_argument("--height", type=int, required=True)
    ap.add_argument("--cells", type=int, default=1)
    ap.add_argument("--key", default="auto")
    ap.add_argument("--tol", type=float, default=60.0)
    ap.add_argument("--grid", default="auto")
    ap.add_argument("--fill", default=None)
    ap.add_argument("--anchor", action="store_true",
                    help="keep the subject where it is on the canvas: no crop, no centring")
    args = ap.parse_args()
    fill = None
    if args.fill:
        lo, _, hi = args.fill.partition(",")
        fill = int(lo) if not hi else round((int(lo) + int(hi)) / 2)
    im, info = downscale(args.src, args.mode, args.width, args.height, args.cells, args.key, args.tol,
                         args.grid, fill, anchor=args.anchor)
    artlib.save_png(im, args.out)
    print(args.out, im.size, json.dumps(info))


if __name__ == "__main__":
    main()
