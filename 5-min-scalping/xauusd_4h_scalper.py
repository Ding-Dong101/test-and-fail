import MetaTrader5 as mt5
import time
from datetime import datetime
import pandas as pd

# ==========================================
# CONFIGURATION
# ==========================================
SYMBOL = "XAUUSD"
LOT_SIZE = 0.1
MAGIC = 424242
DEVIATION = 20

# TIME SETTINGS (BROKER TIME)
# Since the strategy requires NY time 00:00 to 04:00, you need to set the
# equivalent broker hours here. For example, if your broker is UTC+3, 
# NY 00:00 is often 07:00 broker time.
NY_00_HOUR_BROKER = 7 
NY_04_HOUR_BROKER = 11

# The hour to stop looking for new setups (e.g., end of NY session)
END_OF_DAY_HOUR = 23

# ==========================================
# STATE VARIABLES
# ==========================================
range_date = None
range_high = None
range_low = None

breakout_state = None      # None, "SHORT", "LONG"
breakout_extreme = None

def get_last_closed_candle(symbol, timeframe):
    """Fetches the most recently closed candle."""
    # We fetch 2 candles. Index 0 is the current forming candle, Index 1 is the last closed one.
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 1, 1)
    if rates is None or len(rates) == 0:
        return None
    return rates[0]

def update_range(current_time):
    """Updates the daily 4H range if the 4H window has passed."""
    global range_date, range_high, range_low, breakout_state, breakout_extreme
    
    current_day = current_time.date()
    
    # If it's a new day, or we haven't set the range for today
    if range_date != current_day:
        # Check if the 4-hour window has passed
        if current_time.hour >= NY_04_HOUR_BROKER:
            # Create datetime objects for the start and end of the range
            start_dt = datetime(current_day.year, current_day.month, current_day.day, NY_00_HOUR_BROKER, 0)
            end_dt = datetime(current_day.year, current_day.month, current_day.day, NY_04_HOUR_BROKER, 0)
            
            # Fetch M5 data within this 4H window to find the absolute high and low
            rates = mt5.copy_rates_range(SYMBOL, mt5.TIMEFRAME_M5, start_dt, end_dt)
            if rates is not None and len(rates) > 0:
                highs = [r[2] for r in rates] # index 2 is high
                lows = [r[3] for r in rates]  # index 3 is low
                
                range_high = max(highs)
                range_low = min(lows)
                range_date = current_day
                
                # Reset breakout state for the new day
                breakout_state = None
                breakout_extreme = None
                
                print(f"[{current_time}] New 4H Range Established for {range_date}: High={range_high}, Low={range_low}")

def execute_trade(order_type, price, sl, tp):
    """Sends a trade order to MT5."""
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": SYMBOL,
        "volume": LOT_SIZE,
        "type": order_type,
        "price": price,
        "sl": sl,
        "tp": tp,
        "deviation": DEVIATION,
        "magic": MAGIC,
        "comment": "4H Range Scalp",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order failed: code {result.retcode}")
    else:
        print(f"Order executed successfully! Ticket: {result.order}")

def main():
    if not mt5.initialize():
        print(f"MT5 initialization failed: {mt5.last_error()}")
        return
        
    mt5.symbol_select(SYMBOL, True)
    
    global breakout_state, breakout_extreme
    last_candle_time = 0
    
    print("XAUUSD 4H Scalper Bot started. Waiting for market ticks...")
    
    while True:
        tick = mt5.symbol_info_tick(SYMBOL)
        if tick is None:
            time.sleep(1)
            continue
            
        current_time = datetime.fromtimestamp(tick.time)
        
        # Check end of day - stop looking for trades
        if current_time.hour >= END_OF_DAY_HOUR:
            time.sleep(60) # Sleep longer since we're done for the day
            continue
            
        # Update the 4H range
        update_range(current_time)
        
        # If the range for today is established, start monitoring 5m candles
        if range_date == current_time.date() and range_high is not None:
            
            candle = get_last_closed_candle(SYMBOL, mt5.TIMEFRAME_M5)
            
            if candle is not None and candle[0] != last_candle_time:
                last_candle_time = candle[0] # Time of the closed candle
                
                c_open = candle[1]
                c_high = candle[2]
                c_low = candle[3]
                c_close = candle[4]
                
                print(f"[{datetime.fromtimestamp(candle[0])}] M5 Closed - C:{c_close}")
                
                # Check for Breakout High (Short Setup)
                if breakout_state is None and c_close > range_high:
                    breakout_state = "SHORT"
                    breakout_extreme = c_high
                    print(f"--> Breakout High detected! Waiting to go SHORT. Extreme: {breakout_extreme}")
                
                # Check for Breakout Low (Long Setup)
                elif breakout_state is None and c_close < range_low:
                    breakout_state = "LONG"
                    breakout_extreme = c_low
                    print(f"--> Breakout Low detected! Waiting to go LONG. Extreme: {breakout_extreme}")
                
                # Track extreme and check re-entry for SHORT
                elif breakout_state == "SHORT":
                    # Keep track of the highest point of the breakout move
                    if c_high > breakout_extreme:
                        breakout_extreme = c_high
                    
                    # Re-entered the range (Close is back below Range High)
                    if c_close < range_high:
                        print(f"--> Re-entered range! Executing SHORT. SL: {breakout_extreme}")
                        entry_price = mt5.symbol_info_tick(SYMBOL).bid
                        sl = breakout_extreme
                        risk = sl - entry_price
                        tp = entry_price - (2 * risk) # 1:2 Risk Reward
                        
                        if risk > 0:
                            execute_trade(mt5.ORDER_TYPE_SELL, entry_price, sl, tp)
                        else:
                            print("Invalid risk calculation. Skipping trade.")
                            
                        breakout_state = None # Reset state after executing trade
                        
                # Track extreme and check re-entry for LONG
                elif breakout_state == "LONG":
                    # Keep track of the lowest point of the breakout move
                    if c_low < breakout_extreme:
                        breakout_extreme = c_low
                        
                    # Re-entered the range (Close is back above Range Low)
                    if c_close > range_low:
                        print(f"--> Re-entered range! Executing LONG. SL: {breakout_extreme}")
                        entry_price = mt5.symbol_info_tick(SYMBOL).ask
                        sl = breakout_extreme
                        risk = entry_price - sl
                        tp = entry_price + (2 * risk) # 1:2 Risk Reward
                        
                        if risk > 0:
                            execute_trade(mt5.ORDER_TYPE_BUY, entry_price, sl, tp)
                        else:
                            print("Invalid risk calculation. Skipping trade.")
                            
                        breakout_state = None # Reset state after executing trade
                        
        # Sleep briefly to avoid aggressive polling
        time.sleep(1)

if __name__ == "__main__":
    main()
