# Design Language & Style Governance Reference (`[[design-language]]`)

**Purpose:** Brownfield exemplar extraction & design-token alignment (`SUP-04`, `OUT-04`), `Style Profile` / `Set Style Contract` schemas (`Modes 3-4` and multi-file `Inspect & Audit`), epistemic uncertainty & interval-overlap math (`DL-07..09`), tonal ramp scaling (`DL-20..23`), anti-drift controls (`DL-30..34`), and set checks (`DQ-01..12`). *(Never mutates exemplar files; never auto-invoked by `Mode 5` or plain `Mode 1/2` tasks lacking exemplars/tokens.)*

---

## 1. `SUP-04` Scope Boundaries & Precedence (`DL-01..06`, `INP-02`)

1. **Multi-Mode Activation:** `[[design-language]]` serves: (a) `Mode 1` & `Mode 2` whenever user supplies `ExemplarSet` or `DesignTokens` (`SUP-04`), (b) `Mode 3` (`Create Variations`), (c) `Mode 4` (`Batch Generation`), and (d) multi-file `Inspect & Audit` (`SUP-02` / `QUAL-03`).
2. **Non-Mutation of Exemplars (`DL-04`):** Source exemplars remain strictly read-only. Never modify, normalize, or "fix" exemplar SVGs unless an explicit `Mode 2`/`Mode 5` target includes them.
3. **External Design-System Non-Goal (`DL-06` + `Section 16`):** Authoring standalone design-system documentation (`tokens.json` catalogs, Tailwind configs, Figma libraries) is out of scope. Consuming user-provided color/stroke/radius/size tokens into SVG attributes IS in-scope and requires **`OUT-04` Token Traceability**.
4. **Conflict Precedence (`INP-02`):** `Hard Security & Tier 4 > Explicit Task/Target Mandate > Existing Preservation & Locked SUP-04 Grammar > Visual Ref > Defaults`. If an exemplar contradicts a hard `ENG-*/SAFE-*` invariant (e.g., exemplar uses raw `<![CDATA[` or missing `viewBox`), obey `SAFE-*`/`ENG-*` on **newly generated outputs** while leaving the exemplar untouched (`PRES-01`), disclosing the delta.

---

## 2. Brownfield Exemplar Extraction & 11-Category `Style Profile`

When `ExemplarSet` (`1..K` local SVGs or visual style references) is supplied, extract metrics into a structured **11-Category Style Profile Record** before authoring (`DL-01..03`):

| # | Style Category | Extracted Concrete & Structural Attributes |
| :-: | :--- | :--- |
| 1 | **Canvas & Framing** | `viewBox`, intrinsic `width`/`height`, safe inset margin (`px` / `%`), alignment anchor (`integer` vs `.5`). |
| 2 | **Asset Profile & Baseline** | `Profile 1\|2\|3` classification, `Strict SVG 1.1` vs `Modern Static` features, `<text>` presence/rules. |
| 3 | **Geometry Paradigm** | Native primitives (`rect`/`circle`/`line`) vs **`<path>`-only normalization** (`ENG-04` exemplar override), `even-odd` vs `nonzero` winding. |
| 4 | **Stroke & Cap/Join System** | Discrete stroke tiers (primary/secondary/accent), `stroke-linecap`, `stroke-linejoin`, `stroke-miterlimit`, dashed patterns. |
| 5 | **Corner & Contour Grammar** | Outer/inner `rx`/`ry` corner radii, fillet strategy (`ENG-03`), contour smoothness, rounded vs sharp interior cutoffs. |
| 6 | **Fill & Paint Paradigm** | Outline-only, flat solid, duotone (filled + low-opacity accent), gradient ramp direction/stops, `<clipPath>` usage. |
| 7 | **Color Palette & Binding** | Exact hex palette, tonal ramp steps (`DL-22`), concrete `#RRGGBB` standalone vs `currentColor` vs inline `var(--tok, #hex)`. |
| 8 | **Optical & Density Budget** | Typical live-area fill fraction (`%` of `viewBox`), visual detail density, concentric gap invariant (`R_out = R_in + gap`). |
| 9 | **Attribute & Styling Format** | Presentation attributes + inherited `<g>` hoisting vs inline `style` / `<style>` classes (note: new outputs omit `<![CDATA[`). |
| 10 | **Accessibility & Naming** | Root ARIA pattern (`ENG-14` matching embedding context), deterministic `<slug>-<part>` `NCName` convention (`ENG-15`). |
| 11 | **Variation / Animation Scope** | Existing variation axes (`outline`/`solid`/`light`/`dark`/`lockup`) or preserved `PRES-01` metadata policy. |

**Rule (`DL-05`):** Distinguish `[O]` verified SVG markup metrics (exact `0` estimation tolerance) from `[I]` raster-estimated metrics (subject to `DL-07..09`).

---

## 3. Epistemic Uncertainty, Interval Overlap & Token Resolution (`DL-07..09`, `OUT-04`)

### 3.1 Epistemic Split (`DL-07..08`)
- **Uncertainty:** Qualitative precision confidence of an observation (`[O]` SVG source = exact; `[O]` high-res raster = tight; `[I]` blurred raster = wide; `[R]`/`[U]` = unquantifiable).
- **Estimation Error:** Unknown gap between visual estimate and true source; never assumed known on raster exemplars.
- **Estimation Tolerance (`± tol`):** Permitted matching band `[v - tol, v + tol]` strictly for raster-derived `1B-Exact` / exemplar estimates (`TOL-01..08` in `[[quality-assurance]]`). **Zero tolerance (`± 0`)** applies to: parsed SVG exemplar markup (`SUP-04`), concrete design tokens (`OUT-04`), locked `Set Style Contract` parameters, `VIS-03 >= 1.0 CSS px`, and equal-aspect circles/squares.

### 3.2 Interval Overlap & Disjoint Exemplar Gate (`DL-09`, `DL-13`, `DL-15`)
For two raster-derived exemplar values $(v_1 \pm t_1)$ and $(v_2 \pm t_2)$:
- **Compatible iff** $|v_1 - v_2| \le t_1 + t_2$ (for exact SVG source numbers, $t = 0$, so exact equality required). Intersection is $[\max(v_1 - t_1, v_2 - t_2), \min(v_1 + t_1, v_2 + t_2)]$.
- **Disjoint Core Contradiction Gate (`SUP-04` Tier 3):** If brownfield exemplars diverge on core rules (`viewBox`, stroke scale, outline vs solid paradigm, corner style), **never average or silently blend conflicting values** (`DL-15`). Pause at Autonomy Tier 3 presenting: (a) adopt majority/named exemplar anchor (with explicit `AUTO-02`/`SUP-04` disclosure if user selects majority match; `dominant_style_match: true` for Meta-Consumer), OR (b) resolve per sub-group, OR (c) harmonize into one target contract.

### 3.3 Static vs. Inline Design-Token Resolution (`OUT-04`)
When user supplies `DesignTokens` (colors, strokes, radii, sizes, font stacks):
1. **Standalone `.svg` Output (Default):** Resolve every color/numeric token **statically** to concrete `#RRGGBB` (or `rgb(r,g,b)`) and concrete user units (`ENG-08`), avoiding unresolved `var()`.
2. **Inline CSS-Themed Output (`Modern Static` Explicit Request Only):** Bind tokens via `var(--token-name, #RRGGBB)` with concrete static `#RRGGBB` fallback (`ENG-08`), never inside `Strict SVG 1.1` / `Profile 1`.
3. **Mandatory `OUT-04` Token Traceability Table:** Emit alongside every token-driven deliverable mapping `(Source Token ID -> Resolved Concrete Value -> Applied SVG Element/Attribute & Posture)`.

---

## 4. `Set Style Contract` & Anti-Drift Governance (`Modes 3 & 4`, `DL-30..34`)

### 4.1 Locked `Set Style Contract` Fields (`DL-30`, `DL-31`)
Before generating item 1 in `Mode 4`—or deriving siblings in `Mode 3`—lock a compact **Set Style Contract** specifying:
- `canvas`: unified `viewBox`, intrinsic `width`/`height`, safe-area padding (`margin_px`)
- `profile_and_baseline`: `Profile 1|2|3` + `Strict SVG 1.1 | Modern Static`
- `construction`: stroke tiers, cap/join/miter, corner radii, primitive-vs-`<path>` convention, winding rule
- `palette_and_tokens`: fixed role-to-hex map (with concrete `OUT-04` traceability or approved inline `var()`)
- `optical_density`: target fill coverage range, concentric gap step (`R_out = R_in + gap`), alignment axes
- `naming_and_aria`: deterministic kebab-case slug prefix `<asset-slug>-<purpose>` (`ENG-15`), shared `ENG-14` embed posture
- `invariant_vs_varied_axes` (`Mode 3`): explicit table separating untouched geometry/palette axes from intended variation deltas

### 4.2 Anti-Drift & Batch Persistence Alignment (`DL-32..34`)
- **`DL-32` Anchoring Priority:** SVG Style Sources (`0%` exact after aspect scaling) > Exemplar/Token Contract > Pilot Sample (`Mode 4`) > Prompts.
- **`DL-33` `ERR-03` Subordination:** Every batch output validates against the locked contract during preflight (`Halt-Before-First-Overwrite`, `atomic-all` default; `commit-valid-with-ledger` only when authorized). Never commit drifted items silently.
- **`DL-34` Shared-Contract Short-Circuit:** When `>= 2` items fail on an identical contract parameter (e.g., tight margin vs stroke width), halt item loops immediately and revise/re-lock the contract (`[[quality-assurance]]` Section 6) before resuming.

---

## 5. Tonal Ramps, Scale Adaptation & Set Quality Checks (`DL-20..23`, `DL-40`, `DQ-01..12`)

- **Tonal Ramps (`DL-22`):** When recoloring or shading across hue shifts, transfer **relative HSL lightness deltas ($\Delta L$), saturation deltas ($\Delta S$), and highlight/shadow hue shift directions** rather than copying raw `#RRGGBB` shades blindly; verify resultant pairs against `QUAL-02` (`>= 3:1` non-text, `>= 4.5:1` text).
- **Scale & Container Adaptation (`DL-23`, `DL-40`):**
  - Scaling a contract to micro-icon sizes (`16-24px`) permits **explicitly disclosed `DECOR` pruning** of micro details while preserving `VIS-03 >= 1.0 CSS px` strokes/apertures (or splitting `Mode 3` optical sizes, `[[create-variations]]`).
  - Enlarging enclosing containers to guarantee `ENG-13` `>= 20%` H / `>= 25%` V text clearances (`DL-23`) is permitted **only** when container bounds are not marked invariant (`Mode 2`/`Mode 3` `viewBox`-overflow rules govern invariant boxes).
- **Set Quality Verification Gates (`DQ-01..12`):** Across 100% of siblings (`VER-05`):
  - `DQ-01..04` (*Geometry & Strokes*): matching `viewBox`/safe padding, invariant stroke tiers, cap/join uniformity, uniform primitive-vs-`<path>` rules.
  - `DQ-05..08` (*Color, IDs & Metaphors*): exact palette/`OUT-04` compliance, zero cross-file `NCName` collisions (`ENG-15`), `QUAL-03` metaphor distinguishability (no near-duplicate silhouettes for distinct concepts).
  - `DQ-09..12` (*Optical Balance & Honesty*): balanced perceived ink weight & visual mass across `VER-05` uniform-scale sheet (`HasVisualLoop`; otherwise `structurally-batch-checked` with live-area note, `RPT-04`) and bounded `PORT-04` refinement stops.
