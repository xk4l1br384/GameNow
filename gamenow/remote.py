"""Phone remote: a small web server on the home network. A phone opens the page by scanning
the QR code in Settings; every request after that carries the pairing key from the code.

Only private-network and local addresses are answered. The key is random, kept in
remote.json next to the config, and can be replaced from Settings (which unpairs every phone).
Standard library only (http.server).
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from . import log

PORTS = range(47800, 47810)
PAGE = Path(__file__).resolve().parent / "web" / "remote.html"
MAX_BODY = 4096


def new_key() -> str:
    return secrets.token_urlsafe(16)


def load_key(path: Path) -> str:
    """The pairing key, made on first use."""
    try:
        key = json.loads(path.read_text(encoding="utf-8")).get("key")
        if isinstance(key, str) and len(key) >= 16:
            return key
    except (OSError, ValueError, AttributeError):
        pass
    return save_key(path, new_key())


def save_key(path: Path, key: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"key": key}), encoding="utf-8")
    return key


def lan_address() -> str | None:
    """This PC's address on the home network (no packet is sent to find it)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()
    return None if ip.startswith("127.") else ip


def allowed_client(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_private or ip.is_loopback or ip.is_link_local


class RemoteServer:
    """Routes: GET / (the page), GET /api/state, GET /api/library, POST /api/press,
    /api/text, /api/launch, /api/volume. `handlers` maps "METHOD /path" to a function taking
    the JSON body (dict) and returning a JSON-able answer."""

    def __init__(self, key: str, handlers: dict[str, Callable[[dict], object]], ports=None) -> None:
        self.key = key
        self.handlers = handlers
        self.ports = ports
        self.port: int | None = None
        self._server: ThreadingHTTPServer | None = None

    def start(self, host: str = "0.0.0.0") -> int | None:
        if self._server is not None:
            return self.port
        for port in (self.ports if self.ports is not None else PORTS):
            try:
                server = ThreadingHTTPServer((host, port), _handler_for(self))
            except OSError:
                continue
            server.daemon_threads = True
            self._server, self.port = server, port
            threading.Thread(target=server.serve_forever, daemon=True).start()
            log.write(f"remote: listening on port {port}")
            return port
        log.write("remote: no free port")
        return None

    def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()
            log.write("remote: stopped")

    @property
    def running(self) -> bool:
        return self._server is not None

    def url(self, ip: str) -> str:
        return f"http://{ip}:{self.port}/#k={self.key}"


def _handler_for(remote: RemoteServer):
    class Handler(BaseHTTPRequestHandler):
        server_version = "GameNow"

        def log_message(self, fmt, *args):   # quiet: the log is for problems
            pass

        def _send(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data: object) -> None:
            self._send(code, json.dumps(data).encode("utf-8"))

        def _gate(self) -> bool:
            if not allowed_client(self.client_address[0]):
                self._json(403, {"error": "Only devices on this network can use the remote."})
                return False
            return True

        def _authorised(self) -> bool:
            given = self.headers.get("X-GameNow-Key", "")
            if not hmac.compare_digest(given.encode("utf-8"), remote.key.encode("utf-8")):
                self._json(401, {"error": "Not paired. Scan the code in GameNow's Settings again."})
                return False
            return True

        def _route(self, method: str) -> None:
            if not self._gate():
                return
            path = self.path.split("?", 1)[0]
            if method == "GET" and path in ("/", "/remote"):
                try:
                    self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
                except OSError:
                    self._json(500, {"error": "page missing"})
                return
            handler = remote.handlers.get(f"{method} {path}")
            if handler is None:
                self._json(404, {"error": "not found"})
                return
            if not self._authorised():
                return
            body: dict = {}
            if method == "POST":
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    self._json(413, {"error": "too large"})
                    return
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                except ValueError:
                    self._json(400, {"error": "bad request"})
                    return
                if not isinstance(body, dict):
                    self._json(400, {"error": "bad request"})
                    return
            try:
                self._json(200, handler(body))
            except Exception as exc:   # never let a handler take the server down
                log.write(f"remote: {method} {path} failed: {exc}")
                self._json(500, {"error": "Something went wrong."})

        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

    return Handler
