import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import joblib
import os
from config import SYMBOL, STOP_TRADING_BALANCE, FIXED_TP_USD, FIXED_LOT_SIZE
from strategy import TIMEFRAME_MAP

INITIAL_BALANCE = 2000.0
DYNAMIC_RR_RATIO = 2.0

# Load AI Model
AI_MODEL = None
MODEL_PATH = r"c:\Users\NUKE\Desktop\FundedNext Instant\ai_filter.pkl"
if os.path.exists(MODEL_PATH):
    AI_MODEL = joblib.load(MODEL_PATH)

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

def run_backtest():
    if not mt5.initialize():
        print("MT5 initialize failed!")
        return

    print("Fetching historical data (Max allowed by MT5)...")
    rates_trend = mt5.copy_rates_from_pos(SYMBOL, mt5.TIMEFRAME_M15, 0, 5000)
    rates_entry = mt5.copy_rates_from_pos(SYMBOL, mt5.TIMEFRAME_M1, 0, 50000)
    
    if rates_trend is None or rates_entry is None:
        mt5.shutdown()
        return

    df_trend = pd.DataFrame(rates_trend)
    df_trend['time'] = pd.to_datetime(df_trend['time'], unit='s')
    df_trend.set_index('time', inplace=True)
    
    df_entry = pd.DataFrame(rates_entry)
    df_entry['time'] = pd.to_datetime(df_entry['time'], unit='s')
    df_entry.set_index('time', inplace=True)

    # Trend Bias
    df_trend['EMA_50'] = df_trend['close'].ewm(span=50, adjust=False).mean()
    df_trend['EMA_200'] = df_trend['close'].ewm(span=200, adjust=False).mean()
    df_trend['bias'] = np.where((df_trend['close'] > df_trend['EMA_50']) & (df_trend['EMA_50'] > df_trend['EMA_200']), 'BULLISH',
                       np.where((df_trend['close'] < df_trend['EMA_50']) & (df_trend['EMA_50'] < df_trend['EMA_200']), 'BEARISH', None))
    
    df_trend_resampled = df_trend[['bias', 'EMA_50', 'EMA_200']].resample('1min').ffill()
    df_entry = df_entry.join(df_trend_resampled, how='left')
    df_entry['bias'] = df_entry['bias'].ffill()
    df_entry['EMA_50'] = df_entry['EMA_50'].ffill()
    df_entry['EMA_200'] = df_entry['EMA_200'].ffill()

    # Pre-calculate features
    print("Calculating AI Features for backtest...")
    df_entry['rsi'] = calc_rsi(df_entry['close'], 14)
    df_entry['atr'] = calc_atr(df_entry, 14)
    df_entry['hour'] = df_entry.index.hour
    df_entry['dayofweek'] = df_entry.index.dayofweek
    df_entry['dist_ema50'] = (df_entry['close'] - df_entry['EMA_50']).abs()
    df_entry['dist_ema200'] = (df_entry['close'] - df_entry['EMA_200']).abs()
    
    balance = INITIAL_BALANCE
    active_trade = None
    trades = []
    skipped_by_ai = 0
    
    m1_highs = df_entry['high'].values
    m1_lows = df_entry['low'].values
    m1_close = df_entry['close'].values
    m1_biases = df_entry['bias'].values
    
    m1_rsi = df_entry['rsi'].values
    m1_atr = df_entry['atr'].values
    m1_hour = df_entry['hour'].values
    m1_dow = df_entry['dayofweek'].values
    m1_dist50 = df_entry['dist_ema50'].values
    m1_dist200 = df_entry['dist_ema200'].values
    
    symbol_info = mt5.symbol_info(SYMBOL)
    contract_size = symbol_info.trade_contract_size if symbol_info else 100.0

    print("Running simulation...")
    for i in range(15, len(df_entry)):
        if balance <= STOP_TRADING_BALANCE:
            break
            
        current_time = df_entry.index[i]
        current_high = m1_highs[i]
        current_low = m1_lows[i]
        
        # Manage Active Trade
        if active_trade:
            if (active_trade['type'] == 'BUY' and current_low <= active_trade['sl']) or \
               (active_trade['type'] == 'SELL' and current_high >= active_trade['sl']):
                loss_amount = abs(active_trade['entry'] - active_trade['sl']) * active_trade['lot'] * contract_size
                balance -= loss_amount
                trades.append({'time': current_time, 'type': 'LOSS', 'pnl': -loss_amount, 'balance': balance})
                active_trade = None
                continue
                
            if (active_trade['type'] == 'BUY' and current_high >= active_trade['tp']) or \
               (active_trade['type'] == 'SELL' and current_low <= active_trade['tp']):
                profit_amount = abs(active_trade['tp'] - active_trade['entry']) * active_trade['lot'] * contract_size
                balance += profit_amount
                trades.append({'time': current_time, 'type': 'WIN', 'pnl': profit_amount, 'balance': balance})
                active_trade = None
                continue
        
        # Look for setups
        if not active_trade:
            bias = m1_biases[i]
            if pd.isna(bias) or bias is None: continue
            
            candle1_h = m1_highs[i-3]; candle1_l = m1_lows[i-3]
            candle3_h = m1_highs[i-1]; candle3_l = m1_lows[i-1]
            
            entry = None
            sl = None
            trade_type = None
            
            if bias == 'BULLISH' and candle1_h < candle3_l:
                entry = candle1_h + (candle3_l - candle1_h) / 2
                sl = np.min(m1_lows[i-15:i])
                if entry > sl: trade_type = 'BUY'
                        
            elif bias == 'BEARISH' and candle1_l > candle3_h:
                entry = candle3_h + (candle1_l - candle3_h) / 2
                sl = np.max(m1_highs[i-15:i])
                if entry < sl: trade_type = 'SELL'
                
            if trade_type and entry and sl:
                sl_dist = abs(entry - sl)
                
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
                        continue # AI REJECTED THE TRADE!
                
                # AI APPROVED
                lot = FIXED_LOT_SIZE
                tp = entry + (sl_dist * DYNAMIC_RR_RATIO) if trade_type == 'BUY' else entry - (sl_dist * DYNAMIC_RR_RATIO)
                active_trade = {'type': trade_type, 'entry': entry, 'sl': sl, 'tp': tp, 'lot': lot}

    mt5.shutdown()

    print("\n--- BACKTEST RESULTS (Max MT5 Data: ~35 Days) ---")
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
                
    else:
        print("No trades were taken during the simulation.")

if __name__ == "__main__":
    run_backtest()
