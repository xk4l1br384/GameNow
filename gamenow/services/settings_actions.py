"""Utilities and Settings cards, startup entry and in-app updates."""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from .. import config, griddb, log, padmodes, stock, system, updater, win
from ..build_info import BUILD_ID
from .common import startup_command


class SettingsMixin:
    """Utilities and Settings cards, startup entry and in-app updates."""

    def _run_action(self, action: str) -> dict:
        if action == "import":
            return {"open": "import", "refresh": False}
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
        if action == "remote" or action.startswith("remote-"):
            return self._remote_action(action)
        if action == "plex" or action.startswith("plex-"):
            return self._plex_action(action)
        if action == "pick":
            return {"open": "pick", "refresh": False}
        if action == "notice-seen":
            self._config_notice = ""
            return {"refresh": False}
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
        if action in ("sounds", "boot", "edgeweb", "systems"):
            key = {"sounds": "sounds", "boot": "boot_animation", "edgeweb": "web_in_edge",
                   "systems": "system_shelves"}[action]
            self.settings[key] = not self.settings[key]
            self._save()
            return {}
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
