"""
================================================================================
FUNDEDNEXT INSTANT SCALPER EA v1.1 — FIXED
================================================================================
Multi-Timeframe Pullback Trend Scalper for FundedNext Stellar Instant Accounts
Optimized for: $2,000 account | 0.01 lot | 1m & 5m timeframes

CHANGELOG v1.1:
- FIXED: TP price calculation now correctly multiplies point-count by symbol point
- FIXED: Trailing stop now correctly converts dollar amount to price distance
- FIXED: Breakeven logic now uses price-distance instead of raw dollar amount
- IMPROVED: Better comments on SL distance vs pips for XAUUSDm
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
from dataclasses import dataclass, asdict
from typing import Optional, Tuple, List
import pytz

# ==============================================================================
# CONFIGURATION
# ==============================================================================
@dataclass
class Config:
    """All configurable parameters for the EA"""
    # --- Account & Broker ---
    LOGIN: int = 0                          # MT5 account number (0 = use current)
    PASSWORD: str = ""                      # MT5 password (empty = use current)
    SERVER: str = ""                        # Broker server name
    SYMBOL: str = "XAUUSDm"                  # Trading symbol (XAUUSDm recommended)
    MAGIC_NUMBER: int = 987654              # EA magic number

    # --- Timeframes ---
    TF_ENTRY: int = mt5.TIMEFRAME_M1        # Entry timeframe (1 minute)
    TF_TREND: int = mt5.TIMEFRAME_M5        # Trend timeframe (5 minutes)
    TF_BIAS: int = mt5.TIMEFRAME_M15        # Higher timeframe bias (15 minutes)

    # --- Lot Size ---
    DYNAMIC_LOT_SIZE: bool = True           # Use dynamic lot sizing based on risk
    RISK_PER_TRADE_PERCENT: float = 1.0     # % of balance to risk per trade
    MAX_LOT_SIZE: float = 5.0               # Maximum lot size guard
    LOT_SIZE: float = 0.01                  # Base lot size (used if DYNAMIC_LOT_SIZE is False, or as reference for $ targets)

    # --- Profit Targets (in account currency) ---
    TP_LOW: float = 5.0                     # $5 TP for moderate probability
    TP_HIGH: float = 10.0                   # $10 TP for high probability

    # --- Risk Parameters ---
    # NOTE: For XAUUSDm, these are in PRICE distance (not pips). 
    # 1 "pip" in gold = 100 points = 1.00 price. So 3.0 = $3 risk at 0.01 lot.
    SL_ATR_MULTIPLIER: float = 1.5          # SL = 1.5 * ATR(5m) [price distance]
    MIN_SL_DISTANCE: float = 3.0            # Minimum SL price distance
    MAX_SL_DISTANCE: float = 15.0           # Maximum SL price distance (Gold)
    BREAKEVEN_PROFIT: float = 2.0           # Move to BE at $2 profit
    TRAILING_START: float = 3.0             # Start trailing at $3 profit
    TRAILING_STEP_DOLLARS: float = 1.0      # Trail by $1 increments

    # --- Probability Score Thresholds ---
    SCORE_MIN_TRADE: int = 55               # Minimum score to take a trade
    SCORE_TP_HIGH: int = 80                 # Score >= 80 -> $10 TP

    # --- Daily / Session Limits ---
    MAX_DAILY_LOSS: float = 40.0            # $40 max daily loss (2% of $2K)
    MAX_WEEKLY_LOSS: float = 80.0           # $80 max weekly loss (4% of $2K)
    DAILY_PROFIT_TARGET: float = 50.0       # Soft cap to maintain consistency

    # --- FundedNext Trailing Drawdown Guard ---
    STARTING_BALANCE: float = 2000.0        # Initial account balance
    MAX_TRAILING_DD_PERCENT: float = 6.0    # FundedNext rule: 6%
    EA_DD_BUFFER: float = 1.5               # Stop trading at 4.5% (1.5% buffer)

    # --- Margin & Spread Guards ---
    MAX_MARGIN_PERCENT: float = 50.0        # Stop if margin usage > 50%
    MAX_SPREAD_POINTS: float = 50.0         # Max spread for Gold (in points)

    # --- News & Session Filter ---
    USE_SESSION_FILTER: bool = True
    LONDON_START: time = time(8, 0)         # GMT
    LONDON_END: time = time(11, 0)          # GMT
    NY_START: time = time(13, 0)            # GMT
    NY_END: time = time(16, 0)              # GMT
    USE_NEWS_FILTER: bool = True
    NEWS_BUFFER_MINUTES: int = 30           # No trading 30min before/after news

    # --- Indicator Parameters ---
    EMA_FAST: int = 9
    EMA_SLOW: int = 21
    RSI_PERIOD: int = 14
    RSI_LONG_MIN: int = 40                  # RSI zone for long entries
    RSI_LONG_MAX: int = 60
    RSI_SHORT_MIN: int = 40                 # RSI zone for short entries
    RSI_SHORT_MAX: int = 60
    ATR_PERIOD: int = 14
    BB_PERIOD: int = 20
    BB_DEV: float = 2.0
    VWAP_PERIOD: int = 14

    # --- Logging ---
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "fundednext_ea.log"


# ==============================================================================
# STATE MANAGEMENT
# ==============================================================================
class EAState:
    """Persistent state to survive EA restarts"""
    STATE_FILE = "fundednext_ea_state.json"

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
                json.dump(self.__dict__, f, indent=2)
        except Exception as e:
            logging.warning(f"Could not save state: {e}")

    def reset_daily(self):
        self.daily_trades = 0
        self.daily_pnl = 0.0
        self.daily_loss = 0.0

    def reset_weekly(self):
        self.weekly_pnl = 0.0
        self.weekly_loss = 0.0


# ==============================================================================
# INDICATOR CALCULATIONS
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
    def vwap(high: pd.Series, low: pd.Series, close: pd.Series, volume: pd.Series) -> pd.Series:
        typical = (high + low + close) / 3
        vwap = (typical * volume).cumsum() / volume.cumsum()
        return vwap


# ==============================================================================
# DATA FETCHER
# ==============================================================================
class DataFetcher:
    def __init__(self, symbol: str):
        self.symbol = symbol

    def get_rates(self, timeframe: int, count: int = 200) -> Optional[pd.DataFrame]:
        rates = mt5.copy_rates_from_pos(self.symbol, timeframe, 0, count)
        if rates is None or len(rates) == 0:
            return None
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        df.set_index('time', inplace=True)
        return df


# ==============================================================================
# PROBABILITY SCORING ENGINE
# ==============================================================================
class ProbabilityEngine:
    """
    Calculates a 0-100 probability score for trade quality.
    Higher score = higher probability of success = larger TP target.
    """
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def calculate_score(self, 
                       trend_5m: str, 
                       trend_15m: str,
                       rsi_1m: float,
                       bb_position: float,  # -1 to 1, where -1 = lower band, 1 = upper band
                       atr_expansion: bool,
                       volume_spike: bool,
                       candle_score: int,   # 0-3 based on pattern strength
                       spread_ok: bool) -> int:
        score = 0

        # 1. Trend Alignment (30 pts max)
        if trend_5m == trend_15m and trend_5m != "NEUTRAL":
            score += 30  # Full alignment
        elif trend_5m != "NEUTRAL":
            score += 20  # 5m trend only

        # 2. RSI Position (20 pts max)
        if 45 <= rsi_1m <= 55:
            score += 20  # Perfect pullback zone
        elif 40 <= rsi_1m <= 60:
            score += 15  # Good zone
        elif 35 <= rsi_1m <= 65:
            score += 10  # Acceptable

        # 3. Bollinger Band Position (15 pts max)
        if abs(bb_position) >= 0.8:
            score += 15  # Near band = good reversal zone
        elif abs(bb_position) >= 0.5:
            score += 10
        elif abs(bb_position) >= 0.3:
            score += 5

        # 4. ATR Expansion (10 pts)
        if atr_expansion:
            score += 10

        # 5. Volume Confirmation (10 pts)
        if volume_spike:
            score += 10

        # 6. Candlestick Pattern (10 pts)
        score += (candle_score * 3)  # 0-9 points

        # 7. Spread Quality (5 pts)
        if spread_ok:
            score += 5

        return min(score, 100)


# ==============================================================================
# CANDLESTICK PATTERN DETECTOR
# ==============================================================================
class CandlestickPatterns:
    @staticmethod
    def detect_bullish_patterns(df: pd.DataFrame) -> int:
        """Returns 0-3 based on pattern strength"""
        if len(df) < 3:
            return 0

        curr = df.iloc[-1]
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        score = 0

        # Bullish Engulfing
        if prev['close'] < prev['open'] and curr['close'] > curr['open'] and            curr['open'] <= prev['close'] and curr['close'] >= prev['open']:
            score += 2

        # Hammer / Pin Bar
        body = abs(curr['close'] - curr['open'])
        lower_shadow = min(curr['open'], curr['close']) - curr['low']
        upper_shadow = curr['high'] - max(curr['open'], curr['close'])
        if lower_shadow > 2 * body and upper_shadow < body and curr['close'] > curr['open']:
            score += 2

        # Morning Star (3-candle)
        if prev2['close'] < prev2['open'] and abs(prev['close'] - prev['open']) < body * 0.5 and            curr['close'] > curr['open'] and curr['close'] > (prev2['open'] + prev2['close']) / 2:
            score += 3

        # Bullish close near high
        if curr['close'] > curr['open'] and (curr['close'] - curr['low']) / (curr['high'] - curr['low'] + 1e-9) > 0.7:
            score += 1

        return min(score, 3)

    @staticmethod
    def detect_bearish_patterns(df: pd.DataFrame) -> int:
        """Returns 0-3 based on pattern strength"""
        if len(df) < 3:
            return 0

        curr = df.iloc[-1]
        prev = df.iloc[-2]
        prev2 = df.iloc[-3]
        score = 0

        # Bearish Engulfing
        if prev['close'] > prev['open'] and curr['close'] < curr['open'] and            curr['open'] >= prev['close'] and curr['close'] <= prev['open']:
            score += 2

        # Shooting Star
        body = abs(curr['close'] - curr['open'])
        upper_shadow = curr['high'] - max(curr['open'], curr['close'])
        lower_shadow = min(curr['open'], curr['close']) - curr['low']
        if upper_shadow > 2 * body and lower_shadow < body and curr['close'] < curr['open']:
            score += 2

        # Evening Star
        if prev2['close'] > prev2['open'] and abs(prev['close'] - prev['open']) < body * 0.5 and            curr['close'] < curr['open'] and curr['close'] < (prev2['open'] + prev2['close']) / 2:
            score += 3

        # Bearish close near low
        if curr['close'] < curr['open'] and (curr['high'] - curr['close']) / (curr['high'] - curr['low'] + 1e-9) > 0.7:
            score += 1

        return min(score, 3)


# ==============================================================================
# SIGNAL GENERATOR
# ==============================================================================
class SignalGenerator:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.indicators = Indicators()
        self.prob_engine = ProbabilityEngine(cfg)
        self.patterns = CandlestickPatterns()

    def analyze(self, df_1m: pd.DataFrame, df_5m: pd.DataFrame, df_15m: pd.DataFrame,
                sym_info: dict, balance: float) -> Optional[dict]:
        """
        Returns signal dict or None if no valid signal.
        Signal dict contains: direction, entry_price, sl, tp, score, tp_dollar
        """
        if df_1m is None or df_5m is None or len(df_1m) < 50 or len(df_5m) < 50:
            return None

        # --- Calculate indicators on 5m ---
        ema_fast_5m = self.indicators.ema(df_5m['close'], self.cfg.EMA_FAST)
        ema_slow_5m = self.indicators.ema(df_5m['close'], self.cfg.EMA_SLOW)
        atr_5m = self.indicators.atr(df_5m['high'], df_5m['low'], df_5m['close'], self.cfg.ATR_PERIOD)

        # --- Calculate indicators on 1m ---
        rsi_1m = self.indicators.rsi(df_1m['close'], self.cfg.RSI_PERIOD)
        bb_upper, bb_mid, bb_lower = self.indicators.bollinger_bands(
            df_1m['close'], self.cfg.BB_PERIOD, self.cfg.BB_DEV
        )

        # --- Calculate indicators on 15m ---
        ema_fast_15m = self.indicators.ema(df_15m['close'], self.cfg.EMA_FAST)
        ema_slow_15m = self.indicators.ema(df_15m['close'], self.cfg.EMA_SLOW)

        spread = sym_info['spread']
        tick_value = sym_info['tick_value']
        point = sym_info['point']
        tick_size = sym_info['tick_size']

        # --- Current values ---
        curr_1m = df_1m.iloc[-1]
        curr_5m = df_5m.iloc[-1]
        curr_15m = df_15m.iloc[-1]

        price = curr_1m['close']

        # Trend determination
        trend_5m = "UP" if ema_fast_5m.iloc[-1] > ema_slow_5m.iloc[-1] else "DOWN" if ema_fast_5m.iloc[-1] < ema_slow_5m.iloc[-1] else "NEUTRAL"
        trend_15m = "UP" if ema_fast_15m.iloc[-1] > ema_slow_15m.iloc[-1] else "DOWN" if ema_fast_15m.iloc[-1] < ema_slow_15m.iloc[-1] else "NEUTRAL"

        # ATR value for SL
        atr_val = atr_5m.iloc[-1]

        # Volume analysis
        vol_avg = df_1m['tick_volume'].rolling(20).mean().iloc[-1]
        volume_spike = curr_1m['tick_volume'] > vol_avg * 1.3

        # ATR expansion
        atr_avg = atr_5m.rolling(10).mean().iloc[-1]
        atr_expansion = atr_val > atr_avg * 1.2

        # Spread check
        spread_ok = spread <= self.cfg.MAX_SPREAD_POINTS * point

        # Bollinger position (-1 to 1)
        bb_range = bb_upper.iloc[-1] - bb_lower.iloc[-1]
        bb_position = 2 * ((price - bb_lower.iloc[-1]) / (bb_range + 1e-9)) - 1 if bb_range > 0 else 0

        # RSI value
        rsi_val = rsi_1m.iloc[-1]

        # --- LONG SIGNAL CONDITIONS ---
        long_signal = False
        if trend_5m == "UP":
            # Pullback conditions: price near lower BB or near 5m slow EMA, RSI in zone
            near_ema = abs(price - ema_slow_5m.iloc[-1]) < atr_val * 0.5
            near_bb_lower = bb_position < -0.3
            rsi_ok = self.cfg.RSI_LONG_MIN <= rsi_val <= self.cfg.RSI_LONG_MAX

            if (near_ema or near_bb_lower) and rsi_ok:
                candle_score = self.patterns.detect_bullish_patterns(df_1m)
                if candle_score >= 1:
                    long_signal = True

        # --- SHORT SIGNAL CONDITIONS ---
        short_signal = False
        if trend_5m == "DOWN":
            near_ema = abs(price - ema_slow_5m.iloc[-1]) < atr_val * 0.5
            near_bb_upper = bb_position > 0.3
            rsi_ok = self.cfg.RSI_SHORT_MIN <= rsi_val <= self.cfg.RSI_SHORT_MAX

            if (near_ema or near_bb_upper) and rsi_ok:
                candle_score = self.patterns.detect_bearish_patterns(df_1m)
                if candle_score >= 1:
                    short_signal = True

        if not long_signal and not short_signal:
            return None

        direction = "BUY" if long_signal else "SELL"

        # Calculate probability score
        score = self.prob_engine.calculate_score(
            trend_5m=trend_5m,
            trend_15m=trend_15m,
            rsi_1m=rsi_val,
            bb_position=bb_position,
            atr_expansion=atr_expansion,
            volume_spike=volume_spike,
            candle_score=candle_score,
            spread_ok=spread_ok
        )

        if score < self.cfg.SCORE_MIN_TRADE:
            return None

        # Determine TP in dollars
        tp_dollar = self.cfg.TP_HIGH if score >= self.cfg.SCORE_TP_HIGH else self.cfg.TP_LOW

        # Calculate SL distance in price terms (ATR is already in price)
        sl_distance = max(min(atr_val * self.cfg.SL_ATR_MULTIPLIER, self.cfg.MAX_SL_DISTANCE), self.cfg.MIN_SL_DISTANCE)

        # Dynamic Lot Size Calculation
        if self.cfg.DYNAMIC_LOT_SIZE and balance > 0 and tick_size > 0 and tick_value > 0:
            risk_amount = balance * (self.cfg.RISK_PER_TRADE_PERCENT / 100.0)
            loss_for_1_lot = (sl_distance / tick_size) * tick_value
            if loss_for_1_lot > 0:
                raw_lot = risk_amount / loss_for_1_lot
                vol_step = sym_info['volume_step']
                lot_size = round(round(raw_lot / vol_step) * vol_step, 4)
                lot_size = max(sym_info['volume_min'], min(lot_size, sym_info['volume_max'], self.cfg.MAX_LOT_SIZE))
            else:
                lot_size = self.cfg.LOT_SIZE
        else:
            lot_size = self.cfg.LOT_SIZE

        # Calculate price distances for targets using base LOT_SIZE so dollar limits represent intended points
        base_dollars_per_point = self.cfg.LOT_SIZE * tick_value if tick_value > 0 else 0
        if base_dollars_per_point > 0:
            tp_price_move = (tp_dollar / base_dollars_per_point) * point
            be_price_move = (self.cfg.BREAKEVEN_PROFIT / base_dollars_per_point) * point
            trail_start_price_move = (self.cfg.TRAILING_START / base_dollars_per_point) * point
            trail_step_price_move = (self.cfg.TRAILING_STEP_DOLLARS / base_dollars_per_point) * point
        else:
            tp_price_move = sl_distance * 1.5
            be_price_move = sl_distance * 0.5
            trail_start_price_move = sl_distance * 0.8
            trail_step_price_move = point * 100

        scaled_tp_dollar = tp_dollar * (lot_size / self.cfg.LOT_SIZE) if self.cfg.LOT_SIZE > 0 else tp_dollar

        if direction == "BUY":
            sl = price - sl_distance
            tp = price + tp_price_move
        else:
            sl = price + sl_distance
            tp = price - tp_price_move

        return {
            "direction": direction,
            "entry_price": price,
            "lot_size": lot_size,
            "sl": round(sl, 2),
            "tp": round(tp, 2),
            "score": score,
            "tp_dollar": scaled_tp_dollar,
            "sl_distance": sl_distance,
            "atr": atr_val,
            "rsi": rsi_val,
            "trend_5m": trend_5m,
            "trend_15m": trend_15m,
            "be_price_move": be_price_move,           # price distance to BE
            "trail_start_price_move": trail_start_price_move,
            "trail_step_price_move": trail_step_price_move
        }


# ==============================================================================
# RISK MANAGER
# ==============================================================================
class RiskManager:
    """FundedNext-specific risk management and compliance guards"""

    def __init__(self, cfg: Config, state: EAState):
        self.cfg = cfg
        self.state = state

    def check_all_guards(self, account_info: dict) -> Tuple[bool, str]:
        """
        Returns (can_trade, reason)
        Comprehensive pre-trade safety checks
        """
        equity = account_info.get('equity', 0)
        balance = account_info.get('balance', 0)
        margin_level = account_info.get('margin_level', 0)

        # 1. Update highest equity tracking
        if equity > self.state.highest_equity:
            self.state.highest_equity = equity
            self.state.save()

        # 2. Trailing Drawdown Guard (FundedNext 6% rule)
        max_allowed_equity = self.state.highest_equity * (1 - self.cfg.MAX_TRAILING_DD_PERCENT / 100)
        buffer_equity = self.state.highest_equity * (1 - (self.cfg.MAX_TRAILING_DD_PERCENT - self.cfg.EA_DD_BUFFER) / 100)

        if equity <= max_allowed_equity:
            return False, f"FUNDEDNEXT BREACH: Equity {equity:.2f} at or below 6% trailing limit {max_allowed_equity:.2f}"

        if equity <= buffer_equity:
            return False, f"EA GUARD: Equity {equity:.2f} within {self.cfg.EA_DD_BUFFER}% of trailing limit"

        # 3. Daily Loss Guard
        if self.state.daily_loss >= self.cfg.MAX_DAILY_LOSS:
            return False, f"DAILY LOSS LIMIT: ${self.state.daily_loss:.2f} >= ${self.cfg.MAX_DAILY_LOSS}"

        # 4. Weekly Loss Guard
        if self.state.weekly_loss >= self.cfg.MAX_WEEKLY_LOSS:
            return False, f"WEEKLY LOSS LIMIT: ${self.state.weekly_loss:.2f} >= ${self.cfg.MAX_WEEKLY_LOSS}"

        # 5. Daily Profit Soft Cap
        if self.state.daily_pnl >= self.cfg.DAILY_PROFIT_TARGET:
            return False, f"DAILY PROFIT CAP: ${self.state.daily_pnl:.2f} >= ${self.cfg.DAILY_PROFIT_TARGET}"

        # 6. Margin Guard
        if margin_level > 0 and margin_level < (100 / (self.cfg.MAX_MARGIN_PERCENT / 100)):
            return False, f"MARGIN GUARD: Margin level {margin_level:.1f}% too low"

        # 8. Consistency Score Guard
        if self.state.total_profit > 0:
            consistency_ratio = self.state.best_day_profit / self.state.total_profit
            if consistency_ratio > 0.35 and self.state.daily_pnl > 0:
                return False, "CONSISTENCY GUARD: Best day exceeds 35% of total profit"

        return True, "OK"

    def check_session_time(self) -> Tuple[bool, str]:
        """Check if within allowed trading sessions"""
        if not self.cfg.USE_SESSION_FILTER:
            return True, "Sessions disabled"

        now_utc = datetime.now(pytz.UTC)
        current_time = now_utc.time()

        in_london = self.cfg.LONDON_START <= current_time <= self.cfg.LONDON_END
        in_ny = self.cfg.NY_START <= current_time <= self.cfg.NY_END

        if in_london or in_ny:
            return True, "In session"
        return False, f"Outside trading sessions. Current UTC: {current_time}"

    def check_news_filter(self) -> Tuple[bool, str]:
        """Placeholder for news filter - integrate with ForexFactory API or similar"""
        if not self.cfg.USE_NEWS_FILTER:
            return True, "News filter disabled"

        # In production, integrate with a news calendar API
        # For now, this is a placeholder that always passes
        # You should implement: fetch high-impact news times, check if within buffer
        return True, "News filter OK (implement calendar integration)"

    def update_pnl(self, profit: float):
        """Update P&L tracking after trade close"""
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

    def reset_if_new_day(self):
        """Reset daily counters at midnight UTC"""
        now = datetime.now(pytz.UTC)
        today_str = now.strftime("%Y-%m-%d")

        if today_str != self.state.last_trade_day:
            logging.info(f"New day detected. Resetting daily counters. Previous: {self.state.last_trade_day}")
            self.state.reset_daily()
            self.state.last_trade_day = today_str
            self.state.save()

    def reset_if_new_week(self):
        """Reset weekly counters on Monday"""
        now = datetime.now(pytz.UTC)
        current_week = now.isocalendar()[1]

        if current_week != self.state.last_trade_week:
            logging.info(f"New week detected. Resetting weekly counters.")
            self.state.reset_weekly()
            self.state.last_trade_week = current_week
            self.state.save()


# ==============================================================================
# TRADE EXECUTOR
# ==============================================================================
class TradeExecutor:
    def __init__(self, cfg: Config, state: EAState):
        self.cfg = cfg
        self.state = state

    def get_symbol_info(self) -> Optional[dict]:
        info = mt5.symbol_info(self.cfg.SYMBOL)
        if info is None:
            return None
        return {
            'point': info.point,
            'tick_value': info.trade_tick_value,
            'tick_size': info.trade_tick_size,
            'spread': info.spread,
            'trade_allowed': info.trade_mode == mt5.SYMBOL_TRADE_MODE_FULL,
            'volume_min': info.volume_min,
            'volume_max': info.volume_max,
            'volume_step': info.volume_step,
            'digits': info.digits
        }

    def has_open_position(self) -> bool:
        positions = mt5.positions_get(symbol=self.cfg.SYMBOL)
        return positions is not None and len(positions) > 0

    def get_open_position(self) -> Optional[dict]:
        positions = mt5.positions_get(symbol=self.cfg.SYMBOL)
        if positions and len(positions) > 0:
            pos = positions[0]
            return {
                'ticket': pos.ticket,
                'type': pos.type,
                'volume': pos.volume,
                'open_price': pos.price_open,
                'current_price': pos.price_current,
                'sl': pos.sl,
                'tp': pos.tp,
                'profit': pos.profit + pos.swap,
                'magic': pos.magic
            }
        return None

    def place_order(self, signal: dict) -> Optional[int]:
        """Place market order with SL and TP"""
        symbol_info = self.get_symbol_info()
        if not symbol_info:
            logging.error("Cannot get symbol info")
            return None

        if not symbol_info['trade_allowed']:
            logging.error("Trading not allowed for this symbol")
            return None

        action = mt5.ORDER_TYPE_BUY if signal['direction'] == "BUY" else mt5.ORDER_TYPE_SELL
        price = mt5.symbol_info_tick(self.cfg.SYMBOL).ask if action == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(self.cfg.SYMBOL).bid

        # Normalize prices to symbol digits
        digits = symbol_info['digits']
        sl = round(signal['sl'], digits)
        tp = round(signal['tp'], digits)

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.cfg.SYMBOL,
            "volume": signal['lot_size'],
            "type": action,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 10,
            "magic": self.cfg.MAGIC_NUMBER,
            "comment": f"FN_Scalper_S{signal['score']}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = mt5.order_send(request)
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            logging.info(f"ORDER PLACED: {signal['direction']} {self.cfg.SYMBOL} @ {price}, SL={sl}, TP={tp}, Score={signal['score']}, TP${signal['tp_dollar']}")
            self.state.daily_trades += 1
            self.state.save()
            return result.order
        else:
            logging.error(f"ORDER FAILED: {result.retcode} - {result.comment}")
            return None

    def modify_position(self, ticket: int, new_sl: float = None, new_tp: float = None) -> bool:
        """Modify SL/TP of existing position"""
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": self.cfg.SYMBOL,
        }
        if new_sl is not None:
            request["sl"] = new_sl
        if new_tp is not None:
            request["tp"] = new_tp

        result = mt5.order_send(request)
        return result.retcode == mt5.TRADE_RETCODE_DONE

    def manage_open_position(self, position: dict, signal_meta: dict = None):
        """Apply breakeven and trailing stop logic"""
        profit = position['profit']
        ticket = position['ticket']
        current_sl = position['sl']
        open_price = position['open_price']
        pos_type = position['type']  # 0 = BUY, 1 = SELL

        symbol_info = self.get_symbol_info()
        if not symbol_info:
            return
        digits = symbol_info['digits']
        point = symbol_info['point']
        tick_value = symbol_info['tick_value']

        # Calculate dollar profit from price movement
        if pos_type == 0:  # BUY
            price_move = position['current_price'] - open_price
        else:  # SELL
            price_move = open_price - position['current_price']

        if signal_meta and 'be_price_move' in signal_meta:
            be_price_move = signal_meta['be_price_move']
            trail_start_price_move = signal_meta['trail_start_price_move']
            trail_step_price_move = signal_meta['trail_step_price_move']
        else:
            base_dollars_per_point = self.cfg.LOT_SIZE * tick_value if tick_value > 0 else 0
            if base_dollars_per_point > 0:
                be_price_move = (self.cfg.BREAKEVEN_PROFIT / base_dollars_per_point) * point
                trail_start_price_move = (self.cfg.TRAILING_START / base_dollars_per_point) * point
                trail_step_price_move = (self.cfg.TRAILING_STEP_DOLLARS / base_dollars_per_point) * point
            else:
                be_price_move = point * 200
                trail_start_price_move = point * 300
                trail_step_price_move = point * 100

        # Breakeven logic
        if price_move >= be_price_move and current_sl == 0:
            new_sl = round(open_price, digits)
            if self.modify_position(ticket, new_sl=new_sl):
                logging.info(f"BREAKEVEN SET: Ticket {ticket} @ {new_sl}")

        # Trailing stop logic
        if price_move >= trail_start_price_move:
            if pos_type == 0:  # BUY
                new_sl = round(open_price + trail_step_price_move, digits)
                if current_sl == 0 or new_sl > current_sl + point:
                    self.modify_position(ticket, new_sl=new_sl)
            else:  # SELL
                new_sl = round(open_price - trail_step_price_move, digits)
                if current_sl == 0 or new_sl < current_sl - point:
                    self.modify_position(ticket, new_sl=new_sl)

    def check_closed_positions(self):
        """Check for recently closed positions and update P&L"""
        # Get deals from last hour
        from_date = datetime.now() - timedelta(hours=1)
        deals = mt5.history_deals_get(from_date, datetime.now())

        if deals is None:
            return

        for deal in deals:
            if deal.magic == self.cfg.MAGIC_NUMBER and deal.entry == 1:  # Exit deal
                profit = deal.profit + deal.swap + deal.commission
                self.state.update_pnl(profit)
                logging.info(f"POSITION CLOSED: Ticket {deal.position_id}, Profit: ${profit:.2f}")


# ==============================================================================
# MAIN EA CLASS
# ==============================================================================
class FundedNextScalperEA:
    def __init__(self, config: Config = None):
        self.cfg = config or Config()
        self.state = EAState()
        self.data_fetcher = DataFetcher(self.cfg.SYMBOL)
        self.signal_gen = SignalGenerator(self.cfg)
        self.risk_mgr = RiskManager(self.cfg, self.state)
        self.executor = TradeExecutor(self.cfg, self.state)
        self.running = False
        self.last_signal_meta = None

        # Setup logging
        logging.basicConfig(
            level=getattr(logging, self.cfg.LOG_LEVEL),
            format='%(asctime)s [%(levelname)s] %(message)s',
            handlers=[
                logging.FileHandler(self.cfg.LOG_FILE),
                logging.StreamHandler()
            ]
        )

    def initialize(self) -> bool:
        """Initialize MT5 connection"""
        logging.info("=" * 70)
        logging.info("FUNDEDNEXT INSTANT SCALPER EA v1.1")
        logging.info("=" * 70)
        logging.info(f"Symbol: {self.cfg.SYMBOL} | Lot: {self.cfg.LOT_SIZE} | TF: 1m/5m/15m")
        logging.info(f"TP Targets: ${self.cfg.TP_LOW} / ${self.cfg.TP_HIGH} | Max Daily Trades: Unlimited")
        logging.info("=" * 70)

        if not mt5.initialize():
            logging.error(f"MT5 initialize failed: {mt5.last_error()}")
            return False

        # Login if credentials provided
        if self.cfg.LOGIN > 0:
            authorized = mt5.login(self.cfg.LOGIN, password=self.cfg.PASSWORD, server=self.cfg.SERVER)
            if not authorized:
                logging.error(f"Login failed: {mt5.last_error()}")
                return False

        account_info = mt5.account_info()
        if account_info is None:
            logging.error("Failed to get account info")
            return False

        logging.info(f"Account: {account_info.login} | Balance: ${account_info.balance:.2f} | Equity: ${account_info.equity:.2f}")

        # Initialize highest equity
        if self.state.highest_equity == 0:
            self.state.highest_equity = account_info.equity
            self.state.save()

        # Select symbol
        if not mt5.symbol_select(self.cfg.SYMBOL, True):
            logging.error(f"Failed to select symbol: {self.cfg.SYMBOL}")
            return False

        logging.info("Initialization complete. EA ready.")
        return True

    def shutdown(self):
        """Graceful shutdown"""
        self.running = False
        mt5.shutdown()
        logging.info("EA shutdown complete.")

    def run_cycle(self):
        """Single trading cycle"""
        try:
            # Reset counters if new day/week
            self.risk_mgr.reset_if_new_day()
            self.risk_mgr.reset_if_new_week()

            # Get account info
            account_info = mt5.account_info()
            if account_info is None:
                logging.warning("Could not get account info")
                return

            # Check all risk guards
            can_trade, reason = self.risk_mgr.check_all_guards({
                'equity': account_info.equity,
                'balance': account_info.balance,
                'margin_level': account_info.margin_level
            })

            if not can_trade:
                logging.warning(f"TRADING BLOCKED: {reason}")
                return

            # Check session time
            in_session, session_reason = self.risk_mgr.check_session_time()
            if not in_session:
                return  # Silent - no need to log every tick outside session

            # Check news filter
            news_ok, news_reason = self.risk_mgr.check_news_filter()
            if not news_ok:
                logging.info(f"NEWS BLOCK: {news_reason}")
                return

            # Check for closed positions to update P&L
            self.executor.check_closed_positions()

            # Manage open position
            open_pos = self.executor.get_open_position()
            if open_pos:
                self.executor.manage_open_position(open_pos, self.last_signal_meta)
                return  # Only manage one position at a time

            # Fetch data
            df_1m = self.data_fetcher.get_rates(self.cfg.TF_ENTRY, 200)
            df_5m = self.data_fetcher.get_rates(self.cfg.TF_TREND, 100)
            df_15m = self.data_fetcher.get_rates(self.cfg.TF_BIAS, 100)

            if df_1m is None or df_5m is None:
                logging.warning("Failed to fetch market data")
                return

            # Get symbol info
            sym_info = self.executor.get_symbol_info()
            if sym_info is None:
                return

            # Generate signal
            signal = self.signal_gen.analyze(
                df_1m, df_5m, df_15m,
                sym_info=sym_info,
                balance=account_info.balance
            )

            if signal:
                logging.info(f"SIGNAL: {signal['direction']} | Score: {signal['score']}/100 | "
                           f"TP: ${signal['tp_dollar']} | SL: {signal['sl_distance']:.2f}pts | "
                           f"5m Trend: {signal['trend_5m']} | 15m Trend: {signal['trend_15m']} | RSI: {signal['rsi']:.1f}")

                self.last_signal_meta = signal
                # Execute trade
                self.executor.place_order(signal)

        except Exception as e:
            logging.error(f"Error in trading cycle: {e}", exc_info=True)

    def run(self):
        """Main loop"""
        if not self.initialize():
            return

        self.running = True
        logging.info("EA started. Press Ctrl+C to stop.")

        try:
            while self.running:
                self.run_cycle()
                tm.sleep(5)  # Check every 5 seconds on 1m timeframe
        except KeyboardInterrupt:
            logging.info("Shutdown signal received.")
        finally:
            self.shutdown()


# ==============================================================================
# ENTRY POINT
# ==============================================================================
if __name__ == "__main__":
    # Create config - modify these values as needed
    config = Config(
        SYMBOL="XAUUSDm",            # Change to your preferred symbol
        DYNAMIC_LOT_SIZE=True,      # Let lot size be dynamic respecting risk
        RISK_PER_TRADE_PERCENT=1.0, # 1% risk per trade
        LOT_SIZE=0.01,              # Base lot size for calculations
        TP_LOW=5.0,                 # $5 take profit (scaled dynamically)
        TP_HIGH=10.0,               # $10 take profit
        MAX_DAILY_LOSS=40.0,        # $40 daily loss limit (2%)
        MAX_WEEKLY_LOSS=80.0,       # $80 weekly loss limit (4%)
        STARTING_BALANCE=2000.0,    # Your FundedNext account size
        USE_SESSION_FILTER=True,    # Trade only London/NY sessions
        USE_NEWS_FILTER=True,       # Enable news filter
    )

    ea = FundedNextScalperEA(config)
    ea.run()
