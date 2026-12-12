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

