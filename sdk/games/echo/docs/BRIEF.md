# ECHO: game brief

The oldest electronic memory game there is, on a round screen: the watch plays a
pattern of four pads, the player touches it back, one pad longer every round, for as
long as their memory holds. It was built to be the reference game - a whole game in
one small C file against `tat/tat_api.h` alone, and the proof that the packaging
path (pack, install, load) works end to end. Pack: `python tools/mktat.py games/echo`.
API: [docs/reference/GAME_API.md](../../../docs/reference/GAME_API.md); this brief
follows [the per-game brief standard](../../../docs/reference/GAME_BRIEF.md).

## Product contract

- **Touch is the only control.** An earlier version pressed pads by tipping the
  watch toward them, with lives and a strict mode on top; it was clever and it was
  no fun. A memory game is about the pattern, and anything between the player's
  finger and the pad is in the way (a recorded design decision - keep it).
- **A press lands where the finger lands, when it lands.** Pads light on the touch
  itself, not on a finished tap, and a pad the finger stays on stays lit like a real
  button. The launch tap's 450 ms belong to the console (GAME_API §4.2), not to the
  game.
- **Pausing replays the pattern.** Swipe left opens the console's menu; returning
  from it while a round is under way restarts the pattern's playback - pausing must
  not be a way to study it.
- **Nothing punishes.** No lives, no streaks. A wrong pad, or a press over the
  clock, ends the round; the round reached is the score; one tap starts again. The
  clock is generous on purpose: five steps of the current pattern per press, floored
  at what finding a pad by eye needs.
- **There is no last round.** The pattern grows until memory gives out; the 1024-pad
  ceiling is where the array ends, not a goal (nobody gets there).
- **The look is the teaching.** Pads are green, red, blue, yellow going up, right,
  down, left; unlit they are dark enough that a lit one is unmistakable out of the
  corner of an eye - which is how the game is played. The hub says whose go it is
  (WATCH / YOUR GO) and which round it is; nothing else needs explaining.
- **Sound is part of the pattern.** C5, G4, E4, C4 going up, right, down, left - the
  same note every time a pad lights, so ears can play too.

## Pages

Screen names are the `screen=echo_<page>` lines a transition logs
([GAME_API](../../../docs/reference/GAME_API.md#screen-names-and-debug-hooks-the-conventions-that-make-a-game-testable)):

| Page | Shows | Goes to |
| --- | --- | --- |
| Ready (`echo_ready`) | the pads, WATCH THE PADS, the best | Show (a tap) |
| Show (`echo_show`) | the pattern, one pad per step, WATCH | Input (all n played) |
| Input (`echo_input`) | YOUR GO, the round number | Cheer (all n answered) / Lost (a wrong pad or the clock) |
| Cheer (`echo_cheer`) | the pads chase and flash, NEW BEST! / NICE! | the next Show |
| Lost (`echo_lost`) | the pad it should have been, then YOU LOSE and the best | Ready (a tap, after a beat) |

Swipe left is the console's pause menu (sound, restart, best); BOOT is home.

## Module map

- `echo.c` - the whole game: the pad ring drawn as one pass over a pixel map built
  once (a frame is a fourteen-entry colour table over it), the round machine, the
  cheer, the snapshots, the fixture hook. No file is pure logic: the round machine
  is exercised through the emulator, where the real code runs.
- `tune.h` - every feel number, with its why (the tuning knobs below).
- `tests/test_save.py` - the save contract: the pinned snapshot fixture, refusals,
  the int key across a restart.
- `tests/test_solutions.py` - the recorded solutions replayed open loop.
- `tests/bot.py` - the winnability bot and the kid's-hands solve table.
- `tests/solutions/` - recorded winning inputs, one file per seed.

## Save layout

Namespace `echo` (the descriptor's id; never renamed). One int key:

- `best` (i32) - the highest round completed. Written when a round sets a new best;
  survives uninstall and reinstall like every int save.

Sleep snapshot (what deep sleep keeps, GAME_API §4.1), format version 1:

```
byte 0      version (1)
byte 1      best, clamped to 255 - the int save keeps the true number
byte 2      len, the pads this round plays (1..1024)
bytes 3..   len pad indexes, each 0..3 (up, right, down, left)
```

The loader refuses the whole snapshot unless the version is 1, the length matches
the byte count exactly, len is in range, and every pad index is under 4 - a
corrupted snapshot is a fresh game, never half a pattern. A future format bump
appends fields before any new content and refuses nothing it used to load.

## Tuning knobs

All in `tune.h`, each with its why beside it. The ones a playtest reaches for first:

- `ECHO_STEP_TIER` / `ECHO_TIER_ROUNDS` - the playback pacing, quickening in tiers
  every four rounds (0.80 s down to 0.44 s) rather than creeping: a tier is noticed
  and braced for.
- `ECHO_LIT_PART` - a pad is lit for half its step: the same pad twice running reads
  as two flashes, not one long one.
- `ECHO_TURNS_LIMIT_STEPS` / `ECHO_TURN_FLOOR_S` - the per-press clock.
- `ECHO_CHEER_*` - the celebration's shape; a beat between "I did it" and "here is
  a longer one".
- `ECHO_SHOW_LEAD_*` - the breath before a pattern plays (first, next, after pause).
- `ECHO_MAX_DT` - the frame-budget knob: a slow frame is thrown away, not caught
  up, so playback never fast-forwards.

The lose jingle's notes stay in `echo.c` on purpose: a fixed composition, like the
pad colours, not a feel number.

## Test hooks

Screen names: the five in the pages table. Fixture commands, through `tat_dbg` (the
emulator's `dbg "<command>"` script word):

- `stats` - `echo_state best=<n> len=<n> at=<n> phase=<page>`: the state as
  key=value, assertable with `expect_log`.
- `pattern` - `echo_pattern n=<len>: 3 0 1 ...` - the pads the run will play.
- `best <n>` - the best becomes n, saved the way play saves it.
- `round <n>` - jump into round n; the pattern rolls and plays out.
- `win` - the round completes, as the right presses would.
- `lose` - the round is lost, as a wrong press loses it.

The tests (the [pyramid](../../../docs/reference/GAME_API.md#testing-a-game-the-pyramid-the-pattern),
from the repo root; each needs the emulator's compiler):

- `python games/echo/tests/test_save.py` - the save contract, fixture and refusals.
- `python games/echo/tests/test_solutions.py` - `solutions/seed7.txt` replayed open
  loop, six rounds asserted.
- `python games/echo/tests/bot.py --seeds 1-6 --rounds 8 --gate 5` - the kid's-hands
  gate: rounds up to 5 solve at least 80 times in 100. The recorded solution is
  never regenerated by hand (`bot.py --perfect --record-solutions 7 --rounds 6`
  rewrites it, and re-recording must produce the same bytes).

## Known gaps

- Measured in the emulator (2026-12-19): the package is 17.2 KB of code, the
  snapshot 6 bytes, and a scripted run holds its sixty frames a second of game time
  on a plain desktop build. No numbers from the watch yet - the first on-device
  session records them here (frame time at a lit pad is the one that matters; the
  game presents only when something changed).
- The kid's-hands model in `bot.py` (240 ms late, 12 px of aim, a memory that slips
  by a fixed share per pad) is a model, not a measured player: it says where the
  difficulty starts to bite under that hand, not where a person gives up. The gate's
  rounds are set from this model; a playtest on the watch moves them.
- `best` clamps to 255 inside the snapshot. The int save keeps the true number, so
  the display and the launcher never see the clamp - only a resume past round 255
  would, and the round it resumes replays from round 255's best.
- Deliberately absent: tilt (see the product contract), any end to the game, and a
  two-player mode - none of them are owed to anyone.
