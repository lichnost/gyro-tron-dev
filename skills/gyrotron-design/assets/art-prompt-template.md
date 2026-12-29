# Prompt template: <name>

One or two sentences on what the sheet is in the game and what is fixed about it (a
pivoting part, a baked sheet, a byte budget).

## Parameters

| Name | Value | Notes |
|---|---|---|
| tool | <the call under the pass sections> | one attempt a sheet, retries on what the eye names |
| width | <canvas width> | the size a picture is generated at; the game's cell when they differ |
| height | <canvas height> |  |
| cell | <cell> | the finished sheet's frame |
| frames | <count> | one row of equal frames |
| palette | none | no generator takes a forced palette; the finishing puts the pixels on the game's palette |
| init | <the sketch, a draft, or none> | the picture the call starts from |
| seed | <seed_base + offset> | the render pass; the draft pass has its own line |
| draft seed | <number> | the draft pass (`references/art-pass-draft.md`) |
| draft route | <text, the zone sketch, an inpaint> | see `mvp.sketch_route` in the manifest |
| render seed | <number> | the render pass (`references/art-pass-render.md`); retries add 100 |

## Prompt body

<The brief, self-contained: the object, the style statement, the palette by role with
hex values, the canvas as a pixel grid, the silhouette, the states, the facing and the
anchor, the format, the feel. On the sketch route it says of every zone what it
becomes, in the words of the sketch's legend.>

## Sketch

`art/mvp/sketches/<name>.png` - the zone sketch of the MVP set: what zones it has.
Its legend is `mvp.legend` of this sheet in `sheets.json`.

## Draft call

The call of the draft pass, ready to send in the art source's chosen tool's own
form: the route (text, the sketch, or an inpaint), the quality, the seed, and the
text in a block. Iterations are not kept here - they are in the pass's log.

    <the text sent to the model>

## Render call

The call of the render pass, ready to send in the chosen renderer's own form: the
command, its frozen parameters
(`references/art-pass-render.md`), the seed, and the retry rule - a retry changes one
thing, the seed or the strength by 100.

    <the call>

## Generation log

| Date | Sheet | Generator | Seed | Prompt used |
|---|---|---|---|---|
| <date> | <name>.png | <generator> | <seed> | current body |

## Prompt snapshots

### <date> - <what changed since>
<verbatim earlier prompt>
