"""Windows-only plumbing: XInput, Steam registry state, window probing, login startup.

Every function degrades to a harmless no-op off Windows so the rest of the code imports anywhere.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import NamedTuple

from . import preview_mode

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

BIG_PICTURE_TITLE = "Steam Big Picture Mode"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "GameNow"


def child_env() -> dict:
    """Environment for programs GameNow starts.

    The one-file exe unpacks itself to a temporary folder and marks its environment so that
    a copy of itself started as a child reuses that folder. When the child outlives GameNow
    (the updated exe after an update, or anything started while GameNow is the shell), the
    folder is deleted under it and it crashes (e.g. "No module named '_cffi_backend'").
    PYINSTALLER_RESET_ENVIRONMENT makes a started GameNow unpack its own copy; the private
    markers are removed so other programs never see them."""
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("_PYI_")
           and k.upper() not in ("_MEIPASS2", "_PYI_ONEDIR_MODE", "GAMENOW_INPUT_TRACE")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def set_dpi_aware() -> None:
    """Stop Windows bitmap-scaling the window on high-DPI displays (call before Tk starts)."""
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


class ShellProcess:
    """A process started by shell_start, held by its handle (so its PID can't be reused while
    held). poll() is None while it runs, as with subprocess.Popen."""

    def __init__(self, handle: int, pid: int) -> None:
        self.handle = handle
        self.pid = pid

    def poll(self) -> int | None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        # Only WAIT_OBJECT_0 means it ended; a failed wait counts as still running (the trial's
        # time limit still applies).
        return 0 if kernel32.WaitForSingleObject(self.handle, 0) == 0 else None


def shell_start(exe: Path, args: list[str]) -> ShellProcess:
    """Start a program through the Windows shell, as double-clicking it in Explorer would, so
    Windows' checks on files from the internet (SmartScreen, Smart App Control) run and can
    show their prompt. Nothing here hides or answers that prompt. Raises OSError when the
    program doesn't start, including when the person declines the prompt.

    The started program inherits this process's environment, so the one-file markers are
    removed from it first (see child_env)."""
    for key in list(os.environ):
        if key.upper().startswith("_PYI_") or key.upper() in ("_MEIPASS2", "_PYI_ONEDIR_MODE"):
            del os.environ[key]
    os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    ctypes.WinDLL("ole32").CoInitializeEx(None, 0x2 | 0x4)   # apartment-threaded, no OLE1 DDE
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_ShellExecuteInfo)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetProcessId.argtypes = [wintypes.HANDLE]
    kernel32.GetProcessId.restype = wintypes.DWORD
    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040 | 0x00000100   # SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
    info.lpVerb = "open"
    info.lpFile = str(exe)
    info.lpParameters = subprocess.list2cmdline(args)
    info.lpDirectory = str(exe.parent)
    info.nShow = 1   # SW_SHOWNORMAL
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        code = ctypes.get_last_error()
        raise OSError(code, "Windows did not start the program"
                      + (" (the prompt was declined)" if code == 1223 else ""))
    if not info.hProcess:
        raise OSError("Windows started no process")
    return ShellProcess(info.hProcess, int(kernel32.GetProcessId(info.hProcess)))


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


def steam_running_app() -> int | None:
    """Like running_app_id, but None when Steam's value can't be read (off Windows, no key,
    a registry error), so a failed read is never taken as "no game running" (#24 Stage B)."""
    value = _steam_reg_value("RunningAppID")
    return int(value) if isinstance(value, int) else None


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
    "lb": 0x0100, "rb": 0x0200, "guide": 0x0400,
    "a": 0x1000, "b": 0x2000, "x": 0x4000, "y": 0x8000,
}

# Battery levels reported per pad (XInputGetBatteryInformation).
BATTERY_TYPES = {0: "disconnected", 1: "wired", 2: "battery", 3: "battery", 0xFF: "unknown"}
BATTERY_LEVELS = {0: "empty", 1: "low", 2: "medium", 3: "full"}


class Pad(NamedTuple):
    buttons: int
    lx: float  # -1..1
    ly: float  # -1..1, positive is up
    rx: float = 0.0
    ry: float = 0.0
    lt: float = 0.0  # 0..1
    rt: float = 0.0
    index: int = 0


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


class _XBattery(ctypes.Structure):
    _fields_ = [("BatteryType", ctypes.c_ubyte), ("BatteryLevel", ctypes.c_ubyte)]


def _axis(value: int) -> float:
    return max(-1.0, value / 32767.0)


class Controller:
    """Reads XInput pads. Read-only: it never consumes input from games.

    Uses the undocumented XInputGetStateEx (ordinal 100) when present, which also reports
    the Guide button; falls back to XInputGetState. Empty slots are rechecked only every
    couple of seconds, because polling a disconnected slot is comparatively slow.
    """

    RESCAN_EVERY = 2.0

    def __init__(self, clock=time.monotonic) -> None:
        self._xinput = None
        self._get_state = None
        self._battery = None
        self._clock = clock
        self._empty_until = [0.0] * 4
        if IS_WINDOWS:
            for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
                try:
                    self._xinput = ctypes.WinDLL(name + ".dll")
                    break
                except OSError:
                    continue
        if self._xinput is not None:
            try:
                fn = self._xinput[100]   # XInputGetStateEx: same as XInputGetState plus Guide
                self.guide = True
            except (AttributeError, OSError):
                fn = self._xinput.XInputGetState
                self.guide = False
            fn.argtypes = [wintypes.DWORD, ctypes.POINTER(_XState)]
            fn.restype = wintypes.DWORD
            self._get_state = fn
            try:
                fn = self._xinput.XInputGetBatteryInformation
                fn.argtypes = [wintypes.DWORD, ctypes.c_ubyte, ctypes.POINTER(_XBattery)]
                fn.restype = wintypes.DWORD
                self._battery = fn
            except AttributeError:
                self._battery = None
        else:
            self.guide = False

    @property
    def available(self) -> bool:
        return self._get_state is not None

    def _read_slot(self, index: int) -> Pad | None:
        now = self._clock()
        if now < self._empty_until[index]:
            return None
        state = _XState()
        if self._get_state(index, ctypes.byref(state)) != 0:
            self._empty_until[index] = now + self.RESCAN_EVERY
            return None
        g = state.Gamepad
        return Pad(g.wButtons, _axis(g.sThumbLX), _axis(g.sThumbLY), _axis(g.sThumbRX),
                   _axis(g.sThumbRY), g.bLeftTrigger / 255.0, g.bRightTrigger / 255.0, index)

    def read(self) -> Pad | None:
        """The first connected pad."""
        if self._get_state is None:
            return None
        for index in range(4):
            pad = self._read_slot(index)
            if pad is not None:
                return pad
        return None

    def read_all(self) -> list[Pad]:
        if self._get_state is None:
            return []
        return [p for p in (self._read_slot(i) for i in range(4)) if p is not None]

    def battery(self, index: int) -> str:
        """'wired', 'full', 'medium', 'low', 'empty', 'unknown' or 'disconnected'."""
        if self._battery is None:
            return "unknown"
        info = _XBattery()
        if self._battery(index, 0, ctypes.byref(info)) != 0:
            return "unknown"
        kind = BATTERY_TYPES.get(info.BatteryType, "unknown")
        if kind == "battery":
            return BATTERY_LEVELS.get(info.BatteryLevel, "unknown")
        return kind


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


def startup_value() -> str:
    """The sign-in command currently registered, or ''."""
    if not IS_WINDOWS:
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return str(winreg.QueryValueEx(key, RUN_NAME)[0])
    except OSError:
        return ""


def set_startup(enabled: bool, command: str = "") -> None:
    if preview_mode.ENABLED:
        raise OSError("Startup registration is disabled in the preview.")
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
