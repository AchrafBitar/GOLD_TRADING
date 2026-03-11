"""
main.py — GoldBot entry point and orchestration loop.

Responsibilities:
  - Validate configuration at startup.
  - Establish MT5 connection and send a startup notification.
  - Run three time-gated tasks in a single async loop:
      * Macro regime analysis (GPT-4o-mini) — every 2 hours
      * Heartbeat log — every 1 hour
      * Sniper order-block scan (GPT-4o-mini) — every 4 hours
  - Reconnect to MT5 automatically on connection loss.
  - Sleep during weekends when the forex market is closed.

ALERT ONLY — this bot never submits orders to MT5.
All trade signals are delivered exclusively via Telegram.
"""

import asyncio
import logging
import sys
from datetime import datetime

from src import config, mt5_client
from src import telegram
from src.analysis import MarketRegime, analyze_macro_regime, calculate_technicals, get_finnhub_news
from src.signals import find_sniper_setup
from src.logger import setup_logging, log_signal

# ── Logging ───────────────────────────────────────────────────────────────────
# setup_logging() replaces basicConfig: stdout gets human-readable text,
# logs/bot.log gets structured JSON lines for machine consumption.
setup_logging()
logger = logging.getLogger("goldbot.main")


# ── Startup banner ────────────────────────────────────────────────────────────

async def _send_startup_alert() -> None:
    account = mt5_client.get_account_info()
    account_line = (
        f"Account: <b>{account.login}</b> | "
        f"Balance: <b>{account.balance:.2f} {account.currency}</b>"
        if account
        else "Account: <i>unavailable</i>"
    )
    await telegram.send_alert(
        f"✅ <b>GoldBot Connected</b>\n"
        f"Server: <b>{config.MT5_SERVER}</b>\n"
        f"{account_line}\n"
        f"Symbol: <b>{config.SYMBOL}</b>\n"
        f"Risk per trade: <b>{config.RISK_PERCENTAGE * 100:.1f}%</b>\n"
        f"Mode: <b>ALERT ONLY — no auto-execution</b>\n"
        f"Started: <b>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</b>"
    )


# ── Main loop ─────────────────────────────────────────────────────────────────

async def main() -> None:
    config.validate_config()

    if not mt5_client.initialize():
        logger.critical("Failed to connect to MT5 — aborting")
        sys.exit(1)

    logger.info("GoldBot started | symbol=%s | mode=ALERT_ONLY", config.SYMBOL)
    await _send_startup_alert()

    regime = MarketRegime()
    last_macro_ts: float = 0.0
    last_heartbeat_ts: float = 0.0
    last_sniper_ts: float = 0.0

    while True:
        try:
            # ── Keep-alive check ──────────────────────────────────────────
            if not mt5_client.is_connected():
                logger.warning("MT5 connection lost — attempting reconnect")
                if not mt5_client.initialize():
                    logger.error("Reconnect failed — retrying in %ss", config.LOOP_TICK_SEC)
                    await asyncio.sleep(config.LOOP_TICK_SEC)
                    continue

            now = datetime.now()

            # ── Weekend gate ──────────────────────────────────────────────
            if now.weekday() >= 5:  # Saturday=5, Sunday=6
                logger.info("Market closed (weekend) — sleeping 1 hour")
                await asyncio.sleep(config.HEARTBEAT_INTERVAL_SEC)
                continue

            current_ts = now.timestamp()

            # ── Macro analysis (every 2 h) ────────────────────────────────
            if current_ts - last_macro_ts >= config.MACRO_INTERVAL_SEC:
                logger.info("Running macro analysis")
                df_4h = mt5_client.get_candles(config.SYMBOL, config.TIMEFRAME_H4, config.MACRO_CANDLE_COUNT)
                df_1h = mt5_client.get_candles(config.SYMBOL, config.TIMEFRAME_H1, config.MACRO_CANDLE_COUNT)
                news = await get_finnhub_news()
                regime = await analyze_macro_regime(df_4h, df_1h, news, regime)

                news_text = "\n".join(f"- {h}" for h in news) or "No relevant headlines."
                await telegram.send_alert(
                    f"📊 <b>Macro Update</b>\n"
                    f"Regime: <b>{regime.status}</b> "
                    f"(confidence: {regime.confidence:.0%})\n"
                    f"Reason: {regime.reasoning}\n\n"
                    f"<b>News:</b>\n{news_text}"
                )
                last_macro_ts = current_ts

            # ── Heartbeat (every 1 h) ─────────────────────────────────────
            if current_ts - last_heartbeat_ts >= config.HEARTBEAT_INTERVAL_SEC:
                logger.info(
                    "Heartbeat | regime=%s confidence=%.2f",
                    regime.status, regime.confidence,
                )
                last_heartbeat_ts = current_ts

            # ── Sniper scan (every 4 h) ───────────────────────────────────
            if current_ts - last_sniper_ts >= config.SNIPER_INTERVAL_SEC:
                logger.info("Running sniper scan")
                df_4h = mt5_client.get_candles(config.SYMBOL, config.TIMEFRAME_H4, config.SNIPER_CANDLE_COUNT)
                df_1h = mt5_client.get_candles(config.SYMBOL, config.TIMEFRAME_H1, config.SNIPER_CANDLE_COUNT)
                df_15m = mt5_client.get_candles(config.SYMBOL, config.TIMEFRAME_M15, config.SNIPER_CANDLE_COUNT)

                technicals = calculate_technicals(df_1h, df_15m)
                if technicals:
                    signal = await find_sniper_setup(technicals, df_4h, df_1h, regime)
                    if signal:
                        await telegram.send_alert(
                            f"🎯 <b>SNIPER SIGNAL</b>\n"
                            f"Type: <b>{signal.signal_type}</b>\n"
                            f"Entry: <b>{signal.entry}</b>\n"
                            f"Stop Loss: <b>{signal.stop_loss}</b>\n"
                            f"Take Profit: <b>{signal.take_profit}</b>\n"
                            f"R:R: <b>1:{signal.risk_reward}</b>\n"
                            f"Lot Size: <b>{signal.lot_size}</b>\n"
                            f"Reason: {signal.reasoning}"
                        )
                        log_signal(signal, regime)

                last_sniper_ts = current_ts

            await asyncio.sleep(config.LOOP_TICK_SEC)

        except Exception:
            logger.exception("Unhandled error in main loop — continuing")
            await asyncio.sleep(config.LOOP_TICK_SEC)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user (KeyboardInterrupt)")
    finally:
        mt5_client.shutdown()
