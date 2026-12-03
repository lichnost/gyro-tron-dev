---
name: gyrotron-design
description: |
  Use when defining a Gyro-Tron game before or while it is built - "come up with a game",
  "write a GDD", "what is in the MVP", "design the art style", "the palette", "sprite
  spec", "what is on each screen", "design the sounds", "icon concept".
---

# From idea to a fixed scope

You turn a pitch into the three documents a Gyro-Tron game is then built from - the GDD,
the art concept and the sound concept, written into `games/<id>/docs/` before anything is
drawn or coded. Art is produced later by a person, a script or an external tool working
from these documents alone; this plugin ships no image-generation tools. The device is a
round 466x466 watch read at a glance and steered by tilt:
`references/platform-facts.md` has the numbers that shape every concept;
`references/motion-glossary.md` has the vocabulary for the controls - wheel, lean, tip,
stick, look, and where zero is for each - which every document and comment uses as
written; everything else is in `tat://constraints`.

## The steps

1. **Ask, do not interrogate.** One or two rounds with the user: the pitch, what the
   player should feel, the core loop, the controls (tilt / touch / swipe left / PWR),
   win, lose, scoring, the look and the sound in a few words. Skip what the request
   already answers.
2. **Write the GDD** from `assets/gdd-template.md` to `games/<id>/docs/GDD.md`. One page.
   It records decisions, not a wishlist: every non-obvious choice names the alternative
   and who chose it. The MVP and the cut list are written with the user. Run
   `create_game(id, name, author, accent)` first if the folder does not exist.
3. **Write the art concept** from `assets/art-template.md` to `games/<id>/docs/ART.md`,
   before anything is drawn. Read `references/art-direction.md` first; open
   `references/scenes-hud-tiles.md` and `references/sprites-and-animation.md` as each
   topic comes up.
   When the user wants a concept art image of the gameplay, assemble the prompt for an
   image-generation model from ART.md with `references/concept-art-prompt.md` - it
   carries the round screen, the fixed palette and the other constraints the image must
   show.
4. **Write the sound concept** from `assets/sound-template.md` to
   `games/<id>/docs/SOUND.md`, with `references/sound-design.md`.
5. **Depth follows the MVP.** Placeholder-only art gets one keyword line and its palette
   roles; only objects in the MVP get a full spec.
6. **Targets are not facts.** Sizes in ART are targets; the production log at the end of
   ART records the actual values as sheets are made.
7. **Keep the three documents living.** A design change updates the document in the same
   change; a change outside the MVP goes through the **gyrotron-prod** skill.
8. **Hand over** to the **gyrotron-core** skill, pointing at the game's `docs/` for what
   to draw and which sound belongs to which event.

`assets/example-tilt-game.md` shows all three documents filled for one small game.
