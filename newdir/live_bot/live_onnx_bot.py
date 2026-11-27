import time
import json
import urllib.request
import urllib.error
import numpy as np
import pandas as pd
import onnxruntime as ort
import MetaTrader5 as mt5
from datetime import datetime
import pytz

# --- Configuration ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_M5
MODEL_PATH = "C:/Users/NUKE/Desktop/newdir/models/advanced_model_m5.onnx"
TELEGRAM_BOT_TOKEN = "8916621667:AAHykffayhF-7Wh0iyHAi1KVz0l7WQ-99tk"
TELEGRAM_CHAT_ID = "-1003962233033"

CONFIDENCE_THRESHOLD_BUY = 0.65
CONFIDENCE_THRESHOLD_SELL = 0.35

OPTIMAL_TP_DOLLARS = 5.00
OPTIMAL_SL_DOLLARS = 8.00
# Risk Management Configuration (FundedNext 2K Instant)
INITIAL_BALANCE = 2000.0
RISK_PERCENT_PER_TRADE = 1.0  # 1% of equity per trade
MAX_TRAILING_DRAWDOWN_PERCENT = 6.0 # 6% max trailing drawdown
MAX_TRADES_PER_DAY = 50       # Keep well under the 200 limit
MAX_OPEN_POSITIONS = 1        # Strict limit for risk management

# State tracking
high_watermark = INITIAL_BALANCE
daily_trade_count = 0
current_day = datetime.now(pytz.timezone("Etc/UTC")).date()

# Signal Tracking State
MAX_CONSECUTIVE_SIGNALS = 3
consecutive_signal_count = 0
last_signal_type = None

# Prevent sending the same signal multiple times for the same candle
last_processed_time = None

def calculate_lot_size(account_info, sl_price, current_price, symbol):
    """Calculate dynamic lot size based on risk percentage and SL distance."""
    symbol_info = mt5.symbol_info(symbol)
    if not symbol_info:
        return 0.01

    equity = account_info.equity
    risk_amount = equity * (RISK_PERCENT_PER_TRADE / 100.0)
    
    contract_size = symbol_info.trade_contract_size
    sl_distance = abs(current_price - sl_price)
    
    if sl_distance == 0:
        return symbol_info.volume_min
        
    lot_size = risk_amount / (contract_size * sl_distance)
    
    min_vol = symbol_info.volume_min
    max_vol = symbol_info.volume_max
    step = symbol_info.volume_step
    
    lot_size = round(lot_size / step) * step
    lot_size = max(min_vol, min(max_vol, lot_size))
    return round(lot_size, 2)

def check_trading_rules(account_info):
    """Check FundedNext drawdown and frequency rules."""
    global high_watermark, daily_trade_count, current_day
    
    if account_info.balance > high_watermark:
        high_watermark = account_info.balance
        
    max_allowed_loss = high_watermark * (MAX_TRAILING_DRAWDOWN_PERCENT / 100.0)
    minimum_equity_allowed = high_watermark - max_allowed_loss
    
    if account_info.equity <= minimum_equity_allowed:
        print(f"🛑 DRAWDOWN LIMIT REACHED: Equity ({account_info.equity:.2f}) is <= ({minimum_equity_allowed:.2f}). Trading halted.")
        return False
        
    today = datetime.now(pytz.timezone("Etc/UTC")).date()
    if today != current_day:
        current_day = today
        daily_trade_count = 0
        
    if daily_trade_count >= MAX_TRADES_PER_DAY:
        print(f"🛑 DAILY TRADE LIMIT REACHED ({MAX_TRADES_PER_DAY}). Trading Halted for today.")
        return False
        
    return True

def place_market_order(symbol, action, volume, sl, tp):
    tick = mt5.symbol_info_tick(symbol)
    if tick is None: return None
    
    if action == "BUY":
        order_type = mt5.ORDER_TYPE_BUY
        price = tick.ask
    else:
        order_type = mt5.ORDER_TYPE_SELL
        price = tick.bid
        
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(volume),
        "type": order_type,
        "price": price,
        "sl": float(sl),
        "tp": float(tp),
        "deviation": 20,
        "magic": 999999,
        "comment": "ONNX AI Trade",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    return mt5.order_send(request)

def send_telegram_message(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            pass
    except Exception as e:
        print(f"Error sending Telegram message: {e}")

def get_live_data(symbol, timeframe, num_candles=100):
    timezone = pytz.timezone("Etc/UTC")
    utc_from = datetime.now(timezone)
    rates = mt5.copy_rates_from(symbol, timeframe, utc_from, num_candles)
    if rates is None or len(rates) == 0:
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def calculate_features(df):
    df = df.copy()
    
    df['close'] = df['close'].astype(float)
    df['high'] = df['high'].astype(float)
    df['low'] = df['low'].astype(float)

    # MAs
    df['fast_ma'] = df['close'].ewm(span=3, adjust=False).mean()
    df['med_ma'] = df['close'].ewm(span=8, adjust=False).mean()
    df['slow_ma'] = df['close'].rolling(window=14).mean()

    # RSI
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / (loss + 1e-8)
    df['rsi'] = 100 - (100 / (1 + rs))

    # MACD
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

    # ADX
    up = df['high'] - df['high'].shift(1)
    down = df['low'].shift(1) - df['low']
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr1 = df['high'] - df['low']
    tr2 = np.abs(df['high'] - df['close'].shift(1))
    tr3 = np.abs(df['low'] - df['close'].shift(1))
    tr = np.maximum(tr1, np.maximum(tr2, tr3))
    atr = pd.Series(tr).ewm(alpha=1/14, adjust=False).mean()
    plus_di = 100 * (pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean() / (atr + 1e-8))
    minus_di = 100 * (pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean() / (atr + 1e-8))
    dx = (np.abs(plus_di - minus_di) / (np.abs(plus_di + minus_di) + 1e-8)) * 100
    df['f_adx'] = dx.ewm(alpha=1/14, adjust=False).mean()
    
    return df

def main():
    print("Starting ONNX Live Signal Bot...")
    if not mt5.initialize():
        print("initialize() failed, error code =", mt5.last_error())
        return
        
    print("Successfully connected to MetaTrader 5.")
    print(f"Loading ONNX Model from {MODEL_PATH}")
    
    try:
        session = ort.InferenceSession(MODEL_PATH)
        input_name = session.get_inputs()[0].name
    except Exception as e:
        print(f"Failed to load ONNX model: {e}")
        return

    print("Monitoring live data on M15 timeframe...")
    global last_processed_time

    try:
        while True:
            df = get_live_data(SYMBOL, TIMEFRAME, 50)
            if df is None:
                time.sleep(10)
                continue
                
            latest_bar_time = df['time'].iloc[-1]
            
            # Wait until a new candle closes
            if last_processed_time == latest_bar_time:
                time.sleep(10)
                continue
                
            # Wait for candle to officially close (usually we test the previous completed candle, index -2)
            # But the user asked to check it continuously or at close. We will just check the last closed candle (index -2)
            # So we only trigger when a new candle begins.
            
            # --- FundedNext Risk Check ---
            account_info = mt5.account_info()
            if not account_info:
                print("Failed to get account info. Skipping cycle.")
                time.sleep(10)
                continue
                
            if not check_trading_rules(account_info):
                time.sleep(60) # Wait a minute before checking again
                continue
            # -----------------------------
            
            df_features = calculate_features(df)
            last_closed = df_features.iloc[-2] # The most recently completed 5m candle
            
            # Extract features for the model
            features = ['f_fast', 'f_med', 'f_slow', 'f_rsi', 'f_macd', 'f_macd_sig', 'f_adx']
            
            # Ensure we have no NaNs
            if last_closed[features].isnull().any():
                time.sleep(10)
                continue
                
            input_data = last_closed[features].values.astype(np.float32).reshape(1, -1)
            
            # Run Inference
            outputs = session.run(None, {input_name: input_data})
            # Outputs: dir_target, tp_target, sl_target
            # Based on how sklearn random forest converts to ONNX, it usually outputs a single tensor with all targets
            prediction = outputs[0][0]
            
            dir_target = prediction[0]
            tp_target = prediction[1] / 100.0 # Convert back from multiplier (Gold is 100)
            sl_target = prediction[2] / 100.0

            current_close = last_closed['close']
            
            print(f"[{latest_bar_time}] AI Prediction -> Dir: {dir_target:.3f}, TP diff: {tp_target:.2f}, SL diff: {sl_target:.2f}")

            signal = None
            if dir_target >= CONFIDENCE_THRESHOLD_BUY:
                signal = "BUY"
                sl_price = current_close - OPTIMAL_SL_DOLLARS
                if dir_target >= 0.80:
                    tp_price = current_close + tp_target
                else:
                    tp_price = current_close + OPTIMAL_TP_DOLLARS
            elif dir_target <= CONFIDENCE_THRESHOLD_SELL:
                signal = "SELL"
                sl_price = current_close + OPTIMAL_SL_DOLLARS
                if dir_target <= 0.20:
                    tp_price = current_close - tp_target
                else:
                    tp_price = current_close - OPTIMAL_TP_DOLLARS
                
            if signal:
                global consecutive_signal_count, last_signal_type, daily_trade_count
                
                # Check maximum open positions first
                positions = mt5.positions_get(symbol=SYMBOL)
                num_positions = len(positions) if positions is not None else 0
                
                if num_positions >= MAX_OPEN_POSITIONS:
                    print(f"[{latest_bar_time}] Ignored {signal} signal: Max open positions ({MAX_OPEN_POSITIONS}) reached.")
                    last_processed_time = latest_bar_time
                    time.sleep(60)
                    continue

                if signal == last_signal_type:
                    consecutive_signal_count += 1
                else:
                    consecutive_signal_count = 1
                    last_signal_type = signal
                    
                if consecutive_signal_count <= MAX_CONSECUTIVE_SIGNALS:
                    # Calculate dynamic lot size
                    dynamic_lot = calculate_lot_size(account_info, sl_price, current_close, SYMBOL)
                    print(f">>> SIGNAL: {signal} at {current_close} | Lot: {dynamic_lot} | TP: {tp_price:.2f} | SL: {sl_price:.2f}")
                    
                    # Execute Trade
                    result = place_market_order(SYMBOL, signal, dynamic_lot, sl_price, tp_price)
                    if result and result.retcode == mt5.TRADE_RETCODE_DONE:
                        daily_trade_count += 1
                        print(f"Trade successfully placed! Ticket: {result.order}")
                        exec_msg = f"\n✅ <b>Trade Executed!</b> Ticket: {result.order}"
                    else:
                        print(f"Trade failed. Error: {mt5.last_error()}")
                        exec_msg = f"\n❌ <b>Execution Failed.</b> Error: {mt5.last_error()}"
                    
                    msg = (
                        f"🤖 <b>[AI ONNX Model - FundedNext 2K]</b> 🚨\n"
                        f"<b>Symbol:</b> {SYMBOL} | <b>Action:</b> {signal}\n"
                        f"<b>Lot Size:</b> {dynamic_lot} (Risk: {RISK_PERCENT_PER_TRADE}%)\n"
                        f"<b>Entry (Close):</b> {current_close:.2f}\n"
                        f"<b>Take Profit:</b> {tp_price:.2f}\n"
                        f"<b>Stop Loss:</b> {sl_price:.2f}\n"
                        f"<b>Equity:</b> ${account_info.equity:.2f} | <b>Drawdown Limit:</b> ${(high_watermark * (1 - MAX_TRAILING_DRAWDOWN_PERCENT/100.0)):.2f}"
                        f"{exec_msg}"
                    )
                    send_telegram_message(msg)
                else:
                    print(f"[{latest_bar_time}] Ignored {signal} signal: Max consecutive limit ({MAX_CONSECUTIVE_SIGNALS}) reached.")

            last_processed_time = latest_bar_time
            time.sleep(60) # Wait a bit before next check to save CPU

    except KeyboardInterrupt:
        print("Bot stopped by user.")
    finally:
        mt5.shutdown()

if __name__ == "__main__":
    main()
