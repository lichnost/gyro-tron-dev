---
name: gyrotron-build-test
description: |
  Use when building, testing, debugging or visually checking a Gyro-Tron game - any
  "compile it", "run it in the emulator", "take a screenshot", "why doesn't it work",
  or a code-fix-retry loop on a game in games/<id>.
---

# The build-test loop

You own this loop. Run it as many times as needed without asking; show the user the
result, not the intermediate failures (unless you are stuck).

Work in the project, never in the plugin: if the game is not in a Gyro-Tron firmware
tree, `cli.py init` has marked the repository that holds it (a `gyrotron.toml`), and
the `games/<id>/` sources and the `build/` output all stay there. The plugin and its
`sdk/` are read-only. `cli.py` is the loaded plugin's own copy (two levels above this
file's folder) - never search the disk for another gyro-tron-dev checkout.

## The loop

1. `cli.py compile <id>` - the fastest honest build check (the emulator compiles the
   game's real C against the firmware's own canvas, font and API host; no xtensa needed).
2. `cli.py shot <id> "<script>"` - runs the game headless, deterministically, and writes
   PNGs; **Read the PNG paths it returns and actually look at them.** You have vision;
   judging "does this look right" is your job, the tool only captures.
3. Fix, repeat. Three failed fixes on the same symptom: reread the API in
   `components/tat_api/include/tat/tat_api.h` and an example game under `games/` before
   trying again.

## Screenshot scripts

Screen is 466x466, origin top-left, centre (233, 233). Steps, `;`-separated:

```
wait <s>                tap <x> <y>           touch <x> <y>  /  release
swipe <x0> <y0> <x1> <y1> [s]                 button b [s]          hold b / letgo
turn <deg>              pitch <deg> (+ looks down)                  yaw <deg> (look around)
tilt <ax> <ay> <az>     (gravity in g)
shot <file.png>         sheet <file.png>      (every shot so far, tiled)
wait_pixel <x> <y> <#hex> [tol] [timeout_s]   run frames until the pixel matches
wait_log "<regex>" [timeout_s]                run frames until the game logs a match
expect_log "<regex>" [timeout_s]              the assertion form: must arrive within the
                                              limit; everything up to it is consumed, so
                                              the next expect_log checks what came after
dbg "<command>"                               a fixture command through the game's tat_dbg
                                              hook (what each command does is the brief's to
                                              say); fails the script if the game has none
```

Two conventions (docs/reference/GAME_API.md) make a game assertable in here, and a
new game should ship both from its first build:

- **Screens log their names**: one `screen=<id>_<page>` line per transition, so a
  script asserts where the game is with `expect_log "screen=..."` instead of pixels
  (`mktat.py` warns when a `screen=` literal lacks the package's own prefix).
- **Fixtures go through `tat_dbg`**: commands that jump into deep state through the
  game's own paths (`echo` has `stats`, `pattern`, `best <n>`, `round <n>`, `win`,
  `lose`) - a scenario reaches round 12 with `dbg "round 12"` instead of replaying
  eleven rounds of taps.

Same script + same `--seed` = same pixels every time - that is what makes a shot a
regression test. Saves persist between runs in `build/emu/<game>/save.txt`; pass
`--fresh` to start clean. `--env EMU_BATTERY=55 --env EMU_CHARGING=1` sets the battery
the console screens show. `--asset <sheet>=<path>` stands a file in for one the game
packages - how a candidate art set is looked at in the game before it is promoted
(the **gyrotron-design** skill's art route); `assets/` is never touched.

Prefer `wait_pixel`/`wait_log` over hardcoded `wait`s: scripts keyed to what is on
screen (or to the game's own log lines) survive retiming and reroll tweaks; fixed
waits break whenever the game's RNG consumption or state timing moves (the duckhunt
suite's fixed waits produced two false failures and needed retuning after every
tweak). A `wait_*` timeout fails the run loudly instead of capturing the wrong
moment - that is the point.

## Golden regression

Once a shot looks right, make it an assertion: `cli.py shot <id> "<script>" --golden`
compares every shot against `games/<id>/tests/golden/<name>.png` (mismatch count, first
mismatching pixel, and a diff mask PNG showing what moved). Re-baseline after an
intended change with `--update-golden`. Always pin `--seed` in golden runs; the default
tolerance is 0 because the emulator is deterministic (`--golden-tol` when a pixel is
legitimately nondeterministic). A suite of golden shots is the difference between
"checked by eyeballing" and "checked".

## Telemetry and autopilot before tuning

For a game where aiming, tilt or probabilities matter, build the instrumentation
FIRST, then tune gameplay numbers by reading it - blind angle-tuning through
screenshots wastes hours (the duckhunt lesson). The pattern: game-owned preprocessor
switches built through the tool's `--define` flag (a separately named library, so
a test build is never mistaken for the game):

- a telemetry define (`DH_DEBUG`-style) that logs positions/aim/state a few times a
  second through `T->log()` - `wait_log` then asserts on it, and the returned log
  carries the trace;
- an autopilot define (`DH_AUTOPLAY`-style) that plays end-to-end rounds and prints
  hit stats - for soak runs (`autoplay for N minutes, tally outcomes`) that would
  otherwise need a human.

Neither define ships: the packaged build never gets `-D` flags.

## The testing pyramid for a game

A game with real mechanics ships host tests, cheapest first, all of them running the
game's real code through this emulator (docs/reference/GAME_API.md, the testing
pyramid; `games/echo/tests/` is the worked example to copy):

1. **The save contract** - a committed real blob compared byte for byte, refusals
   tested, int keys proved across a restart (`test_save.py`).
2. **Recorded solutions** - a perfect player's exact input recorded once per seed
   (`bot.py --perfect --record-solutions <seed>`), replayed open loop with every
   round asserted (`test_solutions.py`). Breaks loudly on the exact round a pacing
   or rules change broke.
3. **A winnability bot over a modelled hand** - lag, aim error, an imperfect memory
   (`bot.py`); its per-round solve table is the difficulty metric, `--gate N` makes
   "rounds up to N stay ≥80% solvable" a pass/fail check.
4. **Anti-funnel and balance sweeps** - where the design says a kind of player must
   fail, a sweep proves it; rejected tuning candidates get recorded with the reason
   in the brief's known gaps.

Record once, replay forever: a solution file never needs regenerating unless the
game's own rules changed - and then the replay fails first, on the exact round.

Console screens (not games) work too: game_id `@boot`, `@power`, `@hold`, `@home`,
`@update` - useful when your game touches the launcher's world (icons, saves, sleep).

## What the emulator can and cannot tell you

It is pixel-exact for drawing, honest about API misuse (the firmware's own code runs), and
its log echoes every `T->log()` the game makes - read it for state traces. It cannot tell
you how tilt *feels* in a hand, how fast the watch runs it, or whether the loader accepts
the `.tat` - for the first two, say so in your report; for the last, use
`cli.py build` + `cli.py validate` (the **gyrotron-ship** skill).

## Memory pressure

Allocation bugs can be invisible on the PC and crash the watch. Two environment knobs,
both off by default (goldens stay byte-exact):

- `--env EMU_HEAP_MB=32` (C-Dogs) runs the game's real heap shim instead of libc,
  with an arena of that size; exhaustion fails the run with one clear line instead of a
  watch-side panic. Host pointers are 64-bit, so the arena that plays here is bigger
  than the watch's 4 MB - use it to exercise the allocator, not to measure the budget.
- `--env EMU_PSRAM_MB=20` budgets the console's own allocations; refused asks reach
  the eviction hook and any step-down ladder the game has.

When the watch crashes with a heap-looking panic, reproduce it here first - the
**gyrotron-hw** skill owns the on-device half of that loop.

You changed anything under `tools/emu/`? Run one shot of a DIFFERENT game than the one
you were debugging - the emulator is shared infrastructure, and its regressions are
silent until someone else's suite fails.
