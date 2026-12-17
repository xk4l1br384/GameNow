"""Bounded, read-only access to a Steam account's owned games."""
from __future__ import annotations

import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

HOST = "api.steampowered.com"
ENDPOINT = f"https://{HOST}/IPlayerService/GetOwnedGames/v1/"
MAX_BYTES = 4 * 1024 * 1024
MAX_GAMES = 20000
TIMEOUT = 10


class CatalogError(Exception):
    """An intentionally credential-free error suitable for presentation to a user."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_account(steamid, key):
    if not isinstance(steamid, str) or not re.fullmatch(r"7656119[0-9]{10}", steamid):
        raise CatalogError("invalid_account")
    if not isinstance(key, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", key):
        raise CatalogError("invalid_key")


def parse_payload(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("response"), dict):
        raise CatalogError("invalid_response")
    response = payload["response"]
    count = response.get("game_count")
    if type(count) is not int or count < 0 or count > MAX_GAMES:
        raise CatalogError("ambiguous_empty" if not response else "invalid_response")
    games = response.get("games", [] if count == 0 else None)
    if not isinstance(games, list) or len(games) != count:
        raise CatalogError("invalid_response")
    result, seen = [], set()
    for game in games:
        if not isinstance(game, dict):
            raise CatalogError("invalid_response")
        appid, name = game.get("appid"), game.get("name")
        if type(appid) is not int or not 0 < appid <= 0xffffffff or not isinstance(name, str) or not name.strip() or len(name) > 512:
            raise CatalogError("invalid_response")
        if appid not in seen:
            result.append({"appid": appid, "name": name.strip()})
            seen.add(appid)
    return result


def fetch(steamid, key, opener=None):
    validate_account(steamid, key)
    query = urllib.parse.urlencode({"key": key, "steamid": steamid, "include_appinfo": 1, "include_played_free_games": 1})
    request = urllib.request.Request(ENDPOINT + "?" + query, headers={"Accept": "application/json"})
    # The endpoint is fixed in this module. No redirect is followed, including same-host redirects.
    if urllib.parse.urlsplit(request.full_url).hostname != HOST:
        raise CatalogError("invalid_host")
    opener = opener or urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise CatalogError("too_large")
        return parse_payload(json.loads(raw.decode("utf-8")))
    except urllib.error.HTTPError as exc:
        raise CatalogError("unauthorized" if exc.code in (401, 403) else "rate_limited" if exc.code == 429 else "server_error" if 500 <= exc.code <= 599 else "http_error") from None
    except (urllib.error.URLError, TimeoutError, socket.timeout, OSError):
        raise CatalogError("offline") from None
    except (ValueError, UnicodeDecodeError):
        raise CatalogError("invalid_response") from None

# The integration uses a separate per-profile file, never the launcher config or exports.
# The file contains only DPAPI-encrypted credentials and a validated catalog snapshot.
import threading
import time
from contextlib import nullcontext
from pathlib import Path
from . import safeio, secret

STALE_SECONDS = 12 * 60 * 60
BACKOFF_INITIAL = 60
BACKOFF_MAX = 60 * 60


class CatalogStore:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._generation = 0
        self._error = None
        self._backoff_failures = 0
        self._retry_at = 0.0
        self._auto_inflight = False

    def _reset_backoff(self):
        self._backoff_failures = 0
        self._retry_at = 0.0

    @staticmethod
    def _protect(value):
        protected = secret.protect(value)
        if not protected or not protected.startswith(secret.PREFIX) or secret.reveal(protected) != value:
            raise CatalogError("secure_storage_unavailable")
        return protected

    def _read(self):
        data, status = safeio.read_json(self.path)
        if status != safeio.OK or not isinstance(data, dict):
            return None
        if not all(isinstance(data.get(k), str) and data[k].startswith(secret.PREFIX) for k in ("account", "key")):
            return None
        account, key = secret.reveal(data["account"]), secret.reveal(data["key"])
        try:
            validate_account(account, key)
            games = parse_payload({"response": {"game_count": len(data["games"]), "games": data["games"]}})
            synced = data["synced"]
            if type(synced) not in (int, float) or not 0 < synced <= time.time() + 300:
                return None
        except (CatalogError, KeyError, TypeError):
            return None
        return data, account, key, games, synced

    def status(self):
        with self._lock:
            current = self._read()
            if not current:
                return {"connected": False, "error": self._error}
            _, account, _, games, synced = current
            return {"connected": True, "account": account, "lastSync": synced,
                    "stale": bool(self._error) or time.time() - synced >= STALE_SECONDS,
                    "count": len(games), "error": self._error}

    def games(self):
        with self._lock:
            current = self._read()
            return list(current[3]) if current else []

    def connect(self, account, key, expected_generation=None, commit_lock=None, on_commit=None):
        validate_account(account, key)
        protected_account, protected_key = self._protect(account), self._protect(key)
        with self._lock:
            generation = self._generation
            if expected_generation is not None and generation != expected_generation:
                raise CatalogError("cancelled")
        games = fetch(account, key)
        with commit_lock if commit_lock is not None else nullcontext():
            with self._lock:
                if generation != self._generation:
                    raise CatalogError("cancelled")
                safeio.write_json(self.path, {"account": protected_account, "key": protected_key,
                                              "games": games, "synced": time.time()})
                self._generation += 1
                self._error = None
                self._reset_backoff()
                if on_commit:
                    on_commit()
        return self.status()

    def refresh(self, automatic=False):
        with self._lock:
            current = self._read()
            if not current:
                raise CatalogError("not_connected")
            if automatic and (self._auto_inflight or time.monotonic() < self._retry_at):
                raise CatalogError("backoff")
            if automatic:
                self._auto_inflight = True
            data, account, key, _, _ = current
            generation = self._generation
        try:
            try:
                games = fetch(account, key)
            except CatalogError as exc:
                with self._lock:
                    if generation == self._generation:
                        self._error = exc.code
                        if exc.code in ("offline", "rate_limited", "server_error"):
                            self._backoff_failures += 1
                            delay = min(BACKOFF_MAX, BACKOFF_INITIAL * (2 ** min(self._backoff_failures - 1, 16)))
                            self._retry_at = time.monotonic() + delay
                raise
            with self._lock:
                if generation != self._generation:
                    raise CatalogError("cancelled")
                data.update(games=games, synced=time.time())
                safeio.write_json(self.path, data)
                self._generation += 1
                self._error = None
                self._reset_backoff()
            return self.status()
        finally:
            if automatic:
                with self._lock:
                    self._auto_inflight = False

    def cancel_pending(self):
        with self._lock:
            self._generation += 1

    def disconnect(self):
        with self._lock:
            self._generation += 1
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                raise CatalogError("disconnect_failed") from None
            self._error = None
            self._reset_backoff()


def owned_not_installed(games, installed_appids, hidden_appids=()):
    """Return catalog-only records, comparing Steam IDs numerically without changing inputs."""
    def numeric(value):
        if type(value) is int:
            return value if 0 < value <= 0xffffffff else None
        if isinstance(value, str) and re.fullmatch(r"[0-9]{1,10}", value):
            number = int(value)
            return number if 0 < number <= 0xffffffff else None
        return None
    excluded = {numeric(value) for value in (*installed_appids, *hidden_appids)}
    return [dict(game) for game in games if numeric(game.get("appid")) is not None
            and numeric(game["appid"]) not in excluded]
