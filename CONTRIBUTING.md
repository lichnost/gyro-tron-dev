# Contributing to gyro-tron-dev

MIT licensed. By contributing you agree your work goes out under the same licence.

## The one rule about `sdk/`

`sdk/` is **machine-written**: it is exported from the Gyro-Tron firmware repository by
its export script, and that script is its only writer. PRs against anything under
`sdk/` are closed with a pointer to the firmware repository — fix it there and the next
export carries it. A `sdk/SDK_VERSION` file pins the firmware commit each snapshot was
taken from; an issue report should quote it.

Everything else takes outside PRs:

- `cli.py` — the command-line toolkit; its implementations live in `toolkit.py` beside
  it (with `tatref.py` holding the game template and the constraint digest), so a
  workflow change touches one place.
- `skills/` — the SKILL.md files, with the design skill's `assets/` templates and
  `references/` guides and the pixellab skills' `pixlab.py` beside them.
- The docs at the repo root.

## The acceptance gate

    python selftest.py

Golden-image compare, the frozen export-list parse, the doc-vs-header drift check and
the CLI end to end (a scratch game through `cli.py new`, `list`, `constraints`). It must
pass before any change to `cli.py`, `toolkit.py` or `skills/` is merged. There is no
hosted CI here, so run it yourself on your OS; a change that touches the build is also
checked by hand where it can run:

    python sdk/tools/emu/emu.py shot echo "wait 1; tap 233 233; wait 1; shot check.png"


## House style

The existing code is the specification. Comments say *why*, not *what*. Plain names,
4 spaces, 120 columns, braces on the same line. Documentation describes functionality
as it exists now — no change history in docs or comments; that is what commits are for.

## Scratch artifacts

Anything disposable — emulator runs, screenshots, packed packages, a game being
debugged — lives under `build/` (gitignored). The emulator and packer already write
there; keep throwaway scripts in `build/<name>/` too.
