# Trading Strategy — Technical Reference

> This document explains the signal logic behind GoldBot for readers who
> understand software systems but may not have a trading background.
> Analogies are used throughout to bridge the gap.

---

## The Core Problem

Gold (XAUUSD) moves for reasons that are partly mechanical and partly
narrative. A price chart alone is not enough — you need to know *why* the
market is moving to have an edge. GoldBot combines three layers of analysis
to answer three questions before generating any signal:

| Question | Layer | Method |
|---|---|---|
| Which direction is the market moving? | Macro regime | GPT + multi-timeframe prices + news |
| Where are the key price levels? | Technical confluence | Fibonacci + EMA + volume |
| Where exactly do I enter? | Sniper entry | GPT + order block detection |

A signal is only generated when all three layers agree.

---

## Layer 1 — Macro Regime Detection

### The Concept

Think of the Gold market as a river. The macro regime tells you which
direction the river is flowing. Trading *against* the macro regime is like
swimming upstream — possible, but exhausting and low-probability.

GoldBot classifies the regime as one of three states:

```
BULLISH  — institutional money is net-long; bias is upward
BEARISH  — institutional money is net-short; bias is downward
NEUTRAL  — no clear directional consensus; no trades are taken
```

### How It Works

Every 2 hours, the bot:

1. Fetches the last 5 closes from the **H4 chart** (4-hour candles) — the
   "slow" timeframe that shows the week's structural trend.
2. Fetches the last 5 closes from the **H1 chart** (1-hour candles) — the
   "medium" timeframe that shows the day's developing structure.
3. Fetches up to 5 recent gold/USD headlines from Finnhub.
4. Sends all of this to GPT-4o-mini with the instruction to classify the
   regime and return a confidence score between 0 and 1.

### Why GPT for This?

Rules-based regime detection (e.g. "if price is above the 200 EMA, it's
bullish") breaks down during macro events — Fed rate decisions, geopolitical
shocks, inflation prints. These events cause price to move in ways that
violate standard technical rules.

GPT acts as a cheap NLP layer: it reads the news headlines, contextualises
them against the price structure, and produces a classification that a
rules-based system could not. It is not being asked to predict the future —
only to describe the current state.

---

## Layer 2 — Technical Confluence

Before the sniper scan runs, three technical indicators are computed from
raw price data. These are passed as structured context to the GPT sniper
prompt — they constrain the model's output toward levels that are supported
by the data.

### EMA-20 (Exponential Moving Average)

The EMA-20 is calculated on the **M15 chart** (15-minute candles). It
represents the short-term average price, weighted toward recent closes.

- Price **above** EMA-20 → short-term momentum is bullish
- Price **below** EMA-20 → short-term momentum is bearish

This is used as a micro-confirmation filter: a BUY signal should only
activate when a pullback touches a support level *while price is still
above its short-term mean*.

### Volume Spike Detection

Volume measures how many contracts were traded in a period. A spike in
volume signals that a large participant (institution, fund) has entered the
market — this is significant because large participants move price.

```
current_volume > 1.5 × average_volume(last 10 bars)  →  spike = True
```

Volume spikes near key levels confirm that a price zone is contested.
Levels with no volume history are less reliable as entry points.

### Fibonacci Retracement

When a market makes a significant move (up or down), it rarely goes in a
straight line. It retraces a portion of the move before continuing. The
Fibonacci sequence predicts the *depth* of that retracement with
surprisingly reliable accuracy.

GoldBot uses the **24-hour high/low range** from H1 candles as the swing:

```
fib_range  = day_high − day_low
fib_50.0%  = day_low + (0.500 × fib_range)
fib_61.8%  = day_low + (0.618 × fib_range)
```

The 61.8% level (the "golden ratio") is the most watched retracement in
professional trading. Pullbacks to this level in a trending market are
historically high-probability reversal zones.

---

## Layer 3 — Sniper Entry (Order Block Detection)

### The Concept

An **order block** is a specific candle or group of candles where a large
institutional order was placed. Price often returns to these zones because
the institution may have left unfilled orders there — acting as a magnet.

**The analogy:** imagine a large supermarket that buys 10,000 units of a
product at $50. If the price drops back to $50, the supermarket will buy
again, because that is their target price. This creates a support floor.
Order blocks are the equivalent in financial markets.

An **unmitigated** order block is one that price has not yet returned to
after the initial move. Once price revisits and "fills" the institutional
orders, the block is considered mitigated and loses its significance.

### How It Works

Every 4 hours, if the macro regime is not NEUTRAL:

1. The bot sends 10 recent H4 candles and 10 recent H1 candles to
   GPT-4o-mini alongside the computed technicals (EMA, volume, Fibonacci).
2. GPT is instructed to:
   - Identify the nearest **unmitigated order block** or supply/demand zone
   - Return a **limit order** price to catch the pullback to that zone
   - Define a stop loss *beyond* the order block (invalidation level)
   - Define a take profit at the next structural level
   - Target a minimum **1:3 risk-to-reward ratio**

3. If GPT returns `NO_TRADE`, no alert is sent. The scan runs again in 4 hours.

### Why Limit Orders, Not Market Orders?

A market order buys at the *current* price. A limit order sits at a *target*
price and waits for the market to come to it.

By waiting for price to pull back to an order block rather than chasing the
move, the bot:
- Gets a better entry price (lower for longs, higher for shorts)
- Places the stop loss closer (smaller risk per trade)
- Achieves a higher R:R ratio without changing the take profit

This is the "sniper" concept: patience, precision, one shot.

---

## The Full Signal Lifecycle

```
[Every 60s] Main loop checks timers
      │
      ├── [Every 2h] Macro analysis
      │       │
      │       ├── Fetch H4 + H1 closes  ──► mt5_client.py
      │       ├── Fetch news headlines   ──► Finnhub API
      │       └── GPT regime call        ──► OpenAI API
      │               │
      │               └── Updates MarketRegime (BULLISH/BEARISH/NEUTRAL)
      │                   Sends Telegram macro update
      │
      └── [Every 4h] Sniper scan
              │
              ├── Gate: skip if regime == NEUTRAL
              │
              ├── Fetch H4 + H1 + M15 candles  ──► mt5_client.py
              ├── Compute EMA, Fibonacci, volume ──► analysis.py
              └── GPT order block call           ──► OpenAI API
                      │
                      ├── NO_TRADE → silent, try again in 4h
                      │
                      └── BUY_LIMIT / SELL_LIMIT
                              │
                              ├── Calculate lot size    ──► signals.py
                              └── Send Telegram alert   ──► telegram.py
                                      │
                                      └── Delivered concurrently to
                                          all configured recipients
```

---

## Position Sizing — Fixed Fractional Risk

The lot size is calculated so that if the stop loss is hit, the account
loses exactly `RISK_PERCENTAGE` of its current balance — no more. This is
the industry-standard "fixed fractional" method.

```python
risk_amount  = balance × RISK_PERCENTAGE          # e.g. $10,000 × 0.01 = $100
risk_per_lot = (sl_distance / tick_size) × tick_value
lot_size     = risk_amount / risk_per_lot
```

The result is clamped to the broker's `volume_min`, `volume_max`, and
rounded to `volume_step`. These constraints are fetched live from MT5 to
handle broker-specific rules without hardcoding.

Because risk is fixed as a percentage of *current* balance, the position
size grows automatically as the account grows (compounding) and shrinks
during drawdowns (self-correcting).

---

## Expected Value

The strategy's profitability does not depend on winning most trades — it
depends on the reward being large enough relative to the risk.

```
Expected Value = (win_rate × reward) − (loss_rate × risk)
              = (0.45 × 3R) − (0.55 × 1R)
              = 1.35R − 0.55R
              = +0.80R per trade
```

At 1% risk per trade and 10 trades per month:

```
Monthly EV  = 10 trades × 0.80R × 1% = +8% expected monthly return
```

This is why R:R matters more than win rate: a strategy with a 40% win rate
and 1:3 R:R outperforms a 60% win rate strategy with 1:1 R:R over any
statistically significant sample.

---

## What This System Is Not

- It is **not** a fully autonomous trading system. Orders require human
  confirmation. This is a deliberate design decision — not a limitation.
- It is **not** a backtested black-box. The GPT components are non-deterministic;
  their output varies based on prompt context and model state.
- It is **not** financial advice. See the disclaimer in `README.md`.

The goal is to compress hours of manual chart analysis into an automated
alert, so the human trader can focus on the decision — not the research.
