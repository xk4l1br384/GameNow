"""Windows-only plumbing: XInput, Steam registry state, window probing, login startup.

Every function degrades to a harmless no-op off Windows so the rest of the code imports anywhere.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path
from typing import NamedTuple

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

BIG_PICTURE_TITLE = "Steam Big Picture Mode"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "GameNow"


def set_dpi_aware() -> None:
    """Stop Windows bitmap-scaling the window on high-DPI displays (call before Tk starts)."""
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def open_uri(uri: str) -> None:
    os.startfile(uri)  # type: ignore[attr-defined]  # Windows only


# --- Steam state -------------------------------------------------------------------------

def _steam_reg_value(name: str):
    if not IS_WINDOWS:
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, name)
            return value
    except OSError:
        return None


def running_app_id() -> int:
    """App ID of the game Steam is currently running, or 0 when none."""
    value = _steam_reg_value("RunningAppID")
    return int(value) if isinstance(value, int) else 0


def steam_path() -> Path | None:
    value = _steam_reg_value("SteamPath")
    if not value:
        return None
    path = Path(str(value).replace("/", os.sep))
    return path if path.exists() else None


def big_picture_window_open() -> bool:
    """True while a visible Steam Big Picture window exists."""
    if not IS_WINDOWS:
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found = False

    def _cb(hwnd, _lparam):
        nonlocal found
        if user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if buf.value == BIG_PICTURE_TITLE:
                found = True
                return False  # stop enumerating
        return True

    user32.EnumWindows(enum_proc(_cb), 0)
    return found


# --- Controller (XInput) -----------------------------------------------------------------
# Steam Input exposes Steam Controller (and other pads) to Windows as XInput devices.

BUTTON = {
    "up": 0x0001, "down": 0x0002, "left": 0x0004, "right": 0x0008,
    "start": 0x0010, "back": 0x0020, "lthumb": 0x0040, "rthumb": 0x0080,
    "lb": 0x0100, "rb": 0x0200, "a": 0x1000, "b": 0x2000, "x": 0x4000, "y": 0x8000,
}


class Pad(NamedTuple):
    buttons: int
    lx: float  # -1..1
    ly: float  # -1..1, positive is up


class _Gamepad(ctypes.Structure):
    _fields_ = [
        ("wButtons", wintypes.WORD),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class _XState(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", _Gamepad)]


class Controller:
    """Reads the first connected XInput pad. Read-only: it never consumes input from games."""

    def __init__(self) -> None:
        self._xinput = None
        if IS_WINDOWS:
            for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
                try:
                    self._xinput = ctypes.WinDLL(name + ".dll")
                    break
                except OSError:
                    continue
        if self._xinput is not None:
            fn = self._xinput.XInputGetState
            fn.argtypes = [wintypes.DWORD, ctypes.POINTER(_XState)]
            fn.restype = wintypes.DWORD

    @property
    def available(self) -> bool:
        return self._xinput is not None

    def read(self) -> Pad | None:
        if self._xinput is None:
            return None
        for index in range(4):
            state = _XState()
            if self._xinput.XInputGetState(index, ctypes.byref(state)) == 0:
                g = state.Gamepad
                return Pad(g.wButtons, g.sThumbLX / 32767.0, g.sThumbLY / 32767.0)
        return None


# --- Microsoft Store apps ----------------------------------------------------------------

_PACKAGES_KEY = (r"Software\Classes\Local Settings\Software\Microsoft\Windows"
                 r"\CurrentVersion\AppModel\Repository\Packages")


def store_package_installed(family: str) -> bool:
    """True if a Store package (family name "Name_PublisherId") is installed for this user.

    Reads the per-user package repository in the registry, which is fast, instead of
    starting PowerShell for Get-AppxPackage.
    """
    if not IS_WINDOWS:
        return False
    import winreg

    name, _, publisher = family.rpartition("_")
    if not name or not publisher:
        return False
    prefix = (name + "_").lower()
    suffix = ("_" + publisher).lower()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PACKAGES_KEY) as key:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, i).lower()
                except OSError:
                    return False
                if sub.startswith(prefix) and sub.endswith(suffix):
                    return True
                i += 1
    except OSError:
        return False


def open_store_app(app_id: str) -> None:
    """Start a Store app by its AppUserModelID ("Family!AppId")."""
    open_uri(f"shell:AppsFolder\\{app_id}")


# --- Start with Windows ------------------------------------------------------------------

def startup_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, RUN_NAME)
            return True
    except OSError:
        return False


def set_startup(enabled: bool, command: str = "") -> None:
    if not IS_WINDOWS:
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
