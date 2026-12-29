# The set folder, the budget, the defects

## The set folder

One asset set is one instantiation of every prompt file with one `seed_base` and one
folder of init drafts. A set lives in `games/<id>/art/<set>/` - outside `assets/`,
because the packer and the emulator take every entry of `assets/` as a file to ship.
It holds:

- the sheets at its root, in the format the game loads;
- `generations.json` - every render call: its seed, its job id or usage receipt, its
  cost, the files it saved, the picked ones, the total charged and the two balance
  readings (`cli.py art passlog ... gen`);
- `draft-log.json` - every draft call: the probes and, per sheet, one record an
  iteration with its prompt, seed, route, eye scores, defects, remedy, verdict and its
  corrective `edits`; every file a record names is referenced by path
  (`cli.py art passlog ... add`);
- `picks.json` - per sheet the picture the finished sheet is made of;
- `hand/` - the lint pass's fixes as overlays;
- `variants/` - every image every render call returned;
- `init/` - the picked draft-pass picture of every sheet on the sheet's canvas;
- `draft/` - the draft pass: `<sheet>.png` (the picked picture) and `iterations/`
  (every other state) and `sketches/` (a zone sketch made or corrected during
  the pass);
- `review/` - the acceptance pictures (`cli.py art review`).

Sets made before the passes were named by role keep the generator's name in the
folder and the log (`kokon/`, `kokon-log.json`); the shape is the same.

The MVP set is not a set folder: it lives beside the sets in `games/<id>/art/mvp/`
(`draw.py`, `placeholders/`, `sketches/`) and stays after a final set is made - it is
the input the set was generated from, and the set a return to the manifest's sizes
starts from.

The prompt files live in `games/<id>/docs/art-prompts/`: one a sheet, complete before
the first call, with a generation log that fills as calls are made
(`references/asset-prompts.md`). `generations_charged` equals the difference of the
two balance readings.

## User-provided sheets

When the art source names the user as the maker of a pass, no generation runs for
that pass: the user's files land in the set folder as that pass's output. A provided
draft goes to `init/` for the render pass; a provided finished sheet goes through the
finishing like any pick (or straight to the set root when it is already on the
game's palette and geometry). The same gates hold: the eye reviews every provided
picture, the user approves the pick, `picks.json` records it, and the pass's log
keeps one record a sheet - the person who made it stands where the seed would.
The budget counts only the passes that generate.

## The budget

Counted before the first call: the draft calls (3 probes + 4 a sheet), the render cap
(a number fixed with the user - 40 on the measured set), the retries (one per still, a
pose and a clip twice per cycle). Stop at the cap and finish with what exists; the
report names what is missing.

## Where the route is stable

Measured on one set of 18 sheets:

| Sheets | First-call success | What it takes |
|---|---|---|
| sprites, strips, cycle poses (10 calls) | 10 of 10 | the frozen parameters; a still is the surest thing the route makes |
| the launcher icon | first sketch | the sketch route; the text route drew the wrong thing twice |
| cycle poses (4) | 4 of 4 | the sprite route |
| cycle clips (4) | 3 of 4 usable | one clip alternates stance and stride too wide to read as one walk; a retry did not help |
| backgrounds (6) | 1 of 6 on the first attempt | 13 calls for six sheets: a JPEG init, and a brief that states the rim's value contrast |
| backgrounds, conversion route (3) | 2 of 3 on the first conversion | the third kept its draft's dark field, which the game reads poorly; the fallback reinterpret route is its remedy, or a brighter draft |

A background is the weak point of the route: its worth is a rich rim on a palette of
few roles, and every step after the draft (the init, the render, the role snap) can
flatten it. A set with many backgrounds should plan its retries there: the faithful
conversion first, a strength step (+100) as the first remedy, and the reinterpret
route for a draft whose tone the conversion must not keep.

## Defect to remedy

| Defect | Remedy |
|---|---|
| The sketch's marker colour stays in the picture (a blue rim, a disc of the marker's tone) | Colour the sketch's zones in tones close to what each zone becomes; a marker unlike the target comes back as the picture's own |
| A thing appears in a zone that must be plain | Describe the zone as colour mottling, never by a name; say what is there ("open ground, grass only") |
| An anchor comes back at the canvas centre | Its place named by fractions of the width and the height in the brief; when it still comes centred, an inpaint over the anchor's disc, or the sketch route |
| The rim is bare: three dots where a band of scenery should be | Name the rim's items one by one and say it reaches every corner; in the render brief ask for value contrast |
| The picture is soft, with no pixel grid | The wrapper's "bold and simple shapes", "flat colour fills", "a crisp square pixel grid" |
| The subject is small, or too detailed, for its cell | "Filling the frame with a narrow even margin"; "large simple shapes" |
| Strip items merge or misalign | "N separate items in one horizontal row, evenly spaced, each centred in its own square slot"; ask for the row's aspect |
| A frame, a panel or a button comes back with guessed proportions or no slots | The layout sketch route |
| Keying eats the subject, or leaves a fringe | A key colour the subject does not contain; the enclosed key holes of a strip are keyed (`downscale.py`) |
| Wrong orientation | "Seen from directly above, head pointing to the bottom edge of the picture" |
| Too dark; the outline eats the sprite | Name the lit colour first; "a thin dark outline" |
| A word that should not appear is drawn | Drop the negative; say what is there instead |
| The render is black | No forced palette (`--color`) |
| The render lost its small objects | A JPEG init, not a palette-snapped one |
| A finished background lost its rim | The roles span its values; a rendered pick takes no vignette |
| The field came back darker or lighter than the game reads well | Steer the draft's tone before the render; on the conversion route the draft's tone is kept, so the draft itself must change - raise it on pass 1, or take the fallback `edit-pixen` route, which reinterprets |
| A converted background's rim came back bare | A retry at a higher `--init-strength` (+100); the rim lives in the draft's detail, and a stronger init keeps more of it |
| A cycle's stride frames read as a different walk | Frames from the stance poses; else the frame is drawn from the stance |
| A sheet was not made, and nothing said so | `picks.json` holds an object per sheet; the finishing names the sheets without a pick |
| A baked sheet reads as a foreign patch on the background | The bake `fills`' role colours must be on the palette; the baked background is judged by eye over the game's geometry |
| The hand edits are gone after a rerun | They live in `hand/<sheet>.png` and are applied by the finishing |
| A finished sheet carries colours off the palette, or the console re-colours the set | The palette is rebuilt from the variants and the code colours before the finishing; the manifest's `palette` is the game's table |
| A bake carries the previous set's sheets | The finishing runs twice: the baked sheets are written after the backgrounds |
| A frame came out with more colours than its pose reads | The wide palette keeps what a narrow one collapsed; lint the sheet, or accept it by the user's word |
| Every golden shot differs after a new set | Re-baseline: the goldens assert pixels, and the set changed them |
