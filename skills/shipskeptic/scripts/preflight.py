#!/usr/bin/env python3
"""Read-only launch-surface checks for a local repository.

ShipSkeptic's agent workflow interprets these mechanical signals. This script
does not judge product quality, truthfulness, or product-market fit, and it
never edits the target repository.
"""

from __future__ import annotations

import argparse
import ast
import html
import json
import os
import posixpath
import re
import stat
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Optional, Union
from urllib.parse import urlsplit


VERSION = "0.4.9"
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
    r"(?m)^[^\S\r\n]*(?:\$[^\S\r\n]*)?(?:python3?|pipx?|uv|npm|npx|pnpm|yarn|bun|cargo|go|"
    r"make|docker|git|curl|brew|apt|winget|deno|just)\b"
)
WORKFLOW_RUN_KEY = re.compile(
    r"^(?P<indent>[^\S\r\n]*)(?:-[^\S\r\n]+)?(?P<key>run):(?P<value>.*)$"
)
WORKFLOW_KEY = re.compile(
    r"^(?P<indent>[^\S\r\n]*)(?:-[^\S\r\n]+)?"
    r"(?P<key>[A-Za-z0-9_.-]+):(?P<value>.*)$"
)
BLOCK_SCALAR = re.compile(
    r"^[|>](?:[+-]?[1-9]?|[1-9]?[+-]?)[^\S\r\n]*(?:#.*)?$"
)
TEST_COMMAND = re.compile(
    r"(?im)\b(?:pytest|python3?\s+-m\s+unittest|npm\s+test|pnpm\s+test|"
    r"yarn\s+test|cargo\s+test|go\s+test|dotnet\s+test|mvn\s+test|"
    r"gradle\s+test|make\s+test|just\s+test)\b"
)
SECRET_NAMES = (
    r"""(?:[A-Za-z0-9]+[_-])*(?:authorization|auth|token|secret|password|"""
    r"""passwd|api[_-]?key|access[_-]?key|private[_-]?key|oauth2[-_]?bearer)"""
)
SECRET_VALUE = (
    r"""(?:(?:"(?:\\[^\r\n]|[^"\\\r\n])*"|'[^'\r\n]*'|\\[^\r\n]|"""
    r"""[^\s"'\\;&|<>()])+)"""
)
SECRET_PATTERNS = (
    (
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{20,})\b"
        ),
        "[REDACTED]",
    ),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (
        re.compile(
            r"""(?i)(?<![\w-])([\"']?(?:(?:proxy-)?authorization|(?:set-)?cookie|"""
            r"""x-api-key|x-auth-token)[\"']?[^\S\r\n]*:).*"""
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            rf"""(?i)(?<![\w-])([\"']?(?:--?)?{SECRET_NAMES}[\"']?"""
            rf"""[^\S\r\n]*[:=][^\S\r\n]*)"""
            rf"""{SECRET_VALUE}"""
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            rf"""(?i)(?<![\w-])(--?{SECRET_NAMES}[^\S\r\n]+){SECRET_VALUE}"""
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            r"""(?i)([?&](?:access_token|token|key|secret|password)=)"""
            r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|[^&\s"']+)"""
        ),
        r"\1[REDACTED]",
    ),
)
URI_USERINFO = re.compile(
    r"""(?i)((?:^|[^a-z0-9+.-])[a-z][a-z0-9+.-]*://)[^/?#\s]*@"""
)
CONTROL_CHARACTERS = re.compile(
    "[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]"
)
SECRET_ARGUMENT_PREFIX = re.compile(
    rf"""(?ix)
    (?P<prefix>
        (?<![\w-])[\"']?--?{SECRET_NAMES}[\"']?(?:\s*[:=]\s*)
        |
        (?<![\w-])--?{SECRET_NAMES}\s+
        |
        (?<![\w-])[\"']?{SECRET_NAMES}[\"']?(?:\s*[:=]\s*)
        |
        [?&](?:access_token|token|key|secret|password|auth)=
    )
    """
)
CURL_CREDENTIAL_OPTION = re.compile(
    r"""(?ix)(?<![\w-])(?:
        -u(?=[\s=]|[^\s-])
        |
        --(?:proxy-)?user(?![A-Za-z0-9_-])
        |
        --http-password(?![A-Za-z0-9_-])
    )"""
)
DOCKER_PASSWORD_OPTION = re.compile(
    r"""(?ix)(?<![\w-])(?:
        -p(?=[\s=]|[^\s-])
        |
        --password(?![A-Za-z0-9_-])
    )"""
)
COMMAND_PREFIX = re.compile(
    r"""(?ix)
    ^[\s$>]*
    (?:
        sudo\s+(?:-\S+\s+)*
    )?
    (?:
        env\s+
    )?
    (?:
        [A-Za-z_][A-Za-z0-9_]*=\S+\s+
    )*
    (?P<command>[^\s]+)
    """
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


def _shell_continuation_lines(body: str) -> list[str]:
    normalized = body.replace("\r\n", "\n").replace("\r", "\n")
    logical: list[str] = []
    buffer = ""
    for line in normalized.split("\n"):
        buffer += line
        trailing = len(buffer) - len(buffer.rstrip("\\"))
        if trailing % 2:
            buffer = buffer[:-1]
            continue
        logical.append(buffer)
        buffer = ""
    if buffer:
        logical.append(buffer)
    return logical


def _consume_quoted_shell(
    text: str, start: int, quote: str, ansi_c: bool = False
) -> tuple[int, bool]:
    index = start + 1
    length = len(text)
    if quote == "'" and not ansi_c:
        closing = text.find("'", index)
        if closing < 0:
            return length, False
        return closing + 1, True
    while index < length:
        character = text[index]
        if character == "\\":
            if index + 1 >= length:
                return length, False
            index += 2
            continue
        if character == quote:
            return index + 1, True
        if quote == '"' and character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(text, index)
            if not complete:
                return length, False
            continue
        if quote == '"' and character == "`":
            # Backticks mean a command substitution in POSIX shells and an
            # escape character in PowerShell. If the dialect is ambiguous,
            # treat the remainder as part of the quoted value.
            return length, False
        index += 1
    return length, False


def _consume_backtick(text: str, start: int) -> tuple[int, bool]:
    index = start + 1
    length = len(text)
    while index < length:
        character = text[index]
        if character == "\\":
            if index + 1 >= length:
                return length, False
            index += 2
            continue
        if character == "`":
            return index + 1, True
        if character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(text, index)
            if not complete:
                return length, False
            continue
        index += 1
    return length, False


def _consume_command_substitution(text: str, start: int) -> tuple[int, bool]:
    index = start + 2
    length = len(text)
    depth = 1
    while index < length:
        character = text[index]
        if character == "\\":
            if index + 1 >= length:
                return length, False
            index += 2
            continue
        if character == "$" and text.startswith("$'", index):
            index, complete = _consume_quoted_shell(
                text, index + 1, "'", ansi_c=True
            )
            if not complete:
                return length, False
            continue
        if character in {"'", '"'}:
            index, complete = _consume_quoted_shell(text, index, character)
            if not complete:
                return length, False
            continue
        if character == "`":
            index, complete = _consume_backtick(text, index)
            if not complete:
                return length, False
            continue
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return index + 1, True
        index += 1
    return length, False


def _consume_shell_argument(text: str, start: int) -> int:
    index = start
    length = len(text)
    while index < length:
        character = text[index]
        if text.startswith("<(", index) or text.startswith(">(", index):
            index, complete = _consume_command_substitution(text, index)
            if not complete:
                return length
            continue
        if character in " \t\r\n;&|<>()":
            break
        if character == "\\":
            if index + 1 >= length:
                return length
            index += 2
            continue
        if character == "$" and text.startswith("$'", index):
            index, complete = _consume_quoted_shell(
                text, index + 1, "'", ansi_c=True
            )
            if not complete:
                return length
            continue
        if character in {"'", '"'}:
            index, complete = _consume_quoted_shell(text, index, character)
            if not complete:
                return length
            continue
        if character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(text, index)
            if not complete:
                return length
            continue
        if character == "`":
            return length
        index += 1
    return index


def _redact_secret_arguments_impl(text: str) -> str:
    pieces: list[str] = []
    cursor = 0
    search_cursor = 0
    while search_cursor < len(text):
        match = SECRET_ARGUMENT_PREFIX.search(text, search_cursor)
        if not match:
            break
        prefix = match.group(0)
        quote = prefix[:1] if prefix[:1] in {'"', "'"} else ""
        if quote and text.startswith(quote, match.start()):
            end, complete = _consume_quoted_shell(text, match.start(), quote)
            redact_end = end - 1 if complete and end > match.start() else end
            if redact_end > match.end():
                pieces.append(text[cursor : match.end()])
                pieces.append("[REDACTED]")
                cursor = redact_end
                search_cursor = end
                continue
        value_start = match.end()
        value_end = _consume_shell_argument(text, value_start)
        if value_end == value_start:
            search_cursor = value_start
            continue
        pieces.append(text[cursor : value_start])
        pieces.append("[REDACTED]")
        cursor = value_end
        search_cursor = value_end
    if not pieces:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _redact_secret_arguments(text: str) -> str:
    try:
        return _redact_secret_arguments_impl(text)
    except RecursionError:
        return "[REDACTED]"


def _redact_option_values(segment: str, pattern: re.Pattern[str]) -> str:
    pieces: list[str] = []
    cursor = 0
    search_cursor = 0
    changed = False
    while search_cursor < len(segment):
        match = pattern.search(segment, search_cursor)
        if not match:
            break
        value_start = match.end()
        while value_start < len(segment) and segment[value_start] in " \t":
            value_start += 1
        if value_start < len(segment) and segment[value_start] == "=":
            value_start += 1
            while value_start < len(segment) and segment[value_start] in " \t":
                value_start += 1
        value_end = _consume_shell_argument(segment, value_start)
        if value_end <= value_start:
            search_cursor = match.end()
            continue
        pieces.append(segment[cursor:value_start])
        pieces.append("[REDACTED]")
        cursor = value_end
        search_cursor = value_end
        changed = True
    if not changed:
        return segment
    pieces.append(segment[cursor:])
    return "".join(pieces)


def _command_name(segment: str) -> str:
    match = COMMAND_PREFIX.match(segment)
    if not match:
        return ""
    raw = match.group("command").strip("\"'")
    if raw.endswith("\\"):
        raw = raw.rstrip("\\")
    raw = raw.rsplit("/", 1)[-1].lower()
    if raw.endswith(".exe"):
        raw = raw[:-4]
    return raw


def _redact_command_segment(segment: str) -> str:
    command = _command_name(segment)
    if command in {"curl", "wget"}:
        return _redact_option_values(segment, CURL_CREDENTIAL_OPTION)
    if command in {"docker", "podman"}:
        if re.search(r"(?i)(?<![\w-])login(?![\w-])", segment):
            return _redact_option_values(segment, DOCKER_PASSWORD_OPTION)
        return segment
    if command.startswith(("mysql", "mariadb")):
        mysql_password = re.compile(r"(?<![\w-])-p(?=[^\s])")
        return _redact_option_values(segment, mysql_password)
    return segment


def _uses_password_stdin(segment: str) -> bool:
    command = _command_name(segment)
    return (
        command in {"docker", "podman"}
        and bool(re.search(r"(?i)(?<![\w-])login(?![\w-])", segment))
        and bool(
            re.search(r"(?i)(?<![\w-])--password-stdin(?![\w-])", segment)
        )
    )


def _command_segments(text: str) -> list[tuple[int, int]]:
    segments: list[tuple[int, int]] = []
    start = 0
    index = 0
    length = len(text)
    separators = ";&|\r\n"
    while index < length:
        character = text[index]
        if character == "\\":
            if index + 1 >= length:
                break
            index += 2
            continue
        if character == "$" and text.startswith("$'", index):
            index, complete = _consume_quoted_shell(
                text, index + 1, "'", ansi_c=True
            )
            if not complete:
                break
            continue
        if character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(text, index)
            if not complete:
                break
            continue
        if character in {"'", '"'}:
            index, complete = _consume_quoted_shell(text, index, character)
            if not complete:
                break
            continue
        if character == "`":
            # Shell dialects disagree on whether a backtick opens a
            # substitution or escapes the next character. Keep the remainder
            # in one segment rather than risking a split inside a credential.
            break
        if text.startswith("<(", index) or text.startswith(">(", index):
            index, complete = _consume_command_substitution(text, index)
            if not complete:
                break
            continue
        if character in separators:
            if index > start:
                segments.append((start, index))
            index += 1
            while index < length and text[index] in separators:
                index += 1
            start = index
            continue
        index += 1
    if start < length:
        segments.append((start, length))
    return segments


def _is_pipeline_separator(gap: str) -> bool:
    compact = gap.replace("\r", "").replace("\n", "")
    return compact in {"|", "|&"}


def _redact_command_credentials(text: str) -> str:
    segments = _command_segments(text)
    whole_redactions: set[int] = set()
    for index, (start, end) in enumerate(segments):
        if not _uses_password_stdin(text[start:end]):
            continue
        whole_redactions.add(index)
        previous = index - 1
        while previous >= 0 and _is_pipeline_separator(
            text[segments[previous][1] : segments[previous + 1][0]]
        ):
            whole_redactions.add(previous)
            previous -= 1

    pieces: list[str] = []
    cursor = 0
    changed = False
    for index, (start, end) in enumerate(segments):
        segment = text[start:end]
        if index in whole_redactions:
            leading = len(segment) - len(segment.lstrip(" \t"))
            trailing = len(segment) - len(segment.rstrip(" \t"))
            tail = segment[len(segment) - trailing :] if trailing else ""
            redacted = (
                segment[:leading] + "[REDACTED]" + tail
            )
        else:
            redacted = _redact_command_segment(segment)
        if redacted == segment:
            continue
        pieces.append(text[cursor:start])
        pieces.append(redacted)
        cursor = end
        changed = True
    if not changed:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _relative_parts(relative: Union[str, Path]) -> Optional[tuple[str, ...]]:
    raw = os.fspath(relative).replace("\\", "/")
    if not raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return None
    parts = tuple(raw.split("/"))
    if any(part in {"", ".", ".."} for part in parts):
        return None
    return parts


def _supports_anchored_reads() -> bool:
    return bool(
        hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
        and os.open in os.supports_dir_fd
        and os.stat in os.supports_dir_fd
    )


def _open_anchored_directory(root: Path, parts: tuple[str, ...]) -> int:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = -1
    try:
        descriptor = os.open(root, flags)
        opened = os.fstat(descriptor)
        if not stat.S_ISDIR(opened.st_mode):
            os.close(descriptor)
            return -1
        for part in parts:
            next_descriptor = os.open(part, flags, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = next_descriptor
            opened = os.fstat(descriptor)
            if not stat.S_ISDIR(opened.st_mode):
                os.close(descriptor)
                return -1
        return descriptor
    except OSError:
        if descriptor >= 0:
            os.close(descriptor)
        return -1


def _walk_regular_files(root: Path, relative: Union[str, Path]) -> list[str]:
    parts = _relative_parts(relative)
    if parts is None:
        return []
    if not _supports_anchored_reads():
        return []
    descriptor = _open_anchored_directory(root, parts)
    if descriptor < 0:
        return []
    found = _walk_regular_files_fd(descriptor, parts)
    os.close(descriptor)
    return found


def _walk_regular_files_fd(descriptor: int, prefix: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for name in sorted(os.listdir(descriptor)):
        try:
            info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        except OSError:
            continue
        child = prefix + (name,)
        if stat.S_ISDIR(info.st_mode):
            flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
            child_descriptor = -1
            try:
                child_descriptor = os.open(name, flags, dir_fd=descriptor)
                opened = os.fstat(child_descriptor)
                if stat.S_ISDIR(opened.st_mode):
                    found.extend(_walk_regular_files_fd(child_descriptor, child))
            except OSError:
                pass
            finally:
                if child_descriptor >= 0:
                    os.close(child_descriptor)
        elif stat.S_ISREG(info.st_mode):
            found.append("/".join(child))
    return found


def read_text(
    root: Path, relative: Union[str, Path], limit: int = MAX_TEXT_BYTES
) -> str:
    parts = _relative_parts(relative)
    if parts is None:
        return ""
    if not _supports_anchored_reads():
        return ""

    parent_descriptor = _open_anchored_directory(root, parts[:-1])
    if parent_descriptor < 0:
        return ""
    descriptor = -1
    chunks: list[bytes] = []
    try:
        before = os.stat(parts[-1], dir_fd=parent_descriptor, follow_symlinks=False)
        if not stat.S_ISREG(before.st_mode):
            return ""
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NONBLOCK", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        flags |= getattr(os, "O_CLOEXEC", 0)
        descriptor = os.open(parts[-1], flags, dir_fd=parent_descriptor)
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode):
            return ""
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            return ""
        remaining = max(0, limit)
        while remaining:
            chunk = os.read(descriptor, min(65_536, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
    except OSError:
        return ""
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        os.close(parent_descriptor)
    data = b"".join(chunks)
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def strip_control_characters(value: object) -> str:
    return CONTROL_CHARACTERS.sub(" ", str(value))


def sanitize_evidence(text: object, limit: int = 140) -> str:
    value = _shell_continuation_lines(str(text))
    value = " ".join(value)
    value = strip_control_characters(value)
    try:
        value = URI_USERINFO.sub(r"\1[REDACTED]@", value)
        value = _redact_command_credentials(value)
        value = _redact_secret_arguments(value)
        for pattern, replacement in SECRET_PATTERNS:
            value = pattern.sub(replacement, value)
    except RecursionError:
        value = "[REDACTED]"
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
            try:
                mode = path.lstat().st_mode
            except OSError:
                continue
            if not stat.S_ISREG(mode):
                continue
            try:
                relative = path.relative_to(root).as_posix()
            except ValueError:
                continue
            files.append(relative)
    return files


def lname(path: str) -> str:
    return path.rsplit("/", 1)[-1].lower()


def is_project_license_file(path: str) -> bool:
    if "/" in path:
        return False
    name = lname(path)
    if not name.startswith(("license", "licence", "copying")):
        return False
    return not re.search(r"(?:^|[._-])third[._-]?party(?:[._-]|$)", name)


def is_support_policy_path(path: str) -> bool:
    parts = [part.lower() for part in path.split("/")]
    name = parts[-1]
    if not name.startswith(("security", "support")):
        return False
    if name.endswith(
        (
            ".c",
            ".cc",
            ".cpp",
            ".cs",
            ".go",
            ".java",
            ".js",
            ".jsx",
            ".kt",
            ".kts",
            ".php",
            ".py",
            ".rb",
            ".rs",
            ".swift",
            ".ts",
            ".tsx",
        )
    ):
        return False
    if len(parts) == 1:
        return True
    return parts[0] in {
        ".github",
        ".well-known",
        "doc",
        "docs",
        "policies",
        "policy",
    }


def is_test_file(path: str) -> bool:
    parts = [part.lower() for part in path.split("/")]
    if not parts or any(
        part in {"fixture", "fixtures", "__fixtures__", "testdata", "__snapshots__"}
        for part in parts[:-1]
    ):
        return False
    name = parts[-1]
    code_extensions = (
        ".bats",
        ".c",
        ".cc",
        ".cpp",
        ".cs",
        ".go",
        ".java",
        ".js",
        ".jsx",
        ".kt",
        ".kts",
        ".mjs",
        ".php",
        ".ps1",
        ".py",
        ".rb",
        ".rs",
        ".sh",
        ".swift",
        ".ts",
        ".tsx",
    )
    if not name.endswith(code_extensions):
        return False
    test_directories = {"test", "tests", "__tests__", "spec", "specs"}
    if len(parts) > 1 and parts[-2] in test_directories:
        return True
    return bool(
        name.startswith("test_")
        or re.search(r"_test\.(?:go|py|rb|rs|swift)$", name)
        or re.search(r"\.(?:test|spec)\.[^.]+$", name)
    )


def first_match(files: Iterable[str], predicate) -> Optional[str]:
    return next((name for name in files if predicate(name)), None)


def _plain_yaml_value(raw: str) -> str:
    value = raw.lstrip(" \t").rstrip()
    if not value or value.startswith("#"):
        return ""
    if value[0] in "[{":
        return ""
    for index, character in enumerate(value):
        if character == "#" and (index == 0 or value[index - 1].isspace()):
            value = value[:index].rstrip()
            break
    lowered = value.lower()
    if lowered in {
        "null",
        "~",
        "true",
        "false",
        ".nan",
        ".inf",
        "-.inf",
        "+.inf",
    }:
        return ""
    if re.fullmatch(
        r"[-+]?(?:0|[1-9][0-9_]*)(?:\.[0-9_]+)?(?:[eE][-+]?[0-9_]+)?",
        value,
    ):
        return ""
    return value


def _yaml_scalar_value(raw: str) -> str:
    raw = raw.lstrip(" \t")
    if not raw or raw.startswith("#"):
        return ""
    if raw.startswith('"'):
        escaped = False
        for index in range(1, len(raw)):
            character = raw[index]
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                fragment = raw[: index + 1]
                try:
                    decoded = json.loads(fragment)
                except (ValueError, RecursionError):
                    decoded = fragment[1:-1]
                return decoded if isinstance(decoded, str) and decoded.strip() else ""
        return ""
    if raw.startswith("'"):
        index = 1
        while index < len(raw):
            if raw[index] == "'":
                if index + 1 < len(raw) and raw[index + 1] == "'":
                    index += 2
                    continue
                value = raw[1:index].replace("''", "'")
                return value if value.strip() else ""
            index += 1
        return ""
    return _plain_yaml_value(raw)


def frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or not re.fullmatch(r"---[ \t]*", lines[0]):
        return {}
    end = next(
        (
            index
            for index in range(1, len(lines))
            if re.fullmatch(r"---[ \t]*", lines[index])
        ),
        None,
    )
    if end is None:
        return {}
    meta: dict[str, str] = {}
    index = 1
    while index < end:
        line = lines[index]
        if ":" not in line or line.startswith((" ", "\t")):
            index += 1
            continue
        key, value = line.split(":", 1)
        raw_value = value.strip()
        if BLOCK_SCALAR.fullmatch(raw_value):
            block: list[str] = []
            index += 1
            while index < end:
                candidate = lines[index]
                if candidate.strip() and not candidate.startswith((" ", "\t")):
                    break
                block.append(candidate)
                index += 1
            nonempty = [item for item in block if item.strip()]
            if nonempty:
                indent = min(len(item) - len(item.lstrip(" \t")) for item in nonempty)
                parsed = "\n".join(item[indent:] for item in block).strip()
            else:
                parsed = ""
            meta[key.strip().lower()] = parsed
            continue
        meta[key.strip().lower()] = _yaml_scalar_value(raw_value)
        index += 1
    return meta


def _atx_heading(line: str) -> Optional[tuple[int, str]]:
    index = 0
    length = len(line)
    while index < length and index < 3 and line[index] in " \t":
        index += 1
    if index >= length or line[index] != "#":
        return None
    marker_start = index
    while index < length and line[index] == "#":
        index += 1
    level = index - marker_start
    if level > 6 or index >= length or line[index] not in " \t":
        return None
    while index < length and line[index] in " \t":
        index += 1
    title = line[index:].rstrip(" \t").rstrip("#").rstrip(" \t")
    if not title:
        return None
    return level, title


def markdown_headings(text: str) -> list[str]:
    headings: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        parsed = _atx_heading(line)
        if parsed:
            headings.append(parsed[1])
    return headings


def fenced_blocks(text: str) -> list[tuple[str, str]]:
    pattern = re.compile(r"```([^\n`]*)\n(.*?)```", re.DOTALL)
    return [(m.group(1).strip().lower().split()[0] if m.group(1).strip() else "", m.group(2)) for m in pattern.finditer(text)]


def quickstart_sections(text: str) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    active: Optional[tuple[int, str, list[str]]] = None
    fence_open = re.compile(r"^[ \t]{0,3}```([^\n`]*)$")
    fence_close = re.compile(r"^[ \t]{0,3}```[ \t]*$")
    in_fence = False
    fence_language = ""
    fence_lines: list[str] = []

    def close_active() -> None:
        nonlocal active
        if active is not None:
            sections.append((active[1], active[2]))
            active = None

    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if in_fence:
            if fence_close.fullmatch(line):
                if active is not None and fence_language in SHELL_LANGS:
                    active[2].append("\n".join(fence_lines))
                in_fence = False
                fence_language = ""
                fence_lines = []
            else:
                fence_lines.append(line)
            continue

        heading = _atx_heading(line)
        if heading:
            level, title = heading
            if active is not None and level <= active[0]:
                close_active()
            if active is None and re.search(
                r"(?i)quick\s*start|getting started|install|setup|first run",
                title,
            ):
                active = (level, title, [])
            continue

        opening = fence_open.match(line)
        if opening:
            info = opening.group(1).strip().lower()
            language = info.split()[0] if info else ""
            in_fence = True
            fence_language = language
            fence_lines = []

    close_active()
    return sections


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
    media_hosts = (
        "youtube.com",
        "youtu.be",
        "vimeo.com",
        "loom.com",
        "asciinema.org",
    )
    hosting_hosts = ("pages.dev", "vercel.app", "streamlit.app")
    badge_hosts = (
        "shields.io",
        "badgen.net",
        "codecov.io",
        "coveralls.io",
        "travis-ci.org",
        "travis-ci.com",
        "circleci.com",
    )
    token_separator = re.compile(r"[-_.]")

    def host_matches(host: str, suffix: str) -> bool:
        return host == suffix or host.endswith("." + suffix)

    for match in re.finditer(r"""(?i)https?://[^\s<>"'`)\]]+""", text):
        raw = match.group(0).rstrip(".,;:!?")
        try:
            parsed = urlsplit(raw)
            host = (parsed.hostname or "").rstrip(".").lower()
        except ValueError:
            continue
        if not host:
            continue
        if any(host_matches(host, suffix) for suffix in badge_hosts):
            continue
        if host.startswith("img.") and host_matches(host, "shields.io"):
            continue
        path_segments = [
            segment.lower()
            for segment in parsed.path.split("/")
            if segment
        ]
        is_badge_asset = any(
            segment in {"badge", "badges", "badge.svg", "build-status", "coverage"}
            or (
                segment.endswith(".svg")
                and any(
                    token in {"badge", "badges", "coverage"}
                    for token in token_separator.split(segment)
                )
            )
            for segment in path_segments
        )
        if is_badge_asset:
            continue
        if any(host_matches(host, suffix) for suffix in media_hosts):
            return True
        if any(host_matches(host, suffix) for suffix in hosting_hosts):
            return True
        if any(
            token_separator.split(label).count("demo")
            or token_separator.split(label).count("playground")
            for label in host.split(".")
        ):
            return True
        tokens = [
            token
            for part in path_segments
            for token in token_separator.split(part.lower())
            if token
        ]
        if "demo" in tokens or "playground" in tokens:
            return True
    return False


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

    markdown_images = re.findall(
        r"""!\[([^\[\]]*)\]\([ \t]*
        (?:
            <([^<>\r\n]+)>
            |
            ([^()\s]+)
        )
        (?:[ \t]+(?:"[^"\r\n]*"|'[^'\r\n]*'))?
        [ \t]*\)""",
        text,
        flags=re.VERBOSE,
    )
    for alt, angle_url, plain_url in markdown_images:
        url = angle_url or plain_url
        marker = (alt + " " + url).lower()
        is_badge = any(
            word in marker for word in ("badge", "shield", "build-status", "coverage")
        )
        if not is_badge and usable(url):
            return True
    for tag in re.findall(r"<img\b[^<>]*>", text, flags=re.IGNORECASE):
        source = re.search(
            r"""\bsrc[ \t]*=[ \t]*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""",
            tag,
            flags=re.IGNORECASE,
        )
        if not source:
            continue
        url = next(group for group in source.groups() if group is not None)
        if not any(
            word in url.lower() for word in ("badge", "shield", "build-status", "coverage")
        ) and usable(url):
            return True
    return False


def nonempty_json_fields(data: object, fields: tuple[str, ...]) -> bool:
    if not isinstance(data, dict):
        return False
    for field in fields:
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            return False
    return True


def toml_has_nonempty_field(
    text: str, field: str, sections: Optional[set[str]] = None
) -> bool:
    lines = text.splitlines()
    pattern = re.compile(rf"^[ \t]*{re.escape(field)}[ \t]*=[ \t]*(.*)$")
    section_pattern = re.compile(r"^[ \t]*\[([^\[\]]+)\][ \t]*(?:#.*)?$")
    current_section = ""
    index = 0
    while index < len(lines):
        line = lines[index]
        section = section_pattern.match(line)
        if section:
            current_section = section.group(1).strip().lower()
            index += 1
            continue
        match = pattern.match(line)
        if not match or (sections is not None and current_section not in sections):
            index += 1
            continue
        raw = match.group(1).lstrip()
        if raw.startswith(('"""', "'''")):
            delimiter = raw[:3]
            remainder = raw[3:]
            if delimiter in remainder:
                value = remainder.split(delimiter, 1)[0]
            else:
                parts = [remainder]
                cursor = index + 1
                found = False
                while cursor < len(lines):
                    closing = lines[cursor].find(delimiter)
                    if closing >= 0:
                        parts.append(lines[cursor][:closing])
                        index = cursor
                        found = True
                        break
                    parts.append(lines[cursor])
                    cursor += 1
                if not found:
                    index += 1
                    continue
                value = "\n".join(parts)
            if value.strip():
                return True
        elif raw.startswith('"'):
            escaped = False
            closing = None
            for character_index in range(1, len(raw)):
                if escaped:
                    escaped = False
                elif raw[character_index] == "\\":
                    escaped = True
                elif raw[character_index] == '"':
                    closing = character_index
                    break
            if closing is not None:
                fragment = raw[: closing + 1]
                try:
                    value = json.loads(fragment)
                except (ValueError, RecursionError):
                    value = fragment[1:-1]
                if isinstance(value, str) and value.strip():
                    return True
        elif raw.startswith("'"):
            closing = raw.find("'", 1)
            if closing >= 0 and raw[1:closing].strip():
                return True
        index += 1
    return False


def exact_file(files: Iterable[str], name: str) -> Optional[str]:
    target = name.lower()
    return first_match(files, lambda path: path.lower() == target)


def read_manifest(root: Path, files: list[str]) -> tuple[bool, bool, str]:
    """Return (manifest exists, name and description found, evidence)."""
    incomplete: Optional[str] = None

    skill = exact_file(files, "SKILL.md")
    if skill:
        meta = frontmatter(read_text(root, skill))
        if meta.get("name") and meta.get("description"):
            return True, True, skill
        incomplete = incomplete or skill

    package_json = exact_file(files, "package.json")
    if package_json:
        try:
            data = json.loads(read_text(root, package_json))
            if nonempty_json_fields(data, ("name", "description")):
                return True, True, package_json
        except (ValueError, TypeError, AttributeError, RecursionError):
            pass
        incomplete = incomplete or package_json

    for candidate, sections in (
        ("pyproject.toml", {"project", "tool.poetry"}),
        ("cargo.toml", {"package"}),
    ):
        found = exact_file(files, candidate)
        if found:
            text = read_text(root, found)
            if toml_has_nonempty_field(
                text, "name", sections
            ) and toml_has_nonempty_field(
                text, "description", sections
            ):
                return True, True, found
            incomplete = incomplete or found

    for candidate in ("plugin.json", ".codex-plugin/plugin.json"):
        found = exact_file(files, candidate)
        if found:
            try:
                data = json.loads(read_text(root, found))
                if nonempty_json_fields(data, ("name", "description")):
                    return True, True, found
            except (ValueError, TypeError, AttributeError, RecursionError):
                pass
            incomplete = incomplete or found

    setup_cfg = exact_file(files, "setup.cfg")
    if setup_cfg:
        meta: dict[str, str] = {}
        in_metadata = False
        for raw_line in read_text(root, setup_cfg).splitlines():
            line = raw_line.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if line.startswith("[") and line.endswith("]"):
                in_metadata = line[1:-1].strip().lower() == "metadata"
                continue
            if in_metadata and "=" in line:
                key, value = line.split("=", 1)
                normalized = key.strip().lower()
                if normalized in {"name", "description"}:
                    meta[normalized] = value.strip()
        if meta.get("name") and meta.get("description"):
            return True, True, setup_cfg
        incomplete = incomplete or setup_cfg

    setup_py = exact_file(files, "setup.py")
    if setup_py:
        meta = {}
        try:
            tree = ast.parse(read_text(root, setup_py))
        except (SyntaxError, ValueError):
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                function = node.func
                is_setup = (
                    isinstance(function, ast.Name) and function.id == "setup"
                ) or (
                    isinstance(function, ast.Attribute) and function.attr == "setup"
                )
                if not is_setup:
                    continue
                for keyword in node.keywords:
                    if (
                        keyword.arg in {"name", "description"}
                        and isinstance(keyword.value, ast.Constant)
                        and isinstance(keyword.value.value, str)
                    ):
                        meta[keyword.arg] = keyword.value.value.strip()
                if meta.get("name") and meta.get("description"):
                    break
        if meta.get("name") and meta.get("description"):
            return True, True, setup_py
        incomplete = incomplete or setup_py

    for candidate in ("go.mod", "gemfile", "composer.json"):
        found = exact_file(files, candidate)
        if found:
            incomplete = incomplete or found
    return bool(incomplete), False, incomplete or ""


def command_line(body: str, require_known_command: bool) -> Optional[str]:
    shell_keywords = {
        "case",
        "do",
        "done",
        "elif",
        "else",
        "esac",
        "fi",
        "for",
        "function",
        "if",
        "then",
        "while",
    }
    no_argument_commands = {
        "nox",
        "phpunit",
        "pytest",
        "rspec",
        "tox",
    }
    for raw_line in _shell_continuation_lines(body):
        line = raw_line.strip()
        if not line or line.startswith(("#", "//")):
            continue
        line = re.sub(r"^(?:\$\s+|>\s+)", "", line)
        if require_known_command:
            if COMMAND_HINT.match(line):
                return line
            continue
        match = re.match(
            r"^(?P<executable>[A-Za-z][A-Za-z0-9_.+-]*|(?:\.{1,2}/)[^\s]+)"
            r"(?:\s+(?P<arguments>.+))?$",
            line,
        )
        if not match:
            continue
        executable = match.group("executable")
        arguments = (match.group("arguments") or "").strip()
        executable_lower = executable.lower()
        if executable_lower in shell_keywords:
            continue
        if not arguments and not (
            executable.startswith(("./", "../"))
            or executable_lower in no_argument_commands
        ):
            continue
        return line
    return None


def first_runnable_command(blocks: Iterable[str]) -> Optional[str]:
    for body in blocks:
        found = command_line(body, require_known_command=True)
        if found:
            return found
    for body in blocks:
        found = command_line(body, require_known_command=False)
        if found:
            return found
    return None


def workflow_has_runnable_step(text: str) -> bool:
    lines = text.splitlines()
    stack: list[tuple[int, str]] = []
    block_scalar_column: Optional[int] = None
    for index, line in enumerate(lines):
        if block_scalar_column is not None:
            if not line.strip():
                continue
            indent = len(line) - len(line.lstrip(" \t"))
            if indent > block_scalar_column:
                continue
            block_scalar_column = None

        key_match = WORKFLOW_KEY.match(line)
        if not key_match:
            continue
        key_column = key_match.start("key")
        while stack and stack[-1][0] >= key_column:
            stack.pop()
        key = key_match.group("key")
        raw_value = key_match.group("value").lstrip(" \t")

        match = WORKFLOW_RUN_KEY.match(line)
        parents = [name for _, name in stack]
        if (
            match
            and key == "run"
            and parents
            and parents[-1] == "steps"
            and "jobs" in parents
        ):
            if BLOCK_SCALAR.fullmatch(raw_value):
                cursor = index + 1
                while cursor < len(lines):
                    candidate = lines[cursor]
                    if not candidate.strip():
                        cursor += 1
                        continue
                    indent = len(candidate) - len(candidate.lstrip(" \t"))
                    if indent <= key_column:
                        break
                    content = candidate.strip()
                    if content and not content.startswith("#"):
                        return True
                    cursor += 1
            else:
                scalar = _yaml_scalar_value(raw_value)
                if scalar and not scalar.lstrip().startswith("#"):
                    return True

        stack.append((key_column, key))
        if BLOCK_SCALAR.fullmatch(raw_value):
            block_scalar_column = key_column
    return False


def license_kind(text: str) -> Optional[str]:
    lowered = text.lower()
    compact = re.sub(r"\s+", " ", lowered)
    header_lines = [
        re.sub(r"\s+", " ", line.strip(" \t\r\n#*_`")).lower()
        for line in lowered[:2048].splitlines()
        if line.strip(" \t\r\n#*_`")
    ]
    header = " ".join(header_lines)
    title_suffix = re.compile(
        r"\s*(?:[-:,]\s*)?(?:(?:version|v)\.?\s*)?"
        r"\d+(?:\.\d+)?(?:\b.*)?$"
    )

    def has_title(marker: str) -> bool:
        for line in header_lines:
            candidate = line[4:] if line.startswith("the ") else line
            if not candidate.startswith(marker):
                continue
            remainder = candidate[len(marker) :]
            if not remainder or title_suffix.fullmatch(remainder):
                return True
        return False

    def versioned_family(marker: str, family: str) -> str:
        version = re.search(
            rf"{re.escape(marker)}(?:\s*[-:,]\s*|\s+)"
            r"(?:(?:version|v)\.?\s*)?([0-9]+(?:\.[0-9]+)?)",
            header,
        )
        return f"{family}-{version.group(1)}" if version else family

    for marker, family in (
        ("gnu affero general public license", "AGPL"),
        ("gnu lesser general public license", "LGPL"),
    ):
        if has_title(marker):
            return versioned_family(marker, family)
    for marker, family in (
        ("eclipse public license", "EPL"),
        ("apache license", "Apache"),
        ("mozilla public license", "MPL"),
    ):
        if has_title(marker):
            return versioned_family(marker, family)
    if has_title("gnu general public license"):
        return "GPL"

    if has_title("boost software license"):
        return versioned_family("boost software license", "BSL")
    if (
        "permission to use, copy, modify, and/or distribute this software" in compact
        and "provided that the above copyright notice and this permission notice"
        in compact
    ):
        return "ISC"
    if "permission is hereby granted, free of charge" in compact:
        return "MIT"
    if "redistribution and use in source and binary forms" in compact:
        return "BSD"
    if (
        "this is free and unencumbered software released into the public domain"
        in compact
    ):
        return "Unlicense"

    if has_title("artistic license"):
        return versioned_family("artistic license", "Artistic")
    if (
        re.search(
            r"this software is provided ['\"]?as[- ]is['\"]?,?"
            r" without any express or implied",
            header,
        )
        and "permission is granted to anyone to use this software for any purpose"
        in header
    ):
        return "Zlib"
    return None


def git_tag_metadata(root: Path) -> tuple[list[str], bool]:
    git_directory = root / ".git"
    try:
        git_info = git_directory.lstat()
    except OSError:
        return [], False
    if stat.S_ISREG(git_info.st_mode):
        return [], True
    if stat.S_ISLNK(git_info.st_mode) or not stat.S_ISDIR(git_info.st_mode):
        return [], True

    tags: set[str] = set()
    packed_refs = read_text(root, ".git/packed-refs")
    for raw_line in packed_refs.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", "^")):
            continue
        fields = line.split(" ", 1)
        if len(fields) != 2:
            continue
        reference = fields[1]
        if reference.startswith("refs/tags/"):
            name = reference[len("refs/tags/") :]
            if name:
                tags.add(name)

    prefix = (".git", "refs", "tags")
    prefix_text = "/".join(prefix) + "/"
    for relative in _walk_regular_files(root, ".git/refs/tags"):
        if relative.startswith(prefix_text):
            name = relative[len(prefix_text) :]
            if name:
                tags.add(name)
    return sorted(tags), False


def git_tags(root: Path) -> list[str]:
    tags, _ = git_tag_metadata(root)
    return tags


def scan(root: Path) -> dict:
    files = collect_files(root)
    readme = first_match(
        files,
        lambda p: "/" not in p and lname(p) in {"readme.md", "readme.rst", "readme.txt", "readme"},
    )
    readme_text = read_text(root, readme) if readme else ""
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
        signals.append(
            Signal(
                id_,
                category,
                label,
                status,
                points,
                max_points,
                sanitize_evidence(evidence),
                fix,
            )
        )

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
    quick_sections = quickstart_sections(readme_text)
    quick_heading = quick_sections[0][0] if quick_sections else None
    quick_runnable = next(
        (
            heading
            for heading, blocks_in_section in quick_sections
            if first_runnable_command(blocks_in_section)
        ),
        None,
    )
    if quick_runnable:
        add("quickstart", "First win", "Quickstart section with command", "pass", 8, 8, f"{readme}: {quick_runnable}", "")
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
    runnable_command = first_runnable_command(shell_blocks)
    examples_file = first_match(files, lambda p: p.lower().startswith(("examples/", "example/", "samples/")) and not p.endswith("/"))
    if runnable_command:
        add(
            "runnable_command",
            "First win",
            "Copy-paste command",
            "pass",
            8,
            8,
            f"{readme}: {sanitize_evidence(runnable_command, 500)}",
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
    test_file = first_match(files, is_test_file)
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
    workflows = [
        p
        for p in files
        if p.lower().startswith(".github/workflows/")
        and "/" not in p[len(".github/workflows/") :]
        and p.lower().endswith((".yml", ".yaml"))
    ]
    runnable_workflow = next(
        (path for path in workflows if workflow_has_runnable_step(read_text(root, path))),
        None,
    )
    if runnable_workflow:
        add("ci", "Proof", "CI workflow", "pass", 8, 8, runnable_workflow, "")
    elif workflows:
        add("ci", "Proof", "CI workflow", "warn", 4, 8, workflows[0], "Add a meaningful test or build step to the workflow.")
    else:
        add("ci", "Proof", "CI workflow", "fail", 0, 8, "No GitHub Actions workflow found", "Run tests or a build on pull requests and pushes.")

    # 8. License (10)
    license_file = first_match(files, is_project_license_file)
    kind = license_kind(read_text(root, license_file)) if license_file else None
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
    support_file = first_match(files, is_support_policy_path)
    issue_template = first_match(files, lambda p: p.lower().startswith(".github/issue_template/"))
    support_section = any(
        re.search(r"(?i)\b(?:security|support|help|faqs?|getting help)\b", h)
        for h in headings
    )
    support_evidence = support_file or issue_template or (f"{readme}: support/security section" if support_section else "")
    if support_evidence:
        add("support", "Trust", "Support and security route", "pass", 6, 6, support_evidence, "")
    else:
        add("support", "Trust", "Support and security route", "fail", 0, 6, "No support, security, FAQ, or issue-template route found", "Tell users where to ask for help and how to report security issues privately.")

    # 12. Release evidence (5)
    changelog = first_match(files, lambda p: lname(p).startswith("changelog") or lname(p).startswith("releases"))
    tags, tag_metadata_unavailable = git_tag_metadata(root)
    if changelog or tags:
        evidence = changelog or f"git tags: {', '.join(tags[:3])}"
        add("release", "Trust", "Release evidence", "pass", 5, 5, evidence, "")
    elif tag_metadata_unavailable:
        add(
            "release",
            "Trust",
            "Release evidence",
            "warn",
            0,
            5,
            "Git tag metadata unavailable because .git uses an external gitdir that is not read safely",
            "Add a CHANGELOG or RELEASES file; worktree/submodule gitdir pointers are intentionally not followed.",
        )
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


def escape_markdown(value: object) -> str:
    text = strip_control_characters(value)
    text = html.escape(text, quote=False)
    return re.sub(r"""([\\`*_{}\[\]()#+\-.!|>:/?])""", r"\\\1", text)


def markdown_code_span(value: object) -> str:
    text = sanitize_evidence(value, 500)
    fence = "`"
    while fence in text:
        fence += "`"
    padding = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{padding}{text}{padding}{fence}"


def to_markdown(report: dict) -> str:
    lines = [
        "# ShipSkeptic Preflight",
        "",
        f"**Target:** {markdown_code_span(report['target'])}  ",
        f"**Mechanical score:** **{report['score']}/{report['max_score']}** - {report['verdict']}  ",
        f"**Signals:** {report['counts']['pass']} pass, {report['counts']['warn']} warn, {report['counts']['fail']} fail",
        "",
        "> This is a read-only surface scan, not a product-quality verdict. A reviewer must verify the claims and the first-run experience.",
        "",
        "| Area | Signal | Result | Points | Evidence | Next fix |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for signal in report["signals"]:
        category = escape_markdown(signal["category"])
        label = escape_markdown(signal["label"])
        status = escape_markdown(signal["status"].upper())
        evidence = escape_markdown(signal["evidence"])
        fix = escape_markdown(signal["fix"])
        lines.append(
            f"| {category} | {label} | {status} | "
            f"{signal['points']}/{signal['max_points']} | {evidence} | {fix} |"
        )
    fixes = [s for s in report["signals"] if s["status"] != "pass"]
    fixes.sort(key=lambda s: (s["points"] - s["max_points"], s["id"]))
    if fixes:
        lines.extend(["", "## Highest-leverage edits", ""])
        for index, signal in enumerate(fixes, start=1):
            lost = signal["max_points"] - signal["points"]
            label = escape_markdown(signal["label"])
            fix = escape_markdown(signal["fix"])
            lines.append(f"{index}. **{label}** (-{lost} pts): {fix}")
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
        print(
            f"error: not a directory: {strip_control_characters(root)}",
            file=sys.stderr,
        )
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
