# v3: Fast Confirmation (Engulfing)
This version attempted to fix the limit order drawdown by waiting for a bullish/bearish engulfing candle inside the FVG before entering via Market Order. 
Lot size was locked to 0.01.

**Backtest Results (5 Years):**
- Total Trades: 23
- Win Rate: 26.09%
- Net PnL: $-15.05 (Account Blown)

**Why it failed:** 
Waiting for an engulfing confirmation meant entering late. However, the Stop Loss was kept wide (behind the FVG), ruining the Risk/Reward ratio. Risking $15 to make $5 required a massive win rate to break even, which wasn't sustainable.
