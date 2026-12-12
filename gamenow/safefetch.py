"""Bounded HTTP(S) requests to public internet addresses only (standard library).

Used for podcast feeds, artwork and audio, whose addresses come from untrusted documents.

- Only http and https URLs that pass `podcasts.clean_url` (no user name or password).
- Every hop's host is resolved here and *all* of its addresses must be globally routable; the
  connection is then made to one of those checked addresses, so a second DNS answer cannot
  point it at the home network (DNS rebinding). HTTPS still verifies the certificate for the
  host name.
- Redirects are followed by hand, at most MAX_REDIRECTS, each one checked the same way.
- Timeouts on connect and on every read, and a byte cap on whole-body reads.
- System proxies are not used.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

from . import podcasts

MAX_REDIRECTS = 4
TIMEOUT = 10.0
USER_AGENT = "GameNow-Podcasts/1"


class FetchError(OSError):
    """The request was refused, failed, or the answer was unusable."""


def _resolve(host: str, port: int, resolver=socket.getaddrinfo) -> str:
    try:
        infos = resolver(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise FetchError("could not resolve the host") from exc
    addresses = []
    for info in infos:
        try:
            addresses.append(ipaddress.ip_address(info[4][0].split("%", 1)[0]))
        except (ValueError, IndexError, TypeError):
            raise FetchError("unusable address") from None
    if not addresses:
        raise FetchError("no address")
    if not all(podcasts.ip_is_public(ip) for ip in addresses):
        raise FetchError("the address is not on the public internet")
    addresses.sort(key=lambda ip: ip.version)   # IPv4 first: many home networks lack IPv6
    return str(addresses[0])


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _connection(url: str, resolver, timeout: float):
    parts = urlsplit(url)
    https = parts.scheme == "https"
    port = parts.port or (443 if https else 80)
    ip = _resolve(parts.hostname, port, resolver)
    cls = _PinnedHTTPS if https else _PinnedHTTP
    return cls(parts.hostname, port, ip, timeout)


def open_url(url: str, headers: dict | None = None, method: str = "GET", timeout: float = TIMEOUT,
             resolver=socket.getaddrinfo, connect=_connection, https_only: bool = False):
    """Open `url`, following checked redirects. Returns (response, final_url); the caller
    must close the response. Raises FetchError for refused addresses and HTTP errors.
    With https_only, the address and every redirect must be https."""
    current = podcasts.clean_url(url)
    if current is None or (https_only and urlsplit(current).scheme != "https"):
        raise FetchError("the address is not allowed")
    extra = {k: v for k, v in (headers or {}).items() if k.lower() in ("range", "accept")}
    for _ in range(MAX_REDIRECTS + 1):
        conn = connect(current, resolver, timeout)
        parts = urlsplit(current)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        try:
            conn.request(method, path, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity", **extra})
            response = conn.getresponse()
        except (OSError, http.client.HTTPException) as exc:
            conn.close()
            raise FetchError("the request failed") from exc
        if response.status in (301, 302, 303, 307, 308):
            location = response.getheader("Location") or ""
            response.close()
            conn.close()
            nxt = podcasts.clean_url(urljoin(current, location))
            if nxt is None or (https_only and urlsplit(nxt).scheme != "https"):
                raise FetchError("redirected to an address that is not allowed")
            current = nxt
            continue
        if response.status >= 400:
            status = response.status
            response.close()
            conn.close()
            error = FetchError(f"HTTP {status}")
            error.status = status
            raise error
        return response, current
    raise FetchError("too many redirects")


def fetch(url: str, max_bytes: int, timeout: float = TIMEOUT, resolver=socket.getaddrinfo,
          connect=_connection) -> bytes:
    """The whole body of `url`, at most `max_bytes` (bigger answers are refused)."""
    response, _ = open_url(url, timeout=timeout, resolver=resolver, connect=connect)
    try:
        length = response.getheader("Content-Length")
        if length and length.isdigit() and int(length) > max_bytes:
            raise FetchError("too big")
        deadline = time.monotonic() + timeout * 3   # a slow trickle is cut off too
        chunks, size = [], 0
        while True:
            try:
                chunk = response.read(64 * 1024)
            except (OSError, http.client.HTTPException) as exc:
                raise FetchError("the download failed") from exc
            if not chunk:
                return b"".join(chunks)
            size += len(chunk)
            if size > max_bytes:
                raise FetchError("too big")
            if time.monotonic() > deadline:
                raise FetchError("too slow")
            chunks.append(chunk)
    finally:
        response.close()
