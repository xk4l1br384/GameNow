"""Utilities and Settings cards, startup entry and in-app updates."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from .. import brandprefs, clockprefs, config, griddb, launcher, lightres, log, padmodes, stock, system, updater, win
from .. import preview_mode, supervision
from ..build_info import BUILD_ID, BUILD_NUMBER
from .common import startup_command


class SettingsMixin:
    """Utilities and Settings cards, startup entry and in-app updates."""

    def _run_action(self, action: str) -> dict:
        if preview_mode.blocked_setting(action):
            return {"message": "Unavailable in this independent build.", "refresh": False}
        if action.startswith("podcasts-"):
            return self._podcast_action(action)
        if action == "restorehidden":
            if not self.settings["hidden_games"]:
                return {"message": "No hidden items."}
            return {"refresh": False, "confirm": {"title": "Restore hidden items?",
                    "text": "All hidden games and apps will be shown again.",
                    "yes": "Restore", "then": "action:restorehidden-confirm"}}
        if action == "restorehidden-confirm":
            with self._state_lock:
                self.settings["hidden_games"] = []
            self._save()
            if self._start_threads:
                threading.Thread(target=self._sync_installed_games, daemon=True).start()
            return {"message": "Hidden items restored.", "refresh": True}
        if action == "syncgames":
            threading.Thread(target=self._sync_installed_games, daemon=True).start()
            return {"message": "Refreshing installed games in the background.", "refresh": False}
        if action == "scanfolder":
            return {"open": "scanfolder", "refresh": False}
        if action.startswith("folders-"):
            return self._folder_action(action)
        if action == "gamedrive":
            return self._cycle_game_drive()
        if action == "layout" or action.startswith(("layout-", "cover-sample:")):
            return self._layout_action(action)
        if action == "import":
            return {"open": "import", "refresh": False}
        if action == "add":
            return {"open": "add", "refresh": False}
        if action == "steamcatalog":
            return {"open": "steamcatalog", "refresh": False}
        if action in ("steamcatalog-refresh", "steamcatalog-disconnect"):
            return {"open": action, "refresh": False}
        if action == "sgdb":
            return {"open": "sgdb", "refresh": False}
        if action == "art":
            if not griddb.read_key():
                return {"open": "sgdb", "refresh": False}
            self._art_enabled = True
            count = self._queue_all_art(force=True)
            return {"message": f"Fetching artwork for {count} tile(s) from SteamGridDB..."}
        appearance = {"accent": "accent", "glow": "glow", "bgintensity": "bg_intensity", "artfit": "art_fit"}
        if action in appearance:
            key = appearance[action]
            choices = config.APPEARANCE_CHOICES[key]
            with self._state_lock:
                self.settings[key] = choices[(choices.index(self.settings[key]) + 1) % len(choices)]
            self._save()
            return {}
        if action == "size":
            self.settings["tile_size"] = "small" if self.settings["tile_size"] == "large" else "large"
            self._save()
            return {}
        if action == "theme":
            return {"open": "theme", "themes": [{"id": key, "label": config.THEME_LABELS[key]}
                                               for key in config.THEMES], "refresh": False}
        if action.startswith("theme-apply:"):
            theme = action.split(":", 1)[1]
            if theme not in config.THEMES:
                return {"ok": False, "message": "Unknown theme.", "refresh": False}
            with self._state_lock:
                previous = self.settings["theme"]
                if theme == previous:
                    return {"ok": True, "refresh": False}
                self.settings["theme"] = theme
            self._save()
            if self.save_failed:
                with self._state_lock:
                    if self.settings["theme"] == theme:
                        self.settings["theme"] = previous
                return {"ok": False, "message": "Could not save the theme. Your previous theme is still selected.",
                        "refresh": False}
            return {"ok": True, "refresh": False}
        if action == "brand":
            return {"open": "brand", "brand": brandprefs.brand_options(), "refresh": False}
        if action.startswith("brand-apply:"):
            logo, sep, icon = action[len("brand-apply:"):].partition(":")
            if not sep or not brandprefs.is_valid_pair(logo, icon):
                return {"ok": False, "message": "Unknown logo or icon choice.", "refresh": False}
            proposed = {"logo": logo, "icon": icon}
            with self._state_lock:
                previous = dict(self.settings["brand"])
                if proposed == previous:
                    return {"ok": True, "brand": previous, "refresh": False}
                self.settings["brand"] = proposed
            self._save()
            if self.save_failed:
                with self._state_lock:
                    if self.settings["brand"] == proposed:
                        self.settings["brand"] = previous
                return {"ok": False, "message": "Could not save the logo and icon choice. Your previous choice is still selected.",
                        "refresh": False}
            return {"ok": True, "brand": proposed, "refresh": False}
        if action == "startup":
            return {"message": self._toggle_startup()}
        if action == "home-ready" or action.startswith("update-"):
            return self._update_action(action)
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
        if action == "remote" or action.startswith("remote-"):
            return self._remote_action(action)
        if action == "plex" or action.startswith("plex-"):
            return self._plex_action(action)
        if action == "pick":
            return {"open": "pick", "refresh": False}
        if action == "notice-seen":
            self._config_notice = ""
            return {"refresh": False}
        if action == "profiles":
            return {"open": "profiles", "profiles": self._profiles(), "refresh": False}
        if action.startswith(("profile-switch:", "profile-remove:")):
            kind, _, pid = action.partition(":")
            return self._profile_action(kind.split("-", 1)[1], pid)
        if action == "bluetooth":
            return {"open": "bluetooth", "bluetooth": self._bluetooth(), "refresh": False}
        if action == "bt-pair":
            return self._open_bluetooth_settings()
        if action == "wifi":
            return {"open": "wifi", "refresh": False}
        if action == "captures":
            return {"open": "captures", "captures": self._captures(), "refresh": False}
        if action.startswith("capture-open:"):
            return self._open_capture(action.split(":", 1)[1])
        if action == "storage":
            return {"open": "storage", "storage": self._storage(), "refresh": False}
        if action == "stats":
            return {"open": "stats", "stats": self._stats(), "refresh": False}
        if action == "mouse":
            return {"open": "mouse", "refresh": False}
        if action.startswith("mouse-"):
            key, _, direction = action[len("mouse-"):].partition(":")
            if key not in padmodes.MOUSE_CHOICES:
                return {"message": "Unknown setting."}
            self.settings["mouse"] = padmodes.cycle_mouse(self.settings["mouse"], key,
                                                          -1 if direction == "back" else 1)
            self._save()
            return {}
        if action == "clock":
            return {"open": "clock", "refresh": False}
        if action.startswith("clock-"):
            key, _, direction = action[len("clock-"):].partition(":")
            if key not in clockprefs.CLOCK_CHOICES or direction not in ("", "back"):
                return {"message": "Unknown setting.", "refresh": False}
            with self._state_lock:
                self.settings["clock"] = clockprefs.cycle_clock(self.settings["clock"], key,
                                                                -1 if direction == "back" else 1)
            self._save()
            return {}
        if action == "textsize":
            sizes = config.TEXT_SIZES
            i = sizes.index(self.settings["text_size"]) if self.settings["text_size"] in sizes else 0
            self.settings["text_size"] = sizes[(i + 1) % len(sizes)]
            self._save()
            return {}
        if action == "youtubetv":
            self._clear_youtube_recovery()
            return self._youtube_player_status()
        if action.startswith("youtube-player:"):
            mode = action.split(":", 1)[1]
            if mode not in config.YOUTUBE_PLAYERS:
                return {"message": "Unknown setting.", "refresh": False}
            self._clear_youtube_recovery()
            with self._state_lock:
                self.settings["youtube_player"] = mode
                if mode == "edge_tv":
                    self.settings["youtube_tv"] = True
                elif mode == "website":
                    self.settings["youtube_tv"] = False
            self._save()
            status = self._youtube_player_status()
            status["refresh"] = True
            if self.save_failed:
                status["error"] = "Changed for this session, but settings could not be saved."
            return status
        if action == "youtube-vacuumtube-browse":
            self._clear_youtube_recovery()
            chosen = self.pick_exe()
            if not chosen:
                status = self._youtube_player_status()
                status["cancelled"] = True
                return status
            ok, reason, valid_path = launcher.validate_vacuumtube_path(chosen)
            if not ok:
                log.write(f"youtube: VacuumTube path rejected ({reason})")
                status = self._youtube_player_status()
                status["error"] = _vacuumtube_validation_error(reason)
                return status
            with self._state_lock:
                self.settings["youtube_vacuumtube_path"] = valid_path
                self.settings["youtube_player"] = "vacuumtube"
            self._save()
            status = self._youtube_player_status()
            status["refresh"] = True
            if self.save_failed:
                status["error"] = "Selected for this session, but settings could not be saved."
            else:
                status["message"] = "VacuumTube saved."
            return status
        if action == "youtube-vacuumtube-detect":
            self._clear_youtube_recovery()
            found = launcher.detect_vacuumtube_path()
            if not found:
                status = self._youtube_player_status()
                status["error"] = "VacuumTube was not found in the default install folder. Use Choose VacuumTube.exe."
                return status
            with self._state_lock:
                self.settings["youtube_vacuumtube_path"] = found
                self.settings["youtube_player"] = "vacuumtube"
            self._save()
            status = self._youtube_player_status()
            status["refresh"] = True
            if self.save_failed:
                status["error"] = "Found for this session, but settings could not be saved."
            else:
                status["message"] = "VacuumTube saved."
            return status
        if action.startswith("youtube-recovery-dismiss:"):
            try:
                attempt = int(action.split(":", 1)[1])
            except ValueError:
                return {"refresh": False}
            self._clear_youtube_recovery(attempt)
            return {"refresh": False}
        if action == "youtube-recovery-dismiss":
            return {"refresh": False}
        if action.startswith("youtube-open-browser:"):
            try:
                expected_attempt = int(action.split(":", 1)[1])
            except ValueError:
                return {"refresh": False}
            with self._activate_lock:
                rec = self._youtube_recovery
                if rec is None or rec[0] != expected_attempt:
                    return {"refresh": False}
                if (self._shutdown.is_set() or getattr(self, "_upd_phase", "idle") == "restarting"
                        or self._activating or self.launching is not None or self.hidden or self.web_mode
                        or self.watch is not None or self.active_tile is not None):
                    self._youtube_recovery = None
                    return {"message": "Another app is still active. Close it or return to GameNow first.",
                            "refresh": False}
                if (self.settings.get("youtube_player") != "vacuumtube"
                        or not any(t.id == "stock-youtube" for t in self._visible_tiles())):
                    self._youtube_recovery = None
                    return {"refresh": False}
                _, origin = rec
                self._youtube_recovery = None
                self._activating = True
            try:
                stock_yt = stock.BY_ID["stock-youtube"]
                url = launcher.tv_fallback_url(stock_yt.target)
                log.write("youtube: opening regular site on explicit user request")
                return self._open_web(
                    config.Tile(kind=config.WEB, name=stock_yt.name, target=url,
                                color=stock_yt.color, id=stock_yt.id),
                    focus_after=origin,
                    mark_recent=stock.to_tile(stock_yt),
                )
            finally:
                with self._activate_lock:
                    self._activating = False
        if action == "youtube-open-browser":
            return {"refresh": False}
        if action in ("sounds", "boot", "edgeweb", "systems", "contrast", "motion", "swapab",
                      "dynamicbg", "autoimport"):
            key = {"sounds": "sounds", "boot": "boot_animation", "edgeweb": "web_in_edge", "dynamicbg": "dynamic_bg",
                   "systems": "system_shelves", "contrast": "high_contrast",
                   "motion": "reduce_motion", "swapab": "swap_ab", "autoimport": "auto_import_games"}[action]
            with self._state_lock:
                self.settings[key] = not self.settings[key]
            self._save()
            return {}
        if action == "intro":
            with self._state_lock:
                self.settings["intro_video"] = "once" if self.settings["intro_video"] == "always" else "always"
            self._save()
            return {}
        if action == "intro-seen":
            # The page played the one-time intro (D-92). Saved once; later reports change nothing.
            with self._state_lock:
                if self.settings["intro_seen"]:
                    return {"refresh": False}
                self.settings["intro_seen"] = True
            self._save()
            log.write("startup: intro video played; it will not play again unless Every start is on")
            return {"refresh": False}
        if action == "lightres":
            with self._state_lock:
                message = lightres.toggle(self.settings)
            self._save()
            log.write(f"settings: light on resources {'on' if self.settings['light_resources'] else 'off'}")
            return {"message": message}
        if action == "idle":
            self.settings["idle_screen"] = "dim" if self.settings["idle_screen"] == "screensaver" else "screensaver"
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
                "text": "At your next sign-in GameNow starts instead of the taskbar and desktop, "
                        "watched by GameNow's supervisor: if GameNow crashes it is restarted, a "
                        "failed update is rolled back, and if nothing works the Windows desktop "
                        "starts. To reach Windows at any time use the quick menu's Windows desktop "
                        "item, or hold View + Menu on the controller while the PC starts.",
                "yes": "Replace", "then": "action:shell-confirm"}}
        if action == "shell-confirm":
            if not updater.is_frozen():
                return {"message": "Only the GameNow.exe build can replace the desktop."}
            command = supervision.command("shell")
            if command is None:
                # Without the supervisor nothing would recover a crash: refuse rather than risk
                # a black screen.
                return {"message": "The supervisor that keeps GameNow running could not be "
                                   "installed, so the desktop was not replaced. See gamenow.log."}
            try:
                system.set_shell(command)
            except OSError as exc:
                return {"message": f"Could not change the setting: {exc}"}
            log.write(f"shell: GameNow (supervised) set as the sign-in shell: {command}")
            return {"message": "GameNow will start instead of the Windows desktop at your next sign-in."}
        if action == "controlcentre":
            # Escape tapped on the launcher page (#28): the same Control Centre as the Menu
            # button, and only while GameNow itself is the thing on screen.
            if not (self.hidden or self.web_mode or self.menu_open or self.launching is not None):
                self._open_menu()
            return {"refresh": False}
        if action == "exit":
            if self._shell_on() and not system.explorer_running():
                system.start_explorer()   # never leave a black screen behind
            self.request_exit()
            return {"refresh": False}
        if action.startswith("safe-"):
            return self._safe_action(action)
        return {"message": "Unknown action."}

    def _safe_action(self, action: str) -> dict:
        """Safe mode's choices (see the page's safe mode dialog)."""
        if action == "safe-restart":        # try the normal GameNow again
            self.exit_code = supervision.restart_code()
            if self.window is not None:
                self.window.destroy()
            return {"refresh": False}
        if action == "safe-desktop":
            system.start_explorer()
            return {"message": "The Windows desktop is starting. GameNow stays open."}
        if action == "safe-reset":
            from .. import safeio
            moved = safeio.quarantine(self.path) if self.path.exists() else None
            log.write(f"safe mode: settings set aside as {moved}")
            self.exit_code = supervision.restart_code()
            if self.window is not None:
                self.window.destroy()
            return {"refresh": False}
        if action == "safe-rollback":
            from .. import supervisor
            app = Path(sys.executable)
            if not supervisor.previous_exe(app).exists():
                return {"message": "There is no previous version to go back to."}
            if not supervisor.roll_back(app, self.data_dir, log.write):
                return {"message": "Could not go back to the previous version. See gamenow.log."}
            self.exit_code = supervision.restart_code()
            if self.window is not None:
                self.window.destroy()
            return {"refresh": False}
        return {"message": "Unknown action."}

    def _shell_on(self) -> bool:
        return not preview_mode.ENABLED and "gamenow" in system.shell_value().lower()

    def _toggle_startup(self) -> str:
        if preview_mode.ENABLED:
            return "Startup registration is disabled in GameNow Obsidian Preview."
        new_state = not self.startup_on
        try:
            win.set_startup(new_state, (supervision.command("startup") or startup_command()) if new_state else "")
        except OSError as exc:
            return f"Could not change startup setting: {exc}"
        self.startup_on = new_state
        return "GameNow will start with Windows." if new_state else "GameNow will not start with Windows."

    def _set_update_status(self, status: str) -> None:
        self.update_status = status
        self._run_js("window.gn && window.gn.refresh()")

    def _check_and_update(self, auto: bool) -> None:
        """auto=True: startup check, only reports. auto=False: from Settings, installs when found."""
        if preview_mode.ENABLED:
            return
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
        if updater.tag_sha(info.tag) in {b[:7] for b in supervision.skipped_builds()}:
            self._set_update_status("Up to date")
            log.write(f"update: {info.tag} was rolled back before; not offered again")
            return
        if not updater.is_newer(BUILD_ID, info.tag, BUILD_NUMBER):
            self._set_update_status("Up to date")
            if not auto:
                self._toast("GameNow is up to date.")
            return

        self.update = info
        if auto:
            self._set_update_status("Update available")
            self._notify("An update is available. Open Settings and choose Update GameNow.", "\u2B06")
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
            how = updater.install_and_restart(dest, Path(sys.executable), supervision.supervised())
        except OSError as exc:
            log.write(f"update: could not install: {exc}")
            self._set_update_status("Install failed")
            self._toast(f"Could not install the update: {exc}")
            return
        if how == "supervised":
            self.exit_code = supervision.restart_code()   # the supervisor starts the new version
        if self.window is not None:
            self.window.destroy()


def _vacuumtube_validation_error(reason: str) -> str:
    """User-facing validation error without embedding local paths."""
    return {
        "wrong_exe": "Choose VacuumTube.exe (other executables are not allowed here).",
        "remote": "Choose a local VacuumTube.exe on this PC (network paths are not allowed).",
        "missing": "VacuumTube.exe was not found at that location.",
        "not_file": "VacuumTube.exe was not found at that location.",
        "unset": "Choose VacuumTube.exe first.",
    }.get(reason, "That VacuumTube path could not be used.")
