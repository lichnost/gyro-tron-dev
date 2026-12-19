"""The picks of a set to its sheets: each pixel snapped to its sheet's roles in CIE Lab with hard
alpha, the content cropped and centred in its cell, one row of equal cells; a background is
resampled, settled, snapped, its flat zones evened and its rim darkened with an ordered dither; an
icon is cut from its badge and written as an indexed PNG. The finished sheets are looked at by
eye - the scripts make them, they do not judge them.

    python tools/art/finish.py <manifest> <set folder> --picks <picks.json> [--only sheet ...]

`picks.json` maps a sheet to its source under the set folder: `file` for a still or a strip, `files`
for one file a cell, `frames` for a cycle, and for an effects sheet `explosion` (the frames), `flash`
(the frames) and `shell`. A source may be an object with `path`, an optional `crop` (x0, y0, x1, y1)
and `fill` (the longest side the cell's content is brought down to). A background takes `heal`, a
list of discs (x, y, radius) covered with the ground around them, and `bake`, the finished sheets it
carries: `sheet`, `at` (x, y on the canvas) and `fills`, rectangles of that sheet (x, y, w, h and a
role name) painted flat first - the holes of a plate the game draws into.
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artlib  # noqa: E402


class Finisher:
    def __init__(self, manifest, setdir, picks):
        self.manifest, self.setdir, self.picks = manifest, setdir, picks

    def colours(self, spec):
        return artlib.role_hexes(self.manifest, spec)

    def source(self, src):
        """(image, crop, fill) of a pick: a path, or {path, crop, fill}."""
        if isinstance(src, str):
            return Image.open(os.path.join(self.setdir, src)).convert("RGBA"), None, None
        im = Image.open(os.path.join(self.setdir, src["path"])).convert("RGBA")
        return im, src.get("crop"), src.get("fill")

    def snapped(self, im, spec):
        """Onto the sheet's roles, hard alpha, and no pixel whose colour none of its neighbours has."""
        colours = self.colours(spec)
        _, idx, op = artlib.snap(im, colours)
        idx, op = artlib.clean_orphans(idx, op, colours, min_share=2)
        return artlib.index_image(idx, op, colours)

    def cell_of(self, im, spec, fill=None):
        """The content of `im` in the sheet's cell: cropped, shrunk to the cell or to `fill`, snapped,
        centred. The shrink comes first: an average of snapped colours is a colour that is not on
        the sheet's roles."""
        op = artlib.opaque(im)
        w, h = spec["cell"]
        if not op.any():
            return Image.new("RGBA", (w, h), (0, 0, 0, 0))
        c = im.convert("RGBA").crop(artlib.bbox(op))
        t = min(fill, w, h) if fill else None
        k = min(1.0, w / c.width, h / c.height)   # a non-square cell limits each side on its own
        if t:
            k = min(k, t / max(c.size))
        short = spec.get("fill_short")
        if short and min(c.size) < short[0] and max(c.size) >= 0.9 * max(w, h):
            # a sheet drawn flatter than its band and already as long as its cell: stretched on the
            # short side only, which a bar or a plate takes without losing its shape
            return artlib.place(self.snapped(c.resize((w, short[0]), Image.BOX), spec), w, h)
        if k != 1.0:
            c = c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.BOX)
        return artlib.place(self.snapped(c, spec), w, h)

    def cells(self, srcs, spec):
        out = []
        for src in srcs:
            im, crop, fill = self.source(src)
            if crop:
                im = im.crop(tuple(crop))
            out.append(self.cell_of(im, spec, fill))
        return out

    def hand_edits(self, im, name):
        """The lint pass's fixes of a sheet, kept as `hand/<sheet>.png`: a picture the size of the
        sheet; a pixel of alpha 255 replaces the finished one with its colour, a pixel of alpha 1
        erases the finished one. Without the file a rerun would undo the fixes."""
        path = os.path.join(self.setdir, "hand", self.manifest["sheets"][name]["file"])
        if not os.path.isfile(path):
            return im
        over = np.asarray(Image.open(path).convert("RGBA")).copy()
        if over.shape[:2] != (im.height, im.width):
            sys.exit(f"hand/{name}.png is {over.shape[1]}x{over.shape[0]}, the sheet is {im.width}x{im.height}")
        touched = over[..., 3] > 0
        over[..., 3] = np.where(over[..., 3] == 1, 0, 255)   # alpha 1 erases; anything else sets
        return Image.composite(Image.fromarray(over), im, Image.fromarray((touched * 255).astype(np.uint8)))

    # ------------------------------------------------------------ classes

    def background(self, pick, spec):
        im, _, _ = self.source(pick["file"])
        size = spec["cell"][0]
        if list(im.size) == spec["canvas"]:
            im = im.crop(tuple(spec["crop"]))
        if im.size != (size, size):
            # an area average: a soft picture has no pixels to keep, and a sharper filter leaves
            # ringing that the role snap turns into salt and pepper
            im = im.resize((size, size), Image.BOX)
        for disc in pick.get("heal", []):
            im = heal_disc(im, *disc)
        s = size / float(self.manifest.get("canvas", size))
        if pick.get("rendered"):
            # a render-pass picture is already on the pixel grid: it takes the role snap without the
            # blur, and no vignette dither - over a drawn rim the dither reads as noise
            colours = self.colours(spec)
            _, idx, op = artlib.snap(im.convert("RGBA"), colours)
            idx, op = artlib.clean_orphans(idx, op, colours)
        else:
            im = im.filter(ImageFilter.GaussianBlur(spec.get("settle", 0.9))).convert("RGBA")
            colours = self.colours(spec)
            _, idx, op = artlib.snap(im, colours)
            idx, op = artlib.clean_orphans(idx, op, colours)
            centre = self.manifest.get("centre", [size / 2.0] * 2)
            if spec.get("vignette"):
                idx = artlib.vignette(idx, colours.index(spec["vignette"].lower()),
                                      spec.get("vignette_r0", 95) * s, centre[0] * s,
                                      spec.get("vignette_strength", 0.12), centre=(centre[0] * s, centre[1] * s))
        if spec.get("flat_zones"):
            # each zone takes its own most common colour, so the strip sits in the local tone
            zones = [(int(round(x * s)), int(round(y * s)), int(round(w * s)), int(round(h * s)))
                     for x, y, w, h in spec["flat_zones"]]
            for x, y, w, h in zones:
                fill = artlib.modal_colour(idx, (x, y, w, h))
                # a drawn rim needs a wide blend into the zone; a rendered one is flat enough for a narrow one
                idx = artlib.flatten_zones(idx, [(x, y, w, h)], fill,
                                           feather=int(2 * s) if pick.get("rendered") else int(4 * s))
        im = artlib.index_image(idx, np.ones(idx.shape, bool), colours).convert("RGB")
        for b in pick.get("bake", []):
            im = paste(im, self.baked(b), *b["at"])
        return im

    def baked(self, b):
        """A finished sheet of the set as it goes onto a background: its `fills` painted first, as
        the role's flat colour."""
        sp = self.manifest["sheets"][b["sheet"]]
        im = Image.open(os.path.join(self.setdir, sp["file"])).convert("RGBA")
        roles = self.manifest["roles"]
        for x, y, w, h, role in b.get("fills", []):
            im.paste(artlib.hex_rgb(roles[role]) + (255,), (x, y, x + w, y + h))
        return im

    def icon(self, pick, spec):
        """A badge on its key colour, or a picture on the sheet's canvas: one pixel of a `grid` x
        `grid` lattice, scaled to the file, transparent outside the inscribed circle."""
        im, _, _ = self.source(pick["file"])
        colours = self.colours(spec)
        grid = spec.get("grid", 70)
        if list(im.size) in (spec["canvas"], spec["cell"]):
            if list(im.size) == spec["canvas"]:
                im = im.crop(tuple(spec["crop"]))
            small = im.convert("RGB").resize((grid, grid), Image.LANCZOS)
        else:
            a = np.asarray(im.convert("RGB")).astype(np.float64)
            key = np.array(artlib.hex_rgb(spec.get("key", "#ff00ff")), np.float64)
            ys, xs = np.nonzero(np.sqrt(((a - key) ** 2).sum(-1)) > 60)
            cy, cx = (ys.min() + ys.max()) / 2.0, (xs.min() + xs.max()) / 2.0
            side = max(xs.max() - xs.min(), ys.max() - ys.min()) * 1.02
            small = im.convert("RGB").crop((cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2))
            small = small.resize((grid, grid), Image.LANCZOS)
            s = np.asarray(small).astype(int)
            # the mat left on the rim becomes the outline, so none of the key survives the snap
            s[np.abs(s - key.astype(int)).sum(-1) < 110] = artlib.hex_rgb(self.manifest["roles"]["ink"])
            small = Image.fromarray(s.astype(np.uint8))
        _, idx, op = artlib.snap(small, colours)
        idx, op = artlib.clean_orphans(idx, op & artlib.round_mask(grid), colours)
        img = artlib.index_image(idx, op, colours)
        return img.resize((grid * spec.get("scale", 3), grid * spec.get("scale", 3)), Image.NEAREST)

    def anchored(self, pick, spec):
        """A sheet with a `pivot` (a part the game turns about a canvas point): the whole canvas is
        brought to the sheet's canvas as it is, never cropped to its content or centred."""
        im, _, _ = self.source(pick["file"])
        cw, ch = spec["canvas"]
        if list(im.size) != [cw, ch]:
            im = im.resize((cw, ch), Image.BOX)
        im = im.filter(ImageFilter.GaussianBlur(spec.get("settle", 0.5))).convert("RGBA")
        return self.snapped(im, spec)

    def strip(self, pick, spec):
        n = spec["frames"]
        if pick.get("files"):
            return artlib.row(self.cells(pick["files"], spec))
        im, _, _ = self.source(pick["file"])
        slot = im.width // n
        srcs = []
        for i in range(n):
            srcs.append({"path": pick["file"] if isinstance(pick["file"], str) else pick["file"]["path"],
                         "crop": (i * slot, 0, (i + 1) * slot, im.height)})
        return artlib.row(self.cells(srcs, spec))

    def fx(self, pick, spec):
        n, cw = spec["frames"], spec["cell"][0]
        cells = [Image.new("RGBA", (cw, cw), (0, 0, 0, 0)) for _ in range(n)]
        for grp in spec.get("groups", []):
            srcs = pick.get(grp.get("name", ""), [])
            srcs = [srcs] if isinstance(srcs, (str, dict)) else srcs
            for j, cell in enumerate(self.cells(srcs, spec)):
                i = grp["cells"][0] + j
                if i <= grp["cells"][1]:
                    cells[i] = cell
        return artlib.row(cells)

    # ------------------------------------------------------------ the run

    def run(self, only=()):
        """Every pick to its sheet, then the hand edits (`hand/<sheet>.png`: only its opaque pixels
        go over the finished sheet). A sheet of the manifest without a pick is named, a pick that
        is not an object is an error: both used to leave a sheet silently unmade."""
        wrong = [n for n, p in self.picks.items() if not isinstance(p, dict)]
        if wrong:
            sys.exit(f"picks: a pick is an object ({{\"file\": ...}}, {{\"frames\": [...]}}): {', '.join(wrong)}")
        missing = [n for n, sp in self.manifest["sheets"].items()
                   if not sp.get("draft_only") and n not in self.picks and (not only or n in only)]
        if missing:
            print(f"no pick for: {', '.join(missing)}")
        done = []
        for name, pick in self.picks.items():
            if only and name not in only:
                continue
            spec = self.manifest["sheets"][name]
            cls = spec["class"]
            if cls == "background":
                im = self.background(pick, spec)
            elif cls == "icon":
                im = self.icon(pick, spec)
            elif cls == "sprite" and spec.get("pivot"):
                im = self.anchored(pick, spec)
            elif cls == "sprite":
                im = artlib.row(self.cells([pick["file"]], spec))
            elif cls == "cycle":
                im = artlib.row(self.cells(pick["frames"], spec))
            elif cls == "strip":
                im = self.strip(pick, spec)
            else:
                im = self.fx(pick, spec)
            path = os.path.join(self.setdir, spec["file"])
            if cls == "icon":
                save_icon(im, path)
            else:
                im = self.hand_edits(im, name)
                im.save(path, optimize=True)
            done.append(name)
            print(f"{name}: {im.width}x{im.height} {os.path.getsize(path)} bytes -> {path}")
        return 0


def paste(im, over, x, y):
    """An RGBA picture over an RGB one at a canvas point; what falls outside is cut."""
    base = im.convert("RGBA")
    base.alpha_composite(over, (x, y))
    return base.convert("RGB")


def heal_disc(im, cx, cy, r):
    """Cover what sits inside a disc of the field with the ground around it: every pixel inside takes
    the texture radially outward from the rim."""
    a = np.asarray(im.convert("RGB")).astype(np.float64)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    dx, dy = xx + 0.5 - cx, yy + 0.5 - cy
    rr = np.hypot(dx, dy)
    inside = rr <= r
    k = np.where(rr < 1, 0, (r + 6 + (r - rr) * 0.5) / np.maximum(rr, 1))
    sx = np.clip(np.round(cx + dx * k).astype(int), 0, w - 1)
    sy = np.clip(np.round(cy + dy * k).astype(int), 0, h - 1)
    out = a.copy()
    out[inside] = a[sy, sx][inside]
    return Image.fromarray(out.astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))


def save_icon(im, path):
    """Indexed PNG with one transparent entry: the smallest encoding the packer reads back the same."""
    a = np.asarray(im.convert("RGBA"))
    op = a[..., 3] > 0
    uniq, inv = np.unique(a[..., :3][op].reshape(-1, 3), axis=0, return_inverse=True)
    pal = np.vstack([[0, 0, 0], uniq]).astype(np.uint8)
    data = np.zeros(op.shape, np.uint8)
    data[op] = np.asarray(inv).reshape(-1) + 1
    pim = Image.fromarray(data, "P")
    pim.putpalette(pal.reshape(-1).tolist())
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    pim.save(path, transparency=0, optimize=True)


def main():
    ap = argparse.ArgumentParser(description="the picks of a set to its sheets")
    ap.add_argument("manifest")
    ap.add_argument("setdir")
    ap.add_argument("--picks", required=True)
    ap.add_argument("--only", nargs="*", default=())
    args = ap.parse_args()
    with open(args.picks, encoding="utf-8") as f:
        picks = json.load(f)
    unknown = [n for n, p in picks.items() if isinstance(p, dict) and n not in artlib.load(args.manifest)["sheets"]]
    if unknown:
        sys.exit(f"picks: no such sheet in the manifest: {', '.join(unknown)}")
    sys.exit(Finisher(artlib.load(args.manifest), args.setdir, picks).run(args.only))


if __name__ == "__main__":
    main()
