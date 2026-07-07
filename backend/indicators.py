"""Technical indicators + signal generation for trend-following momentum strategy.

Rules:
- Entry (long only, spot): confirmed uptrend with >= 2 independent signals
  1) EMA fast > EMA slow AND price above EMA fast (trend)
  2) RSI > threshold and rising (momentum)
  3) MACD histogram positive (confirmation)
  Volatility filter: ATR% >= atr_min (avoid flat/choppy)
- Exit: stop-loss, take-profit, trailing stop, or time-based flat exit
- No martingale, no averaging-down
"""
from typing import List, Dict, Optional


def ema(values: List[float], period: int) -> List[float]:
    if not values:
        return []
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(values: List[float], period: int = 14) -> List[float]:
    if len(values) < period + 1:
        return [50.0] * len(values)
    gains, losses = [], []
    for i in range(1, len(values)):
        diff = values[i] - values[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    out = [50.0]  # first value placeholder
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period):
        out.append(50.0)
    rs = avg_gain / avg_loss if avg_loss > 0 else 100
    out.append(100 - 100 / (1 + rs))
    for i in range(period + 1, len(values)):
        g = gains[i - 1]
        loss = losses[i - 1]
        avg_gain = (avg_gain * (period - 1) + g) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        rs = avg_gain / avg_loss if avg_loss > 0 else 100
        out.append(100 - 100 / (1 + rs))
    return out[: len(values)]


def macd(values: List[float], fast: int = 12, slow: int = 26, signal: int = 9):
    e_fast = ema(values, fast)
    e_slow = ema(values, slow)
    macd_line = [f - s for f, s in zip(e_fast, e_slow)]
    signal_line = ema(macd_line, signal)
    hist = [m - s for m, s in zip(macd_line, signal_line)]
    return macd_line, signal_line, hist


def atr_pct(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> float:
    """Return latest ATR as % of price."""
    if len(closes) < period + 1:
        return 0.0
    trs = []
    for i in range(1, len(closes)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        trs.append(tr)
    atr = sum(trs[-period:]) / period
    return (atr / closes[-1]) * 100 if closes[-1] > 0 else 0.0


def evaluate_signal(candles: List[Dict], cfg: Dict) -> Dict:
    """Evaluate whether to enter a long position.

    candles: list of {t, o, h, l, c} sorted ascending. Requires >= 60.
    cfg: has ema_fast, ema_slow, rsi_period, rsi_threshold, atr_period, atr_min.
    Returns dict with keys: signal (bool), reasons (list of str), diagnostics.
    """
    closes = [c["c"] for c in candles]
    highs = [c["h"] for c in candles]
    lows = [c["l"] for c in candles]

    if len(closes) < max(cfg["ema_slow"], 60):
        return {"signal": False, "reasons": [], "diagnostics": {"insufficient_data": True}}

    e_fast = ema(closes, cfg["ema_fast"])
    e_slow = ema(closes, cfg["ema_slow"])
    r = rsi(closes, cfg["rsi_period"])
    _, _, hist = macd(closes)
    a_pct = atr_pct(highs, lows, closes, cfg["atr_period"])

    last_close = closes[-1]
    reasons = []

    # 1) EMA trend
    ema_bull = e_fast[-1] > e_slow[-1] and last_close > e_fast[-1] and e_fast[-1] > e_fast[-2]
    if ema_bull:
        reasons.append(f"EMA{cfg['ema_fast']}>EMA{cfg['ema_slow']} & rising")

    # 2) RSI momentum
    rsi_bull = r[-1] > cfg["rsi_threshold"] and r[-1] > r[-2]
    if rsi_bull:
        reasons.append(f"RSI {r[-1]:.1f} rising above {cfg['rsi_threshold']}")

    # 3) MACD histogram
    macd_bull = hist[-1] > 0 and hist[-1] > hist[-2]
    if macd_bull:
        reasons.append("MACD histogram positive & expanding")

    # Volatility gate
    vol_ok = a_pct >= cfg["atr_min"]

    signal = vol_ok and sum([ema_bull, rsi_bull, macd_bull]) >= 2

    return {
        "signal": signal,
        "reasons": reasons,
        "diagnostics": {
            "last_close": last_close,
            "ema_fast": e_fast[-1],
            "ema_slow": e_slow[-1],
            "rsi": r[-1],
            "macd_hist": hist[-1],
            "atr_pct": a_pct,
            "vol_ok": vol_ok,
        },
    }
