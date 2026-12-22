"""The launcher back end. Methods on `Api` are reached from the pages through `PageApi`/`MenuApi`."""
from __future__ import annotations

import json
import queue
import threading
import time
from pathlib import Path

import sys

from . import config, hotkey, launcher, log, preview_mode, profiles, providers, steamcover, steamstore, steam_catalog, stock, supervision, system, updater, win
from .build_info import BUILD_ID
from .services.common import INDEX_HTML
from .services.facades import MenuApi, PageApi  # noqa: F401  (re-exported)
from .services.inputloop import InputMixin
from .services.ambient import AmbientMixin
from .services.artwork import ArtworkMixin
from .services.cards import CardsMixin
from .services.coop import CoopMixin
from .services.folderpick import FolderPickMixin
from .services.layoutsvc import LayoutMixin
from .services.importing import ImportMixin
from .services.library import LibraryMixin
from .services.playtime import PlayTimeMixin
from .services.plexsvc import PlexMixin
from .services.podcastsvc import PodcastMixin
from .services.remotesvc import RemoteMixin
from .services.quickmenu import QuickMenuMixin
from .services.session import SessionMixin
from .services.settings_actions import SettingsMixin
from .services.storage import CapturesMixin, StorageMixin
from .services.network import NetworkMixin
from .services.notices import NoticesMixin
from .services.profilesvc import ProfilesMixin
from .services.updates import UpdatesMixin


class Api(LibraryMixin, CardsMixin, ArtworkMixin, ImportMixin, PlayTimeMixin, CoopMixin, AmbientMixin,
          SessionMixin, SettingsMixin, InputMixin, QuickMenuMixin, PlexMixin, PodcastMixin, RemoteMixin, StorageMixin, CapturesMixin, NetworkMixin, NoticesMixin, ProfilesMixin,
          UpdatesMixin, FolderPickMixin, LayoutMixin):
    """Methods here are callable from the page as `pywebview.api.<name>()`; each returns a promise."""

    def __init__(self, config_path: Path = config.CONFIG_PATH, start_threads: bool = True,
                 safe_mode: bool = False) -> None:
        self.window = None
        self._shutdown = threading.Event()
        self._close_lock = threading.Lock()
        self.path = config_path
        self._steam_catalog = steam_catalog.CatalogStore(Path(config_path).parent / "steam_catalog.json")
        self._steam_install_lock = threading.RLock()
        self._steam_install_sent = {}
        self._steam_setup = None
        self._steam_setup_lock = threading.RLock()
        # Safe mode: started by the supervisor after repeated crashes. Only the essentials run
        # (no artwork, Plex, updates, phone remote or library checks) and the page offers ways out.
        self.safe_mode = safe_mode
        self.exit_code = 0   # what the process exits with (75 asks the supervisor to restart it)
        # One read and one parse; a damaged file is moved aside and the last good copy used.
        loaded = config.open_config(config_path)
        self.config_status, self._config_notice = loaded.status, loaded.notice
        self.data_dir = profiles.data_dir(config_path)   # shared by every profile
        rolled_back = supervision.rolled_back_notice(self.data_dir)
        if rolled_back:
            self._config_notice = (self._config_notice + " " + rolled_back).strip()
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
        self.store_cache = steamstore.StoreCache(self.data_dir / "steam_store.json")
        self._coop_busy = threading.Lock()
        self.registry = providers.default_registry(win.steam_path)
        self._uri_cache: dict[Path, tuple[float, str | None]] = {}
        self.startup_on = not preview_mode.ENABLED and win.startup_enabled()
        self.watch: launcher.RunWatch | None = None
        self.hidden = False
        self.web_mode = False          # True while a website is shown full screen
        self._web = None               # the separate website window, while one is open
        self._web_jobs: queue.Queue | None = None   # scripts for the website window
        self.update: updater.UpdateInfo | None = None
        self.update_status = "Preview: manual updates" if preview_mode.ENABLED else "Not checked"
        self._upd_init()   # the preview's signed in-app updater (issue #22)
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
        self._launch_wall = 0.0   # wall-clock time of the last launch (#42 handoff)
        self._local_nudge_at = 0.0   # next check for a game window left behind GameNow (#42)
        self._steam_front_candidate: tuple[int, int] | None = None
        self._steam_front_since: float | None = None
        self._steam_front_matched = False
        self._front_retry_at = 0.0
        self._steam_splash_lowered = False
        self._cover: steamcover.Cover | None = None   # Steam game with GameNow left behind it
        self._steam_ontop_deferred = False   # lowered after a Steam time limit (#33)
        self._steam_covered = False   # ...and GameNow is not known to be in front
        self._deferred_return_pending = False   # seen local exit waiting for safe foreground/blank settle
        self._deferred_empty_since: float | None = None
        self._deferred_return_lock = threading.Lock()   # one deferred return, automatic or explicit
        self.active_tile: config.Tile | None = None   # the app GameNow last started
        self._focus_after: str | None = None   # item id to select again when the app ends
        self._activate_lock = threading.Lock()
        self._activating = False
        self._youtube_recovery: tuple[int, str] | None = None   # (attempt, origin_id) for browser fallback
        self._youtube_attempt: int = 0
        self._launch_token: int = 0
        # Quick menu
        self.menu = None                 # its window, created the first time it opens
        self.menu_open = False
        self._inline_menu = False
        self._menu_busy = False
        self._menu_lock = threading.RLock()
        self._menu_gen: int = 0
        self._menu_target: tuple[int, int, str] = (0, 0, "")   # app in front when it opened
        self._menu_target_started: float | None = None
        self._menu_close_tokens: dict[str, tuple[str, dict]] = {}
        self._menu_pending_close: tuple[int, str, dict] | None = None
        self._own_snapshot: tuple[float, dict[int, float | None]] = (0.0, {})
        self.controller: win.Controller | None = None
        self._capture: dict | None = None   # recording new quick menu buttons
        self._status: tuple[float, dict] = (0.0, {})
        # Recently played (Steam's history, read in the background)
        self._steam_played: dict[str, int] = {}
        self._steam_names: dict[str, str] = {}
        self._installed_sources: dict[str, set[str]] = {}
        self._discovery_lock = threading.Lock()
        self._folder_candidates: dict[str, config.Tile] = {}
        self._folder_token = ""
        self._ftree_lock = threading.Lock()      # the controller folder tree (services/folderpick.py)
        self._ftree_token = ""
        self._ftree_paths: list[str] = []
        self._plex_init()
        self._pod_init()
        self._remote_init()
        for tile in self.tiles:
            self._queue_icon(tile)

    def on_launcher_closing(self) -> None:
        """Stop input, new window creation, and any pending menu close before the main window is destroyed."""
        self._shutdown.set()
        self.steam_setup_cancel()
        self._retire_menu_generation()

    def _close_auxiliary_windows(self) -> None:
        # Detach before destroy: a website's closed event must not restore the launcher.
        with self._close_lock:
            menu, self.menu = self.menu, None
            web, self._web = self._web, None
            jobs, self._web_jobs = self._web_jobs, None
            self.menu_open = self.web_mode = self._inline_menu = False
            self._retire_menu_generation()
            self.watch = None
            self._cover = None
            self._youtube_recovery = None
        if jobs is not None:
            try:
                jobs.put_nowait(None)
            except queue.Full:
                pass
        for window in (menu, web):
            if window is not None:
                try:
                    window.destroy()
                except Exception as exc:
                    log.write(f"shutdown: could not close auxiliary window: {exc}")
        system.repair_taskbar()

    def on_launcher_closed(self) -> None:
        self.on_launcher_closing()
        self.window = None
        self._close_auxiliary_windows()
        self._remote_stop()
        self._pod_shutdown()   # the player went with the page; stop the audio relay too
        log.write("shutdown: launcher and auxiliary windows closed")

    def request_exit(self) -> None:
        """Return the bridge response first; then close every owned window, not just Home."""
        if self._shutdown.is_set():
            return
        self.on_launcher_closing()
        self.exit_code = 0

        def finish():
            self._close_auxiliary_windows()
            window = self.window
            if window is not None:
                window.destroy()

        if self.window is None:
            finish()
            return
        timer = threading.Timer(0.05, finish)
        timer.daemon = True
        timer.start()

    def _toast(self, message: str) -> None:
        self._run_js(f"window.gn && window.gn.toast({json.dumps(message)})")

    def _run_js(self, script: str) -> None:
        if self._shutdown.is_set() or self.window is None:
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
        if preview_mode.ENABLED:
            # Only now: window.show() cannot complete before webview.start() is running, so an
            # earlier registration would replay a queued restore before the window can answer.
            preview_mode.set_restore_handler(self.bring_forward)
        if self.safe_mode:
            log.write("startup: safe mode (only the essentials run)")
            return
        if self._start_threads and not preview_mode.ENABLED and self.settings["remote"]:
            self._remote_start()
        if self._start_threads:
            threading.Thread(target=self._deferred_start, daemon=True).start()

    def on_page_loaded(self) -> None:
        """pywebview fires this after every navigation; only the first one is startup."""
        if not getattr(self, "_logged_page_load", False):
            self._logged_page_load = True
            log.write(f"startup: page loaded after {self._elapsed()}")
            if self._start_threads and not self.safe_mode and updater.is_frozen() and not preview_mode.ENABLED:
                threading.Thread(target=self._become_healthy, daemon=True).start()

    def _become_healthy(self) -> None:
        """After running for a while, this build counts as working: only then is the previous
        version deleted (until then the supervisor can roll back to it)."""
        if preview_mode.ENABLED:
            return
        time.sleep(supervision.HEALTHY_AFTER)
        supervision.mark_healthy(BUILD_ID)
        updater.cleanup_old(Path(sys.executable))
        supervision.cleanup_installed()
        self._move_to_supervisor()

    def _move_to_supervisor(self) -> None:
        """Sign-in and shell settings from before the supervisor existed start GameNow
        directly; point them at the supervisor so crashes are recovered."""
        if preview_mode.ENABLED:
            return
        try:
            if self.startup_on and supervision.SUPERVISOR_EXE.lower() not in win.startup_value().lower():
                command = supervision.command("startup")
                if command:
                    win.set_startup(True, command)
                    log.write("supervisor: Start with Windows now goes through the supervisor")
            shell = system.shell_value()
            if "gamenow" in shell.lower() and supervision.SUPERVISOR_EXE.lower() not in shell.lower():
                command = supervision.command("shell")
                if command:
                    system.set_shell(command)
                    log.write("supervisor: the desktop replacement now goes through the supervisor")
        except OSError as exc:
            log.write(f"supervisor: could not update the sign-in settings: {exc}")

    def _deferred_start(self) -> None:
        """Icon builds (PowerShell) and the update check (network) wait until the library is
        on screen, so they do not compete with the web view while it starts."""
        self._page_ready.wait(timeout=60)
        if self._shutdown.is_set():
            return
        self._load_steam_history()   # fills the Recent shelf; a fraction of a second
        self._sync_installed_games()
        if self._shutdown.wait(3):
            return
        threading.Thread(target=self._icon_worker, daemon=True).start()
        threading.Thread(target=self._art_worker, daemon=True).start()
        self._queue_all_art(force=False)
        threading.Thread(target=self._plex_loop, daemon=True).start()
        threading.Thread(target=self._pod_loop, name="podcasts", daemon=True).start()
        threading.Thread(target=self._check_coop, daemon=True).start()
        threading.Thread(target=self._notice_watch, daemon=True).start()
        if not preview_mode.ENABLED:
            self._check_and_update(True)
        else:
            self._upd_after_start()
