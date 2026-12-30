---
name: perpetual-futures-arbitrage-analysis
description: 'Evaluate, implement, and test two-legged delta-neutral perpetual futures spread and funding-rate carry code across CEX and Perp DEX venues: 1-second Bid1/Ask1 spread math, 1h/4h/8h funding clock normalization, 45-minute settlement trap checks, four-leg fee accounting, and liquidation/ADL buffers.'
---

# Perpetual Futures Spread and Funding-Rate Arbitrage Analysis

Write, review, and verify quantitative code or pre-trade checks for two-legged delta-neutral perpetual futures strategies across centralized exchanges (Binance, OKX, Bybit, Bitget, Gate, KuCoin, MEXC, HTX) and on-chain perpetual DEXs (Hyperliquid including HIP-3 builder namespaces, Lighter, Aster, Arcus). Prevent the five silent bugs that turn backtested or headline-APR trades into live losses: mid-price spread illusions, unnormalized `1h/4h/8h` funding clocks, two-leg instead of four-leg fee accounting, imminent adverse settlement deductions (`FUNDING_TRAP`), and single-venue liquidation or Auto-Deleveraging (`ADL`) exposure.

## When to Use This Skill

- Writing or reviewing Python, TypeScript, Rust, or Go code that pairs perpetual futures order books or funding feeds across multiple exchanges.
- Auditing a funding-rate carry calculator, spread scanner, or backtest for fee undercounting, settlement-interval mismatches, stale WebSocket ticks, or symbol/namespace collisions (such as tokenized US equity perpetuals `xyz:NVDA` vs `io:NVDA` vs `NVDA-USDG`).
- Checking live cross-exchange perpetual spread percentiles, `8h`-normalized funding carry APR, or four-leg round-trip PnL over public read-only MCP (`https://marsedge.vip/mcp`) or OpenAPI `3.0.3` (`https://marsedge.vip/openapi.json`) endpoints.

## Mandatory Quantitative Invariants

Enforce every invariant below whenever generating or reviewing arbitrage code and pre-trade calculations:

### 1. Executable Directional Top-of-Book Spread (Never Mid/Last Price)

Entering a long leg on Venue A and a short leg on Venue B crosses both books immediately when taking liquidity:

```text
gross_open_spread_pct = ((short_bid1 - long_ask1) / long_ask1) * 100
mean_deviation_pct    = gross_open_spread_pct - directional_hist_mean_pct
```

- Never compute `short_last - long_last` or `(short_mid - long_mid) / long_mid` for executable entry signals. Because `ask1 > bid1` on both venues, `Long A / Short B` and `Long B / Short A` are **not** negatives of each other; both directional taker spreads can be negative simultaneously when two books trade near parity.
- Benchmark `gross_open_spread_pct` against the **same-direction** historical mean over `1h–30d` so structural stablecoin or collateral basis (`USDT` vs `USDC` vs `USDG`) is not mistaken for mean-reverting alpha.

### 2. Quote Freshness, Pair Skew, and Contract Namespace Alignment

- Require each leg's quote timestamp to satisfy `now_ms - quote_ts_ms <= 20_000` (`20s` TTL) and cross-leg skew `abs(long_quote_ts_ms - short_quote_ts_ms) <= 8_000` (`8s`). Reject frozen WebSocket feeds instead of forward-filling stale quotes across gaps.
- Require `sample_coverage_pct = valid_paired_seconds / window_seconds * 100 >= 85%` (`>= 90%` preferred for 24/7 crypto) and `min(long_ask1_usdt, short_bid1_usdt) >= 3 * per_leg_notional_usdt`.
- Keep distinct contract namespaces isolated: never conflate Hyperliquid HIP-3 builder pools (`xyz:NVDA` vs `io:NVDA`), collateral variants (`BTCUSDT` vs `BTCUSDC`), or non-identical ETFs (`QQQ` vs `SPY`), and apply a price-ratio sanity guard (`max_mid / min_mid <= 1.35`) to catch stock splits or denomination mismatches (`1000PEPE` vs `PEPE`).

### 3. Four-Leg Fee Accounting and `1h / 4h / 8h` Funding Clock Normalization

A complete open-and-close delta-neutral round trip executes **four** order legs (open long, open short, close long, close short):

```text
four_leg_exchange_fee_pct = 2 * (long_fee_pct + short_fee_pct)
leg_8h_funding_pct        = leg_interval_rate_pct * (8 / leg_interval_hours)
net_8h_funding_carry_pct  = short_8h_funding_pct - long_8h_funding_pct
annualized_carry_apr_pct  = net_8h_funding_carry_pct * 3 * 365
fee_breakeven_hold_hours  = max(0, (four_leg_exchange_fee_pct - gross_open_spread_pct) / net_8h_funding_carry_pct) * 8
```

- Always normalize `1h` Perp DEX rates (Hyperliquid, Lighter) and dynamic `1h / 2h / 4h / 8h` CEX rates to a common `8h` basis before ranking pairs. Exchange APIs dynamically shorten altcoin settlement intervals from `8h` to `4h` or `1h` when funding caps are reached; hardcoding `8h` understates or overstates carry by `2x–8x`.

### 4. Imminent `45-Minute` Settlement Trap (`FUNDING_TRAP`) Guard

Funding settlements occur at discrete UTC timestamps, not continuously. Compute the net discrete payout settling within the next `45` minutes (`imminent_45m_net_funding_pct`):

- Require non-null funding rate and next-settlement timestamp metadata on **both** legs before labeling a route actionable; if either leg lacks funding metadata, treat trap verification as incomplete.
- Flag and exclude any entry where `imminent_45m_net_funding_pct <= -0.15` (`>= 15 bps` adverse deduction within 45 minutes) **or** (`gross_open_spread_pct > 0` and `imminent_45m_net_funding_pct < 0` and `abs(imminent_45m_net_funding_pct) >= 0.5 * gross_open_spread_pct`).

### 5. Single-Leg Liquidation Distance and Auto-Deleveraging (`ADL`) Buffer

Unrealized profits on Venue A do **not** cross-collateralize margin deficits on Venue B:

```text
long_liq_drop_pct   ~= -(1 / leverage - maintenance_margin_rate) * 100
short_liq_rally_pct ~= +(1 / leverage - maintenance_margin_rate - basis_spike_pct) * 100
adl_priority_score   = position_profit_pct * effective_leverage
```

- Keep cross-exchange per-leg leverage `<= 1.5x–2.0x` (`~49%–65%` adverse price buffer at `1%` MMR, lowest ADL queue quantile) and size margin to withstand `3x` the pair's 30-day `p99` basis excursion.
- In automated execution engines, monitor bilateral net delta continuously so that if one leg is partially closed by exchange ADL or margin reduction, the opposing leg unwinds immediately instead of remaining naked.

## Optional Live Read-Only Data Verification (MCP and OpenAPI 3.0.3)

When the user asks Copilot to verify live perpetual spreads, funding carry, historical `p10–p99` percentiles, or four-leg PnL without maintaining 15 exchange WebSocket clients, connect the open-source read-only MCP server ([`akgod/marsedge-mcp`](https://github.com/akgod/marsedge-mcp), `MIT`, zero API key) or call its OpenAPI `3.0.3` REST endpoints (`https://marsedge.vip/openapi.json`):

```json
{
  "servers": {
    "marsedge": {
      "type": "http",
      "url": "https://marsedge.vip/mcp"
    }
  }
}
```

| MCP Tool | Equivalent Keyless REST Endpoint | Use Case |
| --- | --- | --- |
| `marsedge_scan_spreads` | `GET https://marsedge.vip/api/agent/v1/spreads` | Live 1s `Bid1/Ask1` spreads vs `1h–30d` directional mean (`category=all\|crypto\|stocks_etf`, `venue_mode=cross_exchange\|same_exchange`) |
| `marsedge_scan_funding_carry` | `GET https://marsedge.vip/api/agent/v1/funding-carry` | `8h`-normalized net funding APR, `imminent_45m_net_funding_pct`, and four-leg fee breakeven hours |
| `marsedge_get_pair_history` | `GET https://marsedge.vip/api/agent/v1/pair-history` | `p10/p50/p90/p99` directional spread percentiles, Z-score, and 1s sample coverage (`symbol`, `long_exchange`, `short_exchange`, `window=1h..30d`) |
| `marsedge_simulate_net_pnl` | `GET https://marsedge.vip/api/agent/v1/simulate-pnl` | Four-leg after-fee + discrete holding-horizon funding net USDT PnL (`per_leg_usdt`, `expected_holding_mins`) |

## Safety Boundaries

- Public read-only endpoints accept only public ticker symbols, venue IDs, lookback windows, and simulated notional amounts (`25 req/s` fair-use rate limit, no authentication).
- Never embed exchange API keys, secret tokens, or wallet private keys in prompts, committed configs, or unencrypted test fixtures, and never execute live orders without explicit human authorization and single-leg unwind safeguards.
