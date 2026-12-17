---
name: pixellab-render
description: |
  Call the Pixel Lab v2 REST API for paid pixel-art generation - balance checks, sprites
  from an init image and a text brief (edit-image-pixen, the pixen model), text-only
  sprites (pixen), large images and backgrounds from a reference and a text brief
  (generate-image-v2), image-to-pixelart conversion, text animation (pixminimax), job
  polling and download. Use when the render pass of a Gyro-Tron game's art set runs (the
  gyrotron-design skill), or when a prompt file names create-image-pixen,
  edit-image-pixen, image-to-pixelart, generate-image-v2 or animate-pixminimax, or
  their underscored spellings.
---

# Pixel Lab v2 REST API - the paid render pass

Pixel Lab generates pixel art. Its REST API lives at `https://api.pixellab.ai/v2`,
authenticates with `Authorization: Bearer <token>`, and charges the account's
subscription generations per call. **Every generation call costs money** - read the
set's budget and cap before the first call (the gyrotron-design skill,
`references/art-pass-render.md` and `references/art-set.md`), and never retry a refused
or failed request blind (a failed job is never charged, but a resubmitted one is a
fresh charge).

## The helper script

Everything here runs through one stdlib-only script beside this file, which builds the
JSON, handles auth, polls jobs, decodes every image payload out of a response, saves
PNGs and prints the receipt the generation log needs (the plugin root is two levels
above this file's folder):

```
python <plugin root>/skills/pixellab-render/scripts/pixlab.py <command> [options]
```

Printed per call: `job:` (async calls), `status:`, `usage: <N> generations`
(the actual charge - copy it into the set's `generations.json`), `saved:` (each PNG
written).

Common output flags: `--out PNG` (save the first image), `--out-dir DIR
--name NAME` (save every decoded image of an animation as `NAME_00.png`,
`NAME_01.png`, ...), `--raw JSON` (save the full JSON response - the generation
log references it), `--wait S` (poll limit for async calls).

Every call is recorded the moment it returns, with its receipt:

```
python <plugin root>/cli.py art passlog <set folder>/generations.json gen --sheet <sheet> \
    --file variants/<sheet>/v0.png --tool to-pixelart --seed <seed> --cost 1 \
    --init init/<sheet>.png --strength 300 --usage "usage: 1 generations"
```

## Auth

The token comes from the environment variable `PIXELLAB_TOKEN`; on Windows the script
also reads it from the user-level environment through PowerShell, for a shell that does
not see it. `HTTP 401` means the token is wrong or missing - stop and ask the user, do
not retry.

Check the account before and after a batch (free):

```
python <plugin root>/skills/pixellab-render/scripts/pixlab.py balance
# plan: Tier 1: Pixel Apprentice (active)
# generations: 2000.0 of 2000.0 left
```

## The generation commands

**Routes of the render pass.** Sprites and strips go through **`edit-pixen`** -
pixen with an init image and a text brief. Backgrounds and large images go through
**`v2`** (`generate-image-v2`, reference image + text); pure text-to-image is
**`pixen`**. `to-pixelart --fixer` stays the faithful-conversion fallback. Cycles
stay on `animate` (pixminimax).

| Command | Endpoint | Takes | Cost | Canvas/limit rules |
|---|---|---|---|---|
| `edit-pixen` | `POST /edit-image-pixen` | an image (the local pass's draft) + a text brief; re-renders it in pixel style | 1 | input max 256 a side, multiples of 4; output area <= 256x256; **brief <= 500 chars** (422 otherwise, not charged) |
| `v2` | `POST /generate-image-v2` | a description (<= 2000 chars) + optional `--reference` images (up to 4, the draft as composition guide) + `--style` + seed; `--with-background` for opaque grounds | **10-25** | output sides 16-688; answers as a job |
| `pixen` | `POST /create-image-pixen` | description only - no init | 1 | sides 16-768, multiples of 4; area <= 512x512; below 32 the canvas is square (16, 20, 24, 28) |
| `to-pixelart` | `POST /image-to-pixelart` | an image, `--size` (<=2048) and `--out-size` (<=512); `--fixer` = faithful mode; `--init-strength` 0-999 (`--text-guidance` 1-20, `--seed`) - **no text field on this endpoint** | 1 | output <= 512x512 |
| `animate` | `POST /animate-pixminimax` | a first frame (<=256x256) + a motion description (movement, not appearance); 4-40 frames, **multiple of 4**; optional `--direction`, `--view`, `--subject`, `--pose` (pass them explicitly - the model reads them from the image otherwise, and reads them badly) | 1 (4-8 frames at a sprite's canvas) | |

Rules each verified by a charged generation:

- **`edit-pixen` keeps the pose and the layout of the draft reliably, but not its
  alpha holes**: a cut-out shown as a key colour comes back filled. Holes through
  a sheet are punched by the finishing from the manifest geometry; never asked of
  the model. The brief shape that works: silhouette, palette hex codes, format,
  style line, "keep the reference pose/layout" - and nothing more; 500 chars is
  tight. Steel tends lighter than named (the finishing snap corrects); rust and
  fire hold.
- **A tiny sprite (16-24 px cell) is generated at its cell's own size**, never
  shrunk by the finishing: the content shrink is an area average that smears a
  16 px sprite into salt and pepper. `edit-pixen` takes a 16x16 input and answers
  at that size; animate the cycle from that pose and the frames come back at
  16x16 too.
- **`v2` reads the reference image as the composition to keep** - "Keep the
  composition and the subjects unchanged" in the brief works. A reference also
  drags its **palette**, not only its composition: regenerating an emblem with
  its old dull picture as the reference came back muted despite a brief full of
  bright hex codes; for a recolour, go text-only.
- **A `v2` answer may carry a white frame a few pixels wide around the picture.**
  The finishing's resize turns it into a visible white ring on the sheet: crop
  the variant to the bounding box of the not-near-white pixels before finishing.
- **A forced palette (`--color`) returns black pictures**: every opaque pixel
  comes back pure black under a correct silhouette alpha, at any canvas and
  strength. The game's palette is applied by the finishing snap instead.
- **`to-pixelart` takes no text** - its only textual knob is
  `text_guidance_scale`, the strength of the pixel-art style, not a prompt.
- **Pixel art is resampled NEAREST at an integer ratio, never LANCZOS/BOX**:
  interpolating filters blend colours into pixels that are on no palette entry,
  and the snap scatters them as dithering speckle. At a non-integer ratio a BOX
  average plus orphan cleanup is the fallback.
- **Emblem icons: `pixen` at 208x208, then a 1px transparent border to the
  console's 210x210 - no resampling anywhere** - and a <=16-colour indexed
  encoding (one transparency entry) to clear the launcher's 4096-byte limit.
  If the model draws the emblem on an opaque field of any flat colour:
  flood-clear it from the frame's edges, then quantize.
- **A dropped connection after the POST may leave a running, charged job with
  no job id** (there is no job-list endpoint; only `GET /background-jobs/<id>`).
  Wait a moment, check the balance, then resend - the lost job's image is gone,
  the resend is a fresh charge.

Hint enums (weakly guiding, pass only what a tool's schema lists):
`--view` `side|low top-down|high top-down`; `--direction`
`north|north-east|east|south-east|south|south-west|west|north-west`;
`--outline` `single color black outline|single color outline|selective
outline|lineless`; `--shading` `flat|basic|medium|detailed|highly detailed
shading`; `--detail` `low detail|medium detail|highly detailed`.

Recipes, in the shapes the render pass uses (a game's prompt file carries each call
ready to send, under `## Pixellab call`):

```
# a sprite from the local pass's draft: the draft as the init, a <=500-char brief:
python .../pixlab.py edit-pixen --image init/player.png \
  --description-file briefs/player.txt --no-background --seed 8006 \
  --out variants/player/v0.png --raw variants/player/v0.json

# a background: the draft as the reference image, the brief <=2000 chars:
python .../pixlab.py v2 --description-file briefs/bg_field.txt --size 256x256 \
  --reference init/bg_field.png --with-background --seed 8000 \
  --out variants/bg_field/v0.png --raw variants/bg_field/v0.json

# a faithful pixel-art conversion fallback (image-to-pixelart); a retry steps
# the strength by 100 or the seed by 100:
python .../pixlab.py to-pixelart --image init/bg_field.png \
  --size 236x236 --out-size 236x236 --fixer --init-strength 300 --seed 8000 \
  --out variants/bg_field/v0.png

# a walk cycle from a posed sprite (animate): returns the input frame + the
# generated frames, all saved into out-dir in order
python .../pixlab.py animate --first-frame variants/en_walker/v0.png \
  --description-file motion.txt --frames 8 --direction south \
  --view "high top-down" --subject "..." --pose "..." --seed 8050 \
  --out-dir variants/en_walker/clip0 --name frame --raw variants/en_walker/clip0.json
```

Init images go **inline as data URLs** (the script does the encoding) - REST needs
no upload step. `POST /uploads` (free,
`python .../pixlab.py upload FILE` -> prints an `upload:<id>` ref, kept ~3
days) exists for handing a PNG a stable URL; nothing in the render pass needs it
unless a document asks for a URL form.

## Sync and async calls, and jobs

`pixen`, `to-pixelart` answer inline in 10-60 s; `edit-pixen` and
`animate` return a job id and take 1-6 minutes. The script handles both: it
polls `GET /background-jobs/<id>` every 5 s until the job completes or fails,
then decodes the images out of the result wherever they sit in the JSON. Set a
sane `--wait` (the animate default is 480 s). Run **one job at a time**.

Interrupted mid-wait? The job keeps running and stays charged once it
finishes - fetch it for free later:

```
python .../pixlab.py wait <job-id> --out-dir DIR --name frame
python .../pixlab.py job <job-id>          # status only while it runs
python .../pixlab.py wait <job-id> --raw r.json
```

`DELETE /background-jobs/<id>` cancels a job: work that has not started is
free to cancel, work already generating is billed. A job that fails on its own
is never charged - check `status: failed` before re-spending on the same call.

Where the line drops a long answer, a synchronous route is sent to its
background-job twin (the same parameters and price) and taken by job id.

## Errors

- `422` - validation: the JSON body carries a `detail` array naming the field.
  Fix the request (canvas rules above are the usual cause); the call was not
  charged.
- `401` - token problem; stop, ask the user.
- `402`/`403` with a tier message - the account's plan refuses the call; treat
  this as a stop condition, not a retry.
- Any non-200 is printed with the body verbatim and exits 1; no blind retries.

## Off-limits tools

Everything whose name contains `_pro` or `pro_flash` (`create_image_pro`,
`create_image_pro_from_style`, `image_to_pixelart_pro*`, `edit_image`,
`inpaint*`, `generate-image-v2`, ...) costs 10-25 generations a call - outside
every art-set budget. Also skip `rotate`/`resize` (AI-charged),
`remove-background` (generation endpoints do `no_background` themselves), the
character/object/skeleton rigs, tile/room/UI/font/music/sound tools, and
`enhance_prompt` (+0.05 and it rewrites the prompt - prompt discipline belongs
to the local pass). The 0.1-generation cleanups (`correct-pixelart`,
`reduce-colors`, `unzoom`) live in the `pixellab-touchup` skill.

## Full reference

Parameter-level truth when a call must be exact (free, no generations):

- OpenAPI spec: https://api.pixellab.ai/v2/openapi.json (send parameters and
  enum values from here, never guessed)
- LLM-friendly index: https://api.pixellab.ai/llms.txt
- browsable docs: https://api.pixellab.ai/v2/docs

Consult these before any call whose parameters are not written out in this document.
