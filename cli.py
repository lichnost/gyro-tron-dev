"""Gyro-Tron dev - the toolkit on the command line.

The plugin manifest registers only the skills: every tool call costs context on
every turn, and the workflow lives in the SKILL.md files anyway. This script is the
tool surface for an agent (or a human) - the same operations, the same arguments,
one JSON result printed to stdout. The implementations live in toolkit.py beside it,
so each step exists in exactly one place.

The root is found the same way every tool here finds it: walking up from the working
directory, then from this plugin's own location (marker: tools/mktat.py plus
components/tat_api), GYROTRON_ROOT wins, and with no firmware tree anywhere above,
this clone's sdk/ is the root. All paths are relative to that root.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toolkit  # noqa: E402


def build_parser():
    ap = argparse.ArgumentParser("cli.py", description="Gyro-Tron dev toolkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("new", help="a working tilt-game skeleton in games/<id>/")
    p.add_argument("id")
    p.add_argument("name", help="launcher name, max 23 chars, conventionally ALL CAPS")
    p.add_argument("author", help="max 23 chars")
    p.add_argument("--accent", nargs=3, type=int, metavar=("R", "G", "B"),
                   default=[60, 220, 120], help="[r,g,b] launcher accent colour")

    sub.add_parser("list", help="the games in games/, plus what the toolchain can do")

    p = sub.add_parser("compile", help="build for the PC emulator - the fastest honest check")
    p.add_argument("game_id")

    p = sub.add_parser("shot", help="run a script headless and capture screenshots")
    p.add_argument("game_id")
    p.add_argument("script", help='e.g. "wait 0.5; tap 233 233; wait 2; shot menu.png"')
    p.add_argument("--out", dest="out_dir", help="output directory (default build/emu/<game>)")
    p.add_argument("--seed", type=int)
    p.add_argument("--fresh", action="store_true", help="forget saved scores first")
    p.add_argument("--define", action="append", default=[],
                   help="preprocessor symbol to build the game with (repeatable)")
    p.add_argument("--env", action="append", default=[], metavar="K=V",
                   help="extra environment variable (repeatable), e.g. EMU_BATTERY=55")
    p.add_argument("--asset", action="append", default=[], metavar="NAME=PATH",
                   help="stand a file in for one the game packages, e.g. "
                        "bg_field.png=games/<id>/art/set/bg_field.png (repeatable)")
    p.add_argument("--golden", nargs="?", const=True, default=None,
                   help="compare every shot against games/<id>/tests/golden/ (a value = a custom directory)")
    p.add_argument("--update-golden", action="store_true",
                   help="write the captured shots as the goldens instead of comparing")
    p.add_argument("--golden-tol", type=int, default=0,
                   help="per-channel pixel tolerance (0 = exact; the emulator is deterministic)")

    p = sub.add_parser("build", help="pack games/<id> into build/<id>.tat and validate it")
    p.add_argument("game_id")
    p.add_argument("--skin", help="folder of files that replace the game's assets at pack time")

    p = sub.add_parser("validate", help="magic, CRCs, api version, icon of a .tat")
    p.add_argument("path")

    p = sub.add_parser("install", help="validate + install a .tat to a connected watch")
    p.add_argument("path")

    p = sub.add_parser("log", help="the tail of a connected watch's log over USB")
    p.add_argument("--port")

    p = sub.add_parser("watch", help="drive a connected watch: launch, screenshot, script, reboot")
    p.add_argument("--port")
    p.add_argument("--rescan", action="store_true")
    p.add_argument("--game", help="launch a game by id")
    p.add_argument("--shot", help="PNG path to write")
    p.add_argument("--script", help="tap/hold/swipe/btn/tilt/app <id>/shot/waitpx/waitlog")
    p.add_argument("--reboot", action="store_true")
    p.add_argument("--serial", help='input to send (e.g. "app=3") or "" for none, then print raw UART')
    p.add_argument("--seconds", type=float, default=20, help="how long --serial listens")

    p = sub.add_parser("art", help="one of the art route's tools (tools/art/), run as it is")
    p.add_argument("tool", nargs="?", help="finish, icon, mkpalette, review, downscale, passlog")
    p.add_argument("args", nargs=argparse.REMAINDER, metavar="...",
                   help="the tool's own arguments; paths are relative to the root")

    sub.add_parser("constraints", help="print the platform's hard-rules digest")

    return ap


def main():
    a = vars(build_parser().parse_args())
    cmd = a.pop("cmd")
    toolkit.find_root()
    if cmd == "constraints":
        print(toolkit.constraints_text())
        return
    if a.get("env"):  # the CLI takes K=V words; the implementation takes a dict
        a["env"] = dict(kv.split("=", 1) for kv in a["env"])
    run = {
        "new": toolkit.create_game, "list": toolkit.list_games,
        "compile": toolkit.compile_game, "shot": toolkit.screenshot,
        "build": toolkit.build_package, "validate": toolkit.validate_package,
        "install": toolkit.install_to_watch, "log": toolkit.get_log,
        "watch": toolkit.watch_control, "art": toolkit.art_tool,
    }[cmd]
    # A console on a code page that cannot name every path (cp1251 on a Russian Windows)
    # would raise on the print; the replacement character is the honest output.
    out = json.dumps(run(a), indent=2, ensure_ascii=False)
    sys.stdout.buffer.write(out.encode("utf-8", errors="replace") + b"\n")


if __name__ == "__main__":
    main()
