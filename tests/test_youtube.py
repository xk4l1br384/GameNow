import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import launcher
from gamenow.api import Api


class FallbackUrlTests(unittest.TestCase):
    def test_strips_tv(self):
        self.assertEqual(launcher.tv_fallback_url("https://www.youtube.com/tv"), "https://www.youtube.com/")
        self.assertEqual(launcher.tv_fallback_url("https://www.youtube.com/tv/#/"), "https://www.youtube.com/")
        self.assertEqual(launcher.tv_fallback_url("https://example.com/tvshows"), "https://example.com/tvshows/")


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def _launch(self, edge):
        with mock.patch.object(launcher, "edge_path", return_value=edge), \
                mock.patch.object(self.api, "_open_web", return_value={"refresh": False}) as web, \
                mock.patch.object(launcher, "launch", return_value=(lambda: True, 30.0)) as launch, \
                mock.patch.object(self.api, "_switch_to_running", return_value=False):
            self.api.activate("stock-youtube")
        return web, launch

    def test_tv_interface_with_edge(self):
        web, launch = self._launch("msedge.exe")
        web.assert_not_called()
        launch.assert_called_once()

    def test_regular_site_without_edge(self):
        web, launch = self._launch(None)
        launch.assert_not_called()
        self.assertEqual(web.call_args[0][0].target, "https://www.youtube.com/")

    def test_regular_site_when_chosen(self):
        self.api.activate("action:youtubetv")
        web, launch = self._launch("msedge.exe")
        launch.assert_not_called()
        web.assert_called_once()


if __name__ == "__main__":
    unittest.main()
