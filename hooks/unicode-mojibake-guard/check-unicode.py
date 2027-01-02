#!/usr/bin/env python3
"""
PreToolUse Unicode & encoding integrity checker for GitHub Copilot hooks.

Parses Copilot preToolUse JSON payloads (`toolArgs`, `toolInput`, or `tool_input`)
and inspects ONLY newly written text fields (`content`, `new_string`, `new_str`,
`file_text`, `edits[].new_string`) so text-repair edits remain allowed.

Zero external dependencies (Python 3.7+ stdlib only, zero network calls).
"""

from __future__ import annotations

import json
import os
import re
import sys

# 匹配将直接落盘的字面量非 ASCII \uXXXX 转义（日文假名、CJK 汉字、韩文音节与 U+FFFD）
LITERAL_UNICODE_ESCAPE_RE = re.compile(
    r"(?<!\\)\\u(?:"
    r"30[4-9a-fA-F][0-9a-fA-F]|"      # Hiragana / Katakana
    r"[4-9][0-9a-fA-F]{3}|"           # CJK Unified Ideographs
    r"[aA][cC-fF][0-9a-fA-F]{2}|"     # Hangul Syllables (AC00-D7AF)
    r"[bB-cC][0-9a-fA-F]{3}|"
    r"[dD][0-7][0-9a-fA-F]{2}|"
    r"[fF][fF][fF][dD]"               # Literal \uFFFD
    r")"
)

# Trojan Source (CVE-2021-42574) 双向控制字符集合
BIDI_CONTROLS = {
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",
    "\u2066", "\u2067", "\u2068", "\u2069",
    "\u200e", "\u200f", "\u061c",
}

# 常见 UTF-8 被误按 CP1252/Latin-1 解码产生的双重编码乱码特征
MOJIBAKE_RE = re.compile(
    r"(?:Ã[\x80-\xbf]|â€[™œ “”–—¦•]|ï»¿|Ã©|Ã¨|Ã¼|Ã¶|Ã¤|Ã±|Ã§)"
)

WRITTEN_KEYS = ("content", "new_string", "new_str", "file_text", "text", "replacement")


def parse_tool_input_obj(payload: dict) -> dict | None:
    """兼容提取 Copilot (toolArgs / toolInput) 与通用 (tool_input) 工具参数对象。"""
    for key in ("toolArgs", "toolInput", "tool_input"):
        raw = payload.get(key)
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, str) and raw.strip():
            try:
                decoded = json.loads(raw)
                if isinstance(decoded, dict):
                    return decoded
            except json.JSONDecodeError:
                return {"content": raw}
    return None


def extract_written_fields(payload: dict) -> list[tuple[str, str]]:
    """仅提取将被写入磁盘的新内容字段，跳过 old_string/old_str 以放行损坏修复操作。"""
    tool_input = parse_tool_input_obj(payload)
    if not isinstance(tool_input, dict):
        return []

    fields: list[tuple[str, str]] = []
    for key in WRITTEN_KEYS:
        val = tool_input.get(key)
        if isinstance(val, str):
            fields.append((key, val))

    edits = tool_input.get("edits")
    if isinstance(edits, list):
        for idx, edit in enumerate(edits):
            if not isinstance(edit, dict):
                continue
            for key in WRITTEN_KEYS:
                val = edit.get(key)
                if isinstance(val, str):
                    fields.append((f"edits[{idx}].{key}", val))

    return fields


def inspect_payload(raw_text: str) -> list[tuple[str, str]]:
    """检查待写入的新文本字段，返回 (rule_id, detail) 列表。"""
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return []

    if not isinstance(parsed, dict):
        return []

    findings: list[tuple[str, str]] = []
    for field_path, val in extract_written_fields(parsed):
        esc_matches = LITERAL_UNICODE_ESCAPE_RE.findall(val)
        if esc_matches:
            sample = ", ".join(esc_matches[:4])
            findings.append((
                "MG001",
                f"Literal non-ASCII \\uXXXX escape text ({sample}) in {field_path}; write intact UTF-8 characters instead.",
            ))

        if "\ufffd" in val:
            findings.append((
                "MG002",
                f"Unicode replacement character (U+FFFD) detected in {field_path}.",
            ))

        bidi_hit = [f"U+{ord(ch):04X}" for ch in val if ch in BIDI_CONTROLS]
        if bidi_hit:
            sample = ", ".join(sorted(set(bidi_hit))[:4])
            findings.append((
                "MG005",
                f"Trojan Source BiDi override control ({sample}) detected in {field_path}.",
            ))

        moji_hit = MOJIBAKE_RE.findall(val)
        if moji_hit:
            sample = ", ".join(moji_hit[:3])
            findings.append((
                "MG003",
                f"Likely UTF-8/CP1252 mojibake sequence ({sample}) detected in {field_path}.",
            ))

    return findings


def main() -> int:
    raw_text = sys.stdin.read()
    if not raw_text.strip():
        return 0

    findings = inspect_payload(raw_text)
    if not findings:
        return 0

    mode = os.environ.get("UNICODE_GUARD_MODE", "block").strip().lower()
    prefix = "WARNING" if mode == "warn" else "BLOCKED"
    print(f"{prefix}: Unicode / encoding integrity guard triggered!", file=sys.stderr)
    for rule_id, detail in findings:
        print(f"  [{rule_id}] {detail}", file=sys.stderr)
    print(
        "Rewrite newly written text using intact UTF-8 without literal \\uXXXX leaks or BiDi controls.",
        file=sys.stderr,
    )
    return 0 if mode == "warn" else 2


if __name__ == "__main__":
    sys.exit(main())
