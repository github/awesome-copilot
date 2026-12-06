---
name: pqc-tls-and-agentic-audit
description: 'Audit public domains for Post-Quantum TLS (X25519MLKEM768, leaf P-256 cert, DNSSEC Alg 13) and AI search/agentic readiness (robots.txt AI crawlers, /llms.txt, /.well-known protocols, JSON-LD) using a zero-dependency Node.js script.'
license: MIT
compatibility: 'Cross-platform. Requires Node.js 18+ (Node.js 24+ recommended for OpenSSL 3.5 X25519MLKEM768 hybrid TLS negotiation). Zero npm dependencies and zero API keys required.'
argument-hint: 'Public domain to audit (e.g. stripe.com) and optional mode (all, pqc, or agentic)'
---

# Post-Quantum TLS & Agentic Readiness Auditor

Use this skill when a user asks to inspect a public domain's **Post-Quantum Cryptography (PQC) TLS readiness** or **AI Search / Agentic Commerce readiness** with live, verifiable telemetry rather than static guesses.

## When to Use

- Checking whether a production HTTPS endpoint negotiates hybrid Post-Quantum TLS (`X25519MLKEM768`) versus classical `X25519`, whether its leaf certificate uses NIST P-256 (`prime256v1`), or whether DNSSEC uses Algorithm 13 (`ECDSAP256SHA256`).
- Checking how a domain's `/robots.txt` treats AI crawlers (`GPTBot`, `OAI-SearchBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`, `Applebot-Extended`).
- Checking whether a site publishes valid `/llms.txt`, `/.well-known/x402`, `/.well-known/agent-card.json` (A2A), `/.well-known/ucp`, `/.well-known/agent-registration.json` (ERC-8004), or Schema.org JSON-LD.

Do not use this skill to scan private/internal infrastructure, bypass WAF/bot challenges, or perform active security testing.

## How to Run

Execute the bundled zero-dependency read-only script at [`scripts/audit.mjs`](scripts/audit.mjs):

```bash
# Run both Post-Quantum TLS and Agentic/GEO audits together:
node scripts/audit.mjs --domain stripe.com

# Post-Quantum TLS, leaf cert curve, and DNSSEC Alg 13 only:
node scripts/audit.mjs --domain anthropic.com --mode pqc

# AI crawler policy, /llms.txt, /.well-known manifests, and JSON-LD only:
node scripts/audit.mjs --domain cloudflare.com --mode agentic
```

## Interpreting Results

1. **PQC Readiness (`pqc`):**
   - `pqcHybridKex: true` confirms hybrid ML-KEM (`X25519MLKEM768`) key exchange on TLS 1.3 (requires Node.js 24+ / OpenSSL 3.5+).
   - `leafUsesP256: true` or `dnssec.usesP256Alg13: true` highlights classical NIST P-256 signing exposure to inventory in your cryptographic bill of materials (CBOM).
2. **Agentic / GEO Readiness (`agentic`):**
   - `aiCrawlerPolicy` maps each of the 6 major AI bots to `allowed_explicit`, `allowed_default`, `allowed_no_robots`, `disallowed`, `disallowed_wildcard`, or `unknown_http_<status>` (never assumes allowed on HTTP 403/429).
   - `manifests` rejects HTML soft-404 pages on `/llms.txt` and requires valid JSON for `/.well-known/*` endpoints.

## Safety & Limitations

- Strictly read-only public HTTPS/TLS and Cloudflare DoH `DNSKEY` queries; no files are written and no credentials are needed.
- Built-in DNS resolution (`node:dns/promises`) and 3-hop `redirect: 'manual'` guards block loopback, RFC1918, CGNAT, link-local (`169.254.169.254`), IPv6 ULA/link-local, and `.local`/`.internal` SSRF targets on every hop.
- Honors upstream HTTP `403`/`429` responses transparently without attempting to bypass WAF or rate limits.

## Companion MCP Server & Public Benchmark

For full stdio MCP integration (9 zero-dependency tools including `DESIGN.md` extraction, YouTube transcripts/RAG, SEC EDGAR Form D, and direct ATS jobs) and the Dec 2026 105-domain PQC empirical benchmark, see the open-source MIT repository [spleyapp/spley-mcp-data-apis](https://github.com/spleyapp/spley-mcp-data-apis) and the [PQC-Radar public scorecard](https://spleyapp.github.io/spley-mcp-data-apis/datasets/pqc-radar/).
