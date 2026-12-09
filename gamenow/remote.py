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

from . import log, safeio, secret

PORTS = range(47800, 47810)
MAX_CONNECTIONS = 16
REQUEST_TIMEOUT = 10        # seconds a connection may sit idle or trickle a request
NETWORK_RECHECK = 60        # seconds between looking up the home network again
PAGE = Path(__file__).resolve().parent / "web" / "remote.html"
MAX_BODY = 4096


def new_key() -> str:
    return secrets.token_urlsafe(16)


def load_key(path: Path) -> str:
    """The pairing key, made on first use."""
    try:
        key = secret.reveal(json.loads(path.read_text(encoding="utf-8")).get("key"))
        if isinstance(key, str) and len(key) >= 16:
            if not path.read_text(encoding="utf-8").count(secret.PREFIX):
                save_key(path, key)   # stored as plain text by an older version: encrypt it now
            return key
    except (OSError, ValueError, AttributeError):
        pass
    return save_key(path, new_key())


def save_key(path: Path, key: str) -> str:
    safeio.write_json(path, {"key": secret.protect(key)})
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


def home_networks(lan_ip: str | None = None, interfaces=None) -> list:
    """The network(s) of the adapter that leads to the router (the one lan_address() finds),
    e.g. 192.168.1.0/24. Other adapters (Hyper-V, WSL, a VPN) are left out, so their
    machines cannot reach the remote even with private addresses. Empty when unknown."""
    lan_ip = lan_ip if lan_ip is not None else lan_address()
    if not lan_ip:
        return []
    if interfaces is None:
        try:
            import psutil
            interfaces = psutil.net_if_addrs()
        except Exception:
            return []
    found = []
    for addrs in interfaces.values():
        for addr in addrs:
            if getattr(addr, "address", None) == lan_ip and getattr(addr, "netmask", None):
                try:
                    found.append(ipaddress.ip_network(f"{lan_ip}/{addr.netmask}", strict=False))
                except ValueError:
                    pass
    return found


def allowed_client(address: str, networks: list | None = None) -> bool:
    """Loopback, plus the home network when it is known (`networks`); without it, any
    private address (the best that can be done)."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return True
    if networks:
        return any(ip.version == net.version and ip in net for net in networks)
    return ip.is_private or ip.is_link_local


class _Server(ThreadingHTTPServer):
    """At most MAX_CONNECTIONS requests at once; more are closed straight away."""
    daemon_threads = True

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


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
        self._networks: tuple[float, list] = (0.0, [])

    def networks(self) -> list:
        """The home network, looked up at most once a minute (the PC may change networks)."""
        import time
        at, nets = self._networks
        if time.monotonic() - at > NETWORK_RECHECK:
            nets = home_networks()
            self._networks = (time.monotonic(), nets)
        return nets

    def start(self, host: str = "0.0.0.0") -> int | None:
        if self._server is not None:
            return self.port
        for port in (self.ports if self.ports is not None else PORTS):
            try:
                server = _Server((host, port), _handler_for(self))
            except OSError:
                continue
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
        timeout = REQUEST_TIMEOUT   # an idle or slow connection is dropped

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
            if not allowed_client(self.client_address[0], remote.networks()):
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
                raw_length = (self.headers.get("Content-Length") or "0").strip()
                if not raw_length.isdigit():
                    self._json(400, {"error": "bad request"})
                    return
                length = int(raw_length)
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
