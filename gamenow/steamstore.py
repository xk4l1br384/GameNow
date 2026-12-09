"""Steam store facts GameNow needs that the local Steam files don't have: whether a game
supports couch (shared/split screen) multiplayer.

Read from the store's public appdetails endpoint, one game at a time with pauses between
requests (the store limits how often it may be asked), and cached in
%APPDATA%\\GameNow\\steam_store.json so each game is looked up once (again after 90 days).
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import log

API = "https://store.steampowered.com/api/appdetails?appids={appid}&filters=categories"
# Store categories: 24 Shared/Split Screen, 37 Shared/Split Screen PvP, 39 Shared/Split Screen Co-op.
COUCH_CATEGORIES = {24, 37, 39}
RECHECK_AFTER = 90 * 86400
FAILED_RETRY = 86400        # a failed lookup is tried again after a day
PAUSE = 2.0                 # seconds between requests


def parse(appid: str, data: object) -> bool | None:
    """True/False from an appdetails answer; None when the store had nothing for the game
    (removed from sale, region locked)."""
    entry = data.get(str(appid)) if isinstance(data, dict) else None
    if not isinstance(entry, dict) or not entry.get("success"):
        return None
    details = entry.get("data")
    if not isinstance(details, dict):
        return False    # `filters=categories` with no categories gives an empty list
    ids = {c.get("id") for c in details.get("categories") or [] if isinstance(c, dict)}
    return bool(ids & COUCH_CATEGORIES)


def fetch(appid: str, timeout: float = 15) -> object:
    req = urllib.request.Request(API.format(appid=int(appid)), headers={"Accept": "application/json",
                                                                        "User-Agent": "GameNow"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:   # noqa: S310 (fixed host)
        return json.loads(resp.read().decode("utf-8"))


class StoreCache:
    """appid -> {"coop": bool | None, "at": unix seconds}."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        self._data = {str(k): v for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}

    def coop(self, appid: str) -> bool | None:
        entry = self._data.get(str(appid))
        return entry.get("coop") if entry else None

    def due(self, appid: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        entry = self._data.get(str(appid))
        if entry is None:
            return True
        wait = FAILED_RETRY if entry.get("failed") else RECHECK_AFTER
        return now - float(entry.get("at") or 0) >= wait

    def record(self, appid: str, coop: bool | None, failed: bool = False, now: float | None = None) -> None:
        entry = {"coop": coop, "at": int(time.time() if now is None else now)}
        if failed:
            entry["failed"] = True
            old = self._data.get(str(appid))
            if old is not None and not old.get("failed"):
                entry["coop"] = old.get("coop")   # keep the last good answer
        with self._lock:
            self._data[str(appid)] = entry

    def save(self) -> None:
        with self._lock:
            data = dict(self._data)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            log.write(f"steam store: could not save cache: {exc}")


def check(cache: StoreCache, appids: list[str], get=fetch, sleep=time.sleep, pause: float = PAUSE,
          on_progress=None) -> int:
    """Look up the games that are due. Returns how many games changed between co-op and not.
    Stops early on HTTP
    429 (too many requests) and leaves the rest for next time."""
    changed = 0
    for i, appid in enumerate(a for a in appids if cache.due(a)):
        if i:
            sleep(pause)
        before = cache.coop(appid)
        try:
            cache.record(appid, parse(appid, get(appid)))
        except urllib.error.HTTPError as exc:
            cache.record(appid, None, failed=True)
            if exc.code == 429:
                log.write("steam store: asked too often; trying again later")
                break
            continue
        except (OSError, ValueError, urllib.error.URLError):
            cache.record(appid, None, failed=True)
            continue
        if bool(cache.coop(appid)) != bool(before):   # only what changes the shelves
            changed += 1
            if on_progress:
                on_progress()
    cache.save()
    return changed
