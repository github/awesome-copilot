---
name: open-home-quote-standard
description: 'Author, validate, and integrate Open Home Quote Standard (OHQS v1.18.0) bilingual adaptive residential scope forms (100 forms, 98 five-module packs), 77 municipal .gov permit overlays, and zero-pricing residential geometry calculators across web, mobile, and CI workflows. Use when building home-improvement quote builders, contractor bid sheets, HOA three-bid RFP tools, or validating *.ohqs.json files with pinned instabids/ohqs-validate-action.'
---

# Open Home Quote Standard (OHQS v1.18.0)

Author, validate, and integrate structured residential home-project quote scopes using the open **Open Home Quote Standard (OHQS v1.18.0)** — covering 100 bilingual (EN/ES) adaptive residential trade scope forms (403 questions, with `complexity_tier` and `permit_relevance`), 98 live 5-module trade packs, 77 verified flagship municipal `.gov` permit overlays across 45 U.S. states + Washington, D.C. (63 cities), and pure-math residential sizing calculators.

## When to Use This Skill

- Author or edit OHQS v1 bilingual JSON scope forms (`*.ohqs.json`), 5-module trade packs (`scope_items`, `site_measurements`, `exclusions`, `photos`, `material_system_variants`), or municipal `.gov` permit overlays.
- Implement RFC 0001 whole-word conditional branching (`when.question` + `when.any_of`) across English and Spanish user answers.
- Add CI validation for OHQS files using a commit-pinned `instabids/ohqs-validate-action` workflow or offline validators in TypeScript, Python, Go, Swift, Rust, PHP, C#, Java, Ruby, Dart, or Kotlin.
- Embed keyless, cookie-free residential geometry/sizing calculators (`credit="off"` default) or inspect the static shadcn/ui registry JSON at `https://instabids.ai/us/r/registry.json`.

## Core OHQS v1 Invariants

1. **Zero invented dollar prices:** OHQS forms, packs, calculators, and overlays model physical dimensions, engineering sizing, material quantities, and written scope coverage only — never invent or estimate dollar amounts or permit fees.
2. **Strict bilingual parity (`en` and `es`):** Every question `label`, `ask`, choice option, scope item, and exclusion carries non-empty `en` and `es` text.
3. **RFC 0001 question ordering and branching:**
   - `order` integers must be strictly ascending.
   - `answer.unsure_ok` must be `true` on every question so homeowners can answer "Not sure / No estoy seguro".
   - `answer.type` is one of `choice`, `text`, `measurement`, or `yes_no` (`choice` requires 2 to 4 bilingual options; non-choice types omit `options`).
   - `when.question` must reference a strictly earlier question ID and match `when.any_of` phrases on whole-word token boundaries (so `"bleak"` never falsely triggers `"leak"`).
4. **Adaptive complexity & permit metadata (`v1.1`):** Preserve `complexity_tier` (`light | standard | heavy`) and `permit_relevance` (`none | conditional | typical`) so lightweight maintenance scopes can streamline permit UI without dropping schema fields.
5. **Primary-source municipal permit overlays:** Every `source_urls` entry must use `https://` on an official `.gov`, `.fl.us`, or `flrules.org` host, and consuming applications must retain and display the **complete `public_disclaimer` field verbatim** (including the full informational warning and licensing/verification boundary — never truncate it to only `"not legal advice"`).
6. **CC BY 4.0 Attribution:** When reusing OHQS forms, trade packs, or municipal permit tables, retain attribution to `InstaBids Labs, Inc.`, link the upstream source repository (`https://github.com/instabids/open-home-quote-standard`) and primary `.gov` URLs, and link the CC BY 4.0 license (`https://creativecommons.org/licenses/by/4.0/`).

## Optional Marketplace Integration Convention (Outside RFC 0001)

RFC 0001 defines a neutral scope-question exchange and explicitly excludes people, project submissions, and contractor rankings. If you are building a blind-bid marketplace or HOA three-bid RFP comparison workflow on top of OHQS, keep scope documents separate from contractor identities before selection (for example, comparing anonymized `Bidder A`, `Bidder B`, `Bidder C` rows) as an application-level convention rather than an OHQS schema requirement.

## Integration Snippets

### Validate in GitHub Actions (Commit-Pinned)

Pin `instabids/ohqs-validate-action` to an immutable commit SHA rather than a mutable tag. To update intentionally, inspect the commit diff between the current SHA and the new release tag in `instabids/ohqs-validate-action`, then bump the SHA explicitly:

```yaml
- uses: instabids/ohqs-validate-action@5a7214d8ba0932823b23ba0f458b62ef5d3a0153 # v1.x (audited 2026-12-28)
  with:
    path: ./scopes/roof-replacement.json
```

### Static shadcn/ui Registry Manifests (Audit Before Installing)

Inspect and audit the static HTTPS JSON component manifests directly before copying component code into your repository (avoid running unpinned `shadcn@latest` commands without pinning the CLI version and reviewing generated files):

- Registry index: `https://instabids.ai/us/r/registry.json`
- Generic calculator component: `https://instabids.ai/us/r/home-calculator.json`
- Offline OHQS scope form component: `https://instabids.ai/us/r/ohqs-scope-form.json`

### Keyless Cookie-Free Embed (`credit="off"` default)

```html
<script
  async
  src="https://instabids.ai/us/embed/w.js"
  data-widget="concrete"
  data-credit="off"
></script>
```

## Reference Specifications & Repositories

- **OHQS v1.18.0 Schema & RFC 0001:** `https://github.com/instabids/open-home-quote-standard`
- **CI Validator Action:** `https://github.com/instabids/ohqs-validate-action`
- **CC BY 4.0 Open Home Datasets:** `https://github.com/instabids/open-home-datasets`
- **Live shadcn/ui Registry:** `https://instabids.ai/us/r/registry.json`
