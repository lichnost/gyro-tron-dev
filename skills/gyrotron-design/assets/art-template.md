# ART: <game name>

The art concept, written before anything is drawn. The art route produces from it alone
(`references/art-pass-draft.md` and on), so it must be enough on its own. All sizes are
targets in canvas pixels at the stated scale; the manifest `docs/art-prompts/sheets.json`
holds them once they are fixed, and the production log at the bottom records actuals.

## Style statement
One line, 5-7 sensory keywords - shape, light, temperature, density, mood - then two
"it is not" statements. Say it as a picture, not a list of techniques: the light, the
shapes, what the first glance feels like. If it cannot be said in one vivid sentence,
the style is not decided yet.
*Example: chunky shapes, few colours, warm on cold dark, big silhouettes, arc HUD. It
is not pixel-realistic; it is not busy.*

## References
Each with what is borrowed from it: palette, shapes, density - and the mood it carries
into this game. One evocative reference is worth a shelf of names.

## Constraints that drive the style
The circle, the black background, tilt, daylight readability, the canvas scale
(233x233 at scale 2, 155x155 at scale 3). The numbers are in
`references/platform-facts.md`.

## Order of reads
Per object class: silhouette, then one or two colour blocks, then detail or none.
*Example: the ball reads as a bright disc, then its shaded half, then nothing.*

## Shape, line and detail rules
Outline policy, line weight, detail ceiling - where detail is allowed and where the
object stops.

## Palette by role
One row per role - a role is what a colour is for, not which object owns it. Grayscale
luminance is `0.299R + 0.587G + 0.114B`; sort by it before looking at hues. The roles
are the vocabulary the prompts and the finishing speak: the prompts name the ramps
("steel night -> steel mid -> steel shine", hex included), and the watch's palette
itself is built wide after the renders exist (`references/art-palette.md`) - what the
design fixes here is the value structure, not a colour count.

| Role | Hex | Grayscale | Used for |
|---|---|---|---|

## Scenes
One row per game state. Name each state's emotion - the breath before the run, the
sting of the miss - not only what is on screen; that emotion is what a scene
illustration must carry.

| Scene | On screen | The one thing to understand | What carries it | Timing | Sound cue |
|---|---|---|---|---|---|

## Layer order
Back to front, by name - what draws over what.

## Safe area
What sits at the centre, on the ring, on the rim. The chord narrows fast
(`references/platform-facts.md`); nothing interactive on the bottom rim.

## HUD
| Element | Place | Size | Colour | States | Overlay or in-world | Console widget or own drawing |
|---|---|---|---|---|---|---|

## Objects
One block per class - this is the spec a sheet is drawn from. Only MVP objects get a
full block; an object outside the MVP gets a keyword line and its palette roles.

*ball*, *gate*, *hazard* - one block each:
- File: `<name>.png` - one file per class, name at most 15 bytes
- Canvas scale and frame size, frame count, one row of frames
- States: each marked loop, one-shot or static
- Facing: one profile, mirrored with `flip_x` - or "none, symmetric"
- Anchor: the point in the frame that the draw position names
- Colours: the palette roles used
- Silhouette: one sentence

## MVP art
The MVP set, `games/<id>/art/mvp/` (`references/mvp-art.md`): a placeholder and a zone
sketch for every sheet, drawn by the game's own `art/mvp/draw.py` from the manifest
`docs/art-prompts/sheets.json`, and no generated picture. The placeholders are what
`assets/` carries until a final set exists. One row a sheet: what its placeholder is,
by palette role, and whether its sketch is always given to the generation or only when
the text route fails. Then what the placeholders carry on purpose, and what they do
not (the finish is judged on the final set, not here).

| Sheet | The placeholder, by palette role | Takes a sketch |
|---|---|---|

## Asset prompts
One prompt file per sheet, kept under `docs/art-prompts/` beside this document and
listed here as a registry - the file is the only copy of a prompt, hand-edited in the
file, never duplicated into ART.md so the two cannot drift. Each file carries the
Parameters table, the self-contained body (style, palette with hex, canvas, silhouette,
states, facing, anchor, format, feel - `references/asset-prompts.md`), the sheet's zone
sketch, the `## Draft call` of the draft pass and the `## Render call` of the
render pass - both filled in the art source's tools' own form - and a generation log
that records every run -
date, sheet, generator, seed and the prompt that actually fed it - and verbatim
snapshots of any earlier prompt that generated a sheet. Every sheet of the MVP has its
file complete before the first playable; an object outside the MVP gets no file - its
prompt is a promise to draw. `docs/art-prompts/sheets.json` is the manifest
(`references/art-manifest.md`): the sheets' sizes, frames, pivots and geometry, and
each sheet's `mvp` block.

- `docs/art-prompts/sheets.json` - the manifest
- `docs/art-prompts/<name>.md` - one per sheet: ball, spike, and the icon

## Tiles and backgrounds
Tile size, tiling rule, count of unique tiles, contrast ceiling, what never appears in
a background.

## Effects
One line each: what it looks like, which frames or shapes, how long - and the feel of
it: a flinch, a pop, a bloom.

## Icon concept
One bold subject composed in a circle, high contrast, no thin rings on dark - the
launcher shows the PNG unmasked, so square corners show. 210x210, at most 4096 bytes.
The subject is the game's emblem: one shape that is also its mood, legible at a glance
and alive at thumbnail size. The icon is an asset too: its prompt file lives in
`docs/art-prompts/icon.md` and stands in the Asset prompts registry.

## Concept art prompt
The prompt, assembled from the sections above by `references/concept-art-prompt.md`,
that an image-generation model turns into one picture: a frozen moment of play on the
round 466x466 AMOLED screen, rendered on the game's internal canvas scale (233x233 or
155x155), in this style, with this palette by role, carrying the Feel from the GDD.
Write it to be felt: the sentences a generator turns into pixels are the same
sentences that turn a reader's eye into the game.

## Art source
How the final art is made, chosen with the user before the route runs and never
assumed. Per pass - the draft pass, the render pass - the tool that fills it: a
generation tool or skill the user names (an installed skill, an MCP tool, a local
model, a paid API), the user's own pictures for that pass, or the pass skipped. A
named skill is loaded and its own rules govern its calls; the route's shape - the
manifest, the prompt files, the set folder, the logs, the person-judged gates - is
the same whatever fills a pass. `pending` until the choice is made; a game can stay
on the MVP placeholders and ship without a final set.

| Pass | Source | Notes |
|---|---|---|
| draft | <pending / the tool or skill / user-provided / skipped> | |
| render | <pending / the tool or skill / user-provided / skipped> | |

## Production log
Actual values as sheets are made, next to the targets. The Final prompt column names
the file whose block generated the sheet. Status is `mvp` while only a placeholder of
the sheet exists and `final` once a finished sheet of a set folder is the one in
`assets/` (`references/art-finish.md`).

| File | Target frames | Actual frames | Status | Final prompt | Note |
|---|---|---|---|
