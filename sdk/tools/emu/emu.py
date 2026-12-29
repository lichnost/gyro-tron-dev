#!/usr/bin/env python3
"""Run a Gyro-Tron game on a PC.

    python tools/emu/emu.py play echo                 a window: play it
    python tools/emu/emu.py shot echo "wait 1; tap 233 233; wait 2; shot a.png"
                                                      no window: drive it from a script

The game is built, with the console's own canvas, font, menus and game API around it, into
a library (see emu_core.cpp), and this drives that library a frame at a time. `play` opens
a round window the size of the watch's screen; `shot` runs a script at exactly sixty frames
a second of its own time, so the same script gives the same pictures every time, which is
what makes it usable for testing.

In the window:
    mouse                  your finger; the tilt pad below the screen - hold an arrow to
                           tip or turn the pendant, tap the middle to level it again
    left / right           turn the watch like a wheel (hold shift for a finer touch)
    up / down              tip the top toward you (glass to the ground) / back upright
    A / D                  look around the vertical axis: what a scope game sees as aiming
    F                      lay the watch flat / hold it upright (a window starts flat, on
                           the table)
    space or B             the PWR button     H       the BOOT button: home, which
                                                         for a game is the end of it
    Esc                    quit
    P                      save a picture to build/emu/

A script is steps separated by ; or newlines:
    wait <seconds>         run that long
    tap <x> <y>            a finger down and up (screen pixels, 466 x 466)
    touch <x> <y> / release      a finger down and held / let go
    swipe <x0> <y0> <x1> <y1> [seconds]
    tilt <ax> <ay> <az>    gravity as the game sees it, in g (+x right, +y down, +z out of the glass)
    turn <degrees>         the watch upright, turned like a wheel (right is positive)
    pitch <degrees>        ... and tipped, top toward you positive - the glass tips to
                           face the ground and the back cover to the sky, so a look
                           game's view reads UP
    yaw <degrees>          ... and turned about the vertical, looking around - right is
                           positive, the view azimuth rises; gravity does not move, but the
                           gyro does (a jump is one frame of fast turning)
    button a|b [seconds]   BOOT or PWR, clicked or held
    shot <file.png>        save the screen
    sheet <file.png>       save every `shot` so far tiled into one picture
    wait_pixel <x> <y> <#hex> [tol] [seconds]
                           run frames until that pixel is within tol of the color -
                           scripts keyed to what is on screen instead of to one seed's
                           timings, which hardcoded waits cannot be
    wait_log "<regex>" [seconds]
                           run frames until the game has logged a matching line (its own
                           T->log output; also works with --quiet)
    expect_log "<regex>" [seconds]
                           the assertion form: the line must arrive within the limit and
                           everything up to it is consumed, so the next expect_log
                           asserts what came after - a scenario checks state in order
    dbg "<command>"        a fixture command to the game through its tat_dbg hook
                           (what each command does is the game's brief's to say); fails
                           the script if the game ships no hook
"""
import argparse
import ctypes
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def _find_root():
    """The firmware tree built against. GYROTRON_ROOT wins, then the tree above the
    working directory; only when the caller is outside any tree does this emulator's
    own clone serve. The marker is the same one toolkit.py uses. A copy of this file
    inside the dev plugin must not pin ROOT to the plugin's directory - the tree the
    script runs in owns games/<id> and build/, and a relative shot path from the
    script belongs there, not beside the plugin."""
    root = os.environ.get("GYROTRON_ROOT")
    if root and os.path.isfile(os.path.join(root, "tools", "mktat.py")):
        return os.path.abspath(root)
    d = os.getcwd()
    for _ in range(8):
        if os.path.isfile(os.path.join(d, "tools", "mktat.py")) and \
           os.path.isfile(os.path.join(d, "components", "tat_api", "include", "tat", "tat_api.h")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return os.path.abspath(os.path.join(HERE, "..", ".."))


ROOT = _find_root()


def _find_project(root):
    """Where the games and the build land. GYROTRON_PROJECT wins, then the nearest
    gyrotron.toml above the working directory, then - inside the firmware tree - the
    tree itself; outside any tree the working directory is the project. The tree the
    console's sources come from is never pinned as the workspace of a foreign
    repository: objects, saves and screenshots belong beside the game being run."""
    proj = os.environ.get("GYROTRON_PROJECT")
    if proj:
        return os.path.abspath(proj)
    d = os.getcwd()
    for _ in range(8):
        if os.path.isfile(os.path.join(d, "gyrotron.toml")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    cwd = os.getcwd()
    if cwd.upper().startswith(root.upper()):
        return root
    return cwd


PROJECT = _find_project(ROOT)
OUT = os.path.join(PROJECT, "build", "emu")


def games_dir():
    """The project's games folder, as the project marker names it (`games = "."` is a
    repository that keeps its game folders at its root); `games` without a marker."""
    import re
    name = "games"
    try:
        with open(os.path.join(PROJECT, "gyrotron.toml"), encoding="utf-8") as f:
            m = re.search(r'^\s*games\s*=\s*"([^"]+)"', f.read(), re.M)
        if m:
            name = m.group(1)
    except OSError:
        pass
    return os.path.normpath(os.path.join(PROJECT, name))
SCREEN = 466
BTN_A = 1   # BOOT: home, from any app
BTN_B = 2   # PWR
BUTTONS = {"a": BTN_A, "b": BTN_B}
# The steering keys' reach, in degrees a second of holding: a turn of the wheel, and
# the finer touch Shift gives it.
STEER_RATE, FINE_RATE = 90.0, 25.0


def rel(path):
    """A printed path, relative to the project - where the person running this works."""
    return os.path.relpath(path, PROJECT)

# The console's sources that a game stands on, compiled unchanged.
CONSOLE_SOURCES = [
    "components/tat_api/blob_save.c",
    "components/tat_api/tat_host.cpp",
    "components/engine/canvas.cpp",
    "components/engine/font5x7.cpp",
    "components/engine/polar.cpp",
    "components/engine/gfx.cpp",
    "components/engine/store.cpp",
    "components/engine/calib_fit.cpp",
    "components/engine/autocal.cpp",
    "components/wc_console/banner.cpp",
    "components/wc_console/pause_menu.cpp",
    "components/wc_console/power_menu.cpp",
    "components/lodepng/lodepng.cpp",
]
# The console's own screens, which are not games: `emu.py play @boot`. Each screen
# compiles alongside just the console sources it stands on; @home adds the launcher
# and the code-drawn icons it hangs the carousel on; @update is the firmware-update
# screen with its pull-OTA client faked (EMU_OTA, EMU_USB - see emu_core.cpp); @store
# is the game store with its catalog fetcher faked (EMU_STORE - a local folder with
# index-watch.json and the packages, see emu_core.cpp); @cal is Settings > CALIBRATE
# straight up, for scripted runs with EMU_ACC_* faults injected.
SCREENS = {"@boot": "EMU_SCREEN_BOOT", "@power": "EMU_SCREEN_POWER", "@hold": "EMU_SCREEN_HOLD",
           "@home": "EMU_SCREEN_HOME", "@update": "EMU_SCREEN_UPDATE", "@store": "EMU_SCREEN_STORE",
           "@cal": "EMU_SCREEN_CAL"}
SCREEN_SOURCES = {
    "default": [
        "components/wc_console/boot_anim.cpp",
        "components/wc_console/power_menu.cpp",
    ],
    "@home": [
        "components/wc_console/launcher.cpp",
        "components/wc_console/icons.cpp",
    ],
    "@update": [
        "components/wc_console/update_app.cpp",
        "components/wc_console/wifi_setup.cpp",
    ],
    "@store": [
        "components/wc_console/store_app.cpp",
        "components/wc_console/store_index.cpp",
        "components/wc_console/wifi_setup.cpp",
        "components/wc_console/scroll_list.cpp",
    ],
    "@cal": [
        "components/wc_console/calibrate_app.cpp",
        "components/wc_console/tiltcal_store.cpp",
    ],
}
# A screen added by another tool is registered here with what its sources need beside the
# emulator's own: include folders ahead of INCLUDES (stubs that stand in for a component's
# header), preprocessor symbols with values (a path, a version), the files that are not
# ours to warn on, what else dates a build of it, and `before_begin` - called with the
# loaded library just before the console starts, for what only that screen knows (its
# carousel's contents). Nothing under tools/emu names a screen in it; tools/web/console.py
# registers @console - the whole console, which stands on files the emulator does not carry.
SCREEN_EXTRA = {}
INCLUDES = [
    "tools/emu/stubs",
    "components/engine/include",
    "components/tat_api/include",
    "components/wc_console/include",
    "components/audio/include",
    "components/lodepng",
    "components/board/include",
    "components/storage/include",
    "components/net/include",
    "components/loader/include",
]

# Warnings are errors in what we own: the console's own sources (the vendored PNG
# decoder excepted) and a game's own sources. Vendored code is exempt, two ways: a
# ported game tells by its forced prelude (include/cd_preload.h remaps libc), and a
# vendored core dropped into a subfolder carries its provenance README.md beside its
# code. Their warnings are not ours to fix.
VENDORED_SOURCES = ["components/lodepng/lodepng.cpp"]


def strict_sources(sources, game_dir, game_sources, vendored_game):
    exempt = set(VENDORED_SOURCES)
    if game_dir:
        for src in game_sources:
            d = os.path.dirname(src)
            if d != game_dir and os.path.isfile(os.path.join(d, "README.md")):
                exempt.add(src)
    if vendored_game:
        exempt.update(game_sources)
    return set(sources) - exempt


# ---------------------------------------------------------------------------- building

def find_msvc():
    """cl.exe and the environment it needs, without a developer prompt."""
    hits = sorted(glob.glob(r"C:\Program Files*\Microsoft Visual Studio\*\*\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe"))
    if not hits:
        return None
    cl = hits[-1]
    msvc = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(cl))))
    kits = r"C:\Program Files (x86)\Windows Kits\10"
    inc = sorted(glob.glob(os.path.join(kits, "Include", "*")))[-1]
    lib = sorted(glob.glob(os.path.join(kits, "Lib", "*")))[-1]
    env = dict(os.environ)
    env["INCLUDE"] = ";".join([os.path.join(msvc, "include")] + [os.path.join(inc, d) for d in ("ucrt", "shared", "um")])
    env["LIB"] = ";".join([os.path.join(msvc, "lib", "x64"), os.path.join(lib, "ucrt", "x64"), os.path.join(lib, "um", "x64")])
    return cl, env


def find_gcc():
    """A gcc/g++ on PATH, or in the folders the setup script installs into (a freshly
    set up machine may not have picked the new PATH up yet). Same shape as the
    xtensa locator: key on the compiler file itself, not on the folder's name."""
    cxx = shutil.which("g++") or shutil.which("clang++")
    cc = shutil.which("gcc") or shutil.which("clang")
    if cxx and cc:
        return cxx, cc
    roots = [r"C:\w64devkit", r"C:\MinGW", r"C:\WinLibs", r"C:\msys64"]
    home = os.path.expanduser("~")
    roots += [os.path.join(home, d) for d in ("w64devkit", "MinGW", "WinLibs")]
    roots += glob.glob(r"C:\w64devkit*") + glob.glob(os.path.join(home, "w64devkit*"))
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, files in os.walk(root):
            if os.path.basename(dirpath) in ("bin", "x64"):
                names = set(os.listdir(dirpath))
                gxx = next((os.path.join(dirpath, n) for n in sorted(names) if n.startswith(("g++.exe", "clang++.exe"))), None)
                gcc = next((os.path.join(dirpath, n) for n in sorted(names) if n.startswith(("gcc.exe", "clang.exe"))), None)
                if gxx and gcc:
                    return gxx, gcc
            if dirpath.count(os.sep) - root.count(os.sep) > 4:
                dirnames[:] = []
    return (None, None)


def library_path(game, defines=()):
    ext = ".dll" if os.name == "nt" else ".dylib" if sys.platform == "darwin" else ".so"
    # A build with test switches is a different library: it must not be mistaken for
    # the game. So is an instrumented one (EMU_COVERAGE=1).
    cov = "+cov" if os.environ.get("EMU_COVERAGE") not in (None, "", "0") else ""
    return os.path.join(OUT, game, game + cov + "".join("+" + d for d in defines) + ext)


def resolve_sources(game):
    """What a build of `game` compiles: (sources, defines, game_dir, game_sources, base).
    The console's own sources and the emulator's core around the game's - or, for a
    console screen, around the screen's. tools/web/build.py builds the same list for
    the browser, so what a visitor plays is what the PC runs."""
    defines = []
    game_dir = None
    base = None
    if game in SCREENS:
        defines.append(SCREENS[game])
        defines += list(SCREEN_EXTRA.get(game, {}).get("defines", []))
        game_sources = [os.path.join(ROOT, s) for s in SCREEN_SOURCES.get(game, SCREEN_SOURCES["default"])]
    else:
        game_dir = os.path.join(games_dir(), game)
        if not os.path.isdir(game_dir):
            sys.exit(f"no such game: games/{game} (or one of {', '.join(SCREENS)})")
        # Recursive, matching tools/mktat.py: a game may keep sources in subfolders
        # (e.g. a vendored emulator core under games/<id>/).
        game_sources = sorted(glob.glob(os.path.join(game_dir, "**", "*.c"), recursive=True))
        if not game_sources:
            # A typed package (game.json with a "type") carries no sources of its own:
            # its code is the kit's template game's, and the rest arrives as assets
            # (see Console below). The kit is the SDK's business, not the project's.
            with open(os.path.join(game_dir, "game.json")) as f:
                base = json.load(f).get("template")
            if not base:
                sys.exit(f"no .c files in games/{game} and no \"template\" in game.json")
            game_sources = sorted(glob.glob(os.path.join(ROOT, "games", base, "**", "*.c"), recursive=True))
            if not game_sources:
                sys.exit(f"template game games/{base} has no .c files")
    sources = [os.path.join(ROOT, s) for s in CONSOLE_SOURCES] + [os.path.join(HERE, "emu_core.cpp"),
                                                                 os.path.join(HERE, "emu_assets.c")] + game_sources
    # A screen's own list can repeat a console source (the power menu is both), and
    # the gcc objects are named by basename: one file, one object, or the link sees
    # the same definitions twice. (MSVC overwrites the duplicate object silently,
    # which is why only gcc builds ever tripped over this.)
    seen = set()
    sources = [s for s in sources if not (s in seen or seen.add(s))]
    return sources, defines, game_dir, game_sources, base


def build(game, force=False, verbose=False, extra_defines=()):
    sources, screen_defines, game_dir, game_sources, base = resolve_sources(game)
    defines = list(extra_defines) + screen_defines
    lib = library_path(game, extra_defines)
    # A game's own headers (vendored shim, engine) change its binary just as much as its
    # sources do - editing one used to leave a stale DLL that only a touch of a .c exposed.
    headers = glob.glob(os.path.join(ROOT, "components", "*", "include", "**", "*.h"), recursive=True)
    for d in filter(None, [game_dir, os.path.join(ROOT, "games", base) if base else None]):
        headers += glob.glob(os.path.join(d, "**", "*.h"), recursive=True)
    extra = SCREEN_EXTRA.get(game, {})
    newest = max(os.path.getmtime(p) for p in sources + headers + extra.get("depends", []) + [os.path.abspath(__file__)])
    if not force and os.path.exists(lib) and os.path.getmtime(lib) >= newest:
        return lib

    work = os.path.join(OUT, game)
    os.makedirs(work, exist_ok=True)
    incs = [os.path.join(ROOT, i) for i in list(extra.get("includes", [])) + INCLUDES]
    # A game may ship its own include tree (vendored engine, shim headers) - angle-bracket
    # includes such as <SDL.h> need it on the path; quoted ones resolve on their own.
    game_inc = os.path.join(game_dir, "include") if game_dir else None
    if game_inc and os.path.isdir(game_inc):
        incs.append(game_inc)
    # EMU_GCC=1 skips the MSVC build on Windows: the coverage run needs gcc's
    # --coverage, which only the gcc/clang path below produces.
    msvc = None if os.environ.get("EMU_GCC") not in (None, "", "0") else (find_msvc() if os.name == "nt" else None)
    # A game's forced prelude (include/cd_preload.h) remaps libc names the watch does
    # not export; the emulator applies it too, so both builds share one source.
    preload = os.path.join(game_inc, "cd_preload.h") if game_inc else ""
    forced = ["/FI" + preload] if game_inc and os.path.isfile(preload) else []
    vendored_game = bool(forced)
    strict = strict_sources(sources, game_dir, set(game_sources), vendored_game)
    strict -= {os.path.join(ROOT, s) for s in extra.get("vendored", [])}
    # Every game's build force-includes the fixture-hook export prelude (a define, so
    # a game without the hook is untouched): the driver finds tat_dbg by name, and
    # MSVC exports only annotated symbols.
    forced = ["/FI" + os.path.join(HERE, "stubs", "tat_dbg_export.h")] + forced
    gcc_forced = ["-include", os.path.join(HERE, "stubs", "tat_dbg_export.h")] + \
        (["-include", preload] if game_inc and os.path.isfile(preload) else [])
    t0 = time.time()
    if msvc:
        cl, env = msvc
        common = [cl, "/nologo", "/c", "/O2", "/MD", "/W3", "/wd4100", "/wd4996", "/wd4244", "/wd4305", "/wd4267", "/wd4018",
                  "/wd4146", "/D_USE_MATH_DEFINES", "/D_CRT_SECURE_NO_WARNINGS", "/utf-8", "/Fo" + work + os.sep]
        common += ["/I" + i for i in incs] + ["/D" + d for d in defines]
        # C and C++ in two goes: MSVC will not be told a standard for both at once.
        # The game's own C gets the forced prelude as well - the console's does not:
        # the console uses the real heap and stdio, only the game's libc is remapped.
        game_c = [s for s in sources if s.endswith(".c") and s in game_sources]
        console_c = [s for s in sources if s.endswith(".c") and s not in game_c]
        cpp_files = [s for s in sources if not s.endswith(".c")]
        # Warnings are errors in what we own (strict_warnings); vendored code warns.
        def with_wx(files):
            return ([cl, "/nologo", "/c", "/O2", "/MD", "/W3", "/WX", "/wd4100", "/wd4996", "/wd4244", "/wd4305",
                     "/wd4267", "/wd4018", "/wd4146", "/D_USE_MATH_DEFINES", "/D_CRT_SECURE_NO_WARNINGS", "/utf-8",
                     "/Fo" + work + os.sep] + ["/I" + i for i in incs] + ["/D" + d for d in defines] + files)
        def plain(files):
            return common + files
        def msvc_for(files):
            return with_wx if all(s in strict for s in files) else plain
        # errors='replace': on a non-English Windows cl.exe emits locale-encoded
        # diagnostics that would kill the output reader mid-build.
        r = subprocess.run(msvc_for(console_c)(["/std:c17"] + console_c), env=env, capture_output=True, text=True,
                           errors="replace")
        if r.returncode == 0 and game_c:
            r = subprocess.run(msvc_for(game_c)(forced + ["/std:c17"] + game_c), env=env, capture_output=True, text=True,
                               errors="replace")
        if r.returncode == 0:
            r = subprocess.run(msvc_for(cpp_files)(["/std:c++20", "/EHsc"] + cpp_files), env=env,
                               capture_output=True, text=True, errors="replace")
        if r.returncode == 0:
            objs = [os.path.join(work, os.path.splitext(os.path.basename(s))[0] + ".obj") for s in sources]
            # The map is what turns a crash address into a function - tools/emu/sym.py
            # resolves it; regenerate it with every link so it never goes stale.
            r = subprocess.run([cl, "/nologo", "/LD", "/MD", "/Fe" + lib] + objs +
                               ["/link", "/MAP", "/MAPINFO:EXPORTS"],
                               env=env, capture_output=True, text=True, cwd=work, errors="replace")
    else:
        cxx, cc = find_gcc()
        if not cxx or not cc:
            sys.exit("no C++ compiler found: install gcc or clang (or the MSVC build tools on Windows)")
        # EMU_COVERAGE=1 instruments the build for the coverage run: same line table
        # at -O1, which halves the run time for the same line numbers, and gcov data
        # written beside the objects (tests/coverage.* points gcovr there).
        cov = ["--coverage"] if os.environ.get("EMU_COVERAGE") not in (None, "", "0") else []
        opt = ["-O1"] if cov else ["-O2"]
        objs = []
        for s in sources:
            o = os.path.join(work, os.path.basename(s) + ".o")
            is_c = s.endswith(".c")
            # Warnings are errors in what we own; vendored code warns (and only there).
            warn = ["-Werror", "-Wall", "-Wextra", "-Wno-unused-parameter"] \
                if s in strict else ["-w"]
            cmd = [cc if is_c else cxx, "-c", *opt, "-fPIC", "-std=gnu17" if is_c else "-std=gnu++20"] \
                + cov + warn + ["-o", o, s]
            cmd += ["-I" + i for i in incs] + ["-D" + d for d in defines]
            if s in game_sources:
                cmd += gcc_forced
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
            if r.returncode:
                sys.exit(r.stdout + r.stderr)
            objs.append(o)
        # The runtime statically, Windows only: a gcc-built DLL draws its mingw runtime
        # DLLs from whichever mingw64 is first on PATH, and a mismatch is a load failure,
        # not a build result (the same reason tests/run.* link theirs statically). On ELF
        # -static cannot join -shared at all - crtbeginT.o is not position-independent -
        # so the flag stays out of the Linux link.
        win_static = ["-static"] if os.name == "nt" else []
        r = subprocess.run([cxx, "-shared", *cov, *win_static,
                            "-o", lib, "-Wl,-Map," + lib + ".map"] + objs + ["-lm"],
                           capture_output=True, text=True, errors="replace")
    if r.returncode:
        # The compiler names every file as it goes; only what went wrong is worth reading.
        lines = [l for l in (r.stdout + r.stderr).splitlines() if "error" in l.lower() or "unresolved" in l.lower()]
        sys.exit("\n".join(lines[:40]) or (r.stdout + r.stderr))
    if verbose:
        print(f"built {rel(lib)} in {time.time() - t0:.1f} s")
    return lib


def load_tat(path):
    """Load a package the way the watch does: the real components/loader/loader.c, compiled
    for the PC against loadstubs/ (no MMU, no cache, no PSRAM - the probe never executes the
    code it loads). play and shot link a game straight in and never open a .tat, which is
    how a package the watch refused got shipped: the reason only existed inside loader.c.
    Needs gcc or clang - loader.c is GNU C, MSVC will not take its packed structs."""
    cc = shutil.which("gcc") or shutil.which("clang")
    if not cc:
        sys.exit("no gcc or clang found: the loader probe needs one to compile loader.c")
    sources = [os.path.join(ROOT, "components", "loader", "loader.c"),
               os.path.join(ROOT, "components", "loader", "exports.c"),
               os.path.join(ROOT, "components", "loader", "sig.c"),
               os.path.join(ROOT, "components", "loader", "keys.c"),
               os.path.join(HERE, "loader_probe.c")]
    watched = sources + glob.glob(os.path.join(ROOT, "components", "**", "*.h"), recursive=True) \
        + glob.glob(os.path.join(HERE, "loadstubs", "**", "*.h"), recursive=True)
    exe = os.path.join(OUT, "loader-probe", "loader_probe" + (".exe" if os.name == "nt" else ""))
    if not os.path.exists(exe) or os.path.getmtime(exe) < max(os.path.getmtime(p) for p in watched):
        os.makedirs(os.path.dirname(exe), exist_ok=True)
        incs = ["-I" + os.path.join(HERE, "loadstubs"),
                "-I" + os.path.join(ROOT, "components", "loader", "include"),
                "-I" + os.path.join(ROOT, "components", "tat_api", "include"),
                "-I" + os.path.join(ROOT, "components", "loader")]
        r = subprocess.run([cc, "-O2", "-o", exe] + incs + sources, capture_output=True,
                           text=True, errors="replace")
        if r.returncode:
            sys.exit(r.stdout + r.stderr)
    r = subprocess.run([exe, path])
    return r.returncode


def pack_hook(kind):
    """The kit's packer module for a typed package: kits/<type>/tools/pack.py, found in
    the SDK the emulator is built against. The kit owns the format; the base tools know
    only the module."""
    pack_py = os.path.join(ROOT, "kits", kind, "tools", "pack.py")
    if not os.path.isfile(pack_py):
        sys.exit(f"no packer for type {kind!r} under kits/")
    if os.path.dirname(pack_py) not in sys.path:
        sys.path.insert(0, os.path.dirname(pack_py))
    import pack
    return pack


# ---------------------------------------------------------------------------- the console

class Console:
    """One game, running. step() is a frame; frame() is what is on the screen."""

    _runs = 0

    def __init__(self, game, seed=0, quiet=False, fresh=False, verbose=False, defines=(), assets=(), audit=False,
                 save_dir=None):
        self.game = game
        lib = build(game, verbose=verbose, extra_defines=tuple(defines))
        # Loaded from a copy, so that the next build can replace the library while a window
        # still has the last one open.
        Console._runs += 1   # a second console in one process cannot overwrite a library still loaded
        self._copy = os.path.join(OUT, game, f"run-{os.getpid()}-{Console._runs}{os.path.splitext(lib)[1]}")
        shutil.copyfile(lib, self._copy)
        self.lib = ctypes.CDLL(self._copy)
        L = self.lib
        # The incremental-equals-full audit (--diff-audit / EMU_DIFF_AUDIT): every
        # presented frame is held against what the watch's diff presenter would send.
        self.audit = audit
        if audit:
            L.emu_diff_audit(1)
            L.emu_audit_take.argtypes = [ctypes.c_char_p, ctypes.c_int]
            L.emu_audit_take.restype = ctypes.c_int
            L.emu_audit_images.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        L.emu_add_asset.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int]
        L.emu_options.argtypes = [ctypes.c_char_p, ctypes.c_uint, ctypes.c_int]
        L.emu_input.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint] + [ctypes.c_float] * 10
        L.emu_step.argtypes = [ctypes.c_float]
        L.emu_overlay.argtypes = [ctypes.c_int]
        L.emu_state_save.argtypes = [ctypes.c_char_p, ctypes.c_uint]
        L.emu_state_save.restype = ctypes.c_int
        L.emu_state_load.argtypes = [ctypes.c_char_p, ctypes.c_uint]
        L.emu_state_load.restype = ctypes.c_bool
        L.emu_log_take.argtypes = [ctypes.c_char_p, ctypes.c_int]
        L.emu_log_take.restype = ctypes.c_int
        # The game's fixture hook, if it ships one (docs/reference/GAME_API.md, debug
        # hooks): the `dbg` script word calls it, the firmware never does.
        try:
            self.dbg = L.tat_dbg
            self.dbg.argtypes = [ctypes.c_char_p]
        except AttributeError:
            self.dbg = None
        L.emu_frame.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
        L.emu_game_name.restype = ctypes.c_char_p
        # The game's own PCM render piles up in the library until taken (see emu_core.cpp).
        L.emu_audio_take.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.c_int]
        L.emu_audio_take.restype = ctypes.c_int
        L.emu_audio_rate.restype = ctypes.c_int

        # save_dir moves where the save files live (the scenario runner keeps every
        # scenario's saves in its own run directory, so a scenario never plays against
        # the scores a hand-run left behind).
        save = os.path.join(save_dir or os.path.join(OUT, game), "save.txt")
        if fresh and os.path.exists(save):
            os.remove(save)
        L.emu_options(save.encode(), seed, 1 if quiet else 0)
        # A console screen has no game folder; its meta stays empty.
        game_dir = None if game in SCREENS else os.path.join(games_dir(), game)
        game_json = os.path.join(game_dir, "game.json") if game_dir else ""
        meta = json.load(open(game_json)) if os.path.exists(game_json) else {}
        self._assets = []   # kept alive: the library holds pointers into them
        overrides = dict(assets)   # name -> path: stand-in files for the packaged ones
        for path in sorted(glob.glob(os.path.join(game_dir or "", "assets", "*"))):
            name = os.path.basename(path)
            if name in overrides:
                path = overrides.pop(name)
            data = open(path, "rb").read()
            self._assets.append(data)
            L.emu_add_asset(name.encode(), data, len(data))
        for name, path in overrides.items():   # files the game dir does not carry at all
            data = open(path, "rb").read()
            self._assets.append(data)
            L.emu_add_asset(name.encode(), data, len(data))
        # A typed package keeps what it packages out of its folder - the kit's packer
        # fetches and caches it under the project's build/ (gitignored). The kit names the files the
        # template's code asks for; this base tool never does. --asset <name>=... still
        # wins, for probing other files.
        if meta.get("type"):
            hook = pack_hook(meta["type"])
            for name, path in hook.extra_assets(game_dir):
                if any(n == name for n, _ in assets):
                    continue
                if not os.path.exists(path):
                    sys.exit(f"{game}: {name} is not cached - run the {meta['type']} kit's "
                             f"packer for it first (or pass --asset {name}=<path>)")
                data = open(path, "rb").read()
                self._assets.append(data)
                L.emu_add_asset(name.encode(), data, len(data))
        # A registered screen's own last word before it starts.
        before = SCREEN_EXTRA.get(game, {}).get("before_begin")
        if before:
            before(L)
        if not L.emu_begin():
            sys.exit("the console would not start")
        self.name = L.emu_game_name().decode()
        self.touch = (False, 0, 0)
        self.held = 0
        self.turn = 0.0   # like a wheel: roll about the glass axis, what a game sees as turn
        self.pitch = 0.0  # top tipped toward you: the glass tips to face the ground
        self.yaw = 0.0    # turned about the world's vertical: what a game sees as looking around
        self.flat = False
        self.tilt = (0.0, 1.0, 0.0)   # upright, the way a watch is held to be turned like a wheel
        self._rot = None   # last orientation the gyro was derived from
        self._rot_last = (0.0, 0.0, 0.0)   # the frame rotation _gyro just derived, degrees
        # Fault injection: the synthetic sensor's own errors, so the calibration flow has
        # something to find. EMU_ACC_OFFSET=x,y,z (g), EMU_ACC_GAIN=x,y,z (what the part
        # reads for 1 g), EMU_GYRO_BIAS=x,y,z (deg/s) - comma-separated, applied to
        # everything the sensor reports, in the frame the firmware receives it.
        self.acc_off = Console._env3("EMU_ACC_OFFSET", 0.0)
        self.acc_gain = Console._env3("EMU_ACC_GAIN", 1.0)
        self.gyro_bias = Console._env3("EMU_GYRO_BIAS", 0.0)
        self._buf = ctypes.create_string_buffer(SCREEN * SCREEN * 3)
        self._lbuf = ctypes.create_string_buffer(1 << 16)
        self.log_lines = []   # every line the game has logged, drained by pump_log()
        self._log_shown = 0   # how many of them were already put on screen
        self.quiet = quiet
        self._abuf = (ctypes.c_int16 * 8192)()
        self.audio_rate = L.emu_audio_rate()
        self.audio = bytearray()   # every sample the game generated; a WAV at close()
        self.on_frame = None   # set to record: called after every stepped frame
        self.time = 0.0

    @staticmethod
    def _matmul(a, b):
        return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))

    def orientation(self, turn, pitch, yaw, flat):
        """The watch's orientation R (world -> body, 3x3). A vector fixed in the world reads
        in body axes as R @ v; with the watch held upright, world down is (0, 1, 0), which
        is where it starts. Yaw is about the world's vertical, so it never moves gravity -
        exactly like looking around on the spot - while turn (about the glass axis, the way
        the old pose() turned it) and pitch do. Lying flat is the same composition with the
        neutral pose tipped 90 degrees back."""
        t, p, y = map(math.radians, (turn, pitch + (90.0 if flat else 0.0), yaw))
        ct, st, cp, sp, cy, sy = math.cos(t), math.sin(t), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
        mz = ((ct, st, 0.0), (-st, ct, 0.0), (0.0, 0.0, 1.0))   # turn, left-handed about z, so gravity keeps the old pose() formula
        mx = ((1.0, 0.0, 0.0), (0.0, cp, -sp), (0.0, sp, cp))   # pitch, right-handed about x
        my = ((cy, 0.0, sy), (0.0, 1.0, 0.0), (-sy, 0.0, cy))   # yaw, right-handed about y
        return self._matmul(mz, self._matmul(mx, my))

    def pose(self, turn_deg=None, pitch_deg=None, flat=None):
        """Set the pose angles (degrees; None keeps the current one) and derive gravity."""
        if turn_deg is not None:
            self.turn = turn_deg
        if pitch_deg is not None:
            self.pitch = pitch_deg
        if flat is not None:
            self.flat = flat
        r = self.orientation(self.turn, self.pitch, self.yaw, self.flat)
        self.tilt = (r[0][1], r[1][1], r[2][1])   # R @ (0,1,0): world down in body axes

    def steer(self, keys, dt):
        """The steering keys, held for dt: left/right turn the watch like a wheel, up/down
        tip it, A/D look around the vertical - Shift, a finer touch. The pose follows at
        once, so step() derives the frame's turn from it. (Space and F are edges, not
        holds: the caller levels with turn = pitch = 0 and flips flat.) The browser
        build steers by the same rule (backend/landing/pose.js), and tools/web/
        check_pose.py holds the two to each other."""
        rate = (FINE_RATE if ("shift_l" in keys or "shift_r" in keys) else STEER_RATE) * dt
        if "left" in keys: self.turn -= rate
        if "right" in keys: self.turn += rate
        if "up" in keys: self.pitch += rate
        if "down" in keys: self.pitch -= rate
        if "a" in keys: self.yaw -= rate   # look left
        if "d" in keys: self.yaw += rate   # look right
        self.turn = max(-180.0, min(180.0, self.turn))
        self.pitch = max(-80.0, min(80.0, self.pitch))
        self.pose()

    def _rot_delta(self):
        """Body-frame rotation over the last frame, in degrees, straight from how the
        orientation moved - the exact integral a real gyro only approximates. A scripted
        jump (`turn 90`) is one frame of very fast turning whose integral is the angle,
        which is what a filter needs to land upright at the new pose. The sign matters:
        R here is world->body, so the body-frame rotation is the rotation vector of
        R_prev^T @ R_new, which is the negative of the one R_new @ R_prev^T hands over."""
        r = self.orientation(self.turn, self.pitch, self.yaw, self.flat)
        if self._rot is None:
            self._rot = r
            return (0.0, 0.0, 0.0)
        d = [[sum(r[i][k] * self._rot[j][k] for k in range(3)) for j in range(3)] for i in range(3)]
        angle = math.acos(max(-1.0, min(1.0, (d[0][0] + d[1][1] + d[2][2] - 1.0) / 2.0)))
        self._rot = r
        if angle < 1e-9:
            return (0.0, 0.0, 0.0)
        # the axis from the skew part: (D32-D23, D13-D31, D21-D12), all row-major indices
        x, y, z = d[2][1] - d[1][2], d[0][2] - d[2][0], d[1][0] - d[0][1]
        n = math.sqrt(x * x + y * y + z * z)
        if n < 1e-9:
            return (0.0, 0.0, 0.0)
        s = -math.degrees(angle) / n
        return (x * s, y * s, z * s)

    def _gyro(self, dt):
        """Body turn rate from how the orientation moved since the last frame, the way an
        IMU would report it - the exact frame rotation of _rot_delta() divided by dt. The
        rotation itself stays in _rot_last for step() to hand the engine alongside."""
        self._rot_last = self._rot_delta()
        x, y, z = self._rot_last
        if dt <= 0:
            return (0.0, 0.0, 0.0)
        return (x / dt, y / dt, z / dt)

    @staticmethod
    def _env3(name, default):
        v = os.environ.get(name)
        if not v:
            return (default, default, default)
        parts = [float(p) for p in v.split(",")]
        if len(parts) != 3:
            sys.exit(f"{name} wants three comma-separated numbers")
        return tuple(parts)

    # The synthetic chip's mount - the one the real board's hardware sessions recorded
    # (components/engine's guessAxMap is the same map): per screen axis, the board axis
    # it lives on and its sign. screen x = -board y, screen y = -board x, screen z =
    # board z - a reflection, det -1, as every real mount must be: the chip's frame is
    # right-handed, the screen's (+x right, +y down, +z out of the glass) is left-handed.
    # The firmware's axis map undoes exactly this on the way back, so games and the
    # calibration flow see the screen-frame pose math above through the real code path -
    # the emulator once fed screen axes straight in with an identity map forced over
    # them, and rolling it walked gravity the OPPOSITE way to the watch.
    MOUNT = ((1, -1.0), (0, -1.0), (2, 1.0))

    def step(self, dt=1 / 60):
        down, x, y = self.touch
        gx, gy, gz = self._gyro(dt)
        rxryrz = self._rot_last   # what _gyro just derived, in degrees over dt
        # Into board axes, where a sensor lives its errors: gain, offset and bias apply
        # to what the part reports, and the firmware receives board-frame samples. The
        # integrated rotation rides along through the same mount - a real part's
        # integrated output carries its own bias over the interval, so the bias joins
        # the integral here.
        a = [0.0, 0.0, 0.0]
        g = [0.0, 0.0, 0.0]
        r = [0.0, 0.0, 0.0]
        screen = (self.tilt[0], self.tilt[1], self.tilt[2], gx, gy, gz)
        for i, (b, s) in enumerate(self.MOUNT):
            # Gravity is a vector and takes the mount as it is. A rate is the handed
            # half of a rotation: across a reflection its components come out negated
            # (right-hand rule about each screen axis - top edge toward you is +x,
            # wheel right is -z), which is what the real part reports on this board,
            # measured: 90 deg of table turn integrates to -90 on z, a 41 deg tip to
            # +42 on x. applyPipeline then negates all three, so games read the world's
            # turn in front of the glass.
            a[b] = s * screen[i]
            g[b] = -s * screen[3 + i]
            r[b] = -s * rxryrz[i]
        ax = a[0] * self.acc_gain[0] + self.acc_off[0]
        ay = a[1] * self.acc_gain[1] + self.acc_off[1]
        az = a[2] * self.acc_gain[2] + self.acc_off[2]
        self.lib.emu_input(1 if down else 0, int(x), int(y), self.held, ax, ay, az,
                           g[0] + self.gyro_bias[0], g[1] + self.gyro_bias[1], g[2] + self.gyro_bias[2],
                           r[0] + self.gyro_bias[0] * dt, r[1] + self.gyro_bias[1] * dt,
                           r[2] + self.gyro_bias[2] * dt, dt)
        self.time += dt
        done = self.lib.emu_step(dt) != 0
        if self.on_frame:
            self.on_frame()
        if self.audit:
            self.check_audit()
        return done

    def check_audit(self):
        """The audit's verdict, frame by frame: nonzero means this scripted run just
        presented a frame the watch would have shown wrong - pixels changed outside
        the dirty bands. Both pictures land beside the run before the script dies."""
        msg = ctypes.create_string_buffer(192)
        if self.lib.emu_audit_take(msg, len(msg)):
            panel = ctypes.create_string_buffer(SCREEN * SCREEN * 3)
            fb = ctypes.create_string_buffer(SCREEN * SCREEN * 3)
            self.lib.emu_audit_images(panel, fb)
            from PIL import Image
            for name, buf in (("audit-panel.png", panel), ("audit-framebuffer.png", fb)):
                Image.frombytes("RGB", (SCREEN, SCREEN), buf.raw).save(
                    os.path.join(OUT, self.game, name))
            sys.exit(f"diff audit: {msg.value.decode(errors='replace')} "
                     f"(pictures in build/emu/{self.game}/audit-*.png)")

    def audit_summary(self):
        """Frames queued with nothing new to push - the row hashes would eat them on
        the watch, so it is a number to know, not a failure."""
        wasted = self.lib.emu_audit_wasted()
        if wasted:
            print(f"  diff audit: {wasted} frame(s) presented with nothing new to push")

    def run(self, seconds, dt=1 / 60):
        home = False
        for _ in range(max(1, round(seconds / dt))):
            home = self.step(dt) or home
        return home

    def state_save(self):
        """The game's sleep snapshot: bytes the console would write to /data/.sleep."""
        buf = ctypes.create_string_buffer(32 * 1024)
        n = self.lib.emu_state_save(buf, len(buf))
        return buf.raw[:n] if n > 0 else b""

    def state_load(self, blob):
        return bool(self.lib.emu_state_load(blob, len(blob)))

    def frame(self, corner=(0, 0, 0)):
        self.lib.emu_frame(self._buf, *corner)
        return self._buf.raw

    def image(self, corner=(0, 0, 0)):
        from PIL import Image
        return Image.frombytes("RGB", (SCREEN, SCREEN), self.frame(corner))

    def pump_audio(self):
        """Move whatever PCM the game has generated into the Python-side pile."""
        while True:
            n = self.lib.emu_audio_take(self._abuf, len(self._abuf))
            if n <= 0:
                return
            self.audio += ctypes.string_at(self._abuf, n * 2)

    def pump_log(self):
        """Move whatever the game has logged since the last call into log_lines - the
        material wait_log matches against. The library piles lines up until taken,
        exactly like its PCM stream."""
        while True:
            n = self.lib.emu_log_take(self._lbuf, len(self._lbuf))
            if n <= 0:
                return
            self.log_lines += self._lbuf.raw[:n].decode("utf-8", errors="replace").splitlines()

    def dump_log_tail(self):
        """A run died (a wait timed out, sys.exit in a script): print what the game logged
        since it was last shown - the trail leading to the failure. Under --quiet those
        lines went nowhere else, so give the last of them all."""
        self.pump_log()
        new = self.log_lines[self._log_shown:]
        self._log_shown = len(self.log_lines)
        if self.quiet:
            new = self.log_lines[-20:]
        for l in new:
            print(l)

    def close(self):
        self.pump_audio()
        if self.audio:
            import wave
            path = os.path.join(OUT, self.game, "audio.wav")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(self.audio_rate)
                w.writeframes(bytes(self.audio))
            print(f"  audio: {len(self.audio) // 2 / self.audio_rate:.1f} s -> {rel(path)}")
        self.lib.emu_end()


# ---------------------------------------------------------------------------- scripted

def button_bit(words):
    """The button a script word names - `button a`, `hold b`: a is BOOT, b is PWR.
    A word that names none means PWR, as `hold` always did."""
    for w in words:
        if w in BUTTONS:
            return BUTTONS[w]
    return BTN_B


def quoted_args(words):
    """The words after a script op, where one argument may be a quoted string that
    carries spaces: `expect_log "echo_state best=2" 5` -> ('echo_state best=2', '5').
    An unquoted first word keeps today's shape (quotes stripped), so older scripts
    run unchanged. None when the words do not fit that shape."""
    joined = " ".join(words)
    m = re.fullmatch(r'"([^"]*)"(?:\s+([\d.]+))?\s*|"(\S+)"?(?:\s+([\d.]+))?\s*', joined)
    if not m:
        return None
    return m.group(1) if m.group(1) is not None else (m.group(3) or "").strip("\"'"), \
        m.group(2) or m.group(4)


def run_script(console, script, out_dir):
    from PIL import Image
    shots = []
    steps = [s.strip() for s in script.replace("\n", ";").split(";") if s.strip() and not s.strip().startswith("#")]
    turn = pitch = 0.0
    for step in steps:
        op, *a = step.split()
        if op == "wait":
            console.run(float(a[0]))
        elif op == "tap":
            console.touch = (True, float(a[0]), float(a[1]))
            console.run(0.08)
            console.touch = (False, float(a[0]), float(a[1]))
            console.run(0.05)
        elif op == "touch":
            console.touch = (True, float(a[0]), float(a[1]))
            console.run(1 / 60)
        elif op == "release":
            console.touch = (False, console.touch[1], console.touch[2])
            console.run(1 / 60)
        elif op == "swipe":
            x0, y0, x1, y1 = map(float, a[:4])
            n = max(2, round((float(a[4]) if len(a) > 4 else 0.2) * 60))
            for i in range(n + 1):
                console.touch = (True, x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n)
                console.step()
            console.touch = (False, x1, y1)
            console.run(0.05)
        elif op == "overlay":     # a console overlay over the game, its clock held; `overlay 0` takes it down
            console.lib.emu_overlay(int(a[0]))
            console.run(1 / 60)
        elif op == "tilt":
            console.tilt = tuple(map(float, a[:3]))
        elif op == "turn":
            turn = float(a[0])
            console.pose(turn, pitch)
        elif op == "pitch":
            pitch = float(a[0])
            console.pose(turn, pitch)
        elif op == "yaw":   # look around the vertical axis, right positive; gravity does not move
            console.yaw = float(a[0])
            console.pose()
        elif op == "flat":  # lying on the table (1) or held (0); pitch stacks on top
            console.flat = a[0] not in ("0", "false")
            console.pose()
        elif op == "button":
            # `button a [seconds]` is BOOT, `button b [seconds]` PWR; the button is
            # down for the given time, then up.
            console.held = button_bit(a)
            console.run(float(a[1]) if len(a) > 1 else 0.1)
            console.held = 0
            console.run(0.05)
        elif op == "hold":      # a button down, and left down: `hold b; wait 2; letgo`
            console.held = button_bit(a)
            console.run(1 / 60)
        elif op == "letgo":
            console.held = 0
            console.run(0.05)
        elif op == "wait_pixel":
            # Frames until the pixel lands on the color (within tol): a script keyed to
            # what is on screen instead of to one seed's timings - hardcoded waits are
            # fragile across seeds and machines.
            x, y, want = int(a[0]), int(a[1]), a[2].lstrip("#")
            tol = int(a[3]) if len(a) > 3 else 8
            limit = float(a[4]) if len(a) > 4 else 10.0
            if len(want) != 6:
                sys.exit(f"wait_pixel: {a[2]!r} is not a #rrggbb color")
            target = tuple(int(want[i:i + 2], 16) for i in (0, 2, 4))
            end = console.time + limit
            while True:
                px = console.image(corner=(14, 14, 28)).getpixel((x, y))
                if all(abs(px[i] - target[i]) <= tol for i in range(3)):
                    break
                if console.time >= end:
                    sys.exit(f"wait_pixel: ({x}, {y}) never reached #{want} within {limit}s "
                             f"(last {px}; is the coordinate inside the visible circle?)")
                console.step()
        elif op == "wait_log":
            # Frames until the game has logged a matching line (T->log output, drained
            # from the library's pile even under --quiet). The game's own telemetry -
            # its debug defines - is what makes aim/tilt checks assertable at all.
            q = quoted_args(a)
            if not q:
                sys.exit(f"wait_log: cannot read the pattern from {a}")
            pattern, limit_s = q
            limit = float(limit_s) if limit_s else 30.0
            try:
                rx = re.compile(pattern)
            except re.error as e:
                sys.exit(f"wait_log: bad regex {pattern!r}: {e}")
            end = console.time + limit
            console.pump_log()
            while not any(rx.search(l) for l in console.log_lines):
                if console.time >= end:
                    sys.exit(f"wait_log: no line matching {pattern!r} within {limit}s")
                console.step()
                console.pump_log()
        elif op == "expect_log":
            # The assertion form of wait_log, for scenarios that check state in order:
            # the matching line must be in the pile already or arrive within the limit,
            # and everything up to and including it is consumed - the next expect_log
            # asserts what came after, not the same line again.
            q = quoted_args(a)
            if not q:
                sys.exit(f"expect_log: cannot read the pattern from {a}")
            pattern, limit_s = q
            limit = float(limit_s) if limit_s else 5.0
            try:
                rx = re.compile(pattern)
            except re.error as e:
                sys.exit(f"expect_log: bad regex {pattern!r}: {e}")
            end = console.time + limit
            while True:
                console.pump_log()
                hit = next((i for i, l in enumerate(console.log_lines) if rx.search(l)), None)
                if hit is not None:
                    del console.log_lines[:hit + 1]
                    break
                if console.time >= end:
                    sys.exit(f"expect_log: no line matching {pattern!r} within {limit}s "
                             f"(logged since the last expectation: {console.log_lines[-3:]})")
                console.step()
        elif op == "textfit":
            # The content-fit gate: the string must fit its box in the real console
            # font (bold at scale >= 2 by the house rule), or the script dies saying
            # by how much. `draw` is on: the string goes into the frame clipped to its
            # box, so a shot after a run of textfits shows every checked string.
            m = re.match(r'"([^"]*)"\s+(.*)', " ".join(a))
            if not m:
                sys.exit(f"textfit: want textfit \"TEXT\" <x> <y> <w> <h> [scale] [bold], got {a}")
            nums = [int(float(v)) for v in m.group(2).split()]
            if len(nums) < 4:
                sys.exit(f"textfit: want textfit \"TEXT\" <x> <y> <w> <h> [scale] [bold], got {a}")
            x, y, w, h = nums[:4]
            scale = nums[4] if len(nums) > 4 else 2
            bold = nums[5] if len(nums) > 5 else (1 if scale >= 2 else 0)
            over_h = ctypes.c_int()
            over_w = console.lib.emu_textfit(m.group(1).encode(), x, y, w, h, scale, bold, 1,
                                             ctypes.byref(over_h))
            if over_w > 0 or over_h.value > 0:
                sys.exit(f"textfit: '{m.group(1)}' overflows its {w}x{h} box at scale {scale} "
                         f"(needs {w + over_w}x{h + over_h.value})")
        elif op == "dbg":
            # A fixture command to the game, through its own tat_dbg hook. A game
            # without one fails the script here rather than silently doing nothing.
            if console.dbg is None:
                sys.exit(f"dbg: {console.game} ships no tat_dbg fixture hook "
                         "(docs/reference/GAME_API.md, debug hooks)")
            console.dbg(" ".join(a).strip().strip("\"'").encode())
        elif op == "shot":
            path = a[0] if os.path.isabs(a[0]) else os.path.join(out_dir, a[0])
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            img = console.image(corner=(14, 14, 28))
            img.save(path)
            shots.append(img)
            print(f"  {console.time:6.2f} s  {rel(path)}")
        elif op == "sheet":
            path = a[0] if os.path.isabs(a[0]) else os.path.join(out_dir, a[0])
            cols = min(4, len(shots)) or 1
            rows = (len(shots) + cols - 1) // cols
            cell = 312
            sheet = Image.new("RGB", (cols * cell, rows * cell), (14, 14, 28))
            for i, img in enumerate(shots):
                sheet.paste(img.resize((cell - 2, cell - 2), Image.NEAREST), ((i % cols) * cell + 1, (i // cols) * cell + 1))
            sheet.save(path)
            print(f"  sheet of {len(shots)}: {rel(path)}")
        else:
            sys.exit(f"don't know how to '{step}'")


# ---------------------------------------------------------------------------- the window

FILM_SIZE = 1080   # the film's square; the screen sits 2x on it, centered on black


def film_open(path):
    """An ffmpeg pipe for raw rgb24 frames of FILM_SIZE x FILM_SIZE. The caller feeds one
    frame per stepped frame of game time, so the film is exactly sixty frames a second of
    the game's own clock - smooth even where the window was not."""
    if not shutil.which("ffmpeg"):
        sys.exit("recording needs ffmpeg on the PATH")
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    return subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-r", "60",
         "-s", f"{FILM_SIZE}x{FILM_SIZE}", "-i", "-", "-c:v", "libx264", "-preset", "fast",
         "-crf", "12", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path], stdin=subprocess.PIPE)


def film_frame(console):
    """The frame to film: the screen pixel for pixel at 2x, on a black square."""
    from PIL import Image
    film = Image.new("RGB", (FILM_SIZE, FILM_SIZE), (0, 0, 0))
    film.paste(Image.frombytes("RGB", (SCREEN, SCREEN), console.frame(corner=(0, 0, 0))).resize((932, 932), Image.NEAREST),
               ((FILM_SIZE - 932) // 2, (FILM_SIZE - 932) // 2))
    return film


def tilt_pad(root, console, state):
    """The tilt pad under the screen: a wrist on a desk. Holding one of its arrows steers
    the pose exactly as the keyboard's arrows do (they are the same words in
    console.steer, gathered into state["joy"]), and the middle levels it again."""
    import tkinter as tk
    size, color = 120, "#6d4fd2"
    pad = tk.Canvas(root, width=size, height=size, bg="#0e0e1c", highlightthickness=0, cursor="hand2")
    pad.pack(pady=(0, 2))
    cx = cy = size // 2
    ring, core_r = size // 2 - 4, 26
    pad.create_oval(cx - ring, cy - ring, cx + ring, cy + ring, outline=color, width=3)
    pad.create_oval(cx - core_r, cy - core_r, cx + core_r, cy + core_r, fill=color, outline="")
    pad.create_text(cx, cy, text="Tilt", fill="white", font=("Consolas", 11, "bold"))
    for angle, name in ((270, "up"), (0, "right"), (90, "down"), (180, "left")):
        a = angle * math.pi / 180
        tip_x, tip_y = cx + (ring - 8) * math.cos(a), cy + (ring - 8) * math.sin(a)
        b1_x, b1_y = cx + (core_r + 8) * math.cos(a - 0.42), cy + (core_r + 8) * math.sin(a - 0.42)
        b2_x, b2_y = cx + (core_r + 8) * math.cos(a + 0.42), cy + (core_r + 8) * math.sin(a + 0.42)
        pad.create_polygon(tip_x, tip_y, b1_x, b1_y, b2_x, b2_y, fill=color, tags=("arrow", name))

    def pad_down(e):
        dx, dy = e.x - cx, e.y - cy
        if dx * dx + dy * dy <= core_r * core_r:
            console.turn = console.pitch = 0.0   # the middle: level again
            return
        r = (dx * dx + dy * dy) ** 0.5 or 1
        ux, uy = dx / r, dy / r
        state["joy"].clear()
        if abs(ux) > abs(uy):
            state["joy"].add("right" if ux > 0 else "left")
        else:
            state["joy"].add("down" if uy > 0 else "up")

    pad.bind("<ButtonPress-1>", pad_down)
    pad.bind("<B1-Motion>", pad_down)
    pad.bind("<ButtonRelease-1>", lambda e: state["joy"].clear())


def play(console, zoom=1.0, record=None):
    """A window to play in. With `record`, what is played is also filmed: every frame, pixel for
    pixel at 2x on a black 1080 square, at exactly sixty frames a second of the game's own time -
    so the film is smooth even where the window was not."""
    import tkinter as tk
    from PIL import Image, ImageTk

    # A game's own render goes out live when sounddevice is installed; either way the whole
    # session lands in build/emu/<game>/audio.wav at close().
    speaker = None
    try:
        import sounddevice
        speaker = sounddevice.OutputStream(samplerate=console.audio_rate, channels=1, dtype="int16")
        speaker.start()
        print("audio: live (sounddevice)")
    except Exception:
        print("audio: silent (no sounddevice; the WAV is written at exit)")
    played = 0   # how much of console.audio has gone to the speaker already

    size = int(SCREEN * zoom)
    root = tk.Tk()
    root.title(f"Gyro-Tron - {console.name}")
    root.configure(bg="#0e0e1c")
    root.resizable(False, False)
    label = tk.Label(root, bd=0, bg="#0e0e1c", cursor="hand2")
    label.pack(padx=18, pady=(18, 6))
    status = tk.Label(root, bg="#0e0e1c", fg="#8a97c0", font=("Consolas", 9))
    status.pack(pady=(0, 10))

    film = film_open(record) if record else None

    # A window starts the way the watch spends most of its time: lying on the table. (A
    # scripted run keeps its upright start - the goldens are keyed to it.)
    console.flat = True
    state = {"keys": set(), "joy": set(), "quit": False, "photo": None, "last": time.time(), "shot": 0}

    def touch(down):
        def handler(e):
            console.touch = (down, e.x / zoom, e.y / zoom)
        return handler

    label.bind("<ButtonPress-1>", touch(True))
    label.bind("<B1-Motion>", touch(True))
    label.bind("<ButtonRelease-1>", touch(False))

    tilt_pad(root, console, state)

    def key_down(e):
        k = e.keysym.lower()
        state["keys"].add(k)
        if k == "f":
            console.flat = not console.flat
        elif k == "escape":
            state["quit"] = True
        elif k == "p":
            state["shot"] += 1
            path = os.path.join(OUT, console.game, f"shot-{state['shot']:02d}.png")
            console.image(corner=(14, 14, 28)).save(path)
            print("saved", rel(path))

    root.bind("<KeyPress>", key_down)
    root.bind("<KeyRelease>", lambda e: state["keys"].discard(e.keysym.lower()))

    def frame():
        now = time.time()
        dt = 1 / 60 if film else min(0.05, now - state["last"])
        state["last"] = now
        keys = state["keys"] | state["joy"]
        console.steer(keys, dt)
        # H is the BOOT key: the engine takes it as "home", which for a game ends it.
        # Space is PWR too, as the landing's keyboard is.
        console.held = (BTN_B if ("b" in keys or "space" in keys) else 0) | (BTN_A if "h" in keys else 0)

        if console.step(dt) or state["quit"]:
            if film:
                film.stdin.close()
                film.wait()
                print("filmed", record)
            console.close()
            root.destroy()
            return
        console.pump_audio()
        if speaker is not None:
            # write() blocks until the chunk is consumed, which is the pacing: the game
            # makes exactly as many samples per step as this loop spends playing them.
            speaker.write(memoryview(console.audio)[played:])
            played = len(console.audio)
        if film:
            film.stdin.write(film_frame(console).tobytes())
        img = Image.frombytes("RGB", (SCREEN, SCREEN), console.frame(corner=(14, 14, 28)))
        if zoom != 1.0:
            img = img.resize((size, size), Image.NEAREST)
        state["photo"] = ImageTk.PhotoImage(img)
        label.configure(image=state["photo"])
        status.configure(text=f"{'flat' if console.flat else 'upright'}   turn {console.turn:+4.0f}   pitch {console.pitch:+4.0f}   yaw {console.yaw:+5.0f}"
                              "     arrows/pad tilt - A/D look around - space pwr - F flat - H boot - P picture - Esc quit")
        root.after(8, frame)

    root.after(0, frame)
    root.mainloop()


def main():
    ap = argparse.ArgumentParser(description="run a Gyro-Tron game on a PC", epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("play", help="a window to play it in")
    p.add_argument("game")
    p.add_argument("--zoom", type=float, default=1.0)
    p.add_argument("--fresh", action="store_true", help="forget the saved scores first")
    p.add_argument("--record", metavar="FILE.mp4", help="film what is played (needs ffmpeg)")
    p.add_argument("--define", action="append", default=[], metavar="NAME",
                   help="build the game with this preprocessor symbol (repeatable)")
    s = sub.add_parser("shot", help="run a script and save pictures")
    s.add_argument("game")
    s.add_argument("script", help="the steps, or a file of them")
    s.add_argument("--out", default=None, help="where pictures go (default build/emu/<game>)")
    s.add_argument("--save-dir", default=None,
                   help="where the game's save files live (default build/emu/<game>) - a "
                        "scenario runner points it at its own directory per run")
    s.add_argument("--seed", type=int, default=1, help="the dice; the same seed is the same run")
    s.add_argument("--fresh", action="store_true", help="forget the saved scores first")
    s.add_argument("--quiet", action="store_true", help="no log")
    s.add_argument("--diff-audit", action="store_true",
                   help="fail the run if a presented frame changes pixels outside its "
                        "dirty bands, or pushes a frame whose pixels were already on "
                        "the panel (also EMU_DIFF_AUDIT=1)")
    s.add_argument("--record", metavar="FILE.mp4",
                   help="film the whole scripted run (needs ffmpeg); the session's own "
                        "audio is mixed in when the game made any")
    s.add_argument("--asset", action="append", default=[], metavar="NAME=PATH",
                   help="stand in a file for one the game packages (repeatable)")
    s.add_argument("--define", action="append", default=[], metavar="NAME",
                   help="build the game with this preprocessor symbol (repeatable)")
    b = sub.add_parser("build", help="just build it")
    b.add_argument("game", nargs="+")
    l = sub.add_parser("load", help="load a .tat the way the watch does - the real loader, "
                                    "no execution")
    l.add_argument("package", help="a .tat file, or a game id with a build/<id>.tat")
    args = ap.parse_args()

    if args.cmd == "build":
        for g in args.game:
            build(g, force=True, verbose=True)
        return
    if args.cmd == "load":
        p = args.package
        if not os.path.exists(p) and not os.path.splitext(p)[1]:
            p = os.path.join(PROJECT, "build", p + ".tat")   # a game id: what mktat installs
        if not os.path.exists(p):
            sys.exit(f"no such package: {args.package}"
                     + ("" if os.path.splitext(args.package)[1]
                        else f" - pack one with python tools/mktat.py games/{args.package}"))
        sys.exit(load_tat(p))
    if args.cmd == "play":
        play(Console(args.game, fresh=args.fresh, verbose=True, defines=tuple(args.define)),
             args.zoom, args.record)
        return
    script = open(args.script).read() if os.path.exists(args.script) else args.script
    assets = [a.split("=", 1) for a in args.asset]
    audit = args.diff_audit or os.environ.get("EMU_DIFF_AUDIT") not in (None, "", "0")
    console = Console(args.game, seed=args.seed, quiet=args.quiet, fresh=args.fresh, verbose=True,
                      assets=assets, defines=tuple(args.define), audit=audit,
                      save_dir=args.save_dir)
    film = film_open(args.record) if args.record else None
    if film:
        console.on_frame = lambda: film.stdin.write(film_frame(console).tobytes())
    try:
        run_script(console, script, args.out or os.path.join(OUT, args.game))
    finally:
        console.dump_log_tail()
        if audit:
            console.audit_summary()
    if film:
        film.stdin.close()
        film.wait()
    console.close()
    if film:
        # The WAV only exists once close() has written it, so the sound is muxed after
        # the fact; a game that made none leaves the film as it is.
        if console.audio:
            wav = os.path.join(OUT, console.game, "audio.wav")
            part = args.record + ".mux.tmp.mp4"   # ffmpeg picks the muxer from the extension
            if subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", args.record, "-i", wav,
                               "-c:v", "copy", "-c:a", "aac", part]).returncode == 0:
                os.replace(part, args.record)
            else:
                print("audio mux failed - the film stays silent")
        print("filmed", args.record)


if __name__ == "__main__":
    main()
