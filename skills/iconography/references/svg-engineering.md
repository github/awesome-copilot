# SVG Engineering & Compatibility Reference (`[[svg-engineering]]`)

**Purpose:** Authoritative single source of truth for static SVG engineering (`ENG-01..12`, unified 5-context `ENG-14`, `ENG-15..16`), `OD-04` dual interoperability baselines (`Strict SVG 1.1` vs `Modern Static`), `VIS-03`/`VIS-04`, `SAFE-04`/`SAFE-06` output allowlist, `OD-07` workspace sprite preservation, `SE-40..44` surgical modification (`PRES-02`), CSS cascade & `viewBox` overflow (`MODE-02`), and `SE-50..61` preservation (`PRES-01`). *(Live `<text>`/`<tspan>` layout rules live in `[[typography]]`; repair workflow lives in `[[debug-and-repair]]`.)*

---

## 1. Scoping Rule: Newly Authored vs. Preserved Existing Markup (`PRES-01`, `PRES-02`)

- **New / Added Elements (`Mode 1`, `Mode 4`, new elements in `Mode 2`/`Mode 3`, `Optimize`):** Enforce **100%** of `ENG-01..16`, `OD-04`, `SAFE-04`, and `SAFE-06` allowlist rules cleanly.
- **Untouched Pre-Existing Elements (`Mode 2`, `Mode 3`, `Mode 5`, `Inspect & Audit`):** Preserve `External Coupling Contracts` (`PRES-02`), valid workspace sprites (`OD-07`), animations, scripts, and rasters (`PRES-01`), and legacy formatting/bloat (`Mode 5` never fixes valid bloat!). Edit strictly Confirmed Defects (`Mode 5`) or targeted `Change Set` spans (`Mode 2`).

---

## 2. XML Root, Framing, Precision & Geometry (`ENG-01..07`)

### 2.1 XML & Document Framing (`ENG-01`, `ENG-02`)
- **Strict XML (`ENG-01`):** Well-formed UTF-8 XML; root `<svg xmlns="http://www.w3.org/2000/svg">`; declare `xmlns:xlink="http://www.w3.org/1999/xlink"` **if and only if** `xlink:*` attributes appear in newly emitted markup. Zero `<!DOCTYPE>`, zero `<!ENTITY>`, zero `<?xml-stylesheet?>`, zero HTML named entities (`&nbsp;`, `&mdash;`), zero `--` inside comments, and omit `<?xml ...?>` prolog on inline HTML `<svg>` snippets.
- **Viewport (`ENG-02`):** Declare positive 4-number `viewBox="minX minY W H"` (`W > 0, H > 0`; origin `0 0` unless radial/polar symmetry centered at `0 0`), zero root `x`/`y`, omit default `preserveAspectRatio="xMidYMid meet"`, and emit positive numeric `width`/`height` matching the intrinsic canvas (equal to `W`/`H` on 1:1 grids, or aspect-proportional CSS pixel dimensions unless fluid CSS sizing is explicitly requested).
- **`<symbol>` Sprite Exemption (`ENG-02`):** Outer pure `<symbol>` sprite-sheet bundles may omit display `viewBox` and `width`/`height` provided every child `<symbol>` carries a valid positive `viewBox` and unique ASCII `NCName` `id`.

### 2.2 Precision, `1:1` Alignment & Transform Hygiene (`ENG-03`, `ENG-06`)
- **Quantization (`ENG-03`):** Round decimals `d` to satisfy `0.5 * 10^-d * k_max <= 0.1 CSS px` when max target display scale `k_max` is declared (or `<= 0.001 * min(W_vb, H_vb)` otherwise). Strip `.0` bloat while never breaking `2r >= chord` on elliptical arcs or kinking smooth Bézier tangents.
- **`1:1` UI Grid Snapping (`ENG-03`):** Align filled shape boundaries and even integer strokes (`2`, `4`) to integer coordinates; center odd integer strokes (`1`, `3`) on `.5` half-grid lines.
- **Transforms (`ENG-06`):** Bake static scales/translations into coordinates on newly created finalized assets; use `transform` strictly for rotation, mirror (`translate(2c 0) scale(-1 1)` around `x = c`), `<use>` placement, or true nested sub-assemblies (depth `<= 2` on new geometry unless documented pivot). Enforce non-singular determinants (`|ad - bc| > 1e-9`). Reject CSS `transform`/`transform-origin`/`transform-box` and identity no-ops (`translate(0 0)`) in newly authored assets. *(Pre-existing valid transform nesting `> 2` in `Mode 5` / `Inspect & Audit` is **never** a defect!)*

### 2.3 Primitives, Bézier Paths & Compound Cutouts (`ENG-04`, `ENG-05`, `VIS-04`)
- **Native Primitives (`ENG-04`):** Prefer `<rect>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>` over raw paths (unless `SUP-04` brownfield exemplar mandates `<path>`-only normalization). Never represent circular dots via zero-length stroked lines—use `<circle>`. Validate `w, h, r, rx, ry > 0`, `rx <= w/2`, `ry <= h/2`, and even coordinate pairs (`polygon >= 3`, `polyline >= 2`).
- **Bézier & Arc Invariants (`ENG-04`):**
  - Place nodes at coordinate extrema and inflections only; smooth joins require collinear opposed handles (`S`/`T` only following compatible `C`/`S` or `Q`/`T`).
  - Quarter-circle cubic Bézier handle length: `h = 0.5523 * r`.
  - Arbitrary polygon fillet radius `r` at interior angle `theta`: stop legs at offset `d = r / tan(theta / 2)` from vertex and connect via `A r r 0 0 sweep x y`.
  - **Two-Arc Circle Rule (`ENG-04`):** Never draw a 360-deg circle/ellipse with a single coincident `A` command (renders empty); use `<circle>` or split into two 180-deg `A` arcs with space-separated `0`/`1` flags. Close filled subpaths with `Z` and start subpaths/post-`Z` cleanly with `M`/`m`.
- **True Cutouts (`ENG-05`, `VIS-04`):** Express interior voids/holes strictly via opposite subpath winding under `fill-rule="nonzero"` OR explicit `fill-rule="evenodd"`. Never fake transparency using background-colored fill masks or checkerboards (`VIS-04`).

### 2.4 Stroke Overhangs, Acute Miters & `VIS-03` Density (`ENG-07`, `VIS-03`)
- Always declare `fill="none"` on open stroked paths (never use non-standard `stroke-alignment`).
- **Euclidean Corner Overhang (`ENG-07`):**
  - `butt` / `round` caps extend `w/2` perpendicular/radially.
  - `square` caps extend `(w/2) * sqrt(2) ~ 0.7071 * w` at 45-deg corners—reserve inside `viewBox`.
- **Acute Miter Regime (`ENG-07`, `M = stroke-miterlimit`, default `4`):**
  - Bevel threshold angle: `theta_crit = 2 * arcsin(1 / M)` (`~28.955 deg` at `M = 4`).
  - **Spike Regime (`theta >= theta_crit`):** Miter is active; outer tip projects `d_miter = w / (2 * sin(theta / 2))` along vertex bisector (`0.65w` at `80 deg`, `1.0w` at `60 deg`). Inset vertex inside `viewBox` by full bisector projection, switch to `stroke-linejoin="round"`/`"bevel"`, or reduce `M`.
  - **Silent Bevel Regime (`theta < theta_crit`):** Engine truncates miter silently (`d_bevel <= w/2`); choose explicit `round`/`bevel` or raise `M > 1 / sin(theta / 2)` with full `d_miter` margin.
- **`VIS-03 >= 1.0 CSS px` Floor (`VIS-03`):** At min target display size (`(W_min, H_min)` or `16px` UI check floor if undeclared), `k_min = min(W_min/W_vb, H_min/H_vb)`. Structural strokes `w * k_min` and separating gaps/apertures `g * k_min` MUST satisfy `>= 1.0 CSS px`. Under `Modern Static` `vector-effect="non-scaling-stroke"`, evaluate overhang bounds at max effective stroke `w_eff = w_css / k_min` (forbidden if `k_min` undeclared).

---

## 3. Paint, Zero-Span `objectBoundingBox`, Clips, Masks, Filters & Opacity (`ENG-08..12`)

### 3.1 Color Syntax & Binding (`ENG-08`)
- **Valid Syntax:** `#RGB`, `#RRGGBB`, or comma `rgb(r, g, b)` paired with `opacity` / `fill-opacity` / `stroke-opacity` / `stop-opacity`.
- **Forbidden Syntax (New Markup):** `#RRGGBBAA`, `#RGBA`, `rgba()`, `hsl()`, `hsla()`, CSS Color 4 (`oklch()`, space-separated `rgb(r g b / a)`), `transparent`, `stop-color="none"`.
- **Binding Posture:** Standalone `.svg` assets default to concrete `#RRGGBB` (never blindly flattened to `currentColor`). Use `currentColor` strictly for monochrome/opacity-duotone inline CSS-themed UI icons (`SUP-04` / explicit inline request). `var(--token, #RRGGBB)` is permitted **solely** under `Modern Static Baseline` when inline CSS theming is explicitly requested.

### 3.2 Zero-Span `objectBoundingBox` Collapse Prevention (`ENG-09`)
SVG resolves `objectBoundingBox` units against the target element's **pre-transform local geometric bounding box** (ignoring `stroke-width` and before `transform`). Any axis-aligned horizontal/vertical `<line>` or collinear `<path>` has `width == 0` OR `height == 0` and collapses invisibly unless switched to `userSpaceOnUse`! Inspect all **8 governed attributes**:
1. `<linearGradient>` / `<radialGradient>` `gradientUnits` *(default `objectBoundingBox`)* -> use `gradientUnits="userSpaceOnUse"` on 1D geometry or shared multi-object ramps; use `gradientTransform` on elliptical `objectBoundingBox` fills.
2. `<pattern>` `patternUnits` *(default `objectBoundingBox`)* & `patternContentUnits` *(explicit `objectBoundingBox` fails on 1D)* -> use `userSpaceOnUse`.
3. `<filter>` `filterUnits` *(default `objectBoundingBox`)* & `primitiveUnits` *(explicit `objectBoundingBox` collapses)* -> use `filterUnits="userSpaceOnUse"` + `primitiveUnits="userSpaceOnUse"` with explicit bounds.
4. `<clipPath>` `clipPathUnits` *(explicit `objectBoundingBox` clips everything on 1D targets)* -> keep `userSpaceOnUse`.
5. `<mask>` `maskUnits` *(default `objectBoundingBox`)* & `maskContentUnits` *(explicit `objectBoundingBox` collapses)* -> use `maskUnits="userSpaceOnUse"` on 1D targets.
- **Gradient Math:** Monotonic `<stop>` offsets (`0 <= o_i <= o_{i+1} <= 1`); transparent fades retain base `#RRGGBB` + `stop-opacity="0"`; radial focal points obey `(fx - cx)^2 + (fy - cy)^2 < r^2`.

### 3.3 `<clipPath>`, `<mask>`, Opacity & Filter `3σ + Offset` (`ENG-10..12`)
- **Clip vs Mask (`ENG-10`):** Prefer `<clipPath>` for crisp clips (`clipPath` ignores fill/stroke/opacity and unions children; use one compound `<path clip-rule="evenodd">` for holes—no child `<g>` in `Strict SVG 1.1`). Reserve `<mask>` (`Profiles 2-3` only) for soft alpha/gradient fades using luminance `#ffffff`/`#000000` (`mask-type="alpha"` under `Modern Static` only).
- **Filter Scope & `3σ + |offset|` Bounds (`ENG-11`):**
  - **`Profile 1` bans `<filter>` completely.** Allowed in `Profiles 2-3` (triggers visible `VIS-01` Plan + `AUTO-03` unrendered gate).
  - Margin per side: `pad_left >= 3*sigma_x + max(0, -dx)`, `pad_right >= 3*sigma_x + max(0, dx)`, `pad_top >= 3*sigma_y + max(0, -dy)`, `pad_bottom >= 3*sigma_y + max(0, dy)` (`objectBoundingBox` % divided by pre-transform bbox width/height; **never** trust default `-10% / 120%` blindly). Contain filter result inside root `viewBox`. Name `result`/`in`/`in2` explicitly; set `color-interpolation-filters="sRGB"` when matching concrete colors across `<feFlood>`/`<feBlend>`.
- **Opacity & Blend (`ENG-12`):** Prefer element/group `opacity` on non-overlapping shapes; guard overlapping fill+stroke seams. **Ban `mix-blend-mode`** in newly authored/added elements (`Blocking` new; preserve existing as `Advisory` `PRES-01`). Never hoist `opacity`, `filter`, `clip-path`, `mask`, or `fill="none"` (over `<text>`) carelessly to parent `<g>`.

---

## 4. Interop Baselines (`OD-04`), Security Output Allowlist & ARIA Matrix (`ENG-14..16`)

### 4.1 `Strict SVG 1.1` vs. `Modern Static` (`OD-04`, `ENG-16`)
| Construct | `Strict SVG 1.1` (`Profile 1` Mand. / `2-3` Opt-In) | `Modern Static` (`Profiles 2-3` Default) | Fallback Under `Strict 1.1` |
| :--- | :--- | :--- | :--- |
| Resource link attribute | **`xlink:href` + `xmlns:xlink`** | **`href`** (omit `xmlns:xlink`) | Emit `xlink:href` |
| Inline `<style>` / CSS `var(--t, #hex)` | **Excluded** (`ENG-15` presentation attrs; CSS adaptive theme = Tier 3 upgrade gate) | **Opt-in only** (`prefers-color-scheme` / inline theme; **zero `<![CDATA[`!**) | Two-file light/dark or static `#RRGGBB` |
| `paint-order`, `vector-effect="non-scaling-stroke"`, `<marker orient="auto-start-reverse">`, `<radialGradient fr>`, `<mask mask-type="alpha">`, `<feDropShadow>` | **Excluded** (`Profile 1` bans all `<filter>`/`<mask>`) | **Permitted** (`Profiles 2-3`; `<feDropShadow>` sized `>= 3σ + |offset|`; `non-scaling-stroke` needs declared min scale) | Dual stacked elements; separate markers; omit `fr`; luminance mask; 5-prim filter or layered fills |

**Global Output Bans (`SAFE-04`, `SAFE-06`, `ENG-16` — All New/Added Outputs):** `<script>`, `on*`, `<foreignObject>`, `<!DOCTYPE>`, `<!ENTITY>`, `<?xml-stylesheet?>`, `<![CDATA[...]]>`, `data:` URIs, `<image>`, external URLs (`http(s)://`, `//`, `file://`, `\\`), `javascript:`/`vbscript:`/`blob:`, SMIL (`<animate*>`, `<set>`, `<mpath>`, `<discard>`), `<handler>`/`<listener>`, `<meshgradient>`, `conic-gradient()`, `context-stroke`, `context-fill`, `mix-blend-mode`, `enable-background`, `BackgroundImage`/`BackgroundAlpha`, `filterRes`, CSS `clip`, `xml:base`, CSS `transform*`.

### 4.2 Presentation-First Styling & `NCName` IDs (`ENG-15`)
Default to presentation attributes (`ENG-15`), hoisting only safely inherited paint attributes (`fill`, `stroke`, `stroke-width`, `stroke-linecap`, `stroke-linejoin`) to semantic `<g>`. All newly authored/re-scoped IDs obey `^[A-Za-z][A-Za-z0-9_-]*$` (`<asset-slug>-<purpose>`), unique per file and across sets, with 100% typed `#ref` closure (`url(#...)`, `href`, `xlink:href`, `aria-labelledby`, `aria-describedby`, `<style>` `#id`, `<mpath>`, `<feImage>`).

### 4.3 Canonical 5-Context ARIA Matrix (`ENG-14`)
1. **Declared Informative Inline (`Profile 1` / `Profile 2`):** `role="img"` + `aria-label="..."`, OR `<title id="...">` referenced via `aria-labelledby="..."` (optional `<desc id="...">` strictly via `aria-describedby`—**never** inside `aria-labelledby`).
2. **Declared Informative Inline Schematic (`Profile 3` w/ live `<text>`):** Prefer **`role="graphics-document"`** (or `aria-labelledby`/`aria-describedby` without `role="img"`) so child `<text>` remains navigable (`[[typography]]`); use `role="img"` only for intentional atomic summaries.
3. **Declared Decorative / Inside Labeled Control:** `aria-hidden="true"` (+ `focusable="false"` in inline HTML if needed) and **omit `<title>`**.
4. **Unknown Context / Raw Standalone `.svg`:** Neutral root (omit `role`, `aria-hidden`, `<title>` by default so integrating `<img alt>` / host controls semantics).
5. **Existing SVGs (`Modes 2, 3, 5`, `Inspect & Audit`):** Preserve existing `role`, `aria-*`, `<title>`, `<desc>` verbatim (`PRES-02`); rebind `aria-labelledby`/`aria-describedby` IDs atomically if internal IDs re-scope (`ENG-15`).

---

## 5. Preservation, Surgical Edits, CSS Cascade & `OD-07` Sprites

- **Surgical Span Edits (`SE-40..44`, `PRES-02`):** Modify strictly authorized `Change Set` spans + listed dependents; preserve untouched indentation, line endings, attribute order/quoting, numeric precision, XML comments, unused `<defs>`, namespace prefixes, custom editor namespaces (`sodipodi:`, `illustrator:`, `sketch:`, etc.), and External Coupling Contracts (`id`, `class`, `data-*`, `aria-*`, `<title>`, `<desc>`, CSS custom properties, `viewBox`) verbatim—**never re-serialize XML AST back to text** (`SE-42`). Enumerate all duplicates (`SE-44`) before editing.
- **CSS Cascade Inspection (`MODE-02`):** Trace `<style>` `!important` > inline `style=""` `!important` > inline `style=""` > `<style>` specificity > presentation attrs > inherited parent `<g>` before color/fill/stroke edits. Edit in the layer that actually governs rendered output.
- **`viewBox`-Overflow Gate (`MODE-02`):** If stroke doubling, `square` caps, miter spikes, text growth, or filter expansion exceeds preserved `viewBox`, pause at Tier 3 (Meta-Consumer: `BLOCKED_PRECONDITION` unless `allow_viewbox_expansion: true`) offering **(a)** expand `viewBox` (+ proportional intrinsic `width`/`height`) vs **(b)** scale geometry inside preserved `viewBox`.
- **Pre-Existing Hazards, Animations & Rasters (`SE-50..61`, `PRES-01`, `PRES-04`):** Preserve valid SMIL/CSS animations verbatim (disclose static frame != motion, `ERR-02`). Quarantine active hazards (`SAFE-03`: `[Sanitized-Preview]` if `EXEC != None`, else `PREVIEW_BLOCKED_UNSAFE`); pause at Tier 3 before mutating/stripping hazards in edit/repair modes (`Inspect & Audit` reports without pausing). Surface benign verified raster `<image>` byte share + local metadata paths as `Advisory` (`PRES-04`).
- **Workspace Sprites (`OD-07`):** Preserve relative workspace sprite links (`<use href="sprites.svg#id">`) when: (1) zero network/protocol schemes, (2) lexical + realpath/symlink containment (`SAFE-07`), (3) transitive `[Parser-Audit]` passes `SAFE-01..05` & cyclic `#ref` checks (or emit `SECURITY_UNVERIFIED_NO_PARSER` when `EXEC = None`). Under isolated renderers blocking local reads, waive external-sprite render error and disclose the gap (`VER-03`).
