# Operation: Optimize (`[[optimize]]`, `SUP-01`)

**Goal:** Reduce SVG payload size and clean redundant structural bloat (`1 -> 1`) **strictly upon explicit user request** (never auto-invoked by `Mode 5` or other modes). Uses `[[svg-engineering]]`, `[[quality-assurance]]`, conditional `[[visual-analysis]]` (Level 2 multi-object inventory), and conditional `[[typography]]` (`<text>` whitespace/hooks in scope).

---

## 1. Phase A Gate & Two-Level Optimization Policy (`SUP-01`, `PRES-01..02`)

1. **Pre-Render Security Gate:** Validate containment (`SAFE-07`), encoding (`INP-01`), DTD/bounds (`SAFE-01/02`), and hazards (`SAFE-05`, `OD-07` sprites) via `[Parser-Audit]` (or manual + `SECURITY_UNVERIFIED_NO_PARSER`) before rendering. Quarantine preserved active hazards (`SAFE-03`); pause at Tier 3 before stripping hazards (`strip_hazards`).
2. **Choose Optimization Level Explicitly:**
   - **Level 1 — `Hook-Safe Lossless Cleanup` *(Default `SUP-01`)*:** Geometry and visible behavior remain unchanged, and all `External Coupling Contracts` (`PRES-02`) stay untouched:
     - **Allowed:** Remove verifiably dead internal `<defs>` (after tracing **all** `url(#...)`, `href`, `xlink:href`, `<style>` selectors, `aria-labelledby`/`describedby`, `<mpath>`, `<feImage>`, and preserved SMIL references), collapse single-child attributeless wrapper `<g>` elements, strip redundant identity transforms (`translate(0 0)`), trim trailing `.0` numeric noise (`ENG-03` without breaking arcs/tangents), remove unreferenced inter-element whitespace **outside `<text>` / `xml:space="preserve"`**, and omit unused `xmlns:xlink` (`ENG-01`).
     - **Strictly Preserved:** `id`, `class`, `data-*`, `aria-*`, `role`, `<title>`, `<desc>`, CSS custom properties, `<style>` selectors, XML comments, proprietary editor namespaces (`sodipodi:`, `illustrator:`, `sketch:`, etc.), animations (`SE-50..58`), benign rasters (`PRES-04`), and `OD-07` sprites.
   - **Level 2 — `Lossy Simplification / Hook & Metadata Stripping` *(Autonomy Tier 3 Required)*:**
     - Includes path anchor simplification/precision re-rounding (`ENG-03`), merging equal-paint adjacent paths/defs, removing unused `id`/`class`/`data-*`/XML comments/editor metadata, or compressing `<path>` formats.
     - **Mandatory Tier 3 Gate:** Pause before acting (Meta-Consumer: `BLOCKED_PRECONDITION` unless `allow_lossy_optimize: true`). Treat pre-existing `PRES-04` metadata/raster cleanup separately from lossy geometry simplification.

---

## 2. Verification, Equivalence Gate & Byte-Delta Delivery (`VER-01..06`, `RPT-02`)

1. **Structural & Diff Verification (`VER-02`, `VER-06`):** Run `[Parser-Audit]` + baseline-to-candidate diff confirming Level 1 preserved every hook/comment/editor namespace (`PRES-02`) and Level 2 modified only authorized scopes (`STALE_EDITED` rule triggers re-audit after every pass).
2. **Visual Equivalence Requirement (`VER-03`, `VER-04`):**
   - For **Level 2 Lossy** optimizations with `HasVisualLoop = true`: inspect min/max renders side-by-side against original (`modification-scoped`) confirming visual equivalence before committing.
   - When `HasVisualLoop = false` on Level 2 Lossy: explicitly flag unverified visual equivalence under `Unverified / Not Run` (`VERIFIED_WITH_CAPABILITY_GAPS` — never claim lossless parity, `RPT-04`).
3. **Commit & Report (`PRES-03`, `RPT-05` Mode B / `iconography.report.v1`):** Default non-destructively (or single-file `PRES-03` validated write when unambiguously requested for Level 1, / explicit Tier 3 overwrite for Level 2 / bulk `ERR-03`). Always report exact before/after byte sizes and delta (`B_before -> B_after`, `-delta%`), never confusing optimization bloat reduction with defect repair.
