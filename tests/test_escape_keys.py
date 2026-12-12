"""Issue #28: Escape on the launcher page. The gesture itself is in gamenow/web/escape.js
(tests/js/escape.test.js); these cover the two Python actions the page asks for."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from gamenow import config, system
from gamenow.api import Api


class EscapeActionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.api = Api(config_path=Path(self.tmp.name) / "config.json", start_threads=False)

    def test_tap_opens_the_control_centre_over_the_launcher(self):
        with patch.object(self.api, "_open_menu") as open_menu:
            r = self.api.activate("action:controlcentre")
        open_menu.assert_called_once_with()
        self.assertEqual(r, {"refresh": False})

    def test_tap_does_nothing_unless_the_launcher_is_on_screen(self):
        cases = {"hidden": True, "web_mode": True, "menu_open": True,
                 "launching": config.Tile(kind=config.PROGRAM, name="T", target="x")}
        for attr, value in cases.items():
            with self.subTest(attr):
                api = Api(config_path=Path(self.tmp.name) / f"{attr}.json", start_threads=False)
                setattr(api, attr, value)
                with patch.object(api, "_open_menu") as open_menu:
                    api.activate("action:controlcentre")
                open_menu.assert_not_called()

    def test_hold_uses_the_normal_exit_path_once(self):
        api = self.api
        api.window = Mock()
        with patch.object(api, "_shell_on", return_value=False), \
             patch.object(api, "_close_auxiliary_windows"), \
             patch.object(system, "repair_taskbar"), \
             patch("threading.Timer") as timer:
            api.activate("action:exit")
            api.activate("action:exit")   # a second request after shutdown began is ignored
        self.assertTrue(api._shutdown.is_set())
        self.assertEqual(api.exit_code, 0)
        self.assertEqual(timer.call_count, 1)

    def test_exit_never_leaves_a_black_screen_when_gamenow_is_the_shell(self):
        with patch.object(self.api, "_shell_on", return_value=True), \
             patch.object(system, "explorer_running", return_value=False), \
             patch.object(system, "start_explorer") as start, \
             patch.object(self.api, "request_exit") as request:
            self.api.activate("action:exit")
        start.assert_called_once_with()
        request.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
