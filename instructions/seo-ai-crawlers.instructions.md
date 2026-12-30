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
- `robots.txt`: don't add `Disallow: /` for `*` unless the owner wants the whole site blocked, and don't remove one that is there on purpose. To admit AI search crawlers, add groups for `OAI-SearchBot`, `Claude-SearchBot` and `PerplexityBot` that copy every `Allow` and `Disallow` rule from the `*` group. A bot-specific group replaces `*` for that bot, so a rule you leave out stops applying: drop `Disallow: /admin` and `/admin` becomes crawlable, drop `Allow: /public` under `Disallow: /` and `/public` gets blocked. `Sitemap:` lines are global and stay outside the groups. Add a `Sitemap:` line with the absolute URL.
- `sitemap.xml`: absolute production URLs that answer 200 and are canonical.
- Optional `llms.txt`: a short summary with links to the main docs pages.

## Structured data
- JSON-LD that describes what the page shows. Pick the schema.org types that fit the site (`Organization`, `WebSite`, `Product`, `SoftwareApplication`, `Article`, `LocalBusiness` and so on), and use `FAQPage` only where the page has visible FAQs. Never invent ratings, prices, addresses or image paths.

## Check before deploy
Replace `https://example.com` with the site's production URL (the one canonicals point to), or read it from the project's config or environment.
- `npx -y @rankcli/cli@0.0.76 audit --dir dist --url https://example.com -o llm` (build output; use the project's own output directory, such as `build`, `out` or `.next`, if it isn't `dist`)
- `npx -y @rankcli/cli@0.0.76 audit -u https://example.com --fail-on error` (exits 1 in CI). Keep the version pinned in CI (or add `@rankcli/cli` to devDependencies) so the run is repeatable and `npx` never prompts.
