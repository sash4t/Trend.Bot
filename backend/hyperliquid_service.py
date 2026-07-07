"""Hyperliquid live trading service wrapper.

Uses hyperliquid-python-sdk. Only used when a user has stored credentials AND
the bot mode is 'live'. All logic here is best-effort — if the SDK/network fails,
we surface an error and the bot falls back to no-op (never fabricates trades).
"""
import logging
from typing import Optional, List, Dict
from eth_account import Account
from hyperliquid.exchange import Exchange
from hyperliquid.info import Info
from hyperliquid.utils import constants

from security import decrypt

log = logging.getLogger(__name__)


def _api_url(network: str) -> str:
    return constants.TESTNET_API_URL if network == "testnet" else constants.MAINNET_API_URL


def get_clients(main_address: str, encrypted_agent_key: str, network: str = "mainnet"):
    agent_secret = decrypt(encrypted_agent_key)
    wallet = Account.from_key(agent_secret)
    url = _api_url(network)
    info = Info(url, skip_ws=True)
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
    """Place a spot market order. Coin format e.g. 'PURR/USDC'."""
    _, exchange = get_clients(main_address, encrypted_agent_key, network)
    res = exchange.market_open(coin, is_buy, size, slippage=slippage)
    return res


def validate_credentials(main_address: str, agent_key: str, network: str) -> Dict:
    """Verify credentials work by fetching account state."""
    try:
        wallet = Account.from_key(agent_key)
        url = _api_url(network)
        info = Info(url, skip_ws=True)
        state = info.spot_user_state(main_address)
        return {"ok": True, "agent_address": wallet.address, "balances": state.get("balances", [])}
    except Exception as e:
        return {"ok": False, "error": str(e)}
