# FundedNext Instant Account — MT5 Python Expert Advisor (XAUUSD only)

A Python-based Expert Advisor (EA) for MetaTrader 5, built for a **FundedNext Instant
(Stellar Instant) $2,000** account. It trades **XAUUSD (Gold) only**, on the M1/M5
timeframes, at a fixed **0.01 lot**, targets **$5 or $10 per trade** depending on volatility
conditions, and is wrapped in a risk-management layer designed to keep it well inside
FundedNext's account rules — not just barely under them.

The EA will refuse to start if `config.json` isn't pointed at a gold symbol (it checks for
"XAU" in the symbol name), as a safety net against accidentally trading the wrong instrument.

> ⚠️ **This is not "set and forget."** Prop firm rules change, brokers differ, and no
> strategy wins every trade. Paper-trade or use a demo account first, read every section of
> this README, and re-verify FundedNext's current terms on your own dashboard before running
> this live on funded capital.

---

## 1. What the EA actually does

### Strategy: multi-timeframe trend-pullback with a volatility-adaptive target

The strategy was chosen because it's simple, well-understood, and — critically for a funded
account — it only trades *with* the prevailing short-term trend rather than trying to pick
tops/bottoms. High "win probability" in intraday trading comes from stacking a few
independent filters, not from a single magic indicator:

1. **Trend filter (M5).** EMA20 vs EMA50 on the 5-minute chart determines whether the bias
   is bullish, bearish, or "stand aside." Price must also be on the correct side of EMA50.
2. **Entry trigger (M1).** Once the M5 trend is established, the EA waits for the 1-minute
   EMA9 to cross back through EMA21 *in the direction of that trend* — i.e. a pullback that
   is resuming, not a random crossover.
3. **Momentum filter (RSI-14 on M1).** The crossover must occur while RSI is in a
   "confirms trend, not exhausted" zone (default: 45–68 for buys, 32–55 for sells). This
   filters out crossovers that happen during an already-overbought/oversold spike.
4. **Volatility-adaptive take profit (ATR-14 on M5).** The EA compares current ATR to its
   own recent average:
   - If volatility is running hot (ATR ≥ 1.15× its 50-bar average), the trade is given the
     **$10** target — there's more room for price to travel.
   - Otherwise it uses the tighter **$5** target, which is statistically easier to reach in
     calmer conditions and reduces time-in-market/exposure.
5. **Stop loss** is ATR-scaled (1.2× ATR by default), floored at a minimum distance, and then
   capped so the dollar risk on the trade never exceeds your configured per-trade risk limit
   — see Risk Management below.
6. **Optional breakeven move.** Once a trade is far enough in profit, its stop is moved to
   breakeven + a small buffer, so a reversal can't turn a winner into a loss.

This is a **scalping/intraday** approach by design, matching the M1/M5 timeframes and small
fixed-dollar targets you asked for. No martingale, no grid, no averaging down, and only one
position open at a time — all of which FundedNext (and virtually every prop firm) treats as
prohibited or high-risk behavior.

### Risk management layer

| Control | Default | Purpose |
|---|---|---|
| Lot size | Fixed 0.01 | As requested; keeps position sizing simple and small relative to a $2k account |
| Risk per trade | 0.5% of balance, capped at $15 | Stop-loss distance is sized so a loss never exceeds this |
| Max open positions | 1 | No stacking/grid/martingale |
| Max trades/day | 6 | Caps overtrading and revenge-trading risk |
| Soft daily loss stop | 3% | EA stops opening new trades for the day |
| Hard daily loss stop | 4.5% | Second, tighter tripwire in case losses accelerate |
| Overall drawdown buffer | Stops at 70% of your configured max DD (default 6%, so ~4.2%) | Leaves a real cushion before the account-level floor |
| Max spread filter | 50 points (~$0.50 on most gold quotes) | Skips trades when the broker spread is abnormally wide |
| Session window | Server hours 07:00–20:00 | Avoids illiquid overnight hours by default |
| Weekend flatten | Friday 20:00 server time | Closes all EA positions before rollover risk |

**Important:** the daily-loss and overall-drawdown numbers above are *self-imposed buffers*,
deliberately tighter than what I found published for FundedNext's Stellar Instant plan
(commonly described as a 6% trailing drawdown from the initial balance, with no separate
daily loss limit on that specific plan — unlike FundedNext's challenge/2-step accounts, which
do have a 5% daily limit). **Prop firm terms change often and differ by promotion/account
batch.** Before you run this live:

1. Log into your FundedNext dashboard and re-read the exact rules attached to *your specific*
   account (drawdown type — static vs trailing, daily limit if any, consistency rule, news
   restrictions, minimum trading days, prohibited strategies).
2. Update `config.json` → `risk_management` to match, keeping your own buffer under whatever
   the real number is. The EA is intentionally conservative by default so you have room to
   tighten it, not loosen it.
3. Check whether your account restricts trading around high-impact news. `avoid_news_window`
   is a stub flag in the config for you to wire up to a news calendar/API if your plan
   requires it — the EA does not fetch news itself.

### What the EA deliberately does **not** do

- No martingale, no grid, no hedging, no lot-size scaling after a loss.
- No holding positions into the weekend (configurable, on by default).
- No opening a second position while one is already open.
- No trading once either loss guardrail is hit for the day.

---

## 2. Files in this package

```
fundednext_ea/
├── fundednext_ea.py     # The EA itself
├── config.json           # All tunable settings — edit this, not the code
├── requirements.txt      # Python dependencies
└── README.md             # This file
```

---

## 3. Requirements

- **Windows**, because the official `MetaTrader5` Python package only talks to a MetaTrader 5
  terminal running on Windows. (On Mac/Linux you'd need a Windows VM, Wine, or a Windows VPS —
  a VPS is also generally a good idea for uptime on a funded account regardless of OS.)
- **MetaTrader 5 terminal**, installed and logged into your FundedNext MT5 account.
- **Python 3.10+**
- The packages in `requirements.txt`.

---

## 4. Setup

### Step 1 — Install MetaTrader 5 and log in

Download the MT5 terminal from FundedNext's dashboard (or MetaQuotes) and log in with the
credentials FundedNext gave you for your Instant account. Leave the terminal open — the
Python package connects to this running terminal, it doesn't run headless on its own.

In MT5: **Tools → Options → Expert Advisors** → check **"Allow algorithmic trading"**.

### Step 2 — Install Python dependencies

```bash
pip install -r requirements.txt
```

### Step 3 — Configure `config.json`

At minimum, set:

```json
"connection": {
  "symbol": "XAUUSD",
  "magic_number": 240901,
  "login": 12345678,
  "password": "your-mt5-password",
  "server": "FundedNext-Server"
}
```

If you'd rather not store your password in the file, leave `login`/`password`/`server` blank
and just log into the MT5 terminal manually before starting the script — it will attach to
that already-logged-in session.

Check the exact **gold symbol name** in your MT5 Market Watch — brokers vary
(`XAUUSD`, `XAUUSDm`, `XAUUSD.a`, `GOLD`, etc). It must match exactly, and it must contain
"XAU" or the EA's built-in safety check will refuse to start (see Section 5).

Review every field under `trading`, `strategy`, `risk_management`, and `session` and adjust
to your own risk tolerance and FundedNext's current published rules (see Section 1).

### Step 4 — Dry run first

Set `"dry_run": true` under `runtime` in `config.json`. The EA will log every trade it
*would* have placed without sending real orders. Watch the log for a day or two of market
hours and sanity-check the signals before flipping `dry_run` to `false`.

### Step 5 — Run it

```bash
python fundednext_ea.py
```

Leave the terminal window and MT5 open. Logs are written both to the console and to
`fundednext_ea.log` (path/name configurable in `config.json`).

To stop it, press `Ctrl+C` — it will shut down the MT5 connection cleanly. It does **not**
automatically close open positions on shutdown (so your SL/TP stay live in MT5 even if the
script isn't running) — only the scheduled weekend-flatten logic closes positions
proactively.

---

## 5. Notes specific to trading XAUUSD (Gold)

- **Confirm the exact symbol name.** Brokers list gold differently — `XAUUSD`, `XAUUSDm`,
  `XAUUSD.a`, `GOLD`, `GOLD.spot`, etc. Check your MT5 Market Watch and set
  `connection.symbol` to match exactly. The EA will refuse to start if the symbol doesn't
  contain "XAU" — if your broker uses a name like `GOLD` with no "XAU" in it, update the
  check at the top of `initialize_mt5()` in `fundednext_ea.py` accordingly.
- **Spreads widen sharply around news and rollover.** Gold spreads can jump from ~20–30
  points to several hundred around NFP, FOMC, CPI releases, and the daily rollover window.
  The `max_spread_points` filter (default 50) will naturally pause the EA during those
  windows — don't loosen this just to force more trades through.
- **Swaps/rollover are typically higher on gold than on major forex pairs**, and triple swap
  is usually charged on Wednesdays. This is another reason the weekend-flatten and
  no-stacking rules matter more here than on a pair like EURUSD.
- **Leverage on metals is often lower** than on forex majors even within the same account —
  this doesn't change position sizing here since lot size is fixed at 0.01, but it's worth
  knowing if you ever manually intervene.
- **Digits/point size**: most brokers quote gold to 2 decimal places (point = 0.01), which
  is why `min_sl_points` and `max_spread_points` are set an order of magnitude higher than
  you'd use on a 5-digit forex pair like EURUSD — the code auto-adjusts dollar-risk and
  dollar-TP conversions using the broker's actual tick value/size, but these two point-based
  settings are manual and worth double-checking against your broker's real quote precision.

---

## 6. Recommended practices for a funded account

- **Run it on a VPS** near your broker's server, not your home laptop — funded accounts get
  disqualified by connectivity gaps as often as by bad trades.
- **Start conservative.** Consider testing with the risk settings even tighter than the
  defaults for your first 1–2 weeks live, then loosen gradually once you trust the behavior
  on your specific broker's fills and spreads.
- **Watch the spread filter.** FundedNext's live spreads vary by symbol and session; if you
  see the EA skipping most bars, check `max_spread_points` against what your Market Watch
  actually shows for the symbol at the hours you trade.
- **This build is scoped to gold only, by design.** The EA and its magic number/risk
  tracking assume a single instance trading XAUUSD. If you later run more than one instance
  (e.g. against a different account), give each a distinct `magic_number` and treat their
  daily-loss guardrails as needing to be considered together, not independently.
- **Re-check consistency rules before requesting a payout.** Some FundedNext plans cap how
  much of your total profit can come from a single day (commonly cited around 30–40% on
  challenge-style plans). This EA's small, frequent, fixed-dollar targets naturally spread
  profit across many trades/days, but you're responsible for confirming this against your
  specific plan's payout terms.

---

## 7. Disclaimer

Trading forex/CFDs carries a high risk of loss, and past or backtested performance never
guarantees future results. This EA is a starting framework, not a guaranteed-profit system —
no such thing exists. You are responsible for testing it, understanding it, and complying
with FundedNext's (or any broker/prop firm's) current terms of service before using it on a
funded or live account.
