# Ticker Tape

A Wi-Fi smart desk display built with **CircuitPython 11** on an **Adafruit MatrixPortal S3** and a **64×32 RGB LED Matrix**. It displays live market quotes synced from a Google Sheet, a pixel-art weather clock with AQI, and hosts a mobile-friendly Web App directly on the board.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/hardware-market-quote.jpg" alt="Market Quote Screen" /><br />
      <strong>Market Quote</strong><br />
      <sub>Live stocks, ETFs, FX, indices &amp; crypto</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/hardware-weather-clock.jpg" alt="Weather Clock Screen" /><br />
      <strong>Weather Clock</strong><br />
      <sub>24h NTP clock, pixel-art icon, temp, humidity, rain % &amp; AQI</sub>
    </td>
  </tr>
</table>

---

## On-Board Mobile Web App

Served directly from the MatrixPortal S3 (`http://circuitpython.local:8080`) with zero external dependencies — add it to your phone's Home Screen for instant one-tap control.

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/webapp-market-quote.jpg" alt="Market Quote Web App" width="280" /><br />
      <strong>Market Quote</strong><br />
      <sub>Tap any symbol to jump, Pin, or Refresh Sheet</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/webapp-weather-clock.jpg" alt="Weather Clock Web App" width="280" /><br />
      <strong>Weather Clock</strong><br />
      <sub>Tap Humidity, Precip, or AQI directly, Pin, or Refresh</sub>
    </td>
  </tr>
</table>

---

## Features

- **Market Quote ([screens/market_quote.py](CIRCUITPY/screens/market_quote.py)):** Live Yahoo Finance quotes with automatic currency/index formatting (`$`, `₹`, `€`, `£`, `¥`) and watchlist + timing synced from a private Google Sheet via Apps Script.
- **Weather Clock ([screens/weather_clock.py](CIRCUITPY/screens/weather_clock.py)):** 24h NTP clock, pixel-art weather icons (`Sunny`, `Partly Cloudy`, `Cloudy`, `Fog`, `Rainy`, `Storm`, `Clear Night`), temperature, humidity, precipitation chance, and color-coded US AQI via Open-Meteo (free, no API key).
- **Local Web App ([web_ui.html](CIRCUITPY/web_ui.html)):** Global Power ON/OFF and 5-bit software brightness (`10%–100%`), direct screen tabs, and a Settings tab for startup defaults, city lookup, system diagnostics, and remote reboot.
- **Modular Screens ([screens/\_\_init\_\_.py](CIRCUITPY/screens/__init__.py)):** Drop a new `BaseScreen` subclass into `CIRCUITPY/screens/` and register one line in `code.py` — the Web App discovers it automatically.
- **Power-Cut & Flash Safe:** Live data, brightness, power, and screen switches stay in RAM (zero runtime flash writes). Infrequent Settings saves use CRC-checked NVM while safely pausing the LED refresh timer.

---

## Architecture

```mermaid
flowchart LR
    Web["Phone / Desktop Browser"] <-->|"Local Web App (:8080)"| S3
    GSheet["Google Sheet (Apps Script)"] -->|"Watchlist"| S3
    Yahoo["Yahoo Finance"] -->|"Quotes"| S3
    Meteo["Open-Meteo & NTP"] -->|"Weather, AQI & Time"| S3
    S3["MatrixPortal S3<br/>(CircuitPython 11)"] --> Panel["64×32 HUB75 LED Matrix"]
```

---

## Hardware & Power

- **Board:** [Adafruit MatrixPortal S3](https://www.adafruit.com/product/5778) (ESP32-S3, CircuitPython 11.x)
- **Panel:** 64×32 P4 RGB LED Matrix (HUB75, 1:16 scan)
- **Power:** 5V 3A USB-C adapter **or** regulated 5V DC supply (4A+) wired to the `+5V`/`GND` standoffs (~0.45 A typical draw).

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
WATCHLIST_URL = "https://script.google.com/macros/s/.../exec"
WATCHLIST_TOKEN = "your-secret-token"
```

2. Push updates wirelessly over CircuitPython Web Workflow (never overwrites `settings.toml`):

```bash
python3 tools/push_to_board.py                     # Upload all project files
python3 tools/push_to_board.py --only web_ui.html  # Single-file push
```

3. Open `http://circuitpython.local:8080` (or `http://<board-ip>:8080`).

---

## Project Layout

```text
├── CIRCUITPY/                 # Mirror of code running on MatrixPortal S3
│   ├── code.py                # Boot sequence & non-blocking main loop
│   ├── screens/               # Plug-in screens (market_quote, weather_clock)
│   ├── display_mgr.py         # 5-bit HUB75 driver, gamma dimming, boot status
│   ├── config_store.py        # RAM runtime state + CRC-checked NVM settings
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

---

## Roadmap

- [x] Modular screen framework & local mobile Web App (Power, Brightness, Pin, Refresh, Settings)
- [x] Live Market Quote screen (Google Sheet watchlist + Yahoo Finance)
- [x] Weather Clock screen (24h NTP clock, pixel-art icons, Temp, Humidity, Precip %, AQI)
- [x] Auto screen rotation & scheduled automations (ON/OFF, brightness, screen switching)
- [ ] Additional Tidbyt-style apps (Desk Message / Pomodoro, World Clock, Sports, etc.)
- [ ] **Platform Scaling *(trigger at 4+ apps)*:** Lazy screen loading (build `displayio.Group` on demand to keep boot fast & RAM flat) + dynamic Apps playlist & schema-driven Web App UI (no manual HTML edits per new app)
