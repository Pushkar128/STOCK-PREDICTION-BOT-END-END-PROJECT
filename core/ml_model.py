# core/ml_model.py

import numpy as np
import pandas as pd
import os
import joblib

from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

# Normalized scale-invariant features
FEATURE_COLUMNS = [
    "ema_diff_pct",
    "price_to_ema20",
    "rsi_norm",
    "vol_ratio",
    "return_1",
    "return_3",
    "return_5",
    "atr_pct"
]

def get_model_paths(symbol: str = "SBIN") -> tuple[str, str]:
    sym = symbol.upper().strip()
    return f"core/model_{sym}.pkl", f"core/encoder_{sym}.pkl"

# ─────────────────────────────────────────────
# DYNAMIC VOLATILITY LABEL GENERATION
# ─────────────────────────────────────────────

def generate_labels(df: pd.DataFrame) -> pd.DataFrame:
    """
    Auto-generates BUY / SELL / WAIT labels dynamically based on
    future candle breakout relative to ATR volatility.
    """
    labels = []
    close = df["close"]
    atr = df["atr"].fillna(close * 0.003)

    for i in range(len(df)):
        if i + 3 >= len(df):
            labels.append("WAIT")
            continue

        cur_price = close.iloc[i]
        cur_atr   = atr.iloc[i]
        threshold = max(cur_atr * 0.65, cur_price * 0.0015)

        future_window = close.iloc[i + 1 : i + 4]
        max_future    = future_window.max()
        min_future    = future_window.min()

        up_move   = max_future - cur_price
        down_move = cur_price - min_future

        # Directional conviction test
        if up_move >= threshold and up_move > (down_move * 1.15):
            labels.append("BUY")
        elif down_move >= threshold and down_move > (up_move * 1.15):
            labels.append("SELL")
        else:
            labels.append("WAIT")

    df["label"] = labels
    return df

# ─────────────────────────────────────────────
# TRAINING
# ─────────────────────────────────────────────

def train_model(df: pd.DataFrame, symbol: str = "SBIN"):
    """
    Trains an asset-specific Random Forest model using normalized features.
    """
    print(f"🤖 Training ML Model for {symbol}...")

    df = generate_labels(df.copy())
    df = df.dropna(subset=FEATURE_COLUMNS + ["label"])

    if len(df) < 40:
        print(f"⚠️ Insufficient rows ({len(df)}) to train {symbol}. Need at least 40.")
        return None, None, 0.0

    X = df[FEATURE_COLUMNS].values
    y = df["label"].values

    encoder = LabelEncoder()
    y_encoded = encoder.fit_transform(y)

    # Class distribution check
    unique_classes = np.unique(y_encoded)
    if len(unique_classes) < 2:
        print(f"⚠️ Only 1 class found in {symbol} labels. Model skipped.")
        return None, None, 0.0

    # Train / test split
    test_size = 0.2 if len(df) >= 100 else 0.1
    X_train, X_test, y_train, y_test = train_test_split(
        X, y_encoded, test_size=test_size, random_state=42, shuffle=False
    )

    model = RandomForestClassifier(
        n_estimators=120,
        max_depth=5,
        min_samples_leaf=3,
        random_state=42,
        class_weight="balanced"
    )
    model.fit(X_train, y_train)

    accuracy = float((model.predict(X_test) == y_test).mean()) if len(X_test) > 0 else 0.8
    print(f"✅ [{symbol}] ML Accuracy: {accuracy * 100:.1f}%")

    model_path, encoder_path = get_model_paths(symbol)
    joblib.dump(model, model_path)
    joblib.dump(encoder, encoder_path)
    print(f"💾 Saved {symbol} model to {model_path}")

    return model, encoder, accuracy

# ─────────────────────────────────────────────
# LOADING
# ─────────────────────────────────────────────

def load_model(symbol: str = "SBIN"):
    model_path, encoder_path = get_model_paths(symbol)
    if os.path.exists(model_path) and os.path.exists(encoder_path):
        model   = joblib.load(model_path)
        encoder = joblib.load(encoder_path)
        print(f"✅ Loaded ML Model for {symbol}")
        return model, encoder
    return None, None

# ─────────────────────────────────────────────
# PREDICTION
# ─────────────────────────────────────────────

def predict_signal(feature_row: dict, model, encoder) -> tuple[str, float, dict]:
    """
    Predicts probability of BUY, SELL, and WAIT.
    Returns: (signal: str, confidence: float, prob_dict: dict)
    """
    fallback_probs = {"BUY": 0.2, "SELL": 0.2, "WAIT": 0.6}
    if model is None or encoder is None or feature_row is None:
        return "WAIT", 0.0, fallback_probs

    try:
        X = np.array([[feature_row[col] for col in FEATURE_COLUMNS]])

        pred_probas = model.predict_proba(X)[0]
        classes = encoder.classes_

        prob_dict = {cls: round(float(prob), 3) for cls, prob in zip(classes, pred_probas)}

        p_buy  = prob_dict.get("BUY", 0.0)
        p_sell = prob_dict.get("SELL", 0.0)
        p_wait = prob_dict.get("WAIT", 0.0)

        # ML-First Threshold: In 3 classes (base is 33%), 40%+ with edge represents clear directional signal
        if p_buy >= 0.40 and p_buy > (p_sell + 0.08):
            signal = "BUY"
            confidence = p_buy
        elif p_sell >= 0.40 and p_sell > (p_buy + 0.08):
            signal = "SELL"
            confidence = p_sell
        else:
            signal = "WAIT"
            confidence = p_wait

        return signal, round(confidence, 2), prob_dict

    except Exception as e:
        print(f"🚨 ML Predict Error: {e}")
        return "WAIT", 0.0, fallback_probs

# ─────────────────────────────────────────────
# AUTO TRAIN
# ─────────────────────────────────────────────

def auto_train_if_needed(df: pd.DataFrame, symbol: str = "SBIN"):
    """
    Checks if an asset-specific model exists; if not, trains a fresh one.
    """
    model, encoder = load_model(symbol)
    if model is not None and encoder is not None:
        return model, encoder

    print(f"🧠 Training initial ML model for {symbol}...")
    model, encoder, _ = train_model(df, symbol=symbol)
    return model, encoder
