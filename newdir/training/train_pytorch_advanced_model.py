import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import os
import shutil

# Build PyTorch Multi-Target Predictor with EXACT shape [1, 7] -> [1, 3]
class GoldTradeModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(7, 64),
            nn.ReLU(),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 3) # [Direction Probability (0..1), Dynamic TP (pts), Dynamic SL (pts)]
        )
        
    def forward(self, x):
        out = self.net(x)
        dir_prob = torch.sigmoid(out[:, 0:1])
        tp_pts = torch.clamp(out[:, 1:2] * 20.0 + 80.0, min=40.0, max=300.0)
        sl_pts = torch.clamp(out[:, 2:3] * 20.0 + 60.0, min=40.0, max=250.0)
        return torch.cat([dir_prob, tp_pts, sl_pts], dim=-1)

# Train on Gold M5 data
df = pd.read_csv('C:/Users/NUKE/Desktop/newdir/data/XAUUSD_M5.csv')
df.columns = [c.strip().lower() for c in df.columns]

# Features
df['fast_ma'] = df['close'].ewm(span=3, adjust=False).mean()
df['med_ma'] = df['close'].ewm(span=8, adjust=False).mean()
df['slow_ma'] = df['close'].rolling(window=14).mean()

delta = df['close'].diff()
gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
rs = gain / (loss + 1e-8)
df['rsi'] = 100 - (100 / (1 + rs))

ema12 = df['close'].ewm(span=12, adjust=False).mean()
ema26 = df['close'].ewm(span=26, adjust=False).mean()
df['macd'] = ema12 - ema26
df['macd_signal'] = df['macd'].ewm(span=9, adjust=False).mean()

tr1 = df['high'] - df['low']
tr2 = np.abs(df['high'] - df['close'].shift(1))
tr3 = np.abs(df['low'] - df['close'].shift(1))
atr = pd.Series(np.maximum(tr1, np.maximum(tr2, tr3))).ewm(alpha=1/14, adjust=False).mean()

up = df['high'] - df['high'].shift(1)
down = df['low'].shift(1) - df['low']
plus_dm = np.where((up > down) & (up > 0), up, 0.0)
minus_dm = np.where((down > up) & (down > 0), down, 0.0)
plus_di = 100 * (pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean() / (atr + 1e-8))
minus_di = 100 * (pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean() / (atr + 1e-8))
dx = (np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-8)) * 100
df['adx'] = dx.ewm(alpha=1/14, adjust=False).mean()

df['f_fast'] = df['fast_ma'] - df['close']
df['f_med'] = df['med_ma'] - df['close']
df['f_slow'] = df['slow_ma'] - df['close']
df['f_rsi'] = df['rsi']
df['f_macd'] = df['macd']
df['f_macd_sig'] = df['macd_signal']
df['f_adx'] = df['adx']

# Targets
multiplier = 100.0
future_high = df['high'].rolling(12).max().shift(-12)
future_low = df['low'].rolling(12).min().shift(-12)
future_close = df['close'].shift(-12)

df['dir_target'] = (future_close > df['close']).astype(float)
df['tp_target'] = (future_high - df['close']) * multiplier
df['sl_target'] = (df['close'] - future_low) * multiplier

df = df.dropna().reset_index(drop=True)

feature_cols = ['f_fast', 'f_med', 'f_slow', 'f_rsi', 'f_macd', 'f_macd_sig', 'f_adx']
target_cols = ['dir_target', 'tp_target', 'sl_target']

X_t = torch.FloatTensor(df[feature_cols].values)
Y_t = torch.FloatTensor(df[target_cols].values)

model = GoldTradeModel()
optimizer = torch.optim.Adam(model.parameters(), lr=0.003)
criterion = nn.MSELoss()

print(f"Training PyTorch Model on {len(X_t):,} samples...")
model.train()
for epoch in range(15):
    optimizer.zero_grad()
    preds = model(X_t)
    loss = criterion(preds[:, 0:1], Y_t[:, 0:1]) + 0.001 * criterion(preds[:, 1:], Y_t[:, 1:])
    loss.backward()
    optimizer.step()
    if (epoch + 1) % 5 == 0:
        print(f"  Epoch {epoch+1}/15 - Loss: {loss.item():.4f}")

model.eval()
dummy_in = torch.randn(1, 7)
out = model(dummy_in)
print(f"Verification Output Shape: {out.shape}, Sample: {out.detach().numpy()}")

# Export to ONNX
onnx_path = 'C:/Users/NUKE/Desktop/newdir/models/advanced_model.onnx'
torch.onnx.export(
    model,
    dummy_in,
    onnx_path,
    input_names=['float_input'],
    output_names=['variable'],
    opset_version=12,
    dynamo=False
)

# Copy to MT5 Advisors
mt5_adv = r"C:\Users\NUKE\AppData\Roaming\MetaQuotes\Terminal\D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Experts\Advisors\advanced_model.onnx"
shutil.copyfile(onnx_path, mt5_adv)
print(f"Successfully exported and copied to MT5: {mt5_adv}")
