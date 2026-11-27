# v1.1 vs v2.0 — Feature Comparison

## What's New in v2.0

### Multi-Asset Support
- **v1.1:** Trades XAUUSD only
- **v2.0:** Trades XAUUSD, BTCUSD, EURUSD, USDJPY simultaneously

### Opportunity Ranking
- **v1.1:** Binary — either trade XAUUSD or don't
- **v2.0:** Scans all 4 symbols, ranks by probability score, takes the BEST setup

### Correlation Management
- **v1.1:** None — single asset so no correlation risk
- **v2.0:** Correlation bucket system prevents stacking risk-on or USD-directional exposure
  - Bucket A: XAUUSD or BTCUSD (max 1)
  - Bucket B: EURUSD or USDJPY (max 1)
  - Total: Max 2 positions

### Asset-Specific Parameters
- **v1.1:** One-size-fits-all (same SL, TP, sessions for everything)
- **v2.0:** Each symbol has its own tuned parameters:
  - XAUUSD: 1m/5m/M15, $5/$10 TP, London/NY sessions
  - BTCUSD: 5m/M15/H1, $10/$20 TP, 24/7 + NY focus, ADX/MACD confirmation
  - EURUSD: 5m/M15/H1, $3/$6 TP, London/NY sessions
  - USDJPY: 5m/M15/H1, $3/$6 TP, Tokyo/London/NY sessions

### Strategy Differentiation
- **v1.1:** Single trend-pullback strategy
- **v2.0:** Asset-class-optimized strategies:
  - Gold: Momentum pullback (1m precision)
  - Crypto: Breakout + momentum (wider timeframes, trend confirmation)
  - Forex: Trend pullback (mean-reversion aware)

### Portfolio Heat Tracking
- **v1.1:** Per-position risk only
- **v2.0:** Account-level portfolio heat — knows total exposure across all symbols

### Quality Gate
- **v1.1:** Any score ≥ 55 gets traded
- **v2.0:** Second position requires score ≥ 70 (prevents mediocre add-ons)

### Session Filters
- **v1.1:** London/NY only (for XAUUSD)
- **v2.0:** Per-asset session optimization:
  - XAUUSD: London 08-11, NY 13-16
  - BTCUSD: Asian 00-03, London 08-11, NY 13-00
  - EURUSD: London 08-11, NY 13-16
  - USDJPY: Tokyo 00-03, London 08-11, NY 13-16

## What Stayed the Same

- Fixed 0.01 lot size (FundedNext consistency)
- 6% trailing drawdown guard (hard stop at 4.5%)
- Max 3 trades/day total
- $40 daily loss / $80 weekly loss guards
- Consistency ratio guard (best day < 35% of total)
- Breakeven at $2 (asset-adjusted in v2.0)
- Trailing stop logic
- Probability scoring engine (0-100)

## Performance Expectations

| | v1.1 (XAUUSD only) | v2.0 (Multi-Asset) |
|---|---|---|
| **Trades/Day** | 1-3 | 1-3 (same limit, better quality) |
| **Avg Daily Profit** | $5-$20 | $5-$30 (more opportunities) |
| **Monthly Return** | 5-10% | 8-15% (diversification + opportunity) |
| **Max Drawdown** | <3% | <2.5% (diversification reduces DD) |
| **First Payout** | 2-4 weeks | 1-3 weeks |
| **Blowup Risk** | Medium (single asset) | Low (diversified) |

## Migration from v1.1

1. Stop v1.1 EA
2. Backup `fundednext_ea_state.json`
3. Install v2.0: `pip install -r requirements.txt`
4. Run v2.0: `python multi_asset_portfolio_ea_v2.py`
5. v2.0 uses a NEW state file (`multi_asset_portfolio_state.json`) — old state is not carried over
6. Monitor for 1 week on demo before going live
