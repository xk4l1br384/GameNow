import json
import tempfile
import unittest
from pathlib import Path

from gamenow import config, launcher


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_missing_file_gives_defaults(self):
        tiles = config.load(self.path)
        self.assertEqual([t.kind for t in tiles], [config.BIG_PICTURE])
        self.assertEqual(config.load_settings(self.path)["tile_size"], "large")

    def test_corrupt_file_gives_defaults(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(config.load(self.path)[0].kind, config.BIG_PICTURE)
        self.assertEqual(config.load_settings(self.path)["tile_size"], "large")

    def test_round_trip(self):
        tiles = [
            config.Tile(config.STEAM, "Hades", "1145360", "#e86a2c"),
            config.Tile(config.PROGRAM, "Emulator", r"C:\Games\emu.exe", "#4caf50"),
        ]
        config.save(tiles, self.path)
        loaded = config.load(self.path)
        self.assertEqual([t.id for t in loaded], [t.id for t in tiles])
        self.assertEqual(loaded[0].target, "1145360")

    def test_settings_round_trip(self):
        config.save(config.default_tiles(), self.path, settings={"tile_size": "small"})
        self.assertEqual(config.load_settings(self.path)["tile_size"], "small")

    def test_theme_setting_round_trip_and_fallback(self):
        config.save(config.default_tiles(), self.path, settings={"tile_size": "large", "theme": "light"})
        self.assertEqual(config.load_settings(self.path)["theme"], "light")
        self.path.write_text(json.dumps({"settings": {"theme": "neon"}}), encoding="utf-8")
        self.assertEqual(config.load_settings(self.path)["theme"], "obsidian")

    def test_old_default_dark_moves_to_obsidian_once(self):
        # Saved before the redesign: "dark" was just the default, so it becomes Obsidian.
        self.path.write_text(json.dumps({"settings": {"theme": "dark"}}), encoding="utf-8")
        self.assertEqual(config.load_settings(self.path)["theme"], "obsidian")
        # Chosen as Classic after the redesign (theme_v2 saved): it stays.
        self.path.write_text(json.dumps({"settings": {"theme": "dark", "theme_v2": True}}), encoding="utf-8")
        self.assertEqual(config.load_settings(self.path)["theme"], "dark")
        # Light was always a choice: kept.
        self.path.write_text(json.dumps({"settings": {"theme": "light"}}), encoding="utf-8")
        self.assertEqual(config.load_settings(self.path)["theme"], "light")

    def test_invalid_setting_falls_back(self):
        self.path.write_text(json.dumps({"settings": {"tile_size": "huge"}, "tiles": []}), encoding="utf-8")
        self.assertEqual(config.load_settings(self.path)["tile_size"], "large")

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

    def test_website_tile_validation(self):
        config.Tile(config.WEB, "Video", "https://example.com")
        with self.assertRaises(ValueError):
            config.Tile(config.WEB, "Bad", "example.com")

    def test_parse_appid(self):
        self.assertEqual(config.parse_appid("1245620"), "1245620")
        self.assertEqual(config.parse_appid("steam://rungameid/1245620"), "1245620")
        self.assertEqual(config.parse_appid("https://store.steampowered.com/app/1245620/Elden_Ring/"), "1245620")
        self.assertEqual(config.parse_appid("hello"), "")


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class RunWatchTests(unittest.TestCase):
    def test_restores_after_game_exits_and_grace_passes(self):
        clock = FakeClock()
        states = iter([False, True, True, False, False, False])
        watch = launcher.RunWatch(lambda: next(states), appear_timeout=60, clock=clock, grace=4)
        self.assertFalse(watch.poll())  # not yet seen
        self.assertFalse(watch.poll())  # running
        self.assertFalse(watch.poll())  # running
        clock.now = 10
        self.assertFalse(watch.poll())  # just exited: grace starts
        clock.now = 13
        self.assertFalse(watch.poll())  # still inside grace (a launcher hand-off may be happening)
        clock.now = 14.5
        self.assertTrue(watch.poll())   # gone for long enough

    def test_game_coming_back_cancels_grace(self):
        clock = FakeClock()
        states = iter([True, False, True, False, False])
        watch = launcher.RunWatch(lambda: next(states), appear_timeout=60, clock=clock, grace=4)
        self.assertFalse(watch.poll())
        clock.now = 1
        self.assertFalse(watch.poll())  # gone, grace starts
        clock.now = 2
        self.assertFalse(watch.poll())  # back again, grace resets
        clock.now = 5
        self.assertFalse(watch.poll())  # gone again at t=5; grace restarts
        clock.now = 9.5
        self.assertTrue(watch.poll())

    def test_gives_up_if_never_appears(self):
        clock = FakeClock()
        watch = launcher.RunWatch(lambda: False, appear_timeout=30, clock=clock)
        clock.now = 29
        self.assertFalse(watch.poll())
        clock.now = 30
        self.assertTrue(watch.poll())


class ProgramProbeTests(unittest.TestCase):
    EXE = r"C:\Games\Foo\foo.exe"

    def _probe(self, processes, pid=100, started_at=1000.0):
        clock = FakeClock()
        return launcher.program_probe(pid, self.EXE, started_at,
                                      processes=lambda: processes, clock=clock, interval=0)

    def test_launched_process_alive(self):
        self.assertTrue(self._probe([{"pid": 100, "exe": None, "create_time": 0}])())

    def test_stub_hands_off_to_game_in_same_folder(self):
        procs = [{"pid": 555, "exe": r"C:\Games\Foo\bin\game.exe", "create_time": 1002.0}]
        self.assertTrue(self._probe(procs)())

    def test_game_in_other_folder_not_counted(self):
        procs = [{"pid": 555, "exe": r"C:\Other\game.exe", "create_time": 1002.0}]
        self.assertFalse(self._probe(procs)())

    def test_same_folder_process_started_before_launch_not_counted(self):
        procs = [{"pid": 555, "exe": r"C:\Games\Foo\old.exe", "create_time": 10.0}]
        self.assertFalse(self._probe(procs)())

    def test_throttles_scans(self):
        calls = []
        clock = FakeClock()

        def processes():
            calls.append(1)
            return []

        probe = launcher.program_probe(100, self.EXE, 0.0, processes=processes, clock=clock, interval=1.0)
        probe()
        probe()
        self.assertEqual(len(calls), 1)
        clock.now = 2
        probe()
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
