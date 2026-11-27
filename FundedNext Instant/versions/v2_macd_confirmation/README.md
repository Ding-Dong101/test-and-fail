# v2: MACD Confirmation
This version replaced Limit Orders with Market Orders triggered by a MACD crossover on a lower timeframe.

**Backtest Results (5 Years):**
- Total Trades: 9
- Win Rate: 11.11%
- Net PnL: $-20.31 (Account Blown)

**Why it failed:**
MACD is a lagging indicator. By the time the crossover confirmed the reversal, the price had often already moved far out of the FVG, resulting in terrible entry prices and a broken Risk/Reward ratio.
