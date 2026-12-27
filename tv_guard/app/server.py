"""TV Guard add-on server: engine + HTTP UI/API. Python stdlib only.

Runs as a Home Assistant add-on (ingress panel + LAN port for the TV) and
standalone for local smoke tests (TV_GUARD_NO_HA=1).
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import guard
import ssap

TZ = timezone(timedelta(hours=7), "Asia/Saigon")  # VN: UTC+7, no DST; Alpine has no tzdata
DATA_DIR = Path(os.environ.get("TV_GUARD_DATA_DIR", "/data"))
PORT = int(os.environ.get("TV_GUARD_PORT", "8765"))
POLL_SECONDS = 5
APP_DIR = Path(__file__).resolve().parent

DEFAULT_OPTIONS = {
    "tv_entity": "media_player.lg_webos_tv_65qned80sra_playing",
    "ha_lan_host": "",
    "api_secret": "",
    "launch_mode": "full",
    "tv_port": 0,
    "tv_host": "",
}


def load_options() -> dict:
    options = dict(DEFAULT_OPTIONS)
    path = DATA_DIR / "options.json"
    if path.exists():
        try:
            options.update(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, OSError) as exc:
            print(f"[tv_guard] cannot read options.json: {exc}", flush=True)
    if os.environ.get("TV_GUARD_TV_ENTITY"):
        options["tv_entity"] = os.environ["TV_GUARD_TV_ENTITY"]
    return options


class Store:
    """Settings + state persisted atomically in /data/state.json."""

    def __init__(self):
        self.lock = threading.RLock()  # status_payload -> ssap_paired re-enters
        self.path = DATA_DIR / "state.json"
        self.settings = dict(guard.DEFAULT_SETTINGS)
        self.state = guard.default_state(datetime.now(TZ).date())
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                self.settings.update(saved.get("settings", {}))
                self.state.update(saved.get("state", {}))
            except (ValueError, OSError) as exc:
                print(f"[tv_guard] cannot read state.json: {exc}", flush=True)

    def save(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(
            {"settings": self.settings, "state": self.state},
            ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)


class HaClient:
    """Minimal HA Core API client via the Supervisor proxy."""

    def __init__(self):
        self.base = os.environ.get("TV_GUARD_HA_API", "http://supervisor/core/api")
        self.token = os.environ.get("SUPERVISOR_TOKEN", "")
        self.enabled = os.environ.get("TV_GUARD_NO_HA") != "1" and bool(self.token)

    def _request(self, method: str, path: str, payload: dict | None = None):
        if not self.enabled:
            return None
        req = urllib.request.Request(
            self.base + path, method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Authorization": f"Bearer {self.token}",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = resp.read().decode()
                return json.loads(body) if body else {}
        except (urllib.error.URLError, ValueError, TimeoutError) as exc:
            print(f"[tv_guard] HA API {method} {path} failed: {exc}", flush=True)
            return None

    def get_state(self, entity_id: str):
        return self._request("GET", f"/states/{entity_id}")

    def call_service(self, domain: str, service: str, data: dict):
        return self._request("POST", f"/services/{domain}/{service}", data)

    def set_state(self, entity_id: str, state: str, attributes: dict):
        return self._request("POST", f"/states/{entity_id}",
                             {"state": state, "attributes": attributes})


def fetch_supervisor_self_info():
    """GET /addons/self/info (allowed for every add-on, no hassio_api)."""
    token = os.environ.get("SUPERVISOR_TOKEN", "")
    if not token or os.environ.get("TV_GUARD_NO_HA") == "1":
        return None
    req = urllib.request.Request(
        "http://supervisor/addons/self/info",
        headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, ValueError, TimeoutError) as exc:
        print(f"[tv_guard] supervisor self/info failed: {exc}", flush=True)
        return None


class Engine:
    def __init__(self, store: Store, ha: HaClient, options: dict):
        self.store = store
        self.ha = ha
        self.options = options
        payload = None
        if not int(options.get("tv_port") or 0):
            payload = fetch_supervisor_self_info()
        self.host_port, self.host_port_source = guard.resolve_host_port(
            options.get("tv_port"), payload, PORT)
        self._last_poll = time.monotonic()
        self._last_enforce = 0.0
        self._last_mirror = ""
        # SSAP auto-click runtime status for the panel (no secrets).
        self.ssap_status = {"pairing": False, "prompt_shown": False,
                            "last_error": "", "last_click_ok": None,
                            "last_click_at": 0.0}
        self._ssap_generation = 0
        self._ssap_last_schedule = 0.0
        self._ssap_worker_generation = 0  # generation of live worker, 0=none

    # -- TV actions ------------------------------------------------------
    def _webostv(self, command: str, payload: dict):
        self.ha.call_service("webostv", "command", {
            "entity_id": self.options["tv_entity"],
            "command": command, "payload": payload})

    def toast(self, message: str):
        self._webostv("system.notifications/createToast", {"message": message})

    def lock_url(self) -> str:
        # Cache-busted per launch: the TV browser must never show a stale
        # cached lock page.
        return guard.build_lock_url(
            self.options.get("ha_lan_host"), self.host_port, time.time())

    def show_lock_page(self):
        url = self.lock_url()
        if not url:
            print("[tv_guard] ha_lan_host empty: cannot launch lock page", flush=True)
            with self.store.lock:
                message = guard.lock_message_text(
                    self.store.settings, self.store.state.get("lock_reason", ""))
            self.toast(message)
            return
        for command, payload in guard.launch_commands(
                self.options.get("launch_mode"), url):
            self._webostv(command, payload)
        self.ha.call_service("media_player", "volume_mute", {
            "entity_id": self.options["tv_entity"], "is_volume_muted": True})
        self.schedule_auto_click()

    # -- SSAP auto pointer-click ----------------------------------------
    def ssap_configured(self) -> bool:
        return bool(str(self.options.get("tv_host") or "").strip())

    def ssap_paired(self) -> bool:
        if not self.ssap_configured():
            return False
        with self.store.lock:
            return bool(self.store.state.get("ssap_client_key")) and \
                self.store.state.get("ssap_paired_host") == \
                str(self.options.get("tv_host") or "").strip()

    def schedule_auto_click(self):
        """After launching the lock page, inject one pointer click so
        the page gains focus and remote digits reach the PIN field.
        No-op unless tv_host is set and pairing is done (v0.2.0
        behaviour otherwise). Throttled so watchdog relaunches do not
        click-spam; a live worker is never superseded (it keeps waiting
        for the browser to reach the foreground), and the manual test
        click does not touch this throttle, so testing right before a
        real lock cannot swallow the lock's own click."""
        if not self.ssap_paired():
            return
        if self._ssap_worker_generation:
            print("[tv_guard] ssap auto-click already waiting "
                  f"(generation {self._ssap_worker_generation}), "
                  "not scheduling another", flush=True)
            return
        now_mono = time.monotonic()
        if now_mono - self._ssap_last_schedule < 8:
            print("[tv_guard] ssap auto-click throttled "
                  f"({now_mono - self._ssap_last_schedule:.1f}s since "
                  "last schedule)", flush=True)
            return
        self._ssap_last_schedule = now_mono
        self._ssap_generation += 1
        generation = self._ssap_generation
        self._ssap_worker_generation = generation
        print(f"[tv_guard] ssap auto-click scheduled "
              f"(generation {generation})", flush=True)
        threading.Thread(target=self._auto_click_worker,
                         args=(generation,), daemon=True).start()

    def _auto_click_worker(self, generation: int, poll_seconds: float = 1.0,
                           timeout_seconds: float = 20.0,
                           initial_delay: float = 1.8,
                           sleep=time.sleep, monotonic=time.monotonic):
        """Wait for the lock page to actually reach the foreground,
        then send the pointer-activation sequence.

        current_app only refreshes on the ~5s HA poll, so at the old
        fixed 1.8s check it still showed the pre-lock app and the
        worker silently cancelled itself (v0.3.1 real-TV result: test
        click moved the cursor, lock screen never did). Now poll
        every second for up to timeout_seconds: browser foreground +
        still locked -> click; unlocked -> cancel at once; anything
        else -> keep waiting. Every branch logs."""
        try:
            sleep(initial_delay)  # let the lock page start loading
            deadline = monotonic() + timeout_seconds
            attempts = 0
            while True:
                with self.store.lock:
                    still_locked = bool(self.store.state.get("locked"))
                    foreground = self.store.state.get("current_app", "")
                    key = self.store.state.get("ssap_client_key")
                if generation != self._ssap_generation:
                    print("[tv_guard] ssap auto-click cancelled: "
                          "superseded", flush=True)
                    return
                if not still_locked:
                    print("[tv_guard] ssap auto-click cancelled: "
                          "unlocked", flush=True)
                    return
                if not key:
                    print("[tv_guard] ssap auto-click cancelled: "
                          "no client-key", flush=True)
                    return
                if foreground != guard.LOCK_BROWSER_APP:
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        print("[tv_guard] ssap auto-click timeout: "
                              f"foreground={foreground or '(none)'} "
                              f"after {timeout_seconds:.0f}s, no click",
                              flush=True)
                        return
                    print("[tv_guard] ssap auto-click waiting "
                          f"foreground={foreground or '(none)'}",
                          flush=True)
                    sleep(min(poll_seconds, remaining))
                    continue
                try:
                    new_key = ssap.send_center_click(
                        str(self.options.get("tv_host")).strip(), key)
                except Exception as exc:  # fallback to manual click
                    self.ssap_status["last_click_ok"] = False
                    self.ssap_status["last_error"] = str(exc)[:200]
                    print(f"[tv_guard] ssap auto-click failed: {exc}",
                          flush=True)
                    attempts += 1
                    if attempts >= 2:
                        return
                    sleep(2.0)
                    continue  # re-check locked/foreground before retry
                with self.store.lock:
                    if new_key and new_key != key:
                        self.store.state["ssap_client_key"] = new_key
                        self.store.save()
                self.ssap_status.update(last_click_ok=True, last_error="",
                                        last_click_at=time.time())
                print("[tv_guard] ssap pointer activation sent: "
                      + ssap.activation_log_line(), flush=True)
                return
        finally:
            if self._ssap_worker_generation == generation:
                self._ssap_worker_generation = 0

    def start_pairing(self) -> str:
        """Kick off SSAP pairing in a thread (TV shows accept prompt).
        Returns an error string, or '' when started."""
        if not self.ssap_configured():
            return "Chưa điền tv_host trong Configuration của add-on."
        if self.ssap_status["pairing"]:
            return "Đang ghép nối, nhìn lên TV và bấm Đồng ý."
        self.ssap_status.update(pairing=True, prompt_shown=False,
                                last_error="")
        threading.Thread(target=self._pairing_worker, daemon=True).start()
        return ""

    def _pairing_worker(self):
        host = str(self.options.get("tv_host") or "").strip()
        try:
            key = ssap.pair(
                host, timeout=90.0,
                on_prompt=lambda: self.ssap_status.update(
                    prompt_shown=True))
        except Exception as exc:
            self.ssap_status.update(pairing=False,
                                    last_error=str(exc)[:200])
            print(f"[tv_guard] ssap pairing failed: {exc}", flush=True)
            return
        with self.store.lock:
            self.store.state["ssap_client_key"] = key
            self.store.state["ssap_paired_host"] = host
            self.store.save()
        self.ssap_status.update(pairing=False, last_error="")
        print("[tv_guard] ssap pairing done", flush=True)

    def test_click(self) -> str:
        """Manual test click from the panel. Returns error or ''."""
        if not self.ssap_configured():
            return "Chưa điền tv_host trong Configuration của add-on."
        with self.store.lock:
            key = self.store.state.get("ssap_client_key")
        if not key:
            return "Chưa ghép nối TV. Bấm Ghép nối TV trước."
        try:
            new_key = ssap.send_center_click(
                str(self.options.get("tv_host")).strip(), key)
        except Exception as exc:
            self.ssap_status.update(last_click_ok=False,
                                    last_error=str(exc)[:200])
            return f"Gửi click thất bại: {exc}"
        with self.store.lock:
            if new_key and new_key != key:
                self.store.state["ssap_client_key"] = new_key
                self.store.save()
        self.ssap_status.update(last_click_ok=True, last_error="",
                                last_click_at=time.time())
        print("[tv_guard] ssap test pointer activation sent: "
              + ssap.activation_log_line(), flush=True)
        return ""

    def return_to_last_app(self, state: dict):
        """Bonus/parent/unlock while locked: unmute and go back to the
        app/source watched before the lock page took over."""
        self.ha.call_service("media_player", "volume_mute", {
            "entity_id": self.options["tv_entity"], "is_volume_muted": False})
        target = guard.return_target(state)
        if not target:
            return
        kind, value = target
        if kind == "source":
            self.ha.call_service("media_player", "select_source", {
                "entity_id": self.options["tv_entity"], "source": value})
        else:
            self._webostv("system.launcher/launch", {"id": value})

    # -- main loop --------------------------------------------------------
    def run(self):
        while True:
            try:
                self.poll_once()
            except Exception as exc:  # keep the guard alive
                print(f"[tv_guard] poll error: {exc}", flush=True)
            time.sleep(POLL_SECONDS)

    def poll_once(self):
        now_mono = time.monotonic()
        elapsed = min(now_mono - self._last_poll, POLL_SECONDS * 3)
        self._last_poll = now_mono
        tv = self.ha.get_state(self.options["tv_entity"]) or {}
        attrs = tv.get("attributes", {}) if isinstance(tv, dict) else {}
        tv_state = tv.get("state", "unavailable") if isinstance(tv, dict) else "unavailable"
        app_id = attrs.get("app_id") or ""
        source = attrs.get("source") or ""
        now = datetime.now(TZ)
        with self.store.lock:
            actions = guard.tick(self.store.settings, self.store.state, now,
                                 tv_state, app_id, source, elapsed)
            self.store.save()
        for action in actions:
            if action == "warn10":
                self.toast("Còn 10 phút xem TV nữa thôi con nhé!")
            elif action == "warn2":
                self.toast("Còn 2 phút nữa là hết giờ xem TV!")
            elif action == "lock":
                # New lock episode: the TV browser's saved session must
                # not skip the PIN this time.
                SESSIONS.revoke_all()
                self.show_lock_page()
            elif action == "enforce_lock":
                SESSIONS.revoke_all()
                if now_mono - self._last_enforce >= POLL_SECONDS * 2:  # 10s: no relaunch flicker
                    self._last_enforce = now_mono
                    self.show_lock_page()
        self.mirror(now)

    def mirror(self, now: datetime):
        with self.store.lock:
            s, st = self.store.settings, self.store.state
            used = round(float(st["used_seconds"]) / 60.0, 1)
            remaining = round(
                guard.effective_remaining_minutes(s, st, now.date()), 1)
            session_used = round(
                float(st.get("session_used_seconds", 0.0)) / 60.0, 1)
            session_remaining = guard.session_remaining_minutes(
                s, st, now.date())
            snapshot = json.dumps([used, remaining, session_used,
                                   session_remaining, st["current_app"],
                                   st["locked"],
                                   guard.parent_active(st, now.timestamp()),
                                   s["enabled"]])
            if snapshot == self._last_mirror:
                return
            self._last_mirror = snapshot
            locked, parent = st["locked"], guard.parent_active(st, now.timestamp())
            app = st["current_app"]
        self.ha.set_state("sensor.tv_guard_used_minutes", str(used),
                          {"friendly_name": "TV Guard đã xem hôm nay",
                           "unit_of_measurement": "min", "icon": "mdi:television-play"})
        self.ha.set_state("sensor.tv_guard_remaining_minutes", str(remaining),
                          {"friendly_name": "TV Guard còn lại",
                           "unit_of_measurement": "min", "icon": "mdi:timer-outline"})
        self.ha.set_state("sensor.tv_guard_session_used_minutes",
                          str(session_used),
                          {"friendly_name": "TV Guard đã xem phiên này",
                           "unit_of_measurement": "min",
                           "icon": "mdi:timer-play-outline"})
        self.ha.set_state(
            "sensor.tv_guard_session_remaining_minutes",
            "off" if session_remaining is None
            else str(round(session_remaining, 1)),
            {"friendly_name": "TV Guard còn lại phiên này",
             "unit_of_measurement": "min", "icon": "mdi:timer-outline"})
        self.ha.set_state("sensor.tv_guard_current_app", app or "off",
                          {"friendly_name": "TV Guard app đang xem",
                           "icon": "mdi:apps"})
        self.ha.set_state("binary_sensor.tv_guard_locked", "on" if locked else "off",
                          {"friendly_name": "TV Guard đang khóa", "icon": "mdi:lock"})
        self.ha.set_state("binary_sensor.tv_guard_parent_mode",
                          "on" if parent else "off",
                          {"friendly_name": "TV Guard chế độ bố mẹ",
                           "icon": "mdi:account-supervisor"})


STORE = Store()
OPTIONS = load_options()
HA = HaClient()
ENGINE = Engine(STORE, HA, OPTIONS)
SESSIONS = guard.Sessions()
UI_HTML = (APP_DIR / "ui.html").read_text(encoding="utf-8")


def is_ingress(handler: BaseHTTPRequestHandler) -> bool:
    """Ingress requests carry X-Ingress-Path and come from the Supervisor
    proxy (172.30.32.2). The header alone is spoofable from the LAN port,
    so require the proxy source address too (overridable for local tests)."""
    if not handler.headers.get("X-Ingress-Path"):
        return False
    if os.environ.get("TV_GUARD_TRUST_INGRESS") == "1":
        return True
    return handler.client_address[0].startswith("172.30.32.")


def session_token(handler: BaseHTTPRequestHandler) -> str | None:
    for part in (handler.headers.get("Cookie") or "").split(";"):
        if part.strip().startswith("tv_guard_session="):
            return part.strip().split("=", 1)[1]
    return None


def is_authed(handler: BaseHTTPRequestHandler, touch: bool = False) -> bool:
    # Status polls (every 5s from the open page) must NOT touch the
    # session, or it would never idle-expire while the browser tab
    # sits in the background. Only real actions renew it.
    return is_ingress(handler) or SESSIONS.valid(
        session_token(handler), touch=touch)


def has_api_secret(handler: BaseHTTPRequestHandler) -> bool:
    secret = (OPTIONS.get("api_secret") or "").strip()
    return bool(secret) and handler.headers.get("X-Api-Secret") == secret


def status_payload(handler: BaseHTTPRequestHandler) -> dict:
    now = datetime.now(TZ)
    with STORE.lock:
        s, st = STORE.settings, STORE.state
        payload = {
            "version": guard.VERSION,
            "enabled": bool(s["enabled"]),
            "locked": bool(st["locked"]),
            "lock_reason": st["lock_reason"],
            "parent_mode": guard.parent_active(st, now.timestamp()),
            # Panel pill countdown (v0.6.0), additive only.
            "parent_remaining_seconds": max(0.0, round(
                float(st.get("parent_until", 0.0)) - now.timestamp(), 1)),
            "used_minutes": round(float(st["used_seconds"]) / 60.0, 1),
            "remaining_minutes": round(
                guard.effective_remaining_minutes(s, st, now.date()), 1),
            "daily_remaining_minutes": round(
                guard.remaining_minutes(s, st, now.date()), 1),
            "limit_minutes": guard.limit_minutes(s, now.date())
            + int(st["bonus_minutes"]),
            "session_used_minutes": round(
                float(st.get("session_used_seconds", 0.0)) / 60.0, 1),
            "session_limit_minutes": (
                guard.session_limit_minutes(s, now.date())
                + int(st["bonus_minutes"])
                if guard.session_limit_minutes(s, now.date()) > 0 else 0),
            "session_remaining_minutes": (
                None if guard.session_remaining_minutes(s, st, now.date())
                is None else round(
                    guard.session_remaining_minutes(s, st, now.date()), 1)),
            "bonus_options": s.get("bonus_options",
                                   guard.DEFAULT_SETTINGS["bonus_options"]),
            "bonus_minutes": int(st["bonus_minutes"]),
            "count_mode": s.get("count_mode", "all"),
            "counted_now": guard.is_counted(
                s, "on" if st.get("tv_on") else "off",
                st["current_app"], st["current_source"]),
            "current_app": st["current_app"],
            "current_source": st["current_source"],
            "pin_set": bool(st["pin"]),
            # Lock message as text too: with a custom background photo
            # there is no baked-in SVG text, the page draws it itself.
            "lock_message": guard.lock_message_text(s, st["lock_reason"]),
            "lock_message_custom": bool(
                str(s.get("lock_message") or "").strip()),
            # Lock-screen countdowns (v0.5.0): seconds, None when the
            # session limit is off. No PIN/client-key ever leaves here.
            "session_remaining_seconds": (
                None if guard.session_remaining_minutes(s, st, now.date())
                is None else max(0.0, round(
                    guard.session_remaining_minutes(s, st, now.date())
                    * 60.0, 1))),
            "daily_remaining_seconds": max(0.0, round(
                guard.remaining_minutes(s, st, now.date()) * 60.0, 1)),
            "sleep_end": s.get("sleep_end", ""),
            "last_app": st.get("last_app", ""),
            "last_source": st.get("last_source", ""),
            "ssap_paired": ENGINE.ssap_paired(),
            "lock_bg_custom": bool(st.get("lock_bg_ext")),
            "lock_bg_version": int(st.get("lock_bg_version") or 0),
            "authed": is_authed(handler),
            "ingress": is_ingress(handler),
            # Lock-page hint only: will a click be injected for us?
            "auto_click": ENGINE.ssap_paired(),
        }
        if payload["authed"]:
            payload["ssap"] = {
                "configured": ENGINE.ssap_configured(),
                "tv_host": str(OPTIONS.get("tv_host") or ""),
                "paired": ENGINE.ssap_paired(),
                "pairing": ENGINE.ssap_status["pairing"],
                "prompt_shown": ENGINE.ssap_status["prompt_shown"],
                "last_error": ENGINE.ssap_status["last_error"],
                "last_click_ok": ENGINE.ssap_status["last_click_ok"],
            }
            payload["settings"] = s
            seen = st.get("seen_apps") or {}
            payload["seen_apps"] = [
                {"app_id": key, "source": info.get("source", ""),
                 "last_seen": info.get("last_seen", 0)}
                for key, info in sorted(
                    seen.items(),
                    key=lambda kv: kv[1].get("last_seen", 0), reverse=True)]
        return payload


def custom_bg_path() -> Path | None:
    """Uploaded lock background file in /data, or None (default SVG)."""
    with STORE.lock:
        ext = str(STORE.state.get("lock_bg_ext") or "")
    if ext not in guard.LOCK_BG_TYPES:
        return None
    path = DATA_DIR / f"lock-bg-custom.{ext}"
    return path if path.exists() else None


class Handler(BaseHTTPRequestHandler):
    server_version = f"TVGuard/{guard.VERSION}"

    def log_message(self, fmt, *args):  # quieter logs
        print(f"[tv_guard] {self.client_address[0]} {fmt % args}", flush=True)

    def _send(self, code: int, body: bytes, content_type: str,
              extra_headers: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: dict, extra_headers: dict | None = None):
        self._send(code, json.dumps(payload, ensure_ascii=False).encode(),
                   "application/json; charset=utf-8", extra_headers)

    def _body_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode())
        except ValueError:
            return {}

    def do_GET(self):
        # Ignore the query string: the lock URL is cache-busted per launch
        # (/lock?v=...&t=...) and must still route to the lock page.
        path = self.path.split("?", 1)[0]
        if path in ("/", "/lock", "/index.html"):
            self._send(200, UI_HTML.encode(), "text/html; charset=utf-8")
        elif path == "/lock-bg-custom":
            bg = custom_bg_path()
            if bg is None:
                self._json(404, {"error": "no custom background"})
            else:
                self._send(200, bg.read_bytes(),
                           guard.LOCK_BG_TYPES[bg.suffix[1:]])
        elif path == "/lock-bg.svg":
            with STORE.lock:
                svg = guard.render_lock_svg(
                    STORE.settings, STORE.state["lock_reason"])
            self._send(200, svg.encode(), "image/svg+xml; charset=utf-8")
        elif path == "/api/status":
            self._json(200, status_payload(self))
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path in ("/api/lock-bg", "/api/lock-bg/delete"):
            return self._handle_lock_bg()
        if self.path == "/api/pin":
            return self._handle_pin()
        if self.path == "/api/action":
            return self._handle_action()
        self._json(404, {"error": "not found"})

    def _handle_lock_bg(self):
        # Upload/delete only from the HA panel (ingress), like SSAP
        # pairing: a LAN PIN session or api_secret must not swap the
        # picture children see. The TV page only reads the image.
        if not is_ingress(self):
            return self._json(403, {
                "ok": False,
                "error": "Chỉ đổi ảnh nền được từ panel TV Guard trong HA."})
        if self.path == "/api/lock-bg/delete":
            with STORE.lock:
                for ext in guard.LOCK_BG_TYPES:
                    (DATA_DIR / f"lock-bg-custom.{ext}").unlink(
                        missing_ok=True)
                STORE.state["lock_bg_ext"] = ""
                STORE.state["lock_bg_version"] = int(
                    STORE.state.get("lock_bg_version") or 0) + 1
                STORE.save()
            print("[tv_guard] custom lock background removed", flush=True)
            return self._json(200, {"ok": True,
                                    "status": status_payload(self)})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > guard.LOCK_BG_MAX_BYTES:
            return self._json(400, {
                "ok": False,
                "error": "Ảnh phải nhỏ hơn "
                         f"{guard.LOCK_BG_MAX_BYTES // (1024 * 1024)}MB."})
        data = self.rfile.read(length)
        detected = guard.detect_lock_bg_image(data)
        if detected is None:
            return self._json(400, {
                "ok": False,
                "error": "Chỉ nhận ảnh JPG, PNG hoặc WebP."})
        ext, _mime = detected
        # The stored file is served on the LAN without auth (the TV
        # page reads it), so EXIF/metadata (GPS, time, device model)
        # is stripped before saving. A structurally broken image is
        # rejected outright: never store the original with metadata.
        try:
            data = guard.strip_lock_bg_metadata(data, ext)
        except ValueError:
            return self._json(400, {
                "ok": False,
                "error": "Ảnh hỏng cấu trúc, không tải lên được. "
                         "Thử xuất lại ảnh JPG/PNG/WebP khác."})
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = DATA_DIR / f"lock-bg-custom.{ext}.tmp"
        tmp.write_bytes(data)
        tmp.replace(DATA_DIR / f"lock-bg-custom.{ext}")
        with STORE.lock:
            for other in guard.LOCK_BG_TYPES:
                if other != ext:
                    (DATA_DIR / f"lock-bg-custom.{other}").unlink(
                        missing_ok=True)
            STORE.state["lock_bg_ext"] = ext
            STORE.state["lock_bg_version"] = int(
                STORE.state.get("lock_bg_version") or 0) + 1
            STORE.save()
        print(f"[tv_guard] custom lock background saved "
              f"({ext}, {len(data)} bytes)", flush=True)
        return self._json(200, {"ok": True, "status": status_payload(self)})

    def _handle_pin(self):
        pin = str(self._body_json().get("pin", ""))
        with STORE.lock:
            result = guard.check_pin(STORE.state, pin, time.time())
            STORE.save()
        if result == "ok":
            token = SESSIONS.create()
            self._json(200, {"ok": True}, {
                "Set-Cookie": f"tv_guard_session={token}; HttpOnly; Path=/; "
                              f"Max-Age={guard.SESSION_IDLE_SECONDS}; SameSite=Lax"})
        elif result == "locked_out":
            self._json(429, {"ok": False, "error": "locked_out",
                             "message": "Sai PIN quá nhiều lần, thử lại sau 5 phút."})
        elif result == "not_set":
            self._json(409, {"ok": False, "error": "pin_not_set",
                             "message": "Chưa đặt PIN. Mở panel TV Guard trong "
                                        "Home Assistant để đặt PIN lần đầu."})
        else:
            self._json(401, {"ok": False, "error": "wrong_pin",
                             "message": "Sai mã PIN."})

    def _handle_action(self):
        body = self._body_json()
        action = body.get("action", "")
        ingress = is_ingress(self)
        if not (is_authed(self, touch=True) or has_api_secret(self)):
            return self._json(401, {"ok": False, "error": "unauthorized"})
        if action in ("ssap_pair", "ssap_test_click"):
            # Pairing/test-click only from the HA panel (ingress):
            # a LAN PIN session or api_secret must not trigger prompts.
            if not ingress:
                return self._json(403, {
                    "ok": False,
                    "error": "Chỉ ghép nối được từ panel TV Guard trong HA."})
            error = ENGINE.start_pairing() if action == "ssap_pair" \
                else ENGINE.test_click()
            if error:
                return self._json(400, {"ok": False, "error": error})
            return self._json(200, {"ok": True,
                                    "status": status_payload(self)})
        now = datetime.now(TZ)
        return_state = None
        with STORE.lock:
            s, st = STORE.settings, STORE.state
            was_locked = bool(st.get("locked"))
            if action in ("bonus", "bonus15"):
                if action == "bonus15":
                    minutes = 15  # legacy scripts/dashboard cards
                else:
                    try:
                        minutes = int(body.get("minutes"))
                    except (TypeError, ValueError):
                        return self._json(400, {
                            "ok": False,
                            "error": "Thưởng cần số phút hợp lệ."})
                    options = guard.parse_bonus_options(
                        s.get("bonus_options",
                              guard.DEFAULT_SETTINGS["bonus_options"]))
                    if minutes not in options:
                        return self._json(400, {
                            "ok": False,
                            "error": "Mức thưởng không nằm trong cài đặt "
                                     f"({', '.join(map(str, options))} phút)."})
                guard.add_bonus(st, minutes, s, now.date())
            elif action == "reset_bonus":
                guard.reset_bonus(st)
            elif action == "reset_day":
                guard.reset_day(st)
            elif action == "parent2h":
                guard.start_parent_mode(st, now.timestamp(), 2.0)
            elif action == "parent_off":
                guard.stop_parent_mode(st)
            elif action == "lock":
                guard.manual_lock(st)
            elif action == "unlock":
                # Session exhausted -> fresh session; daily exhausted
                # still re-locks as "quota" on the next tick.
                guard.manual_unlock(st, s, now.date(), now.timestamp())
            elif action == "set_enabled":
                s["enabled"] = bool(body.get("enabled"))
                if not s["enabled"]:
                    guard.manual_unlock(st)
            elif action == "update_settings":
                try:
                    cleaned = guard.validate_settings_patch(
                        body.get("settings", {}))
                except ValueError as exc:
                    return self._json(400, {"ok": False, "error": str(exc)})
                s.update(cleaned)
            elif action == "set_pin":
                new_pin = str(body.get("new_pin", ""))
                if not (new_pin.isdigit() and 4 <= len(new_pin) <= 8):
                    return self._json(400, {"ok": False,
                                            "error": "PIN phải là 4-8 chữ số."})
                if st["pin"] and not ingress:
                    # Changing PIN from the TV requires the current PIN.
                    result = guard.check_pin(
                        st, str(body.get("current_pin", "")), time.time())
                    if result != "ok":
                        STORE.save()
                        return self._json(401, {"ok": False,
                                                "error": "PIN hiện tại không đúng."})
                st["pin"] = guard.hash_pin(new_pin)
                st["pin_failed_attempts"] = 0
                st["pin_locked_until"] = 0.0
            elif action == "reset_usage":
                st["used_seconds"] = 0.0
                st["session_used_seconds"] = 0.0
                st["session_last_counted_epoch"] = 0.0
                st["bonus_minutes"] = 0
                guard.manual_unlock(st)
            else:
                return self._json(400, {"ok": False, "error": "unknown action"})
            # Bonus/parent/manual unlock that actually lifts a lock sends
            # the TV back to what was playing (and unmutes). Bonus while
            # not locked must not yank the screen away from anyone.
            if action in ("bonus", "bonus15", "parent2h", "unlock", "reset_day") \
                    and was_locked and not st.get("locked"):
                return_state = dict(st)
            # Tắt Guard while the lock page is showing = Unlock:
            # back to the pre-lock app/source + unmute. Not locked, or
            # foreground is not the lock page: never navigate.
            if action == "set_enabled" and guard.should_return_on_disable(
                    was_locked, bool(st.get("locked")),
                    bool(s.get("enabled")), st.get("current_app", "")):
                return_state = dict(st)
            STORE.save()
        if action == "lock":
            SESSIONS.revoke_all()
            ENGINE.show_lock_page()
        if return_state is not None:
            ENGINE.return_to_last_app(return_state)
        self._json(200, {"ok": True, "status": status_payload(self)})


def main():
    print(f"[tv_guard] v{guard.VERSION} listening on :{PORT}, "
          f"tv_entity={OPTIONS['tv_entity']}, ha_api={'on' if HA.enabled else 'off'}, "
          f"tv_host_port={ENGINE.host_port} ({ENGINE.host_port_source})",
          flush=True)
    threading.Thread(target=ENGINE.run, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
