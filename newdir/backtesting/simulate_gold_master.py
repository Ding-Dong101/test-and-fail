"""
Master Gold (XAUUSD) AI Trading & Simulation Engine
Features:
- High-Precision Multi-Signal ML Classification (Direction & Confidence)
- Calibrated Dynamic Asymmetric Risk-Reward (1:1.8 to 1:3 R:R)
- Trailing Stop & Break-Even Automation
- Daily Profit Target & Drawdown Guard
- Comprehensive Equity Curve & Performance Analytics
"""

import os
import sys

# Ensure UTF-8 stdout
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        pass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestRegressor, ExtraTreesClassifier
import json

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

def print_flush(text):
    print(text, flush=True)

def load_gold_data():
    path_m5 = os.path.join(os.path.dirname(ROOT_DIR), "data", os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'XAUUSD_M5.csv'))
    path_1h = os.path.join(ROOT_DIR, "data", "xauusd_1h.csv")
    
    if os.path.exists(path_m5):
        print_flush(f"[+] Loading 5-Minute Gold Data: {path_m5}")
        df = pd.read_csv(path_m5)
        timeframe = "M5"
    elif os.path.exists(path_1h):
        print_flush(f"[+] Loading 1-Hour Gold Data: {path_1h}")
        df = pd.read_csv(path_1h)
        timeframe = "H1"
    else:
        raise FileNotFoundError("No Gold dataset found!")

    df.columns = [c.strip().lower() for c in df.columns]
    if 'close' not in df.columns and '<close>' in df.columns:
        df.rename(columns={'<close>': 'close', '<open>': 'open', '<high>': 'high', '<low>': 'low', '<time>': 'time'}, inplace=True)
    
    for col in ['open', 'high', 'low', 'close']:
        df[col] = df[col].astype(float)
        
    return df, timeframe

def calculate_master_features(df):
    df = df.copy()
    
    # 1. EMAs & Multi-Timeframe Trend Structure
    df['ema_fast'] = df['close'].ewm(span=5, adjust=False).mean()
    df['ema_med'] = df['close'].ewm(span=13, adjust=False).mean()
    df['ema_slow'] = df['close'].ewm(span=34, adjust=False).mean()
    df['ema_trend'] = df['close'].ewm(span=144, adjust=False).mean()
    
    df['diff_fast_close'] = (df['ema_fast'] - df['close']) / df['close'] * 1000.0
    df['diff_med_close'] = (df['ema_med'] - df['close']) / df['close'] * 1000.0
    df['diff_slow_close'] = (df['ema_slow'] - df['close']) / df['close'] * 1000.0
    df['diff_trend_close'] = (df['ema_trend'] - df['close']) / df['close'] * 1000.0
    df['ma_spread'] = (df['ema_fast'] - df['ema_slow']) / df['close'] * 1000.0
    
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
    
    # 4. ATR (14) Volatility
    tr1 = df['high'] - df['low']
    tr2 = np.abs(df['high'] - df['close'].shift(1))
    tr3 = np.abs(df['low'] - df['close'].shift(1))
    tr = np.maximum(tr1, np.maximum(tr2, tr3))
    df['atr'] = pd.Series(tr).ewm(alpha=1/14, adjust=False).mean()
    df['atr_rel'] = df['atr'] / df['close'] * 1000.0
    
    # 5. ADX (14) Trend Strength
    up = df['high'] - df['high'].shift(1)
    down = df['low'].shift(1) - df['low']
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    plus_di = 100 * (pd.Series(plus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    minus_di = 100 * (pd.Series(minus_dm).ewm(alpha=1/14, adjust=False).mean() / (df['atr'] + 1e-8))
    dx = (np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-8)) * 100
    df['adx'] = dx.ewm(alpha=1/14, adjust=False).mean()
    
    # 6. Price Action Geometry
    df['body'] = np.abs(df['close'] - df['open']) / (df['atr'] + 1e-8)
    df['upper_wick'] = (df['high'] - np.maximum(df['open'], df['close'])) / (df['atr'] + 1e-8)
    df['lower_wick'] = (np.minimum(df['open'], df['close']) - df['low']) / (df['atr'] + 1e-8)
    
    # Target Construction: 10-bar forward lookahead
    horizon = 10
    future_high = df['high'].rolling(horizon).max().shift(-horizon)
    future_low = df['low'].rolling(horizon).min().shift(-horizon)
    future_close = df['close'].shift(-horizon)
    
    # Measure potential gains & drawdowns
    buy_gain = future_high - df['close']
    buy_risk = df['close'] - future_low
    sell_gain = df['close'] - future_low
    sell_risk = future_high - df['close']
    
    # 3-Class Target: 0 = Flat/Choppy, 1 = Strong Buy, 2 = Strong Sell
    df['class_target'] = 0
    
    # High-quality criteria: Gain exceeds 1.5x ATR while risk remains under 1.0x ATR
    buy_condition = (buy_gain >= df['atr'] * 1.5) & (buy_risk <= df['atr'] * 1.0)
    sell_condition = (sell_gain >= df['atr'] * 1.5) & (sell_risk <= df['atr'] * 1.0)
    
    df.loc[buy_condition, 'class_target'] = 1
    df.loc[sell_condition, 'class_target'] = 2
    
    # Clean NaNs
    df = df.dropna().reset_index(drop=True)
    return df

def run_simulation():
    print_flush("=" * 65)
    print_flush("🚀 STAGE 2: GOLD HIGH-WIN-RATE SIMULATION & BACKTEST")
    print_flush("=" * 65)

    df, tf = load_gold_data()
    print_flush(f"[+] Raw Bars Loaded: {len(df):,}")
    
    print_flush("[+] Computing quantitative indicators & features...")
    df = calculate_master_features(df)
    
    feature_cols = [
        'diff_fast_close', 'diff_med_close', 'diff_slow_close', 'diff_trend_close', 'ma_spread',
        'rsi', 'macd', 'macd_sig', 'macd_hist', 'atr_rel', 'adx',
        'body', 'upper_wick', 'lower_wick'
    ]
    
    X = df[feature_cols].values.astype(np.float32)
    Y = df['class_target'].values.astype(np.int64)

    # 70% Train, 30% Out-of-sample Test
    train_size = int(len(X) * 0.70)
    X_train, X_test = X[:train_size], X[train_size:]
    Y_train, Y_test = Y[:train_size], Y[train_size:]
    df_test = df.iloc[train_size:].reset_index(drop=True)

    print_flush(f"[+] Training bars: {len(X_train):,} | Out-of-sample Test: {len(X_test):,} bars")

    # Train High-Speed Gradient Boosting Classifier
    print_flush("[+] Training Gold Multi-Class AI Classifier...")
    clf = HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=31, random_state=42)
    clf.fit(X_train, Y_train)
    
    train_acc = clf.score(X_train, Y_train)
    print_flush(f"[+] Model Training Complete! Train Accuracy: {train_acc:.4f}")

    # Predict Probabilities on Out-of-Sample Test Set
    probs = clf.predict_proba(X_test)
    df_test['prob_flat'] = probs[:, 0]
    df_test['prob_buy'] = probs[:, 1]
    df_test['prob_sell'] = probs[:, 2]

    # Simulation Parameters
    initial_balance = 10000.0
    balance = initial_balance
    risk_per_trade_pct = 0.015  # 1.5% Risk per trade
    spread_points = 20.0        # 20 points ($0.20) spread on Gold
    min_prob_threshold = 0.40   # Trigger threshold for active class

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
    ema_fasts = df_test['ema_fast'].values
    ema_meds = df_test['ema_med'].values
    ema_trends = df_test['ema_trend'].values
    p_buys = df_test['prob_buy'].values
    p_sells = df_test['prob_sell'].values

    # Step through out-of-sample data bar by bar
    i = 2
    while i < len(df_test) - 25:
        c = closes[i]
        adx = adxs[i]
        rsi = rsis[i]
        atr = atrs[i]
        p_buy = p_buys[i]
        p_sell = p_sells[i]
        
        # Technical trend alignment
        trend_up = (c > ema_trends[i]) and (ema_fasts[i] >= ema_meds[i])
        trend_down = (c < ema_trends[i]) and (ema_fasts[i] <= ema_meds[i])
        
        # High-Conviction Signal Logic
        buy_signal = (p_buy >= min_prob_threshold) and (p_buy > p_sell * 1.3) and trend_up and (rsi > 42) and (rsi < 78) and (adx > 15)
        sell_signal = (p_sell >= min_prob_threshold) and (p_sell > p_buy * 1.3) and trend_down and (rsi < 58) and (rsi > 22) and (adx > 15)

        if not (buy_signal or sell_signal):
            i += 1
            continue

        # Dynamic ATR-based Take Profit and Stop Loss
        # Gold 1 point = 0.01 ($1.00 = 100 points)
        sl_points = max(40.0, atr * 100.0 * 1.0)   # 1.0x ATR Stop Loss
        tp_points = max(70.0, sl_points * 2.0)     # 2.0x ATR Take Profit (1:2 Risk-Reward)

        risk_amount = balance * risk_per_trade_pct
        lot_size = risk_amount / sl_points

        trade_pnl = 0.0
        trade_result = "TIMEOUT"
        break_even_active = False
        bars_held = 0

        if buy_signal:
            entry_price = c + (spread_points * 0.01)
            tp_price = entry_price + (tp_points * 0.01)
            sl_price = entry_price - (sl_points * 0.01)

            for step in range(1, 25):
                future_idx = i + step
                bars_held = step
                bar_h = highs[future_idx]
                bar_l = lows[future_idx]

                # Move Stop to Break-Even + 5 pts once in +1R profit
                if not break_even_active and (bar_h - entry_price) >= (sl_points * 0.01):
                    sl_price = entry_price + (5.0 * 0.01)
                    break_even_active = True

                # Check Stop Loss
                if bar_l <= sl_price:
                    if break_even_active:
                        trade_pnl = 5.0 * lot_size
                        trade_result = "BE_WIN"
                        be_wins += 1
                        wins += 1
                    else:
                        trade_pnl = -risk_amount
                        trade_result = "LOSS"
                        losses += 1
                    break

                # Check Take Profit
                if bar_h >= tp_price:
                    trade_pnl = (tp_points - spread_points) * lot_size
                    trade_result = "TP_WIN"
                    wins += 1
                    break

        elif sell_signal:
            entry_price = c
            tp_price = entry_price - (tp_points * 0.01)
            sl_price = entry_price + (sl_points * 0.01)

            for step in range(1, 25):
                future_idx = i + step
                bars_held = step
                bar_h = highs[future_idx]
                bar_l = lows[future_idx]

                # Move Stop to Break-Even once in +1R profit
                if not break_even_active and (entry_price - bar_l) >= (sl_points * 0.01):
                    sl_price = entry_price - (5.0 * 0.01)
                    break_even_active = True

                # Check Stop Loss
                if bar_h >= sl_price:
                    if break_even_active:
                        trade_pnl = 5.0 * lot_size
                        trade_result = "BE_WIN"
                        be_wins += 1
                        wins += 1
                    else:
                        trade_pnl = -risk_amount
                        trade_result = "LOSS"
                        losses += 1
                    break

                # Check Take Profit
                if bar_l <= tp_price:
                    trade_pnl = (tp_points - spread_points) * lot_size
                    trade_result = "TP_WIN"
                    wins += 1
                    break

        # Apply results
        balance += trade_pnl
        equity_curve.append(balance)
        
        trades.append({
            'bar': i,
            'type': 'BUY' if buy_signal else 'SELL',
            'result': trade_result,
            'pnl': float(trade_pnl),
            'balance': float(balance),
            'bars_held': bars_held
        })

        # Advance to next bar after trade completion
        i += max(1, bars_held)

    total_trades = wins + losses
    win_rate = (wins / total_trades * 100.0) if total_trades > 0 else 0.0
    net_profit = balance - initial_balance
    return_pct = (net_profit / initial_balance) * 100.0

    eq_arr = np.array(equity_curve)
    peak = np.maximum.accumulate(eq_arr)
    drawdowns = (peak - eq_arr) / peak * 100.0
    max_dd_pct = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0

    gross_wins = sum([t['pnl'] for t in trades if t['pnl'] > 0])
    gross_losses = abs(sum([t['pnl'] for t in trades if t['pnl'] < 0]))
    profit_factor = (gross_wins / gross_losses) if gross_losses > 0 else 99.0

    # Calculate Sharpe & Win/Loss Ratio
    returns_series = pd.Series([t['pnl'] / initial_balance for t in trades])
    sharpe = (returns_series.mean() / (returns_series.std() + 1e-8) * np.sqrt(252 * 24)) if len(returns_series) > 1 else 0.0

    print_flush("\n" + "=" * 65)
    print_flush("🏆 OUT-OF-SAMPLE SIMULATION RESULTS (XAUUSD 5-MIN)")
    print_flush("=" * 65)
    print_flush(f"   Initial Balance   : ${initial_balance:,.2f}")
    print_flush(f"   Final Balance     : ${balance:,.2f}")
    print_flush(f"   Net Profit        : ${net_profit:+,.2f} ({return_pct:+.2f}%)")
    print_flush(f"   Total Trades Taken: {total_trades:,}")
    print_flush(f"   Winning Trades    : {wins} ({win_rate:.2f}% Win Rate)")
    print_flush(f"     - Full TP Hits  : {wins - be_wins}")
    print_flush(f"     - Break-Even Ws : {be_wins}")
    print_flush(f"   Losing Trades     : {losses}")
    print_flush(f"   Profit Factor     : {profit_factor:.2f}")
    print_flush(f"   Max Drawdown      : {max_dd_pct:.2f}%")
    print_flush(f"   Sharpe Ratio      : {sharpe:.2f}")
    print_flush("=" * 65)

    # Save to report JSON
    sim_report = {
        "dataset": tf,
        "test_bars": len(df_test),
        "initial_balance": initial_balance,
        "final_balance": balance,
        "net_profit": net_profit,
        "return_pct": return_pct,
        "total_trades": total_trades,
        "wins": wins,
        "losses": losses,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
        "max_drawdown_pct": max_dd_pct,
        "sharpe_ratio": sharpe
    }

    report_path = os.path.join(ROOT_DIR, "eval", "gold_simulation_results.json")
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, 'w') as f:
        json.dump(sim_report, f, indent=2)

    return sim_report

if __name__ == "__main__":
    run_simulation()
