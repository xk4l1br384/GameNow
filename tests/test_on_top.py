import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import system
from gamenow.services.common import LAUNCHER_TITLE
from gamenow.web_app import Api


class FakeWindow:
    """Stands in for pywebview's Window: the setter is the blocking cross-thread path."""

    def __init__(self):
        self._Window__on_top = True
        self.setter_calls = []

    @property
    def on_top(self):
        return self._Window__on_top

    @on_top.setter
    def on_top(self, value):
        self.setter_calls.append(value)
        self._Window__on_top = value


class OnTopTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.api.window = FakeWindow()

    def tearDown(self):
        self._tmp.cleanup()

    def test_windows_changes_z_order_without_pywebviews_blocking_setter(self):
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "windows_of", return_value=[5, 9]) as windows, \
                mock.patch.object(system, "window_title", side_effect=lambda h: LAUNCHER_TITLE if h == 9 else "x"), \
                mock.patch.object(system, "set_topmost", return_value=True) as topmost:
            self.api._set_on_top(False)
        windows.assert_called_once_with(os.getpid(), include_hidden=True)
        topmost.assert_called_once_with(9, False)
        self.assertEqual(self.api.window.setter_calls, [])
        self.assertFalse(self.api.window.on_top)   # pywebview's record stays in step

    def test_falls_back_to_pywebview_when_the_window_is_not_found(self):
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "windows_of", return_value=[]), \
                mock.patch.object(system, "set_topmost") as topmost:
            self.api._set_on_top(False)
        topmost.assert_not_called()
        self.assertEqual(self.api.window.setter_calls, [False])

    def test_off_windows_uses_pywebview(self):
        with mock.patch.object(system, "IS_WINDOWS", False):
            self.api._set_on_top(False)
        self.assertEqual(self.api.window.setter_calls, [False])

    def test_set_topmost_is_a_no_op_off_windows(self):
        with mock.patch.object(system, "IS_WINDOWS", False):
            self.assertFalse(system.set_topmost(9, True))


if __name__ == "__main__":
    unittest.main()
