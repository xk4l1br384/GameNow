"""Unit tests for the opt-in Steam Controller / input diagnostic tracer."""
from __future__ import annotations

import ctypes
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import gamepads, inputtrace, navinput, win
from gamenow.api import Api, PageApi
from gamenow.win import BUTTON, Pad


class EnabledAndEnvTests(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertFalse(inputtrace.enabled(env={}, argv=["GameNow.pyw"]))
        self.assertFalse(inputtrace.enabled(env={"GAMENOW_INPUT_TRACE": "0"}, argv=["GameNow.pyw"]))
        self.assertFalse(inputtrace.enabled(env={"GAMENOW_INPUT_TRACE": "false"}, argv=["GameNow.pyw"]))

    def test_enabled_by_env_or_cli_flag(self):
        for val in ("1", "true", "TRUE", "yes", "on"):
            self.assertTrue(inputtrace.enabled(env={"GAMENOW_INPUT_TRACE": val}, argv=["GameNow.pyw"]))
        self.assertTrue(inputtrace.enabled(env={}, argv=["GameNow.pyw", "--input-trace"]))

    def test_child_env_strips_input_trace_var(self):
        with mock.patch.dict(os.environ, {"GAMENOW_INPUT_TRACE": "1", "KEEP_ME": "ok"}, clear=False):
            env = win.child_env()
        self.assertNotIn("GAMENOW_INPUT_TRACE", env)
        self.assertEqual(env.get("KEEP_ME"), "ok")


class SanitizeWebEventTests(unittest.TestCase):
    def test_accepts_allowlisted_events_and_strips_extra_fields(self):
        align = inputtrace.sanitize_web_event({
            "kind": "clock_align", "session_id": "a1b2c3d4", "page_id": "0f1e2d3c",
            "page_perf_ms": 120.45, "page_epoch_ms": 1700000000100, "armed_epoch_ms": 1700000000000,
            "offset_ms": 100.0, "section": "utilities",
            "url": "https://secret.example", "title": "Secret",
        })
        self.assertEqual(align, {
            "kind": "clock_align", "session_id": "a1b2c3d4", "page_id": "0f1e2d3c",
            "page_perf_ms": 120.5, "page_epoch_ms": 1700000000100, "armed_epoch_ms": 1700000000000,
            "offset_ms": 100.0, "section": "utilities",
        })

        key_ev = inputtrace.sanitize_web_event({
            "kind": "web_key", "session_id": "a1b2c3d4", "page_id": "0f1e2d3c",
            "t_ms": 25.2, "perf_ms": 145.6, "key": "Tab",
            "shift": True, "ctrl": False, "alt": False, "repeat": False, "nav_changed": True,
            "nav_cmd": "lb", "section_before": "utilities", "section_after": "media",
            "zone_before": "row", "zone_after": "row", "index_before": 0, "index_after": 0,
            "typed_text": "never",
        })
        self.assertIsNotNone(key_ev)
        self.assertNotIn("typed_text", key_ev)
        self.assertEqual(key_ev["key"], "Tab")
        self.assertTrue(key_ev["shift"])

        ptr_ev = inputtrace.sanitize_web_event({
            "kind": "web_pointer", "session_id": "a1b2c3d4", "page_id": "0f1e2d3c",
            "t_ms": 40.0, "perf_ms": 160.0, "event": "click", "button": 0,
            "target": "rail:home", "section_before": "utilities", "section_after": "home",
            "zone_before": "row", "zone_after": "rail", "nav_changed": True,
            "clientX": 960, "clientY": 42, "text": "Home",
        })
        self.assertIsNotNone(ptr_ev)
        self.assertNotIn("clientX", ptr_ev)
        self.assertNotIn("clientY", ptr_ev)
        self.assertNotIn("text", ptr_ev)
        self.assertEqual(ptr_ev["target"], "rail:home")

    def test_rejects_typed_characters_unknown_targets_and_bad_types(self):
        base = {
            "kind": "web_key", "session_id": "a1b2c3d4", "page_id": "0f1e2d3c",
            "t_ms": 10.0, "perf_ms": 10.0, "shift": False, "ctrl": False, "alt": False,
            "repeat": False, "nav_changed": False, "nav_cmd": None,
            "section_before": "utilities", "section_after": "utilities",
            "zone_before": "row", "zone_after": "row", "index_before": 0, "index_after": 0,
        }
        for bad_key in ("a", "P", "5", "@", " ", "password"):
            self.assertIsNone(inputtrace.sanitize_web_event({**base, "key": bad_key}))
        self.assertIsNone(inputtrace.sanitize_web_event({**base, "key": "ArrowDown", "t_ms": float("nan")}))
        self.assertIsNone(inputtrace.sanitize_web_event({**base, "key": "ArrowDown", "session_id": "not-hex!"}))
        self.assertIsNone(inputtrace.sanitize_web_event({
            "kind": "web_pointer", "session_id": "a1b2c3d4", "page_id": "0f1e2d3c",
            "t_ms": 10.0, "perf_ms": 10.0, "event": "click", "button": 0,
            "target": "card:My Secret Game Title", "section_before": "home", "section_after": "home",
            "zone_before": "row", "zone_after": "row", "nav_changed": False,
        }))


class RecorderTests(unittest.TestCase):
    def test_disabled_recorder_cannot_be_armed(self):
        rec = inputtrace.TraceRecorder(enabled_flag=False)
        self.assertIsNone(rec.arm(10.0, 1700000000.0))
        self.assertFalse(rec.active)

    def test_pre_merge_dual_sources_and_dpad_stick_adjacent_polls(self):
        rec = inputtrace.TraceRecorder(enabled_flag=True)
        # SDL opened and sampled before capture is armed: recorded in trace_start.
        rec.record_sdl_event(5.0, "sdl_open", 4, 1)
        rec.record_sdl_event(5.1, "sdl_first_sample", 4, 1)
        armed = rec.arm(10.0, 1700000000.0, build_id="68ee7cf8f085", xinput_available=True, sdl_available=True)
        self.assertIsNotNone(armed)
        self.assertTrue(rec.active)

        nav = navinput.NavInput(0)
        # Frame 1: both XInput (slot 0) and SDL (slot 4, type 1) report Down + stick Down.
        x_pad = Pad(BUTTON["down"], 0.0, -0.9, index=0)
        s_pad = Pad(BUTTON["down"], 0.0, -0.9, index=4)
        merged = gamepads.merge([x_pad, s_pad])
        cmd1 = nav.step(merged, 10.02)
        rec.record_poll(10.02, 1, [(0, x_pad)], [(4, 1, s_pad)], merged, cmd1)
        # Frame 2: same inputs held — D-pad already consumed, so stick fires on adjacent poll.
        cmd2 = nav.step(merged, 10.04)
        rec.record_poll(10.04, 2, [(0, x_pad)], [(4, 1, s_pad)], merged, cmd2)

        events = rec.stop(10.5, "manual_stop")
        self.assertEqual(events[0]["kind"], "trace_start")
        self.assertEqual(events[0]["sdl_already_open"], [{"slot": 4, "type": 1, "sampled": True}])
        sources = [e for e in events if e["kind"] == "sources"]
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["xinput_slots"], [0])
        self.assertEqual(sources[0]["sdl_sources"], [{"slot": 4, "type": 1}])
        raws = [e for e in events if e["kind"] == "raw_sample"]
        self.assertEqual({r["source"] for r in raws}, {"xinput:0", "sdl:4:t1"})
        emits = [e for e in events if e["kind"] == "nav_emit"]
        self.assertEqual([e["cmd"] for e in emits], ["down", "down"])
        self.assertEqual([e["poll_seq"] for e in emits], [1, 2])
        self.assertEqual(events[-1]["kind"], "trace_end")
        self.assertEqual(events[-1]["reason"], "manual_stop")

    def test_timeout_foreground_loss_and_buffer_cap(self):
        rec = inputtrace.TraceRecorder(enabled_flag=True, max_duration=10.0, max_events=4)
        armed = rec.arm(100.0, 1700000000.0)
        self.assertIsNone(rec.check_limits(105.0, in_foreground=True))
        self.assertEqual(rec.check_limits(105.0, in_foreground=False), "foreground_lost")
        self.assertEqual(rec.check_limits(110.0, in_foreground=True), "timeout")

        # Stale session_id is rejected.
        ok, _ = rec.record_web_event(101.0, {
            "kind": "web_lifecycle", "session_id": "00000000", "page_id": "11223344",
            "t_ms": 100.0, "perf_ms": 100.0, "event": "popstate", "section": "utilities",
        })
        self.assertFalse(ok)

        # Fill to max_events=4 (trace_start is event #1).
        hit_full = False
        for i in range(5):
            ok, full = rec.record_web_event(101.0 + i * 0.1, {
                "kind": "web_lifecycle", "session_id": armed["sessionId"], "page_id": "11223344",
                "t_ms": 100.0 + i, "perf_ms": 100.0 + i, "event": "popstate", "section": "utilities",
            })
            if full:
                hit_full = True
                break
        self.assertTrue(hit_full)
        events = rec.stop(102.0, "buffer_full")
        self.assertTrue(events[-1]["truncated"])
        self.assertLessEqual(events[-1]["event_count"], 4)


class SdlDetailedParityTests(unittest.TestCase):
    def test_sdl_lifecycle_callbacks_and_read_detailed_match_read(self):
        class FakeSdl:
            def __init__(self):
                self.ids = [77]
                self.types = {77: 1}  # non-Xbox type
                self.buttons = {77: {9: True}}  # LB
                self.axes = {77: {}}
                for fn in ("SDL_SetHint", "SDL_Init", "SDL_GetError", "SDL_GetGamepads",
                           "SDL_GetGamepadTypeForID", "SDL_OpenGamepad", "SDL_CloseGamepad",
                           "SDL_GamepadConnected", "SDL_GetGamepadButton", "SDL_GetGamepadAxis",
                           "SDL_GetGamepadPowerInfo", "SDL_UpdateGamepads", "SDL_free"):
                    setattr(self, fn, mock.Mock(side_effect=getattr(self, "_" + fn)))

            def _SDL_SetHint(self, *_): return True
            def _SDL_Init(self, *_): return True
            def _SDL_GetError(self): return b""
            def _SDL_UpdateGamepads(self): pass
            def _SDL_free(self, _): pass
            def _SDL_GetGamepads(self, count_ptr):
                count_ptr._obj.value = len(self.ids)
                if not self.ids:
                    return None
                arr = (ctypes.c_uint32 * len(self.ids))(*self.ids)
                return ctypes.cast(arr, ctypes.POINTER(ctypes.c_uint32))
            def _SDL_GetGamepadTypeForID(self, j): return self.types[j]
            def _SDL_OpenGamepad(self, j): return 9000 + j
            def _SDL_CloseGamepad(self, _): pass
            def _SDL_GamepadConnected(self, _): return True
            def _SDL_GetGamepadButton(self, gp, b): return self.buttons.get(gp - 9000, {}).get(b, False)
            def _SDL_GetGamepadAxis(self, gp, a): return self.axes.get(gp - 9000, {}).get(a, 0)
            def _SDL_GetGamepadPowerInfo(self, *_): return gamepads.POWER_NO_BATTERY

        lifecycle = []
        fake_sdl = FakeSdl()
        sdl_pads = gamepads.SdlPads(fake_sdl, on_lifecycle=lambda ev, slot, pt: lifecycle.append((ev, slot, pt)))
        xinput = mock.Mock(available=True, guide=True)
        xinput.read_all.return_value = []
        ctls = gamepads.Controllers(xinput=xinput, sdl=sdl_pads, clock=lambda: 1.0)

        merged, x_s, s_s = ctls.read_detailed()
        self.assertEqual(x_s, [])
        self.assertEqual(len(s_s), 1)
        self.assertEqual(s_s[0][0], gamepads.SDL_SLOT_BASE)
        self.assertEqual(s_s[0][1], 1)
        self.assertEqual(merged.buttons, BUTTON["lb"])
        self.assertEqual(lifecycle, [("sdl_open", 4, 1), ("sdl_first_sample", 4, 1)])

        # Disconnect fires sdl_close.
        fake_sdl.ids = []
        merged2, _, s_s2 = ctls.read_detailed()
        self.assertIsNone(merged2)
        self.assertEqual(s_s2, [])
        self.assertEqual(lifecycle[-1], ("sdl_close", 4, 1))

    def test_sdl_update_skips_typed_containers_on_disabled_path(self):
        class FakeSdl:
            def __init__(self):
                self.ids = [77]
                self.types = {77: 1}
                for fn in ("SDL_SetHint", "SDL_Init", "SDL_GetError", "SDL_GetGamepads",
                           "SDL_GetGamepadTypeForID", "SDL_OpenGamepad", "SDL_CloseGamepad",
                           "SDL_GamepadConnected", "SDL_GetGamepadButton", "SDL_GetGamepadAxis",
                           "SDL_GetGamepadPowerInfo", "SDL_UpdateGamepads", "SDL_free"):
                    setattr(self, fn, mock.Mock(side_effect=getattr(self, "_" + fn)))

            def _SDL_SetHint(self, *_): return True
            def _SDL_Init(self, *_): return True
            def _SDL_GetError(self): return b""
            def _SDL_UpdateGamepads(self): pass
            def _SDL_free(self, _): pass
            def _SDL_GetGamepads(self, count_ptr):
                count_ptr._obj.value = len(self.ids)
                arr = (ctypes.c_uint32 * len(self.ids))(*self.ids)
                return ctypes.cast(arr, ctypes.POINTER(ctypes.c_uint32))
            def _SDL_GetGamepadTypeForID(self, j): return self.types[j]
            def _SDL_OpenGamepad(self, j): return 9000 + j
            def _SDL_CloseGamepad(self, _): pass
            def _SDL_GamepadConnected(self, _): return True
            def _SDL_GetGamepadButton(self, *_): return False
            def _SDL_GetGamepadAxis(self, *_): return 0
            def _SDL_GetGamepadPowerInfo(self, *_): return gamepads.POWER_NO_BATTERY

        fake_sdl = FakeSdl()
        sdl_pads = gamepads.SdlPads(fake_sdl)
        pads1 = sdl_pads.update()
        self.assertEqual(len(pads1), 1)
        self.assertEqual(sdl_pads._typed_pads, [])
        meta_first = sdl_pads._open_meta[77]
        fake_sdl.SDL_GetGamepadTypeForID.reset_mock()

        pads2 = sdl_pads.update()
        self.assertEqual(len(pads2), 1)
        self.assertEqual(sdl_pads._typed_pads, [])
        self.assertIs(sdl_pads._open_meta[77], meta_first)
        fake_sdl.SDL_GetGamepadTypeForID.assert_not_called()

    def test_controllers_read_uses_lean_path_without_read_detailed(self):
        xinput = mock.Mock(available=True, guide=True)
        xinput.read_all.return_value = [Pad(BUTTON["a"], 0.0, 0.0, index=0)]
        sdl = mock.Mock()
        sdl.update.return_value = [Pad(BUTTON["lb"], 0.0, 0.0, index=4)]
        sdl.update_typed.side_effect = AssertionError("read() must not call update_typed()")
        ctls = gamepads.Controllers(xinput=xinput, sdl=sdl, clock=lambda: 1.0)
        with mock.patch.object(ctls, "read_detailed", side_effect=AssertionError("read() must not call read_detailed()")):
            pad = ctls.read()
        self.assertIsNotNone(pad)
        self.assertEqual(pad.buttons, BUTTON["a"] | BUTTON["lb"])
        sdl.update.assert_called_once()
        self.assertEqual(ctls.connected, 2)


class ApiInputTraceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.cfg_path = Path(self._tmp.name) / "config.json"

    def test_off_by_default_preserves_state_and_bridge_contracts(self):
        with mock.patch.object(inputtrace, "enabled", return_value=False):
            api = Api(config_path=self.cfg_path, start_threads=False)
        state = api.state()
        self.assertIsNone(state["inputTrace"])
        setting_ids = {it["id"] for it in state["items"]["settings"]}
        self.assertNotIn("action:inputtrace-toggle", setting_ids)
        # Rejected silently when disabled.
        self.assertEqual(api.activate("action:inputtrace-arm"), {"refresh": False})
        self.assertEqual(list(api.data_dir.glob(inputtrace.OUTPUT_GLOB)), [])
        # Bridge allow-list unchanged.
        public = {n for n in dir(PageApi(api)) if not n.startswith("_")}
        self.assertNotIn("input_trace", public)

    def test_opt_in_arm_capture_and_atomic_jsonl_flush(self):
        with mock.patch.object(inputtrace, "enabled", return_value=True):
            api = Api(config_path=self.cfg_path, start_threads=False)
        js = []
        api._run_js = js.append
        api._gamenow_in_front = lambda: True

        state = api.state()
        self.assertEqual(state["inputTrace"]["enabled"], True)
        self.assertEqual(state["inputTrace"]["active"], False)
        self.assertIn("action:inputtrace-toggle", {it["id"] for it in state["items"]["settings"]})

        res = api.activate("action:inputtrace-toggle")
        self.assertIn("armed", res["message"].lower())
        sid = api._trace.session_id
        self.assertTrue(api._trace.active)

        # Accept a valid web pointer click event (Utilities -> Home via rail:home).
        ev = {
            "kind": "web_pointer", "session_id": sid, "page_id": "deadbeef",
            "t_ms": 50.0, "perf_ms": 500.0, "event": "click", "button": 0,
            "target": "rail:home", "section_before": "utilities", "section_after": "home",
            "zone_before": "row", "zone_after": "rail", "nav_changed": True,
        }
        api.activate("action:inputtrace-web:" + json.dumps(ev))

        # Poll once in foreground, then lose foreground to verify automatic expiry & flush.
        pad = Pad(BUTTON["lb"], 0.0, 0.0, index=4)
        api._inputtrace_on_poll(api._trace._t0_mono + 0.05, [], [(4, 1, pad)], pad, "lb")
        api._gamenow_in_front = lambda: False
        api._inputtrace_on_poll(api._trace._t0_mono + 0.10, [], [], None, None)

        self.assertFalse(api._trace.active)
        files = sorted(api.data_dir.glob(inputtrace.OUTPUT_GLOB))
        self.assertEqual(len(files), 1)
        self.assertIn(sid, files[0].name)
        lines = [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()]
        kinds = [row["kind"] for row in lines]
        self.assertEqual(kinds[0], "trace_start")
        self.assertIn("web_pointer", kinds)
        self.assertIn("raw_sample", kinds)
        self.assertIn("nav_emit", kinds)
        self.assertEqual(lines[-1]["kind"], "trace_end")
        self.assertEqual(lines[-1]["reason"], "foreground_lost")

        # Cannot arm when a live window is not in foreground.
        api.window = mock.Mock()
        api._gamenow_in_front = lambda: False
        denied = api.activate("action:inputtrace-arm")
        self.assertFalse(api._trace.active)
        self.assertIn("in front", denied["message"].lower())

    def test_web_writer_enforces_foreground_and_timeout_boundary(self):
        with mock.patch.object(inputtrace, "enabled", return_value=True):
            api = Api(config_path=self.cfg_path, start_threads=False)
        api._run_js = lambda *_: None
        api._gamenow_in_front = lambda: True

        # 1) Delayed web event arriving after foreground loss is rejected and flushes foreground_lost.
        api.activate("action:inputtrace-arm")
        sid1 = api._trace.session_id
        api._gamenow_in_front = lambda: False
        late_ev = {
            "kind": "web_key", "session_id": sid1, "page_id": "deadbeef",
            "t_ms": 80.0, "perf_ms": 80.0, "key": "Tab",
            "shift": True, "ctrl": False, "alt": False, "repeat": False, "nav_changed": True,
            "nav_cmd": "lb", "section_before": "utilities", "section_after": "media",
            "zone_before": "row", "zone_after": "row", "index_before": 0, "index_after": 0,
        }
        api.activate("action:inputtrace-web:" + json.dumps(late_ev))
        self.assertFalse(api._trace.active)
        f1 = api.data_dir / api._trace_last_file
        rows1 = [json.loads(line) for line in f1.read_text(encoding="utf-8").splitlines()]
        self.assertNotIn("web_key", [r["kind"] for r in rows1])
        self.assertEqual(rows1[-1]["reason"], "foreground_lost")

        # 2) Delayed web event arriving after timeout is rejected and flushes timeout.
        api._gamenow_in_front = lambda: True
        api.activate("action:inputtrace-arm")
        sid2 = api._trace.session_id
        expired_mono = api._trace._t0_mono + inputtrace.MAX_DURATION + 5.0
        with mock.patch("gamenow.services.inputtrace_svc.time.monotonic", return_value=expired_mono):
            api.activate("action:inputtrace-web:" + json.dumps({**late_ev, "session_id": sid2}))
        self.assertFalse(api._trace.active)
        f2 = api.data_dir / api._trace_last_file
        self.assertNotEqual(f1, f2)
        rows2 = [json.loads(line) for line in f2.read_text(encoding="utf-8").splitlines()]
        self.assertNotIn("web_key", [r["kind"] for r in rows2])
        self.assertEqual(rows2[-1]["reason"], "timeout")

    def test_editable_ui_stop_halts_native_and_web_capture(self):
        with mock.patch.object(inputtrace, "enabled", return_value=True):
            api = Api(config_path=self.cfg_path, start_threads=False)
        api._run_js = lambda *_: None
        api._gamenow_in_front = lambda: True

        api.activate("action:inputtrace-arm")
        sid = api._trace.session_id
        res = api.activate("action:inputtrace-stop:editable_ui")
        self.assertFalse(api._trace.active)
        self.assertIn("saved to", res["message"].lower())
        # Subsequent native poll and web event are ignored.
        pad = Pad(BUTTON["down"], 0.0, 0.0, index=0)
        api._inputtrace_on_poll(api._trace._t0_mono + 1.0, [(0, pad)], [], pad, "down")
        api.activate("action:inputtrace-web:" + json.dumps({
            "kind": "web_pad", "session_id": sid, "page_id": "deadbeef",
            "t_ms": 10.0, "perf_ms": 10.0, "cmd": "down",
            "section_before": "settings", "section_after": "settings",
            "zone_before": "row", "zone_after": "row", "index_before": 0, "index_after": 1,
            "shelf_before": 0, "shelf_after": 0, "nav_changed": True,
        }))
        rows = [json.loads(line) for line in (api.data_dir / api._trace_last_file).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["kind"] for r in rows], ["trace_start", "trace_end"])
        self.assertEqual(rows[-1]["reason"], "editable_ui")

    def test_sequential_captures_write_distinct_session_files(self):
        with mock.patch.object(inputtrace, "enabled", return_value=True):
            api = Api(config_path=self.cfg_path, start_threads=False)
        api._run_js = lambda *_: None
        api._gamenow_in_front = lambda: True

        sids = []
        for _ in range(3):
            api.activate("action:inputtrace-arm")
            sids.append(api._trace.session_id)
            res = api.activate("action:inputtrace-toggle")
            self.assertIn("saved to input-trace-", res["message"])
        files = sorted(api.data_dir.glob(inputtrace.OUTPUT_GLOB))
        self.assertEqual(len(files), 3)
        self.assertEqual(len(set(sids)), 3)
        for sid in sids:
            self.assertTrue(any(sid in f.name for f in files))

    def test_delayed_frontend_stop_cannot_cancel_newer_capture(self):
        with mock.patch.object(inputtrace, "enabled", return_value=True):
            api = Api(config_path=self.cfg_path, start_threads=False)
        api._run_js = lambda *_: None
        api._gamenow_in_front = lambda: True

        # Arm capture A, stop it manually, then arm capture B.
        api.activate("action:inputtrace-arm")
        sid_a = api._trace.session_id
        api.activate("action:inputtrace-toggle")
        self.assertFalse(api._trace.active)
        files_after_a = sorted(api.data_dir.glob(inputtrace.OUTPUT_GLOB))
        self.assertEqual(len(files_after_a), 1)

        api.activate("action:inputtrace-arm")
        sid_b = api._trace.session_id
        self.assertNotEqual(sid_a, sid_b)

        # Delayed frontend stops from capture A (or malformed empty session) must not stop capture B.
        for stale in (
            f"action:inputtrace-stop:blur:{sid_a}",
            f"action:inputtrace-stop:visibility_hidden:{sid_a}",
            f"action:inputtrace-stop:editable_ui:{sid_a}",
            "action:inputtrace-stop:blur:",
        ):
            res = api.activate(stale)
            self.assertEqual(res, {"refresh": False})
            self.assertTrue(api._trace.active)
            self.assertEqual(api._trace.session_id, sid_b)
            self.assertEqual(sorted(api.data_dir.glob(inputtrace.OUTPUT_GLOB)), files_after_a)

        # Capture B's own session-bound stop flushes capture B cleanly with the requested reason.
        api.activate(f"action:inputtrace-stop:blur:{sid_b}")
        self.assertFalse(api._trace.active)
        files_after_b = sorted(api.data_dir.glob(inputtrace.OUTPUT_GLOB))
        self.assertEqual(len(files_after_b), 2)
        rows_b = [json.loads(line) for line in (api.data_dir / api._trace_last_file).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows_b[0]["session_id"], sid_b)
        self.assertEqual(rows_b[-1]["reason"], "blur")

        # Direct backend manual/shutdown stops without a session ID remain unconditional.
        api.activate("action:inputtrace-arm")
        sid_c = api._trace.session_id
        api._inputtrace_flush("shutdown")
        self.assertFalse(api._trace.active)
        rows_c = [json.loads(line) for line in (api.data_dir / api._trace_last_file).read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows_c[0]["session_id"], sid_c)
        self.assertEqual(rows_c[-1]["reason"], "shutdown")

    def test_failed_write_reports_failure_not_saved(self):
        with mock.patch.object(inputtrace, "enabled", return_value=True):
            api = Api(config_path=self.cfg_path, start_threads=False)
        js = []
        toasts = []
        api._run_js = js.append
        api._toast = toasts.append
        api._gamenow_in_front = lambda: True

        # Manual stop write failure reports failure clearly.
        api.activate("action:inputtrace-arm")
        with mock.patch("gamenow.services.inputtrace_svc.safeio.write_text", side_effect=OSError("disk full")):
            res = api.activate("action:inputtrace-toggle")
        self.assertIn("could not be saved", res["message"].lower())
        self.assertNotIn("trace saved", res["message"].lower())
        self.assertTrue(any('"saved": false' in call for call in js))

        # Auto-expiry write failure toasts failure clearly.
        api.activate("action:inputtrace-arm")
        expired = api._trace._t0_mono + inputtrace.MAX_DURATION + 1.0
        with mock.patch("gamenow.services.inputtrace_svc.safeio.write_text", side_effect=OSError("disk full")):
            api._inputtrace_on_poll(expired, [], [], None, None)
        self.assertEqual(len(toasts), 1)
        self.assertIn("could not be saved", toasts[0].lower())
        self.assertNotIn("trace saved", toasts[0].lower())


if __name__ == "__main__":
    unittest.main()
