import MetaTrader5 as mt5
from config import SYMBOL, MAGIC_NUMBER, FIXED_TP_USD, USE_DYNAMIC_TP, DYNAMIC_RR_RATIO, FIXED_LOT_SIZE
from config import BOT_NAME, MAX_POSITIONS, SEND_SIGNALS_ONLY
from risk_management import calculate_dynamic_lot_size
from notifier import send_telegram_message

def place_limit_order(action, entry_price, sl_price, symbol=SYMBOL, strategy_name="ICT"):
    """
    Places a Buy Limit or Sell Limit order at the FVG with a calculated Stop Loss.
    """
    lot_size = FIXED_LOT_SIZE # Hardcoded to 0.01 via config
    if lot_size <= 0:
        print("Trade aborted due to risk limits.")
        return False

    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        print(f"Failed to get tick for {symbol}")
        return False
        
    current_ask = tick.ask
    current_bid = tick.bid

    symbol_info = mt5.symbol_info(symbol)
    contract_size = symbol_info.trade_contract_size if symbol_info else 100.0
    
    if USE_DYNAMIC_TP:
        # Dynamic TP based on Risk/Reward ratio and Stop Loss distance
        sl_distance = abs(entry_price - sl_price)
        tp_price_diff = sl_distance * DYNAMIC_RR_RATIO
    else:
        # Calculate target price difference to achieve exactly FIXED_TP_USD (e.g. $5.20)
        tp_price_diff = FIXED_TP_USD / (lot_size * contract_size)
    
    if action == 'BUY':
        order_type = mt5.ORDER_TYPE_BUY_LIMIT if entry_price < current_ask else mt5.ORDER_TYPE_BUY_STOP
        tp_price = entry_price + tp_price_diff
        type_str = "LIMIT" if entry_price < current_ask else "STOP"
    elif action == 'SELL':
        order_type = mt5.ORDER_TYPE_SELL_LIMIT if entry_price > current_bid else mt5.ORDER_TYPE_SELL_STOP
        tp_price = entry_price - tp_price_diff
        type_str = "LIMIT" if entry_price > current_bid else "STOP"
    else:
        return False

    request = {
        "action": mt5.TRADE_ACTION_PENDING,
        "symbol": symbol,
        "volume": lot_size,
        "type": order_type,
        "price": entry_price,
        "sl": sl_price,
        "tp": tp_price,
        "deviation": 20,
        "magic": MAGIC_NUMBER,
        "comment": f"{strategy_name} Entry",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_RETURN,
    }
    
    if not SEND_SIGNALS_ONLY:
        result = mt5.order_send(request)
        
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            err_msg = f"Order failed, retcode={result.retcode}, error={mt5.last_error()}"
            print(err_msg)
            send_telegram_message(f"🤖 <b>[{BOT_NAME}]</b> ❌ <b>ORDER FAILED</b> ❌\n<b>Symbol:</b> {symbol}\n<b>Action:</b> {action}\n<b>Entry:</b> {entry_price}\n<b>Error:</b> {err_msg}")
            return False
    else:
        print("SEND_SIGNALS_ONLY is True. MT5 Execution skipped.")
        
    from datetime import datetime
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    header_msg = f"🚨 <b>NEW SIGNAL (NO EXECUTION) [{strategy_name}]</b> 🚨" if SEND_SIGNALS_ONLY else f"🚨 <b>NEW ORDER [{strategy_name}]</b> 🚨"
    
    order_msg = (
        f"🤖 <b>[{BOT_NAME}]</b> {header_msg}\n"
        f"<b>Time to Enter:</b> {current_time}\n"
        f"<b>Execution Type:</b> Pending Order ({action} {type_str})\n"
        f"<b>Symbol:</b> {symbol}\n"
        f"<b>Entry Price:</b> {entry_price}\n"
        f"<b>Stop Loss (SL):</b> {sl_price}\n"
        f"<b>Take Profit (TP):</b> {tp_price}\n"
        f"<b>Lot Size:</b> {lot_size}"
    )
    
    print(f"--- NEW SIGNAL ({BOT_NAME} - {strategy_name}) ---")
    print(f"Time to Enter: {current_time}")
    print(f"Execution Type: Pending Order ({action} {type_str})")
    print(f"Symbol: {symbol}")
    print(f"Entry Price: {entry_price}")
    print(f"Stop Loss (SL): {sl_price}")
    print(f"Take Profit (TP): {tp_price}")
    print(f"Lot Size: {lot_size}")
    print(f"-----------------")
    
    # Send Telegram notification
    send_telegram_message(order_msg)
    
    return True

def has_open_positions_or_orders(symbol=SYMBOL):
    """
    Checks if there are existing positions or pending orders for the symbol.
    Returns True if the limit defined in config (MAX_POSITIONS) is reached.
    """
    positions = mt5.positions_get(symbol=symbol)
    orders = mt5.orders_get(symbol=symbol)
    
    pos_count = len(positions) if positions is not None else 0
    ord_count = len(orders) if orders is not None else 0
    
    return (pos_count + ord_count) >= MAX_POSITIONS
