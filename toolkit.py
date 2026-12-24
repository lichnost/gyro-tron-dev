"""Gyro-Tron dev - what each cli.py command does.

The CLI is the tool surface; this module is the one implementation of every step:
the emulator (compile + deterministic screenshots), mktat.py packaging, the
manager/tatlink install path and the .tat validator. Standard library only; Pillow
is needed just for the placeholder icon create_game generates. The art route's tools
are the scripts under tools/art/, run as they are by art_tool().

Two roots, found separately:

- The SDK - the toolchain (tools/, components/, docs/, the manager app): read-only.
  GYROTRON_SDK wins; then the firmware tree above the working directory; then this
  plugin's own sdk/. p() returns SDK paths.
- The project - the games and the build: read and written. GYROTRON_PROJECT wins;
  then the nearest gyrotron.toml above the working directory; then the working
  directory - never the sdk/. proj() returns project paths, and the marker's
  `games` key says which folder holds the games (default `games`; `.` is a
  repository that keeps them at its root).

In a firmware tree the two coincide. Every child process runs with the working
directory at the project and the script as an absolute SDK path; its environment
carries GYROTRON_ROOT=<sdk> and GYROTRON_PROJECT=<project>, which the exported tools
read. Every JSON result names both, so an agent sees where files went.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tatref

ROOT = os.environ.get("GYROTRON_SDK") or ""
PROJECT = ""
EMU_SPECIAL = ("@boot", "@power", "@hold", "@home", "@update")


# ---------------------------------------------------------------- the roots

def find_sdk():
    """The toolchain tree. GYROTRON_SDK wins; then walk up from the working directory,
    and when that leads nowhere, from this plugin's own location - a checkout inside a
    firmware clone (the submodule) works whatever the agent's cwd is. Last resort:
    this plugin repo's own sdk/ - the standalone install carries the whole toolchain
    with it. The plugin itself is read-only; nothing under the SDK is ever written."""
    global ROOT
    if ROOT and os.path.isfile(os.path.join(ROOT, "tools", "mktat.py")):
        return ROOT
    ROOT = ""
    for start in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        d = start
        for _ in range(8):
            if os.path.isfile(os.path.join(d, "tools", "mktat.py")) and \
               os.path.isfile(os.path.join(d, "components", "tat_api", "include", "tat", "tat_api.h")):
                ROOT = d
                return ROOT
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    sdk = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sdk")
    if os.path.isfile(os.path.join(sdk, "tools", "mktat.py")):
        ROOT = sdk
    return ROOT


def find_project():
    """Where the game folders and the build live. GYROTRON_PROJECT wins; then the
    nearest gyrotron.toml above the working directory (the way git finds a
    repository, so a nested project picks the nearest marker); then the working
    directory. The last resort is never the sdk/: a game made "in any workspace" is
    made there, and the plugin stays read-only."""
    global PROJECT
    proj = os.environ.get("GYROTRON_PROJECT")
    if proj:
        PROJECT = os.path.abspath(proj)
        return PROJECT
    d = os.getcwd()
    for _ in range(8):
        if os.path.isfile(os.path.join(d, "gyrotron.toml")):
            PROJECT = d
            return PROJECT
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    PROJECT = os.getcwd()
    return PROJECT


def p(*parts):
    return os.path.join(ROOT, *parts)


def proj(*parts):
    return os.path.join(PROJECT, *parts)


def games_dir():
    """The project's games folder, as the marker names it. A games repository keeps
    its game folders at its root (`games = "."`); without a marker, `games`."""
    name = "games"
    try:
        with open(proj("gyrotron.toml"), encoding="utf-8") as f:
            m = re.search(r'^\s*games\s*=\s*"([^"]+)"', f.read(), re.M)
        if m:
            name = m.group(1)
    except OSError:
        pass
    return os.path.normpath(proj(name))


def child_env(extra=None):
    """What every child process runs under: the bytecode off (nothing lands in the
    SDK's tools/ or skills/), both roots named (the exported tools read them), and
    UTF-8 output on a console whose code page cannot name every path."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               GYROTRON_ROOT=ROOT, GYROTRON_PROJECT=PROJECT)
    if extra:
        env.update({k: str(v) for k, v in extra.items()})
    return env


def api_constants():
    """TAT_API_MAJOR / TAT_API_MINOR straight from the header, so this never goes stale."""
    out = {"major": 1, "minor": 0}
    try:
        with open(p("components", "tat_api", "include", "tat", "tat_api.h"),
                  encoding="utf-8", errors="replace") as f:
            text = f.read()
        m = re.search(r"#define TAT_API_MAJOR\s+(\d+)", text)
        if m:
            out["major"] = int(m.group(1))
        m = re.search(r"#define TAT_API_MINOR\s+(\d+)", text)
        if m:
            out["minor"] = int(m.group(1))
    except OSError:
        pass
    return out


def export_list():
    """The C library a loaded game may call by name, read from the loader's export table.
    This is the one list that grows as games reach for more, so it is read rather than
    restated. Compiler helpers (__divsf3 and friends) stay out - no game names them."""
    try:
        text = _read(p("components", "loader", "exports.c"))
    except OSError:
        return None
    names = [n for n in re.findall(r"EXPORT\((\w+)\),", text) if not n.startswith("__")]
    return names or None


def api_surface():
    """The member names of tat_api_t, read live from the header - the API a game can
    actually call. GAME_API.md is a design spec and runs ahead of the header (it has
    documented sheet_free through two game builds the header never shipped), so the
    two are compared rather than trusted."""
    try:
        text = _read(p("components", "tat_api", "include", "tat", "tat_api.h"))
    except OSError:
        return None
    m = re.search(r"typedef struct tat_api \{(.*?)\} tat_api_t;", text, re.S)
    if not m:
        return None
    return re.findall(r"\(\s*\*\s*(\w+)\s*\)\s*\(", m.group(1))


def api_doc_drift():
    """(doc_only, header_only) - where docs/reference/GAME_API.md's ABI map and the header
    disagree. doc_only: functions the doc names that the header does not have
    (writing a call to one compiles nowhere; duckhunt wrote three sheet_free calls
    against the doc before finding out). header_only: header members the doc
    never mentions. The doc presents the api as the "what the OS provides" table
    (§4.2, `| Group | Members | Since |`), whose backticked names are the contract;
    if it ever goes back to carrying a full `} tat_api_t;` struct, that is parsed
    instead. None when a file is missing or neither shape can be found."""
    members = api_surface()
    if not members:
        return None
    try:
        doc = _read(p("docs", "reference", "GAME_API.md"))
    except OSError:
        return None
    end = doc.find("} tat_api_t;")
    if end >= 0:
        start = doc.rfind("typedef struct {", 0, end)
        if start < 0:
            return None
        block = doc[start:end]
    else:
        head = doc.find("| Group | Members | Since |")
        if head < 0:
            return None
        rows = []
        for line in doc[head:].splitlines()[1:]:
            if not line.startswith("|"):
                break
            rows.append(line)
        block = "\n".join(rows)
    doc_names = set(re.findall(r"`(\w+)", block))
    # The table's prose backticks words that are not api calls - gestures' results,
    # save_get described as "get", the ASST section, the unload event. A real member
    # gone from the header would not be on this list; one of these words becoming a
    # member is fine, it just stops being filtered.
    prose = {"ASST", "get", "set", "size", "tap", "swipe_left", "swipe_right", "unload",
             "TAT_BTN_B"}   # a button constant the input row's prose names, not a call
    doc_names -= prose
    return {"doc_only": sorted(n for n in doc_names if n not in members),
            "header_only": sorted(n for n in members if n not in doc_names)}


# ---------------------------------------------------------------- subprocesses

def run(cmd, timeout, cwd=None):
    """Run a tool and keep the tails. The child works at the project, whatever the
    caller's cwd is; the command carries absolute SDK paths. MSVC on a Russian locale
    emits non-UTF-8 diagnostics that have killed output readers before -
    errors='replace' always."""
    try:
        r = subprocess.run(cmd, cwd=cwd or PROJECT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=child_env())
        return {"returncode": r.returncode, "stdout": tail(r.stdout), "stderr": tail(r.stderr)}
    except subprocess.TimeoutExpired:
        return {"returncode": -1, "stdout": "", "stderr": f"timed out after {timeout}s"}
    except FileNotFoundError as e:
        return {"returncode": -1, "stdout": "", "stderr": f"not found: {e}"}


def tail(s, lines=60, chars=8000):
    if not s:
        return ""
    s = s.rstrip()
    ls = s.splitlines()
    if len(ls) > lines:
        s = "\n... (%d lines earlier dropped) ...\n" % (len(ls) - lines) + "\n".join(ls[-lines:])
    return s[:chars]


def py(*args, timeout=600):
    return run([sys.executable, *args], timeout)


def toolchain_report():
    """What this machine can do, so the agent knows before it tries to package."""
    rep = {"emulator": "ok", "mktat": "not checked"}
    if find_xtensa_gcc():
        rep["mktat"] = "ok"
    else:
        rep["mktat"] = ("xtensa-esp32s3-elf-gcc not found; .tat packaging needs the "
                        "Espressif toolchain (C:\\Espressif\\tools\\xtensa-esp-elf or ~/.espressif)")
    try:
        import PIL  # noqa: F401
        rep["pillow"] = "ok"
    except ImportError:
        rep["pillow"] = "missing; create_game cannot draw a placeholder icon"
    return rep


def find_xtensa_gcc():
    home = os.path.expanduser("~")
    for base in (r"C:\Espressif\tools\xtensa-esp-elf", os.path.join(home, ".espressif", "tools", "xtensa-esp-elf")):
        if not os.path.isdir(base):
            continue
        for dirpath, dirnames, _ in os.walk(base):
            # The bin folder names the target in some layouts (idf-tools' per-target tree)
            # and not in others (the unified xtensa-esp-elf zip) - the gcc file itself
            # carries the target in both.
            if os.path.basename(dirpath) == "bin":
                for name in os.listdir(dirpath):
                    if name.startswith("xtensa-esp32s3-elf-gcc"):
                        return os.path.join(dirpath, name)
            # Do not descend into the tools' own trees too far.
            if dirpath.count(os.sep) - base.count(os.sep) > 6:
                dirnames[:] = []
    return None


# ---------------------------------------------------------------- the commands

def game_json_path(game_id):
    return os.path.join(games_dir(), game_id, "game.json")


def read_game_json(game_id):
    try:
        with open(game_json_path(game_id), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def create_game(a):
    gid = a["id"]
    name = a["name"]
    author = a["author"]
    accent = a.get("accent", [60, 220, 120])
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,14}", gid):
        return {"error": "id must be lowercase [a-z0-9_], start with a letter, max 15 chars "
                         "- it is the package id and the save namespace"}
    if len(name) > 23 or len(author) > 23:
        return {"error": "name and author max 23 chars each (24-byte package fields, NUL kept)"}
    if len(accent) != 3 or not all(isinstance(v, int) and 0 <= v <= 255 for v in accent):
        return {"error": "accent must be [r, g, b], 0..255 each"}
    # A directory may already exist and hold anything that is not a game (a port imports its
    # reference material first, an agent may have made docs/) - the skeleton fills what is
    # missing and never overwrites. A directory that already carries a game.json or a source
    # file is someone's game: refuse.
    game_dir = os.path.join(games_dir(), gid)
    if os.path.isdir(game_dir):
        existing = {n for n in os.listdir(game_dir) if n.endswith(".c") or n == "game.json"}
        if existing:
            return {"error": f"games/{gid} already exists ({', '.join(sorted(existing))})"}
    elif os.path.exists(game_dir):
        return {"error": f"games/{gid} exists and is not a directory"}
    if os.path.isdir(games_dir()):
        for entry in os.listdir(games_dir()):
            other = read_game_json(entry) if os.path.isfile(game_json_path(entry)) else None
            if other and other.get("id") == gid:
                return {"error": f"id '{gid}' is already used by games/{entry}"}

    api = api_constants()
    os.makedirs(game_dir, exist_ok=True)
    subs = {"__ID__": gid, "__NAME__": name.upper(), "__AUTHOR__": author,
            "__API_MAJOR__": str(api["major"]), "__API_MINOR__": str(api["minor"]),
            "__ACCENT_R__": str(accent[0]), "__ACCENT_G__": str(accent[1]),
            "__ACCENT_B__": str(accent[2])}
    created = []
    c_path = os.path.join(game_dir, f"{gid}.c")
    if not os.path.exists(c_path):
        src = tatref.GAME_TEMPLATE_C
        for k, v in subs.items():
            src = src.replace(k, v)
        with open(c_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(src)
        created.append(f"games/{gid}/{gid}.c")
    json_path = os.path.join(game_dir, "game.json")
    if not os.path.exists(json_path):
        js = tatref.GAME_JSON_TEMPLATE
        for k, v in subs.items():
            js = js.replace(k, v)
        with open(json_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(js)
        created.append(f"games/{gid}/game.json")

    icon_path = os.path.join(game_dir, "icon.png")
    icon_result = ({"path": icon_path.replace("\\", "/"), "kept": True}
                   if os.path.exists(icon_path)
                   else write_placeholder_icon(icon_path, accent))
    if icon_result.get("kept"):
        created.append(f"games/{gid}/icon.png (kept)")
    out = {"created": created, "icon": icon_result,
           "next": [f"Edit games/{gid}/{gid}.c - the template is a working tilt game.",
                    f"Ask me to compile_game('{gid}') and screenshot it."]}
    if icon_result.get("error"):
        out["next"].insert(0, "Put a 210x210 icon.png (max 4096 bytes) in the game folder "
                              "- the automatic placeholder failed.")
    return out


INIT_AGENTS_MD = """# Gyro-Tron development in this repository

The Gyro-Tron toolkit's `cli.py` (in the dev plugin) works on this repository as the
**project**: game sources stay under the games folder, and everything generated -
emulator runs, screenshots, packed `.tat` files - stays under `build/`. The plugin and
its `sdk/` are the **SDK** (the toolchain) and are read-only: nothing is ever copied
into or written under them, whatever the task. Call the plugin's `cli.py` by its path
from this repository; the paths it takes and returns are relative to here.
"""


def init_project(a):
    """`cli.py init [DIR]`: make DIR (default: the working directory) the project - the
    marker gyrotron.toml, plus an AGENTS.md with the working rule when none exists. The
    marker exists because discovery by guessing is not enough: a games repository may
    keep its game folders at its root, and no directory shape tells the toolkit that;
    and a project has to be found from a subdirectory of any depth."""
    d = os.path.abspath(a.get("dir") or os.getcwd())
    if os.path.exists(d) and not os.path.isdir(d):
        return {"error": f"{d} exists and is not a directory"}
    os.makedirs(d, exist_ok=True)
    created, kept = [], []
    marker = os.path.join(d, "gyrotron.toml")
    if os.path.exists(marker):
        kept.append("gyrotron.toml")
    else:
        # A games repository keeps its game folders at its root - folders with a
        # game.json and no games/ directory to put them under - and says so in the
        # marker; a fresh workspace gets the conventional games/ layout.
        def holds_games(base):
            full = os.path.join(d, base)
            return os.path.isdir(full) and \
                any(os.path.isfile(os.path.join(full, e, "game.json")) for e in os.listdir(full))
        layout = "." if holds_games("") and not holds_games("games") else "games"
        with open(marker, "w", encoding="utf-8", newline="\n") as f:
            f.write('# Where the game folders are, relative to this file.\ngames = "%s"\n' % layout)
        created.append("gyrotron.toml")
    agents = os.path.join(d, "AGENTS.md")
    if os.path.exists(agents):
        kept.append("AGENTS.md")
    else:
        with open(agents, "w", encoding="utf-8", newline="\n") as f:
            f.write(INIT_AGENTS_MD)
        created.append("AGENTS.md")
    out = {"project": d.replace("\\", "/"), "created": created, "kept": kept,
           "next": [f'Run cli.py new <id> <NAME> <author> from {d} - the game lands in '
                    "the games folder, the build output in build/."]}
    return out


def write_placeholder_icon(path, accent):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return {"error": "Pillow is not installed; draw games/<id>/icon.png yourself "
                         "(210x210, circle, max 4096 bytes)"}
    s = 210
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # A disc in the game's accent with a dark rim and a dot marking up, echoing the
    # manager app's own icon. Drawn at 4x then boxed down so the edge is smooth.
    big = s * 4
    b = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    bd = ImageDraw.Draw(b)
    pad = int(big * 0.04)
    acc = tuple(accent) + (255,)
    dark = tuple(int(c * 0.45) for c in accent) + (255,)
    bd.ellipse((pad, pad, big - pad, big - pad), fill=dark)
    inset = int(big * 0.10)
    bd.ellipse((inset, inset, big - inset, big - inset), fill=acc)
    dot = int(big * 0.055)
    cy = int(big * 0.28)
    bd.ellipse((big // 2 - dot, cy - dot, big // 2 + dot, cy + dot), fill=(255, 255, 255, 230))
    img = b.resize((s, s), Image.LANCZOS)
    # The 4096-byte budget is the launcher's link-frame limit: downscale then quantise,
    # or the antialiased edge alone costs more than the whole icon may.
    img = img.convert("P", palette=Image.ADAPTIVE, colors=16)
    img.save(path, format="PNG", optimize=True)
    size = os.path.getsize(path)
    if size > 4096:
        return {"error": f"placeholder icon came out {size} bytes; shrink it to 4096"}
    return {"path": path.replace("\\", "/"), "bytes": size, "note": "placeholder - replace with real art"}


def list_games(_a=None):
    if not ROOT:
        return {"error": no_sdk_msg()}
    games = []
    gdir = games_dir()
    if os.path.isdir(gdir):
        for entry in sorted(os.listdir(gdir)):
            js = read_game_json(entry)
            if not js:
                continue
            src = os.path.join(gdir, entry, f"{entry}.c")
            if not os.path.isfile(src):
                c_files = [f for f in os.listdir(os.path.join(gdir, entry)) if f.endswith(".c")]
                src = os.path.join(gdir, entry, c_files[0]) if c_files else None
            games.append({
                "folder": entry, "id": js.get("id"), "name": js.get("name"),
                "version": js.get("version"), "accent": js.get("accent"),
                # Missing status means production - only freshly created descriptors carry "dev".
                "status": js.get("status", "production"),
                "api": f'{js.get("api_major")}.{js.get("api_minor")}',
                "source_lines": source_lines(src),
                "has_assets": os.path.isdir(os.path.join(gdir, entry, "assets")),
            })
    return {"project": PROJECT.replace("\\", "/"),
            "games_dir": os.path.relpath(gdir, PROJECT).replace("\\", "/"),
            "games": games, "toolchain": toolchain_report()}


def source_lines(path):
    """The file's line count, with its handle closed - a lint that leaves files open
    makes every run after it warn."""
    if not path:
        return 0
    with open(path, encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f)


def no_sdk_msg():
    return ("Gyro-Tron SDK not found from the working directory. "
            "Set GYROTRON_SDK to the tree's path.")


def check_game_id(gid):
    if not ROOT:
        return no_sdk_msg()
    if not read_game_json(gid):
        return f"games/{gid}/game.json not found under {PROJECT}"
    return None


def compile_game(a):
    gid = a["game_id"]
    if gid not in EMU_SPECIAL and (err := check_game_id(gid)):
        return {"error": err}
    # The emulator compiles the game's real C against the firmware's own canvas, font and
    # API host for the PC - the fastest honest signal that a game builds, no xtensa needed.
    t0 = time.time()
    # Absolute SDK script path, working directory at the project.
    r = py(p("tools", "emu", "emu.py"), "build", gid, timeout=600)
    out = {"game": gid, "ok": r["returncode"] == 0, "seconds": round(time.time() - t0, 1),
           "stdout": r["stdout"], "stderr": r["stderr"]}
    if not out["ok"]:
        out["hint"] = ("Compile errors above. Common causes: C++isms (games are plain C), "
                       "file-scope const that is not a constant expression, missing include of "
                       "tat/tat_api.h, use of headers outside tat_api.h + libc.")
    return out


def build_package(a):
    gid = a["game_id"]
    if err := check_game_id(gid):
        return {"error": err}
    js = read_game_json(gid) or {}
    # One route for every kind of package: mktat.py with the game folder. A game.json
    # with a "type" is a kit's own kind of package, and mktat routes it to the kit -
    # this side of the plugin knows nothing about any kit. A skin replaces the game's
    # art assets at pack time; the packer refuses one on a package that carries none.
    args = [p("tools", "mktat.py"), os.path.join(games_dir(), gid)]
    if a.get("skin"):
        args += ["--skin", a["skin"]]
    t0 = time.time()
    r = py(*args, timeout=300)
    out_path = proj("build", f"{js.get('id', gid)}.tat")
    out = {"game": gid, "ok": r["returncode"] == 0, "seconds": round(time.time() - t0, 1),
           "package": out_path.replace("\\", "/"),
           # Surfaced so an agent packing by name sees it picked a dev game - fine when
           # asked for by id, but dev games never belong in bulk build/install sweeps.
           "status": js.get("status", "production"),
           "stdout": r["stdout"], "stderr": r["stderr"]}
    if out["ok"] and os.path.isfile(out_path):
        out["bytes"] = os.path.getsize(out_path)
        out["validation"] = validate_package({"path": out_path})
    elif not find_xtensa_gcc():
        out["hint"] = ("The xtensa toolchain was not found. mktat.py looks in "
                       "C:\\Espressif\\tools\\xtensa-esp-elf and ~/.espressif; --gcc overrides. "
                       "compile_game() still works - it builds for the PC.")
    return out


def golden_compare(shot_path, golden_path, tol=0):
    """(report) - one captured shot against its golden image. The emulator is
    deterministic (same script + seed = same pixels), so a mismatch is a real
    regression: the default tolerance is 0, and tol only exists for shots with a
    legitimately nondeterministic pixel or two. A mismatch writes a diff mask PNG
    (mismatching pixels in red) next to the shot, so what moved is visible."""
    import numpy as np
    from PIL import Image
    shot = Image.open(shot_path).convert("RGB")
    gold = Image.open(golden_path).convert("RGB")
    if shot.size != gold.size:
        return {"golden": golden_path.replace("\\", "/"), "ok": False,
                "error": f"size mismatch: shot {shot.size} vs golden {gold.size}"}
    diff = np.abs(np.asarray(shot, dtype=np.int16)
                  - np.asarray(gold, dtype=np.int16)).max(axis=2)
    bad = diff > int(tol)
    n = int(bad.sum())
    rep = {"golden": golden_path.replace("\\", "/"), "ok": n == 0, "tol": int(tol),
           "mismatch_px": n}
    if n:
        ys, xs = np.nonzero(bad)
        rep["first_mismatch"] = [int(xs[0]), int(ys[0])]
        rep["max_delta"] = int(diff.max())
        vis = np.asarray(shot).copy()
        vis[bad] = (255, 0, 64)
        mask_path = os.path.splitext(shot_path)[0] + ".diff.png"
        Image.fromarray(vis).save(mask_path)
        rep["diff_mask"] = mask_path.replace("\\", "/")
    return rep


def screenshot(a):
    gid = a["game_id"]
    script = a["script"]
    if gid not in EMU_SPECIAL and (err := check_game_id(gid)):
        return {"error": err}
    out_dir = a.get("out_dir") or proj("build", "emu", gid)
    os.makedirs(out_dir, exist_ok=True)
    args = [p("tools", "emu", "emu.py"), "shot", gid, script, "--out", out_dir]
    if a.get("seed") is not None:
        args += ["--seed", str(a["seed"])]
    if a.get("fresh"):
        args += ["--fresh"]
    defines = a.get("defines") or []
    if not isinstance(defines, list) or \
            any(not isinstance(d, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", d)
                for d in defines):
        return {"error": "defines must be an array of C identifier strings (plain names; "
                         "the emulator builds a separately named library for them), "
                         "e.g. ['DH_DEBUG']"}
    for d in defines:
        args += ["--define", d]
    env = child_env(a.get("env"))
    # A candidate art set is looked at in the game before it is promoted: each --asset stands
    # one file in for a packaged one, and assets/ is never touched.
    for stand_in in a.get("asset") or []:
        if not isinstance(stand_in, str) or stand_in.count("=") != 1 or not all(stand_in.split("=")):
            return {"error": "asset must be NAME=PATH, e.g. bg_field.png=games/<id>/art/set/bg_field.png"}
        args += ["--asset", stand_in]
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, *args], cwd=PROJECT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600, env=env)
        res = {"returncode": r.returncode, "stdout": tail(r.stdout), "stderr": tail(r.stderr)}
    except subprocess.TimeoutExpired:
        res = {"returncode": -1, "stdout": "", "stderr": "timed out after 600s"}
    except FileNotFoundError as e:
        res = {"returncode": -1, "stdout": "", "stderr": f"not found: {e}"}
    marks = re.findall(r"(?:shot|sheet)\s+(\S+\.(?:png|PNG))", script)
    written = []
    for name in dict.fromkeys(marks):
        fp = os.path.join(out_dir, name)
        if os.path.isfile(fp):
            written.append({"path": fp.replace("\\", "/"), "bytes": os.path.getsize(fp)})
    out = {"game": gid, "ok": res["returncode"] == 0,
           "seconds": round(time.time() - t0, 1),
           "out_dir": out_dir.replace("\\", "/"),
           "images": written,
           "log": res["stdout"], "stderr": res["stderr"]}
    if not out["ok"]:
        out["hint"] = ("The build or the run failed - see log/stderr. Saves from earlier runs "
                       "persist in build/emu/<game>/save.txt; pass fresh=true to forget them.")
    elif not written:
        out["hint"] = "No 'shot <file.png>' steps in the script, so nothing was captured."

    # Golden-image regression: the assertion layer the screenshot suite never had.
    # The duckhunt build's states.py produced 18 screenshots for eyeballing with zero
    # checks; here each shot is compared against a golden under games/<id>/tests/golden/
    # (update_golden=true re-baselines after an intended change).
    gmode = a.get("golden")
    update = bool(a.get("update_golden"))
    if gmode or update:
        gdir = gmode if isinstance(gmode, str) and gmode.strip() \
            else os.path.join(games_dir(), gid, "tests", "golden")
        tol = a.get("golden_tol", 0)
        if not isinstance(tol, int) or isinstance(tol, bool) or tol < 0:
            return {"error": f"golden_tol must be a non-negative integer, not {tol!r}"}
        greps = []
        if update:
            os.makedirs(gdir, exist_ok=True)
            for w in written:
                dst = os.path.join(gdir, os.path.basename(w["path"]))
                shutil.copyfile(w["path"], dst)
                greps.append({"shot": os.path.basename(w["path"]), "ok": True,
                              "golden": dst.replace("\\", "/"), "updated": True})
        else:
            for w in written:
                dst = os.path.join(gdir, os.path.basename(w["path"]))
                if not os.path.isfile(dst):
                    greps.append({"shot": os.path.basename(w["path"]), "ok": False,
                                  "golden": dst.replace("\\", "/"),
                                  "note": "no golden yet - re-run with update_golden=true "
                                          "once the shot looks right"})
                    continue
                greps.append(golden_compare(w["path"], dst, tol=tol))
        out["golden"] = {"dir": gdir.replace("\\", "/"), "results": greps,
                         "ok": all(g["ok"] for g in greps) if greps else False}
        if written:
            out["ok"] = out["ok"] and out["golden"]["ok"]
    return out


# ---- the art route: the scripts under tools/art/, run as they are

def art_tools():
    """The art route's tools under the root's tools/art/ - the scripts with a command line,
    each with the first line of its docstring. Read from the directory, so a tool added
    there is callable without a change here."""
    out = []
    folder = p("tools", "art")
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".py"):
            continue
        path = os.path.join(folder, name)
        try:
            text = _read(path)
        except OSError:
            continue
        if '__name__ == "__main__"' not in text:
            continue
        doc = re.search(r'"""(.*?)(?:"""|$)', text, re.S)
        first = " ".join(doc.group(1).strip().splitlines()[0].split()) if doc else ""
        out.append({"tool": name[:-3], "path": path.replace("\\", "/"), "what": first})
    return out


def art_tool(a):
    """One tool of the art route, run as it is: the arguments are the script's own and its
    report is the script's own lines. The script comes from the SDK; the working directory
    is the project, so a relative path means the same as in every other command. The
    tool's exit status is the verdict (its checks failed) and reaches the caller as
    exit_code and ok; the report is kept whole, because the lines naming what failed are
    what the call was for. Without a tool, the list."""
    tools = {t["tool"]: t for t in art_tools()}
    if not tools:
        return {"error": f"no tools/art under {ROOT or 'the SDK'} - the art route's tools "
                         "are missing from this SDK"}
    name = a.get("tool")
    if not name:
        return {"root": PROJECT.replace("\\", "/"), "tools": list(tools.values()),
                "note": "cli.py art <tool> <the tool's own arguments>; paths are relative to the project"}
    if name not in tools:
        return {"error": f"no art tool '{name}'", "tools": sorted(tools)}
    args = a.get("args") or []
    t0 = time.time()
    # A child on Windows writes its output in the console code page unless told otherwise;
    # the report carries names and paths, so both sides agree on UTF-8.
    env = dict(child_env(), PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run([sys.executable, tools[name]["path"], *args], cwd=PROJECT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=600, env=env)
        res = {"returncode": r.returncode, "stdout": r.stdout, "stderr": r.stderr}
    except subprocess.TimeoutExpired:
        res = {"returncode": -1, "stdout": "", "stderr": "timed out after 600s"}
    except FileNotFoundError as e:
        res = {"returncode": -1, "stdout": "", "stderr": f"not found: {e}"}
    out = {"tool": name, "args": args, "ok": res["returncode"] == 0,
           "exit_code": res["returncode"], "seconds": round(time.time() - t0, 1),
           "stdout": res["stdout"], "stderr": res["stderr"]}
    if "No module named" in res["stderr"]:
        out["hint"] = ("The art route's tools need Pillow and numpy in this Python - "
                       "the same packages the emulator loop needs.")
    return out


# ---- .tat validation, per docs/reference/GAME_API.md section 2

_tatpkg_mod = None


def _tatpkg():
    """The container's shared parse/sign module - beside tools/tatpkg.py in the
    exported SDK, beside the backend tools in the firmware tree (the rule mktat.py
    uses), so this validator and the packer cannot drift apart. Imported lazily:
    ROOT is only resolved once a command needs it."""
    global _tatpkg_mod
    if _tatpkg_mod is None:
        candidates = [p("tools"), p("backend", "tools")]
        for tools in candidates:
            if os.path.isfile(os.path.join(tools, "tatpkg.py")):
                if tools not in sys.path:
                    sys.path.insert(0, tools)
                import tatpkg
                _tatpkg_mod = tatpkg
                return _tatpkg_mod
        raise FileNotFoundError(f"tatpkg.py not found under {candidates}")
    return _tatpkg_mod


def validate_package(a):
    path = a["path"]
    # A relative path means "under the project" (build/<id>.tat is where mktat writes),
    # not under the agent's cwd - which need not be the project at all.
    if not os.path.isabs(path):
        path = os.path.join(PROJECT, path)
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        return {"error": f"cannot read {path}: {e}"}
    if len(data) < 96 or data[:7] != b"TATPKG\x00":
        return {"error": "not a .tat package (bad magic)"}

    v = _tatpkg().parse(data, api=api_constants())
    out = {
        "path": path.replace("\\", "/"), "ok": v["ok"], "errors": list(v["errors"]),
        "kind": v["kind"], "id": v["id"], "name": v["name"], "author": v["author"],
        "version": v["version"], "accent_rgb": v["accent_rgb"], "bytes": v["bytes"],
        "api": v["api"], "icon": v["icon"], "sections": v["sections"],
        "checks": v["checks"],
    }

    # The SIG section: presence is a fact of the file, validity is checked against the
    # keys this build trusts (the official table, plus GYROTRON_TAT_PUBKEYS for local
    # keys). A present-but-broken signature fails the whole verdict - that is the one
    # damage a validator exists to catch.
    state, detail = _tatpkg().verify_signature(data)
    if v["signature"]["present"]:
        out["signature"] = {"present": True, "key_id": v["signature"].get("key_id"),
                            "valid": state == "valid", "detail": detail}
        if state != "valid":
            out["ok"] = False
            out["errors"].append(f"signature: {detail}")
    else:
        out["signature"] = {"present": False}
    return out


def _tatlink():
    """The link client - sdk/tools/tatlink.py in the exported SDK, tools/tatlink.py in
    the firmware tree. Imported lazily: ROOT is only resolved once a command needs it."""
    tools = p("tools")
    if os.path.isfile(os.path.join(tools, "tatlink.py")) and tools not in sys.path:
        sys.path.insert(0, tools)
    import tatlink
    return tatlink


def _watch_diagnostics():
    """Best-effort facts for install failures: which serial ports exist (a watch on USB
    shows up as one - when pyserial is installed, which it need not be)."""
    diag = {}
    try:
        from serial.tools.list_ports import comports
        ports = [p.device for p in comports()]
        diag["serial_ports"] = ports or []
        diag["serial_note"] = ("a connected watch shows up as a COM port; an empty list "
                               "usually means the cable, not the package")
    except ImportError:
        diag["serial_ports"] = None
        diag["serial_note"] = "pyserial not installed in this Python - ports unknown"
    except Exception as e:   # a driver oddity must not sink the install attempt
        diag["serial_ports"] = None
        diag["serial_note"] = f"port listing failed: {e!r}"
    return diag


def install_to_watch(a):
    path = a["path"]
    if not os.path.isabs(path):
        path = os.path.join(PROJECT, path)
    if not os.path.isfile(path):
        return {"error": f"no such file: {path}"}
    v = validate_package({"path": path})
    if not v.get("ok", False):
        return {"error": "package failed validation; fix before installing", "validation": v}

    # The manager's Library.Install over the raw link: the package lands as
    # Games/<id>.tat and the launcher's storage-generation check picks it up on the
    # next home screen - no rescan or reboot needed.
    tatlink = _tatlink()
    remote = f"Games/{v['id']}.tat"
    data = open(path, "rb").read()
    try:
        ports = [a["port"]] if a.get("port") else tatlink.find_watch()
    except Exception as e:
        return {"ok": False, "error": f"no serial ports: {e!r}", "diagnostics": _watch_diagnostics()}
    last = "no watch found"
    for port in ports:
        try:
            w = tatlink.Watch(port)
        except Exception as e:
            last = f"{port}: {e}"
            continue
        try:
            hello = w.hello()
            wmaj, wmin = hello["api"]
            if v["api"]["major"] != wmaj or v["api"]["minor"] > wmin:
                w.close()
                return {"ok": False,
                        "error": (f"package needs game API {v['api']['major']}.{v['api']['minor']}; "
                                  f"this watch has {wmaj}.{wmin} (firmware {hello['firmware']})")}
            try:
                w.fs_mkdir("Games")
            except RuntimeError:
                pass   # the folder exists on every flashed watch; the firmware says so
            try:
                w.fs_delete(remote)
            except RuntimeError:
                pass   # a fresh install, nothing to replace
            w.fs_put(remote, data)
            stored = [e for e in w.fs_list("Games") if e["name"].lower() == f"{v['id']}.tat".lower()]
            w.close()
            if not stored:
                return {"ok": False, "error": f"{remote} is not on the watch after the install"}
            if stored[0]["size"] != len(data):
                return {"ok": False, "error": (f"{remote} is {stored[0]['size']} bytes on the "
                                               f"watch, expected {len(data)}")}
            return {"ok": True, "via": f"usb:{port}", "stored": remote,
                    "bytes": stored[0]["size"], "firmware": hello["firmware"]}
        except Exception as e:
            last = f"{port}: {e}"
            try:
                w.close()
            except Exception:
                pass
    diag = _watch_diagnostics()
    out = {"ok": False, "error": last, "hint": ("Install failed. Is the watch connected over "
                                               "USB and not mid-something? Try again, or check "
                                               "with `tatlink.py --ls`.")}
    if diag.get("serial_ports") == []:
        out["hint"] += (" No serial ports at all - check the cable and whether the "
                        "watch is awake.")
    out["diagnostics"] = diag
    return out


def uninstall_game(a):
    """The reverse of install_to_watch: delete Games/<id>.tat over the link. The launcher's
    storage-generation check drops the game from the carousel on the next home screen, the
    same way an install adds one - no rescan or reboot needed. Factory games live inside the
    firmware, not in /data/Games, so they are not uninstallable from here."""
    game_id = a["game_id"]
    remote = f"Games/{game_id}.tat"
    tatlink = _tatlink()
    try:
        ports = [a["port"]] if a.get("port") else tatlink.find_watch()
    except Exception as e:
        return {"ok": False, "error": f"no serial ports: {e!r}", "diagnostics": _watch_diagnostics()}
    last = "no watch found"
    for port in ports:
        try:
            w = tatlink.Watch(port)
        except Exception as e:
            last = f"{port}: {e}"
            continue
        try:
            stored = [e["name"] for e in w.fs_list("Games")
                      if e["name"].lower() == f"{game_id}.tat".lower()]
            if not stored:
                names = sorted(e["name"] for e in w.fs_list("Games"))
                w.close()
                return {"ok": False, "error": f"{remote} is not on the watch", "games": names}
            w.fs_delete(remote)
            left = [e for e in w.fs_list("Games")
                    if e["name"].lower() == f"{game_id}.tat".lower()]
            w.close()
            if left:
                return {"ok": False, "error": f"{remote} is still on the watch after the delete"}
            return {"ok": True, "via": f"usb:{port}", "removed": remote}
        except Exception as e:
            last = f"{port}: {e}"
            try:
                w.close()
            except Exception:
                pass
    diag = _watch_diagnostics()
    out = {"ok": False, "error": last, "hint": ("Uninstall failed. Is the watch connected over "
                                                "USB and not mid-something? Try again, or check "
                                                "with `tatlink.py --ls`.")}
    if diag.get("serial_ports") == []:
        out["hint"] += (" No serial ports at all - check the cable and whether the "
                        "watch is awake.")
    out["diagnostics"] = diag
    return out


def hw_debug(*args, timeout=120):
    r = py(p("tools", "hw_debug.py"), *args, timeout=timeout)
    return {"ok": r["returncode"] == 0, "stdout": r["stdout"], "stderr": r["stderr"]}


def get_log(a):
    return hw_debug(*(["--port", a["port"]] if a.get("port") else []), "--log")


def watch_control(a):
    """Everything between install and read-log goes through hw_debug.py - one driver for
    the real watch, not a second one here. It runs rescan, launch, shot, script, reboot."""
    args = []
    if a.get("rescan"):
        args.append("--rescan")
    if a.get("game"):
        args += ["--game", a["game"]]
    if a.get("shot"):
        args += ["--shot", a["shot"]]
    if a.get("script"):
        args += ["--script", a["script"]]
    if a.get("reboot"):
        args.append("--reboot")
    if a.get("serial") is not None:
        # The panic catcher: one input, then raw UART (log lines, backtraces).
        args += ["--serial", a["serial"], "--seconds", str(a.get("seconds", 20))]
    if not args:
        return {"error": "nothing to do: give rescan, game, script, shot, reboot or serial"}
    return hw_debug(*(["--port", a["port"]] if a.get("port") else []), *args, timeout=300)


def constraints_text():
    """The platform's hard rules, digested for an agent - printed by `cli.py constraints`.
    The export-list placeholder is filled from the loader's export table at read time:
    the one list here that grows as games need more."""
    text = tatref.CONSTRAINTS_MD
    exp = export_list()
    # A missing exports.c must not leave the placeholder in front of an agent.
    text = text.replace("__EXPORT_LIST__",
                        ", ".join(exp) if exp else
                        "the float maths, the string/memory functions, snprintf, abs/labs")
    return text


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()
