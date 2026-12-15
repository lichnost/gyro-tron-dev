# MVP art: placeholders and zone sketches

At the MVP milestone a game runs on its own art set before a single picture is
generated: a placeholder for every MVP sheet, a zone sketch for every sheet, and a
complete prompt file for every sheet. The first playable is played on it, and the final
art is generated later from the same three.

**No image is generated at this stage** - neither by a local model nor by a paid
service. Generation is a later milestone with its own budget; the MVP stage draws.

## What is in the MVP set

```
games/<id>/
  assets/                      # what the package carries: the placeholders, under the sheets' final names
  art/mvp/
    draw.py                    # the game's own script: draws everything below from the manifest
    placeholders/<sheet>.png   # the placeholder: the finished sheet's name, format and size
    sketches/<sheet>.png       # the zone sketch: one flat colour a zone, the picture generation is given
  docs/art-prompts/
    sheets.json                # the manifest: geometry, and an `mvp` block a sheet
    <sheet>.md                 # the prompt file of a sheet, complete
```

| Sheet class | The placeholder | The sketch | The sketch route |
|---|---|---|---|
| `background` | its zones in the ground's tones: the field, the calm disc, the rim, the anchors, the flat widget zones - and whatever the game bakes into it | the same zones, one colour each | always |
| `sprite`, `cycle`, `strip`, `fx` | the thing's silhouette in its palette roles, at its cell's size, in its frames | the silhouette's parts, one colour each, on magenta | if the text route fails |
| a pivoting part | the part with its pivot where the manifest puts it | the same, on magenta | always |
| UI (frames, panels, buttons) | its shape with its exact slots and holes | the same, on magenta | always |
| `icon` | the emblem as flat shapes on its lattice, inside the packer's byte budget | the same, on magenta | always |

Several sheets may share one sketch when their layout is the same (every biome of one
ground geometry).

## A placeholder

A placeholder is a working sheet, not an empty file. It holds to:

- **The final name, format and size.** It is what `assets/` carries at M1; the final
  sheet replaces it file for file and the code does not change. The game loads it by
  name from the first line of code - a sheet that exists in the manifest is never
  drawn in code instead.
- **The manifest's geometry.** A pivot, an anchor, a slot or a hole sits where the
  manifest puts it, to the pixel: the placeholder is how the geometry is tested before
  the art exists.
- **The palette roles.** Every pixel is a role of `mvp.fill`, so the game's palette,
  its value order and its contrast against the field are the final ones from the first
  frame. Hard alpha, hard edges, no anti-aliasing, one connected piece a cell.
- **A silhouette that reads.** The shape is the thing simplified - a tower is a disc
  with a ring, a fly a thorax with two wings - never a filled rectangle: the game is
  judged by what the player can tell apart. Its value stands off its field; the
  grayscale test passes on placeholders or the palette is wrong.
- **Frames that differ where the game tells them apart.** A cycle's frames move by a
  unit or two; a state the code selects by frame index (a lit fuse, an open gate) is
  visibly different in its frames.

A sheet the game does not load at the MVP (one baked into a background, one a later
milestone draws) gets a placeholder too when it is in the manifest: the set is the
whole design's skeleton, and the baked sheet is drawn into the placeholder it is baked
into.

## A zone sketch

The sketch is the layout picture a generation is given (`edit_image` over it; the
init of a render). It is read by a model, so it carries only what a model can keep:

- **One flat colour a zone**, hard edges, no gradients, no texture, no outlines.
- **No text, no numbers, no labels** inside the picture: a model draws the word it
  reads. The legend is beside the picture, never in it.
- **Magenta (`#FF00FF`) is "nothing here"** - the transparent background of a cell, a
  hole. The brief ends with "keep the magenta background flat and unchanged".
- **The game's geometry, exactly**: the calm disc, the anchors, the pivots, the widget
  zones at their manifest coordinates, scaled up as one block.
- **A legend in the manifest**: `mvp.legend`, one line a colour - the colour, the zone,
  what it becomes in words. Every sentence of a prompt body that says what a zone
  becomes has a line there, and every colour in the sketch has a line.

A sketch is not drawn by hand in an editor unless a shape cannot be written down:
it comes from the same script as the placeholder, at a larger scale, so the two cannot
disagree about the layout. A sketch the pass corrects (an anchor moved, a slot added)
is made the same way - as shapes from the manifest's numbers - and lives in the set
folder's `kokon/sketches/`; the MVP sketch stays the call's input, untouched.

## The script

`art/mvp/draw.py` is the game's own; its shapes are thought out per game. What every
one of them shares:

- It reads `docs/art-prompts/sheets.json` and draws every sheet that has an `mvp`
  block; a size, a frame count, a pivot or a zone is taken from the manifest, never
  typed into a shape.
- One set of shapes, drawn twice: at the game's scale in `mvp.fill` (the placeholder)
  and larger in `mvp.legend` (the sketch). A part without a `fill` line is an error -
  that is the registration check.
- Deterministic: the same manifest gives byte-identical pictures. A change is a rerun,
  and the placeholders in `assets/` are copied from `art/mvp/placeholders/` by the
  same run or by hand, file for file.
- It needs nothing but Pillow (and numpy where a disc is easier as a matrix); it
  lives with the game and is kept - it is the source of the set, not a scratch file.
- An asset name is at most 15 bytes; the launcher icon stays inside its byte budget.

## The `mvp` block

In `sheets.json`, inside a sheet's entry:

```json
"mvp": {
  "status": "mvp",
  "placeholder": "art/mvp/placeholders/barrel.png",
  "sketch": "art/mvp/sketches/barrel.png",
  "sketch_route": "always",
  "fill": {"ink": "ink", "steel": "metal", "window": null},
  "legend": [
    {"colour": "#FF00FF", "zone": "window", "becomes": "an open hole: the game draws into it"},
    {"colour": "#52718B", "zone": "steel", "becomes": "the straight steel barrel"}
  ]
}
```

| Key | Meaning |
|---|---|
| `status` | `mvp` while only a placeholder exists; `final` once a finished sheet is in a set folder |
| `placeholder`, `sketch` | the two pictures, from the game's folder |
| `sketch_route` | `always` (backgrounds, pivoting parts, UI, the icon) or `fallback` (the text route first, the sketch when it fails) |
| `fill` | part -> palette role of the placeholder; `null` is a hole |
| `legend` | a line a colour of the sketch: the colour, the zone (a geometry zone, or the name of a part), what it becomes |

The status is repeated in ART.md's production log, the one place a reader looks to see
what `assets/` carries.

## What the stage does not do

- It does not generate: no local model, no paid call, no concept render of a sheet.
  The concept art prompt in ART.md is written, not run, unless the user asks for the
  one concept picture. Generation is the art route's work
  (`references/art-pass-local.md` and on), with its own budget.
- It does not judge a placeholder as art. It is looked at as the game shows it - in
  the emulator, over its field, at its size - for silhouette, value and place. The
  placeholders carry the layout, the palette roles and the geometry, not the finish:
  what a finished picture is judged on (a rim drawn rich, a calm zone quiet) a
  placeholder does not meet by design, and ART.md names which parts are
  placeholder-grade on purpose.
- It does not write a prompt after the fact. The prompt file of a sheet is finished
  before its placeholder is looked at, so the placeholder is checked against what the
  sheet will be, not the other way round.
