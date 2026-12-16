"""Settings → Light on resources (D-83): one switch for the heavier effects, put back when off."""
import json
import tempfile
import unittest
from pathlib import Path

from gamenow import config, lightres
from gamenow.api import Api


def look(settings):
    return {k: settings[k] for k in lightres.LIGHT}


class PureTests(unittest.TestCase):
    def setUp(self):
        self.s = config.settings_from({})

    def test_on_sets_the_light_values_and_remembers_the_old_ones(self):
        before = look(self.s)
        self.assertEqual(lightres.turn_on(self.s), 5)
        self.assertEqual(look(self.s), lightres.LIGHT)
        self.assertTrue(self.s["light_resources"])
        self.assertEqual(self.s["light_resources_was"], before)

    def test_off_puts_everything_back(self):
        self.s.update(glow="vivid", idle_screen="screensaver", reduce_motion=False)
        before = look(self.s)
        lightres.toggle(self.s)
        msg = lightres.toggle(self.s)
        self.assertEqual(look(self.s), before)
        self.assertFalse(self.s["light_resources"])
        self.assertEqual(self.s["light_resources_was"], {})
        self.assertIn("put back", msg)

    def test_a_setting_changed_by_hand_while_on_is_kept(self):
        lightres.turn_on(self.s)
        self.s["glow"] = "soft"            # the player picked a glow while the switch was on
        lightres.turn_off(self.s)
        self.assertEqual(self.s["glow"], "soft")
        self.assertTrue(self.s["dynamic_bg"])  # the others come back

    def test_settings_that_were_already_light_stay_light(self):
        self.s.update(reduce_motion=True, boot_animation=False)
        self.assertEqual(lightres.turn_on(self.s), 3)
        self.assertEqual(lightres.turn_off(self.s), 3)
        self.assertTrue(self.s["reduce_motion"])
        self.assertFalse(self.s["boot_animation"])

    def test_turning_on_twice_keeps_the_first_memory(self):
        lightres.turn_on(self.s)
        self.assertEqual(lightres.turn_on(self.s), 0)
        self.assertTrue(self.s["light_resources_was"]["dynamic_bg"])


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        s = config.settings_from({})
        self.assertFalse(s["light_resources"])
        self.assertEqual(s["light_resources_was"], {})

    def test_bad_saved_values_fall_back(self):
        s = config.settings_from({"settings": {"light_resources": "yes",
                                               "light_resources_was": {"glow": "vivid"}}})
        self.assertFalse(s["light_resources"])
        self.assertEqual(s["light_resources_was"], {})
        s = config.settings_from({"settings": {"light_resources": True, "light_resources_was": {
            "glow": "neon", "idle_screen": "dim", "reduce_motion": "no", "dynamic_bg": True,
            "volume": 3}}})
        self.assertTrue(s["light_resources"])
        self.assertEqual(s["light_resources_was"], {"idle_screen": "dim", "dynamic_bg": True})
        s = config.settings_from({"settings": {"light_resources": True, "light_resources_was": [1]}})
        self.assertEqual(s["light_resources_was"], {})


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self.tmp.cleanup()

    def card(self):
        return next(i for i in self.api.state()["items"]["settings"] if i["id"] == "action:lightres")

    def test_switch_reaches_the_page_persists_and_restores(self):
        card = self.card()
        self.assertEqual((card["subtitle"], card["toggle"]), ("Off", False))
        result = self.api.activate("action:lightres")
        self.assertIn("is on", result["message"])
        st = self.api.state()
        self.assertTrue(st["reduceMotion"])
        self.assertFalse(st["dynamicBg"])
        self.assertEqual(st["glow"], "off")
        self.assertEqual(st["idleScreen"], "dim")
        self.assertEqual(st["ambient"], [])
        self.assertEqual(st["boot"], {"mode": "off"})
        self.assertEqual((self.card()["subtitle"], self.card()["toggle"]), ("On", True))
        saved = json.loads(self.path.read_text("utf-8"))["settings"]
        self.assertTrue(saved["light_resources"])
        self.assertEqual(saved["light_resources_was"]["glow"], "balanced")

        # A restart keeps the switch and what to put back.
        again = Api(config_path=self.path, start_threads=False)
        again.activate("action:lightres")
        st = again.state()
        self.assertEqual((st["reduceMotion"], st["dynamicBg"], st["glow"], st["idleScreen"]),
                         (False, True, "balanced", "screensaver"))
        self.assertNotEqual(st["boot"], {"mode": "off"})
        saved = config.load_settings(self.path)
        self.assertFalse(saved["light_resources"])
        self.assertTrue(saved["boot_animation"])

    def test_the_menu_follows_the_switch(self):
        self.api.activate("action:lightres")
        menu_look = self.api._menu_look()
        self.assertTrue(menu_look["reduceMotion"])
        self.assertEqual(menu_look["glow"], "off")


if __name__ == "__main__":
    unittest.main()
