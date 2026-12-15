# Sprites and animation

What a sprite spec contains, and how much animation a 233x233 canvas needs.

## Spec fields

One block per object class in ART.md: file name (one file per class), canvas scale,
frame size, frame count, states, facing, anchor, colours, silhouette in one sentence.

## States first

Idle, active, hit, destroyed - whichever exist - each marked loop, one-shot or static.
The state list is the animation's scope; frames not serving a state are cut.

## Few frames, uneven timing

Starting values to check in the emulator, not laws: idle 2-4 frames at 300-500 ms;
movement 4-6 frames at 100-150 ms; wind-up 60-80 ms; impact held 120-200 ms; recovery
80-100 ms; apex held 120-180 ms.

## The tricks that carry weight

- One anticipation frame before an action.
- Squash and stretch of 1-3 px, held for one or two frames.
- One smear frame on a fast launch.
- Pose-to-pose: key poses first, in-betweens only if needed, so pixels do not drift.
- A frame whose absence is not visible at speed is cut.

## One profile

Left and right facing is `flip_x`. Mirrored poses are not frames.

## Alignment

All frames of a class share one cell edge - feet on the ground, wheel on the floor -
so a frame change never makes the object hop.

## Distance classes

Near, mid and far are size classes: each step back is smaller and carries fewer
frames; the farthest is often one static frame.

## Variants

A recoloured variant is a palette remap of one sheet, not a second sheet. The master
palette carries both the fixed and the recoloured colours
(`references/art-palette.md`); what must not collide is their value - a remap that
lands on the same value as what it stands against stops reading.
