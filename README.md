# GoldBot — XAUUSD Sniper Signal System

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)
![OpenAI](https://img.shields.io/badge/GPT--4o--mini-412991?style=flat&logo=openai&logoColor=white)
![MetaTrader5](https://img.shields.io/badge/MetaTrader5-Windows-00A86B?style=flat)
![Telegram](https://img.shields.io/badge/Alerts-Telegram-26A5E4?style=flat&logo=telegram&logoColor=white)
![AWS EC2](https://img.shields.io/badge/Deployed-AWS%20EC2-FF9900?style=flat&logo=amazonaws&logoColor=white)
![AsyncIO](https://img.shields.io/badge/Async-AsyncIO-blue?style=flat)
![License](https://img.shields.io/badge/License-MIT-green?style=flat)

> **Alert-only mode.** This bot identifies high-probability Gold setups and delivers them via Telegram. It never submits orders automatically — every trade requires deliberate human confirmation.

---

## Overview

GoldBot is an asynchronous algorithmic trading signal system for **XAUUSD (Gold/USD)**. It orchestrates four external APIs concurrently to produce structured trade setups using a three-stage analysis pipeline:

1. **Macro regime detection** — GPT-4o-mini classifies the market as BULLISH, BEARISH, or NEUTRAL using multi-timeframe price data and live news.
2. **Technical confluence** — EMA-20, volume-spike detection, and Fibonacci retracement levels from the current day's range.
3. **Sniper entry** — GPT-4o-mini identifies the nearest unmitigated order block and returns a limit-order entry with a defined stop loss and take profit.

All signals are delivered to Telegram with entry, SL, TP, R:R ratio, and position size pre-calculated.

**Live performance (tracked since deployment):**
- Win rate: **45%**
- Risk:Reward ratio: **1:3**
- Expected value per trade: **+0.8R**

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        AWS EC2 (Windows)                            │
│                                                                     │
│  ┌──────────┐    ┌─────────────────────────────────────────────┐   │
│  │          │    │              GoldBot Process                 │   │
│  │  MT5     │◄──►│                                             │   │
│  │ Terminal │    │  main.py  (async event loop)                │   │
│  │ (XM      │    │     │                                       │   │
│  │ Arabia)  │    │     ├── Every 2h ──► analysis.py            │   │
│  │          │    │     │                  │                    │   │
│  └──────────┘    │     │                  ├── mt5_client.py    │   │
│                  │     │                  │   (H4 + H1 candles)│   │
│                  │     │                  │                    │   │
│                  │     │                  ├── Finnhub API      │   │
│                  │     │                  │   (news headlines) │   │
│                  │     │                  │                    │   │
│                  │     │                  └── OpenAI API       │   │
│                  │     │                      (regime GPT call)│   │
│                  │     │                                       │   │
│                  │     ├── Every 4h ──► signals.py             │   │
│                  │     │                  │                    │   │
│                  │     │                  ├── mt5_client.py    │   │
│                  │     │                  │   (H4+H1+M15)      │   │
│                  │     │                  │                    │   │
│                  │     │                  ├── analysis.py      │   │
│                  │     │                  │   (Technicals)     │   │
│                  │     │                  │                    │   │
│                  │     │                  └── OpenAI API       │   │
│                  │     │                      (sniper GPT call)│   │
│                  │     │                                       │   │
│                  │     └── Every 1h ──► Heartbeat log          │   │
│                  │                                             │   │
│                  └─────────────────────────────────────────────┘   │
│                                        │                            │
└────────────────────────────────────────┼────────────────────────────┘
                                         │
                                         ▼
                              ┌─────────────────────┐
                              │   Telegram Bot API  │
                              └─────────┬───────────┘
                                        │ concurrent delivery
                              ┌─────────┴───────────┐
                              ▼                     ▼
                        Recipient 1           Recipient 2
                        (Trader)              (Reviewer)
```

---

## Tech Stack

| Component | Technology | Purpose |
|---|---|---|
| Runtime | Python 3.11+, AsyncIO | Concurrent API orchestration |
| Market data | MetaTrader5 (MT5 API) | OHLCV candles, account info |
| News feed | Finnhub API | Real-time forex/gold headlines |
| AI analysis | OpenAI GPT-4o-mini | Regime classification + order block detection |
| Alerts | Telegram Bot API | Signal delivery to multiple recipients |
| Deployment | AWS EC2 (Windows Server) | Required for MT5 terminal |
| HTTP client | aiohttp | Non-blocking Telegram delivery |

---

## Project Structure

```
gold_trading/
├── src/
│   ├── __init__.py
│   ├── config.py        # All constants, env loading, startup validation
│   ├── clients.py       # Singleton API clients (OpenAI, Finnhub)
│   ├── mt5_client.py    # MT5 connection, candle fetching, account info
│   ├── analysis.py      # Technicals, Fibonacci, GPT macro regime
│   ├── signals.py       # Order block scan, lot sizing, TradeSignal model
│   └── telegram.py      # Concurrent multi-recipient alert delivery
├── logs/
│   └── bot.log          # Structured runtime log (gitignored)
├── main.py              # Orchestration loop — no business logic
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── STRATEGY.md          # Trading logic explained for non-traders
```

---

## Setup

### Prerequisites

- Windows machine (MT5 requires Windows)
- Python 3.11+
- MetaTrader 5 terminal installed and logged in
- Accounts for: OpenAI, Finnhub, Telegram

### 1. Clone and install

```bash
git clone https://github.com/yourname/gold-trading-bot.git
cd gold-trading-bot

python -m venv venv
venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your credentials
```

### 3. Run

```bash
python main.py
```

The bot will send a startup confirmation to Telegram and begin its analysis cycle.

---

## Environment Variables

| Variable | Required | Description | Example |
|---|---|---|---|
| `OPENAI_API_KEY` | Yes | OpenAI API key | `sk-proj-...` |
| `FINNHUB_API_KEY` | Yes | Finnhub API key | `d64b04...` |
| `TELEGRAM_BOT_TOKEN` | Yes | Token from @BotFather | `8318578709:AAH-...` |
| `TELEGRAM_CHAT_ID_1` | Yes | Primary recipient chat ID | `2091777872` |
| `TELEGRAM_CHAT_ID_2` | No | Secondary recipient chat ID | `1145584199` |
| `MT5_LOGIN` | Yes | MT5 account number | `168116139` |
| `MT5_PASSWORD` | Yes | MT5 account password | `...` |
| `MT5_SERVER` | Yes | MT5 broker server name | `XMGlobal-MT5 2` |
| `RISK_PERCENTAGE` | No | Fraction of balance to risk per trade | `0.01` (1%) |
| `SYMBOL` | No | MT5 symbol name (broker-specific) | `GOLD#` |

> Symbol names vary by broker. Common variants: `GOLD#`, `XAUUSD`, `Gold`.

---

## How Signal Generation Works

### Stage 1 — Macro Regime (every 2 hours)

The bot fetches the last 5 closes from both the H4 and H1 timeframes, along with up to 5 recent gold/USD news headlines from Finnhub. These are sent to GPT-4o-mini, which classifies the overall market bias:

```
BULLISH  — bias toward long positions only
BEARISH  — bias toward short positions only
NEUTRAL  — no directional edge; sniper scan is skipped
```

The regime acts as a **first-pass filter**. No trade signals are generated when the macro context is unclear.

### Stage 2 — Technical Confluence

On every sniper scan, the bot derives the following from raw OHLCV data:

- **EMA-20** on M15 — price relative to the short-term mean
- **Volume spike** — current bar volume vs. 10-bar SMA (threshold: 1.5×)
- **Fibonacci retracement** — 50% and 61.8% levels calculated from the 24-hour H1 high/low range

These indicators are passed as context alongside raw candle data to the sniper prompt.

### Stage 3 — Sniper Entry (every 4 hours)

GPT-4o-mini receives 10 recent H4 and H1 candles and is instructed to:

1. Identify the nearest **unmitigated order block** (a candle or zone where institutional orders were left unfilled)
2. Set a **limit order** at that level to catch the pullback
3. Define SL below the order block and TP at the next structural level, targeting minimum 1:3 R:R

If no high-quality setup exists, it returns `NO_TRADE` and no alert is sent.

---

## Risk:Reward Mathematics

Every signal includes a pre-calculated lot size and R:R ratio. Here is how they are derived:

### Lot Sizing (Fixed Fractional)

```
risk_amount  = account_balance × RISK_PERCENTAGE
risk_per_lot = (sl_distance / tick_size) × tick_value
lot_size     = risk_amount / risk_per_lot
```

For example, with a $10,000 balance, 1% risk, and a 15-pip SL on Gold:

```
risk_amount  = $10,000 × 0.01   = $100
risk_per_lot = (15 / 0.01) × $1 = $1,500
lot_size     = $100 / $1,500    = 0.07 lots
```

The result is clamped to the broker's `volume_min`, `volume_max`, and `volume_step`.

### Expected Value

With a 45% win rate and 1:3 R:R, the expected value per trade is:

```
EV = (win_rate × reward) − (loss_rate × risk)
EV = (0.45 × 3R)  − (0.55 × 1R)
EV = 1.35R − 0.55R
EV = +0.80R per trade
```

This means the strategy is profitable in expectation even without improving the win rate — the R:R ratio does the heavy lifting.

---

## Deliberate Design Decisions

**Why alert-only?** Algorithmic order execution introduces slippage, partial fills, connectivity risk, and regulatory complexity. Alert-only mode keeps the human in the loop for order entry while automating the analysis that would otherwise take hours manually.

**Why GPT for regime detection?** Price data alone is insufficient during macro events (Fed decisions, geopolitical shocks). GPT acts as a cheap NLP layer that reads news headlines and contextualises them against price structure — a task that is straightforward for an LLM but tedious to implement with rules.

**Why limit orders, not market orders?** Limit orders at order blocks fill at better prices than the current market, improving the effective R:R of every trade.

---

## Disclaimer

This software is provided for **educational and research purposes only**. It is not financial advice. Past performance — including the 45% win rate and +0.8R EV cited above — does not guarantee future results. Trading foreign exchange and commodities carries significant risk of loss. Never trade with money you cannot afford to lose.

The author is not a licensed financial advisor. Use this software at your own risk.
