# Asset prompts

One prompt file per sheet, stored at `games/<id>/docs/art-prompts/<name>.md` and
registered in the ART.md Asset prompts section. A prompt is self-contained: whoever
generates the art takes the file whole and needs nothing else from the document - no
"see the style statement", no phrase that only points at another section. Assembling a
prompt from scattered sections is how generated sheets drift from the concept.

Every sheet of the MVP has its file by the end of the design stage, complete: the
body, the parameters, the seeds, the calls. Nothing is generated then - the file is
what a later stage sends. An object outside the MVP gets no file; its prompt is a
promise to draw, kept as a keyword line in ART.md.

## Where a prompt lives

`games/<id>/docs/art-prompts/<name>.md` - one file per sheet, the only copy of that
prompt. The ART.md Asset prompts section is a registry of these files; a file is
hand-edited in place and never duplicated into ART.md, so the two cannot drift. The
skeleton is `assets/art-prompt-template.md`; a file has these parts:

- **Parameters** - one table: the tool, the canvas and the cell, the frames, how the
  palette reaches the sheet (it does not: no generator takes a forced palette - the
  finishing puts the pixels on the game's palette), the init picture, and the seed of
  every pass that has a call below.
- **Prompt body** - the brief, self-contained, copied whole to generate.
- **Sketch** - the sheet's zone sketch of the MVP set and what zones it has; its
  legend is in the manifest.
- **A section a pass** - the call, ready to send, named for the pass it belongs to:
  `## Draft call` (the draft pass: the route, the quality, the seed, the text) and
  `## Render call` (the render pass: the command, its frozen parameters, the seed,
  the retry rule). The tool behind each call is the one the art source chose; the
  call is written in that tool's own form, and the section names stay the passes'.
- **Generation log** - one row per run: date, sheet, generator, seed, and which prompt
  fed it (the current body, or a snapshot below).
- **Prompt snapshots** - the verbatim text of any earlier prompt that generated a
  sheet, stored under its date, so a used prompt is never lost when the body changes.

## What a prompt must carry

Every fact stands inside the prompt body itself, in this order:

- **The object** - the class and one sentence of what it is in the game.
- **Style** - the style statement verbatim, one line, plus the two "it is not"
  statements.
- **Palette** - only the roles the object uses, hex values included, said by role
  ("the player's warm yellow #f4c832, its shaded half #d8a41e"), never by "the palette
  table above".
- **Canvas** - the game's scale, said as the pixel grid: at scale 2 one game pixel is
  a 2x2 block on the 466x466 screen; at scale 3 it is 3x3.
- **Silhouette** - the object read in one sentence: filled black, still recognisable.
- **States** - which frames exist, each marked loop, one-shot or static.
- **Facing and anchor** - one profile mirrored with `flip_x` or "none, symmetric",
  and the anchor point (feet on a ground line, the wheel on the floor).
- **Format** - one centred subject on transparency, hard edges, flat fills, no
  background, no UI, no text, no watermark; a sheet is one row of equal frames.
- **The feel** - one phrase of what the object does to the eye (a warm bright disc, a
  jagged warning), so the generator shades and poses with intent instead of by
  default.
- **The zones, on the sketch route** - of every colour of the sketch, what it becomes,
  in the words of the legend; and that the magenta stays flat magenta.

The body of a skeleton:

```
<object> sprite for a <genre> game, drawn on the watch's internal canvas (<233x233 at
scale 2 / 155x155 at scale 3>): every game pixel is a crisp <2x2 / 3x3> block on the
466x466 screen. Hard edges, flat fills, no anti-aliasing, no gradients, no shadows,
no glow unless noted.

STYLE: <the style statement, verbatim>. It is not <negative 1>; it is not
<negative 2>.

PALETTE: <the roles this object uses, hex included, by role>.

THE OBJECT: <what it is in one sentence>. Reads as: <silhouette, one sentence>.
Feels: <one phrase>. States: <each marked loop / one-shot / static>. Facing: <one
profile, mirrored / none, symmetric>. Anchor: <the point the draw position names>.
<Detail ceiling, if any: what stays plain.>

FORMAT: one centred subject on a transparent background; the sheet is one row of
equal <WxH> frames, <N> frames.
```

The icon follows the same rules at 210x210: one bold subject composed inside the
inscribed circle, transparent corners, no text - and, when packed, at most 4096
bytes; the generator sees the circle and the budget, the finishing keeps them.

## The manifest

`sheets.json`, beside the prompt files, is where the sheets' numbers live once, so a
prompt, a placeholder and a finished sheet cannot disagree about them. Its keys and
its rules are `references/art-manifest.md`; what changes here is what a prompt file
reads: `file` (at most 15 bytes), `class`, `cell`, `frames`, the generation canvas,
the sheet's `roles`, the `mvp` block. A size is changed in the manifest first; the
prompt's Parameters table, the placeholder and the code follow.

## Judging the result

The verdict on every generated picture is a person's - the eye scores it, names the
defects, and the user approves it; nothing is picked without an explicit yes
(`references/art-pass-draft.md` for the draft's five criteria, `references/art-pass-render.md`
for the render). Everything the spec says and the prompt does not carry is a missing
fact in the prompt, not the reader's fault - a prompt that needs the rest of the
document has already failed. Every run that keeps a sheet is recorded in the file's
generation log; a sheet whose prompt text is not stored did not happen.
