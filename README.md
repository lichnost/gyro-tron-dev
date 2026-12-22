# gyro-tron-dev

An agent toolkit for the Gyro-Tron watch: skills plus a command-line toolchain that
carry a game from an idea to an installable `.tat` package — design, C against
`tat/tat_api.h`, compile, screenshot-test in the deterministic emulator, package,
validate, install to a real watch over USB.

The `sdk/` directory is a self-sufficient snapshot of the toolchain: the API header and
its host, the engine and console sources the emulator compiles a game against, the
emulator, the packer and the on-device debug client, the reference game, and the
documentation. It mirrors the firmware repository's layout, so every tool's root
discovery works unchanged inside it.

## Install

Clone this repository. The toolkit needs nothing but the clone:

```bash
git clone https://github.com/lichnost/gyro-tron-dev.git
```

**As a plugin** (ZCode and other plugin-capable agents): install the clone as a plugin
and you get the ten skills — each one teaches the workflow and names the `cli.py`
command for its step, so nothing is loaded into the model's context until the skill is
opened.

**Without a plugin host**: give the agent the skills the way it takes `SKILL.md`
files (they are plain markdown with no host-specific parts) and point it at
`cli.py`.

## The CLI

`python <clone>/cli.py <command>` — one JSON result per call. All paths are relative
to the root it works on.

| Command | What |
|---|---|
| `new <id> <NAME> <author> [--accent R G B]` | a working tilt-game skeleton in `games/<id>/` |
| `list` | the games in `games/`, plus what the local toolchain can do |
| `compile <id>` | build for the PC emulator — the fastest honest check, no xtensa needed |
| `shot <id> "<script>"` | run headless and capture screenshots (`--seed`, `--fresh`, `--define`, `--env K=V`, `--asset NAME=PATH`, `--golden`, `--update-golden`, `--golden-tol`) |
| `build <id> [--skin DIR]` | pack into `build/<id>.tat`, check the frozen export list, validate |
| `validate <path>` | magic, CRCs, api version, icon of a `.tat` |
| `install <path>` | validate + install to a connected watch |
| `log [--port P]` | the tail of a connected watch's log over USB |
| `watch [--port P]` | drive the watch: `--game`, `--script`, `--shot`, `--rescan`, `--reboot`, `--serial` |
| `art <tool> ...` | one of the art route's tools under `tools/art/` (`finish`, `icon`, `mkpalette`, `review`, `downscale`, `passlog`), run as it is; paths are relative to the root |
| `constraints` | print the platform's hard-rules digest |

The CLI finds the root the way every tool here does: walking up from the working
directory (marker: `tools/mktat.py` plus `components/tat_api`), `GYROTRON_ROOT` wins,
and with no firmware tree above, the clone's own `sdk/` is the root — the standalone
install carries the whole toolchain with it.

## Trial

In any workspace, ask:

> Make me a simple Gyro-Tron game where you tilt a ball into a hole. Use the
> gyro-tron skills.

Expected: a new `sdk/games/<id>/`, compiling code, screenshots the agent has looked at,
a built `sdk/build/<id>.tat` that passes `cli.py validate`.

## Layout

| Path | What |
|---|---|
| `sdk/` | The exported toolchain snapshot (machine-written; see CONTRIBUTING) |
| `sdk/games/` | The reference game `echo` and every game an agent creates here |
| `sdk/build/` | Emulator runs, screenshots and packed `.tat` files (gitignored) |
| `sdk/docs/reference/GAME_API.md` | The game API design spec |
| `sdk/docs/reference/GAME_QUALITY.md` | The quality bar: the conventions in one place, and how to run a scenario suite without the firmware's runner |
| `sdk/docs/reference/GAME_BRIEF.md` | The per-game brief standard (`sdk/games/echo/docs/BRIEF.md` is the worked example) |
| `cli.py` | The toolkit on the command line (see above) |
| `toolkit.py`, `tatref.py` | What each command does, and the reference material it serves |
| `selftest.py` | The self-test — the acceptance gate for a change (see CONTRIBUTING) |
| `skills/` | `gyrotron-core`, `gyrotron-build-test`, `gyrotron-design`, `gyrotron-prod`, `gyrotron-ship`, `gyrotron-hw`, `gyrotron-playtester`, `gyrotron-reviewer`, `pixellab-render`, `pixellab-touchup` |

Every path a command takes or returns is relative to the root, and the root is `sdk/`
in a standalone install: `new` writes `games/<id>/`, `build` writes
`build/<id>.tat`. A relative `path` given to `validate` or `install` is resolved
against the same root, not against the agent's working directory.

## What the agent gets

**Skills** — `gyrotron-core` — the end-to-end workflow and the hard rules;
`gyrotron-build-test` — the compile-screenshot-fix loop; `gyrotron-design` — the game
concept as a one-page GDD plus the art and sound documents in `games/<id>/docs/`, and
the art route that produces the final set from them (a free local prompt pass judged
by a person, a paid Pixel Lab render from that picture as init, the widest palette the
renders need, a classical finishing; `references/art-*.md` carry it);
`gyrotron-prod` — milestones, the scope check, the readiness check; `gyrotron-ship` —
package, validate, install; `gyrotron-hw` — a real watch over USB;
`gyrotron-playtester` — the independent black-box pass a gameplay/UI change ships
with (plays the final build as a player, files findings, never fixes game code);
`gyrotron-reviewer` — the read-only correctness review before a push, with the
gates it verified and one verdict line; `pixellab-render` / `pixellab-touchup` —
the render pass's API (paid; needs `PIXELLAB_TOKEN`). Each step is a `cli.py` command (see the table above); under the
hood the CLI wraps the repo's own tools — `tools/emu/emu.py`, `tools/mktat.py`,
`tools/hw_debug.py`, `tools/art/`, the manager app.

## Prerequisites

`setup.ps1` (Windows) / `setup.sh` (Unix) installs everything below that is missing
and finishes with `selftest.py` as the readiness check — run it from the clone.
Both accept `--offline <dir>` (`-Offline` on Windows): a folder of staged public
archives — a python.org installer exe, `*.whl` files, a `winlibs*.zip` or a
`w64devkit*.exe` — that the script uses before any network. This is the way to set a
machine up where the network is slow or metered (a fresh Windows container or VM is
one); on Unix, python and the compiler come from the distro's repositories and still
need the network. A compiler extracted from an archive is added to the user PATH, and
the emulator also finds gcc in the folders this script installs into, so a new shell
is not required.
What must be preinstalled, by step:

| Step | Needs | Notes |
|---|---|---|
| everything | Python 3.8+ with `pillow` and `numpy` | the icon, the golden compare, the art tools; 3.12 is what the toolkit is tested on. `pyserial` is optional (port diagnostics) |
| `compile`, `shot` | a C/C++ compiler | MinGW-w64 gcc (WinLibs) or clang preferred; MSVC also works and is found automatically — but it emits non-UTF-8 diagnostics on a Russian-locale Windows, which is one more reason gcc is the preferred one |
| `build` (`.tat` packaging) | the xtensa toolchain | **optional** — nothing else needs it. Looked for in `C:\Espressif\tools\xtensa-esp-elf` or `~/.espressif` (ESP-IDF's Windows offline installer puts it there) |
| `install`, `log`, `watch` | a watch over USB and one of `dotnet` SDK 8+ (the manager app is run from source), `gyrotron-manager` on PATH, or a `publish/` build beside it | **optional** until a real watch is the target |

The art route's paid pass also needs `PIXELLAB_TOKEN` in the environment, and its
local pass a running local image model - both only when art is produced; everything
else works without them.

The manager app is a GUI binary and prints nothing on its command line, so an install
done through `dotnet run` reports only success or failure. What actually reached the
watch is in its log: `cli.py log` shows `link: stored /data/Games/<id>.tat` for a package
the console accepted.

## Working against the full firmware clone

Inside a Gyro-Tron firmware checkout the plugin uses the firmware tree instead of
`sdk/`: the walk up from the working directory finds that root first, and `sdk/` goes
unused. With both trees at hand, `GYROTRON_ROOT` picks the one to work on.

## When a game hangs at the boot splash

A black screenshot while the watch still answers — the log, the status, injected
input all work — means the game task never started, not that the game is slow. The
game task needs a contiguous block of internal RAM for its stack, the same pool Wi-Fi,
the HTTP server and the USB driver allocate from; a boot whose allocations left no such
block has nothing that draws, and the screen stays at the splash's last frame. Which
boot hits it depends on that boot's allocations, so it comes and goes.

The firmware checks the task creation, retries, and on final failure logs the largest
free internal block and restarts; a console that fails several boots in a row comes up
in safe mode. So when this is seen, read the log with `cli.py log` first — it tells a
refused package, a failed task creation and a counted bad boot apart — and
`cli.py watch --reboot` starts a clean boot.

## How `sdk/` is updated

`sdk/` is machine-written from the firmware repository — see
[CONTRIBUTING.md](CONTRIBUTING.md).

MIT licensed — see [LICENSE](LICENSE).
