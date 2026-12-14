"""Global hotkey that brings GameNow back while a game is running (Windows only)."""
from __future__ import annotations

import threading

from . import win

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_G = 0x47
WM_HOTKEY = 0x0312
HOTKEY_ID = 1
RECALL_LABEL = "Ctrl+Alt+G: bring GameNow back"


class RecallHotkey:
    """Registers Ctrl+Alt+G on its own thread (Windows needs a message loop for hotkeys).

    The UI polls consume(); it never touches Tk from this thread.
    """

    def __init__(self) -> None:
        self._pressed = threading.Event()
        self.registered = False
        if win.IS_WINDOWS:
            threading.Thread(target=self._loop, daemon=True).start()

    def request(self) -> None:
        """Ask the input loop to bring GameNow back (same signal as the hotkey)."""
        self._pressed.set()

    def consume(self) -> bool:
        if self._pressed.is_set():
            self._pressed.clear()
            return True
        return False

    def _loop(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        self.registered = bool(user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_G))
        if not self.registered:
            return  # another app already owns the combination
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                self._pressed.set()
