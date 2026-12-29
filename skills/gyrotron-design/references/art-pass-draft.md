# Pass 1 - the draft pass

The draft pass carries the work: every sheet is refined here until a picture passes
by eye. The tool is the image generator chosen with the user at the art source step
(the design skill's step, recorded in ART.md) - a local model, a paid API, a host
skill or MCP; its own skill or documentation governs how its calls are made, this
page is the route. Three capabilities are named below; use the ones the chosen tool
has, and lean on the remedies where it lacks one:

- text to picture (the text route);
- a picture plus an instruction (the sketch route, an image-to-image edit);
- a mask plus an instruction (an inpaint, for corrections).

A tool without an inpaint falls back to the loop: another iteration, or a hand edit
(`hand/`, `references/art-set.md`). Send calls one after another - most generation
servers queue parallel ones.

The pass leaves, in the set folder (`references/art-set.md`):

- `draft/<sheet>.png` - the picked picture of every sheet, the downscale, never the
  raw return;
- `draft/iterations/` - every other state, one folder a sheet: the raw return
  `<sheet>_i<N>_raw.png` and, when kept, its downscale `<sheet>_i<N>.png`;
- `draft/sketches/` - a zone sketch made or corrected during the pass: a picture the
  MVP set does not have (a plain MVP sketch, or a mechanical resize of one, stays out);
- `init/<sheet>.png` - the picked picture on the sheet's canvas, the render pass's
  input;
- `draft-log.json` - every call, written by `cli.py art passlog`.

Sets made before the passes were named by role keep the generator's name in the
folder and the log (`kokon/`, `kokon-log.json`); the shape is the same, and a new
set uses the role names.

## Routes

| Route | Capability | For |
|---|---|---|
| text | a picture from a brief | everything that is one object or a scene |
| layout sketch | an edit of a flat colour zone sketch - the sheet's sketch of the MVP set (`art/mvp/sketches/`), or a corrected one made the same way | **every UI element** (frames, panels, buttons, bars), pivoting parts, the launcher icon, and a scene whose text-route picture keeps breaking a fixed layout |
| inpaint | a masked edit, on a picture that is right except in one place | a correction: a thing at the wrong place, an empty place that should carry something |

**UI elements always take a sketch.** A frame, a panel or a button has an exact shape
and exact slots; written as text its proportions and its holes come back guessed. The
sketch is flat colour blocks at the game's own geometry on a magenta canvas; the brief
names each block and ends with "keep every shape exactly where the sketch has it and
the same size; the magenta background stays flat magenta". An icon that is a picture of
a thing (a weapon, an item) is a sprite, not UI: it takes the text route.

A scene sketch carries the game's geometry - one flat colour a zone - and the brief
says what each colour becomes: "the disc in the middle becomes open lawn, the area
around it becomes the dressed rim, the small disc low inside it becomes worn earth".
Those sentences are the lines of the sheet's `mvp.legend`; a sketch made for a
correction (an anchor moved, a slot added) gets its own lines in the prompt file's
`## Draft call`.

**An edit can fix what a prompt cannot.** When a picture is right except for one
place, an inpaint over that place is cheaper and surer than another iteration: the
rest of the picture is kept. The mask is the zone's own disc from the manifest, the
brief says only what the disc becomes and that its surroundings stay as they are. An
inpaint may fail (it redraws more than the mask, or nothing): its result is logged as
`failed` and the next remedy is tried - a smaller mask, or the sketch route.

## The wrappers

Every brief is wrapped; the wrapper is what makes a soft model return drawable pixel
art.

- Object: "Bold and simple shapes, flat colour fills: `<subject>`, drawn on a plain
  flat magenta background, a single object, centred, filling the frame with a narrow
  even margin, every shape a flat colour with hard edges and a crisp dark ink outline.
  Clean 16-bit pixel art on a crisp square pixel grid, no text."
- Strip: the same with "`<N>` separate items in one horizontal row, evenly spaced, all
  the same size, each centred in its own square slot".
- Background: the geometry as a fixed layout, each zone described by what is in it and
  where (a place is named by fractions of the width and the height, never only by
  "the centre") - the open zone plain, the rim item by item ("a richly drawn band ...
  out to every corner"), the anchor a round patch of worn ground, the widget zones
  plain; "even flat lighting, no dark border, no vignette, no text".

## The loop

1. The sheet's brief with the wrapper, one call, the picture downscaled to its cell
   (`cli.py art downscale`, the sheet's `mode`/`key`/`fill` from the manifest) and
   looked at (`cli.py art review preview ... --out look.png`), never the raw return.
2. The eye scores five criteria 0-5 - identity, orientation, composition, palette,
   detail - and names the defects.
3. **A picture passes when the eye names no defect and every score is at least 4.**
   The verdict is a person's: yours looking at the looking image, and the user's on
   what you show them.
4. On a defect: one remedy, one brief change, the same seed, the next iteration. At
   most 4 iterations a sheet; each one recorded with
   `cli.py art passlog <set folder>/draft-log.json add ...` (a corrective inpaint with
   `... edit ...`). The log refuses a "pass" that is not the eye's in full: no defects
   named, every score at least 4.
5. The passing picture goes to the user for an explicit approval. An approved picture
   is picked and `k` is its index; a rejected one returns to step 4 with what the
   user named. The log records the pick with the user as its judge.
6. A sheet unconverged after 4 takes its best picture to pass 2 with its refined
   brief, or the render pass without an init.

Seeds: `seed_base + sheet offset` (`6000 + offset` on the text route, `6100 + offset`
on the sketch route, `7100` and `7200 + offset` for the first and second inpaint).
A sheet's iterations share a seed: the brief changes, not the noise.

## Looking

- A sprite is looked at over the field it will sit on, at no less than x4.
- A cycle is looked at as one row: every frame cropped to its content and brought to
  the same size, at no less than x4. At x1 a clip's defects (a fragment of the clip's
  own background left on a frame, a limb that vanishes) are invisible.
- A background is looked at whole and then around each anchor, with the manifest's
  geometry drawn over it (`review.py`'s over-background sheets do this for a set).

What the eye sees and a script does not: whether a thing is the thing asked for;
whether it reads at its cell's size over the field it will sit on; whether a rim is
"richly drawn" or three dots; whether a creature's facing is the one the game needs;
whether an anchor is where the game puts its thing.
