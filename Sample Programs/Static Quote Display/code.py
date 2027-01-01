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

# --- 1. YOUR YAHOO FINANCE WATCHLIST ---
WATCHLIST = ["NVDA", "AAPL", "TSLA", "MSFT", "BTC-USD"]
DISPLAY_SECONDS_PER_SYMBOL = 8   # How long each ticker stays on screen
CACHE_TTL_SECONDS = 60           # Re-fetch live price if older than 60s

# --- 2. DISPLAY INITIALIZATION ---
matrix = Matrix(width=64, height=32, bit_depth=4)
display = matrix.display

# Optional: Load a taller font (e.g., 8x13 or 9x15 BDF) for the bottom price
# Falls back to terminalio.FONT (with dynamic scale) if no BDF font is in /fonts
try:
    price_font = bitmap_font.load_font("/fonts/8x13B.bdf")
    HAS_CUSTOM_PRICE_FONT = True
except OSError:
    price_font = terminalio.FONT
    HAS_CUSTOM_PRICE_FONT = False

# Top-Left: White Ticker Symbol (6x12px)
symbol_label = Label(
    terminalio.FONT,
    text="----",
    color=0xFFFFFF,
    anchor_point=(0.0, 0.0),
    anchored_position=(1, 1),
)

# Top-Right: Percentage Change (same height as symbol, right-aligned)
pct_label = Label(
    terminalio.FONT,
    text="--%",
    color=0x00FF00,
    anchor_point=(1.0, 0.0),
    anchored_position=(63, 1),
)

# Bottom Row: Large Price (color-matched to gain/loss)
price_label = Label(
    price_font,
    text="---.--",
    color=0x00FF00,
    scale=1,
    anchor_point=(0.5, 1.0),
    anchored_position=(32, 31),
)

main_group = displayio.Group()
main_group.append(symbol_label)
main_group.append(pct_label)
main_group.append(price_label)
display.root_group = main_group

# --- 3. WIFI & HTTP SESSION ---
wifi.radio.connect(
    os.getenv("CIRCUITPY_WIFI_SSID"),
    os.getenv("CIRCUITPY_WIFI_PASSWORD"),
)
pool = socketpool.SocketPool(wifi.radio)
requests = adafruit_requests.Session(pool, ssl.create_default_context())
HEADERS = {"User-Agent": "Mozilla/5.0"}

# Simple in-memory cache so cycling is instant and avoids Yahoo rate limits
quote_cache = {}

def get_quote(ticker: str):
    now = time.monotonic()
    if ticker in quote_cache and (now - quote_cache[ticker]["ts"]) < CACHE_TTL_SECONDS:
        return quote_cache[ticker]

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=1d"
    response = requests.get(url, headers=HEADERS)
    data = response.json()
    response.close()

    meta = data["chart"]["result"][0]["meta"]
    price = float(meta["regularMarketPrice"])
    prev_close = float(meta["chartPreviousClose"])
    pct_change = ((price - prev_close) / prev_close) * 100

    entry = {"price": price, "pct": pct_change, "ts": now}
    quote_cache[ticker] = entry
    return entry

def render_quote(ticker: str, price: float, pct_change: float):
    is_up = pct_change >= 0
    trend_color = 0x00FF00 if is_up else 0xFF0000

    # Top-Left: Clean symbol (max 4 chars so 6-char % fits cleanly on right)
    clean_sym = ticker.split(".")[0].split("-")[0][:4]
    symbol_label.text = clean_sym

    # Top-Right: Percentage change (e.g., "-2.35%" or "+2.35%")
    sign = "+" if is_up else ""
    pct_str = f"{sign}{pct_change:.2f}%"
    # Trim to 1 decimal place if >= 10% so it never touches the symbol
    if abs(pct_change) >= 10:
        pct_str = f"{sign}{pct_change:.1f}%"
    pct_label.text = pct_str
    pct_label.color = trend_color

    # Bottom Row: Full-width price in matching green/red
    if price >= 10000:
        price_str = f"${price:,.0f}"
    elif price >= 1000:
        price_str = f"{price:,.2f}"
    else:
        price_str = f"${price:,.2f}"

    price_label.text = price_str
    price_label.color = trend_color

    # If using built-in terminalio.FONT (6px/char), scale=2 fits up to 5 chars (60px)
    if not HAS_CUSTOM_PRICE_FONT:
        price_label.scale = 2 if len(price_str) <= 5 else 1

# --- 4. MAIN LOOP ---
idx = 0
while True:
    current_ticker = WATCHLIST[idx]
    try:
        quote = get_quote(current_ticker)
        render_quote(current_ticker, quote["price"], quote["pct"])
    except Exception as e:
        print(f"Error fetching {current_ticker}:", e)
        symbol_label.text = current_ticker[:4]
        pct_label.text = "ERR"
        pct_label.color = 0xFF8800

    idx = (idx + 1) % len(WATCHLIST)
    time.sleep(DISPLAY_SECONDS_PER_SYMBOL)



