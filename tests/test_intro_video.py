"""The bundled Obsidian intro video: plays on the first start, then only with Every start (D-92)."""
import json
import tempfile
import unittest
from pathlib import Path

from gamenow import config
from gamenow.api import Api
from gamenow.services.common import INTRO_VIDEO, WEB_DIR, intro_state


class IntroStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "intro.mp4"
        self.video.write_bytes(b"x")

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, **changes):
        settings = json.loads(json.dumps(config.DEFAULT_SETTINGS))
        settings.update(changes)
        return intro_state(settings, self.video)

    def test_first_start_plays_it_once(self):
        self.assertEqual(self.state(), "first")
        self.assertEqual(self.state(intro_seen=True), "no")

    def test_every_start_plays_it_even_after_it_was_seen(self):
        self.assertEqual(self.state(intro_video="always", intro_seen=True), "always")

    def test_reduce_motion_stops_the_one_time_play_but_not_every_start(self):
        self.assertEqual(self.state(reduce_motion=True), "no")
        self.assertEqual(self.state(reduce_motion=True, intro_video="always"), "always")

    def test_does_not_depend_on_the_startup_animation_switch(self):
        self.assertEqual(self.state(boot_animation=False), "first")

    def test_a_missing_file_never_plays(self):
        self.video.unlink()
        self.assertEqual(self.state(intro_video="always"), "no")

    def test_the_intro_is_bundled_with_the_page(self):
        self.assertEqual(INTRO_VIDEO, WEB_DIR / "intro.mp4")
        self.assertGreater(INTRO_VIDEO.stat().st_size, 0)


class SettingsTests(unittest.TestCase):
    def test_defaults(self):
        s = config.settings_from({})
        self.assertEqual((s["intro_video"], s["intro_seen"]), ("once", False))

    def test_stored_values_are_checked(self):
        s = config.settings_from({"settings": {"intro_video": "always", "intro_seen": True}})
        self.assertEqual((s["intro_video"], s["intro_seen"]), ("always", True))
        s = config.settings_from({"settings": {"intro_video": "sometimes", "intro_seen": "yes"}})
        self.assertEqual((s["intro_video"], s["intro_seen"]), ("once", False))


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self.tmp.cleanup()

    def card(self):
        return next(i for i in self.api.state()["items"]["settings"] if i["id"] == "action:intro")

    def test_first_start_then_seen_survives_a_restart(self):
        self.assertEqual(self.api.state()["intro"], "first")
        self.assertEqual(self.api.activate("action:intro-seen"), {"refresh": False})
        self.assertEqual(self.api.state()["intro"], "no")
        again = Api(config_path=self.path, start_threads=False)
        self.assertEqual(again.state()["intro"], "no")
        self.assertTrue(json.loads(self.path.read_text("utf-8"))["settings"]["intro_seen"])

    def test_a_second_report_writes_nothing(self):
        self.api.activate("action:intro-seen")
        before = self.path.stat().st_mtime_ns
        self.assertEqual(self.api.activate("action:intro-seen"), {"refresh": False})
        self.assertEqual(self.path.stat().st_mtime_ns, before)

    def test_every_start_switch(self):
        card = self.card()
        self.assertEqual((card["name"], card["subtitle"], card["toggle"]), ("Intro video every start", "Off", False))
        self.api.activate("action:intro-seen")
        self.api.activate("action:intro")
        self.assertEqual((self.card()["subtitle"], self.card()["toggle"]), ("On", True))
        self.assertEqual(self.api.state()["intro"], "always")
        again = Api(config_path=self.path, start_threads=False)
        self.assertEqual(again.state()["intro"], "always")
        again.activate("action:intro")
        self.assertEqual(again.state()["intro"], "no")   # already seen: off means not again


if __name__ == "__main__":
    unittest.main()
