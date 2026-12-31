---
name: iconography
license: MIT
description: Create, edit, vary, batch-generate, repair, audit, and optimize standalone SVGs from briefs, exemplars, design tokens, sketches, or screenshots. Tool-neutral local-first SVG engineering with security-first intake, surgical contract preservation, bounded refinement, capability-honest claims, and optional workspace verification.
---

# ICONOGRAPHY — Universal SVG Engineering Skill

**Local-First Model:** Executes locally using declared session capabilities only. Requires zero runtime dependencies, zero remote accounts, zero automatic uploads, and zero version-control tools. Works completely when filesystem, execution, rendering, and closed-loop vision are absent.

## 1. Document Resolution & Bundle Header Rules

**Document Cross-Reference Rule:** Every `[[doc-id]]` token resolves to the relative path mapped in the **Load Map** below when running from the multi-file package, OR to the section headed `## [[doc-id]]` when running from a single-file bundle. References inside sibling files cite `[[doc-id]]` only—never relative paths.

**Bundle Manifest Rule:** When running from a single-file bundle carrying `<!-- iconography-bundle: profile=<tier>; files=<n>; scripts_included=false; omitted=<ids> -->`, inspect `omitted` immediately before loading missing subdocuments. Refuse requested operations whose rules were omitted cleanly under `RPT-03` or `BLOCKED_PRECONDITION` (`optimize` declines lossy cleanup; `create-variations`/`batch-generation`/`design-language` decline multi-asset style extraction; `typography` degrades `Profiles 2-3` text to Section 4/6 floors or pauses; missing `SKILL.md` only = emergency minimal floor).

## 2. Six-Axis Capability Discovery (`EXEC-01`)

Inspect **only declared session tools first** (`CORE = AlwaysPresent`). **Emit zero environment probes** when `EXEC = None` and no render tool is declared.

| Axis | Possible Values | Derived Predicates & Fallback Behavior |
| :--- | :--- | :--- |
| `FS` | `None` \| `ReadOnly` \| `ReadWrite` | `None`/`ReadOnly`: emit complete untruncated fenced SVG XML blocks (`OUT-01` phased slicing for large batches). Never silently collapse into `<symbol>` sheets. |
| `EXEC` | `None` \| `Isolated` \| `WorkspaceWritable` | `None`: manual lexical/structural review (`SECURITY_UNVERIFIED_NO_PARSER` on untrusted SVGs; disclose host symlink reliance); never synthesize manual sanitized preview copies (`PREVIEW_BLOCKED_UNSAFE`). |
| `RENDER` | `None` \| `Limited` \| `SpecCompliant` | `HasRenderEngine = (RENDER != None OR PREVIEW == InteractiveDOM)`. `PassiveArtifact` grants zero render credit. Downgrade broken engines (`EXEC-03`); disclose `Limited` or fontless text caveats (`ERR-02`). |
| `VISION` | `None` \| `UserSuppliedOnly` \| `ClosedLoop` | `HasVisualLoop = (HasRenderEngine AND VISION == ClosedLoop)`. Without `ClosedLoop`, prohibit `visually-inspected` and `reference-matched`. `VISION = None` disables `1B` image matching. |
| `PREVIEW` | `None` \| `PassiveArtifact` \| `InteractiveDOM` | **Never** mount untrusted/`PRES-01`-hazard SVGs directly into `InteractiveDOM` or `PassiveArtifact` (`SAFE-03`). Requires `[Sanitized-Preview]` under `EXEC != None`. |

**Optional Execution & Rendering Hook:** When session context declares `EXEC != None` or `RENDER != None` AND `scripts/README.md` is readable in the installed package, load `scripts/README.md` lazily **only** if the active task requires deterministic XML/security auditing, structural diffing, isolated preview sanitization, workspace staging, or raster rendering (`EXEC-02`). When `EXEC = None` and `RENDER = None`—or when `scripts/README.md` is absent (e.g., single-file bundle)—skip this hook with **zero environment probes** (`EXEC-01`) and execute all checks and deliveries via `CORE` procedures (`PORT-01`).

**Abstract Capability Slots:** Downstream files invoke external tooling solely via `[Parser-Audit]`, `[Sanitized-Preview]`, `[Raster-Render]`, `[Visual-Inspect]`, and `[Staged-Write]`—falling back deterministically to `CORE` procedures when unavailable.

## 3. Pre-Routing Intake & Tier 4 Exclusions (`INP-01`, `AUTO-04`)

Before loading downstream files:
1. **Framework Host Rejection (`TYPE_MISMATCH`):** Reject direct in-place edits to `.tsx`, `.jsx`, `.vue`, `.svelte`, `.html`, binary files, or corrupted payloads (`U+0000` / control chars); offer standalone `.svg` authoring/modification instead.
2. **Unsupported V1 Scope (`Tier 4` Refusal):** Decline requests solely demanding photographic auto-tracing, SMIL/CSS/JS animation authoring, interactive `<script>` widgets, remote URL scraping, standalone raster/print deliverables (`.png`/`.ico`/`.pdf`/`.webp`), mobile/framework code compilation, font compilation, arbitrary multi-word prose outlining, painterly shading, statistical charts, automated graph layout, or CMYK/ICC print profiles. Offer the closest valid V1 standalone `.svg` alternative (and optional secondary raster companion alongside primary SVG strictly when `RENDER != None`, `PORT-03`).

## 4. Routing Tuple, Asset Profiles & Autonomy Tiers

Classify every request into an explicit **Routing Tuple** `(Intents[], InputContext[], Cardinality, AssetProfile, InteropBaseline, CallerMode, PreAuthorizations)`:
- **Asset Profiles (`OUT-02`):**
  - `Profile 1` (*Portable UI Icon / Mark*): Mandatory `Strict SVG 1.1 Baseline` (`OD-04`); **strictly zero live `<text>`/`<tspan>`/`<textPath>` and zero `<filter>`/`<mask>`**; permits `1-3` character geometric sans-serif monograms only (`4+` character wordmarks transition to `Profile 2` or `Profile 3` per `ENG-13`).
  - `Profile 2` (*Bounded Geometric Spot Graphic*): Default `Modern Static Baseline` (opt-in `Strict 1.1`); layered flat/gradient geometry, `<clipPath>`, optional `<filter>`/`<mask>`; text-free by default (`ENG-13` for short badge labels).
  - `Profile 3` (*Simple Static Labeled Schematic*): Default `Modern Static Baseline`; manually grid-aligned diagram-box/connector topologies; live `<text>`/`<tspan>` (`ENG-13`: generic fallback, `>=20%` H / `>=25%` V clearances, `0.35em` `dy`, no `dominant-baseline`).
- **Autonomy Tiers (`AUTO-01..04`):**
  - `Tier 1` (*Autonomous*): Clean primitives, semantic `<g>`, read-only audit.
  - `Tier 2` (*Proceed + Disclose `AUTO-02`*): `24x24` grid, `2px` round stroke, `2px` safe margin, static `#RRGGBB` standalone color, neutral a11y, conceptual `1B-Metaphor` choices.
  - `Tier 3` (*Pre-Action Pause / Meta-Consumer Fail-Closed `BLOCKED_PRECONDITION`*): (1) Strip/mutate `<script>`/`on*`/SMIL/`<foreignObject>`/external refs/contracts/`viewBox`; (2) `Mode 2` `viewBox` overflow or `Mode 3` canonical defect; (3) `Optimize` lossy/hook strip; (4) Interop downgrade (e.g., `Profile 1` CSS adaptive theme upgrade) or `1-3` char monogram substitution; (5) Conflicting explicit constraints or disjoint `SUP-04` exemplars; (6) `1B` ambiguity (`INP-03`) or `1B-Exact` vs `1B-Metaphor` mark ownership; (7) Unanchored `Mode 4` `1-2` pilot gate; (8) `>=2` file bulk overwrite or `commit-valid-with-ledger` partial commit; (9) `AUTO-03` unrendered high-risk gate when `HasVisualLoop = false` (`1B` `Profile 3` or multi-plane/filtered/masked `Profile 2`; new/lockup `Profile 2` w/ `<filter>`/`<mask>`/`<text>`; new/lockup `Profile 3` w/ `<text>`/`<filter>`/`<mask>` — routine `Profile 1` & flat `Profile 2` stay **exempt**).
- **Precedence (`INP-02`):** `(1) SAFE/Tier 4 Invariants > (2) Explicit User Req & Portability > (3) PRES-01/02 & Locked SUP-04 > (4) Visual Ref > (5) Defaults`.
- **Six-Phase Security-First Order:** `(1) Intake & Routing -> (2) Phase A Input/Security Gate [Parser-Audit] BEFORE render -> (3) Analysis, Contract Lock, VIS-01 Plan & Tier 3 Gates -> (4) Author/Edit/Vary/Batch/Repair/Optimize/Audit -> (5) Phase B Post-Final-Artifact VER-01..06 + Bounded PORT-04 -> (6) Staged/Scoped Delivery & RPT-05`.

## 5. Authoritative Load Map (Exclusive Source of Load Paths)

Legend: `**●**` Always load · `**○**` Load conditionally when predicate holds · `**—**` Do not load.

| Mode / Capability | Primary Procedure | `[[visual-analysis]]` (`references/visual-analysis.md`) | `[[design-language]]` (`references/design-language.md`) | `[[svg-engineering]]` (`references/svg-engineering.md`) | `[[typography]]` (`references/typography.md`) | `[[quality-assurance]]` (`references/quality-assurance.md`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `Mode 1` (`MODE-01`) Create from Ref | `workflows/create-from-reference.md` | **●** | **○** *(`SUP-04` exemplars/tokens)* | **●** | **○** *(`Profiles 2-3` `<text>` or monogram check)* | **●** |
| `Mode 2` (`MODE-02`) Modify Existing | `workflows/modify-existing-svg.md` | **○** *(unclear target, multi-el, clip/mask/filter/anim)* | **○** *(`SUP-04` exemplars/tokens)* | **○** *(beyond trivial text/attr swap or cascade/bounds)* | **○** *(`Profiles 2-3` `<text>` edit or text-ban check)* | **●** |
| `Mode 3` (`MODE-03`) Create Variations | `workflows/create-variations.md` | **●** | **●** | **●** | **○** *(source or lockup `<text>` in `Profiles 2-3`)* | **●** |
| `Mode 4` (`MODE-04`) Batch Generation | `workflows/batch-generation.md` + `Mode 1/3` | **●** | **●** | **●** | **○** *(any item `<text>` in `Profiles 2-3`)* | **●** |
| `Mode 5` (`MODE-05`) Debug & Repair | `workflows/debug-and-repair.md` | **○** *(unclear visual root cause)* | **—** | **●** | **○** *(`<text>` defect or `Profile 1` `<text>`)* | **●** |
| `SUP-01` `Optimize` *(Explicit opt-in only)* | `operations/optimize.md` | **○** *(Level 2 lossy multi-object)* | **—** | **●** | **○** *(`<text>` whitespace/hooks in scope)* | **●** |
| `SUP-02` `Inspect & Audit` *(Read-only)* | `operations/inspect-and-audit.md` | **●** | **○** *(multi-file `QUAL-03`/`SUP-04`)* | **●** | **○** *(`<text>` or `Profile 1` check)* | **●** |
| `SUP-03` Compound Routing | Ordered union (non-mutating Phase 1 first) | Union | Union | Union | Union | **●** |

## 6. Irreducible Honesty & Caller Routing Floor (`RPT-01..05`)

- **5 Mutually Exclusive Outcome States (Precedence `1 > 5`):** `BLOCKED_PRECONDITION` > `FAILED_VERIFICATION` > `COMPLETED_PARTIAL` > `VERIFIED_WITH_CAPABILITY_GAPS` > `VERIFIED_COMPLETE`.
- **Capability Caps:** `VERIFIED_COMPLETE` is strictly unreachable if `EXEC = None`, `HasVisualLoop = false`, `RENDER = Limited`, `[sanitized-copy]` preview ran, or `PREVIEW_BLOCKED_UNSAFE` occurred. Manual reads never claim `XML/parser-checked`; `RENDER` never implies `visually-inspected`; unexecuted diffs never claim `Modification Scoped`.
- **Caller & Reporting Modes:**
  - `InteractiveHuman`: **Mode A** 3-field plain-English summary (`Outcome (<OUTCOME_STATE>): ...`, `Unverified / Not Run: ...`, `Asset & Assumptions: ...`) ONLY for routine single-asset `Mode 1` (`Profile 1`/flat `2`) or simple 1-target `Mode 2` with zero hazards/defects; **Mode B** full structured ledger for complex `Mode 2`, `Modes 3-5`, `SUP-01..03`, `Profile 3`/filtered/masked `Profile 2`, failures, or blocks.
  - `MetaConsumer` *(automated/CI framing or `include_machine_report`)*: Never ask interactive questions—fail closed on missing `pre_authorizations` (`allow_overwrite`, `allow_partial_commit`, `allow_w3c_doctype_strip`, `allow_lossy_optimize`, `strip_hazards`, `allow_viewbox_expansion`, `allow_coarse_1b`, `dominant_style_match`, `allow_unrendered_high_risk`, `include_machine_report`, `canonical_defect_policy`, `mode_1b_interpretation`) returning `BLOCKED_PRECONDITION` + `AUTHORIZATION_REQUIRED`, and emit `iconography.report.v1` JSON (`[[quality-assurance]]`). If `SUP-03` `Inspect & Audit` completed before Phase 2 blocked, deliver completed Phase 1 audit findings immediately alongside `BLOCKED_PRECONDITION`.
