# Mode 2: Modify Existing SVG (`[[modify-existing-svg]]`)

**Goal:** Perform targeted, surgical modifications (`1 -> 1`) on an existing standalone `.svg` asset while preserving untouched `External Coupling Contracts` (`PRES-02`), animations/rasters/sprites (`PRES-01`, `OD-07`), and byte formatting (`SE-40..44`). Uses `[[quality-assurance]]` always; `[[svg-engineering]]`, `[[visual-analysis]]`, `[[design-language]]`, and `[[typography]]` per Load Map.

---

## 1. Phase A Pre-Render Security & Intake Gate *(Before Any Render or Edit)*

1. **Workspace & Byte Validation (`INP-01`, `SAFE-07/01/02`):** Verify workspace containment (`.git/` blocked, symlink containment checked via `[Parser-Audit]` or lexical + host-`FS` disclosure under `EXEC = None`), `.svg` extension, UTF-8/16 decoding, DTD/entity absence (`DTD_FORBIDDEN`, unless explicit `allow_w3c_doctype_strip`), and resource ceilings (`RESOURCE_LIMIT_REACHED`). Inputs that cannot be parsed, binary files, and `.tsx`/`.vue`/`.html` files fail with `TYPE_MISMATCH`.
2. **Pre-Edit Hazard Quarantine (`SAFE-03`, `PRES-01`):** Run `[Parser-Audit]` (or manual scan + `SECURITY_UNVERIFIED_NO_PARSER`). Never mount raw hazard-retaining or unaudited SVGs into `InteractiveDOM` or `PassiveArtifact`; use `[Sanitized-Preview]` under `EXEC != None`, or emit `PREVIEW_BLOCKED_UNSAFE` (`EXEC = None`).

---

## 2. Target Analysis, CSS Cascade, Contracts & Tier 3 Gates (`SE-40..44`, `MODE-02`)

1. **Structural & Contract Inventory (`PRES-01`, `PRES-02`):** Inventory `Change Set` targets (count all matching occurrences across shapes, shadows, `<title>`/`<desc>`, `aria-label` per `SE-44`) alongside untouched `id`, `class`, `data-*`, `aria-*`, `<title>`, `<desc>`, CSS vars, comments, unused `<defs>`, custom editor namespaces (`sodipodi:`, `illustrator:`, `sketch:`, etc.), animations (`SE-50..58`), benign rasters (`PRES-04`), and `OD-07` workspace sprites (`SAFE-07`).
2. **CSS Cascade Inspection (`MODE-02`):** Trace `<style>` `!important` > inline `style=""` `!important` > inline `style=""` > `<style>` selectors > presentation attributes > inherited parent `<g>`. Edit **in the governing syntax layer** rather than adding shadowed presentation attributes.
3. **Inline Trivial-Swap Guard *(Active Even When `[[svg-engineering]]` Is Skipped)*:** For simple text/single-attribute edits skipping `[[svg-engineering]]`:
   - Enforce **`ENG-14`:** Preserve existing `role`, `aria-*`, `<title>`, `<desc>` verbatim; never bind `<desc>` into `aria-labelledby`; omit `<title>` on decorative assets; trim `<text>`/`<tspan>` whitespace (`ENG-13`).
   - Enforce **`OD-04`:** Obey `Strict SVG 1.1` (`xlink:href` + `xmlns:xlink`, no `href`/`paint-order`/`fr`/`var()`) vs `Modern Static` legality and `SAFE-04/06` output bans (no `<![CDATA[`, `data:`, `<image>`, active attributes) on modified/added values.
4. **Tier 3 Confirmation Gates:**
   - **Pre-existing hazards / contracts / `viewBox` mutation (`PRES-01/02`):** Pause before stripping `<script>`/`on*`/SMIL/`<foreignObject>`, breaking External Coupling Contracts, or mutating pre-outlined glyph paths into live `<text>`.
   - **`viewBox` Overflow (`MODE-02`):** If stroke widening, `square` caps, acute miters, text expansion, or filter growth exceeds preserved `viewBox`, pause at Tier 3 (Meta-Consumer: `BLOCKED_PRECONDITION` unless `allow_viewbox_expansion: true`) proposing **(a)** expand `viewBox` (+ proportional `width`/`height`) vs **(b)** scale geometry inside preserved safe margin.
   - **Optional `SUP-04` (`[[design-language]]`):** Extract supplied exemplars read-only (`0` writes) and record `OUT-04` Token Traceability if tokens supplied.

---

## 3. Surgical Text-Span Execution (`SE-40..44`)

- Apply minimal span edits strictly to the authorized `Change Set` and disclosed dependents (`SE-40`).
- **Never re-serialize parsed XML AST to disk (`SE-42`)**—preserve original indentation, line endings (`CRLF`/`LF`), quote characters, attribute ordering, coordinate precision, comments, and editor namespaces character-for-character (`SE-41`).
- Ensure any newly added markup strictly meets `SAFE-04/06` (`0` `<![CDATA[`, `data:`, `<image>`), `OD-04`, and `ENG-01..15` rules.

---

## 4. Verification (`VER-01..06`) & `PRES-03` Delivery

1. **Post-Edit Currency & Diff (`VER-02`, `VER-06`):** Run `[Parser-Audit]` (or manual checks) + baseline-to-candidate diff (`structural-ast-and-line-diff` when `EXEC != None`, else manual located/line diff) confirming **zero** out-of-scope mutations (`PRES-02`).
2. **Safe Render & Visual Comparison (`VER-03`, `VER-04`, `VER-06`):** If `HasRenderEngine`: render via `[Raster-Render]` (or `[Sanitized-Preview]` for `PRES-01` hazards). If `HasVisualLoop`: inspect changed region + before/after comparison at min/max scales & light/dark surfaces (`modification-scoped`; without visual before/after, cap at `structurally-modification-scoped`).
3. **Bounded `PORT-04` Refinement:** Any edit invalidates `VER-01` -> restart B1. Exhaustion -> `FAILED_VERIFICATION` (`REFINEMENT_LIMIT_REACHED`) withholding live writes.
4. **`PRES-03` Commit Policy:**
   - **Direct single-file update permitted** ONLY when target path is unambiguous, edit is non-lossy, `PRES-01`/`PRES-02` hold, and full pre-write validation (`check` + `diff`) passed (`[Staged-Write]` `os.replace()` or validated host `FS` write + read-back diff disclosing host-FS reliance).
   - **Non-destructive sibling default (`<stem>-<descriptor>.svg`)** whenever ambiguity or unaccepted risk remains.
   - Report via `RPT-05` Mode A (`<=1` simple Change Set edit, `0` hazards/cascades/failures) or Mode B / `iconography.report.v1`, plus `OUT-04` table if tokens applied.
