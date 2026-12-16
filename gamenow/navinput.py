"""Controller to launcher navigation. Pure logic (no Windows calls), so it is tested anywhere.

Mapping while GameNow is on screen:
  A select/launch · B back · X item options · Y search · LB/RB sections · LT/RT page
  Start quick menu · View settings (and back) · D-pad or left stick move

Buttons that are part of the quick menu combination (View + LB + RB by default) act when
they are let go, and only if no other button of the combination was held meanwhile, so
reaching for the quick menu never also switches sections or jumps to Settings.
"""
from __future__ import annotations

from . import win

# Checked in this order; one input per frame keeps navigation predictable.
BUTTONS = (
    ("up", "up"), ("down", "down"), ("left", "left"), ("right", "right"),
    ("a", "a"), ("b", "b"), ("x", "x"), ("y", "y"),
    ("lb", "lb"), ("rb", "rb"), ("start", "start"), ("back", "view"),
)

STICK_THRESHOLD = 0.6
TRIGGER_ON, TRIGGER_OFF = 0.55, 0.3   # hysteresis so a resting finger does not flicker
REPEAT_DELAY = 0.4                    # held this long before repeating
REPEAT_EVERY = 0.2                    # stick repeat
TRIGGER_REPEAT_EVERY = 0.25           # page jumps repeat a little slower


def _bits(mask: int) -> int:
    return bin(mask).count("1")


class NavInput:
    """Feed it every controller reading (even while GameNow is hidden, so button state stays
    in step); it returns the navigation input for that frame, or None."""

    def __init__(self, combo: int) -> None:
        self.combo = combo
        self._prev = 0
        self._spoiled = 0          # combination buttons held during a chord: no tap on release
        self._stick: str | None = None
        self._stick_next = 0.0
        self._trigger: str | None = None
        self._trigger_next = 0.0

    def step(self, pad: win.Pad | None, now: float) -> str | None:
        if pad is None:
            self.__init__(self.combo)
            return None
        buttons = pad.buttons
        pressed = buttons & ~self._prev
        released = self._prev & ~buttons
        self._prev = buttons
        held_combo = buttons & self.combo
        if _bits(held_combo) >= 2:
            self._spoiled |= held_combo
        taps = released & self.combo & ~self._spoiled
        self._spoiled &= buttons            # forget buttons that were let go
        fire = (pressed & ~self.combo) | taps
        for key, name in BUTTONS:
            if fire & win.BUTTON[key]:
                return name
        return self._trigger_step(pad, now) or self._stick_step(pad, now)

    def _trigger_step(self, pad: win.Pad, now: float) -> str | None:
        current = self._trigger
        if current == "lt" and pad.lt < TRIGGER_OFF or current == "rt" and pad.rt < TRIGGER_OFF:
            current = None
        if current is None:
            if pad.lt >= TRIGGER_ON:
                current = "lt"
            elif pad.rt >= TRIGGER_ON:
                current = "rt"
            else:
                self._trigger = None
                return None
            self._trigger, self._trigger_next = current, now + REPEAT_DELAY
            return current
        self._trigger = current
        if now >= self._trigger_next:
            self._trigger_next = now + TRIGGER_REPEAT_EVERY
            return current
        return None

    def _stick_step(self, pad: win.Pad, now: float) -> str | None:
        if max(abs(pad.lx), abs(pad.ly)) < STICK_THRESHOLD:
            self._stick = None
            return None
        if abs(pad.lx) >= abs(pad.ly):
            direction = "right" if pad.lx > 0 else "left"
        else:
            direction = "up" if pad.ly > 0 else "down"
        if direction != self._stick:
            self._stick, self._stick_next = direction, now + REPEAT_DELAY
            return direction
        if now >= self._stick_next:
            self._stick_next = now + REPEAT_EVERY
            return direction
        return None


class PadPresence:
    """Notices when every controller has gone (unplugged, switched off, battery flat) and
    when one is back. A short grace period hides a pad dropping out for a moment."""

    GRACE = 1.5

    def __init__(self) -> None:
        self.seen = False          # a controller has been connected since GameNow started
        self.lost = False
        self._gone_since: float | None = None

    def step(self, count: int, now: float) -> str | None:
        """'lost' or 'back' when the state changes, else None."""
        if count > 0:
            self.seen = True
            self._gone_since = None
            if self.lost:
                self.lost = False
                return "back"
            return None
        if not self.seen or self.lost:
            return None
        if self._gone_since is None:
            self._gone_since = now
        if now - self._gone_since >= self.GRACE:
            self.lost = True
            return "lost"
        return None


def is_neutral(pad: win.Pad | None) -> bool:
    """True when no buttons, sticks or triggers are pressed above thresholds."""
    if pad is None:
        return True
    return (pad.buttons == 0
            and max(abs(pad.lx), abs(pad.ly), abs(pad.rx), abs(pad.ry)) < STICK_THRESHOLD
            and pad.lt < TRIGGER_OFF and pad.rt < TRIGGER_OFF)


def swap_ab(buttons: int) -> int:
    """A and B exchanged (the Swap A and B accessibility setting)."""
    a, b = win.BUTTON["a"], win.BUTTON["b"]
    out = buttons & ~(a | b)
    if buttons & a:
        out |= b
    if buttons & b:
        out |= a
    return out
