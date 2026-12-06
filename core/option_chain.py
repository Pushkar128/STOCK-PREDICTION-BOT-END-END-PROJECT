# core/option_chain.py
"""
Live NSE Option Chain & Option Budget/Lot Calculator helper (₹0 cost).
Tries NSE India live option-chain endpoint first, with Angel One SmartAPI / Yahoo Finance
spot + Black-Scholes fair-value fallback so it works on cloud IPs & weekends too.
"""

import math
import time
import requests
from datetime import datetime, timedelta

# Current standard NSE F&O Lot Sizes (used for capital & P&L budget calculations)
NSE_LOT_SIZES = {
    "NIFTY": 75,
    "BANKNIFTY": 30,
    "SBIN": 750,
    "RELIANCE": 500,
    "TCS": 175,
    "INFY": 400,
    "HDFCBANK": 550,
    "TATAMOTORS": 550,
    "ICICIBANK": 700,
    "ITC": 1600,
    "BHARTIARTL": 475,
    "LT": 150,
    "KOTAKBANK": 400,
    "AXISBANK": 625,
    "MARUTI": 50,
    "BAJFINANCE": 125,
    "TATASTEEL": 5500,
    "WIPRO": 3000,
    "HCLTECH": 350,
    "SUNPHARMA": 350,
    "TITAN": 175,
    "ADANIENT": 300,
    "ASIANPAINT": 200,
    "POWERGRID": 1800,
    "NTPC": 1500,
}

STRIKE_STEPS = {
    "NIFTY": 50,
    "BANKNIFTY": 100,
    "MARUTI": 100,
    "BAJFINANCE": 100,
    "TCS": 50,
    "LT": 50,
    "TITAN": 50,
    "ADANIENT": 50,
    "ASIANPAINT": 50,
}


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs_price(spot: float, strike: float, t_years: float, r: float, sigma: float, is_call: bool) -> float:
    if spot <= 0 or strike <= 0 or t_years <= 0 or sigma <= 0:
        intrinsic = max(0.0, spot - strike) if is_call else max(0.0, strike - spot)
        return round(intrinsic, 2)
    d1 = (math.log(spot / strike) + (r + 0.5 * sigma * sigma) * t_years) / (sigma * math.sqrt(t_years))
    d2 = d1 - sigma * math.sqrt(t_years)
    if is_call:
        val = spot * _norm_cdf(d1) - strike * math.exp(-r * t_years) * _norm_cdf(d2)
    else:
        val = strike * math.exp(-r * t_years) * _norm_cdf(-d2) - spot * _norm_cdf(-d1)
    return round(max(0.05, val), 2)


def _get_strike_step(symbol: str, spot: float) -> float:
    if symbol in STRIKE_STEPS:
        return STRIKE_STEPS[symbol]
    if spot >= 5000:
        return 50.0
    if spot >= 2000:
        return 20.0
    if spot >= 500:
        return 10.0
    if spot >= 200:
        return 5.0
    return 2.5


def fetch_nse_live_option_chain(symbol: str, expiry: str = None) -> dict | None:
    """Attempts to fetch live NSE Option Chain JSON from nseindia.com."""
    sym = symbol.upper().strip()
    is_index = sym in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")
    url = (
        f"https://www.nseindia.com/api/option-chain-indices?symbol={sym}"
        if is_index
        else f"https://www.nseindia.com/api/option-chain-equities?symbol={sym}"
    )

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/option-chain",
    }

    try:
        sess = requests.Session()
        sess.get("https://www.nseindia.com", headers=headers, timeout=5)
        resp = sess.get(url, headers=headers, timeout=7)
        if resp.status_code != 200:
            return None
        payload = resp.json()
        records = payload.get("records", {})
        expiries = records.get("expiryDates", [])
        data_rows = records.get("data", [])
        spot = float(records.get("underlyingValue") or 0)
        if not data_rows or spot <= 0:
            return None

        selected_expiry = expiry if (expiry and expiry in expiries) else (expiries[0] if expiries else "")
        filtered = [r for r in data_rows if not selected_expiry or r.get("expiryDate") == selected_expiry]

        # Keep ATM +/- 10 strikes around spot
        filtered.sort(key=lambda r: abs(float(r.get("strikePrice", 0)) - spot))
        near_rows = sorted(filtered[:21], key=lambda r: float(r.get("strikePrice", 0)))

        step = _get_strike_step(sym, spot)
        atm_strike = round(spot / step) * step

        chain = []
        total_ce_oi = 0
        total_pe_oi = 0
        for r in near_rows:
            strike = float(r.get("strikePrice", 0))
            ce = r.get("CE") or {}
            pe = r.get("PE") or {}
            ce_oi = int(ce.get("openInterest") or 0)
            pe_oi = int(pe.get("openInterest") or 0)
            total_ce_oi += ce_oi
            total_pe_oi += pe_oi
            chain.append({
                "strike": strike,
                "is_atm": abs(strike - atm_strike) < (step * 0.5),
                "ce_ltp": round(float(ce.get("lastPrice") or 0), 2),
                "ce_oi": ce_oi,
                "ce_chg_oi": int(ce.get("changeinOpenInterest") or 0),
                "ce_vol": int(ce.get("totalTradedVolume") or 0),
                "ce_iv": round(float(ce.get("impliedVolatility") or 0), 2),
                "pe_ltp": round(float(pe.get("lastPrice") or 0), 2),
                "pe_oi": pe_oi,
                "pe_chg_oi": int(pe.get("changeinOpenInterest") or 0),
                "pe_vol": int(pe.get("totalTradedVolume") or 0),
                "pe_iv": round(float(pe.get("impliedVolatility") or 0), 2),
            })

        pcr = round(total_pe_oi / total_ce_oi, 2) if total_ce_oi > 0 else 1.0
        return {
            "success": True,
            "source": "LIVE NSE OPTION CHAIN",
            "symbol": sym,
            "spot": round(spot, 2),
            "atm_strike": atm_strike,
            "lot_size": NSE_LOT_SIZES.get(sym, 100),
            "expiry": selected_expiry,
            "expiries": expiries[:6],
            "pcr": pcr,
            "total_ce_oi": total_ce_oi,
            "total_pe_oi": total_pe_oi,
            "chain": chain
        }
    except Exception:
        return None


def _get_spot_price_fallback(symbol: str, obj=None, supported_symbols: dict = None) -> float:
    sym = symbol.upper().strip()
    if obj is not None and supported_symbols and sym in supported_symbols:
        try:
            meta = supported_symbols[sym]
            ltp_res = obj.ltpData(meta["exchange"], meta["symbol"], str(meta["token"]))
            if ltp_res and ltp_res.get("data") and ltp_res["data"].get("ltp"):
                return float(ltp_res["data"]["ltp"])
        except Exception:
            pass

    try:
        import yfinance as yf
        yf_ticker = "^NSEI" if sym == "NIFTY" else ("^NSEBANK" if sym == "BANKNIFTY" else f"{sym}.NS")
        hist = yf.Ticker(yf_ticker).history(period="5d")
        if hist is not None and not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass

    return 0.0


def get_option_chain_data(symbol: str = "NIFTY", expiry: str = None, obj=None, supported_symbols: dict = None) -> dict:
    """
    Returns live NSE Option Chain if reachable; otherwise builds an accurate
    ATM +/- 10 strike chain using live spot price + Black-Scholes fair-value premiums.
    """
    sym = symbol.upper().strip()
    live_nse = fetch_nse_live_option_chain(sym, expiry=expiry)
    if live_nse:
        return live_nse

    spot = _get_spot_price_fallback(sym, obj=obj, supported_symbols=supported_symbols)
    if spot <= 0:
        return {
            "success": False,
            "error": f"Could not fetch spot price for {sym} right now."
        }

    step = _get_strike_step(sym, spot)
    atm_strike = round(spot / step) * step
    sigma = 0.14 if sym in ("NIFTY", "BANKNIFTY") else 0.24
    r = 0.065
    t_years = 7.0 / 365.0

    # Next Thursday expiry label
    now = datetime.now()
    days_ahead = (3 - now.weekday()) % 7
    if days_ahead == 0:
        days_ahead = 7
    next_exp = (now + timedelta(days=days_ahead)).strftime("%d-%b-%Y")

    chain = []
    for i in range(-10, 11):
        strike = round(atm_strike + i * step, 2)
        ce_ltp = _bs_price(spot, strike, t_years, r, sigma, is_call=True)
        pe_ltp = _bs_price(spot, strike, t_years, r, sigma, is_call=False)
        chain.append({
            "strike": strike,
            "is_atm": (i == 0),
            "ce_ltp": ce_ltp,
            "ce_oi": 0,
            "ce_chg_oi": 0,
            "ce_vol": 0,
            "ce_iv": round(sigma * 100, 1),
            "pe_ltp": pe_ltp,
            "pe_oi": 0,
            "pe_chg_oi": 0,
            "pe_vol": 0,
            "pe_iv": round(sigma * 100, 1),
        })

    return {
        "success": True,
        "source": "SPOT + BLACK-SCHOLES ESTIMATE (NSE Live Unavailable)",
        "symbol": sym,
        "spot": round(spot, 2),
        "atm_strike": atm_strike,
        "lot_size": NSE_LOT_SIZES.get(sym, 100),
        "expiry": next_exp,
        "expiries": [next_exp],
        "pcr": None,
        "total_ce_oi": 0,
        "total_pe_oi": 0,
        "chain": chain
    }
