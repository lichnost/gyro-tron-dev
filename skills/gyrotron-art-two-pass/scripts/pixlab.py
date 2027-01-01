#!/usr/bin/env python3
"""Pixel Lab v2 REST API client for the art pipeline's paid passes.

The skills `pixellab-render` and `pixellab-touchup` run this script. Standard
library only.

usage:
  python pixlab.py balance
  python pixlab.py upload FILE
  python pixlab.py pixen --description-file F|--description S --size WxH
                [--no-background] [--view V] [--direction D] [--outline O]
                [--detail D] [--seed N]
  python pixlab.py edit-pixen --image F --description-file F|--description S
                [--width W --height H] [--no-background B] [--seed N]
  python pixlab.py v2 --description-file F|--description S --size WxH
                [--reference F ...] [--style F] [--with-background] [--seed N]
  python pixlab.py to-pixelart --image F --size WxH --out-size WxH
                [--init-strength N] [--fixer] [--text-guidance F] [--seed N]
  python pixlab.py animate --first-frame F --description-file F|--description S
                [--frames N] [--direction D] [--view V] [--subject S]
                [--pose S] [--last-frame F] [--opaque] [--seed N]
  python pixlab.py correct --image F [--strength F]
  python pixlab.py reduce-colors --image F [--palette-image F|--num-colors N]
                [--dithering none|2x2|4x4|8x8]
  python pixlab.py unzoom --image F [--quantize N]
  python pixlab.py job JOBID | wait JOBID

Output control (every command):
  --out PNG        save the first decoded image here
  --out-dir DIR    save every decoded image as NAME_00.png, NAME_01.png, ...
  --name NAME      the NAME for --out-dir (default: result)
  --raw JSON       save the full JSON response here (the generation log wants it)
  --http-timeout S --wait S

Every response is printed as short lines: the job id when there is one, the
final status, the usage receipt (what the account was charged), and each saved
file. A failed job is never charged; a 4xx/5xx prints the body verbatim and
exits 1.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.pixellab.ai/v2"


def get_token():
    """PIXELLAB_TOKEN from the environment; on Windows fall back to the user env.

    The variable is stored as a Windows user-level environment variable, and a
    Git Bash session started before it was set (or with a scrubbed environment)
    does not see it - reading it through powershell always works.
    """
    token = os.environ.get("PIXELLAB_TOKEN", "").strip()
    if token:
        return token
    if sys.platform == "win32":
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Environment]::GetEnvironmentVariable('PIXELLAB_TOKEN','User')"],
            capture_output=True, text=True, timeout=30,
        )
        token = (out.stdout or "").strip()
        if token:
            return token
    sys.exit("PIXELLAB_TOKEN is not set: export it, or store it as a Windows "
             "user environment variable (pixellab.ai/account)")


def api(path, method="GET", body=None, multipart=None, http_timeout=120):
    """One HTTP call; returns (status, parsed-json-or-None, raw-bytes)."""
    headers = {"Authorization": "Bearer " + get_token()}
    data = None
    if multipart is not None:
        boundary = "pixlab" + os.urandom(8).hex()
        name, path_, payload = multipart
        data = (
            "--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\n"
            "Content-Type: image/png\r\n\r\n" % (boundary, path_)
        ).encode() + payload + ("\r\n--%s--\r\n" % boundary).encode()
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=http_timeout) as response:
            raw = response.read()
            return response.status, try_json(raw), raw
    except urllib.error.HTTPError as error:
        raw = error.read()
        return error.code, try_json(raw), raw


def try_json(raw):
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, UnicodeDecodeError):
        return None


def data_url(path):
    # a JPEG init keeps a background's rim detail inside the request budget: a PNG of a
    # soft draft is too large a body for a slow line, and blurring it to fit loses its
    # small objects before the call. The mime follows the extension.
    mime = "image/jpeg" if path.lower().endswith((".jpg", ".jpeg")) else "image/png"
    return "data:%s;base64," % mime + base64.b64encode(open(path, "rb").read()).decode()


def image_size(path):
    """Width and height of a PNG or JPEG file, stdlib-only (PNG IHDR, JPEG SOFn)."""
    data = open(path, "rb").read(64)
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        import struct
        w, h = struct.unpack(">II", data[16:24])
        return w, h
    import struct
    with open(path, "rb") as fh:
        blob = fh.read()
    i = 2
    while i + 9 < len(blob):
        if blob[i] != 0xFF:
            i += 1
            continue
        marker = blob[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", blob[i + 5:i + 9])
            return w, h
        seglen = struct.unpack(">H", blob[i + 2:i + 4])[0]
        i += 2 + seglen
    sys.exit("cannot read the image size of %s" % path)


def decode_images(obj):
    """Every base64 PNG in a response, in encounter order.

    Image payloads arrive as dicts carrying a "base64" key (the data may or may
    not carry a data: URL prefix); animation jobs nest several of them under
    whatever key the engine chose, so walk everything instead of guessing.
    """
    found = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "base64" and isinstance(value, str) and len(value) > 64:
                    found.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, str) and node.startswith("data:image") and len(node) > 512:
            found.append(node)

    walk(obj)
    out = []
    for value in found:
        payload = value.split(",", 1)[1] if value.startswith("data:") else value
        try:
            out.append(base64.b64decode(payload))
        except Exception:
            pass
    return out


def save_images(args, images):
    paths = []
    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        for index, payload in enumerate(images):
            path = os.path.join(args.out_dir, "%s_%02d.png" % (args.name, index))
            open(path, "wb").write(payload)
            paths.append(path)
    elif args.out and images:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        open(args.out, "wb").write(images[0])
        paths.append(args.out)
    for path in paths:
        print("saved: " + path)
    return paths


def report(response, prefix=""):
    """Print the receipt lines every caller needs for its generation log."""
    if not isinstance(response, dict):
        return
    if response.get("background_job_id"):
        print("job: " + response["background_job_id"])
    if response.get("id") and response.get("status"):
        print("status: " + response["status"])
    usage = response.get("usage")
    if isinstance(usage, dict):
        print("usage: %s %s" % (usage.get("generations", usage.get("usd")),
                                usage.get("type")))
    if isinstance(response.get("detail"), str):
        print(prefix + "detail: " + response["detail"])


def poll_job(job_id, args, wait_default):
    wait = args.wait if args.wait else wait_default
    deadline = time.monotonic() + wait
    while True:
        status, response, _ = api("/background-jobs/" + job_id)
        if status != 200:
            print("HTTP %d" % status)
            print(json.dumps(response, ensure_ascii=False)[:400] if response else "")
            sys.exit(1)
        state = (response or {}).get("status")
        if state not in (None, "processing", "pending", "queued"):
            return response
        if time.monotonic() > deadline:
            sys.exit("job %s still processing after the wait limit; it keeps "
                     "running - fetch it later with: python pixlab.py job %s"
                     % (job_id, job_id))
        print("status: processing")
        time.sleep(5)


def finish(args, response, wait_default):
    """Handle both call shapes: the image came inline, or a job id did."""
    if not isinstance(response, dict):
        sys.exit("unexpected response")
    job_id = response.get("background_job_id")
    if response.get("status") in ("processing", "pending", "queued") and response.get("id"):
        if args.command == "job":
            sys.exit("job %s is still %s; fetch it later with: "
                     "python pixlab.py wait %s" % (response["id"], response["status"],
                                                   response["id"]))
        job_id = response["id"]
    if job_id:
        response = poll_job(job_id, args, wait_default)
    if isinstance(response, dict) and response.get("status") == "failed":
        report(response)
        sys.exit(1)  # a failed job is never charged
    report(response)
    images = decode_images(response)
    if not images:
        sys.exit("no image payloads found in the response; inspect the --raw file")
    save_images(args, images)


def size(text):
    width, height = text.lower().split("x")
    return {"width": int(width), "height": int(height)}


def description(args):
    if args.description_file:
        return open(args.description_file, encoding="utf-8").read().strip()
    if args.description:
        return args.description
    sys.exit("give --description or --description-file")


def optional(args, name, key=None, cast=None):
    value = getattr(args, name)
    if value is None:
        return {}
    if cast is not None:
        value = cast(value)
    return {key or name.replace("_", "-"): value}


def add_output(parser):
    parser.add_argument("--out", help="save the first decoded image here")
    parser.add_argument("--out-dir", help="save every decoded image here")
    parser.add_argument("--name", default="result", help="name stem for --out-dir")
    parser.add_argument("--raw", help="save the full JSON response here")
    parser.add_argument("--http-timeout", type=int, default=180)
    parser.add_argument("--wait", type=int, help="seconds to poll an async job")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("balance")

    p = commands.add_parser("upload")
    p.add_argument("file")

    p = commands.add_parser("pixen")
    p.add_argument("--description"), p.add_argument("--description-file")
    p.add_argument("--size", required=True, type=size)
    p.add_argument("--no-background", action="store_true")
    p.add_argument("--view"), p.add_argument("--direction"), p.add_argument("--outline")
    p.add_argument("--detail")
    p.add_argument("--seed", type=int)
    add_output(p)

    p = commands.add_parser("edit-pixen")
    p.add_argument("--image", required=True)
    p.add_argument("--description"), p.add_argument("--description-file")
    p.add_argument("--width", type=int), p.add_argument("--height", type=int)
    p.add_argument("--no-background", dest="no_background", action="store_true")
    p.add_argument("--with-background", dest="no_background", action="store_false")
    p.add_argument("--seed", type=int)
    p.set_defaults(no_background=None)
    add_output(p)

    p = commands.add_parser("v2")
    p.add_argument("--description"), p.add_argument("--description-file")
    p.add_argument("--size", required=True, type=size)
    p.add_argument("--reference", action="append", default=[])
    p.add_argument("--style")
    p.add_argument("--with-background", dest="no_background", action="store_false")
    p.set_defaults(no_background=True)
    p.add_argument("--seed", type=int)
    add_output(p)

    p = commands.add_parser("to-pixelart")
    p.add_argument("--image", required=True)
    p.add_argument("--size", required=True, type=size)
    p.add_argument("--out-size", required=True, type=size)
    p.add_argument("--init-strength", type=int)
    p.add_argument("--fixer", action="store_true")
    p.add_argument("--text-guidance", type=float)
    p.add_argument("--seed", type=int)
    add_output(p)

    p = commands.add_parser("animate")
    p.add_argument("--first-frame", required=True)
    p.add_argument("--description"), p.add_argument("--description-file")
    p.add_argument("--frames", type=int)
    p.add_argument("--direction"), p.add_argument("--view")
    p.add_argument("--subject"), p.add_argument("--pose")
    p.add_argument("--last-frame")
    p.add_argument("--opaque", action="store_true", help="keep an opaque backdrop")
    p.add_argument("--seed", type=int)
    add_output(p)

    p = commands.add_parser("correct")
    p.add_argument("--image", required=True)
    p.add_argument("--strength", type=float)
    add_output(p)

    p = commands.add_parser("reduce-colors")
    p.add_argument("--image", required=True)
    p.add_argument("--palette-image")
    p.add_argument("--num-colors", type=int)
    p.add_argument("--dithering", default=None, choices=["none", "2x2", "4x4", "8x8"])
    add_output(p)

    p = commands.add_parser("unzoom")
    p.add_argument("--image", required=True)
    p.add_argument("--quantize", type=int)
    add_output(p)

    p = commands.add_parser("resize")
    p.add_argument("--image", required=True)
    p.add_argument("--description"), p.add_argument("--description-file")
    p.add_argument("--size", required=True, type=size, help="the source image's size")
    p.add_argument("--out-size", required=True, type=size)
    p.add_argument("--no-background", dest="no_background", action="store_true")
    p.add_argument("--with-background", dest="no_background", action="store_false")
    p.set_defaults(no_background=None)
    p.add_argument("--seed", type=int)
    add_output(p)

    p = commands.add_parser("job")
    p.add_argument("job_id")
    add_output(p)

    p = commands.add_parser("wait")
    p.add_argument("job_id")
    add_output(p)

    args = parser.parse_args()
    run(args)


def run(args):
    command = args.command
    if command == "balance":
        status, response, _ = api("/balance")
        print("HTTP %d" % status)
        if status == 200:
            sub = response["subscription"]
            print("plan: %s (%s)" % (sub["plan"], sub["status"]))
            print("generations: %s of %s left" % (sub["generations"], sub["total"]))
            print("credits: %s usd" % response["credits"]["usd"])
        else:
            print(json.dumps(response, ensure_ascii=False)[:400])
            sys.exit(1)
        return

    if command == "upload":
        payload = open(args.file, "rb").read()
        status, response, _ = api("/uploads", method="POST",
                                  multipart=("file", os.path.basename(args.file), payload))
        print("HTTP %d" % status)
        print(json.dumps(response, ensure_ascii=False)[:300])
        sys.exit(0 if status == 200 else 1)

    if command in ("job", "wait"):
        args.out_dir = args.out_dir or os.path.curdir
        response = poll_job(args.job_id, args, wait_default=600) if command == "wait" \
            else None
        if command == "job":
            status, response, _ = api("/background-jobs/" + args.job_id)
            if status != 200:
                print("HTTP %d" % status)
                sys.exit(1)
        finish(args, response, wait_default=600)
        return

    if command == "pixen":
        body = {"description": description(args), "image_size": args.size}
        body["no_background"] = args.no_background
        for flag, key in [("view", "view"), ("direction", "direction"),
                          ("outline", "outline"), ("detail", "detail")]:
            body.update(optional(args, flag, key))
        body.update(optional(args, "seed", "seed", int))
        wait_default = 60

    elif command == "edit-pixen":
        body = {"image": {"base64": data_url(args.image)}, "description": description(args)}
        body.update(optional(args, "width", "width", int))
        body.update(optional(args, "height", "height", int))
        if args.no_background is not None:
            body["no_background"] = args.no_background
        body.update(optional(args, "seed", "seed", int))
        wait_default = 180

    elif command == "v2":
        # /generate-image-v2: text-to-image with optional reference images
        # (subject guidance, up to 4) and a style image; answers as a job.
        body = {"description": description(args), "image_size": args.size}
        if args.reference:
            # ReferenceImage: {"image": Base64Image, "size": the image's size,
            # optional "usage_description"}
            body["reference_images"] = []
            for f in args.reference:
                w, h = image_size(f)
                body["reference_images"].append(
                    {"image": {"base64": data_url(f)}, "size": {"width": w, "height": h}})
        if args.style:
            body["style_image"] = {"image": {"base64": data_url(args.style)}}
        body["no_background"] = args.no_background
        body.update(optional(args, "seed", "seed", int))
        wait_default = 300

    elif command == "to-pixelart":
        body = {"image": {"base64": data_url(args.image)},
                "image_size": args.size, "output_size": args.out_size}
        body.update(optional(args, "init_strength", "init_image_strength", int))
        if args.fixer:
            body["fixer"] = True
        body.update(optional(args, "text_guidance", "text_guidance_scale", float))
        body.update(optional(args, "seed", "seed", int))
        wait_default = 60

    elif command == "resize":
        # /resize: a generative re-render of the image at the target size.
        body = {"description": description(args),
                "reference_image": {"base64": data_url(args.image)},
                "reference_image_size": args.size,
                "target_size": args.out_size}
        if args.no_background is not None:
            body["no_background"] = args.no_background
        body.update(optional(args, "seed", "seed", int))
        wait_default = 300

    elif command == "animate":
        body = {"first_frame": {"base64": data_url(args.first_frame)},
                "description": description(args)}
        body.update(optional(args, "frames", "frame_count", int))
        for flag, key in [("direction", "direction"), ("view", "view"),
                          ("subject", "subject_description"), ("pose", "initial_pose")]:
            body.update(optional(args, flag, key))
        if args.last_frame:
            body["last_frame"] = {"base64": data_url(args.last_frame)}
        if args.opaque:
            body["no_background"] = False
        body.update(optional(args, "seed", "seed", int))
        wait_default = 480  # pixminimax takes one to six minutes

    elif command == "correct":
        body = {"images": [{"base64": data_url(args.image)}]}
        body.update(optional(args, "strength", "strength", float))
        wait_default = 60

    elif command == "reduce-colors":
        body = {"images": [{"base64": data_url(args.image)}]}
        if args.palette_image:
            body["palette_image"] = {"base64": data_url(args.palette_image)}
        body.update(optional(args, "num_colors", "num_colors", int))
        body.update(optional(args, "dithering", "dithering"))
        wait_default = 60

    elif command == "unzoom":
        body = {"image": {"base64": data_url(args.image)}}
        body.update(optional(args, "quantize", "quantize", int))
        wait_default = 60

    else:
        sys.exit("unknown command")

    endpoint = {"pixen": "/create-image-pixen",
                "edit-pixen": "/edit-image-pixen",
                "v2": "/generate-image-v2",
                "to-pixelart": "/image-to-pixelart",
                "resize": "/resize",
                "animate": "/animate-pixminimax",
                "correct": "/correct-pixelart",
                "reduce-colors": "/reduce-colors",
                "unzoom": "/unzoom"}[command]
    status, response, _ = api(endpoint, method="POST", body=body,
                              http_timeout=args.http_timeout)
    if args.raw:
        # decode and save the images even when the raw write fails: the
        # generation is charged the moment the call answers
        os.makedirs(os.path.dirname(os.path.abspath(args.raw)), exist_ok=True)
        open(args.raw, "w", encoding="utf-8").write(json.dumps(response, ensure_ascii=False))
        print("raw: " + args.raw)
    if status != 200 and status != 202:
        print("HTTP %d" % status)
        print(json.dumps(response, ensure_ascii=False)[:600] if response else "")
        sys.exit(1)  # a refused call is not charged; fix the request, do not blind-retry
    finish(args, response, wait_default)


if __name__ == "__main__":
    main()
