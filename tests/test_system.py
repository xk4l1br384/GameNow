import unittest
from types import SimpleNamespace as NS

from gamenow import system


def stat(up=True):
    return NS(isup=up)


def addr(ip):
    return NS(address=ip)


class NetworkTests(unittest.TestCase):
    def test_ethernet_beats_wifi(self):
        stats = {"Wi-Fi": stat(), "Ethernet": stat()}
        addrs = {"Wi-Fi": [addr("192.168.1.5")], "Ethernet": [addr("192.168.1.6")]}
        self.assertEqual(system.network_kind(stats, addrs), "ethernet")

    def test_wifi_only(self):
        self.assertEqual(system.network_kind({"Wi-Fi": stat()}, {"Wi-Fi": [addr("10.0.0.2")]}), "wifi")

    def test_self_assigned_or_down_is_offline(self):
        stats = {"Ethernet": stat(), "Wi-Fi": stat(up=False)}
        addrs = {"Ethernet": [addr("169.254.3.4"), addr("fe80::1")], "Wi-Fi": [addr("10.0.0.2")]}
        self.assertEqual(system.network_kind(stats, addrs), "offline")

    def test_virtual_adapters_ignored(self):
        stats = {"vEthernet (WSL)": stat(), "Loopback Pseudo-Interface 1": stat()}
        addrs = {"vEthernet (WSL)": [addr("172.20.0.1")], "Loopback Pseudo-Interface 1": [addr("127.0.0.1")]}
        self.assertEqual(system.network_kind(stats, addrs), "offline")


class ProtectedTests(unittest.TestCase):
    def test_gamenow_and_windows_processes_are_protected(self):
        self.assertTrue(system.is_protected(1234, "GameNow.exe", {1234}))
        self.assertTrue(system.is_protected(500, "explorer.exe", set()))
        self.assertTrue(system.is_protected(4, "System", set()))
        self.assertFalse(system.is_protected(900, "eldenring.exe", {1234}))


class OffWindowsTests(unittest.TestCase):
    def test_actions_are_harmless_off_windows(self):
        if system.IS_WINDOWS:
            self.skipTest("Windows")
        system.tap("lwin", "alt", "b")
        system.mouse_move(5, 5)
        system.volume("up")
        self.assertEqual(system.foreground(), (0, 0, ""))
        self.assertEqual(system.shell_value(), "")


if __name__ == "__main__":
    unittest.main()


class TaskbarTests(unittest.TestCase):
    def test_marker_tracks_hidden_taskbar(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "GameNow" / "taskbar_hidden"
            with mock.patch.object(system, "TASKBAR_MARKER", marker), \
                 mock.patch.object(system, "IS_WINDOWS", True), \
                 mock.patch.object(system, "_taskbars", return_value=[]), \
                 mock.patch.object(system, "_u32"):
                system.set_taskbar_visible(False)
                self.assertTrue(marker.exists())
                system.repair_taskbar()
                self.assertFalse(marker.exists())


class DockRightTests(unittest.TestCase):
    def test_panel_sits_flush_with_the_right_edge(self):
        x, y, w, h = system.dock_right(3840, 2160)
        self.assertEqual((x + w, y, h), (3840, 0, 2160))
        self.assertEqual(w, 1152)

    def test_minimum_width_never_exceeds_the_screen(self):
        self.assertEqual(system.dock_right(400, 300), (0, 0, 400, 300))
        self.assertEqual(system.dock_right(1280, 720)[2], 460)


class DockBottomTests(unittest.TestCase):
    def test_centered_and_bounded_on_multiple_screens(self):
        for width, height in ((1280, 720), (1920, 1080), (3840, 2160), (400, 300), (1, 1)):
            with self.subTest(width=width, height=height):
                x, y, w, h = system.dock_bottom(width, height)
                self.assertGreater(w, 0)
                self.assertGreater(h, 0)
                self.assertGreaterEqual(x, 0)
                self.assertGreaterEqual(y, 0)
                self.assertLessEqual(x + w, width)
                self.assertLessEqual(y + h, height)
                self.assertLessEqual(abs(x - (width - x - w)), 1)
                if height >= 300:
                    self.assertLess(y + h, height)

    def test_dock_is_compact_at_tv_resolutions(self):
        for width, height in ((1920, 1080), (3840, 2160)):
            x, y, w, h = system.dock_bottom(width, height)
            self.assertLessEqual(w, int(width * 0.67))
            self.assertLessEqual(h, int(height * 0.35))

    def test_prism_native_fallback_width(self):
        self.assertEqual(system.dock_bottom(1920,1080)[2],921)
        self.assertEqual(system.dock_bottom(3840,2160)[2],1843)


class OwnPidsTests(unittest.TestCase):
    ME = 500
    ME_EXE = r"C:\Program Files\GameNow\GameNow.exe"
    WV_EXE = r"C:\Program Files (x86)\Microsoft\EdgeWebView\Application\msedgewebview2.exe"

    def test_includes_host_webview2_tree_and_frozen_bootloader_parent(self):
        parent = {"pid": 400, "name": "GameNow.exe", "exe": self.ME_EXE, "create_time": 100.0}
        procs = [
            {"pid": 401, "ppid": 400, "name": "sibling.exe", "exe": r"C:\Other\sibling.exe", "create_time": 101.0},
            {"pid": 510, "ppid": 500, "name": "msedgewebview2.exe", "exe": self.WV_EXE, "create_time": 102.0},
            {"pid": 511, "ppid": 510, "name": "msedgewebview2.exe", "exe": self.WV_EXE, "create_time": 103.0},
            {"pid": 512, "ppid": 511, "name": "msedgewebview2.exe", "exe": self.WV_EXE, "create_time": 104.0},
        ]
        found = system.own_pids_from(self.ME, self.ME_EXE, 101.0, parent, procs, frozen=True)
        self.assertEqual(found, {400, 500, 510, 511, 512})

    def test_parent_rules_exclude_foreign_or_non_frozen_and_fallback_name_when_unreadable(self):
        foreign = {"pid": 300, "name": "explorer.exe", "exe": r"C:\Windows\explorer.exe", "create_time": 50.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, foreign, (), frozen=True), {self.ME})
        same_exe = {"pid": 400, "name": "GameNow.exe", "exe": self.ME_EXE, "create_time": 100.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, same_exe, (), frozen=False), {self.ME})
        unreadable = {"pid": 400, "name": "GameNow.exe", "exe": "", "create_time": 100.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, unreadable, (), frozen=True), {400, self.ME})
        reused = {"pid": 400, "name": "GameNow.exe", "exe": self.ME_EXE, "create_time": 105.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, reused, (), frozen=True), {self.ME})

    def test_excludes_launched_apps_their_webview2_steam_edge_and_source_python(self):
        procs = [
            # Launched VacuumTube Electron app and its own renderer/GPU children
            {"pid": 600, "ppid": 500, "name": "VacuumTube.exe", "exe": r"C:\Apps\VacuumTube\VacuumTube.exe", "create_time": 110.0},
            {"pid": 601, "ppid": 600, "name": "VacuumTube.exe", "exe": r"C:\Apps\VacuumTube\VacuumTube.exe", "create_time": 111.0},
            # Launched local game hosting its own WebView2 (must NOT be reached by filter-after)
            {"pid": 700, "ppid": 500, "name": "GameLauncher.exe", "exe": r"C:\Games\Launcher.exe", "create_time": 110.0},
            {"pid": 701, "ppid": 700, "name": "msedgewebview2.exe", "exe": self.WV_EXE, "create_time": 112.0},
            # Cold-started Steam + game grandchild
            {"pid": 800, "ppid": 500, "name": "steam.exe", "exe": r"C:\Steam\steam.exe", "create_time": 110.0},
            {"pid": 801, "ppid": 800, "name": "Hades.exe", "exe": r"C:\Steam\Hades.exe", "create_time": 115.0},
            # Edge TV window
            {"pid": 900, "ppid": 500, "name": "msedge.exe", "exe": r"C:\Edge\msedge.exe", "create_time": 110.0},
            # Source run child python.exe
            {"pid": 950, "ppid": 500, "name": "python.exe", "exe": r"C:\Tools\python.exe", "create_time": 110.0},
            # GameNow's own WebView2
            {"pid": 510, "ppid": 500, "name": "msedgewebview2.exe", "exe": self.WV_EXE, "create_time": 102.0},
            # Stale ppid orphan created BEFORE its supposed parent (PID reuse)
            {"pid": 960, "ppid": 510, "name": "msedgewebview2.exe", "exe": self.WV_EXE, "create_time": 90.0},
        ]
        found = system.own_pids_from(self.ME, self.ME_EXE, 101.0, None, procs, frozen=False)
        self.assertEqual(found, {500, 510})

    def test_cycle_and_max_nodes_bound_and_psutil_error_fallback(self):
        from unittest import mock
        procs = [
            {"pid": 501, "ppid": 500, "name": "msedgewebview2.exe", "create_time": 10.0},
            {"pid": 502, "ppid": 501, "name": "msedgewebview2.exe", "create_time": 11.0},
            {"pid": 503, "ppid": 502, "name": "msedgewebview2.exe", "create_time": 12.0},
            {"pid": 501, "ppid": 503, "name": "msedgewebview2.exe", "create_time": 10.0},
        ]
        found = system.own_pids_from(500, self.ME_EXE, 9.0, None, procs, max_nodes=3)
        self.assertEqual(len(found), 3)
        self.assertIn(500, found)

        with mock.patch("psutil.Process", side_effect=RuntimeError("boom")):
            self.assertEqual(system.own_pids(), {system.os.getpid()})

