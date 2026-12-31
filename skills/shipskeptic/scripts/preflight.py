#!/usr/bin/env python3
"""Read-only launch-surface checks for a local repository.

ShipSkeptic's agent workflow interprets these mechanical signals. This script
does not judge product quality, truthfulness, or product-market fit, and it
never edits the target repository.
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Optional


VERSION = "0.2.0"
MAX_TEXT_BYTES = 512_000
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "target",
    "__pycache__",
    ".next",
    ".cache",
}
SHELL_LANGS = {
    "",
    "bash",
    "sh",
    "shell",
    "zsh",
    "console",
    "powershell",
    "ps1",
    "cmd",
}
COMMAND_HINT = re.compile(
    r"(?m)^\s*(?:\$\s*)?(?:python3?|pipx?|uv|npm|npx|pnpm|yarn|bun|cargo|go|"
    r"make|docker|git|curl|brew|apt|winget|deno|just)\b"
)
TEST_COMMAND = re.compile(
    r"(?im)\b(?:pytest|python3?\s+-m\s+unittest|npm\s+test|pnpm\s+test|"
    r"yarn\s+test|cargo\s+test|go\s+test|dotnet\s+test|mvn\s+test|"
    r"gradle\s+test|make\s+test|just\s+test)\b"
)
SECRET_PATTERNS = (
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)(authorization\s*:\s*(?:bearer|basic)\s+)[^\s\"']+"),
    re.compile(
        r"(?i)((?:token|secret|password|passwd|api[_-]?key|access[_-]?key|private[_-]?key)"
        r"\s*[:=]\s*)[^\s\"',;]+"
    ),
    re.compile(r"(?i)([?&](?:access_token|token|key|secret|password)=)[^&\s]+"),
)


@dataclass
class Signal:
    id: str
    category: str
    label: str
    status: str
    points: int
    max_points: int
    evidence: str
    fix: str


def read_text(path: Path, limit: int = MAX_TEXT_BYTES) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    if len(data) > limit:
        data = data[:limit]
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def sanitize_evidence(text: object, limit: int = 140) -> str:
    value = str(text).replace("\r", " ").replace("\n", " ")
    for pattern in SECRET_PATTERNS:
        if pattern.groups == 0:
            value = pattern.sub("[REDACTED]", value)
        else:
            value = pattern.sub(r"\1[REDACTED]", value)
    value = re.sub(r"\s+", " ", value).strip()
    if len(value) > limit:
        value = value[: limit - 3].rstrip() + "..."
    return value or "[empty]"


def collect_files(root: Path) -> list[str]:
    files: list[str] = []
    for current, dirs, names in os.walk(root):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in SKIP_DIRS and not (Path(current) / d).is_symlink()
        )
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink():
                continue
            try:
                relative = path.relative_to(root).as_posix()
            except ValueError:
                continue
            files.append(relative)
    return files


def lname(path: str) -> str:
    return path.rsplit("/", 1)[-1].lower()


def first_match(files: Iterable[str], predicate) -> Optional[str]:
    return next((name for name in files if predicate(name)), None)


def frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    meta: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" not in line or line.startswith((" ", "\t")):
            continue
        key, value = line.split(":", 1)
        meta[key.strip().lower()] = value.strip().strip("\"'")
    return meta


def markdown_headings(text: str) -> list[str]:
    headings: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
            if match:
                headings.append(match.group(1))
    return headings


def fenced_blocks(text: str) -> list[tuple[str, str]]:
    pattern = re.compile(r"```([^\n`]*)\n(.*?)```", re.DOTALL)
    return [(m.group(1).strip().lower().split()[0] if m.group(1).strip() else "", m.group(2)) for m in pattern.finditer(text)]


def first_paragraph(text: str) -> str:
    lines = text.splitlines()
    i = 0
    if lines and lines[0].strip().startswith("#"):
        i = 1
    paragraph: list[str] = []
    for line in lines[i:]:
        stripped = line.strip()
        if not stripped:
            if paragraph:
                break
            continue
        if stripped.startswith(("#", "```", "![", "<img", "[![", "---")):
            if paragraph:
                break
            continue
        paragraph.append(stripped)
    return " ".join(paragraph)


def has_demo_url(text: str) -> bool:
    pattern = re.compile(
        r"(?i)https?://[^\s)\"'>]+(?:youtube\.com|youtu\.be|vimeo\.com|loom\.com|"
        r"asciinema\.org|demo|playground|pages\.dev|vercel\.app|streamlit\.app)"
    )
    return bool(pattern.search(text))


def has_non_badge_visual(text: str, files: Iterable[str]) -> bool:
    local_files = set(files)

    def usable(url: str) -> bool:
        trimmed = url.split("#", 1)[0].split("?", 1)[0]
        if re.match(r"(?i)^(?:https?:)?//", trimmed):
            return True
        if trimmed.startswith(("data:", "mailto:")):
            return False
        relative = posixpath.normpath(trimmed.lstrip("/"))
        return (
            not relative.startswith("../")
            and relative not in {".", ".."}
            and relative in local_files
        )

    markdown_images = re.findall(r"!\[([^\]]*)\]\(([^)\s]+)", text)
    for alt, url in markdown_images:
        marker = (alt + " " + url).lower()
        is_badge = any(
            word in marker for word in ("badge", "shield", "build-status", "coverage")
        )
        if not is_badge and usable(url):
            return True
    html_images = re.findall(r"<img\b[^>]*\bsrc=[\"']([^\"']+)", text, flags=re.IGNORECASE)
    return any(
        not any(
            word in url.lower() for word in ("badge", "shield", "build-status", "coverage")
        )
        and usable(url)
        for url in html_images
    )


def read_manifest(root: Path, files: list[str]) -> tuple[bool, bool, str]:
    """Return (manifest exists, name and description found, evidence)."""
    skill = first_match(files, lambda p: lname(p) == "skill.md")
    if skill:
        meta = frontmatter(read_text(root / skill))
        if meta.get("name") and meta.get("description"):
            return True, True, skill
    package_json = first_match(files, lambda p: lname(p) == "package.json")
    if package_json:
        try:
            data = json.loads(read_text(root / package_json))
            return True, bool(data.get("name") and data.get("description")), package_json
        except (ValueError, TypeError, AttributeError):
            return True, False, package_json
    for candidate in ("pyproject.toml", "cargo.toml", "plugin.json", ".codex-plugin/plugin.json"):
        found = first_match(files, lambda p, c=candidate: p.lower() == c)
        if found:
            text = read_text(root / found).lower()
            has_name = bool(re.search(r'["\']?name["\']?\s*[:=]', text) or re.search(r"^name\s*=", text, re.M))
            has_desc = bool(
                re.search(r'["\']?description["\']?\s*[:=]', text)
                or re.search(r"^description\s*=", text, re.M)
            )
            return True, has_name and has_desc, found
    for candidate in ("go.mod", "gemfile", "composer.json"):
        found = first_match(files, lambda p, c=candidate: lname(p) == c)
        if found:
            return True, False, found
    return False, False, ""


def license_kind(text: str) -> Optional[str]:
    lowered = text.lower()
    markers = (
        ("MIT", "permission is hereby granted, free of charge"),
        ("Apache-2.0", "apache license"),
        ("GPL", "gnu general public license"),
        ("BSD", "redistribution and use in source and binary forms"),
        ("MPL-2.0", "mozilla public license"),
        ("Unlicense", "this is free and unencumbered software released into the public domain"),
    )
    for name, marker in markers:
        if marker in lowered:
            return name
    return None


def git_tags(root: Path) -> list[str]:
    if not (root / ".git").exists():
        return []
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "tag", "--list"],
            check=True,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def scan(root: Path) -> dict:
    files = collect_files(root)
    readme = first_match(
        files,
        lambda p: "/" not in p and lname(p) in {"readme.md", "readme.rst", "readme.txt", "readme"},
    )
    readme_text = read_text(root / readme) if readme else ""
    headings = markdown_headings(readme_text)
    blocks = fenced_blocks(readme_text)
    shell_blocks = [body for lang, body in blocks if lang in SHELL_LANGS]
    signals: list[Signal] = []

    def add(
        id_: str,
        category: str,
        label: str,
        status: str,
        points: int,
        max_points: int,
        evidence: str,
        fix: str,
    ) -> None:
        signals.append(Signal(id_, category, label, status, points, max_points, evidence, fix))

    # 1. README with a real overview (10)
    paragraph = first_paragraph(readme_text)
    if readme_text and len(readme_text) >= 300 and len(paragraph) >= 40:
        add("readme_overview", "Clarity", "README with overview", "pass", 10, 10, readme or "", "")
    elif readme:
        add(
            "readme_overview",
            "Clarity",
            "README with overview",
            "warn",
            5,
            10,
            readme,
            "Add a plain-language opening paragraph that names the user, the problem, and the outcome.",
        )
    else:
        add(
            "readme_overview",
            "Clarity",
            "README with overview",
            "fail",
            0,
            10,
            "No root README found",
            "Add a root README with a concise overview and a realistic first-use path.",
        )

    # 2. Scannable structure (6)
    if readme and len(headings) >= 3:
        add("readme_structure", "Clarity", "Scannable README", "pass", 6, 6, f"{readme}: {len(headings)} headings", "")
    elif readme and len(headings) >= 2:
        add("readme_structure", "Clarity", "Scannable README", "warn", 3, 6, f"{readme}: {len(headings)} headings", "Use descriptive headings for overview, quickstart, usage, and support.")
    else:
        add("readme_structure", "Clarity", "Scannable README", "fail", 0, 6, "Fewer than two Markdown headings", "Break the README into short, plainly named sections.")

    # 3. Obvious quickstart (8)
    quick_heading = next(
        (h for h in headings if re.search(r"(?i)quick\s*start|getting started|install|setup|first run", h)),
        None,
    )
    if quick_heading and shell_blocks:
        add("quickstart", "First win", "Quickstart section with command", "pass", 8, 8, f"{readme}: {quick_heading}", "")
    elif quick_heading or shell_blocks:
        add(
            "quickstart",
            "First win",
            "Quickstart section with command",
            "warn",
            4,
            8,
            f"{readme}: quickstart heading={'yes' if quick_heading else 'no'}, shell block={'yes' if shell_blocks else 'no'}",
            "Add a Quickstart heading followed by one copy-paste command.",
        )
    else:
        add("quickstart", "First win", "Quickstart section with command", "fail", 0, 8, readme or "No README", "Show the shortest path from arrival to a first result.")

    # 4. Runnable command (8)
    command_block = next((body for body in shell_blocks if COMMAND_HINT.search(body)), None)
    examples_file = first_match(files, lambda p: p.lower().startswith(("examples/", "example/", "samples/")) and not p.endswith("/"))
    if command_block:
        first_line = next((line.strip() for line in command_block.splitlines() if line.strip()), "command")
        add(
            "runnable_command",
            "First win",
            "Copy-paste command",
            "pass",
            8,
            8,
            sanitize_evidence(f"{readme}: {first_line}", 120),
            "",
        )
    elif examples_file:
        add("runnable_command", "First win", "Copy-paste command", "warn", 4, 8, examples_file, "Put the shortest runnable command in the README itself.")
    else:
        add("runnable_command", "First win", "Copy-paste command", "fail", 0, 8, "No shell command found", "Include one minimal command a new user can execute safely.")

    # 5. Visible proof (10)
    visual = has_non_badge_visual(readme_text, files) or has_demo_url(readme_text)
    example_asset = first_match(
        files,
        lambda p: p.lower().startswith(("examples/", "assets/", "docs/"))
        and p.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".mp4", ".webm", ".html")),
    )
    if visual:
        add("visible_proof", "Proof", "Product visual or live demo", "pass", 10, 10, readme or "", "")
    elif example_asset:
        add("visible_proof", "Proof", "Product visual or live demo", "warn", 5, 10, example_asset, "Embed a real screenshot or short demo in the README.")
    else:
        add("visible_proof", "Proof", "Product visual or live demo", "fail", 0, 10, "No non-badge visual or demo URL detected", "Show the real result with one honest screenshot, GIF, or working demo.")

    # 6. Verification path (10)
    test_file = first_match(files, lambda p: (p.startswith("tests/") or "/tests/" in p or lname(p).startswith("test_") or ".test." in p.lower()) and not p.endswith("/"))
    readme_tests = bool(TEST_COMMAND.search(readme_text))
    if test_file or readme_tests:
        evidence = test_file or f"{readme}: documented test command"
        add("verification", "Proof", "Verification path", "pass", 10, 10, evidence, "")
    else:
        add(
            "verification",
            "Proof",
            "Verification path",
            "fail",
            0,
            10,
            "No tests or documented test command detected",
            "Add a small check that proves the main claim, or document how a visitor can verify it.",
        )

    # 7. CI automation (8)
    workflows = [p for p in files if p.startswith(".github/workflows/") and p.lower().endswith((".yml", ".yaml"))]
    workflow_text = "\n".join(read_text(root / p) for p in workflows)
    if workflows and re.search(r"(?m)^\s*(?:-\s*)?run:\s*\S+", workflow_text):
        add("ci", "Proof", "CI workflow", "pass", 8, 8, workflows[0], "")
    elif workflows:
        add("ci", "Proof", "CI workflow", "warn", 4, 8, workflows[0], "Add a meaningful test or build step to the workflow.")
    else:
        add("ci", "Proof", "CI workflow", "fail", 0, 8, "No GitHub Actions workflow found", "Run tests or a build on pull requests and pushes.")

    # 8. License (10)
    license_file = first_match(files, lambda p: lname(p).startswith(("license", "licence", "copying")))
    kind = license_kind(read_text(root / license_file)) if license_file else None
    if license_file and kind:
        add("license", "Trust", "Recognized license", "pass", 10, 10, f"{license_file} ({kind})", "")
    elif license_file:
        add("license", "Trust", "Recognized license", "warn", 5, 10, license_file, "Use a standard OSI-approved license text so users and companies know their rights.")
    else:
        add("license", "Trust", "Recognized license", "fail", 0, 10, "No license file found", "Add an OSI-approved license that matches your intent.")

    # 9. Project metadata (8)
    manifest_exists, manifest_complete, manifest_path = read_manifest(root, files)
    if manifest_exists and manifest_complete:
        add("metadata", "Clarity", "Project metadata", "pass", 8, 8, manifest_path, "")
    elif manifest_exists:
        add("metadata", "Clarity", "Project metadata", "warn", 4, 8, manifest_path, "Give the project a clear package/skill name and one-sentence description.")
    else:
        add("metadata", "Clarity", "Project metadata", "fail", 0, 8, "No supported manifest or SKILL.md frontmatter found", "Add standard metadata that a catalog or package manager can read.")

    # 10. Contribution path (6)
    contrib_file = first_match(files, lambda p: lname(p).startswith("contributing"))
    contrib_section = any(re.search(r"(?i)contribut", h) for h in headings)
    if contrib_file or contrib_section:
        add("contribution", "Trust", "Contribution path", "pass", 6, 6, contrib_file or f"{readme}: Contributing section", "")
    else:
        add("contribution", "Trust", "Contribution path", "fail", 0, 6, "No CONTRIBUTING file or README section found", "Explain how to report bugs, propose changes, and run checks.")

    # 11. Support and security (6)
    support_file = first_match(files, lambda p: lname(p).startswith(("security", "support")))
    issue_template = first_match(files, lambda p: p.lower().startswith(".github/issue_template/"))
    support_section = any(re.search(r"(?i)security|support|help|faq|getting help", h) for h in headings)
    support_evidence = support_file or issue_template or (f"{readme}: support/security section" if support_section else "")
    if support_evidence:
        add("support", "Trust", "Support and security route", "pass", 6, 6, support_evidence, "")
    else:
        add("support", "Trust", "Support and security route", "fail", 0, 6, "No support, security, FAQ, or issue-template route found", "Tell users where to ask for help and how to report security issues privately.")

    # 12. Release evidence (5)
    changelog = first_match(files, lambda p: lname(p).startswith("changelog") or lname(p).startswith("releases"))
    tags = git_tags(root)
    if changelog or tags:
        evidence = changelog or f"git tags: {', '.join(tags[:3])}"
        add("release", "Trust", "Release evidence", "pass", 5, 5, evidence, "")
    else:
        add("release", "Trust", "Release evidence", "fail", 0, 5, "No changelog or git tags detected", "Tag the first usable release and record what changed.")

    # 13. Repository hygiene (5)
    has_gitignore = ".gitignore" in files
    has_editorconfig = ".editorconfig" in files
    if has_gitignore and has_editorconfig:
        add("hygiene", "Trust", "Repository hygiene", "pass", 5, 5, ".gitignore, .editorconfig", "")
    elif has_gitignore or has_editorconfig:
        found = ".gitignore" if has_gitignore else ".editorconfig"
        add("hygiene", "Trust", "Repository hygiene", "warn", 2, 5, found, "Add both .gitignore and .editorconfig for predictable contributions.")
    else:
        add("hygiene", "Trust", "Repository hygiene", "fail", 0, 5, "No .gitignore or .editorconfig found", "Add .gitignore and .editorconfig to prevent accidental artifacts and style drift.")

    score = sum(signal.points for signal in signals)
    if score >= 90:
        verdict = "Launch-ready surface"
    elif score >= 75:
        verdict = "Close; proof gaps remain visible"
    elif score >= 55:
        verdict = "Useful project, weak launch surface"
    else:
        verdict = "Not ready for a cold visitor"
    return {
        "tool": "shipskeptic-preflight",
        "version": VERSION,
        "target": str(root),
        "score": score,
        "max_score": 100,
        "verdict": verdict,
        "counts": {
            "pass": sum(s.status == "pass" for s in signals),
            "warn": sum(s.status == "warn" for s in signals),
            "fail": sum(s.status == "fail" for s in signals),
        },
        "signals": [asdict(signal) for signal in signals],
        "caveat": "Mechanical signals only. A reviewer must verify claims, usability, safety, and honesty.",
    }


def to_markdown(report: dict) -> str:
    lines = [
        "# ShipSkeptic Preflight",
        "",
        f"**Target:** `{report['target']}`  ",
        f"**Mechanical score:** **{report['score']}/{report['max_score']}** - {report['verdict']}  ",
        f"**Signals:** {report['counts']['pass']} pass, {report['counts']['warn']} warn, {report['counts']['fail']} fail",
        "",
        "> This is a read-only surface scan, not a product-quality verdict. A reviewer must verify the claims and the first-run experience.",
        "",
        "| Area | Signal | Result | Points | Evidence |",
        "| --- | --- | --- | --- | --- |",
    ]
    for signal in report["signals"]:
        evidence = str(signal["evidence"]).replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {signal['category']} | {signal['label']} | {signal['status'].upper()} | "
            f"{signal['points']}/{signal['max_points']} | {evidence} |"
        )
    fixes = [s for s in report["signals"] if s["status"] != "pass"]
    fixes.sort(key=lambda s: (s["points"] - s["max_points"], s["id"]))
    if fixes:
        lines.extend(["", "## Highest-leverage edits", ""])
        for index, signal in enumerate(fixes, start=1):
            lost = signal["max_points"] - signal["points"]
            lines.append(f"{index}. **{signal['label']}** (-{lost} pts): {signal['fix']}")
    return "\n".join(lines) + "\n"


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read-only launch-surface preflight for a local repository."
    )
    parser.add_argument("path", nargs="?", default=".", help="repository root (default: current directory)")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument("--min-score", type=int, default=0, metavar="N", help="exit 1 when the score is below N")
    parser.add_argument(
        "--github-summary",
        action="store_true",
        help="append the Markdown report to the path in GITHUB_STEP_SUMMARY",
    )
    parser.add_argument(
        "--github-output",
        action="store_true",
        help="write score and verdict outputs to the path in GITHUB_OUTPUT",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    return parser.parse_args(argv)


def write_github_metadata(report: dict, summary: bool, output: bool) -> Optional[str]:
    if summary:
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if not summary_path:
            return "--github-summary requires GITHUB_STEP_SUMMARY"
        try:
            with open(summary_path, "a", encoding="utf-8") as handle:
                handle.write(to_markdown({**report, "target": "."}))
        except OSError as error:
            return f"cannot write GitHub step summary: {error}"
    if output:
        output_path = os.environ.get("GITHUB_OUTPUT")
        if not output_path:
            return "--github-output requires GITHUB_OUTPUT"
        try:
            with open(output_path, "a", encoding="utf-8") as handle:
                handle.write(f"score={report['score']}\nverdict={report['verdict']}\n")
        except OSError as error:
            return f"cannot write GitHub output: {error}"
    return None


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    if args.min_score < 0 or args.min_score > 100:
        print("error: --min-score must be between 0 and 100", file=sys.stderr)
        return 2
    root = Path(args.path).expanduser().resolve()
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 2
    report = scan(root)
    integration_error = write_github_metadata(report, args.github_summary, args.github_output)
    if integration_error:
        print(f"error: {integration_error}", file=sys.stderr)
        return 2
    visible_report = {**report, "target": "."} if args.github_summary else report
    if args.json:
        print(json.dumps(visible_report, indent=2, ensure_ascii=True))
    else:
        print(to_markdown(visible_report), end="")
    if args.min_score and report["score"] < args.min_score:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
