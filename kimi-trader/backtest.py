import sys
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import MetaTrader5 as mt5
from datetime import datetime, timedelta
import pytz

# Import core logic from the EA
from fundednext_instant_scalper_ea import Config, Indicators, ProbabilityEngine, CandlestickPatterns

def fetch_data(symbol, timeframe, max_count):
    print(f"Fetching up to {max_count} bars of {symbol} data for timeframe {timeframe}...")
    
    if not mt5.symbol_select(symbol, True):
        print(f"Failed to select {symbol} in Market Watch.")
        
    count = max_count
    rates = None
    
    # Fallback loop: MT5 throws 'Invalid params' if count exceeds the terminal's 'Max bars in chart' limit
    while count >= 1000:
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is not None and len(rates) > 0:
            break
            
        if count == max_count:
            # First failure, try MT5 default limit of 100,000
            count = 100000
        else:
            # Progressively reduce to find what the terminal allows
            count = count // 2
            
    if rates is None or len(rates) == 0:
        error_code = mt5.last_error()
        print(f"Failed to fetch ANY data for {symbol} on {timeframe}. Error code: {error_code}")
        print("Tip: Check if your broker uses a different symbol name (e.g., 'XAUUSDm' or 'GOLD').")
        return None
        
    if len(rates) < max_count:
        print(f"\n[!] WARNING: Only fetched {len(rates)} bars for timeframe {timeframe} instead of requested {max_count}.")
        print("[!] To perform a full 2-year backtest, you must change your MT5 settings:")
        print("[!] In MT5, go to Tools -> Options -> Charts -> Set 'Max bars in chart' to Unlimited.\n")
        
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def run_backtest():
    if not mt5.initialize():
        print("initialize() failed, error code =", mt5.last_error())
        print("Please ensure MetaTrader 5 is running and logged in.")
        return

    cfg = Config()
    
    # Define backtest period (~2 years in bars)
    # 2 years = ~500 trading days. 
    # M1: 500 * 1440 = 720,000 bars
    # M5: 500 * 288 = 144,000 bars
    # M15: 500 * 96 = 48,000 bars
    
    print("Starting backtest data fetch (~2 years of bars)")
    
    df_1m = fetch_data(cfg.SYMBOL, mt5.TIMEFRAME_M1, 720000)
    df_5m = fetch_data(cfg.SYMBOL, mt5.TIMEFRAME_M5, 144000)
    df_15m = fetch_data(cfg.SYMBOL, mt5.TIMEFRAME_M15, 48000)
    
    if df_1m is None or df_5m is None or df_15m is None:
        mt5.shutdown()
        return
        
    print("Pre-calculating indicators on 5m timeframe...")
    df_5m['ema_fast'] = Indicators.ema(df_5m['close'], cfg.EMA_FAST)
    df_5m['ema_slow'] = Indicators.ema(df_5m['close'], cfg.EMA_SLOW)
    df_5m['atr'] = Indicators.atr(df_5m['high'], df_5m['low'], df_5m['close'], cfg.ATR_PERIOD)
    df_5m['atr_avg'] = df_5m['atr'].rolling(10).mean()
    
    print("Pre-calculating indicators on 15m timeframe...")
    df_15m['ema_fast'] = Indicators.ema(df_15m['close'], cfg.EMA_FAST)
    df_15m['ema_slow'] = Indicators.ema(df_15m['close'], cfg.EMA_SLOW)
    
    print("Pre-calculating indicators on 1m timeframe...")
    df_1m['rsi'] = Indicators.rsi(df_1m['close'], cfg.RSI_PERIOD)
    bb_upper, _, bb_lower = Indicators.bollinger_bands(df_1m['close'], cfg.BB_PERIOD, cfg.BB_DEV)
    df_1m['bb_upper'] = bb_upper
    df_1m['bb_lower'] = bb_lower
    df_1m['vol_avg'] = df_1m['tick_volume'].rolling(20).mean()
    
    # Retrieve symbol specifications needed for calculation
    symbol_info = mt5.symbol_info(cfg.SYMBOL)
    if symbol_info is None:
        print(f"Could not get symbol info for {cfg.SYMBOL}")
        mt5.shutdown()
        return
        
    point = symbol_info.point
    tick_value = symbol_info.trade_tick_value
    
    mt5.shutdown()
    
    # We will iterate through 1m data, but we need 5m and 15m context
    # Merging 5m and 15m indicators to 1m dataframe using 'asof' merge
    print("Merging dataframes...")
    df_5m_reduced = df_5m[['ema_fast', 'ema_slow', 'atr', 'atr_avg']].add_suffix('_5m')
    df_15m_reduced = df_15m[['ema_fast', 'ema_slow']].add_suffix('_15m')
    
    # Reset index for merge_asof
    df_1m = df_1m.reset_index()
    df_5m_reduced = df_5m_reduced.reset_index()
    df_15m_reduced = df_15m_reduced.reset_index()
    
    df_merged = pd.merge_asof(df_1m, df_5m_reduced, on='time')
    df_merged = pd.merge_asof(df_merged, df_15m_reduced, on='time')
    
    df_merged.dropna(inplace=True)
    
    # Setup Backtester State
    balance = cfg.STARTING_BALANCE
    equity = cfg.STARTING_BALANCE
    highest_equity = equity
    
    position = None # None or dict
    
    # Daily Tracking
    current_day = None
    daily_trades = 0
    daily_loss = 0.0
    daily_pnl = 0.0
    
    # For plotting
    equity_curve = []
    balance_curve = []
    times = []
    
    prob_engine = ProbabilityEngine(cfg)
    patterns = CandlestickPatterns()
    
    print(f"Starting simulation over {len(df_merged)} minutes...")
    
    # Simulation loop
    for i in range(2, len(df_merged)):
        row = df_merged.iloc[i]
        
        timestamp = row['time']
        day = timestamp.date()
        current_time = timestamp.time()
        
        # Reset daily counters
        if day != current_day:
            current_day = day
            daily_trades = 0
            daily_loss = 0.0
            daily_pnl = 0.0
            
        price_open = row['open']
        price_high = row['high']
        price_low = row['low']
        price_close = row['close']
        
        # Check open positions first to see if they hit SL or TP during this minute
        if position is not None:
            pos_type = position['type']
            pos_sl = position['sl']
            pos_tp = position['tp']
            pos_open = position['open_price']
            
            # Simple simulation: assume price goes to open -> low -> high -> close for BUY
            # To be safe, if low <= SL, we hit SL. If high >= TP, we hit TP.
            closed = False
            profit = 0
            
            if pos_type == 'BUY':
                if price_low <= pos_sl:
                    profit = (pos_sl - pos_open) / point * tick_value * cfg.LOT_SIZE
                    closed = True
                elif price_high >= pos_tp:
                    profit = (pos_tp - pos_open) / point * tick_value * cfg.LOT_SIZE
                    closed = True
                else:
                    # Update equity
                    current_profit = (price_close - pos_open) / point * tick_value * cfg.LOT_SIZE
                    equity = balance + current_profit
                    
                    # Manage Breakeven & Trailing
                    if current_profit >= cfg.BREAKEVEN_PROFIT and pos_sl < pos_open:
                        position['sl'] = pos_open
                    if current_profit >= cfg.TRAILING_START:
                        new_sl = pos_open + cfg.TRAILING_STEP * point
                        if new_sl > position['sl'] + point:
                            position['sl'] = new_sl
            else: # SELL
                if price_high >= pos_sl:
                    profit = (pos_open - pos_sl) / point * tick_value * cfg.LOT_SIZE
                    closed = True
                elif price_low <= pos_tp:
                    profit = (pos_open - pos_tp) / point * tick_value * cfg.LOT_SIZE
                    closed = True
                else:
                    current_profit = (pos_open - price_close) / point * tick_value * cfg.LOT_SIZE
                    equity = balance + current_profit
                    
                    if current_profit >= cfg.BREAKEVEN_PROFIT and pos_sl > pos_open:
                        position['sl'] = pos_open
                    if current_profit >= cfg.TRAILING_START:
                        new_sl = pos_open - cfg.TRAILING_STEP * point
                        if new_sl < position['sl'] - point:
                            position['sl'] = new_sl
                            
            if closed:
                balance += profit
                equity = balance
                position = None
                
                daily_pnl += profit
                if profit < 0:
                    daily_loss += abs(profit)
        else:
            equity = balance
            
        highest_equity = max(highest_equity, equity)
        
        # Save state for plotting
        if i % 60 == 0: # Save once an hour to reduce plot size
            equity_curve.append(equity)
            balance_curve.append(balance)
            times.append(timestamp)
            
        # Check FundedNext rules
        max_allowed_equity = highest_equity * (1 - cfg.MAX_TRAILING_DD_PERCENT / 100)
        if equity <= max_allowed_equity:
            print(f"FUNDEDNEXT BREACH at {timestamp}! Equity {equity:.2f} <= {max_allowed_equity:.2f}")
            break
            
        buffer_equity = highest_equity * (1 - (cfg.MAX_TRAILING_DD_PERCENT - cfg.EA_DD_BUFFER) / 100)
        if equity <= buffer_equity:
            continue
            
        if daily_loss >= cfg.MAX_DAILY_LOSS:
            continue
            
        # Check sessions
        if cfg.USE_SESSION_FILTER:
            in_london = cfg.LONDON_START <= current_time <= cfg.LONDON_END
            in_ny = cfg.NY_START <= current_time <= cfg.NY_END
            if not (in_london or in_ny):
                continue
                
        # Look for Entry if no position
        if position is None:
            trend_5m = "UP" if row['ema_fast_5m'] > row['ema_slow_5m'] else "DOWN" if row['ema_fast_5m'] < row['ema_slow_5m'] else "NEUTRAL"
            trend_15m = "UP" if row['ema_fast_15m'] > row['ema_slow_15m'] else "DOWN" if row['ema_fast_15m'] < row['ema_slow_15m'] else "NEUTRAL"
            
            atr_val = row['atr_5m']
            atr_avg = row['atr_avg_5m']
            atr_expansion = atr_val > atr_avg * 1.2
            
            volume_spike = row['tick_volume'] > row['vol_avg'] * 1.3
            
            # BB Position
            bb_range = row['bb_upper'] - row['bb_lower']
            bb_pos = 2 * ((price_close - row['bb_lower']) / (bb_range + 1e-9)) - 1 if bb_range > 0 else 0
            
            # Since we iterate row by row, we can just slice the last 3 rows for candlestick patterns
            df_slice = df_merged.iloc[i-2:i+1]
            
            long_signal = False
            short_signal = False
            candle_score = 0
            
            if trend_5m == "UP":
                near_ema = abs(price_close - row['ema_slow_5m']) < atr_val * 0.5
                near_bb_lower = bb_pos < -0.3
                rsi_ok = cfg.RSI_LONG_MIN <= row['rsi'] <= cfg.RSI_LONG_MAX
                
                if (near_ema or near_bb_lower) and rsi_ok:
                    candle_score = patterns.detect_bullish_patterns(df_slice)
                    if candle_score >= 1:
                        long_signal = True
                        
            if trend_5m == "DOWN":
                near_ema = abs(price_close - row['ema_slow_5m']) < atr_val * 0.5
                near_bb_upper = bb_pos > 0.3
                rsi_ok = cfg.RSI_SHORT_MIN <= row['rsi'] <= cfg.RSI_SHORT_MAX
                
                if (near_ema or near_bb_upper) and rsi_ok:
                    candle_score = patterns.detect_bearish_patterns(df_slice)
                    if candle_score >= 1:
                        short_signal = True
                        
            if long_signal or short_signal:
                direction = "BUY" if long_signal else "SELL"
                score = prob_engine.calculate_score(
                    trend_5m=trend_5m, trend_15m=trend_15m, rsi_1m=row['rsi'], bb_position=bb_pos,
                    atr_expansion=atr_expansion, volume_spike=volume_spike, candle_score=candle_score, spread_ok=True
                )
                
                if score >= cfg.SCORE_MIN_TRADE:
                    tp_dollar = cfg.TP_HIGH if score >= cfg.SCORE_TP_HIGH else cfg.TP_LOW
                    sl_pips = max(min(atr_val * cfg.SL_ATR_MULTIPLIER, cfg.MAX_SL_PIPS), cfg.MIN_SL_PIPS)
                    
                    if direction == "BUY":
                        sl = price_close - sl_pips
                        tp_points = tp_dollar / (cfg.LOT_SIZE * tick_value) if tick_value > 0 else sl_pips * 2
                        tp = price_close + tp_points
                    else:
                        sl = price_close + sl_pips
                        tp_points = tp_dollar / (cfg.LOT_SIZE * tick_value) if tick_value > 0 else sl_pips * 2
                        tp = price_close - tp_points
                        
                    position = {
                        'type': direction,
                        'open_price': price_close,
                        'sl': sl,
                        'tp': tp
                    }
                    daily_trades += 1
                    
    print(f"Simulation finished! Final Balance: ${balance:.2f} | Highest Equity: ${highest_equity:.2f}")
    
    # Plotting
    plt.figure(figsize=(12, 6))
    plt.plot(times, balance_curve, label="Balance", color='blue', linewidth=2)
    plt.plot(times, equity_curve, label="Equity", color='orange', alpha=0.7)
    plt.title(f"FundedNext Scalper EA Backtest - {cfg.SYMBOL} (2 Years)")
    plt.xlabel("Date")
    plt.ylabel("Account Size ($)")
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    # Fill drawdown area
    plt.fill_between(times, balance_curve, equity_curve, where=(np.array(equity_curve) < np.array(balance_curve)), color='red', alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('backtest_results.png')
    print("Graph saved as 'backtest_results.png'")
    plt.show()

if __name__ == "__main__":
    run_backtest()
