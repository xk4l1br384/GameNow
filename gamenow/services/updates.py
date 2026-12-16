"""In-app updates for GameNow Obsidian Preview: Settings cards, checks and Update & Restart
(issue #22, D-71). The pieces it drives are pure or file-level modules: update_offer (which
GitHub release is an update), update_policy (when to check), update_feed (GitHub or the lab) and
update_install (staging, helper, trial and rollback).

The older GitHub "latest release" updater (updater.py) stays blocked in the preview (D-54).
"""
from __future__ import annotations

import dataclasses
import os
import sys
import threading
import time
from pathlib import Path

from .. import config, launcher, log, preview_mode, update_feed, update_install, update_offer, update_policy
from ..build_info import BUILD_NUMBER

LOOP_EVERY = 60.0        # how often the background loop looks at the schedule
GAME_POLL = 2.0          # while waiting for a game to finish
AFTER_GAME_GRACE = 5.0   # let GameNow come back to the front before it closes
LAUNCH_GRACE = 120.0     # a just-launched game may take this long to show its process
GONE_CONFIRM = 15.0      # a game's processes must stay gone this long (launchers hand over, games relaunch)


@dataclasses.dataclass
class _Tracked:
    """A game or app GameNow started, followed until its processes are verifiably gone, however
    the player moves between it and GameNow (issue #22: Hades kept running after returning Home)."""
    tile: config.Tile
    since: float
    seen: bool = False
    gone_since: float | None = None   # when its processes were last found missing


class UpdatesMixin:
    """Update GameNow, Update channel and Update & Restart (preview only)."""

    def _upd_init(self) -> None:
        self._upd_enabled = preview_mode.ENABLED
        self._upd_source = update_feed.source() if self._upd_enabled else None
        state = update_install.read_state() if self._upd_enabled else {"channel": update_offer.STABLE,
                                                                       "failed_builds": []}
        self._upd_channel = state["channel"]
        self._upd_failed = list(state["failed_builds"])
        self._upd_policy = update_policy.CheckPolicy(self._upd_channel)
        self._upd_lock = threading.Lock()
        self._upd_offer: update_offer.Offer | None = None
        self._upd_confirmation: tuple[str, update_offer.Offer] | None = None
        self._upd_phase = "idle"   # idle, downloading, waiting-game, restarting
        self._upd_cancel = threading.Event()
        self._upd_status = (self._upd_source.reason if self._upd_source and self._upd_source.kind == "none"
                            else "Not checked yet")
        self._upd_trial = update_install.trial_token(sys.argv) if self._upd_enabled else None
        self._upd_acked = False
        self._upd_announced: set[int] = set()
        self._upd_games: dict[tuple[str, str, str], _Tracked] = {}

    # --- what Settings shows ---------------------------------------------------------------

    def _upd_available(self) -> bool:
        return self._upd_enabled and self._upd_source is not None and self._upd_source.kind != "none"

    def _upd_cards(self) -> list[dict]:
        lab = self._upd_source is not None and self._upd_source.kind == "lab"
        channel = update_offer.CHANNEL_NAMES[self._upd_channel]
        check = {"id": "action:update-check", "kind": "action", "name": "Update GameNow",
                 "subtitle": self._upd_status + (" (test feed)" if lab else ""), "kicker": "Setting", "glyph": "UP",
                 "description": "Looks for a newer GameNow on your update channel. When one is found, "
                                "choose Update & Restart: GameNow downloads and checks it, waits for any "
                                "game to finish, then restarts. Your games and settings stay.",
                 "color": "#4caf50"}
        if self._upd_phase in ("downloading", "restarting") or self._upd_status.endswith("..."):
            check["busy"] = True
        if self._upd_offer is not None and self._upd_phase == "idle":
            check["badge"] = "New"
        return [
            check,
            {"id": "action:update-channel", "kind": "action", "name": "Update channel",
             "subtitle": channel, "kicker": "Setting", "glyph": "⇅",
             "description": "Stable gets tested releases. Preview gets new builds sooner. "
                            "Changing this never installs anything by itself, and never goes back "
                            "to an older build.",
             "color": "#43a047"},
        ]

    def _upd_set_status(self, status: str) -> None:
        self._upd_status = status
        self._run_js("window.gn && window.gn.refresh()")

    # --- actions ------------------------------------------------------------------------------

    def _update_action(self, action: str) -> dict:
        if not self._upd_enabled:
            return {"message": "Unknown action."}
        if action == "home-ready":
            self._upd_home_ready()
            return {"refresh": False}
        if not self._upd_available():
            return {"message": self._upd_status, "refresh": False}
        if action == "update-channel":
            return self._upd_switch_channel()
        if action == "update-check":
            if self._upd_phase in ("downloading", "waiting-game"):
                return {"refresh": False, "confirm": {
                    "title": "Cancel the update?",
                    "text": "GameNow keeps running the build you have now. You can update later.",
                    "yes": "Cancel update", "no": "Keep going", "choice": 1,
                    "then": "action:update-cancel"}}
            if self._upd_phase == "restarting":
                return {"refresh": False}
            if self._upd_offer is not None:
                return self._update_action("update-restart")
            self._upd_start_check(manual=True)
            return {"refresh": False}
        if action == "update-restart":
            with self._upd_lock:
                offer = self._upd_offer
                if offer is None or self._upd_phase != "idle":
                    return {"refresh": False}
                token = update_install.new_token()
                self._upd_confirmation = (token, offer)
            return {"refresh": False, "confirm": {
                "title": "Update & Restart?",
                "text": f"Build {offer.build} ({update_offer.CHANNEL_NAMES[offer.channel]}) is ready. GameNow "
                        "downloads it and checks it against the release checksum, then closes and starts the new build. "
                        "If a game is running, it waits until you finish. Your games and settings stay.",
                "yes": "Update & Restart", "then": f"action:update-restart-confirm:{token}"}}
        if action == "update-restart-confirm" or action.startswith("update-restart-confirm:"):
            token = action.partition(":")[2]
            with self._upd_lock:
                offer = self._upd_offer
                if (offer is None or self._upd_phase != "idle"
                        or self._upd_confirmation != (token, offer)):
                    return {"message": "This update confirmation is no longer valid. Check for updates again.",
                            "refresh": True}
                self._upd_confirmation = None
                self._upd_phase = "downloading"
                self._upd_cancel.clear()
            threading.Thread(target=self._upd_install, args=(offer,), name="update", daemon=True).start()
            return {"refresh": True}
        if action == "update-cancel":
            if self._upd_phase in ("downloading", "waiting-game"):
                self._upd_cancel.set()
            return {"refresh": False}
        return {"message": "Unknown action."}

    def _upd_switch_channel(self) -> dict:
        channels = update_offer.CHANNELS
        with self._upd_lock:
            if self._upd_phase != "idle":   # checked under the lock: no install can start meanwhile
                return {"message": "Finish or cancel the update first.", "refresh": False}
            new = channels[(channels.index(self._upd_channel) + 1) % len(channels)]
            self._upd_channel = new
            self._upd_offer = None   # an offer from the other channel no longer applies
            self._upd_confirmation = None
            self._upd_policy.set_channel(new)
        state = update_install.read_state()
        state["channel"] = new
        try:
            update_install.write_state(state)
        except OSError as exc:
            log.write(f"update: could not save the update channel: {exc}")
        log.write(f"update: channel set to {new}")
        self._upd_start_check(manual=True)
        return {"refresh": True}

    # --- checking -------------------------------------------------------------------------------

    def _upd_start_check(self, manual: bool) -> None:
        threading.Thread(target=self._upd_check, args=(manual,), name="update-check", daemon=True).start()

    def _upd_loop(self) -> None:
        """Automatic checks: once after Home opens, then every 12 hours while GameNow is open."""
        self._upd_policy.home_opened(time.monotonic())
        while not self._shutdown.is_set():
            if self._upd_policy.due(time.monotonic()):
                self._upd_check(manual=False)
            if self._shutdown.wait(LOOP_EVERY):
                return

    def _upd_check(self, manual: bool) -> None:
        while True:
            with self._upd_lock:
                ticket = self._upd_policy.begin(time.monotonic(), manual=manual)
            if ticket is None:
                return
            if manual and self._upd_phase == "idle":
                self._upd_set_status("Checking...")
            status, offer = self._upd_query(ticket.channel)
            with self._upd_lock:
                current = self._upd_policy.finish(ticket, time.monotonic())
                if current and self._upd_phase == "idle":
                    if offer != self._upd_offer:
                        self._upd_confirmation = None
                    self._upd_offer = offer
                    self._upd_status = status
                again = self._upd_policy.take_pending()
            if current:
                self._run_js("window.gn && window.gn.refresh()")
                if offer is not None and not manual and offer.build not in self._upd_announced:
                    self._upd_announced.add(offer.build)
                    self._notify(f"New update available: GameNow build {offer.build}. "
                                 "Open Settings and choose Update GameNow.", "⬆")
            else:
                log.write(f"update: result for the {ticket.channel} channel discarded (channel changed)")
            if not again:
                return
            manual = True

    def _upd_query(self, channel: str) -> tuple[str, update_offer.Offer | None]:
        """Read the channel's newest release and its checksum. Returns the status line and the
        offer when it is an update for this installation."""
        name = update_offer.CHANNEL_NAMES[channel]
        try:
            offer = self._upd_source.feed.read(channel)
        except update_feed.FeedError as exc:
            log.write(f"update: {channel} feed: {exc}")
            if exc.kind == update_feed.NO_RELEASE:
                return f"No {name} release yet", None
            return "Update feed unavailable", None
        except update_offer.OfferError as exc:
            log.write(f"update: {channel} release refused: {exc}")
            return "Update refused: the release's checksum file isn't valid", None
        outcome = update_offer.classify(offer.build, BUILD_NUMBER, self._upd_failed)
        if outcome == update_offer.AVAILABLE:
            log.write(f"update: build {offer.build} ({offer.tag}) available on {channel}")
            return f"Build {offer.build} is ready to install", offer
        if outcome == update_offer.SKIPPED:
            log.write(f"update: build {offer.build} failed here before; not offered again")
        return "You're up to date", None

    # --- installing -----------------------------------------------------------------------------

    def _upd_install(self, offer: update_offer.Offer) -> None:
        def progress(done: int, total: int) -> None:
            pct = int(done * 100 / total) if total else 100
            if pct != getattr(progress, "last", -1):
                progress.last = pct
                self._upd_set_status(f"Downloading {pct}%")

        def stop(status: str, toast: str = "") -> None:
            with self._upd_lock:
                self._upd_phase = "idle"
            update_install.discard_staged()
            self._upd_set_status(status)
            if toast:
                self._toast(toast)

        if preview_mode.test_profile() and self._upd_source.kind != "lab":
            # A disposable test package may read the real releases but never installs one: a
            # real build would run against the real profile (#22).
            log.write("update: test package; installs only from the test feed")
            return stop(f"Build {offer.build} is ready to install",
                        "Test packages install updates only from the test feed. Nothing was changed.")
        # The offer may be hours old: read the channel's release and checksum again, and install
        # only if it still offers exactly this build and file (not withdrawn or replaced).
        self._upd_set_status("Checking...")
        status, fresh = self._upd_query(offer.channel)
        if fresh != offer:
            with self._upd_lock:
                self._upd_offer = fresh
            log.write(f"update: build {offer.build} is no longer offered; nothing installed")
            return stop(status, "That update is no longer offered. Nothing was changed.")
        offer = fresh
        self._upd_set_status("Downloading 0%")
        try:
            update_install.stage(lambda: self._upd_source.feed.open_asset(offer), offer.asset,
                                 progress=progress, cancel=self._upd_cancel)
        except update_install.Cancelled:
            log.write("update: download cancelled")
            return stop(f"Build {offer.build} is ready to install", "Update cancelled.")
        except update_install.ProtectionError as exc:
            log.write(f"update: {exc}; not installing")
            return stop("Update can't install: Windows download protection unavailable",
                        "Windows couldn't mark the update as downloaded from the internet, so GameNow "
                        "won't install it. Nothing was changed.")
        except update_install.InstallError as exc:
            log.write(f"update: {exc}")
            return stop("Download failed", "The update could not be downloaded. Nothing was changed.")
        log.write(f"update: build {offer.build} staged and verified")
        while True:
            if self._upd_busy():
                with self._upd_lock:
                    self._upd_phase = "waiting-game"
                idle_since = None
                while True:
                    if self._upd_cancel.is_set() or self._shutdown.is_set():
                        self._upd_forget_unsure()
                        return stop(f"Build {offer.build} is ready to install", "Update cancelled.")
                    busy = self._upd_busy()
                    if busy:
                        idle_since = None
                        self._upd_set_status(busy)
                    elif idle_since is None:
                        idle_since = time.monotonic()
                    elif time.monotonic() - idle_since >= AFTER_GAME_GRACE:
                        break
                    time.sleep(GAME_POLL)
                log.write("update: the game has closed; continuing")
            if self._upd_cancel.is_set():
                return stop(f"Build {offer.build} is ready to install", "Update cancelled.")
            if not update_install.is_frozen():
                return stop(f"Build {offer.build} is ready to install",
                            "This is a source run. Only the packaged GameNow can install updates.")
            # Serialize the restart reservation with launch admission. Keep the
            # final process check outside both locks in case it takes time.
            with self._activate_lock:
                if self._activating:
                    continue
                with self._upd_lock:
                    self._upd_phase = "restarting"
            if not self._upd_busy():
                break
            with self._upd_lock:
                self._upd_phase = "waiting-game"
            log.write("update: something started just before the restart; waiting again")
        self._upd_set_status("Restarting to update...")
        exe = Path(sys.executable)
        try:
            update_install.write_plan(update_install.Plan(
                update_install.new_token(), str(exe), BUILD_NUMBER, offer.build, offer.asset.size,
                offer.asset.sha256, self._upd_root_pid()))
            helper = update_install.prepare_helper(exe)
            update_install.start_helper(helper)
        except OSError as exc:
            log.write(f"update: could not start the update helper: {exc}")
            return stop("Update failed to start", "The update could not start. Nothing was changed.")
        log.write(f"update: helper started for build {offer.build}; closing GameNow")
        self._toast("Restarting to finish the update...")
        time.sleep(1.5)
        self.request_exit()
        # If GameNow is somehow still running once the helper has given up waiting for it,
        # the helper has kept this build: leave "restarting" so the user isn't stuck.
        if not self._shutdown.wait(update_install.EXIT_WAIT + 15):
            with self._upd_lock:
                self._upd_phase = "idle"
            log.write("update: GameNow did not close in time; the update was not installed")
            self._upd_set_status(f"Build {offer.build} is ready to install")
            self._notify("GameNow didn't close in time, so the update wasn't installed. "
                         "You can try again.", "⚠")

    def _upd_track_game(self, tile: config.Tile, seen: bool = False) -> None:
        """Called whenever GameNow starts an item (or switches to one already running: seen)."""
        if getattr(self, "_upd_enabled", False):
            key = (tile.id, tile.kind, tile.target.lower())
            with self._upd_lock:
                self._upd_games[key] = _Tracked(tile, time.monotonic(), seen=seen)

    def _upd_busy(self) -> str:
        """Why the update must not restart GameNow yet ("" when nothing is in the way): GameNow
        is starting or showing something, or an item it started may still be running. An item
        counts as closed only once its processes, seen before, have stayed gone for
        GONE_CONFIRM seconds. When GameNow can't tell, it waits, and the player can cancel."""
        with self._activate_lock:
            if self._activating:
                return "Waiting for your app to open"
        if (self.launching is not None or self.hidden or self.web_mode
                or self._cover is not None or self.watch is not None):
            return "Waiting for your game to finish"
        now = time.monotonic()
        with self._upd_lock:
            tracked = list(self._upd_games.items())
        waiting = []
        for key, item in tracked:
            state = self._upd_game_state(item, now)
            if state == "closed":
                with self._upd_lock:
                    if self._upd_games.get(key) is item:
                        del self._upd_games[key]
                log.write(f"update: '{item.tile.name}' has closed")
            else:
                waiting.append((state, item.tile.name))
        if not waiting:
            return ""
        state, name = sorted(waiting)[0]   # "running" sorts before "unsure"
        if state == "unsure":
            return f"Waiting for {name} to close. GameNow can't check it: cancel once it's closed"
        return f"Waiting for {name} to close"

    def _upd_game_state(self, item: _Tracked, now: float) -> str:
        """"running", "closed" or "unsure"."""
        try:
            if not launcher.identifiable(item.tile):
                return "unsure"
            pids = launcher.running_pids(item.tile)
        except Exception as exc:
            log.write(f"update: could not check whether '{item.tile.name}' is running: {exc}")
            return "unsure"
        if pids:
            item.seen = True
            item.gone_since = None
            return "running"
        if not item.seen:
            # Never found: still starting, or running where GameNow can't see it.
            return "running" if now - item.since < LAUNCH_GRACE else "unsure"
        if item.gone_since is None:
            item.gone_since = now
        return "closed" if now - item.gone_since >= GONE_CONFIRM else "running"

    def _upd_forget_unsure(self) -> None:
        """The player cancelled a wait: stop waiting on items GameNow can't check, so a later
        update they confirm doesn't wait on them forever. Items it can see running stay tracked."""
        now = time.monotonic()
        with self._upd_lock:
            items = list(self._upd_games.items())
        for key, item in items:
            if self._upd_game_state(item, now) == "unsure":
                with self._upd_lock:
                    if self._upd_games.get(key) is item:
                        del self._upd_games[key]
                log.write(f"update: no longer waiting on '{item.tile.name}' (player cancelled)")

    def _upd_root_pid(self) -> int:
        """The process that holds the executable open: a one-file build's bootstrap parent."""
        try:
            import psutil
            me = psutil.Process()
            parent = me.parent()
            if update_install.is_frozen() and parent is not None and parent.exe() == me.exe():
                return parent.pid
        except Exception:   # noqa: BLE001 (fall back to this process)
            pass
        return os.getpid()

    # --- after a restart ------------------------------------------------------------------------

    def _upd_home_ready(self) -> None:
        """The page rendered Home for the first time. A build on trial acknowledges it."""
        if self._upd_trial and not self._upd_acked:
            self._upd_acked = update_install.acknowledge(self._upd_trial, BUILD_NUMBER)
            if self._upd_acked:
                self._toast(f"GameNow updated to build {BUILD_NUMBER}.")

    def _upd_after_start(self) -> None:
        """Background start: tidy leftovers, report how the last update ended, start checks."""
        if not self._upd_enabled:
            return
        if update_install.is_frozen() and not self._upd_trial:
            update_install.cleanup_after_start(Path(sys.executable))
        result = None if self._upd_trial else update_install.take_result()
        if result and result.get("outcome") == "rolled-back":
            self._notify(f"Build {result.get('build')} didn't start correctly, so GameNow went back to "
                         f"build {result.get('previous')}.", "↺")
        elif result and result.get("outcome") == "kept":
            self._notify(f"Build {result.get('build')} wasn't installed, so GameNow stayed on build "
                         f"{result.get('previous')}. See gamenow.log.", "⚠")
        elif result and result.get("outcome") == "restore-failed":
            self._notify("An update could not be undone. See gamenow.log.", "⚠")
        if self._upd_available():
            threading.Thread(target=self._upd_loop, name="update-loop", daemon=True).start()
