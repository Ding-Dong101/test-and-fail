import MetaTrader5 as mt5
import time
from config import SYMBOL, STRATEGIES
from risk_management import check_risk_limit
from strategy import analyze_ict_setup
from execution import execute_market_order, has_open_positions_or_orders

def main():
    print("Starting ICT MT5 Bot (Dual-Strategy Engine: Scalp & Swing)...")
    print("Strict Risk Floor: $5.0")
    
    if not mt5.initialize():
        print("initialize() failed, error code =", mt5.last_error())
        return
        
    print("Successfully connected to MetaTrader 5.")

    last_account_info_time = 0

    try:
        while True:
            # 1. Risk Management Check
            if not check_risk_limit():
                break # Stop the bot if max loss reached
                
            # 2. Display Account Info Every 15 Mins
            current_time = time.time()
            if current_time - last_account_info_time >= 900: # 900 seconds = 15 minutes
                account_info = mt5.account_info()
                if account_info:
                    print(f"📊 [{time.strftime('%H:%M:%S')}] 💼 Account Status | 💰 Balance: ${account_info.balance:.2f} | 📈 Equity: ${account_info.equity:.2f} | 🔓 Free Margin: ${account_info.margin_free:.2f} ✨")
                last_account_info_time = current_time
                
            # Note: We are no longer blocking new trades if positions are open.
            # The bot will continuously look for setups and entry.
                
                        # Prevent overtrading: Check MAX_POSITIONS
            if has_open_positions_or_orders(SYMBOL):
                # Don't place new trades if we already have 3 open
                time.sleep(10)
                continue
                
            # 3. Strategy Evaluation (Multi-Timeframe ICT)
            for strategy in STRATEGIES:
                action, entry_price, sl_price = analyze_ict_setup(
                    SYMBOL, strategy['trend'], strategy['setup'], strategy['entry']
                )
                
                # 4. Execution
                if action:
                    print(f"[{strategy['name']}] Setup found! Bias: {action}. FVG Entry: {entry_price}, SL: {sl_price}")
                    execute_market_order(action, entry_price, sl_price, strategy_name=strategy['name'])
                
            # Sleep until next check (active scanning every 10 seconds)
            time.sleep(10)
            
    except KeyboardInterrupt:
        print("Bot stopped by user.")
    finally:
        mt5.shutdown()
        print("Disconnected from MetaTrader 5.")

if __name__ == "__main__":
    main()
