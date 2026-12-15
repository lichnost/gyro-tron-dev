"""Self-test for the Gyro-Tron dev toolkit - run it after touching cli.py, toolkit.py
or tatref.py:

    python selftest.py     (plugins/gyro-tron-dev/ in the firmware repo, or the standalone clone)

Layers:

1. Offline - golden-image comparison (the assertion layer for screenshot suites), the
   frozen export list mktat checks the ELF against (pure parsing; the live nm run is
   exercised by every build), and the doc-vs-header drift: GAME_API.md is a design
   spec that runs ahead of the header, and duckhunt once wrote sheet_free calls
   against it that the watch refused. No GPU, no toolchain.
2. The CLI - cli.py end to end, the way an agent calls it: `new` (a scratch game with
   the placeholder icon within its 4096-byte budget), `list`, `constraints`, and `art`
   (the art route's tools: the list, the looking picture `review preview` makes, and the
   pass log, which refuses a pass the human did not give in full).

Artifacts land in build/selftest/ under the root and a scratch game games/selftest_tmp is
removed again; the run leaves nothing behind on success or failure (finally blocks).
"""

import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# The firmware repo (plugins/gyro-tron-dev -> repo), the standalone public repo
# (this clone, with the exported tree under sdk/), or GYROTRON_ROOT. The same
# selftest is the acceptance gate in both.
ROOT = os.path.dirname(os.path.dirname(HERE))
if not os.path.isfile(os.path.join(ROOT, "tools", "mktat.py")):
    ROOT = HERE
    if not os.path.isfile(os.path.join(ROOT, "tools", "mktat.py")):
        ROOT = os.path.join(ROOT, "sdk")
    if not os.path.isfile(os.path.join(ROOT, "tools", "mktat.py")):
        ROOT = os.environ.get("GYROTRON_ROOT", ROOT)

FAILURES = []


def check(name, cond, detail=""):
    mark = "PASS" if cond else "FAIL"
    print(f"  [{mark}] {name}" + (f" - {detail}" if detail and not cond else ""))
    if not cond:
        FAILURES.append(name)


def section(title):
    print(f"\n== {title} ==")


# ---------------------------------------------------------------- 1. offline

def test_offline(scratch):
    section("Offline: golden compare, export list, doc drift")
    from PIL import Image
    a_im = Image.new("RGB", (8, 8), (10, 20, 30))
    b_im = a_im.copy()
    p1 = os.path.join(scratch, "gold_a.png")
    p2 = os.path.join(scratch, "gold_b.png")
    a_im.save(p1)
    b_im.save(p2)
    import toolkit
    rep = toolkit.golden_compare(p1, p2, tol=0)
    check("identical shots pass the golden compare", rep["ok"] and rep["mismatch_px"] == 0,
          str(rep))
    b_im.putpixel((5, 5), (90, 20, 30))
    b_im.save(p2)
    rep = toolkit.golden_compare(p1, p2, tol=4)
    check("a changed pixel fails with its coordinates and a diff mask",
          not rep["ok"] and rep["first_mismatch"] == [5, 5]
          and os.path.isfile(rep.get("diff_mask", "")), str(rep))

    # --- the frozen export list mktat checks the ELF against (pure parsing here;
    #     the live nm run is exercised by every build)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import mktat
    exports = mktat.frozen_exports()
    check("the frozen list parses and carries both libc and the compiler helpers",
          "memcpy" in exports and "__divsf3" in exports, str(sorted(exports))[:120])
    check("tat_assets is allowed (the one import the loader provides itself)",
          "tat_assets" in exports)
    check("nm -u output parses to the undefined names",
          mktat.undefined_symbols("                 U memcpy\n"
                                  "00000000 T main\n"
                                  "                 U __divsf3\n") == ["memcpy", "__divsf3"])

    # --- the doc-vs-header drift check pins today's drift so new drift is caught.
    #     The doc used to run ahead of the header with a planned-only section (gfx_*,
    #     ui_row, sheet_free - the trap duckhunt fell into); the spec now describes only
    #     what exists, so the expected drift in both directions is empty.
    toolkit.find_root()
    drift = toolkit.api_doc_drift()
    check("the drift check reads both files", drift is not None)
    check("the doc and the header agree exactly",
          drift["doc_only"] == [] and drift["header_only"] == [], str(drift))


# ---------------------------------------------------------------- 2. the CLI

def cli(*args, timeout=120):
    """One cli.py invocation, the way an agent runs it: cwd at the root, GYROTRON_ROOT
    pinned so the walk-up cannot land anywhere else."""
    env = dict(os.environ, GYROTRON_ROOT=ROOT)
    return subprocess.run([sys.executable, os.path.join(HERE, "cli.py"), *args], cwd=ROOT,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env)


def test_cli(scratch):
    section("The CLI (cli.py end to end)")
    # A failed earlier run must not wedge this one - clean first.
    shutil.rmtree(os.path.join(ROOT, "games", "selftest_tmp"), ignore_errors=True)
    try:
        r = cli("new", "selftest_tmp", "SELFTEST", "tests")
        out = {}
        try:
            out = json.loads(r.stdout)
        except ValueError:
            pass
        check("scratch game created", r.returncode == 0 and "error" not in out,
              (r.stderr or r.stdout)[:300])
        check("the placeholder icon fits the link-frame budget",
              not out.get("icon", {}).get("error"), str(out.get("icon"))[:200])
        c_path = os.path.join(ROOT, "games", "selftest_tmp", "selftest_tmp.c")
        check("the template source landed", os.path.isfile(c_path))

        r = cli("list")
        ids = [g.get("id") for g in json.loads(r.stdout).get("games", [])]
        check("cli.py list sees the new game", "selftest_tmp" in ids, str(ids)[:200])

        r = cli("constraints")
        check("the constraints digest prints with the live export list",
              r.returncode == 0 and "memcpy" in r.stdout, r.stdout[:120])

        # --- the art route's tools through the CLI: the list an agent picks a tool from,
        #     then one sheet of a tiny manifest - a 4x4 red square in an 8x8 cell, held to
        #     two colours and one piece.
        from PIL import Image, ImageDraw
        r = cli("art")
        out = json.loads(r.stdout)
        names = [t["tool"] for t in out.get("tools", [])]
        check("cli.py art lists the art route's tools",
              {"finish", "mkpalette", "review", "downscale", "passlog"} <= set(names),
              str(names))
        r = cli("art", "no-such-tool")
        check("an unknown art tool is an error that names the tools",
              "error" in json.loads(r.stdout), r.stdout[:200])

        # The verdict is the human's; the tools make what the human looks at. review preview
        # is the one looking image of a pass.
        dot = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        ImageDraw.Draw(dot).rectangle((4, 4, 11, 11), fill=(255, 0, 0, 255))
        dot_path = os.path.join(scratch, "dot.png")
        dot.save(dot_path)
        look_path = os.path.join(scratch, "look.png")

        def rel(*parts):
            return os.path.relpath(os.path.join(scratch, *parts), ROOT).replace("\\", "/")

        r = cli("art", "review", "preview", rel("dot.png"), "--out", rel("look.png"), "--scale", "8")
        out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
        check("cli.py art review preview makes the picture the eye looks at",
              out.get("ok") and os.path.isfile(look_path), (r.stderr or r.stdout)[:300])

        # The pass log is where the route's one verdict rule is enforced: a pass is the
        # eye's, given in full.
        with open(os.path.join(scratch, "prompt.txt"), "w", encoding="utf-8") as f:
            f.write("a red square\n")
        record = ["art", "passlog", rel("pass.json"), "add", "--sheet", "dot", "--iteration", "1",
                  "--prompt-file", rel("prompt.txt"), "--seed", "6000", "--image", "dot.png"]
        r = cli(*record, "--eye", "identity=5", "--verdict", "pass")
        out = json.loads(r.stdout)
        check("the pass log refuses a pass whose eye scores are not all there and at least 4",
              not out.get("ok") and "a pass is a vision verdict" in out.get("stderr", ""),
              (r.stderr or r.stdout)[:300])
        eyes = [w for c in ("identity", "orientation", "composition", "palette", "detail")
                for w in ("--eye", c + "=5")]
        r = cli(*record, *eyes, "--verdict", "pass", "--pick")
        out = json.loads(r.stdout)
        check("a pass given in full is recorded, and named the pick",
              out.get("ok") and os.path.isfile(os.path.join(scratch, "pass.json"))
              and "the pick" in out.get("stdout", ""), (r.stderr or r.stdout)[:300])
    finally:
        shutil.rmtree(os.path.join(ROOT, "games", "selftest_tmp"), ignore_errors=True)


# ---------------------------------------------------------------- main

def main():
    scratch = os.path.join(ROOT, "build", "selftest")
    os.makedirs(scratch, exist_ok=True)
    try:
        test_offline(scratch)
        test_cli(scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    print("\n" + ("ALL OK" if not FAILURES else f"FAILED: {len(FAILURES)} - " + ", ".join(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
