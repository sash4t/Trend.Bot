"""Tests for the illiquid-pair slippage-ladder retry + cooldown fix.

Covers:
- BotEngine._is_liquidity_error (static helper)
- BotEngine._in_cooldown / _set_cooldown (with stale-entry cleanup)
- BotEngine._open_position:
    * liquidity error 3x → cooldown set, alert written, no position, 3 place calls
    * liquidity error 2x then filled → position inserted at actual fill data, no cooldown
    * non-liquidity error → fast-fail (1 call), danger alert, no cooldown
    * wallet-auth error → auto-pause bot, 2 alerts, 1 call
- _process_user: cooldown active → scanned pair is skipped (place_spot_market not called)
- BotEngine._close_position: liquidity 3x → position remains open, danger alert, no cooldown
- Regression: paper-mode _open_position path (place_spot_market never called; paper cash decrements)
"""
import asyncio
import time
import uuid
import pytest
import pytest_asyncio

# Ensure backend on path (also done by conftest)
import sys
sys.path.insert(0, "/app/backend")

import hyperliquid_service  # noqa: E402
import indicators  # noqa: E402
import paper_market  # noqa: E402
from bot_engine import BotEngine  # noqa: E402
from models import BotConfig  # noqa: E402
from conftest import TEST_USER_ID, EMPTY_HL_ADDRESS  # noqa: E402


# ---------------- Response fixtures ----------------

def _liquidity_err_res():
    return {
        "status": "ok",
        "response": {
            "type": "order",
            "data": {
                "statuses": [
                    {"error": "Order could not immediately match against any resting orders. asset=10196"}
                ]
            },
        },
    }


def _insufficient_margin_res():
    return {
        "status": "ok",
        "response": {
            "type": "order",
            "data": {"statuses": [{"error": "Insufficient margin."}]},
        },
    }


def _wallet_auth_err_res():
    return {
        "status": "err",
        "response": "User or API Wallet 0xabc does not exist.",
    }


def _filled_res(sz=100.0, px=0.001, oid=42):
    return {
        "status": "ok",
        "response": {
            "type": "order",
            "data": {
                "statuses": [{"filled": {"totalSz": str(sz), "avgPx": str(px), "oid": oid}}]
            },
        },
    }


# ---------------- Unit tests ----------------

class TestIsLiquidityError:
    def test_liquidity_error_true(self):
        e = BotEngine
        assert e._is_liquidity_error(
            "Order could not immediately match against any resting orders. asset=10196"
        ) is True

    def test_liquidity_error_case_insensitive(self):
        assert BotEngine._is_liquidity_error("IMMEDIATELY match against RESTING ORDERS!") is True

    def test_partial_phrase_resting_orders(self):
        assert BotEngine._is_liquidity_error("no resting orders on book") is True

    def test_non_liquidity_error_false(self):
        assert BotEngine._is_liquidity_error("insufficient margin") is False

    def test_empty_or_none(self):
        assert BotEngine._is_liquidity_error("") is False
        assert BotEngine._is_liquidity_error(None) is False


class TestCooldownHelpers:
    def _engine(self):
        # Bot engine only needs the db attribute for cooldown helpers.
        return BotEngine(db=None)  # type: ignore[arg-type]

    def test_initial_not_in_cooldown(self):
        eng = self._engine()
        assert eng._in_cooldown("u1", "APU") is False

    def test_set_then_in_cooldown(self):
        eng = self._engine()
        eng._set_cooldown("u1", "APU")
        assert eng._in_cooldown("u1", "APU") is True

    def test_stale_entry_removed(self):
        eng = self._engine()
        eng._illiquid_cooldowns[("u1", "APU")] = time.monotonic() - 1.0
        assert eng._in_cooldown("u1", "APU") is False
        assert ("u1", "APU") not in eng._illiquid_cooldowns

    def test_isolation_between_symbols(self):
        eng = self._engine()
        eng._set_cooldown("u1", "APU")
        assert eng._in_cooldown("u1", "OTHER") is False
        assert eng._in_cooldown("u2", "APU") is False


# ---------------- Behavioural tests ----------------

def _make_cfg(mode="live", scanned=None):
    return BotConfig(
        user_id=TEST_USER_ID,
        mode=mode,
        running=False,
        scanned_pairs=scanned or ["APU"],
        allocated_usdc=1000.0,
        max_position_pct=15.0,
        max_concurrent_positions=3,
        stop_loss_pct=5.0,
        take_profit_pct=12.0,
    )


@pytest_asyncio.fixture
async def clean_state(mongo_db):
    """Wipe test-user state before/after each behavioural test."""
    async def _wipe():
        await mongo_db.positions.delete_many({"user_id": TEST_USER_ID})
        await mongo_db.trade_log.delete_many({"user_id": TEST_USER_ID})
        await mongo_db.alerts.delete_many({"user_id": TEST_USER_ID})
        await mongo_db.hl_credentials.delete_many({"user_id": TEST_USER_ID})
        await mongo_db.bot_configs.update_one(
            {"user_id": TEST_USER_ID},
            {"$set": {"mode": "paper", "running": False, "user_id": TEST_USER_ID}},
            upsert=True,
        )
        await mongo_db.paper_states.update_one(
            {"user_id": TEST_USER_ID},
            {"$set": {"user_id": TEST_USER_ID, "usdc_balance": 1000.0, "initial_balance": 1000.0}},
            upsert=True,
        )

    await _wipe()
    yield mongo_db
    await _wipe()


@pytest_asyncio.fixture
async def seed_live_creds(mongo_db):
    await mongo_db.hl_credentials.update_one(
        {"user_id": TEST_USER_ID},
        {"$set": {
            "user_id": TEST_USER_ID,
            "main_address": EMPTY_HL_ADDRESS,
            "encrypted_agent_key": "fake_key",
            "network": "mainnet",
        }},
        upsert=True,
    )
    yield
    await mongo_db.hl_credentials.delete_many({"user_id": TEST_USER_ID})


class _CallRecorder:
    def __init__(self, responses):
        # responses may be a list (per-call) or a callable
        self.responses = responses
        self.calls = []

    def __call__(self, main_address, encrypted_agent_key, network, coin, is_buy, size, slippage=0.05):
        self.calls.append({
            "main_address": main_address, "coin": coin,
            "is_buy": is_buy, "size": size, "slippage": slippage,
        })
        if callable(self.responses):
            return self.responses(self.calls)
        idx = len(self.calls) - 1
        if idx >= len(self.responses):
            return self.responses[-1]
        return self.responses[idx]


class TestOpenPositionLiquidityRetry:
    @pytest.mark.asyncio
    async def test_all_three_rejected_sets_cooldown(self, clean_state, seed_live_creds, monkeypatch):
        rec = _CallRecorder([_liquidity_err_res(), _liquidity_err_res(), _liquidity_err_res()])
        monkeypatch.setattr(hyperliquid_service, "place_spot_market", rec)
        monkeypatch.setattr(hyperliquid_service, "resolve_spot_name", lambda net, sym: "APU/USDC")

        eng = BotEngine(clean_state)
        cfg = _make_cfg(mode="live")

        await eng._open_position(cfg, "APU", qty=100.0, price=0.001,
                                 stop_loss=0.0009, take_profit=None, reason="test")

        # (a) 3 calls, slippage ladder
        assert len(rec.calls) == 3, f"expected 3 calls, got {len(rec.calls)}: {rec.calls}"
        slippages = [c["slippage"] for c in rec.calls]
        assert slippages == [0.05, 0.15, 0.30], slippages
        for c in rec.calls:
            assert c["is_buy"] is True
            assert c["coin"] == "APU/USDC"
            assert c["size"] == 100.0

        # (b) no position inserted
        n_open = await clean_state.positions.count_documents({"user_id": TEST_USER_ID})
        assert n_open == 0

        # (c) cooldown set + in the future
        cd = eng._illiquid_cooldowns.get((TEST_USER_ID, "APU"))
        assert cd is not None
        assert cd > time.monotonic()

        # (d) warning alert about thin order book & cooldown
        alerts = await clean_state.alerts.find({"user_id": TEST_USER_ID}, {"_id": 0}).to_list(20)
        warn = [a for a in alerts if a["level"] == "warning" and "thin order book" in a["message"]]
        assert len(warn) == 1, f"expected 1 warning alert, got {alerts}"
        assert "cooling down" in warn[0]["message"].lower() or "cooling" in warn[0]["message"].lower()

    @pytest.mark.asyncio
    async def test_retry_then_fill(self, clean_state, seed_live_creds, monkeypatch):
        rec = _CallRecorder([
            _liquidity_err_res(),
            _liquidity_err_res(),
            _filled_res(sz=100.0, px=0.001, oid=42),
        ])
        monkeypatch.setattr(hyperliquid_service, "place_spot_market", rec)
        monkeypatch.setattr(hyperliquid_service, "resolve_spot_name", lambda net, sym: "APU/USDC")

        eng = BotEngine(clean_state)
        cfg = _make_cfg(mode="live")

        await eng._open_position(cfg, "APU", qty=100.0, price=0.001,
                                 stop_loss=0.0009, take_profit=None, reason="test")

        assert len(rec.calls) == 3
        # (b) position inserted with actual fill data
        pos = await clean_state.positions.find_one({"user_id": TEST_USER_ID}, {"_id": 0})
        assert pos is not None
        assert pos["symbol"] == "APU"
        assert pos["qty"] == 100.0
        assert pos["entry_price"] == 0.001
        assert pos["status"] == "open"
        assert pos["mode"] == "live"

        # (c) no cooldown
        assert (TEST_USER_ID, "APU") not in eng._illiquid_cooldowns

        # (d) info alert "Opened APU @ 0.0010 — test"
        alerts = await clean_state.alerts.find({"user_id": TEST_USER_ID}, {"_id": 0}).to_list(20)
        opened = [a for a in alerts if "Opened APU" in a["message"] and "test" in a["message"]]
        assert len(opened) == 1, f"expected 'Opened APU ... test' alert, got: {alerts}"

    @pytest.mark.asyncio
    async def test_fastfail_on_non_liquidity_error(self, clean_state, seed_live_creds, monkeypatch):
        rec = _CallRecorder([_insufficient_margin_res()])
        monkeypatch.setattr(hyperliquid_service, "place_spot_market", rec)
        monkeypatch.setattr(hyperliquid_service, "resolve_spot_name", lambda net, sym: "APU/USDC")

        eng = BotEngine(clean_state)
        cfg = _make_cfg(mode="live")

        await eng._open_position(cfg, "APU", qty=100.0, price=0.001,
                                 stop_loss=0.0009, take_profit=None, reason="test")

        # Only ONE call — no retry on non-liquidity error
        assert len(rec.calls) == 1

        # No cooldown
        assert (TEST_USER_ID, "APU") not in eng._illiquid_cooldowns

        # No position inserted
        n = await clean_state.positions.count_documents({"user_id": TEST_USER_ID})
        assert n == 0

        # Danger alert about rejection
        alerts = await clean_state.alerts.find({"user_id": TEST_USER_ID}, {"_id": 0}).to_list(20)
        danger = [a for a in alerts if a["level"] == "danger" and "rejected" in a["message"].lower()]
        assert len(danger) >= 1, f"expected danger 'rejected' alert, got: {alerts}"
        assert "Insufficient margin" in danger[0]["message"]

    @pytest.mark.asyncio
    async def test_wallet_auth_error_autopauses_bot(self, clean_state, seed_live_creds, monkeypatch):
        rec = _CallRecorder([_wallet_auth_err_res()])
        monkeypatch.setattr(hyperliquid_service, "place_spot_market", rec)
        monkeypatch.setattr(hyperliquid_service, "resolve_spot_name", lambda net, sym: "APU/USDC")

        # Make sure bot_config exists and is 'running' so we can verify auto-pause flips it False
        await clean_state.bot_configs.update_one(
            {"user_id": TEST_USER_ID},
            {"$set": {"running": True, "mode": "live"}},
            upsert=True,
        )

        eng = BotEngine(clean_state)
        cfg = _make_cfg(mode="live")

        await eng._open_position(cfg, "APU", qty=100.0, price=0.001,
                                 stop_loss=0.0009, take_profit=None, reason="test")

        # Only ONE call
        assert len(rec.calls) == 1

        # Bot config running set to False (auto-pause)
        c = await clean_state.bot_configs.find_one({"user_id": TEST_USER_ID}, {"_id": 0})
        assert c["running"] is False, f"expected running=False, got {c}"

        # TWO alerts: the rejection + the auto-pause instructions
        alerts = await clean_state.alerts.find({"user_id": TEST_USER_ID}, {"_id": 0}).to_list(20)
        assert len(alerts) == 2, f"expected 2 alerts, got {len(alerts)}: {alerts}"
        assert all(a["level"] == "danger" for a in alerts)
        combined = " | ".join(a["message"] for a in alerts)
        assert "does not exist" in combined
        assert "auto-paused" in combined.lower() or "auto pause" in combined.lower()

        # No cooldown set
        assert (TEST_USER_ID, "APU") not in eng._illiquid_cooldowns

        # No position inserted
        n = await clean_state.positions.count_documents({"user_id": TEST_USER_ID})
        assert n == 0


class TestScanCooldownSkip:
    @pytest.mark.asyncio
    async def test_cooldown_active_skips_place_order(self, clean_state, seed_live_creds, monkeypatch):
        # Fail loudly if place_spot_market is ever called
        rec = _CallRecorder([_filled_res()])
        monkeypatch.setattr(hyperliquid_service, "place_spot_market", rec)
        monkeypatch.setattr(hyperliquid_service, "resolve_spot_name", lambda net, sym: "APU/USDC")

        # Force a strong buy signal so *only* the cooldown gate blocks entry
        monkeypatch.setattr(indicators, "evaluate_signal",
                            lambda candles, cfg: {"signal": True, "reasons": ["forced-for-test"]})

        # Prices come from _get_prices → live path; make it deterministic
        monkeypatch.setattr(hyperliquid_service, "get_live_mids",
                            lambda net: {"APU": 0.001})

        # Live candles (>= 60 items) so _get_candles doesn't fall back
        fake_candles = [{"t": i, "o": 0.001, "h": 0.001, "l": 0.001, "c": 0.001} for i in range(100)]
        monkeypatch.setattr(hyperliquid_service, "get_live_candles",
                            lambda net, sym, interval="1m", lookback_minutes=240: fake_candles)

        eng = BotEngine(clean_state)
        # Pre-populate cooldown (1h in the future)
        eng._illiquid_cooldowns[(TEST_USER_ID, "APU")] = time.monotonic() + 3600

        cfg = _make_cfg(mode="live", scanned=["APU"])

        await eng._process_user(cfg)

        # place_spot_market must NOT have been called
        assert rec.calls == [], f"expected 0 calls, got {rec.calls}"

        # No position inserted
        n = await clean_state.positions.count_documents({"user_id": TEST_USER_ID})
        assert n == 0


class TestCloseLiquidityRetry:
    @pytest.mark.asyncio
    async def test_sell_all_reject_keeps_open(self, clean_state, seed_live_creds, monkeypatch):
        rec = _CallRecorder([_liquidity_err_res(), _liquidity_err_res(), _liquidity_err_res()])
        monkeypatch.setattr(hyperliquid_service, "place_spot_market", rec)
        monkeypatch.setattr(hyperliquid_service, "resolve_spot_name", lambda net, sym: "APU/USDC")

        # Seed an open live position
        from models import Position
        pos = Position(
            user_id=TEST_USER_ID, symbol="APU", qty=100.0,
            entry_price=0.001, stop_loss=0.0009, take_profit=None,
            trailing_high=0.001, entry_reason="seed", mode="live",
        )
        d = pos.model_dump()
        d["entry_time"] = d["entry_time"].isoformat()
        await clean_state.positions.insert_one(d)

        eng = BotEngine(clean_state)
        cfg = _make_cfg(mode="live")

        await eng._close_position(pos, price=0.001, reason="stop-loss test", cfg=cfg)

        # (a) 3 calls with the ladder, is_buy=False
        assert len(rec.calls) == 3
        assert [c["slippage"] for c in rec.calls] == [0.05, 0.15, 0.30]
        for c in rec.calls:
            assert c["is_buy"] is False

        # (b) position remains open in DB
        db_pos = await clean_state.positions.find_one({"id": pos.id}, {"_id": 0})
        assert db_pos is not None
        assert db_pos["status"] == "open"
        assert db_pos.get("exit_price") in (None,)
        assert db_pos.get("exit_time") in (None,)

        # (c) danger alert 'Live sell APU rejected (...). Position kept open; will retry.'
        alerts = await clean_state.alerts.find({"user_id": TEST_USER_ID}, {"_id": 0}).to_list(20)
        danger = [a for a in alerts if a["level"] == "danger" and "Live sell" in a["message"]]
        assert len(danger) == 1, f"expected 1 'Live sell rejected' alert, got: {alerts}"
        assert "kept open" in danger[0]["message"].lower()
        assert "will retry" in danger[0]["message"].lower()

        # (d) no cooldown set on sells
        assert (TEST_USER_ID, "APU") not in eng._illiquid_cooldowns


class TestPaperOpenRegression:
    @pytest.mark.asyncio
    async def test_paper_open_no_hl_calls(self, clean_state, monkeypatch):
        # Boobytrap: if place_spot_market is called in paper mode, blow up
        def _boom(*a, **k):
            raise AssertionError("place_spot_market must not be called in paper mode")
        monkeypatch.setattr(hyperliquid_service, "place_spot_market", _boom)

        # Ensure paper wallet has enough cash for the test buy
        await clean_state.paper_states.update_one(
            {"user_id": TEST_USER_ID},
            {"$set": {"usdc_balance": 1000.0, "initial_balance": 1000.0, "user_id": TEST_USER_ID}},
            upsert=True,
        )

        eng = BotEngine(clean_state)
        cfg = _make_cfg(mode="paper", scanned=["APU"])

        await eng._open_position(cfg, "APU", qty=100.0, price=0.5,
                                 stop_loss=0.475, take_profit=0.56, reason="paper test")

        # Position inserted
        pos = await clean_state.positions.find_one({"user_id": TEST_USER_ID}, {"_id": 0})
        assert pos is not None
        assert pos["symbol"] == "APU"
        assert pos["qty"] == 100.0
        assert pos["entry_price"] == 0.5
        assert pos["mode"] == "paper"

        # Paper cash decremented by qty*price = 50
        ps = await clean_state.paper_states.find_one({"user_id": TEST_USER_ID}, {"_id": 0})
        assert ps["usdc_balance"] == pytest.approx(950.0)

        # Info alert 'Opened APU'
        alerts = await clean_state.alerts.find({"user_id": TEST_USER_ID}, {"_id": 0}).to_list(20)
        assert any("Opened APU" in a["message"] for a in alerts)
