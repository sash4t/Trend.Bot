"""Endpoint tests for the ghost-position fix:
  - POST /api/positions/reconcile
  - POST /api/positions/{id}/close?force=true
  - Regression: paper-mode close & kill-switch still work
"""
import pytest
import pytest_asyncio
import requests
from conftest import BASE_URL, seed_open_position, TEST_USER_ID


class TestAuth:
    def test_reconcile_requires_auth(self, unauth_client):
        r = unauth_client.post(f"{BASE_URL}/api/positions/reconcile", json={"auto_close": True})
        assert r.status_code == 401


class TestReconcilePaperMode:
    @pytest.mark.asyncio
    async def test_reconcile_paper_returns_note(self, api_client, reset_config_paper,
                                                cleanup_test_data):
        r = api_client.post(f"{BASE_URL}/api/positions/reconcile", json={"auto_close": True})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["mode"] == "paper"
        assert data["closed"] == 0
        assert data["checked"] == 0
        assert "note" in data
        assert "LIVE" in data["note"].upper()


class TestReconcileLiveNoCreds:
    @pytest.mark.asyncio
    async def test_reconcile_live_no_creds_returns_400(self, api_client,
                                                       seed_live_mode_no_creds,
                                                       cleanup_test_data):
        r = api_client.post(f"{BASE_URL}/api/positions/reconcile", json={"auto_close": True})
        assert r.status_code == 400
        data = r.json()
        assert "credentials" in (data.get("detail") or "").lower()


class TestReconcileLiveGhosts:
    """The core P0 flow — 5 ghost positions get reconciled and removed."""

    @pytest.mark.asyncio
    async def test_reconcile_five_ghosts(self, api_client, cleanup_test_data,
                                         seed_live_mode_with_creds, mongo_db):
        # Seed 5 open positions on coins the empty HL wallet does not hold
        symbols = [("HYPE", 100.0, 5.0),
                   ("PENGU", 200.0, 0.01),
                   ("FARTCOIN", 50.0, 0.5),
                   ("POPCAT", 30.0, 0.4),
                   ("PURR", 400.0, 0.1)]
        seeded_ids = []
        for sym, qty, px in symbols:
            pid = await seed_open_position(mongo_db, sym, qty, px, mode="live")
            seeded_ids.append(pid)

        # sanity
        n_open = await mongo_db.positions.count_documents(
            {"user_id": TEST_USER_ID, "status": "open"}
        )
        assert n_open == 5

        r = api_client.post(f"{BASE_URL}/api/positions/reconcile",
                            json={"auto_close": True})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["mode"] == "live"
        assert data["checked"] == 5, f"expected 5 checked, got {data}"
        assert data["closed"] == 5, f"expected 5 closed, got {data}"
        assert isinstance(data["ghosts"], list)
        assert len(data["ghosts"]) == 5
        for g in data["ghosts"]:
            assert set(["id", "symbol", "expected_qty", "actual_qty", "entry_price"]).issubset(g.keys())

        # verify DB: no more open positions
        n_open_after = await mongo_db.positions.count_documents(
            {"user_id": TEST_USER_ID, "status": "open"}
        )
        assert n_open_after == 0

        # verify closed with correct exit_reason
        closed_docs = await mongo_db.positions.find(
            {"user_id": TEST_USER_ID, "status": "closed"}, {"_id": 0}
        ).to_list(20)
        assert len(closed_docs) == 5
        for d in closed_docs:
            assert d["exit_reason"] == "GHOST RECONCILED (not held on HL)"
            assert d["realized_pnl_usdc"] == 0.0

        # verify dashboard/summary shows empty holdings
        r2 = api_client.get(f"{BASE_URL}/api/dashboard/summary")
        assert r2.status_code == 200, r2.text
        s = r2.json()
        assert s.get("holdings") == [] or len(s.get("holdings") or []) == 0

    @pytest.mark.asyncio
    async def test_reconcile_idempotent_when_empty(self, api_client, cleanup_test_data,
                                                   seed_live_mode_with_creds):
        # No open positions seeded
        r = api_client.post(f"{BASE_URL}/api/positions/reconcile",
                            json={"auto_close": True})
        assert r.status_code == 200
        data = r.json()
        assert data["checked"] == 0
        assert data["closed"] == 0
        assert data["ghosts"] == []


class TestForceClose:
    @pytest.mark.asyncio
    async def test_force_close_live_position(self, api_client, cleanup_test_data,
                                             seed_live_mode_with_creds, mongo_db):
        pid = await seed_open_position(mongo_db, "HYPE", 10.0, 5.0, mode="live")

        r = api_client.post(f"{BASE_URL}/api/positions/{pid}/close?force=true")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["ok"] is True
        assert data["forced"] is True
        assert data["realized_pnl_usdc"] == 0.0
        assert data["proceeds_usdc"] == 0.0
        assert data["symbol"] == "HYPE"

        # DB check
        doc = await mongo_db.positions.find_one({"id": pid}, {"_id": 0})
        assert doc["status"] == "closed"
        assert doc["exit_reason"] == "FORCE CLOSED (DB ONLY)"

    @pytest.mark.asyncio
    async def test_force_close_idempotent_returns_404(self, api_client, cleanup_test_data,
                                                      seed_live_mode_with_creds, mongo_db):
        pid = await seed_open_position(mongo_db, "PURR", 100.0, 0.1, mode="live")
        r1 = api_client.post(f"{BASE_URL}/api/positions/{pid}/close?force=true")
        assert r1.status_code == 200

        r2 = api_client.post(f"{BASE_URL}/api/positions/{pid}/close?force=true")
        assert r2.status_code == 404
        assert "not found" in (r2.json().get("detail") or "").lower()


class TestPaperCloseRegression:
    @pytest.mark.asyncio
    async def test_paper_close_no_force_still_works(self, api_client, cleanup_test_data,
                                                    reset_config_paper, mongo_db):
        pid = await seed_open_position(mongo_db, "HYPE", 2.0, 10.0, mode="paper")

        r = api_client.post(f"{BASE_URL}/api/positions/{pid}/close")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["ok"] is True
        # forced flag: either absent or False
        assert not data.get("forced", False)
        assert data["symbol"] == "HYPE"
        assert "exit_price" in data
        assert "realized_pnl_usdc" in data
        assert "proceeds_usdc" in data

        # DB should be closed with MANUAL CLOSE reason (not FORCED)
        doc = await mongo_db.positions.find_one({"id": pid}, {"_id": 0})
        assert doc["status"] == "closed"
        assert doc["exit_reason"] == "MANUAL CLOSE"

    @pytest.mark.asyncio
    async def test_kill_switch_paper(self, api_client, cleanup_test_data,
                                     reset_config_paper, mongo_db):
        for sym, qty, px in [("HYPE", 5.0, 10.0), ("PURR", 100.0, 0.1)]:
            await seed_open_position(mongo_db, sym, qty, px, mode="paper")

        r = api_client.post(f"{BASE_URL}/api/bot/kill-switch")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["closed"] == 2

        n_open = await mongo_db.positions.count_documents(
            {"user_id": TEST_USER_ID, "status": "open"}
        )
        assert n_open == 0
