#!/usr/bin/env python3
"""Simple, honest backtest of the technical score (learning tool, not a profit promise).

Signals are computed from bar i's close, filled at that same close, and earn bar i+1's
close-to-close return, so there is no look-ahead. Fees are charged on every position change.
"""
import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kline_analyzer import (  # noqa: E402
    add_indicators, clamp, compute_signals, fetch_klines, sanitize_terminal, INTERVAL_LABELS,
)

WARMUP = 60


def run_backtest(rows, fee_bps=10.0, enter=2, exit_at=-1):
    """rows: raw Binance kline dicts (open_time/open/high/low/close/volume/...)."""
    try:
        fee_bps = float(fee_bps)
    except (TypeError, ValueError):
        raise ValueError(f"fee_bps must be a number, got {fee_bps!r}")
    if not math.isfinite(fee_bps):
        raise ValueError("fee_bps must be finite")
    if fee_bps < 0:
        raise ValueError("fee_bps must be >= 0 (a rebate is not a fee)")
    if fee_bps >= 10000:
        raise ValueError("fee_bps must be < 10000 (10000 bps = 100%)")
    if enter <= exit_at:
        raise ValueError(
            f"enter threshold ({enter}) must be greater than exit threshold ({exit_at})")
    now_ms = time.time() * 1000
    rows = [dict(r) for r in rows if int(r.get("close_time", 0)) <= now_ms]
    add_indicators(rows)
    n = len(rows)
    if n <= WARMUP + 5:
        raise ValueError(f"Need more than {WARMUP + 5} candles for a meaningful backtest")

    fee = fee_bps / 10000.0
    equity = 1.0
    curve = [equity]
    pos = 0
    trades = []
    entry_idx = entry_price = None
    held = 0
    steps = 0

    for i in range(WARMUP, n - 1):
        sigs = compute_signals(rows, i)
        score = clamp(sum(s["direction"] for s in sigs), -5, 5)
        if score >= enter:
            target = 1
        elif score <= exit_at:
            target = 0
        else:
            target = pos

        if target != pos:
            equity *= 1 - abs(target - pos) * fee
            curve.append(equity)
            if target == 1:
                entry_idx, entry_price = i, rows[i]["close"]
            elif pos == 1 and entry_price:
                trades.append(rows[i]["close"] / entry_price * (1 - fee) ** 2 - 1)
                entry_idx = entry_price = None
        nxt = rows[i + 1]["close"] / rows[i]["close"] - 1
        equity *= 1 + target * nxt
        pos = target
        held += pos
        steps += 1
        curve.append(equity)

    if pos == 1 and entry_price:
        equity *= 1 - fee
        curve.append(equity)
        trades.append(rows[-1]["close"] / entry_price * (1 - fee) ** 2 - 1)

    peak = curve[0]
    max_dd = 0.0
    for v in curve:
        if v > peak:
            peak = v
        dd = v / peak - 1
        if dd < max_dd:
            max_dd = dd

    start_close = rows[WARMUP]["close"]
    end_close = rows[-1]["close"]
    buy_hold = end_close / start_close - 1
    wins = sum(1 for t in trades if t > 0)
    return {
        "bars": n,
        "warmup": WARMUP,
        "fee_bps": fee_bps,
        "enter_score": enter,
        "exit_score": exit_at,
        "strategy_return_pct": round((equity - 1) * 100, 2),
        "buy_hold_return_pct": round(buy_hold * 100, 2),
        "max_drawdown_pct": round(max_dd * 100, 2),
        "trades": len(trades),
        "win_rate_pct": round(wins / len(trades) * 100, 1) if trades else 0.0,
        "avg_trade_pct": round(sum(trades) / len(trades) * 100, 2) if trades else 0.0,
        "exposure_pct": round(held / steps * 100, 1) if steps else 0.0,
        "start": rows[WARMUP]["open_time"],
        "end": rows[-1]["open_time"],
        "disclaimer": ("Simplified educational backtest (close-to-close, no slippage, no funding). "
                       "Past performance does not imply future results; not investment advice."),
        "disclaimer_zh": "免责声明：简化教学回测（收盘成交、未计滑点与资金费率），历史表现不代表未来，不构成投资建议。",
    }


def main():
    p = argparse.ArgumentParser(description="Backtest the technical score on historical Binance candles")
    p.add_argument("--symbol", default="BTCUSDT", help="Trading pair (default BTCUSDT)")
    p.add_argument("--interval", default="4h", help="K-line interval (default 4h)")
    p.add_argument("--limit", type=int, default=1000, help="Candles, max 1000 (default 1000)")
    p.add_argument("--fee-bps", type=float, default=10.0, help="Fee per side in basis points (default 10 = 0.1%%)")
    p.add_argument("--enter", type=int, default=2, help="Go long when score >= this (default 2)")
    p.add_argument("--exit", dest="exit_at", type=int, default=-1, help="Go flat when score <= this (default -1)")
    p.add_argument("--json", action="store_true", help="Print JSON")
    p.add_argument("--lang", choices=["en", "zh"], default="en", help="Report language (default en)")
    args = p.parse_args()

    try:
        rows = fetch_klines(args.symbol, args.interval, args.limit)
        res = run_backtest(rows, args.fee_bps, args.enter, args.exit_at)
    except (RuntimeError, ValueError) as e:
        print(f"Error: {sanitize_terminal(e)}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    zh = args.lang == "zh"
    print(f"{sanitize_terminal(args.symbol.upper())} {INTERVAL_LABELS[args.lang][args.interval]} — "
          + ("技术评分回测" if zh else "score backtest"))
    print("=" * 56)
    print("  " + ("K线数" if zh else "Candles") + f": {res['bars']} "
          + ("（前 60 根预热）" if zh else f"(first {res['warmup']} warm-up)"))
    print("  " + ("规则" if zh else "Rules") + f": "
          + (f"long when score >= {res['enter_score']}, flat when <= {res['exit_score']}"
             if not zh else f"评分 >= {res['enter_score']} 做多，<= {res['exit_score']} 空仓"))
    print("  " + ("手续费" if zh else "Fee") + f": {res['fee_bps']:g} bps "
          + ("每边" if zh else "per side"))
    print()
    print("  " + ("策略收益" if zh else "Strategy return") + f": {res['strategy_return_pct']:+.2f}%")
    print("  " + ("买入持有" if zh else "Buy & hold") + f": {res['buy_hold_return_pct']:+.2f}%")
    print("  " + ("最大回撤" if zh else "Max drawdown") + f": {res['max_drawdown_pct']:.2f}%")
    print("  " + ("交易次数" if zh else "Trades") + f": {res['trades']}  "
          + ("胜率" if zh else "win rate") + f": {res['win_rate_pct']:.1f}%  "
          + ("平均每笔" if zh else "avg trade") + f": {res['avg_trade_pct']:+.2f}%")
    print("  " + ("持仓占比" if zh else "Exposure") + f": {res['exposure_pct']:.1f}%")
    print()
    print("Disclaimer: simplified educational backtest (close-to-close, no slippage, no funding). "
          "Past performance does not imply future results; not investment advice."
          if not zh else "免责声明：简化教学回测（收盘成交、未计滑点与资金费率），历史表现不代表未来，不构成投资建议。")


if __name__ == "__main__":
    main()
