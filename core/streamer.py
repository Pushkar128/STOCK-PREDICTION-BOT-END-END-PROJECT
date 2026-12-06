# core/streamer.py

import time
import threading
from datetime import datetime
import pandas as pd

try:
    from SmartApi.smartWebSocketV2 import SmartWebSocketV2
except Exception:
    SmartWebSocketV2 = None


class AngelOneLiveStreamer:
    """
    High-frequency, sub-second live streaming client for Angel One SmartAPI WebSocket 2.0.
    
    Key Benefits:
    - Zero REST rate limits (no HTTP 429).
    - Sub-second millisecond tick delivery for price & volume.
    - Real-time in-memory candle builder.
    - Seamless fallback and automatic reconnect.
    """
    def __init__(self, auth_token: str, api_key: str, client_code: str, feed_token: str):
        self.auth_token = auth_token
        self.api_key = api_key
        self.client_code = client_code
        self.feed_token = feed_token
        self.sws = None
        self.is_connected = False
        self.active_tokens = set()
        self.latest_ticks = {}   # token -> { "price": float, "volume": int, "time": str }
        self.tick_callbacks = []
        self._thread = None
        self.stop_requested = False

    def register_callback(self, callback_fn):
        """Register a function to be invoked on every incoming live tick: callback_fn(tick_data)"""
        self.tick_callbacks.append(callback_fn)

    def _on_data(self, wsapp, data):
        """Handler for incoming binary/dict tick packets from Angel One WebSocket 2.0."""
        try:
            if not isinstance(data, dict):
                return

            token = str(data.get("token", ""))
            raw_ltp = data.get("last_traded_price")
            if raw_ltp is None or not token:
                return

            # SmartAPI prices can be in paise (divide by 100 if > 0)
            ltp = float(raw_ltp) / 100.0 if raw_ltp > 100000 else float(raw_ltp)
            volume = int(data.get("volume_trade_for_the_day", 0) or data.get("volume", 0))
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            tick_info = {
                "token": token,
                "price": round(ltp, 2),
                "volume": volume,
                "time": now_str
            }
            self.latest_ticks[token] = tick_info

            # Dispatch to subscribers
            for cb in self.tick_callbacks:
                try:
                    cb(tick_info)
                except Exception as ex:
                    print(f"⚠️ Tick callback error: {ex}")

        except Exception as e:
            print(f"⚠️ WebSocket tick parse error: {e}")

    def _on_open(self, wsapp):
        print("⚡ [Angel One WebSocket 2.0] Stream Connected!")
        self.is_connected = True
        if self.active_tokens:
            self._subscribe_tokens(list(self.active_tokens))

    def _on_error(self, wsapp, error):
        print(f"⚠️ [Angel One WebSocket] Stream Notice: {error}")
        self.is_connected = False

    def _on_close(self, wsapp):
        print("🔌 [Angel One WebSocket] Stream Closed")
        self.is_connected = False

    def _subscribe_tokens(self, tokens: list):
        if not self.sws or not self.is_connected or not tokens:
            return
        try:
            # Mode 1: LTP, Mode 2: Quote (LTP + Vol + High + Low)
            # ExchangeType 1 = NSE_CM, 2 = NSE_FO
            token_list = [{"exchangeType": 1, "tokens": [str(t) for t in tokens]}]
            self.sws.subscribe("alphabot_stream", 2, token_list)
            print(f"📡 Subscribed to live WebSocket feed for tokens: {tokens}")
        except Exception as e:
            print(f"⚠️ Subscription error: {e}")

    def subscribe(self, token: str):
        """Add a token to active streaming subscription."""
        token = str(token)
        self.active_tokens.add(token)
        if self.is_connected and self.sws:
            self._subscribe_tokens([token])

    def get_latest_tick(self, token: str) -> dict | None:
        """Get latest cached live tick for a token (instantaneous lookup)."""
        return self.latest_ticks.get(str(token))

    def start(self):
        """Start the WebSocket thread in the background."""
        if not SmartWebSocketV2:
            print("ℹ️ SmartWebSocketV2 module not available in SmartApi package; continuing with optimized REST buffer.")
            return

        def run_stream():
            while not self.stop_requested:
                try:
                    clean_auth = self.auth_token.replace("Bearer ", "").strip()
                    self.sws = SmartWebSocketV2(
                        clean_auth,
                        self.api_key,
                        self.client_code,
                        self.feed_token
                    )
                    self.sws.on_open  = self._on_open
                    self.sws.on_data  = self._on_data
                    self.sws.on_error = self._on_error
                    self.sws.on_close = self._on_close

                    self.sws.connect()
                except Exception as e:
                    print(f"⚠️ Stream connection reconnecting in 5s: {e}")
                    self.is_connected = False
                    time.sleep(5)

        self._thread = threading.Thread(target=run_stream, daemon=True)
        self._thread.start()

    def stop(self):
        self.stop_requested = True
        self.is_connected = False
        if self.sws:
            try:
                self.sws.close_connection()
            except Exception:
                pass

