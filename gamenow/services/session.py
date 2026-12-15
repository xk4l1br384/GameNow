"""Launching items, the launch screen, website windows, hiding and restoring GameNow."""
from __future__ import annotations

import json
import os
import queue
import threading
import time

from .. import config, discovery, items, launcher, log, padmodes, steamcover, stock, system, win
from .common import (
    DEFAULT_PAD_MODES,
    DESKTOP,
    LAUNCHER_TITLE,
    MENU_TITLE,
    PAD_JS,
    SPLASH_AFTER_SEEN,
    SPLASH_MAX,
    STEAM_WINDOW_STABLE,
)


VT_F11_CONFIRM_DELAY = 0.85   # second windowed read before sending F11 (off input thread)
VT_F11_VERIFY_DELAY = 1.0     # post-F11 fullscreen check for TV diagnostics (no auto-retry)


class SessionMixin:
    """Launching items, the launch screen, website windows, hiding and restoring GameNow."""

    # --- actions the page calls ----------------------------------------------------------

    def activate(self, item_id: str) -> dict:
        if self._shutdown.is_set():
            return {"refresh": False}
        if item_id.startswith("action:"):
            return self._run_action(item_id.split(":", 1)[1])
        if getattr(self, "_upd_phase", "idle") == "restarting":
            # Nothing new starts while GameNow is closing for an update (#22).
            return {"message": "GameNow is restarting to update.", "refresh": False}
        if item_id.startswith("pod:"):
            return self._pod_play(item_id)
        if item_id.startswith("pods:"):
            return self._pod_show(item_id)
        if item_id.startswith(("plex:", "plexw:", "plexr:")):
            with self._activate_lock:
                if self._activating or self.launching is not None or self.hidden or self.web_mode:
                    return {"refresh": False}
                self._activating = True
                self._youtube_recovery = None
            try:
                return self._plex_play(item_id)
            finally:
                with self._activate_lock:
                    self._activating = False
        if item_id.startswith("recent:"):
            tile = self._recent_tile(item_id.split(":", 1)[1])
        else:
            tile = next((t for t in self._visible_tiles() if t.id == item_id), None)
        if tile is None:
            return {"message": "That item no longer exists.", "refresh": True}
        with self._activate_lock:
            if self._activating or self.launching is not None or self.hidden or self.web_mode:
                return {"refresh": False}   # a launch or website session is already under way
            self._activating = True
            self._youtube_recovery = None
        try:
            return self._activate_tile(item_id, tile)
        finally:
            with self._activate_lock:
                self._activating = False

    def _activate_tile(self, item_id: str, tile: config.Tile) -> dict:
        if tile.kind == config.WEB and not self.settings["web_in_edge"]:
            return self._open_web(tile, focus_after=item_id, mark_recent=tile)
        if stock.is_stock(tile.id):
            resolved = self._resolve_stock(tile)
            if isinstance(resolved, dict):
                return resolved
            tile = resolved
        if tile.kind == config.TV:
            if tile.id == "stock-youtube" and self.settings.get("youtube_player") == "vacuumtube":
                return self._activate_vacuumtube(item_id, tile)
            use_edge_tv = (
                self.settings.get("youtube_player", "edge_tv") == "edge_tv"
                if tile.id == "stock-youtube"
                else self.settings["youtube_tv"]
            )
            reason = ("" if use_edge_tv and launcher.edge_path() is not None
                      else "set to the website" if not use_edge_tv else "Edge not found")
            if reason:
                # The TV interface needs Edge (it identifies as a TV browser); the regular site
                # works in GameNow's own window with controller navigation.
                log.write(f"{tile.name}: opening the regular site ({reason})")
                return self._open_web(
                    config.Tile(kind=config.WEB, name=tile.name,
                                target=launcher.tv_fallback_url(tile.target),
                                color=tile.color, id=tile.id),
                    focus_after=item_id,
                    mark_recent=tile,
                )
        if self._switch_to_running(tile):
            self._focus_after = item_id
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
        self._focus_after = item_id     # the tile to select again when the app ends
        log.write(f"launching '{tile.name}' ({tile.kind}), controller mode {self._pad_mode(tile)}")
        self.watch = launcher.RunWatch(is_running, timeout)
        self.active_tile = tile
        self._upd_track_game(tile)   # the updater keeps following it after Home returns (#22)
        self._mark_recent(tile)
        # Keep the launcher up with a "Launching ..." screen until the app is really there,
        # instead of showing the desktop while it loads (see _launch_step).
        self._start_splash(tile)
        if self._covers_local(tile):
            self._local_launch_diag(tile, is_running)
        return {"splash": tile.name, "refresh": False}

    @property
    def session_state(self) -> str:
        """"starting" (launch screen up), "running" (an app or website is in front) or "idle"."""
        if self.launching is not None:
            return "starting"
        if self.hidden or self.web_mode:
            return "running"
        return "idle"

    def _is_vacuumtube_tile(self, tile: config.Tile | None) -> bool:
        """True for the stock YouTube tile when configured for or running VacuumTube."""
        return (tile is not None and tile.id == "stock-youtube"
                and (tile.kind == config.PROGRAM or self.settings.get("youtube_player") == "vacuumtube"))

    def _local_pids(self, tile: config.Tile) -> list[int]:
        if self._is_vacuumtube_tile(tile):
            return launcher.running_pids(tile)
        return launcher.handoff_pids(tile, self._launch_wall)

    def _youtube_player_status(self) -> dict:
        raw = self.settings.get("youtube_vacuumtube_path", "")
        ok, reason, _ = launcher.validate_vacuumtube_path(raw)
        path_status = "ok" if ok else ("unset" if reason == "unset" else "missing")
        exe_name = "VacuumTube.exe" if ok or raw.strip() else ""
        return {
            "open": "youtubeplayer",
            "player": self.settings.get("youtube_player", "edge_tv"),
            "pathStatus": path_status,
            "reason": reason,
            "exeName": exe_name,
            "detected": bool(launcher.detect_vacuumtube_path()),
            "refresh": False,
        }

    def _arm_youtube_recovery(self, origin: str, reason: str) -> dict:
        """Bind a one-shot browser recovery payload to a new attempt number."""
        with self._activate_lock:
            self._youtube_attempt += 1
            attempt = self._youtube_attempt
            self._youtube_recovery = (attempt, origin)
        return {"id": origin, "reason": reason, "attempt": attempt}

    def _clear_youtube_recovery(self, attempt: int | None = None) -> None:
        with self._activate_lock:
            if attempt is None or (self._youtube_recovery is not None and self._youtube_recovery[0] == attempt):
                self._youtube_recovery = None

    def _unique_vacuumtube_window(
        self, pids: list[int], matches: list[tuple[int, int]] | None = None
    ) -> tuple[int, int, float] | None:
        """Return `(hwnd, pid, started_at)` only when a single unambiguous qualifying
        top-level window exists and its owner process identity is positively readable."""
        if matches is None:
            if not pids:
                return None
            pid_set = set(pids)
            try:
                matches = [(h, p) for h, p, _ in system.top_windows() if p in pid_set]
            except Exception:
                return None
        if len(matches) != 1:
            return None
        hwnd, owner_pid = matches[0]
        started_at = system.process_started_at(owner_pid)
        if started_at is None or not system.pid_matches(owner_pid, started_at):
            return None
        if system.IS_WINDOWS and system.window_pid(hwnd) != owner_pid:
            return None
        return hwnd, owner_pid, started_at

    def _safe_to_raise_local(self, tile: config.Tile, hwnd: int, owner_pid: int,
                             started_at: float | None, *, token: int | None = None) -> bool:
        """Complete blocking enumerations and identity checks first, then reconfirm
        target ownership, foreground pair, launch state, token and shutdown
        immediately before raising."""
        if (self._shutdown.is_set() or self.launching is not tile
                or (token is not None and self._launch_token != token)
                or not hwnd or not owner_pid or started_at is None):
            return False
        try:
            pids = self._local_pids(tile)
            pid_set = set(pids)
            matches = [(h, p) for h, p, _ in system.top_windows() if p in pid_set]
        except Exception:
            return False
        if len(matches) != 1 or matches[0] != (hwnd, owner_pid):
            return False
        # Perform host window and identity lookups BEFORE final foreground confirmation.
        host_handles = self._own_window_handles()
        identities = self._own_identities()
        try:
            fg_hwnd, fg_pid, _ = system.foreground()
        except Exception:
            return False
        if not fg_hwnd or not fg_pid or fg_hwnd == hwnd:
            return False
        if fg_pid == os.getpid():
            if not host_handles or fg_hwnd not in host_handles:
                return False
        else:
            fg_started = identities.get(fg_pid)
            if fg_started is None or not system.pid_matches(fg_pid, fg_started):
                return False
        if not system.pid_matches(owner_pid, started_at):
            return False
        # Final reconfirmation: target HWND owner and foreground pair must still hold,
        # followed immediately by in-memory launch, token and shutdown checks.
        if system.IS_WINDOWS and system.window_pid(hwnd) != owner_pid:
            return False
        try:
            fg2_hwnd, fg2_pid, _ = system.foreground()
        except Exception:
            return False
        if (fg2_hwnd, fg2_pid) != (fg_hwnd, fg_pid):
            return False
        if self._shutdown.is_set() or self.launching is not tile:
            return False
        if token is not None and self._launch_token != token:
            return False
        return True

    def _activate_vacuumtube(self, item_id: str, tile: config.Tile) -> dict:
        ok, reason, valid_path = launcher.validate_vacuumtube_path(
            self.settings.get("youtube_vacuumtube_path", "")
        )
        if not ok:
            log.write(f"youtube: VacuumTube unavailable ({reason})")
            payload = self._arm_youtube_recovery(item_id, reason)
            return {"youtubeSetup": payload, "refresh": False}
        vt_tile = config.Tile(kind=config.PROGRAM, name=tile.name, target=valid_path,
                              color=tile.color, id=tile.id)
        self._reset_vt_f11()
        try:
            pids = launcher.running_pids(vt_tile)
            matches = [(h, p) for h, p, _ in system.top_windows() if p in set(pids)] if pids else []
        except Exception as exc:
            log.write(f"youtube: could not check running VacuumTube ({type(exc).__name__})")
            pids = []
            matches = []
        if matches:
            unique = self._unique_vacuumtube_window(pids, matches=matches)
            owner_pid = unique[1] if unique is not None else matches[0][1]
            self._focus_after = item_id
            self.watch = launcher.RunWatch(launcher.vacuumtube_probe(owner_pid, valid_path), 5.0)
            self.active_tile = vt_tile
            self._upd_track_game(vt_tile, seen=True)
            self._mark_recent(vt_tile)
            system.allow_any_foreground()
            self._start_splash(vt_tile)
            self._clear_youtube_recovery()
            self._launch_token += 1
            token = self._launch_token
            if unique is not None:
                hwnd, owner_pid, started_at = unique
                threading.Timer(
                    0.05, self._focus_running_local, args=(token, vt_tile, hwnd, owner_pid, started_at)
                ).start()
            return {"splash": vt_tile.name, "refresh": False}
        system.allow_any_foreground()
        try:
            is_running, timeout = launcher.launch_vacuumtube(valid_path)
        except (OSError, ValueError) as exc:
            code = str(exc) if isinstance(exc, ValueError) and str(exc) in (
                "unset", "invalid", "remote", "wrong_exe", "not_file", "missing"
            ) else "launch_failed"
            log.write(f"youtube: VacuumTube launch failed ({code}, {type(exc).__name__})")
            payload = self._arm_youtube_recovery(item_id, code)
            return {"youtubeSetup": payload, "refresh": False}
        self._focus_after = item_id
        self._launch_token += 1
        log.write(f"launching '{vt_tile.name}' (vacuumtube), controller mode {self._pad_mode(vt_tile)}")
        self.watch = launcher.RunWatch(is_running, timeout)
        self.active_tile = vt_tile
        self._upd_track_game(vt_tile)
        self._mark_recent(vt_tile)
        self._start_splash(vt_tile)
        self._clear_youtube_recovery()
        self._local_launch_diag(vt_tile, is_running)
        return {"splash": vt_tile.name, "refresh": False}

    def _focus_running_local(self, token: int, tile: config.Tile, hwnd: int,
                             owner_pid: int, started_at: float | None) -> None:
        if not self._safe_to_raise_local(tile, hwnd, owner_pid, started_at, token=token):
            return
        system.force_foreground(hwnd)
        self._ensure_vacuumtube_fullscreen(tile, hwnd, owner_pid, token=token)

    def _reset_vt_f11(self) -> None:
        """Cancel any pending VacuumTube F11 confirm/verify timers and clear per-launch state."""
        lock = getattr(self, "_vt_f11_lock", None)
        if lock is None:
            t1, self._vt_f11_timer = getattr(self, "_vt_f11_timer", None), None
            t2, self._vt_f11_verify_timer = getattr(self, "_vt_f11_verify_timer", None), None
            self._vt_f11_pending = None
            self._vt_f11_sent = None
        else:
            with lock:
                t1, self._vt_f11_timer = self._vt_f11_timer, None
                t2, self._vt_f11_verify_timer = self._vt_f11_verify_timer, None
                self._vt_f11_pending = None
                self._vt_f11_sent = None
        for t in (t1, t2):
            if t is not None:
                try:
                    t.cancel()
                except Exception:   # noqa: BLE001
                    pass

    def _vt_foreground_fullscreen_state(self, hwnd: int, owner_pid: int) -> tuple[bool, bool | None]:
        """Return `(verified_foreground, is_fullscreen)` for a VacuumTube window."""
        if not hwnd or not owner_pid:
            return False, None
        if system.IS_WINDOWS and system.window_pid(hwnd) != owner_pid:
            return False, None
        try:
            fg_hwnd, fg_pid, _ = system.foreground()
        except Exception:   # noqa: BLE001
            return False, None
        if (fg_hwnd, fg_pid) != (hwnd, owner_pid):
            return False, None
        return True, system.is_window_fullscreen(hwnd)

    def _ensure_vacuumtube_fullscreen(
        self, tile: config.Tile | None, hwnd: int, owner_pid: int, *, token: int | None = None
    ) -> bool:
        """Schedule a confirmed F11 toggle when a verified foreground VacuumTube window reads windowed.

        F11 is a toggle, so a single windowed read during Electron's fullscreen transition could
        turn fullscreen off. Require two windowed reads ~0.85 s apart on the same verified
        foreground `(hwnd, pid)` off the input thread before sending F11 at most once per launch.
        """
        if self._shutdown.is_set() or not self._is_vacuumtube_tile(tile) or not hwnd or not owner_pid:
            return False
        if token is None:
            token = self._launch_token
        elif self._launch_token != token:
            return False
        if self.active_tile is not tile:
            return False
        verified, fs_state = self._vt_foreground_fullscreen_state(hwnd, owner_pid)
        if not verified or fs_state is not False:
            return False
        lock = getattr(self, "_vt_f11_lock", None)
        if lock is not None:
            with lock:
                if self._vt_f11_sent == (hwnd, owner_pid) or self._vt_f11_pending == (hwnd, owner_pid, token):
                    return False
                prev, self._vt_f11_timer = self._vt_f11_timer, None
                self._vt_f11_pending = (hwnd, owner_pid, token)
                timer = threading.Timer(
                    VT_F11_CONFIRM_DELAY,
                    self._confirm_vacuumtube_fullscreen,
                    args=(token, tile, hwnd, owner_pid),
                )
                timer.daemon = True
                self._vt_f11_timer = timer
            if prev is not None:
                try:
                    prev.cancel()
                except Exception:   # noqa: BLE001
                    pass
            timer.start()
            return True
        if getattr(self, "_vt_f11_sent", None) == (hwnd, owner_pid):
            return False
        if getattr(self, "_vt_f11_pending", None) == (hwnd, owner_pid, token):
            return False
        self._vt_f11_pending = (hwnd, owner_pid, token)
        timer = threading.Timer(
            VT_F11_CONFIRM_DELAY,
            self._confirm_vacuumtube_fullscreen,
            args=(token, tile, hwnd, owner_pid),
        )
        timer.daemon = True
        self._vt_f11_timer = timer
        timer.start()
        return True

    def _confirm_vacuumtube_fullscreen(
        self, token: int, tile: config.Tile, hwnd: int, owner_pid: int
    ) -> bool:
        """Second windowed read after VT_F11_CONFIRM_DELAY: send F11 once if still windowed."""
        if self._shutdown.is_set() or self._launch_token != token or self.active_tile is not tile:
            return False
        verified, fs_state = self._vt_foreground_fullscreen_state(hwnd, owner_pid)
        lock = getattr(self, "_vt_f11_lock", None)
        if not verified or fs_state is not False:
            if lock is not None:
                with lock:
                    if self._vt_f11_pending == (hwnd, owner_pid, token):
                        self._vt_f11_pending = None
                        self._vt_f11_timer = None
            elif getattr(self, "_vt_f11_pending", None) == (hwnd, owner_pid, token):
                self._vt_f11_pending = None
            return False
        if lock is not None:
            with lock:
                if self._shutdown.is_set() or self._launch_token != token or self.active_tile is not tile:
                    return False
                if self._vt_f11_sent == (hwnd, owner_pid):
                    return False
                self._vt_f11_pending = None
                self._vt_f11_timer = None
                self._vt_f11_sent = (hwnd, owner_pid)
                verify = threading.Timer(
                    VT_F11_VERIFY_DELAY,
                    self._verify_vacuumtube_fullscreen,
                    args=(token, tile, hwnd, owner_pid),
                )
                verify.daemon = True
                prev_v, self._vt_f11_verify_timer = self._vt_f11_verify_timer, verify
        else:
            if getattr(self, "_vt_f11_sent", None) == (hwnd, owner_pid):
                return False
            self._vt_f11_pending = None
            self._vt_f11_sent = (hwnd, owner_pid)
            verify = threading.Timer(
                VT_F11_VERIFY_DELAY,
                self._verify_vacuumtube_fullscreen,
                args=(token, tile, hwnd, owner_pid),
            )
            verify.daemon = True
            prev_v, self._vt_f11_verify_timer = getattr(self, "_vt_f11_verify_timer", None), verify
        if prev_v is not None:
            try:
                prev_v.cancel()
            except Exception:   # noqa: BLE001
                pass
        system.tap("f11")
        log.write("youtube: sent F11 to enter fullscreen")
        verify.start()
        return True

    def _verify_vacuumtube_fullscreen(
        self, token: int, tile: config.Tile, hwnd: int, owner_pid: int
    ) -> str | None:
        """Post-F11 fullscreen check (~1 s later) for diagnostics only; never sends a second F11."""
        if self._shutdown.is_set() or self._launch_token != token or self.active_tile is not tile:
            return None
        verified, fs_state = self._vt_foreground_fullscreen_state(hwnd, owner_pid)
        if not verified or fs_state is None:
            result = "unknown"
        else:
            result = "yes" if fs_state else "no"
        log.write(f"youtube: fullscreen after F11: {result}")
        return result

    def _vacuumtube_early_failure(self, tile: config.Tile, reason: str) -> None:
        self._reset_vt_f11()
        in_front = self._gamenow_in_front()
        self.watch = None
        self.active_tile = None
        self.launching = None
        if in_front:
            origin = self._focus_after or tile.id
            payload = self._arm_youtube_recovery(origin, reason)
            self._reset_steam_splash_order()
            self._run_js(
                "window.gn && window.gn.splash(null); "
                f"window.gn && window.gn.youtubeSetup && window.gn.youtubeSetup({json.dumps(payload)})"
            )
        else:
            self._clear_youtube_recovery()
            self._steam_ontop_deferred = True
            self._steam_covered = True
            self._run_js("window.gn && window.gn.splash(null)")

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
        self._upd_track_game(tile, seen=True)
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
        self._launch_wall = time.time()
        self._local_nudge_at = 0.0
        self._steam_front_candidate = None
        self._steam_front_since = None
        self._steam_front_matched = False
        self._front_retry_at = 0.0
        self._local_diag = {}
        self.launching = tile
        self._steam_ontop_deferred = self._steam_covered = False   # a new launch owns the order
        self._deferred_return_pending = False
        self._deferred_empty_since = None
        if (tile.kind == config.STEAM or self._covers_local(tile)) and self.window is not None and self.window.on_top:
            # Leave GameNow visible behind the game and its dialogs. This changes
            # only our own z-order, not Windows Explorer, taskbar or other apps.
            self._set_on_top(False)
            self._steam_splash_lowered = True

    @staticmethod
    def _covers_local(tile: config.Tile | None) -> bool:
        """A game or app outside Steam whose own window GameNow can recognise. GameNow stays
        behind it, as for Steam games, instead of hiding and showing the desktop (#42)."""
        # Store windows can be owned by a frame host rather than the app process.
        # Keep their existing handoff so controller mouse mode becomes available promptly.
        if tile is None or tile.kind not in (config.PROGRAM, config.URI):
            return False
        try:
            return launcher.identifiable(tile)
        except Exception:   # noqa: BLE001 (unknown: keep the old hide-and-return behaviour)
            return False

    def _own_window_handles(self, include_menu: bool = True) -> set[int]:
        """Known top-level handles of GameNow's launcher and (if created) native menu windows."""
        handles = {self._hwnd(LAUNCHER_TITLE)}
        if include_menu and self.menu is not None:
            handles.add(self._hwnd(MENU_TITLE))
        return {h for h in handles if h}

    def _is_gamenow_foreground(self, fg_hwnd: int, fg_pid: int, include_menu: bool = True) -> bool:
        """Positive, fail-closed check that `(fg_hwnd, fg_pid)` belongs to GameNow.
        `include_menu=False` (deferred-return decisions) never accepts the native Quick Menu
        window as proof that the launcher itself is in front."""
        if not fg_hwnd or not fg_pid:
            return False
        if fg_pid == os.getpid():
            known = self._own_window_handles(include_menu)
            return bool(known) and fg_hwnd in known
        identities = self._own_identities()
        started = identities.get(fg_pid)
        if started is not None and system.pid_matches(fg_pid, started):
            return True
        if fg_pid not in identities:
            return False
        fresh = self._own_identities(refresh=True)
        new_started = fresh.get(fg_pid)
        return new_started is not None and system.pid_matches(fg_pid, new_started)

    def _gamenow_in_front(self, include_menu: bool = True) -> bool:
        """Only a positive observation counts: an empty or unreadable foreground is not GameNow.
        Reconfirms foreground after handle/identity lookups so a prompt appearing during
        enumeration cannot pass as GameNow."""
        try:
            fg_hwnd, fg_pid, _ = system.foreground()
            if not self._is_gamenow_foreground(fg_hwnd, fg_pid, include_menu):
                return False
            fg2_hwnd, fg2_pid, _ = system.foreground()
            return (fg2_hwnd, fg2_pid) == (fg_hwnd, fg_pid)
        except Exception:   # noqa: BLE001
            return False

    def _deferred_observe(self, now: float | None = None) -> bool:
        """Per-frame foreground observation while deferred (between watch polls).

        One foreground read decides both page-input coverage and post-exit blank settling, so a
        prompt seen by that read can never be followed by an input frame that passes on a later,
        different read. The blank interval is started here, at the moment a blank is observed
        (the only place it starts; watch polls only verify it), and any nonblank or unreadable
        sample clears it. Returns True only when GameNow is positively in front."""
        try:
            fg_hwnd, fg_pid, _ = system.foreground()
        except Exception:   # noqa: BLE001
            self._deferred_empty_since = None
            return False
        if fg_hwnd == 0:
            if getattr(self, "_deferred_return_pending", False) and self._deferred_empty_since is None:
                self._deferred_empty_since = time.monotonic() if now is None else now
            return False
        self._deferred_empty_since = None
        try:
            if not self._is_gamenow_foreground(fg_hwnd, fg_pid, include_menu=False):
                return False
            fg2_hwnd, fg2_pid, _ = system.foreground()
        except Exception:   # noqa: BLE001
            return False
        return (fg2_hwnd, fg2_pid) == (fg_hwnd, fg_pid)

    def _claim_deferred_return(self) -> bool:
        """Atomically take the one pending deferred return (automatic or explicit, never both)."""
        with self._deferred_return_lock:
            if not self._deferred_return_pending:
                return False
            self._deferred_return_pending = False
            return True

    def _check_deferred_return(self, now: float, *, allow_shell_and_blank: bool) -> tuple[bool, int, bool]:
        """Validate whether GameNow may safely complete a deferred return.

        Resolves host window handles and any child/class identity BEFORE reconfirming the
        foreground pair and shutdown state so a prompt appearing during handle lookup cannot
        be covered or lose focus. The blank interval is never started here (only by the
        per-frame `_deferred_observe`, at the time a blank is actually observed), so slow
        polling or handle lookups can neither pre-charge nor backdate it.
        Returns `(safe, launcher_hwnd, gamenow_in_front)`.
        """
        launcher_hwnd = self._hwnd(LAUNCHER_TITLE)
        # Only the launcher itself counts: the native Quick Menu window (still foreground while it
        # closes) is never proof that GameNow may come forward over whatever is behind it.
        host_handles = {launcher_hwnd} if launcher_hwnd else set()
        try:
            fg_hwnd, fg_pid, _ = system.foreground()
        except Exception:   # noqa: BLE001
            self._deferred_empty_since = None
            return False, 0, False
        if fg_hwnd == 0:
            if allow_shell_and_blank:
                if getattr(self, "_deferred_empty_since", None) is None:
                    return False, 0, False
                if (now - self._deferred_empty_since) >= steamcover.BLANK_SETTLE:
                    try:
                        fg2_hwnd, fg2_pid, _ = system.foreground()
                    except Exception:   # noqa: BLE001
                        self._deferred_empty_since = None
                        return False, 0, False
                    if fg2_hwnd != 0 or fg2_pid != 0 or self._shutdown.is_set():
                        self._deferred_empty_since = None
                        return False, 0, False
                    return True, launcher_hwnd, False
            return False, 0, False
        self._deferred_empty_since = None
        in_front = False
        if fg_pid == os.getpid():
            in_front = bool(host_handles) and fg_hwnd in host_handles
        elif fg_pid:
            identities = self._own_identities()
            started = identities.get(fg_pid)
            if started is not None and system.pid_matches(fg_pid, started):
                in_front = True
            elif fg_pid in identities:
                fresh = self._own_identities(refresh=True)
                new_started = fresh.get(fg_pid)
                in_front = new_started is not None and system.pid_matches(fg_pid, new_started)
        if in_front:
            try:
                fg2_hwnd, fg2_pid, _ = system.foreground()
            except Exception:   # noqa: BLE001
                return False, 0, False
            if (fg2_hwnd, fg2_pid) != (fg_hwnd, fg_pid) or self._shutdown.is_set():
                return False, 0, False
            return True, launcher_hwnd, True
        if allow_shell_and_blank and fg_hwnd > 0:
            try:
                fg_class = system.window_class(fg_hwnd)
            except Exception:   # noqa: BLE001
                return False, 0, False
            if fg_class in steamcover.SHELL_CLASSES:
                try:
                    fg2_hwnd, fg2_pid, _ = system.foreground()
                except Exception:   # noqa: BLE001
                    return False, 0, False
                if (fg2_hwnd, fg2_pid) != (fg_hwnd, fg_pid) or self._shutdown.is_set():
                    return False, 0, False
                return True, launcher_hwnd, False
        return False, 0, False

    def _steam_ontop_step(self, now: float, recall: bool = False) -> None:
        """After a Steam time limit left GameNow lowered (#33, D-68).

        - Recall (Ctrl+Alt+G or the quick menu's Back to GameNow): bring GameNow forward now.
        - While the launch is still being watched, GameNow never goes back on top, even when
          it is in front: Steam may start the game a moment after the prompt is answered.
          The page takes input only while GameNow is positively in front.
        - The game's own window comes to the front: hand over to the normal running state.
        - Steam reported the game running and then stopped: return to GameNow.
        - A seen local game ended: record play once and keep an explicit pending return until
          GameNow, a desktop/taskbar shell window, or a continuously settled blank foreground
          (`>= BLANK_SETTLE`) is confirmed after handle resolution.
        - The watch runs out without the game ever being seen: stop watching, force nothing,
          and go back on top once GameNow is positively in front."""
        if not self._steam_ontop_deferred or self._shutdown.is_set():
            return
        what = "Steam game" if self.active_tile is None or self.active_tile.kind == config.STEAM else "game"
        if recall:
            pending = self._claim_deferred_return()
            self.watch = self.active_tile = None
            self._deferred_empty_since = None
            if pending:
                # The game already ended (play recorded): finish the pending return once,
                # selecting the origin tile, without recording play again.
                self._restore()
            else:
                system.force_foreground(self._hwnd(LAUNCHER_TITLE))
                self._reset_steam_splash_order()
            log.write(f"launch: recall after {'Steam' if what == 'Steam game' else 'the'} time limit; GameNow comes forward")
            return
        watch, tile = self.watch, self.active_tile
        if watch is not None and tile is not None:
            self._steam_covered = not self._gamenow_in_front(include_menu=False)
            if not watch.poll():
                if self._late_game_in_front(tile, now):
                    log.write(f"launch: {what} in front after the time limit; GameNow steps aside")
                    self._steam_ontop_deferred = self._steam_covered = False   # reset on return
                    self._deferred_return_pending = False
                    self._deferred_empty_since = None
                    self._run_js("window.gn && window.gn.launchFailed(null)")
                    hwnd, pid = self._steam_front_candidate or (0, 0)
                    if hwnd:
                        self._cover_game(tile, hwnd, pid, now)   # stay behind it, as on time (#24)
                    else:
                        self._hide()
                return
            if watch.seen:
                if tile.kind != config.STEAM:
                    # It did start: never greet the player with "didn't come to the front" (#42).
                    self._run_js("window.gn && window.gn.launchFailed(null)")
                    # Record play once and start explicit post-exit return verification
                    # (never pre-charging blank settle time from before the game exited).
                    self._record_play(tile.id, watch.played)
                    if not self._focus_after:
                        self._focus_after = tile.id
                    self.watch = self.active_tile = None
                    self._deferred_empty_since = None
                    self._deferred_return_pending = True
                    safe, launcher_hwnd, _ = self._check_deferred_return(now, allow_shell_and_blank=True)
                    if not safe:
                        self._steam_covered = True
                        log.write(f"launch: {what} ended after the time limit while foreground is unsafe/uncertain; "
                                  "GameNow stays ready underneath")
                        return
                    # No file I/O between the final foreground check and the transition.
                    if not self._claim_deferred_return():
                        return   # an explicit return (Back to GameNow) already took it
                    self._restore(launcher_hwnd=launcher_hwnd)
                    log.write(f"launch: {what} ended after the time limit; returning to GameNow")
                    return
                self._restore()
                log.write(f"launch: {what} ended after the time limit; returning to GameNow")
                return
            log.write("launch: Steam never reported the game after the time limit; no longer watching"
                      if what == "Steam game" else
                      "launch: the game was never seen running after the time limit; no longer watching")
            self.watch = self.active_tile = None
            self._deferred_return_pending = False
            self._deferred_empty_since = None
        allow_shell_and_blank = bool(getattr(self, "_deferred_return_pending", False))
        safe, launcher_hwnd, _ = self._check_deferred_return(now, allow_shell_and_blank=allow_shell_and_blank)
        if not safe:
            self._steam_covered = True
            return
        if allow_shell_and_blank:
            # No file I/O between the final foreground check and the transition.
            if not self._claim_deferred_return():
                return   # an explicit return (Back to GameNow) already took it
            self._restore(launcher_hwnd=launcher_hwnd)
            log.write("launch: deferred return settled; returning to GameNow")
            return
        focus, self._focus_after = self._focus_after, None
        self._reset_steam_splash_order()
        if focus:
            self._run_js(f"window.gn && window.gn.restored({json.dumps(focus)})")
        log.write("launch: GameNow is in front again; always-on-top restored")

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
                pids = (launcher.running_pids(tile) if tile.kind == config.STEAM
                        else self._local_pids(tile))
                if pid not in pids:
                    self._steam_front_candidate = None
                    return False
            except Exception:   # noqa: BLE001 (no reliable identity: keep waiting)
                self._steam_front_candidate = None
                return False
        try:
            visible = any(w == hwnd and o == pid for w, o, _ in system.top_windows())
        except Exception:   # noqa: BLE001
            self._steam_front_since = None
            return False
        if not visible:
            self._steam_front_since = None
            return False
        if self._steam_front_since is None:
            self._steam_front_since = now
            return False
        return now - self._steam_front_since >= STEAM_WINDOW_STABLE

    def _reset_steam_splash_order(self) -> None:
        self._steam_ontop_deferred = self._steam_covered = False
        self._deferred_return_pending = False
        self._deferred_empty_since = None
        if self._steam_splash_lowered:
            self._steam_splash_lowered = False
            if self.window is not None:
                self._set_on_top(True)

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
        stopped = watch.poll()   # sampled once per tick (#42)
        if stopped and not watch.seen:
            tile = self.launching
            if self._is_vacuumtube_tile(tile):
                log.write("youtube: VacuumTube did not start within the time limit")
                self._vacuumtube_early_failure(tile, "timeout")
                return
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
        if self._covers_local(self.launching):
            self._local_launch_step(self.launching, watch, now, cancel, stopped)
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
            found = self._stable_game_window(now, lambda: launcher.running_pids(tile))
            if found is not None:
                self._cover_game(tile, found[0], found[1], now)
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

    def _stable_game_window(self, now: float, game_pids) -> tuple[int, int] | None:
        """The launched game's own visible window, once it has been in front for two polls
        in a row. `game_pids` lists the game's processes; it is asked once per new window
        and retried at a bounded cadence on transient misses or errors."""
        hwnd, pid, _ = system.foreground()
        candidate = (hwnd, pid) if hwnd and pid and pid not in self._pids() else None
        changed = candidate != self._steam_front_candidate
        if changed:
            self._steam_front_candidate = candidate
            self._steam_front_since = None
            self._steam_front_matched = False
            self._front_retry_at = 0.0
        if candidate is not None and not self._steam_front_matched:
            retry_due = changed or now >= getattr(self, "_front_retry_at", 0.0)
            if retry_due:
                self._front_retry_at = now + 0.5
                try:
                    self._steam_front_matched = pid in game_pids()
                except Exception:
                    # No reliable identity: leave the cover up and use the bounded fallback.
                    self._steam_front_matched = False
                if self._steam_front_matched:
                    self._steam_front_since = None   # require two fresh stable samples
        try:
            visible = self._steam_front_matched and any(
                window == hwnd and owner == pid for window, owner, _ in system.top_windows())
        except Exception:
            self._steam_front_since = None
            visible = False
        # Why nothing is confirmed yet, for the #42 diagnostics (never changes the decision).
        self._front_reason = (
            "no window in front" if not hwnd else
            "GameNow in front" if candidate is None else
            "not one of the game's processes" if not self._steam_front_matched else
            "not an Alt+Tab window" if not visible else
            "game window in front")
        if not visible:
            self._steam_front_since = None
        elif self._steam_front_since is None:
            self._steam_front_since = now
        elif now - self._steam_front_since >= STEAM_WINDOW_STABLE:
            return hwnd, pid
        return None

    def _local_launch_step(self, tile: config.Tile, watch: launcher.RunWatch, now: float, cancel: bool,
                           stopped: bool) -> None:
        """A game or app outside Steam (#42). Its process running, or another window coming
        forward, is not a handoff: GameNow stays up, below any dialog, until the game's own
        window is in front and then stays behind it.

        GameNow never hides for these launches. At the time limit, or on Back while GameNow is
        in front, it clears the launch screen and stays visible underneath, not always-on-top,
        still watching the game (the Steam time limit's state, D-68). So when the game closes,
        Windows shows GameNow rather than the desktop. A game that closes just before the time
        limit is still in RunWatch's exit grace then: that waits for the normal return."""
        self._local_watch_diag(watch, stopped)
        if stopped:
            if self._is_vacuumtube_tile(tile):
                log.write("youtube: VacuumTube exited before a window was confirmed")
                self._vacuumtube_early_failure(tile, "early_exit")
                return
            # It ran and closed before a window of its own came forward: nothing to step
            # aside for. Back to the library, with the tile selected.
            log.write(f"launch: '{tile.name}' closed before its window was confirmed; returning to GameNow")
            self._restore()
            return
        if cancel:
            if not self._gamenow_in_front():
                # The press belongs to the game or the prompt in front, not to GameNow.
                self._local_diag_once("back", "launch: Back ignored; another window is in front")
                return
            log.write(f"launch: Back pressed after {watch.age:.1f}s; GameNow stays and keeps watching the game")
            self._local_underneath(tile)
            return
        if watch.running:
            found = self._stable_game_window(now, lambda: self._local_pids(tile))
            self._local_front_diag(watch)
            if found is not None:
                self._cover_game(tile, found[0], found[1], now)
                return
            self._nudge_local_game(tile, now)
        else:
            self._steam_front_candidate = None
            self._steam_front_since = None
            self._steam_front_matched = False
        if watch.age < SPLASH_MAX:
            return
        if watch.seen and not watch.running:
            # Seen, now gone, and still within the exit grace (the quit at about 24 s): no
            # failure, no nudge, no hide. The grace ends in the normal return above.
            if self._diag_changed("grace", True):
                log.write(f"launch: time limit at {watch.age:.1f}s while the game is closing; "
                          "waiting for the normal return")
            return
        in_front = self._gamenow_in_front()
        self._local_timeout_diag(tile, watch, in_front)
        self._local_underneath(tile)
        if in_front:
            # Nothing came forward and GameNow is the window in front: say so and offer
            # Retry or Back, rather than a "Playing" screen for a game nobody can see.
            if watch.seen:
                failure = self._failure(self._focus_after or tile.id, tile,
                                        "GameNow could not find its window. It may still be starting, "
                                        "or be behind GameNow. Retry tries again. Back stays here.")
                failure["title"] = f"{tile.name} isn't showing"
            else:
                failure = self._failure(self._focus_after or tile.id, tile,
                                        "It did not start within the time limit. Check that it is "
                                        "installed, then try again.")
            self._run_js(f"window.gn && window.gn.launchFailed({json.dumps(failure)})")

    def _local_underneath(self, tile: config.Tile) -> None:
        """Clear the launch screen and stay visible underneath, not always-on-top, still
        watching the game (#42). _steam_ontop_step takes it from here: the page takes input
        only while GameNow is positively in front, the game's window coming forward hands
        over to the cover, and the game ending returns to the library with the tile selected."""
        self.launching = None
        self._steam_front_candidate = None
        self._steam_front_since = None
        self._steam_ontop_deferred = True
        self._steam_covered = not self._gamenow_in_front()
        log.write(f"launch: '{tile.name}' not confirmed; GameNow stays underneath "
                  f"({'in front' if not self._steam_covered else 'another window in front'})")
        self._run_js("window.gn && window.gn.splash(null)")

    def _controls_game(self) -> bool:
        """The controller belongs to the launched app: GameNow is hidden or covering it, or
        GameNow is underneath an unconfirmed game outside Steam (#42). Controller modes
        (mouse, keyboard) apply then."""
        if self.hidden:
            return True
        tile = self.active_tile
        return (self._steam_ontop_deferred and self._steam_covered
                and tile is not None and tile.kind != config.STEAM)

    # --- #42 diagnostics: change-only log lines, no titles, paths or arguments -------------

    def _diag_changed(self, key: str, value) -> bool:
        """True (and remembered) when `value` differs from the last one seen under `key`."""
        diag = getattr(self, "_local_diag", None)
        if diag is None:
            diag = self._local_diag = {}
        if diag.get(key, _UNSET) == value:
            return False
        diag[key] = value
        return True

    def _local_diag_once(self, key: str, text: str) -> None:
        """Log `text` when it differs from the last line logged under `key`."""
        if self._diag_changed(key, text):
            log.write(text)

    def _local_launch_diag(self, tile: config.Tile, probe) -> None:
        pid = getattr(probe, "launched_pid", None)
        try:
            readable = system.exe_readable(pid) if pid else None
        except Exception:   # noqa: BLE001 (diagnostics must never break a launch)
            readable = None
        self._launched_pid = pid
        self._local_diag_once("start", f"launch: local {tile.kind} launch; started process "
                                       f"{pid if pid else 'unknown'}, exe readable {_yn(readable)}")

    def _local_watch_diag(self, watch: launcher.RunWatch, stopped: bool) -> None:
        state = f"seen {_yn(watch.seen)}, running {_yn(watch.running)}, stopped {_yn(stopped)}"
        if self._diag_changed("watch", state):
            log.write(f"launch: local watch at {watch.age:.1f}s: {state}")

    def _local_front_diag(self, watch: launcher.RunWatch) -> None:
        reason = getattr(self, "_front_reason", None)
        hwnd, pid = self._steam_front_candidate or (0, 0)
        if not self._diag_changed("front", (reason, hwnd, pid)):
            return
        if not hwnd:
            log.write(f"launch: front check at {watch.age:.1f}s: {reason or 'unknown'}")
            return
        detail = ""
        try:
            cls = system.window_class(hwnd) or "unknown"
            if reason == "not an Alt+Tab window":
                traits = system.window_traits(hwnd) or {}
                if traits:
                    detail = " (" + ", ".join(f"{k} {_yn(v)}" for k, v in traits.items()) + ")"
            elif reason == "not one of the game's processes":
                detail = f" (its exe readable {_yn(system.exe_readable(pid))})"
        except Exception:   # noqa: BLE001 (diagnostics must never break a launch)
            cls = "unknown"
        log.write(f"launch: front check at {watch.age:.1f}s: {reason}; window class {cls}, pid {pid}{detail}")

    def _local_timeout_diag(self, tile: config.Tile, watch: launcher.RunWatch, in_front: bool) -> None:
        pid = getattr(self, "_launched_pid", None)
        try:
            alive = system.pid_alive(pid) if pid else None
            readable = system.exe_readable(pid) if pid else None
            count = len(self._local_pids(tile))
        except Exception:   # noqa: BLE001
            alive = readable = count = None
        log.write(f"launch: local time limit at {watch.age:.1f}s: seen {_yn(watch.seen)}, running "
                  f"{_yn(watch.running)}; started process alive {_yn(alive)}, exe readable "
                  f"{_yn(readable)}; game processes {count if count is not None else 'unknown'}; "
                  f"last front check: {getattr(self, '_front_reason', None) or 'none'}; "
                  f"GameNow in front {_yn(in_front)}; fallback: stay underneath"
                  f"{', offer Retry/Back' if in_front else ''}")

    def _nudge_local_game(self, tile: config.Tile, now: float) -> None:
        """GameNow is no longer always-on-top, but it may still be the active window when the
        game opens its window behind it. Once the game has run for SPLASH_AFTER_SEEN with
        GameNow still in front, bring the game's window forward (checked about once a second)."""
        if self._launch_seen_at is None:
            self._launch_seen_at = now
        if now - self._launch_seen_at < SPLASH_AFTER_SEEN or now < self._local_nudge_at:
            return
        self._local_nudge_at = now + 1.0
        if not self._gamenow_in_front():
            return
        try:
            pids = self._local_pids(tile)
            if self._is_vacuumtube_tile(tile):
                unique = self._unique_vacuumtube_window(pids)
                if unique is None:
                    self._local_diag_once("nudge", "launch: nudge skipped; VacuumTube window ambiguous or unverified")
                    return
                hwnd, owner_pid, started_at = unique
                if not self._safe_to_raise_local(tile, hwnd, owner_pid, started_at):
                    return
            else:
                hwnd = system.main_window(pids)
                if not hwnd:
                    self._local_diag_once("nudge", "launch: nudge found no visible titled window of the game's processes")
                    return
                fg_hwnd, fg_pid, _ = system.foreground()
                if fg_hwnd == hwnd or not self._is_gamenow_foreground(fg_hwnd, fg_pid):
                    return
        except Exception:   # noqa: BLE001 (unknown: keep waiting; the time limit still applies)
            self._local_diag_once("nudge", "launch: nudge skipped; could not list the game's processes")
            return
        log.write("launch: the game's window is behind GameNow; bringing it forward")
        system.force_foreground(hwnd)
        try:
            in_top = any(w == hwnd for w, _, _ in system.top_windows())
            fg_hwnd, _, _ = system.foreground()
        except Exception:   # noqa: BLE001
            in_top, fg_hwnd = None, 0
        self._local_diag_once("nudge", f"launch: nudge result: window in front {_yn(fg_hwnd == hwnd)}, "
                                       f"Alt+Tab window {_yn(in_top)}")

    # --- Steam games: GameNow stays behind the game (issue #24, Stage A) -----------------
    # Games outside Steam use the same cover once their window is confirmed (#42).

    def _cover_game(self, tile: config.Tile, hwnd: int, pid: int, now: float) -> None:
        """The confirmed game is in front (Steam, or since #42 any game GameNow can recognise).
        Instead of hiding GameNow, leave its window where it is: full screen, not
        always-on-top, below the game and without focus. When the game closes, Windows then
        shows GameNow rather than the desktop."""
        self.launching = None
        self._youtube_recovery = None
        if self._shutdown.is_set():
            return
        try:
            before = frozenset(w for w, _, _ in system.top_windows())
        except Exception:   # noqa: BLE001 (an unknown list only makes the return more careful)
            before = frozenset()
        folder, appid = None, 0
        if tile.kind == config.STEAM:
            try:
                folder = launcher.steam_folder(tile.target)
            except Exception:   # noqa: BLE001
                folder = None
            try:
                appid = int(tile.target)
            except ValueError:
                appid = 0
        self._cover = steamcover.Cover(
            tile_id=self._focus_after or tile.id, name=tile.name, appid=appid,
            game_hwnd=hwnd, game_pid=pid, before=before, timing=steamcover.Timing(now),
            folder_clear=launcher.folder_clear_probe(str(folder)) if folder else None,
            steam_early_focus=tile.kind == config.STEAM,
            # Steam games use it for the faster return on a verified exit (Stage B).
            game_started_at=system.process_started_at(pid))
        if self._is_vacuumtube_tile(tile) and tile.target:
            self._ensure_vacuumtube_fullscreen(tile, hwnd, pid, token=self._launch_token)
            cover = self._cover
            prev_first = getattr(self.watch, "_first_seen", None) if self.watch is not None else None

            def _replace_owner(new_hwnd: int, new_pid: int, new_started: float) -> None:
                if self._cover is cover:
                    cover.game_hwnd = new_hwnd
                    cover.game_pid = new_pid
                    cover.game_started_at = new_started

            self.watch = launcher.RunWatch(
                launcher.vacuumtube_cover_probe(
                    tile.target, pid, cover.game_started_at, on_replace=_replace_owner,
                ),
                0.0,
                seen=True,
                first_seen=prev_first,
            )
        self.hidden = True   # in-game routing (quick menu, controller modes) is unchanged
        if self.window is not None and self.window.on_top:
            self._set_on_top(False)   # normally already lowered by the launch screen
            self._steam_splash_lowered = True
        log.write(f"launch: {'Steam game' if tile.kind == config.STEAM else 'game'} in front; GameNow stays behind it")
        self._run_js("window.gn && window.gn.splash(null); "
                     f"window.gn && window.gn.covered && window.gn.covered({json.dumps(tile.name)})")

    def _cover_step(self, now: float) -> None:
        """While covering a game (from the hidden loop, every WATCH_EVERY).
        For non-Steam games, wait for RunWatch and confirmation that the process that
        owned the game window exited; a hidden or recreated window is not an exit."""
        cover = self._cover
        if cover is None or self._shutdown.is_set():
            return
        if cover.awaiting_manual_return:
            # GameNow can be activated explicitly with Recall, or selected in Windows.
            # Never raise it above a game or prompt merely because the wait expired.
            if self._gamenow_in_front(include_menu=False):   # the closing Quick Menu is not GameNow
                self._restore()
            return
        if not cover.ended:
            self._cover_sample(cover, now)
            if cover.steam_early_focus:
                self._cover_early_focus(cover, now)
            watch = self.watch
            if watch is not None and not watch.poll():
                cover.exit_wait_since = None
                if not self._steam_exit_confirmed(cover, now):
                    return
            if (not cover.steam_early_focus
                    and system.pid_state(cover.game_pid, started_at=cover.game_started_at) is not False):
                if cover.exit_wait_since is None:
                    cover.exit_wait_since = now
                    log.write("launch: waiting for confirmation of the original game process exit")
                if now - cover.exit_wait_since < steamcover.LOCAL_EXIT_WAIT:
                    return
                cover.awaiting_manual_return = True
                log.write("launch: exit unconfirmed; ready underneath, use Back to GameNow to return")
            cover.ended = True
            cover.timing.mark("return_decision", now)
            if not cover.awaiting_manual_return:
                log.write("launch: game ended; GameNow is ready")
            # The library and the original tile come back underneath, whatever is in front.
            self._run_js("window.gn && window.gn.covered && window.gn.covered(null); "
                         f"window.gn && window.gn.restored({json.dumps(cover.tile_id)})")
            cover.timing.mark("page_restored", now)
            if cover.awaiting_manual_return:
                self._toast("Game exit could not be confirmed. Choose Back to GameNow to return.")
                return
        fg_hwnd, fg_pid, _ = system.foreground()
        fg_class = system.window_class(fg_hwnd) if fg_hwnd else None
        verified_own = {fg_pid} if self._is_gamenow_foreground(fg_hwnd, fg_pid, include_menu=False) else set()
        safe, reason = steamcover.focus_decision(fg_hwnd, fg_pid, fg_class, verified_own, cover, now)
        if safe:
            log.write(f"launch: returning to GameNow ({reason})")
            self._restore()
        elif reason != cover.waiting_reason:
            cover.waiting_reason = reason
            log.write(f"launch: GameNow is ready underneath ({reason}); recall brings it forward")

    def _steam_exit_confirmed(self, cover: steamcover.Cover, now: float) -> bool:
        """Stage B of #24: return without RunWatch's grace once a Steam game has verifiably
        exited. Its window is gone, the exact process GameNow saw at the handoff has ended,
        Steam no longer reports the game, no readable process runs from its folder, and
        GameNow or the desktop is in front, on EXIT_CONFIRMATIONS samples in a row.
        Anything uncertain leaves the usual wait in place."""
        if (not cover.steam_early_focus or not cover.appid or cover.folder_clear is None
                or cover.game_started_at is None):
            return False
        def front() -> tuple[int, str | None]:
            fg_hwnd, fg_pid, _ = system.foreground()
            return fg_pid, (system.window_class(fg_hwnd) if fg_hwnd else None)

        try:
            ok, reason = steamcover.exit_confirmed(
                cover, system.window_state(cover.game_hwnd),
                lambda: system.pid_state(cover.game_pid, started_at=cover.game_started_at),
                win.steam_running_app, cover.folder_clear, front, self._pids())
        except Exception as exc:   # noqa: BLE001 (unknown: keep the usual wait)
            ok, reason = False, f"exit check failed: {type(exc).__name__}"
        if not ok:
            cover.exit_streak = 0
            if cover.timing.get("window_lost") is not None and reason != cover.exit_reason:
                cover.exit_reason = reason
                log.write(f"launch: usual return wait kept ({reason})")
            return False
        cover.exit_streak += 1
        if cover.exit_streak < steamcover.EXIT_CONFIRMATIONS:
            return False
        cover.timing.mark("exit_confirmed", now)
        log.write(f"launch: Steam game exit confirmed ({reason}); returning without the usual wait")
        return True

    def _cover_early_focus(self, cover: steamcover.Cover, now: float) -> None:
        """Windows keeps the always-on-top taskbar above a full-screen window unless that
        window is active. Once the game window has stayed gone for EARLY_FOCUS_STREAK samples,
        and nothing that appeared during play is in front, make GameNow the active window
        (still not always-on-top, page input still blocked), then let any app take the
        foreground back. If the game shows a window again, follow it and allow this again."""
        try:
            fg_hwnd, fg_pid, _ = system.foreground()
            if fg_pid and fg_pid == cover.game_pid and fg_hwnd:
                cover.game_hwnd = fg_hwnd   # the game recreated or re-showed its window
                cover.activated = False
                cover.lost_streak = 0
                return
            state = system.window_state(cover.game_hwnd)
            cover.lost_streak = cover.lost_streak + 1 if state in ("gone", "hidden") else 0
            if cover.activated or cover.lost_streak < steamcover.EARLY_FOCUS_STREAK:
                return
            fg_class = system.window_class(fg_hwnd) if fg_hwnd else None
            ok, reason = steamcover.early_focus_decision(fg_hwnd, fg_pid, fg_class, self._pids(), cover)
            if not ok:
                if reason != cover.waiting_reason:
                    cover.waiting_reason = reason
                    log.write(f"launch: game window gone; GameNow stays inactive ({reason})")
                return
            cover.activated = True
            if not (fg_pid and fg_pid in self._pids()):
                system.force_foreground(self._hwnd(LAUNCHER_TITLE))
            system.allow_any_foreground()   # the game or Steam may still take the front
            cover.timing.mark("early_focus", now)
            log.write(f"launch: game window gone; GameNow took focus so the taskbar stays hidden ({reason})")
        except Exception as exc:   # noqa: BLE001 (coverage is best effort; the return still works)
            log.write(f"launch: could not activate GameNow early: {type(exc).__name__}")

    def _cover_sample(self, cover: steamcover.Cover, now: float) -> None:
        """Diagnostics only: when each exit signal was first seen. Cheap window checks while
        the game runs; the rest only after its window is gone. Never changes the decision."""
        if now - cover.timing.start > steamcover.DIAG_SAMPLE_LIMIT:
            return
        try:
            lost = system.window_state(cover.game_hwnd) in ("gone", "hidden")
            if lost and not cover._window_was_lost:
                cover.window_lost_count += 1
                cover.timing.mark("window_lost", now)
                if not cover.steam_early_focus:
                    self._cover_lost_diag(cover, now)
            cover._window_was_lost = lost
            if cover.timing.get("window_lost") is None:
                return
            if cover.timing.get("coverage_confirmed") is None and system.top_of_screen(self._hwnd(LAUNCHER_TITLE)):
                cover.timing.mark("coverage_confirmed", now)
            if cover.timing.get("process_exit") is None and system.pid_state(cover.game_pid) is False:
                cover.timing.mark("process_exit", now)
            if cover.timing.get("steam_flag_clear") is None and cover.appid and win.running_app_id() != cover.appid:
                cover.timing.mark("steam_flag_clear", now)
            if (cover.folder_clear is not None and cover.timing.get("folder_clear") is None
                    and cover.folder_clear() is True):
                cover.timing.mark("folder_clear", now)
        except Exception as exc:   # noqa: BLE001 (diagnostics must never break the session)
            log.write(f"launch: return timing sample failed: {type(exc).__name__}")

    def _cover_lost_diag(self, cover: steamcover.Cover, now: float) -> None:
        """#42 diagnostics for a game outside Steam: what is in front when its window goes."""
        watch = self.watch
        fg_hwnd, fg_pid, _ = system.foreground()
        who = ("nothing" if not fg_hwnd else "GameNow" if fg_pid in self._pids()
               else "the game" if fg_pid == cover.game_pid else f"window class {system.window_class(fg_hwnd) or 'unknown'}")
        log.write(f"launch: game window gone at {now - cover.timing.start:.1f}s (time {cover.window_lost_count}); "
                  f"running {_yn(watch.running) if watch is not None else 'unknown'}; in front: {who}")

    def _cover_finish(self, cover: steamcover.Cover) -> None:
        """After the return: note focus and coverage, then log the timing once."""
        now = time.monotonic()
        try:
            _, fg_pid, _ = system.foreground()
            if fg_pid and fg_pid in self._pids():
                cover.timing.mark("focused", now)
            if cover.timing.get("coverage_confirmed") is None and system.top_of_screen(self._hwnd(LAUNCHER_TITLE)):
                cover.timing.mark("coverage_confirmed", now)
        except Exception:   # noqa: BLE001
            pass
        log.write(f"{cover.timing.summary()}; game window lost {cover.window_lost_count} time(s)")

    def _end_splash(self) -> None:
        self.launching = None
        self._reset_vt_f11()
        self._reset_steam_splash_order()
        self._run_js("window.gn && window.gn.splash(null)")

    def _own_identities(self, *, refresh: bool = False) -> dict[int, float | None]:
        """Coherent snapshot of GameNow's own PIDs mapped to creation times."""
        at, identities = getattr(self, "_own_snapshot", (0.0, {}))
        if refresh or time.monotonic() - at > 5 or not identities:
            identities = dict(system.own_pid_identities())
            self._own_snapshot = (time.monotonic(), identities)
        return identities

    def _pids(self) -> set[int]:
        """GameNow's own processes (cached; WebView2 starts helpers now and then)."""
        return set(self._own_identities())

    def _pad_mode(self, tile: config.Tile | None) -> str:
        if tile is None or self._is_vacuumtube_tile(tile):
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

    def _open_web(self, tile: config.Tile, *, focus_after: str | None = None,
                  mark_recent: config.Tile | None = None) -> dict:
        """Show a website full screen in its own window. Back (View) on the controller returns.

        The site gets a separate window with no js_api: pywebview injects its bridge into
        every page a window loads, and GameNow's API must never be reachable from a website.
        It also means the launcher page stays loaded underneath and returns instantly.
        """
        if self.window is None:
            return {"message": "The window is not ready yet.", "refresh": False}
        if self.web_mode:
            return {"refresh": False}
        if focus_after is not None:
            self._focus_after = focus_after
        if mark_recent is not None:
            self._mark_recent(mark_recent)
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
        focus, self._focus_after = self._focus_after, None
        if started is not None:
            self._record_play(started[0], time.monotonic() - started[1])
        if self._plex_token_for_web:   # back from Plex: its progress has changed
            self._plex_token_for_web = None
            self._plex_wake.set()
        if focus and not self._shutdown.is_set():
            self._run_js(f"window.gn && window.gn.restored && window.gn.restored({json.dumps(focus)})")

    def _on_web_closed(self) -> None:
        """The website window closed some other way (Alt+F4): bring the launcher back."""
        if self.web_mode and not self._shutdown.is_set():
            self._close_web()

    def _hide(self) -> None:
        if self._shutdown.is_set():
            return
        self._cover = None   # hidden for real now: the normal RunWatch return applies
        self.hidden = True
        if self.window is not None:
            self.window.hide()

    def _restore(self, *, launcher_hwnd: int | None = None) -> None:
        if self._shutdown.is_set():
            return
        cover, self._cover = self._cover, None
        focus, self._focus_after = self._focus_after, None
        if self.watch is not None and self.active_tile is not None:
            self._record_play(self.active_tile.id, self.watch.played)
        self.hidden = False
        self.watch = None
        self.launching = None
        self.active_tile = None
        self._reset_vt_f11()
        self._clear_youtube_recovery()
        self._reset_steam_splash_order()
        if self.window is not None:
            if cover is None:
                self.window.show()   # a covering window is already shown; showing it again is not needed
            # Windows keeps the last app in front unless GameNow insists.
            target_hwnd = self._hwnd(LAUNCHER_TITLE) if launcher_hwnd is None else launcher_hwnd
            system.force_foreground(target_hwnd)
            if cover is not None and cover.ended:
                pass   # the page already came back underneath with the tile selected
            else:
                # Reload, then select the tile the app was started from.
                self._run_js("window.gn && window.gn.splash(null); "
                             "window.gn && window.gn.covered && window.gn.covered(null); "
                             f"window.gn && window.gn.restored({json.dumps(focus)})")
        if cover is not None:
            self._cover_finish(cover)
        def refresh_library():
            self._load_steam_history()
            if self._start_threads:
                self._sync_installed_games()
        threading.Thread(target=refresh_library, daemon=True).start()

    def _set_on_top(self, on_top: bool) -> None:
        """Raise or lower GameNow's always-on-top state from any thread without waiting
        for the window's own thread (see system.set_topmost). pywebview's record of the
        state is kept in step, since `window.on_top` is read back elsewhere."""
        window = self.window
        if window is None:
            return
        hwnd = 0
        if system.IS_WINDOWS:
            # Hidden too: the launcher is often lowered or raised while hidden behind a game.
            hwnd = next((h for h in system.windows_of(os.getpid(), include_hidden=True)
                         if system.window_title(h) == LAUNCHER_TITLE), 0)
        if hwnd and system.set_topmost(hwnd, on_top):
            try:
                window._Window__on_top = on_top   # pywebview's own field, without its blocking setter
            except Exception:   # noqa: BLE001
                pass
            return
        window.on_top = on_top   # off Windows, or no handle yet: pywebview's own setter

    def _hwnd(self, title: str) -> int:
        """Native handle of one of GameNow's own windows, by title."""
        for hwnd in system.windows_of(os.getpid()):
            if system.window_title(hwnd) == title:
                return hwnd
        return 0


_UNSET = object()


def _yn(value) -> str:
    """yes / no / unknown for log lines."""
    return "unknown" if value is None else "yes" if value else "no"
