"""Modular screen framework & registry for Ticker Tape.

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
        self.auto_dwell_seconds = 20
        self._last_auto_switch = 0.0

    def register(self, screen: BaseScreen):
        self._screens[screen.screen_id] = screen
        if screen.screen_id not in self._order:
            self._order.append(screen.screen_id)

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

    def set_mode(self, mode: str, dwell_seconds: int = None):
        if mode in ("manual", "auto"):
            self.mode = mode
        if dwell_seconds is not None:
            self.auto_dwell_seconds = max(5, int(dwell_seconds))

    def apply_brightness(self):
        if self.active is not None:
            self.active.apply_brightness(self.display_mgr)

    def tick(self, now: float, ctx):
        if not self.display_mgr.power_on or self.active is None:
            return

        if self.mode == "auto" and len(self._order) > 1:
            if (now - self._last_auto_switch) >= self.auto_dwell_seconds:
                cur_idx = self._order.index(self.active.screen_id)
                nxt_id = self._order[(cur_idx + 1) % len(self._order)]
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
