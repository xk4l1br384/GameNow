"""The phone remote inside GameNow: turning it on and off, pairing, and what each button,
typed text and library tap does depending on what is on screen."""
from __future__ import annotations

import json

from .. import audio, log, preview_mode, qr, remote, sections, system

BUTTONS = {"up", "down", "left", "right", "a", "b", "x", "y", "lb", "rb", "lt", "rt", "view", "menu"}
# While an app is in front, the remote's buttons become keys for it.
APP_KEYS = {"up": "up", "down": "down", "left": "left", "right": "right", "a": "enter", "b": "escape",
            "x": "space", "lb": "pageup", "rb": "pagedown"}
# While a website is shown in GameNow's window: commands for its controller layer (pad.js).
WEB_COMMANDS = {"up": "up", "down": "down", "left": "left", "right": "right", "a": "select",
                "b": "back", "lb": "previous", "rb": "next", "x": "playpause"}


class RemoteMixin:
    """Phone remote."""

    def _remote_init(self) -> None:
        self._remote_key_path = self.data_dir / "remote.json"
        self._remote: remote.RemoteServer | None = None

    def _remote_start(self) -> bool:
        if preview_mode.ENABLED:
            return False
        if self._remote is None:
            self._remote = remote.RemoteServer(remote.load_key(self._remote_key_path), {
                "GET /api/state": lambda body: self.remote_state(),
                "GET /api/library": lambda body: self.remote_library(),
                "POST /api/press": lambda body: self.remote_press(str(body.get("button", ""))),
                "POST /api/text": lambda body: self.remote_text(str(body.get("text", ""))),
                "POST /api/launch": lambda body: self.remote_launch(str(body.get("id", ""))),
                "POST /api/volume": lambda body: self.remote_volume(str(body.get("change", ""))),
            })
        return self._remote.start() is not None

    def _remote_stop(self) -> None:
        if self._remote is not None:
            self._remote.stop()

    def _remote_info(self) -> dict:
        """What Settings > Phone remote shows."""
        on = self.settings["remote"] and self._remote is not None and self._remote.running
        info = {"open": "remote", "on": bool(on), "refresh": False}
        if on:
            ip = remote.lan_address()
            if ip is None:
                info["message"] = "This PC is not on a network the phone can reach. Connect it to Wi-Fi or Ethernet."
            else:
                url = self._remote.url(ip)
                info.update({"url": url, "address": f"{ip}:{self._remote.port}", "qr": qr.svg(url)})
        return info

    def _remote_action(self, action: str) -> dict:
        if action == "remote":
            return self._remote_info()
        if action == "remote-on":
            self.settings["remote"] = True
            self._save()
            if not self._remote_start():
                return {**self._remote_info(), "message": "Could not start the remote: no free port."}
            return self._remote_info()
        if action == "remote-off":
            self.settings["remote"] = False
            self._save()
            self._remote_stop()
            return self._remote_info()
        if action == "remote-newkey":
            key = remote.save_key(self._remote_key_path, remote.new_key())
            if self._remote is not None:
                self._remote.key = key
            log.write("remote: new pairing code; phones must scan again")
            return {**self._remote_info(), "message": "New code. Phones paired before must scan it again."}
        return {"message": "Unknown action."}

    # --- what the phone asks for ------------------------------------------------------------

    def remote_state(self) -> dict:
        if self.web_mode:
            screen, title = "web", getattr(self._web, "title", None) or "Website"
        elif self.hidden:
            screen, title = "app", self.active_tile.name if self.active_tile else "An app"
        else:
            screen, title = "home", "GameNow"
        return {"screen": screen, "title": title, "menu": bool(self.menu_open), "volume": audio.get()}

    def remote_library(self) -> dict:
        out = []
        for section in (sections.GAMES, sections.APPS):
            for tile in sections.tiles_in(section, self._visible_tiles()):
                item = self._item_fields(tile)
                out.append({"id": tile.id, "name": tile.name, "section": section,
                            "category": item["category"], "lastPlayed": item["lastPlayed"]})
        out.sort(key=lambda it: (-it["lastPlayed"], it["name"].lower()))
        return {"items": out}

    def remote_press(self, button: str) -> dict:
        if button not in BUTTONS:
            return {"ok": False}
        if self.menu_open:
            if button == "menu":
                self._close_menu()
            else:
                name = "b" if button == "view" else button
                self._menu_js(f"window.ov && window.ov.onInput({json.dumps(name)})")
        elif button == "menu":
            self._open_menu()
        elif self.web_mode:
            if button == "view":
                self._close_web()
            elif button in WEB_COMMANDS:
                self._web_command(WEB_COMMANDS[button])
        elif self.hidden:
            if button in APP_KEYS:
                system.tap(APP_KEYS[button])
        elif self.launching is None:
            self._emit(button)
        return {"ok": True}

    def remote_text(self, text: str) -> dict:
        text = text[:500]
        if not text:
            return {"ok": False}
        if self.hidden or self.web_mode:
            system.type_text(text)          # into the app or website in front
        else:
            self._run_js(f"window.gn && window.gn.remoteText({json.dumps(text)})")
        return {"ok": True}

    def remote_launch(self, item_id: str) -> dict:
        if not any(t.id == item_id for t in self._visible_tiles()):
            return {"ok": False, "message": "That game is not in GameNow any more."}
        if self.hidden or self.web_mode or self.launching is not None:
            return {"ok": False, "message": "Something is already running. Close it first (Menu, then Close)."}
        # Through the page, so the launch looks and behaves exactly like choosing the tile.
        self._run_js(f"window.gn && window.gn.remoteLaunch({json.dumps(item_id)})")
        return {"ok": True}

    def remote_volume(self, change: str) -> dict:
        if change not in ("up", "down", "mute"):
            return {"ok": False}
        result = self.menu_action("volume", change)
        return {"ok": True, "volume": result.get("volume") or audio.get()}
