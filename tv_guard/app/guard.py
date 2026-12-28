"""TV Guard core logic: quota counting, sleep window, PIN, sessions.

Pure logic only (no I/O) so it can be unit tested without Home Assistant.
All datetimes passed in must be timezone-aware (Asia/Saigon in production).
"""
from __future__ import annotations

import binascii
import hashlib
import hmac
import secrets
import textwrap
import time
from datetime import date, datetime, timedelta
from xml.sax.saxutils import escape as xml_escape

VERSION = "0.7.2"

DEFAULT_SETTINGS = {
    "enabled": True,
    "weekday_limit_minutes": 60,
    "weekend_limit_minutes": 120,
    # Per-session (one continuous viewing) limit; 0 = disabled, so
    # existing installs keep the old daily-only behaviour until set.
    "session_limit_weekday": 0,
    "session_limit_weekend": 0,
    # Minutes with no counted app in the foreground before a viewing
    # session is considered over and the next one starts fresh. Short
    # breaks (app switch, ads, settings) keep the session running;
    # turning the TV off and straight back on does NOT reset it.
    "session_gap_minutes": 5,
    # Bonus amounts offered as buttons in the panel / TV page.
    "bonus_options": [10, 15, 20, 30, 45],
    "sleep_start": "21:00",
    "sleep_end": "07:00",
    "sleep_enabled": True,
    # Foreground app_ids that never count, never trigger a quota/session
    # lock, and never get pulled back from (sleep/manual locks aside).
    # The lock page lives in the browser, so the browser must be excluded
    # or the watchdog would fight itself.
    "excluded_apps": ["com.webos.app.browser"],
    # Sources (HDMI inputs etc.) that never count, e.g. ["HDMI 2"].
    "excluded_sources": [],
    # Which apps count toward the limits:
    #  "all"      = every foreground app except the exclusions (default,
    #               behaviour of older versions);
    #  "selected" = only counted_apps / counted_sources count and can
    #               trigger a quota/session lock; everything else is
    #               free viewing even after the limits run out.
    "count_mode": "all",
    "counted_apps": [],
    "counted_sources": [],
    # Custom message drawn into the lock-screen image. Empty = default
    # message per lock reason (quota / sleep / manual).
    "lock_message": "",
}

LOCK_MESSAGES = {
    "quota": "Đã hết giờ xem TV hôm nay rồi con!",
    "sleep": "Đến giờ đi ngủ rồi con!",
    "manual": "Bố mẹ đã khóa TV rồi con!",
    "session": "Hết giờ xem lần này rồi con, nghỉ một lúc nhé!",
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
        "session_used_seconds": 0.0,
        # Epoch of the last counted tick; the session resets once no
        # counted app has been in the foreground for session_gap_minutes.
        "session_last_counted_epoch": 0.0,
        "bonus_minutes": 0,
        "parent_until": 0.0,  # epoch seconds
        "locked": False,
        "lock_reason": "",
        "warned_10": False,
        "warned_2": False,
        "current_app": "",
        "current_source": "",
        # Last counted foreground app/source before the lock page took
        # over, so bonus/parent/unlock can send the TV back there.
        "last_app": "",
        "last_source": "",
        # Foreground apps/sources seen on the TV (app_id -> {source,
        # last_seen}), so settings can offer them as checkboxes for
        # count_mode="selected". Capped, oldest pruned.
        "seen_apps": {},
        "pin": None,  # {"salt": hex, "hash": hex} or None when unset
        "pin_failed_attempts": 0,
        "pin_locked_until": 0.0,
        # SSAP pairing for auto pointer-click on the lock screen.
        # client-key is a credential: /data only, never via API/log.
        "ssap_client_key": None,
        "ssap_paired_host": "",
        # Custom lock background uploaded from the HA panel: file lives
        # in /data/lock-bg-custom.<ext>; version bumps per upload/delete
        # so the TV page cache-busts. Empty ext = default red SVG.
        "lock_bg_ext": "",
        "lock_bg_version": 0,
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


def session_limit_minutes(settings: dict, day: date) -> int:
    """Per-session limit for the day; 0 means the session limit is off."""
    key = "session_limit_weekend" if is_weekend(day) else "session_limit_weekday"
    try:
        return max(0, int(settings.get(key, 0) or 0))
    except (TypeError, ValueError):
        return 0


def session_remaining_minutes(settings: dict, state: dict, day: date):
    """Minutes left in this session, or None when the limit is disabled.
    Bonus minutes extend the session limit as well as the daily limit."""
    limit = session_limit_minutes(settings, day)
    if limit <= 0:
        return None
    total = limit + int(state.get("bonus_minutes", 0))
    return total - float(state.get("session_used_seconds", 0.0)) / 60.0


def effective_remaining_minutes(settings: dict, state: dict, day: date) -> float:
    """The binding remaining time: the smaller of daily and session."""
    daily = remaining_minutes(settings, state, day)
    session = session_remaining_minutes(settings, state, day)
    return daily if session is None else min(daily, session)


def parse_bonus_options(value) -> list:
    """Validate/normalise bonus options from a list or a string like
    "10, 15, 20". Raises ValueError with a user-facing message."""
    if isinstance(value, str):
        parts = [p for p in value.replace(";", ",").replace(" ", ",").split(",") if p]
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        raise ValueError("Mức thưởng phải là danh sách số, vd 10, 15, 20, 30, 45.")
    options = []
    for part in parts:
        try:
            minutes = int(part)
        except (TypeError, ValueError):
            raise ValueError(f"Mức thưởng không hợp lệ: {part!r}. Chỉ nhập số phút nguyên.")
        if isinstance(part, float) and part != minutes:
            raise ValueError(f"Mức thưởng không hợp lệ: {part!r}. Chỉ nhập số phút nguyên.")
        if not 1 <= minutes <= 240:
            raise ValueError("Mỗi mức thưởng phải từ 1 đến 240 phút.")
        if minutes not in options:
            options.append(minutes)
    if not options:
        raise ValueError("Cần ít nhất một mức thưởng, vd 10, 15, 20, 30, 45.")
    if len(options) > 8:
        raise ValueError("Tối đa 8 mức thưởng.")
    return sorted(options)


def validate_settings_patch(incoming: dict) -> dict:
    """Clean an update_settings payload. Only known keys, ranges checked;
    raises ValueError (nothing is saved) on any invalid value."""
    if not isinstance(incoming, dict):
        raise ValueError("Cài đặt không hợp lệ.")
    cleaned = {}
    int_ranges = {
        "weekday_limit_minutes": (0, 1440),
        "weekend_limit_minutes": (0, 1440),
        "session_limit_weekday": (0, 1440),
        "session_limit_weekend": (0, 1440),
        "session_gap_minutes": (1, 60),
    }
    for key, (lo, hi) in int_ranges.items():
        if key in incoming:
            try:
                value = int(incoming[key])
            except (TypeError, ValueError):
                raise ValueError(f"{key} phải là số nguyên.")
            if isinstance(incoming[key], bool) or not lo <= value <= hi:
                raise ValueError(f"{key} phải từ {lo} đến {hi}.")
            cleaned[key] = value
    for key in ("enabled", "sleep_enabled"):
        if key in incoming:
            cleaned[key] = bool(incoming[key])
    for key in ("sleep_start", "sleep_end"):
        if key in incoming:
            value = str(incoming[key] or "")
            try:
                hh, mm = value.split(":")
                ok = 0 <= int(hh) <= 23 and 0 <= int(mm) <= 59
            except ValueError:
                ok = False
            if not ok:
                raise ValueError(f"{key} phải dạng HH:MM.")
            cleaned[key] = f"{int(hh):02d}:{int(mm):02d}"
    for key in ("excluded_apps", "excluded_sources",
                "counted_apps", "counted_sources"):
        if key in incoming:
            value = incoming[key]
            if not isinstance(value, list) or not all(
                    isinstance(v, str) for v in value):
                raise ValueError(f"{key} phải là danh sách chuỗi.")
            cleaned[key] = list(dict.fromkeys(
                v.strip() for v in value if v.strip()))[:50]
    if "count_mode" in incoming:
        if incoming["count_mode"] not in ("all", "selected"):
            raise ValueError('count_mode phải là "all" hoặc "selected".')
        cleaned["count_mode"] = incoming["count_mode"]
    if "lock_message" in incoming:
        cleaned["lock_message"] = str(incoming["lock_message"] or "")[:200]
    if "bonus_options" in incoming:
        cleaned["bonus_options"] = parse_bonus_options(incoming["bonus_options"])
    return cleaned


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
    if settings.get("count_mode") == "selected":
        # Only ticked apps/sources count (and get pulled back when
        # locked); anything else is free, uncounted viewing.
        return bool((app_id and app_id in settings.get("counted_apps", []))
                    or (source and source in settings.get("counted_sources", [])))
    return True


SEEN_APPS_CAP = 30


def record_seen(state: dict, app_id: str, source: str, now_epoch: float) -> None:
    """Remember a foreground app/source for the settings checkbox list.
    The lock-page browser is never recorded (it must stay excluded)."""
    if app_id == LOCK_BROWSER_APP:
        return
    key = app_id or (f"source:{source}" if source else "")
    if not key:
        return
    seen = state.setdefault("seen_apps", {})
    if not isinstance(seen, dict):
        seen = state["seen_apps"] = {}
    seen[key] = {"source": source or "", "last_seen": now_epoch}
    while len(seen) > SEEN_APPS_CAP:
        oldest = min(seen, key=lambda k: seen[k].get("last_seen", 0))
        del seen[oldest]


def rollover(state: dict, today: date) -> bool:
    """Reset daily counters when the local date changes. Returns True if reset."""
    if state.get("date") == today.isoformat():
        return False
    state["date"] = today.isoformat()
    state["used_seconds"] = 0.0
    state["session_used_seconds"] = 0.0
    state["session_last_counted_epoch"] = 0.0
    state["bonus_minutes"] = 0
    state["warned_10"] = False
    state["warned_2"] = False
    if state.get("lock_reason") in ("quota", "session"):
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
    # Migration: state files from before v0.1.6 lack the session fields.
    state.setdefault("session_used_seconds", 0.0)
    state.setdefault("session_last_counted_epoch", 0.0)
    state.setdefault("seen_apps", {})  # migration: pre-v0.1.7 state
    state["current_app"] = app_id or ""
    state["current_source"] = source or ""
    now_epoch = now.timestamp()
    tv_on = (tv_state or "").lower() not in TV_OFF_STATES
    state["tv_on"] = tv_on
    counted = is_counted(settings, tv_state, app_id, source)
    if tv_on:
        record_seen(state, app_id, source, now_epoch)
    if counted and app_id != LOCK_BROWSER_APP:
        state["last_app"] = app_id or ""
        state["last_source"] = source or ""

    if not settings.get("enabled", True) or parent_active(state, now_epoch):
        if state.get("locked"):
            state["locked"] = False
            state["lock_reason"] = ""
            actions.append("unlock")
        return actions

    # Session break: no counted app in the foreground for at least
    # session_gap_minutes (TV off, excluded app, lock page...) ends the
    # session; the next viewing starts with a full session allowance
    # while the daily total keeps accumulating. A quick TV off/on or a
    # short app switch is under the gap and does NOT reset the session.
    try:
        gap_seconds = max(1, int(settings.get("session_gap_minutes", 5) or 5)) * 60
    except (TypeError, ValueError):
        gap_seconds = 5 * 60
    last_counted = float(state.get("session_last_counted_epoch", 0.0) or 0.0)
    if last_counted and now_epoch - last_counted >= gap_seconds \
            and float(state.get("session_used_seconds", 0.0)) > 0:
        state["session_used_seconds"] = 0.0
        state["warned_10"] = False
        state["warned_2"] = False

    # Count even while locked: if the child escapes the lock page and keeps
    # watching, that time still burns quota (the lock page itself is the
    # excluded browser, so sitting on it counts nothing). Session and
    # daily counters run in parallel.
    if counted:
        elapsed = max(0.0, elapsed_seconds)
        state["used_seconds"] = float(state.get("used_seconds", 0.0)) + elapsed
        state["session_used_seconds"] = \
            float(state.get("session_used_seconds", 0.0)) + elapsed
        state["session_last_counted_epoch"] = now_epoch

    daily_remaining = remaining_minutes(settings, state, now.date())
    session_remaining = session_remaining_minutes(settings, state, now.date())
    remaining = effective_remaining_minutes(settings, state, now.date())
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
    session_expired = session_remaining is not None and session_remaining <= 0
    quota_expired = daily_remaining <= 0
    # The lock *condition* (for auto-unlock) is separate from *engaging*
    # a new lock: quota/session only engage while a counted app is in
    # the foreground, so free apps (unticked in selected mode, or
    # excluded) stay watchable after the limits run out and the lock
    # page does not jump in. Sleep engages regardless of app. But once
    # a lock has engaged it does not lift just because the child
    # switches to a free app or sits on the lock page — it lifts only
    # when the condition itself ends (bonus/reset/rollover, session
    # gap break, sleep window over with quota left).
    lock_condition = sleeping or quota_expired or session_expired
    engage = sleeping or (counted and (quota_expired or session_expired))
    if engage and tv_on and not was_locked:
        state["locked"] = True
        state["lock_reason"] = ("sleep" if sleeping else
                                "quota" if quota_expired else "session")
        actions.append("lock")
    elif was_locked and state.get("lock_reason") in ("sleep", "quota", "session") \
            and not lock_condition:
        state["locked"] = False
        state["lock_reason"] = ""
        actions.append("unlock")
    elif was_locked and state.get("lock_reason") == "sleep" and not sleeping \
            and (quota_expired or session_expired):
        # Sleep window ended but a limit is still exhausted: the lock
        # stays, now for the limit, so bonus/unlock semantics match.
        state["lock_reason"] = "quota" if quota_expired else "session"

    # Watchdog: enforce EVERY lock state, not just quota/sleep. A manual
    # lock with quota remaining must still pull the child back.
    # - quota/session/sleep: respect excluded apps/sources (parent-approved apps).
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


def add_bonus(state: dict, minutes: int, settings: dict | None = None,
              day: date | None = None) -> None:
    """Bonus minutes extend BOTH the daily and the session limit, so a
    bonus lifts whichever of the two caused the lock. It only unlocks
    when both limits have time left again (and never a manual/sleep
    lock)."""
    state["bonus_minutes"] = int(state.get("bonus_minutes", 0)) + int(minutes)
    state["warned_10"] = False
    state["warned_2"] = False
    if state.get("lock_reason") in ("quota", "session"):
        if settings is None or day is None:
            state["locked"] = False
            state["lock_reason"] = ""
        elif effective_remaining_minutes(settings, state, day) > 0:
            state["locked"] = False
            state["lock_reason"] = ""


def reset_bonus(state: dict) -> None:
    """Take back all bonus minutes granted today. If that puts usage
    back over a limit, the next tick locks by the normal logic."""
    state["bonus_minutes"] = 0
    state["warned_10"] = False
    state["warned_2"] = False


def reset_day(state: dict) -> bool:
    """Reset today's counters (daily + session + bonus) to zero.

    A quota/session lock lifts (returns True so the caller can send the
    TV back to the last app and unmute); a manual or sleep lock stays —
    resetting counters must not override a direct parent order or
    bedtime."""
    state["used_seconds"] = 0.0
    state["session_used_seconds"] = 0.0
    state["session_last_counted_epoch"] = 0.0
    state["bonus_minutes"] = 0
    state["warned_10"] = False
    state["warned_2"] = False
    if state.get("locked") and state.get("lock_reason") in ("quota", "session"):
        state["locked"] = False
        state["lock_reason"] = ""
        return True
    return False


def start_parent_mode(state: dict, now_epoch: float, hours: float = 2.0) -> None:
    state["parent_until"] = now_epoch + hours * 3600
    state["locked"] = False
    state["lock_reason"] = ""


def stop_parent_mode(state: dict) -> None:
    state["parent_until"] = 0.0


def manual_lock(state: dict) -> None:
    state["locked"] = True
    state["lock_reason"] = "manual"


def manual_unlock(state: dict, settings: dict | None = None,
                  day: date | None = None, now_epoch: float = 0.0) -> bool:
    """Parent unlock (PIN on TV, panel, or API/script).

    If the session limit was already exhausted, unlocking starts a
    fresh session: the session counter resets to 0 at unlock time so
    the new session gets its full allowance instead of re-locking on
    the next tick (the pre-0.4.1 behaviour). The daily counter is
    untouched — if the daily limit is also exhausted the next tick
    re-locks with reason "quota" and the parent must grant bonus or
    reset the day. Unlocking before the session expires (manual or
    sleep lock mid-session) does NOT reset the session.

    Returns True when a fresh session was started."""
    session_reset = False
    if settings is not None and day is not None:
        remaining = session_remaining_minutes(settings, state, day)
        if remaining is not None and remaining <= 0:
            state["session_used_seconds"] = 0.0
            state["session_last_counted_epoch"] = float(now_epoch or 0.0)
            session_reset = True
    state["locked"] = False
    state["lock_reason"] = ""
    state["warned_10"] = False
    state["warned_2"] = False
    return session_reset


def should_return_on_disable(was_locked: bool, locked_after: bool,
                             enabled_after: bool, current_app: str) -> bool:
    """Disabling the Guard while the lock page is up must behave like
    Unlock: send the TV back to the pre-lock app/source and unmute.
    Only when a lock was actually showing (locked + browser in the
    foreground); otherwise disabling must not yank the screen away
    from whatever is being watched."""
    return (was_locked and not locked_after and not enabled_after
            and current_app == LOCK_BROWSER_APP)


def return_target(state: dict):
    """Where to send the TV when a lock is lifted by bonus/parent/unlock.

    Returns ("source", name) for HDMI inputs, ("app", app_id) for apps,
    or None when nothing was watched before the lock (unmute only).
    """
    app = str(state.get("last_app") or "")
    source = str(state.get("last_source") or "")
    if source.upper().startswith("HDMI"):
        return ("source", source)
    if app and app != LOCK_BROWSER_APP:
        return ("app", app)
    if source:
        return ("source", source)
    return None


# ------------------------------------------------------------ lock screen

def lock_message_text(settings: dict, lock_reason: str) -> str:
    """Message shown on the lock screen: parent's custom text wins,
    otherwise the default for the lock reason."""
    custom = str(settings.get("lock_message") or "").strip()
    if custom:
        return custom
    return LOCK_MESSAGES.get(lock_reason, LOCK_MESSAGES["quota"])


LOCK_BG_MAX_BYTES = 8 * 1024 * 1024
LOCK_BG_TYPES = {  # ext -> mime, sniffed from magic bytes only
    "jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def detect_lock_bg_image(data: bytes):
    """Sniff an uploaded lock background by magic bytes.

    Returns (ext, mime) for JPEG/PNG/WebP, else None. The declared
    Content-Type / filename from the browser is never trusted."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "jpg", LOCK_BG_TYPES["jpg"]
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", LOCK_BG_TYPES["png"]
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", LOCK_BG_TYPES["webp"]
    return None


# Metadata stripping (v0.4.2): the stored background is served on the
# LAN without authentication (the TV page must read it), so EXIF GPS /
# timestamps / device model from a phone photo must not survive the
# upload. Pure container surgery with the stdlib only: metadata
# segments/chunks are dropped, image data is copied byte for byte
# (no re-encode, no quality loss). Structurally broken files raise
# ValueError so the server rejects the upload instead of storing the
# original with its metadata intact.

def _strip_jpeg_metadata(data: bytes) -> bytes:
    # APP1 = EXIF/XMP, APP12 = old camera info, APP13 = Photoshop/IPTC,
    # COM = free-text comment. APP0 JFIF, APP2 ICC and APP14 Adobe
    # (colour transform) are display data and stay.
    drop = {0xE1, 0xEC, 0xED, 0xFE}
    sof = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
           0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValueError("jpeg: missing SOI")
    out = bytearray(b"\xff\xd8")
    pos = 2
    seen_sof = seen_sos = False
    while True:
        # A marker is 0xFF (extra 0xFFs are fill) + a non-zero byte.
        if pos >= len(data) or data[pos] != 0xFF:
            raise ValueError("jpeg: expected marker")
        start = pos
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data) or data[pos] == 0x00:
            raise ValueError("jpeg: truncated marker")
        marker = data[pos]
        pos += 1
        if marker == 0xD9:  # EOI; anything after it is not image data
            if not (seen_sof and seen_sos):
                raise ValueError("jpeg: no frame/scan")
            out += b"\xff\xd9"
            return bytes(out)
        if marker == 0xD8 or 0xD0 <= marker <= 0xD7 or marker == 0x01:
            raise ValueError("jpeg: stray standalone marker")
        if pos + 2 > len(data):
            raise ValueError("jpeg: truncated segment")
        seg_len = int.from_bytes(data[pos:pos + 2], "big")
        if seg_len < 2 or pos + seg_len > len(data):
            raise ValueError("jpeg: segment overruns file")
        segment = data[start:pos + seg_len]
        pos += seg_len
        if marker in sof:
            seen_sof = True
        if marker not in drop:
            out += segment
        if marker == 0xDA:  # SOS: entropy-coded scan follows
            seen_sos = True
            scan_start = pos
            while True:
                idx = data.find(b"\xff", pos)
                if idx < 0 or idx + 1 >= len(data):
                    raise ValueError("jpeg: scan without end marker")
                nxt = data[idx + 1]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                    pos = idx + 2  # escaped 0xFF / restart marker
                    continue
                if nxt == 0xFF:
                    pos = idx + 1  # fill byte, re-examine
                    continue
                # Real marker (next scan of a progressive file, DHT,
                # EOI...): scan data ends here, outer loop takes over.
                out += data[scan_start:idx]
                pos = idx
                break


def _strip_png_metadata(data: bytes) -> bytes:
    drop = {b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"}
    if len(data) < 8 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("png: bad signature")
    out = bytearray(data[:8])
    pos = 8
    seen_ihdr = seen_idat = False
    while True:
        if pos + 8 > len(data):
            raise ValueError("png: truncated chunk header")
        size = int.from_bytes(data[pos:pos + 4], "big")
        ctype = data[pos + 4:pos + 8]
        if not ctype.isalpha():
            raise ValueError("png: bad chunk type")
        end = pos + 12 + size
        if end > len(data):
            raise ValueError("png: chunk overruns file")
        chunk = data[pos:end]
        crc = int.from_bytes(data[end - 4:end], "big")
        if binascii.crc32(data[pos + 4:end - 4]) & 0xFFFFFFFF != crc:
            raise ValueError("png: chunk CRC mismatch")
        if not seen_ihdr and ctype != b"IHDR":
            raise ValueError("png: IHDR must be first")
        seen_ihdr = seen_ihdr or ctype == b"IHDR"
        seen_idat = seen_idat or ctype == b"IDAT"
        pos = end
        if ctype not in drop:
            out += chunk
        if ctype == b"IEND":
            if not seen_idat:
                raise ValueError("png: no IDAT")
            return bytes(out)  # trailing bytes after IEND are dropped


def _strip_webp_metadata(data: bytes) -> bytes:
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("webp: bad RIFF header")
    riff_end = 8 + int.from_bytes(data[4:8], "little")
    if riff_end < 12 or riff_end > len(data):
        raise ValueError("webp: RIFF size overruns file")
    chunks = []
    pos = 12
    seen_image = False
    while pos < riff_end:
        if pos + 8 > riff_end:
            raise ValueError("webp: truncated chunk header")
        fourcc = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        end = pos + 8 + size + (size & 1)  # chunks are even-aligned
        if end > riff_end:
            raise ValueError("webp: chunk overruns file")
        payload = bytearray(data[pos + 8:pos + 8 + size])
        if fourcc in (b"VP8 ", b"VP8L", b"VP8X"):
            seen_image = True
        if fourcc == b"VP8X":
            if size < 10:
                raise ValueError("webp: short VP8X")
            payload[0] &= ~0x0C  # clear EXIF (0x08) + XMP (0x04) flags
        if fourcc not in (b"EXIF", b"XMP "):
            chunks.append((fourcc, bytes(payload)))
        pos = end
    if not seen_image:
        raise ValueError("webp: no image chunk")
    body = bytearray(b"WEBP")
    for fourcc, payload in chunks:
        body += fourcc + len(payload).to_bytes(4, "little") + payload
        if len(payload) & 1:
            body += b"\x00"
    return b"RIFF" + len(body).to_bytes(4, "little") + bytes(body)


def strip_lock_bg_metadata(data: bytes, ext: str) -> bytes:
    """Return the image with EXIF/metadata removed, image data intact.

    Raises ValueError on a structurally broken file; the caller must
    reject the upload rather than store the original."""
    if ext == "jpg":
        return _strip_jpeg_metadata(data)
    if ext == "png":
        return _strip_png_metadata(data)
    if ext == "webp":
        return _strip_webp_metadata(data)
    raise ValueError(f"unsupported image type: {ext}")


def render_lock_svg(settings: dict, lock_reason: str) -> str:
    """Full-screen lock image (1920x1080 SVG) with the message drawn in.

    The TV browser shows this as the page background; the PIN pad is HTML
    on top of it, centred in the lower half. Message sits in the upper
    third so the pad never covers it. All user text is XML-escaped.
    """
    message = lock_message_text(settings, lock_reason)
    lines = textwrap.wrap(message, width=26)[:3] or [message]
    font_size = 96 if len(lines) <= 2 else 78
    line_height = int(font_size * 1.25)
    first_y = 300 - (len(lines) - 1) * line_height // 2
    tspans = "".join(
        f'<tspan x="960" y="{first_y + i * line_height}">'
        f'{xml_escape(line)}</tspan>'
        for i, line in enumerate(lines))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#b71c1c"/>
      <stop offset="1" stop-color="#5f0a0a"/>
    </linearGradient>
  </defs>
  <rect width="1920" height="1080" fill="url(#bg)"/>
  <circle cx="960" cy="130" r="62" fill="none" stroke="#ffd54f" stroke-width="10"/>
  <path d="M960 92 v38 l30 22" fill="none" stroke="#ffd54f" stroke-width="10" stroke-linecap="round"/>
  <text font-family="sans-serif" font-size="{font_size}" font-weight="bold"
        fill="#ffffff" text-anchor="middle">{tspans}</text>
  <text x="960" y="1010" font-family="sans-serif" font-size="40"
        fill="#ffd9d9" text-anchor="middle">Bấm số trên remote, nhấn OK để mở khóa</text>
</svg>
'''


def build_lock_url(host: str, port: int, now_epoch: float) -> str:
    """Lock-page URL for the TV, cache-busted on every launch.

    The webOS browser may serve a stale cached page (old layout, PIN pad
    below the fold), so each launch gets a unique query string. The
    server must ignore the query when routing /lock.
    """
    host = (host or "").strip()
    if not host:
        return ""
    return f"http://{host}:{port}/lock?v={VERSION}&t={int(now_epoch)}"


BROWSER_APP_ID = "com.webos.app.browser"


def launch_commands(mode: str, url: str) -> list:
    """webostv commands that put the lock page on the TV, per launch_mode.

    Verified on the real TV: launcher/open navigates to the lock page,
    but the browser keeps its own chrome (address bar) focused and no
    remote key (digits, arrows, OK) reaches the page before a pointer
    click. Hypothesis (LG webOSDev docs): launching the browser with
    params {target, fullMode: true} opens it full-screen with the page
    itself receiving remote keys. The old launcher_launch payload
    {id, target} lacked params/fullMode and did not navigate when the
    browser was already running in the background.

    "full" (new default) is the least-risk sequence: open first (the
    proven navigation), then launch with fullMode params pointing at
    the same URL. If fullMode is ignored the page is already showing,
    exactly like launcher_open; if honoured, the page goes full-screen
    and should receive remote keys. Closing the browser first was
    rejected: more disruptive, unknown close semantics, and a cold
    launch was the path that failed to navigate before.
    """
    full_launch = ("system.launcher/launch",
                   {"id": BROWSER_APP_ID,
                    "params": {"target": url, "fullMode": True}})
    if mode == "launcher_open":
        return [("system.launcher/open", {"target": url})]
    if mode == "launcher_launch":
        return [full_launch]
    # "full" and anything unknown: safest sequence.
    return [("system.launcher/open", {"target": url}), full_launch]


# ---------------------------------------------------------------- PIN / auth

PIN_MAX_ATTEMPTS = 3
PIN_LOCKOUT_SECONDS = 300
SESSION_IDLE_SECONDS = 300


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

    def revoke_all(self) -> None:
        """Kill every LAN session. Called when a new lock starts so the
        TV browser's saved cookie can never skip the PIN on the next
        lock; a fresh PIN entry is required every lock episode."""
        self._tokens.clear()
