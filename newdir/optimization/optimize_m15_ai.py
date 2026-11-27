import pandas as pd
import numpy as np
import onnxruntime as ort
import warnings
warnings.filterwarnings('ignore')

DATA_PATH = r"C:\Users\NUKE\Desktop\newdir\data\XAUUSD_M15.csv"
MODEL_PATH = r"C:\Users\NUKE\Desktop\newdir\models\advanced_model_m15.onnx"
INITIAL_BALANCE = 5000.0
LEVERAGE = 100.0
CONTRACT_SIZE = 100.0
BASE_LOT = 0.10

def get_margin_req(lot, price):
    return (lot * CONTRACT_SIZE * price) / LEVERAGE

print("Loading data...")
df = pd.read_csv(DATA_PATH)
df['close'] = df['close'].astype(float)
df['high'] = df['high'].astype(float)
df['low'] = df['low'].astype(float)

# Take last 15000 rows
df = df.tail(15000).reset_index(drop=True)

print("Engineering 7 features...")
df['fast_ma'] = df['close'].ewm(span=3, adjust=False).mean()
df['med_ma'] = df['close'].ewm(span=8, adjust=False).mean()
df['slow_ma'] = df['close'].rolling(window=14).mean()

delta = df['close'].diff()
gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
rs = gain / loss
df['rsi'] = 100 - (100 / (1 + rs))

ema12 = df['close'].ewm(span=12, adjust=False).mean()
ema26 = df['close'].ewm(span=26, adjust=False).mean()
df['macd'] = ema12 - ema26
df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()

df['f_fast'] = df['fast_ma'] - df['close']
df['f_med'] = df['med_ma'] - df['close']
df['f_slow'] = df['slow_ma'] - df['close']
df['f_rsi'] = df['rsi']
df['f_macd'] = df['macd']
df['f_macd_sig'] = df['macd_signal']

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

df = df.dropna().reset_index(drop=True)

features = ['f_fast', 'f_med', 'f_slow', 'f_rsi', 'f_macd', 'f_macd_sig', 'f_adx']
X = df[features].values.astype(np.float32)

print("Running ONNX Inference ONCE for optimization...")
session = ort.InferenceSession(MODEL_PATH)
input_name = session.get_inputs()[0].name
outputs = session.run(None, {input_name: X})

# The RF model output depends on how skl2onnx formats probabilities for RF Regressor (wait, it's a Regressor!)
# Ah, it's a RandomForestRegressor with 3 targets (dir_target, tp_target, sl_target).
# So outputs[0] is the predicted values for the 3 targets! There is no probs[1] like a classifier!
# Wait, in run_2month_test.py, it was doing `probs = outputs[1]`. That's for a classifier.
# In train_advanced_model_m15.py:
# df['dir_target'] = (df['future_close'] > df['close']).astype(float)
# targets = ['dir_target', 'tp_target', 'sl_target']
# So outputs[0] has shape (N, 3).
# Column 0 is predicted direction (0 to 1). Column 1 is TP, Column 2 is SL.

preds = outputs[0]
df['prob_long'] = preds[:, 0]
df['prob_flat'] = 1.0 - preds[:, 0] # pseudo prob for down direction
df['pred_tp'] = preds[:, 1]
df['pred_sl'] = preds[:, 2]

print("Starting Grid Search...")
best_profit = -999999.0
best_params = {}

thresholds = [0.60, 0.70, 0.80, 0.85]
sl_moves = [1.00, 2.00, 3.00, 4.00]
tp_moves = [1.00, 2.00, 3.00, 4.00, 5.00]

closes = df['close'].values
highs = df['high'].values
lows = df['low'].values
p_longs = df['prob_long'].values
p_flats = df['prob_flat'].values

for th in thresholds:
    for sl in sl_moves:
        for tp in tp_moves:
            balance = INITIAL_BALANCE
            in_trade = False
            trade_type = 0
            entry_price = 0.0
            sl_price = 0.0
            tp_price = 0.0
            trades_taken = 0
            
            for i in range(len(df)):
                if not in_trade:
                    if p_longs[i] > th:
                        in_trade = True
                        trade_type = -1 # SHORT (assuming original logic where high prob_long -> short?)
                        # Wait, train target: dir_target = 1 if future_close > close (UP)
                        # So if p_longs > th, AI predicts UP. We should BUY (LONG = 1).
                        trade_type = 1
                        entry_price = closes[i]
                        sl_price = entry_price - sl
                        tp_price = entry_price + tp
                        
                    elif p_flats[i] > th:
                        in_trade = True
                        trade_type = -1 # SHORT
                        entry_price = closes[i]
                        sl_price = entry_price + sl
                        tp_price = entry_price - tp
                        
                if in_trade:
                    hit_tp = False
                    hit_sl = False
                    
                    if trade_type == 1:
                        if lows[i] <= sl_price: hit_sl = True
                        if highs[i] >= tp_price: hit_tp = True
                    else:
                        if highs[i] >= sl_price: hit_sl = True
                        if lows[i] <= tp_price: hit_tp = True
                        
                    if hit_tp or hit_sl:
                        if hit_sl:
                            price_diff = sl_price - entry_price if trade_type == 1 else entry_price - sl_price
                        else:
                            price_diff = tp_price - entry_price if trade_type == 1 else entry_price - tp_price
                            
                        profit_amount = price_diff * CONTRACT_SIZE * 0.10
                        balance += profit_amount
                        trades_taken += 1
                        in_trade = False
                        
                        if balance <= 0:
                            balance = -9999
                            break
                            
            if trades_taken > 10 and balance > best_profit:
                best_profit = balance
                best_params = {'threshold': th, 'sl': sl, 'tp': tp, 'trades': trades_taken, 'final_balance': balance}
                print(f"[NEW BEST] Balance: ${balance:,.2f} | TH: {th} | SL: ${sl:.2f} | TP: ${tp:.2f} | Trades: {trades_taken}")

print("\n" + "="*50)
print("OPTIMIZATION COMPLETE")
print(f"Best Configuration:")
print(f"Confidence Threshold : {best_params['threshold']}")
print(f"Stop Loss Distance   : ${best_params['sl']:.2f}")
print(f"Take Profit Distance : ${best_params['tp']:.2f}")
print(f"Total Trades Taken   : {best_params['trades']}")
print(f"Final Balance        : ${best_params['final_balance']:,.2f}")
print("="*50)

config_path = r"C:\Users\NUKE\Desktop\newdir\live_bot\m15_optimal_config.py"
with open(config_path, "w") as f:
    f.write(f"CONFIDENCE_THRESHOLD = {best_params['threshold']}\n")
    f.write(f"SL_DOLLARS_MOVE = {best_params['sl']}\n")
    f.write(f"TP_DOLLARS_MOVE = {best_params['tp']}\n")
print(f"Saved optimal settings to {config_path}")
