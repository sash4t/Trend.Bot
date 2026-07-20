"""Async bot engine — pulses every 5 seconds for all running users.

For each running user config:
  1. Update market data (paper mode uses paper_market; live mode reads HL mids/candles)
  2. Manage open positions (stop-loss, take-profit, trailing, time-exit)
  3. Scan configured pairs for entry signals
  4. Enter new positions if slots + reserve allow
  5. Record equity point, alerts, trade log
"""
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

import paper_market
import indicators
from models import (
    BotConfig,
    Position,
    TradeLogEntry,
    AlertItem,
    EquityPoint,
    PaperState,
    utcnow,
    new_id,
)

log = logging.getLogger("bot_engine")

PULSE_SECONDS = 5


class BotEngine:
    # Retry ladder for illiquid tokens: HL IOC market orders reject with
    # "Order could not immediately match against any resting orders" if the
    # book is thin. Widen slippage progressively before giving up.
    LIVE_SLIPPAGE_LADDER = (0.05, 0.15, 0.30)
    ILLIQUID_COOLDOWN_S = 300  # 5 minutes per (user, symbol) after 3x rejection

    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self._task: Optional[asyncio.Task] = None
        self._stop = False
        # (user_id, symbol) -> monotonic epoch until which we skip this pair
        self._illiquid_cooldowns: Dict[tuple, float] = {}

    def start(self):
        if self._task and not self._task.done():
            return
        self._stop = False
        self._task = asyncio.create_task(self._loop())
        log.info("Bot engine started, pulse=%ss", PULSE_SECONDS)

    async def stop(self):
        self._stop = True
        if self._task:
            self._task.cancel()

    async def _loop(self):
        while not self._stop:
            try:
                await self._pulse()
            except Exception as e:
                log.exception("Pulse failed: %s", e)
            await asyncio.sleep(PULSE_SECONDS)

    async def _pulse(self):
        # Fetch all running configs
        configs = await self.db.bot_configs.find({"running": True}, {"_id": 0}).to_list(500)
        if not configs:
            return

        # Union of all scanned symbols → tick paper market once
        all_symbols = set()
        for c in configs:
            # Always scan the full HL spot universe when possible
            try:
                from hyperliquid_service import _get_spot_name_map
                net = "mainnet"
                m = _get_spot_name_map(net)
                syms = sorted(m.keys()) if m else (c.get("scanned_pairs") or [])
            except Exception:
                syms = c.get("scanned_pairs") or []
            c["_resolved_pairs"] = syms
            all_symbols.update(syms)
        paper_market.tick_all(list(all_symbols))

        for c in configs:
            try:
                cfg_obj = BotConfig(**{k: v for k, v in c.items() if k != "_resolved_pairs"})
                if c.get("_resolved_pairs"):
                    cfg_obj.scanned_pairs = c["_resolved_pairs"]
                # LIVE MODE: reconcile DB open positions with actual HL wallet each pulse.
                # This keeps the Dashboard "Open Positions" list in real-time sync with HL,
                # auto-force-closing any position that disappeared (manual sell on HL UI,
                # rejected fill that never actually opened, etc.). Silent no-op when all match.
                if cfg_obj.mode == "live":
                    await self._auto_reconcile(cfg_obj.user_id)
                await self._process_user(cfg_obj)
            except Exception as e:
                log.exception("Process user failed: %s", e)

    async def _auto_reconcile(self, user_id: str):
        """Silent per-pulse reconcile against HL wallet — see reconcile.reconcile_user."""
        try:
            creds = await self.db.hl_credentials.find_one({"user_id": user_id}, {"_id": 0})
            if not creds:
                return
            from reconcile import reconcile_user
            await reconcile_user(
                self.db, user_id,
                creds["main_address"], creds.get("network", "mainnet"),
                auto_close=True, write_alert=True,
            )
        except Exception as e:
            log.warning("auto-reconcile failed for %s: %s", user_id, e)

    async def _get_prices(self, cfg: BotConfig) -> Dict[str, float]:
        # Paper mode uses simulator; live uses HL mids (cached ~4s)
        if cfg.mode == "paper":
            return paper_market.all_prices(cfg.scanned_pairs)
        try:
            from hyperliquid_service import get_live_mids
            creds = await self.db.hl_credentials.find_one({"user_id": cfg.user_id}, {"_id": 0})
            network = (creds or {}).get("network", "mainnet")
            live = get_live_mids(network)
            out = {}
            missing = []
            for s in cfg.scanned_pairs:
                if s.upper() in live:
                    out[s] = live[s.upper()]
                else:
                    missing.append(s)
            if missing:
                # Fill any missing symbol with paper simulator to avoid blocking the pulse
                for s in missing:
                    out[s] = paper_market.get_price(s)
            return out
        except Exception as e:
            log.warning("Live price fetch fallback to paper for %s: %s", cfg.user_id, e)
            return paper_market.all_prices(cfg.scanned_pairs)

    async def _get_candles(self, symbol: str, cfg: BotConfig) -> List[Dict]:
        # Live mode: fetch real Hyperliquid 1m candles (cached ~55s). Falls back to
        # paper simulator on any failure/unknown symbol so the pulse never stalls.
        if cfg.mode == "live":
            try:
                from hyperliquid_service import get_live_candles
                creds = await self.db.hl_credentials.find_one({"user_id": cfg.user_id}, {"_id": 0})
                network = (creds or {}).get("network", "mainnet")
                live = get_live_candles(network, symbol, interval="1m", lookback_minutes=240)
                if live and len(live) >= 60:
                    return live
            except Exception as e:
                log.warning("live candles fetch failed for %s: %s", symbol, e)
        return paper_market.get_candles(symbol, limit=200)

    async def _paper_state(self, user_id: str) -> PaperState:
        doc = await self.db.paper_states.find_one({"user_id": user_id}, {"_id": 0})
        if not doc:
            return None
        return PaperState(**doc)

    async def _write_alert(self, user_id: str, level: str, message: str):
        a = AlertItem(user_id=user_id, level=level, message=message)
        d = a.model_dump()
        d["timestamp"] = d["timestamp"].isoformat()
        await self.db.alerts.insert_one(d)

    async def _record_trade(self, user_id: str, symbol: str, side: str, qty: float, price: float, reason: str, mode: str):
        t = TradeLogEntry(
            user_id=user_id,
            symbol=symbol,
            side=side,
            qty=qty,
            price=price,
            usdc_value=qty * price,
            reason=reason,
            mode=mode,
        )
        d = t.model_dump()
        d["timestamp"] = d["timestamp"].isoformat()
        await self.db.trade_log.insert_one(d)

    async def _record_equity(self, user_id: str, equity: float, reserve: float, deployed: float):
        e = EquityPoint(user_id=user_id, equity_usdc=equity, reserve_usdc=reserve, deployed_usdc=deployed)
        d = e.model_dump()
        d["timestamp"] = d["timestamp"].isoformat()
        await self.db.equity_curve.insert_one(d)

    async def _process_user(self, cfg: BotConfig):
        prices = await self._get_prices(cfg)

        # Fetch open positions
        open_positions_docs = await self.db.positions.find(
            {"user_id": cfg.user_id, "status": "open"}, {"_id": 0}
        ).to_list(100)
        open_positions = [Position(**p) for p in open_positions_docs]

        # --- 1. Manage existing positions ---
        for pos in open_positions:
            price = prices.get(pos.symbol)
            if price is None:
                continue
            # Trailing high update
            new_trailing = max(pos.trailing_high or pos.entry_price, price)
            update = {"trailing_high": new_trailing}
            exit_reason = None
            # Stop-loss
            if price <= pos.stop_loss:
                exit_reason = f"Stop-loss hit at {price:.4f}"
            # Take-profit
            elif pos.take_profit and price >= pos.take_profit:
                exit_reason = f"Take-profit hit at {price:.4f}"
            # Trailing stop
            elif cfg.trailing_stop_pct and new_trailing > pos.entry_price:
                trail_stop = new_trailing * (1 - cfg.trailing_stop_pct / 100)
                if price <= trail_stop:
                    exit_reason = f"Trailing stop hit at {price:.4f}"
            # Time-based exit
            elif cfg.time_exit_hours:
                # entry_time may come back as str from mongo
                et = pos.entry_time
                if isinstance(et, str):
                    et = datetime.fromisoformat(et)
                if et.tzinfo is None:
                    et = et.replace(tzinfo=timezone.utc)
                age_h = (utcnow() - et).total_seconds() / 3600
                if age_h >= cfg.time_exit_hours and price <= pos.entry_price:
                    exit_reason = f"Time exit after {age_h:.1f}h flat/unprofitable"

            if exit_reason:
                await self._close_position(pos, price, exit_reason, cfg)
            else:
                await self.db.positions.update_one({"id": pos.id}, {"$set": update})

        # --- 2. Compute deployed capital & reserve ---
        open_positions_docs = await self.db.positions.find(
            {"user_id": cfg.user_id, "status": "open"}, {"_id": 0}
        ).to_list(100)
        open_positions = [Position(**p) for p in open_positions_docs]

        deployed_val = 0.0
        for pos in open_positions:
            p = prices.get(pos.symbol, pos.entry_price)
            deployed_val += pos.qty * p

        # Reserve/available
        if cfg.mode == "paper":
            ps = await self._paper_state(cfg.user_id)
            reserve = ps.usdc_balance if ps else 0.0
            equity = reserve + deployed_val
        else:
            # Live: for MVP, treat allocated_usdc as reserve pool; deployed tracked internally
            reserve = max(cfg.allocated_usdc - deployed_val, 0.0)
            equity = cfg.allocated_usdc  # baseline; PnL tracked from trade log realized+unrealized

        await self._record_equity(cfg.user_id, equity, reserve, deployed_val)

        # --- 3. Look for new entries ---
        max_deploy = cfg.allocated_usdc * (cfg.max_deployed_pct / 100)
        room_slots = cfg.max_concurrent_positions - len(open_positions)
        room_usd = max_deploy - deployed_val

        if room_slots <= 0 or room_usd <= 5:
            return

        held_symbols = {p.symbol for p in open_positions}
        cfg_dict = cfg.model_dump()

        # Optional 24h-volume liquidity filter (0 = disabled)
        vol_map: Dict[str, float] = {}
        min_vol = float(getattr(cfg, "min_24h_volume_usdc", 0.0) or 0.0)
        if min_vol > 0:
            try:
                from hyperliquid_service import get_volume_map
                creds = await self.db.hl_credentials.find_one({"user_id": cfg.user_id}, {"_id": 0})
                network = (creds or {}).get("network", "mainnet")
                vol_map = get_volume_map(network)
            except Exception as e:
                log.warning("volume map fetch failed: %s", e)

        for sym in cfg.scanned_pairs:
            if room_slots <= 0 or room_usd <= 5:
                break
            if sym in held_symbols:
                continue
            # Liquidity filter: skip pairs with insufficient 24h volume
            if min_vol > 0 and vol_map.get(sym.upper(), 0.0) < min_vol:
                continue
            # Skip pairs recently rejected as illiquid (see _open_position ladder)
            if cfg.mode == "live" and self._in_cooldown(cfg.user_id, sym):
                continue
            candles = await self._get_candles(sym, cfg)
            sig = indicators.evaluate_signal(candles, cfg_dict)
            if not sig["signal"]:
                continue
            price = prices.get(sym)
            if not price or price <= 0:
                continue
            # Position sizing
            pos_size_usd = min(
                cfg.allocated_usdc * (cfg.max_position_pct / 100),
                room_usd,
                reserve,
            )
            if pos_size_usd < 5:  # dust check
                continue
            qty = pos_size_usd / price
            stop_loss = price * (1 - cfg.stop_loss_pct / 100)
            take_profit = price * (1 + cfg.take_profit_pct / 100) if cfg.take_profit_pct else None
            reason = "; ".join(sig["reasons"])
            await self._open_position(cfg, sym, qty, price, stop_loss, take_profit, reason)
            room_slots -= 1
            room_usd -= pos_size_usd
            reserve -= pos_size_usd

    # -------- Illiquid-pair cooldown helpers --------
    def _in_cooldown(self, user_id: str, symbol: str) -> bool:
        import time as _t
        until = self._illiquid_cooldowns.get((user_id, symbol))
        if until is None:
            return False
        if _t.monotonic() >= until:
            self._illiquid_cooldowns.pop((user_id, symbol), None)
            return False
        return True

    def _set_cooldown(self, user_id: str, symbol: str):
        import time as _t
        self._illiquid_cooldowns[(user_id, symbol)] = _t.monotonic() + self.ILLIQUID_COOLDOWN_S

    @staticmethod
    def _is_liquidity_error(err: str) -> bool:
        if not err:
            return False
        e = err.lower()
        return ("immediately match" in e) or ("resting orders" in e)

    async def _open_position(self, cfg: BotConfig, symbol: str, qty: float, price: float, stop_loss: float, take_profit: Optional[float], reason: str):
        # Paper: decrement paper cash. Live: place spot market buy.
        if cfg.mode == "live":
            try:
                from hyperliquid_service import place_spot_market, resolve_spot_name, parse_order_result
                creds = await self.db.hl_credentials.find_one({"user_id": cfg.user_id}, {"_id": 0})
                if not creds:
                    await self._write_alert(cfg.user_id, "warning", f"Live entry aborted for {symbol}: no HL credentials")
                    return
                coin = resolve_spot_name(creds.get("network", "mainnet"), symbol) or f"{symbol}/USDC"

                # Retry with progressively wider slippage for thin-book pairs.
                filled = False
                parsed = None
                last_err = None
                for slip in self.LIVE_SLIPPAGE_LADDER:
                    res = place_spot_market(
                        creds["main_address"], creds["encrypted_agent_key"],
                        creds.get("network", "mainnet"),
                        coin, True, qty, slippage=slip,
                    )
                    parsed = parse_order_result(res)
                    if parsed["filled"]:
                        filled = True
                        break
                    last_err = parsed.get("error") or "no fill status returned"
                    # Only retry on liquidity errors; hard errors (auth, size, funds) fail fast.
                    if not self._is_liquidity_error(last_err):
                        break

                if not filled:
                    # Wallet-auth hard error → auto-pause bot to stop API spam.
                    if last_err and ("User or API Wallet" in last_err or "does not exist" in last_err):
                        await self._write_alert(cfg.user_id, "danger", f"Live buy {symbol} rejected: {last_err}")
                        await self.db.bot_configs.update_one(
                            {"user_id": cfg.user_id},
                            {"$set": {"running": False, "updated_at": utcnow().isoformat()}},
                        )
                        await self._write_alert(
                            cfg.user_id, "danger",
                            "Bot auto-paused: your API Wallet is not approved on Hyperliquid. "
                            "Go to https://app.hyperliquid.xyz → More → API and approve the agent wallet."
                        )
                        return

                    # Liquidity: put the pair on cooldown so we stop hammering it.
                    if self._is_liquidity_error(last_err):
                        self._set_cooldown(cfg.user_id, symbol)
                        await self._write_alert(
                            cfg.user_id, "warning",
                            f"Live buy {symbol} skipped: thin order book (tried {int(self.LIVE_SLIPPAGE_LADDER[-1]*100)}% slippage). "
                            f"Pair cooling down for {self.ILLIQUID_COOLDOWN_S // 60} min."
                        )
                    else:
                        await self._write_alert(cfg.user_id, "danger", f"Live buy {symbol} rejected: {last_err}")
                    return

                # Use the actual fill data when available so DB reflects reality
                if parsed["filled_sz"] > 0:
                    qty = parsed["filled_sz"]
                if parsed["avg_px"] > 0:
                    price = parsed["avg_px"]
            except Exception as e:
                await self._write_alert(cfg.user_id, "danger", f"Live buy exception {symbol}: {e}")
                return
        else:
            # paper cash decrement
            cost = qty * price
            r = await self.db.paper_states.update_one(
                {"user_id": cfg.user_id, "usdc_balance": {"$gte": cost}},
                {"$inc": {"usdc_balance": -cost}},
            )
            if r.modified_count == 0:
                return

        pos = Position(
            user_id=cfg.user_id,
            symbol=symbol,
            qty=qty,
            entry_price=price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            trailing_high=price,
            entry_reason=reason,
            mode=cfg.mode,
        )
        d = pos.model_dump()
        d["entry_time"] = d["entry_time"].isoformat()
        await self.db.positions.insert_one(d)
        await self._record_trade(cfg.user_id, symbol, "BUY", qty, price, reason, cfg.mode)
        await self._write_alert(cfg.user_id, "info", f"Opened {symbol} @ {price:.4f} — {reason}")

    async def _close_position(self, pos: Position, price: float, reason: str, cfg: BotConfig):
        proceeds = pos.qty * price
        if cfg.mode == "live":
            try:
                from hyperliquid_service import place_spot_market, resolve_spot_name, parse_order_result
                creds = await self.db.hl_credentials.find_one({"user_id": pos.user_id}, {"_id": 0})
                if creds:
                    network = creds.get("network", "mainnet")
                    coin = resolve_spot_name(network, pos.symbol) or f"{pos.symbol}/USDC"

                    # Slippage ladder — sells face the same thin-book risk on rejects.
                    filled = False
                    parsed = None
                    last_err = None
                    for slip in self.LIVE_SLIPPAGE_LADDER:
                        res = place_spot_market(
                            creds["main_address"], creds["encrypted_agent_key"], network,
                            coin, False, pos.qty, slippage=slip,
                        )
                        parsed = parse_order_result(res)
                        if parsed["filled"]:
                            filled = True
                            break
                        last_err = parsed.get("error") or "no fill"
                        if not self._is_liquidity_error(last_err):
                            break

                    if not filled:
                        # Leave position OPEN so we retry on next pulse; do not fabricate a close.
                        await self._write_alert(
                            pos.user_id, "danger",
                            f"Live sell {pos.symbol} rejected ({last_err}). Position kept open; will retry."
                        )
                        return
                    if parsed["avg_px"] > 0:
                        price = parsed["avg_px"]
                        proceeds = pos.qty * price
            except Exception as e:
                await self._write_alert(pos.user_id, "danger",
                                        f"Live sell exception {pos.symbol}: {e}. Position kept open; will retry.")
                return
        else:
            await self.db.paper_states.update_one(
                {"user_id": pos.user_id}, {"$inc": {"usdc_balance": proceeds}}
            )
        pnl = (price - pos.entry_price) * pos.qty
        await self.db.positions.update_one(
            {"id": pos.id},
            {"$set": {
                "status": "closed",
                "exit_price": price,
                "exit_time": utcnow().isoformat(),
                "exit_reason": reason,
                "realized_pnl_usdc": pnl,
            }},
        )
        await self._record_trade(pos.user_id, pos.symbol, "SELL", pos.qty, price, reason, cfg.mode)
        level = "success" if pnl >= 0 else "warning"
        if "Stop-loss" in reason:
            level = "danger"
        await self._write_alert(
            pos.user_id, level, f"Closed {pos.symbol} @ {price:.4f} — {reason} — PnL {pnl:+.2f} USDC"
        )


# ------------- Backtesting -------------
def run_backtest(cfg: Dict, symbol: str, days: int = 30) -> Dict:
    """Simple long-only backtest using generated historical hourly candles."""
    candles = paper_market.generate_backtest_series(symbol, days)
    equity = cfg.get("allocated_usdc", 1000.0)
    start = equity
    max_equity = equity
    max_dd = 0.0
    losing_streak = 0
    max_losing_streak = 0
    trades = []
    position = None
    for i in range(60, len(candles)):
        window = candles[: i + 1]
        price = window[-1]["c"]
        if position:
            # exit checks
            exit_reason = None
            if price <= position["stop"]:
                exit_reason = "stop-loss"
            elif position.get("tp") and price >= position["tp"]:
                exit_reason = "take-profit"
            if exit_reason:
                pnl = (price - position["entry"]) * position["qty"]
                equity += pnl
                trades.append({"pnl": pnl, "reason": exit_reason, "entry": position["entry"], "exit": price})
                if pnl < 0:
                    losing_streak += 1
                    max_losing_streak = max(max_losing_streak, losing_streak)
                else:
                    losing_streak = 0
                position = None
        else:
            sig = indicators.evaluate_signal(window, cfg)
            if sig["signal"]:
                size_usd = equity * (cfg["max_position_pct"] / 100)
                qty = size_usd / price
                position = {
                    "entry": price,
                    "qty": qty,
                    "stop": price * (1 - cfg["stop_loss_pct"] / 100),
                    "tp": price * (1 + cfg["take_profit_pct"] / 100) if cfg.get("take_profit_pct") else None,
                    "reasons": sig["reasons"],
                }
        # mark-to-market equity for DD
        mtm = equity + (position["qty"] * (price - position["entry"]) if position else 0)
        max_equity = max(max_equity, mtm)
        dd = (max_equity - mtm) / max_equity * 100 if max_equity > 0 else 0
        max_dd = max(max_dd, dd)

    total_pnl = equity - start
    return {
        "symbol": symbol,
        "days": days,
        "start_equity": start,
        "end_equity": round(equity, 2),
        "total_pnl": round(total_pnl, 2),
        "total_return_pct": round(total_pnl / start * 100, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "max_losing_streak": max_losing_streak,
        "trades": len(trades),
        "trade_details": trades[-50:],
    }
