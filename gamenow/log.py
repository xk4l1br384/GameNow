"""Append-only log at %APPDATA%\\GameNow\\gamenow.log. Used to diagnose icons, launches and the page."""
from __future__ import annotations

import time

from . import config

LOG_PATH = config.APP_DIR / "gamenow.log"


def write(message: str) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass
