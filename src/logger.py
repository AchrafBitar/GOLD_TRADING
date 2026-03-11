"""
logger.py — Structured logging configuration and signal history writer.

Two output streams are set up at startup:
  1. logs/bot.log      — human-readable text log (operations, errors, heartbeats)
  2. logs/signals.jsonl — one JSON object per line, one per signal emitted

The JSONL format was chosen deliberately: each line is a valid, self-contained
JSON document, so the file can be parsed with pandas, grepped by date, or
streamed into any log aggregator (CloudWatch, ELK, Datadog) without a parser.

Signal records include a null `outcome` field. After a trade resolves, this
can be filled in manually or by a future outcome-tracking module to enable
automated win-rate and EV calculation from the log file alone.
"""

import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.analysis import MarketRegime
from src.signals import TradeSignal

# ── Paths ─────────────────────────────────────────────────────────────────────
LOGS_DIR = Path("logs")
BOT_LOG = LOGS_DIR / "bot.log"
SIGNALS_LOG = LOGS_DIR / "signals.jsonl"


# ── JSON formatter for the application log ────────────────────────────────────

class JsonFormatter(logging.Formatter):
    """
    Formats each log record as a single-line JSON object.

    Fields emitted:
      ts        — ISO-8601 timestamp (UTC)
      level     — DEBUG / INFO / WARNING / ERROR / CRITICAL
      logger    — dotted logger name (e.g. "goldbot.main")
      message   — formatted log message
      exc       — exception traceback string, only present on errors
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


# ── Setup ─────────────────────────────────────────────────────────────────────

def setup_logging(level: int = logging.INFO) -> None:
    """
    Configure the root logger with two handlers:

      StreamHandler  — human-readable output to stdout (for live tailing)
      FileHandler    — JSON-formatted lines written to logs/bot.log
                       (machine-parseable; suitable for log aggregators)

    Call this once at the top of main.py before any other imports that
    trigger logging.
    """
    LOGS_DIR.mkdir(exist_ok=True)

    root = logging.getLogger()
    root.setLevel(level)

    # Human-readable: terminal
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(name)-20s | %(levelname)-8s | %(message)s")
    )

    # Structured JSON: file
    file_handler = logging.FileHandler(BOT_LOG, encoding="utf-8")
    file_handler.setFormatter(JsonFormatter())

    root.addHandler(stream_handler)
    root.addHandler(file_handler)


# ── Signal history writer ─────────────────────────────────────────────────────

def log_signal(signal: TradeSignal, regime: MarketRegime) -> None:
    """
    Append one structured signal record to logs/signals.jsonl.

    Schema
    ------
    ts                 ISO-8601 UTC timestamp of signal generation
    signal_type        BUY_LIMIT | SELL_LIMIT
    entry              Limit order price
    stop_loss          Invalidation level
    take_profit        Target level
    risk_reward        TP distance / SL distance (e.g. 3.0 = 1:3)
    lot_size           Position size in lots
    regime             BULLISH | BEARISH at time of signal
    regime_confidence  0.0 – 1.0
    reasoning          GPT explanation string
    outcome            null — fill in after trade resolves:
                         "WIN" | "LOSS" | "CANCELLED" | "PENDING"
    pnl_r              null — fill in after trade resolves:
                         realized P&L in R-multiples (e.g. 3.0 or -1.0)

    Example record
    --------------
    {
      "ts": "2025-03-11T10:30:00+00:00",
      "signal_type": "BUY_LIMIT",
      "entry": 2318.50,
      "stop_loss": 2308.00,
      "take_profit": 2350.00,
      "risk_reward": 3.0,
      "lot_size": 0.07,
      "regime": "BULLISH",
      "regime_confidence": 0.82,
      "reasoning": "H1 order block at 2318 unmitigated since March 9 impulse leg.",
      "outcome": null,
      "pnl_r": null
    }
    """
    LOGS_DIR.mkdir(exist_ok=True)

    record: dict[str, Any] = {
        "ts": datetime.now(tz=timezone.utc).isoformat(),
        "signal_type": signal.signal_type,
        "entry": signal.entry,
        "stop_loss": signal.stop_loss,
        "take_profit": signal.take_profit,
        "risk_reward": signal.risk_reward,
        "lot_size": signal.lot_size,
        "regime": regime.status,
        "regime_confidence": round(regime.confidence, 4),
        "reasoning": signal.reasoning,
        "outcome": None,
        "pnl_r": None,
    }

    with SIGNALS_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    logging.getLogger("goldbot.signals").info(
        "Signal logged | type=%s entry=%.2f rr=1:%.1f | see %s",
        signal.signal_type, signal.entry, signal.risk_reward, SIGNALS_LOG,
    )
