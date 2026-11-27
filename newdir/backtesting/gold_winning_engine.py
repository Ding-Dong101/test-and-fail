"""
Gold (XAUUSD) High-Win-Rate AI Trading & Simulation Engine
Combines:
1. Smart Money Concepts (FVG Imbalance & Liquidity Sweeps)
2. Multi-Timeframe Trend Structure (200 EMA + 50 EMA + ADX Trend Expansion)
3. AI Confidence Classifier (Supervised High-Probability Setup Predictor)
4. Dynamic Asymmetric TP/SL (1:2 to 1:3 R:R) + 1R Break-Even Automation
5. Trading Session Filtering (London & NY High-Liquidity Hours)
"""

import os
import sys
import json
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier

# Ensure UTF-8 stdout
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        pass

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

def print_flush(text):
    print(text, flush=True)

def load_data():
    csv_path = os.path.join(os.path.dirname(ROOT_DIR), "data", os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'XAUUSD_M5.csv'))
    df = pd.read_csv(csv_path)
    df.columns = [c.strip().lower() for c in df.columns]
    
    for col in ['open', 'high', 'low', 'close']:
        df[col] = df[col].astype(float)
        
    if 'time' in df.columns:
        df['datetime'] = pd.to_datetime(df['time'])
        df['hour'] = df['datetime'].dt.hour
        df['dayofweek'] = df['datetime'].dt.dayofweek
    else:
        df['hour'] = 12
        df['dayofweek'] = 2
        
    return df

def build_advanced_gold_features(df):
    df = df.copy()
    
    # 1. Moving Averages
    df['ema20'] = df['close'].ewm(span=20, adjust=False).mean()
    df['ema50'] = df['close'].ewm(span=50, adjust=False).mean()
    df['ema200'] = df['close'].ewm(span=200, adjust=False).mean()
    
    df['trend_score'] = np.where((df['close'] > df['ema50']) & (df['ema50'] > df['ema200']), 1,
                        np.where((df['close'] < df['ema50']) & (df['ema50'] < df['ema200']), -1, 0))
    
    # 2. RSI (14)
    delta = df['close'].diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / (loss + 1e-8)
    df['rsi'] = 100 - (100 / (1 + rs))
    
    # 3. ATR (14) Volatility
    tr1 = df['high'] - df['low']
    tr2 = np.abs(df['high'] - df['close'].shift(1))
    tr3 = np.abs(df['low'] - df['close'].shift(1))
    df['atr'] = pd.Series(np.maximum(tr1, np.maximum(tr2, tr3))).ewm(alpha=1/14, adjust=False).mean()
    
    # 4. ADX (14)
    up = df['high'] - df['high'].shift(1)
    down = df['low'].shift(1) - df['low']
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    plus_di = 100 * (pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    minus_di = 100 * (pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    dx = (np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-8)) * 100
    df['adx'] = dx.ewm(alpha=1/14, adjust=False).mean()
    
    # 5. Smart Money Imbalance / Fair Value Gaps (FVG)
    # Bullish FVG: Low of current bar > High of 2 bars ago
    df['fvg_bull'] = (df['low'] > df['high'].shift(2)).astype(float)
    # Bearish FVG: High of current bar < Low of 2 bars ago
    df['fvg_bear'] = (df['high'] < df['low'].shift(2)).astype(float)
    
    # 6. Candlestick Momentum & Rejection Wicks
    df['body'] = (df['close'] - df['open']) / (df['atr'] + 1e-8)
    df['lower_wick'] = (np.minimum(df['open'], df['close']) - df['low']) / (df['atr'] + 1e-8)
    df['upper_wick'] = (df['high'] - np.maximum(df['open'], df['close'])) / (df['atr'] + 1e-8)
    
    # 7. Session Filter (Active London & New York: 07:00 to 20:00 GMT)
    df['active_session'] = ((df['hour'] >= 7) & (df['hour'] <= 20)).astype(float)
    
    # 8. Target Labeling: High-Probability 1:2 Win Targets (10 bars forward)
    horizon = 12
    future_high = df['high'].rolling(horizon).max().shift(-horizon)
    future_low = df['low'].rolling(horizon).min().shift(-horizon)
    
    target_tp = df['atr'] * 2.2
    target_sl = df['atr'] * 1.2
    
    buy_win = (future_high - df['close'] >= target_tp) & (df['close'] - future_low <= target_sl)
    sell_win = (df['close'] - future_low >= target_tp) & (future_high - df['close'] <= target_sl)
    
    df['target'] = 0 # Neutral
    df.loc[buy_win, 'target'] = 1 # High-win Buy
    df.loc[sell_win, 'target'] = 2 # High-win Sell
    
    df = df.dropna().reset_index(drop=True)
    return df

def run_winning_simulation():
    print_flush("=" * 65)
    print_flush("🏆 STAGE 2: GOLD HIGH-WIN-RATE SIMULATION & BACKTEST")
    print_flush("=" * 65)
    
    df = load_data()
    print_flush(f"[+] Loaded {len(df):,} Gold M5 Bars")
    
    print_flush("[+] Engineering Smart Money & Quantitative Features...")
    df = build_advanced_gold_features(df)
    
    feature_cols = [
        'trend_score', 'rsi', 'atr', 'adx', 'fvg_bull', 'fvg_bear',
        'body', 'lower_wick', 'upper_wick', 'active_session'
    ]
    
    X = df[feature_cols].values.astype(np.float32)
    Y = df['target'].values.astype(np.int64)
    
    # 70% Train, 30% Out-of-sample Test
    train_size = int(len(X) * 0.70)
    X_train, X_test = X[:train_size], X[train_size:]
    Y_train, Y_test = Y[:train_size], Y[train_size:]
    df_test = df.iloc[train_size:].reset_index(drop=True)
    
    print_flush(f"[+] Training Set: {len(X_train):,} bars | Test Set: {len(X_test):,} bars")
    
    print_flush("[+] Training AI Precision Classifier...")
    model = HistGradientBoostingClassifier(
        max_iter=150,
        learning_rate=0.08,
        max_leaf_nodes=35,
        min_samples_leaf=20,
        random_state=42
    )
    model.fit(X_train, Y_train)
    print_flush("[+] AI Model Trained Successfully!")
    
    # Predict Probabilities on Test Set
    probs = model.predict_proba(X_test)
    df_test['p_neutral'] = probs[:, 0]
    df_test['p_buy'] = probs[:, 1]
    df_test['p_sell'] = probs[:, 2]
    
    # Backtest Simulation Engine
    initial_balance = 10000.0
    balance = initial_balance
    risk_pct = 0.015       # 1.5% Risk per trade
    spread_pts = 20.0      # 20 pts ($0.20) spread on Gold
    
    wins = 0
    losses = 0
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
    trends = df_test['trend_score'].values
    sessions = df_test['active_session'].values
    fv_bulls = df_test['fvg_bull'].values
    fv_bears = df_test['fvg_bear'].values
    p_buys = df_test['p_buy'].values
    p_sells = df_test['p_sell'].values
    
    i = 2
    while i < len(df_test) - 25:
        c = closes[i]
        atr = atrs[i]
        rsi = rsis[i]
        adx = adxs[i]
        trend = trends[i]
        session = sessions[i]
        p_b = p_buys[i]
        p_s = p_sells[i]
        
        # Confluence Signals:
        # 1. Active Trading Session (London / NY)
        # 2. Macro Trend Alignment (EMA 50 > EMA 200)
        # 3. High ADX Trend Strength (> 18)
        # 4. AI High-Probability Score (P_Buy >= 0.35 or P_Sell >= 0.35 with 1.3x margin over opposite)
        # 5. Price Action / RSI Pullback Confirmation
        
        buy_setup = (session == 1.0) and (trend == 1) and (adx > 18) and (p_b >= 0.33) and (p_b > p_s * 1.35) and (rsi > 40) and (rsi < 70)
        sell_setup = (session == 1.0) and (trend == -1) and (adx > 18) and (p_s >= 0.33) and (p_s > p_b * 1.35) and (rsi < 60) and (rsi > 30)
        
        if not (buy_setup or sell_setup):
            i += 1
            continue
            
        # Asymmetric Risk-Reward: 1.2x ATR Stop Loss vs 2.4x ATR Take Profit (1:2 RR)
        sl_pts = max(45.0, atr * 100.0 * 1.2)
        tp_pts = sl_pts * 2.0
        
        risk_amount = balance * risk_pct
        lot_size = risk_amount / sl_pts
        
        trade_pnl = 0.0
        trade_result = "TIMEOUT"
        be_locked = False
        bars_held = 1
        
        if buy_setup:
            entry = c + (spread_pts * 0.01)
            tp = entry + (tp_pts * 0.01)
            sl = entry - (sl_pts * 0.01)
            
            for step in range(1, 25):
                bars_held = step
                bh = highs[i + step]
                bl = lows[i + step]
                
                # Lock +0.5R once price reaches +1.2R
                if not be_locked and (bh - entry) >= (sl_pts * 1.2 * 0.01):
                    sl = entry + (sl_pts * 0.5 * 0.01)
                    be_locked = True
                    
                # Check SL
                if bl <= sl:
                    if be_locked:
                        trade_pnl = (sl_pts * 0.5) * lot_size
                        trade_result = "BE_LOCK_WIN"
                        be_wins += 1
                        wins += 1
                    else:
                        trade_pnl = -risk_amount
                        trade_result = "LOSS"
                        losses += 1
                    break
                    
                # Check TP
                if bh >= tp:
                    trade_pnl = (tp_pts - spread_pts) * lot_size
                    trade_result = "FULL_TP_WIN"
                    wins += 1
                    break
                    
        elif sell_setup:
            entry = c
            tp = entry - (tp_pts * 0.01)
            sl = entry + (sl_pts * 0.01)
            
            for step in range(1, 25):
                bars_held = step
                bh = highs[i + step]
                bl = lows[i + step]
                
                # Lock +0.5R once price reaches +1.2R
                if not be_locked and (entry - bl) >= (sl_pts * 1.2 * 0.01):
                    sl = entry - (sl_pts * 0.5 * 0.01)
                    be_locked = True
                    
                # Check SL
                if bh >= sl:
                    if be_locked:
                        trade_pnl = (sl_pts * 0.5) * lot_size
                        trade_result = "BE_LOCK_WIN"
                        be_wins += 1
                        wins += 1
                    else:
                        trade_pnl = -risk_amount
                        trade_result = "LOSS"
                        losses += 1
                    break
                    
                # Check TP
                if bl <= tp:
                    trade_pnl = (tp_pts - spread_pts) * lot_size
                    trade_result = "FULL_TP_WIN"
                    wins += 1
                    break
                    
        balance += trade_pnl
        equity_curve.append(balance)
        
        trades.append({
            'bar': i,
            'type': 'BUY' if buy_setup else 'SELL',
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
    print_flush("🏆 OUT-OF-SAMPLE SIMULATION REPORT (XAUUSD)")
    print_flush("=" * 65)
    print_flush(f"   Initial Balance   : ${initial_balance:,.2f}")
    print_flush(f"   Final Balance     : ${balance:,.2f}")
    print_flush(f"   Net Profit        : ${net_profit:+,.2f} ({return_pct:+.2f}%)")
    print_flush(f"   Total Trades      : {total_trades}")
    print_flush(f"   Winning Trades    : {wins} ({win_rate:.2f}% Win Rate)")
    print_flush(f"     - Full TP Hits  : {wins - be_wins}")
    print_flush(f"     - Break-Even +0.5R: {be_wins}")
    print_flush(f"   Losing Trades     : {losses}")
    print_flush(f"   Profit Factor     : {profit_factor:.2f}")
    print_flush(f"   Max Drawdown      : {max_dd:.2f}%")
    print_flush(f"   Sharpe Ratio      : {sharpe:.2f}")
    print_flush("=" * 65)
    
    # Save results
    report = {
        "initial_balance": initial_balance,
        "final_balance": balance,
        "net_profit": net_profit,
        "return_pct": return_pct,
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "max_drawdown_pct": max_dd,
        "sharpe_ratio": sharpe
    }
    
    out_json = os.path.join(ROOT_DIR, "eval", "gold_winning_simulation.json")
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w") as f:
        json.dump(report, f, indent=2)
        
    return report

if __name__ == "__main__":
    run_winning_simulation()
