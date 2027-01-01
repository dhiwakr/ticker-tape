"""Live RAM state + compact power-cut-safe NVM persistence.

Brightness and display power live strictly in RAM (defaulting to 75% and ON on
boot/power cut) so frequent adjustments cause ZERO flash writes and never
collide with HUB75 RGBMatrix DMA/timer interrupts.

Only infrequent user settings (screen mode, location, timezone, automation
rules) are persisted to microcontroller.nvm. On ESP32-S3, CircuitPython maps
microcontroller.nvm to ESP-IDF NVS with native atomic copy-on-write for small
blobs; storing a compact CRC32-checked payload at offset 0 keeps the blob
under ~256 bytes so NVS always maintains two atomic copies cleanly.
"""

import json
import struct
import time

try:
    import microcontroller
except ImportError:
    microcontroller = None


MAGIC = b"TTV3"
FORMAT_VERSION = 1
HEADER_FMT = "<4sHHI"  # magic(4), version(2), length(2), crc32(4)
HEADER_SIZE = struct.calcsize(HEADER_FMT)
SAVE_DEBOUNCE_SECONDS = 2.0

DEFAULT_STARTUP_BRIGHTNESS = 75
DEFAULT_STARTUP_POWER = True

DEFAULT_PERSISTENT = {
    "startup_brightness": DEFAULT_STARTUP_BRIGHTNESS,
    "startup_screen": "market",
    "mode": "manual",          # "manual" or "auto" (Auto deferred for later)
    "auto_dwell_seconds": 20,
    "tz_offset_minutes": 330,  # Default IST (+05:30)
    "use_24h": True,
    "city": "Bengaluru",
    "lat": 12.9716,
    "lon": 77.5946,
    "rules": [],               # Reserved for Phase 3 automation rules
}


def crc32(data: bytes) -> int:
    """Pure-Python CRC32 (IEEE 802.3) with zero optional C-module deps."""
    crc = 0xFFFFFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xEDB88320
            else:
                crc >>= 1
    return (~crc) & 0xFFFFFFFF


def _clamp_int(val, low: int, high: int, fallback: int) -> int:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return fallback
    if n < low:
        return low
    if n > high:
        return high
    return n


class ConfigStore:
    """Compact CRC32-checked NVM store for infrequent settings + RAM-only runtime state."""

    def __init__(self, nvm_backend=None):
        if nvm_backend is not None:
            self._nvm = nvm_backend
        elif microcontroller is not None and getattr(microcontroller, "nvm", None) is not None:
            self._nvm = microcontroller.nvm
        else:
            self._nvm = None

        self._max_len = min(1024, len(self._nvm)) if self._nvm is not None else 0

        self.state = dict(DEFAULT_PERSISTENT)
        # RAM-only live controls (never written to flash)
        self.runtime = {
            "power": DEFAULT_STARTUP_POWER,
            "brightness": DEFAULT_STARTUP_BRIGHTNESS,
            "active_screen": "market",
        }

        self._last_saved_bytes = b""
        self._dirty = False
        self._dirty_since = 0.0
        self._flash_guard = None
        self.nvm_writes_this_boot = 0
        self.loaded_from_nvm = False

        self.load()
        self.runtime["brightness"] = self.state["startup_brightness"]
        self.runtime["active_screen"] = self.state["startup_screen"]

    def set_flash_guard(self, guard_fn):
        """Register a wrapper fn(write_callable) that pauses RGBMatrix during NVS flash writes."""
        self._flash_guard = guard_fn

    def _sanitize(self, data: dict) -> dict:
        clean = dict(DEFAULT_PERSISTENT)
        if "startup_brightness" in data:
            clean["startup_brightness"] = _clamp_int(
                data["startup_brightness"], 10, 100, DEFAULT_STARTUP_BRIGHTNESS
            )
        if isinstance(data.get("startup_screen"), str) and data["startup_screen"]:
            clean["startup_screen"] = data["startup_screen"][:24]
        if data.get("mode") in ("manual", "auto"):
            clean["mode"] = data["mode"]
        if "auto_dwell_seconds" in data:
            clean["auto_dwell_seconds"] = _clamp_int(data["auto_dwell_seconds"], 5, 300, 20)
        if "tz_offset_minutes" in data:
            clean["tz_offset_minutes"] = _clamp_int(data["tz_offset_minutes"], -720, 840, 330)
        if "use_24h" in data:
            clean["use_24h"] = bool(data["use_24h"])
        if isinstance(data.get("city"), str) and data["city"].strip():
            clean["city"] = data["city"].strip()[:40]
        for coord, default_val in (("lat", 12.9716), ("lon", 77.5946)):
            if data.get(coord) is None:
                clean[coord] = default_val
            else:
                try:
                    clean[coord] = float(data[coord])
                except (TypeError, ValueError):
                    clean[coord] = default_val
        if isinstance(data.get("rules"), list):
            clean["rules"] = data["rules"][:12]
        return clean

    def load(self):
        """Load persisted settings from offset 0 of NVM if valid."""
        self.state = dict(DEFAULT_PERSISTENT)
        self._last_saved_bytes = b""
        self.loaded_from_nvm = False

        if self._nvm is None or self._max_len <= HEADER_SIZE:
            return

        try:
            raw_hdr = bytes(self._nvm[0:HEADER_SIZE])
            magic, version, length, expected_crc = struct.unpack(HEADER_FMT, raw_hdr)
            if magic != MAGIC or version != FORMAT_VERSION:
                return
            if length == 0 or (HEADER_SIZE + length) > self._max_len:
                return
            payload = bytes(self._nvm[HEADER_SIZE : HEADER_SIZE + length])
            if crc32(payload) != expected_crc:
                return
            parsed = json.loads(payload.decode("utf-8"))
            if isinstance(parsed, dict):
                self.state = self._sanitize(parsed)
                self._last_saved_bytes = payload
                self.loaded_from_nvm = True
        except Exception as e:
            print("NVM load skipped (using defaults):", e)

    def get(self, key: str, default=None):
        if key in self.runtime:
            return self.runtime[key]
        return self.state.get(key, default)

    def set_runtime(self, key: str, value):
        """Update RAM-only state (brightness, power) with zero flash writes."""
        if key == "brightness":
            self.runtime["brightness"] = _clamp_int(value, 10, 100, DEFAULT_STARTUP_BRIGHTNESS)
        elif key == "power":
            self.runtime["power"] = bool(value)
        else:
            self.runtime[key] = value

    def update(self, changes: dict, persist: bool = True, now: float = None):
        """Update persistent settings in RAM; schedule debounced NVM write if changed."""
        merged = dict(self.state)
        merged.update(changes)
        sanitized = self._sanitize(merged)
        if sanitized == self.state:
            return False
        self.state = sanitized
        if persist and self._nvm is not None:
            self._dirty = True
            self._dirty_since = time.monotonic() if now is None else now
        return True

    def flush(self, force: bool = False) -> bool:
        """Write compact CRC-protected blob to offset 0 of NVM only if changed."""
        if self._nvm is None or self._max_len <= HEADER_SIZE:
            self._dirty = False
            return False
        if not self._dirty and not force:
            return False

        payload = json.dumps(self.state).encode("utf-8")
        if len(payload) + HEADER_SIZE > self._max_len:
            print("NVM payload too large; skipping write:", len(payload))
            self._dirty = False
            return False

        if payload == self._last_saved_bytes and not force:
            self._dirty = False
            return False

        header = struct.pack(
            HEADER_FMT,
            MAGIC,
            FORMAT_VERSION,
            len(payload),
            crc32(payload),
        )
        frame = header + payload

        def _do_write():
            self._nvm[0 : len(frame)] = frame

        if self._flash_guard is not None:
            self._flash_guard(_do_write)
        else:
            _do_write()

        self._last_saved_bytes = payload
        self._dirty = False
        self.loaded_from_nvm = True
        self.nvm_writes_this_boot += 1
        print(f"Saved config to NVM ({len(payload)}B)")
        return True

    def tick_save(self, now: float = None) -> bool:
        if not self._dirty:
            return False
        t = time.monotonic() if now is None else now
        if (t - self._dirty_since) >= SAVE_DEBOUNCE_SECONDS:
            return self.flush()
        return False

    def is_pending_save(self) -> bool:
        return self._dirty
