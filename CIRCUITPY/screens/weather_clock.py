"""Option B — Hero Clock + Cycling Stat ('Weather Clock') screen for 64x32 HUB75.

Standalone modular screen — does not touch screens/market_quote.py.

Layout:
  - Top-Left  (x=1, y=1): 14x14 pixel-art weather icon (software-dimmable)
  - Top-Right (x=63):     Large 24h IST digital clock (spleen-8x16 / 7x13B)
  - Bottom-Left:          Always-on temperature with crisp 3x3 pixel degree ring
  - Bottom-Right:         Large cycling stat every 4s: Humidity -> Rain % -> AQI
  - Bottom-Right (y=30):  3 tiny indicator dots matching active cycling stat
"""

import displayio
import terminalio
from adafruit_display_text.label import Label

from display_mgr import COLOR_WHITE
from screens import BaseScreen


STAT_CYCLE_SECONDS = 4.0

COLOR_TEMP = 0xFF6600       # Vivid amber-orange (B=0 for rich LED saturation)
COLOR_HUM = 0x00E5FF        # Pure electric cyan (R=0)
COLOR_RAIN = 0x0066FF       # Rich cobalt blue (R=0)
COLOR_AQI_GOOD = 0x00FF00   # Pure emerald green
COLOR_AQI_MOD = 0xFFCC00    # Vivid golden yellow (B=0)
COLOR_AQI_POOR = 0xFF4400   # Vivid deep orange (B=0)
COLOR_AQI_SEV = 0xFF0022    # Vivid crimson red
COLOR_DOT_OFF = 0x1C2840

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
        return COLOR_DOT_OFF
    if aqi <= 50:
        return COLOR_AQI_GOOD
    if aqi <= 100:
        return COLOR_AQI_MOD
    if aqi <= 150:
        return COLOR_AQI_POOR
    return COLOR_AQI_SEV


class WeatherClockScreen(BaseScreen):
    screen_id = "weather"
    label = "Weather Clock"

    def __init__(self, display_mgr):
        super().__init__()
        self.display_mgr = display_mgr
        self._width = display_mgr.width

        # 1. Top-Left: 14x14 pixel-art weather icon
        self._icon_bmp = displayio.Bitmap(14, 14, len(ICON_PALETTE_HEX))
        self._icon_pal = displayio.Palette(len(ICON_PALETTE_HEX))
        self._icon_pal.make_transparent(0)
        self._icon_tile = displayio.TileGrid(
            self._icon_bmp, pixel_shader=self._icon_pal, x=1, y=1
        )
        self._current_icon = ""

        # 2. Top-Right: Hero 24h IST digital clock using custom bold font
        clock_baseline = 14 if display_mgr.has_custom_price_font else 12
        self.clock_label = Label(
            display_mgr.price_font,
            text="--:--",
            color=display_mgr.dim(COLOR_WHITE),
            scale=1,
            base_alignment=True,
            x=22,
            y=clock_baseline,
        )

        # 3. Bottom-Left: Always-on Temperature + crisp 3x3 pixel degree ring
        self.temp_num_label = Label(
            terminalio.FONT,
            text="--",
            color=display_mgr.dim(COLOR_TEMP),
            anchor_point=(0.0, 0.0),
            anchored_position=(1, 18),
        )
        self._deg_bmp = displayio.Bitmap(3, 3, 2)
        for px, py in ((0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (1, 2), (2, 2)):
            self._deg_bmp[px, py] = 1
        self._deg_pal = displayio.Palette(2)
        self._deg_pal.make_transparent(0)
        self._deg_pal[1] = display_mgr.dim(COLOR_TEMP)
        self._deg_tile = displayio.TileGrid(
            self._deg_bmp, pixel_shader=self._deg_pal, x=13, y=20
        )
        self.temp_c_label = Label(
            terminalio.FONT,
            text="C",
            color=display_mgr.dim(COLOR_TEMP),
            anchor_point=(0.0, 0.0),
            anchored_position=(17, 18),
        )

        # 4. Bottom-Right: Cycling stat (H:64% -> R:30% -> AQ:81)
        self._stat_base_color = COLOR_HUM
        self.stat_label = Label(
            terminalio.FONT,
            text="H:--%",
            color=display_mgr.dim(COLOR_HUM),
            anchor_point=(1.0, 0.0),
            anchored_position=(self._width - 1, 18),
        )

        # 5. Bottom-Right 3-dot page indicator (y=30, x=51..61)
        self._dots_bmp = displayio.Bitmap(11, 1, 3)
        self._dots_pal = displayio.Palette(3)
        self._dots_pal.make_transparent(0)
        self._dots_pal[1] = display_mgr.dim(COLOR_DOT_OFF)
        self._dots_pal[2] = display_mgr.dim(COLOR_HUM)
        self._dots_tile = displayio.TileGrid(
            self._dots_bmp, pixel_shader=self._dots_pal, x=52, y=30
        )

        self.group = displayio.Group()
        self.group.append(self._icon_tile)
        self.group.append(self.clock_label)
        self.group.append(self.temp_num_label)
        self.group.append(self._deg_tile)
        self.group.append(self.temp_c_label)
        self.group.append(self.stat_label)
        self.group.append(self._dots_tile)

        # Runtime state (strictly RAM)
        self.stat_idx = 0  # 0=Humidity, 1=Rain %, 2=AQI
        self.pinned = False
        self._last_stat_flip = -999999.0
        self._last_clock_str = ""
        self._last_weather_ts = -1.0

        self._draw_icon("cloudy")
        self._draw_dots()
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

    def _draw_dots(self):
        for x in range(11):
            self._dots_bmp[x, 0] = 0
        for i in range(3):
            val = 2 if i == self.stat_idx else 1
            self._dots_bmp[i * 4, 0] = val
            self._dots_bmp[i * 4 + 1, 0] = val

    def _align_clock_right(self):
        bx, _, bw, _ = self.clock_label.bounding_box
        self.clock_label.x = (self._width - 1) - (bx + bw)

    def apply_brightness(self, display_mgr):
        for i in range(1, len(ICON_PALETTE_HEX)):
            self._icon_pal[i] = display_mgr.dim(ICON_PALETTE_HEX[i])
        self.clock_label.color = display_mgr.dim(COLOR_WHITE)
        dim_temp = display_mgr.dim(COLOR_TEMP)
        self.temp_num_label.color = dim_temp
        self._deg_pal[1] = dim_temp
        self.temp_c_label.color = dim_temp
        dim_stat = display_mgr.dim(self._stat_base_color)
        self.stat_label.color = dim_stat
        self._dots_pal[1] = display_mgr.dim(COLOR_DOT_OFF)
        self._dots_pal[2] = dim_stat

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
            self.temp_c_label.anchored_position = (17, 18)
            self._stat_base_color = COLOR_HUM
            self.stat_label.text = "LOAD"
        else:
            self._draw_icon(data["icon"])
            t_int = int(round(data["temp"]))
            t_str = str(t_int)
            self.temp_num_label.text = t_str
            deg_x = 1 + len(t_str) * 6
            self._deg_tile.x = deg_x
            self.temp_c_label.anchored_position = (deg_x + 4, 18)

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

        self._draw_dots()
        dim_stat = self.display_mgr.dim(self._stat_base_color)
        self.stat_label.color = dim_stat
        self._dots_pal[2] = dim_stat

    def enter(self, ctx, now: float):
        wx = ctx["weather"]
        wx.sync_time(force=False)
        wx.fetch_weather(force=False)
        self._last_clock_str = ""
        self._render_clock(wx)
        self._render_weather_and_stat(wx)
        self._last_stat_flip = now
        self._last_weather_ts = wx.data["ts"] if wx.data else -1.0

    def tick(self, now: float, ctx):
        wx = ctx["weather"]
        wx.sync_time(force=False)
        wx.fetch_weather(force=False)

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
            self._render_clock(wx)
            self._render_weather_and_stat(wx)
            return {"ok": ok}
        return {"ok": False, "error": f"Unknown action: {action}"}

    def get_status(self, ctx) -> dict:
        wx = ctx["weather"]
        data = wx.data or {}
        stat_names = ("Humidity", "Precip", "AQI")
        return {
            "screen": self.screen_id,
            "label": self.label,
            "time_hm": wx.get_time_hm(),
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
