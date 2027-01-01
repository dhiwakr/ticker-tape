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

---

## Features

- **Market Quote ([screens/market_quote.py](CIRCUITPY/screens/market_quote.py)):** Live Yahoo Finance quotes with automatic currency/index formatting (`$`, `₹`, `€`, `£`, `¥`) and watchlist + timing synced from a private Google Sheet via Apps Script.
- **Weather Clock ([screens/weather_clock.py](CIRCUITPY/screens/weather_clock.py)):** 24h NTP clock, pixel-art weather icons (`Sunny`, `Partly Cloudy`, `Cloudy`, `Fog`, `Rainy`, `Storm`, `Clear Night`), temperature, humidity, rain probability, and color-coded US AQI via Open-Meteo (free, no API key).
- **Local Web App ([web_ui.html](CIRCUITPY/web_ui.html)):** Global Power ON/OFF and live 5-bit software brightness (`10%–100%`), direct screen tabs, and a Settings tab for startup defaults, city lookup, diagnostics, and remote reboot.
- **Modular Screens ([screens/\_\_init\_\_.py](CIRCUITPY/screens/__init__.py)):** Drop a new `BaseScreen` file into `CIRCUITPY/screens/` and register one line in `code.py` — the Web App picks it up automatically.
- **Power-Cut & Flash Safe:** Live data, brightness, power, and screen switches stay in RAM (zero runtime flash writes). Infrequent Settings saves use CRC-checked NVM with the LED refresh timer safely paused during writes.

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
WATCHLIST_URL = "https://script.google.com/macros/s/.../exec"
WATCHLIST_TOKEN = "your-secret-token"
```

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

---

## Roadmap

- [x] Modular screen framework & local mobile Web App (Power, Brightness, Pin, Refresh, Settings)
- [x] Live Market Quote screen (Google Sheet watchlist + Yahoo Finance)
- [x] Weather Clock screen (24h NTP clock, pixel-art weather icons, Temp, Humidity, Precip %, AQI)
- [ ] Auto screen rotation & scheduled automations (ON/OFF, brightness, screen switching)
- [ ] Additional screens (Desk Message / Pomodoro, optional scrolling ticker)
