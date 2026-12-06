# sentiment/news_sentiment.py

import yfinance as yf
import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
from datetime import datetime
import time

# ─────────────────────────────────────────────
# SETUP
# ─────────────────────────────────────────────

analyzer          = SentimentIntensityAnalyzer()
news_cache        = {}
CACHE_EXPIRY_MINS = 30
MAX_RETRIES       = 1

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def score_to_sentiment(avg_score: float) -> str:
    if avg_score >= 0.05:
        return "POSITIVE"
    elif avg_score <= -0.05:
        return "NEGATIVE"
    return "NEUTRAL"


def analyze_headlines(headlines: list) -> str:
    """Run VADER on a list of headlines and return sentiment label."""
    if not headlines:
        return "NEUTRAL"

    scores = []
    for headline in headlines:
        vs = analyzer.polarity_scores(headline)
        scores.append(vs['compound'])
        print(f"   • {headline[:70]}")
        print(f"     Score: {vs['compound']:.2f}")

    avg   = sum(scores) / len(scores)
    label = score_to_sentiment(avg)
    print(f"📰 Avg Score: {avg:.2f} → {label}")
    return label


# ─────────────────────────────────────────────
# METHOD 1: yfinance (primary)
# ─────────────────────────────────────────────

def fetch_via_yfinance(stock_symbol: str) -> str | None:
    """
    Try fetching news via yfinance with retries.
    Returns sentiment string or None if failed.
    """
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            print(f"   🔄 yfinance attempt {attempt}/{MAX_RETRIES}...")
            ticker = yf.Ticker(f"{stock_symbol}.NS")
            news   = ticker.news

            if not news:
                return None

            headlines = []
            for item in news[:5]:
                title = (
                    item.get('title')                    or
                    item.get('content', {}).get('title') or
                    item.get('headline')                 or
                    item.get('description', '')
                )
                if title and isinstance(title, str) and len(title) > 5:
                    headlines.append(title.strip())

            if not headlines:
                return None

            return analyze_headlines(headlines)

        except Exception as e:
            print(f"   ⚠️ yfinance attempt {attempt} failed: {e}")
            time.sleep(2 * attempt)   # wait 2s, 4s, 6s between retries

    return None   # all retries failed


# ─────────────────────────────────────────────
# METHOD 2: RSS Feed fallback (no API key needed)
# ─────────────────────────────────────────────

def fetch_via_rss(stock_symbol: str) -> str | None:
    """
    Fallback: Fetch news from Google News RSS feed.
    Works even when Yahoo Finance blocks requests.
    """
    try:
        print(f"   📡 Trying RSS fallback for {stock_symbol}...")

        # Google News RSS — searches for company name
        company_map = {
            "SBIN":     "State Bank of India",
            "RELIANCE": "Reliance Industries",
            "INFY":     "Infosys",
            "TCS":      "Tata Consultancy Services",
            "HDFCBANK": "HDFC Bank",
            "ICICIBANK": "ICICI Bank",
        }

        query   = company_map.get(stock_symbol, stock_symbol)
        url     = f"https://news.google.com/rss/search?q={query}+stock&hl=en-IN&gl=IN&ceid=IN:en"
        headers = {"User-Agent": "Mozilla/5.0"}

        resp = requests.get(url, headers=headers, timeout=10)

        if resp.status_code != 200:
            print(f"   ⚠️ RSS returned status {resp.status_code}")
            return None

        # Parse titles from RSS XML manually (no extra lib needed)
        import re
        titles = re.findall(r'<title><!\[CDATA\[(.*?)\]\]></title>', resp.text)
        titles = [t for t in titles if query.split()[0] in t or stock_symbol in t][:5]

        if not titles:
            # Try simpler parse
            titles = re.findall(r'<title>(.*?)</title>', resp.text)[2:7]

        if not titles:
            print("   ⚠️ No titles found in RSS")
            return None

        print(f"   📋 RSS found {len(titles)} headlines")
        return analyze_headlines(titles)

    except Exception as e:
        print(f"   ⚠️ RSS fallback failed: {e}")
        return None


# ─────────────────────────────────────────────
# MAIN FUNCTION
# ─────────────────────────────────────────────

def get_news_sentiment(stock_symbol: str) -> str:
    """
    Fetches news sentiment for a stock using:
    1. yfinance (primary, with retries)
    2. Google News RSS (fallback)
    3. NEUTRAL (last resort)

    Results cached for 30 mins.
    """
    now = datetime.now()

    # ── Check cache ──
    if stock_symbol in news_cache:
        cached_sentiment, cached_time = news_cache[stock_symbol]
        mins_elapsed = (now - cached_time).total_seconds() / 60
        if mins_elapsed < CACHE_EXPIRY_MINS:
            print(f"📰 Cached sentiment for {stock_symbol}: {cached_sentiment}")
            return cached_sentiment

    print(f"\n🔎 Fetching news for {stock_symbol}...")

    # ── Try Method 1: yfinance ──
    sentiment = fetch_via_yfinance(stock_symbol)

    # ── Try Method 2: RSS fallback ──
    if sentiment is None:
        sentiment = fetch_via_rss(stock_symbol)

    # ── Last resort ──
    if sentiment is None:
        print(f"⚠️ All methods failed. Defaulting to NEUTRAL.")
        sentiment = "NEUTRAL"

    # ── Cache result ──
    news_cache[stock_symbol] = (sentiment, now)
    print(f"✅ Final Sentiment for {stock_symbol}: {sentiment}\n")
    return sentiment


# ─────────────────────────────────────────────
# TEST
# python sentiment/news_sentiment.py
# ─────────────────────────────────────────────

if __name__ == "__main__":
    print(get_news_sentiment("SBIN"))
    print(get_news_sentiment("RELIANCE"))