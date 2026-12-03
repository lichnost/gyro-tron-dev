# Concept art prompt

A concept art image shows the game's look in one picture: one frozen moment of play,
composed on the round screen, in the style ART.md fixes. It is documentation, not an
asset - it is never packed into the game and sets no file sizes. It is produced by an
image-generation model from the prompt assembled below; this plugin ships no
image-generation tools.

## Where the prompt comes from

The prompt is assembled from the game's own documents, not written from scratch. Every
line is filled from ART.md and the GDD:

- **Style statement** - the 5-7 keywords verbatim, plus the two "it is not" statements
  as negative instructions.
- **Palette by role** - the role table, named by role, not by object ("background dull
  dark blue, player bright yellow, hazards hot orange-red"); hex values may be listed
  for a generator that takes them.
- **One scene** from the Scenes table - preferably the core loop mid-play, not a menu.
- **HUD** - which elements are on screen and where they sit.
- **Layer order and safe area** - what is at the centre, what rides the ring, what the
  rim never carries.

## The prompt skeleton

Fill the brackets; keep the numbered structure - generators follow it better than
prose:

```
Concept art of a <genre> game as seen on a round smartwatch screen, shown head-on:
a perfect circle filling the frame on a pure black square background, the corners
cut away by the circle.

STYLE: <the 5-7 style keywords>. Chunky pixel-art look with visibly large pixels
(one game pixel about 2 screen pixels), crisp edges, no anti-aliasing, no gradients
unless the style statement asks for them.
It is not <negative statement 1>; it is not <negative statement 2>.

PALETTE: <5-7 colours by role, e.g. "dull dark blue background, bright yellow
player, hot orange-red hazards, pale grey UI">. Strong value separation: the scene
still reads in grayscale. High contrast for gameplay objects, background at the
lowest contrast.

SCENE: <one sentence from the Scenes table - what is happening mid-play>.
Layout: <the key object> at the centre; <secondary elements> around it; HUD
<Hud elements and placement, e.g. "score as an arc of digits along the top ring">.
Nothing important in the bottom 45 pixels of the circle - the rim narrows there.

MOOD: <what the player should feel, from the GDD>.

Do not show: the watch hardware, a wrist, a hand, any UI outside the round screen,
text other than <what the 5x7 font may show>, photorealism, 3D rendering, small
dense detail.
```

## Constraints the prompt must carry

Every one of these is a way an unconstrained generator ruins the concept:

- **The circle.** The image is a round screen, not a square screenshot decorated with
  a round bezel: content stops at the inscribed circle, corners are black. Say
  "perfect circle", not "smartwatch" alone - generators reach for hardware photos.
- **The fixed palette.** Colours are given by role and counted; an extra hue in the
  picture means the concept violates the one-palette rule before a pixel is drawn.
- **The canvas scale.** "Large visible pixels" keeps the concept honest about what
  scale 2 or 3 can carry; a smooth illustration promises detail the game cannot ship.
- **The order of reads.** The player's piece, the next interactive object and the
  score must win at a glance; say what the eye lands on first.
- **The safe area.** No subject matter on the bottom rim; the chord there is too
  narrow for anything interactive.
- **Grayscale and daylight.** The value structure must survive grayscale; ask
  yourself that of the generated image before accepting it.

## Judging the result

The image passes when it agrees with ART.md line by line: the style keywords hold,
the palette is exactly the roles listed, the scene matches a Scenes row, the HUD sits
where the HUD table puts it, and the composition reads in grayscale. A beautiful
image that breaks a constraint is rejected - the documents are the specification, the
image illustrates them.
