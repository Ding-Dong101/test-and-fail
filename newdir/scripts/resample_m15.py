import pandas as pd
import os

print("Loading XAUUSD_M5.csv...")
DATA_IN = r"C:\Users\NUKE\Desktop\newdir\data\XAUUSD_M5.csv"
DATA_OUT = r"C:\Users\NUKE\Desktop\newdir\data\XAUUSD_M15.csv"

df = pd.read_csv(DATA_IN)
df.columns = [c.strip().lower() for c in df.columns]

# Ensure time is datetime
time_col = 'time' if 'time' in df.columns else 'date'
df[time_col] = pd.to_datetime(df[time_col])

# Set time as index for resampling
df.set_index(time_col, inplace=True)

# Resample rule for 15min
print("Resampling to 15M...")
df_m15 = df.resample('15min').agg({
    'open': 'first',
    'high': 'max',
    'low': 'min',
    'close': 'last',
    'tick_volume': 'sum'
}).dropna()

# If there are other columns, we can add them or ignore them
# The model training script just needs open, high, low, close

df_m15.reset_index(inplace=True)
df_m15.rename(columns={time_col: 'time'}, inplace=True)

print(f"Saving to {DATA_OUT}...")
df_m15.to_csv(DATA_OUT, index=False)
print("Done! M15 dataset created successfully.")
