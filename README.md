# Ticker Tape using MatrixPortal S3

A real-time desktop market ticker built with **CircuitPython** on the **Adafruit MatrixPortal S3** and a **64×32 RGB LED Matrix (4mm pitch)**. It cycles through a customizable watchlist, pulls live prices and daily percentage changes from Yahoo Finance over Wi-Fi, and maximizes every pixel on the 64×32 grid.

![Live MatrixPortal S3 Stock Ticker](assets/ticker-demo.jpg)

## Features

- **Pixel-Maximized Three-Zone Layout:**
  - **Top-Left:** Crisp white ticker symbol (`6×12` font).
  - **Top-Right:** Right-aligned daily percentage change (`6×12` font), color-coded green (`#00FF00`) or red (`#FF0000`).
  - **Bottom Half:** Full-width live price rendered in a bold `7×13` bitmap font (`7x13B.bdf`) for clear readability across a desk or room.
- **Live Yahoo Finance Data:** Fetches real-time quotes (`regularMarketPrice` vs. `chartPreviousClose`) via Yahoo Finance's chart endpoint with zero API keys required.
- **Smart Quote Caching:** Caches quotes in memory with a configurable TTL to keep watchlist transitions instant while avoiding rate limits.
- **Multi-Asset Support:** Works with US equities (`NVDA`, `AAPL`), Indian NSE/BSE stocks (`RELIANCE.NS`), and cryptocurrencies (`BTC-USD`).

## Hardware Requirements

- **Controller:** [Adafruit MatrixPortal S3](https://www.adafruit.com/product/5778) (ESP32-S3, 8MB Flash, 2MB PSRAM)
- **Display:** 64×32 RGB LED Matrix Panel (4mm pitch, HUB75 interface)
- **Power Supply:**
  - USB-C power adapter (for development and standard desk use), **or**
  - Regulated **5V DC SMPS** (4A+ recommended) wired directly to the `+5V` and `GND` standoffs for full-brightness standalone operation.

> **Power Safety Note:** Never connect a USB-C data cable to your computer while a 5V SMPS is powered on and wired to the `+5V`/`GND` standoffs, as both share the 5V rail without a blocking diode.

## Repository Structure

```text
├── assets/
│   └── ticker-demo.jpg       # Project preview photo
├── fonts/
│   └── 7x13B.bdf             # Bold bitmap font for bottom price row
├── code.py                   # Main CircuitPython application
├── settings.toml.example     # Template for Wi-Fi credentials
├── .gitignore                # CircuitPython, macOS, and secrets ignore rules
└── README.md
```

## Roadmap & Dynamic Watchlist Portal Options
To manage your watchlist from a phone or laptop without editing code.py, three deployment architectures are planned:

[ ] 1. On-Board Local Web Portal (adafruit_httpserver): Self-hosted mobile-friendly web UI served directly from the MatrixPortal S3 over local Wi-Fi (http://matrixportal.local), persisting watchlist updates to onboard flash with zero cloud dependencies.

[ ] 2. Google Sheets Remote Sync: Maintain tickers in a Google Sheet published as CSV/JSON (via Google Apps Script), allowing watchlist edits from anywhere on cellular or Wi-Fi without boot.py flash-write workarounds.

[ ] 3. Hosted Micro-App Endpoint: Lightweight single-page web app (Cloudflare Pages/Workers KV or private GitHub Gist) serving a clean JSON watchlist endpoint polled periodically by the board.

[ ] 4. Custom Enclosure: 3D-printed desktop stand with a diffused black acrylic front plate.