import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, padmodes, system
from gamenow.web_app import Api
from gamenow.win import BUTTON, Pad


def pad(buttons=0, lx=0.0, ly=0.0, rx=0.0, ry=0.0, lt=0.0, rt=0.0):
    return Pad(buttons, lx, ly, rx, ry, lt, rt)


def moves(actions):
    return [a for a in actions if a[0] == "move"]


def wheels(actions):
    return [a for a in actions if a[0] in ("wheel", "hwheel")]


class PrefsTests(unittest.TestCase):
    def test_defaults_and_validation(self):
        self.assertEqual(padmodes.mouse_prefs(None), padmodes.MOUSE_DEFAULTS)
        prefs = padmodes.mouse_prefs({"stick": "right", "speed": "warp", "curve": 3})
        self.assertEqual(prefs, {**padmodes.MOUSE_DEFAULTS, "stick": "right"})

    def test_cycle_wraps_both_ways(self):
        prefs = padmodes.MOUSE_DEFAULTS
        self.assertEqual(padmodes.cycle_mouse(prefs, "speed")["speed"], "fast")
        self.assertEqual(padmodes.cycle_mouse(prefs, "speed", -1)["speed"], "slow")
        self.assertEqual(padmodes.cycle_mouse({**prefs, "speed": "fast"}, "speed")["speed"], "slow")
        self.assertEqual(padmodes.mouse_label({"stick": "right"}, "stick"), "Right stick")

    def test_defaults_match_the_old_behaviour(self):
        old = padmodes.MouseMapper().step(pad(lx=0.7), 0.05, 0.0)
        self.assertEqual(old, padmodes.MouseMapper(prefs=None).step(pad(lx=0.7), 0.05, 0.0))
        self.assertTrue(moves(old))


class MapperTests(unittest.TestCase):
    def test_right_stick_moves_cursor_left_stick_scrolls(self):
        m = padmodes.MouseMapper(prefs={"stick": "right"})
        acts = m.step(pad(rx=1.0), 0.05, 0.0)
        self.assertTrue(moves(acts) and moves(acts)[0][1] > 0)
        self.assertFalse(wheels(acts))
        acts = m.step(pad(ly=1.0), 0.05, 0.1)
        self.assertFalse(moves(acts))
        self.assertTrue(wheels(acts))

    def test_speed(self):
        dist = {}
        for speed in ("slow", "normal", "fast"):
            m = padmodes.MouseMapper(prefs={"speed": speed})
            dist[speed] = moves(m.step(pad(lx=1.0), 0.05, 0.0))[0][1]
        self.assertLess(dist["slow"], dist["normal"])
        self.assertLess(dist["normal"], dist["fast"])

    def test_deadzone(self):
        small = padmodes.MouseMapper(prefs={"deadzone": "small"})
        large = padmodes.MouseMapper(prefs={"deadzone": "large"})
        nudge = pad(lx=0.2)
        self.assertTrue(moves(small.step(nudge, 0.1, 0.0)) or moves(small.step(nudge, 0.1, 0.1)))
        self.assertFalse(moves(large.step(nudge, 0.1, 0.0)) or moves(large.step(nudge, 0.1, 0.1)))

    def test_curve_linear_is_faster_at_half_tilt(self):
        def total(curve):
            m = padmodes.MouseMapper(prefs={"curve": curve})
            return sum(a[1] for _ in range(10) for a in moves(m.step(pad(lx=0.5), 0.05, 0.0)))
        self.assertGreater(total("linear"), total("balanced"))
        self.assertGreater(total("balanced"), total("precise"))

    def test_y_toggles_on_screen_keyboard_once(self):
        m = padmodes.MouseMapper()
        self.assertIn(("osk",), m.step(pad(BUTTON["y"]), 0.016, 0.0))
        self.assertNotIn(("osk",), m.step(pad(BUTTON["y"]), 0.016, 0.1))   # held
        combo = BUTTON["y"] | BUTTON["back"]
        m = padmodes.MouseMapper(combo)
        self.assertNotIn(("osk",), m.step(pad(combo), 0.016, 0.0))      # part of the menu chord


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_card_opens_dialog_and_cycles_persist(self):
        self.assertEqual(self.api.activate("action:mouse")["open"], "mouse")
        self.api.activate("action:mouse-stick")
        self.api.activate("action:mouse-speed:back")
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded.settings["mouse"]["stick"], "right")
        self.assertEqual(reloaded.settings["mouse"]["speed"], "slow")
        card = next(i for i in reloaded.state()["items"]["settings"] if i["id"] == "action:mouse")
        self.assertEqual(card["subtitle"], "Right stick · Slow")
        self.assertEqual([r["value"] for r in card["mouse"]], ["Right stick", "Slow", "Normal", "Balanced"])

    def test_bad_stored_values_fall_back(self):
        self.path.write_text(json.dumps({"version": 3, "settings": {"mouse": {"stick": "middle"}}, "tiles": []}))
        self.assertEqual(config.load_settings(self.path)["mouse"], padmodes.MOUSE_DEFAULTS)

    def test_quick_menu_offers_keyboard_over_an_app(self):
        ids = [i["id"] for i in self.api.menu_state()["items"]]
        self.assertNotIn("osk", ids)
        self.api.hidden = True
        ids = [i["id"] for i in self.api.menu_state()["items"]]
        self.assertIn("osk", ids)

    def test_osk_action_off_windows(self):
        if system.IS_WINDOWS:
            self.skipTest("Windows")
        self.assertEqual(system.toggle_osk(), "unavailable")
        with mock.patch.object(system, "toggle_osk", return_value="opened") as osk:
            self.api._apply_pad_actions([("osk",)])
        osk.assert_called_once()


if __name__ == "__main__":
    unittest.main()
