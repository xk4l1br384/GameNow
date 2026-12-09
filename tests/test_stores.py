import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, launcher, sections
from gamenow.providers import epic, gog
from gamenow.web_app import Api

FORTNITE_LIKE = {
    "AppName": "Fennel", "DisplayName": "Rocket Rally", "InstallLocation": r"D:\Epic\RocketRally",
    "LaunchExecutable": r"Binaries\Win64\Rally.exe", "CatalogNamespace": "ns1", "CatalogItemId": "item1",
    "MainGameAppName": "Fennel", "AppCategories": ["public", "games", "applications"],
    "bIsIncompleteInstall": False,
}


def write_manifests(folder: Path, *records):
    folder.mkdir(parents=True, exist_ok=True)
    for i, rec in enumerate(records):
        (folder / f"{i:02d}.item").write_text(json.dumps(rec), encoding="utf-8")


class EpicTests(unittest.TestCase):
    def test_parse_game(self):
        g = epic.parse_manifest(FORTNITE_LIKE)
        self.assertEqual((g.app_name, g.name, g.folder), ("Fennel", "Rocket Rally", r"D:\Epic\RocketRally"))
        self.assertEqual(g.exe, r"D:\Epic\RocketRally\Binaries\Win64\Rally.exe")
        self.assertEqual(g.uri, "com.epicgames.launcher://apps/ns1%3Aitem1%3AFennel?action=launch&silent=true")

    def test_skips_dlc_engines_and_unfinished(self):
        self.assertIsNone(epic.parse_manifest({**FORTNITE_LIKE, "AppName": "FennelDLC"}))
        self.assertIsNone(epic.parse_manifest({**FORTNITE_LIKE, "AppCategories": ["engines"]}))
        self.assertIsNone(epic.parse_manifest({**FORTNITE_LIKE, "bIsIncompleteInstall": True}))
        self.assertIsNone(epic.parse_manifest({**FORTNITE_LIKE, "CatalogItemId": ""}))
        self.assertIsNone(epic.parse_manifest("not a dict"))

    def test_installed_reads_folder_and_ignores_junk(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Manifests"
            write_manifests(folder, FORTNITE_LIKE,
                            {**FORTNITE_LIKE, "AppName": "Sugar", "MainGameAppName": "Sugar", "DisplayName": "Hollow Pines"})
            (folder / "broken.item").write_text("{nope", encoding="utf-8")
            games = epic.installed(folder)
            self.assertEqual([g.name for g in games], ["Hollow Pines", "Rocket Rally"])
            tiles = epic.EpicProvider(folder).discover()
            self.assertEqual(tiles[1].id, "epic-Fennel")
            self.assertEqual((tiles[1].kind, tiles[1].folder), (config.URI, r"D:\Epic\RocketRally"))
            self.assertEqual(epic.exe_for(tiles[1], folder), r"D:\Epic\RocketRally\Binaries\Win64\Rally.exe")
        self.assertEqual(epic.installed(Path(tmp) / "missing"), [])


class GogTests(unittest.TestCase):
    REGISTRY = {
        "1207658924": {"gameName": "Lantern Keep", "exe": r"C:\GOG Games\Lantern Keep\keep.exe",
                       "launchParam": "-nolauncher", "path": r"C:\GOG Games\Lantern Keep"},
        "1400000001": {"gameName": "Lantern Keep: Soundtrack", "exe": r"C:\GOG Games\Lantern Keep\keep.exe",
                       "dependsOn": "1207658924"},
        "1300000000": {"gameName": "Broken", "exe": ""},
        "notanid": {"gameName": "X", "exe": r"C:\x.exe"},
    }

    def test_parse_and_skip_dlc(self):
        games = gog.installed(lambda: self.REGISTRY)
        self.assertEqual([(g.game_id, g.name, g.args) for g in games],
                         [("1207658924", "Lantern Keep", "-nolauncher")])

    def test_tiles_are_program_games(self):
        tile = gog.GogProvider(lambda: self.REGISTRY).discover()[0]
        self.assertEqual((tile.kind, tile.id, tile.target, tile.args),
                         (config.PROGRAM, "gog-1207658924", r"C:\GOG Games\Lantern Keep\keep.exe", "-nolauncher"))
        self.assertEqual(sections.section_of(tile), sections.GAMES)
        self.assertEqual(sections.section_of(config.Tile(config.PROGRAM, "Kodi", r"C:\kodi.exe")), sections.APPS)


class UriTileTests(unittest.TestCase):
    TILE = config.Tile(config.URI, "Rocket Rally", "com.epicgames.launcher://apps/x?action=launch",
                       id="epic-Fennel", folder=r"D:\Epic\RocketRally")

    def test_round_trip_and_validation(self):
        self.assertEqual(config.Tile.from_dict(self.TILE.to_dict()), self.TILE)
        self.assertNotIn("folder", config.Tile(config.PROGRAM, "P", r"C:\p.exe").to_dict())
        with self.assertRaises(ValueError):
            config.Tile(config.URI, "Bad", "not a link")

    def test_launch_opens_link_and_watches_folder(self):
        with mock.patch("os.path.isdir", return_value=True), \
                mock.patch.object(launcher.win, "open_uri") as open_uri, \
                mock.patch.object(launcher, "folder_probe", return_value="probe") as probe:
            result = launcher.launch(self.TILE)
        open_uri.assert_called_once_with(self.TILE.target)
        probe.assert_called_once_with(r"D:\Epic\RocketRally")
        self.assertEqual(result, ("probe", 120.0))
        with mock.patch("os.path.isdir", return_value=False), self.assertRaises(FileNotFoundError):
            launcher.launch(self.TILE)

    def test_running_matches_install_folder(self):
        procs = [{"pid": 5, "exe": r"D:\Epic\RocketRally\Binaries\Win64\Rally.exe"},
                 {"pid": 6, "exe": r"D:\Epic\RocketRallyTwo\x.exe"}]
        self.assertEqual(launcher.running_pids(self.TILE, processes=procs), [5])


class ImportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.found = {
            "steam": [config.Tile(config.STEAM, "Neon Drift", "1001", id="steam-1001"),
                      config.Tile(config.STEAM, "Starfall", "2040", id="steam-2040")],
            "epic": [UriTileTests.TILE],
            "gog": [config.Tile(config.PROGRAM, "Lantern Keep", r"C:\keep.exe", id="gog-1207658924")],
        }
        self.api.add_tile("steam", "1001", "Neon Drift")   # added earlier, with a random id
        for name, tiles in self.found.items():
            mock.patch.object(self.api.registry.get(name), "discover", return_value=tiles).start()
        self.addCleanup(mock.patch.stopall)

    def tearDown(self):
        self._tmp.cleanup()

    def test_scan_lists_all_sources_and_marks_added(self):
        games = self.api.scan_games()["games"]
        self.assertEqual([(g["key"], g["source"], g["added"]) for g in games], [
            ("steam-1001", "Steam", True), ("steam-2040", "Steam", False),
            ("epic-Fennel", "Epic Games", False), ("gog-1207658924", "GOG", False)])

    def test_one_broken_source_does_not_hide_the_rest(self):
        with mock.patch.object(self.api.registry.get("epic"), "discover", side_effect=OSError("boom")):
            keys = [g["key"] for g in self.api.scan_games()["games"]]
        self.assertNotIn("epic-Fennel", keys)
        self.assertIn("gog-1207658924", keys)

    def test_import_only_chosen_and_new(self):
        r = self.api.import_games(["epic-Fennel", "gog-1207658924", "steam-1001", "bogus"])
        self.assertEqual((r["count"], r["message"]), (2, "Added 2 games."))
        reloaded = Api(config_path=self.path, start_threads=False)
        games = [i["name"] for i in reloaded.state()["items"]["games"]]
        self.assertIn("Rocket Rally", games)
        self.assertIn("Lantern Keep", games)   # a GOG program sits with the games
        item = next(i for i in reloaded.state()["items"]["games"] if i["id"] == "epic-Fennel")
        self.assertEqual((item["subtitle"], item["provider"], item["category"]), ("Epic Games", "epic", "game"))
        self.assertEqual(self.api.import_games(["epic-Fennel"])["count"], 0)

    def test_config_backup_before_upgrade(self):
        data = json.loads(self.path.read_text())
        data["version"] = 3
        self.path.write_text(json.dumps(data))
        self.api.import_games(["epic-Fennel"])
        self.assertTrue(config.backup_path(self.path, 3).exists())
        self.assertEqual(json.loads(self.path.read_text())["version"], config.SCHEMA_VERSION)

    def test_import_card_opens_checklist(self):
        self.assertEqual(self.api.activate("action:import")["open"], "import")


if __name__ == "__main__":
    unittest.main()
