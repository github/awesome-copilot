---
name: open-home-quote-standard
description: 'Author, validate, and integrate Open Home Quote Standard (OHQS v1.8.0) bilingual residential scope forms, 5-module trade packs, municipal .gov permit overlays, and zero-pricing residential geometry calculators across web, mobile, and CI workflows. Use when building home-improvement quote builders, contractor bid sheets, HOA three-bid RFP tools, or validating *.ohqs.json files with ohqs-validate-action@v1.'
---

# Open Home Quote Standard (OHQS v1.8.0)

Author, validate, and integrate structured residential home-project quote scopes using the open **Open Home Quote Standard (OHQS v1.8.0)** — covering 50 bilingual (EN/ES) residential trade packs, 48 full 5-module trade packs, 57 published municipal `.gov` permit overlays across 35 U.S. states + Washington, D.C., and pure-math residential sizing calculators.

## When to Use This Skill

- Author or edit OHQS v1 bilingual JSON scope forms (`*.ohqs.json`), 5-module trade packs (`scope_items`, `site_measurements`, `exclusions`, `photos`, `material_system_variants`), or municipal `.gov` permit overlays.
- Implement RFC 0001 whole-word conditional branching (`when.question` + `when.any_of`) across English and Spanish user answers.
- Add CI validation for OHQS files using `instabids/ohqs-validate-action@v1` or offline validators in TypeScript, Python, Go, Swift, Rust, PHP, C#, Java, Ruby, Dart, or Kotlin.
- Embed keyless, cookie-free residential geometry/sizing calculators (`credit="off"` default) or reference the static shadcn/ui registry JSON at `https://instabids.ai/us/r/registry.json`.

## Core OHQS v1 Invariants

1. **Zero invented dollar prices:** OHQS forms, packs, calculators, and overlays model physical dimensions, engineering sizing, material quantities, and written scope coverage only — never invent or estimate dollar amounts or permit fees.
2. **Strict bilingual parity (`en` and `es`):** Every question `label`, `ask`, choice option, scope item, and exclusion carries non-empty `en` and `es` text.
3. **RFC 0001 question ordering and branching:**
   - `order` integers must be strictly ascending.
   - `answer.unsure_ok` must be `true` on every question so homeowners can answer "Not sure / No estoy seguro".
   - `answer.type` is one of `choice`, `text`, `measurement`, or `yes_no` (`choice` requires 2 to 4 bilingual options; non-choice types omit `options`).
   - `when.question` must reference a strictly earlier question ID and match `when.any_of` phrases on whole-word token boundaries (so `"bleak"` never falsely triggers `"leak"`).
4. **Pre-pick anonymity:** Keep project scope documents separate from contractor identities before a homeowner selects a bidder (`Bid A`, `Bid B`, `Bid C`).
5. **Primary-source municipal permit overlays:** Every `source_urls` entry must use `https://` on an official `.gov`, `.fl.us`, or `flrules.org` host and preserve the verbatim informational disclaimer (`not legal advice`).

## Integration Snippets

### Validate in GitHub Actions

```yaml
- uses: instabids/ohqs-validate-action@v1
  with:
    path: ./scopes/roof-replacement.json
```

### Static shadcn/ui Registry Manifests

Inspect or load component manifests directly over HTTPS JSON:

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

- **OHQS v1.8.0 Schema & RFC 0001:** `https://github.com/instabids/open-home-quote-standard`
- **CI Validator Action:** `https://github.com/instabids/ohqs-validate-action`
- **CC BY 4.0 Open Home Datasets:** `https://github.com/instabids/open-home-datasets`
- **Live shadcn/ui Registry:** `https://instabids.ai/us/r/registry.json`
