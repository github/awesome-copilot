---
name: seo-aeo-audit
description: Audit any web codebase or public URL for technical SEO crawl blockers, canonical conflicts, structured data gaps, internal linking issues, and AI Search (AEO) citation readiness including robots.txt bot policies and /llms.txt. Self-contained and works without external services or accounts.
---

# Technical SEO & AI Search (AEO) Site Audit

Run an evidence-based technical SEO and Answer Engine Optimization (AEO) audit on a web repository or public site. Every finding must cite the exact file, route, or HTTP header inspected.

## When to Use
- Auditing a Next.js, Astro, Remix, SvelteKit, Nuxt, or static web app before launch or migration.
- Checking why pages are not being indexed by Google, Bing, or AI retrieval bots (`OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`).
- Reviewing `robots.txt`, `sitemap.xml`, `/llms.txt`, canonical tags, JSON-LD schema, and Core Web Vitals bottlenecks.

## Audit Workflow

### 1. Crawlability & Indexing Blockers (P0)
- Inspect `robots.txt` rules: verify indexable routes are not disallowed and check explicit allow/block rules for search and AI retrieval crawlers.
- Inspect `sitemap.xml`: verify valid XML, HTTP 200, canonical host consistency (no mixed `www`/apex or trailing-slash duplicates), and zero `noindex` or 404 URLs.
- Verify canonical links (`<link rel="canonical">`) are self-referencing on indexable routes and never point to redirect chains or staging hosts.
- Check for accidental `noindex` meta tags or `X-Robots-Tag: noindex` headers leaked from preview environments.

### 2. SSR, On-Page Semantics & Internal Linking (P1)
- Confirm primary headline, copy, and key comparison tables render in initial HTML rather than behind client-only loading spinners.
- Check one unique `<h1>` per page, clean `<h2>`/`<h3>` hierarchy, unique `<title>` (50-60 chars), and factual `<meta name="description">` (130-155 chars).
- Flag orphan routes not linked from navigation, footer, or parent hub pages.

### 3. AI Search (AEO) & Structured Data Readiness (P1)
- Verify `/llms.txt` follows the concise Markdown directory spec with canonical URLs and plain factual descriptions.
- Validate JSON-LD (`Organization`, `SoftwareApplication`, `Article`, `FAQPage`, `HowTo`) against visible page content—flag invented ratings, missing prices, or mismatched URLs.
- Check that pricing, comparison, and technical specification pages expose direct factual tables rather than vague marketing slogans.

### 4. Performance & Third-Party Overhead (P2)
- Flag render-blocking scripts, images missing explicit `width`/`height` (CLS), and analytics/session-replay loaders that initialize before user interaction on marketing routes.

## Output Format
Group findings into **P0 Blockers**, **P1 High-Leverage Fixes**, and **P2 Performance Polish**, with exact file paths/lines and ready-to-apply diffs. Never fabricate search volume metrics or promise ranking outcomes.
