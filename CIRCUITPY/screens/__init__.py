"""Modular screen framework, registry & per-app Auto Rotate playlist manager.

To add a new screen in the future:
  1. Create a file in screens/<name>.py subclassing BaseScreen.
  2. Register an instance in code.py via screen_mgr.register(MyScreen(...)).
The Web App automatically discovers registered screens via /api/state.
"""


class BaseScreen:
    screen_id = "base"
    label = "Base"

    def __init__(self):
        self.group = None

    def enter(self, ctx, now: float):
        """Called when this screen becomes active."""
        pass

    def exit(self, ctx):
        """Called when switching away from this screen."""
        pass

    def tick(self, now: float, ctx):
        """Called frequently from the non-blocking main loop."""
        pass

    def apply_brightness(self, display_mgr):
        """Re-apply software RGB dimming to all visual elements."""
        pass

    def on_action(self, action: str, payload: dict, ctx, now: float) -> dict:
        """Handle screen-specific actions triggered from the Web App."""
        return {"ok": False, "error": "Unsupported action"}

    def get_status(self, ctx) -> dict:
        """Return live state for the Web App 'Now Showing' card."""
        return {"screen": self.screen_id, "label": self.label}


class ScreenManager:
    def __init__(self, display_mgr):
        self.display_mgr = display_mgr
        self._screens = {}
        self._order = []
        self.active = None
        self.mode = "manual"  # "manual" or "auto"
        self.playlist = {}    # screen_id -> {"on": bool, "dwell": int}
        self._last_auto_switch = 0.0

    def register(self, screen: BaseScreen, default_dwell: int = 30):
        self._screens[screen.screen_id] = screen
        if screen.screen_id not in self._order:
            self._order.append(screen.screen_id)
        if screen.screen_id not in self.playlist:
            self.playlist[screen.screen_id] = {"on": True, "dwell": default_dwell}

    def set_playlist(self, playlist_cfg: dict):
        if not isinstance(playlist_cfg, dict):
            return
        for sid in self._order:
            if sid in playlist_cfg and isinstance(playlist_cfg[sid], dict):
                entry = playlist_cfg[sid]
                self.playlist[sid] = {
                    "on": bool(entry.get("on", True)),
                    "dwell": max(10, min(600, int(entry.get("dwell", 30)))),
                }

    def get_playlist(self) -> dict:
        return {
            sid: dict(self.playlist.get(sid, {"on": True, "dwell": 30}))
            for sid in self._order
        }

    def _enabled_order(self) -> list:
        enabled = [
            sid for sid in self._order if self.playlist.get(sid, {}).get("on", True)
        ]
        return enabled if enabled else list(self._order)

    def _dwell_for(self, screen_id: str) -> int:
        return max(10, int(self.playlist.get(screen_id, {}).get("dwell", 30)))

    def list_screens(self) -> list:
        return [
            {"id": sid, "label": self._screens[sid].label}
            for sid in self._order
        ]

    def has_screen(self, screen_id: str) -> bool:
        return screen_id in self._screens

    def switch_to(self, screen_id: str, ctx, now: float) -> bool:
        if screen_id not in self._screens:
            if not self._order:
                return False
            screen_id = self._order[0]

        next_screen = self._screens[screen_id]
        if self.active is next_screen:
            next_screen.apply_brightness(self.display_mgr)
            if next_screen.group is not None:
                self.display_mgr.show_group(next_screen.group)
            return True

        if self.active is not None:
            self.active.exit(ctx)

        self.active = next_screen
        self.active.apply_brightness(self.display_mgr)
        self.active.enter(ctx, now)
        if self.active.group is not None:
            self.display_mgr.show_group(self.active.group)
        self._last_auto_switch = now
        return True

    def set_mode(self, mode: str, ctx=None, now: float = None):
        if mode not in ("manual", "auto"):
            return
        prev = self.mode
        self.mode = mode
        if mode == "auto" and now is not None:
            enabled = self._enabled_order()
            if enabled and (self.active is None or self.active.screen_id not in enabled):
                if ctx is not None:
                    self.switch_to(enabled[0], ctx, now)
            elif prev != "auto":
                self._last_auto_switch = now

    def apply_brightness(self):
        if self.active is not None:
            self.active.apply_brightness(self.display_mgr)

    def _next_enabled_screen_id(self):
        enabled = self._enabled_order()
        if len(enabled) <= 1 or self.active is None:
            return None
        if self.active.screen_id in enabled:
            idx = enabled.index(self.active.screen_id)
            return enabled[(idx + 1) % len(enabled)]
        return enabled[0]

    def get_auto_info(self, now: float) -> dict:
        if self.mode != "auto" or self.active is None:
            return {"active": False}
        dwell = self._dwell_for(self.active.screen_id)
        nxt_id = self._next_enabled_screen_id()
        elapsed = max(0.0, now - self._last_auto_switch)
        left = max(0, int(dwell - elapsed))
        pinned = bool(getattr(self.active, "pinned", False))
        return {
            "active": True,
            "pinned": pinned,
            "dwell": dwell,
            "seconds_left": left,
            "next_screen": nxt_id or "",
            "next_label": self._screens[nxt_id].label if nxt_id else "",
        }

    def tick(self, now: float, ctx):
        if not self.display_mgr.power_on or self.active is None:
            return

        if self.mode == "auto":
            pinned = bool(getattr(self.active, "pinned", False))
            if pinned:
                # Hold current screen cleanly while pinned; resume countdown when unpinned
                self._last_auto_switch = now
            else:
                enabled = self._enabled_order()
                if len(enabled) > 1:
                    dwell = self._dwell_for(self.active.screen_id)
                    if (now - self._last_auto_switch) >= dwell:
                        nxt_id = self._next_enabled_screen_id()
                        if nxt_id:
                            self.switch_to(nxt_id, ctx, now)
                            return

        self.active.tick(now, ctx)

    def handle_action(self, action: str, payload: dict, ctx, now: float) -> dict:
        if self.active is None:
            return {"ok": False, "error": "No active screen"}
        return self.active.on_action(action, payload, ctx, now)

    def get_status(self, ctx) -> dict:
        if self.active is None:
            return {}
        return self.active.get_status(ctx)
