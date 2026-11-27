import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType
import warnings
warnings.filterwarnings('ignore')

print("Loading data...")
import os
import shutil

if os.path.exists('C:/Users/NUKE/Desktop/newdir/data/XAUUSD_M5.csv'):
    data_path = 'C:/Users/NUKE/Desktop/newdir/data/XAUUSD_M5.csv'
elif os.path.exists('C:/Users/NUKE/Downloads/forexdataset/EURUSD_M30.csv'):
    data_path = 'C:/Users/NUKE/Downloads/forexdataset/EURUSD_M30.csv'
else:
    data_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'XAUUSD_M5.csv')

print(f"Using dataset: {data_path}")
df = pd.read_csv(data_path)
df.columns = [c.strip() for c in df.columns]
if 'close' not in df.columns:
    if '<CLOSE>' in df.columns:
        df.rename(columns={'<CLOSE>': 'close', '<OPEN>': 'open', '<HIGH>': 'high', '<LOW>': 'low'}, inplace=True)
df['close'] = df['close'].astype(float)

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

print("Calculating Targets...")
if "XAUUSD" in data_path or df['close'].mean() > 100:
    multiplier = 100.0  # Gold (XAUUSD): 1 point = 0.01
    print("Detected Gold dataset (multiplier: 100)")
else:
    multiplier = 100000.0 # Forex: 1 pip = 0.0001
    print("Detected FX dataset (multiplier: 100000)")

df['future_close'] = df['close'].shift(-4)
df['future_high'] = df['high'].rolling(4).max().shift(-4)
df['future_low'] = df['low'].rolling(4).min().shift(-4)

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

if len(X) > 50000:
    X = X[-50000:]
    Y = Y[-50000:]

print(f"Training Multi-Target Random Forest Regressor on {len(X)} samples...")
# n_estimators=50 to keep the model size small enough for EA embedding
rf = RandomForestRegressor(n_estimators=50, max_depth=8, random_state=42, n_jobs=-1)
rf.fit(X, Y)
print("Training complete. R^2 score:", rf.score(X, Y))

# Convert to ONNX with explicit Shape Inference
print("Converting to ONNX with explicit shape inference...")
import onnx
from onnx import shape_inference
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType

initial_type = [('float_input', FloatTensorType([1, 7]))]
onx = convert_sklearn(rf, initial_types=initial_type, target_opset=12)
onx = shape_inference.infer_shapes(onx)

output_path = 'C:/Users/NUKE/Desktop/newdir/models/advanced_model.onnx'
with open(output_path, "wb") as f:
    f.write(onx.SerializeToString())
    
print(f"ONNX model saved to {output_path}")

# Copy to MT5 Advisors
mt5_adv = r"C:\Users\NUKE\AppData\Roaming\MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Experts\Advisors\advanced_model.onnx"
try:
    shutil.copyfile(output_path, mt5_adv)
    print(f"Successfully copied to MT5 Advisors: {mt5_adv}")
except Exception as e:
    print(f"Note on MT5 copy: {e}")

