# core/indicators.py

import pandas as pd
import numpy as np

def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes technical indicators and scale-invariant normalized features
    for the Machine Learning model and rule analysis.
    Works across any stock or index price level.
    """
    if df.empty or len(df) < 20:
        return df

    # --- EMA 20 & 50 ---
    df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()

    # --- RSI (14) ---
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(14, min_periods=5).mean()
    avg_loss = loss.rolling(14, min_periods=5).mean()
    rs = avg_gain / avg_loss.replace(0, 1e-5)
    df["rsi"] = (100 - (100 / (1 + rs))).fillna(50.0)

    # --- Average Volume (20 period) ---
    df["avg_volume"] = df["volume"].shift(1).rolling(window=20, min_periods=5).mean().fillna(df["volume"])

    # --- ATR (Average True Range) ---
    df["hl"]  = df["high"] - df["low"]
    df["hpc"] = abs(df["high"] - df["close"].shift(1))
    df["lpc"] = abs(df["low"]  - df["close"].shift(1))
    df["tr"]  = df[["hl", "hpc", "lpc"]].max(axis=1)
    df["atr"] = df["tr"].rolling(14, min_periods=5).mean().fillna(df["close"] * 0.003)

    # --- Intraday VWAP (Volume-Weighted Average Price) ---
    try:
        df["_date"] = pd.to_datetime(df["time"]).dt.date
        typical_price = (df["high"] + df["low"] + df["close"]) / 3.0
        df["_cum_vol"] = df.groupby("_date")["volume"].cumsum()
        df["_cum_val"] = (typical_price * df["volume"]).groupby(df["_date"]).cumsum()
        df["vwap"] = (df["_cum_val"] / df["_cum_vol"].replace(0, 1.0)).round(2)
        df.drop(columns=["_cum_vol", "_cum_val"], errors="ignore", inplace=True)
    except Exception:
        df["vwap"] = df["close"]

    # --- PDH (Previous Day High) & PDL (Previous Day Low) ---
    try:
        daily_ext = df.groupby("_date").agg(day_high=("high", "max"), day_low=("low", "min")).reset_index()
        daily_ext["pdh"] = daily_ext["day_high"].shift(1)
        daily_ext["pdl"] = daily_ext["day_low"].shift(1)
        df = df.merge(daily_ext[["_date", "pdh", "pdl"]], on="_date", how="left")
        df["pdh"] = df["pdh"].ffill()
        df["pdl"] = df["pdl"].ffill()
        df.drop(columns=["_date"], errors="ignore", inplace=True)
    except Exception:
        df["pdh"] = df["high"].rolling(100, min_periods=10).max()
        df["pdl"] = df["low"].rolling(100, min_periods=10).min()

    # Fallback if PDH/PDL are NaN on single-session history
    df["pdh"] = df["pdh"].fillna(df["high"].expanding().max())
    df["pdl"] = df["pdl"].fillna(df["low"].expanding().min())

    # ─────────────────────────────────────────────────────────────
    # NORMALIZED SCALE-INVARIANT FEATURES FOR MACHINE LEARNING
    # ─────────────────────────────────────────────────────────────
    close_safe = df["close"].replace(0, 1.0)

    # 1. EMA Spread (% difference between fast and slow EMA)
    df["ema_diff_pct"] = ((df["ema20"] - df["ema50"]) / close_safe) * 100.0

    # 2. Distance from short-term trend (% stretch from EMA20)
    df["price_to_ema20"] = ((df["close"] - df["ema20"]) / close_safe) * 100.0

    # 3. Normalized RSI (Centered at 0, bounded [-1.0, 1.0])
    df["rsi_norm"] = (df["rsi"] - 50.0) / 50.0

    # 4. Relative Volume Ratio
    df["vol_ratio"] = df["volume"] / df["avg_volume"].replace(0, 1.0)

    # 5. Multi-period momentum returns (%)
    df["return_1"] = df["close"].pct_change(1).fillna(0.0) * 100.0
    df["return_3"] = df["close"].pct_change(3).fillna(0.0) * 100.0
    df["return_5"] = df["close"].pct_change(5).fillna(0.0) * 100.0

    # 6. Normalized Volatility (% of price)
    df["atr_pct"] = (df["atr"] / close_safe) * 100.0

    # 7. Distance from VWAP (% stretch from institutional average)
    df["price_to_vwap"] = ((df["close"] - df["vwap"]) / close_safe) * 100.0

    # Backward compatibility columns
    df["ema20_slope"] = df["ema20"].diff().fillna(0.0)
    df["momentum"]    = df["close"] - df["close"].shift(5).fillna(0.0)
    df["ema_diff"]    = df["ema20"] - df["ema50"]

    return df


def generate_signal(df: pd.DataFrame, sentiment: str = "NEUTRAL"):
    """
    Generates baseline rule signals combining:
    1. Institutional PDH / PDL Breakouts & Breakdowns
    2. Institutional VWAP Filtering
    3. EMA 20/50 Trend & Momentum (1-minute candles)
    Returns: (signal: str, target: float | None)
    """
    if df is None or len(df) < 5:
        return "WAIT", None

    latest = df.iloc[-1]
    price  = float(latest["close"])
    atr    = float(latest.get("atr") or price * 0.003)
    vwap   = float(latest.get("vwap") or price)
    pdh    = float(latest.get("pdh") or (price * 1.01))
    pdl    = float(latest.get("pdl") or (price * 0.99))

    vol_ratio  = float(latest.get("vol_ratio", 1.0))
    is_bullish = latest["ema20"] > latest["ema50"]
    is_bearish = latest["ema20"] < latest["ema50"]
    rsi        = float(latest.get("rsi", 50.0))
    ret_3      = float(latest.get("return_3", 0.0))

    signal = "WAIT"
    target = None

    # 1. Institutional PDH Breakout (Strong BUY)
    if price > pdh and price >= vwap and vol_ratio >= 1.0:
        signal = "BUY"
        target = round(price + min(1.0 * atr, price * 0.006), 2)
    # 2. Institutional PDL Breakdown (Strong SELL / Short)
    elif price < pdl and price <= vwap and vol_ratio >= 1.0:
        signal = "SELL"
        target = round(price - min(1.0 * atr, price * 0.006), 2)
    # 3. Dynamic Trend & VWAP Momentum
    elif is_bullish and price >= vwap and rsi < 70 and (vol_ratio >= 1.05 or ret_3 > 0.15):
        signal = "BUY"
        target = round(price + min(1.0 * atr, price * 0.006), 2)
    elif is_bearish and price <= vwap and rsi > 30 and (vol_ratio >= 1.05 or ret_3 < -0.15):
        signal = "SELL"
        target = round(price - min(1.0 * atr, price * 0.006), 2)

    # Sentiment check
    if signal == "BUY" and sentiment == "NEGATIVE":
        signal = "WAIT"
    elif signal == "SELL" and sentiment == "POSITIVE":
        signal = "WAIT"

    return signal, target


def get_feature_row(df: pd.DataFrame) -> dict | None:
    """
    Extracts the latest row as a normalized feature dict for ML model.
    """
    if df is None or len(df) < 2:
        return None

    latest = df.iloc[-1]

    required = ["ema_diff_pct", "price_to_ema20", "rsi_norm", "vol_ratio", "return_1", "return_3", "return_5", "atr_pct"]
    for col in required:
        val = latest.get(col)
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return None

    return {
        "ema_diff_pct":   float(latest["ema_diff_pct"]),
        "price_to_ema20": float(latest["price_to_ema20"]),
        "rsi_norm":       float(latest["rsi_norm"]),
        "vol_ratio":      float(latest["vol_ratio"]),
        "return_1":       float(latest["return_1"]),
        "return_3":       float(latest["return_3"]),
        "return_5":       float(latest["return_5"]),
        "atr_pct":        float(latest["atr_pct"])
    }
