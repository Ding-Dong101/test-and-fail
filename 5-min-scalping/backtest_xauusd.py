import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

# ==========================================
# CONFIGURATION
# ==========================================
SYMBOL = "XAUUSDm"
TIMEFRAME = mt5.TIMEFRAME_M5
YEARS_BACK = 2
NY_00_HOUR_BROKER = 7 
NY_04_HOUR_BROKER = 11
END_OF_DAY_HOUR = 23

# --- FILTERS ---
USE_EMA_FILTER = True
EMA_PERIOD = 200

USE_MAX_TRADES_PER_DAY = True
MAX_TRADES_PER_DAY = 1

# Max Stop Loss in absolute price terms (e.g., $5.00 move on Gold)
USE_MAX_SL_FILTER = True
MAX_SL_PRICE_DIFF = 5.0 

def run_backtest():
    if not mt5.initialize():
        print(f"MT5 initialization failed: {mt5.last_error()}")
        return
        
    mt5.symbol_select(SYMBOL, True)
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365 * YEARS_BACK)
    
    print(f"Fetching {SYMBOL} M5 data back to {start_date.date()}...")
    
    all_rates = []
    current_end = end_date
    
    while current_end > start_date:
        rates = mt5.copy_rates_from(SYMBOL, TIMEFRAME, current_end, 50000)
        if rates is None or len(rates) == 0:
            break
            
        all_rates.append(rates)
        oldest_time = datetime.fromtimestamp(rates[0]['time'])
        if oldest_time >= current_end:
            break
            
        current_end = oldest_time - timedelta(minutes=5)

    if len(all_rates) == 0:
        print(f"Failed to fetch data. Error: {mt5.last_error()}")
        mt5.shutdown()
        return
        
    combined_rates = np.concatenate(all_rates[::-1])
    
    df = pd.DataFrame(combined_rates)
    df.drop_duplicates(subset='time', inplace=True)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.sort_values(by='time', inplace=True)
    df.reset_index(drop=True, inplace=True)
    
    # Calculate EMA before filtering dates to ensure it's warmed up
    if USE_EMA_FILTER:
        df['ema'] = df['close'].ewm(span=EMA_PERIOD, adjust=False).mean()
        
    df = df[(df['time'] >= start_date) & (df['time'] <= end_date)].copy()
    df.reset_index(drop=True, inplace=True)
    
    print(f"Loaded {len(df)} 5-minute candles. Running simulation with filters...")
    
    # State variables
    range_date = None
    range_high = None
    range_low = None
    breakout_state = None
    breakout_extreme = None
    trades_taken_today = 0
    
    # Stats
    trades = []
    wins = 0
    losses = 0
    total_r = 0.0
    
    current_day_data = [] 
    
    for i in range(len(df)):
        row = df.iloc[i]
        c_time = row['time']
        c_open = row['open']
        c_high = row['high']
        c_low = row['low']
        c_close = row['close']
        c_ema = row['ema'] if USE_EMA_FILTER else None
        c_date = c_time.date()
        
        # End of day reset
        if c_time.hour >= END_OF_DAY_HOUR:
            breakout_state = None
            breakout_extreme = None
            continue
            
        # 4H Range logic
        if range_date != c_date:
            if NY_00_HOUR_BROKER <= c_time.hour < NY_04_HOUR_BROKER:
                current_day_data.append((c_high, c_low))
            elif c_time.hour >= NY_04_HOUR_BROKER and len(current_day_data) > 0:
                highs = [h for h, l in current_day_data]
                lows = [l for h, l in current_day_data]
                range_high = max(highs)
                range_low = min(lows)
                range_date = c_date
                breakout_state = None
                breakout_extreme = None
                current_day_data = []
                trades_taken_today = 0
        
        # Trade execution logic
        if range_date == c_date and range_high is not None:
            
            # Check max trades per day filter
            can_trade = True
            if USE_MAX_TRADES_PER_DAY and trades_taken_today >= MAX_TRADES_PER_DAY:
                can_trade = False

            if breakout_state is None and can_trade:
                if c_close > range_high:
                    breakout_state = "SHORT"
                    breakout_extreme = c_high
                elif c_close < range_low:
                    breakout_state = "LONG"
                    breakout_extreme = c_low
                    
            elif breakout_state == "SHORT":
                if c_high > breakout_extreme:
                    breakout_extreme = c_high
                    
                if c_close < range_high: 
                    entry_price = c_close 
                    sl = breakout_extreme
                    risk = sl - entry_price
                    tp = entry_price - (2 * risk)
                    
                    # Filters
                    ema_valid = c_close < c_ema if USE_EMA_FILTER else True
                    sl_valid = risk <= MAX_SL_PRICE_DIFF if USE_MAX_SL_FILTER else True
                    
                    if risk > 0 and ema_valid and sl_valid and can_trade:
                        trades.append({'time': c_time, 'type': 'SHORT', 'entry': entry_price, 'sl': sl, 'tp': tp, 'status': 'OPEN'})
                        trades_taken_today += 1
                        
                    breakout_state = None
                    
            elif breakout_state == "LONG":
                if c_low < breakout_extreme:
                    breakout_extreme = c_low
                    
                if c_close > range_low:
                    entry_price = c_close
                    sl = breakout_extreme
                    risk = entry_price - sl
                    tp = entry_price + (2 * risk)
                    
                    # Filters
                    ema_valid = c_close > c_ema if USE_EMA_FILTER else True
                    sl_valid = risk <= MAX_SL_PRICE_DIFF if USE_MAX_SL_FILTER else True
                    
                    if risk > 0 and ema_valid and sl_valid and can_trade:
                        trades.append({'time': c_time, 'type': 'LONG', 'entry': entry_price, 'sl': sl, 'tp': tp, 'status': 'OPEN'})
                        trades_taken_today += 1
                        
                    breakout_state = None

        # Manage open trades
        for trade in trades:
            if trade['status'] == 'OPEN':
                if trade['type'] == 'LONG':
                    if c_low <= trade['sl']:
                        trade['status'] = 'LOSS'
                        losses += 1
                        total_r -= 1.0
                    elif c_high >= trade['tp']:
                        trade['status'] = 'WIN'
                        wins += 1
                        total_r += 2.0
                elif trade['type'] == 'SHORT':
                    if c_high >= trade['sl']:
                        trade['status'] = 'LOSS'
                        losses += 1
                        total_r -= 1.0
                    elif c_low <= trade['tp']:
                        trade['status'] = 'WIN'
                        wins += 1
                        total_r += 2.0
                        
    # Print Results
    total_trades = wins + losses
    win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
    
    print("\n" + "="*40)
    print(f"BACKTEST RESULTS WITH FILTERS (2 YEARS - {SYMBOL} M5)")
    print("="*40)
    print(f"Total Trades : {total_trades}")
    print(f"Wins         : {wins}")
    print(f"Losses       : {losses}")
    print(f"Win Rate     : {win_rate:.2f}%")
    print(f"Total Return : {total_r:.2f} R")
    print("="*40)

if __name__ == "__main__":
    run_backtest()
