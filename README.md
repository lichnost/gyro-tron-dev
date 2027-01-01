# gyro-tron-dev

An agent toolkit for the Gyro-Tron pendant: skills plus a command-line toolchain that
carry a game from an idea to an installable `.tat` package — design, C against
`tat/tat_api.h`, compile, screenshot-test in the deterministic emulator, package,
validate, install to a real pendant over USB. The Gyro-Tron firmware itself is a separate
project — a closed-source but freely redistributable continuation of
[PartiallyFrozen/tilt-a-tron](https://github.com/PartiallyFrozen/tilt-a-tron), the
repository where the pendant, the browser installer and the first games were built.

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

**As a plugin** (ZCode and other plugin-capable agents): add this repository as a
marketplace and install from it — the host keeps a cached copy per version, so a new
release loads with a marketplace update:

```
/plugin marketplace add lichnost/gyro-tron-dev
/plugin install gyro-tron-dev@gyro-tron-dev
```

The nine skills come with it — each one teaches the workflow and names the `cli.py`
command for its step, so nothing is loaded into the model's context until the skill is
opened.

**Without a plugin host**: give the agent the skills the way it takes `SKILL.md`
files (they are plain markdown with no host-specific parts) and point it at
`cli.py`.

## The CLI

`python <clone>/cli.py <command>` — one JSON result per call. Paths are relative to the
project; every result names the project and the sdk it used.

| Command | What |
|---|---|
| `init [DIR]` | make DIR (default: the working directory) the project — a `gyrotron.toml` marker plus an `AGENTS.md` when none exists |
| `new <id> <NAME> <author> [--accent R G B]` | a working tilt-game skeleton in the project's games folder |
| `list` | the project and its games, plus what the local toolchain can do |
| `compile <id>` | build for the PC emulator — the fastest honest check, no xtensa needed |
| `shot <id> "<script>"` | run headless and capture screenshots (`--seed`, `--fresh`, `--define`, `--env K=V`, `--asset NAME=PATH`, `--golden`, `--update-golden`, `--golden-tol`) |
| `build <id> [--skin DIR]` | pack into the project's `build/<id>.tat`, check the frozen export list, validate |
| `validate <path>` | magic, CRCs, api version, icon of a `.tat` |
| `install <path> [--port P]` | validate + install to a connected pendant over USB (pyserial only) |
| `uninstall <game_id> [--port P]` | remove an installed game from a connected pendant by id (factory games live in the firmware and are not uninstallable) |
| `log [--port P]` | the tail of a connected pendant's log over USB |
| `watch [--port P]` | drive the pendant: `--game`, `--script`, `--shot`, `--rescan`, `--reboot`, `--serial` |
| `art <tool> ...` | one of the art route's tools under `tools/art/` (`finish`, `icon`, `mkpalette`, `review`, `downscale`, `passlog`), run as it is; paths are relative to the project |
| `constraints` | print the platform's hard-rules digest |

Two roots, found separately. The **sdk** — the toolchain (`tools/`, `components/`,
docs) — is read-only: `GYROTRON_SDK` wins, then the firmware tree
above the working directory, then the clone's own `sdk/` (the standalone install
carries the whole toolchain with it). The **project** — the games and the `build/` —
is where the work lives and the only thing written: `GYROTRON_PROJECT` wins, then the
nearest `gyrotron.toml` above the working directory (run `cli.py init` to write one),
then the working directory — never the `sdk/`. In a firmware tree the two coincide.

## Trial

In any workspace — a fresh empty directory, say — ask:

> Make me a simple Gyro-Tron game where you tilt a ball into a hole. Use the
> gyro-tron skills.

Expected: `cli.py init` marks the workspace as the project (a `gyrotron.toml`), then a
new `games/<id>/` in it, compiling code, screenshots the agent has looked at, a built
`build/<id>.tat` that passes `cli.py validate` — all inside that workspace, with the
plugin and its `sdk/` untouched.

## Layout

| Path | What |
|---|---|
| `sdk/` | The exported toolchain snapshot (machine-written; see CONTRIBUTING) |
| `sdk/games/` | The reference game `echo` — the game an agent creates lives in its project, not here |
| `sdk/docs/reference/GAME_API.md` | The game API design spec |
| `sdk/docs/reference/GAME_QUALITY.md` | The quality bar: the conventions in one place, and how to run a scenario suite without the firmware's runner |
| `sdk/docs/reference/GAME_BRIEF.md` | The per-game brief standard (`sdk/games/echo/docs/BRIEF.md` is the worked example) |
| `cli.py` | The toolkit on the command line (see above) |
| `toolkit.py`, `tatref.py` | What each command does, and the reference material it serves |
| `selftest.py` | The self-test — the acceptance gate for a change (see CONTRIBUTING) |
| `skills/` | `gyrotron-core`, `gyrotron-build-test`, `gyrotron-design`, `gyrotron-prod`, `gyrotron-ship`, `gyrotron-hw`, `gyrotron-playtester`, `gyrotron-reviewer`, `gyrotron-art-two-pass` (with its `scripts/pixlab.py`) |

Every path a command takes or returns is relative to the project, and every result
names the project and the sdk as absolute paths. In a standalone install the project
is the working directory (or the nearest `gyrotron.toml` above it): `new` writes
`games/<id>/` there, `build` writes `build/<id>.tat`. A relative `path` given to
`validate` or `install` is resolved against the same project, not against the agent's
working directory.

## What the agent gets

**Skills** — `gyrotron-core` — the end-to-end workflow and the hard rules;
`gyrotron-build-test` — the compile-screenshot-fix loop; `gyrotron-design` — the game
concept as a one-page GDD plus the art and sound documents in `games/<id>/docs/`, and
the art route that produces the final set from them. Before the route runs, the skill
asks the user how the art will be made and records the choice per pass — a
generation tool or skill the user names, the user's own pictures, or the pass
skipped; any tool the user names lives outside the plugin. One ready source ships with
it — `gyrotron-art-two-pass`, a free local Kokon draft pass followed by a paid Pixel
Lab render (needs a running `kokon-mcp` and `PIXELLAB_TOKEN`). What the route carries
whatever fills a pass: a draft pass judged
by a person, a pixel-art render from that picture as init, the widest palette the
set needs, a classical finishing (`references/art-*.md` carry it).
`gyrotron-prod` — milestones, the scope check, the readiness check; `gyrotron-ship` —
package, validate, install; `gyrotron-hw` — a real pendant over USB;
`gyrotron-playtester` — the independent black-box pass a gameplay/UI change ships
with (plays the final build as a player, files findings, never fixes game code);
`gyrotron-reviewer` — the read-only correctness review before a push, with the
gates it verified and one verdict line. Each step is a `cli.py` command (see the table above); under the
hood the CLI wraps the repo's own tools — `tools/emu/emu.py`, `tools/mktat.py`,
`tools/hw_debug.py`, `tools/art/`.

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
| everything | Python 3.8+ with `pillow` and `numpy` | the icon, the golden compare, the art tools; 3.12 is what the toolkit is tested on. `pyserial` is needed by `install`/`log`/`watch` only |
| `compile`, `shot` | a C/C++ compiler | MinGW-w64 gcc (WinLibs) or clang preferred; MSVC also works and is found automatically — but it emits non-UTF-8 diagnostics on a Russian-locale Windows, which is one more reason gcc is the preferred one |
| `build` (`.tat` packaging) | the xtensa toolchain | **optional** — nothing else needs it. Looked for in `C:\Espressif\tools\xtensa-esp-elf` or `~/.espressif` (ESP-IDF's Windows offline installer puts it there) |
| `install`, `log`, `watch` | a pendant over USB; `pyserial` in the same Python | **optional** until a real pendant is the target |

The art route's generation passes need only what their chosen tools need — a token in
the environment for a paid API, a running local model for a local one — and only when
art is produced; everything else works without them.

An install reports the stored path and size; what actually reached the pendant is in
its log: `cli.py log` shows `link: stored /data/Games/<id>.tat` for a package the
console accepted.

## Working against the full firmware clone

Inside a Gyro-Tron firmware checkout the plugin uses the firmware tree as the sdk: the
walk up from the working directory finds that root first, and `sdk/` goes unused — and
the firmware tree is the project too, so nothing changes there. With both trees at
hand, `GYROTRON_SDK` picks the one to build against and `GYROTRON_PROJECT` the one to
write into. A game outside this tree is developed in its own repository: run
`cli.py init` there and work there — the plugin itself stays read-only.

## When a game hangs at the boot splash

A black screenshot while the pendant still answers — the log, the status, injected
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
