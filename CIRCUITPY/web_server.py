"""Lightweight local Web Portal (mDNS + adafruit_httpserver JSON API).

Serves the Ticker Tape mobile/desktop UI directly from MatrixPortal S3 while
coexisting cleanly with CircuitPython Web Workflow (auto-selects port 8080
when Web Workflow uses port 80).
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

from config_store import sanitize_rule

try:
    import mdns
except ImportError:
    mdns = None


DEFAULT_HOSTNAME = "tickertape"

STARTER_ROUTINES = [
    {"id": 1, "t": "07:30", "d": "daily",    "p": "on",  "s": "weather", "b": 60,   "en": True},
    {"id": 2, "t": "09:15", "d": "weekdays", "p": "on",  "s": "market",  "b": 80,   "en": True},
    {"id": 3, "t": "16:00", "d": "weekdays", "p": "on",  "s": "auto",    "b": 55,   "en": True},
    {"id": 4, "t": "23:00", "d": "daily",    "p": "off", "s": "",        "b": None, "en": True},
]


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
            desired_port = 8080 if wf_port == 80 else 80

        # root_path=None disables wildcard file serving so settings.toml is never exposed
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
        sched = self.ctx.get("scheduler")

        return {
            "ok": True,
            "hostname": self._display_host(),
            "port": self.port,
            "power": display_mgr.power_on,
            "brightness": display_mgr.brightness,
            "startup_brightness": store.get("startup_brightness", 75),
            "startup_screen": store.get("startup_screen", "market"),
            "startup_mode": store.get("startup_mode", "manual"),
            "mode": screen_mgr.mode,
            "active_screen": screen_mgr.active.screen_id if screen_mgr.active else "",
            "screens": screen_mgr.list_screens(),
            "playlist": screen_mgr.get_playlist(),
            "auto_info": screen_mgr.get_auto_info(now),
            "now_showing": screen_mgr.get_status(self.ctx),
            "schedules": {
                "enabled": store.get("schedules_enabled", True),
                "rules": store.get("rules", []),
                "next": sched.get_next_summary(self.ctx) if sched else {"paused": False, "rule": None},
                "time_synced": wx.time_synced if wx else False,
                "time_hm": wx.get_time_hm() if wx else "--:--",
            },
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
                headers={"Cache-Control": "no-store"},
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
            screen_mgr = self.ctx["screens"]
            store = self.ctx["store"]

            mode = body.get("mode")
            screen_id = body.get("screen")

            # RAM-only live mode/screen switches (zero flash writes)
            if mode == "auto":
                screen_mgr.set_mode("auto", self.ctx, now)
                store.set_runtime("mode", "auto")
                return JSONResponse(request, self._build_state_payload())

            if isinstance(screen_id, str) and screen_mgr.has_screen(screen_id):
                screen_mgr.set_mode("manual")
                screen_mgr.switch_to(screen_id, self.ctx, now)
                store.set_runtime("mode", "manual")
                store.set_runtime("active_screen", screen_id)
                return JSONResponse(request, self._build_state_payload())

            return JSONResponse(
                request,
                {"ok": False, "error": "Invalid screen or mode"},
                status=BAD_REQUEST_400,
            )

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
            screen_mgr = self.ctx["screens"]
            changes = {}

            if "startup_brightness" in body:
                changes["startup_brightness"] = body["startup_brightness"]
            if "startup_mode" in body and body["startup_mode"] in ("manual", "auto"):
                changes["startup_mode"] = body["startup_mode"]
            if "startup_screen" in body:
                sid = str(body["startup_screen"] or "")
                if screen_mgr.has_screen(sid):
                    changes["startup_screen"] = sid
            if "playlist" in body and isinstance(body["playlist"], dict):
                changes["playlist"] = body["playlist"]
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

            if "playlist" in changes:
                screen_mgr.set_playlist(store.get("playlist"))
                if screen_mgr.mode == "auto":
                    screen_mgr.set_mode("auto", self.ctx, time.monotonic())

            if city_changed and wx is not None:
                wx.set_location(changes["city"], changes["lat"], changes["lon"])
                wx.fetch_weather(force=True)
                if screen_mgr.active and screen_mgr.active.screen_id == "weather":
                    screen_mgr.active.enter(self.ctx, time.monotonic())

            payload = self._build_state_payload()
            payload["settings_saved"] = saved
            return JSONResponse(request, payload)

        @server.route("/api/schedules", POST)
        def api_schedules(request: Request):
            body = _parse_json_body(request)
            store = self.ctx["store"]
            action = str(body.get("action") or "")
            rules = [dict(r) for r in store.get("rules", [])]

            if action == "master":
                enabled = bool(body.get("enabled", True))
                changed = store.update({"schedules_enabled": enabled}, persist=True)
                if changed:
                    store.flush()
                return JSONResponse(request, self._build_state_payload())

            if action == "add":
                if len(rules) >= 10:
                    return JSONResponse(
                        request,
                        {"ok": False, "error": "Maximum 10 routines supported"},
                        status=BAD_REQUEST_400,
                    )
                next_id = max([r.get("id", 0) for r in rules] + [0]) + 1
                new_rule = sanitize_rule(body.get("rule"), fallback_id=next_id)
                if new_rule is None:
                    return JSONResponse(
                        request,
                        {"ok": False, "error": "Invalid routine format"},
                        status=BAD_REQUEST_400,
                    )
                new_rule["id"] = next_id
                rules.append(new_rule)
                if store.update({"rules": rules}, persist=True):
                    store.flush()
                return JSONResponse(request, self._build_state_payload())

            if action == "toggle":
                try:
                    tid = int(body.get("id"))
                except (TypeError, ValueError):
                    return JSONResponse(
                        request, {"ok": False, "error": "Invalid id"}, status=BAD_REQUEST_400
                    )
                found = False
                for r in rules:
                    if r.get("id") == tid:
                        r["en"] = not bool(r.get("en", True))
                        found = True
                        break
                if not found:
                    return JSONResponse(
                        request, {"ok": False, "error": "Routine not found"}, status=BAD_REQUEST_400
                    )
                if store.update({"rules": rules}, persist=True):
                    store.flush()
                return JSONResponse(request, self._build_state_payload())

            if action == "delete":
                try:
                    tid = int(body.get("id"))
                except (TypeError, ValueError):
                    return JSONResponse(
                        request, {"ok": False, "error": "Invalid id"}, status=BAD_REQUEST_400
                    )
                new_rules = [r for r in rules if r.get("id") != tid]
                if len(new_rules) == len(rules):
                    return JSONResponse(
                        request, {"ok": False, "error": "Routine not found"}, status=BAD_REQUEST_400
                    )
                if store.update({"rules": new_rules}, persist=True):
                    store.flush()
                return JSONResponse(request, self._build_state_payload())

            if action == "presets":
                if store.update({"rules": STARTER_ROUTINES, "schedules_enabled": True}, persist=True):
                    store.flush()
                return JSONResponse(request, self._build_state_payload())

            return JSONResponse(
                request,
                {"ok": False, "error": f"Unknown schedule action: {action}"},
                status=BAD_REQUEST_400,
            )

        @server.route("/api/reboot", POST)
        def api_reboot(request: Request):
            self.ctx["store"].flush()
            self.reboot_at = time.monotonic() + 0.4
            return JSONResponse(request, {"ok": True, "rebooting": True})

    def poll(self):
        if self.server is None:
            return
        try:
            self.server.poll()
        except OSError as e:
            print("HTTP poll socket error:", e)
        except Exception as e:
            print("HTTP poll error:", e)
