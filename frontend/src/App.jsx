// src/App.jsx

import React, { useEffect, useState } from "react";
import axios from "axios";

const BASE_URL =
  typeof window !== "undefined" && window.location.port === "5173"
    ? "http://127.0.0.1:8001"
    : "";

const QUICK_WATCHLIST = [
  { symbol: "SBIN", label: "SBIN" },
  { symbol: "RELIANCE", label: "RELIANCE" },
  { symbol: "TCS", label: "TCS" },
  { symbol: "INFY", label: "INFY" },
  { symbol: "HDFCBANK", label: "HDFCBANK" },
  { symbol: "TATAMOTORS", label: "TATAMOTORS" },
  { symbol: "ICICIBANK", label: "ICICIBANK" },
  { symbol: "NIFTY", label: "📈 NIFTY 50" },
  { symbol: "BANKNIFTY", label: "🏦 BANK NIFTY" }
];

const ALL_NSE_ASSETS = [
  { symbol: "SBIN", name: "State Bank of India", type: "EQUITY" },
  { symbol: "RELIANCE", name: "Reliance Industries", type: "EQUITY" },
  { symbol: "TCS", name: "Tata Consultancy Services", type: "EQUITY" },
  { symbol: "INFY", name: "Infosys Ltd", type: "EQUITY" },
  { symbol: "HDFCBANK", name: "HDFC Bank", type: "EQUITY" },
  { symbol: "TATAMOTORS", name: "Tata Motors", type: "EQUITY" },
  { symbol: "ICICIBANK", name: "ICICI Bank", type: "EQUITY" },
  { symbol: "ITC", name: "ITC Ltd", type: "EQUITY" },
  { symbol: "BHARTIARTL", name: "Bharti Airtel", type: "EQUITY" },
  { symbol: "LT", name: "Larsen & Toubro", type: "EQUITY" },
  { symbol: "KOTAKBANK", name: "Kotak Mahindra Bank", type: "EQUITY" },
  { symbol: "AXISBANK", name: "Axis Bank", type: "EQUITY" },
  { symbol: "MARUTI", name: "Maruti Suzuki", type: "EQUITY" },
  { symbol: "BAJFINANCE", name: "Bajaj Finance", type: "EQUITY" },
  { symbol: "TATASTEEL", name: "Tata Steel", type: "EQUITY" },
  { symbol: "WIPRO", name: "Wipro Ltd", type: "EQUITY" },
  { symbol: "HCLTECH", name: "HCL Technologies", type: "EQUITY" },
  { symbol: "SUNPHARMA", name: "Sun Pharmaceutical", type: "EQUITY" },
  { symbol: "TITAN", name: "Titan Company", type: "EQUITY" },
  { symbol: "ADANIENT", name: "Adani Enterprises", type: "EQUITY" },
  { symbol: "ASIANPAINT", name: "Asian Paints", type: "EQUITY" },
  { symbol: "POWERGRID", name: "Power Grid Corp", type: "EQUITY" },
  { symbol: "NTPC", name: "NTPC Ltd", type: "EQUITY" },
  { symbol: "NIFTY", name: "NIFTY 50 Index", type: "INDEX" },
  { symbol: "BANKNIFTY", name: "Bank NIFTY Index", type: "INDEX" }
];

function App() {
  const [data, setData]                   = useState({
    stock: "SBIN", stock_name: "State Bank of India", price: 0,
    signal: "WAIT", final_signal: "WAIT", ema20: 0, ema50: 0, rsi: 50,
    vwap: 0, pdh: 0, pdl: 0, market_status: "IDLE",
    last_updated: "Idle (Click Start)"
  });
  const [engineRunning, setEngineRunning] = useState(false);
  const [engineLoading, setEngineLoading] = useState(false);
  const [history, setHistory]             = useState([]);
  const [stocksList, setStocksList]       = useState(ALL_NSE_ASSETS);
  const [activeStock, setActiveStock]     = useState("SBIN");
  const [filterDate, setFilterDate]       = useState("");
  const [apiError, setApiError]           = useState(false);
  const [, forceUpdate]                   = useState(0);

  // Paper Trading State
  const [paperData, setPaperData]         = useState(null);
  const [paperHistory, setPaperHistory]   = useState([]);
  const [chartData, setChartData]         = useState(null);
  const [visibleCandles, setVisibleCandles] = useState(45);
  const [hoverCandle, setHoverCandle]     = useState(null);
  const [customFund, setCustomFund]       = useState("50000");
  const [manualQty, setManualQty]         = useState("10");
  const [notice, setNotice]               = useState({ text: "", type: "" });
  const [actionLoading, setActionLoading] = useState(false);

  // 1-Year NIFTY ORB Backtester State
  const [orbResult, setOrbResult]         = useState(null);
  const [orbLoading, setOrbLoading]       = useState(false);
  const [orbTargetPts, setOrbTargetPts]   = useState("100");
  const [orbSlPts, setOrbSlPts]           = useState("50");
  const [orbMonth, setOrbMonth]           = useState("ALL");
  const [orbUseVwap, setOrbUseVwap]       = useState(true);
  const [activeTab, setActiveTab]         = useState("BACKTEST"); // BACKTEST | OPTIONS | LIVE | PAPER | ALL

  // Option Chain & Budget Calculator State (Default: NIFTY)
  const [optSymbol, setOptSymbol]         = useState("NIFTY");
  const [optExpiry, setOptExpiry]         = useState("");
  const [optData, setOptData]             = useState(null);
  const [optLoading, setOptLoading]       = useState(false);
  const [optType, setOptType]             = useState("CE");
  const [optStrike, setOptStrike]         = useState("");
  const [optPremium, setOptPremium]       = useState("120");
  const [optLots, setOptLots]             = useState("1");
  const [optTargetPts, setOptTargetPts]   = useState("30");
  const [optSlPts, setOptSlPts]           = useState("15");
  const [optBudget, setOptBudget]         = useState("15000");

  // Session-Only Auth State (RAM only, never localStorage)
  const [sessionToken, setSessionToken]   = useState(null);
  const [hasEnvCreds, setHasEnvCreds]     = useState(false);
  const [authLoading, setAuthLoading]     = useState(false);
  const [authError, setAuthError]         = useState("");
  const [loginForm, setLoginForm]         = useState({
    api_key: "", client_id: "", password: "", totp_secret: ""
  });

  const handleSessionLogin = async (e, useEnv = false) => {
    if (e) e.preventDefault();
    setAuthLoading(true);
    setAuthError("");
    try {
      const payload = useEnv ? { use_env: true } : loginForm;
      const res = await axios.post(`${BASE_URL}/auth/login`, payload);
      if (res.data?.success && res.data?.session_token) {
        const tok = res.data.session_token;
        axios.defaults.headers.common["X-Session-Token"] = tok;
        setSessionToken(tok);
        setLoginForm({ api_key: "", client_id: "", password: "", totp_secret: "" });
        fetchStocks();
        fetchEngineStatus();
      } else {
        setAuthError(res.data?.message || "Login failed. Check your credentials.");
      }
    } catch (err) {
      setAuthError("Could not reach backend. If Render is waking up, wait 30s and retry.");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleSessionLogout = async () => {
    try {
      await axios.post(`${BASE_URL}/auth/logout`);
    } catch (e) {}
    delete axios.defaults.headers.common["X-Session-Token"];
    setSessionToken(null);
    setEngineRunning(false);
    setOrbResult(null);
    setOptData(null);
    setLoginForm({ api_key: "", client_id: "", password: "", totp_secret: "" });
  };

  const handleFetchOptionChain = async (symOverride = null, expOverride = null) => {
    const targetSym = symOverride || optSymbol;
    const targetExp = expOverride !== null ? expOverride : optExpiry;
    setOptLoading(true);
    try {
      const res = await axios.get(`${BASE_URL}/option-chain`, {
        params: { symbol: targetSym, expiry: targetExp || undefined }
      });
      if (res.data?.success) {
        setOptData(res.data);
        if (res.data.expiry) setOptExpiry(res.data.expiry);
        // Auto-select ATM CE premium if strike not yet set
        const atmRow = (res.data.chain || []).find(r => r.is_atm);
        if (atmRow) {
          setOptStrike(String(atmRow.strike));
          setOptPremium(String(optType === "CE" ? atmRow.ce_ltp : atmRow.pe_ltp));
        }
        showNotice(`✅ Loaded Option Chain for ${targetSym} (Spot: ₹${res.data.spot})`, "success");
      } else {
        showNotice(res.data?.error || "Could not load Option Chain", "error");
      }
    } catch (e) {
      showNotice("Failed to fetch Option Chain", "error");
    } finally {
      setOptLoading(false);
    }
  };

  const handleRunOrbBacktest = async (refresh = false, customT = null, customS = null) => {
    setOrbLoading(true);
    try {
      const tPts = customT !== null ? customT : (parseFloat(orbTargetPts) || 100);
      const sPts = customS !== null ? customS : (parseFloat(orbSlPts) || 50);
      if (customT !== null) setOrbTargetPts(String(customT));
      if (customS !== null) setOrbSlPts(String(customS));
      const res = await axios.get(`${BASE_URL}/backtest/nifty-orb`, {
        params: { target_pts: tPts, sl_pts: sPts, use_vwap: orbUseVwap, refresh }
      });
      if (res.data?.success) {
        setOrbResult(res.data);
        showNotice(`NIFTY 1-Year ORB Backtest complete: ${res.data.win_rate}% Win Rate (${res.data.passed_count} Passed / ${res.data.failed_count} Failed)`, "success");
      } else {
        showNotice(res.data?.error || "Backtest failed", "error");
      }
    } catch (e) {
      showNotice("Failed to run 1-year NIFTY ORB backtest", "error");
    } finally {
      setOrbLoading(false);
    }
  };

  const showNotice = (text, type = "info") => {
    setNotice({ text, type });
    setTimeout(() => setNotice({ text: "", type: "" }), 5000);
  };

  const fetchStocks = async () => {
    try {
      const res = await axios.get(`${BASE_URL}/stocks`);
      if (res.data?.stocks) {
        setStocksList(res.data.stocks);
        if (res.data.active) setActiveStock(res.data.active);
      }
    } catch (e) {
      console.warn("Could not load stocks list:", e);
    }
  };

  const fetchData = async () => {
    try {
      const [sRes, hRes, pRes, phRes, cRes] = await Promise.all([
        axios.get(`${BASE_URL}/signal`),
        axios.get(`${BASE_URL}/history`),
        axios.get(`${BASE_URL}/paper/summary`).catch(() => ({ data: null })),
        axios.get(`${BASE_URL}/paper/history`).catch(() => ({ data: [] })),
        axios.get(`${BASE_URL}/chart-data`).catch(() => ({ data: null }))
      ]);
      setData(sRes.data);
      if (sRes.data?.stock) setActiveStock(sRes.data.stock);
      setHistory(hRes.data);
      if (pRes?.data) setPaperData(pRes.data);
      if (phRes?.data) setPaperHistory(phRes.data);
      if (cRes?.data) setChartData(cRes.data);
      setApiError(false);
    } catch (e) {
      console.error("API Error — Is your Python backend running?");
      setApiError(true);
    }
  };

  const fetchEngineStatus = async () => {
    try {
      const res = await axios.get(`${BASE_URL}/engine/status`);
      const isRunning = Boolean(res.data?.running);
      setEngineRunning(isRunning);
      if (isRunning) fetchData();
    } catch (e) {
      // Backend might be waking up on Render free tier
    }
  };

  const handleStartEngine = async () => {
    setEngineLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/engine/start`);
      if (res.data?.success) {
        setEngineRunning(true);
        showNotice("🚀 Live Engine started! Logging into Angel One & loading data...", "success");
        setTimeout(fetchData, 1500);
      }
    } catch (e) {
      showNotice("Failed to start Live Engine", "error");
    } finally {
      setEngineLoading(false);
    }
  };

  const handleStopEngine = async () => {
    setEngineLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/engine/stop`);
      if (res.data?.success) {
        setEngineRunning(false);
        showNotice("⏹️ Live Engine stopped. RAM & credentials are idle.", "info");
      }
    } catch (e) {
      showNotice("Failed to stop Live Engine", "error");
    } finally {
      setEngineLoading(false);
    }
  };

  // Check auth capabilities on mount (does NOT log in or store anything)
  useEffect(() => {
    axios.get(`${BASE_URL}/auth/status`).then(res => {
      if (res.data?.has_env_creds) setHasEnvCreds(true);
    }).catch(() => {});
  }, []);

  // Auto-wipe Render backend RAM session when tab/Chrome is closed
  useEffect(() => {
    if (!sessionToken) return;
    const handleTabClose = () => {
      try {
        navigator.sendBeacon(`${BASE_URL}/auth/logout?token=${encodeURIComponent(sessionToken)}`);
      } catch (e) {}
    };
    window.addEventListener("pagehide", handleTabClose);
    window.addEventListener("beforeunload", handleTabClose);
    return () => {
      window.removeEventListener("pagehide", handleTabClose);
      window.removeEventListener("beforeunload", handleTabClose);
    };
  }, [sessionToken]);

  // Poll live data ONLY when Live Engine is explicitly started
  useEffect(() => {
    if (!engineRunning || !sessionToken) return;
    fetchData();
    const dataTimer = setInterval(fetchData, 4000);
    return () => clearInterval(dataTimer);
  }, [engineRunning, sessionToken]);

  // Tick every 30s to keep countdown fresh
  useEffect(() => {
    const tickTimer = setInterval(() => forceUpdate(n => n + 1), 30000);
    return () => clearInterval(tickTimer);
  }, []);

  // Switch Active Stock / Index
  const handleSelectStock = async (symbol) => {
    if (!symbol || symbol === activeStock || actionLoading) return;
    setActionLoading(true);
    showNotice(`Switching to ${symbol}... Fetching Angel One candle data & training ML model!`, "info");
    try {
      const res = await axios.post(`${BASE_URL}/stock/select`, { symbol });
      if (res.data?.success) {
        setActiveStock(symbol);
        showNotice(`✅ Active asset changed to ${symbol}! Live engine running...`, "success");
        setTimeout(fetchData, 1000);
      } else {
        showNotice(res.data?.message || "Failed to switch stock", "error");
      }
    } catch (e) {
      showNotice("Failed to connect to backend", "error");
    } finally {
      setActionLoading(false);
    }
  };

  // Paper Trading Actions
  const handleAddFunds = async (amt) => {
    const amount = parseFloat(amt);
    if (!amount || amount <= 0) return showNotice("Enter a valid amount to add", "error");
    setActionLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/paper/add-funds`, { amount });
      if (res.data?.success) {
        showNotice(res.data.message || `Added ₹${amount.toLocaleString()} funds!`, "success");
        fetchData();
      } else {
        showNotice(res.data?.message || "Failed to add funds", "error");
      }
    } catch (e) {
      showNotice("Failed to connect to backend", "error");
    } finally {
      setActionLoading(false);
    }
  };

  const handleResetAccount = async () => {
    if (!window.confirm("Are you sure you want to reset your paper trading account back to ₹1,00,000?")) return;
    setActionLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/paper/reset`, { amount: 100000 });
      if (res.data?.success) {
        showNotice("Paper trading account reset to ₹1,00,000!", "success");
        fetchData();
      } else {
        showNotice(res.data?.message || "Reset failed", "error");
      }
    } catch (e) {
      showNotice("Failed to connect to backend", "error");
    } finally {
      setActionLoading(false);
    }
  };

  const handleToggleAutoTrade = async () => {
    if (!paperData) return;
    const nextState = !paperData.auto_trade;
    setActionLoading(true);
    try {
      await axios.post(`${BASE_URL}/paper/toggle`, { enabled: nextState });
      showNotice(`Bot Auto-Paper Trade ${nextState ? "ACTIVATED ✅" : "PAUSED ⏸️"}`, "info");
      fetchData();
    } catch (e) {
      showNotice("Failed to update auto-trade state", "error");
    } finally {
      setActionLoading(false);
    }
  };

  const handleToggleStockTrading = async (stockToToggle = activeStock) => {
    setActionLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/paper/toggle-stock`, { stock: stockToToggle });
      if (res.data?.success) {
        showNotice(
          `Paper Trading for ${stockToToggle} is now ${res.data.enabled ? "ACTIVATED 🚀" : "DISABLED (Watch Only) ⏸️"}`,
          res.data.enabled ? "success" : "info"
        );
        fetchData();
      } else {
        showNotice(res.data?.message || "Failed to update trading status", "error");
      }
    } catch (e) {
      showNotice("Failed to update stock trading status", "error");
    } finally {
      setActionLoading(false);
    }
  };

  const handleSquareOffSpecificStock = async (stockToSquareOff) => {
    if (!window.confirm(`Are you sure you want to square off all open positions for ${stockToSquareOff}?`)) return;
    setActionLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/paper/square-off`, { stock: stockToSquareOff });
      if (res.data?.success) {
        showNotice(res.data.message, "success");
        fetchData();
      } else {
        showNotice(res.data?.message || "Square-off failed", "error");
      }
    } catch (e) {
      showNotice("Failed to square off position", "error");
    } finally {
      setActionLoading(false);
    }
  };

  const handleManualTrade = async (action) => {
    const qty = parseInt(manualQty, 10);
    if (!qty || qty <= 0) return showNotice("Enter a valid quantity", "error");
    setActionLoading(true);
    try {
      const res = await axios.post(`${BASE_URL}/paper/manual-order`, {
        action,
        stock: activeStock,
        quantity: qty
      });
      if (res.data?.success) {
        showNotice(res.data.message, "success");
        fetchData();
      } else {
        showNotice(res.data?.message || "Order rejected", "error");
      }
    } catch (e) {
      showNotice("Failed to place manual order", "error");
    } finally {
      setActionLoading(false);
    }
  };

  const isClosed = data.market_status === "CLOSED";
  const todayStr = new Date().toLocaleDateString("en-CA");
  const filteredHistory = history.filter(h =>
    filterDate ? h.time.startsWith(filterDate) : h.time.startsWith(todayStr)
  );

  // ── Color Helpers ──
  const signalBadgeStyle = (sig) => {
    if (sig === "BUY")  return { bg: "#dcfce7", color: "#15803d", border: "#bbf7d0" };
    if (sig === "SELL") return { bg: "#fee2e2", color: "#b91c1c", border: "#fecaca" };
    return { bg: "#f1f5f9", color: "#64748b", border: "#e2e8f0" };
  };

  const sentimentBadgeStyle = (s) => {
    if (s === "POSITIVE") return { bg: "#dcfce7", color: "#16a34a" };
    if (s === "NEGATIVE") return { bg: "#fee2e2", color: "#dc2626" };
    return { bg: "#fef3c7", color: "#d97706" };
  };

  const confidencePct = Math.round((data.ml_confidence ?? 0) * 100);

  const getCountdown = () => {
    const now  = new Date();
    const open = new Date();
    open.setHours(9, 15, 0, 0);

    if (now.getHours() > 15 || (now.getHours() === 15 && now.getMinutes() >= 30)) {
      open.setDate(open.getDate() + 1);
    }
    if (open.getDay() === 6) open.setDate(open.getDate() + 2);
    if (open.getDay() === 0) open.setDate(open.getDate() + 1);

    const diff = open - now;
    if (diff <= 0) return "Opening soon...";

    const hours   = Math.floor(diff / 1000 / 60 / 60);
    const minutes = Math.floor((diff / 1000 / 60) % 60);
    return `${hours}h ${minutes}m`;
  };

  const displayPrice = data.price > 0
    ? data.price
    : data.last_close_price > 0
    ? data.last_close_price
    : null;

  const isInitializing = data.last_updated?.includes("Initializing");

  const renderCandlestickChart = () => {
    const rawCandles = chartData?.candles || [];
    if (!rawCandles || rawCandles.length === 0) {
      return (
        <div style={{ ...styles.chartCard, textAlign: "center", padding: "30px", color: "#64748b" }}>
          <div style={{ fontSize: "24px", marginBottom: "8px" }}>📊</div>
          <div>Loading 1-minute candlestick data for <b>{activeStock}</b>...</div>
        </div>
      );
    }

    const candles = rawCandles.slice(-visibleCandles);
    const pdh = chartData?.pdh || data?.pdh || 0;
    const pdl = chartData?.pdl || data?.pdl || 0;
    const vwap = chartData?.vwap || data?.vwap || 0;
    const ltp = displayPrice || chartData?.live_price || (candles.length > 0 ? candles[candles.length - 1].close : 0);

    let minPrice = Math.min(...candles.map(c => c.low));
    let maxPrice = Math.max(...candles.map(c => c.high));

    if (ltp > 0) {
      minPrice = Math.min(minPrice, ltp);
      maxPrice = Math.max(maxPrice, ltp);
    }
    if (vwap > 0) {
      minPrice = Math.min(minPrice, vwap);
      maxPrice = Math.max(maxPrice, vwap);
    }
    if (pdh > 0 && Math.abs(pdh - maxPrice) / maxPrice < 0.05) {
      maxPrice = Math.max(maxPrice, pdh);
    }
    if (pdl > 0 && Math.abs(pdl - minPrice) / minPrice < 0.05) {
      minPrice = Math.min(minPrice, pdl);
    }

    const priceRange = maxPrice - minPrice || 1;
    const pad = priceRange * 0.04;
    const chartMin = minPrice - pad;
    const chartMax = maxPrice + pad;

    const chartW = 900;
    const chartH = 340;
    const leftPad = 20;
    const rightPad = 75;
    const topPad = 25;
    const priceH = 200;
    const volTop = 240;
    const volH = 55;
    const timeY = 320;
    const plotW = chartW - leftPad - rightPad;

    const priceToY = (p) => {
      const clamped = Math.max(chartMin, Math.min(chartMax, p));
      return topPad + priceH - ((clamped - chartMin) / (chartMax - chartMin)) * priceH;
    };

    const maxVol = Math.max(...candles.map(c => c.volume), 1);
    const slotW = plotW / candles.length;
    const candleW = Math.max(2, Math.min(14, slotW * 0.72));

    const activeCandle = hoverCandle || (candles.length > 0 ? candles[candles.length - 1] : null);
    const gridLevels = [0, 0.25, 0.5, 0.75, 1].map(ratio => chartMin + ratio * (chartMax - chartMin));

    return (
      <div style={styles.chartCard}>
        {/* Chart Header & Controls */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px", flexWrap: "wrap", gap: "10px" }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <span style={{ fontSize: "15px", fontWeight: "800", color: "#0f172a" }}>
                📊 1-Minute Live Candlestick & Institutional Levels ({activeStock})
              </span>
              <span style={{
                fontSize: "11px",
                fontWeight: "700",
                backgroundColor: "#eff6ff",
                color: "#2563eb",
                padding: "2px 8px",
                borderRadius: "10px",
                border: "1px solid #bfdbfe"
              }}>
                1-MIN CANDLES
              </span>
            </div>
            <div style={{ fontSize: "11px", color: "#64748b", marginTop: "2px" }}>
              Displays Previous Day High/Low breakouts, Intraday VWAP & Live Execution Levels
            </div>
          </div>

          {/* Timeframe & Zoom Buttons */}
          <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
            <span style={{ fontSize: "11px", color: "#64748b", fontWeight: "600" }}>Visible:</span>
            {[30, 45, 60].map(cnt => (
              <button
                key={cnt}
                onClick={() => setVisibleCandles(cnt)}
                style={{
                  padding: "4px 10px",
                  borderRadius: "6px",
                  fontSize: "11px",
                  fontWeight: visibleCandles === cnt ? "700" : "500",
                  backgroundColor: visibleCandles === cnt ? "#2563eb" : "#f1f5f9",
                  color: visibleCandles === cnt ? "#ffffff" : "#475569",
                  border: visibleCandles === cnt ? "1px solid #1d4ed8" : "1px solid #e2e8f0",
                  cursor: "pointer"
                }}
              >
                {cnt}m
              </button>
            ))}
          </div>
        </div>

        {/* Legend Strip & Active Candle Stats */}
        <div style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          backgroundColor: "#f8fafc",
          padding: "8px 12px",
          borderRadius: "8px",
          border: "1px solid #e2e8f0",
          fontSize: "11px",
          marginBottom: "10px",
          flexWrap: "wrap",
          gap: "8px"
        }}>
          {/* Key Reference Indicators */}
          <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            {pdh > 0 && (
              <span style={{ color: "#16a34a", fontWeight: "700", display: "flex", alignItems: "center", gap: "4px" }}>
                <span style={{ display: "inline-block", width: "12px", height: "3px", backgroundColor: "#16a34a" }}></span>
                PDH: ₹{pdh}
              </span>
            )}
            {pdl > 0 && (
              <span style={{ color: "#dc2626", fontWeight: "700", display: "flex", alignItems: "center", gap: "4px" }}>
                <span style={{ display: "inline-block", width: "12px", height: "3px", backgroundColor: "#dc2626" }}></span>
                PDL: ₹{pdl}
              </span>
            )}
            {vwap > 0 && (
              <span style={{ color: "#9333ea", fontWeight: "700", display: "flex", alignItems: "center", gap: "4px" }}>
                <span style={{ display: "inline-block", width: "12px", height: "3px", backgroundColor: "#9333ea" }}></span>
                VWAP: ₹{vwap}
              </span>
            )}
            <span style={{ color: "#2563eb", fontWeight: "700", display: "flex", alignItems: "center", gap: "4px" }}>
              <span style={{ display: "inline-block", width: "8px", height: "8px", borderRadius: "50%", backgroundColor: "#2563eb" }}></span>
              LTP: ₹{ltp}
            </span>
          </div>

          {/* Active / Hovered Candle OHLC Bar */}
          {activeCandle && (
            <div style={{ display: "flex", alignItems: "center", gap: "10px", color: "#334155", fontWeight: "600" }}>
              <span>Time: <b style={{ color: "#0f172a" }}>{activeCandle.time?.split(" ")[1]?.slice(0, 5) || activeCandle.time}</b></span>
              <span>O: ₹{activeCandle.open}</span>
              <span>H: ₹{activeCandle.high}</span>
              <span>L: ₹{activeCandle.low}</span>
              <span style={{ color: activeCandle.close >= activeCandle.open ? "#16a34a" : "#dc2626" }}>
                C: ₹{activeCandle.close}
              </span>
              <span>Vol: {activeCandle.volume?.toLocaleString()}</span>
              {activeCandle.vwap > 0 && <span style={{ color: "#9333ea" }}>VWAP: ₹{activeCandle.vwap}</span>}
            </div>
          )}
        </div>

        {/* SVG Chart Pane */}
        <div style={{ position: "relative", width: "100%", overflowX: "auto" }}>
          <svg
            viewBox={`0 0 ${chartW} ${chartH}`}
            style={{ width: "100%", height: "auto", display: "block", backgroundColor: "#ffffff" }}
            onMouseLeave={() => setHoverCandle(null)}
          >
            {/* Background gridlines & right-axis labels */}
            {gridLevels.map((gl, i) => {
              const gy = priceToY(gl);
              return (
                <g key={i}>
                  <line x1={leftPad} y1={gy} x2={chartW - rightPad} y2={gy} stroke="#f1f5f9" strokeDasharray="3 3" />
                  <text x={chartW - rightPad + 6} y={gy + 4} fill="#94a3b8" fontSize="10" fontFamily="sans-serif">
                    ₹{gl.toFixed(2)}
                  </text>
                </g>
              );
            })}

            {/* Separator between price pane and volume pane */}
            <line x1={leftPad} y1={235} x2={chartW - rightPad} y2={235} stroke="#e2e8f0" strokeWidth="1" />
            <text x={chartW - rightPad + 6} y={248} fill="#94a3b8" fontSize="9" fontWeight="600">VOL</text>

            {/* PDH Reference Line (Green Dashed) */}
            {pdh > 0 && pdh >= chartMin && pdh <= chartMax && (
              <g>
                <line
                  x1={leftPad}
                  y1={priceToY(pdh)}
                  x2={chartW - rightPad}
                  y2={priceToY(pdh)}
                  stroke="#16a34a"
                  strokeWidth="1.5"
                  strokeDasharray="5 4"
                />
                <rect x={chartW - rightPad + 2} y={priceToY(pdh) - 8} width="66" height="15" fill="#dcfce7" rx="3" />
                <text x={chartW - rightPad + 5} y={priceToY(pdh) + 3} fill="#15803d" fontSize="9" fontWeight="700">
                  PDH ₹{pdh}
                </text>
              </g>
            )}

            {/* PDL Reference Line (Red Dashed) */}
            {pdl > 0 && pdl >= chartMin && pdl <= chartMax && (
              <g>
                <line
                  x1={leftPad}
                  y1={priceToY(pdl)}
                  x2={chartW - rightPad}
                  y2={priceToY(pdl)}
                  stroke="#dc2626"
                  strokeWidth="1.5"
                  strokeDasharray="5 4"
                />
                <rect x={chartW - rightPad + 2} y={priceToY(pdl) - 8} width="66" height="15" fill="#fee2e2" rx="3" />
                <text x={chartW - rightPad + 5} y={priceToY(pdl) + 3} fill="#b91c1c" fontSize="9" fontWeight="700">
                  PDL ₹{pdl}
                </text>
              </g>
            )}

            {/* VWAP Reference Line (Purple Dashed) */}
            {vwap > 0 && vwap >= chartMin && vwap <= chartMax && (
              <g>
                <line
                  x1={leftPad}
                  y1={priceToY(vwap)}
                  x2={chartW - rightPad}
                  y2={priceToY(vwap)}
                  stroke="#9333ea"
                  strokeWidth="1.5"
                  strokeDasharray="4 3"
                />
                <rect x={chartW - rightPad + 2} y={priceToY(vwap) - 8} width="66" height="15" fill="#f3e8ff" rx="3" />
                <text x={chartW - rightPad + 5} y={priceToY(vwap) + 3} fill="#7e22ce" fontSize="9" fontWeight="700">
                  VWAP ₹{vwap}
                </text>
              </g>
            )}

            {/* LTP Current Price Line (Blue Dotted) */}
            {ltp > 0 && ltp >= chartMin && ltp <= chartMax && (
              <g>
                <line
                  x1={leftPad}
                  y1={priceToY(ltp)}
                  x2={chartW - rightPad}
                  y2={priceToY(ltp)}
                  stroke="#2563eb"
                  strokeWidth="1.5"
                  strokeDasharray="3 3"
                />
                <rect x={chartW - rightPad + 2} y={priceToY(ltp) - 8} width="66" height="15" fill="#2563eb" rx="3" />
                <text x={chartW - rightPad + 5} y={priceToY(ltp) + 3} fill="#ffffff" fontSize="9" fontWeight="700">
                  LTP ₹{ltp}
                </text>
              </g>
            )}

            {/* Active Position Target / SL Lines */}
            {paperData?.position && paperData.position.target && (
              <g>
                <line
                  x1={leftPad}
                  y1={priceToY(paperData.position.target)}
                  x2={chartW - rightPad}
                  y2={priceToY(paperData.position.target)}
                  stroke="#059669"
                  strokeWidth="1"
                  strokeDasharray="6 3"
                />
                <rect x={chartW - rightPad + 2} y={priceToY(paperData.position.target) - 8} width="66" height="15" fill="#10b981" rx="3" />
                <text x={chartW - rightPad + 4} y={priceToY(paperData.position.target) + 3} fill="#ffffff" fontSize="9" fontWeight="700">
                  🎯 ₹{paperData.position.target}
                </text>
              </g>
            )}
            {paperData?.position && paperData.position.stop_loss && (
              <g>
                <line
                  x1={leftPad}
                  y1={priceToY(paperData.position.stop_loss)}
                  x2={chartW - rightPad}
                  y2={priceToY(paperData.position.stop_loss)}
                  stroke="#e11d48"
                  strokeWidth="1"
                  strokeDasharray="6 3"
                />
                <rect x={chartW - rightPad + 2} y={priceToY(paperData.position.stop_loss) - 8} width="66" height="15" fill="#f43f5e" rx="3" />
                <text x={chartW - rightPad + 4} y={priceToY(paperData.position.stop_loss) + 3} fill="#ffffff" fontSize="9" fontWeight="700">
                  🛑 ₹{paperData.position.stop_loss}
                </text>
              </g>
            )}

            {/* Candlesticks & Volume Bars */}
            {candles.map((c, i) => {
              const cx = leftPad + i * slotW + slotW / 2;
              const isUp = c.close >= c.open;
              const color = isUp ? "#16a34a" : "#dc2626";
              const wickY1 = priceToY(c.high);
              const wickY2 = priceToY(c.low);
              const bodyY = priceToY(Math.max(c.open, c.close));
              const bodyH = Math.max(2, Math.abs(priceToY(c.open) - priceToY(c.close)));

              // Volume bar calculation
              const vH = Math.max(1, (c.volume / maxVol) * volH);
              const vY = volTop + volH - vH;

              const labelInterval = Math.max(4, Math.floor(candles.length / 8));
              const showTimeLabel = (i % labelInterval === 0) || (i === candles.length - 1);
              const timeDisplay = c.time?.split(" ")[1]?.slice(0, 5) || "";

              return (
                <g
                  key={i}
                  onMouseEnter={() => setHoverCandle(c)}
                  style={{ cursor: "crosshair" }}
                >
                  <rect x={cx - slotW / 2} y={topPad} width={slotW} height={chartH - topPad} fill="transparent" />

                  <rect
                    x={cx - candleW / 2}
                    y={vY}
                    width={candleW}
                    height={vH}
                    fill={isUp ? "rgba(22, 163, 74, 0.35)" : "rgba(220, 38, 38, 0.35)"}
                    rx="1"
                  />

                  <line x1={cx} y1={wickY1} x2={cx} y2={wickY2} stroke={color} strokeWidth="1.2" />

                  <rect
                    x={cx - candleW / 2}
                    y={bodyY}
                    width={candleW}
                    height={bodyH}
                    fill={color}
                    rx="1"
                  />

                  {showTimeLabel && (
                    <text x={cx} y={timeY} fill="#94a3b8" fontSize="9" textAnchor="middle">
                      {timeDisplay}
                    </text>
                  )}
                </g>
              );
            })}

            {/* Hover Crosshair */}
            {hoverCandle && (
              (() => {
                const hoverIdx = candles.findIndex(c => c.time === hoverCandle.time);
                if (hoverIdx < 0) return null;
                const hx = leftPad + hoverIdx * slotW + slotW / 2;
                const hy = priceToY(hoverCandle.close);
                return (
                  <g pointerEvents="none">
                    <line x1={hx} y1={topPad} x2={hx} y2={volTop + volH} stroke="#64748b" strokeWidth="1" strokeDasharray="2 2" />
                    <line x1={leftPad} y1={hy} x2={chartW - rightPad} y2={hy} stroke="#64748b" strokeWidth="1" strokeDasharray="2 2" />
                    <circle cx={hx} cy={hy} r="3" fill="#2563eb" />
                  </g>
                );
              })()
            )}
          </svg>
        </div>
      </div>
    );
  };

  if (!sessionToken) {
    return (
      <div style={{ ...styles.fullPageCenter, display: "flex", alignItems: "center", justifyContent: "center" }}>
        <div style={{
          ...styles.card, maxWidth: "460px", width: "100%", padding: "32px",
          boxShadow: "0 10px 30px rgba(15, 23, 42, 0.08)"
        }}>
          <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "16px" }}>
            <div style={styles.logoIcon}>🔐</div>
            <div>
              <h2 style={styles.title}>AlphaBot Pro</h2>
              <span style={styles.subTitle}>Session-Only Angel One Login</span>
            </div>
          </div>

          <div style={{
            backgroundColor: "#f0fdf4", border: "1px solid #bbf7d0", color: "#15803d",
            padding: "10px 12px", borderRadius: "10px", fontSize: "12px", marginBottom: "18px", lineHeight: "1.4"
          }}>
            🔒 <b>Zero-Storage Security:</b> Credentials are held in temporary RAM for this tab only, never saved to disk or Render Env Vars, and auto-wiped when you close Chrome.
          </div>

          {authError && (
            <div style={{ ...styles.errorBanner, marginBottom: "14px" }}>
              ⚠️ {authError}
            </div>
          )}

          <form onSubmit={(e) => handleSessionLogin(e, false)} style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
            <div>
              <label style={{ fontSize: "12px", fontWeight: "700", color: "#334155", display: "block", marginBottom: "4px" }}>
                Angel One API Key
              </label>
              <input
                type="password"
                required
                value={loginForm.api_key}
                onChange={(e) => setLoginForm({ ...loginForm, api_key: e.target.value })}
                placeholder="Enter SmartAPI Key"
                style={{ ...styles.fundInput, width: "100%", boxSizing: "border-box" }}
              />
            </div>

            <div>
              <label style={{ fontSize: "12px", fontWeight: "700", color: "#334155", display: "block", marginBottom: "4px" }}>
                Client ID
              </label>
              <input
                type="text"
                required
                value={loginForm.client_id}
                onChange={(e) => setLoginForm({ ...loginForm, client_id: e.target.value })}
                placeholder="e.g. A123456"
                style={{ ...styles.fundInput, width: "100%", boxSizing: "border-box" }}
              />
            </div>

            <div>
              <label style={{ fontSize: "12px", fontWeight: "700", color: "#334155", display: "block", marginBottom: "4px" }}>
                PIN / Password
              </label>
              <input
                type="password"
                required
                value={loginForm.password}
                onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })}
                placeholder="Enter Angel One PIN"
                style={{ ...styles.fundInput, width: "100%", boxSizing: "border-box" }}
              />
            </div>

            <div>
              <label style={{ fontSize: "12px", fontWeight: "700", color: "#334155", display: "block", marginBottom: "4px" }}>
                TOTP Secret
              </label>
              <input
                type="password"
                required
                value={loginForm.totp_secret}
                onChange={(e) => setLoginForm({ ...loginForm, totp_secret: e.target.value })}
                placeholder="Enter TOTP Secret Key"
                style={{ ...styles.fundInput, width: "100%", boxSizing: "border-box" }}
              />
            </div>

            <button
              type="submit"
              disabled={authLoading}
              style={{
                backgroundColor: "#2563eb", color: "#ffffff", border: "none",
                padding: "11px 18px", borderRadius: "10px", fontSize: "14px", fontWeight: "800",
                cursor: authLoading ? "not-allowed" : "pointer", marginTop: "4px"
              }}
            >
              {authLoading ? "⏳ Verifying with Angel One..." : "🔓 Start Secure Session"}
            </button>
          </form>

          {hasEnvCreds && (
            <button
              onClick={() => handleSessionLogin(null, true)}
              disabled={authLoading}
              style={{
                width: "100%", marginTop: "10px", backgroundColor: "#f8fafc", color: "#0f172a",
                border: "1px solid #cbd5e1", padding: "9px 16px", borderRadius: "10px",
                fontSize: "12px", fontWeight: "700", cursor: "pointer"
              }}
            >
              ⚡ Quick Login using Local .env
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div style={styles.fullPageCenter}>
      <div style={styles.card}>

        {/* ── App Header ── */}
        <div style={styles.appHeader}>
          <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
            <div style={styles.logoIcon}>⚡</div>
            <div>
              <h2 style={styles.title}>AlphaBot Pro</h2>
              <span style={styles.subTitle}>NSE Multi-Asset Algo Trader & ML Simulator</span>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <div style={styles.activeAssetBadge}>
              <span style={{ fontSize: "11px", color: "#64748b" }}>ACTIVE ASSET:</span>
              <b style={{ color: "#2563eb", fontSize: "14px" }}>{activeStock}</b>
              <span style={{ fontSize: "12px", color: "#475569" }}>({data.stock_name || "NSE"})</span>
            </div>

            <div style={{
              ...styles.marketStatusBadge,
              backgroundColor: isClosed ? "#fef3c7" : "#dcfce7",
              color: isClosed ? "#b45309" : "#15803d",
              borderColor: isClosed ? "#fde68a" : "#bbf7d0"
            }}>
              <span style={{ fontSize: "8px" }}>●</span>
              {isClosed ? "Market Closed" : "Market Live"}
            </div>

            <div style={{
              ...styles.marketStatusBadge,
              backgroundColor: "#eff6ff",
              color: "#1d4ed8",
              borderColor: "#bfdbfe"
            }}>
              {data.feed_status || "⚡ WebSocket 2.0"}
            </div>

            <button
              onClick={handleSessionLogout}
              style={{
                backgroundColor: "#fee2e2", color: "#b91c1c", border: "1px solid #fecaca",
                padding: "6px 12px", borderRadius: "20px", fontSize: "12px", fontWeight: "700",
                cursor: "pointer"
              }}
              title="Immediately wipe your Angel One session from RAM"
            >
              🔒 Lock &amp; Wipe
            </button>
          </div>
        </div>

        {/* ── STOCK & INDEX SELECTOR BAR (ANGEL ONE FEED) ── */}
        <div style={styles.stockSelectorCard}>
          <div style={styles.selectorHeaderRow}>
            <span style={{ fontSize: "12px", fontWeight: "700", color: "#334155", textTransform: "uppercase" }}>
              🔍 Choose Stock or Index to Analyze & Paper Trade:
            </span>
            <span style={{ fontSize: "11px", color: "#64748b" }}>
              Clicking switches Angel One live candle feed, indicators & ML model automatically
            </span>
          </div>

          <div style={styles.stockPillsRow}>
            {QUICK_WATCHLIST.map(item => {
              const isSelected = activeStock === item.symbol;
              return (
                <button
                  key={item.symbol}
                  onClick={() => handleSelectStock(item.symbol)}
                  disabled={actionLoading}
                  style={{
                    ...styles.stockPillBtn,
                    backgroundColor: isSelected ? "#2563eb" : "#ffffff",
                    color: isSelected ? "#ffffff" : "#1e293b",
                    borderColor: isSelected ? "#1d4ed8" : "#cbd5e1",
                    fontWeight: isSelected ? "700" : "500",
                    boxShadow: isSelected ? "0 2px 6px rgba(37, 99, 235, 0.3)" : "none"
                  }}
                >
                  {item.label}
                </button>
              );
            })}

            {/* Dropdown for All Other Supported Stocks */}
            <select
              value={activeStock}
              onChange={(e) => handleSelectStock(e.target.value)}
              disabled={actionLoading}
              style={styles.moreStocksDropdown}
            >
              <option value="" disabled>▼ Choose from {stocksList.length} NSE Assets...</option>
              {stocksList.map(s => (
                <option key={s.symbol} value={s.symbol}>
                  {s.symbol} — {s.name} ({s.type})
                </option>
              ))}
            </select>
          </div>
        </div>



        {/* ── Action Notice Banner ── */}
        {notice.text && (
          <div style={{
            ...styles.noticeBanner,
            backgroundColor: notice.type === "error" ? "#fee2e2" : notice.type === "success" ? "#dcfce7" : "#e0f2fe",
            color: notice.type === "error" ? "#b91c1c" : notice.type === "success" ? "#15803d" : "#0369a1",
            borderColor: notice.type === "error" ? "#fecaca" : notice.type === "success" ? "#bbf7d0" : "#bae6fd"
          }}>
            {notice.text}
          </div>
        )}

        {/* ── Error Banner ── */}
        {apiError && (
          <div style={styles.errorBanner}>
            ⚠️ Lost connection to local Python backend. Retrying automatically...
          </div>
        )}

        {data.error && (
          <div style={styles.errorBanner}>
            🚨 Engine Notice: {data.error}
          </div>
        )}

        {/* ══════════════════════════════════════════════════════ */}
        {/* WORKSPACE NAVIGATION TABS                              */}
        {/* ══════════════════════════════════════════════════════ */}
        <div style={{
          display: "flex", gap: "8px", flexWrap: "wrap", marginBottom: "16px",
          padding: "6px", backgroundColor: "#f1f5f9", borderRadius: "12px", border: "1px solid #e2e8f0"
        }}>
          {[
            { id: "BACKTEST", label: "🧪 1-Year NIFTY Backtester" },
            { id: "OPTIONS", label: "⛓️ Option Chain & Budget" },
            { id: "LIVE", label: "📈 Live Chart & Signals" },
            { id: "PAPER", label: "💼 Paper Trading Desk" },
            { id: "ALL", label: "📋 All-in-One View" }
          ].map(tab => {
            const isTabActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                style={{
                  flex: "1 1 auto",
                  padding: "10px 16px",
                  borderRadius: "9px",
                  border: "none",
                  fontSize: "13px",
                  fontWeight: isTabActive ? "800" : "600",
                  cursor: "pointer",
                  transition: "all 0.15s ease",
                  backgroundColor: isTabActive ? "#ffffff" : "transparent",
                  color: isTabActive ? "#2563eb" : "#475569",
                  boxShadow: isTabActive ? "0 1px 4px rgba(15, 23, 42, 0.08)" : "none"
                }}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* ══════════════════════════════════════════════════════ */}
        {/* UNIFIED TRADING DESK: BACKTEST, LIVE SIGNALS & PAPER   */}
        {/* ══════════════════════════════════════════════════════ */}
        <div style={styles.contentSection}>

          {/* ── 1. NIFTY 50 1-Year Opening Range Breakout (9:15-9:30 AM) Backtester (TOP FEATURE) ── */}
          {(activeTab === "BACKTEST" || activeTab === "ALL") && (
            <div style={styles.historyCard}>
              <div style={{ ...styles.cardHeaderRow, flexWrap: "wrap", gap: "12px" }}>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <span style={{ fontSize: "16px", fontWeight: "800", color: "#0f172a" }}>
                      🧪 NIFTY 50 1-Year Backtester (9:15–9:30 AM Range Breakout)
                    </span>
                    <span style={{
                      fontSize: "11px", fontWeight: "700", backgroundColor: "#f0fdf4",
                      color: "#15803d", padding: "3px 10px", borderRadius: "10px", border: "1px solid #bbf7d0"
                    }}>
                      SIMULATION ONLY • ₹0 REAL MONEY
                    </span>
                  </div>
                  <div style={{ fontSize: "12px", color: "#64748b", marginTop: "4px" }}>
                    Marks 9:15–9:30 AM High & Low daily for 1 year on NIFTY 50. Buys if High is crossed after 9:30 AM, Sells if Low is crossed.
                  </div>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <label style={{ fontSize: "11px", color: "#475569", fontWeight: "600" }}>
                    Target (pts):
                    <input
                      type="number"
                      step="5"
                      min="5"
                      value={orbTargetPts}
                      onChange={(e) => setOrbTargetPts(e.target.value)}
                      style={{ ...styles.fundInput, width: "70px", marginLeft: "4px", padding: "5px 8px" }}
                    />
                  </label>
                  <label style={{ fontSize: "11px", color: "#475569", fontWeight: "600" }}>
                    Stop-Loss (pts):
                    <input
                      type="number"
                      step="5"
                      min="5"
                      value={orbSlPts}
                      onChange={(e) => setOrbSlPts(e.target.value)}
                      style={{ ...styles.fundInput, width: "70px", marginLeft: "4px", padding: "5px 8px" }}
                    />
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: "5px", fontSize: "12px", fontWeight: "700", color: "#7e22ce", cursor: "pointer", backgroundColor: "#f3e8ff", padding: "6px 10px", borderRadius: "8px", border: "1px solid #d8b4fe" }}>
                    <input
                      type="checkbox"
                      checked={orbUseVwap}
                      onChange={(e) => setOrbUseVwap(e.target.checked)}
                    />
                    VWAP Filter
                  </label>
                  <button
                    onClick={() => handleRunOrbBacktest(false)}
                    disabled={orbLoading}
                    style={{
                      backgroundColor: "#2563eb", color: "#ffffff", border: "none",
                      padding: "8px 18px", borderRadius: "8px", fontSize: "12px", fontWeight: "700",
                      cursor: orbLoading ? "not-allowed" : "pointer", opacity: orbLoading ? 0.7 : 1,
                      boxShadow: "0 2px 6px rgba(37, 99, 235, 0.25)"
                    }}
                  >
                    {orbLoading ? "⏳ Running 1-Year Backtest..." : "▶ Run 1-Year NIFTY Backtest"}
                  </button>
                </div>
              </div>

              {/* Quick Points Presets */}
              <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", marginBottom: "12px" }}>
                <span style={{ fontSize: "11px", fontWeight: "700", color: "#64748b" }}>Quick Presets (Target / SL):</span>
                {[
                  { label: "Scalp 25 / 25", t: 25, s: 25 },
                  { label: "Intraday 50 / 25", t: 50, s: 25 },
                  { label: "Swing 100 / 50", t: 100, s: 50 },
                  { label: "1:3 RR 150 / 50", t: 150, s: 50 }
                ].map(p => {
                  const isActivePreset = Number(orbTargetPts) === p.t && Number(orbSlPts) === p.s;
                  return (
                    <button
                      key={p.label}
                      onClick={() => handleRunOrbBacktest(false, p.t, p.s)}
                      disabled={orbLoading}
                      style={{
                        padding: "4px 10px", borderRadius: "14px", fontSize: "11px", fontWeight: "700", cursor: "pointer",
                        backgroundColor: isActivePreset ? "#eff6ff" : "#f8fafc",
                        color: isActivePreset ? "#2563eb" : "#475569",
                        border: isActivePreset ? "1px solid #93c5fd" : "1px solid #e2e8f0"
                      }}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>

              {orbResult ? (() => {
                const allTrades = orbResult.recent_trades || [];
                const filteredOrbTrades = orbMonth === "ALL"
                  ? allTrades
                  : allTrades.filter(t => t.date && t.date.startsWith(orbMonth));

                const totalT = filteredOrbTrades.length;
                const passedT = filteredOrbTrades.filter(t => t.status === "PASSED").length;
                const failedT = totalT - passedT;
                const winRateT = totalT > 0 ? ((passedT / totalT) * 100).toFixed(2) : "0.00";
                const totalPtsT = filteredOrbTrades.reduce((acc, t) => acc + (t.points || 0), 0).toFixed(2);
                const avgWinT = passedT > 0 ? (filteredOrbTrades.filter(t => t.points > 0).reduce((a, b) => a + b.points, 0) / passedT).toFixed(2) : "0";
                const avgLossT = failedT > 0 ? (filteredOrbTrades.filter(t => t.points <= 0).reduce((a, b) => a + b.points, 0) / failedT).toFixed(2) : "0";

                const buyT = filteredOrbTrades.filter(t => t.action === "BUY");
                const sellT = filteredOrbTrades.filter(t => t.action === "SELL");
                const buyW = buyT.filter(t => t.status === "PASSED").length;
                const sellW = sellT.filter(t => t.status === "PASSED").length;
                const buyWR = buyT.length > 0 ? ((buyW / buyT.length) * 100).toFixed(1) : "0";
                const sellWR = sellT.length > 0 ? ((sellW / sellT.length) * 100).toFixed(1) : "0";

                const revT = filteredOrbTrades.filter(t => t.reversed_back);
                const avgMaxT = totalT > 0 ? (filteredOrbTrades.reduce((a, t) => a + (t.max_move_pts || 0), 0) / totalT).toFixed(2) : "0";
                const avgRevAfterT = revT.length > 0 ? (revT.reduce((a, t) => a + (t.reversed_after_pts || 0), 0) / revT.length).toFixed(2) : "0";
                const pureEodW = filteredOrbTrades.filter(t => (t.eod_points || 0) > 0).length;
                const pureEodWR = totalT > 0 ? ((pureEodW / totalT) * 100).toFixed(2) : "0.00";

                return (
                <div style={{ display: "flex", flexDirection: "column", gap: "14px", marginTop: "4px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
                    <div style={{ fontSize: "11px", color: "#64748b" }}>
                      Tested Period: <b>{orbResult.period}</b> &bull; {orbResult.total_trading_days} Trading Days ({orbResult.no_breakout_days} days with no breakout)
                    </div>

                    {/* Month Calendar Picker */}
                    <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                      <span style={{ fontSize: "12px", fontWeight: "700", color: "#334155" }}>📅 Filter by Month:</span>
                      <input
                        type="month"
                        value={orbMonth === "ALL" ? "" : orbMonth}
                        onChange={(e) => setOrbMonth(e.target.value || "ALL")}
                        style={styles.dateFilterInput}
                      />
                      {orbMonth !== "ALL" && (
                        <button
                          onClick={() => setOrbMonth("ALL")}
                          style={{
                            padding: "6px 10px", borderRadius: "6px", fontSize: "11px", fontWeight: "700",
                            backgroundColor: "#e2e8f0", color: "#334155", border: "none", cursor: "pointer"
                          }}
                        >
                          Show All 1 Year
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Win vs Loss Visual Progress Bar */}
                  {totalT > 0 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "11px", fontWeight: "700" }}>
                        <span style={{ color: "#15803d" }}>PASSED: {passedT} ({winRateT}%)</span>
                        <span style={{ color: "#dc2626" }}>FAILED: {failedT} ({(100 - parseFloat(winRateT)).toFixed(2)}%)</span>
                      </div>
                      <div style={{ display: "flex", height: "10px", borderRadius: "6px", overflow: "hidden", backgroundColor: "#fee2e2" }}>
                        <div style={{ width: `${winRateT}%`, backgroundColor: "#16a34a", transition: "width 0.3s ease" }} />
                      </div>
                    </div>
                  )}

                  {/* Summary Stat Cards */}
                  <div style={styles.metricsGrid}>
                    <div style={styles.metricCard}>
                      <span style={styles.metricLabel}>Overall Win Rate {orbMonth !== "ALL" ? `(${orbMonth})` : ""}</span>
                      <span style={{ ...styles.metricValue, color: parseFloat(winRateT) >= 50 ? "#16a34a" : "#d97706" }}>
                        {winRateT}%
                      </span>
                      <span style={styles.metricHint}>{totalT} total breakout trades</span>
                    </div>

                    <div style={styles.metricCard}>
                      <span style={styles.metricLabel}>Passed (Wins)</span>
                      <span style={{ ...styles.metricValue, color: "#16a34a" }}>
                        {passedT}
                      </span>
                      <span style={styles.metricHint}>Avg Win: +{avgWinT} pts</span>
                    </div>

                    <div style={styles.metricCard}>
                      <span style={styles.metricLabel}>Failed (Losses)</span>
                      <span style={{ ...styles.metricValue, color: "#dc2626" }}>
                        {failedT}
                      </span>
                      <span style={styles.metricHint}>Avg Loss: {avgLossT} pts</span>
                    </div>

                    <div style={styles.metricCard}>
                      <span style={styles.metricLabel}>Net NIFTY Points</span>
                      <span style={{ ...styles.metricValue, color: parseFloat(totalPtsT) >= 0 ? "#2563eb" : "#dc2626" }}>
                        {parseFloat(totalPtsT) >= 0 ? "+" : ""}{totalPtsT} pts
                      </span>
                      <span style={styles.metricHint}>
                        BUY: {buyWR}% ({buyW}/{buyT.length}) &bull; SELL: {sellWR}% ({sellW}/{sellT.length})
                      </span>
                    </div>
                  </div>

                  {/* Independent Price & Reversal Analysis (Unaffected by Target/SL) */}
                  <div style={{
                    display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "10px",
                    padding: "12px 16px", backgroundColor: "#eff6ff", borderRadius: "10px", border: "1px solid #bfdbfe"
                  }}>
                    <div>
                      <div style={{ fontSize: "11px", color: "#1e40af", fontWeight: "700" }}>📏 AVG MAX MOVE (NO SL/TARGET)</div>
                      <div style={{ fontSize: "18px", fontWeight: "800", color: "#1d4ed8", marginTop: "2px" }}>
                        +{avgMaxT} pts
                      </div>
                      <div style={{ fontSize: "11px", color: "#475569" }}>Avg points moved in breakout direction</div>
                    </div>
                    <div>
                      <div style={{ fontSize: "11px", color: "#991b1b", fontWeight: "700" }}>↩️ REVERSED BACK TO ENTRY</div>
                      <div style={{ fontSize: "18px", fontWeight: "800", color: "#dc2626", marginTop: "2px" }}>
                        {revT.length} / {totalT} times
                      </div>
                      <div style={{ fontSize: "11px", color: "#475569" }}>
                        Avg reversed after: +{avgRevAfterT} pts ({totalT - revT.length} never reversed)
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: "11px", color: "#166534", fontWeight: "700" }}>🏁 PURE EOD WIN RATE (NO SL/TGT)</div>
                      <div style={{ fontSize: "18px", fontWeight: "800", color: "#15803d", marginTop: "2px" }}>
                        {pureEodWR}%
                      </div>
                      <div style={{ fontSize: "11px", color: "#475569" }}>
                        {pureEodW} Passed / {totalT - pureEodW} Failed if held till 3:15 PM
                      </div>
                    </div>
                  </div>

                  {/* Backtest Trades Table */}
                  <div style={styles.tableContainer}>
                    <table style={styles.table}>
                      <thead>
                        <tr>
                          <th style={styles.th}>Date</th>
                          <th style={styles.th}>9:15–9:30 High / Low</th>
                          <th style={styles.th}>Action</th>
                          <th style={styles.th}>Entry</th>
                          <th style={styles.th}>Exit</th>
                          <th style={styles.th}>NIFTY Points</th>
                          <th style={styles.th}>Max Move / Reversal</th>
                          <th style={styles.th}>Result</th>
                          <th style={styles.th}>Reason</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredOrbTrades.length === 0 ? (
                          <tr>
                            <td colSpan="9" style={styles.noDataCell}>
                              No ORB trades found for {orbMonth}.
                            </td>
                          </tr>
                        ) : filteredOrbTrades.map((t, idx) => (
                          <tr key={idx} style={styles.tr}>
                            <td style={styles.td}><b>{t.date}</b></td>
                            <td style={styles.td}>
                              <span style={{ color: "#16a34a", fontWeight: "600" }}>{t.or_high}</span>
                              {" / "}
                              <span style={{ color: "#dc2626", fontWeight: "600" }}>{t.or_low}</span>
                            </td>
                            <td style={styles.td}>
                              <span style={{
                                ...styles.pillBadge,
                                ...(t.action === "BUY" ? signalBadgeStyle("BUY") : signalBadgeStyle("SELL"))
                              }}>
                                {t.action}
                              </span>
                            </td>
                            <td style={styles.td}>{t.entry_price} <span style={{ fontSize: "11px", color: "#64748b" }}>({t.entry_time})</span></td>
                            <td style={styles.td}>{t.exit_price} <span style={{ fontSize: "11px", color: "#64748b" }}>({t.exit_time})</span></td>
                            <td style={{ ...styles.td, fontWeight: "700", color: t.points >= 0 ? "#16a34a" : "#dc2626" }}>
                              {t.points >= 0 ? "+" : ""}{t.points}
                            </td>
                            <td style={styles.td}>
                              <div style={{ fontSize: "11px", fontWeight: "700", color: "#1d4ed8" }}>
                                Max: +{t.max_move_pts} pts
                              </div>
                              <div style={{ fontSize: "10px", color: t.reversed_back ? "#dc2626" : "#16a34a" }}>
                                {t.reversed_back ? `Reversed after +${t.reversed_after_pts} pts` : "Held (No Reversal)"}
                              </div>
                            </td>
                            <td style={styles.td}>
                              <span style={{
                                padding: "3px 8px", borderRadius: "6px", fontSize: "11px", fontWeight: "700",
                                backgroundColor: t.status === "PASSED" ? "#dcfce7" : "#fee2e2",
                                color: t.status === "PASSED" ? "#15803d" : "#b91c1c"
                              }}>
                                {t.status}
                              </span>
                            </td>
                            <td style={styles.td}><span style={styles.reasonTag}>{t.reason}</span></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
                );
              })() : (
                <div style={{ ...styles.emptyStateBox, marginTop: "8px", padding: "24px" }}>
                  <div style={{ fontSize: "13px", color: "#475569" }}>
                    Click <b>"▶ Run 1-Year NIFTY Backtest"</b> (or pick a preset above) to simulate the 9:15–9:30 AM Opening Range Breakout on 1 year of NIFTY 50 data.
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ── 1B. LIVE OPTION CHAIN & BUDGET / LOT P&L CALCULATOR ── */}
          {(activeTab === "OPTIONS" || activeTab === "ALL") && (() => {
            const lotSize = optData?.lot_size || (optSymbol === "NIFTY" ? 75 : optSymbol === "BANKNIFTY" ? 30 : 500);
            const premNum = parseFloat(optPremium) || 0;
            const lotsNum = Math.max(1, parseInt(optLots, 10) || 1);
            const qtyTotal = lotsNum * lotSize;
            const tgtPtsNum = parseFloat(optTargetPts) || 0;
            const slPtsNum = parseFloat(optSlPts) || 0;
            const budgetNum = parseFloat(optBudget) || 0;

            const capitalRequired = premNum * qtyTotal;
            const profitAtTarget = tgtPtsNum * qtyTotal;
            const lossAtSl = slPtsNum * qtyTotal;
            const targetExitPrem = premNum + tgtPtsNum;
            const slExitPrem = Math.max(0, premNum - slPtsNum);
            const roiPct = capitalRequired > 0 ? ((profitAtTarget / capitalRequired) * 100).toFixed(1) : "0";
            const riskPct = capitalRequired > 0 ? ((lossAtSl / capitalRequired) * 100).toFixed(1) : "0";
            const rrRatio = slPtsNum > 0 ? (tgtPtsNum / slPtsNum).toFixed(2) : "—";
            const costPerLot = premNum * lotSize;
            const maxAffordableLots = costPerLot > 0 ? Math.floor(budgetNum / costPerLot) : 0;

            return (
              <div style={styles.historyCard}>
                {/* Header + Asset Dropdown (Default NIFTY) + Fetch Button */}
                <div style={{ ...styles.cardHeaderRow, flexWrap: "wrap", gap: "12px" }}>
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                      <span style={{ fontSize: "16px", fontWeight: "800", color: "#0f172a" }}>
                        ⛓️ Live Option Chain &amp; Lot / Budget Calculator
                      </span>
                      {optData?.source && (
                        <span style={{
                          fontSize: "11px", fontWeight: "700", backgroundColor: "#eff6ff",
                          color: "#1d4ed8", padding: "2px 8px", borderRadius: "10px", border: "1px solid #bfdbfe"
                        }}>
                          {optData.source}
                        </span>
                      )}
                    </div>
                    <div style={{ fontSize: "12px", color: "#64748b", marginTop: "3px" }}>
                      Select any NSE Stock or Index (Default: NIFTY 50), click any CE/PE strike to auto-fill Premium, and calculate exact Capital, Target Profit &amp; Stop-Loss Risk.
                    </div>
                  </div>

                  <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                    <select
                      value={optSymbol}
                      onChange={(e) => {
                        const newSym = e.target.value;
                        setOptSymbol(newSym);
                        setOptExpiry("");
                        handleFetchOptionChain(newSym, "");
                      }}
                      style={{ ...styles.moreStocksDropdown, marginLeft: 0 }}
                    >
                      <option value="NIFTY">NIFTY — NIFTY 50 Index (Default)</option>
                      {stocksList.filter(s => s.symbol !== "NIFTY").map(s => (
                        <option key={s.symbol} value={s.symbol}>
                          {s.symbol} — {s.name} ({s.type})
                        </option>
                      ))}
                    </select>

                    {optData?.expiries && optData.expiries.length > 0 && (
                      <select
                        value={optExpiry}
                        onChange={(e) => {
                          setOptExpiry(e.target.value);
                          handleFetchOptionChain(optSymbol, e.target.value);
                        }}
                        style={{ ...styles.moreStocksDropdown, marginLeft: 0 }}
                      >
                        {optData.expiries.map(exp => (
                          <option key={exp} value={exp}>{exp}</option>
                        ))}
                      </select>
                    )}

                    <button
                      onClick={() => handleFetchOptionChain()}
                      disabled={optLoading}
                      style={{
                        backgroundColor: "#2563eb", color: "#ffffff", border: "none",
                        padding: "8px 16px", borderRadius: "8px", fontSize: "12px", fontWeight: "700",
                        cursor: optLoading ? "not-allowed" : "pointer", opacity: optLoading ? 0.7 : 1
                      }}
                    >
                      {optLoading ? "⏳ Fetching Option Chain..." : "▶ Fetch Live Option Chain"}
                    </button>
                  </div>
                </div>

                {/* Option Premium / Lots / Target / SL / Budget Calculator */}
                <div style={{
                  backgroundColor: "#f8fafc", padding: "16px", borderRadius: "12px",
                  border: "1px solid #e2e8f0", marginBottom: "16px", display: "flex", flexDirection: "column", gap: "14px"
                }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
                    <span style={{ fontSize: "14px", fontWeight: "800", color: "#0f172a" }}>
                      🧮 Option Position &amp; Profit/Loss Budget Calculator ({optSymbol} • 1 Lot = {lotSize} qty)
                    </span>
                    {optData && (
                      <span style={{ fontSize: "12px", color: "#475569", fontWeight: "600" }}>
                        Spot: <b style={{ color: "#0f172a" }}>₹{optData.spot}</b> &bull; ATM: <b>{optData.atm_strike}</b>
                        {optData.pcr !== null && <> &bull; PCR: <b style={{ color: optData.pcr >= 1 ? "#16a34a" : "#dc2626" }}>{optData.pcr}</b></>}
                      </span>
                    )}
                  </div>

                  {/* Inputs Row */}
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(135px, 1fr))", gap: "10px" }}>
                    <div>
                      <div style={{ fontSize: "11px", color: "#64748b", fontWeight: "600", marginBottom: "4px" }}>Type &amp; Strike</div>
                      <div style={{ display: "flex", gap: "4px" }}>
                        <select
                          value={optType}
                          onChange={(e) => setOptType(e.target.value)}
                          style={{ ...styles.fundInput, width: "68px", padding: "6px" }}
                        >
                          <option value="CE">CE</option>
                          <option value="PE">PE</option>
                        </select>
                        <input
                          type="text"
                          value={optStrike}
                          onChange={(e) => setOptStrike(e.target.value)}
                          placeholder="Strike"
                          style={{ ...styles.fundInput, width: "100%", padding: "6px 8px" }}
                        />
                      </div>
                    </div>

                    <div>
                      <div style={{ fontSize: "11px", color: "#64748b", fontWeight: "600", marginBottom: "4px" }}>Premium (₹)</div>
                      <input
                        type="number"
                        step="0.5"
                        min="0.05"
                        value={optPremium}
                        onChange={(e) => setOptPremium(e.target.value)}
                        style={{ ...styles.fundInput, width: "100%", padding: "6px 8px", boxSizing: "border-box" }}
                      />
                    </div>

                    <div>
                      <div style={{ fontSize: "11px", color: "#64748b", fontWeight: "600", marginBottom: "4px" }}>Lots ({qtyTotal} qty)</div>
                      <input
                        type="number"
                        min="1"
                        step="1"
                        value={optLots}
                        onChange={(e) => setOptLots(e.target.value)}
                        style={{ ...styles.fundInput, width: "100%", padding: "6px 8px", boxSizing: "border-box" }}
                      />
                    </div>

                    <div>
                      <div style={{ fontSize: "11px", color: "#15803d", fontWeight: "700", marginBottom: "4px" }}>Target (+pts)</div>
                      <input
                        type="number"
                        min="1"
                        step="1"
                        value={optTargetPts}
                        onChange={(e) => setOptTargetPts(e.target.value)}
                        style={{ ...styles.fundInput, width: "100%", padding: "6px 8px", boxSizing: "border-box" }}
                      />
                    </div>

                    <div>
                      <div style={{ fontSize: "11px", color: "#dc2626", fontWeight: "700", marginBottom: "4px" }}>Stop-Loss (-pts)</div>
                      <input
                        type="number"
                        min="1"
                        step="1"
                        value={optSlPts}
                        onChange={(e) => setOptSlPts(e.target.value)}
                        style={{ ...styles.fundInput, width: "100%", padding: "6px 8px", boxSizing: "border-box" }}
                      />
                    </div>

                    <div>
                      <div style={{ fontSize: "11px", color: "#2563eb", fontWeight: "700", marginBottom: "4px" }}>My Budget (₹)</div>
                      <input
                        type="number"
                        min="500"
                        step="500"
                        value={optBudget}
                        onChange={(e) => setOptBudget(e.target.value)}
                        style={{ ...styles.fundInput, width: "100%", padding: "6px 8px", boxSizing: "border-box" }}
                      />
                    </div>
                  </div>

                  {/* Output Summary Cards */}
                  <div style={styles.metricsGrid}>
                    <div style={{ ...styles.metricCard, backgroundColor: "#ffffff" }}>
                      <span style={styles.metricLabel}>Capital Required ({lotsNum} {lotsNum === 1 ? "Lot" : "Lots"})</span>
                      <span style={{ ...styles.metricValue, color: "#0f172a" }}>
                        ₹{capitalRequired.toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                      </span>
                      <span style={styles.metricHint}>
                        1 Lot = ₹{costPerLot.toLocaleString("en-IN", { maximumFractionDigits: 0 })} &bull; Budget fits <b>{maxAffordableLots}</b> {maxAffordableLots === 1 ? "lot" : "lots"}
                      </span>
                    </div>

                    <div style={{ ...styles.metricCard, backgroundColor: "#f0fdf4", borderColor: "#bbf7d0" }}>
                      <span style={{ ...styles.metricLabel, color: "#166534" }}>🎯 Target Profit (+{tgtPtsNum} pts)</span>
                      <span style={{ ...styles.metricValue, color: "#15803d" }}>
                        +₹{profitAtTarget.toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                      </span>
                      <span style={{ ...styles.metricHint, color: "#166534" }}>
                        Exit Premium: ₹{targetExitPrem.toFixed(2)} (+{roiPct}% ROI)
                      </span>
                    </div>

                    <div style={{ ...styles.metricCard, backgroundColor: "#fef2f2", borderColor: "#fecaca" }}>
                      <span style={{ ...styles.metricLabel, color: "#991b1b" }}>🛑 Max Loss at SL (-{slPtsNum} pts)</span>
                      <span style={{ ...styles.metricValue, color: "#dc2626" }}>
                        -₹{lossAtSl.toLocaleString("en-IN", { maximumFractionDigits: 2 })}
                      </span>
                      <span style={{ ...styles.metricHint, color: "#991b1b" }}>
                        Exit Premium: ₹{slExitPrem.toFixed(2)} (-{riskPct}% Risk)
                      </span>
                    </div>

                    <div style={{ ...styles.metricCard, backgroundColor: "#eff6ff", borderColor: "#bfdbfe" }}>
                      <span style={{ ...styles.metricLabel, color: "#1e40af" }}>⚖️ Risk : Reward Ratio</span>
                      <span style={{ ...styles.metricValue, color: "#1d4ed8" }}>
                        1 : {rrRatio}
                      </span>
                      <span style={{ ...styles.metricHint, color: capitalRequired <= budgetNum ? "#15803d" : "#dc2626", fontWeight: "700" }}>
                        {capitalRequired <= budgetNum ? "✅ Within Your Budget" : `⚠️ Exceeds Budget by ₹${(capitalRequired - budgetNum).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Live Option Chain Table */}
                {optData?.chain ? (
                  <div style={styles.tableContainer}>
                    <table style={styles.table}>
                      <thead>
                        <tr>
                          <th style={styles.th}>CE OI</th>
                          <th style={styles.th}>CE IV</th>
                          <th style={{ ...styles.th, backgroundColor: "#f0fdf4", color: "#15803d" }}>CE LTP (Click)</th>
                          <th style={{ ...styles.th, textAlign: "center", backgroundColor: "#eff6ff", color: "#1d4ed8" }}>STRIKE</th>
                          <th style={{ ...styles.th, backgroundColor: "#fef2f2", color: "#b91c1c" }}>PE LTP (Click)</th>
                          <th style={styles.th}>PE IV</th>
                          <th style={styles.th}>PE OI</th>
                        </tr>
                      </thead>
                      <tbody>
                        {optData.chain.map((row) => (
                          <tr key={row.strike} style={{ ...styles.tr, backgroundColor: row.is_atm ? "#fefce8" : "transparent" }}>
                            <td style={styles.td}>{row.ce_oi ? row.ce_oi.toLocaleString() : "—"}</td>
                            <td style={styles.td}>{row.ce_iv ? `${row.ce_iv}%` : "—"}</td>
                            <td
                              onClick={() => {
                                setOptType("CE");
                                setOptStrike(String(row.strike));
                                setOptPremium(String(row.ce_ltp));
                              }}
                              style={{
                                ...styles.td,
                                fontWeight: "800",
                                color: "#15803d",
                                backgroundColor: "#f0fdf4",
                                cursor: "pointer"
                              }}
                              title="Click to load this Call (CE) premium into calculator"
                            >
                              ₹{row.ce_ltp}
                            </td>
                            <td style={{ ...styles.td, textAlign: "center", fontWeight: "800", color: row.is_atm ? "#b45309" : "#0f172a", backgroundColor: row.is_atm ? "#fef08a" : "#f8fafc" }}>
                              {row.strike} {row.is_atm ? "★ ATM" : ""}
                            </td>
                            <td
                              onClick={() => {
                                setOptType("PE");
                                setOptStrike(String(row.strike));
                                setOptPremium(String(row.pe_ltp));
                              }}
                              style={{
                                ...styles.td,
                                fontWeight: "800",
                                color: "#dc2626",
                                backgroundColor: "#fef2f2",
                                cursor: "pointer"
                              }}
                              title="Click to load this Put (PE) premium into calculator"
                            >
                              ₹{row.pe_ltp}
                            </td>
                            <td style={styles.td}>{row.pe_iv ? `${row.pe_iv}%` : "—"}</td>
                            <td style={styles.td}>{row.pe_oi ? row.pe_oi.toLocaleString() : "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div style={{ ...styles.emptyStateBox, padding: "24px" }}>
                    <div style={{ fontSize: "13px", color: "#475569" }}>
                      Click <b>"▶ Fetch Live Option Chain"</b> above to load live Strikes, CE/PE Premiums, OI, IV, and PCR for <b>{optSymbol}</b> (saves RAM until clicked).
                    </div>
                  </div>
                )}
              </div>
            );
          })()}

          {/* ── LIVE ENGINE START / STOP BAR (FOR LIVE & PAPER TABS) ── */}
          {activeTab !== "BACKTEST" && (
            <div style={{
              display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "10px",
              padding: "14px 18px", borderRadius: "12px",
              backgroundColor: engineRunning ? "#f0fdf4" : "#fffbeb",
              border: `1px solid ${engineRunning ? "#bbf7d0" : "#fde68a"}`
            }}>
              <div>
                <div style={{ fontSize: "14px", fontWeight: "800", color: engineRunning ? "#15803d" : "#b45309" }}>
                  {engineRunning ? "● Live Angel One Engine: RUNNING" : "⏹ Live Angel One Engine: IDLE (0 MB RAM & Creds Unused)"}
                </div>
                <div style={{ fontSize: "12px", color: "#64748b", marginTop: "2px" }}>
                  {engineRunning
                    ? "Fetching live 1-min candles, WebSocket ticks & ML predictions. Stop anytime to save RAM."
                    : "Click Start to log into Angel One, stream live prices, and activate ML & Paper Trading."}
                </div>
              </div>
              <button
                onClick={engineRunning ? handleStopEngine : handleStartEngine}
                disabled={engineLoading}
                style={{
                  backgroundColor: engineRunning ? "#dc2626" : "#16a34a",
                  color: "#ffffff", border: "none", padding: "9px 18px", borderRadius: "8px",
                  fontSize: "13px", fontWeight: "800", cursor: engineLoading ? "not-allowed" : "pointer",
                  boxShadow: "0 2px 6px rgba(0,0,0,0.12)"
                }}
              >
                {engineLoading
                  ? "⏳ Please wait..."
                  : engineRunning
                  ? "⏹ Stop Live Engine (Save RAM)"
                  : "▶ Start Live Engine (Login & Stream)"}
              </button>
            </div>
          )}

          {/* ── 2. LIVE MARKET DATA, CHART & MACHINE LEARNING MODEL ── */}
          {(activeTab === "LIVE" || activeTab === "ALL") && (
            <>
              {isClosed && (
            <div style={styles.closedCard}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div>
                  <div style={{ fontWeight: "700", color: "#b45309", fontSize: "15px" }}>
                    Market Currently Closed
                  </div>
                  <div style={{ fontSize: "12px", color: "#64748b", marginTop: "2px" }}>
                    NSE Market Hours: Mon-Fri 09:15 AM - 03:30 PM
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div style={{ fontSize: "11px", color: "#64748b" }}>Next Open In</div>
                  <div style={{ fontSize: "18px", fontWeight: "800", color: "#2563eb" }}>
                    {getCountdown()}
                  </div>
                </div>
              </div>

              <div style={styles.closedRowBar}>
                <span>📌 Last Known Price ({activeStock}): <b style={{ color: "#0f172a" }}>₹{displayPrice}</b></span>
                <span>Today's Activity: <b style={{ color: "#16a34a" }}>{data.day_buy ?? 0} BUY</b> &bull; <b style={{ color: "#dc2626" }}>{data.day_sell ?? 0} SELL</b></span>
              </div>
            </div>
          )}

          {/* Price & Final Combined Signal Banner */}
          <div style={styles.priceHeroCard}>
            <div>
              <span style={{ fontSize: "12px", color: "#64748b", fontWeight: "600", textTransform: "uppercase" }}>
                {data.stock} LIVE PRICE &bull; {data.stock_name}
              </span>
              <div style={{ fontSize: "40px", fontWeight: "800", color: "#0f172a", marginTop: "2px" }}>
                {displayPrice ? `₹${displayPrice}` : isInitializing ? "Fetching..." : "—"}
              </div>
              <div style={{ fontSize: "12px", color: "#64748b" }}>
                Rule Signal: <b style={{ color: data.signal === "BUY" ? "#16a34a" : data.signal === "SELL" ? "#dc2626" : "#64748b" }}>{data.signal}</b>
              </div>
            </div>

            <div style={{ textAlign: "right", display: "flex", flexDirection: "column", alignItems: "flex-end" }}>
              <span style={{ fontSize: "11px", color: "#64748b", fontWeight: "600" }}>MODEL DECISION</span>
              <span style={{
                ...styles.finalBadge,
                ...(data.final_signal === "BUY"
                  ? signalBadgeStyle("BUY")
                  : data.final_signal === "SELL"
                  ? signalBadgeStyle("SELL")
                  : signalBadgeStyle("WAIT"))
              }}>
                {data.final_signal ?? "WAIT"}
              </span>
              {data.target && (
                <span style={{ fontSize: "12px", color: "#15803d", fontWeight: "600", marginTop: "4px" }}>
                  ATR Target: ₹{data.target}
                </span>
              )}
            </div>
          </div>

          {/* 1-Minute Candlestick & Institutional Chart */}
          {renderCandlestickChart()}

          {/* Technical Indicators Strip */}
          <div style={styles.indicatorsCard}>
            <div style={styles.indicatorItem}>
              <span style={styles.indLabel}>EMA Trend (20 vs 50)</span>
              <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "4px" }}>
                <span style={{
                  fontSize: "13px",
                  fontWeight: "700",
                  color: data.ema20 > data.ema50 ? "#16a34a" : "#dc2626"
                }}>
                  {data.ema20 > data.ema50 ? "Bullish (EMA20 > EMA50)" : "Bearish (EMA20 < EMA50)"}
                </span>
                <span style={{ fontSize: "11px", color: "#94a3b8" }}>
                  ({data.ema20} / {data.ema50})
                </span>
              </div>
            </div>

            <div style={styles.indicatorItem}>
              <span style={styles.indLabel}>VWAP (Fair Value)</span>
              <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "4px" }}>
                <span style={{
                  fontSize: "13px",
                  fontWeight: "700",
                  color: (displayPrice || 0) >= (data.vwap || 0) ? "#16a34a" : "#dc2626"
                }}>
                  ₹{data.vwap ?? "—"}
                </span>
                <span style={{ fontSize: "11px", color: (displayPrice || 0) >= (data.vwap || 0) ? "#15803d" : "#b91c1c", fontWeight: "600" }}>
                  {(displayPrice || 0) >= (data.vwap || 0) ? "Above VWAP (Bullish)" : "Below VWAP (Bearish)"}
                </span>
              </div>
            </div>

            <div style={styles.indicatorItem}>
              <span style={styles.indLabel}>PDH / PDL Breakout</span>
              <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "4px" }}>
                <span style={{
                  fontSize: "13px",
                  fontWeight: "700",
                  color: (displayPrice || 0) > (data.pdh || 0) ? "#16a34a" : (displayPrice || 0) < (data.pdl || 0) ? "#dc2626" : "#2563eb"
                }}>
                  {(displayPrice || 0) > (data.pdh || 0)
                    ? "🚀 PDH Breakout (Bullish)"
                    : (displayPrice || 0) < (data.pdl || 0)
                    ? "⚠️ PDL Breakdown (Short)"
                    : "Inside Range (Neutral)"}
                </span>
                <span style={{ fontSize: "10px", color: "#64748b" }}>
                  (H: ₹{data.pdh || "—"} / L: ₹{data.pdl || "—"})
                </span>
              </div>
            </div>

            <div style={styles.indicatorItem}>
              <span style={styles.indLabel}>RSI (14)</span>
              <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "4px" }}>
                <span style={{
                  fontSize: "13px",
                  fontWeight: "700",
                  color: data.rsi > 70 ? "#dc2626" : data.rsi < 30 ? "#16a34a" : "#0f172a"
                }}>
                  {data.rsi}
                </span>
                <span style={{ fontSize: "11px", color: "#64748b" }}>
                  ({data.rsi > 70 ? "Overbought" : data.rsi < 30 ? "Oversold" : "Neutral Zone"})
                </span>
              </div>
            </div>

            <div style={styles.indicatorItem}>
              <span style={styles.indLabel}>Volume Spike</span>
              <div style={{ display: "flex", alignItems: "center", gap: "6px", marginTop: "4px" }}>
                <span style={{
                  fontSize: "13px",
                  fontWeight: "700",
                  color: data.is_vol_spike ? "#16a34a" : "#64748b"
                }}>
                  {data.is_vol_spike ? "✅ Spike Detected" : "Normal Volume"}
                </span>
                <span style={{ fontSize: "11px", color: "#94a3b8" }}>
                  ({data.current_vol?.toLocaleString()} vs {data.avg_vol?.toLocaleString()})
                </span>
              </div>
            </div>

            <div style={styles.indicatorItem}>
              <span style={styles.indLabel}>News Sentiment</span>
              <div style={{ marginTop: "4px" }}>
                <span style={{
                  ...styles.sentimentPill,
                  ...sentimentBadgeStyle(data.sentiment)
                }}>
                  {data.sentiment ?? "NEUTRAL"}
                </span>
              </div>
            </div>
          </div>

          {/* Machine Learning Model Prediction Strip */}
          <div style={styles.mlCard}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <span style={{ fontSize: "13px", fontWeight: "700", color: "#0f172a" }}>
                  🤖 Machine Learning Prediction ({data.stock})
                </span>
                <div style={{ fontSize: "11px", color: "#64748b" }}>
                  Trained dynamically on historical candles & indicator features
                </div>
              </div>
              <div style={{ textAlign: "right" }}>
                <span style={{
                  fontSize: "14px",
                  fontWeight: "800",
                  color: data.ml_signal === "BUY" ? "#16a34a" : data.ml_signal === "SELL" ? "#dc2626" : "#64748b"
                }}>
                  {data.ml_signal ?? "WAIT"} ({confidencePct}% Conf)
                </span>
              </div>
            </div>

            <div style={styles.progressBarTrack}>
              <div style={{
                ...styles.progressBarFill,
                width: `${confidencePct}%`,
                backgroundColor: data.ml_signal === "BUY" ? "#16a34a" : data.ml_signal === "SELL" ? "#dc2626" : "#64748b"
              }} />
            </div>

            {/* Class Probability Distribution */}
            {data.ml_probs && (
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: "10px", marginTop: "12px" }}>
                <div style={{ padding: "8px 12px", backgroundColor: "#f0fdf4", borderRadius: "8px", border: "1px solid #bbf7d0" }}>
                  <div style={{ fontSize: "11px", color: "#166534", fontWeight: "600" }}>P(BUY)</div>
                  <div style={{ fontSize: "16px", fontWeight: "800", color: "#15803d" }}>
                    {Math.round((data.ml_probs.BUY || 0) * 100)}%
                  </div>
                </div>
                <div style={{ padding: "8px 12px", backgroundColor: "#fef2f2", borderRadius: "8px", border: "1px solid #fecaca" }}>
                  <div style={{ fontSize: "11px", color: "#991b1b", fontWeight: "600" }}>P(SELL)</div>
                  <div style={{ fontSize: "16px", fontWeight: "800", color: "#dc2626" }}>
                    {Math.round((data.ml_probs.SELL || 0) * 100)}%
                  </div>
                </div>
                <div style={{ padding: "8px 12px", backgroundColor: "#f8fafc", borderRadius: "8px", border: "1px solid #e2e8f0" }}>
                  <div style={{ fontSize: "11px", color: "#475569", fontWeight: "600" }}>P(WAIT)</div>
                  <div style={{ fontSize: "16px", fontWeight: "800", color: "#334155" }}>
                    {Math.round((data.ml_probs.WAIT || 0) * 100)}%
                  </div>
                </div>
              </div>
            )}
          </div>
            </>
          )}

          {/* ── 3. PAPER TRADING DESK ── */}
          {(activeTab === "PAPER" || activeTab === "ALL") && (
            <>
              {/* Trading Desk Control Strip */}
              <div style={styles.deskHeader}>
              <div>
                <span style={styles.sectionHeaderTitle}>
                  Simulated Account Desk &bull; {activeStock}
                </span>
                <div style={{ fontSize: "12px", color: "#64748b", marginTop: "2px" }}>
                  Real-time execution using Angel One SmartAPI WebSocket & ML model (Zero financial risk)
                </div>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                  <span style={{ fontSize: "12px", fontWeight: "700", color: "#475569" }}>TARGET ASSET:</span>
                  <select
                    value={activeStock}
                    onChange={(e) => handleSelectStock(e.target.value)}
                    disabled={actionLoading}
                    style={{
                      padding: "8px 12px",
                      borderRadius: "8px",
                      border: "1px solid #cbd5e1",
                      fontSize: "13px",
                      fontWeight: "700",
                      color: "#1e293b",
                      backgroundColor: "#ffffff",
                      cursor: "pointer"
                    }}
                  >
                    {stocksList.map(s => (
                      <option key={s.symbol} value={s.symbol}>
                        {s.symbol} — {s.name} ({s.type})
                      </option>
                    ))}
                  </select>
                </div>

                {/* Primary Button: Start / Stop Paper Trading for activeStock */}
                <button
                  onClick={() => handleToggleStockTrading(activeStock)}
                  disabled={actionLoading}
                  style={{
                    padding: "8px 18px",
                    borderRadius: "8px",
                    fontSize: "13px",
                    fontWeight: "800",
                    cursor: "pointer",
                    transition: "all 0.2s",
                    display: "flex",
                    alignItems: "center",
                    gap: "6px",
                    backgroundColor: paperData?.is_stock_enabled ? "#fee2e2" : "#16a34a",
                    color: paperData?.is_stock_enabled ? "#dc2626" : "#ffffff",
                    border: paperData?.is_stock_enabled ? "1px solid #fecaca" : "none",
                    boxShadow: paperData?.is_stock_enabled ? "0 1px 3px rgba(220, 38, 38, 0.15)" : "0 2px 6px rgba(22, 163, 74, 0.3)"
                  }}
                >
                  {paperData?.is_stock_enabled ? (
                    <>⏸️ Stop Paper Trading {activeStock}</>
                  ) : (
                    <>🚀 Start Paper Trading {activeStock}</>
                  )}
                </button>

                {/* Global Engine State Toggle */}
                <button
                  onClick={handleToggleAutoTrade}
                  disabled={actionLoading}
                  style={{
                    ...styles.autoTradeBtn,
                    backgroundColor: paperData?.auto_trade ? "#0f172a" : "#64748b"
                  }}
                  title="Global bot execution kill-switch"
                >
                  {paperData?.auto_trade ? "Bot Engine: RUNNING" : "Bot Engine: PAUSED"}
                </button>
              </div>
            </div>

            {/* Trading Mode & Active Traded Stocks Strip */}
            <div style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              padding: "10px 16px",
              borderRadius: "10px",
              backgroundColor: paperData?.is_stock_enabled ? "#f0fdf4" : "#f8fafc",
              border: `1px solid ${paperData?.is_stock_enabled ? "#bbf7d0" : "#e2e8f0"}`,
              fontSize: "12px",
              flexWrap: "wrap",
              gap: "10px"
            }}>
              <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                <span style={{ color: "#475569" }}>Trading Mode for <b>{activeStock}</b>:</span>
                <span style={{
                  padding: "3px 10px",
                  borderRadius: "12px",
                  fontWeight: "700",
                  fontSize: "11px",
                  backgroundColor: paperData?.is_stock_enabled ? "#dcfce7" : "#f1f5f9",
                  color: paperData?.is_stock_enabled ? "#15803d" : "#64748b",
                  border: `1px solid ${paperData?.is_stock_enabled ? "#86efac" : "#cbd5e1"}`
                }}>
                  {paperData?.is_stock_enabled ? "● AUTO PAPER TRADE ENABLED" : "○ WATCH / ANALYSIS ONLY"}
                </span>
                {!paperData?.is_stock_enabled && (
                  <span style={{ color: "#94a3b8" }}>
                    (Signals are monitored in real time; simulated orders will only execute after clicking "Start Paper Trading {activeStock}")
                  </span>
                )}
              </div>

              {paperData?.active_symbols && paperData.active_symbols.length > 0 && (
                <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                  <span style={{ fontWeight: "600", color: "#475569" }}>Active Paper Traded:</span>
                  {paperData.active_symbols.map(sym => (
                    <span
                      key={sym}
                      onClick={() => handleSelectStock(sym)}
                      style={{
                        padding: "3px 10px",
                        borderRadius: "6px",
                        backgroundColor: sym === activeStock ? "#2563eb" : "#ffffff",
                        color: sym === activeStock ? "#ffffff" : "#1e293b",
                        border: "1px solid #cbd5e1",
                        fontSize: "11px",
                        fontWeight: "700",
                        cursor: "pointer"
                      }}
                      title={`Click to view live signals for ${sym}`}
                    >
                      {sym}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Account Financial Metric Cards */}
            <div style={styles.metricsGrid}>
              <div style={styles.metricCard}>
                <span style={styles.metricLabel}>Virtual Cash Balance</span>
                <span style={{ ...styles.metricValue, color: "#0f172a" }}>
                  ₹{(paperData?.cash_balance ?? 100000).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
                <span style={styles.metricHint}>Available for new trades</span>
              </div>

              <div style={styles.metricCard}>
                <span style={styles.metricLabel}>Total Portfolio Value</span>
                <span style={{ ...styles.metricValue, color: "#2563eb" }}>
                  ₹{(paperData?.total_portfolio_value ?? 100000).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
                <span style={styles.metricHint}>Cash + Held Position Value</span>
              </div>

              <div style={styles.metricCard}>
                <span style={styles.metricLabel}>Net Realized P&L</span>
                <span style={{
                  ...styles.metricValue,
                  color: (paperData?.net_pnl ?? paperData?.realized_pnl ?? 0) >= 0 ? "#16a34a" : "#dc2626"
                }}>
                  {(paperData?.net_pnl ?? paperData?.realized_pnl ?? 0) >= 0 ? "+" : ""}
                  ₹{(paperData?.net_pnl ?? paperData?.realized_pnl ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
                <span style={styles.metricHint}>
                  Charges Paid: ₹{(paperData?.total_charges ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                </span>
              </div>

              <div style={styles.metricCard}>
                <span style={styles.metricLabel}>Win Rate / Profit Factor</span>
                <span style={{ ...styles.metricValue, color: "#d97706" }}>
                  {paperData?.win_rate ?? 0}%
                  <span style={{ fontSize: "13px", color: "#64748b", marginLeft: "6px" }}>
                    (PF: {paperData?.profit_factor ?? "0.0"})
                  </span>
                </span>
                <span style={styles.metricHint}>{paperData?.total_trades ?? 0} total closed orders</span>
              </div>
            </div>

            {/* Quick Funds Management Bar */}
            <div style={styles.fundsCard}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                  <span style={{ fontSize: "14px", fontWeight: "700", color: "#1e293b" }}>
                    Virtual Money Top-Up
                  </span>
                  <span style={{ fontSize: "11px", color: "#64748b" }}>(Add virtual money anytime if depleted)</span>
                </div>
                <button
                  onClick={handleResetAccount}
                  disabled={actionLoading}
                  style={styles.resetBtn}
                >
                  Reset to ₹1,00,000
                </button>
              </div>

              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
                <button
                  onClick={() => handleAddFunds(25000)}
                  disabled={actionLoading}
                  style={styles.fundPillBtn}
                >
                  +₹25,000
                </button>
                <button
                  onClick={() => handleAddFunds(50000)}
                  disabled={actionLoading}
                  style={styles.fundPillBtn}
                >
                  +₹50,000
                </button>
                <button
                  onClick={() => handleAddFunds(100000)}
                  disabled={actionLoading}
                  style={styles.fundPillBtn}
                >
                  +₹1,00,000
                </button>

                <div style={{ display: "flex", gap: "6px", marginLeft: "auto" }}>
                  <input
                    type="number"
                    value={customFund}
                    onChange={(e) => setCustomFund(e.target.value)}
                    placeholder="Custom amount"
                    style={styles.fundInput}
                  />
                  <button
                    onClick={() => handleAddFunds(customFund)}
                    disabled={actionLoading}
                    style={styles.addFundSubmitBtn}
                  >
                    Add Cash
                  </button>
                </div>
              </div>
            </div>

            {/* All Open Positions Multi-Asset Table */}
            {paperData?.all_positions && paperData.all_positions.length > 0 && (
              <div style={styles.historyCard}>
                <div style={styles.cardHeaderRow}>
                  <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
                    <span style={{ fontSize: "15px", fontWeight: "700", color: "#0f172a" }}>
                      💼 All Open Positions ({paperData.all_positions.length} Active {paperData.all_positions.length === 1 ? "Stock" : "Stocks"})
                    </span>
                    <span style={{
                      padding: "3px 10px",
                      borderRadius: "12px",
                      fontSize: "12px",
                      fontWeight: "700",
                      backgroundColor: (paperData.unrealized_pnl ?? 0) >= 0 ? "#dcfce7" : "#fee2e2",
                      color: (paperData.unrealized_pnl ?? 0) >= 0 ? "#15803d" : "#dc2626"
                    }}>
                      Total Open P&L: {(paperData.unrealized_pnl ?? 0) >= 0 ? "+" : ""}₹{paperData.unrealized_pnl?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                    </span>
                  </div>
                  <span style={{ fontSize: "12px", color: "#64748b" }}>
                    Multi-asset portfolio running simultaneously
                  </span>
                </div>

                <div style={styles.tableContainer}>
                  <table style={styles.table}>
                    <thead>
                      <tr>
                        <th style={styles.th}>Asset</th>
                        <th style={styles.th}>Qty</th>
                        <th style={styles.th}>Avg Buy Price</th>
                        <th style={styles.th}>Current Price</th>
                        <th style={styles.th}>Invested</th>
                        <th style={styles.th}>Market Value</th>
                        <th style={styles.th}>Unrealized P&L</th>
                        <th style={styles.th}>Target / SL</th>
                        <th style={styles.th}>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {paperData.all_positions.map((pos) => {
                        const isCurrent = pos.stock === activeStock;
                        const pnlPositive = (pos.unrealized_pnl ?? 0) >= 0;
                        return (
                          <tr key={pos.id || pos.stock} style={{ ...styles.tr, backgroundColor: isCurrent ? "#f0fdf4" : "transparent" }}>
                            <td style={styles.td}>
                              <span
                                onClick={() => handleSelectStock(pos.stock)}
                                style={{
                                  fontWeight: "800",
                                  color: isCurrent ? "#16a34a" : "#2563eb",
                                  cursor: "pointer",
                                  textDecoration: "underline"
                                }}
                                title="Click to view live signals & indicators for this stock"
                              >
                                {pos.stock}
                              </span>
                              {pos.position_type === "SHORT" ? (
                                <span style={{ marginLeft: "6px", padding: "2px 6px", borderRadius: "4px", fontSize: "10px", fontWeight: "800", backgroundColor: "#fee2e2", color: "#dc2626", border: "1px solid #fecaca" }}>
                                  SHORT 📉
                                </span>
                              ) : (
                                <span style={{ marginLeft: "6px", padding: "2px 6px", borderRadius: "4px", fontSize: "10px", fontWeight: "800", backgroundColor: "#dcfce7", color: "#16a34a", border: "1px solid #bbf7d0" }}>
                                  LONG 📈
                                </span>
                              )}
                              {isCurrent && (
                                <span style={{ marginLeft: "6px", fontSize: "10px", color: "#16a34a", fontWeight: "700" }}>
                                  [ACTIVE VIEW]
                                </span>
                              )}
                            </td>
                            <td style={styles.td}><b>{pos.quantity}</b> shares</td>
                            <td style={styles.td}>₹{pos.avg_price?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                            <td style={styles.td}>₹{pos.current_price?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                            <td style={styles.td}>₹{pos.invested?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                            <td style={styles.td}>₹{pos.market_value?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</td>
                            <td style={{ ...styles.td, fontWeight: "700", color: pnlPositive ? "#16a34a" : "#dc2626" }}>
                              {pnlPositive ? "+" : ""}₹{pos.unrealized_pnl?.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                              <span style={{ fontSize: "11px", marginLeft: "4px" }}>
                                ({pnlPositive ? "+" : ""}{pos.unrealized_pnl_pct}%)
                              </span>
                            </td>
                            <td style={styles.td}>
                              <div style={{ display: "flex", flexDirection: "column", gap: "2px" }}>
                                <span style={{ fontSize: "11px", color: "#16a34a", fontWeight: "700" }}>
                                  🎯 ₹{pos.target ?? "—"}
                                  {pos.target_profit !== undefined && pos.target_profit !== null && (
                                    <span style={{ color: "#15803d", fontWeight: "600", marginLeft: "4px" }}>
                                      (+₹{pos.target_profit})
                                    </span>
                                  )}
                                </span>
                                <span style={{ fontSize: "11px", color: "#dc2626", fontWeight: "700" }}>
                                  🛑 ₹{pos.stop_loss ?? "—"}
                                  {pos.stop_loss_amount !== undefined && pos.stop_loss_amount !== null && (
                                    <span style={{ color: "#b91c1c", fontWeight: "600", marginLeft: "4px" }}>
                                      (₹{pos.stop_loss_amount})
                                    </span>
                                  )}
                                </span>
                              </div>
                            </td>
                            <td style={styles.td}>
                              <button
                                onClick={() => handleSquareOffSpecificStock(pos.stock)}
                                disabled={actionLoading}
                                style={{
                                  backgroundColor: "#dc2626",
                                  color: "#ffffff",
                                  border: "none",
                                  padding: "6px 14px",
                                  borderRadius: "6px",
                                  fontSize: "11px",
                                  fontWeight: "700",
                                  cursor: "pointer"
                                }}
                              >
                                Square Off
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Active Position & Practice Manual Order (Side-by-Side Grid) */}
            <div style={styles.tradingGrid}>
              {/* Active Position Card */}
              <div style={styles.positionCard}>
                <div style={styles.cardHeaderRow}>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <span style={{ fontSize: "15px", fontWeight: "700", color: "#0f172a" }}>
                      Active Open Position ({paperData?.position ? paperData.position.stock : activeStock})
                    </span>
                    {paperData?.position ? (
                      <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                        <span style={styles.activeBadge}>● IN POSITION</span>
                        <span style={{
                          padding: "2px 8px",
                          borderRadius: "10px",
                          fontSize: "11px",
                          fontWeight: "800",
                          backgroundColor: paperData.position.position_type === "SHORT" ? "#fee2e2" : "#dcfce7",
                          color: paperData.position.position_type === "SHORT" ? "#dc2626" : "#16a34a",
                          border: paperData.position.position_type === "SHORT" ? "1px solid #fecaca" : "1px solid #bbf7d0"
                        }}>
                          {paperData.position.position_type === "SHORT" ? "SHORT (BEARISH) 📉" : "LONG (BULLISH) 📈"}
                        </span>
                      </div>
                    ) : (
                      <span style={styles.idleBadge}>
                        {paperData?.is_stock_enabled ? "● WAITING FOR SIGNAL" : "○ WATCH ONLY"}
                      </span>
                    )}
                  </div>

                  {paperData?.position && (
                    <button
                      onClick={() => handleSquareOffSpecificStock(paperData.position.stock)}
                      disabled={actionLoading}
                      style={styles.squareOffBtn}
                    >
                      Square Off Position
                    </button>
                  )}
                </div>

                {paperData?.position ? (
                  <div>
                    <div style={styles.posGrid}>
                      <div style={styles.posItem}>
                        <span style={styles.posLabel}>Symbol</span>
                        <b style={{ color: "#2563eb", fontSize: "16px" }}>{paperData.position.stock}</b>
                      </div>
                      <div style={styles.posItem}>
                        <span style={styles.posLabel}>Quantity</span>
                        <b>{paperData.position.quantity} shares</b>
                      </div>
                      <div style={styles.posItem}>
                        <span style={styles.posLabel}>Avg Buy Price</span>
                        <b>₹{paperData.position.avg_price}</b>
                      </div>
                      <div style={styles.posItem}>
                        <span style={styles.posLabel}>Live Market Price</span>
                        <b style={{ color: "#0f172a" }}>₹{paperData.position.current_price}</b>
                      </div>
                      <div style={styles.posItem}>
                        <span style={styles.posLabel}>Target (Exit)</span>
                        <b style={{ color: "#16a34a" }}>₹{paperData.position.target ?? "—"}</b>
                        {paperData.position.target_profit !== undefined && paperData.position.target_profit !== null && (
                          <span style={{ fontSize: "11px", color: "#15803d", fontWeight: "700" }}>
                            +₹{paperData.position.target_profit} (+{paperData.position.target_profit_pct}%)
                          </span>
                        )}
                      </div>
                      <div style={styles.posItem}>
                        <span style={styles.posLabel}>Stop-Loss</span>
                        <b style={{ color: "#dc2626" }}>₹{paperData.position.stop_loss ?? "—"}</b>
                        {paperData.position.stop_loss_amount !== undefined && paperData.position.stop_loss_amount !== null && (
                          <span style={{ fontSize: "11px", color: "#b91c1c", fontWeight: "700" }}>
                            ₹{paperData.position.stop_loss_amount} ({paperData.position.stop_loss_pct}%)
                          </span>
                        )}
                      </div>
                    </div>

                    {/* Risk-Reward & Projected Outcome Cards */}
                    <div style={{
                      display: "grid",
                      gridTemplateColumns: "1fr 1fr",
                      gap: "10px",
                      marginTop: "12px"
                    }}>
                      <div style={{
                        padding: "10px 14px",
                        backgroundColor: "#f0fdf4",
                        borderRadius: "8px",
                        border: "1px solid #bbf7d0"
                      }}>
                        <div style={{ fontSize: "11px", color: "#166534", fontWeight: "700" }}>🎯 PROFIT AT TARGET</div>
                        <div style={{ fontSize: "16px", fontWeight: "800", color: "#15803d", marginTop: "2px" }}>
                          +₹{paperData.position.target_profit ?? "—"}
                          <span style={{ fontSize: "11px", fontWeight: "600", marginLeft: "4px" }}>
                            (+{paperData.position.target_profit_pct}%)
                          </span>
                        </div>
                        <div style={{ fontSize: "11px", color: "#166534", marginTop: "2px" }}>
                          {paperData.position.position_type === "SHORT" ? "Cover at" : "Sell at"} ₹{paperData.position.target}
                        </div>
                      </div>

                      <div style={{
                        padding: "10px 14px",
                        backgroundColor: "#fef2f2",
                        borderRadius: "8px",
                        border: "1px solid #fecaca"
                      }}>
                        <div style={{ fontSize: "11px", color: "#991b1b", fontWeight: "700" }}>🛑 MAX RISK AT STOP-LOSS</div>
                        <div style={{ fontSize: "16px", fontWeight: "800", color: "#dc2626", marginTop: "2px" }}>
                          ₹{paperData.position.stop_loss_amount ?? "—"}
                          <span style={{ fontSize: "11px", fontWeight: "600", marginLeft: "4px" }}>
                            ({paperData.position.stop_loss_pct}%)
                          </span>
                        </div>
                        <div style={{ fontSize: "11px", color: "#991b1b", marginTop: "2px" }}>
                          {paperData.position.position_type === "SHORT" ? "Cover at" : "Sell at"} ₹{paperData.position.stop_loss}
                        </div>
                      </div>
                    </div>

                    <div style={styles.livePnlBanner}>
                      <span style={{ fontSize: "13px", color: "#64748b", fontWeight: "500" }}>
                        Live Unrealized P&L:
                      </span>
                      <span style={{
                        fontSize: "20px",
                        fontWeight: "800",
                        color: (paperData.position.unrealized_pnl ?? 0) >= 0 ? "#16a34a" : "#dc2626"
                      }}>
                        {(paperData.position.unrealized_pnl ?? 0) >= 0 ? "+" : ""}
                        ₹{paperData.position.unrealized_pnl}
                        <span style={{ fontSize: "14px", fontWeight: "600", marginLeft: "6px" }}>
                          ({(paperData.position.unrealized_pnl_pct ?? 0) >= 0 ? "+" : ""}
                          {paperData.position.unrealized_pnl_pct?.toFixed(2)}%)
                        </span>
                      </span>
                    </div>
                  </div>
                ) : (
                  <div style={styles.emptyStateBox}>
                    <div style={{ fontSize: "28px", marginBottom: "6px" }}>🎯</div>
                    <div style={{ fontWeight: "700", color: "#334155", fontSize: "14px" }}>
                      No open positions in {activeStock}
                    </div>
                    {paperData?.is_stock_enabled ? (
                      <div style={{ fontSize: "12px", color: "#16a34a", marginTop: "6px", fontWeight: "600" }}>
                        ✅ Paper trading is ACTIVE for {activeStock}. A simulated buy order will execute automatically when a valid BUY signal triggers.
                      </div>
                    ) : (
                      <div style={{ marginTop: "8px" }}>
                        <div style={{ fontSize: "12px", color: "#64748b", marginBottom: "10px" }}>
                          {activeStock} is currently in <b>Watch/Analysis Mode</b> only. Simulated orders will not execute until you start paper trading this stock.
                        </div>
                        <button
                          onClick={() => handleToggleStockTrading(activeStock)}
                          disabled={actionLoading}
                          style={{
                            backgroundColor: "#16a34a",
                            color: "#ffffff",
                            border: "none",
                            padding: "8px 16px",
                            borderRadius: "8px",
                            fontSize: "12px",
                            fontWeight: "700",
                            cursor: "pointer"
                          }}
                        >
                          🚀 Start Paper Trading {activeStock}
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Practice Manual Trade Bar */}
              <div style={styles.manualTradeBox}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "12px" }}>
                  <span style={{ fontSize: "14px", fontWeight: "700", color: "#1e293b" }}>
                    🎯 Practice Manual Trade
                  </span>
                  <span style={{ fontSize: "12px", color: "#64748b" }}>
                    {activeStock} Live: <b style={{ color: "#0f172a" }}>₹{displayPrice || "—"}</b>
                  </span>
                </div>

                <div style={{ fontSize: "12px", color: "#64748b", marginBottom: "14px" }}>
                  Place immediate simulated orders for <b>{activeStock}</b> at live market prices with realistic slippage & brokerage fees.
                </div>

                <div style={{ display: "flex", gap: "10px", alignItems: "center", marginBottom: "12px" }}>
                  <span style={{ fontSize: "13px", color: "#475569", fontWeight: "600" }}>Asset:</span>
                  <select
                    value={activeStock}
                    onChange={(e) => handleSelectStock(e.target.value)}
                    disabled={actionLoading}
                    style={{
                      flex: 1,
                      padding: "6px 10px",
                      borderRadius: "6px",
                      border: "1px solid #cbd5e1",
                      fontSize: "13px",
                      fontWeight: "700",
                      color: "#1e293b",
                      backgroundColor: "#f8fafc"
                    }}
                  >
                    {stocksList.map(s => (
                      <option key={s.symbol} value={s.symbol}>
                        {s.symbol} — {s.name} ({s.type})
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ display: "flex", gap: "10px", alignItems: "center", marginBottom: "16px" }}>
                  <span style={{ fontSize: "13px", color: "#475569", fontWeight: "500" }}>Shares:</span>
                  <input
                    type="number"
                    value={manualQty}
                    onChange={(e) => setManualQty(e.target.value)}
                    style={{ ...styles.fundInput, width: "100px" }}
                    min="1"
                  />
                  <span style={{ fontSize: "12px", color: "#94a3b8" }}>
                    (~₹{((parseInt(manualQty) || 0) * (displayPrice || 0)).toLocaleString('en-IN', { maximumFractionDigits: 0 })} est.)
                  </span>
                </div>

                <div style={{ display: "flex", gap: "10px" }}>
                  <button
                    onClick={() => handleManualTrade("BUY")}
                    disabled={actionLoading || !displayPrice}
                    style={{ ...styles.buyBtn, flex: 1 }}
                  >
                    {paperData?.position?.position_type === "SHORT" ? `Cover Short ${activeStock}` : `Buy Long ${activeStock}`}
                  </button>
                  <button
                    onClick={() => handleManualTrade("SELL")}
                    disabled={actionLoading || !displayPrice}
                    style={{ ...styles.sellBtn, flex: 1 }}
                  >
                    {paperData?.position?.position_type === "LONG" ? `Sell / Exit ${activeStock}` : `Short Sell ${activeStock}`}
                  </button>
                </div>
              </div>
            </div>

            {/* Paper Execution History Table */}
            <div style={styles.historyCard}>
              <div style={styles.cardHeaderRow}>
                <span style={{ fontSize: "15px", fontWeight: "700", color: "#0f172a" }}>
                  📜 Paper Trade Execution History
                </span>
                <span style={{ fontSize: "12px", color: "#64748b" }}>
                  {paperHistory.length} orders recorded
                </span>
              </div>

              <div style={styles.tableContainer}>
                <table style={styles.table}>
                  <thead>
                    <tr>
                      <th style={styles.th}>Time</th>
                      <th style={styles.th}>Asset</th>
                      <th style={styles.th}>Action</th>
                      <th style={styles.th}>Price</th>
                      <th style={styles.th}>Qty</th>
                      <th style={styles.th}>Fees & Taxes</th>
                      <th style={styles.th}>Net P&L</th>
                      <th style={styles.th}>Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paperHistory.length === 0 ? (
                      <tr>
                        <td colSpan="8" style={styles.noDataCell}>
                          No simulated trades executed yet. Waiting for market signals!
                        </td>
                      </tr>
                    ) : (
                      paperHistory.map((t, idx) => {
                        const dateObj     = new Date(t.time.replace(" ", "T"));
                        const displayTime = isNaN(dateObj)
                          ? t.time
                          : dateObj.toLocaleString("en-IN", {
                              day: "2-digit", month: "short",
                              hour: "2-digit", minute: "2-digit", hour12: false
                            });
                        const isSell = t.action === "SELL";
                        const netVal = t.net_pnl !== undefined ? t.net_pnl : t.pnl;
                        const pnlColor = (netVal ?? 0) >= 0 ? "#16a34a" : "#dc2626";

                        return (
                          <tr key={idx} style={styles.tr}>
                            <td style={styles.td}>{displayTime}</td>
                            <td style={{ ...styles.td, fontWeight: "700", color: "#2563eb" }}>
                              {t.stock || activeStock}
                            </td>
                            <td style={styles.td}>
                              <span style={{
                                ...styles.pillBadge,
                                ...(t.action === "BUY" ? signalBadgeStyle("BUY") : signalBadgeStyle("SELL"))
                              }}>
                                {t.action}
                              </span>
                            </td>
                            <td style={{ ...styles.td, fontWeight: "600" }}>₹{t.price}</td>
                            <td style={styles.td}>{t.quantity}</td>
                            <td style={{ ...styles.td, color: "#64748b" }}>
                              ₹{t.charges ?? "0.00"}
                            </td>
                            <td style={{
                              ...styles.td,
                              color: isSell ? pnlColor : "#94a3b8",
                              fontWeight: isSell ? "700" : "normal"
                            }}>
                              {isSell ? `${netVal >= 0 ? "+" : ""}₹${netVal}` : "—"}
                            </td>
                            <td style={styles.td}>
                              <span style={{
                                ...styles.reasonTag,
                                backgroundColor: t.reason === "AUTO_SQUARE_OFF" ? "#fef3c7" : "#f1f5f9",
                                color: t.reason === "AUTO_SQUARE_OFF" ? "#b45309" : "#64748b"
                              }}>
                                {t.reason === "AUTO_SQUARE_OFF" ? "⏰ 3:15 PM Square-Off" : t.reason || "SIGNAL"}
                              </span>
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </div>
            </>
          )}

          {/* ── 4. MODEL SIGNAL HISTORY (LIVE / ALL) ── */}
          {(activeTab === "LIVE" || activeTab === "ALL") && (
            <div style={styles.historyCard}>
              <div style={{ ...styles.cardHeaderRow, marginBottom: "10px" }}>
                <span style={{ fontSize: "15px", fontWeight: "700", color: "#0f172a" }}>
                  📜 Model Signal History ({activeStock})
                </span>
                <input
                  type="date"
                  value={filterDate}
                  onChange={(e) => setFilterDate(e.target.value)}
                  style={styles.dateFilterInput}
                />
              </div>

              <div style={styles.tableContainer}>
                <table style={styles.table}>
                  <thead>
                    <tr>
                      <th style={styles.th}>Time</th>
                      <th style={styles.th}>Asset</th>
                      <th style={styles.th}>Signal</th>
                      <th style={styles.th}>Trigger Price</th>
                      <th style={styles.th}>Target</th>
                      <th style={styles.th}>Confidence</th>
                      <th style={styles.th}>Sentiment</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredHistory.length === 0 ? (
                      <tr>
                        <td colSpan="7" style={styles.noDataCell}>
                          No signals generated for {activeStock} on this date.
                        </td>
                      </tr>
                    ) : (
                      filteredHistory.map((h, i) => {
                        const dateObj     = new Date(h.time.replace(" ", "T"));
                        const displayTime = isNaN(dateObj)
                          ? h.time
                          : dateObj.toLocaleString("en-IN", {
                              day: "2-digit", month: "short",
                              hour: "2-digit", minute: "2-digit", hour12: false
                            });

                        return (
                          <tr key={i} style={styles.tr}>
                            <td style={styles.td}>{displayTime}</td>
                            <td style={{ ...styles.td, fontWeight: "700", color: "#2563eb" }}>{h.stock || activeStock}</td>
                            <td style={styles.td}>
                              <span style={{
                                ...styles.pillBadge,
                                ...(h.type === "BUY" ? signalBadgeStyle("BUY") : signalBadgeStyle("SELL"))
                              }}>
                                {h.type}
                              </span>
                            </td>
                            <td style={{ ...styles.td, fontWeight: "600" }}>₹{h.price}</td>
                            <td style={styles.td}>{h.target ? `₹${h.target}` : "—"}</td>
                            <td style={{ ...styles.td, fontWeight: "600" }}>
                              {h.confidence != null ? `${Math.round(h.confidence * 100)}%` : "—"}
                            </td>
                            <td style={styles.td}>
                              <span style={{
                                ...styles.sentimentPill,
                                ...sentimentBadgeStyle(h.sentiment ?? "NEUTRAL")
                              }}>
                                {h.sentiment ?? "NEUTRAL"}
                              </span>
                            </td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          </div>

        {/* ── App Footer ── */}
        <div style={styles.footer}>
          Asset: <b>{data.stock} ({data.stock_name})</b> &nbsp;|&nbsp;
          Last Sync: {data.last_updated} &nbsp;|&nbsp;
          Status: {data.market_status} &nbsp;|&nbsp;
          <a href={`${BASE_URL}/health`} target="_blank" rel="noreferrer" style={{ color: "#2563eb", textDecoration: "none" }}>
            Backend Health
          </a>
        </div>

      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
// FULL-WIDTH MODERN LIGHT THEME STYLES
// ─────────────────────────────────────────────

const styles = {
  fullPageCenter: {
    minHeight: "100vh", width: "100%", backgroundColor: "#f8fafc",
    color: "#0f172a", fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif",
    margin: 0, padding: "20px 30px", boxSizing: "border-box"
  },
  card: {
    backgroundColor: "#ffffff", padding: "28px 36px", borderRadius: "18px",
    width: "100%", maxWidth: "100%", border: "1px solid #e2e8f0",
    boxShadow: "0 4px 20px -2px rgba(0, 0, 0, 0.05)",
    boxSizing: "border-box"
  },
  appHeader: {
    display: "flex", justifyContent: "space-between", alignItems: "center",
    marginBottom: "16px"
  },
  logoIcon: {
    fontSize: "24px", backgroundColor: "#eff6ff", width: "42px", height: "42px",
    borderRadius: "10px", display: "flex", alignItems: "center", justifyContent: "center",
    border: "1px solid #dbeafe"
  },
  title: {
    margin: 0, fontSize: "22px", fontWeight: "800", color: "#0f172a", letterSpacing: "-0.5px"
  },
  subTitle: { fontSize: "12px", color: "#64748b" },
  activeAssetBadge: {
    display: "flex", alignItems: "center", gap: "6px",
    backgroundColor: "#eff6ff", border: "1px solid #bfdbfe", padding: "6px 14px",
    borderRadius: "20px"
  },
  marketStatusBadge: {
    display: "flex", alignItems: "center", gap: "6px",
    padding: "6px 14px", borderRadius: "20px", fontSize: "12px", fontWeight: "600",
    border: "1px solid"
  },

  // ── Stock Selector Bar Styles ──
  stockSelectorCard: {
    backgroundColor: "#f8fafc", padding: "14px 18px", borderRadius: "12px",
    border: "1px solid #e2e8f0", marginBottom: "18px", display: "flex", flexDirection: "column", gap: "10px"
  },
  selectorHeaderRow: {
    display: "flex", justifyContent: "space-between", alignItems: "center"
  },
  stockPillsRow: {
    display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center"
  },
  stockPillBtn: {
    padding: "6px 14px", borderRadius: "20px", border: "1px solid",
    fontSize: "12px", cursor: "pointer", transition: "all 0.15s ease",
    display: "flex", alignItems: "center", gap: "4px"
  },
  moreStocksDropdown: {
    backgroundColor: "#ffffff", color: "#0f172a", border: "1px solid #cbd5e1",
    padding: "6px 12px", borderRadius: "8px", fontSize: "12px", fontWeight: "600",
    outline: "none", cursor: "pointer", marginLeft: "auto"
  },


  noticeBanner: {
    padding: "10px 14px", borderRadius: "10px", marginBottom: "16px",
    fontSize: "13px", textAlign: "center", fontWeight: "500", border: "1px solid"
  },
  errorBanner: {
    backgroundColor: "#fef2f2", color: "#b91c1c", padding: "10px 14px",
    borderRadius: "10px", marginBottom: "16px", fontSize: "13px", textAlign: "center",
    border: "1px solid #fecaca"
  },
  chartCard: {
    backgroundColor: "#ffffff", padding: "20px", borderRadius: "14px",
    border: "1px solid #e2e8f0", boxShadow: "0 1px 3px rgba(0,0,0,0.03)"
  },
  contentSection: { display: "flex", flexDirection: "column", gap: "16px" },

  // ── Paper Trading Styles ──
  deskHeader: {
    display: "flex", justifyContent: "space-between", alignItems: "center",
    backgroundColor: "#f8fafc", padding: "14px 20px", borderRadius: "12px",
    border: "1px solid #e2e8f0"
  },
  sectionHeaderTitle: { fontSize: "15px", fontWeight: "700", color: "#0f172a" },
  autoTradeBtn: {
    padding: "7px 16px", borderRadius: "20px", color: "#ffffff",
    border: "none", fontSize: "12px", fontWeight: "600", cursor: "pointer",
    boxShadow: "0 1px 2px rgba(0,0,0,0.05)"
  },
  metricsGrid: {
    display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(250px, 1fr))", gap: "14px"
  },
  metricCard: {
    backgroundColor: "#f8fafc", padding: "18px 20px", borderRadius: "12px",
    border: "1px solid #e2e8f0", display: "flex", flexDirection: "column", gap: "4px"
  },
  metricLabel: { fontSize: "12px", color: "#64748b", fontWeight: "500" },
  metricValue: { fontSize: "22px", fontWeight: "800", letterSpacing: "-0.5px" },
  metricHint:  { fontSize: "11px", color: "#94a3b8", marginTop: "2px" },

  fundsCard: {
    backgroundColor: "#ffffff", padding: "18px 20px", borderRadius: "12px",
    border: "1px solid #e2e8f0", boxShadow: "0 1px 3px rgba(0,0,0,0.03)"
  },
  fundPillBtn: {
    backgroundColor: "#eff6ff", color: "#2563eb", border: "1px solid #bfdbfe",
    padding: "8px 16px", borderRadius: "8px", fontSize: "12px", fontWeight: "600",
    cursor: "pointer", transition: "all 0.15s ease"
  },
  resetBtn: {
    backgroundColor: "transparent", color: "#dc2626", border: "1px solid #fecaca",
    padding: "5px 12px", borderRadius: "6px", fontSize: "11px", fontWeight: "500",
    cursor: "pointer"
  },
  fundInput: {
    backgroundColor: "#f8fafc", color: "#0f172a", border: "1px solid #cbd5e1",
    padding: "8px 12px", borderRadius: "8px", fontSize: "13px", width: "120px",
    outline: "none"
  },
  addFundSubmitBtn: {
    backgroundColor: "#2563eb", color: "#ffffff", border: "none",
    padding: "8px 16px", borderRadius: "8px", fontSize: "12px", fontWeight: "600",
    cursor: "pointer"
  },

  tradingGrid: {
    display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(440px, 1fr))", gap: "16px"
  },
  positionCard: {
    backgroundColor: "#ffffff", padding: "20px", borderRadius: "14px",
    border: "1px solid #e2e8f0", boxShadow: "0 1px 3px rgba(0,0,0,0.03)"
  },
  cardHeaderRow: {
    display: "flex", justifyContent: "space-between", alignItems: "center",
    marginBottom: "14px"
  },
  activeBadge: {
    backgroundColor: "#dbeafe", color: "#1d4ed8", padding: "3px 10px",
    borderRadius: "12px", fontSize: "11px", fontWeight: "700"
  },
  idleBadge: {
    backgroundColor: "#f1f5f9", color: "#64748b", padding: "3px 10px",
    borderRadius: "12px", fontSize: "11px", fontWeight: "500"
  },
  posGrid: {
    display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "12px",
    backgroundColor: "#f8fafc", padding: "16px", borderRadius: "10px",
    border: "1px solid #edf2f7"
  },
  posItem: { display: "flex", flexDirection: "column", gap: "2px", fontSize: "13px" },
  posLabel: { fontSize: "11px", color: "#64748b" },
  livePnlBanner: {
    display: "flex", justifyContent: "space-between", alignItems: "center",
    marginTop: "14px", padding: "14px 16px", borderRadius: "10px",
    backgroundColor: "#f8fafc", border: "1px solid #e2e8f0"
  },
  squareOffBtn: {
    backgroundColor: "#dc2626", color: "#ffffff", border: "none",
    padding: "7px 16px", borderRadius: "8px", fontSize: "12px", fontWeight: "600",
    cursor: "pointer"
  },
  emptyStateBox: {
    textAlign: "center", padding: "32px 16px", backgroundColor: "#f8fafc",
    borderRadius: "10px", border: "1px dashed #cbd5e1"
  },

  manualTradeBox: {
    backgroundColor: "#ffffff", padding: "20px", borderRadius: "14px",
    border: "1px solid #e2e8f0", boxShadow: "0 1px 3px rgba(0,0,0,0.03)",
    display: "flex", flexDirection: "column", justifyContent: "space-between"
  },
  buyBtn: {
    backgroundColor: "#16a34a", color: "#ffffff", border: "none",
    padding: "9px 18px", borderRadius: "8px", fontSize: "13px", fontWeight: "700",
    cursor: "pointer"
  },
  sellBtn: {
    backgroundColor: "#dc2626", color: "#ffffff", border: "none",
    padding: "9px 18px", borderRadius: "8px", fontSize: "13px", fontWeight: "700",
    cursor: "pointer"
  },

  historyCard: {
    backgroundColor: "#ffffff", padding: "20px", borderRadius: "14px",
    border: "1px solid #e2e8f0"
  },
  tableContainer: {
    maxHeight: "380px", overflowY: "auto", border: "1px solid #f1f5f9",
    borderRadius: "10px"
  },
  table: { width: "100%", borderCollapse: "collapse" },
  th: {
    padding: "12px 14px", backgroundColor: "#f8fafc", color: "#64748b",
    fontSize: "12px", fontWeight: "600", textAlign: "left",
    borderBottom: "1px solid #e2e8f0"
  },
  tr: { borderBottom: "1px solid #f1f5f9" },
  td: { padding: "12px 14px", fontSize: "13px", whiteSpace: "nowrap", color: "#334155" },
  noDataCell: { textAlign: "center", padding: "36px", color: "#94a3b8", fontSize: "14px" },
  pillBadge: {
    padding: "3px 10px", borderRadius: "6px", fontSize: "11px", fontWeight: "700",
    display: "inline-block", border: "1px solid"
  },
  reasonTag: {
    backgroundColor: "#f1f5f9", padding: "3px 10px", borderRadius: "6px",
    fontSize: "11px", color: "#64748b", fontWeight: "500"
  },

  // ── Live Signals View Light Theme ──
  closedCard: {
    backgroundColor: "#fffbeb", border: "1px solid #fef3c7",
    padding: "18px 22px", borderRadius: "12px", display: "flex", flexDirection: "column", gap: "10px"
  },
  closedRowBar: {
    display: "flex", justifyContent: "space-between", fontSize: "13px",
    color: "#64748b", borderTop: "1px solid #fef3c7", paddingTop: "10px"
  },
  priceHeroCard: {
    display: "flex", justifyContent: "space-between", alignItems: "center",
    backgroundColor: "#f8fafc", padding: "24px 30px", borderRadius: "14px",
    border: "1px solid #e2e8f0"
  },
  finalBadge: {
    padding: "9px 24px", borderRadius: "10px", fontSize: "16px",
    fontWeight: "800", letterSpacing: "0.5px"
  },
  indicatorsCard: {
    display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "14px"
  },
  indicatorItem: {
    backgroundColor: "#f8fafc", padding: "16px", borderRadius: "10px",
    border: "1px solid #e2e8f0", display: "flex", flexDirection: "column"
  },
  indLabel: { fontSize: "12px", color: "#64748b", fontWeight: "500" },
  sentimentPill: {
    padding: "3px 12px", borderRadius: "12px", fontSize: "11px",
    fontWeight: "700", display: "inline-block"
  },
  mlCard: {
    backgroundColor: "#f8fafc", padding: "18px 22px", borderRadius: "12px",
    border: "1px solid #e2e8f0", display: "flex", flexDirection: "column", gap: "12px"
  },
  progressBarTrack: {
    height: "10px", backgroundColor: "#e2e8f0", borderRadius: "5px", overflow: "hidden"
  },
  progressBarFill: {
    height: "100%", transition: "width 0.4s ease-in-out", borderRadius: "5px"
  },
  dateFilterInput: {
    backgroundColor: "#f8fafc", color: "#0f172a", border: "1px solid #cbd5e1",
    padding: "7px 12px", borderRadius: "8px", fontSize: "12px", outline: "none"
  },

  footer: {
    marginTop: "20px", fontSize: "12px", color: "#94a3b8", textAlign: "center"
  },
  loadingBox: { display: "flex", flexDirection: "column", alignItems: "center", gap: "12px" },
  loadingText: { color: "#2563eb", fontSize: "16px", fontWeight: "600" }
};

export default App;
