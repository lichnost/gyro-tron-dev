# The palette - the widest the renders need

The palette is made once the renders exist and before the finishing, and it is the
widest one the console holds: 256 entries, of which slot 0 is the console's own black
and transparent one, so 255 are the game's. A finished pixel is then on its own entry
on the watch, and a rim or a carapace is not pulled onto a neighbouring tone by a
narrower palette. This is the default. A game whose look states other conditions - few
colours a sheet, one ramp a material - states them in its prompts, and its palette is
still built this way.

    cli.py art mkpalette <manifest> <set folder> --code <game.c>
    cli.py art mkpalette <manifest> <set folder> --code <game.c> --write-manifest \
        --png <docs/palette.png> --inc <build/palette.inc>

The first run only reports - the slots and the share of the picked files' pixels that
land exactly - and goes to the user before anything is written; the second writes the
palette where it is kept. `--code` names the game's source, where the tool reads the
table (`--table`, `PAL_RGB`) and the colour constants (`--prefix`, `I_`); `--inc` is
the table's rows to paste back into it. Without `--code` no colour is pinned and the
slots go to the sheets alone, so a game that draws with colour constants always
passes it.

Three files are one palette and are kept equal by hand: the table the game installs
with `canvas_set_palette` (before any `sheet_load`), the manifest's `palette` (256
hexes in index order) and the palette picture in the game's docs. The console maps a
colour that is on no entry to the nearest one and says nothing, so a sheet finished on
another palette than the game's is silently re-coloured on the watch; a manifest whose
palette is the game's is what keeps the finishing and the device the same.

## The slots are filled in a fixed order

1. The code colours. Every colour the game draws with by index - HUD, particles,
   rings, a hit-flash remap - stays on the index its constant names, so the constants
   do not move when the palette is rebuilt.
2. The finishing's own colours. Every role hex the finishing paints with - the
   `roles` of a sheet, the `fills` of a bake - goes on a free slot as the manifest
   writes it. A role that is only the prompts' vocabulary is not an entry.
3. The sheets' colours. Every colour of the files `picks.json` names, in RGB565, one
   slot a value, the most pixels first; while slots remain, the colours of the other
   variants. A slot left over keeps the entry it had.

**A colour is one RGB565 value.** The console shows RGB565, so colours are counted
after that quantization, a value is placed once, and its slot holds the expanded RGB565
bytes. Two source colours that differ only below RGB565 are one entry, and no two
entries share a value: a pixel's index must not depend on which of two equal entries a
snap meets first. Black is slot 0 and is not placed again - the console keeps that
index transparent whatever is passed.

**What does not fit is rare, and is snapped.** The picked files of one set carried 370
RGB565 colours for 221 free slots: the ones left out are the least frequent, and the
finishing snaps them to the nearest entry in CIE Lab, as the console snaps any colour
off the palette. The share of the picked files' pixels that land exactly is the
palette's one measurement and is reported with it (97.8% on that set).
