import sys
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import MetaTrader5 as mt5
from datetime import datetime, timedelta
import pytz

# Import core logic from the EA
from fundednext_instant_scalper_ea import Config, Indicators, ProbabilityEngine, CandlestickPatterns, PositionSizer

def fetch_data(symbol, timeframe, count):
    print(f"Fetching {count} bars of {symbol} data for timeframe {timeframe}...")
    
    # Ensure symbol is visible in Market Watch
    if not mt5.symbol_select(symbol, True):
        print(f"Failed to select {symbol} in Market Watch.")
        
    # Use copy_rates_from_pos instead of copy_rates_range to bypass date parsing issues
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        error_code = mt5.last_error()
        print(f"Failed to fetch data for {symbol} on {timeframe}. Error code: {error_code}")
        print("Tip: Check if your broker uses a different symbol name (e.g., 'XAUUSDm' or 'GOLD').")
        print("Also, ensure you have the historical data downloaded for this timeframe by opening the chart in MT5 and scrolling back.")
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def run_backtest():
    if not mt5.initialize():
        print("initialize() failed, error code =", mt5.last_error())
        print("Please ensure MetaTrader 5 is running and logged in.")
        return

    cfg = Config()
    
    # Define backtest period (~2 years in bars)
    # 2 years = ~500 trading days. 
    # M1: 500 * 1440 = 720,000 bars
    # M5: 500 * 288 = 144,000 bars
    # M15: 500 * 96 = 48,000 bars
    
    print("Starting backtest data fetch (~2 years of bars)")
    
    df_1m = fetch_data(cfg.SYMBOL, mt5.TIMEFRAME_M1, 720000)
    df_5m = fetch_data(cfg.SYMBOL, mt5.TIMEFRAME_M5, 144000)
    df_15m = fetch_data(cfg.SYMBOL, mt5.TIMEFRAME_M15, 48000)
    
    if df_1m is None or df_5m is None or df_15m is None:
        mt5.shutdown()
        return
        
    print("Pre-calculating indicators on 5m timeframe...")
    df_5m['ema_fast'] = Indicators.ema(df_5m['close'], cfg.EMA_FAST)
    df_5m['ema_slow'] = Indicators.ema(df_5m['close'], cfg.EMA_SLOW)
    df_5m['atr'] = Indicators.atr(df_5m['high'], df_5m['low'], df_5m['close'], cfg.ATR_PERIOD)
    df_5m['atr_avg'] = df_5m['atr'].rolling(10).mean()
    
    print("Pre-calculating indicators on 15m timeframe...")
    df_15m['ema_fast'] = Indicators.ema(df_15m['close'], cfg.EMA_FAST)
    df_15m['ema_slow'] = Indicators.ema(df_15m['close'], cfg.EMA_SLOW)
    
    print("Pre-calculating indicators on 1m timeframe...")
    df_1m['rsi'] = Indicators.rsi(df_1m['close'], cfg.RSI_PERIOD)
    bb_upper, _, bb_lower = Indicators.bollinger_bands(df_1m['close'], cfg.BB_PERIOD, cfg.BB_DEV)
    df_1m['bb_upper'] = bb_upper
    df_1m['bb_lower'] = bb_lower
    df_1m['vol_avg'] = df_1m['tick_volume'].rolling(20).mean()
    
    # Retrieve symbol specifications needed for calculation
    symbol_info = mt5.symbol_info(cfg.SYMBOL)
    if symbol_info is None:
        print(f"Could not get symbol info for {cfg.SYMBOL}")
        mt5.shutdown()
        return
        
    point = symbol_info.point
    tick_value = symbol_info.trade_tick_value
    volume_min = symbol_info.volume_min
    volume_max = symbol_info.volume_max
    volume_step = symbol_info.volume_step
    
    mt5.shutdown()
    
    # We will iterate through 1m data, but we need 5m and 15m context
    # Merging 5m and 15m indicators to 1m dataframe using 'asof' merge
    print("Merging dataframes...")
    df_5m_reduced = df_5m[['ema_fast', 'ema_slow', 'atr', 'atr_avg']].add_suffix('_5m')
    df_15m_reduced = df_15m[['ema_fast', 'ema_slow']].add_suffix('_15m')
    
    # Reset index for merge_asof
    df_1m = df_1m.reset_index()
    df_5m_reduced = df_5m_reduced.reset_index()
    df_15m_reduced = df_15m_reduced.reset_index()
    
    df_merged = pd.merge_asof(df_1m, df_5m_reduced, on='time')
    df_merged = pd.merge_asof(df_merged, df_15m_reduced, on='time')
    
    df_merged.dropna(inplace=True)
    
    # Setup Backtester State
    balance = cfg.STARTING_BALANCE
    equity = cfg.STARTING_BALANCE
    highest_equity = equity
    
    position = None # None or dict
    
    # Daily Tracking
    current_day = None
    daily_trades = 0
    daily_loss = 0.0
    daily_pnl = 0.0
    
    # For plotting
    equity_curve = []
    balance_curve = []
    times = []

    # Trade outcome tracking (for win rate / stats)
    total_trades_closed = 0
    winning_trades = 0
    losing_trades = 0
    breakeven_trades = 0
    gross_profit = 0.0
    gross_loss = 0.0
    lot_sizes_used = []

    prob_engine = ProbabilityEngine(cfg)
    patterns = CandlestickPatterns()
    
    print(f"Starting simulation over {len(df_merged)} minutes...")
    
    # Simulation loop
    for i in range(2, len(df_merged)):
        row = df_merged.iloc[i]
        
        timestamp = row['time']
        day = timestamp.date()
        current_time = timestamp.time()
        
        # Reset daily counters
        if day != current_day:
            current_day = day
            daily_trades = 0
            daily_loss = 0.0
            daily_pnl = 0.0
            
        price_open = row['open']
        price_high = row['high']
        price_low = row['low']
        price_close = row['close']
        
        # Check open positions first to see if they hit SL or TP during this minute
        if position is not None:
            pos_type = position['type']
            pos_sl = position['sl']
            pos_tp = position['tp']
            pos_open = position['open_price']
            
            # Simple simulation: assume price goes to open -> low -> high -> close for BUY
            # To be safe, if low <= SL, we hit SL. If high >= TP, we hit TP.
            closed = False
            profit = 0
            
            pos_lot = position['lot_size']  # lot actually sized for this trade, not a static cfg value

            if pos_type == 'BUY':
                if price_low <= pos_sl:
                    profit = (pos_sl - pos_open) / point * tick_value * pos_lot
                    closed = True
                elif price_high >= pos_tp:
                    profit = (pos_tp - pos_open) / point * tick_value * pos_lot
                    closed = True
                else:
                    # Update equity
                    current_profit = (price_close - pos_open) / point * tick_value * pos_lot
                    equity = balance + current_profit
                    
                    dollars_per_point = pos_lot * tick_value if tick_value > 0 else 0
                    trail_step_price_move = (cfg.TRAILING_STEP_DOLLARS / dollars_per_point * point) if dollars_per_point > 0 else point

                    # Manage Breakeven & Trailing
                    if current_profit >= cfg.BREAKEVEN_PROFIT and pos_sl < pos_open:
                        position['sl'] = pos_open
                    if current_profit >= cfg.TRAILING_START:
                        new_sl = pos_open + trail_step_price_move
                        if new_sl > position['sl'] + point:
                            position['sl'] = new_sl
            else: # SELL
                if price_high >= pos_sl:
                    profit = (pos_open - pos_sl) / point * tick_value * pos_lot
                    closed = True
                elif price_low <= pos_tp:
                    profit = (pos_open - pos_tp) / point * tick_value * pos_lot
                    closed = True
                else:
                    current_profit = (pos_open - price_close) / point * tick_value * pos_lot
                    equity = balance + current_profit
                    
                    dollars_per_point = pos_lot * tick_value if tick_value > 0 else 0
                    trail_step_price_move = (cfg.TRAILING_STEP_DOLLARS / dollars_per_point * point) if dollars_per_point > 0 else point

                    if current_profit >= cfg.BREAKEVEN_PROFIT and pos_sl > pos_open:
                        position['sl'] = pos_open
                    if current_profit >= cfg.TRAILING_START:
                        new_sl = pos_open - trail_step_price_move
                        if new_sl < position['sl'] - point:
                            position['sl'] = new_sl
                            
            if closed:
                balance += profit
                equity = balance

                # Trade outcome stats
                total_trades_closed += 1
                lot_sizes_used.append(position['lot_size'])
                if profit > 0.0001:
                    winning_trades += 1
                    gross_profit += profit
                elif profit < -0.0001:
                    losing_trades += 1
                    gross_loss += abs(profit)
                else:
                    breakeven_trades += 1

                position = None
                
                daily_pnl += profit
                if profit < 0:
                    daily_loss += abs(profit)
        else:
            equity = balance
            
        highest_equity = max(highest_equity, equity)
        
        # Save state for plotting
        if i % 60 == 0: # Save once an hour to reduce plot size
            equity_curve.append(equity)
            balance_curve.append(balance)
            times.append(timestamp)
            
        # Check FundedNext rules
        max_allowed_equity = highest_equity * (1 - cfg.MAX_TRAILING_DD_PERCENT / 100)
        if equity <= max_allowed_equity:
            print(f"FUNDEDNEXT BREACH at {timestamp}! Equity {equity:.2f} <= {max_allowed_equity:.2f}")
            break
            
        buffer_equity = highest_equity * (1 - (cfg.MAX_TRAILING_DD_PERCENT - cfg.EA_DD_BUFFER) / 100)
        if equity <= buffer_equity:
            continue
            
        if daily_loss >= cfg.MAX_DAILY_LOSS:
            continue
            
        if daily_trades >= cfg.MAX_TRADES_PER_DAY:
            continue
            
        # Check sessions
        if cfg.USE_SESSION_FILTER:
            in_london = cfg.LONDON_START <= current_time <= cfg.LONDON_END
            in_ny = cfg.NY_START <= current_time <= cfg.NY_END
            if not (in_london or in_ny):
                continue
                
        # Look for Entry if no position
        if position is None:
            trend_5m = "UP" if row['ema_fast_5m'] > row['ema_slow_5m'] else "DOWN" if row['ema_fast_5m'] < row['ema_slow_5m'] else "NEUTRAL"
            trend_15m = "UP" if row['ema_fast_15m'] > row['ema_slow_15m'] else "DOWN" if row['ema_fast_15m'] < row['ema_slow_15m'] else "NEUTRAL"
            
            atr_val = row['atr_5m']
            atr_avg = row['atr_avg_5m']
            atr_expansion = atr_val > atr_avg * 1.2
            
            volume_spike = row['tick_volume'] > row['vol_avg'] * 1.3
            
            # BB Position
            bb_range = row['bb_upper'] - row['bb_lower']
            bb_pos = 2 * ((price_close - row['bb_lower']) / (bb_range + 1e-9)) - 1 if bb_range > 0 else 0
            
            # Since we iterate row by row, we can just slice the last 3 rows for candlestick patterns
            df_slice = df_merged.iloc[i-2:i+1]
            
            long_signal = False
            short_signal = False
            candle_score = 0
            
            if trend_5m == "UP":
                near_ema = abs(price_close - row['ema_slow_5m']) < atr_val * 0.5
                near_bb_lower = bb_pos < -0.3
                rsi_ok = cfg.RSI_LONG_MIN <= row['rsi'] <= cfg.RSI_LONG_MAX
                
                if (near_ema or near_bb_lower) and rsi_ok:
                    candle_score = patterns.detect_bullish_patterns(df_slice)
                    if candle_score >= 1:
                        long_signal = True
                        
            if trend_5m == "DOWN":
                near_ema = abs(price_close - row['ema_slow_5m']) < atr_val * 0.5
                near_bb_upper = bb_pos > 0.3
                rsi_ok = cfg.RSI_SHORT_MIN <= row['rsi'] <= cfg.RSI_SHORT_MAX
                
                if (near_ema or near_bb_upper) and rsi_ok:
                    candle_score = patterns.detect_bearish_patterns(df_slice)
                    if candle_score >= 1:
                        short_signal = True
                        
            if long_signal or short_signal:
                direction = "BUY" if long_signal else "SELL"
                score = prob_engine.calculate_score(
                    trend_5m=trend_5m, trend_15m=trend_15m, rsi_1m=row['rsi'], bb_position=bb_pos,
                    atr_expansion=atr_expansion, volume_spike=volume_spike, candle_score=candle_score, spread_ok=True
                )
                
                if score >= cfg.SCORE_MIN_TRADE:
                    tp_dollar = cfg.TP_HIGH if score >= cfg.SCORE_TP_HIGH else cfg.TP_LOW
                    sl_distance = max(min(atr_val * cfg.SL_ATR_MULTIPLIER, cfg.MAX_SL_DISTANCE), cfg.MIN_SL_DISTANCE)

                    # Size the lot from risk % of CURRENT equity and this trade's actual SL distance,
                    # mirroring the live EA instead of trading a fixed lot every time.
                    if cfg.USE_DYNAMIC_LOT_SIZE:
                        lot_size = PositionSizer.calculate_lot_size(
                            equity=equity,
                            risk_percent=cfg.RISK_PERCENT_PER_TRADE,
                            sl_distance=sl_distance,
                            point=point,
                            tick_value=tick_value,
                            volume_min=volume_min,
                            volume_max=volume_max,
                            volume_step=volume_step,
                            cfg_min_lot=cfg.MIN_LOT_SIZE,
                            cfg_max_lot=cfg.MAX_LOT_SIZE,
                            fallback_lot=cfg.LOT_SIZE
                        )
                    else:
                        lot_size = cfg.LOT_SIZE

                    dollars_per_point = lot_size * tick_value if tick_value > 0 else 0

                    if direction == "BUY":
                        sl = price_close - sl_distance
                        tp_points = tp_dollar / dollars_per_point if dollars_per_point > 0 else sl_distance * 2 / point
                        tp = price_close + tp_points * point
                    else:
                        sl = price_close + sl_distance
                        tp_points = tp_dollar / dollars_per_point if dollars_per_point > 0 else sl_distance * 2 / point
                        tp = price_close - tp_points * point
                        
                    position = {
                        'type': direction,
                        'open_price': price_close,
                        'sl': sl,
                        'tp': tp,
                        'lot_size': lot_size
                    }
                    daily_trades += 1
                    
    win_rate = (winning_trades / total_trades_closed * 100) if total_trades_closed > 0 else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else float('inf')
    avg_lot = (sum(lot_sizes_used) / len(lot_sizes_used)) if lot_sizes_used else 0.0
    net_pnl = balance - cfg.STARTING_BALANCE

    print("=" * 60)
    print(f"Simulation finished! Final Balance: ${balance:.2f} | Highest Equity: ${highest_equity:.2f}")
    print(f"Net P&L: ${net_pnl:.2f} ({net_pnl / cfg.STARTING_BALANCE * 100:.2f}% of starting balance)")
    print(f"Total Trades Closed: {total_trades_closed}")
    print(f"  Wins: {winning_trades} | Losses: {losing_trades} | Breakeven: {breakeven_trades}")
    print(f"  Win Rate: {win_rate:.2f}%")
    print(f"  Profit Factor: {profit_factor:.2f}" if profit_factor != float('inf') else "  Profit Factor: inf (no losing trades)")
    print(f"  Gross Profit: ${gross_profit:.2f} | Gross Loss: ${gross_loss:.2f}")
    print(f"  Average Lot Size Used: {avg_lot:.4f}")
    print("=" * 60)
    
    # Plotting
    plt.figure(figsize=(12, 6))
    plt.plot(times, balance_curve, label="Balance", color='blue', linewidth=2)
    plt.plot(times, equity_curve, label="Equity", color='orange', alpha=0.7)
    plt.title(f"FundedNext Scalper EA Backtest - {cfg.SYMBOL} (2 Years)")
    plt.xlabel("Date")
    plt.ylabel("Account Size ($)")
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    # Fill drawdown area
    plt.fill_between(times, balance_curve, equity_curve, where=(np.array(equity_curve) < np.array(balance_curve)), color='red', alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('backtest_results.png')
    print("Graph saved as 'backtest_results.png'")
    plt.show()

if __name__ == "__main__":
    run_backtest()
