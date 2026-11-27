import pandas as pd
import numpy as np
from sklearn.neural_network import MLPClassifier
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType
import warnings
warnings.filterwarnings('ignore')

print("Loading XAUUSD_M5.csv...")
df = pd.read_csv('C:/Users/NUKE/Desktop/newdir/data/XAUUSD_M5.csv')

print("Engineering 90 raw price-action features (30 bars x H/L/C)...")
df['close'] = df['close'].astype(float)
df['high'] = df['high'].astype(float)
df['low'] = df['low'].astype(float)

features = []
# Feature: The difference between current close and the past i closes, highs, lows
for i in range(1, 31):
    c_name = f'f_c_diff_{i}'
    df[c_name] = (df['close'] - df['close'].shift(i))
    features.append(c_name)
    
    h_name = f'f_h_diff_{i}'
    df[h_name] = (df['close'] - df['high'].shift(i))
    features.append(h_name)
    
    l_name = f'f_l_diff_{i}'
    df[l_name] = (df['close'] - df['low'].shift(i))
    features.append(l_name)

# Target: will the price be higher in 6 periods (30 mins)?
df['future_close'] = df['close'].shift(-6)
df['target'] = (df['future_close'] > df['close']).astype(int)

df = df.dropna()

X = df[features].values.astype(np.float32)
Y = df['target'].values.astype(np.int64)

print(f"Training Deep Neural Network on {len(X)} samples with {X.shape[1]} features...")
mlp = MLPClassifier(hidden_layer_sizes=(128, 64, 32), activation='relu', solver='adam', max_iter=300, random_state=42)
mlp.fit(X, Y)

print("Training accuracy:", mlp.score(X, Y))

print("Converting to ONNX...")
initial_type = [('float_input', FloatTensorType([None, 90]))]
onx = convert_sklearn(mlp, initial_types=initial_type, target_opset=12, options={type(mlp): {'zipmap': False}})

output_path = 'C:/Users/NUKE/AppData/Roaming/MetaQuotes/Terminal/D0E8209F77C8CF37AD8BF550E51FF075/MQL5/Experts/Advisors/gold_smc_model.onnx'
with open(output_path, "wb") as f:
    f.write(onx.SerializeToString())
    
print(f"ONNX model saved to {output_path}")
