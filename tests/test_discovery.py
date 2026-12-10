import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import config, discovery, sections
from gamenow.api import Api


class DiscoveryTests(unittest.TestCase):
    def test_folder_candidates_are_read_only_and_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("Game.exe", "setup.exe", "unins000.exe", "helper.exe", "readme.txt"):
                (root / name).write_bytes(b"fixture")
            sub = root / "Other"
            sub.mkdir()
            (sub / "Other.exe").write_bytes(b"fixture")
            candidates, partial = discovery.scan_folder(root)
            self.assertFalse(partial)
            self.assertEqual([t.name for t in candidates], ["Game", "Other"])
            self.assertTrue(all(sections.section_of(t) == sections.GAMES for t in candidates))
            self.assertTrue(discovery.scan_folder(root, max_entries=1)[1])

    def test_sync_preserves_saved_metadata_and_hides_uninstalled(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            steam = api.registry.get("steam")
            game = config.Tile(config.STEAM, "Example", "12345", id="steam-12345")
            with patch.object(steam, "discover", return_value=[game]), \
                 patch.object(api.registry.get("epic"), "discover", return_value=[]), \
                 patch.object(api.registry.get("gog"), "discover", return_value=[]), \
                 patch.object(api.registry.get("retroarch"), "discover", return_value=[]):
                api._sync_installed_games()
                api._sync_installed_games()
                self.assertEqual(sum(t.target == "12345" for t in api.tiles), 1)
                api.item_state.set_favorite(game.id, True)
                self.assertIn(game.id, [t.id for t in api._visible_tiles()])
                with patch.object(steam, "discover", return_value=[]):
                    api._sync_installed_games()
                    self.assertNotIn(game.id, [t.id for t in api._visible_tiles()])
                    self.assertTrue(api.item_state.get(game.id).favorite)
                api._sync_installed_games()
                self.assertTrue(api.remove(game.id)["ok"])
                api._sync_installed_games()
                self.assertNotIn(game.id, [t.id for t in api._visible_tiles()])
                self.assertTrue(api.item_state.get(game.id).favorite)
                api.import_games([game.id])
                self.assertIn(game.id, [t.id for t in api._visible_tiles()])

    def test_folder_import_requires_scan_and_explicit_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = Api(config_path=root / "config.json", start_threads=False)
            (root / "Game.exe").write_bytes(b"fixture")
            self.assertEqual(api.import_folder_games(["anything"], "")["count"], 0)
            result = api.scan_folder(str(root))
            self.assertTrue(result["ok"])
            key = result["games"][0]["key"]
            self.assertEqual(api.import_folder_games([key], "bad")["count"], 0)
            self.assertEqual(api.import_folder_games([key], result["token"])["count"], 1)
            self.assertEqual(api.import_folder_games([key], result["token"])["count"], 0)
            self.assertIn(key, [t.id for t in api._visible_tiles()])
            self.assertEqual(api.registry.item(api._tile(key)).category, "game")
