# Visual Analysis Reference (`[[visual-analysis]]`)

**Purpose:** Structured visual observation of reference images, sketches, screenshots, and existing SVGs (`VA-01..06`, `VIS-01..02`, `INP-03`), internal `Analysis Depth (0-2)`, internal `BLUEPRINT` construction, deterministic projection to visible `VIS-01` Pre-Flight Plans, and existing-SVG §6 inventory. *(Never executes automatically when `VISION = None` for `1B` raster inputs; does not own cross-file `Style Profile` reconciliation `[[design-language]]` or XML construction rules `[[svg-engineering]]`.)*

---

## 1. Epistemic Observation Rules (`VA-01..06`, `[O/I/R/U]`)

Tag every visual observation inside internal analysis to prevent hallucinating unseen geometry:
- **`[O]` Directly Observed:** Unambiguous shape, color contrast, relative position, or text visible in the uncropped source image or SVG markup.
- **`[I]` Inferred from Structure:** High-confidence deduction from repeating spacing, perspective, symmetry axes, or partial alignment lines.
- **`[R]` Reconstructed (Occluded / Ambiguous):** Low-confidence completion of hidden overlaps, cropped edges, or illegible raster pixels; **must be disclosed** to the user on delivery (`RPT-03`).
- **`[U]` Unknowable / Missing:** Information absent from the source (true target colors behind grayscale/wireframe sketches, font family metrics, or runtime interactions).

**Normalized Coordinate Frame (`VA-02`):** Analyze all spatial geometry inside a normalized `1000`-unit working coordinate square (`[0..1000, 0..1000]`) before scaling into the target `viewBox`, preserving aspect ratio and symmetry centers (`c = 500`) across resolutions.

---

## 2. Internal `Analysis Depth (Depth 0-2)` — Strictly Orthogonal & Internal

`Analysis Depth` governs **only** internal observation pass effort inside this module. It is **never** exposed in routing menus or reports, and **never overrides** `Asset Profile (1-3)`, `Autonomy Tier (1-4)`, visible `VIS-01` Plan emission, or `AUTO-03`:

| Internal Depth | Trigger Condition (Bounded Geometric Objects Only) | Internal Pass Cadence |
| :--- | :--- | :--- |
| **`Depth 0` (Compact)** | `<= 3` simple geometric objects, flat/minimal fills, no complex hierarchy | 1 combined observation pass (Sections 3.1-3.5) + ~10-line compact internal `BLUEPRINT`. |
| **`Depth 1` (Standard)** | `4-12` bounded geometric objects, moderate gradients/clips, or short badge labels | Sequential passes (Sections 3.1-3.7) + complete internal `BLUEPRINT`. |
| **`Depth 2` (Deep)** | `> 12` **bounded geometric objects** (strictly bounded against Section 16 painterly art, photo contour tracing, or automated graph routing), layered material planes, or dense manual schematic grids | Full sequential passes + cross-check refinement pass + per-group sub-blueprints. Escalate mid-analysis if hidden sub-parts emerge (`VA-03`). |

---

## 3. Seven-Pass Observation Protocol (`1B` References & Complex `1A` Compositions)

### 3.1 Input Triage & `INP-03` Ambiguity Gate (`VA-01`)
Check usability before reconstructing geometry:
1. Identify input nature (`1B-Exact` clean capture/logo vs `1B-Metaphor` conceptual sketch/photo vs existing SVG).
2. **`INP-03` Gate:** Pause at Autonomy Tier 3 (Meta-Consumer: `BLOCKED_PRECONDITION` unless `allow_coarse_1b: true`) if the raster input is severely blurred/pixelated (`< ~32px` effective subject span without clear geometry), heavily cropped across primary focal parts, or contains **multiple distinct candidate icons/sprites** without specifying which target to extract.
3. **Anti-Framing Rule:** Strip browser frames, OS window borders, cursors, watermark overlays, checkered transparency patterns (`VIS-04`), drop-shadow padding around UI cards, and surrounding unrelated page whitespace before bounding the subject.
4. **Sketch / Photo Cleanup:** Snap unintended hand-drawn wobble, crooked baselines (`<= 3 deg` off horizontal/vertical), and noisy polygon edges onto crisp canonical lines, arcs, and `ENG-03` coordinate grids (`AUTO-02` Tier 2 disclosure when straightening sketches).
5. **1B Provenance & Mode Confirmation (`MODE-01`):** Whenever a brand mark, logo, or stylized illustration leaves `1B-Exact` vs `1B-Metaphor` or user ownership ambiguous, pause at Tier 3 (Meta-Consumer: fail closed unless `mode_1b_interpretation` is set).

### 3.2 Framing, Aspect & Viewport Proportion (`VA-02`)
Compute true tight bounding box of the clean subject (`[O]`): width-to-height ratio, safe inset margin (`>= 1px` or target grid safe padding, e.g., `2px` on `24x24`), anchor center (`x_c, y_c`), and optical weight centroid (separating geometric center from visual weight of arrows/triangles). Determine whether `Asset Profile` maps to `Profile 1`, `Profile 2`, or `Profile 3` (`[[SKILL]]` Section 4).

### 3.3 Structural Decomposition & `1B-Exact` 7-Tier Priority (`QUAL-01`)
Break scene into painter's occlusion layers (back-to-front `<g>` hierarchy) ranked strictly by `1B-Exact` fidelity priority:
1. **Tier 1:** Primary silhouette, enclosing badge/frame, unmistakable defining icon anatomy.
2. **Tier 2:** Topological invariants (hole counts, open vs closed paths, connected vs split strokes, arrowhead parity).
3. **Tier 3:** Spatial hierarchy, structural overlaps, alignment lines, and directional indicators.
4. **Tier 4:** Core proportions, discrete stroke-weight tiers, corner radii, and symmetry (`[O]`).
5. **Tier 5:** Value/contrast hierarchy (light vs dark polarity, figure-ground separation).
6. **Tier 6:** Secondary accents, subtle shading planes, interior cutouts.
7. **Tier 7:** Fine decorative surface details (candidates for `DECOR` pruning at micro scales).

Tag every part `[O/I/R/U]` and list candidate SVG primitives vs compound paths (`ENG-04`, extrema nodes first—no dense polygon soup!).

### 3.4 Palette, Value Contrast & Surface Polarity (`VA-04`)
Record primary, secondary, accent, and structural line colors (`[O]`). Note true transparent holes vs opaque fills (`VIS-04`), gradient directions (`objectBoundingBox` vs `userSpaceOnUse` span risk), and expected surface contrast (`light`, `dark`, or dual). In `1B-Metaphor`, extract conceptual relationships rather than exact pixel coordinates (`TOL-01..04` exempt).

### 3.5 Stroke Grammar, Cutouts & Symmetry (`VA-05`)
Record stroke weights in discrete tiers (`thin / medium / bold`), `stroke-linecap` (`round` / `butt` / `square`), `stroke-linejoin` (`round` / `miter` / `bevel`), acute vertex angles needing miter checks (`ENG-07`), nested concentric arc spacing (`R_outer = R_inner + gap`), and symmetry planes (vertical mirror, horizontal mirror, `N`-fold radial rotation). Verify cutouts are true compound voids (`nonzero` opposite winding or `evenodd`, never background-colored cover shapes).

### 3.6 Text, Scripts & Accessibility Semantics (`VA-06`)
- **`Profile 1` Guard:** Flag any request with `4+` characters as exiting `Profile 1` into `Profile 2`/`Profile 3` live `<text>` (never trace multi-word prose into `<path>` outlines, `AUTO-04`). Allow `1-3` character geometric sans-serif monograms only when explicit/confirmed (`[[typography]]`).
- **`Profiles 2-3` Live `<text>`:** Capture exact copy (`TOL-05`), semantic role (diagram-box title, badge, callout), script family (Latin, RTL Arabic/Hebrew, CJK, Indic conjuncts), multi-line `<tspan>` breaks, estimated container clearance margins (`>= 20%` H, `>= 25%` V), and whether `role="graphics-document"` applies (`ENG-14`).

### 3.7 Relationships, Flows & Reference Checklist (`Depth 1-2`)
For `Profile 3` schematics or multi-element `Profile 2` compositions, record explicit block-to-connector attachments, arrowheads/markers, directional reading order, and non-overlapping connector crossings. Assemble a falsifiable `Reference Checklist` listing required element counts, topological connections, and occlusion rules for `Phase B` verification (`[[quality-assurance]]`).

---

## 4. Internal `BLUEPRINT` & Deterministic `VIS-01` Plan Projection

### 4.1 Internal `BLUEPRINT` Schema (Working Scaffold)
Construct internally before generating vector coordinates:
- `profile_and_baseline`: `Profile 1|2|3` + `Strict SVG 1.1 | Modern Static` (`OD-04`)
- `canvas_and_margins`: `viewBox`, intrinsic `width`/`height`, safe inset, key grid step
- `layers_back_to_front`: ordered `<g>` groups with primitive/path plan, winding rule, and `[O/I/R/U]` provenance
- `paint_and_effects`: concrete colors / gradients / clips / masks / filters (w/ `3σ + |offset|` estimate)
- `text_and_a11y`: copy, clearances (`>=20%`/`25%`), `ENG-14` embed posture
- `reference_checklist`: item counts, holes, symmetries, `[R]` reconstruction notes

### 4.2 Deterministic `VIS-01` Visible Pre-Flight Design Plan Trigger
Project a concise visible **5-field Pre-Flight Design Plan** (`viewBox`, `safe_margin`, `components[]`, `palette_stroke_spec`, `text_posture`) to the user **if and only if**:
`AutonomyTier == 3 OR BatchPilotGate OR AssetProfile == Profile3 OR (AssetProfile == Profile2 AND (uses_filter OR uses_mask OR layered_gradient_planes))`
- When triggered alongside `HasVisualLoop = true` (and no Tier 3 gate), emit the 5-field plan **inline before the SVG in the same turn** and proceed cleanly.
- When `AUTO-03` or another Tier 3 gate fires, emit the 5-field plan and pause cleanly (or return `BLOCKED_PRECONDITION` for `MetaConsumer`).
- Routine flat `Profile 1` / flat `Profile 2` assets (`VIS-01 = false`) keep `BLUEPRINT` strictly internal.

---

## 5. Existing-SVG Structural Inventory (§6 Pre-Edit Inspection)

Whenever inspecting an existing SVG (`Mode 2`, `Mode 3` source, `Mode 5` unclear visual cause, `Optimize` Level 2, or `Inspect & Audit`), execute after Phase A `[Parser-Audit]` clearance—**never mutating source bytes**:
1. **Viewport & Geometry Inventory:** Read `viewBox`, intrinsic `width`/`height`, `preserveAspectRatio`, active coordinate ranges, and root transform hierarchy.
2. **External Coupling Contracts (`PRES-02`):** Inventory all `id`, `class`, `data-*`, `role`, `aria-*`, `<title>`, `<desc>`, CSS custom properties, comments, unused `<defs>`, and custom editor namespaces (`sodipodi:`, `illustrator:`, `sketch:`, etc.) to preserve verbatim.
3. **Style & Cascade Inventory (`MODE-02`):** Map `<style>` rules (`!important`, selectors), inline `style=""` declarations, presentation attributes, `currentColor`, and inherited parent `<g>` fills/strokes.
4. **Hazard, Animation, Raster & Sprite Inventory (`PRES-01`, `PRES-04`, `OD-07`):** Record active/dynamic vectors (`<script>`, `on*`, `<foreignObject>`, external URIs, CSS `@import`, `<![CDATA[...]]>`, SMIL `<animate*>`/`<set>`/`<mpath>`/`<discard>`), benign embedded raster `<image>` byte shares, local metadata paths, and relative workspace sprite `<use>` links (`OD-07`).
5. **Pre-Outlined Text Detection:** Identify glyph-shaped `<path>` runs (`PRES-02`) so text edits never silently convert outlined glyphs without Tier 3 confirmation.
