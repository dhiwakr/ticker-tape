<<<<<<< HEAD
# Ticker Tape

A Wi-Fi smart desk display built with **CircuitPython** on an **Adafruit MatrixPortal S3** and a **64×32 RGB LED Matrix**. It cycles live market quotes from a Google Sheet, displays a pixel-art weather clock with AQI, and hosts a mobile-friendly Web App directly on the board.

<table>
  <tr>
    <td align="center" width="33%">
      <img src="assets/hardware-market-quote.jpg" alt="Market Quote Screen" /><br />
      <strong>Market Quote</strong><br />
      <sub>Live stocks, FX, indices &amp; crypto</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/hardware-weather-clock.jpg" alt="Weather Clock Screen" /><br />
      <strong>Weather Clock</strong><br />
      <sub>24h NTP clock, weather icon, temp &amp; AQI</sub>
    </td>
    <td align="center" width="33%">
      <img src="assets/hardware-boot-splash.jpg" alt="Startup Status" /><br />
      <strong>Boot Status</strong><br />
      <sub>Wi-Fi &amp; watchlist sync with auto-retry</sub>
    </td>
  </tr>
</table>

---

## Mobile Web App

Hosted directly on the board (`http://circuitpython.local:8080`) with no external dependencies — add it to your phone's Home Screen for instant control.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/webapp-market-quote.jpg" alt="Market Quote Web App" width="290" /><br />
      <strong>Market Quote</strong><br />
      <sub>Tap any symbol to jump, Pin, or Refresh Sheet</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/webapp-weather-clock.jpg" alt="Weather Clock Web App" width="290" /><br />
      <strong>Weather Clock</strong><br />
      <sub>Tap Humidity, Precip, or AQI directly, Pin, or Refresh</sub>
    </td>
  </tr>
</table>

=======
# Ticker Tape — Smart Desk Display on MatrixPortal S3

A modular, Wi-Fi connected **64×32 RGB LED Matrix** smart desk display built with **CircuitPython 11** on the **Adafruit MatrixPortal S3 (ESP32-S3)**. It combines a live **Market Quote** ticker (synced dynamically from a private Google Sheet), a **Weather Clock** with 14×14 pixel-art icons and AQI, and a **zero-dependency mobile/desktop Web App** hosted directly on the microcontroller.

>>>>>>> e0633e7057abaa9e537b5ea68c793458348693fb
---

## Hardware Showcase

<<<<<<< HEAD
- **Market Quote ([screens/market_quote.py](CIRCUITPY/screens/market_quote.py)):** Live Yahoo Finance quotes with automatic currency/index formatting (`$`, `₹`, `€`, `£`, `¥`) and watchlist + timing synced from a private Google Sheet via Apps Script.
- **Weather Clock ([screens/weather_clock.py](CIRCUITPY/screens/weather_clock.py)):** 24h NTP clock, pixel-art weather icons (`Sunny`, `Partly Cloudy`, `Cloudy`, `Fog`, `Rainy`, `Storm`, `Clear Night`), temperature, humidity, rain probability, and color-coded US AQI via Open-Meteo (free, no API key).
- **Local Web App ([web_ui.html](CIRCUITPY/web_ui.html)):** Global Power ON/OFF and live 5-bit software brightness (`10%–100%`), direct screen tabs, and a Settings tab for startup defaults, city lookup, diagnostics, and remote reboot.
- **Modular Screens ([screens/\_\_init\_\_.py](CIRCUITPY/screens/__init__.py)):** Drop a new `BaseScreen` file into `CIRCUITPY/screens/` and register one line in `code.py` — the Web App picks it up automatically.
- **Power-Cut & Flash Safe:** Live data, brightness, power, and screen switches stay in RAM (zero runtime flash writes). Infrequent Settings saves use CRC-checked NVM with the LED refresh timer safely paused during writes.
=======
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
>>>>>>> e0633e7057abaa9e537b5ea68c793458348693fb

---

<<<<<<< HEAD
## Architecture

```mermaid
flowchart LR
    Web["Phone / Desktop Browser"] <-->|"Local Web App (:8080)"| S3
    GSheet["Google Sheet (Apps Script)"] -->|"Watchlist"| S3
    Yahoo["Yahoo Finance"] -->|"Quotes"| S3
    Meteo["Open-Meteo & NTP"] -->|"Weather, AQI & Time"| S3
    S3["MatrixPortal S3<br/>(CircuitPython 11)"] --> Panel["64×32 HUB75 LED Matrix"]
=======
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
>>>>>>> e0633e7057abaa9e537b5ea68c793458348693fb
```

---

<<<<<<< HEAD
## Hardware & Power

- **Board:** [Adafruit MatrixPortal S3](https://www.adafruit.com/product/5778) (ESP32-S3, CircuitPython 11.x)
- **Panel:** 64×32 P4 RGB LED Matrix (HUB75, 1:16 scan)
- **Power:** 5V 3A USB-C adapter **or** regulated 5V DC supply (4A+) on the `+5V`/`GND` standoffs (~0.45 A typical draw).

> [!CAUTION]
> Never connect USB-C while an external 5V power supply is connected to the `+5V`/`GND` standoffs — they share the 5V rail without a blocking diode.

---

## Quick Setup & Wireless Deploy

1. Create `CIRCUITPY/settings.toml` *(ignored by Git)*:

```toml
CIRCUITPY_WIFI_SSID = "your-wifi-ssid"
CIRCUITPY_WIFI_PASSWORD = "your-wifi-password"
CIRCUITPY_WEB_API_PASSWORD = "your-web-workflow-password"

# Optional: private Google Sheet Apps Script endpoint
=======
## Setup & Wireless Deployment

### 1. Configure `CIRCUITPY/settings.toml` *(excluded from Git)*

```toml
CIRCUITPY_WIFI_SSID = "your-wifi-ssid"
CIRCUITPY_WIFI_PASSWORD = "your-wifi-password"
CIRCUITPY_WEB_API_PASSWORD = "your-web-workflow-password"

# Optional: Private Google Sheet Apps Script Web App endpoint
>>>>>>> e0633e7057abaa9e537b5ea68c793458348693fb
WATCHLIST_URL = "https://script.google.com/macros/s/.../exec"
WATCHLIST_TOKEN = "your-secret-token"
```

<<<<<<< HEAD
2. Push updates wirelessly over CircuitPython Web Workflow (never overwrites `settings.toml`):

```bash
python3 tools/push_to_board.py                # Upload all project files
python3 tools/push_to_board.py --only web_ui.html  # Single-file push
```

3. Open `http://circuitpython.local:8080` (or `http://<board-ip>:8080`).

---

## Project Layout

```text
├── CIRCUITPY/                 # Running code mirrored from MatrixPortal S3
│   ├── code.py                # Boot sequence & non-blocking loop
│   ├── screens/               # Plug-in screen modules (market_quote, weather_clock)
│   ├── display_mgr.py         # 5-bit HUB75 driver, gamma dimming, splash
│   ├── config_store.py        # RAM state + CRC-checked NVM settings
│   ├── net_services.py        # Wi-Fi watchdog, Google Sheet sync & Yahoo quotes
│   ├── weather_service.py     # NTP clock & Open-Meteo weather/AQI/geocoding
│   ├── web_server.py          # Local HTTP API (coexists with Web Workflow)
│   ├── web_ui.html            # Mobile/desktop Web App
│   ├── fonts/                 # Custom BDF fonts (patched with ₹)
│   └── lib/                   # CircuitPython 11.x libraries
├── tools/push_to_board.py     # Wireless deploy script
├── Sample Programs/           # Earlier standalone prototypes
└── assets/                    # Hardware photos & app screenshots
```
=======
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
>>>>>>> e0633e7057abaa9e537b5ea68c793458348693fb

---

## Roadmap

<<<<<<< HEAD
- [x] Modular screen framework & local mobile Web App (Power, Brightness, Pin, Refresh, Settings)
- [x] Live Market Quote screen (Google Sheet watchlist + Yahoo Finance)
- [x] Weather Clock screen (24h NTP clock, pixel-art weather icons, Temp, Humidity, Precip %, AQI)
- [ ] Auto screen rotation & scheduled automations (ON/OFF, brightness, screen switching)
- [ ] Additional screens (Desk Message / Pomodoro, optional scrolling ticker)
=======
- [x] **Phase 1 — Core Refactor & Local Web App:** Non-blocking main loop, modular `screens/` registry, 5-bit software brightness + ON/OFF, power-cut-safe RAM/NVM architecture, mobile Web App, and wireless deploy script.
- [x] **Phase 2 — Weather Clock Screen:** Standalone `Weather Clock` module with NTP 24h IST time, 14×14 pixel-art weather icons, Open-Meteo Temp / Humidity / Precip % / AQI, and configurable city in Settings.
- [ ] **Phase 3 — Auto Rotation & Schedule Automations:** Auto screen rotation + weekday/time-based rules for scheduled ON/OFF, brightness levels, and screen switching with smart manual override and power-cut state recovery.
- [ ] **Phase 4 — Extras:** Quick Desk Message / Pomodoro screen, optional scrolling ticker screen, and STEMMA QT indoor sensor support.
>>>>>>> e0633e7057abaa9e537b5ea68c793458348693fb
