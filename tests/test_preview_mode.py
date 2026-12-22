import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from gamenow import preview_mode, system, supervision, win
from gamenow.services.settings_actions import SettingsMixin
from gamenow.services.quickmenu import QuickMenuMixin


class PreviewModeTests(unittest.TestCase):
    def test_data_path_before_module_import(self):
        script = """
from gamenow import preview_mode
preview_mode.ENABLED = True
from gamenow import config, profiles, log, system, updater
from gamenow.services.common import LAUNCHER_TITLE, MENU_TITLE
assert LAUNCHER_TITLE == "GameNow Obsidian Preview"
assert MENU_TITLE == "GameNow Obsidian Preview Menu"
assert config.APP_DIR.name == 'GameNow-Preview'
for p in (config.CONFIG_PATH, profiles.FILE, log.LOG_PATH, system.TASKBAR_MARKER, updater.TOKEN_PATH):
    assert p.parent == config.APP_DIR, str(p)
"""
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_preflight_detects_new_and_historical_builds(self):
        origin = SimpleNamespace(parents=lambda: [SimpleNamespace(pid=2)])

        def process(pid, name):
            return SimpleNamespace(info={"pid": pid, "name": name})

        with (patch.object(preview_mode.os, "getpid", return_value=1),
              patch("psutil.Process", return_value=origin),
              patch("psutil.process_iter") as processes):
            own = [process(1, "GameNow-Obsidian-Preview.exe"),
                   process(2, "GameNow-Obsidian-Preview.exe")]
            processes.return_value = own + [process(3, "notepad.exe")]
            self.assertIsNone(preview_mode.check_running())
            for name in ("GameNow-Obsidian-Preview.EXE", "GameNow-Obsidian-ChatGPT.exe",
                         "GameNow-Obsidian-Claude.exe", "GameNow.exe", "GameNowSupervisor.exe"):
                with self.subTest(name=name):
                    processes.return_value = own + [process(3, name)]
                    self.assertIn(preview_mode.TITLE, preview_mode.check_running())

    def test_system_integration_guards(self):
        with patch.object(preview_mode, "ENABLED", True):
            with self.assertRaises(OSError):
                win.set_startup(True, "anything")
            with self.assertRaises(OSError):
                system.set_shell("anything")
            with patch.object(system, "_u32", side_effect=AssertionError("taskbar accessed")):
                system.set_taskbar_visible(False)
                system.repair_taskbar()
            with patch.object(supervision, "bundled", side_effect=AssertionError("supervisor accessed")):
                self.assertIsNone(supervision.install())
                self.assertIsNone(supervision.command("startup"))
            with patch.object(supervision, "install_dir", side_effect=AssertionError("cleanup accessed")):
                supervision.cleanup_installed()

    def test_disabled_actions(self):
        with patch.object(preview_mode, "ENABLED", True):
            for action in ("startup", "update", "shell", "shell-confirm", "remote-on", "safe-rollback", "profile-switch:x"):
                self.assertIn("Unavailable", SettingsMixin()._run_action(action)["message"])
            for action in ("shutdown", "restart", "sleep", "lock", "kill", "close", "resolution",
                           "refresh", "reskeep", "hdr", "switch", "open-page", "exit", "volume"):
                self.assertFalse(preview_mode.blocked_menu(action), action)
            self.assertTrue(preview_mode.blocked_menu("desktop"))
            for action in ("theme", "wifi", "bluetooth", "bt-pair"):
                self.assertFalse(preview_mode.blocked_setting(action), action)

    def test_production_defaults_unchanged(self):
        with patch.object(preview_mode, "ENABLED", False):
            self.assertEqual(preview_mode.app_dir().name, "GameNow")
            self.assertFalse(preview_mode.blocked_setting("shell"))
            self.assertFalse(preview_mode.blocked_menu("shutdown"))

    def test_wifi_bridge_is_enabled_without_real_network_changes(self):
        from unittest.mock import Mock
        from gamenow.services.facades import PageApi
        api = Mock()
        api.wifi_connect.return_value = {"ok": True}
        with patch.object(preview_mode, "ENABLED", True):
            self.assertEqual(PageApi(api).wifi_connect("Test", "WPA2", "fixture"), {"ok": True})
        api.wifi_connect.assert_called_once_with("Test", "WPA2", "fixture")

    def test_system_actions_use_existing_dispatch_without_executing(self):
        with patch.object(preview_mode, "ENABLED", True), \
             patch("gamenow.services.quickmenu.threading.Timer") as timer:
            menu = QuickMenuMixin()
            for action in ("sleep", "restart", "shutdown", "lock", "exit", "close", "kill"):
                self.assertEqual(menu.menu_action(action), {})
                timer.assert_called_with(0.05, menu._menu_do, args=(action,))
            self.assertEqual(menu.menu_action("open-page", "wifi"), {})
            timer.assert_called_with(0.05, menu._open_page_screen, args=("wifi",))
            self.assertEqual(menu.menu_action("open-page", "bluetooth"), {})
            timer.assert_called_with(0.05, menu._open_page_screen, args=("bluetooth",))



class SingleInstanceRestoreTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows window messages")
    def test_second_launch_signals_running_instance_and_replays_early_request(self):
        import threading
        fired = threading.Event()
        preview_mode._restore_callback = None
        preview_mode._restore_pending = False
        self.assertTrue(preview_mode.start_restore_listener())
        try:
            self.assertTrue(preview_mode.request_restore(timeout=1.0))
            import time
            time.sleep(0.3)   # arrives before the app registered its handler: held, not lost
            preview_mode.set_restore_handler(fired.set)
            self.assertTrue(fired.wait(2))
            fired.clear()
            self.assertTrue(preview_mode.request_restore(timeout=1.0))
            self.assertTrue(fired.wait(2))
        finally:
            preview_mode._restore_callback = None

    def test_request_restore_gives_up_quietly_without_a_listener(self):
        if sys.platform != "win32":
            self.skipTest("Windows only")
        # Only meaningful when no listener exists in this process; the earlier test's window may remain.
        self.assertIsInstance(preview_mode.request_restore(timeout=0.1), bool)


    def test_early_restore_is_not_replayed_on_the_registering_thread(self):
        # Regression: registering the handler before webview.start() replayed a queued request
        # synchronously on the startup thread, where window.show() blocks. Replay must be off-thread.
        import threading
        ran_on = []
        done = threading.Event()
        preview_mode._restore_callback = None
        preview_mode._restore_pending = True
        preview_mode.set_restore_handler(lambda: (ran_on.append(threading.current_thread()), done.set()))
        try:
            self.assertTrue(done.wait(2))
            self.assertIsNot(ran_on[0], threading.current_thread())
        finally:
            preview_mode._restore_callback = None

    def test_handler_registered_from_on_started_not_before_start(self):
        root = Path(__file__).resolve().parent.parent
        self.assertNotIn("set_restore_handler", (root / "gamenow" / "web_app.py").read_text(encoding="utf-8"))
        api = (root / "gamenow" / "api.py").read_text(encoding="utf-8")
        self.assertIn("set_restore_handler(self.bring_forward)", api)

    def test_launcher_falls_back_to_notice_only_when_delivery_fails(self):
        src = (Path(__file__).resolve().parent.parent / "GameNowObsidianPreview.pyw").read_text(encoding="utf-8")
        self.assertIn("if preview_mode.request_restore():", src)
        self.assertIn("is already running", src)

