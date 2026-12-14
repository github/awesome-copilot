#!/usr/bin/env python3
"""Scan a repo or build folder for anything that sends data off the device. Stdlib only.

    scan_privacy.py PATH [--allow HOST ...] [--own HOST ...] [--json] [--max-mb N] [--build-output]

Categories: fetches (resources a browser loads by itself), network code, dependencies,
trackers/SDKs, cookies, permissions, headers (HTML without a CSP meta tag). Findings are evidence for
a human verdict, not a verdict: compare them with what the README and privacy policy promise.

Only hostnames are reported for URLs, never paths, query strings or credentials; a URL whose host
cannot be read safely is listed as incomplete. Network code is reported by library name, not source text.
Symbolic links are not followed but listed as incomplete. Use --build-output when PATH is a built site, so folders
named build/, out/, release/ etc. inside it are scanned too. Files that cannot be read or are larger than --max-mb are
listed as "incomplete" rather than silently skipped.

Exit codes: 0 nothing found, 1 findings, 2 incomplete scan or bad target.
"""
from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "bin", "obj", "target", ".dart_tool",
             "build", ".gradle", "Pods", ".next", ".astro", "out", "release", "coverage", ".pytest_cache",
             "site-packages", "tests", "test", "__tests__"}
TEXT_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".astro", ".vue", ".svelte",
            ".py", ".pyw", ".cs", ".dart", ".rs", ".json", ".xml", ".yaml", ".yml", ".toml", ".gradle", ".kts",
            ".csproj", ".txt", ".plist", ".webmanifest", ".php", ".svg"}
WEB_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".astro", ".vue", ".svelte", ".svg"}
MARKUP_EXT = {".html", ".htm", ".astro", ".vue", ".svelte", ".jsx", ".tsx", ".svg"}

# Where an absolute or protocol-relative URL starts. Group 1 is the opening quote, if any: the URL
# runs to the matching quote, or for an unquoted CSS url() to ")". Bounded quantifiers keep patterns linear.
URL_START = r"(?=(?i:https?:)?[/\\]{2})"
URL_PREFIX = re.compile(r"(?i:https?:)?[/\\]{2,}")  # browsers accept any run of / and \ here
MAX_AUTHORITY = 2000
TEXT_FETCH_PATTERNS = [
    ("css url()", re.compile(r"url\(\s*([\"']?)" + URL_START)),
    ("css @import", re.compile(r"@import\s+(?:url\(\s*)?([\"']?)" + URL_START)),
    ("js request", re.compile(r"\b(?:fetch|sendBeacon|axios(?:\.\w{1,10})?|\.open)[ \t]*\(\s*(?:[\"'`]\w{1,10}[\"'`]\s*,\s*)?([\"'`])" + URL_START)),
    ("js import", re.compile(r"\bfrom[ \t]*([\"'])" + URL_START)),
    ("js import", re.compile(r"\bimport(?:[ \t]*\([ \t]*|[ \t]*)([\"'])" + URL_START)),
]
# Tag attributes that make a browser load a resource without a click.
RESOURCE_ATTRS = {
    "script": {"src", "href", "xlink:href"}, "img": {"src", "srcset"}, "iframe": {"src"}, "frame": {"src"}, "source": {"src", "srcset"},
    "audio": {"src"}, "video": {"src", "poster"}, "track": {"src"}, "embed": {"src"}, "object": {"data"},
    "input": {"src"}, "image": {"href", "xlink:href"}, "use": {"href", "xlink:href"}, "feimage": {"href", "xlink:href"},
}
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
            rels = set(a.get("rel", "").lower().split())
            # Skip a link only when every rel is a non-fetching one: rel="preload alternate" still loads.
            if a.get("href") and not (rels and rels <= NON_FETCH_LINK_RELS):
                self.urls.append((line, "html link", a["href"]))
        for attr in RESOURCE_ATTRS.get(tag, ()):
            value = a.get(attr, "")
            if not value:
                continue
            candidates = [c.strip().split()[0] for c in value.split(",") if c.strip()] if attr == "srcset" else [value.strip()]
            for c in candidates:
                self.urls.append((line, f"html {tag} {attr}", c))

    handle_startendtag = handle_starttag


ALWAYS_SKIP = {"node_modules", ".git"}


def files(root: Path, max_bytes: int, incomplete: list[dict], build_output: bool = False):
    def rel(p: Path) -> str:
        return str(p.relative_to(root)) if root.is_dir() else p.name

    if root.is_file():
        size = root.stat().st_size
        if size > max_bytes:
            incomplete.append({"path": root.name, "reason": f"{size:,} bytes, over the --max-mb limit; rerun with a higher --max-mb"})
        else:
            yield root
        return
    skip = ALWAYS_SKIP if build_output else SKIP_DIRS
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
                    if (e.name not in skip and not (e.name.startswith(".") and not build_output)
                            and (e.suffix.lower() in TEXT_EXT or e.name in DEPENDENCY_FILES or e.is_dir())):
                        incomplete.append({"path": rel(e), "reason": "symbolic link or junction, not followed; scan its target separately"})
                    continue
                if e.is_dir():
                    if e.name not in skip and not (e.name.startswith(".") and not build_output):
                        stack.append(e)
                elif e.suffix.lower() in TEXT_EXT or e.name in DEPENDENCY_FILES:
                    if e.name == "package-lock.json":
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


def url_host(text: str, pos: int, stops: str) -> tuple[str, str | None]:
    """Hostname of the http(s) or protocol-relative URL that starts at text[pos].

    The whole authority is read first (up to "/", "\\", "?", "#", whitespace or a character in stops) and
    only then split at its last "@", so userinfo can never be mistaken for the host. Returns one of
    ("host", name), ("dynamic", None) for a templated host, ("long", None) when the authority is longer
    than MAX_AUTHORITY, ("bad", None) when no valid hostname can be read, or ("none", None) when text[pos]
    starts no URL. Only "host" carries text from the source, and only a validated hostname.
    """
    m = URL_PREFIX.match(text, pos)
    if not m:
        return "none", None
    start = end = m.end()
    while end < len(text) and end - start <= MAX_AUTHORITY:
        c = text[end]
        if c in "/\\?#" or c.isspace() or c in stops:
            break
        end += 1
    if end - start > MAX_AUTHORITY:
        return "long", None
    hostport = text[start:end].rpartition("@")[2]
    if not hostport:
        return "none", None
    if "{" in hostport:  # ${host} or {{ host }}
        return "dynamic", None
    try:
        parsed = urlparse("https://" + hostport)
        name, _port = parsed.hostname, parsed.port  # .port raises ValueError for a non-numeric port
    except ValueError:
        return "bad", None
    if not name or not HOSTNAME.fullmatch(name):
        return "bad", None
    return "host", name.rstrip(".")


def manifest_source_set(f: Path) -> str:
    """Android source set of a manifest: src/<set>/AndroidManifest.xml -> <set>."""
    return f.parent.name.lower()


def scan(root: Path, allow: set[str], own: set[str], max_bytes: int, build_output: bool = False) -> tuple[list[dict], list[dict]]:
    out: list[dict] = []
    incomplete: list[dict] = []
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

    def check_url(f, line, label, text, pos=0, stops=""):
        kind, h = url_host(text, pos, stops)
        if kind == "host":
            if h not in own and not any(h == a or h.endswith("." + a) for a in allow):
                add("fetch", f, line, f"{label} -> {h}")  # hostname only: no userinfo, path, query or fragment
        elif kind == "dynamic":
            add("fetch", f, line, f"{label} -> host built at run time; check where it points")
        elif kind == "long":
            incomplete.append({"path": f"{rel(f)}:{line}", "reason": f"{label}: URL authority over {MAX_AUTHORITY:,} characters, not checked"})
        elif kind == "bad":
            incomplete.append({"path": f"{rel(f)}:{line}", "reason": f"{label}: URL host could not be read, check it by hand"})

    for f in files(root, max_bytes, incomplete, build_output):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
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
                    check_url(f, line, label, re.sub(r"[\t\n\r]", "", url.strip()))
                if ext in {".html", ".htm"} and p.has_html and not p.has_csp:
                    add("header", f, 1, "HTML page without a Content-Security-Policy meta tag")
            for name, pat in TEXT_FETCH_PATTERNS:
                for m in pat.finditer(text):
                    quote = m.group(1)
                    # A quoted URL ends at its closing quote; an unquoted CSS url() also ends at ")".
                    stops = quote + "<>" if quote else ")\"'`<>"
                    check_url(f, line_of(m.start()), name, text, m.end(), stops)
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

    return out, incomplete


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
    findings, incomplete = scan(root, set(args.allow), set(args.own), int(args.max_mb * 1_000_000), args.build_output)

    if args.json:
        print(json.dumps({"findings": findings, "incomplete": incomplete}, ensure_ascii=False, indent=2))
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
