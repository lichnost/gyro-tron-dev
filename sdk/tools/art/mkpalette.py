"""The widest palette the renders of a set need, in the console's 256 entries.

Slot 0 is the console's own black and transparent one. The slots are filled in a fixed order: the
colours the game's code draws with by index (each on the index its constant names), the role
hexes the finishing paints with (a sheet's `roles`, a bake's `fills`), then every colour of the
files the picks name - in RGB565, one slot a value, the most pixels first - and while slots
remain the colours of the other variants. A slot left over keeps the entry it had.

    python tools/art/mkpalette.py <manifest> <set folder> [--picks <picks.json>] [--code <game.c>]
        [--table PAL_RGB] [--prefix I_] [--png <palette.png>] [--inc <rows.inc>] [--json <slots.json>]
        [--write-manifest]

Without an output the run only reports: the slots, and the share of the picked files' pixels that
land on the palette exactly. With `--code` the code colours are read from the game's source: the
rows of `<table>[256][3]` and every `<prefix>... = <n>` constant; the table is also the previous
palette a left-over slot keeps its entry from (else the manifest's own `palette`, when it has 256
entries). `--write-manifest` replaces the manifest's `palette` in place with its layout kept.
`--inc` is the table's rows for the game's source, the constants' rows at their indices.
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

import numpy as np
from PIL import Image

SLOTS = 256


def to565(c):
    return ((c[0] >> 3) << 11) | ((c[1] >> 2) << 5) | (c[2] >> 3)


def from565(k):
    return (((k >> 11) & 31) << 3, ((k >> 5) & 63) << 2, (k & 31) << 3)


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rel(path, root):
    """A path as the picks write it: forward slashes, from the set folder."""
    return os.path.relpath(path, root).replace("\\", "/")


# ---------------------------------------------------------------- the inputs

def code_colours(path, table, prefix):
    """({slot: rgb} of the table, {name: slot} of the constants)."""
    with open(path, encoding="utf-8") as f:
        src = f.read()
    m = re.search(r"\b%s\s*\[[^\]]*\]\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;" % re.escape(table), src, re.S)
    if not m:
        sys.exit(f"{path}: no table {table}[...][3] = {{ ... }};")
    rows = re.findall(r"\{\s*0x([0-9A-Fa-f]{2}),\s*0x([0-9A-Fa-f]{2}),\s*0x([0-9A-Fa-f]{2})\s*\}", m.group(1))
    if len(rows) != SLOTS:
        sys.exit(f"{path}: {table} has {len(rows)} rows, not {SLOTS}")
    pal = {i: tuple(int(x, 16) for x in r) for i, r in enumerate(rows)}
    consts, seen = {}, {}
    for name, n in re.findall(r"\b(%s[A-Z0-9_]+)\s*=\s*(\d+)\b" % re.escape(prefix), src):
        n = int(n)
        if name in seen and seen[name] != n:
            sys.exit(f"{path}: {name} is {seen[name]} and {n}")
        seen[name], consts[name] = n, n
    if not consts:
        sys.exit(f"{path}: no {prefix}... = <n> constant")
    return pal, consts


def painted_roles(manifest, picks):
    """The names of the roles the finishing paints with: a sheet's `roles`, a bake's `fills`."""
    names = set()
    for spec in manifest["sheets"].values():
        names.update(spec.get("roles", []))
    for pick in picks.values():
        for b in (pick.get("bake", []) if isinstance(pick, dict) else []):
            names.update(f[4] for f in b.get("fills", []))
    return sorted(names)


def variant_colours(setdir, manifest, picks):
    """(Counter of RGB565 values over the picked files' opaque pixels, {file: its values})."""
    picked = set()
    for name, pick in picks.items():
        if not isinstance(pick, dict) or manifest["sheets"].get(name, {}).get("class") == "icon":
            continue   # the launcher icon carries its own palette; the canvas never sees it
        picked.update(p for p in re.findall(r'"([^"]+\.png)"', json.dumps(pick)))
    keys = {}
    for f in sorted(glob.glob(os.path.join(setdir, "**", "*.png"), recursive=True)):
        r = rel(f, setdir)
        if r in picked or os.sep + "variants" + os.sep in f:
            a = np.asarray(Image.open(f).convert("RGBA")).reshape(-1, 4)
            a = a[a[:, 3] >= 128]
            keys[r] = collections.Counter(to565(tuple(int(x) for x in c)) for c in a[:, :3])
    missing = sorted(picked - set(keys))
    if missing:
        sys.exit("picks name files that are not in the set folder: " + ", ".join(missing))
    freq = collections.Counter()
    for r in sorted(keys):
        if r in picked:
            freq.update(keys[r])
    return freq, keys, picked


# ---------------------------------------------------------------- the slots

def build(previous, consts, roles, freq, other):
    """({slot: rgb}, {slot: what it holds})."""
    new, why, seen = {}, {}, {0}
    if consts:
        if previous.get(0) != (0, 0, 0):
            sys.exit("slot 0 of the code table is not black")
        for name, slot in sorted(consts.items(), key=lambda kv: kv[1]):
            if slot == 0:
                continue
            k = to565(previous[slot])
            if k in seen:
                sys.exit(f"{name} (slot {slot}) shares its RGB565 value with slot "
                         f"{next(s for s in new if to565(new[s]) == k)}")
            new[slot], why[slot] = previous[slot], name
            seen.add(k)
    new[0], why[0] = (0, 0, 0), "slot 0: the console's transparent black"
    seen.add(0)

    def place(c, label):
        k = to565(c)
        if k in seen or k == 0:
            return False
        slot = next((s for s in range(1, SLOTS) if s not in new), None)
        if slot is None:
            return False
        new[slot], why[slot] = c, label
        seen.add(k)
        return True

    for name in roles:
        place(hex_rgb(roles[name]), f"role {name}")
    for k, _ in freq.most_common():
        place(from565(k), "variant")
    for k, _ in other.most_common():
        place(from565(k), "variant (not picked)")
    kept = []
    for slot in range(1, SLOTS):
        if slot not in new:
            if previous.get(slot) is None or to565(previous[slot]) in seen:
                continue
            new[slot], why[slot] = previous[slot], "kept"
            seen.add(to565(previous[slot]))
            kept.append(slot)
    for slot in range(SLOTS):
        new.setdefault(slot, (0, 0, 0))
    return new, why, kept


# ---------------------------------------------------------------- the outputs

def write_manifest(path, palette):
    """The manifest with its `palette` replaced, in the layout the file was written in."""
    with open(path, "rb") as f:
        raw = f.read().decode("utf-8")
    crlf = "\r\n" in raw
    body = raw.replace("\r\n", "\n")
    final = "\n" if body.endswith("\n") else ""
    lines = body.split("\n")
    indent = len(lines[1]) - len(lines[1].lstrip(" ")) if len(lines) > 1 else 0
    old = json.loads(body)
    if json.dumps(old, indent=indent) + final != body:
        sys.exit(f"{path}: not laid out as json.dump(indent={indent}); its palette is replaced by hand")
    new = dict(old)
    new["palette"] = palette
    with open(path, "wb") as f:
        f.write((json.dumps(new, indent=indent) + final).replace("\n", "\r\n" if crlf else "\n")
                .encode("utf-8"))


def main():
    ap = argparse.ArgumentParser(description="the widest palette a set's renders need")
    ap.add_argument("manifest")
    ap.add_argument("setdir")
    ap.add_argument("--picks", help="default: <set folder>/picks.json")
    ap.add_argument("--code", help="the game's source: its palette table and its colour constants")
    ap.add_argument("--table", default="PAL_RGB", help="the table's name in the source (PAL_RGB)")
    ap.add_argument("--prefix", default="I_", help="the constants' prefix (I_)")
    ap.add_argument("--png", help="the palette picture: 256x1 RGBA, slot 0 transparent")
    ap.add_argument("--inc", help="the table's rows, for the game's source")
    ap.add_argument("--json", help="every slot: its rgb and what it holds")
    ap.add_argument("--write-manifest", action="store_true", help="replace the manifest's palette")
    args = ap.parse_args()

    with open(args.manifest, encoding="utf-8") as f:
        manifest = json.load(f)
    with open(args.picks or os.path.join(args.setdir, "picks.json"), encoding="utf-8") as f:
        picks = json.load(f)
    wrong = [n for n, p in picks.items() if not isinstance(p, dict)]
    if wrong:
        sys.exit(f"picks: a pick is an object: {', '.join(wrong)}")

    consts = {}
    if args.code:
        previous, consts = code_colours(args.code, args.table, args.prefix)
    elif len(manifest.get("palette", [])) == SLOTS:
        previous = {i: hex_rgb(h) for i, h in enumerate(manifest["palette"])}
    else:
        sys.exit("no --code and the manifest's palette is not 256 entries: nothing says what a "
                 "left-over slot keeps")
    roles = manifest.get("roles", {})
    freq, keys, picked = variant_colours(args.setdir, manifest, picks)
    painted = painted_roles(manifest, picks)
    unknown = [r for r in painted if r not in roles]
    if unknown:
        sys.exit("roles the finishing paints with are not in the manifest: " + ", ".join(unknown))
    other = collections.Counter()
    for r in sorted(keys):
        if r not in picked:
            other.update(keys[r])

    new, why, kept = build(previous, consts, {r: roles[r] for r in painted}, freq, other)
    on = {to565(c) for c in new.values()}
    px = sum(freq.values())
    hit = sum(n for k, n in freq.items() if k in on or k == 0)
    picked_keys = set().union(*(set(keys[r]) for r in keys if r in picked))

    def count(pred):
        return sum(1 for s in why if pred(why[s]))

    print(f"{len(new)} slots: {count(lambda w: not w.startswith(('role', 'variant', 'kept', 'slot')))}"
          f" code colours, {count(lambda w: w.startswith('role'))} roles, "
          f"{count(lambda w: w == 'variant')} of the picked files' colours, "
          f"{count(lambda w: w.startswith('variant ('))} of the other variants', {len(kept)} kept")
    print(f"picked files: {len(picked)}, their colours in RGB565: {len(picked_keys)}, "
          f"on the palette: {sum(1 for k in picked_keys if k in on)}")
    print(f"pixels of the picked files exactly on the palette: {100 * hit / px if px else 0:.2f}%"
          f" of {px}")
    print(f"slots that changed: {sum(1 for s in new if previous.get(s) != new[s])}; "
          f"free: {sum(1 for s in range(1, SLOTS) if why.get(s, '').startswith('slot'))}")

    manifest = dict(manifest)
    manifest["palette"] = ["#%02x%02x%02x" % new[s] for s in range(SLOTS)]
    if len(set(manifest["palette"])) != SLOTS:
        sys.exit("two slots hold one colour: the palette is not written")
    if args.png:
        img = np.zeros((1, SLOTS, 4), dtype=np.uint8)
        for s in range(SLOTS):
            img[0, s, :3] = new[s]
        img[0, 1:, 3] = 255
        Image.fromarray(img).save(args.png)
        print(f"-> {args.png}")
    if args.inc:
        with open(args.inc, "w", encoding="utf-8", newline="\n") as f:
            for s in range(SLOTS):
                c = new[s]
                f.write("    {0x%02X, 0x%02X, 0x%02X},%s\n" % (
                    c[0], c[1], c[2], "  /* slot 0: transparent */" if s == 0 else ""))
        print(f"-> {args.inc}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({str(s): {"rgb": list(new[s]), "what": why.get(s, "")} for s in range(SLOTS)},
                      f, indent=1)
        print(f"-> {args.json}")
    if args.write_manifest:
        write_manifest(args.manifest, manifest["palette"])
        print(f"-> {args.manifest}")


if __name__ == "__main__":
    main()
