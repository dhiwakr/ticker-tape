"""Daily Routines (ScheduleEngine) with smart manual override & power-cut catch-up.

All scheduled state transitions (ON/OFF, brightness, screen/Auto switch) operate
strictly in RAM (zero flash writes). Manual changes from the Web App hold until
the next scheduled routine fires. On boot after a power cut (once NTP syncs),
the most recent applicable routine is replayed so the panel wakes in the right
state (e.g. stays OFF if power returns at 1 AM after a 23:00 sleep rule).
"""

import time


def rule_matches_wday(days: str, tm_wday: int) -> bool:
    if days == "weekdays":
        return 0 <= tm_wday <= 4
    if days == "weekends":
        return tm_wday in (5, 6)
    return True


def rule_minutes(rule: dict) -> int:
    t_str = rule.get("t") or "00:00"
    return int(t_str[:2]) * 60 + int(t_str[3:])


def find_latest_active_rule(rules: list, tm_wday: int, cur_minute: int):
    """Find the most recent enabled rule that should currently be in effect."""
    enabled = [r for r in (rules or []) if r.get("en", True)]
    if not enabled:
        return None

    # 1. Check earlier today (including current minute)
    today_matches = [
        r for r in enabled
        if rule_matches_wday(r.get("d", "daily"), tm_wday) and rule_minutes(r) <= cur_minute
    ]
    if today_matches:
        return max(today_matches, key=rule_minutes)

    # 2. Walk backwards up to 7 days (handles e.g. 01:00 AM power-cut after 23:00 OFF)
    for delta in range(1, 8):
        prev_wday = (tm_wday - delta) % 7
        prev_matches = [
            r for r in enabled
            if rule_matches_wday(r.get("d", "daily"), prev_wday)
        ]
        if prev_matches:
            return max(prev_matches, key=rule_minutes)

    return None


def find_next_rule(rules: list, tm_wday: int, cur_minute: int):
    """Find the next upcoming enabled routine; returns (rule, days_ahead) or (None, None)."""
    enabled = [r for r in (rules or []) if r.get("en", True)]
    if not enabled:
        return None, None

    for delta in range(0, 8):
        cand_wday = (tm_wday + delta) % 7
        matches = [
            r for r in enabled
            if rule_matches_wday(r.get("d", "daily"), cand_wday)
            and (delta > 0 or rule_minutes(r) > cur_minute)
        ]
        if matches:
            return min(matches, key=rule_minutes), delta

    return None, None


class ScheduleEngine:
    def __init__(self):
        self._last_eval_key = None
        self._boot_catchup_done = False
        self.last_fired_rule_id = None

    def apply_rule(self, rule: dict, ctx: dict, now: float):
        """Apply a routine strictly in RAM (zero NVM writes)."""
        display_mgr = ctx["display"]
        screen_mgr = ctx["screens"]
        store = ctx["store"]

        if rule.get("p") == "off":
            display_mgr.set_power(False)
            store.set_runtime("power", False)
            print(f"Schedule fired [{rule['t']}]: Display OFF")
        else:
            bright = rule.get("b")
            if bright is not None:
                display_mgr.set_brightness(bright)
                store.set_runtime("brightness", bright)
                screen_mgr.apply_brightness()

            scr = rule.get("s") or ""
            if scr == "auto":
                screen_mgr.set_mode("auto", ctx, now)
                store.set_runtime("mode", "auto")
            elif scr and screen_mgr.has_screen(scr):
                screen_mgr.set_mode("manual")
                screen_mgr.switch_to(scr, ctx, now)
                store.set_runtime("mode", "manual")
                store.set_runtime("active_screen", scr)

            display_mgr.set_power(True)
            store.set_runtime("power", True)
            print(f"Schedule fired [{rule['t']}]: ON screen={scr or 'keep'} bright={bright}")

        self.last_fired_rule_id = rule.get("id")

    def apply_boot_catchup(self, ctx: dict, now: float) -> bool:
        """Replay the most recent active routine once NTP time is available."""
        if self._boot_catchup_done:
            return False
        wx = ctx.get("weather")
        if wx is None or not wx.time_synced:
            return False

        self._boot_catchup_done = True
        store = ctx["store"]
        lt = time.localtime()
        self._last_eval_key = (lt.tm_yday, lt.tm_hour, lt.tm_min)

        if not store.get("schedules_enabled", True):
            return False

        rules = store.get("rules", [])
        latest = find_latest_active_rule(rules, lt.tm_wday, lt.tm_hour * 60 + lt.tm_min)
        if latest is not None:
            print(f"Boot schedule catch-up applying rule {latest['t']} ({latest['p']})")
            self.apply_rule(latest, ctx, now)
            return True
        return False

    def tick(self, now: float, ctx: dict):
        """Evaluate schedules once per local minute transition."""
        wx = ctx.get("weather")
        if wx is None or not wx.time_synced:
            return

        if not self._boot_catchup_done:
            self.apply_boot_catchup(ctx, now)
            return

        lt = time.localtime()
        key = (lt.tm_yday, lt.tm_hour, lt.tm_min)
        if key == self._last_eval_key:
            return
        self._last_eval_key = key

        store = ctx["store"]
        if not store.get("schedules_enabled", True):
            return

        cur_min = lt.tm_hour * 60 + lt.tm_min
        for rule in store.get("rules", []):
            if not rule.get("en", True):
                continue
            if rule_minutes(rule) == cur_min and rule_matches_wday(rule.get("d", "daily"), lt.tm_wday):
                self.apply_rule(rule, ctx, now)

    def get_next_summary(self, ctx: dict):
        store = ctx["store"]
        wx = ctx.get("weather")
        if not store.get("schedules_enabled", True):
            return {"paused": True, "rule": None, "days_ahead": None}
        if wx is None or not wx.time_synced:
            return {"paused": False, "rule": None, "days_ahead": None}
        lt = time.localtime()
        nxt, delta = find_next_rule(
            store.get("rules", []), lt.tm_wday, lt.tm_hour * 60 + lt.tm_min
        )
        return {"paused": False, "rule": nxt, "days_ahead": delta}
