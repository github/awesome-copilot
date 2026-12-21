#!/usr/bin/env python3
"""Generate one ImagineArt image or video asset and download it.

Stdlib only. Reads IMAGINE_API_KEY from the environment; never prints it.
Use --dry-run to print the request body without spending credits.
"""
import argparse
import json
import os
import sys
import time
import urllib.request

BASE = "https://api.imagine.art/v1"
DEFAULT_MODELS = {"image": "imagineart-2.0", "video": "happy-wan"}


def build_body(kind, prompt, model, aspect_ratio):
    inputs = {"prompt": prompt}
    if aspect_ratio:
        inputs["aspect_ratio"] = aspect_ratio
    return {"model": model or DEFAULT_MODELS[kind], "input": inputs}


def request(method, path, key, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def output_url(payload):
    data = payload.get("data") or {}
    for field in ("images", "videos"):
        items = data.get(field) or []
        if items and items[0].get("url"):
            return items[0]["url"]
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["image", "video"])
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--model")
    parser.add_argument("--aspect-ratio")
    parser.add_argument("--out", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    body = build_body(args.kind, args.prompt, args.model, args.aspect_ratio)
    if args.dry_run:
        print(json.dumps(body, indent=2))
        return 0

    key = os.environ.get("IMAGINE_API_KEY")
    if not key:
        print("IMAGINE_API_KEY is not set", file=sys.stderr)
        return 2

    submitted = request("POST", f"/{args.kind}/generate", key, body)
    job_id = (submitted.get("data") or {}).get("id")
    if not job_id:
        print(f"submit returned no job id: {submitted}", file=sys.stderr)
        return 1

    deadline = time.time() + 600
    while time.time() < deadline:
        status = request("GET", f"/generations/{job_id}/status", key)
        state = (status.get("data") or {}).get("status")
        if state == "completed":
            url = output_url(status)
            if not url:
                print(f"completed without output url: {status}", file=sys.stderr)
                return 1
            os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
            urllib.request.urlretrieve(url, args.out)
            print(args.out)
            return 0
        if state == "failed":
            print(f"generation failed: {status}", file=sys.stderr)
            return 1
        time.sleep(5)
    print("timed out waiting for generation", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
