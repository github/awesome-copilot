# Mode 1: Create from Reference (`[[create-from-reference]]`)

**Goal:** Synthesize one new standalone static SVG (`0 -> 1`) from a text brief/tokens (`1A`), exact raster/sketch reference (`1B-Exact`), or conceptual visual inspiration (`1B-Metaphor`). Uses `[[visual-analysis]]`, `[[svg-engineering]]`, `[[quality-assurance]]`, conditional `[[design-language]]` (`SUP-04`), and conditional `[[typography]]` (`Profiles 2-3` `<text>` or `Profile 1` monogram boundary).

---

## 1. Sub-Mode Intake & Capability Check (`MODE-01`, `INP-01..03`)

1. **Confirm `VISION` Availability for `1B`:**
   - If visual image reference supplied and `VISION = None`: halt `1B` matching (`BLOCKED_PRECONDITION`); offer `1A` synthesis from text description instead.
   - If raster input fails `INP-01` corruption/binary checks: fail closed (`TYPE_MISMATCH`).
2. **Distinguish `1A` vs. `1B-Exact` vs. `1B-Metaphor` (`MODE-01`):**
   - `1A`: Text specification (plus optional `SUP-04` exemplars or `DesignTokens`). Underspecified single-asset requests use `AUTO-02` Tier 2 defaults (`24x24` `Profile 1`, `2px` round stroke, `2px` safe inset, `#RRGGBB` concrete hex, neutral root a11y) with mandatory delivery disclosure.
   - `1B-Exact`: Faithful vector realization of user's own screenshot, icon capture, or sketch (`TOL-01..08` + 7-tier `QUAL-01` hierarchy).
   - `1B-Metaphor`: Conceptual adaptation / *"in the style of"* (`QUAL-01` subject identity + grammar; `TOL-01..04` geometry tolerances exempt).
   - **Provenance & Ownership Gate (`Tier 3`):** Whenever a brand mark, logo, or stylized artwork makes `1B-Exact` vs `1B-Metaphor` or third-party ownership unclear, pause at Tier 3 (Meta-Consumer: `BLOCKED_PRECONDITION` / `AUTHORIZATION_REQUIRED` unless `mode_1b_interpretation` is set).
3. **`INP-03` Clarity Gate (`Tier 3`):** If a visual reference is severely blurred/pixelated or cropped across multiple icons without naming one target, pause at Tier 3 (Meta-Consumer: `BLOCKED_PRECONDITION` unless `allow_coarse_1b: true`).

---

## 2. Pre-Render Analysis, `SUP-04` & Pre-Flight Gates

1. **Optional `SUP-04` Input Alignment (`[[design-language]]`):**
   - Inspect supplied `ExemplarSet` read-only (`0` writes; verify workspace containment `SAFE-07`). Disjoint core exemplar rules pause Tier 3 (or `dominant_style_match`).
   - Resolve `DesignTokens` statically to concrete `#RRGGBB` / numbers (`OUT-04`), or bind `var(--token, #RRGGBB)` strictly if inline `Modern Static` CSS theming was explicitly requested.
2. **Visual Observation (`[[visual-analysis]]`):** Strip non-subject UI/screenshot borders, snap sketch wobble (`AUTO-02`), construct internal `BLUEPRINT` (`1000`-unit normalized frame, `[O/I/R/U]` provenance, Profile `1|2|3` + `OD-04` baseline).
3. **Project Visible `VIS-01` Plan & Evaluate `AUTO-03`:**
   - Emit 5-field visible `VIS-01` Plan (`viewBox`, `safe_margin`, `components[]`, `palette_stroke_spec`, `text_posture`) if Tier 3 triggers, `Profile 3`, or `Profile 2` with `<filter>`/`<mask>`/layered gradients.
   - **`AUTO-03` Unrendered High-Risk Gate:** When `HasVisualLoop = false`, pause at Tier 3 (Meta-Consumer: `BLOCKED_PRECONDITION` unless `allow_unrendered_high_risk: true`) on: (a) `1B` `Profile 3` or multi-plane/filtered/masked `Profile 2`, or (b) `1A` `Profile 2` with `<filter>`/`<mask>`/`<text>` or `Profile 3` with `<text>`/`<filter>`/`<mask>`. Routine `Profile 1` and flat `Profile 2` run in one turn.

---

## 3. Greenfield Static SVG Authoring (`SAFE-04/06`, `ENG-01..16`)

Author pure static SVG matching the locked `Profile` and `OD-04` baseline (`[[svg-engineering]]`):
- Zero `<script>`, `on*`, `<foreignObject>`, `<!DOCTYPE>`, `<!ENTITY>`, `<![CDATA[...]]>`, `data:` URIs, `<image>` (`SAFE-06`), SMIL, `mix-blend-mode`, or external URLs (`SAFE-04`).
- `Profile 1`: `Strict SVG 1.1` (`xlink:href` if referenced), `0` live `<text>`/`<filter>`/`<mask>` (`1-3` char geometric sans-serif monogram only if confirmed; `[[typography]]`).
- `Profiles 2-3`: `Modern Static` default (`href`, `role="graphics-document"` for labeled `Profile 3` schematics `ENG-14`, `>=20%` H / `>=25%` V text clearances, `0.35em` `dy` w/o `dominant-baseline`, `>=3σ + |offset|` `sRGB` filters, `userSpaceOnUse` for 1D `objectBoundingBox` targets `ENG-09`).
- Presentation-first styling, true `ENG-05`/`VIS-04` cutouts, `VIS-03 >= 1.0 CSS px` strokes/apertures, unique `NCName` IDs (`ENG-15`).

---

## 4. Verification, Bounded Refinement & Delivery (`VER-01..04`, `PORT-04`)

1. **Stage B1 (`[Parser-Audit]` or `CORE` manual):** Verify `ENG-01..16`, `SAFE-04/06`, `OUT-02`, `OUT-04` (`XML/parser-checked` vs `source-syntax-reviewed`).
2. **Stage B2-B3 (`HasRenderEngine` / `HasVisualLoop`):** Render via `[Raster-Render]` (`rendered`); inspect at min & max target scales (`16px` UI check floor) over light & dark surfaces (`[Visual-Inspect]` -> `visually-inspected`) plus side-by-side reference (`reference-matched` for `1B`).
3. **Bounded `PORT-04` Refinement:** Fix causes before symptoms inside retry budget; every edit invalidates `VER-01` -> restart Stage B1. Exhaustion -> `FAILED_VERIFICATION` (`REFINEMENT_LIMIT_REACHED`), **withhold live FS writes**.
4. **Deliver (`FS=ReadWrite` vs `FS=None`):** Under `FS = ReadWrite`, stage via `[Staged-Write]` (or full pre-write validation + scoped host write + read-back diff; confirm target overwrite if existing file targeted). Under `FS = None`, emit complete untruncated fenced XML (`OUT-01`). Format via `RPT-05` Mode A (routine single `Profile 1`/flat `2`), Mode B, or `iconography.report.v1` (`[[quality-assurance]]`), disclosing `AUTO-02` assumptions, `[R]` reconstructions, and `OUT-04` token table.
