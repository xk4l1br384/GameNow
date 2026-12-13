"""Covering the desktop while a Steam game runs (issue #24, Stage A), and returning
promptly once the game has verifiably exited (Stage B).

Pure logic, no Windows calls, so it is tested anywhere. The session mixin feeds it what the
Windows helpers report and acts on its answers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

# Window classes that belong to the Windows desktop and taskbar. Taking focus from these
# can never hide a prompt.
SHELL_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"})
# With no foreground window at all, wait this long before treating the screen as free.
# Windows leaves the foreground empty for a moment while it picks the next window.
BLANK_SETTLE = 1.0
# Once RunWatch finishes, stop showing Playing if process exit remains uncertain.
LOCAL_EXIT_WAIT = 5.0
# Stop sampling diagnostics this long after the handoff so a long session costs nothing.
DIAG_SAMPLE_LIMIT = 6 * 60 * 60.0

# The transitions that are timed, in the order they are reported.
MARKS = ("window_lost", "early_focus", "process_exit", "steam_flag_clear", "folder_clear",
         "exit_confirmed", "return_decision", "page_restored", "coverage_confirmed", "focused")


class Timing:
    """Monotonic offsets from the confirmed handoff. A mark that was never observed is
    reported as unknown, never guessed."""

    def __init__(self, start: float) -> None:
        self.start = start
        self.marks: dict[str, float] = {}

    def mark(self, name: str, now: float) -> None:
        if name not in MARKS:
            raise ValueError(name)
        self.marks.setdefault(name, now - self.start)

    def get(self, name: str) -> float | None:
        return self.marks.get(name)

    def summary(self) -> str:
        """One log line: offsets in seconds from the handoff, plus the player-facing gap."""
        parts = [f"{name} {self.marks[name]:.2f}" if name in self.marks else f"{name} unknown"
                 for name in MARKS]
        lost, focused = self.marks.get("window_lost"), self.marks.get("focused")
        gap = f"{focused - lost:.2f}s" if lost is not None and focused is not None else "unknown"
        return "steam return timing (s after handoff): " + ", ".join(parts) + f"; window lost to focused {gap}"


@dataclass
class Cover:
    """One game being played with GameNow left visible behind it."""
    tile_id: str
    name: str
    appid: int
    game_hwnd: int
    game_pid: int
    before: frozenset[int]                 # top-level windows that existed at the handoff
    timing: Timing
    folder_clear: Callable[[], bool | None] | None = None   # None: folder unknown
    ended: bool = False                    # the normal exit decision has been made
    blank_since: float | None = None
    waiting_reason: str = ""               # last reason for staying underneath (logged once each)
    window_lost_count: int = 0
    lost_streak: int = 0                   # consecutive samples with the game window gone
    activated: bool = False                # GameNow took focus (not on top) after the window went
    steam_early_focus: bool = True          # retain Steam's existing taskbar behavior
    game_started_at: float | None = None
    exit_wait_since: float | None = None
    awaiting_manual_return: bool = False
    exit_streak: int = 0                   # samples in a row that confirmed the exit (Stage B)
    exit_reason: str = ""                  # last reason the faster return waited (logged once each)
    _window_was_lost: bool = field(default=False, repr=False)


def focus_decision(fg_hwnd: int, fg_pid: int, fg_class: str | None, own_pids: set[int],
                   cover: Cover, now: float) -> tuple[bool, str]:
    """May GameNow take focus now that the game has ended? Returns (safe, reason).

    Safe: GameNow itself, the desktop or taskbar, a window that was already open before the
    game took over (for example Steam's library), or no foreground window for BLANK_SETTLE
    seconds. Anything else, including a window that appeared during play (a Steam prompt) or
    one that cannot be read, keeps GameNow ready underneath.
    """
    if not fg_hwnd:
        if cover.blank_since is None:
            cover.blank_since = now
        if now - cover.blank_since >= BLANK_SETTLE:
            return True, "no window in front"
        return False, "no window in front yet"
    cover.blank_since = None
    if fg_pid and fg_pid in own_pids:
        return True, "GameNow in front"
    if fg_class is None:
        return False, "unreadable window in front"
    if fg_class in SHELL_CLASSES:
        return True, "desktop in front"
    if fg_hwnd == cover.game_hwnd:
        return False, "game window in front"
    if fg_hwnd in cover.before:
        return True, "window from before play in front"
    return False, "new window in front"


# Samples (WATCH_EVERY apart) the game window must stay gone before GameNow takes focus.
EARLY_FOCUS_STREAK = 2


def early_focus_decision(fg_hwnd: int, fg_pid: int, fg_class: str | None, own_pids: set[int],
                         cover: Cover) -> tuple[bool, str]:
    """The game window has gone but the game has not been declared ended. May GameNow become
    the active window (never always-on-top), so Windows puts the taskbar behind it?

    Same rule as the return, except that an empty foreground needs no settling time: GameNow
    stays below any window that opens afterwards, so a later prompt still comes up on top.
    """
    if not fg_hwnd:
        return True, "no window in front"
    if fg_pid and fg_pid in own_pids:
        return True, "GameNow in front"
    if fg_class is None:
        return False, "unreadable window in front"
    if fg_class in SHELL_CLASSES:
        return True, "desktop in front"
    if fg_hwnd == cover.game_hwnd or (fg_pid and fg_pid == cover.game_pid):
        return False, "game window in front"
    if fg_hwnd in cover.before:
        return True, "window from before play in front"
    return False, "new window in front"


# --- Stage B: a faster return once a Steam game has verifiably exited -----------------------
# RunWatch still waits GRACE_SECONDS after the last sign of the game. Every check below has to
# agree on this many samples in a row (WATCH_EVERY apart) before GameNow skips that wait.
EXIT_CONFIRMATIONS = 2


def exit_confirmed(cover: Cover, window_state: str | None,
                   process_running: Callable[[], bool | None],
                   steam_app: Callable[[], int | None],
                   folder_clear: Callable[[], bool | None],
                   front: Callable[[], tuple[int, str | None]], own_pids: set[int]) -> tuple[bool, str]:
    """Has the Steam game verifiably exited, with nothing in front that GameNow could cover?
    Returns (confirmed, reason). The checks run in order and stop at the first that fails, so
    the costlier ones (process list) run only once the game window is gone. `front` gives
    the foreground window's process id and class (None when unreadable).

    Every check must be a positive observation. A window that is only hidden or minimised, a
    process that can't be read, Steam's state that can't be read, a folder scan that failed
    and any window in front other than GameNow or the desktop keep the usual wait.
    """
    if not cover.appid:
        return False, "not a Steam game"
    if window_state != "gone":
        return False, "game window still there"
    if process_running() is not False:
        return False, "game process not confirmed ended"
    app = steam_app()
    if app is None:
        return False, "Steam status unreadable"
    if app == cover.appid:
        return False, "Steam still reports the game"
    if folder_clear() is not True:
        return False, "game folder not confirmed clear"
    fg_pid, fg_class = front()
    if fg_pid and fg_pid in own_pids:
        return True, "GameNow in front"
    if fg_class in SHELL_CLASSES:
        return True, "desktop in front"
    return False, "another window in front"
