import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config
from gamenow.web_app import Api


class AmbientTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.api.add_tile("steam", "1001", "Neon Drift")
        self.api.add_tile("steam", "1002", "Iron Hollow")
        self.api.add_tile("steam", "1003", "No Art")
        self.ids = {t.name: t.id for t in self.api.tiles}
        art = {"1001": "file:///art/1001_hero.jpg", "1002": "file:///art/1002_hero.jpg"}
        mock.patch.object(self.api, "_steam_art",
                          side_effect=lambda tile, kind: art.get(tile.target) if kind == "hero" else None).start()
        mock.patch.object(self.api, "_art_uri", return_value=None).start()
        self.addCleanup(mock.patch.stopall)

    def tearDown(self):
        self._tmp.cleanup()

    def test_slides_recent_first_with_a_line(self):
        self.api.item_state.mark_played(self.ids["Iron Hollow"], int(time.time()))
        self.api.item_state.add_play_time(self.ids["Neon Drift"], 5 * 3600)
        slides = self.api.state()["ambient"]
        self.assertEqual([s["name"] for s in slides], ["Iron Hollow", "Neon Drift"])   # no art: left out
        self.assertEqual(slides[0]["line"], "Played today")
        self.assertEqual(slides[1]["line"], "5 h played")
        self.assertEqual(slides[0]["image"], "file:///art/1002_hero.jpg")

    def test_plex_backdrops_join(self):
        self.api._plex_cards = [{"id": "plex:1", "name": "Harbor Lights", "subtitle": "S2 E5 · 31 min left",
                                 "hero": "file:///plex/1.jpg"}]
        names = [s["name"] for s in self.api.state()["ambient"]]
        self.assertIn("Harbor Lights", names)

    def test_idle_setting(self):
        self.assertEqual(self.api.state()["idleScreen"], "screensaver")
        self.api.activate("action:idle")
        state = self.api.state()
        self.assertEqual((state["idleScreen"], state["ambient"]), ("dim", []))
        self.assertEqual(Api(config_path=self.path, start_threads=False).settings["idle_screen"], "dim")
        card = next(i for i in state["items"]["settings"] if i["id"] == "action:idle")
        self.assertEqual(card["subtitle"], "Dim")

    def test_bad_stored_value(self):
        data = json.loads(self.path.read_text())
        data["settings"]["idle_screen"] = "fireworks"
        self.path.write_text(json.dumps(data))
        self.assertEqual(config.load_settings(self.path)["idle_screen"], "screensaver")


if __name__ == "__main__":
    unittest.main()
