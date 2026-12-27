"""Minimal LG webOS SSAP client (stdlib only) for pointer injection.

Why this exists: the webOS browser delivers no remote key to the lock
page before the first pointer click (verified on a real TV across
v0.1.5-v0.2.0). Instead of asking the parent to click, the add-on pairs
with the TV itself over SSAP and injects one pointer click into the
centre of the lock screen, which grants the page focus; remote digit
keys then land in the PIN field.

Protocol sources read while implementing (2026-12-27):
- aiowebostv (home-assistant-libs): handshake.py registration payload
  (permissions incl. CONTROL_MOUSE_AND_KEYBOARD / CONTROL_INPUT_TEXT),
  endpoints.py INPUT_SOCKET =
  "com.webos.service.networkinput/getPointerInputSocket"; connect flow
  hello -> system/getSystemInfo -> register; ws:3000 / wss:3001.
- lgtv2 (merdok/hobbyquaker) and LG Connect Apps clients: register
  {type:"register", payload:{pairingType:"PROMPT", manifest:{...},
  "client-key": ...}}; TV answers {type:"response", payload:
  {pairingType:"PROMPT"}} then {type:"registered", payload:
  {"client-key": ...}} after the on-screen prompt is accepted.
- Pointer socket frames are plain text, key:value lines ended by a
  blank line (verified 2026-12-27 in aiowebostv webos_client.py
  button/move/click/scroll, and lgtv2 getSocket send('move'/'click'/
  'scroll')): "type:button\nname:ENTER\n\n", "type:click\n\n",
  "type:move\ndx:..\ndy:..\ndown:0\n\n" (down:1 = drag),
  "type:scroll\ndx:..\ndy:..\n\n" (wheel; no down field).

Registration manifest: unsigned generic manifest first (newer webOS
blacklists the well-known signed com.lge.test certificate); if the TV
rejects it with an error, retry once with the classic signed manifest
from aiowebostv/lgtv2 for older firmware.

The client-key is a credential: callers must store it in /data only,
never log it or expose it via API.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import ssl
import struct
import time
from urllib.parse import urlparse

PERMISSIONS = [
    "LAUNCH", "LAUNCH_WEBAPP", "APP_TO_APP", "CLOSE",
    "CONTROL_AUDIO", "CONTROL_DISPLAY", "CONTROL_INPUT_JOYSTICK",
    "CONTROL_INPUT_MEDIA_PLAYBACK", "CONTROL_INPUT_TV", "CONTROL_POWER",
    "CONTROL_TV_SCREEN", "READ_APP_STATUS", "READ_CURRENT_CHANNEL",
    "READ_INPUT_DEVICE_LIST", "READ_NETWORK_STATE", "READ_RUNNING_APPS",
    "READ_TV_CHANNEL_LIST", "WRITE_NOTIFICATION_TOAST", "READ_POWER_STATE",
    "READ_COUNTRY_INFO", "CONTROL_INPUT_TEXT", "CONTROL_MOUSE_AND_KEYBOARD",
    "READ_INSTALLED_APPS", "READ_SETTINGS",
]

# Classic signed-manifest signature shipped by aiowebostv/lgtv2 (LG's
# public test certificate). Only used as a fallback for old firmware
# that rejects the unsigned manifest; newer webOS blacklists it.
_SIGNED_SIGNATURE = (
    "eyJhbGdvcml0aG0iOiJSU0EtU0hBMjU2Iiwia2V5SWQiOiJ0ZXN0LXNpZ25pbm"
    "ctY2VydCIsInNpZ25hdHVyZVZlcnNpb24iOjF9.hrVRgjCwXVvE2OOSpDZ58hR"
    "+59aFNwYDyjQgKk3auukd7pcegmE2CzPCa0bJ0ZsRAcKkCTJrWo5iDzNhMBWRy"
    "aMOv5zWSrthlf7G128qvIlpMT0YNY+n/FaOHE73uLrS/g7swl3/qH/BGFG2Hu4"
    "RlL48eb3lLKqTt2xKHdCs6Cd4RMfJPYnzgvI4BNrFUKsjkcu+WD4OO2A27Pq1n"
    "50cMchmcaXadJhGrOqH5YmHdOCj5NSHzJYrsW0HPlpuAx/ECMeIZYDh6RMqaFM"
    "2DXzdKX9NmmyqzJ3o/0lkk/N97gfVRLW5hA29yeAwaCViZNCP8iC9aO0q9fQoj"
    "oa7NQnAtw=="
)

INPUT_SOCKET_URI = "ssap://com.webos.service.networkinput/getPointerInputSocket"

# Pointer activation sequence (v0.3.1). Real-TV result for v0.3.0:
# pairing and the test click worked, but a bare move+click did NOT
# activate PIN entry — the Magic Remote pointer itself must wake up
# first (on the physical remote you roll the wheel / wave it until
# the cursor appears, then click). So mimic that: wheel scroll down
# then back up (net zero, wakes the cursor without scrolling the
# page), park in the top-left corner (move is relative, current
# position unknown), glide to near centre, small wiggle like a real
# hand, settle at the centre of a 1920x1080 screen, click, pause,
# click again. Centre of the lock screen is background above the
# bottom-anchored PIN card, and the page's click-anywhere handler
# only focuses the PIN field there, so the second click is safe.
# Each entry: (frame, pause_seconds_after).
POINTER_ACTIVATION_SEQUENCE = (
    ("type:scroll\ndx:0\ndy:1\n\n", 0.15),
    ("type:scroll\ndx:0\ndy:-1\n\n", 0.15),
    ("type:move\ndx:-10000\ndy:-10000\ndown:0\n\n", 0.12),
    ("type:move\ndx:900\ndy:480\ndown:0\n\n", 0.12),
    ("type:move\ndx:60\ndy:60\ndown:0\n\n", 0.12),
    ("type:move\ndx:25\ndy:0\ndown:0\n\n", 0.10),
    ("type:move\ndx:-25\ndy:0\ndown:0\n\n", 0.10),
    ("type:move\ndx:0\ndy:25\ndown:0\n\n", 0.10),
    ("type:move\ndx:0\ndy:-25\ndown:0\n\n", 0.15),
    ("type:click\n\n", 0.5),
    ("type:click\n\n", 0.0),
)
CENTER_CLICK_FRAMES = tuple(f for f, _ in POINTER_ACTIVATION_SEQUENCE)


def activation_log_line() -> str:
    """One-line summary of the activation sequence for the add-on
    log, so the parent can confirm what was actually sent."""
    parts = []
    for frame, _ in POINTER_ACTIVATION_SEQUENCE:
        fields = dict(line.split(":", 1) for line in
                      frame.strip().split("\n") if ":" in line)
        kind = fields.get("type", "?")
        if kind in ("move", "scroll"):
            parts.append(f"{kind}({fields.get('dx')},{fields.get('dy')})")
        else:
            parts.append(kind)
    return " ".join(parts)
ENTER_FRAME = "type:button\nname:ENTER\n\n"


class SsapError(Exception):
    """SSAP failure. Messages never contain the client-key."""


def registration_payload(client_key: str | None = None,
                         signed: bool = False) -> dict:
    manifest: dict = {
        "appVersion": "1.1",
        "manifestVersion": 1,
        "permissions": list(PERMISSIONS),
    }
    if signed:
        manifest["signatures"] = [
            {"signature": _SIGNED_SIGNATURE, "signatureVersion": 1}]
        manifest["signed"] = {
            "appId": "com.lge.test",
            "created": "20140509",
            "localizedAppNames": {"": "LG Remote App"},
            "localizedVendorNames": {"": "LG Electronics"},
            "permissions": [
                "TEST_SECURE", "CONTROL_INPUT_TEXT",
                "CONTROL_MOUSE_AND_KEYBOARD", "READ_INSTALLED_APPS",
                "READ_CURRENT_CHANNEL", "READ_RUNNING_APPS",
                "CONTROL_POWER",
            ],
            "serial": "2f930e2d2cfe083771f68e4fe7bb07",
            "vendorId": "com.lge",
        }
    payload: dict = {
        "forcePairing": False,
        "pairingType": "PROMPT",
        "manifest": manifest,
    }
    if client_key:
        payload["client-key"] = client_key
    return payload


class WebSocket:
    """Minimal RFC 6455 client: text frames, masking, ping/pong,
    fragmentation. Enough for SSAP; not a general-purpose client."""

    def __init__(self, sock: socket.socket):
        self.sock = sock
        self._buf = b""

    @classmethod
    def connect(cls, url: str, timeout: float = 8.0) -> "WebSocket":
        parsed = urlparse(url)
        if parsed.scheme not in ("ws", "wss") or not parsed.hostname:
            raise SsapError(f"bad websocket url scheme: {parsed.scheme!r}")
        host = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        raw = socket.create_connection((host, port), timeout=timeout)
        raw.settimeout(timeout)
        if parsed.scheme == "wss":
            # TV presents a self-signed certificate (LAN-only pairing,
            # same as HA/aiowebostv); identity is the pairing prompt.
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            raw = ctx.wrap_socket(raw, server_hostname=host)
            raw.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n")
        raw.sendall(request.encode())
        ws = cls(raw)
        headers = ws._read_until(b"\r\n\r\n", timeout)
        status_line = headers.split(b"\r\n", 1)[0].decode("latin1")
        if " 101" not in status_line:
            ws.close()
            raise SsapError(f"websocket upgrade refused: {status_line}")
        accept = base64.b64encode(hashlib.sha1(
            (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()
        ).digest()).decode()
        if accept.encode() not in headers:
            ws.close()
            raise SsapError("websocket upgrade: bad Sec-WebSocket-Accept")
        return ws

    def _read_until(self, marker: bytes, timeout: float) -> bytes:
        deadline = time.monotonic() + timeout
        while marker not in self._buf:
            if time.monotonic() > deadline:
                raise SsapError("websocket handshake timeout")
            chunk = self.sock.recv(4096)
            if not chunk:
                raise SsapError("websocket closed during handshake")
            self._buf += chunk
        head, self._buf = self._buf.split(marker, 1)
        return head

    def _read_exact(self, count: int) -> bytes:
        while len(self._buf) < count:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise SsapError("websocket closed by TV")
            self._buf += chunk
        data, self._buf = self._buf[:count], self._buf[count:]
        return data

    def send_text(self, text: str) -> None:
        payload = text.encode()
        mask = os.urandom(4)
        header = bytearray([0x81])  # FIN + text
        if len(payload) < 126:
            header.append(0x80 | len(payload))
        elif len(payload) < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", len(payload))
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", len(payload))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + mask + masked)

    def _send_control(self, opcode: int, payload: bytes = b"") -> None:
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(
            bytes([0x80 | opcode, 0x80 | len(payload)]) + mask + masked)

    def recv_text(self, timeout: float) -> str:
        """Next complete text message; answers pings, raises on close."""
        self.sock.settimeout(timeout)
        parts: list[bytes] = []
        while True:
            first, second = self._read_exact(2)
            fin, opcode = first & 0x80, first & 0x0F
            length = second & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._read_exact(8))[0]
            mask = self._read_exact(4) if second & 0x80 else None
            payload = self._read_exact(length) if length else b""
            if mask:
                payload = bytes(b ^ mask[i % 4]
                                for i, b in enumerate(payload))
            if opcode == 0x9:  # ping -> pong
                self._send_control(0xA, payload)
                continue
            if opcode == 0x8:
                raise SsapError("websocket closed by TV")
            if opcode in (0x1, 0x2, 0x0):
                parts.append(payload)
                if fin:
                    return b"".join(parts).decode("utf-8", "replace")

    def close(self) -> None:
        try:
            self._send_control(0x8)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class SsapClient:
    """One SSAP session: connect, register, request, pointer click."""

    def __init__(self, host: str, client_key: str | None = None,
                 connect_timeout: float = 8.0):
        self.host = (host or "").strip()
        self.client_key = client_key or None
        self.connect_timeout = connect_timeout
        self.ws: WebSocket | None = None
        self._seq = 0
        self.scheme = ""

    def _open(self) -> WebSocket:
        # Modern firmware: wss:3001 (ws:3000 may be disabled).
        # Older firmware: ws:3000 only. Try secure first.
        errors = []
        for scheme, port in (("wss", 3001), ("ws", 3000)):
            try:
                ws = WebSocket.connect(
                    f"{scheme}://{self.host}:{port}/",
                    timeout=self.connect_timeout)
                self.scheme = scheme
                return ws
            except (OSError, SsapError) as exc:
                errors.append(f"{scheme}:{port} {exc}")
        raise SsapError("cannot connect to TV SSAP (" + "; ".join(errors) + ")")

    def _send_json(self, message: dict) -> None:
        assert self.ws is not None
        self.ws.send_text(json.dumps(message))

    def _recv_json(self, timeout: float) -> dict:
        assert self.ws is not None
        try:
            return json.loads(self.ws.recv_text(timeout))
        except ValueError:
            return {}

    def connect_and_register(self, register_timeout: float = 15.0,
                             on_prompt=None, signed: bool = False) -> str:
        """Register (pairing prompt on TV if no/invalid key).

        Returns the client-key. on_prompt() fires when the TV shows
        the accept prompt so the panel can tell the parent to look.
        """
        self.ws = self._open()
        # hello + getSystemInfo before register: required by newer
        # webOS, harmless on older (aiowebostv connect flow). Both are
        # best-effort with short waits; a timeout here must not abort.
        try:
            self._send_json({"type": "hello", "id": "hello", "payload": {}})
            self._recv_json(3.0)
        except (OSError, SsapError):
            pass
        try:
            self._send_json({
                "type": "request", "id": "get_sys_info",
                "uri": "ssap://system/getSystemInfo", "payload": {}})
            self._recv_json(3.0)
        except (OSError, SsapError):
            pass
        self._send_json({
            "type": "register", "id": "register_0",
            "payload": registration_payload(self.client_key, signed=signed)})
        deadline = time.monotonic() + register_timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SsapError(
                    "pairing timed out (prompt not accepted on TV?)")
            try:
                msg = self._recv_json(remaining)
            except socket.timeout:
                raise SsapError(
                    "pairing timed out (prompt not accepted on TV?)")
            if msg.get("type") == "registered":
                key = (msg.get("payload") or {}).get("client-key")
                if key:
                    self.client_key = key
                if not self.client_key:
                    raise SsapError("registered without client-key")
                return self.client_key
            if msg.get("type") == "error":
                raise SsapError(
                    f"registration rejected: {msg.get('error', 'error')}")
            payload = msg.get("payload") or {}
            if payload.get("pairingType") == "PROMPT" and on_prompt:
                on_prompt()

    def request(self, uri: str, payload: dict | None = None,
                timeout: float = 10.0) -> dict:
        self._seq += 1
        req_id = f"req_{self._seq}"
        self._send_json({"type": "request", "id": req_id, "uri": uri,
                         "payload": payload or {}})
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SsapError(f"SSAP request timed out: {uri}")
            try:
                msg = self._recv_json(remaining)
            except socket.timeout:
                raise SsapError(f"SSAP request timed out: {uri}")
            if msg.get("id") != req_id:
                continue
            if msg.get("type") == "error":
                raise SsapError(
                    f"SSAP request failed {uri}: {msg.get('error', 'error')}")
            return msg.get("payload") or {}

    def pointer_click_center(self) -> None:
        """Wake the Magic Remote pointer and click screen centre via
        the pointer input socket (see POINTER_ACTIVATION_SEQUENCE)."""
        payload = self.request(INPUT_SOCKET_URI)
        socket_path = str(payload.get("socketPath") or "")
        if not socket_path:
            raise SsapError("TV returned no pointer socketPath")
        # Only ever connect back to the configured TV host: keep the
        # path/query from socketPath, force host (and scheme/port
        # family) to the TV we paired with.
        parsed = urlparse(socket_path)
        scheme = parsed.scheme if parsed.scheme in ("ws", "wss") \
            else (self.scheme or "wss")
        port = parsed.port or (3001 if scheme == "wss" else 3000)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        pointer = WebSocket.connect(
            f"{scheme}://{self.host}:{port}{path}",
            timeout=self.connect_timeout)
        try:
            for frame, pause in POINTER_ACTIVATION_SEQUENCE:
                pointer.send_text(frame)
                if pause:
                    time.sleep(pause)
        finally:
            pointer.close()

    def close(self) -> None:
        if self.ws:
            self.ws.close()
            self.ws = None


def _with_client(host, client_key, register_timeout, on_prompt, fn):
    """Connect+register, run fn(client), return (result, client_key).
    Unsigned manifest first; signed-manifest retry once if the TV
    rejects registration (old firmware)."""
    last_error = None
    for signed in (False, True):
        client = SsapClient(host, client_key)
        try:
            key = client.connect_and_register(
                register_timeout=register_timeout,
                on_prompt=on_prompt, signed=signed)
            return fn(client), key
        except SsapError as exc:
            last_error = exc
            if "registration rejected" not in str(exc):
                raise
        finally:
            client.close()
    raise last_error  # type: ignore[misc]


def pair(host: str, timeout: float = 90.0, on_prompt=None) -> str:
    """Pair from scratch (TV shows accept prompt). Returns client-key."""
    _, key = _with_client(host, None, timeout, on_prompt,
                          lambda client: None)
    return key


def send_center_click(host: str, client_key: str,
                      register_timeout: float = 15.0) -> str:
    """Register with stored key and run the pointer activation
    sequence ending in centre clicks. Returns the (possibly
    refreshed) client-key."""
    _, key = _with_client(
        host, client_key, register_timeout, None,
        lambda client: client.pointer_click_center())
    return key
