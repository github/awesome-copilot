#!/usr/bin/env python3
"""Controlled SVG staging, preflight validation, atomic commit, and rollback utility.

Stdlib-only, offline, zero third-party dependencies.
Enforces:
- Strict item_id validation and workspace/stage path containment & overlap guards
- Bounded candidate decoding and cumulative batch size limits
- Fail-closed explicit overwrite & hazard-preservation authorization
- TOCTOU baseline SHA-256 verification before replacement
- Same-directory temp file + fsync + os.replace() per-file swap
- Backward compensating rollback (including empty created dirs) on mid-commit I/O failure
- Receipt-verified, TOCTOU-rechecked sentinel-guarded stage cleanup
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import base64
import binascii
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import svg_audit  # noqa: E402

TOOL_NAME = "svg_stage"
RECEIPT_FILENAME = "_stage_receipt.json"
LEDGER_FILENAME = "_commit_ledger.json"
COMMIT_GUARANTEE = "per-file-os-replace-only (no multi-file OS transaction)"

VALID_EDIT_MODES = ("create", "edit", "vary", "batch", "repair", "optimize")

# OUT-03 7 active commit disk-state tokens (+ preflight status tokens)
COMMIT_DISK_STATES = (
    "COMMITTED",
    "STAGED_ROLLED_BACK",
    "ROLLBACK_FAILED",
    "SKIPPED_BLOCKED",
    "SKIPPED_FAILED",
    "IO_ABORTED",
    "UNTOUCHED",
)

PRECONDITION_ERROR_CODES = frozenset({
    "TYPE_MISMATCH",
    "DTD_FORBIDDEN",
    "RESOURCE_LIMIT_EXCEEDED",
    "CIRCULAR_REFERENCE",
    "PATH_VIOLATION",
    "HASH_MISMATCH",
    "AUTHORIZATION_REQUIRED",
})

_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
# Ceiling for base64 encoded length of MAX_INPUT_BYTES (plus small padding/newline allowance)
_MAX_BASE64_CHARS = ((svg_audit.MAX_INPUT_BYTES + 2) // 3) * 4 + 4


class _CliUsageError(Exception):
    """Raised on argparse usage errors so --json callers receive JSON exit=64."""


class _JsonAwareArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise _CliUsageError(message)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: str) -> Optional[str]:
    if not os.path.exists(path):
        return None
    raw = svg_audit.read_bounded_bytes(path, svg_audit.MAX_INPUT_BYTES)
    return _sha256_bytes(raw)


def _norm_key(path: str) -> str:
    return os.path.normcase(os.path.realpath(os.path.normpath(os.path.abspath(path))))


def _norm_lex(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _paths_overlap(path_a: str, path_b: str) -> bool:
    """Return True if path_a and path_b are equal, nested, or enclosing (lexically or canonically)."""
    lex_a = _norm_lex(path_a)
    lex_b = _norm_lex(path_b)
    if svg_audit.is_within_root(lex_a, lex_b) or svg_audit.is_within_root(lex_b, lex_a):
        return True
    real_a = _norm_key(path_a)
    real_b = _norm_key(path_b)
    return svg_audit.is_within_root(real_a, real_b) or svg_audit.is_within_root(real_b, real_a)


def _is_unsafe_broad_root(candidate_path: str) -> Optional[str]:
    """Return reason string if candidate_path is a forbidden broad directory (/, home, tempdir, or encloses cwd)."""
    norm_lex = _norm_lex(candidate_path)
    norm_real = _norm_key(candidate_path)

    for label_p in (norm_lex, norm_real):
        if not label_p or os.path.dirname(label_p) == label_p:
            return f"Filesystem root '{candidate_path}' cannot be used as a staging directory."

    try:
        sys_tmp = tempfile.gettempdir()
        if norm_lex == _norm_lex(sys_tmp) or norm_real == _norm_key(sys_tmp):
            return f"System temp root '{sys_tmp}' cannot be used directly as a staging directory."
    except Exception:
        return "Unable to inspect system temp root safely."

    try:
        home = os.path.expanduser("~")
        if home and home != "~":
            if norm_lex == _norm_lex(home) or norm_real == _norm_key(home):
                return f"User home directory '{home}' cannot be used as a staging directory."
    except Exception:
        pass

    try:
        cwd = os.getcwd()
        if cwd:
            if svg_audit.is_within_root(_norm_lex(cwd), norm_lex) or svg_audit.is_within_root(_norm_key(cwd), norm_real):
                return f"Staging directory '{candidate_path}' must not match or enclose current working directory '{cwd}'."
    except OSError:
        pass

    return None


def _validate_workspace_root(workspace_root: str) -> Tuple[str, str]:
    """Validate workspace_root strictly before resolving realpath; returns (abs_ws, real_ws)."""
    svg_audit.validate_lexical_path(workspace_root)
    ws_abs = os.path.normpath(os.path.abspath(workspace_root))
    if svg_audit.is_reparse_or_symlink(ws_abs):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Workspace root itself must not be a symlink or junction: '{workspace_root}'.",
            target=workspace_root,
        )
    svg_audit.check_ancestors_no_reparse(ws_abs)
    if not os.path.exists(ws_abs) or not os.path.isdir(ws_abs):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Workspace root directory not found: '{workspace_root}'.",
            target=workspace_root,
        )
    ws_real = os.path.normpath(os.path.realpath(ws_abs))
    return ws_abs, ws_real


def _validate_staging_dir(
    stage_dir: Optional[str],
    workspace_root: Optional[str],
    *,
    allow_create: bool,
    must_exist: bool,
) -> Tuple[str, str, Optional[str]]:
    """Centralized CRIT-01 path-overlap, unsafe-root, and reparse guard for staging directories.

    Returns (abs_stage, real_stage, ws_real_or_none).
    """
    ws_abs: Optional[str] = None
    ws_real: Optional[str] = None
    if workspace_root is not None:
        ws_abs, ws_real = _validate_workspace_root(workspace_root)

    if stage_dir is None:
        if not allow_create:
            raise svg_audit.AuditAbort("PATH_VIOLATION", "Staging directory path is required.")
        created = tempfile.mkdtemp(prefix="iconography-stage-")
        abs_st = os.path.normpath(os.path.abspath(created))
        try:
            if svg_audit.is_reparse_or_symlink(abs_st):
                raise svg_audit.AuditAbort("PATH_VIOLATION", f"Allocated stage directory is a symlink: '{created}'.")
            svg_audit.check_ancestors_no_reparse(abs_st)
            real_st = os.path.normpath(os.path.realpath(abs_st))
            unsafe_reason = _is_unsafe_broad_root(abs_st) or _is_unsafe_broad_root(real_st)
            if unsafe_reason:
                raise svg_audit.AuditAbort("PATH_VIOLATION", unsafe_reason, target=created)
            if ws_abs is not None and _paths_overlap(abs_st, ws_abs):
                raise svg_audit.AuditAbort(
                    "PATH_VIOLATION",
                    f"Auto-created staging directory '{created}' overlaps workspace root '{workspace_root}'.",
                    target=created,
                )
        except Exception:
            shutil.rmtree(abs_st, ignore_errors=True)
            raise
        return abs_st, real_st, ws_real

    svg_audit.validate_lexical_path(stage_dir)
    abs_st = os.path.normpath(os.path.abspath(stage_dir))

    # Inspect leaf and ancestors for symlinks/junctions BEFORE realpath()
    if svg_audit.is_reparse_or_symlink(abs_st):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Staging directory cannot be a symlink or reparse point: '{stage_dir}'.",
            target=stage_dir,
        )
    svg_audit.check_ancestors_no_reparse(abs_st)

    unsafe_reason = _is_unsafe_broad_root(abs_st)
    if unsafe_reason:
        raise svg_audit.AuditAbort("PATH_VIOLATION", unsafe_reason, target=stage_dir)

    real_st = os.path.normpath(os.path.realpath(abs_st))
    unsafe_real = _is_unsafe_broad_root(real_st)
    if unsafe_real:
        raise svg_audit.AuditAbort("PATH_VIOLATION", unsafe_real, target=stage_dir)

    if ws_abs is not None and _paths_overlap(abs_st, ws_abs):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Staging directory '{stage_dir}' must not equal, lie inside, or enclose workspace root '{workspace_root}'.",
            target=stage_dir,
        )

    if os.path.lexists(abs_st):
        if not os.path.isdir(abs_st):
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                f"Staging path '{stage_dir}' exists and is not a directory.",
                target=stage_dir,
            )
    elif must_exist:
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Staging directory does not exist: '{stage_dir}'.",
            target=stage_dir,
        )
    elif allow_create:
        os.makedirs(abs_st, mode=0o700, exist_ok=True)
        if svg_audit.is_reparse_or_symlink(abs_st) or not os.path.isdir(abs_st):
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                f"Staging path '{stage_dir}' failed post-creation directory verification.",
                target=stage_dir,
            )
        real_st = os.path.normpath(os.path.realpath(abs_st))
        if ws_abs is not None and _paths_overlap(real_st, ws_abs):
            raise svg_audit.AuditAbort(
                "PATH_VIOLATION",
                f"Resolved staging directory '{stage_dir}' overlaps workspace root '{workspace_root}'.",
                target=stage_dir,
            )

    return abs_st, real_st, ws_real


def _rel_display_path(resolved_target: str, ws_real: str, fallback_raw: str) -> str:
    try:
        rel = os.path.relpath(resolved_target, ws_real).replace("\\", "/")
        if rel and not rel.startswith("../"):
            return rel
    except ValueError:
        pass
    return fallback_raw.replace("\\", "/")


def _decode_candidate_bytes(entry: Dict[str, Any], workspace_root: str) -> Tuple[bytes, str]:
    """Extract candidate bytes with strict pre-decode & post-decode MAX_INPUT_BYTES enforcement."""
    has_bytes = "candidate_bytes" in entry and entry["candidate_bytes"] is not None
    has_path = "candidate_path" in entry and entry["candidate_path"] is not None
    if has_bytes == has_path:
        raise svg_audit.AuditAbort(
            "TYPE_MISMATCH",
            "Manifest item must specify exactly one of 'candidate_bytes' or 'candidate_path'.",
            target=str(entry.get("item_id", "")),
        )
    if has_bytes:
        val = entry["candidate_bytes"]
        if isinstance(val, (bytes, bytearray)):
            if len(val) > svg_audit.MAX_INPUT_BYTES:
                raise svg_audit.AuditAbort(
                    "RESOURCE_LIMIT_EXCEEDED",
                    f"Inline candidate_bytes ({len(val)} B) exceeds MAX_INPUT_BYTES ({svg_audit.MAX_INPUT_BYTES} B).",
                    target=str(entry.get("item_id", "")),
                )
            return bytes(val), "<candidate_bytes>"
        if isinstance(val, str):
            enc = str(entry.get("candidate_encoding", "utf-8")).lower().strip()
            if enc == "base64":
                if len(val) > _MAX_BASE64_CHARS:
                    raise svg_audit.AuditAbort(
                        "RESOURCE_LIMIT_EXCEEDED",
                        f"Base64 candidate payload length ({len(val)} chars) exceeds MAX_INPUT_BYTES ceiling before decode.",
                        target=str(entry.get("item_id", "")),
                    )
                try:
                    raw = base64.b64decode(val, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Invalid base64 candidate_bytes: {exc}") from exc
                if len(raw) > svg_audit.MAX_INPUT_BYTES:
                    raise svg_audit.AuditAbort(
                        "RESOURCE_LIMIT_EXCEEDED",
                        f"Decoded base64 candidate payload ({len(raw)} B) exceeds MAX_INPUT_BYTES ({svg_audit.MAX_INPUT_BYTES} B).",
                        target=str(entry.get("item_id", "")),
                    )
                return raw, "<candidate_bytes:base64>"
            if enc in ("utf-8", "utf8"):
                if len(val) > svg_audit.MAX_INPUT_BYTES:
                    raise svg_audit.AuditAbort(
                        "RESOURCE_LIMIT_EXCEEDED",
                        f"UTF-8 string candidate_bytes length ({len(val)} chars) exceeds MAX_INPUT_BYTES ({svg_audit.MAX_INPUT_BYTES} B).",
                        target=str(entry.get("item_id", "")),
                    )
                raw = val.encode("utf-8")
                if len(raw) > svg_audit.MAX_INPUT_BYTES:
                    raise svg_audit.AuditAbort(
                        "RESOURCE_LIMIT_EXCEEDED",
                        f"UTF-8 encoded candidate_bytes ({len(raw)} B) exceeds MAX_INPUT_BYTES ({svg_audit.MAX_INPUT_BYTES} B).",
                        target=str(entry.get("item_id", "")),
                    )
                return raw, "<candidate_bytes:utf-8>"
            raise svg_audit.AuditAbort(
                "TYPE_MISMATCH",
                f"Unsupported candidate_encoding '{enc}'; expected 'utf-8' or 'base64'.",
            )
        raise svg_audit.AuditAbort("TYPE_MISMATCH", "'candidate_bytes' must be a string or bytes.")

    cpath_val = entry["candidate_path"]
    if not isinstance(cpath_val, str) or not cpath_val.strip():
        raise svg_audit.AuditAbort("PATH_VIOLATION", "'candidate_path' must be a non-empty path string.")
    resolved = svg_audit.resolve_contained_path(cpath_val, workspace_root, must_exist=True, expect_file=True)
    raw = svg_audit.read_bounded_bytes(resolved, svg_audit.MAX_INPUT_BYTES)
    return raw, resolved


def _write_file_fsync(path: str, data: bytes) -> None:
    parent = os.path.dirname(path) or "."
    base = os.path.basename(path) or "file"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{base[:24]}.iconography-tmp-", dir=parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def _safe_write_ledger(ledger_path: str, payload: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    try:
        _write_file_fsync(ledger_path, json.dumps(payload, indent=2).encode("utf-8"))
        return True, None
    except OSError as exc:
        return False, str(exc)


def _makedirs_tracked(target_parent: str, ws_real: str) -> List[str]:
    """Create missing parent directories inside workspace and return list of newly created dirs (top-down)."""
    abs_parent = os.path.normpath(os.path.abspath(target_parent))
    if os.path.isdir(abs_parent):
        return []
    to_create: List[str] = []
    cur = abs_parent
    ws_norm = _norm_key(ws_real)
    while cur and _norm_key(cur) != ws_norm:
        if os.path.lexists(cur):
            if svg_audit.is_reparse_or_symlink(cur) or not os.path.isdir(cur):
                raise svg_audit.AuditAbort(
                    "PATH_VIOLATION",
                    f"Parent path '{cur}' is not a safe directory.",
                    target=cur,
                )
            break
        to_create.append(cur)
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    created: List[str] = []
    for d in reversed(to_create):
        os.mkdir(d)
        created.append(d)
    return created


def _load_and_verify_receipt(
    abs_stage: str,
    real_stage: str,
    expected_ws_real: Optional[str],
) -> Dict[str, Any]:
    """Strictly validate _stage_receipt.json ownership, schema, and path bindings."""
    receipt_path = os.path.join(abs_stage, RECEIPT_FILENAME)
    if svg_audit.is_reparse_or_symlink(receipt_path):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Stage receipt '{RECEIPT_FILENAME}' cannot be a symlink or reparse point.",
            target=receipt_path,
        )
    if not os.path.isfile(receipt_path):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Missing stage receipt '{RECEIPT_FILENAME}' in '{abs_stage}'.",
            target=receipt_path,
        )
    try:
        raw = svg_audit.read_bounded_bytes(receipt_path, svg_audit.MAX_INPUT_BYTES)
        if not raw.strip():
            raise svg_audit.AuditAbort("TYPE_MISMATCH", "Stage receipt file is empty.", target=receipt_path)
        receipt = json.loads(raw.decode("utf-8"))
    except svg_audit.AuditAbort:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Malformed stage receipt JSON: {exc}", target=receipt_path) from exc

    if not isinstance(receipt, dict):
        raise svg_audit.AuditAbort("TYPE_MISMATCH", "Stage receipt root must be a JSON object.", target=receipt_path)
    if receipt.get("tool") != TOOL_NAME:
        raise svg_audit.AuditAbort("PATH_VIOLATION", "Stage receipt tool identity mismatch.", target=receipt_path)
    if receipt.get("schema_version") != svg_audit.SCHEMA_VERSION:
        raise svg_audit.AuditAbort("TYPE_MISMATCH", "Stage receipt schema_version mismatch.", target=receipt_path)
    if receipt.get("commit_guarantee") != COMMIT_GUARANTEE:
        raise svg_audit.AuditAbort("TYPE_MISMATCH", "Stage receipt commit_guarantee mismatch.", target=receipt_path)

    created_at = receipt.get("created_at")
    if not isinstance(created_at, str) or not created_at.strip():
        raise svg_audit.AuditAbort("TYPE_MISMATCH", "Stage receipt missing non-empty created_at.", target=receipt_path)

    rec_stage = receipt.get("staging_dir") or receipt.get("stage_dir")
    if not isinstance(rec_stage, str) or not rec_stage.strip():
        raise svg_audit.AuditAbort("PATH_VIOLATION", "Stage receipt missing staging_dir binding.", target=receipt_path)
    svg_audit.validate_lexical_path(rec_stage)
    if _norm_key(rec_stage) != _norm_key(real_stage):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Stage receipt staging_dir '{rec_stage}' does not match '{abs_stage}'.",
            target=receipt_path,
        )

    rec_ws = receipt.get("workspace_root")
    if not isinstance(rec_ws, str) or not rec_ws.strip():
        raise svg_audit.AuditAbort("PATH_VIOLATION", "Stage receipt missing workspace_root binding.", target=receipt_path)
    svg_audit.validate_lexical_path(rec_ws)
    if _paths_overlap(real_stage, rec_ws):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            "Stage receipt workspace_root overlaps staging_dir.",
            target=receipt_path,
        )
    if expected_ws_real is not None and _norm_key(rec_ws) != _norm_key(expected_ws_real):
        raise svg_audit.AuditAbort(
            "PATH_VIOLATION",
            f"Stage receipt workspace_root '{rec_ws}' does not match '{expected_ws_real}'.",
            target=receipt_path,
        )

    items = receipt.get("items")
    if not isinstance(items, list) or not items:
        raise svg_audit.AuditAbort("TYPE_MISMATCH", "Stage receipt must contain a non-empty 'items' list.", target=receipt_path)
    for item in items:
        if not isinstance(item, dict):
            raise svg_audit.AuditAbort("TYPE_MISMATCH", "Stage receipt item must be a JSON object.", target=receipt_path)

    return receipt


def stage_validate(
    manifest: Dict[str, Any],
    *,
    workspace_root: str,
    stage_dir: Optional[str] = None,
    staging_dir: Optional[str] = None,
    allow_overwrite: bool = False,
    allow_companion_raster: bool = False,
    allow_preserved_hazards: bool = False,
    allow_w3c_doctype_strip: bool = False,
    profile: str = "p1",
    baseline: str = "auto",
    edit_mode: str = "create",
) -> Dict[str, Any]:
    """Validate candidate assets and copy them into an isolated stage directory (0 live touches)."""
    effective_stage_arg = staging_dir if staging_dir is not None else stage_dir
    created_files: List[str] = []
    auto_created_stage = effective_stage_arg is None

    def _blocked_sv(code: str, msg: str, st_path: Optional[str] = None) -> Dict[str, Any]:
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "stage-validate",
            "status": "BLOCKED_PRECONDITION",
            "error_code": code,
            "exit_code": svg_audit.EXIT_BLOCKED,
            "live_files_touched": 0,
            "total_count": 0,
            "valid_count": 0,
            "blocked_count": 0,
            "staging_dir": st_path,
            "stage_dir": st_path,
            "receipt_path": None,
            "commit_guarantee": COMMIT_GUARANTEE,
            "ledger": [],
            "items": [],
            "message": msg,
        }

    try:
        if not isinstance(manifest, dict):
            raise svg_audit.AuditAbort("TYPE_MISMATCH", "Manifest root must be a JSON object.")
        items_raw = manifest.get("items")
        if not isinstance(items_raw, list) or not items_raw:
            raise svg_audit.AuditAbort("TYPE_MISMATCH", "Manifest must contain a non-empty 'items' array.")
        if len(items_raw) > svg_audit.MAX_BATCH_FILES:
            raise svg_audit.AuditAbort(
                "RESOURCE_LIMIT_EXCEEDED",
                f"Manifest item count ({len(items_raw)}) exceeds ceiling of {svg_audit.MAX_BATCH_FILES}.",
            )
        if edit_mode not in VALID_EDIT_MODES:
            raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Unsupported edit mode '{edit_mode}'.")
        if profile not in svg_audit.VALID_PROFILES:
            raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Unsupported profile '{profile}'.")
        if baseline not in svg_audit.VALID_BASELINES:
            raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Unsupported baseline '{baseline}'.")
        abs_stage, real_stage, ws_real = _validate_staging_dir(
            effective_stage_arg,
            workspace_root,
            allow_create=True,
            must_exist=False,
        )
        assert ws_real is not None
        for stale_name in (RECEIPT_FILENAME, LEDGER_FILENAME):
            stale_path = os.path.join(real_stage, stale_name)
            if os.path.lexists(stale_path):
                if os.path.isdir(stale_path) and not svg_audit.is_reparse_or_symlink(stale_path):
                    raise svg_audit.AuditAbort(
                        "PATH_VIOLATION",
                        f"Staging metadata path '{stale_name}' is unexpectedly a directory.",
                        target=stale_path,
                    )
                os.unlink(stale_path)
    except svg_audit.AuditAbort as exc:
        return _blocked_sv(exc.error_code, exc.message)
    except OSError as exc:
        return {
            **_blocked_sv("IO_COMMIT_ABORTED", f"Filesystem I/O error preparing staging directory: {exc}"),
            "status": "FAILED_VERIFICATION",
            "exit_code": svg_audit.EXIT_IO_FAILED,
        }

    seen_ids: Set[str] = set()
    seen_targets: Set[str] = set()
    receipt_items: List[Dict[str, Any]] = []
    valid_count = 0
    blocked_count = 0
    cumulative_bytes = 0
    precondition_codes: List[str] = []

    def _cleanup_on_fatal() -> None:
        for fp in created_files:
            try:
                if os.path.isfile(fp):
                    os.unlink(fp)
            except OSError:
                pass
        for meta_name in (RECEIPT_FILENAME, LEDGER_FILENAME):
            meta_p = os.path.join(real_stage, meta_name)
            try:
                if os.path.lexists(meta_p) and (not os.path.isdir(meta_p) or svg_audit.is_reparse_or_symlink(meta_p)):
                    os.unlink(meta_p)
            except OSError:
                pass
        if auto_created_stage:
            shutil.rmtree(abs_stage, ignore_errors=True)

    for entry in items_raw:
        if not isinstance(entry, dict):
            _cleanup_on_fatal()
            return _blocked_sv("TYPE_MISMATCH", "Each manifest item must be a JSON object.", real_stage)
        item_id_raw = entry.get("item_id")
        if not isinstance(item_id_raw, str) or not svg_audit.ITEM_ID_RE.match(item_id_raw):
            _cleanup_on_fatal()
            return _blocked_sv(
                "PATH_VIOLATION",
                f"Invalid item_id '{item_id_raw}'; must match ^[A-Za-z0-9_-]{{1,64}}$.",
                real_stage,
            )
        item_id = item_id_raw
        if item_id in seen_ids:
            _cleanup_on_fatal()
            return _blocked_sv("TYPE_MISMATCH", f"Duplicate item_id '{item_id}' in manifest.", real_stage)
        seen_ids.add(item_id)

        raw_target_val = entry.get("target_rel_path")
        if raw_target_val is None:
            raw_target_val = entry.get("target_path")
        target_raw = str(raw_target_val) if isinstance(raw_target_val, str) else ""

        try:
            if not target_raw.strip():
                raise svg_audit.AuditAbort("PATH_VIOLATION", "Manifest item missing non-empty 'target_rel_path'.")
            resolved_target = svg_audit.resolve_contained_path(
                target_raw, ws_real, must_exist=False, expect_file=True
            )
            rel_path = _rel_display_path(resolved_target, ws_real, target_raw)
            t_key = _norm_key(resolved_target)
            if t_key in seen_targets:
                raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Duplicate target path '{target_raw}' in manifest.")
            seen_targets.add(t_key)

            ext = os.path.splitext(resolved_target)[1].lower()
            allowed_exts = {".svg", ".png", ".webp"} if allow_companion_raster else {".svg"}
            svg_audit.check_extension_allowed(resolved_target, allowed_exts=allowed_exts)

            raw_kind = entry.get("kind")
            if raw_kind is not None:
                if not isinstance(raw_kind, str) or raw_kind.lower() not in ("svg", "png", "webp"):
                    raise svg_audit.AuditAbort(
                        "TYPE_MISMATCH",
                        f"Unsupported manifest item kind '{raw_kind}'; expected 'svg', 'png', or 'webp'.",
                        target=rel_path,
                    )
                item_kind = raw_kind.lower()
                expected_ext = f".{item_kind}"
                if ext != expected_ext:
                    raise svg_audit.AuditAbort(
                        "TYPE_MISMATCH",
                        f"Item kind '{item_kind}' does not match target extension '{ext}'.",
                        target=rel_path,
                    )
            else:
                item_kind = ext.lstrip(".")

            is_raster = bool(entry.get("is_companion_raster", False)) or item_kind in ("png", "webp")
            if is_raster and item_kind == "svg":
                raise svg_audit.AuditAbort(
                    "TYPE_MISMATCH",
                    "Companion raster flag set on non-raster .svg target.",
                    target=rel_path,
                )
            if is_raster and not allow_companion_raster:
                raise svg_audit.AuditAbort(
                    "TYPE_MISMATCH",
                    "Companion raster staging requires --allow-companion-raster.",
                    target=rel_path,
                )

            raw_bytes, source_label = _decode_candidate_bytes(entry, ws_real)
            cumulative_bytes += len(raw_bytes)
            if cumulative_bytes > svg_audit.MAX_BATCH_TOTAL_BYTES:
                _cleanup_on_fatal()
                return _blocked_sv(
                    "RESOURCE_LIMIT_EXCEEDED",
                    f"Cumulative batch bytes ({cumulative_bytes} B) exceeds MAX_BATCH_TOTAL_BYTES ({svg_audit.MAX_BATCH_TOTAL_BYTES} B).",
                    real_stage,
                )

            cand_sha = _sha256_bytes(raw_bytes)
            existing_sha = _sha256_file(resolved_target)
            target_existed = existing_sha is not None

            expected_sha_explicit = entry.get("expected_sha256")
            if expected_sha_explicit is None and "expected_baseline_sha256" in entry:
                expected_sha_explicit = entry.get("expected_baseline_sha256")
            if expected_sha_explicit is not None:
                if not isinstance(expected_sha_explicit, str) or not _SHA256_HEX_RE.match(expected_sha_explicit):
                    raise svg_audit.AuditAbort(
                        "HASH_MISMATCH",
                        f"Invalid expected_sha256 format for '{item_id}'.",
                        target=rel_path,
                    )
                expected_sha_explicit = expected_sha_explicit.lower()
                if existing_sha is None:
                    raise svg_audit.AuditAbort(
                        "HASH_MISMATCH",
                        f"expected_sha256 specified for '{rel_path}' but baseline file does not exist.",
                        target=rel_path,
                    )
                if existing_sha != expected_sha_explicit:
                    raise svg_audit.AuditAbort(
                        "HASH_MISMATCH",
                        f"Baseline file SHA-256 mismatch at stage-validate for '{rel_path}'.",
                        target=rel_path,
                    )
                expected_sha = expected_sha_explicit
            else:
                expected_sha = existing_sha

            item_overwrite_flag = bool(entry.get("overwrite_authorized", False))
            if target_existed and (not allow_overwrite or not item_overwrite_flag):
                raise svg_audit.AuditAbort(
                    "AUTHORIZATION_REQUIRED",
                    f"Overwriting existing target '{rel_path}' requires --allow-overwrite and item overwrite_authorized=true.",
                    target=rel_path,
                )

            if is_raster:
                sniffed = svg_audit.sniff_raster_magic(raw_bytes)
                if sniffed != item_kind:
                    raise svg_audit.AuditAbort(
                        "TYPE_MISMATCH",
                        f"Companion raster magic bytes do not match expected {item_kind.upper()} format.",
                        target=rel_path,
                    )
                audit_verdict = "CLEAN"
                audit_ok = True
                audit_findings: List[Dict[str, Any]] = []
                audit_hazards: List[Dict[str, Any]] = []
                item_error_code: Optional[str] = None
                err_msg: Optional[str] = None
            else:
                item_mode = str(entry.get("mode", manifest.get("mode", edit_mode)))
                if item_mode not in svg_audit.VALID_MODES:
                    raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Unsupported item audit mode '{item_mode}'.", target=rel_path)
                item_profile = str(entry.get("profile", profile))
                if item_profile not in svg_audit.VALID_PROFILES:
                    raise svg_audit.AuditAbort("TYPE_MISMATCH", f"Unsupported item profile '{item_profile}'.", target=rel_path)
                res = svg_audit.audit_svg_bytes(
                    raw_bytes,
                    file_label=resolved_target,
                    workspace_root=ws_real,
                    profile=item_profile,
                    baseline=baseline,
                    mode=item_mode,
                    allow_w3c_doctype_strip=allow_w3c_doctype_strip,
                )
                if res.get("exit_code") == svg_audit.EXIT_BLOCKED:
                    raise svg_audit.AuditAbort(
                        res.get("error_code") or "TYPE_MISMATCH",
                        f"Audit blocked for '{rel_path}': {res.get('error_code')}.",
                        target=rel_path,
                    )
                audit_verdict = res.get("asset_audit_verdict")
                audit_hazards = res.get("hazards", [])
                audit_findings = res.get("findings", [])
                has_blocking_finding = any(f.get("severity") == "Blocking" for f in audit_findings)
                has_syntax_err = res.get("error_code") == "XML_SYNTAX_ERROR"

                if has_syntax_err:
                    audit_ok = False
                    item_error_code = "XML_SYNTAX_ERROR"
                    err_msg = "XML syntax error detected during preflight."
                elif audit_hazards:
                    if item_mode in svg_audit.EXISTING_ASSET_MODES and allow_preserved_hazards and not has_blocking_finding:
                        audit_ok = True
                        item_error_code = None
                        err_msg = None
                    elif item_mode in svg_audit.EXISTING_ASSET_MODES and not allow_preserved_hazards:
                        raise svg_audit.AuditAbort(
                            "AUTHORIZATION_REQUIRED",
                            f"Active hazard(s) in existing-mode asset '{rel_path}' require explicit --allow-preserved-hazards.",
                            target=rel_path,
                        )
                    else:
                        audit_ok = False
                        item_error_code = "HAZARD_DETECTED"
                        err_msg = f"Asset audit detected {len(audit_hazards)} active hazard(s) in '{item_mode}' mode."
                elif res.get("status") != "OK":
                    audit_ok = False
                    item_error_code = "VALIDATION_FAILED"
                    err_msg = f"Asset audit verdict={audit_verdict} ({len(audit_findings)} finding(s))."
                else:
                    audit_ok = True
                    item_error_code = None
                    err_msg = None

            staged_filename = f"{item_id}{ext}"
            staged_path: Optional[str] = os.path.join(real_stage, staged_filename)
            if audit_ok and staged_path is not None:
                _write_file_fsync(staged_path, raw_bytes)
                created_files.append(staged_path)
                valid_count += 1
                preflight_status = "VALIDATED"
            else:
                blocked_count += 1
                staged_path = None
                preflight_status = "FAILED_PREFLIGHT"

            receipt_items.append({
                "item_id": item_id,
                "target_rel_path": rel_path,
                "target_path": resolved_target,
                "kind": item_kind,
                "source_label": source_label,
                "extension": ext,
                "is_companion_raster": is_raster,
                "overwrite_authorized": item_overwrite_flag if target_existed else False,
                "staged_file": staged_path,
                "candidate_sha256": cand_sha,
                "candidate_bytes": len(raw_bytes),
                "target_existed_at_stage": target_existed,
                "expected_sha256_of_existing": expected_sha,
                "expected_baseline_sha256": expected_sha,
                "preflight_status": preflight_status,
                "validation_ok": audit_ok,
                "asset_audit_verdict": audit_verdict,
                "findings": audit_findings,
                "hazards": audit_hazards,
                "finding_count": len(audit_findings),
                "hazard_count": len(audit_hazards),
                "error_code": item_error_code,
                "message": err_msg,
            })
        except OSError as exc:
            _cleanup_on_fatal()
            return {
                **_blocked_sv("IO_COMMIT_ABORTED", f"Filesystem I/O error writing staged item '{item_id}': {exc}", real_stage),
                "status": "FAILED_VERIFICATION",
                "exit_code": svg_audit.EXIT_IO_FAILED,
                "total_count": len(items_raw),
                "blocked_count": len(items_raw),
                "ledger": receipt_items,
                "items": receipt_items,
            }
        except svg_audit.AuditAbort as exc:
            blocked_count += 1
            precondition_codes.append(exc.error_code)
            receipt_items.append({
                "item_id": item_id,
                "target_rel_path": target_raw.replace("\\", "/"),
                "target_path": target_raw,
                "kind": os.path.splitext(target_raw)[1].lstrip(".").lower() or "unknown",
                "overwrite_authorized": bool(entry.get("overwrite_authorized", False)),
                "staged_file": None,
                "candidate_sha256": None,
                "target_existed_at_stage": False,
                "expected_sha256_of_existing": None,
                "expected_baseline_sha256": None,
                "preflight_status": "BLOCKED",
                "validation_ok": False,
                "asset_audit_verdict": None,
                "findings": [],
                "hazards": [],
                "finding_count": 0,
                "hazard_count": 0,
                "error_code": exc.error_code,
                "message": exc.message,
            })

    receipt_path = os.path.join(real_stage, RECEIPT_FILENAME)
    receipt = {
        "schema_version": svg_audit.SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "receipt_type": "iconography-stage-receipt",
        "workspace_root": ws_real,
        "staging_dir": real_stage,
        "stage_dir": real_stage,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "allow_overwrite": bool(allow_overwrite),
        "allow_companion_raster": bool(allow_companion_raster),
        "allow_preserved_hazards": bool(allow_preserved_hazards),
        "commit_guarantee": COMMIT_GUARANTEE,
        "total_count": len(items_raw),
        "valid_count": valid_count,
        "blocked_count": blocked_count,
        "items": receipt_items,
    }
    ok_rec, rec_err = _safe_write_ledger(receipt_path, receipt)
    if not ok_rec:
        _cleanup_on_fatal()
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "stage-validate",
            "status": "FAILED_VERIFICATION",
            "error_code": "IO_COMMIT_ABORTED",
            "exit_code": svg_audit.EXIT_IO_FAILED,
            "live_files_touched": 0,
            "total_count": len(items_raw),
            "valid_count": 0,
            "blocked_count": len(items_raw),
            "staging_dir": real_stage,
            "stage_dir": real_stage,
            "receipt_path": None,
            "commit_guarantee": COMMIT_GUARANTEE,
            "ledger": receipt_items,
            "items": receipt_items,
            "message": f"Failed writing stage receipt: {rec_err}",
        }

    all_ok = blocked_count == 0
    if all_ok:
        top_status = "OK"
        top_error: Optional[str] = None
        top_exit = svg_audit.EXIT_OK
    elif valid_count == 0 and precondition_codes:
        top_status = "BLOCKED_PRECONDITION"
        top_error = precondition_codes[0]
        top_exit = svg_audit.EXIT_BLOCKED
    else:
        top_status = "FAILED_VERIFICATION"
        top_error = precondition_codes[0] if precondition_codes else "VALIDATION_FAILED"
        top_exit = svg_audit.EXIT_FINDINGS

    return {
        "schema_version": svg_audit.SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "subcommand": "stage-validate",
        "status": top_status,
        "error_code": top_error,
        "exit_code": top_exit,
        "live_files_touched": 0,
        "total_count": len(items_raw),
        "valid_count": valid_count,
        "blocked_count": blocked_count,
        "staging_dir": real_stage,
        "stage_dir": real_stage,
        "receipt_path": receipt_path,
        "commit_guarantee": COMMIT_GUARANTEE,
        "ledger": receipt_items,
        "items": receipt_items,
    }


def _resolve_authorized_overwrites(
    authorized_targets: Optional[Sequence[str]],
    workspace_root: str,
) -> Set[str]:
    out: Set[str] = set()
    if not authorized_targets:
        return out
    for raw in authorized_targets:
        if not raw or not str(raw).strip():
            continue
        for token in str(raw).split(","):
            part = token.strip()
            if not part:
                continue
            try:
                res = svg_audit.resolve_contained_path(part, workspace_root, must_exist=False, expect_file=True)
                out.add(_norm_key(res))
            except svg_audit.AuditAbort:
                continue
    return out


def commit_stage(
    stage_dir: Optional[str] = None,
    *,
    workspace_root: str,
    staging_dir: Optional[str] = None,
    policy: str = "atomic-all",
    confirm_partial_commit: bool = False,
    authorized_overwrite_targets: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Commit validated staged items to workspace using per-file os.replace() + rollback."""
    effective_stage_arg = staging_dir if staging_dir is not None else stage_dir

    def _blocked_cm(code: str, msg: str, exit_c: int = svg_audit.EXIT_BLOCKED, st_p: Optional[str] = None) -> Dict[str, Any]:
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "commit",
            "status": "BLOCKED_PRECONDITION" if exit_c != svg_audit.EXIT_IO_FAILED else "FAILED_VERIFICATION",
            "error_code": code,
            "exit_code": exit_c,
            "policy": policy,
            "staging_dir": st_p,
            "commit_guarantee": COMMIT_GUARANTEE,
            "compensating_rollback_attempted": False,
            "rollback_incomplete": False,
            "committed_count": 0,
            "failed_count": 0,
            "rolled_back_count": 0,
            "ledger_path": None,
            "ledger": [],
            "items": [],
            "message": msg,
        }

    if policy not in ("atomic-all", "commit-valid-with-ledger"):
        return _blocked_cm("INVALID_POLICY", f"Unsupported policy '{policy}'.", svg_audit.EXIT_USAGE)

    try:
        abs_stage, real_stage, ws_real = _validate_staging_dir(
            effective_stage_arg,
            workspace_root,
            allow_create=False,
            must_exist=True,
        )
        assert ws_real is not None
        receipt = _load_and_verify_receipt(abs_stage, real_stage, ws_real)
    except svg_audit.AuditAbort as exc:
        return _blocked_cm(exc.error_code, exc.message, svg_audit.EXIT_BLOCKED)

    authorized_set = _resolve_authorized_overwrites(authorized_overwrite_targets, ws_real)
    receipt_allow_overwrite = bool(receipt.get("allow_overwrite", False))
    items: List[Dict[str, Any]] = receipt["items"]
    ledger_entries: List[Dict[str, Any]] = []
    ready_to_commit: List[Tuple[Dict[str, Any], bytes, Optional[bytes], bool, Optional[str]]] = []
    preflight_failures = 0
    preflight_error_codes: List[str] = []

    # Phase 1: Preflight ALL items before ANY live write (Halt-Before-First-Overwrite)
    for item in items:
        item_id = str(item.get("item_id", ""))
        target_raw = str(item.get("target_rel_path") or item.get("target_path") or "")
        staged_raw = item.get("staged_file")
        if not item.get("validation_ok") or not staged_raw:
            preflight_failures += 1
            err_c = str(item.get("error_code") or "VALIDATION_FAILED")
            preflight_error_codes.append(err_c)
            d_state = "SKIPPED_BLOCKED" if err_c in PRECONDITION_ERROR_CODES else "SKIPPED_FAILED"
            ledger_entries.append({
                "item_id": item_id,
                "target_rel_path": target_raw,
                "target_path": target_raw,
                "disk_state": d_state,
                "error_code": err_c,
                "committed_sha256": None,
                "error_detail": item.get("message") or "Item failed stage validation.",
            })
            continue

        try:
            if not svg_audit.ITEM_ID_RE.match(item_id):
                raise svg_audit.AuditAbort("PATH_VIOLATION", f"Invalid receipt item_id '{item_id}'.")
            resolved_target = svg_audit.resolve_contained_path(
                str(item.get("target_path") or target_raw), ws_real, must_exist=False, expect_file=True
            )
            rel_path = _rel_display_path(resolved_target, ws_real, target_raw)
            resolved_staged = svg_audit.resolve_contained_path(
                str(staged_raw), real_stage, must_exist=True, expect_file=True
            )
            staged_bytes = svg_audit.read_bounded_bytes(resolved_staged, svg_audit.MAX_INPUT_BYTES)
            actual_cand_sha = _sha256_bytes(staged_bytes)
            if actual_cand_sha != item.get("candidate_sha256"):
                raise svg_audit.AuditAbort(
                    "HASH_MISMATCH",
                    f"Staged file integrity mismatch for '{item_id}'.",
                    target=resolved_staged,
                )

            target_exists = os.path.lexists(resolved_target)
            backup_bytes: Optional[bytes] = None
            backup_sha: Optional[str] = None
            if target_exists:
                if svg_audit.is_reparse_or_symlink(resolved_target) or not os.path.isfile(resolved_target):
                    raise svg_audit.AuditAbort(
                        "PATH_VIOLATION",
                        f"Refusing to overwrite symlink, reparse point, or non-regular target '{rel_path}'.",
                    )
                if not receipt_allow_overwrite or not bool(item.get("overwrite_authorized", False)):
                    raise svg_audit.AuditAbort(
                        "AUTHORIZATION_REQUIRED",
                        f"Overwrite of existing file '{rel_path}' lacked stage-time overwrite authorization.",
                        target=rel_path,
                    )
                if not authorized_set or _norm_key(resolved_target) not in authorized_set:
                    raise svg_audit.AuditAbort(
                        "AUTHORIZATION_REQUIRED",
                        f"Overwrite of existing file '{rel_path}' requires explicit listing in --authorized-overwrite-targets.",
                        target=rel_path,
                    )
                backup_bytes = svg_audit.read_bounded_bytes(resolved_target, svg_audit.MAX_INPUT_BYTES)
                backup_sha = _sha256_bytes(backup_bytes)
                expected_sha = item.get("expected_sha256_of_existing")
                if expected_sha is None:
                    expected_sha = item.get("expected_baseline_sha256")
                if expected_sha is None or backup_sha != expected_sha:
                    raise svg_audit.AuditAbort(
                        "HASH_MISMATCH",
                        f"TOCTOU baseline hash mismatch on '{rel_path}'.",
                        target=rel_path,
                    )
            else:
                expected_sha = item.get("expected_sha256_of_existing")
                if expected_sha is None:
                    expected_sha = item.get("expected_baseline_sha256")
                if expected_sha is not None:
                    raise svg_audit.AuditAbort(
                        "HASH_MISMATCH",
                        f"Expected baseline file '{rel_path}' no longer exists.",
                        target=rel_path,
                    )

            ready_to_commit.append((
                {**item, "target_path": resolved_target, "target_rel_path": rel_path, "staged_file": resolved_staged},
                staged_bytes,
                backup_bytes,
                target_exists,
                backup_sha,
            ))
            ledger_entries.append({
                "item_id": item_id,
                "target_rel_path": rel_path,
                "target_path": resolved_target,
                "disk_state": "UNTOUCHED",
                "error_code": None,
                "committed_sha256": None,
                "error_detail": None,
            })
        except svg_audit.AuditAbort as exc:
            preflight_failures += 1
            preflight_error_codes.append(exc.error_code)
            ledger_entries.append({
                "item_id": item_id,
                "target_rel_path": target_raw.replace("\\", "/"),
                "target_path": target_raw,
                "disk_state": "SKIPPED_BLOCKED",
                "error_code": exc.error_code,
                "committed_sha256": None,
                "error_detail": exc.message,
            })

    ledger_path = os.path.join(real_stage, LEDGER_FILENAME)

    def _finish_preflight_halt(top_status: str, top_code: str, top_exit: int) -> Dict[str, Any]:
        ok_led, led_err = _safe_write_ledger(ledger_path, {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "policy": policy,
            "commit_guarantee": COMMIT_GUARANTEE,
            "compensating_rollback_attempted": False,
            "rollback_incomplete": False,
            "ledger": ledger_entries,
        })
        if not ok_led:
            return {
                "schema_version": svg_audit.SCHEMA_VERSION,
                "tool": TOOL_NAME,
                "subcommand": "commit",
                "status": "FAILED_VERIFICATION",
                "error_code": "IO_COMMIT_ABORTED",
                "exit_code": svg_audit.EXIT_IO_FAILED,
                "policy": policy,
                "staging_dir": real_stage,
                "commit_guarantee": COMMIT_GUARANTEE,
                "compensating_rollback_attempted": False,
                "rollback_incomplete": False,
                "committed_count": 0,
                "failed_count": preflight_failures,
                "rolled_back_count": 0,
                "ledger_path": ledger_path,
                "ledger": ledger_entries,
                "items": ledger_entries,
                "message": f"Failed persisting commit ledger: {led_err}",
            }
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "commit",
            "status": top_status,
            "error_code": top_code,
            "exit_code": top_exit,
            "policy": policy,
            "staging_dir": real_stage,
            "commit_guarantee": COMMIT_GUARANTEE,
            "compensating_rollback_attempted": False,
            "rollback_incomplete": False,
            "committed_count": 0,
            "failed_count": preflight_failures,
            "rolled_back_count": 0,
            "ledger_path": ledger_path,
            "ledger": ledger_entries,
            "items": ledger_entries,
        }

    # Enforce Halt-Before-First-Overwrite on atomic-all
    if policy == "atomic-all" and preflight_failures > 0:
        has_precond = any(c in PRECONDITION_ERROR_CODES for c in preflight_error_codes)
        if has_precond:
            top_code = next(c for c in preflight_error_codes if c in PRECONDITION_ERROR_CODES)
            return _finish_preflight_halt("BLOCKED_PRECONDITION", top_code, svg_audit.EXIT_BLOCKED)
        return _finish_preflight_halt("BLOCKED_PRECONDITION", "PREFLIGHT_ABORT", svg_audit.EXIT_BLOCKED)

    # Partial commit policy gates
    if policy == "commit-valid-with-ledger" and preflight_failures > 0:
        if not ready_to_commit:
            has_precond = any(c in PRECONDITION_ERROR_CODES for c in preflight_error_codes)
            if has_precond:
                top_code = next(c for c in preflight_error_codes if c in PRECONDITION_ERROR_CODES)
                return _finish_preflight_halt("BLOCKED_PRECONDITION", top_code, svg_audit.EXIT_BLOCKED)
            return _finish_preflight_halt("FAILED_VERIFICATION", "VALIDATION_FAILED", svg_audit.EXIT_FINDINGS)
        if not confirm_partial_commit:
            return _finish_preflight_halt("BLOCKED_PRECONDITION", "AUTHORIZATION_REQUIRED", svg_audit.EXIT_BLOCKED)

    # Commit step: Same-dir temp + fsync + os.replace() with backward compensating rollback
    # Stack stores: (target_path, backup_bytes, existed, item_id, backup_sha, new_sha, created_dirs)
    committed_stack: List[Tuple[str, Optional[bytes], bool, str, Optional[str], str, List[str]]] = []
    ledger_by_id = {le["item_id"]: le for le in ledger_entries}
    rollback_incomplete = False

    def _run_rollback(reason_msg: str) -> Dict[str, Any]:
        nonlocal rollback_incomplete
        for target_path, backup_bytes, existed, item_id, backup_sha, new_sha, created_dirs in reversed(committed_stack):
            try:
                if existed and backup_bytes is not None:
                    _write_file_fsync(target_path, backup_bytes)
                    ledger_by_id[item_id]["committed_sha256"] = backup_sha
                elif not existed:
                    if os.path.lexists(target_path):
                        os.unlink(target_path)
                    for d in reversed(created_dirs):
                        try:
                            os.rmdir(d)
                        except OSError:
                            break
                    ledger_by_id[item_id]["committed_sha256"] = None
                ledger_by_id[item_id]["disk_state"] = "STAGED_ROLLED_BACK"
                ledger_by_id[item_id]["error_code"] = "IO_COMMIT_ABORTED"
                ledger_by_id[item_id]["error_detail"] = "Rolled back after mid-commit I/O failure."
            except OSError as rb_exc:
                rollback_incomplete = True
                ledger_by_id[item_id]["disk_state"] = "ROLLBACK_FAILED"
                ledger_by_id[item_id]["error_code"] = "IO_ROLLBACK_FAILED"
                ledger_by_id[item_id]["committed_sha256"] = new_sha
                ledger_by_id[item_id]["error_detail"] = f"Rollback failed: {rb_exc}"

        actual_committed = sum(
            1 for le in ledger_entries if le["disk_state"] in ("COMMITTED", "ROLLBACK_FAILED")
        )
        rolled_back = sum(1 for le in ledger_entries if le["disk_state"] == "STAGED_ROLLED_BACK")
        _safe_write_ledger(ledger_path, {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "policy": policy,
            "commit_guarantee": COMMIT_GUARANTEE,
            "compensating_rollback_attempted": True,
            "rollback_incomplete": rollback_incomplete,
            "ledger": ledger_entries,
        })
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "commit",
            "status": "FAILED_VERIFICATION",
            "error_code": "IO_ROLLBACK_FAILED" if rollback_incomplete else "IO_COMMIT_ABORTED",
            "exit_code": svg_audit.EXIT_IO_FAILED,
            "policy": policy,
            "staging_dir": real_stage,
            "commit_guarantee": COMMIT_GUARANTEE,
            "compensating_rollback_attempted": True,
            "rollback_incomplete": rollback_incomplete,
            "committed_count": actual_committed,
            "failed_count": preflight_failures,
            "rolled_back_count": rolled_back,
            "ledger_path": ledger_path,
            "ledger": ledger_entries,
            "items": ledger_entries,
            "message": reason_msg,
        }

    for meta, new_bytes, backup_bytes, existed, backup_sha in ready_to_commit:
        target_path = meta["target_path"]
        item_id = meta["item_id"]
        new_sha = _sha256_bytes(new_bytes)
        created_dirs: List[str] = []
        try:
            # Final TOCTOU reparse/containment check on target & ancestors right before os.replace()
            svg_audit.check_ancestors_no_reparse(target_path, stop_at=ws_real)
            parent = os.path.dirname(target_path)
            if parent:
                created_dirs = _makedirs_tracked(parent, ws_real)
            _write_file_fsync(target_path, new_bytes)
            committed_stack.append((target_path, backup_bytes, existed, item_id, backup_sha, new_sha, created_dirs))
            ledger_by_id[item_id]["disk_state"] = "COMMITTED"
            ledger_by_id[item_id]["committed_sha256"] = new_sha
            ledger_by_id[item_id]["error_code"] = None
            ledger_by_id[item_id]["error_detail"] = None
        except (OSError, svg_audit.AuditAbort) as exc:
            # Clean up any newly created empty parent dirs on the failed write itself
            for d in reversed(created_dirs):
                try:
                    os.rmdir(d)
                except OSError:
                    break
            if isinstance(exc, svg_audit.AuditAbort):
                ledger_by_id[item_id]["disk_state"] = "SKIPPED_BLOCKED"
                ledger_by_id[item_id]["error_code"] = exc.error_code
                ledger_by_id[item_id]["error_detail"] = exc.message
                return _run_rollback(exc.message)
            ledger_by_id[item_id]["disk_state"] = "IO_ABORTED"
            ledger_by_id[item_id]["error_code"] = "IO_COMMIT_ABORTED"
            ledger_by_id[item_id]["error_detail"] = str(exc)
            return _run_rollback(str(exc))

    ok_led, led_err = _safe_write_ledger(ledger_path, {
        "schema_version": svg_audit.SCHEMA_VERSION,
        "policy": policy,
        "commit_guarantee": COMMIT_GUARANTEE,
        "compensating_rollback_attempted": False,
        "rollback_incomplete": False,
        "ledger": ledger_entries,
    })
    if not ok_led:
        return _run_rollback(f"Post-commit ledger write failure: {led_err}")

    committed_count = sum(1 for le in ledger_entries if le["disk_state"] == "COMMITTED")
    if preflight_failures > 0 and committed_count > 0:
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "commit",
            "status": "COMPLETED_PARTIAL",
            "error_code": None,
            "exit_code": svg_audit.EXIT_PARTIAL,
            "policy": policy,
            "staging_dir": real_stage,
            "commit_guarantee": COMMIT_GUARANTEE,
            "compensating_rollback_attempted": False,
            "rollback_incomplete": False,
            "committed_count": committed_count,
            "failed_count": preflight_failures,
            "rolled_back_count": 0,
            "ledger_path": ledger_path,
            "ledger": ledger_entries,
            "items": ledger_entries,
        }

    return {
        "schema_version": svg_audit.SCHEMA_VERSION,
        "tool": TOOL_NAME,
        "subcommand": "commit",
        "status": "OK",
        "error_code": None,
        "exit_code": svg_audit.EXIT_OK,
        "policy": policy,
        "staging_dir": real_stage,
        "commit_guarantee": COMMIT_GUARANTEE,
        "compensating_rollback_attempted": False,
        "rollback_incomplete": False,
        "committed_count": committed_count,
        "failed_count": 0,
        "rolled_back_count": 0,
        "ledger_path": ledger_path,
        "ledger": ledger_entries,
        "items": ledger_entries,
    }


def cleanup_stage(
    stage_dir: Optional[str] = None,
    *,
    workspace_root: Optional[str] = None,
    staging_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Receipt-verified, overlap-checked, TOCTOU-rechecked removal of a staging directory."""
    effective_stage_arg = staging_dir if staging_dir is not None else stage_dir
    try:
        abs_stage, real_stage, ws_real = _validate_staging_dir(
            effective_stage_arg,
            workspace_root,
            allow_create=False,
            must_exist=True,
        )
        receipt = _load_and_verify_receipt(abs_stage, real_stage, ws_real)
        # Verify every staged_file listed in receipt is strictly contained within real_stage
        for item in receipt.get("items", []):
            sf = item.get("staged_file")
            if sf is not None:
                svg_audit.resolve_contained_path(str(sf), real_stage, must_exist=False, expect_file=True)

        # Re-validate immediately before destructive removal to reduce TOCTOU window
        if svg_audit.is_reparse_or_symlink(abs_stage) or _norm_key(abs_stage) != _norm_key(real_stage):
            raise svg_audit.AuditAbort("PATH_VIOLATION", f"Stage directory failed pre-delete reparse/canonical check: '{abs_stage}'.")
        receipt_path = os.path.join(abs_stage, RECEIPT_FILENAME)
        if svg_audit.is_reparse_or_symlink(receipt_path) or not os.path.isfile(receipt_path):
            raise svg_audit.AuditAbort("PATH_VIOLATION", "Stage receipt failed pre-delete verification.")

        shutil.rmtree(abs_stage)
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "cleanup-stage",
            "status": "OK",
            "error_code": None,
            "exit_code": svg_audit.EXIT_OK,
            "removed_dir": abs_stage,
        }
    except svg_audit.AuditAbort as exc:
        return {
            "schema_version": svg_audit.SCHEMA_VERSION,
            "tool": TOOL_NAME,
            "subcommand": "cleanup-stage",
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
            "subcommand": "cleanup-stage",
            "status": "FAILED_VERIFICATION",
            "error_code": "IO_COMMIT_ABORTED",
            "exit_code": svg_audit.EXIT_IO_FAILED,
            "removed_dir": None,
            "message": f"Filesystem I/O error removing staging directory: {exc}",
        }


def _emit(result: Dict[str, Any], as_json: bool) -> int:
    if as_json:
        sys.stdout.write(json.dumps(result, indent=2) + "\n")
    else:
        sys.stdout.write(
            f"[{TOOL_NAME} {result.get('subcommand')}] status={result.get('status')} "
            f"exit={result.get('exit_code')}\n"
        )
        st = result.get("staging_dir") or result.get("stage_dir")
        if st:
            sys.stdout.write(f"  staging_dir: {st}\n")
        if result.get("removed_dir"):
            sys.stdout.write(f"  removed_dir: {result['removed_dir']}\n")
        if result.get("error_code"):
            sys.stdout.write(f"  error_code: {result['error_code']} {result.get('message', '')}\n")
    return int(result.get("exit_code", svg_audit.EXIT_OK))


def _build_parser() -> _JsonAwareArgumentParser:
    p = _JsonAwareArgumentParser(prog="svg_stage.py", description="Controlled SVG staging and atomic commit utility.")
    sub = p.add_subparsers(dest="subcommand", required=True)

    sv = sub.add_parser("stage-validate", help="Stage and validate candidates without touching live targets.")
    sv.add_argument("--manifest", required=True, help="JSON manifest describing candidate items.")
    sv.add_argument("--workspace-root", required=True)
    sv.add_argument("--staging-dir", "--stage-dir", dest="staging_dir", default=None)
    sv.add_argument("--edit-mode", "--default-mode", dest="edit_mode", choices=VALID_EDIT_MODES, default="create")
    sv.add_argument("--allow-overwrite", action="store_true")
    sv.add_argument("--allow-companion-raster", action="store_true")
    sv.add_argument("--allow-preserved-hazards", action="store_true")
    sv.add_argument("--allow-w3c-doctype-strip", action="store_true")
    sv.add_argument("--profile", choices=svg_audit.VALID_PROFILES, default="p1")
    sv.add_argument("--baseline", choices=svg_audit.VALID_BASELINES, default="auto")
    sv.add_argument("--json", action="store_true")

    sc = sub.add_parser("commit", help="Commit a validated stage directory to workspace targets.")
    sc.add_argument("--staging-dir", "--stage-dir", dest="staging_dir", required=True)
    sc.add_argument("--workspace-root", required=True)
    sc.add_argument("--policy", choices=("atomic-all", "commit-valid-with-ledger"), default="atomic-all")
    sc.add_argument("--confirm-partial-commit", action="store_true")
    sc.add_argument("--authorized-overwrite-targets", nargs="*", default=None)
    sc.add_argument("--json", action="store_true")

    cl = sub.add_parser("cleanup-stage", help="Sentinel-gated removal of a staging directory.")
    cl.add_argument("pos_staging_dir", nargs="?", default=None, help="Staging directory path (or pass --staging-dir).")
    cl.add_argument("--staging-dir", "--stage-dir", dest="staging_dir", default=None)
    cl.add_argument("--workspace-root", default=None)
    cl.add_argument("--json", action="store_true")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw_argv = list(argv) if argv is not None else sys.argv[1:]
    want_json = "--json" in raw_argv
    parser = _build_parser()
    try:
        args = parser.parse_args(raw_argv)
    except _CliUsageError as exc:
        subcmd = raw_argv[0] if raw_argv and not raw_argv[0].startswith("-") else "cli"
        if want_json:
            return _emit(
                {
                    "schema_version": svg_audit.SCHEMA_VERSION,
                    "tool": TOOL_NAME,
                    "subcommand": subcmd,
                    "status": "BLOCKED_PRECONDITION",
                    "error_code": "USAGE_ERROR",
                    "exit_code": svg_audit.EXIT_USAGE,
                    "commit_guarantee": COMMIT_GUARANTEE,
                    "message": str(exc),
                },
                True,
            )
        sys.stderr.write(f"{TOOL_NAME}: error: {exc}\n")
        return svg_audit.EXIT_USAGE
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else svg_audit.EXIT_USAGE
        return svg_audit.EXIT_OK if code == 0 else svg_audit.EXIT_USAGE

    if args.subcommand == "stage-validate":
        try:
            svg_audit.validate_lexical_path(args.manifest)
            _validate_workspace_root(args.workspace_root)
            m_resolved = svg_audit.resolve_contained_path(args.manifest, None, must_exist=True, expect_file=True)
            m_raw = svg_audit.read_bounded_bytes(m_resolved, svg_audit.MAX_INPUT_BYTES)
            manifest = json.loads(m_raw.decode("utf-8"))
            if not isinstance(manifest, dict):
                raise svg_audit.AuditAbort("TYPE_MISMATCH", "Manifest root must be a JSON object.")
        except (svg_audit.AuditAbort, json.JSONDecodeError, UnicodeDecodeError) as exc:
            err_code = exc.error_code if isinstance(exc, svg_audit.AuditAbort) else "TYPE_MISMATCH"
            res = {
                "schema_version": svg_audit.SCHEMA_VERSION,
                "tool": TOOL_NAME,
                "subcommand": "stage-validate",
                "status": "BLOCKED_PRECONDITION",
                "error_code": err_code,
                "exit_code": svg_audit.EXIT_BLOCKED,
                "live_files_touched": 0,
                "total_count": 0,
                "valid_count": 0,
                "blocked_count": 0,
                "staging_dir": None,
                "commit_guarantee": COMMIT_GUARANTEE,
                "ledger": [],
                "message": str(exc),
            }
            return _emit(res, args.json)
        res = stage_validate(
            manifest,
            workspace_root=args.workspace_root,
            staging_dir=args.staging_dir,
            allow_overwrite=args.allow_overwrite,
            allow_companion_raster=args.allow_companion_raster,
            allow_preserved_hazards=args.allow_preserved_hazards,
            allow_w3c_doctype_strip=args.allow_w3c_doctype_strip,
            profile=args.profile,
            baseline=args.baseline,
            edit_mode=args.edit_mode,
        )
        return _emit(res, args.json)

    if args.subcommand == "commit":
        res = commit_stage(
            staging_dir=args.staging_dir,
            workspace_root=args.workspace_root,
            policy=args.policy,
            confirm_partial_commit=args.confirm_partial_commit,
            authorized_overwrite_targets=args.authorized_overwrite_targets,
        )
        return _emit(res, args.json)

    if args.subcommand == "cleanup-stage":
        target_stage = args.staging_dir if args.staging_dir is not None else args.pos_staging_dir
        if target_stage is None:
            if want_json:
                return _emit(
                    {
                        "schema_version": svg_audit.SCHEMA_VERSION,
                        "tool": TOOL_NAME,
                        "subcommand": "cleanup-stage",
                        "status": "BLOCKED_PRECONDITION",
                        "error_code": "USAGE_ERROR",
                        "exit_code": svg_audit.EXIT_USAGE,
                        "commit_guarantee": COMMIT_GUARANTEE,
                        "message": "cleanup-stage requires --staging-dir <dir>.",
                    },
                    True,
                )
            sys.stderr.write(f"{TOOL_NAME}: error: cleanup-stage requires --staging-dir <dir>.\n")
            return svg_audit.EXIT_USAGE
        res = cleanup_stage(staging_dir=target_stage, workspace_root=args.workspace_root)
        return _emit(res, args.json)

    return svg_audit.EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
