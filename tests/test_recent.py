import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, launcher, padmodes, steam_library, web_app
from gamenow.web_app import Api, boot_info, played_label

LOCALCONFIG = '''
"UserLocalConfigStore"
{
    "Software"
    {
        "Valve"
        {
            "Steam"
            {
                "Apps"
                {
                    "1245620"
                    {
                        "LastPlayed"        "1700000000"
                        "Playtime"          "42"
                    }
                    "570"
                    {
                        "LastPlayed"        "1600000000"
                    }
                    "999"
                    {
                        "Playtime"          "1"
                    }
                }
            }
        }
    }
}
'''


class SteamHistoryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_last_played_across_accounts(self):
        for account, text in (("111", LOCALCONFIG), ("222", LOCALCONFIG.replace("1600000000", "1650000000"))):
            cfg = self.root / "userdata" / account / "config"
            cfg.mkdir(parents=True)
            (cfg / "localconfig.vdf").write_text(text, encoding="utf-8")
        played = steam_library.last_played(self.root)
        self.assertEqual(played, {"1245620": 1700000000, "570": 1650000000})

    def test_no_userdata(self):
        self.assertEqual(steam_library.last_played(self.root), {})

    def test_library_art_old_and_new_layouts(self):
        cache = self.root / "appcache" / "librarycache"
        cache.mkdir(parents=True)
        (cache / "10_library_600x900.jpg").write_bytes(b"x")
        (cache / "20" / "abc123").mkdir(parents=True)
        (cache / "20" / "abc123" / "library_600x900.jpg").write_bytes(b"x")
        (cache / "20" / "library_hero.jpg").write_bytes(b"x")
        self.assertEqual(steam_library.library_art(self.root, "10", "portrait").name, "10_library_600x900.jpg")
        self.assertEqual(steam_library.library_art(self.root, "20", "portrait").parent.name, "abc123")
        self.assertEqual(steam_library.library_art(self.root, "20", "hero").name, "library_hero.jpg")
        self.assertIsNone(steam_library.library_art(self.root, "30", "portrait"))


class LabelTests(unittest.TestCase):
    def test_played_label(self):
        now = time.mktime((2026, 12, 8, 15, 0, 0, 0, 0, -1))
        self.assertEqual(played_label(now - 60, now), "Played today")
        self.assertEqual(played_label(now - 86400, now), "Played yesterday")
        self.assertEqual(played_label(now - 3 * 86400, now), "Played 3 days ago")
        self.assertEqual(played_label(now - 30 * 86400, now), "Played Nov 8")

    def test_boot_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "boot.mp4"
            self.assertEqual(boot_info(False, video), {"mode": "off"})
            self.assertEqual(boot_info(True, video), {"mode": "intro"})
            video.write_bytes(b"x")
            info = boot_info(True, video)
            self.assertEqual(info["mode"], "video")
            self.assertTrue(info["video"].startswith("file:"))

    def test_launcher_page_url_has_no_query(self):
        # WebView2 on Windows treats "?..." in a file URL as part of the file name.
        source = Path(web_app.__file__).read_text(encoding="utf-8")
        self.assertIn("api.index_url = INDEX_HTML.as_uri()\n", source)


class FakeWatch:
    def __init__(self, seen=False, timed_out=False, age=0.0):
        self.seen, self._timed_out, self.age = seen, timed_out, age

    def poll(self):
        return self._timed_out


class ApiFlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.js = []
        self.api._run_js = self.js.append
        # Nothing else in front unless a test says so (the build machine has real windows).
        patcher = mock.patch.object(web_app.system, "foreground", return_value=(0, 0, ""))
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_recent_merges_gamenow_launches_and_steam_history(self):
        self.api.add_tile("steam", "1245620", "Elden Ring")
        elden = next(t for t in self.api.tiles if t.target == "1245620")
        self.api.item_state.mark_played("stock-plex", 1_700_000_100)
        self.api._steam_played = {"1245620": 1_700_000_000, "570": 1_600_000_000, "730": 1_800_000_000}
        self.api._steam_names = {"1245620": "Elden Ring", "570": "Dota 2"}   # 730 not installed
        items = self.api.state()["items"]["recent"]
        self.assertEqual([i["name"] for i in items], ["Plex", "Elden Ring", "Dota 2"])
        self.assertTrue(all(i["fixed"] for i in items))
        self.assertEqual(items[1]["id"], f"recent:{elden.id}")
        self.assertEqual(items[2]["id"], "recent:steam-570")
        self.assertEqual(self.api._recent_tile("steam-570").target, "570")

    def test_recent_is_capped(self):
        self.api._steam_played = {str(i): 1_700_000_000 + i for i in range(1, 20)}
        self.api._steam_names = {str(i): f"Game {i}" for i in range(1, 20)}
        self.assertEqual(len(self.api.state()["items"]["recent"]), web_app.RECENT_COUNT)

    def test_launch_shows_splash_and_records_recent(self):
        with mock.patch.object(launcher, "launch", return_value=(lambda: False, 30.0)), \
                mock.patch.object(launcher, "edge_path", return_value="msedge.exe"):
            result = self.api.activate("stock-youtube")
        self.assertEqual(result, {"splash": "YouTube", "refresh": False})
        self.assertEqual(self.api.launching.id, "stock-youtube")
        self.assertIn("stock-youtube", self.api.settings["recent"])
        self.assertEqual(self.api._pad_mode(self.api.active_tile), padmodes.KEYS)
        # A second press while launching does nothing.
        self.assertEqual(self.api.activate("stock-youtube"), {"refresh": False})

    def test_splash_hides_once_app_has_been_running(self):
        self.api.launching = self.api._tile("stock-youtube")
        self.api._hide = lambda: setattr(self.api, "hidden", True)
        self.api.watch = FakeWatch(seen=True, age=1.0)
        self.api._launch_step(100.0, cancel=False)
        self.assertIsNotNone(self.api.launching)           # just seen: wait a moment
        self.api._launch_step(100.0 + web_app.SPLASH_AFTER_SEEN, cancel=False)
        self.assertIsNone(self.api.launching)
        self.assertTrue(self.api.hidden)

    def test_splash_hides_when_another_app_comes_to_the_front(self):
        self.api.launching = self.api._tile("stock-youtube")
        self.api._hide = lambda: setattr(self.api, "hidden", True)
        self.api.watch = FakeWatch(age=1.0)
        self.api._own_snapshot = (time.monotonic(), {1: 1.0})
        with mock.patch.object(web_app.system, "foreground", return_value=(5, 4242, "YouTube")):
            self.api._launch_step(1.0, cancel=False)
        self.assertTrue(self.api.hidden)

    def test_splash_reports_app_that_never_started(self):
        self.api.launching = self.api._tile("stock-youtube")
        self.api.watch = FakeWatch(timed_out=True, age=31)
        self.api._launch_step(1.0, cancel=False)
        self.assertIsNone(self.api.launching)
        self.assertIsNone(self.api.watch)
        self.assertFalse(self.api.hidden)
        self.assertTrue(any("did not start" in js for js in self.js))

    def test_back_steps_aside(self):
        self.api.launching = self.api._tile("stock-youtube")
        self.api._hide = lambda: setattr(self.api, "hidden", True)
        self.api.watch = FakeWatch(age=0.5)
        self.api._launch_step(1.0, cancel=True)
        self.assertTrue(self.api.hidden)

    def test_pad_mode_defaults_and_cycle(self):
        netflix = self.api._tile("stock-netflix")
        self.assertEqual(self.api._pad_mode(netflix), padmodes.MOUSE)
        self.assertEqual(self.api._pad_mode(self.api._tile("bigpicture")), padmodes.OFF)
        self.api.hidden = True
        self.api.active_tile = netflix
        ids = [i["id"] for i in self.api.menu_state()["items"]]
        self.assertIn("mode", ids)
        self.assertIn("home", ids)
        self.assertNotIn("close", ids)   # nothing safe in front (no foreground window here)
        self.api.menu_action("mode")
        self.assertEqual(self.api._pad_mode(netflix), padmodes.KEYS)
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded.settings["pad_modes"]["stock-netflix"], padmodes.KEYS)

    def test_settings_toggles_persist(self):
        self.api.activate("action:sounds")
        self.api.activate("action:dim")
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertFalse(reloaded.settings["sounds"])
        self.assertEqual(reloaded.settings["dim_minutes"], 20)
        self.assertEqual(reloaded.state()["menuLabel"], "View + LB + RB: quick menu")

    def test_recording_quick_menu_buttons(self):
        from gamenow.win import BUTTON
        r = self.api.activate("action:menukey")
        self.assertEqual(r["open"], "capture")
        step = self.api._capture_step
        step(BUTTON["a"], 1.0)                  # still holding the A that opened it: ignored
        step(0, 1.1)                            # let go: now recording
        step(BUTTON["back"], 1.2)
        step(BUTTON["back"] | BUTTON["start"], 1.3)
        step(0, 1.4)                            # let go: saved
        self.assertIsNone(self.api._capture)
        combo = BUTTON["back"] | BUTTON["start"]
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded.settings["menu_buttons"], combo)
        self.assertTrue(any('"ok": true' in js for js in self.js))

    def test_recording_rejects_single_button_and_b_cancels(self):
        from gamenow.win import BUTTON
        self.api.activate("action:menukey")
        step = self.api._capture_step
        step(0, 1.0)
        step(BUTTON["x"], 1.1)
        step(0, 1.2)
        self.assertIsNotNone(self.api._capture)   # still waiting for a valid combination
        self.assertTrue(any("two buttons" in js for js in self.js))
        step(BUTTON["b"], 1.3)
        step(0, 1.4)
        self.assertIsNone(self.api._capture)
        self.assertEqual(self.api.settings["menu_buttons"], 0x0320)

    def test_recording_times_out(self):
        self.api.activate("action:menukey")
        self.api._capture_step(0, 1e12)
        self.assertIsNone(self.api._capture)

    def test_shell_replacement_needs_the_exe(self):
        r = self.api.activate("action:shell")
        self.assertIn("Only the GameNow.exe", r["message"])


class TvLaunchTests(unittest.TestCase):
    def test_tv_command(self):
        cmd = launcher.tv_command(r"C:\Edge\msedge.exe", "https://www.youtube.com/tv", r"C:\p")
        self.assertEqual(cmd[0], r"C:\Edge\msedge.exe")
        self.assertIn("--app=https://www.youtube.com/tv", cmd)
        self.assertIn("--start-fullscreen", cmd)
        self.assertIn(r"--user-data-dir=C:\p", cmd)
        self.assertTrue(any(a.startswith("--user-agent=") and "TV" in a for a in cmd))

    def test_edge_path(self):
        self.assertIsNone(launcher.edge_path(exists=lambda p: False))
        self.assertTrue(launcher.edge_path(exists=lambda p: True).endswith("msedge.exe"))

    def test_cmdline_probe(self):
        procs = [{"name": "msedge.exe", "cmdline": ["msedge.exe", r"--user-data-dir=C:\Users\me\GameNow\edge-tv"]}]
        probe = launcher.cmdline_probe(r"C:\Users\me\GameNow\edge-tv", "msedge.exe", processes=lambda: procs)
        self.assertTrue(probe())
        other = launcher.cmdline_probe(r"C:\elsewhere", "msedge.exe", processes=lambda: procs, interval=0)
        self.assertFalse(other())

    def test_tv_tile_validation(self):
        config.Tile(config.TV, "YouTube", "https://www.youtube.com/tv")
        with self.assertRaises(ValueError):
            config.Tile(config.TV, "Bad", "ftp://x")


class SettingsLoadTests(unittest.TestCase):
    def test_bad_values_fall_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text('{"settings": {"sounds": "yes", "dim_minutes": 7, "pad_modes": {"a": "mouse", "b": "x"},'
                            ' "recent": {"t": 5, "u": "no"}}}', encoding="utf-8")
            s = config.load_settings(path)
        self.assertTrue(s["sounds"])
        self.assertEqual(s["dim_minutes"], 10)
        self.assertEqual(s["pad_modes"], {"a": "mouse"})
        self.assertEqual(s["recent"], {"t": 5})

    def test_defaults_are_not_shared(self):
        a = config.load_settings(Path("/nonexistent/x.json"))
        a["pad_modes"]["x"] = "mouse"
        self.assertEqual(config.load_settings(Path("/nonexistent/x.json"))["pad_modes"], {})


if __name__ == "__main__":
    unittest.main()


class ActionOrderTests(unittest.TestCase):
    def test_settings_cards_move_and_order_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            api = Api(config_path=path, start_threads=False)
            ids = [i["id"] for i in api.state()["items"]["settings"]]
            api.move(ids[0], 1)
            reloaded = Api(config_path=path, start_threads=False)
            moved = [i["id"] for i in reloaded.state()["items"]["settings"]]
            self.assertEqual(moved[:2], [ids[1], ids[0]])
            self.assertEqual(sorted(moved), sorted(ids))
            reloaded.move(moved[0], -1)   # already first: nothing changes
            self.assertEqual([i["id"] for i in reloaded.state()["items"]["settings"]], moved)

    def test_arrange_keeps_new_items_at_the_end(self):
        items = [{"id": "a"}, {"id": "b"}, {"id": "new"}, {"id": "c"}]
        self.assertEqual([i["id"] for i in web_app.arrange(items, ["c", "a", "b"])], ["c", "a", "b", "new"])
