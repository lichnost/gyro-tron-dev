# Pass 2 - the render from init

The picked picture of pass 1 is the init image. Paid: one generation a call, a hard
cap per set decided before the first call (40 on the set this route was measured on),
every call logged the moment it returns
(`cli.py art passlog <set folder>/generations.json gen`), the balance read before and
after. The calls go through the **pixellab-render** skill
(`skills/pixellab-render/scripts/pixlab.py`); this page is the route, the skill is the
API's own rules.

| Sheet | Route | Frozen parameters |
|---|---|---|
| sprites, strips | `pixflux` with the init | `--init-strength 300 --no-background --view "high top-down" --outline "single color outline" --shading "basic shading" --detail "low detail"` |
| backgrounds | `to-pixelart` on the init | `--fixer` (faithful mode), `--init-strength 200-400`, in and out size the sheet's canvas |
| backgrounds, fallback | `edit-pixen` on the init | `--with-background`, a short brief that says what to keep |
| cycles | the sprite route for the pose, then `animate` from the pose | 8 frames (the input and eight come back), `--direction south`, the subject, the stance and the motion written out |

- **No forced palette.** With `--color` the answer is pure black in every opaque
  pixel under a correct silhouette, whatever the strength, the canvas or the shape of
  the palette picture; the same call without it is coloured. The palette is applied by
  the finishing (`references/art-finish.md`).
- **Strength 300.** At 150 the draft is kept so closely that a hollow shape stays
  hollow (a turret disc came back without its core ring); 300 keeps the drawing and
  re-renders the detail.
- **A background conversion is faithful, and that is both its worth and its limit.**
  `to-pixelart --fixer` reproduces the draft on a crisp pixel grid: no
  reinterpretation, no job queue (the call answers in under a minute), and a rich
  draft comes back rich. The same faithfulness carries the draft's tone: a field whose
  tone the game reads poorly comes back with it. The draft must carry the field's tone
  before the call; when it cannot, the fallback `edit-pixen` route reinterprets and
  can lift the tone on the render.
- **An init keeps its detail.** A request body has a line limit (on a slow line 32 KB
  is reset); an init blurred to fit loses its small objects before the call, and the
  render is a cruder copy of that loss. A JPEG at quality 80 of the plain downscale
  fits and keeps them; the script builds the data URL, and its mime follows the
  extension - a JPEG init is a `.jpg` file.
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
  near-black gaps between the pieces").

Seeds: `seed_base + sheet offset` (base 8000), a retry +100, a clip
`seed_base + 40 + offset`. Answers are taken by job id (`GET /background-jobs/<id>`,
retried); a POST is never repeated. Where the line drops long answers, a synchronous
route is sent to its background-job twin (the same parameters and price).
