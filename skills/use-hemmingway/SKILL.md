---
name: use-hemmingway
description: Guides setup and usage of Hemmingway open-source tools and OpenAI-compatible APIs for prose editing, offline AI-cliché scanning, and SSE latency benchmarking. Use when integrating Hemmingway Cloud (`qwen4-35b`), Hemmingway Writing (`hemmingway-1.5` / `hemmingway-1`), `hemmingway-mcp-server`, or `hemmingway-bench` in Copilot workflows.
metadata:
  author: Hemmingway AI
  version: "1.0"
compatibility: Requires Node.js >=18 for local stdio MCP or SSE benchmarking, and an API key or OAuth sign-in for hosted inference endpoints.
---

# Use Hemmingway Tools & APIs

This skill provides neutral setup and integration steps for Hemmingway's open-source developer tools and OpenAI-compatible inference/writing endpoints:

1. **Offline AI-cliché and burstiness scanning** (`hemmingway-mcp-server`, MIT, zero network calls).
2. **OpenAI-compatible SSE latency & throughput benchmarking** (`hemmingway-bench`, MIT, works against any local or remote endpoint).
3. **Hosted inference & prose APIs** (`https://cloud.hemmingway.io/v1` and `https://hemmingway.io/v1`, account/API key required).

## 1. Local Offline AI-Cliché Scanning (No API Key Required)

[`hemmingway-mcp-server`](https://github.com/lukeckprobierts/hemmingway-mcp-server) is a zero-dependency Node.js (`>=18`) stdio MCP server. Its `scan_ai_cliches` tool runs locally with zero outbound network requests to flag common AI cliché phrases, em-dash density, and sentence-length burstiness (`coefficientOfVariation`).

Clone a pinned commit and wire it over stdio:

```bash
git clone https://github.com/lukeckprobierts/hemmingway-mcp-server.git ~/.local/share/hemmingway-mcp-server && \
  git -C ~/.local/share/hemmingway-mcp-server checkout --detach 6cbfdaca6146ee37878295ea8b0a26e8023a3519 && \
  node ~/.local/share/hemmingway-mcp-server/bin/hemmingway-mcp.mjs
```

Example MCP client `stdio` configuration (keyless for `scan_ai_cliches`):

```json
{
  "mcpServers": {
    "hemmingway": {
      "command": "node",
      "args": ["/absolute/path/to/hemmingway-mcp-server/bin/hemmingway-mcp.mjs"]
    }
  }
}
```

## 2. Benchmarking OpenAI-Compatible SSE Endpoints

[`hemmingway-bench`](https://github.com/lukeckprobierts/hemmingway-bench) is a zero-dependency Node.js CLI and library for measuring Time to First Token (TTFT), inter-token latency (ITL), end-to-end latency, and streaming tok/s (p50/p95/min/max) against any OpenAI-compatible `/v1/chat/completions` SSE endpoint (vLLM, SGLang, llama.cpp, Ollama, or hosted APIs). Clone a pinned commit (`v1.0.1`) before running:

```bash
git clone https://github.com/lukeckprobierts/hemmingway-bench.git ~/.local/share/hemmingway-bench && \
  git -C ~/.local/share/hemmingway-bench checkout --detach 84bd5b1acc2a3164ab1b20debecf453b6100765d && \
  node ~/.local/share/hemmingway-bench/bin/hemmingway-bench.mjs \
    --base-url http://localhost:8000/v1 \
    --model my-local-model \
    --runs 5 --warmup 1 --json
```

For CI regression gates, [`hemmingway-bench-action`](https://github.com/lukeckprobierts/hemmingway-bench-action) wraps this check for GitHub Actions workflows. API-key environment resolution in `hemmingway-bench` is host-scoped so local or third-party endpoints never receive unrelated provider keys.

## 3. Hosted Endpoints (Account / API Key or OAuth Required)

Use the standard OpenAI SDK or official lightweight clients ([`hemmingway-ai-sdk`](https://github.com/lukeckprobierts/hemmingway-ai-sdk) for TypeScript / Vercel AI SDK, [`hemmingway-python`](https://github.com/lukeckprobierts/hemmingway-python) for Python) when connecting to hosted models:

| Endpoint | Model IDs | Context / Max Output | Published Pricing (USD per 1M tokens) |
| --- | --- | --- | --- |
| `https://cloud.hemmingway.io/v1` | `qwen4-35b` | `1,048,576` / `65,536` | `$0.30` input · `$0.06` cached · `$1.00` output |
| `https://hemmingway.io/v1` | `hemmingway-1.5`, `hemmingway-1` | `262,144` / `32,768` | `$0.72` input · `$0.072` cached · `$2.70` output |

For clients supporting Streamable HTTP + OAuth MCP, the hosted connector is `https://hemmingway.io/api/mcp` (requires OAuth sign-in before initialization).

## Requirements & Limitations

- Local `scan_ai_cliches` and `hemmingway-bench` against self-hosted endpoints require only Node.js `>=18` and make no calls to Hemmingway servers.
- Hosted calls (`fast_complete`, `draft_human_prose`, or direct `/v1/chat/completions`) send prompt text over HTTPS to Hemmingway APIs and draw from prepaid credits or plan quota; do not pass secrets or internal credentials in prompts.
- Read API keys from environment variables (`HEMMINGWAY_API_KEY`) rather than committing them to config files.
