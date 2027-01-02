"""MatrixPortal S3 Live Ticker Tape — Modular Phase 3 Entry Point.

Features:
  - Non-blocking main loop polling local Web Portal (http://circuitpython.local:8080)
  - Modular screens/ registry (MarketQuoteScreen + WeatherClockScreen + Auto Rotate)
  - Daily Routines scheduler with smart manual override & power-cut boot catch-up
  - Software RGB dimming (bit_depth=5) + instant ON/OFF (RAM-only runtime controls)
  - Flash-safe CRC32-checked NVM persistence for infrequent Settings & Routines
  - Power-cut-resilient Wi-Fi connect & runtime auto-reconnect
"""

import gc
import time
import microcontroller

from config_store import ConfigStore
from display_mgr import (
    COLOR_AMBER,
    COLOR_DOWN,
    COLOR_SYNC,
    COLOR_UP,
    DisplayManager,
)
from net_services import NetServices
from scheduler import ScheduleEngine
from screens import ScreenManager
from screens.market_quote import MarketQuoteScreen
from screens.weather_clock import WeatherClockScreen
from weather_service import WeatherService
from web_server import WebPortal


TICK_SLEEP_SECONDS = 0.025
GC_INTERVAL_SECONDS = 30.0

boot_monotonic = time.monotonic()

# --- 1. DISPLAY & PERSISTENT CONFIG ---
store = ConfigStore()
display_mgr = DisplayManager()
store.set_flash_guard(display_mgr.run_flash_safe)
display_mgr.set_brightness(store.get("startup_brightness", 75))

# --- 2. WIFI CONNECT (POWER-CUT RESILIENT) ---
net = NetServices()
display_mgr.show_splash("CONNECTING", "TO WIFI", COLOR_DOWN)
net.connect_wifi(
    on_retry=lambda n: display_mgr.show_splash("WIFI RETRY", f"TRY #{n}", COLOR_AMBER)
)
display_mgr.show_splash("CONNECTED!", "", COLOR_UP)
time.sleep(1.0)

# --- 3. WEATHER, NTP CLOCK & SCHEDULE ENGINE (RAM-ONLY) ---
weather_svc = WeatherService(net, store)
weather_svc.sync_time(force=True)
scheduler = ScheduleEngine()

# --- 4. MODULAR SCREENS REGISTRY & AUTO PLAYLIST ---
# Add new screens here — Web App discovers them automatically.
screen_mgr = ScreenManager(display_mgr)
screen_mgr.register(MarketQuoteScreen(display_mgr), default_dwell=60)
screen_mgr.register(WeatherClockScreen(display_mgr), default_dwell=20)
screen_mgr.set_playlist(store.get("playlist"))

ctx = {
    "store": store,
    "display": display_mgr,
    "net": net,
    "weather": weather_svc,
    "scheduler": scheduler,
    "screens": screen_mgr,
}

# --- 5. LOCAL WEB PORTAL (mDNS + HTTP) ---
web = WebPortal(ctx, boot_monotonic)
try:
    web.start()
except Exception as e:
    print("Web portal failed to start:", e)

# --- 6. INITIAL WATCHLIST SYNC ---
if net.watchlist_url:
    display_mgr.show_splash("SYNCING TO", "WATCHLIST", COLOR_SYNC)
    if not net.sync_watchlist(force=True):
        display_mgr.show_splash("SYNC FAIL", "FALLBACK", COLOR_AMBER)
        time.sleep(1.5)

# --- 7. ENTER STARTUP MODE/SCREEN & APPLY BOOT SCHEDULE CATCH-UP ---
now = time.monotonic()
startup_mode = store.get("startup_mode", "manual")
startup_screen = store.get("startup_screen", "market")
screen_mgr.switch_to(startup_screen, ctx, now)
screen_mgr.set_mode(startup_mode, ctx, now)
display_mgr.set_power(store.get("power", True))

# Replay most recent active routine on boot (e.g., stay OFF if power returns at 1 AM)
scheduler.apply_boot_catchup(ctx, now)

last_gc = now

# --- 8. NON-BLOCKING MAIN LOOP ---
while True:
    now = time.monotonic()

    # Serve mobile/desktop Web App requests responsively
    web.poll()

    # Handle deferred graceful reboot triggered from Web App
    if web.reboot_at is not None and now >= web.reboot_at:
        print("Rebooting on Web App request...")
        microcontroller.reset()

    # Commit any pending debounced settings edits safely
    store.tick_save(now)

    # Recover automatically if home router rebooted after a power cut
    if net.ensure_wifi(now):
        # Periodic silent Google Sheet watchlist refresh & NTP clock re-sync
        net.sync_watchlist(force=False)
        weather_svc.sync_time(force=False)

    # Evaluate Daily Routines once per local minute (RAM-only, zero flash writes)
    scheduler.tick(now, ctx)

    # Tick active screen / Auto Rotate playlist (no-op when display power is OFF)
    screen_mgr.tick(now, ctx)

    if (now - last_gc) >= GC_INTERVAL_SECONDS:
        gc.collect()
        last_gc = now

    time.sleep(TICK_SLEEP_SECONDS)
