import os
import time
import ssl
import wifi
import socketpool
import displayio
import terminalio
import adafruit_requests
from adafruit_matrixportal.matrix import Matrix
from adafruit_display_text.label import Label
from adafruit_bitmap_font import bitmap_font

# --- 1. WATCHLIST & TIMING ---
WATCHLIST = ["NVDA", "AAPL", "TSLA", "MSFT", "BTC-USD"]
DISPLAY_SECONDS_PER_SYMBOL = 8   # How long each ticker stays on screen
CACHE_TTL_SECONDS = 60           # Re-fetch live price if older than 60s

# --- 2. DISPLAY & FONT INITIALIZATION (64x32) ---
DISPLAY_WIDTH = 64
DISPLAY_HEIGHT = 32

COLOR_SYMBOL = 0xFFFFFF
COLOR_UP = 0x00FF00
COLOR_DOWN = 0xFF0000
COLOR_ERROR = 0xFF8800

matrix = Matrix(width=DISPLAY_WIDTH, height=DISPLAY_HEIGHT, bit_depth=4)
display = matrix.display

# Price font priority: (path, baseline_y)
# - spleen-8x16.bdf: closest match to target mockup (~12px lit height, 8px/char, 2x2 decimal)
# - 7x13B.bdf:       9px lit height, 7px/char (pre-installed on CIRCUITPY)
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
        price_font.load_glyphs("$0123456789.,+- ")
        price_baseline_y = baseline_y
        HAS_CUSTOM_PRICE_FONT = True
        print(f"Loaded price font: {font_path}")
        break
    except OSError:
        continue

# Top-Left: White ticker symbol (max 4 chars).
# terminalio.FONT (6x12) has 2px built-in top padding -> y=0 lights rows 2..9.
symbol_label = Label(
    terminalio.FONT,
    text="----",
    color=COLOR_SYMBOL,
    anchor_point=(0.0, 0.0),
    anchored_position=(1, 0),
)

# Top-Right: Daily % delta, right-aligned (x=63 keeps a 1px right margin symmetric with x=1).
pct_label = Label(
    terminalio.FONT,
    text="--.--%",
    color=COLOR_UP,
    anchor_point=(1.0, 0.0),
    anchored_position=(DISPLAY_WIDTH - 1, 0),
)

# Bottom Row: Centered full-width live price on a locked baseline.
price_label = Label(
    price_font,
    text="---.--",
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
display.root_group = main_group


def _center_price_label():
    bx, _, bw, _ = price_label.bounding_box
    price_label.x = (DISPLAY_WIDTH - bw * price_label.scale) // 2 - bx * price_label.scale


_center_price_label()

# --- 3. WIFI & HTTP SESSION ---
wifi.radio.connect(
    os.getenv("CIRCUITPY_WIFI_SSID"),
    os.getenv("CIRCUITPY_WIFI_PASSWORD"),
)
pool = socketpool.SocketPool(wifi.radio)
requests = adafruit_requests.Session(pool, ssl.create_default_context())
HEADERS = {"User-Agent": "Mozilla/5.0"}

quote_cache = {}


def get_quote(ticker: str):
    now = time.monotonic()
    cached = quote_cache.get(ticker)
    if cached and (now - cached["ts"]) < CACHE_TTL_SECONDS:
        return cached

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=1d"
    response = requests.get(url, headers=HEADERS)
    try:
        data = response.json()
    finally:
        response.close()

    meta = data["chart"]["result"][0]["meta"]
    price = float(meta["regularMarketPrice"])
    prev_close = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price)
    pct_change = ((price - prev_close) / prev_close) * 100.0 if prev_close else 0.0
    currency = meta.get("currency", "USD")

    entry = {"price": price, "pct": pct_change, "currency": currency, "ts": now}
    quote_cache[ticker] = entry
    return entry


def format_symbol(ticker: str) -> str:
    return ticker.split(".")[0].split("-")[0].upper()[:4]


def format_pct(pct_change: float) -> str:
    # Max 6 chars ("-2.35%", "+12.4%", "+125%") so it leaves >= 3px gap from a 4-char symbol
    if abs(pct_change) < 0.005:
        pct_change = 0.0
    sign = "+" if pct_change >= 0 else ""
    if abs(pct_change) >= 100:
        return f"{sign}{pct_change:.0f}%"
    if abs(pct_change) >= 10:
        return f"{sign}{pct_change:.1f}%"
    return f"{sign}{pct_change:.2f}%"


def format_price(price: float, currency: str = "USD", drop_prefix: bool = False) -> str:
    prefix = "$" if (currency == "USD" and not drop_prefix) else ""
    if price >= 10000:
        return f"{prefix}{price:,.0f}"
    if price < 1:
        return f"{prefix}{price:.4f}"
    return f"{prefix}{price:,.2f}"


def render_quote(ticker: str, price: float, pct_change: float, currency: str = "USD"):
    is_up = pct_change >= -0.005
    trend_color = COLOR_UP if is_up else COLOR_DOWN

    symbol_label.text = format_symbol(ticker)

    pct_label.text = format_pct(pct_change)
    pct_label.color = trend_color

    price_str = format_price(price, currency, drop_prefix=False)
    if HAS_CUSTOM_PRICE_FONT:
        price_label.scale = 1
        price_label.y = price_baseline_y
        price_label.text = price_str
        # Drop '$' if > 64px (e.g. "$5,123.45" on an 8px font -> "5,123.45")
        if price_label.bounding_box[2] > DISPLAY_WIDTH:
            price_label.text = format_price(price, currency, drop_prefix=True)
        if price_label.bounding_box[2] > DISPLAY_WIDTH:
            price_label.text = f"{price:,.0f}"
    else:
        use_double = len(price_str) <= 5
        price_label.scale = 2 if use_double else 1
        price_label.y = 32 if use_double else 30
        price_label.text = price_str

    price_label.color = trend_color
    _center_price_label()


def render_error(ticker: str):
    symbol_label.text = format_symbol(ticker)
    pct_label.text = "ERR"
    pct_label.color = COLOR_ERROR
    price_label.scale = 1
    price_label.y = price_baseline_y
    price_label.text = "---.--"
    price_label.color = COLOR_ERROR
    _center_price_label()


# --- 4. MAIN LOOP ---
idx = 0
while True:
    current_ticker = WATCHLIST[idx]
    try:
        quote = get_quote(current_ticker)
        render_quote(current_ticker, quote["price"], quote["pct"], quote["currency"])
    except Exception as e:
        print(f"Error fetching {current_ticker}:", e)
        render_error(current_ticker)

    idx = (idx + 1) % len(WATCHLIST)
    time.sleep(DISPLAY_SECONDS_PER_SYMBOL)