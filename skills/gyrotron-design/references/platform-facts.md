# Platform facts for a concept

The numbers that shape a Gyro-Tron game concept before any code exists. The full
constraint digest is the toolkit CLI's `constraints` command (`cli.py constraints`);
this page holds only what a
designer needs, each with what it means for the concept.

## The screen

Round, 466x466: a circle inscribed in the square, so about 21.5% of the square is not
there. Visible chord width at an offset from the centre:

| Offset from centre (px) | Visible chord (px) |
|---|---|
| 100 | 421 |
| 150 | 357 |
| 180 | 296 |
| 200 | 239 |
| 210 | 202 |

The rim only suits arc-shaped or centred elements, and the bottom rows are the
narrowest - about +/-105 px at 208 px down - so nothing interactive lives there.

A game draws on a palette canvas: 233x233 at scale 2 (one canvas pixel is a 2x2 screen
square) or 155x155 at scale 3. Sizes in a concept are canvas pixels; the scale is
stated once per document.

## The facts

| Fact | Meaning for a concept |
|---|---|
| Palette index 0 is transparent in sprites and draws black | Outlines get their own index, never 0 |
| All sheets on a canvas share one 256-entry palette, installed by one `canvas_set_palette` call before any `sheet_load` | The palette is built wide after the renders exist (`references/art-palette.md`); the concept names the roles and the ramps, not a colour count |
| A sheet is equal frames side by side; alpha below half is transparent | One file per object class, one row of frames |
| Left/right facing is `flip_x` | Draw one profile; mirrored poses are not frames |
| The only font is 5x7 ASCII; anything else draws as `?` | Non-Latin text needs its own glyph sheet; lines must fit the chord |
| The icon is 210x210, at most 4096 bytes, PNG with alpha; the launcher does not mask it | One bold subject, high contrast, composed in a circle; square corners show |
| `assets/` is flat, every file in it is packed, names at most 15 bytes | Short stable names; a name is a contract between concept and code |
| A package has at most 64 sections | About 61 assets; group frames into sheets |
| Sound is `tone()` with square, triangle and noise, six voices, one mono PCM stream; no audio files | Sound is a list of events described by character, with starting tone values; recorded audio is a cut-list candidate |
| A sheet the console loads is never drawn in code instead | Everything in the manifest is an asset first; code-drawn shapes are for what moves every frame |

Everything else - the frame contract, memory, input, power - is in
`cli.py constraints`.
