"""
config.py — Central configuration and environment variable loading.

All constants live here. No magic numbers anywhere else in the codebase.
"""

import os
from dotenv import load_dotenv
import MetaTrader5 as mt5

load_dotenv()

# ── Symbol ────────────────────────────────────────────────────────────────────
SYMBOL: str = os.getenv("SYMBOL", "GOLD#")

# ── MT5 Timeframe constants ───────────────────────────────────────────────────
TIMEFRAME_H4: int = mt5.TIMEFRAME_H4
TIMEFRAME_H1: int = mt5.TIMEFRAME_H1
TIMEFRAME_M15: int = mt5.TIMEFRAME_M15

# ── Risk management ───────────────────────────────────────────────────────────
RISK_PERCENTAGE: float = float(os.getenv("RISK_PERCENTAGE", "0.01"))
MIN_LOT_SIZE: float = 0.01

# ── Candle history depth ──────────────────────────────────────────────────────
MACRO_CANDLE_COUNT: int = 100
SNIPER_CANDLE_COUNT: int = 50

# ── Loop intervals (seconds) ──────────────────────────────────────────────────
MACRO_INTERVAL_SEC: int = 7_200    # 2 hours
HEARTBEAT_INTERVAL_SEC: int = 3_600  # 1 hour
SNIPER_INTERVAL_SEC: int = 14_400   # 4 hours
LOOP_TICK_SEC: int = 60

# ── Technical indicator parameters ───────────────────────────────────────────
EMA_SPAN: int = 20
VOLUME_SMA_WINDOW: int = 10
VOLUME_SPIKE_MULTIPLIER: float = 1.5
FIBONACCI_LOOKBACK_HOURS: int = 24
FIB_LEVEL_50: float = 0.500
FIB_LEVEL_618: float = 0.618

# ── GPT model ─────────────────────────────────────────────────────────────────
OPENAI_MODEL: str = "gpt-4o-mini"

# ── API credentials ───────────────────────────────────────────────────────────
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
FINNHUB_API_KEY: str = os.getenv("FINNHUB_API_KEY", "")

# ── Telegram ──────────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_IDS: list[str] = [
    cid
    for cid in [
        os.getenv("TELEGRAM_CHAT_ID_1"),
        os.getenv("TELEGRAM_CHAT_ID_2"),
    ]
    if cid
]

# ── MT5 credentials ───────────────────────────────────────────────────────────
MT5_LOGIN: int = int(os.getenv("MT5_LOGIN", "0"))
MT5_PASSWORD: str = os.getenv("MT5_PASSWORD", "")
MT5_SERVER: str = os.getenv("MT5_SERVER", "")


def validate_config() -> None:
    """
    Raise ValueError if any required environment variable is missing or empty.
    Call this once at startup before initialising any API clients.
    """
    required: dict[str, str] = {
        "OPENAI_API_KEY": OPENAI_API_KEY,
        "FINNHUB_API_KEY": FINNHUB_API_KEY,
        "TELEGRAM_BOT_TOKEN": TELEGRAM_BOT_TOKEN,
        "MT5_LOGIN": str(MT5_LOGIN),
        "MT5_PASSWORD": MT5_PASSWORD,
        "MT5_SERVER": MT5_SERVER,
    }
    missing = [key for key, val in required.items() if not val or val == "0"]
    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")
    if not TELEGRAM_CHAT_IDS:
        raise ValueError(
            "At least one Telegram recipient must be set "
            "(TELEGRAM_CHAT_ID_1 or TELEGRAM_CHAT_ID_2)."
        )
