#!/usr/bin/env python3
"""Multi-timeframe view: python3 multi_timeframe.py --symbol BTCUSDT --timeframes 1d,4h,1h"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kline_analyzer import (  # noqa: E402
    VALID_INTERVALS, analyze_stock, clamp, format_futures_summary, sanitize_terminal,
)


def format_vs_ma20(close, ma20, zh=False):
    if ma20 is None:
        return "N/A"
    if close > ma20:
        return "上方" if zh else "above"
    if close < ma20:
        return "下方" if zh else "below"
    return "持平" if zh else "at"


def format_candle_status(analysis, zh=False):
    if analysis.get("unfinished"):
        return "未收盘" if zh else "unfinished"
    return "已收盘" if zh else "closed"


def main():
    p = argparse.ArgumentParser(description="Compare a symbol across multiple timeframes")
    p.add_argument("--symbol", default="BTCUSDT", help="Trading pair (default BTCUSDT)")
    p.add_argument("--timeframes", default="1d,4h,1h", help="Comma-separated intervals (default 1d,4h,1h)")
    p.add_argument("--limit", type=int, default=120, help="Candles per timeframe (default 120)")
    p.add_argument("--futures", action="store_true", help="Include funding / open interest")
    p.add_argument("--json", action="store_true", help="Print JSON")
    p.add_argument("--lang", choices=["en", "zh"], default="en", help="Report language (default en)")
    args = p.parse_args()

    frames = [f.strip() for f in args.timeframes.split(",") if f.strip()]
    bad = [f for f in frames if f not in VALID_INTERVALS]
    if bad:
        print(f"Invalid intervals: {sanitize_terminal(','.join(bad))}", file=sys.stderr)
        sys.exit(1)

    results, failed = [], []
    for iv in frames:
        try:
            results.append(analyze_stock(args.symbol, iv, args.limit, futures=args.futures))
        except Exception as e:
            failed.append(iv)
            print(f"FAILED {iv}: {sanitize_terminal(e)}", file=sys.stderr)
    if not results:
        sys.exit(1)
    if failed:
        print(f"Partial result: {len(results)} ok / {len(failed)} failed ({','.join(failed)})",
              file=sys.stderr)

    combined = round(sum(a["score"] for a in results) / len(results))
    combined = int(clamp(combined, -5, 5))
    lean_en = "bullish lean" if combined >= 1 else "bearish lean" if combined <= -1 else "no clear lean"
    lean_zh = "偏多" if combined >= 1 else "偏空" if combined <= -1 else "方向不明"

    if args.json:
        payload = {
            "symbol": sanitize_terminal(args.symbol.upper()),
            "combined_score": combined,
            "timeframes": results,
            "disclaimer": results[0].get("disclaimer"),
            "disclaimer_zh": results[0].get("disclaimer_zh"),
        }
        if failed:
            payload["failed_timeframes"] = failed
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        if failed:
            sys.exit(1)
        return

    zh = args.lang == "zh"
    print(f"{sanitize_terminal(args.symbol.upper())} — " + ("多周期技术面" if zh else "multi-timeframe view"))
    print("-" * 78)
    head = "周期   收盘价       RSI    相对MA20  评分   倾向  K线状态"
    if not zh:
        head = "TF     Close        RSI    vs MA20   Score  Bias       Candle"
    print(head)
    for a in results:
        ind = a["indicators"]
        pred = a["prediction"]
        rsi = f"{ind['rsi14']:.1f}" if ind["rsi14"] is not None else "N/A"
        vs20 = format_vs_ma20(ind["close"], ind["ma20"], zh=zh)
        bias = pred["bias_zh"] if zh else pred["bias"]
        status = format_candle_status(a, zh=zh)
        print(f"{a['interval']:<5}  {ind['close']:<11,.6g}  {rsi:<5}  {vs20:<8}  "
              f"{a['score']:+d}/5   {bias:<10} {status}")

    if any(a.get("unfinished") for a in results):
        print("注意：标记为未收盘的周期使用进行中 K 线，其评分是临时数据。"
              if zh else "Note: timeframes marked unfinished use a forming candle; their scores are provisional.")
    if args.futures:
        print("\n合约数据：" if zh else "\nFutures context:")
        for a in results:
            summary = format_futures_summary(a.get("futures"), args.lang)
            if not summary:
                summary = "不可用" if zh else "unavailable"
            print(f"  {a['interval']}: {summary}")

    if zh:
        print(f"\n综合评分: {combined:+d}/5 （{lean_zh}）")
    else:
        print(f"\nCombined score: {combined:+d}/5 ({lean_en})")
    conflicts = [a["interval"] for a in results if a["score"] >= 1] and \
                [a["interval"] for a in results if a["score"] <= -1]
    if conflicts:
        print("Timeframes disagree — read the timeframe that matches your holding period."
              if not zh else "多周期信号不一致——以持仓周期对应的级别为主。")
    print("Disclaimer: heuristic technical readout for research/education only; not investment advice."
          if not zh else "免责声明：仅为程序化技术读数，仅供学习研究，不构成投资建议。")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
