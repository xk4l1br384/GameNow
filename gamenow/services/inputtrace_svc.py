"""Opt-in foreground-only input diagnostic service mixin (Steam Controller / Puck tracing)."""
from __future__ import annotations

import json
import time

from .. import inputtrace, log, safeio
from ..build_info import BUILD_ID

_STOP_REASONS = frozenset({"manual_stop", "blur", "visibility_hidden", "pagehide", "beforeunload"})


class InputTraceMixin:
    """Manages an opt-in, manually armed, bounded input trace session."""

    def _inputtrace_init(self) -> None:
        self._trace = inputtrace.TraceRecorder(enabled_flag=inputtrace.enabled())
        self._trace_poll_seq = 0

    def _inputtrace_state(self) -> dict | None:
        if not self._trace.enabled:
            return None
        return self._trace.status(time.monotonic())

    def _inputtrace_card(self) -> dict | None:
        if not self._trace.enabled:
            return None
        active = self._trace.active
        return {
            "id": "action:inputtrace-toggle",
            "kind": "action",
            "name": "Input diagnostic trace",
            "subtitle": "Recording (select to stop)" if active else "Off (arms for 60 s)",
            "kicker": "Diagnostic",
            "glyph": "TR",
            "description": "Opt-in controller, keyboard and pointer trace (foreground only, "
                           "no typed text or device serials). Saves to input-trace.jsonl.",
            "color": "#00acc1",
        }

    def _inputtrace_action(self, action: str) -> dict:
        if not self._trace.enabled:
            return {"refresh": False}
        if action == "inputtrace-toggle":
            if self._trace.active:
                count = self._inputtrace_flush("manual_stop")
                return {"message": f"Input trace saved ({count} events).", "refresh": True}
            return self._inputtrace_arm()
        if action == "inputtrace-arm":
            return self._inputtrace_arm()
        if action == "inputtrace-stop" or action.startswith("inputtrace-stop:"):
            raw_reason = action.split(":", 1)[1] if ":" in action else "manual_stop"
            reason = raw_reason if raw_reason in _STOP_REASONS else "manual_stop"
            count = self._inputtrace_flush(reason)
            if reason == "manual_stop" and count:
                return {"message": f"Input trace saved ({count} events).", "refresh": True}
            return {"refresh": True}
        if action.startswith("inputtrace-web:"):
            if not self._trace.active:
                return {"refresh": False}
            raw_json = action[len("inputtrace-web:"):]
            if len(raw_json.encode("utf-8", errors="ignore")) > inputtrace.MAX_PAYLOAD_BYTES:
                return {"refresh": False}
            try:
                parsed = json.loads(raw_json)
            except ValueError:
                return {"refresh": False}
            _, full = self._trace.record_web_event(time.monotonic(), parsed)
            if full:
                self._inputtrace_flush("buffer_full")
            return {"refresh": False}
        return {"refresh": False}

    def _inputtrace_arm(self) -> dict:
        if self.hidden or self.web_mode or self.menu_open or (self.window is not None and not self._gamenow_in_front()):
            return {"message": "Input trace can only be armed while GameNow is in front.", "refresh": False}
        controller = getattr(self, "controller", None)
        xinput_ok = bool(controller and getattr(controller, "xinput", None) and controller.xinput.available)
        sdl_ok = bool(controller and getattr(controller, "sdl", None) is not None)
        self._trace_poll_seq = 0
        payload = self._trace.arm(
            time.monotonic(),
            time.time(),
            build_id=BUILD_ID,
            xinput_available=xinput_ok,
            sdl_available=sdl_ok,
        )
        if payload is None:
            return {"refresh": False}
        log.write(f"inputtrace: armed ({payload['sessionId']}, max {int(inputtrace.MAX_DURATION)}s, foreground only)")
        self._run_js(f"window.gn && window.gn.inputTrace && window.gn.inputTrace({json.dumps(payload)})")
        return {"message": f"Input trace armed for {int(inputtrace.MAX_DURATION)} s (foreground only).", "refresh": True}

    def _inputtrace_on_sdl(self, event: str, slot: int, pad_type: int) -> None:
        if self._trace.record_sdl_event(time.monotonic(), event, slot, pad_type):
            self._inputtrace_flush("buffer_full")

    def _inputtrace_on_poll(self, now: float, xinput_samples, sdl_samples, merged, nav_cmd: str | None) -> None:
        if not self._trace.active:
            return
        in_fg = not self.hidden and not self.web_mode and not self.menu_open and self._gamenow_in_front()
        expire = self._trace.check_limits(now, in_fg)
        if expire is not None:
            self._inputtrace_flush(expire)
            return
        self._trace_poll_seq += 1
        if self._trace.record_poll(now, self._trace_poll_seq, xinput_samples, sdl_samples, merged, nav_cmd):
            self._inputtrace_flush("buffer_full")

    def _inputtrace_flush(self, reason: str) -> int:
        events = self._trace.stop(time.monotonic(), reason)
        if not events:
            return 0
        dest = self.data_dir / inputtrace.OUTPUT_NAME
        try:
            safeio.write_text(dest, inputtrace.format_jsonl(events))
            log.write(f"inputtrace: saved {len(events)} events ({reason}) to {inputtrace.OUTPUT_NAME}")
        except OSError as exc:
            log.write(f"inputtrace: could not save {inputtrace.OUTPUT_NAME}: {type(exc).__name__}")
        if not self._shutdown.is_set():
            note = {"active": False, "reason": reason, "count": len(events)}
            self._run_js(f"window.gn && window.gn.inputTrace && window.gn.inputTrace({json.dumps(note)})")
            if reason in ("timeout", "buffer_full", "foreground_lost"):
                self._toast(f"Input trace saved ({len(events)} events, {reason.replace('_', ' ')}).")
        return len(events)
