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


class StartHoldTests(unittest.TestCase):
    """Orbit's Start (D-88): a tap gives "start" on release, a 2 s hold gives "start-hold" once."""

    def test_a_tap_is_reported_when_it_is_let_go(self):
        h = navinput.StartHold()
        self.assertIsNone(h.step(False, 0.0))
        self.assertIsNone(h.step(True, 1.0))     # pressed: nothing yet
        self.assertIsNone(h.step(True, 2.9))     # 1.9 s: still a tap
        self.assertEqual(h.step(False, 2.95), "start")
        self.assertIsNone(h.step(False, 3.0))    # once

    def test_a_two_second_hold_fires_once_and_its_release_does_nothing(self):
        h = navinput.StartHold()
        h.step(True, 10.0)
        self.assertIsNone(h.step(True, 11.99))
        self.assertEqual(h.step(True, 12.0), "start-hold")
        self.assertEqual(navinput.START_HOLD, 2.0)
        self.assertIsNone(h.step(True, 13.0))    # still held: not again
        self.assertIsNone(h.step(True, 30.0))
        self.assertIsNone(h.step(False, 30.1))   # let go after the hold: no Control Centre
        h.step(True, 31.0)                       # the next press starts afresh
        self.assertEqual(h.step(False, 31.2), "start")

    def test_a_cancelled_press_gives_nothing_until_let_go(self):
        h = navinput.StartHold()
        h.step(True, 0.0)
        h.cancel(True)                           # e.g. a dialog opened over Orbit
        self.assertIsNone(h.step(True, 5.0))     # no hold
        self.assertIsNone(h.step(False, 5.1))    # no tap
        h.step(True, 6.0)
        self.assertEqual(h.step(False, 6.5), "start")
        h.cancel(False)                          # nothing held: nothing spoiled
        h.step(True, 7.0)
        self.assertEqual(h.step(False, 7.1), "start")


class StartInputLoopTests(unittest.TestCase):
    """The real controller loop with Orbit wanting Start: one pad reading per second."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self.tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self.tmp.cleanup()

    def run_loop(self, frames, layout_input=True):
        from gamenow import win
        from gamenow.services import inputloop
        start = win.BUTTON["start"]
        frames = iter(frames)
        emitted, menus = [], []

        def read():
            frame = next(frames, None)
            if frame is None:
                self.api._shutdown.set()
                return win.Pad(0, 0, 0)
            held, hook = frame if isinstance(frame, tuple) else (frame, None)
            if hook:
                hook()
            return win.Pad(start if held else 0, 0, 0)

        controller = mock.Mock(read=read, connected=1, guide=False)
        self.api._layout_input = layout_input
        clock = iter(range(1000))
        with mock.patch.object(inputloop.gamepads.Controllers, "open", return_value=controller), \
                mock.patch.object(inputloop.time, "sleep"), \
                mock.patch.object(inputloop.time, "monotonic", side_effect=lambda: float(next(clock))), \
                mock.patch.object(self.api, "_emit", side_effect=emitted.append), \
                mock.patch.object(self.api, "_open_menu", side_effect=lambda: menus.append("menu")):
            self.api._input_loop()
        return emitted, menus

    def test_orbit_tap_sends_start_on_release_only(self):
        emitted, menus = self.run_loop([0, 1, 0, 0])
        self.assertEqual(emitted, ["start"])     # the page opens the Control Centre (or closes the dial)
        self.assertEqual(menus, [])

    def test_orbit_hold_sends_the_dial_once_and_nothing_on_release(self):
        emitted, menus = self.run_loop([0, 1, 1, 1, 1, 1, 0, 0])
        self.assertEqual(emitted, ["start-hold"])
        self.assertEqual(menus, [])

    def test_classic_start_still_opens_the_menu_at_once(self):
        emitted, menus = self.run_loop([0, 1, 1, 1, 0, 0], layout_input=False)
        self.assertEqual(emitted, [])
        self.assertEqual(menus, ["menu"])

    def test_a_press_that_began_behind_a_dialog_never_counts(self):
        # Orbit stops wanting Start (a dialog), Start goes down, then Orbit is back while it
        # is still held: neither the hold nor the release may act.
        def orbit_back():
            self.api._layout_input = True
        emitted, menus = self.run_loop([0, 1, (1, orbit_back), 1, 1, 1, 0, 0], layout_input=False)
        self.assertEqual(emitted, [])
        self.assertEqual(menus, ["menu"])        # Classic's own press, before Orbit came back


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
