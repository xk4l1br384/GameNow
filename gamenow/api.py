"""The launcher back end. Methods on `Api` are reached from the pages through `PageApi`/`MenuApi`."""
from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path

from . import config, hotkey, launcher, log, providers, steamstore, stock, updater, win
from .build_info import BUILD_ID
from .services.common import INDEX_HTML
from .services.facades import MenuApi, PageApi  # noqa: F401  (re-exported)
from .services.inputloop import InputMixin
from .services.library import LibraryMixin
from .services.plexsvc import PlexMixin
from .services.remotesvc import RemoteMixin
from .services.quickmenu import QuickMenuMixin
from .services.session import SessionMixin
from .services.settings_actions import SettingsMixin


class Api(LibraryMixin, SessionMixin, SettingsMixin, InputMixin, QuickMenuMixin, PlexMixin, RemoteMixin):
    """Methods here are callable from the page as `pywebview.api.<name>()`; each returns a promise."""

    def __init__(self, config_path: Path = config.CONFIG_PATH, start_threads: bool = True) -> None:
        self.window = None
        self.path = config_path
        # One read and one parse; a damaged file is moved aside and the last good copy used.
        loaded = config.open_config(config_path)
        self.config_status, self._config_notice = loaded.status, loaded.notice
        self.tiles = config.tiles_from(loaded.data)
        self.settings = config.settings_from(loaded.data)
        self.tiles = stock.ensure(self.tiles, self.settings["hidden_stock"])
        self.item_state = config.items_from(loaded.data)   # per-item history and choices
        self.playlog = config.playlog_from(loaded.data)     # play sessions, 90 days (stats.py)
        # Saving: a snapshot is taken under _state_lock and numbered; writes happen in number
        # order under _write_lock, and a snapshot older than one already written is dropped.
        self._state_lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._save_seq = 0
        self._saved_seq = 0
        self.save_failed = False
        self._steam_minutes: dict[str, int] = {}            # Steam's own playtime per App ID
        self._web_started: tuple[str, float] | None = None  # website tile id, monotonic start
        self.store_cache = steamstore.StoreCache(config_path.parent / "steam_store.json")
        self._coop_busy = threading.Lock()
        self.registry = providers.default_registry(win.steam_path)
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
        self._focus_after: str | None = None   # item id to select again when the app ends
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
        self._plex_init()
        self._remote_init()
        for tile in self.tiles:
            self._queue_icon(tile)

    def _toast(self, message: str) -> None:
        self._run_js(f"window.gn && window.gn.toast({json.dumps(message)})")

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
        if self._start_threads and self.settings["remote"]:
            self._remote_start()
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
        threading.Thread(target=self._plex_loop, daemon=True).start()
        threading.Thread(target=self._check_coop, daemon=True).start()
        self._check_and_update(True)
