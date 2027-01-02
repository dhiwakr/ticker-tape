"""Option D3 — Weather Clock with Date & Weekday above full-height 24h Clock.

Standalone modular screen — does not touch screens/market_quote.py.

Layout (64x32):
  - Top-Left     (x=1, y=3):     14x14 pixel-art weather icon (software-dimmable)
  - Top-Right    (y=0..4):       Crisp 3x5 'SAT 02 JAN' (gold weekday + mint date)
  - Middle-Right (y=7..18):      Full-height 24h digital clock (spleen-8x16)
  - Bottom-Left  (y=24..30):     Always-on 5x7 temperature with 3x3 pixel degree ring
  - Bottom-Right (y=24..30):     Full 5x7 cycling stat every 4s: Humidity -> Rain % -> AQI
"""

import displayio
import terminalio
from adafruit_display_text.label import Label

from display_mgr import COLOR_WHITE
from screens import BaseScreen


STAT_CYCLE_SECONDS = 4.0

COLOR_WDAY = 0xFFD000       # Vivid gold weekday (B=0)
COLOR_DATE = 0x00FFAA       # Crisp mint date (R=0)
COLOR_TEMP = 0xFF6600       # Vivid amber-orange (B=0 for rich LED saturation)
COLOR_HUM = 0x00E5FF        # Pure electric cyan (R=0)
COLOR_RAIN = 0x0066FF       # Rich cobalt blue (R=0)
COLOR_AQI_GOOD = 0x00FF00   # Pure emerald green
COLOR_AQI_MOD = 0xFFCC00    # Vivid golden yellow (B=0)
COLOR_AQI_POOR = 0xFF4400   # Vivid deep orange (B=0)
COLOR_AQI_SEV = 0xFF0022    # Vivid crimson red
COLOR_MUTED = 0x3A5070

# Compact 3x5 bitmap font for top-right 'SAT 02 JAN' ribbon
FONT_3X5 = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("111", "100", "100", "100", "111"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("111", "100", "101", "101", "111"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "J": ("001", "001", "001", "101", "111"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("110", "101", "101", "101", "101"),
    "O": ("111", "101", "101", "101", "111"),
    "P": ("111", "101", "111", "100", "100"),
    "Q": ("111", "101", "101", "111", "001"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("111", "100", "111", "001", "111"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "X": ("101", "101", "010", "101", "101"),
    "Y": ("101", "101", "010", "010", "010"),
    "Z": ("111", "001", "010", "100", "111"),
    " ": ("00", "00", "00", "00", "00"),
}

# Palette index map for 14x14 pixel-art weather icons (0 = transparent)
# Tuned for HUB75 RGB LEDs: zero unused-channel washout for punchy saturation.
ICON_PALETTE_HEX = (
    0x000000,  # 0: transparent
    0xFFE000,  # 1 (Y): vivid sun yellow (B=0)
    0xFF5500,  # 2 (O): vivid sun orange (B=0)
    0xD0E4FF,  # 3 (W): crisp cloud white
    0x3A5070,  # 4 (G): deep slate cloud shadow / fog
    0x0066FF,  # 5 (B): vivid cobalt rain drop (R=0)
    0x00FFFF,  # 6 (C): pure bright cyan rain splash (R=0)
    0xFFEE00,  # 7 (L): vivid lightning yellow (B=0)
    0xFFAA00,  # 8 (M): rich golden crescent moon (B=0)
    0x00CCFF,  # 9 (S): vivid sky-cyan night stars (R=0)
)

ICON_CHAR_TO_IDX = {
    ".": 0, "Y": 1, "O": 2, "W": 3, "G": 4,
    "B": 5, "C": 6, "L": 7, "M": 8, "S": 9,
}

ICONS_14X14 = {
    "sunny": (
        "......YY......",
        ".Y....YY....Y.",
        "..Y...YY...Y..",
        ".....OOOO.....",
        "....OYYYYO....",
        "...OYYYYYYO...",
        "YYYOYOOOOYOYYY",
        "YYYOYOOOOYOYYY",
        "...OYYYYYYO...",
        "....OYYYYO....",
        ".....OOOO.....",
        "..Y...YY...Y..",
        ".Y....YY....Y.",
        "......YY......",
    ),
    "partly": (
        "....Y.........",
        ".Y..Y..Y......",
        "...OOOO.......",
        "..OYYYYO......",
        ".OYYOOYYO.....",
        "..OYYWWWW.....",
        "...WWWWWWWW...",
        "..WWWWWWWWWW..",
        ".WWWWWWWWWWWW.",
        ".WWWWWWWWWWGG.",
        "..GGGGGGGGGG..",
        "..............",
        "..............",
        "..............",
    ),
    "cloudy": (
        "..............",
        "..............",
        ".....GGGG.....",
        "...GGGGGGGG...",
        "..GGWWWWWWGG..",
        "..WWWWWWWWWW..",
        ".WWWWWWWWWWWW.",
        "WWWWWWWWWWWWWW",
        "WWWWWWWWWWWWGG",
        "WWWWWWWWWWWGGG",
        ".GGGGGGGGGGGG.",
        "..............",
        "..............",
        "..............",
    ),
    "fog": (
        "..............",
        "....GGGGGG....",
        "..GGWWWWWWGG..",
        ".WWWWWWWWWWWW.",
        "..GGGGGGGGGG..",
        "..............",
        ".GGGGGGGGGGG..",
        "..............",
        "..WWWWWWWWWW..",
        "..............",
        ".GGGGGGGGGGGG.",
        "..............",
        "..GGGGGGGG....",
        "..............",
    ),
    "rainy": (
        "....WWWW......",
        "..WWWWWWWW....",
        ".WWWWWWWWWW...",
        "WWWWWWWWWWWW..",
        "WWWWWWWWWWGGG.",
        ".GGGGGGGGGGG..",
        "..............",
        "..B...B...B...",
        ".B...B...B....",
        "..............",
        "...C...C...C..",
        "..C...C...C...",
        "..............",
        "..............",
    ),
    "storm": (
        "....GGGG......",
        "..GGGGGGGG....",
        ".GGWWWWWWGG...",
        "GGWWWWWWWWGG..",
        "GGGGGGGGGGGGG.",
        ".GGGGGGGGGGG..",
        "......LL......",
        ".....LL...B...",
        "....LLLL.B....",
        "......LL......",
        "..B..LL...B...",
        ".B..LL...B....",
        "..............",
        "..............",
    ),
    "night": (
        "..............",
        "....MMM....S..",
        "...MMMMM......",
        "..MMMM........",
        "..MMM......S..",
        "..MMM.........",
        "..MMM.........",
        "..MMM.........",
        "..MMMM....S...",
        "...MMMMM......",
        "....MMMMMM....",
        ".....MMMM.....",
        "..S...........",
        "..............",
    ),
}


def aqi_color(aqi) -> int:
    if aqi is None:
        return COLOR_MUTED
    if aqi <= 50:
        return COLOR_AQI_GOOD
    if aqi <= 100:
        return COLOR_AQI_MOD
    if aqi <= 150:
        return COLOR_AQI_POOR
    return COLOR_AQI_SEV


def measure_3x5(text: str) -> int:
    w = 0
    for i, ch in enumerate(text):
        g = FONT_3X5.get(ch, FONT_3X5[" "])
        w += len(g[0]) + (1 if i < len(text) - 1 else 0)
    return w


class WeatherClockScreen(BaseScreen):
    screen_id = "weather"
    label = "Weather Clock"

    def __init__(self, display_mgr):
        super().__init__()
        self.display_mgr = display_mgr
        self._width = display_mgr.width

        # 1. Top-Left: 14x14 pixel-art weather icon (y=3..16)
        self._icon_bmp = displayio.Bitmap(14, 14, len(ICON_PALETTE_HEX))
        self._icon_pal = displayio.Palette(len(ICON_PALETTE_HEX))
        self._icon_pal.make_transparent(0)
        self._icon_tile = displayio.TileGrid(
            self._icon_bmp, pixel_shader=self._icon_pal, x=1, y=3
        )
        self._current_icon = ""

        # 2. Top-Right: Crisp 3x5 'SAT 02 JAN' ribbon (y=0..4, right-aligned to x=62)
        self._date_bmp_w = 42
        self._date_bmp = displayio.Bitmap(self._date_bmp_w, 5, 3)
        self._date_pal = displayio.Palette(3)
        self._date_pal.make_transparent(0)
        self._date_pal[1] = display_mgr.dim(COLOR_WDAY)
        self._date_pal[2] = display_mgr.dim(COLOR_DATE)
        self._date_tile = displayio.TileGrid(
            self._date_bmp,
            pixel_shader=self._date_pal,
            x=self._width - 1 - self._date_bmp_w,
            y=0,
        )

        # 3. Middle-Right: Full-height 24h digital clock (spleen-8x16, lit y=7..18)
        clock_baseline = 19 if display_mgr.has_custom_price_font else 17
        self.clock_label = Label(
            display_mgr.price_font,
            text="--:--",
            color=display_mgr.dim(COLOR_WHITE),
            scale=1,
            base_alignment=True,
            x=22,
            y=clock_baseline,
        )

        # 4. Bottom-Left: Full 5x7 Temperature + 3x3 pixel degree ring (lit y=24..30)
        self.temp_num_label = Label(
            terminalio.FONT,
            text="--",
            color=display_mgr.dim(COLOR_TEMP),
            anchor_point=(0.0, 0.0),
            anchored_position=(1, 22),
        )
        self._deg_bmp = displayio.Bitmap(3, 3, 2)
        for px, py in ((0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (1, 2), (2, 2)):
            self._deg_bmp[px, py] = 1
        self._deg_pal = displayio.Palette(2)
        self._deg_pal.make_transparent(0)
        self._deg_pal[1] = display_mgr.dim(COLOR_TEMP)
        self._deg_tile = displayio.TileGrid(
            self._deg_bmp, pixel_shader=self._deg_pal, x=13, y=24
        )
        self.temp_c_label = Label(
            terminalio.FONT,
            text="C",
            color=display_mgr.dim(COLOR_TEMP),
            anchor_point=(0.0, 0.0),
            anchored_position=(17, 22),
        )

        # 5. Bottom-Right: Full 5x7 cycling stat (H:35% -> R:0% -> AQ:84, lit y=24..30)
        self._stat_base_color = COLOR_HUM
        self.stat_label = Label(
            terminalio.FONT,
            text="H:--%",
            color=display_mgr.dim(COLOR_HUM),
            anchor_point=(1.0, 0.0),
            anchored_position=(self._width - 1, 22),
        )

        self.group = displayio.Group()
        self.group.append(self._icon_tile)
        self.group.append(self._date_tile)
        self.group.append(self.clock_label)
        self.group.append(self.temp_num_label)
        self.group.append(self._deg_tile)
        self.group.append(self.temp_c_label)
        self.group.append(self.stat_label)

        # Runtime state (strictly RAM)
        self.stat_idx = 0  # 0=Humidity, 1=Rain %, 2=AQI
        self.pinned = False
        self._last_stat_flip = -999999.0
        self._last_clock_str = ""
        self._last_date_key = ("", "")
        self._last_weather_ts = -1.0

        self._draw_icon("cloudy")
        self.apply_brightness(display_mgr)

    def _draw_icon(self, icon_key: str):
        if icon_key == self._current_icon:
            return
        grid = ICONS_14X14.get(icon_key) or ICONS_14X14["cloudy"]
        for y in range(14):
            row = grid[y]
            for x in range(14):
                self._icon_bmp[x, y] = ICON_CHAR_TO_IDX.get(row[x], 0)
        self._current_icon = icon_key

    def _draw_3x5(self, text: str, ox: int, color_idx: int):
        cx = ox
        for ch in text:
            g = FONT_3X5.get(ch, FONT_3X5[" "])
            gw = len(g[0])
            for y in range(5):
                row = g[y]
                for x in range(gw):
                    if row[x] == "1":
                        px = cx + x
                        if 0 <= px < self._date_bmp_w:
                            self._date_bmp[px, y] = color_idx
            cx += gw + 1

    def _render_date(self, weather_svc):
        wday, date_str = weather_svc.get_date_parts()
        key = (wday, date_str)
        if key == self._last_date_key:
            return
        self._last_date_key = key

        # Clear 42x5 date ribbon
        for y in range(5):
            for x in range(self._date_bmp_w):
                self._date_bmp[x, y] = 0

        if not wday and not date_str:
            return

        ww = measure_3x5(wday)
        dw = measure_3x5(date_str)
        gap = 3 if (wday and date_str) else 0
        total_w = ww + gap + dw
        sx = max(0, self._date_bmp_w - total_w)
        if wday:
            self._draw_3x5(wday, sx, 1)
        if date_str:
            self._draw_3x5(date_str, sx + ww + gap, 2)

    def _align_clock_right(self):
        bx, _, bw, _ = self.clock_label.bounding_box
        self.clock_label.x = (self._width - 1) - (bx + bw)

    def apply_brightness(self, display_mgr):
        for i in range(1, len(ICON_PALETTE_HEX)):
            self._icon_pal[i] = display_mgr.dim(ICON_PALETTE_HEX[i])
        self._date_pal[1] = display_mgr.dim(COLOR_WDAY)
        self._date_pal[2] = display_mgr.dim(COLOR_DATE)
        self.clock_label.color = display_mgr.dim(COLOR_WHITE)
        dim_temp = display_mgr.dim(COLOR_TEMP)
        self.temp_num_label.color = dim_temp
        self._deg_pal[1] = dim_temp
        self.temp_c_label.color = dim_temp
        self.stat_label.color = display_mgr.dim(self._stat_base_color)

    def _render_clock(self, weather_svc):
        hm = weather_svc.get_time_hm()
        if hm != self._last_clock_str:
            self.clock_label.text = hm
            self._align_clock_right()
            self._last_clock_str = hm

    def _render_weather_and_stat(self, weather_svc):
        data = weather_svc.data
        if data is None:
            self._draw_icon("cloudy")
            self.temp_num_label.text = "--"
            self._deg_tile.x = 13
            self.temp_c_label.anchored_position = (17, 22)
            self._stat_base_color = COLOR_HUM
            self.stat_label.text = "LOAD"
        else:
            self._draw_icon(data["icon"])
            t_int = int(round(data["temp"]))
            t_str = str(t_int)
            self.temp_num_label.text = t_str
            deg_x = 1 + len(t_str) * 6
            self._deg_tile.x = deg_x
            self.temp_c_label.anchored_position = (deg_x + 4, 22)

            if self.stat_idx == 0:
                self._stat_base_color = COLOR_HUM
                self.stat_label.text = f"H:{data['humidity']}%"
            elif self.stat_idx == 1:
                self._stat_base_color = COLOR_RAIN
                self.stat_label.text = f"R:{data['precip_prob']}%"
            else:
                aqi = data["aqi"]
                self._stat_base_color = aqi_color(aqi)
                self.stat_label.text = f"AQ:{aqi}" if aqi is not None else "AQ:--"

        self.stat_label.color = self.display_mgr.dim(self._stat_base_color)

    def enter(self, ctx, now: float):
        wx = ctx["weather"]
        wx.sync_time(force=False)
        wx.fetch_weather(force=False)
        self._last_clock_str = ""
        self._last_date_key = ("", "")
        self._render_date(wx)
        self._render_clock(wx)
        self._render_weather_and_stat(wx)
        self._last_stat_flip = now
        self._last_weather_ts = wx.data["ts"] if wx.data else -1.0

    def tick(self, now: float, ctx):
        wx = ctx["weather"]
        wx.sync_time(force=False)
        wx.fetch_weather(force=False)

        self._render_date(wx)
        self._render_clock(wx)

        need_redraw = False
        cur_ts = wx.data["ts"] if wx.data else -1.0
        if cur_ts != self._last_weather_ts:
            self._last_weather_ts = cur_ts
            need_redraw = True

        if not self.pinned and (now - self._last_stat_flip) >= STAT_CYCLE_SECONDS:
            self.stat_idx = (self.stat_idx + 1) % 3
            self._last_stat_flip = now
            need_redraw = True

        if need_redraw:
            self._render_weather_and_stat(wx)

    def on_action(self, action: str, payload: dict, ctx, now: float) -> dict:
        wx = ctx["weather"]
        if action == "next":
            self.stat_idx = (self.stat_idx + 1) % 3
            self._last_stat_flip = now
            self._render_weather_and_stat(wx)
            return {"ok": True}
        if action == "prev":
            self.stat_idx = (self.stat_idx - 1) % 3
            self._last_stat_flip = now
            self._render_weather_and_stat(wx)
            return {"ok": True}
        if action == "toggle_pin":
            self.pinned = not self.pinned
            self._last_stat_flip = now
            return {"ok": True, "pinned": self.pinned}
        if action == "select":
            try:
                target = int(payload.get("index", 0))
            except (TypeError, ValueError):
                return {"ok": False, "error": "Invalid stat index"}
            if 0 <= target < 3:
                self.stat_idx = target
                self._last_stat_flip = now
                self._render_weather_and_stat(wx)
                return {"ok": True}
            return {"ok": False, "error": "Index out of range"}
        if action == "refresh":
            wx.sync_time(force=True)
            ok = wx.fetch_weather(force=True)
            self._render_date(wx)
            self._render_clock(wx)
            self._render_weather_and_stat(wx)
            return {"ok": ok}
        return {"ok": False, "error": f"Unknown action: {action}"}

    def get_status(self, ctx) -> dict:
        wx = ctx["weather"]
        data = wx.data or {}
        wday, date_str = wx.get_date_parts()
        stat_names = ("Humidity", "Precip", "AQI")
        return {
            "screen": self.screen_id,
            "label": self.label,
            "time_hm": wx.get_time_hm(),
            "weekday": wday,
            "date_str": date_str,
            "time_synced": wx.time_synced,
            "city": wx.city,
            "lat": wx.lat,
            "lon": wx.lon,
            "temp": data.get("temp"),
            "humidity": data.get("humidity"),
            "precip_prob": data.get("precip_prob"),
            "aqi": data.get("aqi"),
            "aqi_label": data.get("aqi_label", "--"),
            "icon": data.get("icon", "cloudy"),
            "condition": data.get("condition", "Loading…"),
            "stat_idx": self.stat_idx,
            "stat_name": stat_names[self.stat_idx],
            "pinned": self.pinned,
            "error": wx.last_error,
        }
