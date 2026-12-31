#!/usr/bin/env python3
"""Isolated, ephemeral SVG preview sanitization utility.

Creates a sanitized temporary preview copy inside an OS temporary directory
strictly disjoint from the workspace root. Never modifies the source SVG.
Stdlib-only, offline, zero third-party dependencies.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple
from xml.sax.saxutils import escape as xml_escape, quoteattr as xml_quoteattr

# Import shared internal helpers from sibling svg_audit.py (no 4th module)
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import svg_audit  # noqa: E402

TOOL_NAME = "svg_preview_sanitize"
PREVIEW_SENTINEL = ".iconography_preview_sentinel.json"

# Conservative SVG element allowlist for safe static preview rendering
ALLOWED_SVG_ELEMENTS: frozenset[str] = frozenset({
    "svg", "g", "defs", "symbol", "use", "switch",
    "title", "desc",
    "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "text", "tspan", "textpath",
    "lineargradient", "radialgradient", "stop",
    "pattern", "clippath", "mask", "marker",
    "image", "style",
    "filter", "feblend", "fecolormatrix", "fecomponenttransfer", "fecomposite",
    "feconvolvematrix", "fediffuselighting", "fedisplacementmap", "fedropshadow",
    "feflood", "fefunca", "fefuncb", "fefuncg", "fefuncr", "fegaussianblur",
    "feimage", "femerge", "femergenode", "femorphology", "feoffset",
    "fepointlight", "fespecularlighting", "fespotlight", "fetile", "feturbulence",
    "fedistantlight",
})

# Attributes dropped unconditionally during sanitization
STRIPPED_ATTR_NAMES: frozenset[str] = frozenset({
    "formaction", "srcdoc", "action", "ping", "cursor", "codebase", "archive",
    "src", "poster", "longdesc", "background",
    "xlink:actuate", "xlink:role", "xlink:arcrole", "xlink:show", "xlink:type",
})

ALLOWED_HREF_ELEMENTS: frozenset[str] = frozenset({
    "use", "image", "feimage", "pattern", "lineargradient", "radialgradient",
    "textpath", "filter",
})


def _norm_abs(path: str) -> str:
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def _paths_overlap(a: str, b: str) -> bool:
    """Return True if path `a` is equal to, inside, or an ancestor of path `b`."""
    na = _norm_abs(a)
    nb = _norm_abs(b)
    return svg_audit.is_within_root(na, nb) or svg_audit.is_within_root(nb, na)


def _slug_from_label(source_label: str) -> str:
    base = os.path.basename(source_label or "preview")
    stem = os.path.splitext(base)[0]
    slug = re.sub(r"[^A-Za-z0-9_-]", "-", stem).strip("-_")
    slug = slug[:32] or "preview"
    if slug.split(".", 1)[0].upper() in svg_audit.WIN_RESERVED_NAMES:
        slug = f"svg-{slug}"[:32]
    return slug


def _validate_ephemeral_out_dir(
    out_dir: Optional[str],
    workspace_root: Optional[str],
) -> Tuple[str, bool]:
    """Validate or allocate a safe OS temp directory strictly disjoint from workspace.

    Returns (abs_dir_path, created_by_us).
    """
    sys_tmp_raw = tempfile.gettempdir()
    sys_tmp_real = _norm_abs(sys_tmp_raw)

    if out_dir is None:
        created = tempfile.mkdtemp(prefix="iconography-preview-")
        if workspace_root and _paths_overlap(created, workspace_root):
            shutil.rmtree(created, ignore_errors=True)
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                "System temp directory overlaps the workspace root; cannot isolate preview.",
                target=created,
            )
        return created, True

    svg_audit.validate_lexical_path(out_dir)
    abs_out = os.path.normpath(os.path.abspath(out_dir))
    # Inspect leaf and ancestors for symlinks/junctions BEFORE realpath() canonicalization
    if svg_audit.is_reparse_or_symlink(abs_out):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Preview output directory must not be a symlink or reparse point: '{out_dir}'.",
            target=out_dir,
        )
    svg_audit.check_ancestors_no_reparse(abs_out, stop_at=sys_tmp_raw)

    norm_out = _norm_abs(abs_out)

    # Check workspace overlap -> PATH_VIOLATION
    if workspace_root and _paths_overlap(abs_out, workspace_root):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Preview output directory '{out_dir}' overlaps workspace root '{workspace_root}'.",
            target=out_dir,
        )

    # Must be a strict subdirectory inside OS temp (never sys_tmp itself, never outside sys_tmp)
    if norm_out == sys_tmp_real or not svg_audit.is_within_root(norm_out, sys_tmp_real):
        raise svg_audit.AuditAbort(
            "PREVIEW_BLOCKED_UNSAFE",
            f"Preview output directory must be a dedicated subdirectory inside OS temp '{sys_tmp_raw}'.",
            target=out_dir,
        )

    created_by_us = False
    if not os.path.exists(abs_out):
        os.makedirs(abs_out, mode=0o700, exist_ok=True)
        created_by_us = True
    elif not os.path.isdir(abs_out):
        raise svg_audit.AuditAbort(
            "PREVIEW_BLOCKED_UNSAFE",
            f"Preview output path '{out_dir}' exists and is not a directory.",
            target=out_dir,
        )
    return abs_out, created_by_us


def _sanitize_css_value(prop: str, val: str, stripped_vectors: Set[str]) -> Optional[str]:
    """Return sanitized CSS declaration value or None if it must be dropped."""
    p = prop.lower().strip()
    if p in ("cursor", "behavior", "-moz-binding", "list-style-image", "background-image", "background"):
        if "url(" in val.lower() or p in ("cursor", "behavior", "-moz-binding"):
            stripped_vectors.add(f"css-{p}")
            return None

    cleaned = svg_audit.strip_css_comments_iterative(val)
    if cleaned != val:
        stripped_vectors.add("css-comments")
    decoded, had_escape = svg_audit.decode_css_escapes(cleaned)
    if had_escape:
        stripped_vectors.add("css-escapes")
        return None

    low = decoded.lower()
    if any(tok in low for tok in ("expression(", "javascript:", "vbscript:", "image-set(", "-webkit-image-set(")):
        stripped_vectors.add("css-active-func")
        return None

    urls_found, had_unclosed_url = svg_audit.extract_css_urls_with_status(decoded)
    if had_unclosed_url:
        stripped_vectors.add("css-unclosed-url")
        return None

    for raw_url in urls_found:
        kind, _detail = svg_audit.classify_uri(
            raw_url,
            allow_same_doc_fragment=True,
            allow_raster_data_uri=False,
            allow_workspace_sprite=False,
        )
        if kind != "fragment":
            stripped_vectors.add("css-external-url")
            return None

    return decoded.strip() if decoded.strip() else None


def _strip_unsafe_css_at_rules(raw_css: str, stripped_vectors: Set[str]) -> str:
    """Strip CSS @import, @namespace, and @font-face rules with quote, escape, and paren tracking."""
    out: List[str] = []
    i = 0
    n = len(raw_css)
    while i < n:
        ch = raw_css[i]
        if ch == "@":
            rest_low = raw_css[i:].lower()
            matched_label: Optional[str] = None
            for kw, label in (
                ("@import", "css-import"),
                ("@namespace", "css-namespace"),
                ("@font-face", "css-font-face"),
            ):
                if rest_low.startswith(kw) and (
                    len(rest_low) == len(kw) or not (rest_low[len(kw)].isalnum() or rest_low[len(kw)] in ("-", "_"))
                ):
                    matched_label = label
                    break
            if matched_label is not None:
                stripped_vectors.add(matched_label)
                j = i + 1
                in_quote: Optional[str] = None
                paren_depth = 0
                brace_depth = 0
                saw_block = False
                while j < n:
                    c = raw_css[j]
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
                        elif c == ")" and paren_depth > 0:
                            paren_depth -= 1
                        elif c == "{" and paren_depth == 0:
                            brace_depth += 1
                            saw_block = True
                        elif c == "}" and paren_depth == 0:
                            if brace_depth > 0:
                                brace_depth -= 1
                            if saw_block and brace_depth == 0:
                                j += 1
                                break
                        elif c == ";" and paren_depth == 0 and brace_depth == 0:
                            j += 1
                            break
                    j += 1
                i = j
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _escape_style_text(css_text: str) -> str:
    """Escape XML special tokens in <style> without corrupting CSS '>' child combinators."""
    return css_text.replace("&", "&amp;").replace("<", "&lt;").replace("]]>", "]]&gt;")


def _sanitize_style_block(raw_css: str, stripped_vectors: Set[str]) -> str:
    """Sanitize a <style> block by stripping comments, escapes, at-rules, and unsafe declarations."""
    cleaned = svg_audit.strip_css_comments_iterative(raw_css)
    if cleaned != raw_css:
        stripped_vectors.add("css-comments")

    decoded, had_escape = svg_audit.decode_css_escapes(cleaned)
    if had_escape:
        stripped_vectors.add("css-escapes")
        cleaned = decoded

    cleaned = _strip_unsafe_css_at_rules(cleaned, stripped_vectors)

    safe_rules: List[str] = []
    rule_blocks, had_unclosed_block = svg_audit._iter_css_rule_blocks(cleaned)
    if had_unclosed_block:
        stripped_vectors.add("css-unclosed-rule")
    for selector_raw, body_raw in rule_blocks:
        if not selector_raw or "<" in selector_raw or not re.match(r"^[A-Za-z0-9_#.\s>+~*,:\[\]=\"'\-()]+$", selector_raw):
            stripped_vectors.add("css-unsafe-selector")
            continue
        decls = svg_audit.parse_css_declarations(body_raw)
        kept: List[str] = []
        for prop, val in decls.items():
            sval = _sanitize_css_value(prop, val, stripped_vectors)
            if sval is not None:
                kept.append(f"{prop}: {sval}")
        if kept:
            safe_rules.append(f"{selector_raw} {{ {'; '.join(kept)}; }}")
    return "\n".join(safe_rules)


def _serialize_sanitized_svg(
    parsed: svg_audit.ParsedSVG,
) -> Tuple[str, List[str], int]:
    """Emit a strictly sanitized standalone SVG XML string from a parsed AST.

    Returns (xml_text, sorted_stripped_vectors, preserved_raster_count).
    """
    stripped_vectors: Set[str] = set()
    preserved_rasters = 0
    needs_xlink_ns = False

    if parsed.comments:
        stripped_vectors.add("xml-comments")
    if parsed.processing_instructions:
        stripped_vectors.add("processing-instructions")
    if parsed.has_cdata:
        stripped_vectors.add("cdata-sections")
    if parsed.editor_namespaces:
        stripped_vectors.add("vendor-namespaces")
    if parsed.dtd_stripped:
        stripped_vectors.add("w3c-doctype")

    def _emit_node(node_id: int, is_root: bool = False) -> Optional[str]:
        nonlocal preserved_rasters, needs_xlink_ns
        node = parsed.nodes[node_id]
        tag = node.tag

        if node.ns and node.ns not in (svg_audit.SVG_NS, svg_audit.XLINK_NS, svg_audit.XML_NS, svg_audit.XMLNS_NS):
            stripped_vectors.add("foreign-namespace-element")
            return None

        if tag in svg_audit.DANGEROUS_ELEMENTS:
            stripped_vectors.add(f"element-{tag}")
            return None
        if tag in svg_audit.SMIL_ELEMENTS:
            stripped_vectors.add(f"smil-{tag}")
            return None
        if tag not in ALLOWED_SVG_ELEMENTS:
            stripped_vectors.add(f"disallowed-element-{tag}")
            return None

        out_attrs: List[Tuple[str, str]] = []
        if is_root:
            out_attrs.append(("xmlns", svg_audit.SVG_NS))

        seen_href_val: Optional[str] = None
        for raw_k, raw_v in node.attrs.items():
            a_ns, a_local = svg_audit._split_expat_name(raw_k)
            a_prefix = svg_audit._extract_attr_prefix(raw_k)
            al = a_local.lower()

            if al.startswith("on") and len(al) > 2:
                stripped_vectors.add("event-handler")
                continue
            if al in STRIPPED_ATTR_NAMES or (a_prefix and f"{a_prefix}:{al}" in STRIPPED_ATTR_NAMES):
                stripped_vectors.add(f"attr-{al}")
                continue
            if a_ns and a_ns not in (svg_audit.XLINK_NS, svg_audit.XML_NS):
                stripped_vectors.add("vendor-attr")
                continue

            if al == "href" and a_ns in ("", svg_audit.XLINK_NS):
                if tag not in ALLOWED_HREF_ELEMENTS:
                    stripped_vectors.add(f"href-on-{tag}")
                    continue
                allow_raster = tag in ("image", "feimage")
                kind, _detail = svg_audit.classify_uri(
                    raw_v,
                    allow_same_doc_fragment=True,
                    allow_raster_data_uri=allow_raster,
                    allow_workspace_sprite=False,
                )
                if kind == "fragment":
                    pass
                elif kind == "data-raster" and allow_raster:
                    pass
                else:
                    stripped_vectors.add("external-or-unsafe-href")
                    continue

                if seen_href_val is not None:
                    if raw_v != seen_href_val:
                        raise svg_audit.AuditAbort(
                            "PREVIEW_BLOCKED_UNSAFE",
                            f"Conflicting href and xlink:href on <{node.raw_tag}>.",
                            line=node.line,
                            column=node.column,
                            target=node.xml_id or node.raw_tag,
                        )
                    continue
                seen_href_val = raw_v
                if kind == "data-raster" and allow_raster:
                    preserved_rasters += 1
                needs_xlink_ns = True
                out_attrs.append(("xlink:href", raw_v))
                continue

            if a_ns == svg_audit.XLINK_NS:
                if al == "title":
                    needs_xlink_ns = True
                    out_attrs.append(("xlink:title", raw_v))
                else:
                    stripped_vectors.add(f"xlink-{al}")
                continue

            if a_ns == svg_audit.XML_NS:
                if al in ("space", "lang"):
                    out_attrs.append((f"xml:{a_local}", raw_v))
                else:
                    stripped_vectors.add(f"xml-{al}")
                continue

            if al == "style":
                decls = svg_audit.parse_css_declarations(raw_v)
                kept: List[str] = []
                for dp, dv in decls.items():
                    sv = _sanitize_css_value(dp, dv, stripped_vectors)
                    if sv is not None:
                        kept.append(f"{dp}: {sv}")
                if kept:
                    out_attrs.append(("style", "; ".join(kept)))
                continue

            if al in svg_audit.CSS_URL_PRESENTATION_ATTRS:
                sv = _sanitize_css_value(al, raw_v, stripped_vectors)
                if sv is None:
                    continue
                out_attrs.append((a_local, sv))
                continue

            out_attrs.append((a_local, raw_v))

        # Special handling for <style>: strip CDATA and emit strictly sanitized CSS keeping '>'
        if tag == "style":
            raw_css = "".join(node.text_parts)
            safe_css = _sanitize_style_block(raw_css, stripped_vectors)
            if not safe_css.strip():
                return None
            attr_str = "".join(f" {k}={xml_quoteattr(v)}" for k, v in out_attrs)
            return f"<style{attr_str}>{_escape_style_text(safe_css)}</style>"

        # Preserve exact mixed document order of text and child elements
        parts: List[str] = []
        allow_text = tag in ("text", "tspan", "textpath", "title", "desc")
        for kind_part, payload_part in node.content_parts:
            if kind_part == "text":
                if allow_text and payload_part:
                    parts.append(xml_escape(payload_part))
            elif kind_part == "child":
                rendered = _emit_node(payload_part, is_root=False)
                if rendered is not None:
                    parts.append(rendered)

        # Build root xmlns:xlink structurally after children have been serialized
        if is_root and needs_xlink_ns:
            out_attrs.insert(1, ("xmlns:xlink", svg_audit.XLINK_NS))

        attr_str = "".join(f" {k}={xml_quoteattr(v)}" for k, v in out_attrs)
        if not parts:
            return f"<{tag}{attr_str}/>"
        return f"<{tag}{attr_str}>{''.join(parts)}</{tag}>"

    root_xml = _emit_node(parsed.root_idx, is_root=True)
    if root_xml is None:
        raise svg_audit.AuditAbort(
            "PREVIEW_BLOCKED_UNSAFE",
            "Sanitizer removed the root <svg> element; cannot produce preview.",
        )

    return root_xml, sorted(stripped_vectors), preserved_rasters


def _blocked_preview_envelope(
    exc: svg_audit.AuditAbort,
    source_label: str,
    input_sha: Optional[str],
) -> Dict[str, Any]:
    mapped_code = exc.error_code if exc.error_code in ("PATH_VIOLATION", "USAGE_ERROR") else "PREVIEW_BLOCKED_UNSAFE"
    return {
        "schema_version": svg_audit.SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "subcommand": "sanitize-preview",
        "status": "BLOCKED_PRECONDITION",
        "error_code": mapped_code,
        "cause_code": exc.error_code,
        "exit_code": exc.exit_code if exc.error_code == "USAGE_ERROR" else svg_audit.EXIT_BLOCKED,
        "source_file": source_label,
        "input_sha256": input_sha,
        "sanitized_preview_path": None,
        "sanitized_sha256": None,
        "ephemeral_out_dir": None,
        "caveat": "sanitized-copy",
        "re_audit_verdict": None,
        "re_audit_outcome": "BLOCKED_PRECONDITION",
        "stripped_vectors": [],
        "preserved_raster_images": 0,
        "source_mutated": False,
        "message": exc.message,
    }


def sanitize_preview_bytes(
    raw_bytes: bytes,
    source_label: str = "<stdin>",
    *,
    out_dir: Optional[str] = None,
    workspace_root: Optional[str] = None,
    allow_w3c_doctype_strip: bool = False,
) -> Dict[str, Any]:
    """Sanitize SVG bytes into an isolated OS-temp preview copy and strictly re-audit it."""
    input_sha = hashlib.sha256(raw_bytes).hexdigest()
    ephemeral_dir: Optional[str] = None
    created_dir = False
    created_preview_file = False
    preview_path = ""

    try:
        ephemeral_dir, created_dir = _validate_ephemeral_out_dir(out_dir, workspace_root)
        unique_name = f"{_slug_from_label(source_label)}.{os.getpid()}-{os.urandom(3).hex()}.sanitized-preview.svg"
        candidate_preview_path = os.path.join(ephemeral_dir, unique_name)
        sentinel_path = os.path.join(ephemeral_dir, PREVIEW_SENTINEL)

        # Pre-sanitize ingestion, bounds & cycle gate (NO files written yet)
        parsed = svg_audit.parse_svg_bytes(
            raw_bytes,
            source_label,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip,
        )
        svg_audit._check_viewport_and_filter_bounds(parsed, source_label)
        svg_audit._resolve_sprite_graph_and_dp(
            parsed,
            root_file_key=source_label,
            workspace_root=workspace_root,
            allow_w3c_doctype_strip=allow_w3c_doctype_strip,
            unexpanded_ast_on_cycle=False,
            deadline=None,
            findings=[],
            hazards=[],
            sprites_checked=[],
        )

        sanitized_xml, stripped_vectors, preserved_rasters = _serialize_sanitized_svg(parsed)
        sanitized_bytes = sanitized_xml.encode("utf-8")
        sanitized_sha = hashlib.sha256(sanitized_bytes).hexdigest()

        # Mandatory strict re-audit in mode="audit" BEFORE writing preview to disk
        # (profile="p3", baseline="modern" ensures valid Profile 2/3 constructs like <text>/<filter>
        # are not rejected as Profile 1 violations during profile-agnostic preview sanitization)
        re_audit = svg_audit.audit_svg_bytes(
            sanitized_bytes,
            file_label=candidate_preview_path,
            workspace_root=None,
            profile="p3",
            baseline="modern",
            mode="audit",
            allow_w3c_doctype_strip=False,
        )
        if (
            re_audit.get("status") != "OK"
            or re_audit.get("hazards")
            or re_audit.get("asset_audit_verdict") != "CLEAN"
        ):
            raise svg_audit.AuditAbort(
                "PREVIEW_BLOCKED_UNSAFE",
                "Sanitized preview failed mandatory strict re-audit (mode=audit); preview discarded.",
                target=source_label,
            )

        # Write preview copy + sentinel inside ephemeral temp dir only after CLEAN verification
        tmp_fd, tmp_name = tempfile.mkstemp(prefix=".preview-tmp-", suffix=".svg", dir=ephemeral_dir)
        try:
            with os.fdopen(tmp_fd, "wb") as fh:
                fh.write(sanitized_bytes)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, candidate_preview_path)
            preview_path = candidate_preview_path
            created_preview_file = True
        except Exception:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            raise

        # Write cleanup sentinel only if missing (O_CREAT | O_EXCL prevents clobbering)
        try:
            sfd = os.open(sentinel_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(sfd, "w", encoding="utf-8") as sf:
                json.dump({
                    "schema_version": svg_audit.SCHEMA_VERSION,
                    "tool": TOOL_NAME,
                    "ephemeral_out_dir": os.path.normpath(os.path.realpath(os.path.abspath(ephemeral_dir))),
                    "source_sha256": input_sha,
                    "sanitized_sha256": sanitized_sha,
                }, sf)
        except FileExistsError:
            pass

        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "sanitize-preview",
            "status": "OK",
            "error_code": None,
            "cause_code": None,
            "exit_code": svg_audit.EXIT_OK,
            "source_file": source_label,
            "input_sha256": input_sha,
            "sanitized_preview_path": preview_path,
            "sanitized_sha256": sanitized_sha,
            "ephemeral_out_dir": ephemeral_dir,
            "caveat": "sanitized-copy",
            "re_audit_verdict": "CLEAN",
            "re_audit_outcome": "VERIFIED_WITH_CAPABILITY_GAPS",
            "stripped_vectors": stripped_vectors,
            "preserved_raster_images": preserved_rasters,
            "source_mutated": False,
        }
    except svg_audit.AuditAbort as exc:
        if created_preview_file and preview_path and os.path.exists(preview_path):
            try:
                os.unlink(preview_path)
            except OSError:
                pass
        if created_dir and ephemeral_dir and os.path.isdir(ephemeral_dir):
            shutil.rmtree(ephemeral_dir, ignore_errors=True)
        return _blocked_preview_envelope(exc, source_label, input_sha)
    except OSError as exc:
        if created_preview_file and preview_path and os.path.exists(preview_path):
            try:
                os.unlink(preview_path)
            except OSError:
                pass
        if created_dir and ephemeral_dir and os.path.isdir(ephemeral_dir):
            shutil.rmtree(ephemeral_dir, ignore_errors=True)
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "sanitize-preview",
            "status": "FAILED_VERIFICATION",
            "error_code": "IO_COMMIT_ABORTED",
            "cause_code": "IO_COMMIT_ABORTED",
            "exit_code": svg_audit.EXIT_IO_FAILED,
            "source_file": source_label,
            "input_sha256": input_sha,
            "sanitized_preview_path": None,
            "sanitized_sha256": None,
            "ephemeral_out_dir": None,
            "caveat": "sanitized-copy",
            "re_audit_verdict": None,
            "re_audit_outcome": "FAILED_VERIFICATION",
            "stripped_vectors": [],
            "preserved_raster_images": 0,
            "source_mutated": False,
            "message": f"Filesystem I/O error during preview sanitization: {exc}",
        }


def cleanup_preview_dir(temp_dir: str, workspace_root: Optional[str] = None) -> Dict[str, Any]:
    """Safely remove an ephemeral preview directory created by sanitize-preview."""
    try:
        svg_audit.validate_lexical_path(temp_dir)
        sys_tmp_raw = tempfile.gettempdir()
        sys_tmp = _norm_abs(sys_tmp_raw)
        abs_dir = os.path.normpath(os.path.abspath(temp_dir))
        if svg_audit.is_reparse_or_symlink(abs_dir):
            raise svg_audit.AuditAbort("PATH_VIOLATION", f"Refusing to remove symlink/reparse path '{temp_dir}'.")
        svg_audit.check_ancestors_no_reparse(abs_dir, stop_at=sys_tmp_raw)

        norm_dir = _norm_abs(abs_dir)
        if workspace_root and _paths_overlap(abs_dir, workspace_root):
            raise svg_audit.AuditAbort("PATH_VIOLATION", f"Refusing to delete workspace-overlapping path '{temp_dir}'.")
        if norm_dir == sys_tmp or not svg_audit.is_within_root(norm_dir, sys_tmp):
            raise svg_audit.AuditAbort("PATH_VIOLATION", f"Refusing to delete directory outside OS temp: '{temp_dir}'.")
        if not os.path.isdir(abs_dir):
            raise svg_audit.AuditAbort("PATH_VIOLATION", f"Preview directory does not exist: '{temp_dir}'.")
        sentinel = os.path.join(abs_dir, PREVIEW_SENTINEL)
        if not os.path.isfile(sentinel) or svg_audit.is_reparse_or_symlink(sentinel):
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                f"Refusing to remove unverified directory lacking {PREVIEW_SENTINEL}.",
            )
        st_sent = os.lstat(sentinel)
        if st_sent.st_size <= 0 or st_sent.st_size > 65_536:
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                f"Preview cleanup sentinel '{PREVIEW_SENTINEL}' has invalid size ({st_sent.st_size} bytes).",
            )
        with open(sentinel, "rb") as sfh:
            raw_sent = sfh.read(65_537)
        if len(raw_sent) > 65_536:
            raise svg_audit.AuditAbort("PATH_VIOLATION", f"Preview cleanup sentinel '{PREVIEW_SENTINEL}' exceeds size limit.")
        try:
            sent_data = json.loads(raw_sent.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                f"Malformed preview cleanup sentinel JSON: {exc}",
            ) from exc
        if not isinstance(sent_data, dict):
            raise svg_audit.AuditAbort("PATH_VIOLATION", "Preview cleanup sentinel root must be a JSON object.")
        if sent_data.get("tool") != TOOL_NAME:
            raise svg_audit.AuditAbort("PATH_VIOLATION", "Preview cleanup sentinel tool identity mismatch.")
        if sent_data.get("schema_version") != svg_audit.SCHEMA_VERSION:
            raise svg_audit.AuditAbort("PATH_VIOLATION", "Preview cleanup sentinel schema_version mismatch.")
        sent_dir = sent_data.get("ephemeral_out_dir")
        if not isinstance(sent_dir, str) or not sent_dir.strip():
            raise svg_audit.AuditAbort("PATH_VIOLATION", "Preview cleanup sentinel missing ephemeral_out_dir binding.")
        svg_audit.validate_lexical_path(sent_dir)
        if _norm_abs(sent_dir) != norm_dir:
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                f"Preview cleanup sentinel directory binding mismatch for '{temp_dir}'.",
            )
        if svg_audit.is_reparse_or_symlink(abs_dir) or _norm_abs(abs_dir) != norm_dir or svg_audit.is_reparse_or_symlink(sentinel):
            raise svg_audit.AuditAbort("PATH_VIOLATION", f"Preview directory failed pre-delete verification: '{temp_dir}'.")
        shutil.rmtree(abs_dir)
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "cleanup",
            "status": "OK",
            "error_code": None,
            "exit_code": svg_audit.EXIT_OK,
            "removed_dir": abs_dir,
        }
    except svg_audit.AuditAbort as exc:
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "cleanup",
            "status": "BLOCKED_PRECONDITION",
            "error_code": exc.error_code,
            "exit_code": svg_audit.EXIT_BLOCKED,
            "removed_dir": None,
            "message": exc.message,
        }
    except OSError as exc:
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "cleanup",
            "status": "FAILED_VERIFICATION",
            "error_code": "IO_COMMIT_ABORTED",
            "exit_code": svg_audit.EXIT_IO_FAILED,
            "removed_dir": None,
            "message": f"Filesystem I/O error removing preview directory: {exc}",
        }


class _ArgParseUsageError(Exception):
    """Internal usage exception for JSON error reporting."""


class _JsonAwareArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args: Any, json_mode_getter: Optional[Callable[[], bool]] = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._json_mode_getter = json_mode_getter

    def error(self, message: str) -> None:
        if self._json_mode_getter and self._json_mode_getter():
            raise _ArgParseUsageError(message)
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: error: {message}\n")
        raise SystemExit(svg_audit.EXIT_USAGE)


def _usage_error_envelope(subcommand: str, message: str) -> Dict[str, Any]:
    return {
        "schema_version": svg_audit.SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "subcommand": subcommand,
        "status": "BLOCKED_PRECONDITION",
        "error_code": "USAGE_ERROR",
        "exit_code": svg_audit.EXIT_USAGE,
        "source_file": None,
        "sanitized_preview_path": None,
        "removed_dir": None,
        "source_mutated": False,
        "message": message,
    }


def _emit(result: Dict[str, Any], as_json: bool) -> int:
    if as_json:
        sys.stdout.write(json.dumps(result, indent=2) + "\n")
    else:
        sys.stdout.write(
            f"[{TOOL_NAME} {result.get('subcommand')}] status={result.get('status')} "
            f"exit={result.get('exit_code')}\n"
        )
        if result.get("sanitized_preview_path"):
            sys.stdout.write(f"  preview: {result['sanitized_preview_path']}\n")
        if result.get("removed_dir"):
            sys.stdout.write(f"  removed: {result['removed_dir']}\n")
        if result.get("error_code"):
            sys.stdout.write(f"  error_code: {result['error_code']} {result.get('message', '')}\n")
    return int(result.get("exit_code", svg_audit.EXIT_OK))


def _emit_usage(subcommand: str, message: str, as_json: bool) -> int:
    if as_json:
        return _emit(_usage_error_envelope(subcommand, message), True)
    sys.stderr.write(f"svg_preview_sanitize.py {subcommand}: error: {message}\n")
    return svg_audit.EXIT_USAGE


def _build_parser(json_mode_getter: Optional[Callable[[], bool]] = None) -> _JsonAwareArgumentParser:
    p = _JsonAwareArgumentParser(
        prog="svg_preview_sanitize.py",
        description="Isolated SVG preview sanitizer.",
        json_mode_getter=json_mode_getter,
    )
    sub = p.add_subparsers(dest="subcommand", required=True, parser_class=_JsonAwareArgumentParser)

    sp = sub.add_parser(
        "sanitize-preview",
        help="Produce a sanitized copy inside OS temp.",
        json_mode_getter=json_mode_getter,
    )
    sp.add_argument("source", nargs="?", help="Source SVG file path.")
    sp.add_argument("--stdin", action="store_true", help="Read SVG bytes from stdin.")
    sp.add_argument("--stdin-name", default="<stdin>")
    sp.add_argument("--out-dir", default=None, help="Dedicated subdirectory inside OS temp.")
    sp.add_argument("--workspace-root", default=None)
    sp.add_argument("--allow-w3c-doctype-strip", action="store_true")
    sp.add_argument("--json", action="store_true")

    sc = sub.add_parser(
        "cleanup",
        help="Remove an ephemeral preview directory created by sanitize-preview.",
        json_mode_getter=json_mode_getter,
    )
    sc.add_argument("temp_dir", help="Ephemeral preview directory to remove.")
    sc.add_argument("--workspace-root", default=None)
    sc.add_argument("--json", action="store_true")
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
        code = exc.code if isinstance(exc.code, int) else svg_audit.EXIT_USAGE
        return svg_audit.EXIT_OK if code == 0 else svg_audit.EXIT_USAGE

    if args.subcommand == "sanitize-preview":
        try:
            if args.stdin:
                raw = svg_audit._read_stdin_bounded(svg_audit.MAX_INPUT_BYTES)
                label = args.stdin_name
            elif args.source:
                resolved = svg_audit.resolve_contained_path(
                    args.source, args.workspace_root, must_exist=True, expect_file=True
                )
                svg_audit.check_extension_allowed(resolved, allowed_exts={".svg"})
                raw = svg_audit.read_bounded_bytes(resolved, svg_audit.MAX_INPUT_BYTES)
                label = resolved
            else:
                return _emit_usage("sanitize-preview", "Specify source SVG path or --stdin.", args.json)
        except svg_audit.AuditAbort as exc:
            res = _blocked_preview_envelope(exc, args.source or args.stdin_name, None)
            return _emit(res, args.json)

        res = sanitize_preview_bytes(
            raw,
            source_label=label,
            out_dir=args.out_dir,
            workspace_root=args.workspace_root,
            allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
        )
        return _emit(res, args.json)

    if args.subcommand == "cleanup":
        res = cleanup_preview_dir(args.temp_dir, workspace_root=args.workspace_root)
        return _emit(res, args.json)

    return _emit_usage(str(args.subcommand or "cli"), "Unsupported subcommand.", args.json)


if __name__ == "__main__":
    raise SystemExit(main())
