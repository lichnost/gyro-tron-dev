---
name: pixellab-touchup
description: |
  Pixel Lab's three cheap server-side touch-ups over the REST API - correct-pixelart
  (stray/anti-aliased pixel cleanup, 0.1 generation), reduce-colors (quantize one or
  several frames onto one shared palette, 0.1), unzoom (downscale upscaled pixel art back
  onto its true pixel grid, 0.1). Use when finishing or repairing generated pixel art of
  a Gyro-Tron game and a server-side cleanup is wanted; when several frames must land on
  one identical palette; when a true-pixel downscale of art with an unknown grid is
  needed. Not for plain crops, resizes, role snaps or lint - those are the local tools
  of `cli.py art` (downscale, finish).
---

# Pixel Lab v2 REST API - the cheap touch-ups

Three endpoints that cost **0.1 generation each** and clean generated pixel art
up server-side. Everything they do is also possible locally; reach for them only
where the server does it better (edge cleanup) or where one shared palette
across several frames in a single call is the point. Same auth and helper
script as the `pixellab-render` skill:

```
python <plugin root>/skills/pixellab-render/scripts/pixlab.py <command> [options]
```

## correct - clean up edges and stray pixels

`POST /correct-pixelart` - sharpens edges, drops stray and anti-aliased
pixels; the model may move pixels, so keep the strength low.

```
python .../pixlab.py correct --image v0.png --strength 0.1 --out v0_clean.png
```

`--strength` 0.0-1.0, default 0.1: 0.1 tidies stray pixels; high values redraw
more and can change details. Start low, raise only for real repair. The API
takes several same-size frames in one call; the script sends one image per
call - loop it for frames.

## reduce-colors - quantize onto one palette

`POST /reduce-colors` - quantizes images; several frames sent together land on
**one shared palette**, which is the drift separate calls produce and this
endpoint exists to prevent. Two modes, mutually exclusive: `--num-colors N`
(2-256) or `--palette-image F` (a PNG whose colours become the palette, max
256 - use it to force frames onto an existing game palette). Dithering:
`--dithering none|2x2|4x4|8x8` (default none).

```
python .../pixlab.py reduce-colors --image frame_00.png \
  --palette-image palette.png --out frame_00_q.png
```

A run that must hit exact palette roles with no dithering (the art route's
finishing) snaps locally instead (`cli.py art finish`) - a server quantize picks
its own nearest colours and cannot honour the game's palette. Reach for this
when a shared palette across many frames matters more than the exact colour
assignment.

## unzoom - downscale onto the true pixel grid

`POST /unzoom` - takes upscaled pixel art and finds its true pixel grid.
**The result is opaque** (transparency composited onto white), so do not feed
it a cut-out sprite you need transparent.

```
python .../pixlab.py unzoom --image big.png --quantize 0 --out small.png
```

`--quantize`: 0 auto-detects a palette, -1 keeps every colour the downsample
produces, 2-256 quantizes to exactly that many colours. Input limits: at least
256x256 of area, every side 32+, at most 2048x2048. For a plain downscale onto a
known grid the route's own `cli.py art downscale` is the tool; unzoom is for art
whose pixel grid is unknown or uneven.

## Errors and receipts

Identical to `pixellab-render`: `422` names the field and is not charged,
failed jobs are never charged, every call prints its `usage:` receipt for the
generation log, and the same PIXELLAB_TOKEN auth applies. These endpoints are
synchronous and answer inline in seconds to a minute.
