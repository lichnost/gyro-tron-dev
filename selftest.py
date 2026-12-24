"""Self-test for the Gyro-Tron dev toolkit - run it after touching cli.py, toolkit.py
or tatref.py:

    python selftest.py     (plugins/gyro-tron-dev/ in the firmware repo, or the standalone clone)

Layers:

1. Offline - golden-image comparison (the assertion layer for screenshot suites), the
   frozen export list mktat checks the ELF against (pure parsing; the live nm run is
   exercised by every build), and the doc-vs-header drift: GAME_API.md is a design
   spec that runs ahead of the header, and a game once wrote sheet_free calls
   against it that the watch refused. Plus the kit gate: the public tree carries no
   kit - its name, its packer's or its cache path appear nowhere under sdk/, skills/
   or the plugin code. No GPU, no toolchain.
2. The CLI - cli.py end to end, the way an agent calls it: `init` (a marker plus an
   AGENTS.md in an empty directory), `new` (a scratch game with the placeholder icon
   within its 4096-byte budget), `list`, `constraints`, and `art` (the art route's
   tools: the list, the looking picture `review preview` makes, and the pass log,
   which refuses a pass the human did not give in full). The whole step runs in a
   temporary directory as the project - no marker above it, which also exercises the
   last-resort rule - with the SDK pointed at the tree under test. The self-test
   never writes into games/ or build/ of the SDK, and the temporary project is
   removed again; the run leaves nothing behind on success or failure (finally
   blocks).
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# The firmware repo (plugins/gyro-tron-dev -> repo), the standalone public repo
# (this clone, with the exported tree under sdk/), or GYROTRON_SDK. The same
# selftest is the acceptance gate in both.
ROOT = os.path.dirname(os.path.dirname(HERE))
if not os.path.isfile(os.path.join(ROOT, "tools", "mktat.py")):
    ROOT = HERE
    if not os.path.isfile(os.path.join(ROOT, "tools", "mktat.py")):
        ROOT = os.path.join(ROOT, "sdk")
    if not os.path.isfile(os.path.join(ROOT, "tools", "mktat.py")):
        ROOT = os.environ.get("GYROTRON_SDK", ROOT)

FAILURES = []


def check(name, cond, detail=""):
    mark = "PASS" if cond else "FAIL"
    print(f"  [{mark}] {name}" + (f" - {detail}" if detail and not cond else ""))
    if not cond:
        FAILURES.append(name)


def section(title):
    print(f"\n== {title} ==")


# ---------------------------------------------------------------- the kit gate

# The public tree carries no kit: not its name, not its packer's, not a path into its
# build cache. The same list tools/export_sdk.py enforces on the export; here it gates
# the public repository's own tree, checked without the firmware tree around.
FORBIDDEN_TEXT = ["gbboy", "gbmake", "Game Boy", "game boy", "build/roms"]
TEXT_SUFFIXES = (".py", ".md", ".c", ".h", ".cpp", ".hpp", ".json", ".txt", ".toml",
                 ".cs", ".csproj", ".yaml", ".yml", ".sh", ".ps1", ".gitignore")


def forbidden_hits(tree):
    bad = []
    me = os.path.abspath(__file__)
    for root, dirs, files in os.walk(tree):
        dirs[:] = [x for x in dirs if x not in (".git", "__pycache__")]
        for name in files:
            if not name.endswith(TEXT_SUFFIXES):
                continue
            path = os.path.join(root, name)
            if os.path.abspath(path) == me:
                continue   # this check's own pattern list lives here; it is not a mention
            path = os.path.join(root, name)
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read().lower()
            except OSError:
                continue
            for pat in FORBIDDEN_TEXT:
                if pat.lower() in text:
                    bad.append(f"{os.path.relpath(path, tree).replace(chr(92), '/')}: {pat}")
    return bad


def test_no_kit():
    section("The kit gate: no kit in the public tree")
    for tree in (os.path.join(HERE, "sdk"), os.path.join(HERE, "skills"), HERE):
        if not os.path.isdir(tree):
            check(f"{os.path.relpath(tree, HERE)} exists", False)
            continue
        hits = forbidden_hits(tree)
        check(f"no kit material under {os.path.relpath(tree, HERE) or '.'}", not hits, "; ".join(hits[:6]))


# ---------------------------------------------------------------- version gate

# The host's plugin cache is keyed by the version string in .zcode-plugin/plugin.json,
# so a code change without a bump never reaches a session however current the checkout
# is. The gate pins the rule: editable code moved past the last vX.Y.Z tag -> the
# version moved with it, and the root marketplace.json (the GitHub install surface)
# carries the same number, not its own stale one.
EDITABLE = ("cli.py", "toolkit.py", "tatref.py", "skills")


def semver(text):
    try:
        return tuple(int(p) for p in text.split("."))
    except ValueError:
        return None


def git_out(*args):
    return subprocess.run(["git", "-C", HERE, *args], capture_output=True,
                          text=True).stdout.strip()


def test_version():
    section("Version gate: the bump rule, the tag, the marketplace copy")
    with open(os.path.join(HERE, ".zcode-plugin", "plugin.json"), encoding="utf-8") as f:
        version = json.load(f)["version"]
    sv = semver(version)
    check(f"plugin.json version is semver ({version})", sv is not None and len(sv) == 3)

    if subprocess.run(["git", "-C", HERE, "rev-parse", "--git-dir"],
                      capture_output=True).returncode != 0:
        check("git metadata available (the tag check runs in a clone)", False)
        return
    tags = [t for t in git_out("tag", "--list", "v*").splitlines() if semver(t[1:])]
    if not tags:
        check("a release tag exists (or this is the first release)", True)
        return
    last = max(tags, key=lambda t: semver(t[1:]))
    changed = git_out("diff", "--name-only", f"{last}..HEAD", "--", *EDITABLE)
    check(f"editable code past {last} comes with a version bump",
          not changed or semver(version) > semver(last[1:]),
          f"{len(changed.splitlines())} files changed under {', '.join(EDITABLE)}"
          f" since {last}, version still {version}")

    mp = os.path.join(HERE, "marketplace.json")
    if os.path.isfile(mp):
        with open(mp, encoding="utf-8") as f:
            mp_version = json.load(f)["plugins"][0]["version"]
        check("marketplace.json carries the same version", mp_version == version,
              f"marketplace.json {mp_version} vs plugin.json {version}")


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
    #     ui_row, sheet_free - the trap a game fell into); the spec now describes only
    #     what exists, so the expected drift in both directions is empty.
    toolkit.find_sdk()
    drift = toolkit.api_doc_drift()
    check("the drift check reads both files", drift is not None)
    check("the doc and the header agree exactly",
          drift["doc_only"] == [] and drift["header_only"] == [], str(drift))


# ---------------------------------------------------------------- 2. the CLI

def cli(*args, cwd, timeout=120):
    """One cli.py invocation, the way an agent runs it: cwd at the project (a temporary
    directory with no marker above it - the last-resort rule), the SDK pinned so the
    walk-up cannot land anywhere else, and the bytecode off (the plugin is read-only)."""
    env = dict(os.environ, GYROTRON_SDK=ROOT, GYROTRON_PROJECT=cwd,
               PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, os.path.join(HERE, "cli.py"), *args], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env)


def test_cli(scratch):
    section("The CLI (cli.py end to end, in a temporary project)")
    try:
        r = cli("init", cwd=scratch)
        out = {}
        try:
            out = json.loads(r.stdout)
        except ValueError:
            pass
        check("init makes the directory the project",
              r.returncode == 0 and out.get("project") == scratch.replace("\\", "/")
              and os.path.isfile(os.path.join(scratch, "gyrotron.toml")),
              (r.stderr or r.stdout)[:300])
        check("init writes the AGENTS.md with the working rule",
              "read-only" in open(os.path.join(scratch, "AGENTS.md"), encoding="utf-8").read())
        r = cli("init", cwd=scratch)
        out = json.loads(r.stdout)
        check("init twice keeps both files", out.get("kept") == ["gyrotron.toml", "AGENTS.md"],
              str(out))

        r = cli("new", "selftest_tmp", "SELFTEST", "tests", cwd=scratch)
        out = {}
        try:
            out = json.loads(r.stdout)
        except ValueError:
            pass
        check("scratch game created", r.returncode == 0 and "error" not in out,
              (r.stderr or r.stdout)[:300])
        check("the placeholder icon fits the link-frame budget",
              not out.get("icon", {}).get("error"), str(out.get("icon"))[:200])
        c_path = os.path.join(scratch, "games", "selftest_tmp", "selftest_tmp.c")
        check("the template source landed in the project", os.path.isfile(c_path))

        r = cli("list", cwd=scratch)
        lst = json.loads(r.stdout)
        ids = [g.get("id") for g in lst.get("games", [])]
        check("cli.py list sees the new game", "selftest_tmp" in ids, str(ids)[:200])
        check("list names the project and its games folder",
              lst.get("project") == scratch.replace("\\", "/") and lst.get("games_dir") == "games",
              str({k: lst.get(k) for k in ("project", "games_dir")}))
        check("every result names the sdk it answered from",
              lst.get("sdk") == ROOT.replace("\\", "/"), str(lst.get("sdk")))

        r = cli("constraints", cwd=scratch)
        check("the constraints digest prints with the live export list",
              r.returncode == 0 and "memcpy" in r.stdout, r.stdout[:120])

        # --- the art route's tools through the CLI: the list an agent picks a tool from,
        #     then one sheet of a tiny manifest - a 4x4 red square in an 8x8 cell, held to
        #     two colours and one piece.
        from PIL import Image, ImageDraw
        r = cli("art", cwd=scratch)
        out = json.loads(r.stdout)
        names = [t["tool"] for t in out.get("tools", [])]
        check("cli.py art lists the art route's tools",
              {"finish", "mkpalette", "review", "downscale", "passlog"} <= set(names),
              str(names))
        r = cli("art", "no-such-tool", cwd=scratch)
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
            return os.path.relpath(os.path.join(scratch, *parts), scratch).replace("\\", "/")

        r = cli("art", "review", "preview", rel("dot.png"), "--out", rel("look.png"), "--scale", "8",
                cwd=scratch)
        out = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
        check("cli.py art review preview makes the picture the eye looks at",
              out.get("ok") and os.path.isfile(look_path), (r.stderr or r.stdout)[:300])

        # The pass log is where the route's one verdict rule is enforced: a pass is the
        # eye's, given in full.
        with open(os.path.join(scratch, "prompt.txt"), "w", encoding="utf-8") as f:
            f.write("a red square\n")
        record = ["art", "passlog", rel("pass.json"), "add", "--sheet", "dot", "--iteration", "1",
                  "--prompt-file", rel("prompt.txt"), "--seed", "6000", "--image", "dot.png"]
        r = cli(*record, "--eye", "identity=5", "--verdict", "pass", cwd=scratch)
        out = json.loads(r.stdout)
        check("the pass log refuses a pass whose eye scores are not all there and at least 4",
              not out.get("ok") and "a pass is a vision verdict" in out.get("stderr", ""),
              (r.stderr or r.stdout)[:300])
        eyes = [w for c in ("identity", "orientation", "composition", "palette", "detail")
                for w in ("--eye", c + "=5")]
        r = cli(*record, *eyes, "--verdict", "pass", "--pick", cwd=scratch)
        out = json.loads(r.stdout)
        check("a pass given in full is recorded, and named the pick",
              out.get("ok") and os.path.isfile(os.path.join(scratch, "pass.json"))
              and "the pick" in out.get("stdout", ""), (r.stderr or r.stdout)[:300])
    finally:
        shutil.rmtree(os.path.join(scratch, "games"), ignore_errors=True)


# ---------------------------------------------------------------- main

def main():
    test_version()
    test_no_kit()
    scratch = tempfile.mkdtemp(prefix="gyrotron-selftest-")
    try:
        test_offline(scratch)
        test_cli(scratch)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    print("\n" + ("ALL OK" if not FAILURES else f"FAILED: {len(FAILURES)} - " + ", ".join(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
