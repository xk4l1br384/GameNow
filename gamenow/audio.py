"""Exact master volume through the Windows Core Audio API (IAudioEndpointVolume), via ctypes.

No extra packages: the few COM calls needed are made through the interfaces' vtables.
Every function returns None (or False) when the API is not available, and callers fall
back to the media keys.
"""
from __future__ import annotations

import ctypes
import uuid

from . import log, win

STEP = 5   # percent per left/right press in the quick menu

CLSID_MMDeviceEnumerator = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
IID_IMMDeviceEnumerator = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
IID_IAudioEndpointVolume = "{5CDF2C82-841E-4546-9722-0CF74078229A}"
CLSCTX_ALL = 0x17
COINIT_MULTITHREADED = 0x0
E_RENDER, E_CONSOLE = 0, 0

# Vtable slots (IUnknown takes 0-2).
_RELEASE = 2
_GET_DEFAULT_ENDPOINT = 4       # IMMDeviceEnumerator
_ACTIVATE = 3                   # IMMDevice
_SET_LEVEL_SCALAR = 7           # IAudioEndpointVolume
_GET_LEVEL_SCALAR = 9
_SET_MUTE = 14
_GET_MUTE = 15


def stepped(level: int, delta: int, step: int = STEP) -> int:
    """The next volume after a press: snaps to the step grid first, so 37 goes to 40 or 35."""
    if delta > 0:
        nxt = (level // step + 1) * step
    elif delta < 0:
        nxt = ((level + step - 1) // step - 1) * step
    else:
        nxt = level
    return max(0, min(100, nxt))


class _GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]

    @classmethod
    def of(cls, text: str) -> "_GUID":
        g = cls()
        ctypes.memmove(g.data, uuid.UUID(text).bytes_le, 16)
        return g


def _method(ptr: ctypes.c_void_p, slot: int, *argtypes):
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
    return proto(vtable[slot])


def _release(ptr: ctypes.c_void_p) -> None:
    if ptr:
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
            ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][_RELEASE])(ptr)


class _Endpoint:
    """The default playback device's volume control, for the duration of a `with` block.
    Looked up each time so a changed default device (headset, TV) is picked up."""

    def __enter__(self):
        ole32 = ctypes.OleDLL("ole32")
        hr = ctypes.windll.ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        self._uninit = hr in (0, 1)   # S_OK / S_FALSE; RPC_E_CHANGED_MODE needs no undo
        self._ptrs = []
        enum = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(_GUID.of(CLSID_MMDeviceEnumerator)), None, CLSCTX_ALL,
                               ctypes.byref(_GUID.of(IID_IMMDeviceEnumerator)), ctypes.byref(enum))
        self._ptrs.append(enum)
        device = ctypes.c_void_p()
        _method(enum, _GET_DEFAULT_ENDPOINT, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
            enum, E_RENDER, E_CONSOLE, ctypes.byref(device))
        self._ptrs.append(device)
        volume = ctypes.c_void_p()
        _method(device, _ACTIVATE, ctypes.POINTER(_GUID), ctypes.c_uint, ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p))(
            device, ctypes.byref(_GUID.of(IID_IAudioEndpointVolume)), CLSCTX_ALL, None, ctypes.byref(volume))
        self._ptrs.append(volume)
        self.ptr = volume
        return self

    def __exit__(self, *exc):
        for ptr in reversed(self._ptrs):
            _release(ptr)
        if self._uninit:
            ctypes.windll.ole32.CoUninitialize()
        return False

    def level(self) -> int:
        value = ctypes.c_float()
        _method(self.ptr, _GET_LEVEL_SCALAR, ctypes.POINTER(ctypes.c_float))(self.ptr, ctypes.byref(value))
        return int(round(value.value * 100))

    def set_level(self, percent: int) -> None:
        _method(self.ptr, _SET_LEVEL_SCALAR, ctypes.c_float, ctypes.c_void_p)(
            self.ptr, max(0, min(100, percent)) / 100.0, None)

    def muted(self) -> bool:
        value = ctypes.c_int()
        _method(self.ptr, _GET_MUTE, ctypes.POINTER(ctypes.c_int))(self.ptr, ctypes.byref(value))
        return bool(value.value)

    def set_muted(self, muted: bool) -> None:
        _method(self.ptr, _SET_MUTE, ctypes.c_int, ctypes.c_void_p)(self.ptr, int(muted), None)


_warned = False


def _call(fn):
    global _warned
    if not win.IS_WINDOWS:
        return None
    try:
        with _Endpoint() as ep:
            return fn(ep)
    except (OSError, AttributeError, ValueError) as exc:
        if not _warned:   # once is enough; the media keys take over
            log.write(f"audio: volume control unavailable: {exc}")
            _warned = True
        return None


def get() -> dict | None:
    """{'level': 0-100, 'muted': bool} for the default playback device, or None."""
    return _call(lambda ep: {"level": ep.level(), "muted": ep.muted()})


def change(delta: int) -> dict | None:
    """Move the volume one step up (delta > 0) or down, unmuting on the way up."""
    def go(ep):
        level = stepped(ep.level(), delta)
        ep.set_level(level)
        if delta > 0 and ep.muted():
            ep.set_muted(False)
        return {"level": level, "muted": ep.muted()}
    return _call(go)


def toggle_mute() -> dict | None:
    def go(ep):
        ep.set_muted(not ep.muted())
        return {"level": ep.level(), "muted": ep.muted()}
    return _call(go)
