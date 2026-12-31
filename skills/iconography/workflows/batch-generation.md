# Mode 4: Batch Generation (`[[batch-generation]]`)

**Goal:** Produce a coordinated set of *N >= 2* distinct standalone SVGs (`0 -> N`) sharing unified grammar, global `NCName` ID uniqueness, and per-item/set-wide validation (`MODE-04`, `QUAL-03`, `ERR-03`, `OUT-01/03`). Composes `[[design-language]]`, `[[svg-engineering]]`, `[[visual-analysis]]`, `[[quality-assurance]]`, per-item synthesis via `[[create-from-reference]]` / `[[create-variations]]`, and conditional `[[typography]]`.

---

## 1. Phase A Exemplar Check, Contract Lock & Pilot Gate (`SUP-04`, `MODE-04`)

1. **Read-Only Exemplar & Token Intake:** If `ExemplarSet` or `DesignTokens` supplied (`SUP-04`), validate workspace containment (`SAFE-07`) and run `[Parser-Audit]` (or manual + `SECURITY_UNVERIFIED_NO_PARSER`) read-only (`0` mutations). Disjoint core exemplars pause at Tier 3 (`[[design-language]]` Section 3.2; Meta-Consumer: `BLOCKED_PRECONDITION` unless `dominant_style_match: true`).
2. **Lock `Set Style Contract` BEFORE Item 1 (`DL-30..31`):** Fix `viewBox`, intrinsic `width`/`height`, safe padding, `AssetProfile` + `OD-04` baseline, stroke tiers, cap/join/radius grammar, palette/`OUT-04` tokens, deterministic kebab-case filenames, `ENG-14` embed posture, and global `NCName` prefixes (`<item-slug>-<purpose>`).
3. **Unanchored `1-2` Pilot Tier 3 Gate (`MODE-04`):** If the prompt supplies **no concrete Style Source SVG, no `DesignTokens`, and no strict uniform style contract**, synthesize **`1-2` pilot samples ONLY**, emit visible `VIS-01` Pre-Flight Plan, validate pilots (`VER-01..04`), and **pause at Tier 3** for user confirmation before generating items `3..N` (Meta-Consumer: fail closed `BLOCKED_PRECONDITION`).
4. **`AUTO-03` & Bulk Overwrite Tier 3 Gates:** Trigger `AUTO-03` upfront if `HasVisualLoop = false` and batch emits `<filter>`/`<mask>`/`<text>` `Profile 2` or `Profile 3` items (`allow_unrendered_high_risk`). Trigger Tier 3 bulk-overwrite gate whenever `>= 2` target files already exist (`allow_overwrite`).

---

## 2. Pre-Generation Isolation, Phased `FS=None` Slicing & Synthesis (`OUT-01`, `QUAL-03`)

1. **Metaphor Distinguishability Check (`QUAL-03`):** Verify distinct semantic silhouettes across all *N* concepts before authoring so distinct icons do not collapse into confusingly similar outlines.
2. **Phased `FS = None | ReadOnly` Batching (`OUT-01`):** Whenever `FS = None|ReadOnly` and generating all *N* SVGs in one turn risks output truncation:
   - **Never emit `<!-- ... -->` truncation stubs** and **never convert the batch into a single `<symbol>` sprite sheet unless explicitly requested**.
   - **Turn 1 (Phase 1):** Emit locked `Set Style Contract` + **complete *N*-item ID Reservation Ledger** reserving all *N* filenames and globally unique `NCName` prefixes (`<item-slug>-*`) + complete preflight check + slice `1..k` complete untruncated fenced SVG XML blocks (`OUT-03` dispositions: `1..k` `EMITTED`, `(k+1)..N` `PENDING`; `Outcome State = COMPLETED_PARTIAL`, `"Emitted k of N; Pending N-k"`).
   - **Turns 2..m:** Re-anchor strictly to Phase 1's `Set Style Contract` and ID Reservation Ledger across all remaining items until `N of N` complete (`VERIFIED_*`).

---

## 3. Full-Set Preflight, `ERR-03` `Halt-Before-First-Overwrite` & `VER-05`

1. **`100%` Preflight Before First Write (`ERR-03`, `MODE-04`):** Generate and verify **all *N* items** (`Stage B1` `[Parser-Audit]`/`CORE`, cross-file `NCName` ID collision scan, `Set Style Contract` parity, plus `Stage B2/B3` `VER-05` uniform-scale contact sheet if `HasVisualLoop`) **before touching the first workspace target**:
   - **`atomic-all` (Mandatory Default):** If ANY item `1..N` fails preflight or exhausts `PORT-04` (`REFINEMENT_LIMIT_REACHED`, counting `min(2*N, 10) + 1` session passes and short-circuiting `>= 2` shared-contract failures), **halt before first write** (`0` live files written/overwritten -> `BLOCKED_PRECONDITION` or `FAILED_VERIFICATION`), emitting 1:1 `SKIPPED_*` `OUT-03` ledger.
   - **`commit-valid-with-ledger` (Explicit Authorization Only):** Requires `allow_partial_commit: true` / interactive confirmation. Persist ONLY `100%`-verified siblings (`k >= 1` -> `COMPLETED_PARTIAL`; `0` persisted -> `FAILED_VERIFICATION`), isolating failing items cleanly (`SKIPPED_FAILED`/`SKIPPED_BLOCKED`).
2. **Scoped Persistence & Rollback Honesty (`PRES-03`, `ERR-03`):** Under `FS = ReadWrite` + `EXEC = WorkspaceWritable`, commit via `[Staged-Write]` (`os.replace()` + compensating rollback + TOCTOU hash check, disclosing `per-file-os-replace-only`). Under `EXEC != WorkspaceWritable`, validate in memory -> sequential host `FS` writes + read-back diff -> on mid-commit I/O error (`IO_COMMIT_ABORTED`), halt immediately, restore buffered baselines (`STAGED_ROLLED_BACK` vs `ROLLBACK_FAILED` / `IO_ABORTED`), and never claim OS multi-file crash atomicity.
3. **Deliver `RPT-05` Mode B (or `iconography.report.v1`):** Complete 1:1 `OUT-03` Status Ledger, exact `VER-05` claim (`batch-verified` vs `structurally-batch-checked`), and `OUT-04` token table if used.
