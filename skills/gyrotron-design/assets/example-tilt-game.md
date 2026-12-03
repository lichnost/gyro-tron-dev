# Example: all three documents for one small game

COREWARD - a ball steered by tilt through a ring maze to the core at the centre, tap to
hop a closed segment; swipe left is the console menu. This is what GDD.md, ART.md and
SOUND.md look like when filled - two minutes of reading.

---

# GDD: COREWARD

## Pitch
Tilt a ball inward through a ring maze to the glowing core before the timer runs out.

## Feel
Cold void, warm core - one run is a held breath.

## Pillars
1. "I steer it" - every lost run traces back to an input the player made. Test: a hazard
   that kills without half a second of warning fails.
2. "Inward pull" - every ring passed feels like progress. Test: a feature that does not
   move the ball inward is cut.
3. "One more run" - a run restarts in one tap. Test: any longer path back to play fails.

## Core loop
Every 30 seconds: read the next ring, find its gap, steer through it, hop a closed
segment, hear the chime, see the core grow closer while the timer arc shrinks.

## Controls
Tilt steers; tap hops; swipe left opens the console menu; PWR is unused.

## Win, lose, scoring
Win by touching the core; lose when the timer ends or three spike hits land. Score is
the time left, kept as a best.

## Session length
One run is a minute; a sit is three to five runs.

## Comparable games
Tilt labyrinths (the steering read); runners (the one-input action).

## MVP
- [x] One fixed maze of three rings with gaps and one closed segment per ring
- [x] Tilt steering with rim bounce
- [x] Tap hop over a closed segment
- [x] Spikes that warn before they kill, three hits lose
- [x] Timer arc, win at the core, best saved
- [x] Start, play and result screens

## Not doing
- Procedural mazes - one fixed maze proves the loop; content comes after it feels good.
- Enemies - the timer already forces movement.
- Music - silence keeps the chimes legible.
- Slope physics - flat physics reads cleaner at 233 px.

## Decisions
| Choice | Alternative | Chosen by |
|---|---|---|
| One fixed maze | Procedural rings | user |
| Hop is instant, no airtime | A real jump arc | agent |
| Timer as a rim arc | Digits only | user |

## Milestones
Filled by the **gyrotron-prod** skill.

---

# ART: COREWARD

## Style statement
Chunky shapes, few colours, warm on cold dark, big silhouettes, arc HUD. It is not
pixel-realistic; it is not busy.

## References
Pinball tables (rim readability, shape language); watch faces (arc gauges, density);
dark-mode dashboards (value structure).

## Constraints that drive the style
Round 466x466, scene on true black, tilt keeps the eye near the ball, daylight must
not wash the floor away, canvas scale 2 (233x233; the 8 px ball is 16 screen px).

## Order of reads
Ball: bright disc, shaded half, highlight dot. Rings: dark band, edge arc, gap glow.
Spike: triangle cluster, nothing else. Core: pulsing disc, halo.

## Shape, line and detail rules
No keylines except the ball's own outline index; shapes separate by value steps.
Detail only where the eye sits - the ball and the next gate; zero detail beyond the
middle ring.

## Palette by role

| Role | Hex | Grayscale | Used for | Fixed or recoloured |
|---|---|---|---|---|
| void | #000000 | 0 | the scene itself; nothing draws over it but shapes meant to float | fixed |
| panel | #0a0c16 | 12 | banner and result backing | fixed |
| floor | #14161f | 22 | the maze floor tint | fixed |
| spike-dark | #3a120a | 29 | the dark half of a spike | fixed |
| floor-deco | #1a2029 | 31 | sparse floor pips | fixed |
| wall | #20222e | 35 | ring bodies | fixed |
| ball-line | #3d2f0a | 47 | the ball's outline - its own index, never 0 | recoloured |
| wall-edge | #343a4d | 58 | ring edge arcs | fixed |
| track | #3d4358 | 68 | the corridor between rings | fixed |
| gate-open | #2f8f8a | 114 | a gap's marker glow | fixed |
| core-pulse | #3fae72 | 134 | the core's pulse ring | fixed |
| spike | #ff5a3c | 136 | spikes | fixed |
| text-dim | #8c94b4 | 149 | secondary text | fixed |
| ball-shade | #d8a41e | 164 | the ball's shaded half | recoloured |
| warn | #e8a830 | 174 | stripes on a hop-able segment | fixed |
| accent | #7ad0e8 | 185 | tap ripples, gap-pass flash | fixed |
| ball | #f4c832 | 196 | the ball | recoloured |
| core | #93ffe1 | 219 | the goal disc | fixed |
| fx | #ffedbd | 237 | hop ring, win flare | recoloured |
| text | #f6f8ff | 248 | title, timer digits | fixed |

## Scenes

| Scene | On screen | The one thing to understand | What carries it | Timing | Sound cue |
|---|---|---|---|---|---|
| start | title, the maze faint behind, TILT TO START at the rim - the quiet before the run | steer the ball to the core | wordmark + core glow at centre | until first tap | none - silence until play |
| play | maze, ball, timer arc, hit pips - the pull of the next gap | where the next open gap is | gate-open glow, then the ball | until win or lose | gap chime, tick under 10 s |
| result | WON or TIME, best, TAP TO RETRY | won or lost | console banner over the dimmed maze | until next tap | win arpeggio or lose thud |

## Layer order
void/floor, floor pips, rings (wall, wall-edge), spikes, core, ball, effects, timer
arc, text.

## Safe area
Centre: the core - the goal and the win read. Ring: the maze, where play happens. Rim:
the timer arc up top, hit pips on the left arc, the start hint; nothing interactive on
the bottom rim.

## HUD
| Element | Place | Size | Colour | States | Overlay or in-world | Console widget or own drawing |
|---|---|---|---|---|---|---|
| Timer arc | top rim | 60x14 arc band | text, then spike | full, under 10 s (spike + tick) | overlay | own drawing |
| Hit pips | left rim arc | 3 x 7 px dots | text-dim, spent = spike | 3, 2, 1, 0 | overlay | own drawing |
| Gap-pass flash | the passed gate | gate width x 4 | accent | flash 80 ms | in-world | own drawing |

## Objects
*ball*
- File: `ball.png`, canvas scale 2, frame 16x16, 4 frames in one row
- States: roll (loop), hit (one-shot, 2 frames), idle (static, frame 0)
- Facing: none, symmetric
- Anchor: frame centre
- Colours: ball, ball-shade, ball-line
- Silhouette: a disc with a bite of shade at its lower edge; reads as a coin, not a ring

*spike*
- File: `spike.png`, canvas scale 2, frame 16x10, 2 frames in one row
- States: in (static), warn (one-shot, 500 ms blink), out (static, frame 1)
- Facing: one profile, mirrored with `flip_x` for the left walls
- Anchor: bottom centre of the frame
- Colours: spike, spike-dark, warn
- Silhouette: three triangles on a base bar

Everything else in the MVP - rings, core, floor pips - is drawn by script as shapes, no
sheet.

## Asset prompts
*ball*
```
ball sprite for a maze-steering game, drawn on the watch's internal canvas (233x233 at
scale 2): every game pixel is a crisp 2x2 block on the 466x466 screen. Hard edges,
flat fills, no anti-aliasing, no gradients, no shadows, no glow unless noted.

STYLE: chunky shapes, few colours, warm on cold dark, big silhouettes, arc HUD. It is
not pixel-realistic; it is not busy.

PALETTE: body warm yellow #f4c832, shaded half #d8a41e, outline #3d2f0a.

THE OBJECT: the player's ball. Reads as: a disc, a coin, not a ring. Feels: the one
warm thing in the cold maze. States: roll (loop), hit (one-shot), idle (static).
Facing: none, symmetric. Anchor: frame centre. Detail: one highlight dot, then
nothing.

FORMAT: one centred subject on a transparent background; the sheet is one row of
equal 16x16 frames, 4 frames.
```

*spike*
```
spike sprite for a maze-steering game, drawn on the watch's internal canvas (233x233
at scale 2): every game pixel is a crisp 2x2 block on the 466x466 screen. Hard edges,
flat fills, no anti-aliasing, no gradients, no shadows, no glow unless noted.

STYLE: chunky shapes, few colours, warm on cold dark, big silhouettes, arc HUD. It is
not pixel-realistic; it is not busy.

PALETTE: body hot orange-red #ff5a3c, dark half #3a120a, warn stripes #e8a830.

THE OBJECT: a floor spike trap. Reads as: three triangles on a base bar. Feels: a
jagged warning, the only red on the floor. States: in (static), warn (one-shot
blink), out (static). Facing: one profile, mirrored for the left walls. Anchor:
bottom centre of the frame. Detail: base bar plain, spikes carry the read.

FORMAT: one centred subject on a transparent background; the sheet is one row of
equal 16x10 frames, 2 frames.
```

*icon*
```
icon for a maze-steering game, 210x210 PNG with alpha: one bold subject composed
inside the inscribed circle, transparent corners, no text. The ball mid-hop over an
open gate arc, the core glow beneath. STYLE: chunky shapes, few colours, warm on
cold dark, big silhouettes. PALETTE: ball #f4c832, gate-open #2f8f8a, core #93ffe1,
void black. Feels: the pull of the warm core. At most 4096 bytes when packed.
```

## Tiles and backgrounds
No tile grid: one fixed screen, flat floor tint plus hand-placed pips. Nothing brighter
than track behind the playable area; pips stay under wall-edge. Never a spike shape or
gate-open teal in a background - both are reserved for gameplay.

## Effects
Hop ring: fx, one-shot 150 ms. Gap-pass flash: accent, 80 ms. Spike hit: spike over the
ball, 120 ms. Win flare: fx + core-pulse, 300 ms.

## Icon concept
The ball mid-hop over an open gate arc, the core glow beneath - one subject, composed
inside the circle on void, no text. 210x210, at most 4096 bytes, PNG with alpha.

## Concept art prompt
Concept art of a maze-steering game for a smartwatch with a 466x466 round AMOLED screen,
shown head-on: a perfect 466x466 circle filling the frame on a pure black (#000000)
square background, the corners cut away by the circular boundary.

RESOLUTION & CANVAS: Game runs on an internal 233x233 canvas scaled to the 466x466
circular screen (scale 2). Hard, blocky, integer pixel grid: every game pixel is a
crisp 2x2 square block. No sub-pixel smoothing, no anti-aliasing, no bilinear filtering.

STYLE: chunky shapes, few colours, warm on cold dark, big silhouettes, arc HUD.
Chunky retro pixel art, crisp edges, strictly flat fills, no gradients. It is not
pixel-realistic; it is not busy.

PALETTE: dull near-black blue background and ring walls (#14161f floor, #20222e
walls), dark teal corridors (#3d4358), the player a bright yellow ball with an
orange-tinted shaded half (#f4c832), hazards hot orange-red triangles (#ff5a3c), the
goal a pale mint-green glowing disc (#93ffe1), gap markers dim teal (#2f8f8a),
timer digits and title near-white (#f6f8ff). Strong value separation; the image
still reads in grayscale; gameplay objects at the highest contrast, the background
at the lowest.

SCENE: play, mid-run - the yellow ball inside a ring corridor, steering inward, the
next ring's gap glowing dim teal ahead, two spike clusters on the current ring, the
pale core pulsing at the centre, the timer as an arc along the top ring with digits.
Layout: the core at the centre, the ball on the middle ring toward the lower left,
the timer arc on the top ring. Nothing important in the bottom 45 pixels of the
circle - the rim narrows there.

MOOD: cold void, warm core - one more gap, the ball leans inward, the core is close.

Do not show: watch hardware, bezel, lugs, wrist, strap, reflections, glass glare,
UI outside the circular display, photorealism, 3D rendering, high-resolution smooth
curves, dense detail, more than the listed colours.

## Production log
| File | Target frames | Actual frames | Note |
|---|---|---|---|
| ball.png | 4 | - | not drawn yet |
| spike.png | 2 | - | not drawn yet |

---

# SOUND: COREWARD

## Identity
Bright, round, minimal. A pinball table, not a battle theme.

## Rules
The win arpeggio is loudest; two sounds at once; start, result and the pause menu are
silent; no music.

## Sound list
| Event | Object | Character in words | Duration | Priority | Variations | Paired visual | Starting tone | State |
|---|---|---|---|---|---|---|---|---|
| round_start | core | two quick rising blips | 180 ms | 3 | none | title fades out | tri 440-660, 90 ms, 0.6, x2 | play |
| hop | ball | short square blip | 70 ms | 2 | f0 +30 Hz per hop in a chain | hop ring | square 520-660, 70 ms, 0.5 | play |
| gate_pass | gate | soft chime | 200 ms | 2 | pitch rises with each ring | gap-pass flash | tri 660-880, 200 ms, 0.6 | play |
| bounce | ball | dull knock | 60 ms | drop first | volume by impact speed | the bounce itself | square 180-140, 60 ms, 0.4 | play |
| spike_hit | spike | noise burst | 150 ms | never dropped | none | hit pip turns spike | noise, 150 ms, 0.8 | play |
| tick_low | timer | dry tick | 40 ms | drop first | none | timer arc turns spike | square 880, 40 ms, 0.35 | play, under 10 s |
| win | core | three-note arpeggio | 450 ms | never dropped | none | win flare | tri 523-659-784, 0.8 | result, won |
| lose | timer | two descending thuds | 300 ms | never dropped | none | TIME banner | square 220-165, x2, 0.7 | result, lost |
