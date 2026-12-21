#!/usr/bin/env python3
"""Generate one ImagineArt image or video asset and download it.

Stdlib only. Reads IMAGINE_API_KEY from the environment; never prints it.
Use --dry-run to print the request body without spending credits.
"""
import argparse
import ipaddress
import json
import os
import secrets
import shutil
import stat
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
    """Anchor --out to a directory descriptor inside the cwd.

    Runs before any paid submission so a bad destination never spends
    credits. Parents are created and opened one by one with O_NOFOLLOW
    relative to the previous descriptor, and the final parent descriptor
    stays open across polling: replacing a parent with a symlink later
    cannot redirect the download outside the project. Returns
    (parent_fd, filename), or (None, absolute_path) where dir_fd is
    unavailable.
    """
    root = os.path.realpath(os.getcwd())
    dest = os.path.normpath(os.path.join(root, out))
    if os.path.commonpath([root, dest]) != root or dest == root:
        raise ValueError("--out must be a file path inside the current project")
    parts = os.path.relpath(dest, root).split(os.sep)
    if os.open not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW"):
        current = root
        for part in parts[:-1]:
            current = os.path.join(current, part)
            if os.path.islink(current):
                raise ValueError(f"--out parent is a symlink: {current}")
            os.makedirs(current, exist_ok=True)
            if os.path.islink(current):
                raise ValueError(f"--out parent is a symlink: {current}")
        if os.path.islink(dest) or os.path.isdir(dest):
            raise ValueError(f"--out is a symlink or directory: {dest}")
        return None, dest
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            try:
                os.mkdir(part, 0o755, dir_fd=fd)
            except FileExistsError:
                pass
            # O_NOFOLLOW makes a symlinked parent fail with ELOOP and a
            # plain file fail with ENOTDIR, with no check-then-open gap.
            next_fd = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = next_fd
        try:
            mode = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False).st_mode
        except FileNotFoundError:
            pass
        else:
            if stat.S_ISLNK(mode) or stat.S_ISDIR(mode):
                raise ValueError(f"--out is a symlink or directory: {dest}")
    except BaseException:
        os.close(fd)
        raise
    return fd, parts[-1]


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


def download(url, parent_fd, name):
    """Download to a temporary sibling, then replace the destination.

    The existing asset survives a failed transfer, and every filesystem
    step stays anchored to parent_fd so a swapped-in symlink parent
    cannot redirect the write.
    """
    validate_download_url(url)
    opener = urllib.request.build_opener(_CheckedRedirects())
    if parent_fd is None:
        tmp = f"{name}.{secrets.token_hex(6)}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    else:
        for _ in range(10):
            tmp = f".{name}.{secrets.token_hex(6)}.tmp"
            try:
                fd = os.open(
                    tmp,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    0o644,
                    dir_fd=parent_fd,
                )
                break
            except FileExistsError:
                continue
        else:
            raise OSError("could not create a temporary download file")
    try:
        with os.fdopen(fd, "wb") as target, opener.open(url, timeout=120) as resp:
            shutil.copyfileobj(resp, target)
        if parent_fd is None:
            os.replace(tmp, name)
        else:
            os.replace(tmp, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
    except BaseException:
        try:
            if parent_fd is None:
                os.unlink(tmp)
            else:
                os.unlink(tmp, dir_fd=parent_fd)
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
        parent_fd, dest_name = prepare_destination(args.out)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    key = os.environ.get("IMAGINE_API_KEY")
    if not key:
        if parent_fd is not None:
            os.close(parent_fd)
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
                download(url, parent_fd, dest_name)
                print(args.out)
                return 0
            if state == "failed":
                print(f"generation failed: {status}", file=sys.stderr)
                return 1
            time.sleep(5)
    except (ApiError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        if parent_fd is not None:
            os.close(parent_fd)
    print("timed out waiting for generation", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
