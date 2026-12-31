#!/usr/bin/env python3
"""Read-only SVG security, structural, and engineering audit utility.

Strictly stdlib-only, offline, and zero-write: never creates temporary files,
never mutates input assets, never executes embedded scripts, and never accesses
the network. Compatible with Python >= 3.10.3 and Expat >= 2.4.0.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import base64
import binascii
import difflib
import hashlib
import json
import math
import os
import re
import stat
import time
import urllib.parse
import xml.parsers.expat as expat
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

# ---------------------------------------------------------------------------
# Schema, Version, and Resource Ceilings
# ---------------------------------------------------------------------------
SCHEMA_VERSION = "1.0.0"
TOOL_NAME = "svg_audit"
MIN_PYTHON = (3, 10, 3)

# Documented resource ceilings
MAX_INPUT_BYTES = 5 * 1024 * 1024          # 5 MiB
MAX_SPRITE_BYTES = 2 * 1024 * 1024         # 2 MiB
MAX_SPRITE_TOTAL_BYTES = 8 * 1024 * 1024   # 8 MiB
MAX_SPRITE_FILES = 16
MAX_SPRITE_HOPS = 4
MAX_XML_DEPTH = 64
MAX_AST_ELEMENTS = 10_000
MAX_EXPANDED_ELEMENTS = 50_000
MAX_REF_DEPTH = 16
MAX_ATTRS_PER_ELEMENT = 128
MAX_ATTR_VALUE_BYTES = 256 * 1024          # 256 KiB
MAX_DATA_URI_ATTR_BYTES = 1 * 1024 * 1024  # 1 MiB for href/xlink:href data:
MAX_TOTAL_TEXT_BYTES = 4 * 1024 * 1024     # 4 MiB
MAX_RENDER_AXIS_PX = 8_192.0
MAX_RENDER_VIEWPORT_PX = 16_777_216.0      # 4096 x 4096
MAX_FILTER_STD_DEV = 256.0
MAX_FILTER_PRIMITIVES = 64
MAX_FILTER_AREA_MULTIPLIER = 16.0
MAX_BATCH_FILES = 100
MAX_BATCH_TOTAL_BYTES = 25 * 1024 * 1024   # 25 MiB
PARSE_TIMEOUT_MS = 5_000
RENDER_TIMEOUT_MS = 15_000  # Ceiling documented for external render recipes

# Exit codes
EXIT_OK = 0
EXIT_FINDINGS = 2
EXIT_BLOCKED = 3
EXIT_PARTIAL = 4
EXIT_IO_FAILED = 5
EXIT_USAGE = 64

# Canonical namespaces
SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
XML_NS = "http://www.w3.org/XML/1998/namespace"
XMLNS_NS = "http://www.w3.org/2000/xmlns/"

# Modes and profiles
VALID_PROFILES = ("p1", "p2", "p3")
VALID_BASELINES = ("auto", "strict11", "modern")
VALID_MODES = ("create", "edit", "vary", "batch", "repair", "audit", "optimize")
NEW_OUTPUT_MODES = frozenset({"create", "vary", "batch"})
EXISTING_ASSET_MODES = frozenset({"edit", "repair", "audit", "optimize"})
VALID_EMBED_CONTEXTS = (
    "standalone",
    "inline-informative",
    "inline-decorative",
    "inline-schematic",
    "unknown",
)

# Forbidden non-SVG extensions
FORBIDDEN_NON_SVG_EXTS = frozenset({
    ".tsx", ".jsx", ".ts", ".js", ".mjs", ".cjs", ".vue", ".svelte",
    ".html", ".htm", ".xhtml", ".php", ".py", ".md", ".svgz", ".gz",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".pdf",
    ".zip", ".exe", ".dll", ".so", ".dylib", ".elf",
})

# Windows reserved device names (case-insensitive, checked before first dot)
WIN_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
})

# Binary signatures to reject before decoding
BINARY_SIGNATURES: Tuple[Tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"\xff\xd8\xff", "JPEG"),
    (b"GIF87a", "GIF"),
    (b"GIF89a", "GIF"),
    (b"BM", "BMP"),
    (b"\x00\x00\x01\x00", "ICO"),
    (b"%PDF-", "PDF"),
    (b"PK\x03\x04", "ZIP"),
    (b"PK\x05\x06", "ZIP"),
    (b"PK\x07\x08", "ZIP"),
    (b"\x1f\x8b", "gzip/.svgz"),
    (b"MZ", "PE executable"),
    (b"\x7fELF", "ELF binary"),
)

# Closed allowlist of entity-free W3C SVG DOCTYPE literals (case-sensitive XML 1.0 grammar)
W3C_SVG_DOCTYPE_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r'^<!DOCTYPE\s+svg\s+PUBLIC\s+"-//W3C//DTD SVG 1\.1//EN"\s+'
        r'"http://www\.w3\.org/Graphics/SVG/1\.1/DTD/svg11\.dtd"\s*>'
    ),
    re.compile(
        r'^<!DOCTYPE\s+svg\s+PUBLIC\s+"-//W3C//DTD SVG 1\.1 Basic//EN"\s+'
        r'"http://www\.w3\.org/Graphics/SVG/1\.1/DTD/svg11-basic\.dtd"\s*>'
    ),
    re.compile(
        r'^<!DOCTYPE\s+svg\s+PUBLIC\s+"-//W3C//DTD SVG 1\.1 Tiny//EN"\s+'
        r'"http://www\.w3\.org/Graphics/SVG/1\.1/DTD/svg11-tiny\.dtd"\s*>'
    ),
    re.compile(
        r'^<!DOCTYPE\s+svg\s+PUBLIC\s+"-//W3C//DTD SVG 1\.0//EN"\s+'
        r'"http://www\.w3\.org/TR/2001/REC-SVG-20010904/DTD/svg10\.dtd"\s*>'
    ),
    re.compile(
        r'^<!DOCTYPE\s+svg\s+PUBLIC\s+"-//W3C//DTD SVG 1\.1//EN"\s+'
        r'"https://www\.w3\.org/Graphics/SVG/1\.1/DTD/svg11\.dtd"\s*>'
    ),
)

# Active/SMIL/dangerous element classifications
SMIL_ELEMENTS = frozenset({
    "animate", "animatetransform", "animatemotion", "animatecolor", "set", "mpath", "discard",
})
DANGEROUS_ELEMENTS = frozenset({
    "script", "foreignobject", "handler", "listener", "iframe", "object", "embed",
    "applet", "meta", "link", "base", "audio", "video", "source", "canvas",
})
REF_ELEMENTS = frozenset({
    "use", "feimage", "pattern", "clippath", "mask", "textpath",
    "lineargradient", "radialgradient", "filter", "marker",
})
SHAPE_ELEMENTS = frozenset({
    "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
})
CONTAINER_ELEMENTS = frozenset({
    "svg", "g", "symbol", "a", "defs", "switch", "marker", "pattern",
    "clippath", "mask", "text", "tspan",
})
SVG_COMPATIBLE_USE_TARGETS = SHAPE_ELEMENTS | frozenset({
    "g", "symbol", "svg", "use", "text", "image", "a", "switch",
})
SVG_NCNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# CSS units -> px conversion (CSS Values & Units 96 DPI)
CSS_UNIT_TO_PX: Dict[str, float] = {
    "": 1.0,
    "px": 1.0,
    "pt": 96.0 / 72.0,
    "pc": 16.0,
    "in": 96.0,
    "cm": 96.0 / 2.54,
    "mm": 96.0 / 25.4,
    "q": 96.0 / 101.6,
}

# Presentation attributes that may carry CSS url(...) or color/paint functions
CSS_URL_PRESENTATION_ATTRS = frozenset({
    "fill", "stroke", "filter", "clip-path", "mask", "cursor",
    "marker", "marker-start", "marker-mid", "marker-end",
    "color", "stop-color", "flood-color", "lighting-color",
    "background", "background-image", "list-style-image",
})

# Path command arities (numbers per coordinate group)
PATH_CMD_ARITY: Dict[str, int] = {
    "M": 2, "m": 2,
    "L": 2, "l": 2,
    "H": 1, "h": 1,
    "V": 1, "v": 1,
    "C": 6, "c": 6,
    "S": 4, "s": 4,
    "Q": 4, "q": 4,
    "T": 2, "t": 2,
    "A": 7, "a": 7,
    "Z": 0, "z": 0,
}

# Named CSS colors subset (extended for WCAG contrast checks on common tokens)
NAMED_COLORS: Dict[str, Tuple[int, int, int]] = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "silver": (192, 192, 192),
    "maroon": (128, 0, 0),
    "olive": (128, 128, 0),
    "lime": (0, 255, 0),
    "aqua": (0, 255, 255),
    "teal": (0, 128, 128),
    "navy": (0, 0, 128),
    "fuchsia": (255, 0, 255),
    "purple": (128, 0, 128),
    "orange": (255, 165, 0),
}

# 8 objectBoundingBox server bindings
OBB_BINDINGS: Tuple[Tuple[str, str, str], ...] = (
    ("lineargradient", "gradientunits", "objectBoundingBox"),
    ("radialgradient", "gradientunits", "objectBoundingBox"),
    ("pattern", "patternunits", "objectBoundingBox"),
    ("pattern", "patterncontentunits", "userSpaceOnUse"),
    ("filter", "filterunits", "objectBoundingBox"),
    ("filter", "primitiveunits", "userSpaceOnUse"),
    ("clippath", "clippathunits", "userSpaceOnUse"),
    ("mask", "maskunits", "objectBoundingBox"),
    ("mask", "maskcontentunits", "userSpaceOnUse"),
)

# File-level reparse attribute constant (Windows)
_WIN_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400

# ---------------------------------------------------------------------------
# Exceptions & Data Structures
# ---------------------------------------------------------------------------
class AuditAbort(Exception):
    """Fail-closed pre-audit abort mapped to exit code 3."""

    def __init__(
        self,
        error_code: str,
        message: str,
        *,
        line: Optional[int] = None,
        column: Optional[int] = None,
        target: str = "document",
        file_label: str = "",
        cycle_chain: Optional[List[str]] = None,
        exit_code: int = EXIT_BLOCKED,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.line = line
        self.column = column
        self.target = target
        self.file_label = file_label
        self.cycle_chain = list(cycle_chain) if cycle_chain else []
        self.exit_code = exit_code


@dataclass
class ASTNode:
    node_id: int
    tag: str                       # local lowercase tag name
    raw_tag: str                   # original tag name as parsed (e.g., svg:rect or rect)
    ns: str                        # resolved namespace URI
    attrs: Dict[str, str]          # original attr key (ns-expanded or prefixed) -> value
    local_attrs: Dict[str, str]    # lowercase local attr name -> value
    attr_ns: Dict[str, Tuple[str, str]]  # original key -> (ns_uri, local_name)
    ns_bindings: List[Tuple[str, str]]   # (prefix, uri) declared on this element
    xml_id: str
    line: int
    column: int
    parent: Optional[int] = None
    children: List[int] = field(default_factory=list)
    text_parts: List[str] = field(default_factory=list)
    non_cdata_text_parts: List[str] = field(default_factory=list)
    content_parts: List[Tuple[str, Any]] = field(default_factory=list)
    cdata_parts: List[Tuple[str, int, int]] = field(default_factory=list)
    has_xlink_attr: bool = False
    xlink_href: Optional[str] = None
    plain_href: Optional[str] = None
    xml_base: Optional[str] = None


@dataclass
class ParsedSVG:
    file_label: str
    raw_bytes: bytes
    text: str
    encoding: str
    input_sha256: str
    dtd_stripped: bool
    nodes: List[ASTNode]
    root_idx: int
    id_map: Dict[str, int]
    duplicate_ids: List[Tuple[str, int, int]]
    comments: List[Tuple[str, int, int]]
    processing_instructions: List[Tuple[str, str, int, int]]
    editor_namespaces: List[str]
    xml_decl_present: bool
    css_rules: List[Tuple[str, Dict[str, str], int, int]]
    has_cdata: bool
    raster_data_bytes: int


# ---------------------------------------------------------------------------
# Helpers: Schema Formatting & Baseline Resolution
# ---------------------------------------------------------------------------
def resolve_baseline(baseline: str, profile: str) -> str:
    """Resolve 'auto' baseline according to the approved profile matrix."""
    if baseline == "auto":
        return "strict11" if profile == "p1" else "modern"
    return baseline


def make_finding(
    fid: str,
    severity: str,
    layer: int,
    rule_id: str,
    code: str,
    error_code: Optional[str],
    target: str,
    file_label: str,
    line: Optional[int],
    column: Optional[int],
    message: str,
    *,
    rendering_risk_flag: bool = False,
) -> Dict[str, Any]:
    return {
        "id": fid,
        "severity": severity,
        "layer": int(layer),
        "rule_id": rule_id,
        "code": code,
        "error_code": error_code,
        "target": target,
        "file": file_label,
        "line": line,
        "column": column,
        "message": message,
        "rendering_risk_flag": bool(rendering_risk_flag),
    }


def make_hazard(
    hid: str,
    rule_id: str,
    vector: str,
    severity: str,
    target: str,
    file_label: str,
    line: Optional[int],
    column: Optional[int],
    message: str,
    *,
    quarantine_required: bool = True,
) -> Dict[str, Any]:
    return {
        "id": hid,
        "rule_id": rule_id,
        "vector": vector,
        "severity": severity,
        "target": target,
        "file": file_label,
        "line": line,
        "column": column,
        "message": message,
        "quarantine_required": bool(quarantine_required),
    }


def build_base_envelope(
    subcommand: str,
    *,
    status: str,
    error_code: Optional[str],
    exit_code: int,
    resolved_baseline: str = "modern",
    asset_audit_verdict: Optional[str] = None,
    outcome_state: str = "VERIFIED_WITH_CAPABILITY_GAPS",
    preview_quarantine_required: bool = False,
    file_label: str = "",
    input_sha256: Optional[str] = None,
    dtd_stripped: bool = False,
    encoding: Optional[Dict[str, Any]] = None,
    context: Optional[Dict[str, Any]] = None,
    ast_summary: Optional[Dict[str, Any]] = None,
    unexpanded_ast_only: bool = False,
    cycle_chain: Optional[List[str]] = None,
    findings: Optional[List[Dict[str, Any]]] = None,
    hazards: Optional[List[Dict[str, Any]]] = None,
    sprites_checked: Optional[List[Dict[str, Any]]] = None,
    checks_executed: Optional[List[str]] = None,
    checks_skipped: Optional[List[str]] = None,
    tool: str = TOOL_NAME,
    scope_note: str = "Deterministic static XML/AST/CSS/security analysis only; visual pixel rendering is outside Layer B stdlib scope.",
) -> Dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": tool,
        "subcommand": subcommand,
        "status": status,
        "error_code": error_code,
        "exit_code": exit_code,
        "resolved_baseline": resolved_baseline,
        "asset_audit_verdict": asset_audit_verdict,
        "outcome_state": outcome_state,
        "preview_quarantine_required": bool(preview_quarantine_required),
        "file": file_label,
        "input_sha256": input_sha256,
        "dtd_stripped": bool(dtd_stripped),
        "encoding": encoding,
        "context": context if context is not None else {},
        "ast_summary": ast_summary if ast_summary is not None else {},
        "unexpanded_ast_only": bool(unexpanded_ast_only),
        "cycle_chain": list(cycle_chain) if cycle_chain else [],
        "findings": list(findings) if findings else [],
        "hazards": list(hazards) if hazards else [],
        "sprites_checked": list(sprites_checked) if sprites_checked else [],
        "checks_executed": list(checks_executed) if checks_executed else [],
        "checks_skipped": list(checks_skipped) if checks_skipped else [],
        "scope_note": scope_note,
    }


def _check_deadline(deadline: Optional[float], file_label: str = "") -> None:
    if deadline is not None and time.monotonic() > deadline:
        raise AuditAbort(
            "RESOURCE_LIMIT_EXCEEDED",
            f"Parsing exceeded timeout ceiling ({PARSE_TIMEOUT_MS} ms).",
            file_label=file_label,
        )


def _runtime_security_capabilities() -> Dict[str, Any]:
    """Report actual runtime XML/filesystem safety APIs honestly."""
    probe = expat.ParserCreate("UTF-8", " ")
    return {
        "python_version": ".".join(str(x) for x in sys.version_info[:3]),
        "expat_version": getattr(expat, "EXPAT_VERSION", "unknown"),
        "has_param_entity_api": hasattr(probe, "SetParamEntityParsing"),
        "has_billion_laughs_api": hasattr(
            probe, "SetBillionLaughsAttackProtectionMaximumAmplification"
        ),
        "has_isjunction_api": callable(getattr(os.path, "isjunction", None)),
        "platform": sys.platform,
    }


# ---------------------------------------------------------------------------
# Path Containment & Reparse-Point Guard
# ---------------------------------------------------------------------------
def is_reparse_or_symlink(path: str) -> bool:
    """Return True if path is a symlink, Windows NTFS junction, or reparse point."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    isjunction_fn = getattr(os.path, "isjunction", None)
    if callable(isjunction_fn):
        try:
            if isjunction_fn(path):
                return True
        except OSError:
            pass
    file_attrs = getattr(st, "st_file_attributes", 0)
    if file_attrs and (file_attrs & _WIN_FILE_ATTRIBUTE_REPARSE_POINT):
        return True
    reparse_tag = getattr(st, "st_reparse_tag", 0)
    if reparse_tag:
        return True
    return False


def _has_windows_reserved_component(raw_path: str) -> Optional[str]:
    norm = raw_path.replace("\\", "/")
    parts = [p for p in norm.split("/") if p and p != "."]
    for idx, part in enumerate(parts):
        # Allow Windows drive prefix like C: only at position 0
        if idx == 0 and re.match(r"^[A-Za-z]:$", part):
            continue
        if ":" in part:
            return f"Alternate data stream or colon syntax forbidden in path segment '{part}'."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in part):
            return f"Control character forbidden in path segment '{part}'."
        if part != ".." and (part.endswith(".") or part[-1] in (" ", "\t", "\r", "\n", "\v", "\f")):
            return f"Trailing space, whitespace, or dot forbidden in path segment '{part}'."
        stem = part.split(".", 1)[0].rstrip(" .").upper()
        if stem in WIN_RESERVED_NAMES:
            return f"Reserved device name '{part}' is forbidden."
        if part.lower() == ".git":
            return "Access to '.git' directory is forbidden."
    return None


def is_within_root(candidate_real: str, root_real: str) -> bool:
    """Cross-drive-safe directory containment test."""
    cand_norm = os.path.normcase(os.path.abspath(candidate_real))
    root_norm = os.path.normcase(os.path.abspath(root_real))
    try:
        return os.path.commonpath([cand_norm, root_norm]) == root_norm
    except ValueError:
        return False


def validate_lexical_path(raw_path: str, *, allow_absolute: bool = True) -> None:
    """Reject traversal, protocol schemes, UNC paths, ADS, .git/, and reserved devices."""
    if not raw_path or not raw_path.strip() or "\x00" in raw_path:
        raise AuditAbort("PATH_VIOLATION", "Path is empty or contains NUL byte.", target=raw_path)
    trimmed_lead = raw_path.lstrip()
    for probe in (raw_path, trimmed_lead):
        if probe.startswith("\\\\") or probe.startswith("//"):
            raise AuditAbort("PATH_VIOLATION", "UNC or protocol-relative paths are forbidden.", target=raw_path)
        if re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*://", probe):
            raise AuditAbort("PATH_VIOLATION", "Protocol URI schemes are forbidden in file paths.", target=raw_path)
        lower = probe.lower()
        for scheme in ("javascript:", "data:", "vbscript:", "file:", "ftp:", "http:", "https:"):
            if lower.startswith(scheme):
                raise AuditAbort("PATH_VIOLATION", f"URI scheme '{scheme}' is forbidden.", target=raw_path)
        if not allow_absolute:
            if os.path.isabs(probe) or probe.startswith("/") or probe.startswith("\\"):
                raise AuditAbort("PATH_VIOLATION", "Absolute paths are not permitted here.", target=raw_path)
            if re.match(r"^[A-Za-z]:", probe):
                raise AuditAbort("PATH_VIOLATION", "Drive-prefixed paths are not permitted here.", target=raw_path)
    norm_parts = raw_path.replace("\\", "/").split("/")
    if any(p == ".." for p in norm_parts):
        raise AuditAbort("PATH_VIOLATION", "Parent directory traversal ('..') is forbidden.", target=raw_path)
    reserved_err = _has_windows_reserved_component(raw_path)
    if reserved_err:
        raise AuditAbort("PATH_VIOLATION", reserved_err, target=raw_path)


def check_ancestors_no_reparse(abs_path: str, stop_at: Optional[str] = None) -> None:
    """Inspect existing path components from leaf upward for symlinks/junctions/reparse points."""
    cur = os.path.abspath(abs_path)
    stop_norm = os.path.normcase(os.path.abspath(stop_at)) if stop_at else None
    seen: Set[str] = set()
    while True:
        cur_norm = os.path.normcase(cur)
        if cur_norm in seen:
            break
        seen.add(cur_norm)
        if os.path.lexists(cur) and is_reparse_or_symlink(cur):
            raise AuditAbort(
                "PATH_VIOLATION",
                f"Symlink, junction, or reparse point rejected at '{cur}'.",
                target=abs_path,
            )
        if stop_norm is not None and cur_norm == stop_norm:
            break
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent


def resolve_contained_path(
    raw_path: str,
    workspace_root: Optional[str] = None,
    *,
    base_dir: Optional[str] = None,
    must_exist: bool = True,
    expect_file: bool = True,
    allow_absolute: bool = True,
) -> str:
    """Validate lexical rules, ancestor reparse points, and canonical containment."""
    validate_lexical_path(raw_path, allow_absolute=allow_absolute)
    if workspace_root is not None:
        ws_abs = os.path.abspath(workspace_root)
        if is_reparse_or_symlink(ws_abs):
            raise AuditAbort(
                "PATH_VIOLATION",
                "Workspace root itself must not be a symlink or junction.",
                target=workspace_root,
            )
        ws_real = os.path.realpath(ws_abs)
        anchor = os.path.abspath(base_dir) if base_dir else ws_abs
        if os.path.isabs(raw_path):
            joined = os.path.abspath(raw_path)
        else:
            joined = os.path.abspath(os.path.join(anchor, raw_path))
        if not is_within_root(joined, ws_abs):
            raise AuditAbort(
                "PATH_VIOLATION",
                f"Path '{raw_path}' escapes workspace root.",
                target=raw_path,
            )
        check_ancestors_no_reparse(joined, stop_at=ws_abs)
        real = os.path.realpath(joined)
        if not is_within_root(real, ws_real):
            raise AuditAbort(
                "PATH_VIOLATION",
                f"Canonical path for '{raw_path}' escapes workspace root.",
                target=raw_path,
            )
    else:
        anchor = os.path.abspath(base_dir) if base_dir else os.getcwd()
        joined = os.path.abspath(raw_path) if os.path.isabs(raw_path) else os.path.abspath(os.path.join(anchor, raw_path))
        check_ancestors_no_reparse(joined)
        real = os.path.realpath(joined)

    if must_exist:
        if not os.path.exists(real):
            raise AuditAbort("PATH_VIOLATION", f"Target path not found: '{raw_path}'.", target=raw_path)
        if expect_file and not os.path.isfile(real):
            raise AuditAbort("TYPE_MISMATCH", f"Expected regular file, got non-file: '{raw_path}'.", target=raw_path)
        if not expect_file and not os.path.isdir(real):
            raise AuditAbort("TYPE_MISMATCH", f"Expected directory, got non-directory: '{raw_path}'.", target=raw_path)
    return real


def check_extension_allowed(
    path_or_label: str,
    *,
    allowed_exts: Optional[Set[str]] = None,
) -> str:
    """Validate filename extension strictly against allowed extension set (default {'.svg'})."""
    allowed = {e.lower() for e in (allowed_exts or {".svg"})}
    base = os.path.basename(path_or_label)
    lower_base = base.lower()
    _stem, ext = os.path.splitext(lower_base)
    if ext in allowed:
        return ext.lstrip(".")
    raise AuditAbort(
        "TYPE_MISMATCH",
        f"Unsupported, disallowed, or missing file extension ('{ext or 'none'}') for '{path_or_label}'.",
        target=path_or_label,
    )


# ---------------------------------------------------------------------------
# Byte Sniffing, Encoding Validation & Bounded Reading
# ---------------------------------------------------------------------------
def read_bounded_bytes(path: str, max_bytes: int = MAX_INPUT_BYTES) -> bytes:
    """Read file bytes strictly bounded by max_bytes + 1 (no unbounded memory reads)."""
    try:
        st = os.lstat(path)
    except OSError as exc:
        raise AuditAbort("PATH_VIOLATION", f"Unable to stat '{path}': {exc}", target=path) from exc
    if is_reparse_or_symlink(path):
        raise AuditAbort("PATH_VIOLATION", f"Symlink/reparse point rejected: '{path}'.", target=path)
    if not stat.S_ISREG(st.st_mode):
        raise AuditAbort("TYPE_MISMATCH", f"Target is not a regular file: '{path}'.", target=path)
    if st.st_size > max_bytes:
        raise AuditAbort(
            "RESOURCE_LIMIT_EXCEEDED",
            f"File size {st.st_size} bytes exceeds ceiling of {max_bytes} bytes.",
            target=path,
        )
    try:
        with open(path, "rb") as fh:
            data = fh.read(max_bytes + 1)
    except OSError as exc:
        raise AuditAbort("PATH_VIOLATION", f"Unable to read '{path}': {exc}", target=path) from exc
    if len(data) > max_bytes:
        raise AuditAbort(
            "RESOURCE_LIMIT_EXCEEDED",
            f"File content exceeds ceiling of {max_bytes} bytes.",
            target=path,
        )
    return data


def sniff_raster_magic(raw: bytes) -> Optional[str]:
    """Verify strict container framing on PNG, JPEG, or WebP raster bytes."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(raw) >= 24 and raw[8:16] == b"\x00\x00\x00\rIHDR":
            return "png"
        return None
    if raw.startswith(b"\xff\xd8\xff"):
        if len(raw) >= 4 and 0xC0 <= raw[3] <= 0xFE:
            return "jpeg"
        return None
    if len(raw) >= 16 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        if raw[12:16] in (b"VP8 ", b"VP8L", b"VP8X"):
            return "webp"
        return None
    return None


def _is_legal_xml_char(codepoint: int) -> bool:
    return (
        codepoint == 0x09
        or codepoint == 0x0A
        or codepoint == 0x0D
        or (0x20 <= codepoint <= 0xD7FF)
        or (0xE000 <= codepoint <= 0xFFFD)
        or (0x10000 <= codepoint <= 0x10FFFF)
    )


def sniff_and_decode_svg(
    raw_bytes: bytes,
    file_label: str = "",
    *,
    max_bytes: int = MAX_INPUT_BYTES,
) -> Tuple[str, str]:
    """Reject binary masquerades, unsupported encodings, NULs, and XML-illegal control chars."""
    if len(raw_bytes) > max_bytes:
        raise AuditAbort(
            "RESOURCE_LIMIT_EXCEEDED",
            f"Input size {len(raw_bytes)} bytes exceeds ceiling of {max_bytes} bytes.",
            file_label=file_label,
        )
    if not raw_bytes:
        raise AuditAbort("TYPE_MISMATCH", "Input is empty (0 bytes).", file_label=file_label)

    # Reject UTF-32 BOM before UTF-16 BOM (UTF-32LE shares b"\xff\xfe" prefix!)
    if raw_bytes.startswith(b"\xff\xfe\x00\x00") or raw_bytes.startswith(b"\x00\x00\xfe\xff"):
        raise AuditAbort(
            "TYPE_MISMATCH",
            "UTF-32 encoding is not supported; use UTF-8 or UTF-16 with BOM.",
            file_label=file_label,
        )

    # Check known binary signatures before text decode
    for sig, label in BINARY_SIGNATURES:
        if raw_bytes.startswith(sig):
            raise AuditAbort(
                "TYPE_MISMATCH",
                f"Binary {label} signature detected instead of SVG XML.",
                file_label=file_label,
            )
    if len(raw_bytes) >= 12 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP":
        raise AuditAbort(
            "TYPE_MISMATCH",
            "Binary WebP signature detected instead of SVG XML.",
            file_label=file_label,
        )

    # Decode strictly according to BOM or UTF-8
    encoding = "utf-8"
    payload = raw_bytes
    if raw_bytes.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8-sig"
        payload = raw_bytes[3:]
        try:
            text = payload.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise AuditAbort(
                "TYPE_MISMATCH",
                f"Invalid UTF-8 byte sequence at offset {exc.start}.",
                file_label=file_label,
            ) from exc
    elif raw_bytes.startswith(b"\xff\xfe"):
        encoding = "utf-16-le"
        payload = raw_bytes[2:]
        if len(payload) % 2 != 0:
            raise AuditAbort(
                "TYPE_MISMATCH",
                "Truncated odd-byte UTF-16LE input.",
                file_label=file_label,
            )
        try:
            text = payload.decode("utf-16-le", errors="strict")
        except UnicodeDecodeError as exc:
            raise AuditAbort(
                "TYPE_MISMATCH",
                f"Invalid UTF-16LE byte sequence at offset {exc.start}.",
                file_label=file_label,
            ) from exc
    elif raw_bytes.startswith(b"\xfe\xff"):
        encoding = "utf-16-be"
        payload = raw_bytes[2:]
        if len(payload) % 2 != 0:
            raise AuditAbort(
                "TYPE_MISMATCH",
                "Truncated odd-byte UTF-16BE input.",
                file_label=file_label,
            )
        try:
            text = payload.decode("utf-16-be", errors="strict")
        except UnicodeDecodeError as exc:
            raise AuditAbort(
                "TYPE_MISMATCH",
                f"Invalid UTF-16BE byte sequence at offset {exc.start}.",
                file_label=file_label,
            ) from exc
    else:
        # Detect BOM-less UTF-16 or embedded NULs immediately
        if b"\x00" in raw_bytes:
            raise AuditAbort(
                "TYPE_MISMATCH",
                "NUL byte (U+0000) or BOM-less UTF-16 detected before XML parse.",
                file_label=file_label,
            )
        try:
            text = raw_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise AuditAbort(
                "TYPE_MISMATCH",
                f"Invalid UTF-8 byte sequence at offset {exc.start}.",
                file_label=file_label,
            ) from exc

    # Scan decoded characters for U+0000 or XML-illegal control characters
    line = 1
    col = 1
    for ch in text:
        cp = ord(ch)
        if cp == 0 or not _is_legal_xml_char(cp):
            raise AuditAbort(
                "TYPE_MISMATCH",
                f"Illegal XML control character U+{cp:04X} at line {line}, column {col}.",
                line=line,
                column=col,
                file_label=file_label,
            )
        if ch == "\n":
            line += 1
            col = 1
        else:
            col += 1

    # Quick non-SVG masquerade check on leading non-whitespace prolog
    lead = text.lstrip()
    lead_lower = lead[:256].lower()
    if lead_lower.startswith("<!doctype html") or lead_lower.startswith("<html"):
        raise AuditAbort(
            "TYPE_MISMATCH",
            "HTML document detected instead of SVG XML.",
            file_label=file_label,
        )
    if (
        re.match(r"^(?:import\s+|export\s+(?:default|const|function|class)\s+)", lead)
        and "<svg" not in lead[:4096].lower()
    ):
        raise AuditAbort(
            "TYPE_MISMATCH",
            "Source code module (TS/JS/TSX/Vue) detected instead of SVG XML.",
            file_label=file_label,
        )
    if not lead.startswith("<"):
        raise AuditAbort(
            "TYPE_MISMATCH",
            "Input does not begin with XML markup.",
            file_label=file_label,
        )

    return text, encoding


def normalize_utf16_xml_decl(text: str, encoding: str) -> str:
    """When feeding UTF-8 bytes of a decoded UTF-16 document to Expat, swap matching UTF-16 decl encoding."""
    if encoding == "utf-16-le":
        return re.sub(
            r'^(<\?xml\b[^>]*?encoding\s*=\s*["\'])(?:UTF-16|UTF-16LE)(["\'])',
            r"\1UTF-8\2",
            text,
            count=1,
            flags=re.IGNORECASE,
        )
    if encoding == "utf-16-be":
        return re.sub(
            r'^(<\?xml\b[^>]*?encoding\s*=\s*["\'])(?:UTF-16|UTF-16BE)(["\'])',
            r"\1UTF-8\2",
            text,
            count=1,
            flags=re.IGNORECASE,
        )
    return text


# ---------------------------------------------------------------------------
# Prolog-Scoped DTD / Entity Guard & Closed W3C DOCTYPE Strip
# ---------------------------------------------------------------------------
def _scan_prolog_for_dtd(text: str, file_label: str) -> Optional[Tuple[int, int, str]]:
    """Scan strictly the XML prolog (outside comments/PIs) for <!DOCTYPE or <!ENTITY.

    Rejects both standard uppercase declarations and case-evading <!doctype/<!entity variants.
    Returns (start_idx, end_idx, literal_slice) for the first <!DOCTYPE found,
    raises AuditAbort('DTD_FORBIDDEN') on <!ENTITY or malformed/unclosed DOCTYPE.
    """
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
            continue
        if text.startswith("<!--", i):
            end = text.find("-->", i + 4)
            if end == -1:
                return None  # Let Expat emit XML_SYNTAX_ERROR
            i = end + 3
            continue
        if text.startswith("<?", i):
            end = text.find("?>", i + 2)
            if end == -1:
                return None
            i = end + 2
            continue
        if text[i : i + 8].upper() == "<!ENTITY":
            raise AuditAbort(
                "DTD_FORBIDDEN",
                "XML ENTITY declarations are strictly forbidden.",
                file_label=file_label,
            )
        if text[i : i + 9].upper() == "<!DOCTYPE":
            # Locate end of DOCTYPE declaration accounting for quotes and internal subset '['
            j = i + 9
            in_quote: Optional[str] = None
            bracket_depth = 0
            while j < n:
                c = text[j]
                if in_quote:
                    if c == in_quote:
                        in_quote = None
                else:
                    if c in ('"', "'"):
                        in_quote = c
                    elif c == "[":
                        bracket_depth += 1
                    elif c == "]":
                        if bracket_depth > 0:
                            bracket_depth -= 1
                    elif c == ">" and bracket_depth == 0:
                        return (i, j + 1, text[i : j + 1])
                j += 1
            raise AuditAbort(
                "DTD_FORBIDDEN",
                "Unterminated <!DOCTYPE> declaration rejected.",
                file_label=file_label,
            )
        # First non-comment/non-PI/non-DTD markup reached (root element start)
        break
    return None


def _apply_prolog_dtd_policy(
    text: str,
    allow_w3c_doctype_strip: bool,
    file_label: str,
) -> Tuple[str, bool]:
    dtd_hit = _scan_prolog_for_dtd(text, file_label)
    if dtd_hit is None:
        return text, False
    start, end, literal = dtd_hit
    if not literal.startswith("<!DOCTYPE"):
        raise AuditAbort(
            "DTD_FORBIDDEN",
            "Malformed or non-uppercase DOCTYPE declaration rejected per XML 1.0 grammar.",
            file_label=file_label,
        )
    if not allow_w3c_doctype_strip:
        raise AuditAbort(
            "DTD_FORBIDDEN",
            "XML <!DOCTYPE> declarations are forbidden unless entity-free W3C header stripping is explicitly authorized.",
            file_label=file_label,
        )
    if "[" in literal or "<!ENTITY" in literal.upper():
        raise AuditAbort(
            "DTD_FORBIDDEN",
            "<!DOCTYPE> with internal subset or entity declarations cannot be stripped.",
            file_label=file_label,
        )
    if not any(pat.match(literal) for pat in W3C_SVG_DOCTYPE_PATTERNS):
        raise AuditAbort(
            "DTD_FORBIDDEN",
            "Only exact uppercase entity-free W3C SVG 1.0/1.1 DOCTYPE declarations may be stripped.",
            file_label=file_label,
        )
    stripped = text[:start] + text[end:]
    # Confirm no second DOCTYPE/ENTITY lurks in remaining prolog
    if _scan_prolog_for_dtd(stripped, file_label) is not None:
        raise AuditAbort(
            "DTD_FORBIDDEN",
            "Multiple <!DOCTYPE> declarations are forbidden.",
            file_label=file_label,
        )
    return stripped, True


# ---------------------------------------------------------------------------
# Hardened Expat Streaming Parser
# ---------------------------------------------------------------------------
def _create_hardened_expat(file_label: str) -> expat.XMLParserType:
    """Create a hardened Expat parser with fail-closed DTD/entity handlers."""
    parser = expat.ParserCreate("UTF-8", " ")
    parser.namespace_prefixes = True
    parser.buffer_text = True
    if hasattr(parser, "SetParamEntityParsing"):
        parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    if hasattr(parser, "SetBillionLaughsAttackProtectionMaximumAmplification"):
        try:
            parser.SetBillionLaughsAttackProtectionMaximumAmplification(2.0)
        except Exception:
            pass
    if hasattr(parser, "SetBillionLaughsAttackProtectionActivationThreshold"):
        try:
            parser.SetBillionLaughsAttackProtectionActivationThreshold(10_000)
        except Exception:
            pass

    def _dtd_abort(*_args: Any, **_kwargs: Any) -> None:
        raise AuditAbort(
            "DTD_FORBIDDEN",
            "DTD, entity, or external entity constructs are strictly forbidden.",
            line=parser.CurrentLineNumber,
            column=parser.CurrentColumnNumber + 1,
            file_label=file_label,
        )

    parser.StartDoctypeDeclHandler = _dtd_abort
    parser.EndDoctypeDeclHandler = _dtd_abort
    parser.EntityDeclHandler = _dtd_abort
    parser.UnparsedEntityDeclHandler = _dtd_abort
    parser.NotationDeclHandler = _dtd_abort
    parser.ElementDeclHandler = _dtd_abort
    parser.AttlistDeclHandler = _dtd_abort
    parser.ExternalEntityRefHandler = lambda *_a, **_k: _dtd_abort()
    parser.SkippedEntityHandler = _dtd_abort
    return parser


def _split_expat_name(expanded: str) -> Tuple[str, str]:
    """Split Expat 'uri local' or 'uri local prefix' expanded name."""
    parts = expanded.split(" ")
    if len(parts) == 1:
        return "", parts[0]
    if len(parts) == 2:
        return parts[0], parts[1]
    return parts[0], parts[1]


def _extract_attr_prefix(expanded: str) -> Optional[str]:
    parts = expanded.split(" ")
    if len(parts) >= 3:
        return parts[2]
    return None


def _iter_css_rule_blocks(css_text: str) -> Tuple[List[Tuple[str, str]], bool]:
    """Iterate CSS rule blocks (selector_raw, body_raw) with quote, paren, and escape awareness."""
    rules: List[Tuple[str, str]] = []
    had_unclosed = False
    n = len(css_text)
    i = 0
    buf: List[str] = []
    in_quote: Optional[str] = None
    paren_depth = 0
    while i < n:
        ch = css_text[i]
        if ch == "\\" and i + 1 < n:
            buf.append(ch)
            buf.append(css_text[i + 1])
            i += 2
            continue
        if in_quote:
            buf.append(ch)
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "(":
            paren_depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch == ")" and paren_depth > 0:
            paren_depth -= 1
            buf.append(ch)
            i += 1
            continue
        if ch == ";" and paren_depth == 0:
            buf.clear()
            i += 1
            continue
        if ch == "{" and paren_depth == 0:
            prelude = "".join(buf).strip()
            buf.clear()
            j = i + 1
            brace_depth = 1
            b_quote: Optional[str] = None
            b_paren = 0
            while j < n and brace_depth > 0:
                c = css_text[j]
                if c == "\\" and j + 1 < n:
                    j += 2
                    continue
                if b_quote:
                    if c == b_quote:
                        b_quote = None
                else:
                    if c in ('"', "'"):
                        b_quote = c
                    elif c == "(":
                        b_paren += 1
                    elif c == ")" and b_paren > 0:
                        b_paren -= 1
                    elif c == "{" and b_paren == 0:
                        brace_depth += 1
                    elif c == "}" and b_paren == 0:
                        brace_depth -= 1
                        if brace_depth == 0:
                            break
                j += 1
            if brace_depth != 0:
                had_unclosed = True
                break
            body = css_text[i + 1 : j]
            if prelude.startswith("@"):
                if not prelude.lower().startswith(("@import", "@namespace", "@font-face", "@keyframes", "@-webkit-keyframes")):
                    nested_rules, nested_unclosed = _iter_css_rule_blocks(body)
                    rules.extend(nested_rules)
                    had_unclosed = had_unclosed or nested_unclosed
            elif prelude:
                rules.append((prelude, body))
            i = j + 1
            continue
        buf.append(ch)
        i += 1
    return rules, had_unclosed


def _parse_style_rules(css_text: str, line: int, col: int) -> List[Tuple[str, Dict[str, str], int, int]]:
    """Parse simple static CSS rules (selector { prop: val; }) after stripping comments."""
    cleaned = strip_css_comments_iterative(css_text)
    rules: List[Tuple[str, Dict[str, str], int, int]] = []
    rule_blocks, _had_unclosed = _iter_css_rule_blocks(cleaned)
    for selector_group, body in rule_blocks:
        decls = parse_css_declarations(body)
        if not decls:
            continue
        for sel in selector_group.split(","):
            s = sel.strip()
            if s:
                rules.append((s, decls, line, col))
    return rules


def parse_svg_bytes(
    raw_bytes: bytes,
    file_label: str = "",
    *,
    allow_w3c_doctype_strip: bool = False,
    max_bytes: int = MAX_INPUT_BYTES,
    deadline: Optional[float] = None,
) -> ParsedSVG:
    """Decode, DTD-guard, and strictly parse SVG bytes via hardened Expat."""
    _check_deadline(deadline, file_label)
    input_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    text, encoding = sniff_and_decode_svg(raw_bytes, file_label, max_bytes=max_bytes)
    text_for_xml = normalize_utf16_xml_decl(text, encoding)
    xml_decl_present = text_for_xml.lstrip().startswith("<?xml")
    text_for_xml, dtd_stripped = _apply_prolog_dtd_policy(
        text_for_xml, allow_w3c_doctype_strip, file_label
    )

    parser = _create_hardened_expat(file_label)
    nodes: List[ASTNode] = []
    id_map: Dict[str, int] = {}
    duplicate_ids: List[Tuple[str, int, int]] = []
    comments: List[Tuple[str, int, int]] = []
    pis: List[Tuple[str, str, int, int]] = []
    editor_ns_set: Set[str] = set()
    css_rules: List[Tuple[str, Dict[str, str], int, int]] = []
    stack: List[int] = []
    pending_ns: List[Tuple[str, str]] = []
    in_cdata = False
    cdata_buf: List[str] = []
    cdata_pos: Tuple[int, int] = (1, 1)
    total_text_bytes = 0
    has_cdata = False

    def _on_ns_start(prefix: Optional[str], uri: Optional[str]) -> None:
        p = prefix or ""
        u = uri or ""
        pending_ns.append((p, u))
        if u and u not in (SVG_NS, XLINK_NS, XML_NS, XMLNS_NS):
            editor_ns_set.add(u)

    def _on_start(raw_name: str, attrs: Dict[str, str]) -> None:
        nonlocal pending_ns
        if len(nodes) >= MAX_AST_ELEMENTS:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Element count exceeds ceiling of {MAX_AST_ELEMENTS}.",
                line=parser.CurrentLineNumber,
                column=parser.CurrentColumnNumber + 1,
                file_label=file_label,
            )
        if len(nodes) % 256 == 0:
            _check_deadline(deadline, file_label)
        depth = len(stack) + 1
        if depth > MAX_XML_DEPTH:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"XML nesting depth exceeds ceiling of {MAX_XML_DEPTH}.",
                line=parser.CurrentLineNumber,
                column=parser.CurrentColumnNumber + 1,
                file_label=file_label,
            )
        if len(attrs) > MAX_ATTRS_PER_ELEMENT:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Element attribute count ({len(attrs)}) exceeds ceiling of {MAX_ATTRS_PER_ELEMENT}.",
                line=parser.CurrentLineNumber,
                column=parser.CurrentColumnNumber + 1,
                file_label=file_label,
            )

        ns_uri, local_tag = _split_expat_name(raw_name)
        prefix = _extract_attr_prefix(raw_name)
        display_tag = f"{prefix}:{local_tag}" if prefix else local_tag
        local_attrs: Dict[str, str] = {}
        attr_ns: Dict[str, Tuple[str, str]] = {}
        has_xlink = False
        xlink_href: Optional[str] = None
        plain_href: Optional[str] = None
        xml_id = ""
        xml_base_val: Optional[str] = None
        line = parser.CurrentLineNumber
        col = parser.CurrentColumnNumber + 1

        for k, v in attrs.items():
            a_ns, a_local = _split_expat_name(k)
            a_prefix = _extract_attr_prefix(k)
            al = a_local.lower()
            v_bytes = len(v.encode("utf-8"))
            is_data_href = (
                al == "href"
                and (a_ns in ("", XLINK_NS))
                and v.lstrip().lower().startswith("data:")
            )
            limit = MAX_DATA_URI_ATTR_BYTES if is_data_href else MAX_ATTR_VALUE_BYTES
            if v_bytes > limit:
                raise AuditAbort(
                    "RESOURCE_LIMIT_EXCEEDED",
                    f"Attribute '{a_local}' value ({v_bytes} bytes) exceeds ceiling of {limit} bytes.",
                    line=line,
                    column=col,
                    target=xml_id or display_tag,
                    file_label=file_label,
                )
            attr_ns[k] = (a_ns, a_local)
            # Keep original attr key mapping plus lowercase local fallback
            if al not in local_attrs or a_ns == "":
                local_attrs[al] = v
            if a_ns == XLINK_NS or (a_prefix == "xlink"):
                has_xlink = True
                if al == "href":
                    xlink_href = v
            elif a_ns == "" and al == "href":
                plain_href = v
            if a_ns == XML_NS and al == "base":
                xml_base_val = v
            if al == "id" and a_ns in ("", XML_NS):
                xml_id = v

        node = ASTNode(
            node_id=len(nodes),
            tag=local_tag.lower(),
            raw_tag=display_tag,
            ns=ns_uri,
            attrs=dict(attrs),
            local_attrs=local_attrs,
            attr_ns=attr_ns,
            ns_bindings=pending_ns,
            xml_id=xml_id,
            line=line,
            column=col,
            parent=stack[-1] if stack else None,
            has_xlink_attr=has_xlink,
            xlink_href=xlink_href,
            plain_href=plain_href,
            xml_base=xml_base_val,
        )
        pending_ns = []
        nodes.append(node)
        if stack:
            parent_node = nodes[stack[-1]]
            parent_node.children.append(node.node_id)
            parent_node.content_parts.append(("child", node.node_id))
        stack.append(node.node_id)

        if xml_id:
            if xml_id in id_map:
                duplicate_ids.append((xml_id, line, col))
            else:
                id_map[xml_id] = node.node_id

    def _on_end(_raw_name: str) -> None:
        if stack:
            idx = stack.pop()
            node = nodes[idx]
            if node.tag == "style":
                css_content = "".join(node.text_parts)
                css_rules.extend(_parse_style_rules(css_content, node.line, node.column))

    def _on_char(data: str) -> None:
        nonlocal total_text_bytes
        total_text_bytes += len(data.encode("utf-8"))
        if total_text_bytes > MAX_TOTAL_TEXT_BYTES:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Total text content exceeds ceiling of {MAX_TOTAL_TEXT_BYTES} bytes.",
                line=parser.CurrentLineNumber,
                column=parser.CurrentColumnNumber + 1,
                file_label=file_label,
            )
        if stack:
            parent = nodes[stack[-1]]
            parent.text_parts.append(data)
            if not in_cdata:
                parent.non_cdata_text_parts.append(data)
            if parent.content_parts and parent.content_parts[-1][0] == "text":
                prev_txt = parent.content_parts[-1][1]
                parent.content_parts[-1] = ("text", prev_txt + data)
            else:
                parent.content_parts.append(("text", data))
        if in_cdata:
            cdata_buf.append(data)

    def _on_comment(data: str) -> None:
        nonlocal total_text_bytes
        total_text_bytes += len(data.encode("utf-8"))
        if total_text_bytes > MAX_TOTAL_TEXT_BYTES:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Total text/comment content exceeds ceiling of {MAX_TOTAL_TEXT_BYTES} bytes.",
                line=parser.CurrentLineNumber,
                column=parser.CurrentColumnNumber + 1,
                file_label=file_label,
            )
        comments.append((data, parser.CurrentLineNumber, parser.CurrentColumnNumber + 1))

    def _on_pi(target: str, data: str) -> None:
        pis.append((target, data, parser.CurrentLineNumber, parser.CurrentColumnNumber + 1))

    def _on_xml_decl(_version: Optional[str], decl_encoding: Optional[str], _standalone: int) -> None:
        if decl_encoding is not None:
            norm_decl = decl_encoding.strip().lower()
            if norm_decl != "utf-8":
                raise AuditAbort(
                    "TYPE_MISMATCH",
                    f"Declared XML encoding '{decl_encoding}' conflicts with detected byte encoding '{encoding}'.",
                    line=1,
                    column=1,
                    file_label=file_label,
                )

    def _on_cdata_start() -> None:
        nonlocal in_cdata, cdata_buf, cdata_pos, has_cdata
        in_cdata = True
        has_cdata = True
        cdata_buf = []
        cdata_pos = (parser.CurrentLineNumber, parser.CurrentColumnNumber + 1)

    def _on_cdata_end() -> None:
        nonlocal in_cdata
        if stack:
            nodes[stack[-1]].cdata_parts.append(("".join(cdata_buf), cdata_pos[0], cdata_pos[1]))
        in_cdata = False
        cdata_buf.clear()

    parser.XmlDeclHandler = _on_xml_decl
    parser.StartNamespaceDeclHandler = _on_ns_start
    parser.StartElementHandler = _on_start
    parser.EndElementHandler = _on_end
    parser.CharacterDataHandler = _on_char
    parser.CommentHandler = _on_comment
    parser.ProcessingInstructionHandler = _on_pi
    parser.StartCdataSectionHandler = _on_cdata_start
    parser.EndCdataSectionHandler = _on_cdata_end

    utf8_bytes = text_for_xml.encode("utf-8")
    chunk_size = 64 * 1024
    try:
        for offset in range(0, len(utf8_bytes), chunk_size):
            _check_deadline(deadline, file_label)
            chunk = utf8_bytes[offset : offset + chunk_size]
            is_final = offset + chunk_size >= len(utf8_bytes)
            parser.Parse(chunk, is_final)
    except AuditAbort:
        raise
    except expat.ExpatError as exc:
        raise AuditAbort(
            "XML_SYNTAX_ERROR",
            f"XML well-formedness error: {expat.ErrorString(exc.code)}.",
            line=exc.lineno,
            column=exc.offset + 1,
            file_label=file_label,
            exit_code=EXIT_FINDINGS,
        ) from exc

    if not nodes:
        raise AuditAbort(
            "XML_SYNTAX_ERROR",
            "Document contains no XML root element.",
            file_label=file_label,
            exit_code=EXIT_FINDINGS,
        )

    root = nodes[0]
    if root.tag != "svg":
        raise AuditAbort(
            "TYPE_MISMATCH",
            f"Root element must be <svg>, found <{root.raw_tag}>.",
            line=root.line,
            column=root.column,
            target=root.raw_tag,
            file_label=file_label,
        )

    return ParsedSVG(
        file_label=file_label,
        raw_bytes=raw_bytes,
        text=text,
        encoding=encoding,
        input_sha256=input_sha256,
        dtd_stripped=dtd_stripped,
        nodes=nodes,
        root_idx=0,
        id_map=id_map,
        duplicate_ids=duplicate_ids,
        comments=comments,
        processing_instructions=pis,
        editor_namespaces=sorted(editor_ns_set),
        xml_decl_present=xml_decl_present,
        css_rules=css_rules,
        has_cdata=has_cdata,
        raster_data_bytes=0,
    )


# ---------------------------------------------------------------------------
# CSS Comment, Escape, Declaration & URL Scanners
# ---------------------------------------------------------------------------
def strip_css_comments_iterative(css_text: str) -> str:
    """Iteratively remove CSS /* ... */ comments (prevents / * comment * / reconstruction)."""
    prev = css_text
    for _ in range(16):
        out: List[str] = []
        i = 0
        n = len(prev)
        found = False
        while i < n:
            if prev[i] == "/" and i + 1 < n and prev[i + 1] == "*":
                found = True
                end = prev.find("*/", i + 2)
                if end == -1:
                    # Unclosed comment consumes remainder safely
                    break
                out.append(" ")
                i = end + 2
            else:
                out.append(prev[i])
                i += 1
        curr = "".join(out)
        if not found or curr == prev:
            return curr
        prev = curr
    return prev


def decode_css_escapes(text: str) -> Tuple[str, bool]:
    """Decode CSS backslash hex/literal escapes; returns (decoded_text, had_escape)."""
    if "\\" not in text:
        return text, False
    out: List[str] = []
    i = 0
    n = len(text)
    had_escape = False
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            had_escape = True
            j = i + 1
            hex_digits: List[str] = []
            while j < n and len(hex_digits) < 6 and text[j] in "0123456789abcdefABCDEF":
                hex_digits.append(text[j])
                j += 1
            if hex_digits:
                try:
                    cp = int("".join(hex_digits), 16)
                    if cp == 0 or cp > 0x10FFFF or (0xD800 <= cp <= 0xDFFF):
                        out.append("\uFFFD")
                    else:
                        out.append(chr(cp))
                except ValueError:
                    out.append("\uFFFD")
                if j < n and text[j] in " \t\r\n\f":
                    j += 1
                i = j
            else:
                nxt = text[j]
                if nxt == "\r" and j + 1 < n and text[j + 1] == "\n":
                    i = j + 2
                elif nxt in "\r\n\f":
                    i = j + 1
                else:
                    out.append(nxt)
                    i = j + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out), had_escape


def _split_css_declarations(body: str) -> List[str]:
    """Split CSS declarations on top-level semicolons outside quotes and parentheses."""
    parts: List[str] = []
    buf: List[str] = []
    in_quote: Optional[str] = None
    paren_depth = 0
    i = 0
    n = len(body)
    while i < n:
        ch = body[i]
        if ch == "\\" and i + 1 < n:
            buf.append(ch)
            buf.append(body[i + 1])
            i += 2
            continue
        if in_quote:
            buf.append(ch)
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ('"', "'"):
                in_quote = ch
                buf.append(ch)
            elif ch == "(":
                paren_depth += 1
                buf.append(ch)
            elif ch == ")" and paren_depth > 0:
                paren_depth -= 1
                buf.append(ch)
            elif ch == ";" and paren_depth == 0:
                parts.append("".join(buf))
                buf.clear()
                i += 1
                continue
            else:
                buf.append(ch)
        i += 1
    if buf:
        parts.append("".join(buf))
    return parts


def parse_css_declarations(body: str) -> Dict[str, str]:
    """Parse CSS property: value pairs into a lowercase-key dict."""
    decls: Dict[str, str] = {}
    cleaned = strip_css_comments_iterative(body)
    for part in _split_css_declarations(cleaned):
        if ":" not in part:
            continue
        prop, val = part.split(":", 1)
        p = prop.strip().lower()
        v = val.strip()
        if p and v:
            # Strip trailing !important for static analysis while preserving value
            v = re.sub(r"\s*!important\s*$", "", v, flags=re.IGNORECASE)
            decls[p] = v
    return decls


_CSS_URL_START_RE = re.compile(r"(?<![A-Za-z0-9_-])url\s*\(", re.IGNORECASE)


def extract_css_urls_with_status(css_value: str) -> Tuple[List[str], bool]:
    """Extract url(...) argument strings with quote/paren/escape awareness; also detects unclosed url(."""
    urls: List[str] = []
    had_unclosed = False
    n = len(css_value)
    pos = 0
    while pos < n:
        match = _CSS_URL_START_RE.search(css_value, pos)
        if not match:
            break
        j = match.end()
        in_quote: Optional[str] = None
        paren_depth = 0
        closed = False
        while j < n:
            c = css_value[j]
            if c == "\\" and j + 1 < n:
                j += 2
                continue
            if in_quote:
                if c == in_quote:
                    in_quote = None
            else:
                if c in ('"', "'"):
                    in_quote = c
                elif c == "(":
                    paren_depth += 1
                elif c == ")":
                    if paren_depth > 0:
                        paren_depth -= 1
                    else:
                        closed = True
                        break
            j += 1
        raw = css_value[match.end() : j].strip()
        if not closed:
            had_unclosed = True
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
            raw = raw[1:-1].strip()
        elif raw and raw[0] in ("'", '"') and not closed:
            raw = raw[1:].strip()
        urls.append(raw)
        pos = j + 1 if closed else n
    return urls, had_unclosed


def extract_css_urls(css_value: str) -> List[str]:
    """Extract all url(...) argument strings from CSS text (after comment/escape handling)."""
    urls, _had_unclosed = extract_css_urls_with_status(css_value)
    return urls


def _matches_simple_selector(selector: str, node: ASTNode) -> bool:
    """Best-effort static matcher for simple selectors: tag, #id, .class, or combos."""
    sel = selector.strip()
    if not sel or any(comb in sel for comb in (" ", ">", "+", "~", "[", ":")):
        # For compound descendant selectors, match the rightmost simple token conservatively
        parts = re.split(r"[\s>+~]+", sel)
        sel = parts[-1].split(":")[0].split("[")[0].strip() if parts else ""
    if not sel:
        return False
    if sel == "*":
        return True
    m_tag = re.match(r"^[A-Za-z_][A-Za-z0-9_-]*", sel)
    if m_tag and m_tag.group(0).lower() != node.tag:
        return False
    for m_id in re.finditer(r"#([A-Za-z0-9_-]+)", sel):
        if node.xml_id != m_id.group(1):
            return False
    classes = set(node.local_attrs.get("class", "").split())
    for m_cls in re.finditer(r"\.([A-Za-z0-9_-]+)", sel):
        if m_cls.group(1) not in classes:
            return False
    if not m_tag and "#" not in sel and "." not in sel:
        return False
    return True


def _effective_node_props(node: ASTNode, css_rules: Sequence[Tuple[str, Dict[str, str], int, int]]) -> Dict[str, str]:
    """Compute merged static properties: presentation attrs < <style> rules < inline style."""
    props: Dict[str, str] = {}
    for k, v in node.local_attrs.items():
        if k in CSS_URL_PRESENTATION_ATTRS or k in (
            "opacity", "fill-opacity", "stroke-opacity", "stroke-width",
            "stroke-linecap", "stroke-linejoin", "stroke-miterlimit",
            "fill-rule", "clip-rule", "display", "visibility",
            "font-family", "font-size", "font-weight", "text-anchor",
            "dominant-baseline", "direction", "unicode-bidi",
            "shape-rendering", "vector-effect", "paint-order",
            "color-interpolation-filters", "mask-type", "transform",
            "transform-origin", "transform-box", "overflow",
            "mix-blend-mode", "background-color",
        ):
            props[k] = v.strip()
    for sel, decls, _line, _col in css_rules:
        if _matches_simple_selector(sel, node):
            props.update(decls)
    inline_style = node.local_attrs.get("style")
    if inline_style:
        props.update(parse_css_declarations(inline_style))
    return props


_INHERITABLE_SVG_PROPS = frozenset({
    "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
    "stroke-miterlimit", "fill-rule", "clip-rule", "color", "font-family",
    "font-size", "font-weight", "text-anchor", "dominant-baseline",
    "direction", "unicode-bidi", "visibility", "display", "vector-effect",
    "color-interpolation-filters", "paint-order", "shape-rendering",
})


def _inherited_node_props(node: ASTNode, parsed: ParsedSVG) -> Dict[str, str]:
    """Resolve inherited presentation & CSS properties along ancestor chain root -> node."""
    chain: List[ASTNode] = []
    cur: Optional[int] = node.node_id
    seen: Set[int] = set()
    while cur is not None and cur not in seen and 0 <= cur < len(parsed.nodes):
        seen.add(cur)
        cn = parsed.nodes[cur]
        chain.append(cn)
        cur = cn.parent
    merged: Dict[str, str] = {}
    for idx, ancestor in enumerate(reversed(chain)):
        ancestor_props = _effective_node_props(ancestor, parsed.css_rules)
        if idx < len(chain) - 1:
            for k, v in ancestor_props.items():
                if k in _INHERITABLE_SVG_PROPS:
                    merged[k] = v
        else:
            merged.update(ancestor_props)
    return merged


# ---------------------------------------------------------------------------
# URI, Data-URI, SMIL, CDATA & CSS Hazard Classifiers
# ---------------------------------------------------------------------------
def _collapse_uri_whitespace_controls(uri: str) -> Tuple[str, bool]:
    """Collapse ASCII whitespace/control characters used for scheme obfuscation."""
    had_embedded_ctrl = False
    stripped_outer = uri.strip()
    out: List[str] = []
    for ch in stripped_outer:
        cp = ord(ch)
        if cp <= 0x20 or cp == 0x7F:
            had_embedded_ctrl = True
            continue
        out.append(ch)
    return "".join(out), had_embedded_ctrl


def _inspect_data_uri(uri: str, *, allow_raster: bool = True) -> Tuple[str, str, int]:
    """Inspect data: URI framing and decoded payload.

    Returns (classification, detail_message, decoded_len).
    classification in {'safe-raster', 'blocked-svg', 'blocked-active', 'blocked-malformed', 'blocked-disallowed'}.
    """
    m = re.match(r"^data:([^;,]*)(;[^,]*)?,(.*)$", uri, flags=re.IGNORECASE | re.DOTALL)
    if not m:
        return "blocked-malformed", "Malformed data: URI missing comma separator.", 0
    mime_raw = m.group(1).strip().lower()
    params_raw = (m.group(2) or "").lower()
    payload = m.group(3)
    if mime_raw in ("image/svg+xml", "text/html", "application/xhtml+xml", "text/javascript", "application/javascript"):
        return "blocked-svg" if mime_raw == "image/svg+xml" else "blocked-active", (
            f"Nested active/markup MIME type '{mime_raw}' in data: URI."
        ), 0
    if mime_raw not in ("image/png", "image/jpeg", "image/webp"):
        return "blocked-disallowed", f"Disallowed data: URI MIME type '{mime_raw or 'empty'}'.", 0
    if not allow_raster:
        return "blocked-disallowed", f"data:{mime_raw} is not permitted in this attribute context.", 0
    if ";base64" not in params_raw:
        return "blocked-malformed", f"Non-base64 data:{mime_raw} URI rejected.", 0
    cleaned_b64 = re.sub(r"\s+", "", payload)
    if len(cleaned_b64) > MAX_DATA_URI_ATTR_BYTES:
        return "blocked-malformed", "Base64 payload exceeds attribute ceiling.", 0
    try:
        raw = base64.b64decode(cleaned_b64, validate=True)
    except (binascii.Error, ValueError):
        return "blocked-malformed", "Invalid base64 encoding in data: URI.", 0
    if not raw:
        return "blocked-malformed", "Empty base64 payload in data: URI.", 0
    sniffed = sniff_raster_magic(raw)
    expected = {"image/png": "png", "image/jpeg": "jpeg", "image/webp": "webp"}[mime_raw]
    if sniffed != expected:
        return "blocked-malformed", (
            f"data:{mime_raw} payload magic bytes do not match declared {expected.upper()} container."
        ), len(raw)
    # Polyglot defense: reject leading SVG/HTML/script markup masquerading inside trailing bytes check on header
    head_lower = raw[:256].lower()
    if b"<svg" in head_lower or b"<script" in head_lower or b"<html" in head_lower:
        return "blocked-active", "Active HTML/SVG markup detected inside raster data: URI header.", len(raw)
    # Also scan full tail/body for embedded SVG script tags in PNG/WebP metadata chunks
    raw_lower = raw.lower()
    if b"<script" in raw_lower or b"javascript:" in raw_lower:
        return "blocked-active", "Suspicious script signature detected inside raster data: URI metadata.", len(raw)
    return "safe-raster", f"Verified {expected.upper()} data URI ({len(raw)} bytes).", len(raw)


def classify_uri(
    raw_uri: str,
    *,
    allow_same_doc_fragment: bool = True,
    allow_raster_data_uri: bool = True,
    allow_workspace_sprite: bool = False,
) -> Tuple[str, str]:
    """Classify a URI reference strictly against the local-first security policy.

    Returns (kind, detail):
      kind in {'fragment', 'data-raster', 'workspace-sprite', 'empty', 'hazard'}.
    """
    if raw_uri is None:
        return "empty", ""
    trimmed = raw_uri.strip()
    if not trimmed:
        return "empty", ""

    collapsed, had_ctrl = _collapse_uri_whitespace_controls(trimmed)
    # Check percent-decoded and HTML-decoded variants for obfuscated schemes
    pct_decoded = urllib.parse.unquote(collapsed)
    pct_collapsed, _ = _collapse_uri_whitespace_controls(pct_decoded)
    lower = collapsed.lower()
    pct_lower = pct_collapsed.lower()

    if had_ctrl and any(
        tok in pct_lower for tok in ("javascript:", "vbscript:", "data:", "file:", "http:", "https:", "ftp:")
    ):
        return "hazard", f"Whitespace/control-obfuscated URI scheme detected: '{trimmed[:64]}'."

    if lower.startswith("#"):
        if not allow_same_doc_fragment:
            return "hazard", "Fragment URI is not allowed in this context."
        return "fragment", trimmed[1:]

    if lower.startswith("//") or pct_lower.startswith("//"):
        return "hazard", f"Protocol-relative external URI rejected: '{trimmed[:80]}'."

    if lower.startswith("data:") or pct_lower.startswith("data:"):
        status, detail, _size = _inspect_data_uri(trimmed, allow_raster=allow_raster_data_uri)
        if status == "safe-raster":
            return "data-raster", detail
        return "hazard", detail

    dangerous_schemes = ("javascript:", "vbscript:", "livescript:", "file:", "http:", "https:", "ftp:", "blob:", "jar:", "mhtml:")
    for scheme in dangerous_schemes:
        if lower.startswith(scheme) or pct_lower.startswith(scheme):
            return "hazard", f"Forbidden URI scheme '{scheme}' detected: '{trimmed[:80]}'."

    # Catch any other explicit URI scheme (RFC 3986)
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", collapsed):
        return "hazard", f"Unrecognized or forbidden URI scheme in '{trimmed[:80]}'."

    # Possible relative local workspace sprite path (e.g. icons.svg#home)
    if allow_workspace_sprite and "#" in trimmed:
        path_part, frag = trimmed.split("#", 1)
        if path_part.lower().endswith(".svg") and frag:
            return "workspace-sprite", f"{path_part}#{frag}"

    return "hazard", f"External or uncontained relative URI reference: '{trimmed[:80]}'."


def _is_html5_cdata_breakout(raw_cdata: str, parent_tag: str) -> Optional[str]:
    """Detect HTML5-parser breakout tokens inside raw CDATA before comment stripping."""
    low = raw_cdata.lower()
    if re.search(r"</\s*style\b", low):
        return "Parent-closing '</style' breakout sequence inside CDATA."
    if parent_tag in ("title", "desc") and re.search(rf"</\s*{parent_tag}\b", low):
        return f"Parent-closing '</{parent_tag}' breakout sequence inside CDATA."
    if re.search(r"<\s*(?:script|iframe|foreignobject|svg|object|embed)\b", low):
        return "Embedded active markup element token inside raw CDATA."
    return None


def _resolve_prefix_ns_map(node: ASTNode, parsed: Optional[ParsedSVG]) -> Dict[str, str]:
    """Resolve active namespace prefix bindings for an element by walking ancestors."""
    bindings: Dict[str, str] = {"xml": XML_NS}
    if parsed is not None:
        chain: List[ASTNode] = []
        cur: Optional[int] = node.node_id
        seen_ids: Set[int] = set()
        while cur is not None and cur not in seen_ids and 0 <= cur < len(parsed.nodes):
            seen_ids.add(cur)
            cn = parsed.nodes[cur]
            chain.append(cn)
            cur = cn.parent
        for cn in reversed(chain):
            for pfx, uri in cn.ns_bindings:
                if pfx:
                    bindings[pfx] = uri
    else:
        for pfx, uri in node.ns_bindings:
            if pfx:
                bindings[pfx] = uri
    return bindings


def _resolve_with_base(raw_uri: str, effective_base: str) -> str:
    """Resolve a raw URI against an active inherited xml:base if present."""
    trimmed = raw_uri.strip()
    if not effective_base or not trimmed:
        return trimmed
    low = trimmed.lower()
    if low.startswith(("data:", "javascript:", "vbscript:", "livescript:", "blob:", "about:")):
        return trimmed
    return urllib.parse.urljoin(effective_base, trimmed)


def _scan_smil_hazards(
    node: ASTNode,
    parsed: Optional[ParsedSVG] = None,
    effective_base: str = "",
) -> List[Tuple[str, str]]:
    """Classify SMIL element as hostile XSS vector vs benign animation advisory."""
    issues: List[Tuple[str, str]] = []
    if node.tag == "discard":
        issues.append((
            "smil-discard",
            f"SMIL <{node.raw_tag}> element is strictly forbidden.",
        ))

    ns_map = _resolve_prefix_ns_map(node, parsed)
    raw_attr_name = node.local_attrs.get("attributename", "").strip()
    attr_name_low = raw_attr_name.lower()
    if ":" in raw_attr_name:
        an_prefix, an_local = raw_attr_name.split(":", 1)
        an_local_low = an_local.strip().lower()
        an_ns = ns_map.get(an_prefix.strip(), "")
    else:
        an_prefix, an_local_low, an_ns = "", attr_name_low, ""

    dangerous_smil_targets = frozenset({
        "href", "src", "formaction", "action", "srcdoc", "style",
        "data", "attributename", "actuate", "show", "codebase", "archive", "ping",
    })
    if (
        an_local_low.startswith("on")
        or an_local_low in dangerous_smil_targets
        or (an_ns == XLINK_NS and an_local_low in ("href", "actuate", "show"))
    ):
        issues.append((
            "smil-xss",
            f"Hostile SMIL <{node.raw_tag}> mutates dangerous attribute '{raw_attr_name}'.",
        ))

    # Check active event triggers or URI payloads inside begin/end
    for timing_attr in ("begin", "end"):
        tv = node.local_attrs.get(timing_attr, "")
        if re.search(r"\b(?:accesskey|javascript|on\w+)\s*[:(]", tv, flags=re.IGNORECASE):
            issues.append((
                "smil-xss",
                f"Hostile SMIL <{node.raw_tag}> timing attribute '{timing_attr}' uses active trigger.",
            ))

    # Gather all value-bearing and URI-bearing attributes (including XLink namespace attrs)
    raw_values: List[str] = []
    for k in ("values", "to", "from", "by", "href"):
        v = node.local_attrs.get(k)
        if v:
            raw_values.append(v)
    if node.xlink_href:
        raw_values.append(node.xlink_href)
    if node.plain_href and node.plain_href not in raw_values:
        raw_values.append(node.plain_href)
    for ak, av in node.attrs.items():
        a_ns, a_local = _split_expat_name(ak)
        if a_ns == XLINK_NS and av and av not in raw_values:
            raw_values.append(av)

    uri_target = an_local_low in ("href", "src", "action", "formaction")
    for val in raw_values:
        if "url(" in val.lower() or "\\" in val:
            for _vec, css_msg, _hl, _hc in _scan_css_hazards(
                f"value: {val}",
                f"<{node.raw_tag}>",
                node.line,
                node.column,
                allow_workspace_sprite=False,
                effective_base=effective_base,
            ):
                issues.append(("smil-xss", css_msg))
        for part in val.split(";"):
            p = part.strip()
            if not p:
                continue
            p_low = p.lower()
            looks_like_uri = (
                uri_target
                or ":" in p
                or "//" in p
                or "%3a" in p_low
                or "\\" in p
            )
            if looks_like_uri:
                resolved = _resolve_with_base(p, effective_base)
                kind, detail = classify_uri(
                    resolved,
                    allow_same_doc_fragment=True,
                    allow_raster_data_uri=False,
                    allow_workspace_sprite=False,
                )
                if kind == "hazard":
                    issues.append((
                        "smil-xss",
                        f"Hostile SMIL <{node.raw_tag}> payload rejected: {detail}",
                    ))
    return issues


def _scan_css_hazards(
    css_text: str,
    context_label: str,
    line: int,
    col: int,
    *,
    allow_workspace_sprite: bool = False,
    effective_base: str = "",
    data_uri_hits: Optional[List[Tuple[str, int, int]]] = None,
) -> List[Tuple[str, str, int, int]]:
    """Scan CSS text (from <style> or style='' attr) for active/external/evasion hazards.

    Returns list of (vector, message, line, col).
    """
    hits: List[Tuple[str, str, int, int]] = []
    # Check comments for nested escape tricks before stripping
    cleaned = strip_css_comments_iterative(css_text)
    decoded, had_escape = decode_css_escapes(cleaned)
    targets = [cleaned]
    if had_escape:
        targets.append(decoded)

    checked_messages: Set[str] = set()
    for candidate in targets:
        if re.search(r"@import\b", candidate, flags=re.IGNORECASE):
            msg = f"CSS @import directive forbidden in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-import", msg, line, col))
        if re.search(r"@namespace\b", candidate, flags=re.IGNORECASE):
            msg = f"CSS @namespace directive forbidden in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-namespace", msg, line, col))
        if re.search(r"expression\s*\(", candidate, flags=re.IGNORECASE):
            msg = f"Legacy CSS expression() execution vector in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-expression", msg, line, col))
        if re.search(r"-moz-binding\s*:", candidate, flags=re.IGNORECASE):
            msg = f"CSS -moz-binding execution vector in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-binding", msg, line, col))
        if re.search(r"\bbehavior\s*:", candidate, flags=re.IGNORECASE):
            msg = f"CSS behavior property execution vector in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-behavior", msg, line, col))
        if re.search(r"\b(?:image-set|-webkit-image-set)\s*\(", candidate, flags=re.IGNORECASE):
            msg = f"CSS image-set() external loader forbidden in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-image-set", msg, line, col))
        if re.search(r"@font-face\b", candidate, flags=re.IGNORECASE):
            msg = f"CSS @font-face rule forbidden in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-font-face", msg, line, col))

        # Check all url(...) values (including escaped ones like \75 rl(...) and unclosed url()
        urls_found, had_unclosed_url = extract_css_urls_with_status(candidate)
        if had_unclosed_url:
            msg = f"Unclosed CSS url() construct in {context_label}."
            if msg not in checked_messages:
                checked_messages.add(msg)
                hits.append(("css-url", msg, line, col))
        for raw_url in urls_found:
            resolved_url = _resolve_with_base(raw_url, effective_base)
            kind, detail = classify_uri(
                resolved_url,
                allow_same_doc_fragment=True,
                allow_raster_data_uri=True,
                allow_workspace_sprite=allow_workspace_sprite,
            )
            if kind == "hazard":
                msg = f"Forbidden CSS url() in {context_label}: {detail}"
                if msg not in checked_messages:
                    checked_messages.add(msg)
                    hits.append(("css-url", msg, line, col))
            elif kind == "data-raster":
                if data_uri_hits is not None:
                    data_uri_hits.append((resolved_url, line, col))
                # Data raster inside CSS url() is flagged if cursor spoofing attempted
                if re.search(r"\bcursor\s*:\s*url\s*\(", candidate, flags=re.IGNORECASE):
                    msg = f"CSS cursor: url(...) is forbidden in {context_label}."
                    if msg not in checked_messages:
                        checked_messages.add(msg)
                        hits.append(("css-cursor", msg, line, col))

    # Flag explicit CSS backslash escapes targeting keywords/URLs even if not resolved
    if had_escape and re.search(
        r"(?:url\s*\(|@import|expression|javascript:|data:|behavior|-moz-binding)",
        decoded,
        flags=re.IGNORECASE,
    ):
        msg = f"Obfuscated CSS backslash escape sequence in {context_label}."
        if msg not in checked_messages:
            checked_messages.add(msg)
            hits.append(("css-escape-evasion", msg, line, col))

    return hits


# ---------------------------------------------------------------------------
# Geometry, Bounds, ViewBox & Path Tokenization Helpers
# ---------------------------------------------------------------------------
def parse_css_length_px(raw: Optional[str]) -> Optional[float]:
    """Parse a CSS length into pixels; returns None if missing, %, non-finite, or invalid."""
    if raw is None:
        return None
    s = raw.strip()
    if not s or s.endswith("%"):
        return None
    m = re.match(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([A-Za-z]*)$", s)
    if not m:
        return None
    try:
        val = float(m.group(1))
    except ValueError:
        return None
    if not math.isfinite(val):
        return None
    unit = m.group(2).lower()
    if unit not in CSS_UNIT_TO_PX:
        return None
    px = val * CSS_UNIT_TO_PX[unit]
    return px if math.isfinite(px) else None


def parse_viewbox(raw: Optional[str]) -> Optional[Tuple[float, float, float, float]]:
    """Parse viewBox string into (min_x, min_y, width, height) finite floats."""
    if not raw:
        return None
    tokens = re.split(r"[\s,]+", raw.strip())
    if len(tokens) != 4:
        return None
    vals: List[float] = []
    for tok in tokens:
        try:
            v = float(tok)
        except ValueError:
            return None
        if not math.isfinite(v):
            return None
        vals.append(v)
    return (vals[0], vals[1], vals[2], vals[3])


_PATH_TOKEN_RE = re.compile(
    r"[MmZzLlHhVvCcSsQqTtAa]|[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
)


def tokenize_path_d(d: str) -> Tuple[List[Tuple[str, List[float]]], bool]:
    """Tokenize SVG path `d` attribute into (cmd, args_list) tuples; handles implicit L/l."""
    tokens = _PATH_TOKEN_RE.findall(d)
    commands: List[Tuple[str, List[float]]] = []
    i = 0
    n = len(tokens)
    curr_cmd: Optional[str] = None
    malformed = False
    while i < n:
        tok = tokens[i]
        if len(tok) == 1 and tok in PATH_CMD_ARITY:
            curr_cmd = tok
            i += 1
            if curr_cmd in ("Z", "z"):
                commands.append((curr_cmd, []))
                curr_cmd = None
                continue
        elif curr_cmd is None:
            malformed = True
            break
        arity = PATH_CMD_ARITY[curr_cmd]
        if i + arity > n:
            malformed = True
            break
        vals: List[float] = []
        for k in range(arity):
            try:
                v = float(tokens[i + k])
            except ValueError:
                malformed = True
                break
            if not math.isfinite(v):
                malformed = True
                break
            vals.append(v)
        if malformed:
            break
        commands.append((curr_cmd, vals))
        i += arity
        # Per SVG spec, implicit repeat after M is L; after m is l
        if curr_cmd == "M":
            curr_cmd = "L"
        elif curr_cmd == "m":
            curr_cmd = "l"
    return commands, malformed


def count_path_vertices(d: str) -> Tuple[int, int, int, int]:
    """Return (start_count, mid_count, end_count, total_segments) handling implicit L/l."""
    cmds, _malformed = tokenize_path_d(d)
    points = 0
    segments = 0
    for cmd, _args in cmds:
        if cmd in ("M", "m"):
            points += 1
        elif cmd in ("L", "l", "H", "h", "V", "v", "C", "c", "S", "s", "Q", "q", "T", "t", "A", "a"):
            points += 1
            segments += 1
    if points <= 0:
        return (0, 0, 0, 0)
    if points == 1:
        return (1, 0, 0, segments)
    return (1, max(0, points - 2), 1, segments)


def count_points_attr_vertices(points_str: str) -> Tuple[int, int, int, int]:
    """Count vertices for <polyline>/<polygon> points attribute."""
    nums = re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", points_str)
    count = len(nums) // 2
    if count <= 0:
        return (0, 0, 0, 0)
    if count == 1:
        return (1, 0, 0, 0)
    return (1, max(0, count - 2), 1, max(0, count - 1))


_TRANSFORM_CMD_RE = re.compile(r"([A-Za-z]+)\s*\(([^)]*)\)")


def _mat_mul(
    m1: Tuple[float, float, float, float, float, float],
    m2: Tuple[float, float, float, float, float, float],
) -> Tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _apply_mat(m: Tuple[float, float, float, float, float, float], x: float, y: float) -> Tuple[float, float]:
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def parse_transform_list(raw: Optional[str]) -> Tuple[Tuple[float, float, float, float, float, float], bool, bool]:
    """Parse SVG transform list into (matrix, has_singular, has_noop)."""
    mat: Tuple[float, float, float, float, float, float] = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not raw or not raw.strip():
        return mat, False, False
    has_singular = False
    has_noop = False
    matched_any = False
    for m in _TRANSFORM_CMD_RE.finditer(raw):
        matched_any = True
        fn = m.group(1).strip().lower()
        args = _parse_float_tokens(m.group(2))
        cur: Optional[Tuple[float, float, float, float, float, float]] = None
        if fn == "matrix" and len(args) == 6:
            cur = (args[0], args[1], args[2], args[3], args[4], args[5])
            if abs(args[0] - 1.0) < 1e-9 and abs(args[1]) < 1e-9 and abs(args[2]) < 1e-9 and abs(args[3] - 1.0) < 1e-9 and abs(args[4]) < 1e-9 and abs(args[5]) < 1e-9:
                has_noop = True
        elif fn == "translate" and len(args) in (1, 2):
            tx = args[0]
            ty = args[1] if len(args) == 2 else 0.0
            cur = (1.0, 0.0, 0.0, 1.0, tx, ty)
            if abs(tx) < 1e-9 and abs(ty) < 1e-9:
                has_noop = True
        elif fn == "scale" and len(args) in (1, 2):
            sx = args[0]
            sy = args[1] if len(args) == 2 else sx
            cur = (sx, 0.0, 0.0, sy, 0.0, 0.0)
            if abs(sx - 1.0) < 1e-9 and abs(sy - 1.0) < 1e-9:
                has_noop = True
        elif fn == "rotate" and len(args) in (1, 3):
            ang = math.radians(args[0])
            ca, sa = math.cos(ang), math.sin(ang)
            if len(args) == 3:
                cx, cy = args[1], args[2]
                cur = _mat_mul((1.0, 0.0, 0.0, 1.0, cx, cy), _mat_mul((ca, sa, -sa, ca, 0.0, 0.0), (1.0, 0.0, 0.0, 1.0, -cx, -cy)))
            else:
                cur = (ca, sa, -sa, ca, 0.0, 0.0)
            if abs(args[0] % 360.0) < 1e-9:
                has_noop = True
        elif fn == "skewx" and len(args) == 1:
            cur = (1.0, 0.0, math.tan(math.radians(args[0])), 1.0, 0.0, 0.0)
            if abs(args[0]) < 1e-9:
                has_noop = True
        elif fn == "skewy" and len(args) == 1:
            cur = (1.0, math.tan(math.radians(args[0])), 0.0, 1.0, 0.0, 0.0)
            if abs(args[0]) < 1e-9:
                has_noop = True
        if cur is not None:
            det = cur[0] * cur[3] - cur[1] * cur[2]
            if not math.isfinite(det) or abs(det) < 1e-9:
                has_singular = True
            mat = _mat_mul(mat, cur)
    if matched_any:
        det_total = mat[0] * mat[3] - mat[1] * mat[2]
        if not math.isfinite(det_total) or abs(det_total) < 1e-9:
            has_singular = True
    return mat, has_singular, has_noop


def _arc_endpoint_to_points(
    x0: float,
    y0: float,
    rx_in: float,
    ry_in: float,
    phi_deg: float,
    large_arc: float,
    sweep: float,
    x1: float,
    y1: float,
    steps: int = 16,
) -> Tuple[List[Tuple[float, float]], Tuple[float, float], Tuple[float, float]]:
    """Sample SVG elliptical arc into polygon points + (start_dir, end_dir) tangents."""
    if abs(x0 - x1) < 1e-9 and abs(y0 - y1) < 1e-9:
        return [], (0.0, 0.0), (0.0, 0.0)
    rx = abs(rx_in)
    ry = abs(ry_in)
    if rx < 1e-9 or ry < 1e-9:
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        d = (dx / ln, dy / ln)
        return [(x1, y1)], d, d

    phi = math.radians(phi_deg % 360.0)
    cp, sp = math.cos(phi), math.sin(phi)
    dx2 = (x0 - x1) / 2.0
    dy2 = (y0 - y1) / 2.0
    x1p = cp * dx2 + sp * dy2
    y1p = -sp * dx2 + cp * dy2

    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s

    fa = 1 if large_arc != 0 else 0
    fs = 1 if sweep != 0 else 0
    rx2, ry2 = rx * rx, ry * ry
    x1p2, y1p2 = x1p * x1p, y1p * y1p
    denom = rx2 * y1p2 + ry2 * x1p2
    if denom < 1e-18:
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy) or 1.0
        d = (dx / ln, dy / ln)
        return [(x1, y1)], d, d
    num = max(0.0, rx2 * ry2 - denom)
    coef = math.sqrt(num / denom) * (-1.0 if fa == fs else 1.0)
    cxp = coef * (rx * y1p) / ry
    cyp = coef * (-(ry * x1p) / rx)

    cx = cp * cxp - sp * cyp + (x0 + x1) / 2.0
    cy = sp * cxp + cp * cyp + (y0 + y1) / 2.0

    def _vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        n1 = math.hypot(ux, uy)
        n2 = math.hypot(vx, vy)
        if n1 < 1e-12 or n2 < 1e-12:
            return 0.0
        cval = max(-1.0, min(1.0, dot / (n1 * n2)))
        ang = math.acos(cval)
        if ux * vy - uy * vx < 0:
            ang = -ang
        return ang

    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta1 = _vec_angle(1.0, 0.0, ux, uy)
    dtheta = _vec_angle(ux, uy, vx, vy)
    if fs == 0 and dtheta > 0:
        dtheta -= 2.0 * math.pi
    elif fs == 1 and dtheta < 0:
        dtheta += 2.0 * math.pi

    pts: List[Tuple[float, float]] = []
    for k in range(1, steps + 1):
        t = theta1 + dtheta * (k / steps)
        ct, st = math.cos(t), math.sin(t)
        px = cx + cp * (rx * ct) - sp * (ry * st)
        py = cy + sp * (rx * ct) + cp * (ry * st)
        pts.append((px, py))

    def _tangent(t: float) -> Tuple[float, float]:
        ct, st = math.cos(t), math.sin(t)
        sign = 1.0 if dtheta >= 0 else -1.0
        tx = sign * (-cp * rx * st - sp * ry * ct)
        ty = sign * (-sp * rx * st + cp * ry * ct)
        ln = math.hypot(tx, ty) or 1.0
        return (tx / ln, ty / ln)

    return pts, _tangent(theta1), _tangent(theta1 + dtheta)


def _polygon_signed_area(pts: Sequence[Tuple[float, float]]) -> float:
    n = len(pts)
    if n < 3:
        return 0.0
    area2 = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return 0.5 * area2


def _point_in_polygon(pt: Tuple[float, float], poly: Sequence[Tuple[float, float]]) -> bool:
    px, py = pt
    n = len(poly)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-18) + xi):
            inside = not inside
        j = i
    return inside


def _analyze_path_subpaths(d: str) -> Dict[str, Any]:
    """Flatten SVG path `d` into subpaths with bbox, signed area, corners, and arc diagnostics."""
    cmds, malformed = tokenize_path_d(d)
    subpaths: List[Dict[str, Any]] = []
    coincident_arcs: List[Tuple[float, float]] = []
    cur_pts: List[Tuple[float, float]] = []
    cur_segs: List[Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float], Tuple[float, float]]] = []
    closed_flag = False
    cx, cy = 0.0, 0.0
    sx, sy = 0.0, 0.0
    last_ctrl: Optional[Tuple[float, float]] = None
    last_cmd = ""

    def _flush_subpath() -> None:
        nonlocal cur_pts, cur_segs, closed_flag
        if not cur_pts:
            return
        xs = [p[0] for p in cur_pts]
        ys = [p[1] for p in cur_pts]
        area = _polygon_signed_area(cur_pts) if closed_flag else 0.0
        subpaths.append({
            "points": cur_pts,
            "segments": cur_segs,
            "closed": closed_flag,
            "signed_area": area,
            "bbox": (min(xs), min(ys), max(xs), max(ys)),
        })
        cur_pts = []
        cur_segs = []
        closed_flag = False

    for cmd, args in cmds:
        is_rel = cmd.islower()
        ucmd = cmd.upper()
        if ucmd == "M":
            _flush_subpath()
            nx = (cx + args[0]) if is_rel else args[0]
            ny = (cy + args[1]) if is_rel else args[1]
            cx, cy = nx, ny
            sx, sy = nx, ny
            cur_pts = [(nx, ny)]
            last_ctrl = None
        elif ucmd in ("L", "H", "V"):
            if not cur_pts:
                cur_pts = [(cx, cy)]
            if ucmd == "L":
                nx = (cx + args[0]) if is_rel else args[0]
                ny = (cy + args[1]) if is_rel else args[1]
            elif ucmd == "H":
                nx = (cx + args[0]) if is_rel else args[0]
                ny = cy
            else:
                nx = cx
                ny = (cy + args[0]) if is_rel else args[0]
            dx, dy = nx - cx, ny - cy
            ln = math.hypot(dx, dy)
            if ln > 1e-9:
                ud = (dx / ln, dy / ln)
                cur_segs.append(((cx, cy), (nx, ny), ud, ud))
            cur_pts.append((nx, ny))
            cx, cy = nx, ny
            last_ctrl = None
        elif ucmd in ("C", "S"):
            if not cur_pts:
                cur_pts = [(cx, cy)]
            if ucmd == "C":
                c1x = (cx + args[0]) if is_rel else args[0]
                c1y = (cy + args[1]) if is_rel else args[1]
                c2x = (cx + args[2]) if is_rel else args[2]
                c2y = (cy + args[3]) if is_rel else args[3]
                nx = (cx + args[4]) if is_rel else args[4]
                ny = (cy + args[5]) if is_rel else args[5]
            else:
                if last_cmd in ("C", "S") and last_ctrl is not None:
                    c1x, c1y = 2.0 * cx - last_ctrl[0], 2.0 * cy - last_ctrl[1]
                else:
                    c1x, c1y = cx, cy
                c2x = (cx + args[0]) if is_rel else args[0]
                c2y = (cy + args[1]) if is_rel else args[1]
                nx = (cx + args[2]) if is_rel else args[2]
                ny = (cy + args[3]) if is_rel else args[3]
            tx0, ty0 = c1x - cx, c1y - cy
            if math.hypot(tx0, ty0) < 1e-9:
                tx0, ty0 = nx - cx, ny - cy
            tx1, ty1 = nx - c2x, ny - c2y
            if math.hypot(tx1, ty1) < 1e-9:
                tx1, ty1 = nx - cx, ny - cy
            l0 = math.hypot(tx0, ty0) or 1.0
            l1 = math.hypot(tx1, ty1) or 1.0
            for step in range(1, 13):
                t = step / 12.0
                mt = 1.0 - t
                px = (mt ** 3) * cx + 3 * (mt ** 2) * t * c1x + 3 * mt * (t ** 2) * c2x + (t ** 3) * nx
                py = (mt ** 3) * cy + 3 * (mt ** 2) * t * c1y + 3 * mt * (t ** 2) * c2y + (t ** 3) * ny
                cur_pts.append((px, py))
            cur_segs.append(((cx, cy), (nx, ny), (tx0 / l0, ty0 / l0), (tx1 / l1, ty1 / l1)))
            last_ctrl = (c2x, c2y)
            cx, cy = nx, ny
        elif ucmd in ("Q", "T"):
            if not cur_pts:
                cur_pts = [(cx, cy)]
            if ucmd == "Q":
                qx = (cx + args[0]) if is_rel else args[0]
                qy = (cy + args[1]) if is_rel else args[1]
                nx = (cx + args[2]) if is_rel else args[2]
                ny = (cy + args[3]) if is_rel else args[3]
            else:
                if last_cmd in ("Q", "T") and last_ctrl is not None:
                    qx, qy = 2.0 * cx - last_ctrl[0], 2.0 * cy - last_ctrl[1]
                else:
                    qx, qy = cx, cy
                nx = (cx + args[0]) if is_rel else args[0]
                ny = (cy + args[1]) if is_rel else args[1]
            tx0, ty0 = qx - cx, qy - cy
            if math.hypot(tx0, ty0) < 1e-9:
                tx0, ty0 = nx - cx, ny - cy
            tx1, ty1 = nx - qx, ny - qy
            if math.hypot(tx1, ty1) < 1e-9:
                tx1, ty1 = nx - cx, ny - cy
            l0 = math.hypot(tx0, ty0) or 1.0
            l1 = math.hypot(tx1, ty1) or 1.0
            for step in range(1, 11):
                t = step / 10.0
                mt = 1.0 - t
                px = (mt ** 2) * cx + 2 * mt * t * qx + (t ** 2) * nx
                py = (mt ** 2) * cy + 2 * mt * t * qy + (t ** 2) * ny
                cur_pts.append((px, py))
            cur_segs.append(((cx, cy), (nx, ny), (tx0 / l0, ty0 / l0), (tx1 / l1, ty1 / l1)))
            last_ctrl = (qx, qy)
            cx, cy = nx, ny
        elif ucmd == "A":
            if not cur_pts:
                cur_pts = [(cx, cy)]
            rx_a, ry_a, rot_a, fa_a, fs_a = args[0], args[1], args[2], args[3], args[4]
            nx = (cx + args[5]) if is_rel else args[5]
            ny = (cy + args[6]) if is_rel else args[6]
            if abs(rx_a) > 1e-6 and abs(ry_a) > 1e-6 and math.hypot(nx - cx, ny - cy) < 1e-6:
                coincident_arcs.append((nx, ny))
            apts, sd, ed = _arc_endpoint_to_points(cx, cy, rx_a, ry_a, rot_a, fa_a, fs_a, nx, ny)
            if apts:
                cur_pts.extend(apts)
                cur_segs.append(((cx, cy), (nx, ny), sd, ed))
            cx, cy = nx, ny
            last_ctrl = None
        elif ucmd == "Z":
            if cur_pts and (abs(cx - sx) > 1e-9 or abs(cy - sy) > 1e-9):
                dx, dy = sx - cx, sy - cy
                ln = math.hypot(dx, dy)
                if ln > 1e-9:
                    ud = (dx / ln, dy / ln)
                    cur_segs.append(((cx, cy), (sx, sy), ud, ud))
            closed_flag = True
            cx, cy = sx, sy
            last_ctrl = None
            _flush_subpath()
        last_cmd = ucmd
    _flush_subpath()

    all_xs = [s["bbox"][0] for s in subpaths] + [s["bbox"][2] for s in subpaths]
    all_ys = [s["bbox"][1] for s in subpaths] + [s["bbox"][3] for s in subpaths]
    bbox = (min(all_xs), min(all_ys), max(all_xs), max(all_ys)) if all_xs else None
    return {
        "subpaths": subpaths,
        "bbox": bbox,
        "coincident_arcs": coincident_arcs,
        "malformed": malformed,
    }


def _node_local_geometry(node: ASTNode) -> Optional[Dict[str, Any]]:
    """Compute pre-transform local geometric bbox, open flag, and segment/vertex corners."""
    tag = node.tag
    if tag == "rect":
        x = parse_css_length_px(node.local_attrs.get("x", "0")) or 0.0
        y = parse_css_length_px(node.local_attrs.get("y", "0")) or 0.0
        w = parse_css_length_px(node.local_attrs.get("width", "0"))
        h = parse_css_length_px(node.local_attrs.get("height", "0"))
        if w is None or h is None:
            return None
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        segs = [
            ((x, y), (x + w, y), (1.0, 0.0), (1.0, 0.0)),
            ((x + w, y), (x + w, y + h), (0.0, 1.0), (0.0, 1.0)),
            ((x + w, y + h), (x, y + h), (-1.0, 0.0), (-1.0, 0.0)),
            ((x, y + h), (x, y), (0.0, -1.0), (0.0, -1.0)),
        ]
        return {"bbox": (min(x, x + w), min(y, y + h), max(x, x + w), max(y, y + h)), "subpaths": [{"points": pts, "segments": segs, "closed": True}], "open": False}
    if tag == "circle":
        cx = parse_css_length_px(node.local_attrs.get("cx", "0")) or 0.0
        cy = parse_css_length_px(node.local_attrs.get("cy", "0")) or 0.0
        r = parse_css_length_px(node.local_attrs.get("r", "0"))
        if r is None:
            return None
        return {"bbox": (cx - abs(r), cy - abs(r), cx + abs(r), cy + abs(r)), "subpaths": [], "open": False}
    if tag == "ellipse":
        cx = parse_css_length_px(node.local_attrs.get("cx", "0")) or 0.0
        cy = parse_css_length_px(node.local_attrs.get("cy", "0")) or 0.0
        rx = parse_css_length_px(node.local_attrs.get("rx", "0"))
        ry = parse_css_length_px(node.local_attrs.get("ry", "0"))
        if rx is None or ry is None:
            return None
        return {"bbox": (cx - abs(rx), cy - abs(ry), cx + abs(rx), cy + abs(ry)), "subpaths": [], "open": False}
    if tag == "line":
        x1 = parse_css_length_px(node.local_attrs.get("x1", "0"))
        x2 = parse_css_length_px(node.local_attrs.get("x2", "0"))
        y1 = parse_css_length_px(node.local_attrs.get("y1", "0"))
        y2 = parse_css_length_px(node.local_attrs.get("y2", "0"))
        if x1 is None or x2 is None or y1 is None or y2 is None:
            return None
        return {
            "bbox": (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)),
            "subpaths": [{"points": [(x1, y1), (x2, y2)], "segments": [], "closed": False, "endpoints": [(x1, y1), (x2, y2)]}],
            "open": True,
        }
    if tag in ("polyline", "polygon"):
        nums = _parse_float_tokens(node.local_attrs.get("points", "").replace(",", " "))
        if len(nums) < 2:
            return None
        pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - (len(nums) % 2), 2)]
        if not pts:
            return None
        closed = tag == "polygon"
        segs = []
        limit = len(pts) if closed and len(pts) >= 2 else max(0, len(pts) - 1)
        for i in range(limit):
            p0 = pts[i]
            p1 = pts[(i + 1) % len(pts)]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            ln = math.hypot(dx, dy)
            if ln > 1e-9:
                ud = (dx / ln, dy / ln)
                segs.append((p0, p1, ud, ud))
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        eps = [] if closed else ([pts[0], pts[-1]] if len(pts) >= 2 else [pts[0]])
        return {"bbox": (min(xs), min(ys), max(xs), max(ys)), "subpaths": [{"points": pts, "segments": segs, "closed": closed, "endpoints": eps}], "open": not closed}
    if tag == "path" and "d" in node.local_attrs:
        ana = _analyze_path_subpaths(node.local_attrs["d"])
        if ana["bbox"] is None:
            return None
        any_open = any(not s["closed"] and len(s["points"]) >= 2 for s in ana["subpaths"])
        return {"bbox": ana["bbox"], "subpaths": ana["subpaths"], "open": any_open, "coincident_arcs": ana["coincident_arcs"]}
    return None



def _parse_float_tokens(raw: Optional[str]) -> List[float]:
    if not raw:
        return []
    out: List[float] = []
    for tok in re.split(r"[\s,]+", raw.strip()):
        if not tok:
            continue
        try:
            v = float(tok)
        except ValueError:
            continue
        out.append(v)
    return out


def _has_non_finite_numeric(raw: Optional[str], *, allow_percent: bool = False) -> bool:
    """Detect explicit NaN/Inf tokens or IEEE-754 float overflow literals like '1e309'."""
    if not raw:
        return False
    for tok in re.split(r"[\s,]+", raw.strip()):
        if not tok:
            continue
        t = tok.strip()
        if allow_percent and t.endswith("%"):
            t = t[:-1].strip()
        m_unit = re.match(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([A-Za-z]+)$", t)
        num_str = m_unit.group(1) if m_unit else t
        if num_str.lower() in ("nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"):
            return True
        try:
            v = float(num_str)
            if not math.isfinite(v):
                return True
        except ValueError:
            continue
    return False


def _parse_filter_percent_or_fraction(raw: str) -> Optional[Tuple[float, bool]]:
    """Parse SVG <filter> width/height supporting sci-notation and '%' suffix.

    Returns (fraction_or_px_value, is_percent_or_unitless).
    """
    m = re.match(r"^([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(%)?$", raw.strip())
    if not m:
        return None
    try:
        val = float(m.group(1))
    except ValueError:
        return None
    if not math.isfinite(val):
        return (val, bool(m.group(2)))
    if m.group(2):
        return (val / 100.0, True)
    return (val, False)


def _check_viewport_and_filter_bounds(
    parsed: ParsedSVG,
    file_label: str,
) -> None:
    """Enforce resource ceilings on root viewport, filter stdDeviation, primitive count, and filter region."""
    root = parsed.nodes[parsed.root_idx]
    vb_raw = root.local_attrs.get("viewbox")
    w_raw = root.local_attrs.get("width")
    h_raw = root.local_attrs.get("height")

    if _has_non_finite_numeric(vb_raw):
        raise AuditAbort(
            "RESOURCE_LIMIT_EXCEEDED",
            "Non-finite (NaN/Inf/overflow) value in root viewBox.",
            line=root.line,
            column=root.column,
            target="viewBox",
            file_label=file_label,
        )
    for axis_name, axis_raw in (("width", w_raw), ("height", h_raw)):
        if _has_non_finite_numeric(axis_raw, allow_percent=True):
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Invalid or non-finite root {axis_name} value.",
                line=root.line,
                column=root.column,
                target=axis_name,
                file_label=file_label,
            )

    vb = parse_viewbox(vb_raw)
    w_px = parse_css_length_px(w_raw)
    h_px = parse_css_length_px(h_raw)

    for axis_name, axis_val in (("width", w_px), ("height", h_px)):
        if axis_val is not None:
            if not math.isfinite(axis_val) or axis_val < 0:
                raise AuditAbort(
                    "RESOURCE_LIMIT_EXCEEDED",
                    f"Invalid or non-finite root {axis_name} value.",
                    line=root.line,
                    column=root.column,
                    target=axis_name,
                    file_label=file_label,
                )
            if axis_val > MAX_RENDER_AXIS_PX:
                raise AuditAbort(
                    "RESOURCE_LIMIT_EXCEEDED",
                    f"Root {axis_name} ({axis_val:.1f} px) exceeds ceiling of {MAX_RENDER_AXIS_PX:.0f} px.",
                    line=root.line,
                    column=root.column,
                    target=axis_name,
                    file_label=file_label,
                )

    eff_w = w_px if w_px is not None else (vb[2] if vb is not None else None)
    eff_h = h_px if h_px is not None else (vb[3] if vb is not None else None)
    if vb is not None:
        if vb[2] > MAX_RENDER_AXIS_PX or vb[3] > MAX_RENDER_AXIS_PX:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Root viewBox dimensions ({vb[2]:.1f}x{vb[3]:.1f}) exceed axis ceiling of {MAX_RENDER_AXIS_PX:.0f}.",
                line=root.line,
                column=root.column,
                target="viewBox",
                file_label=file_label,
            )
    if eff_w is not None and eff_h is not None:
        if eff_w * eff_h > MAX_RENDER_VIEWPORT_PX:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Root viewport area ({eff_w * eff_h:.0f} px^2) exceeds ceiling of {MAX_RENDER_VIEWPORT_PX:.0f} px^2.",
                line=root.line,
                column=root.column,
                target="svg",
                file_label=file_label,
            )

    # Filter primitive count, stdDeviation, and filter area multiplier ceilings
    for node in parsed.nodes:
        if node.tag == "filter":
            prim_count = 0
            stack = list(node.children)
            while stack:
                cid = stack.pop()
                cn = parsed.nodes[cid]
                if cn.tag.startswith("fe"):
                    prim_count += 1
                stack.extend(cn.children)
            if prim_count > MAX_FILTER_PRIMITIVES:
                raise AuditAbort(
                    "RESOURCE_LIMIT_EXCEEDED",
                    f"Filter '{node.xml_id or node.raw_tag}' has {prim_count} primitives (ceiling {MAX_FILTER_PRIMITIVES}).",
                    line=node.line,
                    column=node.column,
                    target=node.xml_id or node.raw_tag,
                    file_label=file_label,
                )
            # Check filter region area multiplier for objectBoundingBox or userSpaceOnUse
            f_units = node.local_attrs.get("filterunits", "objectBoundingBox").strip()
            fw_raw = node.local_attrs.get("width", "120%")
            fh_raw = node.local_attrs.get("height", "120%")
            if _has_non_finite_numeric(fw_raw, allow_percent=True) or _has_non_finite_numeric(fh_raw, allow_percent=True):
                raise AuditAbort(
                    "RESOURCE_LIMIT_EXCEEDED",
                    f"Non-finite filter region bounds on '{node.xml_id or node.raw_tag}'.",
                    line=node.line,
                    column=node.column,
                    target=node.xml_id or node.raw_tag,
                    file_label=file_label,
                )
            if f_units == "objectBoundingBox":
                fw_parsed = _parse_filter_percent_or_fraction(fw_raw)
                fh_parsed = _parse_filter_percent_or_fraction(fh_raw)
                if fw_parsed and fh_parsed:
                    fw_v, _ = fw_parsed
                    fh_v, _ = fh_parsed
                    area_mult = fw_v * fh_v
                    if not math.isfinite(area_mult) or area_mult < 0 or area_mult > MAX_FILTER_AREA_MULTIPLIER:
                        raise AuditAbort(
                            "RESOURCE_LIMIT_EXCEEDED",
                            f"Filter '{node.xml_id or node.raw_tag}' area multiplier ({area_mult:.1f}x) exceeds {MAX_FILTER_AREA_MULTIPLIER:.0f}x.",
                            line=node.line,
                            column=node.column,
                            target=node.xml_id or node.raw_tag,
                            file_label=file_label,
                        )
            elif f_units == "userSpaceOnUse":
                def _resolve_user_space_dim(raw_dim: str, fallback_span: Optional[float]) -> Optional[float]:
                    s = raw_dim.strip()
                    if s.endswith("%"):
                        if fallback_span is None:
                            return None
                        parsed_pct = _parse_filter_percent_or_fraction(s)
                        return parsed_pct[0] * fallback_span if parsed_pct else None
                    return parse_css_length_px(s)

                fw_px = _resolve_user_space_dim(fw_raw, eff_w)
                fh_px = _resolve_user_space_dim(fh_raw, eff_h)
                for dim_val in (fw_px, fh_px):
                    if dim_val is not None:
                        if not math.isfinite(dim_val) or dim_val < 0 or dim_val > MAX_RENDER_AXIS_PX:
                            raise AuditAbort(
                                "RESOURCE_LIMIT_EXCEEDED",
                                f"Filter '{node.xml_id or node.raw_tag}' userSpaceOnUse axis ({dim_val}) exceeds ceiling {MAX_RENDER_AXIS_PX:.0f}.",
                                line=node.line,
                                column=node.column,
                                target=node.xml_id or node.raw_tag,
                                file_label=file_label,
                            )
                if fw_px is not None and fh_px is not None:
                    area_px = fw_px * fh_px
                    if not math.isfinite(area_px) or area_px > MAX_RENDER_VIEWPORT_PX:
                        raise AuditAbort(
                            "RESOURCE_LIMIT_EXCEEDED",
                            f"Filter '{node.xml_id or node.raw_tag}' userSpaceOnUse region area exceeds viewport ceiling.",
                            line=node.line,
                            column=node.column,
                            target=node.xml_id or node.raw_tag,
                            file_label=file_label,
                        )
                    if eff_w is not None and eff_h is not None and eff_w > 0 and eff_h > 0:
                        mult = area_px / (eff_w * eff_h)
                        if not math.isfinite(mult) or mult > MAX_FILTER_AREA_MULTIPLIER:
                            raise AuditAbort(
                                "RESOURCE_LIMIT_EXCEEDED",
                                f"Filter '{node.xml_id or node.raw_tag}' region area ({mult:.1f}x viewport) exceeds {MAX_FILTER_AREA_MULTIPLIER:.0f}x.",
                                line=node.line,
                                column=node.column,
                                target=node.xml_id or node.raw_tag,
                                file_label=file_label,
                            )
        elif node.tag in ("fegaussianblur", "fedropshadow"):
            sd_raw = node.local_attrs.get("stddeviation")
            if sd_raw:
                if _has_non_finite_numeric(sd_raw):
                    raise AuditAbort(
                        "RESOURCE_LIMIT_EXCEEDED",
                        f"Non-finite stdDeviation '{sd_raw}' on <{node.raw_tag}>.",
                        line=node.line,
                        column=node.column,
                        target=node.xml_id or node.raw_tag,
                        file_label=file_label,
                    )
                vals = _parse_float_tokens(sd_raw)
                for v in vals:
                    if not math.isfinite(v) or abs(v) > MAX_FILTER_STD_DEV:
                        raise AuditAbort(
                            "RESOURCE_LIMIT_EXCEEDED",
                            f"Filter stdDeviation ({v}) on <{node.raw_tag}> exceeds ceiling of {MAX_FILTER_STD_DEV}.",
                            line=node.line,
                            column=node.column,
                            target=node.xml_id or node.raw_tag,
                            file_label=file_label,
                        )


# ---------------------------------------------------------------------------
# Transitive Workspace Sprite Resolution & Unified Weighted DAG DP
# ---------------------------------------------------------------------------
def _node_reference_edges(
    node: ASTNode,
    css_rules: Sequence[Tuple[str, Dict[str, str], int, int]],
    *,
    allow_workspace_sprite: bool = False,
) -> List[Tuple[str, str, int, str]]:
    """Extract reference edges (ref_type, raw_uri, weight, source_attr) from one node.

    ref_type in {'fragment', 'sprite'}.
    """
    edges: List[Tuple[str, str, int, str]] = []

    def _add_uri(raw: str, attr_name: str, weight: int = 1) -> None:
        if not raw:
            return
        trimmed = raw.strip()
        if trimmed.startswith("#"):
            frag = trimmed[1:]
            if frag:
                edges.append(("fragment", frag, weight, attr_name))
        elif allow_workspace_sprite and "#" in trimmed and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", trimmed):
            path_part, frag = trimmed.split("#", 1)
            if path_part.lower().endswith(".svg") and frag:
                edges.append(("sprite", f"{path_part}#{frag}", weight, attr_name))

    # href / xlink:href on referencing elements
    if node.tag in ("use", "feimage", "pattern", "lineargradient", "radialgradient", "textpath", "filter", "mpath"):
        if node.xlink_href:
            _add_uri(node.xlink_href, "xlink:href", 1)
        if node.plain_href:
            _add_uri(node.plain_href, "href", 1)

    # CSS / presentation attributes carrying url(#id)
    props = _effective_node_props(node, css_rules)
    for attr in ("fill", "stroke", "filter", "clip-path", "mask"):
        val = props.get(attr)
        if val:
            cleaned = strip_css_comments_iterative(val)
            decoded, _ = decode_css_escapes(cleaned)
            for u in extract_css_urls(decoded):
                _add_uri(u, attr, 1)

    # Marker vertex multiplicity weights (handles implicit-L <path>, <polyline>, <polygon>)
    start_c, mid_c, end_c = 0, 0, 0
    if node.tag == "path" and "d" in node.local_attrs:
        start_c, mid_c, end_c, _segs = count_path_vertices(node.local_attrs["d"])
    elif node.tag in ("polyline", "polygon") and "points" in node.local_attrs:
        start_c, mid_c, end_c, _segs = count_points_attr_vertices(node.local_attrs["points"])
    elif node.tag == "line":
        start_c, mid_c, end_c = 1, 0, 1

    # Shorthand marker applies to start + mid + end
    marker_shorthand = props.get("marker")
    marker_start = props.get("marker-start") or marker_shorthand
    marker_mid = props.get("marker-mid") or marker_shorthand
    marker_end = props.get("marker-end") or marker_shorthand

    if marker_start and start_c > 0:
        for u in extract_css_urls(decode_css_escapes(strip_css_comments_iterative(marker_start))[0]):
            _add_uri(u, "marker-start", start_c)
    if marker_mid and mid_c > 0:
        for u in extract_css_urls(decode_css_escapes(strip_css_comments_iterative(marker_mid))[0]):
            _add_uri(u, "marker-mid", mid_c)
    if marker_end and end_c > 0:
        for u in extract_css_urls(decode_css_escapes(strip_css_comments_iterative(marker_end))[0]):
            _add_uri(u, "marker-end", end_c)

    return edges


def _resolve_sprite_graph_and_dp(
    root_parsed: ParsedSVG,
    *,
    root_file_key: str,
    workspace_root: Optional[str],
    allow_w3c_doctype_strip: bool,
    unexpanded_ast_on_cycle: bool,
    deadline: Optional[float],
    findings: List[Dict[str, Any]],
    hazards: List[Dict[str, Any]],
    sprites_checked: List[Dict[str, Any]],
) -> Tuple[int, int, bool, List[str], Dict[str, ParsedSVG]]:
    """Load transitive workspace sprites (<=4 hops, <=16 files, <=8 MiB) and run unified DAG DP.

    Returns (expanded_elements, max_ref_depth, unexpanded_ast_only, cycle_chain, doc_map).
    """
    doc_map: Dict[str, ParsedSVG] = {root_file_key: root_parsed}
    sprite_hops: Dict[str, int] = {root_file_key: 0}
    total_sprite_bytes = 0
    sprite_files_loaded = 0
    allow_sprites = workspace_root is not None
    base_dir_map: Dict[str, str] = {}
    if workspace_root and root_parsed.file_label and os.path.isabs(root_parsed.file_label):
        base_dir_map[root_file_key] = os.path.dirname(root_parsed.file_label)
    elif workspace_root:
        base_dir_map[root_file_key] = workspace_root

    # BFS over transitive sprite references
    queue: List[str] = [root_file_key]
    sprite_edges_cache: Dict[Tuple[str, int], List[Tuple[str, int, int, str]]] = {}
    all_edges: Dict[Tuple[str, int], List[Tuple[Tuple[str, int], int, str]]] = {}
    cycle_chain: List[str] = []
    unexpanded_only = False

    def _load_sprite(rel_path: str, from_key: str, line: int, col: int) -> Optional[str]:
        nonlocal total_sprite_bytes, sprite_files_loaded
        if not workspace_root:
            return None
        from_dir = base_dir_map.get(from_key, workspace_root)
        candidate = os.path.join(from_dir, rel_path)
        try:
            resolved = resolve_contained_path(candidate, workspace_root, must_exist=True, expect_file=True)
            check_extension_allowed(resolved, allowed_exts={".svg"})
        except AuditAbort as exc:
            hazards.append(make_hazard(
                "HAZ-SPRITE", "SAFE-05", "sprite-path-violation", "Blocking",
                rel_path, from_key, line, col, exc.message, quarantine_required=True,
            ))
            return None

        if resolved in doc_map:
            return resolved
        next_hop = sprite_hops.get(from_key, 0) + 1
        if next_hop > MAX_SPRITE_HOPS:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Workspace sprite hop depth ({next_hop}) exceeds ceiling of {MAX_SPRITE_HOPS}.",
                line=line, column=col, target=rel_path, file_label=from_key,
            )
        if sprite_files_loaded >= MAX_SPRITE_FILES:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Workspace sprite file count exceeds ceiling of {MAX_SPRITE_FILES}.",
                line=line, column=col, target=rel_path, file_label=from_key,
            )
        raw = read_bounded_bytes(resolved, MAX_SPRITE_BYTES)
        if total_sprite_bytes + len(raw) > MAX_SPRITE_TOTAL_BYTES:
            raise AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Cumulative workspace sprite bytes exceed ceiling of {MAX_SPRITE_TOTAL_BYTES}.",
                line=line, column=col, target=rel_path, file_label=from_key,
            )
        total_sprite_bytes += len(raw)
        sprite_files_loaded += 1
        sp = parse_svg_bytes(
            raw,
            resolved,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip,
            max_bytes=MAX_SPRITE_BYTES,
            deadline=deadline,
        )
        _check_viewport_and_filter_bounds(sp, resolved)
        doc_map[resolved] = sp
        sprite_hops[resolved] = next_hop
        base_dir_map[resolved] = os.path.dirname(resolved)
        sprites_checked.append({
            "file": resolved,
            "sha256": sp.input_sha256,
            "bytes": len(raw),
            "hop": next_hop,
            "elements": len(sp.nodes),
            "dtd_stripped": sp.dtd_stripped,
        })
        queue.append(resolved)
        return resolved

    # Scan loaded documents to build unified (file_key, node_id) adjacency list
    processed_docs: Set[str] = set()
    while queue:
        fkey = queue.pop(0)
        if fkey in processed_docs:
            continue
        processed_docs.add(fkey)
        doc = doc_map[fkey]
        _check_deadline(deadline, fkey)

        for node in doc.nodes:
            src_key = (fkey, node.node_id)
            out_list: List[Tuple[Tuple[str, int], int, str]] = []
            # Structural child edges (weight 1) for container traversal
            for cid in node.children:
                out_list.append(((fkey, cid), 1, "child"))
            # Reference edges
            raw_edges = _node_reference_edges(node, doc.css_rules, allow_workspace_sprite=allow_sprites)
            for ref_type, target_ref, weight, attr_name in raw_edges:
                if ref_type == "fragment":
                    t_idx = doc.id_map.get(target_ref)
                    if t_idx is not None:
                        out_list.append(((fkey, t_idx), weight, attr_name))
                elif ref_type == "sprite" and allow_sprites:
                    sp_path, sp_frag = target_ref.split("#", 1)
                    sp_key = _load_sprite(sp_path, fkey, node.line, node.column)
                    if sp_key is not None:
                        t_idx = doc_map[sp_key].id_map.get(sp_frag)
                        if t_idx is not None:
                            out_list.append(((sp_key, t_idx), weight, f"sprite:{attr_name}"))
                        else:
                            findings.append(make_finding(
                                "ENG-REF", "Blocking", 1, "ENG-06", "BROKEN_SPRITE_FRAGMENT",
                                "MISSING_REFERENCE", f"{sp_path}#{sp_frag}", fkey, node.line, node.column,
                                f"Sprite target fragment '#{sp_frag}' not found in '{sp_path}'.",
                            ))
            all_edges[src_key] = out_list

    # Validate loaded sprite files for active security hazards
    for skey, sdoc in doc_map.items():
        if skey == root_file_key:
            continue
        _scan_doc_security_hazards(sdoc, skey, hazards, findings, mode="audit", allow_workspace_sprite=allow_sprites)

    # Iterative 3-color DFS from root (root_file_key, root_idx) for cycle detection & topological DP
    # Color: 0=unvisited, 1=visiting, 2=done
    color: Dict[Tuple[str, int], int] = {}
    dp_count: Dict[Tuple[str, int], int] = {}
    dp_ref_depth: Dict[Tuple[str, int], int] = {}
    root_vertex = (root_file_key, root_parsed.root_idx)
    dfs_stack: List[Tuple[Tuple[str, int], int]] = [(root_vertex, 0)]
    path_stack: List[Tuple[str, int]] = [root_vertex]
    path_index: Dict[Tuple[str, int], int] = {root_vertex: 0}
    color[root_vertex] = 1
    found_cycle = False

    def _format_vertex(v: Tuple[str, int]) -> str:
        fk, nid = v
        node = doc_map[fk].nodes[nid]
        label = node.xml_id or f"{node.raw_tag}@{node.line}"
        return f"{os.path.basename(fk)}#{label}" if fk != root_file_key else f"#{label}"

    while dfs_stack:
        u, ei = dfs_stack[-1]
        edges_u = all_edges.get(u, ())
        if ei == 0 and len(dp_count) % 512 == 0:
            _check_deadline(deadline, root_file_key)
        if ei < len(edges_u):
            dfs_stack[-1] = (u, ei + 1)
            v, _w, edge_kind = edges_u[ei]
            vc = color.get(v, 0)
            if vc == 1:
                found_cycle = True
                start_i = path_index.get(v, 0)
                cycle_chain = [_format_vertex(x) for x in path_stack[start_i:]] + [_format_vertex(v)]
                if not unexpanded_ast_on_cycle:
                    raise AuditAbort(
                        "CIRCULAR_REFERENCE",
                        f"Reference cycle detected: {' -> '.join(cycle_chain)}.",
                        target=cycle_chain[0],
                        file_label=root_file_key,
                        cycle_chain=cycle_chain,
                    )
                unexpanded_only = True
                continue
            elif vc == 0:
                color[v] = 1
                path_index[v] = len(path_stack)
                path_stack.append(v)
                dfs_stack.append((v, 0))
        else:
            # Post-order DP aggregation
            total = 1
            max_rd = 0
            for v, w, edge_kind in edges_u:
                if v in dp_count:
                    # Child structural edge contributes once; reference edge contributes w * dp_count[v]
                    contrib = dp_count[v] * max(1, w)
                    total += contrib
                    if total > MAX_EXPANDED_ELEMENTS and not unexpanded_only:
                        raise AuditAbort(
                            "RESOURCE_LIMIT_EXCEEDED",
                            f"Expanded element count exceeds ceiling of {MAX_EXPANDED_ELEMENTS} (billions-laughs vector).",
                            target=_format_vertex(u),
                            file_label=root_file_key,
                        )
                    rd_step = 0 if edge_kind == "child" else 1
                    cand_rd = dp_ref_depth[v] + rd_step
                    if cand_rd > MAX_REF_DEPTH and not unexpanded_only:
                        raise AuditAbort(
                            "RESOURCE_LIMIT_EXCEEDED",
                            f"Reference nesting depth ({cand_rd}) exceeds ceiling of {MAX_REF_DEPTH}.",
                            target=_format_vertex(u),
                            file_label=root_file_key,
                        )
                    if cand_rd > max_rd:
                        max_rd = cand_rd
            dp_count[u] = min(total, MAX_EXPANDED_ELEMENTS + 1)
            dp_ref_depth[u] = max_rd
            color[u] = 2
            dfs_stack.pop()
            popped = path_stack.pop()
            path_index.pop(popped, None)

    expanded = dp_count.get(root_vertex, len(root_parsed.nodes))
    max_depth = dp_ref_depth.get(root_vertex, 0)
    if found_cycle and unexpanded_ast_on_cycle:
        expanded = len(root_parsed.nodes)
        max_depth = 0
    return expanded, max_depth, unexpanded_only, cycle_chain, doc_map


# ---------------------------------------------------------------------------
# Color & WCAG Contrast Helpers
# ---------------------------------------------------------------------------
def _parse_concrete_rgb(raw: Optional[str]) -> Optional[Tuple[int, int, int]]:
    if not raw:
        return None
    s = raw.strip().lower()
    if s in ("none", "transparent", "currentcolor", "inherit") or s.startswith("url(") or s.startswith("var("):
        return None
    if s in NAMED_COLORS:
        return NAMED_COLORS[s]
    m3 = re.match(r"^#([0-9a-f]{3})$", s)
    if m3:
        h = m3.group(1)
        return (int(h[0] * 2, 16), int(h[1] * 2, 16), int(h[2] * 2, 16))
    m6 = re.match(r"^#([0-9a-f]{6})$", s)
    if m6:
        h = m6.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    mr = re.match(r"^rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)$", s)
    if mr:
        vals = tuple(int(mr.group(i)) for i in (1, 2, 3))
        if all(0 <= v <= 255 for v in vals):
            return vals  # type: ignore[return-value]
    return None


def _relative_luminance(rgb: Tuple[int, int, int]) -> float:
    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * _chan(rgb[0]) + 0.7152 * _chan(rgb[1]) + 0.0722 * _chan(rgb[2])


def _contrast_ratio(fg: Tuple[int, int, int], bg: Tuple[int, int, int]) -> float:
    l1 = _relative_luminance(fg)
    l2 = _relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------------------
# Security Hazard Scanner & LEGACY_BENIGN_CDATA Classification
# ---------------------------------------------------------------------------
def _compute_transform_max_depth(parsed: ParsedSVG) -> int:
    """Compute maximum nested element count carrying explicit or CSS transform properties."""
    max_d = 0
    node_depth: Dict[int, int] = {}
    for n in parsed.nodes:
        parent_d = node_depth.get(n.parent, 0) if n.parent is not None else 0
        props = _effective_node_props(n, parsed.css_rules)
        has_tf = bool((n.local_attrs.get("transform") or props.get("transform") or "").strip())
        d = parent_d + (1 if has_tf else 0)
        node_depth[n.node_id] = d
        if d > max_d:
            max_d = d
    return max_d


def _scan_doc_security_hazards(
    parsed: ParsedSVG,
    file_label: str,
    hazards: List[Dict[str, Any]],
    findings: List[Dict[str, Any]],
    *,
    mode: str,
    allow_workspace_sprite: bool = False,
) -> Dict[str, Any]:
    """Scan a parsed SVG AST for active/external/evasion security hazards."""
    stats = {
        "has_benign_smil": False,
        "has_hostile_smil": False,
        "has_benign_cdata": False,
        "has_unsafe_cdata": False,
        "has_foreign_object": False,
        "has_scripts": False,
        "has_event_handlers": False,
        "raster_data_count": 0,
        "raster_data_bytes": 0,
    }
    hz_seq = len(hazards)

    def _add_hz(rule_id: str, vector: str, target: str, line: int, col: int, msg: str) -> None:
        nonlocal hz_seq
        hz_seq += 1
        hazards.append(make_hazard(
            f"HAZ-{hz_seq:03d}", rule_id, vector, "Blocking",
            target, file_label, line, col, msg, quarantine_required=True,
        ))

    def _block_new_data_uri(target_label: str, line: int, col: int, detail: str) -> None:
        findings.append(make_finding(
            f"DATA-{len(findings) + 1:03d}", "Blocking", 1, "SAFE-04",
            "FORBIDDEN_DATA_URI_IN_NEW_OUTPUT", None, target_label, file_label, line, col,
            f"Embedded data: URI is forbidden in newly authored output mode '{mode}': {detail}",
        ))

    # Processing instructions (excluding leading XML declaration handled by Expat)
    for pi_target, pi_data, line, col in parsed.processing_instructions:
        t_low = pi_target.lower()
        if t_low in ("xml-stylesheet", "php", "asp") or "href=" in pi_data.lower() or "url(" in pi_data.lower():
            _add_hz("SAFE-05", "processing-instruction", f"<?{pi_target}?>", line, col,
                    f"Dangerous processing instruction <?{pi_target}?> detected.")
        elif mode in NEW_OUTPUT_MODES:
            findings.append(make_finding(
                f"SEC-PI-{len(findings) + 1:03d}", "Blocking", 1, "SAFE-04", "DISALLOWED_PI",
                None, f"<?{pi_target}?>", file_label, line, col,
                f"Processing instruction <?{pi_target}?> is forbidden in new-output mode '{mode}'.",
            ))

    node_effective_base: Dict[int, str] = {}

    for node in parsed.nodes:
        target = node.xml_id or node.raw_tag
        tag = node.tag
        parent_base = node_effective_base.get(node.parent, "") if node.parent is not None else ""
        if node.xml_base is not None:
            xb = node.xml_base.strip()
            eff_base = urllib.parse.urljoin(parent_base, xb) if parent_base else xb
            if mode in NEW_OUTPUT_MODES:
                findings.append(make_finding(
                    f"BASE-{len(findings) + 1:03d}", "Blocking", 1, "SAFE-04", "FORBIDDEN_XML_BASE",
                    None, f"{target}[@xml:base]", file_label, node.line, node.column,
                    f"xml:base attribute is forbidden in newly authored output mode '{mode}'.",
                ))
            if xb and not xb.startswith("#"):
                b_kind, b_detail = classify_uri(
                    eff_base,
                    allow_same_doc_fragment=True,
                    allow_raster_data_uri=False,
                    allow_workspace_sprite=False,
                )
                if b_kind == "hazard" or b_kind == "empty":
                    _add_hz("SAFE-05", "xml-base", f"{target}[@xml:base]", node.line, node.column,
                            f"External or unsafe xml:base '{xb}' rejected: {b_detail}")
                else:
                    _add_hz("SAFE-05", "xml-base", f"{target}[@xml:base]", node.line, node.column,
                            f"Non-local xml:base '{xb}' rejected.")
        else:
            eff_base = parent_base
        node_effective_base[node.node_id] = eff_base

        # 0. Policy-based forbidden <image> in new-output modes (HIGH-02)
        if tag == "image" and mode in NEW_OUTPUT_MODES:
            findings.append(make_finding(
                f"IMG-{len(findings) + 1:03d}", "Blocking", 1, "SAFE-06", "FORBIDDEN_IMAGE_IN_NEW_OUTPUT",
                None, target, file_label, node.line, node.column,
                f"<image> element is forbidden in newly authored output mode '{mode}'.",
            ))

        # 1. Dangerous active elements
        if tag in DANGEROUS_ELEMENTS:
            if tag == "script":
                stats["has_scripts"] = True
            elif tag == "foreignobject":
                stats["has_foreign_object"] = True
            _add_hz("SAFE-05", f"element-{tag}", target, node.line, node.column,
                    f"Forbidden active/embedded element <{node.raw_tag}> detected.")

        # 2. Inline event handlers & dangerous JS/form attributes
        for attr_key, attr_val in node.attrs.items():
            _a_ns, a_local = _split_expat_name(attr_key)
            al = a_local.lower()
            if al.startswith("on") and len(al) > 2:
                stats["has_event_handlers"] = True
                _add_hz("SAFE-05", "event-handler", f"{target}[@{a_local}]", node.line, node.column,
                        f"Inline event handler attribute '{a_local}' detected on <{node.raw_tag}>.")
            elif al in ("formaction", "srcdoc", "data", "codebase", "archive", "ping", "action"):
                if al in ("srcdoc", "formaction", "ping"):
                    _add_hz("SAFE-05", f"attr-{al}", f"{target}[@{a_local}]", node.line, node.column,
                            f"Forbidden active attribute '{a_local}' detected on <{node.raw_tag}>.")
                elif al == "action" and attr_val.strip():
                    _add_hz("SAFE-05", "attr-action", f"{target}[@{a_local}]", node.line, node.column,
                            f"Forbidden form action attribute detected on <{node.raw_tag}>.")

        # 3. SMIL elements: distinguish hostile XSS vs benign animation
        if tag in SMIL_ELEMENTS:
            smil_issues = _scan_smil_hazards(node, parsed=parsed, effective_base=eff_base)
            if smil_issues:
                stats["has_hostile_smil"] = True
                for vec, msg in smil_issues:
                    _add_hz("SAFE-05", vec, target, node.line, node.column, msg)
            else:
                stats["has_benign_smil"] = True
                if mode in NEW_OUTPUT_MODES:
                    findings.append(make_finding(
                        f"SMIL-{len(findings) + 1:03d}", "Blocking", 1, "SAFE-04", "SMIL_DISALLOWED",
                        None, target, file_label, node.line, node.column,
                        f"SMIL element <{node.raw_tag}> is not allowed in new-output mode '{mode}'.",
                        rendering_risk_flag=True,
                    ))
                else:
                    findings.append(make_finding(
                        f"SMIL-{len(findings) + 1:03d}", "Advisory", 1, "PRES-01", "SMIL_ADVISORY",
                        None, target, file_label, node.line, node.column,
                        f"Benign SMIL element <{node.raw_tag}> present; excluded from static audit guarantees.",
                        rendering_risk_flag=True,
                    ))

        # 4. CDATA sections inside <style>, <title>, <desc>, or elsewhere
        css_data_hits: List[Tuple[str, int, int]] = []
        for raw_cdata, c_line, c_col in node.cdata_parts:
            if tag == "style":
                breakout = _is_html5_cdata_breakout(raw_cdata, tag)
                if breakout:
                    stats["has_unsafe_cdata"] = True
                    _add_hz("SAFE-05", "cdata-breakout", target, c_line, c_col, breakout)
                    continue
                stripped_cdata = strip_css_comments_iterative(raw_cdata)
                css_hits = _scan_css_hazards(
                    raw_cdata, "<style><![CDATA[...]]>", c_line, c_col,
                    allow_workspace_sprite=allow_workspace_sprite,
                    effective_base=eff_base,
                    data_uri_hits=css_data_hits,
                )
                if css_hits:
                    stats["has_unsafe_cdata"] = True
                    for vec, msg, hl, hc in css_hits:
                        _add_hz("SAFE-05", vec, target, hl, hc, msg)
                elif "<" in stripped_cdata or re.search(r"\bon[a-z]+\s*=", stripped_cdata, flags=re.IGNORECASE):
                    stats["has_unsafe_cdata"] = True
                    _add_hz("SAFE-05", "cdata-unsafe-markup", target, c_line, c_col,
                            "Unsafe markup or handler token remains inside <style> CDATA after stripping CSS comments.")
                else:
                    stats["has_benign_cdata"] = True
                    if mode in NEW_OUTPUT_MODES:
                        findings.append(make_finding(
                            f"CDATA-{len(findings) + 1:03d}", "Blocking", 1, "SAFE-04", "LEGACY_BENIGN_CDATA",
                            None, target, file_label, c_line, c_col,
                            "Legacy CDATA wrapper in <style> is forbidden in newly authored output.",
                        ))
                    else:
                        findings.append(make_finding(
                            f"CDATA-{len(findings) + 1:03d}", "Advisory", 1, "PRES-01", "LEGACY_BENIGN_CDATA",
                            None, target, file_label, c_line, c_col,
                            "Benign legacy CDATA wrapper in <style> preserved without active hazards.",
                        ))
            elif tag == "script":
                stats["has_unsafe_cdata"] = True
            else:
                breakout = _is_html5_cdata_breakout(raw_cdata, tag)
                if breakout or "<" in raw_cdata:
                    stats["has_unsafe_cdata"] = True
                    _add_hz("SAFE-05", "cdata-unsafe-markup", target, c_line, c_col,
                            breakout or f"Markup-bearing CDATA detected inside <{node.raw_tag}>.")
                else:
                    stats["has_benign_cdata"] = True
                    if mode in NEW_OUTPUT_MODES:
                        findings.append(make_finding(
                            f"CDATA-{len(findings) + 1:03d}", "Blocking", 1, "SAFE-04", "LEGACY_BENIGN_CDATA",
                            None, target, file_label, c_line, c_col,
                            f"Legacy CDATA section inside <{node.raw_tag}> is forbidden in newly authored output.",
                        ))
                    else:
                        findings.append(make_finding(
                            f"CDATA-{len(findings) + 1:03d}", "Advisory", 1, "PRES-01", "LEGACY_BENIGN_CDATA",
                            None, target, file_label, c_line, c_col,
                            f"Benign legacy CDATA section inside <{node.raw_tag}> preserved.",
                        ))

        # 5. External/dangerous URIs on href, xlink:href, src, poster, etc.
        href_candidates: List[Tuple[str, str]] = []
        if node.xlink_href is not None:
            href_candidates.append(("xlink:href", node.xlink_href))
        if node.plain_href is not None:
            href_candidates.append(("href", node.plain_href))
        for other_attr in ("src", "poster", "longdesc", "background"):
            if other_attr in node.local_attrs:
                href_candidates.append((other_attr, node.local_attrs[other_attr]))
        for attr_name, raw_uri in href_candidates:
            resolved_uri = _resolve_with_base(raw_uri, eff_base)
            allow_raster = tag in ("image", "feimage")
            allow_sprite = allow_workspace_sprite and tag in ("use", "feimage", "pattern", "lineargradient", "radialgradient", "filter")
            kind, detail = classify_uri(
                resolved_uri,
                allow_same_doc_fragment=True,
                allow_raster_data_uri=allow_raster,
                allow_workspace_sprite=allow_sprite,
            )
            if kind == "hazard":
                _add_hz("SAFE-05", f"uri-{attr_name}", f"{target}[@{attr_name}]", node.line, node.column, detail)
            elif kind == "data-raster":
                stats["raster_data_count"] += 1
                _cls, _msg, dec_len = _inspect_data_uri(resolved_uri, allow_raster=True)
                stats["raster_data_bytes"] += dec_len
                if mode in NEW_OUTPUT_MODES:
                    _block_new_data_uri(f"{target}[@{attr_name}]", node.line, node.column, detail)
            elif kind == "workspace-sprite" and mode in NEW_OUTPUT_MODES:
                findings.append(make_finding(
                    f"SPR-{len(findings) + 1:03d}", "Blocking", 1, "ENG-06", "EXTERNAL_SPRITE_NEW_OUTPUT",
                    None, f"{target}[@{attr_name}]", file_label, node.line, node.column,
                    "External sprite reference is not allowed in standalone newly authored output.",
                ))

        # 6. CSS hazards in <style> element text (non-CDATA, split CDATA & mixed CDATA boundaries), inline style="", and presentation attributes
        if tag == "style":
            seen_style_msgs: Set[str] = set()
            non_cdata_css = "".join(node.non_cdata_text_parts)
            if non_cdata_css.strip():
                for vec, msg, hl, hc in _scan_css_hazards(
                    non_cdata_css, "<style>", node.line, node.column,
                    allow_workspace_sprite=allow_workspace_sprite,
                    effective_base=eff_base,
                    data_uri_hits=css_data_hits,
                ):
                    if msg not in seen_style_msgs:
                        seen_style_msgs.add(msg)
                        _add_hz("SAFE-05", vec, target, hl, hc, msg)
            if (node.cdata_parts and non_cdata_css.strip()) or len(node.cdata_parts) >= 2:
                combined_css = "".join(node.text_parts)
                for vec, msg, hl, hc in _scan_css_hazards(
                    combined_css, "<style>", node.line, node.column,
                    allow_workspace_sprite=allow_workspace_sprite,
                    effective_base=eff_base,
                    data_uri_hits=css_data_hits,
                ):
                    stats["has_unsafe_cdata"] = True
                    if msg not in seen_style_msgs:
                        seen_style_msgs.add(msg)
                        _add_hz("SAFE-05", vec, target, hl, hc, msg)

        if "style" in node.local_attrs:
            for vec, msg, hl, hc in _scan_css_hazards(
                node.local_attrs["style"], "style attribute", node.line, node.column,
                allow_workspace_sprite=allow_workspace_sprite,
                effective_base=eff_base,
                data_uri_hits=css_data_hits,
            ):
                _add_hz("SAFE-05", vec, f"{target}[@style]", hl, hc, msg)

        for pres_attr in CSS_URL_PRESENTATION_ATTRS:
            if pres_attr in node.local_attrs:
                pval = node.local_attrs[pres_attr]
                if "url(" in pval.lower() or "\\" in pval or "expression(" in pval.lower():
                    for vec, msg, hl, hc in _scan_css_hazards(
                        f"{pres_attr}: {pval}", f"@{pres_attr}", node.line, node.column,
                        allow_workspace_sprite=allow_workspace_sprite,
                        effective_base=eff_base,
                        data_uri_hits=css_data_hits,
                    ):
                        _add_hz("SAFE-05", vec, f"{target}[@{pres_attr}]", hl, hc, msg)
                if pres_attr == "cursor" and "url(" in pval.lower():
                    _add_hz("SAFE-05", "css-cursor", f"{target}[@cursor]", node.line, node.column,
                            f"Forbidden cursor:url() on <{node.raw_tag}>.")

        if mode in NEW_OUTPUT_MODES and css_data_hits:
            for _duri, dl, dc in css_data_hits:
                _block_new_data_uri(f"{target}[css-url]", dl, dc, "CSS data: URI")

        # 7. Active HTML/XHTML namespace check
        if node.ns and node.ns not in (SVG_NS, XLINK_NS, XML_NS, XMLNS_NS):
            if "xhtml" in node.ns.lower() or "html" in node.ns.lower():
                _add_hz("SAFE-05", "foreign-html-ns", target, node.line, node.column,
                        f"Embedded HTML/XHTML namespace '{node.ns}' detected on <{node.raw_tag}>.")

    return stats


# ---------------------------------------------------------------------------
# Deterministic Engineering, Accessibility & Preservation Checks
# ---------------------------------------------------------------------------
def _run_engineering_checks(
    parsed: ParsedSVG,
    file_label: str,
    *,
    profile: str,
    baseline: str,
    mode: str,
    min_size: Optional[float],
    embed_context: str,
    doc_stats: Dict[str, Any],
    transform_max_depth: int,
    findings: List[Dict[str, Any]],
    checks_executed: List[str],
    checks_skipped: List[str],
) -> None:
    root = parsed.nodes[parsed.root_idx]
    is_new = mode in NEW_OUTPUT_MODES
    seq = len(findings)

    def _add(
        severity: str,
        layer: int,
        rule_id: str,
        code: str,
        target: str,
        line: int,
        col: int,
        msg: str,
        risk: bool = False,
    ) -> None:
        nonlocal seq
        seq += 1
        findings.append(make_finding(
            f"FND-{seq:03d}", severity, layer, rule_id, code, None,
            target, file_label, line, col, msg, rendering_risk_flag=risk,
        ))

    # ENG-01: Root xmlns declaration
    checks_executed.append("ENG-01")
    if root.ns != SVG_NS:
        _add("Blocking", 1, "ENG-01", "MISSING_SVG_XMLNS", "<svg>",
             root.line, root.column,
             f"Root <svg> missing canonical xmlns='{SVG_NS}' (found '{root.ns or 'none'}').")

    # ENG-02: viewBox presence, positive finite dimensions, root width/height % check
    # Pure <symbol> sprite-sheet bundles may omit outer <svg> viewBox/sizing provided every
    # <symbol> declares an explicit positive viewBox and valid ASCII NCName id, with no
    # rendered root-level non-<symbol> elements.
    checks_executed.append("ENG-02")
    vb_raw = root.local_attrs.get("viewbox")
    vb = parse_viewbox(vb_raw)
    if vb_raw is None:
        sprite_sheet_ok = False
        sprite_reason = "Root <svg> is missing a viewBox attribute."
        if root.ns == SVG_NS:
            allowed_sheet_root_children = frozenset({"symbol", "defs", "title", "desc", "metadata"})
            root_children = [parsed.nodes[cid] for cid in root.children]
            disallowed_children = [cn for cn in root_children if cn.tag not in allowed_sheet_root_children]
            sheet_symbols = [
                n for n in parsed.nodes
                if n.tag == "symbol" and n.ns == SVG_NS
            ]
            if disallowed_children:
                sprite_reason = (
                    f"Root <svg> is missing a viewBox attribute (found non-symbol child "
                    f"<{disallowed_children[0].raw_tag}>)."
                )
            elif not sheet_symbols:
                sprite_reason = "Root <svg> is missing a viewBox attribute."
            else:
                bad_symbol_msg: Optional[str] = None
                for sym in sheet_symbols:
                    if not sym.xml_id or not SVG_NCNAME_RE.match(sym.xml_id):
                        bad_symbol_msg = (
                            f"Root <svg> omits viewBox and <symbol> lacks valid ASCII NCName id "
                            f"('{sym.xml_id or 'none'}')."
                        )
                        break
                    sym_vb_raw = sym.local_attrs.get("viewbox")
                    sym_vb = parse_viewbox(sym_vb_raw)
                    if sym_vb_raw is None or sym_vb is None or sym_vb[2] <= 0 or sym_vb[3] <= 0:
                        bad_symbol_msg = (
                            f"Root <svg> omits viewBox and <symbol id='{sym.xml_id}'> lacks a valid "
                            f"positive viewBox."
                        )
                        break
                if bad_symbol_msg is None:
                    sprite_sheet_ok = True
                else:
                    sprite_reason = bad_symbol_msg
        if not sprite_sheet_ok:
            _add("Blocking", 2, "ENG-02", "MISSING_VIEWBOX", "<svg>",
                 root.line, root.column, sprite_reason)
    elif vb is None or vb[2] <= 0 or vb[3] <= 0:
        _add("Blocking", 2, "ENG-02", "INVALID_VIEWBOX", "<svg>",
             root.line, root.column, f"Invalid or non-positive viewBox '{vb_raw}'.")
    else:
        w_raw = root.local_attrs.get("width", "").strip()
        h_raw = root.local_attrs.get("height", "").strip()
        if w_raw.endswith("%") or h_raw.endswith("%"):
            _add("Advisory", 2, "ENG-02", "PERCENT_ROOT_DIMENSIONS", "<svg>",
                 root.line, root.column, "Root width/height uses percentage; verify host container sizing.")
        if w_raw and h_raw and not w_raw.endswith("%") and not h_raw.endswith("%"):
            wp = parse_css_length_px(w_raw)
            hp = parse_css_length_px(h_raw)
            if wp is not None and hp is not None and wp > 0 and hp > 0:
                ar_vb = vb[2] / vb[3]
                ar_dim = wp / hp
                if abs(ar_vb - ar_dim) / max(ar_vb, ar_dim) > 0.05:
                    _add("Advisory", 2, "ENG-02", "ASPECT_RATIO_MISMATCH", "<svg>",
                         root.line, root.column,
                         f"Root width/height ratio ({ar_dim:.2f}) diverges from viewBox ratio ({ar_vb:.2f}).")

    # ENG-03: Duplicate IDs
    checks_executed.append("ENG-03")
    for dup_id, dline, dcol in parsed.duplicate_ids:
        _add("Blocking", 1, "ENG-03", "DUPLICATE_ID", f"#{dup_id}", dline, dcol,
             f"Duplicate id '{dup_id}' found in document.")

    # ENG-04: Namespace / xlink:href / primitives & path syntax hygiene
    checks_executed.append("ENG-04")
    has_xlink_attr = any(n.has_xlink_attr for n in parsed.nodes)
    has_xlink_ns_decl = any(
        prefix == "xlink" and uri == XLINK_NS
        for n in parsed.nodes for prefix, uri in n.ns_bindings
    )
    if has_xlink_attr and not has_xlink_ns_decl:
        _add("Blocking", 1, "ENG-04", "MISSING_XLINK_XMLNS", "<svg>",
             root.line, root.column, f"Document uses xlink:* attributes without declaring xmlns:xlink='{XLINK_NS}'.")
    if baseline == "strict11":
        for n in parsed.nodes:
            if n.plain_href is not None and n.xlink_href is None and n.tag in REF_ELEMENTS | frozenset({"a", "image"}):
                _add("Blocking", 1, "ENG-04", "BARE_HREF_IN_STRICT11", n.xml_id or n.raw_tag,
                     n.line, n.column, f"Bare href on <{n.raw_tag}> violates strict11 baseline; use xlink:href.")

    # Primitive geometry & path syntax validation (ENG-04)
    path_analyses: Dict[int, Dict[str, Any]] = {}
    node_geometries: Dict[int, Optional[Dict[str, Any]]] = {}
    for n in parsed.nodes:
        tlabel = n.xml_id or n.raw_tag
        if n.tag == "rect":
            rw = parse_css_length_px(n.local_attrs.get("width", "0"))
            rh = parse_css_length_px(n.local_attrs.get("height", "0"))
            if is_new and (rw is None or rw <= 0 or rh is None or rh <= 0):
                _add("Blocking", 2, "ENG-04", "INVALID_PRIMITIVE_BOUNDS", tlabel,
                     n.line, n.column, f"<rect> requires strictly positive width/height (got w={n.local_attrs.get('width')}, h={n.local_attrs.get('height')}).")
            elif rw is not None and rh is not None and (rw < 0 or rh < 0):
                _add("Blocking", 2, "ENG-04", "INVALID_PRIMITIVE_BOUNDS", tlabel,
                     n.line, n.column, "<rect> has negative width or height.")
            rx_r = parse_css_length_px(n.local_attrs.get("rx"))
            ry_r = parse_css_length_px(n.local_attrs.get("ry"))
            if is_new and rw and rh:
                if (rx_r is not None and (rx_r < 0 or rx_r > rw / 2.0 + 1e-6)) or (ry_r is not None and (ry_r < 0 or ry_r > rh / 2.0 + 1e-6)):
                    _add("Major", 2, "ENG-04", "RECT_RADIUS_EXCEEDS_HALF", tlabel,
                         n.line, n.column, "<rect> rx/ry exceeds half of width/height.")
        elif n.tag == "circle":
            cr = parse_css_length_px(n.local_attrs.get("r", "0"))
            if cr is not None and cr < 0:
                _add("Blocking", 2, "ENG-04", "INVALID_PRIMITIVE_BOUNDS", tlabel, n.line, n.column, "<circle> has negative radius r.")
            elif is_new and (cr is None or cr <= 0):
                _add("Blocking", 2, "ENG-04", "INVALID_PRIMITIVE_BOUNDS", tlabel, n.line, n.column, "<circle> requires positive r > 0.")
        elif n.tag == "ellipse":
            erx = parse_css_length_px(n.local_attrs.get("rx", "0"))
            ery = parse_css_length_px(n.local_attrs.get("ry", "0"))
            if (erx is not None and erx < 0) or (ery is not None and ery < 0):
                _add("Blocking", 2, "ENG-04", "INVALID_PRIMITIVE_BOUNDS", tlabel, n.line, n.column, "<ellipse> has negative rx or ry.")
            elif is_new and (erx is None or erx <= 0 or ery is None or ery <= 0):
                _add("Blocking", 2, "ENG-04", "INVALID_PRIMITIVE_BOUNDS", tlabel, n.line, n.column, "<ellipse> requires positive rx, ry > 0.")
        elif n.tag in ("polyline", "polygon"):
            pts_raw = n.local_attrs.get("points", "")
            num_toks = re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", pts_raw)
            min_pairs = 3 if n.tag == "polygon" else 2
            if len(num_toks) % 2 != 0:
                _add("Blocking", 2, "ENG-04", "ODD_POINTS_COORDINATE_LIST", tlabel,
                     n.line, n.column, f"<{n.raw_tag}> points list has odd number of coordinates ({len(num_toks)}).")
            elif is_new and len(num_toks) // 2 < min_pairs:
                _add("Blocking", 2, "ENG-04", "INSUFFICIENT_POINTS_VERTICES", tlabel,
                     n.line, n.column, f"<{n.raw_tag}> requires at least {min_pairs} coordinate pairs.")
        elif n.tag == "line" and is_new:
            x1 = parse_css_length_px(n.local_attrs.get("x1", "0"))
            x2 = parse_css_length_px(n.local_attrs.get("x2", "0"))
            y1 = parse_css_length_px(n.local_attrs.get("y1", "0"))
            y2 = parse_css_length_px(n.local_attrs.get("y2", "0"))
            if x1 is not None and x2 is not None and y1 is not None and y2 is not None and abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:
                _add("Major", 2, "ENG-04", "ZERO_LENGTH_LINE", tlabel,
                     n.line, n.column, "Zero-length <line> should be represented as <circle> per ENG-04.")
        elif n.tag == "path" and "d" in n.local_attrs:
            d_raw = n.local_attrs["d"].strip()
            if not d_raw:
                _add("Advisory", 2, "ENG-09", "EMPTY_PATH_DATA", tlabel,
                     n.line, n.column, "Path element has empty 'd' attribute.")
            else:
                ana = _analyze_path_subpaths(d_raw)
                path_analyses[n.node_id] = ana
                if ana["malformed"]:
                    _add("Blocking", 2, "ENG-09", "MALFORMED_PATH_DATA", tlabel,
                         n.line, n.column, "Path 'd' attribute contains malformed syntax or non-finite coordinates.")
                elif not d_raw[0].upper() == "M":
                    _add("Blocking", 2, "ENG-04", "PATH_MISSING_INITIAL_MOVETO", tlabel,
                         n.line, n.column, "Path 'd' attribute must start with an explicit M/m command.")
                if ana["coincident_arcs"]:
                    _add("Blocking", 2, "ENG-04", "COINCIDENT_SINGLE_ARC", tlabel,
                         n.line, n.column, "Single-arc A command with coincident start and end renders empty; split into two 180-deg arcs.")
        if n.tag in SHAPE_ELEMENTS:
            node_geometries[n.node_id] = _node_local_geometry(n)

    # ENG-05: Dual-href parity & compound subpath winding correctness
    checks_executed.append("ENG-05")
    for n in parsed.nodes:
        if n.xlink_href is not None and n.plain_href is not None and n.xlink_href != n.plain_href:
            _add("Blocking", 1, "ENG-05", "DUAL_HREF_MISMATCH", n.xml_id or n.raw_tag,
                 n.line, n.column,
                 f"Conflicting xlink:href='{n.xlink_href}' and href='{n.plain_href}' on <{n.raw_tag}>.")
        if n.tag == "path" and n.node_id in path_analyses:
            props = _inherited_node_props(n, parsed)
            fill_val = props.get("fill", "#000000").strip().lower()
            fill_rule = props.get("fill-rule", "nonzero").strip().lower()
            if fill_val != "none" and fill_rule == "nonzero":
                subpaths = [s for s in path_analyses[n.node_id]["subpaths"] if s["closed"] and abs(s["signed_area"]) > 1e-6]
                if len(subpaths) >= 2:
                    # Sort subpaths largest |area| -> smallest |area|
                    ordered = sorted(subpaths, key=lambda s: abs(s["signed_area"]), reverse=True)
                    for idx_b in range(1, len(ordered)):
                        sub_b = ordered[idx_b]
                        bx0, by0, bx1, by1 = sub_b["bbox"]
                        probe_pt = sub_b["points"][0]
                        # Find smallest enclosing container sub_a
                        parent_sub = None
                        for idx_a in range(idx_b - 1, -1, -1):
                            sub_a = ordered[idx_a]
                            ax0, ay0, ax1, ay1 = sub_a["bbox"]
                            if bx0 >= ax0 - 1e-6 and by0 >= ay0 - 1e-6 and bx1 <= ax1 + 1e-6 and by1 <= ay1 + 1e-6:
                                if _point_in_polygon(probe_pt, sub_a["points"]):
                                    parent_sub = sub_a
                                    break
                        if parent_sub is not None and (parent_sub["signed_area"] * sub_b["signed_area"] > 0):
                            _add("Blocking", 2, "ENG-05", "COMPOUND_WINDING_HOLE_FAIL", n.xml_id or n.raw_tag,
                                 n.line, n.column,
                                 "Nested closed subpath under fill-rule='nonzero' shares winding direction with outer shape; interior cutout will fill solid instead of void.")
                            break

    # ENG-06: Dangling internal #id references & transform invertibility / no-op hygiene
    checks_executed.append("ENG-06")
    checks_executed.append("ENG-07")
    node_abs_transforms: Dict[int, Tuple[float, float, float, float, float, float]] = {}
    node_in_nonrendered_def: Dict[int, bool] = {}
    node_has_clip_or_mask: Dict[int, bool] = {}
    node_symbol_vb: Dict[int, Optional[Tuple[float, float, float, float]]] = {}
    for n in parsed.nodes:
        tlabel = n.xml_id or n.raw_tag
        for ref_type, ref_val, _w, attr_name in _node_reference_edges(n, parsed.css_rules, allow_workspace_sprite=False):
            if ref_type == "fragment":
                if ref_val not in parsed.id_map:
                    _add("Blocking", 1, "ENG-06", "DANGLING_FRAGMENT_REF", f"{tlabel}[@{attr_name}]",
                         n.line, n.column, f"Internal reference '#{ref_val}' in {attr_name} does not match any element id.")
                elif n.tag == "use":
                    t_node = parsed.nodes[parsed.id_map[ref_val]]
                    if t_node.tag not in SVG_COMPATIBLE_USE_TARGETS:
                        _add("Blocking", 1, "ENG-07", "INVALID_USE_TARGET", tlabel,
                             n.line, n.column, f"<use> references incompatible element <{t_node.raw_tag}> (#{ref_val}).")

        # Accumulate transforms & check singular / no-op / CSS transform
        parent_mat = node_abs_transforms.get(n.parent, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)) if n.parent is not None else (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        raw_tf = n.local_attrs.get("transform", "")
        local_mat, tf_singular, tf_noop = parse_transform_list(raw_tf)
        if tf_singular:
            _add("Blocking", 2, "ENG-06", "SINGULAR_TRANSFORM", tlabel,
                 n.line, n.column, f"Non-invertible (det=0) transform '{raw_tf}' collapses rendered geometry.")
        if is_new and tf_noop:
            _add("Major", 2, "ENG-06", "NOOP_TRANSFORM_IN_NEW_OUTPUT", tlabel,
                 n.line, n.column, f"Identity/no-op transform '{raw_tf}' in newly authored SVG.")
        node_props_local = _effective_node_props(n, parsed.css_rules)
        if is_new and any(k in node_props_local or k in n.local_attrs for k in ("transform-origin", "transform-box")) or (is_new and "transform" in node_props_local and "transform" not in n.local_attrs):
            _add("Blocking", 2, "ENG-06", "CSS_TRANSFORM_IN_NEW_OUTPUT", tlabel,
                 n.line, n.column, "CSS transform/transform-origin/transform-box is forbidden in newly authored SVG; use SVG transform attribute.")
        node_abs_transforms[n.node_id] = _mat_mul(parent_mat, local_mat)

        in_nonrendered = node_in_nonrendered_def.get(n.parent, False) if n.parent is not None else False
        if n.tag in ("defs", "clippath", "mask", "pattern", "marker"):
            in_nonrendered = True
        node_in_nonrendered_def[n.node_id] = in_nonrendered

        has_clip = (node_has_clip_or_mask.get(n.parent, False) if n.parent is not None else False) or bool(n.local_attrs.get("clip-path") or n.local_attrs.get("mask") or node_props_local.get("clip-path") or node_props_local.get("mask"))
        node_has_clip_or_mask[n.node_id] = has_clip

        sym_vb = node_symbol_vb.get(n.parent) if n.parent is not None else vb
        if n.tag == "symbol":
            svb = parse_viewbox(n.local_attrs.get("viewbox"))
            sym_vb = svb if svb and svb[2] > 0 and svb[3] > 0 else None
        elif n.tag == "svg" and n.parent is not None:
            isvb = parse_viewbox(n.local_attrs.get("viewbox"))
            if isvb and isvb[2] > 0 and isvb[3] > 0:
                sym_vb = isvb
        node_symbol_vb[n.node_id] = sym_vb

    # ENG-07: stroke-alignment ban, open-stroke fill="none", miter regimes, cap/stroke viewBox containment
    for n in parsed.nodes:
        tlabel = n.xml_id or n.raw_tag
        if "stroke-alignment" in n.local_attrs or "stroke-alignment" in _effective_node_props(n, parsed.css_rules):
            _add("Blocking", 2, "ENG-07", "INVALID_STROKE_ALIGNMENT", tlabel,
                 n.line, n.column, "Non-standard attribute 'stroke-alignment' is invalid in SVG.")
        if n.tag not in SHAPE_ELEMENTS:
            continue
        props = _inherited_node_props(n, parsed)
        stroke_val = props.get("stroke", "none").strip().lower()
        fill_val = props.get("fill", "#000000").strip().lower()
        sw_px = parse_css_length_px(props.get("stroke-width", "1" if stroke_val != "none" else "0")) or 0.0
        linecap = props.get("stroke-linecap", "butt").strip().lower()
        linejoin = props.get("stroke-linejoin", "miter").strip().lower()
        try:
            miter_limit = float(props.get("stroke-miterlimit", "4"))
            if not math.isfinite(miter_limit) or miter_limit < 1.0:
                miter_limit = 4.0
        except ValueError:
            miter_limit = 4.0

        geom = node_geometries.get(n.node_id)
        if geom is None:
            continue

        # Check open multi-segment shape missing fill="none"
        if stroke_val != "none" and sw_px > 0 and n.tag in ("polyline", "path"):
            has_open_poly = False
            for sp in geom.get("subpaths", []):
                if not sp["closed"] and len(sp["points"]) >= 3:
                    has_open_poly = True
                    break
            if has_open_poly and fill_val != "none":
                _add("Blocking", 2, "ENG-07", "OPEN_STROKE_MISSING_FILL_NONE", tlabel,
                     n.line, n.column, f"Open stroked <{n.raw_tag}> lacks fill='none' and will render unintended default fill.")

        # Check vertex miter regimes & viewBox overhang
        active_vb = node_symbol_vb.get(n.node_id)
        check_vb = (
            active_vb is not None
            and active_vb[2] > 0
            and active_vb[3] > 0
            and not node_in_nonrendered_def.get(n.node_id, False)
            and not node_has_clip_or_mask.get(n.node_id, False)
        )
        mat = node_abs_transforms.get(n.node_id, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
        all_transformed_pts: List[Tuple[float, float]] = []
        reported_bevel = False
        reported_miter_spike = False
        if stroke_val != "none" and sw_px > 0:
            half_sw = sw_px / 2.0
            for sp in geom.get("subpaths", []):
                segs = sp.get("segments", [])
                closed_sp = sp.get("closed", False)
                if segs:
                    pair_count = len(segs) if closed_sp else max(0, len(segs) - 1)
                    for i in range(pair_count):
                        s1 = segs[i]
                        s2 = segs[(i + 1) % len(segs)]
                        # Vertex is s1[1] (== s2[0]); incoming direction into vertex = s1[3], outgoing = s2[2]
                        u_back = (-s1[3][0], -s1[3][1])
                        u_fwd = (s2[2][0], s2[2][1])
                        dot = max(-1.0, min(1.0, u_back[0] * u_fwd[0] + u_back[1] * u_fwd[1]))
                        theta = math.acos(dot)
                        if theta < math.pi - 1e-3 and linejoin == "miter":
                            sin_half = math.sin(theta / 2.0)
                            if sin_half > 1e-6:
                                miter_ratio = 1.0 / sin_half
                                if miter_ratio > miter_limit + 1e-6:
                                    if not reported_bevel:
                                        reported_bevel = True
                                        _add("Blocking", 2, "ENG-07", "ACUTE_MITER_SILENT_BEVEL", tlabel,
                                             n.line, n.column,
                                             f"Acute {math.degrees(theta):.1f}-deg vertex under stroke-linejoin='miter' exceeds miterlimit={miter_limit:g} (1/sin(theta/2)={miter_ratio:.2f}) and silently truncates to bevel; use round/bevel or adjust miterlimit.")
                                else:
                                    # Active miter spike regime
                                    bx, by = u_back[0] + u_fwd[0], u_back[1] + u_fwd[1]
                                    blen = math.hypot(bx, by)
                                    if blen > 1e-9:
                                        # Bisector outward direction is negative of interior bisector
                                        obx, oby = -bx / blen, -by / blen
                                        d_miter = half_sw / sin_half
                                        vx, vy = s1[1]
                                        tip_tx, tip_ty = _apply_mat(mat, vx + obx * d_miter, vy + oby * d_miter)
                                        all_transformed_pts.append((tip_tx, tip_ty))
                                        if check_vb and active_vb is not None and not reported_miter_spike:
                                            vx0, vy0, vw, vh = active_vb
                                            if tip_tx < vx0 - 0.05 or tip_ty < vy0 - 0.05 or tip_tx > vx0 + vw + 0.05 or tip_ty > vy0 + vh + 0.05:
                                                reported_miter_spike = True
                                                _add("Blocking", 2, "ENG-07", "MITER_SPIKE_VIEWBOX_OVERHANG", tlabel,
                                                     n.line, n.column,
                                                     f"Acute {math.degrees(theta):.1f}-deg miter spike projects outside viewBox bounds.")
            # Check stroke / square-cap viewBox containment
            if check_vb and active_vb is not None and not reported_miter_spike:
                vx0, vy0, vw, vh = active_vb
                pad = half_sw * math.sqrt(2.0) if (geom.get("open") and linecap == "square") else half_sw
                for sp in geom.get("subpaths", []):
                    for px, py in sp.get("points", []):
                        tx, ty = _apply_mat(mat, px, py)
                        all_transformed_pts.append((tx, ty))
                if not all_transformed_pts and geom.get("bbox"):
                    bx0, by0, bx1, by1 = geom["bbox"]
                    for px, py in ((bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)):
                        all_transformed_pts.append(_apply_mat(mat, px, py))
                if all_transformed_pts:
                    minx = min(p[0] for p in all_transformed_pts) - pad
                    miny = min(p[1] for p in all_transformed_pts) - pad
                    maxx = max(p[0] for p in all_transformed_pts) + pad
                    maxy = max(p[1] for p in all_transformed_pts) + pad
                    if minx < vx0 - 0.5 or miny < vy0 - 0.5 or maxx > vx0 + vw + 0.5 or maxy > vy0 + vh + 0.5:
                        _add("Blocking", 2, "ENG-07", "STROKE_OVERHANG_VIEWBOX", tlabel,
                             n.line, n.column,
                             f"Geometry with stroke overhang ([{minx:.2f}, {miny:.2f}, {maxx:.2f}, {maxy:.2f}]) exceeds viewBox [{vx0:g}, {vy0:g}, {vx0+vw:g}, {vy0+vh:g}].")
        elif check_vb and active_vb is not None and geom.get("bbox"):
            bx0, by0, bx1, by1 = geom["bbox"]
            t_corners = [_apply_mat(mat, px, py) for px, py in ((bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1))]
            minx = min(p[0] for p in t_corners)
            miny = min(p[1] for p in t_corners)
            maxx = max(p[0] for p in t_corners)
            maxy = max(p[1] for p in t_corners)
            vx0, vy0, vw, vh = active_vb
            if minx < vx0 - 0.5 or miny < vy0 - 0.5 or maxx > vx0 + vw + 0.5 or maxy > vy0 + vh + 0.5:
                _add("Major", 2, "ENG-02", "GEOMETRY_EXCEEDS_VIEWBOX", tlabel,
                     n.line, n.column,
                     f"Shape bounding box exceeds viewBox [{vx0:g}, {vy0:g}, {vx0+vw:g}, {vy0+vh:g}].")

    # ENG-08: Empty paint servers, color syntax portability, gradient stops & focal bounds
    checks_executed.append("ENG-08")
    _FORBIDDEN_COLOR_FUNC_RE = re.compile(
        r"\b(?:rgba|hsla?|oklch|oklab|lab|lch|color|conic-gradient)\s*\(|"
        r"^#(?:[0-9a-f]{4}|[0-9a-f]{8})$|"
        r"^rgb\(\s*\d+(?:\.\d+)?%?\s+\d+(?:\.\d+)?%?\s+\d+(?:\.\d+)?%?(?:\s*/\s*[^)]+)?\)$",
        re.IGNORECASE,
    )
    for n in parsed.nodes:
        tlabel = n.xml_id or n.raw_tag
        if n.tag in ("lineargradient", "radialgradient"):
            if not n.children and not n.xlink_href and not n.plain_href:
                _add("Advisory", 2, "ENG-08", "EMPTY_GRADIENT", tlabel,
                     n.line, n.column, f"Gradient <{n.raw_tag}> has no <stop> children and no href inheritance.")
            # Monotonic <stop> offsets + valid stop-color (ENG-09)
            prev_offset = -1.0
            for cid in n.children:
                cn = parsed.nodes[cid]
                if cn.tag == "stop":
                    off_raw = cn.local_attrs.get("offset", "0").strip()
                    parsed_off = _parse_filter_percent_or_fraction(off_raw)
                    if parsed_off is None or not math.isfinite(parsed_off[0]) or parsed_off[0] < -1e-9 or parsed_off[0] > 1.0 + 1e-9:
                        _add("Blocking", 2, "ENG-09", "INVALID_GRADIENT_STOP_OFFSET", cn.xml_id or tlabel,
                             cn.line, cn.column, f"Gradient <stop> offset '{off_raw}' is outside [0, 1].")
                    else:
                        if parsed_off[0] + 1e-9 < prev_offset:
                            _add("Blocking", 2, "ENG-09", "NON_MONOTONIC_GRADIENT_STOP", cn.xml_id or tlabel,
                                 cn.line, cn.column, f"Gradient <stop> offset '{off_raw}' decreases after previous offset {prev_offset:g}.")
                        prev_offset = parsed_off[0]
                    sc_val = _effective_node_props(cn, parsed.css_rules).get("stop-color", "").strip().lower()
                    if sc_val in ("none", "transparent"):
                        _add("Blocking", 2, "ENG-08", "INVALID_STOP_COLOR", cn.xml_id or tlabel,
                             cn.line, cn.column, f"stop-color='{sc_val}' corrupts gradient fades; use explicit #RRGGBB with stop-opacity='0'.")
            if n.tag == "radialgradient":
                if baseline == "strict11" and "fr" in n.local_attrs:
                    _add("Blocking" if is_new else "Major", 2, "ENG-09", "RADIAL_FR_IN_STRICT11", tlabel,
                         n.line, n.column, "SVG 2 radialGradient attribute 'fr' is unsupported under strict11 baseline.")
                cx_p = _parse_filter_percent_or_fraction(n.local_attrs.get("cx", "0.5"))
                cy_p = _parse_filter_percent_or_fraction(n.local_attrs.get("cy", "0.5"))
                r_p = _parse_filter_percent_or_fraction(n.local_attrs.get("r", "0.5"))
                fx_p = _parse_filter_percent_or_fraction(n.local_attrs["fx"]) if "fx" in n.local_attrs else None
                fy_p = _parse_filter_percent_or_fraction(n.local_attrs["fy"]) if "fy" in n.local_attrs else None
                if cx_p and cy_p and r_p and (fx_p or fy_p):
                    fx_v = fx_p[0] if fx_p else cx_p[0]
                    fy_v = fy_p[0] if fy_p else cy_p[0]
                    if r_p[0] > 0 and ((fx_v - cx_p[0]) ** 2 + (fy_v - cy_p[0]) ** 2 >= r_p[0] ** 2 - 1e-9):
                        _add("Major", 2, "ENG-09", "RADIAL_FOCAL_OUT_OF_BOUNDS", tlabel,
                             n.line, n.column, "radialGradient focal point (fx, fy) lies on or outside radius r.")
        elif n.tag == "clippath" and not n.children:
            _add("Advisory", 2, "ENG-08", "EMPTY_CLIPPATH", tlabel,
                 n.line, n.column, f"clipPath '{tlabel}' has no clipping shapes.")

        if is_new:
            props_loc = _effective_node_props(n, parsed.css_rules)
            for cattr in ("fill", "stroke", "stop-color", "flood-color", "lighting-color", "color"):
                cval = props_loc.get(cattr, "").strip()
                if not cval:
                    continue
                clow = cval.lower()
                if _FORBIDDEN_COLOR_FUNC_RE.search(clow) or clow == "transparent":
                    _add("Blocking", 2, "ENG-08", "FORBIDDEN_COLOR_SYNTAX", f"{tlabel}[@{cattr}]",
                         n.line, n.column, f"Non-portable color syntax '{cval}' in newly authored SVG; use #RGB, #RRGGBB, or rgb(r, g, b) + opacity.")
                if "var(" in clow and (baseline == "strict11" or embed_context == "standalone"):
                    _add("Blocking", 2, "ENG-08", "DISALLOWED_CSS_VAR_COLOR", f"{tlabel}[@{cattr}]",
                         n.line, n.column, f"CSS var() color '{cval}' is forbidden under {baseline}/{embed_context} output rules.")
                if cattr in ("fill", "stroke") and clow in ("context-stroke", "context-fill"):
                    _add("Blocking", 2, "ENG-16", "FORBIDDEN_MODERN_CONSTRUCT", f"{tlabel}[@{cattr}]",
                         n.line, n.column, f"SVG 2 paint keyword '{cval}' is prohibited in portable V1 outputs.")

    # ENG-09: Already covered path syntax + stops above; keep check ID executed
    checks_executed.append("ENG-09")

    # ENG-10: Minimum stroke width readability + clipPath/mask hygiene
    checks_executed.append("ENG-10")
    if min_size is not None and vb is not None and vb[2] > 0 and vb[3] > 0:
        scale = min(min_size / vb[2], min_size / vb[3])
        for n in parsed.nodes:
            if n.tag in SHAPE_ELEMENTS:
                props = _inherited_node_props(n, parsed)
                sw_raw = props.get("stroke-width")
                stroke_val = props.get("stroke", "none").lower()
                if sw_raw and stroke_val != "none":
                    sw_px = parse_css_length_px(sw_raw)
                    if sw_px is not None and sw_px > 0:
                        rendered_sw = sw_px if props.get("vector-effect") == "non-scaling-stroke" else sw_px * scale
                        if rendered_sw < 0.75:
                            _add("Advisory", 2, "ENG-10", "THIN_STROKE_AT_MIN_SIZE", n.xml_id or n.raw_tag,
                                 n.line, n.column,
                                 f"Stroke width {sw_px} renders at {rendered_sw:.2f}px at min_size={min_size}px (<0.75px).")
    for n in parsed.nodes:
        tlabel = n.xml_id or n.raw_tag
        if n.tag == "clippath":
            if "fill-rule" in n.local_attrs:
                _add("Major", 2, "ENG-10", "CLIPPATH_FILL_RULE_IGNORED", tlabel,
                     n.line, n.column, "<clipPath> ignores 'fill-rule'; use 'clip-rule' on clip child paths.")
            for cid in n.children:
                cn = parsed.nodes[cid]
                if cn.tag == "g" and (baseline == "strict11" or is_new):
                    _add("Blocking" if baseline == "strict11" else "Major", 2, "ENG-10", "CLIPPATH_CONTAINS_GROUP", tlabel,
                         cn.line, cn.column, "<clipPath> must not wrap children in <g> (forbidden in SVG 1.1).")
        elif n.tag == "mask":
            if (baseline == "strict11" or profile == "p1") and _effective_node_props(n, parsed.css_rules).get("mask-type") == "alpha":
                _add("Blocking" if is_new else "Major", 2, "ENG-10", "MASK_TYPE_ALPHA_DISALLOWED", tlabel,
                     n.line, n.column, "mask-type='alpha' requires Modern Static Profiles 2-3.")

    # ENG-11: Filter rules (Profile 1 ban, strict11 feDropShadow, sRGB color-interpolation, >= 3*sigma + offset) & Typography rules (ENG-13)
    checks_executed.append("ENG-11")
    filter_nodes: Dict[str, ASTNode] = {}
    filter_requirements: Dict[str, Tuple[float, float, float, float, float, float, bool]] = {}
    for n in parsed.nodes:
        tlabel = n.xml_id or n.raw_tag
        if n.tag == "filter":
            if profile == "p1":
                _add("Blocking", 2, "ENG-11", "FORBIDDEN_FILTER_IN_PROFILE_1", tlabel,
                     n.line, n.column, "Raster <filter> elements are strictly prohibited in Profile 1 (Portable UI Icon).")
            max_sx = 0.0
            max_sy = 0.0
            dx_pos = 0.0
            dx_neg = 0.0
            dy_pos = 0.0
            dy_neg = 0.0
            needs_srgb = False
            stack_f = list(n.children)
            while stack_f:
                cn = parsed.nodes[stack_f.pop()]
                stack_f.extend(cn.children)
                if cn.tag == "fedropshadow":
                    needs_srgb = True
                    if baseline == "strict11":
                        _add("Blocking" if is_new else "Major", 2, "ENG-11", "FE_DROPSHADOW_IN_STRICT11", cn.xml_id or tlabel,
                             cn.line, cn.column, "<feDropShadow> is not supported under strict11 baseline.")
                elif cn.tag in ("feflood", "feblend"):
                    needs_srgb = True
                if cn.tag in ("fegaussianblur", "fedropshadow"):
                    sd_vals = _parse_float_tokens(cn.local_attrs.get("stddeviation", "0"))
                    if len(sd_vals) == 1:
                        max_sx = max(max_sx, abs(sd_vals[0]))
                        max_sy = max(max_sy, abs(sd_vals[0]))
                    elif len(sd_vals) >= 2:
                        max_sx = max(max_sx, abs(sd_vals[0]))
                        max_sy = max(max_sy, abs(sd_vals[1]))
                if cn.tag in ("feoffset", "fedropshadow"):
                    dx_v = parse_css_length_px(cn.local_attrs.get("dx", "0")) or 0.0
                    dy_v = parse_css_length_px(cn.local_attrs.get("dy", "0")) or 0.0
                    if dx_v >= 0:
                        dx_pos += dx_v
                    else:
                        dx_neg += -dx_v
                    if dy_v >= 0:
                        dy_pos += dy_v
                    else:
                        dy_neg += -dy_v
            cif = _effective_node_props(n, parsed.css_rules).get("color-interpolation-filters", "").strip().lower()
            if needs_srgb and cif != "srgb":
                _add("Major", 2, "ENG-11", "MISSING_SRGB_COLOR_INTERPOLATION_FILTERS", tlabel,
                     n.line, n.column, f"Filter '{tlabel}' using feDropShadow/feFlood/feBlend omits color-interpolation-filters='sRGB'.")
            if n.xml_id:
                filter_nodes[n.xml_id] = n
                filter_requirements[n.xml_id] = (max_sx, max_sy, dx_neg, dx_pos, dy_neg, dy_pos, needs_srgb)

    if filter_nodes:
        for n in parsed.nodes:
            props = _effective_node_props(n, parsed.css_rules)
            fval = props.get("filter", "")
            if not fval:
                continue
            geom = node_geometries.get(n.node_id)
            if not geom or not geom.get("bbox"):
                continue
            tx0, ty0, tx1, ty1 = geom["bbox"]
            tw, th = tx1 - tx0, ty1 - ty0
            if tw <= 1e-9 or th <= 1e-9:
                continue
            for u in extract_css_urls(fval):
                if not u.startswith("#"):
                    continue
                fid = u[1:]
                fnode = filter_nodes.get(fid)
                if not fnode:
                    continue
                max_sx, max_sy, dx_neg, dx_pos, dy_neg, dy_pos, _ = filter_requirements[fid]
                if max_sx == 0 and max_sy == 0 and dx_neg == 0 and dx_pos == 0 and dy_neg == 0 and dy_pos == 0:
                    continue
                f_units = fnode.local_attrs.get("filterunits", "objectBoundingBox").strip()
                fx_raw = fnode.local_attrs.get("x", "-10%")
                fy_raw = fnode.local_attrs.get("y", "-10%")
                fw_raw = fnode.local_attrs.get("width", "120%")
                fh_raw = fnode.local_attrs.get("height", "120%")
                act_margins: Optional[Tuple[float, float, float, float]] = None
                if f_units == "objectBoundingBox":
                    fx_p = _parse_filter_percent_or_fraction(fx_raw)
                    fy_p = _parse_filter_percent_or_fraction(fy_raw)
                    fw_p = _parse_filter_percent_or_fraction(fw_raw)
                    fh_p = _parse_filter_percent_or_fraction(fh_raw)
                    if fx_p and fy_p and fw_p and fh_p:
                        act_margins = (
                            -fx_p[0] * tw,
                            (fx_p[0] + fw_p[0] - 1.0) * tw,
                            -fy_p[0] * th,
                            (fy_p[0] + fh_p[0] - 1.0) * th,
                        )
                elif f_units == "userSpaceOnUse":
                    fx_u = parse_css_length_px(fx_raw)
                    fy_u = parse_css_length_px(fy_raw)
                    fw_u = parse_css_length_px(fw_raw)
                    fh_u = parse_css_length_px(fh_raw)
                    if fx_u is not None and fy_u is not None and fw_u is not None and fh_u is not None:
                        act_margins = (
                            tx0 - fx_u,
                            (fx_u + fw_u) - tx1,
                            ty0 - fy_u,
                            (fy_u + fh_u) - ty1,
                        )
                if act_margins is not None:
                    al, ar, at, ab = act_margins
                    req3 = (3.0 * max_sx + dx_neg, 3.0 * max_sx + dx_pos, 3.0 * max_sy + dy_neg, 3.0 * max_sy + dy_pos)
                    req2 = (2.0 * max_sx + dx_neg, 2.0 * max_sx + dx_pos, 2.0 * max_sy + dy_neg, 2.0 * max_sy + dy_pos)
                    if min(al - req2[0], ar - req2[1], at - req2[2], ab - req2[3]) < -1e-6:
                        _add("Blocking", 2, "ENG-11", "FILTER_REGION_TOO_SMALL", fid,
                             fnode.line, fnode.column,
                             f"Filter '{fid}' region margins ({al:.1f}, {ar:.1f}, {at:.1f}, {ab:.1f}) fall below 2*sigma+|offset| on target '{n.xml_id or n.raw_tag}' and clip blur/shadow.")
                    elif min(al - req3[0], ar - req3[1], at - req3[2], ab - req3[3]) < -1e-6:
                        _add("Major", 2, "ENG-11", "FILTER_REGION_TIGHT", fid,
                             fnode.line, fnode.column,
                             f"Filter '{fid}' region margins fall below 3*sigma+|offset| recommendation ({req3[0]:.1f}, {req3[1]:.1f}, {req3[2]:.1f}, {req3[3]:.1f}).",
                             risk=True)

    # Collect rects for ENG-13 text container clearance check
    rect_boxes: List[Tuple[float, float, float, float]] = []
    for rn in parsed.nodes:
        if rn.tag == "rect" and not node_in_nonrendered_def.get(rn.node_id, False):
            rg = node_geometries.get(rn.node_id)
            if rg and rg.get("bbox"):
                rect_boxes.append(rg["bbox"])

    for n in parsed.nodes:
        if n.tag in ("text", "tspan", "textpath"):
            tlabel = n.xml_id or n.raw_tag
            if profile == "p1":
                _add("Blocking" if is_new else "Major", 2, "ENG-13", "LIVE_TEXT_IN_ICON_PROFILE", tlabel,
                     n.line, n.column, "Live <text>/<tspan>/<textPath> is forbidden in Profile 1 (Portable UI Icon).",
                     risk=True)
            props = _inherited_node_props(n, parsed)
            ff = props.get("font-family", "")
            if n.tag == "text" and ff and not any(g in ff.lower() for g in ("sans-serif", "serif", "monospace", "system-ui")):
                _add("Advisory", 2, "ENG-13", "UNFALLBACKED_FONT_FAMILY", tlabel,
                     n.line, n.column, f"font-family '{ff}' lacks a generic fallback family.", risk=True)
            # Dominant-baseline + dy collision (ENG-13) on <text> (not multi-line <tspan dy>)
            if n.tag == "text" and "dominant-baseline" in props and "dy" in n.local_attrs:
                _add("Major", 2, "ENG-13", "TEXT_BASELINE_DY_COLLISION", tlabel,
                     n.line, n.column, "Combining dominant-baseline and dy double-shifts vertical label alignment across SVG engines.", risk=True)
            # Unit-suffixed font-size in new outputs
            fs_raw = props.get("font-size", "").strip()
            if is_new and fs_raw and re.search(r"[a-zA-Z%]+$", fs_raw):
                _add("Major", 2, "ENG-13", "FONT_SIZE_WITH_UNIT", tlabel,
                     n.line, n.column, f"font-size='{fs_raw}' uses a unit suffix; use unitless viewBox user units.")
            # Un-trimmed whitespace check
            xml_space = n.local_attrs.get("space", "").lower()
            raw_txt = "".join(n.text_parts)
            if raw_txt and xml_space != "preserve" and (raw_txt[0].isspace() or raw_txt[-1].isspace()):
                if not any(parsed.nodes[cid].tag in ("tspan", "textpath") for cid in n.children):
                    _add("Major" if is_new else "Advisory", 2, "ENG-13", "UNTRIMMED_TEXT_WHITESPACE", tlabel,
                         n.line, n.column, f"<{n.raw_tag}> contains leading/trailing whitespace that shifts text-anchor centering.")
            if n.tag == "text":
                if is_new and "text-anchor" not in props:
                    _add("Major", 2, "ENG-13", "MISSING_TEXT_ANCHOR", tlabel,
                         n.line, n.column, "Live <text> in newly authored SVG requires explicit text-anchor.")
                if "textlength" in n.local_attrs:
                    _add("Major" if is_new else "Advisory", 2, "ENG-13", "DISALLOWED_TEXT_LENGTH", tlabel,
                         n.line, n.column, "Avoid textLength glyph stretching; resize container or font-size cleanly.")
                # Geometric text clearance estimation against enclosing rect
                tx = parse_css_length_px(n.local_attrs.get("x"))
                ty = parse_css_length_px(n.local_attrs.get("y"))
                fs_px = parse_css_length_px(fs_raw) if fs_raw else None
                full_label = "".join(
                    t for part_owner in [n] + [parsed.nodes[cid] for cid in n.children] for t in part_owner.text_parts
                ).strip()
                if tx is not None and ty is not None and fs_px and fs_px > 0 and full_label:
                    enclosing_boxes = [
                        (bx0, by0, bx1, by1)
                        for bx0, by0, bx1, by1 in rect_boxes
                        if bx0 <= tx <= bx1 and by0 <= ty <= by1 and (bx1 - bx0) > 0 and (by1 - by0) > 0
                    ]
                    if enclosing_boxes:
                        bx0, by0, bx1, by1 = min(enclosing_boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
                        bw, bh = bx1 - bx0, by1 - by0
                        est_w = len(full_label) * fs_px * 0.58
                        v_avail = bh - fs_px
                        if (est_w > bw * 0.85) or (v_avail < 0.25 * bh):
                            _add("Major", 2, "ENG-13", "TEXT_BOX_CLEARANCE_VIOLATION", tlabel,
                                 n.line, n.column,
                                 f"Text '{full_label[:24]}' lacks >=20% horizontal / >=25% vertical clearance inside enclosing box ({bw:.0f}x{bh:.0f}).",
                                 risk=True)

    # ENG-12: Editorial / vendor namespaces, transform depth & mix-blend-mode ban in new outputs
    checks_executed.append("ENG-12")
    if parsed.editor_namespaces:
        sev = "Blocking" if is_new else "Advisory"
        for ns_uri in parsed.editor_namespaces:
            _add(sev, 2, "ENG-12", "VENDOR_NAMESPACE", "<svg>",
                 root.line, root.column, f"Non-SVG vendor namespace '{ns_uri}' declared.")
    if is_new and transform_max_depth > 2:
        _add("Blocking", 2, "ENG-12", "EXCESSIVE_TRANSFORM_DEPTH", "<svg>",
             root.line, root.column,
             f"Transform nesting depth ({transform_max_depth}) exceeds ceiling of 2 in newly authored output mode '{mode}'.")
    if is_new:
        for n in parsed.nodes:
            props = _effective_node_props(n, parsed.css_rules)
            if "mix-blend-mode" in props or "mix-blend-mode" in n.local_attrs:
                _add("Blocking", 2, "ENG-12", "FORBIDDEN_MIX_BLEND_MODE", n.xml_id or n.raw_tag,
                     n.line, n.column, "mix-blend-mode is forbidden in newly authored portable V1 outputs.")

    # ENG-13 / ENG-15 structural cleanliness & comments hygiene
    checks_executed.append("ENG-13")
    if parsed.comments and is_new:
        _add("Advisory", 2, "ENG-13", "XML_COMMENTS_PRESENT", "<svg>",
             parsed.comments[0][1], parsed.comments[0][2],
             f"{len(parsed.comments)} XML comment(s) present in newly authored SVG.")
    if is_new:
        for xml_id, nid in parsed.id_map.items():
            if not SVG_NCNAME_RE.match(xml_id):
                dn = parsed.nodes[nid]
                _add("Blocking", 1, "ENG-15", "INVALID_NCNAME_ID", f"#{xml_id}",
                     dn.line, dn.column, f"Generated ID '{xml_id}' violates ASCII CSS-safe NCName pattern ^[A-Za-z][A-Za-z0-9_-]*$.")
        # Dead <defs> & redundant single-child attributeless wrapper <g> (strictly is_new ONLY)
        referenced_ids: Set[str] = set()
        for n in parsed.nodes:
            for ref_type, ref_val, _w, _attr in _node_reference_edges(n, parsed.css_rules, allow_workspace_sprite=False):
                if ref_type == "fragment":
                    referenced_ids.add(ref_val)
            for attr_a in ("aria-labelledby", "aria-describedby"):
                for tok in n.local_attrs.get(attr_a, "").split():
                    referenced_ids.add(tok.strip())
        for n in parsed.nodes:
            if n.tag == "g" and not n.local_attrs and not n.xml_id and len(n.children) == 1:
                _add("Major", 2, "ENG-15", "REDUNDANT_WRAPPER_GROUP", "<g>",
                     n.line, n.column, "Single-child attributeless wrapper <g> should be eliminated in newly authored SVG.")
            elif n.tag == "defs":
                for cid in n.children:
                    cn = parsed.nodes[cid]
                    if cn.xml_id and cn.xml_id not in referenced_ids and cn.tag != "style" and not (vb_raw is None and cn.tag == "symbol"):
                        _add("Major", 2, "ENG-15", "DEAD_DEFS_ENTRY", f"#{cn.xml_id}",
                             cn.line, cn.column, f"Unreferenced <defs> entry '#{cn.xml_id}' in newly authored SVG.")

    # ENG-14 / ENG-16: strict11 / V1 cross-renderer baseline guardrails
    checks_executed.append("ENG-14")
    checks_executed.append("ENG-16")
    for n in parsed.nodes:
        props = _effective_node_props(n, parsed.css_rules)
        tlabel = n.xml_id or n.raw_tag
        if is_new and n.tag == "meshgradient":
            _add("Blocking", 2, "ENG-16", "FORBIDDEN_MODERN_CONSTRUCT", tlabel,
                 n.line, n.column, "<meshgradient> is prohibited in portable V1 outputs.")
        if baseline == "strict11" or (is_new and profile == "p1"):
            if "mix-blend-mode" in props and not is_new:
                _add("Advisory", 2, "ENG-14", "STRICT11_MIX_BLEND_MODE", tlabel,
                     n.line, n.column, "mix-blend-mode is not supported in SVG 1.1 renderers.", risk=True)
            if props.get("vector-effect") == "non-scaling-stroke":
                _add("Blocking" if is_new else "Advisory", 2, "ENG-16", "STRICT11_VECTOR_EFFECT", tlabel,
                     n.line, n.column, "vector-effect='non-scaling-stroke' is excluded from Profile 1 / strict11.", risk=True)
            if "transform-origin" in n.local_attrs or "transform-origin" in props:
                _add("Advisory", 2, "ENG-14", "STRICT11_TRANSFORM_ORIGIN", tlabel,
                     n.line, n.column, "transform-origin CSS property is unreliable in SVG 1.1 renderers.", risk=True)
            if "paint-order" in props or "paint-order" in n.local_attrs:
                _add("Blocking" if is_new else "Major", 2, "ENG-16", "STRICT11_PAINT_ORDER", tlabel,
                     n.line, n.column, "paint-order is excluded from Profile 1 and strict11 outputs.")
            if n.tag == "marker" and n.local_attrs.get("orient", "").strip().lower() == "auto-start-reverse":
                _add("Blocking" if is_new else "Major", 2, "ENG-16", "STRICT11_MARKER_ORIENT", tlabel,
                     n.line, n.column, "orient='auto-start-reverse' is excluded from Profile 1 / strict11 outputs.")

    # ENG-15: Accessibility metadata per embed_context
    checks_executed.append("ENG-15")
    has_title = any(parsed.nodes[cid].tag == "title" and "".join(parsed.nodes[cid].text_parts).strip() for cid in root.children)
    has_desc = any(parsed.nodes[cid].tag == "desc" and "".join(parsed.nodes[cid].text_parts).strip() for cid in root.children)
    role = root.local_attrs.get("role", "").lower()
    aria_hidden = root.local_attrs.get("aria-hidden", "").lower()
    aria_label = root.local_attrs.get("aria-label", "").strip()
    aria_labelledby = root.local_attrs.get("aria-labelledby", "").strip()
    if aria_labelledby:
        for lbl_id in aria_labelledby.split():
            if lbl_id in parsed.id_map and parsed.nodes[parsed.id_map[lbl_id]].tag == "desc":
                _add("Blocking", 2, "ENG-14", "DESC_IN_ARIA_LABELLEDBY", "<svg>",
                     root.line, root.column, f"aria-labelledby references <desc id='{lbl_id}'>; use aria-describedby for <desc>.")

    if embed_context == "inline-informative":
        if not (has_title or aria_label or aria_labelledby):
            _add("Blocking" if is_new else "Advisory", 2, "ENG-15", "MISSING_ACCESSIBLE_NAME", "<svg>",
                 root.line, root.column, "inline-informative SVG requires <title>, aria-label, or aria-labelledby.")
        if role != "img":
            _add("Advisory", 2, "ENG-15", "MISSING_ROLE_IMG", "<svg>",
                 root.line, root.column, "inline-informative SVG should declare role='img'.")
    elif embed_context == "inline-decorative":
        if aria_hidden != "true":
            _add("Advisory", 2, "ENG-15", "DECORATIVE_MISSING_ARIA_HIDDEN", "<svg>",
                 root.line, root.column, "inline-decorative SVG should declare aria-hidden='true'.")
    elif embed_context == "inline-schematic":
        if not (has_title or aria_label or aria_labelledby):
            _add("Advisory", 2, "ENG-15", "SCHEMATIC_A11Y_INCOMPLETE", "<svg>",
                 root.line, root.column, "inline-schematic SVG should include <title> or aria-labelledby.")
        if role not in ("graphics-document", "img"):
            _add("Advisory", 2, "ENG-15", "SCHEMATIC_MISSING_GRAPHICS_ROLE", "<svg>",
                 root.line, root.column, "inline-schematic SVG should declare role='graphics-document'.")
    elif embed_context == "standalone":
        if not has_title:
            _add("Advisory", 2, "ENG-15", "MISSING_TITLE", "<svg>",
                 root.line, root.column, "Standalone SVG lacks a root <title> element.")

    # ENG-16: Object-bounding-box / filter / gradient unit sanity
    for tag_name, attr_name, default_val in OBB_BINDINGS:
        for n in parsed.nodes:
            if n.tag == tag_name:
                val = n.local_attrs.get(attr_name, default_val).strip()
                if val not in ("objectBoundingBox", "userSpaceOnUse"):
                    _add("Blocking", 2, "ENG-16", "INVALID_COORDINATE_UNITS", n.xml_id or n.raw_tag,
                         n.line, n.column, f"Invalid {attr_name}='{val}' on <{n.raw_tag}>.")

    # VIS-03: Zero-size / collapsed local bbox across ALL shapes referencing objectBoundingBox servers
    checks_executed.append("VIS-03")
    obb_ids: Set[str] = set()
    for n in parsed.nodes:
        if n.tag in ("lineargradient", "radialgradient", "filter", "pattern", "mask", "clippath") and n.xml_id:
            if n.tag in ("lineargradient", "radialgradient"):
                u = n.local_attrs.get("gradientunits", "objectBoundingBox")
            elif n.tag == "filter":
                u = n.local_attrs.get("filterunits", "objectBoundingBox")
            elif n.tag == "pattern":
                u = n.local_attrs.get("patternunits", "objectBoundingBox")
            elif n.tag == "mask":
                u = n.local_attrs.get("maskunits", "objectBoundingBox")
            else:
                u = n.local_attrs.get("clippathunits", "userSpaceOnUse")
            if u == "objectBoundingBox":
                obb_ids.add(n.xml_id)
    if obb_ids:
        for n in parsed.nodes:
            if n.tag in SHAPE_ELEMENTS:
                geom = node_geometries.get(n.node_id)
                if geom and geom.get("bbox"):
                    bx0, by0, bx1, by1 = geom["bbox"]
                    if abs(bx1 - bx0) <= 1e-9 or abs(by1 - by0) <= 1e-9:
                        props = _inherited_node_props(n, parsed)
                        for p in ("stroke", "fill", "filter", "clip-path", "mask"):
                            val = props.get(p, "")
                            for u in extract_css_urls(val):
                                if u.startswith("#") and u[1:] in obb_ids:
                                    _add("Blocking", 2, "VIS-03", "OBB_DEGENERATE_TARGET",
                                         n.xml_id or n.raw_tag, n.line, n.column,
                                         f"<{n.raw_tag}> has zero local bounding-box width/height while referencing objectBoundingBox '{u}' in {p}.")

    # VIS-04: Root overflow & clipping risk advisory
    checks_executed.append("VIS-04")
    if root.local_attrs.get("overflow", "").lower() == "visible":
        _add("Advisory", 2, "VIS-04", "ROOT_OVERFLOW_VISIBLE", "<svg>",
             root.line, root.column, "Root overflow='visible' may bleed beyond host layout bounds.", risk=True)

    # QUAL-02: Deterministic WCAG contrast check on concrete solid color pairs
    checks_executed.append("QUAL-02")
    root_props = _effective_node_props(root, parsed.css_rules)
    bg_rgb = _parse_concrete_rgb(root_props.get("background-color"))
    if bg_rgb is None:
        for cid in root.children:
            cn = parsed.nodes[cid]
            if cn.tag == "rect" and vb is not None:
                rw = parse_css_length_px(cn.local_attrs.get("width"))
                rh = parse_css_length_px(cn.local_attrs.get("height"))
                if (rw is not None and rh is not None and rw >= vb[2] * 0.95 and rh >= vb[3] * 0.95) or (
                    cn.local_attrs.get("width") == "100%" and cn.local_attrs.get("height") == "100%"
                ):
                    cprops = _effective_node_props(cn, parsed.css_rules)
                    bg_rgb = _parse_concrete_rgb(cprops.get("fill"))
                    if bg_rgb is not None:
                        break
    if bg_rgb is not None:
        for n in parsed.nodes:
            if n.tag in ("text", "path", "circle", "rect"):
                props = _effective_node_props(n, parsed.css_rules)
                fg_rgb = _parse_concrete_rgb(props.get("fill"))
                if fg_rgb is not None and fg_rgb != bg_rgb:
                    ratio = _contrast_ratio(fg_rgb, bg_rgb)
                    threshold = 4.5 if n.tag == "text" else 3.0
                    if ratio < threshold:
                        _add("Advisory", 2, "QUAL-02", "LOW_COLOR_CONTRAST", n.xml_id or n.raw_tag,
                             n.line, n.column,
                             f"Concrete color contrast {ratio:.2f}:1 is below WCAG threshold {threshold:.1f}:1.")
    else:
        checks_skipped.append("QUAL-02 (no concrete background color resolved)")

    # PRES-04: Raster data URI presence note (in existing-asset modes)
    checks_executed.append("PRES-04")
    if doc_stats["raster_data_count"] > 0 and not is_new:
        _add("Advisory", 2, "PRES-04", "EMBEDDED_RASTER_DATA", "<image>",
             root.line, root.column,
             f"{doc_stats['raster_data_count']} verified embedded raster data URI(s) ({doc_stats['raster_data_bytes']} bytes).")

    # Note non-deterministic checks always skipped by Layer B static analyzer
    checks_skipped.append("VIS-01 (visual pixel rendering requires optional isolated renderer)")
    checks_skipped.append("VIS-02 (cross-browser visual diff requires optional isolated renderer)")



# ---------------------------------------------------------------------------
# Public API: audit_svg_bytes / audit_svg_file / outline / diff / batch-check
# ---------------------------------------------------------------------------
def _compute_verdict_and_exit(
    findings: Sequence[Dict[str, Any]],
    hazards: Sequence[Dict[str, Any]],
) -> Tuple[str, str, int, str]:
    """Return (status, asset_audit_verdict, exit_code, canonical_outcome_state)."""
    has_blocking_defect = any(f.get("severity") in ("Blocking", "Major") for f in findings)
    has_hazard = len(hazards) > 0
    if has_blocking_defect and has_hazard:
        return "DEFECTS_AND_HAZARDS", "DEFECTS_AND_HAZARDS", EXIT_FINDINGS, "FAILED_VERIFICATION"
    if has_hazard:
        return "HAZARD_DETECTED", "HAZARD_DETECTED", EXIT_FINDINGS, "FAILED_VERIFICATION"
    if has_blocking_defect:
        return "DEFECTS_FOUND", "DEFECTS_FOUND", EXIT_FINDINGS, "FAILED_VERIFICATION"
    return "OK", "CLEAN", EXIT_OK, "VERIFIED_WITH_CAPABILITY_GAPS"


def _blocked_envelope(
    subcommand: str,
    exc: AuditAbort,
    *,
    file_label: str = "",
    input_sha256: Optional[str] = None,
    input_bytes: Optional[int] = None,
    resolved_baseline: str = "modern",
    profile: str = "p1",
    mode: str = "audit",
    min_size_px: float = 16.0,
    embed_context: str = "unknown",
) -> Dict[str, Any]:
    rule_id = "INP-01" if exc.error_code == "TYPE_MISMATCH" else "SAFE-01"
    return build_base_envelope(
        subcommand,
        status="BLOCKED_PRECONDITION" if exc.exit_code == EXIT_BLOCKED else "DEFECTS_FOUND",
        error_code=exc.error_code,
        exit_code=exc.exit_code,
        resolved_baseline=resolved_baseline,
        asset_audit_verdict=None if exc.exit_code == EXIT_BLOCKED else "DEFECTS_FOUND",
        outcome_state="BLOCKED_PRECONDITION" if exc.exit_code == EXIT_BLOCKED else "FAILED_VERIFICATION",
        file_label=file_label or exc.file_label,
        input_sha256=input_sha256,
        encoding={"detected": "unknown", "bytes": input_bytes} if input_bytes is not None else None,
        context={
            "profile": profile,
            "baseline": resolved_baseline,
            "mode": mode,
            "min_size_px": min_size_px,
            "embed_context": embed_context,
            "runtime_capabilities": _runtime_security_capabilities(),
        },
        cycle_chain=exc.cycle_chain,
        findings=[
            make_finding(
                "PRE-001", "Blocking", 1,
                rule_id,
                exc.error_code, exc.error_code,
                exc.target or (file_label or "<input>"),
                file_label or exc.file_label,
                exc.line, exc.column, exc.message,
            )
        ],
    )


def audit_svg_bytes(
    raw_bytes: bytes,
    file_label: str = "<stdin>",
    *,
    workspace_root: Optional[str] = None,
    profile: str = "p1",
    baseline: str = "auto",
    mode: str = "audit",
    min_size: Optional[float] = None,
    embed_context: str = "unknown",
    allow_w3c_doctype_strip: bool = False,
    unexpanded_ast_on_cycle: bool = False,
    max_bytes: int = MAX_INPUT_BYTES,
    timeout_ms: int = PARSE_TIMEOUT_MS,
) -> Dict[str, Any]:
    """Perform full read-only security, structural, and engineering audit on SVG bytes."""
    deadline = time.monotonic() + (max(100, timeout_ms) / 1000.0)
    resolved_baseline = resolve_baseline(baseline, profile)
    input_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    try:
        parsed = parse_svg_bytes(
            raw_bytes,
            file_label,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip,
            max_bytes=max_bytes,
            deadline=deadline,
        )
        _check_viewport_and_filter_bounds(parsed, file_label)

        findings: List[Dict[str, Any]] = []
        hazards: List[Dict[str, Any]] = []
        sprites_checked: List[Dict[str, Any]] = []
        checks_executed: List[str] = ["INP-01", "SAFE-01", "SAFE-02", "SAFE-05"]
        checks_skipped: List[str] = []

        allow_sprites = workspace_root is not None
        doc_stats = _scan_doc_security_hazards(
            parsed, file_label, hazards, findings,
            mode=mode, allow_workspace_sprite=allow_sprites,
        )
        expanded, max_ref_depth, unexpanded_only, cycle_chain, _doc_map = _resolve_sprite_graph_and_dp(
            parsed,
            root_file_key=file_label,
            workspace_root=workspace_root,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip,
            unexpanded_ast_on_cycle=unexpanded_ast_on_cycle,
            deadline=deadline,
            findings=findings,
            hazards=hazards,
            sprites_checked=sprites_checked,
        )
        if allow_sprites:
            checks_executed.append("OD-07-sprites")
        else:
            checks_skipped.append("OD-07-sprites (no --workspace-root supplied)")

        tf_depth = _compute_transform_max_depth(parsed)
        _run_engineering_checks(
            parsed, file_label,
            profile=profile,
            baseline=resolved_baseline,
            mode=mode,
            min_size=min_size,
            embed_context=embed_context,
            doc_stats=doc_stats,
            transform_max_depth=tf_depth,
            findings=findings,
            checks_executed=checks_executed,
            checks_skipped=checks_skipped,
        )

        checks_executed = list(dict.fromkeys(checks_executed))
        checks_skipped = list(dict.fromkeys(checks_skipped))
        status, verdict, exit_code, outcome_state = _compute_verdict_and_exit(findings, hazards)
        root = parsed.nodes[parsed.root_idx]
        vb = parse_viewbox(root.local_attrs.get("viewbox"))
        min_size_px = float(min_size) if min_size is not None else (
            float(min(vb[2], vb[3])) if (vb is not None and vb[2] > 0 and vb[3] > 0) else 16.0
        )
        quarantine_req = bool(hazards or doc_stats["has_benign_smil"] or doc_stats["has_unsafe_cdata"])
        ast_summary = {
            "ast_elements": len(parsed.nodes),
            "expanded_elements_estimate": expanded,
            "max_ref_depth": max_ref_depth,
            "defined_ids_count": len(parsed.id_map),
            "defined_ids": sorted(parsed.id_map.keys()),
            "duplicate_id_count": len(parsed.duplicate_ids),
            "transform_max_depth": tf_depth,
            "editor_namespaces": parsed.editor_namespaces,
            "raster_images_count": doc_stats["raster_data_count"],
            "raster_data_bytes": doc_stats["raster_data_bytes"],
            "doctype_virtually_stripped": parsed.dtd_stripped,
            "viewBox": list(vb) if vb is not None else None,
            "width": root.local_attrs.get("width"),
            "height": root.local_attrs.get("height"),
            "comment_count": len(parsed.comments),
            "processing_instruction_count": len(parsed.processing_instructions),
            "has_cdata": parsed.has_cdata,
            "preview_quarantine_required": quarantine_req,
            "input_bytes": len(raw_bytes),
        }
        return build_base_envelope(
            "check",
            status=status,
            error_code="CIRCULAR_REFERENCE" if unexpanded_only else None,
            exit_code=exit_code,
            resolved_baseline=resolved_baseline,
            asset_audit_verdict=verdict,
            outcome_state=outcome_state,
            preview_quarantine_required=quarantine_req,
            file_label=file_label,
            input_sha256=parsed.input_sha256,
            dtd_stripped=parsed.dtd_stripped,
            encoding={"detected": parsed.encoding, "bytes": len(raw_bytes)},
            context={
                "profile": profile,
                "baseline": resolved_baseline,
                "mode": mode,
                "min_size_px": min_size_px,
                "embed_context": embed_context,
                "workspace_root": workspace_root,
                "allow_w3c_doctype_strip": allow_w3c_doctype_strip,
                "runtime_capabilities": _runtime_security_capabilities(),
            },
            ast_summary=ast_summary,
            unexpanded_ast_only=unexpanded_only,
            cycle_chain=cycle_chain,
            findings=findings,
            hazards=hazards,
            sprites_checked=sprites_checked,
            checks_executed=checks_executed,
            checks_skipped=checks_skipped,
        )
    except AuditAbort as exc:
        return _blocked_envelope(
            "check", exc,
            file_label=file_label,
            input_sha256=input_sha256,
            input_bytes=len(raw_bytes),
            resolved_baseline=resolved_baseline,
            profile=profile,
            mode=mode,
            min_size_px=float(min_size) if min_size is not None else 16.0,
            embed_context=embed_context,
        )


def audit_svg_file(
    file_path: str,
    *,
    workspace_root: Optional[str] = None,
    max_bytes: int = MAX_INPUT_BYTES,
    **kwargs: Any,
) -> Dict[str, Any]:
    """Validate path containment, extension, and read bounded bytes before auditing."""
    try:
        resolved = resolve_contained_path(file_path, workspace_root, must_exist=True, expect_file=True)
        check_extension_allowed(resolved, allowed_exts={".svg"})
        raw = read_bounded_bytes(resolved, max_bytes)
    except AuditAbort as exc:
        return _blocked_envelope(
            "check", exc,
            file_label=file_path,
            resolved_baseline=resolve_baseline(kwargs.get("baseline", "auto"), kwargs.get("profile", "p1")),
            profile=kwargs.get("profile", "p1"),
            mode=kwargs.get("mode", "audit"),
            min_size_px=float(kwargs["min_size"]) if kwargs.get("min_size") is not None else 16.0,
            embed_context=kwargs.get("embed_context", "unknown"),
        )
    return audit_svg_bytes(
        raw,
        file_label=resolved,
        workspace_root=workspace_root,
        max_bytes=max_bytes,
        **kwargs,
    )


def outline_svg(
    raw_bytes: bytes,
    file_label: str = "<stdin>",
    *,
    workspace_root: Optional[str] = None,
    allow_w3c_doctype_strip: bool = False,
    max_bytes: int = MAX_INPUT_BYTES,
    timeout_ms: int = PARSE_TIMEOUT_MS,
) -> Dict[str, Any]:
    """Return compact AST element outline after enforcing INP-01 and SAFE-01/02/05/07 security checks."""
    deadline = time.monotonic() + (max(100, timeout_ms) / 1000.0)
    input_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    try:
        parsed = parse_svg_bytes(
            raw_bytes, file_label,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip,
            max_bytes=max_bytes,
            deadline=deadline,
        )
        _check_viewport_and_filter_bounds(parsed, file_label)
        findings: List[Dict[str, Any]] = []
        hazards: List[Dict[str, Any]] = []
        sprites_checked: List[Dict[str, Any]] = []
        allow_sprites = workspace_root is not None
        doc_stats = _scan_doc_security_hazards(
            parsed, file_label, hazards, findings,
            mode="audit", allow_workspace_sprite=allow_sprites,
        )
        expanded, max_ref_depth, unexpanded_only, cycle_chain, _doc_map = _resolve_sprite_graph_and_dp(
            parsed,
            root_file_key=file_label,
            workspace_root=workspace_root,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip,
            unexpanded_ast_on_cycle=False,
            deadline=deadline,
            findings=findings,
            hazards=hazards,
            sprites_checked=sprites_checked,
        )

        outline_nodes: List[Dict[str, Any]] = []
        depth_map: Dict[int, int] = {}
        for n in parsed.nodes:
            d = 0 if n.parent is None else depth_map.get(n.parent, 0) + 1
            depth_map[n.node_id] = d
            outline_nodes.append({
                "node_id": n.node_id,
                "tag": n.raw_tag,
                "depth": d,
                "id": n.xml_id or None,
                "class": n.local_attrs.get("class") or None,
                "line": n.line,
                "column": n.column,
                "children_count": len(n.children),
                "has_text": any(t.strip() for t in n.text_parts),
                "attr_names": sorted(n.local_attrs.keys()),
            })
        root = parsed.nodes[parsed.root_idx]
        vb = parse_viewbox(root.local_attrs.get("viewbox"))
        tf_depth = _compute_transform_max_depth(parsed)
        has_hz = len(hazards) > 0
        status = "HAZARD_DETECTED" if has_hz else "OK"
        verdict = "HAZARD_DETECTED" if has_hz else "CLEAN"
        exit_code = EXIT_FINDINGS if has_hz else EXIT_OK
        outcome = "FAILED_VERIFICATION" if has_hz else "VERIFIED_WITH_CAPABILITY_GAPS"
        quarantine_req = bool(hazards or doc_stats["has_benign_smil"] or doc_stats["has_unsafe_cdata"])
        env = build_base_envelope(
            "outline",
            status=status,
            error_code=None,
            exit_code=exit_code,
            resolved_baseline="modern",
            asset_audit_verdict=verdict,
            outcome_state=outcome,
            preview_quarantine_required=quarantine_req,
            file_label=file_label,
            input_sha256=parsed.input_sha256,
            dtd_stripped=parsed.dtd_stripped,
            encoding={"detected": parsed.encoding, "bytes": len(raw_bytes)},
            ast_summary={
                "ast_elements": len(parsed.nodes),
                "expanded_elements_estimate": expanded,
                "max_ref_depth": max_ref_depth,
                "defined_ids_count": len(parsed.id_map),
                "defined_ids": sorted(parsed.id_map.keys()),
                "duplicate_id_count": len(parsed.duplicate_ids),
                "transform_max_depth": tf_depth,
                "editor_namespaces": parsed.editor_namespaces,
                "raster_images_count": doc_stats["raster_data_count"],
                "raster_data_bytes": doc_stats["raster_data_bytes"],
                "doctype_virtually_stripped": parsed.dtd_stripped,
                "viewBox": list(vb) if vb is not None else None,
                "width": root.local_attrs.get("width"),
                "height": root.local_attrs.get("height"),
                "preview_quarantine_required": quarantine_req,
                "input_bytes": len(raw_bytes),
            },
            unexpanded_ast_only=unexpanded_only,
            cycle_chain=cycle_chain,
            findings=findings,
            hazards=hazards,
            sprites_checked=sprites_checked,
            checks_executed=["INP-01", "SAFE-01", "SAFE-02", "SAFE-05", "SAFE-07", "OUTLINE"],
        )
        env["hazards_count"] = len(hazards)
        env["outline"] = outline_nodes
        return env
    except AuditAbort as exc:
        env = _blocked_envelope(
            "outline", exc, file_label=file_label, input_sha256=input_sha256, input_bytes=len(raw_bytes),
        )
        env["hazards_count"] = 0
        return env


def _canonical_node_signature(node: ASTNode) -> Dict[str, Any]:
    content_order: List[Any] = []
    for kind_part, payload_part in node.content_parts:
        if kind_part == "child":
            content_order.append("child")
        elif kind_part == "text":
            stripped = payload_part.strip()
            if stripped:
                if content_order and isinstance(content_order[-1], tuple) and content_order[-1][0] == "text":
                    content_order[-1] = ("text", content_order[-1][1] + stripped)
                else:
                    content_order.append(("text", stripped))
    return {
        "tag": node.raw_tag,
        "ns": node.ns,
        "id": node.xml_id or None,
        "attrs": {k: v for k, v in sorted(node.local_attrs.items())},
        "text": "".join(node.non_cdata_text_parts).strip(),
        "cdata": [c[0] for c in node.cdata_parts],
        "content_order": content_order,
    }


def _node_key(node: ASTNode, sibling_ordinal: int) -> str:
    if node.xml_id:
        return f"id:{node.xml_id}"
    return f"pos:{node.tag}[{sibling_ordinal}]"


def _flatten_keyed_tree(parsed: ParsedSVG) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}

    def _walk(nid: int, path_prefix: str, key: str) -> None:
        node = parsed.nodes[nid]
        full_path = f"{path_prefix}/{key}" if path_prefix else key
        out[full_path] = _canonical_node_signature(node)
        seen_tags: Dict[str, int] = {}
        seen_child_keys: Dict[str, int] = {}
        for cid in node.children:
            cnode = parsed.nodes[cid]
            ord_i = seen_tags.get(cnode.tag, 0)
            seen_tags[cnode.tag] = ord_i + 1
            base_k = _node_key(cnode, ord_i)
            occ = seen_child_keys.get(base_k, 0) + 1
            seen_child_keys[base_k] = occ
            unique_k = base_k if occ == 1 else f"{base_k}#{occ}"
            _walk(cid, full_path, unique_k)

    root_node = parsed.nodes[parsed.root_idx]
    _walk(parsed.root_idx, "", _node_key(root_node, 0))
    return out


def diff_svgs(
    baseline_bytes: bytes,
    candidate_bytes: bytes,
    baseline_label: str = "baseline.svg",
    candidate_label: str = "candidate.svg",
    *,
    change_set_targets: Optional[Sequence[str]] = None,
    allow_w3c_doctype_strip: bool = False,
    max_bytes: int = MAX_INPUT_BYTES,
    timeout_ms: int = PARSE_TIMEOUT_MS,
) -> Dict[str, Any]:
    """Compare baseline and candidate SVGs structurally (AST, text, CDATA, PIs, comments) plus line diff."""
    deadline = time.monotonic() + (max(100, timeout_ms) / 1000.0)
    b_sha = hashlib.sha256(baseline_bytes).hexdigest()
    c_sha = hashlib.sha256(candidate_bytes).hexdigest()
    try:
        base_p = parse_svg_bytes(
            baseline_bytes, baseline_label,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip, max_bytes=max_bytes, deadline=deadline,
        )
        cand_p = parse_svg_bytes(
            candidate_bytes, candidate_label,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip, max_bytes=max_bytes, deadline=deadline,
        )
    except AuditAbort as exc:
        return _blocked_envelope(
            "diff", exc, file_label=candidate_label, input_sha256=c_sha, input_bytes=len(candidate_bytes),
        )

    base_audit_res = audit_svg_bytes(
        baseline_bytes, baseline_label,
        allow_w3c_doctype_strip=allow_w3c_doctype_strip, max_bytes=max_bytes, timeout_ms=timeout_ms,
    )
    cand_audit_res = audit_svg_bytes(
        candidate_bytes, candidate_label,
        allow_w3c_doctype_strip=allow_w3c_doctype_strip, max_bytes=max_bytes, timeout_ms=timeout_ms,
    )

    base_map = _flatten_keyed_tree(base_p)
    cand_map = _flatten_keyed_tree(cand_p)
    all_keys = sorted(set(base_map.keys()) | set(cand_map.keys()))
    mutations: List[Dict[str, Any]] = []
    out_of_scope: List[Dict[str, Any]] = []
    allowed_tokens: List[str] = []
    for raw_tok in (change_set_targets or ()):
        for part in raw_tok.split(","):
            s = part.strip()
            if s:
                allowed_tokens.append(s)
    allowed_set = set(allowed_tokens)

    def _is_in_scope(key_path: str, node_id: Optional[str]) -> bool:
        if not allowed_set:
            return True
        if node_id and node_id in allowed_set:
            return True
        for t in allowed_set:
            if f"id:{t}" in key_path or key_path == t:
                return True
        return False

    for k in all_keys:
        bv = base_map.get(k)
        cv = cand_map.get(k)
        if bv == cv:
            continue
        nid = (cv or bv or {}).get("id")
        if bv is None:
            rec: Dict[str, Any] = {"type": "added", "path": k, "id": nid, "candidate": cv}
        elif cv is None:
            rec = {"type": "removed", "path": k, "id": nid, "baseline": bv}
        else:
            changed_attrs = sorted(
                ak for ak in set(bv["attrs"].keys()) | set(cv["attrs"].keys())
                if bv["attrs"].get(ak) != cv["attrs"].get(ak)
            )
            text_changed = (
                bv["text"] != cv["text"]
                or bv.get("content_order") != cv.get("content_order")
            )
            cdata_changed = bv["cdata"] != cv["cdata"]
            rec = {
                "type": "modified",
                "path": k,
                "id": nid,
                "changed_attrs": changed_attrs,
                "text_changed": text_changed,
                "cdata_changed": cdata_changed,
            }
        mutations.append(rec)
        if allowed_set and not _is_in_scope(k, nid):
            out_of_scope.append(rec)

    base_comments = [c[0] for c in base_p.comments]
    cand_comments = [c[0] for c in cand_p.comments]
    comments_changed = base_comments != cand_comments
    if comments_changed:
        rec = {"type": "comments_changed", "path": "#comments", "id": None}
        mutations.append(rec)
        if allowed_set:
            out_of_scope.append(rec)

    base_pis = [(t, d) for t, d, _, _ in base_p.processing_instructions]
    cand_pis = [(t, d) for t, d, _, _ in cand_p.processing_instructions]
    pis_changed = base_pis != cand_pis
    if pis_changed:
        rec = {"type": "pi_changed", "path": "#processing-instructions", "id": None}
        mutations.append(rec)
        if allowed_set:
            out_of_scope.append(rec)

    line_diff = list(difflib.unified_diff(
        base_p.text.splitlines(),
        cand_p.text.splitlines(),
        fromfile=baseline_label,
        tofile=candidate_label,
        lineterm="",
    ))
    changed_lines_list = [
        ln for ln in line_diff
        if (ln.startswith("+") or ln.startswith("-")) and not ln.startswith("+++") and not ln.startswith("---")
    ]
    changed_lines = len(changed_lines_list)
    ast_identical = len(mutations) == 0
    identical_bytes = b_sha == c_sha

    findings: List[Dict[str, Any]] = []
    if out_of_scope:
        for i, m in enumerate(out_of_scope, 1):
            findings.append(make_finding(
                f"DIFF-{i:03d}", "Blocking", 1, "PRES-02", "OUT_OF_SCOPE_MUTATION",
                None, m["path"], candidate_label, None, None,
                f"Out-of-scope mutation ({m['type']}) detected outside authorized change set.",
            ))

    status = "DEFECTS_FOUND" if out_of_scope else "OK"
    verdict = "DEFECTS_FOUND" if out_of_scope else "CLEAN"
    exit_code = EXIT_FINDINGS if out_of_scope else EXIT_OK
    env = build_base_envelope(
        "diff",
        status=status,
        error_code=None,
        exit_code=exit_code,
        resolved_baseline="modern",
        asset_audit_verdict=verdict,
        outcome_state="FAILED_VERIFICATION" if out_of_scope else "VERIFIED_WITH_CAPABILITY_GAPS",
        file_label=candidate_label,
        input_sha256=c_sha,
        encoding={"detected": cand_p.encoding, "bytes": len(candidate_bytes)},
        findings=findings,
        checks_executed=["DIFF-AST", "DIFF-TEXT", "DIFF-CDATA", "DIFF-PI", "DIFF-COMMENTS", "DIFF-LINES"],
        checks_skipped=["VIS-01 (visual pixel diff requires optional isolated renderer)"],
    )
    env.update({
        "diff_mode": "structural-ast-and-line-diff",
        "scope_covers": [
            "ast_elements", "attributes", "ids", "tree_order",
            "text_nodes", "comments", "whitespace", "attribute_formatting", "editor_namespaces",
        ],
        "scope_excludes": ["visual_rendered_appearance"],
        "baseline_file": baseline_label,
        "candidate_file": candidate_label,
        "baseline_sha256": b_sha,
        "candidate_sha256": c_sha,
        "baseline_elements": len(base_p.nodes),
        "candidate_elements": len(cand_p.nodes),
        "baseline_audit_status": base_audit_res.get("status"),
        "candidate_audit_status": cand_audit_res.get("status"),
        "identical_bytes": identical_bytes,
        "ast_identical": ast_identical,
        "comments_changed": comments_changed,
        "processing_instructions_changed": pis_changed,
        "mutations": mutations,
        "out_of_scope_mutations": out_of_scope,
        "changed_line_count": changed_lines,
        "changed_lines": changed_lines_list[:200],
        "line_diff_preview": line_diff[:80],
    })
    return env


def _decode_manifest_inline_bytes(val: Any, label: str, max_bytes: int = MAX_INPUT_BYTES) -> bytes:
    if isinstance(val, (bytes, bytearray)):
        if len(val) > max_bytes:
            raise AuditAbort("RESOURCE_LIMIT_EXCEEDED", f"Manifest payload '{label}' exceeds {max_bytes} bytes.", target=label)
        return bytes(val)
    if isinstance(val, str):
        if len(val) > max_bytes:
            raise AuditAbort("RESOURCE_LIMIT_EXCEEDED", f"Manifest payload '{label}' exceeds {max_bytes} bytes.", target=label)
        encoded = val.encode("utf-8")
        if len(encoded) > max_bytes:
            raise AuditAbort("RESOURCE_LIMIT_EXCEEDED", f"Manifest payload '{label}' exceeds {max_bytes} bytes.", target=label)
        return encoded
    raise AuditAbort("TYPE_MISMATCH", f"Manifest item '{label}' has invalid candidate_bytes type.", target=label)


def batch_check_items(
    file_paths: Sequence[Any],
    *,
    workspace_root: Optional[str] = None,
    profile: str = "p1",
    baseline: str = "auto",
    mode: str = "batch",
    embed_context: str = "unknown",
    allow_w3c_doctype_strip: bool = False,
) -> Dict[str, Any]:
    """Audit a bounded batch of SVGs (<=100 files, <=25 MiB) for individual and cross-file defects."""
    if len(file_paths) > MAX_BATCH_FILES:
        exc = AuditAbort(
            "RESOURCE_LIMIT_EXCEEDED",
            f"Batch file count ({len(file_paths)}) exceeds ceiling of {MAX_BATCH_FILES}.",
        )
        return _blocked_envelope("batch-check", exc, profile=profile, mode=mode, embed_context=embed_context)

    total_bytes = 0
    items: List[Dict[str, Any]] = []
    all_ids: Dict[str, List[str]] = {}
    viewboxes: Set[str] = set()
    stroke_widths: Set[str] = set()
    batch_findings: List[Dict[str, Any]] = []
    batch_hazards: List[Dict[str, Any]] = []

    for entry in file_paths:
        if isinstance(entry, dict):
            kind = str(entry.get("kind", "svg")).strip().lower()
            explicit_target = entry.get("target_rel_path") or entry.get("target_path")
            target_label = str(explicit_target or entry.get("item_id") or "<manifest-item>")
            if kind != "svg":
                continue
            try:
                if "candidate_bytes" in entry and entry["candidate_bytes"] is not None:
                    if explicit_target:
                        check_extension_allowed(target_label, allowed_exts={".svg"})
                    raw = _decode_manifest_inline_bytes(entry["candidate_bytes"], target_label, MAX_INPUT_BYTES)
                    resolved = target_label
                elif entry.get("candidate_path"):
                    cp = str(entry["candidate_path"])
                    resolved = resolve_contained_path(cp, workspace_root, must_exist=True, expect_file=True)
                    check_extension_allowed(resolved, allowed_exts={".svg"})
                    raw = read_bounded_bytes(resolved, MAX_INPUT_BYTES)
                else:
                    raise AuditAbort("TYPE_MISMATCH", f"Manifest item '{target_label}' missing candidate_bytes/candidate_path.", target=target_label)
            except AuditAbort as exc:
                return _blocked_envelope("batch-check", exc, file_label=target_label, profile=profile, mode=mode, embed_context=embed_context)
        else:
            fp = str(entry)
            try:
                resolved = resolve_contained_path(fp, workspace_root, must_exist=True, expect_file=True)
                check_extension_allowed(resolved, allowed_exts={".svg"})
                raw = read_bounded_bytes(resolved, MAX_INPUT_BYTES)
            except AuditAbort as exc:
                return _blocked_envelope("batch-check", exc, file_label=fp, profile=profile, mode=mode, embed_context=embed_context)

        total_bytes += len(raw)
        if total_bytes > MAX_BATCH_TOTAL_BYTES:
            exc = AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Cumulative batch size exceeds ceiling of {MAX_BATCH_TOTAL_BYTES} bytes.",
                file_label=resolved,
            )
            return _blocked_envelope("batch-check", exc, file_label=resolved, profile=profile, mode=mode, embed_context=embed_context)

        res = audit_svg_bytes(
            raw, file_label=resolved, workspace_root=workspace_root,
            profile=profile, baseline=baseline, mode=mode,
            embed_context=embed_context, allow_w3c_doctype_strip=allow_w3c_doctype_strip,
        )
        items.append({
            "file": resolved,
            "sha256": res.get("input_sha256"),
            "bytes": len(raw),
            "status": res.get("status"),
            "verdict": res.get("asset_audit_verdict"),
            "exit_code": res.get("exit_code"),
            "finding_count": len(res.get("findings", [])),
            "hazard_count": len(res.get("hazards", [])),
        })
        batch_hazards.extend(res.get("hazards", []))
        batch_findings.extend(res.get("findings", []))

        try:
            p = parse_svg_bytes(raw, resolved, allow_w3c_doctype_strip=allow_w3c_doctype_strip)
            for xml_id in p.id_map:
                all_ids.setdefault(xml_id, []).append(os.path.basename(resolved))
            root = p.nodes[p.root_idx]
            if vb := root.local_attrs.get("viewbox"):
                viewboxes.add(vb.strip())
            for n in p.nodes:
                if sw := n.local_attrs.get("stroke-width"):
                    stroke_widths.add(sw.strip())
        except AuditAbort:
            pass

    collisions = [
        {"id": k, "files": sorted(set(v))}
        for k, v in sorted(all_ids.items())
        if len(set(v)) > 1
    ]
    for i, col in enumerate(collisions, 1):
        batch_findings.append(make_finding(
            f"BCOL-{i:03d}", "Advisory", 1, "ENG-03", "CROSS_FILE_ID_COLLISION",
            None, f"#{col['id']}", ", ".join(col["files"]), None, None,
            f"ID '{col['id']}' appears across multiple files: {', '.join(col['files'])}.",
        ))

    if len(viewboxes) > 1:
        batch_findings.append(make_finding(
            "BSET-VB", "Advisory", 2, "BATCH-STYLE", "INCONSISTENT_VIEWBOX_SET",
            None, "<svg>", "", None, None,
            f"Batch mixes {len(viewboxes)} distinct viewBox values: {sorted(viewboxes)}.",
        ))

    status, verdict, exit_code, outcome_state = _compute_verdict_and_exit(batch_findings, batch_hazards)
    resolved_bl = resolve_baseline(baseline, profile)
    env = build_base_envelope(
        "batch-check",
        status=status,
        error_code=None,
        exit_code=exit_code,
        resolved_baseline=resolved_bl,
        asset_audit_verdict=verdict,
        outcome_state=outcome_state,
        preview_quarantine_required=bool(batch_hazards),
        context={
            "profile": profile,
            "baseline": resolved_bl,
            "mode": mode,
            "min_size_px": 16.0,
            "embed_context": embed_context,
            "workspace_root": workspace_root,
        },
        findings=batch_findings,
        hazards=batch_hazards,
        checks_executed=["BATCH-BOUNDS", "BATCH-ID-COLLISIONS", "BATCH-STYLE-CONTRACT"],
    )
    contract_summary = {
        "distinct_viewboxes": sorted(viewboxes),
        "distinct_stroke_widths": sorted(stroke_widths),
        "consistent_viewbox": len(viewboxes) <= 1,
    }
    env.update({
        "total_bytes": total_bytes,
        "item_count": len(items),
        "items": items,
        "cross_file_id_collisions": collisions,
        "set_style_contract_summary": contract_summary,
    })
    return env


# ---------------------------------------------------------------------------
# CLI Entry Point & Human-Readable Output
# ---------------------------------------------------------------------------
class _ArgParseUsageError(Exception):
    """Internal usage exception to emit clean JSON errors when --json is active."""


class _JsonAwareArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args: Any, json_mode_getter: Optional[Callable[[], bool]] = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._json_mode_getter = json_mode_getter

    def error(self, message: str) -> None:
        if self._json_mode_getter and self._json_mode_getter():
            raise _ArgParseUsageError(message)
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        raise SystemExit(EXIT_USAGE)


def _usage_error_envelope(subcommand: str, message: str) -> Dict[str, Any]:
    return build_base_envelope(
        subcommand,
        status="BLOCKED_PRECONDITION",
        error_code="USAGE_ERROR",
        exit_code=EXIT_USAGE,
        outcome_state="BLOCKED_PRECONDITION",
        findings=[
            make_finding(
                "CLI-USAGE", "Blocking", 1, "INP-01", "USAGE_ERROR", "USAGE_ERROR",
                "<cli>", "<cli>", None, None, message,
            )
        ],
    )


def _format_human(result: Dict[str, Any]) -> str:
    lines = [
        f"[{result.get('tool')} {result.get('subcommand')}] status={result.get('status')} "
        f"verdict={result.get('asset_audit_verdict')} exit={result.get('exit_code')}",
    ]
    if result.get("file"):
        lines.append(f"  file: {result['file']}")
    if result.get("error_code"):
        lines.append(f"  error_code: {result['error_code']}")
    if result.get("hazards"):
        lines.append(f"  hazards ({len(result['hazards'])}):")
        for h in result["hazards"]:
            loc = f":{h['line']}:{h['column']}" if h.get("line") else ""
            lines.append(f"    - [{h['rule_id']}/{h['vector']}] {h['target']}{loc}: {h['message']}")
    if result.get("findings"):
        lines.append(f"  findings ({len(result['findings'])}):")
        for f in result["findings"]:
            loc = f":{f['line']}:{f['column']}" if f.get("line") else ""
            lines.append(f"    - [{f['severity']} {f['rule_id']}/{f['code']}] {f['target']}{loc}: {f['message']}")
    if result.get("subcommand") == "diff":
        lines.append(
            f"  identical_bytes={result.get('identical_bytes')} "
            f"ast_identical={result.get('ast_identical')} "
            f"changed_lines={result.get('changed_line_count')}"
        )
    return "\n".join(lines)


def _emit(result: Dict[str, Any], as_json: bool) -> int:
    if as_json:
        sys.stdout.write(json.dumps(result, indent=2) + "\n")
    else:
        sys.stdout.write(_format_human(result) + "\n")
    return int(result.get("exit_code", EXIT_OK))


def _emit_usage(subcommand: str, message: str, as_json: bool) -> int:
    if as_json:
        return _emit(_usage_error_envelope(subcommand, message), True)
    sys.stderr.write(f"svg_audit.py {subcommand}: error: {message}\n")
    return EXIT_USAGE


def _read_stdin_bounded(max_bytes: int) -> bytes:
    data = sys.stdin.buffer.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise AuditAbort("RESOURCE_LIMIT_EXCEEDED", f"stdin exceeds ceiling of {max_bytes} bytes.")
    return data


def _aggregate_multi_results(subcommand: str, results: List[Dict[str, Any]]) -> Dict[str, Any]:
    codes = [int(r.get("exit_code", EXIT_OK)) for r in results]
    if any(c == EXIT_BLOCKED for c in codes):
        exit_code = EXIT_BLOCKED
        status = "BLOCKED_PRECONDITION"
        outcome = "BLOCKED_PRECONDITION"
    elif any(c == EXIT_FINDINGS for c in codes):
        exit_code = EXIT_FINDINGS
        has_hz = any(r.get("hazards") for r in results)
        has_def = any(any(f.get("severity") in ("Blocking", "Major") for f in r.get("findings", [])) for r in results)
        if has_hz and has_def:
            status = "DEFECTS_AND_HAZARDS"
        elif has_hz:
            status = "HAZARD_DETECTED"
        else:
            status = "DEFECTS_FOUND"
        outcome = "FAILED_VERIFICATION"
    else:
        exit_code = EXIT_OK
        status = "OK"
        outcome = "VERIFIED_WITH_CAPABILITY_GAPS"

    all_findings: List[Dict[str, Any]] = []
    all_hazards: List[Dict[str, Any]] = []
    for r in results:
        all_findings.extend(r.get("findings", []))
        all_hazards.extend(r.get("hazards", []))
    env = build_base_envelope(
        subcommand,
        status=status,
        error_code=next((r.get("error_code") for r in results if r.get("error_code")), None),
        exit_code=exit_code,
        resolved_baseline=results[0].get("resolved_baseline", "modern") if results else "modern",
        asset_audit_verdict=None if exit_code == EXIT_BLOCKED else ("CLEAN" if exit_code == EXIT_OK else status),
        outcome_state=outcome,
        preview_quarantine_required=any(r.get("preview_quarantine_required") for r in results),
        file_label=f"{len(results)} files",
        findings=all_findings,
        hazards=all_hazards,
    )
    env["item_count"] = len(results)
    env["results"] = results
    if subcommand == "outline":
        env["hazards_count"] = len(all_hazards)
    return env


def _build_parser(json_mode_getter: Optional[Callable[[], bool]] = None) -> _JsonAwareArgumentParser:
    p = _JsonAwareArgumentParser(
        prog="svg_audit.py",
        description="Read-only SVG security, structural, and engineering audit utility.",
        json_mode_getter=json_mode_getter,
    )
    sub = p.add_subparsers(dest="subcommand", required=True, parser_class=_JsonAwareArgumentParser)

    def _add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--workspace-root", default=None, help="Enforce path containment inside this root.")
        sp.add_argument("--allow-w3c-doctype-strip", action="store_true",
                        help="Explicitly allow stripping entity-free W3C SVG 1.0/1.1 DOCTYPE headers.")
        sp.add_argument("--max-bytes", type=int, default=MAX_INPUT_BYTES)
        sp.add_argument("--timeout-ms", type=int, default=PARSE_TIMEOUT_MS)
        sp.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")

    sp_check = sub.add_parser("check", help="Run full security and engineering audit.", json_mode_getter=json_mode_getter)
    sp_check.add_argument("files", nargs="*", help="Path(s) to SVG file.")
    sp_check.add_argument("--stdin", action="store_true", help="Read SVG bytes from stdin.")
    sp_check.add_argument("--stdin-name", default="<stdin>", help="Logical label for stdin input.")
    sp_check.add_argument("--profile", choices=VALID_PROFILES, default="p1")
    sp_check.add_argument("--baseline", choices=VALID_BASELINES, default="auto")
    sp_check.add_argument("--mode", choices=VALID_MODES, default="audit")
    sp_check.add_argument("--min-size", type=float, default=None)
    sp_check.add_argument("--embed-context", choices=VALID_EMBED_CONTEXTS, default="unknown")
    sp_check.add_argument("--unexpanded-ast-on-cycle", action="store_true")
    _add_common(sp_check)

    sp_outline = sub.add_parser("outline", help="Print compact AST element outline.", json_mode_getter=json_mode_getter)
    sp_outline.add_argument("files", nargs="*", help="Path(s) to SVG file.")
    sp_outline.add_argument("--stdin", action="store_true")
    sp_outline.add_argument("--stdin-name", default="<stdin>")
    _add_common(sp_outline)

    sp_diff = sub.add_parser("diff", help="Run structural AST, text, comment, and line diff.", json_mode_getter=json_mode_getter)
    sp_diff.add_argument("baseline", help="Path to baseline SVG file.")
    sp_diff.add_argument("candidate", nargs="?", help="Path to candidate SVG file.")
    sp_diff.add_argument("--candidate-stdin", action="store_true")
    sp_diff.add_argument("--stdin-name", default="<candidate-stdin>")
    sp_diff.add_argument("--change-set-targets", nargs="*", default=None,
                         help="Authorized element IDs (comma or space separated) allowed to change.")
    _add_common(sp_diff)

    sp_batch = sub.add_parser("batch-check", help="Audit a bounded batch of SVG files.", json_mode_getter=json_mode_getter)
    sp_batch.add_argument("files", nargs="*", help="SVG file paths.")
    sp_batch.add_argument("--manifest", default=None, help="JSON file containing items[] or list of SVG paths.")
    sp_batch.add_argument("--profile", choices=VALID_PROFILES, default="p1")
    sp_batch.add_argument("--baseline", choices=VALID_BASELINES, default="auto")
    sp_batch.add_argument("--mode", choices=VALID_MODES, default="batch")
    sp_batch.add_argument("--embed-context", choices=VALID_EMBED_CONTEXTS, default="unknown")
    _add_common(sp_batch)

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    wants_json = "--json" in raw_argv
    parser = _build_parser(lambda: wants_json)
    try:
        args = parser.parse_args(raw_argv)
    except _ArgParseUsageError as exc:
        sub_guess = raw_argv[0] if raw_argv and not raw_argv[0].startswith("-") else "cli"
        return _emit(_usage_error_envelope(sub_guess, str(exc)), True)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else EXIT_USAGE
        return EXIT_OK if code == 0 else EXIT_USAGE

    cmd = args.subcommand
    if cmd == "check":
        if args.stdin:
            try:
                raw = _read_stdin_bounded(args.max_bytes)
            except AuditAbort as exc:
                return _emit(_blocked_envelope("check", exc, file_label=args.stdin_name), args.json)
            res = audit_svg_bytes(
                raw, file_label=args.stdin_name, workspace_root=args.workspace_root,
                profile=args.profile, baseline=args.baseline, mode=args.mode,
                min_size=args.min_size, embed_context=args.embed_context,
                allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
                unexpanded_ast_on_cycle=args.unexpanded_ast_on_cycle,
                max_bytes=args.max_bytes, timeout_ms=args.timeout_ms,
            )
            return _emit(res, args.json)
        if not args.files:
            return _emit_usage("check", "Specify at least one SVG file or --stdin.", args.json)
        results = [
            audit_svg_file(
                fp, workspace_root=args.workspace_root,
                profile=args.profile, baseline=args.baseline, mode=args.mode,
                min_size=args.min_size, embed_context=args.embed_context,
                allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
                unexpanded_ast_on_cycle=args.unexpanded_ast_on_cycle,
                max_bytes=args.max_bytes, timeout_ms=args.timeout_ms,
            )
            for fp in args.files
        ]
        if len(results) == 1:
            return _emit(results[0], args.json)
        return _emit(_aggregate_multi_results("check", results), args.json)

    if cmd == "outline":
        if args.stdin:
            try:
                raw = _read_stdin_bounded(args.max_bytes)
            except AuditAbort as exc:
                return _emit(_blocked_envelope("outline", exc, file_label=args.stdin_name), args.json)
            res = outline_svg(
                raw, args.stdin_name,
                workspace_root=args.workspace_root,
                allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
                max_bytes=args.max_bytes, timeout_ms=args.timeout_ms,
            )
            return _emit(res, args.json)
        if not args.files:
            return _emit_usage("outline", "Specify at least one SVG file or --stdin.", args.json)
        results = []
        for fp in args.files:
            try:
                resolved = resolve_contained_path(fp, args.workspace_root, must_exist=True, expect_file=True)
                check_extension_allowed(resolved, allowed_exts={".svg"})
                raw = read_bounded_bytes(resolved, args.max_bytes)
            except AuditAbort as exc:
                env = _blocked_envelope("outline", exc, file_label=fp)
                env["hazards_count"] = 0
                results.append(env)
                continue
            results.append(outline_svg(
                raw, resolved,
                workspace_root=args.workspace_root,
                allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
                max_bytes=args.max_bytes, timeout_ms=args.timeout_ms,
            ))
        if len(results) == 1:
            return _emit(results[0], args.json)
        return _emit(_aggregate_multi_results("outline", results), args.json)

    if cmd == "diff":
        try:
            b_path = resolve_contained_path(args.baseline, args.workspace_root, must_exist=True, expect_file=True)
            check_extension_allowed(b_path, allowed_exts={".svg"})
            b_raw = read_bounded_bytes(b_path, args.max_bytes)
            if args.candidate_stdin:
                c_label = args.stdin_name
                c_raw = _read_stdin_bounded(args.max_bytes)
            elif args.candidate:
                c_label = resolve_contained_path(args.candidate, args.workspace_root, must_exist=True, expect_file=True)
                check_extension_allowed(c_label, allowed_exts={".svg"})
                c_raw = read_bounded_bytes(c_label, args.max_bytes)
            else:
                return _emit_usage("diff", "Specify candidate file or --candidate-stdin.", args.json)
        except AuditAbort as exc:
            return _emit(_blocked_envelope("diff", exc, file_label=args.baseline), args.json)
        res = diff_svgs(
            b_raw, c_raw, b_path, c_label,
            change_set_targets=args.change_set_targets,
            allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
            max_bytes=args.max_bytes, timeout_ms=args.timeout_ms,
        )
        return _emit(res, args.json)

    if cmd == "batch-check":
        batch_entries: List[Any] = list(args.files or [])
        if args.manifest:
            try:
                m_path = resolve_contained_path(args.manifest, args.workspace_root, must_exist=True, expect_file=True)
                m_raw = read_bounded_bytes(m_path, MAX_INPUT_BYTES)
                m_data = json.loads(m_raw.decode("utf-8"))
                if isinstance(m_data, list) and all(isinstance(x, str) for x in m_data):
                    batch_entries.extend(m_data)
                elif isinstance(m_data, dict) and isinstance(m_data.get("items"), list):
                    batch_entries.extend(m_data["items"])
                else:
                    raise AuditAbort("TYPE_MISMATCH", "Batch manifest must be a JSON object with 'items' array or JSON array of file paths.")
            except (AuditAbort, json.JSONDecodeError, UnicodeDecodeError) as exc:
                err = exc if isinstance(exc, AuditAbort) else AuditAbort("TYPE_MISMATCH", f"Invalid manifest JSON: {exc}")
                return _emit(_blocked_envelope("batch-check", err, file_label=args.manifest), args.json)
        if not batch_entries:
            return _emit_usage("batch-check", "Specify at least one SVG file or --manifest.", args.json)
        res = batch_check_items(
            batch_entries, workspace_root=args.workspace_root,
            profile=args.profile, baseline=args.baseline, mode=args.mode,
            embed_context=args.embed_context,
            allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
        )
        return _emit(res, args.json)

    return _emit_usage(str(cmd or "cli"), f"Unsupported subcommand '{cmd}'.", args.json)


if __name__ == "__main__":
    raise SystemExit(main())
