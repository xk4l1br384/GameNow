"""Controller to launcher navigation. Pure logic (no Windows calls), so it is tested anywhere.

Mapping while GameNow is on screen:
  A select/launch · B back · X item options · Y search · LB/RB sections · LT/RT page
  Start quick menu · View settings (and back) · D-pad or left stick move
  (In Orbit, StartHold below splits Start: a tap opens the Control Centre, a 2 s hold the dial.)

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
        # A page layout that reads the left stick itself (Orbit's lens, D-85) sets this, and
        # the stick then stops stepping the focus. The D-pad still steps.
        self.analog = False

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
        if self.analog:
            self._stick = None
            return self._trigger_step(pad, now)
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


START_HOLD = 2.0              # seconds: Start held this long in Orbit opens its dial (D-88)


class StartHold:
    """Start while a page layout reads it itself (Orbit, D-88): a tap (let go before
    START_HOLD) gives "start" when it is let go; holding it START_HOLD seconds gives
    "start-hold" once, and letting go after that gives nothing, so one press never does both.
    `cancel` spoils a press already under way (it began while GameNow wasn't reading the page's
    input, or a layout stopped wanting Start): it gives nothing until Start is let go.
    Pure, so it is tested anywhere."""

    def __init__(self) -> None:
        self._down_at: float | None = None
        self._fired = False
        self._spoiled = False

    def step(self, held: bool, now: float) -> str | None:
        if not held:
            tap = self._down_at is not None and not self._fired and not self._spoiled
            self.__init__()
            return "start" if tap else None
        if self._spoiled:
            return None
        if self._down_at is None:
            self._down_at = now
            return None
        if not self._fired and now - self._down_at >= START_HOLD:
            self._fired = True
            return "start-hold"
        return None

    def cancel(self, held: bool) -> None:
        self.__init__()
        self._spoiled = held


STICK_DEADZONE = 0.2          # radial; the rest of the travel is rescaled to 0..1
STICK_SEND_EVERY = 0.033      # while the stick moves
STICK_KEEPALIVE = 0.15        # while it is held still off centre


def analog_stick(lx: float, ly: float, deadzone: float = STICK_DEADZONE) -> tuple[float, float]:
    """The left stick as a page vector: x right, y DOWN (screen space), length 0..1, with a
    radial dead zone so a resting thumb sends nothing."""
    mag = (lx * lx + ly * ly) ** 0.5
    if mag <= deadzone:
        return 0.0, 0.0
    scale = min(1.0, (mag - deadzone) / (1.0 - deadzone)) / mag
    return round(lx * scale, 3), round(-ly * scale, 3)


class StickSender:
    """Decides when to pass the analog stick to the page: soon after it moves, now and then
    while it is held, and once when it comes back to centre. Pure, so it is tested anywhere."""

    def __init__(self) -> None:
        self.last: tuple[float, float] = (0.0, 0.0)
        self.sent_at = 0.0

    def step(self, vec: tuple[float, float], now: float) -> tuple[float, float] | None:
        if vec == (0.0, 0.0):
            if self.last == (0.0, 0.0):
                return None
            self.last, self.sent_at = vec, now
            return vec
        moved = abs(vec[0] - self.last[0]) + abs(vec[1] - self.last[1]) > 0.02
        due = now - self.sent_at >= (STICK_SEND_EVERY if moved else STICK_KEEPALIVE)
        if not due:
            return None
        self.last, self.sent_at = vec, now
        return vec

    def reset(self) -> None:
        self.__init__()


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
