import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow.api import Api
from gamenow.services import notices


class PureTests(unittest.TestCase):
    def test_battery_alerts_once_per_drop(self):
        self.assertEqual(notices.battery_alerts({}, {0: "low"}), ["Controller 1 battery is low"])
        self.assertEqual(notices.battery_alerts({0: "low"}, {0: "low"}), [])
        self.assertEqual(notices.battery_alerts({0: "low"}, {0: "empty"}), ["Controller 1 battery is almost empty"])
        self.assertEqual(notices.battery_alerts({0: "empty"}, {0: "low"}), [])
        self.assertEqual(notices.battery_alerts({4: "full"}, {4: "wired", 1: "medium"}), [])

    def test_finished_downloads(self):
        before = {"1": "Elden Ring", "2": "Hades II"}
        now = [{"appid": "2", "name": "Hades II", "state": "downloading"}]
        self.assertEqual(notices.finished_downloads(before, now), ["Elden Ring"])


class MenuTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        p = mock.patch("gamenow.system.top_windows", return_value=[])
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_notifications_in_menu_and_clear(self):
        ids = [i["id"] for i in self.api.menu_state()["items"]]
        self.assertNotIn("notices", ids)
        with mock.patch.object(self.api, "_run_js") as js:
            self.api._notify("Elden Ring is ready to play")
        js.assert_called_once()                          # banner while GameNow is on screen
        item = next(i for i in self.api.menu_state()["items"] if i["id"] == "notices")
        self.assertEqual(item["label"], "Notifications (1)")
        self.assertEqual(item["children"][0]["label"], "Elden Ring is ready to play")
        self.api.menu_action("notices-clear")
        self.assertNotIn("notices", [i["id"] for i in self.api.menu_state()["items"]])

    def test_no_banner_while_a_game_is_in_front(self):
        self.api.hidden = True
        with mock.patch.object(self.api, "_run_js") as js:
            self.api._notify("x")
        js.assert_not_called()

    def test_history_is_capped(self):
        with mock.patch.object(self.api, "_run_js"):
            for i in range(30):
                self.api._notify(f"n{i}")
        item = next(i for i in self.api.menu_state()["items"] if i["id"] == "notices")
        self.assertEqual(len(item["children"]), notices.KEEP + 1)     # plus Clear all
        self.assertEqual(item["children"][0]["label"], "n29")


if __name__ == "__main__":
    unittest.main()
