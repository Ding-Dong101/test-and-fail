import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType

print("Loading data...")
# Load Data
df = pd.read_csv('C:/Users/NUKE/Downloads/forexdataset/EURUSD_M30.csv')
df.columns = [c.strip() for c in df.columns]
if 'close' not in df.columns:
    if '<CLOSE>' in df.columns:
        df.rename(columns={'<CLOSE>': 'close', '<OPEN>': 'open', '<HIGH>': 'high', '<LOW>': 'low'}, inplace=True)

df['close'] = df['close'].astype(float)

# Calculate indicators
print("Calculating indicators...")
df['sma200'] = df['close'].rolling(window=200).mean()

delta = df['close'].diff()
gain = delta.where(delta > 0, 0).ewm(alpha=1/14, adjust=False).mean()
loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/14, adjust=False).mean()
rs = gain / loss
df['rsi'] = 100 - (100 / (1 + rs))

ema12 = df['close'].ewm(span=12, adjust=False).mean()
ema26 = df['close'].ewm(span=26, adjust=False).mean()
df['macd'] = ema12 - ema26
df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()

df['fast_ma'] = df['close'].ewm(span=20, adjust=False).mean()
df['med_ma'] = df['close'].ewm(span=60, adjust=False).mean()

# Features (relative to close to be stationary)
df['f_fast'] = df['fast_ma'] - df['close']
df['f_med'] = df['med_ma'] - df['close']
df['f_slow'] = df['sma200'] - df['close']
df['f_rsi'] = df['rsi']
df['f_macd'] = df['macd']
df['f_macd_sig'] = df['macd_signal']

# Target: 1 if next close > current close, else 0
df['target'] = (df['close'].shift(-1) > df['close']).astype(int)

# Drop NaNs
df = df.dropna()

features = ['f_fast', 'f_med', 'f_slow', 'f_rsi', 'f_macd', 'f_macd_sig']
X = df[features].values.astype(np.float32)
y = df['target'].values

# To save time and avoid massive models, we train on the last 50,000 samples
if len(X) > 50000:
    X = X[-50000:]
    y = y[-50000:]

print(f"Training Random Forest on {len(X)} samples...")
rf = RandomForestClassifier(n_estimators=100, max_depth=10, random_state=42, n_jobs=-1)
rf.fit(X, y)
print("Training complete. Accuracy on training set:", rf.score(X, y))

# Convert to ONNX
print("Converting to ONNX...")
initial_type = [('float_input', FloatTensorType([None, 6]))]
options = {type(rf): {'zipmap': False}}
onx = convert_sklearn(rf, initial_types=initial_type, target_opset=12, options=options)

# Save to Desktop/newdir
output_path = 'C:/Users/NUKE/Desktop/newdir/models/model.onnx'
with open(output_path, "wb") as f:
    f.write(onx.SerializeToString())
    
print(f"ONNX model saved to {output_path}")
