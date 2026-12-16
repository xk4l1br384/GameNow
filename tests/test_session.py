import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, launcher, padmodes, steam_library, web_app
from gamenow.services import session
from gamenow.web_app import Api


def manifest(appid, name, installdir):
    return f'"AppState"\n{{\n "appid" "{appid}"\n "name" "{name}"\n "installdir" "{installdir}"\n}}\n'


class InstallDirTests(unittest.TestCase):
    def test_finds_the_install_folder_from_the_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            apps = root / "steamapps"
            apps.mkdir()
            (apps / "appmanifest_570.acf").write_text(manifest(570, "Dota 2", "dota 2 beta"), encoding="utf-8")
            self.assertEqual(steam_library.install_dir(root, "570"), apps / "common" / "dota 2 beta")
            self.assertIsNone(steam_library.install_dir(root, "999"))


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class SteamProbeTests(unittest.TestCase):
    FOLDER = r"D:\SteamLibrary\steamapps\common\Hades"

    def probe(self, running_id, exes, folder=FOLDER):
        self.clock = Clock()
        self.procs = [{"pid": i + 10, "exe": e} for i, e in enumerate(exes)]
        self.running_id = running_id
        return launcher.steam_probe(1145360, folder, running_app_id=lambda: self.running_id,
                                    processes=lambda: self.procs, clock=self.clock)

    def test_running_when_steam_reports_it(self):
        self.assertTrue(self.probe(1145360, [])())

    def test_running_when_a_process_runs_from_the_install_folder(self):
        # Some games never set RunningAppID; a process in their folder still counts.
        self.assertTrue(self.probe(0, [r"d:\steamlibrary\steamapps\common\hades\x64\Hades.exe"])())

    def test_not_running_for_other_games_or_lookalike_folders(self):
        probe = self.probe(570, [r"D:\SteamLibrary\steamapps\common\Hades II\Hades2.exe",
                                 r"C:\Windows\explorer.exe", None])
        self.assertFalse(probe())

    def test_without_an_install_folder_only_steam_decides(self):
        probe = self.probe(0, [r"D:\SteamLibrary\steamapps\common\Hades\Hades.exe"], folder=None)
        self.assertFalse(probe())

    def test_process_scan_is_cached_briefly(self):
        probe = self.probe(0, [])
        self.assertFalse(probe())
        self.procs.append({"pid": 99, "exe": self.FOLDER + r"\Hades.exe"})
        self.assertFalse(probe())            # still the cached answer
        self.clock.now += launcher.PROGRAM_SCAN_INTERVAL
        self.assertTrue(probe())


class RunningPidsTests(unittest.TestCase):
    def test_program_matches_its_exact_exe(self):
        tile = config.Tile(config.PROGRAM, "Kodi", r"C:\Kodi\Kodi.exe")
        procs = [{"pid": 1, "exe": r"c:\kodi\kodi.exe"}, {"pid": 2, "exe": r"C:\Kodi\helper.exe"},
                 {"pid": 3, "exe": None}]
        self.assertEqual(launcher.running_pids(tile, procs), [1])

    def test_handoff_counts_processes_a_launcher_stub_started_from_the_game_folder(self):
        # #42: the window that counts as the game's own. Old processes from the same folder,
        # and anything outside it, never do.
        tile = config.Tile(config.PROGRAM, "Game", r"C:\Games\Game\Launcher.exe")
        procs = [{"pid": 1, "exe": r"c:\games\game\launcher.exe", "create_time": 100.0},
                 {"pid": 2, "exe": r"C:\Games\Game\Bin\Game.exe", "create_time": 1000.0},
                 {"pid": 3, "exe": r"C:\Games\Game\Updater.exe", "create_time": 10.0},
                 {"pid": 4, "exe": r"C:\Windows\explorer.exe", "create_time": 1000.0},
                 {"pid": 5, "exe": r"C:\Games\GameTwo\Game.exe", "create_time": 1000.0},
                 {"pid": 6, "exe": None, "create_time": 1000.0}]
        self.assertEqual(launcher.handoff_pids(tile, 999.0, procs), [1, 2])

    def test_handoff_uses_the_usual_match_for_other_kinds(self):
        tile = config.Tile(config.STORE, "Netflix", "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App")
        procs = [{"pid": 7, "exe": r"C:\Program Files\WindowsApps\4DF9E0F8.Netflix_6.9_x64__m\Netflix.exe"}]
        self.assertEqual(launcher.handoff_pids(tile, 0.0, procs), [7])

    def test_store_app_matches_its_package_folder(self):
        tile = config.Tile(config.STORE, "Netflix", "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App")
        procs = [{"pid": 7, "exe": r"C:\Program Files\WindowsApps\4DF9E0F8.Netflix_6.99_x64__mcm4njqhnhss8\Netflix.exe"},
                 {"pid": 8, "exe": r"C:\Program Files\WindowsApps\Other.App_1.0_x64__abc\Other.exe"}]
        self.assertEqual(launcher.running_pids(tile, procs), [7])

    def test_steam_game_matches_its_install_folder(self):
        tile = config.Tile(config.STEAM, "Hades", "1145360")
        procs = [{"pid": 4, "exe": r"D:\Lib\steamapps\common\Hades\Hades.exe"},
                 {"pid": 5, "exe": r"D:\Lib\steamapps\common\Hades II\Hades2.exe"}]
        found = launcher.running_pids(tile, procs, steam_dir=lambda appid: Path(r"D:\Lib\steamapps\common\Hades"))
        self.assertEqual(found, [4])
        self.assertEqual(launcher.running_pids(tile, procs, steam_dir=lambda appid: None), [])

    def test_edge_apps_are_told_apart_by_profile(self):
        ab = config.Tile(config.WEB, "A", "https://a.example/", id="ab")
        abc = config.Tile(config.WEB, "B", "https://b.example/", id="abc")
        tv = config.Tile(config.TV, "YouTube", "https://www.youtube.com/tv")

        def edge(pid, profile):
            return {"pid": pid, "name": "msedge.exe", "exe": "x",
                    "cmdline": ["msedge.exe", "--app=https://x", f"--user-data-dir={profile}", "--no-first-run"]}

        procs = [edge(1, launcher.web_profile(ab)), edge(2, launcher.web_profile(abc)),
                 edge(3, launcher.TV_PROFILE), edge(4, r"C:\Users\me\AppData\Local\Microsoft\Edge\User Data"),
                 {"pid": 5, "name": "chrome.exe", "cmdline": [f"--user-data-dir={launcher.web_profile(ab)}"]}]
        self.assertEqual(launcher.running_pids(ab, procs), [1])
        self.assertEqual(launcher.running_pids(abc, procs), [2])
        self.assertEqual(launcher.running_pids(tv, procs), [3])

    def test_big_picture_is_left_to_steam(self):
        tile = config.Tile(config.BIG_PICTURE, "Steam Big Picture", id="bigpicture")
        self.assertEqual(launcher.running_pids(tile, [{"pid": 1, "exe": r"C:\Steam\steam.exe"}]), [])

    def test_web_profile_and_command(self):
        tile = config.Tile(config.WEB, "X", "https://x.example/", id="../we ird:id")
        profile = launcher.web_profile(tile)
        self.assertEqual(profile.parent, launcher.WEB_PROFILES)
        self.assertEqual(profile.name, "weirdid")
        cmd = launcher.web_command("edge.exe", "https://x.example/", str(profile))
        self.assertIn("--app=https://x.example/", cmd)
        self.assertIn(f"--user-data-dir={profile}", cmd)
        self.assertFalse(any(a.startswith("--user-agent") for a in cmd))   # a normal browser, unlike TV apps


class SessionFlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.js = []
        self.api._run_js = self.js.append
        self.api._hide = lambda: setattr(self.api, "hidden", True)
        for target, kwargs in ((web_app.system, {"attribute": "foreground", "return_value": (0, 0, "")}),
                               (launcher, {"attribute": "running_pids", "return_value": []})):
            patcher = mock.patch.object(target, kwargs.pop("attribute"), **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.api.add_tile("program", r"C:\Kodi\Kodi.exe", "Kodi")
        self.kodi = next(t for t in self.api.tiles if t.name == "Kodi")

    def tearDown(self):
        self._tmp.cleanup()

    def js_call(self, name):
        """Argument of the last window.gn.<name>(...) call sent to the page."""
        for script in reversed(self.js):
            marker = f"window.gn.{name}("
            if marker in script:
                return json.loads(script[script.rindex(marker) + len(marker):script.rindex(")")])
        raise AssertionError(f"no gn.{name} call in {self.js}")

    def test_states(self):
        self.assertEqual(self.api.session_state, "idle")
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)):
            self.api.activate(self.kodi.id)
        self.assertEqual(self.api.session_state, "starting")
        self.api.launching = None
        self.api.hidden = True
        self.assertEqual(self.api.session_state, "running")

    def test_launch_error_offers_retry_for_the_same_item(self):
        with mock.patch.object(launcher, "launch", side_effect=FileNotFoundError("File not found: C:\\Kodi\\Kodi.exe")):
            r = self.api.activate(self.kodi.id)
        self.assertEqual(r["failed"]["id"], self.kodi.id)
        self.assertEqual(r["failed"]["name"], "Kodi")
        self.assertIn("File not found", r["failed"]["message"])
        self.assertEqual(self.api.session_state, "idle")
        # Retry is simply the same activation again, and works once the problem is gone.
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)):
            self.assertEqual(self.api.activate(r["failed"]["id"])["splash"], "Kodi")

    def test_app_that_never_appears_offers_retry(self):
        with mock.patch.object(launcher, "launch", return_value=(lambda: False, 20.0)):
            self.api.activate(self.kodi.id)
        self.api.watch = mock.Mock(seen=False, age=21.0)
        self.api.watch.poll.return_value = True
        self.api._launch_step(1.0, cancel=False)
        failed = self.js_call("launchFailed")
        self.assertEqual((failed["id"], failed["name"]), (self.kodi.id, "Kodi"))
        self.assertIn("did not start", failed["message"])
        self.assertEqual(self.api.session_state, "idle")
        self.assertIsNone(self.api.active_tile)
        self.assertFalse(self.api.hidden)

    def test_already_running_item_is_brought_to_front_not_started_again(self):
        timers = []
        launcher.running_pids.return_value = [4242]
        with mock.patch.object(web_app.system, "main_window", return_value=777), \
                mock.patch.object(web_app.system, "force_foreground") as front, \
                mock.patch.object(web_app.system, "pid_alive", return_value=True), \
                mock.patch.object(session.threading, "Timer",
                                  side_effect=lambda delay, fn, args=(): timers.append((fn, args)) or mock.Mock()), \
                mock.patch.object(launcher, "launch") as launch:
            r = self.api.activate(self.kodi.id)
            # A program GameNow can recognise gets the launch screen and then the cover, as a
            # fresh launch does: never the native hide (#42, D-82).
            self.assertEqual(r, {"splash": "Kodi", "refresh": False})
            launch.assert_not_called()
            self.assertIs(self.api.launching, self.kodi)
            for fn, args in timers:
                fn(*args)
            front.assert_called_once_with(777)
            self.assertFalse(self.api.watch.poll())    # still running
        self.assertFalse(self.api.hidden)              # the cover takes over once confirmed
        self.assertEqual(self.api.active_tile.id, self.kodi.id)
        self.assertEqual(self.api.item_state.get(self.kodi.id).play_count, 1)

    def _start_steam(self):
        tile = config.Tile(config.STEAM, "Fixture Game", "1234", id="steam-1234")
        self.api.tiles.append(tile)
        self.api.window = mock.Mock(on_top=True)
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 120.0)):
            self.assertEqual(self.api.activate(tile.id), {"splash": tile.name, "refresh": False})
        return tile

    def test_steam_waits_for_the_matching_visible_foreground_game(self):
        self._start_steam()
        launcher.running_pids.return_value = [4242]
        web_app.system.foreground.return_value = (9, 650, "Steam dialog")
        self.api._launch_step(1.0, cancel=False)
        self.api._launch_step(5.0, cancel=False)
        self.assertFalse(self.api.hidden)
        self.assertFalse(self.api.window.on_top)   # Steam's legitimate dialog can show.
        self.assertIsNotNone(self.api.launching)
        web_app.system.foreground.return_value = (88, 4242, "Fixture Game")
        with mock.patch.object(web_app.system, "top_windows", return_value=[]) as tops:
            self.api._launch_step(6.0, cancel=False)
            self.assertFalse(self.api.hidden)
            tops.return_value = [(88, 4242, "Fixture Game")]
            self.api._launch_step(8.0, cancel=False)
            self.assertFalse(self.api.hidden)   # first visible observation
            self.api._launch_step(8.3, cancel=False)
        self.assertTrue(self.api.hidden)
        self.assertIsNone(self.api.launching)
        with mock.patch.object(web_app.system, "force_foreground"), mock.patch.object(session.threading, "Thread"):
            self.api._restore()
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.js_call("restored"), "steam-1234")

    def test_steam_foreground_that_disappears_resets_stability(self):
        self._start_steam()
        launcher.running_pids.return_value = [4242]
        web_app.system.foreground.return_value = (88, 4242, "Fixture Game")
        with mock.patch.object(web_app.system, "top_windows", return_value=[(88, 4242, "Fixture Game")]):
            self.api._launch_step(1.0, cancel=False)
            web_app.system.foreground.return_value = (0, 0, "")
            self.api._launch_step(1.3, cancel=False)
            web_app.system.foreground.return_value = (88, 4242, "Fixture Game")
            self.api._launch_step(1.6, cancel=False)
            self.assertFalse(self.api.hidden)
            self.api._launch_step(1.9, cancel=False)
        self.assertTrue(self.api.hidden)

    def test_steam_timeout_never_hides_even_if_process_is_seen(self):
        tile = self._start_steam()
        self.api.watch = mock.Mock(seen=True, age=26.0)
        self.api.watch.poll.return_value = False
        with mock.patch.object(self.api, "_own_identities", return_value={777: 100.0}), \
                mock.patch.object(web_app.system, "pid_matches", side_effect=lambda p, t: p == 777 and t == 100.0):
            web_app.system.foreground.return_value = (5, 777, "GameNow")   # GameNow in front
            self.api._launch_step(8.0, cancel=False)
        self.assertFalse(self.api.hidden)
        self.assertTrue(self.api.window.on_top)
        self.assertIsNone(self.api.watch)
        self.assertEqual(self.js_call("launchFailed")["id"], tile.id)

    # --- Issue #33: the time limit must not cover a Steam prompt -----------------------------

    def _steam_time_limit_with_prompt_in_front(self, running=False):
        """Steam's launch prompt (Hades' DirectX picker) is in front when the limit fires.
        Returns a dict that controls the fake game probe and clock."""
        tile = self._start_steam()
        fake = {"running": running, "now": 0.0}
        self.api.watch = launcher.RunWatch(lambda: fake["running"], 120.0,
                                           clock=lambda: fake["now"], grace=2.0)
        self.api.watch.poll()
        fake["now"] = 25.5
        web_app.system.foreground.return_value = (9, 650, "Hades")   # Steam's prompt (steam.exe)
        self.top = mock.patch.object(web_app.system, "top_windows", return_value=[(9, 650, "Hades")]).start()
        self.addCleanup(mock.patch.stopall)
        self.own = mock.patch.object(self.api, "_own_identities", return_value={777: 100.0}).start()
        mock.patch.object(web_app.system, "pid_matches", side_effect=lambda p, t: p == 777 and t == 100.0).start()
        self.api._launch_step(25.5, cancel=False)
        fake["tile"] = tile
        return fake

    def test_steam_time_limit_leaves_a_prompt_in_front_uncovered(self):
        fake = self._steam_time_limit_with_prompt_in_front()
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertFalse(self.api.hidden)
        self.assertIsNone(self.api.launching)
        self.assertIsNone(self.js_call("splash"))
        self.assertEqual(self.js_call("launchFailed")["id"], fake["tile"].id)
        self.api._steam_ontop_step(26.0)   # the prompt is still in front
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_ontop_deferred)

    def test_unknown_foreground_never_restores_always_on_top(self):
        # Review of #34: an empty or unidentified sample is not GameNow.
        self._steam_time_limit_with_prompt_in_front()
        for sample in ((0, 0, ""), (12, 0, ""), (9, 650, "Hades")):
            web_app.system.foreground.return_value = sample
            self.api._steam_ontop_step(26.0)
            self.assertFalse(self.api.window.on_top, sample)
            self.assertTrue(self.api._steam_ontop_deferred)
        web_app.system.foreground.side_effect = OSError("no access")
        self.api._steam_ontop_step(26.5)
        self.assertFalse(self.api.window.on_top)
        web_app.system.foreground.side_effect = None

    def test_unknown_foreground_at_the_time_limit_keeps_gamenow_lowered(self):
        self._start_steam()
        self.api.watch = mock.Mock(seen=False, age=26.0)
        self.api.watch.poll.return_value = False
        web_app.system.foreground.return_value = (0, 0, "")
        self.api._launch_step(26.0, cancel=False)
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_ontop_deferred)

    def test_always_on_top_returns_once_gamenow_is_in_front(self):
        fake = self._steam_time_limit_with_prompt_in_front()
        fake["now"] = 121.0   # Steam never reported the game; the watch runs out
        self.api._steam_ontop_step(121.0)
        self.assertIsNone(self.api.watch)
        self.assertFalse(self.api.window.on_top)   # nothing forced while Steam is in front
        self.assertTrue(self.api._steam_ontop_deferred)
        web_app.system.foreground.return_value = (5, 777, "GameNow")
        self.api._steam_ontop_step(122.0)
        self.assertTrue(self.api.window.on_top)
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertFalse(self.api._steam_splash_lowered)
        self.assertIsNone(self.api.watch)

    def test_focus_on_gamenow_before_steam_reports_the_game_keeps_the_late_handoff(self):
        # Re-review of #34: prompt accepted, focus passes through GameNow, and only then does
        # Steam report the game and show its window.
        fake = self._steam_time_limit_with_prompt_in_front(running=False)
        web_app.system.foreground.return_value = (5, 777, "GameNow")
        self.api._steam_ontop_step(26.0)
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertFalse(self.api._steam_covered)   # GameNow's page may take input meanwhile
        self.assertIsNotNone(self.api.watch)
        fake["running"] = True
        fake["now"] = 27.0
        launcher.running_pids.return_value = [4242]
        web_app.system.foreground.return_value = (88, 4242, "Hades")
        self.top.return_value = [(88, 4242, "Hades")]
        self.api._steam_ontop_step(27.0)
        self.api._steam_ontop_step(27.3)
        self.assertTrue(self.api.hidden)
        self.assertFalse(self.api.window.on_top)
        fake["running"] = False
        fake["now"] = 60.0
        self.api.watch.poll()
        fake["now"] = 63.0
        self.assertTrue(self.api.watch.poll())   # the normal hidden-loop return
        with mock.patch.object(web_app.system, "force_foreground"), mock.patch.object(session.threading, "Thread"):
            self.api._restore()
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.js_call("restored"), "steam-1234")

    def test_cancel_before_steam_ever_reports_the_game_forces_nothing(self):
        # Re-review of #34: no reliable cancel signal when the game was never seen.
        fake = self._steam_time_limit_with_prompt_in_front(running=False)
        with mock.patch.object(web_app.system, "force_foreground") as front:
            for t in (30.0, 60.0, 121.0, 125.0):
                fake["now"] = t
                self.api._steam_ontop_step(t)
        front.assert_not_called()
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertIn("home", [i["id"] for i in self.api.menu_state()["items"]])   # recovery route

    def test_never_on_top_while_steam_reports_the_game_running(self):
        # The player answered the prompt; focus passes through GameNow before the game window.
        self._steam_time_limit_with_prompt_in_front(running=True)
        web_app.system.foreground.return_value = (5, 777, "GameNow")
        self.api._steam_ontop_step(27.0)
        self.assertFalse(self.api.window.on_top)
        self.assertTrue(self.api._steam_ontop_deferred)

    def test_late_game_hands_over_and_returns_to_gamenow_when_it_quits(self):
        fake = self._steam_time_limit_with_prompt_in_front(running=True)
        launcher.running_pids.return_value = [4242]
        web_app.system.foreground.return_value = (88, 4242, "Hades")
        self.top.return_value = [(88, 4242, "Hades")]
        self.api._steam_ontop_step(30.0)
        self.assertFalse(self.api.hidden)   # one sample is not enough
        self.api._steam_ontop_step(30.3)
        self.assertTrue(self.api.hidden)   # the normal running state from here
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertIsNone(self.js_call("launchFailed"))   # the Retry prompt is closed
        self.assertFalse(self.api.window.on_top)
        self.assertIs(self.api.active_tile, fake["tile"])
        # #24: GameNow stays behind the late game too, not hidden, so its quit shows no desktop.
        self.assertIsNotNone(self.api._cover)
        self.assertEqual((self.api._cover.game_hwnd, self.api._cover.game_pid), (88, 4242))
        self.api.window.hide.assert_not_called()
        # The game quits: the usual hidden-loop return brings GameNow back on top.
        fake["running"] = False
        fake["now"] = 100.0
        self.api.watch.poll()
        fake["now"] = 103.0
        self.assertTrue(self.api.watch.poll())
        with mock.patch.object(web_app.system, "force_foreground"), mock.patch.object(session.threading, "Thread"):
            self.api._restore()
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.js_call("restored"), "steam-1234")

    def test_cancelled_prompt_returns_to_gamenow(self):
        fake = self._steam_time_limit_with_prompt_in_front(running=True)
        fake["running"] = False   # Steam stopped the launch; the prompt is gone
        fake["now"] = 26.0
        self.api._steam_ontop_step(26.0)
        fake["now"] = 28.5
        with mock.patch.object(web_app.system, "force_foreground") as front, \
                mock.patch.object(session.threading, "Thread"):
            self.api._steam_ontop_step(28.5)
        front.assert_called()
        self.assertTrue(self.api.window.on_top)
        self.assertFalse(self.api._steam_ontop_deferred)

    def test_recall_brings_gamenow_forward_over_the_prompt(self):
        self._steam_time_limit_with_prompt_in_front()
        with mock.patch.object(web_app.system, "force_foreground") as front, \
                mock.patch.object(self.api, "_hwnd", return_value=55):
            self.api._steam_ontop_step(26.0, recall=True)
        front.assert_called_once_with(55)
        self.assertTrue(self.api.window.on_top)
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertIsNone(self.api.watch)

    def test_quick_menu_offers_back_to_gamenow_while_covered(self):
        # A controller-only way back: the quick menu's Back to GameNow.
        self._steam_time_limit_with_prompt_in_front()
        with mock.patch.object(session.system, "force_foreground"):
            ids = [item["id"] for item in self.api.menu_state()["items"]]
        self.assertIn("home", ids)
        with mock.patch.object(self.api, "_close_menu"), \
                mock.patch.object(web_app.system, "force_foreground") as front:
            self.api._menu_do("home")
            # Home goes through the input loop's recall signal, never on the menu's own thread.
            front.assert_not_called()
            self.assertTrue(self.api.recall.consume())
            self.api._steam_ontop_step(30.0, recall=True)
        front.assert_called_once()
        self.assertTrue(self.api.window.on_top)
        self.assertFalse(self.api._steam_ontop_deferred)

    def test_retry_after_the_time_limit_keeps_gamenow_lowered_for_steam(self):
        self._steam_time_limit_with_prompt_in_front()
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 120.0)):
            self.api.activate("steam-1234")
        self.assertFalse(self.api._steam_ontop_deferred)
        self.assertFalse(self.api.window.on_top)   # still lowered for the new launch screen
        self.assertTrue(self.api._steam_splash_lowered)
        self.api._launch_step(1.0, cancel=True)
        self.assertTrue(self.api.window.on_top)

    def _run_input_loop(self, frames, after=None):
        """Feed the real controller loop one pad state per iteration, then stop."""
        from gamenow import win
        from gamenow.services import inputloop
        frames = iter(frames)
        emitted = []

        def read():
            frame = next(frames, None)
            if frame is None:
                self.api._shutdown.set()
                return win.Pad(0, 0, 0)
            buttons, hook = frame if isinstance(frame, tuple) else (frame, None)
            if hook:
                hook()
            return win.Pad(buttons, 0, 0)

        controller = mock.Mock(read=read, connected=1, guide=False)
        self.api._emit = emitted.append
        clock = iter(range(1000))
        with mock.patch.object(inputloop.gamepads.Controllers, "open", return_value=controller), \
                mock.patch.object(inputloop.time, "sleep"), \
                mock.patch.object(inputloop.time, "monotonic", side_effect=lambda: float(next(clock))):
            self.api._input_loop()
        return emitted

    def test_controller_presses_are_not_sent_to_a_covered_gamenow(self):
        # While the prompt is in front, an A press must not choose Retry on the hidden page.
        from gamenow import win
        self._steam_time_limit_with_prompt_in_front()
        a = win.BUTTON["a"]
        emitted = self._run_input_loop([0, a, 0, a, 0])
        self.assertEqual(emitted, [])
        self.assertTrue(self.api._steam_ontop_deferred)
        self.assertFalse(self.api.window.on_top)

    def test_the_press_that_dismisses_the_prompt_never_reaches_retry(self):
        # A held down on the prompt; GameNow comes to the front on that same tick.
        from gamenow import win
        self._steam_time_limit_with_prompt_in_front()
        a = win.BUTTON["a"]

        def gamenow_in_front():
            web_app.system.foreground.return_value = (5, 777, "GameNow")
        emitted = self._run_input_loop([0, (a, gamenow_in_front), a, a, 0, 0, a, 0])
        self.assertFalse(self.api._steam_covered)
        self.assertEqual(emitted, ["a"])   # only the fresh press after everything was let go

    def test_steam_back_dismisses_splash_without_hiding(self):
        self._start_steam()
        with mock.patch.object(web_app.system, "kill_tree") as kill:
            self.api._launch_step(1.0, cancel=True)
        kill.assert_not_called()
        self.assertFalse(self.api.hidden)
        self.assertTrue(self.api.window.on_top)
        self.assertEqual(self.api.session_state, "idle")

    def test_switch_to_running_steam_waits_to_hide_until_confirmed(self):
        tile = config.Tile(config.STEAM, "Fixture Game", "1234", id="steam-1234")
        self.api.tiles.append(tile)
        self.api.window = mock.Mock(on_top=True)
        launcher.running_pids.return_value = [4242]
        callbacks = []
        with mock.patch.object(web_app.system, "main_window", return_value=88), \
                mock.patch.object(web_app.system, "force_foreground") as front, \
                mock.patch.object(session.threading, "Timer",
                                  side_effect=lambda _, fn, args: callbacks.append((fn, args)) or mock.Mock()), \
                mock.patch.object(launcher, "launch") as launch:
            self.assertEqual(self.api.activate(tile.id)["splash"], tile.name)
            launch.assert_not_called()
            fn, args = callbacks[0]
            fn(*args)
            front.assert_called_once_with(88)
        self.assertFalse(self.api.hidden)
        self.assertIs(self.api.launching, tile)

    def test_running_without_a_window_starts_normally(self):
        launcher.running_pids.return_value = [4242]
        with mock.patch.object(web_app.system, "main_window", return_value=0), \
                mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)) as launch:
            self.assertEqual(self.api.activate(self.kodi.id)["splash"], "Kodi")
            launch.assert_called_once()

    def test_access_denied_while_checking_never_blocks_the_launch(self):
        launcher.running_pids.side_effect = PermissionError("access denied")
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)):
            self.assertEqual(self.api.activate(self.kodi.id)["splash"], "Kodi")

    def test_return_selects_the_tile_the_app_was_started_from(self):
        for item_id in (self.kodi.id, f"recent:{self.kodi.id}"):
            with self.subTest(item_id):
                self.api.item_state.mark_played(self.kodi.id, 1_700_000_000)   # so it is in Recent
                with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)):
                    self.api.activate(item_id)
                self.api.window = mock.Mock()
                with mock.patch.object(web_app.system, "force_foreground"), \
                        mock.patch.object(session.threading, "Thread"):
                    self.api._restore()
                self.api.window = None
                self.assertEqual(self.js_call("restored"), item_id)
                self.assertEqual(self.api.session_state, "idle")
                self.assertIsNone(self.api._focus_after)

    def test_websites_open_inside_gamenow_unless_edge_is_chosen(self):
        self.api.add_tile("web", "https://www.twitch.tv/", "Twitch")
        twitch = next(t for t in self.api.tiles if t.name == "Twitch")
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 30.0)) as launch:
            self.api.activate(twitch.id)
            launch.assert_not_called()                 # embedded window (not ready in tests)
            self.assertEqual(self.api.activate("action:edgeweb"), {})
            self.assertTrue(self.api.settings["web_in_edge"])
            self.assertEqual(self.api.activate(twitch.id)["splash"], "Twitch")
            launch.assert_called_once()
        self.assertEqual(self.api._pad_mode(twitch), padmodes.MOUSE)
        self.assertTrue(config.load_settings(self.path)["web_in_edge"])
        cards = {i["id"]: i for i in self.api.state()["items"]["settings"]}
        self.assertTrue(cards["action:edgeweb"]["toggle"])
