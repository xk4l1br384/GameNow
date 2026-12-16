"""Opt-in foreground-only input diagnostic service mixin (Steam Controller / Puck tracing)."""
from __future__ import annotations

import json
import time

from .. import inputtrace, log, safeio
from ..build_info import BUILD_ID

_STOP_REASONS = frozenset({"manual_stop", "blur", "visibility_hidden", "pagehide", "beforeunload", "editable_ui"})


class InputTraceMixin:
    """Manages an opt-in, manually armed, bounded input trace session."""

    def _inputtrace_init(self) -> None:
        self._trace = inputtrace.TraceRecorder(enabled_flag=inputtrace.enabled())
        self._trace_poll_seq = 0
        self._trace_last_file = ""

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
                           "no typed text or device serials). Saves a unique input-trace-*.jsonl file per capture.",
            "color": "#00acc1",
        }

    def _inputtrace_in_foreground(self) -> bool:
        """True only while GameNow itself is visible, active, and not in a menu/website/game."""
        if self.hidden or self.web_mode or self.menu_open:
            return False
        return self._gamenow_in_front()

    def _inputtrace_check_boundary(self, now: float) -> bool:
        """Enforce foreground and duration limits on every writer. Flushes cleanly on expiry."""
        if not self._trace.active:
            return False
        expire = self._trace.check_limits(now, self._inputtrace_in_foreground())
        if expire is not None:
            self._inputtrace_flush(expire)
            return False
        return self._trace.active

    def _inputtrace_action(self, action: str) -> dict:
        if not self._trace.enabled:
            return {"refresh": False}
        if action == "inputtrace-toggle":
            if self._trace.active:
                saved, count, filename = self._inputtrace_flush("manual_stop")
                if not count:
                    return {"refresh": True}
                msg = (f"Input trace saved to {filename} ({count} events)." if saved
                       else f"Input trace could not be saved ({filename}).")
                return {"message": msg, "refresh": True}
            return self._inputtrace_arm()
        if action == "inputtrace-arm":
            return self._inputtrace_arm()
        if action == "inputtrace-stop" or action.startswith("inputtrace-stop:"):
            rest = action.split(":", 1)[1] if ":" in action else ""
            raw_reason, sep, raw_session = rest.partition(":")
            reason = raw_reason if raw_reason in _STOP_REASONS else "manual_stop"
            session_id = raw_session if sep else None
            saved, count, filename = self._inputtrace_flush(reason, session_id=session_id)
            if count:
                if not saved:
                    return {"message": f"Input trace could not be saved ({filename}).", "refresh": True}
                if reason in ("manual_stop", "editable_ui"):
                    suffix = ", paused for text input" if reason == "editable_ui" else ""
                    return {"message": f"Input trace saved to {filename} ({count} events{suffix}).", "refresh": True}
            return {"refresh": session_id is None}
        if action.startswith("inputtrace-web:"):
            now = time.monotonic()
            if not self._inputtrace_check_boundary(now):
                return {"refresh": False}
            raw_json = action[len("inputtrace-web:"):]
            if len(raw_json.encode("utf-8", errors="ignore")) > inputtrace.MAX_PAYLOAD_BYTES:
                return {"refresh": False}
            try:
                parsed = json.loads(raw_json)
            except ValueError:
                return {"refresh": False}
            _, full = self._trace.record_web_event(now, parsed)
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
        now = time.monotonic()
        allow_record = self._inputtrace_check_boundary(now) if self._trace.active else False
        if self._trace.record_sdl_event(now, event, slot, pad_type, allow_record=allow_record):
            self._inputtrace_flush("buffer_full")

    def _inputtrace_on_poll(self, now: float, xinput_samples, sdl_samples, merged, nav_cmd: str | None) -> None:
        if not self._inputtrace_check_boundary(now):
            return
        self._trace_poll_seq += 1
        if self._trace.record_poll(now, self._trace_poll_seq, xinput_samples, sdl_samples, merged, nav_cmd):
            self._inputtrace_flush("buffer_full")

    def _inputtrace_flush(self, reason: str, *, session_id: str | None = None) -> tuple[bool, int, str]:
        events = self._trace.stop(time.monotonic(), reason, session_id=session_id)
        if not events:
            return False, 0, ""
        head = events[0]
        filename = inputtrace.output_filename(
            str(head.get("session_id", "")),
            int(head.get("armed_epoch_ms", 0) or 0),
        )
        dest = self.data_dir / filename
        saved = False
        try:
            safeio.write_text(dest, inputtrace.format_jsonl(events))
            saved = True
            self._trace_last_file = filename
            log.write(f"inputtrace: saved {len(events)} events ({reason}) to {filename}")
        except OSError as exc:
            log.write(f"inputtrace: could not save {filename}: {type(exc).__name__}")
        if not self._shutdown.is_set():
            note = {"active": False, "reason": reason, "count": len(events), "saved": saved, "file": filename}
            self._run_js(f"window.gn && window.gn.inputTrace && window.gn.inputTrace({json.dumps(note)})")
            if reason in ("timeout", "buffer_full", "foreground_lost"):
                if saved:
                    self._toast(f"Input trace saved to {filename} ({len(events)} events, {reason.replace('_', ' ')}).")
                else:
                    self._toast(f"Input trace could not be saved ({filename}).")
        return saved, len(events), filename
