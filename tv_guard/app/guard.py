"""TV Guard core logic: quota counting, sleep window, PIN, sessions.

Pure logic only (no I/O) so it can be unit tested without Home Assistant.
All datetimes passed in must be timezone-aware (Asia/Saigon in production).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from datetime import date, datetime, timedelta

VERSION = "0.1.3"

DEFAULT_SETTINGS = {
    "enabled": True,
    "weekday_limit_minutes": 60,
    "weekend_limit_minutes": 120,
    "sleep_start": "21:00",
    "sleep_end": "07:00",
    "sleep_enabled": True,
    # Foreground app_ids that never count and never get locked away from.
    # The lock page lives in the browser, so the browser must be excluded
    # or the watchdog would fight itself.
    "excluded_apps": ["com.webos.app.browser"],
    # Sources (HDMI inputs etc.) that never count, e.g. ["HDMI 2"].
    "excluded_sources": [],
}

TV_OFF_STATES = {"off", "unavailable", "unknown", "standby", ""}

# The lock page lives in the webOS browser; it is the one foreground app
# that never counts as escaping the lock.
LOCK_BROWSER_APP = "com.webos.app.browser"


def resolve_host_port(option_port, supervisor_payload, container_port=8765):
    """Host port the TV must use to reach the lock page.

    The container/ingress port is fixed, but the user may remap the host
    port in HA when it clashes (e.g. 8765 -> 8766). Priority: explicit
    tv_port option (>0) > Supervisor /addons/self/info network mapping
    for "<container_port>/tcp" > container port fallback.
    Returns (port, source) where source is option|supervisor|fallback.
    """
    try:
        option_port = int(option_port or 0)
    except (TypeError, ValueError):
        option_port = 0
    if 0 < option_port <= 65535:
        return option_port, "option"
    data = supervisor_payload if isinstance(supervisor_payload, dict) else {}
    if isinstance(data.get("data"), dict):
        data = data["data"]
    network = data.get("network") if isinstance(data, dict) else None
    if isinstance(network, dict):
        mapped = network.get(f"{container_port}/tcp")
        try:
            mapped = int(mapped)
        except (TypeError, ValueError):
            mapped = 0
        if 0 < mapped <= 65535:
            return mapped, "supervisor"
    return container_port, "fallback"


def default_state(today: date) -> dict:
    return {
        "date": today.isoformat(),
        "used_seconds": 0.0,
        "bonus_minutes": 0,
        "parent_until": 0.0,  # epoch seconds
        "locked": False,
        "lock_reason": "",
        "warned_10": False,
        "warned_2": False,
        "current_app": "",
        "current_source": "",
        "pin": None,  # {"salt": hex, "hash": hex} or None when unset
        "pin_failed_attempts": 0,
        "pin_locked_until": 0.0,
    }


def is_weekend(day: date) -> bool:
    return day.weekday() >= 5  # Sat=5, Sun=6


def limit_minutes(settings: dict, day: date) -> int:
    if is_weekend(day):
        return int(settings["weekend_limit_minutes"])
    return int(settings["weekday_limit_minutes"])


def remaining_minutes(settings: dict, state: dict, day: date) -> float:
    total = limit_minutes(settings, day) + int(state.get("bonus_minutes", 0))
    return total - float(state.get("used_seconds", 0.0)) / 60.0


def _parse_hhmm(value: str) -> int:
    hh, mm = value.split(":")
    return int(hh) * 60 + int(mm)


def in_sleep_window(now: datetime, start: str, end: str) -> bool:
    """True when local time is inside [start, end); window may cross midnight."""
    cur = now.hour * 60 + now.minute
    s, e = _parse_hhmm(start), _parse_hhmm(end)
    if s == e:
        return False
    if s < e:
        return s <= cur < e
    return cur >= s or cur < e


def parent_active(state: dict, now_epoch: float) -> bool:
    return float(state.get("parent_until", 0.0)) > now_epoch


def is_counted(settings: dict, tv_state: str, app_id: str, source: str) -> bool:
    if (tv_state or "").lower() in TV_OFF_STATES:
        return False
    if app_id and app_id in settings.get("excluded_apps", []):
        return False
    if source and source in settings.get("excluded_sources", []):
        return False
    return True


def rollover(state: dict, today: date) -> bool:
    """Reset daily counters when the local date changes. Returns True if reset."""
    if state.get("date") == today.isoformat():
        return False
    state["date"] = today.isoformat()
    state["used_seconds"] = 0.0
    state["bonus_minutes"] = 0
    state["warned_10"] = False
    state["warned_2"] = False
    if state.get("lock_reason") == "quota":
        state["locked"] = False
        state["lock_reason"] = ""
    return True


def tick(settings: dict, state: dict, now: datetime, tv_state: str,
         app_id: str, source: str, elapsed_seconds: float) -> list:
    """Advance the guard by one poll interval.

    Mutates state; returns a list of action strings for the engine to perform:
    "warn10", "warn2", "lock" (newly locked), "enforce_lock" (still locked and the child escaped the lock page), "unlock".
    """
    actions = []
    rollover(state, now.date())
    state["current_app"] = app_id or ""
    state["current_source"] = source or ""
    now_epoch = now.timestamp()
    tv_on = (tv_state or "").lower() not in TV_OFF_STATES

    if not settings.get("enabled", True) or parent_active(state, now_epoch):
        if state.get("locked"):
            state["locked"] = False
            state["lock_reason"] = ""
            actions.append("unlock")
        return actions

    counted = is_counted(settings, tv_state, app_id, source)
    # Count even while locked: if the child escapes the lock page and keeps
    # watching, that time still burns quota (the lock page itself is the
    # excluded browser, so sitting on it counts nothing).
    if counted:
        state["used_seconds"] = float(state.get("used_seconds", 0.0)) + max(0.0, elapsed_seconds)

    remaining = remaining_minutes(settings, state, now.date())
    sleeping = bool(settings.get("sleep_enabled", True)) and in_sleep_window(
        now, settings["sleep_start"], settings["sleep_end"])

    if tv_on and counted:
        if not state.get("warned_10") and 2 < remaining <= 10:
            state["warned_10"] = True
            actions.append("warn10")
        if not state.get("warned_2") and 0 < remaining <= 2:
            state["warned_2"] = True
            actions.append("warn2")

    was_locked = bool(state.get("locked"))
    should_lock = sleeping or remaining <= 0
    if should_lock and tv_on and not was_locked:
        state["locked"] = True
        state["lock_reason"] = "sleep" if sleeping else "quota"
        actions.append("lock")
    elif was_locked and state.get("lock_reason") in ("sleep", "quota") \
            and not should_lock:
        state["locked"] = False
        state["lock_reason"] = ""
        actions.append("unlock")

    # Watchdog: enforce EVERY lock state, not just quota/sleep. A manual
    # lock with quota remaining must still pull the child back.
    # - quota/sleep: respect excluded apps/sources (parent-approved apps).
    # - manual: a direct parent order, pull back from anything except the
    #   lock-page browser itself.
    if was_locked and state.get("locked") and tv_on:
        if state.get("lock_reason") == "manual":
            escaped = app_id != LOCK_BROWSER_APP and bool(app_id or source)
        else:
            escaped = counted
        if escaped:
            actions.append("enforce_lock")
    return actions


def add_bonus(state: dict, minutes: int) -> None:
    state["bonus_minutes"] = int(state.get("bonus_minutes", 0)) + int(minutes)
    state["warned_10"] = False
    state["warned_2"] = False
    if state.get("lock_reason") == "quota":
        state["locked"] = False
        state["lock_reason"] = ""


def start_parent_mode(state: dict, now_epoch: float, hours: float = 2.0) -> None:
    state["parent_until"] = now_epoch + hours * 3600
    state["locked"] = False
    state["lock_reason"] = ""


def stop_parent_mode(state: dict) -> None:
    state["parent_until"] = 0.0


def manual_lock(state: dict) -> None:
    state["locked"] = True
    state["lock_reason"] = "manual"


def manual_unlock(state: dict) -> None:
    state["locked"] = False
    state["lock_reason"] = ""
    state["warned_10"] = False
    state["warned_2"] = False


# ---------------------------------------------------------------- PIN / auth

PIN_MAX_ATTEMPTS = 3
PIN_LOCKOUT_SECONDS = 300
SESSION_IDLE_SECONDS = 600


def hash_pin(pin: str, salt_hex: str | None = None) -> dict:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, 200_000)
    return {"salt": salt.hex(), "hash": digest.hex()}


def verify_pin(pin: str, stored: dict | None) -> bool:
    if not stored:
        return False
    candidate = hash_pin(pin, stored["salt"])
    return hmac.compare_digest(candidate["hash"], stored["hash"])


def check_pin(state: dict, pin: str, now_epoch: float) -> str:
    """Returns "ok", "wrong", "locked_out" or "not_set". Mutates attempt counters."""
    if not state.get("pin"):
        return "not_set"
    if float(state.get("pin_locked_until", 0.0)) > now_epoch:
        return "locked_out"
    if verify_pin(pin, state["pin"]):
        state["pin_failed_attempts"] = 0
        return "ok"
    state["pin_failed_attempts"] = int(state.get("pin_failed_attempts", 0)) + 1
    if state["pin_failed_attempts"] >= PIN_MAX_ATTEMPTS:
        state["pin_failed_attempts"] = 0
        state["pin_locked_until"] = now_epoch + PIN_LOCKOUT_SECONDS
        return "locked_out"
    return "wrong"


class Sessions:
    """In-memory session tokens with idle expiry (not persisted)."""

    def __init__(self, idle_seconds: int = SESSION_IDLE_SECONDS):
        self.idle_seconds = idle_seconds
        self._tokens: dict[str, float] = {}

    def create(self, now_epoch: float | None = None) -> str:
        now_epoch = time.time() if now_epoch is None else now_epoch
        token = secrets.token_urlsafe(32)
        self._tokens[token] = now_epoch
        return token

    def valid(self, token: str | None, now_epoch: float | None = None,
              touch: bool = True) -> bool:
        if not token or token not in self._tokens:
            return False
        now_epoch = time.time() if now_epoch is None else now_epoch
        if now_epoch - self._tokens[token] > self.idle_seconds:
            del self._tokens[token]
            return False
        if touch:
            self._tokens[token] = now_epoch
        return True

    def revoke(self, token: str | None) -> None:
        self._tokens.pop(token or "", None)
