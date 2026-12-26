---
name: solana-token-safety
description: Check a Solana token before trading or recommending it - mint and freeze authority, holder concentration, a 0-100 safety score (100 = cleanest), DEX liquidity, and whether a ~$100 sell can actually go through. Use when asked about a Solana token's safety, rug risk, or whether it is a honeypot.
---

# Solana Token Safety

Screen a Solana token's on-chain risk signals before you trade it, recommend it, or write code that touches it.

## Setup

This skill calls the Strata Solana Tools MCP server (Streamable HTTP, no API key). Add the server to your MCP client:

```json
{
  "servers": {
    "strata": {
      "type": "http",
      "url": "https://strataagent.pythonanywhere.com/mcp"
    }
  }
}
```

- VS Code / GitHub Copilot: put this in `.vscode/mcp.json` and start the server from the MCP view.
- Copilot CLI: put the same server under `mcpServers` in `~/.copilot/mcp-config.json`.

Without an MCP client, the same safety check is a plain HTTP GET: `https://strataagent.pythonanywhere.com/api/v1/token/<mint>`.

## Workflow

1. Resolve the token: `resolve_solana_token` turns a ticker or name into mint addresses. Ticker and name matches are not unique: if more than one mint comes back, show the candidates and ask the user which one they mean (or ask for the mint address) before running any check, then use that same mint for every later step. If no candidate comes back, stop and ask the user for the mint address - do not guess a mint or fall back to the ticker.
2. Run `check_solana_token_safety` for the 0-100 safety score, mint/freeze authority, Token-2022 extensions, holder concentration and plain-English flags.
3. Run `simulate_solana_sell` to see whether a ~$100 sell routes and how big the gap is against the market price.
4. Run `get_solana_token_market` for price, liquidity and 24h volume.
5. Screening a list? Use `batch_check_solana_tokens` (up to 5 mints per call) instead of five separate calls.

## Reading the result

- The score runs 0-100 (100 = cleanest); read the flags, not just the number.
- An active mint authority means more tokens can be minted. An active freeze authority means holders can be frozen.
- A high top-10 holder share means the supply is concentrated.
- If `simulate_solana_sell` finds no route, call the result inconclusive: it can mean thin liquidity or an unsupported pool rather than a sell restriction. Say which failure the tool reported instead of calling the token a honeypot.
- `authority_changes` lists authority changes since yesterday; `list_risky_tokens` lists the riskiest tokens the API has seen.

## Limitations and cost

- Read-only on-chain data; not financial advice and not a guarantee that a token is safe.
- Free tier: 500 calls per IP per day. Beyond that, 0.01 USDC per call via x402; `premium_token_report` is a paid 0.01 USDC call.
- Before any call that may be metered (after the free tier, or any `premium_token_report`), ask the user for consent and only continue if they agree. If a call returns a payment requirement (x402), stop and report the cost instead of paying.
- Strata maintains this skill and operates the hosted MCP server.
