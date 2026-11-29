# Scenes, HUD and tiles

How the screens are composed on the round, and what the HUD may take.

## The chord

Round 466x466: about 21.5% of the square is not there. Visible chord width at an
offset from the centre:

| Offset from centre (px) | Visible chord (px) |
|---|---|
| 100 | 421 |
| 150 | 357 |
| 180 | 296 |
| 200 | 239 |
| 210 | 202 |

## Focal order

Centre, ring, rim - the eye lands at the centre first. Per screen, name the one thing
to understand in a second and the object that carries it; if the answer is "two
things", the screen is two states.

## Depth by value

Distant layers drop contrast and saturation before they drop detail. Depth is a value
structure, not an outline style.

## The busy-background test

An object that vanishes when the screenshot goes grayscale means the background is too
busy. No isolated single pixels in backgrounds - on this panel they read as dirt.

## Tiles

Tile size divides the visible band it serves. State the tiling rule (what repeats,
what never repeats) and the count of unique tiles - a handful. At most two or three
parallax layers, flatter toward the back.

## HUD

Only what is needed now. Persistent information lives on rim arcs and fades when
idle. Overlay versus in-world is recorded per element in ART.md. Never colour alone:
every state change is paired with a shape, an icon or motion.

## Text

Short lines; capitals as labels only; the console's 5x7 ASCII font, bold at scale 2
and up. Non-Latin text needs its own glyph sheet - a cost to design in, not to
discover.

## Icon

One bold subject composed inside the circle, high contrast, no thin rings on dark. The
launcher shows the PNG unmasked - square corners show.

## The three stills

Start, gameplay and result must each read as a still - they are the catalog shots. A
screen that needs motion to make sense is not one of the three.
