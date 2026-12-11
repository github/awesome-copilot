#!/usr/bin/env python3
"""Scan a repo or build folder for anything that sends data off the device. Stdlib only.

    scan_privacy.py PATH [--allow HOST ...] [--own HOST ...] [--json]

Categories: fetches (resources a browser loads by itself), network code, trackers/SDKs,
permissions, headers (HTML without a CSP). Findings are evidence for a human verdict, not a
verdict: compare them with what the README and privacy policy promise.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "bin", "obj", "target", ".dart_tool",
             "build", ".gradle", "Pods", ".next", ".astro", "out", "release", "coverage", ".pytest_cache",
             "site-packages", "tests", "test", "__tests__"}
TEXT_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".astro", ".vue", ".svelte",
            ".py", ".pyw", ".cs", ".dart", ".rs", ".json", ".xml", ".yaml", ".yml", ".toml", ".gradle", ".kts",
            ".csproj", ".txt", ".plist", ".webmanifest"}
MAX_BYTES = 2_000_000

FETCH_PATTERNS = [
    ("html src", re.compile(r"<(?:script|img|iframe|source|audio|video|track|embed|input)\b[^>]*?\s(?:src|srcset|poster|data)=[\"']([^\"']+)[\"']", re.I)),
    ("html link", re.compile(r"<link\b(?![^>]*rel=[\"'](?:alternate|canonical|me|sitemap|author|license)[\"'])[^>]*?\shref=[\"']([^\"']+)[\"']", re.I)),
    ("css url()", re.compile(r"url\(\s*[\"']?(https?://[^\"')]+)")),
    ("css @import", re.compile(r"@import\s+(?:url\()?[\"']?(https?://[^\"')\s;]+)")),
    ("js request", re.compile(r"\b(?:fetch|sendBeacon|axios(?:\.\w+)?|\.open)\(\s*(?:[\"'`]\w+[\"'`]\s*,\s*)?[\"'`](https?://[^\"'`]+)")),
    ("js import", re.compile(r"\bimport\s*(?:[^\"']*from\s*)?[\"'](https?://[^\"']+)")),
]

NETWORK_CODE = [
    (".py", re.compile(r"^\s*(?:import|from)\s+(requests|urllib3?|urllib\.request|httpx|aiohttp|socket|http\.client|websocket|ftplib|smtplib)\b", re.M)),
    (".cs", re.compile(r"\b(HttpClient|WebClient|HttpWebRequest|TcpClient|UdpClient|WebSocket)\b")),
    (".dart", re.compile(r"""import\s+['"]package:(http|dio|web_socket_channel|firebase_\w+)/""")),
    (".rs", re.compile(r"\b(reqwest|ureq|hyper)::")),
    (".js .ts .mjs .cjs", re.compile(r"""require\(\s*['"](https?|axios|node-fetch|got|ws)['"]\)|from\s+['"](axios|node-fetch|got|ws|undici)['"]""")),
]
DEPENDENCY_FILES = {
    "requirements.txt": re.compile(r"(?im)^(requests|httpx|aiohttp|urllib3|sentry-sdk|posthog|mixpanel)\b"),
    "pyproject.toml": re.compile(r"(?im)[\"'](requests|httpx|aiohttp|sentry-sdk|posthog)\b"),
    "pubspec.yaml": re.compile(r"(?m)^\s+(http|dio|firebase_\w+|sentry_flutter|amplitude_flutter|mixpanel_flutter):"),
    "package.json": re.compile(r"\"(axios|node-fetch|@sentry/\w+|posthog-js|mixpanel-browser|@amplitude/\w+|@segment/\w+|firebase)\""),
    "Cargo.toml": re.compile(r"(?m)^(reqwest|ureq|tauri-plugin-http)\s*="),
}
TRACKERS = re.compile(r"google-analytics\.com|googletagmanager\.com|gtag\(|\bga\(\s*['\"]create|firebase(?:app|analytics)?|crashlytics|sentry\.io|@sentry/|sentry_sdk|mixpanel|amplitude|segment\.(?:io|com)|hotjar|connect\.facebook\.net|fbq\(|clarity\.ms|appcenter|plausible\.io|goatcounter\.com|posthog|matomo|umami", re.I)
ANDROID_PERMS = re.compile(r"android\.permission\.(INTERNET|ACCESS_FINE_LOCATION|ACCESS_COARSE_LOCATION|CAMERA|RECORD_AUDIO|READ_CONTACTS|READ_PHONE_STATE|ACCESS_NETWORK_STATE)")
ELECTRON_RISK = re.compile(r"webSecurity\s*:\s*false|allowRunningInsecureContent\s*:\s*true")


def files(root: Path):
    if root.is_file():
        yield root
        return
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for e in entries:
            if e.is_dir():
                if e.name not in SKIP_DIRS and not e.name.startswith("."):
                    stack.append(e)
            elif e.suffix.lower() in TEXT_EXT or e.name in DEPENDENCY_FILES:
                if e.stat().st_size <= MAX_BYTES and not e.name.endswith((".min.js.map", "package-lock.json")):
                    yield e


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def host(url: str) -> str | None:
    if url.startswith("//"):
        url = "https:" + url
    if not re.match(r"https?://", url, re.I):
        return None
    return urlparse(url).hostname


def scan(root: Path, allow: set[str], own: set[str]) -> list[dict]:
    out = []

    def add(cat, f, pos_or_line, detail, text=None):
        ln = line_of(text, pos_or_line) if text is not None else pos_or_line
        out.append({"category": cat, "file": str(f.relative_to(root) if root.is_dir() else f), "line": ln, "detail": detail})

    for f in files(root):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        ext = f.suffix.lower()
        if ext in {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".astro", ".vue", ".svelte"}:
            for name, pat in FETCH_PATTERNS:
                for m in pat.finditer(text):
                    for cand in (c.strip().split()[0] for c in m.group(1).split(",") if c.strip()):
                        h = host(cand)
                        if h and h not in own and not any(h == a or h.endswith("." + a) for a in allow):
                            add("fetch", f, m.start(), f"{name}: {cand[:120]}", text)
            if ext in {".html", ".htm"} and re.search(r"<html\b", text, re.I) and "content-security-policy" not in text.lower():
                add("header", f, 1, "HTML page without a Content-Security-Policy meta tag")
            if ELECTRON_RISK.search(text):
                m = ELECTRON_RISK.search(text)
                add("permission", f, m.start(), f"Electron: {m.group(0)}", text)
        for exts, pat in NETWORK_CODE:
            if ext in exts.split():
                for m in pat.finditer(text):
                    add("network code", f, m.start(), m.group(0).strip()[:100], text)
        if f.name in DEPENDENCY_FILES:
            for m in DEPENDENCY_FILES[f.name].finditer(text):
                add("dependency", f, m.start(), f"{m.group(1) if m.lastindex else m.group(0)}", text)
        for m in TRACKERS.finditer(text):
            if f.name in DEPENDENCY_FILES and m.group(0).lower() in ("firebase",):
                continue
            add("tracker", f, m.start(), m.group(0), text)
        if f.name == "AndroidManifest.xml":
            # Flutter puts INTERNET in debug/profile manifests for hot reload; only main/ ships.
            debug_only = any(p in ("debug", "profile") for p in f.parts)
            for m in ANDROID_PERMS.finditer(text):
                add("permission", f, m.start(), m.group(0) + ("  (debug/profile build only, not in release)" if debug_only else ""), text)
        if "capabilities" in f.parts and ext == ".json" and re.search(r"\"http:(default|allow)", text):
            add("permission", f, 1, "Tauri http capability enabled")
    # One entry per (category, file, detail) keeps minified bundles readable.
    seen, unique = set(), []
    for o in out:
        k = (o["category"], o["file"], o["detail"])
        if k not in seen:
            seen.add(k)
            unique.append(o)
    return unique


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--allow", nargs="*", default=[], help="hosts that are disclosed and fine (e.g. x.goatcounter.com)")
    ap.add_argument("--own", nargs="*", default=[], help="the site's own hosts")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    root = Path(args.path).resolve()
    findings = scan(root, set(args.allow), set(args.own))
    if args.json:
        print(json.dumps(findings, ensure_ascii=False, indent=2))
        return 1 if findings else 0
    order = ["tracker", "fetch", "network code", "dependency", "permission", "header"]
    for cat in order:
        items = [f for f in findings if f["category"] == cat]
        if items:
            print(f"\n== {cat} ({len(items)})")
            for i in items[:60]:
                print(f"  {i['file']}:{i['line']}  {i['detail']}")
            if len(items) > 60:
                print(f"  ... {len(items) - 60} more")
    print(f"\n{root}: " + ("nothing found that leaves the device" if not findings else f"{len(findings)} finding(s) to check against the privacy claims"))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
