"""The review pictures of a set: every sprite on black at x4, the sprites over each background
inside the round mask at x1, x2 and a quarter, a grayscale copy of each, and a GIF per cycle.

    python tools/art/review.py <manifest> <set folder>
    python tools/art/review.py preview <png> [<draft.png> ...] [--scale N] [--over bg.png]
                                       [--gray] --out <png>

`preview` makes one looking image during the passes: the first picture at 256 px, then each of the
others at `--scale` on a checker and, with `--over`, over the centre of that background.
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import artlib  # noqa: E402

SPRITE_CLASSES = ("sprite", "cycle", "strip", "fx")
GRAY = (128, 128, 128)


def gray(im):
    return im.convert("RGBA").convert("LA").convert("RGBA")


def cells_of(im, spec):
    return artlib.split_row(im, spec["cell"])


def sprite_cells(manifest, setdir):
    """(sheet, index, cell) for every non-empty cell of every sprite sheet of the set."""
    out = []
    for name, spec in manifest["sheets"].items():
        if spec["class"] not in SPRITE_CLASSES or spec.get("draft_only"):
            continue
        path = os.path.join(setdir, spec["file"])
        if not os.path.isfile(path):
            continue
        for i, c in enumerate(cells_of(Image.open(path).convert("RGBA"), spec)):
            if artlib.opaque(c).any():
                out.append((name, i, c))
    return out


def sprites_x4(manifest, setdir, outdir):
    rows = []
    for name, spec in manifest["sheets"].items():
        if spec["class"] not in SPRITE_CLASSES or spec.get("draft_only"):
            continue
        path = os.path.join(setdir, spec["file"])
        if os.path.isfile(path):
            rows.append((f"{name} {spec['cell'][0]}x{spec['cell'][1]} x{spec['frames']}",
                         Image.open(path).convert("RGBA")))
    artlib.contact(rows, os.path.join(outdir, "sprites_x4.png"), scale=4, cols=1, back="black")
    artlib.contact([(n, gray(im)) for n, im in rows], os.path.join(outdir, "sprites_x4_gray.png"),
                   scale=4, cols=1, back="black")


def scene(manifest, setdir, bg_path, gray_bg=False):
    """A background with the set's sprites placed as the manifest's `review` says: a sprite at its
    point (the centre for a square cell, the top-left corner for a wide plate), each cycle in
    manifest order at a point of `cycles` with its frames in a row, a strip at its own list of
    points or, without one, at `strips`, the effects in a row at `fx`."""
    rev = manifest.get("review", {})
    im = Image.open(bg_path).convert("RGBA")
    if gray_bg:
        im = gray(im)

    def put(cell, x, y, corner=False):
        dx, dy = (0, 0) if corner else (cell.width / 2, cell.height / 2)
        im.alpha_composite(cell, (int(round(x - dx)), int(round(y - dy))))

    cycles = [n for n, spec in manifest["sheets"].items() if spec["class"] == "cycle"]
    for name, i, c in sprite_cells(manifest, setdir):
        spec = manifest["sheets"][name]
        cls, cw = spec["class"], spec["cell"][0]
        if cls == "sprite" and name in rev:
            put(c, *rev[name], corner=spec["cell"][0] != spec["cell"][1])
        elif cls == "cycle" and name in cycles and rev.get("cycles"):
            x, y = rev["cycles"][cycles.index(name) % len(rev["cycles"])]
            n = spec["frames"]
            put(c, x + (i - (n - 1) / 2) * (cw + 4), y)
        elif cls == "strip" and isinstance(rev.get(name), list):
            put(c, *rev[name][i])
        elif cls == "strip" and cw == rev.get("strip_cell", 16) and rev.get("strips"):
            put(c, *rev["strips"][i])
        elif cls == "fx" and rev.get("fx"):
            n = sum(1 for j in range(spec["frames"]) if j not in spec.get("empty_cells", []))
            put(c, rev["fx"][0] + (i - (n - 1) / 2) * (cw + 2), rev["fx"][1])
    mask = Image.fromarray((artlib.round_mask(im.width, manifest.get("safe_radius", im.width / 2.0)) * 255)
                           .astype(np.uint8), "L")
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def tiles(images, cols, pad=6):
    w = max(i.width for i in images)
    h = max(i.height for i in images)
    rows = (len(images) + cols - 1) // cols
    sheet = Image.new("RGBA", (cols * (w + pad) + pad, rows * (h + pad) + pad), (40, 40, 48, 255))
    for n, im in enumerate(images):
        sheet.alpha_composite(im, (pad + (n % cols) * (w + pad), pad + (n // cols) * (h + pad)))
    return sheet


def over_backgrounds(manifest, setdir, outdir):
    bgs = [(n, s) for n, s in manifest["sheets"].items() if s["class"] == "background"
           and os.path.isfile(os.path.join(setdir, s["file"]))]
    if not bgs:
        print("no backgrounds in the set: the over-background pictures are skipped")
        return
    scenes = [scene(manifest, setdir, os.path.join(setdir, s["file"])) for _, s in bgs]
    grays = [scene(manifest, setdir, os.path.join(setdir, s["file"]), True) for _, s in bgs]
    cols = 3 if len(scenes) > 2 else len(scenes)
    for tag, scale, ims in (("x1", 1, scenes), ("x2", 2, scenes), ("x1_gray", 1, grays), ("x2_gray", 2, grays)):
        big = [artlib.upscale(im, scale) for im in ims]
        t = tiles(big, cols)
        d = ImageDraw.Draw(t)
        for n, (name, _) in enumerate(bgs):
            x = 6 + (n % cols) * (big[0].width + 6)
            y = 6 + (n // cols) * (big[0].height + 6)
            d.rectangle((x, y, x + 7 * len(name) + 4, y + 12), fill=(0, 0, 0, 200))
            d.text((x + 2, y), name, fill=(255, 255, 255, 255))
        t.save(os.path.join(outdir, f"over_{tag}.png"))
    q = [im.resize((im.width // 4, im.height // 4), Image.LANCZOS) for im in scenes + grays]
    tiles(q, len(scenes)).save(os.path.join(outdir, "quarter.png"))


def cycles(manifest, setdir, outdir):
    for name, spec in manifest["sheets"].items():
        path = os.path.join(setdir, spec["file"])
        if not os.path.isfile(path):
            continue
        im = Image.open(path).convert("RGBA")
        if spec["class"] == "cycle":
            frames = cells_of(im, spec)
        elif spec["class"] == "fx":
            groups = {g["name"]: g["cells"] for g in spec.get("groups", [])}
            if "explosion" not in groups:
                continue
            a, b = groups["explosion"]
            frames = cells_of(im, spec)[a:b + 1]
            name = f"{name}_explosion"
        else:
            continue
        scale = max(2, 320 // max(max(f.width for f in frames), 64))
        big = []
        for f in frames:
            t = artlib.upscale(f, scale)
            c = artlib.checker(t.size, 2 * scale).convert("RGBA")
            c.alpha_composite(t)
            big.append(c)
        big[0].save(os.path.join(outdir, f"{name}.gif"), save_all=True, append_images=big[1:],
                    duration=150, loop=0)


def preview(args):
    """One looking image: the original at 256 px, then each draft at `scale` on a checker and over
    the centre of the background."""
    tiles_im = []
    first = Image.open(args.png[0]).convert("RGB")
    k = 256 / max(first.size)
    tiles_im.append(("original", first.resize((max(1, round(first.width * k)), max(1, round(first.height * k))),
                                              Image.LANCZOS).convert("RGBA")))
    over = None
    if args.over:
        over = Image.open(args.over).convert("RGBA")
    for p in args.png[1:]:
        im = Image.open(p).convert("RGBA")
        t = artlib.upscale(im, args.scale)
        c = artlib.checker(t.size, 2 * args.scale).convert("RGBA")
        c.alpha_composite(t)
        tiles_im.append((os.path.basename(p), c))
        if over is not None and over.size == (args.canvas, args.canvas):
            s = Image.new("RGBA", over.size, (0, 0, 0, 0))
            s.alpha_composite(over)
            x, y = args.at
            s.alpha_composite(im, (x - im.width // 2, y - im.height // 2))
            crop = s.crop((x - im.width // 2, y - im.height // 2, x - im.width // 2 + im.width,
                           y - im.height // 2 + im.height))
            tiles_im.append((os.path.basename(p) + " over", artlib.upscale(crop, args.scale)))
    if args.gray:
        tiles_im = [(n, gray(t)) for n, t in tiles_im]
    size = artlib.contact(tiles_im, args.out, scale=1, cols=min(3, len(tiles_im)), back=(40, 40, 48, 255))
    print(args.out, size)


def main():
    if sys.argv[1] == "preview":
        ap = argparse.ArgumentParser(description="one looking image")
        ap.add_argument("png", nargs="+")
        ap.add_argument("--out", required=True)
        ap.add_argument("--scale", type=int, default=8)
        ap.add_argument("--over")
        ap.add_argument("--at", type=int, nargs=2, default=[116, 116])
        ap.add_argument("--canvas", type=int, default=233)
        ap.add_argument("--gray", action="store_true")
        preview(ap.parse_args(sys.argv[2:]))
        return
    ap = argparse.ArgumentParser(description="the review pictures of a set")
    ap.add_argument("manifest")
    ap.add_argument("setdir")
    ap.add_argument("--out")
    ap.add_argument("--scale", type=int, default=8)
    ap.add_argument("--over")
    ap.add_argument("--at", type=int, nargs=2, default=[116, 116])
    ap.add_argument("--canvas", type=int, default=233)
    ap.add_argument("--gray", action="store_true")
    args = ap.parse_args()
    if not (args.manifest and args.setdir and os.path.isdir(args.setdir)):
        sys.exit("usage: review.py <manifest> <set folder> | review.py preview <png> ... --out <png>")
    manifest = artlib.load(args.manifest)
    setdir = args.setdir
    outdir = os.path.join(setdir, "review")
    os.makedirs(outdir, exist_ok=True)
    sprites_x4(manifest, setdir, outdir)
    over_backgrounds(manifest, setdir, outdir)
    cycles(manifest, setdir, outdir)
    print(outdir, sorted(os.listdir(outdir)))


if __name__ == "__main__":
    main()
