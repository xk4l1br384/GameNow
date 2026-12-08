"""Starting tiles and deciding when the launcher may reappear."""
from __future__ import annotations

import ntpath
import os
import subprocess
import time
from typing import Callable, Iterable

from . import config, win

BIG_PICTURE_URI = "steam://open/bigpicture"
GRACE_SECONDS = 4.0          # game must stay gone this long before GameNow returns (covers launcher hand-offs)
PROGRAM_SCAN_INTERVAL = 1.0  # how often the process list is rescanned
START_SLACK = 5.0            # processes created this close to launch time still count


class RunWatch:
    """Tracks one launched item.

    poll() turns True once the item has been seen running and has then stayed stopped for
    GRACE_SECONDS, or if it never appeared within `appear_timeout` seconds (so the launcher
    can never get stuck hidden).
    """

    def __init__(self, is_running: Callable[[], bool], appear_timeout: float,
                 clock: Callable[[], float] = time.monotonic, grace: float = GRACE_SECONDS) -> None:
        self._is_running = is_running
        self._timeout = appear_timeout
        self._clock = clock
        self._grace = grace
        self._started_at = clock()
        self._seen = False
        self._gone_since: float | None = None

    def poll(self) -> bool:
        now = self._clock()
        if self._is_running():
            self._seen = True
            self._gone_since = None
            return False
        if self._seen:
            if self._gone_since is None:
                self._gone_since = now
            return now - self._gone_since >= self._grace
        return now - self._started_at >= self._timeout


def _norm(path: str) -> str:
    return ntpath.normcase(ntpath.normpath(path))


def _psutil_processes() -> Iterable[dict]:
    import psutil  # bundled into the exe; only needed when a program tile is running

    for proc in psutil.process_iter(["pid", "exe", "create_time"]):
        yield proc.info


def program_probe(pid: int, exe_path: str, started_at: float,
                  processes: Callable[[], Iterable[dict]] = _psutil_processes,
                  clock: Callable[[], float] = time.time,
                  interval: float = PROGRAM_SCAN_INTERVAL) -> Callable[[], bool]:
    """Probe for a program tile: running if the launched process is alive, or if any process
    started since launch runs from the same folder. That covers launcher stubs that start
    the real game and then exit."""
    folder = _norm(ntpath.dirname(exe_path)) + "\\"
    cache: dict = {"at": None, "value": False}

    def probe() -> bool:
        now = clock()
        if cache["at"] is not None and now - cache["at"] < interval:
            return cache["value"]
        value = False
        for info in processes():
            if info.get("pid") == pid:
                value = True
                break
            exe = info.get("exe")
            created = info.get("create_time") or 0.0
            if exe and created >= started_at - START_SLACK and _norm(exe).startswith(folder):
                value = True
                break
        cache["at"] = now
        cache["value"] = value
        return value

    return probe


def launch(tile: config.Tile) -> tuple[Callable[[], bool], float]:
    """Start a tile. Returns (is_running probe, seconds to wait for it to appear).

    Raises OSError/ValueError if it cannot be started.
    """
    if tile.kind == config.BIG_PICTURE:
        win.open_uri(BIG_PICTURE_URI)
        return win.big_picture_window_open, 60.0

    if tile.kind == config.STEAM:
        appid = int(tile.target)
        win.open_uri(f"steam://rungameid/{appid}")
        # Steam may need to start first, and may show an update or launch dialog.
        return (lambda: win.running_app_id() == appid), 120.0

    if tile.kind == config.PROGRAM:
        if not os.path.isfile(tile.target):
            raise FileNotFoundError(f"File not found: {tile.target}")
        started_at = time.time()
        proc = subprocess.Popen([tile.target], cwd=os.path.dirname(tile.target) or None)
        return program_probe(proc.pid, tile.target, started_at), 20.0

    raise ValueError(f"unknown tile kind: {tile.kind!r}")
