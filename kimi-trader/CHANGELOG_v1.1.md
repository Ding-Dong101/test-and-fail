# FundedNext Scalper EA — Bug Fix Changelog v1.1

## Files Updated
- `fundednext_instant_scalper_ea.py` — Main EA (live trading)
- `backtest_fundednext.py` — Backtest engine

---

## CRITICAL BUG FIXES

### 1. Take Profit Price Calculation (BOTH files)
**Severity: CRITICAL**

**Bug:** `tp_points` was calculated as the raw number of MT5 points, then added directly to price without multiplying by the symbol's `point` value.

**Example for XAUUSD:**
- `point` = 0.01 (1 MT5 point = $0.01 price move)
- Target = $5 profit
- `tp_points = 5 / (0.01 * 1.0) = 500` points
- **Old code:** `tp = price + 500` → TP was 500.00 away from entry!
- **Fixed code:** `tp = price + (500 * 0.01) = price + 5.00` → Correct $5 target

**Impact:** In live trading, this meant TP was impossibly far away. Trades would essentially never hit TP and would instead get stopped out by trailing stops or run indefinitely.

**Fix:**
```python
# OLD (BROKEN)
tp_points = tp_dollar / (cfg.LOT_SIZE * tick_value)
tp = price + tp_points

# NEW (FIXED)
tp_points_count = tp_dollar / (cfg.LOT_SIZE * tick_value)
tp_price_move = tp_points_count * point
tp = price + tp_price_move
```

---

### 2. Trailing Stop Price Calculation (BOTH files)
**Severity: CRITICAL**

**Bug:** `cfg.TRAILING_STEP` (set to $1.00) was multiplied directly by `point` (0.01 for XAUUSD), resulting in a 0.01 price distance = $0.01 profit per step instead of $1.00.

**Example for XAUUSD:**
- `TRAILING_STEP = 1.0` (dollars)
- `point = 0.01`
- **Old code:** `new_sl = open_price + (1.0 * 0.01) = open_price + 0.01` → $0.01 trail step
- **Fixed code:** `new_sl = open_price + 1.00` → Correct $1.00 trail step

**Impact:** Trailing stop was essentially non-functional. It moved SL by microscopic amounts, providing no meaningful protection.

**Fix:**
```python
# OLD (BROKEN)
new_sl = pos_open + cfg.TRAILING_STEP * point

# NEW (FIXED)
trail_step_points = cfg.TRAILING_STEP_DOLLARS / (cfg.LOT_SIZE * tick_value)
trail_step_price_move = trail_step_points * point
new_sl = pos_open + trail_step_price_move
```

---

### 3. Breakeven Price Calculation (EA file)
**Severity: MODERATE**

**Bug:** Breakeven used raw dollar comparison but set SL to `open_price` directly. This worked by coincidence for XAUUSD (where $2 ≈ 2.00 price), but would be wrong for forex pairs where point values differ.

**Fix:** Now calculates the exact price distance for $2 profit and uses that for BE logic consistency.

---

### 4. Missing Daily Profit Soft Cap (Backtest)
**Severity: MODERATE**

**Bug:** The backtest did not enforce `cfg.DAILY_PROFIT_TARGET = 50.0`. This allowed the backtest to take unlimited profitable trades in a single day, giving unrealistic results and violating FundedNext's consistency expectations.

**Fix:** Added `daily_profit_cap` check that blocks new entries once daily P&L reaches $50.

---

### 5. Missing Commission Tracking (Backtest)
**Severity: MODERATE**

**Bug:** Backtest did not account for round-trip commission (~$3.50/lot, so $0.035 per 0.01 lot trade). Over hundreds of trades, this significantly skews results.

**Fix:** Added `COMMISSION = 3.5 * 0.01 = $0.035` deducted from every closed trade.

---

### 6. Confusing Variable Names (BOTH files)
**Severity: LOW**

**Bug:** `sl_pips` and `MAX_SL_PIPS` / `MIN_SL_PIPS` were misleading. For XAUUSD, these values represent **price distance** (e.g., 3.0 = $3.00 move = 300 points), not traditional pips.

**Fix:** Renamed to `sl_distance`, `MAX_SL_DISTANCE`, `MIN_SL_DISTANCE` and added documentation comments.

---

### 7. Missing Weekly/Consistency Tracking (Backtest)
**Severity: LOW**

**Bug:** The backtest did not track `weekly_loss` or `consistency_ratio`, so the weekly loss guard and consistency guard were not enforced.

**Fix:** Added weekly counter reset and consistency ratio calculation.

---

### 8. No Progress Indicator (Backtest)
**Severity: LOW**

**Bug:** Simulating 720,000 bars with no feedback left users wondering if the script was frozen.

**Fix:** Added progress prints every 5% of the simulation.

---

### 9. Buffer Zone `continue` Logic (Backtest)
**Severity: LOW**

**Bug:** The `continue` statements after drawdown/buffer checks were placed in a way that could theoretically skip position management on subsequent bars. While the current bar was already processed, the logic flow was confusing.

**Fix:** Restructured guard checks to explicitly only block new entries, with clear boolean flags (`in_buffer`, `daily_loss_hit`, etc.) and comments.

---

## Testing Recommendations

1. **Run backtest first** on at least 6 months of data to verify metrics look reasonable
2. **Check TP distances** in the log — for XAUUSD they should be ~5.00 or ~10.00 price points
3. **Verify trailing stop** moves by ~1.00 price point per step (not 0.01)
4. **Run on demo** for 1 week before live deployment
5. **Monitor the first few live trades** to confirm TP/SL levels match expectations

---

## Compatibility

- These fixes are **backward-compatible** with v1.0 state files
- The `fundednext_ea_state.json` format is unchanged
- Config parameters are unchanged (except internal renames)
