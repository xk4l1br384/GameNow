"""GameNow front end: an HTML/CSS screen in a pywebview window.

Python owns everything that touches Windows: launching, Steam state, tile storage, icons,
controller reading, the recall hotkey and the startup entry. The screen (web/) only renders
state and sends intents back through `Api`.
"""
from __future__ import annotations

import base64
import json
import ntpath
import os
import queue
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from . import (config, griddb, hotkey, icons, launcher, log, padmodes, sections, steam_library, stock,
               system, updater, win)
from .build_info import BUILD_ID

WEB_DIR = Path(__file__).resolve().parent / "web"
INDEX_HTML = WEB_DIR / "index.html"
PAD_JS = WEB_DIR / "pad.js"   # controller layer injected into website windows
MENU_HTML = WEB_DIR / "menu.html"   # quick menu drawer
MENU_TITLE = "GameNow Menu"
LAUNCHER_TITLE = "GameNow"
BOOT_VIDEO = config.APP_DIR / "boot.mp4"   # optional custom startup video

INPUT_LOOP_HIDDEN = 0.03  # seconds, while an app is in front (watching for the quick menu)
INPUT_LOOP_MOUSE = 0.008  # while the controller drives the mouse, for a smooth cursor
WATCH_EVERY = 0.25        # how often a running app is checked while hidden
SPLASH_AFTER_SEEN = 2.5   # hide the launch screen this long after the app is seen running
SPLASH_MAX = 25.0         # never keep the launch screen up longer than this
RECENT_COUNT = 5
STATUS_EVERY = 5.0        # seconds between controller battery / network checks
# Apps known to lack controller support start in a controller mode (changeable in the menu).
DEFAULT_PAD_MODES = {"stock-netflix": padmodes.MOUSE, "desktop": padmodes.MOUSE}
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
    script = Path(__file__).resolve().parent.parent / "GameNow.pyw"
    return f'"{interpreter}" "{script}"'


def _icon_data_uri(path: Path) -> str | None:
    """Embed the PNG in the page. file:// images are not reliable inside the web view."""
    try:
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None


class Api:
    """Methods here are callable from the page as `pywebview.api.<name>()`; each returns a promise."""

    def __init__(self, config_path: Path = config.CONFIG_PATH, start_threads: bool = True) -> None:
        self.window = None
        self.path = config_path
        self.tiles = config.load(config_path)
        self.settings = config.load_settings(config_path)
        self.tiles = stock.ensure(self.tiles, self.settings["hidden_stock"])
        self._uri_cache: dict[Path, tuple[float, str | None]] = {}
        self.startup_on = win.startup_enabled()
        self.watch: launcher.RunWatch | None = None
        self.hidden = False
        self.web_mode = False          # True while a website is shown full screen
        self._web = None               # the separate website window, while one is open
        self._web_jobs: queue.Queue | None = None   # scripts for the website window
        self.update: updater.UpdateInfo | None = None
        self.update_status = "Not checked"
        self.index_url = str(INDEX_HTML)
        self.recall = hotkey.RecallHotkey()
        self._icon_jobs: list[config.Tile] = []
        self._icon_lock = threading.Lock()
        self._icon_attempted: set[str] = set()
        self._art_jobs: queue.Queue = queue.Queue()
        self._art_attempted: set[str] = set()
        self._art_enabled = True   # turned off for the session if the key is rejected
        self._start_threads = start_threads
        self._page_ready = threading.Event()   # set once the page has its first state
        self._t0 = time.monotonic()
        # Launch screen: the tile being started, while "Launching ..." is on screen.
        self.launching: config.Tile | None = None
        self._launch_seen_at: float | None = None
        self.active_tile: config.Tile | None = None   # the app GameNow last started
        # Quick menu
        self.menu = None                 # its window, created the first time it opens
        self.menu_open = False
        self._menu_busy = False
        self._menu_target: tuple[int, int, str] = (0, 0, "")   # app in front when it opened
        self._own_pids: tuple[float, set[int]] = (0.0, set())
        self.controller: win.Controller | None = None
        self._capture: dict | None = None   # recording new quick menu buttons
        self._status: tuple[float, dict] = (0.0, {})
        # Recently played (Steam's history, read in the background)
        self._steam_played: dict[str, int] = {}
        self._steam_names: dict[str, str] = {}
        for tile in self.tiles:
            self._queue_icon(tile)

    # --- state for the page --------------------------------------------------------------

    def state(self) -> dict:
        result = self._state()
        if not self._page_ready.is_set():
            self._page_ready.set()
            log.write(f"startup: library on screen after {self._elapsed()} "
                      f"({len(result['items'][sections.GAMES])} games, "
                      f"{len(result['items'][sections.APPS])} apps)")
        return result

    def _elapsed(self) -> str:
        return f"{time.monotonic() - self._t0:.1f}s"

    def _state(self) -> dict:
        return {
            "sections": [{"id": s, "title": sections.TITLES[s]} for s in sections.ORDER],
            "items": {s: self._items(s) for s in sections.ORDER},
            "tileSize": self.settings["tile_size"],
            "theme": self.settings["theme"],
            "recall": self.recall.registered,
            "recallLabel": hotkey.RECALL_LABEL,
            "sounds": self.settings["sounds"],
            "boot": boot_info(self.settings["boot_animation"], BOOT_VIDEO),
            "dimMinutes": self.settings["dim_minutes"],
            "menuLabel": f"{padmodes.combo_label(self.settings['menu_buttons'])}: quick menu",
        }

    def _items(self, section: str) -> list[dict]:
        items = self._section_items(section)
        if section in (sections.UTILITIES, sections.SETTINGS):
            items = arrange(items, self.settings["action_order"].get(section, []))
            for item in items:
                self._decorate_action(item)
        return items

    # Settings that are on/off show a switch on their card.
    TOGGLES = {"action:startup": "startup", "action:sounds": "sounds", "action:boot": "boot",
               "action:shell": "shell"}

    def _decorate_action(self, item: dict) -> None:
        """Live state for an action card: a switch for on/off settings, a spinner while busy."""
        if item["id"] in self.TOGGLES:
            item["toggle"] = item["subtitle"] in ("On", "Opens quick menu")
        if item["id"] == "action:update" and self.update_status.endswith("..."):
            item["busy"] = True
        if item["id"] == "action:update" and self.update_status == "Update available":
            item["badge"] = "New"
        if item["id"] in ("action:sgdb", "action:art") and not griddb.read_key():
            item["badge"] = "Set up"

    def _section_items(self, section: str) -> list[dict]:
        if section == sections.RECENT:
            return self._recent_items()
        if section in (sections.GAMES, sections.APPS):
            return [self._tile_item(t) for t in sections.tiles_in(section, self.tiles)]
        if section == sections.UTILITIES:
            return [
                {"id": "action:import", "kind": "action", "name": "Import Steam games",
                 "subtitle": "Add every installed game", "kicker": "Utility", "glyph": "S",
                 "description": "Reads your Steam libraries and adds games you do not have yet.",
                 "color": "#1a9fff"},
                {"id": "action:add", "kind": "action", "name": "Add game",
                 "subtitle": "Steam, program or website", "kicker": "Utility", "glyph": "+",
                 "description": "Add a Steam game, a program on this PC, or a website that opens full screen.",
                 "color": "#2de2a6"},
                {"id": "action:art", "kind": "action", "name": "Refresh artwork",
                 "subtitle": "From SteamGridDB" if griddb.read_key() else "Needs a SteamGridDB key",
                 "kicker": "Utility", "glyph": "\u25A6",
                 "description": "Downloads tile and banner artwork from SteamGridDB for every game "
                                "and program again. Stock tiles keep their own artwork.",
                 "color": "#3a7bd5"},
            ]
        return [
            {"id": "action:size", "kind": "action", "name": "Tile size",
             "subtitle": self.settings["tile_size"].title(), "kicker": "Setting", "glyph": "Aa",
             "description": "Switch between large and small tiles.", "color": "#c77dff"},
            {"id": "action:theme", "kind": "action", "name": "Theme",
             "subtitle": self.settings["theme"].title(), "kicker": "Setting",
             "glyph": "\u263E" if self.settings["theme"] == "dark" else "\u2600",
             "description": "Switch between the dark and light theme.", "color": "#5b6b8c"},
            {"id": "action:startup", "kind": "action", "name": "Start with Windows",
             "subtitle": "On" if self.startup_on else "Off", "kicker": "Setting", "glyph": "ON",
             "description": "Launch GameNow when you sign in.", "color": "#ff7a3d"},
            {"id": "action:update", "kind": "action", "name": "Update GameNow",
             "subtitle": self.update_status, "kicker": "Setting", "glyph": "UP",
             "description": "Checks GitHub for a newer build, downloads it and restarts GameNow.",
             "color": "#4caf50"},
            {"id": "action:sgdb", "kind": "action", "name": "SteamGridDB",
             "subtitle": "Key saved" if griddb.read_key() else "Not set up",
             "kicker": "Setting", "glyph": "SG",
             "description": "Enter your SteamGridDB API key so GameNow can download tile and banner "
                            "artwork. Get a free key at steamgriddb.com under Preferences, API.",
             "color": "#3a7bd5"},
            {"id": "action:restore", "kind": "action", "name": "Restore stock tiles",
             "subtitle": (f"{len(self.settings['hidden_stock'])} removed"
                          if self.settings["hidden_stock"] else "All shown"),
             "kicker": "Setting", "glyph": "\u21BA",
             "description": "Brings back Steam Big Picture, Plex, YouTube Music, YouTube and Netflix "
                            "if you removed any of them.",
             "color": "#00897b"},
            {"id": "action:sounds", "kind": "action", "name": "Sounds",
             "subtitle": "On" if self.settings["sounds"] else "Off", "kicker": "Setting",
             "glyph": "\u266A", "description": "Clicks as you move around the launcher.",
             "color": "#f0b400"},
            {"id": "action:dim", "kind": "action", "name": "Screen dimming",
             "subtitle": (f"After {self.settings['dim_minutes']} min" if self.settings["dim_minutes"]
                          else "Off"),
             "kicker": "Setting", "glyph": "\u25D0",
             "description": "Dims the launcher when nothing has been pressed for a while, which "
                            "protects OLED TVs. Any button wakes it.",
             "color": "#5c6bc0"},
            {"id": "action:boot", "kind": "action", "name": "Startup animation",
             "subtitle": "On" if self.settings["boot_animation"] else "Off", "kicker": "Setting",
             "glyph": "\u25B6",
             "description": "Plays an intro when GameNow starts. To use your own video, save it as "
                            f"{BOOT_VIDEO}.",
             "color": "#e91e63"},
            {"id": "action:menukey", "kind": "action", "name": "Quick menu buttons",
             "subtitle": padmodes.combo_label(self.settings["menu_buttons"]),
             "kicker": "Setting", "glyph": "\u2302",
             "description": "The controller buttons that open GameNow's quick menu from anywhere. "
                            "Choose a combination Steam and your games don't use.",
             "color": "#107c10"},
            {"id": "action:shell", "kind": "action", "name": "Replace Windows desktop",
             "subtitle": "On" if self._shell_on() else "Off", "kicker": "Setting", "glyph": "\u229E",
             "description": "Starts GameNow instead of the Windows desktop when you sign in, like a "
                            "console. The quick menu's Windows desktop item still opens it.",
             "color": "#ff7a3d"},
            {"id": "action:exit", "kind": "action", "name": "Exit GameNow",
             "subtitle": "Close the launcher", "kicker": "Setting", "glyph": "X",
             "description": "Closes GameNow.", "color": "#ff4d6d"},
        ]

    def _tile_item(self, tile: config.Tile) -> dict:
        if tile.kind == config.BIG_PICTURE:
            subtitle, description, kicker = "Steam", "Open Steam Big Picture mode.", "Steam"
        elif tile.kind == config.STEAM:
            subtitle, description, kicker = "Steam game", f"Steam App ID {tile.target}", "Steam game"
        elif tile.kind == config.WEB:
            subtitle, description, kicker = "Website", tile.target, "Website"
        elif tile.kind == config.STORE:
            subtitle, description, kicker = "App", f"Opens the {tile.name} app.", "App"
        elif tile.kind == config.TV:
            subtitle, description, kicker = ("TV app", "The TV version, in Microsoft Edge. Your "
                                             "controller works as a remote; the quick menu closes it.",
                                             "TV app")
        else:
            subtitle, description, kicker = "Program", tile.target, "Program"
        if tile.id == "stock-plex":
            subtitle, description, kicker = "App", "Opens Plex HTPC.", "App"
        return {
            "id": tile.id, "kind": "tile", "name": tile.name,
            "subtitle": subtitle, "description": description, "kicker": kicker,
            "icon": self._tile_icon(tile),
            # Artwork with its own background fills the tile (stock logos, SteamGridDB grids).
            "fullArt": stock.icon_file(tile.id) is not None or self._art_uri(tile, "grid") is not None,
            "hero": self._art_uri(tile, "hero") or self._steam_art(tile, "hero"),
            "color": tile.color, "glyph": None,
        }

    def _steam_art(self, tile: config.Tile, kind: str) -> str | None:
        """Steam's own cached artwork for a Steam game, as a file URL (looked up once)."""
        if tile.kind != config.STEAM:
            return None
        cache = self.__dict__.setdefault("_steam_art_cache", {})
        key = (tile.target, kind)
        if key not in cache:
            root = win.steam_path()
            path = steam_library.library_art(root, tile.target, kind) if root else None
            cache[key] = path.as_uri() if path else None
        return cache[key]

    # --- recently played ------------------------------------------------------------------

    def _recent_tiles(self) -> list[tuple[int, config.Tile]]:
        """(time, tile) for the most recently played games and apps, newest first: launches
        from GameNow plus Steam's own history (installed games only)."""
        played: dict[str, tuple[int, config.Tile]] = {}
        for tile_id, stamp in self.settings["recent"].items():
            tile = self._tile(tile_id)
            if tile is not None:
                played[tile.id] = (stamp, tile)
        steam_tiles = {t.target: t for t in self.tiles if t.kind == config.STEAM}
        for appid, stamp in self._steam_played.items():
            tile = steam_tiles.get(appid)
            if tile is None:
                name = self._steam_names.get(appid)
                if not name:
                    continue   # not installed, so it cannot start straight away
                tile = config.Tile(config.STEAM, name, appid, config.PALETTE[int(appid) % len(config.PALETTE)],
                                   id=f"steam-{appid}")
            if tile.id not in played or stamp > played[tile.id][0]:
                played[tile.id] = (stamp, tile)
        return sorted(played.values(), key=lambda e: -e[0])[:RECENT_COUNT]

    def _recent_items(self) -> list[dict]:
        items = []
        now = time.time()
        for stamp, tile in self._recent_tiles():
            item = self._tile_item(tile)
            if item["icon"] is None:
                portrait = self._steam_art(tile, "portrait")
                if portrait:
                    item["icon"], item["fullArt"] = portrait, True
            item.update({"id": f"recent:{tile.id}", "fixed": True, "kicker": "Recently played",
                         "subtitle": played_label(stamp, now)})
            items.append(item)
        return items

    def _recent_tile(self, tile_id: str) -> config.Tile | None:
        return next((t for _, t in self._recent_tiles() if t.id == tile_id), None)

    def _mark_recent(self, tile: config.Tile) -> None:
        if self._tile(tile.id) is None:
            return  # Steam games without a tile are already in Steam's history
        recent = self.settings["recent"]
        recent[tile.id] = int(time.time())
        for old in sorted(recent, key=recent.get)[:-50]:   # keep the file small
            del recent[old]
        self._save()

    def _load_steam_history(self) -> None:
        """Background: read Steam's play history and installed games (can take a moment)."""
        root = win.steam_path()
        if root is None:
            return
        t0 = time.monotonic()
        try:
            names = dict(steam_library.installed_games(root))
            played = steam_library.last_played(root)
        except Exception as exc:
            log.write(f"recent: could not read Steam history: {exc}")
            return
        changed = played != self._steam_played or names != self._steam_names
        self._steam_names, self._steam_played = names, played
        log.write(f"recent: read Steam history in {time.monotonic() - t0:.1f}s "
                  f"({len(played)} played, {len(names)} installed)")
        if changed:
            self._run_js("window.gn && window.gn.refresh()")


    def _art_uri(self, tile: config.Tile, kind: str) -> str | None:
        """SteamGridDB art as a file URL. The page is itself a local file, so it can load
        these directly; embedding banners would push megabytes through every refresh.
        The modification time busts the cache when the art is replaced."""
        if stock.is_stock(tile.id):
            return None
        path = griddb.art_path(tile.id, kind)
        if path is None:
            return None
        try:
            return f"{path.as_uri()}?v={int(path.stat().st_mtime)}"
        except OSError:
            return None

    def _tile_icon(self, tile: config.Tile) -> str | None:
        """Bundled stock artwork is referenced by URL (it sits next to the page); generated
        icons are embedded, cached until the file changes so refreshes stay cheap."""
        if stock.icon_file(tile.id) is not None:
            return f"stock/{tile.id}.png"
        grid = self._art_uri(tile, "grid")
        if grid is not None:
            return grid
        path = icons.icon_path(tile)
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return None
        cached = self._uri_cache.get(path)
        if cached is None or cached[0] != mtime:
            cached = (mtime, _icon_data_uri(path))
            self._uri_cache[path] = cached
        return cached[1]

    # --- actions the page calls ----------------------------------------------------------

    def activate(self, item_id: str) -> dict:
        if item_id.startswith("action:"):
            return self._run_action(item_id.split(":", 1)[1])
        if item_id.startswith("recent:"):
            tile = self._recent_tile(item_id.split(":", 1)[1])
        else:
            tile = self._tile(item_id)
        if tile is None:
            return {"message": "That item no longer exists.", "refresh": True}
        if self.launching is not None or self.hidden:
            return {"refresh": False}   # a launch is already under way
        if tile.kind == config.WEB:
            self._mark_recent(tile)
            return self._open_web(tile)
        if stock.is_stock(tile.id):
            resolved = self._resolve_stock(tile)
            if isinstance(resolved, dict):
                return resolved
            tile = resolved
        # Let the app (or the game Steam starts) come to the front over GameNow.
        system.allow_any_foreground()
        try:
            is_running, timeout = launcher.launch(tile)
        except (OSError, ValueError) as exc:
            log.write(f"launch failed for '{tile.name}': {exc}")
            return {"message": f"Could not start {tile.name}: {exc}", "refresh": False}
        log.write(f"launching '{tile.name}' ({tile.kind}), controller mode {self._pad_mode(tile)}")
        self.watch = launcher.RunWatch(is_running, timeout)
        self.active_tile = tile
        self._mark_recent(tile)
        # Keep the launcher up with a "Launching ..." screen until the app is really there,
        # instead of showing the desktop while it loads (see _launch_step).
        self._launch_seen_at = None
        self.launching = tile
        return {"splash": tile.name, "refresh": False}

    def _launch_step(self, now: float, cancel: bool) -> None:
        """While the launch screen is up: step aside once the app is in front."""
        watch = self.watch
        if watch is None:
            self._end_splash()
            return
        if watch.poll() and not watch.seen:
            name = self.launching.name if self.launching else "The app"
            log.write(f"launch: '{name}' did not start within the time limit")
            self.watch = None
            self._end_splash()
            self._toast(f"{name} did not start.")
            return
        if watch.seen and self._launch_seen_at is None:
            self._launch_seen_at = now
        _, fg_pid, _ = system.foreground()
        other_in_front = bool(fg_pid) and fg_pid not in self._pids()
        settled = self._launch_seen_at is not None and now - self._launch_seen_at >= SPLASH_AFTER_SEEN
        if cancel or other_in_front or settled or watch.age >= SPLASH_MAX:
            why = ("Back pressed" if cancel else "app in front" if other_in_front
                   else "app running" if settled else "time limit")
            log.write(f"launch: hiding launcher after {watch.age:.1f}s ({why})")
            self.launching = None
            self._hide()
            self._run_js("window.gn && window.gn.splash(null)")

    def _end_splash(self) -> None:
        self.launching = None
        self._run_js("window.gn && window.gn.splash(null)")

    def _pids(self) -> set[int]:
        """GameNow's own processes (cached; WebView2 starts helpers now and then)."""
        at, pids = self._own_pids
        if time.monotonic() - at > 5 or not pids:
            pids = system.own_pids()
            self._own_pids = (time.monotonic(), pids)
        return pids

    def _pad_mode(self, tile: config.Tile | None) -> str:
        if tile is None:
            return padmodes.OFF
        mode = self.settings["pad_modes"].get(tile.id)
        if mode:
            return mode
        if tile.kind == config.TV:
            return padmodes.KEYS
        return DEFAULT_PAD_MODES.get(tile.id, padmodes.OFF)

    def _resolve_stock(self, tile: config.Tile) -> config.Tile | dict:
        """Point a stock tile at its installed app, or start installing it when missing.
        Returns the tile to launch, or the page response when it was not launched."""
        spec = stock.BY_ID[tile.id]
        if tile.kind == config.PROGRAM:
            path = stock.program_path(spec)
            if path:
                return config.Tile(kind=tile.kind, name=tile.name, target=path,
                                   color=tile.color, id=tile.id)
            log.write(f"{tile.name} is not installed; opening {spec.install_url}")
            page = config.Tile(kind=config.WEB, name=f"Get {tile.name}",
                               target=spec.install_url, id=tile.id)
            result = self._open_web(page)
            result.setdefault("message", f"{tile.name} is not installed. Download it here, "
                                         f"install it, then press Back.")
            return result
        if tile.kind == config.STORE:
            family = tile.target.split("!", 1)[0]
            if win.IS_WINDOWS and not win.store_package_installed(family):
                log.write(f"{tile.name} is not installed; opening the Microsoft Store")
                try:
                    win.open_uri(f"ms-windows-store://pdp/?ProductId={spec.install_store_id}")
                except OSError as exc:
                    return {"message": f"Could not open the Microsoft Store: {exc}", "refresh": False}
                # Stay hidden while the Store is open; come back when it closes.
                self.watch = launcher.RunWatch(launcher.package_probe("Microsoft.WindowsStore"), 30.0)
                self._hide()
                return {"refresh": False}
        return tile

    def _open_web(self, tile: config.Tile) -> dict:
        """Show a website full screen in its own window. Back (View) on the controller returns.

        The site gets a separate window with no js_api: pywebview injects its bridge into
        every page a window loads, and GameNow's API must never be reachable from a website.
        It also means the launcher page stays loaded underneath and returns instantly.
        """
        if self.window is None:
            return {"message": "The window is not ready yet.", "refresh": False}
        if self.web_mode:
            return {"refresh": False}
        self.web_mode = True
        # Create the window after this call has returned to the page, not while pywebview
        # is still answering it.
        threading.Timer(0.05, self._create_web_window, args=(tile,)).start()
        return {"refresh": False}

    def _create_web_window(self, tile: config.Tile) -> None:
        import webview

        jobs: queue.Queue = queue.Queue(maxsize=64)
        self._web_jobs = jobs
        threading.Thread(target=self._web_worker, args=(jobs,), daemon=True).start()
        try:
            web = webview.create_window(
                tile.name, url=tile.target, fullscreen=True, on_top=True,
                background_color="#000000",
            )
        except Exception as exc:
            log.write(f"web open failed for '{tile.name}' ({tile.target}): {exc}")
            self.web_mode = False
            self._web_jobs = None
            self._toast(f"Could not open {tile.name}: {exc}")
            return
        self._web = web
        web.events.loaded += self._on_web_loaded
        web.events.closed += self._on_web_closed
        log.write(f"opened website '{tile.name}'")
        try:
            self.window.hide()
        except Exception as exc:
            log.write(f"could not hide launcher behind website: {exc}")

    def _on_web_loaded(self) -> None:
        """Every full page load in the website window: (re)install the controller layer."""
        try:
            script = PAD_JS.read_text(encoding="utf-8")
        except OSError as exc:
            log.write(f"controller layer missing: {exc}")
            return
        self._web_script(script)
        self._web_script("window.__gnPad && window.__gnPad('help')")

    def _web_script(self, script: str) -> None:
        """Queue a script for the website window. Dropped if the window is backed up."""
        jobs = self._web_jobs
        if jobs is None:
            return
        try:
            jobs.put_nowait(script)
        except queue.Full:
            pass

    def _web_worker(self, jobs: queue.Queue) -> None:
        """Runs scripts in the website window, one at a time, on its own thread so a stuck
        page can never stall the controller loop (and with it the Back button)."""
        while True:
            script = jobs.get()
            if script is None:
                return
            web = self._web
            if web is None or getattr(web, "gui", None) is None:
                continue
            try:
                # The backend call runs the script as-is (ExecuteScript). Window.evaluate_js
                # wraps it in eval(), which strict sites such as YouTube block.
                web.gui.evaluate_js(script, web.uid, False)
            except Exception as exc:
                log.write(f"website script failed: {exc}")

    def _web_command(self, command: str, arg=None) -> None:
        self._web_script(f"window.__gnPad && window.__gnPad({json.dumps(command)}, {json.dumps(arg)})")

    def _close_web(self) -> None:
        """Back to the launcher: show it first, then close the website window."""
        if not self.web_mode:
            return
        self.web_mode = False
        web, self._web = self._web, None
        jobs, self._web_jobs = self._web_jobs, None
        if jobs is not None:
            try:
                jobs.put_nowait(None)
            except queue.Full:
                pass
        if self.window is not None:
            try:
                self.window.show()
            except Exception as exc:
                log.write(f"could not show launcher: {exc}")
        if web is not None:
            try:
                web.destroy()
            except Exception as exc:
                log.write(f"could not close website window: {exc}")
        log.write("closed website")

    def _on_web_closed(self) -> None:
        """The website window closed some other way (Alt+F4): bring the launcher back."""
        if self.web_mode:
            self._close_web()

    def _run_action(self, action: str) -> dict:
        if action == "import":
            return {"message": self.import_steam()}
        if action == "add":
            return {"open": "add", "refresh": False}
        if action == "sgdb":
            return {"open": "sgdb", "refresh": False}
        if action == "art":
            if not griddb.read_key():
                return {"open": "sgdb", "refresh": False}
            self._art_enabled = True
            count = self._queue_all_art(force=True)
            return {"message": f"Fetching artwork for {count} tile(s) from SteamGridDB..."}
        if action == "size":
            self.settings["tile_size"] = "small" if self.settings["tile_size"] == "large" else "large"
            self._save()
            return {}
        if action == "theme":
            self.settings["theme"] = "light" if self.settings["theme"] == "dark" else "dark"
            self._save()
            return {}
        if action == "startup":
            return {"message": self._toggle_startup()}
        if action == "update":
            threading.Thread(target=self._check_and_update, args=(False,), daemon=True).start()
            return {"refresh": False}
        if action == "restore":
            if not self.settings["hidden_stock"]:
                return {"message": "All stock tiles are already shown."}
            self.settings["hidden_stock"] = []
            self.tiles = stock.ensure(self.tiles, [])
            for tile in self.tiles:
                self._queue_icon(tile)
            self._save()
            return {"message": "Stock tiles restored."}
        if action == "menukey":
            # The input loop records the next combination held on the controller.
            self._capture = {"armed": False, "union": 0, "until": time.monotonic() + 15}
            return {"open": "capture", "refresh": False,
                    "label": padmodes.combo_label(self.settings["menu_buttons"])}
        if action == "menukey-cancel":
            self._capture = None
            return {}
        if action == "menukey-reset":
            self._capture = None
            self.settings["menu_buttons"] = padmodes.CHORD
            self._save()
            return {"message": f"Quick menu: {padmodes.combo_label(padmodes.CHORD)}."}
        if action in ("sounds", "boot"):
            key = {"sounds": "sounds", "boot": "boot_animation"}[action]
            self.settings[key] = not self.settings[key]
            self._save()
            return {}
        if action == "dim":
            choices = config.DIM_CHOICES
            i = choices.index(self.settings["dim_minutes"]) if self.settings["dim_minutes"] in choices else 0
            self.settings["dim_minutes"] = choices[(i + 1) % len(choices)]
            self._save()
            return {}
        if action == "shell":
            if self._shell_on():
                try:
                    system.set_shell(None)
                except OSError as exc:
                    return {"message": f"Could not change the setting: {exc}"}
                log.write("shell: Windows desktop restored")
                return {"message": "The Windows desktop will start normally at your next sign-in."}
            if not updater.is_frozen():
                return {"message": "Only the GameNow.exe build can replace the desktop."}
            return {"refresh": False, "confirm": {
                "title": "Replace the Windows desktop?",
                "text": "At your next sign-in GameNow starts instead of the taskbar and desktop. "
                        "Use the quick menu's Windows desktop item to reach Windows, and turn this "
                        "setting off to go back. If GameNow ever fails to start, press "
                        "Ctrl+Alt+Delete, open Task Manager, choose Run new task and type explorer.",
                "yes": "Replace", "then": "action:shell-confirm"}}
        if action == "shell-confirm":
            if not updater.is_frozen():
                return {"message": "Only the GameNow.exe build can replace the desktop."}
            try:
                system.set_shell(f'"{sys.executable}"')
            except OSError as exc:
                return {"message": f"Could not change the setting: {exc}"}
            log.write(f"shell: GameNow set as the sign-in shell ({sys.executable})")
            return {"message": "GameNow will start instead of the Windows desktop at your next sign-in."}
        if action == "exit":
            if self._shell_on() and not system.explorer_running():
                system.start_explorer()   # never leave a black screen behind
            if self.window is not None:
                self.window.destroy()
            return {"refresh": False}
        return {"message": "Unknown action."}

    def import_steam(self) -> str:
        steam_root = win.steam_path()
        if steam_root is None:
            return "Steam was not found on this PC."
        games = steam_library.installed_games(steam_root)
        known = {t.target for t in self.tiles if t.kind == config.STEAM}
        added = []
        for appid, name in games:
            if appid in known:
                continue
            tile = config.Tile(config.STEAM, name, appid, self._next_color())
            self.tiles.append(tile)
            added.append(tile)
            known.add(appid)
        if added:
            self._save()
            for tile in added:
                self._queue_icon(tile)
                self._queue_art(tile)
        return f"Found {len(games)} installed game(s). Added {len(added)} new."

    def add_tile(self, kind: str, target: str, name: str) -> dict:
        name = (name or "").strip()
        target = (target or "").strip()
        try:
            if kind == "steam":
                appid = config.parse_appid(target)
                if not appid:
                    return {"ok": False, "message": "That doesn't look like a Steam App ID."}
                tile = config.Tile(config.STEAM, name or f"Steam {appid}", appid, self._next_color())
            elif kind == "program":
                if not target:
                    return {"ok": False, "message": "Choose a program first."}
                default_name = ntpath.splitext(ntpath.basename(target))[0]
                tile = config.Tile(config.PROGRAM, name or default_name, target, self._next_color())
            elif kind == "web":
                if not target.lower().startswith(("http://", "https://")):
                    return {"ok": False, "message": "The address must start with http:// or https://"}
                tile = config.Tile(config.WEB, name or (urlparse(target).hostname or target), target, self._next_color())
            else:
                return {"ok": False, "message": "Unknown kind of game."}
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        self.tiles.append(tile)
        self._save()
        self._queue_icon(tile)
        self._queue_art(tile)
        return {"ok": True, "message": f"Added {tile.name}."}

    def pick_exe(self) -> str:
        """Native file picker for a program. Returns the chosen path, or '' if cancelled."""
        if self.window is None:
            return ""
        import webview

        dialog = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
        result = self.window.create_file_dialog(
            dialog, allow_multiple=False, file_types=("Programs (*.exe)", "All files (*.*)"))
        return result[0] if result else ""

    def remove(self, tile_id: str) -> dict:
        tile = self._tile(tile_id)
        if tile is None:
            return {"ok": False}
        self.tiles.remove(tile)
        if stock.is_stock(tile.id):
            if tile.id not in self.settings["hidden_stock"]:
                self.settings["hidden_stock"].append(tile.id)
        else:
            icons.remove(tile)
            griddb.remove_art(tile.id)
        self._save()
        return {"ok": True}

    def set_griddb_key(self, key: str) -> dict:
        key = (key or "").strip()
        if not key:
            return {"ok": False, "message": "Paste your SteamGridDB API key first."}
        if len(key) > 200 or any(c.isspace() for c in key):
            return {"ok": False, "message": "That does not look like a SteamGridDB API key."}
        try:
            griddb.save_key(key)
        except OSError as exc:
            return {"ok": False, "message": f"Could not save the key: {exc}"}
        self._art_enabled = True
        count = self._queue_all_art(force=False)
        log.write("steamgriddb: key saved")
        return {"ok": True, "message": f"Key saved. Fetching artwork for {count} tile(s)..."}

    def move(self, tile_id: str, delta: int) -> dict:
        """Swap a tile with its nearest neighbour in the same section (X + left/right).
        Utilities and Settings cards are rearranged the same way, by remembered order."""
        if tile_id.startswith("action:"):
            return self._move_action(tile_id, delta)
        idx = next((i for i, t in enumerate(self.tiles) if t.id == tile_id), None)
        if idx is None:
            return {"ok": False}
        section = sections.section_of(self.tiles[idx])
        step = 1 if delta > 0 else -1
        j = idx + step
        while 0 <= j < len(self.tiles) and sections.section_of(self.tiles[j]) != section:
            j += step
        if 0 <= j < len(self.tiles):
            self.tiles[idx], self.tiles[j] = self.tiles[j], self.tiles[idx]
            self._save()
        return {"ok": True}

    def _move_action(self, action_id: str, delta: int) -> dict:
        for section in (sections.UTILITIES, sections.SETTINGS):
            ids = [item["id"] for item in self._items(section)]
            if action_id not in ids:
                continue
            i = ids.index(action_id)
            j = i + (1 if delta > 0 else -1)
            if 0 <= j < len(ids):
                ids[i], ids[j] = ids[j], ids[i]
                self.settings["action_order"][section] = ids
                self._save()
            return {"ok": True}
        return {"ok": False}

    # --- internals -----------------------------------------------------------------------

    def _tile(self, tile_id: str) -> config.Tile | None:
        return next((t for t in self.tiles if t.id == tile_id), None)

    def _next_color(self) -> str:
        return config.PALETTE[len(self.tiles) % len(config.PALETTE)]

    def _save(self) -> None:
        try:
            config.save(self.tiles, self.path, settings=self.settings)
        except OSError:
            pass  # the page keeps working; the change is not persisted

    def _shell_on(self) -> bool:
        return "gamenow" in system.shell_value().lower()

    def _toggle_startup(self) -> str:
        new_state = not self.startup_on
        try:
            win.set_startup(new_state, startup_command())
        except OSError as exc:
            return f"Could not change startup setting: {exc}"
        self.startup_on = new_state
        return "GameNow will start with Windows." if new_state else "GameNow will not start with Windows."

    def _hide(self) -> None:
        self.hidden = True
        if self.window is not None:
            self.window.hide()

    def _restore(self) -> None:
        self.hidden = False
        self.watch = None
        self.launching = None
        self.active_tile = None
        if self.window is not None:
            self.window.show()
            # Windows keeps the last app in front unless GameNow insists.
            system.force_foreground(self._hwnd(LAUNCHER_TITLE))
            self._run_js("window.gn && window.gn.splash(null); window.gn && window.gn.refresh()")
        threading.Thread(target=self._load_steam_history, daemon=True).start()

    def _hwnd(self, title: str) -> int:
        """Native handle of one of GameNow's own windows, by title."""
        for hwnd in system.windows_of(os.getpid()):
            if system.window_title(hwnd) == title:
                return hwnd
        return 0

    def _toast(self, message: str) -> None:
        self._run_js(f"window.gn && window.gn.toast({json.dumps(message)})")

    def _set_update_status(self, status: str) -> None:
        self.update_status = status
        self._run_js("window.gn && window.gn.refresh()")

    def _check_and_update(self, auto: bool) -> None:
        """auto=True: startup check, only reports. auto=False: from Settings, installs when found."""
        token = updater.read_token()
        self._set_update_status("Checking...")
        try:
            info = updater.fetch_latest(token)
        except updater.UpdateError as exc:
            self._set_update_status("Check failed")
            self._toast(str(exc))
            return
        if info is None:
            self._set_update_status("No build published yet")
            if not auto:
                self._toast("No published build was found on GitHub.")
            return
        if not updater.is_newer(BUILD_ID, info.tag):
            self._set_update_status("Up to date")
            if not auto:
                self._toast("GameNow is up to date.")
            return

        self.update = info
        if auto:
            self._set_update_status("Update available")
            self._toast("An update is available. Open Settings and choose Update GameNow.")
            return
        if not updater.is_frozen():
            self._set_update_status("Update available")
            self._toast("This is a source run. Build the exe to install updates.")
            return

        self._set_update_status("Downloading...")
        dest = updater.download_path(Path(sys.executable))
        try:
            updater.download(info, token, dest)
        except updater.UpdateError as exc:
            self._set_update_status("Download failed")
            self._toast(str(exc))
            return
        self._toast("Update downloaded. GameNow will restart.")
        time.sleep(1.5)  # give the toast a moment on screen
        try:
            updater.install_and_restart(dest, Path(sys.executable))
        except OSError as exc:
            log.write(f"update: could not install: {exc}")
            self._set_update_status("Install failed")
            self._toast(f"Could not install the update: {exc}")
            return
        if self.window is not None:
            self.window.destroy()

    def _run_js(self, script: str) -> None:
        if self.window is None:
            return
        try:
            self.window.evaluate_js(script)
        except Exception:
            pass  # window closing or page not ready yet

    def _emit(self, name: str) -> None:
        self._run_js(f"window.gn && window.gn.onInput({json.dumps(name)})")

    # --- background work -----------------------------------------------------------------

    def on_started(self) -> None:
        """Runs once the window exists: starts the controller and recall loop, and checks for updates."""
        log.write(f"startup: window created after {self._elapsed()} (build {BUILD_ID[:7]})")
        threading.Thread(target=self._input_loop, daemon=True).start()
        if self._start_threads:
            threading.Thread(target=self._deferred_start, daemon=True).start()

    def on_page_loaded(self) -> None:
        """pywebview fires this after every navigation; only the first one is startup."""
        if not getattr(self, "_logged_page_load", False):
            self._logged_page_load = True
            log.write(f"startup: page loaded after {self._elapsed()}")

    def _deferred_start(self) -> None:
        """Icon builds (PowerShell) and the update check (network) wait until the library is
        on screen, so they do not compete with the web view while it starts."""
        self._page_ready.wait(timeout=60)
        self._load_steam_history()   # fills the Recent shelf; a fraction of a second
        time.sleep(3)
        threading.Thread(target=self._icon_worker, daemon=True).start()
        threading.Thread(target=self._art_worker, daemon=True).start()
        self._queue_all_art(force=False)
        self._check_and_update(True)

    # --- SteamGridDB artwork ----------------------------------------------------------------

    def _wants_art(self, tile: config.Tile) -> bool:
        # Stock tiles bring their own artwork; websites rarely exist on SteamGridDB.
        return not stock.is_stock(tile.id) and tile.kind in (config.STEAM, config.PROGRAM, config.STORE)

    def _queue_art(self, tile: config.Tile, force: bool = False) -> bool:
        if not self._wants_art(tile) or not griddb.read_key():
            return False
        if not force and (tile.id in self._art_attempted or griddb.art_path(tile.id, "grid")):
            return False
        self._art_attempted.add(tile.id)
        self._art_jobs.put(tile)
        return True

    def _queue_all_art(self, force: bool) -> int:
        return sum(1 for tile in list(self.tiles) if self._queue_art(tile, force))

    def _art_worker(self) -> None:
        while True:
            tile = self._art_jobs.get()
            key = griddb.read_key()
            if not key or not self._art_enabled or self._tile(tile.id) is None:
                continue
            try:
                got_grid, got_hero = griddb.fetch(tile, key)
            except griddb.GridDBError as exc:
                log.write(f"steamgriddb: '{tile.name}': {exc}")
                if "rejected the API key" in str(exc):
                    self._art_enabled = False
                    self._toast(str(exc))
                continue
            except Exception as exc:  # never let one bad reply stop the worker
                log.write(f"steamgriddb: '{tile.name}' failed: {exc}")
                continue
            log.write(f"steamgriddb: '{tile.name}' grid={'yes' if got_grid else 'no'} "
                      f"hero={'yes' if got_hero else 'no'}")
            if got_grid or got_hero:
                self._run_js("window.gn && window.gn.refresh()")
            time.sleep(0.3)  # be gentle with the API

    def _input_loop(self) -> None:
        controller = win.Controller()
        self.controller = controller
        log.write(f"controller: XInput {'found' if controller.available else 'missing'}, "
                  f"Guide button {'readable' if controller.guide else 'not readable'}")
        prev_buttons = 0
        stick_held = False
        stick_next = 0.0
        web_held: str | None = None
        web_next = 0.0
        mapper = None
        mapper_mode = padmodes.OFF
        next_watch = 0.0
        last = time.monotonic()
        while True:
            now = time.monotonic()
            dt, last = now - last, now
            pad = controller.read()
            buttons = pad.buttons if pad is not None else 0
            pressed = buttons & ~prev_buttons
            combo = self.settings["menu_buttons"]
            menu_combo = (pad is not None and self._capture is None
                          and padmodes.quick_menu_pressed(prev_buttons, buttons, combo))
            prev_buttons = buttons

            # Leave mouse/keyboard mode whenever the app is not the thing on screen.
            want = (self._pad_mode(self.active_tile)
                    if self.hidden and not self.menu_open and not self.web_mode else padmodes.OFF)
            if want != mapper_mode:
                if mapper is not None:
                    self._apply_pad_actions(mapper.release())
                mapper, mapper_mode = padmodes.mapper_for(want, combo), want
                if want != padmodes.OFF:
                    log.write(f"controller: {padmodes.MODE_LABELS[want].lower()} mode on")

            if self.menu_open:
                if menu_combo:
                    self._close_menu()
                elif pad is not None:
                    name = next((n for n, m in MENU_BUTTONS if pressed & m), None)
                    if name is None:
                        name, stick_held, stick_next = _stick_direction(pad, now, stick_held, stick_next)
                    if name:
                        self._menu_js(f"window.ov && window.ov.onInput({json.dumps(name)})")
                time.sleep(INPUT_LOOP_FAST)
                continue

            if menu_combo:
                self._open_menu()
                time.sleep(INPUT_LOOP_FAST)
                continue

            if self.web_mode:
                # Website on screen: Back (View) or the recall hotkey returns to the launcher;
                # everything else drives the page through the controller layer (pad.js).
                if self.recall.consume():
                    self._close_web()
                if pad is None:
                    web_held = None
                elif pressed & win.BUTTON["back"]:
                    self._close_web()
                else:
                    for button, command in WEB_BUTTONS:
                        if pressed & win.BUTTON[button]:
                            self._web_command(command)
                            if command in ("up", "down", "left", "right"):
                                web_held, web_next = command, now + WEB_REPEAT_DELAY
                    # Held D-pad repeats.
                    if web_held and pad.buttons & win.BUTTON[web_held]:
                        if now >= web_next:
                            self._web_command(web_held)
                            web_next = now + WEB_REPEAT_EVERY
                    else:
                        web_held = None
                    # Left stick scrolls.
                    if abs(pad.ly) > WEB_SCROLL_DEADZONE:
                        strength = (abs(pad.ly) - WEB_SCROLL_DEADZONE) / (1 - WEB_SCROLL_DEADZONE)
                        up = pad.ly > 0  # stick up scrolls the page up (negative y)
                        self._web_command("scroll", round(strength * WEB_SCROLL_SPEED * (-1 if up else 1)))
                time.sleep(INPUT_LOOP_FAST)
                continue

            if self.hidden:
                if self.recall.consume():
                    self._restore()
                elif now >= next_watch:
                    next_watch = now + WATCH_EVERY
                    if self.watch is not None and self.watch.poll():
                        self._restore()
                if mapper is not None and pad is not None:
                    self._apply_pad_actions(mapper.step(pad, dt, now))
                time.sleep(INPUT_LOOP_MOUSE if mapper is not None else INPUT_LOOP_HIDDEN)
                continue

            self.recall.consume()  # discard presses while already visible
            if self._capture is not None:
                self._capture_step(buttons, now)
                time.sleep(INPUT_LOOP_FAST)
                continue
            if self.launching is not None:
                if now >= next_watch:
                    next_watch = now + WATCH_EVERY
                    self._launch_step(now, cancel=False)
                if pressed & (win.BUTTON["b"] | win.BUTTON["back"]):
                    self._launch_step(now, cancel=True)
                time.sleep(INPUT_LOOP_FAST)
                continue
            if pad is None:
                stick_held = False
            else:
                for name, mask in BUTTON_NAMES.items():
                    if pressed & mask:
                        if mask & combo and padmodes._chording(buttons, combo):
                            break  # reaching for the quick menu, not navigating
                        self._emit(name)
                        break  # one press per frame keeps navigation predictable
                else:
                    name, stick_held, stick_next = _stick_direction(pad, now, stick_held, stick_next)
                    if name:
                        self._emit(name)
            time.sleep(INPUT_LOOP_FAST)

    # --- quick menu -------------------------------------------------------------------------

    def _menu_js(self, script: str) -> None:
        menu = self.menu
        if menu is None:
            return
        try:
            menu.evaluate_js(script)
        except Exception:
            pass

    def _open_menu(self) -> None:
        if self.menu_open or self._menu_busy:
            return
        self._menu_busy = True
        # Remember what was in front: that is the app "Close" refers to.
        self._menu_target = system.foreground()
        threading.Thread(target=self._show_menu, daemon=True).start()

    def _show_menu(self) -> None:
        try:
            if self.menu is None:
                import webview

                ready = threading.Event()
                menu = webview.create_window(
                    MENU_TITLE, url=MENU_HTML.as_uri(), js_api=MenuApi(self), width=560, height=900,
                    frameless=True, on_top=True, hidden=True, background_color="#0b1018",
                )
                menu.events.loaded += ready.set
                menu.events.closed += self._on_menu_closed
                self.menu = menu
                if not ready.wait(10):
                    log.write("menu: page did not load within 10s")
            system.set_taskbar_visible(False)   # it would pop up over a full-screen app
            self.menu.show()
            hwnd = self._hwnd(MENU_TITLE)
            system.place_right(hwnd, over=self._menu_target[0])
            system.force_foreground(hwnd)
            self.menu_open = True
            self._menu_js("window.ov && window.ov.open()")
            log.write(f"menu: opened over '{self._menu_target[2]}'")
        except Exception as exc:
            log.write(f"menu: could not open: {exc}")
            self.menu_open = False
            system.set_taskbar_visible(True)
        finally:
            self._menu_busy = False

    def _close_menu(self, refocus: bool = True) -> None:
        if not self.menu_open:
            return
        self.menu_open = False
        try:
            self.menu.hide()
        except Exception as exc:
            log.write(f"menu: could not hide: {exc}")
        system.set_taskbar_visible(True)
        if not refocus:
            return
        if not self.hidden and not self.web_mode:
            system.force_foreground(self._hwnd(LAUNCHER_TITLE))
        elif self._menu_target[0]:
            system.force_foreground(self._menu_target[0])   # give the app its input back

    def _on_menu_closed(self) -> None:
        self.menu = None
        self.menu_open = False
        system.set_taskbar_visible(True)

    def _menu_app(self) -> str | None:
        """Name of the app the menu can close, or None when there is nothing safe to close."""
        if self.web_mode and self._web is not None:
            return getattr(self._web, "title", None) or "the website"
        hwnd, pid, title = self._menu_target
        if not hwnd or system.is_protected(pid, system.process_name(pid), self._pids()):
            return None
        if self.active_tile is not None and self.active_tile.id != "desktop":
            return self.active_tile.name
        return title or system.process_name(pid) or "this app"

    def menu_state(self) -> dict:
        items = []
        if self.hidden or self.web_mode:
            items.append({"id": "home", "label": "Back to GameNow", "icon": "\u2302"})
        items.append({"id": "volume", "label": "Volume", "icon": "\U0001F50A",
                      "hint": "Left / right to change, A to mute", "slider": True})
        if self.hidden and self.active_tile is not None:
            mode = self._pad_mode(self.active_tile)
            items.append({"id": "mode", "label": "Controller as", "icon": "\U0001F3AE",
                          "value": padmodes.MODE_LABELS[mode],
                          "hint": "Mouse: sticks move and scroll, RT clicks. Keyboard: D-pad arrows, "
                                  "A Enter, B Escape."})
        app = self._menu_app()
        if app:
            items.append({"id": "close", "label": f"Close {app}", "icon": "\u2715",
                          "confirm": f"Close {app}? Unsaved progress may be lost."})
        items += [
            {"id": "hdr", "label": "Toggle HDR", "icon": "\u2600", "hint": "Same as Win+Alt+B"},
            {"id": "desktop", "label": "Windows desktop", "icon": "\u229E"},
            {"id": "sleep", "label": "Sleep", "icon": "\u263E", "confirm": "Put the PC to sleep?"},
            {"id": "restart", "label": "Restart", "icon": "\u21BB", "confirm": "Restart the PC?"},
            {"id": "shutdown", "label": "Shut down", "icon": "\u23FB", "confirm": "Shut down the PC?"},
            {"id": "dismiss", "label": "Close menu", "icon": "\u2190"},
        ]
        return {"items": items, "status": self.status()}

    def menu_action(self, action: str, arg: str = "") -> dict:
        log.write(f"menu: {action} {arg}".rstrip())
        if action == "volume":
            if arg == "mute":
                system.volume("mute")
            elif arg in ("up", "down"):
                system.volume(arg)
                system.volume(arg)   # one press is only 2%
            return {}
        if action == "mode":
            tile = self.active_tile
            if tile is not None:
                self.settings["pad_modes"][tile.id] = padmodes.next_mode(self._pad_mode(tile))
                self._save()
            return {"refresh": True}
        if action in ("dismiss", "home", "hdr", "desktop", "close", "sleep", "restart", "shutdown"):
            # Hiding windows from inside the menu's own call into Python is asking for trouble;
            # answer the page first.
            threading.Timer(0.05, self._menu_do, args=(action,)).start()
            return {}
        return {"message": "Unknown action."}

    def _menu_do(self, action: str) -> None:
        if action == "dismiss":
            self._close_menu()
            return
        if action == "home":
            self._close_menu(refocus=False)
            if self.web_mode:
                self._close_web()
            elif self.hidden:
                self._restore()
            return
        if action == "hdr":
            self._close_menu()
            system.toggle_hdr()
            return
        if action == "desktop":
            self._close_menu(refocus=False)
            if self.web_mode:
                self._close_web()
            if not self.hidden:
                self.watch = None
                self._hide()
            self.active_tile = DESKTOP   # the controller drives the mouse on the desktop
            if system.explorer_running():
                system.tap("lwin", "d")
            else:
                system.start_explorer()
            return
        if action == "close":
            self._close_menu(refocus=False)
            threading.Thread(target=self._close_app, daemon=True).start()
            return
        if action in ("sleep", "restart", "shutdown"):
            self._close_menu(refocus=False)
            time.sleep(0.5)
            try:
                getattr(system, action)()
            except Exception as exc:
                log.write(f"menu: {action} failed: {exc}")

    def _close_app(self) -> None:
        """Close the app that was in front: politely first, then by force."""
        if self.web_mode:
            self._close_web()
            return
        hwnd, pid, title = self._menu_target
        if not hwnd or system.is_protected(pid, system.process_name(pid), self._pids()):
            return
        system.close_window(hwnd)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline and system.pid_alive(pid):
            time.sleep(0.2)
        if system.pid_alive(pid):
            log.write(f"menu: '{title}' (pid {pid}) did not close; ending it")
            system.kill_tree(pid)
        else:
            log.write(f"menu: '{title}' closed")
        if self.hidden:
            self._restore()

    def status(self) -> dict:
        """Controllers with battery level, and the network connection, for the status bar."""
        at, cached = self._status
        if cached and time.monotonic() - at < STATUS_EVERY:
            return cached
        pads = []
        controller = self.controller
        if controller is not None:
            for pad in controller.read_all():
                pads.append({"slot": pad.index + 1, "battery": controller.battery(pad.index)})
        result = {"pads": pads, "network": system.network()}
        self._status = (time.monotonic(), result)
        return result

    def _capture_step(self, buttons: int, now: float) -> None:
        """Recording new quick menu buttons: wait for every button to be let go (the A press
        that opened this), then take everything held together until all are released again."""
        cap = self._capture
        if cap is None:
            return
        if now > cap["until"]:
            self._capture = None
            self._run_js("window.gn && window.gn.captured({done: true, ok: false, "
                         "message: 'Nothing was pressed, so the quick menu buttons did not change.'})")
            return
        if not cap["armed"]:
            cap["armed"] = buttons == 0
            return
        if buttons:
            cap["union"] |= buttons
            self._run_js(f"window.gn && window.gn.captured({json.dumps({'live': padmodes.combo_label(cap['union'])})})")
            return
        combo, cap["union"] = cap["union"], 0
        if not combo:
            return
        if combo == win.BUTTON["b"]:
            self._capture = None
            self._run_js("window.gn && window.gn.captured({done: true, ok: false, cancelled: true})")
            return
        problem = padmodes.check_combo(combo)
        if problem:
            self._run_js(f"window.gn && window.gn.captured({json.dumps({'ok': False, 'message': problem})})")
            return
        self._capture = None
        self.settings["menu_buttons"] = combo
        self._save()
        label = padmodes.combo_label(combo)
        log.write(f"quick menu buttons set to {label}")
        self._run_js(f"window.gn && window.gn.captured({json.dumps({'done': True, 'ok': True, 'label': label})})")

    def _apply_pad_actions(self, actions: list[tuple]) -> None:
        for action in actions:
            try:
                kind = action[0]
                if kind == "move":
                    system.mouse_move(action[1], action[2])
                elif kind == "wheel":
                    system.mouse_wheel(action[1])
                elif kind == "hwheel":
                    system.mouse_wheel(action[1], horizontal=True)
                elif kind == "button":
                    system.mouse_button(action[1], action[2])
                elif kind == "tap":
                    system.tap(action[1])
                elif kind == "key":
                    system.key(action[1], action[2])
            except Exception as exc:
                log.write(f"controller: could not send {action}: {exc}")

    def _queue_icon(self, tile: config.Tile) -> None:
        if tile.kind in (config.WEB, config.STORE) or stock.icon_file(tile.id) is not None:
            return
        if tile.id in self._icon_attempted or icons.icon_path(tile).exists():
            return
        self._icon_attempted.add(tile.id)
        with self._icon_lock:
            self._icon_jobs.append(tile)

    def _icon_worker(self) -> None:
        while True:
            tile = None
            with self._icon_lock:
                if self._icon_jobs:
                    tile = self._icon_jobs.pop(0)
            if tile is None:
                time.sleep(0.5)
                continue
            try:
                built = icons.build(tile)
            except Exception as exc:
                log.write(f"icon worker error for '{tile.name}': {exc}")
                built = False
            if built:
                self._run_js("window.gn && window.gn.refresh()")


class PageApi:
    """The only methods the launcher page can call (pywebview exposes every public attribute
    of the js_api object, recursively, so Api itself is never handed to pywebview)."""

    def __init__(self, api: Api) -> None:
        self._api = api

    def state(self) -> dict:
        return self._api.state()

    def activate(self, item_id: str) -> dict:
        return self._api.activate(item_id)

    def add_tile(self, kind: str, target: str, name: str) -> dict:
        return self._api.add_tile(kind, target, name)

    def pick_exe(self) -> str:
        return self._api.pick_exe()

    def remove(self, tile_id: str) -> dict:
        return self._api.remove(tile_id)

    def move(self, tile_id: str, delta: int) -> dict:
        return self._api.move(tile_id, delta)

    def set_griddb_key(self, key: str) -> dict:
        return self._api.set_griddb_key(key)

    def status(self) -> dict:
        return self._api.status()


class MenuApi:
    """The only methods the quick menu page can call."""

    def __init__(self, api: Api) -> None:
        self._api = api

    def state(self) -> dict:
        return self._api.menu_state()

    def action(self, action: str, arg: str = "") -> dict:
        return self._api.menu_action(str(action), str(arg or ""))


def main() -> None:
    import webview

    log.install_crash_logging()
    log.write(f"startup: Python running {_since_launch()} after the exe was launched")
    if updater.is_frozen():
        updater.wait_for_previous(sys.argv)
        updater.cleanup_old(Path(sys.executable))
    win.set_dpi_aware()
    system.repair_taskbar()
    import atexit
    atexit.register(system.repair_taskbar)
    api = Api()
    # A file:// URL loads the page directly. A plain path would make pywebview start its
    # built-in HTTP server on every launch.
    # Plain file URL only: WebView2 on Windows reads "?..." as part of the file name.
    api.index_url = INDEX_HTML.as_uri()
    window = webview.create_window(
        "GameNow", url=api.index_url, js_api=PageApi(api),
        fullscreen=True, on_top=True, background_color="#05070d",
    )
    api.window = window
    window.events.loaded += api.on_page_loaded
    # A persistent profile lets WebView2 reuse its data between launches instead of building
    # and deleting a private profile each time. Website sign-ins persist as a result.
    storage = config.APP_DIR / "webview"
    storage.mkdir(parents=True, exist_ok=True)
    webview.start(api.on_started, private_mode=False, storage_path=str(storage))


def _since_launch() -> str:
    """Time between the user launching the exe and Python starting. A one-file build unpacks
    itself first, in a parent process, so measure from that process when there is one."""
    try:
        import psutil
        proc = psutil.Process()
        start = proc.create_time()
        parent = proc.parent()
        if getattr(sys, "frozen", False) and parent is not None and parent.name() == proc.name():
            start = parent.create_time()
        return f"{time.time() - start:.1f}s"
    except Exception:
        return "unknown"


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
