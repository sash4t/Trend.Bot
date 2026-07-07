"""Strategy presets — three indicator bundles mapped to risk/frequency profiles.

These are the *only* fields the preset touches; other config (allocated_usdc,
scanned_pairs, mode, running) is preserved.
"""
from typing import Dict, Any

PRESETS: Dict[str, Dict[str, Any]] = {
    "conservative": {
        "label": "Conservative",
        "tagline": "Fewer, higher-conviction entries. Tight risk.",
        "description": "Slower EMAs, stronger momentum requirement, higher volatility gate. Smaller position size, tighter stop, no trailing.",
        "fields": {
            "max_position_pct": 8.0,
            "max_concurrent_positions": 2,
            "stop_loss_pct": 3.0,
            "take_profit_pct": 8.0,
            "trailing_stop_pct": None,
            "max_deployed_pct": 60.0,
            "ema_fast": 30,
            "ema_slow": 80,
            "rsi_period": 14,
            "rsi_threshold": 60.0,
            "atr_period": 14,
            "atr_min": 0.08,
            "time_exit_hours": 24,
        },
    },
    "moderate": {
        "label": "Moderate",
        "tagline": "Balanced signal frequency and drawdown control.",
        "description": "Classic EMA 20/50 crossover with RSI+MACD confluence. Default risk envelope.",
        "fields": {
            "max_position_pct": 15.0,
            "max_concurrent_positions": 3,
            "stop_loss_pct": 5.0,
            "take_profit_pct": 12.0,
            "trailing_stop_pct": None,
            "max_deployed_pct": 75.0,
            "ema_fast": 20,
            "ema_slow": 50,
            "rsi_period": 14,
            "rsi_threshold": 55.0,
            "atr_period": 14,
            "atr_min": 0.05,
            "time_exit_hours": 48,
        },
    },
    "aggressive": {
        "label": "Aggressive",
        "tagline": "More trades, faster reactions. Higher variance.",
        "description": "Fast EMAs, low volatility gate, trailing stop enabled. Larger position size and more concurrent slots — expect deeper drawdowns.",
        "fields": {
            "max_position_pct": 20.0,
            "max_concurrent_positions": 5,
            "stop_loss_pct": 7.0,
            "take_profit_pct": 18.0,
            "trailing_stop_pct": 4.0,
            "max_deployed_pct": 85.0,
            "ema_fast": 12,
            "ema_slow": 34,
            "rsi_period": 10,
            "rsi_threshold": 50.0,
            "atr_period": 10,
            "atr_min": 0.03,
            "time_exit_hours": 72,
        },
    },
}


def list_presets():
    return [
        {"key": k, "label": v["label"], "tagline": v["tagline"],
         "description": v["description"], "fields": v["fields"]}
        for k, v in PRESETS.items()
    ]


def get_preset(key: str):
    return PRESETS.get(key)
