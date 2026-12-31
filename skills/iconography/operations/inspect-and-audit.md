# Operation: Inspect & Audit (`[[inspect-and-audit]]`, `SUP-02`)

**Goal:** Perform a comprehensive, **strictly read-only** (`1..N -> 0` writes) inspection of one or more existing SVGs across security, structure, geometry, accessibility, design parity, and preservation contracts—emitting a deterministic `Asset Audit Verdict`, execution `Outcome State`, and `RPT-06` pinpoint findings without modifying files or stalling on repair authorization. Uses `[[visual-analysis]]`, `[[svg-engineering]]`, `[[quality-assurance]]`, conditional `[[design-language]]` (multi-file/`SUP-04`), and conditional `[[typography]]` (`<text>`/`Profile 1`).

---

## 1. Non-Negotiable Read-Only & Non-Pausing Contract (`SUP-02`)

1. **Zero Filesystem Mutations (`1..N -> 0` Writes):** Never overwrite, stage, sanitize-in-place, or modify any workspace SVG, exemplar, or sprite during `Inspect & Audit` (`FS` writes = `0`; only isolated ephemeral OS-temp `[Sanitized-Preview]` copies cleaned up afterward if live preview inspection is requested under `EXEC != None`).
2. **Never Pause for Repair Consent:** Unlike mutating modes, finding `PRES-01` hazards (`<script>`, `on*`, remote URLs, `<![CDATA[...]]>`) or structural defects **never** triggers a Tier 3 repair pause in standalone `Inspect & Audit`. Report every defect and hazard immediately with remediation guidance.
3. **`SUP-03` Compound Pre-Phase Guarantee:** When running as Phase 1 of `"Audit and repair/optimize..."`, execute Steps 2-4 across **100% of items first**. If Phase 2 (`Mode 2`, `Mode 5`, or `Optimize`) subsequently pauses at Tier 3, deliver Phase 1's complete `Asset Audit Verdict`, findings, and `OUT-03` ledger immediately alongside top-level `BLOCKED_PRECONDITION`.

---

## 2. Phase A Pre-Render Security, Transitive Sprites & Preview Gate

1. **Intake & Containment (`INP-01`, `SAFE-07/01/02`):** Verify workspace containment (`.git/` blocked; symlinks checked via `[Parser-Audit]` or lexical + host-FS notice under `EXEC = None`) and encoding/type (`TYPE_MISMATCH` blocks non-`.svg`/binary/control-char inputs with `Asset Audit Verdict = null` -> `BLOCKED_PRECONDITION`).
   - `DTD_FORBIDDEN` aborts pre-audit (`BLOCKED_PRECONDITION`, `verdict: null`) unless entity-free W3C header strip check was authorized.
   - Cycles (`CIRCULAR_REFERENCE`) support bounded unexpanded AST inspection so the audit completes with `DEFECTS_FOUND` (or `DEFECTS_AND_HAZARDS`) and cycle path diagnostics!
2. **Hazard & Transitive `OD-07` Sprite Scan (`SAFE-05`, `PRES-01`):** Audit case-insensitive URIs, CSS `@import`/`url()`/escapes, `<![CDATA[...]]>` (distinguishing HTML5 breakout `Blocking` vs benign existing CSS `<![CDATA[` `Advisory`), SMIL targets (distinguishing hostile URI/event SMIL `Blocking` vs benign visual SMIL `Advisory` w/ quarantine flag), and relative workspace sprite files (`OD-07`). Under `EXEC = None`, emit `SECURITY_UNVERIFIED_NO_PARSER` and block `InteractiveDOM`/`PassiveArtifact` (`PREVIEW_BLOCKED_UNSAFE`).

---

## 3. Structural, Visual, Set & `PRES-04` Audit (`QCHK-1..4`)

1. **Structural Inventory & Engineering Audit (`[[visual-analysis]]` §5, `[[svg-engineering]]`):** Check Quality Layers 1-2 (`ENG-01..16`, `VIS-03`, `OD-04`) scoped strictly to Confirmed Defects (`PRES-02` untouched valid bloat / nesting `> 2` noted as `Advisory` hygiene or exempt, never defect-inflated).
2. **Set & `SUP-04` Coherence (When `N >= 2` or Exemplars Supplied, `[[design-language]]`):** Audit 100% of items for global `NCName` collisions, `Set Style Contract` parity, and `QUAL-03` metaphor/optical density consistency (`VER-05`).
3. **Quarantined Visual Inspection (`HasRenderEngine` / `HasVisualLoop`):** If safe (`SAFE-03`: static `[Raster-Render]`, or `[Sanitized-Preview]` `[sanitized-copy]` when active hazards exist), inspect renders across min/max sizes and light/dark surfaces. Attach `Advisory` `rendering_risk_flag: true` pinpoint warnings for any unrendered `<filter>`, `<text>`, `<mask>`, tight margin, `currentColor`/`var()`, overlapping opacity, or `OD-07` sprite (`RPT-06`).
4. **`PRES-04` Privacy & Raster Advisory:** Report embedded benign raster `<image>` byte share and local metadata/editor paths (`Advisory`) without silent stripping.

---

## 4. Dual Verdict + Execution Outcome Reporting (`RPT-01`, `RPT-05..06`)

Emit `RPT-05` Mode B (or `iconography.report.v1`) pairing orthogonal states honestly:
- **`Asset Audit Verdict` (Strictly 1 of 4, or `null` if pre-audit `BLOCKED_PRECONDITION`):** `CLEAN` *(zero `Blocking`/`Major` defects and zero `SAFE-05` hazards; append `SAFE-03` quarantine warning if benign SMIL present)* | `DEFECTS_FOUND` | `HAZARD_DETECTED` | `DEFECTS_AND_HAZARDS`.
- **Execution `Outcome State`:** Reflects **audit completeness across runnable layers** (`VERIFIED_COMPLETE` only if `EXEC != None` + `RENDER = SpecCompliant` + `VISION = ClosedLoop` ran without `[sanitized-copy]` gaps; otherwise `VERIFIED_WITH_CAPABILITY_GAPS` with consolidated `Unverified / Not Run` gaps + `SECURITY_UNVERIFIED_NO_PARSER` when `EXEC = None`).
- **Pinpoint Findings & Non-Binding Options:** Full `RPT-06` table (`id`, `severity`, `layer`, `rule_id`, `code`, `target`, `file:line`, `message`, `rendering_risk_flag`), 1:1 `OUT-03` ledger for batches (`UNTOUCHED`), and separate optional next steps (`[[debug-and-repair]]` for Confirmed Defects vs `[[optimize]]` for `Advisory` bloat).
