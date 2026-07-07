"""Paper market data provider: generates deterministic synthetic OHLC candles
using geometric Brownian motion + trending regimes. Used for:
- Paper trading (live-updating fake prices)
- Backtesting (historical replay)

Pairs supported are anything in a starter map; unknown pairs get default seed.
Prices update in-memory every tick to simulate live movement.
"""
import math
import random
import time
from typing import Dict, List
from datetime import datetime, timezone, timedelta

# Seed prices (approximate, USDC quote) — all listed on Hyperliquid spot
SEED = {
    "HYPE": 28.0,
    "PURR": 0.10,
    "PENGU": 0.025,
    "FARTCOIN": 0.85,
    "POPCAT": 0.32,
    "BTC": 62000.0,
    "ETH": 3200.0,
    "SOL": 145.0,
    "ARB": 0.85,
    "OP": 2.10,
    "MATIC": 0.65,
    "DOGE": 0.16,
    "AVAX": 34.0,
}

# Per-symbol drift/vol (annualised-ish, applied per-tick)
DRIFT = {"HYPE": 0.06, "PURR": 0.08, "PENGU": 0.08, "FARTCOIN": 0.07, "POPCAT": 0.06,
         "BTC": 0.02, "ETH": 0.025, "SOL": 0.04}
VOL = {"HYPE": 0.05, "PURR": 0.07, "PENGU": 0.08, "FARTCOIN": 0.07, "POPCAT": 0.07,
       "BTC": 0.015, "ETH": 0.02, "SOL": 0.03}

# In-memory candle store (per symbol, 1m candles)
_candles: Dict[str, List[Dict]] = {}
_last_tick_price: Dict[str, float] = {}
_last_tick_time: float = 0.0


def _default_drift(sym: str) -> float:
    return DRIFT.get(sym, 0.02)


def _default_vol(sym: str) -> float:
    return VOL.get(sym, 0.03)


def _seed_history(symbol: str, n_candles: int = 300):
    """Generate n_candles historical 1-minute candles (walking backwards)."""
    price = SEED.get(symbol, 10.0)
    drift = _default_drift(symbol)
    vol = _default_vol(symbol)
    rng = random.Random(hash(symbol) & 0xFFFFFFFF)
    candles = []
    now_ts = int(time.time() // 60 * 60)
    # Walk forward from n_candles ago
    p = price * (1 - drift * 0.5)  # start below current
    for i in range(n_candles):
        t = now_ts - (n_candles - i) * 60
        # Introduce trending regimes
        regime = math.sin(i / 40) * 0.002
        step = rng.gauss(regime + drift / 1440, vol / math.sqrt(1440))
        new_p = max(p * math.exp(step), 0.0001)
        o = p
        c = new_p
        h = max(o, c) * (1 + abs(rng.gauss(0, vol / 300)))
        low = min(o, c) * (1 - abs(rng.gauss(0, vol / 300)))
        candles.append({"t": t, "o": o, "h": h, "l": low, "c": c})
        p = new_p
    _candles[symbol] = candles
    _last_tick_price[symbol] = candles[-1]["c"]


def _tick(symbol: str):
    """Advance one 5-second sub-tick, appending a new 1m candle when a minute rolls."""
    if symbol not in _candles:
        _seed_history(symbol)
    price = _last_tick_price[symbol]
    drift = _default_drift(symbol)
    vol = _default_vol(symbol)
    rng = random.Random()
    # 5s step: annualised drift & vol -> per-second
    step = rng.gauss(drift / (365 * 24 * 3600) * 5, vol / math.sqrt(365 * 24 * 3600) * math.sqrt(5))
    price = max(price * math.exp(step), 0.0001)
    _last_tick_price[symbol] = price
    # Update last candle
    last = _candles[symbol][-1]
    now_ts = int(time.time() // 60 * 60)
    if now_ts > last["t"]:
        # roll new candle
        _candles[symbol].append({"t": now_ts, "o": price, "h": price, "l": price, "c": price})
        _candles[symbol] = _candles[symbol][-500:]
    else:
        last["h"] = max(last["h"], price)
        last["l"] = min(last["l"], price)
        last["c"] = price


def tick_all(symbols: List[str]):
    global _last_tick_time
    _last_tick_time = time.time()
    for s in symbols:
        _tick(s)


def get_price(symbol: str) -> float:
    if symbol not in _candles:
        _seed_history(symbol)
    return _last_tick_price[symbol]


def get_candles(symbol: str, limit: int = 200) -> List[Dict]:
    if symbol not in _candles:
        _seed_history(symbol)
    return _candles[symbol][-limit:]


def all_prices(symbols: List[str]) -> Dict[str, float]:
    return {s: get_price(s) for s in symbols}


def generate_backtest_series(symbol: str, days: int = 30) -> List[Dict]:
    """Generate a self-contained historical series for backtesting (1h candles)."""
    n = days * 24
    price = SEED.get(symbol, 10.0)
    drift = _default_drift(symbol)
    vol = _default_vol(symbol)
    rng = random.Random(hash((symbol, days)) & 0xFFFFFFFF)
    candles = []
    now_ts = int(time.time() // 3600 * 3600)
    p = price * 0.8
    for i in range(n):
        t = now_ts - (n - i) * 3600
        regime = math.sin(i / 30) * 0.004
        step = rng.gauss(regime + drift / (365 * 24), vol / math.sqrt(365 * 24))
        new_p = max(p * math.exp(step), 0.0001)
        o = p
        c = new_p
        h = max(o, c) * (1 + abs(rng.gauss(0, vol / 200)))
        low = min(o, c) * (1 - abs(rng.gauss(0, vol / 200)))
        candles.append({"t": t, "o": o, "h": h, "l": low, "c": c})
        p = new_p
    return candles
