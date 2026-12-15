# The art manifest

`docs/art-prompts/sheets.json` is where the sheets' numbers live once, so a prompt, a
placeholder and a finished sheet cannot disagree about them. Every tool of the art
route reads it: `cli.py art downscale` takes a sheet's canvas from its flags, but
`finish`, `mkpalette` and `review` take everything from here. The game's ART.md holds
the targets and the look; the manifest holds the numbers.

## The top level

| Key | Meaning |
|---|---|
| `game` | the game's id |
| `canvas`, `centre`, `safe_radius` | the canvas in pixels (233 at scale 2, 155 at scale 3), its centre and the radius inside which content stays |
| `palette` | 256 hex colours in slot order - the game's own palette, kept equal to the table in the code (`references/art-palette.md`) |
| `roles` | a name a colour: `{name: hex}`. A colour may carry several names - one hex is the ink of a sprite and the outline of another. This is the vocabulary the prompts and the finishing use |
| `seed_base` | `{kokon: 6000, pixellab: 8000}` - the two passes' bases, the sheets' offsets added |
| `field_sheet` | the background the sprites are looked at over (`review`) |
| `review` | where `review.py` puts each thing over a background: a sheet name at a point, `cycles` a list of points, `strips` likewise, `fx` a point |
| `sheets` | one entry a sheet (below) |

## A sheet entry

| Key | Meaning |
|---|---|
| `file`, `class` | the sheet's file (at most 15 bytes) and its class: `background`, `sprite`, `cycle`, `strip`, `fx`, `icon` |
| `cell`, `frames`, `canvas`, `crop` | the cell in the finished sheet, the number of cells, the size a picture is generated at, the crop between them. The canvas is the next size the generator's rules allow; the crop takes it to the game's |
| `roles` | the colours the finished sheet may hold, by name; a sheet without `roles` holds any colour of the master `palette` |
| `mode`, `key` | how the draft is brought to the canvas (`sprite`, `strip`, `opaque`) and the key colour (`auto`, a hex, `none`) - the `downscale.py` flags, frozen per sheet |
| `fill`, `fill_short` | the band the content's long and short side are brought to in its cell |
| `pivot` | a part the game turns about a canvas point: the whole canvas is kept, never cropped or centred |
| `field`, `calm_radius`, `anchor`, `flat_zones` | a background's geometry (`references/art-direction.md`): where the sprites walk, where the rim is dressed, where a baked-in thing sits, where the game's UI covers the picture |
| `vignette`, `settle` | a background's vignette role and the blur the finishing settles it with |
| `grid`, `scale`, `max_bytes` | an icon's lattice (one pixel a `grid` cell), its scale to the file, and the launcher's byte budget |
| `groups`, `empty_cells`, `items` | an `fx` sheet's named groups of cells, the cells left empty, the items of a strip |
| `offset`, `aspect` | the sheet's seed offset and the aspect its calls are sent at |
| `mvp` | the sheet's entry in the MVP set (`references/mvp-art.md`): `status`, `placeholder`, `sketch`, `sketch_route`, `fill`, `legend` |

## Three properties easy to miss

- **A sheet's `roles` must contain every tone its prompt asks for.** A background
  finished on ten roles flattens its rim: the light crowns of trees and the pale pieces
  of a night scene become faint dots of the field's own tone. A rim is read through
  value, so a background's roles span a dark shadow, a mid and a light tone of each of
  its materials. The finishing snaps every pixel to the sheet's roles - a tone the roles
  do not carry is lost there, by design.
- **On a snapped sheet the field takes a role's value.** The calm zone snaps to its
  nearest role and its mean luminance becomes that role's luminance. Which role the
  field takes is decided by eye; a picture that renders the field onto a role lighter
  than the game wants is steered on the draft, before the render - the faithful
  conversion route keeps the draft's tone, so the draft itself must change.
- **A bake reaches past the snap, so its colours must be on the palette.** The
  finishing bakes a sheet into a background after the snap: a `fills` rectangle is
  painted a role's flat hex, and the engine's indexed canvas maps every one of them to
  the nearest of its 256 entries anyway. A role hex missing from the palette returns as
  an off-role colour, and a large baked sheet inside the calm zone reads as a foreign
  patch. The palette carries every role hex a bake uses, and a baked background is
  judged by eye over the game's geometry.

## Changing a size

A size is changed in the manifest first; the prompt's Parameters table, the placeholder
(`draw.py` reruns) and the code follow. The set a return to the manifest's sizes starts
from is the MVP set - its `draw.py` regenerates every picture from the new numbers.

## The schema the tools hold each other to

The manifest is written by hand, in the layout `finish.py` and `mkpalette.py` read.
`mkpalette.py --write-manifest` replaces the `palette` in place and refuses a file it
cannot re-emit byte for byte - keep the manifest in plain `json.dump` layout.
