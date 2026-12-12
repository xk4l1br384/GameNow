"""When GameNow looks for updates (issue #22, D-71). Pure: the caller passes the clock.

- One quiet check once Home is on screen, then every 12 hours while GameNow stays open.
- After a long gap (sleep), one check, not one per missed interval.
- Update GameNow in Settings runs a check at once; only one check is ever in flight.
- Changing the channel clears the old offer and checks again straight away; a result that
  arrives late for the former channel is thrown away.
- Nothing runs while GameNow is closed: there is no scheduled task.
"""
from __future__ import annotations

from typing import NamedTuple

INTERVAL = 12 * 60 * 60.0


class Ticket(NamedTuple):
    generation: int
    channel: str
    manual: bool


class CheckPolicy:
    def __init__(self, channel: str, interval: float = INTERVAL) -> None:
        self.channel = channel
        self.interval = interval
        self.generation = 0
        self.next_due: float | None = None   # None until Home has opened
        self.active: Ticket | None = None
        self.pending_manual = False          # a check asked for while one was in flight

    def home_opened(self, now: float) -> None:
        if self.next_due is None:
            self.next_due = now

    def due(self, now: float) -> bool:
        return self.active is None and self.next_due is not None and now >= self.next_due

    def begin(self, now: float, manual: bool = False) -> Ticket | None:
        """Start a check if none is running. A manual request made while one runs is kept and
        started when that one ends (see finish)."""
        if self.active is not None:
            if manual:
                self.pending_manual = True
            return None
        if not manual and not self.due(now):
            return None
        self.active = Ticket(self.generation, self.channel, manual)
        return self.active

    def finish(self, ticket: Ticket, now: float) -> bool:
        """End a check. True when its result still applies (same channel as now)."""
        if self.active == ticket:
            self.active = None
        # Next automatic check a full interval from now, however late this one ran.
        self.next_due = now + self.interval
        return ticket.generation == self.generation and ticket.channel == self.channel

    def take_pending(self) -> bool:
        pending, self.pending_manual = self.pending_manual, False
        return pending

    def set_channel(self, channel: str) -> bool:
        """Switch channel. True when it changed; the caller clears the offer and checks now."""
        if channel == self.channel:
            return False
        self.channel = channel
        self.generation += 1
        if self.active is not None:
            # The running check belongs to the old channel: its result will be discarded, and
            # a fresh check for the new channel starts as soon as it ends.
            self.pending_manual = True
        return True
