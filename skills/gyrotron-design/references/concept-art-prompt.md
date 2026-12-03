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
- **The feel** - the GDD's Feel section, said as one beat with one sensory detail; the
  MOOD line is that image, not a summary of the genre.
- **Canvas scale and resolution** - the circular 466x466 AMOLED screen rendered on an
  internal virtual canvas (233x233 at scale 2 or 155x155 at scale 3).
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
Concept art of a <genre> game for a smartwatch with a 466x466 round AMOLED screen,
shown head-on: a perfect 466x466 circle filling the frame on a pure black (#000000)
square background, the corners cut away by the circular boundary.

RESOLUTION & CANVAS: Game runs on an internal <233x233 / 155x155> canvas scaled
to the 466x466 circular screen (scale <2 / 3>). Hard, blocky, integer pixel grid:
every game pixel is a crisp <2x2 / 3x3> square block. No sub-pixel smoothing, no
anti-aliasing, no bilinear filtering.

STYLE: <the 5-7 style keywords>. Chunky retro pixel art, crisp edges, strictly flat
fills, no gradients unless the style statement asks for them.
It is not <negative statement 1>; it is not <negative statement 2>.

PALETTE: <5-7 colours by role, e.g. "dull dark blue background, bright yellow
player, hot orange-red hazards, pale grey UI">. Strong value separation: the scene
still reads in grayscale. High contrast for gameplay objects, background at the
lowest contrast.

SCENE: <one sentence from the Scenes table - what is happening mid-play>.
Layout: <the key object> at the centre; <secondary elements> around it; HUD
<HUD elements and placement, e.g. "score as an arc of digits along the top ring">.
Nothing important in the bottom 45 pixels of the circle - the rim narrows there.

MOOD: <the GDD's Feel - one beat with one sensory detail, e.g. "cold void, warm core;
a held breath">.

Do not show: watch hardware, bezel, lugs, wrist, strap, reflections, glass glare,
UI outside the circular display, text other than <what the 5x7 font may show>,
photorealism, 3D rendering, high-resolution smooth curves, dense detail.
```

## Paint the moment

The prompt is a picture in words before it is a list of facts. A generator turns
sentences into pixels, so every scene line should say light, temperature and tension,
not only which objects sit where - "the ball leans inward down the dark corridor, the
teal gap ahead, the warm core far below". Say what the eye lands on and what it feels:
the order of reads as an emotion, not a diagram.

Use the style keywords as the grammar of the image. If the style is "warm on cold
dark", the prompt says heat against cold - the scene is staged as a contrast of
temperatures, not reported as two hex values. The palette by role names the colours;
the style keywords name what those colours do to the eye.

If the MOOD line and the SCENE line both read like catalogue copy, the image will be
correct and lifeless. Rewrite them until at least one raises a picture in the reader's
head.

## Constraints the prompt must carry

Every one of these is a way an unconstrained generator ruins the concept:

- **The round screen and resolution.** The screen is a 466x466 circle inscribed in a
  square. Content stops cleanly at the circular edge; the area outside is pitch black
  (#000000). State "perfect 466x466 circle" and explicitly forbid the watch case,
  bezel, and strap so generators do not generate product photography.
- **The canvas scale and pixel grid.** The console renders on a 233x233 (scale 2) or
  155x155 (scale 3) canvas. Specify the exact canvas resolution and integer pixel ratio
  (e.g., 1 game pixel = 2x2 screen pixels) to force hard, chunky pixels and avoid
  unrealistic HD detail or blurry anti-aliasing that the console hardware cannot run.
- **The fixed palette.** Colours are given by role and counted; an extra hue in the
  picture means the concept violates the one-palette rule before a pixel is drawn.
- **The order of reads.** The player's piece, the next interactive object and the
  score must win at a glance; say what the eye lands on first.
- **The safe area.** No subject matter on the bottom rim; the chord there is too
  narrow for anything interactive.
- **Grayscale and daylight.** The value structure must survive grayscale; ask
  yourself that of the generated image before accepting it.

## Judging the result

The image passes when it agrees with ART.md line by line: the circular boundary is clean,
the pixel grid matches the canvas scale, the style keywords hold, the palette is
exactly the roles listed, the scene matches a Scenes row, the HUD sits where the HUD
table puts it, and the composition reads in grayscale. It must also feel like the
game: a correct but lifeless image fails the mood check even when every constraint is
met. A beautiful image that breaks a constraint is rejected - the documents are the
specification, the image illustrates them.
