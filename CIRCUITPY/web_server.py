"""Lightweight local Web Portal (mDNS + adafruit_httpserver JSON API).

Serves http://tickertape.local (and fallback IP) directly from MatrixPortal S3.
Uses FileResponse to stream web_ui.html from flash with minimal RAM usage.
"""

import gc
import json
import os
import time
import wifi
import microcontroller
from adafruit_httpserver import (
    BAD_REQUEST_400,
    GET,
    POST,
    FileResponse,
    JSONResponse,
    Request,
    Server,
)

try:
    import mdns
except ImportError:
    mdns = None


DEFAULT_HOSTNAME = "tickertape"


def _detect_web_workflow():
    has_wf = bool(os.getenv("CIRCUITPY_WEB_API_PASSWORD"))
    if not has_wf:
        return False, None
    try:
        wf_port = int(os.getenv("CIRCUITPY_WEB_API_PORT") or 80)
    except ValueError:
        wf_port = 80
    return True, wf_port


def _parse_json_body(request: Request) -> dict:
    try:
        data = request.json()
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    try:
        raw = request.body
        if raw:
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


class WebPortal:
    def __init__(self, ctx: dict, boot_monotonic: float):
        self.ctx = ctx
        self.boot_monotonic = boot_monotonic
        self.mdns_server = None
        self.server = None
        self.reboot_at = None
        self.hostname = DEFAULT_HOSTNAME
        self.port = 80

    def start(self):
        has_wf, wf_port = _detect_web_workflow()
        custom_host = (os.getenv("TICKERTAPE_HOSTNAME") or "").strip()
        custom_port = os.getenv("TICKERTAPE_PORT")

        if custom_port:
            try:
                desired_port = int(custom_port)
            except ValueError:
                desired_port = 8080 if wf_port == 80 else 80
        else:
            # Avoid colliding with CircuitPython Web Workflow (port 80 by default)
            desired_port = 8080 if wf_port == 80 else 80

        # 1. Start HTTP server (root_path=None disables wildcard file serving so
        # settings.toml and source files are never exposed over HTTP)
        pool = self.ctx["net"].pool
        self.server = Server(pool, root_path=None, debug=False)
        self._register_routes()

        ip = self.ctx["net"].get_ip()
        try:
            self.server.start(host=ip, port=desired_port)
            self.port = desired_port
        except OSError as e:
            if desired_port == 80:
                print("Port 80 busy (Web Workflow active?); falling back to 8080:", e)
                self.server.start(host=ip, port=8080)
                self.port = 8080
            else:
                raise

        # 2. Configure mDNS carefully: preserve circuitpython.local when Web Workflow
        # is active unless the user explicitly sets TICKERTAPE_HOSTNAME.
        if has_wf and not custom_host:
            self.hostname = "circuitpython"
            if mdns is not None:
                try:
                    self.mdns_server = mdns.Server(wifi.radio)
                    self.mdns_server.advertise_service(
                        service_type="_http", protocol="_tcp", port=self.port
                    )
                except Exception as e:
                    print("mDNS service advertise skipped:", e)
        else:
            self.hostname = custom_host or DEFAULT_HOSTNAME
            if mdns is not None:
                try:
                    self.mdns_server = mdns.Server(wifi.radio)
                    self.mdns_server.hostname = self.hostname
                    self.mdns_server.advertise_service(
                        service_type="_http", protocol="_tcp", port=self.port
                    )
                except Exception as e:
                    print("mDNS start failed (IP access still works):", e)

        port_suffix = "" if self.port == 80 else f":{self.port}"
        print(
            f"Web portal listening on http://{ip}{port_suffix} "
            f"and http://{self.hostname}.local{port_suffix}"
        )

    def _display_host(self) -> str:
        port_suffix = "" if self.port == 80 else f":{self.port}"
        return f"{self.hostname}.local{port_suffix}"

    def _build_state_payload(self) -> dict:
        now = time.monotonic()
        store = self.ctx["store"]
        display_mgr = self.ctx["display"]
        net = self.ctx["net"]
        screen_mgr = self.ctx["screens"]

        wx = self.ctx.get("weather")
        return {
            "ok": True,
            "hostname": self._display_host(),
            "port": self.port,
            "power": display_mgr.power_on,
            "brightness": display_mgr.brightness,
            "startup_brightness": store.get("startup_brightness", 75),
            "startup_screen": store.get("startup_screen", "market"),
            "mode": screen_mgr.mode,
            "active_screen": screen_mgr.active.screen_id if screen_mgr.active else "",
            "screens": screen_mgr.list_screens(),
            "now_showing": screen_mgr.get_status(self.ctx),
            "weather_config": {
                "city": wx.city if wx else store.get("city", "Bengaluru"),
                "lat": wx.lat if wx else store.get("lat", 12.9716),
                "lon": wx.lon if wx else store.get("lon", 77.5946),
                "tz_offset_minutes": wx.tz_offset_minutes if wx else 330,
            },
            "sync": net.get_sync_status(now),
            "system": {
                "ip": net.get_ip(),
                "port": self.port,
                "rssi": net.get_rssi(),
                "free_ram": gc.mem_free(),
                "uptime_seconds": int(max(0, now - self.boot_monotonic)),
                "bit_depth": display_mgr.bit_depth,
                "font": display_mgr.price_font_name,
                "nvm_writes": store.nvm_writes_this_boot,
                "nvm_pending": store.is_pending_save(),
                "reset_reason": str(microcontroller.cpu.reset_reason).split(".")[-1],
            },
        }

    def _register_routes(self):
        server = self.server

        @server.route("/", GET)
        def index(request: Request):
            return FileResponse(
                request,
                "web_ui.html",
                root_path="/",
                content_type="text/html; charset=utf-8",
            )

        @server.route("/manifest.json", GET)
        def manifest(request: Request):
            return JSONResponse(
                request,
                {
                    "name": "Ticker Tape",
                    "short_name": "Ticker",
                    "start_url": "/",
                    "display": "standalone",
                    "background_color": "#090b10",
                    "theme_color": "#090b10",
                },
            )

        @server.route("/api/state", GET)
        def api_state(request: Request):
            return JSONResponse(request, self._build_state_payload())

        @server.route("/api/power", POST)
        def api_power(request: Request):
            body = _parse_json_body(request)
            if "on" not in body:
                return JSONResponse(
                    request, {"ok": False, "error": "Missing 'on'"}, status=BAD_REQUEST_400
                )
            power_on = bool(body["on"])
            self.ctx["display"].set_power(power_on)
            self.ctx["store"].set_runtime("power", power_on)
            return JSONResponse(request, self._build_state_payload())

        @server.route("/api/brightness", POST)
        def api_brightness(request: Request):
            body = _parse_json_body(request)
            try:
                level = int(body["value"])
            except (KeyError, TypeError, ValueError):
                return JSONResponse(
                    request,
                    {"ok": False, "error": "Invalid brightness"},
                    status=BAD_REQUEST_400,
                )
            level = max(10, min(100, level))
            self.ctx["display"].set_brightness(level)
            self.ctx["screens"].apply_brightness()
            self.ctx["store"].set_runtime("brightness", level)
            return JSONResponse(request, self._build_state_payload())

        @server.route("/api/screen", POST)
        def api_screen(request: Request):
            body = _parse_json_body(request)
            now = time.monotonic()
            screen_id = body.get("screen")
            if not (isinstance(screen_id, str) and self.ctx["screens"].has_screen(screen_id)):
                return JSONResponse(
                    request,
                    {"ok": False, "error": "Invalid screen id"},
                    status=BAD_REQUEST_400,
                )
            # Switching screens from Dashboard is RAM-only (zero flash writes)
            self.ctx["screens"].switch_to(screen_id, self.ctx, now)
            self.ctx["store"].set_runtime("active_screen", screen_id)
            return JSONResponse(request, self._build_state_payload())

        @server.route("/api/action", POST)
        def api_action(request: Request):
            body = _parse_json_body(request)
            action = str(body.get("action") or "")
            if not action:
                return JSONResponse(
                    request, {"ok": False, "error": "Missing action"}, status=BAD_REQUEST_400
                )
            res = self.ctx["screens"].handle_action(action, body, self.ctx, time.monotonic())
            payload = self._build_state_payload()
            payload["action_result"] = res
            return JSONResponse(request, payload)

        @server.route("/api/sync", POST)
        def api_sync(request: Request):
            ok = self.ctx["net"].sync_watchlist(force=True)
            now = time.monotonic()
            # Refresh displayed quote immediately if on market screen
            if self.ctx["screens"].active and self.ctx["screens"].active.screen_id == "market":
                self.ctx["screens"].handle_action("refresh", {}, self.ctx, now)
            payload = self._build_state_payload()
            payload["sync_triggered_ok"] = ok
            return JSONResponse(request, payload)

        @server.route("/api/settings", POST)
        def api_settings(request: Request):
            body = _parse_json_body(request)
            store = self.ctx["store"]
            wx = self.ctx.get("weather")
            changes = {}

            if "startup_brightness" in body:
                changes["startup_brightness"] = body["startup_brightness"]
            if "startup_screen" in body:
                sid = str(body["startup_screen"] or "")
                if self.ctx["screens"].has_screen(sid):
                    changes["startup_screen"] = sid
            if "tz_offset_minutes" in body:
                changes["tz_offset_minutes"] = body["tz_offset_minutes"]

            city_changed = False
            if "city" in body and wx is not None:
                city_query = str(body["city"] or "").strip()
                if not city_query:
                    return JSONResponse(
                        request,
                        {"ok": False, "error": "City cannot be empty"},
                        status=BAD_REQUEST_400,
                    )
                geo = wx.geocode_city(city_query)
                if not geo.get("ok"):
                    return JSONResponse(
                        request,
                        {"ok": False, "error": geo.get("error", "City lookup failed")},
                        status=BAD_REQUEST_400,
                    )
                changes["city"] = geo["city"]
                changes["lat"] = geo["lat"]
                changes["lon"] = geo["lon"]
                city_changed = True

            if not changes:
                return JSONResponse(
                    request,
                    {"ok": False, "error": "No valid settings provided"},
                    status=BAD_REQUEST_400,
                )

            changed = store.update(changes, persist=True)
            saved = store.flush() if changed else False

            if city_changed and wx is not None:
                wx.set_location(changes["city"], changes["lat"], changes["lon"])
                wx.fetch_weather(force=True)
                if (
                    self.ctx["screens"].active
                    and self.ctx["screens"].active.screen_id == "weather"
                ):
                    self.ctx["screens"].active.enter(self.ctx, time.monotonic())

            payload = self._build_state_payload()
            payload["settings_saved"] = saved
            return JSONResponse(request, payload)

        @server.route("/api/reboot", POST)
        def api_reboot(request: Request):
            # Flush any pending debounced NVM save cleanly before reset
            self.ctx["store"].flush()
            self.reboot_at = time.monotonic() + 0.4
            return JSONResponse(request, {"ok": True, "rebooting": True})

    def poll(self):
        if self.server is None:
            return
        try:
            self.server.poll()
        except OSError as e:
            # Clients frequently close sockets abruptly on mobile; ignore safely.
            print("HTTP poll socket error:", e)
        except Exception as e:
            print("HTTP poll error:", e)
