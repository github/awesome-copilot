#!/usr/bin/env python3
"""Scan a repo or build folder for anything that sends data off the device. Stdlib only.

    scan_privacy.py PATH [--allow HOST ...] [--own HOST ...] [--json] [--max-mb N]

Categories: fetches (resources a browser loads by itself), network code, dependencies,
trackers/SDKs, permissions, headers (HTML without a CSP meta tag). Findings are evidence for
a human verdict, not a verdict: compare them with what the README and privacy policy promise.

Only hostnames are reported for URLs, never paths, query strings or credentials.
Symbolic links are not followed. Files that cannot be read or are larger than --max-mb are
listed as "incomplete" rather than silently skipped.

Exit codes: 0 nothing found, 1 findings, 2 incomplete scan or bad target.
"""
from __future__ import annotations

import argparse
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
            ".csproj", ".txt", ".plist", ".webmanifest"}
WEB_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".astro", ".vue", ".svelte"}
MARKUP_EXT = {".html", ".htm", ".astro", ".vue", ".svelte", ".jsx", ".tsx"}

# Absolute or protocol-relative URL. Bounded quantifiers keep every pattern linear.
URL = r"((?:https?:)?//[^\s\"'`)<>]{1,2000})"
TEXT_FETCH_PATTERNS = [
    ("css url()", re.compile(r"url\(\s*[\"']?" + URL)),
    ("css @import", re.compile(r"@import\s+(?:url\(\s*)?[\"']?" + URL)),
    ("js request", re.compile(r"\b(?:fetch|sendBeacon|axios(?:\.\w{1,10})?|\.open)\(\s*(?:[\"'`]\w{1,10}[\"'`]\s*,\s*)?[\"'`]" + URL)),
    ("js import", re.compile(r"\bimport\s*(?:[^\"';\n]{0,300}?\bfrom\s*)?\(?\s*[\"']" + URL)),
]
# Tag attributes that make a browser load a resource without a click.
RESOURCE_ATTRS = {
    "script": {"src"}, "img": {"src", "srcset"}, "iframe": {"src"}, "frame": {"src"}, "source": {"src", "srcset"},
    "audio": {"src"}, "video": {"src", "poster"}, "track": {"src"}, "embed": {"src"}, "object": {"data"},
    "input": {"src"}, "image": {"href", "xlink:href"}, "use": {"href", "xlink:href"},
}
NON_FETCH_LINK_RELS = {"alternate", "canonical", "me", "sitemap", "author", "license", "help", "search", "next", "prev"}

NETWORK_CODE = [
    (".py .pyw", re.compile(r"^[ \t]*(?:import|from)[ \t]+(requests|urllib3?|urllib\.request|httpx|aiohttp|socket|http\.client|websockets?|ftplib|smtplib)\b", re.M)),
    (".cs", re.compile(r"\b(HttpClient|WebClient|HttpWebRequest|TcpClient|UdpClient|WebSocket)\b")),
    (".dart", re.compile(r"""import\s+['"]package:(http|dio|web_socket_channel|firebase_\w{1,40})/""")),
    (".rs", re.compile(r"\b(reqwest|ureq|hyper)::")),
    (".js .ts .mjs .cjs .jsx .tsx .vue .svelte .astro",
     re.compile(r"""(?:\brequire\(\s*|\bfrom\s+|\bimport\s+|\bimport\(\s*)['"]((?:node:)?(?:https?|http2|net|tls|dgram)|axios|node-fetch|got|ws|undici|ky|superagent)['"]""")),
]
DEPENDENCY_FILES = {
    "requirements.txt": re.compile(r"(?im)^(requests|httpx|aiohttp|urllib3|sentry-sdk|posthog|mixpanel)\b"),
    "pyproject.toml": re.compile(r"(?im)[\"'](requests|httpx|aiohttp|sentry-sdk|posthog)\b"),
    "pubspec.yaml": re.compile(r"(?m)^[ \t]+(http|dio|firebase_\w{1,40}|sentry_flutter|amplitude_flutter|mixpanel_flutter):"),
    "package.json": re.compile(r"\"(axios|node-fetch|@sentry/[\w-]{1,40}|posthog-js|mixpanel-browser|@amplitude/[\w-]{1,40}|@segment/[\w-]{1,40}|firebase)\""),
    "Cargo.toml": re.compile(r"(?m)^(reqwest|ureq|tauri-plugin-http)\s*="),
}
TRACKERS = re.compile(r"google-analytics\.com|googletagmanager\.com|gtag\(|\bga\(\s*['\"]create|firebase(?:app|analytics)?|crashlytics|sentry\.io|@sentry/|sentry_sdk|mixpanel|amplitude|segment\.(?:io|com)|hotjar|connect\.facebook\.net|fbq\(|clarity\.ms|appcenter|plausible\.io|goatcounter\.com|posthog|matomo|umami", re.I)
ANDROID_PERMS = re.compile(r"android\.permission\.(INTERNET|ACCESS_FINE_LOCATION|ACCESS_COARSE_LOCATION|CAMERA|RECORD_AUDIO|READ_CONTACTS|READ_PHONE_STATE|ACCESS_NETWORK_STATE)")
ELECTRON_RISK = re.compile(r"webSecurity\s*:\s*false|allowRunningInsecureContent\s*:\s*true")


class MarkupScanner(HTMLParser):
    """Collects resource URLs a browser fetches on its own, plus <html> and CSP <meta> presence."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.urls: list[tuple[int, str, str]] = []  # (line, label, url)
        self.has_html = False
        self.has_csp = False

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html":
            self.has_html = True
        elif tag == "meta" and a.get("http-equiv", "").strip().lower() == "content-security-policy" and a.get("content", "").strip():
            self.has_csp = True
        elif tag == "link":
            rels = set(a.get("rel", "").lower().split())
            if a.get("href") and not rels & NON_FETCH_LINK_RELS:
                self.urls.append((line, "html link", a["href"]))
        for attr in RESOURCE_ATTRS.get(tag, ()):
            value = a.get(attr, "")
            if not value:
                continue
            candidates = [c.strip().split()[0] for c in value.split(",") if c.strip()] if attr == "srcset" else [value.strip()]
            for c in candidates:
                self.urls.append((line, f"html {tag} {attr}", c))

    handle_startendtag = handle_starttag


def files(root: Path, max_bytes: int, incomplete: list[dict]):
    def rel(p: Path) -> str:
        return str(p.relative_to(root)) if root.is_dir() else p.name

    if root.is_file():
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
                    continue  # never follow links out of (or back into) the scanned tree
                if e.is_dir():
                    if e.name not in SKIP_DIRS and not e.name.startswith("."):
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


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def host(url: str) -> str | None:
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    if not re.match(r"https?://", url, re.I):
        return None
    try:
        return urlparse(url).hostname
    except ValueError:
        return None


def manifest_source_set(f: Path) -> str:
    """Android source set of a manifest: src/<set>/AndroidManifest.xml -> <set>."""
    return f.parent.name.lower()


def scan(root: Path, allow: set[str], own: set[str], max_bytes: int) -> tuple[list[dict], list[dict]]:
    out: list[dict] = []
    incomplete: list[dict] = []

    def rel(f: Path) -> str:
        return str(f.relative_to(root)) if root.is_dir() else f.name

    def add(cat, f, line, detail):
        out.append({"category": cat, "file": rel(f), "line": line, "detail": detail})

    def check_url(f, line, label, url):
        h = host(url)
        if h and h not in own and not any(h == a or h.endswith("." + a) for a in allow):
            add("fetch", f, line, f"{label} -> {h}")  # hostname only: no path, query or credentials

    for f in files(root, max_bytes, incomplete):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            incomplete.append({"path": rel(f), "reason": f"cannot read: {e.strerror or e}"})
            continue
        ext = f.suffix.lower()
        if ext in WEB_EXT:
            if ext in MARKUP_EXT:
                p = MarkupScanner()
                try:
                    p.feed(text)
                    p.close()
                except Exception as e:  # malformed markup must not abort the whole scan
                    incomplete.append({"path": rel(f), "reason": f"markup parse error: {e}"})
                for line, label, url in p.urls:
                    check_url(f, line, label, url)
                if ext in {".html", ".htm"} and p.has_html and not p.has_csp:
                    add("header", f, 1, "HTML page without a Content-Security-Policy meta tag")
            for name, pat in TEXT_FETCH_PATTERNS:
                for m in pat.finditer(text):
                    check_url(f, line_of(text, m.start()), name, m.group(1))
            m = ELECTRON_RISK.search(text)
            if m:
                add("permission", f, line_of(text, m.start()), f"Electron: {m.group(0)}")
        for exts, pat in NETWORK_CODE:
            if ext in exts.split():
                for m in pat.finditer(text):
                    add("network code", f, line_of(text, m.start()), m.group(0).strip()[:100])
        if f.name in DEPENDENCY_FILES:
            for m in DEPENDENCY_FILES[f.name].finditer(text):
                add("dependency", f, line_of(text, m.start()), m.group(1))
        for m in TRACKERS.finditer(text):
            if f.name in DEPENDENCY_FILES and m.group(0).lower() == "firebase":
                continue
            add("tracker", f, line_of(text, m.start()), m.group(0))
        if f.name == "AndroidManifest.xml":
            # Flutter adds INTERNET to debug/profile manifests for hot reload; only main/ ships in release.
            debug_only = manifest_source_set(f) in ("debug", "profile")
            for m in ANDROID_PERMS.finditer(text):
                add("permission", f, line_of(text, m.start()), m.group(0) + ("  (debug/profile build only, not in release)" if debug_only else ""))
        if "capabilities" in f.parts and ext == ".json" and re.search(r"\"http:(default|allow)", text):
            add("permission", f, 1, "Tauri http capability enabled")

    # One entry per (category, file, detail) keeps minified bundles readable.
    seen, unique = set(), []
    for o in out:
        k = (o["category"], o["file"], o["detail"])
        if k not in seen:
            seen.add(k)
            unique.append(o)
    return unique, incomplete


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--allow", nargs="*", default=[], help="hosts that are disclosed and fine (subdomains match too)")
    ap.add_argument("--own", nargs="*", default=[], help="the site's own hosts")
    ap.add_argument("--json", action="store_true", help="print {findings, incomplete} as JSON")
    ap.add_argument("--max-mb", type=float, default=10.0, help="largest file to scan, in MB (default 10)")
    args = ap.parse_args()

    root = Path(args.path).resolve()
    if not root.exists():
        print(f"error: {args.path} does not exist", file=sys.stderr)
        return 2
    findings, incomplete = scan(root, set(args.allow), set(args.own), int(args.max_mb * 1_000_000))

    if args.json:
        print(json.dumps({"findings": findings, "incomplete": incomplete}, ensure_ascii=False, indent=2))
    else:
        order = ["tracker", "fetch", "network code", "dependency", "permission", "header"]
        for cat in order:
            items = [f for f in findings if f["category"] == cat]
            if items:
                print(f"\n== {cat} ({len(items)})")
                for i in items[:60]:
                    print(f"  {i['file']}:{i['line']}  {i['detail']}")
                if len(items) > 60:
                    print(f"  ... {len(items) - 60} more")
        if incomplete:
            print(f"\n== incomplete ({len(incomplete)}): these were NOT scanned")
            for i in incomplete[:60]:
                print(f"  {i['path']}  {i['reason']}")
        if incomplete:
            summary = f"INCOMPLETE scan, {len(findings)} finding(s) so far; fix the paths above before trusting a clean result"
        elif findings:
            summary = f"{len(findings)} finding(s) to check against the privacy claims"
        else:
            summary = "nothing found that leaves the device"
        print(f"\n{root}: {summary}")

    if incomplete:
        return 2
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
