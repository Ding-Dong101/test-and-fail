import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime
import pytz
import pytz
import os
import xgboost as xgb
import numpy as np

# Load AI Model
AI_MODEL = None
MODEL_PATH = r"c:\Users\NUKE\Desktop\FundedNext Instant\ai_filter.json"
if os.path.exists(MODEL_PATH):
    try:
        AI_MODEL = xgb.XGBClassifier()
        AI_MODEL.load_model(MODEL_PATH)
        print("AI Model loaded successfully.")
    except Exception as e:
        print(f"Failed to load AI Model: {e}")

TIMEFRAME_MAP = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1
}

def get_data(symbol, timeframe_mt5, num_candles=200):
    """Fetches historical candle data."""
    timezone = pytz.timezone("Etc/UTC")
    utc_from = datetime.now(timezone)
    rates = mt5.copy_rates_from(symbol, timeframe_mt5, utc_from, num_candles)
    if rates is None: return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def get_trend_bias(symbol, tf_trend_str):
    """
    Determines Trend bias using the specified timeframe.
    Requires price to be aligned with 50 EMA and 200 EMA for stronger trend confirmation.
    """
    df = get_data(symbol, TIMEFRAME_MAP.get(tf_trend_str, mt5.TIMEFRAME_H4), 250)
    if df is None or len(df) < 200: return None
    
    df['EMA_50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['EMA_200'] = df['close'].ewm(span=200, adjust=False).mean()
    
    current_close = df.iloc[-1]['close']
    current_ema50 = df.iloc[-1]['EMA_50']
    current_ema200 = df.iloc[-1]['EMA_200']
    
    if current_close > current_ema50 and current_ema50 > current_ema200:
        return "BULLISH", current_ema50, current_ema200
    elif current_close < current_ema50 and current_ema50 < current_ema200:
        return "BEARISH", current_ema50, current_ema200
    return None, None, None

def calc_rsi(series, period=14):
    delta = series.diff()
    up, down = delta.copy(), delta.copy()
    up[up < 0] = 0
    down[down > 0] = 0
    roll_up = up.rolling(period).mean()
    roll_down = down.abs().rolling(period).mean()
    RS = roll_up / roll_down
    return 100.0 - (100.0 / (1.0 + RS))

def calc_atr(df, period=14):
    high_low = df['high'] - df['low']
    high_close = np.abs(df['high'] - df['close'].shift())
    low_close = np.abs(df['low'] - df['close'].shift())
    ranges = pd.concat([high_low, high_close, low_close], axis=1)
    return np.max(ranges, axis=1).rolling(period).mean()

def pass_ai_filter(df_entry, ema50, ema200, sl_dist, is_buy):
    if AI_MODEL is None:
        return True
        
    df_features = df_entry.copy()
    df_features['rsi'] = calc_rsi(df_features['close'], 14)
    df_features['atr'] = calc_atr(df_features, 14)
    df_features['hour'] = df_features['time'].dt.hour
    df_features['dayofweek'] = df_features['time'].dt.dayofweek
    df_features['dist_ema50'] = (df_features['close'] - ema50).abs()
    df_features['dist_ema200'] = (df_features['close'] - ema200).abs()
    
    current_features = df_features.iloc[-1]
    
    features = pd.DataFrame([{
        'rsi': current_features['rsi'],
        'atr': current_features['atr'],
        'hour': current_features['hour'],
        'dayofweek': current_features['dayofweek'],
        'dist_ema50': current_features['dist_ema50'],
        'dist_ema200': current_features['dist_ema200'],
        'fvg_size': sl_dist,
        'is_buy': is_buy
    }])
    
    features.fillna(0, inplace=True)
    prediction = AI_MODEL.predict(features)[0]
    return prediction == 1

def find_swing_points(df, window=5):
    """Identifies swing highs and lows."""
    highs = []
    lows = []
    for i in range(window, len(df) - window):
        is_swing_high = True
        is_swing_low = True
        for j in range(1, window + 1):
            if df['high'].iloc[i] <= df['high'].iloc[i-j] or df['high'].iloc[i] <= df['high'].iloc[i+j]:
                is_swing_high = False
            if df['low'].iloc[i] >= df['low'].iloc[i-j] or df['low'].iloc[i] >= df['low'].iloc[i+j]:
                is_swing_low = False
        
        if is_swing_high: highs.append((i, df['high'].iloc[i]))
        if is_swing_low: lows.append((i, df['low'].iloc[i]))
    return highs, lows

def find_fvg(df, bias, ema50, ema200):
    """
    Scans the most recent candles for a Fair Value Gap.
    Returns (Entry Price, Stop Loss Price) if found.
    """
    recent_df = df.tail(15).reset_index(drop=True)
    if len(recent_df) < 3: return None, None
    
    for i in range(len(recent_df) - 3, 0, -1):
        candle1 = recent_df.iloc[i-1]
        candle2 = recent_df.iloc[i]
        candle3 = recent_df.iloc[i+1]
        
        if bias == "BULLISH":
            if candle1['high'] < candle3['low']:
                entry_price = candle1['high'] + ((candle3['low'] - candle1['high']) / 2)
                sl_price = recent_df['low'].min() 
                if entry_price > sl_price:
                    if pass_ai_filter(df, ema50, ema200, abs(entry_price - sl_price), 1):
                        return entry_price, sl_price
                
        elif bias == "BEARISH":
            if candle1['low'] > candle3['high']:
                entry_price = candle3['high'] + ((candle1['low'] - candle3['high']) / 2)
                sl_price = recent_df['high'].max()
                if entry_price < sl_price:
                    if pass_ai_filter(df, ema50, ema200, abs(entry_price - sl_price), 0):
                        return entry_price, sl_price
                
    return None, None

def analyze_ict_setup(symbol, tf_trend_str, tf_setup_str, tf_entry_str):
    """
    Combines Trend Bias, Setup Structure, and Entry FVG based on dynamic timeframes.
    Returns action ('BUY'/'SELL'), entry_price, sl_price.
    """
    # 1. Trend Bias
    bias, ema50, ema200 = get_trend_bias(symbol, tf_trend_str)
    if not bias: return None, None, None
    
    # 2. Setup Structure
    df_setup = get_data(symbol, TIMEFRAME_MAP.get(tf_setup_str, mt5.TIMEFRAME_H1), 100)
    if df_setup is None: return None, None, None
    
    # 3. Entry FVG
    df_entry = get_data(symbol, TIMEFRAME_MAP.get(tf_entry_str, mt5.TIMEFRAME_M15), 50)
    if df_entry is None: return None, None, None
    
    entry_price, sl_price = find_fvg(df_entry, bias, ema50, ema200)
    
    if entry_price and sl_price:
        action = "BUY" if bias == "BULLISH" else "SELL"
        return action, entry_price, sl_price
        
    return None, None, None
