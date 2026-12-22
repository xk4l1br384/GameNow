"""The quick menu drawer shown over other apps."""
from __future__ import annotations

import json
import os
import secrets
import threading
import time

from .. import audio, display, launcher, log, padmodes, preview_mode, system, telemetry
from ..window_previews import Session as PreviewSession
from .common import DESKTOP, LAUNCHER_TITLE, MENU_HTML, MENU_TITLE, STATUS_EVERY, WIFI_EVERY
from .facades import MenuApi


PAGE_SCREENS = ("wifi", "bluetooth", "captures")   # GameNow screens the quick menu can open
MEDIA_KEYS = {"playpause": "media_playpause", "next": "media_next", "prev": "media_prev"}


class QuickMenuMixin:
    """The quick menu drawer shown over other apps."""

    # --- quick menu -------------------------------------------------------------------------

    def _menu_js(self, script: str) -> None:
        if self._inline_menu:
            self._run_js(script)
            return
        menu = self.menu
        if menu is None:
            return
        try:
            menu.evaluate_js(script)
        except Exception:
            pass

    def _menu_state_lock(self) -> threading.RLock:
        lock = getattr(self, "_menu_lock", None)
        if lock is None:
            lock = self._menu_lock = threading.RLock()
        return lock

    def _is_shutting_down(self) -> bool:
        ev = getattr(self, "_shutdown", None)
        return bool(ev is not None and ev.is_set())

    def _retire_menu_generation(self) -> None:
        with self._menu_state_lock():
            previews = getattr(self, "_switch_previews", None)
            if previews:
                previews.clear()
                self._switch_previews = None
            self._menu_gen = getattr(self, "_menu_gen", 0) + 1
            self._menu_close_tokens = {}
            self._menu_pending_close = None

    def _open_menu(self) -> None:
        if self._shutdown.is_set() or self.menu_open or self._menu_busy:
            return
        self._menu_busy = True
        self._deferred_empty_since = None   # time spent in the menu never counts toward a blank
        self._retire_menu_generation()
        # Remember what was in front: that is the app "Close" refers to.
        target = system.foreground()
        self._menu_target = target
        self._menu_target_started = system.process_started_at(target[1]) if target[1] else None
        threading.Thread(target=self._show_menu, daemon=True).start()

    def _show_menu(self) -> None:
        try:
            if self._shutdown.is_set():
                return
            launcher = self._hwnd(LAUNCHER_TITLE)
            if not self.hidden and not self.web_mode and launcher and self._menu_target[0] == launcher and self.window is not None:
                self._inline_menu = True
                self.menu_open = True
                try:
                    if self.window.evaluate_js("window.ov ? (window.ov.open(), true) : false"):
                        return
                except Exception as exc:
                    log.write(f"menu: inline unavailable, using native fallback: {exc}")
                self.menu_open = False
            self._inline_menu = False
            if self.menu is None:
                import webview

                ready = threading.Event()
                menu = webview.create_window(
                    MENU_TITLE, url=MENU_HTML.as_uri(), js_api=MenuApi(self), width=960, height=320,
                    frameless=True, on_top=True, hidden=True, background_color="#0b1018",
                )
                menu.events.loaded += ready.set
                menu.events.closed += self._on_menu_closed
                self.menu = menu
                if self._shutdown.is_set():
                    self._close_auxiliary_windows()
                    return
                if not ready.wait(10):
                    log.write("menu: page did not load within 10s")
            if self._shutdown.is_set():
                self._close_auxiliary_windows()
                return
            system.set_taskbar_visible(False)   # it would pop up over a full-screen app
            menu = self.menu
            if menu is None or self._shutdown.is_set():
                self._close_auxiliary_windows()
                return
            menu.show()
            if self._shutdown.is_set():
                self._close_auxiliary_windows()
                return
            hwnd = self._hwnd(MENU_TITLE)
            system.place_bottom(hwnd, over=self._menu_target[0])
            system.force_foreground(hwnd)
            self.menu_open = True
            self._menu_js("window.ov && window.ov.open()")
            log.write(f"menu: opened over hwnd={self._menu_target[0]} pid={self._menu_target[1]}")
        except Exception as exc:
            log.write(f"menu: could not open: {exc}")
            self.menu_open = False
            self._inline_menu = False
            system.set_taskbar_visible(True)
        finally:
            self._menu_busy = False

    def _close_menu(self, refocus: bool = True) -> None:
        with self._menu_state_lock():
            was_open = getattr(self, "menu_open", False)
            self.menu_open = False
            self._retire_menu_generation()
        if not was_open:
            return
        self._deferred_empty_since = None   # a fresh blank is required after the menu closes
        self._finish_close_menu(refocus=refocus)

    def _finish_close_menu(self, refocus: bool = True) -> None:
        if getattr(self, "_inline_menu", False):
            self._menu_js("window.ov && window.ov.close()")
            self._inline_menu = False
            return
        self._menu_js("window.ov && window.ov.close()")
        try:
            self.menu.hide()
        except Exception as exc:
            log.write(f"menu: could not hide: {exc}")
        system.set_taskbar_visible(True)
        if not refocus:
            return
        if getattr(self, "_steam_ontop_deferred", False):
            # GameNow is deliberately lowered (a prompt or the app is in front): dismissing the
            # menu never raises it. Only Back to GameNow / recall, or the verified automatic
            # return, bring it forward. Give the previous window its input back.
            target = self._menu_target[0]
            if target and target != self._hwnd(LAUNCHER_TITLE):
                system.force_foreground(target)
            return
        if not self.hidden and not self.web_mode:
            system.force_foreground(self._hwnd(LAUNCHER_TITLE))
        elif self._menu_target[0]:
            system.force_foreground(self._menu_target[0])   # give the app its input back

    def _on_menu_closed(self) -> None:
        with self._menu_state_lock():
            self.menu = None
            if self._inline_menu:
                return
            self.menu_open = False
            self._retire_menu_generation()
        system.set_taskbar_visible(True)

    def _resolve_menu_close_target(self, gen: int | None = None) -> dict | None:
        """Bind a verified, immutable close target snapshot for the current menu generation.
        Returns None when identity cannot be positively established or target is protected."""
        if gen is None:
            gen = getattr(self, "_menu_gen", 0)
        if getattr(self, "web_mode", False) and getattr(self, "_web", None) is not None:
            return {
                "gen": gen,
                "kind": "web",
                "web": self._web,
                "label": getattr(self._web, "title", None) or "the website",
            }
        hwnd, pid, title = getattr(self, "_menu_target", (0, 0, ""))
        started_at = getattr(self, "_menu_target_started", None)
        if not hwnd or not pid or pid <= 4 or started_at is None:
            return None
        own = system.own_pids(include_unverified=True)
        pname = system.process_name(pid)
        if system.is_protected(pid, pname, own):
            return None
        if not system.pid_matches(pid, started_at):
            return None
        if system.IS_WINDOWS and system.window_pid(hwnd) != pid:
            return None
        label = title or pname or "this app"
        tile = getattr(self, "active_tile", None)
        cover = getattr(self, "_cover", None)
        if tile is not None and tile.id != "desktop":
            if (cover is not None and pid == cover.game_pid
                    and cover.game_started_at is not None
                    and started_at == cover.game_started_at):
                label = tile.name
            else:
                try:
                    if pid in launcher.running_pids(tile):
                        label = tile.name
                except Exception:
                    pass
        return {
            "gen": gen,
            "kind": "window",
            "hwnd": hwnd,
            "pid": pid,
            "started_at": started_at,
            "label": label,
        }

    def _menu_app(self) -> str | None:
        """Name of the app the menu can close, or None when there is nothing safe to close."""
        target = self._resolve_menu_close_target()
        return target["label"] if target is not None else None

    def menu_state(self) -> dict:
        # Capture the generation first, before any blocking work, so a refresh that stalls
        # (window listing, audio) can never mint into, or clear, a later generation.
        with self._menu_state_lock():
            gen_before = getattr(self, "_menu_gen", 0)
            pending = getattr(self, "_menu_pending_close", None)
            has_pending = pending is not None and pending[0] == gen_before
            can_mint = getattr(self, "menu_open", False) and not self._is_shutting_down() and not has_pending
        items = []
        if self.hidden or self.web_mode or self._steam_ontop_deferred:
            items.append({"id": "home", "label": "Back to GameNow", "icon": "\u2302"})
        podcast = self._podcast_menu_item()
        if podcast:
            items.append(podcast)
        volume = {"id": "volume", "label": "Volume", "icon": "\U0001F50A",
                  "hint": "Left / right to change, A to mute", "slider": True}
        level = audio.get()
        if level is not None:
            volume.update(level)
        items.append(volume)
        items += self._notice_items()
        items.append({"id": "media", "label": "Media", "icon": "\u23EF",
                      "hint": "Play, pause or skip whatever is playing (music, video, Plex...)",
                      "children": [
                          {"id": "media", "arg": "playpause", "label": "Play / pause", "icon": "\u23EF"},
                          {"id": "media", "arg": "next", "label": "Next", "icon": "\u23ED"},
                          {"id": "media", "arg": "prev", "label": "Previous", "icon": "\u23EE"},
                      ]})
        if self.hidden and self.active_tile is not None and not self._is_vacuumtube_tile(self.active_tile):
            mode = self._pad_mode(self.active_tile)
            items.append({"id": "mode", "label": "Controller as", "icon": "\U0001F3AE",
                          "value": padmodes.MODE_LABELS[mode],
                          "hint": "Mouse: sticks move and scroll, RT clicks. Keyboard: D-pad arrows, "
                                  "A Enter, B Escape."})
        items.append({"id": "screenshot", "label": "Screenshot", "icon": "\U0001F4F7",
                      "hint": "Saved to Pictures > Screenshots (Utilities > Captures)"})
        if self.hidden and not self.web_mode:
            items.append({"id": "osk", "label": "On-screen keyboard", "icon": "\u2328",
                          "hint": "Windows' keyboard, to type in the app (Y in mouse mode)"})
        if (system.IS_WINDOWS and preview_mode.ENABLED and can_mint
                and os.environ.get("OBSIDIAN_DWM_PREVIEW") == "1"):
            session = PreviewSession()
            switch = self._switch_items(session)
            with self._menu_state_lock():
                if self._menu_gen == gen_before and self.menu_open and not self._is_shutting_down():
                    previous = getattr(self, "_switch_previews", None)
                    if previous:
                        previous.clear()
                    self._switch_previews = session
        else:
            switch = self._switch_items()
        if switch:
            items.append({"id": "switcher", "label": "Switch to", "icon": "\u29C9",
                          "hint": "Another open app or game", "children": switch})
        close_target = self._resolve_menu_close_target(gen=gen_before) if can_mint else None
        close_token = kill_token = ""
        with self._menu_state_lock():
            tokens = getattr(self, "_menu_close_tokens", None)
            if tokens is None:
                tokens = {}
                self._menu_close_tokens = tokens
            if getattr(self, "_menu_gen", 0) != gen_before:
                # A stale refresh (menu retired/reopened meanwhile) must not touch the
                # current generation's tokens.
                close_target = None
            else:
                tokens.clear()
                pending = getattr(self, "_menu_pending_close", None)
                has_pending = pending is not None and pending[0] == gen_before
                if (close_target is not None
                        and getattr(self, "menu_open", False)
                        and not self._is_shutting_down()
                        and not has_pending):
                    close_token = secrets.token_urlsafe(12)
                    kill_token = secrets.token_urlsafe(12)
                    tokens[close_token] = ("close", close_target)
                    tokens[kill_token] = ("kill", close_target)
                else:
                    close_target = None
        if close_target is not None:
            app = close_target["label"]
            items.append({"id": "close", "arg": close_token, "label": f"Close {app}", "icon": "\u2715",
                          "hint": "Asks it to close; ends it if it has not after 4 seconds",
                          "confirm": f"Close {app}? Unsaved progress may be lost."})
            items.append({"id": "kill", "arg": kill_token, "label": f"Force close {app}", "icon": "\u26A0", "danger": True,
                          "hint": "For a frozen app: ends it right away",
                          "confirm": f"End {app} now? Unsaved progress will be lost."})
        items.append({"id": "captures", "label": "Captures", "hint": "Open capture gallery"})
        items += self._hardware_items()
        items.append({"id": "connections", "label": "Wi-Fi and Bluetooth", "icon": "\U0001F4F6",
                      "hint": "Opens GameNow's Wi-Fi or Bluetooth screen",
                      "children": [
                          {"id": "open-page", "arg": "wifi", "label": "Wi-Fi networks", "icon": "\U0001F4F6"},
                          {"id": "open-page", "arg": "bluetooth", "label": "Bluetooth devices", "icon": "\u16D2"},
                      ]})
        items += [
            ({"id": "exit", "label": "Exit GameNow", "icon": "\u21AA",
              "confirm": "Exit GameNow and close its windows?"}
             if preview_mode.ENABLED else
             {"id": "desktop", "label": "Windows desktop", "icon": "\u229E"}),
            {"id": "power", "label": "Power", "icon": "\u23FB", "hint": "Sleep, restart, shut down, lock",
             "children": [
                 {"id": "sleep", "label": "Sleep", "icon": "\u263E", "confirm": "Put the PC to sleep?"},
                 {"id": "restart", "label": "Restart", "icon": "\u21BB", "confirm": "Restart the PC?"},
                 {"id": "shutdown", "label": "Shut down", "icon": "\u23FB", "confirm": "Shut down the PC?"},
                 {"id": "lock", "label": "Lock", "icon": "\U0001F512", "hint": "Show the Windows sign-in screen"},
             ]},
            {"id": "dismiss", "label": "Close menu", "icon": "\u2190"},
        ]
        if preview_mode.ENABLED:
            items = [it for it in items if it["id"] not in preview_mode.BLOCKED_MENU_ITEMS]
        return {"items": items, "status": self.status(), "look": self._menu_look()}

    def _menu_look(self) -> dict:
        """The Control Centre follows the launcher's theme and accessibility settings."""
        return {"theme": self.settings["theme"], "textSize": self.settings["text_size"],
                "highContrast": self.settings["high_contrast"], "reduceMotion": self.settings["reduce_motion"],
                "swapAB": self.settings["swap_ab"], "accent": self.settings["accent"],
                "glow": self.settings["glow"]}

    # --- display and sound hardware -------------------------------------------------------

    def _menu_display(self) -> str | None:
        """The monitor the menu is about: the one the app (or GameNow) is on."""
        hwnd = self._menu_target[0] if self.hidden else self._hwnd(LAUNCHER_TITLE)
        return display.monitor_device(hwnd or 0)

    def _hardware_items(self) -> list[dict]:
        items = []
        outputs = audio.devices()
        if outputs and len(outputs["devices"]) > 1:
            current = next((d["name"] for d in outputs["devices"] if d["id"] == outputs["default"]), "")
            items.append({"id": "output", "label": "Sound output", "icon": "\U0001F3A7", "cycle": True,
                          "value": current, "hint": "Left / right to switch"})
        device = self._menu_display()
        rates = display.refresh_info(device)
        if rates and len(rates["rates"]) > 1:
            items.append({"id": "refresh", "label": "Refresh rate", "icon": "\u21C5", "cycle": True,
                          "value": f"{rates['current']} Hz", "hint": "Left / right to change"})
        modes = display.mode_info(device)
        trial = self._resolution_trial()
        if modes and len(modes["sizes"]) > 1:
            w, h, _hz = modes["current"]
            items.append({"id": "resolution", "label": "Resolution", "icon": "\u2B1A", "cycle": True,
                          "value": f"{w} \u00D7 {h}", "hint": "Left / right to change"})
        if trial.pending is not None:
            items.append({"id": "reskeep", "label": "Keep this resolution", "icon": "\u2713",
                          "hint": f"Otherwise it goes back in {display.REVERT_AFTER} seconds"})
        hdr = display.hdr(device)
        if hdr and hdr["supported"] and not hdr["force_disabled"]:
            items.append({"id": "hdr", "label": "HDR", "icon": "\u2600",
                          "value": "On" if hdr["enabled"] else "Off", "hint": "A to switch"})
        elif hdr is None:   # can't tell: Windows' own shortcut still works
            items.append({"id": "hdr", "label": "Toggle HDR", "icon": "\u2600", "hint": "Same as Win+Alt+B"})
        return items

    def _resolution_trial(self) -> display.ResolutionTrial:
        trial = getattr(self, "_res_trial", None)
        if trial is None:
            trial = self._res_trial = display.ResolutionTrial(display.set_mode, time.monotonic)
        return trial

    def _cycle_resolution(self, step: int) -> dict:
        device = self._menu_display()
        info = display.mode_info(device)
        if not info:
            return {"refresh": True}
        w, h, hz = info["current"]
        size = display.next_rate(info["sizes"], (w, h), step)
        if size is None or size == (w, h):
            return {"refresh": True}
        new_hz = display.best_rate(info["modes"], size, info["bpp"], hz)
        trial = self._resolution_trial()
        if not trial.start(device, (w, h, hz), (*size, new_hz)):
            return {"refresh": True, "message": f"The display did not accept {size[0]} \u00D7 {size[1]}."}
        timer = threading.Timer(display.REVERT_AFTER + 0.2, self._resolution_timeout)
        timer.daemon = True
        timer.start()
        return {"refresh": True}

    def _resolution_timeout(self) -> None:
        if self._resolution_trial().check():
            log.write("display: resolution not kept; put back")
            if self.menu_open:
                self._menu_js("window.ov && window.ov.reload && window.ov.reload()")

    def _cycle_output(self, step: int) -> dict:
        outputs = audio.devices()
        target = audio.next_device(outputs["devices"], outputs["default"], step) if outputs else None
        if target is None:
            return {"refresh": True}
        if not audio.set_default(target["id"]):
            return {"refresh": True, "message": "Windows did not allow switching the output."}
        return {"refresh": True}

    def _cycle_refresh(self, step: int) -> dict:
        device = self._menu_display()
        info = display.refresh_info(device)
        hz = display.next_rate(info["rates"], info["current"], step) if info else None
        if hz is None or hz == (info or {}).get("current"):
            return {"refresh": True}
        if not display.set_refresh(device, hz):
            return {"refresh": True, "message": f"The display did not accept {hz} Hz."}
        return {"refresh": True}

    def _switch_hdr(self) -> dict | None:
        """Set HDR directly when Windows reports its state; None means use the shortcut."""
        device = self._menu_display()
        state = display.hdr(device)
        if not state or not state["supported"]:
            return None
        if not display.set_hdr(device, not state["enabled"]):
            return {"refresh": True, "message": "Windows did not change HDR."}
        return {"refresh": True}

    def menu_action(self, action: str, arg: str = "") -> dict:
        if preview_mode.blocked_menu(action):
            return {"message": "Unavailable in this independent build."}
        if action == "switch-preview":
            with self._menu_state_lock():
                previews = getattr(self, "_switch_previews", None)
                if previews and self.menu_open and not self._is_shutting_down():
                    title = LAUNCHER_TITLE if self._inline_menu else MENU_TITLE
                    previews.request(arg, lambda: self._hwnd(title))
            return {}
        log.write(f"menu: {action} {arg}".rstrip())
        step = -1 if arg == "prev" else 1
        if action == "output":
            return self._cycle_output(step)
        if action == "refresh":
            return self._cycle_refresh(step)
        if action == "resolution":
            return self._cycle_resolution(step)
        if action == "reskeep":
            kept = self._resolution_trial().keep()
            return {"refresh": True, **({} if kept else {"message": "Could not keep it; it was put back."})}
        if action == "status":
            with self._menu_state_lock():
                previews = getattr(self, "_switch_previews", None)
                if previews:
                    previews.check_source()
            # Only while the quick menu is open (a hidden page may keep its timer running).
            return {"status": self.status()} if self.menu_open else {}
        if action == "hdr":
            direct = self._switch_hdr()
            if direct is not None:
                return direct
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
            if tile is not None and not self._is_vacuumtube_tile(tile):
                self.item_state.set_pad_mode(tile.id, padmodes.next_mode(self._pad_mode(tile)))
                self._save()
            return {"refresh": True}
        if action == "open-page":
            if arg not in PAGE_SCREENS:
                return {}
            threading.Timer(0.05, self._open_page_screen, args=(arg,)).start()
            return {}
        if action == "captures":
            threading.Timer(0.05, self._open_page_screen, args=("captures",)).start()
            return {}
        if action == "screenshot":
            threading.Timer(0.05, self._take_screenshot).start()
            return {}
        if action == "notices-clear":
            self._clear_notices()
            return {"refresh": True}
        if action == "notice":
            return {}
        if action == "podcast":
            # GameNow's own player only: never a media key, never the Windows volume.
            return self._podcast_menu_action(arg)
        if action == "media":
            if arg not in MEDIA_KEYS:
                return {}
            # Windows sends media keys to whichever app is playing (its media session), even
            # when that app is not in front.
            system.tap(MEDIA_KEYS[arg])
            return {}
        if action == "switch":
            threading.Timer(0.05, self._switch_to, args=(arg,)).start()
            return {}
        if action in ("close", "kill"):
            if not arg:
                # Bare call without a confirmation token (never executes a close/kill).
                threading.Timer(0.05, self._menu_do, args=(action,)).start()
                return {}
            with self._menu_state_lock():
                if not getattr(self, "menu_open", False) or self._is_shutting_down():
                    log.write("menu: close ignored; menu is closed or shutting down")
                    return {}
                gen = getattr(self, "_menu_gen", 0)
                pending = getattr(self, "_menu_pending_close", None)
                if pending is not None and pending[0] == gen:
                    log.write("menu: close ignored; close action already pending")
                    return {"message": "Menu updated. Confirm again to close."}
                tokens = getattr(self, "_menu_close_tokens", None)
                entry = tokens.get(arg) if isinstance(tokens, dict) else None
                if entry is None or entry[0] != action or entry[1].get("gen") != gen:
                    log.write("menu: close ignored; confirmation token missing, mismatched or stale")
                    return {"message": "Menu updated. Confirm again to close."}
                # Atomically consume all close/force-close alternatives and record one pending action.
                tokens.clear()
                snapshot = entry[1]
                self._menu_pending_close = (gen, action, snapshot)
            threading.Timer(0.05, self._menu_do, args=(action, snapshot)).start()
            return {}
        if action in ("dismiss", "home", "hdr", "desktop", "exit", "sleep", "restart", "shutdown",
                      "lock", "osk"):
            # Hiding windows from inside the menu's own call into Python is asking for trouble;
            # answer the page first.
            threading.Timer(0.05, self._menu_do, args=(action,)).start()
            return {}
        return {"message": "Unknown action."}

    def _menu_do(self, action: str, target: dict | None = None) -> None:
        if action == "dismiss":
            self._close_menu()
            return
        if action == "home":
            self._close_menu(refocus=False)
            if self.web_mode:
                self._close_web()
            elif self.hidden:
                # Through the input loop, like Close and Ctrl+Alt+G: this timer thread
                # restoring GameNow raced the loop's own return (the build 39 freeze).
                self.recall.request()
            elif self._steam_ontop_deferred:
                # Route through the input loop (same signal as Ctrl+Alt+G) so the return is
                # serialized with exit detection and automatic returns.
                self.recall.request()
            return
        if action == "hdr":
            self._close_menu()
            system.toggle_hdr()
            return
        if action == "exit":
            # Same lifecycle as Settings > Exit, including auxiliary window cleanup.
            self._run_action("exit")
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
            with self._menu_state_lock():
                gen = getattr(self, "_menu_gen", 0)
                pending = getattr(self, "_menu_pending_close", None)
                if (not getattr(self, "menu_open", False)
                        or self._is_shutting_down()
                        or target is None
                        or pending is None
                        or pending[0] != gen
                        or pending[1] != action
                        or pending[2] is not target
                        or target.get("gen") != gen):
                    log.write("menu: close ignored for closed, stale, shutting-down or unverified menu generation")
                    return
                # Atomically claim the single pending action, mark closed, and retire this generation.
                self._menu_pending_close = None
                self.menu_open = False
                self._retire_menu_generation()
            self._finish_close_menu(refocus=False)
            if self._is_shutting_down():
                return
            threading.Thread(target=self._close_app, args=(action == "kill", target), daemon=True).start()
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

    def _open_page_screen(self, name: str) -> None:
        """Bring GameNow forward (leaving the app running) and open one of its screens."""
        self._close_menu(refocus=False)
        if self.web_mode:
            self._close_web()
        if self.hidden:
            self._restore()
        else:
            system.force_foreground(self._hwnd(LAUNCHER_TITLE))
        self._run_js(f"window.gn && window.gn.openScreen && window.gn.openScreen({json.dumps(name)})")

    def _switch_targets(self) -> list[tuple[int, int, str]]:
        windows = system.top_windows()
        names = {pid: system.process_name(pid) for _, pid, _ in windows}
        current = self._menu_target[0] if self.hidden else 0
        return [w for w in system.switchable(windows, names, self._pids()) if w[0] != current]

    def _switch_items(self, session: PreviewSession | None = None) -> list[dict]:
        try:
            targets = self._switch_targets()
        except Exception as exc:   # noqa: BLE001 (the menu must still open)
            log.write(f"menu: could not list windows: {exc}")
            return []
        items = []
        for hwnd, pid, title in targets:
            item = {"id": "switch", "arg": str(hwnd), "label": title[:60], "icon": "\u25A2"}
            if session is not None:
                started = system.process_started_at(pid)
                if started is not None:
                    session.targets[str(hwnd)] = (hwnd, pid, started)
                    item["previewToken"] = session.token
            items.append(item)
        return items

    def _switch_to(self, arg: str) -> None:
        """Bring another app's window to the front (only one the menu offered)."""
        try:
            hwnd = int(arg)
        except ValueError:
            return
        if hwnd not in {w[0] for w in self._switch_targets()}:
            log.write("menu: switch target is gone")
            return
        self._close_menu(refocus=False)
        if self.web_mode:
            self._close_web()
        if not self.hidden:
            self.active_tile = None
            self._hide()
        log.write(f"menu: switching to hwnd={hwnd}")
        system.force_foreground(hwnd)

    def _close_app(self, force: bool = False, target: dict | tuple | None = None) -> None:
        """Close the confirmed menu target: politely first, then by force (or by force
        straight away for a frozen app). Re-verifies positive identity before every action."""
        if self._is_shutting_down():
            return
        if target is None:
            snapshot = self._resolve_menu_close_target()
            if snapshot is None:
                log.write("menu: close ignored; target identity could not be confirmed")
                return
        elif isinstance(target, dict):
            snapshot = target
        else:
            hwnd, pid, _title, started_at = target
            snapshot = {"kind": "window", "hwnd": hwnd, "pid": pid, "started_at": started_at}

        if snapshot.get("kind") == "web":
            if self.web_mode and self._web is snapshot.get("web"):
                self._close_web()
            else:
                log.write("menu: close ignored; website session already changed")
            return

        hwnd = int(snapshot.get("hwnd") or 0)
        pid = int(snapshot.get("pid") or 0)
        started_at = snapshot.get("started_at")

        def _still_safe_target() -> bool:
            if not hwnd or not pid or pid <= 4 or started_at is None:
                return False
            own = system.own_pids(include_unverified=True)
            if system.is_protected(pid, system.process_name(pid), own):
                return False
            if not system.pid_matches(pid, started_at):
                return False
            if system.IS_WINDOWS and system.window_pid(hwnd) != pid:
                return False
            return True

        if not _still_safe_target():
            log.write(f"menu: close ignored for stale, unverified or protected pid={pid}")
            return
        if force:
            log.write(f"menu: force closing app (pid {pid})")
            # Shutdown may begin during blocking validation or logging: re-check immediately before acting.
            if self._is_shutting_down():
                return
            system.kill_tree(pid, started_at=started_at)
            self._request_return_after_close()
            return
        if self._is_shutting_down():
            return
        system.close_window(hwnd)
        deadline = time.monotonic() + 4

        def _window_still_open() -> bool:
            if not system.pid_matches(pid, started_at):
                return False
            if system.IS_WINDOWS and system.window_pid(hwnd) != pid:
                return False
            return True

        lost = False
        while time.monotonic() < deadline:
            if self._is_shutting_down():
                log.write("menu: close wait cancelled; GameNow is exiting")
                return
            if not _window_still_open():
                lost = True
                break
            time.sleep(0.2)
        if self._is_shutting_down():
            return
        if not lost and time.monotonic() >= deadline and _still_safe_target():
            log.write(f"menu: app (pid {pid}) did not close; ending it")
            if self._is_shutting_down():
                return
            system.kill_tree(pid, started_at=started_at)
        else:
            log.write(f"menu: app window (pid {pid}) closed or target no longer verified")
        self._request_return_after_close()

    def _request_return_after_close(self) -> None:
        """Bring GameNow back after the menu closed an app, from the controller loop only.

        The close runs on its own thread. Restoring from here raced the controller loop,
        which also returns when it sees the app end (the covered VacuumTube case): two
        threads then moved, raised and scripted the same window at once. Recall is the
        loop's own signal (as Home uses), so the return happens once, in order."""
        if self.hidden and not self._is_shutting_down():
            self.recall.request()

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
        if cached and self.hidden and not self.menu_open:
            # A game or app is in front and nothing shows the status: no process scans,
            # performance counters or netsh runs while it plays.
            return cached
        pads = []
        controller = self.controller
        if controller is not None:
            for pad in controller.read_all():
                pads.append({"slot": pad.index + 1, "battery": controller.battery(pad.index)})
        result = {"pads": pads, "network": system.network(), "perf": telemetry.sample()}
        if result["network"] == "wifi":
            result.update(self._wifi())
        self._status = (time.monotonic(), result)
        return result
