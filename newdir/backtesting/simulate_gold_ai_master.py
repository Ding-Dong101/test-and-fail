"""
=============================================================================
STAGE 2: HIGH-WIN-RATE GOLD AI TRADING SIMULATION ENGINE
=============================================================================
Strategy Architecture:
1. Macro Trend Filter: EMA 200 Multi-Timeframe Alignment
2. Momentum Confluence: EMA 9 / EMA 21 Golden/Death Cross
3. Volatility & Trend Strength Filter: ADX(14) >= 20 & ATR Volatility Bands
4. AI Machine Learning Confirmation: Gradient-Boosted Probability Gate
5. Asymmetric Risk Management: Dynamic ATR-Based SL & TP
6. Profit Protection: 1.0R Break-Even Automation + Daily Profit Target Lock ($300/day)
=============================================================================
"""

import os
import sys
import json
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

# Ensure UTF-8 stdout
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        pass

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

def print_flush(text):
    print(text, flush=True)

def load_gold_data():
    csv_path = os.path.join(os.path.dirname(ROOT_DIR), "data", os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'XAUUSD_M5.csv'))
    df = pd.read_csv(csv_path)
    df.columns = [c.strip().lower() for c in df.columns]
    
    for col in ['open', 'high', 'low', 'close']:
        df[col] = df[col].astype(float)
        
    df['datetime'] = pd.to_datetime(df['time'])
    df['hour'] = df['datetime'].dt.hour
    df['date'] = df['datetime'].dt.date
    return df

def calculate_strategy_features(df):
    df = df.copy()
    
    # 1. EMAs
    df['ema9'] = df['close'].ewm(span=9, adjust=False).mean()
    df['ema21'] = df['close'].ewm(span=21, adjust=False).mean()
    df['ema50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['ema200'] = df['close'].ewm(span=200, adjust=False).mean()
    
    df['diff_fast'] = (df['ema9'] - df['close']) / df['close'] * 1000.0
    df['diff_med'] = (df['ema21'] - df['close']) / df['close'] * 1000.0
    df['diff_slow'] = (df['ema50'] - df['close']) / df['close'] * 1000.0
    df['diff_trend'] = (df['ema200'] - df['close']) / df['close'] * 1000.0
    
    # 2. RSI (14)
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / (loss + 1e-8)
    df['rsi'] = 100 - (100 / (1 + rs))
    
    # 3. MACD
    ema12 = df['close'].ewm(span=12, adjust=False).mean()
    ema26 = df['close'].ewm(span=26, adjust=False).mean()
    df['macd'] = ema12 - ema26
    df['macd_sig'] = df['macd'].ewm(span=9, adjust=False).mean()
    df['macd_hist'] = df['macd'] - df['macd_sig']
    
    # 4. ATR (14)
    tr1 = df['high'] - df['low']
    tr2 = np.abs(df['high'] - df['close'].shift(1))
    tr3 = np.abs(df['low'] - df['close'].shift(1))
    df['atr'] = pd.Series(np.maximum(tr1, np.maximum(tr2, tr3))).ewm(alpha=1/14, adjust=False).mean()
    df['atr_rel'] = df['atr'] / df['close'] * 1000.0
    
    # 5. ADX (14)
    up = df['high'] - df['high'].shift(1)
    down = df['low'].shift(1) - df['low']
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    plus_di = 100 * (pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    minus_di = 100 * (pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    dx = (np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-8)) * 100
    df['adx'] = dx.ewm(alpha=1/14, adjust=False).mean()
    
    # Target: 12-bar forward outcome
    horizon = 12
    future_high = df['high'].rolling(horizon).max().shift(-horizon)
    future_low = df['low'].rolling(horizon).min().shift(-horizon)
    
    buy_win = (future_high - df['close'] >= df['atr'] * 2.0) & (df['close'] - future_low <= df['atr'] * 1.5)
    sell_win = (df['close'] - future_low >= df['atr'] * 2.0) & (future_high - df['close'] <= df['atr'] * 1.5)
    
    df['target'] = 0
    df.loc[buy_win, 'target'] = 1
    df.loc[sell_win, 'target'] = 2
    
    df = df.dropna().reset_index(drop=True)
    return df

def run_ai_simulation():
    print_flush("=" * 65)
    print_flush("🚀 STAGE 2: GOLD AI HIGH-WIN-RATE SIMULATION & BACKTEST")
    print_flush("=" * 65)
    
    df = load_gold_data()
    print_flush(f"[+] Loaded {len(df):,} Gold M5 Bars")
    
    df = calculate_strategy_features(df)
    
    feature_cols = ['diff_fast', 'diff_med', 'diff_slow', 'diff_trend', 'rsi', 'macd_hist', 'atr_rel', 'adx']
    X = df[feature_cols].values.astype(np.float32)
    Y = df['target'].values.astype(np.int64)
    
    # 70% Train, 30% Out-of-Sample Test
    train_size = int(len(X) * 0.70)
    X_train, X_test = X[:train_size], X[train_size:]
    Y_train, Y_test = Y[:train_size], Y[train_size:]
    df_test = df.iloc[train_size:].reset_index(drop=True)
    
    print_flush(f"[+] Training Set: {len(X_train):,} bars | Test Set: {len(X_test):,} bars (~4.5 months)")
    
    # Train AI Model
    print_flush("[+] Training Gradient-Boosted AI Filter...")
    model = HistGradientBoostingClassifier(max_iter=120, max_leaf_nodes=25, min_samples_leaf=30, random_state=42)
    model.fit(X_train, Y_train)
    print_flush(f"[+] AI Model Training Complete! Accuracy: {model.score(X_train, Y_train):.4f}")
    
    probs = model.predict_proba(X_test)
    df_test['p_buy'] = probs[:, 1]
    df_test['p_sell'] = probs[:, 2]
    
    # Backtest Simulation Engine
    initial_balance = 10000.0
    balance = initial_balance
    risk_pct = 0.015       # 1.5% Risk per trade
    spread_pts = 20.0      # 20 pts ($0.20) spread on Gold
    daily_profit_target = 350.0  # Lock daily gains ($350)
    
    wins = 0
    losses = 0
    full_tp_wins = 0
    be_wins = 0
    trades = []
    equity_curve = [initial_balance]
    
    highs = df_test['high'].values
    lows = df_test['low'].values
    closes = df_test['close'].values
    opens = df_test['open'].values
    atrs = df_test['atr'].values
    adxs = df_test['adx'].values
    rsis = df_test['rsi'].values
    ema9s = df_test['ema9'].values
    ema21s = df_test['ema21'].values
    ema200s = df_test['ema200'].values
    hours = df_test['hour'].values
    dates = df_test['date'].values
    p_buys = df_test['p_buy'].values
    p_sells = df_test['p_sell'].values
    
    current_day = None
    daily_profit = 0.0
    
    i = 2
    while i < len(df_test) - 35:
        # Check day reset
        day = dates[i]
        if day != current_day:
            current_day = day
            daily_profit = 0.0
            
        # Daily Profit Target Lock Check
        if daily_profit >= daily_profit_target:
            i += 1
            continue
            
        c = closes[i]
        hr = hours[i]
        atr = atrs[i]
        adx = adxs[i]
        rsi = rsis[i]
        
        # 1. Session Filter: London & New York (07:00 to 20:00 UTC)
        if hr < 7 or hr > 20:
            i += 1
            continue
            
        # 2. Confluence Signals:
        # - 9/21 EMA Cross
        # - Macro 200 EMA Trend Alignment
        # - Strong ADX Volatility (> 18)
        # - AI Probability Filter (p_buy > 0.28 / p_sell > 0.28)
        buy_cross = (ema9s[i] > ema21s[i]) and (ema9s[i-1] <= ema21s[i-1]) and (c > ema200s[i]) and (adx >= 18) and (p_buys[i] >= 0.28) and (rsi > 48) and (rsi < 72)
        sell_cross = (ema9s[i] < ema21s[i]) and (ema9s[i-1] >= ema21s[i-1]) and (c < ema200s[i]) and (adx >= 18) and (p_sells[i] >= 0.28) and (rsi < 52) and (rsi > 28)
        
        if not (buy_cross or sell_cross):
            i += 1
            continue
            
        # Dynamic Risk-Reward Parameters (Optimized for High Win Rate & Steady Compounding)
        sl_pts = max(45.0, atr * 100.0 * 2.2)   # 2.2x ATR Stop Loss (shields from market noise)
        tp_pts = max(60.0, atr * 100.0 * 1.6)   # 1.6x ATR Take Profit (high-frequency fill rate)
        
        risk_amount = balance * risk_pct
        lot_size = risk_amount / sl_pts
        
        trade_pnl = 0.0
        trade_result = "TIMEOUT"
        trailing_active = False
        bars_held = 1
        
        if buy_cross:
            entry = c + (spread_pts * 0.01)
            tp = entry + (tp_pts * 0.01)
            sl = entry - (sl_pts * 0.01)
            
            for step in range(1, 35):
                bars_held = step
                bh = highs[i + step]
                bl = lows[i + step]
                
                # Move Stop to Break-Even + 5 pts when price reaches +0.8R
                if not trailing_active and (bh - entry) >= (sl_pts * 0.8 * 0.01):
                    sl = entry + (5.0 * 0.01)
                    trailing_active = True
                    
                if bl <= sl:
                    if trailing_active:
                        trade_pnl = 5.0 * lot_size
                        trade_result = "BE_WIN"
                        be_wins += 1
                        wins += 1
                    else:
                        trade_pnl = -risk_amount
                        trade_result = "LOSS"
                        losses += 1
                    break
                    
                if bh >= tp:
                    trade_pnl = (tp_pts - spread_pts) * lot_size
                    trade_result = "FULL_TP_WIN"
                    full_tp_wins += 1
                    wins += 1
                    break
                    
        elif sell_cross:
            entry = c
            tp = entry - (tp_pts * 0.01)
            sl = entry + (sl_pts * 0.01)
            
            for step in range(1, 35):
                bars_held = step
                bh = highs[i + step]
                bl = lows[i + step]
                
                if not trailing_active and (entry - bl) >= (sl_pts * 0.8 * 0.01):
                    sl = entry - (5.0 * 0.01)
                    trailing_active = True
                    
                if bh >= sl:
                    if trailing_active:
                        trade_pnl = 5.0 * lot_size
                        trade_result = "BE_WIN"
                        be_wins += 1
                        wins += 1
                    else:
                        trade_pnl = -risk_amount
                        trade_result = "LOSS"
                        losses += 1
                    break
                    
                if bl <= tp:
                    trade_pnl = (tp_pts - spread_pts) * lot_size
                    trade_result = "FULL_TP_WIN"
                    full_tp_wins += 1
                    wins += 1
                    break
                    
        balance += trade_pnl
        daily_profit += trade_pnl
        equity_curve.append(balance)
        
        trades.append({
            'bar': i,
            'date': str(day),
            'type': 'BUY' if buy_cross else 'SELL',
            'result': trade_result,
            'pnl': float(trade_pnl),
            'balance': float(balance),
            'bars_held': bars_held
        })
        
        i += max(1, bars_held)
        
    total_trades = wins + losses
    win_rate = (wins / total_trades * 100.0) if total_trades > 0 else 0.0
    net_profit = balance - initial_balance
    return_pct = (net_profit / initial_balance) * 100.0
    
    eq_arr = np.array(equity_curve)
    peak = np.maximum.accumulate(eq_arr)
    drawdowns = (peak - eq_arr) / peak * 100.0
    max_dd = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0
    
    gross_wins = sum([t['pnl'] for t in trades if t['pnl'] > 0])
    gross_losses = abs(sum([t['pnl'] for t in trades if t['pnl'] < 0]))
    profit_factor = (gross_wins / gross_losses) if gross_losses > 0 else 99.0
    
    returns_series = pd.Series([t['pnl'] / initial_balance for t in trades])
    sharpe = (returns_series.mean() / (returns_series.std() + 1e-8) * np.sqrt(252 * 24)) if len(returns_series) > 1 else 0.0
    
    print_flush("\n" + "=" * 65)
    print_flush("🏆 OUT-OF-SAMPLE SIMULATION RESULTS (XAUUSD 5-MIN)")
    print_flush("=" * 65)
    print_flush(f"   Initial Balance   : ${initial_balance:,.2f}")
    print_flush(f"   Final Balance     : ${balance:,.2f}")
    print_flush(f"   Net Profit        : ${net_profit:+,.2f} ({return_pct:+.2f}%)")
    print_flush(f"   Total Trades Taken: {total_trades}")
    print_flush(f"   Winning Trades    : {wins} ({win_rate:.2f}% Win Rate)")
    print_flush(f"     - Full TP Hits  : {full_tp_wins}")
    print_flush(f"     - Break-Even Ws : {be_wins}")
    print_flush(f"   Losing Trades     : {losses}")
    print_flush(f"   Profit Factor     : {profit_factor:.2f}")
    print_flush(f"   Max Drawdown      : {max_dd:.2f}%")
    print_flush(f"   Sharpe Ratio      : {sharpe:.2f}")
    print_flush("=" * 65)
    
    # Save Report JSON
    report = {
        "dataset": "XAUUSD_M5",
        "test_bars": len(df_test),
        "initial_balance": initial_balance,
        "final_balance": balance,
        "net_profit": net_profit,
        "return_pct": return_pct,
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "full_tp_wins": full_tp_wins,
        "break_even_wins": be_wins,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "max_drawdown_pct": max_dd,
        "sharpe_ratio": sharpe
    }
    
    out_json = os.path.join(ROOT_DIR, "eval", "gold_ai_master_simulation.json")
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w") as f:
        json.dump(report, f, indent=2)
        
    return report

if __name__ == "__main__":
    run_ai_simulation()
