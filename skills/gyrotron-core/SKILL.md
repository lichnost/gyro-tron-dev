---
name: gyrotron-core
description: |
  Use when creating or editing a Gyro-Tron game (.tat package) - e.g.
  "make a game for the watch", "add a level to pindrop", "port this idea to
  Gyro-Tron", or any task mentioning tat_api.h, games/<id> or .tat files. Covers the
  end-to-end workflow and the hard rules of the platform.
---

# Gyro-Tron game development

You develop games for Gyro-Tron, a round-screen watch (466x466 AMOLED, touch, tilt).
Games are plain C against one header, `tat/tat_api.h`, packed into installable `.tat`
files. The toolkit's CLI gives you the toolchain: `python <plugin root>/cli.py <command>`
where `<plugin root>` is the directory this skill is loaded from, two levels up from
this file's folder (so the skill file's own path names it directly). That copy is the
whole toolchain: its `sdk/` carries the emulator, the packer, `hw_debug.py`, the header
and the console sources. It is already installed - use it as is; never search the
filesystem or neighboring directories for a gyro-tron-dev checkout, and never run a
python tool from one by hand when the CLI covers it.

## The workflow

1. **Design first.** Before code, agree with the user on: the core loop in one sentence,
   the controls (motion by its glossary word - wheel, lean, tip, stick, look, see the
   design skill's `references/motion-glossary.md` - and/or touch; what swipe left and
   PWR do), win/lose, the visual
   idea for a round dark screen. Sketch what each screen shows. This is the one place to
   loop with the user - after it, you drive the whole cycle yourself. If the game has no
   `docs/GDD.md` yet, use the **gyrotron-design** skill first; a change outside its MVP
   goes through the **gyrotron-prod** skill.
2. Work in the project. If the working directory is not a Gyro-Tron firmware tree,
   run `cli.py init` in the repository that holds the work first - it writes a
   `gyrotron.toml` marking that directory as the project. Then `cli.py new <id> <NAME>
   <author> [--accent R G B]` - a working tilt-game skeleton
   appears in `games/<id>/`: `game.json`, `<id>.c` (compiles, runs, demonstrates tilt +
   tap + pause menu + saves + banner), placeholder icon. Everything generated lands in
   the project's `build/`; the plugin and its `sdk/` are read-only and are never
   written into or copied to. The skeleton is
   `"status": "dev"` in game.json: dev games stay out of bulk build/install sweeps (only
   an explicit pack or install by id touches them); the ship checklist flips it to
   `"production"` when done.
3. Read the header, `components/tat_api/include/tat/tat_api.h`, and
   `cli.py constraints` (the platform's hard rules), and one example game -
   `games/echo/` is the reference, its `docs/BRIEF.md` the worked example of the
   per-game brief every game starts with
   (docs/reference/GAME_BRIEF.md: product contract, pages by screen name, save
   layout, tuning knobs in `tune.h`, test hooks). The two conventions a game ships
   from its first build: screens log `screen=<id>_<page>` per transition, and the
   fixture commands go through `tat_dbg` - the build-test skill drives both.
4. Write the game into `<id>.c`. Edit the template; do not start from an empty file.
5. Iterate autonomously - the **gyrotron-build-test** skill owns this loop:
   `cli.py compile <id>` -> `cli.py shot <id> "<script>"` -> look at the PNGs -> fix.
   Repeat.
6. Polish: tones for actions, the banner for GAME OVER / LEVEL N, saves for best scores,
   `keep_awake` only while the player is mid-action. The first playable runs on the
   game's MVP set (`art/mvp/`, copied into `assets/` under the sheets' final names):
   a sheet that exists in `docs/art-prompts/sheets.json` is loaded from `assets/` by
   that name and never drawn in code instead, so the final art replaces it file for
   file. A new sheet is added to the manifest, given a placeholder in `draw.py` and a
   prompt file first. What to draw and which tone belongs to which event is in the
   game's `docs/ART.md` and `docs/SOUND.md`; the final art is produced by the
   **gyrotron-design** skill's art route, with the art source chosen with the user
   there.
7. Ship - the **gyrotron-ship** skill owns the end: `cli.py build`, `cli.py validate`,
   optional `cli.py install` and the on-device chain (`gyrotron-hw`) when a watch is
   attached, then a short report.

## Hard rules (the full list is `cli.py constraints`)

- `#include "tat/tat_api.h"` and libc only. Plain C, no C++. File-scope `const` must be a
  constant expression.
- `begin()` stores the `tat_api_t*`; `update(dt)` then `draw()` every frame; nothing
  allocates per frame; KB-sized state goes through `api->alloc()`, never statics.
- Round screen: keep content inside the circle; canvas is 233x233 palette at scale 2.
- Tap is primary, PWR secondary, swipe left opens the console pause menu, BOOT is home
  (never yours). Pause menu and banner are the console's widgets - use them.
- Screen is static between state changes: dirty flags, not animation loops.
- `id` (lowercase, max 15) is the save namespace - pick it once, pick it right.
- Only the console's frozen C-library list links on the watch - float maths, string and
  memory functions, snprintf, abs/labs. Anything else (qsort, sscanf, ctype, printf,
  double maths like pow, rand) passes the emulator and the packer without a warning and
  then fails to load on the watch. The list is in `cli.py constraints`.
- Set `api_major/api_minor` from the header's `TAT_API_MAJOR/MINOR`.

## House style

4 spaces, 120 columns, braces on the same line, plain names. Comments say *why*, not
what. Everything you write - code, comments, commit subjects - is English.
