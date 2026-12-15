# Pass 3 - finishing and acceptance

    cli.py art finish <manifest> <set folder> --picks <set folder>/picks.json
    cli.py art review <manifest> <set folder>

`picks.json` names, per sheet, the picture the finished sheet is made of - an object
per sheet: `file` (with `crop`, `fill`), `frames` for a cycle, the groups of an `fx`
sheet. A background pick may also carry `heal` (discs of the field covered with the
ground around them) and `bake` - the finished sheets the background carries: `sheet`,
`at` (the canvas point) and `fills`, rectangles of that sheet painted a role's flat
colour first (the openings of a plate the game draws into). Baking puts a mount, a
rack or a building into the ground picture, so the game draws only what goes into the
openings and the two never drift apart. A pick that is not an object stops the
finishing; a sheet of the manifest without a pick is named.

`finish.py`:

- A background is brought to the canvas size (an area average - a sharper filter
  leaves ringing that the snap turns into salt and pepper), healed, settled, snapped
  to its roles in CIE Lab, orphaned pixels cleaned, and - unless the pick says
  `rendered: true` - vignetted with an ordered dither. A rendered pick takes the role
  snap without the blur and without the vignette: over a drawn rim the dither reads as
  noise. Flat widget zones are evened to their local tone; a bake is composited last.
- A sprite's content is shrunk before it is snapped (a non-square cell limits each
  side on its own; a sheet flatter than its band and as long as its cell is stretched
  on its short side only), snapped to its roles, orphaned pixels cleaned, centred in
  its cell. A `pivot` sheet keeps its whole canvas. A strip's slots are cut and keyed.
  A cycle is one row of frames. An `fx` sheet is filled group by group. An icon is cut
  to its lattice on the round mask, written as an indexed PNG and scaled.
- **Hand edits are a layer of the set.** The lint pass fixes what the scripts must
  not (a fuse spark one pixel from its fuse, a frame's stray fragment, an anchor a few
  pixels off, an opening cut on exact game pixels). Each fix would be undone by the
  next run of the finishing, so the set keeps it as `hand/<sheet>.png`: a picture the
  size of the sheet where a pixel of alpha 255 sets a colour and a pixel of alpha 1
  erases one. `finish.py` applies it after making the sheet, and a rerun gives the
  same sheet. An overlay is made by finishing into a scratch copy and diffing it with
  the edited sheet.

**The finished sheet is looked at, like every other picture, and approved by the
user.** The finishing is where a good picture turns into a poor sheet unnoticed: the
role snap takes a rim that has no tone of its own, the vignette takes a dark one, the
scale takes the trees. `review.py` makes the pictures the eye looks at: the sprites at
x4 on black and in grayscale, every sheet over every background inside the round mask
at x1, x2 and a quarter, and a GIF per cycle. They are looked at, and so is the
background with the geometry drawn over it; what the eye names goes to the lint pass
or the defect table (`references/art-set.md`).

**The run goes twice.** A background bakes the finished sheets as they lie in the set
folder at the moment it is made, and when `picks.json` names the backgrounds first,
the sheets they bake are written later in the same run: the first run bakes the
previous set's sheets, the second the new ones. A rerun after that changes nothing -
a baked sheet reads no other sheet.

## The candidate set in the emulator

**A candidate set is looked at in the game before it is promoted.**

    cli.py shot <id> "<script>" --asset bg_field.png=games/<id>/art/<set>/bg_field.png ...

`--asset` stands a file in for one the game packages, without touching `assets/`.
The palette is the game's code, so a candidate palette goes into its table first, and
a copy of the table is kept to put back.

## Promoting a set

The set folder's root sheets go to `assets/` file for file (a sheet the game does not
load, because it is baked into the backgrounds, stays out); the palette goes to the
game's table, the manifest's `palette` and the palette picture; `review.py` redraws
the set's `review/`; the goldens are re-baselined with `cli.py shot --update-golden` -
they are pixel assertions, and a new set changes every pixel. The production log in
ART.md records each sheet's `Final prompt` and its `status` turns `final` in the
manifest's `mvp` blocks.
