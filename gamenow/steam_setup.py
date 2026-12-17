"""Short-lived, single-use LAN setup for Steam credentials."""
import hmac
import ipaddress
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from . import qr, remote, steam_catalog

TTL = 300
PAGE = b'''<!doctype html><html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Steam Library setup</title><style>body{font:18px system-ui;background:#17191f;color:#fff;max-width:32em;margin:2em auto;padding:0 1em}label,input,button{display:block;width:100%;box-sizing:border-box}input,button{font:inherit;padding:.7em;margin:.5em 0 1em}a{color:#8fcaff}</style><h1>Connect Steam Library</h1><p>Enter your SteamID64 and Steam Web API key. This connection is sent over your local network without encryption; use a trusted network.</p><form method="post"><label>SteamID64<input name="account" inputmode="numeric" autocomplete="off" required></label><label>Steam Web API key<input name="key" type="password" autocomplete="off" required></label><p>Get a key from <a href="https://steamcommunity.com/dev/apikey" rel="noreferrer">Steam's Web API key page</a>.</p><button>Connect</button></form></html>'''


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, *args):
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(*args)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        pass  # Never print request paths or credentials.


class Setup:
    def __init__(self, store, address=None, ttl=TTL):
        self.store = store
        self.lock = threading.RLock()
        self.state = 'waiting'
        self.token = secrets.token_urlsafe(24)
        self.deadline = time.monotonic() + ttl
        address = address or remote.lan_address()
        try:
            ip = ipaddress.ip_address(address)
            if ip.version != 4 or not ip.is_private:
                raise ValueError()
        except ValueError:
            raise OSError('LAN unavailable') from None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(5)

            def log_message(self, *args):
                pass

            def valid(self):
                with owner.lock:
                    return (owner.state == 'waiting' and time.monotonic() < owner.deadline
                            and hmac.compare_digest(self.path, '/setup/' + owner.token))

            def reply(self, status, body):
                self.send_response(status)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.reply(200, PAGE) if self.valid() else self.reply(404, b'Not found')

            def do_POST(self):
                if not self.valid():
                    return self.reply(404, b'Not found')
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if length < 1 or length > 1024 or self.headers.get_content_type() != 'application/x-www-form-urlencoded':
                        raise ValueError()
                    fields = parse_qs(self.rfile.read(length).decode('utf-8'), strict_parsing=True, max_num_fields=2)
                    if set(fields) != {'account', 'key'} or any(len(v) != 1 for v in fields.values()):
                        raise ValueError()
                    account, key = fields['account'][0], fields['key'][0]
                    steam_catalog.validate_account(account, key)
                except (ValueError, UnicodeError, steam_catalog.CatalogError):
                    return self.reply(400, b'Invalid credentials. Check your SteamID64 and key and try again.')
                with owner.lock:
                    if not self.valid():
                        return self.reply(404, b'Not found')
                    owner.state = 'submitting'
                    owner.token = ''
                    with owner.store._lock:
                        generation = owner.store._generation
                try:
                    owner.store.connect(account, key, expected_generation=generation,
                                        commit_lock=owner.lock, on_commit=lambda: setattr(owner, 'state', 'complete'))
                except Exception:
                    with owner.lock:
                        if owner.state == 'submitting':
                            owner.state = 'failed'
                    self.reply(400, b'Connection failed. Start setup again on GameNow.')
                else:
                    self.reply(200, b'Steam Library connected. You can close this page.')
                finally:
                    owner.timer.cancel()
                    owner.stop_server()

        self.server = _Server((address, 0), Handler)
        self.server.daemon_threads = True
        self.url = f'http://{address}:{self.server.server_port}/setup/{self.token}'
        self.svg = qr.svg(self.url)
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()
        self.timer = threading.Timer(ttl, self.expire)
        self.timer.daemon = True
        self.timer.start()

    def _serve(self):
        try:
            self.server.serve_forever(poll_interval=.1)
        finally:
            self.server.server_close()

    def stop_server(self):
        threading.Thread(target=self.server.shutdown, daemon=True).start()

    def cancel(self, state='cancelled'):
        with self.lock:
            if self.state in ('waiting', 'submitting'):
                submitting = self.state == 'submitting'
                self.state = state
                self.token = ''
                if submitting:
                    self.store.cancel_pending()
        self.timer.cancel()
        self.stop_server()

    def expire(self):
        self.cancel('expired')

    def status(self):
        with self.lock:
            return self.state
