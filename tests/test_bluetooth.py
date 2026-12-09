import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import bluetooth
from gamenow.api import Api


class KindTests(unittest.TestCase):
    def test_classes(self):
        self.assertEqual(bluetooth.device_kind(0x002508), "controller")   # peripheral, gamepad
        self.assertEqual(bluetooth.device_kind(0x002504), "controller")   # joystick
        self.assertEqual(bluetooth.device_kind(0x002540), "keyboard")
        self.assertEqual(bluetooth.device_kind(0x002580), "mouse")
        self.assertEqual(bluetooth.device_kind(0x240404), "headset")      # audio, wearable headset
        self.assertEqual(bluetooth.device_kind(0x240418), "headphones")
        self.assertEqual(bluetooth.device_kind(0x240414), "speaker")
        self.assertEqual(bluetooth.device_kind(0x5A020C), "phone")
        self.assertEqual(bluetooth.device_kind(0), "other")

    def test_not_windows(self):
        self.assertIsNone(bluetooth.paired_devices())


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_card_opens_device_list(self):
        devices = [{"name": "DualSense", "kind": "controller", "icon": "x", "connected": True}]
        with mock.patch.object(bluetooth, "paired_devices", return_value=devices):
            r = self.api.activate("action:bluetooth")
        self.assertEqual(r["open"], "bluetooth")
        self.assertEqual(r["bluetooth"], {"available": True, "devices": devices})

    def test_pairing_opens_windows_settings_with_mouse_mode(self):
        from gamenow import win
        from gamenow.services import network
        with mock.patch.object(win, "IS_WINDOWS", True), \
                mock.patch.object(win, "open_uri", create=True) as open_uri, \
                mock.patch.object(self.api, "_hide") as hide:
            self.api.activate("action:bt-pair")
        open_uri.assert_called_once_with("ms-settings:bluetooth")
        hide.assert_called_once()
        self.assertEqual(self.api.active_tile.id, network.WINDOWS_SETTINGS.id)
        self.assertEqual(self.api._pad_mode(self.api.active_tile), "mouse")
        self.assertIsNotNone(self.api.watch)


if __name__ == "__main__":
    unittest.main()
