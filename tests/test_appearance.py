import unittest
import tempfile
from pathlib import Path
from gamenow import config
from gamenow.api import Api


class AppearanceTests(unittest.TestCase):
    def test_defaults_and_invalid_values(self):
        for key, choices in config.APPEARANCE_CHOICES.items():
            self.assertEqual(config.settings_from({})[key], choices[0])
            self.assertEqual(config.settings_from({"settings":{key:"invalid"}})[key], choices[0])

    def test_persist_and_share_menu_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            api = Api(config_path=path, start_threads=False)
            for action in ("accent","glow","bgintensity","artfit"):
                api.activate("action:" + action)
            saved = config.load_settings(path)
            self.assertEqual([saved[k] for k in ("accent","glow","bg_intensity","art_fit")],
                             ["ocean","soft","subtle","fit"])
            self.assertEqual(api._menu_look()["accent"], "ocean")
            self.assertEqual(api._menu_look()["glow"], "soft")
