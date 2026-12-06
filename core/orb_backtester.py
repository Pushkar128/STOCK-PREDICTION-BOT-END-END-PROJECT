# core/orb_backtester.py
"""
1-Year NIFTY 50 Opening Range Breakout (ORB: 9:15 AM - 9:30 AM) Backtester.
Purely simulated historical backtest (zero real money, minimal RAM/disk footprint).
"""

import os
import time
import pandas as pd
from datetime import datetime, timedelta


NIFTY_TOKEN = "99926000"
NIFTY_EXCHANGE = "NSE"
ORB_CACHE_PATH = os.path.join("data", "nifty_orb_1yr_5m.csv")


def fetch_nifty_1yr_candles(obj=None, force_refresh: bool = False) -> pd.DataFrame:
    """
    Fetches 1 year (365 days) of NIFTY 50 5-minute intraday candles up to YESTERDAY
    (1 day before today) in 90-day chunks from Angel One SmartAPI (zero cost).
    Refreshes automatically once per day when opened on a new date.
    """
    now_dt = datetime.now()
    yesterday_dt = (now_dt - timedelta(days=1)).replace(hour=15, minute=30, second=0, microsecond=0)
    start_dt = yesterday_dt - timedelta(days=365)

    if not force_refresh and os.path.exists(ORB_CACHE_PATH):
        try:
            # Reuse cache only if it was already refreshed today
            mod_date = datetime.fromtimestamp(os.path.getmtime(ORB_CACHE_PATH)).date()
            if mod_date == now_dt.date():
                df = pd.read_csv(ORB_CACHE_PATH)
                if not df.empty:
                    for col in ["open", "high", "low", "close", "volume"]:
                        if col in df.columns:
                            df[col] = df[col].astype(float)
                    return df
        except Exception:
            pass

    all_chunks = []
    if obj is not None:
        end_dt = yesterday_dt
        chunk_start = start_dt

        while chunk_start < end_dt:
            chunk_end = min(chunk_start + timedelta(days=90), end_dt)
            try:
                res = obj.getCandleData({
                    "exchange": NIFTY_EXCHANGE,
                    "symboltoken": NIFTY_TOKEN,
                    "interval": "FIVE_MINUTE",
                    "fromdate": chunk_start.strftime("%Y-%m-%d 09:15"),
                    "todate": chunk_end.strftime("%Y-%m-%d 15:30"),
                })
                if res and res.get("data"):
                    chunk_df = pd.DataFrame(
                        res["data"],
                        columns=["time", "open", "high", "low", "close", "volume"]
                    )
                    all_chunks.append(chunk_df)
            except Exception as e:
                print(f"⚠️ ORB chunk fetch notice ({chunk_start.date()} to {chunk_end.date()}): {e}")
            chunk_start = chunk_end + timedelta(days=1)
            time.sleep(0.4)  # Respect Angel One rate limits

    if all_chunks:
        df = pd.concat(all_chunks, ignore_index=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        df = df.drop_duplicates(subset=["time"]).sort_values("time").reset_index(drop=True)
        os.makedirs("data", exist_ok=True)
        df.to_csv(ORB_CACHE_PATH, index=False)
        return df

    # Fallback to cached file if API temporarily rate-limited
    if os.path.exists(ORB_CACHE_PATH):
        try:
            df = pd.read_csv(ORB_CACHE_PATH)
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = df[col].astype(float)
            return df
        except Exception:
            pass

    return pd.DataFrame()


def run_nifty_orb_backtest(
    obj=None,
    target_pts: float = 100.0,
    sl_pts: float = 50.0,
    use_vwap: bool = False,
    force_refresh: bool = False
) -> dict:
    """
    Simulates 9:15-9:30 AM Opening Range Breakout on NIFTY 50 for the past 1 year.
    - Marks highest high and lowest low between 09:15 and 09:30 each day.
    - After 09:30, if candle closes above OR_HIGH -> BUY; if closes below OR_LOW -> SELL.
    - Evaluates Target Hit / Stop-Loss Hit / 15:15 EOD exit.
    Returns win rate, passed/failed counts, points P&L, and trade log.
    """
    df = fetch_nifty_1yr_candles(obj=obj, force_refresh=force_refresh)
    if df is None or df.empty:
        return {
            "success": False,
            "error": "Could not load 1-year NIFTY historical data from Angel One SmartAPI. Please try again in a minute."
        }

    # Parse timestamps safely
    df["dt"] = pd.to_datetime(df["time"], errors="coerce")
    df = df.dropna(subset=["dt"]).sort_values("dt").reset_index(drop=True)
    df["date"] = df["dt"].dt.date
    df["hhmm"] = df["dt"].dt.strftime("%H:%M")

    trades = []
    no_breakout_days = 0
    total_days = 0

    for trade_date, day_df in df.groupby("date"):
        day_df = day_df.copy()
        tp = (day_df["high"] + day_df["low"] + day_df["close"]) / 3.0
        if day_df["volume"].sum() > 0:
            cum_vol = day_df["volume"].cumsum().replace(0, 1.0)
            day_df["vwap"] = ((tp * day_df["volume"]).cumsum() / cum_vol).round(2)
        else:
            # Index spot candles often report volume=0; use intraday cumulative typical price (TWAP/Fair Value)
            day_df["vwap"] = tp.expanding().mean().round(2)

        # Opening range: candles starting 09:15 up to 09:29 (e.g. 09:15, 09:20, 09:25)
        or_candles = day_df[(day_df["hhmm"] >= "09:15") & (day_df["hhmm"] < "09:30")]
        post_candles = day_df[(day_df["hhmm"] >= "09:30") & (day_df["hhmm"] <= "15:20")]

        if or_candles.empty or post_candles.empty:
            continue

        total_days += 1
        or_high = float(or_candles["high"].max())
        or_low = float(or_candles["low"].min())

        entry_action = None
        entry_price = 0.0
        entry_time = ""
        exit_price = 0.0
        exit_time = ""
        exit_reason = ""

        in_trade = False
        target_price = 0.0
        sl_price = 0.0

        # Independent tracking (never affected by Target / SL)
        peak_favorable_pts = 0.0
        max_adverse_pts = 0.0
        reversed_back = False
        reversed_after_pts = None
        eod_price = 0.0

        for _, row in post_candles.iterrows():
            c_open = float(row["open"])
            c_high = float(row["high"])
            c_low = float(row["low"])
            c_close = float(row["close"])
            c_vwap = float(row.get("vwap", c_close))
            c_time = str(row["hhmm"])

            if not in_trade:
                if c_time >= "15:00":
                    # Too late in the day to open a new ORB trade
                    break
                crossed_high = c_high > or_high
                crossed_low = c_low < or_low

                if use_vwap:
                    crossed_high = crossed_high and (c_close >= c_vwap)
                    crossed_low = crossed_low and (c_close <= c_vwap)

                if crossed_high and (not crossed_low or c_close >= or_high):
                    in_trade = True
                    entry_action = "BUY"
                    entry_price = round(max(c_open, or_high), 2)
                    entry_time = c_time
                    target_price = round(entry_price + target_pts, 2)
                    sl_price = round(entry_price - sl_pts, 2)
                    peak_favorable_pts = max(0.0, c_high - entry_price)
                    max_adverse_pts = max(0.0, entry_price - c_low)
                    eod_price = c_close
                elif crossed_low:
                    in_trade = True
                    entry_action = "SELL"
                    entry_price = round(min(c_open, or_low), 2)
                    entry_time = c_time
                    target_price = round(entry_price - target_pts, 2)
                    sl_price = round(entry_price + sl_pts, 2)
                    peak_favorable_pts = max(0.0, entry_price - c_low)
                    max_adverse_pts = max(0.0, c_high - entry_price)
                    eod_price = c_close
            else:
                # 1. Track raw price movement & reversal independently of SL/Target
                if entry_action == "BUY":
                    fav_now = max(0.0, c_high - entry_price)
                    adv_now = max(0.0, entry_price - c_low)
                    if fav_now > peak_favorable_pts:
                        peak_favorable_pts = fav_now
                    if adv_now > max_adverse_pts:
                        max_adverse_pts = adv_now
                    if not reversed_back and c_low < entry_price:
                        reversed_back = True
                        reversed_after_pts = round(peak_favorable_pts, 2)
                else:
                    fav_now = max(0.0, entry_price - c_low)
                    adv_now = max(0.0, c_high - entry_price)
                    if fav_now > peak_favorable_pts:
                        peak_favorable_pts = fav_now
                    if adv_now > max_adverse_pts:
                        max_adverse_pts = adv_now
                    if not reversed_back and c_high > entry_price:
                        reversed_back = True
                        reversed_after_pts = round(peak_favorable_pts, 2)

                if c_time <= "15:15":
                    eod_price = c_close

                # 2. Evaluate Target / SL exit (only if not yet exited)
                if not exit_reason:
                    if entry_action == "BUY":
                        if c_low <= sl_price:
                            exit_price = sl_price
                            exit_time = c_time
                            exit_reason = "STOP_LOSS"
                        elif c_high >= target_price:
                            exit_price = target_price
                            exit_time = c_time
                            exit_reason = "TARGET_HIT"
                    elif entry_action == "SELL":
                        if c_high >= sl_price:
                            exit_price = sl_price
                            exit_time = c_time
                            exit_reason = "STOP_LOSS"
                        elif c_low <= target_price:
                            exit_price = target_price
                            exit_time = c_time
                            exit_reason = "TARGET_HIT"

                    if not exit_reason and c_time >= "15:15":
                        exit_price = c_close
                        exit_time = c_time
                        exit_reason = "EOD_CLOSE"

                if c_time >= "15:15":
                    break

        if not in_trade:
            no_breakout_days += 1
            continue

        if not exit_reason:
            last_row = post_candles.iloc[-1]
            exit_price = float(last_row["close"])
            exit_time = str(last_row["hhmm"])
            exit_reason = "EOD_CLOSE"

        points = (exit_price - entry_price) if entry_action == "BUY" else (entry_price - exit_price)
        points = round(points, 2)
        eod_points = (eod_price - entry_price) if entry_action == "BUY" else (entry_price - eod_price)
        eod_points = round(eod_points, 2)
        passed = points > 0

        trades.append({
            "date": str(trade_date),
            "or_high": round(or_high, 2),
            "or_low": round(or_low, 2),
            "action": entry_action,
            "entry_time": entry_time,
            "entry_price": round(entry_price, 2),
            "exit_time": exit_time,
            "exit_price": round(exit_price, 2),
            "points": points,
            "eod_points": eod_points,
            "max_move_pts": round(peak_favorable_pts, 2),
            "max_adverse_pts": round(max_adverse_pts, 2),
            "reversed_back": reversed_back,
            "reversed_after_pts": reversed_after_pts,
            "status": "PASSED" if passed else "FAILED",
            "reason": exit_reason
        })

    total_trades = len(trades)
    passed_count = sum(1 for t in trades if t["status"] == "PASSED")
    failed_count = total_trades - passed_count
    win_rate = round((passed_count / total_trades) * 100, 2) if total_trades > 0 else 0.0

    reversed_trades = [t for t in trades if t["reversed_back"]]
    reversed_count = len(reversed_trades)
    held_without_reversal = total_trades - reversed_count
    avg_max_move_pts = round(sum(t["max_move_pts"] for t in trades) / total_trades, 2) if total_trades > 0 else 0.0
    avg_rev_after_pts = round(sum(t["reversed_after_pts"] for t in reversed_trades) / reversed_count, 2) if reversed_count > 0 else 0.0
    pure_eod_wins = sum(1 for t in trades if t["eod_points"] > 0)
    pure_eod_win_rate = round((pure_eod_wins / total_trades) * 100, 2) if total_trades > 0 else 0.0

    buy_trades = [t for t in trades if t["action"] == "BUY"]
    sell_trades = [t for t in trades if t["action"] == "SELL"]
    buy_wins = sum(1 for t in buy_trades if t["status"] == "PASSED")
    sell_wins = sum(1 for t in sell_trades if t["status"] == "PASSED")

    total_points = round(sum(t["points"] for t in trades), 2)
    avg_win_pts = round(sum(t["points"] for t in trades if t["points"] > 0) / passed_count, 2) if passed_count > 0 else 0.0
    avg_loss_pts = round(sum(t["points"] for t in trades if t["points"] <= 0) / failed_count, 2) if failed_count > 0 else 0.0

    start_date_str = str(df["date"].min())
    end_date_str = str(df["date"].max())

    return {
        "success": True,
        "symbol": "NIFTY 50",
        "timeframe": "5-Min Candles (9:15-9:30 AM Range)",
        "period": f"{start_date_str} to {end_date_str}",
        "target_pts": target_pts,
        "sl_pts": sl_pts,
        "use_vwap": use_vwap,
        "total_trading_days": total_days,
        "no_breakout_days": no_breakout_days,
        "total_trades": total_trades,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "win_rate": win_rate,
        "total_points": total_points,
        "avg_win_points": avg_win_pts,
        "avg_loss_points": avg_loss_pts,
        "avg_max_move_pts": avg_max_move_pts,
        "reversed_count": reversed_count,
        "held_without_reversal": held_without_reversal,
        "avg_rev_after_pts": avg_rev_after_pts,
        "pure_eod_wins": pure_eod_wins,
        "pure_eod_win_rate": pure_eod_win_rate,
        "buy_stats": {
            "total": len(buy_trades),
            "passed": buy_wins,
            "failed": len(buy_trades) - buy_wins,
            "win_rate": round((buy_wins / len(buy_trades)) * 100, 2) if buy_trades else 0.0
        },
        "sell_stats": {
            "total": len(sell_trades),
            "passed": sell_wins,
            "failed": len(sell_trades) - sell_wins,
            "win_rate": round((sell_wins / len(sell_trades)) * 100, 2) if sell_trades else 0.0
        },
        "recent_trades": list(reversed(trades))
    }
