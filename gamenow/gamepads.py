"""Controllers: XInput (Xbox pads, and anything Steam Input presents as one) plus SDL3 for
the rest (DualSense, DualShock 4, Switch Pro and other gamepads), so they work without Steam.

- Xbox pads are read through XInput only, exactly as before; SDL skips them, so no pad is read
  twice.
- SDL3.dll ships inside GameNow.exe (CI downloads a pinned release and checks its SHA-256). If
  it is missing or will not start, GameNow uses XInput alone, as it always has.
- SDL is set up to read in the background without changing how a controller works for games
  or Steam: no "enhanced report" mode switch, no rumble or light changes.
- read() merges every connected pad, so any controller can drive GameNow.

Everything here presents pads the way win.Controller does (win.Pad with XInput button bits),
so the rest of GameNow does not change.
"""
from __future__ import annotations

import ctypes
import os
import sys
import threading
from pathlib import Path

from . import log, win
from .win import BUTTON, Pad

SDL_INIT_GAMEPAD = 0x00002000
# SDL_GamepadType values that XInput already covers.
SDL_TYPE_XBOX360, SDL_TYPE_XBOXONE = 2, 3
# SDL_GamepadButton (positional: SOUTH is the bottom face button, A on Xbox, Cross on PlayStation)
SDL_BUTTONS = {
    0: BUTTON["a"], 1: BUTTON["b"], 2: BUTTON["x"], 3: BUTTON["y"],
    4: BUTTON["back"], 5: BUTTON["guide"], 6: BUTTON["start"],
    7: BUTTON["lthumb"], 8: BUTTON["rthumb"], 9: BUTTON["lb"], 10: BUTTON["rb"],
    11: BUTTON["up"], 12: BUTTON["down"], 13: BUTTON["left"], 14: BUTTON["right"],
    20: BUTTON["back"],   # the touchpad click works as View (Create/Share is BACK already)
}
AXIS_LEFTX, AXIS_LEFTY, AXIS_RIGHTX, AXIS_RIGHTY, AXIS_LT, AXIS_RT = range(6)
# SDL_PowerState
POWER_ON_BATTERY, POWER_NO_BATTERY, POWER_CHARGING, POWER_CHARGED = 1, 2, 3, 4
SDL_SLOT_BASE = 4      # SDL pads follow the four XInput slots
HINTS = {
    "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS": "1",   # GameNow reads while games are in front
    "SDL_JOYSTICK_ENHANCED_REPORTS": "0",          # never switch a DualSense/DS4 into another mode
    "SDL_JOYSTICK_HIDAPI_PS5_PLAYER_LED": "0",
    "SDL_JOYSTICK_HIDAPI_PS4_RUMBLE": "0",
    "SDL_JOYSTICK_HIDAPI_PS5_RUMBLE": "0",
    "SDL_JOYSTICK_THREAD": "1",                    # SDL keeps its own message loop for devices
}


# --- pure helpers (tested anywhere) --------------------------------------------------------

def to_xinput_buttons(pressed: list[int]) -> int:
    bits = 0
    for b in pressed:
        bits |= SDL_BUTTONS.get(b, 0)
    return bits


def axis(value: int, flip: bool = False) -> float:
    v = max(-1.0, min(1.0, value / 32767.0))
    return -v if flip else v


def trigger(value: int) -> float:
    return max(0.0, min(1.0, value / 32767.0))


def battery_label(state: int, percent: int) -> str:
    """win.Controller's battery words for an SDL power state."""
    if state in (POWER_NO_BATTERY, POWER_CHARGING, POWER_CHARGED):
        return "wired"
    if state != POWER_ON_BATTERY or percent < 0:
        return "unknown"
    if percent > 70:
        return "full"
    if percent > 30:
        return "medium"
    if percent > 10:
        return "low"
    return "empty"


def merge(pads: list[Pad]) -> Pad | None:
    """One pad from several: buttons combined, the stick or trigger pushed furthest wins."""
    if not pads:
        return None
    if len(pads) == 1:
        return pads[0]

    def far(values):
        return max(values, key=abs)
    return Pad(
        buttons=_or(p.buttons for p in pads),
        lx=far([p.lx for p in pads]), ly=far([p.ly for p in pads]),
        rx=far([p.rx for p in pads]), ry=far([p.ry for p in pads]),
        lt=max(p.lt for p in pads), rt=max(p.rt for p in pads), index=pads[0].index)


def _or(values) -> int:
    out = 0
    for v in values:
        out |= v
    return out


# --- SDL3 ---------------------------------------------------------------------------------

def sdl_path() -> Path | None:
    """SDL3.dll inside the one-file exe, or next to GameNow (a source run with it present)."""
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(sys.executable),
                 os.path.join(os.path.dirname(__file__), "..", "vendor")):
        if base:
            path = Path(base) / "SDL3.dll"
            if path.is_file():
                return path
    return None


class SdlPads:
    """Non-Xbox gamepads through SDL3. Create and update() on one thread (the input loop);
    read_all() and battery() only return what that thread last read."""

    def __init__(self, dll) -> None:
        self._sdl = dll
        self._open: dict[int, int] = {}      # joystick id -> SDL_Gamepad*
        self._pads: list[Pad] = []
        self._power: dict[int, str] = {}
        self._lock = threading.Lock()
        self._setup()

    @classmethod
    def load(cls) -> "SdlPads | None":
        if not win.IS_WINDOWS:
            return None
        path = sdl_path()
        if path is None:
            return None
        try:
            pads = cls(ctypes.CDLL(str(path)))
        except (OSError, AttributeError, RuntimeError) as exc:
            log.write(f"controller: SDL3 not used ({exc}); XInput only")
            return None
        log.write(f"controller: SDL3 ready ({path.name}) for PlayStation, Switch and other pads")
        return pads

    def _setup(self) -> None:
        s = self._sdl
        s.SDL_SetHint.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        s.SDL_SetHint.restype = ctypes.c_bool
        for name, value in HINTS.items():
            s.SDL_SetHint(name.encode(), value.encode())
        s.SDL_Init.argtypes = [ctypes.c_uint32]
        s.SDL_Init.restype = ctypes.c_bool
        s.SDL_GetError.restype = ctypes.c_char_p
        if not s.SDL_Init(SDL_INIT_GAMEPAD):
            raise RuntimeError((s.SDL_GetError() or b"SDL_Init failed").decode(errors="replace"))
        s.SDL_GetGamepads.argtypes = [ctypes.POINTER(ctypes.c_int)]
        s.SDL_GetGamepads.restype = ctypes.POINTER(ctypes.c_uint32)
        s.SDL_GetGamepadTypeForID.argtypes = [ctypes.c_uint32]
        s.SDL_GetGamepadTypeForID.restype = ctypes.c_int
        s.SDL_OpenGamepad.argtypes = [ctypes.c_uint32]
        s.SDL_OpenGamepad.restype = ctypes.c_void_p
        s.SDL_CloseGamepad.argtypes = [ctypes.c_void_p]
        s.SDL_GamepadConnected.argtypes = [ctypes.c_void_p]
        s.SDL_GamepadConnected.restype = ctypes.c_bool
        s.SDL_GetGamepadButton.argtypes = [ctypes.c_void_p, ctypes.c_int]
        s.SDL_GetGamepadButton.restype = ctypes.c_bool
        s.SDL_GetGamepadAxis.argtypes = [ctypes.c_void_p, ctypes.c_int]
        s.SDL_GetGamepadAxis.restype = ctypes.c_int16
        s.SDL_GetGamepadPowerInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
        s.SDL_GetGamepadPowerInfo.restype = ctypes.c_int
        s.SDL_UpdateGamepads.argtypes = []
        s.SDL_free.argtypes = [ctypes.c_void_p]

    def update(self, read_power: bool = False) -> list[Pad]:
        """Read every non-Xbox gamepad (input thread only)."""
        s = self._sdl
        s.SDL_UpdateGamepads()
        count = ctypes.c_int(0)
        ids_ptr = s.SDL_GetGamepads(ctypes.byref(count))
        ids = [ids_ptr[i] for i in range(count.value)] if ids_ptr else []
        if ids_ptr:
            s.SDL_free(ids_ptr)
        wanted = [j for j in ids if s.SDL_GetGamepadTypeForID(j) not in (SDL_TYPE_XBOX360, SDL_TYPE_XBOXONE)]
        for j in list(self._open):
            if j not in wanted:
                s.SDL_CloseGamepad(self._open.pop(j))
        pads, power = [], {}
        for slot, j in enumerate(wanted):
            gp = self._open.get(j)
            if gp is None:
                gp = s.SDL_OpenGamepad(j)
                if not gp:
                    continue
                self._open[j] = gp
            if not s.SDL_GamepadConnected(gp):
                continue
            pressed = [b for b in SDL_BUTTONS if s.SDL_GetGamepadButton(gp, b)]
            index = SDL_SLOT_BASE + slot
            pads.append(Pad(to_xinput_buttons(pressed),
                            axis(s.SDL_GetGamepadAxis(gp, AXIS_LEFTX)), axis(s.SDL_GetGamepadAxis(gp, AXIS_LEFTY), flip=True),
                            axis(s.SDL_GetGamepadAxis(gp, AXIS_RIGHTX)), axis(s.SDL_GetGamepadAxis(gp, AXIS_RIGHTY), flip=True),
                            trigger(s.SDL_GetGamepadAxis(gp, AXIS_LT)), trigger(s.SDL_GetGamepadAxis(gp, AXIS_RT)),
                            index))
            if read_power:
                percent = ctypes.c_int(-1)
                power[index] = battery_label(s.SDL_GetGamepadPowerInfo(gp, ctypes.byref(percent)), percent.value)
        with self._lock:
            self._pads = pads
            if read_power:
                self._power = power
        return pads

    def read_all(self) -> list[Pad]:
        with self._lock:
            return list(self._pads)

    def battery(self, index: int) -> str:
        with self._lock:
            return self._power.get(index, "unknown")


class Controllers:
    """XInput plus (when available) SDL3, presented as one win.Controller."""

    POWER_EVERY = 5.0

    def __init__(self, xinput=None, sdl=None, clock=None) -> None:
        import time
        self.xinput = xinput if xinput is not None else win.Controller()
        self.sdl = sdl
        self._clock = clock or time.monotonic
        self._next_power = 0.0
        self.connected = 0          # pads seen by the last read()

    @classmethod
    def open(cls) -> "Controllers":
        return cls(win.Controller(), SdlPads.load())

    @property
    def available(self) -> bool:
        return self.xinput.available or self.sdl is not None

    @property
    def guide(self) -> bool:
        return self.xinput.guide or self.sdl is not None

    def read(self) -> Pad | None:
        """All connected pads merged (call from the input loop: it also updates SDL)."""
        pads = self.xinput.read_all() if self.xinput.available else []
        if self.sdl is not None:
            now = self._clock()
            read_power = now >= self._next_power
            if read_power:
                self._next_power = now + self.POWER_EVERY
            try:
                pads += self.sdl.update(read_power)
            except Exception as exc:   # noqa: BLE001 (never let SDL take the controller away)
                log.write(f"controller: SDL3 stopped working ({exc}); XInput only")
                self.sdl = None
        self.connected = len(pads)
        return merge(pads)

    def read_all(self) -> list[Pad]:
        pads = self.xinput.read_all() if self.xinput.available else []
        if self.sdl is not None:
            pads += self.sdl.read_all()
        return pads

    def battery(self, index: int) -> str:
        if index >= SDL_SLOT_BASE and self.sdl is not None:
            return self.sdl.battery(index)
        return self.xinput.battery(index)
