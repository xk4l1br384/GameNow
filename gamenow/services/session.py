"""Launching items, the launch screen, website windows, hiding and restoring GameNow."""
from __future__ import annotations

import json
import os
import queue
import threading
import time

from .. import config, discovery, items, launcher, log, padmodes, stock, system, win
from .common import (
    DEFAULT_PAD_MODES,
    DESKTOP,
    LAUNCHER_TITLE,
    PAD_JS,
    SPLASH_AFTER_SEEN,
    SPLASH_MAX,
    STEAM_WINDOW_STABLE,
)


class SessionMixin:
    """Launching items, the launch screen, website windows, hiding and restoring GameNow."""

    # --- actions the page calls ----------------------------------------------------------

    def activate(self, item_id: str) -> dict:
        if self._shutdown.is_set():
            return {"refresh": False}
        if item_id.startswith("action:"):
            return self._run_action(item_id.split(":", 1)[1])
        if item_id.startswith("pod:"):
            return self._pod_play(item_id)
        if item_id.startswith("pods:"):
            return self._pod_show(item_id)
        if item_id.startswith(("plex:", "plexw:", "plexr:")):
            if self.launching is not None or self.hidden:
                return {"refresh": False}
            return self._plex_play(item_id)
        if item_id.startswith("recent:"):
            tile = self._recent_tile(item_id.split(":", 1)[1])
        else:
            tile = next((t for t in self._visible_tiles() if t.id == item_id), None)
        if tile is None:
            return {"message": "That item no longer exists.", "refresh": True}
        if self.launching is not None or self.hidden:
            return {"refresh": False}   # a launch is already under way
        self._focus_after = item_id     # the tile to select again when the app ends
        if tile.kind == config.WEB and not self.settings["web_in_edge"]:
            self._mark_recent(tile)
            return self._open_web(tile)
        if stock.is_stock(tile.id):
            resolved = self._resolve_stock(tile)
            if isinstance(resolved, dict):
                return resolved
            tile = resolved
        if tile.kind == config.TV:
            reason = ("" if self.settings["youtube_tv"] and launcher.edge_path() is not None
                      else "set to the website" if not self.settings["youtube_tv"] else "Edge not found")
            if reason:
                # The TV interface needs Edge (it identifies as a TV browser); the regular site
                # works in GameNow's own window with controller navigation.
                log.write(f"{tile.name}: opening the regular site ({reason})")
                self._mark_recent(tile)
                return self._open_web(config.Tile(kind=config.WEB, name=tile.name,
                                                  target=launcher.tv_fallback_url(tile.target),
                                                  color=tile.color, id=tile.id))
        if self._switch_to_running(tile):
            return {"splash": tile.name, "refresh": False} if tile.kind == config.STEAM else {"refresh": False}
        # Saved direct-executable shortcuts can outlive a disconnected drive.
        # Check the actual path here rather than trusting a possibly stale scan.
        if tile.id.startswith(("local-", "gog-")) and not discovery.is_file(tile.target):
            return {"failed": self._failure(item_id, tile, "Installation not found. Reconnect the drive or check the game path."),
                    "refresh": True}
        # Let the app (or the game Steam starts) come to the front over GameNow.
        system.allow_any_foreground()
        try:
            is_running, timeout = launcher.launch(tile)
        except (OSError, ValueError) as exc:
            log.write(f"launch failed for '{tile.name}': {exc}")
            return {"failed": self._failure(item_id, tile, str(exc)),
                    "refresh": False}
        log.write(f"launching '{tile.name}' ({tile.kind}), controller mode {self._pad_mode(tile)}")
        self.watch = launcher.RunWatch(is_running, timeout)
        self.active_tile = tile
        self._mark_recent(tile)
        # Keep the launcher up with a "Launching ..." screen until the app is really there,
        # instead of showing the desktop while it loads (see _launch_step).
        self._start_splash(tile)
        return {"splash": tile.name, "refresh": False}

    @property
    def session_state(self) -> str:
        """"starting" (launch screen up), "running" (an app or website is in front) or "idle"."""
        if self.launching is not None:
            return "starting"
        if self.hidden or self.web_mode:
            return "running"
        return "idle"

    def _failure(self, item_id: str, tile: config.Tile, message: str) -> dict:
        """What the page needs for its Retry / Back prompt."""
        return {"id": item_id, "name": tile.name, "message": message}

    def _switch_to_running(self, tile: config.Tile) -> bool:
        """If the item is already running, bring its window to the front instead of starting a
        second copy. Returns True when it did."""
        try:
            pids = launcher.running_pids(tile)
            hwnd = system.main_window(pids) if pids else 0
        except Exception as exc:   # AccessDenied and friends: just launch normally
            log.write(f"launch: could not check whether '{tile.name}' is running: {exc}")
            return False
        if not hwnd:
            return False
        log.write(f"launch: '{tile.name}' is already running; switching to it")
        known = tuple(pids)
        self.watch = launcher.RunWatch(lambda: any(system.pid_alive(p) for p in known), 5.0)
        self.active_tile = tile
        self._mark_recent(tile)
        system.allow_any_foreground()
        # Never hide windows from inside a call the page is waiting on; do it just after.
        if tile.kind == config.STEAM:
            self._start_splash(tile)
            threading.Timer(0.05, self._focus_running_steam, args=(tile, hwnd)).start()
        else:
            threading.Timer(0.05, self._enter_running, args=(hwnd,)).start()
        return True

    def _focus_running_steam(self, tile: config.Tile, hwnd: int) -> None:
        if self.launching is tile and not self._shutdown.is_set():
            system.force_foreground(hwnd)

    def _start_splash(self, tile: config.Tile) -> None:
        self._launch_seen_at = None
        self._steam_front_candidate = None
        self._steam_front_since = None
        self._steam_front_matched = False
        self.launching = tile
        self._steam_ontop_deferred = self._steam_covered = False   # a new launch owns the order
        if tile.kind == config.STEAM and self.window is not None and self.window.on_top:
            # Leave GameNow visible behind the game and Steam dialogs. This changes
            # only our own z-order, not Windows Explorer, taskbar or other apps.
            self.window.on_top = False
            self._steam_splash_lowered = True

    def _gamenow_in_front(self) -> bool:
        """Only a positive observation counts: an empty or unreadable foreground is not GameNow."""
        try:
            _, fg_pid, _ = system.foreground()
            return bool(fg_pid) and fg_pid in self._pids()
        except Exception:   # noqa: BLE001
            return False

    def _steam_ontop_step(self, now: float, recall: bool = False) -> None:
        """After a Steam time limit left GameNow lowered (#33, D-68).

        - Recall (Ctrl+Alt+G or the quick menu's Back to GameNow): bring GameNow forward now.
        - While the launch is still being watched, GameNow never goes back on top, even when
          it is in front: Steam may start the game a moment after the prompt is answered.
          The page takes input only while GameNow is positively in front.
        - The game's own window comes to the front: hand over to the normal running state.
        - Steam reported the game running and then stopped: return to GameNow.
        - The watch runs out without the game ever being seen: stop watching, force nothing,
          and go back on top once GameNow is positively in front."""
        if not self._steam_ontop_deferred or self._shutdown.is_set():
            return
        if recall:
            log.write("launch: recall after Steam time limit; GameNow comes forward")
            self.watch = self.active_tile = None
            system.force_foreground(self._hwnd(LAUNCHER_TITLE))
            self._reset_steam_splash_order()
            return
        in_front = self._gamenow_in_front()
        self._steam_covered = not in_front
        watch, tile = self.watch, self.active_tile
        if watch is not None and tile is not None:
            if not watch.poll():
                if self._late_game_in_front(tile, now):
                    log.write("launch: Steam game in front after the time limit; GameNow steps aside")
                    self._steam_ontop_deferred = self._steam_covered = False   # reset on return
                    self._hide()
                    self._run_js("window.gn && window.gn.launchFailed(null)")
                return
            if watch.seen:
                log.write("launch: Steam game ended after the time limit; returning to GameNow")
                self._restore()
                return
            log.write("launch: Steam never reported the game after the time limit; no longer watching")
            self.watch = self.active_tile = None
        if in_front:
            log.write("launch: GameNow is in front again; always-on-top restored")
            self._reset_steam_splash_order()

    def _late_game_in_front(self, tile: config.Tile, now: float) -> bool:
        """The game's own visible window has been in front for two samples in a row."""
        try:
            hwnd, pid, _ = system.foreground()
        except Exception:   # noqa: BLE001
            hwnd = pid = 0
        candidate = (hwnd, pid) if hwnd and pid and pid not in self._pids() else None
        if candidate is None or candidate != self._steam_front_candidate:
            self._steam_front_candidate, self._steam_front_since = candidate, None
            if candidate is None:
                return False
            try:
                if pid not in launcher.running_pids(tile):
                    self._steam_front_candidate = None
                    return False
            except Exception:   # noqa: BLE001 (no reliable identity: keep waiting)
                self._steam_front_candidate = None
                return False
        if not any(w == hwnd and o == pid for w, o, _ in system.top_windows()):
            self._steam_front_since = None
            return False
        if self._steam_front_since is None:
            self._steam_front_since = now
            return False
        return now - self._steam_front_since >= STEAM_WINDOW_STABLE

    def _reset_steam_splash_order(self) -> None:
        self._steam_ontop_deferred = self._steam_covered = False
        if self._steam_splash_lowered:
            self._steam_splash_lowered = False
            if self.window is not None:
                self.window.on_top = True

    def _enter_running(self, hwnd: int) -> None:
        self._hide()
        system.force_foreground(hwnd)

    def _launch_step(self, now: float, cancel: bool) -> None:
        """While the launch screen is up: step aside once the app is in front."""
        watch = self.watch
        if watch is None:
            self._end_splash()
            return
        if self.launching is not None and self.launching.kind == config.STEAM:
            self._steam_launch_step(self.launching, watch, now, cancel)
            return
        if watch.poll() and not watch.seen:
            tile = self.launching
            name = tile.name if tile else "The app"
            log.write(f"launch: '{name}' did not start within the time limit")
            self.watch = None
            self.active_tile = None
            self._end_splash()
            failure = self._failure(self._focus_after or (tile.id if tile else ""), tile or DESKTOP,
                                    "It did not start within the time limit. Check that it is installed, "
                                    "then try again.")
            self._run_js(f"window.gn && window.gn.launchFailed({json.dumps(failure)})")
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

    def _steam_launch_step(self, tile: config.Tile, watch: launcher.RunWatch, now: float, cancel: bool) -> None:
        """A Steam process or transient foreground window is not a handoff."""
        if cancel:
            self.watch = self.active_tile = None
            self._end_splash()
            return
        stopped = watch.poll()
        if not stopped and watch.seen:
            hwnd, pid, _ = system.foreground()
            candidate = (hwnd, pid) if hwnd and pid and pid not in self._pids() else None
            if candidate != self._steam_front_candidate:
                self._steam_front_candidate = candidate
                self._steam_front_since = None
                self._steam_front_matched = False
                if candidate is not None:
                    try:
                        self._steam_front_matched = pid in launcher.running_pids(tile)
                    except Exception:
                        # No reliable identity: leave the cover up and use the bounded fallback.
                        pass
            visible = self._steam_front_matched and any(
                window == hwnd and owner == pid for window, owner, _ in system.top_windows())
            if not visible:
                self._steam_front_since = None
            elif self._steam_front_since is None:
                self._steam_front_since = now
            elif now - self._steam_front_since >= STEAM_WINDOW_STABLE:
                self.launching = None
                self._hide()
                self._run_js("window.gn && window.gn.splash(null)")
                return
        else:
            self._steam_front_candidate = None
            self._steam_front_since = None
            self._steam_front_matched = False
        if stopped or watch.age >= SPLASH_MAX:
            if self._steam_splash_lowered and not self._gamenow_in_front():
                # A Steam prompt (or anything else) may be in front: don't cover it with the
                # failure message (#33, D-68). Keep watching the game while it is not known
                # to have stopped, so a prompt answered late still ends in a normal return.
                if stopped:
                    self.watch = self.active_tile = None
                self.launching = None
                self._steam_front_candidate = None
                self._steam_front_since = None
                self._steam_ontop_deferred = self._steam_covered = True
                log.write("launch: Steam time limit; GameNow not in front, it stays underneath")
                self._run_js("window.gn && window.gn.splash(null)")
            else:
                self.watch = self.active_tile = None
                self._end_splash()
            failure = self._failure(self._focus_after or tile.id, tile,
                                    "GameNow could not confirm the game window. Check Steam for a prompt, "
                                    "then return or retry.")
            self._run_js(f"window.gn && window.gn.launchFailed({json.dumps(failure)})")

    def _end_splash(self) -> None:
        self.launching = None
        self._reset_steam_splash_order()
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
        mode = self.item_state.pad_mode(tile.id)
        if mode:
            return mode
        if tile.kind == config.TV:
            return padmodes.KEYS
        if tile.kind == config.WEB:   # a website in Edge: most sites are made for a mouse
            return padmodes.MOUSE
        if tile.id in DEFAULT_PAD_MODES:
            return DEFAULT_PAD_MODES[tile.id]
        if self.registry.item(tile).controller_support == items.MOUSE_FALLBACK:
            return padmodes.MOUSE
        return padmodes.OFF

    def _resolve_stock(self, tile: config.Tile) -> config.Tile | dict:
        """Point a stock tile at its installed app, or start installing it when missing.
        Returns the tile to launch, or the page response when it was not launched."""
        spec = stock.BY_ID[tile.id]
        if tile.kind == config.PROGRAM:
            path = stock.program_path(spec)
            if path:
                return config.Tile(kind=tile.kind, name=tile.name, target=path,
                                   color=tile.color, id=tile.id, args=tile.args)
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
        self._web_started = (tile.id, time.monotonic())
        # Create the window after this call has returned to the page, not while pywebview
        # is still answering it.
        threading.Timer(0.05, self._create_web_window, args=(tile,)).start()
        return {"refresh": False}

    def _create_web_window(self, tile: config.Tile) -> None:
        if self._shutdown.is_set():
            return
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
        if self._shutdown.is_set():
            self._close_auxiliary_windows()
            return
        web.events.loaded += self._on_web_loaded
        web.events.closed += self._on_web_closed
        log.write(f"opened website '{tile.name}'")
        try:
            self.window.hide()
        except Exception as exc:
            log.write(f"could not hide launcher behind website: {exc}")

    def _on_web_loaded(self) -> None:
        """Every full page load in the website window: (re)install the controller layer."""
        sign_in = self._plex_sign_in_script()
        if sign_in:
            self._web_script(sign_in)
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
        if self.window is not None and not self._shutdown.is_set():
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
        started, self._web_started = self._web_started, None
        if started is not None:
            self._record_play(started[0], time.monotonic() - started[1])
        if self._plex_token_for_web:   # back from Plex: its progress has changed
            self._plex_token_for_web = None
            self._plex_wake.set()

    def _on_web_closed(self) -> None:
        """The website window closed some other way (Alt+F4): bring the launcher back."""
        if self.web_mode and not self._shutdown.is_set():
            self._close_web()

    def _hide(self) -> None:
        if self._shutdown.is_set():
            return
        self.hidden = True
        if self.window is not None:
            self.window.hide()

    def _restore(self) -> None:
        if self._shutdown.is_set():
            return
        focus, self._focus_after = self._focus_after, None
        if self.watch is not None and self.active_tile is not None:
            self._record_play(self.active_tile.id, self.watch.played)
        self.hidden = False
        self.watch = None
        self.launching = None
        self.active_tile = None
        self._reset_steam_splash_order()
        if self.window is not None:
            self.window.show()
            # Windows keeps the last app in front unless GameNow insists.
            system.force_foreground(self._hwnd(LAUNCHER_TITLE))
            # Reload, then select the tile the app was started from.
            self._run_js("window.gn && window.gn.splash(null); "
                         f"window.gn && window.gn.restored({json.dumps(focus)})")
        def refresh_library():
            self._load_steam_history()
            if self._start_threads:
                self._sync_installed_games()
        threading.Thread(target=refresh_library, daemon=True).start()

    def _hwnd(self, title: str) -> int:
        """Native handle of one of GameNow's own windows, by title."""
        for hwnd in system.windows_of(os.getpid()):
            if system.window_title(hwnd) == title:
                return hwnd
        return 0
