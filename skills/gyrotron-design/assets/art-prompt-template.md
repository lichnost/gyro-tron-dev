# Prompt template: <name>

One or two sentences on what the sheet is in the game and what is fixed about it (a
pivoting part, a baked sheet, a byte budget).

## Parameters

| Name | Value | Notes |
|---|---|---|
| tool | <the call under the generator sections> | one attempt a sheet, retries on a failed check |
| width | <canvas width> | the size a picture is generated at; the game's cell when they differ |
| height | <canvas height> |  |
| cell | <cell> | the finished sheet's frame |
| frames | <count> | one row of equal frames |
| palette | <none, or the roles by name> | how the palette reaches the sheet |
| init | <the sketch, a draft, or none> | the picture the call starts from |
| seed | <seed_base + offset> | the render pass; the local pass has its own line |
| <generator> seed | <number> | a line a generator |
| <generator> route | <text, the zone sketch, an inpaint> | see `mvp.sketch_route` in the manifest |

## Prompt body

<The brief, self-contained: the object, the style statement, the palette by role with
hex values, the canvas as a pixel grid, the silhouette, the states, the facing and the
anchor, the format, the feel. On the sketch route it says of every zone what it
becomes, in the words of the sketch's legend.>

## Sketch

`art/mvp/sketches/<name>.png` - the zone sketch of the MVP set: what zones it has.
Its legend is `mvp.legend` of this sheet in `sheets.json`.

## <Generator> prompt

The call of the local pass, ready to send: the tool, the route, the quality, the seed,
and the text in a block. Iterations are not kept here - they are in the pass's log.

    <the text sent to the model>

## <Generator> call

The call of the render pass, ready to send: the tool and its frozen parameters.

    <the call>

## Generation log

| Date | Sheet | Generator | Seed | Prompt used |
|---|---|---|---|---|
| <date> | <name>.png | <generator> | <seed> | current body |

## Prompt snapshots

### <date> - <what changed since>
<verbatim earlier prompt>
