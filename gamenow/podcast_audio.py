"""A loopback relay for the podcast player's audio.

The launcher page plays podcasts in an <audio> element, but it is never given the episode's
real address: it gets http://127.0.0.1:<port>/a/<token>, where the token is random and names
only the episode playing now. This relay fetches the audio through `safefetch` (public
addresses only, redirects checked, no credentials) and passes through only Range requests, so
seeking works where the podcast host supports it.

- Listens on 127.0.0.1 only, on a port Windows picks, started on first use.
- Answers only the current token; a new episode (or stop) makes older tokens 404 at once,
  and a stream in progress stops at its next chunk.
- Checks the Host header against its own address (no DNS rebinding from web pages).
- Passes through audio content types only. Logs nothing about the episode.
"""
from __future__ import annotations

import http.client
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import log, safefetch

CHUNK = 64 * 1024
CONTENT_TYPES = ("audio/", "application/octet-stream", "binary/octet-stream", "video/mp4", "application/ogg")


class AudioRelay:
    def __init__(self, opener=safefetch.open_url) -> None:
        self._open = opener
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._token: str | None = None
        self._url: str | None = None

    # --- control -------------------------------------------------------------------------------

    def serve(self, url: str) -> str:
        """Make `url` the only thing the relay plays; returns the address for the page."""
        with self._lock:
            if self._server is None:
                self._server = _Server(("127.0.0.1", 0), _Handler)
                self._server.relay = self
                threading.Thread(target=self._server.serve_forever, name="podcast-relay", daemon=True).start()
            self._token = secrets.token_urlsafe(24)
            self._url = url
            return f"http://127.0.0.1:{self._server.server_address[1]}/a/{self._token}"

    def revoke(self) -> None:
        with self._lock:
            self._token = self._url = None

    def close(self) -> None:
        with self._lock:
            server, self._server = self._server, None
            self._token = self._url = None
        if server is not None:
            server.shutdown()
            server.server_close()

    def _current(self, path: str) -> tuple[str, str] | None:
        with self._lock:
            if self._token and path == f"/a/{self._token}":
                return self._token, self._url
        return None

    def _still(self, token: str) -> bool:
        with self._lock:
            return self._token == token

    @property
    def port(self) -> int | None:
        with self._lock:
            return self._server.server_address[1] if self._server else None


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    relay: AudioRelay


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:   # nothing about episodes goes to the log
        pass

    def do_HEAD(self) -> None:
        self._relay(head=True)

    def do_GET(self) -> None:
        self._relay(head=False)

    def _refuse(self, status: int) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def _relay(self, head: bool) -> None:
        relay = self.server.relay
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}",):
            return self._refuse(403)
        current = relay._current(self.path)
        if current is None:
            return self._refuse(404)
        token, url = current
        headers = {}
        if self.headers.get("Range"):
            headers["Range"] = self.headers["Range"][:100]
        try:
            upstream, _ = relay._open(url, headers=headers, method="HEAD" if head else "GET")
        except OSError as exc:
            log.write(f"podcasts: audio unavailable ({type(exc).__name__})")
            return self._refuse(502)
        try:
            kind = (upstream.getheader("Content-Type") or "application/octet-stream").split(";")[0].strip().lower()
            if not kind.startswith(CONTENT_TYPES):
                return self._refuse(415)
            self.send_response(206 if upstream.status == 206 else 200)
            self.send_header("Content-Type", kind)
            for name in ("Content-Length", "Content-Range", "Accept-Ranges"):
                value = upstream.getheader(name)
                if value:
                    self.send_header(name, value)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            if head:
                return
            while relay._still(token):
                try:
                    chunk = upstream.read(CHUNK)
                except (OSError, http.client.HTTPException):
                    break
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass   # the player let go (seek, pause or a new episode)
        finally:
            self.close_connection = True
            upstream.close()
