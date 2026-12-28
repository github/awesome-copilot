---
name: crypto-kline-analyzer
description: Analyze crypto markets from Binance public data — technical indicators (MA, MACD, RSI, Bollinger), candlestick patterns, volume, a -5 to +5 technical score, multi-timeframe comparison, perpetual funding/open interest, an optional candlestick chart, and a simple score backtest. Use when the user asks about a coin's trend, technical setup, entry/exit context, chart, or asks to test a technical signal.
---

# Crypto Kline Analyzer

Turn a question about a coin into a structured, data-backed technical readout.
Uses Binance public REST endpoints; no API key, account, or server required.

## When to use

Use this skill when the user asks for:

- a technical analysis or trend read on a crypto pair (BTCUSDT, ETHUSDT, SOLUSDT, ...)
- support/resistance context from moving averages, RSI, MACD or Bollinger Bands
- candlestick or volume interpretation
- a K-line chart image
- a multi-timeframe view (e.g. 1d + 4h + 1h)
- perpetual funding rate / open interest context
- a quick backtest of the technical score

## Commands

Run the scripts from this skill's directory (replace `PATH` with the skill folder):

```bash
# Recommended first call for a trend question: 1d + 4h + 1h table
python3 PATH/scripts/multi_timeframe.py --symbol BTCUSDT --timeframes 1d,4h,1h --limit 120

# Detailed single-timeframe report + chart (chart is optional; needs matplotlib)
python3 PATH/scripts/kline_analyzer.py --symbol BTCUSDT --interval 4h --limit 90 --realtime --output ./btc_4h.png

# Add perpetual funding / open interest (may be geo-blocked; report and continue if unavailable)
python3 PATH/scripts/kline_analyzer.py --symbol BTCUSDT --interval 4h --futures

# Several pairs at once
python3 PATH/scripts/batch_analyze.py BTCUSDT ETHUSDT SOLUSDT --interval 1d

# Backtest the technical score (fill at bar close, next-bar close-to-close return, fees per side)
python3 PATH/scripts/backtest.py --symbol BTCUSDT --interval 4h --limit 1000 --fee-bps 10 --enter 2 --exit -1
```

Useful flags:

| Flag | Meaning |
|---|---|
| `--json` | machine-readable output (all scripts) |
| `--lang zh` | Chinese report text (default English) |
| `--no-plot` | skip the chart (default: draw if matplotlib is installed) |
| `--output PATH` | chart output path |

## Suggested workflow

1. For a general "what's the trend / should I look long or short" question, start with
   `multi_timeframe.py` (1d, 4h, 1h). Timeframes often disagree; the timeframe matching the
   user's holding period carries the most weight.
2. Run `kline_analyzer.py` on that timeframe with `--realtime` (a one-time 24h ticker
   snapshot) and a chart output path. If the user mentions perps or funding, add `--futures`.
3. If the user asks whether the signal is reliable, or asks to test it, run `backtest.py`
   and show fees and the rule used.
4. Present the result concisely:
   - timeframe table: interval, close, score (-5..+5), bias
   - key indicators (RSI, MACD, MA20 position, Bollinger) and volume read
   - note whether the latest candle is still forming (`unfinished`)
   - state the caveat when signals conflict
5. Include the disclaimer: research/education only, not investment advice.

## Rules for the agent

- Report only numbers and signals that appear in the tool output. Do not invent price levels
  or support/resistance numbers the script did not compute.
- The score is a heuristic sum of signal directions clamped to [-5, +5]; the "next-candle"
  probabilities are a display mapping (50 ± 8 × score, capped), not a statistical forecast.
  Say so if the user asks how serious the probability is.
- This skill never places orders and never asks for an exchange API key.
- If a request fails with HTTP 451 or a connection error, explain that Binance public endpoints
  are unreachable from that network and mention `BINANCE_BASE_URL` / `BINANCE_FUTURES_BASE_URL`
  (comma-separated base URLs) for pointing at a reachable mirror. Do not fabricate data.
- If the user writes in Chinese, add `--lang zh`. Otherwise keep the default English report.
- `--realtime` fetches one snapshot of the 24h ticker at run time (latest price, 24h change,
  high/low, volume); describe it as a snapshot, not a continuous live feed. Likewise, a
  forming candle's indicators are provisional values from that snapshot.
- Charts need matplotlib; if it is missing the script prints a note and the text report is
  still complete. Do not treat a missing chart as a failure.
- Backtests are simplified close-to-close simulations: a signal computed from bar *i*'s close
  is filled at that same close and earns bar *i+1*'s close-to-close return (no next-open fill,
  no slippage or funding). `--fee-bps` must be a non-negative finite number below 10000 and is
  rejected otherwise. Negative results are valid results; present them honestly.

## Files

- `scripts/kline_analyzer.py` — indicators, patterns, volume, score, report, JSON, chart
- `scripts/multi_timeframe.py` — multi-timeframe table with combined score
- `scripts/batch_analyze.py` — several symbols in one run
- `scripts/backtest.py` — simple close-to-close score backtest with per-side fees
- Standard library only; optional matplotlib for charts.

Source: https://github.com/Qiu-LingYan/crypto-kline-analyzer
