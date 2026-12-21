#!/usr/bin/env python3
"""Generate one ImagineArt image or video asset and download it.

Stdlib only. Reads IMAGINE_API_KEY from the environment; never prints it.
Use --dry-run to print the request body without spending credits.
"""
import argparse
import ipaddress
import json
import os
import shutil
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.imagine.art/v1"
DEFAULT_MODELS = {"image": "imagineart-2.0", "video": "happy-wan"}


class ApiError(Exception):
    pass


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
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        raise ApiError(f"ImagineArt API error {exc.code}: {detail or exc.reason}") from None
    except urllib.error.URLError as exc:
        raise ApiError(f"ImagineArt API request failed: {exc.reason}") from None


def output_url(payload):
    data = payload.get("data") or {}
    for field in ("images", "videos"):
        items = data.get(field) or []
        if items and items[0].get("url"):
            return items[0]["url"]
    return None


def prepare_destination(out):
    """Return an absolute path inside the cwd, rejecting every symlink.

    Runs before any paid submission so a bad destination never spends
    credits, and the download itself opens with O_NOFOLLOW.
    """
    root = os.path.realpath(os.getcwd())
    dest = os.path.normpath(os.path.join(root, out))
    if os.path.commonpath([root, dest]) != root or dest == root:
        raise ValueError("--out must be a file path inside the current project")
    parts = os.path.relpath(dest, root).split(os.sep)
    current = root
    for part in parts[:-1]:
        current = os.path.join(current, part)
        if os.path.islink(current):
            raise ValueError(f"--out parent is a symlink: {current}")
        if os.path.exists(current) and not os.path.isdir(current):
            raise ValueError(f"--out parent is not a directory: {current}")
        os.makedirs(current, exist_ok=True)
        if os.path.islink(current):
            raise ValueError(f"--out parent is a symlink: {current}")
    if os.path.islink(dest):
        raise ValueError(f"--out is a symlink: {dest}")
    if os.path.isdir(dest):
        raise ValueError(f"--out is a directory: {dest}")
    return dest


def validate_download_url(url):
    """Only public HTTPS hosts: no file://, credentials, or private IPs."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("output URL must be https")
    if parsed.username or parsed.password:
        raise ValueError("output URL must not contain credentials")
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("output URL host is not public")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("output URL host must be a hostname, not an IP address")
    try:
        addresses = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError(f"output URL host does not resolve: {host}") from None
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if not ip.is_global:
            raise ValueError("output URL host resolves to a non-public address")
    return url


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_download_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, dest):
    validate_download_url(url)
    opener = urllib.request.build_opener(_CheckedRedirects())
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(dest, flags, 0o644)
    try:
        with os.fdopen(fd, "wb") as target, opener.open(url, timeout=120) as resp:
            shutil.copyfileobj(resp, target)
    except BaseException:
        try:
            os.unlink(dest)
        except OSError:
            pass
        raise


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

    try:
        dest = prepare_destination(args.out)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    key = os.environ.get("IMAGINE_API_KEY")
    if not key:
        print("IMAGINE_API_KEY is not set", file=sys.stderr)
        return 2

    try:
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
                download(url, dest)
                print(args.out)
                return 0
            if state == "failed":
                print(f"generation failed: {status}", file=sys.stderr)
                return 1
            time.sleep(5)
    except (ApiError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("timed out waiting for generation", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
