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
- Never ship `noindex` on public pages meant to rank because of an environment check gone wrong (a staging flag left on, a missing env variable). Keep intentional `noindex` on private, admin, account, thank-you and other excluded routes.

## Crawl files
- `robots.txt`: don't add `Disallow: /` for `*` unless the owner wants the whole site blocked, and don't remove one that is there on purpose. To admit AI search crawlers, add groups for `OAI-SearchBot`, `Claude-SearchBot` and `PerplexityBot` that repeat every `Disallow` from the `*` group (a bot-specific group replaces `*` for that bot, so `/admin` would otherwise become crawlable). Add a `Sitemap:` line with the absolute URL.
- `sitemap.xml`: absolute production URLs that answer 200 and are canonical.
- Optional `llms.txt`: a short summary with links to the main docs pages.

## Structured data
- JSON-LD that matches visible content (`Organization`, `WebSite`, `SoftwareApplication`, `Article`, `FAQPage` only where the page has FAQs). Never invent ratings, prices, addresses or image paths.

## Check before deploy
- `npx -y @rankcli/cli@<version> audit --dir dist --url https://example.com -o llm` (build output)
- `npx -y @rankcli/cli@<version> audit -u https://example.com --fail-on error` (exits 1 in CI). In CI, pin the version (or add `@rankcli/cli` to devDependencies) so the run is repeatable and `npx` never prompts.
