---
name: gyrotron-ship
description: |
  Use when a Gyro-Tron game is done or nearly done - "pack it", "build the .tat",
  "install to the watch", "validate the package", "final check", "write the game README",
  or before handing a game to the user.
---

# Shipping a game

Run every step; report what passed and what could not be checked (no watch attached, for
instance) rather than skipping silently.

`cli.py` below is the plugin's own copy: `<plugin root>/cli.py`, where `<plugin root>`
is two levels above this file's folder. The loaded plugin carries the whole toolchain in
its `sdk/` - never look for a gyro-tron-dev checkout elsewhere on disk.

## Checklist

When the game has a `docs/GDD.md`, the readiness check of the **gyrotron-prod** skill
runs first.

1. **Self-review the source** against `cli.py constraints`: only `tat/tat_api.h` + libc;
   no per-frame allocation; KB state via `api->alloc()`; static screen drawn through dirty
   flags; pause menu + banner are the console's; bold text at scale >= 2; content inside
   the round; `keep_awake` true only mid-action; `id` matches game.json. The frozen-export
   part of this is now automatic - `cli.py build` runs `nm` on the linked image and fails
   the pack on any call outside `components/loader/exports.c` (before that check existed,
   a leak could only be discovered by a watch refusing to load) - but the machine has no
   xtensa toolchain, that check does not run either, so the manual read still matters.
   The doc at `docs/reference/GAME_API.md` is a design spec and names members the header
   does not ship - the header is the truth.
2. **Deterministic screenshots** (see **gyrotron-build-test**) of every distinct screen:
   start, playing, paused, game over. A game whose game-over shot you have never seen is
   not done - and once seen, make them golden regressions (`cli.py shot ... --golden`),
   so the next change that breaks a screen fails loudly instead of waiting for an eyeball.
3. `cli.py build <id>` - packs with the repo's `mktat.py`, checks the frozen export
   list, and validates. It needs the xtensa toolchain; if the machine lacks it, say so and
   leave the `.tat` unbuilt rather than claiming success.
4. `cli.py validate <path>` - magic, CRCs, api version, icon. Must be `ok: true`.
5. `cli.py install <path>` - optional, only when the user has a watch attached.
   Installs over USB directly (pyserial only). On failure report the tool's hint and
   diagnostics (serial ports seen - usually: plug in the watch and check it is awake).
   With the watch attached, close the chain from the **gyrotron-hw** skill: launch by
   id, a screenshot, `cli.py log` - and report what only that run could answer.
6. **Flip the status**: a finished game is `"production"` in game.json (drop the field or
   set it explicitly). `"dev"` keeps a game out of bulk build/install sweeps, so shipping
   while still dev means the next "install the new games" pass silently skips it.
7. **Report**: what the game does, controls, the screenshot paths, package path + size,
   validation result, install status, and anything known not to work - notably what only
   hardware can answer (IMU sign conventions against the emulator, yaw drift, real fps
   under worst-case load, gesture thresholds). If the game folder should stay in the
   repo, note the new files under `games/<id>/`.

## If the game ships to others

The package itself carries no preview image - the manager shows only what the catalog
index holds. The store images live in the firmware repository, under
`backend/catalog/official/<id>/`: `summary.txt` (one line, at most 64 characters) and
`shots-N.png` (466x466 - the emulator screenshots). Worth adding for anything shared.
