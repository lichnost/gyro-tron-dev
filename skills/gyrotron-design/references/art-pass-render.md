# Pass 2 - the render from init

The picked picture of pass 1 is the init image, and the render is text and image
together. The tool is the pixel-art renderer chosen with the user at the art source
step (recorded in ART.md); its own skill, if one is installed, carries the API's own
rules and the calls this route verified - this page is the route. The render is the
paid pass as a rule: read the chosen tool's price per call, decide a hard cap per set
with the user before the first call (40 on the set this route was measured on), log
every call the moment it returns
(`cli.py art passlog <set folder>/generations.json gen`), and read the balance
before and after where the tool has one.

| Sheet | Route shape | Brief |
|---|---|---|
| sprites, strips | an image-to-image render of the init, `--no-background` where the tool has it | at most a few hundred characters: silhouette, palette hex codes, format, style line, "keep the reference pose/layout" |
| backgrounds, large | a reference render - the init as the reference image, `--with-background` | a longer brief (up to the tool's limit) that says what to keep and how to dress the ground ("keep the composition and the subjects unchanged" works) |
| backgrounds, faithful fallback | an image-to-pixel-art conversion of the init, where the tool has one (faithful mode), `--init-strength` 200-400 | **this kind of endpoint takes no text** |
| cycles | the sprite route for the pose at the cell's own size, then an animation route from the pose | 8 frames (the input and eight come back), `--direction south`, the subject, the stance and the motion written out |

- **No forced palette.** Where a tool takes a palette constraint with an init, the
  answer can come back useless (on the measured route, pure black in every opaque
  pixel under a correct silhouette, whatever the strength, the canvas or the shape
  of the palette picture). Send the init without it; the palette is applied by the
  finishing (`references/art-finish.md`).
- **The brief, not the strength, carries the look now.** An image-to-image render
  keeps the pose and the layout of the draft reliably; steel tends lighter than the
  hex codes named, rust and fire hold. A tiny sprite is generated at its cell's own
  size (16-24 px), never shrunk afterwards: the finishing's content shrink is an
  area average that smears a 16 px sprite.
- **Cut-outs are geometry, not a render.** The model does not keep alpha holes: a
  hole shown as a key colour comes back filled. Holes through a sheet are punched by
  the finishing from the manifest geometry.
- **A reference is the composition to keep, and it drags its palette too.**
  Regenerating an emblem with its old dull picture as the reference came back muted
  despite a brief full of bright hex codes; for a recolour, go text-only. A reference
  answer may carry a white frame a few pixels wide - crop the variant to the bounding
  box of the not-near-white pixels before the finishing.
- **Pixel art is resampled NEAREST at an integer ratio, never LANCZOS/BOX**: an
  interpolating filter blends colours into pixels that are on no palette entry, and
  the snap scatters them as dithering speckle. An emblem icon is generated text-only
  at 208x208, a 1px transparent border to the console's 210x210, and a <=16-colour
  indexed encoding under the launcher's 4096-byte limit - no resampling anywhere.
- **A background conversion is faithful, and that is both its worth and its limit.**
  A faithful conversion reproduces the draft on a crisp pixel grid: no
  reinterpretation, no job queue where the tool answers inline, and a rich
  draft comes back rich. The same faithfulness carries the draft's tone: a field whose
  tone the game reads poorly comes back with it. The draft must carry the field's tone
  before the call; when it cannot, a reinterpretation route (reference + text)
  reinterprets and can lift the tone on the render.
- **An init keeps its detail.** A request body has a line limit; an init blurred to
  fit loses its small objects before the call, and the render is a cruder copy of
  that loss. A JPEG at quality 80 of the plain downscale fits and keeps them; the
  chosen tool's helper builds the data URL, and its mime follows the extension - a
  JPEG init is a `.jpg` file.
- **The render is judged too.** Its picture is looked at beside the draft and shown to
  the user for approval, like every generation. When the render is not better than the
  draft by eye, the draft goes to the finishing and the call is kept as a variant.
- **A render-pass variant is already a pixel picture.** Hard alpha, few colours, on
  the pixel grid: it takes the finishing and nothing before it - no colour reduction,
  no second render. What the finishing still owes is the game's geometry, which no
  variant has: a background brought to the canvas size, a pose shrunk into its cell
  and centred, a cycle's frames in one row, the bake.
- **Cycles.** Keep the four frames (three for a small quick creature) that read as one
  creature in one place - the smallest drift of the content's centre - preferring
  evenly spaced indices. A clip of a small creature alternates a stance and a stride
  too wide to read as the same walk, and a second clip does the same: the frame is
  then drawn from the stance by hand.
- **A retry changes one thing**: the seed by 100, the strength by 100, or the brief's
  one weak point. For a rim that a role palette of few tones will flatten, the brief
  states the value contrast the rim must carry ("a light lit top, a dark shadow side,
  near-black gaps between the pieces"). On a round watch screen, dressing along the
  rim of the central calm area reads and the frame's corners do not (the circular
  mask crops them) - the brief states that.

Seeds: `seed_base + sheet offset` (base 8000), a retry +100, a clip
`seed_base + 40 + offset`. Async answers are taken by job id, retried; a submission
is never repeated. Where the line drops long answers and the tool has background
jobs, a synchronous route is sent to its job twin (the same parameters and price).
