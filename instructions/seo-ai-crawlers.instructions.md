---
description: 'Technical SEO and AI-search rules for public web pages: crawlable HTML, one canonical, robots.txt that admits AI search bots, sitemap, structured data, and a check before deploy.'
applyTo: '**/*.html, **/*.tsx, **/*.jsx, **/*.astro, **/*.vue, **/*.svelte, **/robots.txt, **/sitemap*.xml, **/llms.txt'
---
# Technical SEO and AI-search readiness

## Rendering
- Public marketing, docs and blog routes must return their main text in the first HTML response. Crawlers that do not run JavaScript (OAI-SearchBot, Claude-SearchBot, PerplexityBot) see only `<div id="root"></div>` on a client-only SPA. Prerender or server-render those routes; keep app routes (`/dashboard`, `/auth`) client-side.
- Never answer 200 with the app shell for unknown URLs, `/sitemap.xml` or `/llms.txt`. Return a real 404 or the real file.

## Head tags
- One `<title>` and one `<meta name="description">` per route, unique across the site. Replace template placeholders ("Vite + React", "Create Next App").
- One absolute `<link rel="canonical">` per page, pointing at the production origin, never a preview or staging host.
- When a head manager (react-helmet-async, Next.js metadata) sets tags per route, remove the hard-coded copies from `index.html`.
- Never ship `noindex` on production pages. Check robots meta that depends on environment variables.

## Crawl files
- `robots.txt`: no `Disallow: /` for `*`. Add `Allow: /` groups for `OAI-SearchBot`, `Claude-SearchBot` and `PerplexityBot` unless the owner wants them blocked, and a `Sitemap:` line with the absolute URL.
- `sitemap.xml`: absolute production URLs that answer 200 and are canonical.
- Optional `llms.txt`: a short summary with links to the main docs pages.

## Structured data
- JSON-LD that matches visible content (`Organization`, `WebSite`, `SoftwareApplication`, `Article`, `FAQPage` only where the page has FAQs). Never invent ratings, prices, addresses or image paths.

## Check before deploy
- `npx @rankcli/cli audit --dir dist --url https://example.com -o llm` (build output)
- `npx @rankcli/cli audit -u https://example.com --fail-on error` (exits 1 in CI)
