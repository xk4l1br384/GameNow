"""The controller loop: navigation, controller modes and recording menu buttons."""
from __future__ import annotations

import json
import time

from .. import gamepads, log, navinput, padmodes, system, win
from .common import (
    INPUT_LOOP_FAST,
    INPUT_LOOP_HIDDEN,
    INPUT_LOOP_MOUSE,
    MENU_BUTTONS,
    WATCH_EVERY,
    WEB_BUTTONS,
    WEB_REPEAT_DELAY,
    WEB_REPEAT_EVERY,
    WEB_SCROLL_DEADZONE,
    WEB_SCROLL_SPEED,
    _stick_direction,
)


class InputMixin:
    """The controller loop: navigation, controller modes and recording menu buttons."""

    def _input_loop(self) -> None:
        controller = gamepads.Controllers.open()   # XInput, plus SDL3 for other pads
        self.controller = controller
        log.write(f"controller: XInput {'found' if controller.xinput.available else 'missing'}, "
                  f"SDL3 {'on' if controller.sdl is not None else 'off'}, "
                  f"Guide button {'readable' if controller.guide else 'not readable'}")
        prev_buttons = 0
        stick_held = False
        stick_next = 0.0
        web_held: str | None = None
        web_next = 0.0
        mapper = None
        mapper_mode = padmodes.OFF
        mapper_prefs = None
        nav = navinput.NavInput(self.settings["menu_buttons"])
        stick_out = navinput.StickSender()   # the analog stick for a page layout (D-85)
        start_hold = navinput.StartHold()    # Orbit: Start tap vs 2 s hold (D-88)
        frame = 0
        start_frame = -2    # the last frame that reached the page-input step below
        presence = navinput.PadPresence()
        next_watch = 0.0
        hold_input = False   # see the Steam time-limit block below (#33)
        map_hold = False     # a mapper created over held buttons stays silent until neutral
        was_hidden = False
        def _sync_mapper() -> None:
            nonlocal mapper, mapper_mode, mapper_prefs, map_hold
            want = (self._pad_mode(self.active_tile)
                    if self._controls_game() and not self.menu_open and not self.web_mode else padmodes.OFF)
            prefs = self.settings["mouse"]
            if want != mapper_mode or (want == padmodes.MOUSE and prefs != mapper_prefs):
                if mapper is not None:
                    released = mapper.release()
                    if not map_hold:   # a muted mapper forwarded no downs, so it owes no ups
                        self._apply_pad_actions(released)
                mapper, mapper_mode = padmodes.mapper_for(want, combo, prefs), want
                mapper_prefs = dict(prefs)
                # Buttons already held when a mapper starts (the B that dismissed the menu, the A
                # that chose Home) are not fresh presses for the app underneath.
                map_hold = want != padmodes.OFF and pad is not None and not navinput.is_neutral(pad)
                if want != padmodes.OFF:
                    log.write(f"controller: {padmodes.MODE_LABELS[want].lower()} mode on")

        def _step_mapper(pad_, dt_, now_) -> None:
            nonlocal map_hold
            actions = mapper.step(pad_, dt_, now_)   # always step: its own state stays in step
            if map_hold:
                if navinput.is_neutral(pad_):
                    map_hold = False
                return
            self._apply_pad_actions(actions)

        last = time.monotonic()
        next_arm = 0.0
        while not self._shutdown.is_set():
            now = time.monotonic()
            dt, last = now - last, now
            frame += 1
            if now >= next_arm:
                # If this loop stops for 30 s, every thread's stack goes to the log (a freeze record).
                next_arm = now + 1.0
                log.arm_hang_dump()
            frame_veto = False   # a foreground rejected this frame blocks page input for the frame
            pad = controller.read()
            if pad is not None and self.settings["swap_ab"]:
                pad = pad._replace(buttons=navinput.swap_ab(pad.buttons))
            buttons = pad.buttons if pad is not None else 0
            pressed = buttons & ~prev_buttons
            combo = self.settings["menu_buttons"]
            menu_combo = (pad is not None and self._capture is None
                          and padmodes.quick_menu_pressed(prev_buttons, buttons, combo))
            prev_buttons = buttons
            change = presence.step(getattr(controller, "connected", 1 if pad is not None else 0), now)
            if change:
                log.write(f"controller: {'all controllers disconnected' if change == 'lost' else 'controller back'}")
                self._run_js(f"window.gn && window.gn.padPresence({json.dumps(change == 'lost')})")
            # Always fed, so button state stays in step while hidden or in the menu.
            nav.combo = combo
            layout_input = bool(getattr(self, "_layout_input", False))
            nav.analog = layout_input
            nav_input = nav.step(pad, now)

            if self.menu_open:
                was_hidden = True
                _sync_mapper()
                if menu_combo:
                    self._close_menu()
                elif pad is not None:
                    name = next((n for n, m in MENU_BUTTONS if pressed & m), None)
                    if name is None:
                        name, stick_held, stick_next = _stick_direction(pad, now, stick_held, stick_next)
                    if name:
                        self._menu_js(f"window.ov && window.ov.onInput({json.dumps(name)})")
                time.sleep(INPUT_LOOP_FAST)
                continue

            if menu_combo:
                was_hidden = True
                _sync_mapper()
                self._open_menu()
                _sync_mapper()
                time.sleep(INPUT_LOOP_FAST)
                continue

            if self.web_mode:
                was_hidden = True
                _sync_mapper()
                # Website on screen: Back (View) or the recall hotkey returns to the launcher;
                # everything else drives the page through the controller layer (pad.js).
                if self.recall.consume():
                    self._close_web()
                if pad is None:
                    web_held = None
                elif pressed & win.BUTTON["back"]:
                    self._close_web()
                else:
                    for button, command in WEB_BUTTONS:
                        if pressed & win.BUTTON[button]:
                            self._web_command(command)
                            if command in ("up", "down", "left", "right"):
                                web_held, web_next = command, now + WEB_REPEAT_DELAY
                    # Held D-pad repeats.
                    if web_held and pad.buttons & win.BUTTON[web_held]:
                        if now >= web_next:
                            self._web_command(web_held)
                            web_next = now + WEB_REPEAT_EVERY
                    else:
                        web_held = None
                    # Left stick scrolls.
                    if abs(pad.ly) > WEB_SCROLL_DEADZONE:
                        strength = (abs(pad.ly) - WEB_SCROLL_DEADZONE) / (1 - WEB_SCROLL_DEADZONE)
                        up = pad.ly > 0  # stick up scrolls the page up (negative y)
                        self._web_command("scroll", round(strength * WEB_SCROLL_SPEED * (-1 if up else 1)))
                time.sleep(INPUT_LOOP_FAST)
                continue

            if self.hidden:
                was_hidden = True
                if self.recall.consume():
                    self._restore()
                elif now >= next_watch:
                    next_watch = now + WATCH_EVERY
                    if self._cover is not None:
                        self._cover_step(now)   # Steam game with GameNow left behind it
                    elif self.watch is not None and self.watch.poll():
                        self._restore()
                _sync_mapper()
                if self.hidden and mapper is not None and pad is not None:
                    _step_mapper(pad, dt, now)
                time.sleep(INPUT_LOOP_MOUSE if (self.hidden and mapper is not None) else INPUT_LOOP_HIDDEN)
                continue

            if self._steam_ontop_deferred:
                # A Steam time limit left GameNow lowered (#33). Recall brings it forward.
                recall = self.recall.consume()
                stepped = False
                if recall or now >= next_watch:
                    next_watch = now + WATCH_EVERY
                    self._steam_ontop_step(now, recall)
                    stepped = True
                if self.hidden:
                    was_hidden = True
                    _sync_mapper()
                    time.sleep(INPUT_LOOP_FAST)
                    continue
                if self._steam_ontop_deferred:
                    # Refresh coverage every tick so a foreground change between watch polls
                    # cannot leak controller input to GameNow; the same observation feeds
                    # post-exit blank settling (any prompt or unreadable sample resets it).
                    # A foreground the watch step just rejected stays rejected for this whole
                    # frame, even if the per-frame read happens to see GameNow again.
                    # The page veto is kept apart from `_steam_covered`, which must follow the
                    # CURRENT foreground (it decides whether the mapper may drive the app).
                    frame_veto = stepped and self._steam_covered
                    self._steam_covered = not self._deferred_observe()

            _sync_mapper()

            if getattr(self, "_activating", False):
                was_hidden = True
                time.sleep(INPUT_LOOP_FAST)
                continue

            if self.launching is not None:
                was_hidden = True
                if pressed & (win.BUTTON["b"] | win.BUTTON["back"]):
                    self._launch_step(now, cancel=True)
                elif now >= next_watch:
                    next_watch = now + WATCH_EVERY
                    self._launch_step(now, cancel=False)
                time.sleep(INPUT_LOOP_FAST)
                continue

            if was_hidden:
                # Consume the first launcher transition sample completely (including release
                # taps such as View/LB/RB held in hidden, website, menu, splash or prep states)
                # and stay blocked until all controls are neutral.
                was_hidden = False
                hold_input = (not navinput.is_neutral(pad)) or (self._steam_ontop_deferred and self._steam_covered)
                if self._controls_game() and mapper is not None and pad is not None:
                    _step_mapper(pad, dt, now)
                time.sleep(INPUT_LOOP_MOUSE if (self._controls_game() and mapper is not None) else INPUT_LOOP_FAST)
                continue

            if (self._steam_ontop_deferred and self._steam_covered) or hold_input or frame_veto:
                # Until GameNow is positively in front, controller input belongs to the window
                # in front. Afterwards, nothing reaches the page until every control is neutral,
                # so the press or release that dismissed a prompt can't also act in GameNow.
                hold_input = ((not navinput.is_neutral(pad)) or frame_veto
                              or (self._steam_ontop_deferred and self._steam_covered))
                if self._controls_game() and mapper is not None and pad is not None:
                    # A game outside Steam GameNow could not confirm keeps its controller mode (#42).
                    _step_mapper(pad, dt, now)
                time.sleep(INPUT_LOOP_MOUSE if (self._controls_game() and mapper is not None) else INPUT_LOOP_FAST)
                continue
            self.recall.consume()  # discard presses while already visible
            if self._capture is not None:
                self._capture_step(buttons, now)
                time.sleep(INPUT_LOOP_FAST)
                continue
            # Start for a page layout (Orbit, D-88): the page gets "start" when a tap is let go
            # (it opens the Control Centre, or closes the dial) and "start-hold" after 2 s held
            # (the dial). A press that began while this step was skipped never counts.
            start_held = pad is not None and bool(pad.buttons & win.BUTTON["start"])
            if layout_input:
                if start_frame != frame - 1:
                    start_hold.cancel(start_held)
                start_input = start_hold.step(start_held, now)
            else:
                start_hold.cancel(start_held)
                start_input = None
            start_frame = frame
            if nav_input == "start" and not layout_input:
                self._open_menu()            # quick settings over GameNow itself
            elif nav_input and nav_input != "start":
                self._emit(nav_input)
            if start_input:
                self._emit(start_input)
            if layout_input:
                vec = navinput.analog_stick(pad.lx, pad.ly) if pad is not None else (0.0, 0.0)
                send = stick_out.step(vec, now)
                if send is not None:
                    self._run_js(f"window.gn && window.gn.stick && window.gn.stick({send[0]}, {send[1]})")
            elif stick_out.last != (0.0, 0.0):
                stick_out.reset()
            time.sleep(INPUT_LOOP_FAST)
        log.disarm_hang_dump()   # shutting down: a slow exit is not a freeze
        if mapper is not None:
            released = mapper.release()
            if not map_hold:
                self._apply_pad_actions(released)

    def _capture_step(self, buttons: int, now: float) -> None:
        """Recording new quick menu buttons: wait for every button to be let go (the A press
        that opened this), then take everything held together until all are released again."""
        cap = self._capture
        if cap is None:
            return
        if now > cap["until"]:
            self._capture = None
            self._run_js("window.gn && window.gn.captured({done: true, ok: false, "
                         "message: 'Nothing was pressed, so the quick menu buttons did not change.'})")
            return
        if not cap["armed"]:
            cap["armed"] = buttons == 0
            return
        if buttons:
            cap["union"] |= buttons
            self._run_js(f"window.gn && window.gn.captured({json.dumps({'live': padmodes.combo_label(cap['union'])})})")
            return
        combo, cap["union"] = cap["union"], 0
        if not combo:
            return
        if combo == win.BUTTON["b"]:
            self._capture = None
            self._run_js("window.gn && window.gn.captured({done: true, ok: false, cancelled: true})")
            return
        problem = padmodes.check_combo(combo)
        if problem:
            self._run_js(f"window.gn && window.gn.captured({json.dumps({'ok': False, 'message': problem})})")
            return
        self._capture = None
        self.settings["menu_buttons"] = combo
        self._save()
        label = padmodes.combo_label(combo)
        log.write(f"quick menu buttons set to {label}")
        self._run_js(f"window.gn && window.gn.captured({json.dumps({'done': True, 'ok': True, 'label': label})})")

    def _apply_pad_actions(self, actions: list[tuple]) -> None:
        for action in actions:
            try:
                kind = action[0]
                if kind == "move":
                    system.mouse_move(action[1], action[2])
                elif kind == "wheel":
                    system.mouse_wheel(action[1])
                elif kind == "hwheel":
                    system.mouse_wheel(action[1], horizontal=True)
                elif kind == "button":
                    system.mouse_button(action[1], action[2])
                elif kind == "tap":
                    system.tap(action[1])
                elif kind == "key":
                    system.key(action[1], action[2])
                elif kind == "osk":
                    log.write(f"controller: on-screen keyboard {system.toggle_osk()}")
            except Exception as exc:
                log.write(f"controller: could not send {action}: {exc}")
