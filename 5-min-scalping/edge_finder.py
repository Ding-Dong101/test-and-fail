import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import itertools
from datetime import datetime, timedelta

SYMBOLS = ['AUDCADm', 'EURUSDm', 'GBPUSDm', 'USDJPYm', 'AUDUSDm']
TIMEFRAME = mt5.TIMEFRAME_M15
YEARS_BACK = 2

def calculate_rsi(series, period):
    delta = series.diff()
    up, down = delta.copy(), delta.copy()
    up[up < 0] = 0
    down[down > 0] = 0
    
    roll_up1 = up.ewm(com=period - 1, adjust=False).mean()
    roll_down1 = down.abs().ewm(com=period - 1, adjust=False).mean()
    
    RS1 = roll_up1 / roll_down1
    RSI = 100.0 - (100.0 / (1.0 + RS1))
    return RSI

def calculate_bb(series, period, std_dev):
    sma = series.rolling(window=period).mean()
    std = series.rolling(window=period).std()
    upper = sma + (std * std_dev)
    lower = sma - (std * std_dev)
    return upper, lower

def calculate_atr(df, period):
    high_low = df['high'] - df['low']
    high_close = np.abs(df['high'] - df['close'].shift())
    low_close = np.abs(df['low'] - df['close'].shift())
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    true_range = np.max(ranges, axis=1)
    return true_range.rolling(period).mean()

def run_optimizer_for_symbol(symbol):
    mt5.symbol_select(symbol, True)
    
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365 * YEARS_BACK)
    
    print(f"\nFetching {symbol} M15 data back to {start_date.date()}...")
    all_rates = []
    current_end = end_date
    
    while current_end > start_date:
        rates = mt5.copy_rates_from(symbol, TIMEFRAME, current_end, 50000)
        if rates is None or len(rates) == 0:
            break
        all_rates.append(rates)
        oldest_time = datetime.fromtimestamp(rates[0]['time'])
        if oldest_time >= current_end:
            break
        current_end = oldest_time - timedelta(minutes=15)
        
    if len(all_rates) == 0:
        print(f"Failed to fetch data for {symbol}.")
        return
        
    combined_rates = np.concatenate(all_rates[::-1])
    df = pd.DataFrame(combined_rates)
    df.drop_duplicates(subset='time', inplace=True)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.sort_values(by='time', inplace=True)
    df.reset_index(drop=True, inplace=True)
    
    df = df[(df['time'] >= start_date) & (df['time'] <= end_date)].copy()
    df.reset_index(drop=True, inplace=True)
    
    print(f"Loaded {len(df)} candles for {symbol}. Starting grid search...")
    
    df['atr'] = calculate_atr(df, 14)
    
    # Grid Search Parameters
    rsi_periods = [14]
    bb_periods = [20, 50]
    bb_stds = [2.0, 2.5]
    rsi_oversolds = [25, 30] 
    sl_atr_mults = [1, 2, 3]
    rr_ratios = [1, 2] 
    
    combinations = list(itertools.product(
        rsi_periods, bb_periods, bb_stds, rsi_oversolds, sl_atr_mults, rr_ratios
    ))
    
    results = []
    
    for combo in combinations:
        rsi_p, bb_p, bb_std, rsi_os, sl_mult, rr = combo
        rsi_ob = 100 - rsi_os
        
        df['rsi'] = calculate_rsi(df['close'], rsi_p)
        df['bb_up'], df['bb_low'] = calculate_bb(df['close'], bb_p, bb_std)
        
        long_signals = (df['close'] < df['bb_low']) & (df['rsi'] < rsi_os)
        short_signals = (df['close'] > df['bb_up']) & (df['rsi'] > rsi_ob)
        
        trades = []
        open_trade = None
        
        highs = df['high'].values
        lows = df['low'].values
        closes = df['close'].values
        atrs = df['atr'].values
        long_sigs = long_signals.values
        short_sigs = short_signals.values
        
        for i in range(len(df)):
            if open_trade is None:
                if long_sigs[i]:
                    entry = closes[i]
                    atr = atrs[i]
                    if np.isnan(atr) or atr <= 0: continue
                    sl = entry - (atr * sl_mult)
                    tp = entry + ((entry - sl) * rr)
                    open_trade = {'type': 'LONG', 'entry': entry, 'sl': sl, 'tp': tp}
                elif short_sigs[i]:
                    entry = closes[i]
                    atr = atrs[i]
                    if np.isnan(atr) or atr <= 0: continue
                    sl = entry + (atr * sl_mult)
                    tp = entry - ((sl - entry) * rr)
                    open_trade = {'type': 'SHORT', 'entry': entry, 'sl': sl, 'tp': tp}
            else:
                if open_trade['type'] == 'LONG':
                    if lows[i] <= open_trade['sl']:
                        trades.append(-1.0)
                        open_trade = None
                    elif highs[i] >= open_trade['tp']:
                        trades.append(float(rr))
                        open_trade = None
                elif open_trade['type'] == 'SHORT':
                    if highs[i] >= open_trade['sl']:
                        trades.append(-1.0)
                        open_trade = None
                    elif lows[i] <= open_trade['tp']:
                        trades.append(float(rr))
                        open_trade = None
                        
        total_trades = len(trades)
        if total_trades > 0:
            wins = len([t for t in trades if t > 0])
            win_rate = (wins / total_trades) * 100
            total_r = sum(trades)
        else:
            win_rate = 0
            total_r = 0
            
        results.append({
            'params': combo,
            'trades': total_trades,
            'win_rate': win_rate,
            'total_r': total_r
        })
        
    results_df = pd.DataFrame(results)
    results_df = results_df.sort_values(by='total_r', ascending=False)
    
    print("\n" + "="*60)
    print(f"TOP 3 PARAMETERS FOR {symbol} (2 YEARS M15)")
    print("="*60)
    for i in range(min(3, len(results_df))):
        row = results_df.iloc[i]
        p = row['params']
        print(f"Rank {i+1}:")
        print(f"Params : RSI {p[0]}, BB {p[1]} (Std {p[2]}), RSI OS {p[3]}, SL {p[4]}x ATR, TP {p[5]}x SL")
        print(f"Stats  : Trades: {row['trades']} | Win Rate: {row['win_rate']:.2f}% | Total R: {row['total_r']:.2f} R")
        print("-" * 60)

def main():
    if not mt5.initialize():
        print(f"MT5 init failed: {mt5.last_error()}")
        return

    for sym in SYMBOLS:
        run_optimizer_for_symbol(sym)
        
    mt5.shutdown()

if __name__ == '__main__':
    main()
