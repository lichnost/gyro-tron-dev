# Art direction

How a game's look is decided and kept consistent once ART.md exists.

## Words before pixels

The look is decided in words first. A palette role, a silhouette and a scene each get
their felt name - "the cold of the void", "the warm of the core" - before any hex or
frame count. A decision that cannot be said vividly cannot be drawn vividly; the
concept art prompt is only as good as the sentence it is built from.

## Order of reads

Every object reads in order: silhouette first, then one or two colour blocks, then
detail - and stylised art stops there. If an object needs detail to be recognised, its
silhouette is wrong.

## The silhouette test

Filled solid black at 1x, the object is still recognisable. A ball is a disc; a spike
trap is a jagged cluster. Two objects sharing a silhouette means one is redrawn.

## The detail ceiling

Detail per object size, spent only where the player looks - the player's own piece, the
next interactive object, the score. Nothing at the rim; the chord there is too narrow
to carry it (see `platform-facts.md`).

## Gold standards

One approved piece per discipline - player, hazards, pickups, effects, environment, UI.
Everything else in that discipline is measured against it. Nothing is accepted before
it has been seen in a build; a sprite that only ever existed in an editor does not
exist.

## Palette

- Value before hue: sort the roles by grayscale luminance (`0.299R + 0.587G + 0.114B`)
  first, hues second.
- Roles, not objects: background at the lowest saturation and contrast; midground never
  matching a gameplay object's value; gameplay objects at the highest contrast;
  hazards the strongest; UI and feedback get their own roles.
- **A role names a colour for the prompts, not a ration.** The prompts carry the ramps
  the art speaks in ("steel night #081829 -> steel mid #52718B -> steel shine #ACC6E6");
  the watch's palette itself is built wide - 256 entries, every colour the renders
  need, made by `cli.py art mkpalette` after the renders exist
  (`references/art-palette.md`). The finishing snaps every pixel to it. What keeps the
  art consistent is the value structure and the role vocabulary, not a colour count.
- The finishing snaps every pixel of a sheet to its manifest roles: a tone the roles
  do not carry is lost there. A background's roles span a dark shadow, a mid and a
  light tone of each of its materials - a rim is read through value, and a role set of
  few tones flattens it.
- True black is the scene itself; anything that must read as a shape on it is
  near-black, one step up, with its own palette index.
- Avoid pure saturated red and blue on black - they buzz and smear.
- Design for daylight: the watch is read outdoors sometimes, so check the palette
  against a washed-out screenshot too.

## Asset tests

A sprite passes three checks: full size on black, in the scene, reduced to 25% (the
silhouette survives). The acceptance test for the whole art concept is a grayscale
screenshot of each screen - a screen that stops reading in grayscale has the wrong
value structure.
