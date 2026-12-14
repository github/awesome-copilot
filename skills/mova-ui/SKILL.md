---
name: mova-ui
description: Build, integrate, and audit Mova UI components and micro-interactions. Use for single component URLs or visual references, whole-app UI polish across small interactive controls (sidebar, menus, tabs, selects, toggles, accordions, dialogs, loaders, tooltips, theme), React integration, Mova contributions, and read-only motion reviews.
license: MIT; see LICENSE
metadata:
  version: "2.2.0"
---

# Mova UI

Turn a component link, visual reference, or whole-app UI polish request into working, restrained motion. Inspect the project yourself so the user never has to paste source or remember CLI commands. Keep review and discovery strictly read-only; implement only when requested.

## Choose the mode

- **Single component or reference**: Given a Mova URL, screenshot, or one named control, inspect that reference and integrate it cleanly without touching unrelated screens.
- **Whole-app or multi-component polish**: Given a broad request ("optimize my app UI with Mova UI", "polish interactive controls"), run the full-app loop below so small controls (`components/ui/*`, sidebars, menus, tabs, selects, toggles, accordions, dialogs, loaders, theme) are never skipped in favor of hero sections.
- **Review / discovery only**: Stay read-only; run the static helper and report findings without editing files or installing packages.
- **Mova library contribution**: Follow the owning library's contribution rules with reusable public source, registration, and preview.

## Whole-app polish loop

1. **Inventory first**: Run `node <installed-skill>/scripts/audit.mjs <project-path>` and verify `coverage.filesRead > 0`. Read both `opportunities` (6 component buckets) and `findings` (motion smells).
2. **Use vetted defaults & motion signatures**: Read [references/shortlist.json](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/shortlist.json) before searching [catalog.json](https://mova-ui.com/skills/mova-ui/catalog.json). When `@mova-ui/react` is not installed—or for `adapted-onto-primitive` slots—implement each slot's `motionSignature` directly with the project's installed motion runtime (`framer-motion` / `motion/react`) or CSS tokens. Plain hover colors, `accent-*`, chevron-only rotation, or leaving raw desktop `<select>` / `<input type="checkbox">` / bare `classList.toggle('dark')` unstyled do not count as upgraded.
3. **Classify track and enforce restraint**:
   - **Track A (console / workspace / dashboard)**: Calm utility. Preserve keyboard, form, and Portal semantics while grafting Mova motion (`adapted-onto-primitive`). Avoid decorative glow/magnetic/gooey/glass effects, full-page stagger, table bounce, or optimistic UI on destructive, billing, or publish actions.
   - **Track B (marketing / landing / creative tool)**: Expressive hero/CTA and showcase transitions are welcome; keep serious forms clean.
   - **Non-React stacks**: Never add React; apply timing and reduced-motion rules from [references/motion.md](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/motion.md) and [assets/motion.css](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/assets/motion.css).
4. **Inspect hidden states & shared primitives**: Upgrade shared `components/ui/*` primitives once, then trace live routes to catch context menus, collapsed panels, dropdowns, modals, and error/busy states that static scans miss.
5. **Account for every bucket**: End with a disposition ledger covering every detected slot (grouped by the 6 buckets): `upgraded`, `adapted-onto-primitive`, `intentionally-kept (<reason>)`, or `unverified (<reason>)`. Leaving a detected slot unaddressed without a real restraint reason is incomplete.

## Single-component integration

1. Inspect the component preview, displayed code, setup, and dependencies; read [references/selection.md](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/selection.md) for verified CLI vs public-source lookup. Never invent commands or exports.
2. Adapt content, colors, spacing, and state ownership to the project. Preserve accessibility, focus handling, and licenses. Avoid unrelated upgrades or deployment.

## Verify

Run project type/build/test checks and exercise interactions on desktop and mobile: rapid repeated clicks (interruptibility), keyboard Tab/Arrow/Escape and focus return, Portal/backdrop coverage, light and dark themes, overflow, console errors, and `prefers-reduced-motion: reduce` (using `transition: none` / `animation: none` or `useReducedMotion`, not `0.01ms` hacks, while keeping state changes). See [references/verification.md](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/verification.md). State which checks ran and which remain unverified.

## Supporting files (load on demand)

- [references/shortlist.json](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/shortlist.json): offline vetted defaults, `motionSignature` recipes, integration modes, and Track A/B guardrails for 12 high-leverage control slots.
- [catalog.json](https://mova-ui.com/skills/mova-ui/catalog.json): online metadata from the pinned public release (complete offline archive at [mova-ui.com/skills/mova-ui.tar.gz](https://mova-ui.com/skills/mova-ui.tar.gz)).
- [references/selection.md](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/selection.md), [references/motion.md](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/motion.md), [assets/motion.css](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/assets/motion.css), [references/review.md](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/review.md), [scripts/audit.mjs](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/scripts/audit.mjs), and [references/verification.md](https://github.com/Undertone0809/mova-ui/blob/main/skills/mova-ui/references/verification.md).
