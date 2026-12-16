"""Settings → Layout (D-85): the Home layout switch, and what Orbit needs from Python."""
import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, layouts, navinput
from gamenow.api import Api
from gamenow.services import layoutsvc


class PureTests(unittest.TestCase):
    def test_known_layouts_and_default(self):
        self.assertEqual(layouts.DEFAULT, "classic")
        self.assertIn("orbit", layouts.LAYOUTS)
        for layout in layouts.LAYOUTS:
            self.assertTrue(layouts.label(layout))

    def test_unknown_values_fall_back_to_classic(self):
        for bad in (None, "", "ORBIT", 3, "spines-from-the-future", ["orbit"]):
            self.assertEqual(layouts.layout_from(bad), "classic")
        self.assertEqual(layouts.layout_from("orbit"), "orbit")

    def test_next_layout_goes_round(self):
        seen = [layouts.DEFAULT]
        for _ in layouts.LAYOUTS:
            seen.append(layouts.next_layout(seen[-1]))
        self.assertEqual(seen[-1], layouts.DEFAULT)
        self.assertEqual(set(seen), set(layouts.LAYOUTS))
        self.assertEqual(layouts.next_layout("nonsense"), layouts.LAYOUTS[1])

    def test_file_from_uri(self):
        self.assertEqual(layoutsvc.file_from_uri("file:///C:/Steam/appcache/librarycache/10/p.jpg?v=3"),
                         Path("C:/Steam/appcache/librarycache/10/p.jpg"))
        self.assertEqual(layoutsvc.file_from_uri("file:///home/a%20b/c.png"), Path("/home/a b/c.png"))
        self.assertIsNone(layoutsvc.file_from_uri("https://example.com/c.png"))
        self.assertIsNone(layoutsvc.file_from_uri(None))


class StickTests(unittest.TestCase):
    def test_dead_zone_and_screen_direction(self):
        self.assertEqual(navinput.analog_stick(0.1, -0.15), (0.0, 0.0))
        x, y = navinput.analog_stick(0.0, 1.0)     # stick pushed up
        self.assertEqual((x, y), (0.0, -1.0))      # page y points down
        x, y = navinput.analog_stick(0.6, 0.0)
        self.assertAlmostEqual(x, 0.5, places=3)
        x, y = navinput.analog_stick(0.9, 0.9)     # past the rim: length capped at 1
        self.assertAlmostEqual((x * x + y * y) ** 0.5, 1.0, places=2)

    def test_sender_throttles_and_always_sends_the_release(self):
        s = navinput.StickSender()
        self.assertIsNone(s.step((0.0, 0.0), 0.0))
        self.assertEqual(s.step((0.5, 0.0), 1.0), (0.5, 0.0))
        self.assertIsNone(s.step((0.6, 0.0), 1.01))          # too soon
        self.assertEqual(s.step((0.6, 0.0), 1.04), (0.6, 0.0))
        self.assertIsNone(s.step((0.6, 0.0), 1.1))           # held still: keepalive later
        self.assertEqual(s.step((0.6, 0.0), 1.2), (0.6, 0.0))
        self.assertEqual(s.step((0.0, 0.0), 1.201), (0.0, 0.0))  # release goes at once
        self.assertIsNone(s.step((0.0, 0.0), 2.0))

    def test_analog_mode_stops_the_stick_stepping_focus(self):
        nav = navinput.NavInput(0)
        pad = mock.Mock(buttons=0, lx=0.0, ly=0.9, lt=0.0, rt=0.0)
        self.assertEqual(nav.step(pad, 0.0), "up")
        nav = navinput.NavInput(0)
        nav.analog = True
        self.assertIsNone(nav.step(pad, 0.0))
        self.assertIsNone(nav.step(pad, 5.0))


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self.tmp.cleanup()

    def card(self):
        return next(i for i in self.api.state()["items"]["settings"] if i["id"] == "action:layout")

    def test_classic_is_the_default_and_the_card_cycles(self):
        st = self.api.state()
        self.assertEqual(st["layout"], "classic")
        self.assertIsNone(st["running"])
        self.assertEqual(self.card()["subtitle"], "Classic")
        result = self.api.activate("action:layout")
        self.assertEqual(result["message"], "Layout: Orbit")
        self.assertEqual(self.api.state()["layout"], "orbit")
        self.assertEqual(self.card()["subtitle"], "Orbit")
        saved = json.loads(self.path.read_text("utf-8"))["settings"]
        self.assertEqual(saved["layout"], "orbit")
        again = Api(config_path=self.path, start_threads=False)
        self.assertEqual(again.state()["layout"], "orbit")
        self.assertEqual(self.api.activate("action:layout")["message"], "Layout: Spines")
        self.assertEqual(self.card()["subtitle"], "Spines")
        self.api.activate("action:layout")
        self.assertEqual(self.api.state()["layout"], "classic")

    def test_a_bad_saved_layout_falls_back(self):
        self.assertEqual(config.settings_from({"settings": {"layout": "nope"}})["layout"], "classic")
        self.assertEqual(config.settings_from({"settings": {"layout": "orbit"}})["layout"], "orbit")

    def test_layout_input_flag(self):
        self.assertFalse(self.api._layout_input)
        self.assertEqual(self.api.activate("action:layout-input:on"), {"refresh": False})
        self.assertTrue(self.api._layout_input)
        self.api.activate("action:layout-input:off")
        self.assertFalse(self.api._layout_input)

    def test_games_carry_a_logo_field(self):
        for item in self.api.state()["items"]["games"]:
            self.assertIn("logo", item)

    def test_running_needs_a_game_seen_running(self):
        tile = self.api.tiles[0] if self.api.tiles else config.Tile(config.PROGRAM, "Game", "C:/g.exe", id="t1")
        self.api.active_tile = tile
        self.api.watch = mock.Mock(seen=False)
        self.assertIsNone(self.api.state()["running"])
        self.api.watch = mock.Mock(seen=True)
        self.assertEqual(self.api.state()["running"], tile.id)

    def test_cover_sample_reads_only_the_tiles_own_cover(self):
        self.assertIsNone(self.api.activate("action:cover-sample:no-such-tile")["cover"])
        tile = config.Tile(config.PROGRAM, "Game", "C:/x.exe", id="local-abc")
        self.api.tiles.append(tile)
        art = Path(self.tmp.name) / "local-abc.grid.png"
        art.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        with mock.patch.object(type(self.api), "_art_uri",
                               lambda _s, t, kind: art.as_uri() + "?v=1" if kind == "grid" else None):
            cover = self.api.activate("action:cover-sample:local-abc")["cover"]
        self.assertTrue(cover.startswith("data:image/png;base64,"))
        self.assertEqual(base64.b64decode(cover.split(",", 1)[1]), art.read_bytes())
        # Not a picture, or too big: nothing.
        text = Path(self.tmp.name) / "local-abc.grid.txt"
        text.write_text("hi")
        with mock.patch.object(type(self.api), "_art_uri", lambda _s, t, kind: text.as_uri()):
            self.assertIsNone(self.api.activate("action:cover-sample:local-abc")["cover"])
        with mock.patch.object(layoutsvc, "COVER_SAMPLE_MAX", 3), \
                mock.patch.object(type(self.api), "_art_uri", lambda _s, t, kind: art.as_uri()):
            self.assertIsNone(self.api.activate("action:cover-sample:local-abc")["cover"])


if __name__ == "__main__":
    unittest.main()
