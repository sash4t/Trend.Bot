"""Position reconciliation helper.

Shared between the manual POST /api/positions/reconcile endpoint and the
BotEngine pulse loop so live-mode holdings stay in sync with the actual
Hyperliquid spot wallet in real time.

A "ghost" is a DB open position whose actual coin balance on Hyperliquid
is < 5% of the expected qty (accounts for tiny rounding / partial fills).
When auto_close=True, ghosts are force-closed in the DB with
`exit_reason='GHOST RECONCILED (not held on HL)'` and PnL=0, and a
warning alert is emitted.
"""
from __future__ import annotations
from typing import Dict, List, Any

from models import utcnow, new_id


GHOST_QTY_TOLERANCE = 0.05  # actual < expected * this ratio -> ghost


async def reconcile_user(
    db: Any,
    user_id: str,
    main_address: str,
    network: str,
    auto_close: bool = True,
    write_alert: bool = True,
) -> Dict:
    """Match DB open positions for `user_id` against real HL spot balances.

    Returns {checked, ghosts: [{id,symbol,expected_qty,actual_qty,entry_price}], closed}.
    Safe to call every pulse — get_spot_balances_cached has its own TTL.
    """
    from hyperliquid_service import get_spot_balances_cached

    balances = get_spot_balances_cached(main_address, network)
    bal_by_coin: Dict[str, float] = {}
    for b in balances:
        try:
            bal_by_coin[str(b.get("coin", "")).upper()] = float(b.get("total") or 0)
        except (TypeError, ValueError):
            continue

    open_docs: List[Dict] = await db.positions.find(
        {"user_id": user_id, "status": "open"}, {"_id": 0}
    ).to_list(200)

    ghosts: List[Dict] = []
    for p in open_docs:
        sym = str(p.get("symbol", "")).upper()
        expected_qty = float(p.get("qty") or 0)
        actual = bal_by_coin.get(sym, 0.0)
        if expected_qty > 0 and actual < expected_qty * GHOST_QTY_TOLERANCE:
            ghosts.append({
                "id": p["id"], "symbol": p["symbol"],
                "expected_qty": expected_qty, "actual_qty": actual,
                "entry_price": p["entry_price"],
            })

    closed = 0
    if auto_close and ghosts:
        now_iso = utcnow().isoformat()
        for g in ghosts:
            # Update-if-still-open makes the flip idempotent across concurrent
            # reconcile callers (pulse + dashboard poll may both see the ghost).
            r = await db.positions.update_one(
                {"id": g["id"], "status": "open"},
                {"$set": {
                    "status": "closed", "exit_price": g["entry_price"],
                    "exit_time": now_iso,
                    "exit_reason": "GHOST RECONCILED (not held on HL)",
                    "realized_pnl_usdc": 0.0,
                }},
            )
            if r.modified_count == 0:
                continue  # another reconcile already handled this position
            await db.trade_log.insert_one({
                "id": new_id("trd_"), "user_id": user_id,
                "symbol": g["symbol"], "side": "SELL",
                "qty": g["expected_qty"], "price": g["entry_price"],
                "usdc_value": 0.0, "reason": "GHOST RECONCILED",
                "mode": "live", "timestamp": now_iso,
            })
            closed += 1
        if write_alert and closed > 0:
            await db.alerts.insert_one({
                "id": new_id("alt_"), "user_id": user_id, "level": "warning",
                "message": f"Auto-sync: {closed} position(s) not held on Hyperliquid were force-closed.",
                "timestamp": now_iso,
            })

    return {"checked": len(open_docs), "ghosts": ghosts, "closed": closed}
