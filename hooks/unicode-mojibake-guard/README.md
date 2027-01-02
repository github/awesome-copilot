---
name: 'Unicode & Mojibake Guard'
description: 'Blocks silent Unicode corruption (literal \uXXXX escape leaks, U+FFFD replacement chars, UTF-8/CP1252 mojibake, and Trojan Source BiDi overrides) before the Copilot coding agent writes to disk'
tags: ['security', 'unicode', 'preToolUse', 'guardrails', 'encoding']
---

# Unicode & Mojibake Guard Hook

Blocks silent Unicode and encoding corruption before a GitHub Copilot coding agent writes changes to disk, while still allowing edits that repair existing broken text.

## Overview

AI coding agents occasionally emit corrupted encoding payloads during rapid edits:

- **Literal `\uXXXX` escape leaks (`MG001`)**: Non-ASCII CJK, Hangul, Kana, or `U+FFFD` escape sequences written verbatim into source or Markdown files instead of intact UTF-8 characters.
- **Replacement characters (`MG002`)**: Silent Unicode replacement character (`U+FFFD`) corruption introduced by broken UTF-8 decoding.
- **Double-encoded mojibake (`MG003`)**: Classic UTF-8 bytes misread as CP1252/Latin-1 (e.g., `Ã©`, `â€”`, `ï»¿`).
- **Trojan Source BiDi overrides (`MG005`)**: Invisible bidirectional control characters (`U+202A`–`U+202E`, `U+2066`–`U+2069`, `U+200E`, `U+200F`, `U+061C`; CVE-2021-42574) that can disguise malicious code during review.

To avoid blocking cleanup edits, this hook inspects **only newly written fields** (`content`, `new_string`, `new_str`, `file_text`, `edits[].new_string`) and ignores `old_string` / `old_str` so existing corrupted files can always be repaired cleanly.

## Configuration

| Environment Variable | Default | Description |
| :--- | :--- | :--- |
| `UNICODE_GUARD_MODE` | `block` | Set to `block` (exit 2 on findings) or `warn` (log to stderr and allow) |
| `SKIP_UNICODE_GUARD` | unset | Set to `true` to temporarily disable the hook |

## Requirements

- `bash` and `python3` (standard library only, zero external dependencies, zero network calls)

## Related Tooling

For repository-wide `git diff` auditing, single-nibble CJK/Hangul codepoint drift detection, and SARIF 2.1.0 CI gating, see the companion open-source CLI [`mojiguard`](https://github.com/zhaizhoux/mojiguard).
