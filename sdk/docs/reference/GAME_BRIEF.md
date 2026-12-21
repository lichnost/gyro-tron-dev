# The per-game brief

**Status:** reference - the standard every game's brief follows. `games/echo/docs/BRIEF.md`
is the worked example, small enough to read whole before writing one.

A game's brief is the one document that pins what the game is and how it is built:
its rules and why they are rules, its screens by name, its save format, its tuning
knobs, its test hooks, and what it honestly does not do yet. It lives at
`games/<id>/docs/BRIEF.md`; a small game may fold it into its `README.md` instead.
Its length tracks the game's complexity, not boilerplate - a brief is short when the
game is simple, and every section earns its place.

The house rules for docs apply as everywhere: English, a `**Status:**` line,
declarative (what is, not what changed), code paths from the repo root, and no
references to plans. Decisions are recorded where the reason is not obvious from
the code.

## The skeleton

1. **Intro** - one paragraph: what the game is, who plays it, and what question it
   was built to answer (a proof, a port, a toy for a mechanic). The rest of the
   repo's pointers: the pack command, the API doc.
2. **Product contract** - the rules as imperatives, each with its reason: "touch is
   the only control - a hand holding the case may brush the glass"; "pausing
   replays the pattern - a pause must not be a way to study it". A rule a playtest
   or a mistake produced says where it came from, because a rule without its reason
   gets "simplified" away later. Input conventions name their row of the motion
   glossary when a game reads tilt.
3. **Module map** - one paragraph per file: what it owns, which test covers it, and
   - when it matters - that a file is pure logic: no drawing, no API calls, so a
   host test can run it without the console.
4. **Pages** - the screen/state table: what each page shows, what moves the player
   on, and the machine-readable screen name in backticks (the
   [screen-name vocabulary](GAME_API.md#screen-names-and-debug-hooks-the-conventions-that-make-a-game-testable),
   `screen=<id>_<page>`). The pause menu is the console's and needs no row.
5. **Save layout** - the byte-level contract, mandatory from day one even for a
   tiny game: the int keys and what each means, every blob's or snapshot's format
   version and per-version size, every field, and the refusal rule (what a loader
   that does not recognise the bytes does - always refuse, never guess). The
   contract's full form is in
   [GAME_API.md](GAME_API.md#the-save-contract-what-the-game-does-with-what-the-console-seals);
   the brief states this game's part of it. When a key's meaning changes, the old
   meaning stays here.
6. **Tuning knobs** - the `tune.h` discipline: one header holds every number a
   playtest on the watch might retune, each with what it does and why that value.
   The brief names the header, walks the knobs a reader will want first, and says
   which knob trades against the frame budget. One measured-numbers line lives in
   known gaps (below), not here: numbers go where their date and their hardware are
   recorded beside them.
7. **Test hooks** - mandatory from day one: the game's screen names, its `tat_dbg`
   fixture commands and what each does, and the tests that exist (recorded
   solutions, the winnability bot and its gate, the content-fit lint) with how to
   run them. The
   [testing pyramid](GAME_API.md#testing-a-game-the-pyramid-the-pattern) names the
   layers; the brief says which of them this game ships and where. A game that draws
   text keeps `docs/content.json` beside the brief - every string and the box it
   lives in - and its content test runs the lint
   ([the look standard](LOOK.md); `games/echo/tests/test_content.py` is the shape).
8. **Known gaps** - the honest ledger: measured numbers with where and when they
   were measured, accepted limitations, what is deferred and why. Not a todo dump -
   a reader should finish this section knowing exactly what the game does not do,
   on purpose or not yet.

## Adopting it

New games start from the skeleton. Existing games adopt it on their next touch -
the sections that cost nothing first (pages, test hooks, save layout), the rest as
the work goes - and no game is converted in a bulk pass. The
**gyrotron-core** skill points new games here; the ship checklist asks for the
brief before a game ships.
