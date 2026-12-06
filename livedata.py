# livedata.py
# ─────────────────────────────────────────────
# Offline simulation backend for testing the
# React dashboard WITHOUT Angel One connection.
# Run this instead of main.py when market is
# closed or you just want to test the UI.
#
# Usage:
#   python livedata.py
# ─────────────────────────────────────────────

import sys
import os

# ── Make sure project root is always in path ──
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from datetime import datetime
import pandas as pd
import numpy as np
import threading
import random
import time
import uvicorn

from core.indicators import compute_indicators, generate_signal, get_feature_row
from core.ml_model   import auto_train_if_needed, predict_signal, train_model

# ─────────────────────────────────────────────
# GLOBAL STATE
# ─────────────────────────────────────────────

market_state = {
    "stock":         "SBIN",
    "price":         0.0,
    "signal":        "WAIT",
    "ml_signal":     "WAIT",
    "ml_confidence": 0.0,
    "final_signal":  "WAIT",
    "rsi":           None,
    "ema20":         None,
    "ema50":         None,
    "is_vol_spike":  False,
    "current_vol":   0,
    "avg_vol":       0,
    "target":        None,
    "sentiment":     "NEUTRAL",
    "market_status": "SIMULATION",
    "last_updated":  None,
    "error":         None
}

# Simulated candle history
price_history  = []
volume_history = []

# ─────────────────────────────────────────────
# UTILS
# ─────────────────────────────────────────────

def safe(v):
    """Convert NaN / numpy → JSON safe float"""
    if v is None:
        return None
    if isinstance(v, float) and (np.isnan(v) or np.isinf(v)):
        return None
    return round(float(v), 2)


def simulate_sentiment() -> str:
    """
    Randomly cycles through sentiments to simulate
    real news changes during testing.
    Weighted so NEUTRAL is most common.
    """
    return random.choices(
        ["POSITIVE", "NEGATIVE", "NEUTRAL"],
        weights=[25, 25, 50]
    )[0]


def combine_signals(
    rule_signal:   str,
    ml_signal:     str,
    ml_confidence: float
) -> str:
    """
    Same combine logic as main.py — always kept in sync.
    - Both agree                       → use that signal
    - ML confidence >= 75%             → trust ML
    - Rule says something, ML = WAIT   → follow rule
    - They disagree                    → WAIT (safe)
    """
    if rule_signal == ml_signal:
        return rule_signal
    if ml_confidence >= 0.75 and ml_signal != "WAIT":
        return ml_signal
    if rule_signal != "WAIT" and ml_signal == "WAIT":
        return rule_signal
    return "WAIT"


def build_dataframe() -> pd.DataFrame:
    """Builds a clean OHLCV DataFrame from price/volume history"""
    prices  = price_history.copy()
    volumes = volume_history.copy()
    n       = min(len(prices), len(volumes))

    return pd.DataFrame({
        "close":  prices[:n],
        "open":   [p - random.uniform(0, 0.5) for p in prices[:n]],
        "high":   [p + random.uniform(0, 1.0) for p in prices[:n]],
        "low":    [p - random.uniform(0, 1.0) for p in prices[:n]],
        "volume": volumes[:n]
    })

# ─────────────────────────────────────────────
# BOT SIMULATION LOOP
# ─────────────────────────────────────────────

def bot_loop(ml_model, ml_encoder):
    global market_state

    print("🧪 Simulation loop started...")

    sentiment           = "NEUTRAL"
    loop_count          = 0
    current_ml_model    = ml_model
    current_ml_encoder  = ml_encoder

    while True:
        try:
            now = datetime.now()

            # ── Simulate new price tick (random walk) ──
            last_price = price_history[-1] if price_history else 968.0
            change     = random.uniform(-1.5, 1.5)
            new_price  = round(max(900.0, last_price + change), 2)
            new_vol    = random.randint(80_000, 400_000)

            price_history.append(new_price)
            volume_history.append(new_vol)

            # Cap history at 300 candles
            if len(price_history)  > 300: price_history.pop(0)
            if len(volume_history) > 300: volume_history.pop(0)

            # ── Build DataFrame ──
            df = build_dataframe()
            df = compute_indicators(df)

            if df.empty or len(df) < 50:
                time.sleep(3)
                continue

            latest = df.iloc[-1]
            loop_count += 1

            # ── Refresh Sentiment every 30 loops ──
            if loop_count % 30 == 0:
                sentiment = simulate_sentiment()
                print(f"📰 Simulated Sentiment refreshed: {sentiment}")

            # ── Rule Based Signal ──
            rule_signal, target = generate_signal(df, sentiment)

            # ── ML Signal ──
            feature_row                        = get_feature_row(df)
            ml_signal, ml_confidence           = predict_signal(
                feature_row,
                current_ml_model,
                current_ml_encoder
            )

            # ── Retrain ML every 100 loops ──
            if loop_count % 100 == 0 and len(df) >= 100:
                print("🔄 Retraining ML model with fresh simulated data...")
                try:
                    current_ml_model, current_ml_encoder, _ = train_model(df)
                    print("✅ ML retrain complete.")
                except Exception as train_err:
                    print(f"⚠️ Retrain skipped: {train_err}")

            # ── Combine Rule + ML → Final Signal ──
            final_signal = combine_signals(rule_signal, ml_signal, ml_confidence)

            # ── Volume Spike ──
            avg_vol     = safe(latest.get("avg_volume")) or 1
            current_vol = int(latest["volume"])
            vol_spike   = current_vol > avg_vol * 1.2

            # ── Update Global State ──
            market_state.update({
                "price":         safe(new_price),
                "rsi":           safe(latest.get("rsi")),
                "ema20":         safe(latest.get("ema20")),
                "ema50":         safe(latest.get("ema50")),
                "is_vol_spike":  bool(vol_spike),
                "current_vol":   current_vol,
                "avg_vol":       int(avg_vol),
                "signal":        rule_signal,
                "ml_signal":     ml_signal,
                "ml_confidence": ml_confidence,
                "final_signal":  final_signal,
                "target":        safe(target),
                "sentiment":     sentiment,
                "last_updated":  now.strftime("%H:%M:%S"),
                "error":         None
            })

            print(
                f"🧪 {now.strftime('%H:%M:%S')} | "
                f"₹{new_price} | "
                f"Rule: {rule_signal} | "
                f"ML: {ml_signal} ({round(ml_confidence * 100)}%) | "
                f"Final: {final_signal} | "
                f"Sent: {sentiment}"
            )

            time.sleep(3)

        except Exception as e:
            print(f"🚨 Sim Loop Error: {e}")
            market_state["error"] = str(e)
            time.sleep(2)

# ─────────────────────────────────────────────
# STARTUP
# ─────────────────────────────────────────────

def startup_and_run():
    """
    1. Generates 200 warm-up candles
    2. Trains / loads ML model
    3. Seeds price + volume history
    4. Starts the live simulation loop
    """
    print("🔧 Generating warm-up data (200 candles)...")

    warmup_prices  = [968 + random.uniform(-10, 10) for _ in range(200)]
    warmup_volumes = [random.randint(80_000, 400_000)  for _ in range(200)]

    warmup_df = pd.DataFrame({
        "close":  warmup_prices,
        "open":   [p - random.uniform(0, 0.5) for p in warmup_prices],
        "high":   [p + random.uniform(0, 1.0) for p in warmup_prices],
        "low":    [p - random.uniform(0, 1.0) for p in warmup_prices],
        "volume": warmup_volumes
    })

    warmup_df            = compute_indicators(warmup_df)
    ml_model, ml_encoder = auto_train_if_needed(warmup_df)

    # Seed history so loop starts with data
    price_history.extend(warmup_prices)
    volume_history.extend(warmup_volumes)

    print("✅ Warm-up done. Entering simulation loop...")
    bot_loop(ml_model, ml_encoder)

# ─────────────────────────────────────────────
# FASTAPI APP
# ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    threading.Thread(target=startup_and_run, daemon=True).start()
    yield

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# ─────────────────────────────────────────────
# ENDPOINTS
# ─────────────────────────────────────────────

@app.get("/")
def root():
    return {"status": "AlphaBot Simulation Running ✅"}

@app.get("/signal")
def get_signal():
    return market_state

@app.get("/sentiment")
def get_sentiment():
    return {"sentiment": market_state["sentiment"]}

@app.get("/history")
def get_history():
    # No DB in simulation — frontend handles empty list gracefully
    return []

@app.get("/health")
def health():
    return {
        "status":        "simulation",
        "last_updated":  market_state["last_updated"],
        "error":         market_state["error"]
    }

# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run("livedata:app", host="0.0.0.0", port=8000)