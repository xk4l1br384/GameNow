"""Refresh rate and HDR of the screen GameNow is on, through documented Win32 display APIs
(EnumDisplaySettings / ChangeDisplaySettingsEx, QueryDisplayConfig / DisplayConfig*DeviceInfo).

Everything returns None / False when the API is missing or refuses, so callers can fall back
(HDR falls back to Windows' Win+Alt+B shortcut). The structures are laid out by hand and
checked for size in the tests, so they can be verified off Windows too.
"""
from __future__ import annotations

import ctypes
from ctypes import c_int32, c_uint16, c_uint32, c_int16

from . import log, win

ENUM_CURRENT_SETTINGS = -1
DM_DISPLAYFREQUENCY = 0x00400000
DM_PELSWIDTH, DM_PELSHEIGHT = 0x00080000, 0x00100000
MIN_WIDTH, MIN_HEIGHT = 1024, 720   # smaller is no use on a TV
REVERT_AFTER = 15                    # seconds to confirm a new resolution
CDS_UPDATEREGISTRY = 0x1
DISP_CHANGE_SUCCESSFUL = 0
MONITOR_DEFAULTTOPRIMARY = 1

QDC_ONLY_ACTIVE_PATHS = 0x2
GET_SOURCE_NAME = 1
GET_ADVANCED_COLOR_INFO = 9
SET_ADVANCED_COLOR_STATE = 10


class DEVMODEW(ctypes.Structure):
    """The display flavour of DEVMODEW (220 bytes). Names are UTF-16 code units so the size is
    the same on every platform."""
    _fields_ = [
        ("dmDeviceName", c_uint16 * 32),
        ("dmSpecVersion", c_uint16), ("dmDriverVersion", c_uint16),
        ("dmSize", c_uint16), ("dmDriverExtra", c_uint16), ("dmFields", c_uint32),
        ("dmPositionX", c_int32), ("dmPositionY", c_int32),
        ("dmDisplayOrientation", c_uint32), ("dmDisplayFixedOutput", c_uint32),
        ("dmColor", c_int16), ("dmDuplex", c_int16), ("dmYResolution", c_int16),
        ("dmTTOption", c_int16), ("dmCollate", c_int16),
        ("dmFormName", c_uint16 * 32),
        ("dmLogPixels", c_uint16), ("dmBitsPerPel", c_uint32),
        ("dmPelsWidth", c_uint32), ("dmPelsHeight", c_uint32),
        ("dmDisplayFlags", c_uint32), ("dmDisplayFrequency", c_uint32),
        ("dmICMMethod", c_uint32), ("dmICMIntent", c_uint32), ("dmMediaType", c_uint32),
        ("dmDitherType", c_uint32), ("dmReserved1", c_uint32), ("dmReserved2", c_uint32),
        ("dmPanningWidth", c_uint32), ("dmPanningHeight", c_uint32),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", c_uint32), ("rcMonitor", c_int32 * 4), ("rcWork", c_int32 * 4),
                ("dwFlags", c_uint32), ("szDevice", c_uint16 * 32)]


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", c_uint32), ("HighPart", c_int32)]


class PATH_SOURCE(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", c_uint32), ("modeInfoIdx", c_uint32), ("statusFlags", c_uint32)]


class PATH_TARGET(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", c_uint32), ("modeInfoIdx", c_uint32),
                ("outputTechnology", c_uint32), ("rotation", c_uint32), ("scaling", c_uint32),
                ("refreshNumerator", c_uint32), ("refreshDenominator", c_uint32),
                ("scanLineOrdering", c_uint32), ("targetAvailable", c_int32), ("statusFlags", c_uint32)]


class PATH_INFO(ctypes.Structure):   # DISPLAYCONFIG_PATH_INFO, 72 bytes
    _fields_ = [("sourceInfo", PATH_SOURCE), ("targetInfo", PATH_TARGET), ("flags", c_uint32)]


class MODE_INFO(ctypes.Structure):   # DISPLAYCONFIG_MODE_INFO, 64 bytes; only its size matters here
    _fields_ = [("infoType", c_uint32), ("id", c_uint32), ("adapterId", LUID), ("data", c_uint32 * 12)]


class HEADER(ctypes.Structure):      # DISPLAYCONFIG_DEVICE_INFO_HEADER, 20 bytes
    _fields_ = [("type", c_uint32), ("size", c_uint32), ("adapterId", LUID), ("id", c_uint32)]


class SOURCE_NAME(ctypes.Structure):
    _fields_ = [("header", HEADER), ("viewGdiDeviceName", c_uint16 * 32)]


class ADVANCED_COLOR_INFO(ctypes.Structure):
    _fields_ = [("header", HEADER), ("value", c_uint32), ("colorEncoding", c_uint32),
                ("bitsPerColorChannel", c_uint32)]


class SET_ADVANCED_COLOR(ctypes.Structure):
    _fields_ = [("header", HEADER), ("value", c_uint32)]


def _text(units) -> str:
    return bytes(bytearray(b for u in units for b in (u & 0xFF, u >> 8))).decode("utf-16-le").split("\0", 1)[0]


def _units(text: str, length: int = 32):
    arr = (c_uint16 * length)()
    for i, ch in enumerate(text[:length - 1]):
        arr[i] = ord(ch)
    return arr


# --- pure logic ---------------------------------------------------------------------------

def rates_for(modes: list[tuple[int, int, int, int]], current: tuple[int, int, int, int]) -> list[int]:
    """Refresh rates offered at the current resolution and colour depth.
    Modes and current are (width, height, bits per pixel, Hz). Rates of 0 or 1 mean
    "hardware default" and are left out."""
    w, h, bpp, _ = current
    return sorted({hz for mw, mh, mb, hz in modes if (mw, mh, mb) == (w, h, bpp) and hz > 1})


def next_rate(rates: list[int], current: int, step: int) -> int | None:
    if not rates:
        return None
    if current not in rates:
        return rates[0] if step > 0 else rates[-1]
    i = rates.index(current) + (1 if step > 0 else -1)
    return rates[i % len(rates)]


def resolutions_for(modes: list[tuple[int, int, int, int]], current: tuple[int, int, int, int]) -> list[tuple[int, int]]:
    """Resolutions (width, height) at the current colour depth, smallest first, TV-sized only."""
    _, _, bpp, _ = current
    sizes = {(w, h) for w, h, b, hz in modes if b == bpp and w >= MIN_WIDTH and h >= MIN_HEIGHT}
    sizes.add(current[:2])
    return sorted(sizes, key=lambda s: (s[0] * s[1], s[0]))


def best_rate(modes: list[tuple[int, int, int, int]], size: tuple[int, int], bpp: int, wanted: int) -> int | None:
    """The refresh rate to use at a new resolution: the current one if offered, else the
    highest available (None lets Windows choose)."""
    rates = sorted({hz for w, h, b, hz in modes if (w, h, b) == (*size, bpp) and hz > 1})
    if not rates:
        return None
    return wanted if wanted in rates else rates[-1]


class ResolutionTrial:
    """A new resolution on probation: it is put back unless kept within REVERT_AFTER seconds,
    so a mode the TV cannot show never leaves the screen black. `apply(device, w, h, hz,
    persist)` changes the mode."""

    def __init__(self, apply, clock) -> None:
        self._apply, self._clock = apply, clock
        self.pending: dict | None = None

    def start(self, device, old: tuple[int, int, int], new: tuple[int, int, int]) -> bool:
        if self.pending is not None:
            old = self.pending["old"]     # trying another one: still revert to the original
        if not self._apply(device, *new, persist=False):
            return False
        self.pending = {"device": device, "old": old, "new": new,
                        "deadline": self._clock() + REVERT_AFTER}
        return True

    def keep(self) -> bool:
        p, self.pending = self.pending, None
        return bool(p) and self._apply(p["device"], *p["new"], persist=True)

    def revert(self) -> bool:
        p, self.pending = self.pending, None
        return bool(p) and self._apply(p["device"], *p["old"], persist=False)

    def seconds_left(self) -> int:
        if self.pending is None:
            return 0
        return max(0, int(self.pending["deadline"] - self._clock() + 0.999))

    def check(self) -> bool:
        """Revert when time is up; True if it did."""
        if self.pending is not None and self._clock() >= self.pending["deadline"]:
            return self.revert()
        return False


def hdr_state(value: int) -> dict:
    """Bits of DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO.value."""
    return {"supported": bool(value & 0x1), "enabled": bool(value & 0x2),
            "force_disabled": bool(value & 0x8)}


# --- Windows ------------------------------------------------------------------------------

def _u32():
    return ctypes.WinDLL("user32", use_last_error=True)


def monitor_device(hwnd: int = 0) -> str | None:
    """GDI name (\\\\.\\DISPLAY1) of the monitor a window is on, or the primary one."""
    if not win.IS_WINDOWS:
        return None
    user32 = _u32()
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, c_uint32]
    monitor = user32.MonitorFromWindow(hwnd or None, MONITOR_DEFAULTTOPRIMARY)
    info = MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(info)
    user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    return _text(info.szDevice) or None


def _devmode(device: str | None, index: int) -> DEVMODEW | None:
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(dm)
    fn = _u32().EnumDisplaySettingsW
    fn.argtypes = [ctypes.c_wchar_p, c_int32, ctypes.c_void_p]
    return dm if fn(device, index, ctypes.byref(dm)) else None


def refresh_info(device: str | None) -> dict | None:
    """{'current': Hz, 'rates': [Hz, ...]} for a monitor, or None."""
    if not win.IS_WINDOWS:
        return None
    try:
        cur = _devmode(device, ENUM_CURRENT_SETTINGS)
        if cur is None:
            return None
        modes, i = [], 0
        while i < 2000:
            dm = _devmode(device, i)
            if dm is None:
                break
            modes.append((dm.dmPelsWidth, dm.dmPelsHeight, dm.dmBitsPerPel, dm.dmDisplayFrequency))
            i += 1
        current = (cur.dmPelsWidth, cur.dmPelsHeight, cur.dmBitsPerPel, cur.dmDisplayFrequency)
        return {"current": cur.dmDisplayFrequency, "rates": rates_for(modes, current)}
    except (OSError, AttributeError) as exc:
        log.write(f"display: refresh rates unavailable: {exc}")
        return None


def mode_info(device: str | None) -> dict | None:
    """{'current': (w, h, hz), 'bpp', 'sizes': [(w, h)...], 'modes': [...]} or None."""
    if not win.IS_WINDOWS:
        return None
    try:
        cur = _devmode(device, ENUM_CURRENT_SETTINGS)
        if cur is None:
            return None
        modes, i = [], 0
        while i < 2000:
            dm = _devmode(device, i)
            if dm is None:
                break
            modes.append((dm.dmPelsWidth, dm.dmPelsHeight, dm.dmBitsPerPel, dm.dmDisplayFrequency))
            i += 1
        current = (cur.dmPelsWidth, cur.dmPelsHeight, cur.dmBitsPerPel, cur.dmDisplayFrequency)
        return {"current": (cur.dmPelsWidth, cur.dmPelsHeight, cur.dmDisplayFrequency),
                "bpp": cur.dmBitsPerPel, "sizes": resolutions_for(modes, current), "modes": modes}
    except (OSError, AttributeError) as exc:
        log.write(f"display: modes unavailable: {exc}")
        return None


def set_mode(device: str | None, width: int, height: int, hz: int | None, persist: bool = False) -> bool:
    """Change the resolution (and refresh rate). Not saved unless persist, so a restart also
    brings back the old one."""
    if not win.IS_WINDOWS:
        return False
    dm = _devmode(device, ENUM_CURRENT_SETTINGS)
    if dm is None:
        return False
    dm.dmPelsWidth, dm.dmPelsHeight = width, height
    dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT
    if hz:
        dm.dmDisplayFrequency = hz
        dm.dmFields |= DM_DISPLAYFREQUENCY
    fn = _u32().ChangeDisplaySettingsExW
    fn.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, c_uint32, ctypes.c_void_p]
    result = fn(device, ctypes.byref(dm), None, CDS_UPDATEREGISTRY if persist else 0, None)
    if result != DISP_CHANGE_SUCCESSFUL:
        log.write(f"display: could not set {width}x{height}@{hz} on {device}: code {result}")
    else:
        log.write(f"display: {width}x{height}@{hz or 'auto'} on {device}{' (kept)' if persist else ''}")
    return result == DISP_CHANGE_SUCCESSFUL


def set_refresh(device: str | None, hz: int) -> bool:
    if not win.IS_WINDOWS:
        return False
    dm = _devmode(device, ENUM_CURRENT_SETTINGS)
    if dm is None:
        return False
    dm.dmDisplayFrequency = hz
    dm.dmFields = DM_DISPLAYFREQUENCY
    fn = _u32().ChangeDisplaySettingsExW
    fn.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, c_uint32, ctypes.c_void_p]
    result = fn(device, ctypes.byref(dm), None, CDS_UPDATEREGISTRY, None)
    if result != DISP_CHANGE_SUCCESSFUL:
        log.write(f"display: could not set {hz} Hz on {device}: code {result}")
    return result == DISP_CHANGE_SUCCESSFUL


def _target(device: str | None):
    """(adapterId, target id) of the active display path showing `device` (first one if None)."""
    user32 = _u32()
    n_paths, n_modes = c_uint32(), c_uint32()
    if user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), ctypes.byref(n_modes)):
        return None
    paths = (PATH_INFO * n_paths.value)()
    modes = (MODE_INFO * n_modes.value)()
    if user32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), paths,
                                 ctypes.byref(n_modes), modes, None):
        return None
    for path in paths[:n_paths.value]:
        name = SOURCE_NAME()
        name.header.type, name.header.size = GET_SOURCE_NAME, ctypes.sizeof(name)
        name.header.adapterId, name.header.id = path.sourceInfo.adapterId, path.sourceInfo.id
        if user32.DisplayConfigGetDeviceInfo(ctypes.byref(name)):
            continue
        if device is None or _text(name.viewGdiDeviceName).lower() == device.lower():
            return path.targetInfo.adapterId, path.targetInfo.id
    return None


def hdr(device: str | None) -> dict | None:
    """{'supported', 'enabled', 'force_disabled'} for the monitor, or None."""
    if not win.IS_WINDOWS:
        return None
    try:
        target = _target(device)
        if target is None:
            return None
        info = ADVANCED_COLOR_INFO()
        info.header.type, info.header.size = GET_ADVANCED_COLOR_INFO, ctypes.sizeof(info)
        info.header.adapterId, info.header.id = target
        if _u32().DisplayConfigGetDeviceInfo(ctypes.byref(info)):
            return None
        return hdr_state(info.value)
    except (OSError, AttributeError) as exc:
        log.write(f"display: HDR state unavailable: {exc}")
        return None


def set_hdr(device: str | None, enabled: bool) -> bool:
    if not win.IS_WINDOWS:
        return False
    try:
        target = _target(device)
        if target is None:
            return False
        state = SET_ADVANCED_COLOR()
        state.header.type, state.header.size = SET_ADVANCED_COLOR_STATE, ctypes.sizeof(state)
        state.header.adapterId, state.header.id = target
        state.value = 1 if enabled else 0
        result = _u32().DisplayConfigSetDeviceInfo(ctypes.byref(state))
        if result:
            log.write(f"display: could not turn HDR {'on' if enabled else 'off'}: code {result}")
        return result == 0
    except (OSError, AttributeError) as exc:
        log.write(f"display: HDR switch unavailable: {exc}")
        return False
