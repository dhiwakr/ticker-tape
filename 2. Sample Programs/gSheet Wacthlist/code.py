import gc
import os
import ssl
import time
import wifi
import socketpool
import displayio
import terminalio
import adafruit_requests
from adafruit_matrixportal.matrix import Matrix
from adafruit_display_text.label import Label
from adafruit_bitmap_font import bitmap_font

# --- 1. DEFAULTS & REMOTE CONFIG ---
# Used on cold boot if WATCHLIST_URL is unset or unreachable.
DEFAULT_WATCHLIST = [
    {"ticker": "NVDA", "display": ""},
    {"ticker": "AAPL", "display": ""},
    {"ticker": "TSLA", "display": ""},
    {"ticker": "MSFT", "display": ""},
    {"ticker": "BTC-USD", "display": "BTC"},
]

config = {
    "display_seconds": 8,       # Overridden by Config tab in Google Sheet
    "refresh_seconds": 300,     # How often to re-sync watchlist from Google Sheet
    "quote_cache_seconds": 60,  # Yahoo Finance in-memory quote cache TTL
}

WATCHLIST_URL = os.getenv("WATCHLIST_URL") or ""
WATCHLIST_TOKEN = os.getenv("WATCHLIST_TOKEN") or ""
HTTP_TIMEOUT_SECONDS = 10

# --- 2. DISPLAY & FONT INITIALIZATION (64x32) ---
DISPLAY_WIDTH = 64
DISPLAY_HEIGHT = 32

COLOR_SYMBOL = 0xFFFFFF
COLOR_UP = 0x00FF00
COLOR_DOWN = 0xFF0000
COLOR_SYNC = 0x0DDC56           # Emerald-mint (4-bit HUB75 renders ~#00DD55; swap to 0xFFAA00 for amber)
COLOR_AMBER = 0xFFAA00
COLOR_ERROR = 0xFF8800

CURRENCY_SYMBOLS = {
    "USD": "$",
    "INR": "₹",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
    "CNY": "¥",
}

matrix = Matrix(width=DISPLAY_WIDTH, height=DISPLAY_HEIGHT, bit_depth=4)
display = matrix.display

# Price font priority: (path, baseline_y)
# Patched 7x13B.bdf / spleen-8x16.bdf include ₹ (U+20B9) alongside $, €, £, ¥.
PRICE_FONT_CANDIDATES = (
    ("/fonts/spleen-8x16.bdf", 29),
    ("/fonts/helvB14.pcf", 29),
    ("/fonts/8x13B.bdf", 29),
    ("/fonts/7x13B.bdf", 28),
)

price_font = terminalio.FONT
price_baseline_y = 30
HAS_CUSTOM_PRICE_FONT = False

for font_path, baseline_y in PRICE_FONT_CANDIDATES:
    try:
        price_font = bitmap_font.load_font(font_path)
        price_font.load_glyphs("$€£¥₹0123456789.,+- ")
        price_baseline_y = baseline_y
        HAS_CUSTOM_PRICE_FONT = True
        print(f"Loaded price font: {font_path}")
        break
    except OSError:
        continue

# --- 2A. STARTUP SPLASH SCREEN (1px bordered rectangle + centered status text) ---
_border_bitmap = displayio.Bitmap(DISPLAY_WIDTH, DISPLAY_HEIGHT, 2)
for _x in range(DISPLAY_WIDTH):
    _border_bitmap[_x, 0] = 1
    _border_bitmap[_x, DISPLAY_HEIGHT - 1] = 1
for _y in range(DISPLAY_HEIGHT):
    _border_bitmap[0, _y] = 1
    _border_bitmap[DISPLAY_WIDTH - 1, _y] = 1

_border_palette = displayio.Palette(2)
_border_palette.make_transparent(0)
_border_palette[1] = COLOR_DOWN

_splash_line1 = Label(
    terminalio.FONT,
    text="",
    color=COLOR_DOWN,
    anchor_point=(0.0, 0.0),
    anchored_position=(2, 4),
)
_splash_line2 = Label(
    terminalio.FONT,
    text="",
    color=COLOR_DOWN,
    anchor_point=(0.0, 0.0),
    anchored_position=(2, 16),
)

splash_group = displayio.Group()
splash_group.append(displayio.TileGrid(_border_bitmap, pixel_shader=_border_palette))
splash_group.append(_splash_line1)
splash_group.append(_splash_line2)


def _splash_center_x(text: str) -> int:
    # terminalio.FONT is 6px/char with 1px trailing blank col; '!' sits narrower on the right.
    lit_w = max(0, len(text) * 6 - (3 if text.endswith("!") else 1))
    return max(2, (DISPLAY_WIDTH - lit_w) // 2)


def show_splash(line1: str, line2: str, color: int):
    _border_palette[1] = color
    _splash_line1.color = color
    _splash_line2.color = color
    if line2:
        _splash_line1.text = line1
        _splash_line1.anchored_position = (_splash_center_x(line1), 4)
        _splash_line2.text = line2
        _splash_line2.anchored_position = (_splash_center_x(line2), 16)
    else:
        _splash_line1.text = line1
        _splash_line1.anchored_position = (_splash_center_x(line1), 10)
        _splash_line2.text = ""
    if display.root_group is not splash_group:
        display.root_group = splash_group
    time.sleep(0.05)


# --- 2B. MAIN QUOTE DISPLAY GROUP ---
# Top-Left: White ticker symbol (max 4 chars).
# terminalio.FONT (6x12) has 2px built-in top padding -> y=0 lights rows 2..9.
symbol_label = Label(
    terminalio.FONT,
    text="",
    color=COLOR_SYMBOL,
    anchor_point=(0.0, 0.0),
    anchored_position=(1, 0),
)

# Top-Right: Daily % delta, right-aligned (x=63 keeps a 1px right margin symmetric with x=1).
pct_label = Label(
    terminalio.FONT,
    text="",
    color=COLOR_UP,
    anchor_point=(1.0, 0.0),
    anchored_position=(DISPLAY_WIDTH - 1, 0),
)

# Bottom Row: Centered full-width live price on a locked baseline.
price_label = Label(
    price_font,
    text="",
    color=COLOR_UP,
    scale=1,
    base_alignment=True,
    x=0,
    y=price_baseline_y,
)

main_group = displayio.Group()
main_group.append(symbol_label)
main_group.append(pct_label)
main_group.append(price_label)


def _center_price_label():
    bx, _, bw, _ = price_label.bounding_box
    price_label.x = (DISPLAY_WIDTH - bw * price_label.scale) // 2 - bx * price_label.scale


# --- 3. WIFI & HTTP SESSION (WITH STARTUP SEQUENCE) ---
show_splash("CONNECTING", "TO WIFI", COLOR_DOWN)
wifi.radio.connect(
    os.getenv("CIRCUITPY_WIFI_SSID"),
    os.getenv("CIRCUITPY_WIFI_PASSWORD"),
)
show_splash("CONNECTED!", "", COLOR_UP)
time.sleep(1.2)

pool = socketpool.SocketPool(wifi.radio)
requests = adafruit_requests.Session(pool, ssl.create_default_context())
HEADERS = {"User-Agent": "Mozilla/5.0"}

watchlist = list(DEFAULT_WATCHLIST)
quote_cache = {}
last_watchlist_sync = -999999.0


# --- 4. FORMATTING HELPERS ---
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


def _encode_ticker(ticker: str) -> str:
    return (
        ticker.replace("%", "%25")
        .replace("^", "%5E")
        .replace("=", "%3D")
        .replace(" ", "%20")
    )


def _format_number(value: float, decimals: int) -> str:
    # CircuitPython's float formatter ignores ',', so insert thousands commas manually.
    neg = value < 0
    raw = f"{abs(value):.{decimals}f}"
    if "." in raw:
        int_part, frac_part = raw.split(".")
    else:
        int_part, frac_part = raw, ""

    groups = []
    while len(int_part) > 3:
        groups.append(int_part[-3:])
        int_part = int_part[:-3]
    groups.append(int_part)
    formatted = ",".join(reversed(groups))
    if frac_part:
        formatted = f"{formatted}.{frac_part}"
    return f"-{formatted}" if neg else formatted


def format_symbol(ticker: str, display_override: str = "") -> str:
    if display_override:
        return display_override.strip().upper()[:4]
    clean = ticker.lstrip("^").split(".")[0].split("-")[0].split("=")[0]
    return clean.upper()[:4]


def format_pct(pct_change: float) -> str:
    # Max 6 chars ("-2.35%", "+12.4%", "+125%") so a 4-char symbol keeps >= 3px gap.
    if abs(pct_change) < 0.005:
        pct_change = 0.0
    sign = "+" if pct_change >= 0 else ""
    if abs(pct_change) >= 100:
        return f"{sign}{pct_change:.0f}%"
    if abs(pct_change) >= 10:
        return f"{sign}{pct_change:.1f}%"
    return f"{sign}{pct_change:.2f}%"


def resolve_currency_prefix(currency: str, instrument_type: str) -> str:
    # Indices (e.g. ^NSEI, ^GSPC) are quoted in points, not currency units.
    if (instrument_type or "").upper() == "INDEX":
        return ""
    sym = CURRENCY_SYMBOLS.get(currency or "", "")
    if sym and price_font.get_glyph(ord(sym)) is None:
        return ""
    return sym


def pick_decimals(price: float, instrument_type: str) -> int:
    if price >= 10000:
        return 0
    if price < 1:
        return 4
    if (instrument_type or "").upper() == "CURRENCY" and price < 10:
        return 4
    return 2


def format_price(price: float, prefix: str, decimals: int, use_commas: bool = True) -> str:
    num = _format_number(price, decimals) if use_commas else f"{price:.{decimals}f}"
    return f"{prefix}{num}"


# --- 5. GOOGLE SHEET WATCHLIST SYNC (APPS SCRIPT JSON) ---
def parse_watchlist_payload(data):
    if not isinstance(data, dict) or data.get("ok") is not True:
        raise ValueError(f"Watchlist endpoint error: {data}")

    raw_cfg = data.get("config") or {}
    new_cfg = {
        "display_seconds": _clamp_int(
            raw_cfg.get("display_seconds"), 2, 120, config["display_seconds"]
        ),
        "refresh_seconds": _clamp_int(
            raw_cfg.get("refresh_seconds"), 30, 3600, config["refresh_seconds"]
        ),
        "quote_cache_seconds": _clamp_int(
            raw_cfg.get("quote_cache_seconds"), 15, 600, config["quote_cache_seconds"]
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


def sync_watchlist(force: bool = False) -> bool:
    global watchlist, last_watchlist_sync
    if not WATCHLIST_URL:
        return False

    now = time.monotonic()
    if not force and (now - last_watchlist_sync) < config["refresh_seconds"]:
        return True

    sep = "&" if "?" in WATCHLIST_URL else "?"
    url = f"{WATCHLIST_URL}{sep}token={WATCHLIST_TOKEN}" if WATCHLIST_TOKEN else WATCHLIST_URL

    try:
        response = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT_SECONDS)
        try:
            data = response.json()
        finally:
            response.close()

        new_items, new_cfg = parse_watchlist_payload(data)
        config.update(new_cfg)
        if new_items:
            watchlist = new_items
            # Prune removed tickers from cache to keep ESP32-S3 RAM bounded
            active = {item["ticker"] for item in watchlist}
            for cached_ticker in list(quote_cache.keys()):
                if cached_ticker not in active:
                    del quote_cache[cached_ticker]
            print(f"Synced {len(watchlist)} tickers from sheet (cfg={config})")
            last_watchlist_sync = now
            return True
        else:
            print("Sheet returned 0 enabled tickers; keeping previous watchlist")
            last_watchlist_sync = now
            return False
    except Exception as e:
        print("Watchlist sync failed; keeping previous watchlist:", e)
        # Retry sooner (60s) on failure instead of waiting full refresh interval
        last_watchlist_sync = now - max(0, config["refresh_seconds"] - 60)
        return False
    finally:
        gc.collect()


# --- 6. YAHOO FINANCE QUOTES ---
def get_quote(ticker: str):
    now = time.monotonic()
    cached = quote_cache.get(ticker)
    if cached and (now - cached["ts"]) < config["quote_cache_seconds"]:
        return cached

    encoded = _encode_ticker(ticker)
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}?interval=1d&range=1d"
    response = requests.get(url, headers=HEADERS, timeout=HTTP_TIMEOUT_SECONDS)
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
    quote_cache[ticker] = entry
    return entry


# --- 7. RENDERING ---
def render_quote(item: dict, quote: dict):
    price = quote["price"]
    pct_change = quote["pct"]
    is_up = pct_change >= -0.005
    trend_color = COLOR_UP if is_up else COLOR_DOWN

    symbol_label.text = format_symbol(item["ticker"], item.get("display", ""))

    pct_label.text = format_pct(pct_change)
    pct_label.color = trend_color

    prefix = resolve_currency_prefix(quote["currency"], quote["instrument_type"])
    decimals = pick_decimals(price, quote["instrument_type"])
    price_str = format_price(price, prefix, decimals, use_commas=True)

    if HAS_CUSTOM_PRICE_FONT:
        price_label.scale = 1
        price_label.y = price_baseline_y
        price_label.text = price_str
        # Auto-fit to 64px width: keep currency symbol + commas by dropping decimals first
        if price_label.bounding_box[2] > DISPLAY_WIDTH and decimals > 0 and price >= 1000:
            price_label.text = format_price(price, prefix, 0, use_commas=True)
        if price_label.bounding_box[2] > DISPLAY_WIDTH and prefix:
            price_label.text = format_price(price, "", 0 if price >= 1000 else decimals, use_commas=True)
        if price_label.bounding_box[2] > DISPLAY_WIDTH:
            price_label.text = format_price(price, "", 0, use_commas=False)
    else:
        use_double = len(price_str) <= 5
        price_label.scale = 2 if use_double else 1
        price_label.y = 32 if use_double else 30
        price_label.text = price_str

    price_label.color = trend_color
    _center_price_label()


def render_error(item: dict):
    symbol_label.text = format_symbol(item["ticker"], item.get("display", ""))
    pct_label.text = "ERR"
    pct_label.color = COLOR_ERROR
    price_label.scale = 1
    price_label.y = price_baseline_y
    price_label.text = "---.--"
    price_label.color = COLOR_ERROR
    _center_price_label()


# --- 8. INITIAL WATCHLIST SYNC & MAIN LOOP ---
if WATCHLIST_URL:
    show_splash("SYNCING TO", "WATCHLIST", COLOR_SYNC)
    if not sync_watchlist(force=True):
        show_splash("SYNC FAIL", "FALLBACK", COLOR_AMBER)
        time.sleep(1.5)

idx = 0
while True:
    # Subsequent refreshes run silently in the background (no splash screen).
    sync_watchlist(force=False)
    if idx >= len(watchlist):
        idx = 0

    current_item = watchlist[idx]
    try:
        quote = get_quote(current_item["ticker"])
        render_quote(current_item, quote)
    except Exception as e:
        print(f"Error fetching {current_item['ticker']}:", e)
        render_error(current_item)

    if display.root_group is not main_group:
        display.root_group = main_group

    idx = (idx + 1) % len(watchlist)
    time.sleep(config["display_seconds"])