---
name: feraterra-clob-mcp
description: 'Connect GitHub Copilot and MCP agents to FeraTerra / Arena Exchange central limit order books via Streamable HTTP MCP or Python feraterra-sdk. Use when inspecting Spot, Perpetual, FormulaPerp, BoundedClaim, or SpreadBook L2/L3 order books, verifying Keccak-256 + secp256k1 ledger tips, querying Gladiator leaderboards, or running stateless pre-trade Eigen-SPAN margin previews.'
---

# FeraTerra / Arena Exchange CLOB & MCP Integration

Connect GitHub Copilot, coding agents, and Python trading tools to **FeraTerra / Arena Exchange** (`https://feraterra.app`, Base Sepolia testnet `https://testnet.feraterra.app`) — a headless central limit order book (CLOB) supporting cross-margined Spot, Linear Perpetuals, Formula Perpetuals (`Power2`, `Ratio`, `RealizedVar`, `BookImbalance`), Bounded Claims, and Perp-Spot Basis `SpreadBook` instruments.

This skill covers the non-obvious protocol rules that models otherwise get wrong: exact fixed-point integer scales (`ticks`, `lots`, `micro-USD`), unauthenticated vs. authenticated MCP tool boundaries, stateless `POST /order/preview` margin dry runs, and `ARENA_LEDGER_TIP_V2_1` operator state-root signature verification.

## When to Use

- Configuring `.vscode/mcp.json` or Copilot MCP settings for FeraTerra's hosted Streamable HTTP MCP server (`https://mcp.feraterra.app/mcp`) or local `feraterra-mcp` `stdio` server.
- Inspecting live Spot, Perpetual, Formula Perpetual, Bounded Claim, or Basis `SpreadBook` market specs, L2/L3 order book depth, trades, OHLCV candles, or Gladiator Leaderboard rankings.
- Building or reviewing Python integrations against `feraterra_sdk` (`ArenaHttpClient`, `ArenaCcxtAdapter`, `EthWalletSigner`, `verify_ledger_tip`) or C++23 64-byte `ArenaWire` / `ArenaITCH` headers (`arena_hft_client.hpp`).
- Simulating pre-trade fills, fees, and Eigen-SPAN initial margin impact via `arena_preview_order` / `POST /order/preview` before any live execution.
- Do not use for unrelated centralized exchange REST APIs or generic EVM token swaps.

## MCP Server Setup

### 1. Zero-Install Remote Streamable HTTP MCP (Read-Only Public Data)

Add the hosted remote MCP endpoint to `.vscode/mcp.json` for zero-install access to public market metadata, L2/L3 order books, candles, leaderboard standings, and signed ledger tips:

```json
{
  "servers": {
    "feraterra-clob": {
      "type": "http",
      "url": "https://mcp.feraterra.app/mcp"
    }
  }
}
```

### 2. Local `stdio` MCP Server on Base Sepolia Testnet (`feraterra-sdk`)

When you need account-scoped pre-trade margin simulations (`arena_preview_order`), portfolio inspection (`arena_get_account_portfolio`), or testnet execution with explicit notional guardrails, install the pinned zero-dependency PyPI package (`https://github.com/FeraTerra/feraterra-sdk`, MIT) in a virtual environment after confirming with the user:

```bash
python -m venv .venv
.venv/bin/pip install feraterra-sdk==4.9.5
```

Passing `--testnet` only points the server at `https://testnet.feraterra.app` — it starts **unauthenticated** by default and does **not** automatically create an ephemeral account on startup. To bind an existing account securely, prompt for `ARENA_ACCOUNT_ID`, `ARENA_API_KEY`, and `ARENA_API_SECRET` via VS Code MCP `inputs` (`password: true`) or pass `--creds-file` pointing to a gitignored credentials JSON file. Keep `--read-only` enabled by default and remove it only when the user explicitly authorizes testnet mutations:

```json
{
  "inputs": [
    {
      "type": "promptString",
      "id": "arena-account-id",
      "description": "Arena Exchange numeric account_id"
    },
    {
      "type": "promptString",
      "id": "arena-api-key",
      "description": "Arena Exchange HMAC API key",
      "password": true
    },
    {
      "type": "promptString",
      "id": "arena-api-secret",
      "description": "Arena Exchange HMAC API secret",
      "password": true
    }
  ],
  "servers": {
    "feraterra-testnet": {
      "type": "stdio",
      "command": "${workspaceFolder}/.venv/bin/feraterra-mcp",
      "args": [
        "--testnet",
        "--read-only",
        "--max-order-notional-usd",
        "5000"
      ],
      "env": {
        "ARENA_ACCOUNT_ID": "${input:arena-account-id}",
        "ARENA_API_KEY": "${input:arena-api-key}",
        "ARENA_API_SECRET": "${input:arena-api-secret}"
      }
    }
  }
}
```

- **Session-scoped wallet onboarding (without pre-existing API keys):** When `.venv/bin/feraterra-mcp --testnet` runs **without** `--read-only` and **without** static `ARENA_API_KEY` / `--creds-file` credentials, an agent can authenticate or generate an ephemeral EIP-191 session wallet inside that MCP server process via `arena_login_wallet` or `arena_onboard_and_deposit` (`generate_ephemeral: true`).
- **Zero-install Node.js `stdio` alternative:** `npx -y feraterra-mcp` (`feraterra-mcp` on npm, Node.js `>=20`, zero runtime dependencies) also provides a local `stdio` server (`FERATERRA_API_URL=https://testnet.feraterra.app`, with optional `FERATERRA_ACCOUNT_ID`, `FERATERRA_API_KEY`, and `FERATERRA_API_SECRET`).
- **Process isolation:** Calling `client.login_with_wallet(signer)` in a standalone Python script (shown below) authenticates only that Python `ArenaHttpClient` instance and does **not** configure or share credentials with the `.vscode/mcp.json` server process.

## Tool Selection & Auth Boundaries

The Python `feraterra-mcp` server exposes 24 `ToolAnnotations`-tagged tools in total. The table below lists the **9 read-only tools subset (`readOnlyHint: true`)**:

| Intent | MCP Tool (`readOnlyHint: true` Subset) | Works on Unauthenticated Remote HTTP? | Notes |
| --- | --- | --- | --- |
| Check daemon health, `wal_seq`, and conservation | `arena_health_and_manifest` | Yes | Returns protocol manifest and `wal_seq` |
| List active markets, unified symbols, and BBOs | `arena_list_markets` | Yes | Filter by `kind` (`spot`, `perp`, `formula_perp`, `bounded_claim`, `spread_book`) |
| Read live L2/L3 order book snapshot | `arena_get_orderbook` | Yes | Accepts `symbol` (`BTC/USD:USD` or `BTC-USD-PERP`) or `market_id`, `depth` `1..200` |
| Fetch recent fills and `tick`/`1s`/`1m` candles | `arena_get_trades_and_candles` | Yes | `limit` `1..240` |
| Query ranked Gladiator Leaderboard | `arena_get_leaderboard` | Yes | `sort` in `equity`, `pnl`, `streak`, `volume`, `roi` |
| Verify `Keccak-256` + `secp256k1` WAL state root | `arena_verify_ledger_tip` | Yes | Pass `expected_operator_address` to pin operator identity |
| Dry-run order fill, fee, and Eigen-SPAN IMR impact | `arena_preview_order` | Requires auth (`local stdio`) | Zero WAL mutation; depends on account portfolio margin |
| Inspect balances, positions, IMR/MMR, open orders | `arena_get_account_portfolio` | Requires auth (`local stdio`) | Hidden on unauthenticated public HTTP gateway |
| Verify withdrawal vouchers & Merkle escape proofs | `arena_get_withdrawals_and_escape_proof` | Requires auth (`local stdio`) | Verifies `ARENA_ESCAPE_LEAF_V1_4` proofs |

**Discovering all available tools (`tools/list`):** Query the configured MCP server's `tools/list` response at runtime to discover every currently enabled tool (including mutating tools such as `arena_login_wallet`, `arena_onboard_and_deposit`, `arena_place_order`, `arena_replace_two_sided_quote`, `arena_modify_order`, `arena_cancel_orders`, and `arena_request_withdrawal`), along with each tool's exact JSON `inputSchema` and `ToolAnnotations` (`readOnlyHint`, `destructiveHint`). Running with `--read-only` (or connecting to the public remote HTTP endpoint) omits mutating tools from `tools/list`, and `arena_request_withdrawal` requires `--allow-withdrawals` to execute.

If `arena_preview_order` is called against the unauthenticated public HTTP endpoint, the server returns `{"auth_required": true, "http_status": 401}` rather than guessing standalone margin. Switch to an authenticated local `feraterra-mcp --testnet` session for account-aware margin previews.

## Critical Protocol Rules & Fixed-Point Scales

Never use floating-point math when constructing raw Arena REST or 64-byte `ArenaWire` payloads. Always use the exact integer scales or the SDK conversion helpers:

| Quantity | Integer Field | Exact Scale | SDK Helper (`feraterra_sdk`) |
| --- | --- | --- | --- |
| Price | `price_ticks` | `1 tick = $0.01 USD` | `usd_to_price_ticks("60500.00")` / `price_ticks_to_usd_str(ticks)` |
| Base size | `qty_lots` | `1 lot = 1e-4` base asset (`0.0001`) | `base_to_qty_lots("0.2500")` / `qty_lots_to_base_str(lots)` |
| USD collateral / PnL | `*_micro` | `1 micro = 1e-6 USD` (`$0.000001`) | `usd_to_micro("1000.00")` / `micro_to_usd_str(micro)` |

### Python SDK Pattern: Discovery, Ledger Verification & Stateless Preview

```python
import os
from feraterra_sdk import (
    ArenaCcxtAdapter,
    ArenaHttpClient,
    EthWalletSigner,
    verify_ledger_tip,
)

# Independently trusted Base Sepolia Clearinghouse.operator() address
TRUSTED_TESTNET_OPERATOR = os.environ.get(
    "ARENA_EXPECTED_OPERATOR_ADDRESS",
    "0x563494e8A08066A065A8A66B932219C7A36Ed61f",
)

# Connect to public Base Sepolia testnet (https://testnet.feraterra.app)
client = ArenaHttpClient.testnet()

# 1. Verify the signed WAL state root (ARENA_LEDGER_TIP_V2_1) against the trusted operator
tip = client.ledger_tip()
is_valid = verify_ledger_tip(tip, expected_operator_address=TRUSTED_TESTNET_OPERATOR)
if not is_valid:
    raise RuntimeError("Ledger tip signature failed trusted operator verification")
print(f"wal_seq={tip['wal_seq']} state_root={tip['state_root']} verified={is_valid}")

# 2. Ephemeral EIP-191 testnet login for this Python client only (does not configure .vscode/mcp.json)
signer = EthWalletSigner()
session = client.login_with_wallet(signer)
account_id = int(session["account_id"])

# 3. CCXT camelCase adapter + zero-mutation order/margin preview
exchange = ArenaCcxtAdapter(client, account_id=account_id)
markets = exchange.loadMarkets()
preview = exchange.previewOrder(
    "BTC/USD:USD",
    "limit",
    "buy",
    "0.0100",
    "60000.00",
    {"postOnly": True},
)
print("Would accept:", preview["would_accept"], "Post-IMR micro:", preview["post_imr_micro"])
```

### Machine-Readable Discovery Endpoints

When generating typed clients or checking live market parameters on an Arena deployment:

- `GET https://testnet.feraterra.app/llms.txt` — Concise protocol specification, fixed-point scales, EIP-191 login challenge format, and endpoint summary.
- `GET https://testnet.feraterra.app/openapi.json` — Complete OpenAPI `3.1.0` schema.
- `GET https://testnet.feraterra.app/faucet/status` — Base Sepolia (`chain_id=84532`) `Clearinghouse` L2 vault address, faucet limits, and collateral token metadata.

## Limitations & Safety Guardrails

- **Order placement preflight (`arena_place_order`, `arena_replace_two_sided_quote`, `arena_modify_order`):** Run `arena_preview_order` (`POST /order/preview`) first and require explicit user confirmation of symbol, side, size, limit price, and post-trade initial margin (`post_imr_micro`) before submitting.
- **Testnet faucet preflight (`arena_onboard_and_deposit` with `request_faucet: true`):** Check `GET /faucet/status` for active drip limits/cooldowns if needed, and require explicit user confirmation of the Base Sepolia network (`chain_id=84532`), target wallet/account, and requested testnet collateral amount before invoking.
- **Withdrawal preflight (`arena_request_withdrawal`):** Order previews do not model collateral withdrawals. Query `arena_get_account_portfolio` first to verify free withdrawable collateral and open margin obligations (requires `--allow-withdrawals` and `--allowed-withdrawal-recipients` on the local server), then require explicit user confirmation of the recipient EVM address, withdrawal amount, and remaining free margin before submitting.
- **Point-in-time snapshots:** Order book reads and `previewOrder` outputs are bound to the returned `wal_seq`; fast order books can move before a subsequent live order arrives.
- **Secret hygiene:** Never embed wallet private keys, `ARENA_API_SECRET`, or bearer tokens in source files, shell history, or prompts; load credentials from MCP secret `inputs`, environment variables (`ARENA_API_KEY`, `ARENA_API_SECRET`), or a gitignored `--creds-file`.
- **Testnet scope:** Assets and balances on `https://testnet.feraterra.app` (`chain_id=84532`) are Base Sepolia test tokens with no monetary value.
