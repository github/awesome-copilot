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
import http.client
import ssl
import stat
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.imagine.art/v1"
DEFAULT_MODELS = {"image": "imagineart-2.0", "video": "happy-wan"}
MAX_DOWNLOAD_BYTES = 1024 * 1024 * 1024
DOWNLOAD_DEADLINE_SECONDS = 600


class ApiError(Exception):
    pass


def build_body(kind, prompt, model, aspect_ratio):
    inputs = {"prompt": prompt}
    if aspect_ratio:
        inputs["aspect_ratio"] = aspect_ratio
    return {"model": model or DEFAULT_MODELS[kind], "input": inputs}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects on authenticated API requests.

    The default handler would forward the bearer key to the redirect
    target, including over plain HTTP. Returning None makes urlopen
    raise HTTPError for the 3xx instead, which request() reports.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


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
        with _OPENER.open(req, timeout=60) as resp:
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
    cannot redirect the download outside the project. Platforms without
    dir_fd/O_NOFOLLOW (including Windows junctions) are rejected before
    any paid submission. Returns (parent_fd, filename).
    """
    root = os.path.realpath(os.getcwd())
    dest = os.path.normpath(os.path.join(root, out))
    if os.path.commonpath([root, dest]) != root or dest == root:
        raise ValueError("--out must be a file path inside the current project")
    parts = os.path.relpath(dest, root).split(os.sep)
    if os.open not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW"):
        raise ValueError(
            "secure --out handling needs POSIX dir_fd and O_NOFOLLOW; "
            "this platform is not supported"
        )
    # Open "." rather than the resolved pathname: the descriptor stays
    # anchored to the actual working directory even if an ancestor is
    # renamed and replaced with a symlink after root was resolved.
    fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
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
    """Resolve once and return (parsed, public addresses) for pinning."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("output URL must be https")
    if parsed.username or parsed.password:
        raise ValueError("output URL must not contain credentials")
    if parsed.port not in (None, 443):
        raise ValueError("output URL must use port 443")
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
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ValueError(f"output URL host does not resolve: {host}") from None
    addresses = []
    for family, _, _, _, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0])
        if not ip.is_global:
            raise ValueError("output URL host resolves to a non-public address")
        item = (family, sockaddr)
        if item not in addresses:
            addresses.append(item)
    if not addresses:
        raise ValueError(f"output URL host does not resolve: {host}")
    return parsed, addresses


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to a pre-validated IP; verify TLS against the hostname."""

    def __init__(self, host, addresses, timeout):
        super().__init__(host, 443, timeout=timeout,
                         context=ssl.create_default_context())
        self._addresses = addresses

    def connect(self):
        last = None
        for family, sockaddr in self._addresses:
            sock = socket.socket(family, socket.SOCK_STREAM)
            sock.settimeout(self.timeout)
            try:
                sock.connect(sockaddr)
                # server_hostname drives SNI and certificate hostname
                # checks, so pinning the IP cannot weaken TLS identity.
                self.sock = self._context.wrap_socket(
                    sock, server_hostname=self.host)
                return
            except OSError as exc:
                last = exc
                sock.close()
        raise last or OSError("could not connect to output host")


def _open_pinned(url, deadline):
    """GET url (following <=5 redirects), each hop DNS-pinned."""
    for _ in range(6):
        parsed, addresses = validate_download_url(url)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError("download deadline exceeded")
        conn = _PinnedHTTPSConnection(
            parsed.hostname, addresses, timeout=min(120, remaining))
        path = urllib.parse.urlunsplit(("", "", parsed.path or "/",
                                         parsed.query, ""))
        conn.request("GET", path, headers={
            "Host": parsed.hostname,
            "User-Agent": "imagineart-media-assets",
            "Accept-Encoding": "identity",
        })
        resp = conn.getresponse()
        if resp.status in (301, 302, 303, 307, 308):
            location = resp.getheader("Location")
            resp.close(); conn.close()
            if not location:
                raise ValueError("redirect without a Location header")
            url = urllib.parse.urljoin(url, location)
            continue
        if resp.status != 200:
            resp.close(); conn.close()
            raise ValueError(f"download failed with HTTP {resp.status}")
        return conn, resp
    raise ValueError("too many redirects")


def download(url, parent_fd, name):
    """Download to a temporary sibling, then replace the destination.

    The existing asset survives a failed transfer, and every filesystem
    step stays anchored to parent_fd so a swapped-in symlink parent
    cannot redirect the write. The transfer is capped in bytes and
    total time, and each connection (redirects included) is pinned to
    an address validated as public, closing the DNS-rebinding gap
    between validation and connect.
    """
    deadline = time.monotonic() + DOWNLOAD_DEADLINE_SECONDS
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
        conn, resp = _open_pinned(url, deadline)
        try:
            length = resp.getheader("Content-Length")
            expected = None
            if length is not None:
                try:
                    expected = int(length)
                except ValueError:
                    raise ValueError("download has an invalid Content-Length") from None
                if expected < 0:
                    raise ValueError("download has an invalid Content-Length")
                if expected > MAX_DOWNLOAD_BYTES:
                    raise ValueError("download exceeds the size limit")
            total = 0
            with os.fdopen(fd, "wb") as target:
                fd = None
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise ValueError("download deadline exceeded")
                    # Bound the blocking read itself by the time left,
                    # not just the gaps between reads: a slow-drip host
                    # cannot hold one read past the deadline. read1
                    # returns after a single socket read, so the timeout
                    # is re-armed against fresh remaining time each loop.
                    if conn.sock is not None:
                        conn.sock.settimeout(remaining)
                    try:
                        chunk = resp.read1(1024 * 256)
                    except (TimeoutError, socket.timeout):
                        raise ValueError("download deadline exceeded") from None
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_BYTES:
                        raise ValueError("download exceeds the size limit")
                    target.write(chunk)
            # A truncated 200 must not replace the existing asset:
            # HTTPResponse.read can hit EOF short of Content-Length
            # without raising, so verify the byte count ourselves.
            if total == 0:
                raise ValueError("download was empty")
            if expected is not None and total != expected:
                raise ValueError(
                    f"download incomplete: got {total} of {expected} bytes")
        finally:
            resp.close(); conn.close()
        os.replace(tmp, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
    except BaseException:
        if fd is not None:
            os.close(fd)
        try:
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
        os.close(parent_fd)
    print("timed out waiting for generation", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
