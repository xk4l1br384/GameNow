"""One optional DWM thumbnail per open switcher. No screenshot or frame storage."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import json
import math
import os
import secrets

from . import system


class _Properties(ct.Structure):
    _fields_ = [("flags", wt.DWORD), ("destination", wt.RECT), ("source", wt.RECT),
                ("opacity", ct.c_ubyte), ("visible", wt.BOOL), ("client_only", wt.BOOL)]


def _fit(box, width, height, source):
    """Normalized WebView viewport to aspect-fitted client pixels."""
    if (not isinstance(box, list) or len(box) != 4 or
            not all(type(v) in (float, int) and 0 <= v <= 1 and math.isfinite(v) for v in box)):
        return None
    x, y, right, bottom = (round(v * n) for v, n in zip(box, (width, height, width, height)))
    sw, sh = source
    if min(sw, sh, right - x, bottom - y) <= 0:
        return None
    scale = min((right - x) / sw, (bottom - y) / sh)
    w, h = max(1, round(sw * scale)), max(1, round(sh * scale))
    x, y = (x + right - w) // 2, (y + bottom - h) // 2
    return x, y, x + w, y + h


class _Dwm:
    def __init__(self):
        dwm = ct.WinDLL("dwmapi")
        user = ct.WinDLL("user32")
        self.client = user.GetClientRect
        self.client.argtypes = [wt.HWND, ct.POINTER(wt.RECT)]
        self.minimized = user.IsIconic
        self.minimized.argtypes = [wt.HWND]
        self.register = dwm.DwmRegisterThumbnail
        self.register.argtypes = [wt.HWND, wt.HWND, ct.POINTER(wt.HANDLE)]
        self.size = dwm.DwmQueryThumbnailSourceSize
        self.size.argtypes = [wt.HANDLE, ct.POINTER(wt.SIZE)]
        self.update = dwm.DwmUpdateThumbnailProperties
        self.update.argtypes = [wt.HANDLE, ct.POINTER(_Properties)]
        self.unregister = dwm.DwmUnregisterThumbnail
        self.unregister.argtypes = [wt.HANDLE]

    def show(self, dest, src, box):
        rect, size, handle = wt.RECT(), wt.SIZE(), wt.HANDLE()
        if self.minimized(src) or not self.client(dest, ct.byref(rect)):
            return None
        if self.register(dest, src, ct.byref(handle)) != 0:
            return None
        shown = False
        try:
            if self.size(handle, ct.byref(size)) != 0:
                return None
            area = _fit(box, rect.right, rect.bottom, (size.cx, size.cy))
            if not area:
                return None
            # DWM_TNP_RECTDESTINATION | DWM_TNP_VISIBLE
            props = _Properties(flags=0x01 | 0x08, destination=wt.RECT(*area), visible=True)
            shown = self.update(handle, ct.byref(props)) == 0
            return handle if shown else None
        finally:
            if not shown:
                self.unregister(handle)


class Session:
    """Called under the menu lock. Accept only targets offered by this menu."""
    def __init__(self):
        self.token = secrets.token_hex(16)
        self.targets = {}
        self.sequence = 0
        self.dwm = self.handle = self.source = None

    def clear(self):
        if self.handle:
            handle, self.handle = self.handle, None
            self.source = None
            self.dwm.unregister(handle)

    def check_source(self):
        """Drop stale previews on the existing menu status tick."""
        if self.handle and self.source:
            hwnd, pid, started = self.source
            if (system.window_pid(hwnd) != pid or not system.pid_matches(pid, started)
                    or self.dwm.minimized(hwnd)):
                self.clear()

    def request(self, arg, destination):
        if not isinstance(arg, str) or len(arg) > 512:
            return
        try:
            data = json.loads(arg)
            if not isinstance(data, dict) or data.get("token") != self.token:
                return
            seq = data.get("seq")
            if type(seq) is not int or seq <= self.sequence:
                return
            self.sequence = seq
            self.clear()
            target = self.targets.get(data.get("id"))
            if not target:
                return
            hwnd, pid, started = target
            dest = destination()
            if (not dest or system.window_pid(dest) != os.getpid()
                    or system.window_pid(hwnd) != pid or started is None
                    or not system.pid_matches(pid, started)):
                return
            if self.dwm is None:
                self.dwm = _Dwm()
            self.handle = self.dwm.show(dest, hwnd, data.get("box"))
            if self.handle:
                self.source = target
        except (OSError, AttributeError, ValueError, TypeError, ct.ArgumentError):
            # The ordinary icon and switch action stay usable without DWM.
            return
