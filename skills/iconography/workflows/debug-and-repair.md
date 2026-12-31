# Mode 5: Debug & Repair (`[[debug-and-repair]]`)

**Goal:** Diagnose and fix strictly **Confirmed Defects** (`1 -> 1`, or `1 -> 0` returning `NO_DEFECTS_FOUND`) in an existing SVG in causal dependency order without silently optimizing valid bloated markup or breaking `PRES-01`/`PRES-02` preservation contracts. Uses `[[svg-engineering]]`, `[[quality-assurance]]`, optional `[[visual-analysis]]` (unclear visual root causes), and conditional `[[typography]]` (`<text>` defects or `Profile 1` `<text>` checks). **Never loads `[[optimize]]` implicitly (`OD-01`).**

---

## 1. Phase A Security-First Intake & Bounded Triage (`INP-01`, `SAFE-01..07`)

1. **Workspace & Byte Pre-Screen:** Enforce `SAFE-07` containment (`.git/` blocked, symlinks checked) and `INP-01` byte/encoding/root checks (`.tsx`/`.vue`/`.html` -> `TYPE_MISMATCH`).
2. **Pre-Render Security Gate:** Execute `[Parser-Audit]` (or manual + `SECURITY_UNVERIFIED_NO_PARSER`) before any diagnostic render.
   - `DTD_FORBIDDEN`: halt fail-closed unless literal entity-free W3C header strip explicitly authorized.
   - `CIRCULAR_REFERENCE`: `Mode 5` permits bounded unexpanded AST cycle diagnosis so cyclic `#ref` links can be located and repaired (or Tier 3 paused if intent is ambiguous).
   - `PRES-01` active hazards (`<script>`, `on*`, SMIL, `<foreignObject>`, external refs): quarantine via `[Sanitized-Preview]` before diagnostic render (`EXEC = None` -> `PREVIEW_BLOCKED_UNSAFE`), and pause at Tier 3 before mutating or removing active hazards (`strip_hazards`). Preserve valid `OD-07` workspace sprites and benign verified raster `<image>` assets (`PRES-01/04`).

---

## 2. Confirmed Defect Triage vs. Non-Defect Valid Bloat (`MODE-05`)

Evaluate defects across Quality Layers 1-4 strictly using `Mode 5` scoping (`[[quality-assurance]]` Section 5):
- **In-Scope Confirmed Defects (`Blocking` / `Major`):** Malformed XML syntax, missing `xmlns`/`viewBox`, clipped `viewBox`/overhangs, dangling/cyclic `#ref`, missing `fill="none"` causing black shapes, zero-dim primitives, invalid `<path d>` / single-arc 360-deg circles / `NaN`, inverted `nonzero` cutout hiding primary holes, singular transform (`|det| <= 1e-9`), zero-span `objectBoundingBox` collapse (`ENG-09`), `<filter>` in `Profile 1` or `< 3σ + |offset|` clipping/missing `sRGB`, banned color syntax (`stop-color="none"`/`rgba()`), conflicting `OD-04` constructs, `VIS-03 < 1.0 CSS px` dropout, `<text>` overlap / `dominant-baseline`+`dy` collision / missing generic fallback / `Profile 1` `<text>`, `<desc>` inside `aria-labelledby`.
- **Strictly Exempt Valid Bloat (`0` Defects — Do NOT Edit!):** Unused `<defs>`, redundant single-child wrapper `<g>`, unrounded precision or trailing `.0`, no-op `translate(0 0)`, unused `xmlns:xlink`, editor namespaces, valid **`transform` nesting `> 2`**, benign CSS `<style><![CDATA[...]]></style>` (no `<` breakout / no CSS hazards), and benign visual-only SMIL (`PRES-01`).
- **Short-Circuit Clean Exit (`1 -> 0`):** If zero Confirmed Defects exist, make **zero file mutations** (`sha256` identical) and deliver **`NO_DEFECTS_FOUND`** under `VERIFIED_COMPLETE` or `VERIFIED_WITH_CAPABILITY_GAPS` (`RPT-05` Mode B). Never offer unsolicited minification without clearly separating opt-in `[[optimize]]` (`SUP-01`).

---

## 3. Causal Dependency Repair & Surgical Preservation (`SE-40..44`)

Fix Confirmed Defects strictly in causal order (fixes downstream symptoms together with root causes):
1. Encoding, XML well-formedness & root `xmlns` (`ENG-01`).
2. `viewBox` framing & bounds (`ENG-02`).
3. IDs, `<defs>`, `objectBoundingBox` -> `userSpaceOnUse` & `#ref` closure (`ENG-09`, `ENG-15`).
4. Geometry, `<path d>`, winding polarity, acute miters & invertible transforms (`ENG-04..07`).
5. Paint syntax, opacity/blends, `<clipPath>`, `<mask>`, & `<filter>` `3σ + |offset|` + `sRGB` (`ENG-08`, `ENG-10..12`).
6. Live `<text>` / `<tspan>` layout & `ENG-14` ARIA bindings (`ENG-13`, `ENG-14`).

Apply minimal surgical text-span edits (`SE-40..44`): preserve `External Coupling Contracts` (`id`, `class`, `data-*`, `aria-*`, comments, editor namespaces), indentation, quotes, and benign pre-existing styles/animations (`PRES-01`, `PRES-02`).

---

## 4. Verification (`VER-01..06`), `PORT-04` & `PRES-03` Commit

1. Re-run Stage B1 (`[Parser-Audit]` / manual) + Stage B2-B3 (`[Raster-Render]` / `[Visual-Inspect]`) + Stage B4 (`VER-06` baseline diff verifying **zero** unrequested optimizations or contract loss).
2. Enforce `PORT-04` budget (`MAX_VISUAL_RETRIES_PER_ASSET = 3`); on exhaustion (`REFINEMENT_LIMIT_REACHED`), withhold all live writes (`FAILED_VERIFICATION`).
3. Persist clean single-file repairs via `PRES-03` (`[Staged-Write]` or validated host `FS` write + read-back diff) or non-destructive sibling if ambiguous/multi-file (`ERR-03`), reporting via `RPT-05` Mode B (or `iconography.report.v1`).
