# v1: Original Limit Orders
This is the original predictive strategy. It places Limit Orders at the 50% retracement level of an active Fair Value Gap.
It achieves the best possible entry price but endures immediate drawdown as it waits for the turnaround.

**Backtest Results (5 Years):**
- Total Trades: 4172
- Win Rate: 91.68%
- Net PnL: $3617.30

**Key Takeaways:**
This version is highly statistically successful in a backtest environment. The main issue in live trading is that small micro-accounts ($20) might get blown during the "intra-candle drawdown" before the trade turns in the right direction. Trading this on a slightly larger account or with the smallest possible lot size is recommended.
