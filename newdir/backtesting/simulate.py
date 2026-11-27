import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor

print("Loading data...")
df = pd.read_csv('C:/Users/NUKE/Downloads/forexdataset/EURUSD_M30.csv')
df.columns = [c.strip() for c in df.columns]
if 'close' not in df.columns and '<CLOSE>' in df.columns:
    df.rename(columns={'<CLOSE>': 'close', '<OPEN>': 'open', '<HIGH>': 'high', '<LOW>': 'low'}, inplace=True)
df['close'] = df['close'].astype(float)
df['open'] = df['open'].astype(float)
df['high'] = df['high'].astype(float)
df['low'] = df['low'].astype(float)

# Calculate MA
df['fast_ma'] = df['close'].ewm(span=3, adjust=False).mean()
df['med_ma'] = df['close'].ewm(span=8, adjust=False).mean()
df['slow_ma'] = df['close'].rolling(window=14).mean()

# Calculate RSI
delta = df['close'].diff()
gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
rs = gain / loss
df['rsi'] = 100 - (100 / (1 + rs))

# Calculate MACD
ema12 = df['close'].ewm(span=12, adjust=False).mean()
ema26 = df['close'].ewm(span=26, adjust=False).mean()
df['macd'] = ema12 - ema26
df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()

# Features
df['f_fast'] = df['fast_ma'] - df['close']
df['f_med'] = df['med_ma'] - df['close']
df['f_slow'] = df['slow_ma'] - df['close']
df['f_rsi'] = df['rsi']
df['f_macd'] = df['macd']
df['f_macd_sig'] = df['macd_signal']

# Calculate ADX
up = df['high'] - df['high'].shift(1)
down = df['low'].shift(1) - df['low']
plus_dm = np.where((up > down) & (up > 0), up, 0.0)
minus_dm = np.where((down > up) & (down > 0), down, 0.0)
tr1 = df['high'] - df['low']
tr2 = np.abs(df['high'] - df['close'].shift(1))
tr3 = np.abs(df['low'] - df['close'].shift(1))
tr = np.maximum(tr1, np.maximum(tr2, tr3))
atr = pd.Series(tr).ewm(alpha=1/14, adjust=False).mean()
plus_di = 100 * (pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean() / atr)
minus_di = 100 * (pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean() / atr)
dx = (np.abs(plus_di - minus_di) / np.abs(plus_di + minus_di)) * 100
df['f_adx'] = dx.ewm(alpha=1/14, adjust=False).mean()
df['adx'] = df['f_adx']

multiplier = 100000 

df['future_close'] = df['close'].shift(-12)
df['future_high'] = df['high'].rolling(12).max().shift(-12)
df['future_low'] = df['low'].rolling(12).min().shift(-12)

df['buy_tp'] = (df['future_high'] - df['close']) * multiplier
df['buy_sl'] = (df['close'] - df['future_low']) * multiplier
df['sell_tp'] = (df['close'] - df['future_low']) * multiplier
df['sell_sl'] = (df['future_high'] - df['close']) * multiplier

df['dir_target'] = (df['future_close'] > df['close']).astype(float)
df['tp_target'] = np.where(df['dir_target'] == 1, df['buy_tp'], df['sell_tp'])
df['sl_target'] = np.where(df['dir_target'] == 1, df['buy_sl'], df['sell_sl'])

df = df.dropna()

features = ['f_fast', 'f_med', 'f_slow', 'f_rsi', 'f_macd', 'f_macd_sig', 'f_adx']
targets = ['dir_target', 'tp_target', 'sl_target']

X = df[features].values.astype(np.float32)
Y = df[targets].values.astype(np.float32)

train_size = int(len(X) * 0.8)
X_train, X_test = X[:train_size], X[train_size:]
Y_train, Y_test = Y[:train_size], Y[train_size:]
df_test = df.iloc[train_size:].copy()

print(f"Training on {len(X_train)} samples to evaluate on {len(X_test)} out-of-sample...")
rf = RandomForestRegressor(n_estimators=50, max_depth=8, random_state=42, n_jobs=-1)
rf.fit(X_train, Y_train)

preds = rf.predict(X_test)
df_test['pred_dir'] = preds[:, 0]
df_test['pred_tp'] = preds[:, 1]
df_test['pred_sl'] = preds[:, 2]

# Simulation variables
balance = 10000.0
wins = 0
losses = 0

for i in range(1, len(df_test)):
    row = df_test.iloc[i]
    prev_row = df_test.iloc[i-1]
    
    # Crossover logic
    cross_buy = (row['fast_ma'] > row['med_ma']) and (prev_row['fast_ma'] <= prev_row['med_ma'])
    cross_sell = (row['fast_ma'] < row['med_ma']) and (prev_row['fast_ma'] >= prev_row['med_ma'])
    
    # Filter Checks
    filters_buy = (row['adx'] > 15) and (row['rsi'] > 40) and (row['pred_dir'] >= 0.50)
    filters_sell = (row['adx'] > 15) and (row['rsi'] < 60) and (row['pred_dir'] <= 0.50)
    
    buy_cond = cross_buy and filters_buy
    sell_cond = cross_sell and filters_sell
    
    if buy_cond or sell_cond:
        # AI Dynamic RR Logic
        pred_tp = max(50, row['pred_tp'])
        pred_sl = max(50, row['pred_sl'])
        
        if buy_cond:
            actual_tp = row['buy_tp']
            actual_sl = row['buy_sl']
            
            # Simple assumption: if SL was hit before TP, it's a loss.
            # Without tick data, we assume if actual_sl >= pred_sl, it hit SL first.
            if actual_sl >= pred_sl and actual_tp < pred_tp:
                losses += 1
                balance -= (balance * 0.02)
            elif actual_tp >= pred_tp and actual_sl < pred_sl:
                wins += 1
                balance += (balance * 0.02) * (pred_tp / pred_sl)
            else:
                if actual_sl >= pred_sl:
                    losses += 1
                    balance -= (balance * 0.02)
                else:
                    wins += 1
                    balance += (balance * 0.02) * (pred_tp / pred_sl)
                
        elif sell_cond:
            actual_tp = row['sell_tp']
            actual_sl = row['sell_sl']
            
            if actual_sl >= pred_sl and actual_tp < pred_tp:
                losses += 1
                balance -= (balance * 0.02)
            elif actual_tp >= pred_tp and actual_sl < pred_sl:
                wins += 1
                balance += (balance * 0.02) * (pred_tp / pred_sl)
            else:
                if actual_sl >= pred_sl:
                    losses += 1
                    balance -= (balance * 0.02)
                else:
                    wins += 1
                    balance += (balance * 0.02) * (pred_tp / pred_sl)

total_trades = wins + losses
win_rate = (wins / total_trades * 100) if total_trades > 0 else 0
print(f"--- SIMULATION RESULTS ---")
print(f"Total Trades: {total_trades}")
print(f"Wins: {wins}")
print(f"Losses: {losses}")
print(f"Win Rate: {win_rate:.2f}%")
print(f"Final Balance: ${balance:.2f} (from $10000.00)")
