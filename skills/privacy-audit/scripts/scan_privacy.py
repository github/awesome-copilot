#!/usr/bin/env python3
"""Scan a repo or build folder for anything that sends data off the device. Stdlib only.

    scan_privacy.py PATH [--allow HOST ...] [--own HOST ...] [--json] [--max-mb N] [--build-output]

Categories: fetches (resources a browser loads by itself), network code, dependencies,
trackers/SDKs, cookies, permissions, headers (HTML without a CSP meta tag). Findings are evidence for
a human verdict, not a verdict: compare them with what the README and privacy policy promise.

Only hostnames are reported for URLs, never paths, query strings or credentials; a URL whose host
cannot be read safely is listed as incomplete. A JS string joined with "+" to something other than a
string literal, and ending inside its authority, is reported as a host built at run time. Network code is reported by library name, not source text.
Symbolic links are not followed and pipes, sockets and devices are not read; both are listed as
incomplete. Use --build-output when PATH is a built site, so folders named build/, out/, release/ etc.
inside it are scanned too. In a source scan, bin/, obj/, target/, build/, out/ and release/ are skipped
only where they are known build output, test folders are skipped, and each such folder is listed under
"skipped" (it does not change the exit code). Files that cannot be read or are larger than --max-mb are
listed as "incomplete" rather than silently skipped.

Exit codes: 0 nothing found, 1 findings, 2 incomplete scan or bad target.
"""
from __future__ import annotations

import argparse
import bisect
import json
import os
import re
import stat
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

# Dependency folders, virtual environments and caches: never the project's own shipped code, skipped quietly.
QUIET_SKIP = {"node_modules", ".git", ".venv", "venv", "__pycache__", ".dart_tool", ".gradle", "Pods", ".next",
              ".astro", "coverage", ".pytest_cache", "site-packages"}
TEST_DIRS = {"tests", "test", "__tests__"}
DOTNET_PROJECT = {".csproj", ".fsproj", ".vbproj", ".sln"}
TEXT_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".astro", ".vue", ".svelte",
            ".py", ".pyw", ".cs", ".dart", ".rs", ".json", ".xml", ".yaml", ".yml", ".toml", ".gradle", ".kts",
            ".csproj", ".txt", ".plist", ".webmanifest", ".php", ".svg"}
WEB_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".astro", ".vue", ".svelte", ".svg"}
MARKUP_EXT = {".html", ".htm", ".astro", ".vue", ".svelte", ".jsx", ".tsx", ".svg"}

# Each pattern ends where a CSS or JS literal starts; group 1 is its opening quote, if any. The literal is
# decoded (escapes included) before deciding whether it is a URL, so "https\3a //" or "\x2f\x2f" count too.
URL_PREFIX = re.compile(r"(?i:https?:)?[/\\]{2,}")  # browsers accept any run of / and \ here
MAX_AUTHORITY = 2000
MAX_LITERAL = MAX_AUTHORITY + 100  # decoded characters read per literal: scheme, slashes and the authority
TEXT_FETCH_PATTERNS = [
    ("css url()", "css", re.compile(r"url\(\s*([\"']?)")),
    ("css @import", "css", re.compile(r"@import\s+(?:url\(\s*)?([\"']?)")),
    ("js request", "js", re.compile(r"\b(?:fetch|sendBeacon|axios(?:\.\w{1,10})?|\.open)[ \t]*\(\s*(?:[\"'`]\w{1,10}[\"'`]\s*,\s*)?([\"'`])")),
    ("js import", "js", re.compile(r"\bfrom[ \t]*([\"'])")),
    ("js import", "js", re.compile(r"\bimport(?:[ \t]*\([ \t]*|[ \t]*)([\"'])")),
]
# Tag attributes that make a browser load a resource without a click.
RESOURCE_ATTRS = {
    "script": {"src", "href", "xlink:href"}, "img": {"src", "srcset"}, "iframe": {"src"}, "frame": {"src"}, "source": {"src", "srcset"},
    "audio": {"src"}, "video": {"src", "poster"}, "track": {"src"}, "embed": {"src"}, "object": {"data"},
    "input": {"src"}, "image": {"href", "xlink:href"}, "use": {"href", "xlink:href"}, "feimage": {"href", "xlink:href"},
}
# HTML and CSS separate tokens only with ASCII whitespace; str.isspace() and str.split() also take NBSP
# and other Unicode spaces, which would cut a URL inside its userinfo and report a credential as the host.
ASCII_WS = " \t\n\f\r"
NON_FETCH_LINK_RELS = {"alternate", "canonical", "me", "sitemap", "author", "license", "help", "search", "next", "prev"}

# Each match is reported by a fixed library label (its group 1, or the fixed label given), never as raw
# source, so comments or strings on the same line cannot carry secrets into the report.
NETWORK_CODE = [
    (".py .pyw", re.compile(r"^[ \t]*(?:import|from)[ \t]+(requests|urllib3|urllib\.request|httpx|aiohttp|socket|http\.client|websockets?|ftplib|smtplib)\b", re.M)),
    # "from urllib import parse, request": only names, commas and parentheses, so a comment cannot match.
    (".py .pyw", re.compile(r"^[ \t]*from[ \t]+urllib[ \t]+import[ \t]+[\w, \t()]{0,200}?\brequest\b", re.M), "urllib.request"),
    (".cs", re.compile(r"\b(HttpClient|WebClient|HttpWebRequest|TcpClient|UdpClient|WebSocket)\b")),
    (".dart", re.compile(r"""import\s+['"]package:(http|dio|web_socket_channel|firebase_\w{1,40})/""")),
    (".rs", re.compile(r"\b(reqwest|ureq|hyper)::")),
    (".js .ts .mjs .cjs .jsx .tsx .vue .svelte .astro",
     re.compile(r"""(?:\brequire\(\s*|\bfrom\s+|\bimport\s+|\bimport\(\s*)['"]((?:node:)?(?:https?|http2|net|tls|dgram)|axios|node-fetch|got|ws|undici|ky|superagent)['"]""")),
    (".js .ts .mjs .cjs .jsx .tsx .vue .svelte .astro .html .htm",
     # fetch() is the global function, also as window./globalThis./self.fetch, but not someObject.fetch().
     re.compile(r"\bnew[ \t]+(XMLHttpRequest|WebSocket|EventSource|RTCPeerConnection)\b"
                r"|(?<![\w.$])(?:(?:window|globalThis|self)[ \t]*\.[ \t]*)?(fetch)[ \t]*\(|\.[ \t]*(sendBeacon)[ \t]*\(")),
]
DEPENDENCY_FILES = {
    "requirements.txt": re.compile(r"(?im)^(requests|httpx|aiohttp|urllib3|sentry-sdk|posthog|mixpanel)\b"),
    "pyproject.toml": re.compile(r"(?im)[\"'](requests|httpx|aiohttp|sentry-sdk|posthog)\b"),
    "pubspec.yaml": re.compile(r"(?m)^[ \t]+(http|dio|firebase_\w{1,40}|sentry_flutter|amplitude_flutter|mixpanel_flutter):"),
    "package.json": re.compile(r"\"(axios|node-fetch|@sentry/[\w-]{1,40}|posthog-js|mixpanel-browser|@amplitude/[\w-]{1,40}|@segment/[\w-]{1,40}|firebase)\""),
    "Cargo.toml": re.compile(r"(?m)^(reqwest|ureq|tauri-plugin-http)\s*="),
}
TRACKERS = re.compile(r"google-analytics\.com|googletagmanager\.com|gtag\(|\bga\(\s*['\"]create|firebase(?:app|analytics)?|crashlytics|sentry\.io|@sentry/|sentry_sdk|mixpanel|amplitude|segment\.(?:io|com)|hotjar|connect\.facebook\.net|fbq\(|clarity\.ms|appcenter|plausible\.io|goatcounter\.com|posthog|matomo|umami", re.I)
COOKIES = re.compile(r"document\.cookie[ \t]*=(?!=)|\bcookieStore\.set\(|\bSet-Cookie\b|\bres\.cookie\(|\bsetcookie\(|\.set_cookie\(|\bResponse\.Cookies\.Append\(|\bCookies\.Append\(", re.I)
ANDROID_PERMS = re.compile(r"android\.permission\.(INTERNET|ACCESS_FINE_LOCATION|ACCESS_COARSE_LOCATION|CAMERA|RECORD_AUDIO|READ_CONTACTS|READ_PHONE_STATE|ACCESS_NETWORK_STATE)")
ELECTRON_RISK = re.compile(r"webSecurity\s*:\s*false|allowRunningInsecureContent\s*:\s*true")


def safe(s: str) -> str:
    """Escape control and bidi-format characters so repo-controlled names cannot forge the report."""
    return "".join(c if c.isprintable() or c == " " else f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}" for c in s)


class MarkupScanner(HTMLParser):
    """Collects resource URLs a browser fetches on its own, plus <html> and CSP <meta> presence."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.urls: list[tuple[int, str, str]] = []  # (line, label, url)
        self.has_html = False
        self.has_csp = False

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        a: dict[str, str] = {}
        for k, v in attrs:
            a.setdefault(k.lower(), v or "")  # like browsers, the first of duplicate attributes wins
        if tag == "html":
            self.has_html = True
        elif tag == "meta" and a.get("http-equiv", "").strip().lower() == "content-security-policy" and a.get("content", "").strip():
            self.has_csp = True
        elif tag == "link":
            rels = set(re.split(f"[{ASCII_WS}]+", a.get("rel", "").lower())) - {""}
            # Skip a link only when every rel is a non-fetching one: rel="preload alternate" still loads.
            if a.get("href") and not (rels and rels <= NON_FETCH_LINK_RELS):
                self.urls.append((line, "html link", a["href"]))
        for attr in RESOURCE_ATTRS.get(tag, ()):
            value = a.get(attr, "")
            if not value:
                continue
            candidates = srcset_urls(value) if attr == "srcset" else [value]
            for c in candidates:
                self.urls.append((line, f"html {tag} {attr}", c))

    handle_startendtag = handle_starttag


ALWAYS_SKIP = {"node_modules", ".git"}


def skip_reason(d: Path) -> str | None:
    """Why folder d is left out of a source scan: "" to skip it quietly, a reason to skip it and list it
    under "skipped", or None to scan it. Names such as bin/ and release/ are skipped only where they are
    known build output, so Rust src/bin/, a Node CLI's bin/ and Android src/release/ are scanned."""
    name, parent = d.name, d.parent
    if name in QUIET_SKIP or name.startswith("."):
        return ""
    if name in TEST_DIRS:
        return "test folder (tests do not ship); rerun with --build-output to include it"
    try:
        if name in {"bin", "obj"} and any(p.suffix.lower() in DOTNET_PROJECT for p in parent.iterdir()):
            return ".NET build output next to a project file; rerun with --build-output to include it"
        if name == "target" and any((parent / n).is_file() for n in ("Cargo.toml", "pom.xml", "build.sbt")):
            return "Rust or Maven build output; rerun with --build-output to include it"
    except OSError:
        return None
    if name in {"build", "out", "release"} and parent.name != "src":
        return "build output folder; scan the built app with --build-output if it ships"
    return None


def files(root: Path, max_bytes: int, incomplete: list[dict], build_output: bool = False,
          skipped: list[dict] | None = None):
    def rel(p: Path) -> str:
        return str(p.relative_to(root)) if root.is_dir() else p.name

    def excluded(e: Path) -> str | None:
        if build_output:
            return "" if e.name in ALWAYS_SKIP else None
        return skip_reason(e)

    if not root.is_dir() and not root.is_file():
        incomplete.append({"path": root.name, "reason": "not a regular file or directory, not read"})
        return
    if root.is_file():
        size = root.stat().st_size
        if size > max_bytes:
            incomplete.append({"path": root.name, "reason": f"{size:,} bytes, over the --max-mb limit; rerun with a higher --max-mb"})
        else:
            yield root
        return
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            entries = list(d.iterdir())
        except OSError as e:
            incomplete.append({"path": rel(d) or ".", "reason": f"cannot list directory: {e.strerror or e}"})
            continue
        for e in entries:
            try:
                if e.is_symlink() or (hasattr(e, "is_junction") and e.is_junction()):
                    # Never follow links out of (or back into) the scanned tree, but say what was left out
                    # when it would otherwise have been scanned.
                    if (e.suffix.lower() in TEXT_EXT or e.name in DEPENDENCY_FILES or e.is_dir()) and excluded(e) is None:
                        incomplete.append({"path": rel(e), "reason": "symbolic link or junction, not followed; scan its target separately"})
                    continue
                if e.is_dir():
                    why = excluded(e)
                    if why is None:
                        stack.append(e)
                    elif why and skipped is not None:
                        skipped.append({"path": rel(e), "reason": why})
                elif e.suffix.lower() in TEXT_EXT or e.name in DEPENDENCY_FILES:
                    if e.name == "package-lock.json":
                        continue
                    if not e.is_file():
                        # A named pipe, socket or device could block the read or never end.
                        incomplete.append({"path": rel(e), "reason": "not a regular file (pipe, socket or device), not read"})
                        continue
                    size = e.stat().st_size
                    if size > max_bytes:
                        incomplete.append({"path": rel(e), "reason": f"{size:,} bytes, over the --max-mb limit; rerun with a higher --max-mb"})
                        continue
                    yield e
            except OSError as err:
                incomplete.append({"path": rel(e), "reason": f"cannot stat: {err.strerror or err}"})


class Lines:
    """Maps a character offset to a 1-based line number in O(log n)."""

    def __init__(self, text: str) -> None:
        self.starts = [m.start() for m in re.finditer("\n", text)]

    def __call__(self, pos: int) -> int:
        return bisect.bisect_left(self.starts, pos) + 1


HOSTNAME = re.compile(r"[\w.-]{1,253}|[0-9a-f:.]{2,45}")  # DNS name (IDN letters too) or IP literal


def srcset_urls(value: str) -> list[str]:
    """URLs in a srcset, split as the HTML standard does: a URL is a run of non-ASCII-whitespace characters,
    so a comma or a Unicode space such as NBSP inside it (even in userinfo) does not end it; only trailing
    commas do."""
    urls, i, n = [], 0, len(value)
    while i < n:
        while i < n and (value[i] in ASCII_WS or value[i] == ","):
            i += 1
        start = i
        while i < n and value[i] not in ASCII_WS:
            i += 1
        url = value[start:i]
        if url.endswith(","):
            url = url.rstrip(",")
        else:  # skip the descriptors ("2x", "300w") up to the next comma outside parentheses
            depth = 0
            while i < n and not (value[i] == "," and depth == 0):
                depth += {"(": 1, ")": -1}.get(value[i], 0)
                i += 1
        if url:
            urls.append(url)
    return urls


HEX = set("0123456789abcdefABCDEF")


def decode_literal(text: str, pos: int, lang: str, quote: str) -> tuple[str, bool, int]:
    """Decode the CSS or JS literal that starts at text[pos] (just after its opening quote, if any).

    Returns (value, closed, end): end is the index of the character that stopped reading. Escapes are decoded the way the language does (JS \\xHH, \\uHHHH, \\u{H..};
    CSS \\H{1,6}), so a URL is read as the browser sees it. Reading stops at the closing quote, or for an
    unquoted CSS url() at ASCII whitespace or ")", or after MAX_LITERAL decoded characters (closed is False then).
    """
    out: list[str] = []
    i, n = pos, len(text)
    while i < n:
        if len(out) >= MAX_LITERAL:
            return "".join(out), False, i
        c = text[i]
        if quote and c == quote:
            return "".join(out), True, i
        if not quote and (c in ASCII_WS or c in ")\"'("):
            return "".join(out), True, i
        if quote != "`" and c in "\r\n":
            return "".join(out), True, i  # unterminated string ends at the line break
        if c != "\\" or i + 1 >= n:
            out.append(c)
            i += 1
            continue
        nxt = text[i + 1]
        if nxt in "\r\n":  # line continuation
            i += 3 if text[i + 1:i + 3] == "\r\n" else 2
            continue
        if lang == "css":
            j = i + 1
            while j < n and j - i <= 6 and text[j] in HEX:
                j += 1
            if j > i + 1:
                code = int(text[i + 1:j], 16)
                out.append(chr(code) if 0 < code <= 0x10FFFF and not 0xD800 <= code <= 0xDFFF else "\ufffd")
                if text[j:j + 2] == "\r\n":
                    j += 2
                elif j < n and text[j] in " \t\n\r\f":
                    j += 1
                i = j
                continue
            out.append(nxt)
            i += 2
            continue
        # JavaScript
        if nxt == "x" and all(ch in HEX for ch in text[i + 2:i + 4]) and len(text[i + 2:i + 4]) == 2:
            out.append(chr(int(text[i + 2:i + 4], 16)))
            i += 4
        elif nxt == "u" and text[i + 2:i + 3] == "{":
            close = text.find("}", i + 3, i + 12)
            digits = text[i + 3:close] if close != -1 else ""
            if digits and all(ch in HEX for ch in digits) and int(digits, 16) <= 0x10FFFF:
                out.append(chr(int(digits, 16)))
                i = close + 1
            else:
                out.append(nxt)
                i += 2
        elif nxt == "u" and len(text[i + 2:i + 6]) == 4 and all(ch in HEX for ch in text[i + 2:i + 6]):
            out.append(chr(int(text[i + 2:i + 6], 16)))
            i += 6
        else:
            out.append({"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}.get(nxt, nxt))
            i += 2
    return "".join(out), True, i


CSS_WS = re.compile(f"[{ASCII_WS}]*")
JS_JOIN = re.compile(r"\s*\+\s*([\"'`])")


def literal_continues(text: str, end: int) -> bool:
    """True when the JS string that closed at text[end] is followed by "+", so more text is joined onto it."""
    return bool(re.match(r"\s*\+(?!\+)", text[end + 1:end + 200]))


def bad_unquoted_css_url(text: str, end: int) -> bool:
    """True when an unquoted CSS url() stopped at something other than ")" (after optional whitespace).

    CSS makes that a bad URL, which the browser does not load: url(https://alice s3cr@cdn/x) is not a
    request to "alice"."""
    m = CSS_WS.match(text, end)
    return m.end() >= len(text) or text[m.end()] != ")"


def url_host(url: str, complete: bool = True, continued: bool = False) -> tuple[str, str | None]:
    """Hostname of url, if it is an http(s) or protocol-relative URL.

    url must be the whole decoded value (an attribute value, a decoded literal or one srcset URL);
    complete is False when it was cut at MAX_LITERAL; continued is True when it is a JS string joined to
    more text with "+", so an authority that runs to its end is not known yet. The whole authority (up to "/", "\\", "?" or "#",
    as browsers read it) is taken before splitting at its last "@", so userinfo, even with spaces, commas
    or escaped characters in it, is never mistaken for the host. Returns ("host", name), ("dynamic", None)
    for a templated host, ("long", None) when the authority is over MAX_AUTHORITY characters or was cut,
    ("bad", None) when no valid hostname can be read, or ("none", None) for anything that is not such a
    URL. Only "host" carries text from the source, and only a validated hostname.
    """
    # Like browsers: drop tabs/newlines, trim leading and trailing spaces and control characters.
    url = re.sub(r"[\t\n\r]", "", url).strip("\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f\x10\x11\x12\x13"
                                             "\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f ")
    m = URL_PREFIX.match(url)
    if not m:
        return "none", None
    start = end = m.end()
    while end < len(url) and url[end] not in "/\\?#":
        end += 1
    if end - start > MAX_AUTHORITY or (end == len(url) and not complete):
        return "long", None
    hostport = url[start:end].rpartition("@")[2]
    if not hostport:
        return "none", None
    # "https://admin:" + token + "@api.example.com": the literal ends inside the userinfo, so what looks
    # like its host may be a username or part of a token.
    if "{" in hostport or (continued and end == len(url)):  # ${host} or {{ host }}
        return "dynamic", None
    try:
        parsed = urlparse("https://" + hostport)
        name, _port = parsed.hostname, parsed.port  # .port raises ValueError for a non-numeric port
    except ValueError:
        return "bad", None
    if not name or not HOSTNAME.fullmatch(name):
        return "bad", None
    return "host", name.rstrip(".")


def read_regular(f: Path, max_bytes: int) -> str:
    """Read f only if it is still a regular file once opened, and at most max_bytes + 1 bytes of it.

    The walker already skips pipes and devices; checking the open handle as well closes the gap where
    the path is swapped for one between the walk and the read. O_NONBLOCK keeps open() from waiting on
    a FIFO, and O_NOFOLLOW from following a link put there in the meantime (both POSIX only).
    """
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(f, flags)
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            raise OSError(0, "not a regular file (pipe, socket or device), not read")
        data = fh.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise OSError(0, f"over {max_bytes:,} bytes, over the --max-mb limit; rerun with a higher --max-mb")
    # Same text as Path.read_text() gave: universal newlines.
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def manifest_source_set(f: Path) -> str:
    """Android source set of a manifest: src/<set>/AndroidManifest.xml -> <set>."""
    return f.parent.name.lower()


def scan(root: Path, allow: set[str], own: set[str], max_bytes: int,
         build_output: bool = False) -> tuple[list[dict], list[dict], list[dict]]:
    out: list[dict] = []
    incomplete: list[dict] = []
    skipped: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    root_is_dir = root.is_dir()

    def rel(f: Path) -> str:
        return str(f.relative_to(root)) if root_is_dir else f.name

    def add(cat, f, line, detail):
        name = rel(f)
        key = (cat, name, detail)  # one entry per (category, file, detail) keeps minified bundles readable
        if key not in seen:
            seen.add(key)
            out.append({"category": cat, "file": name, "line": line, "detail": detail})

    def check_url(f, line, label, url, complete=True, continued=False):
        kind, h = url_host(url, complete, continued)
        if kind == "host":
            if h not in own and not any(h == a or h.endswith("." + a) for a in allow):
                add("fetch", f, line, f"{label} -> {h}")  # hostname only: no userinfo, path, query or fragment
        elif kind == "dynamic":
            add("fetch", f, line, f"{label} -> host built at run time; check where it points")
        elif kind == "long":
            incomplete.append({"path": f"{rel(f)}:{line}", "reason": f"{label}: URL authority over {MAX_AUTHORITY:,} characters, not checked"})
        elif kind == "bad":
            incomplete.append({"path": f"{rel(f)}:{line}", "reason": f"{label}: URL host could not be read, check it by hand"})

    for f in files(root, max_bytes, incomplete, build_output, skipped):
        try:
            text = read_regular(f, max_bytes)
        except OSError as e:
            incomplete.append({"path": rel(f), "reason": f"cannot read: {e.strerror or e}"})
            continue
        ext = f.suffix.lower()
        line_of = Lines(text)
        if ext in WEB_EXT:
            if ext in MARKUP_EXT:
                p = MarkupScanner()
                try:
                    p.feed(text)
                    p.close()
                except Exception as e:  # malformed markup must not abort the whole scan
                    incomplete.append({"path": rel(f), "reason": f"markup parse error: {e}"})
                for line, label, url in p.urls:
                    # Browsers strip leading/trailing spaces and drop tabs/newlines inside URL attributes.
                    check_url(f, line, label, url)
                if ext in {".html", ".htm"} and p.has_html and not p.has_csp:
                    add("header", f, 1, "HTML page without a Content-Security-Policy meta tag")
            for name, lang, pat in TEXT_FETCH_PATTERNS:
                for m in pat.finditer(text):
                    quote = m.group(1)
                    value, closed, end = decode_literal(text, m.end(), lang, quote)
                    if lang == "css" and not quote and closed and "url(" in m.group(0) and bad_unquoted_css_url(text, end):
                        continue  # a bad URL: the browser loads nothing
                    continued = False
                    if lang == "js" and quote:
                        # Join "a" + "b" + `c` as JS does; anything else after "+" makes the rest unknown.
                        while closed and end < len(text) and text[end] == quote and len(value) < MAX_LITERAL:
                            nxt = JS_JOIN.match(text, end + 1)
                            if not nxt:
                                continued = literal_continues(text, end)
                                break
                            quote = nxt.group(1)
                            more, closed, end = decode_literal(text, nxt.end(), lang, quote)
                            value += more
                        if len(value) >= MAX_LITERAL:
                            closed = False
                    check_url(f, line_of(m.start()), name, value, closed, continued)
            m = ELECTRON_RISK.search(text)
            if m:
                add("permission", f, line_of(m.start()), f"Electron: {m.group(0)}")
        for exts, pat, *fixed in NETWORK_CODE:
            if ext in exts.split():
                for m in pat.finditer(text):
                    label = fixed[0] if fixed else next(g for g in m.groups() if g)
                    add("network code", f, line_of(m.start()), label)
        if f.name in DEPENDENCY_FILES:
            for m in DEPENDENCY_FILES[f.name].finditer(text):
                add("dependency", f, line_of(m.start()), m.group(1))
        for m in TRACKERS.finditer(text):
            if f.name in DEPENDENCY_FILES and m.group(0).lower() == "firebase":
                continue
            add("tracker", f, line_of(m.start()), m.group(0))
        for m in COOKIES.finditer(text):
            add("cookie", f, line_of(m.start()), m.group(0).strip())
        if f.name == "AndroidManifest.xml":
            # Flutter adds INTERNET to debug/profile manifests for hot reload; only main/ ships in release.
            debug_only = manifest_source_set(f) in ("debug", "profile")
            for m in ANDROID_PERMS.finditer(text):
                add("permission", f, line_of(m.start()), m.group(0) + ("  (debug/profile build only, not in release)" if debug_only else ""))
        if "capabilities" in f.parts and ext == ".json" and re.search(r"\"http:(default|allow)", text):
            add("permission", f, 1, "Tauri http capability enabled")

    skipped.sort(key=lambda i: i["path"])
    return out, incomplete, skipped


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--allow", nargs="*", default=[], help="hosts that are disclosed and fine (subdomains match too)")
    ap.add_argument("--own", nargs="*", default=[], help="the site's own hosts")
    ap.add_argument("--json", action="store_true", help="print {findings, incomplete} as JSON")
    ap.add_argument("--build-output", action="store_true",
                    help="PATH is a built site: also scan folders named build/, out/, release/, dot-folders etc.")
    ap.add_argument("--max-mb", type=float, default=10.0, help="largest file to scan, in MB (default 10)")
    args = ap.parse_args()

    root = Path(args.path).resolve()
    if not root.exists():
        print(f"error: {safe(args.path)} does not exist", file=sys.stderr)
        return 2
    findings, incomplete, skipped = scan(root, set(args.allow), set(args.own), int(args.max_mb * 1_000_000), args.build_output)

    if args.json:
        print(json.dumps({"findings": findings, "incomplete": incomplete, "skipped": skipped}, ensure_ascii=False, indent=2))
    else:
        order = ["tracker", "fetch", "network code", "dependency", "cookie", "permission", "header"]
        for cat in order:
            items = [f for f in findings if f["category"] == cat]
            if items:
                print(f"\n== {cat} ({len(items)})")
                for i in items[:60]:
                    print(f"  {safe(i['file'])}:{i['line']}  {safe(i['detail'])}")
                if len(items) > 60:
                    print(f"  ... {len(items) - 60} more")
        if incomplete:
            print(f"\n== incomplete ({len(incomplete)}): these were NOT scanned")
            for i in incomplete[:60]:
                print(f"  {safe(i['path'])}  {safe(i['reason'])}")
        if skipped:
            print(f"\n== skipped folders ({len(skipped)}): not scanned; a claim that depends on them is unverified")
            for i in skipped[:60]:
                print(f"  {safe(i['path'])}  {safe(i['reason'])}")
            if len(skipped) > 60:
                print(f"  ... {len(skipped) - 60} more")
        if incomplete:
            summary = f"INCOMPLETE scan, {len(findings)} finding(s) so far; fix the paths above before trusting a clean result"
        elif findings:
            summary = f"{len(findings)} finding(s) to check against the privacy claims"
        else:
            summary = "nothing found that leaves the device"
        print(f"\n{safe(str(root))}: {summary}")

    if incomplete:
        return 2
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
