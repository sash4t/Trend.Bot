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
    """Return {base_symbol_uppercase: price} for known USDC spot pairs. Cached ~4s."""
    now = time.time()
    cached = _mids_cache.get(network)
    if cached and now - cached[0] < _MIDS_TTL:
        return cached[1]
    try:
        info = _get_info(network)
        mids = info.all_mids()  # {hl_name: "price_str"}
        name_map = _get_spot_name_map(network)  # base -> hl_name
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


def place_spot_market(
    main_address: str,
    encrypted_agent_key: str,
    network: str,
    coin: str,
    is_buy: bool,
    size: float,
    slippage: float = 0.05,
) -> Dict:
    """Place a spot market order. Coin format e.g. 'PURR/USDC' or '@N'."""
    _, exchange = get_clients(main_address, encrypted_agent_key, network)
    res = exchange.market_open(coin, is_buy, size, slippage=slippage)
    return res


def validate_credentials(main_address: str, agent_key: str, network: str) -> Dict:
    """Verify credentials work by fetching account state."""
    try:
        wallet = Account.from_key(agent_key)
        info = _get_info(network)
        state = info.spot_user_state(main_address)
        return {"ok": True, "agent_address": wallet.address, "balances": state.get("balances", [])}
    except Exception as e:
        return {"ok": False, "error": str(e)}
