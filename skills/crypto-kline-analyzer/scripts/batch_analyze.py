#!/usr/bin/env python3
"""Batch-analyze several Binance pairs: python3 batch_analyze.py BTCUSDT ETHUSDT SOLUSDT"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kline_analyzer import (  # noqa: E402
    INTERVAL_LABELS, analyze_stock, format_futures_summary, sanitize_terminal,
)


def main():
    p = argparse.ArgumentParser(description="Batch crypto K-line analysis (Binance public data)")
    p.add_argument("symbols", nargs="+", help="Trading pairs, e.g. BTCUSDT ETHUSDT SOLUSDT")
    p.add_argument("--interval", default="1d", help="K-line interval (default 1d)")
    p.add_argument("--limit", type=int, default=60, help="Number of candles (default 60)")
    p.add_argument("--realtime", action="store_true", help="Include a one-time snapshot of the 24h ticker")
    p.add_argument("--futures", action="store_true", help="Include funding / open interest")
    p.add_argument("--json", action="store_true", help="Print JSON array")
    p.add_argument("--lang", choices=["en", "zh"], default="en", help="Report language (default en)")
    args = p.parse_args()

    results, failed = [], []
    for sym in args.symbols:
        try:
            a = analyze_stock(sym, args.interval, args.limit, args.realtime, args.futures)
            results.append(a)
            if not args.json:
                pred = a["prediction"]
                rt = a["realtime"]
                close = f"{a['indicators']['close']:,.4g}"
                names = "; ".join(
                    (s["name_zh"] if args.lang == "zh" else s["name"])
                    for s in a["signals"] if s["direction"] != 0) or (
                    "无明显信号" if args.lang == "zh" else "no clear signals")
                bias = pred["bias_zh"] if args.lang == "zh" else pred["bias"]
                advice = a["advice_zh"] if args.lang == "zh" else a["advice"]
                ticker = f"  last {rt['price']:,.4g}" if rt else ""
                print(f"{a['symbol']} [{INTERVAL_LABELS[args.lang][args.interval]}]  "
                      f"close {close}{ticker}  score {a['score']:+d} ({bias})")
                print(f"  signals: {names}")
                print(f"  advice:  {advice}")
                if args.lang == "zh":
                    candle = ("未收盘（指标/评分为进行中数据）" if a.get("unfinished")
                              else "已收盘")
                    print(f"  K线状态: {candle}")
                    if args.futures:
                        summary = format_futures_summary(a.get("futures"), args.lang) or "不可用"
                        print(f"  合约: {summary}")
                else:
                    candle = ("unfinished (indicators/score are provisional)" if a.get("unfinished")
                              else "closed")
                    print(f"  candle: {candle}")
                    if args.futures:
                        summary = format_futures_summary(a.get("futures"), args.lang) or "unavailable"
                        print(f"  futures: {summary}")
                print()
        except Exception as e:  # keep going on per-symbol errors
            failed.append((sym, str(e)))
            print(f"FAILED {sanitize_terminal(sym)}: {sanitize_terminal(e)}", file=sys.stderr)
    if failed:
        print(f"Done: {len(results)} ok / {len(failed)} failed", file=sys.stderr)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif results:
        print("Disclaimer: heuristic technical readout for research/education only; not investment advice."
              if args.lang != "zh" else
              "免责声明：仅为程序化技术读数，仅供学习研究，不构成投资建议。")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
