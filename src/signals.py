"""
signals.py — Sniper entry detection and position sizing.

check_sniper_setup() asks GPT-4o-mini to identify unmitigated order blocks
and returns a structured TradeSignal with entry, SL, TP, and lot size.

calculate_lot_size() implements fixed fractional position sizing — risk is
always capped at RISK_PERCENTAGE of current account balance regardless of
how far the stop loss is from entry.
"""

import json
import logging
from dataclasses import dataclass

import pandas as pd

from src import config
from src import mt5_client
from src.analysis import MarketRegime, Technicals
from src.clients import openai_client

logger = logging.getLogger(__name__)


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class TradeSignal:
    """A fully qualified limit-order setup ready to be communicated via Telegram."""
    signal_type: str    # BUY_LIMIT | SELL_LIMIT
    entry: float
    stop_loss: float
    take_profit: float
    lot_size: float
    reasoning: str

    @property
    def risk_reward(self) -> float:
        """R:R expressed as the TP multiple of the SL distance (e.g. 3.0 = 1:3)."""
        sl_dist = abs(self.entry - self.stop_loss)
        tp_dist = abs(self.take_profit - self.entry)
        return round(tp_dist / sl_dist, 2) if sl_dist else 0.0


# ── Position sizing ───────────────────────────────────────────────────────────

def calculate_lot_size(entry_price: float, stop_loss_price: float) -> float:
    """
    Size a position so a full stop-out equals exactly RISK_PERCENTAGE of balance.

    Formula:
        risk_amount   = balance × RISK_PERCENTAGE
        risk_per_lot  = (sl_distance / tick_size) × tick_value
        lots          = risk_amount / risk_per_lot

    The result is clamped to the broker's volume_min / volume_max and rounded
    to the nearest volume_step. Falls back to MIN_LOT_SIZE on any data error.
    """
    account = mt5_client.get_account_info()
    if account is None:
        logger.error("Position sizing failed: account info unavailable")
        return config.MIN_LOT_SIZE

    symbol_info = mt5_client.get_symbol_info(config.SYMBOL)
    if symbol_info is None:
        logger.error("Position sizing failed: symbol info unavailable for %s", config.SYMBOL)
        return config.MIN_LOT_SIZE

    sl_distance = abs(entry_price - stop_loss_price)
    if sl_distance == 0:
        return config.MIN_LOT_SIZE

    tick_size: float = symbol_info.trade_tick_size
    tick_value: float = symbol_info.trade_tick_value
    if tick_size == 0 or tick_value == 0:
        return config.MIN_LOT_SIZE

    risk_amount = account.balance * config.RISK_PERCENTAGE
    risk_per_lot = (sl_distance / tick_size) * tick_value
    raw_lots = risk_amount / risk_per_lot

    lot_step: float = symbol_info.volume_step
    lot_size = round(raw_lots / lot_step) * lot_step
    lot_size = max(lot_size, symbol_info.volume_min)
    lot_size = min(lot_size, symbol_info.volume_max)
    return round(lot_size, 2)


# ── Sniper scan ───────────────────────────────────────────────────────────────

async def find_sniper_setup(
    technicals: Technicals,
    df_4h: pd.DataFrame,
    df_1h: pd.DataFrame,
    regime: MarketRegime,
) -> TradeSignal | None:
    """
    Identify the nearest unmitigated order block and propose a limit entry.

    Sends 10 recent candles from H4 and H1 alongside derived technicals and
    the current macro bias to GPT-4o-mini. The model returns an entry, SL,
    TP, and reasoning; lot size is then calculated locally.

    Returns None when:
      - The macro regime is NEUTRAL (no directional edge).
      - GPT returns NO_TRADE.
      - The API call fails.
      - The response cannot be parsed.
    """
    if regime.status == "NEUTRAL":
        logger.info("Sniper scan skipped: regime is NEUTRAL")
        return None

    candles_4h = df_4h.tail(10)[["time", "high", "low", "close"]].to_dict("records")
    candles_1h = df_1h.tail(10)[["time", "high", "low", "close"]].to_dict("records")

    prompt = (
        "You are a strategic swing trader specialising in order block entries.\n\n"
        f"Macro Regime: {regime.status} (confidence: {regime.confidence:.0%})\n"
        f"Current Price: {technicals.current_price}\n"
        f"EMA-20 (M15): {technicals.ema_20:.2f}\n"
        f"Volume Spike: {'Yes' if technicals.high_volume else 'No'}\n"
        f"Day High: {technicals.day_high} | Day Low: {technicals.day_low}\n"
        f"Fib 50%: {technicals.fib_0_5:.2f} | Fib 61.8%: {technicals.fib_0_618:.2f}\n\n"
        f"Recent 4H Candles: {candles_4h}\n"
        f"Recent 1H Candles: {candles_1h}\n\n"
        "Identify the nearest unmitigated ORDER BLOCK or SUPPLY/DEMAND ZONE "
        "and return the optimal limit order for a pullback entry with minimum 1:3 R:R.\n\n"
        'Respond with JSON only:\n'
        '{"signal": "BUY_LIMIT"|"SELL_LIMIT"|"NO_TRADE", '
        '"entry": <float>, "stop_loss": <float>, "take_profit": <float>, '
        '"reasoning": "..."}'
    )

    try:
        response = await openai_client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert sniper trader. Focus on order blocks and high R:R setups.",
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
        )
        data: dict = json.loads(response.choices[0].message.content)
        signal_type: str = str(data.get("signal", "NO_TRADE")).upper()

        if "LIMIT" not in signal_type:
            logger.info("Sniper scan: no trade identified")
            return None

        entry = float(data["entry"])
        sl = float(data["stop_loss"])
        tp = float(data["take_profit"])
        lot_size = calculate_lot_size(entry, sl)

        signal = TradeSignal(
            signal_type=signal_type,
            entry=entry,
            stop_loss=sl,
            take_profit=tp,
            lot_size=lot_size,
            reasoning=str(data.get("reasoning", "")),
        )
        logger.info(
            "Sniper signal | type=%s entry=%.2f sl=%.2f tp=%.2f rr=1:%.1f lots=%.2f",
            signal.signal_type, signal.entry, signal.stop_loss,
            signal.take_profit, signal.risk_reward, signal.lot_size,
        )
        return signal

    except (KeyError, ValueError):
        logger.exception("Sniper: GPT returned unparseable signal data")
        return None
    except Exception:
        logger.exception("Sniper analysis failed")
        return None
