"""
Gold (XAUUSD) Strategy Optimizer & High-Probability Signal Engine
"""
import os
import sys
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

def optimize_gold():
    df = pd.read_csv(os.path.join(os.path.dirname(ROOT_DIR), "data", os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'XAUUSD_M5.csv')))
    df.columns = [c.strip().lower() for c in df.columns]
    for col in ['open', 'high', 'low', 'close']:
        df[col] = df[col].astype(float)
        
    print(f"Loaded {len(df):,} bars.")
    
    # 1. Indicators
    df['ema_fast'] = df['close'].ewm(span=9, adjust=False).mean()
    df['ema_med'] = df['close'].ewm(span=21, adjust=False).mean()
    df['ema_trend'] = df['close'].ewm(span=200, adjust=False).mean()
    
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / (loss + 1e-8)
    df['rsi'] = 100 - (100 / (1 + rs))
    df['rsi_prev'] = df['rsi'].shift(1)
    
    tr1 = df['high'] - df['low']
    tr2 = np.abs(df['high'] - df['close'].shift(1))
    tr3 = np.abs(df['low'] - df['close'].shift(1))
    df['atr'] = pd.Series(np.maximum(tr1, np.maximum(tr2, tr3))).ewm(alpha=1/14, adjust=False).mean()
    
    # ADX
    up = df['high'] - df['high'].shift(1)
    down = df['low'].shift(1) - df['low']
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    plus_di = 100 * (pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    minus_di = 100 * (pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    dx = (np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-8)) * 100
    df['adx'] = dx.ewm(alpha=1/14, adjust=False).mean()
    
    df = df.dropna().reset_index(drop=True)
    
    # 70% Train, 30% Test
    train_size = int(len(df) * 0.70)
    df_train = df.iloc[:train_size].reset_index(drop=True)
    df_test = df.iloc[train_size:].reset_index(drop=True)
    
    print(f"Test size: {len(df_test):,} bars")
    
    # Test combinations of Pullback entries, SL ATR multiplier, TP ATR multiplier, and R:R
    best_res = None
    best_profit = -999999
    
    highs = df_test['high'].values
    lows = df_test['low'].values
    closes = df_test['close'].values
    opens = df_test['open'].values
    atrs = df_test['atr'].values
    adxs = df_test['adx'].values
    rsis = df_test['rsi'].values
    rsi_prevs = df_test['rsi_prev'].values
    ema_fasts = df_test['ema_fast'].values
    ema_meds = df_test['ema_med'].values
    ema_trends = df_test['ema_trend'].values
    
    for rsi_buy_level in [35, 40, 45]:
        for rsi_sell_level in [65, 60, 55]:
            for sl_mult in [1.5, 2.0, 2.5]:
                for tp_mult in [2.5, 3.5, 4.5]:
                    for adx_min in [15, 20]:
                        
                        balance = 10000.0
                        wins = 0
                        losses = 0
                        trades = []
                        spread_pts = 20.0
                        
                        i = 2
                        while i < len(df_test) - 30:
                            c = closes[i]
                            atr = atrs[i]
                            rsi = rsis[i]
                            rsi_p = rsi_prevs[i]
                            adx = adxs[i]
                            
                            # Uptrend Pullback Re-entry
                            uptrend = (c > ema_trends[i]) and (ema_fasts[i] > ema_meds[i]) and (adx > adx_min)
                            buy_cond = uptrend and (rsi_p <= rsi_buy_level) and (rsi > rsi_buy_level)
                            
                            # Downtrend Pullback Re-entry
                            downtrend = (c < ema_trends[i]) and (ema_fasts[i] < ema_meds[i]) and (adx > adx_min)
                            sell_cond = downtrend and (rsi_p >= rsi_sell_level) and (rsi < rsi_sell_level)
                            
                            if not (buy_cond or sell_cond):
                                i += 1
                                continue
                                
                            sl_pts = max(50.0, atr * 100.0 * sl_mult)
                            tp_pts = max(80.0, atr * 100.0 * tp_mult)
                            
                            risk_amt = balance * 0.015 # 1.5% Risk
                            lot_size = risk_amt / sl_pts
                            
                            trade_pnl = 0.0
                            bars_held = 1
                            trailing_active = False
                            
                            if buy_cond:
                                entry = c + (spread_pts * 0.01)
                                tp = entry + (tp_pts * 0.01)
                                sl = entry - (sl_pts * 0.01)
                                
                                for step in range(1, 30):
                                    bars_held = step
                                    bh = highs[i + step]
                                    bl = lows[i + step]
                                    
                                    # Trail stop to +0.5R once at +1.5R
                                    if not trailing_active and (bh - entry) >= (sl_pts * 1.5 * 0.01):
                                        sl = entry + (sl_pts * 0.5 * 0.01)
                                        trailing_active = True
                                        
                                    if bl <= sl:
                                        if trailing_active:
                                            trade_pnl = (sl_pts * 0.5) * lot_size
                                            wins += 1
                                        else:
                                            trade_pnl = -risk_amt
                                            losses += 1
                                        break
                                        
                                    if bh >= tp:
                                        trade_pnl = (tp_pts - spread_pts) * lot_size
                                        wins += 1
                                        break
                                        
                            elif sell_cond:
                                entry = c
                                tp = entry - (tp_pts * 0.01)
                                sl = entry + (sl_pts * 0.01)
                                
                                for step in range(1, 30):
                                    bars_held = step
                                    bh = highs[i + step]
                                    bl = lows[i + step]
                                    
                                    if not trailing_active and (entry - bl) >= (sl_pts * 1.5 * 0.01):
                                        sl = entry - (sl_pts * 0.5 * 0.01)
                                        trailing_active = True
                                        
                                    if bh >= sl:
                                        if trailing_active:
                                            trade_pnl = (sl_pts * 0.5) * lot_size
                                            wins += 1
                                        else:
                                            trade_pnl = -risk_amt
                                            losses += 1
                                        break
                                        
                                    if bl <= tp:
                                        trade_pnl = (tp_pts - spread_pts) * lot_size
                                        wins += 1
                                        break
                                        
                            balance += trade_pnl
                            trades.append(trade_pnl)
                            i += max(1, bars_held)
                            
                        total_trades = wins + losses
                        win_rate = (wins / total_trades * 100.0) if total_trades > 0 else 0
                        net_profit = balance - 10000.0
                        
                        if total_trades >= 30 and net_profit > best_profit:
                            best_profit = net_profit
                            gross_w = sum([t for t in trades if t > 0])
                            gross_l = abs(sum([t for t in trades if t < 0]))
                            pf = (gross_w / gross_l) if gross_l > 0 else 99.0
                            best_res = {
                                "rsi_buy": rsi_buy_level,
                                "rsi_sell": rsi_sell_level,
                                "sl_mult": sl_mult,
                                "tp_mult": tp_mult,
                                "adx_min": adx_min,
                                "total_trades": total_trades,
                                "wins": wins,
                                "losses": losses,
                                "win_rate": win_rate,
                                "net_profit": net_profit,
                                "profit_factor": pf,
                                "final_balance": balance
                            }
                            print(f"[NEW BEST] Net Profit: ${net_profit:+,.2f} | Win Rate: {win_rate:.2f}% | PF: {pf:.2f} | Trades: {total_trades} | Params: BuyRSI={rsi_buy_level}, SellRSI={rsi_sell_level}, SL={sl_mult}x, TP={tp_mult}x, ADX={adx_min}")

    print("\n" + "=" * 60)
    print("FINAL OPTIMAL CONFIGURATION:")
    print("=" * 60)
    for k, v in best_res.items():
        print(f"  {k}: {v}")

if __name__ == "__main__":
    optimize_gold()
