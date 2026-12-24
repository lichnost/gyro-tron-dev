# gyro-tron-dev — notes for agents

The standalone Gyro-Tron game-development toolkit: skills plus a command-line
toolchain (`cli.py`), working against `sdk/` — an exported snapshot of the watch's
toolchain (the API header and host, the engine and console sources the emulator
compiles, the emulator, the packer, the debug client, the reference game `echo` and
the docs).

## Layout rules

- `sdk/` is machine-written and **must not be edited by hand** — not by a human and
  not by an agent. It is exported from the firmware repository; a hand edit is
  silently overwritten by the next export and hides the real fix. If something in
  `sdk/` looks wrong, say so in the report instead of patching it.
- The plugin is **read-only, all of it**: the `sdk/` snapshot above, and this plugin
  code too (the host runs a cached copy of it — a write there lands in a versioned
  cache directory). A game being developed lives in its own project: run
  `python cli.py init` in the repository that holds the work (or the firmware tree,
  where the two roots coincide), and the game folders and `build/` stay there.
  Nothing is copied into the plugin or its `sdk/`, ever.
- `cli.py`, `toolkit.py`, `tatref.py` and `skills/` are the editable code — the SKILL.md
  files, plus the design skill's `assets/` templates and `references/` guides and the
  pixellab skills' `pixlab.py`; `cli.py` is the tool surface, `toolkit.py` is what each
  command does, `tatref.py` holds the game template and the constraint digest — a step
  exists in exactly one place. The self-test is the acceptance gate: `python
  selftest.py` after any change there. It runs in a temporary project directory and
  must leave nothing behind.
- **Version every editable-code commit.** The plugin's only version is `version` in
  `.zcode-plugin/plugin.json`, tagged `vX.Y.Z` here. A commit that touches `cli.py`,
  `toolkit.py`, `tatref.py` or `skills/` bumps it in the same commit: patch for fixes and
  wording, minor for a new command or skill, major for a removed or incompatible one.
  Never reuse a number, not even for a revert. The root `marketplace.json` (what a
  `/plugin marketplace add` of this repository reads) carries the same version, and the
  release is the push of the tag: bump in the change commit, tag `vX.Y.Z` when it is
  on master. The selftest's version gate enforces the bump and the marketplace sync.
- **Why the bump is not optional:** the host runs a cached copy of the plugin keyed by
  that version string. An unchanged version keeps serving the old copy — the change
  never reaches a session, however current the checkout is — and a reused version may
  serve a stale cached one. After a version moves, the plugin must be reinstalled or
  refreshed in the host before the new copy loads; the agent cannot trigger that
  refresh, so it says so when reporting the change.

## What you can run here

- `python selftest.py` — the version gate (bump and marketplace sync), the kit gate (no
  kit in the public tree), golden compare,
  export-list parse, doc-drift check, and the CLI end to end (a temporary project
  through `cli.py init`, `new`, `list`, `constraints`, and the art tools through
  `cli.py art`). Needs Pillow + numpy in the active Python.
- The emulator against any game in the project: `python cli.py compile <id>`,
  `python cli.py shot <id> "<script>"` — see `sdk/tools/emu/README.md`. Console
  screens work too (`@boot`, `@power`, `@hold`, `@home`).
- `python sdk/tools/mktat.py <project>/games/<id>` packs `<project>/build/<id>.tat`
  (xtensa toolchain needed); `python cli.py validate <path>` checks a package
  without one.
- `python sdk/tools/hw_debug.py --port COM4 ...` drives a real watch; needs pyserial.
- `python cli.py install <path>` installs through `gyrotron-manager` — on PATH, or
  published to the user tools folder (`~/.gyro-tron-dev/tools`) by `setup.ps1` /
  `setup.sh`. The app is a GUI binary and prints nothing, so the command reports only
  success or failure: confirm the install in `cli.py log`
  (`link: stored /data/Games/<id>.tat`), never by the empty output alone.
- There is no hosted CI here: run the self-test yourself before reporting a change to
  `cli.py`, `toolkit.py` or `skills/` as done.

MSVC on a Russian-locale Windows emits non-UTF-8 diagnostics — decode compiler output
with `errors='replace'` in any new tooling that captures it (the emulator already
does).

## Conventions

Documentation and comments describe functionality as it exists now — no history, no
"was changed from X to Y". They must not cite plans or their sections either: a plan is
a backlog or a kept record, not as-built documentation, and citing it is citing history
by another name — describe the functionality itself. Comments say *why*, not *what*.
4 spaces, 120 columns, braces on the same line. The selftest passing is the definition
of "done" for `cli.py`/`toolkit.py` changes; a compile plus a looked-at screenshot is
the definition of "done" for a game.
