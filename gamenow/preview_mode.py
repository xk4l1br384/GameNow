"""Independent ChatGPT distribution policy (legacy module name retained).

ENABLED means independent distribution, not restricted system-control preview.
Keep data, sign-in integration, supervisor, updater and phone remote isolated from
the other GameNow distribution. Interactive system controls are available.
This is not a security sandbox or a simultaneous-launch guarantee.
"""
from __future__ import annotations

import os
from pathlib import Path

ENABLED = False
TITLE = "GameNow Obsidian - ChatGPT"
# Shared installation/lifecycle integrations remain disabled. Do not conflate
# independent storage with permission to use existing interactive system controls.
BLOCKED_SETTINGS = frozenset({"startup", "update", "shell", "shell-confirm"})
# The independent launcher uses a real Exit action instead of hiding at the desktop.
BLOCKED_MENU = frozenset({"desktop"})
BLOCKED_MENU_ITEMS = BLOCKED_MENU


def app_dir() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / ("GameNow-Preview" if ENABLED else "GameNow")


def blocked_setting(action: str) -> bool:
    return ENABLED and (action in BLOCKED_SETTINGS or action.startswith(("remote", "safe-", "profile-switch:")))


def blocked_menu(action: str) -> bool:
    return ENABLED and action in BLOCKED_MENU


def check_running() -> str | None:
    """Conservative preflight: don't compete with the installed launcher or supervisor."""
    import psutil
    own = {os.getpid(), *(p.pid for p in psutil.Process().parents())}
    names = {"gamenow.exe", "gamenowsupervisor.exe", "gamenow-obsidian-preview.exe",
             "gamenow-obsidian-chatgpt.exe", "gamenow-obsidian-claude.exe"}
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if proc.info["pid"] not in own and (proc.info["name"] or "").casefold() in names:
                return "Close other GameNow builds and their supervisors before starting GameNow Obsidian - ChatGPT. Do not run it while another GameNow is your Windows shell."
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return None


def acquire_mutex():
    """Hold a per-session mutex for the lifetime of the preview process."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.CreateMutexW(None, False, r"Local\GameNow-Obsidian-Preview")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        kernel.CloseHandle(handle)
        return None
    return handle  # Windows releases it when the process exits.
