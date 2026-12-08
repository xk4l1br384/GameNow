"""GameNow entry point: starts the launcher window.

Python owns everything that touches Windows; the screen (web/) only renders state and sends
intents back. The back end lives in `gamenow.api.Api`, which combines the pieces in
`gamenow/services/` (library, session, settings, controller input, quick menu). Names are
re-exported here so older imports keep working.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from . import config, log, system, updater, win
from .api import Api, MenuApi, PageApi  # noqa: F401  (re-exported)
from .services.common import (  # noqa: F401  (re-exported)
    BOOT_VIDEO,
    BUTTON_NAMES,
    DEFAULT_PAD_MODES,
    DESKTOP,
    INDEX_HTML,
    INPUT_LOOP_FAST,
    INPUT_LOOP_HIDDEN,
    INPUT_LOOP_MOUSE,
    INPUT_LOOP_SLOW,
    LAUNCHER_TITLE,
    MENU_BUTTONS,
    MENU_HTML,
    MENU_TITLE,
    PAD_JS,
    RECENT_COUNT,
    SPLASH_AFTER_SEEN,
    SPLASH_MAX,
    STATUS_EVERY,
    STICK_THRESHOLD,
    WATCH_EVERY,
    WEB_BUTTONS,
    WEB_DIR,
    WEB_REPEAT_DELAY,
    WEB_REPEAT_EVERY,
    WEB_SCROLL_DEADZONE,
    WEB_SCROLL_SPEED,
    _icon_data_uri,
    _stick_direction,
    arrange,
    boot_info,
    played_label,
    startup_command,
)


def main() -> None:
    import webview

    log.install_crash_logging()
    log.write(f"startup: Python running {_since_launch()} after the exe was launched")
    if updater.is_frozen():
        updater.wait_for_previous(sys.argv)
        updater.cleanup_old(Path(sys.executable))
    win.set_dpi_aware()
    system.repair_taskbar()
    import atexit
    atexit.register(system.repair_taskbar)
    api = Api()
    # A file:// URL loads the page directly. A plain path would make pywebview start its
    # built-in HTTP server on every launch.
    # Plain file URL only: WebView2 on Windows reads "?..." as part of the file name.
    api.index_url = INDEX_HTML.as_uri()
    window = webview.create_window(
        "GameNow", url=api.index_url, js_api=PageApi(api),
        fullscreen=True, on_top=True, background_color="#05070d",
    )
    api.window = window
    window.events.loaded += api.on_page_loaded
    # A persistent profile lets WebView2 reuse its data between launches instead of building
    # and deleting a private profile each time. Website sign-ins persist as a result.
    storage = config.APP_DIR / "webview"
    storage.mkdir(parents=True, exist_ok=True)
    webview.start(api.on_started, private_mode=False, storage_path=str(storage))


def _since_launch() -> str:
    """Time between the user launching the exe and Python starting. A one-file build unpacks
    itself first, in a parent process, so measure from that process when there is one."""
    try:
        import psutil
        proc = psutil.Process()
        start = proc.create_time()
        parent = proc.parent()
        if getattr(sys, "frozen", False) and parent is not None and parent.name() == proc.name():
            start = parent.create_time()
        return f"{time.time() - start:.1f}s"
    except Exception:
        return "unknown"
