"""Any picture to a compliant game icon: 210x210, drawn in a circle, at most 4096 bytes -
the limits the packer enforces (tools/mktat.py) and the home screen decodes. The one tool
between a game's source art (a launcher tile, a render, any PNG) and the icon.png a
package needs, so a game never hand-scales and hand-quantises its icon again.

    python tools/art/icon.py <in.png> [out.png] [--square] [--resample box|nearest|lanczos]
                              [--colors N] [--inset P]

The source is centre-cropped square, resampled to 210x210 (area-average by default, so
pixel art keeps its edges without uneven rows), and masked to the launcher's circle -
`--square` keeps the full square for a game that draws its own round frame. The palette
is reduced only as far as the 4096-byte link budget demands (the ladder stops at the
first size that fits, never below `--colors`), and the report names the bytes each
candidate cost.
"""
import argparse
import json
import os
import sys

from PIL import Image

ICON_PX = 210            # what the launcher draws and mktat.py expects
ICON_MAX_BYTES = 4096    # the link frame the watch sends an icon in
COLOR_LADDER = (64, 32, 24, 16, 12, 8)


def build(src, resample, square, inset):
    """The 210x210 RGBA picture: square crop, resample, circle mask."""
    w, h = src.size
    side = min(w, h)
    src = src.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
    method = {"box": Image.BOX, "nearest": Image.NEAREST, "lanczos": Image.LANCZOS}[resample]
    img = src.convert("RGBA").resize((ICON_PX, ICON_PX), method)
    if not square:
        # The launcher shows icons in a circle; alpha outside it costs bytes it cannot show.
        inset = max(0, min(inset, ICON_PX // 4))
        r = ICON_PX // 2 - inset
        mask = Image.new("L", (ICON_PX * 4, ICON_PX * 4), 0)
        from PIL import ImageDraw
        ImageDraw.Draw(mask).ellipse((inset * 4, inset * 4, (ICON_PX - inset) * 4, (ICON_PX - inset) * 4), fill=255)
        img.putalpha(mask.resize((ICON_PX, ICON_PX), Image.LANCZOS))
    return img


def pack(img, colors_floor):
    """Quantise on the ladder until the file fits the link budget; the report carries every
    rung's cost so a human sees how close the art is to the limit."""
    tried = []
    import io
    for colors in COLOR_LADDER:
        if colors < colors_floor:
            break
        q = img.quantize(colors=colors, method=Image.FASTOCTREE)
        buf = io.BytesIO()
        q.save(buf, format="PNG", optimize=True)
        data = buf.getvalue()
        tried.append({"colors": colors, "bytes": len(data), "fits": len(data) <= ICON_MAX_BYTES})
        if len(data) <= ICON_MAX_BYTES:
            return data, tried
    return None, tried


def main():
    ap = argparse.ArgumentParser(description="make a compliant 210x210 icon.png from any PNG")
    ap.add_argument("source", help="the source picture (any size, any mode)")
    ap.add_argument("out", nargs="?", default="icon.png", help="where the icon lands (default icon.png)")
    ap.add_argument("--square", action="store_true", help="keep the full square; no circle mask")
    ap.add_argument("--resample", default="box", choices=("box", "nearest", "lanczos"),
                    help="downscale filter (default box - area-average keeps pixel-art edges)")
    ap.add_argument("--colors", type=int, default=8, metavar="N",
                    help="the palette floor the ladder stops at (default 8)")
    ap.add_argument("--inset", type=int, default=0, metavar="P",
                    help="shrink the circle mask by P px, for art that bleeds to the rim")
    a = ap.parse_args()

    src = Image.open(a.source)
    img = build(src, a.resample, a.square, a.inset)
    data, tried = pack(img, a.colors)
    report = {
        "source": os.path.abspath(a.source).replace("\\", "/"),
        "out": os.path.abspath(a.out).replace("\\", "/"),
        "size": list(img.size),
        "mask": "square" if a.square else "circle",
        "tried": tried,
        "ok": data is not None,
    }
    if data is None:
        report["error"] = (f"every rung of the palette ladder came out over {ICON_MAX_BYTES} bytes; "
                           "simpler source art, or a lower --colors floor, is needed")
    else:
        with open(a.out, "wb") as f:
            f.write(data)
        report["bytes"] = len(data)
        report["colors"] = tried[-1]["colors"]
    print(json.dumps(report, indent=2))
    return 0 if data is not None else 1


if __name__ == "__main__":
    sys.exit(main())
