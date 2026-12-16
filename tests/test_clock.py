"""Clock options (D-84): 12 or 24 hour, the day and date, and a larger size."""
import json
import tempfile
import unittest
from pathlib import Path

from gamenow import clockprefs, config
from gamenow.web_app import Api


class ClockPrefsTests(unittest.TestCase):
    def test_defaults_keep_the_old_clock(self):
        self.assertEqual(clockprefs.clock_prefs(None), {"format": "auto", "date": "off", "size": "normal"})
        self.assertEqual(config.DEFAULT_SETTINGS["clock"], clockprefs.CLOCK_DEFAULTS)
        self.assertEqual(clockprefs.clock_summary({}), "Automatic")

    def test_unknown_values_fall_back_one_by_one(self):
        prefs = clockprefs.clock_prefs({"format": "24", "date": "always", "size": 2, "colour": "red"})
        self.assertEqual(prefs, {"format": "24", "date": "off", "size": "normal"})

    def test_cycle_wraps_both_ways_and_leaves_the_rest(self):
        prefs = {"format": "auto", "date": "date", "size": "large"}
        self.assertEqual(clockprefs.cycle_clock(prefs, "format")["format"], "12")
        self.assertEqual(clockprefs.cycle_clock(prefs, "format", -1)["format"], "24")
        self.assertEqual(clockprefs.cycle_clock(prefs, "date")["date"], "off")
        self.assertEqual(clockprefs.cycle_clock(prefs, "size", -1),
                         {"format": "auto", "date": "date", "size": "normal"})

    def test_rows_and_summary(self):
        prefs = {"format": "24", "date": "date", "size": "large"}
        self.assertEqual([r["key"] for r in clockprefs.clock_rows(prefs)], ["format", "date", "size"])
        self.assertEqual([r["value"] for r in clockprefs.clock_rows(prefs)], ["24-hour", "Day and date", "Large"])
        self.assertEqual(clockprefs.clock_summary(prefs), "24-hour · Day and date · Large")


class ClockSettingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def card(self, state=None):
        state = state or self.api.state()
        return next(i for i in state["items"]["settings"] if i["id"] == "action:clock")

    def test_state_and_card_start_with_the_defaults(self):
        state = self.api.state()
        self.assertEqual(state["clock"], {"format": "auto", "date": "off", "size": "normal"})
        card = self.card(state)
        self.assertEqual(card["subtitle"], "Automatic")
        self.assertEqual([r["label"] for r in card["clock"]], ["Time format", "Show the date", "Clock size"])

    def test_a_opens_the_dialog_without_changing_anything(self):
        self.assertEqual(self.api.activate("action:clock"), {"open": "clock", "refresh": False})
        self.assertEqual(self.api.state()["clock"], clockprefs.CLOCK_DEFAULTS)

    def test_rows_change_and_are_saved(self):
        self.api.activate("action:clock-format:back")    # Automatic -> 24-hour
        self.api.activate("action:clock-date")           # Off -> Day
        self.api.activate("action:clock-date")           # Day -> Day and date
        self.api.activate("action:clock-size")           # Normal -> Large
        expected = {"format": "24", "date": "date", "size": "large"}
        self.assertEqual(self.api.state()["clock"], expected)
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded.settings["clock"], expected)
        self.assertEqual(self.card(reloaded.state())["subtitle"], "24-hour · Day and date · Large")

    def test_unknown_rows_change_nothing(self):
        for action in ("action:clock-colour", "action:clock-format:sideways", "action:clock-"):
            self.assertEqual(self.api.activate(action)["message"], "Unknown setting.")
        self.assertEqual(self.api.state()["clock"], clockprefs.CLOCK_DEFAULTS)

    def test_bad_stored_values_fall_back(self):
        self.api.activate("action:clock-size")
        data = json.loads(self.path.read_text())
        data["settings"]["clock"] = {"format": "13", "date": "day", "size": "huge"}
        self.path.write_text(json.dumps(data))
        self.assertEqual(config.load_settings(self.path)["clock"], {"format": "auto", "date": "day", "size": "normal"})
        data["settings"]["clock"] = "large"
        self.path.write_text(json.dumps(data))
        self.assertEqual(config.load_settings(self.path)["clock"], clockprefs.CLOCK_DEFAULTS)


if __name__ == "__main__":
    unittest.main()
