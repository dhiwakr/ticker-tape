"""Display manager for 64x32 HUB75 RGB LED Matrix on MatrixPortal S3.

Handles Matrix initialization (bit_depth=5 for smooth low-brightness steps),
gamma-corrected software RGB dimming, instant display ON/OFF, shared custom
price font loading, and the startup-only bordered splash screen.
"""

import time
import displayio
import terminalio
from adafruit_matrixportal.matrix import Matrix
from adafruit_display_text.label import Label
from adafruit_bitmap_font import bitmap_font


DISPLAY_WIDTH = 64
DISPLAY_HEIGHT = 32

COLOR_WHITE = 0xFFFFFF
COLOR_UP = 0x00FF00
COLOR_DOWN = 0xFF0000
COLOR_SYNC = 0x0DDC56
COLOR_AMBER = 0xFFAA00
COLOR_ERROR = 0xFF8800

# Price font priority: (path, baseline_y)
# Patched 7x13B.bdf / spleen-8x16.bdf include ₹ (U+20B9) alongside $, €, £, ¥.
PRICE_FONT_CANDIDATES = (
    ("/fonts/spleen-8x16.bdf", 29),
    ("/fonts/helvB14.pcf", 29),
    ("/fonts/8x13B.bdf", 29),
    ("/fonts/7x13B.bdf", 28),
)


def dim_color(hex_color: int, brightness: int) -> int:
    """Scale a 24-bit RGB color by perceptual brightness (10..100).

    HUB75 display.brightness is binary on/off only, so software RGB scaling
    with bit_depth=5 gives smooth dimming. A floor of 12 per non-zero channel
    keeps hues visible on 5-bit panels even at 10% brightness.
    """
    if brightness <= 0:
        return 0x000000
    if brightness >= 100:
        return hex_color & 0xFFFFFF

    scale = (brightness / 100.0) ** 1.8
    r = (hex_color >> 16) & 0xFF
    g = (hex_color >> 8) & 0xFF
    b = hex_color & 0xFF

    if r:
        r = max(12, int(r * scale))
    if g:
        g = max(12, int(g * scale))
    if b:
        b = max(12, int(b * scale))
    return (r << 16) | (g << 8) | b


class DisplayManager:
    def __init__(self, width: int = DISPLAY_WIDTH, height: int = DISPLAY_HEIGHT):
        self.width = width
        self.height = height

        # bit_depth=5 improves low-brightness color fidelity over bit_depth=4
        try:
            self.matrix = Matrix(width=width, height=height, bit_depth=5)
            self.bit_depth = 5
        except Exception as e:
            print("bit_depth=5 init failed, falling back to 4:", e)
            self.matrix = Matrix(width=width, height=height, bit_depth=4)
            self.bit_depth = 4

        self.display = self.matrix.display
        self.power_on = True
        self.brightness = 100
        self._active_group = None
        self._off_group = displayio.Group()

        # Load shared price font once
        self.price_font = terminalio.FONT
        self.price_baseline_y = 30
        self.has_custom_price_font = False
        self.price_font_name = "terminalio"
        self._load_price_font()

        # Build startup-only bordered splash screen (zero extra libs)
        self._init_splash()

    def _load_price_font(self):
        for font_path, baseline_y in PRICE_FONT_CANDIDATES:
            try:
                fnt = bitmap_font.load_font(font_path)
                fnt.load_glyphs("$€£¥₹0123456789.,+- %:")
                self.price_font = fnt
                self.price_baseline_y = baseline_y
                self.has_custom_price_font = True
                self.price_font_name = font_path
                print(f"Loaded price font: {font_path}")
                return
            except OSError:
                continue

    def _init_splash(self):
        border_bmp = displayio.Bitmap(self.width, self.height, 2)
        for x in range(self.width):
            border_bmp[x, 0] = 1
            border_bmp[x, self.height - 1] = 1
        for y in range(self.height):
            border_bmp[0, y] = 1
            border_bmp[self.width - 1, y] = 1

        self._border_palette = displayio.Palette(2)
        self._border_palette.make_transparent(0)
        self._border_palette[1] = COLOR_DOWN

        self._splash_line1 = Label(
            terminalio.FONT,
            text="",
            color=COLOR_DOWN,
            anchor_point=(0.0, 0.0),
            anchored_position=(2, 4),
        )
        self._splash_line2 = Label(
            terminalio.FONT,
            text="",
            color=COLOR_DOWN,
            anchor_point=(0.0, 0.0),
            anchored_position=(2, 16),
        )

        self._splash_group = displayio.Group()
        self._splash_group.append(
            displayio.TileGrid(border_bmp, pixel_shader=self._border_palette)
        )
        self._splash_group.append(self._splash_line1)
        self._splash_group.append(self._splash_line2)

    def _splash_center_x(self, text: str) -> int:
        # terminalio.FONT is 6px/char with 1px trailing blank col; '!' is narrower.
        lit_w = max(0, len(text) * 6 - (3 if text.endswith("!") else 1))
        return max(2, (self.width - lit_w) // 2)

    def show_splash(self, line1: str, line2: str, color: int):
        scaled = dim_color(color, self.brightness)
        self._border_palette[1] = scaled
        self._splash_line1.color = scaled
        self._splash_line2.color = scaled
        if line2:
            self._splash_line1.text = line1
            self._splash_line1.anchored_position = (self._splash_center_x(line1), 4)
            self._splash_line2.text = line2
            self._splash_line2.anchored_position = (self._splash_center_x(line2), 16)
        else:
            self._splash_line1.text = line1
            self._splash_line1.anchored_position = (self._splash_center_x(line1), 10)
            self._splash_line2.text = ""

        self.display.brightness = 1.0
        if self.display.root_group is not self._splash_group:
            self.display.root_group = self._splash_group
        time.sleep(0.05)

    def dim(self, hex_color: int) -> int:
        """Dim a color using the current brightness setting."""
        return dim_color(hex_color, self.brightness)

    def set_brightness(self, level: int):
        self.brightness = max(10, min(100, int(level)))

    def show_group(self, group: displayio.Group):
        self._active_group = group
        if self.power_on and self.display.root_group is not group:
            self.display.root_group = group

    def set_power(self, on: bool):
        self.power_on = bool(on)
        if self.power_on:
            if self._active_group is not None:
                self.display.root_group = self._active_group
            self.display.brightness = 1.0
        else:
            self.display.root_group = self._off_group
            self.display.brightness = 0.0

    def run_flash_safe(self, fn):
        """Pause HUB75 Protomatter timer ISR while writing ESP32-S3 NVS flash.

        Setting display.brightness = 0.0 calls _PM_stop() in CircuitPython's
        RGBMatrix driver, preventing SPI flash writes from colliding with the
        40 MHz gptimer ISR and tripping the Interrupt Watchdog.
        """
        was_on = self.power_on
        if was_on:
            self.display.brightness = 0.0
            time.sleep(0.01)
        try:
            return fn()
        finally:
            if was_on:
                self.display.brightness = 1.0
