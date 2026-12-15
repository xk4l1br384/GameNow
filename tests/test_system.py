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

    def test_parent_and_child_strict_vs_conservative_protection(self):
        foreign = {"pid": 300, "name": "explorer.exe", "exe": r"C:\Windows\explorer.exe", "create_time": 50.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, foreign, (), frozen=True), {self.ME})
        same_exe = {"pid": 400, "name": "GameNow.exe", "exe": self.ME_EXE, "create_time": 100.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, same_exe, (), frozen=False), {self.ME})
        # Strict mode (foreground authority) rejects unreadable parent path and missing timestamps.
        unreadable = {"pid": 400, "name": "GameNow.exe", "exe": "", "create_time": 100.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, unreadable, (), frozen=True, strict=True), {self.ME})
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, unreadable, (), frozen=True, strict=False), {400, self.ME})
        missing_ts_parent = {"pid": 400, "name": "GameNow.exe", "exe": self.ME_EXE, "create_time": None}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, missing_ts_parent, (), frozen=True, strict=True), {self.ME})
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, missing_ts_parent, (), frozen=True, strict=False), {400, self.ME})
        reused = {"pid": 400, "name": "GameNow.exe", "exe": self.ME_EXE, "create_time": 105.0}
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, reused, (), frozen=True), {self.ME})
        # Strict mode also excludes WebView2 children whose creation time is unknown,
        # while conservative Close protection (strict=False) retains them.
        wv_unknown_ts = [
            {"pid": 510, "ppid": self.ME, "name": "msedgewebview2.exe", "create_time": None},
            {"pid": 511, "ppid": self.ME, "name": "msedgewebview2.exe", "create_time": 102.0},
        ]
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, None, wv_unknown_ts, strict=True), {self.ME, 511})
        self.assertEqual(system.own_pids_from(self.ME, self.ME_EXE, 101.0, None, wv_unknown_ts, strict=False), {self.ME, 510, 511})

    def test_pid_matches_and_kill_tree_require_positive_identity(self):
        from unittest import mock
        import psutil
        self.assertFalse(system.pid_matches(0, 100.0))
        self.assertFalse(system.pid_matches(900, None))
        with mock.patch.object(psutil, "pid_exists", return_value=True), \
                mock.patch.object(psutil, "Process", side_effect=psutil.AccessDenied(900)):
            self.assertFalse(system.pid_matches(900, 100.0))
        reused_proc = mock.Mock(create_time=mock.Mock(return_value=200.0), status=mock.Mock(return_value="running"),
                                name=mock.Mock(return_value="other.exe"))
        with mock.patch.object(psutil, "pid_exists", return_value=True), \
                mock.patch.object(psutil, "Process", return_value=reused_proc), \
                mock.patch.object(system, "own_pids", return_value={self.ME}):
            self.assertFalse(system.pid_matches(900, 100.0))
            self.assertFalse(system.kill_tree(900, started_at=100.0))
            reused_proc.kill.assert_not_called()

    def test_force_foreground_skips_alt_and_restore_when_already_front(self):
        from unittest import mock
        u32 = mock.Mock()
        u32.GetForegroundWindow.return_value = 77
        u32.IsIconic.return_value = False
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "_u32", return_value=u32), \
                mock.patch.object(system, "tap") as tap:
            system.force_foreground(77)
        tap.assert_not_called()
        u32.ShowWindow.assert_not_called()
        u32.SetForegroundWindow.assert_not_called()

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


class FullscreenDetectionTests(unittest.TestCase):
    def test_f11_vk_mapped(self):
        self.assertEqual(system.VK["f11"], 0x7A)

    def test_is_window_fullscreen_states(self):
        import ctypes
        from types import SimpleNamespace
        from unittest import mock

        class _FakeRect(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        fake_wintypes = system.wintypes or SimpleNamespace(HWND=ctypes.c_void_p, RECT=_FakeRect)

        class FakeUser32:
            def __init__(self, *, is_win=True, visible=True, iconic=False, rect=(0, 0, 1920, 1080), style=0):
                self.is_win = is_win
                self.visible = visible
                self.iconic = iconic
                self.rect = rect
                self.style = style

            def IsWindow(self, _h):
                return 1 if self.is_win else 0

            def IsWindowVisible(self, _h):
                return 1 if self.visible else 0

            def IsIconic(self, _h):
                return 1 if self.iconic else 0

            def GetWindowRect(self, _h, rect_ptr):
                r = ctypes.cast(rect_ptr, ctypes.POINTER(fake_wintypes.RECT)).contents
                r.left, r.top, r.right, r.bottom = self.rect
                return 1

            def GetWindowLongW(self, _h, _idx):
                return self.style

        with mock.patch.object(system, "IS_WINDOWS", False):
            self.assertIsNone(system.is_window_fullscreen(123))

        with mock.patch.object(system, "wintypes", fake_wintypes), \
                mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "monitor_rect", return_value=(0, 0, 1920, 1080)):
            with mock.patch.object(system, "_u32", return_value=FakeUser32(rect=(0, 0, 1920, 1080), style=0)):
                self.assertTrue(system.is_window_fullscreen(123))
            with mock.patch.object(system, "_u32", return_value=FakeUser32(rect=(100, 100, 1380, 820), style=0)):
                self.assertFalse(system.is_window_fullscreen(123))
            with mock.patch.object(system, "_u32", return_value=FakeUser32(rect=(0, 0, 1920, 1080), style=0x00C00000)):
                self.assertFalse(system.is_window_fullscreen(123))
            with mock.patch.object(system, "_u32", return_value=FakeUser32(iconic=True)):
                self.assertFalse(system.is_window_fullscreen(123))
            with mock.patch.object(system, "_u32", return_value=FakeUser32(visible=False)):
                self.assertIsNone(system.is_window_fullscreen(123))


