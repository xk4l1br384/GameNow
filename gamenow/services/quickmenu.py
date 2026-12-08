"""The quick menu drawer shown over other apps."""
from __future__ import annotations

import threading
import time

from .. import audio, log, padmodes, system
from .common import DESKTOP, LAUNCHER_TITLE, MENU_HTML, MENU_TITLE, STATUS_EVERY, WIFI_EVERY
from .facades import MenuApi


class QuickMenuMixin:
    """The quick menu drawer shown over other apps."""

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
        volume = {"id": "volume", "label": "Volume", "icon": "\U0001F50A",
                  "hint": "Left / right to change, A to mute", "slider": True}
        level = audio.get()
        if level is not None:
            volume.update(level)
        items.append(volume)
        if self.hidden and self.active_tile is not None:
            mode = self._pad_mode(self.active_tile)
            items.append({"id": "mode", "label": "Controller as", "icon": "\U0001F3AE",
                          "value": padmodes.MODE_LABELS[mode],
                          "hint": "Mouse: sticks move and scroll, RT clicks. Keyboard: D-pad arrows, "
                                  "A Enter, B Escape."})
        if self.hidden and not self.web_mode:
            items.append({"id": "osk", "label": "On-screen keyboard", "icon": "\u2328",
                          "hint": "Windows' keyboard, to type in the app (Y in mouse mode)"})
        app = self._menu_app()
        if app:
            items.append({"id": "close", "label": f"Close {app}", "icon": "\u2715",
                          "hint": "Asks it to close; ends it if it has not after 4 seconds",
                          "confirm": f"Close {app}? Unsaved progress may be lost."})
            items.append({"id": "kill", "label": f"Force close {app}", "icon": "\u26A0", "danger": True,
                          "hint": "For a frozen app: ends it right away",
                          "confirm": f"End {app} now? Unsaved progress will be lost."})
        items += [
            {"id": "hdr", "label": "Toggle HDR", "icon": "\u2600", "hint": "Same as Win+Alt+B"},
            {"id": "desktop", "label": "Windows desktop", "icon": "\u229E"},
            {"id": "power", "label": "Power", "icon": "\u23FB", "hint": "Sleep, restart, shut down, lock",
             "children": [
                 {"id": "sleep", "label": "Sleep", "icon": "\u263E", "confirm": "Put the PC to sleep?"},
                 {"id": "restart", "label": "Restart", "icon": "\u21BB", "confirm": "Restart the PC?"},
                 {"id": "shutdown", "label": "Shut down", "icon": "\u23FB", "confirm": "Shut down the PC?"},
                 {"id": "lock", "label": "Lock", "icon": "\U0001F512", "hint": "Show the Windows sign-in screen"},
             ]},
            {"id": "dismiss", "label": "Close menu", "icon": "\u2190"},
        ]
        return {"items": items, "status": self.status()}

    def menu_action(self, action: str, arg: str = "") -> dict:
        log.write(f"menu: {action} {arg}".rstrip())
        if action == "volume":
            if arg not in ("mute", "up", "down"):
                return {}
            exact = audio.toggle_mute() if arg == "mute" else audio.change(1 if arg == "up" else -1)
            if exact is not None:
                return {"volume": exact}
            # No Core Audio: the media keys still work (and show Windows' own volume flyout).
            system.volume(arg)
            if arg != "mute":
                system.volume(arg)   # one press is only 2%
            return {}
        if action == "mode":
            tile = self.active_tile
            if tile is not None:
                self.item_state.set_pad_mode(tile.id, padmodes.next_mode(self._pad_mode(tile)))
                self._save()
            return {"refresh": True}
        if action in ("dismiss", "home", "hdr", "desktop", "close", "kill", "sleep", "restart", "shutdown",
                      "lock", "osk"):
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
        if action in ("close", "kill"):
            self._close_menu(refocus=False)
            threading.Thread(target=self._close_app, args=(action == "kill",), daemon=True).start()
            return
        if action == "osk":
            self._close_menu()   # the app gets focus back, then the keyboard types into it
            time.sleep(0.2)
            log.write(f"menu: on-screen keyboard {system.toggle_osk()}")
            return
        if action == "lock":
            self._close_menu(refocus=False)
            system.lock()
            return
        if action in ("sleep", "restart", "shutdown"):
            self._close_menu(refocus=False)
            time.sleep(0.5)
            try:
                getattr(system, action)()
            except Exception as exc:
                log.write(f"menu: {action} failed: {exc}")

    def _close_app(self, force: bool = False) -> None:
        """Close the app that was in front: politely first, then by force (or by force
        straight away for a frozen app)."""
        if self.web_mode:
            self._close_web()
            return
        hwnd, pid, title = self._menu_target
        if not hwnd or system.is_protected(pid, system.process_name(pid), self._pids()):
            return
        if force:
            log.write(f"menu: force closing '{title}' (pid {pid})")
            system.kill_tree(pid)
            if self.hidden:
                self._restore()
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

    def _wifi(self) -> dict:
        """Network name and signal, checked less often than the rest (it runs netsh)."""
        at, cached = getattr(self, "_wifi_cache", (0.0, None))
        if cached is None or time.monotonic() - at >= WIFI_EVERY:
            cached = system.wifi() or {}
            self._wifi_cache = (time.monotonic(), cached)
        return {k: v for k, v in cached.items() if v is not None}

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
        if result["network"] == "wifi":
            result.update(self._wifi())
        self._status = (time.monotonic(), result)
        return result
