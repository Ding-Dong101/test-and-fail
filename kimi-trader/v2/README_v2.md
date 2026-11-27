# Multi-Asset Portfolio Scalper EA v2.0

> **Professional-grade multi-symbol trading system for FundedNext Stellar Instant accounts.**
>
> **Account:** $2,000 | **Lot:** Fixed 0.01 | **Symbols:** XAUUSD, BTCUSD, EURUSD, USDJPY
>
> **Philosophy:** Diversification + Opportunity Ranking + Correlation Guards = Sustainable Prop Firm Growth

---

## Table of Contents

1. [What Makes This Different](#what-makes-this-different)
2. [The Strategy — How I Would Trade $2K](#the-strategy)
3. [Asset-Specific Tuning](#asset-specific-tuning)
4. [Portfolio Architecture](#portfolio-architecture)
5. [Correlation Management](#correlation-management)
6. [Installation & Setup](#installation--setup)
7. [Configuration Guide](#configuration-guide)
8. [Risk Management](#risk-management)
9. [Monitoring & Logs](#monitoring--logs)
10. [Troubleshooting](#troubleshooting)
11. [Performance Expectations](#performance-expectations)
12. [Disclaimers](#disclaimers)

---

## What Makes This Different

### v1.1 (Single Asset) vs v2.0 (Multi-Asset)

| Feature | v1.1 Single Asset | v2.0 Multi-Asset |
|---------|-------------------|------------------|
| **Symbols** | XAUUSD only | XAUUSD, BTCUSD, EURUSD, USDJPY |
| **Diversification** | None — all risk in one asset | 4 asset classes reduce single-asset blowup |
| **Opportunity Selection** | Trade or don't trade XAUUSD | Ranks ALL symbols, takes the BEST setup |
| **Correlation Guards** | None | Prevents stacking risk-on or USD-directional exposure |
| **Max Positions** | 1 | 2 (1 per correlation bucket) |
| **Sessions** | London/NY only | Asset-specific optimal windows |
| **Strategy** | One-size-fits-all pullback | Asset-tuned: crypto breakout, gold momentum, forex pullback |
| **TP Targets** | $5 / $10 fixed | $3-$20 asset-specific (forex tight, crypto wide) |
| **SL Logic** | 1.5x ATR for all | 1.5x-2.0x ATR per asset volatility |

---

## The Strategy — How I Would Trade $2K

### Core Philosophy

If I had $2,000 in a FundedNext Instant account and needed to pass while respecting the 6% trailing drawdown, here's exactly how I would trade:

**1. Never put all eggs in one basket.**
XAUUSD can gap $50 against you on geopolitical news. BTCUSD can dump 5% in 10 minutes. A single-asset EA is one bad candle away from account termination. By diversifying across 4 uncorrelated assets, no single event can wipe you out.

**2. Only trade the BEST setup at any moment.**
The EA scans all 4 symbols every 5 seconds. It calculates a probability score (0-100) for each. Only the highest-scoring opportunity that passes all guards gets capital. If XAUUSD is choppy but EURUSD has a perfect pullback, the EA trades EURUSD. This is **opportunity ranking**, not symbol rotation.

**3. Correlation is the silent killer.**
Gold and Bitcoin often move together during risk-off events. EURUSD and USDJPY are both USD-directional and often inverse. The EA enforces a **correlation bucket system**:
- **Bucket A (Commodity/Crypto):** XAUUSD or BTCUSD — max 1 position
- **Bucket B (Forex):** EURUSD or USDJPY — max 1 position
- **Total:** Max 2 positions across all symbols

This means you can hold XAUUSD + EURUSD (uncorrelated), but never XAUUSD + BTCUSD (correlated risk-on).

**4. Asset-specific parameters are non-negotiable.**
A 50-point SL works for Gold but would be a disaster for EURUSD. A $5 TP is great for Gold but too wide for forex. Each symbol has its own:
- Timeframes (Gold: 1m/5m, Crypto: 5m/15m, Forex: 5m/15m)
- SL distances (Crypto: 50-300 points, Forex: 3-15 pips)
- TP targets (Crypto: $10-$20, Forex: $3-$6)
- Session filters (Crypto trades overnight, Forex doesn't)
- Spread guards (Crypto: 200 points, Forex: 20 points)

**5. Small, consistent wins compound.**
With 0.01 lots and max 3 trades/day, the target is:
- 2-3 winning trades per day
- $3-$20 per trade depending on asset and score
- $10-$40 per day
- $50-$200 per week
- First payout ($100) in 1-2 weeks
- Sustainable 5-10% monthly growth

---

## Asset-Specific Tuning

### XAUUSD (Gold) — "The Momentum Scalper"

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| **Timeframes** | 1m entry / 5m trend / 15m bias | Gold is volatile; 1m timing is crucial |
| **Strategy** | Trend pullback | Wait for 5m trend, enter on 1m pullback to EMA/BB |
| **TP** | $5 (score 55-79) / $10 (score 80+) | Gold moves fast; $5-$10 is 1-2 ATR moves |
| **SL** | 1.5x ATR, clamped 3.0-15.0 | Tight enough to survive, wide enough to breathe |
| **Sessions** | London 08-11 GMT, NY 13-16 GMT | Gold is most liquid during these overlaps |
| **Spread Guard** | 50 points | Gold spreads widen quickly; skip if > 50 |
| **Best For** | London open volatility, NY momentum | |

### BTCUSD (Bitcoin) — "The Breakout Hunter"

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| **Timeframes** | 5m entry / 15m trend / 1h bias | Crypto is too noisy on 1m; 5m filters noise |
| **Strategy** | Breakout + momentum | Crypto trends harder than forex; ride momentum |
| **TP** | $10 (score 55-79) / $20 (score 80+) | BTC moves $100s; wider targets capture trends |
| **SL** | 2.0x ATR, clamped 50-300 | Crypto needs wider stops to avoid wick stops |
| **Sessions** | Asian 00-03, London 08-11, NY 13-23:59 | Crypto trades 24/7; NY session has highest volatility |
| **Spread Guard** | 200 points | Crypto spreads are naturally wider |
| **Extras** | ADX + MACD confirmation | Only trade when ADX > 25 and MACD aligns |
| **Best For** | NY session breakouts, weekend gaps (if broker allows) | |

### EURUSD — "The Precision Pullback"

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| **Timeframes** | 5m entry / 15m trend / 1h bias | Forex is mean-reverting on 1m; 5m is cleaner |
| **Strategy** | Trend pullback | EURUSD trends during London/NY, mean-reverts otherwise |
| **TP** | $3 (score 55-79) / $6 (score 80+) | Forex moves less; $3 is ~20-30 pips at 0.01 lot |
| **SL** | 1.5x ATR, clamped 0.0003-0.0015 | ~3-15 pips — tight and precise |
| **Sessions** | London 08-11, NY 13-16 | EURUSD is dead outside these windows |
| **Spread Guard** | 20 points (2.0 pips) | Tight spread guard for forex efficiency |
| **Best For** | London open, NY overlap, ECB/Fed news | |

### USDJPY — "The Tokyo-London Bridge"

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| **Timeframes** | 5m entry / 15m trend / 1h bias | Same as EURUSD — forex precision |
| **Strategy** | Trend pullback | JPY has unique Tokyo session behavior |
| **TP** | $3 (score 55-79) / $6 (score 80+) | Same as EURUSD |
| **SL** | 1.5x ATR, clamped 0.03-0.15 | ~3-15 pips in JPY terms |
| **Sessions** | Tokyo 00-03, London 08-11, NY 13-16 | JPY respects all 3 sessions |
| **Spread Guard** | 20 points | Tight like EURUSD |
| **Best For** | Tokyo open (JPY-specific moves), London/NY | |

---

## Portfolio Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    MULTI-ASSET PORTFOLIO EA                  │
├─────────────────────────────────────────────────────────────┤
│  SYMBOL SCANNER (every 5s)                                  │
│  ├── XAUUSD: Score = 87 (BUY)  → Bucket: COMMODITY         │
│  ├── BTCUSD: Score = 62 (BUY)  → Bucket: CRYPTO            │
│  ├── EURUSD: Score = 71 (SELL) → Bucket: FOREX            │
│  └── USDJPY: Score = 45        → NO SIGNAL                 │
├─────────────────────────────────────────────────────────────┤
│  OPPORTUNITY RANKER                                         │
│  1. XAUUSD (87) → Best opportunity                         │
│  2. EURUSD (71) → Second best                              │
│  3. BTCUSD (62) → Rejected (lower score)                   │
├─────────────────────────────────────────────────────────────┤
│  PORTFOLIO MANAGER                                          │
│  Current Positions: 0                                       │
│  Bucket A (COMMODITY/CRYPTO): EMPTY                        │
│  Bucket B (FOREX): EMPTY                                   │
│  Action: Take XAUUSD (Bucket A) + EURUSD (Bucket B)        │
├─────────────────────────────────────────────────────────────┤
│  RISK MANAGER                                               │
│  Daily Trades: 2/3 ✓                                       │
│  Daily Loss: $0/$40 ✓                                      │
│  Trailing DD: 0.8% ✓                                       │
│  Consistency: OK ✓                                         │
└─────────────────────────────────────────────────────────────┘
```

### Why Only 2 Positions?

With 0.01 lots per symbol:
- **Margin usage:** ~2-5% of account (extremely conservative)
- **Portfolio heat:** Even if both positions hit SL simultaneously, max loss is ~$20-$40
- **FundedNext compliance:** Well within margin and drawdown limits
- **Psychological:** Managing 2 positions is clean; 4+ becomes chaotic

### The "Quality Gate" for Second Position

If 1 position is already open, a new signal must score **≥ 70** to open a second position. This prevents taking a mediocre second trade just because you have capacity.

---

## Correlation Management

### The Problem

On a risk-off day (war news, bank failure, etc.):
- XAUUSD spikes UP
- BTCUSD often spikes UP ("digital gold" narrative)
- EURUSD may spike UP (USD weakness)
- USDJPY spikes DOWN (JPY safe haven)

If you held XAUUSD + BTCUSD, you'd have **2x long risk-on exposure**. A sudden reversal hits you twice.

### The Solution: Correlation Buckets

| Bucket | Symbols | Max Positions |
|--------|---------|---------------|
| **A: Risk Assets** | XAUUSD, BTCUSD | 1 |
| **B: Forex Majors** | EURUSD, USDJPY | 1 |

**Allowed combinations:**
- ✅ XAUUSD + EURUSD (uncorrelated)
- ✅ BTCUSD + USDJPY (uncorrelated)
- ✅ XAUUSD only
- ✅ EURUSD + USDJPY (both forex, but different directions possible)

**Blocked combinations:**
- ❌ XAUUSD + BTCUSD (both risk-on commodities)
- ❌ EURUSD + USDJPY (both USD-directional, often inverse)

*Note: EURUSD + USDJPY is blocked because they're in the same bucket. Even though they can move independently, they share USD exposure. The EA enforces 1 forex position at a time to keep things simple and safe.*

---

## Installation & Setup

### Prerequisites

1. **Python 3.8+**
2. **MetaTrader 5** with all 4 symbols visible in Market Watch
3. **FundedNext Stellar Instant** account ($2,000)

### Step 1: Install Dependencies

```bash
pip install MetaTrader5 pandas numpy pytz
```

### Step 2: Configure MT5

1. Open MetaTrader 5
2. **Tools → Options → Expert Advisors**
   - [x] Allow Automated Trading
   - [x] Allow DLL imports
3. **Market Watch** → Right-click → Show All
4. Verify these symbols are visible: `XAUUSD`, `BTCUSD`, `EURUSD`, `USDJPY`
   - Some brokers use: `XAUUSDm`, `BTCUSDT`, `EURUSDm`, `USDJPYm`
   - Edit the symbol list in the EA config if needed

### Step 3: Configure the EA

Open `multi_asset_portfolio_ea_v2.py` and edit the entry point:

```python
if __name__ == "__main__":
    # Adjust symbol names for your broker
    symbols = ["XAUUSD", "BTCUSD", "EURUSD", "USDJPY"]
    # symbols = ["XAUUSDm", "BTCUSDT", "EURUSDm", "USDJPYm"]  # Some prop firms

    global_cfg = GlobalConfig(
        starting_balance=2000.0,
        max_positions_total=2,
        max_trades_per_day=3,
        max_daily_loss=40.0,
        max_weekly_loss=80.0,
        daily_profit_target=50.0,
    )

    ea = MultiAssetPortfolioEA(symbols=symbols, global_cfg=global_cfg)
    ea.run()
```

### Step 4: Run

```bash
python multi_asset_portfolio_ea_v2.py
```

---

## Configuration Guide

### Symbol Profiles (Pre-Tuned)

These are already optimized in `SYMBOL_PROFILES`. Only change if you know what you're doing.

| Parameter | XAUUSD | BTCUSD | EURUSD | USDJPY |
|-----------|--------|--------|--------|--------|
| Entry TF | M1 | M5 | M5 | M5 |
| Trend TF | M5 | M15 | M15 | M15 |
| Bias TF | M15 | H1 | H1 | H1 |
| TP Low | $5 | $10 | $3 | $3 |
| TP High | $10 | $20 | $6 | $6 |
| SL ATR Mult | 1.5x | 2.0x | 1.5x | 1.5x |
| SL Min | 3.0 | 50.0 | 0.0003 | 0.03 |
| SL Max | 15.0 | 300.0 | 0.0015 | 0.15 |
| BE Profit | $2 | $5 | $1.50 | $1.50 |
| Trail Start | $3 | $8 | $2 | $2 |
| Trail Step | $1 | $2 | $0.50 | $0.50 |
| Spread Max | 50pts | 200pts | 20pts | 20pts |
| Sessions | London, NY | 24/7 | London, NY | Tokyo, London, NY |
| Bucket | COMMODITY | CRYPTO | FOREX | FOREX |

### Global Configuration

| Parameter | Default | Description |
|-----------|---------|-------------|
| `starting_balance` | 2000.0 | Your account size |
| `lot_size` | 0.01 | **DO NOT CHANGE** — FundedNext consistency rule |
| `max_positions_total` | 2 | Max open trades across all symbols |
| `max_positions_per_bucket` | 1 | Max per correlation bucket |
| `max_trades_per_day` | 3 | Total trades across ALL symbols |
| `max_daily_loss` | 40.0 | $40 daily loss cap |
| `max_weekly_loss` | 80.0 | $80 weekly loss cap |
| `daily_profit_target` | 50.0 | Soft cap for consistency |
| `max_trailing_dd_percent` | 6.0 | FundedNext rule |
| `ea_dd_buffer` | 1.5 | Stop trading at 4.5% drawdown |
| `max_margin_percent` | 50.0 | Margin usage guard |

---

## Risk Management

### 8 Layers of Protection

1. **Trailing Drawdown Guard** — Hard stop at 4.5% from equity peak (FundedNext limit is 6%)
2. **Daily Loss Cap** — $40/day across ALL symbols
3. **Weekly Loss Cap** — $80/week across ALL symbols
4. **Daily Trade Limit** — Max 3 trades/day TOTAL (not per symbol)
5. **Daily Profit Soft Cap** — $50/day to prevent "one big day" syndrome
6. **Consistency Guard** — Best day profit cannot exceed 35% of total profit
7. **Margin Guard** — Stops at 50% margin usage
8. **Correlation Guard** — Max 1 position per bucket, max 2 total

### Portfolio Heat Example

```
Scenario: Holding XAUUSD + EURUSD

XAUUSD: SL = 5.0 points = ~$5 risk
EURUSD: SL = 0.0005 = ~$5 risk
Total portfolio heat: ~$10 (0.5% of $2K)

Even if BOTH hit SL simultaneously:
Loss = $10 + commission ($0.07) = ~$10
Daily loss remaining: $30
Account drawdown: 0.5%
→ Completely safe, well within all limits
```

---

## Monitoring & Logs

### Log Output Example

```
2026-09-10 20:15:00 [INFO] ======================================================
2026-09-10 20:15:00 [INFO] MULTI-ASSET PORTFOLIO SCALPER EA v2.0
2026-09-10 20:15:00 [INFO] ======================================================
2026-09-10 20:15:00 [INFO] Symbols: ['XAUUSD', 'BTCUSD', 'EURUSD', 'USDJPY']
2026-09-10 20:15:00 [INFO] Lot: 0.01 | Max Positions: 2
2026-09-10 20:15:00 [INFO] Max Trades/Day: 3 | TP: Asset-specific
2026-09-10 20:15:00 [INFO] ======================================================
2026-09-10 20:15:00 [INFO] Account: 12345678 | Balance: $2000.00 | Equity: $2000.00
2026-09-10 20:15:00 [INFO]   XAUUSD: point=0.01, tick_value=$1.0000, spread=35pts
2026-09-10 20:15:00 [INFO]   BTCUSD: point=1.0, tick_value=$1.0000, spread=120pts
2026-09-10 20:15:00 [INFO]   EURUSD: point=0.00001, tick_value=$1.0000, spread=8pts
2026-09-10 20:15:00 [INFO]   USDJPY: point=0.001, tick_value=$0.9065, spread=7pts
2026-09-10 20:15:00 [INFO] Initialization complete.
2026-09-10 20:15:00 [INFO] EA running. Press Ctrl+C to stop.
2026-09-10 20:23:15 [INFO] BEST SIGNAL: XAUUSD BUY | Score: 87/100 | TP: $10 | Bucket: COMMODITY | SL: 4.2000
2026-09-10 20:23:16 [INFO] ORDER PLACED: BUY XAUUSD @ 1945.32, SL=1941.12, TP=1955.32, Score=87, TP$10
2026-09-10 20:45:22 [INFO] BREAKEVEN: XAUUSD Ticket 123456789 @ 1945.32
2026-09-10 21:12:08 [INFO] CLOSED: XAUUSD Ticket 123456789 Profit=$10.00
2026-09-10 21:15:00 [INFO] BEST SIGNAL: EURUSD SELL | Score: 74/100 | TP: $6 | Bucket: FOREX | SL: 0.0008
2026-09-10 21:15:01 [INFO] ORDER PLACED: SELL EURUSD @ 1.08520, SL=1.08600, TP=1.08440, Score=74, TP$6
```

### State File: `multi_asset_portfolio_state.json`

```json
{
  "daily_trades": 2,
  "daily_pnl": 16.00,
  "daily_loss": 0.0,
  "weekly_pnl": 45.00,
  "highest_equity": 2045.00,
  "total_profit": 45.00,
  "best_day_profit": 16.00,
  "trade_history": [
    {"time": "2026-09-10T20:23:00+00:00", "symbol": "XAUUSD", "profit": 10.00, "score": 87},
    {"time": "2026-09-10T21:15:00+00:00", "symbol": "EURUSD", "profit": 6.00, "score": 74}
  ]
}
```

---

## Troubleshooting

### "Failed to select XAUUSD in Market Watch"
Your broker may use different symbol names. Check MT5 Market Watch and update:
```python
symbols = ["XAUUSDm", "BTCUSDT", "EURUSDm", "USDJPYm"]
```

### "No signals on any symbol"
- Check if you're outside all trading sessions
- Check if daily trade limit (3) is reached
- The EA is selective — no signal is better than a bad signal

### "BTCUSD not trading on weekends"
Some prop firms disable crypto on weekends. This is normal — the EA will resume Monday.

### "Only 1 position open despite 2 good setups"
The correlation bucket system blocks the second if it's in the same bucket. Wait for a cross-bucket opportunity.

### "DAILY TRADE LIMIT: 3 >= 3"
You've hit the daily cap. Trading resumes at midnight UTC. This is **by design** for FundedNext consistency.

---

## Performance Expectations

### Realistic Targets (Conservative)

| Metric | Target | Notes |
|--------|--------|-------|
| **Win Rate** | 55-65% | High-probability filtering |
| **Avg Winner** | $5-$12 | Asset-dependent |
| **Avg Loser** | $3-$8 | Tight SL management |
| **Trades/Day** | 1-3 | Max 3 hard limit |
| **Daily Profit** | $5-$30 | 2-3 wins, 0-1 loss |
| **Weekly Profit** | $25-$150 | Compounding |
| **Monthly Return** | 5-15% | Sustainable prop firm growth |
| **Max Drawdown** | <3% | Aggressive guard rails |
| **First Payout** | 1-3 weeks | At $100 profit (5%) |

### The Math

```
Day 1: 2 wins ($5 + $10) = +$15
Day 2: 1 win ($6) - 1 loss ($4) = +$2
Day 3: 2 wins ($3 + $8) = +$11
Day 4: 1 win ($5) = +$5
Day 5: 3 wins ($10 + $6 + $4) = +$20

Week 1 Total: +$53
Week 2 Total: +$48
Week 3 Total: +$61

Month 1: ~$160 (8% return)
→ First payout: $160 × 80% = $128
→ Account continues growing
```

---

## Disclaimers

> **⚠️ RISK WARNING**
>
> Trading forex, crypto, gold, and CFDs carries substantial risk of loss. This EA is a tool, not a guarantee of profit.
>
> **FundedNext Specific:**
> - The 6% trailing drawdown is calculated on **equity** (open P&L included), not balance
> - A single gap against an open position can breach your account
> - FundedNext charges an **additional EA usage fee** on MT4/MT5
> - FundedNext reserves the right to terminate accounts for "unusual trading patterns"
>
> **Multi-Asset Risks:**
> - Diversification reduces single-asset risk but does not eliminate market risk
> - Correlation breakdowns can occur during black swan events (all assets move together)
> - Crypto is especially volatile and may gap significantly
>
> **Before Live Trading:**
> 1. Run on **demo** for at least 2 weeks
> 2. Verify all 4 symbols work with your broker
> 3. Test during different sessions (London, NY, Tokyo)
> 4. Understand that no EA predicts the market — risk management is the only edge
>
> **The author is not responsible for trading losses, account terminations, or missed opportunities.**

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-09-04 | Initial single-asset XAUUSD EA |
| 1.1 | 2026-09-04 | Bug fixes (TP/SL calculation) |
| 2.0 | 2026-09-10 | Multi-asset portfolio system |

---

**Trade safe. Respect the drawdown. Compound small wins.** 🛡️
