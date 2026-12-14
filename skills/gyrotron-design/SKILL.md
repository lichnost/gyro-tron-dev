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
drawn or coded, and the MVP set is drawn from it: a placeholder and a zone sketch for
every sheet, and the prompt every final picture is generated from. Art is produced
later by a person, a script or an external tool working from these documents and the
sketches; this plugin ships no image-generation tools. Write to be
felt: every document describes the experience in words that paint before it fixes the
numbers - a mood that cannot be pictured has nothing to draw, and the concept art
prompt is only as vivid as the sentences that feed it. The device is a
round 466x466 watch read at a glance and steered by tilt:
`references/platform-facts.md` has the numbers that shape every concept;
`references/motion-glossary.md` has the vocabulary for the controls - wheel, lean, tip,
stick, look, and where zero is for each - which every document and comment uses as
written; everything else is in `cli.py constraints`.

## The steps

1. **Ask, do not interrogate.** One or two rounds with the user: the pitch, what the
   player should feel, the core loop, the controls (tilt / touch / swipe left / PWR),
   win, lose, scoring, the look and the sound in a few words. Skip what the request
   already answers.
2. **Write the GDD** from `assets/gdd-template.md` to `games/<id>/docs/GDD.md`. One page.
   It records decisions, not a wishlist: every non-obvious choice names the alternative
   and who chose it. The pitch and the pillars say how it *feels*, and the Feel section
   is where the concept art prompt's MOOD line comes from. The MVP and the cut list are
   written with the user. Run
   `cli.py new <id> <NAME> <author> [--accent R G B]` first if the folder does not exist.
3. **Write the art concept** from `assets/art-template.md` to `games/<id>/docs/ART.md`,
   before anything is drawn. Read `references/art-direction.md` first; open
   `references/scenes-hud-tiles.md` and `references/sprites-and-animation.md` as each
   topic comes up. ART.md always ends with the concept art prompt
   (`references/concept-art-prompt.md`): the prompt for an image-generation model that
   draws one frozen moment of the gameplay on the round 466x466 screen in the game's
   internal canvas scale and visual style. Describe each section as a picture first and
   a spec second: light, temperature and mood before sizes, so the prompt has imagery
   to draw from. The Asset prompts section (`references/asset-prompts.md`) registers
   one prompt file per MVP sheet under `docs/art-prompts/`, from
   `assets/art-prompt-template.md` - complete at this stage (the body, the parameters,
   the seeds, the calls), hand-edited in the file; ART.md never duplicates a prompt
   text. The sheets' numbers live once in the manifest `docs/art-prompts/sheets.json`.
4. **Write the sound concept** from `assets/sound-template.md` to
   `games/<id>/docs/SOUND.md`, with `references/sound-design.md`. The character in words
   says how each sound feels - "a dull knock", not "a square blip".
5. **Draw the MVP set** (`references/mvp-art.md`), before the first line of game code:
   the game's own `art/mvp/draw.py` makes a placeholder and a zone sketch for every
   sheet from the manifest, the placeholders go into `assets/` under the sheets' final
   names, and the `mvp` block of every sheet is registered in the manifest. **Nothing
   is generated at this stage** - no local model, no paid service; the prompt files
   and the sketches are what a later stage sends. The placeholders are looked at in
   the build-test loop once the game runs.
6. **Depth follows the MVP.** Every MVP sheet gets a placeholder, a sketch and a
   complete prompt file; an object outside the MVP gets a keyword line and its palette
   roles, and no prompt file.
7. **Targets are not facts.** Sizes in ART are targets; the manifest fixes them, and
   the production log at the end of ART records the actual values and each sheet's
   status as sheets are made.
8. **Keep the three documents living.** A design change updates the document in the same
   change; a change outside the MVP goes through the **gyrotron-prod** skill.
9. **Hand over** to the **gyrotron-core** skill, pointing at the game's `docs/` for what
   to draw and which sound belongs to which event, and at `art/mvp/` for the set the
   first playable runs on.

`assets/example-tilt-game.md` shows all three documents filled for one small game.
