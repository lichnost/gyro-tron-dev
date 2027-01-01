---
name: gyrotron-art-two-pass
description: |
  The two-pass generation route for a Gyro-Tron game's art set: a free local image model
  (Kokon, the kokon-mcp tools generate_image / edit_image / inpaint_image) drafts every
  sheet until a picture passes the eye, then a paid Pixel Lab render re-renders that
  picture as real pixel art from it as init. Use when the user asks to generate, render
  or produce a game's art with Kokon, kokon-mcp, a local model plus Pixel Lab, or names
  this route as the art source of a Gyro-Tron game - "make the final art set", "run the
  kokon pass", "render the sheets with pixellab", "art source: kokon + pixellab". Also
  use when a Gyro-Tron set folder holds a `draft-log.json` or `generations.json` and the
  next pass is to run.
---

# The two-pass art route: Kokon draft, Pixel Lab render

This skill is an **art source** for the design skill (**gyrotron-design**): one concrete
pair of tools that fills the art route's two generation passes. The design skill owns
everything that does not depend on a tool - the manifest
(`docs/art-prompts/sheets.json`), the prompt files, the set folder, the palette, the
finishing, the judging gates. This skill owns only what the two tools do, and the route
rules each of them was measured on. It is the one generation route the plugin ships; a
user may name any other tool instead, and then the design skill's own pages carry the
route on their own.

| Pass | Tool | Cost | Its page |
|---|---|---|---|
| 1 - the draft pass | Kokon, a local image model through `kokon-mcp` | free | `references/art-pass-kokon.md` |
| 2 - the render from init | Pixel Lab v2 REST API, through `scripts/pixlab.py` beside this file | paid, capped per set | `references/art-pass-pixellab.md` |
| finishing | `cli.py art finish`, `cli.py art mkpalette` (the design skill) | free | the design skill's `references/art-finish.md`, `references/art-palette.md` |

## Before the first call

1. **The art source is chosen.** If the game's `docs/ART.md` has no Art source entry
   naming this route, do not start: ask the user how the art will be made (the design
   skill's "Set the art source" step), and record their answer. A user who wants to
   supply their own pictures, or to stay on the MVP placeholders, is not this route.
2. **The prerequisites are there.** Kokon: a running `kokon-mcp` server with
   `generate_image`, `edit_image` and `inpaint_image` in the session. Pixel Lab:
   `PIXELLAB_TOKEN` in the environment (`python <this skill's folder>/scripts/pixlab.py
   balance` answers). Missing tools are named to the user - never substituted silently.
3. **The budget is agreed.** The render pass costs money: read the balance, fix a hard
   cap per set with the user before the first call (40 on the set this route was measured
   on), and say it back to them.
4. **The prompt files are filled in.** Each sheet's `docs/art-prompts/<name>.md` has its
   `## Draft call` as a Kokon call (the tool, the quality, the seed, the text) and its
   `## Render call` as a `pixlab.py` command. The design skill wrote their bodies; this
   route writes the two calls in its tools' own form.

## Pass 1 - the draft pass (Kokon)

Read `references/art-pass-kokon.md` first; it carries the routes (text, the layout
sketch, an inpaint), the wrappers every brief is sent in, the loop and the five eye
criteria. The shape of it:

- one call a sheet, the picture downscaled (`cli.py art downscale`) and looked at
  (`cli.py art review preview`), never the raw return;
- the eye scores identity, orientation, composition, palette, detail 0-5 and names the
  defects; a picture passes with no defect and every score at least 4;
- at most 4 iterations a sheet, each recorded with
  `cli.py art passlog <set folder>/draft-log.json add ...`;
- the passing picture goes to the user; a pick is made only on their explicit yes;
- the picked picture lands on the sheet's canvas as `init/<sheet>.png` - the render
  pass's input.

Seeds: `6000 + offset` (text), `6100 + offset` (sketch), `7100` / `7200 + offset`
(inpaints).

## Pass 2 - the render from init (Pixel Lab)

Read `references/art-pass-pixellab.md`. Every call goes through the script beside this
file, which builds the JSON, handles the token, polls jobs and prints the receipt the
generation log needs:

```
python <plugin root>/skills/gyrotron-art-two-pass/scripts/pixlab.py <command> [options]
```

- sprites and strips: `edit-pixen` with the init, a brief of at most 500 characters;
- backgrounds and large sheets: `v2` with the init as `--reference` (10-25 generations a
  call - the cap's main consumer), or `to-pixelart --fixer` as the faithful fallback;
- cycles: the sprite route for the pose, then `animate`;
- no forced palette (`--color` returns black): the palette is the finishing's;
- every call is logged the moment it returns:
  `cli.py art passlog <set folder>/generations.json gen ...`, with its receipt;
- the render is looked at beside the draft and shown to the user; when it is not better
  than the draft by eye, the draft goes to the finishing.

Seeds: `8000 + offset`, a retry +100, a clip `8040 + offset`.

## Then

The route ends where the design skill's own pages take over: the palette
(`references/art-palette.md`), the finishing (`references/art-finish.md`), the set
folder's review pictures, and the sheets copied into `assets/`. A defect and its remedy
is the design skill's `references/art-set.md`; the two pages here add what each tool
verified on its own calls.

## What this route does not do

- It does not design: no ART.md, no manifest, no prompt body is written here.
- It does not run a tool the user did not name, and it does not spend a generation
  past the agreed cap.
- It does not judge alone: every picture is looked at by the agent and approved by the
  user before it is a pick.
