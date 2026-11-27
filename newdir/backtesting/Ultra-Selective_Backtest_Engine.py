import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime, time

# ============================================================
# LOAD DATA
# ============================================================
df_5m = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'XAUUSD_M5.csv'))
df_5m.rename(columns={'time': 'Date', 'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close', 'tick_volume': 'Volume'}, inplace=True)
df_5m['Date'] = pd.to_datetime(df_5m['Date'])
df_5m = df_5m.sort_values('Date').reset_index(drop=True)

df_daily = df_5m.set_index('Date').resample('1D').agg({
    'Open': 'first',
    'High': 'max',
    'Low': 'min',
    'Close': 'last',
    'Volume': 'sum'
}).dropna().reset_index()

# ============================================================
# INDICATOR CALCULATION
# ============================================================
def add_indicators(df):
    df = df.copy()
    
    # EMAs
    df['EMA9']   = df['Close'].ewm(span=9,  adjust=False).mean()
    df['EMA21']  = df['Close'].ewm(span=21, adjust=False).mean()
    df['EMA200'] = df['Close'].ewm(span=200, adjust=False).mean()
    
    # H1 trend proxy (50-bar EMA on 5m = ~4 hours, close enough for filter)
    df['EMA50']  = df['Close'].ewm(span=50, adjust=False).mean()
    
    # RSI(14)
    delta = df['Close'].diff()
    gain = delta.where(delta > 0, 0)
    loss = (-delta).where(delta < 0, 0)
    avg_gain = gain.ewm(alpha=1/14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/14, adjust=False).mean()
    rs = avg_gain / avg_loss
    df['RSI'] = 100 - (100 / (1 + rs))
    df['RSI_slope'] = df['RSI'].diff()
    
    # MACD(8,17,9)
    ema8  = df['Close'].ewm(span=8,  adjust=False).mean()
    ema17 = df['Close'].ewm(span=17, adjust=False).mean()
    df['MACD_line']   = ema8 - ema17
    df['MACD_signal'] = df['MACD_line'].ewm(span=9, adjust=False).mean()
    df['MACD_hist']   = df['MACD_line'] - df['MACD_signal']
    df['MACD_hist_slope'] = df['MACD_hist'].diff()
    
    # ATR(14)
    hl = df['High'] - df['Low']
    hc = (df['High'] - df['Close'].shift()).abs()
    lc = (df['Low']  - df['Close'].shift()).abs()
    tr = pd.concat([hl, hc, lc], axis=1).max(axis=1)
    df['ATR'] = tr.ewm(span=14, adjust=False).mean()
    
    # Volume SMA
    df['Vol_SMA20'] = df['Volume'].rolling(20).mean()
    
    # ADX(14) — simplified
    plus_dm = df['High'].diff()
    minus_dm = -df['Low'].diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0)
    atr_smooth = tr.ewm(span=14, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(span=14, adjust=False).mean() / atr_smooth
    minus_di = 100 * minus_dm.ewm(span=14, adjust=False).mean() / atr_smooth
    dx = ( (plus_di - minus_di).abs() / (plus_di + minus_di) ) * 100
    df['ADX'] = dx.ewm(span=14, adjust=False).mean()
    
    # Time features
    df['hour'] = df['Date'].dt.hour
    df['minute'] = df['Date'].dt.minute
    
    return df

df = add_indicators(df_5m)

# ============================================================
# DAILY TREND FILTER (merge daily EMA20 onto 5m data)
# ============================================================
df_daily['EMA20_daily'] = df_daily['Close'].ewm(span=20, adjust=False).mean()
df['date_only'] = df['Date'].dt.date
df_daily['date_only'] = df_daily['Date'].dt.date
df = df.merge(df_daily[['date_only', 'EMA20_daily']], on='date_only', how='left')

# ============================================================
# BACKTEST ENGINE — ULTRA SELECTIVE
# ============================================================
def backtest_ultra_selective(
    df,
    initial_balance=5000,
    risk_per_trade=0.02,
    sl_atr_mult=1.0,      # TIGHT stop
    tp_atr_mult=1.2,      # Modest target (1:1.2 R:R boosts win rate)
    be_atr_mult=0.8,      # Breakeven after this many ATRs in profit
    max_bars=8,           # Time stop
    adx_min=25,
    rsi_long_min=55, rsi_long_max=70,
    rsi_short_min=30, rsi_short_max=45,
    vol_mult=1.0,         # Volume > 1.0 × SMA20
    commission=5,
    spread=0.5
):
    trades = []
    balance = initial_balance
    equity = [initial_balance]
    position = None
    entry_price = entry_time = stop_loss = take_profit = be_trigger = pos_size = 0
    entry_bar = 0
    be_hit = False
    
    warmup = 250  # Enough for EMA200
    
    for i in range(warmup, len(df) - 1):
        row = df.iloc[i]
        next_row = df.iloc[i + 1]
        
        # --- SESSION FILTER: London-NY overlap only (13:00–17:00 GMT) ---
        # Also skip first hour of NY (13:00) to avoid news
        if not (14 <= row['hour'] <= 17):
            continue
        
        # --- ADX FILTER ---
        if row['ADX'] < adx_min:
            continue
        
        # --- HIGHER TIMEFRAME TREND ALIGNMENT ---
        daily_bull = row['Close'] > row['EMA20_daily']
        daily_bear = row['Close'] < row['EMA20_daily']
        h1_bull = row['Close'] > row['EMA50']
        h1_bear = row['Close'] < row['EMA50']
        
        # --- VOLUME FILTER ---
        vol_ok = row['Volume'] > row['Vol_SMA20'] * vol_mult
        
        # --- EMA CROSSOVER DETECTION ---
        bullish_cross = (df['EMA9'].iloc[i-1] <= df['EMA21'].iloc[i-1]) and (row['EMA9'] > row['EMA21'])
        bearish_cross = (df['EMA9'].iloc[i-1] >= df['EMA21'].iloc[i-1]) and (row['EMA9'] < row['EMA21'])
        
        # --- PULLBACK FILTER ---
        # After crossover, price must retrace to touch or come within 0.3× ATR of EMA9
        # We simulate this by checking if Low <= EMA9 + 0.3*ATR for longs
        pullback_long = row['Low'] <= row['EMA9'] + 0.3 * row['ATR']
        pullback_short = row['High'] >= row['EMA9'] - 0.3 * row['ATR']
        
        # --- MOMENTUM SLOPE FILTERS ---
        rsi_rising = row['RSI_slope'] > 0
        rsi_falling = row['RSI_slope'] < 0
        macd_rising = row['MACD_hist_slope'] > 0
        macd_falling = row['MACD_hist_slope'] < 0
        
        # ==================== EXIT LOGIC ====================
        if position == 'LONG':
            # Breakeven management
            if not be_hit and row['High'] >= entry_price + be_trigger:
                stop_loss = entry_price + spread  # Move to BE + spread
                be_hit = True
            
            # Stop loss
            if row['Low'] <= stop_loss:
                exit_p = stop_loss
                pnl = (exit_p - entry_price) * pos_size - commission
                balance += pnl
                reason = 'BE_STOP' if be_hit else 'STOP_LOSS'
                trades.append(dict(type='LONG', entry=entry_price, exit=exit_p,
                                   entry_time=entry_time, exit_time=row['Date'],
                                   pnl=pnl, result='WIN' if pnl > 0 else 'LOSS',
                                   reason=reason, bars=i-entry_bar))
                position = None
                be_hit = False
            
            # Take profit
            elif row['High'] >= take_profit:
                exit_p = take_profit
                pnl = (exit_p - entry_price) * pos_size - commission
                balance += pnl
                trades.append(dict(type='LONG', entry=entry_price, exit=exit_p,
                                   entry_time=entry_time, exit_time=row['Date'],
                                   pnl=pnl, result='WIN', reason='TP', bars=i-entry_bar))
                position = None
                be_hit = False
            
            # Time stop
            elif i - entry_bar >= max_bars:
                exit_p = next_row['Open']
                pnl = (exit_p - entry_price) * pos_size - commission
                balance += pnl
                trades.append(dict(type='LONG', entry=entry_price, exit=exit_p,
                                   entry_time=entry_time, exit_time=row['Date'],
                                   pnl=pnl, result='WIN' if pnl > 0 else 'LOSS',
                                   reason='TIME_STOP', bars=i-entry_bar))
                position = None
                be_hit = False
        
        elif position == 'SHORT':
            if not be_hit and row['Low'] <= entry_price - be_trigger:
                stop_loss = entry_price - spread
                be_hit = True
            
            if row['High'] >= stop_loss:
                exit_p = stop_loss
                pnl = (entry_price - exit_p) * pos_size - commission
                balance += pnl
                reason = 'BE_STOP' if be_hit else 'STOP_LOSS'
                trades.append(dict(type='SHORT', entry=entry_price, exit=exit_p,
                                   entry_time=entry_time, exit_time=row['Date'],
                                   pnl=pnl, result='WIN' if pnl > 0 else 'LOSS',
                                   reason=reason, bars=i-entry_bar))
                position = None
                be_hit = False
            
            elif row['Low'] <= take_profit:
                exit_p = take_profit
                pnl = (entry_price - exit_p) * pos_size - commission
                balance += pnl
                trades.append(dict(type='SHORT', entry=entry_price, exit=exit_p,
                                   entry_time=entry_time, exit_time=row['Date'],
                                   pnl=pnl, result='WIN', reason='TP', bars=i-entry_bar))
                position = None
                be_hit = False
            
            elif i - entry_bar >= max_bars:
                exit_p = next_row['Open']
                pnl = (entry_price - exit_p) * pos_size - commission
                balance += pnl
                trades.append(dict(type='SHORT', entry=entry_price, exit=exit_p,
                                   entry_time=entry_time, exit_time=row['Date'],
                                   pnl=pnl, result='WIN' if pnl > 0 else 'LOSS',
                                   reason='TIME_STOP', bars=i-entry_bar))
                position = None
                be_hit = False
        
        # ==================== ENTRY LOGIC ====================
        if position is None:
            entry_p = next_row['Open']
            atr = row['ATR']
            
            # --- LONG ENTRY ---
            if (bullish_cross and 
                daily_bull and h1_bull and           # Multi-timeframe alignment
                vol_ok and                           # Volume confirmation
                pullback_long and                    # Pullback to EMA9
                rsi_rising and                       # RSI momentum
                macd_rising and                      # MACD momentum
                row['RSI'] > rsi_long_min and 
                row['RSI'] < rsi_long_max and
                row['MACD_hist'] > 0 and
                row['Close'] > row['EMA200']):
                
                sl = entry_p - atr * sl_atr_mult
                tp = entry_p + atr * tp_atr_mult
                be_trig = atr * be_atr_mult
                
                risk_amt = balance * risk_per_trade
                stop_dist = entry_p - sl
                lots = risk_amt / max(stop_dist, 0.1)
                
                position = 'LONG'
                entry_price = entry_p
                entry_time = next_row['Date']
                stop_loss = sl
                take_profit = tp
                be_trigger = be_trig
                pos_size = lots
                entry_bar = i
                be_hit = False
            
            # --- SHORT ENTRY ---
            elif (bearish_cross and 
                  daily_bear and h1_bear and
                  vol_ok and
                  pullback_short and
                  rsi_falling and
                  macd_falling and
                  row['RSI'] < rsi_short_max and 
                  row['RSI'] > rsi_short_min and
                  row['MACD_hist'] < 0 and
                  row['Close'] < row['EMA200']):
                
                sl = entry_p + atr * sl_atr_mult
                tp = entry_p - atr * tp_atr_mult
                be_trig = atr * be_atr_mult
                
                risk_amt = balance * risk_per_trade
                stop_dist = sl - entry_p
                lots = risk_amt / max(stop_dist, 0.1)
                
                position = 'SHORT'
                entry_price = entry_p
                entry_time = next_row['Date']
                stop_loss = sl
                take_profit = tp
                be_trigger = be_trig
                pos_size = lots
                entry_bar = i
                be_hit = False
        
        equity.append(balance)
    
    return trades, equity

# ============================================================
# RUN BACKTEST
# ============================================================
trades, equity = backtest_ultra_selective(df)

# ============================================================
# STATISTICS
# ============================================================
if trades:
    tdf = pd.DataFrame(trades)
    wins = tdf[tdf['result'] == 'WIN']
    losses = tdf[tdf['result'] == 'LOSS']
    
    total = len(tdf)
    win_n = len(wins)
    loss_n = len(losses)
    wr = win_n / total * 100
    
    total_pnl = tdf['pnl'].sum()
    final_bal = 10000 + total_pnl
    
    avg_win = wins['pnl'].mean() if len(wins) else 0
    avg_loss = losses['pnl'].mean() if len(losses) else 0
    pf = abs(wins['pnl'].sum() / losses['pnl'].sum()) if losses['pnl'].sum() != 0 else 999
    
    # Max drawdown
    peak = 10000
    max_dd = 0
    for eq in equity:
        if eq > peak: peak = eq
        dd = (peak - eq) / peak * 100
        if dd > max_dd: max_dd = dd
    
    # Consecutive
    results = tdf['result'].tolist()
    max_cw = max_cl = cw = cl = 0
    for r in results:
        if r == 'WIN':
            cw += 1; cl = 0; max_cw = max(max_cw, cw)
        else:
            cl += 1; cw = 0; max_cl = max(max_cl, cl)
    
    print("=" * 65)
    print("  ULTRA-SELECTIVE XAUUSD M5 BACKTEST RESULTS")
    print("=" * 65)
    print(f"  Total Trades:        {total}")
    print(f"  Wins:                {win_n} ({wr:.1f}%)")
    print(f"  Losses:              {loss_n} ({100-wr:.1f}%)")
    print(f"  ---")
    print(f"  Initial Balance:     $10,000.00")
    print(f"  Final Balance:       ${final_bal:,.2f}")
    print(f"  Net Profit:          ${total_pnl:,.2f}  ({total_pnl/100:.2f}%)")
    print(f"  ---")
    print(f"  Avg Win:             ${avg_win:,.2f}")
    print(f"  Avg Loss:            ${avg_loss:,.2f}")
    print(f"  Profit Factor:       {pf:.2f}")
    print(f"  Expectancy:          ${(wr/100*avg_win + (100-wr)/100*avg_loss):,.2f}")
    print(f"  ---")
    print(f"  Max Drawdown:        {max_dd:.2f}%")
    print(f"  Max Consec Wins:     {max_cw}")
    print(f"  Max Consec Losses:   {max_cl}")
    print(f"  ---")
    print(f"  Exit Breakdown:")
    print(tdf['reason'].value_counts().to_string())
    print("=" * 65)
else:
    print("No trades generated with current filters.")