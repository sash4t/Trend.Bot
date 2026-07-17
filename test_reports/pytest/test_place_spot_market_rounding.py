"""Unit test: verify place_spot_market rounds size to szDecimals before calling exchange.market_open.
Stubs get_clients to return mock info + exchange (avoids real HL API and decrypt).
"""
import sys
import types
from decimal import Decimal
sys.path.insert(0, "/app/backend")

import hyperliquid_service as hs


class StubInfo:
    def spot_meta(self):
        # Mock coin "@99" (base index 42) has szDecimals=2
        return {
            "universe": [{"name": "@99", "index": 99, "tokens": [42, 0]}],
            "tokens": [
                {"index": 0, "name": "USDC", "szDecimals": 8},
                {"index": 42, "name": "MOCK", "szDecimals": 2},
            ],
        }


class StubExchange:
    def __init__(self):
        self.last_call = None

    def market_open(self, coin, is_buy, size, slippage=0.05):
        self.last_call = {"coin": coin, "is_buy": is_buy, "size": size, "slippage": slippage}
        return {"status": "ok", "size_received": size}


def test_rounds_size_to_szDecimals(monkeypatch):
    stub_info = StubInfo()
    stub_exchange = StubExchange()

    def fake_get_clients(main_address, encrypted_agent_key, network="mainnet"):
        return stub_info, stub_exchange

    monkeypatch.setattr(hs, "get_clients", fake_get_clients)

    # Excessive decimals — should be truncated to 2
    bad_size = 50000.00000000001
    result = hs.place_spot_market(
        main_address="0xabc",
        encrypted_agent_key="ignored",
        network="mainnet",
        coin="@99",
        is_buy=True,
        size=bad_size,
    )
    assert stub_exchange.last_call is not None, "market_open was not called"
    passed_size = stub_exchange.last_call["size"]

    # Verify <=2 decimal places
    d = Decimal(str(passed_size)).normalize()
    exponent = d.as_tuple().exponent
    decimals = max(0, -exponent) if isinstance(exponent, int) else 0
    assert decimals <= 2, f"size {passed_size} has {decimals} decimals; expected <= 2"
    # Value should be approximately 50000.00
    assert abs(passed_size - 50000.0) < 0.01, f"unexpected rounded size {passed_size}"
    assert result["status"] == "ok"


def test_size_smaller_szdecimals_precision(monkeypatch):
    """A size like 1.23456789 -> 1.23 for szDecimals=2."""
    stub_info = StubInfo()
    stub_exchange = StubExchange()
    monkeypatch.setattr(hs, "get_clients", lambda *a, **kw: (stub_info, stub_exchange))

    hs.place_spot_market("0xabc", "ignored", "mainnet", "@99", True, 1.23456789)
    passed = stub_exchange.last_call["size"]
    assert passed == 1.23, f"expected 1.23, got {passed}"
