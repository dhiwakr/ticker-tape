# Ticker Tape — Smart Desk Display on MatrixPortal S3

A modular, Wi-Fi connected **64×32 RGB LED Matrix** smart desk display built with **CircuitPython 11** on the **Adafruit MatrixPortal S3 (ESP32-S3)**. It combines a live **Market Quote** ticker (synced dynamically from a private Google Sheet), a **Weather Clock** with 14×14 pixel-art icons and AQI, and a **zero-dependency mobile/desktop Web App** hosted directly on the microcontroller.

---

## Hardware Showcase

<table>
  <tr>
    <td align="center" width="33%">
      <img src="assets/hardware-market-quote.jpg" alt="Market Quote Screen" />
      <br />
      <strong>Market Quote</strong><br />
      <sub>Live stocks, FX, indices &amp; crypto</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/hardware-weather-clock.jpg" alt="Weather Clock Screen" />
      <br />
      <strong>Weather Clock</strong><br />
      <sub>24h IST clock, pixel-art icon, temp &amp; AQI</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/hardware-boot-splash.jpg" alt="Startup Splash Screen" />
      <br />
      <strong>Startup Splash</strong><br />
      <sub>Bordered boot status &amp; resilient Wi-Fi retry</sub>
    </td>
  </tr>
</table>

---

## On-Board Mobile & Desktop Web App

Served directly from the MatrixPortal S3 (`http://circuitpython.local:8080`) with zero external CDNs — fits cleanly on a single iPhone screen and supports **Add to Home Screen** (PWA-style standalone view).

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/webapp-market-quote.jpg" alt="Web App Market Quote Tab" width="300" />
      <br />
      <strong>Market Quote Tab</strong><br />
      <sub>Tap any symbol chip to jump live, Pin, or Refresh Google Sheet</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/webapp-weather-clock.jpg" alt="Web App Weather Clock Tab" width="300" />
      <br />
      <strong>Weather Clock Tab</strong><br />
      <sub>Tap Humidity, Precip, or AQI directly, Pin, or Refresh</sub>
    </td>
  </tr>
</table>

---

## Key Features

### Modular Screens (`CIRCUITPY/screens/`)
- **Market Quote ([screens/market_quote.py](CIRCUITPY/screens/market_quote.py)):**
  - Pixel-maximized 3-zone 64×32 layout: top-left 4-char symbol, right-aligned daily `%` delta, centered bold price (`spleen-8x16.bdf` / `7x13B.bdf` patched with the `₹` Rupee glyph).
  - Auto currency & asset-type formatting from Yahoo Finance (`USD`, `INR`, `EUR`, `GBP`, `JPY`, indices like `^NSEI`, FX like `USDINR=X`, crypto like `BTC-USD`), manual thousands commas, and width auto-fit fallback.
  - Dynamic watchlist & timing config synced from a private Google Sheet via a token-protected Google Apps Script endpoint.
- **Weather Clock ([screens/weather_clock.py](CIRCUITPY/screens/weather_clock.py)):**
  - **Top-Left:** 14×14 software-dimmable pixel-art weather icons (`Sunny`, `Partly Cloudy`, `Cloudy`, `Fog`, `Rainy`, `Storm`, `Clear Night`) mapped from WMO weather codes + day/night.
  - **Top-Right:** Bold 24h IST digital clock synced via NTP (`adafruit_ntp`).
  - **Bottom-Left:** Always-on temperature with a custom 3×3 pixel degree (`°`) ring.
  - **Bottom-Right:** Cycles every 4 s (or jumps on tap from the Web App) through **Humidity (`H:`)**, **Chance of Precipitation (`R:`)**, and **color-coded US AQI (`AQ:`)**, with 3 matching indicator dots along row 30.
  - Powered by **Open-Meteo** (Weather, Air Quality & City Geocoding — free, zero API keys).
- **Extensible Screen Registry ([screens/\_\_init\_\_.py](CIRCUITPY/screens/__init__.py)):** Adding a new screen is dropping a single subclass of `BaseScreen` into `screens/` and registering one line in `code.py` — the Web App discovers new tabs automatically.

### Local Web Portal & Hardware Controls
- **Global Top Bar:** Instant **Power ON/OFF** and smooth **Brightness (`10%–100%`)** with `25 / 50 / 75 / 100%` presets always reachable above the screen tabs.
- **Software RGB Dimming (`bit_depth=5`):** Since HUB75 `display.brightness` is binary on/off only, perceptual gamma scaling dims every text label and pixel-art palette cleanly while preserving saturated LED colors.
- **Segmented Settings Tab (`⚙`):** Configure **Startup Default Brightness**, **Startup Screen**, **City** (auto-geocoded via Open-Meteo, defaults to Bengaluru), view **System & Health** diagnostics (IP, Wi-Fi RSSI, Free RAM, Uptime, NVM Writes, Last Reset), and trigger a remote **Reboot**.
- **Web Workflow Friendly:** Auto-detects CircuitPython Web Workflow on port `80` and serves the Ticker Tape app cleanly on port `8080` while preserving `http://circuitpython.local/` for wireless deployments.

### Built for Power-Cut Resilience & Flash Longevity
- **RAM-First Runtime:** Stock quotes, watchlists, weather, AQI, live brightness, power toggle, and screen switches all live strictly in **RAM** — **zero flash writes** during daily operation.
- **Read-Only Filesystem:** `CIRCUITPY` flash remains read-only at runtime so sudden power cuts can never corrupt `.py` files, fonts, or `settings.toml`.
- **Flash-Safe NVM Saves:** Infrequent Settings saves (`Startup Brightness`, `Startup Screen`, `City`) write a compact CRC32-checked payload to `microcontroller.nvm` while temporarily pausing HUB75 Protomatter (`display.brightness = 0.0` → `_PM_stop()`), preventing ESP32-S3 Interrupt Watchdog resets during NVS flash writes.
- **Wi-Fi Auto-Recovery:** Boot retry loop with backoff + runtime Wi-Fi watchdog recovers automatically if your router boots slower than the MatrixPortal S3 after a power outage.

---

## System Architecture

```mermaid
flowchart LR
    Phone["Mobile & Desktop Browser<br/>(Local Web App :8080)"] <-->|"JSON REST API<br/>(RAM controls & Settings)"| S3
    GSheet["Private Google Sheet<br/>(Apps Script JSON)"] -->|"Watchlist & Config"| S3
    Yahoo["Yahoo Finance v8"] -->|"Live Quotes (RAM Cache)"| S3
    Meteo["Open-Meteo & NTP"] -->|"Weather, AQI, Geocode & IST"| S3
    S3["Adafruit MatrixPortal S3<br/>(ESP32-S3 • CircuitPython 11)"] -->|"HUB75 5-bit RGB"| Panel["64×32 P4 RGB LED Matrix"]
```

---

## Hardware Requirements

- **Controller:** [Adafruit MatrixPortal S3](https://www.adafruit.com/product/5778) (ESP32-S3, 8 MB Flash, 2 MB PSRAM, CircuitPython 11.x)
- **Display:** 64×32 P4 RGB LED Matrix Panel (HUB75, 1:16 scan)
- **Power Supply:**
  - 5V 3A USB-C adapter, **or**
  - Regulated **5V DC** external PSU (4A+ recommended) wired to the `+5V` / `GND` standoffs (typical draw ~0.45 A).

> [!CAUTION]
> **Power Safety:** Never connect a USB-C data cable to your computer while an external 5V PSU is powered on and wired to the `+5V`/`GND` standoffs — `VBUS` shares the `+5V` rail with no blocking diode.

---

## Repository Structure

```text
├── assets/                          # Hardware photos & mobile Web App screenshots
├── tools/
│   └── push_to_board.py             # 1-command wireless deploy via CircuitPython Web Workflow
├── Sample Programs/                 # Historical snapshots & earlier prototypes
├── CIRCUITPY/                       # Mirror of code running on the MatrixPortal S3
│   ├── code.py                      # Boot sequence & non-blocking main loop
│   ├── config_store.py              # RAM runtime state + CRC32-checked NVM settings
│   ├── display_mgr.py               # 5-bit HUB75 init, gamma dimming, splash, flash-safe guard
│   ├── net_services.py              # Resilient Wi-Fi, Google Sheet sync & Yahoo Finance cache
│   ├── weather_service.py           # NTP IST clock + Open-Meteo weather, AQI & geocoding
│   ├── web_server.py                # adafruit_httpserver JSON API & Web Workflow coexistence
│   ├── web_ui.html                  # Single-file zero-CDN mobile/desktop Web App
│   ├── screens/
│   │   ├── __init__.py              # BaseScreen contract & ScreenManager registry
│   │   ├── market_quote.py          # 3-zone static stock/FX/crypto screen
│   │   └── weather_clock.py         # 24h IST clock + 14×14 pixel-art icons + Temp/Hum/Rain/AQI
│   ├── fonts/                       # Patched BDF fonts (spleen-8x16.bdf & 7x13B.bdf with ₹)
│   └── lib/                         # CircuitPython 11.x .mpy libraries
└── README.md
```

---

## Setup & Wireless Deployment

### 1. Configure `CIRCUITPY/settings.toml` *(excluded from Git)*

```toml
CIRCUITPY_WIFI_SSID = "your-wifi-ssid"
CIRCUITPY_WIFI_PASSWORD = "your-wifi-password"
CIRCUITPY_WEB_API_PASSWORD = "your-web-workflow-password"

# Optional: Private Google Sheet Apps Script Web App endpoint
WATCHLIST_URL = "https://script.google.com/macros/s/.../exec"
WATCHLIST_TOKEN = "your-secret-token"
```

### 2. Deploy Wirelessly Over Wi-Fi

With CircuitPython Web Workflow enabled on the board, push updates from your laptop without unplugging external power:

```bash
# Preview files to upload
python3 tools/push_to_board.py --dry-run

# Push all project files (never overwrites settings.toml)
python3 tools/push_to_board.py

# Fast single-file push (e.g. Web UI tweak)
python3 tools/push_to_board.py --only web_ui.html
```

Then open **`http://circuitpython.local:8080`** (or `http://<board-ip>:8080`) on your phone or desktop.

---

## Roadmap

- [x] **Phase 1 — Core Refactor & Local Web App:** Non-blocking main loop, modular `screens/` registry, 5-bit software brightness + ON/OFF, power-cut-safe RAM/NVM architecture, mobile Web App, and wireless deploy script.
- [x] **Phase 2 — Weather Clock Screen:** Standalone `Weather Clock` module with NTP 24h IST time, 14×14 pixel-art weather icons, Open-Meteo Temp / Humidity / Precip % / AQI, and configurable city in Settings.
- [ ] **Phase 3 — Auto Rotation & Schedule Automations:** Auto screen rotation + weekday/time-based rules for scheduled ON/OFF, brightness levels, and screen switching with smart manual override and power-cut state recovery.
- [ ] **Phase 4 — Extras:** Quick Desk Message / Pomodoro screen, optional scrolling ticker screen, and STEMMA QT indoor sensor support.
