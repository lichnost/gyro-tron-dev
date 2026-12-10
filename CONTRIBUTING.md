# Contributing to gyro-tron-dev

MIT licensed. By contributing you agree your work goes out under the same licence.

## The one rule about `sdk/`

`sdk/` is **machine-written**: it is exported from the Gyro-Tron firmware repository by
its export script, and that script is its only writer. PRs against anything under
`sdk/` are closed with a pointer to the firmware repository — fix it there and the next
export carries it. A `sdk/SDK_VERSION` file pins the firmware commit each snapshot was
taken from; an issue report should quote it.

Everything else takes outside PRs:

- `mcp/` — the optional MCP server, its resources, and `selftest.py`.
- `cli.py` — the command-line toolkit; it reuses `mcp/server.py`'s implementations, so
  a workflow change touches one of them, not both.
- `skills/` — the six SKILL.md files, with the design skill's `assets/` templates and
  `references/` guides beside them.
- The docs at the repo root.

## The acceptance gate

    python mcp/selftest.py

Golden-image compare, the frozen export-list parse, the doc-vs-header drift check and
the MCP protocol over stdio. It must pass before any change to `mcp/` or `skills/` is
merged. There is no hosted CI here, so run it yourself on your OS; a change that touches
the build is also checked by hand where it can run:

    python sdk/tools/emu/emu.py shot echo "wait 1; tap 233 233; wait 1; shot check.png"


## House style

The existing code is the specification. Comments say *why*, not *what*. Plain names,
4 spaces, 120 columns, braces on the same line. Documentation describes functionality
as it exists now — no change history in docs or comments; that is what commits are for.

## Scratch artifacts

Anything disposable — emulator runs, screenshots, packed packages, a game being
debugged — lives under `build/` (gitignored). The emulator and packer already write
there; keep throwaway scripts in `build/<name>/` too.
