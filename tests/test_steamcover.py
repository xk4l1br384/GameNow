"""Issue #24 Stage A: GameNow stays behind a confirmed Steam game and returns safely."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, launcher, steamcover, system, web_app
from gamenow.api import Api
from gamenow.services import session

GAME_HWND, GAME_PID = 88, 4242
STEAM_LIBRARY = 70          # a Steam window that was open before the game took over
PROMPT = 99                 # a window that appears during play (a Steam cloud prompt)


def cover(**kw):
    base = dict(tile_id="steam-1234", name="Fixture Game", appid=1234, game_hwnd=GAME_HWND,
                game_pid=GAME_PID, before=frozenset({STEAM_LIBRARY, GAME_HWND}),
                timing=steamcover.Timing(10.0))
    base.update(kw)
    return steamcover.Cover(**base)


class FocusDecisionTests(unittest.TestCase):
    own = {500, 501}

    def decide(self, hwnd, pid, cls, c=None, now=20.0):
        return steamcover.focus_decision(hwnd, pid, cls, self.own, c or cover(), now)

    def test_gamenow_desktop_and_windows_from_before_play_are_safe(self):
        self.assertTrue(self.decide(5, 500, "Chrome_WidgetWin_1")[0])
        for cls in steamcover.SHELL_CLASSES:
            self.assertTrue(self.decide(6, 600, cls)[0], cls)
        self.assertEqual(self.decide(STEAM_LIBRARY, 700, "SDL_app"), (True, "window from before play in front"))

    def test_new_unreadable_or_game_windows_are_not(self):
        self.assertEqual(self.decide(PROMPT, 700, "SDL_app"), (False, "new window in front"))
        self.assertEqual(self.decide(PROMPT, 700, None), (False, "unreadable window in front"))
        self.assertEqual(self.decide(STEAM_LIBRARY, 700, None), (False, "unreadable window in front"))
        self.assertEqual(self.decide(GAME_HWND, GAME_PID, "SDL_app"), (False, "game window in front"))

    def test_no_window_in_front_must_settle_first(self):
        c = cover()
        self.assertFalse(self.decide(0, 0, None, c, now=20.0)[0])
        self.assertFalse(self.decide(0, 0, None, c, now=20.5)[0])
        self.assertTrue(self.decide(0, 0, None, c, now=21.0)[0])
        # Something appearing resets the wait.
        self.assertFalse(self.decide(PROMPT, 700, "x", c, now=21.1)[0])
        self.assertFalse(self.decide(0, 0, None, c, now=21.2)[0])


class TimingTests(unittest.TestCase):
    def test_unobserved_marks_are_unknown_and_first_mark_wins(self):
        t = steamcover.Timing(100.0)
        t.mark("window_lost", 112.0)
        t.mark("window_lost", 113.0)
        t.mark("focused", 112.8)
        text = t.summary()
        self.assertIn("window_lost 12.00", text)
        self.assertIn("process_exit unknown", text)
        self.assertIn("window lost to focused 0.80s", text)
        with self.assertRaises(ValueError):
            t.mark("made_up", 1.0)

    def test_gap_unknown_without_both_ends(self):
        self.assertIn("window lost to focused unknown", steamcover.Timing(0.0).summary())


class FolderClearProbeTests(unittest.TestCase):
    def test_clear_running_and_unknown(self):
        procs = [{"exe": r"D:\Steam\steamapps\common\Game\game.exe"}, {"exe": None}]
        now = [0.0]
        probe = launcher.folder_clear_probe(r"D:\Steam\steamapps\common\Game", lambda: procs, lambda: now[0])
        self.assertIs(probe(), False)
        procs[:] = [{"exe": None}]
        self.assertIs(probe(), False)   # cached for a second
        now[0] = 1.5
        self.assertIs(probe(), True)
        failing = launcher.folder_clear_probe(r"D:\Game", mock.Mock(side_effect=OSError), lambda: 0.0)
        self.assertIsNone(failing())


class OffWindowsHelpersTests(unittest.TestCase):
    def test_helpers_report_unknown_off_windows(self):
        with mock.patch.object(system, "IS_WINDOWS", False):
            self.assertIsNone(system.window_class(5))
            self.assertIsNone(system.window_state(5))
            self.assertIsNone(system.top_of_screen(5))

    def test_pid_state_never_reports_an_error_as_an_exit(self):
        import psutil
        with mock.patch.object(psutil, "pid_exists", side_effect=RuntimeError("boom")):
            self.assertIsNone(system.pid_state(123))
        with mock.patch.object(psutil, "pid_exists", return_value=False):
            self.assertIs(system.pid_state(123), False)
        with mock.patch.object(psutil, "pid_exists", return_value=True), \
                mock.patch.object(psutil, "Process", side_effect=psutil.AccessDenied(123)):
            self.assertIs(system.pid_state(123), True)

    def test_pid_state_distinguishes_a_reused_pid_and_an_unreadable_pid(self):
        import psutil
        process = mock.Mock()
        process.create_time.return_value = 125.0
        process.status.return_value = psutil.STATUS_RUNNING
        with mock.patch.object(psutil, "pid_exists", return_value=True), \
                mock.patch.object(psutil, "Process", return_value=process):
            self.assertIs(system.pid_state(123, started_at=100.0), False)
            self.assertIs(system.pid_state(123, started_at=125.0), True)
            process.create_time.side_effect = psutil.AccessDenied(123)
            self.assertIs(system.pid_state(123, started_at=125.0), True)
            process.create_time.side_effect = RuntimeError("unreadable")
            self.assertIsNone(system.pid_state(123, started_at=125.0))


class CoverSessionTests(unittest.TestCase):
    """The Steam session from confirmed handoff to return, with Windows faked."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.js = []
        self.api._run_js = self.js.append
        self.api.window = mock.Mock(on_top=True)
        self.api._pids = lambda: {500}
        self.api._own_identities = lambda **_kw: {500: 123.0}
        self.api._hwnd = lambda title: 555
        self.fg = [(0, 0, "")]
        self.classes = {STEAM_LIBRARY: "SDL_app", PROMPT: "SDL_app", GAME_HWND: "SDL_app"}
        self.tops = [(STEAM_LIBRARY, 650, "Steam"), (GAME_HWND, GAME_PID, "Fixture Game")]
        patches = [
            mock.patch.object(web_app.system, "foreground", side_effect=lambda: self.fg[0]),
            mock.patch.object(web_app.system, "window_class", side_effect=lambda h: self.classes.get(h)),
            mock.patch.object(web_app.system, "top_windows", side_effect=lambda: list(self.tops)),
            mock.patch.object(web_app.system, "window_state", return_value="visible"),
            mock.patch.object(web_app.system, "top_of_screen", return_value=None),
            mock.patch.object(web_app.system, "pid_state", return_value=True),
            mock.patch.object(web_app.system, "pid_matches", side_effect=lambda p, t: p == 500 and t == 123.0),
            mock.patch.object(web_app.system, "process_started_at", return_value=123.0),
            mock.patch.object(web_app.system, "force_foreground"),
            mock.patch.object(web_app.system, "allow_any_foreground"),
            mock.patch.object(launcher, "running_pids", return_value=[GAME_PID]),
            mock.patch.object(launcher, "steam_folder", return_value=None),
            mock.patch.object(session.win, "running_app_id", return_value=1234),
            mock.patch.object(session.threading, "Thread"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.front = web_app.system.force_foreground
        self.tile = config.Tile(config.STEAM, "Fixture Game", "1234", id="steam-1234")
        self.api.tiles.append(self.tile)

    def js_calls(self, name):
        out = []
        for script in self.js:
            marker = f"window.gn.{name}("
            start = 0
            while (i := script.find(marker, start)) >= 0:
                end = script.index(")", i)
                out.append(json.loads(script[i + len(marker):end]))
                start = end
        return out

    def start_and_confirm(self, running=True):
        watch = mock.Mock(seen=True, age=3.0, played=60.0)
        watch.poll.return_value = False
        with mock.patch.object(launcher, "launch", return_value=(lambda: running, 120.0)), \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api.activate(self.tile.id)["splash"], self.tile.name)
        self.api.watch = watch
        self.fg[0] = (GAME_HWND, GAME_PID, "Fixture Game")
        self.api._launch_step(1.0, cancel=False)
        self.api._launch_step(1.3, cancel=False)
        return watch

    def end_game(self, watch, now=30.0):
        watch.poll.return_value = True
        self.api._cover_step(now)

    def test_confirmed_handoff_keeps_gamenow_visible_behind_the_game(self):
        self.start_and_confirm()
        self.assertIsNotNone(self.api._cover)
        self.assertTrue(self.api.hidden)
        self.assertIsNone(self.api.launching)
        self.assertEqual(self.api.session_state, "running")
        self.api.window.hide.assert_not_called()
        self.api.window.show.assert_not_called()
        self.assertFalse(self.api.window.on_top)
        self.front.assert_not_called()
        self.assertEqual(self.js_calls("covered"), ["Fixture Game"])
        self.assertEqual(self.api._cover.before, frozenset({STEAM_LIBRARY, GAME_HWND}))

    def test_already_running_steam_game_is_covered_too(self):
        timers = []
        with mock.patch.object(web_app.system, "main_window", return_value=GAME_HWND), \
                mock.patch.object(web_app.system, "pid_alive", return_value=True), \
                mock.patch.object(session.threading, "Timer",
                                  side_effect=lambda _, fn, args: timers.append((fn, args)) or mock.Mock()), \
                mock.patch.object(launcher, "launch") as launch:
            self.api.activate(self.tile.id)
            launch.assert_not_called()
            for fn, args in timers:
                fn(*args)
            self.front.reset_mock()
            self.fg[0] = (GAME_HWND, GAME_PID, "Fixture Game")
            self.api._launch_step(1.0, cancel=False)
            self.api._launch_step(1.3, cancel=False)
        self.assertIsNotNone(self.api._cover)
        self.api.window.hide.assert_not_called()
        self.front.assert_not_called()

    def test_transient_steam_dialog_back_and_timeout_never_cover(self):
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 120.0)):
            self.api.activate(self.tile.id)
        self.fg[0] = (PROMPT, 650, "Steam dialog")
        launcher.running_pids.return_value = [GAME_PID]
        self.api._launch_step(1.0, cancel=False)
        self.api._launch_step(1.3, cancel=False)
        self.assertIsNone(self.api._cover)
        self.api._launch_step(1.6, cancel=True)
        self.assertIsNone(self.api._cover)
        self.assertFalse(self.api.hidden)
        self.assertTrue(self.api.window.on_top)
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 120.0)):
            self.api.activate(self.tile.id)
        self.api.watch = mock.Mock(seen=True, age=26.0)
        self.api.watch.poll.return_value = False
        self.api._launch_step(30.0, cancel=False)
        self.assertIsNone(self.api._cover)
        self.assertFalse(self.api.hidden)

    def test_exit_decision_is_still_runwatch(self):
        watch = self.start_and_confirm()
        # Window gone, minimised or replaced, someone else in front: still playing until
        # RunWatch says otherwise.
        for state in ("gone", "minimized", "hidden"):
            web_app.system.window_state.return_value = state
            self.fg[0] = (STEAM_LIBRARY, 650, "Steam")
            self.api._cover_step(10.0)
        self.assertIsNotNone(self.api._cover)
        self.assertFalse(self.api._cover.ended)
        self.front.assert_not_called()
        self.assertEqual(self.js_calls("restored"), [])
        self.assertTrue(watch.poll.called)

    def test_real_runwatch_timing_is_unchanged(self):
        clock = [0.0]
        running = [True]
        self.start_and_confirm()
        self.api.watch = launcher.RunWatch(lambda: running[0], 120.0, clock=lambda: clock[0])
        self.fg[0] = (0, 0, "")
        self.api._cover_step(0.0)
        running[0] = False
        clock[0] = 1.0
        self.api._cover_step(1.0)
        clock[0] = 4.9
        self.api._cover_step(4.9)
        self.assertFalse(self.api._cover.ended)
        clock[0] = 5.0
        self.api._cover_step(5.0)
        self.assertTrue(self.api._cover.ended)

    def test_safe_return_restores_same_tile_and_focus(self):
        for fg in ((0, 0, ""), (555, 500, "GameNow"), (STEAM_LIBRARY, 650, "Steam")):
            with self.subTest(fg=fg):
                self.js.clear()
                self.front.reset_mock()
                self.api.window = mock.Mock(on_top=True)
                watch = self.start_and_confirm()
                self.fg[0] = fg
                self.end_game(watch, 30.0)
                if fg[0] == 0:
                    self.assertIsNotNone(self.api._cover)   # empty foreground settles first
                    self.api._cover_step(31.0)
                self.assertIsNone(self.api._cover)
                self.assertFalse(self.api.hidden)
                self.assertEqual(self.api.session_state, "idle")
                self.front.assert_called_once_with(555)
                self.assertTrue(self.api.window.on_top)
                self.api.window.show.assert_not_called()
                self.assertEqual(self.js_calls("restored"), ["steam-1234"])
                self.assertEqual(self.js_calls("covered"), ["Fixture Game", None])
                self.assertGreaterEqual(self.api.item_state.get("steam-1234").play_count, 1)

    def test_prompt_at_the_restore_deadline_keeps_gamenow_underneath(self):
        watch = self.start_and_confirm()
        self.fg[0] = (PROMPT, 650, "Steam Cloud")
        self.end_game(watch, 30.0)
        self.assertIsNotNone(self.api._cover)
        self.assertTrue(self.api.hidden)                # controller still does not drive GameNow
        self.assertFalse(self.api.window.on_top)
        self.front.assert_not_called()
        self.api.window.show.assert_not_called()
        self.assertEqual(self.js_calls("restored"), ["steam-1234"])   # ready underneath
        self.assertEqual(self.js_calls("covered"), ["Fixture Game", None])
        # The prompt goes, but another app that appeared during play takes focus: still wait.
        self.fg[0] = (PROMPT + 1, 800, "Other app")
        self.api._cover_step(31.0)
        self.front.assert_not_called()
        # Windows hands focus to GameNow (next in line): now it finishes returning, once.
        self.fg[0] = (555, 500, "GameNow")
        self.api._cover_step(32.0)
        self.front.assert_called_once_with(555)
        self.assertTrue(self.api.window.on_top)
        self.assertIsNone(self.api._cover)
        self.assertEqual(self.js_calls("restored"), ["steam-1234"])
        self.api._cover_step(33.0)                      # stale step: nothing happens
        self.front.assert_called_once()

    def test_unknown_foreground_keeps_gamenow_underneath(self):
        watch = self.start_and_confirm()
        self.fg[0] = (PROMPT, 0, "")
        self.classes.pop(PROMPT)
        self.end_game(watch)
        self.front.assert_not_called()
        self.assertIsNotNone(self.api._cover)

    def test_recall_brings_gamenow_forward_over_a_prompt(self):
        watch = self.start_and_confirm()
        self.fg[0] = (PROMPT, 650, "Steam Cloud")
        self.end_game(watch)
        self.api._restore()                             # what the recall hotkey and Guide call
        self.front.assert_called_once_with(555)
        self.assertIsNone(self.api._cover)
        self.assertFalse(self.api.hidden)

    def test_recall_during_play_restores_page_fully(self):
        self.start_and_confirm()
        self.api._restore()
        self.front.assert_called_once_with(555)
        self.api.window.show.assert_not_called()
        self.assertEqual(self.js_calls("restored"), ["steam-1234"])
        self.assertIn(None, self.js_calls("covered"))

    def test_cleanup_on_hide_close_and_shutdown(self):
        self.start_and_confirm()
        self.api._hide = session.SessionMixin._hide.__get__(self.api)
        self.api._hide()
        self.assertIsNone(self.api._cover)
        self.api.window.hide.assert_called_once()
        self.start_and_confirm_after_reset()
        self.api._close_auxiliary_windows()
        self.assertIsNone(self.api._cover)
        self.start_and_confirm_after_reset()
        self.api._shutdown.set()
        self.api._cover_step(40.0)
        self.front.assert_not_called()

    def start_and_confirm_after_reset(self):
        self.api.hidden = False
        self.api.watch = None
        self.api.window = mock.Mock(on_top=True)
        self.start_and_confirm()
        self.assertIsNotNone(self.api._cover)

    def test_diagnostics_record_transitions_without_private_details(self):
        logs = []
        watch = self.start_and_confirm()
        self.api._cover.folder_clear = lambda: True
        with mock.patch.object(session.log, "write", side_effect=logs.append):
            self.api._cover_step(5.0)                   # game still up: nothing timed
            self.assertEqual(self.api._cover.timing.marks, {})
            web_app.system.window_state.return_value = "gone"
            web_app.system.top_of_screen.return_value = True
            self.api._cover_step(6.0)
            web_app.system.pid_state.return_value = False
            session.win.running_app_id.return_value = 0
            self.api._cover_step(7.0)
            self.fg[0] = (555, 500, "GameNow")
            with mock.patch.object(session.time, "monotonic", return_value=11.5):
                self.end_game(watch, 11.0)
        summary = next(line for line in logs if line.startswith("steam return timing"))
        self.assertIn("window_lost 4.70", summary)      # handoff was at 1.3
        self.assertIn("coverage_confirmed 4.70", summary)
        self.assertIn("process_exit 5.70", summary)
        self.assertIn("steam_flag_clear 5.70", summary)
        self.assertIn("folder_clear 4.70", summary)
        self.assertIn("return_decision 9.70", summary)
        self.assertIn("window lost to focused 5.50s", summary)
        self.assertIn("game window lost 1 time(s)", summary)
        for line in logs:
            self.assertNotIn("Fixture Game", line)
            self.assertNotIn("Steam Cloud", line)

    def test_diagnostic_errors_never_break_the_session(self):
        watch = self.start_and_confirm()
        web_app.system.window_state.side_effect = OSError("boom")
        self.api._cover_step(5.0)
        self.fg[0] = (555, 500, "GameNow")
        self.end_game(watch)
        self.assertIsNone(self.api._cover)

    def gone(self, *times):
        web_app.system.window_state.return_value = "gone"
        for t in times:
            self.api._cover_step(t)

    def test_gone_game_window_makes_gamenow_active_without_going_on_top(self):
        for fg in ((0, 0, ""), (STEAM_LIBRARY, 650, "Steam"), (6, 600, "")):
            with self.subTest(fg=fg):
                self.js.clear()
                self.front.reset_mock()
                web_app.system.allow_any_foreground.reset_mock()
                self.api.hidden, self.api.watch = False, None
                self.api.window = mock.Mock(on_top=True)
                self.classes[6] = "Progman"
                self.start_and_confirm()
                web_app.system.window_state.return_value = "visible"
                self.fg[0] = fg
                self.gone(5.0)
                self.front.assert_not_called()          # one sample is not enough
                self.gone(5.25, 5.5, 5.75)
                self.front.assert_called_once_with(555)
                web_app.system.allow_any_foreground.assert_called()
                self.assertFalse(self.api.window.on_top)
                self.assertTrue(self.api.hidden)
                self.assertFalse(self.api._cover.ended)
                self.assertEqual(self.js_calls("restored"), [])
                self.assertIsNotNone(self.api._cover.timing.get("early_focus"))
                self.api._restore()

    def test_gone_game_window_never_takes_focus_from_new_or_unknown_windows(self):
        self.start_and_confirm()
        self.fg[0] = (PROMPT, 650, "Steam Cloud")
        self.gone(5.0, 5.25, 5.5)
        self.classes.pop(PROMPT)
        self.gone(5.75, 6.0)
        self.front.assert_not_called()
        self.assertFalse(self.api._cover.activated)

    def test_minimized_or_alt_tabbed_game_never_triggers_focus(self):
        self.start_and_confirm()
        self.fg[0] = (0, 0, "")
        web_app.system.window_state.return_value = "minimized"
        for t in range(10):
            self.api._cover_step(5.0 + t / 4)
        self.front.assert_not_called()

    def test_recreated_game_window_is_followed(self):
        self.start_and_confirm()
        self.fg[0] = (0, 0, "")
        self.gone(5.0, 5.25)
        self.assertEqual(self.front.call_count, 1)
        # The game shows a new window and takes the front back (allowed by ASFW_ANY).
        self.fg[0] = (GAME_HWND + 1, GAME_PID, "Fixture Game")
        web_app.system.window_state.return_value = "visible"
        self.api._cover_step(6.0)
        self.assertEqual(self.api._cover.game_hwnd, GAME_HWND + 1)
        self.assertFalse(self.api._cover.activated)
        self.api._cover_step(6.25)
        self.assertEqual(self.front.call_count, 1)
        # It goes again (real quit): GameNow takes focus again.
        self.fg[0] = (0, 0, "")
        self.gone(7.0, 7.25)
        self.assertEqual(self.front.call_count, 2)

    def test_gamenow_already_in_front_needs_no_focus_call(self):
        self.start_and_confirm()
        self.fg[0] = (555, 500, "GameNow")
        self.gone(5.0, 5.25)
        self.front.assert_not_called()
        self.assertTrue(self.api._cover.activated)

    def test_early_focus_errors_never_break_the_session(self):
        watch = self.start_and_confirm()
        self.fg[0] = (0, 0, "")
        self.front.side_effect = OSError("denied")
        self.gone(5.0, 5.25)
        self.front.side_effect = None
        self.fg[0] = (555, 500, "GameNow")
        self.end_game(watch, 9.0)
        self.assertIsNone(self.api._cover)

    # --- Issue #42: games outside Steam get the same cover --------------------------------

    def start_local(self, running=True):
        """A program-shortcut game (Castlevania in #42), started from the library."""
        self.api.add_tile("program", r"C:\Games\Castlevania\Castlevania.exe", "Castlevania")
        game = next(t for t in self.api.tiles if t.name == "Castlevania")
        with mock.patch.object(launcher, "launch", return_value=(lambda: running, 20.0)), \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api.activate(game.id)["splash"], "Castlevania")
        handoff = mock.patch.object(launcher, "handoff_pids", return_value=[GAME_PID])
        handoff.start()
        self.addCleanup(handoff.stop)
        watch = mock.Mock(seen=True, age=3.0, played=60.0)
        watch.poll.return_value = False
        self.api.watch = watch
        return game, watch

    def test_non_steam_launch_screen_is_lowered_not_hidden(self):
        self.start_local()
        self.assertFalse(self.api.window.on_top)   # dialogs can still show above it
        self.api.window.hide.assert_not_called()

    def test_non_steam_game_is_covered_once_its_window_is_confirmed(self):
        game, watch = self.start_local()
        self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
        self.api._launch_step(1.0, cancel=False)
        self.assertIsNone(self.api._cover)          # one sighting is not enough
        self.api._launch_step(1.3, cancel=False)
        self.assertIsNotNone(self.api._cover)
        self.assertTrue(self.api.hidden)
        self.api.window.hide.assert_not_called()    # GameNow stays behind the game
        self.assertEqual(self.api._cover.appid, 0)
        self.assertEqual(self.js_calls("covered")[-1], "Castlevania")
        # The game quits: GameNow is already underneath and comes back with the tile selected.
        web_app.system.pid_state.return_value = False
        self.fg[0] = (0, 0, "")
        self.end_game(watch, 30.0)
        self.end_game(watch, 31.5)
        self.assertIsNone(self.api._cover)
        self.assertFalse(self.api.hidden)
        self.api.window.hide.assert_not_called()
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.js_calls("restored")[-1], game.id)

    def test_non_steam_fullscreen_recreation_does_not_take_focus(self):
        self.start_local()
        self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
        self.api._launch_step(1.0, cancel=False)
        self.api._launch_step(1.3, cancel=False)
        self.assertIsNotNone(self.api._cover)
        self.fg[0] = (0, 0, "")
        web_app.system.window_state.return_value = "gone"
        for now in (2.0, 2.3, 2.6):
            self.api._cover_step(now)
        self.front.assert_not_called()
        self.api.window.hide.assert_not_called()
        self.assertFalse(self.api.window.on_top)
        self.fg[0] = (GAME_HWND + 1, GAME_PID, "Castlevania")
        web_app.system.window_state.return_value = "visible"
        self.api._cover_step(3.0)
        self.front.assert_not_called()
        self.assertFalse(self.api._cover.ended)

    def test_non_steam_return_requires_confirmed_exit_and_safe_foreground(self):
        game, watch = self.start_local()
        self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
        self.api._launch_step(1.0, cancel=False)
        self.api._launch_step(1.3, cancel=False)
        self.assertIsNotNone(self.api._cover)
        self.fg[0] = (STEAM_LIBRARY, 650, "Previously open app")
        web_app.system.window_state.return_value = "gone"
        watch.poll.return_value = True
        for now, state in ((8.0, True), (9.0, None)):
            web_app.system.pid_state.return_value = state
            self.api._cover_step(now)
            self.front.assert_not_called()
            self.assertFalse(self.api._cover.ended)
        web_app.system.pid_state.return_value = False
        self.fg[0] = (PROMPT, 700, "New dialog")
        self.api._cover_step(10.0)
        self.front.assert_not_called()
        self.assertTrue(self.api._cover.ended)
        self.fg[0] = (STEAM_LIBRARY, 650, "Previously open app")
        self.api._cover_step(10.3)
        self.assertIsNone(self.api._cover)
        self.assertEqual(self.js_calls("restored")[-1], game.id)

    def test_non_steam_cover_checks_the_identity_captured_at_handoff(self):
        _, watch = self.start_local()
        self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
        self.api._launch_step(1.0, cancel=False)
        self.api._launch_step(1.3, cancel=False)
        web_app.system.process_started_at.assert_called_once_with(GAME_PID)
        self.fg[0] = (STEAM_LIBRARY, 650, "Previously open app")
        watch.poll.return_value = True
        web_app.system.pid_state.return_value = False  # original gone, including PID reuse
        self.api._cover_step(8.0)
        web_app.system.pid_state.assert_called_once_with(GAME_PID, started_at=123.0)
        self.assertIsNone(self.api._cover)

    def test_non_steam_uncertain_exit_releases_playing_overlay_without_raising_window(self):
        game, watch = self.start_local()
        self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
        self.api._launch_step(1.0, cancel=False)
        self.api._launch_step(1.3, cancel=False)
        self.fg[0] = (PROMPT, 700, "New dialog")
        web_app.system.pid_state.return_value = None
        watch.poll.return_value = True
        self.api._cover_step(8.0)
        self.api._cover_step(8.0 + steamcover.LOCAL_EXIT_WAIT - 0.1)
        self.assertFalse(self.api._cover.ended)
        self.api._cover_step(8.0 + steamcover.LOCAL_EXIT_WAIT)
        self.assertTrue(self.api._cover.awaiting_manual_return)
        self.assertIsNone(self.js_calls("covered")[-1])
        self.assertEqual(self.js_calls("restored")[-1], game.id)
        self.front.assert_not_called()
        self.assertFalse(self.api.window.on_top)
        # Even a later empty foreground cannot trigger a focus grab.
        self.fg[0] = (0, 0, "")
        self.api._cover_step(20.0)
        self.front.assert_not_called()
        # Selecting GameNow explicitly resumes normal launcher input.
        self.fg[0] = (555, 500, "GameNow")
        self.api._cover_step(21.0)
        self.assertIsNone(self.api._cover)
        self.assertFalse(self.api.hidden)

    def test_store_app_window_owned_by_frame_host_gets_normal_handoff(self):
        tile = config.Tile(config.STORE, "Netflix", "Package!App", id="store-fixture")
        self.api.window.on_top = True
        with mock.patch.object(launcher, "identifiable", return_value=True):
            self.api._start_splash(tile)
            self.assertTrue(self.api.window.on_top)
            self.api.watch = mock.Mock(seen=True, age=0.5, played=0)
            self.api.watch.poll.return_value = False
            self.fg[0] = (PROMPT, 700, "ApplicationFrameHost")
            self.api._launch_step(1.0, cancel=False)
        self.assertIsNone(self.api._cover)
        self.assertIsNone(self.api.launching)
        self.assertTrue(self.api.hidden)  # Existing controller mouse fallback can take over.
        self.api.window.hide.assert_called_once()

    def test_non_steam_other_window_in_front_does_not_hide_gamenow(self):
        self.start_local()
        self.fg[0] = (PROMPT, 650, "Explorer")      # not the game: the old code hid here
        self.tops.append((PROMPT, 650, "Explorer"))
        for now in (1.0, 1.3, 1.6, 2.0):
            self.api._launch_step(now, cancel=False)
        self.api.window.hide.assert_not_called()
        self.assertIsNotNone(self.api.launching)
        self.assertIsNone(self.api._cover)

    def test_non_steam_game_window_behind_gamenow_is_brought_forward(self):
        self.start_local()
        self.fg[0] = (555, 500, "GameNow")          # GameNow kept focus
        with mock.patch.object(web_app.system, "main_window", return_value=GAME_HWND):
            self.api._launch_step(1.0, cancel=False)
            self.front.assert_not_called()          # give the game a moment first
            self.api._launch_step(1.0 + web_app.SPLASH_AFTER_SEEN, cancel=False)
        self.front.assert_called_once_with(GAME_HWND)
        self.api.window.hide.assert_not_called()

    # --- #42: no native hide for games outside Steam -------------------------------------

    def start_local_clocked(self):
        """A local launch driven by a fake clock and a real RunWatch, so the time limit and
        RunWatch's exit grace interact as they do on Windows. Returns (game, state, clock)."""
        game, _ = self.start_local()
        clock = [0.0]
        state = {"running": True, "calls": 0}

        def probe():
            state["calls"] += 1
            return state["running"]
        self.api.watch = launcher.RunWatch(probe, 20.0, clock=lambda: clock[0])
        self.api._launch_wall = 0.0
        for patcher in (mock.patch.object(web_app.system, "main_window", return_value=GAME_HWND),
                        mock.patch.object(web_app.system, "exe_readable", return_value=True),
                        mock.patch.object(web_app.system, "pid_alive", return_value=True),
                        mock.patch.object(web_app.system, "window_traits", return_value=None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        return game, state, clock

    def tick(self, clock, now, cancel=False):
        clock[0] = now
        self.api._launch_step(now, cancel=cancel)

    def test_local_probe_is_sampled_once_per_tick(self):
        _, state, clock = self.start_local_clocked()
        for now in (1.0, 1.25, 1.5):
            self.tick(clock, now)
        self.assertEqual(state["calls"], 3)

    def test_local_quit_just_before_the_time_limit_returns_without_hide_or_failure(self):
        # Gemini's case: the game quits at about 24 s, so RunWatch is still in its 4 s grace
        # when the 25 s limit fires. The old code hid GameNow here and showed the desktop.
        game, state, clock = self.start_local_clocked()
        self.fg[0] = (555, 500, "GameNow")      # the game's window never came forward
        for now in (1.0, 10.0, 23.75):
            self.tick(clock, now)
        self.front.reset_mock()
        state["running"] = False                # quit from the game's own menu
        for now in (24.0, 25.0, 25.25, 27.0):
            self.tick(clock, now)
            self.api.window.hide.assert_not_called()
            self.assertEqual(self.js_calls("launchFailed"), [])
            self.assertIsNotNone(self.api.launching)
            self.assertFalse(self.api._steam_ontop_deferred)
        self.front.assert_not_called()          # no nudge during the exit grace
        self.tick(clock, 28.0)                  # grace over: the normal return
        self.api.window.hide.assert_not_called()
        self.assertFalse(self.api.hidden)
        self.assertIsNone(self.api.launching)
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.js_calls("restored")[-1], game.id)
        self.assertEqual(self.js_calls("launchFailed"), [])

    def test_local_game_running_past_the_time_limit_stays_underneath(self):
        # The game is in front but GameNow can't confirm its window (Castlevania in #42).
        game, state, clock = self.start_local_clocked()
        self.fg[0] = (GAME_HWND + 5, GAME_PID, "Game window title")
        for now in (1.0, 10.0, 24.75, 25.0):
            self.tick(clock, now)
        self.api.window.hide.assert_not_called()
        self.assertFalse(self.api.hidden)
        self.assertIsNone(self.api.launching)
        self.assertIsNone(self.api._cover)              # no false "Playing" screen
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertTrue(self.api._steam_covered)        # page input stays with the game
        self.assertTrue(self.api._controls_game())      # its controller mode still applies
        self.assertFalse(self.api.window.on_top)
        self.assertIsNone(self.js_calls("splash")[-1])
        self.assertEqual(self.js_calls("launchFailed"), [])
        self.front.assert_not_called()
        # Play on, then quit: GameNow, already underneath, comes back with the tile selected.
        for now in (60.0, 120.0):
            clock[0] = now
            self.api._steam_ontop_step(now)
        self.assertTrue(self.api._steam_ontop_deferred)
        state["running"] = False
        self.fg[0] = (0, 0, "")
        for now in (130.0, 134.25):
            clock[0] = now
            self.api._steam_ontop_step(now)
            if self.api._steam_ontop_deferred:
                self.api._deferred_observe(now)   # the input loop's per-frame observation
        # Pre-exit blank never pre-charges BLANK_SETTLE; GameNow waits 1.0s after the exit.
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertTrue(self.api._deferred_return_pending)
        self.assertFalse(self.api.window.on_top)
        # The exit-detection tick (134.25) never starts the interval; the per-frame observation
        # after it does (134.25 here), so the return needs a full second from that blank.
        self.assertEqual(self.api._deferred_empty_since, 134.25)
        clock[0] = 135.0
        self.api._steam_ontop_step(135.0)
        self.assertTrue(self.api._steam_ontop_deferred)
        clock[0] = 135.30
        self.api._steam_ontop_step(135.30)
        self.api.window.hide.assert_not_called()
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.js_calls("restored")[-1], game.id)
        self.assertEqual(self.js_calls("launchFailed"), [None])   # nothing stale left open

    def test_local_time_limit_with_gamenow_in_front_offers_retry_or_back(self):
        game, state, clock = self.start_local_clocked()
        self.fg[0] = (555, 500, "GameNow")
        for now in (1.0, 25.0):
            self.tick(clock, now)
        self.api.window.hide.assert_not_called()
        failed = self.js_calls("launchFailed")[-1]
        self.assertEqual(failed["id"], game.id)
        self.assertEqual(failed["title"], "Castlevania isn't showing")
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertFalse(self.api._steam_covered)       # GameNow in front: the prompt answers
        self.assertFalse(self.api._controls_game())
        self.assertFalse(self.api.window.on_top)        # still watching: never back on top yet
        # The game's window comes forward later: the prompt closes and GameNow steps behind it.
        self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
        for now in (30.0, 30.25, 30.5):
            clock[0] = now
            self.api._steam_ontop_step(now)
        self.assertIsNone(self.js_calls("launchFailed")[-1])
        self.assertIsNotNone(self.api._cover)
        self.api.window.hide.assert_not_called()

    # --- Retry after the time limit never starts a second copy (#42 follow-up, D-82) --------

    def retry_prompt(self):
        """A local game seen running whose window never came forward: the 25 s prompt."""
        game, state, clock = self.start_local_clocked()
        self.fg[0] = (555, 500, "GameNow")
        for now in (1.0, 25.0):
            self.tick(clock, now)
        failed = self.js_calls("launchFailed")[-1]
        self.assertEqual(failed["title"], "Castlevania isn't showing")
        return game, state, clock, failed

    def test_local_retry_watches_the_running_copy_instead_of_starting_a_second(self):
        game, state, clock, failed = self.retry_prompt()
        watch = self.api.watch
        self.front.reset_mock()
        with mock.patch.object(launcher, "launch") as launch:
            self.assertEqual(self.api.activate(failed["id"]), {"splash": "Castlevania", "refresh": False})
        launch.assert_not_called()                  # no second copy
        self.assertIs(self.api.watch, watch)        # the same copy, still watched
        self.assertIs(self.api.launching, game)
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertEqual(self.api._launch_wall, 0.0)   # processes the first launch started still count
        self.assertEqual(watch.age, 0.0)            # a fresh time limit
        self.front.assert_not_called()              # never raised from inside the page's call
        # Next tick: its window is behind GameNow, so it is brought forward straight away.
        self.tick(clock, 25.25)
        self.front.assert_called_once_with(GAME_HWND)
        # It comes forward: GameNow stays behind it. The native hide is never used.
        self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
        for now in (25.5, 25.75):
            self.tick(clock, now)
        self.assertIsNotNone(self.api._cover)
        self.assertIsNone(self.api.launching)
        self.api.window.hide.assert_not_called()
        self.assertEqual(self.js_calls("covered")[-1], "Castlevania")

    def test_local_retry_that_still_finds_no_window_asks_again_after_a_new_limit(self):
        _, state, clock, failed = self.retry_prompt()
        with mock.patch.object(launcher, "launch") as launch:
            self.api.activate(failed["id"])
            for now in (26.0, 40.0, 49.75):
                self.tick(clock, now)
            self.assertEqual(len(self.js_calls("launchFailed")), 1)   # no early second prompt
            self.tick(clock, 50.0)
            self.assertEqual(len(self.js_calls("launchFailed")), 2)
            self.assertEqual(self.js_calls("launchFailed")[-1]["title"], "Castlevania isn't showing")
            # Retry again: still the same copy.
            self.api.activate(failed["id"])
        launch.assert_not_called()
        self.api.window.hide.assert_not_called()
        self.assertTrue(state["calls"] > 0)

    def test_local_retry_while_the_game_is_closing_waits_for_the_normal_return(self):
        game, state, clock, failed = self.retry_prompt()
        state["running"] = False                    # quit just after the prompt showed
        with mock.patch.object(launcher, "launch") as launch:
            self.api.activate(failed["id"])
            for now in (25.25, 27.0, 29.5):
                self.tick(clock, now)
        launch.assert_not_called()
        self.api.window.hide.assert_not_called()
        self.assertIsNone(self.api.launching)
        self.assertFalse(self.api.hidden)
        self.assertEqual(self.js_calls("restored")[-1], game.id)

    def test_same_tile_after_back_watches_the_running_copy(self):
        game, state, clock = self.start_local_clocked()
        self.fg[0] = (555, 500, "GameNow")
        self.tick(clock, 4.0, cancel=True)          # Back: GameNow stays, still watching
        self.assertTrue(self.api._steam_ontop_deferred)
        with mock.patch.object(launcher, "launch") as launch:
            self.assertEqual(self.api.activate(game.id)["splash"], "Castlevania")
        launch.assert_not_called()
        self.assertIs(self.api.launching, game)

    def test_retry_after_nothing_was_ever_seen_starts_it_again(self):
        game, state, clock = self.start_local_clocked()
        state["running"] = False                    # it never started
        self.fg[0] = (555, 500, "GameNow")
        for now in (1.0, 20.0):
            self.tick(clock, now)
        failed = self.js_calls("launchFailed")[-1]
        self.assertIn("did not start", failed["message"])
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)) as launch, \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api.activate(failed["id"])["splash"], "Castlevania")
        launch.assert_called_once()
        self.api.window.hide.assert_not_called()

    def test_another_tile_while_underneath_starts_normally(self):
        self.retry_prompt()
        self.api.add_tile("program", r"C:\Games\Other\Other.exe", "Other")
        other = next(t for t in self.api.tiles if t.name == "Other")
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)) as launch, \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api.activate(other.id)["splash"], "Other")
        launch.assert_called_once()
        self.assertIs(self.api.active_tile, other)

    def test_already_running_local_game_is_covered_not_hidden(self):
        self.api.add_tile("program", r"C:\Games\Castlevania\Castlevania.exe", "Castlevania")
        game = next(t for t in self.api.tiles if t.name == "Castlevania")
        timers = []
        with mock.patch.object(web_app.system, "main_window", return_value=GAME_HWND), \
                mock.patch.object(web_app.system, "pid_alive", return_value=True), \
                mock.patch.object(launcher, "handoff_pids", return_value=[GAME_PID]), \
                mock.patch.object(session.threading, "Timer",
                                  side_effect=lambda _, fn, args: timers.append((fn, args)) or mock.Mock()), \
                mock.patch.object(launcher, "launch") as launch:
            self.assertEqual(self.api.activate(game.id)["splash"], "Castlevania")
            launch.assert_not_called()
            for fn, args in timers:
                fn(*args)
            self.front.assert_called_once_with(GAME_HWND)
            self.fg[0] = (GAME_HWND, GAME_PID, "Castlevania")
            self.api._launch_step(1.0, cancel=False)
            self.api._launch_step(1.3, cancel=False)
        self.assertIsNotNone(self.api._cover)
        self.api.window.hide.assert_not_called()

    def test_local_new_prompt_at_the_time_limit_stays_on_top(self):
        _, state, clock = self.start_local_clocked()
        self.fg[0] = (PROMPT, 700, "Launcher sign-in")  # not the game: an unknown prompt
        self.tops.append((PROMPT, 700, "Launcher sign-in"))
        for now in (1.0, 12.0, 25.0, 25.25, 40.0):
            self.tick(clock, now) if self.api.launching is not None else self.api._steam_ontop_step(now)
        self.front.assert_not_called()
        self.api.window.hide.assert_not_called()
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_covered)
        self.assertEqual(self.js_calls("launchFailed"), [])

    def test_local_back_stays_in_gamenow_and_never_ends_the_game(self):
        _, state, clock = self.start_local_clocked()
        # Back while the game's window is in front belongs to the game, not GameNow.
        self.fg[0] = (GAME_HWND + 5, GAME_PID, "Game window title")
        self.tick(clock, 3.0, cancel=True)
        self.assertIsNotNone(self.api.launching)
        self.assertFalse(self.api._steam_ontop_deferred)
        # Back while GameNow is in front: the launch screen goes, GameNow stays.
        self.fg[0] = (555, 500, "GameNow")
        with mock.patch.object(web_app.system, "kill_tree") as kill:
            self.tick(clock, 4.0, cancel=True)
        kill.assert_not_called()
        self.api.window.hide.assert_not_called()
        self.assertFalse(self.api.hidden)
        self.assertIsNone(self.api.launching)
        self.assertIsNone(self.js_calls("splash")[-1])
        self.assertEqual(self.js_calls("launchFailed"), [])
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertFalse(self.api.window.on_top)        # the game may still come forward
        # Recall (Back to GameNow) puts it back on top and stops watching.
        self.api._steam_ontop_step(5.0, recall=True)
        self.assertTrue(self.api.window.on_top)
        self.assertIsNone(self.api.watch)

    def test_local_diagnostics_keep_titles_and_paths_out_of_the_log(self):
        _, state, clock = self.start_local_clocked()
        lines = []
        with mock.patch.object(session.log, "write", side_effect=lines.append):
            self.fg[0] = (GAME_HWND + 5, GAME_PID, "Private window title")
            for now in (1.0, 1.25, 1.5, 25.0):
                self.tick(clock, now)
        text = "\n".join(lines)
        self.assertNotIn("Private window title", text)
        self.assertNotIn("C:\\Games", text)
        self.assertIn("not an Alt+Tab window", text)
        self.assertIn("fallback: stay underneath", text)
        self.assertEqual(sum(line.startswith("launch: front check") for line in lines), 1)   # change-only

    def test_steam_deferred_state_never_takes_controller_modes(self):
        self.api.active_tile = self.tile
        self.api._steam_ontop_deferred = self.api._steam_covered = True
        self.assertFalse(self.api._controls_game())

    def test_non_steam_app_that_closes_before_its_window_returns_to_gamenow(self):
        game, watch = self.start_local()
        watch.poll.return_value = True              # seen, then gone for the grace period
        self.api._launch_step(5.0, cancel=False)
        self.api.window.hide.assert_not_called()
        self.assertFalse(self.api.hidden)
        self.assertIsNone(self.api.launching)
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.js_calls("restored")[-1], game.id)

    def test_steam_logs_and_cover_values_are_unchanged(self):
        self.start_and_confirm()
        self.assertEqual(self.api._cover.appid, 1234)



# --- Issue #24 Stage B: a faster return once a Steam game has verifiably exited ------------

class ExitConfirmedTests(unittest.TestCase):
    own = {500}

    def decide(self, c=None, window="gone", process=False, app=0, folder=True,
               front=(500, "Chrome_WidgetWin_1")):
        calls = []

        def probe(name, value):
            def call():
                calls.append(name)
                return value
            return call
        result = steamcover.exit_confirmed(c or cover(), window, probe("process", process),
                                           probe("steam", app), probe("folder", folder),
                                           probe("front", front), self.own)
        return result, calls

    def test_every_check_has_to_agree(self):
        self.assertEqual(self.decide()[0], (True, "GameNow in front"))
        self.assertEqual(self.decide(front=(600, "Shell_TrayWnd"))[0], (True, "desktop in front"))
        self.assertEqual(self.decide(c=cover(appid=0))[0], (False, "not a Steam game"))
        for window in ("visible", "hidden", "minimized", None):
            self.assertEqual(self.decide(window=window)[0], (False, "game window still there"), window)
        for process in (True, None):
            self.assertEqual(self.decide(process=process)[0], (False, "game process not confirmed ended"))
        self.assertEqual(self.decide(app=None)[0], (False, "Steam status unreadable"))
        self.assertEqual(self.decide(app=1234)[0], (False, "Steam still reports the game"))
        for folder in (False, None):
            self.assertEqual(self.decide(folder=folder)[0], (False, "game folder not confirmed clear"))

    def test_only_gamenow_or_the_desktop_in_front(self):
        for front in ((0, None), (650, "SDL_app"), (650, None), (700, "#32770")):
            self.assertEqual(self.decide(front=front)[0], (False, "another window in front"), front)

    def test_costly_checks_wait_for_the_window_to_go(self):
        _, calls = self.decide(window="visible")
        self.assertEqual(calls, [])
        _, calls = self.decide(app=1234)
        self.assertEqual(calls, ["process", "steam"])
        _, calls = self.decide()
        self.assertEqual(calls, ["process", "steam", "folder", "front"])

    def test_steam_running_app_never_reads_a_failure_as_no_game(self):
        from gamenow import win
        with mock.patch.object(win, "_steam_reg_value", return_value=None):
            self.assertIsNone(win.steam_running_app())
        with mock.patch.object(win, "_steam_reg_value", return_value=0):
            self.assertEqual(win.steam_running_app(), 0)
        with mock.patch.object(win, "_steam_reg_value", return_value=1145360):
            self.assertEqual(win.steam_running_app(), 1145360)

    def test_timing_reports_the_confirmed_exit(self):
        t = steamcover.Timing(0.0)
        t.mark("exit_confirmed", 2.5)
        self.assertIn("exit_confirmed 2.50", t.summary())


class FastReturnSessionTests(unittest.TestCase):
    """The Steam cover with every exit signal faked, from game window loss to return."""

    setUp = CoverSessionTests.setUp
    js_calls = CoverSessionTests.js_calls
    start_and_confirm = CoverSessionTests.start_and_confirm

    def confirm_ready(self, watch=None):
        """Start a Steam game whose install folder is known, then let it quit: window gone,
        process ended, Steam's flag cleared, folder clear, GameNow in front. RunWatch is
        still inside its grace (poll() is False)."""
        self.folder = [True]
        self.steam_app = [0]
        patch = mock.patch.object(session.win, "steam_running_app", side_effect=lambda: self.steam_app[0])
        patch.start()
        self.addCleanup(patch.stop)
        watch = self.start_and_confirm()
        self.api._cover.folder_clear = lambda: self.folder[0]
        self.assertEqual(self.api._cover.game_started_at, 123.0)
        web_app.system.window_state.return_value = "gone"
        web_app.system.pid_state.return_value = False
        self.fg[0] = (555, 500, "GameNow")
        return watch

    def test_verified_exit_returns_without_the_grace(self):
        logs = []
        watch = self.confirm_ready()
        with mock.patch.object(session.log, "write", side_effect=logs.append):
            self.api._cover_step(5.0)
            self.assertIsNotNone(self.api._cover)       # one sample is not enough
            self.front.assert_not_called()
            with mock.patch.object(session.time, "monotonic", return_value=5.3):
                self.api._cover_step(5.25)
        self.assertFalse(watch.poll.return_value)       # RunWatch never finished its grace
        self.assertIsNone(self.api._cover)
        self.assertFalse(self.api.hidden)
        self.assertEqual(self.api.session_state, "idle")
        self.front.assert_called_once_with(555)
        self.assertTrue(self.api.window.on_top)
        self.api.window.show.assert_not_called()
        self.assertEqual(self.js_calls("restored"), ["steam-1234"])
        self.assertEqual(self.js_calls("covered"), ["Fixture Game", None])
        web_app.system.pid_state.assert_called_with(GAME_PID, started_at=123.0)
        self.assertTrue(any("exit confirmed (GameNow in front)" in line for line in logs))
        summary = next(line for line in logs if line.startswith("steam return timing"))
        self.assertIn("exit_confirmed 3.95", summary)   # handoff was at 1.3
        for line in logs:
            self.assertNotIn("Fixture Game", line)

    def test_desktop_in_front_also_counts(self):
        self.confirm_ready()
        self.fg[0] = (6, 600, "")
        self.classes[6] = "WorkerW"
        self.api._cover_step(5.0)
        self.api._cover_step(5.25)
        self.assertIsNone(self.api._cover)

    def test_real_runwatch_grace_is_skipped_only_on_a_verified_exit(self):
        clock = [0.0]
        running = [True]
        self.confirm_ready()
        self.api.watch = launcher.RunWatch(lambda: running[0], 120.0, clock=lambda: clock[0])
        self.steam_app[0] = 1234
        web_app.system.window_state.return_value = "visible"
        web_app.system.pid_state.return_value = True
        self.api._cover_step(0.0)
        running[0] = False                              # the game quits at 1.0
        web_app.system.window_state.return_value = "gone"
        for t in (1.0, 1.25, 1.5, 1.75):
            clock[0] = t
            self.api._cover_step(t)
        self.assertIsNotNone(self.api._cover)           # process and Steam not done yet
        web_app.system.pid_state.return_value = False
        self.steam_app[0] = 0                           # Steam clears its flag at 2.0
        for t in (2.0, 2.25):
            clock[0] = t
            self.api._cover_step(t)
        self.assertIsNone(self.api._cover)              # 2.25 s, not 5.0 s
        self.assertEqual(self.front.call_count, 1)

    def test_any_uncertain_signal_keeps_the_usual_wait(self):
        cases = {
            "Steam still reports the game": lambda: self.steam_app.__setitem__(0, 1234),
            "Steam unreadable": lambda: self.steam_app.__setitem__(0, None),
            "process alive": lambda: setattr(web_app.system.pid_state, "return_value", True),
            "process unreadable": lambda: setattr(web_app.system.pid_state, "return_value", None),
            "folder busy (relaunch)": lambda: self.folder.__setitem__(0, False),
            "folder scan failed": lambda: self.folder.__setitem__(0, None),
            "window hidden": lambda: setattr(web_app.system.window_state, "return_value", "hidden"),
            "window minimized": lambda: setattr(web_app.system.window_state, "return_value", "minimized"),
            "Steam prompt in front": lambda: self.fg.__setitem__(0, (PROMPT, 650, "Steam Cloud")),
            "Steam library in front": lambda: self.fg.__setitem__(0, (STEAM_LIBRARY, 650, "Steam")),
            "nothing in front": lambda: self.fg.__setitem__(0, (0, 0, "")),
        }
        for name, spoil in cases.items():
            with self.subTest(name):
                self.js.clear()
                self.api.hidden, self.api.watch, self.api._cover = False, None, None
                self.api.window = mock.Mock(on_top=True)
                watch = self.confirm_ready()
                spoil()
                for t in (5.0, 5.25, 5.5, 5.75, 6.0):
                    self.api._cover_step(t)
                self.assertIsNotNone(self.api._cover)
                self.assertFalse(self.api._cover.ended)
                self.assertEqual(self.js_calls("restored"), [])
                self.assertTrue(watch.poll.called)

    def test_unknown_folder_or_process_identity_keeps_the_usual_wait(self):
        for field, value in (("folder_clear", None), ("game_started_at", None)):
            with self.subTest(field):
                self.api.hidden, self.api.watch, self.api._cover = False, None, None
                self.api.window = mock.Mock(on_top=True)
                self.confirm_ready()
                setattr(self.api._cover, field, value)
                for t in (5.0, 5.25, 5.5):
                    self.api._cover_step(t)
                self.assertIsNotNone(self.api._cover)
                self.assertFalse(self.api._cover.ended)

    def test_confirmations_must_be_in_a_row(self):
        self.confirm_ready()
        self.api._cover_step(5.0)
        self.folder[0] = False                          # the game started again from its folder
        self.api._cover_step(5.25)
        self.folder[0] = True
        self.api._cover_step(5.5)
        self.assertIsNotNone(self.api._cover)
        self.api._cover_step(5.75)
        self.assertIsNone(self.api._cover)

    def test_check_errors_keep_the_usual_wait_and_the_normal_return(self):
        watch = self.confirm_ready()
        web_app.system.pid_state.side_effect = OSError("denied")
        for t in (5.0, 5.25, 5.5):
            self.api._cover_step(t)
        self.assertIsNotNone(self.api._cover)
        self.end_game_normally(watch)
        self.assertIsNone(self.api._cover)
        self.assertEqual(self.js_calls("restored"), ["steam-1234"])

    def end_game_normally(self, watch):
        watch.poll.return_value = True
        self.api._cover_step(9.0)

    def test_games_outside_steam_keep_their_exit_wait(self):
        self.confirm_ready()
        self.api._cover.steam_early_focus = False       # what a non-Steam cover looks like (#42)
        self.api._cover.appid = 0
        for t in (5.0, 5.25, 5.5):
            self.api._cover_step(t)
        self.assertIsNotNone(self.api._cover)
        self.assertFalse(self.api._cover.ended)


class RealOwnershipFlowTests(unittest.TestCase):
    """End-to-end session & input-loop tests using real `_pids()` over `own_pids_from`."""

    ME_EXE = r"C:\Program Files\GameNow\GameNow.exe"
    CHILD_PID = 600
    CHILD_HWND = 6001
    STEAM_PID = 700
    STEAM_GAME_PID = 701
    STEAM_GAME_HWND = 7011
    EDGE_PID = 800
    EDGE_HWND = 8001

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.js = []
        self.api._run_js = self.js.append
        self.api.window = mock.Mock(on_top=True)
        self.me_pid = web_app.os.getpid() if hasattr(web_app, "os") else __import__("os").getpid()
        self.fg = (10, self.me_pid, "GameNow")
        self.tops = [(self.CHILD_HWND, self.CHILD_PID, "VacuumTube")]
        self.procs = [
            {"pid": 510, "ppid": self.me_pid, "name": "msedgewebview2.exe", "exe": "msedgewebview2.exe", "create_time": 102.0},
            {"pid": self.CHILD_PID, "ppid": self.me_pid, "name": "VacuumTube.exe", "exe": r"C:\Apps\VacuumTube\VacuumTube.exe", "create_time": 110.0},
            {"pid": self.STEAM_PID, "ppid": self.me_pid, "name": "steam.exe", "exe": r"C:\Steam\steam.exe", "create_time": 110.0},
            {"pid": self.STEAM_GAME_PID, "ppid": self.STEAM_PID, "name": "Hades.exe", "exe": r"C:\Steam\Hades.exe", "create_time": 112.0},
            {"pid": self.EDGE_PID, "ppid": self.me_pid, "name": "msedge.exe", "exe": r"C:\Edge\msedge.exe", "create_time": 110.0},
        ]
        self.api._hwnd = lambda _title: 10
        patches = [
            mock.patch.object(web_app.system, "own_pid_identities",
                              side_effect=lambda **_kw: web_app.system.own_pid_identities_from(
                                  self.me_pid, self.ME_EXE, 101.0, None, self.procs)),
            mock.patch.object(web_app.system, "own_pids",
                              side_effect=lambda **_kw: web_app.system.own_pids_from(
                                  self.me_pid, self.ME_EXE, 101.0, None, self.procs)),
            mock.patch.object(web_app.system, "foreground", side_effect=lambda: self.fg),
            mock.patch.object(web_app.system, "top_windows", side_effect=lambda: list(self.tops)),
            mock.patch.object(web_app.system, "window_state", return_value="visible"),
            mock.patch.object(web_app.system, "window_class", return_value="Chrome_WidgetWin_1"),
            mock.patch.object(web_app.system, "top_of_screen", return_value=None),
            mock.patch.object(web_app.system, "process_started_at", return_value=110.0),
            mock.patch.object(web_app.system, "pid_state", return_value=True),
            mock.patch.object(web_app.system, "force_foreground"),
            mock.patch.object(web_app.system, "allow_any_foreground"),
            mock.patch.object(session.threading, "Thread"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def _run_loop(self, frames):
        from gamenow import win
        from gamenow.services import inputloop
        emitted = []
        seq = iter(frames)

        def read():
            frame = next(seq, None)
            if frame is None:
                self.api._shutdown.set()
                return win.Pad(0, 0, 0)
            if callable(frame):
                frame = frame()
            return frame if isinstance(frame, win.Pad) else win.Pad(frame, 0, 0)

        ctrl = mock.Mock(read=read, connected=1, guide=False)
        self.api._emit = emitted.append
        ticks = [0.0]

        def mono():
            ticks[0] += 0.016
            return ticks[0]

        with mock.patch.object(inputloop.gamepads.Controllers, "open", return_value=ctrl), \
                mock.patch.object(inputloop.time, "sleep"), \
                mock.patch.object(inputloop.time, "monotonic", side_effect=mono):
            self.api._input_loop()
        return emitted

    def test_spawned_program_child_is_not_gamenow_and_blocks_dual_input(self):
        self.api.add_tile("program", r"C:\Apps\VacuumTube\VacuumTube.exe", "VacuumTube")
        yt = next(t for t in self.api.tiles if t.name == "VacuumTube")
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)), \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api.activate(yt.id)["splash"], "VacuumTube")
        self.api.watch = mock.Mock(seen=True, running=True, age=3.0)
        self.api.watch.poll.return_value = False
        self.fg = (self.CHILD_HWND, self.CHILD_PID, "VacuumTube")
        self.assertFalse(self.api._gamenow_in_front())
        with mock.patch.object(launcher, "handoff_pids", return_value=[self.CHILD_PID]):
            # Back pressed while VacuumTube is in front does not dismiss the splash.
            self.api._launch_step(1.0, cancel=True)
            self.assertIsNotNone(self.api.launching)
            self.api._launch_step(1.0, cancel=False)
            self.assertEqual(self.api._front_reason, "game window in front")
            self.assertIsNone(self.api._cover)
            self.api._launch_step(1.3, cancel=False)
        web_app.system.force_foreground.assert_not_called()
        self.assertTrue(self.api.hidden)
        self.assertIsNotNone(self.api._cover)
        from gamenow import win
        emitted = self._run_loop([0, win.BUTTON["a"], 0, win.BUTTON["down"], 0])
        self.assertEqual(emitted, [])

    def test_deferred_25s_timeout_with_child_in_front_blocks_input_between_polls(self):
        from gamenow import win
        self.api.add_tile("program", r"C:\Apps\VacuumTube\VacuumTube.exe", "VacuumTube")
        yt = next(t for t in self.api.tiles if t.name == "VacuumTube")
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)), \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.api.activate(yt.id)
        self.api._local_underneath(yt)
        self.fg = (self.CHILD_HWND, self.CHILD_PID, "VacuumTube")
        # Even when deferred started while GameNow was briefly in front and fg flips
        # between watch polls (dt=0.016 < WATCH_EVERY=0.25), A and Start are blocked.
        self.fg = (10, self.me_pid, "GameNow")
        self.api._steam_covered = False

        def flip_to_child():
            self.fg = (self.CHILD_HWND, self.CHILD_PID, "VacuumTube")
            return win.BUTTON["a"]

        emitted = self._run_loop([0, flip_to_child, 0, win.BUTTON["start"], 0])
        self.assertEqual(emitted, [])
        self.assertTrue(self.api._steam_covered)

    def test_late_transition_in_steam_ontop_step_blocks_same_tick_input(self):
        from gamenow import win
        self.api.add_tile("program", r"C:\Apps\VacuumTube\VacuumTube.exe", "VacuumTube")
        yt = next(t for t in self.api.tiles if t.name == "VacuumTube")
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)), \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.api.activate(yt.id)
        self.api._local_underneath(yt)
        self.fg = (10, self.me_pid, "GameNow")
        self.api._steam_covered = False
        self.api.watch = mock.Mock()
        self.api.watch.poll.return_value = False

        def late_cover(_now, recall=False):
            self.api._cover_game(yt, self.CHILD_HWND, self.CHILD_PID, 1.0)

        with mock.patch.object(self.api, "_steam_ontop_step", side_effect=late_cover):
            emitted = self._run_loop([win.BUTTON["a"], 0])
        self.assertTrue(self.api.hidden)
        self.assertEqual(emitted, [])

    def test_held_stick_or_trigger_across_return_is_consumed_until_neutral(self):
        from gamenow import win
        self.api.hidden = True
        self.api.watch = mock.Mock()
        self.api.watch.poll.return_value = False
        held_stick = win.Pad(0, 0.9, 0.0)
        held_trigger = win.Pad(0, 0.0, 0.0, lt=0.9)

        def return_to_gamenow():
            self.api.hidden = False
            return held_stick

        emitted = self._run_loop([
            win.Pad(0, 0, 0),
            return_to_gamenow,
            held_stick,
            held_trigger,
            win.Pad(0, 0, 0),
            win.Pad(win.BUTTON["a"], 0, 0),
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, ["a"])

    def test_steam_cold_start_grandchild_is_covered_not_treated_as_gamenow(self):
        tile = config.Tile(config.STEAM, "Hades", "1145360", id="steam-1145360")
        self.api.tiles.append(tile)
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 120.0)):
            self.api.activate(tile.id)
        self.api.watch = mock.Mock(seen=True, age=2.0)
        self.api.watch.poll.return_value = False
        self.fg = (self.STEAM_GAME_HWND, self.STEAM_GAME_PID, "Hades")
        self.tops = [(self.STEAM_GAME_HWND, self.STEAM_GAME_PID, "Hades")]
        with mock.patch.object(launcher, "running_pids", return_value=[self.STEAM_GAME_PID]):
            self.api._launch_step(1.0, cancel=False)
            self.api._launch_step(1.3, cancel=False)
        self.assertTrue(self.api.hidden)
        self.assertEqual(self.api._cover.game_pid, self.STEAM_GAME_PID)
        ok, reason = steamcover.focus_decision(
            self.STEAM_GAME_HWND, self.STEAM_GAME_PID, "SDL_app", self.api._pids(), self.api._cover, 5.0
        )
        self.assertFalse(ok)
        self.assertNotEqual(reason, "GameNow in front")

    def test_edge_tv_child_triggers_other_in_front_splash_hide(self):
        with mock.patch.object(launcher, "edge_path", return_value=r"C:\Edge\msedge.exe"), \
                mock.patch.object(launcher, "launch", return_value=(lambda: True, 30.0)), \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.api.activate("stock-youtube")
        self.fg = (self.EDGE_HWND, self.EDGE_PID, "YouTube")
        self.api._launch_step(0.5, cancel=False)
        self.assertTrue(self.api.hidden)

    def test_return_from_hidden_consumes_first_frame_combo_releases_and_right_stick(self):
        from gamenow import win
        # Release LB/RB/View on the very first visible frame -> must NOT emit lb/rb/view.
        for btn_name in ("lb", "rb", "back"):
            with self.subTest(button=btn_name):
                self.api._shutdown.clear()
                self.api.hidden = True
                self.fg = (10, self.me_pid, "GameNow")
                held = win.Pad(win.BUTTON[btn_name], 0, 0)

                def release_on_visible():
                    self.api.hidden = False
                    return win.Pad(0, 0, 0)

                emitted = self._run_loop([
                    held,
                    release_on_visible,
                    win.Pad(0, 0, 0),
                    win.Pad(win.BUTTON["a"], 0, 0),
                    win.Pad(0, 0, 0),
                ])
                self.assertEqual(emitted, ["a"])

        # Right stick deflection also counts as non-neutral and keeps input held until neutral.
        self.api._shutdown.clear()
        self.api.hidden = True
        self.fg = (10, self.me_pid, "GameNow")

        def return_with_right_stick():
            self.api.hidden = False
            return win.Pad(0, 0, 0, rx=0.9, ry=0.0)

        emitted = self._run_loop([
            win.Pad(0, 0, 0, rx=0.9),
            return_with_right_stick,
            win.Pad(win.BUTTON["a"], 0, 0, rx=0.9),
            win.Pad(0, 0, 0),
            win.Pad(win.BUTTON["b"], 0, 0),
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, ["b"])

    def test_deferred_program_keys_mode_releases_mapper_without_forwarding_on_focus_return(self):
        from gamenow import padmodes, win
        tile = config.Tile(config.PROGRAM, "Custom", r"C:\Apps\Custom.exe", id="local-custom")
        self.api.tiles.append(tile)
        self.api.item_state.set_pad_mode(tile.id, padmodes.KEYS)
        self.api.active_tile = tile
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = True
        self.fg = (self.CHILD_HWND, self.CHILD_PID, "Custom")
        applied = []
        self.api._apply_pad_actions = applied.extend

        def focus_back_with_a():
            self.fg = (10, self.me_pid, "GameNow")
            return win.Pad(win.BUTTON["a"], 0, 0)

        emitted = self._run_loop([
            win.Pad(0, 0, 0),
            focus_back_with_a,
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, [])
        self.assertNotIn(("tap", "enter"), applied)

    def test_restore_inside_hidden_loop_releases_mapper_without_stepping_it(self):
        from gamenow import padmodes, win
        tile = config.Tile(config.PROGRAM, "Custom", r"C:\Apps\Custom.exe", id="local-custom")
        self.api.tiles.append(tile)
        self.api.item_state.set_pad_mode(tile.id, padmodes.KEYS)
        self.api.active_tile = tile
        self.api.hidden = True
        self.fg = (self.CHILD_HWND, self.CHILD_PID, "Custom")
        applied = []
        self.api._apply_pad_actions = applied.extend

        def trigger_recall_with_a():
            self.api.recall.consume = lambda: True
            return win.Pad(win.BUTTON["a"], 0, 0)

        self.api.recall.consume = lambda: False
        emitted = self._run_loop([
            win.Pad(0, 0, 0),
            trigger_recall_with_a,
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, [])
        self.assertNotIn(("tap", "enter"), applied)

    def test_deferred_local_exit_with_foreign_prompt_stays_underneath(self):
        tile = config.Tile(config.PROGRAM, "VacuumTube", r"C:\Apps\VacuumTube\VacuumTube.exe", id="stock-youtube")
        self.api.active_tile = tile
        self.api._focus_after = "recent:stock-youtube"
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = True
        self.api._steam_splash_lowered = True
        self.api.window = mock.Mock(on_top=False)
        self.api.watch = mock.Mock(seen=True, running=False, played=12.0)
        self.api.watch.poll.return_value = True
        self.fg = (999, 8888, "Foreign Prompt")
        with mock.patch.object(web_app.system, "window_class", return_value="#32770"):
            self.api._steam_ontop_step(5.0)
        web_app.system.force_foreground.assert_not_called()
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertTrue(self.api._steam_covered)
        self.assertIsNone(self.api.watch)
        self.assertEqual(self.api._focus_after, "recent:stock-youtube")
        # Once GameNow comes back in front, always-on-top restores and origin is focused.
        self.fg = (10, self.me_pid, "GameNow")
        self.api._steam_ontop_step(6.0)
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertTrue(self.api.window.on_top)

    def test_deferred_local_exit_blank_settle_interrupt_shell_and_play_recorded_once(self):
        tile = config.Tile(config.PROGRAM, "VacuumTube", r"C:\Apps\VacuumTube\VacuumTube.exe", id="stock-youtube")
        self.api.active_tile = tile
        self.api._focus_after = "recent:stock-youtube"
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = True
        self.api._steam_splash_lowered = True
        self.api.window = mock.Mock(on_top=False)
        self.api.watch = mock.Mock(seen=True, running=False, played=42.0)
        self.api.watch.poll.return_value = True
        self.fg = (0, 0, "")
        with mock.patch.object(self.api, "_record_play") as rec:
            # Exit tick at t=10.0: records play once, starts post-exit blank timer, stays underneath.
            self._step(10.0)
            self.assertEqual(rec.call_count, 1)
            self.assertTrue(self.api._steam_ontop_deferred)
            self.assertTrue(self.api._steam_covered)
            self.assertTrue(self.api._deferred_return_pending)
            self.assertEqual(self.api._focus_after, "recent:stock-youtube")
            web_app.system.force_foreground.assert_not_called()
            # Before BLANK_SETTLE (1.0s): stays underneath with input blocked.
            self._step(10.25)
            self._step(10.95)
            self.assertTrue(self.api._steam_ontop_deferred)
            self.assertTrue(self.api._steam_covered)
            web_app.system.force_foreground.assert_not_called()
            # Prompt interrupts the blank window and resets blank settling.
            self.fg = (999, 8888, "Foreign Prompt")
            with mock.patch.object(web_app.system, "window_class", return_value="#32770"):
                self._step(11.05)
            self.assertIsNone(self.api._deferred_empty_since)
            self.assertTrue(self.api._steam_ontop_deferred)
            # Unreadable foreground also resets blank settling.
            self.fg = (0, 0, "")
            self._step(11.2)
            with mock.patch.object(web_app.system, "foreground", side_effect=OSError("no desktop")):
                self._step(11.5)
            self.assertIsNone(self.api._deferred_empty_since)
            # Continuous blank from 12.0 -> 12.9 stays underneath, 13.05 (>= 1.0s) restores once.
            self.fg = (0, 0, "")
            self._step(12.0)
            self._step(12.9)
            self.assertTrue(self.api._steam_ontop_deferred)
            web_app.system.force_foreground.assert_not_called()
            self._step(13.05)
            self.assertFalse(self.api._steam_ontop_deferred)
            self.assertFalse(self.api._steam_covered)
            self.assertFalse(self.api._deferred_return_pending)
            self.assertTrue(self.api.window.on_top)
            web_app.system.force_foreground.assert_called_once_with(10)
            self.assertEqual(rec.call_count, 1)
            self.assertTrue(any('restored("recent:stock-youtube")' in call for call in self.js))

        # Desktop shell window after blank exit tick also completes pending return cleanly.
        web_app.system.force_foreground.reset_mock()
        self.api.active_tile = tile
        self.api._focus_after = "recent:stock-youtube"
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = True
        self.api._steam_splash_lowered = True
        self.api.window = mock.Mock(on_top=False)
        self.api.watch = mock.Mock(seen=True, running=False, played=15.0)
        self.api.watch.poll.return_value = True
        self.fg = (0, 0, "")
        self.api._steam_ontop_step(20.0)
        self.assertTrue(self.api._deferred_return_pending)
        self.fg = (444, 1234, "Program Manager")
        with mock.patch.object(web_app.system, "window_class", return_value="Progman"):
            self.api._steam_ontop_step(20.3)
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertTrue(self.api.window.on_top)
        web_app.system.force_foreground.assert_called_once_with(10)

    def _step(self, now):
        """One input-loop frame: the watch step, then the per-frame deferred observation."""
        self.api._steam_ontop_step(now)
        if self.api._steam_ontop_deferred:
            self.api._deferred_observe(now)

    def _seen_local_exit(self, played=42.0):
        tile = config.Tile(config.PROGRAM, "VacuumTube", r"C:\Apps\VacuumTube\VacuumTube.exe", id="stock-youtube")
        self.api.active_tile = tile
        self.api._focus_after = "recent:stock-youtube"
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = True
        self.api._steam_splash_lowered = True
        self.api.window = mock.Mock(on_top=False)
        self.api.watch = mock.Mock(seen=True, running=False, played=played)
        self.api.watch.poll.return_value = True
        return tile

    def test_slow_exit_poll_never_precharges_the_blank_interval(self):
        self._seen_local_exit()
        self.fg = (0, 0, "")
        with mock.patch.object(self.api, "_record_play"):
            # The tick began at 10.0 but its slow poll only finished around 11.25.
            self.api._steam_ontop_step(10.0)
            self.assertTrue(self.api._deferred_return_pending)
            self.assertIsNone(self.api._deferred_empty_since)
            # The first blank observed AFTER exit detection starts the interval, not 10.0.
            self.api._deferred_observe(11.26)
            self.assertEqual(self.api._deferred_empty_since, 11.26)
            self.api._steam_ontop_step(11.27)
            web_app.system.force_foreground.assert_not_called()
            self.api._steam_ontop_step(12.2)
            web_app.system.force_foreground.assert_not_called()
            self.api._steam_ontop_step(12.27)
        web_app.system.force_foreground.assert_called_once_with(10)
        self.assertFalse(self.api._deferred_return_pending)

    def test_between_poll_observations_reset_the_blank_interval(self):
        self.api._deferred_return_pending = True
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = True
        self.api.window = mock.Mock(on_top=False)
        self.fg = (0, 0, "")
        self.assertFalse(self.api._deferred_observe(1.0))
        self.assertEqual(self.api._deferred_empty_since, 1.0)
        # A foreign prompt seen between watch polls clears the interval.
        self.fg = (999, 8888, "Foreign Prompt")
        self.assertFalse(self.api._deferred_observe(1.5))
        self.assertIsNone(self.api._deferred_empty_since)
        # So does an unreadable foreground.
        self.fg = (0, 0, "")
        self.api._deferred_observe(2.0)
        self.assertEqual(self.api._deferred_empty_since, 2.0)
        with mock.patch.object(web_app.system, "foreground", side_effect=OSError("no desktop")):
            self.assertFalse(self.api._deferred_observe(2.5))
        self.assertIsNone(self.api._deferred_empty_since)
        # Only a continuous blank counts: 3.0 -> 4.0 returns once, 3.99 does not.
        self.api._deferred_observe(3.0)
        self.api._steam_ontop_step(3.99)
        web_app.system.force_foreground.assert_not_called()
        self.api._steam_ontop_step(4.0)
        web_app.system.force_foreground.assert_called_once_with(10)

    def test_controller_loop_between_polls_clears_blank_interval_on_foreign_prompt(self):
        from gamenow import win
        self._seen_local_exit()
        self.api._deferred_return_pending = True
        self.api.active_tile = self.api.watch = None
        self.fg = (0, 0, "")
        seen = {}

        def prompt_appears():
            seen["before"] = self.api._deferred_empty_since
            self.fg = (999, 8888, "Foreign Prompt")
            return win.Pad(0, 0, 0)

        self._run_loop([win.Pad(0, 0, 0), win.Pad(0, 0, 0), win.Pad(0, 0, 0), prompt_appears,
                        win.Pad(0, 0, 0)])
        self.assertIsNotNone(seen["before"])
        self.assertIsNone(self.api._deferred_empty_since)
        web_app.system.force_foreground.assert_not_called()

    def test_deferred_return_logs_only_after_the_transition(self):
        order = []
        web_app.system.force_foreground.side_effect = lambda _h: order.append("force")
        self.api._run_js = lambda js: order.append("restored" if "restored(" in js else "js")

        def log_write(msg):
            if "returning to GameNow" in msg or "settled" in msg or "in front again" in msg:
                order.append("log")
        with mock.patch.object(session.log, "write", side_effect=log_write), \
                mock.patch.object(self.api, "_record_play"):
            # Seen exit with GameNow already in front.
            self._seen_local_exit()
            self.fg = (10, self.me_pid, "GameNow")
            self.api._steam_ontop_step(5.0)
            self.assertEqual(order[-1], "log")
            self.assertIn("force", order)
            self.assertLess(order.index("force"), order.index("log"))
            # Settled blank return.
            order.clear()
            self._seen_local_exit()
            self.fg = (0, 0, "")
            self._step(20.0)
            self._step(20.1)
            self._step(21.2)
            self.assertLess(order.index("force"), order.index("log"))
            # Never-seen exit: selection is announced before the log line.
            order.clear()
            self._seen_local_exit()
            self.api.watch = None
            self.api._deferred_return_pending = False
            self.fg = (10, self.me_pid, "GameNow")
            self.api._steam_ontop_step(30.0)
            self.assertLess(order.index("restored"), order.index("log"))

    def test_recall_after_a_pending_seen_exit_selects_the_origin_once_without_new_play(self):
        self.api.watch = self.api.active_tile = None
        self.api._steam_ontop_deferred = True
        self.api._deferred_return_pending = True
        self.api._focus_after = "recent:stock-youtube"
        self.api.window = mock.Mock(on_top=False)
        with mock.patch.object(self.api, "_record_play") as rec:
            self.api._steam_ontop_step(5.0, recall=True)
        rec.assert_not_called()
        self.assertFalse(self.api._deferred_return_pending)
        self.assertIsNone(self.api._focus_after)
        web_app.system.force_foreground.assert_called_once_with(10)
        self.assertEqual(sum('restored("recent:stock-youtube")' in call for call in self.js), 1)

    def test_prompt_seen_by_the_only_read_blocks_the_press_even_if_later_reads_show_gamenow(self):
        from gamenow import win
        self._seen_local_exit()
        # A deferred local watch is still running and GameNow is in front between watch polls.
        self.api.watch = mock.Mock(seen=True, running=True, played=3.0)
        self.api.watch.poll.return_value = False
        self.fg = (10, self.me_pid, "GameNow")
        script = []

        def foreground():
            return script.pop(0) if script else self.fg

        def press_a_over_a_flickering_prompt():
            script[:] = [(999, 8888, "Foreign Prompt")]   # the single read this frame sees a prompt
            return win.Pad(win.BUTTON["a"], 0, 0)

        with mock.patch.object(web_app.system, "foreground", side_effect=foreground):
            emitted = self._run_loop([win.Pad(0, 0, 0), win.Pad(0, 0, 0), win.Pad(0, 0, 0),
                                      press_a_over_a_flickering_prompt,
                                      win.Pad(win.BUTTON["a"], 0, 0),   # still held after GameNow is back
                                      win.Pad(0, 0, 0),
                                      win.Pad(win.BUTTON["a"], 0, 0),   # a fresh press is delivered
                                      win.Pad(0, 0, 0)])
        self.assertEqual(emitted, ["a"])

    def test_watch_tick_with_slow_lookup_never_backdates_the_blank_interval(self):
        self._seen_local_exit()
        self.api._deferred_return_pending = True
        self.api.active_tile = self.api.watch = None
        self.fg = (999, 8888, "Foreign Prompt")
        real_hwnd = self.api._hwnd

        def slow_lookup(title):
            self.fg = (0, 0, "")    # the prompt goes away while the lookup is slow
            return real_hwnd(title)
        self.api._hwnd = slow_lookup
        with mock.patch.object(web_app.system, "window_class", return_value="#32770"):
            self.api._steam_ontop_step(0.256)
        self.assertIsNone(self.api._deferred_empty_since)   # the tick did not start it
        self.api._deferred_observe(1.5)                     # first blank actually observed
        self.api._steam_ontop_step(1.52)
        web_app.system.force_foreground.assert_not_called()
        self.api._steam_ontop_step(2.5)
        web_app.system.force_foreground.assert_called_once_with(10)

    def test_dismissing_the_menu_while_deferred_does_not_raise_gamenow_over_a_prompt(self):
        self._seen_local_exit()
        self.api._deferred_return_pending = True
        self.api.active_tile = self.api.watch = None
        self.api.menu_open = True
        self.api._inline_menu = False
        self.api.menu = mock.Mock()
        self.api._menu_target = (999, 8888, "Foreign Prompt", )
        with mock.patch.object(self.api, "_menu_js"), \
                mock.patch.object(web_app.system, "set_taskbar_visible"):
            self.api._menu_do("dismiss")
        web_app.system.force_foreground.assert_called_once_with(999)   # the prompt keeps its input
        self.assertTrue(self.api._deferred_return_pending)
        self.assertEqual([c for c in self.js if "restored(" in c], [])

    def test_explicit_home_and_automatic_return_restore_once(self):
        self._seen_local_exit()
        self.api._deferred_return_pending = True
        self.api.active_tile = self.api.watch = None
        self.fg = (0, 0, "")
        self.api._deferred_empty_since = 1.0
        real_check = self.api._check_deferred_return
        restores = []

        def check_then_home(now, **kw):
            result = real_check(now, **kw)
            # Back to GameNow lands while the automatic path is between its check and its restore.
            self.api._steam_ontop_step(now, recall=True)
            return result
        with mock.patch.object(self.api, "_check_deferred_return", side_effect=check_then_home), \
                mock.patch.object(self.api, "_restore", side_effect=lambda **_k: restores.append(1)):
            self.api._steam_ontop_step(2.5)
        self.assertEqual(len(restores), 1)
        self.assertFalse(self.api._deferred_return_pending)

    def test_watch_tick_that_rejects_a_prompt_keeps_input_blocked_for_the_whole_frame(self):
        from gamenow import win
        self._seen_local_exit()
        self.api.watch = mock.Mock(seen=True, running=True, played=3.0)
        self.api.watch.poll.return_value = False
        self.fg = (10, self.me_pid, "GameNow")
        script = [(999, 8888, "Foreign Prompt")]   # only the watch tick's first read sees the prompt

        def foreground():
            return script.pop(0) if script else self.fg

        with mock.patch.object(web_app.system, "foreground", side_effect=foreground):
            emitted = self._run_loop([win.Pad(win.BUTTON["a"], 0, 0),   # poll frame: dismisses the prompt
                                      win.Pad(win.BUTTON["a"], 0, 0),
                                      win.Pad(0, 0, 0), win.Pad(0, 0, 0),
                                      win.Pad(win.BUTTON["a"], 0, 0),   # fresh press
                                      win.Pad(0, 0, 0)])
        self.assertEqual(emitted, ["a"])

    def _local_game_in_keys_mode(self, mode=None):
        """A deferred local watch whose controller mode maps to the keyboard (or `mode`)."""
        from gamenow import padmodes
        self._seen_local_exit()
        self.api.watch = mock.Mock(seen=True, running=True, played=3.0)
        self.api.watch.poll.return_value = False
        patcher = mock.patch.object(self.api, "_pad_mode", return_value=mode or padmodes.KEYS)
        patcher.start()
        self.addCleanup(patcher.stop)
        applied = []
        self.api._apply_pad_actions = lambda actions: applied.extend(actions) if actions else None
        return applied

    def test_rejected_watch_frame_never_lets_the_mapper_drive_gamenow(self):
        from gamenow import win
        applied = self._local_game_in_keys_mode()
        self.fg = (10, self.me_pid, "GameNow")
        script = [(999, 8888, "Foreign Prompt")]   # the watch tick's first read sees the prompt

        def foreground():
            return script.pop(0) if script else self.fg

        with mock.patch.object(web_app.system, "foreground", side_effect=foreground):
            emitted = self._run_loop([win.Pad(win.BUTTON["a"], 0, 0), win.Pad(win.BUTTON["a"], 0, 0),
                                      win.Pad(0, 0, 0), win.Pad(0, 0, 0)])
        self.assertEqual(emitted, [])
        self.assertEqual(applied, [])   # Enter/clicks must not reach GameNow, which is in front

    def test_button_held_through_menu_dismissal_is_not_a_fresh_press_for_the_app(self):
        from gamenow import win
        applied = self._local_game_in_keys_mode()
        self.fg = (999, 8888, "Foreign Prompt")     # focus went back to the prompt
        self.api.menu_open = True

        def menu_dismissed():
            self.api.menu_open = False
            return win.Pad(win.BUTTON["b"], 0, 0)

        with mock.patch.object(web_app.system, "window_class", return_value="#32770"):
            self._run_loop([win.Pad(win.BUTTON["b"], 0, 0), win.Pad(win.BUTTON["b"], 0, 0),
                            menu_dismissed, win.Pad(win.BUTTON["b"], 0, 0),
                            win.Pad(win.BUTTON["b"], 0, 0), win.Pad(0, 0, 0)])
        self.assertEqual(applied, [])   # no Escape to the prompt for the B that closed the menu
        # A fresh B press after everything is neutral reaches the app as usual.
        applied.clear()
        self.api._shutdown.clear()
        self.api.menu_open = False
        self._run_loop([win.Pad(0, 0, 0), win.Pad(win.BUTTON["b"], 0, 0), win.Pad(0, 0, 0)])
        self.assertTrue(applied)

    def test_cover_wait_for_manual_return_ignores_the_closing_native_menu(self):
        from gamenow.services.session import LAUNCHER_TITLE, MENU_TITLE
        self.api.menu = mock.Mock()
        self.api._hwnd = lambda title: {LAUNCHER_TITLE: 10, MENU_TITLE: 11}[title]
        self.api._cover = mock.Mock(awaiting_manual_return=True, ended=True)
        self.fg = (11, self.me_pid, "GameNow Quick Menu")
        with mock.patch.object(self.api, "_restore") as restore:
            self.api._cover_step(1.0)
            restore.assert_not_called()
            self.fg = (10, self.me_pid, "GameNow")
            self.api._cover_step(2.0)
            restore.assert_called_once()

    def test_muted_mouse_mapper_sends_no_unmatched_button_up_when_replaced(self):
        from gamenow import padmodes, win
        applied = self._local_game_in_keys_mode(padmodes.MOUSE)
        self.fg = (999, 8888, "Foreign Prompt")
        a = win.Pad(win.BUTTON["a"], 0, 0)

        def focus_returns_to_gamenow():
            self.fg = (10, self.me_pid, "GameNow")   # the mapper is replaced while A is still held
            return a

        with mock.patch.object(web_app.system, "window_class", return_value="#32770"):
            self._run_loop([a, a, a, focus_returns_to_gamenow, a, a, win.Pad(0, 0, 0)])
        self.assertEqual([x for x in applied if x[0] == "button"], [])

    def test_mouse_mapper_that_forwarded_a_real_down_still_sends_exactly_one_up(self):
        from gamenow import padmodes, win
        applied = self._local_game_in_keys_mode(padmodes.MOUSE)
        self.fg = (999, 8888, "Foreign Prompt")
        a = win.Pad(win.BUTTON["a"], 0, 0)

        def focus_returns_to_gamenow():
            self.fg = (10, self.me_pid, "GameNow")   # mid-drag: the real down must be released
            return a

        with mock.patch.object(web_app.system, "window_class", return_value="#32770"):
            self._run_loop([win.Pad(0, 0, 0), win.Pad(0, 0, 0), a, a, focus_returns_to_gamenow, a,
                            win.Pad(0, 0, 0)])
        buttons = [x for x in applied if x[0] == "button"]
        self.assertEqual([b[2] for b in buttons], [True, False])

    def test_closing_native_menu_is_never_proof_that_gamenow_may_return(self):
        from gamenow.services.session import LAUNCHER_TITLE, MENU_TITLE
        self._seen_local_exit()
        self.api._deferred_return_pending = True
        self.api.active_tile = self.api.watch = None
        self.api.menu = mock.Mock()
        self.api._hwnd = lambda title: {LAUNCHER_TITLE: 10, MENU_TITLE: 11}[title]
        self.api._deferred_empty_since = 1.0
        self.fg = (11, self.me_pid, "GameNow Quick Menu")   # the closing native menu still in front
        self.assertFalse(self.api._deferred_observe(2.5))
        self.api._steam_ontop_step(2.5)
        web_app.system.force_foreground.assert_not_called()
        self.assertTrue(self.api._deferred_return_pending)
        self.assertEqual([c for c in self.js if "restored(" in c], [])
        # The launcher itself in front still completes the return.
        self.fg = (10, self.me_pid, "GameNow")
        self.api._steam_ontop_step(3.0)
        self.assertFalse(self.api._steam_ontop_deferred)

    def test_time_in_the_quick_menu_never_counts_toward_a_blank(self):
        self._seen_local_exit()
        self.api._deferred_return_pending = True
        self.api.active_tile = self.api.watch = None
        self.api._deferred_empty_since = 0.0
        self.fg = (999, 8888, "Foreign Prompt")
        self.api._open_menu()
        self.assertIsNone(self.api._deferred_empty_since)
        self.api._menu_busy = False
        self.api._deferred_empty_since = 5.0
        self.api.menu_open = True
        with mock.patch.object(self.api, "_finish_close_menu"):
            self.api._close_menu()
        self.assertIsNone(self.api._deferred_empty_since)
        # Blank after dismissal needs its own full second.
        self.fg = (0, 0, "")
        self.api._deferred_observe(10.0)
        self.api._steam_ontop_step(10.016)
        web_app.system.force_foreground.assert_not_called()

    def test_home_requested_during_exit_detection_is_honoured_by_the_input_loop(self):
        self._seen_local_exit()
        self.fg = (999, 8888, "Foreign Prompt")
        with mock.patch.object(self.api, "_close_menu"), \
                mock.patch.object(self.api, "_record_play"), \
                mock.patch.object(web_app.system, "window_class", return_value="#32770"):
            self.api._menu_do("home")                      # only requests; nothing runs yet
            self.api._steam_ontop_step(10.0)                # exit detected behind the prompt
            self.assertTrue(self.api._deferred_return_pending)
            self.assertTrue(self.api.recall.consume())      # the loop sees the request next frame
            self.api._steam_ontop_step(10.1, recall=True)
        self.assertFalse(self.api._deferred_return_pending)
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertEqual(sum('restored("recent:stock-youtube")' in call for call in self.js), 1)

    def test_deferred_exit_respects_prompt_appearing_inside_host_windows_of_lookup(self):
        tile = config.Tile(config.PROGRAM, "VacuumTube", r"C:\Apps\VacuumTube\VacuumTube.exe", id="stock-youtube")
        orig_hwnd = self.api._hwnd
        for seen in (True, False):
            with self.subTest(seen=seen):
                web_app.system.force_foreground.reset_mock()
                self.api.active_tile = tile
                self.api._focus_after = "recent:stock-youtube"
                self.api._steam_ontop_deferred = True
                self.api._steam_covered = False
                self.api._deferred_return_pending = False
                self.api._steam_splash_lowered = True
                self.api.window = mock.Mock(on_top=False)
                self.api.watch = mock.Mock(seen=seen, running=False, played=8.0 if seen else 0.0)
                self.api.watch.poll.return_value = True
                self.fg = (10, self.me_pid, "GameNow")
                # Restore the real _hwnd so system.windows_of() runs on post-poll host lookup,
                # and move foreground to a foreign prompt inside windows_of()!
                self.api._hwnd = web_app.Api._hwnd.__get__(self.api, web_app.Api)
                poll_done = [False]

                def poll_then_mark():
                    poll_done[0] = True
                    return True

                self.api.watch.poll.side_effect = poll_then_mark

                def windows_of_moves_to_prompt(_pid):
                    if poll_done[0]:
                        self.fg = (999, 8888, "Late Prompt")
                    return [10]

                with mock.patch.object(web_app.system, "windows_of", side_effect=windows_of_moves_to_prompt), \
                        mock.patch.object(web_app.system, "window_title", return_value="GameNow"), \
                        mock.patch.object(web_app.system, "window_class", return_value="#32770"):
                    self.api._steam_ontop_step(5.0)
                web_app.system.force_foreground.assert_not_called()
                self.assertFalse(self.api.window.on_top)
                self.assertTrue(self.api._steam_ontop_deferred)
                self.assertTrue(self.api._steam_covered)
                self.assertEqual(self.api._focus_after, "recent:stock-youtube")
        self.api._hwnd = orig_hwnd

    def test_gamenow_in_front_rejects_native_picker_unknown_hwnd_and_unverified_refreshed_webview_pid(self):
        # Native file picker owned by our own PID has a different HWND than LAUNCHER_TITLE (10).
        self.fg = (9999, self.me_pid, "Choose VacuumTube.exe")
        self.assertFalse(self.api._gamenow_in_front())
        self.fg = (10, self.me_pid, "GameNow")
        self.assertTrue(self.api._gamenow_in_front())

        # Unknown host HWND (both launcher and menu handles 0) must NOT authorize host foreground.
        orig_hwnd = self.api._hwnd
        self.api._hwnd = lambda _title: 0
        self.assertFalse(self.api._gamenow_in_front())
        self.api._hwnd = orig_hwnd

        # Reused/unreadable WebView2 PID fails pid_matches even when refresh returns same entry.
        self.api._own_snapshot = (1e12, {self.me_pid: 101.0, 510: 102.0})
        self.fg = (55, 510, "Reused App")
        with mock.patch.object(web_app.system, "pid_matches", return_value=False):
            self.assertFalse(self.api._gamenow_in_front())
        # Missing timestamp (None) in coherent snapshot fails closed (never fail-open).
        self.api._own_snapshot = (1e12, {self.me_pid: 101.0, 510: None})
        with mock.patch.object(web_app.system, "own_pid_identities", return_value={self.me_pid: 101.0, 510: None}), \
                mock.patch.object(web_app.system, "pid_matches", return_value=True):
            self.assertFalse(self.api._gamenow_in_front())

    def test_splash_cancels_on_any_tick_phase_and_polls_under_held_input(self):
        from gamenow import win
        tile = config.Tile(config.PROGRAM, "VT", r"C:\Apps\VacuumTube\VacuumTube.exe", id="local-vt")
        # Pressing B or View after 0, 1, 2, or 3 idle ticks MUST cancel the splash every time,
        # and releasing View afterward must NOT emit 'view' to the launcher.
        for idle_ticks in (0, 1, 2, 3):
            for btn in ("b", "back"):
                with self.subTest(idle_ticks=idle_ticks, button=btn):
                    self.api._shutdown.clear()
                    self.api._steam_ontop_deferred = False
                    self.api.launching = tile
                    self.api.active_tile = tile
                    self.api.watch = mock.Mock(seen=True, running=True, age=2.0)
                    self.api.watch.poll.return_value = False
                    self.fg = (10, self.me_pid, "GameNow")
                    frames = [win.Pad(0, 0, 0)] * idle_ticks + [
                        win.Pad(win.BUTTON[btn], 0, 0),
                        win.Pad(0, 0, 0),
                        win.Pad(win.BUTTON["a"], 0, 0),
                        win.Pad(0, 0, 0),
                    ]
                    emitted = self._run_loop(frames)
                    self.assertIsNone(self.api.launching)
                    self.assertEqual(emitted, ["a"])

        # Holding Right during splash must NOT stall scheduled watch polling.
        self.api._shutdown.clear()
        self.api._steam_ontop_deferred = False
        self.api.launching = tile
        self.api.active_tile = tile
        polls = [0]
        self.api.watch = mock.Mock(seen=True, running=True, age=2.0)
        self.api.watch.poll.side_effect = lambda: (polls.__setitem__(0, polls[0] + 1), False)[1]
        self.fg = (10, self.me_pid, "GameNow")
        frames = [win.Pad(0, 0, 0)] + [win.Pad(win.BUTTON["right"], 0, 0)] * 40
        self._run_loop(frames)
        self.assertGreaterEqual(polls[0], 3)

        # Preparation ticks (_activating) for 1, 2, 3, or 4 ticks behave consistently:
        # first transition tick after prep is consumed, next fresh A is emitted.
        for prep_ticks in (1, 2, 3, 4):
            with self.subTest(prep_ticks=prep_ticks):
                self.api._shutdown.clear()
                self.api._steam_ontop_deferred = False
                self.api.launching = None
                self.api._activating = True

                def end_prep():
                    self.api._activating = False
                    return win.Pad(0, 0, 0)

                frames = ([win.Pad(0, 0, 0)] * (prep_ticks - 1) + [end_prep,
                          win.Pad(win.BUTTON["a"], 0, 0), win.Pad(0, 0, 0)])
                emitted = self._run_loop(frames)
                self.assertEqual(emitted, ["a"])

    def test_deferred_exits_blank_and_never_seen_recheck_post_poll_foreground(self):
        tile = config.Tile(config.PROGRAM, "VacuumTube", r"C:\Apps\VacuumTube\VacuumTube.exe", id="stock-youtube")
        # 1. Seen exit with blank foreground (0, 0, "") stays underneath (does not force focus).
        self.api.active_tile = tile
        self.api._focus_after = "recent:stock-youtube"
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = False
        self.api._steam_splash_lowered = True
        self.api.window = mock.Mock(on_top=False)
        self.fg = (10, self.me_pid, "GameNow")

        def poll_to_blank():
            self.fg = (0, 0, "")
            return True

        self.api.watch = mock.Mock(seen=True, running=False, played=4.0)
        self.api.watch.poll.side_effect = poll_to_blank
        self.api._steam_ontop_step(5.0)
        web_app.system.force_foreground.assert_not_called()
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertTrue(self.api._steam_covered)
        self.assertEqual(self.api._focus_after, "recent:stock-youtube")

        # 2. Never-seen watch where prompt takes foreground DURING watch.poll() must NOT restore on-top.
        self.api.active_tile = tile
        self.api._focus_after = "recent:stock-youtube"
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = False
        self.api._steam_splash_lowered = True
        self.api.window = mock.Mock(on_top=False)
        self.fg = (10, self.me_pid, "GameNow")

        def never_seen_then_prompt():
            self.fg = (999, 8888, "Foreign Prompt")
            return True

        self.api.watch = mock.Mock(seen=False, running=False, played=0.0)
        self.api.watch.poll.side_effect = never_seen_then_prompt
        self.api._steam_ontop_step(6.0)
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertTrue(self.api._steam_covered)
        self.assertEqual(self.api._focus_after, "recent:stock-youtube")

    def test_website_menu_splash_and_activating_returns_consume_releases_and_block_prep_nav(self):
        from gamenow import win
        # 1. Website View press closes website; releasing View on the next tick must NOT emit 'view'.
        self.api.web_mode = True
        self.api._focus_after = "recent:stock-youtube"
        emitted = self._run_loop([
            win.Pad(win.BUTTON["back"], 0, 0),
            win.Pad(0, 0, 0),
            win.Pad(win.BUTTON["a"], 0, 0),
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, ["a"])

        # 2. Local splash cancelled with View; releasing View must NOT emit 'view'.
        self.api._shutdown.clear()
        tile = config.Tile(config.PROGRAM, "VT", r"C:\Apps\VacuumTube\VacuumTube.exe", id="local-vt")
        self.api.launching = tile
        self.api.active_tile = tile
        self.api.watch = mock.Mock(seen=True, running=True, age=2.0)
        self.api.watch.poll.return_value = False
        self.fg = (10, self.me_pid, "GameNow")
        emitted = self._run_loop([
            win.Pad(win.BUTTON["back"], 0, 0),
            win.Pad(0, 0, 0),
            win.Pad(win.BUTTON["a"], 0, 0),
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, ["a"])

        # 3. Quick Menu closes while LB is held; releasing LB on first launcher tick must NOT emit 'lb'.
        self.api._shutdown.clear()
        self.api._steam_ontop_deferred = False
        self.api.menu_open = True

        def close_menu_and_release_lb():
            self.api.menu_open = False
            return win.Pad(0, 0, 0)

        emitted = self._run_loop([
            win.Pad(win.BUTTON["lb"], 0, 0),
            close_menu_and_release_lb,
            win.Pad(0, 0, 0),
            win.Pad(win.BUTTON["a"], 0, 0),
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, ["a"])

        # 4. While _activating is True, ordinary navigation (Right, X) is blocked.
        self.api._shutdown.clear()
        self.api._activating = True

        def finish_activating():
            self.api._activating = False
            return win.Pad(0, 0, 0)

        emitted = self._run_loop([
            win.Pad(win.BUTTON["right"], 0, 0),
            win.Pad(win.BUTTON["x"], 0, 0),
            finish_activating,
            win.Pad(win.BUTTON["a"], 0, 0),
            win.Pad(0, 0, 0),
        ])
        self.assertEqual(emitted, ["a"])

    def test_deferred_exit_rechecks_foreground_after_watch_poll(self):
        tile = config.Tile(config.PROGRAM, "VacuumTube", r"C:\Apps\VacuumTube\VacuumTube.exe", id="stock-youtube")
        self.api.active_tile = tile
        self.api._focus_after = "recent:stock-youtube"
        self.api._steam_ontop_deferred = True
        self.api._steam_covered = False
        self.api._steam_splash_lowered = True
        self.api.window = mock.Mock(on_top=False)
        self.fg = (10, self.me_pid, "GameNow")   # starts in front before watch.poll()

        def poll_then_prompt():
            self.fg = (999, 8888, "Foreign Prompt")
            return True

        self.api.watch = mock.Mock(seen=True, running=False, played=8.0)
        self.api.watch.poll.side_effect = poll_then_prompt
        with mock.patch.object(web_app.system, "window_class", return_value="#32770"):
            self.api._steam_ontop_step(5.0)
        web_app.system.force_foreground.assert_not_called()
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertTrue(self.api._steam_covered)
        self.assertEqual(self.api._focus_after, "recent:stock-youtube")


if __name__ == "__main__":
    unittest.main()
