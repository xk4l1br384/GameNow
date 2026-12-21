"""Isolated GameNow Obsidian Preview distribution policy.

ENABLED means independent distribution, not restricted system-control preview.
Keep data, sign-in integration, supervisor, updater and phone remote isolated from
the other GameNow distribution. Interactive system controls are available.
This is not a security sandbox or a simultaneous-launch guarantee.
"""
from __future__ import annotations

import os
from pathlib import Path

ENABLED = False
TITLE = "GameNow Obsidian Preview"
# Shared installation/lifecycle integrations remain disabled. Do not conflate
# independent storage with permission to use existing interactive system controls.
BLOCKED_SETTINGS = frozenset({"startup", "update", "shell", "shell-confirm"})
# The independent launcher uses a real Exit action instead of hiding at the desktop.
BLOCKED_MENU = frozenset({"desktop"})
BLOCKED_MENU_ITEMS = BLOCKED_MENU


TEST_PROFILES = ("test-stable", "test-preview")


def test_profile() -> str:
    """"test-stable" or "test-preview" in a disposable test package, otherwise ""."""
    from . import build_info
    profile = getattr(build_info, "TEST_PROFILE", "")
    return profile if ENABLED and profile in TEST_PROFILES else ""


def app_dir() -> Path:
    name = "GameNow-Preview" if ENABLED else "GameNow"
    if test_profile():
        name += "-" + test_profile()   # e.g. GameNow-Preview-test-stable: its own settings and library
    return Path(os.environ.get("APPDATA") or Path.home()) / name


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
                return f"Close other GameNow builds and their supervisors before starting {TITLE}. Do not run it while another GameNow is your Windows shell."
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


# --- single instance: a second launch asks the running one to come forward -------------------
# The running process owns a hidden message-only window (created right after the mutex, so a
# second launch never races the real launcher window or PyInstaller's onefile parent/child
# start). A second launch posts a registered window message to it and exits quietly.
RESTORE_MESSAGE = "GameNow-Obsidian-Preview-Restore"
RESTORE_CLASS = "GameNowObsidianPreviewRestore"
_restore_callback = None
_restore_pending = False
_restore_keepalive: list = []


def set_restore_handler(callback) -> None:
    """Called by the app once its window exists; replays a request that arrived earlier."""
    global _restore_callback, _restore_pending
    _restore_callback = callback
    if _restore_pending:
        _restore_pending = False
        # Off the caller's thread: bring_forward may block on the window, and the caller is startup.
        import threading
        threading.Thread(target=_fire_restore, daemon=True).start()


def _fire_restore() -> None:
    global _restore_pending
    callback = _restore_callback
    if callback is None:
        _restore_pending = True   # the window is not up yet; replayed by set_restore_handler
        return
    try:
        callback()
    except Exception:
        pass


def start_restore_listener() -> bool:
    """Run a message-only window on a daemon thread that turns the restore message into a callback."""
    import ctypes
    import threading
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    lresult = ctypes.c_ssize_t
    proc_type = ctypes.WINFUNCTYPE(lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = lresult
    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wintypes.UINT
    message = user32.RegisterWindowMessageW(RESTORE_MESSAGE)
    ready = threading.Event()
    ok = []

    class WNDCLASS(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", proc_type), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    def wnd_proc(hwnd, msg, wparam, lparam):
        if msg == message:
            threading.Thread(target=_fire_restore, daemon=True).start()   # never block the pump
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    callback = proc_type(wnd_proc)
    _restore_keepalive.append(callback)

    def pump():
        kernel.GetModuleHandleW.restype = wintypes.HINSTANCE
        kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                           wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
        instance = kernel.GetModuleHandleW(None)
        cls = WNDCLASS()
        cls.lpfnWndProc = callback
        cls.hInstance = instance
        cls.lpszClassName = RESTORE_CLASS
        user32.RegisterClassW(ctypes.byref(cls))
        hwnd = user32.CreateWindowExW(0, RESTORE_CLASS, RESTORE_CLASS, 0, 0, 0, 0, 0,
                                      wintypes.HWND(-3), None, instance, None)   # HWND_MESSAGE
        if hwnd:
            try:   # let an instance at another integrity level (elevated vs not) deliver the message
                user32.ChangeWindowMessageFilterEx(hwnd, message, 1, None)   # MSGFLT_ALLOW
            except Exception:
                pass
        ok.append(bool(hwnd))
        ready.set()
        if not hwnd:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    threading.Thread(target=pump, name="restore-listener", daemon=True).start()
    ready.wait(2)
    return bool(ok and ok[0])


def request_restore(timeout: float = 3.0) -> bool:
    """Ask the already-running instance to come forward. Retries briefly in case its listener
    window is not created yet. The listener starts right after the mutex, so the gap is the
    first instance's own startup before that point; 3s covers a slow cold start."""
    import ctypes
    import time
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wintypes.UINT
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowExW.restype = wintypes.HWND
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL
    message = user32.RegisterWindowMessageW(RESTORE_MESSAGE)
    deadline = time.monotonic() + timeout
    while True:
        hwnd = user32.FindWindowExW(wintypes.HWND(-3), None, RESTORE_CLASS, None)
        if hwnd and user32.PostMessageW(hwnd, message, 0, 0):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
