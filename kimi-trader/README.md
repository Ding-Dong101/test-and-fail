# FundedNext Instant Scalper EA v1.0

> **A production-ready MT5 Python Expert Advisor engineered specifically for FundedNext Stellar Instant accounts.**
> 
> Optimized for: `$2,000 account | 0.01 lot | 1m & 5m timeframes | XAU/USD (Gold)`

---

## Table of Contents

1. [What This EA Does](#what-this-ea-does)
2. [Strategy Explained](#strategy-explained)
3. [FundedNext Compliance](#fundednext-compliance)
4. [Installation & Setup](#installation--setup)
5. [Configuration Guide](#configuration-guide)
6. [Risk Management Architecture](#risk-management-architecture)
7. [How the Probability Engine Works](#how-the-probability-engine-works)
8. [Trading Hours & Sessions](#trading-hours--sessions)
9. [Monitoring & Logs](#monitoring--logs)
10. [Troubleshooting](#troubleshooting)
11. [Important Disclaimers](#important-disclaimers)

---

## What This EA Does

This EA is a **multi-timeframe pullback trend scalper** that:

- **Scans 1-minute charts** for precise entry timing
- **Uses 5-minute charts** to determine the dominant trend direction
- **References 15-minute charts** for higher-timeframe bias confirmation
- **Calculates a probability score (0-100)** for every setup and only trades when the score is high enough
- **Sets Take Profit dynamically**: `$5` for moderate-probability setups, `$10` for high-probability setups
- **Uses a fixed 0.01 lot size** to maintain consistency and avoid FundedNext's "position size inconsistency" violation
- **Runs built-in prop-firm safety guards** that monitor your account equity tick-by-tick to prevent breaching FundedNext's 6% trailing drawdown rule

### Why This Strategy for FundedNext?

FundedNext Stellar Instant has **no daily loss limit** but enforces a strict **6% trailing maximum loss** calculated from your highest equity point. This means:

- If your $2,000 account grows to $2,100, your new loss floor becomes `$1,974` (6% below $2,100)
- If you then lose $126, your account is **terminated immediately**
- There is **no reset, no warning**

This EA was designed with that single constraint as the #1 priority. Every line of code exists to keep you inside that 6% corridor while still capturing profitable 1m/5m moves.

---

## Strategy Explained

### Core Concept: "Trend Pullback Scalping"

The EA does not try to catch tops and bottoms. It waits for an established trend on the 5-minute chart, then enters on a **pullback** on the 1-minute chart when probability is highest.

```
5m Chart (Trend Direction):
    Price ↑↑↑↑↑↑
    9 EMA above 21 EMA = UPTREND

    ↓ Pullback happens ↓

1m Chart (Entry Timing):
    Price dips to lower Bollinger Band
    RSI pulls back to 40-60 zone (not oversold, just resting)
    Bullish candlestick pattern forms (engulfing, pin bar, morning star)
    → ENTER LONG with SL below structure, TP $5 or $10
```

### Entry Conditions (ALL must align)

| Condition | Timeframe | Purpose |
|-----------|-----------|---------|
| 9 EMA > 21 EMA (or reverse for short) | 5m | Confirm trend direction |
| Price near 21 EMA or Bollinger Band edge | 5m / 1m | Identify pullback zone |
| RSI between 40-60 | 1m | Avoid buying exhausted moves |
| Bullish/Bearish candlestick pattern | 1m | Confirm rejection of pullback |
| ATR expanding | 5m | Ensure volatility is present |
| Volume above 20-bar average | 1m | Confirm institutional participation |
| Spread within acceptable range | Tick | Avoid high-spread entries |

### Exit Logic

- **Take Profit**: Dynamically set to `$5.00` or `$10.00` based on the probability score
- **Stop Loss**: 1.5 × ATR(14) on the 5m chart, clamped between minimum and maximum pip values
- **Breakeven**: When profit reaches `$2.00`, SL moves to entry price
- **Trailing Stop**: When profit reaches `$3.00`, a `$1.00` trailing stop activates

---

## FundedNext Compliance

This EA was built specifically around FundedNext's published rules. Here's how each rule is handled:

| FundedNext Rule | EA Implementation |
|-----------------|-------------------|
| **6% Trailing Max Loss** | Real-time equity monitor stops all trading at 4.5% drawdown from equity peak (1.5% safety buffer) |
| **No Daily Loss Limit** | Self-imposed `$40/day` (2%) and `$80/week` (4%) guards |
| **Consistency Rule** | Max 3 trades/day + daily profit soft cap at `$50` to prevent "one big day" syndrome |
| **Position Size Consistency** | Fixed 0.01 lot — never changes, no sudden spikes |
| **Margin Usage < 70%** | Hard stop at 50% margin usage |
| **No Martingale/Grid** | Single-position logic. No adding to losers, no grid orders |
| **No HFT** | 5-second loop delay, max 3 trades/day |
| **No Copy Trading** | Fully independent strategy execution |
| **EA Usage Fee** | Budget for FundedNext's additional EA fee on MT4/MT5 |

### Critical: The Trailing Drawdown Trap

This is the #1 reason traders lose FundedNext Instant accounts. Here's how the EA protects you:

```
Starting:  Balance $2,000 | Equity High: $2,000 | Floor: $1,880 (6%)

Day 1:     You make +$80  | Equity High: $2,080 | Floor: $1,955 (6%)
Day 2:     You lose -$50  | Equity High: $2,080 | Floor: STILL $1,955
Day 3:     You lose -$80  | Equity High: $2,080 | Floor: STILL $1,955
           → If you lose another $25, you hit $1,955 and the account DIES

The EA tracks your equity high-water mark and STOPS TRADING 
when you get within $30 of the 6% limit.
```

---

## Installation & Setup

### Prerequisites

1. **Python 3.8+** installed on your machine
2. **MetaTrader 5** installed and connected to your FundedNext account
3. **FundedNext Stellar Instant** account credentials
4. Basic familiarity with running Python scripts

### Step 1: Install Dependencies

```bash
pip install MetaTrader5 pandas numpy pytz
```

### Step 2: Configure MT5 for Automated Trading

1. Open MetaTrader 5
2. Go to **Tools → Options → Expert Advisors**
3. Check the following:
   - [x] Allow Automated Trading
   - [x] Allow DLL imports
   - [x] Allow WebRequest for listed URL (if using news filter API)
4. Click **OK**

### Step 3: Configure the EA

Open `fundednext_instant_scalper_ea.py` and edit the `Config` section at the bottom:

```python
config = Config(
    SYMBOL="XAUUSD",           # Trading symbol (XAUUSD recommended)
    LOT_SIZE=0.01,              # DO NOT CHANGE for FundedNext consistency
    TP_LOW=5.0,                 # $5 take profit
    TP_HIGH=10.0,               # $10 take profit
    MAX_TRADES_PER_DAY=3,       # Consistency guard
    MAX_DAILY_LOSS=40.0,        # $40 daily loss limit (2%)
    MAX_WEEKLY_LOSS=80.0,       # $80 weekly loss limit (4%)
    STARTING_BALANCE=2000.0,    # Your FundedNext account size
    USE_SESSION_FILTER=True,    # Trade only London/NY sessions
    USE_NEWS_FILTER=True,       # Enable news filter
)
```

### Step 4: Run the EA

```bash
python fundednext_instant_scalper_ea.py
```

You should see output like:

```
2026-09-04 18:15:00 [INFO] ==================================================================
2026-09-04 18:15:00 [INFO] FUNDEDNEXT INSTANT SCALPER EA v1.0
2026-09-04 18:15:00 [INFO] ==================================================================
2026-09-04 18:15:00 [INFO] Symbol: XAUUSD | Lot: 0.01 | TF: 1m/5m/15m
2026-09-04 18:15:00 [INFO] TP Targets: $5.0 / $10.0 | Max Daily Trades: 3
2026-09-04 18:15:00 [INFO] ==================================================================
2026-09-04 18:15:00 [INFO] Account: 12345678 | Balance: $2000.00 | Equity: $2000.00
2026-09-04 18:15:00 [INFO] Initialization complete. EA ready.
2026-09-04 18:15:00 [INFO] EA started. Press Ctrl+C to stop.
```

---

## Configuration Guide

### Recommended Symbols

| Symbol | Why | Notes |
|--------|-----|-------|
| **XAUUSD** (Gold) | Best for 1m/5m scalping. High volatility, clean trends | Recommended |
| **EURUSD** | Most liquid forex pair, tight spreads | TP will take longer to hit |
| **GBPUSD** | Good volatility, wider spreads | Monitor spread filter |
| **US30** | Index, strong trends | Check contract specifications |

### Key Parameters Explained

| Parameter | Default | Description |
|-----------|---------|-------------|
| `TP_LOW` | 5.0 | Dollar profit target for moderate-probability trades (score 55-79) |
| `TP_HIGH` | 10.0 | Dollar profit target for high-probability trades (score 80+) |
| `SCORE_MIN_TRADE` | 55 | Minimum probability score to take any trade |
| `SCORE_TP_HIGH` | 80 | Score threshold to use $10 TP instead of $5 |
| `SL_ATR_MULTIPLIER` | 1.5 | Stop Loss = 1.5 × ATR(14) on 5m chart |
| `MAX_TRADES_PER_DAY` | 3 | Hard daily trade limit for consistency |
| `MAX_DAILY_LOSS` | 40.0 | Self-imposed daily loss guard |
| `BREAKEVEN_PROFIT` | 2.0 | Move SL to entry when profit reaches $2 |
| `TRAILING_START` | 3.0 | Activate trailing stop at $3 profit |

### Session Times (GMT/UTC)

The EA only trades during the most liquid sessions:

- **London Session**: 08:00 - 11:00 GMT
- **New York Session**: 13:00 - 16:00 GMT

These are the overlap periods where volatility is highest and spreads are tightest. You can disable this with `USE_SESSION_FILTER = False`.

---

## Risk Management Architecture

This EA implements **7 layers of protection**:

### Layer 1: Trailing Drawdown Guard
Monitors your equity high-water mark in real-time. If your account equity drops to within 1.5% of the 6% FundedNext limit, ALL trading stops immediately.

### Layer 2: Daily Loss Cap
Even though FundedNext Instant has no daily loss limit, the EA enforces a `$40/day` hard stop. This prevents a single bad day from eating into your trailing buffer.

### Layer 3: Weekly Loss Cap
`$80/week` maximum loss. If hit, trading pauses until the next week.

### Layer 4: Consistency Score Guard
Tracks your best day's profit vs. total profit. If your best day exceeds 35% of total profits, the EA pauses to prevent the "one big day" violation.

### Layer 5: Margin Guard
Stops trading if margin usage exceeds 50% (well below FundedNext's 70% limit).

### Layer 6: Spread Filter
Prevents entries during high-spread periods (wider than 50 points for Gold).

### Layer 7: Single Position Rule
Only ONE trade open at a time. No pyramiding, no hedging, no adding to losers.

---

## How the Probability Engine Works

Every potential trade receives a score from 0-100. The EA only trades if the score is ≥ 55.

| Factor | Weight | What It Measures |
|--------|--------|------------------|
| Trend Alignment (5m + 15m) | 30 pts | Are both timeframes trending the same direction? |
| RSI Position | 20 pts | Is RSI in the optimal pullback zone (45-55)? |
| Bollinger Band Position | 15 pts | Is price near the band edge (reversal zone)? |
| ATR Expansion | 10 pts | Is volatility increasing (trend strengthening)? |
| Volume Spike | 10 pts | Is volume confirming the move? |
| Candlestick Pattern | 9 pts | Strength of reversal pattern (engulfing, pin bar, etc.) |
| Spread Quality | 5 pts | Is spread tight enough for clean execution? |

**Score Interpretation:**
- **55-79**: Moderate probability → `$5 TP`
- **80-100**: High probability → `$10 TP`
- **< 55**: No trade

---

## Trading Hours & Sessions

### Recommended Schedule

| Day | London (GMT) | New York (GMT) | Notes |
|-----|-------------|----------------|-------|
| Monday | 08:00-11:00 | 13:00-16:00 | Avoid first 2 hours (Asian rollover) |
| Tuesday | 08:00-11:00 | 13:00-16:00 | Best day for trends |
| Wednesday | 08:00-11:00 | 13:00-16:00 | Good liquidity |
| Thursday | 08:00-11:00 | 13:00-16:00 | Second-best day |
| Friday | 08:00-11:00 | Avoid after 15:00 | Close all before weekend |

### News Filter (Optional)

The EA has a placeholder for a news filter. To implement it:

1. Sign up for a free API at [ForexFactory](https://www.forexfactory.com) or [Investing.com]
2. Fetch high-impact news times for USD (and Gold-related news)
3. Add logic to skip trading 30 minutes before and after high-impact events
4. This prevents slippage and spread widening during NFP, FOMC, CPI, etc.

---

## Monitoring & Logs

### Log File: `fundednext_ea.log`

The EA logs every significant event:

```
2026-09-04 10:23:15 [INFO] SIGNAL: BUY | Score: 87/100 | TP: $10 | SL: 4.2pts | 5m Trend: UP | 15m Trend: UP | RSI: 48.3
2026-09-04 10:23:16 [INFO] ORDER PLACED: BUY XAUUSD @ 1945.32, SL=1941.12, TP=1955.32, Score=87, TP$10
2026-09-04 10:45:22 [INFO] BREAKEVEN SET: Ticket 123456789 @ 1945.32
2026-09-04 11:12:08 [INFO] POSITION CLOSED: Ticket 123456789, Profit: $10.00
2026-09-04 14:30:00 [WARNING] TRADING BLOCKED: DAILY TRADE LIMIT: 3 >= 3
```

### State File: `fundednext_ea_state.json`

Persists counters across EA restarts:

```json
{
  "daily_trades": 2,
  "daily_pnl": 7.50,
  "daily_loss": 0.0,
  "weekly_pnl": 15.00,
  "highest_equity": 2015.00,
  "total_profit": 15.00,
  "best_day_profit": 10.00
}
```

---

## Troubleshooting

### "MT5 initialize failed"
- Make sure MT5 is running
- Check that the terminal is not in "No Connection" state
- Verify your FundedNext account is logged in

### "Failed to select symbol: XAUUSD"
- Right-click in MT5 Market Watch and click "Show All"
- Some brokers use "XAUUSDm" or "GOLD" — update `SYMBOL` in config

### "ORDER FAILED: 10027"
- Error 10027 = TRADE_RETCODE_TRADE_NOT_ALLOWED
- Enable automated trading in MT5: Tools → Options → Expert Advisors → Allow Automated Trading

### "TRADING BLOCKED: DAILY LOSS LIMIT"
- The EA hit its self-imposed $40 daily loss
- Trading resumes automatically at midnight UTC

### "FUNDEDNEXT BREACH: Equity ... at or below 6% trailing limit"
- **CRITICAL**: Your account is about to breach FundedNext's trailing drawdown
- The EA has stopped trading to protect your account
- Review your trading log to understand what caused the drawdown

### EA not taking trades
Check these common causes:
1. Outside trading sessions (London/NY) — check your local time vs GMT
2. Probability score below 55 — this is normal, the EA is selective
3. Spread too wide — wait for better conditions
4. Already have 3 trades today — wait until tomorrow
5. Margin usage too high — close other positions

---

## Important Disclaimers

> **⚠️ RISK WARNING**
> 
> Trading forex, gold, and CFDs carries substantial risk of loss. Past performance does not guarantee future results. This EA is a tool, not a guarantee of profit.
>
> **FundedNext Specific Risks:**
> - The 6% trailing drawdown is calculated on **equity** (including open positions), not balance
> - A single large floating loss during volatile news can breach your account instantly
> - FundedNext reserves the right to terminate accounts for "unusual trading patterns" at their discretion
> - An additional EA usage fee applies when running EAs on FundedNext MT4/MT5 accounts
>
> **Before Going Live:**
> 1. Run the EA on a **demo account** for at least 2 weeks
> 2. Verify all guards trigger correctly (test by manually lowering limits)
> 3. Understand that no EA can predict the market — risk management is the only edge
>
> **The author is not responsible for any trading losses, account terminations, or missed profit opportunities.**

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-09-04 | Initial release |

---

## Support & Customization

This EA is provided as-is. For customization:
- Adjust indicator parameters in the `Config` class
- Modify session times to match your timezone
- Add a real news filter API integration
- Backtest on your broker's historical data before going live

**Good luck, trade safe, and respect the drawdown.** 🛡️
