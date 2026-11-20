import json
import tempfile
import unittest
from pathlib import Path

from gamenow import config, launcher, nav


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_missing_file_gives_defaults(self):
        tiles = config.load(self.path)
        self.assertEqual([t.kind for t in tiles], [config.BIG_PICTURE])

    def test_corrupt_file_gives_defaults(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(config.load(self.path)[0].kind, config.BIG_PICTURE)

    def test_round_trip(self):
        tiles = [
            config.Tile(config.STEAM, "Hades", "1145360", "#e86a2c"),
            config.Tile(config.PROGRAM, "Emulator", r"C:\Games\emu.exe", "#4caf50"),
        ]
        config.save(tiles, self.path)
        loaded = config.load(self.path)
        self.assertEqual([t.id for t in loaded], [t.id for t in tiles])
        self.assertEqual(loaded[0].target, "1145360")

    def test_bad_entries_are_skipped_not_fatal(self):
        data = {"tiles": [
            {"kind": "nope", "name": "x"},
            {"kind": config.STEAM, "name": "Bad", "target": "abc"},
            {"kind": config.PROGRAM, "name": "Good", "target": r"C:\a.exe"},
            "garbage",
        ]}
        self.path.write_text(json.dumps(data), encoding="utf-8")
        loaded = config.load(self.path)
        self.assertEqual([t.name for t in loaded], ["Good"])

    def test_save_is_valid_json(self):
        config.save(config.default_tiles(), self.path)
        self.assertIn("tiles", json.loads(self.path.read_text(encoding="utf-8")))

    def test_parse_appid(self):
        self.assertEqual(config.parse_appid("1245620"), "1245620")
        self.assertEqual(config.parse_appid("steam://rungameid/1245620"), "1245620")
        self.assertEqual(config.parse_appid("https://store.steampowered.com/app/1245620/Elden_Ring/"), "1245620")
        self.assertEqual(config.parse_appid("hello"), "")


class NavTests(unittest.TestCase):
    def test_move_within_grid(self):
        self.assertEqual(nav.move(0, 10, 4, 1, 0), 1)
        self.assertEqual(nav.move(0, 10, 4, 0, 1), 4)

    def test_clamps_at_edges(self):
        self.assertEqual(nav.move(0, 10, 4, -1, 0), 0)
        self.assertEqual(nav.move(0, 10, 4, 0, -1), 0)
        self.assertEqual(nav.move(3, 10, 4, 1, 0), 3)

    def test_partial_last_row_lands_on_last_item(self):
        # 10 items, 4 columns: rows are [0-3], [4-7], [8-9]. Down from 7 has no tile at 11.
        self.assertEqual(nav.move(7, 10, 4, 0, 1), 9)
        self.assertEqual(nav.move(9, 10, 4, 1, 0), 9)

    def test_empty_and_single(self):
        self.assertEqual(nav.move(0, 0, 4, 1, 1), 0)
        self.assertEqual(nav.move(0, 1, 4, 1, 1), 0)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class RunWatchTests(unittest.TestCase):
    def test_restores_after_game_exits(self):
        clock = FakeClock()
        running = [False, True, True, False]
        watch = launcher.RunWatch(lambda: running.pop(0), appear_timeout=60, clock=clock)
        self.assertFalse(watch.poll())  # not yet seen
        self.assertFalse(watch.poll())  # running
        self.assertFalse(watch.poll())  # running
        self.assertTrue(watch.poll())   # exited

    def test_gives_up_if_never_appears(self):
        clock = FakeClock()
        watch = launcher.RunWatch(lambda: False, appear_timeout=30, clock=clock)
        clock.now = 29
        self.assertFalse(watch.poll())
        clock.now = 30
        self.assertTrue(watch.poll())


if __name__ == "__main__":
    unittest.main()
