# Mode 3: Create Variations (`[[create-variations]]`)

**Goal:** Derive `1..N` sibling SVGs (`1 -> 1..N`) from an existing canonical SVG along explicit variation axes (theme, outline/filled weight, lockup, scale split) while keeping the **canonical source byte-identical** and enforcing family coherence (`QUAL-03`, `ENG-15`). Uses `[[visual-analysis]]`, `[[design-language]]`, `[[svg-engineering]]`, `[[quality-assurance]]`, and conditional `[[typography]]` (`lockup` or source `<text>`).

---

## 1. Phase A Canonical Security & Canonical-Defect Gate (`MODE-03`)

1. **Pre-Render Gate (`INP-01`, `SAFE-01..07`, `OD-07`):** Inspect canonical SVG + `OD-07` sprites before any render/derivation (`[Parser-Audit]` or manual + `SECURITY_UNVERIFIED_NO_PARSER`). Malformed XML that cannot be parsed halts cleanly (`BLOCKED_PRECONDITION` / `TYPE_MISMATCH`).
2. **Canonical Source Lock (`PRES-02`, `MODE-03`):** Compute canonical baseline `sha256` (or exact immutable snapshot). **Zero edits may touch the canonical source file.**
3. **Canonical-Defect Tier 3 Gate (`MODE-03`):** If the canonical source holds a non-hazard Confirmed Defect impacting derived variants (e.g., clipped `viewBox`, dangling `#ref`, invalid path, collapsed `objectBoundingBox`), pause at Tier 3 (Meta-Consumer: fail closed `BLOCKED_PRECONDITION` unless `canonical_defect_policy` is set):
   - Option (a) Repair canonical source first via `[[debug-and-repair]]` (`Mode 5`) before deriving;
   - Option (b) Fix inside derived variants only (`emit_candidate_preserve_canonical`) leaving canonical untouched;
   - Option (c) Report and halt (`halt_report`).

---

## 2. Lock Variation Axes, Profile Transitions & Theme Gates (`DESIGN-LANGUAGE`)

1. **Define Invariant vs. Varied Axes (`[[design-language]]` Section 4):** Lock canonical `viewBox`, construction grammar, optical density, and untouched geometry (`Set Style Contract`), separating exact axes from intended variation deltas.
2. **Theme Axis Gate (`MODE-03` + `OD-04`):**
   - Light/dark theme variations **default to two separate standalone static files** (`<stem>-light.svg`, `<stem>-dark.svg`) using concrete `#RRGGBB` values.
   - Single-file CSS adaptive (`@media (prefers-color-scheme)`) is emitted **only on explicit request** under `Modern Static Baseline`. If requested on a **`Profile 1`** asset (`Strict SVG 1.1` mandatory), **pause at Tier 3** proposing two static `Strict SVG 1.1` files vs explicit upgrade to `Profile 2` (`Modern Static`)—never silently violate `Strict SVG 1.1`.
3. **Lockup & Optical-Size Scale Transitions (`ENG-13`, `VIS-03`):**
   - Adding a `4+` char badge/wordmark (`lockup`) to a `Profile 1` mark **explicitly transitions** the derived variant to `Profile 2` or `Profile 3` (`[[typography]]` `ENG-13` + `ENG-14`, triggering `AUTO-03` when `HasVisualLoop = false`).
   - If multi-scale targets violate `VIS-03 >= 1.0 CSS px`, split into optical-size sibling files (`Profile 1` micro `16-24px` vs `Profile 2` spot `64px+`) rather than cramming illegible micro geometry.
4. **Hazard Policy (`PRES-01`):** Derived variants default to clean static `SAFE-04` outputs; preserve pre-existing hazards only upon explicit Tier 3 confirmation.

---

## 3. Derive Siblings, Verify `100%` Set Parity & Persist (`ENG-15`, `VER-05`, `ERR-03`)

1. **Deterministic Naming & Global `NCName` IDs (`OUT-03`, `ENG-15`):** Name siblings deterministically (`<stem>-<axis>.svg`), allocate unique global IDs (`^[A-Za-z][A-Za-z0-9_-]*$`) across the full family, and update internal `#ref` and `aria-labelledby`/`aria-describedby` targets atomically (`ENG-14`).
2. **Verify Every Variant & `100%` Contact Sheet (`VER-01..05`):** Run B1-B2 per variant + `Set Style Contract` & cross-file ID check (`structurally-batch-checked`). Under `HasVisualLoop`: inspect uniform-scale side-by-side sheet including canonical source (`batch-verified`, `reference-matched`). Enforce `PORT-04` budget; withhold live writes if `REFINEMENT_LIMIT_REACHED`.
3. **Persist & Deliver (`ERR-03`, `RPT-05`):** Re-verify canonical `sha256` immutability. Under `FS = ReadWrite` (`N >= 2` uses `[Staged-Write]` `atomic-all` preflight or full in-memory validation + host FS diff; bulk overwrite of existing targets requires Tier 3 authorization). Emit `RPT-05` **Mode B** (or `iconography.report.v1`) with complete 1:1 `OUT-03` Status Ledger (`VER-05`, `OUT-04` if tokens used).
