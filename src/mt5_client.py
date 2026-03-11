"""
mt5_client.py — MetaTrader 5 connection and market data access.

Wraps the MT5 C-extension with typed, logged functions.
All callers should check return values: get_candles() returns an empty
DataFrame on failure; get_account_info() / get_symbol_info() return None.
"""

import logging

import pandas as pd
import MetaTrader5 as mt5

from src import config

logger = logging.getLogger(__name__)


def initialize() -> bool:
    """
    Start the MT5 terminal and authenticate with the configured account.
    Returns True on success, False on any failure.
    """
    if not mt5.initialize():
        logger.error("MT5 initialize() failed: %s", mt5.last_error())
        return False

    authorized = mt5.login(
        config.MT5_LOGIN,
        password=config.MT5_PASSWORD,
        server=config.MT5_SERVER,
    )
    if not authorized:
        logger.error("MT5 login failed: %s", mt5.last_error())
        return False

    logger.info("Connected to MT5 | server=%s | login=%s", config.MT5_SERVER, config.MT5_LOGIN)
    return True


def is_connected() -> bool:
    """Return True if the MT5 terminal is responsive."""
    return mt5.terminal_info() is not None


def get_candles(symbol: str, timeframe: int, n: int = 100) -> pd.DataFrame:
    """
    Fetch the last *n* closed OHLCV candles for *symbol* at *timeframe*.

    Returns an empty DataFrame on failure so callers can use `.empty` checks
    without try/except at every call site.
    """
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, n)
    if rates is None:
        logger.error(
            "Failed to fetch candles | symbol=%s timeframe=%s error=%s",
            symbol, timeframe, mt5.last_error(),
        )
        return pd.DataFrame()

    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df.rename(columns={"tick_volume": "volume"}, inplace=True)
    return df


def get_account_info() -> mt5.AccountInfo | None:
    """Return MT5 AccountInfo, or None if the terminal is unavailable."""
    return mt5.account_info()


def get_symbol_info(symbol: str) -> mt5.SymbolInfo | None:
    """Return MT5 SymbolInfo for *symbol*, or None if unavailable."""
    return mt5.symbol_info(symbol)


def shutdown() -> None:
    """Gracefully disconnect from the MT5 terminal."""
    mt5.shutdown()
    logger.info("MT5 connection closed")
