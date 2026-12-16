"""Theme selector: opening is read-only; only a valid apply persists."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import config
from gamenow.api import Api


class ThemeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def test_open_lists_choices_without_saving(self):
        with patch.object(self.api, "_save") as save:
            result = self.api.activate("action:theme")
        self.assertEqual(result["open"], "theme")
        self.assertEqual([item["id"] for item in result["themes"]],
                         ["obsidian", "light", "night-shift", "signal-run"])
        self.assertEqual(self.api.state()["theme"], "obsidian")
        save.assert_not_called()

    def test_persist_and_load_each_theme_without_overwriting_accessibility(self):
        self.api.settings.update(text_size="larger", high_contrast=True, reduce_motion=True)
        for theme in config.THEMES:
            with self.subTest(theme=theme):
                self.assertTrue(self.api.activate(f"action:theme-apply:{theme}")["ok"])
                fresh = Api(config_path=self.path, start_threads=False)
                self.assertEqual(fresh.state()["theme"], theme)
        self.assertEqual(fresh.settings["text_size"], "larger")
        self.assertTrue(fresh.settings["high_contrast"])
        self.assertTrue(fresh.settings["reduce_motion"])

    def test_invalid_does_not_save_or_change_theme(self):
        with patch.object(self.api, "_save") as save:
            self.assertFalse(self.api.activate("action:theme-apply:custom")["ok"])
        save.assert_not_called()
        self.assertEqual(self.api.state()["theme"], "obsidian")

    def test_failed_save_leaves_previous_theme_selected(self):
        self.assertTrue(self.api.activate("action:theme-apply:light")["ok"])
        with patch("gamenow.services.library.safeio.write_text", side_effect=OSError("test only")):
            self.assertFalse(self.api.activate("action:theme-apply:signal-run")["ok"])
        self.assertEqual(self.api.state()["theme"], "light")
        self.assertEqual(config.load_settings(self.path)["theme"], "light")
