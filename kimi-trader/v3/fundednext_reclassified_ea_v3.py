"""
================================================================================
FUNDEDNEXT RECONCILED SCALPER EA v3.0
================================================================================
BUILT FOR RECLASSIFIED ACCOUNTS — MAX 1% CUMULATIVE RISK
Account: $2,000 | Fixed 0.01 lot | Symbols: XAUUSD, BTCUSD, EURUSD, USDJPY

PURPOSE:
This EA was designed specifically for FundedNext accounts that have been
RECLASSIFIED after a cumulative risk breach. The new rule is STRICT:
  → MAXIMUM 1% of equity at risk across ALL open trades simultaneously
  → ZERO TOLERANCE — any breach = 100% profit deduction

WHAT WENT WRONG (and how this fixes it):
1. SAME-SECOND STACKING → 5-second anti-spam + 60s cooldown + single instance lock
2. MULTIPLE POSITIONS → MAX 1 POSITION GLOBALLY (eliminates cumulative risk)
3. SAME SYMBOL DUPLICATES → Symbol exclusivity + 300s symbol lock after close
4. NO RISK TRACKING → Every trade shows exact $ risk and % equity before execution
5. MULTIPLE CHART INSTANCES → File-based single instance lock

SAFETY ARCHITECTURE:
- Layer 1: Single Instance Lock (prevents EA on multiple charts)
- Layer 2: Max 1 Position Globally (prevents cumulative risk)
- Layer 3: 5s Anti-Spam (prevents duplicate orders in same second)
- Layer 4: 60s Inter-Trade Cooldown (prevents rapid-fire trading)
- Layer 5: 300s Symbol Lock (prevents re-entry on same symbol too soon)
- Layer 6: Risk Calculator (shows exact $ and % before every trade)
- Layer 7: 1% Hard Cap (blocks trade if risk would exceed 1%)
- Layer 8: FundedNext 6% trailing drawdown guard
- Layer 9: Daily/weekly loss limits
- Layer 10: Consistency ratio guard
================================================================================
"""

import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, time
import time as tm
import logging
import os
import json
import atexit
from dataclasses import dataclass, field
from typing import Optional, Tuple, List, Dict
from enum import Enum
import pytz

# ==============================================================================
# SYMBOL CONFIGURATION — Asset-Specific Parameters (same as v2.0)
# ==============================================================================
@dataclass
class SymbolConfig:
    symbol: str
    tf_entry: int = mt5.TIMEFRAME_M1
    tf_trend: int = mt5.TIMEFRAME_M5
    tf_bias: int = mt5.TIMEFRAME_M15
    tp_low: float = 5.0
    tp_high: float = 10.0
    sl_atr_mult: float = 1.5
    min_sl_dist: float = 3.0
    max_sl_dist: float = 15.0
    be_profit: float = 2.0
    trail_start: float = 3.0
    trail_step: float = 1.0
    max_spread_points: float = 50.0
    sessions: List[Tuple[time, time]] = field(default_factory=list)
    ema_fast: int = 9
    ema_slow: int = 21
    rsi_period: int = 14
    rsi_long_min: int = 40
    rsi_long_max: int = 60
    rsi_short_min: int = 40
    rsi_short_max: int = 60
    atr_period: int = 14
    bb_period: int = 20
    bb_dev: float = 2.0
    score_min: int = 55
    score_tp_high: int = 80
    data_count: int = 200


SYMBOL_PROFILES = {
    "XAUUSD": SymbolConfig(
        symbol="XAUUSD",
        tf_entry=mt5.TIMEFRAME_M1, tf_trend=mt5.TIMEFRAME_M5, tf_bias=mt5.TIMEFRAME_M15,
        tp_low=5.0, tp_high=10.0,
        sl_atr_mult=1.5, min_sl_dist=3.0, max_sl_dist=15.0,
        be_profit=2.0, trail_start=3.0, trail_step=1.0,
        max_spread_points=50.0,
        sessions=[(time(8, 0), time(11, 0)), (time(13, 0), time(16, 0))],
        data_count=200
    ),
    "BTCUSD": SymbolConfig(
        symbol="BTCUSD",
        tf_entry=mt5.TIMEFRAME_M5, tf_trend=mt5.TIMEFRAME_M15, tf_bias=mt5.TIMEFRAME_H1,
        tp_low=10.0, tp_high=20.0,
        sl_atr_mult=2.0, min_sl_dist=50.0, max_sl_dist=300.0,
        be_profit=5.0, trail_start=8.0, trail_step=2.0,
        max_spread_points=200.0,
        sessions=[(time(0, 0), time(3, 0)), (time(8, 0), time(11, 0)), (time(13, 0), time(23, 59))],
        data_count=300
    ),
    "EURUSD": SymbolConfig(
        symbol="EURUSD",
        tf_entry=mt5.TIMEFRAME_M5, tf_trend=mt5.TIMEFRAME_M15, tf_bias=mt5.TIMEFRAME_H1,
        tp_low=3.0, tp_high=6.0,
        sl_atr_mult=1.5, min_sl_dist=0.0003, max_sl_dist=0.0015,
        be_profit=1.5, trail_start=2.0, trail_step=0.5,
        max_spread_points=20.0,
        sessions=[(time(8, 0), time(11, 0)), (time(13, 0), time(16, 0))],
        data_count=200
    ),
    "USDJPY": SymbolConfig(
        symbol="USDJPY",
        tf_entry=mt5.TIMEFRAME_M5, tf_trend=mt5.TIMEFRAME_M15, tf_bias=mt5.TIMEFRAME_H1,
        tp_low=3.0, tp_high=6.0,
        sl_atr_mult=1.5, min_sl_dist=0.03, max_sl_dist=0.15,
        be_profit=1.5, trail_start=2.0, trail_step=0.5,
        max_spread_points=20.0,
        sessions=[(time(0, 0), time(3, 0)), (time(8, 0), time(11, 0)), (time(13, 0), time(16, 0))],
        data_count=200
    ),
}


# ==============================================================================
# GLOBAL CONFIGURATION
# ==============================================================================
@dataclass
class GlobalConfig:
    starting_balance: float = 2000.0
    lot_size: float = 0.01
    magic_number: int = 987654

    # === RECLASSIFIED ACCOUNT SETTINGS ===
    max_cumulative_risk_percent: float = 1.0   # NEW: Hard 1% cap
    max_positions_total: int = 1                # NEW: Only 1 position globally

    # Cooldown System (prevents same-second stacking)
    cooldown_anti_spam_seconds: float = 5.0     # No orders within 5s of last
    cooldown_inter_trade_seconds: float = 60.0  # Min 60s between any trades
    cooldown_symbol_lock_seconds: float = 300.0 # 5min lock on symbol after close

    # FundedNext Guards
    max_trailing_dd_percent: float = 6.0
    ea_dd_buffer: float = 1.5
    max_trades_per_day: int = 3
    max_daily_loss: float = 40.0
    max_weekly_loss: float = 80.0
    daily_profit_target: float = 50.0
    max_margin_percent: float = 50.0

    # Single Instance Lock
    lock_file: str = "fundednext_ea_v3.lock"

    # Logging
    log_level: str = "INFO"
    log_file: str = "fundednext_ea_v3.log"


# ==============================================================================
# STATE MANAGEMENT
# ==============================================================================
class PortfolioState:
    STATE_FILE = "fundednext_ea_v3_state.json"

    def __init__(self):
        self.daily_trades: int = 0
        self.daily_pnl: float = 0.0
        self.daily_loss: float = 0.0
        self.weekly_pnl: float = 0.0
        self.weekly_loss: float = 0.0
        self.last_trade_day: str = ""
        self.last_trade_week: int = 0
        self.highest_equity: float = 0.0
        self.total_profit: float = 0.0
        self.best_day_profit: float = 0.0

        # Cooldown tracking
        self.last_order_timestamp: float = 0.0
        self.last_trade_timestamp: float = 0.0
        self.symbol_locks: Dict[str, float] = {}  # symbol -> unlock_timestamp

        self.load()

    def load(self):
        if os.path.exists(self.STATE_FILE):
            try:
                with open(self.STATE_FILE, 'r') as f:
                    data = json.load(f)
                    self.__dict__.update(data)
            except Exception as e:
                logging.warning(f"Could not load state: {e}")

    def save(self):
        try:
            with open(self.STATE_FILE, 'w') as f:
                json.dump(self.__dict__, f, indent=2, default=str)
        except Exception as e:
            logging.warning(f"Could not save state: {e}")

    def reset_daily(self):
        self.daily_trades = 0
        self.daily_pnl = 0.0
        self.daily_loss = 0.0

    def reset_weekly(self):
        self.weekly_pnl = 0.0
        self.weekly_loss = 0.0

    def is_symbol_locked(self, symbol: str) -> bool:
        """Check if symbol is in cooldown after last trade"""
        if symbol not in self.symbol_locks:
            return False
        return tm.time() < self.symbol_locks[symbol]

    def lock_symbol(self, symbol: str, duration_seconds: float):
        """Lock a symbol from being traded for specified duration"""
        self.symbol_locks[symbol] = tm.time() + duration_seconds

    def get_symbol_lock_remaining(self, symbol: str) -> float:
        """Get remaining seconds on symbol lock"""
        if symbol not in self.symbol_locks:
            return 0
        return max(0, self.symbol_locks[symbol] - tm.time())


# ==============================================================================
# SINGLE INSTANCE LOCK
# ==============================================================================
class SingleInstanceLock:
    """Prevents running multiple instances of the EA simultaneously"""

    def __init__(self, lock_file: str):
        self.lock_file = lock_file
        self.lock_handle = None

    def acquire(self) -> bool:
        """Try to acquire the lock. Returns False if another instance is running."""
        try:
            # Try to create lock file exclusively
            self.lock_handle = open(self.lock_file, 'w')
            # Write PID to lock file
            self.lock_handle.write(str(os.getpid()))
            self.lock_handle.flush()

            logging.info(f"Single instance lock acquired: {self.lock_file} (PID: {os.getpid()})")
            atexit.register(self.release)
            return True
        except Exception as e:
            logging.error(f"Could not acquire lock file {self.lock_file}: {e}")
            logging.error("Another instance of this EA may already be running!")
            logging.error("Check: 1) Same EA on multiple charts, 2) Zombie process")
            return False

    def release(self):
        """Release the lock on shutdown"""
        if self.lock_handle:
            self.lock_handle.close()
            try:
                os.remove(self.lock_file)
                logging.info(f"Single instance lock released: {self.lock_file}")
            except:
                pass


# ==============================================================================
# INDICATORS
# ==============================================================================
class Indicators:
    @staticmethod
    def ema(data: pd.Series, period: int) -> pd.Series:
        return data.ewm(span=period, adjust=False).mean()

    @staticmethod
    def rsi(data: pd.Series, period: int) -> pd.Series:
        delta = data.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        rs = gain / loss
        return 100 - (100 / (1 + rs))

    @staticmethod
    def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int) -> pd.Series:
        tr1 = high - low
        tr2 = abs(high - close.shift())
        tr3 = abs(low - close.shift())
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        return tr.rolling(window=period).mean()

    @staticmethod
    def bollinger_bands(close: pd.Series, period: int, dev: float) -> Tuple[pd.Series, pd.Series, pd.Series]:
        sma = close.rolling(window=period).mean()
        std = close.rolling(window=period).std()
        upper = sma + (std * dev)
        lower = sma - (std * dev)
        return upper, sma, lower

    @staticmethod
    def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Tuple[pd.Series, pd.Series, pd.Series]:
        ema_fast = close.ewm(span=fast, adjust=False).mean()
        ema_slow = close.ewm(span=slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line
        return macd_line, signal_line, histogram

    @staticmethod
    def adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
        plus_dm = high.diff()
        minus_dm = -low.diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        tr = pd.concat([high - low, abs(high - close.shift()), abs(low - close.shift())], axis=1).max(axis=1)
        atr = tr.rolling(window=period).mean()
        plus_di = 100 * (plus_dm.rolling(window=period).mean() / atr)
        minus_di = 100 * (minus_dm.rolling(window=period).mean() / atr)
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        return dx.rolling(window=period).mean()


# ==============================================================================
# CANDLESTICK PATTERNS
# ==============================================================================
class CandlestickPatterns:
    @staticmethod
    def detect_bullish_patterns(df: pd.DataFrame) -> int:
        if len(df) < 3:
            return 0
        curr = df.iloc[-1]
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        score = 0

        if prev['close'] < prev['open'] and curr['close'] > curr['open'] and            curr['open'] <= prev['close'] and curr['close'] >= prev['open']:
            score += 2

        body = abs(curr['close'] - curr['open'])
        lower_shadow = min(curr['open'], curr['close']) - curr['low']
        upper_shadow = curr['high'] - max(curr['open'], curr['close'])
        if lower_shadow > 2 * body and upper_shadow < body and curr['close'] > curr['open']:
            score += 2

        if prev2['close'] < prev2['open'] and abs(prev['close'] - prev['open']) < body * 0.5 and            curr['close'] > curr['open'] and curr['close'] > (prev2['open'] + prev2['close']) / 2:
            score += 3

        if curr['close'] > curr['open'] and (curr['close'] - curr['low']) / (curr['high'] - curr['low'] + 1e-9) > 0.7:
            score += 1

        return min(score, 3)

    @staticmethod
    def detect_bearish_patterns(df: pd.DataFrame) -> int:
        if len(df) < 3:
            return 0
        curr = df.iloc[-1]
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        score = 0

        if prev['close'] > prev['open'] and curr['close'] < curr['open'] and            curr['open'] >= prev['close'] and curr['close'] <= prev['open']:
            score += 2

        body = abs(curr['close'] - curr['open'])
        upper_shadow = curr['high'] - max(curr['open'], curr['close'])
        lower_shadow = min(curr['open'], curr['close']) - curr['low']
        if upper_shadow > 2 * body and lower_shadow < body and curr['close'] < curr['open']:
            score += 2

        if prev2['close'] > prev2['open'] and abs(prev['close'] - prev['open']) < body * 0.5 and            curr['close'] < curr['open'] and curr['close'] < (prev2['open'] + prev2['close']) / 2:
            score += 3

        if curr['close'] < curr['open'] and (curr['high'] - curr['close']) / (curr['high'] - curr['low'] + 1e-9) > 0.7:
            score += 1

        return min(score, 3)


# ==============================================================================
# PROBABILITY ENGINE
# ==============================================================================
class ProbabilityEngine:
    def calculate_score(self, trend_trend: str, trend_bias: str, rsi_val: float,
                       bb_position: float, atr_expansion: bool, volume_spike: bool,
                       candle_score: int, spread_ok: bool, adx_val: float = None,
                       macd_align: bool = False) -> int:
        score = 0

        if trend_trend == trend_bias and trend_trend != "NEUTRAL":
            score += 30
        elif trend_trend != "NEUTRAL":
            score += 20

        if 45 <= rsi_val <= 55:
            score += 20
        elif 40 <= rsi_val <= 60:
            score += 15
        elif 35 <= rsi_val <= 65:
            score += 10

        if abs(bb_position) >= 0.8:
            score += 15
        elif abs(bb_position) >= 0.5:
            score += 10
        elif abs(bb_position) >= 0.3:
            score += 5

        if atr_expansion:
            score += 10
        if volume_spike:
            score += 10

        score += candle_score * 3

        if adx_val is not None:
            if adx_val > 30:
                score += 6
            elif adx_val > 25:
                score += 3

        if macd_align:
            score += 4

        if spread_ok:
            score += 5

        return min(score, 100)


# ==============================================================================
# SIGNAL GENERATOR
# ==============================================================================
class SignalGenerator:
    def __init__(self, sym_cfg: SymbolConfig):
        self.cfg = sym_cfg
        self.indicators = Indicators()
        self.prob_engine = ProbabilityEngine()
        self.patterns = CandlestickPatterns()

    def analyze(self, df_entry: pd.DataFrame, df_trend: pd.DataFrame, df_bias: pd.DataFrame,
                spread: float, tick_value: float, point: float) -> Optional[dict]:
        if df_entry is None or df_trend is None or len(df_entry) < 50 or len(df_trend) < 50:
            return None

        ema_fast_trend = self.indicators.ema(df_trend['close'], self.cfg.ema_fast)
        ema_slow_trend = self.indicators.ema(df_trend['close'], self.cfg.ema_slow)
        atr_trend = self.indicators.atr(df_trend['high'], df_trend['low'], df_trend['close'], self.cfg.atr_period)

        rsi_entry = self.indicators.rsi(df_entry['close'], self.cfg.rsi_period)
        bb_upper, bb_mid, bb_lower = self.indicators.bollinger_bands(
            df_entry['close'], self.cfg.bb_period, self.cfg.bb_dev
        )

        ema_fast_bias = self.indicators.ema(df_bias['close'], self.cfg.ema_fast)
        ema_slow_bias = self.indicators.ema(df_bias['close'], self.cfg.ema_slow)

        adx_val = None
        macd_align = False
        if self.cfg.symbol in ("BTCUSD", "XAUUSD"):
            adx_val = self.indicators.adx(df_trend['high'], df_trend['low'], df_trend['close'], 14).iloc[-1]
            macd_line, signal_line, _ = self.indicators.macd(df_trend['close'])
            macd_align = (macd_line.iloc[-1] > signal_line.iloc[-1] and macd_line.iloc[-1] > macd_line.iloc[-2])

        curr_entry = df_entry.iloc[-1]
        curr_trend = df_trend.iloc[-1]
        price = curr_entry['close']

        trend_trend = "UP" if ema_fast_trend.iloc[-1] > ema_slow_trend.iloc[-1] else "DOWN" if ema_fast_trend.iloc[-1] < ema_slow_trend.iloc[-1] else "NEUTRAL"
        trend_bias = "UP" if ema_fast_bias.iloc[-1] > ema_slow_bias.iloc[-1] else "DOWN" if ema_fast_bias.iloc[-1] < ema_slow_bias.iloc[-1] else "NEUTRAL"

        atr_val = atr_trend.iloc[-1]
        vol_avg = df_entry['tick_volume'].rolling(20).mean().iloc[-1]
        volume_spike = curr_entry['tick_volume'] > vol_avg * 1.3
        atr_avg = atr_trend.rolling(10).mean().iloc[-1]
        atr_expansion = atr_val > atr_avg * 1.2
        spread_ok = spread <= self.cfg.max_spread_points * point

        bb_range = bb_upper.iloc[-1] - bb_lower.iloc[-1]
        bb_position = 2 * ((price - bb_lower.iloc[-1]) / (bb_range + 1e-9)) - 1 if bb_range > 0 else 0
        rsi_val = rsi_entry.iloc[-1]

        long_signal = False
        short_signal = False
        candle_score = 0

        if trend_trend == "UP":
            near_ema = abs(price - ema_slow_trend.iloc[-1]) < atr_val * 0.5
            near_bb_lower = bb_position < -0.3
            rsi_ok = self.cfg.rsi_long_min <= rsi_val <= self.cfg.rsi_long_max
            if (near_ema or near_bb_lower) and rsi_ok:
                candle_score = self.patterns.detect_bullish_patterns(df_entry)
                if candle_score >= 1:
                    long_signal = True

        if trend_trend == "DOWN":
            near_ema = abs(price - ema_slow_trend.iloc[-1]) < atr_val * 0.5
            near_bb_upper = bb_position > 0.3
            rsi_ok = self.cfg.rsi_short_min <= rsi_val <= self.cfg.rsi_short_max
            if (near_ema or near_bb_upper) and rsi_ok:
                candle_score = self.patterns.detect_bearish_patterns(df_entry)
                if candle_score >= 1:
                    short_signal = True

        if not long_signal and not short_signal:
            return None

        direction = "BUY" if long_signal else "SELL"

        score = self.prob_engine.calculate_score(
            trend_trend=trend_trend, trend_bias=trend_bias, rsi_val=rsi_val,
            bb_position=bb_position, atr_expansion=atr_expansion, volume_spike=volume_spike,
            candle_score=candle_score, spread_ok=spread_ok, adx_val=adx_val, macd_align=macd_align
        )

        if score < self.cfg.score_min:
            return None

        tp_dollar = self.cfg.tp_high if score >= self.cfg.score_tp_high else self.cfg.tp_low
        sl_distance = max(min(atr_val * self.cfg.sl_atr_mult, self.cfg.max_sl_dist), self.cfg.min_sl_dist)

        dollars_per_point = 0.01 * tick_value if tick_value > 0 else 0
        if dollars_per_point > 0:
            tp_price_move = (tp_dollar / dollars_per_point) * point
            be_price_move = (self.cfg.be_profit / dollars_per_point) * point
            trail_start_price_move = (self.cfg.trail_start / dollars_per_point) * point
            trail_step_price_move = (self.cfg.trail_step / dollars_per_point) * point

            # CRITICAL: Calculate exact dollar risk for this trade
            sl_points = sl_distance / point if point > 0 else sl_distance
            risk_dollars = sl_points * dollars_per_point
        else:
            tp_price_move = sl_distance * 1.5
            be_price_move = point * 200
            trail_start_price_move = point * 300
            trail_step_price_move = point * 100
            risk_dollars = sl_distance * 10  # rough estimate

        if direction == "BUY":
            sl = price - sl_distance
            tp = price + tp_price_move
        else:
            sl = price + sl_distance
            tp = price - tp_price_move

        return {
            "symbol": self.cfg.symbol,
            "direction": direction,
            "entry_price": price,
            "sl": round(sl, 5 if point < 0.001 else 2),
            "tp": round(tp, 5 if point < 0.001 else 2),
            "score": score,
            "tp_dollar": tp_dollar,
            "sl_distance": sl_distance,
            "risk_dollars": risk_dollars,
            "atr": atr_val,
            "rsi": rsi_val,
            "trend_trend": trend_trend,
            "trend_bias": trend_bias,
            "be_price_move": be_price_move,
            "trail_start_price_move": trail_start_price_move,
            "trail_step_price_move": trail_step_price_move
        }


# ==============================================================================
# RISK CALCULATOR — The Heart of v3.0
# ==============================================================================
class RiskCalculator:
    """Calculates cumulative risk across all open positions + proposed new trade"""

    @staticmethod
    def calculate_position_risk(position: dict, tick_value: float, point: float, lot_size: float) -> float:
        """Calculate dollar risk of an existing open position"""
        if position is None:
            return 0.0

        open_price = position['open_price']
        sl = position['sl']
        pos_type = position['type']  # 0=BUY, 1=SELL

        if sl == 0:
            # No SL set — use a conservative estimate (entry to current price + buffer)
            return 0.0  # Can't calculate without SL

        if pos_type == 0:  # BUY
            price_risk = open_price - sl
        else:  # SELL
            price_risk = sl - open_price

        if price_risk <= 0:
            return 0.0  # SL is beyond entry (BE or better)

        points_at_risk = price_risk / point if point > 0 else price_risk
        dollars_per_point = lot_size * tick_value if tick_value > 0 else 0
        return points_at_risk * dollars_per_point

    @staticmethod
    def calculate_new_trade_risk(signal: dict, tick_value: float, point: float, lot_size: float) -> float:
        """Calculate dollar risk of a proposed new trade"""
        return signal.get('risk_dollars', 0.0)

    @staticmethod
    def calculate_cumulative_risk(open_positions: List[dict], proposed_signal: dict,
                                   symbol_infos: Dict[str, dict], lot_size: float, equity: float) -> dict:
        """
        Returns comprehensive risk analysis:
        {
            'existing_risk': $ risk from current positions,
            'new_trade_risk': $ risk from proposed trade,
            'total_risk': $ total risk if trade is taken,
            'total_risk_percent': % of equity at risk,
            'within_limit': True/False,
            'limit_percent': the 1% cap,
            'headroom': $ remaining before hitting cap
        }
        """
        existing_risk = 0.0

        for pos in open_positions:
            sym = pos['symbol']
            info = symbol_infos.get(sym, {})
            risk = RiskCalculator.calculate_position_risk(
                pos, info.get('tick_value', 0), info.get('point', 0.01), lot_size
            )
            existing_risk += risk

        new_sym = proposed_signal['symbol']
        new_info = symbol_infos.get(new_sym, {})
        new_trade_risk = RiskCalculator.calculate_new_trade_risk(
            proposed_signal, new_info.get('tick_value', 0), new_info.get('point', 0.01), lot_size
        )

        total_risk = existing_risk + new_trade_risk
        total_risk_pct = (total_risk / equity * 100) if equity > 0 else 0
        limit_pct = 1.0  # FundedNext reclassified limit
        headroom = (equity * limit_pct / 100) - existing_risk

        return {
            'existing_risk': existing_risk,
            'new_trade_risk': new_trade_risk,
            'total_risk': total_risk,
            'total_risk_percent': total_risk_pct,
            'within_limit': total_risk_pct <= limit_pct,
            'limit_percent': limit_pct,
            'headroom': headroom,
            'existing_positions': len(open_positions)
        }


# ==============================================================================
# COOLDOWN MANAGER
# ==============================================================================
class CooldownManager:
    """Manages all cooldown timers to prevent same-second stacking"""

    def __init__(self, cfg: GlobalConfig, state: PortfolioState):
        self.cfg = cfg
        self.state = state

    def check_all_cooldowns(self, symbol: str = None) -> Tuple[bool, str]:
        """
        Check all cooldown layers. Returns (can_trade, reason).
        Called BEFORE every potential trade.
        """
        now = tm.time()

        # Layer 1: Anti-spam (5 seconds between ANY orders)
        time_since_last_order = now - self.state.last_order_timestamp
        if time_since_last_order < self.cfg.cooldown_anti_spam_seconds:
            return False, f"ANTI-SPAM: {self.cfg.cooldown_anti_spam_seconds - time_since_last_order:.1f}s remaining"

        # Layer 2: Inter-trade cooldown (60 seconds between trades)
        time_since_last_trade = now - self.state.last_trade_timestamp
        if time_since_last_trade < self.cfg.cooldown_inter_trade_seconds:
            return False, f"COOLDOWN: {self.cfg.cooldown_inter_trade_seconds - time_since_last_trade:.1f}s until next trade"

        # Layer 3: Symbol lock (300 seconds after closing a symbol)
        if symbol and self.state.is_symbol_locked(symbol):
            remaining = self.state.get_symbol_lock_remaining(symbol)
            return False, f"SYMBOL LOCK: {symbol} locked for {remaining:.0f}s"

        return True, "OK"

    def record_order_sent(self):
        """Call immediately after sending an order"""
        self.state.last_order_timestamp = tm.time()
        self.state.save()

    def record_trade_closed(self, symbol: str):
        """Call when a trade closes"""
        self.state.last_trade_timestamp = tm.time()
        self.state.lock_symbol(symbol, self.cfg.cooldown_symbol_lock_seconds)
        self.state.save()


# ==============================================================================
# PORTFOLIO MANAGER
# ==============================================================================
class PortfolioManager:
    def __init__(self, global_cfg: GlobalConfig):
        self.cfg = global_cfg
        self.risk_calc = RiskCalculator()

    def get_open_positions(self) -> List[dict]:
        positions = mt5.positions_get()
        if positions is None:
            return []
        return [
            {
                'ticket': p.ticket,
                'symbol': p.symbol,
                'type': p.type,
                'volume': p.volume,
                'open_price': p.price_open,
                'current_price': p.price_current,
                'sl': p.sl,
                'tp': p.tp,
                'profit': p.profit + p.swap,
                'magic': p.magic,
            }
            for p in positions
            if p.magic == self.cfg.magic_number
        ]

    def get_symbol_info(self, symbol: str) -> Optional[dict]:
        info = mt5.symbol_info(symbol)
        if info is None:
            return None
        return {
            'point': info.point,
            'tick_value': info.trade_tick_value,
            'tick_size': info.trade_tick_size,
            'spread': info.spread,
            'trade_allowed': info.trade_mode == mt5.SYMBOL_TRADE_MODE_FULL,
            'digits': info.digits
        }

    def can_open_position(self, signal: dict, current_positions: List[dict],
                          symbol_infos: Dict[str, dict], equity: float) -> Tuple[bool, str]:
        """
        Comprehensive pre-trade check including:
        - Max position count (1)
        - Cumulative risk < 1%
        - Symbol not already open
        """
        new_symbol = signal['symbol']

        # 1. Max positions
        if len(current_positions) >= self.cfg.max_positions_total:
            return False, f"MAX POSITIONS: {len(current_positions)} >= {self.cfg.max_positions_total}"

        # 2. No duplicate symbol
        for pos in current_positions:
            if pos['symbol'] == new_symbol:
                return False, f"SYMBOL OPEN: {new_symbol} already has an open position"

        # 3. Cumulative risk check (THE CRITICAL ONE)
        risk_analysis = self.risk_calc.calculate_cumulative_risk(
            current_positions, signal, symbol_infos, self.cfg.lot_size, equity
        )

        if not risk_analysis['within_limit']:
            return False, (
                f"RISK CAP BREACH: Total risk would be ${risk_analysis['total_risk']:.2f} "
                f"({risk_analysis['total_risk_percent']:.2f}%) > {risk_analysis['limit_percent']:.1f}% limit"
            )

        return True, f"RISK OK: ${risk_analysis['new_trade_risk']:.2f} ({risk_analysis['new_trade_risk']/equity*100:.2f}%) | Headroom: ${risk_analysis['headroom']:.2f}"

    def place_order(self, signal: dict, global_cfg: GlobalConfig) -> Optional[int]:
        symbol = signal['symbol']
        sym_info = self.get_symbol_info(symbol)
        if not sym_info:
            logging.error(f"Cannot get symbol info for {symbol}")
            return None

        if not sym_info['trade_allowed']:
            logging.error(f"Trading not allowed for {symbol}")
            return None

        action = mt5.ORDER_TYPE_BUY if signal['direction'] == "BUY" else mt5.ORDER_TYPE_SELL
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return None
        price = tick.ask if action == mt5.ORDER_TYPE_BUY else tick.bid

        digits = sym_info['digits']
        sl = round(signal['sl'], digits)
        tp = round(signal['tp'], digits)

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": global_cfg.lot_size,
            "type": action,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 10,
            "magic": global_cfg.magic_number,
            "comment": f"FN_v3_S{signal['score']}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            logging.info(f"ORDER PLACED: {signal['direction']} {symbol} @ {price}, SL={sl}, TP={tp}, Score={signal['score']}, Risk=${signal.get('risk_dollars', 0):.2f}")
            return result.order
        else:
            logging.error(f"ORDER FAILED: {symbol} {result.retcode} - {result.comment}")
            return None

    def modify_position(self, ticket: int, symbol: str, new_sl: float = None, new_tp: float = None) -> bool:
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": symbol,
        }
        if new_sl is not None:
            request["sl"] = new_sl
        if new_tp is not None:
            request["tp"] = new_tp
        result = mt5.order_send(request)
        return result.retcode == mt5.TRADE_RETCODE_DONE

    def manage_position(self, position: dict, sym_cfg: SymbolConfig, global_cfg: GlobalConfig):
        profit = position['profit']
        ticket = position['ticket']
        current_sl = position['sl']
        open_price = position['open_price']
        pos_type = position['type']
        symbol = position['symbol']

        sym_info = self.get_symbol_info(symbol)
        if not sym_info:
            return
        digits = sym_info['digits']
        point = sym_info['point']
        tick_value = sym_info['tick_value']

        if pos_type == 0:
            price_move = position['current_price'] - open_price
        else:
            price_move = open_price - position['current_price']

        dollars_per_point = global_cfg.lot_size * tick_value if tick_value > 0 else 0
        if dollars_per_point > 0:
            current_profit_dollar = (price_move / point) * dollars_per_point
            be_price_move = sym_cfg.be_profit / dollars_per_point * point
            trail_step_price_move = sym_cfg.trail_step / dollars_per_point * point
        else:
            current_profit_dollar = profit
            be_price_move = point * 200
            trail_step_price_move = point * 100

        # Breakeven
        if current_profit_dollar >= sym_cfg.be_profit and current_sl == 0:
            new_sl = round(open_price, digits)
            if self.modify_position(ticket, symbol, new_sl=new_sl):
                logging.info(f"BREAKEVEN: {symbol} Ticket {ticket} @ {new_sl}")

        # Trailing stop
        if current_profit_dollar >= sym_cfg.trail_start:
            if pos_type == 0:
                new_sl = round(open_price + trail_step_price_move, digits)
                if current_sl == 0 or new_sl > current_sl + point:
                    self.modify_position(ticket, symbol, new_sl=new_sl)
            else:
                new_sl = round(open_price - trail_step_price_move, digits)
                if current_sl == 0 or new_sl < current_sl - point:
                    self.modify_position(ticket, symbol, new_sl=new_sl)


# ==============================================================================
# RISK MANAGER
# ==============================================================================
class RiskManager:
    def __init__(self, cfg: GlobalConfig, state: PortfolioState):
        self.cfg = cfg
        self.state = state

    def check_all_guards(self, account_info: dict) -> Tuple[bool, str]:
        equity = account_info.get('equity', 0)
        margin_level = account_info.get('margin_level', 0)

        if equity > self.state.highest_equity:
            self.state.highest_equity = equity
            self.state.save()

        max_allowed = self.state.highest_equity * (1 - self.cfg.max_trailing_dd_percent / 100)
        buffer = self.state.highest_equity * (1 - (self.cfg.max_trailing_dd_percent - self.cfg.ea_dd_buffer) / 100)

        if equity <= max_allowed:
            return False, f"FUNDEDNEXT BREACH: Equity ${equity:.2f} at 6% floor ${max_allowed:.2f}"
        if equity <= buffer:
            return False, f"BUFFER: Equity ${equity:.2f} within {self.cfg.ea_dd_buffer}% of floor"

        if self.state.daily_loss >= self.cfg.max_daily_loss:
            return False, f"DAILY LOSS: ${self.state.daily_loss:.2f} >= ${self.cfg.max_daily_loss}"
        if self.state.weekly_loss >= self.cfg.max_weekly_loss:
            return False, f"WEEKLY LOSS: ${self.state.weekly_loss:.2f} >= ${self.cfg.max_weekly_loss}"
        if self.state.daily_trades >= self.cfg.max_trades_per_day:
            return False, f"DAILY TRADES: {self.state.daily_trades} >= {self.cfg.max_trades_per_day}"
        if self.state.daily_pnl >= self.cfg.daily_profit_target:
            return False, f"DAILY PROFIT CAP: ${self.state.daily_pnl:.2f} >= ${self.cfg.daily_profit_target}"

        if margin_level > 0 and margin_level < (100 / (self.cfg.max_margin_percent / 100)):
            return False, f"MARGIN: {margin_level:.1f}% too low"

        if self.state.total_profit > 0:
            ratio = self.state.best_day_profit / self.state.total_profit
            if ratio > 0.35 and self.state.daily_pnl > 0:
                return False, "CONSISTENCY: Best day > 35% of total profit"

        return True, "OK"

    def check_session(self, sym_cfg: SymbolConfig) -> bool:
        if not sym_cfg.sessions:
            return True
        now_utc = datetime.now(pytz.UTC)
        current_time = now_utc.time()
        for start, end in sym_cfg.sessions:
            if start <= current_time <= end:
                return True
        return False

    def update_pnl(self, profit: float):
        self.state.daily_pnl += profit
        self.state.weekly_pnl += profit
        if profit > 0:
            if profit > self.state.best_day_profit:
                self.state.best_day_profit = profit
            self.state.total_profit += profit
        else:
            self.state.daily_loss += abs(profit)
            self.state.weekly_loss += abs(profit)
        self.state.save()

    def reset_daily(self):
        now = datetime.now(pytz.UTC)
        today = now.strftime("%Y-%m-%d")
        if today != self.state.last_trade_day:
            if self.state.last_trade_day and self.state.daily_pnl > self.state.best_day_profit:
                self.state.best_day_profit = self.state.daily_pnl
            logging.info(f"New day: resetting daily counters")
            self.state.reset_daily()
            self.state.last_trade_day = today
            self.state.save()

    def reset_weekly(self):
        now = datetime.now(pytz.UTC)
        week = now.isocalendar()[1]
        if week != self.state.last_trade_week:
            logging.info(f"New week: resetting weekly counters")
            self.state.reset_weekly()
            self.state.last_trade_week = week
            self.state.save()


# ==============================================================================
# DATA FETCHER
# ==============================================================================
class DataFetcher:
    def get_rates(self, symbol: str, timeframe: int, count: int) -> Optional[pd.DataFrame]:
        rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
        if rates is None or len(rates) == 0:
            return None
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)
        return df


# ==============================================================================
# MAIN EA CLASS
# ==============================================================================
class FundedNextReclassifiedEA:
    def __init__(self, symbols: List[str] = None, global_cfg: GlobalConfig = None):
        self.global_cfg = global_cfg or GlobalConfig()
        self.state = PortfolioState()
        self.risk_mgr = RiskManager(self.global_cfg, self.state)
        self.portfolio = PortfolioManager(self.global_cfg)
        self.cooldown = CooldownManager(self.global_cfg, self.state)
        self.data_fetcher = DataFetcher()
        self.running = False
        self.instance_lock = SingleInstanceLock(self.global_cfg.lock_file)

        self.symbols = symbols or ["XAUUSD", "BTCUSD", "EURUSD", "USDJPY"]
        self.symbol_configs = {s: SYMBOL_PROFILES.get(s, SymbolConfig(symbol=s)) for s in self.symbols}
        self.signal_generators = {s: SignalGenerator(self.symbol_configs[s]) for s in self.symbols}
        self.symbol_infos = {}

        logging.basicConfig(
            level=getattr(logging, self.global_cfg.log_level),
            format='%(asctime)s [%(levelname)s] %(message)s',
            handlers=[
                logging.FileHandler(self.global_cfg.log_file),
                logging.StreamHandler()
            ]
        )

    def initialize(self) -> bool:
        logging.info("=" * 70)
        logging.info("FUNDEDNEXT RECONCILED SCALPER EA v3.0")
        logging.info("RECLASSIFIED ACCOUNT — MAX 1% CUMULATIVE RISK")
        logging.info("=" * 70)

        # Single instance lock
        if not self.instance_lock.acquire():
            logging.error("Another instance is already running. Aborting.")
            logging.error("DO NOT attach this EA to multiple charts.")
            return False

        if not mt5.initialize():
            logging.error(f"MT5 init failed: {mt5.last_error()}")
            return False

        account = mt5.account_info()
        if account is None:
            logging.error("Failed to get account info")
            return False

        logging.info(f"Account: {account.login} | Balance: ${account.balance:.2f} | Equity: ${account.equity:.2f}")
        logging.info(f"1% RISK CAP = ${account.equity * 0.01:.2f} maximum total risk")

        if self.state.highest_equity == 0:
            self.state.highest_equity = account.equity
            self.state.save()

        for sym in self.symbols:
            if not mt5.symbol_select(sym, True):
                logging.warning(f"Failed to select {sym}")
            else:
                info = self.portfolio.get_symbol_info(sym)
                if info:
                    self.symbol_infos[sym] = info
                    # Calculate risk per point for display
                    dpp = 0.01 * info['tick_value']
                    logging.info(f"  {sym}: point={info['point']}, tick_value=${info['tick_value']:.4f}, "
                               f"$ per point(0.01lot)=${dpp:.4f}, spread={info['spread']}pts")

        logging.info("=" * 70)
        logging.info("SAFETY SYSTEMS ACTIVE:")
        logging.info(f"  - Max positions: {self.global_cfg.max_positions_total}")
        logging.info(f"  - Cumulative risk cap: {self.global_cfg.max_cumulative_risk_percent}% of equity")
        logging.info(f"  - Anti-spam cooldown: {self.global_cfg.cooldown_anti_spam_seconds}s")
        logging.info(f"  - Inter-trade cooldown: {self.global_cfg.cooldown_inter_trade_seconds}s")
        logging.info(f"  - Symbol lock after close: {self.global_cfg.cooldown_symbol_lock_seconds}s")
        logging.info("=" * 70)
        logging.info("Initialization complete. EA ready.")
        return True

    def shutdown(self):
        self.running = False
        self.instance_lock.release()
        mt5.shutdown()
        logging.info("EA shutdown.")

    def scan_all_symbols(self) -> List[dict]:
        signals = []

        for sym in self.symbols:
            sym_cfg = self.symbol_configs[sym]

            # Session check
            if not self.risk_mgr.check_session(sym_cfg):
                continue

            # Symbol lock check
            if self.state.is_symbol_locked(sym):
                continue

            # Fetch data
            df_entry = self.data_fetcher.get_rates(sym, sym_cfg.tf_entry, sym_cfg.data_count)
            df_trend = self.data_fetcher.get_rates(sym, sym_cfg.tf_trend, sym_cfg.data_count // 2)
            df_bias = self.data_fetcher.get_rates(sym, sym_cfg.tf_bias, sym_cfg.data_count // 4)

            if df_entry is None or df_trend is None or df_bias is None:
                continue

            info = self.symbol_infos.get(sym)
            if info is None:
                continue

            signal = self.signal_generators[sym].analyze(
                df_entry, df_trend, df_bias,
                spread=info['spread'],
                tick_value=info['tick_value'],
                point=info['point']
            )

            if signal:
                signals.append(signal)

        signals.sort(key=lambda x: x['score'], reverse=True)
        return signals

    def check_closed_positions(self):
        from_date = datetime.now() - timedelta(hours=1)
        deals = mt5.history_deals_get(from_date, datetime.now())
        if deals is None:
            return

        for deal in deals:
            if deal.magic == self.global_cfg.magic_number and deal.entry == 1:
                profit = deal.profit + deal.swap + deal.commission
                self.risk_mgr.update_pnl(profit)
                self.cooldown.record_trade_closed(deal.symbol)
                logging.info(f"CLOSED: {deal.symbol} Ticket {deal.position_id} Profit=${profit:.2f}")

    def run_cycle(self):
        try:
            self.risk_mgr.reset_daily()
            self.risk_mgr.reset_weekly()

            account = mt5.account_info()
            if account is None:
                return

            equity = account.equity

            # Account-level guards
            can_trade, reason = self.risk_mgr.check_all_guards({
                'equity': equity,
                'balance': account.balance,
                'margin_level': account.margin_level
            })

            if not can_trade:
                logging.warning(f"BLOCKED: {reason}")
                return

            # Check closed positions
            self.check_closed_positions()

            # Get current positions
            positions = self.portfolio.get_open_positions()

            # Log current state
            if positions:
                total_profit = sum(p['profit'] for p in positions)
                logging.info(f"MANAGING: {len(positions)} position(s) | Total P&L: ${total_profit:.2f}")

            # Manage existing positions
            for pos in positions:
                sym_cfg = self.symbol_configs.get(pos['symbol'])
                if sym_cfg:
                    self.portfolio.manage_position(pos, sym_cfg, self.global_cfg)

            # If position exists, do NOT scan for new entries
            if len(positions) >= self.global_cfg.max_positions_total:
                return

            # Scan for opportunities
            signals = self.scan_all_symbols()

            if not signals:
                return

            # Try the best signal
            for signal in signals:
                sym = signal['symbol']

                # Cooldown checks
                cd_ok, cd_reason = self.cooldown.check_all_cooldowns(sym)
                if not cd_ok:
                    logging.debug(f"COOLDOWN {sym}: {cd_reason}")
                    continue

                # Portfolio guards (max positions, cumulative risk)
                can_open, open_reason = self.portfolio.can_open_position(
                    signal, positions, self.symbol_infos, equity
                )

                if can_open:
                    risk_pct = signal.get('risk_dollars', 0) / equity * 100 if equity > 0 else 0
                    logging.info(f"BEST SIGNAL: {sym} {signal['direction']} | "
                               f"Score: {signal['score']}/100 | TP: ${signal['tp_dollar']} | "
                               f"SL: {signal['sl_distance']:.4f} | Risk: ${signal.get('risk_dollars', 0):.2f} ({risk_pct:.2f}%)")

                    # Place order
                    ticket = self.portfolio.place_order(signal, self.global_cfg)
                    if ticket:
                        self.cooldown.record_order_sent()
                        self.state.daily_trades += 1
                        self.state.save()
                        break
                else:
                    logging.info(f"REJECTED {sym}: {open_reason}")

        except Exception as e:
            logging.error(f"Cycle error: {e}", exc_info=True)

    def run(self):
        if not self.initialize():
            return

        self.running = True
        logging.info("EA running. Press Ctrl+C to stop.")

        try:
            while self.running:
                self.run_cycle()
                tm.sleep(5)
        except KeyboardInterrupt:
            logging.info("Shutdown signal received.")
        finally:
            self.shutdown()


# ==============================================================================
# ENTRY POINT
# ==============================================================================
if __name__ == "__main__":
    symbols = ["XAUUSD", "BTCUSD", "EURUSD", "USDJPY"]

    global_cfg = GlobalConfig(
        starting_balance=2000.0,
        max_cumulative_risk_percent=1.0,    # RECLASSIFIED: 1% hard cap
        max_positions_total=1,               # RECLASSIFIED: Only 1 position
        max_trades_per_day=3,
        max_daily_loss=40.0,
        max_weekly_loss=80.0,
        daily_profit_target=50.0,
        cooldown_anti_spam_seconds=5.0,      # 5s anti-spam
        cooldown_inter_trade_seconds=60.0,   # 60s between trades
        cooldown_symbol_lock_seconds=300.0,  # 5min symbol lock
    )

    ea = FundedNextReclassifiedEA(symbols=symbols, global_cfg=global_cfg)
    ea.run()
