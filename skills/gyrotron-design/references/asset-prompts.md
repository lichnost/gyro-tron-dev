# Asset prompts

One prompt per sheet, written into the ART.md Asset prompts section. A prompt is one
self-contained block: whoever generates the art copies it whole into an image
generator and needs nothing else from the document - no "see the style statement", no
phrase that only points at another section. Self-containment is the point:
assembling a prompt from scattered sections is how generated sheets drift from the
concept.

## What a prompt must carry

Every fact stands inside the prompt itself, in this order:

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

## The skeleton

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
bytes; the generator sees the circle and the budget, the Aseprite pass keeps them.

## Judging the result

The generated image becomes a source for the Aseprite pass, not a finished sheet. It
passes when: the silhouette agrees with the object's spec, the colours come from the
listed roles only, the pixel grid is the game's scale, and the feel phrase still
survives on the sprite. Everything the spec says and the prompt does not carry is a
missing fact in the prompt, not a generator's fault - a prompt that needs the rest of
the document has already failed.