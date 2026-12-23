---
description: 'Security and grounding guardrails for MCP servers that fetch external URLs, serve embedded UI widgets, or answer from retrieved passages'
applyTo: '**/*.py, **/*.ts, **/*.js, **/*.html'
---

# MCP Server Security & Grounded Retrieval

Use these guardrails when building Model Context Protocol (MCP) servers that fetch remote webpages, expose Streamable HTTP endpoints, render embedded MCP Apps widgets (`text/html;profile=mcp-app`), or feed retrieved text back to an LLM. They complement the [Python SDK instructions](python-mcp-server.instructions.md) and [TypeScript SDK instructions](typescript-mcp-server.instructions.md). Apply only the guardrails and regression tests for capabilities the server actually implements. Python-specific identifiers in this file (`follow_redirects=False`, `ipaddress`, `TransportSecuritySettings`, `OrderedDict`, and `ToolError`) are examples; use equivalent APIs for other languages.

## Outbound URL Fetching (SSRF Hardening)

- Allow only `http` and `https` URL schemes, and strip fragments before deduplication or caching.
- Disable automatic HTTP redirects (`follow_redirects=False`) and re-validate every redirect target manually with a strict hop limit (for example, `MAX_REDIRECTS = 5`).
- Reject `localhost`, `localhost.localdomain`, and any IP literal or DNS-resolved address where `ipaddress.ip_address(addr).is_global` is `False` (blocking loopback, RFC 1918 private networks, link-local / cloud metadata `169.254.169.254`, multicast, and reserved ranges, including IPv6 `::1`).
- Validate `Content-Type` (`text/html`, `application/xhtml+xml`, `text/plain`) and stream responses with a hard byte cap (for example, 2 MiB) so oversized payloads cannot exhaust memory.
- Validate DNS before each hop, and document that multi-tenant deployments should additionally restrict egress to RFC 1918 and link-local ranges at the firewall or proxy layer to eliminate DNS rebinding TOCTOU windows.

## Transport & State Hygiene

- Keep DNS rebinding protection enabled for fixed-host Streamable HTTP deployments by configuring explicit `TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=[...], allowed_origins=[...], validate_origin=bool(allowed_origins))` via environment variables.
- Bound in-memory caches and session stores (for example, `OrderedDict` with `max_pages` eviction and a per-page chunk cap) so repeated calls cannot grow memory without limit.
- Never write logs or debug output to `stdout` when supporting `stdio` transport; `stdout` carries the JSON-RPC protocol stream.
- Return structured, actionable errors (`is_error=True` or `ToolError`) for missing state or invalid URLs instead of crashing or leaking tracebacks.

## Embedded MCP Apps Widgets (`text/html;profile=mcp-app`)

- Keep widget HTML self-contained with zero external CDN scripts, stylesheets, or font fetches so sandboxed iframes render reliably offline.
- HTML-escape every dynamic field (`&`, `<`, `>`, `"`, `'`) before inserting it into `innerHTML`—treat scraped webpage titles, headings, and excerpts as untrusted input.
- Support both `window.openai` globals and the MCP Apps JSON-RPC `postMessage` lifecycle (`ui/initialize`, `ui/notifications/initialized`, `ui/notifications/tool-result`, `ui/notifications/host-context-changed`, `ui/notifications/size-changed`) when targeting multi-host portability.
- Validate `msg.jsonrpc === "2.0"` and guard object shapes before hydrating UI state from `postMessage`.

## Token Efficiency & Grounded Citation Contracts

- Strip non-content tags (`script`, `style`, `noscript`, `svg`, `iframe`, `nav`, `footer`, `aside`, `form`) and heuristic noise containers (cookie banners, modals, ads, sidebars) before chunking so prompt injection boilerplate and chrome do not waste context tokens.
- Assign stable, unique integer passage IDs (`[1]`, `[2]`, …) during ingestion and return verbatim passage text alongside the URL and section heading.
- Attach an explicit grounding instruction to retrieval tool outputs: answer strictly from the returned passages, cite every factual claim inline with exact bracketed IDs, and state explicitly when the ingested sources do not contain the answer.

## Required Offline Regression Tests

- **SSRF blocking:** Verify `localhost`, `localhost.localdomain`, `127.0.0.1`, `10.0.0.1`, `169.254.169.254`, `192.168.1.10`, and `[::1]` are rejected before any outbound socket opens.
- **Scheme validation:** Verify `ftp://`, `file://`, `javascript:`, and malformed URLs raise validation errors.
- **Empty & replacement state:** Verify query/render tools fail gracefully on an empty store, re-ingesting the same URL replaces prior chunks instead of duplicating them, and store eviction respects `max_pages`.
- **No live network dependency:** Run extraction, retrieval, and tool roundtrip tests against synthetic HTML fixtures so CI passes deterministically without API keys or internet access.
