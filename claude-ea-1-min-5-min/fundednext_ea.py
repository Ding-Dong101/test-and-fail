"""
FundedNext Instant Account - MT5 Python Expert Advisor
=========================================================
Symbol     : XAUUSD (Gold) ONLY. This EA is scoped to a single symbol,
             set in config.json -> trading.symbol. Do not repoint it at
             another instrument without re-checking the risk defaults below.
Strategy   : Multi-timeframe EMA trend + pullback entry, RSI-filtered,
             ATR-scaled stop loss, volatility-adaptive fixed-dollar take profit.
Timeframes : M5 (trend filter) + M1 (entry trigger).
Lot size   : Fixed at 0.01 (configurable, but 0.01 is the tested/intended size).
Targets    : $5 or $10 per trade, chosen by current volatility conditions.
Account    : Built for a FundedNext Instant (Stellar Instant) $2,000 account.

Read README.md before running this on a live funded account.
This script requires the official `MetaTrader5` Python package and a
running MetaTrader 5 terminal (Windows, or Wine/virtual machine on
Mac/Linux) logged into your FundedNext MT5 account.

Author: written for Erastus (KNUST) - review and paper-trade before going live.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

try:
    import MetaTrader5 as mt5
except ImportError:
    print("ERROR: The 'MetaTrader5' package is not installed.")
    print("Install it with:  pip install MetaTrader5")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Configuration loading
# ---------------------------------------------------------------------------

CONFIG_PATH = Path(__file__).resolve().parent / "config.json"

TIMEFRAME_MAP = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
}


def load_config(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(path, "r") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def build_logger(log_file: str) -> logging.Logger:
    logger = logging.getLogger("FundedNextEA")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    fh = logging.FileHandler(log_file)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    return logger


# ---------------------------------------------------------------------------
# Indicator helpers (pandas/numpy only - no external TA library required)
# ---------------------------------------------------------------------------

def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    return out.fillna(50)


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False).mean()


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------

def get_rates(symbol: str, timeframe: int, n: int) -> pd.DataFrame | None:
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, n)
    if rates is None or len(rates) == 0:
        return None
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df


# ---------------------------------------------------------------------------
# Risk manager - tracks daily loss, trade counts, and the account's overall
# floor so the EA self-halts well inside FundedNext's actual breach limits.
# ---------------------------------------------------------------------------

class RiskManager:
    def __init__(self, cfg: dict, logger: logging.Logger):
        self.cfg = cfg
        self.log = logger
        self.day_start_equity = None
        self.day_start_balance = None
        self.current_day = None
        self.trades_today = 0
        self.trading_halted_today = False
        self.session_start_equity_high = None  # for overall trailing-style buffer

    def _roll_day_if_needed(self):
        acc = mt5.account_info()
        if acc is None:
            return
        today = datetime.now().date()
        if self.current_day != today:
            self.current_day = today
            self.day_start_equity = acc.equity
            self.day_start_balance = acc.balance
            self.trades_today = 0
            self.trading_halted_today = False
            self.log.info(
                f"[RiskManager] New trading day. Start equity={acc.equity:.2f} "
                f"balance={acc.balance:.2f}"
            )
        if self.session_start_equity_high is None:
            self.session_start_equity_high = acc.balance
        self.session_start_equity_high = max(self.session_start_equity_high, acc.equity)

    def can_trade(self) -> tuple[bool, str]:
        self._roll_day_if_needed()
        acc = mt5.account_info()
        if acc is None:
            return False, "No account info available."

        rm = self.cfg["risk_management"]
        tcfg = self.cfg["trading"]

        # Daily loss guardrails (soft + hard), well inside the firm's actual limit.
        daily_loss_pct_soft = rm["daily_loss_limit_percent"]
        daily_loss_pct_hard = rm["daily_loss_hard_stop_percent"]
        daily_pl = acc.equity - self.day_start_equity
        daily_pl_pct = (daily_pl / self.day_start_balance) * 100 if self.day_start_balance else 0

        if daily_pl_pct <= -daily_loss_pct_hard:
            self.trading_halted_today = True
            return False, (
                f"HARD daily loss stop hit ({daily_pl_pct:.2f}% <= "
                f"-{daily_loss_pct_hard}%). No more trades today."
            )
        if daily_pl_pct <= -daily_loss_pct_soft:
            self.trading_halted_today = True
            return False, (
                f"Soft daily loss limit reached ({daily_pl_pct:.2f}% <= "
                f"-{daily_loss_pct_soft}%). Pausing for the rest of the day."
            )
        if self.trading_halted_today:
            return False, "Trading already halted for today."

        # Overall drawdown guardrail (buffer under FundedNext's account-level floor).
        overall_dd_pct = rm["max_overall_drawdown_percent"]
        peak = self.session_start_equity_high or acc.balance
        dd_from_peak_pct = ((peak - acc.equity) / peak) * 100 if peak else 0
        buffer_pct = overall_dd_pct * 0.7  # stop ourselves at 70% of the real limit
        if dd_from_peak_pct >= buffer_pct:
            return False, (
                f"Overall drawdown buffer reached ({dd_from_peak_pct:.2f}% >= "
                f"{buffer_pct:.2f}% buffer, real limit {overall_dd_pct}%). Standing down."
            )

        # Trade count guardrail.
        if self.trades_today >= tcfg["max_trades_per_day"]:
            return False, f"Max trades per day reached ({self.trades_today})."

        # Open position guardrail (no grid / no stacking).
        positions = mt5.positions_get(symbol=tcfg["symbol"])
        if positions is not None and len(positions) >= tcfg["max_open_positions"]:
            return False, "Max open positions reached."

        return True, "OK"

    def register_trade_opened(self):
        self.trades_today += 1


# ---------------------------------------------------------------------------
# Strategy engine
# ---------------------------------------------------------------------------

class StrategyEngine:
    """
    Trend filter (M5):
        EMA20 vs EMA50 slope + price location decide the allowed direction.
    Entry trigger (M1):
        Fast EMA crosses back through slow EMA in the direction of the M5
        trend (a pullback-continuation entry), confirmed by RSI momentum
        that is neither exhausted nor counter-trend.
    Volatility-adaptive TP:
        If M5 ATR is running hot relative to its recent average, the trade
        is given the $10 target (more room = more probable to reach it on
        an expanding move). Otherwise it uses the tighter $5 target.
    """

    def __init__(self, cfg: dict, logger: logging.Logger):
        self.cfg = cfg
        self.log = logger

    def get_trend(self, df5: pd.DataFrame) -> str:
        s = self.cfg["strategy"]
        ema_fast = ema(df5["close"], s["ema_fast_trend"])
        ema_slow = ema(df5["close"], s["ema_slow_trend"])
        last_close = df5["close"].iloc[-1]

        fast_now, slow_now = ema_fast.iloc[-1], ema_slow.iloc[-1]
        fast_prev, slow_prev = ema_fast.iloc[-3], ema_slow.iloc[-3]

        bullish = fast_now > slow_now and fast_now > fast_prev and last_close > slow_now
        bearish = fast_now < slow_now and fast_now < fast_prev and last_close < slow_now

        if bullish:
            return "bullish"
        if bearish:
            return "bearish"
        return "none"

    def get_volatility_state(self, df5: pd.DataFrame) -> tuple[float, bool]:
        s = self.cfg["strategy"]
        atr_series = atr(df5, s["atr_period"])
        current_atr = atr_series.iloc[-1]
        avg_atr = atr_series.tail(s["atr_lookback_avg"]).mean()
        is_high_vol = current_atr >= avg_atr * s["atr_high_vol_multiplier"]
        return current_atr, is_high_vol

    def get_entry_signal(self, df1: pd.DataFrame, trend: str) -> str | None:
        if trend == "none":
            return None

        s = self.cfg["strategy"]
        ema_fast = ema(df1["close"], s["ema_fast_entry"])
        ema_slow = ema(df1["close"], s["ema_slow_entry"])
        rsi_vals = rsi(df1["close"], s["rsi_period"])

        f_now, f_prev = ema_fast.iloc[-1], ema_fast.iloc[-2]
        sl_now, sl_prev = ema_slow.iloc[-1], ema_slow.iloc[-2]
        r_now = rsi_vals.iloc[-1]

        crossed_up = f_prev <= sl_prev and f_now > sl_now
        crossed_down = f_prev >= sl_prev and f_now < sl_now

        if trend == "bullish" and crossed_up:
            if s["rsi_buy_floor"] <= r_now <= s["rsi_buy_ceiling"]:
                return "buy"
        if trend == "bearish" and crossed_down:
            if s["rsi_sell_floor"] <= r_now <= s["rsi_sell_ceiling"]:
                return "sell"
        return None


# ---------------------------------------------------------------------------
# Trade execution helpers
# ---------------------------------------------------------------------------

def usd_to_price_distance(symbol: str, usd_amount: float, lot: float) -> float | None:
    """Convert a target dollar amount into a price distance for this symbol/lot."""
    info = mt5.symbol_info(symbol)
    if info is None or info.trade_tick_size == 0:
        return None
    tick_value = info.trade_tick_value
    tick_size = info.trade_tick_size
    if tick_value <= 0:
        return None
    distance = usd_amount * tick_size / (tick_value * lot)
    return distance


def price_distance_to_usd(symbol: str, distance: float, lot: float) -> float | None:
    info = mt5.symbol_info(symbol)
    if info is None or info.trade_tick_size == 0:
        return None
    return distance / info.trade_tick_size * info.trade_tick_value * lot


def pick_filling_mode(symbol: str) -> int:
    info = mt5.symbol_info(symbol)
    if info is None:
        return mt5.ORDER_FILLING_IOC
    # filling_mode is a bitmask; prefer IOC, fall back to FOK, then RETURN.
    if info.filling_mode & mt5.SYMBOL_FILLING_IOC:
        return mt5.ORDER_FILLING_IOC
    if info.filling_mode & mt5.SYMBOL_FILLING_FOC:
        return mt5.ORDER_FILLING_FOK
    return mt5.ORDER_FILLING_RETURN


def spread_points(symbol: str) -> float | None:
    tick = mt5.symbol_info_tick(symbol)
    info = mt5.symbol_info(symbol)
    if tick is None or info is None or info.point == 0:
        return None
    return (tick.ask - tick.bid) / info.point


def place_trade(
    cfg: dict,
    logger: logging.Logger,
    direction: str,
    tp_usd: float,
    current_atr: float,
) -> bool:
    tcfg = cfg["trading"]
    s = cfg["strategy"]
    rm = cfg["risk_management"]
    symbol = tcfg["symbol"]
    lot = tcfg["lot_size"]

    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if info is None or tick is None:
        logger.error("Could not read symbol/tick info; skipping trade.")
        return False

    point = info.point
    digits = info.digits

    # --- Stop loss: ATR-scaled, floored at a minimum, capped by max $ risk ---
    atr_distance = current_atr * s["sl_atr_multiplier"]
    min_sl_distance = s["min_sl_points"] * point
    sl_distance = max(atr_distance, min_sl_distance)

    max_risk_usd = min(
        rm["max_risk_per_trade_usd"],
        (mt5.account_info().balance * rm["risk_per_trade_percent"] / 100)
        if mt5.account_info()
        else rm["max_risk_per_trade_usd"],
    )
    max_risk_distance = usd_to_price_distance(symbol, max_risk_usd, lot)
    if max_risk_distance is not None:
        sl_distance = min(sl_distance, max_risk_distance)

    # --- Take profit: fixed dollar target converted to a price distance ---
    tp_distance = usd_to_price_distance(symbol, tp_usd, lot)
    if tp_distance is None:
        logger.error("Could not compute TP distance; skipping trade.")
        return False

    if direction == "buy":
        order_type = mt5.ORDER_TYPE_BUY
        price = tick.ask
        sl = round(price - sl_distance, digits)
        tp = round(price + tp_distance, digits)
    else:
        order_type = mt5.ORDER_TYPE_SELL
        price = tick.bid
        sl = round(price + sl_distance, digits)
        tp = round(price - tp_distance, digits)

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": order_type,
        "price": price,
        "sl": sl,
        "tp": tp,
        "deviation": tcfg["trade_deviation_points"],
        "magic": cfg["connection"]["magic_number"],
        "comment": tcfg["order_comment"],
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": pick_filling_mode(symbol),
    }

    if cfg["runtime"].get("dry_run", False):
        logger.info(f"[DRY RUN] Would send order: {request}")
        return True

    result = mt5.order_send(request)
    if result is None:
        logger.error(f"order_send returned None. Last error: {mt5.last_error()}")
        return False
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logger.error(f"Order failed. retcode={result.retcode} comment={result.comment}")
        return False

    logger.info(
        f"Opened {direction.upper()} {lot} lot {symbol} @ {price} "
        f"SL={sl} TP={tp} target=${tp_usd} risk~${max_risk_usd:.2f}"
    )
    return True


def manage_breakeven(cfg: dict, logger: logging.Logger):
    """Move SL to breakeven (+small buffer) once a position is far enough in profit."""
    rm = cfg["risk_management"]
    if not rm.get("use_breakeven", False):
        return

    tcfg = cfg["trading"]
    symbol = tcfg["symbol"]
    positions = mt5.positions_get(symbol=symbol)
    if not positions:
        return

    info = mt5.symbol_info(symbol)
    if info is None:
        return
    point = info.point
    digits = info.digits
    buffer = rm["breakeven_buffer_points"] * point

    for pos in positions:
        if pos.magic != cfg["connection"]["magic_number"]:
            continue
        if pos.profit < rm["breakeven_trigger_usd"]:
            continue

        if pos.type == mt5.ORDER_TYPE_BUY:
            new_sl = round(pos.price_open + buffer, digits)
            if pos.sl >= new_sl:
                continue
        else:
            new_sl = round(pos.price_open - buffer, digits)
            if pos.sl <= new_sl and pos.sl != 0:
                continue

        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": symbol,
            "position": pos.ticket,
            "sl": new_sl,
            "tp": pos.tp,
        }
        result = mt5.order_send(request)
        if result and result.retcode == mt5.TRADE_RETCODE_DONE:
            logger.info(f"Moved position {pos.ticket} to breakeven (SL={new_sl}).")


def close_all_positions(cfg: dict, logger: logging.Logger, reason: str):
    tcfg = cfg["trading"]
    symbol = tcfg["symbol"]
    positions = mt5.positions_get(symbol=symbol)
    if not positions:
        return
    for pos in positions:
        if pos.magic != cfg["connection"]["magic_number"]:
            continue
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            continue
        close_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
        price = tick.bid if close_type == mt5.ORDER_TYPE_SELL else tick.ask
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": pos.volume,
            "type": close_type,
            "position": pos.ticket,
            "price": price,
            "deviation": tcfg["trade_deviation_points"],
            "magic": cfg["connection"]["magic_number"],
            "comment": f"close:{reason}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": pick_filling_mode(symbol),
        }
        result = mt5.order_send(request)
        if result and result.retcode == mt5.TRADE_RETCODE_DONE:
            logger.info(f"Closed position {pos.ticket} ({reason}).")
        else:
            logger.error(f"Failed to close position {pos.ticket}: {mt5.last_error()}")


# ---------------------------------------------------------------------------
# Session / guardrail checks
# ---------------------------------------------------------------------------

def within_trading_session(cfg: dict) -> bool:
    sess = cfg["session"]
    server_time = datetime.fromtimestamp(mt5.symbol_info_tick(cfg["trading"]["symbol"]).time)
    hour = server_time.hour
    return sess["trading_start_hour_server"] <= hour < sess["trading_end_hour_server"]


def should_close_for_weekend(cfg: dict) -> bool:
    rm = cfg["risk_management"]
    if not rm.get("close_all_before_weekend", False):
        return False
    tick = mt5.symbol_info_tick(cfg["trading"]["symbol"])
    if tick is None:
        return False
    server_time = datetime.fromtimestamp(tick.time)
    return (
        server_time.weekday() == rm["weekend_close_day"]
        and server_time.hour >= rm["weekend_close_hour_server"]
    )


def spread_ok(cfg: dict) -> bool:
    sp = spread_points(cfg["trading"]["symbol"])
    if sp is None:
        return False
    return sp <= cfg["trading"]["max_spread_points"]


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def initialize_mt5(cfg: dict, logger: logging.Logger) -> bool:
    conn = cfg["connection"]
    kwargs = {}
    if conn.get("path"):
        kwargs["path"] = conn["path"]

    if not mt5.initialize(**kwargs):
        logger.error(f"mt5.initialize() failed: {mt5.last_error()}")
        return False

    if conn.get("login") and conn.get("password") and conn.get("server"):
        authorized = mt5.login(
            login=conn["login"], password=conn["password"], server=conn["server"]
        )
        if not authorized:
            logger.error(f"mt5.login() failed: {mt5.last_error()}")
            return False

    acc = mt5.account_info()
    if acc is None:
        logger.error("Could not fetch account info after login.")
        return False

    logger.info(
        f"Connected to account #{acc.login} on {acc.server} | "
        f"balance={acc.balance} equity={acc.equity} currency={acc.currency}"
    )

    symbol = cfg["trading"]["symbol"]
    if "XAU" not in symbol.upper():
        logger.error(
            f"This EA is configured to trade XAUUSD only. Symbol in config.json "
            f"is '{symbol}', which does not look like a gold symbol. Refusing to "
            f"start. Update config.json -> trading.symbol to your broker's gold "
            f"symbol (e.g. XAUUSD, XAUUSD.m, GOLD) if this is a naming mismatch."
        )
        return False

    if not mt5.symbol_select(symbol, True):
        logger.error(f"symbol_select failed for {symbol}: {mt5.last_error()}")
        return False

    return True


def run():
    cfg = load_config(CONFIG_PATH)
    logger = build_logger(cfg["runtime"]["log_file"])
    logger.info("Starting FundedNext Instant EA...")

    if not initialize_mt5(cfg, logger):
        sys.exit(1)

    risk_mgr = RiskManager(cfg, logger)
    strategy = StrategyEngine(cfg, logger)

    tf_trend = TIMEFRAME_MAP[cfg["trading"]["timeframe_trend"]]
    tf_entry = TIMEFRAME_MAP[cfg["trading"]["timeframe_entry"]]
    symbol = cfg["trading"]["symbol"]

    last_m1_bar_time = None
    poll_seconds = cfg["runtime"]["poll_seconds"]

    try:
        while True:
            df5 = get_rates(symbol, tf_trend, 200)
            df1 = get_rates(symbol, tf_entry, 200)

            if df5 is None or df1 is None or len(df5) < 60 or len(df1) < 30:
                logger.warning("Insufficient market data; retrying...")
                time.sleep(poll_seconds)
                continue

            # Weekend flatten guardrail.
            if should_close_for_weekend(cfg):
                close_all_positions(cfg, logger, "weekend_flatten")
                time.sleep(poll_seconds)
                continue

            # Manage any open position (breakeven logic). SL/TP already set at entry.
            manage_breakeven(cfg, logger)

            # Only evaluate a new signal once per completed M1 bar.
            latest_m1_time = df1["time"].iloc[-1]
            if latest_m1_time == last_m1_bar_time:
                time.sleep(poll_seconds)
                continue
            last_m1_bar_time = latest_m1_time

            can_trade, reason = risk_mgr.can_trade()
            if not can_trade:
                logger.info(f"Standing down: {reason}")
                time.sleep(poll_seconds)
                continue

            if not within_trading_session(cfg):
                time.sleep(poll_seconds)
                continue

            if not spread_ok(cfg):
                logger.info("Spread too wide; skipping this bar.")
                time.sleep(poll_seconds)
                continue

            trend = strategy.get_trend(df5)
            current_atr, is_high_vol = strategy.get_volatility_state(df5)
            signal = strategy.get_entry_signal(df1, trend)

            if signal:
                tp_usd = (
                    cfg["trading"]["tp_high_usd"]
                    if is_high_vol
                    else cfg["trading"]["tp_low_usd"]
                )
                logger.info(
                    f"Signal={signal} trend={trend} ATR={current_atr:.5f} "
                    f"high_vol={is_high_vol} -> TP target=${tp_usd}"
                )
                opened = place_trade(cfg, logger, signal, tp_usd, current_atr)
                if opened:
                    risk_mgr.register_trade_opened()

            time.sleep(poll_seconds)

    except KeyboardInterrupt:
        logger.info("Stopped by user (Ctrl+C).")
    finally:
        mt5.shutdown()
        logger.info("MT5 connection closed.")


if __name__ == "__main__":
    run()
