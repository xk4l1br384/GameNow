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


_fault_file = None  # kept open for faulthandler, which writes to it on a hard crash


def install_crash_logging() -> None:
    """Write crashes to the log: uncaught Python errors on any thread, pywebview's own
    warnings and errors, and (via faulthandler) native crashes that kill the process."""
    import faulthandler
    import logging
    import sys
    import threading
    import traceback

    def excepthook(exc_type, exc, tb):
        write("crash: " + "".join(traceback.format_exception(exc_type, exc, tb)).rstrip())

    def thread_excepthook(args):
        name = args.thread.name if args.thread else "?"
        write(f"crash in thread {name}: " + "".join(
            traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)).rstrip())

    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook

    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s pywebview %(levelname)s: %(message)s",
                                               "%Y-%m-%d %H:%M:%S"))
        handler.setLevel(logging.WARNING)
        logging.getLogger("pywebview").addHandler(handler)
    except OSError:
        pass

    global _fault_file
    try:
        _fault_file = LOG_PATH.open("a", encoding="utf-8")
        faulthandler.enable(file=_fault_file)
    except (OSError, RuntimeError, ValueError):
        pass


HANG_DUMP_SECONDS = 30.0


def arm_hang_dump(seconds: float = HANG_DUMP_SECONDS) -> None:
    """Restart the freeze timer. If it is not restarted within `seconds`, faulthandler's own
    native thread writes every Python thread's stack to the log, even when the interpreter
    itself is stuck. The controller loop calls this about once a second, so a frozen
    GameNow leaves a record of where each thread stopped."""
    if _fault_file is None:
        return
    import faulthandler
    try:
        faulthandler.dump_traceback_later(seconds, repeat=False, file=_fault_file, exit=False)
    except (OSError, RuntimeError, ValueError):
        pass


def disarm_hang_dump() -> None:
    if _fault_file is None:
        return
    import faulthandler
    try:
        faulthandler.cancel_dump_traceback_later()
    except (OSError, RuntimeError, ValueError):
        pass
