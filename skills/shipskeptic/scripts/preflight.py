#!/usr/bin/env python3
"""Read-only launch-surface checks for a local repository.

ShipSkeptic's agent workflow interprets these mechanical signals. This script
does not judge product quality, truthfulness, or product-market fit, and it
never edits the target repository.
"""

from __future__ import annotations

import argparse
import ast
from array import array
from bisect import bisect_left, bisect_right
from collections import OrderedDict
import errno
from fnmatch import fnmatchcase
import hashlib
import heapq
import html
import io
import json
import os
import posixpath
import re
import shlex
import stat
import sys
import tokenize
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional, Union
from urllib.parse import unquote, urlsplit


VERSION = "0.4.44"
MAX_TEXT_BYTES = 512_000
MAX_OPEN_TRAVERSAL_DESCRIPTORS = 16
MAX_TRAVERSAL_REOPEN_COMPONENTS = 65_536
MAX_SHELL_DEPTH = 32
MAX_XARGS_MARKER_PROBES = 16
MAX_XARGS_PROBE_WORK = 1_000_000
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
    ".tox",
    ".nox",
}
NESTED_MANIFEST_NAMES = {
    "skill.md",
    "package.json",
    "pyproject.toml",
    "cargo.toml",
    "plugin.json",
    "setup.cfg",
    "setup.py",
    "go.mod",
    "gemfile",
    "composer.json",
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
PERMISSIVE_SHELL_LANGS = SHELL_LANGS - {"", "console"}
PROMPT_PREFIX = re.compile(r"^(?:\$|>)\s+")
INLINE_CODE_LANGUAGE = "inline"
POSITIONAL_PARAMETER_REFERENCE = re.compile(
    r"\$(?:[0-9]+|\{(?:[0-9]+|[@*])[^}]*\}|[@*])"
)
SENSITIVE_HEADER_NAME = re.compile(
    r"(?i)^[ \t]*(?:proxy-)?authorization[ \t]*:"
    r"|^[ \t]*(?:set-)?cookie[ \t]*:"
    r"|^[ \t]*x(?:-api-key|-auth-token)[ \t]*:"
    r"|^[ \t]*ocp-apim-subscription-key[ \t]*:"
)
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
RUST_CHARACTER_LITERAL = re.compile(
    r"'(?:\\(?:x[0-9A-Fa-f]{2}|u\{[0-9A-Fa-f_]+\}|.)"
    r"|[^'\\\r\n])'"
)
QUICKSTART_HEADING = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(?:"
    r"quick\s*start|getting\s+started|installation|installing|installer|"
    r"install|set\s*up|setup|first\s+run"
    r")(?![A-Za-z0-9_])"
)
SECRET_NAMES = (
    r"""[A-Za-z0-9_-]*(?:authorization|auth[-_]?token|secret[-_]?key|"""
    r"""secret[-_]?key[-_]?base|secretkey|secret|passphrase|password|passwd|"""
    r"""pgpassword|mysql_pwd|credentials?|"""
    r"""api[-_]?key|openai[-_]?key|access[-_]?key|private[-_]?key|"""
    r"""signing[-_]?key|encryption[-_]?key|oauth2[-_]?bearer|token|"""
    r"""auth(?![A-Za-z0-9_-])|"""
    r"""(?:pass|pwd|otp))"""
)
SECRET_NAME_ONLY = re.compile(rf"(?i)^{SECRET_NAMES}$")
PYTHON_COMMAND_NAME = re.compile(r"python(?:\d+(?:\.\d+)*)?")
CMD_CARET_ESCAPED_CHARACTERS = " \t\r\n;&|<>()^"
REDIRECTION_OPERATORS = ("&>>", "&>", ">>", ">|", ">&", "<&", "<<<", "<<-", "<<", "<", ">")
SECRET_VALUE = (
    r"""(?:(?:"(?:\\[^\r\n]|[^"\\\r\n])*"|'[^'\r\n]*'|\\[^\r\n]|"""
    r"""[^\s"'\\;&|<>()])+)"""
)
SENSITIVE_URL_QUERY_KEYS = frozenset(
    {
        "access_token",
        "auth",
        "code",
        "key",
        "password",
        "secret",
        "sig",
        "signature",
        "subscription-key",
        "token",
        "x-amz-credential",
        "x-amz-security-token",
        "x-amz-signature",
        "x-goog-credential",
        "x-goog-security-token",
        "x-goog-signature",
    }
)
PERCENT_ENCODED_URL_KEY = r"(?:[A-Za-z0-9._~-]|%[0-9A-Fa-f]{2})+"
PERCENT_ENCODED_URL_QUERY_PATTERN = re.compile(
    rf"""(?i)(?P<prefix>[?&](?P<key>{PERCENT_ENCODED_URL_KEY})=)"""
    r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|[^&\s"']+)"""
)


def _redact_percent_encoded_url_query(match: re.Match[str]) -> str:
    try:
        key = unquote(match.group("key")).casefold()
    except UnicodeError:
        return "[REDACTED]"
    if key not in SENSITIVE_URL_QUERY_KEYS:
        return match.group(0)
    return match.group("prefix") + "[REDACTED]"


SENSITIVE_URL_QUERY_PATTERNS = (
    (
        re.compile(
            r"""(?i)([?&](?:access_token|auth|code|token|key|secret|password|"""
            r"""subscription-key)=)"""
            r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|[^&\s"']+)"""
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            r"""(?i)([?&](?:sig|signature|x-amz-signature|x-amz-credential|"""
            r"""x-amz-security-token|x-goog-signature|x-goog-credential|"""
            r"""x-goog-security-token)=)"""
            r"""(?:"[^"\r\n]*"|'[^'\r\n]*'|[^&\s"']+)"""
        ),
        r"\1[REDACTED]",
    ),
    (
        PERCENT_ENCODED_URL_QUERY_PATTERN,
        _redact_percent_encoded_url_query,
    ),
)
SECRET_PATTERNS = (
    (
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{20,})\b"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"\b(?:xox[abprs]-[A-Za-z0-9-]{10,}|"
            r"xapp-[0-9]+-[A-Za-z0-9-]{10,})\b"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"\bsk-(?:(?:proj|svcacct)-)?[A-Za-z0-9_-]{20,}\b"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}\b"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"\bgl(?:pat|rt|dt|ptt|ft)-[A-Za-z0-9_-]{20,}\b"
        ),
        "[REDACTED]",
    ),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (
        re.compile(
            r"""(?i)((?:^|[\s;|&])(?:-H|--header)(?:[ \t]*=[ \t]*|[ \t]*|[ \t]+)?"""
            r"""[\"']?(?:(?:proxy-)?authorization|(?:set-)?cookie|x-api-key|x-auth-token|"""
            r"""ocp-apim-subscription-key)"""
            rf"""[\"']?[^\S\r\n]*:)[^\S\r\n]*{SECRET_VALUE}"""
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            r"""(?i)(?<![\w-])([\"']?(?:(?:proxy-)?authorization|(?:set-)?cookie|"""
            rf"""x-api-key|x-auth-token|ocp-apim-subscription-key)[\"']?"""
            rf"""[^\S\r\n]*:)[^\S\r\n]*{SECRET_VALUE}"""
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            rf"""(?i)(?<![A-Za-z0-9_-])([\"']?(?:--?)?{SECRET_NAMES}[\"']?"""
            rf"""[^\S\r\n]*[:=][^\S\r\n]*)"""
            rf"""{SECRET_VALUE}"""
        ),
        r"\1[REDACTED]",
    ),
    (
        re.compile(
            rf"""(?i)(?<![A-Za-z0-9_-])(--?{SECRET_NAMES}[^\S\r\n]+){SECRET_VALUE}"""
        ),
        r"\1[REDACTED]",
    ),
    (
        SENSITIVE_URL_QUERY_PATTERNS[0][0],
        SENSITIVE_URL_QUERY_PATTERNS[0][1],
    ),
    (
        SENSITIVE_URL_QUERY_PATTERNS[1][0],
        SENSITIVE_URL_QUERY_PATTERNS[1][1],
    ),
    (
        SENSITIVE_URL_QUERY_PATTERNS[2][0],
        SENSITIVE_URL_QUERY_PATTERNS[2][1],
    ),
    (
        re.compile(
            r"""(?i)(?P<quote>["'])(?P<prefix>[^"'\r\n]{0,128}?"""
            r"""(?:(?:proxy-)?authorization|(?:set-)?cookie|x-api-key|"""
            r"""x-auth-token|ocp-apim-subscription-key)[ \t]*:)"""
            r"""(?:\\[^\r\n]|(?!(?P=quote))[^\\\r\n])*?(?P=quote)"""
        ),
        r"\g<quote>\g<prefix>[REDACTED]\g<quote>",
    ),
    (
        re.compile(
            r"""(?i)(?<![\w'"-])(?P<prefix>(?:(?:proxy-)?authorization|"""
            r"""(?:set-)?cookie|x-api-key|x-auth-token|"""
            r"""ocp-apim-subscription-key)[ \t]*:)"""
            r"""(?![ \t]*\[REDACTED\]["'])[^\r\n]*"""
        ),
        r"\g<prefix>[REDACTED]",
    ),
)
URI_USERINFO = re.compile(
    r"""(?i)((?:^|[^a-z0-9+.-])[a-z][a-z0-9+.-]*://)[^/?#\s]*@"""
)


def _redact_url_credentials(text: str) -> str:
    text = URI_USERINFO.sub(r"\1[REDACTED]@", text)
    for pattern, replacement in SENSITIVE_URL_QUERY_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


CONTROL_CHARACTERS = re.compile(
    "[\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]"
)
CONTROL_CHARACTERS_PRESERVING_NEWLINES = re.compile(
    "[\x00-\x09\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]"
)
SECRET_ARGUMENT_PREFIX = re.compile(
    rf"""(?ix)
    (?P<prefix>
        (?<![A-Za-z0-9_-])[\"']?--?{SECRET_NAMES}[\"']?(?:\s*[:=]\s*)
        |
        (?<![A-Za-z0-9_-])--?{SECRET_NAMES}\s+
        |
        (?<![A-Za-z0-9_-])[\"']?{SECRET_NAMES}[\"']?(?:\s*[:=]\s*)
        |
        [?&](?:access_token|code|token|key|secret|password|auth|sig|signature|
        subscription-key|
        x-amz-signature|x-amz-credential|x-amz-security-token|
        x-goog-signature|x-goog-credential|x-goog-security-token)=
    )
    """
)
CURL_CREDENTIAL_OPTION = re.compile(
    r"""(?ix)(?<![\w-])(?:
        -u(?=[\s=]|[^\s-])
        |
        -U(?=[\s=]|[^\s-])
        |
        -b(?=[\s=]|[^\s-])
        |
        --(?:proxy-)?user(?![A-Za-z0-9_-])
        |
        --http-password(?![A-Za-z0-9_-])
        |
        --oauth2-bearer(?![A-Za-z0-9_-])
        |
        --cookie(?![A-Za-z0-9_-])
    )"""
)
WGET_CREDENTIAL_OPTION = re.compile(
    r"""(?ix)(?<![\w-])(?:
        --user(?![A-Za-z0-9_-])
        |
        --password(?![A-Za-z0-9_-])
        |
        --http-user(?![A-Za-z0-9_-])
        |
        --http-password(?![A-Za-z0-9_-])
        |
        --ftp-user(?![A-Za-z0-9_-])
        |
        --ftp-password(?![A-Za-z0-9_-])
    )"""
)
NPM_AUTH_TOKEN_OPTION = re.compile(
    r"""(?ix)(?<![A-Za-z0-9_.:/-])"""
    r"""(//[^\s"'`/:]+(?::[0-9]+)?/:(?:_authToken|_password|_auth))"""
    r"""(?![A-Za-z0-9_-])(?:[ \t]*=[ \t]*|[ \t]+)"""
)
DOCKER_PASSWORD_OPTION = re.compile(
    r"""(?ix)(?<![\w-])(?:
        -p(?=[\s=]|[^\s-])
        |
        --password(?![A-Za-z0-9_-])
    )"""
)
CURL_SHORT_VALUE_OPTIONS = set("AbCdDeEFHKmoPQrTtuUwxXyYz")
CURL_LONG_CREDENTIAL_OPTIONS = {
    "--user",
    "--proxy-user",
    "--http-password",
    "--oauth2-bearer",
    "--cookie",
    "--cert",
    "--proxy-cert",
}
CURL_SHORT_CREDENTIAL_OPTIONS = {"u", "U", "b", "E"}
WGET_LONG_CREDENTIAL_OPTIONS = {
    "--user",
    "--password",
    "--http-user",
    "--http-password",
    "--ftp-user",
    "--ftp-password",
}
ENV_ARGUMENT_OPTIONS = {
    "-u", "--unset", "-C", "--chdir", "-S", "--split-string",
    "--argv0", "--default-signal", "--ignore-signal", "--block-signal",
}
ENV_FLAG_OPTIONS = {
    "-i", "--ignore-environment", "-0", "--null", "-v", "--debug",
    "--list-signal-handling", "--help", "--version",
}
SUDO_ARGUMENT_OPTIONS = {
    "-u", "--user", "-g", "--group", "-h", "--host", "-p", "--prompt",
    "-C", "--close-from", "-T", "--command-timeout", "-r", "--role",
    "-t", "--type", "-U", "--other-user", "-D", "--chdir", "-R", "--chroot",
}
SUDO_FLAG_OPTIONS = {
    "-A", "--askpass", "-B", "--bell", "-E", "--preserve-env",
    "-H", "--set-home", "-i", "--login", "-K", "--remove-timestamp",
    "-k", "--reset-timestamp", "-n", "--non-interactive", "-N",
    "--no-update", "-P", "--preserve-groups", "-s", "--shell",
    "-V", "--version", "-v", "--validate",
    "--help", "--background", "--list",
}
TIME_ARGUMENT_OPTIONS = {"-f", "--format", "-o", "--output"}
TIME_FLAG_OPTIONS = {
    "-a", "--append", "-p", "--portability", "-v", "--verbose", "-q",
    "--quiet", "--help", "--version",
}
TIMEOUT_ARGUMENT_OPTIONS = {"-k", "--kill-after", "-s", "--signal"}
TIMEOUT_FLAG_OPTIONS = {
    "--preserve-status", "--foreground", "-v", "--verbose",
}
COMMAND_WRAPPER_FLAG_OPTIONS = {
    "-p", "-v", "-V", "--help", "--version",
}
EXEC_ARGUMENT_OPTIONS = {"-a"}
EXEC_FLAG_OPTIONS = {"-c", "-l"}
XARGS_ARGUMENT_OPTIONS = {
    "-a", "--arg-file", "-d", "--delimiter", "-E", "-e", "--eof",
    "-I", "--replace", "-L", "--max-lines", "-n", "--max-args",
    "-P", "--max-procs", "-s", "--max-chars", "--process-slot-var",
}
XARGS_FLAG_OPTIONS = {
    "-0", "--null", "-i", "-l", "-p", "--interactive", "-r",
    "--no-run-if-empty", "-t", "--verbose", "-x", "--exit",
    "--show-limits", "--help", "--version",
}
SHELL_WRAPPER_NAMES = {
    "sudo",
    "env",
    "time",
    "timeout",
    "command",
    "nohup",
    "exec",
    "xargs",
}


def _is_stdin_alias(value: str) -> bool:
    return value in {
        "-",
        "/dev/stdin",
        "/dev/fd/0",
        "/proc/self/fd/0",
    } or re.fullmatch(r"/proc/[0-9]+/fd/0", value) is not None


def _value_may_resolve_to_stdin(value: str) -> bool:
    return (
        _is_stdin_alias(value)
        or value.startswith(("<(", ">("))
        or "$" in value
        or "`" in value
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


@dataclass
class _ShellContinuationState:
    # Each frame is (kind, closing_character, expects_command). Shell frames
    # carry the command expectation; quote and backtick frames only delimit.
    frames: list[tuple[str, Optional[str], bool]]
    in_comment: bool = False
    at_boundary: bool = True


def _new_shell_continuation_state() -> _ShellContinuationState:
    return _ShellContinuationState([("shell", None, False)])


def _mark_current_shell_has_word(state: _ShellContinuationState) -> None:
    for index in range(len(state.frames) - 1, -1, -1):
        kind, closing, _ = state.frames[index]
        if kind == "shell":
            state.frames[index] = (kind, closing, False)
            return


def _set_current_shell_expects(
    state: _ShellContinuationState, expects: bool
) -> None:
    for index in range(len(state.frames) - 1, -1, -1):
        kind, closing, _ = state.frames[index]
        if kind == "shell":
            state.frames[index] = (kind, closing, expects)
            return


def _advance_shell_continuation_state(
    state: _ShellContinuationState, text: str
) -> bool:
    """Advance shell continuation state over only newly appended text.

    Returns True when the chunk ends in an unfinished escape sequence.
    """
    index = 0
    length = len(text)
    shell_delimiters = " \t\r\n;&|(){}"
    while index < length:
        if state.in_comment:
            newline = text.find("\n", index)
            if newline < 0:
                return False
            state.in_comment = False
            state.at_boundary = True
            index = newline + 1
            continue

        kind, closing, _ = state.frames[-1]
        character = text[index]
        if kind == "quote_single":
            if character == "'":
                state.frames.pop()
                state.at_boundary = False
            index += 1
            continue
        if kind == "quote_ansi":
            if character == "\\":
                if index + 1 >= length:
                    return True
                index += 2
                continue
            if character == "'":
                state.frames.pop()
                state.at_boundary = False
            index += 1
            continue
        if kind == "quote_double":
            if character == "\\":
                if index + 1 >= length:
                    return True
                index += 2
                continue
            if character == '"':
                state.frames.pop()
                state.at_boundary = False
                index += 1
                continue
            if character == "$" and text.startswith("$(", index):
                state.frames.append(("shell", ")", True))
                index += 2
                continue
            if character == "`":
                state.frames.append(("backtick", "`", False))
                index += 1
                continue
            index += 1
            continue
        if kind == "backtick":
            if character == "\\":
                if index + 1 >= length:
                    return True
                index += 2
                continue
            if character == "`":
                state.frames.pop()
                state.at_boundary = False
                index += 1
                continue
            if character == "$" and text.startswith("$(", index):
                state.frames.append(("shell", ")", True))
                index += 2
                continue
            index += 1
            continue

        if character == "\\":
            if index + 1 >= length:
                return True
            state.at_boundary = False
            index += 2
            continue
        if character == "#" and state.at_boundary:
            newline = text.find("\n", index)
            if newline < 0:
                state.in_comment = True
                return False
            state.at_boundary = True
            index = newline + 1
            continue
        if character == "$" and text.startswith("$'", index):
            _mark_current_shell_has_word(state)
            state.frames.append(("quote_ansi", "'", False))
            state.at_boundary = False
            index += 2
            continue
        if character == "$" and text.startswith("$(", index):
            _mark_current_shell_has_word(state)
            state.frames.append(("shell", ")", True))
            state.at_boundary = True
            index += 2
            continue
        if character in {"'", '"'}:
            _mark_current_shell_has_word(state)
            state.frames.append(
                ("quote_single" if character == "'" else "quote_double",
                 character, False)
            )
            state.at_boundary = False
            index += 1
            continue
        if character == "`":
            _mark_current_shell_has_word(state)
            state.frames.append(("backtick", "`", False))
            state.at_boundary = False
            index += 1
            continue
        if character == "(":
            _mark_current_shell_has_word(state)
            state.frames.append(("shell", ")", True))
            state.at_boundary = True
            index += 1
            continue
        if character == "{":
            next_is_delimiter = (
                index + 1 >= length
                or text[index + 1] in shell_delimiters
            )
            if state.at_boundary and next_is_delimiter:
                _mark_current_shell_has_word(state)
                state.frames.append(("shell", "}", True))
                state.at_boundary = True
            else:
                _mark_current_shell_has_word(state)
                state.at_boundary = False
            index += 1
            continue
        if character in {")", "}"} and closing == character:
            state.frames.pop()
            state.at_boundary = False
            index += 1
            continue
        if (
            text.startswith("|&", index)
            or text.startswith("&&", index)
            or text.startswith("||", index)
        ):
            _set_current_shell_expects(state, True)
            state.at_boundary = True
            index += 2
            continue
        if character == "|":
            _set_current_shell_expects(state, True)
            state.at_boundary = True
            index += 1
            continue
        if character.isspace() or character in ";)}":
            state.at_boundary = True
            index += 1
            continue
        _mark_current_shell_has_word(state)
        state.at_boundary = False
        index += 1
    return False


def _shell_continuation_state_requires_more(
    state: _ShellContinuationState,
) -> bool:
    if len(state.frames) > 1:
        return True
    return state.frames[0][2]


def _shell_continuation_lines(body: str) -> list[str]:
    normalized = body.replace("\r\n", "\n").replace("\r", "\n")
    logical: list[str] = []
    buffer = ""
    state = _new_shell_continuation_state()
    for line in normalized.split("\n"):
        trailing = len(line) - len(line.rstrip("\\"))
        if trailing % 2:
            fragment = line[:-1]
            buffer += fragment
            _advance_shell_continuation_state(state, fragment)
            continue
        buffer += line
        _advance_shell_continuation_state(state, line)
        if _shell_continuation_state_requires_more(state):
            buffer += "\n"
            _advance_shell_continuation_state(state, "\n")
            continue
        logical.append(buffer)
        buffer = ""
        state = _new_shell_continuation_state()
    if buffer:
        logical.append(buffer)
    return logical


def _shell_buffer_requires_continuation(text: str) -> bool:
    state = _new_shell_continuation_state()
    unfinished_escape = _advance_shell_continuation_state(state, text)
    return unfinished_escape or _shell_continuation_state_requires_more(state)


def _is_cmd_caret_escape(text: str, index: int) -> bool:
    return (
        index + 1 < len(text)
        and text[index] == "^"
        and text[index + 1] in CMD_CARET_ESCAPED_CHARACTERS
    )


def _is_python_command(command: str) -> bool:
    return PYTHON_COMMAND_NAME.fullmatch(command) is not None


def _consume_quoted_shell(
    text: str,
    start: int,
    quote: str,
    ansi_c: bool = False,
    depth: int = 0,
) -> tuple[int, bool]:
    if depth >= MAX_SHELL_DEPTH:
        return len(text), False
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
            index, complete = _consume_command_substitution(text, index, depth + 1)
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


def _consume_backtick(text: str, start: int, depth: int = 0) -> tuple[int, bool]:
    if depth >= MAX_SHELL_DEPTH:
        return len(text), False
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
            index, complete = _consume_command_substitution(text, index, depth + 1)
            if not complete:
                return length, False
            continue
        index += 1
    return length, False


def _consume_command_substitution(
    text: str, start: int, depth: int = 0
) -> tuple[int, bool]:
    if depth >= MAX_SHELL_DEPTH:
        return len(text), False
    index = start + 2
    length = len(text)
    nesting = 1
    while index < length:
        character = text[index]
        if character == "\\":
            if index + 1 >= length:
                return length, False
            index += 2
            continue
        if character == "$" and text.startswith("$'", index):
            index, complete = _consume_quoted_shell(
                text,
                index + 1,
                "'",
                ansi_c=True,
                depth=depth + nesting,
            )
            if not complete:
                return length, False
            continue
        if character in {"'", '"'}:
            index, complete = _consume_quoted_shell(
                text, index, character, depth=depth + nesting
            )
            if not complete:
                return length, False
            continue
        if character == "`":
            index, complete = _consume_backtick(
                text, index, depth + nesting
            )
            if not complete:
                return length, False
            continue
        if character == "(":
            nesting += 1
        elif character == ")":
            nesting -= 1
            if nesting == 0:
                return index + 1, True
        index += 1
    return length, False


def _consume_shell_argument_checked(
    text: str, start: int, outer_quote: str = "", depth: int = 0
) -> tuple[int, bool]:
    if depth >= MAX_SHELL_DEPTH:
        return len(text), False
    index = start
    length = len(text)
    while index < length:
        character = text[index]
        if text.startswith("<(", index) or text.startswith(">(", index):
            index, complete = _consume_command_substitution(text, index, depth + 1)
            if not complete:
                return length, False
            continue
        if not outer_quote and _is_cmd_caret_escape(text, index):
            index += 2
            continue
        if character in " \t\r\n;&|<>()":
            break
        if outer_quote and character == outer_quote:
            break
        if character == "\\":
            if index + 1 >= length:
                return length, False
            index += 2
            continue
        if character == "$" and text.startswith("$'", index):
            index, complete = _consume_quoted_shell(
                text, index + 1, "'", ansi_c=True, depth=depth + 1
            )
            if not complete:
                return length, False
            continue
        if character in {"'", '"'}:
            index, complete = _consume_quoted_shell(
                text, index, character, depth=depth + 1
            )
            if not complete:
                return length, False
            continue
        if character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(text, index, depth + 1)
            if not complete:
                return length, False
            continue
        if character == "`":
            return length, False
        index += 1
    return index, True


def _consume_shell_argument(text: str, start: int, depth: int = 0) -> int:
    end, _ = _consume_shell_argument_checked(text, start, depth=depth)
    return end


def _redact_secret_arguments_impl(text: str, depth: int = 0) -> str:
    if depth >= MAX_SHELL_DEPTH:
        return "[REDACTED]"
    pieces: list[str] = []
    cursor = 0
    search_cursor = 0
    context_cursor = 0
    outer_quote = ""
    while search_cursor < len(text):
        outer_quote = _advance_shell_quote_context(
            text, context_cursor, search_cursor, outer_quote, depth + 1
        )
        context_cursor = search_cursor
        match = SECRET_ARGUMENT_PREFIX.search(text, search_cursor)
        if not match:
            break
        outer_quote = _advance_shell_quote_context(
            text, context_cursor, match.start(), outer_quote, depth + 1
        )
        context_cursor = match.start()
        prefix = match.group(0)
        quote = prefix[:1] if prefix[:1] in {'"', "'"} else ""
        if quote and text.startswith(quote, match.start()):
            end, complete = _consume_quoted_shell(
                text, match.start(), quote, depth=depth + 1
            )
            redact_end = end - 1 if complete and end > match.start() else end
            if redact_end > match.end():
                pieces.append(text[cursor : match.end()])
                pieces.append("[REDACTED]")
                cursor = redact_end
                search_cursor = end
                continue
        value_start = match.end()
        if outer_quote and not text.startswith("[REDACTED]", value_start):
            value_end = value_start
            next_search = len(text)
            while value_end < len(text):
                character = text[value_end]
                if outer_quote == '"' and character == "\\":
                    if value_end + 1 >= len(text):
                        value_end = len(text)
                        break
                    value_end += 2
                    continue
                if outer_quote == '"' and character == "$" and text.startswith("$(", value_end):
                    value_end, complete = _consume_command_substitution(
                        text, value_end, depth + 1
                    )
                    if not complete:
                        break
                    continue
                if character == outer_quote:
                    next_search = value_end + 1
                    break
                value_end += 1
            if value_end <= value_start:
                search_cursor = next_search
                continue
            pieces.append(text[cursor:value_start])
            pieces.append("[REDACTED]")
            cursor = value_end
            search_cursor = next_search
            continue
        value_end, complete = _consume_shell_argument_checked(
            text, value_start, outer_quote, depth=depth + 1
        )
        if not complete:
            value_end = len(text)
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


def _advance_shell_quote_context(
    text: str, start: int, end: int, quote: str = "", depth: int = 0
) -> str:
    if depth >= MAX_SHELL_DEPTH:
        return quote
    index = start
    while index < end:
        character = text[index]
        if quote == "'":
            if character == "'":
                quote = ""
            index += 1
            continue
        if quote == '"':
            if character == "\\":
                index += 2
                continue
            if character == '"':
                quote = ""
                index += 1
                continue
            if character == "$" and text.startswith("$(", index):
                index, complete = _consume_command_substitution(text, index, depth + 1)
                if not complete:
                    return quote
                continue
            if character == "`":
                index, complete = _consume_backtick(text, index, depth + 1)
                if not complete:
                    return quote
                continue
            index += 1
            continue
        if character == "\\":
            index += 2
            continue
        if _is_cmd_caret_escape(text, index):
            index += 2
            continue
        if character in {"'", '"'}:
            quote = character
            index += 1
            continue
        if character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(text, index, depth + 1)
            if not complete:
                return quote
            continue
        if character == "`":
            index, complete = _consume_backtick(text, index, depth + 1)
            if not complete:
                return quote
            continue
        index += 1
    return quote


def _redact_secret_arguments(text: str, depth: int = 0) -> str:
    try:
        return _redact_secret_arguments_impl(text, depth)
    except RecursionError:
        return "[REDACTED]"


def _redact_option_values(
    segment: str, pattern: re.Pattern[str], depth: int = 0
) -> str:
    pieces: list[str] = []
    cursor = 0
    search_cursor = 0
    context_cursor = 0
    outer_quote = ""
    changed = False
    while search_cursor < len(segment):
        outer_quote = _advance_shell_quote_context(
            segment,
            context_cursor,
            search_cursor,
            outer_quote,
            depth=depth + 1,
        )
        context_cursor = search_cursor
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
        outer_quote = _advance_shell_quote_context(
            segment,
            context_cursor,
            value_start,
            outer_quote,
            depth=depth + 1,
        )
        context_cursor = value_start
        value_end, complete = _consume_shell_argument_checked(
            segment, value_start, outer_quote, depth=depth + 1
        )
        if not complete:
            value_end = len(segment)
        if value_end <= value_start:
            search_cursor = match.end()
            continue
        quote_prefix = ""
        closing_quote = ""
        if value_end - value_start >= 2:
            if segment.startswith("$'", value_start):
                quote_prefix = "$'"
                closing_quote = "'"
            elif segment[value_start] in {"'", '"'}:
                quote_prefix = segment[value_start]
                closing_quote = quote_prefix
        if (
            closing_quote
            and segment[value_end - 1] == closing_quote
            and value_end - len(closing_quote) > value_start + len(quote_prefix)
        ):
            pieces.append(segment[cursor:value_start])
            pieces.append(quote_prefix)
            pieces.append("[REDACTED]")
            pieces.append(closing_quote)
            cursor = value_end
        else:
            pieces.append(segment[cursor:value_start])
            pieces.append("[REDACTED]")
            cursor = value_end
        search_cursor = value_end
        changed = True
    if not changed:
        return segment
    pieces.append(segment[cursor:])
    return "".join(pieces)


def _decode_shell_word_with_positions(
    raw: str,
) -> Optional[tuple[str, list[int], int]]:
    windows_path = (
        raw[1:-1]
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}
        else raw
    )
    if re.match(r"^[A-Za-z]:[\\/]", windows_path):
        inner_start = 1 if len(raw) >= 2 and raw[0] in {"'", '"'} else 0
        starts = list(range(inner_start, inner_start + len(windows_path)))
        return windows_path, starts, len(raw)
    decoded: list[str] = []
    starts: list[int] = []
    index = 0

    def emit(character: str, raw_start: int) -> None:
        decoded.append(character)
        starts.append(raw_start)

    while index < len(raw):
        character = raw[index]
        if _is_cmd_caret_escape(raw, index):
            emit(raw[index + 1], index)
            index += 2
            continue
        if character == "'":
            closing = raw.find("'", index + 1)
            if closing < 0:
                return None
            for offset in range(index + 1, closing):
                emit(raw[offset], offset)
            index = closing + 1
            continue
        if raw.startswith("$'", index):
            index += 2
            escapes = {
                "a": "\a",
                "b": "\b",
                "e": "\x1b",
                "E": "\x1b",
                "f": "\f",
                "n": "\n",
                "r": "\r",
                "t": "\t",
                "v": "\v",
                "\\": "\\",
                "'": "'",
                '"': '"',
            }
            while index < len(raw):
                current = raw[index]
                if current == "'":
                    index += 1
                    break
                if current == "\\" and index + 1 < len(raw):
                    following = raw[index + 1]
                    mapped = escapes.get(following)
                    if mapped is not None:
                        emit(mapped, index)
                        index += 2
                        continue
                    return None
                emit(current, index)
                index += 1
            else:
                return None
            continue
        if character == '"':
            index += 1
            while index < len(raw):
                current = raw[index]
                if current == "\\" and index + 1 < len(raw):
                    following = raw[index + 1]
                    if following in '"\\`$':
                        emit(following, index)
                        index += 2
                        continue
                    if following == "\n":
                        index += 2
                        continue
                    emit("\\", index)
                    index += 1
                    continue
                if current == '"':
                    index += 1
                    break
                if current == "`":
                    return None
                emit(current, index)
                index += 1
            else:
                return None
            continue
        if character == "\\":
            if index + 1 >= len(raw):
                return None
            emit(raw[index + 1], index)
            index += 2
            continue
        emit(character, index)
        index += 1
    return "".join(decoded), starts, len(raw)


def _decode_shell_word(raw: str) -> Optional[str]:
    result = _decode_shell_word_with_positions(raw)
    return result[0] if result is not None else None


def _redaction_span_for_word_value(
    raw: str, value_index: int
) -> tuple[int, int, str]:
    parsed = _decode_shell_word_with_positions(raw)
    if parsed is None:
        return 0, len(raw), "[REDACTED]"
    decoded, starts, _ = parsed
    if value_index <= 0 or value_index > len(decoded):
        return 0, len(raw), "[REDACTED]"
    equals_index = value_index - 1
    if decoded[equals_index] != "=" or equals_index >= len(starts):
        return 0, len(raw), "[REDACTED]"
    raw_equals = starts[equals_index]
    if raw_equals >= len(raw) or raw[raw_equals] != "=":
        return 0, len(raw), "[REDACTED]"
    value_start = raw_equals + 1
    quote = _advance_shell_quote_context(raw, 0, value_start)
    if quote:
        return value_start, len(raw), "[REDACTED]" + quote
    return value_start, len(raw), "[REDACTED]"


def _redact_decoded_sensitive_options(
    segment: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(segment, depth)
    if records is None:
        return None
    edits: list[tuple[int, int, str]] = []
    consumed: set[int] = set()
    for index, (start, end, decoded) in enumerate(records):
        if index in consumed or decoded == "--":
            continue
        if not decoded.startswith("--") or len(decoded) <= 2:
            continue
        option, separator, _ = decoded[2:].partition("=")
        if not SECRET_NAME_ONLY.fullmatch(option):
            continue
        if separator:
            value_index = decoded.index("=") + 1
            raw = segment[start:end]
            span_start, span_end, replacement = _redaction_span_for_word_value(
                raw, value_index
            )
            edits.append((start + span_start, start + span_end, replacement))
        elif index + 1 < len(records):
            next_start, next_end, _ = records[index + 1]
            edits.append((next_start, next_end, "[REDACTED]"))
            consumed.add(index + 1)
    if not edits:
        return segment
    return _apply_text_edits(segment, edits)


def _redact_decoded_sensitive_assignments(
    segment: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(segment, depth)
    if records is None:
        return None
    edits: list[tuple[int, int, str]] = []
    for start, end, decoded in records:
        parts = _shell_assignment_parts(decoded)
        if parts is None:
            continue
        name, value, value_index = parts
        if not value:
            continue
        if not SECRET_NAME_ONLY.fullmatch(name):
            continue
        raw = segment[start:end]
        span_start, span_end, replacement = _redaction_span_for_word_value(
            raw, value_index
        )
        edits.append((start + span_start, start + span_end, replacement))
    if not edits:
        return segment
    return _apply_text_edits(segment, edits)


def _skip_redirection(
    segment: str, start: int, depth: int = 0
) -> Optional[int]:
    if depth >= MAX_SHELL_DEPTH:
        return None
    index = start
    if index < len(segment) and (segment[index].isdigit() or segment[index] == "*"):
        while index < len(segment) and segment[index].isdigit():
            index += 1
        if index < len(segment) and segment[index] == "*":
            index += 1
    operator = next(
        (item for item in REDIRECTION_OPERATORS if segment.startswith(item, index)),
        None,
    )
    if operator is None:
        return None
    index += len(operator)
    while index < len(segment) and segment[index] in " \t":
        index += 1
    if operator in {">&", "<&"}:
        target_start = index
        if index < len(segment) and segment[index].isdigit():
            while index < len(segment) and segment[index].isdigit():
                index += 1
            if index < len(segment) and segment[index] == "-":
                index += 1
        elif index < len(segment) and segment[index] == "-":
            index += 1
        if index == target_start:
            return None
        if index < len(segment) and segment[index] not in " \t;&|<>()":
            return None
        return index
    if index >= len(segment) or segment[index] in ";&|<>()":
        return index
    end, complete = _consume_shell_argument_checked(
        segment, index, depth=depth + 1
    )
    return end if complete else None


def _shell_word_records(
    segment: str, depth: int = 0,
) -> Optional[list[tuple[int, int, str]]]:
    if depth >= MAX_SHELL_DEPTH:
        return None
    words: list[tuple[int, int, str]] = []
    index = 0
    length = len(segment)
    while index < length and segment[index] in " \t":
        index += 1
    if (
        index + 1 < length
        and segment[index] in {"$", ">"}
        and segment[index + 1] in " \t"
    ):
        index += 1
    while index < length:
        while index < length and segment[index] in " \t":
            index += 1
        if index >= length:
            break
        if segment.startswith(("<(", ">("), index):
            start = index
            end, complete = _consume_shell_argument_checked(
                segment, index, depth=depth + 1
            )
            if not complete:
                return None
            raw = segment[index:end]
            decoded = _decode_shell_word(raw)
            if decoded is None:
                return None
            words.append((start, end, decoded))
            index = end
            continue
        redirection_end = _skip_redirection(segment, index, depth + 1)
        if redirection_end is not None and segment[index : index + 1] not in "|;":
            index = redirection_end
            continue
        if segment[index] in "|;(){}<>":
            index += 1
            continue
        start = index
        end, complete = _consume_shell_argument_checked(
            segment, index, depth=depth + 1
        )
        if not complete or end <= index:
            return None
        decoded = _decode_shell_word(segment[index:end])
        if decoded is None:
            return None
        words.append((start, end, decoded))
        index = end
    return words


def _shell_assignment_parts(
    word: str,
) -> Optional[tuple[str, str, int]]:
    match = re.match(r"([A-Za-z_][A-Za-z0-9_]*)(\+?=)", word)
    if match is None:
        return None
    return match.group(1), word[match.end() :], match.end()


def _is_shell_assignment(word: str) -> bool:
    return _shell_assignment_parts(word) is not None


def _skip_wrapper_options(
    words: list[str],
    index: int,
    argument_options: set[str],
    flag_options: set[str],
) -> Optional[int]:
    while index < len(words):
        word = words[index]
        if word == "--":
            return index + 1
        if word == "-" or not word.startswith("-"):
            return index
        if word.startswith("--"):
            option = word.split("=", 1)[0]
            if option in argument_options:
                if "=" in word:
                    index += 1
                else:
                    if index + 1 >= len(words):
                        return None
                    index += 2
                continue
            if option in flag_options and "=" not in word:
                index += 1
                continue
            return None
        offset = 1
        consumed_next = False
        while offset < len(word):
            option = "-" + word[offset]
            if option in argument_options:
                if offset + 1 < len(word):
                    offset = len(word)
                    break
                if index + 1 >= len(words):
                    return None
                consumed_next = True
                break
            if option not in flag_options:
                return None
            offset += 1
        if consumed_next:
            index += 2
        else:
            index += 1
    return index


def _command_basename(word: str) -> Optional[str]:
    if not word or any(token in word for token in ("$", "`")):
        return None
    raw = re.split(r"[/\\]", word)[-1].lower()
    if raw.endswith(".exe"):
        raw = raw[:-4]
    return raw


def _is_env_split_string_option(word: str) -> bool:
    if word.startswith("--"):
        return word.split("=", 1)[0] == "--split-string"
    return (
        word.startswith("-")
        and len(word) > 1
        and "S" in word[1:]
    )


def _shell_wrapper_next_index(
    command: str, words: list[str], index: int
) -> Optional[int]:
    if command == "sudo":
        next_index = _skip_wrapper_options(
            words, index, SUDO_ARGUMENT_OPTIONS, SUDO_FLAG_OPTIONS
        )
    elif command == "env":
        next_index = _skip_wrapper_options(
            words, index, ENV_ARGUMENT_OPTIONS, ENV_FLAG_OPTIONS
        )
        if next_index is not None and any(
            _is_env_split_string_option(words[option_index])
            for option_index in range(
                index, max(index, min(next_index, len(words)))
            )
        ):
            return None
    elif command == "time":
        next_index = _skip_wrapper_options(
            words, index, TIME_ARGUMENT_OPTIONS, TIME_FLAG_OPTIONS
        )
    elif command == "timeout":
        next_index = _skip_wrapper_options(
            words,
            index,
            TIMEOUT_ARGUMENT_OPTIONS,
            TIMEOUT_FLAG_OPTIONS,
        )
        if next_index is not None and next_index < len(words):
            next_index += 1
    elif command in {"command", "nohup"}:
        next_index = _skip_wrapper_options(
            words, index, set(), COMMAND_WRAPPER_FLAG_OPTIONS
        )
    elif command == "exec":
        next_index = _skip_wrapper_options(
            words, index, EXEC_ARGUMENT_OPTIONS, EXEC_FLAG_OPTIONS
        )
    elif command == "xargs":
        next_index = _skip_wrapper_options(
            words, index, XARGS_ARGUMENT_OPTIONS, XARGS_FLAG_OPTIONS
        )
    else:
        return index
    return next_index


def _command_token(
    segment: str, depth: int = 0
) -> Optional[tuple[str, int, int]]:
    if depth >= MAX_SHELL_DEPTH:
        return None
    records = _shell_word_records(segment, depth)
    if records is None:
        return None
    words = [record[2] for record in records]
    index = 0
    while index < len(words) and _is_shell_assignment(words[index]):
        index += 1
    if index >= len(words):
        return "", 0, 0

    shell_keywords = {
        "if", "then", "elif", "else", "fi", "for", "while", "until",
        "do", "done", "case", "esac", "function", "select", "eval",
        "!", "cmd", "powershell", "pwsh",
    }

    while index < len(words):
        command = _command_basename(words[index])
        if command is None:
            return None
        if command in shell_keywords:
            return None
        if command not in SHELL_WRAPPER_NAMES:
            return command, records[index][0], records[index][1]
        next_index = _shell_wrapper_next_index(command, words, index + 1)
        if next_index is None or next_index >= len(words):
            return None
        index = next_index
        while index < len(words) and _is_shell_assignment(words[index]):
            index += 1
    return None


def _command_name(
    segment: str, depth: int = 0
) -> Optional[str]:
    token = _command_token(segment, depth)
    return token[0] if token is not None else None


def _python_module_name(command_text: str, depth: int = 0) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    index = 1
    while index < len(records):
        decoded = records[index][2]
        if decoded == "--":
            return None
        if not decoded.startswith("-") or decoded == "-":
            return None
        if decoded == "-m":
            if index + 1 >= len(records):
                return None
            return _command_basename(records[index + 1][2])
        if decoded.startswith("--"):
            index += 1
            continue
        flags = decoded[1:]
        module_offset = flags.find("m")
        if module_offset >= 0:
            suffix = flags[module_offset + 1 :]
            if suffix:
                return _command_basename(suffix.lstrip("="))
            if index + 1 < len(records):
                return _command_basename(records[index + 1][2])
            return None
        if flags and flags[-1] in {"W", "X"}:
            index += 2
        else:
            index += 1
    return None


def _xargs_uses_stdin_credentials(
    segment: str,
    command_text: str,
    command_start: int,
    depth: int = 0,
) -> bool:
    if "LOGICAL_XARGS_STDIN_SENTINEL" in command_text:
        return True
    prefix_records = _shell_word_records(segment[:command_start], depth)
    if prefix_records is None:
        return True
    if not any(
        _command_basename(record[2]) == "xargs"
        for record in prefix_records
    ):
        return False
    prefix_words = [record[2] for record in prefix_records]
    markers: list[str] = []
    for index, word in enumerate(prefix_words):
        lowered = word.lower()
        if word == "-I":
            if index + 1 < len(prefix_words):
                markers.append(prefix_words[index + 1])
        elif word.startswith("-I") and len(word) > 2:
            markers.append(word[2:].lstrip("="))
        elif lowered in {"-i", "--replace"}:
            markers.append("{}")
        elif lowered.startswith("--replace="):
            markers.append(word.split("=", 1)[1])
        elif lowered.startswith("-i") and len(word) > 2:
            markers.append(word[2:])
    unique_markers = dict.fromkeys(markers)
    if len(unique_markers) > MAX_XARGS_MARKER_PROBES:
        return True
    sentinel = "LOGICAL_XARGS_STDIN_SENTINEL"
    probe_work = 0
    for marker in unique_markers:
        if not marker or marker not in command_text:
            continue
        transformed = command_text.replace(marker, sentinel)
        probe_work += len(transformed)
        if probe_work > MAX_XARGS_PROBE_WORK:
            return True
        redacted = _redact_command_segment(transformed, depth + 1)
        if redacted.count(sentinel) < transformed.count(sentinel):
            return True
    appended = command_text + " " + sentinel
    if probe_work + len(appended) > MAX_XARGS_PROBE_WORK:
        return True
    redacted = _redact_command_segment(appended, depth + 1)
    return sentinel not in redacted


def _apply_text_edits(
    text: str, edits: list[tuple[int, int, str]]
) -> Optional[str]:
    if not edits:
        return text
    ordered = sorted(edits)
    pieces: list[str] = []
    cursor = 0
    for start, end, replacement in ordered:
        if start < cursor or end < start or end > len(text):
            return None
        pieces.append(text[cursor:start])
        pieces.append(replacement)
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)


def _option_word_value_start(raw: str, value_start: int) -> int:
    quote = _advance_shell_quote_context(raw, 0, value_start)
    if quote and value_start > 0 and raw[value_start - 1] == quote:
        if (
            quote == "'"
            and value_start > 1
            and raw[value_start - 2] == "$"
        ):
            return value_start - 2
        return value_start - 1
    return value_start


def _redact_option_word_values(
    segment: str,
    long_options: set[str],
    short_options: set[str],
    short_value_options: set[str] = set(),
    depth: int = 0,
    short_attached_only: set[str] = set(),
    case_sensitive: bool = False,
) -> Optional[str]:
    records = _shell_word_records(segment, depth)
    if records is None:
        return None
    edits: list[tuple[int, int, str]] = []
    consumed: set[int] = set()
    index = 1
    while index < len(records):
        if index in consumed:
            index += 1
            continue
        start, end, decoded = records[index]
        parsed = _decode_shell_word_with_positions(segment[start:end])
        if parsed is None:
            return None
        _, starts, raw_end = parsed
        if decoded == "--":
            break
        if decoded.startswith("--") and len(decoded) > 2:
            option_text = decoded if case_sensitive else decoded.lower()
            option, separator, _ = option_text.partition("=")
            if option in long_options:
                if separator:
                    value_index = len(option) + 1
                    if value_index < len(decoded):
                        value_start = _option_word_value_start(
                            segment[start:end],
                            starts[value_index],
                        )
                        edits.append(
                            (
                                start + value_start,
                                start + raw_end,
                                "[REDACTED]",
                            )
                        )
                elif index + 1 < len(records):
                    next_start, next_end, _ = records[index + 1]
                    edits.append((next_start, next_end, "[REDACTED]"))
                    consumed.add(index + 1)
        elif decoded.startswith("-") and len(decoded) > 1:
            offset = 1
            while offset < len(decoded):
                option = decoded[offset]
                if option in short_options:
                    if offset + 1 < len(decoded):
                        value_index = offset + 1
                        if decoded[value_index] == "=":
                            value_index += 1
                        if value_index < len(decoded):
                            value_start = _option_word_value_start(
                                segment[start:end],
                                starts[value_index],
                            )
                            edits.append(
                                (
                                    start + value_start,
                                    start + raw_end,
                                    "[REDACTED]",
                                )
                            )
                    elif (
                        option not in short_attached_only
                        and index + 1 < len(records)
                    ):
                        next_start, next_end, _ = records[index + 1]
                        edits.append((next_start, next_end, "[REDACTED]"))
                        consumed.add(index + 1)
                    break
                if option in short_value_options:
                    break
                offset += 1
        index += 1
    return _apply_text_edits(segment, edits)


def _redact_decoded_suffix(
    segment: str, start: int, end: int, decoded_index: int
) -> Optional[tuple[int, int, str]]:
    raw = segment[start:end]
    parsed = _decode_shell_word_with_positions(raw)
    if parsed is None:
        return None
    decoded, starts, _ = parsed
    if decoded_index <= 0 or decoded_index >= len(decoded) or not starts:
        return None
    raw_start = starts[decoded_index]
    raw_end = starts[-1] + 1
    if (
        raw_end < len(raw)
        and starts[-1] < len(raw)
        and raw[starts[-1]] == "\\"
    ):
        raw_end += 1
    if raw_start < 0 or raw_end > len(raw) or raw_end <= raw_start:
        return None
    return start + raw_start, start + raw_end, "[REDACTED]"


def _redact_openssl_password_options(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    options = ("-passout", "-passin", "-pass", "-k", "-K")
    edits: list[tuple[int, int, str]] = []
    consumed: set[int] = set()
    for index in range(1, len(records)):
        if index in consumed:
            continue
        start, end, decoded = records[index]
        if decoded == "--":
            break
        for option in options:
            if decoded == option:
                if index + 1 < len(records):
                    next_start, next_end, _ = records[index + 1]
                    edits.append((next_start, next_end, "[REDACTED]"))
                    consumed.add(index + 1)
                break
            if decoded.startswith(option + "="):
                edit = _redact_decoded_suffix(
                    command_text,
                    start,
                    end,
                    len(option) + 1,
                )
                if edit is None:
                    return None
                edits.append(edit)
                break
    return _apply_text_edits(command_text, edits)


def _redact_htpasswd_batch_password(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    batch = False
    for _, _, decoded in records[1:]:
        if decoded == "--":
            break
        if decoded.startswith("--"):
            batch = (
                decoded.startswith("--batch")
                or decoded.lower().startswith("--batch=")
            )
            if batch:
                break
            continue
        if decoded.startswith("-") and decoded != "-":
            if "b" in decoded[1:]:
                batch = True
                break
    if not batch or len(records) < 2:
        return command_text
    start, end, _ = records[-1]
    return _apply_text_edits(command_text, [(start, end, "[REDACTED]")])


def _htpasswd_uses_stdin_password(
    records: list[tuple[int, int, str]],
) -> bool:
    index = 1
    while index < len(records):
        decoded = records[index][2]
        if decoded == "--":
            return False
        if decoded == "-" or not decoded.startswith("-"):
            return False
        consumes_next = False
        offset = 1
        while offset < len(decoded):
            option = decoded[offset]
            if option == "i":
                return True
            if option in {"C", "r"}:
                consumes_next = offset + 1 == len(decoded)
                break
            offset += 1
        index += 2 if consumes_next else 1
    return False


def _redact_redis_cli_auth(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    value_long_options = {
        "--user",
        "--pass",
    }
    value_short_options = {"h", "p", "s", "a", "u", "n", "r", "i"}
    index = 1
    auth_index: Optional[int] = None
    while index < len(records):
        decoded = records[index][2]
        lowered = decoded.lower()
        if lowered == "--":
            index += 1
            continue
        if lowered.startswith("--"):
            option, separator, _ = lowered.partition("=")
            if option in value_long_options and not separator:
                index += 2
            else:
                index += 1
            continue
        if decoded.startswith("-") and decoded != "-":
            offset = 1
            consumes_next = False
            while offset < len(decoded):
                if decoded[offset] in value_short_options:
                    consumes_next = offset + 1 == len(decoded)
                    break
                offset += 1
            index += 2 if consumes_next else 1
            continue
        if lowered == "auth":
            auth_index = index
            break
        index += 1
    if auth_index is None or auth_index + 1 >= len(records):
        return command_text
    operands = records[auth_index + 1 :]
    if len(operands) == 1:
        redacted_indices = [auth_index + 1]
    else:
        redacted_indices = list(
            range(auth_index + 2, len(records))
        )
    edits = [
        (records[index][0], records[index][1], "[REDACTED]")
        for index in redacted_indices
    ]
    return _apply_text_edits(command_text, edits)


def _whole_segment_redaction(segment: str) -> str:
    leading = len(segment) - len(segment.lstrip(" \t"))
    trailing = len(segment) - len(segment.rstrip(" \t"))
    tail = segment[len(segment) - trailing :] if trailing else ""
    return segment[:leading] + "[REDACTED]" + tail


SHELL_INTERPRETERS = {"sh", "bash", "zsh", "dash", "ksh", "mksh", "fish"}
SHELL_FLAG_OPTIONS = set("abefhiklmnprstuvxBCEHPT")
SHELL_ARGUMENT_OPTIONS = {"-o", "+o", "-O", "+O"}
SHELL_LONG_FLAGS = {
    "--debugger",
    "--dump-po-strings",
    "--dump-strings",
    "--help",
    "--login",
    "--noediting",
    "--noprofile",
    "--norc",
    "--posix",
    "--restricted",
    "--verbose",
    "--version",
}
SHELL_LONG_ARGUMENTS = {"--init-file", "--rcfile"}


def _shell_command_operand_range(
    command_text: str, depth: int = 0
) -> tuple[bool, Optional[tuple[int, int]]]:
    if depth >= MAX_SHELL_DEPTH:
        return False, None
    records = _shell_word_records(command_text, depth)
    if records is None:
        return False, None
    command_string_index: Optional[int] = None
    index = 1
    while index < len(records):
        _, _, decoded = records[index]
        lowered = decoded.lower()
        if lowered == "--":
            break
        if lowered.startswith("--"):
            option, separator, _ = lowered.partition("=")
            if option in SHELL_LONG_ARGUMENTS:
                if not separator:
                    index += 2
                else:
                    index += 1
                continue
            if option in SHELL_LONG_FLAGS and not separator:
                index += 1
                continue
            return False, None
        if len(decoded) > 1 and decoded[0] in {"-", "+"}:
            offset = 1
            found_command = False
            while offset < len(decoded):
                option = decoded[offset]
                if option == "c" and decoded[0] == "-":
                    found_command = True
                    offset += 1
                    continue
                if "-" + option in SHELL_ARGUMENT_OPTIONS:
                    index += 1 if offset + 1 < len(decoded) else 2
                    break
                if option not in SHELL_FLAG_OPTIONS:
                    return False, None
                offset += 1
            else:
                if found_command:
                    command_string_index = index + 1
                    break
                index += 1
                continue
            if index >= len(records):
                return False, None
            continue
        break
    if command_string_index is None:
        return True, None
    if command_string_index >= len(records):
        return False, None
    start, end, _ = records[command_string_index]
    return True, (start, end)


def _redact_curl_sensitive_headers(
    segment: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(segment, depth)
    if records is None:
        return None
    edits: list[tuple[int, int, str]] = []
    for index, (start, end, decoded) in enumerate(records):
        if decoded == "--":
            break
        lowered = decoded.lower()
        header_decoded: Optional[str] = None
        header_offset = 0
        raw_start, raw_end = start, end
        if lowered.startswith("--"):
            option = lowered.split("=", 1)[0]
            if option not in {"--header", "--proxy-header"}:
                continue
            if "=" in decoded:
                equals_index = decoded.index("=")
                header_decoded = decoded[equals_index + 1 :]
                header_offset = equals_index + 1
            elif index + 1 < len(records):
                raw_start, raw_end, header_decoded = records[index + 1]
            else:
                continue
        elif decoded.startswith("-") and len(decoded) > 1:
            offset = 1
            found = False
            while offset < len(decoded):
                option = decoded[offset]
                if option == "H":
                    if offset + 1 < len(decoded):
                        value_offset = offset + 1
                        if decoded.startswith("=", value_offset):
                            value_offset += 1
                        header_decoded = decoded[value_offset:]
                        header_offset = value_offset
                    elif index + 1 < len(records):
                        raw_start, raw_end, header_decoded = records[index + 1]
                    found = True
                    break
                if (
                    option in CURL_SHORT_CREDENTIAL_OPTIONS
                    or option in CURL_SHORT_VALUE_OPTIONS
                ):
                    break
                offset += 1
            if not found:
                continue
        else:
            continue
        if not header_decoded:
            continue
        match = SENSITIVE_HEADER_NAME.match(header_decoded)
        if match is None:
            continue
        colon_index = match.end() - 1
        raw_word = segment[raw_start:raw_end]
        parsed = _decode_shell_word_with_positions(raw_word)
        if parsed is None:
            return None
        _, starts, _ = parsed
        decoded_index = header_offset + colon_index
        if decoded_index >= len(starts):
            return None
        value_index = decoded_index + 1
        if value_index >= len(starts):
            continue
        value_raw_start = raw_start + starts[value_index]
        last_raw_index = starts[-1]
        value_raw_end = raw_start + last_raw_index + 1
        if (
            last_raw_index + 1 < len(raw_word)
            and raw_word[last_raw_index] == "\\"
        ):
            value_raw_end += 1
        if (
            value_raw_start < 0
            or value_raw_end > len(segment)
            or value_raw_end <= value_raw_start
        ):
            return None
        edits.append((value_raw_start, value_raw_end, "[REDACTED]"))
    if not edits:
        return segment
    return _apply_text_edits(segment, edits)


def _redact_shell_command_operand(raw: str, depth: int = 0) -> Optional[str]:
    if depth >= MAX_SHELL_DEPTH:
        return None
    decoded = _decode_shell_word(raw)
    if decoded is None:
        return None
    redacted = _redact_command_credentials(decoded, depth + 1)
    if redacted == "[REDACTED]":
        return shlex.quote(redacted)
    return shlex.quote(redacted)


def _redact_shell_command_string(
    command_text: str, depth: int = 0
) -> Optional[str]:
    valid, operand_range = _shell_command_operand_range(command_text, depth)
    if not valid:
        return None
    if operand_range is None:
        return command_text
    start, end = operand_range
    raw_operand = command_text[start:end]
    decoded_operand = _decode_shell_word(raw_operand)
    redacted_operand = _redact_shell_command_operand(raw_operand, depth + 1)
    if redacted_operand is None:
        return None
    edits: list[tuple[int, int, str]] = [(start, end, redacted_operand)]
    redacted_decoded = _decode_shell_word(redacted_operand)
    if (
        decoded_operand is not None
        and redacted_decoded is not None
        and redacted_decoded != decoded_operand
        and POSITIONAL_PARAMETER_REFERENCE.search(decoded_operand)
    ):
        records = _shell_word_records(command_text, depth)
        if records is None:
            return None
        operand_seen = False
        for record_start, record_end, _ in records:
            if record_start == start and record_end == end:
                operand_seen = True
                continue
            if operand_seen:
                edits.append((record_start, record_end, "[REDACTED]"))
    return _apply_text_edits(command_text, edits)


AWS_CONFIGURE_SET_SECRET_KEYS = {
    "aws_access_key_id",
    "aws_secret_access_key",
    "aws_session_token",
    "aws_security_token",
}


def _aws_configure_set_key_is_secret(name: str) -> bool:
    final_component = name.rsplit(".", 1)[-1]
    return (
        final_component.lower() in AWS_CONFIGURE_SET_SECRET_KEYS
        or SECRET_NAME_ONLY.fullmatch(final_component) is not None
    )


def _redact_aws_configure_set(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    words = [record[2] for record in records]
    if any(word.lower() == "ssm" for word in words) and any(
        word.lower() == "put-parameter" for word in words
    ):
        redacted = _redact_option_word_values(
            command_text,
            {"--value"},
            set(),
            depth=depth + 1,
        )
        if redacted is None:
            return None
        command_text = redacted
        records = _shell_word_records(command_text, depth)
        if records is None:
            return None
        words = [record[2] for record in records]
    set_index = next(
        (
            index
            for index in range(1, len(words) - 1)
            if words[index].lower() == "configure"
            and words[index + 1].lower() == "set"
        ),
        None,
    )
    if set_index is None:
        return command_text
    key_index = set_index + 2
    if key_index >= len(records):
        return command_text
    key = words[key_index]
    if "=" in key:
        name, _ = key.split("=", 1)
        if not _aws_configure_set_key_is_secret(name):
            return command_text
        start, end, _ = records[key_index]
        raw = command_text[start:end]
        span_start, span_end, replacement = _redaction_span_for_word_value(
            raw, len(name) + 1
        )
        return _apply_text_edits(
            command_text,
            [(start + span_start, start + span_end, replacement)],
        )
    if not _aws_configure_set_key_is_secret(key):
        return command_text
    if key_index + 1 >= len(records):
        return command_text
    value_start, value_end, _ = records[key_index + 1]
    return _apply_text_edits(
        command_text,
        [(value_start, value_end, "[REDACTED]")],
    )


def _redact_sshpass_command(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    edits: list[tuple[int, int, str]] = []
    consumed: set[int] = set()
    index = 1
    while index < len(records):
        if index in consumed:
            index += 1
            continue
        start, end, decoded = records[index]
        if decoded == "--":
            index += 1
            break
        if decoded == "-" or not decoded.startswith("-"):
            break
        if decoded.startswith("--"):
            return None
        raw = command_text[start:end]
        parsed = _decode_shell_word_with_positions(raw)
        if parsed is None:
            return None
        _, starts, raw_end = parsed
        offset = 1
        while offset < len(decoded):
            option = decoded[offset]
            if option in {"p", "f", "d"}:
                if offset + 1 < len(decoded):
                    value_index = offset + 1
                    if decoded[value_index] == "=":
                        value_index += 1
                    if value_index >= len(decoded):
                        return None
                    if option == "p":
                        value_start = _option_word_value_start(
                            raw, starts[value_index]
                        )
                        edits.append(
                            (
                                start + value_start,
                                start + raw_end,
                                "[REDACTED]",
                            )
                        )
                else:
                    if index + 1 >= len(records):
                        return None
                    if option == "p":
                        next_start, next_end, _ = records[index + 1]
                        edits.append((next_start, next_end, "[REDACTED]"))
                    consumed.add(index + 1)
                offset = len(decoded)
                break
            if option in {"e", "P", "v", "V", "h"}:
                offset += 1
                continue
            return None
        index += 1
    if index < len(records):
        child_start = records[index][0]
        child_redacted = _redact_command_credentials(
            command_text[child_start:], depth + 1
        )
        edits.append((child_start, len(command_text), child_redacted))
    if not edits:
        return command_text
    return _apply_text_edits(command_text, edits)


def _redact_kubectl_secret_literals(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    words = [record[2].lower() for record in records]
    if "create" not in words or "secret" not in words:
        return command_text
    return _redact_option_word_values(
        command_text,
        {"--from-literal"},
        set(),
        depth=depth + 1,
    )


def _redact_alias_definitions(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    edits: list[tuple[int, int, str]] = []
    for start, end, decoded in records[1:]:
        name, separator, body = decoded.partition("=")
        if not separator or not name or not body:
            continue
        redacted_body = _redact_command_credentials(body, depth + 1)
        if redacted_body == body:
            continue
        edits.append(
            (
                start,
                end,
                name + "=" + shlex.quote(redacted_body),
            )
        )
    return _apply_text_edits(command_text, edits)


def _redact_azure_command(
    command_text: str, depth: int = 0
) -> Optional[str]:
    records = _shell_word_records(command_text, depth)
    if records is None:
        return None
    words = [record[2].lower() for record in records]
    redacted = _redact_option_word_values(
        command_text,
        {"--password", "--connection-string"},
        {"p"},
        depth=depth + 1,
    )
    if redacted is None:
        return None
    if (
        "keyvault" in words
        and "secret" in words
        and "set" in words
    ):
        redacted = _redact_option_word_values(
            redacted,
            {"--value"},
            set(),
            depth=depth + 1,
        )
    return redacted


def _redact_command_segment(segment: str, depth: int = 0) -> str:
    if depth >= MAX_SHELL_DEPTH:
        return _whole_segment_redaction(segment)
    assignment_redacted = _redact_decoded_sensitive_assignments(segment, depth + 1)
    if assignment_redacted is None:
        return _whole_segment_redaction(segment)
    segment = assignment_redacted
    token = _command_token(segment, depth)
    if token is None:
        return _whole_segment_redaction(segment)
    command, command_start, _ = token
    prefix = segment[:command_start]
    command_text = segment[command_start:]
    if not command:
        return segment
    generic_redacted = _redact_decoded_sensitive_options(command_text, depth)
    if generic_redacted is None:
        return _whole_segment_redaction(segment)
    if command in SHELL_INTERPRETERS:
        redacted = _redact_shell_command_string(generic_redacted, depth + 1)
        return (
            _whole_segment_redaction(segment)
            if redacted is None
            else prefix + redacted
        )
    if command == "curl":
        redacted = _redact_option_word_values(
            generic_redacted,
            CURL_LONG_CREDENTIAL_OPTIONS,
            CURL_SHORT_CREDENTIAL_OPTIONS,
            CURL_SHORT_VALUE_OPTIONS,
            depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        redacted = _redact_curl_sensitive_headers(redacted, depth + 1)
        if redacted is None:
            return _whole_segment_redaction(segment)
        redacted = _redact_option_values(
            redacted, CURL_CREDENTIAL_OPTION, depth + 1
        )
        return prefix + redacted
    if command == "wget":
        redacted = _redact_option_word_values(
            generic_redacted,
            WGET_LONG_CREDENTIAL_OPTIONS,
            set(),
            set(),
            depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        redacted = _redact_option_values(
            redacted, WGET_CREDENTIAL_OPTION, depth + 1
        )
        return prefix + redacted
    if command in {"http", "https"}:
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--auth"},
            {"a"},
            depth=depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command in {"mongo", "mongosh"}:
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--password"},
            {"p"},
            depth=depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "oc":
        records = _shell_word_records(generic_redacted, depth + 1)
        if records is None:
            return _whole_segment_redaction(segment)
        if any(record[2].lower() == "login" for record in records[1:]):
            redacted = _redact_option_word_values(
                generic_redacted,
                {"--password"},
                {"p"},
                depth=depth + 1,
            )
            if redacted is None:
                return _whole_segment_redaction(segment)
            return prefix + redacted
        return prefix + generic_redacted
    if command == "cqlsh":
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--password"},
            {"p"},
            depth=depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command in {"7z", "7za", "7zz", "rar"}:
        redacted = _redact_option_word_values(
            generic_redacted,
            set(),
            {"p"},
            depth=depth + 1,
            case_sensitive=True,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "kubectl":
        redacted = _redact_kubectl_secret_literals(
            generic_redacted, depth + 1
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "gh":
        gh_records = _shell_word_records(generic_redacted, depth + 1)
        if gh_records is None:
            return _whole_segment_redaction(segment)
        gh_words = [record[2].lower() for record in gh_records]
        if "secret" in gh_words and "set" in gh_words:
            redacted = _redact_option_word_values(
                generic_redacted,
                {"--body"},
                {"b"},
                {"b", "f", "e", "o", "r", "a", "R"},
                depth=depth + 1,
            )
            if redacted is None:
                return _whole_segment_redaction(segment)
            return prefix + redacted
        return prefix + generic_redacted
    if command == "dotnet":
        dotnet_records = _shell_word_records(generic_redacted, depth + 1)
        if dotnet_records is None:
            return _whole_segment_redaction(segment)
        dotnet_words = [record[2].lower() for record in dotnet_records]
        if "user-secrets" in dotnet_words and "set" in dotnet_words:
            return prefix + _whole_segment_redaction(command_text)
        return prefix + generic_redacted
    if command in {"docker", "podman"}:
        login_records = _shell_word_records(generic_redacted, depth + 1)
        if login_records is None:
            return _whole_segment_redaction(segment)
        if any(
            record[2].lower() == "login" for record in login_records
        ):
            redacted = _redact_option_word_values(
                generic_redacted,
                {"--password"},
                {"p"},
                depth=depth + 1,
            )
            if redacted is None:
                return _whole_segment_redaction(segment)
            redacted = _redact_option_values(
                redacted, DOCKER_PASSWORD_OPTION, depth + 1
            )
            return prefix + redacted
        return prefix + generic_redacted
    if command == "sqlcmd":
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--password"},
            {"P"},
            depth=depth + 1,
            case_sensitive=True,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "helm":
        login_records = _shell_word_records(generic_redacted, depth + 1)
        if login_records is None:
            return _whole_segment_redaction(segment)
        words = [record[2].lower() for record in login_records]
        if "registry" in words and "login" in words:
            redacted = _redact_option_word_values(
                generic_redacted,
                {"--password"},
                {"p"},
                depth=depth + 1,
            )
            if redacted is None:
                return _whole_segment_redaction(segment)
            return prefix + redacted
        return prefix + generic_redacted
    if command == "npm":
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--otp"},
            set(),
            depth=depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        redacted = _redact_option_values(
            redacted, NPM_AUTH_TOKEN_OPTION, depth + 1
        )
        return prefix + redacted
    if command == "aws":
        redacted = _redact_aws_configure_set(generic_redacted, depth + 1)
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "redis-cli":
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--pass"},
            {"a"},
            {"h", "p", "s", "a", "u", "n", "r", "i"},
            depth=depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        redacted = _redact_redis_cli_auth(redacted, depth + 1)
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "sshpass":
        redacted = _redact_sshpass_command(generic_redacted, depth + 1)
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command.startswith(("mysql", "mariadb")):
        redacted = _redact_option_word_values(
            generic_redacted,
            set(),
            {"p"},
            depth=depth + 1,
            short_attached_only={"p"},
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "openssl":
        redacted = _redact_openssl_password_options(
            generic_redacted, depth + 1
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "ssh-keygen":
        redacted = _redact_option_word_values(
            generic_redacted,
            set(),
            {"N", "P"},
            {"b", "C", "f", "F", "I", "J", "K", "m", "n", "O", "r", "s", "t", "V", "w", "z"},
            depth=depth + 1,
            case_sensitive=True,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command in {"zip", "unzip"}:
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--password"},
            {"P"},
            depth=depth + 1,
            case_sensitive=True,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "htpasswd":
        redacted = _redact_htpasswd_batch_password(
            generic_redacted, depth + 1
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "vault":
        vault_records = _shell_word_records(generic_redacted, depth + 1)
        if vault_records is None:
            return _whole_segment_redaction(segment)
        if any(
            record[2].lower() == "login"
            for record in vault_records[1:]
        ):
            return prefix + _whole_segment_redaction(command_text)
        return prefix + generic_redacted
    if command in {"cargo", "snyk"}:
        auth_records = _shell_word_records(command_text, depth + 1)
        if auth_records is None:
            return _whole_segment_redaction(segment)
        auth_word = "login" if command == "cargo" else "auth"
        if any(
            record[2].lower() == auth_word for record in auth_records[1:]
        ):
            return prefix + _whole_segment_redaction(command_text)
    python_module = (
        _python_module_name(command_text, depth + 1)
        if _is_python_command(command)
        else None
    )
    if command == "alias":
        redacted = _redact_alias_definitions(
            generic_redacted, depth + 1
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "twine" or python_module == "twine":
        redacted = _redact_option_word_values(
            generic_redacted,
            {"--password", "--connection-string"},
            {"p"},
            depth=depth + 1,
        )
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    if command == "az" or python_module == "az":
        redacted = _redact_azure_command(generic_redacted, depth + 1)
        if redacted is None:
            return _whole_segment_redaction(segment)
        return prefix + redacted
    return prefix + generic_redacted


GH_SECRET_SHORT_VALUE_OPTIONS = frozenset({"b", "f", "e", "o", "r", "a", "R"})
GH_SECRET_LONG_VALUE_OPTIONS = frozenset(
    {"--body", "--env-file", "--org", "--repo", "--app", "--repos"}
)


def _gh_secret_set_uses_stdin(
    records: list[tuple[int, int, str]],
) -> bool:
    found_body_or_env_file = False
    index = 1
    while index < len(records):
        decoded = records[index][2]
        lowered = decoded.lower()
        if lowered == "--":
            break
        if lowered.startswith("--"):
            option, separator, value = decoded.partition("=")
            option = option.lower()
            if option in {"--body", "--env-file"}:
                found_body_or_env_file = True
                if separator:
                    if not value or _value_may_resolve_to_stdin(value):
                        return True
                    index += 1
                    continue
                if index + 1 >= len(records):
                    return True
                value = records[index + 1][2]
                if not value or _value_may_resolve_to_stdin(value):
                    return True
                index += 2
                continue
            if option in GH_SECRET_LONG_VALUE_OPTIONS and not separator:
                index += 2
                continue
            index += 1
            continue
        if decoded.startswith("-") and len(decoded) > 1:
            offset = 1
            while offset < len(decoded):
                option = decoded[offset]
                if option in GH_SECRET_SHORT_VALUE_OPTIONS:
                    value = decoded[offset + 1 :]
                    if value.startswith("="):
                        value = value[1:]
                    if option in {"b", "f"}:
                        found_body_or_env_file = True
                        if not value:
                            if index + 1 >= len(records):
                                return True
                            value = records[index + 1][2]
                            index += 1
                        if not value or _value_may_resolve_to_stdin(value):
                            return True
                    elif not value and index + 1 < len(records):
                        index += 1
                    break
                offset += 1
        index += 1
    return not found_body_or_env_file


def _header_value_uses_stdin(value: str) -> bool:
    if not value.startswith("@"):
        return False
    return _value_may_resolve_to_stdin(value[1:])


def _curl_header_operand(records: list[tuple[int, int, str]], index: int) -> tuple[Optional[str], int]:
    _, _, decoded = records[index]
    lowered = decoded.lower()
    if lowered.startswith("--"):
        option, separator, _ = lowered.partition("=")
        if option not in {"--header", "--proxy-header"}:
            return None, index
        if separator:
            return decoded.split("=", 1)[1], index + 1
        if index + 1 >= len(records):
            return None, index + 1
        return records[index + 1][2], index + 2
    if decoded.startswith("-") and decoded != "-":
        offset = 1
        while offset < len(decoded):
            option = decoded[offset]
            if option == "H":
                if offset + 1 < len(decoded):
                    value = decoded[offset + 1 :]
                    if value.startswith("="):
                        value = value[1:]
                    return value, index + 1
                if index + 1 >= len(records):
                    return None, index + 1
                return records[index + 1][2], index + 2
            if (
                option in CURL_SHORT_CREDENTIAL_OPTIONS
                or option in CURL_SHORT_VALUE_OPTIONS
            ):
                return None, index + 1
            offset += 1
    return None, index + 1


def _curl_uses_stdin_header(
    records: list[tuple[int, int, str]],
) -> bool:
    index = 1
    while index < len(records):
        decoded = records[index][2]
        if decoded == "--":
            return False
        value, next_index = _curl_header_operand(records, index)
        if value is not None and _header_value_uses_stdin(value):
            return True
        index = max(next_index, index + 1)
    return False


def _curl_credential_operand(
    records: list[tuple[int, int, str]], index: int
) -> tuple[Optional[str], int]:
    decoded = records[index][2]
    lowered = decoded.lower()
    if lowered.startswith("--"):
        option, separator, _ = lowered.partition("=")
        if option not in CURL_LONG_CREDENTIAL_OPTIONS:
            return None, index + 1
        if separator:
            return decoded.split("=", 1)[1], index + 1
        if index + 1 >= len(records):
            return None, index + 1
        return records[index + 1][2], index + 2
    if decoded.startswith("-") and decoded != "-":
        offset = 1
        while offset < len(decoded):
            option = decoded[offset]
            if option in CURL_SHORT_CREDENTIAL_OPTIONS:
                if offset + 1 < len(decoded):
                    value = decoded[offset + 1 :]
                    if value.startswith("="):
                        value = value[1:]
                    return value, index + 1
                if index + 1 >= len(records):
                    return None, index + 1
                return records[index + 1][2], index + 2
            if option in CURL_SHORT_VALUE_OPTIONS:
                return None, index + 1
            offset += 1
    return None, index + 1


def _curl_uses_stdin_credential(
    records: list[tuple[int, int, str]],
) -> bool:
    index = 1
    while index < len(records):
        decoded = records[index][2]
        if decoded == "--":
            return False
        value, next_index = _curl_credential_operand(records, index)
        if value is not None and (
            value.startswith(("<(", ">("))
            or "$(" in value
            or "`" in value
        ):
            return True
        index = max(next_index, index + 1)
    return False


def _curl_uses_stdin_config(
    records: list[tuple[int, int, str]],
) -> bool:
    index = 1
    while index < len(records):
        decoded = records[index][2]
        if decoded == "--":
            return False
        if decoded == "--config":
            if index + 1 < len(records):
                if _value_may_resolve_to_stdin(records[index + 1][2]):
                    return True
                index += 2
                continue
            return False
        if decoded.startswith("--config="):
            if _value_may_resolve_to_stdin(decoded.split("=", 1)[1]):
                return True
            index += 1
            continue
        if decoded.startswith("-") and decoded != "-":
            offset = 1
            while offset < len(decoded):
                option = decoded[offset]
                if option == "K":
                    if offset + 1 < len(decoded):
                        value = decoded[offset + 1 :]
                        if value.startswith("="):
                            value = value[1:]
                        if _value_may_resolve_to_stdin(value):
                            return True
                        index += 1
                        break
                    if (
                        index + 1 < len(records)
                        and _value_may_resolve_to_stdin(records[index + 1][2])
                    ):
                        return True
                    index += 2
                    break
                if option in CURL_SHORT_VALUE_OPTIONS:
                    index += 1
                    break
                offset += 1
            else:
                index += 1
            continue
        index += 1
    return False


def _openssl_password_source_uses_stdin(value: str) -> bool:
    if _value_may_resolve_to_stdin(value):
        return True
    lowered = value.lower()
    if lowered == "stdin":
        return True
    if lowered == "fd:0":
        return True
    return bool(
        re.fullmatch(
            r"file:/dev/(?:stdin|fd/0)",
            lowered,
        )
        or re.fullmatch(r"file:/proc/(?:self|[0-9]+)/fd/0", lowered)
    )


def _openssl_uses_stdin_password(
    records: list[tuple[int, int, str]],
) -> bool:
    options = ("-passout", "-passin", "-pass", "-k")
    for index in range(1, len(records)):
        word = records[index][2]
        if word == "--":
            return False
        for option in options:
            if word == option:
                if (
                    index + 1 < len(records)
                    and _openssl_password_source_uses_stdin(
                        records[index + 1][2]
                    )
                ):
                    return True
                break
            if word.startswith(option + "="):
                if _openssl_password_source_uses_stdin(
                    word[len(option) + 1 :]
                ):
                    return True
                break
            if word.startswith(option) and len(word) > len(option):
                if _openssl_password_source_uses_stdin(
                    word[len(option) :]
                ):
                    return True
                break
    return False


def _httpie_auth_operand_uses_stdin(value: str) -> bool:
    return (
        value.startswith(("<(", ">("))
        or "$(" in value
        or "`" in value
        or _is_stdin_alias(value)
    )


def _httpie_uses_stdin_auth(
    records: list[tuple[int, int, str]],
) -> bool:
    short_value_options = {"A", "a", "o", "p", "P", "s", "S"}
    index = 1
    while index < len(records):
        decoded = records[index][2]
        if decoded == "--":
            return False
        if decoded == "--auth":
            if index + 1 >= len(records):
                return True
            if _httpie_auth_operand_uses_stdin(records[index + 1][2]):
                return True
            index += 2
            continue
        if decoded.startswith("--auth="):
            if _httpie_auth_operand_uses_stdin(
                decoded.split("=", 1)[1]
            ):
                return True
            index += 1
            continue
        if decoded.startswith("-") and decoded != "-":
            offset = 1
            consumes_next = False
            while offset < len(decoded):
                option = decoded[offset]
                if option == "a":
                    if offset + 1 < len(decoded):
                        value = decoded[offset + 1 :]
                        if value.startswith("="):
                            value = value[1:]
                        if _httpie_auth_operand_uses_stdin(value):
                            return True
                    else:
                        if index + 1 >= len(records):
                            return True
                        consumes_next = True
                        if _httpie_auth_operand_uses_stdin(
                            records[index + 1][2]
                        ):
                            return True
                    break
                if option in short_value_options:
                    consumes_next = offset + 1 == len(decoded)
                    break
                offset += 1
            index += 2 if consumes_next else 1
            continue
        index += 1
    return False


def _kubectl_from_file_source_uses_stdin(value: str) -> bool:
    if value.startswith(("<(", ">(")):
        return True
    path = value.split("=", 1)[1] if "=" in value else value
    return _value_may_resolve_to_stdin(path)


def _kubectl_uses_stdin_file(
    records: list[tuple[int, int, str]],
) -> bool:
    words = [record[2].lower() for record in records]
    if "create" not in words or "secret" not in words:
        return False
    index = 1
    while index < len(records):
        decoded = records[index][2]
        lowered = decoded.lower()
        if lowered == "--from-file":
            if index + 1 >= len(records):
                return True
            if _kubectl_from_file_source_uses_stdin(
                records[index + 1][2]
            ):
                return True
            index += 2
            continue
        if lowered.startswith("--from-file="):
            if _kubectl_from_file_source_uses_stdin(
                decoded.split("=", 1)[1]
            ):
                return True
        index += 1
    return False


def _docker_secret_create_uses_stdin(words: list[str]) -> bool:
    try:
        create_index = next(
            index
            for index in range(len(words) - 1)
            if words[index] == "secret" and words[index + 1] == "create"
        )
    except StopIteration:
        return False
    value_options = {
        "--driver",
        "--label",
        "--template-driver",
    }
    positionals: list[str] = []
    index = create_index + 2
    while index < len(words):
        word = words[index]
        if word == "--":
            positionals.extend(words[index + 1 :])
            break
        if word.startswith("--"):
            option, separator, _ = word.partition("=")
            if separator:
                index += 1
                continue
            if option in value_options:
                if index + 1 >= len(words):
                    return True
                index += 2
                continue
            if option == "--help":
                index += 1
                continue
            return True
        if word.startswith("-") and word != "-":
            offset = 1
            consumed_next = False
            while offset < len(word):
                option = word[offset]
                if option in {"d", "l"}:
                    if offset + 1 == len(word):
                        if index + 1 >= len(words):
                            return True
                        consumed_next = True
                    break
                if option == "h":
                    offset += 1
                    continue
                return True
            index += 2 if consumed_next else 1
            continue
        positionals.append(word)
        index += 1
    if len(positionals) <= 1:
        return True
    return len(positionals) == 2 and _is_stdin_alias(positionals[1])


def _redis_cli_uses_stdin_auth(
    records: list[tuple[int, int, str]],
) -> bool:
    value_long_options = {"--user", "--pass"}
    value_short_options = {"h", "p", "s", "a", "u", "n", "r", "i"}
    uses_stdin = False
    has_auth = False
    index = 1
    while index < len(records):
        decoded = records[index][2]
        lowered = decoded.lower()
        if lowered == "--":
            has_auth = has_auth or any(
                record[2].lower() == "auth"
                for record in records[index + 1 :]
            )
            break
        if lowered.startswith("--"):
            option, separator, _ = lowered.partition("=")
            if option in value_long_options and not separator:
                index += 2
            else:
                index += 1
            continue
        if decoded.startswith("-") and decoded != "-":
            offset = 1
            consumes_next = False
            while offset < len(decoded):
                option = decoded[offset]
                if option == "x":
                    uses_stdin = True
                if option in value_short_options:
                    consumes_next = offset + 1 == len(decoded)
                    break
                offset += 1
            index += 2 if consumes_next else 1
            continue
        if lowered == "auth":
            has_auth = True
        index += 1
    return uses_stdin and has_auth


def _uses_password_stdin(
    segment: str, command: Optional[str] = None, depth: int = 0
) -> bool:
    if depth >= MAX_SHELL_DEPTH:
        return True
    token = _command_token(segment, depth)
    if token is None:
        return True
    resolved_command, command_start, _ = token
    if command is not None and command != resolved_command:
        return False
    command = resolved_command
    command_text = segment[command_start:]
    if _xargs_uses_stdin_credentials(
        segment, command_text, command_start, depth + 1
    ):
        return True
    if command in SHELL_INTERPRETERS:
        valid, operand_range = _shell_command_operand_range(command_text, depth)
        if not valid or operand_range is None:
            return True
        start, end = operand_range
        decoded = _decode_shell_word(command_text[start:end])
        if decoded is None:
            return True
        for inner_start, inner_end in _command_segments(decoded, depth + 1):
            inner = decoded[inner_start:inner_end]
            if _uses_password_stdin(inner, depth=depth + 1):
                return True
        return False
    records = _shell_word_records(command_text, depth)
    if records is None:
        return True
    words = [record[2].lower() for record in records]
    if command in {"docker", "podman"}:
        if "login" in words:
            for word in words:
                if word == "--password-stdin":
                    return True
                if word.startswith("--password-stdin="):
                    if word.split("=", 1)[1] in {
                        "true", "1", "yes", "on", "t"
                    }:
                        return True
        if _docker_secret_create_uses_stdin(words):
            return True
        return False
    if command == "helm":
        return (
            "registry" in words
            and "login" in words
            and any(
                word == "--password-stdin"
                or (
                    word.startswith("--password-stdin=")
                    and word.split("=", 1)[1]
                    in {"true", "1", "yes", "on", "t"}
                )
                for word in words
            )
        )
    if command == "redis-cli":
        return _redis_cli_uses_stdin_auth(records)
    if command == "sshpass":
        index = 1
        while index < len(records):
            decoded = records[index][2]
            if decoded == "--" or decoded == "-" or not decoded.startswith("-"):
                return True
            if decoded.startswith("--"):
                return True
            offset = 1
            while offset < len(decoded):
                option = decoded[offset]
                if option in {"p", "f", "d"}:
                    if offset + 1 < len(decoded):
                        value = decoded[offset + 1 :]
                        if value.startswith("="):
                            value = value[1:]
                        if option == "d":
                            return value == "0"
                        return False
                    if index + 1 >= len(records):
                        return option == "d"
                    if option == "d":
                        return records[index + 1][2] == "0"
                    return False
                if option in {"e", "P", "v", "V", "h"}:
                    offset += 1
                    continue
                return True
            index += 1
        return True
    if command == "gh":
        if "auth" in words and "login" in words:
            return any(
                word == "--with-token"
                or (
                    word.startswith("--with-token=")
                    and word.split("=", 1)[1]
                    in {"true", "1", "yes", "on", "t"}
                )
                for word in words
            )
        if "secret" in words and "set" in words:
            return _gh_secret_set_uses_stdin(records)
        return False
    if command == "curl":
        return (
            _curl_uses_stdin_config(records)
            or _curl_uses_stdin_header(records)
            or _curl_uses_stdin_credential(records)
        )
    if command == "kubectl":
        return _kubectl_uses_stdin_file(records)
    if command == "openssl":
        return _openssl_uses_stdin_password(records)
    if command in {"http", "https"}:
        return _httpie_uses_stdin_auth(records)
    if command == "htpasswd":
        return _htpasswd_uses_stdin_password(records)
    if command == "chpasswd":
        return True
    if command == "passwd":
        return any(
            word == "--stdin"
            or (
                word.startswith("--stdin=")
                and word.split("=", 1)[1]
                in {"true", "1", "yes", "on", "t"}
            )
            for word in words
        )
    return False


def _command_segments(text: str, depth: int = 0) -> list[tuple[int, int]]:
    if depth >= MAX_SHELL_DEPTH:
        return []
    segments: list[tuple[int, int]] = []
    start = 0
    index = 0
    length = len(text)
    separators = ";&|\r\n"
    grouping = "{}()"
    delimiters = " \t\r\n;&|()"
    word_boundary = True
    while index < length:
        character = text[index]
        if character == "\\":
            if index + 1 >= length:
                break
            index += 2
            word_boundary = False
            continue
        if _is_cmd_caret_escape(text, index):
            index += 2
            word_boundary = False
            continue
        if character == "$" and text.startswith("$'", index):
            index, complete = _consume_quoted_shell(
                text, index + 1, "'", ansi_c=True, depth=depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(
                text, index, depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character in {"'", '"'}:
            index, complete = _consume_quoted_shell(
                text, index, character, depth=depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character == "`":
            # Shell dialects disagree on whether a backtick opens a
            # substitution or escapes the next character. Keep the remainder
            # in one segment rather than risking a split inside a credential.
            break
        if text.startswith("<(", index) or text.startswith(">(", index):
            index, complete = _consume_command_substitution(
                text, index, depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character == "#" and word_boundary:
            if index > start and text[start:index].strip():
                segments.append((start, index))
            newline = text.find("\n", index)
            if newline < 0:
                break
            index = newline + 1
            start = index
            word_boundary = True
            continue
        is_redirection_ampersand = character == "&" and (
            (index > 0 and text[index - 1] in "<>")
            or (index + 1 < length and text[index + 1] == ">")
        )
        is_grouping = False
        if character in grouping:
            if character in "{}":
                previous_is_delimiter = (
                    index == 0 or text[index - 1] in delimiters
                )
                next_is_delimiter = (
                    index + 1 == length or text[index + 1] in delimiters
                )
                is_grouping = (
                    not (index > 0 and text[index - 1] == "$")
                    and previous_is_delimiter
                    and next_is_delimiter
                )
            else:
                is_grouping = not (
                    character == "("
                    and index > 0
                    and text[index - 1] == "$"
                )
        if (
            (character in separators and not is_redirection_ampersand)
            or is_grouping
        ):
            if index > start and text[start:index].strip():
                segments.append((start, index))
            index += 1
            start = index
            word_boundary = True
            continue
        word_boundary = character in delimiters or character in "<>"
        index += 1
    if start < length:
        segments.append((start, length))
    return segments


def _shell_group_records(
    text: str, depth: int = 0
) -> list[tuple[int, int, Optional[int]]]:
    if depth >= MAX_SHELL_DEPTH:
        return []
    groups: list[list[Optional[int]]] = []
    stack: list[tuple[str, int]] = []
    delimiters = " \t\r\n;&|()"
    index = 0
    length = len(text)
    word_boundary = True
    while index < length:
        character = text[index]
        if character == "\\":
            if index + 1 >= length:
                break
            index += 2
            word_boundary = False
            continue
        if _is_cmd_caret_escape(text, index):
            index += 2
            word_boundary = False
            continue
        if character == "$" and text.startswith("$'", index):
            index, complete = _consume_quoted_shell(
                text, index + 1, "'", ansi_c=True, depth=depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character == "$" and text.startswith("$(", index):
            index, complete = _consume_command_substitution(
                text, index, depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character in {"'", '"'}:
            index, complete = _consume_quoted_shell(
                text, index, character, depth=depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character == "`":
            break
        if text.startswith("<(", index) or text.startswith(">(", index):
            index, complete = _consume_command_substitution(
                text, index, depth + 1
            )
            if not complete:
                break
            word_boundary = False
            continue
        if character == "#" and word_boundary:
            newline = text.find("\n", index)
            if newline < 0:
                break
            index = newline + 1
            word_boundary = True
            continue
        is_group_open = False
        if character == "{":
            previous_is_delimiter = (
                index == 0 or text[index - 1] in delimiters
            )
            next_is_delimiter = (
                index + 1 == length or text[index + 1] in delimiters
            )
            is_group_open = (
                previous_is_delimiter
                and next_is_delimiter
                and not (index > 0 and text[index - 1] == "$")
            )
        elif character == "(":
            is_group_open = not (
                index > 0 and text[index - 1] in {"$", "<", ">"}
            )
        if is_group_open:
            parent = stack[-1][1] if stack else None
            group_id = len(groups)
            groups.append([index, None, parent])
            stack.append((character, group_id))
            word_boundary = True
            index += 1
            continue
        if character in {"}", ")"} and stack:
            expected = "{" if character == "}" else "("
            if stack[-1][0] == expected:
                _, group_id = stack.pop()
                groups[group_id][1] = index
        word_boundary = character in delimiters or character in "<>{}"
        index += 1
    for _, group_id in stack:
        groups[group_id][1] = length
    return [
        (int(opened), int(closed), parent)
        for opened, closed, parent in groups
    ]


def _is_comment_only_segment(segment: str) -> bool:
    stripped = [line.strip() for line in segment.splitlines() if line.strip()]
    return bool(stripped) and all(line.startswith("#") for line in stripped)


def _strip_shell_comment_lines(text: str) -> str:
    return re.sub(r"(?m)(^|[ \t;&|(){}])#[^\n]*", r"\1", text)


def _is_pipeline_separator(gap: str) -> bool:
    compact = re.sub(
        r"[\s{}()]+",
        "",
        _strip_shell_comment_lines(gap),
    )
    if compact in {"|", "|&"}:
        return True
    if compact.endswith("|&"):
        prefix = compact[:-2]
    elif compact.endswith("|"):
        prefix = compact[:-1]
    else:
        return False
    return bool(prefix) and all(character in ";})" for character in prefix)


def _command_substitution_spans(
    text: str, depth: int = 0
) -> Optional[list[tuple[int, int]]]:
    if depth >= MAX_SHELL_DEPTH:
        return None
    spans: list[tuple[int, int]] = []
    index = 0
    quote = ""
    length = len(text)
    word_boundary = True
    while index < length:
        character = text[index]
        if quote == "'":
            if character == "'":
                quote = ""
                word_boundary = False
            index += 1
            continue
        if quote == '"':
            if character == "\\":
                if index + 1 >= length:
                    return None
                index += 2
                word_boundary = False
                continue
            if character == '"':
                quote = ""
                index += 1
                word_boundary = False
                continue
            if character == "`":
                return None
        elif character in {"'", '"'}:
            quote = character
            index += 1
            word_boundary = False
            continue
        elif character == "\\":
            if index + 1 >= length:
                return None
            index += 2
            word_boundary = False
            continue
        elif _is_cmd_caret_escape(text, index):
            index += 2
            word_boundary = False
            continue
        elif character == "#" and word_boundary:
            newline = text.find("\n", index)
            if newline < 0:
                break
            index = newline + 1
            word_boundary = True
            continue
        elif character == "`":
            return None

        starts_substitution = (
            character == "$" and text.startswith("$(", index)
        ) or (
            character in {"<", ">"} and text.startswith(character + "(", index)
        )
        if not starts_substitution:
            word_boundary = character in " \t\r\n;&|(){}<>"
            index += 1
            continue
        end, complete = _consume_command_substitution(text, index, depth + 1)
        if not complete:
            return None
        spans.append((index, end))
        index = end
        word_boundary = False
    return spans


def _shell_text_uses_stdin_credentials(text: str, depth: int = 0) -> bool:
    if depth >= MAX_SHELL_DEPTH:
        return True
    spans = _command_substitution_spans(text, depth + 1)
    if spans is None:
        return True
    for start, end in spans:
        if _shell_text_uses_stdin_credentials(
            text[start + 2 : end - 1], depth + 1
        ):
            return True
    for start, end in _command_segments(text, depth + 1):
        if _uses_password_stdin(text[start:end], depth=depth + 1):
            return True
    return False


def _command_substitutions_use_stdin_credentials(
    text: str, depth: int = 0
) -> bool:
    spans = _command_substitution_spans(text, depth + 1)
    if spans is None:
        return True
    return any(
        _shell_text_uses_stdin_credentials(
            text[start + 2 : end - 1], depth + 1
        )
        for start, end in spans
    )


def _redact_command_substitutions(text: str, depth: int = 0) -> str:
    spans = _command_substitution_spans(text, depth)
    if spans is None:
        return "[REDACTED]"
    if not spans:
        return text
    pieces: list[str] = []
    cursor = 0
    for index, end in spans:
        inner = text[index + 2 : end - 1]
        pieces.append(text[cursor:index])
        pieces.append(text[index : index + 2])
        pieces.append(_redact_command_credentials(inner, depth + 1))
        pieces.append(")")
        cursor = end
    if cursor == 0:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _redact_command_credentials_segments(text: str, depth: int = 0) -> str:
    if depth >= MAX_SHELL_DEPTH:
        return "[REDACTED]"
    segments = _command_segments(text, depth + 1)
    groups = _shell_group_records(text, depth + 1)
    segment_groups: list[list[int]] = []
    group_members: dict[int, list[int]] = {}
    active_groups: set[int] = set()
    closing_groups: list[tuple[int, int]] = []
    group_index = 0
    membership_count = 0
    for segment_index, (start, end) in enumerate(segments):
        while (
            group_index < len(groups)
            and groups[group_index][0] < start
        ):
            closed = groups[group_index][1]
            active_groups.add(group_index)
            heapq.heappush(closing_groups, (closed, group_index))
            group_index += 1
        while closing_groups and closing_groups[0][0] <= start:
            _, group_id = heapq.heappop(closing_groups)
            active_groups.discard(group_id)
        ancestry = [
            group_id
            for group_id in active_groups
            if start < groups[group_id][1] and end <= groups[group_id][1]
        ]
        membership_count += len(ancestry)
        if membership_count > 20_000:
            return "[REDACTED]"
        segment_groups.append(ancestry)
        for group_id in ancestry:
            group_members.setdefault(group_id, []).append(segment_index)
    whole_redactions: set[int] = set()
    pending: list[int] = []
    pending_cursor = 0
    expanded_groups: set[int] = set()

    def add_redaction(index: int) -> None:
        if index in whole_redactions:
            return
        whole_redactions.add(index)
        pending.append(index)

    for index, (start, end) in enumerate(segments):
        segment = text[start:end]
        if _uses_password_stdin(
            segment, depth=depth + 1
        ) or _command_substitutions_use_stdin_credentials(
            segment, depth + 1
        ):
            add_redaction(index)

    while pending_cursor < len(pending):
        index = pending[pending_cursor]
        pending_cursor += 1
        for group_id in segment_groups[index]:
            if group_id in expanded_groups:
                continue
            expanded_groups.add(group_id)
            for member in group_members.get(group_id, ()):
                add_redaction(member)
        previous = index - 1
        current_start = segments[index][0]
        while (
            previous >= 0
            and _is_comment_only_segment(
                text[segments[previous][0] : segments[previous][1]]
            )
        ):
            previous -= 1
        if previous >= 0 and _is_pipeline_separator(
            text[segments[previous][1] : current_start]
        ):
            add_redaction(previous)

    pieces: list[str] = []
    cursor = 0
    changed = False
    for index, (start, end) in enumerate(segments):
        segment = text[start:end]
        if index in whole_redactions:
            redacted = _whole_segment_redaction(segment)
        else:
            redacted = _redact_command_segment(segment, depth + 1)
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


def _redact_decoded_url_credentials_segments(
    text: str, depth: int = 0
) -> str:
    if "://" not in text or "@" not in text:
        return text
    pieces: list[str] = []
    cursor = 0
    changed = False
    for segment_start, segment_end in _command_segments(text, depth + 1):
        segment = text[segment_start:segment_end]
        records = _shell_word_records(segment, depth + 1)
        if records is None:
            return "[REDACTED]"
        edits: list[tuple[int, int, str]] = []
        for start, end, decoded in records:
            redacted = _redact_url_credentials(decoded)
            if redacted == decoded:
                continue
            edits.append((start, end, shlex.quote(redacted)))
        if not edits:
            continue
        redacted_segment = _apply_text_edits(segment, edits)
        if redacted_segment is None:
            return "[REDACTED]"
        pieces.append(text[cursor:segment_start])
        pieces.append(redacted_segment)
        cursor = segment_end
        changed = True
    if not changed:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _redact_command_credentials_core(text: str, depth: int = 0) -> str:
    if depth >= MAX_SHELL_DEPTH:
        return "[REDACTED]"
    text = _redact_url_credentials(text)
    text = _redact_command_credentials_segments(text, depth)
    if text == "[REDACTED]":
        return text
    text = _redact_decoded_url_credentials_segments(text, depth)
    if text == "[REDACTED]":
        return text
    substituted = _redact_command_substitutions(text, depth + 1)
    if substituted == "[REDACTED]":
        return substituted
    if substituted == text:
        return text
    return _redact_command_credentials_segments(substituted, depth)


SHELL_ASSIGNMENT_SEGMENT = re.compile(
    r"^[ \t]*(?:(?:\$[ \t]+|>[ \t]+))?"
    r"(?:(?:export|readonly|declare|typeset|local|env)(?:[ \t]+|$)|"
    r"[A-Za-z_][A-Za-z0-9_]*\+?=)"
)
OPENSSL_ENV_VARIABLE_REFERENCE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])env:([A-Za-z_][A-Za-z0-9_]*)"
    r"(?![A-Za-z0-9_])"
)
SHELL_VARIABLE_PROBE_PREFIX = "LOGICAL_SHELL_VARIABLE_VALUE_SENTINEL"
SHELL_VARIABLE_PROBE_ATTEMPTS = 16
MAX_SHELL_VARIABLE_REFERENCES = 4096
MAX_SHELL_ASSIGNMENTS = 4096
SHELL_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
READ_ARGUMENT_OPTIONS = {"a", "d", "i", "n", "N", "p", "t", "u"}
READ_FLAG_OPTIONS = {"e", "r", "s"}
SHELL_DECLARATION_COMMANDS = {
    "export",
    "readonly",
    "declare",
    "typeset",
    "local",
}


@dataclass(frozen=True)
class _ShellVariableAssignment:
    name: str
    start: int
    end: int
    replacement: str
    literal_value: str
    nameref_target: Optional[str] = None


def _shell_read_targets(
    records: list[tuple[int, int, str]], command_index: int
) -> Optional[list[str]]:
    targets: list[str] = []
    index = command_index + 1
    while index < len(records):
        decoded = records[index][2]
        if decoded == "--":
            index += 1
            break
        if decoded == "-" or not decoded.startswith("-"):
            break
        if decoded.startswith("--"):
            return None
        offset = 1
        consumes_next = False
        while offset < len(decoded):
            option = decoded[offset]
            if option in READ_ARGUMENT_OPTIONS:
                if offset + 1 < len(decoded):
                    value = decoded[offset + 1 :]
                else:
                    if index + 1 >= len(records):
                        return None
                    value = records[index + 1][2]
                    consumes_next = True
                if option == "a":
                    if SHELL_IDENTIFIER.fullmatch(value) is None:
                        return None
                    targets.append(value)
                offset = len(decoded)
                break
            if option in READ_FLAG_OPTIONS:
                offset += 1
                continue
            return None
        index += 2 if consumes_next else 1
    while index < len(records):
        word = records[index][2]
        if SHELL_IDENTIFIER.fullmatch(word) is None:
            return None
        targets.append(word)
        index += 1
    if not targets:
        targets.append("REPLY")
    return targets


def _shell_here_string_operand_ranges(
    segment: str, depth: int = 0
) -> Optional[list[tuple[int, int]]]:
    if depth >= MAX_SHELL_DEPTH:
        return None
    ranges: list[tuple[int, int]] = []
    index = 0
    length = len(segment)
    while index < length and segment[index] in " \t":
        index += 1
    if (
        index + 1 < length
        and segment[index] in {"$", ">"}
        and segment[index + 1] in " \t"
    ):
        index += 1
    while index < length:
        while index < length and segment[index] in " \t":
            index += 1
        if index >= length:
            break
        if segment.startswith(("<(", ">("), index):
            end, complete = _consume_shell_argument_checked(
                segment, index, depth=depth + 1
            )
            if not complete or end <= index:
                return None
            index = end
            continue
        operator_start = index
        cursor = index
        if cursor < length and (segment[cursor].isdigit() or segment[cursor] == "*"):
            while cursor < length and segment[cursor].isdigit():
                cursor += 1
            if cursor < length and segment[cursor] == "*":
                cursor += 1
        operator = next(
            (
                item
                for item in REDIRECTION_OPERATORS
                if segment.startswith(item, cursor)
            ),
            None,
        )
        if operator is not None:
            if operator == "<<<":
                operand_start = cursor + len(operator)
                while (
                    operand_start < length
                    and segment[operand_start] in " \t"
                ):
                    operand_start += 1
                if (
                    operand_start >= length
                    or segment[operand_start] in ";&|<>()"
                ):
                    return None
                operand_end, complete = _consume_shell_argument_checked(
                    segment,
                    operand_start,
                    depth=depth + 1,
                )
                if not complete or operand_end <= operand_start:
                    return None
                ranges.append((operand_start, operand_end))
                index = operand_end
                continue
            redirection_end = _skip_redirection(
                segment, operator_start, depth + 1
            )
            if redirection_end is None:
                return None
            index = redirection_end
            continue
        if segment[index] in "|;(){}<>":
            index += 1
            continue
        end, complete = _consume_shell_argument_checked(
            segment, index, depth=depth + 1
        )
        if not complete or end <= index:
            return None
        index = end
    return ranges


def _shell_assignment_records(
    text: str, depth: int = 0
) -> Optional[list[_ShellVariableAssignment]]:
    assignments: list[_ShellVariableAssignment] = []
    segments = _command_segments(text, depth + 1)
    groups_by_open = {
        opened: (opened, closed)
        for opened, closed, _ in _shell_group_records(text, depth + 1)
    }
    skipped_until = -1
    for segment_start, segment_end in segments:
        if segment_start < skipped_until:
            continue
        segment = text[segment_start:segment_end]
        if "=" not in segment and re.search(
            r"(?<![A-Za-z0-9_])read(?![A-Za-z0-9_])", segment
        ) is None and not (
            re.search(r"(?<![A-Za-z0-9_])set(?![A-Za-z0-9_])", segment)
            and "--" in segment
        ):
            continue
        assignments_before_segment = len(assignments)
        records = _shell_word_records(segment, depth + 1)
        if records is None:
            return None
        words = [record[2] for record in records]
        consumed_assignments: set[int] = set()
        parse_failed = False

        def add_assignment(
            record_index: int, nameref: bool = False
        ) -> None:
            nonlocal parse_failed
            start, end, decoded = records[record_index]
            parts = _shell_assignment_parts(decoded)
            if parts is None:
                parse_failed = True
                return
            name, value, value_index = parts
            consumed_assignments.add(record_index)
            if not value:
                return
            nameref_target: Optional[str] = None
            if nameref:
                if SHELL_IDENTIFIER.fullmatch(value) is None:
                    parse_failed = True
                    return
                nameref_target = value
            raw = segment[start:end]
            span_start, span_end, replacement = (
                _redaction_span_for_word_value(
                    raw, value_index
                )
            )
            assignments.append(
                _ShellVariableAssignment(
                    name=name,
                    start=segment_start + start + span_start,
                    end=segment_start + start + span_end,
                    replacement=replacement,
                    literal_value=value,
                    nameref_target=nameref_target,
                )
            )

        def collect_assignments(index: int) -> int:
            while index < len(records) and _is_shell_assignment(
                records[index][2]
            ):
                add_assignment(index)
                index += 1
            return index

        index = collect_assignments(0)
        array_group = groups_by_open.get(segment_end)
        if index == len(records) and records and array_group is not None:
            parts = _shell_assignment_parts(records[-1][2])
            declaration_prefix = (
                len(records) == 1
                or (
                    index > 0
                    and _command_basename(records[0][2])
                    in {*SHELL_DECLARATION_COMMANDS, "export"}
                )
            )
            if parts is not None and not parts[1] and declaration_prefix:
                opened, closed = array_group
                if closed > opened:
                    literal_value = _decode_shell_word(
                        text[opened + 1 : closed]
                    )
                    if literal_value is None:
                        return None
                    assignments.append(
                        _ShellVariableAssignment(
                            name=parts[0],
                            start=opened,
                            end=closed + 1,
                            replacement="[REDACTED]",
                            literal_value=literal_value,
                        )
                    )
                    skipped_until = closed + 1
                    continue
        while index < len(words):
            if parse_failed:
                return None
            command = _command_basename(words[index])
            if command is None:
                break
            if command in SHELL_DECLARATION_COMMANDS:
                nameref = False
                index += 1
                while index < len(records):
                    word = records[index][2]
                    if word == "--":
                        index += 1
                        continue
                    if word.startswith(("-", "+")) and word != "-":
                        if command in {"declare", "typeset", "local"}:
                            if word.startswith("-") and "n" in word[1:]:
                                nameref = True
                            elif word.startswith("+") and "n" in word[1:]:
                                nameref = False
                        index += 1
                        continue
                    if _is_shell_assignment(word):
                        add_assignment(index, nameref)
                    index += 1
                break
            if command == "read":
                targets = _shell_read_targets(records, index)
                if targets is None:
                    return None
                operand_ranges = _shell_here_string_operand_ranges(
                    segment, depth + 1
                )
                if operand_ranges is None:
                    return None
                if (
                    len(targets) * max(1, len(operand_ranges))
                    > MAX_SHELL_ASSIGNMENTS
                ):
                    return None
                if not operand_ranges:
                    for target in targets:
                        assignments.append(
                            _ShellVariableAssignment(
                                name=target,
                                start=-1,
                                end=-1,
                                replacement="[REDACTED]",
                                literal_value="",
                            )
                        )
                for operand_start, operand_end in operand_ranges:
                    operand = segment[operand_start:operand_end]
                    literal_value = _decode_shell_word(operand)
                    if literal_value is None:
                        return None
                    for target in targets:
                        assignments.append(
                            _ShellVariableAssignment(
                                name=target,
                                start=segment_start + operand_start,
                                end=segment_start + operand_end,
                                replacement="[REDACTED]",
                                literal_value=literal_value,
                            )
                        )
                break
            if command == "set":
                separator = next(
                    (
                        candidate
                        for candidate in range(index + 1, len(words))
                        if words[candidate] == "--"
                    ),
                    None,
                )
                if separator is None:
                    break
                for position, operand_index in enumerate(
                    range(separator + 1, len(records)), start=1
                ):
                    start, end, decoded = records[operand_index]
                    assignments.append(
                        _ShellVariableAssignment(
                            name=str(position),
                            start=segment_start + start,
                            end=segment_start + end,
                            replacement="[REDACTED]",
                            literal_value=decoded,
                        )
                    )
                    consumed_assignments.add(operand_index)
                break
            if command not in SHELL_WRAPPER_NAMES:
                break
            next_index = _shell_wrapper_next_index(
                command, words, index + 1
            )
            if next_index is None or next_index >= len(words):
                return None
            index = collect_assignments(next_index)
        if parse_failed:
            return None
        if len(assignments) > assignments_before_segment and any(
            _is_shell_assignment(records[record_index][2])
            and record_index not in consumed_assignments
            for record_index in range(len(records))
        ):
            return None
    return assignments


def _probe_shell_variable_sentinel(
    text: str,
    text_digest: str,
    reserved: set[str],
    marker_index: int,
) -> Optional[str]:
    for attempt in range(SHELL_VARIABLE_PROBE_ATTEMPTS):
        candidate = (
            f"{SHELL_VARIABLE_PROBE_PREFIX}_{text_digest}_"
            f"{marker_index}_{attempt}"
        )
        if candidate not in text and candidate not in reserved:
            reserved.add(candidate)
            return candidate
    return None


def _is_shell_identifier_start(character: str) -> bool:
    return character == "_" or (
        "A" <= character <= "Z" or "a" <= character <= "z"
    )


def _is_shell_identifier_continue(character: str) -> bool:
    return _is_shell_identifier_start(character) or "0" <= character <= "9"


def _shell_variable_references(
    text: str,
) -> list[tuple[int, int, str, bool]]:
    references: list[tuple[int, int, str, bool]] = []
    brace_positions = [
        index for index, character in enumerate(text) if character == "}"
    ]
    length = len(text)
    index = 0
    while index < length:
        if text[index] != "$":
            index += 1
            continue
        start = index
        if index + 1 < length and text[index + 1] == "{":
            if index + 2 < length and text[index + 2] == "!":
                name_start = index + 3
                cursor = name_start
                if cursor < length and text[cursor].isdigit():
                    while cursor < length and text[cursor].isdigit():
                        cursor += 1
                    if cursor < length:
                        brace_index = bisect_left(brace_positions, cursor)
                        if brace_index < len(brace_positions):
                            close = brace_positions[brace_index]
                            references.append(
                                (
                                    start,
                                    close + 1,
                                    text[name_start:cursor],
                                    True,
                                )
                            )
                            index = cursor
                            continue
                if cursor < length and _is_shell_identifier_start(
                    text[cursor]
                ):
                    cursor += 1
                    while (
                        cursor < length
                        and _is_shell_identifier_continue(text[cursor])
                    ):
                        cursor += 1
                    if cursor < length:
                        brace_index = bisect_left(brace_positions, cursor)
                        if brace_index < len(brace_positions):
                            close = brace_positions[brace_index]
                            references.append(
                                (
                                    start,
                                    close + 1,
                                    text[name_start:cursor],
                                    True,
                                )
                            )
                            index = cursor
                            continue
            name_start = index + 2
            cursor = name_start
            if cursor < length and text[cursor].isdigit():
                while cursor < length and text[cursor].isdigit():
                    cursor += 1
                if cursor < length:
                    brace_index = bisect_left(brace_positions, cursor)
                    if brace_index < len(brace_positions):
                        close = brace_positions[brace_index]
                        references.append(
                            (
                                start,
                                close + 1,
                                text[name_start:cursor],
                                False,
                            )
                        )
                        index = cursor
                        continue
            if cursor < length and _is_shell_identifier_start(text[cursor]):
                cursor += 1
                while cursor < length and _is_shell_identifier_continue(
                    text[cursor]
                ):
                    cursor += 1
                if cursor < length:
                    brace_index = bisect_left(brace_positions, cursor)
                    if brace_index < len(brace_positions):
                        close = brace_positions[brace_index]
                        references.append(
                            (
                                start,
                                close + 1,
                                text[name_start:cursor],
                                False,
                            )
                        )
                        index = cursor
                        continue
            index = start + 1
            continue
        cursor = index + 1
        if cursor < length and text[cursor].isdigit():
            cursor += 1
            references.append(
                (start, cursor, text[index + 1 : cursor], False)
            )
            index = cursor
            continue
        if cursor < length and _is_shell_identifier_start(text[cursor]):
            cursor += 1
            while cursor < length and _is_shell_identifier_continue(
                text[cursor]
            ):
                cursor += 1
            references.append(
                (start, cursor, text[index + 1 : cursor], False)
            )
            index = cursor
            continue
        index = start + 1
    return references


def _redact_shell_variable_assignments(
    text: str, depth: int = 0
) -> str:
    assignments = _shell_assignment_records(text, depth + 1)
    if assignments is None:
        return "[REDACTED]"
    if not assignments:
        return text
    names = sorted({assignment.name for assignment in assignments})
    if len(names) > 128:
        return "[REDACTED]"
    reserved: set[str] = set()
    text_digest = hashlib.sha256(
        text.encode("utf-8", "surrogatepass")
    ).hexdigest()[:16]
    assignment_ranges = sorted(
        (assignment.start, assignment.end)
        for assignment in assignments
        if assignment.start >= 0
    )
    assignment_starts = [start for start, _ in assignment_ranges]
    name_set = set(names)
    references_by_name: dict[str, list[tuple[int, int]]] = {}
    indirect_reference_names: set[str] = set()
    for (
        reference_start,
        reference_end,
        source_name,
        is_indirect,
    ) in _shell_variable_references(text):
        if is_indirect:
            indirect_reference_names.add(source_name)
        if source_name in name_set:
            references_by_name.setdefault(source_name, []).append(
                (reference_start, reference_end)
            )
    folded_name_lookup: dict[str, list[str]] = {}
    for name in names:
        folded_name_lookup.setdefault(name.casefold(), []).append(name)
    env_references_by_name: dict[str, list[tuple[int, int]]] = {}
    for match in OPENSSL_ENV_VARIABLE_REFERENCE.finditer(text):
        for name in folded_name_lookup.get(
            match.group(1).casefold(), ()
        ):
            env_references_by_name.setdefault(name, []).append(
                (match.start(1), match.end(1))
            )
    reference_sentinels: list[tuple[str, str]] = []

    def inside_assignment(position: int) -> bool:
        index = bisect_right(assignment_starts, position) - 1
        return index >= 0 and position < assignment_ranges[index][1]

    probe_edits: list[tuple[int, int, str]] = []
    for name in names:
        for reference_start, reference_end in references_by_name.get(
            name, ()
        ):
            if inside_assignment(reference_start):
                continue
            if len(reference_sentinels) >= MAX_SHELL_VARIABLE_REFERENCES:
                return "[REDACTED]"
            sentinel = _probe_shell_variable_sentinel(
                text,
                text_digest,
                reserved,
                len(reference_sentinels),
            )
            if sentinel is None:
                return "[REDACTED]"
            probe_edits.append(
                (reference_start, reference_end, "$" + sentinel)
            )
            reference_sentinels.append((name, sentinel))
        for reference_start, reference_end in env_references_by_name.get(
            name, ()
        ):
            if inside_assignment(reference_start):
                continue
            if len(reference_sentinels) >= MAX_SHELL_VARIABLE_REFERENCES:
                return "[REDACTED]"
            sentinel = _probe_shell_variable_sentinel(
                text,
                text_digest,
                reserved,
                len(reference_sentinels),
            )
            if sentinel is None:
                return "[REDACTED]"
            probe_edits.append(
                (reference_start, reference_end, sentinel)
            )
            reference_sentinels.append((name, sentinel))
    transformed = _apply_text_edits(text, probe_edits)
    if transformed is None:
        return "[REDACTED]"
    probed = _redact_command_credentials_core(transformed, depth + 1)
    if probed == "[REDACTED]":
        sensitive_names = set(names)
    else:
        sensitive_names = {
            name
            for name, sentinel in reference_sentinels
            if sentinel not in probed
        }

    related_variables: dict[str, set[str]] = {}
    for assignment in assignments:
        target_name = assignment.name
        assigned_value = (
            text[assignment.start : assignment.end]
            if assignment.start >= 0
            else ""
        )
        references = _shell_variable_references(assigned_value)
        if SECRET_NAME_ONLY.fullmatch(target_name) is not None:
            sensitive_names.add(target_name)
            for _, _, source_name, _ in references:
                sensitive_names.add(source_name)
            for match in OPENSSL_ENV_VARIABLE_REFERENCE.finditer(
                assigned_value
            ):
                sensitive_names.add(match.group(1))
        for _, _, source_name, _ in references:
            related_variables.setdefault(source_name, set()).add(target_name)
            related_variables.setdefault(target_name, set()).add(source_name)
        if (
            target_name in indirect_reference_names
            and SHELL_IDENTIFIER.fullmatch(assignment.literal_value)
        ):
            source_name = assignment.literal_value
            related_variables.setdefault(source_name, set()).add(target_name)
            related_variables.setdefault(target_name, set()).add(source_name)
        if assignment.nameref_target is not None:
            source_name = assignment.nameref_target
            related_variables.setdefault(source_name, set()).add(target_name)
            related_variables.setdefault(target_name, set()).add(source_name)
        for match in OPENSSL_ENV_VARIABLE_REFERENCE.finditer(
            assigned_value
        ):
            source_name = match.group(1)
            related_variables.setdefault(source_name, set()).add(target_name)
            related_variables.setdefault(target_name, set()).add(source_name)
    pending = list(sensitive_names)
    while pending:
        variable_name = pending.pop()
        for related_name in related_variables.get(variable_name, ()):
            if related_name not in sensitive_names:
                sensitive_names.add(related_name)
                pending.append(related_name)

    edits_by_range: dict[tuple[int, int], str] = {}
    for assignment in assignments:
        if assignment.name not in sensitive_names:
            continue
        if assignment.start < 0:
            return "[REDACTED]"
        edits_by_range[(assignment.start, assignment.end)] = (
            assignment.replacement
        )
    edits = [
        (start, end, replacement)
        for (start, end), replacement in edits_by_range.items()
    ]
    redacted = _apply_text_edits(text, edits)
    return "[REDACTED]" if redacted is None else redacted


def _redact_command_credentials(text: str, depth: int = 0) -> str:
    if depth >= MAX_SHELL_DEPTH:
        return "[REDACTED]"
    redacted = _redact_shell_variable_assignments(text, depth)
    if redacted == "[REDACTED]":
        return redacted
    return _redact_command_credentials_core(redacted, depth)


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


class AnchoredReadUnsupportedError(RuntimeError):
    """Raised when the host cannot guarantee root-anchored no-follow reads."""


class RepositoryAccessError(RuntimeError):
    """Raised when the repository cannot be read completely and safely."""

    def __init__(self, message: str, error_number: Optional[int] = None):
        super().__init__(message)
        self.error_number = error_number


def _require_anchored_reads() -> None:
    if not _supports_anchored_reads():
        raise AnchoredReadUnsupportedError(
            "root-anchored no-follow file reads are unavailable on this "
            "platform; use the manual rubric in references/rubric.md"
        )


def _repository_access_error(action: str, error: OSError) -> RepositoryAccessError:
    detail = strip_control_characters(error.strerror or str(error))
    if error.filename:
        filename = sanitize_evidence(str(error.filename), 240)
        return RepositoryAccessError(
            f"{action} '{filename}': {detail}",
            error_number=error.errno,
        )
    return RepositoryAccessError(
        f"{action}: {detail}", error_number=error.errno
    )


def _is_transient_repository_error(error: OSError) -> bool:
    return error.errno in {errno.ENOENT, errno.ELOOP, errno.ENOTDIR}


def _open_anchored_directory(root: Path, parts: tuple[str, ...]) -> int:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = -1
    try:
        descriptor = os.open(root, flags)
    except OSError as error:
        raise _repository_access_error(
            "cannot open repository root", error
        ) from error
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISDIR(opened.st_mode):
            os.close(descriptor)
            raise RepositoryAccessError(
                "cannot open repository root: path is not a directory"
            )
    except RepositoryAccessError:
        raise
    except OSError as error:
        os.close(descriptor)
        raise _repository_access_error(
            "cannot inspect repository root", error
        ) from error

    for part in parts:
        try:
            next_descriptor = os.open(part, flags, dir_fd=descriptor)
        except OSError as error:
            os.close(descriptor)
            if _is_transient_repository_error(error):
                return -1
            raise _repository_access_error(
                "cannot open repository subdirectory", error
            ) from error
        os.close(descriptor)
        descriptor = next_descriptor
        try:
            opened = os.fstat(descriptor)
        except OSError as error:
            os.close(descriptor)
            raise _repository_access_error(
                "cannot inspect repository subdirectory", error
            ) from error
        if not stat.S_ISDIR(opened.st_mode):
            os.close(descriptor)
            return -1
    return descriptor


def _open_anchored_subdirectory(
    parent_descriptor: int, parts: tuple[str, ...]
) -> int:
    descriptor = parent_descriptor
    owns_descriptor = False
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    for part in parts:
        try:
            next_descriptor = os.open(
                part, flags, dir_fd=descriptor
            )
        except OSError as error:
            if owns_descriptor:
                os.close(descriptor)
            if _is_transient_repository_error(error):
                return -1
            raise _repository_access_error(
                "cannot open repository subdirectory", error
            ) from error
        if owns_descriptor:
            os.close(descriptor)
        descriptor = next_descriptor
        owns_descriptor = True
        try:
            opened = os.fstat(descriptor)
        except OSError as error:
            os.close(descriptor)
            raise _repository_access_error(
                "cannot inspect repository subdirectory", error
            ) from error
        if not stat.S_ISDIR(opened.st_mode):
            os.close(descriptor)
            return -1
    if not owns_descriptor:
        raise RepositoryAccessError(
            "cannot open repository subdirectory: invalid path"
        )
    return descriptor


def _walk_regular_files(root: Path, relative: Union[str, Path]) -> list[str]:
    if not _supports_anchored_reads():
        return []
    try:
        return _walk_regular_files_checked(root, relative)
    except RepositoryAccessError:
        return []


def _walk_regular_files_checked(
    root: Path, relative: Union[str, Path]
) -> list[str]:
    parts = _relative_parts(relative)
    if parts is None:
        return []
    _require_anchored_reads()
    descriptor = _open_anchored_directory(root, ())
    if descriptor < 0:
        return []
    try:
        prefix_identity = _anchored_prefix_identity(descriptor, parts)
        return _walk_regular_files_fd(
            descriptor,
            parts,
            strict=True,
            allow_missing_prefix=True,
            prefix_identity=prefix_identity,
        )
    finally:
        os.close(descriptor)


def _anchored_prefix_identity(
    root_descriptor: int, parts: tuple[str, ...]
) -> Optional[tuple[int, int]]:
    if not parts:
        return None
    if len(parts) == 1:
        parent_descriptor = root_descriptor
        close_parent = False
    else:
        parent_descriptor = _open_anchored_subdirectory(
            root_descriptor, parts[:-1]
        )
        close_parent = True
    if parent_descriptor < 0:
        return None
    try:
        try:
            info = os.stat(
                parts[-1],
                dir_fd=parent_descriptor,
                follow_symlinks=False,
            )
        except OSError as error:
            if _is_transient_repository_error(error):
                return None
            raise _repository_access_error(
                "cannot inspect repository subdirectory", error
            ) from error
        if not stat.S_ISDIR(info.st_mode):
            return None
        return info.st_dev, info.st_ino
    finally:
        if close_parent:
            os.close(parent_descriptor)


def _walk_regular_files_from_fd(
    root_descriptor: int,
    relative: Union[str, Path],
    checked: bool = False,
) -> list[str]:
    parts = _relative_parts(relative)
    if parts is None:
        return []

    def walk() -> list[str]:
        _require_anchored_reads()
        prefix_identity = (
            _anchored_prefix_identity(root_descriptor, parts)
            if checked
            else None
        )
        return _walk_regular_files_fd(
            root_descriptor,
            parts,
            strict=checked,
            allow_missing_prefix=checked,
            prefix_identity=prefix_identity,
        )

    if checked:
        return walk()
    try:
        return walk()
    except RepositoryAccessError:
        return []


class DiscoveredFiles(list[str]):
    def __init__(
        self,
        values: Iterable[str] = (),
        identities: Optional[dict[str, tuple[int, int]]] = None,
    ) -> None:
        super().__init__(values)
        self.identities = dict(identities or {})


def _walk_regular_files_fd(
    root_descriptor: int,
    prefix: tuple[str, ...],
    skip_dirs: bool = False,
    strict: bool = False,
    allow_missing_prefix: bool = False,
    prefix_identity: Optional[tuple[int, int]] = None,
) -> DiscoveredFiles:
    found = DiscoveredFiles()
    if prefix:
        first_descriptor = _open_anchored_subdirectory(
            root_descriptor, prefix
        )
        if first_descriptor < 0:
            if strict and not (
                allow_missing_prefix and prefix_identity is None
            ):
                raise RepositoryAccessError(
                    "cannot open repository subdirectory: path changed "
                    "or disappeared during collection"
                )
            return found
        owns_first = True
    else:
        first_descriptor = root_descriptor
        owns_first = False

    owned_descriptors = 1 if owns_first else 0
    live_descriptors: OrderedDict[int, list[object]] = OrderedDict()
    next_descriptor_id = 0
    reopen_components = 0
    # Each frame holds only a verified directory descriptor and the already
    # sorted entries from that directory. Deep traversal suspends the oldest
    # owned descriptors and reopens them from the locked root only if pending
    # siblings require the directory again.
    frames: list[
        list[
            Union[
                int,
                bool,
                tuple[str, ...],
                Optional[tuple[int, int]],
                Optional[list[tuple[bool, str, tuple[int, int]]]],
            ]
        ]
    ] = [
        [
            first_descriptor,
            owns_first,
            prefix,
            skip_dirs,
            prefix_identity,
            None,
            None,
        ]
    ]
    indices: list[int] = [0]

    def track_open_frame(frame: list[object]) -> None:
        nonlocal next_descriptor_id, owned_descriptors
        descriptor_id = next_descriptor_id
        next_descriptor_id += 1
        frame[6] = descriptor_id
        live_descriptors[descriptor_id] = frame
        owned_descriptors += 1

    if owns_first:
        owned_descriptors = 0
        track_open_frame(frames[0])

    def close_frame(frame: list[object]) -> None:
        nonlocal owned_descriptors
        descriptor = int(frame[0])
        if frame[1] and descriptor >= 0:
            os.close(descriptor)
            frame[0] = -1
            owned_descriptors -= 1
            descriptor_id = frame[6]
            if isinstance(descriptor_id, int):
                live_descriptors.pop(descriptor_id, None)
                frame[6] = None

    def reopen_frame(frame: list[object]) -> bool:
        nonlocal reopen_components
        reopened_prefix = tuple(frame[2])
        reopen_cost = len(reopened_prefix)
        if (
            reopen_components + reopen_cost
            > MAX_TRAVERSAL_REOPEN_COMPONENTS
        ):
            if strict:
                raise RepositoryAccessError(
                    "repository traversal reopening budget exceeded"
                )
            return False
        reopen_components += reopen_cost
        reopened = _open_anchored_subdirectory(
            root_descriptor, reopened_prefix
        )
        if reopened < 0:
            if strict:
                raise RepositoryAccessError(
                    "cannot open repository subdirectory: path changed "
                    "or disappeared during collection"
                )
            return False
        try:
            opened = os.fstat(reopened)
        except OSError as error:
            os.close(reopened)
            raise _repository_access_error(
                "cannot inspect repository directory", error
            ) from error
        expected = frame[4]
        if expected is not None and (
            opened.st_dev,
            opened.st_ino,
        ) != expected:
            os.close(reopened)
            if strict:
                raise RepositoryAccessError(
                    "repository directory changed during collection"
                )
            return False
        frame[0] = reopened
        frame[1] = True
        frame[4] = (opened.st_dev, opened.st_ino)
        frame[6] = None
        track_open_frame(frame)
        return True

    try:
        while frames:
            frame = frames[-1]
            current_prefix = frame[2]
            current_skip_dirs = bool(frame[3])
            expected = frame[4]
            entries = frame[5]
            index = indices[-1]
            if entries is not None and index >= len(entries):
                close_frame(frame)
                frames.pop()
                indices.pop()
                continue
            if int(frame[0]) < 0 and not reopen_frame(frame):
                frames.pop()
                indices.pop()
                continue
            current = int(frame[0])
            if entries is None:
                try:
                    opened = os.fstat(current)
                except OSError as error:
                    raise _repository_access_error(
                        "cannot inspect repository directory", error
                    ) from error
                if expected is not None and (
                    opened.st_dev,
                    opened.st_ino,
                ) != expected:
                    close_frame(frame)
                    frames.pop()
                    indices.pop()
                    if strict:
                        raise RepositoryAccessError(
                            "repository directory changed during collection"
                        )
                    continue
                if not stat.S_ISDIR(opened.st_mode):
                    close_frame(frame)
                    frames.pop()
                    indices.pop()
                    if strict:
                        raise RepositoryAccessError(
                            "cannot collect repository entries: path is not "
                            "a directory"
                        )
                    continue
                frame[4] = (opened.st_dev, opened.st_ino)
                try:
                    names = sorted(os.listdir(current))
                except OSError as error:
                    if (
                        not strict
                        and current_prefix
                        and _is_transient_repository_error(error)
                    ):
                        close_frame(frame)
                        frames.pop()
                        indices.pop()
                        continue
                    raise _repository_access_error(
                        "cannot list repository directory", error
                    ) from error

                file_entries: list[
                    tuple[bool, str, tuple[int, int]]
                ] = []
                directory_entries: list[
                    tuple[bool, str, tuple[int, int]]
                ] = []
                for name in names:
                    if current_skip_dirs and name in SKIP_DIRS:
                        continue
                    try:
                        info = os.stat(
                            name, dir_fd=current, follow_symlinks=False
                        )
                    except OSError as error:
                        if (
                            not strict
                            and _is_transient_repository_error(error)
                        ):
                            continue
                        raise _repository_access_error(
                            "cannot inspect repository entry", error
                        ) from error
                    if stat.S_ISDIR(info.st_mode):
                        directory_entries.append(
                            (False, name, (info.st_dev, info.st_ino))
                        )
                    elif stat.S_ISREG(info.st_mode):
                        file_entries.append(
                            (True, name, (info.st_dev, info.st_ino))
                        )
                collected = file_entries + directory_entries
                frame[5] = entries = collected

            assert isinstance(entries, list)
            if index >= len(entries):
                close_frame(frame)
                frames.pop()
                indices.pop()
                continue
            emit_file, name, child_identity = entries[index]
            indices[-1] = index + 1
            child = current_prefix + (name,)
            if emit_file:
                relative = "/".join(child)
                found.append(relative)
                found.identities[relative] = child_identity
                continue

            child_descriptor = _open_anchored_subdirectory(
                current, (name,)
            )
            if child_descriptor < 0:
                if strict:
                    raise RepositoryAccessError(
                        "cannot open repository subdirectory: path changed "
                        "or disappeared during collection"
                    )
                continue
            frames.append(
                [
                    child_descriptor,
                    True,
                    child,
                    current_skip_dirs,
                    child_identity,
                    None,
                    None,
                ]
            )
            indices.append(0)
            track_open_frame(frames[-1])
            if owned_descriptors > MAX_OPEN_TRAVERSAL_DESCRIPTORS:
                close_frame(next(iter(live_descriptors.values())))
    finally:
        for frame in reversed(frames):
            close_frame(frame)
    found.sort()
    return found


def _collect_files_from_fd(root_descriptor: int) -> DiscoveredFiles:
    _require_anchored_reads()
    return _walk_regular_files_fd(
        root_descriptor, (), skip_dirs=True, strict=True
    )


def _collect_files_checked(root: Path) -> list[str]:
    _require_anchored_reads()
    descriptor = _open_anchored_directory(root, ())
    try:
        return _collect_files_from_fd(descriptor)
    finally:
        os.close(descriptor)


def _read_text_from_fd_status_verified(
    root_descriptor: int,
    relative: Union[str, Path],
    limit: int = MAX_TEXT_BYTES,
    strict: bool = False,
    expected_identity: Optional[tuple[int, int]] = None,
) -> tuple[str, bool]:
    parts = _relative_parts(relative)
    if parts is None:
        if strict:
            raise RepositoryAccessError(
                "cannot read repository file: invalid relative path"
            )
        return "", False
    if parts[:-1]:
        parent_descriptor = _open_anchored_subdirectory(
            root_descriptor, parts[:-1]
        )
        close_parent = True
    else:
        parent_descriptor = root_descriptor
        close_parent = False
    if parent_descriptor < 0:
        if strict:
            raise RepositoryAccessError(
                "cannot open repository subdirectory: path changed or "
                "disappeared during the scan"
            )
        return "", False
    descriptor = -1
    chunks: list[bytes] = []
    try:
        try:
            before = os.stat(
                parts[-1],
                dir_fd=parent_descriptor,
                follow_symlinks=False,
            )
        except OSError as error:
            if strict:
                raise _repository_access_error(
                    "cannot inspect repository file", error
                ) from error
            return "", False
        if not stat.S_ISREG(before.st_mode):
            if strict:
                raise RepositoryAccessError(
                    "cannot read repository file: path is not a regular file"
                )
            return "", False
        if expected_identity is not None and (
            before.st_dev,
            before.st_ino,
        ) != expected_identity:
            if strict:
                raise RepositoryAccessError(
                    "repository file changed since discovery"
                )
            return "", False
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NONBLOCK", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        flags |= getattr(os, "O_CLOEXEC", 0)
        try:
            descriptor = os.open(parts[-1], flags, dir_fd=parent_descriptor)
            opened = os.fstat(descriptor)
        except OSError as error:
            if descriptor >= 0:
                os.close(descriptor)
                descriptor = -1
            if strict:
                raise _repository_access_error(
                    "cannot open repository file", error
                ) from error
            return "", False
        if not stat.S_ISREG(opened.st_mode):
            if strict:
                raise RepositoryAccessError(
                    "cannot read repository file: path is not a regular file"
                )
            return "", False
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            if strict:
                raise RepositoryAccessError(
                    "repository file changed while it was being read"
                )
            return "", False
        byte_limit = max(0, limit)
        remaining = byte_limit + 1
        while remaining:
            try:
                chunk = os.read(descriptor, min(65_536, remaining))
            except OSError as error:
                if strict:
                    raise _repository_access_error(
                        "cannot read repository file", error
                    ) from error
                return "", False
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if close_parent:
            os.close(parent_descriptor)
    data = b"".join(chunks)
    truncated = len(data) > byte_limit
    if truncated:
        data = data[:byte_limit]
    return (
        data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n"),
        truncated,
    )


def _read_text_from_fd_status(
    root_descriptor: int,
    relative: Union[str, Path],
    limit: int = MAX_TEXT_BYTES,
    strict: bool = False,
) -> tuple[str, bool]:
    return _read_text_from_fd_status_verified(
        root_descriptor,
        relative,
        limit=limit,
        strict=strict,
    )


def _read_text_from_fd(
    root_descriptor: int,
    relative: Union[str, Path],
    limit: int = MAX_TEXT_BYTES,
    strict: bool = False,
) -> str:
    return _read_text_from_fd_status(
        root_descriptor, relative, limit=limit, strict=strict
    )[0]


def _read_text_mode(
    root: Path,
    relative: Union[str, Path],
    limit: int = MAX_TEXT_BYTES,
    strict: bool = False,
) -> str:
    parts = _relative_parts(relative)
    if parts is None:
        if strict:
            raise RepositoryAccessError(
                "cannot read repository file: invalid relative path"
            )
        return ""
    if not _supports_anchored_reads():
        if strict:
            _require_anchored_reads()
        return ""
    root_descriptor = _open_anchored_directory(root, ())
    try:
        return _read_text_from_fd(
            root_descriptor, relative, limit=limit, strict=strict
        )
    finally:
        os.close(root_descriptor)


def _read_text_checked(
    root: Path, relative: Union[str, Path], limit: int = MAX_TEXT_BYTES
) -> str:
    return _read_text_mode(root, relative, limit, strict=True)


def read_text(
    root: Path, relative: Union[str, Path], limit: int = MAX_TEXT_BYTES
) -> str:
    try:
        return _read_text_mode(root, relative, limit, strict=False)
    except RepositoryAccessError:
        return ""


def strip_control_characters(value: object) -> str:
    return CONTROL_CHARACTERS.sub(" ", str(value))


def sanitize_evidence(text: object, limit: int = 140) -> str:
    # Evidence also includes repository paths, scan targets, and OSError text.
    # Those untrusted values can contain shell-shaped credentials, so redaction
    # must understand command syntax even though README command text is not
    # emitted directly.
    value = "\n".join(_shell_continuation_lines(str(text)))
    value = CONTROL_CHARACTERS_PRESERVING_NEWLINES.sub(" ", value)
    try:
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
    if not _supports_anchored_reads():
        return []
    try:
        return _collect_files_checked(root)
    except RepositoryAccessError:
        return []


def lname(path: str) -> str:
    return path.rsplit("/", 1)[-1].lower()


def is_project_license_file(path: str) -> bool:
    if "/" in path:
        return False
    name = lname(path)
    prefix = next(
        (
            candidate
            for candidate in ("license", "licence", "unlicense", "copying")
            if name.startswith(candidate)
        ),
        None,
    )
    if prefix is None:
        return False
    suffix = name[len(prefix) :]
    if suffix and suffix[0] not in "-_.":
        return False
    extension = posixpath.splitext(name)[1]
    if extension not in {
        "",
        ".md",
        ".markdown",
        ".rst",
        ".txt",
        ".adoc",
        ".asciidoc",
        ".org",
        ".lesser",
    }:
        return False
    return not re.search(r"(?:^|[._-])third[._-]?party(?:[._-]|$)", name)


def is_support_policy_path(path: str) -> bool:
    parts = [part.lower() for part in path.split("/")]
    name = parts[-1]
    if not re.match(r"^(?:security|support)(?:$|[-._])", name):
        return False
    _, extension = posixpath.splitext(name)
    if extension not in {
        "",
        ".adoc",
        ".asciidoc",
        ".md",
        ".markdown",
        ".org",
        ".rst",
        ".txt",
    }:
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


def is_contributing_file(path: str) -> bool:
    parts = path.lower().split("/")
    if not parts or not parts[-1].startswith("contributing"):
        return False
    _, extension = posixpath.splitext(parts[-1])
    if extension not in {
        "",
        ".adoc",
        ".asciidoc",
        ".md",
        ".markdown",
        ".org",
        ".rst",
        ".txt",
    }:
        return False
    return len(parts) == 1 or (
        len(parts) == 2 and parts[0] in {".github", "docs"}
    )


def is_release_evidence_file(path: str) -> bool:
    parts = path.lower().split("/")
    if len(parts) > 1 and not (
        len(parts) == 2 and parts[0] in {"doc", "docs"}
    ):
        return False
    name = lname(path)
    stem, extension = posixpath.splitext(name)
    normalized_stem = re.sub(r"[-_. ]+", "-", stem)
    if not normalized_stem.startswith(
        (
            "changelog-",
            "change-log-",
            "changes-",
            "history-",
            "news-",
            "release-",
        )
    ) and normalized_stem not in {
        "changelog",
        "change-log",
        "changes",
        "history",
        "news",
        "release",
        "releases",
    }:
        return False
    return extension in {
        "",
        ".adoc",
        ".asciidoc",
        ".md",
        ".markdown",
        ".org",
        ".rst",
        ".txt",
    }


TEST_CONTENT = re.compile(
    r"""(?ix)(?:
        (?:^|\s)(?:async[ \t]+)?def[ \t]+test[_A-Za-z0-9]*[ \t]*\(
        |
        (?:^|\s)def[ \t]+test[_A-Za-z0-9]*[ \t]*(?:\r?\n|$)
        |
        \b(?:void|fun|function)[ \t]+test[_A-Za-z0-9]*[ \t]*\(
        |
        @(?:Test|ParameterizedTest|TestMethod)\b
        |
        \#\[test\]
        |
        \[(?:Fact|Theory|TestMethod|Test)\]
        |
        (?<![.])\b(?:describe|it|test)[ \t]*\(
        |
        \b(?:assert[A-Za-z_]*|expect)[ \t]*\(
        |
        (?:^|\s)func[ \t]+Test[A-Za-z0-9_]*[ \t]*\(
    )"""
)
JAVASCRIPT_TEST_STRUCTURE = re.compile(
    r"(?<![.\w$])(?:describe|it|test)(?![\w$])"
)
JAVASCRIPT_FUNCTION_KEYWORD = re.compile(r"\bfunction[ \t]*$")
JAVASCRIPT_FUNCTION_KEYWORD_START = re.compile(
    r"(?<![A-Za-z0-9_$.])function(?![A-Za-z0-9_$])"
)
JAVASCRIPT_CONTROL_KEYWORDS = {
    "catch",
    "for",
    "if",
    "switch",
    "while",
    "with",
}
JAVASCRIPT_TEST_ASSERTION = re.compile(
    r"""(?<![.\w$])\b(?:assert[A-Za-z0-9_]*|expect)[ \t]*\("""
)
PYTHON_TEST_CONTENT = re.compile(
    r"""(?ix)(?:
        (?:^|\s)(?:async[ \t]+)?def[ \t]+test[_A-Za-z0-9]*[ \t]*\(
    )"""
)
RUST_TEST_CONTENT = re.compile(
    r"""\#\[[ \t\r\n]*
        (?:(?:[A-Za-z_][A-Za-z0-9_]*[ \t\r\n]*::[ \t\r\n]*)*)
        test(?:[ \t\r\n]*\([^\[\]]*\))?
        [ \t\r\n]*\]""",
    re.DOTALL | re.VERBOSE,
)
GO_TEST_CONTENT = re.compile(
    r"""(?mx)^[ \t]*func[ \t]+Test(?:[A-Z0-9_][A-Za-z0-9_]*)?[ \t]*\([ \t]*
        (?:[A-Za-z_][A-Za-z0-9_]*[ \t]+)?\*testing\.T[ \t]*\)
    """
)
POWERSHELL_TEST_CONTENT = re.compile(
    r"(?im)(?:^|[;{}\r\n])[ \t]*((?:Describe|Context|It)\b)(?=[ \t]*\{)"
)
POWERSHELL_FUNCTION_KEYWORD = re.compile(
    r"(?i)(?<![A-Za-z0-9_.])function(?![A-Za-z0-9_])"
)


def _matching_parentheses(text: str) -> dict[int, int]:
    matching: dict[int, int] = {}
    stack: list[int] = []
    for index, character in enumerate(text):
        if character == "(":
            stack.append(index)
        elif character == ")" and stack:
            matching[stack.pop()] = index
    return matching


def _javascript_scope_opening_braces(
    visible_code: str, matching_parens: dict[int, int]
) -> set[int]:
    scopes: set[int] = set()
    length = len(visible_code)

    def skip_whitespace(cursor: int, limit: int = length) -> int:
        while cursor < limit and visible_code[cursor] in " \t\r\n":
            cursor += 1
        return cursor

    next_body_delimiter = array("i", [length]) * (length + 1)
    nearest = length
    for index in range(length - 1, -1, -1):
        if visible_code[index] in "{;":
            nearest = index
        next_body_delimiter[index] = nearest

    function_keywords = list(
        JAVASCRIPT_FUNCTION_KEYWORD_START.finditer(visible_code)
    )
    keyword_starts = {match.start() for match in function_keywords}
    next_keyword_start = array("i", [length]) * (length + 1)
    nearest_keyword = length
    for index in range(length - 1, -1, -1):
        if index in keyword_starts:
            nearest_keyword = index
        next_keyword_start[index] = nearest_keyword

    type_prefix_tokens = {
        "asserts",
        "extends",
        "infer",
        "is",
        "keyof",
        "readonly",
        "typeof",
    }

    def identifier_character(character: str) -> bool:
        return character.isalnum() or character in "_$"

    def matching_angle_end(opening: int, limit: int) -> Optional[int]:
        depth = 0
        cursor = opening
        while cursor < limit:
            character = visible_code[cursor]
            if character == "<":
                depth += 1
            elif (
                character == ">"
                and (cursor == opening or visible_code[cursor - 1] != "=")
            ):
                depth -= 1
                if depth == 0:
                    return cursor
            cursor += 1
        return None

    def body_after_parameters(closing: int, limit: int) -> Optional[int]:
        cursor = skip_whitespace(closing + 1, limit)
        if cursor >= limit:
            return None
        if visible_code[cursor] == "{":
            return cursor
        if visible_code[cursor] != ":":
            return None
        cursor = skip_whitespace(cursor + 1, limit)
        type_brace_depth = 0
        bracket_depth = 0
        angle_depth = 0
        last_significant = ":"
        while cursor < limit:
            character = visible_code[cursor]
            if character in " \t\r\n":
                cursor += 1
                continue
            if character == "(":
                closing_paren = matching_parens.get(cursor)
                if closing_paren is None or closing_paren >= limit:
                    return None
                cursor = closing_paren + 1
                last_significant = ")"
                continue
            if character == "<":
                angle_depth += 1
                last_significant = "<"
                cursor += 1
                continue
            if character == ">" and not (
                cursor > 0 and visible_code[cursor - 1] == "="
            ):
                if angle_depth:
                    angle_depth -= 1
                last_significant = ">"
                cursor += 1
                continue
            if character == "[":
                bracket_depth += 1
                last_significant = "["
                cursor += 1
                continue
            if character == "]" and bracket_depth:
                bracket_depth -= 1
                last_significant = "]"
                cursor += 1
                continue
            if character == "=" and visible_code.startswith("=>", cursor):
                cursor += 2
                last_significant = "="
                continue
            if character == "{":
                if (
                    type_brace_depth
                    or bracket_depth
                    or angle_depth
                    or last_significant in ":|&=<,?"
                    or last_significant in type_prefix_tokens
                ):
                    type_brace_depth += 1
                    last_significant = "{"
                else:
                    return cursor
                cursor += 1
                continue
            if character == "}":
                if not type_brace_depth:
                    return None
                type_brace_depth -= 1
                last_significant = "type"
                cursor += 1
                continue
            if character == ";" and not (
                type_brace_depth or bracket_depth or angle_depth
            ):
                return None
            if identifier_character(character):
                end = cursor + 1
                while (
                    end < limit
                    and identifier_character(visible_code[end])
                ):
                    end += 1
                word = visible_code[cursor:end]
                last_significant = (
                    word if word in type_prefix_tokens else "type"
                )
                cursor = end
                continue
            last_significant = character
            cursor += 1
        return None

    for match in function_keywords:
        prefix_limit = next_keyword_start[match.end()]
        cursor = skip_whitespace(match.end(), prefix_limit)
        if cursor < prefix_limit and visible_code[cursor] == "*":
            cursor = skip_whitespace(cursor + 1, prefix_limit)
        if (
            cursor < prefix_limit
            and (
                visible_code[cursor].isalpha()
                or visible_code[cursor] in "_$"
            )
        ):
            cursor += 1
            while (
                cursor < prefix_limit
                and identifier_character(visible_code[cursor])
            ):
                cursor += 1
            cursor = skip_whitespace(cursor, prefix_limit)
        if cursor < prefix_limit and visible_code[cursor] == "<":
            angle_end = matching_angle_end(cursor, prefix_limit)
            if angle_end is None:
                continue
            cursor = skip_whitespace(angle_end + 1, prefix_limit)
        if cursor >= prefix_limit or visible_code[cursor] != "(":
            continue
        closing = matching_parens.get(cursor)
        if closing is None:
            continue
        body = body_after_parameters(
            closing, next_keyword_start[closing + 1]
        )
        if body is not None:
            scopes.add(body)

    for opening, closing in matching_parens.items():
        cursor = skip_whitespace(closing + 1)
        if cursor < length and visible_code[cursor] == "{":
            body = cursor
        elif cursor < length and visible_code[cursor] == ":":
            delimiter = next_body_delimiter[cursor + 1]
            if (
                delimiter < length
                and visible_code[delimiter] == "{"
            ):
                body = delimiter
            else:
                continue
        else:
            continue
        name_cursor = opening - 1
        while name_cursor >= 0 and visible_code[name_cursor] in " \t\r\n":
            name_cursor -= 1
        if name_cursor < 0:
            continue
        if visible_code[name_cursor] == "]":
            scopes.add(body)
            continue
        name_end = name_cursor + 1
        while name_cursor >= 0 and (
            visible_code[name_cursor].isalnum()
            or visible_code[name_cursor] in "_$"
        ):
            name_cursor -= 1
        name = visible_code[name_cursor + 1 : name_end]
        if not name or name in JAVASCRIPT_CONTROL_KEYWORDS:
            continue
        if name == "await":
            before = name_cursor
            while before >= 0 and visible_code[before] in " \t\r\n":
                before -= 1
            keyword_end = before + 1
            while before >= 0 and (
                visible_code[before].isalnum()
                or visible_code[before] in "_$"
            ):
                before -= 1
            if visible_code[before + 1 : keyword_end] in (
                JAVASCRIPT_CONTROL_KEYWORDS
            ):
                continue
        scopes.add(body)
    return scopes


def _powershell_has_pester_tests(visible_code: str) -> bool:
    matches = list(POWERSHELL_TEST_CONTENT.finditer(visible_code))
    if not matches:
        return False
    function_matches = list(
        POWERSHELL_FUNCTION_KEYWORD.finditer(visible_code)
    )
    function_index = 0
    pending_function = False
    function_has_params = False
    function_param_depth = -1
    paren_depth = 0
    stack: list[bool] = []
    active_function_scopes = 0
    match_index = 0
    for index, character in enumerate(visible_code):
        if (
            function_index < len(function_matches)
            and index == function_matches[function_index].start()
        ):
            pending_function = True
            function_has_params = False
            function_param_depth = -1
            function_index += 1
        if (
            match_index < len(matches)
            and index == matches[match_index].start(1)
        ):
            if active_function_scopes == 0:
                return True
            match_index += 1
        if (
            character == ";"
            and pending_function
            and (
                not function_has_params
                or paren_depth < function_param_depth
            )
        ):
            pending_function = False
        elif character == "(":
            if pending_function and not function_has_params:
                function_has_params = True
                function_param_depth = paren_depth + 1
            paren_depth += 1
        elif character == ")" and paren_depth:
            paren_depth -= 1
        if character == "{":
            is_function = pending_function and (
                not function_has_params
                or paren_depth < function_param_depth
            )
            if is_function:
                pending_function = False
            stack.append(is_function)
            if is_function:
                active_function_scopes += 1
        elif character == "}" and stack:
            if stack.pop():
                active_function_scopes -= 1
    return False


def _javascript_has_runner_call(
    visible_code: str,
    matching_parens: Optional[dict[int, int]] = None,
) -> bool:
    if matching_parens is None:
        matching_parens = _matching_parentheses(visible_code)

    length = len(visible_code)
    function_braces = _javascript_scope_opening_braces(
        visible_code, matching_parens
    )
    next_delimiter = array("i", [length]) * (length + 1)
    nearest_delimiter = length
    for index in range(length - 1, -1, -1):
        if visible_code[index] in "\r\n;{":
            nearest_delimiter = index
        next_delimiter[index] = nearest_delimiter

    def skip_whitespace(cursor: int) -> int:
        while cursor < length and visible_code[cursor] in " \t\r\n":
            cursor += 1
        return cursor

    def actual_call(name_end: int) -> bool:
        cursor = skip_whitespace(name_end)
        if cursor < length and visible_code[cursor] == ".":
            cursor = skip_whitespace(cursor + 1)
            modifier_start = cursor
            while cursor < length and (
                visible_code[cursor] == "_"
                or visible_code[cursor] == "$"
                or visible_code[cursor].isalnum()
            ):
                cursor += 1
            modifier = visible_code[modifier_start:cursor]
            cursor = skip_whitespace(cursor)
            if modifier == "only":
                if cursor >= length or visible_code[cursor] != "(":
                    return False
                closing = matching_parens.get(cursor)
                if closing is None:
                    return False
            elif modifier == "each":
                if cursor >= length or visible_code[cursor] != "(":
                    return False
                builder_closing = matching_parens.get(cursor)
                if builder_closing is None:
                    return False
                cursor = skip_whitespace(builder_closing + 1)
                if cursor >= length or visible_code[cursor] != "(":
                    return False
                closing = matching_parens.get(cursor)
                if closing is None:
                    return False
            else:
                return False
        else:
            if cursor >= length or visible_code[cursor] != "(":
                return False
            closing = matching_parens.get(cursor)
            if closing is None:
                return False

        cursor = skip_whitespace(closing + 1)
        if cursor < length and visible_code[cursor] == "{":
            return False
        if cursor < length and visible_code[cursor] == ":":
            cursor = skip_whitespace(cursor + 1)
            value_start = cursor
            delimiter = next_delimiter[cursor]
            if (
                delimiter < length
                and visible_code[delimiter] in "{;"
            ):
                return False
        return True

    brace_depth = 0
    paren_depth = 0
    bracket_depth = 0
    function_blocks: list[bool] = []
    active_function_blocks = 0
    concise_arrows: list[tuple[int, int, int]] = []
    block_arrows: list[tuple[int, int, int]] = []
    candidates = JAVASCRIPT_TEST_STRUCTURE.finditer(visible_code)
    candidate = next(candidates, None)
    index = 0
    while index < length:
        if candidate is not None and candidate.start() == index:
            if active_function_blocks == 0 and not concise_arrows:
                prefix = visible_code[max(0, index - 32) : index]
                if (
                    JAVASCRIPT_FUNCTION_KEYWORD.search(prefix) is None
                    and actual_call(candidate.end())
                ):
                    return True
            candidate = next(candidates, None)

        character = visible_code[index]
        if character == "=" and visible_code.startswith("=>", index):
            depths = (brace_depth, paren_depth, bracket_depth)
            lookahead = index + 2
            while (
                lookahead < length
                and visible_code[lookahead] in " \t\r\n"
            ):
                lookahead += 1
            if (
                lookahead < length
                and visible_code[lookahead] == "{"
            ):
                block_arrows.append(depths)
            else:
                concise_arrows.append(depths)
            index += 2
            continue
        if character == "{":
            depths = (brace_depth, paren_depth, bracket_depth)
            is_arrow = False
            while block_arrows and block_arrows[-1] == depths:
                block_arrows.pop()
                is_arrow = True
            is_function = is_arrow or index in function_braces
            function_blocks.append(is_function)
            if is_function:
                active_function_blocks += 1
            brace_depth += 1
        elif character == "}":
            brace_depth = max(0, brace_depth - 1)
            if function_blocks and function_blocks.pop():
                active_function_blocks -= 1
            while (
                concise_arrows
                and concise_arrows[-1][0] > brace_depth
            ):
                concise_arrows.pop()
            while (
                block_arrows
                and block_arrows[-1][0] > brace_depth
            ):
                block_arrows.pop()
        elif character == "(":
            paren_depth += 1
        elif character == ")":
            paren_depth = max(0, paren_depth - 1)
            while (
                concise_arrows
                and concise_arrows[-1][1] > paren_depth
            ):
                concise_arrows.pop()
        elif character == "[":
            bracket_depth += 1
        elif character == "]":
            bracket_depth = max(0, bracket_depth - 1)
            while (
                concise_arrows
                and concise_arrows[-1][2] > bracket_depth
            ):
                concise_arrows.pop()
        elif character in ";,":
            current = (brace_depth, paren_depth, bracket_depth)
            while (
                concise_arrows
                and concise_arrows[-1] == current
            ):
                concise_arrows.pop()
        index += 1
    return False


def _javascript_has_test_content(visible_code: str) -> bool:
    matching_parens = _matching_parentheses(visible_code)
    if _javascript_has_runner_call(visible_code, matching_parens):
        return True
    candidates = list(JAVASCRIPT_TEST_ASSERTION.finditer(visible_code))
    if not candidates:
        return False
    brace_depth = 0
    paren_depth = 0
    bracket_depth = 0
    arrow_depths: list[tuple[int, int, int]] = []
    arrow_waiting: list[tuple[int, int, int]] = []
    candidate_index = 0
    index = 0
    length = len(visible_code)
    while index < length and candidate_index < len(candidates):
        candidate = candidates[candidate_index]
        if index == candidate.start():
            if (
                brace_depth == 0
                and not arrow_depths
                and matching_parens.get(candidate.end() - 1) is not None
                and re.search(
                    r"\bfunction[ \t]*$",
                    visible_code[max(0, index - 32) : index],
                )
                is None
            ):
                return True
            candidate_index += 1
        character = visible_code[index]
        if character in "\"'`":
            quote = character
            index += 1
            while index < length:
                if visible_code[index] == "\\":
                    index += 2
                    continue
                if visible_code[index] == quote:
                    index += 1
                    break
                index += 1
            continue
        if character == "=" and visible_code.startswith("=>", index):
            depths = (brace_depth, paren_depth, bracket_depth)
            lookahead = index + 2
            while lookahead < length and visible_code[lookahead].isspace():
                lookahead += 1
            if lookahead < length and visible_code[lookahead] == "{":
                arrow_waiting.append(depths)
            else:
                arrow_depths.append(depths)
            index += 2
            continue
        if character == "{":
            depths = (brace_depth, paren_depth, bracket_depth)
            if arrow_waiting and arrow_waiting[-1] == depths:
                arrow_waiting.pop()
            brace_depth += 1
            while arrow_depths and arrow_depths[-1][0] < brace_depth:
                arrow_depths.pop()
        elif character == "}":
            brace_depth = max(0, brace_depth - 1)
            while arrow_depths and arrow_depths[-1][0] > brace_depth:
                arrow_depths.pop()
            while arrow_waiting and arrow_waiting[-1][0] > brace_depth:
                arrow_waiting.pop()
        elif character == "(":
            paren_depth += 1
        elif character == ")":
            paren_depth = max(0, paren_depth - 1)
            while arrow_depths and arrow_depths[-1][1] > paren_depth:
                arrow_depths.pop()
        elif character == "[":
            bracket_depth += 1
        elif character == "]":
            bracket_depth = max(0, bracket_depth - 1)
            while arrow_depths and arrow_depths[-1][2] > bracket_depth:
                arrow_depths.pop()
        elif character == ";":
            current = (brace_depth, paren_depth, bracket_depth)
            while arrow_depths and arrow_depths[-1] == current:
                arrow_depths.pop()
        index += 1
    return False


def _python_has_test_content(
    content: str,
    *,
    pytest_discovery: bool = True,
    unittest_discovery: bool = True,
) -> bool:
    try:
        tree = ast.parse(content)
    except (
        SyntaxError,
        ValueError,
        TypeError,
        MemoryError,
        RecursionError,
    ):
        return False
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if pytest_discovery and node.name.startswith("test_"):
                return True
    testcase_aliases: set[str] = set()
    unittest_modules: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "unittest":
                    unittest_modules.add(alias.asname or "unittest")
        elif isinstance(node, ast.ImportFrom) and node.module in {
            "unittest",
            "unittest.case",
        }:
            for alias in node.names:
                if alias.name == "TestCase":
                    testcase_aliases.add(alias.asname or alias.name)
    classes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.ClassDef)
    }

    children: dict[str, list[str]] = {}
    testcase_roots: set[str] = set()
    pytest_method_roots: set[str] = set()
    unittest_method_roots: set[str] = set()
    for name, node in classes.items():
        own_methods = [
            statement.name
            for statement in node.body
            if isinstance(
                statement, (ast.FunctionDef, ast.AsyncFunctionDef)
            )
        ]
        if any(method.startswith("test_") for method in own_methods):
            pytest_method_roots.add(name)
        if any(method.startswith("test") for method in own_methods):
            unittest_method_roots.add(name)
        for base in node.bases:
            if isinstance(base, ast.Name):
                if base.id in testcase_aliases:
                    testcase_roots.add(name)
                parent = classes.get(base.id)
                if parent is not None:
                    children.setdefault(base.id, []).append(name)
            elif (
                isinstance(base, ast.Attribute)
                and base.attr == "TestCase"
                and isinstance(base.value, ast.Name)
                and base.value.id in unittest_modules
            ):
                testcase_roots.add(name)

    def descendants(roots: set[str]) -> set[str]:
        reached = set(roots)
        pending = list(roots)
        while pending:
            current = pending.pop()
            for child in children.get(current, ()):
                if child not in reached:
                    reached.add(child)
                    pending.append(child)
        return reached

    testcase_classes = descendants(testcase_roots)
    pytest_method_classes = descendants(pytest_method_roots)
    unittest_method_classes = descendants(unittest_method_roots)
    for name, node in classes.items():
        if name in testcase_classes and name in unittest_method_classes:
            return True
        if (
            pytest_discovery
            and node.name.startswith("Test")
            and name in pytest_method_classes
        ):
            return True
    return False


def _mask_source_chunk(chunk: str) -> str:
    return re.sub(r"[^\r\n]", " ", chunk)


def _python_without_comments_and_strings(content: str) -> str:
    hidden_types = {tokenize.COMMENT, tokenize.STRING}
    for name in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END"):
        value = getattr(tokenize, name, None)
        if isinstance(value, int):
            hidden_types.add(value)
    spans: list[tuple[tuple[int, int], tuple[int, int]]] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(content).readline):
            if token.type in hidden_types:
                spans.append((token.start, token.end))
    except (IndentationError, SyntaxError, tokenize.TokenError):
        return ""
    if not spans:
        return content
    line_offsets = [0]
    line_offsets.extend(
        index + 1 for index, character in enumerate(content) if character == "\n"
    )
    absolute: list[tuple[int, int]] = []
    for (start_row, start_col), (end_row, end_col) in spans:
        if (
            start_row <= 0
            or end_row <= 0
            or start_row > len(line_offsets)
            or end_row > len(line_offsets)
        ):
            continue
        start = line_offsets[start_row - 1] + start_col
        end = line_offsets[end_row - 1] + end_col
        absolute.append((max(0, start), min(len(content), end)))
    pieces: list[str] = []
    cursor = 0
    for start, end in sorted(absolute):
        if end <= cursor or start >= len(content):
            continue
        start = max(start, cursor)
        pieces.append(content[cursor:start])
        pieces.append(_mask_source_chunk(content[start:end]))
        cursor = end
    if not pieces:
        return content
    pieces.append(content[cursor:])
    return "".join(pieces)


def _quoted_source_end(
    text: str,
    index: int,
    quote: str,
    *,
    escape: Optional[str] = "\\",
    doubled: bool = False,
    multiline: bool = True,
) -> int:
    cursor = index + 1
    while cursor < len(text):
        character = text[cursor]
        if escape is not None and character == escape:
            if cursor + 1 >= len(text):
                return len(text)
            cursor += 2
            continue
        if character == quote:
            if doubled and cursor + 1 < len(text) and text[cursor + 1] == quote:
                cursor += 2
                continue
            return cursor + 1
        if character in "\r\n" and not multiline:
            return cursor
        cursor += 1
    return len(text)


def _rust_raw_string_end(text: str, index: int) -> Optional[int]:
    cursor = index
    if cursor < len(text) and text[cursor] == "b":
        cursor += 1
    if cursor >= len(text) or text[cursor] != "r":
        return None
    cursor += 1
    hashes = 0
    while cursor < len(text) and text[cursor] == "#":
        hashes += 1
        cursor += 1
    if cursor >= len(text) or text[cursor] != '"':
        return None
    closing = '"' + ("#" * hashes)
    end = text.find(closing, cursor + 1)
    return len(text) if end < 0 else end + len(closing)


def _cpp_raw_string_end(text: str, index: int) -> Optional[int]:
    if not text.startswith('R"', index):
        return None
    delimiter_start = index + 2
    delimiter_end = text.find(
        "(", delimiter_start, min(len(text), delimiter_start + 17)
    )
    if delimiter_end < 0:
        return None
    delimiter = text[delimiter_start:delimiter_end]
    if any(character in " \t\r\n\\()" for character in delimiter):
        return None
    closing = ")" + delimiter + '"'
    end = text.find(closing, delimiter_end + 1)
    return len(text) if end < 0 else end + len(closing)


def _javascript_regex_literal_end(
    content: str,
    index: int,
    budget: Optional[list[int]] = None,
) -> Optional[int]:
    cursor = index + 1
    length = len(content)
    in_character_class = False
    while cursor < length:
        if budget is not None:
            if budget[0] <= 0:
                return None
            budget[0] -= 1
        character = content[cursor]
        if character in "\r\n":
            return None
        if character == "\\":
            if cursor + 1 >= length or content[cursor + 1] in "\r\n":
                return None
            cursor += 2
            continue
        if character == "[":
            in_character_class = True
            cursor += 1
            continue
        if character == "]" and in_character_class:
            in_character_class = False
            cursor += 1
            continue
        if character == "/" and not in_character_class:
            cursor += 1
            while cursor < length and content[cursor].isalpha():
                cursor += 1
            return cursor
        cursor += 1
    return None


def _heredoc_delimiter_word(
    text: str, index: int, *, shell: bool
) -> Optional[tuple[int, str]]:
    length = len(text)
    if index >= length or text[index] in "\r\n":
        return None
    if shell and text[index] == "\\":
        index += 1
        if index >= length:
            return None
    character = text[index]
    if character in {"'", '"'}:
        quote = character
        cursor = index + 1
        pieces: list[str] = []
        while cursor < length:
            current = text[cursor]
            if current in "\r\n":
                return None
            if current == "\\" and quote == '"':
                if cursor + 1 >= length or text[cursor + 1] in "\r\n":
                    return None
                pieces.append(text[cursor + 1])
                cursor += 2
                continue
            if current == quote:
                delimiter = "".join(pieces)
                if not delimiter:
                    return None
                return cursor + 1, delimiter
            pieces.append(current)
            cursor += 1
        return None
    if not (
        character == "_"
        or "A" <= character <= "Z"
        or (shell and "a" <= character <= "z")
    ):
        return None
    cursor = index + 1
    while cursor < length and (
        text[cursor] == "_"
        or text[cursor].isalnum()
    ):
        cursor += 1
    return cursor, text[index:cursor]


def _heredoc_opener(
    text: str, index: int, style: str
) -> Optional[tuple[int, str, str]]:
    length = len(text)
    if style == "php":
        if not text.startswith("<<<", index):
            return None
        cursor = index + 3
        while cursor < length and text[cursor] in " \t":
            cursor += 1
        parsed = _heredoc_delimiter_word(text, cursor, shell=False)
        if parsed is None:
            return None
        end, delimiter = parsed
        return end, delimiter, "indent"
    if not text.startswith("<<", index) or text.startswith("<<<", index):
        return None
    cursor = index + 2
    if style == "shell":
        mode = "exact"
        if cursor < length and text[cursor] == "-":
            mode = "tabs"
            cursor += 1
        while cursor < length and text[cursor] in " \t":
            cursor += 1
        parsed = _heredoc_delimiter_word(text, cursor, shell=True)
        if parsed is None:
            return None
        end, delimiter = parsed
        return end, delimiter, mode
    mode = "exact"
    if cursor < length and text[cursor] in "-~":
        mode = "indent"
        cursor += 1
    if cursor < length and text[cursor] not in {"'", '"'} and not (
        text[cursor] == "_" or "A" <= text[cursor] <= "Z"
    ):
        return None
    parsed = _heredoc_delimiter_word(text, cursor, shell=False)
    if parsed is None:
        return None
    end, delimiter = parsed
    return end, delimiter, mode


def _heredoc_body_end(
    content: str,
    start: int,
    delimiter: str,
    mode: str,
    *,
    php: bool,
) -> tuple[int, int, bool]:
    cursor = start
    length = len(content)
    while cursor <= length:
        line_end = content.find("\n", cursor)
        next_cursor = length if line_end < 0 else line_end + 1
        raw = content[cursor:line_end if line_end >= 0 else length]
        if raw.endswith("\r"):
            raw = raw[:-1]
        if php:
            candidate = raw.lstrip(" \t")
            matches = candidate.startswith(delimiter) and (
                len(candidate) == len(delimiter)
                or not (
                    candidate[len(delimiter)] == "_"
                    or candidate[len(delimiter)].isalnum()
                )
            )
        elif mode == "indent":
            matches = raw.lstrip(" \t") == delimiter
        elif mode == "tabs":
            matches = raw.lstrip("\t") == delimiter
        else:
            matches = raw == delimiter
        if matches:
            return cursor, next_cursor, True
        if line_end < 0:
            break
        cursor = next_cursor
    return length, length, False


def _mask_shell_heredoc_bodies(text: str) -> str:
    if "<<" not in text:
        return text
    mask = bytearray(len(text))
    pending: list[tuple[str, str]] = []
    cursor = 0
    length = len(text)
    quote = ""
    while cursor < length:
        character = text[cursor]
        if quote:
            if character == "\\" and quote == '"':
                cursor += 2
                continue
            if character == quote:
                quote = ""
            cursor += 1
            continue
        if character in {"'", '"'}:
            quote = character
            cursor += 1
            continue
        if (
            character == "#"
            and (cursor == 0 or text[cursor - 1].isspace())
        ):
            newline = text.find("\n", cursor)
            if newline < 0:
                break
            cursor = newline
            continue
        if character == "<":
            opener = _heredoc_opener(text, cursor, "shell")
            if opener is not None:
                end, delimiter, mode = opener
                pending.append((delimiter, mode))
                cursor = end
                continue
        if character == "\n" and pending:
            body_cursor = cursor + 1
            for delimiter, mode in pending:
                body_end, next_cursor, closed = _heredoc_body_end(
                    text,
                    body_cursor,
                    delimiter,
                    mode,
                    php=False,
                )
                if body_end > body_cursor:
                    mask[body_cursor:body_end] = b"\x01" * (
                        body_end - body_cursor
                    )
                body_cursor = next_cursor
                if not closed:
                    break
            pending.clear()
            cursor = body_cursor
            continue
        cursor += 1
    return "".join(
        character
        if not mask[index] or character == "\n"
        else " "
        for index, character in enumerate(text)
    )


def _source_without_comments_and_strings(
    path: str,
    content: str,
    php_doc_blocks: Optional[list[tuple[int, int]]] = None,
) -> str:
    extension = posixpath.splitext(path.lower())[1]
    if extension == ".py":
        return _python_without_comments_and_strings(content)
    shell_source = extension in {".bats", ".sh"}
    ruby_source = extension == ".rb"
    powershell_source = extension == ".ps1"
    php_source = extension == ".php"
    rust_source = extension == ".rs"
    nested_block_comments = rust_source or extension in {
        ".kt",
        ".kts",
        ".swift",
    }
    cpp_source = extension in {".c", ".cc", ".cpp"}
    csharp_source = extension == ".cs"
    go_source = extension == ".go"
    javascript_source = extension in {
        ".cjs",
        ".js",
        ".jsx",
        ".mjs",
        ".ts",
        ".tsx",
    }
    if shell_source:
        line_comments = ("#",)
        block_comments: tuple[tuple[str, str], ...] = ()
    elif ruby_source:
        line_comments = ("#",)
        block_comments = ()
    elif powershell_source:
        line_comments = ("#",)
        block_comments = (("<#", "#>"),)
    elif php_source:
        line_comments = ("//", "#")
        block_comments = (("/*", "*/"),)
    else:
        line_comments = ("//",)
        block_comments = (("/*", "*/"),)
    triple_quoted = (
        extension in {".java", ".kt", ".kts", ".swift"}
        or csharp_source
    )
    backtick_source = javascript_source or go_source or php_source
    pieces: list[str] = []
    cursor = 0
    length = len(content)
    javascript_regex_budget = [max(1024, length * 4)]
    regex_allowed = True
    pending_control_paren = False
    paren_regex_stack: list[bool] = []
    brace_regex_stack: list[bool] = []
    pending_block_statement = False
    pending_declaration_block = False
    statement_start = True
    declaration_context = True
    pending_heredocs: list[tuple[str, str, bool]] = []
    control_paren_keywords = {
        "catch",
        "for",
        "if",
        "switch",
        "while",
        "with",
    }
    javascript_regex_prefix_keywords = {
        "await",
        "case",
        "delete",
        "in",
        "instanceof",
        "new",
        "of",
        "return",
        "throw",
        "typeof",
        "void",
        "yield",
    }
    while cursor < length:
        if pending_heredocs and content[cursor] == "\n":
            pieces.append("\n")
            cursor += 1
            for delimiter, mode, is_php in pending_heredocs:
                body_end, next_cursor, closed = _heredoc_body_end(
                    content,
                    cursor,
                    delimiter,
                    mode,
                    php=is_php,
                )
                if body_end > cursor:
                    pieces.append(_mask_source_chunk(content[cursor:body_end]))
                if closed:
                    pieces.append(content[body_end:next_cursor])
                cursor = next_cursor
                if not closed:
                    return "".join(pieces)
            pending_heredocs.clear()
            continue
        if (
            (shell_source or ruby_source or php_source)
            and content[cursor] == "<"
        ):
            style = (
                "shell"
                if shell_source
                else ("ruby" if ruby_source else "php")
            )
            opener = _heredoc_opener(content, cursor, style)
            if opener is not None:
                end, delimiter, mode = opener
                pending_heredocs.append((delimiter, mode, php_source))
                pieces.append(content[cursor:end])
                cursor = end
                continue
        if (
            ruby_source
            and (cursor == 0 or content[cursor - 1] == "\n")
            and content.startswith("=begin", cursor)
            and (
                cursor + 6 == length
                or content[cursor + 6].isspace()
            )
        ):
            closing = re.compile(
                r"(?m)^=end(?:[ \t].*)?(?:\r?\n|$)"
            ).search(content, cursor + 6)
            end = (
                length
                if closing is None
                else closing.end()
            )
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            continue
        line_comment = next(
            (
                marker
                for marker in line_comments
                if content.startswith(marker, cursor)
            ),
            None,
        )
        if line_comment is not None:
            end = content.find("\n", cursor + len(line_comment))
            if end < 0:
                end = length
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            continue
        block_comment = next(
            (
                pair
                for pair in block_comments
                if content.startswith(pair[0], cursor)
            ),
            None,
        )
        if block_comment is not None:
            comment_start = cursor
            if nested_block_comments:
                opening, closing = block_comment
                depth = 1
                end = cursor + len(opening)
                while end < length and depth:
                    if content.startswith(opening, end):
                        depth += 1
                        end += len(opening)
                    elif content.startswith(closing, end):
                        depth -= 1
                        end += len(closing)
                    else:
                        end += 1
            else:
                end = content.find(
                    block_comment[1], cursor + len(block_comment[0])
                )
                end = length if end < 0 else end + len(block_comment[1])
            if (
                php_source
                and content.startswith("/**", comment_start)
                and php_doc_blocks is not None
            ):
                php_doc_blocks.append((comment_start, end))
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            continue
        if (
            javascript_source
            and content[cursor] == "/"
            and regex_allowed
        ):
            regex_end = _javascript_regex_literal_end(
                content, cursor, javascript_regex_budget
            )
            if regex_end is not None:
                pieces.append(
                    _mask_source_chunk(content[cursor:regex_end])
                )
                cursor = regex_end
                regex_allowed = False
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
                continue
        if (
            rust_source
            and (cursor == 0 or not content[cursor - 1].isalnum())
            and content[cursor - 1 : cursor] != "_"
        ):
            raw_end = _rust_raw_string_end(content, cursor)
            if raw_end is not None:
                pieces.append(_mask_source_chunk(content[cursor:raw_end]))
                cursor = raw_end
                continue
        if (
            cpp_source
            and (cursor == 0 or not content[cursor - 1].isalnum())
            and content[cursor - 1 : cursor] != "_"
        ):
            raw_end = _cpp_raw_string_end(content, cursor)
            if raw_end is not None:
                pieces.append(_mask_source_chunk(content[cursor:raw_end]))
                cursor = raw_end
                continue
        if csharp_source and content.startswith(
            ('@"', '$@"', '@$"'), cursor
        ):
            quote = content.index('"', cursor)
            end = _quoted_source_end(
                content,
                quote,
                '"',
                escape=None,
                doubled=True,
                multiline=True,
            )
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            continue
        if triple_quoted and content.startswith('"""', cursor):
            end = content.find('"""', cursor + 3)
            end = length if end < 0 else end + 3
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            continue
        if backtick_source and content[cursor] == "`":
            end = _quoted_source_end(
                content,
                cursor,
                "`",
                escape="\\" if javascript_source else None,
                multiline=True,
            )
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            if javascript_source:
                regex_allowed = False
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
            continue
        if powershell_source and content.startswith(("@'", '@"'), cursor):
            closing = content.find(content[cursor + 1] + "@", cursor + 2)
            end = length if closing < 0 else closing + 2
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            continue
        if content[cursor] in {"'", '"'}:
            quote = content[cursor]
            if shell_source and quote == "'":
                closing = content.find("'", cursor + 1)
                end = length if closing < 0 else closing + 1
            elif rust_source and quote == "'":
                character = RUST_CHARACTER_LITERAL.match(content, cursor)
                if character is None:
                    pieces.append(quote)
                    cursor += 1
                    continue
                end = character.end()
            else:
                end = _quoted_source_end(
                    content,
                    cursor,
                    quote,
                    escape="`" if powershell_source else (
                        None if shell_source and quote == "'"
                        else "\\"
                    ),
                    doubled=powershell_source,
                    multiline=(
                        shell_source
                        or ruby_source
                        or powershell_source
                        or php_source
                    ),
                )
            pieces.append(_mask_source_chunk(content[cursor:end]))
            cursor = end
            if javascript_source:
                regex_allowed = False
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
            continue
        if javascript_source and content[cursor].isalpha():
            end = cursor + 1
            while end < length and content[end].isalnum():
                end += 1
            token = content[cursor:end]
            pieces.append(token)
            cursor = end
            folded = token.casefold()
            declaration_position = declaration_context
            statement_start = False
            pending_block_statement = False
            regex_allowed = folded in javascript_regex_prefix_keywords
            if folded in control_paren_keywords:
                pending_control_paren = True
                declaration_context = False
            elif folded in {"else", "do", "finally", "try"}:
                regex_allowed = True
                statement_start = True
                pending_block_statement = True
                declaration_context = True
            elif (
                declaration_position
                and folded in {"async", "default", "export"}
            ):
                declaration_context = True
            elif (
                declaration_position
                and folded in {"class", "function"}
            ):
                pending_declaration_block = True
                declaration_context = False
            elif folded == "await" and pending_control_paren:
                regex_allowed = True
                declaration_context = False
            else:
                pending_control_paren = False
                declaration_context = False
            continue
        if javascript_source and (
            content[cursor] == "_"
            or content[cursor] == "$"
            or ord(content[cursor]) > 127
        ):
            end = cursor + 1
            while end < length and (
                content[end].isalnum()
                or content[end] in "_$"
                or ord(content[end]) > 127
            ):
                end += 1
            pieces.append(content[cursor:end])
            cursor = end
            regex_allowed = False
            pending_control_paren = False
            pending_block_statement = False
            statement_start = False
            declaration_context = False
            continue
        if javascript_source and (
            content[cursor].isdigit()
            or (
                content[cursor] == "."
                and cursor + 1 < length
                and content[cursor + 1].isdigit()
            )
        ):
            end = cursor + 1
            while end < length and (
                content[end].isalnum() or content[end] in "._"
            ):
                end += 1
            pieces.append(content[cursor:end])
            cursor = end
            regex_allowed = False
            pending_control_paren = False
            pending_block_statement = False
            statement_start = False
            declaration_context = False
            continue
        if javascript_source:
            character = content[cursor]
            if character == "(":
                paren_regex_stack.append(pending_control_paren)
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
                regex_allowed = True
            elif character == ")":
                closes_control_paren = (
                    paren_regex_stack.pop()
                    if paren_regex_stack
                    else False
                )
                regex_allowed = closes_control_paren
                statement_start = closes_control_paren
                declaration_context = closes_control_paren
                if (
                    pending_declaration_block
                    and not paren_regex_stack
                ):
                    pending_block_statement = True
                    pending_declaration_block = False
                else:
                    pending_block_statement = closes_control_paren
                pending_control_paren = False
            elif character == "[":
                regex_allowed = True
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
            elif character == "{":
                is_block = (
                    pending_block_statement
                    or pending_control_paren
                    or (
                        pending_declaration_block
                        and not paren_regex_stack
                    )
                    or statement_start
                )
                brace_regex_stack.append(is_block)
                regex_allowed = True
                pending_control_paren = False
                pending_block_statement = False
                if pending_declaration_block and not paren_regex_stack:
                    pending_declaration_block = False
                statement_start = is_block
                declaration_context = is_block
            elif character == "]":
                regex_allowed = False
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
            elif character == "}":
                is_block = (
                    brace_regex_stack.pop()
                    if brace_regex_stack
                    else False
                )
                regex_allowed = is_block
                pending_control_paren = False
                pending_block_statement = False
                statement_start = is_block
                declaration_context = is_block
            elif character in " \t\r\n":
                pass
            elif character == ".":
                regex_allowed = False
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
            elif character == ";":
                regex_allowed = True
                pending_control_paren = False
                pending_block_statement = False
                statement_start = True
                declaration_context = True
            elif (
                character in "+-"
                and content.startswith(character * 2, cursor)
            ):
                pieces.append(character * 2)
                cursor += 2
                regex_allowed = False
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
                continue
            else:
                regex_allowed = True
                pending_control_paren = False
                pending_block_statement = False
                statement_start = False
                declaration_context = False
        pieces.append(content[cursor])
        cursor += 1
    return "".join(pieces)


def is_test_file(path: str, content: Optional[str] = None) -> bool:
    original_name = path.rsplit("/", 1)[-1]
    parts = [part.lower() for part in path.split("/")]
    if not parts or any(
        part
        in {
            "fixture",
            "fixtures",
            "__fixtures__",
            "testdata",
            "testfixture",
            "testfixtures",
            "__snapshots__",
        }
        for part in parts[:-1]
    ):
        return False
    name = parts[-1]
    if name in {"__init__.py", "conftest.py"}:
        return False
    code_extensions = (
        ".bats",
        ".c",
        ".cc",
        ".cjs",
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
    if content is not None:
        php_doc_blocks: list[tuple[int, int]] = []
        visible_code = _source_without_comments_and_strings(
            path, content, php_doc_blocks if name.endswith(".php") else None
        )
        if not visible_code.strip():
            return False
        if name.endswith(".py"):
            pytest_discovery = fnmatchcase(
                original_name, "test_*.py"
            ) or fnmatchcase(original_name, "*_test.py")
            unittest_discovery = fnmatchcase(original_name, "test*.py")
            if not (pytest_discovery or unittest_discovery):
                return False
            return _python_has_test_content(
                content,
                pytest_discovery=pytest_discovery,
                unittest_discovery=unittest_discovery,
            )
        if name.endswith(".rs"):
            return RUST_TEST_CONTENT.search(visible_code) is not None
        if name.endswith((".cjs", ".js", ".jsx", ".mjs", ".ts", ".tsx")):
            return _javascript_has_test_content(visible_code)
        if name.endswith(".go"):
            if not original_name.endswith("_test.go"):
                return False
            return GO_TEST_CONTENT.search(visible_code) is not None
        if name.endswith(".ps1"):
            return (
                _powershell_has_pester_tests(visible_code)
                or TEST_CONTENT.search(visible_code) is not None
            )
        if name.endswith(".php") and any(
            re.search(
                r"@test(?![A-Za-z0-9_])",
                content[start:end],
                re.IGNORECASE,
            )
            is not None
            for start, end in php_doc_blocks
        ):
            return True
        return TEST_CONTENT.search(visible_code) is not None
    if name.endswith(".rs"):
        return True
    if name.endswith(".py"):
        return (
            fnmatchcase(original_name, "test_*.py")
            or fnmatchcase(original_name, "*_test.py")
            or fnmatchcase(original_name, "test*.py")
        )
    if (
        name.startswith("test_")
        or re.search(r"_test\.[^.]+$", name)
        or re.search(r"\.(?:test|spec)\.[^.]+$", name)
        or re.search(r"tests?\.(?:cs|swift|ps1)$", name)
        or re.search(r"_spec\.rb$", name)
        or name.endswith(".bats")
        or (
            original_name.endswith(".php")
            and re.search(r"Tests?\.php$", original_name) is not None
        )
    ):
        return True
    test_directories = {"test", "tests", "__tests__", "spec", "specs"}
    in_test_directory = len(parts) > 1 and parts[-2] in test_directories
    is_language_test_root = any(
        tuple(parts[index : index + 3]) in {
            ("src", "test", "java"),
            ("src", "test", "kotlin"),
        }
        for index in range(max(0, len(parts) - 2))
    )
    if not in_test_directory and not is_language_test_root:
        return False
    return True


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


ISSUE_TEMPLATE_SUFFIXES = {".md", ".yaml", ".yml"}


def _direct_issue_template_file(path: str, config: bool = False) -> bool:
    lowered = path.lower()
    prefix = ".github/issue_template/"
    if not lowered.startswith(prefix):
        return False
    name = lowered[len(prefix) :]
    if not name or "/" in name:
        return False
    _, extension = posixpath.splitext(name)
    if extension not in ISSUE_TEMPLATE_SUFFIXES:
        return False
    is_config = name in {"config.yaml", "config.yml"}
    return is_config if config else not is_config


def _usable_contact_url(value: str) -> bool:
    candidate = value.strip()
    if not candidate or any(character.isspace() for character in candidate):
        return False
    try:
        parsed = urlsplit(candidate)
    except ValueError:
        return False
    return (
        parsed.scheme.lower() in {"http", "https"}
        and bool(parsed.hostname)
    )


def _issue_template_config_has_contact_link(text: str) -> bool:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    contact_indent: Optional[int] = None
    current: dict[str, str] = {}
    in_entry = False

    def entry_is_usable() -> bool:
        return bool(current.get("name")) and _usable_contact_url(
            current.get("url", "")
        )

    def record_mapping(raw: str) -> None:
        if ":" not in raw:
            return
        key, value = raw.split(":", 1)
        normalized = key.strip().strip("\"'").lower()
        if normalized in {"name", "url"}:
            current[normalized] = _yaml_scalar_value(value)

    for line in lines:
        if contact_indent is None:
            match = re.match(
                r"^([ \t]*)contact_links[ \t]*:[ \t]*(?:#.*)?$",
                line,
            )
            if match:
                contact_indent = len(match.group(1).expandtabs(8))
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        expanded = line.expandtabs(8)
        indent = len(expanded) - len(expanded.lstrip(" "))
        if indent < contact_indent:
            return entry_is_usable()
        if indent == contact_indent and not (
            stripped == "-" or stripped.startswith("- ")
        ):
            return entry_is_usable()
        if stripped.startswith("-"):
            if entry_is_usable():
                return True
            current = {}
            in_entry = True
            remainder = stripped[1:].lstrip()
            if remainder and not remainder.startswith("#"):
                record_mapping(remainder)
        elif in_entry:
            record_mapping(stripped)
    return bool(contact_indent is not None) and entry_is_usable()


def _top_level_yaml_scalar(text: str, key: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    target = key.lower()
    index = 0
    while index < len(lines):
        line = lines[index]
        if (
            not line
            or line.startswith((" ", "\t", "#"))
            or ":" not in line
        ):
            index += 1
            continue
        raw_key, raw_value = line.split(":", 1)
        if raw_key.strip().strip("\"'").lower() != target:
            index += 1
            continue
        value = raw_value.strip()
        if not BLOCK_SCALAR.fullmatch(value):
            return _yaml_scalar_value(raw_value)
        block: list[str] = []
        index += 1
        while index < len(lines):
            candidate = lines[index]
            if candidate.strip() and not candidate.startswith((" ", "\t")):
                break
            block.append(candidate)
            index += 1
        nonempty = [item for item in block if item.strip()]
        if not nonempty:
            return ""
        indent = min(
            len(item) - len(item.lstrip(" \t"))
            for item in nonempty
        )
        return "\n".join(item[indent:] for item in block).strip()
    return ""


def _top_level_yaml_body_is_nonempty_list(text: str) -> bool:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for index, line in enumerate(lines):
        if not line or line.startswith((" ", "\t", "#")):
            continue
        match = re.match(r"body[ \t]*:(.*)$", line)
        if match is None:
            continue
        raw = match.group(1).strip()
        if raw.startswith("["):
            closing = raw.rfind("]")
            if closing < 0:
                return False
            inner = raw[1:closing].strip()
            return (
                re.search(
                    r"""(?ix)(?<![A-Za-z0-9_-])type
                    [ \t]*:[ \t]*
                    ["']?(?:markdown|textarea|input|dropdown|checkboxes)
                    ["']?(?![A-Za-z0-9_-])""",
                    inner,
                )
                is not None
            )
        if raw and not raw.startswith("#"):
            return False
        cursor = index + 1
        current_dash_indent: Optional[int] = None
        current_entry_usable = False
        while cursor < len(lines):
            candidate = lines[cursor]
            stripped = candidate.strip()
            if not stripped or stripped.startswith("#"):
                cursor += 1
                continue
            if not candidate[0].isspace() and not candidate.startswith("-"):
                return False
            if not candidate[0].isspace():
                return False
            expanded = candidate.expandtabs(8)
            indent = len(expanded) - len(expanded.lstrip(" "))
            dash = re.match(r"^[ \t]*-(?:[ \t]+(.*)|[ \t]*)$", candidate)
            if dash is not None and (
                current_dash_indent is None
                or indent <= current_dash_indent
            ):
                if current_entry_usable:
                    return True
                current_dash_indent = indent
                current_entry_usable = (
                    re.search(
                        r"""(?ix)(?<![A-Za-z0-9_-])type
                        [ \t]*:[ \t]*
                        ["']?(?:markdown|textarea|input|dropdown|checkboxes)
                        ["']?(?![A-Za-z0-9_-])""",
                        dash.group(1) or "",
                    )
                    is not None
                )
            elif (
                current_dash_indent is not None
                and indent > current_dash_indent
                and not current_entry_usable
                and re.search(
                    r"""(?ix)^[ \t]*type[ \t]*:[ \t]*
                        ["']?(?:markdown|textarea|input|dropdown|checkboxes)
                        ["']?(?![A-Za-z0-9_-])""",
                    candidate,
                )
                is not None
            ):
                current_entry_usable = True
            cursor += 1
        return current_entry_usable
    return False


def _yaml_issue_form_is_usable(text: str) -> bool:
    return bool(
        _top_level_yaml_scalar(text, "name")
        and _top_level_yaml_scalar(text, "description")
        and _top_level_yaml_body_is_nonempty_list(text)
    )


def _markdown_issue_template_is_usable(text: str) -> bool:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or not re.fullmatch(r"---[ \t]*", lines[0]):
        return False
    end = next(
        (
            index
            for index in range(1, len(lines))
            if re.fullmatch(r"---[ \t]*", lines[index])
        ),
        None,
    )
    if end is None:
        return False
    metadata = frontmatter(text)
    if not metadata.get("name"):
        return False
    if not (
        metadata.get("about")
        or metadata.get("description")
    ):
        return False
    return any(line.strip() for line in lines[end + 1 :])


def _issue_template_evidence(
    files: Iterable[str],
    read_status,
) -> Optional[str]:
    paths = list(files)
    for path in paths:
        if not _direct_issue_template_file(path):
            continue
        content, truncated = read_status(path)
        if truncated:
            continue
        lowered = path.lower()
        if lowered.endswith((".yaml", ".yml")):
            if _yaml_issue_form_is_usable(content):
                return path
        elif lowered.endswith(".md"):
            if _markdown_issue_template_is_usable(content):
                return path
    for path in paths:
        if not _direct_issue_template_file(path, config=True):
            continue
        content, truncated = read_status(path)
        if truncated:
            continue
        if _issue_template_config_has_contact_link(content):
            return path
    return None


def _atx_heading(line: str) -> Optional[tuple[int, str]]:
    index = 0
    length = len(line)
    while index < length and index < 3 and line[index] == " ":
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


def _markdown_fence_open(line: str) -> Optional[tuple[str, int, str]]:
    match = re.match(r"^ {0,3}(`{3,}|~{3,})([^\r\n]*)$", line)
    if not match:
        return None
    marker = match.group(1)
    info = match.group(2).strip()
    if marker[0] == "`" and "`" in info:
        return None
    language = info.split()[0].lower() if info else ""
    return marker[0], len(marker), language


def _markdown_fence_closes(
    line: str, character: str, minimum_length: int
) -> bool:
    match = re.match(r"^ {0,3}(`+|~+)[ \t]*$", line)
    return bool(
        match
        and match.group(1)[0] == character
        and len(match.group(1)) >= minimum_length
    )


MARKDOWN_SETEXT_UNDERLINE = re.compile(
    r"^( {0,3})(=+|-+)[ \t]*$"
)
MARKDOWN_THEMATIC_BREAK = re.compile(
    r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$"
)
MARKDOWN_LIST_ITEM = re.compile(
    r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])(?:[ \t]+|$)"
)


def _markdown_fenced_line_ranges(text: str) -> list[tuple[int, int]]:
    lines = text.split("\n")
    ranges: list[tuple[int, int]] = []
    fence: Optional[tuple[str, int]] = None
    opened_at = 0
    for index, line in enumerate(lines):
        if fence is not None:
            if _markdown_fence_closes(line, *fence):
                ranges.append((opened_at, index + 1))
                fence = None
            continue
        opening = _markdown_fence_open(line)
        if opening is not None:
            fence = (opening[0], opening[1])
            opened_at = index
    if fence is not None:
        ranges.append((opened_at, len(lines)))
    return ranges


def _markdown_indented_block_records(
    text: str,
    excluded_lines: Optional[set[int]] = None,
) -> list[tuple[int, int, str, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    excluded = excluded_lines or set()
    records: list[tuple[int, int, str, str]] = []
    paragraph_open = False
    index = 0
    while index < len(lines):
        if index in excluded:
            paragraph_open = False
            index += 1
            continue
        line = lines[index]
        if not line.strip():
            paragraph_open = False
            index += 1
            continue
        if _indent_width(line) >= 4:
            if paragraph_open:
                index += 1
                continue
            start = index
            body: list[str] = []
            while index < len(lines) and index not in excluded:
                candidate = lines[index]
                if not candidate.strip():
                    body.append("")
                    index += 1
                    continue
                expanded = candidate.expandtabs(8)
                width = len(expanded) - len(expanded.lstrip(" "))
                if width < 4:
                    break
                body.append(expanded[4:])
                index += 1
            while body and not body[-1].strip():
                body.pop()
            if body:
                records.append((start, index, "", "\n".join(body)))
            paragraph_open = False
            continue
        if (
            _atx_heading(line) is not None
            or MARKDOWN_SETEXT_UNDERLINE.fullmatch(line) is not None
            or MARKDOWN_THEMATIC_BREAK.fullmatch(line) is not None
        ):
            paragraph_open = False
        else:
            paragraph_open = True
        index += 1
    return records


def _markdown_code_line_ranges(text: str) -> list[tuple[int, int]]:
    fenced_ranges = _markdown_fenced_line_ranges(text)
    excluded_lines = {
        line_index
        for start, end in fenced_ranges
        for line_index in range(start, end)
    }
    indented = _markdown_indented_block_records(text, excluded_lines)
    ranges = list(fenced_ranges) + [
        (start, end) for start, end, _, _ in indented
    ]
    ranges.sort(key=lambda item: (item[0], item[1]))
    return ranges


def _markdown_code_block_records(
    text: str,
) -> list[tuple[int, int, str, str]]:
    fenced_ranges = _markdown_fenced_line_ranges(text)
    excluded_lines = {
        line_index
        for start, end in fenced_ranges
        for line_index in range(start, end)
    }
    indented = _markdown_indented_block_records(text, excluded_lines)
    records = _markdown_fenced_block_records(text) + indented
    records.sort(key=lambda item: (item[0], item[1]))
    return records


def _line_mask(text: str, ranges: Iterable[tuple[int, int]]) -> bytearray:
    mask = bytearray(len(text))
    starts = [0]
    for index, character in enumerate(text):
        if character == "\n":
            starts.append(index + 1)
    for start, end in ranges:
        if start < 0 or start >= len(starts):
            continue
        char_start = starts[start]
        char_end = starts[end] if end < len(starts) else len(text)
        if char_end > char_start:
            mask[char_start:char_end] = b"\x01" * (char_end - char_start)
    return mask


def _inline_code_pairs(
    text: str,
    protected: bytearray,
    delimiter_length: Optional[int] = None,
) -> list[tuple[int, int, int, int]]:
    runs: list[tuple[int, int, int, int]] = []
    index = 0
    length = len(text)
    segment = 0
    while index < length:
        if protected[index]:
            segment += 1
            while index < length and protected[index]:
                index += 1
            continue
        if text[index] != "`":
            index += 1
            continue
        run_end = index + 1
        while run_end < length and text[run_end] == "`":
            run_end += 1
        run_length = run_end - index
        if delimiter_length is None or run_length == delimiter_length:
            runs.append((index, run_end, run_length, segment))
        index = run_end

    nearest: dict[tuple[int, int], int] = {}
    next_same = [-1] * len(runs)
    for run_index in range(len(runs) - 1, -1, -1):
        _, _, run_length, run_segment = runs[run_index]
        key = (run_segment, run_length)
        next_same[run_index] = nearest.get(key, -1)
        nearest[key] = run_index

    pairs: list[tuple[int, int, int, int]] = []
    run_index = 0
    while run_index < len(runs):
        closing_index = next_same[run_index]
        if closing_index < 0:
            run_index += 1
            continue
        opening_start, opening_end, _, _ = runs[run_index]
        closing_start, closing_end, _, _ = runs[closing_index]
        pairs.append(
            (opening_start, opening_end, closing_start, closing_end)
        )
        run_index = closing_index + 1
    return pairs


def _mark_inline_code_spans(
    text: str,
    mask: bytearray,
    delimiter_length: Optional[int] = None,
) -> None:
    for opening_start, _, _, closing_end in _inline_code_pairs(
        text, mask, delimiter_length=delimiter_length
    ):
        mask[opening_start:closing_end] = b"\x01" * (
            closing_end - opening_start
        )


def _readme_code_mask(
    text: str, format_hint: Optional[str] = None
) -> bytearray:
    format_kind = format_hint or readme_format(None, text)
    if format_kind == "rst":
        ranges = [
            (start, end)
            for start, end, _, _ in _rst_code_block_records(text)
        ]
    else:
        ranges = _markdown_code_line_ranges(text)
    mask = _line_mask(text, ranges)
    _mark_inline_code_spans(
        text,
        mask,
        delimiter_length=2 if format_kind == "rst" else None,
    )
    return mask


def _visible_readme(text: str, format_hint: Optional[str] = None) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    format_kind = format_hint or readme_format(None, normalized)
    if format_kind == "rst":
        normalized = _strip_rst_comments(normalized)
    return _strip_html_comments(normalized, format_kind)


def _strip_html_comments(
    text: str, format_hint: Optional[str] = None
) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    protected = _readme_code_mask(text, format_hint)
    pieces: list[str] = []
    index = 0
    while index < len(text):
        if protected[index]:
            pieces.append(text[index])
            index += 1
            continue
        if text.startswith("<!--", index):
            closing = text.find("-->", index + 4)
            end = len(text) if closing < 0 else closing + 3
            pieces.append(
                "".join(
                    "\n" if character == "\n" else " "
                    for character in text[index:end]
                )
            )
            index = end
            continue
        pieces.append(text[index])
        index += 1
    return "".join(pieces)


def _masked_readme_code(
    text: str, format_hint: Optional[str] = None
) -> str:
    visible = _visible_readme(text, format_hint)
    format_kind = format_hint or readme_format(None, visible)
    protected = _readme_code_mask(visible, format_kind)
    return "".join(
        character
        if not protected[index] or character == "\n"
        else " "
        for index, character in enumerate(visible)
    )


RST_RENDERED_INTERPRETED_LINK = re.compile(
    r"`([^`\r\n]+)`_+"
)
RST_RENDERED_ROLE = re.compile(
    r":([A-Za-z][A-Za-z0-9_-]*):`([^`\r\n]*)`"
)
RST_TARGET_DEFINITION = re.compile(
    r"^[ \t]*\.\.[ \t]+_(?P<label>[^:\r\n]+):[ \t]*"
    r"(?P<target><[^>\r\n]+>|[^ \t\r\n]+)"
    r"[ \t]*(?:#.*)?$",
    re.MULTILINE,
)
RST_ANONYMOUS_TARGET_DEFINITION = re.compile(
    r"^[ \t]*__[ \t]+(?P<target><[^>\r\n]+>|[^ \t\r\n]+)"
    r"[ \t]*(?:#.*)?$",
    re.MULTILINE,
)
RST_REFERENCE_LINK = re.compile(
    r"`(?P<phrase>[^`\r\n]+)`(?P<phrase_under>_+)"
    r"|(?<![A-Za-z0-9_\\/.:-])"
    r"(?P<simple>[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)*)"
    r"(?P<simple_under>__?)(?![A-Za-z0-9_])"
)


def _markdown_link_destination_end(text: str, start: int) -> Optional[int]:
    index = start
    depth = 1
    quote = ""
    while index < len(text):
        character = text[index]
        if character in "\r\n":
            return None
        if character == "\\":
            index += 2
            continue
        if quote:
            if character == quote:
                quote = ""
            index += 1
            continue
        if character in {'"', "'"}:
            quote = character
            index += 1
            continue
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return None


MARKDOWN_INLINE_IMAGE_OPEN = re.compile(
    r"(?<!\\)(?:\\\\)*!\[([^\[\]]*)\]"
)


LINE_BREAK = re.compile(r"[\r\n]")


def _line_end(text: str, start: int) -> int:
    match = LINE_BREAK.search(text, start)
    return len(text) if match is None else match.start()


def _markdown_inline_image_destinations(
    text: str,
) -> list[tuple[str, str]]:
    images: list[tuple[str, str]] = []
    skip_until = 0
    for match in MARKDOWN_INLINE_IMAGE_OPEN.finditer(text):
        if match.start() < skip_until:
            continue
        paren = match.end()
        if paren >= len(text) or text[paren] != "(":
            continue
        destination_end = _markdown_link_destination_end(text, paren + 1)
        if destination_end is None:
            skip_until = _line_end(text, paren + 1)
            continue
        interior_end = destination_end - 1
        cursor = paren + 1
        while cursor < interior_end and text[cursor] in " \t":
            cursor += 1
        destination_start = cursor
        invalid = False
        if cursor < interior_end and text[cursor] == "<":
            closing_angle = text.find(">", cursor + 1, interior_end)
            if (
                closing_angle <= cursor + 1
                or "<" in text[cursor + 1 : closing_angle]
            ):
                invalid = True
                url = ""
            else:
                url = text[cursor + 1 : closing_angle]
                cursor = closing_angle + 1
        else:
            depth = 0
            while cursor < interior_end:
                character = text[cursor]
                if character in " \t\r\n":
                    break
                if character == "\\":
                    cursor += 2 if cursor + 1 < interior_end else 1
                    continue
                if character == "(":
                    depth += 1
                elif character == ")":
                    if depth == 0:
                        invalid = True
                        break
                    depth -= 1
                cursor += 1
            if cursor == destination_start or depth != 0:
                invalid = True
            url = text[destination_start:cursor]
        if not invalid:
            title_start = cursor
            while cursor < interior_end and text[cursor] in " \t":
                cursor += 1
            if cursor < interior_end:
                quote = text[cursor]
                if cursor == title_start or quote not in {'"', "'"}:
                    invalid = True
                else:
                    closing_quote = text.find(
                        quote, cursor + 1, interior_end
                    )
                    if closing_quote < 0:
                        invalid = True
                    else:
                        cursor = closing_quote + 1
                        while (
                            cursor < interior_end
                            and text[cursor] in " \t"
                        ):
                            cursor += 1
                        if cursor != interior_end:
                            invalid = True
        if invalid:
            skip_until = _line_end(text, paren + 1)
            continue
        images.append((match.group(1), url))
        skip_until = destination_end
    return images


def _strip_markdown_link_destinations(text: str) -> str:
    pieces: list[str] = []
    cursor = 0
    search = 0
    length = len(text)
    while search < length:
        opening = text.find("[", search)
        if opening < 0:
            break
        closing = text.find("]", opening + 1)
        if closing < 0:
            break
        line_break = text.find("\n", opening + 1, closing)
        carriage_return = text.find("\r", opening + 1, closing)
        if carriage_return >= 0 and (
            line_break < 0 or carriage_return < line_break
        ):
            line_break = carriage_return
        if line_break >= 0 and line_break < closing:
            search = line_break + 1
            if (
                text[line_break] == "\r"
                and search < length
                and text[search] == "\n"
            ):
                search += 1
            continue
        if closing + 1 >= length or text[closing + 1] != "(":
            search = closing + 1
            continue
        destination_end = _markdown_link_destination_end(
            text, closing + 2
        )
        if destination_end is None:
            newline = text.find("\n", closing + 2)
            if newline < 0:
                carriage = text.find("\r", closing + 2)
                newline = carriage
            search = length if newline < 0 else newline + 1
            continue
        match_start = opening
        if opening > cursor and text[opening - 1] == "!":
            match_start = opening - 1
        pieces.append(text[cursor:match_start])
        pieces.append(text[opening + 1 : closing])
        cursor = destination_end
        search = destination_end
    if not pieces:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _strip_markdown_reference_and_shortcut_links(text: str) -> str:
    pieces: list[str] = []
    cursor = 0
    search = 0
    length = len(text)
    while search < length:
        opening = text.find("[", search)
        if opening < 0:
            break
        closing = text.find("]", opening + 1)
        if closing < 0:
            break
        line_break = text.find("\n", opening + 1, closing)
        carriage_return = text.find("\r", opening + 1, closing)
        if carriage_return >= 0 and (
            line_break < 0 or carriage_return < line_break
        ):
            line_break = carriage_return
        if line_break >= 0 and line_break < closing:
            search = line_break + 1
            if (
                text[line_break] == "\r"
                and search < length
                and text[search] == "\n"
            ):
                search += 1
            continue
        if closing == opening + 1:
            search = closing + 1
            continue
        match_end = closing + 1
        if (
            match_end < length
            and text[match_end] == "["
        ):
            destination_close = text.find("]", match_end + 1)
            if destination_close >= 0:
                destination_line_break = text.find(
                    "\n", match_end + 1, destination_close
                )
                destination_carriage = text.find(
                    "\r", match_end + 1, destination_close
                )
                if destination_carriage >= 0 and (
                    destination_line_break < 0
                    or destination_carriage < destination_line_break
                ):
                    destination_line_break = destination_carriage
                if (
                    destination_line_break < 0
                    or destination_close < destination_line_break
                ):
                    match_end = destination_close + 1
        match_start = opening
        if opening > cursor and text[opening - 1] == "!":
            match_start = opening - 1
        pieces.append(text[cursor:match_start])
        pieces.append(text[opening + 1 : closing])
        cursor = match_end
        search = match_end
    if not pieces:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _strip_html_render_tags(text: str) -> str:
    pieces: list[str] = []
    cursor = 0
    search = 0
    length = len(text)
    while search < length:
        opening = text.find("<", search)
        if opening < 0:
            break
        letter = opening + 1
        if letter < length and text[letter] == "/":
            letter += 1
        if (
            letter >= length
            or not (
                "A" <= text[letter] <= "Z"
                or "a" <= text[letter] <= "z"
            )
        ):
            search = opening + 1
            continue
        end = letter + 1
        while end < length and text[end] not in ">\r\n":
            end += 1
        if end < length and text[end] == ">":
            pieces.append(text[cursor:opening])
            pieces.append(" ")
            cursor = end + 1
            search = cursor
        else:
            search = end
    if not pieces:
        return text
    pieces.append(text[cursor:])
    return "".join(pieces)


def _rst_interpreted_link_label(match: re.Match[str]) -> str:
    content = match.group(1)
    label, separator, target = content.rpartition("<")
    if separator and target.endswith(">"):
        return label.rstrip()
    return content


def _strip_rendered_reference_definitions(text: str, format_kind: str) -> str:
    lines = text.split("\n")
    if format_kind == "rst":
        definition = re.compile(
            r"^[ \t]*(?:\.\.[ \t]+_[^:\r\n]+:|__[ \t]+)"
        )
    else:
        definition = re.compile(r"^[ ]{0,3}\[[^\]\r\n]+\]:")
    return "\n".join(
        "" if definition.match(line) else line
        for line in lines
    )


def _rendered_code_masked(text: str, format_kind: str) -> str:
    if format_kind == "rst":
        ranges = [
            (start, end)
            for start, end, _, _ in _rst_code_block_records(text)
        ]
        delimiter_length = 2
    else:
        ranges = _markdown_code_line_ranges(text)
        delimiter_length = None
    mask = _line_mask(text, ranges)
    for opening_start, opening_end, closing_start, closing_end in _inline_code_pairs(
        text, mask, delimiter_length=delimiter_length
    ):
        mask[opening_start:opening_end] = b"\x01" * (
            opening_end - opening_start
        )
        mask[closing_start:closing_end] = b"\x01" * (
            closing_end - closing_start
        )
    return "".join(
        character if not mask[index] or character == "\n" else " "
        for index, character in enumerate(text)
    )


def _rendered_readme_text(
    text: str, format_hint: Optional[str] = None
) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    format_kind = format_hint or readme_format(None, text)
    text = _strip_rendered_reference_definitions(text, format_kind)
    if format_kind == "rst":
        text = RST_RENDERED_ROLE.sub(r"\2", text)
        text = RST_RENDERED_INTERPRETED_LINK.sub(
            _rst_interpreted_link_label, text
        )
    text = _rendered_code_masked(text, format_kind)
    if format_kind != "rst":
        text = _strip_markdown_link_destinations(text)
        text = _strip_markdown_reference_and_shortcut_links(text)
    text = _strip_html_render_tags(text)
    if format_kind != "rst":
        text = html.unescape(text)
    lines: list[str] = []
    for line in text.split("\n"):
        if format_kind == "rst":
            if RST_ADORNMENT.fullmatch(line):
                lines.append("")
                continue
            line = re.sub(
                r"^[ \t]*(?:[*+-]|[0-9]+[.)])[ \t]+", "", line
            )
        else:
            line = re.sub(
                r"^[ \t]{0,3}(?:#{1,6}[ \t]*|>[ \t]?)", "", line
            )
            line = re.sub(
                r"^[ \t]*(?:(?:[*+-]|[0-9]+[.)])[ \t]+|"
                r"\[[ xX]\][ \t]+)",
                "",
                line,
            )
        line = line.replace("*", "").replace("~", "").replace("`", "")
        line = re.sub(
            r"(?<![A-Za-z0-9])_+|_(?![A-Za-z0-9])", "", line
        )
        lines.append(line)
    return re.sub(r"\s+", " ", "\n".join(lines)).strip()


def _inline_code_span_records(
    text: str,
    block_ranges: Iterable[tuple[int, int]],
    delimiter_length: Optional[int] = None,
) -> list[tuple[int, int, str]]:
    protected = _line_mask(text, block_ranges)
    return [
        (
            opening_end,
            closing_start,
            text[opening_end:closing_start],
        )
        for _, opening_end, closing_start, _ in _inline_code_pairs(
            text, protected, delimiter_length=delimiter_length
        )
    ]


INLINE_PROSE_PREFIX_LIMIT = 512
INLINE_PROSE_SUFFIX_LIMIT = 512
INLINE_CLAUSE_BREAK = re.compile(r"[.!?;]\s+")


def _line_boundaries(text: str) -> tuple[list[int], list[int]]:
    starts = [0]
    ends: list[int] = []
    for index, character in enumerate(text):
        if character == "\n":
            ends.append(index)
            starts.append(index + 1)
    ends.append(len(text))
    return starts, ends


def _inline_prose_context(
    text: str,
    start: int,
    end: int,
    line_starts: list[int],
    line_ends: list[int],
) -> tuple[str, str, bool]:
    line_index = bisect_right(line_starts, start) - 1
    line_start = line_starts[line_index]
    line_end = line_ends[line_index]
    prefix_start = max(line_start, start - INLINE_PROSE_PREFIX_LIMIT)
    prefix = text[prefix_start:start].rstrip("` \t")
    prefix_truncated = (
        prefix_start > line_start
        and INLINE_CLAUSE_BREAK.search(prefix) is None
    )
    suffix_end = min(line_end, end + INLINE_PROSE_SUFFIX_LIMIT)
    suffix = text[end:suffix_end].lstrip("` \t")
    suffix_truncated = suffix_end < line_end and not suffix
    return prefix, suffix[:120], prefix_truncated or suffix_truncated


def _inline_command_entries(
    text: str,
    block_ranges: Iterable[tuple[int, int]],
    delimiter_length: Optional[int] = None,
) -> list[tuple[int, int, str, str]]:
    line_starts, line_ends = _line_boundaries(text)
    entries: list[tuple[int, int, str, str]] = []
    for start, end, body in _inline_code_span_records(
        text, block_ranges, delimiter_length=delimiter_length
    ):
        if not body.strip():
            continue
        prose_prefix, prose_suffix, context_truncated = (
            _inline_prose_context(
                text, start, end, line_starts, line_ends
            )
        )
        candidate = _inline_command_candidate(
            body,
            prose_prefix=prose_prefix,
            prose_suffix=prose_suffix,
            context_truncated=context_truncated,
        )
        if candidate is None:
            continue
        start_line = bisect_right(line_starts, start) - 1
        end_line = bisect_right(line_starts, max(start, end - 1)) - 1
        entries.append(
            (start_line, end_line, INLINE_CODE_LANGUAGE, candidate)
        )
    return entries


def _strip_markdown_fenced_code(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    visible: list[str] = []
    fence: Optional[tuple[str, int]] = None
    for line in lines:
        if fence is not None:
            if _markdown_fence_closes(line, *fence):
                fence = None
            visible.append("")
            continue
        opening = _markdown_fence_open(line)
        if opening is not None:
            fence = (opening[0], opening[1])
            visible.append("")
            continue
        visible.append(line)
    return "\n".join(visible)


def _markdown_fenced_block_records(
    text: str,
) -> list[tuple[int, int, str, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    records: list[tuple[int, int, str, str]] = []
    fence: Optional[tuple[str, int, str]] = None
    opened_at = 0
    body: list[str] = []
    for index, line in enumerate(lines):
        if fence is None:
            opening = _markdown_fence_open(line)
            if opening is not None:
                fence = opening
                opened_at = index
                body = []
            continue
        if _markdown_fence_closes(line, fence[0], fence[1]):
            records.append(
                (opened_at, index + 1, fence[2], "\n".join(body))
            )
            fence = None
            body = []
        else:
            body.append(line)
    if fence is not None:
        unclosed_body = body[:-1] if body and body[-1] == "" else body
        records.append(
            (opened_at, len(lines), fence[2], "\n".join(unclosed_body))
        )
    return records


def _markdown_setext_title(line: str) -> Optional[str]:
    if line.startswith(("\t", "    ")):
        return None
    stripped = line.strip()
    if not stripped:
        return None
    if _atx_heading(line) is not None:
        return None
    if MARKDOWN_THEMATIC_BREAK.fullmatch(line):
        return None
    if MARKDOWN_LIST_ITEM.match(line):
        return None
    if stripped.startswith((">", "<!--")):
        return None
    return stripped


def _markdown_heading_records(
    text: str,
) -> list[tuple[int, int, int, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    records: list[tuple[int, int, int, str]] = []
    fence: Optional[tuple[str, int]] = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if fence is not None:
            if _markdown_fence_closes(line, *fence):
                fence = None
            index += 1
            continue
        opening = _markdown_fence_open(line)
        if opening is not None:
            fence = (opening[0], opening[1])
            index += 1
            continue
        parsed = _atx_heading(line)
        if parsed is not None:
            level, title = parsed
            records.append((index, index + 1, level, title))
            index += 1
            continue
        if index + 1 < len(lines):
            underline = MARKDOWN_SETEXT_UNDERLINE.fullmatch(lines[index + 1])
            title = _markdown_setext_title(line)
            if underline is not None and title is not None:
                level = 1 if underline.group(2).startswith("=") else 2
                records.append((index, index + 2, level, title))
                index += 2
                continue
        index += 1
    return records


def markdown_headings(text: str) -> list[str]:
    return [
        title
        for _, _, _, title in _markdown_heading_records(
            _visible_readme(text, "markdown")
        )
    ]


def fenced_blocks(text: str) -> list[tuple[str, str]]:
    return [
        (language, body)
        for _, _, language, body in _markdown_fenced_block_records(
            _visible_readme(text, "markdown")
        )
    ]


def markdown_code_blocks(text: str) -> list[tuple[str, str]]:
    return [
        (language, body)
        for _, _, language, body in _markdown_code_block_records(
            _visible_readme(text, "markdown")
        )
    ]


RST_ADORNMENT = re.compile(
    r"""^([ \t]*)([=~\-^_*+#<>`:'"])\2{1,}[ \t]*$"""
)
RST_CODE_DIRECTIVE = re.compile(
    r"""^(?P<indent>[ \t]*)\.\.[ \t]+(?:code-block|code)::[ \t]*(?P<lang>[^\s]*)""",
    re.IGNORECASE,
)
RST_EXPLICIT_DIRECTIVE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.:-]*::(?:[ \t]|$)"
)


def _indent_width(raw: str) -> int:
    return len(raw.expandtabs(8)) - len(raw.expandtabs(8).lstrip(" "))


def _rst_code_block_end(lines: list[str], index: int) -> Optional[int]:
    line = lines[index]
    directive = RST_CODE_DIRECTIVE.match(line)
    literal_marker = (
        not line.lstrip().startswith("..")
        and line.rstrip().endswith("::")
    )
    if not directive and not literal_marker:
        return None
    base_indent = len(line) - len(line.lstrip(" "))
    cursor = index + 1
    if directive is not None:
        while cursor < len(lines) and re.match(
            r"^[ \t]+:[A-Za-z0-9_-]+:", lines[cursor]
        ):
            cursor += 1
    while cursor < len(lines) and not lines[cursor].strip():
        cursor += 1
    if cursor >= len(lines) or _indent_width(lines[cursor]) <= base_indent:
        return None
    content_end = cursor
    while content_end < len(lines):
        candidate = lines[content_end]
        if candidate.strip() and _indent_width(candidate) <= base_indent:
            break
        content_end += 1
    if not any(item.strip() for item in lines[cursor:content_end]):
        return None
    return content_end


def _rst_is_comment_opener(line: str) -> bool:
    stripped = line.lstrip(" \t")
    if not stripped.startswith(".."):
        return False
    remainder = stripped[2:]
    if remainder and remainder[0] not in " \t":
        return False
    body = remainder.lstrip(" \t")
    if not body:
        return True
    if RST_EXPLICIT_DIRECTIVE.match(body):
        return False
    if body.startswith(("_", "|", "[")):
        return False
    return True


def _strip_rst_comments(text: str) -> str:
    lines = text.split("\n")
    visible: list[str] = []
    index = 0
    while index < len(lines):
        block_end = _rst_code_block_end(lines, index)
        if block_end is not None:
            visible.extend(lines[index:block_end])
            index = block_end
            continue
        line = lines[index]
        if not _rst_is_comment_opener(line):
            visible.append(line)
            index += 1
            continue
        base_indent = _indent_width(line)
        visible.append(" " * len(line))
        index += 1
        while index < len(lines):
            candidate = lines[index]
            if candidate.strip() and _indent_width(candidate) <= base_indent:
                break
            visible.append(" " * len(candidate))
            index += 1
    return "\n".join(visible)


def _rst_code_block_records(
    text: str,
) -> list[tuple[int, int, str, str]]:
    lines = text.splitlines()
    records: list[tuple[int, int, str, str]] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        directive = RST_CODE_DIRECTIVE.match(line)
        literal_marker = (
            not line.lstrip().startswith("..")
            and line.rstrip().endswith("::")
        )
        if not directive and not literal_marker:
            index += 1
            continue
        base_indent = len(line) - len(line.lstrip(" "))
        cursor = index + 1
        if directive is not None:
            while cursor < len(lines) and re.match(
                r"^[ \t]+:[A-Za-z0-9_-]+:", lines[cursor]
            ):
                cursor += 1
        while cursor < len(lines) and not lines[cursor].strip():
            cursor += 1
        if cursor >= len(lines) or _indent_width(lines[cursor]) <= base_indent:
            index += 1
            continue
        content_start = cursor
        content_end = cursor
        while content_end < len(lines):
            candidate = lines[content_end]
            if candidate.strip() and _indent_width(candidate) <= base_indent:
                break
            content_end += 1
        content_lines = lines[content_start:content_end]
        nonempty = [item for item in content_lines if item.strip()]
        if not nonempty:
            index += 1
            continue
        minimum_indent = min(_indent_width(item) for item in nonempty)
        body_lines = [
            item.expandtabs(8)[minimum_indent:]
            if item.strip()
            else ""
            for item in content_lines
        ]
        while body_lines and not body_lines[0]:
            body_lines.pop(0)
        while body_lines and not body_lines[-1]:
            body_lines.pop()
        language = (
            directive.group("lang").strip().lower() if directive else ""
        )
        records.append((index, content_end, language, "\n".join(body_lines)))
        index = content_end
    return records


def _rst_heading_records(
    text: str,
) -> list[tuple[int, int, int, int, str]]:
    lines = text.splitlines()
    code_lines = {
        line_index
        for start, end, _, _ in _rst_code_block_records(text)
        for line_index in range(start, end)
    }
    raw_headings: list[tuple[int, int, int, str, tuple[str, bool]]] = []
    index = 0
    while index < len(lines):
        if index in code_lines:
            index += 1
            continue
        line = lines[index]
        overline = RST_ADORNMENT.match(line)
        if (
            overline
            and index + 2 < len(lines)
            and index + 1 not in code_lines
            and index + 2 not in code_lines
        ):
            title = lines[index + 1]
            underline = RST_ADORNMENT.match(lines[index + 2])
            if (
                title.strip()
                and underline
                and underline.group(1) == overline.group(1)
                and underline.group(2) == overline.group(2)
                and len(lines[index + 2].strip()) >= len(title.strip())
            ):
                raw_headings.append(
                    (
                        index,
                        index + 1,
                        index + 3,
                        title.strip(),
                        (overline.group(2), True),
                    )
                )
                index += 3
                continue
        if lines[index].strip() and index + 1 < len(lines):
            underline = RST_ADORNMENT.match(lines[index + 1])
            if (
                underline
                and not RST_ADORNMENT.match(line)
                and not line.lstrip().startswith("..")
                and index + 1 not in code_lines
                and len(lines[index + 1].strip()) >= len(line.strip())
            ):
                raw_headings.append(
                    (
                        index,
                        index,
                        index + 2,
                        line.strip(),
                        (underline.group(2), False),
                    )
                )
                index += 2
                continue
        index += 1

    style_levels: dict[tuple[str, bool], int] = {}
    leveled: list[tuple[int, int, int, int, str]] = []
    for start, title_line, heading_end, title, style in raw_headings:
        level = style_levels.setdefault(style, len(style_levels) + 1)
        leveled.append((start, title_line, heading_end, level, title))
    section_ends = [len(lines)] * len(leveled)
    open_sections: list[int] = []
    for index, record in enumerate(leveled):
        level = record[3]
        while open_sections and leveled[open_sections[-1]][3] >= level:
            section_ends[open_sections.pop()] = record[0]
        open_sections.append(index)
    records: list[tuple[int, int, int, int, str]] = []
    for index, record in enumerate(leveled):
        records.append(
            (
                record[0],
                record[2],
                section_ends[index],
                record[3],
                record[4],
            )
        )
    return records


def rst_headings(text: str) -> list[str]:
    return [
        record[4]
        for record in _rst_heading_records(_visible_readme(text, "rst"))
    ]


def rst_code_blocks(text: str) -> list[tuple[str, str]]:
    return [
        (language, body)
        for _, _, language, body in _rst_code_block_records(
            _visible_readme(text, "rst")
        )
    ]


def first_paragraph_rst(text: str) -> str:
    text = _visible_readme(text, "rst")
    lines = text.splitlines()
    heading_lines = {
        line_index
        for heading in _rst_heading_records(text)
        for line_index in range(heading[0], heading[1])
    }
    code_lines = {
        line_index
        for start, end, _, _ in _rst_code_block_records(text)
        for line_index in range(start, end)
    }
    paragraph: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if (
            not stripped
            or index in heading_lines
            or index in code_lines
            or RST_ADORNMENT.match(line)
        ):
            if paragraph:
                break
            index += 1
            continue
        indentation = len(line) - len(line.lstrip(" \t"))
        if stripped.startswith((".. ", ":", "* ", "- ", "+ ")) or re.match(
            r"[0-9]+[.)] ", stripped
        ):
            if paragraph:
                break
            index += 1
            while index < len(lines):
                candidate = lines[index]
                if not candidate.strip():
                    index += 1
                    continue
                if len(candidate) - len(candidate.lstrip(" \t")) <= indentation:
                    break
                index += 1
            continue
        paragraph.append(stripped)
        index += 1
    return " ".join(paragraph)


def _rst_quickstart_block_sections(
    text: str,
) -> list[tuple[str, list[tuple[str, str]]]]:
    heading_records = _rst_heading_records(text)
    code_records = _rst_code_block_records(text)
    inline_entries = _inline_command_entries(
        text,
        [(block_start, block_end) for block_start, block_end, _, _ in code_records],
        delimiter_length=2,
    )
    selected: list[tuple[int, int, int, str]] = []
    covered_until = -1
    for start, heading_end, section_end, _, title in heading_records:
        if QUICKSTART_HEADING.search(title) is None:
            continue
        if start < covered_until:
            continue
        selected.append((start, section_end, heading_end, title))
        covered_until = section_end
    result: list[tuple[str, list[tuple[str, str]]]] = []
    block_index = 0
    inline_index = 0
    for start, section_end, heading_end, title in selected:
        while (
            block_index < len(code_records)
            and code_records[block_index][0] < heading_end
        ):
            block_index += 1
        while (
            inline_index < len(inline_entries)
            and inline_entries[inline_index][0] < heading_end
        ):
            inline_index += 1
        entries: list[tuple[int, str, str]] = []
        while (
            block_index < len(code_records)
            and code_records[block_index][0] < section_end
        ):
            block_start, _, language, body = code_records[block_index]
            if language in SHELL_LANGS:
                entries.append((block_start, language, body))
            block_index += 1
        while (
            inline_index < len(inline_entries)
            and inline_entries[inline_index][0] < section_end
        ):
            start_line, end_line, language, body = inline_entries[inline_index]
            inline_index += 1
            if end_line < section_end:
                entries.append((start_line, language, body))
        entries.sort(key=lambda entry: entry[0])
        result.append(
            (title, [(language, body) for _, language, body in entries])
        )
    return result


def rst_quickstart_sections(text: str) -> list[tuple[str, list[str]]]:
    text = _visible_readme(text, "rst")
    return [
        (title, [body for _, body in entries])
        for title, entries in _rst_quickstart_block_sections(text)
    ]


def readme_format(path: Optional[str], text: str) -> str:
    name = lname(path) if path else ""
    if name.endswith((".rst", ".rest")):
        return "rst"
    if name.endswith((".md", ".markdown")):
        return "markdown"
    if any(
        _markdown_fence_open(line) is not None
        for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ):
        return "markdown"
    if re.search(
        r"(?m)^[^\n]+\n[=~\-^_*+#<>`:'\"]{3,}[ \t]*$",
        text,
    ):
        return "rst"
    return "markdown"


def _markdown_quickstart_block_sections(
    text: str,
) -> list[tuple[str, list[tuple[str, str]]]]:
    text = _visible_readme(text, "markdown")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    headings = _markdown_heading_records(text)
    blocks = _markdown_code_block_records(text)
    section_ends = [len(lines)] * len(headings)
    open_sections: list[int] = []
    for index, (start, _, level, _) in enumerate(headings):
        while open_sections and headings[open_sections[-1]][2] >= level:
            section_ends[open_sections.pop()] = start
        open_sections.append(index)
    sections: list[tuple[int, int, int, str]] = []
    covered_until = -1
    for heading_index, (start, heading_end, level, title) in enumerate(headings):
        if QUICKSTART_HEADING.search(title) is None:
            continue
        if start < covered_until:
            continue
        section_end = section_ends[heading_index]
        sections.append((start, section_end, heading_end, title))
        covered_until = section_end

    inline_entries = _inline_command_entries(
        text, [(block_start, block_end) for block_start, block_end, _, _ in blocks]
    )

    result: list[tuple[str, list[tuple[str, str]]]] = []
    block_index = 0
    inline_index = 0
    for _, section_end, heading_end, title in sections:
        while (
            block_index < len(blocks)
            and blocks[block_index][0] < heading_end
        ):
            block_index += 1
        while (
            inline_index < len(inline_entries)
            and inline_entries[inline_index][0] < heading_end
        ):
            inline_index += 1
        entries: list[tuple[int, str, str]] = []
        while (
            block_index < len(blocks)
            and blocks[block_index][0] < section_end
        ):
            block_start, _, language, body = blocks[block_index]
            if language in SHELL_LANGS:
                entries.append((block_start, language, body))
            block_index += 1
        while (
            inline_index < len(inline_entries)
            and inline_entries[inline_index][0] < section_end
        ):
            start_line, end_line, language, body = inline_entries[inline_index]
            inline_index += 1
            if end_line < section_end:
                entries.append((start_line, language, body))
        entries.sort(key=lambda entry: entry[0])
        result.append(
            (title, [(language, body) for _, language, body in entries])
        )
    return result


def quickstart_sections(text: str) -> list[tuple[str, list[str]]]:
    return [
        (title, [body for _, body in entries])
        for title, entries in _markdown_quickstart_block_sections(text)
    ]


def first_paragraph(text: str) -> str:
    visible = _visible_readme(text, "markdown")
    lines = visible.split("\n")
    heading_lines = {
        line_index
        for start, end, _, _ in _markdown_heading_records(visible)
        for line_index in range(start, end)
    }
    code_lines = {
        line_index
        for start, end in _markdown_code_line_ranges(visible)
        for line_index in range(start, end)
    }
    paragraph: list[str] = []
    for index, line in enumerate(lines):
        if index in code_lines:
            if paragraph:
                break
            continue
        stripped = line.strip()
        if not stripped:
            if paragraph and index not in heading_lines:
                break
            continue
        if index in heading_lines:
            if paragraph:
                break
            continue
        if MARKDOWN_REFERENCE_DEFINITION.fullmatch(line):
            if paragraph:
                break
            continue
        if stripped.startswith(("#", "```", "~~~", "![", "<img", "[![", "---")):
            if paragraph:
                break
            continue
        if MARKDOWN_THEMATIC_BREAK.fullmatch(line):
            if paragraph:
                break
            continue
        paragraph.append(stripped)
    return " ".join(paragraph)


BADGE_HOSTS = (
    "shields.io",
    "badgen.net",
    "badge.fury.io",
    "codecov.io",
    "coveralls.io",
    "travis-ci.org",
    "travis-ci.com",
    "circleci.com",
    "appveyor.com",
    "codeclimate.com",
    "sonarcloud.io",
    "securityscorecards.dev",
)
MEDIA_HOSTS = (
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "loom.com",
    "asciinema.org",
)
HOSTING_HOSTS = ("pages.dev", "vercel.app", "streamlit.app")
URL_TOKEN_SEPARATOR = re.compile(r"[-_.]" )


def _host_matches(host: str, suffix: str) -> bool:
    return host == suffix or host.endswith("." + suffix)


VISUAL_EXPLICIT_EVIDENCE = (
    "product screenshot",
    "product visual",
    "real output",
    "actual output",
    "actual product",
)
VISUAL_BADGE_MARKERS = (
    "badge",
    "shield",
    "build status",
    "build-status",
    "pipeline status",
    "pipeline-status",
    "ci status",
    "ci-status",
    "coverage",
    "logo",
    "avatar",
    "contributor",
)


def _visual_marker_classification(marker: str) -> tuple[bool, bool]:
    lowered = marker.lower()
    explicit = any(
        word in lowered for word in VISUAL_EXPLICIT_EVIDENCE
    )
    disallowed = any(
        word in lowered for word in VISUAL_BADGE_MARKERS
    )
    return explicit, disallowed and not explicit


def _is_badge_or_status_url(url: str, marker: str = "") -> bool:
    marker_explicit, marker_bad = _visual_marker_classification(marker)
    url_explicit, url_bad = _visual_marker_classification(url)
    if (marker_bad or url_bad) and not (
        marker_explicit or url_explicit
    ):
        return True
    return _url_has_badge_or_status(url)


def _url_has_badge_or_status(url: str) -> bool:
    try:
        parsed = urlsplit(url.strip())
        host = (parsed.hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    if host and any(_host_matches(host, suffix) for suffix in BADGE_HOSTS):
        return True
    if re.search(r"(?i)/_apis/build/status(?:/|$)", parsed.path):
        return True
    path_segments = [
        segment.lower()
        for segment in parsed.path.split("/")
        if segment
    ]
    for segment in path_segments:
        if segment in {
            "badge",
            "badges",
            "badge.svg",
            "build-status",
            "coverage",
        }:
            return True
        if segment.endswith(".svg") and any(
            token in {"badge", "badges", "coverage"}
            for token in URL_TOKEN_SEPARATOR.split(segment)
        ):
            return True
    return False


def _visible_readme_evidence(
    text: str, format_hint: Optional[str] = None
) -> str:
    return _masked_readme_code(text, format_hint)


def _is_demo_evidence_url(raw: str) -> bool:
    try:
        parsed = urlsplit(raw)
        host = (parsed.hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    if not host:
        return False
    if _is_badge_or_status_url(raw):
        return False
    if any(
        _host_matches(host, suffix)
        for suffix in ("github.com", "gitlab.com", "bitbucket.org")
    ):
        return False
    path_segments = [
        segment.lower()
        for segment in parsed.path.split("/")
        if segment
    ]
    if any(_host_matches(host, suffix) for suffix in MEDIA_HOSTS):
        return True
    if any(_host_matches(host, suffix) for suffix in HOSTING_HOSTS):
        return True
    if any(
        URL_TOKEN_SEPARATOR.split(label).count("demo")
        or URL_TOKEN_SEPARATOR.split(label).count("playground")
        for label in host.split(".")
    ):
        return True
    tokens = [
        token
        for part in path_segments
        for token in URL_TOKEN_SEPARATOR.split(part.lower())
        if token
    ]
    return "demo" in tokens or "playground" in tokens


def has_demo_url(text: str, format_hint: Optional[str] = None) -> bool:
    format_kind = format_hint or readme_format(None, text)
    visible = _visible_readme_evidence(text, format_kind)
    seen_destinations: set[str] = set()
    if format_kind != "rst":
        destinations = _markdown_used_reference_destinations(visible)
    else:
        destinations = _rst_used_reference_destinations(visible)
    for destination in destinations:
        if destination in seen_destinations:
            continue
        seen_destinations.add(destination)
        if destination.lower().startswith(("http://", "https://")):
            if _is_demo_evidence_url(destination):
                return True
    visible = _strip_rendered_reference_definitions(visible, format_kind)
    for match in re.finditer(
        r"""(?i)https?://[^\s<>"'`)\]]+""", visible
    ):
        raw = match.group(0).rstrip(".,;:!?")
        if raw in seen_destinations:
            continue
        seen_destinations.add(raw)
        if _is_demo_evidence_url(raw):
            return True
    return False


def _rst_visual_images(text: str) -> list[tuple[str, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    code_lines = {
        line_index
        for start, end, _, _ in _rst_code_block_records(text)
        for line_index in range(start, end)
    }
    directive = re.compile(
        r"^(?P<indent>[ \t]*)\.\.[ \t]+(?:image|figure)::[ \t]*(?P<target>.*)$",
        re.IGNORECASE,
    )
    images: list[tuple[str, str]] = []
    index = 0
    while index < len(lines):
        match = directive.match(lines[index])
        if index in code_lines or not match:
            index += 1
            continue
        base_indent = _indent_width(match.group("indent"))
        block: list[str] = []
        cursor = index + 1
        while cursor < len(lines):
            candidate = lines[cursor]
            if candidate.strip() and _indent_width(candidate) <= base_indent:
                break
            block.append(candidate)
            cursor += 1
        target = match.group("target").strip()
        option_start = 0
        if not target:
            while option_start < len(block):
                candidate = block[option_start].strip()
                if not candidate:
                    option_start += 1
                    continue
                if candidate.startswith(":"):
                    break
                target_parts: list[str] = []
                while option_start < len(block):
                    candidate = block[option_start].strip()
                    if not candidate or candidate.startswith(":"):
                        break
                    target_parts.append(candidate)
                    option_start += 1
                target = " ".join(target_parts)
                break
        alt = ""
        for candidate in block[option_start:]:
            alt_match = re.match(
                r"^[ \t]*:alt:[ \t]*(.*)$", candidate, re.IGNORECASE
            )
            if alt_match:
                alt = alt_match.group(1).strip()
                break
        if target:
            images.append((target, alt))
        index = max(cursor, index + 1)
    return images


MARKDOWN_REFERENCE_DEFINITION = re.compile(
    r"^[ ]{0,3}\[([^\]\r\n]+)\]:[ \t]*"
    r"(?:<([^<>\r\n]+)>|([^ \t\r\n<>]+))"
    r"(?:[ \t]+(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|\([^()\r\n]*\)))?[ \t]*$",
    flags=re.MULTILINE,
)
MARKDOWN_REFERENCE_IMAGE = re.compile(
    r"(?<!\\)(?:\\\\)*!\[([^\[\]\r\n]*)\](?:\[([^\[\]\r\n]*)\])?(?![(\[])"
)
MARKDOWN_REFERENCE_LINK = re.compile(
    r"(?<!!)(?<!\\)\[([^\[\]\r\n]+)\]"
    r"(?:\[([^\[\]\r\n]*)\])?(?![(\[])"
)
PROOF_MEDIA_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".mp4",
    ".webm",
)
VISIBLE_IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
}
PROOF_HTML_INTERNAL_SEGMENTS = {
    "_templates",
    "_static",
    "_build",
    "_site",
    "templates",
    "themes",
    "layouts",
    "partials",
    "includes",
    "build",
    "dist",
    "node_modules",
}
PROOF_HTML_DEMO_TOKENS = {
    "demo",
    "example",
    "examples",
    "playground",
    "preview",
    "sample",
    "samples",
}


def _is_proof_asset_path(path: str) -> bool:
    lowered = path.lower()
    if not lowered.startswith(("examples/", "assets/", "docs/")):
        return False
    if lowered.endswith(PROOF_MEDIA_EXTENSIONS):
        return True
    if not lowered.endswith(".html"):
        return False
    segments = [segment for segment in lowered.split("/") if segment]
    if any(
        segment in PROOF_HTML_INTERNAL_SEGMENTS
        for segment in segments[:-1]
    ):
        return False
    tokens = [
        token
        for segment in segments
        for token in re.split(r"[^a-z0-9]+", segment)
        if token
    ]
    return any(token in PROOF_HTML_DEMO_TOKENS for token in tokens)


def _markdown_reference_destinations(visible: str) -> dict[str, str]:
    destinations: dict[str, str] = {}
    for match in MARKDOWN_REFERENCE_DEFINITION.finditer(visible):
        label = re.sub(r"\s+", " ", match.group(1)).strip().casefold()
        if not label or label in destinations:
            continue
        destinations[label] = match.group(2) or match.group(3)
    return destinations


def _markdown_used_reference_destinations(visible: str) -> list[str]:
    definitions = _markdown_reference_destinations(visible)
    if not definitions:
        return []
    without_definitions = MARKDOWN_REFERENCE_DEFINITION.sub(
        lambda match: _mask_source_chunk(match.group(0)), visible
    )
    used: list[str] = []
    for match in MARKDOWN_REFERENCE_LINK.finditer(without_definitions):
        text_label, reference_label = match.groups()
        label = (
            reference_label
            if reference_label is not None and reference_label.strip()
            else text_label
        )
        normalized = re.sub(r"\s+", " ", label).strip().casefold()
        destination = definitions.get(normalized)
        if destination is not None:
            used.append(destination)
    return used


def _normalize_rst_target(label: str) -> str:
    return re.sub(r"\s+", " ", label).strip().casefold()


def _rst_target_definitions(
    visible: str,
) -> tuple[dict[str, str], list[str]]:
    named: dict[str, str] = {}
    anonymous: list[str] = []
    for match in RST_TARGET_DEFINITION.finditer(visible):
        label = _normalize_rst_target(match.group("label"))
        destination = match.group("target").strip()
        if destination.startswith("<") and destination.endswith(">"):
            destination = destination[1:-1]
        if label == "_":
            anonymous.append(destination)
        elif label:
            named.setdefault(label, destination)
    for match in RST_ANONYMOUS_TARGET_DEFINITION.finditer(visible):
        destination = match.group("target").strip()
        if destination.startswith("<") and destination.endswith(">"):
            destination = destination[1:-1]
        anonymous.append(destination)
    return named, anonymous


def _rst_used_reference_destinations(visible: str) -> list[str]:
    named, anonymous = _rst_target_definitions(visible)
    if not named and not anonymous:
        return []
    without_definitions = "\n".join(
        _mask_source_chunk(line)
        if (
            RST_TARGET_DEFINITION.fullmatch(line)
            or RST_ANONYMOUS_TARGET_DEFINITION.fullmatch(line)
        )
        else line
        for line in visible.split("\n")
    )

    resolved_targets: dict[str, str] = {}

    def resolve_indirect(destination: str) -> str:
        current = destination
        if not current.endswith("_") or re.match(r"(?i)^https?://", current):
            return current
        normalized = _normalize_rst_target(current.rstrip("_"))
        pending: list[str] = []
        visited: set[str] = set()
        resolved = ""
        while True:
            cached = resolved_targets.get(normalized)
            if cached is not None:
                resolved = cached
                break
            if not normalized or normalized in visited:
                break
            visited.add(normalized)
            pending.append(normalized)
            target = named.get(normalized)
            if target is None:
                break
            current = target
            if not current.endswith("_") or re.match(
                r"(?i)^https?://", current
            ):
                resolved = current
                break
            normalized = _normalize_rst_target(current.rstrip("_"))
        for label in pending:
            resolved_targets[label] = resolved
        return resolved

    used: list[str] = []
    anonymous_index = 0
    for match in RST_REFERENCE_LINK.finditer(without_definitions):
        phrase = match.group("phrase")
        if phrase is not None:
            content = phrase.strip()
            label, separator, target = content.rpartition("<")
            if separator and target.endswith(">"):
                embedded = target[:-1].strip()
                if re.match(r"(?i)^https?://", embedded):
                    used.append(embedded)
                    continue
                normalized = _normalize_rst_target(
                    embedded.rstrip("_")
                )
            else:
                normalized = _normalize_rst_target(content)
            is_anonymous = len(match.group("phrase_under")) >= 2
        else:
            normalized = _normalize_rst_target(match.group("simple"))
            is_anonymous = len(match.group("simple_under")) >= 2
        if is_anonymous:
            if anonymous_index < len(anonymous):
                used.append(resolve_indirect(anonymous[anonymous_index]))
            anonymous_index += 1
        else:
            destination = named.get(normalized)
            if destination is not None:
                used.append(resolve_indirect(destination))
    return used


def has_non_badge_visual(
    text: str,
    files: Iterable[str],
    format_hint: Optional[str] = None,
) -> bool:
    local_files = set(files)
    format_kind = format_hint or readme_format(None, text)
    visible = _visible_readme_evidence(text, format_kind)
    reference_destinations = (
        _markdown_reference_destinations(visible)
        if format_kind == "markdown"
        else {}
    )

    def usable(url: str) -> bool:
        trimmed = url.strip().split("#", 1)[0].split("?", 1)[0]
        if trimmed.startswith("//"):
            remote = "https:" + trimmed
        elif re.match(r"(?i)^https?://", trimmed):
            remote = trimmed
        else:
            remote = None
        if remote is not None:
            try:
                parsed = urlsplit(remote)
                host = parsed.hostname or ""
            except ValueError:
                return False
            if parsed.scheme.lower() not in {"http", "https"}:
                return False
            if not host or any(character.isspace() for character in host):
                return False
            if host.strip(".") == "":
                return False
            return True
        if trimmed.startswith(("data:", "mailto:")):
            return False
        try:
            decoded = unquote(trimmed, errors="strict")
        except UnicodeDecodeError:
            return False
        if "\x00" in decoded:
            return False
        if posixpath.splitext(decoded.lower())[1] not in VISIBLE_IMAGE_EXTENSIONS:
            return False
        relative = posixpath.normpath(decoded.lstrip("/"))
        return (
            not relative.startswith("../")
            and relative not in {".", ".."}
            and relative in local_files
        )

    if format_kind == "markdown":
        for alt, url in _markdown_inline_image_destinations(visible):
            decoded_url = html.unescape(url)
            marker = alt + " " + decoded_url
            if not _is_badge_or_status_url(decoded_url, marker) and usable(
                decoded_url
            ):
                return True
        reference_cache: dict[
            str, tuple[str, bool, bool, bool, bool]
        ] = {}
        for match in MARKDOWN_REFERENCE_IMAGE.finditer(visible):
            alt, explicit_label = match.groups()
            label = explicit_label if explicit_label else alt
            normalized = re.sub(r"\s+", " ", label).strip().casefold()
            url = reference_destinations.get(normalized)
            if url is None:
                continue
            cached = reference_cache.get(normalized)
            if cached is None:
                decoded_url = html.unescape(url)
                url_explicit, url_bad = _visual_marker_classification(
                    decoded_url
                )
                cached = (
                    decoded_url,
                    usable(decoded_url),
                    url_explicit,
                    url_bad,
                    _url_has_badge_or_status(decoded_url),
                )
                reference_cache[normalized] = cached
            (
                _,
                destination_usable,
                url_explicit,
                url_bad,
                structurally_bad,
            ) = cached
            marker = f"{alt} {label}"
            marker_explicit, marker_bad = _visual_marker_classification(
                marker
            )
            if (
                not structurally_bad
                and not (
                    (marker_bad or url_bad)
                    and not (marker_explicit or url_explicit)
                )
                and destination_usable
            ):
                return True
    if format_kind in {"markdown", "html"}:
        for tag in re.findall(
            r"<img\b[^<>]*>", visible, flags=re.IGNORECASE
        ):
            source = re.search(
                r"""(?<![A-Za-z0-9_:\-])src(?![A-Za-z0-9_:\-])"""
                r"""[ \t]*=[ \t]*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""",
                tag,
                flags=re.IGNORECASE,
            )
            if not source:
                continue
            url = next(
                group for group in source.groups() if group is not None
            )
            decoded_url = html.unescape(url)
            alt_match = re.search(
                r"""(?<![A-Za-z0-9_:\-])alt(?![A-Za-z0-9_:\-])"""
                r"""[ \t]*=[ \t]*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""",
                tag,
                flags=re.IGNORECASE,
            )
            alt = (
                next(
                    (
                        group
                        for group in alt_match.groups()
                        if group is not None
                    ),
                    "",
                )
                if alt_match
                else ""
            )
            if (
                not _is_badge_or_status_url(
                    decoded_url, f"{alt} {decoded_url}"
                )
                and usable(decoded_url)
            ):
                return True
    if format_kind == "rst":
        for url, alt in _rst_visual_images(visible):
            marker = f"{alt} {url}"
            if (
                not _is_badge_or_status_url(url, marker)
                and usable(url)
            ):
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


def _toml_assignment(line: str) -> Optional[tuple[str, str]]:
    stripped = line.lstrip(" \t")
    if not stripped or stripped.startswith("#"):
        return None
    equals = stripped.find("=")
    if equals <= 0:
        return None
    key = stripped[:equals].rstrip(" \t")
    if not key:
        return None
    return key, stripped[equals + 1 :].lstrip(" \t")


SUPPORT_URL_KEY = re.compile(
    r"(?:issues?|bugs?|bug[-_ ]?tracker|issue[-_ ]?tracker|"
    r"support|security|help|contact|forum|chat)",
    re.IGNORECASE,
)
SUPPORT_TOML_SECTIONS = {"project.urls", "tool.poetry.urls"}


def _toml_key_name(raw_key: str) -> str:
    key = raw_key.strip()
    if len(key) >= 2 and key[0] == key[-1] == '"':
        try:
            decoded = json.loads(key)
            if isinstance(decoded, str):
                return decoded
        except (ValueError, RecursionError):
            return key[1:-1]
    if len(key) >= 2 and key[0] == key[-1] == "'":
        return key[1:-1]
    return key


def _find_toml_nonempty_field(
    text: str,
    sections: Optional[set[str]],
    matches_key: Callable[[str], bool],
) -> Optional[tuple[str, str]]:
    lines = text.splitlines()
    section_pattern = re.compile(r"^[ \t]*\[([^\[\]]+)\][ \t]*(?:#.*)?$")
    array_section_pattern = re.compile(
        r"^[ \t]*\[\[([^\[\]]+)\]\][ \t]*(?:#.*)?$"
    )
    current_section = ""
    multiline_delimiter: Optional[str] = None
    index = 0
    while index < len(lines):
        line = lines[index]
        if multiline_delimiter is not None:
            if multiline_delimiter in line:
                multiline_delimiter = None
            index += 1
            continue

        assignment = _toml_assignment(line)
        if assignment is not None:
            _, assigned_value = assignment
            if assigned_value.startswith(('"""', "'''")):
                delimiter = assigned_value[:3]
                if delimiter not in assigned_value[3:]:
                    multiline_delimiter = delimiter

        array_section = array_section_pattern.match(line)
        if array_section:
            current_section = "[[" + array_section.group(1).strip().lower() + "]]"
            index += 1
            continue
        section = section_pattern.match(line)
        if section:
            current_section = section.group(1).strip().lower()
            index += 1
            continue
        if (
            assignment is None
            or (sections is not None and current_section not in sections)
        ):
            index += 1
            continue
        field = _toml_key_name(assignment[0])
        if not matches_key(field):
            index += 1
            continue
        raw = assignment[1]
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
            multiline_delimiter = None
            if value.strip():
                return current_section, field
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
                    return current_section, field
        elif raw.startswith("'"):
            closing = raw.find("'", 1)
            if closing >= 0 and raw[1:closing].strip():
                return current_section, field
        index += 1
    return None


def toml_has_nonempty_field(
    text: str, field: str, sections: Optional[set[str]] = None
) -> bool:
    return (
        _find_toml_nonempty_field(
            text,
            sections,
            lambda found: found == field,
        )
        is not None
    )


def manifest_support_evidence(
    root: Path,
    files: list[str],
    reader: Callable[[Path, str], str] = read_text,
) -> str:
    pyproject = exact_file(files, "pyproject.toml")
    if pyproject:
        found = _find_toml_nonempty_field(
            reader(root, pyproject),
            SUPPORT_TOML_SECTIONS,
            lambda key: SUPPORT_URL_KEY.fullmatch(key) is not None,
        )
        if found:
            section, field = found
            return f"{pyproject}: {section} {field}"

    package_json = exact_file(files, "package.json")
    if package_json:
        try:
            data = json.loads(reader(root, package_json))
        except (ValueError, TypeError, AttributeError, RecursionError):
            data = None
        if isinstance(data, dict):
            bugs = data.get("bugs")
            if isinstance(bugs, str) and bugs.strip():
                return f"{package_json}: bugs"
            if isinstance(bugs, dict):
                for field in ("url", "email"):
                    value = bugs.get(field)
                    if isinstance(value, str) and value.strip():
                        return f"{package_json}: bugs.{field}"

    composer_json = exact_file(files, "composer.json")
    if composer_json:
        try:
            data = json.loads(reader(root, composer_json))
        except (ValueError, TypeError, AttributeError, RecursionError):
            data = None
        if isinstance(data, dict):
            support = data.get("support")
            if isinstance(support, dict):
                for field in ("issues", "security", "forum", "chat", "email"):
                    value = support.get(field)
                    if isinstance(value, str) and value.strip():
                        return f"{composer_json}: support.{field}"
    return ""


def exact_file(files: Iterable[str], name: str) -> Optional[str]:
    target = name.lower()
    return first_match(files, lambda path: path.lower() == target)


def is_nested_manifest_path(path: str) -> bool:
    return "/" in path and lname(path) in NESTED_MANIFEST_NAMES


def read_manifest(
    root: Path,
    files: list[str],
    reader: Callable[[Path, str], str] = read_text,
) -> tuple[bool, bool, str]:
    """Return (manifest exists, name and description found, evidence)."""
    incomplete: Optional[str] = None

    skill = exact_file(files, "SKILL.md")
    if skill:
        meta = frontmatter(reader(root, skill))
        if meta.get("name") and meta.get("description"):
            return True, True, skill
        incomplete = incomplete or skill

    package_json = exact_file(files, "package.json")
    if package_json:
        try:
            data = json.loads(reader(root, package_json))
            if nonempty_json_fields(data, ("name", "description")):
                return True, True, package_json
        except (ValueError, TypeError, AttributeError, RecursionError):
            pass
        incomplete = incomplete or package_json

    composer_json = exact_file(files, "composer.json")
    if composer_json:
        try:
            data = json.loads(reader(root, composer_json))
            if nonempty_json_fields(data, ("name", "description")):
                return True, True, composer_json
        except (ValueError, TypeError, AttributeError, RecursionError):
            pass
        incomplete = incomplete or composer_json

    for candidate, sections in (
        ("pyproject.toml", {"project", "tool.poetry"}),
        ("cargo.toml", {"package"}),
    ):
        found = exact_file(files, candidate)
        if found:
            text = reader(root, found)
            if toml_has_nonempty_field(
                text, "name", sections
            ) and toml_has_nonempty_field(
                text, "description", sections
            ):
                return True, True, found
            incomplete = incomplete or found

    for candidate in (
        "plugin.json",
        ".codex-plugin/plugin.json",
        ".github/plugin/plugin.json",
        ".plugin/plugin.json",
        ".claude-plugin/plugin.json",
    ):
        found = exact_file(files, candidate)
        if found:
            try:
                data = json.loads(reader(root, found))
                if nonempty_json_fields(data, ("name", "description")):
                    return True, True, found
            except (ValueError, TypeError, AttributeError, RecursionError):
                pass
            incomplete = incomplete or found

    setup_cfg = exact_file(files, "setup.cfg")
    if setup_cfg:
        meta: dict[str, str] = {}
        in_metadata = False
        for raw_line in reader(root, setup_cfg).splitlines():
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
            tree = ast.parse(reader(root, setup_py))
        except (SyntaxError, ValueError, MemoryError, RecursionError):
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

    for candidate in ("go.mod", "gemfile"):
        found = exact_file(files, candidate)
        if found:
            incomplete = incomplete or found
    return bool(incomplete), False, incomplete or ""


def command_line(
    body: str,
    require_known_command: bool,
    prompt_only: bool = False,
) -> Optional[str]:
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
        prompted = bool(PROMPT_PREFIX.match(line))
        line = re.sub(r"^(?:\$\s+|>\s+)", "", line)
        command = line
        records = _shell_word_records(line)
        if records is not None:
            assignment_count = 0
            while (
                assignment_count < len(records)
                and _is_shell_assignment(records[assignment_count][2])
            ):
                assignment_count += 1
            if assignment_count == len(records):
                continue
            if assignment_count:
                command = line[records[assignment_count][0] :]
        if require_known_command or (prompt_only and not prompted):
            if COMMAND_HINT.match(command):
                return line
            continue
        match = re.match(
            r"^(?P<executable>[A-Za-z][A-Za-z0-9_.+-]*|(?:\.{1,2}/)[^\s]+)"
            r"(?:\s+(?P<arguments>.+))?$",
            command,
            flags=re.DOTALL,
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


INLINE_NO_ARGUMENT_COMMANDS = {
    "nox",
    "phpunit",
    "pytest",
    "rspec",
    "tox",
}
INLINE_PROSE_HEADS = {
    "and",
    "choose",
    "copy",
    "follow",
    "install",
    "note",
    "open",
    "or",
    "read",
    "require",
    "requires",
    "run",
    "see",
    "start",
    "then",
    "use",
    "visit",
}
INLINE_VERSION_ARGUMENT = re.compile(
    r"^(?:(?:[~^<>!=]=?|[vV]))?[0-9]+(?:\.[0-9A-Za-z-]+)*"
    r"(?:\+[A-Za-z0-9.-]+)?$"
)
INLINE_PREREQUISITE_CUE = re.compile(
    r"""(?ix)(?:
        \brequires?\b
        | \brequired\b
        | \bprerequisites?\b
        | \bneeds?\b
        | \bdependencies\b
        | \bdependency\b
        | \bassumes?\b
        | \bmust[ \t]+have\b
        | \bto[ \t]+run[ \t]+this\b
    )"""
)
INLINE_REQUIREMENT_TAIL = re.compile(
    r"""(?ix)^(?:
        (?:version[ \t]+)?v?[0-9]+(?:[.+\-][0-9A-Za-z]+)*(?:[ \t]*\+)?
        (?=$|[\s,.;:])
        | at[ \t]+least\b
        | minimum\b
        | or[ \t]+(?:later|newer|higher)\b
        | is[ \t]+(?:a[ \t]+)?(?:required|needed)\b
        | (?:a[ \t]+)?(?:required|needed)(?:[ \t]+dependency)?\b
        | prerequisite\b
    )"""
)


def _inline_command_candidate(
    body: str,
    prose_prefix: str = "",
    prose_suffix: str = "",
    context_truncated: bool = False,
) -> Optional[str]:
    if context_truncated:
        return None
    clause = re.split(r"[.!?;]\s+", prose_prefix)[-1]
    if INLINE_PREREQUISITE_CUE.search(clause) is not None:
        return None
    suffix = prose_suffix.lstrip(" \t\r`")[:120]
    if INLINE_REQUIREMENT_TAIL.match(suffix) is not None:
        return None
    found = command_line(body, require_known_command=False)
    if found is None:
        return None
    records = _shell_word_records(found)
    if records is None:
        return None
    command_index = 0
    while (
        command_index < len(records)
        and _is_shell_assignment(records[command_index][2])
    ):
        command_index += 1
    if command_index >= len(records):
        return None
    executable = records[command_index][2]
    executable_lower = _command_basename(executable)
    if executable_lower is None or executable_lower in INLINE_PROSE_HEADS:
        return None
    arguments = records[command_index + 1 :]
    if not arguments:
        if executable.startswith(("./", "../")):
            return found
        if executable_lower in INLINE_NO_ARGUMENT_COMMANDS:
            return found
        return None
    first_argument = arguments[0][2].lower()
    if first_argument in PROSE_CONNECTORS:
        return None
    if INLINE_VERSION_ARGUMENT.fullmatch(first_argument):
        return None
    return found


def first_runnable_command(
    blocks: Iterable[Union[str, tuple[str, str]]],
) -> Optional[str]:
    entries: list[tuple[Optional[str], str]] = []
    for block in blocks:
        if isinstance(block, tuple):
            entries.append((block[0], block[1]))
        else:
            entries.append((None, block))
    for language, body in entries:
        if language == INLINE_CODE_LANGUAGE:
            continue
        found = command_line(body, require_known_command=True)
        if found:
            return "[REDACTED]" if language == "cmd" else found
    for language, body in entries:
        if language == INLINE_CODE_LANGUAGE:
            found = _inline_command_candidate(body)
            if found:
                return found
            continue
        if language is None or language in PERMISSIVE_SHELL_LANGS:
            found = command_line(body, require_known_command=False)
        else:
            found = command_line(
                body, require_known_command=False, prompt_only=True
            )
        if found:
            return "[REDACTED]" if language == "cmd" else found
    return None


def _has_runnable_command(
    blocks: Iterable[Union[str, tuple[str, str]]],
) -> bool:
    entries: list[tuple[Optional[str], str]] = []
    for block in blocks:
        if isinstance(block, tuple):
            entries.append((block[0], block[1]))
        else:
            entries.append((None, block))

    for language, body in entries:
        if language == INLINE_CODE_LANGUAGE:
            continue
        if command_line(body, require_known_command=True):
            return True
    for language, body in entries:
        if language == INLINE_CODE_LANGUAGE:
            if _inline_command_candidate(body):
                return True
        elif language is None or language in PERMISSIVE_SHELL_LANGS:
            if command_line(body, require_known_command=False):
                return True
        elif command_line(
            body, require_known_command=False, prompt_only=True
        ):
            return True
    return False


TEST_COMMAND_HEADS = {
    "pytest",
    "rspec",
    "phpunit",
    "tox",
    "nox",
    "npm",
    "node",
    "pnpm",
    "yarn",
    "cargo",
    "go",
    "dotnet",
    "mvn",
    "gradle",
    "gradlew",
    "make",
    "just",
}
PROSE_CONNECTORS = {
    "allows",
    "and",
    "are",
    "can",
    "comes",
    "for",
    "from",
    "helps",
    "in",
    "is",
    "lets",
    "or",
    "provides",
    "requires",
    "runs",
    "should",
    "supports",
    "to",
    "uses",
    "was",
    "were",
    "will",
    "with",
}


def _looks_like_test_arguments(words: list[str], start: int) -> bool:
    if start >= len(words):
        return True
    return words[start] not in PROSE_CONNECTORS


def _documented_test_command(
    segment: str, depth: int = 0
) -> Optional[str]:
    token = _command_token(segment, depth)
    if token is None:
        return None
    command, command_start, _ = token
    if command not in TEST_COMMAND_HEADS and not _is_python_command(command):
        return None
    command_text = segment[command_start:]
    records = _shell_word_records(command_text, depth + 1)
    if records is None or not records:
        return None
    words = [record[2].lower() for record in records]
    if _command_basename(records[0][2]) != command:
        return None
    matched = False
    argument_start = 1
    if command in {"pytest", "rspec", "phpunit", "tox", "nox"}:
        matched = True
    elif _is_python_command(command):
        if (
            len(words) >= 3
            and words[1] == "-m"
            and words[2] in {"pytest", "unittest"}
        ):
            matched = True
            argument_start = 3
    elif command in {"npm", "pnpm", "yarn"}:
        if len(words) >= 2 and words[1] == "test":
            matched = True
            argument_start = 2
        elif (
            len(words) >= 3 and words[1] == "run" and words[2] == "test"
        ):
            matched = True
            argument_start = 3
    elif command == "node":
        separator = (
            words.index("--", 1)
            if "--" in words[1:]
            else len(words)
        )
        for index in range(1, separator):
            if words[index] in {"--test", "--test-only"}:
                matched = True
                argument_start = index + 1
                break
    elif len(words) >= 2 and words[1] == "test":
        matched = True
        argument_start = 2
    if not matched or not _looks_like_test_arguments(words, argument_start):
        return None
    return command_text.strip()


def _shell_text_has_test_command(
    text: str, trust_prose: bool = False
) -> Optional[str]:
    text = _mask_shell_heredoc_bodies(text)
    for raw_line in _shell_continuation_lines(text):
        line = raw_line.strip()
        if not line or line.startswith(("#", "//")):
            continue
        prompted = bool(PROMPT_PREFIX.match(line))
        line = re.sub(r"^(?:\$\s+|>\s+)", "", line)
        for start, end in _command_segments(line):
            segment = line[start:end].strip()
            if not segment:
                continue
            if not trust_prose and not prompted:
                token = _command_token(segment)
                if token is None:
                    continue
                command, command_start, _ = token
                records = _shell_word_records(segment[command_start:])
                if records is not None:
                    words = [record[2].lower() for record in records]
                    if words and words[0] in PROSE_CONNECTORS:
                        continue
                    if len(words) >= 2 and words[1] in PROSE_CONNECTORS:
                        continue
            found = _documented_test_command(segment)
            if found:
                return found
    return None


def readme_has_test_command(
    text: str, format_hint: Optional[str] = None
) -> bool:
    format_kind = format_hint or readme_format(None, text)
    visible = _visible_readme(text, format_kind)
    block_ranges: list[tuple[int, int]] = []
    blocks: list[tuple[str, str]] = []
    if format_kind == "rst":
        records = _rst_code_block_records(visible)
        block_ranges = [(start, end) for start, end, _, _ in records]
        blocks = [
            (language, body)
            for _, _, language, body in records
            if language in SHELL_LANGS
        ]
    else:
        records = _markdown_code_block_records(visible)
        block_ranges = [(start, end) for start, end, _, _ in records]
        blocks = [
            (language, body)
            for _, _, language, body in records
            if language in SHELL_LANGS
        ]
    for _, body in blocks:
        if _shell_text_has_test_command(body, trust_prose=True):
            return True
    inline_delimiter_length = 2 if format_kind == "rst" else None
    inline_entries = _inline_command_entries(
        visible,
        block_ranges,
        delimiter_length=inline_delimiter_length,
    )
    for _, _, _, body in inline_entries:
        if _shell_text_has_test_command(body, trust_prose=True):
            return True
    for line in _masked_readme_code(visible, format_kind).split("\n"):
        if line.strip():
            candidate = line.strip()
            if PROMPT_PREFIX.match(candidate):
                if _shell_text_has_test_command(
                    candidate, trust_prose=True
                ):
                    return True
            elif _shell_text_has_test_command(candidate):
                return True
    return False


def _workflow_if_is_static_false(raw: str) -> bool:
    value = _yaml_scalar_value(raw)
    if not value:
        bare = raw.split("#", 1)[0].strip()
        return bare.casefold() == "false"
    condition = value.strip()
    if condition.casefold() == "false":
        return True
    compact = re.sub(r"\s+", "", condition)
    if compact.startswith("${{") and compact.endswith("}}"):
        expression = compact[3:-2].casefold()
        return expression in {"false", "!true"}
    return False


def workflow_has_runnable_step(text: str) -> bool:
    lines = text.splitlines()
    # Nodes are [column, key, statically_disabled, kind].
    stack: list[list[object]] = []
    candidates: list[tuple[list[object], ...]] = []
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
        raw_indent = len(key_match.group("indent"))
        key_column = key_match.start("key")
        sequence_entry = key_column > raw_indent
        logical_column = raw_indent if sequence_entry else key_column
        while stack and int(stack[-1][0]) >= logical_column:
            stack.pop()
        if sequence_entry:
            stack.append([raw_indent, "__step__", False, "step"])

        key = key_match.group("key")
        raw_value = key_match.group("value").lstrip(" \t")
        if (
            key == "if"
            and stack
            and stack[-1][3] in {"step", "job"}
            and _workflow_if_is_static_false(raw_value)
        ):
            stack[-1][2] = True

        match = WORKFLOW_RUN_KEY.match(line)
        parents = [node[1] for node in stack]
        if (
            match
            and key == "run"
            and len(stack) >= 2
            and stack[-1][3] == "step"
            and stack[-2][1] == "steps"
            and "jobs" in parents
        ):
            runnable = False
            if BLOCK_SCALAR.fullmatch(raw_value):
                cursor = index + 1
                while cursor < len(lines):
                    candidate = lines[cursor]
                    if not candidate.strip():
                        cursor += 1
                        continue
                    indent = len(
                        candidate
                    ) - len(candidate.lstrip(" \t"))
                    if indent <= key_column:
                        break
                    content = candidate.strip()
                    if content and not content.startswith("#"):
                        runnable = True
                        break
                    cursor += 1
            else:
                scalar = _yaml_scalar_value(raw_value)
                runnable = bool(
                    scalar and not scalar.lstrip().startswith("#")
                )
            if runnable:
                candidates.append(tuple(stack))

        kind = (
            "job"
            if stack and stack[-1][1] == "jobs"
            else "mapping"
        )
        stack.append([key_column, key, False, kind])
        if BLOCK_SCALAR.fullmatch(raw_value):
            block_scalar_column = key_column
    return any(
        all(not bool(node[2]) for node in candidate)
        for candidate in candidates
    )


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


def git_tag_metadata(
    root: Path,
    reader: Optional[Callable[[Path, str], str]] = None,
    checked: bool = False,
) -> tuple[list[str], bool]:
    if not _supports_anchored_reads():
        try:
            git_info = (root / ".git").lstat()
        except OSError:
            return [], False
        return [], not stat.S_ISDIR(git_info.st_mode) or stat.S_ISLNK(
            git_info.st_mode
        )
    try:
        root_descriptor = _open_anchored_directory(root, ())
    except RepositoryAccessError:
        if checked:
            raise
        return [], False
    try:
        tags, warning = _git_tag_metadata_from_fd(
            root,
            root_descriptor,
            reader=reader,
            checked=checked,
        )
        return tags, warning is not None
    finally:
        os.close(root_descriptor)


def _loose_git_tag_paths_from_fd(
    root_descriptor: int,
) -> tuple[list[str], Optional[str]]:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    current_descriptor = root_descriptor
    owns_descriptor = False
    try:
        for component in (".git", "refs", "tags"):
            try:
                before = os.stat(
                    component,
                    dir_fd=current_descriptor,
                    follow_symlinks=False,
                )
            except OSError as error:
                if error.errno in {errno.ENOENT, errno.ENOTDIR}:
                    return [], None
                return [], "loose tag metadata cannot be inspected safely"
            if stat.S_ISLNK(before.st_mode):
                return (
                    [],
                    "loose tag metadata path is a symlink and is not followed",
                )
            if not stat.S_ISDIR(before.st_mode):
                return [], "loose tag metadata path is not a directory"
            next_descriptor = -1
            try:
                next_descriptor = os.open(
                    component, flags, dir_fd=current_descriptor
                )
                after = os.fstat(next_descriptor)
            except OSError as error:
                if next_descriptor >= 0:
                    os.close(next_descriptor)
                if error.errno in {errno.ENOENT, errno.ENOTDIR}:
                    return [], None
                return [], "loose tag metadata cannot be opened safely"
            if not stat.S_ISDIR(after.st_mode) or (
                after.st_dev,
                after.st_ino,
            ) != (before.st_dev, before.st_ino):
                os.close(next_descriptor)
                return [], "loose tag metadata changed while it was inspected"
            if owns_descriptor:
                os.close(current_descriptor)
            current_descriptor = next_descriptor
            owns_descriptor = True
        try:
            return (
                list(
                    _walk_regular_files_fd(
                        current_descriptor, (), strict=True
                    )
                ),
                None,
            )
        except RepositoryAccessError:
            return [], "loose tag metadata could not be read safely"
    finally:
        if owns_descriptor:
            os.close(current_descriptor)


def _git_tag_metadata_from_fd(
    root: Path,
    root_descriptor: int,
    reader: Optional[Callable[[Path, str], str]] = None,
    checked: bool = False,
) -> tuple[list[str], Optional[str]]:
    try:
        git_info = os.stat(
            ".git", dir_fd=root_descriptor, follow_symlinks=False
        )
    except OSError:
        return [], None
    if stat.S_ISREG(git_info.st_mode):
        return [], "external gitdir is not followed"
    if stat.S_ISLNK(git_info.st_mode):
        return [], ".git symlink is not followed"
    if not stat.S_ISDIR(git_info.st_mode):
        return [], ".git metadata cannot be read safely"

    def valid_tag_name(name: str) -> bool:
        if not name or name == "@":
            return False
        if name.startswith(("/", ".")) or name.endswith(("/", ".")):
            return False
        if name.endswith(".lock") or "//" in name or ".." in name:
            return False
        if "@{" in name:
            return False
        if any(
            ord(character) < 0x20
            or ord(character) == 0x7F
            or character in " ~^:?*[\\"
            for character in name
        ):
            return False
        return all(
            component
            and not component.startswith(".")
            and not component.endswith(".lock")
            for component in name.split("/")
        )

    tags: set[str] = set()
    packed_refs_truncated = False
    packed_refs_unavailable = False
    loose_refs_warning: Optional[str] = None
    if reader is None:
        try:
            packed_refs, packed_refs_truncated = _read_text_from_fd_status(
                root_descriptor,
                ".git/packed-refs",
                strict=True,
            )
        except RepositoryAccessError as error:
            if error.error_number == errno.ENOENT:
                packed_refs = ""
            else:
                packed_refs = ""
                packed_refs_unavailable = True
    else:
        packed_refs = reader(root, ".git/packed-refs")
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
            if valid_tag_name(name):
                tags.add(name)

    loose_paths, loose_refs_warning = _loose_git_tag_paths_from_fd(
        root_descriptor
    )
    for name in loose_paths:
        if valid_tag_name(name):
            tags.add(name)
    warnings: list[str] = []
    if packed_refs_truncated:
        warnings.append(
            f"packed-refs exceeds the {MAX_TEXT_BYTES}-byte read limit"
        )
    if packed_refs_unavailable:
        warnings.append("packed-refs cannot be read safely")
    if loose_refs_warning:
        warnings.append(loose_refs_warning)
    warning = "; ".join(warnings) if warnings else None
    return sorted(tags), warning


def git_tags(root: Path) -> list[str]:
    tags, _ = git_tag_metadata(root)
    return tags


def scan(root: Path) -> dict:
    _require_anchored_reads()
    root_descriptor = _open_anchored_directory(root, ())
    try:
        return _scan_pinned(root, root_descriptor)
    finally:
        os.close(root_descriptor)


def _scan_pinned(root: Path, root_descriptor: int) -> dict:
    files = _collect_files_from_fd(root_descriptor)
    discovered_identities = getattr(files, "identities", {})

    def read_status(relative: str) -> tuple[str, bool]:
        expected_identity = discovered_identities.get(relative)
        if expected_identity is not None:
            return _read_text_from_fd_status_verified(
                root_descriptor,
                relative,
                strict=True,
                expected_identity=expected_identity,
            )
        return _read_text_from_fd_status(
            root_descriptor, relative, strict=True
        )

    def read(relative: str) -> str:
        text, truncated = read_status(relative)
        if truncated:
            display_path = sanitize_evidence(relative, 240)
            raise RepositoryAccessError(
                f"{display_path} exceeds the {MAX_TEXT_BYTES}-byte read limit; "
                "scan cannot verify it safely; reduce the file or review it "
                "manually before rerunning"
            )
        return text

    readme = first_match(
        files,
        lambda p: "/" not in p
        and lname(p)
        in {
            "readme.md",
            "readme.markdown",
            "readme.rst",
            "readme.rest",
            "readme.txt",
            "readme",
        },
    )
    readme_text = read(readme) if readme else ""
    readme_kind = readme_format(readme, readme_text)
    readme_visible = _visible_readme(readme_text, readme_kind)
    readme_overview = _rendered_readme_text(readme_visible, readme_kind)
    if readme_kind == "rst":
        headings = rst_headings(readme_visible)
        blocks = rst_code_blocks(readme_visible)
        quick_sections = rst_quickstart_sections(readme_visible)
        quick_block_sections = _rst_quickstart_block_sections(readme_visible)
        block_ranges = [
            (start, end)
            for start, end, _, _ in _rst_code_block_records(
                readme_visible
            )
        ]
        inline_delimiter_length = 2
        paragraph = _rendered_readme_text(
            first_paragraph_rst(readme_visible), readme_kind
        )
    else:
        headings = markdown_headings(readme_visible)
        blocks = markdown_code_blocks(readme_visible)
        quick_sections = quickstart_sections(readme_visible)
        quick_block_sections = _markdown_quickstart_block_sections(
            readme_visible
        )
        block_ranges = [
            (start, end)
            for start, end, _, _ in _markdown_code_block_records(
                readme_visible
            )
        ]
        inline_delimiter_length = None
        paragraph = _rendered_readme_text(
            first_paragraph(readme_visible), readme_kind
        )
    shell_blocks = [
        (language, body) for language, body in blocks if language in SHELL_LANGS
    ]
    inline_context = _inline_command_entries(
        readme_visible,
        block_ranges,
        delimiter_length=inline_delimiter_length,
    )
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
    if readme_overview and len(readme_overview) >= 300 and len(paragraph) >= 40:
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
    quick_heading = quick_sections[0][0] if quick_sections else None
    quick_runnable = None
    for heading, blocks_in_section in quick_block_sections:
        if _has_runnable_command(blocks_in_section):
            quick_heading = heading
            quick_runnable = True
            break
    if quick_runnable:
        add(
            "quickstart",
            "First win",
            "Quickstart section with command",
            "pass",
            8,
            8,
            f"{readme}: quickstart section: copy-paste command present",
            "",
        )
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
    inline_runnable_blocks = [
        (language, body)
        for _, _, language, body in inline_context
    ]
    runnable_command = _has_runnable_command(
        [*shell_blocks, *inline_runnable_blocks]
    )
    if not runnable_command and quick_runnable:
        runnable_command = True
    examples_file = first_match(files, lambda p: p.lower().startswith(("examples/", "example/", "samples/")) and not p.endswith("/"))
    if runnable_command:
        add(
            "runnable_command",
            "First win",
            "Copy-paste command",
            "pass",
            8,
            8,
            f"{readme}: copy-paste command present",
            "",
        )
    elif examples_file:
        add("runnable_command", "First win", "Copy-paste command", "warn", 4, 8, examples_file, "Put the shortest runnable command in the README itself.")
    else:
        add("runnable_command", "First win", "Copy-paste command", "fail", 0, 8, "No shell command found", "Include one minimal command a new user can execute safely.")

    # 5. Visible proof (10)
    visual = has_non_badge_visual(
        readme_visible, files, readme_kind
    ) or has_demo_url(readme_visible, readme_kind)
    example_asset = first_match(
        files,
        _is_proof_asset_path,
    )
    if visual:
        add("visible_proof", "Proof", "Product visual or live demo", "pass", 10, 10, readme or "", "")
    elif example_asset:
        add("visible_proof", "Proof", "Product visual or live demo", "warn", 5, 10, example_asset, "Embed a real screenshot or short demo in the README.")
    else:
        add("visible_proof", "Proof", "Product visual or live demo", "fail", 0, 10, "No non-badge visual or demo URL detected", "Show the real result with one honest screenshot, GIF, or working demo.")

    # 6. Verification path (10)
    test_file = None
    truncated_test_candidate = None
    for path in files:
        if not is_test_file(path):
            continue
        content, truncated = read_status(path)
        if truncated:
            if truncated_test_candidate is None:
                truncated_test_candidate = path
            continue
        if is_test_file(path, content):
            test_file = path
            break
    readme_tests = readme_has_test_command(readme_visible, readme_kind)
    if test_file or readme_tests:
        evidence = test_file or f"{readme}: documented test command"
        add("verification", "Proof", "Verification path", "pass", 10, 10, evidence, "")
    elif truncated_test_candidate:
        add(
            "verification",
            "Proof",
            "Verification path",
            "warn",
            0,
            10,
            truncated_test_candidate,
            "The test file was truncated before its markers could be checked; "
            "review it manually or reduce its size.",
        )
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
        (path for path in workflows if workflow_has_runnable_step(read(path))),
        None,
    )
    if runnable_workflow:
        add("ci", "Proof", "CI workflow", "pass", 8, 8, runnable_workflow, "")
    elif workflows:
        add("ci", "Proof", "CI workflow", "warn", 4, 8, workflows[0], "Add a meaningful test or build step to the workflow.")
    else:
        add("ci", "Proof", "CI workflow", "fail", 0, 8, "No GitHub Actions workflow found", "Run tests or a build on pull requests and pushes.")

    # 8. License (10)
    license_files = [
        path for path in files if is_project_license_file(path)
    ]
    license_file = license_files[0] if license_files else None
    kind = None
    for candidate in license_files:
        detected = license_kind(read(candidate))
        if detected:
            license_file = candidate
            kind = detected
            break
    if license_file and kind:
        add("license", "Trust", "Recognized license", "pass", 10, 10, f"{license_file} ({kind})", "")
    elif license_file:
        add("license", "Trust", "Recognized license", "warn", 5, 10, license_file, "Use a standard OSI-approved license text so users and companies know their rights.")
    else:
        add("license", "Trust", "Recognized license", "fail", 0, 10, "No license file found", "Add an OSI-approved license that matches your intent.")

    # 9. Project metadata (8)
    manifest_exists, manifest_complete, manifest_path = read_manifest(
        root, files, reader=lambda _root, path: read(path)
    )
    if manifest_exists and manifest_complete:
        add("metadata", "Clarity", "Project metadata", "pass", 8, 8, manifest_path, "")
    elif manifest_exists:
        add("metadata", "Clarity", "Project metadata", "warn", 4, 8, manifest_path, "Give the project a clear package/skill name and one-sentence description.")
    else:
        nested_manifests = [path for path in files if is_nested_manifest_path(path)]
        if nested_manifests:
            noun = "manifest" if len(nested_manifests) == 1 else "manifests"
            evidence = (
                f"No supported root manifest or SKILL.md frontmatter; ignored "
                f"{len(nested_manifests)} nested {noun} (first: {nested_manifests[0]})"
            )
            fix = (
                "Add or move a supported manifest to the repository root; "
                "nested metadata is ignored except .codex-plugin/plugin.json, "
                ".github/plugin/plugin.json, .plugin/plugin.json, and "
                ".claude-plugin/plugin.json."
            )
        else:
            evidence = "No supported manifest or SKILL.md frontmatter found"
            fix = "Add standard metadata that a catalog or package manager can read."
        add("metadata", "Clarity", "Project metadata", "fail", 0, 8, evidence, fix)

    # 10. Contribution path (6)
    contrib_file = first_match(files, is_contributing_file)
    contrib_section = any(
        re.search(
            r"(?i)\bcontribut(?:e|es|ing|ion(?:s)?)\b",
            heading,
        )
        for heading in headings
    )
    if contrib_file or contrib_section:
        add("contribution", "Trust", "Contribution path", "pass", 6, 6, contrib_file or f"{readme}: Contributing section", "")
    else:
        add("contribution", "Trust", "Contribution path", "fail", 0, 6, "No CONTRIBUTING file or README section found", "Explain how to report bugs, propose changes, and run checks.")

    # 11. Support and security (6)
    support_file = first_match(files, is_support_policy_path)
    issue_template = _issue_template_evidence(files, read_status)
    manifest_support = manifest_support_evidence(
        root,
        files,
        reader=lambda _root, path: read(path),
    )
    support_headings = {
        "support",
        "security",
        "help",
        "faq",
        "faqs",
        "getting help",
    }
    support_section = any(
        re.sub(r"\s+", " ", heading.strip()).lower() in support_headings
        for heading in headings
    )
    support_evidence = (
        support_file
        or issue_template
        or manifest_support
        or (f"{readme}: support/security section" if support_section else "")
    )
    if support_evidence:
        add("support", "Trust", "Support and security route", "pass", 6, 6, support_evidence, "")
    else:
        add("support", "Trust", "Support and security route", "fail", 0, 6, "No support, security, FAQ, or issue-template route found", "Tell users where to ask for help and how to report security issues privately.")

    # 12. Release evidence (5)
    changelog = first_match(files, is_release_evidence_file)
    tags, tag_metadata_warning = _git_tag_metadata_from_fd(
        root,
        root_descriptor,
        checked=True,
    )
    if changelog or tags:
        evidence = changelog or f"git tags: {', '.join(tags[:3])}"
        add("release", "Trust", "Release evidence", "pass", 5, 5, evidence, "")
    elif tag_metadata_warning:
        add(
            "release",
            "Trust",
            "Release evidence",
            "warn",
            0,
            5,
            f"Git tag metadata unavailable: {tag_metadata_warning}",
            "Add a CHANGELOG or RELEASES file; worktree/submodule gitdir "
            "pointers are intentionally not followed and unreadable or "
            "oversized tag metadata is treated as unverified.",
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
        "target": sanitize_evidence(str(root), 500),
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
    text = sanitize_evidence(value, 500).replace("::", r":\u003a")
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


class _SanitizedArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        sanitized = sanitize_evidence(message, 500).replace(
            "::", r"\u003a\u003a"
        )
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {sanitized}\n")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = _SanitizedArgumentParser(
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
            return sanitize_evidence(
                f"cannot write GitHub step summary: {error}", 500
            )
    if output:
        output_path = os.environ.get("GITHUB_OUTPUT")
        if not output_path:
            return "--github-output requires GITHUB_OUTPUT"
        try:
            with open(output_path, "a", encoding="utf-8") as handle:
                handle.write(f"score={report['score']}\nverdict={report['verdict']}\n")
        except OSError as error:
            return sanitize_evidence(
                f"cannot write GitHub output: {error}", 500
            )
    return None


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    if args.min_score < 0 or args.min_score > 100:
        print("error: --min-score must be between 0 and 100", file=sys.stderr)
        return 2
    if args.github_summary and not os.environ.get("GITHUB_STEP_SUMMARY"):
        print(
            "error: --github-summary requires GITHUB_STEP_SUMMARY",
            file=sys.stderr,
        )
        return 2
    if args.github_output and not os.environ.get("GITHUB_OUTPUT"):
        print("error: --github-output requires GITHUB_OUTPUT", file=sys.stderr)
        return 2
    try:
        root = Path(args.path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        message = sanitize_evidence(
            "cannot resolve target directory: target path could not be "
            "resolved",
            500,
        ).replace("::", r"\u003a\u003a")
        print(f"error: {message}", file=sys.stderr)
        return 2
    try:
        target_is_directory = root.is_dir()
    except (OSError, RuntimeError, ValueError):
        message = sanitize_evidence(
            "cannot inspect target directory: target path could not be "
            "inspected",
            500,
        ).replace("::", r"\u003a\u003a")
        print(f"error: {message}", file=sys.stderr)
        return 2
    if not target_is_directory:
        message = sanitize_evidence(str(root), 500).replace(
            "::", r"\u003a\u003a"
        )
        print(
            f"error: not a directory: {message}",
            file=sys.stderr,
        )
        return 2
    try:
        report = scan(root)
    except AnchoredReadUnsupportedError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except RepositoryAccessError as error:
        message = strip_control_characters(error).replace("::", r"\u003a\u003a")
        print(
            f"error: {message}",
            file=sys.stderr,
        )
        return 2
    integration_error = write_github_metadata(report, args.github_summary, args.github_output)
    if integration_error:
        message = sanitize_evidence(integration_error, 500).replace(
            "::", r"\u003a\u003a"
        )
        print(f"error: {message}", file=sys.stderr)
        return 2
    visible_report = {**report, "target": "."} if args.github_summary else report
    if args.json:
        output = json.dumps(visible_report, indent=2, ensure_ascii=True)
        print(output.replace("::", r"\u003a\u003a"))
    else:
        print(to_markdown(visible_report), end="")
    if args.min_score and report["score"] < args.min_score:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
