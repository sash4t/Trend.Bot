"""FastAPI server for the Hyperliquid trend-following trading bot."""
import os
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, List

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, APIRouter, HTTPException, Cookie, Header, Response, Depends, Request
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

# import local modules after env loaded
from models import (  # noqa: E402
    User, UserSession, HLCredentials, HLCredentialsIn, BotConfig,
    PaperState, utcnow, new_id
)
from security import encrypt  # noqa: E402
from bot_engine import BotEngine, run_backtest  # noqa: E402
from hyperliquid_service import validate_credentials, get_spot_balances, get_spot_balances_cached, get_trending, ensure_ws, get_live_mids  # noqa: E402
import paper_market  # noqa: E402
from presets import list_presets, get_preset  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

engine = BotEngine(db)

log = logging.getLogger("server")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine.start()
    yield
    await engine.stop()
    client.close()


app = FastAPI(lifespan=lifespan)
api = APIRouter(prefix="/api")


# =============== AUTH ===============
EMERGENT_SESSION_URL = "https://demobackend.emergentagent.com/auth/v1/env/oauth/session-data"


class SessionExchangeIn(BaseModel):
    session_id: str


async def get_current_user(
    request: Request,
    session_token: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
) -> User:
    token = session_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    sess = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not sess:
        raise HTTPException(status_code=401, detail="Invalid session")
    exp = sess["expires_at"]
    if isinstance(exp, str):
        exp = datetime.fromisoformat(exp)
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Session expired")
    user_doc = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})
    if not user_doc:
        raise HTTPException(status_code=401, detail="User not found")
    return User(**user_doc)


@api.post("/auth/session")
async def exchange_session(body: SessionExchangeIn, response: Response):
    async with httpx.AsyncClient(timeout=15) as http:
        r = await http.get(EMERGENT_SESSION_URL, headers={"X-Session-ID": body.session_id})
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="Session exchange failed")
    data = r.json()
    email = data["email"]
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    if existing:
        user_id = existing["user_id"]
        await db.users.update_one(
            {"user_id": user_id},
            {"$set": {"name": data.get("name", existing.get("name", "")),
                       "picture": data.get("picture", "")}}
        )
    else:
        user_id = f"user_{new_id()}"
        u = User(user_id=user_id, email=email, name=data.get("name", ""), picture=data.get("picture", ""))
        doc = u.model_dump()
        doc["created_at"] = doc["created_at"].isoformat()
        await db.users.insert_one(doc)
    session_token = data["session_token"]
    expires = utcnow() + timedelta(days=7)
    await db.user_sessions.insert_one({
        "user_id": user_id,
        "session_token": session_token,
        "expires_at": expires.isoformat(),
        "created_at": utcnow().isoformat(),
    })
    response.set_cookie(
        key="session_token", value=session_token, httponly=True,
        secure=True, samesite="none", path="/", max_age=7 * 24 * 3600,
    )
    user_doc = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    return {"user": user_doc, "session_token": session_token}


@api.get("/auth/me")
async def me(user: User = Depends(get_current_user)):
    return user.model_dump()


@api.post("/auth/logout")
async def logout(response: Response, session_token: Optional[str] = Cookie(default=None)):
    if session_token:
        await db.user_sessions.delete_one({"session_token": session_token})
    response.delete_cookie("session_token", path="/")
    return {"ok": True}


# =============== HL CREDENTIALS ===============
@api.get("/hl/credentials")
async def get_credentials(user: User = Depends(get_current_user)):
    doc = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0, "encrypted_agent_key": 0})
    return {"connected": bool(doc), "credentials": doc}


@api.post("/hl/credentials")
async def save_credentials(body: HLCredentialsIn, user: User = Depends(get_current_user)):
    check = validate_credentials(body.main_address, body.agent_private_key, body.network)
    if not check["ok"]:
        raise HTTPException(status_code=400, detail=f"Invalid credentials: {check['error']}")
    enc = encrypt(body.agent_private_key)
    creds = HLCredentials(
        user_id=user.user_id, main_address=body.main_address,
        encrypted_agent_key=enc, network=body.network,
    )
    doc = creds.model_dump()
    doc["created_at"] = doc["created_at"].isoformat()
    await db.hl_credentials.replace_one({"user_id": user.user_id}, doc, upsert=True)
    return {"ok": True, "agent_address": check["agent_address"]}


@api.delete("/hl/credentials")
async def delete_credentials(user: User = Depends(get_current_user)):
    await db.hl_credentials.delete_one({"user_id": user.user_id})
    return {"ok": True}


# =============== BOT CONFIG ===============
class BotConfigIn(BaseModel):
    allocated_usdc: Optional[float] = None
    max_position_pct: Optional[float] = None
    max_concurrent_positions: Optional[int] = None
    stop_loss_pct: Optional[float] = None
    take_profit_pct: Optional[float] = None
    trailing_stop_pct: Optional[float] = None
    max_deployed_pct: Optional[float] = None
    ema_fast: Optional[int] = None
    ema_slow: Optional[int] = None
    rsi_period: Optional[int] = None
    rsi_threshold: Optional[float] = None
    atr_period: Optional[int] = None
    atr_min: Optional[float] = None
    time_exit_hours: Optional[int] = None
    min_24h_volume_usdc: Optional[float] = None
    scanned_pairs: Optional[List[str]] = None
    mode: Optional[str] = None


async def _get_or_create_config(user_id: str) -> BotConfig:
    doc = await db.bot_configs.find_one({"user_id": user_id}, {"_id": 0})
    if doc:
        return BotConfig(**doc)
    cfg = BotConfig(user_id=user_id)
    d = cfg.model_dump()
    d["updated_at"] = d["updated_at"].isoformat()
    await db.bot_configs.insert_one(d)
    # ensure paper state
    ps = PaperState(user_id=user_id, usdc_balance=cfg.allocated_usdc, initial_balance=cfg.allocated_usdc)
    pd = ps.model_dump()
    pd["updated_at"] = pd["updated_at"].isoformat()
    await db.paper_states.replace_one({"user_id": user_id}, pd, upsert=True)
    return cfg


@api.get("/bot/config")
async def get_config(user: User = Depends(get_current_user)):
    cfg = await _get_or_create_config(user.user_id)
    return cfg.model_dump()


@api.put("/bot/config")
async def update_config(body: BotConfigIn, user: User = Depends(get_current_user)):
    # Require positions to be flat if changing risk while running
    updates = {k: v for k, v in body.model_dump(exclude_none=True).items()}
    current = await _get_or_create_config(user.user_id)
    open_count = await db.positions.count_documents({"user_id": user.user_id, "status": "open"})
    risky = {"stop_loss_pct", "take_profit_pct", "trailing_stop_pct", "max_position_pct",
             "max_concurrent_positions", "max_deployed_pct", "allocated_usdc"}
    if open_count > 0 and current.running and (set(updates.keys()) & risky):
        raise HTTPException(status_code=409, detail="Close open positions or pause the bot before changing risk limits")
    updates["updated_at"] = utcnow().isoformat()
    await db.bot_configs.update_one({"user_id": user.user_id}, {"$set": updates})
    # Sync paper allocation if changed
    if "allocated_usdc" in updates:
        ps = await db.paper_states.find_one({"user_id": user.user_id}, {"_id": 0})
        if ps and open_count == 0:
            await db.paper_states.update_one(
                {"user_id": user.user_id},
                {"$set": {"usdc_balance": updates["allocated_usdc"],
                          "initial_balance": updates["allocated_usdc"],
                          "updated_at": utcnow().isoformat()}}
            )
    cfg = await _get_or_create_config(user.user_id)
    return cfg.model_dump()


@api.get("/bot/presets")
async def bot_presets(user: User = Depends(get_current_user)):
    return list_presets()


class PresetIn(BaseModel):
    key: str


@api.post("/bot/preset")
async def apply_preset(body: PresetIn, user: User = Depends(get_current_user)):
    preset = get_preset(body.key)
    if not preset:
        raise HTTPException(status_code=404, detail=f"Unknown preset '{body.key}'")
    current = await _get_or_create_config(user.user_id)
    open_count = await db.positions.count_documents({"user_id": user.user_id, "status": "open"})
    if open_count > 0 and current.running:
        raise HTTPException(status_code=409, detail="Close open positions or pause the bot before applying a preset")
    updates = dict(preset["fields"])
    updates["updated_at"] = utcnow().isoformat()
    updates["active_preset"] = body.key
    await db.bot_configs.update_one({"user_id": user.user_id}, {"$set": updates})
    cfg = await _get_or_create_config(user.user_id)
    return {"applied": body.key, "config": cfg.model_dump()}


@api.post("/bot/start")
async def start_bot(user: User = Depends(get_current_user)):
    cfg = await _get_or_create_config(user.user_id)
    if cfg.mode == "live":
        creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
        if not creds:
            raise HTTPException(status_code=400, detail="Add Hyperliquid credentials before starting live mode")
    await db.bot_configs.update_one({"user_id": user.user_id}, {"$set": {"running": True, "updated_at": utcnow().isoformat()}})
    await db.alerts.insert_one({
        "id": new_id("alt_"), "user_id": user.user_id,
        "level": "success", "message": f"Bot started in {cfg.mode} mode",
        "timestamp": utcnow().isoformat(),
    })
    return {"running": True}


@api.post("/bot/pause")
async def pause_bot(user: User = Depends(get_current_user)):
    await db.bot_configs.update_one({"user_id": user.user_id}, {"$set": {"running": False, "updated_at": utcnow().isoformat()}})
    await db.alerts.insert_one({
        "id": new_id("alt_"), "user_id": user.user_id,
        "level": "warning", "message": "Bot paused",
        "timestamp": utcnow().isoformat(),
    })
    return {"running": False}


@api.post("/bot/kill-switch")
async def kill_switch(user: User = Depends(get_current_user)):
    """Sell all open positions to USDC & pause the bot."""
    cfg = await _get_or_create_config(user.user_id)
    open_docs = await db.positions.find({"user_id": user.user_id, "status": "open"}, {"_id": 0}).to_list(200)
    from models import Position as PosModel
    prices = paper_market.all_prices([p["symbol"] for p in open_docs] or ["BTC"])
    closed = 0
    for p in open_docs:
        pos = PosModel(**p)
        price = prices.get(pos.symbol, pos.entry_price)
        proceeds = pos.qty * price
        if cfg.mode == "paper":
            await db.paper_states.update_one({"user_id": user.user_id}, {"$inc": {"usdc_balance": proceeds}})
        else:
            try:
                from hyperliquid_service import place_spot_market, resolve_spot_name
                creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
                if creds:
                    network = creds.get("network", "mainnet")
                    coin = resolve_spot_name(network, pos.symbol) or f"{pos.symbol}/USDC"
                    place_spot_market(
                        creds["main_address"], creds["encrypted_agent_key"], network,
                        coin, False, pos.qty
                    )
            except Exception as e:
                log.warning("kill-switch live sell failed %s: %s", pos.symbol, e)
        pnl = (price - pos.entry_price) * pos.qty
        await db.positions.update_one(
            {"id": pos.id},
            {"$set": {"status": "closed", "exit_price": price,
                      "exit_time": utcnow().isoformat(),
                      "exit_reason": "KILL SWITCH", "realized_pnl_usdc": pnl}}
        )
        await db.trade_log.insert_one({
            "id": new_id("trd_"), "user_id": user.user_id, "symbol": pos.symbol,
            "side": "SELL", "qty": pos.qty, "price": price,
            "usdc_value": pos.qty * price, "reason": "KILL SWITCH",
            "mode": cfg.mode, "timestamp": utcnow().isoformat(),
        })
        closed += 1
    await db.bot_configs.update_one({"user_id": user.user_id}, {"$set": {"running": False}})
    await db.alerts.insert_one({
        "id": new_id("alt_"), "user_id": user.user_id,
        "level": "danger", "message": f"KILL SWITCH: closed {closed} position(s) & paused bot",
        "timestamp": utcnow().isoformat(),
    })
    return {"closed": closed}


@api.post("/positions/{position_id}/close")
async def close_position(position_id: str, force: bool = False, user: User = Depends(get_current_user)):
    """Manually close a single open position at market price.

    Query params:
      force=true  → skip the Hyperliquid sell (used to clear ghost/reconciled positions).
                    Paper mode ignores this flag (no exchange call to skip).
    """
    cfg = await _get_or_create_config(user.user_id)
    p = await db.positions.find_one(
        {"id": position_id, "user_id": user.user_id, "status": "open"}, {"_id": 0}
    )
    if not p:
        raise HTTPException(status_code=404, detail="Open position not found")

    from models import Position as PosModel
    pos = PosModel(**p)

    # Resolve mark price
    price = None
    if cfg.mode == "live":
        try:
            creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
            net = (creds or {}).get("network", "mainnet")
            mids = get_live_mids(net)
            price = mids.get(pos.symbol.upper())
        except Exception:
            price = None
    if price is None:
        price = paper_market.get_price(pos.symbol) or pos.entry_price

    proceeds = pos.qty * price
    forced_close = False
    if cfg.mode == "paper":
        await db.paper_states.update_one(
            {"user_id": user.user_id},
            {"$inc": {"usdc_balance": proceeds},
             "$set": {"updated_at": utcnow().isoformat()}},
        )
    elif force:
        # Force-close: mark closed in DB only. Realized PnL = 0 (we don't know
        # whether the coin actually exists on HL, so we don't credit proceeds).
        forced_close = True
        proceeds = 0.0
    else:
        try:
            from hyperliquid_service import place_spot_market, resolve_spot_name, parse_order_result
            creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
            if not creds:
                raise HTTPException(status_code=400, detail="No Hyperliquid credentials configured")
            network = creds.get("network", "mainnet")
            coin = resolve_spot_name(network, pos.symbol) or f"{pos.symbol}/USDC"
            res = place_spot_market(
                creds["main_address"], creds["encrypted_agent_key"], network,
                coin, False, pos.qty
            )
            parsed = parse_order_result(res)
            if not parsed["filled"]:
                err = parsed.get("error") or "no fill"
                raise HTTPException(
                    status_code=502,
                    detail=f"Live sell rejected: {err}. Retry, or force-close in DB with ?force=true.",
                )
            if parsed["avg_px"] > 0:
                price = parsed["avg_px"]
                proceeds = pos.qty * price
        except HTTPException:
            raise
        except Exception as e:
            log.warning("manual close live sell failed %s: %s", pos.symbol, e)
            raise HTTPException(status_code=502, detail=f"Live sell failed: {e}")

    pnl = 0.0 if forced_close else (price - pos.entry_price) * pos.qty
    exit_reason = "FORCE CLOSED (DB ONLY)" if forced_close else "MANUAL CLOSE"
    await db.positions.update_one(
        {"id": pos.id},
        {"$set": {"status": "closed", "exit_price": price,
                  "exit_time": utcnow().isoformat(),
                  "exit_reason": exit_reason,
                  "realized_pnl_usdc": pnl}},
    )
    await db.trade_log.insert_one({
        "id": new_id("trd_"), "user_id": user.user_id, "symbol": pos.symbol,
        "side": "SELL", "qty": pos.qty, "price": price,
        "usdc_value": proceeds, "reason": exit_reason,
        "mode": cfg.mode, "timestamp": utcnow().isoformat(),
    })
    await db.alerts.insert_one({
        "id": new_id("alt_"), "user_id": user.user_id,
        "level": "warning" if forced_close else ("success" if pnl >= 0 else "warning"),
        "message": (f"Force-closed {pos.symbol} in DB only (no HL sell)"
                    if forced_close
                    else f"Manually closed {pos.symbol}: {pnl:+.2f} USDC @ {price:.4f}"),
        "timestamp": utcnow().isoformat(),
    })
    return {"ok": True, "symbol": pos.symbol, "exit_price": price,
            "realized_pnl_usdc": round(pnl, 2), "proceeds_usdc": round(proceeds, 2),
            "forced": forced_close}


class ReconcileIn(BaseModel):
    auto_close: bool = True  # if True, ghost positions are force-closed automatically


@api.post("/positions/reconcile")
async def reconcile_positions(body: ReconcileIn = ReconcileIn(), user: User = Depends(get_current_user)):
    """Match DB open positions against actual Hyperliquid spot balances.

    A position is a "ghost" if the wallet holds < 5% of the DB-recorded qty of the coin
    (accounts for tiny rounding). By default those ghosts are force-closed in the DB.
    Paper mode returns immediately (nothing to reconcile).
    """
    cfg = await _get_or_create_config(user.user_id)
    if cfg.mode != "live":
        return {"mode": cfg.mode, "checked": 0, "ghosts": [], "closed": 0,
                "note": "Reconcile only applies in LIVE mode."}
    creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
    if not creds:
        raise HTTPException(status_code=400, detail="No Hyperliquid credentials configured")
    network = creds.get("network", "mainnet")
    main_address = creds["main_address"]

    balances = get_spot_balances_cached(main_address, network)
    bal_by_coin = {}
    for b in balances:
        try:
            bal_by_coin[str(b.get("coin", "")).upper()] = float(b.get("total") or 0)
        except (TypeError, ValueError):
            continue

    open_docs = await db.positions.find(
        {"user_id": user.user_id, "status": "open"}, {"_id": 0}
    ).to_list(200)

    ghosts = []
    for p in open_docs:
        sym = str(p.get("symbol", "")).upper()
        expected_qty = float(p.get("qty") or 0)
        actual = bal_by_coin.get(sym, 0.0)
        if expected_qty > 0 and actual < expected_qty * 0.05:
            ghosts.append({
                "id": p["id"], "symbol": p["symbol"],
                "expected_qty": expected_qty, "actual_qty": actual,
                "entry_price": p["entry_price"],
            })

    closed = 0
    if body.auto_close and ghosts:
        now_iso = utcnow().isoformat()
        for g in ghosts:
            await db.positions.update_one(
                {"id": g["id"]},
                {"$set": {"status": "closed", "exit_price": g["entry_price"],
                          "exit_time": now_iso,
                          "exit_reason": "GHOST RECONCILED (not held on HL)",
                          "realized_pnl_usdc": 0.0}},
            )
            await db.trade_log.insert_one({
                "id": new_id("trd_"), "user_id": user.user_id,
                "symbol": g["symbol"], "side": "SELL",
                "qty": g["expected_qty"], "price": g["entry_price"],
                "usdc_value": 0.0, "reason": "GHOST RECONCILED",
                "mode": "live", "timestamp": now_iso,
            })
            closed += 1
        await db.alerts.insert_one({
            "id": new_id("alt_"), "user_id": user.user_id, "level": "warning",
            "message": f"Reconciled {closed} ghost position(s) with Hyperliquid. "
                       "These positions did not exist on HL and were force-closed in DB only.",
            "timestamp": now_iso,
        })

    return {"mode": cfg.mode, "checked": len(open_docs),
            "ghosts": ghosts, "closed": closed, "network": network}


# =============== DASHBOARD DATA ===============
@api.get("/dashboard/summary")
async def dashboard_summary(user: User = Depends(get_current_user)):
    cfg = await _get_or_create_config(user.user_id)
    open_docs = await db.positions.find({"user_id": user.user_id, "status": "open"}, {"_id": 0}).to_list(200)
    # Use live HL mids for open positions when in live mode
    syms = list(set([p["symbol"] for p in open_docs] + cfg.scanned_pairs[:5]))
    prices = {}
    if cfg.mode == "live":
        try:
            from hyperliquid_service import get_live_mids
            creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
            net = (creds or {}).get("network", "mainnet")
            live = get_live_mids(net)
            for s in syms:
                if s.upper() in live: prices[s] = live[s.upper()]
        except Exception: pass
    for s in syms:
        if s not in prices: prices[s] = paper_market.get_price(s)
    holdings = []
    deployed = 0.0
    unrealized = 0.0
    for p in open_docs:
        price = prices.get(p["symbol"], p["entry_price"])
        val = p["qty"] * price
        pnl = (price - p["entry_price"]) * p["qty"]
        deployed += val
        unrealized += pnl
        holdings.append({
            "id": p["id"], "symbol": p["symbol"], "qty": p["qty"],
            "entry_price": p["entry_price"], "current_price": price,
            "usdc_value": val, "unrealized_pnl": pnl,
            "stop_loss": p["stop_loss"], "take_profit": p.get("take_profit"),
            "entry_reason": p.get("entry_reason", ""),
        })
    # realized pnl total (excludes archived resets)
    agg = await db.positions.aggregate([
        {"$match": {"user_id": user.user_id, "status": "closed", "archived": {"$ne": True}}},
        {"$group": {"_id": None, "total": {"$sum": "$realized_pnl_usdc"}}}
    ]).to_list(1)
    realized = agg[0]["total"] if agg else 0.0

    if cfg.mode == "paper":
        ps = await db.paper_states.find_one({"user_id": user.user_id}, {"_id": 0})
        reserve = ps["usdc_balance"] if ps else cfg.allocated_usdc
        initial = ps["initial_balance"] if ps else cfg.allocated_usdc
        equity = reserve + deployed
    else:
        reserve = max(cfg.allocated_usdc - deployed, 0.0)
        initial = cfg.allocated_usdc
        equity = cfg.allocated_usdc + realized + unrealized

    return {
        "mode": cfg.mode,
        "running": cfg.running,
        "allocated_usdc": cfg.allocated_usdc,
        "initial_balance": initial,
        "reserve_usdc": round(reserve, 2),
        "deployed_usdc": round(deployed, 2),
        "equity_usdc": round(equity, 2),
        "realized_pnl": round(realized, 2),
        "unrealized_pnl": round(unrealized, 2),
        "holdings": holdings,
        "max_deployed_pct": cfg.max_deployed_pct,
        "max_concurrent": cfg.max_concurrent_positions,
    }


@api.get("/dashboard/equity")
async def equity_curve(user: User = Depends(get_current_user), limit: int = 500):
    docs = await db.equity_curve.find({"user_id": user.user_id}, {"_id": 0}).sort("timestamp", -1).to_list(limit)
    docs.reverse()
    return docs


@api.get("/dashboard/trades")
async def trades(user: User = Depends(get_current_user), limit: int = 100):
    docs = await db.trade_log.find({"user_id": user.user_id}, {"_id": 0}).sort("timestamp", -1).to_list(limit)
    return docs


@api.post("/dashboard/reset-realized-pnl")
async def reset_realized_pnl(user: User = Depends(get_current_user)):
    """Archive all closed positions and reset the equity curve baseline.

    - Realized PnL aggregate excludes archived docs, so this zeroes the counter.
    - Trade log is preserved (audit trail).
    - Open positions are untouched.
    """
    now_iso = utcnow().isoformat()
    res = await db.positions.update_many(
        {"user_id": user.user_id, "status": "closed", "archived": {"$ne": True}},
        {"$set": {"archived": True, "archived_at": now_iso}},
    )
    await db.equity_curve.delete_many({"user_id": user.user_id})
    await db.alerts.insert_one({
        "id": new_id("alt_"), "user_id": user.user_id, "level": "warning",
        "message": f"Realized PnL reset · {res.modified_count} closed position(s) archived",
        "timestamp": now_iso,
    })
    return {"ok": True, "archived": res.modified_count}


@api.get("/dashboard/alerts")
async def alerts(user: User = Depends(get_current_user), limit: int = 50):
    docs = await db.alerts.find({"user_id": user.user_id}, {"_id": 0}).sort("timestamp", -1).to_list(limit)
    return docs


async def _resolve_scanned_pairs(cfg) -> list:
    """Always scan the full HL USDC-quoted spot universe. Falls back to config's
    scanned_pairs (or a safe default) if the HL meta fetch fails."""
    try:
        network = "mainnet"
        if cfg.mode == "live":
            creds = await db.hl_credentials.find_one({"user_id": cfg.user_id}, {"_id": 0})
            if creds:
                network = creds.get("network", "mainnet")
        from hyperliquid_service import _get_spot_name_map
        m = _get_spot_name_map(network)
        if m:
            return sorted(m.keys())
    except Exception:
        pass
    return cfg.scanned_pairs or ["HYPE", "PURR", "PENGU", "FARTCOIN", "POPCAT"]


@api.get("/dashboard/signals")
async def signals(user: User = Depends(get_current_user)):
    cfg = await _get_or_create_config(user.user_id)
    from indicators import evaluate_signal
    out = []
    cfg_dict = cfg.model_dump()
    creds = None
    if cfg.mode == "live":
        creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
    pairs = cfg.scanned_pairs or ["HYPE", "PURR", "PENGU", "FARTCOIN", "POPCAT"]
    # Signals view is display-only; keep it snappy. The bot engine scans the full HL universe.
    for sym in pairs[:8]:
        candles = None
        price = None
        if cfg.mode == "live" and creds:
            try:
                from hyperliquid_service import get_live_candles, get_live_mids
                network = creds.get("network", "mainnet")
                candles = get_live_candles(network, sym, interval="1m", lookback_minutes=240)
                mids = get_live_mids(network)
                price = mids.get(sym.upper())
            except Exception:
                candles = None
        if not candles or len(candles) < 60:
            candles = paper_market.get_candles(sym, 200)
        if price is None:
            price = paper_market.get_price(sym)
        sig = evaluate_signal(candles, cfg_dict)
        out.append({
            "symbol": sym,
            "price": price,
            "signal": sig["signal"],
            "reasons": sig["reasons"],
            "diagnostics": sig["diagnostics"],
            "live_source": cfg.mode == "live" and creds is not None,
        })
    return out


@api.get("/hl/pairs")
async def list_hl_pairs(user: User = Depends(get_current_user), network: str = "mainnet"):
    """Return the list of USDC-quoted spot base symbols currently listed on Hyperliquid."""
    try:
        from hyperliquid_service import _get_spot_name_map
        m = _get_spot_name_map(network)
        return {"network": network, "pairs": sorted(m.keys())}
    except Exception as e:
        return {"network": network, "pairs": [], "error": str(e)}


@api.get("/hl/trending")
async def hl_trending(user: User = Depends(get_current_user), network: str = "mainnet", top: int = 15):
    return {"network": network, "trending": get_trending(network, top)}


@api.get("/hl/balance")
async def hl_balance(user: User = Depends(get_current_user)):
    """Return the live Hyperliquid spot balances for the connected wallet.

    Response:
      { connected, network, main_address, usdc, total_value_usdc, balances: [{coin, total, hold, mark_price, usdc_value}] }
    """
    creds = await db.hl_credentials.find_one({"user_id": user.user_id}, {"_id": 0})
    if not creds:
        return {"connected": False, "network": None, "main_address": None,
                "usdc": 0.0, "total_value_usdc": 0.0, "balances": []}
    network = creds.get("network", "mainnet")
    main_address = creds["main_address"]
    raw = get_spot_balances_cached(main_address, network)
    mids = {}
    try:
        mids = get_live_mids(network)
    except Exception:
        mids = {}
    usdc = 0.0
    total_value = 0.0
    out = []
    for b in raw:
        try:
            coin = b.get("coin") or ""
            total = float(b.get("total") or 0)
            hold = float(b.get("hold") or 0)
        except (TypeError, ValueError):
            continue
        if total <= 0:
            continue
        if coin.upper() == "USDC":
            usdc = total
            total_value += total
            out.append({"coin": coin, "total": total, "hold": hold,
                        "mark_price": 1.0, "usdc_value": total})
            continue
        mark = mids.get(coin.upper()) or 0.0
        val = total * mark if mark else 0.0
        total_value += val
        out.append({"coin": coin, "total": total, "hold": hold,
                    "mark_price": mark, "usdc_value": val})
    out.sort(key=lambda r: r["usdc_value"], reverse=True)
    return {
        "connected": True,
        "network": network,
        "main_address": main_address,
        "usdc": round(usdc, 2),
        "total_value_usdc": round(total_value, 2),
        "balances": out,
    }


class TopupIn(BaseModel):
    amount_usdc: float


@api.post("/bot/topup")
async def bot_topup(body: TopupIn, user: User = Depends(get_current_user)):
    if body.amount_usdc <= 0:
        raise HTTPException(status_code=400, detail="Amount must be > 0")
    cfg = await _get_or_create_config(user.user_id)
    new_alloc = cfg.allocated_usdc + body.amount_usdc
    await db.bot_configs.update_one(
        {"user_id": user.user_id},
        {"$set": {"allocated_usdc": new_alloc, "updated_at": utcnow().isoformat()}},
    )
    if cfg.mode == "paper":
        # Paper: also add to virtual USDC balance
        await db.paper_states.update_one(
            {"user_id": user.user_id},
            {"$inc": {"usdc_balance": body.amount_usdc},
             "$set": {"updated_at": utcnow().isoformat()}},
        )
    await db.alerts.insert_one({
        "id": new_id("alt_"), "user_id": user.user_id,
        "level": "success",
        "message": f"DCA top-up: +{body.amount_usdc:.2f} USDC. New allocation: {new_alloc:.2f} USDC",
        "timestamp": utcnow().isoformat(),
    })
    return {"ok": True, "allocated_usdc": new_alloc, "added": body.amount_usdc}


# =============== BACKTEST ===============
class BacktestIn(BaseModel):
    symbol: str = "BTC"
    days: int = 30


@api.post("/backtest")
async def backtest(body: BacktestIn, user: User = Depends(get_current_user)):
    cfg = await _get_or_create_config(user.user_id)
    result = run_backtest(cfg.model_dump(), body.symbol, body.days)
    return result


@api.get("/health")
async def health():
    return {"ok": True, "pulse_seconds": 5}


# =============== MOUNT ===============
app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
