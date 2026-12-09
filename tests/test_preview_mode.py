import os
import subprocess
import sys
import unittest
from pathlib import Path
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
assert config.APP_DIR.name == 'GameNow-Preview'
for p in (config.CONFIG_PATH, profiles.FILE, log.LOG_PATH, system.TASKBAR_MARKER, updater.TOKEN_PATH):
    assert p.parent == config.APP_DIR, str(p)
"""
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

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
            for action in ("shutdown", "restart", "kill", "close", "resolution", "switch", "open-page"):
                self.assertIn("Unavailable", QuickMenuMixin().menu_action(action)["message"])
            self.assertFalse(preview_mode.blocked_setting("theme"))
            self.assertFalse(preview_mode.blocked_menu("volume"))

    def test_production_defaults_unchanged(self):
        with patch.object(preview_mode, "ENABLED", False):
            self.assertEqual(preview_mode.app_dir().name, "GameNow")
            self.assertFalse(preview_mode.blocked_setting("shell"))
            self.assertFalse(preview_mode.blocked_menu("shutdown"))
