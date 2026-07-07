# Trend.Bot — Product Requirements

## Original Problem Statement (summary)
Web app that runs an automated trend-following momentum trading bot on Hyperliquid spot markets. Users connect a Hyperliquid agent wallet (encrypted server-side), allocate a specific USDC budget, and configure risk limits. Bot scans configured pairs every 5s using EMA/RSI/MACD signals with an ATR volatility gate, only enters long spot positions with ≥2 signal confluence, and exits on stop-loss (mandatory), take-profit, trailing stop, or a time-based flat exit. Dashboard shows holdings (USDC value), PnL, equity curve, trade log, strategy signals, alerts, and a prominent kill switch. Paper trading and backtesting are first-class. Non-goals: no return targets in copy, no leverage/margin, no averaging-down.

## User Choices (Feb 2026)
- Modes: paper + live (both)
- Credentials: users add their own Hyperliquid agent wallet via UI (encrypted at rest)
- Alerts: in-app only
- Auth: Emergent Google social login
- Theme: dark + neon cyan (#00F0FF)

## Architecture
- **Backend**: FastAPI + Motor (async MongoDB). Background asyncio pulse (5s) in `bot_engine.py` iterates all `running` bot configs, ticks paper prices via `paper_market.py`, evaluates signals in `indicators.py`, manages positions (open/close), records equity/trades/alerts. Live trades placed via `hyperliquid-python-sdk` (`hyperliquid_service.py`), credentials Fernet-encrypted (`security.py`).
- **Frontend**: React 19 + Tailwind + shadcn/ui + recharts + framer-motion + lucide-react. Dark "Swiss Neon" theme, JetBrains Mono for data, Outfit for headings, IBM Plex Sans body. Sonner for toasts.
- **Auth**: Emergent Google OAuth; server exchanges session_id → session_token, stored as httpOnly cookie and also localStorage bearer fallback.

## Implemented (2026-02-07)
- Emergent Google login (Login → AuthCallback → session cookie + Bearer fallback)
- Onboarding: encrypted agent wallet + USDC allocation, live/testnet toggle, validation
- Bot Configuration: allocation, position/deploy caps, stop-loss (mandatory), take-profit, trailing stop, time-exit, EMA/RSI/MACD/ATR parameters, scanned pairs; risky updates blocked while running with open positions
- Bot engine (5s pulse): entry with ≥2 signal confluence + ATR gate, exits (SL/TP/trailing/time), records positions, trades, alerts, equity curve
- Dashboard: Header (mode toggle, start/pause, prominent red Kill Switch), PnL cards (USDC-denominated), Holdings table with unrealized PnL, Equity Curve (recharts), Signals per pair, Trade Log, Alerts feed. Auto-refresh every 5s
- Kill Switch: closes all open positions to USDC (paper: virtual cash back; live: HL market sell), pauses bot, logs danger alert
- Backtest: synthetic historical 1h candles over configurable days, reports end_equity, total_return_pct, max_drawdown_pct, max_losing_streak, trades count + last 50 details

## Test Credentials
See `/app/memory/test_credentials.md`. Seeded MongoDB user `trendbot-test@example.com` with session token `trendbot_test_session_abcd1234`.

## Not Implemented / Deferred (P1/P2)
- **P1**: Multiple strategy presets (conservative/moderate/aggressive)
- **P1**: CSV export of trade history
- **P1**: DCA top-up feature (periodic USDC additions)
- **P1**: Live Hyperliquid candle data plumbing (currently uses synthetic candles for signal evaluation even in live mode; live mode is complete for order execution but candle source needs upgrade)
- **P2**: Email alerts / mobile push
- **P2**: WebSocket streaming for sub-second price ticks
- **P2**: Multi-timeframe strategy views
- **P2**: 2FA / re-auth prompt before mutating risk limits (currently only guarded by "positions must be flat" rule)

## Non-Goals (Guardrails)
- No return targets in copy anywhere
- No leverage/margin/borrowing — spot only
- No martingale / averaging-down
- No forced full deployment (USDC reserve is a valid state)
