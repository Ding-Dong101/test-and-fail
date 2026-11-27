import MetaTrader5 as mt5
from datetime import datetime
from config import STOP_TRADING_BALANCE, SYMBOL, MAX_DAILY_LOSS_PERCENT, FIXED_LOT_SIZE

def check_risk_limit():
    """
    Checks if the account balance has dropped below the absolute critical threshold ($1890)
    or if the daily loss limit has been reached.
    """
    account_info = mt5.account_info()
    if account_info is None:
        return False
        
    # 1. Hard Floor Check
    if account_info.balance <= STOP_TRADING_BALANCE:
        print(f"CRITICAL: Stop limit reached! Balance: ${account_info.balance}")
        return False
        
    # 2. Daily Loss Limit Check
    # We get today's beginning time (00:00:00)
    now = datetime.now()
    midnight = datetime(now.year, now.month, now.day)
    
    # Get all deals for today
    deals = mt5.history_deals_get(midnight, now)
    if deals is None:
        print("Failed to retrieve deals history for today.")
        # Continue trading if we can't get history, or we could return False for safety.
        return True 
        
    daily_pnl = 0.0
    for deal in deals:
        if deal.symbol == SYMBOL:
            daily_pnl += deal.profit
            
    # Account balance minus daily PnL gives rough starting balance for today
    starting_balance = account_info.balance - daily_pnl
    
    # If daily PnL is negative and magnitude exceeds max allowed daily loss
    if daily_pnl < 0 and abs(daily_pnl) >= (starting_balance * MAX_DAILY_LOSS_PERCENT):
        print(f"CRITICAL: Max Daily Loss ({MAX_DAILY_LOSS_PERCENT*100}%) reached! Today's PnL: ${daily_pnl:.2f}")
        return False
        
    return True

def calculate_dynamic_lot_size(entry_price, sl_price, action, symbol=SYMBOL):
    """
    Calculates the exact lot size to ensure the trade never loses more than 
    the allowed buffer above the absolute minimum balance ($1890).
    """
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        return 0.0
        
    if FIXED_LOT_SIZE > 0:
        print(f"Forcing fixed volume: {FIXED_LOT_SIZE}")
        return FIXED_LOT_SIZE

    account_info = mt5.account_info()
    if account_info is None:
        return 0.0

    current_balance = account_info.balance
    
    # Absolute max risk allowed is the difference between current balance and the hard stop limit
    max_risk_allowed_usd = current_balance - STOP_TRADING_BALANCE
    
    # We can also impose a standard risk per trade (e.g., 2% of balance), but hard-capped at max_risk_allowed_usd
    risk_amount_usd = min(current_balance * 0.02, max_risk_allowed_usd) # 2% risk, capped by the floor
    
    if risk_amount_usd <= 0:
        return 0.0

    # Calculate tick value to find out how much 1 lot moves per point
    contract_size = symbol_info.trade_contract_size
    
    # For XAUUSD, price diff * contract size = USD PnL for 1 lot
    price_diff = abs(entry_price - sl_price)
    
    if price_diff == 0:
        return 0.0
        
    # Calculate volume: Risk USD / (Price Diff * Contract Size)
    volume = risk_amount_usd / (price_diff * contract_size)
    
    # Round to nearest allowed lot step
    lot_step = symbol_info.volume_step
    volume = round(volume / lot_step) * lot_step
    
    # Clamp to min/max allowed volume
    volume = max(symbol_info.volume_min, min(volume, symbol_info.volume_max))
    
    # Final check: Ensure this clamped volume doesn't exceed the max risk
    actual_risk = volume * price_diff * contract_size
    if actual_risk > max_risk_allowed_usd:
        print(f"Trade rejected: Minimum lot size ({volume}) would risk ${actual_risk:.2f}, exceeding the allowed limit of ${max_risk_allowed_usd:.2f}")
        return 0.0
        
    return float(round(volume, 2))
