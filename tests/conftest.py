"""Shared fixtures for backend tests.

Provides:
- api_client: requests.Session with Bearer auth for the pre-seeded test user
- db: motor async client to backend Mongo for seeding/cleanup
- BASE_URL: external preview URL, read from REACT_APP_BACKEND_URL in the frontend .env
"""
import os
import sys
import pytest
import pytest_asyncio
import requests
from motor.motor_asyncio import AsyncIOMotorClient
from pathlib import Path

# ---------- Load env from repo (NOT hardcoded) ----------

def _load_env_file(path: Path) -> dict:
    out = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


FRONTEND_ENV = _load_env_file(Path("/app/frontend/.env"))
BACKEND_ENV = _load_env_file(Path("/app/backend/.env"))

_EXTERNAL_URL = (
    os.environ.get("REACT_APP_BACKEND_URL")
    or FRONTEND_ENV.get("REACT_APP_BACKEND_URL")
    or ""
).rstrip("/")

if not _EXTERNAL_URL:
    raise RuntimeError("REACT_APP_BACKEND_URL not set - cannot run tests")


def _pick_reachable_base(external: str) -> str:
    """Prefer the external preview URL. Fall back to internal 127.0.0.1:8001
    ONLY if the external URL is not reachable (e.g., Cloudflare edge outage in
    the ephemeral preview). This keeps endpoint tests exercising the same code
    path regardless of edge availability."""
    try:
        r = requests.get(f"{external}/api/health", timeout=6)
        if r.status_code == 200:
            return external
    except requests.RequestException:
        pass
    # Fallback: internal supervisor-managed backend
    try:
        r = requests.get("http://127.0.0.1:8001/api/health", timeout=3)
        if r.status_code == 200:
            print(f"[conftest] External URL {external} unreachable; using internal http://127.0.0.1:8001")
            return "http://127.0.0.1:8001"
    except requests.RequestException:
        pass
    return external  # keep original; tests will fail with a clear error


BASE_URL = _pick_reachable_base(_EXTERNAL_URL)

MONGO_URL = os.environ.get("MONGO_URL") or BACKEND_ENV.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME") or BACKEND_ENV.get("DB_NAME")

# Load backend .env into environment so backend modules (security.py) can import
for _k, _v in BACKEND_ENV.items():
    os.environ.setdefault(_k, _v)

TEST_SESSION_TOKEN = "trendbot_test_session_abcd1234"
TEST_USER_ID = "user_trendbot_test"
# HL address that was verified holding zero of HYPE/PENGU/FARTCOIN/POPCAT/PURR
EMPTY_HL_ADDRESS = "0xa61c2c5b6e7e6bffa5e6ab2d9c5a3c8e4c9c2f8a"

# Make backend modules importable for unit tests
sys.path.insert(0, "/app/backend")


@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture(scope="session")
def test_user_id() -> str:
    return TEST_USER_ID


@pytest.fixture
def api_client():
    s = requests.Session()
    s.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {TEST_SESSION_TOKEN}",
    })
    return s


@pytest.fixture
def unauth_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest_asyncio.fixture
async def mongo_db():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    yield db
    client.close()


@pytest_asyncio.fixture
async def cleanup_test_data(mongo_db):
    """Wipe test-user positions/trade_log/alerts BEFORE and AFTER each test."""
    async def _wipe():
        await mongo_db.positions.delete_many({"user_id": TEST_USER_ID})
        await mongo_db.trade_log.delete_many({"user_id": TEST_USER_ID})
        await mongo_db.alerts.delete_many({"user_id": TEST_USER_ID})

    await _wipe()
    yield mongo_db
    await _wipe()


@pytest_asyncio.fixture
async def reset_config_paper(mongo_db):
    """Reset user's bot_config to paper mode before test."""
    await mongo_db.bot_configs.update_one(
        {"user_id": TEST_USER_ID},
        {"$set": {"mode": "paper", "running": False, "user_id": TEST_USER_ID}},
        upsert=True,
    )
    yield
    # leave in paper mode after test (safer default)
    await mongo_db.bot_configs.update_one(
        {"user_id": TEST_USER_ID}, {"$set": {"mode": "paper"}}
    )


@pytest_asyncio.fixture
async def seed_live_mode_with_creds(mongo_db):
    """Put user in live mode with an HL address that holds none of the test coins."""
    await mongo_db.bot_configs.update_one(
        {"user_id": TEST_USER_ID},
        {"$set": {"mode": "live", "running": False, "user_id": TEST_USER_ID}},
        upsert=True,
    )
    await mongo_db.hl_credentials.update_one(
        {"user_id": TEST_USER_ID},
        {
            "$set": {
                "user_id": TEST_USER_ID,
                "main_address": EMPTY_HL_ADDRESS,
                "encrypted_agent_key": "fake_key",
                "network": "mainnet",
            }
        },
        upsert=True,
    )
    yield
    # revert
    await mongo_db.bot_configs.update_one(
        {"user_id": TEST_USER_ID}, {"$set": {"mode": "paper"}}
    )
    await mongo_db.hl_credentials.delete_one({"user_id": TEST_USER_ID})


@pytest_asyncio.fixture
async def seed_live_mode_no_creds(mongo_db):
    await mongo_db.bot_configs.update_one(
        {"user_id": TEST_USER_ID},
        {"$set": {"mode": "live", "running": False, "user_id": TEST_USER_ID}},
        upsert=True,
    )
    await mongo_db.hl_credentials.delete_one({"user_id": TEST_USER_ID})
    yield
    await mongo_db.bot_configs.update_one(
        {"user_id": TEST_USER_ID}, {"$set": {"mode": "paper"}}
    )


async def seed_open_position(mongo_db, symbol: str, qty: float, entry_price: float,
                             mode: str = "live"):
    """Helper: insert an open position for the test user."""
    from datetime import datetime, timezone
    import uuid
    pos_id = f"pos_{uuid.uuid4().hex[:12]}"
    doc = {
        "id": pos_id,
        "user_id": TEST_USER_ID,
        "symbol": symbol,
        "qty": qty,
        "entry_price": entry_price,
        "entry_time": datetime.now(timezone.utc).isoformat(),
        "stop_loss": entry_price * 0.95,
        "take_profit": entry_price * 1.12,
        "entry_reason": "test seed",
        "mode": mode,
        "status": "open",
        "realized_pnl_usdc": 0.0,
    }
    await mongo_db.positions.insert_one(doc)
    return pos_id
