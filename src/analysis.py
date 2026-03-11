"""
analysis.py — Technical indicator calculation and GPT-powered macro regime detection.

Two responsibilities:
  1. calculate_technicals() — pure-Python indicator maths on OHLCV DataFrames.
  2. analyze_macro_regime() — sends multi-timeframe price data + news headlines
     to GPT-4o-mini and classifies the current market bias.
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from src import config
from src.clients import finnhub_client, openai_client

logger = logging.getLogger(__name__)


# ── Data models ───────────────────────────────────────────────────────────────

@dataclass
class MarketRegime:
    """Represents the current macro directional bias for XAUUSD."""
    status: str = "NEUTRAL"        # BULLISH | BEARISH | NEUTRAL
    confidence: float = 0.0        # 0.0 – 1.0
    reasoning: str = ""
    last_updated: datetime | None = None


@dataclass
class Technicals:
    """Derived price indicators used as context for the sniper signal scan."""
    current_price: float
    ema_20: float
    high_volume: bool              # True if current volume > 1.5× 10-bar SMA
    day_high: float                # Max high over the last 24 H1 candles
    day_low: float                 # Min low over the last 24 H1 candles
    fib_0_5: float                 # 50% Fibonacci retracement of day range
    fib_0_618: float               # 61.8% Fibonacci retracement of day range
    recent_high: float             # Rolling high over all supplied H1 candles
    recent_low: float              # Rolling low over all supplied H1 candles


# ── News ──────────────────────────────────────────────────────────────────────

async def get_finnhub_news() -> list[str]:
    """
    Fetch recent forex headlines from Finnhub and filter for gold/USD relevance.
    Returns up to 5 headline strings; returns [] on API failure so the caller
    can continue without news context.
    """
    try:
        news = finnhub_client.general_news("forex", min_id=0)
        return [
            item["headline"]
            for item in news
            if "gold" in item["headline"].lower() or "usd" in item["headline"].lower()
        ][:5]
    except Exception:
        logger.exception("Finnhub API error — proceeding without news")
        return []


# ── Technicals ────────────────────────────────────────────────────────────────

def calculate_technicals(df_1h: pd.DataFrame, df_15m: pd.DataFrame) -> Technicals | None:
    """
    Derive EMA-20, volume spike flag, and Fibonacci retracement levels.

    - EMA and volume are calculated on M15 candles for micro-level precision.
    - Fibonacci levels use the high/low range of the last 24 H1 candles
      as a proxy for the current day's trading range.

    Returns None when either DataFrame is empty or data is insufficient.
    """
    if df_15m.empty or df_1h.empty:
        logger.warning("calculate_technicals: empty input DataFrames")
        return None

    df = df_15m.copy()
    df["ema_20"] = df["close"].ewm(span=config.EMA_SPAN, adjust=False).mean()
    df["vol_sma"] = df["volume"].rolling(window=config.VOLUME_SMA_WINDOW).mean()

    current_close: float = float(df["close"].iloc[-1])
    current_ema: float = float(df["ema_20"].iloc[-1])
    current_vol: float = float(df["volume"].iloc[-1])
    vol_sma: float = float(df["vol_sma"].iloc[-1])

    high_volume = (
        bool(current_vol > config.VOLUME_SPIKE_MULTIPLIER * vol_sma)
        if not np.isnan(vol_sma)
        else False
    )

    last_24h = df_1h.tail(config.FIBONACCI_LOOKBACK_HOURS)
    day_high: float = float(last_24h["high"].max())
    day_low: float = float(last_24h["low"].min())
    fib_range = day_high - day_low

    return Technicals(
        current_price=current_close,
        ema_20=current_ema,
        high_volume=high_volume,
        day_high=day_high,
        day_low=day_low,
        fib_0_5=day_low + config.FIB_LEVEL_50 * fib_range,
        fib_0_618=day_low + config.FIB_LEVEL_618 * fib_range,
        recent_high=float(df_1h["high"].max()),
        recent_low=float(df_1h["low"].min()),
    )


# ── Macro regime ──────────────────────────────────────────────────────────────

async def analyze_macro_regime(
    df_4h: pd.DataFrame,
    df_1h: pd.DataFrame,
    news_headlines: list[str],
    regime: MarketRegime,
) -> MarketRegime:
    """
    Use GPT-4o-mini to classify the current Gold market bias.

    Sends the last 5 closes on H4 and H1 alongside up to 5 news headlines.
    Updates and returns the passed-in MarketRegime object in place so the
    main loop holds a single mutable reference throughout the session.

    On API failure the existing regime is returned unchanged — the bot
    continues operating with the last known bias rather than crashing.
    """
    if df_4h.empty or df_1h.empty:
        logger.warning("analyze_macro_regime: empty candle data — skipping")
        return regime

    closes_4h = df_4h["close"].tail(5).tolist()
    closes_1h = df_1h["close"].tail(5).tolist()
    news_block = "\n".join(f"- {h}" for h in news_headlines) or "No relevant headlines."

    prompt = (
        "Analyze Gold (XAUUSD) market regime using multi-timeframe price data and news.\n\n"
        f"4H Closes (last 5): {closes_4h}\n"
        f"1H Closes (last 5): {closes_1h}\n\n"
        f"Recent Headlines:\n{news_block}\n\n"
        "Classify the market bias as BULLISH, BEARISH, or NEUTRAL.\n"
        'Respond with JSON only: {"regime": "...", "confidence": 0.0, "reasoning": "..."}'
    )

    try:
        response = await openai_client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=[
                {"role": "system", "content": "You are a professional forex market analyst."},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
        )
        data: dict = json.loads(response.choices[0].message.content)
        regime.status = str(data.get("regime", "NEUTRAL")).upper()
        regime.confidence = float(data.get("confidence", 0.0))
        regime.reasoning = str(data.get("reasoning", ""))
        regime.last_updated = datetime.now()
        logger.info(
            "Macro regime updated | status=%s confidence=%.2f",
            regime.status, regime.confidence,
        )
    except Exception:
        logger.exception("Macro analysis failed — retaining previous regime")

    return regime
