"""Starting tiles and deciding when the launcher may reappear."""
from __future__ import annotations

import os
import subprocess
import time
from typing import Callable

from . import config, win

BIG_PICTURE_URI = "steam://open/bigpicture"


class RunWatch:
    """Tracks one launched item.

    finished() turns True once the item has been seen running and then stopped, or if it
    never appeared within `appear_timeout` seconds (so the launcher can never get stuck hidden).
    """

    def __init__(self, is_running: Callable[[], bool], appear_timeout: float,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._is_running = is_running
        self._timeout = appear_timeout
        self._clock = clock
        self._started_at = clock()
        self._seen = False

    def poll(self) -> bool:
        if self._is_running():
            self._seen = True
            return False
        if self._seen:
            return True
        return self._clock() - self._started_at >= self._timeout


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
        proc = subprocess.Popen([tile.target], cwd=os.path.dirname(tile.target) or None)
        return (lambda: proc.poll() is None), 10.0

    raise ValueError(f"unknown tile kind: {tile.kind!r}")
