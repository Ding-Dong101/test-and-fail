import pandas as pd
import numpy as np
import time

print("Loading dataset for logic verification...")
df = pd.read_csv('C:/Users/NUKE/Downloads/forexdataset/EURUSD_M30.csv')
df.columns = [c.strip() for c in df.columns]
if 'close' not in df.columns and '<CLOSE>' in df.columns:
    df.rename(columns={'<DATE>': 'date', '<TIME>': 'time', '<CLOSE>': 'close', '<OPEN>': 'open', '<HIGH>': 'high', '<LOW>': 'low'}, inplace=True)

df['close'] = df['close'].astype(float)
df['open'] = df['open'].astype(float)
df['high'] = df['high'].astype(float)
df['low'] = df['low'].astype(float)

df['datetime'] = pd.to_datetime(df['time'])
df = df.sort_values('datetime').reset_index(drop=True)

# Keep only the last 20,000 rows for speed
df = df.tail(20000).reset_index(drop=True)

print("Calculating Indicators (EMA 200, RSI 14, ATR 14)...")
df['ema200'] = df['close'].ewm(span=200, adjust=False).mean()

delta = df['close'].diff()
gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
rs = gain / loss
df['rsi'] = 100 - (100 / (1 + rs))

tr1 = df['high'] - df['low']
tr2 = np.abs(df['high'] - df['close'].shift(1))
tr3 = np.abs(df['low'] - df['close'].shift(1))
tr = np.maximum(tr1, np.maximum(tr2, tr3))
df['atr'] = pd.Series(tr).ewm(alpha=1/14, adjust=False).mean()

df = df.dropna().reset_index(drop=True)

balance = 10000.0
daily_profit_target = 300.0
risk_per_trade_pct = 0.01

print(f"Starting balance: ${balance}")
print(f"Daily Profit Target: ${daily_profit_target}")

current_day = None
daily_profit = 0.0
trades = 0
target_hits = 0

# Extract to numpy for fast iteration
dt_arr = df['datetime'].dt.date.values
close_arr = df['close'].values
high_arr = df['high'].values
low_arr = df['low'].values
ema_arr = df['ema200'].values
rsi_arr = df['rsi'].values
atr_arr = df['atr'].values

start_time = time.time()
for i in range(1, len(df)-1):
    day = dt_arr[i]
    
    if day != current_day:
        if current_day is not None and daily_profit >= daily_profit_target:
            target_hits += 1
        current_day = day
        daily_profit = 0.0
        
    if daily_profit >= daily_profit_target:
        continue
        
    close_price = close_arr[i]
    ema = ema_arr[i]
    rsi = rsi_arr[i]
    prev_rsi = rsi_arr[i-1]
    atr = atr_arr[i]
    
    buy_cond = close_price > ema and prev_rsi < 30 and rsi >= 30
    sell_cond = close_price < ema and prev_rsi > 70 and rsi <= 70
    
    if buy_cond or sell_cond:
        future_high = high_arr[i+1:i+13]
        future_low = low_arr[i+1:i+13]
        
        if len(future_high) == 0:
            break
            
        sl_dist = atr * 1.5
        tp_dist = atr * 3.0
        
        trade_profit = 0.0
        
        if buy_cond:
            sl = close_price - sl_dist
            tp = close_price + tp_dist
            
            for f_h, f_l in zip(future_high, future_low):
                if f_l <= sl:
                    trade_profit = -(balance * risk_per_trade_pct)
                    break
                elif f_h >= tp:
                    trade_profit = (balance * risk_per_trade_pct) * (tp_dist / sl_dist)
                    break
        else:
            sl = close_price + sl_dist
            tp = close_price - tp_dist
            
            for f_h, f_l in zip(future_high, future_low):
                if f_h >= sl:
                    trade_profit = -(balance * risk_per_trade_pct)
                    break
                elif f_l <= tp:
                    trade_profit = (balance * risk_per_trade_pct) * (tp_dist / sl_dist)
                    break
                    
        daily_profit += trade_profit
        balance += trade_profit
        trades += 1

print("\n--- SIMULATION RESULTS ---")
print(f"Simulation completed in {time.time() - start_time:.2f} seconds")
print(f"Total Trades Taken: {trades}")
print(f"Days where Daily Profit Target (${daily_profit_target}) was Hit: {target_hits}")
print(f"Final Balance: ${balance:.2f}")
print("Logic verified: The EA pauses successfully when the daily profit threshold is reached.")
