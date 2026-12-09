"""Bluetooth: the paired devices and whether each is connected (Windows' Bluetooth API,
read-only). Pairing a new device happens in Windows' own Bluetooth page, which GameNow
opens with the controller working as a mouse: pairing needs Windows Runtime APIs (and
sometimes a PIN confirmation dialog) that GameNow does not drive itself."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from . import log, win

SETTINGS_URI = "ms-settings:bluetooth"

# Class of Device: major class in bits 8-12, minor class in bits 2-7.
_MAJOR = {1: "computer", 2: "phone", 4: "audio", 5: "input", 6: "imaging", 7: "wearable", 8: "toy"}
_AUDIO_MINOR = {1: "headset", 2: "headset", 4: "microphone", 5: "speaker", 6: "headphones",
                7: "speaker", 10: "speaker", 11: "tv", 12: "tv"}


def device_kind(cod: int) -> str:
    """'controller', 'keyboard', 'mouse', 'headset', 'headphones', 'speaker', 'phone', ... or
    'other', from a Bluetooth Class of Device."""
    major = (cod >> 8) & 0x1F
    minor = (cod >> 2) & 0x3F
    if major == 5:                      # peripheral
        if (minor & 0x0F) in (1, 2):    # joystick, gamepad
            return "controller"
        if minor & 0x10 and minor & 0x20:
            return "keyboard"           # combo keyboard + pointer
        if minor & 0x10:
            return "keyboard"
        if minor & 0x20:
            return "mouse"
        return "input"
    if major == 4:
        return _AUDIO_MINOR.get(minor, "audio")
    return _MAJOR.get(major, "other")


ICONS = {"controller": "\U0001F3AE", "keyboard": "⌨", "mouse": "\U0001F5B1",
         "headset": "\U0001F3A7", "headphones": "\U0001F3A7", "speaker": "\U0001F50A",
         "microphone": "\U0001F3A4", "tv": "\U0001F4FA", "audio": "\U0001F50A",
         "phone": "\U0001F4F1", "computer": "\U0001F4BB"}


class _SystemTime(ctypes.Structure):
    _fields_ = [(n, wintypes.WORD) for n in ("y", "mo", "dow", "d", "h", "mi", "s", "ms")]


class _SearchParams(ctypes.Structure):   # BLUETOOTH_DEVICE_SEARCH_PARAMS
    _fields_ = [("dwSize", wintypes.DWORD), ("fReturnAuthenticated", wintypes.BOOL),
                ("fReturnRemembered", wintypes.BOOL), ("fReturnUnknown", wintypes.BOOL),
                ("fReturnConnected", wintypes.BOOL), ("fIssueInquiry", wintypes.BOOL),
                ("cTimeoutMultiplier", ctypes.c_ubyte), ("hRadio", wintypes.HANDLE)]


class _DeviceInfo(ctypes.Structure):     # BLUETOOTH_DEVICE_INFO
    _fields_ = [("dwSize", wintypes.DWORD), ("Address", ctypes.c_ulonglong),
                ("ulClassofDevice", wintypes.ULONG), ("fConnected", wintypes.BOOL),
                ("fRemembered", wintypes.BOOL), ("fAuthenticated", wintypes.BOOL),
                ("stLastSeen", _SystemTime), ("stLastUsed", _SystemTime),
                ("szName", wintypes.WCHAR * 248)]


def _api():
    for name in ("BluetoothApis", "bthprops.cpl"):
        try:
            return ctypes.WinDLL(name)
        except OSError:
            continue
    return None


def paired_devices() -> list[dict] | None:
    """[{name, kind, icon, connected}] for remembered devices, connected first; None when
    the PC has no Bluetooth (or it is off)."""
    if not win.IS_WINDOWS:
        return None
    api = _api()
    if api is None:
        return None
    params = _SearchParams()
    params.dwSize = ctypes.sizeof(params)
    params.fReturnAuthenticated = params.fReturnRemembered = params.fReturnConnected = True
    params.fReturnUnknown = params.fIssueInquiry = False
    info = _DeviceInfo()
    info.dwSize = ctypes.sizeof(info)
    api.BluetoothFindFirstDevice.restype = ctypes.c_void_p
    api.BluetoothFindNextDevice.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    api.BluetoothFindDeviceClose.argtypes = [ctypes.c_void_p]
    found: dict[int, dict] = {}
    try:
        handle = api.BluetoothFindFirstDevice(ctypes.byref(params), ctypes.byref(info))
        if not handle:
            # No devices, or no radio: tell them apart by the radio search.
            return [] if _has_radio(api) else None
        try:
            while True:
                kind = device_kind(info.ulClassofDevice)
                found[info.Address] = {"name": info.szName or "Unnamed device", "kind": kind,
                                       "icon": ICONS.get(kind, "⬡"),
                                       "connected": bool(info.fConnected)}
                if not api.BluetoothFindNextDevice(handle, ctypes.byref(info)):
                    break
        finally:
            api.BluetoothFindDeviceClose(handle)
    except (OSError, AttributeError) as exc:
        log.write(f"bluetooth: devices unavailable: {exc}")
        return None
    return sorted(found.values(), key=lambda d: (not d["connected"], d["name"].lower()))


def _has_radio(api) -> bool:
    class _RadioParams(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD)]
    params = _RadioParams(ctypes.sizeof(_RadioParams))
    radio = wintypes.HANDLE()
    try:
        api.BluetoothFindFirstRadio.restype = ctypes.c_void_p
        found = api.BluetoothFindFirstRadio(ctypes.byref(params), ctypes.byref(radio))
    except (OSError, AttributeError):
        return False
    if not found:
        return False
    api.BluetoothFindRadioClose.argtypes = [ctypes.c_void_p]
    api.BluetoothFindRadioClose(found)
    ctypes.WinDLL("kernel32").CloseHandle(radio)
    return True
