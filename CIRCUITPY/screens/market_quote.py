"""Static 3-zone 64x32 Market Quote screen (stocks, indices, FX, crypto).

Layout:
  - Top-Left  (x=1, y=0): white ticker symbol, max 4 chars (terminalio.FONT)
  - Top-Right (x=63, y=0): right-aligned daily % delta in green/red, max 6 chars
  - Bottom    (centered): live price using custom BDF font (spleen-8x16 / 7x13B)
"""

import displayio
import terminalio
from adafruit_display_text.label import Label

from display_mgr import COLOR_DOWN, COLOR_ERROR, COLOR_UP, COLOR_WHITE
from screens import BaseScreen


CURRENCY_SYMBOLS = {
    "USD": "$",
    "INR": "₹",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
    "CNY": "¥",
}


def format_number(value: float, decimals: int) -> str:
    """Manual thousands commas since CircuitPython's float formatter ignores ','."""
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
    """Max 6 chars ('-2.35%', '+12.4%', '+125%') so a 4-char symbol keeps >=3px gap."""
    if abs(pct_change) < 0.005:
        pct_change = 0.0
    sign = "+" if pct_change >= 0 else ""
    if abs(pct_change) >= 100:
        return f"{sign}{pct_change:.0f}%"
    if abs(pct_change) >= 10:
        return f"{sign}{pct_change:.1f}%"
    return f"{sign}{pct_change:.2f}%"


def pick_decimals(price: float, instrument_type: str) -> int:
    if price >= 10000:
        return 0
    if price < 1:
        return 4
    if (instrument_type or "").upper() == "CURRENCY" and price < 10:
        return 4
    return 2


def format_price(price: float, prefix: str, decimals: int, use_commas: bool = True) -> str:
    num = format_number(price, decimals) if use_commas else f"{price:.{decimals}f}"
    return f"{prefix}{num}"


class MarketQuoteScreen(BaseScreen):
    screen_id = "market"
    label = "Market Quote"

    def __init__(self, display_mgr):
        super().__init__()
        self.display_mgr = display_mgr
        self._width = display_mgr.width

        self._symbol_base_color = COLOR_WHITE
        self._trend_base_color = COLOR_UP

        # Top-Left: White ticker symbol (max 4 chars)
        self.symbol_label = Label(
            terminalio.FONT,
            text="",
            color=display_mgr.dim(COLOR_WHITE),
            anchor_point=(0.0, 0.0),
            anchored_position=(1, 0),
        )

        # Top-Right: Daily % delta, right-aligned
        self.pct_label = Label(
            terminalio.FONT,
            text="",
            color=display_mgr.dim(COLOR_UP),
            anchor_point=(1.0, 0.0),
            anchored_position=(self._width - 1, 0),
        )

        # Bottom Row: Centered full-width live price on a locked baseline
        self.price_label = Label(
            display_mgr.price_font,
            text="",
            color=display_mgr.dim(COLOR_UP),
            scale=1,
            base_alignment=True,
            x=0,
            y=display_mgr.price_baseline_y,
        )

        self.group = displayio.Group()
        self.group.append(self.symbol_label)
        self.group.append(self.pct_label)
        self.group.append(self.price_label)

        # Runtime state (strictly in RAM)
        self.idx = 0
        self.pinned = False
        self._last_advance = -999999.0
        self._last_pinned_refresh = -999999.0
        self._current_status = {
            "symbol": "",
            "ticker": "",
            "price_text": "",
            "pct_text": "",
            "is_up": True,
            "is_error": False,
        }

    def _resolve_currency_prefix(self, currency: str, instrument_type: str) -> str:
        if (instrument_type or "").upper() == "INDEX":
            return ""
        sym = CURRENCY_SYMBOLS.get(currency or "", "")
        if sym and self.display_mgr.price_font.get_glyph(ord(sym)) is None:
            return ""
        return sym

    def _center_price_label(self):
        bx, _, bw, _ = self.price_label.bounding_box
        self.price_label.x = (
            (self._width - bw * self.price_label.scale) // 2
            - bx * self.price_label.scale
        )

    def apply_brightness(self, display_mgr):
        self.symbol_label.color = display_mgr.dim(self._symbol_base_color)
        dimmed_trend = display_mgr.dim(self._trend_base_color)
        self.pct_label.color = dimmed_trend
        self.price_label.color = dimmed_trend

    def _render_quote(self, item: dict, quote: dict):
        price = quote["price"]
        pct_change = quote["pct"]
        is_up = pct_change >= -0.005
        self._trend_base_color = COLOR_UP if is_up else COLOR_DOWN
        trend_color = self.display_mgr.dim(self._trend_base_color)

        sym_text = format_symbol(item["ticker"], item.get("display", ""))
        pct_text = format_pct(pct_change)

        self.symbol_label.text = sym_text
        self.symbol_label.color = self.display_mgr.dim(self._symbol_base_color)

        self.pct_label.text = pct_text
        self.pct_label.color = trend_color

        prefix = self._resolve_currency_prefix(quote["currency"], quote["instrument_type"])
        decimals = pick_decimals(price, quote["instrument_type"])
        price_str = format_price(price, prefix, decimals, use_commas=True)

        if self.display_mgr.has_custom_price_font:
            self.price_label.scale = 1
            self.price_label.y = self.display_mgr.price_baseline_y
            self.price_label.text = price_str
            # Auto-fit to 64px width: keep currency symbol + commas by dropping decimals first
            if self.price_label.bounding_box[2] > self._width and decimals > 0 and price >= 1000:
                self.price_label.text = format_price(price, prefix, 0, use_commas=True)
            if self.price_label.bounding_box[2] > self._width and prefix:
                self.price_label.text = format_price(
                    price, "", 0 if price >= 1000 else decimals, use_commas=True
                )
            if self.price_label.bounding_box[2] > self._width:
                self.price_label.text = format_price(price, "", 0, use_commas=False)
        else:
            use_double = len(price_str) <= 5
            self.price_label.scale = 2 if use_double else 1
            self.price_label.y = 32 if use_double else 30
            self.price_label.text = price_str

        self.price_label.color = trend_color
        self._center_price_label()

        self._current_status = {
            "symbol": sym_text,
            "ticker": item["ticker"],
            "price_text": self.price_label.text,
            "pct_text": pct_text,
            "is_up": is_up,
            "is_error": False,
        }

    def _render_error(self, item: dict):
        self._trend_base_color = COLOR_ERROR
        err_color = self.display_mgr.dim(COLOR_ERROR)
        sym_text = format_symbol(item["ticker"], item.get("display", ""))

        self.symbol_label.text = sym_text
        self.symbol_label.color = self.display_mgr.dim(self._symbol_base_color)
        self.pct_label.text = "ERR"
        self.pct_label.color = err_color
        self.price_label.scale = 1
        self.price_label.y = self.display_mgr.price_baseline_y
        self.price_label.text = "---.--"
        self.price_label.color = err_color
        self._center_price_label()

        self._current_status = {
            "symbol": sym_text,
            "ticker": item["ticker"],
            "price_text": "---.--",
            "pct_text": "ERR",
            "is_up": False,
            "is_error": True,
        }

    def _show_current(self, ctx, now: float, force_fetch: bool = False):
        watchlist = ctx["net"].watchlist
        if not watchlist:
            return
        if self.idx >= len(watchlist) or self.idx < 0:
            self.idx = 0

        item = watchlist[self.idx]
        try:
            quote = ctx["net"].get_quote(item["ticker"], force=force_fetch)
            self._render_quote(item, quote)
        except Exception as e:
            print(f"Error fetching {item['ticker']}:", e)
            self._render_error(item)

        self._last_advance = now
        self._last_pinned_refresh = now

    def enter(self, ctx, now: float):
        self._show_current(ctx, now)

    def tick(self, now: float, ctx):
        net = ctx["net"]
        watchlist = net.watchlist
        if not watchlist:
            return

        if self.idx >= len(watchlist):
            self.idx = 0
            self._show_current(ctx, now)
            return

        if self.pinned:
            # Keep pinned quote fresh whenever cache TTL expires
            if (now - self._last_pinned_refresh) >= net.config["quote_cache_seconds"]:
                self._show_current(ctx, now)
            return

        if (now - self._last_advance) >= net.config["display_seconds"]:
            self.idx = (self.idx + 1) % len(watchlist)
            self._show_current(ctx, now)

    def on_action(self, action: str, payload: dict, ctx, now: float) -> dict:
        watchlist = ctx["net"].watchlist
        if not watchlist:
            return {"ok": False, "error": "Empty watchlist"}

        if action == "next":
            self.idx = (self.idx + 1) % len(watchlist)
            self._show_current(ctx, now)
            return {"ok": True}
        if action == "prev":
            self.idx = (self.idx - 1) % len(watchlist)
            self._show_current(ctx, now)
            return {"ok": True}
        if action == "toggle_pin":
            self.pinned = not self.pinned
            self._last_advance = now
            return {"ok": True, "pinned": self.pinned}
        if action == "select":
            try:
                target = int(payload.get("index", 0))
            except (TypeError, ValueError):
                return {"ok": False, "error": "Invalid index"}
            if 0 <= target < len(watchlist):
                self.idx = target
                self._show_current(ctx, now)
                return {"ok": True}
            return {"ok": False, "error": "Index out of range"}
        if action == "refresh":
            self._show_current(ctx, now, force_fetch=True)
            return {"ok": True}

        return {"ok": False, "error": f"Unknown action: {action}"}

    def get_status(self, ctx) -> dict:
        watchlist = ctx["net"].watchlist
        items = [
            {
                "ticker": item["ticker"],
                "symbol": format_symbol(item["ticker"], item.get("display", "")),
            }
            for item in watchlist
        ]
        status = dict(self._current_status)
        status.update(
            {
                "screen": self.screen_id,
                "label": self.label,
                "pinned": self.pinned,
                "index": self.idx,
                "total": len(watchlist),
                "watchlist": items,
            }
        )
        return status
