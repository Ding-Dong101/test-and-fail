import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime
import pytz
import pytz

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
        return "BULLISH"
    elif current_close < current_ema50 and current_ema50 < current_ema200:
        return "BEARISH"
    return None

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

def check_price_action_confirmation(symbol, tf_str, bias):
    # Fetch recent candles on lower timeframe
    df = get_data(symbol, TIMEFRAME_MAP.get(tf_str, mt5.TIMEFRAME_M1), 10)
    if df is None or len(df) < 3: return False
    
    # Check the last two fully closed candles (iloc[-3] and iloc[-2])
    # iloc[-1] is the currently forming, incomplete candle.
    for i in range(-3, -1):
        prev_candle = df.iloc[i-1]
        curr_candle = df.iloc[i]
        
        prev_open = prev_candle['open']
        prev_close = prev_candle['close']
        curr_open = curr_candle['open']
        curr_close = curr_candle['close']
        
        if bias == "BULLISH":
            # Bullish Engulfing: previous is bearish, current is bullish and engulfs previous body
            is_prev_bearish = prev_close < prev_open
            is_curr_bullish = curr_close > curr_open
            if is_prev_bearish and is_curr_bullish and curr_close >= prev_open:
                return True
                
        elif bias == "BEARISH":
            # Bearish Engulfing: previous is bullish, current is bearish and engulfs previous body
            is_prev_bullish = prev_close > prev_open
            is_curr_bearish = curr_close < curr_open
            if is_prev_bullish and is_curr_bearish and curr_close <= prev_open:
                return True
                
    return False
    
    # Calculate MACD (12, 26, 9)
    df['ema12'] = df['close'].ewm(span=12, adjust=False).mean()
    df['ema26'] = df['close'].ewm(span=26, adjust=False).mean()
    df['macd'] = df['ema12'] - df['ema26']
    df['signal'] = df['macd'].ewm(span=9, adjust=False).mean()
    
    # Look for a recent crossover in the last 3 candles
    for i in range(-3, 0):
        prev_macd = df.iloc[i-1]['macd']
        prev_sig = df.iloc[i-1]['signal']
        curr_macd = df.iloc[i]['macd']
        curr_sig = df.iloc[i]['signal']
        
        if bias == "BULLISH":
            # Bullish crossover: MACD crosses ABOVE Signal
            if prev_macd <= prev_sig and curr_macd > curr_sig:
                return True
        elif bias == "BEARISH":
            # Bearish crossover: MACD crosses BELOW Signal
            if prev_macd >= prev_sig and curr_macd < curr_sig:
                return True
                
    return False

def find_fvg_and_confirm(df, symbol, tf_entry_str, bias):
    """
    Scans the most recent candles for a Fair Value Gap, checks if price is inside it,
    and then checks MACD for turnaround confirmation.
    """
    recent_df = df.tail(15).reset_index(drop=True)
    if len(recent_df) < 3: return None, None
    
    tick = mt5.symbol_info_tick(symbol)
    if tick is None: return None, None
    current_price = tick.ask if bias == "BULLISH" else tick.bid
    
    for i in range(len(recent_df) - 3, 0, -1):
        candle1 = recent_df.iloc[i-1]
        candle2 = recent_df.iloc[i]
        candle3 = recent_df.iloc[i+1]
        
        if bias == "BULLISH":
            if candle1['high'] < candle3['low']:
                sl_price = recent_df['low'].min()
                # Check if current price is inside the FVG zone or slightly below it
                if sl_price < current_price <= candle3['low']:
                    if check_price_action_confirmation(symbol, tf_entry_str, bias):
                        return current_price, sl_price
                        
        elif bias == "BEARISH":
            if candle1['low'] > candle3['high']:
                sl_price = recent_df['high'].max()
                if sl_price > current_price >= candle3['high']:
                    if check_price_action_confirmation(symbol, tf_entry_str, bias):
                        return current_price, sl_price
                        
    return None, None
    
    for i in range(len(recent_df) - 3, 0, -1): # Scan backwards from most recent completed candles
        candle1 = recent_df.iloc[i-1]
        candle2 = recent_df.iloc[i]
        candle3 = recent_df.iloc[i+1]
        
        if bias == "BULLISH":
            # Bullish FVG: Candle 1 High < Candle 3 Low
            if candle1['high'] < candle3['low']:
                entry_price = candle1['high'] + ((candle3['low'] - candle1['high']) / 2) # Enter at 50% of FVG
                sl_price = recent_df['low'].min() 
                return entry_price, sl_price
                
        elif bias == "BEARISH":
            # Bearish FVG: Candle 1 Low > Candle 3 High
            if candle1['low'] > candle3['high']:
                entry_price = candle3['high'] + ((candle1['low'] - candle3['high']) / 2) # Enter at 50%
                sl_price = recent_df['high'].max()
                return entry_price, sl_price
                
    return None, None

def analyze_ict_setup(symbol, tf_trend_str, tf_setup_str, tf_entry_str):
    """
    Combines Trend Bias, Setup Structure, and Entry FVG based on dynamic timeframes.
    Returns action ('BUY'/'SELL'), entry_price, sl_price.
    """
    # 1. Trend Bias
    bias = get_trend_bias(symbol, tf_trend_str)
    if not bias: return None, None, None
    
    # 2. Setup Structure
    df_setup = get_data(symbol, TIMEFRAME_MAP.get(tf_setup_str, mt5.TIMEFRAME_H1), 100)
    if df_setup is None: return None, None, None
    
    # 3. Entry FVG
    df_entry = get_data(symbol, TIMEFRAME_MAP.get(tf_entry_str, mt5.TIMEFRAME_M15), 50)
    if df_entry is None: return None, None, None
    
    entry_price, sl_price = find_fvg_and_confirm(df_entry, symbol, tf_entry_str, bias)
    
    if entry_price and sl_price:
        action = "BUY" if bias == "BULLISH" else "SELL"
        return action, entry_price, sl_price
        
    return None, None, None
