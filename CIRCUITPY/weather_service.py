"""NTP IST Clock + Open-Meteo Weather, Precipitation & AQI service (RAM-only).

All weather, AQI, and clock data live strictly in RAM (zero flash writes).
Uses Open-Meteo free APIs with zero API keys required.
"""

import gc
import time

try:
    import rtc
    import adafruit_ntp
except ImportError:
    rtc = None
    adafruit_ntp = None


DEFAULT_CITY = "Bengaluru"
DEFAULT_LAT = 12.9716
DEFAULT_LON = 77.5946
DEFAULT_TZ_OFFSET_MIN = 330  # IST (+05:30)

NTP_SYNC_INTERVAL_SECONDS = 21600  # 6 hours
NTP_RETRY_SECONDS = 60
WEATHER_CACHE_SECONDS = 900        # 15 minutes
WEATHER_RETRY_SECONDS = 90
HTTP_TIMEOUT_SECONDS = 10


def url_encode(text: str) -> str:
    out = []
    for ch in text.strip():
        if ("A" <= ch <= "Z") or ("a" <= ch <= "z") or ("0" <= ch <= "9") or ch in "-_.~":
            out.append(ch)
        elif ch == " ":
            out.append("%20")
        else:
            for b in ch.encode("utf-8"):
                out.append(f"%{b:02X}")
    return "".join(out)


def wmo_to_icon(code, is_day: bool = True) -> tuple:
    """Map Open-Meteo WMO weather code + is_day to (icon_key, short_label)."""
    try:
        c = int(code)
    except (TypeError, ValueError):
        return ("cloudy", "Cloudy")

    if c == 0:
        return ("sunny", "Clear") if is_day else ("night", "Clear Night")
    if c in (1, 2):
        return ("partly", "Partly Cloudy") if is_day else ("night", "Mostly Clear")
    if c == 3:
        return ("cloudy", "Cloudy")
    if c in (45, 48):
        return ("fog", "Foggy")
    if c in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return ("rainy", "Rainy")
    if c in (71, 73, 75, 77, 85, 86):
        return ("cloudy", "Snow")
    if c in (95, 96, 99):
        return ("storm", "Storm")
    return ("cloudy", "Cloudy")


def aqi_category(aqi) -> str:
    if aqi is None:
        return "--"
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Moderate"
    if aqi <= 150:
        return "Sensitive"
    if aqi <= 200:
        return "Poor"
    if aqi <= 300:
        return "Very Poor"
    return "Severe"


class WeatherService:
    def __init__(self, net, store):
        self.net = net
        self.store = store

        self.city = store.get("city") or DEFAULT_CITY
        lat = store.get("lat")
        lon = store.get("lon")
        self.lat = float(lat) if lat is not None else DEFAULT_LAT
        self.lon = float(lon) if lon is not None else DEFAULT_LON
        self.tz_offset_minutes = int(store.get("tz_offset_minutes", DEFAULT_TZ_OFFSET_MIN))

        self.time_synced = False
        self._last_ntp_sync = -999999.0

        self.data = None
        self._last_weather_fetch = -999999.0
        self.last_error = ""

    def set_location(self, city: str, lat: float, lon: float):
        self.city = city or DEFAULT_CITY
        self.lat = float(lat)
        self.lon = float(lon)
        # Invalidate RAM cache so the new city fetches immediately
        self._last_weather_fetch = -999999.0
        self.data = None

    def sync_time(self, force: bool = False) -> bool:
        """Sync wall-clock IST time into ESP32-S3 RTC via NTP."""
        if adafruit_ntp is None or rtc is None or self.net.pool is None:
            return False

        now = time.monotonic()
        interval = NTP_SYNC_INTERVAL_SECONDS if self.time_synced else NTP_RETRY_SECONDS
        if not force and (now - self._last_ntp_sync) < interval:
            return self.time_synced

        try:
            ntp = adafruit_ntp.NTP(
                self.net.pool,
                tz_offset=self.tz_offset_minutes / 60.0,
                socket_timeout=3.0,
            )
            rtc.RTC().datetime = ntp.datetime
            self.time_synced = True
            self._last_ntp_sync = now
            lt = time.localtime()
            print(f"NTP synced (IST): {lt.tm_hour:02d}:{lt.tm_min:02d}:{lt.tm_sec:02d}")
            return True
        except Exception as e:
            print("NTP sync failed:", e)
            self._last_ntp_sync = now
            return False
        finally:
            gc.collect()

    def get_time_hm(self) -> str:
        """Return current 24h local time as 'HH:MM' (or '--:--' if unsynced)."""
        if not self.time_synced:
            return "--:--"
        lt = time.localtime()
        return f"{lt.tm_hour:02d}:{lt.tm_min:02d}"

    def get_date_parts(self) -> tuple:
        """Return (weekday_3, 'DD MMM') e.g. ('SAT', '02 JAN'), or ('', '') if unsynced."""
        if not self.time_synced:
            return ("", "")
        wdays = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
        months = (
            "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
            "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
        )
        lt = time.localtime()
        wday = wdays[lt.tm_wday] if 0 <= lt.tm_wday < 7 else ""
        mon = months[lt.tm_mon - 1] if 1 <= lt.tm_mon <= 12 else ""
        return (wday, f"{lt.tm_mday:02d} {mon}")

    def geocode_city(self, query: str) -> dict:
        """Resolve a city name to canonical name + latitude/longitude via Open-Meteo."""
        q = (query or "").strip()
        if not q:
            return {"ok": False, "error": "City name is empty"}
        if self.net.requests is None:
            return {"ok": False, "error": "Network not ready"}

        url = (
            "https://geocoding-api.open-meteo.com/v1/search"
            f"?name={url_encode(q)}&count=1&language=en&format=json"
        )
        try:
            resp = self.net.requests.get(url, timeout=HTTP_TIMEOUT_SECONDS)
            try:
                payload = resp.json()
            finally:
                resp.close()

            results = payload.get("results") or []
            if not results:
                return {"ok": False, "error": f"City '{q}' not found"}

            top = results[0]
            name = str(top.get("name") or q)[:40]
            country = str(top.get("country_code") or "")
            lat = round(float(top["latitude"]), 4)
            lon = round(float(top["longitude"]), 4)
            return {
                "ok": True,
                "city": name,
                "country": country,
                "lat": lat,
                "lon": lon,
            }
        except Exception as e:
            print("Geocoding failed:", e)
            return {"ok": False, "error": "City lookup failed"}
        finally:
            gc.collect()

    def fetch_weather(self, force: bool = False) -> bool:
        """Fetch current Temp, Humidity, Precip %, Weather Code, and US AQI into RAM."""
        if self.net.requests is None:
            return False

        now = time.monotonic()
        interval = WEATHER_CACHE_SECONDS if self.data is not None else WEATHER_RETRY_SECONDS
        if not force and (now - self._last_weather_fetch) < interval:
            return self.data is not None

        wx_url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={self.lat}&longitude={self.lon}"
            "&current=temperature_2m,relative_humidity_2m,is_day,weather_code"
            "&hourly=precipitation_probability&forecast_hours=1&timezone=auto"
        )
        aqi_url = (
            "https://air-quality-api.open-meteo.com/v1/air-quality"
            f"?latitude={self.lat}&longitude={self.lon}"
            "&current=us_aqi"
        )

        try:
            resp = self.net.requests.get(wx_url, timeout=HTTP_TIMEOUT_SECONDS)
            try:
                wx = resp.json()
            finally:
                resp.close()

            cur = wx.get("current") or {}
            temp = float(cur["temperature_2m"])
            humidity = int(round(float(cur["relative_humidity_2m"])))
            is_day = bool(int(cur.get("is_day", 1)))
            wmo_code = int(cur.get("weather_code", 0))

            hourly_precip = (wx.get("hourly") or {}).get("precipitation_probability") or []
            precip_prob = int(round(float(hourly_precip[0]))) if hourly_precip else 0

            # Fetch AQI (best-effort so weather still displays if AQI endpoint hiccups)
            aqi_val = self.data["aqi"] if self.data else None
            try:
                ar = self.net.requests.get(aqi_url, timeout=HTTP_TIMEOUT_SECONDS)
                try:
                    aq = ar.json()
                finally:
                    ar.close()
                raw_aqi = (aq.get("current") or {}).get("us_aqi")
                if raw_aqi is not None:
                    aqi_val = int(round(float(raw_aqi)))
            except Exception as ae:
                print("AQI fetch failed (keeping previous):", ae)

            icon_key, cond_label = wmo_to_icon(wmo_code, is_day)
            self.data = {
                "temp": temp,
                "humidity": humidity,
                "precip_prob": precip_prob,
                "aqi": aqi_val,
                "aqi_label": aqi_category(aqi_val),
                "wmo_code": wmo_code,
                "is_day": is_day,
                "icon": icon_key,
                "condition": cond_label,
                "ts": now,
            }
            self._last_weather_fetch = now
            self.last_error = ""
            print(
                f"Weather ({self.city}): {temp:.1f}C, H:{humidity}%, "
                f"R:{precip_prob}%, AQI:{aqi_val}, {cond_label}"
            )
            return True
        except Exception as e:
            print("Weather fetch failed:", e)
            self._last_weather_fetch = now
            self.last_error = str(e)[:60]
            return False
        finally:
            gc.collect()
