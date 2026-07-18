"""Hyperliquid live trading service wrapper.

Uses hyperliquid-python-sdk. Provides:
- Authenticated exchange client (order placement) — requires encrypted agent key
- Public info client (mids, candles, spot meta) — no auth needed, shared per network
- TTL-cached candle & mids fetch so the 5s pulse doesn't hammer the API
"""
import logging
import time
from typing import Optional, List, Dict, Tuple
from threading import Lock
from eth_account import Account
from hyperliquid.exchange import Exchange
from hyperliquid.info import Info
from hyperliquid.utils import constants

from security import decrypt

log = logging.getLogger(__name__)


def _api_url(network: str) -> str:
    return constants.TESTNET_API_URL if network == "testnet" else constants.MAINNET_API_URL


# ------ WebSocket-streamed mids (sub-second updates) ------
_ws_info: Dict[str, Info] = {}
_ws_mids: Dict[str, Dict[str, float]] = {}  # network -> {hl_name: price}
_ws_last_msg: Dict[str, float] = {}
_ws_lock = Lock()


def _ws_callback(network: str):
    def _handle(msg):
        try:
            data = msg.get("data") or {}
            mids = data.get("mids") or {}
            if mids:
                parsed = {}
                for k, v in mids.items():
                    try:
                        parsed[k] = float(v)
                    except (TypeError, ValueError):
                        continue
                _ws_mids[network] = parsed
                _ws_last_msg[network] = time.time()
        except Exception as e:
            log.warning("WS callback error on %s: %s", network, e)
    return _handle


def ensure_ws(network: str):
    """Start a WS-subscribed Info client (once per network) that streams allMids."""
    with _ws_lock:
        if network in _ws_info:
            return
        try:
            info = Info(_api_url(network), skip_ws=False)
            info.subscribe({"type": "allMids"}, _ws_callback(network))
            _ws_info[network] = info
            log.info("HL WebSocket connected for %s (streaming allMids)", network)
        except Exception as e:
            log.warning("HL WebSocket connect failed on %s: %s (falling back to REST cache)", network, e)


# ------ Shared public Info clients per network ------
_info_clients: Dict[str, Info] = {}
_info_lock = Lock()


def _get_info(network: str) -> Info:
    with _info_lock:
        client = _info_clients.get(network)
        if client is None:
            client = Info(_api_url(network), skip_ws=True)
            _info_clients[network] = client
        return client


# ------ Spot meta cache (base symbol -> HL "@N" spot name) ------
_spot_meta_cache: Dict[str, Dict[str, str]] = {}
_spot_meta_ts: Dict[str, float] = {}
_SPOT_META_TTL = 3600  # 1 hour


def _get_spot_name_map(network: str) -> Dict[str, str]:
    """Return {"BTC": "@N", "PURR": "PURR/USDC" or "@M", ...} for USDC-quoted spot pairs."""
    now = time.time()
    if network in _spot_meta_cache and now - _spot_meta_ts.get(network, 0) < _SPOT_META_TTL:
        return _spot_meta_cache[network]
    try:
        info = _get_info(network)
        meta = info.spot_meta()
        tokens = meta.get("tokens", [])
        universe = meta.get("universe", [])
        # Build lookup: token.index -> name (index is NOT the array position for later tokens)
        tokens_by_idx: Dict[int, str] = {}
        usdc_idx: Optional[int] = None
        for t in tokens:
            idx = t.get("index")
            name = t.get("name")
            if idx is None or name is None:
                continue
            tokens_by_idx[idx] = name
            if name == "USDC":
                usdc_idx = idx
        if usdc_idx is None:
            return _spot_meta_cache.get(network, {})
        name_map: Dict[str, str] = {}
        for pair in universe:
            idxs = pair.get("tokens", [])
            if len(idxs) != 2:
                continue
            if idxs[0] == usdc_idx:
                base_idx = idxs[1]
            elif idxs[1] == usdc_idx:
                base_idx = idxs[0]
            else:
                continue
            base_name = tokens_by_idx.get(base_idx)
            if not base_name:
                continue
            hl_name = pair.get("name") or f"@{pair.get('index')}"
            name_map[base_name.upper()] = hl_name
        _spot_meta_cache[network] = name_map
        _spot_meta_ts[network] = now
        return name_map
    except Exception as e:
        log.warning("spot_meta fetch failed on %s: %s", network, e)
        return _spot_meta_cache.get(network, {})


def resolve_spot_name(network: str, base_symbol: str) -> Optional[str]:
    """Convert user-facing base symbol (e.g. 'PURR') to HL spot market name (e.g. '@1' or 'PURR/USDC')."""
    return _get_spot_name_map(network).get(base_symbol.upper())


# ------ Candle cache ------
_candle_cache: Dict[Tuple[str, str, str], Tuple[float, List[Dict]]] = {}
_CANDLE_TTL = 55  # seconds; refresh just under 1min so we don't skip a candle boundary


def get_live_candles(
    network: str, base_symbol: str, interval: str = "1m", lookback_minutes: int = 240
) -> Optional[List[Dict]]:
    """Fetch OHLC candles from Hyperliquid for a spot pair. Returns list of
    {t, o, h, l, c} dicts (matching indicators format) or None on failure."""
    key = (network, base_symbol.upper(), interval)
    now = time.time()
    cached = _candle_cache.get(key)
    if cached and now - cached[0] < _CANDLE_TTL:
        return cached[1]

    hl_name = resolve_spot_name(network, base_symbol)
    if not hl_name:
        return None

    try:
        info = _get_info(network)
        end_ms = int(now * 1000)
        start_ms = end_ms - lookback_minutes * 60 * 1000
        raw = info.candles_snapshot(hl_name, interval, start_ms, end_ms)
        if not isinstance(raw, list) or not raw:
            return None
        out = []
        for r in raw:
            try:
                out.append({
                    "t": int(r["t"]) // 1000,
                    "o": float(r["o"]),
                    "h": float(r["h"]),
                    "l": float(r["l"]),
                    "c": float(r["c"]),
                })
            except (KeyError, TypeError, ValueError):
                continue
        if not out:
            return None
        _candle_cache[key] = (now, out)
        return out
    except Exception as e:
        log.warning("live candles fetch failed %s/%s: %s", network, base_symbol, e)
        return None


# ------ Mids cache ------
_mids_cache: Dict[str, Tuple[float, Dict[str, float]]] = {}
_MIDS_TTL = 4  # seconds


def get_live_mids(network: str) -> Dict[str, float]:
    """Return {base_symbol_uppercase: price} for known USDC spot pairs.
    Prefers WebSocket stream (sub-second freshness); falls back to REST cached ~4s."""
    ensure_ws(network)
    now = time.time()

    # Prefer WS if data is fresh (< 30s since last msg)
    ws_data = _ws_mids.get(network)
    ws_ts = _ws_last_msg.get(network, 0)
    if ws_data and now - ws_ts < 30:
        name_map = _get_spot_name_map(network)
        out: Dict[str, float] = {}
        for base, hl_name in name_map.items():
            v = ws_data.get(hl_name)
            if v is not None:
                out[base] = v
        if out:
            _mids_cache[network] = (now, out)
            return out

    # Fallback: REST
    cached = _mids_cache.get(network)
    if cached and now - cached[0] < _MIDS_TTL:
        return cached[1]
    try:
        info = _get_info(network)
        mids = info.all_mids()
        name_map = _get_spot_name_map(network)
        out: Dict[str, float] = {}
        for base, hl_name in name_map.items():
            v = mids.get(hl_name)
            if v is not None:
                try:
                    out[base] = float(v)
                except (TypeError, ValueError):
                    continue
        _mids_cache[network] = (now, out)
        return out
    except Exception as e:
        log.warning("live mids fetch failed on %s: %s", network, e)
        return _mids_cache.get(network, (0, {}))[1]


# ------ Trending: 24h volume + change% for spot pairs ------
_trending_cache: Dict[str, Tuple[float, List[Dict]]] = {}
_TRENDING_TTL = 60  # 1 minute


def get_trending(network: str, top: int = 20) -> List[Dict]:
    _refresh_trending(network)
    return _trending_cache.get(network, (0, []))[1][:top]


def get_volume_map(network: str) -> Dict[str, float]:
    """Return { symbol_upper: dayNtlVlm_usdc } for every HL spot pair (full universe, not just top N).
    Uses the same 60s TTL cache as get_trending()."""
    _refresh_trending(network)
    rows = _trending_cache.get(network, (0, []))[1]
    return {r["symbol"].upper(): r["volume_24h_usdc"] for r in rows}


def _refresh_trending(network: str) -> None:
    now = time.time()
    cached = _trending_cache.get(network)
    if cached and now - cached[0] < _TRENDING_TTL:
        return
    try:
        info = _get_info(network)
        meta, ctxs = info.spot_meta_and_asset_ctxs()
        name_map = _get_spot_name_map(network)
        base_by_hl = {v: k for k, v in name_map.items()}
        universe = meta.get("universe", [])
        rows = []
        for i, ctx in enumerate(ctxs):
            if i >= len(universe):
                continue
            pair = universe[i]
            hl_name = pair.get("name") or f"@{pair.get('index')}"
            base = base_by_hl.get(hl_name)
            if not base:
                continue
            try:
                mark = float(ctx.get("markPx", 0) or 0)
                prev = float(ctx.get("prevDayPx", 0) or 0)
                vol = float(ctx.get("dayNtlVlm", 0) or 0)
            except (TypeError, ValueError):
                continue
            change_pct = ((mark - prev) / prev * 100) if prev > 0 else 0.0
            rows.append({
                "symbol": base,
                "price": mark,
                "change_24h_pct": round(change_pct, 2),
                "volume_24h_usdc": round(vol, 2),
            })
        rows.sort(key=lambda r: r["volume_24h_usdc"], reverse=True)
        _trending_cache[network] = (now, rows)
    except Exception as e:
        log.warning("trending fetch failed on %s: %s", network, e)


# ------ Authenticated actions ------
def get_clients(main_address: str, encrypted_agent_key: str, network: str = "mainnet"):
    agent_secret = decrypt(encrypted_agent_key)
    wallet = Account.from_key(agent_secret)
    url = _api_url(network)
    info = _get_info(network)
    exchange = Exchange(wallet, url, account_address=main_address)
    return info, exchange


def get_spot_balances(main_address: str, encrypted_agent_key: str, network: str) -> List[Dict]:
    try:
        info, _ = get_clients(main_address, encrypted_agent_key, network)
        state = info.spot_user_state(main_address)
        return state.get("balances", [])
    except Exception as e:
        log.warning("HL balances fetch failed: %s", e)
        return []


# ------ Public spot balances cache (no auth needed; spot_user_state is public) ------
_balances_cache: Dict[Tuple[str, str], Tuple[float, List[Dict]]] = {}
_BALANCES_TTL = 8  # seconds


def get_spot_balances_cached(main_address: str, network: str) -> List[Dict]:
    """Fetch spot balances for a wallet address. TTL-cached to avoid API hammering.
    Returns list of {coin, hold, total, entryNtl} dicts. No agent key required."""
    if not main_address:
        return []
    key = (network, main_address.lower())
    now = time.time()
    cached = _balances_cache.get(key)
    if cached and now - cached[0] < _BALANCES_TTL:
        return cached[1]
    try:
        info = _get_info(network)
        state = info.spot_user_state(main_address)
        balances = state.get("balances", []) or []
        _balances_cache[key] = (now, balances)
        return balances
    except Exception as e:
        log.warning("HL spot balances (public) fetch failed for %s: %s", main_address, e)
        return cached[1] if cached else []


def place_spot_market(
    main_address: str,
    encrypted_agent_key: str,
    network: str,
    coin: str,
    is_buy: bool,
    size: float,
    slippage: float = 0.05,
) -> Dict:
    """Place a spot market order. Rounds size to the pair's szDecimals to avoid float_to_wire rounding errors."""
    info, exchange = get_clients(main_address, encrypted_agent_key, network)
    try:
        meta = info.spot_meta()
        universe = meta.get("universe", [])
        tokens = meta.get("tokens", [])
        pair = next((u for u in universe if u.get("name") == coin or f"@{u.get('index')}" == coin), None)
        sz_dec = 4
        if pair:
            base_idx = pair["tokens"][0]
            base_tok = next((t for t in tokens if t.get("index") == base_idx), None)
            if base_tok and base_tok.get("szDecimals") is not None:
                sz_dec = int(base_tok["szDecimals"])
        size = float(f"{size:.{sz_dec}f}")
    except Exception as e:
        log.warning("szDecimals resolve failed for %s: %s", coin, e)
    return exchange.market_open(coin, is_buy, size, slippage=slippage)


def validate_credentials(main_address: str, agent_key: str, network: str) -> Dict:
    """Verify credentials work by fetching account state."""
    try:
        wallet = Account.from_key(agent_key)
        info = _get_info(network)
        state = info.spot_user_state(main_address)
        return {"ok": True, "agent_address": wallet.address, "balances": state.get("balances", [])}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def parse_order_result(res: Dict) -> Dict:
    """Interpret the HL SDK's exchange.market_open() response.

    HL responses come in multiple shapes:
      - Hard error:      {'status': 'err', 'response': 'User or API Wallet ... does not exist.'}
      - Nested error:    {'status': 'ok',  'response': {'type': 'order',
                            'data': {'statuses': [{'error': 'Insufficient margin.'}]}}}
      - Success (fill):  {'status': 'ok',  'response': {'type': 'order',
                            'data': {'statuses': [{'filled': {'totalSz': '0.1', 'avgPx': '65000.0', 'oid': 123}}]}}}
      - Success (rest):  {'status': 'ok',  'response': {'type': 'order',
                            'data': {'statuses': [{'resting': {'oid': 456}}]}}}

    Returns: {ok: bool, filled: bool, error: Optional[str], filled_sz, avg_px, oid, raw}.
    """
    out = {"ok": False, "filled": False, "error": None, "filled_sz": 0.0,
           "avg_px": 0.0, "oid": None, "raw": res}
    if not isinstance(res, dict):
        out["error"] = f"Unexpected response type: {type(res).__name__}"
        return out
    if res.get("status") != "ok":
        out["error"] = str(res.get("response") or res.get("error") or res)
        return out
    resp = res.get("response") or {}
    statuses = ((resp.get("data") or {}).get("statuses")) or []
    if not statuses:
        out["error"] = f"Order response missing statuses: {resp}"
        return out
    # Aggregate all statuses; treat as failure if ANY errored (single-order market_open normally has one)
    errs = []
    for st in statuses:
        if not isinstance(st, dict):
            continue
        if "error" in st:
            errs.append(str(st["error"]))
        elif "filled" in st:
            f = st["filled"] or {}
            try:
                out["filled_sz"] += float(f.get("totalSz") or 0)
                out["avg_px"] = float(f.get("avgPx") or 0)
                out["oid"] = f.get("oid")
                out["filled"] = True
            except (TypeError, ValueError):
                pass
        elif "resting" in st:
            # Order accepted but not filled — for market orders this shouldn't happen but treat as pending
            out["oid"] = (st["resting"] or {}).get("oid")
    if errs:
        out["error"] = "; ".join(errs)
        return out
    out["ok"] = out["filled"] or out["oid"] is not None
    return out
