import pandas as pd
import numpy as np

print("Starting optimization...")
# Load Data
df = pd.read_csv('C:/Users/NUKE/Downloads/forexdataset/EURUSD_M30.csv')
df.columns = [c.strip() for c in df.columns]
if 'close' not in df.columns:
    if '<CLOSE>' in df.columns:
        df.rename(columns={'<CLOSE>': 'close', '<OPEN>': 'open', '<HIGH>': 'high', '<LOW>': 'low'}, inplace=True)

print(f"Loaded {len(df)} rows.")

# Fixed indicators
df['sma200'] = df['close'].rolling(window=200).mean()

# RSI
delta = df['close'].diff()
gain = delta.where(delta > 0, 0).ewm(alpha=1/14, adjust=False).mean()
loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/14, adjust=False).mean()
rs = gain / loss
df['rsi'] = 100 - (100 / (1 + rs))

# MACD
ema12 = df['close'].ewm(span=12, adjust=False).mean()
ema26 = df['close'].ewm(span=26, adjust=False).mean()
df['macd'] = ema12 - ema26
df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()

fast_mas = [9, 14, 20, 25]
med_mas = [40, 50, 60, 100]

best_profit = -999999
best_params = None

for fast in fast_mas:
    for med in med_mas:
        if fast >= med: continue
        
        df['fast_ma'] = df['close'].ewm(span=fast, adjust=False).mean()
        df['med_ma'] = df['close'].ewm(span=med, adjust=False).mean()
        
        # Conditions
        buy_cond = (df['fast_ma'] > df['med_ma']) & (df['med_ma'] > df['sma200']) & \
                   (df['rsi'] > 50) & (df['macd'] > df['macd_signal']) & (df['macd'] > 0)
                   
        sell_cond = (df['fast_ma'] < df['med_ma']) & (df['med_ma'] < df['sma200']) & \
                    (df['rsi'] < 50) & (df['macd'] < df['macd_signal']) & (df['macd'] < 0)
        
        buy_signal = buy_cond.shift(1).fillna(False).astype(bool)
        sell_signal = sell_cond.shift(1).fillna(False).astype(bool)
        
        signal = np.zeros(len(df))
        signal[buy_signal.values] = 1
        signal[sell_signal.values] = -1
        
        sig_series = pd.Series(signal).replace(0, np.nan)
        pos_series = sig_series.ffill().fillna(0)
        
        returns = df['close'].diff()
        strategy_returns = pos_series.shift(1) * returns
        total_profit_points = strategy_returns.sum()
        
        print(f"Tested Fast: {fast}, Med: {med} -> Profit: {total_profit_points:.5f}")
        
        if total_profit_points > best_profit:
            best_profit = total_profit_points
            best_params = (fast, med)

print(f"Optimal Fast MA: {best_params[0]}")
print(f"Optimal Med MA: {best_params[1]}")
print(f"Max Profit (in price diff): {best_profit:.5f}")
