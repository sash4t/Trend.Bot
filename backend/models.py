"""MongoDB base document + Pydantic models."""
from datetime import datetime, timezone
from typing import Annotated, Any, Optional, List
from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
import uuid


def _to_str(v: Any) -> str:
    if isinstance(v, ObjectId):
        return str(v)
    return v


PyObjectId = Annotated[str, BeforeValidator(_to_str)]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    val = uuid.uuid4().hex[:16]
    return f"{prefix}{val}" if prefix else val


# ---------- User ----------
class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    user_id: str
    email: str
    name: str
    picture: Optional[str] = ""
    created_at: datetime = Field(default_factory=utcnow)


class UserSession(BaseModel):
    model_config = ConfigDict(extra="ignore")
    user_id: str
    session_token: str
    expires_at: datetime


# ---------- Hyperliquid credentials ----------
class HLCredentials(BaseModel):
    model_config = ConfigDict(extra="ignore")
    user_id: str
    main_address: str
    encrypted_agent_key: str
    network: str = "mainnet"  # or testnet
    created_at: datetime = Field(default_factory=utcnow)


class HLCredentialsIn(BaseModel):
    main_address: str
    agent_private_key: str
    network: str = "mainnet"


# ---------- Bot Config ----------
class BotConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    user_id: str
    allocated_usdc: float = 1000.0
    max_position_pct: float = 15.0          # % per position
    max_concurrent_positions: int = 3
    stop_loss_pct: float = 5.0              # mandatory
    take_profit_pct: Optional[float] = 12.0
    trailing_stop_pct: Optional[float] = None
    max_deployed_pct: float = 75.0          # max % of alloc deployed at once
    ema_fast: int = 20
    ema_slow: int = 50
    rsi_period: int = 14
    rsi_threshold: float = 55.0
    atr_period: int = 14
    atr_min: float = 0.05                    # min ATR% to avoid flat
    time_exit_hours: int = 48
    min_24h_volume_usdc: float = 0.0         # skip pairs with 24h HL volume below this (0 = disabled)
    scanned_pairs: List[str] = Field(default_factory=lambda: ["HYPE", "PURR", "PENGU", "FARTCOIN", "POPCAT"])
    active_preset: Optional[str] = None      # 'conservative' | 'moderate' | 'aggressive'
    mode: str = "paper"                     # paper | live
    running: bool = False
    updated_at: datetime = Field(default_factory=utcnow)


# ---------- Positions / Trades ----------
class Position(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: new_id("pos_"))
    user_id: str
    symbol: str
    qty: float
    entry_price: float
    entry_time: datetime = Field(default_factory=utcnow)
    stop_loss: float
    take_profit: Optional[float] = None
    trailing_high: Optional[float] = None
    entry_reason: str = ""
    mode: str = "paper"
    status: str = "open"                    # open | closed
    exit_price: Optional[float] = None
    exit_time: Optional[datetime] = None
    exit_reason: Optional[str] = None
    realized_pnl_usdc: float = 0.0


class TradeLogEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: new_id("trd_"))
    user_id: str
    symbol: str
    side: str                                # BUY | SELL
    qty: float
    price: float
    usdc_value: float
    reason: str
    mode: str = "paper"
    timestamp: datetime = Field(default_factory=utcnow)


class AlertItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: new_id("alt_"))
    user_id: str
    level: str = "info"                      # info | success | warning | danger
    message: str
    timestamp: datetime = Field(default_factory=utcnow)


class EquityPoint(BaseModel):
    model_config = ConfigDict(extra="ignore")
    user_id: str
    timestamp: datetime = Field(default_factory=utcnow)
    equity_usdc: float
    reserve_usdc: float
    deployed_usdc: float


class PaperState(BaseModel):
    """Paper trading virtual wallet state."""
    model_config = ConfigDict(extra="ignore")
    user_id: str
    usdc_balance: float = 1000.0
    initial_balance: float = 1000.0
    updated_at: datetime = Field(default_factory=utcnow)
