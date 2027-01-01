"""Network services: power-cut-resilient Wi-Fi, Google Sheet watchlist sync,
and Yahoo Finance quote fetcher with RAM-only caching.
"""

import gc
import os
import ssl
import time
import wifi
import socketpool
import adafruit_requests


DEFAULT_WATCHLIST = [
    {"ticker": "NVDA", "display": ""},
    {"ticker": "AAPL", "display": ""},
    {"ticker": "TSLA", "display": ""},
    {"ticker": "MSFT", "display": ""},
    {"ticker": "BTC-USD", "display": "BTC"},
]

HTTP_TIMEOUT_SECONDS = 10
WIFI_CHECK_INTERVAL_SECONDS = 15
HEADERS = {"User-Agent": "Mozilla/5.0"}


def _clamp_int(val, low: int, high: int, fallback: int) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return fallback
    if n < low:
        return low
    if n > high:
        return high
    return n


def encode_ticker(ticker: str) -> str:
    return (
        ticker.replace("%", "%25")
        .replace("^", "%5E")
        .replace("=", "%3D")
        .replace(" ", "%20")
    )


def parse_watchlist_payload(data, current_config: dict):
    if not isinstance(data, dict) or data.get("ok") is not True:
        raise ValueError(f"Watchlist endpoint error: {data}")

    raw_cfg = data.get("config") or {}
    new_cfg = {
        "display_seconds": _clamp_int(
            raw_cfg.get("display_seconds"), 2, 120, current_config["display_seconds"]
        ),
        "refresh_seconds": _clamp_int(
            raw_cfg.get("refresh_seconds"), 30, 3600, current_config["refresh_seconds"]
        ),
        "quote_cache_seconds": _clamp_int(
            raw_cfg.get("quote_cache_seconds"), 15, 600, current_config["quote_cache_seconds"]
        ),
    }

    new_items = []
    seen = set()
    for row in data.get("watchlist") or []:
        if not isinstance(row, dict):
            continue
        ticker = str(row.get("ticker") or "").strip().upper()
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        disp = str(row.get("display") or "").strip().upper()[:4]
        new_items.append({"ticker": ticker, "display": disp})

    return new_items, new_cfg


class NetServices:
    def __init__(self):
        self.ssid = os.getenv("CIRCUITPY_WIFI_SSID") or ""
        self.password = os.getenv("CIRCUITPY_WIFI_PASSWORD") or ""
        self.watchlist_url = os.getenv("WATCHLIST_URL") or ""
        self.watchlist_token = os.getenv("WATCHLIST_TOKEN") or ""

        self.config = {
            "display_seconds": 8,
            "refresh_seconds": 300,
            "quote_cache_seconds": 60,
        }

        self.watchlist = list(DEFAULT_WATCHLIST)
        self.quote_cache = {}
        self.last_watchlist_sync = -999999.0
        self.last_sync_ok = False
        self.last_sync_error = ""
        self.last_wifi_check = 0.0

        self.pool = None
        self.requests = None

    def connect_wifi(self, on_retry=None):
        """Connect to Wi-Fi with resilient retries (handles router reboot after power cut).

        If CircuitPython Web Workflow already connected Wi-Fi before code.py started,
        reuse the active connection so Web Workflow stays uninterrupted.
        """
        if not (wifi.radio.connected and wifi.radio.ipv4_address):
            attempt = 0
            while True:
                attempt += 1
                try:
                    wifi.radio.connect(self.ssid, self.password)
                    break
                except Exception as e:
                    print(f"Wi-Fi connect attempt {attempt} failed:", e)
                    if on_retry is not None:
                        on_retry(attempt)
                    delay = min(10, 2 * attempt)
                    time.sleep(delay)
        else:
            print("Reusing existing Wi-Fi connection (Web Workflow active)")

        self.pool = socketpool.SocketPool(wifi.radio)
        self.requests = adafruit_requests.Session(self.pool, ssl.create_default_context())
        self.last_wifi_check = time.monotonic()
        print("Wi-Fi connected:", self.get_ip())

    def ensure_wifi(self, now: float) -> bool:
        """Non-intrusive runtime watchdog: reconnects if router drops or reboots."""
        if (now - self.last_wifi_check) < WIFI_CHECK_INTERVAL_SECONDS:
            return wifi.radio.connected
        self.last_wifi_check = now
        if wifi.radio.connected:
            return True
        print("Wi-Fi disconnected; attempting reconnect...")
        try:
            wifi.radio.connect(self.ssid, self.password)
            print("Wi-Fi reconnected:", self.get_ip())
            return True
        except Exception as e:
            print("Wi-Fi reconnect failed:", e)
            return False

    def get_ip(self) -> str:
        ip = wifi.radio.ipv4_address
        return str(ip) if ip else ""

    def get_rssi(self):
        ap = wifi.radio.ap_info
        return ap.rssi if ap else None

    def sync_watchlist(self, force: bool = False) -> bool:
        if not self.watchlist_url or self.requests is None:
            return False

        now = time.monotonic()
        if not force and (now - self.last_watchlist_sync) < self.config["refresh_seconds"]:
            return True

        sep = "&" if "?" in self.watchlist_url else "?"
        url = (
            f"{self.watchlist_url}{sep}token={self.watchlist_token}"
            if self.watchlist_token
            else self.watchlist_url
        )

        try:
            response = self.requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT_SECONDS)
            try:
                data = response.json()
            finally:
                response.close()

            new_items, new_cfg = parse_watchlist_payload(data, self.config)
            self.config.update(new_cfg)
            if new_items:
                self.watchlist = new_items
                active = {item["ticker"] for item in self.watchlist}
                for cached_ticker in list(self.quote_cache.keys()):
                    if cached_ticker not in active:
                        del self.quote_cache[cached_ticker]
                print(f"Synced {len(self.watchlist)} tickers from sheet (cfg={self.config})")
                self.last_watchlist_sync = now
                self.last_sync_ok = True
                self.last_sync_error = ""
                return True
            else:
                print("Sheet returned 0 enabled tickers; keeping previous watchlist")
                self.last_watchlist_sync = now
                self.last_sync_ok = False
                self.last_sync_error = "0 enabled tickers"
                return False
        except Exception as e:
            print("Watchlist sync failed; keeping previous watchlist:", e)
            self.last_watchlist_sync = now - max(0, self.config["refresh_seconds"] - 60)
            self.last_sync_ok = False
            self.last_sync_error = str(e)[:60]
            return False
        finally:
            gc.collect()

    def get_quote(self, ticker: str, force: bool = False) -> dict:
        now = time.monotonic()
        cached = self.quote_cache.get(ticker)
        if not force and cached and (now - cached["ts"]) < self.config["quote_cache_seconds"]:
            return cached

        encoded = encode_ticker(ticker)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?interval=1d&range=1d"
        response = self.requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT_SECONDS)
        try:
            data = response.json()
        finally:
            response.close()

        meta = data["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        prev_close = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price)
        pct_change = ((price - prev_close) / prev_close) * 100.0 if prev_close else 0.0

        entry = {
            "price": price,
            "pct": pct_change,
            "currency": meta.get("currency") or "",
            "instrument_type": meta.get("instrumentType") or "",
            "ts": now,
        }
        self.quote_cache[ticker] = entry
        return entry

    def get_sync_status(self, now: float) -> dict:
        ago = None
        if self.last_watchlist_sync > 0:
            ago = int(max(0, now - self.last_watchlist_sync))
        return {
            "configured": bool(self.watchlist_url),
            "ok": self.last_sync_ok,
            "ago_seconds": ago,
            "ticker_count": len(self.watchlist),
            "error": self.last_sync_error,
            "display_seconds": self.config["display_seconds"],
            "refresh_seconds": self.config["refresh_seconds"],
            "quote_cache_seconds": self.config["quote_cache_seconds"],
        }
