#!/usr/bin/env python3
"""Crypto Kline Analyzer — Binance spot market analysis for AI agents.

Standard library only (matplotlib is optional, for charts).
"""
import argparse
import json
import math
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

VERSION = "1.1.0"

DEFAULT_SPOT_HOSTS = [
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://data-api.binance.vision",
]
DEFAULT_FUTURES_HOSTS = ["https://fapi.binance.com"]

VALID_INTERVALS = [
    "1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h",
    "6h", "8h", "12h", "1d", "3d", "1w",
]

INTERVAL_LABELS = {
    "en": {
        "1m": "1m", "3m": "3m", "5m": "5m", "15m": "15m", "30m": "30m",
        "1h": "1h", "2h": "2h", "4h": "4h", "6h": "6h", "8h": "8h",
        "12h": "12h", "1d": "1d", "3d": "3d", "1w": "1w",
    },
    "zh": {
        "1m": "1分钟", "3m": "3分钟", "5m": "5分钟", "15m": "15分钟", "30m": "30分钟",
        "1h": "1小时", "2h": "2小时", "4h": "4小时", "6h": "6小时", "8h": "8小时",
        "12h": "12小时", "1d": "日线", "3d": "3日线", "1w": "周线",
    },
}


def _env_hosts(var, defaults):
    raw = os.environ.get(var, "").strip()
    if not raw:
        return list(defaults)
    hosts = [h.strip().rstrip("/") for h in raw.split(",") if h.strip()]
    return hosts or list(defaults)


RETRYABLE_HTTP = {408, 418, 429, 451}
MAX_RETRY_AFTER_SECONDS = 5.0
DEFAULT_RETRY_DELAY_SECONDS = 1.0
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_ERROR_BYTES = 4096

_UNSAFE_TERMINAL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def sanitize_terminal(value, limit=None):
    """Remove control characters and bidi overrides from text shown in a terminal."""
    text = _UNSAFE_TERMINAL_RE.sub(" ", str(value))
    if limit is not None:
        text = text[:limit]
    return text


def _retry_after_seconds(headers):
    if headers is None:
        return None
    try:
        raw = headers.get("Retry-After")
    except AttributeError:
        return None
    if raw is None:
        return None
    raw_text = str(raw).strip()
    try:
        delay = float(raw_text)
    except (TypeError, ValueError):
        try:
            when = parsedate_to_datetime(raw_text)
        except (TypeError, ValueError, IndexError, OverflowError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        delay = (when - datetime.now(timezone.utc)).total_seconds()
    if not math.isfinite(delay) or delay <= 0:
        return None
    return delay


def _read_bounded(resp, limit):
    chunks = []
    remaining = limit + 1
    while remaining > 0:
        chunk = resp.read(min(65536, remaining))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    data = b"".join(chunks)
    if len(data) > limit:
        raise ValueError(f"response body exceeds {limit} bytes")
    return data


def _request_json(hosts, path, params):
    query = urllib.parse.urlencode(params)
    last_err = None
    for idx, host in enumerate(hosts):
        url = f"{host.rstrip('/')}{path}?{query}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": f"crypto-kline-analyzer/{VERSION}",
                "Accept": "application/json",
            },
        )
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    raw = _read_bounded(resp, MAX_RESPONSE_BYTES)
                    return json.loads(raw.decode("utf-8"))
            except urllib.error.HTTPError as e:
                try:
                    raw = _read_bounded(e, MAX_ERROR_BYTES)
                    body = raw.decode("utf-8", "ignore")[:300]
                except Exception:
                    body = ""
                try:
                    msg = json.loads(body).get("msg", body)
                except Exception:
                    msg = body
                msg = sanitize_terminal(msg, 300)
                if 400 <= e.code < 500 and e.code not in RETRYABLE_HTTP:
                    raise RuntimeError(f"Binance API error HTTP {e.code}: {msg}")
                last_err = f"HTTP {e.code}" + (f": {msg}" if msg else "")
                has_next = idx + 1 < len(hosts)
                if e.code in RETRYABLE_HTTP:
                    delay = _retry_after_seconds(e.headers)
                    if delay is not None and delay > MAX_RETRY_AFTER_SECONDS:
                        raise RuntimeError(
                            f"Binance API request failed: {last_err} "
                            f"(Retry-After {delay:g}s exceeds {MAX_RETRY_AFTER_SECONDS:g}s cap; not retrying)"
                        )
                    if has_next:
                        if delay is None and e.code in (418, 429):
                            delay = DEFAULT_RETRY_DELAY_SECONDS
                        if delay:
                            time.sleep(delay)
                        break
                    if e.code in (418, 429) and delay is not None and attempt == 0:
                        time.sleep(delay)
                        continue
                break
            except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
                last_err = sanitize_terminal(e, 300)
                break
    raise RuntimeError(f"Binance API request failed: {last_err}")


def fetch_klines(symbol, interval="1d", limit=60):
    if interval not in VALID_INTERVALS:
        raise ValueError(f"Invalid interval {interval}; choose from: {','.join(VALID_INTERVALS)}")
    limit = max(1, min(1000, int(limit)))
    raw = _request_json(
        _env_hosts("BINANCE_BASE_URL", DEFAULT_SPOT_HOSTS),
        "/api/v3/klines",
        {"symbol": symbol.upper(), "interval": interval, "limit": limit},
    )
    if not isinstance(raw, list):
        raise RuntimeError("Binance API returned an invalid kline payload")
    if not raw:
        raise RuntimeError("Binance API returned no klines")
    if len(raw) > limit:
        raise RuntimeError(
            f"Binance API returned {len(raw)} klines for requested limit {limit}")
    rows = []
    for k in raw:
        if not isinstance(k, (list, tuple)) or len(k) < 9:
            raise RuntimeError("Binance API returned a malformed kline record")
        rows.append({
            "open_time": int(k[0]),
            "open": float(k[1]),
            "high": float(k[2]),
            "low": float(k[3]),
            "close": float(k[4]),
            "volume": float(k[5]),
            "close_time": int(k[6]),
            "quote_volume": float(k[7]),
            "trades": int(k[8]),
        })
    return rows


def fetch_realtime(symbol):
    d = _request_json(
        _env_hosts("BINANCE_BASE_URL", DEFAULT_SPOT_HOSTS),
        "/api/v3/ticker/24hr",
        {"symbol": symbol.upper()},
    )
    return {
        "price": float(d["lastPrice"]),
        "change_pct": float(d["priceChangePercent"]),
        "high": float(d["highPrice"]),
        "low": float(d["lowPrice"]),
        "volume": float(d["volume"]),
        "quote_volume": float(d["quoteVolume"]),
    }


def fetch_futures_context(symbol):
    """Funding rate / mark price / open interest for the USDⓈ-M perpetual, if available."""
    sym = symbol.upper()
    hosts = _env_hosts("BINANCE_FUTURES_BASE_URL", DEFAULT_FUTURES_HOSTS)
    out = {}
    try:
        pi = _request_json(hosts, "/fapi/v1/premiumIndex", {"symbol": sym})
        out["mark_price"] = float(pi.get("markPrice", 0)) or None
        out["index_price"] = float(pi.get("indexPrice", 0)) or None
        out["funding_rate"] = float(pi.get("lastFundingRate", 0))
        nft = pi.get("nextFundingTime")
        if nft:
            out["next_funding_time"] = datetime.fromtimestamp(int(nft) / 1000, tz=timezone.utc).strftime(
                "%Y-%m-%d %H:%M UTC")
    except Exception as e:
        print(f"[futures] premiumIndex unavailable for {sym}: {e}", file=sys.stderr)
    try:
        hist = _request_json(
            hosts,
            "/futures/data/openInterestHist",
            {"symbol": sym, "period": "1h", "limit": 25},
        )
        if hist:
            first = float(hist[0]["sumOpenInterest"])
            last = float(hist[-1]["sumOpenInterest"])
            out["open_interest"] = last
            try:
                span_ms = int(hist[-1]["timestamp"]) - int(hist[0]["timestamp"])
            except (KeyError, TypeError, ValueError):
                span_ms = None
            if first and span_ms is not None and span_ms >= 24 * 3600 * 1000:
                out["open_interest_change_24h_pct"] = (last - first) / first * 100
    except Exception as e:
        print(f"[futures] openInterestHist unavailable for {sym}: {e}", file=sys.stderr)
    return out or None


def _mean(vals):
    return sum(vals) / len(vals) if vals else None


def _stdev(vals):
    """Population standard deviation, matching the standard BOLL(20,2) definition."""
    if not vals:
        return None
    m = _mean(vals)
    return (sum((v - m) ** 2 for v in vals) / len(vals)) ** 0.5


def _ema_series(vals, span):
    alpha = 2 / (span + 1)
    out, e = [], None
    for v in vals:
        e = v if e is None else alpha * v + (1 - alpha) * e
        out.append(e)
    return out


def _rsi_series(closes, period=14):
    """Wilder RSI. Returns list aligned with closes; early entries are None."""
    n = len(closes)
    out = [None] * n
    if n <= period:
        return out
    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        d = closes[i] - closes[i - 1]
        gains[i] = max(d, 0.0)
        losses[i] = max(-d, 0.0)
    avg_gain = sum(gains[1:period + 1]) / period
    avg_loss = sum(losses[1:period + 1]) / period
    for i in range(period, n):
        if i > period:
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            out[i] = 100.0 if avg_gain > 0 else None
        else:
            out[i] = 100 - 100 / (1 + avg_gain / avg_loss)
    return out


def add_indicators(rows):
    closes = [r["close"] for r in rows]
    n = len(rows)
    for name, period in (("ma5", 5), ("ma10", 10), ("ma20", 20), ("ma60", 60)):
        for i, r in enumerate(rows):
            r[name] = _mean(closes[i - period + 1:i + 1]) if i + 1 >= period else None

    ema12 = _ema_series(closes, 12)
    ema26 = _ema_series(closes, 26)
    difs = [a - b for a, b in zip(ema12, ema26)]
    deas = _ema_series(difs, 9)
    for i, r in enumerate(rows):
        r["dif"] = difs[i]
        r["dea"] = deas[i]
        r["macd"] = (difs[i] - deas[i]) * 2

    rsis = _rsi_series(closes, 14)
    for i, r in enumerate(rows):
        r["rsi14"] = rsis[i]

    for i, r in enumerate(rows):
        if i + 1 >= 20:
            window = closes[i - 19:i + 1]
            mid = _mean(window)
            sd = _stdev(window)
            r["boll_mid"] = mid
            r["boll_up"] = mid + 2 * sd
            r["boll_low"] = mid - 2 * sd
        else:
            r["boll_mid"] = r["boll_up"] = r["boll_low"] = None
    return rows


def detect_patterns(rows, idx=None):
    """Candlestick patterns on bar idx vs the previous two bars.

    Returns [(name_en, name_zh, bias)] with bias +1 bullish, -1 bearish, 0 neutral.
    """
    if idx is None:
        idx = len(rows) - 1
    if idx < 2:
        return []
    last, prev, prev2 = rows[idx], rows[idx - 1], rows[idx - 2]
    o, h, l, c = last["open"], last["high"], last["low"], last["close"]
    po, pc = prev["open"], prev["close"]
    body = abs(c - o)
    rng = max(h - l, 1e-12)
    upper_shadow = h - max(o, c)
    lower_shadow = min(o, c) - l

    down_before = pc < prev2["close"]
    up_before = pc > prev2["close"]

    patterns = []
    if body / rng < 0.1:
        patterns.append(("Doji", "十字星", 0))
    if lower_shadow > body * 2 and upper_shadow < body * 0.5:
        if up_before:
            patterns.append(("Hanging man", "上吊线", -1))
        else:
            patterns.append(("Hammer", "锤子线", 1 if down_before else 0))
    if upper_shadow > body * 2 and lower_shadow < body * 0.5:
        if up_before:
            patterns.append(("Shooting star", "流星线", -1))
        else:
            patterns.append(("Inverted hammer", "倒锤子线", 1 if down_before else 0))
    if c > o and po > pc and c >= po and o <= pc and body > abs(pc - po):
        patterns.append(("Bullish engulfing", "看涨吞没", 1))
    if c < o and po < pc and c <= po and o >= pc and body > abs(pc - po):
        patterns.append(("Bearish engulfing", "看跌吞没", -1))
    return patterns


def analyze_volume(rows, idx=None):
    """Volume ratio (last bar vs prior 5/20) and a volume-price read."""
    if idx is None:
        idx = len(rows) - 1
    vols = [r["volume"] for r in rows[:idx + 1]]
    last_vol = vols[idx]
    avg5 = _mean(vols[idx - 5:idx]) if idx >= 5 else None
    avg20 = _mean(vols[max(0, idx - 20):idx]) if idx >= 20 else None
    ratio5 = last_vol / avg5 if avg5 else None
    ratio20 = last_vol / avg20 if avg20 else None

    up = rows[idx]["close"] >= rows[idx]["open"]
    if ratio5 is None:
        verdict_en, verdict_zh = "insufficient volume history", "量能数据不足"
    elif ratio5 >= 2.5:
        if up:
            verdict_en, verdict_zh = "heavy volume — rising (watch for continuation)", "显著放量（放量上涨，关注延续）"
        else:
            verdict_en, verdict_zh = "heavy volume — falling (selling pressure)", "显著放量（放量下跌，警惕抛压）"
    elif ratio5 >= 1.5:
        if up:
            verdict_en, verdict_zh = "above-average volume — rising (bullish momentum)", "温和放量（多头动能增强）"
        else:
            verdict_en, verdict_zh = "above-average volume — falling (bearish momentum)", "温和放量（空头动能增强）"
    elif ratio5 >= 0.8:
        verdict_en, verdict_zh = "normal volume", "量能正常"
    elif ratio5 >= 0.5:
        if up:
            verdict_en, verdict_zh = "thin volume — rising (weak conviction)", "缩量（缩量上涨，动能存疑）"
        else:
            verdict_en, verdict_zh = "thin volume — falling (limited selling pressure)", "缩量（缩量下跌，抛压有限）"
    else:
        verdict_en, verdict_zh = "very thin volume (wait-and-see)", "极度缩量（观望情绪浓厚）"
    return {
        "last_volume": last_vol,
        "avg5": avg5,
        "avg20": avg20,
        "ratio5": ratio5,
        "ratio20": ratio20,
        "quote_volume": rows[idx]["quote_volume"],
        "verdict": verdict_en,
        "verdict_zh": verdict_zh,
    }


def compute_signals(rows, idx=None):
    """Technical signals evaluated strictly on data up to bar idx (no lookahead)."""
    if idx is None:
        idx = len(rows) - 1
    last = rows[idx]
    close = last["close"]
    signals = []

    def add(name, name_zh, direction, detail, detail_zh):
        signals.append({
            "name": name, "name_zh": name_zh, "direction": direction,
            "detail": detail, "detail_zh": detail_zh,
        })

    ma5, ma10, ma20 = last["ma5"], last["ma10"], last["ma20"]
    if ma5 is not None and ma10 is not None and ma20 is not None:
        if ma5 > ma10 > ma20:
            add("MA stack", "均线排列", 1, "MA5 > MA10 > MA20 — bullish stack", "MA5>MA10>MA20 多头排列，趋势向上")
        elif ma5 < ma10 < ma20:
            add("MA stack", "均线排列", -1, "MA5 < MA10 < MA20 — bearish stack", "MA5<MA10<MA20 空头排列，趋势向下")
        else:
            add("MA stack", "均线排列", 0, "moving averages tangled — no clear direction", "均线纠缠，方向不明")
    if ma20 is not None:
        if close > ma20:
            add("Price vs MA20", "价格vs MA20", 1, "close above MA20 — medium-term bullish", "收盘价站上MA20，中期偏多")
        elif close < ma20:
            add("Price vs MA20", "价格vs MA20", -1, "close below MA20 — medium-term bearish", "收盘价位于MA20下方，中期偏空")
        else:
            add("Price vs MA20", "价格vs MA20", 0, "close at MA20 — neutral", "收盘价持平MA20，中性")
    dif, dea = last["dif"], last["dea"]
    if dif is not None and dea is not None:
        if dif > dea:
            add("MACD", "MACD", 1, f"DIF({dif:.4g}) > DEA({dea:.4g}) — bullish momentum",
                f"DIF({dif:.4g}) > DEA({dea:.4g})，金叉状态，多头动能")
        elif dif < dea:
            add("MACD", "MACD", -1, f"DIF({dif:.4g}) < DEA({dea:.4g}) — bearish momentum",
                f"DIF({dif:.4g}) < DEA({dea:.4g})，死叉状态，空头动能")
        else:
            add("MACD", "MACD", 0, f"DIF({dif:.4g}) = DEA({dea:.4g}) — neutral momentum",
                f"DIF({dif:.4g}) = DEA({dea:.4g})，动能中性")
    rsi = last["rsi14"]
    if rsi is not None:
        if rsi >= 70:
            add("RSI", "RSI", -1, f"RSI(14)={rsi:.1f} overbought — pullback risk",
                f"RSI(14)={rsi:.1f} 超买，注意回调风险")
        elif rsi <= 30:
            add("RSI", "RSI", 1, f"RSI(14)={rsi:.1f} oversold — watch for a bounce",
                f"RSI(14)={rsi:.1f} 超卖，关注反弹机会")
        else:
            add("RSI", "RSI", 0, f"RSI(14)={rsi:.1f} neutral zone", f"RSI(14)={rsi:.1f} 中性区间")
    boll_up, boll_mid, boll_low = last["boll_up"], last["boll_mid"], last["boll_low"]
    if boll_mid is not None:
        if close > boll_up:
            add("Bollinger Bands", "布林带", -1, "close above upper band — short-term overbought",
                "价格突破上轨，短线超买")
        elif close < boll_low:
            add("Bollinger Bands", "布林带", 1, "close below lower band — short-term oversold",
                "价格跌破下轨，短线超卖")
        elif close == boll_mid:
            add("Bollinger Bands", "布林带", 0, "close at midline — neutral",
                "价格持平中轨，中性")
        elif close == boll_up:
            add("Bollinger Bands", "布林带", 0, "close at upper band — neutral",
                "价格触及上轨，中性")
        elif close == boll_low:
            add("Bollinger Bands", "布林带", 0, "close at lower band — neutral",
                "价格触及下轨，中性")
        elif close > boll_mid:
            add("Bollinger Bands", "布林带", 1, "close above midline — relatively strong",
                "价格运行于中轨上方，偏强")
        else:
            add("Bollinger Bands", "布林带", -1, "close below midline — relatively weak",
                "价格运行于中轨下方，偏弱")
    patterns = detect_patterns(rows, idx)
    p_score = sum(b for _, _, b in patterns)
    if p_score:
        detail = ", ".join(en for en, _, _ in patterns)
        detail_zh = "、".join(
            f"{zh}({'中性' if b == 0 else '看涨' if b > 0 else '看跌'})" for _, zh, b in patterns)
        add("Candlestick patterns", "K线形态", 1 if p_score > 0 else -1, detail, detail_zh)
    if idx >= 5:
        avg5 = _mean([r["volume"] for r in rows[idx - 5:idx]])
        r5 = last["volume"] / avg5 if avg5 else None
        if r5 is not None and r5 >= 1.5:
            up_candle = close >= last["open"]
            add("Volume-price", "量价关系", 1 if up_candle else -1,
                "high volume with a green candle — inflow" if up_candle else "high volume with a red candle — outflow",
                "放量上涨，资金流入迹象" if up_candle else "放量下跌，资金流出迹象")
    return signals


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def build_analysis(rows, symbol, interval, realtime=None, futures=None):
    last = rows[-1]
    close = last["close"]
    signals = compute_signals(rows)
    patterns = detect_patterns(rows)
    vol_info = analyze_volume(rows)
    score = clamp(sum(s["direction"] for s in signals), -5, 5)
    if score >= 1:
        bias, bias_zh = "bullish", "偏多"
    elif score <= -1:
        bias, bias_zh = "bearish", "偏空"
    else:
        bias, bias_zh = "neutral", "震荡"

    p_up = clamp(50 + score * 8, 10, 90)
    p_down = clamp(50 - score * 8, 10, 90)
    total = p_up + p_down
    if total > 95:
        p_up = round(p_up * 95 / total)
        p_down = 95 - p_up
    p_flat = 100 - p_up - p_down

    ma20 = last["ma20"]
    has_ma20 = ma20 is not None
    above_ma20 = has_ma20 and close > ma20
    below_ma20 = has_ma20 and close < ma20
    if score >= 3:
        if above_ma20:
            advice = "Strong bullish confluence: buy pullbacks or hold longs; keep a stop below MA20."
            advice_zh = "多头信号集中：可逢回调低吸或持有多单，跌破MA20止损"
        else:
            advice = ("Strong bullish confluence: buy pullbacks or hold longs; "
                      "place a stop near recent support.")
            advice_zh = "多头信号集中：可逢回调低吸或持有多单，以近期支撑位设置止损"
    elif score >= 1:
        advice = "Moderately bullish: consider light longs, confirm with volume."
        advice_zh = "偏多：轻仓试多或持有，注意量能配合"
    elif score > -1:
        advice = "Balanced: stay flat and wait for a directional break."
        advice_zh = "多空平衡：观望为主，等待方向选择"
    elif score > -3:
        if below_ma20:
            advice = "Moderately bearish: trim longs or light shorts, exit above MA20."
            advice_zh = "偏空：反弹减仓或轻仓高空，升破MA20离场"
        else:
            advice = ("Moderately bearish: trim longs or light shorts, "
                      "place a stop near recent resistance.")
            advice_zh = "偏空：反弹减仓或轻仓高空，以近期阻力位设置止损"
    else:
        advice = "Strong bearish confluence: prioritise risk-off; do not catch a falling knife."
        advice_zh = "空头信号集中：以规避风险为主，勿盲目抄底"

    last_time = datetime.fromtimestamp(last["open_time"] / 1000, tz=timezone.utc)
    unfinished = last["close_time"] > int(datetime.now(tz=timezone.utc).timestamp() * 1000)
    return {
        "symbol": sanitize_terminal(symbol.upper()),
        "interval": interval,
        "bars": len(rows),
        "last_candle_time": last_time.strftime("%Y-%m-%d %H:%M UTC"),
        "unfinished": unfinished,
        "realtime": realtime,
        "futures": futures,
        "indicators": {
            "close": close, "ma5": last["ma5"], "ma10": last["ma10"],
            "ma20": last["ma20"], "ma60": last["ma60"],
            "dif": last["dif"], "dea": last["dea"], "macd": last["macd"],
            "rsi14": last["rsi14"], "boll_up": last["boll_up"],
            "boll_mid": last["boll_mid"], "boll_low": last["boll_low"],
        },
        "patterns": [{"name": en, "name_zh": zh, "bias": b} for en, zh, b in patterns],
        "volume": vol_info,
        "signals": signals,
        "score": score,
        "prediction": {
            "bias": bias, "bias_zh": bias_zh,
            "prob_up": p_up, "prob_down": p_down, "prob_flat": p_flat,
        },
        "advice": advice,
        "advice_zh": advice_zh,
        "disclaimer": ("Generated by a program for research/education only; "
                       "not investment advice."),
        "disclaimer_zh": "本报告由程序自动生成，仅供学习研究，不构成投资建议。",
    }


def analyze_stock(symbol, interval="1d", limit=60, realtime=False, futures=False):
    rows = fetch_klines(symbol, interval, limit)
    rows = add_indicators(rows)
    rt = fetch_realtime(symbol) if realtime else None
    fx = fetch_futures_context(symbol) if futures else None
    return build_analysis(rows, symbol, interval, rt, fx)


def _fmt_price(v):
    if v is None:
        return "N/A"
    if abs(v) >= 1000:
        return f"{v:,.2f}"
    return f"{v:.6g}"


def format_futures_summary(fx, lang="en"):
    """Compact one-line futures context for batch/multi-timeframe text output."""
    if not fx:
        return None
    zh = lang == "zh"
    parts = []
    if fx.get("funding_rate") is not None:
        parts.append(("资金费率" if zh else "funding") + f" {fx['funding_rate'] * 100:+.4f}%")
    if fx.get("open_interest") is not None:
        chg = fx.get("open_interest_change_24h_pct")
        item = ("持仓量" if zh else "OI") + f" {fx['open_interest']:,.2f}"
        if chg is not None:
            item += f" (24h {chg:+.2f}%)"
        parts.append(item)
    if not parts:
        return None
    return " | ".join(parts)


def print_report(a, lang="en"):
    zh = lang == "zh"
    tr = (lambda en, z: z) if zh else (lambda en, z: en)
    ind = a["indicators"]
    close = ind["close"]
    rt = a["realtime"]
    line = "=" * 56
    print(f"{a['symbol']} {INTERVAL_LABELS[lang][a['interval']]} — "
          + tr("Technical Analysis", "技术分析报告"))
    print(line)
    if rt:
        print(tr("[24h Ticker]", "【实时行情 24h】"))
        print("  " + tr("Last price", "最新价") + f": {_fmt_price(rt['price'])}  "
              + tr("Change", "涨跌幅") + f": {rt['change_pct']:+.2f}%")
        print("  " + tr("24h high / low", "24h最高/最低") + f": {_fmt_price(rt['high'])} / {_fmt_price(rt['low'])}")
        print("  " + tr("24h quote volume", "24h成交额") + f": {rt['quote_volume']:,.0f}")
    fx = a.get("futures")
    if fx:
        print(tr("[Futures context]", "【合约数据】"))
        if fx.get("mark_price"):
            print("  " + tr("Mark price", "标记价格") + f": {_fmt_price(fx['mark_price'])}")
        if fx.get("funding_rate") is not None:
            print("  " + tr("Funding rate", "资金费率") + f": {fx['funding_rate'] * 100:+.4f}%"
                  + (f"  ({tr('next', '下次')} {fx['next_funding_time']})" if fx.get("next_funding_time") else ""))
        if fx.get("open_interest") is not None:
            chg = fx.get("open_interest_change_24h_pct")
            chg_s = f"  ({tr('24h change', '24h变化')} {chg:+.2f}%)" if chg is not None else ""
            print("  " + tr("Open interest", "持仓量") + f": {fx['open_interest']:,.2f}{chg_s}")
    print(tr("[Latest candle]", "【最新K线】") + f" {a['last_candle_time']}"
          + (" " + tr("(unfinished — indicators are provisional)", "（未收盘，指标为进行中数据）") if a["unfinished"] else ""))
    print()
    print(tr("[Trend — moving averages]", "【趋势指标 · 均线】"))
    for name in ("ma5", "ma10", "ma20", "ma60"):
        v = ind[name]
        label = name.upper()
        if v is None:
            print(f"  {label}: N/A (" + tr("not enough bars", "K线数量不足") + ")")
            continue
        if zh:
            pos = "上方" if close > v else "下方" if close < v else "持平"
            print(f"  {label}: {_fmt_price(v)}  收盘价在{pos}")
        else:
            pos = "above" if close > v else "below" if close < v else "at"
            print(f"  {label}: {_fmt_price(v)}  price {pos}")
    print()
    print(tr("[Momentum]", "【强弱指标】"))
    rsi = ind["rsi14"]
    if rsi is None:
        print("  RSI(14): N/A")
    else:
        zone_en = ("oversold" if rsi < 30 else "weak" if rsi < 45 else "neutral"
                   if rsi < 55 else "strong" if rsi < 70 else "overbought")
        zone_zh = ("超卖" if rsi < 30 else "偏低" if rsi < 45 else "中性"
                   if rsi < 55 else "偏高" if rsi < 70 else "超买")
        print(f"  RSI(14): {rsi:.1f} ({zone_zh if zh else zone_en})")
    if ind["dif"] is not None:
        if zh:
            cross = "金叉" if ind["dif"] > ind["dea"] else "死叉" if ind["dif"] < ind["dea"] else "持平"
        else:
            cross = ("bullish cross" if ind["dif"] > ind["dea"] else
                     "bearish cross" if ind["dif"] < ind["dea"] else "flat")
        print("  MACD: " + f"DIF={ind['dif']:.4g}  DEA={ind['dea']:.4g}  "
              + tr("hist", "柱") + f"={ind['macd']:.4g} ({cross})")
    print()
    if ind["boll_mid"] is not None:
        print(tr("[Bollinger Bands BOLL(20,2)]", "【布林带 BOLL(20,2)】"))
        print("  " + tr("upper", "上轨") + f" {_fmt_price(ind['boll_up'])} / "
              + tr("mid", "中轨") + f" {_fmt_price(ind['boll_mid'])} / "
              + tr("lower", "下轨") + f" {_fmt_price(ind['boll_low'])}")
        if close > ind["boll_up"]:
            pos = ("above upper band", "上轨上方")
        elif close < ind["boll_low"]:
            pos = ("below lower band", "下轨下方")
        elif close == ind["boll_mid"]:
            pos = ("at midline", "位于中轨")
        elif close == ind["boll_up"]:
            pos = ("at upper band", "位于上轨")
        elif close == ind["boll_low"]:
            pos = ("at lower band", "位于下轨")
        elif close > ind["boll_mid"]:
            pos = ("above midline", "中轨上方")
        else:
            pos = ("below midline", "中轨下方")
        print("  " + tr("Position", "当前位置") + f": {pos[1] if zh else pos[0]}")
        print()
    print(tr("[Candlestick patterns]", "【K线形态】"))
    if a["patterns"]:
        for p in a["patterns"]:
            name = p["name_zh"] if zh else p["name"]
            label = {1: ("bullish", "看涨"), -1: ("bearish", "看跌"), 0: ("neutral", "中性")}[p["bias"]]
            print(f"  - {name} ({label[1] if zh else label[0]})")
    else:
        print("  " + tr("no clear pattern detected", "未识别到明显形态"))
    print()
    v = a["volume"]
    print(tr("[Volume]", "【量能分析】"))
    print("  " + tr("Latest volume", "最新成交量") + f": {v['last_volume']:,.2f}")
    if v["ratio5"] is not None:
        r20 = f"{v['ratio20']:.2f}" if v["ratio20"] is not None else "N/A"
        print("  " + tr("ratio (5 bars)", "量比(5期)") + f": {v['ratio5']:.2f}   "
              + tr("ratio (20 bars)", "量比(20期)") + f": {r20}")
    print("  " + tr("Read", "判读") + f": {v['verdict_zh'] if zh else v['verdict']}")
    print("  " + tr("Latest quote volume", "最新成交额") + f": {v['quote_volume']:,.0f}")
    print()
    print(tr("[Signals]", "【信号汇总】"))
    dir_en = {1: "bullish", -1: "bearish", 0: "neutral"}
    dir_zh = {1: "偏多", -1: "偏空", 0: "中性"}
    for s in a["signals"]:
        d = dir_zh[s["direction"]] if zh else dir_en[s["direction"]]
        print(f"  {d}  {s['name_zh'] if zh else s['name']}: {s['detail_zh'] if zh else s['detail']}")
    print()
    pred = a["prediction"]
    print(tr("[Verdict]", "【综合判断】"))
    print("  " + tr("Technical score", "技术评分") + f": {a['score']:+d} / 5 ("
          + (pred["bias_zh"] if zh else pred["bias"]) + ")")
    print("  " + tr("Next-candle heuristic", "下一周期走势概率")
          + f": {tr('up', '上涨')} {pred['prob_up']}% / {tr('down', '下跌')} {pred['prob_down']}% / "
          + f"{tr('flat', '震荡')} {pred['prob_flat']}%")
    print("  " + tr("Advice", "操作建议") + f": {a['advice_zh'] if zh else a['advice']}")
    print()
    print(tr("Disclaimer: generated by a program for research/education only; not investment advice.",
             "免责声明：本报告由程序自动生成，仅供学习研究，不构成投资建议。"))


def plot_chart(rows, symbol, interval, out_path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("Chart skipped: matplotlib is not installed (pip install matplotlib).", file=sys.stderr)
        return False

    n = len(rows)
    x = list(range(n))
    fig, (ax, axv) = plt.subplots(2, 1, figsize=(12, 7), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 1]})
    up_color, down_color = "#2ca02c", "#d62728"
    for i, r in enumerate(rows):
        o, h, l, c = r["open"], r["high"], r["low"], r["close"]
        color = up_color if c >= o else down_color
        ax.plot([i, i], [l, h], color=color, linewidth=0.8, zorder=2)
        body_low, body_high = sorted((o, c))
        ax.add_patch(plt.Rectangle((i - 0.3, body_low), 0.6,
                                   max(body_high - body_low, 1e-12),
                                   facecolor=color, edgecolor=color, zorder=3))
    for col in ("ma5", "ma10", "ma20"):
        series = [r[col] for r in rows]
        if any(v is not None for v in series):
            ax.plot(x, series, linewidth=1.1, label=col.upper())
    ax.legend(loc="upper left")
    ax.set_title(f"{sanitize_terminal(symbol.upper())} {sanitize_terminal(interval)}")
    ax.grid(alpha=0.3)
    axv.bar(x, [r["volume"] for r in rows],
            color=[up_color if r["close"] >= r["open"] else down_color for r in rows])
    axv.grid(alpha=0.3)
    axv.set_ylabel("Vol")
    step = max(1, n // 8)
    ticks = x[::step]
    axv.set_xticks(ticks)
    axv.set_xticklabels(
        [datetime.fromtimestamp(rows[i]["open_time"] / 1000, tz=timezone.utc)
         .strftime("%m-%d %H:%M") for i in ticks], fontsize=8)
    fig.tight_layout()
    parent = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".chart-", suffix=".png", dir=parent)
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            fig.savefig(tmp_file, dpi=150, format="png")
        os.replace(tmp_path, out_path)
    finally:
        plt.close(fig)
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return True


def _safe_filename_component(value, fallback):
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", str(value)).strip("_")
    return cleaned or fallback


def default_chart_path(symbol, interval):
    sym = _safe_filename_component(symbol.upper(), "SYMBOL")
    itv = _safe_filename_component(interval, "INTERVAL")
    return os.path.join(os.getcwd(), "charts", f"{sym}_{itv}.png")


def main():
    p = argparse.ArgumentParser(description="Crypto K-line analysis from Binance public market data")
    p.add_argument("--symbol", default="BTCUSDT", help="Trading pair (e.g. BTCUSDT)")
    p.add_argument("--interval", default="1d", help="K-line interval: 15m/1h/4h/1d/1w ...")
    p.add_argument("--limit", type=int, default=60, help="Number of candles, 1-1000 (default 60)")
    p.add_argument("--realtime", action="store_true", help="Include a one-time snapshot of the 24h ticker")
    p.add_argument("--futures", action="store_true", help="Include funding rate / open interest (USDⓈ-M perpetual)")
    p.add_argument("--plot", action="store_true", default=True, help="Generate a candlestick chart (default: on)")
    p.add_argument("--no-plot", dest="plot", action="store_false", help="Do not generate a chart")
    p.add_argument("--output", default=None, help="Chart output path (default: ./charts/{SYMBOL}_{interval}.png)")
    p.add_argument("--json", action="store_true", help="Print machine-readable JSON instead of the text report")
    p.add_argument("--lang", choices=["en", "zh"], default="en", help="Report language (default: en)")
    args = p.parse_args()

    try:
        rows = fetch_klines(args.symbol, args.interval, args.limit)
        rows = add_indicators(rows)
        rt = fetch_realtime(args.symbol) if args.realtime else None
        fx = fetch_futures_context(args.symbol) if args.futures else None
        a = build_analysis(rows, args.symbol, args.interval, rt, fx)
    except (RuntimeError, ValueError) as e:
        print(f"Error: {sanitize_terminal(e)}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(a, ensure_ascii=False, indent=2))
    else:
        print_report(a, args.lang)
    if args.plot:
        out = args.output or default_chart_path(args.symbol, args.interval)
        if plot_chart(rows, args.symbol, args.interval, out):
            msg = f"Chart saved: {sanitize_terminal(os.path.abspath(out))}"
            if args.json:
                print(msg, file=sys.stderr)
            else:
                print(f"\n{msg}")


if __name__ == "__main__":
    main()
