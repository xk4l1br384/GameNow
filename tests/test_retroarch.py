import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, launcher, sections
from gamenow.providers import retroarch
from gamenow.web_app import Api


class RetroArchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = self.root = Path(self._tmp.name) / "RetroArch-Win64"
        (root / "cores").mkdir(parents=True)
        (root / "retroarch.exe").write_bytes(b"MZ")
        for core in ("snes9x_libretro.dll", "mednafen_psx_hw_libretro.dll"):
            (root / "cores" / core).write_bytes(b"MZ")
        (root / "retroarch.cfg").write_text('playlist_directory = ":\\lists"\nthumbnails_directory = "default"\n')
        lists = root / "lists"
        lists.mkdir()
        snes = "Nintendo - Super Nintendo Entertainment System"
        (lists / f"{snes}.lpl").write_text(json.dumps({
            "version": "1.5", "default_core_path": "", "items": [
                {"path": r"D:\roms\snes\Comet Quest (USA).sfc", "label": "Comet Quest (USA)",
                 "core_path": str(root / "cores" / "snes9x_libretro.dll")},
                {"path": r"D:\roms\snes\Sky: Knights.zip#sky.sfc", "label": "Sky: Knights",
                 "core_path": ":\\cores\\snes9x_libretro.dll"},
                {"path": r"D:\roms\snes\NoCore.sfc", "label": "No Core", "core_path": "DETECT"},
                {"path": r"D:\roms\snes\Gone.sfc", "label": "Gone", "core_path": r"C:\missing\core.dll"},
            ]}), encoding="utf-8")
        # Old six-line format, falling back to nothing for its core.
        (lists / "Sony - PlayStation.lpl").write_text(
            "D:\\roms\\psx\\Racer.cue\nRacer\n" + str(root / "cores" / "mednafen_psx_hw_libretro.dll")
            + "\nBeetle PSX HW\nDETECT\nSony - PlayStation.lpl\n", encoding="utf-8")
        art = root / "thumbnails" / snes / "Named_Boxarts"
        art.mkdir(parents=True)
        (art / "Sky_ Knights.png").write_bytes(b"\x89PNG")
        self.provider = retroarch.RetroArchProvider(lambda: None, dirs=[Path(self._tmp.name) / "nope", root])

    def tearDown(self):
        self._tmp.cleanup()

    def test_finds_install_and_custom_playlist_folder(self):
        install = self.provider.install()
        self.assertEqual(install.exe, self.root / "retroarch.exe")
        self.assertEqual(install.playlists, self.root / "lists")
        self.assertEqual(install.thumbnails, self.root / "thumbnails")

    def test_games_from_both_playlist_formats(self):
        games = self.provider.games()
        self.assertEqual([(g.system, g.name) for g in games],
                         [("PlayStation", "Racer"), ("SNES", "Comet Quest (USA)"), ("SNES", "Sky: Knights")])
        sky = games[2]
        self.assertEqual(sky.core, str(self.root / "cores" / "snes9x_libretro.dll"))
        self.assertTrue(sky.boxart.endswith("Sky_ Knights.png"))
        self.assertEqual(games[1].boxart, "")

    def test_tiles(self):
        tiles = {t.name: t for t in self.provider.discover()}
        sky = tiles["Sky: Knights"]
        self.assertEqual(sky.kind, config.PROGRAM)
        self.assertTrue(sky.id.startswith("ra-nintendo_super_nintendo_entertainment_system-"))
        self.assertEqual(sky.target, str(self.root / "retroarch.exe"))
        self.assertEqual(sky.args, f'-f -L "{self.root / "cores" / "snes9x_libretro.dll"}" "D:\\roms\\snes\\Sky: Knights.zip#sky.sfc"')
        self.assertEqual(retroarch.system_of(sky), "SNES")
        self.assertEqual(sections.section_of(sky), sections.GAMES)
        self.assertEqual(self.provider.artwork(sky)["poster"].name, "Sky_ Knights.png")
        # Ids are stable between scans, so re-importing finds the same games.
        self.assertEqual(sky.id, {t.name: t for t in self.provider.discover()}["Sky: Knights"].id)

    def test_unknown_system_name(self):
        self.assertEqual(retroarch.system_name("my_arcade_picks"), "My Arcade Picks")
        self.assertIsNone(retroarch.system_of(config.Tile(config.PROGRAM, "P", r"C:\p.exe")))

    def test_running_matches_the_game_not_any_retroarch(self):
        sky = {t.name: t for t in self.provider.discover()}["Sky: Knights"]
        exe = str(self.root / "retroarch.exe")
        procs = [{"pid": 1, "exe": exe, "cmdline": [exe, "-f", "-L", "core.dll", r"D:\roms\snes\Comet Quest (USA).sfc"]},
                 {"pid": 2, "exe": exe, "cmdline": [exe, "-f", "-L", "core.dll", r"D:\roms\snes\Sky: Knights.zip#sky.sfc"]}]
        self.assertEqual(launcher.running_pids(sky, processes=procs), [2])

    def test_no_retroarch(self):
        provider = retroarch.RetroArchProvider(lambda: None, dirs=[Path(self._tmp.name) / "nope"])
        self.assertEqual(provider.discover(), [])


class ShelfTests(unittest.TestCase):
    def cards(self):
        return [({"id": "g1", "name": "Neon", "category": "game"}, 50),
                ({"id": "ra-snes-1", "name": "Comet", "category": "game", "system": "SNES"}, 90),
                ({"id": "ra-psx-1", "name": "Racer", "category": "game", "system": "PlayStation"}, 0),
                ({"id": "v1", "name": "Plex", "category": "video"}, 10)]

    def test_system_shelves(self):
        shelves = sections.home_shelves([], self.cards())
        self.assertEqual([s["title"] for s in shelves], ["SNES", "Your Games", "Movies & TV", "PlayStation"])
        self.assertEqual([i["id"] for i in shelves[1]["items"]], ["g1"])

    def test_off_keeps_them_on_your_games(self):
        shelves = sections.home_shelves([], self.cards(), systems=False)
        self.assertEqual([s["title"] for s in shelves], ["Your Games", "Movies & TV"])
        self.assertEqual(len(shelves[0]["items"]), 3)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_import_and_shelf_setting(self):
        tile = config.Tile(config.PROGRAM, "Comet Quest", r"C:\RA\retroarch.exe", id="ra-nintendo_super_nintendo_entertainment_system-abc123",
                           args='-f -L "C:\\RA\\cores\\snes.dll" "D:\\roms\\comet.sfc"')
        for name in ("steam", "epic", "gog"):
            mock.patch.object(self.api.registry.get(name), "discover", return_value=[]).start()
        mock.patch.object(self.api.registry.get("retroarch"), "discover", return_value=[tile]).start()
        self.addCleanup(mock.patch.stopall)
        games = self.api.scan_games()["games"]
        self.assertEqual([(g["source"], g["name"]) for g in games], [("RetroArch", "Comet Quest")])
        self.api.import_games([tile.id])
        state = self.api.state()
        item = next(i for i in state["items"]["games"] if i["id"] == tile.id)
        self.assertEqual((item["subtitle"], item["provider"]), ("SNES", "retroarch"))
        self.assertIn("SNES", [s["title"] for s in state["shelves"]])
        self.api.activate("action:systems")
        self.assertNotIn("SNES", [s["title"] for s in self.api.state()["shelves"]])
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertFalse(reloaded.settings["system_shelves"])


if __name__ == "__main__":
    unittest.main()
