"""
telegram.py — Outbound alert delivery via the Telegram Bot API.

All messages are sent to every configured chat ID concurrently using
asyncio.gather(). A failure for one recipient never blocks another.
HTML parse mode is used throughout to support bold/italic formatting.
"""

import asyncio
import logging

import aiohttp

from src import config

logger = logging.getLogger(__name__)

_API_URL = "https://api.telegram.org/bot{token}/sendMessage"


async def send_alert(message: str) -> None:
    """
    Deliver *message* to all configured Telegram chat IDs concurrently.

    Silently skips delivery if the bot token or chat IDs are not configured,
    logging a warning instead of raising an exception.
    """
    if not config.TELEGRAM_BOT_TOKEN:
        logger.error("send_alert: TELEGRAM_BOT_TOKEN is not configured")
        return

    if not config.TELEGRAM_CHAT_IDS:
        logger.warning("send_alert: no chat IDs configured — alert suppressed")
        return

    url = _API_URL.format(token=config.TELEGRAM_BOT_TOKEN)
    await asyncio.gather(*[_post(url, cid, message) for cid in config.TELEGRAM_CHAT_IDS])


async def _post(url: str, chat_id: str, message: str) -> None:
    """Send a single message to one chat ID. Logs errors without re-raising."""
    payload = {"chat_id": chat_id, "text": message, "parse_mode": "HTML"}
    try:
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=False)
        ) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    logger.error(
                        "Telegram delivery failed | chat_id=%s status=%s body=%s",
                        chat_id, resp.status, body,
                    )
                else:
                    logger.debug("Telegram alert sent | chat_id=%s", chat_id)
    except Exception:
        logger.exception("Telegram send error | chat_id=%s", chat_id)
