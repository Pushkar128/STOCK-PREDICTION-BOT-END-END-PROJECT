# main.py

import uvicorn
import pyotp
import pandas as pd
import threading
import time
import secrets
from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from datetime import datetime, timedelta
from SmartApi import SmartConnect
from contextlib import asynccontextmanager
from sqlalchemy import create_engine, Column, Integer, String, Float
from sqlalchemy.orm import DeclarativeBase, sessionmaker
import logging
from dotenv import load_dotenv
import os
from pydantic import BaseModel

load_dotenv()

logging.getLogger("uvicorn.access").setLevel(logging.ERROR)
logging.getLogger("uvicorn.error").setLevel(logging.ERROR)

from core.indicators import compute_indicators, generate_signal, get_feature_row
from sentiment.news_sentiment import get_news_sentiment
from core.ml_model import auto_train_if_needed, predict_signal, load_model
from core.paper_trader import PaperTradingEngine
from core.streamer import AngelOneLiveStreamer
from core.orb_backtester import run_nifty_orb_backtest
from core.option_chain import get_option_chain_data

# ─────────────────────────────────────────────
# ENV
# ─────────────────────────────────────────────

API_KEY     = os.getenv("API_KEY")
CLIENT_ID   = os.getenv("CLIENT_ID")
PASSWORD    = os.getenv("PASSWORD")
TOTP_SECRET = os.getenv("TOTP_SECRET")

# Session-only RAM credential store (never written to disk or DB)
session_creds        = None
active_session_token = None
session_auth_tokens  = {}

class SessionLoginRequest(BaseModel):
    api_key: str = ""
    client_id: str = ""
    password: str = ""
    totp_secret: str = ""
    use_env: bool = False

# ─────────────────────────────────────────────
# SUPPORTED STOCKS & INDICES (NSE ANGEL ONE)
# ─────────────────────────────────────────────

SUPPORTED_SYMBOLS = {
    "SBIN":       {"symbol": "SBIN",       "name": "State Bank of India",       "token": "3045",     "exchange": "NSE", "type": "EQUITY"},
    "RELIANCE":   {"symbol": "RELIANCE",   "name": "Reliance Industries",       "token": "2885",     "exchange": "NSE", "type": "EQUITY"},
    "TCS":        {"symbol": "TCS",        "name": "Tata Consultancy Services", "token": "11536",    "exchange": "NSE", "type": "EQUITY"},
    "INFY":       {"symbol": "INFY",       "name": "Infosys Ltd",               "token": "1594",     "exchange": "NSE", "type": "EQUITY"},
    "HDFCBANK":   {"symbol": "HDFCBANK",   "name": "HDFC Bank",                 "token": "1333",     "exchange": "NSE", "type": "EQUITY"},
    "TATAMOTORS": {"symbol": "TATAMOTORS", "name": "Tata Motors",               "token": "3456",     "exchange": "NSE", "type": "EQUITY"},
    "ICICIBANK":  {"symbol": "ICICIBANK",  "name": "ICICI Bank",                "token": "4963",     "exchange": "NSE", "type": "EQUITY"},
    "ITC":        {"symbol": "ITC",        "name": "ITC Ltd",                   "token": "1660",     "exchange": "NSE", "type": "EQUITY"},
    "BHARTIARTL": {"symbol": "BHARTIARTL", "name": "Bharti Airtel",             "token": "10604",    "exchange": "NSE", "type": "EQUITY"},
    "LT":         {"symbol": "LT",         "name": "Larsen & Toubro",           "token": "11483",    "exchange": "NSE", "type": "EQUITY"},
    "KOTAKBANK":  {"symbol": "KOTAKBANK",  "name": "Kotak Mahindra Bank",       "token": "1922",     "exchange": "NSE", "type": "EQUITY"},
    "AXISBANK":   {"symbol": "AXISBANK",   "name": "Axis Bank",                 "token": "5900",     "exchange": "NSE", "type": "EQUITY"},
    "MARUTI":     {"symbol": "MARUTI",     "name": "Maruti Suzuki",             "token": "10999",    "exchange": "NSE", "type": "EQUITY"},
    "BAJFINANCE": {"symbol": "BAJFINANCE", "name": "Bajaj Finance",             "token": "317",      "exchange": "NSE", "type": "EQUITY"},
    "TATASTEEL":  {"symbol": "TATASTEEL",  "name": "Tata Steel",                "token": "3499",     "exchange": "NSE", "type": "EQUITY"},
    "WIPRO":      {"symbol": "WIPRO",      "name": "Wipro Ltd",                 "token": "3787",     "exchange": "NSE", "type": "EQUITY"},
    "HCLTECH":    {"symbol": "HCLTECH",    "name": "HCL Technologies",          "token": "7229",     "exchange": "NSE", "type": "EQUITY"},
    "SUNPHARMA":  {"symbol": "SUNPHARMA",  "name": "Sun Pharmaceutical",        "token": "3351",     "exchange": "NSE", "type": "EQUITY"},
    "TITAN":      {"symbol": "TITAN",      "name": "Titan Company",             "token": "3506",     "exchange": "NSE", "type": "EQUITY"},
    "ADANIENT":   {"symbol": "ADANIENT",   "name": "Adani Enterprises",         "token": "25",       "exchange": "NSE", "type": "EQUITY"},
    "ASIANPAINT": {"symbol": "ASIANPAINT", "name": "Asian Paints",              "token": "236",      "exchange": "NSE", "type": "EQUITY"},
    "POWERGRID":  {"symbol": "POWERGRID",  "name": "Power Grid Corp",           "token": "14977",    "exchange": "NSE", "type": "EQUITY"},
    "NTPC":       {"symbol": "NTPC",       "name": "NTPC Ltd",                  "token": "11630",    "exchange": "NSE", "type": "EQUITY"},
    "NIFTY":      {"symbol": "NIFTY",      "name": "NIFTY 50 Index",            "token": "99926000", "exchange": "NSE", "type": "INDEX"},
    "BANKNIFTY":  {"symbol": "BANKNIFTY",  "name": "Bank NIFTY Index",          "token": "99926009", "exchange": "NSE", "type": "INDEX"}
}

active_stock_symbol = "SBIN"
switch_stock_event  = threading.Event()
smart_api_obj       = None
engine_running      = False
engine_stop_event   = threading.Event()

# ─────────────────────────────────────────────
# DATABASE
# ─────────────────────────────────────────────

DATABASE_URL = "sqlite:///./trades_2min.db"
engine       = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
paper_trader = PaperTradingEngine(engine)

class AddFundsRequest(BaseModel):
    amount: float

class ResetRequest(BaseModel):
    amount: float = 100000.0

class ToggleAutoTradeRequest(BaseModel):
    enabled: bool

class ManualOrderRequest(BaseModel):
    action: str
    stock: str = "SBIN"
    quantity: int
    price: float = None

class ToggleStockTradingRequest(BaseModel):
    stock: str
    enabled: bool = None

class SquareOffStockRequest(BaseModel):
    stock: str

class SelectStockRequest(BaseModel):
    symbol: str

class Base(DeclarativeBase):
    pass

class TradeSignal(Base):
    __tablename__ = "signals"
    id         = Column(Integer, primary_key=True, index=True)
    time       = Column(String)
    stock      = Column(String)
    type       = Column(String)
    price      = Column(Float)
    target     = Column(Float)
    confidence = Column(Float)
    sentiment  = Column(String)

Base.metadata.create_all(bind=engine)

# ─────────────────────────────────────────────
# GLOBAL STATE
# ─────────────────────────────────────────────

market_data = {
    "stock":            "SBIN",
    "stock_name":       "State Bank of India",
    "price":            0,
    "signal":           "WAIT",
    "ema20":            0,
    "ema50":            0,
    "rsi":              50,
    "is_vol_spike":     False,
    "current_vol":      0,
    "avg_vol":          0,
    "vwap":             0,
    "pdh":              0,
    "pdl":              0,
    "target":           None,
    "sentiment":        "NEUTRAL",
    "ml_signal":        "WAIT",
    "ml_confidence":    0.0,
    "ml_probs":         {"BUY": 0.33, "SELL": 0.33, "WAIT": 0.34},
    "final_signal":     "WAIT",
    "market_status":    "LIVE",
    "feed_status":      "⚡ WebSocket 2.0 Live",
    "last_updated":     "Initializing...",
    "last_close_price": 0,
    "last_close_time":  "--:--",
    "day_buy":          0,
    "day_sell":         0,
    "error":            None
}

# ─────────────────────────────────────────────
# HELPERS & CANDLE CACHE SHIELD
# ─────────────────────────────────────────────

os.makedirs("data", exist_ok=True)
candle_cache = {}     # {token: {"time": float, "df": pd.DataFrame}}
candle_cooldown = {}  # {token: float} - Cooldown timestamp to prevent Angel One rate limit bans

def get_cached_candles_from_disk(token_str: str):
    file_path = os.path.join("data", f"candles_{token_str}.csv")
    if os.path.exists(file_path):
        try:
            df = pd.read_csv(file_path)
            for col in ["open", "high", "low", "close", "volume"]:
                if col in df.columns:
                    df[col] = df[col].astype(float)
            return df
        except Exception:
            return None
    return None

def save_candles_to_disk(token_str: str, df: pd.DataFrame):
    if df is not None and not df.empty:
        try:
            file_path = os.path.join("data", f"candles_{token_str}.csv")
            df.to_csv(file_path, index=False)
        except Exception:
            pass

def login_smart_api(api_key=None, client_id=None, password=None, totp_secret=None):
    ak = api_key or (session_creds or {}).get("api_key") or API_KEY
    cid = client_id or (session_creds or {}).get("client_id") or CLIENT_ID
    pwd = password or (session_creds or {}).get("password") or PASSWORD
    totp = totp_secret or (session_creds or {}).get("totp_secret") or TOTP_SECRET

    if not all([ak, cid, pwd, totp]):
        print("⚠️ Missing Angel One credentials for login")
        return None, {}, False

    try:
        obj     = SmartConnect(api_key=ak)
        otp     = pyotp.TOTP(totp).now()
        session = obj.generateSession(cid, pwd, otp)
        if not session.get("status"):
            print("❌ Login Failed")
            return None, {}, False
        session_data = session.get("data", {})
        tokens = {
            "jwt_token": session_data.get("jwtToken", ""),
            "feed_token": session_data.get("feedToken", ""),
            "api_key": ak,
            "client_id": cid
        }
        print("✅ Logged into Angel One (Auth & Feed Tokens acquired)")
        return obj, tokens, True
    except Exception as e:
        print(f"🚨 Login Error: {e}")
        return None, {}, False


def fetch_candles(obj, token: str = "3045", exchange: str = "NSE", days_back: int = 5, symbol: str = None):
    """
    Fetches historical candles with persistent disk caching
    and auto-cooldown protection against Angel One rate limits.
    """
    token_str = str(token)
    now_ts = time.time()

    # 1. In-memory cache: reuse if fetched within last 60s
    if token_str in candle_cache:
        cached = candle_cache[token_str]
        if now_ts - cached["time"] < 60:
            return cached["df"].copy()

    # 2. Check active cooldown
    if token_str in candle_cooldown and now_ts < candle_cooldown[token_str]:
        if token_str in candle_cache:
            return candle_cache[token_str]["df"].copy()
        disk_df = get_cached_candles_from_disk(token_str)
        if disk_df is not None and not disk_df.empty:
            candle_cache[token_str] = {"time": now_ts, "df": disk_df}
            return disk_df.copy()

    # 3. Call Angel One SmartAPI
    try:
        now = datetime.now()
        res = obj.getCandleData({
            "exchange":    exchange,
            "symboltoken": token_str,
            "interval":    "ONE_MINUTE",
            "fromdate":    (now - timedelta(days=days_back)).strftime("%Y-%m-%d %H:%M"),
            "todate":      now.strftime("%Y-%m-%d %H:%M")
        })
        if res and res.get("data"):
            df = pd.DataFrame(
                res["data"],
                columns=["time", "open", "high", "low", "close", "volume"]
            )
            df[["open", "high", "low", "close", "volume"]] = \
                df[["open", "high", "low", "close", "volume"]].astype(float)
            candle_cache[token_str] = {"time": now_ts, "df": df}
            save_candles_to_disk(token_str, df)
            return df
    except Exception as e:
        err_msg = str(e)
        if "exceeding access rate" in err_msg or "429" in err_msg:
            # Set cooldown for 60 seconds to protect account
            candle_cooldown[token_str] = now_ts + 60
            print(f"⏳ Angel One API rate limit for token {token_str}. Serving from cache (cooling down 60s)...")
        else:
            print(f"🚨 Candle Fetch Notice for token {token_str}: {e}")

    # 4. Fallback to memory or disk cache
    if token_str in candle_cache:
        return candle_cache[token_str]["df"].copy()

    disk_df = get_cached_candles_from_disk(token_str)
    if disk_df is not None and not disk_df.empty:
        print(f"📦 Loaded candles for token {token_str} from persistent disk cache")
        candle_cache[token_str] = {"time": now_ts, "df": disk_df}
        return disk_df.copy()

    # 5. Bootstrap fallback via Yahoo Finance if Angel One rate limit blocks boot
    try:
        sym_name = symbol or SUPPORTED_SYMBOLS.get(token_str, {}).get("symbol", "SBIN")
        yf_ticker = "^NSEI" if sym_name == "NIFTY" else ("^NSEBANK" if sym_name == "BANKNIFTY" else f"{sym_name}.NS")
        import yfinance as yf
        y_df = yf.download(yf_ticker, period="2d", interval="1m", progress=False)
        if y_df is not None and not y_df.empty:
            if isinstance(y_df.columns, pd.MultiIndex):
                y_df.columns = [col[0].lower() for col in y_df.columns]
            else:
                y_df.columns = [col.lower() for col in y_df.columns]
            y_df = y_df.reset_index()
            time_col = "Datetime" if "Datetime" in y_df.columns else y_df.columns[0]
            y_df["time"] = y_df[time_col].astype(str)
            needed_cols = ["time", "open", "high", "low", "close", "volume"]
            avail_cols = [c for c in needed_cols if c in y_df.columns]
            if len(avail_cols) == 6:
                clean_df = y_df[needed_cols].copy()
                for c in ["open", "high", "low", "close", "volume"]:
                    clean_df[c] = clean_df[c].astype(float)
                candle_cache[token_str] = {"time": now_ts, "df": clean_df}
                save_candles_to_disk(token_str, clean_df)
                print(f"📡 Bootstrapped historical candles for {sym_name} via Yahoo Finance fallback")
                return clean_df
    except Exception:
        pass

    return None


def combine_signals(rule_signal: str, ml_signal: str, ml_confidence: float, ml_probs: dict, sentiment: str) -> str:
    """
    ML-Driven Decision Engine:
    - The ML model drives market direction based on statistical edge.
    - News sentiment acts as an intelligent safety filter.
    - Technical indicators provide momentum/trend validation.
    """
    p_buy  = ml_probs.get("BUY", 0.0)
    p_sell = ml_probs.get("SELL", 0.0)

    # 1. Primary: ML predicts direction with conviction (>= 40% in a 3-class system)
    if ml_signal == "BUY" and ml_confidence >= 0.40:
        if sentiment == "NEGATIVE":
            return "WAIT"  # Suppressed by negative news
        return "BUY"

    if ml_signal == "SELL" and ml_confidence >= 0.40:
        if sentiment == "POSITIVE":
            return "WAIT"  # Suppressed by positive news
        return "SELL"

    # 2. Secondary: Technical rule signal supported by favorable ML probability
    if rule_signal == "BUY" and (p_buy >= p_sell or ml_signal == "BUY"):
        if sentiment != "NEGATIVE":
            return "BUY"

    if rule_signal == "SELL" and (p_sell >= p_buy or ml_signal == "SELL"):
        if sentiment != "POSITIVE":
            return "SELL"

    return "WAIT"


def get_day_summary(stock: str = "SBIN"):
    """Count today's BUY and SELL signals from DB for active stock."""
    try:
        db        = SessionLocal()
        today_str = datetime.now().strftime("%Y-%m-%d")
        buy_count = db.query(TradeSignal).filter(
            TradeSignal.time.like(f"{today_str}%"),
            TradeSignal.stock == stock,
            TradeSignal.type == "BUY"
        ).count()
        sell_count = db.query(TradeSignal).filter(
            TradeSignal.time.like(f"{today_str}%"),
            TradeSignal.stock == stock,
            TradeSignal.type == "SELL"
        ).count()
        db.close()
        return buy_count, sell_count
    except Exception as e:
        print(f"🚨 Day summary error: {e}")
        return 0, 0

# ─────────────────────────────────────────────
# MAIN BOT ENGINE LOOP
# ─────────────────────────────────────────────

def update_market_data_loop():
    global market_data, active_stock_symbol, smart_api_obj, engine_running, session_auth_tokens

    engine_running = True
    market_data["error"] = None
    market_data["last_updated"] = "Starting Live Engine..."
    print("🚀 AlphaBot Market Engine Started...")

    if smart_api_obj is not None and session_auth_tokens.get("jwt_token"):
        obj, auth_tokens, success = smart_api_obj, session_auth_tokens, True
    else:
        obj, auth_tokens, success = login_smart_api()
        if success:
            smart_api_obj = obj
            session_auth_tokens = auth_tokens

    if not success:
        market_data["error"] = "Login Failed. Check credentials."
        engine_running = False
        return

    # Start live sub-second streaming
    streamer = None
    if auth_tokens.get("jwt_token") and auth_tokens.get("feed_token"):
        streamer = AngelOneLiveStreamer(
            auth_token=auth_tokens["jwt_token"],
            api_key=auth_tokens.get("api_key") or API_KEY,
            client_code=auth_tokens.get("client_id") or CLIENT_ID,
            feed_token=auth_tokens["feed_token"]
        )
        def on_live_tick(tick):
            active_meta = SUPPORTED_SYMBOLS.get(active_stock_symbol, {})
            if tick.get("token") == str(active_meta.get("token")):
                live_p = tick.get("price")
                if live_p and live_p > 0:
                    market_data["price"] = live_p
                    paper_trader.check_exits(live_p, stock=active_stock_symbol)

        streamer.register_callback(on_live_tick)
        streamer.start()

    current_loaded_symbol = None
    ml_model, ml_encoder  = None, None
    sentiment             = "NEUTRAL"
    last_sentiment_fetch  = datetime.min
    loop_count            = 0

    while not engine_stop_event.is_set():
        try:
            curr_sym = active_stock_symbol
            sym_meta = SUPPORTED_SYMBOLS.get(curr_sym, SUPPORTED_SYMBOLS["SBIN"])
            curr_token = sym_meta["token"]
            curr_exchange = sym_meta["exchange"]

            now               = datetime.now()
            current_time      = now.time()
            current_hhmm      = now.strftime("%H:%M")
            current_full_time = now.strftime("%Y-%m-%d %H:%M:%S")
            weekday           = now.weekday()

            market_open  = datetime.strptime("09:15", "%H:%M").time()
            market_close = datetime.strptime("15:30", "%H:%M").time()

            # ── If user switched to another stock/index, load historical candles & retrain ML ──
            if curr_sym != current_loaded_symbol:
                print(f"⚡ Switched asset to {curr_sym} ({sym_meta['name']}) [Token {curr_token}]")
                market_data["stock"] = curr_sym
                market_data["stock_name"] = sym_meta["name"]
                market_data["last_updated"] = f"Loading {curr_sym} data..."

                hist_df = fetch_candles(obj, token=curr_token, exchange=curr_exchange, days_back=5, symbol=curr_sym)
                if hist_df is not None and not hist_df.empty:
                    hist_df = compute_indicators(hist_df)
                    ml_model, ml_encoder = auto_train_if_needed(hist_df, symbol=curr_sym)
                    print(f"✅ ML Model trained for {curr_sym}")

                    # Populate latest metrics so UI shows real values even when market is closed
                    last_row = hist_df.iloc[-1]
                    last_close = round(float(last_row["close"]), 2)
                    market_data["price"] = last_close
                    market_data["last_close_price"] = last_close
                    market_data["ema20"] = round(float(last_row.get("ema20", 0)), 2)
                    market_data["ema50"] = round(float(last_row.get("ema50", 0)), 2)
                    market_data["rsi"] = round(float(last_row.get("rsi", 50)), 2)
                    market_data["current_vol"] = int(last_row.get("volume", 0))
                    market_data["avg_vol"] = int(last_row.get("avg_volume", 0))
                    market_data["vwap"] = round(float(last_row.get("vwap", 0)), 2)
                    market_data["pdh"] = round(float(last_row.get("pdh", 0)), 2)
                    market_data["pdl"] = round(float(last_row.get("pdl", 0)), 2)

                    feat_row = get_feature_row(hist_df)
                    s_ml, conf_ml, probs_ml = predict_signal(feat_row, ml_model, ml_encoder)
                    market_data["ml_signal"] = s_ml
                    market_data["ml_confidence"] = conf_ml
                    market_data["ml_probs"] = probs_ml
                    market_data["paper_summary"] = paper_trader.get_portfolio(last_close, stock=curr_sym)
                else:
                    print(f"⚠️ Could not fetch history for {curr_sym}")
                    if ml_model is None:
                        ml_model, ml_encoder = load_model(curr_sym)

                sentiment = get_news_sentiment(curr_sym)
                last_sentiment_fetch = now
                current_loaded_symbol = curr_sym

                if streamer:
                    streamer.subscribe(curr_token)

            # ── Market Closed ──
            if weekday >= 5 or current_time < market_open or current_time > market_close:
                buy_count, sell_count = get_day_summary(curr_sym)

                mins_since = (now - last_sentiment_fetch).total_seconds() / 60
                if mins_since >= 120:
                    sentiment            = get_news_sentiment(curr_sym)
                    last_sentiment_fetch = now

                market_data["market_status"] = "CLOSED"
                market_data["signal"]        = "WAIT"
                market_data["final_signal"]  = "WAIT"
                market_data["error"]         = None
                market_data["sentiment"]     = sentiment
                market_data["day_buy"]       = buy_count
                market_data["day_sell"]      = sell_count

                if market_data["price"] > 0:
                    market_data["last_close_price"] = market_data["price"]
                    market_data["last_close_time"]  = current_hhmm
                    market_data["last_updated"]     = f"Closed at {market_data['last_close_time']}"

                # Sleep or wake immediately on stock switch
                switch_stock_event.wait(timeout=300)
                switch_stock_event.clear()
                continue

            # ── Market Open ──
            market_data["market_status"] = "LIVE"
            market_data["error"]         = None

            mins_since_sentiment = (now - last_sentiment_fetch).total_seconds() / 60
            if mins_since_sentiment >= 30:
                sentiment            = get_news_sentiment(curr_sym)
                last_sentiment_fetch = now

            df = fetch_candles(obj, token=curr_token, exchange=curr_exchange, days_back=2, symbol=curr_sym)

            if df is not None and not df.empty:
                df     = compute_indicators(df)
                latest = df.iloc[-1]

                rule_signal, target                 = generate_signal(df, sentiment)
                feature_row                         = get_feature_row(df)
                ml_signal, ml_confidence, ml_probs = predict_signal(feature_row, ml_model, ml_encoder)
                final_signal                        = combine_signals(rule_signal, ml_signal, ml_confidence, ml_probs, sentiment)

                # Periodic retraining
                loop_count += 1
                if loop_count % 50 == 0:
                    fresh_df = fetch_candles(obj, token=curr_token, exchange=curr_exchange, days_back=5, symbol=curr_sym)
                    if fresh_df is not None:
                        fresh_df = compute_indicators(fresh_df)
                        from core.ml_model import train_model
                        ml_model, ml_encoder, _ = train_model(fresh_df, symbol=curr_sym)

                current_price = round(float(latest["close"]), 2)
                if streamer:
                    live_tick = streamer.get_latest_tick(curr_token)
                    if live_tick and live_tick.get("price"):
                        current_price = live_tick["price"]

                # ── 3:15 PM MIS Intraday Auto Square-Off ──
                if current_time >= datetime.strptime("15:15", "%H:%M").time():
                    square_offs = paper_trader.auto_square_off_intraday(current_price, stock=curr_sym, timestamp=current_full_time)
                    for so in square_offs:
                        print(f"⏰ 3:15 PM Square-Off: {so['stock']} @ ₹{so['price']} | Net P&L: ₹{so['net_pnl']}")

                # ── Check Target or Stop-Loss Exits ──
                exits = paper_trader.check_exits(current_price, stock=curr_sym, timestamp=current_full_time)
                for ex in exits:
                    print(f"🎯 Paper Trade Auto-Exit: {ex['reason']} on {ex['stock']} @ ₹{ex['price']} | Net P&L: ₹{ex.get('net_pnl', ex.get('pnl', 0))}")

                # ── Save to DB & Execute Paper Trade on New Signal (Before 3:15 PM) ──
                if final_signal != "WAIT" and final_signal != market_data.get("final_signal"):
                    db = SessionLocal()
                    db.add(TradeSignal(
                        time       = current_full_time,
                        stock      = curr_sym,
                        type       = final_signal,
                        price      = current_price,
                        target     = target,
                        confidence = ml_confidence,
                        sentiment  = sentiment
                    ))
                    db.commit()
                    db.close()

                    if current_time < datetime.strptime("15:15", "%H:%M").time() or final_signal == "SELL":
                        trade_res = paper_trader.execute_signal(
                            signal        = final_signal,
                            stock         = curr_sym,
                            current_price = current_price,
                            target        = target,
                            timestamp     = current_full_time
                        )
                        if trade_res.get("status") == "EXECUTED":
                            print(f"💼 Paper Trade Executed: {trade_res['action']} {trade_res['quantity']} {trade_res['stock']} @ ₹{trade_res['price']}")

                # Update live dashboard state
                paper_summary = paper_trader.get_portfolio(current_price, stock=curr_sym)
                market_data.update({
                    "stock":            curr_sym,
                    "stock_name":       sym_meta["name"],
                    "price":            current_price,
                    "last_close_price": current_price,
                    "last_close_time":  current_hhmm,
                    "ema20":            round(float(latest.get("ema20", 0)), 2),
                    "ema50":            round(float(latest.get("ema50", 0)), 2),
                    "rsi":              round(float(latest.get("rsi", 50)), 2),
                    "current_vol":      int(latest["volume"]),
                    "avg_vol":          int(latest.get("avg_volume", 0)),
                    "vwap":             round(float(latest.get("vwap", 0)), 2),
                    "pdh":              round(float(latest.get("pdh", 0)), 2),
                    "pdl":              round(float(latest.get("pdl", 0)), 2),
                    "is_vol_spike":     bool(latest["volume"] > latest.get("avg_volume", 0) * 1.2),
                    "signal":           rule_signal,
                    "ml_signal":        ml_signal,
                    "ml_confidence":    ml_confidence,
                    "ml_probs":         ml_probs,
                    "final_signal":     final_signal,
                    "target":           target,
                    "sentiment":        sentiment,
                    "last_updated":     current_hhmm,
                    "paper_summary":    paper_summary
                })

                print(
                    f"✅ [{curr_sym}] {current_hhmm} | "
                    f"₹{current_price} | "
                    f"Rule: {rule_signal} | "
                    f"ML: {ml_signal} ({ml_confidence*100:.0f}%) | "
                    f"Final: {final_signal} | "
                    f"Sentiment: {sentiment}"
                )

            else:
                if streamer:
                    live_tick = streamer.get_latest_tick(curr_token)
                    if live_tick and live_tick.get("price"):
                        market_data["price"] = live_tick["price"]
                market_data["last_updated"] = f"{current_hhmm} (Live Stream)"

            # Wait for next 1-minute candle or wake up immediately if user switches stock
            switch_stock_event.wait(timeout=60)
            switch_stock_event.clear()

        except Exception as e:
            print(f"🚨 Engine Loop Error: {e}")
            market_data["error"] = str(e)
            switch_stock_event.wait(timeout=10)
            switch_stock_event.clear()

    if streamer:
        try:
            streamer.stop_requested = True
        except Exception:
            pass
    engine_running = False
    market_data["last_updated"] = "Engine Stopped (RAM Saved)"
    print("⏹️ AlphaBot Market Engine Stopped.")

# ─────────────────────────────────────────────
# FASTAPI APP
# ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Lazy-start: do NOT log into Angel One or train ML on boot to save RAM & creds
    yield

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

def _is_session_authorized(x_session_token: str = None) -> bool:
    if active_session_token is None:
        return all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET])
    return x_session_token == active_session_token

@app.get("/auth/status")
def get_auth_status(x_session_token: str = Header(default=None)):
    has_env = bool(all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET]))
    authed = bool(smart_api_obj is not None and active_session_token and x_session_token == active_session_token)
    return {
        "authenticated": authed,
        "has_env_creds": has_env,
        "session_active": bool(active_session_token is not None)
    }

@app.post("/auth/login")
def session_login(req: SessionLoginRequest):
    global smart_api_obj, session_creds, active_session_token, session_auth_tokens
    if req.use_env:
        ak, cid, pwd, totp = API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET
    else:
        ak, cid, pwd, totp = req.api_key.strip(), req.client_id.strip(), req.password.strip(), req.totp_secret.strip()

    if not all([ak, cid, pwd, totp]):
        return {"success": False, "message": "Please enter all 4 Angel One fields (API Key, Client ID, Password, TOTP Secret)."}

    obj, tokens, success = login_smart_api(ak, cid, pwd, totp)
    if not success or obj is None:
        return {"success": False, "message": "Angel One login failed. Check your API Key, Client ID, Password, or TOTP Secret."}

    smart_api_obj = obj
    session_auth_tokens = tokens
    session_creds = {"api_key": ak, "client_id": cid, "password": pwd, "totp_secret": totp}
    active_session_token = secrets.token_urlsafe(24)
    return {
        "success": True,
        "session_token": active_session_token,
        "message": "✅ Logged into Angel One for this browser session only (RAM-only)."
    }

@app.post("/auth/logout")
def session_logout(token: str = None, x_session_token: str = Header(default=None)):
    global smart_api_obj, session_creds, active_session_token, session_auth_tokens, engine_running
    provided = x_session_token or token
    if active_session_token and provided and provided != active_session_token:
        return {"success": False, "message": "Invalid session token"}

    engine_stop_event.set()
    switch_stock_event.set()
    engine_running = False
    smart_api_obj = None
    session_creds = None
    session_auth_tokens = {}
    active_session_token = None
    market_data["last_updated"] = "Session Wiped (Logged Out)"
    print("🔒 Session logged out and all credentials wiped from RAM.")
    return {"success": True, "message": "Session wiped from RAM."}

@app.get("/engine/status")
def get_engine_status():
    return {
        "running": engine_running,
        "market_status": market_data.get("market_status", "IDLE"),
        "last_updated": market_data.get("last_updated", "Idle (Click Start)")
    }

@app.post("/engine/start")
def start_engine(x_session_token: str = Header(default=None)):
    global engine_running
    if not _is_session_authorized(x_session_token):
        return {"success": False, "message": "Please log in first to start the Live Engine."}
    if engine_running:
        return {"success": True, "running": True, "message": "Live Engine is already running."}
    engine_stop_event.clear()
    switch_stock_event.clear()
    threading.Thread(target=update_market_data_loop, daemon=True).start()
    return {"success": True, "running": True, "message": "Live Engine started!"}

@app.post("/engine/stop")
def stop_engine():
    global engine_running
    engine_stop_event.set()
    switch_stock_event.set()
    engine_running = False
    market_data["last_updated"] = "Engine Stopped (RAM Saved)"
    return {"success": True, "running": False, "message": "Live Engine stopped. RAM & credentials are idle."}

# ─────────────────────────────────────────────
# STOCK SELECTOR ENDPOINTS
# ─────────────────────────────────────────────

@app.get("/stocks")
def get_supported_stocks():
    return {
        "active": active_stock_symbol,
        "stocks": list(SUPPORTED_SYMBOLS.values())
    }

@app.post("/stock/select")
def select_stock(req: SelectStockRequest):
    global active_stock_symbol
    sym = req.symbol.upper().strip()
    if sym not in SUPPORTED_SYMBOLS:
        return {"success": False, "message": f"Asset {sym} not found in supported symbols"}

    active_stock_symbol = sym
    market_data["stock"] = sym
    market_data["stock_name"] = SUPPORTED_SYMBOLS[sym]["name"]
    market_data["last_updated"] = f"Analyzing {sym}..."
    switch_stock_event.set() # Wake up engine immediately
    return {"success": True, "active": sym, "message": f"Switched to {sym}! Running live analysis..."}

# ─────────────────────────────────────────────
# SIGNAL & CORE ENDPOINTS
# ─────────────────────────────────────────────

@app.get("/signal")
def get_signal():
    return market_data

@app.get("/chart-data")
def get_chart_data():
    sym_meta = SUPPORTED_SYMBOLS.get(active_stock_symbol, SUPPORTED_SYMBOLS["SBIN"])
    curr_token = str(sym_meta["token"])
    df = None
    if curr_token in candle_cache:
        df = candle_cache[curr_token]["df"].copy()
    else:
        df = get_cached_candles_from_disk(curr_token)

    if df is None or df.empty:
        return {
            "symbol": active_stock_symbol,
            "candles": [],
            "pdh": 0.0,
            "pdl": 0.0,
            "vwap": 0.0,
            "live_price": market_data.get("price") or 0.0
        }

    try:
        df = compute_indicators(df)
        latest = df.iloc[-1]
        recent = df.tail(60) # Latest 60 1-minute candles
        candles = []
        for _, row in recent.iterrows():
            candles.append({
                "time": str(row["time"]),
                "open": round(float(row["open"]), 2),
                "high": round(float(row["high"]), 2),
                "low": round(float(row["low"]), 2),
                "close": round(float(row["close"]), 2),
                "volume": int(row["volume"]),
                "vwap": round(float(row.get("vwap", 0)), 2)
            })

        live_p = market_data.get("price")
        if live_p and candles:
            candles[-1]["close"] = live_p
            if live_p > candles[-1]["high"]:
                candles[-1]["high"] = live_p
            if live_p < candles[-1]["low"]:
                candles[-1]["low"] = live_p

        return {
            "symbol": active_stock_symbol,
            "candles": candles,
            "pdh": round(float(latest.get("pdh", 0)), 2),
            "pdl": round(float(latest.get("pdl", 0)), 2),
            "vwap": round(float(latest.get("vwap", 0)), 2),
            "live_price": live_p or round(float(latest["close"]), 2)
        }
    except Exception as e:
        return {"symbol": active_stock_symbol, "candles": [], "pdh": 0, "pdl": 0, "vwap": 0, "error": str(e)}

@app.get("/sentiment")
def get_sentiment():
    return {"sentiment": market_data["sentiment"]}

@app.get("/history")
def get_history(stock: str = None):
    db = SessionLocal()
    query = db.query(TradeSignal)
    target_stock = stock or active_stock_symbol
    if target_stock:
        query = query.filter(TradeSignal.stock == target_stock)
    trades = query.order_by(TradeSignal.id.desc()).all()
    db.close()
    return [
        {
            "time":       t.time,
            "stock":      t.stock,
            "type":       t.type,
            "price":      t.price,
            "target":     t.target,
            "confidence": t.confidence,
            "sentiment":  t.sentiment
        }
        for t in trades
    ]

@app.get("/health")
def health_check():
    return {
        "status":        "ok",
        "market_status": market_data["market_status"],
        "stock":         market_data["stock"],
        "last_updated":  market_data["last_updated"],
        "error":         market_data["error"]
    }

# ─────────────────────────────────────────────
# PAPER TRADING ENDPOINTS
# ─────────────────────────────────────────────

@app.get("/paper/summary")
def get_paper_summary():
    curr_price = market_data.get("price") or market_data.get("last_close_price") or 0.0
    return paper_trader.get_portfolio(curr_price, stock=active_stock_symbol)

@app.get("/paper/history")
def get_paper_history():
    return paper_trader.get_trade_history()

@app.post("/paper/add-funds")
def add_paper_funds(req: AddFundsRequest):
    return paper_trader.add_funds(req.amount)

@app.post("/paper/reset")
def reset_paper_account(req: ResetRequest = ResetRequest()):
    return paper_trader.reset_account(req.amount)

@app.post("/paper/toggle")
def toggle_auto_trade(req: ToggleAutoTradeRequest):
    return paper_trader.set_auto_trade(req.enabled)

@app.post("/paper/manual-order")
def manual_paper_order(req: ManualOrderRequest):
    target_stock = req.stock or active_stock_symbol
    curr_price = req.price or market_data.get("price") or market_data.get("last_close_price") or 0.0
    if curr_price <= 0:
        return {"success": False, "message": "Live market price not currently available"}
    return paper_trader.manual_order(req.action, target_stock, req.quantity, curr_price)

@app.post("/paper/toggle-stock")
def toggle_stock_trading(req: ToggleStockTradingRequest):
    return paper_trader.toggle_stock_trading(req.stock, req.enabled)

@app.post("/paper/square-off")
def square_off_stock(req: SquareOffStockRequest):
    curr_price = None
    if req.stock.upper() == active_stock_symbol:
        curr_price = market_data.get("price") or market_data.get("last_close_price")
    return paper_trader.square_off_stock(req.stock, current_price=curr_price)

@app.get("/backtest/nifty-orb")
def backtest_nifty_orb(target_pts: float = 100.0, sl_pts: float = 50.0, use_vwap: bool = False, refresh: bool = False, x_session_token: str = Header(default=None)):
    global smart_api_obj
    if not _is_session_authorized(x_session_token):
        return {"success": False, "error": "Please log in first."}
    obj = smart_api_obj
    if obj is None:
        obj, _, _ = login_smart_api()
        if obj is not None:
            smart_api_obj = obj
    return run_nifty_orb_backtest(
        obj=obj,
        target_pts=target_pts,
        sl_pts=sl_pts,
        use_vwap=use_vwap,
        force_refresh=refresh
    )

@app.get("/option-chain")
def option_chain_endpoint(symbol: str = "NIFTY", expiry: str = None, x_session_token: str = Header(default=None)):
    global smart_api_obj
    if not _is_session_authorized(x_session_token):
        return {"success": False, "error": "Please log in first."}
    obj = smart_api_obj
    if obj is None:
        obj, _, _ = login_smart_api()
        if obj is not None:
            smart_api_obj = obj
    return get_option_chain_data(
        symbol=symbol,
        expiry=expiry,
        obj=obj,
        supported_symbols=SUPPORTED_SYMBOLS
    )

# ─────────────────────────────────────────────
# SERVE BUILT REACT FRONTEND (SINGLE-URL DEPLOY)
# ─────────────────────────────────────────────

FRONTEND_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "dist")
FRONTEND_ASSETS = os.path.join(FRONTEND_DIST, "assets")
if os.path.isdir(FRONTEND_ASSETS):
    app.mount("/assets", StaticFiles(directory=FRONTEND_ASSETS), name="assets")

@app.get("/")
def serve_frontend():
    index_path = os.path.join(FRONTEND_DIST, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"status": "AlphaBot Pro API running", "docs": "/docs"}

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8001))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
