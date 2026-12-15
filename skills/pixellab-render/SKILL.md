---
name: pixellab-render
description: |
  Call the Pixel Lab v2 REST API for paid pixel-art generation - balance checks, sprite
  generation from an init image (pixflux), text-only sprites (pixen), pixel-exact edits
  (edit-image-pixen), image-to-pixelart conversion, text animation (pixminimax), job
  polling and download. Use when the render pass of a Gyro-Tron game's art set runs (the
  gyrotron-design skill), or when a prompt file names create-image-pixflux,
  create-image-pixen, edit-image-pixen, image-to-pixelart or animate-pixminimax, or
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

## The five generation commands (1 generation each)

| Command | Endpoint | Takes | Canvas rules |
|---|---|---|---|
| `pixflux` | `POST /create-image-pixflux` | description, optional init image (`--init`), optional forced palette (`--color` - never on this route, see below), hints, seed | both sides 16-400, **even**; area >= 1024 px (16x16 refused, 16x64 fine); multiples of 4 once area > 150x150 |
| `pixen` | `POST /create-image-pixen` | description only - no init; the better model for tiny sprites | sides 16-768 and multiples of 4; area <= 512x512; below 32 the canvas is square (16, 20, 24, 28) |
| `edit-pixen` | `POST /edit-image-pixen` | an image + a 1-500 char instruction; re-renders it in pixel style | input max 256 a side (crop, never rescale); sides multiples of 4; output area <= 256x256 |
| `to-pixelart` | `POST /image-to-pixelart` | an image, `--size` (its size, <=2048) and `--out-size` (<=512); `--fixer` = faithful mode; `--init-strength` 0-999 (`--text-guidance` 1-20, `--seed`) | output <= 512x512 |
| `animate` | `POST /animate-pixminimax` | a first frame (<=256x256) + a motion description (movement, not appearance); 4-40 frames, **multiple of 4**; optional `--direction`, `--view`, `--subject`, `--pose` (pass them explicitly - the model reads them from the image otherwise, and reads them badly) | 4-8 frames cost 1 generation at a sprite's canvas; longer clips cost more |

Hint enums (weakly guiding, pass only what a tool's schema lists):
`--view` `side|low top-down|high top-down`; `--direction`
`north|north-east|east|south-east|south|south-west|west|north-west`;
`--outline` `single color black outline|single color outline|selective
outline|lineless`; `--shading` `flat|basic|medium|detailed|highly detailed
shading`; `--detail` `low detail|medium detail|highly detailed`.

Recipes, in the shapes the render pass uses (a game's prompt file carries each call
ready to send, under `## Pixellab call`):

```
# a sprite from the local pass's draft: the draft as init, strength 300, no forced
# palette (the finishing snaps the pixels to the game's palette):
python .../pixlab.py pixflux --description-file prompt.txt --size 32x32 \
  --init init/player.png --init-strength 300 --no-background \
  --view "high top-down" --outline "single color outline" \
  --shading "basic shading" --detail "low detail" --seed 8006 \
  --out variants/player/v0.png --raw variants/player/v0.json

# a faithful pixel-art conversion of a background draft (image-to-pixelart) - the
# route for backgrounds; a retry steps the strength by 100 or the seed by 100:
python .../pixlab.py to-pixelart --image init/bg_field.png \
  --size 236x236 --out-size 236x236 --fixer --init-strength 300 --seed 8000 \
  --out variants/bg_field/v0.png

# a background the conversion must not keep faithful to (its draft's field is outside
# its luminance band): the reinterpretation route, on a JPEG copy of the draft, with a
# short brief that says what to keep:
python .../pixlab.py edit-pixen --image init/bg_field.jpg \
  --description "Keep the layout, the rim and the footing; a brighter open field" \
  --with-background --seed 8000 --out variants/bg_field/vF0.png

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

`pixflux`, `pixen`, `to-pixelart` answer inline in 10-60 s; `edit-pixen` and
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
