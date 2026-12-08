import ctypes
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import audio, display, telemetry
from gamenow.web_app import Api


class StructTests(unittest.TestCase):
    def test_sizes_match_windows_headers(self):
        self.assertEqual(ctypes.sizeof(display.DEVMODEW), 220)
        self.assertEqual(ctypes.sizeof(display.MONITORINFOEXW), 104)
        self.assertEqual(ctypes.sizeof(display.PATH_INFO), 72)
        self.assertEqual(ctypes.sizeof(display.MODE_INFO), 64)
        self.assertEqual(ctypes.sizeof(display.HEADER), 20)
        self.assertEqual(ctypes.sizeof(display.SOURCE_NAME), 84)
        self.assertEqual(ctypes.sizeof(display.ADVANCED_COLOR_INFO), 32)
        self.assertEqual(ctypes.sizeof(display.SET_ADVANCED_COLOR), 24)
        self.assertEqual(ctypes.sizeof(audio._PROPERTYKEY), 20)
        self.assertEqual(ctypes.sizeof(audio._PROPVARIANT), 8 + 2 * ctypes.sizeof(ctypes.c_void_p))

    def test_device_name_round_trip(self):
        self.assertEqual(display._text(display._units("\\\\.\\DISPLAY2")), "\\\\.\\DISPLAY2")


class DisplayLogicTests(unittest.TestCase):
    MODES = [(1920, 1080, 32, 60), (1920, 1080, 32, 120), (1920, 1080, 32, 60), (1920, 1080, 32, 1),
             (3840, 2160, 32, 60), (1920, 1080, 16, 100), (1920, 1080, 32, 100)]

    def test_rates_at_current_resolution(self):
        self.assertEqual(display.rates_for(self.MODES, (1920, 1080, 32, 120)), [60, 100, 120])
        self.assertEqual(display.rates_for(self.MODES, (3840, 2160, 32, 60)), [60])

    def test_next_rate_wraps(self):
        self.assertEqual(display.next_rate([60, 100, 120], 120, 1), 60)
        self.assertEqual(display.next_rate([60, 100, 120], 60, -1), 120)
        self.assertEqual(display.next_rate([60, 100, 120], 59, 1), 60)
        self.assertIsNone(display.next_rate([], 60, 1))

    def test_hdr_bits(self):
        self.assertEqual(display.hdr_state(0b0011), {"supported": True, "enabled": True, "force_disabled": False})
        self.assertEqual(display.hdr_state(0b1001)["force_disabled"], True)
        self.assertFalse(display.hdr_state(0)["supported"])


class AudioLogicTests(unittest.TestCase):
    DEVICES = [{"id": "a", "name": "TV"}, {"id": "b", "name": "Headset"}, {"id": "c", "name": "Speakers"}]

    def test_next_device(self):
        self.assertEqual(audio.next_device(self.DEVICES, "a", 1)["id"], "b")
        self.assertEqual(audio.next_device(self.DEVICES, "a", -1)["id"], "c")
        self.assertEqual(audio.next_device(self.DEVICES, "zz", 1)["id"], "a")
        self.assertIsNone(audio.next_device([], "a", 1))


class GpuTests(unittest.TestCase):
    def test_busiest_engine_summed_over_processes(self):
        items = [
            ("pid_100_luid_0x00000000_0x0000D1A4_phys_0_eng_0_engtype_3D", 30.0),
            ("pid_200_luid_0x00000000_0x0000D1A4_phys_0_eng_0_engtype_3D", 25.5),
            ("pid_200_luid_0x00000000_0x0000D1A4_phys_0_eng_4_engtype_VideoDecode", 40.0),
            ("pid_300_luid_0x00000000_0x0000AAAA_phys_0_eng_0_engtype_3D", 10.0),   # other adapter
        ]
        self.assertEqual(telemetry.gpu_total(items), 56)
        self.assertEqual(telemetry.gpu_total([("x_engtype_3D", 80.0), ("y_engtype_3D", 70.0)]), 100)
        self.assertEqual(telemetry.gpu_total([]), 0)

    def test_sample_has_cpu_and_ram(self):
        try:
            import psutil  # noqa: F401
        except ImportError:
            self.skipTest("psutil not installed")
        out = telemetry.sample()
        self.assertIn("cpu", out)
        self.assertTrue(0 <= out["ram"] <= 100)


class MenuTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.outputs = {"devices": [{"id": "a", "name": "TV"}, {"id": "b", "name": "Headset"}], "default": "a"}

    def tearDown(self):
        self._tmp.cleanup()

    def _items(self):
        return {i["id"]: i for i in self.api.menu_state()["items"]}

    def test_items_when_hardware_answers(self):
        with mock.patch.object(audio, "devices", return_value=self.outputs), \
                mock.patch.object(display, "refresh_info", return_value={"current": 120, "rates": [60, 120]}), \
                mock.patch.object(display, "hdr", return_value={"supported": True, "enabled": False,
                                                                "force_disabled": False}):
            items = self._items()
        self.assertEqual(items["output"]["value"], "TV")
        self.assertEqual(items["refresh"]["value"], "120 Hz")
        self.assertEqual((items["hdr"]["label"], items["hdr"]["value"]), ("HDR", "Off"))

    def test_fallbacks(self):
        with mock.patch.object(audio, "devices", return_value=None), \
                mock.patch.object(display, "refresh_info", return_value=None), \
                mock.patch.object(display, "hdr", return_value=None):
            items = self._items()   # nothing answers
        self.assertNotIn("output", items)
        self.assertNotIn("refresh", items)
        self.assertEqual(items["hdr"]["label"], "Toggle HDR")
        with mock.patch.object(display, "hdr", return_value={"supported": False, "enabled": False,
                                                             "force_disabled": False}):
            self.assertNotIn("hdr", self._items())   # this screen has no HDR

    def test_switch_output(self):
        with mock.patch.object(audio, "devices", return_value=self.outputs), \
                mock.patch.object(audio, "set_default", return_value=True) as set_default:
            self.assertEqual(self.api.menu_action("output", "next"), {"refresh": True})
        set_default.assert_called_once_with("b")
        with mock.patch.object(audio, "devices", return_value=self.outputs), \
                mock.patch.object(audio, "set_default", return_value=False):
            self.assertIn("message", self.api.menu_action("output", "prev"))

    def test_change_refresh_rate(self):
        with mock.patch.object(display, "refresh_info", return_value={"current": 120, "rates": [60, 100, 120]}), \
                mock.patch.object(display, "monitor_device", return_value="\\\\.\\DISPLAY1"), \
                mock.patch.object(display, "set_refresh", return_value=True) as set_refresh:
            self.api.menu_action("refresh", "prev")
        set_refresh.assert_called_once_with("\\\\.\\DISPLAY1", 100)

    def test_hdr_direct_or_shortcut(self):
        with mock.patch.object(display, "hdr", return_value={"supported": True, "enabled": True,
                                                             "force_disabled": False}), \
                mock.patch.object(display, "monitor_device", return_value=None), \
                mock.patch.object(display, "set_hdr", return_value=True) as set_hdr:
            self.assertEqual(self.api.menu_action("hdr"), {"refresh": True})
        set_hdr.assert_called_once_with(None, False)
        with mock.patch.object(display, "hdr", return_value=None), mock.patch("threading.Timer") as timer:
            self.api.menu_action("hdr")   # no DisplayConfig answer: Win+Alt+B after closing the menu
        timer.assert_called_once()

    def test_status_action_includes_perf(self):
        self.assertIn("perf", self.api.menu_action("status")["status"])


if __name__ == "__main__":
    unittest.main()
