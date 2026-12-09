import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import system
from gamenow.api import Api


class SwitchableTests(unittest.TestCase):
    def test_skips_gamenow_and_windows_processes(self):
        windows = [(1, 100, "Notepad"), (2, 4, "System"), (3, 200, "Explorer"), (4, 300, "GameNow"),
                   (5, 400, "Game")]
        names = {100: "notepad.exe", 200: "explorer.exe", 300: "GameNow.exe", 400: "game.exe"}
        out = system.switchable(windows, names, own={300})
        self.assertEqual([w[0] for w in out], [1, 5])

    def test_limit(self):
        windows = [(i, 1000 + i, f"w{i}") for i in range(20)]
        self.assertEqual(len(system.switchable(windows, {}, set(), limit=8)), 8)


class MenuSwitchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.windows = [(11, 500, "Spotify"), (12, os.getpid(), "GameNow")]
        p = mock.patch.object(system, "top_windows", side_effect=lambda: list(self.windows))
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(system, "process_name", return_value="app.exe")
        q.start()
        self.addCleanup(q.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_menu_lists_other_apps(self):
        items = self.api.menu_state()["items"]
        switch = next(i for i in items if i["id"] == "switcher")
        self.assertEqual([(c["arg"], c["label"]) for c in switch["children"]], [("11", "Spotify")])

    def test_no_switcher_without_other_apps(self):
        self.windows = [(12, os.getpid(), "GameNow")]
        self.assertNotIn("switcher", [i["id"] for i in self.api.menu_state()["items"]])

    def test_switch_only_to_an_offered_window(self):
        with mock.patch.object(system, "force_foreground") as fg, \
                mock.patch.object(self.api, "_hide") as hide:
            self.api._switch_to("999")
            self.api._switch_to("not a number")
            fg.assert_not_called()
            self.api._switch_to("11")
            fg.assert_called_once_with(11)
            hide.assert_called_once()
        self.assertIsNone(self.api.active_tile)


class MediaTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_media_menu_and_keys(self):
        with mock.patch.object(system, "top_windows", return_value=[]):
            media = next(i for i in self.api.menu_state()["items"] if i["id"] == "media")
        self.assertEqual([c["arg"] for c in media["children"]], ["playpause", "next", "prev"])
        with mock.patch.object(system, "tap") as tap:
            self.api.menu_action("media", "next")
            self.api.menu_action("media", "rm -rf")
        tap.assert_called_once_with("media_next")


class ConnectionsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_menu_opens_page_screens(self):
        with mock.patch.object(system, "top_windows", return_value=[]):
            item = next(i for i in self.api.menu_state()["items"] if i["id"] == "connections")
        self.assertEqual([c["arg"] for c in item["children"]], ["wifi", "bluetooth"])
        self.api.hidden = True
        with mock.patch.object(self.api, "_restore") as restore, \
                mock.patch.object(self.api, "_run_js") as js:
            self.api._open_page_screen("wifi")
        restore.assert_called_once()
        self.assertIn('openScreen("wifi")', js.call_args[0][0])
        with mock.patch("threading.Timer") as timer:
            self.api.menu_action("open-page", "evil")
        timer.assert_not_called()


class LookTests(unittest.TestCase):
    def test_control_centre_follows_theme_and_accessibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            api.activate("action:contrast")
            with mock.patch.object(system, "top_windows", return_value=[]):
                look = api.menu_state()["look"]
        self.assertEqual(look["theme"], "obsidian")
        self.assertTrue(look["highContrast"])
        self.assertEqual(look["textSize"], "normal")


if __name__ == "__main__":
    unittest.main()
