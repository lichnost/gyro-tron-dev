# The game quality bar

**Status:** reference — the conventions a game is held to, gathered in one place.
[GAME_API.md](GAME_API.md) is the full contract (the ABI, the package, the save
contract, the porting table); this page is the working digest an agent or an external
developer reads before writing code, plus how to test a game with the standalone
toolkit alone.

## The conventions, in one place

- **Screens log their names.** One line per screen transition, `screen=<id>_<page>`,
  lowercase snake, the prefix the game's own id. Flight stages log too, each on the
  change. The packer warns when a `screen=` literal does not carry the package's
  prefix. Details: [GAME_API.md §screen names](GAME_API.md#screen-names-and-debug-hooks-the-conventions-that-make-a-game-testable).
- **Fixtures go through `tat_dbg`.** Deterministic commands that jump into deep state
  through the game's own code paths; the emulator's `dbg` script word calls them. The
  game's brief lists what each command does.
- **The save contract.** Versioned blobs, refuse-not-guess, append-only layouts, a
  committed fixture of real bytes, int keys that never change meaning. A game writes
  only when something ends, never mid-run. Details: [GAME_API.md §the save contract](GAME_API.md#the-save-contract-what-the-game-does-with-what-the-console-seals).
- **Tilt: direction from gravity, rate from the gyro.** Never re-derive a sign: the
  axes are screen-aligned (+x right, +y down), gravity in g, so a game that reads an
  angle reads `atan2` of the gravity vector against its own calibrated neutral and
  every grip gets the same range. Respect `tilt_sensitivity()` — divide whatever the
  game treats as "full tilt" by it. Feed the turn-over-the-frame `rx/ry/rz` to any
  orientation filter, never `gx*dt`.
- **Static screens, dirty flags.** The screen is static between state changes:
  redraw through a dirty flag, never an animation loop spinning in `draw()`. A game
  with continuous motion (scroll, physics) repaints per frame because every frame is
  a state change — and repaints nothing when the pause menu is open. Full-frame
  repaints go through the canvas's own pixel buffer (`canvas_pixels`), not a call per
  pixel.
- **The round screen.** The canvas is 233x233 at scale 2 (every canvas pixel is 2x2
  device pixels). At the bottom (y≈441 device) the visible chord is only ±105 device
  px wide — keep interactive content well inside the circle, and remember the
  corners of the square canvas are cut by the glass.
- **Shared UX is not re-invented.** Tap is primary; PWR is the game's secondary
  action; swipe left opens the console pause menu (sound, RESTART GAME, HOME);
  BOOT is home and never reaches the game. The pause menu and the banner are the
  console's widgets. A game exits only through the pause menu — no self-drawn exit
  buttons. Bold text at scale ≥ 2.
- **Memory discipline.** Nothing allocates per frame; anything KB-sized goes through
  `T->alloc()` in `begin` (freed at `unload`). Fixed arrays with swap-with-last
  removal; decide what happens when an array fills before it does.
- **The frozen export list.** A game may call the api table plus one C library list —
  float maths, string/memory, `snprintf`, `abs/labs`. Anything else (qsort, sscanf,
  ctype, printf, double-only maths, rand) compiles everywhere and fails to load on
  the watch. `cli.py constraints` prints the live list.
- **Silence is a decision.** Games that ship no sound say so in their brief; the
  pause menu's sound row is the console's and stays.

## Testing a game with the standalone toolkit

The firmware repository drives its scenario suites with `tools/playtest.py`; the
standalone toolkit does not carry it, and nothing needs it — the emulator's shot
mode is the same engine underneath. Work from the project directory (the one
`cli.py init` marked, or a repository root), so the relative paths below are the
ones the CLI uses. A game's `tests/scenarios/` suite runs like this:

1. **A scenario is one deterministic run.** A numbered script under
   `games/<id>/tests/scenarios/` in the emu script grammar (`wait/tap/tilt/turn/
   dbg/expect_log/shot/...`), headed by `target <game id>`, `seed <n>`, `title ...`.
   The assertions are `expect_log` lines; the pinned moments are `shot` files.
2. **Run one through the emulator:**
   `python tools/emu/emu.py shot <id> "<steps>" --seed <n> --fresh`
   (or `cli.py shot <id> "<steps>" --seed <n> --fresh`), with the scenario's steps
   verbatim after the header. `expect_log` failing loudly is the suite's assert.
3. **Pin goldens:** once a shot looks right, compare it forever with
   `cli.py shot ... --golden games/<id>/tests/scenarios/goldens` — every shot in the
   run is compared against that directory (a mismatch prints the first wrong pixel
   and writes a diff mask). `--update-golden` re-baselines after an intended change;
   always pin `--seed` in a golden run.
4. **Fixture saves** (`tests/fixtures/`) are seeded by copying the fixture to the
   run's save file first: the emulator keeps saves in `build/emu/<id>/save.txt`
   (`--save-dir` moves it), so a scenario that tests "a returning player" starts
   from the committed bytes. `--fresh` runs without them.
5. **What the script grammar cannot reach** (pure-rule invariants, seeded sweeps,
   winnability pilots) lives behind the game's own `tat_dbg` fixtures: a `checks`
   command runs the cases and logs one line each, and the scenario asserts on the
   summary line. The C cases travel with the game and run in the emulator — the
   same code the watch runs.

The pyramid — save contract, recorded solutions, a winnability bot, balance sweeps —
and who plays what (the independent playtester and reviewer passes a ship ships with)
are described in [GAME_API.md §testing a game](GAME_API.md#testing-a-game-the-pyramid-the-pattern).
