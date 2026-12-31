# ICONOGRAPHY Layer B — Optional Python Execution Utilities

Layer B provides three standalone, offline, standard-library-only Python utilities that strengthen deterministic SVG security scanning, isolated preview sanitization, and controlled staging/commit workflows.

> **Optional by design:** Layer A (Universal Core Markdown instructions and workflows) remains conceptually and operationally independent of Python. If Python is unavailable or below the minimum version floor, agents fall back to Layer A manual inspection workflows with explicit capability-gap disclosure.

## Topology

This directory intentionally contains exactly three Python scripts plus this documentation file (zero external packages, zero network calls, zero fourth helper module):

| Script | Role | Writes Allowed |
|---|---|---|
| `svg_audit.py` | Read-only structural, security, engineering, diff, outline, and batch auditor (also hosts shared internal helpers) | **None** (strictly zero-write) |
| `svg_preview_sanitize.py` | Isolated OS-temp-only preview sanitizer with mandatory strict re-audit | Dedicated OS temp subdirectory only (source never mutated) |
| `svg_stage.py` | Controlled staging, preflight validation, same-dir `os.replace()` commit, compensating rollback, and receipt-verified cleanup | Validated `--staging-dir` & explicitly authorized workspace targets |

All three scripts set `sys.dont_write_bytecode = True` before importing sibling modules. Invoke them with `python3 -B` to prevent `__pycache__/` or `.pyc` artifacts.

## Runtime Floor & Capability Probing (`EXEC-01..03`)

- **Minimum runtime:** Python `>= 3.10.3` and Expat `>= 2.4.0`.
- **Zero third-party dependencies:** Standard library only; never run `pip install`.
- **Feature-guarded APIs:** `SetBillionLaughsAttackProtectionMaximumAmplification` and `os.path.isjunction` are probed dynamically via `hasattr`/`getattr`. When absent (for example, `isjunction` on Linux/macOS or older Python builds without Expat amplification controls), `svg_audit.py` records actual runtime flags inside `context.runtime_capabilities`.

Quick read-only environment probe:

```bash
python3 -B -c "
import os, sys, tempfile, xml.parsers.expat as expat
p = expat.ParserCreate('UTF-8', ' ')
print({
    'python': '.'.join(map(str, sys.version_info[:3])),
    'expat': getattr(expat, 'EXPAT_VERSION', 'unknown'),
    'has_param_entity': hasattr(p, 'SetParamEntityParsing'),
    'has_billion_laughs': hasattr(p, 'SetBillionLaughsAttackProtectionMaximumAmplification'),
    'has_isjunction': callable(getattr(os.path, 'isjunction', None)),
    'tempdir': tempfile.gettempdir(),
})
"
```

## Exit Codes & Verdict Contract

| Exit Code | Meaning | Typical Trigger |
|---|---|---|
| `0` | OK / Advisory-only | `CLEAN` audit (`NO_DEFECTS_FOUND`), benign preserved SMIL or `LEGACY_BENIGN_CDATA` in `edit\|repair\|audit\|optimize`, clean sanitize/stage/commit/cleanup |
| `2` | Findings / Hazards / Failed Verification | `Blocking` or `Major` structural/engineering defects (`ENG-04..16`, `VIS-03`), `XML_SYNTAX_ERROR`, `SAFE-05` active hazards (including hostile SMIL/CSS/`xml:base`), `<image>`/`data:`/CDATA in `create\|vary\|batch`, out-of-scope `diff` mutations, zero-item `commit-valid-with-ledger` defect halt |
| `3` | Blocked Precondition (`BLOCKED_PRECONDITION`) | `DTD_FORBIDDEN`, `TYPE_MISMATCH`, `RESOURCE_LIMIT_EXCEEDED`, `CIRCULAR_REFERENCE`, `PATH_VIOLATION`, `HASH_MISMATCH`, `AUTHORIZATION_REQUIRED`, `PREVIEW_BLOCKED_UNSAFE`, `atomic-all` preflight halt |
| `4` | Completed Partial (`COMPLETED_PARTIAL`) | `svg_stage.py commit --policy commit-valid-with-ledger --confirm-partial-commit` committed `>= 1` valid item alongside skipped/failed items |
| `5` | I/O Commit Aborted (`FAILED_VERIFICATION`) | Filesystem write/cleanup `OSError`/`PermissionError` during `svg_stage.py` (`stage-validate`, `commit` mid-commit/ledger write, `cleanup-stage`) or `svg_preview_sanitize.py` (`sanitize-preview`, `cleanup`), triggering compensating rollback on commit (`IO_COMMIT_ABORTED` or `IO_ROLLBACK_FAILED`) |
| `64` | CLI Usage Error (`USAGE_ERROR`) | Missing required flags, missing arguments, or invalid argument choices (emits structured JSON `error_code: "USAGE_ERROR"` when `--json` is passed) |

- `asset_audit_verdict` is strictly one of: `CLEAN`, `DEFECTS_FOUND`, `HAZARD_DETECTED`, `DEFECTS_AND_HAZARDS`, or `null` (pre-audit halts where `exit_code == 3`).
- `outcome_state` is strictly one of the 5 canonical tokens: `VERIFIED_COMPLETE`, `VERIFIED_WITH_CAPABILITY_GAPS`, `FAILED_VERIFICATION`, `BLOCKED_PRECONDITION`, or `COMPLETED_PARTIAL`.

## CLI Usage & Canonical Contracts (`schema_version: "1.0.0"`)

### 1. `svg_audit.py`

```bash
# Audit one or more SVG files with workspace containment
python3 -B iconography/scripts/svg_audit.py check assets/home.svg assets/menu.svg \
  --workspace-root . --profile p1 --baseline auto --mode audit --json

# Audit from stdin
printf '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="12" height="12"/></svg>' \
  | python3 -B iconography/scripts/svg_audit.py check --stdin --stdin-name sample.svg --json

# Compact AST outline (with security/bounds/sprite enforcement and hazards_count)
python3 -B iconography/scripts/svg_audit.py outline assets/home.svg --workspace-root . --json

# Structural AST, text, CDATA, PI, comment, and line diff with authorized change set
python3 -B iconography/scripts/svg_audit.py diff baseline.svg candidate.svg \
  --workspace-root . --change-set-targets label-node --json

# Bounded batch check (<= 100 files, <= 25 MiB) via paths or shared manifest
python3 -B iconography/scripts/svg_audit.py batch-check --manifest plan.json --workspace-root . --json
```

Key flags & rules:
- `--profile p1|p2|p3`, `--baseline auto|strict11|modern` (`auto` resolves to `strict11` for `p1`, `modern` for `p2|p3`).
- `--mode create|edit|vary|batch|repair|audit|optimize`.
- `--allow-w3c-doctype-strip`: opt-in stripping of closed-allowlist uppercase `<!DOCTYPE svg PUBLIC ...>` entity-free W3C SVG 1.0/1.1 declarations only. Lowercase variants, internal subsets, and `<!ENTITY>` remain unconditionally blocked.
- `--unexpanded-ast-on-cycle`: returns bounded unexpanded AST with `unexpanded_ast_only: true`, `error_code: "CIRCULAR_REFERENCE"`, and `cycle_chain[]`.
- Extensionless paths, non-`.svg` files, and XML declaration `encoding="..."` mismatches against decoded bytes fail closed with `TYPE_MISMATCH` (`exit=3`).

Key JSON envelope fields (`check` / multi-file):
- Top-level: `schema_version`, `tool`, `subcommand`, `status`, `error_code`, `exit_code`, `resolved_baseline`, `asset_audit_verdict`, `outcome_state`, `preview_quarantine_required`
- Metadata: `file`, `input_sha256`, `dtd_stripped`, `encoding` (`{detected, bytes}`), `context` (`{profile, baseline, mode, min_size_px, embed_context, workspace_root, allow_w3c_doctype_strip, runtime_capabilities}`), `ast_summary` (`{ast_elements, expanded_elements_estimate, defined_ids_count, defined_ids, transform_max_depth, editor_namespaces, raster_images_count, doctype_virtually_stripped, viewBox, width, height, preview_quarantine_required}`), `unexpanded_ast_only`, `cycle_chain`
- `findings[]`: `id`, `severity` (`Blocking|Major|Advisory`), `layer` (`int`: `1|2`), `rule_id`, `code`, `error_code`, `target`, `file`, `line`, `column`, `message`, `rendering_risk_flag` (`bool`)
- `hazards[]`: `id`, `rule_id`, `vector`, `severity`, `target`, `file`, `line`, `column`, `message`, `quarantine_required` (`bool`)
- `diff` extra fields: `baseline_sha256`, `candidate_sha256`, `diff_mode` (`"structural-ast-and-line-diff"`), `identical_bytes`, `ast_identical`, `baseline_elements`, `candidate_elements`, `changed_line_count`, `changed_lines[]`, `out_of_scope_mutations[]`, `scope_covers[]` (9 scopes), `scope_excludes[]`, `baseline_audit_status`, `candidate_audit_status`, `comments_changed`, `processing_instructions_changed`
- `outline` extra fields: `outline[]`, `hazards_count`, `sprites_checked[]`
- `batch-check` extra fields: `total_bytes`, `item_count`, `items[]`, `cross_file_id_collisions[]`, `set_style_contract_summary`

### 2. `svg_preview_sanitize.py`

Produces an isolated, unique per-invocation sanitized copy (`<slug>.<pid>-<hex6>.sanitized-preview.svg`, prefixing `svg-` when the derived stem matches a Windows reserved device name) strictly inside a dedicated OS temp subdirectory (never overlapping `--workspace-root`, never mutating the source SVG, and never clobbering or deleting pre-existing files on failure) alongside a directory-bound `.iconography_preview_sentinel.json` (`schema_version`, `tool`, `ephemeral_out_dir`, digests) validated before `cleanup`.

Strips `<script>`, `<foreignObject>`, active elements, event handlers, SMIL elements (including `<discard>`), comments, PIs, CDATA wrappers, external/workspace sprite refs, CSS comments/escapes/`@import`/`@namespace`/`@font-face`/`cursor`/external or unclosed `url()`/malformed unclosed rules (while preserving `>` combinators and quoted braces such as `content: "}"`), deduplicates `href`+`xlink:href`, preserves logical mixed-content node order (`<text>A<tspan>B</tspan>C</text>`), preserves verified benign `data:image/{png,jpeg,webp}` rasters, structurally promotes `xmlns:xlink="http://www.w3.org/1999/xlink"`, writes to disk only after profile-agnostic strict `mode="audit"` (`--profile p3 --baseline modern`) re-audit passes `CLEAN`, and wraps pre-sanitize or re-audit blocks into `PREVIEW_BLOCKED_UNSAFE` (`exit=3`) with `cause_code`.

```bash
# Produce isolated preview copy from workspace file or stdin
python3 -B iconography/scripts/svg_preview_sanitize.py sanitize-preview assets/raw.svg \
  --workspace-root . --json

printf '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="10" height="10"/></svg>' \
  | python3 -B iconography/scripts/svg_preview_sanitize.py sanitize-preview --stdin --stdin-name sample.svg \
    --workspace-root . --json

# Remove ephemeral preview directory (requires sentinel file and non-overlap check)
python3 -B iconography/scripts/svg_preview_sanitize.py cleanup /tmp/iconography-preview-xxxxx \
  --workspace-root . --json
```

JSON output keys (`sanitize-preview`): `schema_version`, `tool`, `subcommand`, `status`, `error_code`, `exit_code`, (`cause_code` when blocked), `source_file`, `input_sha256`, `sanitized_preview_path`, `sanitized_sha256`, `ephemeral_out_dir`, `caveat` (`"sanitized-copy"`), `re_audit_verdict` (`"CLEAN"`), `re_audit_outcome` (`"VERIFIED_WITH_CAPABILITY_GAPS"`), `stripped_vectors[]`, `preserved_raster_images`, `source_mutated` (`false`).

### 3. `svg_stage.py`

Staged write workflow with zero live touches during `stage-validate` (automatically invalidating any pre-existing `_stage_receipt.json` / `_commit_ledger.json` when reusing `--staging-dir`), centralized path-overlap and unsafe-root rejection (forbidding `--staging-dir` equal to, nested inside, or enclosing `--workspace-root`, filesystem root, home directory, OS temp root, or enclosing `cwd`), bounded pre-decode/post-decode `candidate_bytes` checks, explicit overwrite & hazard-preservation authorization, TOCTOU SHA-256 verification, same-directory temp write + `fsync` + `os.replace()`, compensating rollback (including empty newly-created parent dirs) on mid-commit or ledger-write `OSError`, and receipt-bound TOCTOU-rechecked cleanup.

Every commit response explicitly records:
`"commit_guarantee": "per-file-os-replace-only (no multi-file OS transaction)"`.

```bash
# Stage & validate (live_files_touched == 0)
python3 -B iconography/scripts/svg_stage.py stage-validate \
  --workspace-root . --staging-dir /tmp/stage-01 --manifest plan.json \
  --edit-mode edit --allow-overwrite --json

# Atomic-all commit (halts before first overwrite if any item fails preflight)
python3 -B iconography/scripts/svg_stage.py commit \
  --workspace-root . --staging-dir /tmp/stage-01 --policy atomic-all \
  --authorized-overwrite-targets icons/check.svg --json

# Partial commit (returns exit 4 COMPLETED_PARTIAL when k >= 1 valid items commit)
python3 -B iconography/scripts/svg_stage.py commit \
  --workspace-root . --staging-dir /tmp/stage-01 --policy commit-valid-with-ledger \
  --confirm-partial-commit --json

# Receipt-verified cleanup (requires valid _stage_receipt.json bound to staging_dir & workspace_root)
python3 -B iconography/scripts/svg_stage.py cleanup-stage \
  --staging-dir /tmp/stage-01 --workspace-root . --json
```

Canonical manifest schema (`items[]`):
- `item_id`: strictly `^[A-Za-z0-9_-]{1,64}$`
- `target_rel_path`: workspace-contained relative `.svg` path (or `.png`/`.webp` when `--allow-companion-raster` is passed; compatibility fallback `target_path` accepted)
- `kind`: `"svg" | "png" | "webp"` (must match target extension when supplied)
- Exactly one of `candidate_bytes` (UTF-8 string or base64 with `"candidate_encoding": "base64"`, strictly bounded to `5 MiB` pre-decode and post-decode) or `candidate_path`
- `overwrite_authorized`: `bool` (required `true` alongside `--allow-overwrite` whenever target already exists)
- `expected_sha256`: 64-hex baseline SHA-256 or `null` (compatibility fallback `expected_baseline_sha256` accepted)
- Optional: `mode`, `profile`, `is_companion_raster`

Canonical `commit` `OUT-03` ledger keys & disk-state tokens:
- Top-level: `schema_version`, `tool`, `subcommand`, `status` (`OK|COMPLETED_PARTIAL|BLOCKED_PRECONDITION|FAILED_VERIFICATION`), `error_code`, `exit_code`, `policy`, `staging_dir`, `commit_guarantee`, `compensating_rollback_attempted` (`bool`), `rollback_incomplete` (`bool`), `committed_count`, `failed_count`, `rolled_back_count`, `ledger_path`, `ledger[]`.
- Per-item `ledger[]`: `item_id`, `target_rel_path`, `disk_state` (`COMMITTED`, `STAGED_ROLLED_BACK`, `ROLLBACK_FAILED`, `SKIPPED_BLOCKED`, `SKIPPED_FAILED`, `IO_ABORTED`, `UNTOUCHED`), `error_code`, `committed_sha256`, `error_detail`.

## Mode-Specific Security Policy (`HIGH-02` / `PRES-01`)

| Feature / Construct | `create \| vary \| batch` (New Outputs) | `edit \| repair \| audit \| optimize` (Existing Assets) |
|---|---|---|
| `<image>` element | `Blocking` (`SAFE-06`, `FORBIDDEN_IMAGE_IN_NEW_OUTPUT`, `exit=2`) | Verified `data:image/{png,jpeg,webp}` allowed as `Advisory` (`PRES-04`) |
| `data:` URI anywhere (`href`, `<feImage>`, CSS `url()`) | `Blocking` (`SAFE-04`, `FORBIDDEN_DATA_URI_IN_NEW_OUTPUT`, `exit=2`) | Verified `data:image/{png,jpeg,webp}` on `<image>`/`<feImage>` allowed; polyglot/SVG/active types `Blocking` `SAFE-05` |
| Transform nesting depth `> 2` | `Blocking` (`ENG-12`, `exit=2`) | `Advisory` / preserved (`PRES-01`) |
| Benign SMIL animation | `Blocking` (`ENG-16`, `exit=2`) | `Advisory` (`PRES-01`, `preview_quarantine_required: true`, `rendering_risk_flag: true`) |
| Benign `<style><![CDATA[...]]></style>` | `Blocking` (`SAFE-04`, `LEGACY_BENIGN_CDATA`, `exit=2`) | `Advisory` (`PRES-01`, `LEGACY_BENIGN_CDATA`, `exit=0`) |
| Active hazards (`<script>`, `on*`, `<discard>`, hostile SMIL, external URL, `xml:base`, HTML5 CDATA breakout) | `Blocking` `SAFE-05` (`HAZARD_DETECTED`, `exit=2`; refused by `svg_stage` / `svg_preview_sanitize`) | `Blocking` `SAFE-05` (`HAZARD_DETECTED`, `exit=2`; `svg_stage` requires `--edit-mode edit|repair|optimize --allow-preserved-hazards`) |

## Resource Ceilings

| Ceiling | Limit |
|---|---|
| Single SVG / candidate payload | `5 MiB` (`5,242,880 B`) |
| Single sprite file / cumulative sprites | `2 MiB` / `8 MiB` |
| Sprite files / hop depth | `16` / `4` |
| XML nesting depth | `64` |
| Raw AST elements / expanded DAG elements | `10,000` / `50,000` |
| Reference nesting depth | `16` |
| Attributes per element | `128` |
| Attribute value / `data:` href attribute | `256 KiB` / `1 MiB` |
| Total text + comment bytes | `4 MiB` |
| Root viewport axis / area | `8,192 px` / `16,777,216 px^2` |
| Filter `stdDeviation` / primitives / area multiplier | `256.0` / `64` / `16.0x` (omitted axis defaults to `120%`; sci-notation & `NaN`/`Inf` guarded) |
| Batch file count / cumulative bytes | `100` / `25 MiB` |
| Parse timeout / documented render timeout | `5,000 ms` / `15,000 ms` |

## Security Boundaries & Platform Limitations

- **XML / DTD hardening:** Prolog-scoped DTD scan plus fail-closed Expat handlers reject `<!DOCTYPE>`, `<!ENTITY>`, parameter entities, external entities, XML declaration encoding mismatches, and entity-amplification attacks before AST construction.
- **No dynamic evaluation or network access:** Scripts never execute embedded JS, CSS expressions, shell commands from SVG content, or network fetches.
- **Static analysis scope:** Layer B does not perform pixel rasterization, cross-browser layout comparison, font-shaping verification, or animated SMIL playback verification. Always check `checks_skipped[]`.
- **Platform validation boundaries:**
  - **Linux native (root & unprivileged `uid=1000`):** Verified live on Linux x86_64 (`Python 3.11.2`, `Expat 2.5.0`) including POSIX symlinks, real filesystem containment, CLI subprocesses, XML/CSS/SMIL parsing, deep static SVG geometry/engineering (`ENG-04..16`, `VIS-03`), and native unprivileged `uid=1000` `PermissionError` failures (unwritable `--out-dir`, preview cleanup, `--staging-dir`, `cleanup-stage`, pre-commit ledger write, mid-commit target parent with compensating rollback, and post-commit ledger write with compensating rollback in `tests/test_engineering_depth_and_eacces.py`).
  - **Mocked conditions:** Windows NTFS junctions/reparse points (`os.path.isjunction` / `st_file_attributes`) and mid-rollback secondary `OSError` (`IO_ROLLBACK_FAILED`) are validated via `unittest.mock.patch`.
  - **Native Windows & macOS:** Platform-gated tests (`@unittest.skipUnless(os.name == "nt", ...)` and `@unittest.skipUnless(sys.platform == "darwin", ...)`) are included in `tests/` and skip cleanly on Linux. Live execution on native Windows and macOS hosts was not performed in this Linux container.
- **Multi-file commit atomicity:** Each file swap uses same-directory temp write + `fsync` + `os.replace()`. Multi-file batches rely on preflight halt and backward compensating rollback, not an OS-level multi-file filesystem transaction.

## Optional External Renderer Smoke & Companion Export Recipes (`SAFE-03` / `PORT-03`)

External rasterizers (`resvg`, `rsvg-convert`, `inkscape`, headless Chromium) are **optional** and are never invoked automatically by Layer B scripts. When installed locally, always sanitize untrusted SVGs into an isolated temp directory with `svg_preview_sanitize.py` first, enforce `RENDER_TIMEOUT_MS=15000`, disable network and JS, and verify PNG output headers via stdlib `struct` + `zlib`. Companion `.png`/`.webp` exports staged via `svg_stage.py --allow-companion-raster` are verified by strict container magic bytes before staging.

## Running the Test Suite & Offline Benchmark Checks

Run all synthetic-cleanroom unit, security, engineering-depth, regression, non-root `EACCES` permission-failure, and CLI contract tests without creating bytecode caches:

```bash
python3 -B -W error::SyntaxWarning -m unittest discover -s tests -v
python3 -B tests/benchmark_harness.py --run-offline-checks
```

On Linux x86_64 with `appuser` (`uid=1000`), `74` tests execute and pass natively/mocked (`0` failed), while `14` tests skip cleanly (`12` platform-gated native Windows/macOS tests + `2` root-only-su legacy checks whose non-root `appuser` `EACCES` + rollback coverage executes unskipped in `tests/test_engineering_depth_and_eacces.py`; `88` total collected). Offline deterministic benchmark verification (`--run-offline-checks`) passes `28` executable offline checks (`0` failed, `17` blocked awaiting external LLM/renderer/OS hosts).
