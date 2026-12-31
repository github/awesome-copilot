# Quality Assurance, Verification & Reporting Reference (`[[quality-assurance]]`)

**Purpose:** Authoritative verification architecture implementing the 4 Quality Layers (`QCHK-1..4`), security-before-render verification state machine (`VER-01..06`), 5 Outcome States precedence, 4-value `Asset Audit Verdict`, 7 Claim Categories & anti-inflation rules (`RPT-01..04`), finite `PORT-04` refinement (`REFINEMENT_LIMIT_REACHED`), calibrated tolerances (`TOL-01..09`), pinpoint `RPT-06` severities, dual-density `RPT-05` (`Mode A`/`Mode B`) + `iconography.report.v1`, and canonical operational status tokens.

---

## 1. Foundational Invariants & Four Quality Layers (`§9.1`)

1. **Independence & Anti-Inflation (`QUAL-01..03`, `RPT-04`):** Source review (`source-syntax-reviewed`) NEVER asserts `XML/parser-checked`; XML/AST audit NEVER asserts `rendered`; exit code `0` / non-blank pixels / automated pixel metrics (SSIM, RMSE, PSNR, perceptual hash) NEVER assert `visually-inspected` or `reference-matched`; `InteractiveDOM` + `ClosedLoop` under `EXEC = None` NEVER claims `EXEC` AST security clearance (`VERIFIED_COMPLETE` remains unreachable); `[sanitized-copy]` preview verifies static layer only; `"by construction"` NEVER asserts `Modification Scoped`; one browser engine NEVER implies cross-browser or vector-editor compatibility. Keep `"user-reported: ..."` isolated from agent claims.
2. **In-Session Currency (`VER-01`):** Any byte edit transitions the asset to **`STALE_EDITED`**, immediately invalidating all prior Stage B1-B4 claims (and parent set `Batch Verified`) until re-verified on the exact final `sha256`.

| Quality Layer | Scope & Checked Rules (`QCHK-1..4`) | New Output vs. Existing Asset Scoping |
| :--- | :--- | :--- |
| **Layer 1: Well-Formedness & Structural Integrity** | `QCHK-1-01..04`: `INP-01` encoding/root, `SAFE-07` containment, `SAFE-01` DTD-free XML, `SAFE-02` bounds & acyclic `#ref`/`NCName` (`ENG-01/15`), `SAFE-04..06` hazards. | **New/Added:** full `SAFE-04/06` allowlist.<br>**Existing Untouched:** `SAFE-01..02/05`, `OD-07` sprites, `PRES-01` classification. Valid bloat (`unused <defs>`, nesting `> 2`) = `0` defects in `Mode 5` / `Inspect & Audit`. |
| **Layer 2: Geometric & Technical Soundness** | `QCHK-2-01..04`: `VIS-01` plan alignment, `ENG-02..13` (`viewBox`, `square`-cap `sqrt(2)`, acute miter, winding, `det != 0`, 8 `objectBoundingBox` checks, filter `3σ + |offset|`, `VIS-03 >= 1.0 CSS px`, `ENG-13` `<text>` clearances). | **New/Modified:** full rules.<br>**Existing Untouched (`Mode 5`/`Inspect & Audit`):** Confirmed Defects ONLY (broken paths, missing `fill="none"`, zero-span `objectBoundingBox`, inverted `nonzero` holes, clipped art/filters, `<text>` overlap). |
| **Layer 3: Aesthetic & Functional Craft** | `QCHK-3-01`: `VIS-02` fidelity (`1B-Exact` 7-tier / `1B-Metaphor`), `VIS-04` true alpha cutouts, `QUAL-01/02` (discrete stroke tiers, symmetry, concentric gaps, optical centering, WCAG `>= 3:1` icon / `>= 4.5:1` text contrast). | Static contrast/symmetry checkable partially in `CORE`/`[Parser-Audit]`; full Layer 3 sign-off (`visually-inspected`, `reference-matched`) requires `HasVisualLoop` at min/max sizes (`16px` UI floor) over light & dark surfaces. |
| **Layer 4: Contextual & Preservation Quality** | `QCHK-4-01..02`: `PRES-01..04` (`Change Set` diff, verbatim External Coupling Contracts, `Mode 3` canonical `sha256` lock), `QUAL-03` 100% set parity (`VER-05`), `ENG-14` ARIA, `OUT-04` tokens, `OD-04` baseline. | `structural-ast-and-line-diff` covers AST + formatting/comments/namespaces; `modification-scoped` adds visual before/after (`HasVisualLoop`). |

---

## 2. Two-Phase Security-Before-Render Verification Pipeline (`VER-01..06`)

### Phase A — Pre-Render Input Intake & Security Gate *(Mandatory BEFORE Any Existing-SVG Render)*
1. **`A1` (`INP-01`):** Binary magic bytes, valid UTF-8 / BOM-declared UTF-16, zero `U+0000`/controls, `<svg>` root (`.tsx`/`.vue`/`.html` -> `TYPE_MISMATCH`).
2. **`A2` (`SAFE-07/01/02`):** Workspace containment (`PATH_VIOLATION`), fail-closed DTD/entity block (`DTD_FORBIDDEN`), ceilings & cycle scan (`RESOURCE_LIMIT_EXCEEDED`, `CIRCULAR_REFERENCE` — `Mode 5`/`Inspect & Audit` allow bounded unexpanded AST pass).
3. **`A3` (`SAFE-05/03`, `PRES-01`):** Audit hazards including `OD-07` sprites. If `EXEC = None` on untrusted/`PRES-01` input: emit `SECURITY_UNVERIFIED_NO_PARSER`, block raw `InteractiveDOM`/`PassiveArtifact` (`PREVIEW_BLOCKED_UNSAFE`), and never build regex-sanitized previews. If `EXEC != None` with preserved hazards: require `[Sanitized-Preview]` temp copy (`0` source mutation).

### Phase B — Post-Final-Artifact Verification Loop
- **`B1` (`VER-02` Parse & Audit):** Run `[Parser-Audit]` (or `InteractiveDOM` strict XML + manual `CORE`, or full manual `CORE`) over exact final bytes checking Layers 1-2, `OD-04`, `SAFE-04/06`, `Change Set` bounds. Fatal fail aborts rendering.
- **`B2` (`VER-03` Safe Render):** If `HasRenderEngine` AND `B1` passed AND `SAFE-03` clear: run `[Raster-Render]` (via `[Sanitized-Preview]` if hazards retained, or `<use href="#id"/>` `<symbol>` harness). Confirm zero errors + objective non-empty output (pixel/DOM check). Waive external `OD-07` sprite read block under isolated renderers with disclosure.
- **`B3` (`VER-04`/`05` Visual & Set Inspect):** Only if `HasVisualLoop` and `B2` passed: run `[Visual-Inspect]` at min & max target scales (`16px` UI check floor) over light & dark surfaces, checking cutouts, text fit, contrast, `1B` match, and 100% uniform-scale batch contact sheet (`Modes 3/4`, multi-file `SUP-02`).
- **`B4` (`VER-06` Baseline Diff):** In `Modes 2, 5`, `Optimize`, run structural/text diff + visual before/after (`HasVisualLoop`) verifying zero unintended mutations outside `Change Set` + listed dependents (`PRES-02`).
- **`B5` (Bounded Refinement `PORT-04`) -> `B6` (Currency Lock & Delivery):** Fix causes before symptoms in causal order (Section 5); any edit transitions state -> `STALE_EDITED` -> restart `B1`. On budget exhaustion (`REFINEMENT_LIMIT_REACHED`): withhold live `FS` writes cleanly!

---

## 3. Seven Claim Categories, Five Outcome States & Verdicts (`RPT-01..04`)

| Claim Category | Canonical Tokens & Required Scope Qualifiers | Minimum Preconditions |
| :--- | :--- | :--- |
| 1. **Syntax Checked** | `XML/parser-checked` *(parser named)* OR `source-syntax-reviewed` | `[Parser-Audit]`/`InteractiveDOM` vs full manual source read. |
| 2. **Structurally Audited** | `structurally-audited [tool-backed \| partial \| manual]` | `[Parser-Audit]` AST vs DOM+manual vs manual `CORE` Layers 1-2. |
| 3. **Rendered** | `rendered` *(engine name + caveats: `[sanitized-copy]`, `[RENDER=Limited]`, `[OD-07 external-sprite-waived]`, `[<symbol>-harness]`)* | `HasRenderEngine` + `SAFE-03` clear + `B1` pass + non-empty pixel/bbox confirmation. |
| 4. **Visually Inspected** | `visually-inspected` *(engine, sizes, light/dark backdrops, `[sanitized-copy]`)* | `HasVisualLoop` + `B2` `rendered`. |
| 5. **Reference Matched** | `reference-matched` *(mode: `1B-Exact` \| `1B-Metaphor` \| `Mode 3`; scope)* | `Visually Inspected` + viewed visual reference/Style Source. |
| 6. **Batch Verified** | `batch-verified` OR `structurally-batch-checked` | **100% of siblings** (`batch-verified` adds uniform-scale `[Visual-Inspect]` contact sheet; `<100%` earns neither). |
| 7. **Modification Scoped** | `modification-scoped` OR `structurally-modification-scoped [structural-ast-and-line-diff \| structural-ast-diff \| line-text-diff \| manual-located-diff]` | Diff ran (`modification-scoped` adds `HasVisualLoop` before/after). Zero diff = emit neither claim; state `"untouched by construction; not diff-verified"`. |

**5 Mutually Exclusive Delivery Outcome States (Strict Precedence `1 > 5`):**
1. **`BLOCKED_PRECONDITION`:** Zero deliverables written/emitted (`TYPE_MISMATCH`, `DTD_FORBIDDEN`, `RESOURCE_LIMIT_EXCEEDED`, eval-blocking `CIRCULAR_REFERENCE`, `PATH_VIOLATION`, `HASH_MISMATCH`, `AUTHORIZATION_REQUIRED`, unresolved Tier 3 / Tier 4 gate, `atomic-all` preflight halt, sole-task `PREVIEW_BLOCKED_UNSAFE`, required `SECURITY_UNVERIFIED_NO_PARSER`). *Exception:* completed `SUP-03` Phase 1 `Inspect & Audit` findings deliver immediately alongside top-level `BLOCKED_PRECONDITION`.
2. **`FAILED_VERIFICATION`:** Unresolved `Blocking` / unaccepted `Major` defects, `PORT-04` exhaustion (`REFINEMENT_LIMIT_REACHED` — **withhold live writes**), `atomic-all` mid-commit `IO_COMMIT_ABORTED`, or `commit-valid-with-ledger` persisting `0` items.
3. **`COMPLETED_PARTIAL`:** `FS = None|ReadOnly` phased slice (`1 <= k < N`, `"Emitted k of N; Pending N-k"`, `OUT-01`) OR authorized `commit-valid-with-ledger` persisting `k >= 1` verified items (`OUT-03` exact `1:1` disk dispositions).
4. **`VERIFIED_WITH_CAPABILITY_GAPS`:** All runnable checks passed (`0` unresolved `Blocking`), **but** at least one capability limit/caveat applies (`EXEC = None` even w/ `InteractiveDOM`, `HasRenderEngine = false`, `RENDER = Limited`, `VISION != ClosedLoop`, `[sanitized-copy]`, `PREVIEW_BLOCKED_UNSAFE` advisory, fontless `<text>`, `OD-07` external render waiver, Level 2 `Optimize` w/o visual check). Always state consolidated `Unverified / Not Run` + why.
5. **`VERIFIED_COMPLETE`:** All runnable layers passed across `EXEC != None` parser AST + `RENDER = SpecCompliant` (or full `InteractiveDOM`) + `VISION = ClosedLoop` with **zero** caveats or unexecuted layers.

**`Inspect & Audit` `Asset Audit Verdict` (Strictly 4 Values or `null` if Pre-Audit Blocked):** `CLEAN` *(allows `Advisory`, incl. benign SMIL w/ `SAFE-03` disclosure & benign CSS `<![CDATA[`)* · `DEFECTS_FOUND` *(>=1 `Blocking`/`Major` defect, incl. malformed XML or bounded unexpanded AST cycle pass)* · `HAZARD_DETECTED` *(>=1 `SAFE-05`/external hazard)* · `DEFECTS_AND_HAZARDS`. *(Never invent a fifth verdict.)*

---

## 4. Calibrated Tolerances (`TOL-01..09`) — Raster `1B-Exact` & `DL-07` Screening Only

Concrete SVG values, `SUP-04` tokens, locked `Set Style Contracts`, `Mode 2`/`Mode 5` exact targets, and `1B-Metaphor` creative adaptations do **not** loosen under `TOL-01..08` (`0%` exactness applies to locked targets; `VIS-03 >= 1.0 CSS px` and `ENG-04` clamp all tolerances). Never relax tolerances post-failure:
- **`TOL-01` (Position/Center):** `<= 2%` Primary / `<= 4%` Secondary of canvas (clamped by `>= 3 px / ref_dim`, `viewBox` containment, `0` symmetry drift).
- **`TOL-02` (Size Ratios):** `<= 5%` Primary / `<= 8%` Secondary (`0%` exact on equal-aspect circles `rx=ry`, squares `w=h`, mirrored halves).
- **`TOL-03` (Rotation):** `0 deg` cardinal/canonical/symmetry axes; arbitrary non-cardinal `<= 3 deg` Primary / `<= 5 deg` Secondary.
- **`TOL-04` (Stroke & Corner Radius):** Raster `1B`/`DL-07` estimation `<= 15%` Primary / `<= 25%` Secondary — **strictly clamped from below by `VIS-03 >= 1.0 CSS px`** and `r <= min(w,h)/2` (`0%` once Set Style Contract/token locked).
- **`TOL-05` (Counts, Order, Text):** Exact topological count, layer occlusion, and requested copy (`DECOR` pruning allowed solely on micro-icon scaling).
- **`TOL-06` (Color Screen):** `0` for concrete hex tokens; raster mid-tone screen `max |dR,dG,dB| <= 16/255` **strictly subject to** grey neutrality (`max-min <= 4`), hue order, `QUAL-02` contrast (`>= 3:1` / `>= 4.5:1`), and `HasVisualLoop` check.
- **`TOL-07` (Key-Light):** `<= 15 deg` locked inside target 45-deg octant.
- **`TOL-08` (Raster Shadow Blur/Offset):** `0%` on SVG Style Sources; `<= 25%` on raster blur/offset estimates ONLY, clamped by **`ENG-11` (`pad >= 3σ + |offset|`)**.
- **`TOL-09` (Gradients, Opacity, Darkness, Rendered Type):** No numeric scalar proxy; requires `HasVisualLoop` inspection.

---

## 5. `RPT-06` Pinpoint Findings, Causal Repair Order & `PORT-04` Budget (`TQ-03`)

- **Three Pinpoint Severities (`RPT-06`):** `Blocking` (cannot be parsed, unsafe, missing primary object, `Profile 1` ban, `objectBoundingBox` collapse, `< 2σ` filter clip, out-of-scope mutation, canonical mutation) · `Major` (`VIS-03 < 1.0 CSS px`, `2σ..3σ` filter margin, `Strict 1.1` mismatch, missing `sRGB`, wrong `ENG-14` ARIA, `< 20%` H / `< 25%` V text clearance, contrast breach, contract drift) · `Advisory` (unrendered risk flags `rendering_risk_flag: true` on `<filter>`, `<text>`, `<mask>`, tight margin, `currentColor`/`var()`, overlapping opacity, `OD-07` sprites; benign `PRES-01` SMIL/CSS-CDATA; `PRES-04` raster/metadata; valid bloat in `Inspect & Audit` — `0` defects in `Mode 5`!).
- **Record Every Finding As:** `{id, severity, layer (1-4), rule_id, code, error_code, target, file, line, column, message, rendering_risk_flag}`.
- **Causal Dependency Correction Order:** `(1) INP-01/SAFE/ENG-01 > (2) ENG-02 viewBox > (3) ENG-09/15 IDs & #ref > (4) ENG-04..07 Geometry/Winding > (5) ENG-08/10..12 Paint/Mask/Filter > (6) ENG-13/14 Text/ARIA > (7) QUAL-01..03 Set/Visual`. Group single-cause fixes cleanly.
- **Finite `PORT-04` Retry Budget (`HasVisualLoop`):**
  - `MAX_VISUAL_RETRIES_PER_ASSET`: **`3`** (`N <= 4` or single) / **`2`** (`N > 4`).
  - `MAX_CONSECUTIVE_IDENTICAL_FAILURES`: **`2`** (resets to `0` ONLY if `Mode 4` contract updates, never resetting session total).
  - `MAX_SESSION_REFINEMENT_PASSES`: `3` (`N=1`), `min(3*N, 8)` (`2 <= N <= 4`), `min(2*N, 10) + 1` set pass (`N > 4`).
  - **Geometric Priority Guard:** Reject visual tweaks breaking `ENG-03` precision, `VIS-03`, winding, or `PRES-*`. On exhaustion -> **`FAILED_VERIFICATION` (`REFINEMENT_LIMIT_REACHED`)** with **zero live workspace writes** (`Modes 1-5`).

---

## 6. Dual-Density `RPT-05` Templates & `iconography.report.v1`

- **Human `Mode A` (Routine Single-Asset — 3 Clean Fields, Zero JSON):**
  `**Outcome (<OUTCOME_STATE>):** <action + target> — <verified checks + canonical claims>.`
  `**Unverified / Not Run:** <Single consolidated sentence explaining unexecuted layers and why>.`
  `**Asset & Assumptions:** <viewBox>, <WxH>, <color posture>, <Profile & Baseline>; <AUTO-02 defaults>; <OUT-04 tokens / RPT-06 flags if any>.`
- **Human `Mode B` (Complex `Mode 2`, `Modes 3-5`, `SUP-01..03`, `Profile 3`/Rich `2`, Hazards/Failures):** Emit `Outcome State` (+ status tokens), `Asset Audit Verdict` (if `SUP-02`/`03`), `Executed Claims` vs `Unverified / Not Run` (isolated `User-Reported` if any), `Diff Scope` (`VER-06`), `Findings` table (`RPT-06`), `Status Ledger` (`OUT-03`: `COMMITTED`, `STAGED_ROLLED_BACK`, `ROLLBACK_FAILED`, `SKIPPED_BLOCKED`, `SKIPPED_FAILED`, `SKIPPED_IO_ABORTED`, `IO_ABORTED`, `UNTOUCHED`, `EMITTED`, `PENDING`), `OUT-04` tokens, & options.
- **`MetaConsumer` (`iconography.report.v1` Fenced JSON):** Emit deterministic JSON carrying `schema: "iconography.report.v1"`, `script_schema_version`, `mode`, `compound_phases[]`, `asset_profile`, `interop_baseline`, `capability_context`, `outcome_state`, `asset_audit_verdict`, `exit_code`, `status_tokens[]` (`NO_DEFECTS_FOUND`, `XML_SYNTAX_ERROR`, `TYPE_MISMATCH`, `DTD_FORBIDDEN`, `RESOURCE_LIMIT_EXCEEDED`, `CIRCULAR_REFERENCE`, `PREVIEW_BLOCKED_UNSAFE`, `SECURITY_UNVERIFIED_NO_PARSER`, `REFINEMENT_LIMIT_REACHED`, `PATH_VIOLATION`, `HASH_MISMATCH`, `AUTHORIZATION_REQUIRED`, `IO_COMMIT_ABORTED`, `IO_ROLLBACK_FAILED`), `script_evidence`, `claims[]`, `unverified[]`, `findings[]`, `refinement_budget`, `manifest[]`, `token_traceability[]`, `blocking_reason`, `required_authorizations[]`.
