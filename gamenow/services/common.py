"""Constants and small helpers shared by the launcher back end."""
from __future__ import annotations

import base64
import sys
from pathlib import Path

from .. import config, padmodes, preview_mode, win

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
INDEX_HTML = WEB_DIR / "index.html"
PAD_JS = WEB_DIR / "pad.js"   # controller layer injected into website windows
MENU_HTML = WEB_DIR / "menu.html"   # quick menu drawer
MENU_TITLE = f"{preview_mode.TITLE} Menu" if preview_mode.ENABLED else "GameNow Menu"
LAUNCHER_TITLE = preview_mode.TITLE if preview_mode.ENABLED else "GameNow"
BOOT_VIDEO = config.APP_DIR / "boot.mp4"   # optional custom startup video
INTRO_VIDEO = WEB_DIR / "intro.mp4"         # the bundled Obsidian intro (D-92)

INPUT_LOOP_HIDDEN = 0.03  # seconds, while an app is in front (watching for the quick menu)
INPUT_LOOP_MOUSE = 0.008  # while the controller drives the mouse, for a smooth cursor
WATCH_EVERY = 0.25        # how often a running app is checked while hidden
SPLASH_AFTER_SEEN = 2.5   # hide the launch screen this long after the app is seen running
SPLASH_MAX = 25.0         # never keep the launch screen up longer than this
STEAM_WINDOW_STABLE = 0.25  # require the same visible game window across two polls
RECENT_COUNT = 5
STATUS_EVERY = 5.0        # seconds between controller battery / network checks
WIFI_EVERY = 30.0         # seconds between Wi-Fi name / signal checks
# Apps known to lack controller support start in a controller mode (changeable in the menu).
# (Items whose provider marks them "mouse_fallback", such as Netflix, start in mouse mode too.)
DEFAULT_PAD_MODES = {"desktop": padmodes.MOUSE, "windows-settings": padmodes.MOUSE,
                     "capture-viewer": padmodes.MOUSE}
DESKTOP = config.Tile(config.PROGRAM, "Windows desktop", "explorer.exe", "#0078d4", id="desktop")

INPUT_LOOP_FAST = 0.016   # seconds, while visible
INPUT_LOOP_SLOW = 0.25    # seconds, while hidden (watching for the game to exit)
STICK_THRESHOLD = 0.6
WEB_SCROLL_DEADZONE = 0.3
WEB_SCROLL_SPEED = 70      # pixels per input tick at full stick
WEB_REPEAT_DELAY = 0.4     # D-pad held this long starts repeating on websites
WEB_REPEAT_EVERY = 0.13

# Controller buttons on a website -> window.__gnPad command (View/Back returns to GameNow).
WEB_BUTTONS = (
    ("up", "up"), ("down", "down"), ("left", "left"), ("right", "right"),
    ("a", "select"), ("b", "back"), ("start", "playpause"),
    ("lb", "previous"), ("rb", "next"),
)

# Quick menu navigation.
MENU_BUTTONS = (
    ("up", win.BUTTON["up"]), ("down", win.BUTTON["down"]),
    ("left", win.BUTTON["left"]), ("right", win.BUTTON["right"]),
    ("a", win.BUTTON["a"]), ("b", win.BUTTON["b"]), ("b", win.BUTTON["back"]),
    ("y", win.BUTTON["y"]),
)

BUTTON_NAMES = {
    "up": win.BUTTON["up"], "down": win.BUTTON["down"],
    "left": win.BUTTON["left"], "right": win.BUTTON["right"],
    "a": win.BUTTON["a"], "b": win.BUTTON["b"],
    "x": win.BUTTON["x"], "y": win.BUTTON["y"],
    "lb": win.BUTTON["lb"], "rb": win.BUTTON["rb"],
}


def _stick_direction(pad: win.Pad, now: float, held: bool, next_at: float) -> tuple[str | None, bool, float]:
    """Left stick as a D-pad with repeat. Returns (direction or None, held, next repeat time)."""
    if max(abs(pad.lx), abs(pad.ly)) < STICK_THRESHOLD:
        return None, False, next_at
    if held and now < next_at:
        return None, True, next_at
    next_at = now + (0.2 if held else 0.4)
    if abs(pad.lx) >= abs(pad.ly):
        return ("right" if pad.lx > 0 else "left"), True, next_at
    return ("up" if pad.ly > 0 else "down"), True, next_at


def startup_command() -> str:
    """Command Windows runs at sign-in. Frozen builds run the exe; otherwise pythonw on GameNow.pyw."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    interpreter = pythonw if pythonw.exists() else exe
    script = Path(__file__).resolve().parent.parent.parent / "GameNow.pyw"
    return f'"{interpreter}" "{script}"'


def _icon_data_uri(path: Path) -> str | None:
    """Embed the PNG in the page. file:// images are not reliable inside the web view."""
    try:
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None


def arrange(items: list[dict], order: list[str]) -> list[dict]:
    """Items in the player's saved order; ones not in it (new settings) keep their place at
    the end, in their default order."""
    rank = {item_id: i for i, item_id in enumerate(order)}
    return sorted(items, key=lambda item: (item["id"] not in rank, rank.get(item["id"], 0)))


def boot_info(enabled: bool, video: Path) -> dict:
    """Which startup animation to play. The page remembers this for the next start (it has
    to decide before the backend answers): off, the built-in intro, or the user's video."""
    if not enabled:
        return {"mode": "off"}
    if video.is_file():
        return {"mode": "video", "video": video.as_uri()}
    return {"mode": "intro"}


def intro_state(settings: dict, video: Path = INTRO_VIDEO) -> str:
    """Whether the next start plays the bundled Obsidian intro (D-92): "always" (the Intro
    video every start setting), "first" (it has not played on this profile yet) or "no".
    Like boot_info, the page keeps this for the next start. Reduce motion stops the one-time
    play; an explicit Every start still plays it. The intro does not depend on the Startup
    animation switch: when it does not play, that switch decides as before."""
    if not video.is_file():
        return "no"
    if settings.get("intro_video") == "always":
        return "always"
    if settings.get("intro_seen") or settings.get("reduce_motion"):
        return "no"
    return "first"


def played_label(stamp: float, now: float) -> str:
    """'Played today', 'Played yesterday', 'Played 3 days ago' or 'Played Mar 4' (local time)."""
    import datetime as dt
    days = (dt.date.fromtimestamp(now) - dt.date.fromtimestamp(stamp)).days
    if days <= 0:
        return "Played today"
    if days == 1:
        return "Played yesterday"
    if days < 7:
        return f"Played {days} days ago"
    day = dt.date.fromtimestamp(stamp)
    return f"Played {day.strftime('%b')} {day.day}"
