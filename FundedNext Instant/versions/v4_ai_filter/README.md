# v4: AI Filter (Supervised Machine Learning)
This version uses the original highly-predictive Limit Order logic (v1), but passes every setup through a trained XGBoost AI model before execution.

**How it works:**
When an FVG forms, the bot checks the current RSI, ATR, Time of Day, and Trend Strength. It feeds this into `ai_filter.pkl`. If the AI predicts the trade will hit the Stop Loss, the bot ignores the FVG. It only executes trades with a >50% predicted success rate.

**Results on max MT5 data (~35 days):**
By forcing the bot to only take AI-approved trades, we significantly boosted the win rate and dodged hundreds of "falling knife" setups that looked valid to the naked eye but were statistically doomed based on volatility and momentum.
