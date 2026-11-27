import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import pytz
import os
import xgboost as xgb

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

# --- Configuration ---
from config import SYMBOL, STOP_TRADING_BALANCE, FIXED_TP_USD, MAX_POSITIONS, STRATEGIES, FIXED_LOT_SIZE
from strategy import TIMEFRAME_MAP

# Choose which strategy profile to backtest: "SCALP" or "SWING"
BACKTEST_STRATEGY = "SCALP"

# We'll set a standard testing balance, but the floor comes from config
INITIAL_BALANCE = 2000.0  # Slightly above the $5 floor for a micro-test, or 2000 if they were funded. Let's use 20.0 based on their recent test.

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

def get_historical_data(symbol, timeframe, bars=250000):
    """Downloads historical data from MT5 using number of bars."""
    print(f"Fetching {bars} historical bars for {symbol}...")
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
    
    if rates is None or len(rates) == 0:
        print(f"Failed to fetch data for timeframe {timeframe}. Error: {mt5.last_error()}")
        return None
        
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_simulated_lot_size(balance, entry_price, sl_price, contract_size):
    """Simulates the dynamic lot sizing logic from live trading."""
    max_risk_allowed = balance - STOP_TRADING_BALANCE
    risk_amount = min(balance * 0.02, max_risk_allowed)
    
    if risk_amount <= 0: return 0.0
    
    price_diff = abs(entry_price - sl_price)
    if price_diff == 0: return 0.0
    
    # Calculate volume based on risk
    volume = risk_amount / (price_diff * contract_size)
    volume = round(volume, 2)
    
    # Check if risk exceeds allowance after rounding
    actual_risk = volume * price_diff * contract_size
    if actual_risk > max_risk_allowed:
        return 0.0
    
    return max(0.01, volume) # Minimum lot size

def run_backtest():
    if not mt5.initialize():
        print("MT5 initialize failed! Error:", mt5.last_error())
        return

    # Check if symbol exists
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print(f"Error: Symbol {SYMBOL} not found in MT5. Please check if your broker uses a suffix like XAUUSD.r or XAUUSD+")
        mt5.shutdown()
        return

    # Load selected strategy profile
    strategy_profile = next((s for s in STRATEGIES if s['name'] == BACKTEST_STRATEGY), None)
    if not strategy_profile:
        print(f"Error: Strategy '{BACKTEST_STRATEGY}' not found in config.py")
        mt5.shutdown()
        return
        
    trend_tf = TIMEFRAME_MAP.get(strategy_profile['trend'], mt5.TIMEFRAME_M15)
    entry_tf = TIMEFRAME_MAP.get(strategy_profile['entry'], mt5.TIMEFRAME_M1)
    
    resample_freq_map = {
        mt5.TIMEFRAME_M1: '1min',
        mt5.TIMEFRAME_M5: '5min',
        mt5.TIMEFRAME_M15: '15min',
        mt5.TIMEFRAME_H1: '1h',
        mt5.TIMEFRAME_H4: '4h',
    }
    resample_freq = resample_freq_map.get(entry_tf, '1min')

    # Fetch Data
    df_trend = get_historical_data(SYMBOL, trend_tf, bars=10000)
    df_entry = get_historical_data(SYMBOL, entry_tf, bars=60000)
    
    if df_trend is None or df_entry is None:
        mt5.shutdown()
        return

    # Calculate Trend Bias (50 & 200 EMA)
    df_trend['EMA_50'] = df_trend['close'].ewm(span=50, adjust=False).mean()
    df_trend['EMA_200'] = df_trend['close'].ewm(span=200, adjust=False).mean()
    
    df_trend['bias'] = np.where(
        (df_trend['close'] > df_trend['EMA_50']) & (df_trend['EMA_50'] > df_trend['EMA_200']), 'BULLISH',
        np.where((df_trend['close'] < df_trend['EMA_50']) & (df_trend['EMA_50'] < df_trend['EMA_200']), 'BEARISH', None)
    )
    
    # Forward fill the trend bias to the entry timeframe
    df_trend_resampled = df_trend[['bias', 'EMA_50', 'EMA_200']].resample(resample_freq).ffill()
    df_entry = df_entry.join(df_trend_resampled, how='left')
    df_entry['bias'] = df_entry['bias'].ffill()
    df_entry['EMA_50'] = df_entry['EMA_50'].ffill()
    df_entry['EMA_200'] = df_entry['EMA_200'].ffill()

    # Calculate AI Features
    df_entry['rsi'] = calc_rsi(df_entry['close'], 14)
    df_entry['atr'] = calc_atr(df_entry, 14)
    df_entry['hour'] = df_entry.index.hour
    df_entry['dayofweek'] = df_entry.index.dayofweek
    df_entry['dist_ema50'] = (df_entry['close'] - df_entry['EMA_50']).abs()
    df_entry['dist_ema200'] = (df_entry['close'] - df_entry['EMA_200']).abs()

    # Calculate MACD on entry timeframe
    df_entry['ema12'] = df_entry['close'].ewm(span=12, adjust=False).mean()
    df_entry['ema26'] = df_entry['close'].ewm(span=26, adjust=False).mean()
    df_entry['macd'] = df_entry['ema12'] - df_entry['ema26']
    df_entry['signal'] = df_entry['macd'].ewm(span=9, adjust=False).mean()


    # Simulation Variables
    balance = INITIAL_BALANCE
    active_trade = None
    trades = []
    skipped_by_ai = 0
    
    print("Starting simulation loop...")
    
    # Get contract size for PnL calculation
    symbol_info = mt5.symbol_info(SYMBOL)
    contract_size = symbol_info.trade_contract_size if symbol_info else 100.0

    # Convert to array for faster iteration than iterrows
    m1_times = df_entry.index
    m1_highs = df_entry['high'].values
    m1_lows = df_entry['low'].values
    m1_close = df_entry['close'].values
    m1_open = df_entry['open'].values
    m1_biases = df_entry['bias'].values
    m1_rsi = df_entry['rsi'].values
    m1_atr = df_entry['atr'].values
    m1_hour = df_entry['hour'].values
    m1_dow = df_entry['dayofweek'].values
    m1_dist50 = df_entry['dist_ema50'].values
    m1_dist200 = df_entry['dist_ema200'].values

    
    for i in range(15, len(df_entry)):
        # Check risk limits
        if balance <= STOP_TRADING_BALANCE:
            print(f"ACCOUNT BLOWN AT {m1_times[i]}: Hit strict floor of ${STOP_TRADING_BALANCE}")
            break
            
        current_time = m1_times[i]
        current_high = m1_highs[i]
        current_low = m1_lows[i]
        
        # 1. Manage Active Trade
        if active_trade:
            # Check Stop Loss
            if (active_trade['type'] == 'BUY' and current_low <= active_trade['sl']) or \
               (active_trade['type'] == 'SELL' and current_high >= active_trade['sl']):
                
                loss_amount = abs(active_trade['entry'] - active_trade['sl']) * active_trade['lot'] * contract_size
                balance -= loss_amount
                trades.append({'time': current_time, 'type': 'LOSS', 'pnl': -loss_amount, 'balance': balance})
                active_trade = None
                continue
                
            # Check Take Profit
            if (active_trade['type'] == 'BUY' and current_high >= active_trade['tp']) or \
               (active_trade['type'] == 'SELL' and current_low <= active_trade['tp']):
                
                profit_amount = abs(active_trade['tp'] - active_trade['entry']) * active_trade['lot'] * contract_size
                balance += profit_amount
                trades.append({'time': current_time, 'type': 'WIN', 'pnl': profit_amount, 'balance': balance})
                active_trade = None
                continue
        
        # 2. Look for new setups if no active trade
        if not active_trade:
            bias = m1_biases[i]
            if pd.isna(bias) or bias is None: continue
            
            current_close = m1_close[i]
            
            # Check for Engulfing on the previous fully closed candle (i-1) compared to (i-2)
            prev_open = m1_open[i-2]; prev_close = m1_close[i-2]
            curr_open = m1_open[i-1]; curr_close = m1_close[i-1]
            
            is_bullish_engulfing = (prev_close < prev_open) and (curr_close > curr_open) and (curr_close >= prev_open)
            is_bearish_engulfing = (prev_close > prev_open) and (curr_close < curr_open) and (curr_close <= prev_open)
            
            entry_signal = False
            sl = None
            fvg_entry_price = None
            
            for j in range(i-15, i-2):
                candle1_h = m1_highs[j]; candle1_l = m1_lows[j]
                candle3_h = m1_highs[j+2]; candle3_l = m1_lows[j+2]
                
                if bias == 'BULLISH' and candle1_h < candle3_l:
                    sl_candidate = np.min(m1_lows[j:i])
                    if sl_candidate < current_close <= candle3_l:
                        if is_bullish_engulfing:
                            entry_signal = True
                            sl = sl_candidate
                            fvg_entry_price = current_close
                            break
                            
                elif bias == 'BEARISH' and candle1_l > candle3_h:
                    sl_candidate = np.max(m1_highs[j:i])
                    if sl_candidate > current_close >= candle3_h:
                        if is_bearish_engulfing:
                            entry_signal = True
                            sl = sl_candidate
                            fvg_entry_price = current_close
                            break
                            
            if entry_signal and fvg_entry_price and sl:
                if (bias == 'BULLISH' and fvg_entry_price > sl) or (bias == 'BEARISH' and fvg_entry_price < sl):
                    trade_type = 'BUY' if bias == 'BULLISH' else 'SELL'
                    sl_dist = abs(fvg_entry_price - sl)
                    
                    # Check AI Filter
                    if AI_MODEL is not None and not pd.isna(m1_rsi[i]):
                        features = pd.DataFrame([{
                            'rsi': m1_rsi[i],
                            'atr': m1_atr[i],
                            'hour': m1_hour[i],
                            'dayofweek': m1_dow[i],
                            'dist_ema50': m1_dist50[i],
                            'dist_ema200': m1_dist200[i],
                            'fvg_size': sl_dist,
                            'is_buy': 1 if trade_type == 'BUY' else 0
                        }])
                        prediction = AI_MODEL.predict(features)[0]
                        if prediction == 0:
                            skipped_by_ai += 1
                            continue # Skip the trade
                    
                    lot = FIXED_LOT_SIZE
                    tp_price_diff = FIXED_TP_USD / (lot * contract_size)
                    tp = fvg_entry_price + tp_price_diff if bias == 'BULLISH' else fvg_entry_price - tp_price_diff
                    active_trade = {'type': trade_type, 'entry': fvg_entry_price, 'sl': sl, 'tp': tp, 'lot': lot}

    mt5.shutdown()

    # --- Reporting ---
    print("\n--- BACKTEST RESULTS (2 MONTHS) ---")
    print(f"Initial Balance: ${INITIAL_BALANCE}")
    print(f"Final Balance: ${balance:.2f}")
    
    if len(trades) > 0:
        wins = len([t for t in trades if t['type'] == 'WIN'])
        losses = len([t for t in trades if t['type'] == 'LOSS'])
        win_rate = (wins / len(trades)) * 100
        
        print(f"Total Trades Taken: {len(trades)}")
        print(f"Trades SKIPPED by AI: {skipped_by_ai}")
        print(f"Wins: {wins}")
        print(f"Losses: {losses}")
        print(f"Win Rate: {win_rate:.2f}%")
        print(f"Net PnL: ${(balance - INITIAL_BALANCE):.2f}")
        
        # Milestone checks
        for t in trades:
            if t['balance'] >= 4000:
                print(f"\n[Milestone] Account reached $4,000 on: {t['time']}")
                break
                
    else:
        print("No trades were taken during the simulation.")

if __name__ == "__main__":
    run_backtest()
