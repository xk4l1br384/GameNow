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

    def _stores(self, api, steam_games):
        return [patch.object(api.registry.get("steam"), "discover", return_value=steam_games),
                patch.object(api.registry.get("epic"), "discover", return_value=[]),
                patch.object(api.registry.get("gog"), "discover", return_value=[])]

    def _sync(self, api, steam_games, add_new=None):
        patches = self._stores(api, steam_games)
        for p in patches:
            p.start()
        try:
            api._sync_installed_games(add_new)
        finally:
            for p in patches:
                p.stop()

    def test_background_sync_adds_nothing_unless_turned_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            game = config.Tile(config.STEAM, "Example", "12345", id="steam-12345")
            self._sync(api, [game])
            self.assertFalse(any(t.target == "12345" for t in api.tiles))
            self._sync(api, [game], add_new=True)          # Refresh installed games: asked for
            self.assertEqual(sum(t.target == "12345" for t in api.tiles), 1)
            self._sync(api, [game], add_new=True)
            self.assertEqual(sum(t.target == "12345" for t in api.tiles), 1)

    def test_automatic_adding_skips_steam_tools_and_hidden_games(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            api.settings["auto_add_games"] = True
            vr = config.Tile(config.STEAM, "SteamVR", "250820", id="steam-250820")
            game = config.Tile(config.STEAM, "Example", "12345", id="steam-12345")
            api.settings["hidden_games"].append("steam:12345")
            self._sync(api, [vr, game])
            self.assertFalse(any(t.target in ("250820", "12345") for t in api.tiles))

    def test_a_game_that_is_not_installed_stays_visible_and_playable(self):
        # Review H1: a Steam game added by App ID used to vanish once a sync had run.
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            self._sync(api, [config.Tile(config.STEAM, "Other", "400", id="steam-400")])
            self.assertTrue(api.add_tile("steam", "620", "Portal 2")["ok"])
            portal = next(t for t in api.tiles if t.name == "Portal 2")
            api.item_state.set_favorite(portal.id, True)
            card = next(it for it in api.state()["items"]["games"] if it["name"] == "Portal 2")
            self.assertEqual(card["subtitle"], "Not installed")
            self.assertIn(portal.id, [t.id for t in api._visible_tiles()])
            with patch.object(api, "_switch_to_running", return_value=True) as started:
                self.assertNotIn("no longer exists", str(api.activate(portal.id)))
            started.assert_called_once()
            # Installed later: the marker goes.
            self._sync(api, [config.Tile(config.STEAM, "Portal 2", "620", id="steam-620")])
            card = next(it for it in api.state()["items"]["games"] if it["name"] == "Portal 2")
            self.assertNotEqual(card["subtitle"], "Not installed")

    def test_hide_restore_and_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            game = config.Tile(config.STEAM, "Example", "12345", id="steam-12345")
            self._sync(api, [game], add_new=True)
            api.item_state.set_favorite(game.id, True)
            api.item_action(game.id, "hide")
            self.assertNotIn(game.id, [t.id for t in api._visible_tiles()])
            self.assertTrue(api.item_state.get(game.id).favorite)
            api._run_action("restorehidden-confirm")
            self.assertIn(game.id, [t.id for t in api._visible_tiles()])
            # With automatic adding off, Remove really removes (nothing would bring it back).
            self.assertTrue(api.remove(game.id)["ok"])
            self.assertFalse(any(t.id == game.id for t in api.tiles))
            # With it on, Remove hides instead, so the next sync doesn't add it again.
            api.settings["auto_add_games"] = True
            self._sync(api, [game])
            self.assertTrue(api.remove(game.id)["ok"])
            self._sync(api, [game])
            self.assertNotIn(game.id, [t.id for t in api._visible_tiles()])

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
