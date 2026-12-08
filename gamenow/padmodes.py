"""Controller behaviour while an app is in front of GameNow. Pure logic, tested anywhere.

- Quick menu trigger: a button combination the player picks (LB+RB+Start by default).
- Mouse mode ("lizard mode") for apps without controller support: one stick moves the
  cursor (left by default, or right; a setting), the other scrolls, RT/A left click
  (hold to drag), LT/X right click, B Escape, Y the Windows on-screen keyboard,
  D-pad arrow keys, Start Enter. Speed, dead zone and response curve are settings.
- Keys mode for TV-style apps that follow the keyboard: D-pad or left stick arrows,
  A Enter, B Escape, X Space, LB/RB Page Up/Down, Start play/pause.

The mappers return actions; web_app hands them to gamenow.system:
  ("move", dx, dy) | ("wheel", units) | ("hwheel", units) | ("button", "left"|"right", down)
  | ("tap", key) | ("key", key, down) | ("osk",)
"""
from __future__ import annotations

from .win import BUTTON, Pad

OFF, MOUSE, KEYS = "off", "mouse", "keys"
MODES = (OFF, MOUSE, KEYS)
MODE_LABELS = {OFF: "Off", MOUSE: "Mouse", KEYS: "Keyboard"}

CHORD = BUTTON["back"] | BUTTON["lb"] | BUTTON["rb"]

STICK_DEADZONE = 0.18
CURSOR_MAX_SPEED = 1500.0   # pixels per second at full tilt
CURSOR_CURVE = 2.2          # >1: fine control near the centre, fast at the edge
SCROLL_MAX_SPEED = 1500.0   # wheel units per second (120 = one notch)
SCROLL_CHUNK = 40           # send scroll in steps this size, for smooth but cheap scrolling
TRIGGER_PRESS = 0.5
TRIGGER_RELEASE = 0.3
REPEAT_DELAY = 0.4
REPEAT_EVERY = 0.11
DIR_STICK = 0.6


# Mouse mode preferences: setting -> ((value, label, parameter), ...); the second is the default.
MOUSE_CHOICES = {
    "stick": (("left", "Left stick", None), ("right", "Right stick", None)),
    "speed": (("slow", "Slow", 900.0), ("normal", "Normal", CURSOR_MAX_SPEED), ("fast", "Fast", 2400.0)),
    "deadzone": (("small", "Small", 0.10), ("normal", "Normal", STICK_DEADZONE), ("large", "Large", 0.28)),
    "curve": (("linear", "Linear", 1.0), ("balanced", "Balanced", CURSOR_CURVE), ("precise", "Precise", 3.0)),
}
MOUSE_DEFAULTS = {"stick": "left", "speed": "normal", "deadzone": "normal", "curve": "balanced"}
MOUSE_LABELS = {"stick": "Cursor stick", "speed": "Cursor speed", "deadzone": "Dead zone", "curve": "Response"}


def mouse_prefs(stored) -> dict:
    """Valid mouse preferences from stored settings, defaults for anything missing or unknown."""
    prefs = dict(MOUSE_DEFAULTS)
    if isinstance(stored, dict):
        for key, choices in MOUSE_CHOICES.items():
            if stored.get(key) in {c[0] for c in choices}:
                prefs[key] = stored[key]
    return prefs


def cycle_mouse(prefs: dict, key: str, step: int = 1) -> dict:
    choices = [c[0] for c in MOUSE_CHOICES[key]]
    i = choices.index(prefs.get(key, MOUSE_DEFAULTS[key])) if prefs.get(key) in choices else 0
    return {**mouse_prefs(prefs), key: choices[(i + step) % len(choices)]}


def mouse_label(prefs: dict, key: str) -> str:
    return next(c[1] for c in MOUSE_CHOICES[key] if c[0] == mouse_prefs(prefs)[key])


def _param(prefs: dict, key: str) -> float:
    return next(c[2] for c in MOUSE_CHOICES[key] if c[0] == prefs[key])


def next_mode(mode: str) -> str:
    i = MODES.index(mode) if mode in MODES else 0
    return MODES[(i + 1) % len(MODES)]


def quick_menu_pressed(prev_buttons: int, buttons: int, combo: int) -> bool:
    """True on the frame the whole combination is first held."""
    return bool(combo) and (buttons & combo) == combo and (prev_buttons & combo) != combo


# Names for button combinations, in the order they are shown.
BUTTON_LABELS = (
    ("guide", "Guide"), ("back", "View"), ("start", "Menu"), ("lb", "LB"), ("rb", "RB"),
    ("lthumb", "LS"), ("rthumb", "RS"), ("a", "A"), ("b", "B"), ("x", "X"), ("y", "Y"),
    ("up", "Up"), ("down", "Down"), ("left", "Left"), ("right", "Right"),
)


def combo_label(combo: int) -> str:
    return " + ".join(label for name, label in BUTTON_LABELS if combo & BUTTON[name]) or "None"


def check_combo(combo: int) -> str | None:
    """None when the combination can be used for the quick menu, else the reason it can't."""
    count = bin(combo).count("1")
    if count == 0:
        return "No buttons were pressed."
    if count == 1 and combo != BUTTON["guide"]:
        return "Use at least two buttons, so the menu does not open by accident."
    if count > 4:
        return "Use four buttons or fewer."
    return None


def _chording(buttons: int, combo: int = CHORD) -> bool:
    """Two or more buttons of the quick menu combination are held: the player is reaching for
    the menu, so those buttons do nothing on their own."""
    return bin(buttons & combo).count("1") >= 2


def _curve(x: float, y: float, deadzone: float = STICK_DEADZONE,
           power: float = CURSOR_CURVE) -> tuple[float, float]:
    """Radial deadzone plus response curve. Returns a vector with length 0..1."""
    mag = (x * x + y * y) ** 0.5
    if mag <= deadzone:
        return 0.0, 0.0
    scaled = min(1.0, (mag - deadzone) / (1.0 - deadzone)) ** power
    return x / mag * scaled, y / mag * scaled


class _Repeat:
    """Turns a held direction into a tap now, then repeated taps."""

    def __init__(self) -> None:
        self.held: str | None = None
        self.next_at = 0.0

    def step(self, direction: str | None, now: float) -> str | None:
        if direction is None:
            self.held = None
            return None
        if direction != self.held:
            self.held, self.next_at = direction, now + REPEAT_DELAY
            return direction
        if now >= self.next_at:
            self.next_at = now + REPEAT_EVERY
            return direction
        return None


def _direction(pad: Pad, use_stick: bool) -> str | None:
    for name in ("up", "down", "left", "right"):
        if pad.buttons & BUTTON[name]:
            return name
    if use_stick and max(abs(pad.lx), abs(pad.ly)) >= DIR_STICK:
        if abs(pad.lx) >= abs(pad.ly):
            return "right" if pad.lx > 0 else "left"
        return "up" if pad.ly > 0 else "down"
    return None


class MouseMapper:
    def __init__(self, combo: int = CHORD, prefs: dict | None = None) -> None:
        self._combo = combo
        self.prefs = mouse_prefs(prefs)
        self._speed = _param(self.prefs, "speed")
        self._deadzone = _param(self.prefs, "deadzone")
        self._power = _param(self.prefs, "curve")
        self._right_stick = self.prefs["stick"] == "right"
        self._rx = 0.0   # sub-pixel remainders
        self._ry = 0.0
        self._wheel = 0.0
        self._hwheel = 0.0
        self._left = False
        self._right = False
        self._prev = 0
        self._repeat = _Repeat()

    def step(self, pad: Pad, dt: float, now: float) -> list[tuple]:
        actions: list[tuple] = []
        dt = max(0.0, min(dt, 0.1))  # a stall must not fling the cursor across the screen

        cursor, scroll = ((pad.rx, pad.ry), (pad.lx, pad.ly)) if self._right_stick \
            else ((pad.lx, pad.ly), (pad.rx, pad.ry))
        vx, vy = _curve(*cursor, self._deadzone, self._power)
        self._rx += vx * self._speed * dt
        self._ry -= vy * self._speed * dt   # stick up moves the cursor up
        dx, dy = int(self._rx), int(self._ry)
        if dx or dy:
            self._rx -= dx
            self._ry -= dy
            actions.append(("move", dx, dy))

        sx, sy = _curve(*scroll, self._deadzone)
        self._wheel += sy * SCROLL_MAX_SPEED * dt
        self._hwheel += sx * SCROLL_MAX_SPEED * dt
        if not sy:
            self._wheel = 0.0
        if not sx:
            self._hwheel = 0.0
        for name, attr in (("wheel", "_wheel"), ("hwheel", "_hwheel")):
            value = getattr(self, attr)
            if abs(value) >= SCROLL_CHUNK:
                units = int(value / SCROLL_CHUNK) * SCROLL_CHUNK
                setattr(self, attr, value - units)
                actions.append((name, units))

        pressed = pad.buttons & ~self._prev
        self._prev = pad.buttons
        left = pad.buttons & BUTTON["a"] or (pad.rt >= (TRIGGER_RELEASE if self._left else TRIGGER_PRESS))
        right = pad.buttons & BUTTON["x"] or (pad.lt >= (TRIGGER_RELEASE if self._right else TRIGGER_PRESS))
        if bool(left) != self._left:
            self._left = bool(left)
            actions.append(("button", "left", self._left))
        if bool(right) != self._right:
            self._right = bool(right)
            actions.append(("button", "right", self._right))

        chording = _chording(pad.buttons, self._combo)
        if pressed & BUTTON["b"] and not (chording and self._combo & BUTTON["b"]):
            actions.append(("tap", "escape"))
        if pressed & BUTTON["start"] and not (chording and self._combo & BUTTON["start"]):
            actions.append(("tap", "enter"))
        if pressed & BUTTON["y"] and not (chording and self._combo & BUTTON["y"]):
            actions.append(("osk",))
        tap = self._repeat.step(_direction(pad, use_stick=False), now)
        if tap:
            actions.append(("tap", tap))
        return actions

    def release(self) -> list[tuple]:
        """Let go of anything still held (leaving the mode mid-drag)."""
        actions = []
        if self._left:
            actions.append(("button", "left", False))
        if self._right:
            actions.append(("button", "right", False))
        self._left = self._right = False
        return actions


class KeysMapper:
    BUTTON_KEYS = (("a", "enter"), ("b", "escape"), ("x", "space"),
                   ("lb", "pageup"), ("rb", "pagedown"), ("start", "media_playpause"))

    def __init__(self, combo: int = CHORD) -> None:
        self._combo = combo
        self._prev = 0
        self._repeat = _Repeat()

    def step(self, pad: Pad, dt: float, now: float) -> list[tuple]:
        actions: list[tuple] = []
        pressed = pad.buttons & ~self._prev
        self._prev = pad.buttons
        chording = _chording(pad.buttons, self._combo)
        for button, key in self.BUTTON_KEYS:
            if pressed & BUTTON[button] and not (chording and self._combo & BUTTON[button]):
                actions.append(("tap", key))
        tap = self._repeat.step(_direction(pad, use_stick=True), now)
        if tap:
            actions.append(("tap", tap))
        return actions

    def release(self) -> list[tuple]:
        return []


def mapper_for(mode: str, combo: int = CHORD, prefs: dict | None = None):
    if mode == MOUSE:
        return MouseMapper(combo, prefs)
    if mode == KEYS:
        return KeysMapper(combo)
    return None
