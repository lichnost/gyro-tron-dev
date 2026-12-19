"""The two logs of an art set. `add` and `show` keep the log of the local prompt pass (one record a
generated picture: the prompt, the seed, the eye scores, the verdict); `gen` appends a call of the
paid render pass to the set's `generations.json` and keeps its totals.

    python tools/art/passlog.py <kokon-log.json> add --sheet S --iteration N --prompt-file F --seed N
        --image P [--aspect A] [--quality fast] [--eye name=score ...]
        [--defects "..."] [--remedy "..."] [--verdict pass|fail] [--pick] [--probe]
    python tools/art/passlog.py <kokon-log.json> show
    python tools/art/passlog.py <generations.json> gen --sheet S --file P [--file P ...] --tool T
        [--canvas WxH] [--seed N] [--job ID] [--cost N] [--init P] [--strength N] [--description "..."]
        [--no-background] [--pick] [--note "..."]

The prompt pass log: {"set", "seed_base", "quality", "probe": [records], "sheets": {sheet:
[records]}}; a record has sheet, iteration, seed, aspect, quality, prompt, image, eye, defects,
remedy, verdict, pick, route, edits (tool, prompt, seed, base, mask, image, result). The verdict is
the human's: they look at the picture, score the five eye criteria (identity, orientation,
composition, palette, detail) 0-5 and name the defects. The render log:
{"set", "seed_base", "palette", "calls":
[entries], "generations_charged", "picked_variants"}; an entry has sheet, file or files, picked,
tool, canvas, no_background, init, init_image_strength, description, seed, job_id, cost, note.
"""
import argparse
import json
import os
import sys

EYE = ("identity", "orientation", "composition", "palette", "detail")


def load(path):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None


def save(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")


def eye_scores(pairs):
    eye = {name: None for name in EYE}
    for pair in pairs or ():
        name, _, value = pair.partition("=")
        if name not in eye:
            sys.exit(f"eye criteria are {', '.join(EYE)}; got {name}")
        eye[name] = int(value)
    return eye


def total(eye):
    return sum(v for v in eye.values() if v is not None)


def add(args):
    log = load(args.log) or {"set": os.path.basename(os.path.dirname(os.path.abspath(args.log))),
                             "seed_base": args.seed_base, "quality": "fast", "probe": [], "sheets": {}}
    with open(args.prompt_file, encoding="utf-8") as f:
        prompt = f.read().strip()
    record = {"sheet": args.sheet, "iteration": args.iteration, "seed": args.seed,
              "aspect": args.aspect, "quality": args.quality, "prompt": prompt, "image": args.image,
              "eye": eye_scores(args.eye), "defects": args.defects or [],
              "remedy": args.remedy or "", "verdict": args.verdict, "pick": bool(args.pick)}
    record["route"] = args.route
    record["edits"] = []
    record["judge"] = args.judge
    if (args.verdict == "pass" and not args.probe and (record["defects"] or
          any(v is None or v < 4 for v in record["eye"].values()))):
        sys.exit("a pass is a vision verdict: no defects named and every eye score at least 4")
    if args.probe:
        log["probe"].append(record)
    else:
        records = log["sheets"].setdefault(args.sheet, [])
        if args.pick:
            for r in records:
                r["pick"] = False
        records[:] = [r for r in records if r["iteration"] != args.iteration]
        records.append(record)
        records.sort(key=lambda r: r["iteration"])
    save(args.log, log)
    print(f"{args.sheet} iteration {args.iteration}: {args.verdict}, eye {total(record['eye'])}/25"
          + (", the pick" if args.pick else ""))


def edit(args):
    """Append a corrective edit (inpaint, or a re-edit of the sketch) to an iteration's record."""
    log = load(args.log)
    records = [r for r in log["sheets"].get(args.sheet, []) if r["iteration"] == args.iteration]
    if not records:
        sys.exit(f"{args.sheet} iteration {args.iteration}: no such record")
    r = records[0]
    with open(args.prompt_file, encoding="utf-8") as f:
        prompt = f.read().strip()
    r.setdefault("edits", []).append({"tool": args.tool, "prompt": prompt, "seed": args.seed, "base": args.base,
                       "mask": args.mask, "image": args.image, "result": args.result})
    if args.result == "fixed":
        r["image"] = args.image
        r["eye"].update({k: v for k, v in eye_scores(args.eye).items() if v is not None})
        r["defects"] = []
    save(args.log, log)
    print(f"{args.sheet} iteration {args.iteration}: {args.tool} {args.result}; eye "
          f"{total(r['eye'])}/25")


def show(args):
    log = load(args.log)
    if not log:
        sys.exit(f"{args.log}: no log")
    head = f"{'sheet':<12} {'it':>2} {'seed':>5} {'eye':>5}  verdict"
    print(head)
    for r in log.get("probe", []):
        print(f"{r['sheet'] + ' (probe)':<12} {r['iteration']:>2} {r['seed']:>5} "
              f"{total(r['eye']):>5}  {r['verdict']}")
    for sheet, records in log["sheets"].items():
        for r in records:
            print(f"{sheet:<12} {r['iteration']:>2} {r['seed']:>5} "
                  f"{total(r['eye']):>5}  "
                  f"{r['verdict']}{' *' if r['pick'] else ''}  {'; '.join(r['defects'])[:70]}")
    sheets = log["sheets"]
    passed = [s for s, rs in sheets.items() if any(r.get("pick") for r in rs)]
    print(f"{len(sheets)} sheets, {sum(len(rs) for rs in sheets.values())} iterations, "
          f"{len(passed)} pass; k = " + ", ".join(
              f"{s}:{next(r['iteration'] for r in sheets[s] if r.get('pick'))}" for s in passed))


def gen(args):
    log = load(args.log)
    if not log:
        name = os.path.basename(os.path.dirname(os.path.abspath(args.log)))
        log = {"set": name, "date": args.date, "seed_base": args.seed_base, "calls": [],
               "generations_charged": 0, "picked_variants": {}}
    entry = {"sheet": args.sheet}
    if len(args.file) == 1:
        entry["file"] = args.file[0]
    else:
        entry["files"] = args.file
    if args.pick:
        entry["picked"] = True
    entry["tool"] = args.tool
    for key, value in (("canvas", args.canvas), ("no_background", True if args.no_background else None),
                       ("init", args.init), ("init_image_strength", args.strength),
                       ("description", args.description), ("seed", args.seed), ("job_id", args.job),
                       ("note", args.note)):
        if value is not None:
            entry[key] = value
    entry["cost"] = args.cost
    if not args.job and not args.usage:
        sys.exit("a synchronous call carries its usage receipt: --usage \"usage: 1 generations\"")
    if args.usage:
        entry["usage"] = args.usage
    log["calls"].append(entry)
    log["generations_charged"] = round(sum(c.get("cost", 0) for c in log["calls"]), 2)
    if args.pick:
        log["picked_variants"][args.sheet] = ", ".join(args.file)
    save(args.log, log)
    print(f"{args.sheet}: {args.tool}, {args.cost} generation(s); the set is at "
          f"{log['generations_charged']}")


def main():
    ap = argparse.ArgumentParser(description="the two logs of an art set")
    ap.add_argument("log")
    sub = ap.add_subparsers(dest="command", required=True)
    a = sub.add_parser("add")
    a.add_argument("--sheet", required=True)
    a.add_argument("--iteration", type=int, required=True)
    a.add_argument("--prompt-file", required=True)
    a.add_argument("--seed", type=int, required=True)
    a.add_argument("--image", required=True)
    a.add_argument("--aspect", default="1:1")
    a.add_argument("--quality", default="fast")
    a.add_argument("--eye", action="append", default=[])
    a.add_argument("--defects", action="append", default=[])
    a.add_argument("--remedy", default="")
    a.add_argument("--verdict", choices=("pass", "fail"), default="fail")
    a.add_argument("--pick", action="store_true")
    a.add_argument("--probe", action="store_true")
    a.add_argument("--route", choices=("generate", "layout"), default="generate",
                   help="layout: the picture is an edit of the zone sketch, not a text-to-image call")
    a.add_argument("--judge", default="vision", help="who judged the image; the verdict is theirs")
    a.add_argument("--seed-base", type=int, default=6000)
    a.set_defaults(func=add)
    s = sub.add_parser("show")
    s.set_defaults(func=show)
    e = sub.add_parser("edit", help="a corrective edit of a logged iteration")
    e.add_argument("--sheet", required=True)
    e.add_argument("--iteration", type=int, required=True)
    e.add_argument("--tool", choices=("inpaint", "layout"), required=True)
    e.add_argument("--prompt-file", required=True)
    e.add_argument("--seed", type=int, required=True)
    e.add_argument("--image", required=True)
    e.add_argument("--base")
    e.add_argument("--mask")
    e.add_argument("--result", choices=("fixed", "failed"), required=True)
    e.add_argument("--eye", action="append", default=[])
    e.set_defaults(func=edit)
    g = sub.add_parser("gen")
    g.add_argument("--sheet", required=True)
    g.add_argument("--file", action="append", required=True)
    g.add_argument("--tool", required=True)
    g.add_argument("--canvas")
    g.add_argument("--seed", type=int)
    g.add_argument("--job")
    g.add_argument("--cost", type=float, default=1)
    g.add_argument("--init")
    g.add_argument("--strength", type=int)
    g.add_argument("--description")
    g.add_argument("--no-background", action="store_true")
    g.add_argument("--pick", action="store_true")
    g.add_argument("--note")
    g.add_argument("--usage")
    g.add_argument("--seed-base", type=int, default=8000)
    g.add_argument("--date", default="")
    g.set_defaults(func=gen)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
