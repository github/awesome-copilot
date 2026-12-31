# Typography & Label Layout Reference (`[[typography]]`)

**Purpose:** Portable live `<text>` and `<tspan>` determinism (`ENG-13`) for `Profile 2` (`Bounded Geometric Spot Graphic`) and `Profile 3` (`Simple Static Labeled Schematic`), the `Profile 1` zero-`<text>` and `1-3` character geometric monogram boundary (`OUT-02`, `Section 16`), outlined-text preservation (`PRES-02`), and `Profile 3` `role="graphics-document"` navigable labeling (`[[svg-engineering]]`). *(Loaded conditionally when live `<text>` is present or when enforcing the `Profile 1` `<text>` / monogram boundary. General geometry/filters and the full 5-context ARIA matrix belong to `[[svg-engineering]]`.)*

---

## 1. Profile Boundaries & Monogram Gate (`ENG-13`, `OUT-02`, `AUTO-04`)

| Asset Profile | Live `<text>` / `<tspan>` / `<textPath>` | Outlined Geometric Text Rule | Scope Gate & Action |
| :--- | :--- | :--- | :--- |
| **`Profile 1`** *(Portable UI Icon / Mark)* | **Strictly Forbidden** (`0` elements) | **`1-3` characters max** clean geometric sans-serif monogram only (must satisfy `VIS-03 >= 1.0 CSS px` stroke & counter-aperture gaps) | Requests for `4+` character wordmarks or labels **cannot remain `Profile 1`**: transition explicitly to `Profile 2` or `Profile 3` using portable live `<text>` (`ENG-13`), or confirm a `1-3` char geometric monogram at Autonomy Tier 3 (`AUTO-01`). |
| **`Profile 2`** *(Bounded Spot Graphic)* | Text-free by default; **allowed** for explicit short badge/wordmark labels | **Forbidden for `4+` char prose** | Any emitted live `<text>` must obey Section 2 invariants AND triggers `AUTO-03` Tier 3 gate when `HasVisualLoop = false` (`BLOCKED_PRECONDITION` for Meta-Consumer unless `allow_unrendered_high_risk: true`). |
| **`Profile 3`** *(Simple Static Schematic)* | **Allowed** (diagram-box titles, callouts, schematic labels) | **Forbidden for `4+` char prose** | Always emits visible `VIS-01` Plan (`text_posture`) AND triggers `AUTO-03` when `HasVisualLoop = false`. |

**Hard Non-Goal (`AUTO-04`):** Requests asking to convert arbitrary prose or multi-word copy into outlined `<path>` glyphs decline under `Section 16` exclusions, offering portable live `<text>` in `Profile 2`/`Profile 3` (or a `1-3` char geometric monogram in `Profile 1` upon explicit confirmation).

---

## 2. Ten Invariants for Portable Live `<text>` & `<tspan>` (`ENG-13`, `QUAL-02`)

Every live `<text>` element in `Profile 2` or `Profile 3` MUST obey all ten structural invariants:

1. **Cross-Platform Generic Fallback Stack:** `font-family` MUST end in a generic CSS/SVG family (`sans-serif`, `serif`, or `monospace`)—for example `'Inter', 'Segoe UI', Arial, sans-serif` or `'JetBrains Mono', ui-monospace, monospace`.
   - **Prohibited:** `@font-face`, `@import`, external font URLs, embedded font `data:` URIs (`SAFE-04`), and deprecated SVG `<font>` elements.
2. **Unitless `font-size` & No `textLength` Distortion:** Declare `font-size` as unitless `viewBox` user units (e.g., `font-size="14"`) and `font-weight` numerically (`400`, `500`, `600`, `700`). **Avoid `textLength`**—forced glyph stretching/compression causes uneven spacing, ugly hinting, and conceals true text overflow.
3. **Strict Whitespace Trimming:** Strip leading and trailing XML indentation newlines/spaces inside `<text>` and `<tspan>` (`<text x="100" y="54">Box A</text>`), preventing invisible spaces from skewing `text-anchor="middle"` or `"end"` alignment. Use `xml:space="preserve"` solely when intentional internal multi-space runs exist.
4. **Explicit Multi-Line Placement:** SVG `1.1`/`Modern Static` engines perform **zero automatic word wrapping**. Author every line via separate `<text>` elements or `<tspan>` children carrying explicit `x` and `y` (or line-step `dy`) coordinates—aligned to exact `Copy` (`TOL-05`).
5. **Calibrated `dy` Centering — Zero `dominant-baseline` Collision:**
   - Always declare explicit `text-anchor` (`start`, `middle`, or `end`).
   - Vertically center Latin capital labels at `y_box_center` using explicit `dy="0.35em"` on `<text>` (or computed baseline `y = y_center + 0.35 * font_size`).
   - **Never combine `dy` with `dominant-baseline="central"` or `"middle"`**—static rasterizers and browsers diverge when both attributes shift baselines simultaneously (`Major` defect; under `Strict SVG 1.1`, omit `dominant-baseline` completely).
6. **Mandatory Horizontal & Vertical Clearances (Supersedes Legacy Slack Rules):**
   Because cross-OS system fallbacks vary up to `~18%` horizontally and `~25%` vertically across FreeType, CoreText, and DirectWrite metric boxes, every text container MUST allocate:
   - **Horizontal clearance:** **`>= 20%`** of estimated rendered label width inside the enclosing container, diagram box, badge, or `viewBox` safe margin.
   - **Vertical clearance:** **`>= 25%` of `font-size`** above cap-height AND **`>= 25%` of `font-size`** below descender baseline inside its container.
   - Where container dimensions are not locked invariant (`[[design-language]]` `DL-23`), enlarge container bounds to honor `>= 20%` H / `>= 25%` V margins cleanly; if container dimensions are invariant (`Mode 2`/`Mode 3`), trigger the `viewBox`/layout Tier 3 gate (`MODE-02`) before truncating copy.
7. **Complex Scripts, RTL & Language Tagging (`ENG-13`):**
   - Tag non-default script runs explicitly with `xml:lang` (e.g., `xml:lang="ar"`, `xml:lang="ja"`, `xml:lang="hi"`). Never assume Latin glyph widths predict mixed-script metrics.
   - **RTL (Arabic, Hebrew):** Set `direction="rtl"` (and `unicode-bidi="bidi-override"` or `"embed"` on mixed LTR/RTL runs); remember **`text-anchor="start"` anchors the right edge under RTL**, and expand horizontal buffer past the `20%` minimum.
   - **CJK & Indic (Devanagari, etc.):** Wide CJK square em-boxes and Indic vowel marks (matras) / stacked conjuncts exceed Latin ascender/width proportions; **never split ligatures/conjunct syllables across `<tspan>` nodes**, and add generous vertical (`> 25%`) and horizontal margins.
8. **Contrast & Paint Inheritance (`QUAL-02`, `ENG-15`):** Maintain **`>= 4.5:1`** WCAG contrast ratio between concrete text `fill` and its concrete background (`QUAL-02`). Keep `<text>` groups stacked above background containers and **never inherit `fill="none"` from a parent `<g>`** (renders text invisible unless overridden locally).
9. **Stroked & Shadowed Text (`OD-04` Interop):**
   - Under `Strict SVG 1.1 Baseline`: draw stroked outlines using **two stacked `<text>` elements** (background stroked `<text>` followed by foreground filled `<text>`), and draw text shadows via a lower-opacity offset duplicate `<text>` behind the primary label (never `<filter>` in `Profile 1`).
   - Under `Modern Static Baseline` (`Profiles 2-3`): `paint-order="stroke fill"` is permitted on a single `<text>` element (`stroke-linejoin="round"` recommended to avoid text miter spikes). Include duplicate/shadow text elements inside `Mode 2` `Change Set` enumeration (`SE-44`).
10. **Pre-Existing Outlined Text Preservation (`PRES-02`):** In `Mode 2`, `Mode 5`, or `Inspect & Audit`, never silently convert existing outlined glyph `<path>` artwork back to live `<text>`. When a `Mode 2` request asks to edit wording that turns out to be pre-outlined vector shapes, pause at Autonomy Tier 3 proposing replacement with `Profile 2/3` live `<text>` vs targeted path modification.

---

## 3. Schematic Accessibility Binding (`ENG-14`, `Profile 3`)

Coordinate text labeling cleanly with `[[svg-engineering]]` Section 4.3 (`ENG-14`):
- **Default Declared Inline `Profile 3` Schematic:** Set **`role="graphics-document"`** (with `<title id="...">` + `aria-labelledby="..."`, and optional `<desc id="...">` via **`aria-describedby="..."`**, never inside `aria-labelledby`) so screen readers can traverse individual diagram `<text>` labels and sub-groups rather than flattening them into an opaque icon.
- **Opaque Atomic Exception:** Use `role="img"` on a labeled `Profile 2`/`Profile 3` asset **only** when `<title>`/`<desc>` intentionally narrates the complete composite visual and child labels are redundant.
- **Standalone / Decorative / Existing Assets:** Standalone raw `.svg` files omit `role`/`<title>` by default; decorative embeddings use `aria-hidden="true"` without `<title>`; `Mode 2/3/5` updates re-scope any modified `aria-labelledby`/`aria-describedby` targets atomically (`ENG-15`).

---

## 4. Text Verification Honesty (`EXEC-03`, `VER-04`, `RPT-03`, `RPT-04`)

- Source heuristics checking `>= 20%` H / `>= 25%` V spacing and fallback stacks **never verify actual rendered glyph widths or line overlap** (`RPT-04`).
- When `HasVisualLoop = false` (`VISION != ClosedLoop` or `HasRenderEngine = false`): keep `AUTO-03` Tier 3 gate active, flag every live `<text>` element under `RPT-06` (`Advisory`, `rendering_risk_flag: true`), and explicitly record font metrics/glyph wrapping under `Unverified / Not Run` (`RPT-03`).
- Under a **fontless render environment** (`EXEC-03`): disclose explicit font-substitution uncertainty for `<text>`-bearing `Profile 2/3` outputs under `VERIFIED_WITH_CAPABILITY_GAPS`.
