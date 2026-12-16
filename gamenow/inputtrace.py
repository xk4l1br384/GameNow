"""Opt-in input diagnostic tracer for controller/keyboard/pointer navigation attribution.

Pure logic (no Windows calls), so it is unit-tested anywhere. Inactive by default: enabled
only when GAMENOW_INPUT_TRACE is set or --input-trace is passed, and must still be armed
manually for a short foreground-only capture window.

Guardrails:
- Never captures typed text, account details, raw device names/serials, screen coordinates,
  item titles, or URLs.
- Strict allowlists for every web event field and enum value.
- Bounded in both duration (MAX_DURATION) and event count (MAX_EVENTS), expiring on timeout
  or foreground loss.
"""
from __future__ import annotations

import datetime
import json
import math
import os
import secrets
import sys
import threading
from typing import Iterable

from . import navinput, win

ENV_VAR = "GAMENOW_INPUT_TRACE"
CLI_FLAG = "--input-trace"
OUTPUT_PREFIX = "input-trace-"
OUTPUT_GLOB = "input-trace-*.jsonl"


def output_filename(session_id: str, armed_epoch_ms: int) -> str:
    """Unique, chronologically sortable JSONL filename for one capture session."""
    safe_id = session_id if _is_hex_id(session_id) else secrets.token_hex(4)
    try:
        dt = datetime.datetime.fromtimestamp(max(0, int(armed_epoch_ms)) / 1000.0, tz=datetime.timezone.utc)
        stamp = dt.strftime("%Y%m%d-%H%M%S")
    except (OSError, OverflowError, ValueError):
        stamp = "00000000-000000"
    return f"{OUTPUT_PREFIX}{stamp}-{safe_id}.jsonl"

MAX_DURATION = 60.0       # seconds before an armed capture expires automatically
MAX_EVENTS = 500          # hard cap on buffered events per capture session
MAX_PAYLOAD_BYTES = 2048  # max JSON payload size accepted for a single web event

NAV_BUTTON_NAMES = (
    "up", "down", "left", "right",
    "a", "b", "x", "y",
    "lb", "rb", "back", "start", "guide",
)
NAV_CMDS = frozenset({
    "up", "down", "left", "right",
    "a", "b", "x", "y",
    "lb", "rb", "lt", "rt", "start", "view",
})
SECTIONS = frozenset({"home", "games", "media", "utilities", "settings", "apps", "recent"})
ZONES = frozenset({"rail", "row", "tools", "modal"})
WEB_KEY_ALLOWLIST = frozenset({
    "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
    "Tab", "Backspace", "Escape", "Enter", "Home",
    "PageUp", "PageDown", "ContextMenu",
    "BrowserBack", "BrowserForward", "GoBack", "GoForward",
})
POINTER_EVENTS = frozenset({"click", "auxclick", "mousedown_aux"})
POINTER_TARGETS = frozenset({
    "rail:home", "rail:games", "rail:media", "rail:utilities", "rail:settings",
    "hero:play", "hero:alt", "tools", "card", "settings_row", "modal", "other",
})
LIFECYCLE_EVENTS = frozenset({
    "page_load", "blur", "visibility_hidden", "popstate", "beforeunload", "pagehide",
})
SDL_LIFECYCLE_EVENTS = frozenset({"sdl_open", "sdl_first_sample", "sdl_close"})

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def enabled(env: dict[str, str] | None = None, argv: Iterable[str] | None = None) -> bool:
    """True only when explicitly opted in via GAMENOW_INPUT_TRACE or --input-trace."""
    args = sys.argv if argv is None else list(argv)
    if CLI_FLAG in args:
        return True
    mapping = os.environ if env is None else env
    raw = str(mapping.get(ENV_VAR, "")).strip().lower()
    return raw in _TRUTHY


def nav_buttons(mask: int) -> list[str]:
    """Sorted allowlisted navigation button names asserted in an XInput bitmask."""
    return [name for name in NAV_BUTTON_NAMES if mask & win.BUTTON[name]]


def stick_dir(lx: float, ly: float, threshold: float = navinput.STICK_THRESHOLD) -> str | None:
    """Thresholded left-stick cardinal direction (matches NavInput._stick_step)."""
    if max(abs(lx), abs(ly)) < threshold:
        return None
    if abs(lx) >= abs(ly):
        return "right" if lx > 0 else "left"
    return "up" if ly > 0 else "down"


def source_summary(pad: win.Pad | None) -> tuple[tuple[str, ...], str | None, bool, bool]:
    """Change-detection signature for a pad: nav buttons, thresholded stick, thresholded triggers."""
    if pad is None:
        return (), None, False, False
    return (
        tuple(nav_buttons(pad.buttons)),
        stick_dir(pad.lx, pad.ly),
        pad.lt >= navinput.TRIGGER_ON,
        pad.rt >= navinput.TRIGGER_ON,
    )


def _is_hex_id(value: object) -> bool:
    return (isinstance(value, str) and len(value) == 8
            and all(ch in "0123456789abcdef" for ch in value))


def _bounded_float(value: object, lo: float = -3_600_000.0, hi: float = 3_600_000.0) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    if not math.isfinite(val) or val < lo or val > hi:
        return None
    return round(val, 1)


def _bounded_int(value: object, lo: int, hi: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if lo <= value <= hi else None


def _opt_enum(value: object, allowed: frozenset[str]) -> str | None:
    if value is None:
        return None
    return value if isinstance(value, str) and value in allowed else None


def _opt_int(value: object, lo: int = -1, hi: int = 100_000) -> int | None:
    if value is None:
        return None
    return _bounded_int(value, lo, hi)


def sanitize_web_event(raw: object) -> dict | None:
    """Validate and copy only strictly allowlisted fields of a frontend trace event.

    Rejects typed characters, free-form text, screen coordinates, URLs, titles, and unknown
    keys or enum values.
    """
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    page_id = raw.get("page_id")
    session_id = raw.get("session_id")
    if not _is_hex_id(page_id) or not _is_hex_id(session_id):
        return None

    if kind == "clock_align":
        page_perf = _bounded_float(raw.get("page_perf_ms"), 0.0, 86_400_000.0)
        page_epoch = _bounded_int(raw.get("page_epoch_ms"), 0, 9_999_999_999_999)
        armed_epoch = _bounded_int(raw.get("armed_epoch_ms"), 0, 9_999_999_999_999)
        offset = _bounded_float(raw.get("offset_ms"))
        section = _opt_enum(raw.get("section"), SECTIONS)
        if page_perf is None or page_epoch is None or armed_epoch is None or offset is None or section is None:
            return None
        return {
            "kind": "clock_align",
            "session_id": session_id,
            "page_id": page_id,
            "page_perf_ms": page_perf,
            "page_epoch_ms": page_epoch,
            "armed_epoch_ms": armed_epoch,
            "offset_ms": offset,
            "section": section,
        }

    t_ms = _bounded_float(raw.get("t_ms"))
    perf_ms = _bounded_float(raw.get("perf_ms"), 0.0, 86_400_000.0)
    if t_ms is None or perf_ms is None:
        return None

    if kind == "web_key":
        key = _opt_enum(raw.get("key"), WEB_KEY_ALLOWLIST)
        if key is None:
            return None
        flags = {}
        for flag in ("shift", "ctrl", "alt", "repeat", "nav_changed"):
            val = raw.get(flag)
            if not isinstance(val, bool):
                return None
            flags[flag] = val
        nav_cmd = raw.get("nav_cmd")
        if nav_cmd is not None and nav_cmd not in NAV_CMDS:
            return None
        sec_before = _opt_enum(raw.get("section_before"), SECTIONS)
        sec_after = _opt_enum(raw.get("section_after"), SECTIONS)
        zone_before = _opt_enum(raw.get("zone_before"), ZONES)
        zone_after = _opt_enum(raw.get("zone_after"), ZONES)
        if not (sec_before and sec_after and zone_before and zone_after):
            return None
        idx_before = _opt_int(raw.get("index_before"))
        idx_after = _opt_int(raw.get("index_after"))
        if (raw.get("index_before") is not None and idx_before is None) or (
                raw.get("index_after") is not None and idx_after is None):
            return None
        return {
            "kind": "web_key",
            "session_id": session_id,
            "page_id": page_id,
            "t_ms": t_ms,
            "perf_ms": perf_ms,
            "key": key,
            **flags,
            "nav_cmd": nav_cmd,
            "section_before": sec_before,
            "section_after": sec_after,
            "zone_before": zone_before,
            "zone_after": zone_after,
            "index_before": idx_before,
            "index_after": idx_after,
        }

    if kind == "web_pointer":
        event = _opt_enum(raw.get("event"), POINTER_EVENTS)
        button = _bounded_int(raw.get("button"), 0, 4)
        target = _opt_enum(raw.get("target"), POINTER_TARGETS)
        nav_changed = raw.get("nav_changed")
        sec_before = _opt_enum(raw.get("section_before"), SECTIONS)
        sec_after = _opt_enum(raw.get("section_after"), SECTIONS)
        zone_before = _opt_enum(raw.get("zone_before"), ZONES)
        zone_after = _opt_enum(raw.get("zone_after"), ZONES)
        if (event is None or button is None or target is None or not isinstance(nav_changed, bool)
                or not (sec_before and sec_after and zone_before and zone_after)):
            return None
        return {
            "kind": "web_pointer",
            "session_id": session_id,
            "page_id": page_id,
            "t_ms": t_ms,
            "perf_ms": perf_ms,
            "event": event,
            "button": button,
            "target": target,
            "section_before": sec_before,
            "section_after": sec_after,
            "zone_before": zone_before,
            "zone_after": zone_after,
            "nav_changed": nav_changed,
        }

    if kind == "web_pad":
        cmd = _opt_enum(raw.get("cmd"), NAV_CMDS)
        nav_changed = raw.get("nav_changed")
        sec_before = _opt_enum(raw.get("section_before"), SECTIONS)
        sec_after = _opt_enum(raw.get("section_after"), SECTIONS)
        zone_before = _opt_enum(raw.get("zone_before"), ZONES)
        zone_after = _opt_enum(raw.get("zone_after"), ZONES)
        if (cmd is None or not isinstance(nav_changed, bool)
                or not (sec_before and sec_after and zone_before and zone_after)):
            return None
        idx_before = _opt_int(raw.get("index_before"))
        idx_after = _opt_int(raw.get("index_after"))
        sh_before = _opt_int(raw.get("shelf_before"))
        sh_after = _opt_int(raw.get("shelf_after"))
        if any(raw.get(k) is not None and v is None for k, v in (
                ("index_before", idx_before), ("index_after", idx_after),
                ("shelf_before", sh_before), ("shelf_after", sh_after))):
            return None
        return {
            "kind": "web_pad",
            "session_id": session_id,
            "page_id": page_id,
            "t_ms": t_ms,
            "perf_ms": perf_ms,
            "cmd": cmd,
            "section_before": sec_before,
            "section_after": sec_after,
            "zone_before": zone_before,
            "zone_after": zone_after,
            "index_before": idx_before,
            "index_after": idx_after,
            "shelf_before": sh_before,
            "shelf_after": sh_after,
            "nav_changed": nav_changed,
        }

    if kind == "web_lifecycle":
        event = _opt_enum(raw.get("event"), LIFECYCLE_EVENTS)
        section = _opt_enum(raw.get("section"), SECTIONS)
        if event is None or section is None:
            return None
        return {
            "kind": "web_lifecycle",
            "session_id": session_id,
            "page_id": page_id,
            "t_ms": t_ms,
            "perf_ms": perf_ms,
            "event": event,
            "section": section,
        }

    return None


def format_jsonl(events: list[dict]) -> str:
    """Serialize trace events as compact JSON Lines."""
    if not events:
        return ""
    return "\n".join(json.dumps(ev, separators=(",", ":")) for ev in events) + "\n"


class TraceRecorder:
    """Thread-safe bounded diagnostic recorder for one GameNow session.

    Must be explicitly enabled (opt-in) AND manually armed. Automatically bounds duration
    and event count, and stops on foreground loss.
    """

    def __init__(self, enabled_flag: bool = False, max_duration: float = MAX_DURATION,
                 max_events: int = MAX_EVENTS) -> None:
        self._enabled = bool(enabled_flag)
        self._max_duration = float(max_duration)
        self._max_events = int(max_events)
        self._lock = threading.Lock()
        self._active = False
        self._session_id = ""
        self._t0_mono = 0.0
        self._armed_epoch_ms = 0
        self._events: list[dict] = []
        self._truncated = False
        self._last_topology: tuple | None = None
        self._last_source_state: dict[str, tuple] = {}
        self._last_merged_state: tuple | None = None
        self._sdl_open_types: dict[int, int] = {}
        self._sdl_sampled_slots: set[int] = set()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def active(self) -> bool:
        return self._active

    @property
    def session_id(self) -> str:
        return self._session_id

    def status(self, now_mono: float) -> dict:
        with self._lock:
            remaining = max(0.0, self._max_duration - (now_mono - self._t0_mono)) if self._active else 0.0
            return {
                "enabled": self._enabled,
                "active": self._active,
                "sessionId": self._session_id,
                "armedEpochMs": self._armed_epoch_ms,
                "maxDurationMs": int(self._max_duration * 1000),
                "eventCount": len(self._events),
                "remainingMs": int(remaining * 1000),
            }

    def arm(self, now_mono: float, now_wall: float, build_id: str = "",
            xinput_available: bool = False, sdl_available: bool = False) -> dict | None:
        """Arm a fresh bounded foreground-only capture. Returns page arming payload or None."""
        if not self._enabled:
            return None
        with self._lock:
            self._session_id = secrets.token_hex(4)
            self._t0_mono = now_mono
            self._armed_epoch_ms = int(now_wall * 1000)
            self._events = []
            self._truncated = False
            self._last_topology = None
            self._last_source_state = {}
            self._last_merged_state = None
            self._active = True
            self._events.append({
                "kind": "trace_start",
                "session_id": self._session_id,
                "t_ms": 0.0,
                "armed_epoch_ms": self._armed_epoch_ms,
                "build": str(build_id)[:12],
                "max_duration_s": self._max_duration,
                "max_events": self._max_events,
                "xinput_available": bool(xinput_available),
                "sdl_available": bool(sdl_available),
                "sdl_already_open": [
                    {"slot": s, "type": t, "sampled": s in self._sdl_sampled_slots}
                    for s, t in sorted(self._sdl_open_types.items())
                ],
            })
            return {
                "active": True,
                "sessionId": self._session_id,
                "armedEpochMs": self._armed_epoch_ms,
                "maxDurationMs": int(self._max_duration * 1000),
            }

    def check_limits(self, now_mono: float, in_foreground: bool) -> str | None:
        """Return a stop reason if an armed capture must expire now, else None."""
        with self._lock:
            if not self._active:
                return None
            if not in_foreground:
                return "foreground_lost"
            if now_mono - self._t0_mono >= self._max_duration:
                return "timeout"
            return None

    def _append_locked(self, event: dict) -> bool:
        """Append one event under lock. Returns True when buffer reaches MAX_EVENTS."""
        if len(self._events) >= self._max_events:
            self._truncated = True
            return True
        self._events.append(event)
        if len(self._events) >= self._max_events:
            self._truncated = True
            return True
        return False

    def record_sdl_event(self, now_mono: float, event: str, slot: int, pad_type: int,
                         *, allow_record: bool = True) -> bool:
        """Record an SDL open / first_sample / close event from the existing poller.

        Updates open-slot state even before arming so `trace_start` knows whether SDL already
        opened the controller before capture began. Returns True if buffer hit cap while armed.
        """
        if event not in SDL_LIFECYCLE_EVENTS:
            return False
        with self._lock:
            if event == "sdl_open":
                self._sdl_open_types[slot] = pad_type
            elif event == "sdl_first_sample":
                self._sdl_open_types[slot] = pad_type
                self._sdl_sampled_slots.add(slot)
            elif event == "sdl_close":
                self._sdl_open_types.pop(slot, None)
                self._sdl_sampled_slots.discard(slot)
            if not allow_record or not self._active:
                return False
            return self._append_locked({
                "kind": event,
                "session_id": self._session_id,
                "t_ms": round((now_mono - self._t0_mono) * 1000, 1),
                "slot": int(slot),
                "sdl_type": int(pad_type),
            })

    def record_poll(
        self,
        now_mono: float,
        poll_seq: int,
        xinput_samples: list[tuple[int, win.Pad]],
        sdl_samples: list[tuple[int, int, win.Pad]],
        merged: win.Pad | None,
        nav_cmd: str | None,
    ) -> bool:
        """Record pre-merge source changes and emitted nav commands. Returns True if buffer full."""
        with self._lock:
            if not self._active:
                return False
            t_ms = round((now_mono - self._t0_mono) * 1000, 1)
            full = False

            topology = (
                tuple(sorted(slot for slot, _ in xinput_samples)),
                tuple(sorted((slot, ptype) for slot, ptype, _ in sdl_samples)),
            )
            if topology != self._last_topology:
                self._last_topology = topology
                full = self._append_locked({
                    "kind": "sources",
                    "session_id": self._session_id,
                    "t_ms": t_ms,
                    "poll_seq": poll_seq,
                    "xinput_slots": list(topology[0]),
                    "sdl_sources": [{"slot": s, "type": pt} for s, pt in topology[1]],
                }) or full

            seen_sources: set[str] = set()
            for slot, pad in xinput_samples:
                src = f"xinput:{slot}"
                seen_sources.add(src)
                sig = source_summary(pad)
                if sig != self._last_source_state.get(src):
                    self._last_source_state[src] = sig
                    full = self._append_locked({
                        "kind": "raw_sample",
                        "session_id": self._session_id,
                        "t_ms": t_ms,
                        "poll_seq": poll_seq,
                        "source": src,
                        "buttons": list(sig[0]),
                        "stick_dir": sig[1],
                        "lt": sig[2],
                        "rt": sig[3],
                    }) or full

            for slot, ptype, pad in sdl_samples:
                src = f"sdl:{slot}:t{ptype}"
                seen_sources.add(src)
                sig = source_summary(pad)
                if sig != self._last_source_state.get(src):
                    self._last_source_state[src] = sig
                    full = self._append_locked({
                        "kind": "raw_sample",
                        "session_id": self._session_id,
                        "t_ms": t_ms,
                        "poll_seq": poll_seq,
                        "source": src,
                        "buttons": list(sig[0]),
                        "stick_dir": sig[1],
                        "lt": sig[2],
                        "rt": sig[3],
                    }) or full

            for old in list(self._last_source_state):
                if old not in seen_sources:
                    self._last_source_state.pop(old, None)

            merged_sig = source_summary(merged)
            if nav_cmd is not None or merged_sig != self._last_merged_state:
                self._last_merged_state = merged_sig
                full = self._append_locked({
                    "kind": "nav_emit",
                    "session_id": self._session_id,
                    "t_ms": t_ms,
                    "poll_seq": poll_seq,
                    "buttons": list(merged_sig[0]),
                    "stick_dir": merged_sig[1],
                    "lt": merged_sig[2],
                    "rt": merged_sig[3],
                    "cmd": nav_cmd,
                }) or full

            return full

    def record_web_event(self, now_mono: float, raw: object) -> tuple[bool, bool]:
        """Validate and append one web event. Returns (accepted, buffer_full)."""
        clean = sanitize_web_event(raw)
        if clean is None:
            return False, False
        with self._lock:
            if not self._active or clean["session_id"] != self._session_id:
                return False, False
            clean["backend_t_ms"] = round((now_mono - self._t0_mono) * 1000, 1)
            full = self._append_locked(clean)
            return True, full

    def stop(self, now_mono: float, reason: str, session_id: str | None = None) -> list[dict]:
        """Disarm capture and return the completed event list (including trace_end).

        When `session_id` is provided, stops only if that exact capture is still active,
        so a delayed frontend stop cannot terminate a newer capture.
        """
        with self._lock:
            if not self._active:
                return []
            if session_id is not None and session_id != self._session_id:
                return []
            self._active = False
            duration_ms = round((now_mono - self._t0_mono) * 1000, 1)
            events = list(self._events)
            events.append({
                "kind": "trace_end",
                "session_id": self._session_id,
                "t_ms": duration_ms,
                "reason": str(reason)[:32],
                "event_count": len(events),
                "truncated": self._truncated,
            })
            self._events = []
            self._last_topology = None
            self._last_source_state = {}
            self._last_merged_state = None
            return events
