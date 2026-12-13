import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import config, discovery, sections
from gamenow.api import Api


class DiscoveryTests(unittest.TestCase):
    def test_move_visible_apps_keeps_other_tiles_in_their_slots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            api = Api(config_path=path, start_threads=False)
            order = [
                config.Tile(config.PROGRAM, "Alpha", "alpha.exe", id="app-alpha"),
                config.Tile(config.WEB, "Cinema", "https://example.com", id="app-video"),
                config.Tile(config.PROGRAM, "Beta", "beta.exe", id="app-beta"),
                config.Tile(config.PROGRAM, "Gamma", "gamma.exe", id="app-gamma"),
            ]
            api.tiles = list(order)
            api.item_state.set_category("app-video", "video")
            self.assertFalse(api.move("app-alpha", 1, "app-video")["ok"])
            self.assertFalse(api.move("app-alpha", 1, "app-gamma")["ok"])
            self.assertEqual(api.tiles, order)
            self.assertTrue(api.move("app-alpha", 1, "app-beta")["ok"])
            expected = [order[i].id for i in (2, 1, 0, 3)]
            self.assertEqual([tile.id for tile in api.tiles], expected)
            restored = Api(config_path=path, start_threads=False)
            self.assertEqual([tile.id for tile in restored.tiles if tile.id in expected], expected)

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

    def test_games_shelf_reports_installation_missing_after_provider_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            game = config.Tile(config.STEAM, "Example", "620", id="steam-620")
            api.tiles.append(game)

            def missing():
                games = api.state()["items"]["games"]
                return next(item for item in games if item["id"] == game.id)["installationMissing"]

            self.assertIs(missing(), False)
            api._installed_sources["steam"] = set()
            self.assertIs(missing(), True)
            api._installed_sources["steam"].add("620")
            self.assertIs(missing(), False)

    def test_default_on_imports_detected_games_and_preserves_saved_steam_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            steam = api.registry.get("steam")
            game = config.Tile(config.STEAM, "Example", "12345", id="steam-12345")
            with patch.object(steam, "discover", return_value=[game]), \
                 patch.object(api.registry.get("epic"), "discover", return_value=[]), \
                 patch.object(api.registry.get("gog"), "discover", return_value=[]), \
                 patch.object(api.registry.get("retroarch"), "discover", return_value=[]):
                self.assertTrue(api.settings["auto_import_games"])
                api._sync_installed_games()
                api._sync_installed_games()
                self.assertEqual(sum(t.target == "12345" for t in api.tiles), 1)
                api.item_state.set_favorite(game.id, True)
                self.assertIn(game.id, [t.id for t in api._visible_tiles()])
                with patch.object(steam, "discover", return_value=[]):
                    api._sync_installed_games()
                    self.assertIn(game.id, [t.id for t in api._visible_tiles()])
                    self.assertTrue(api.item_state.get(game.id).favorite)
                    self.assertEqual(api._tile_item(game)["subtitle"], "Not detected as installed")
                api._sync_installed_games()
                self.assertTrue(api.remove(game.id)["ok"])
                api._sync_installed_games()
                self.assertNotIn(game.id, [t.id for t in api._visible_tiles()])
                self.assertTrue(api.item_state.get(game.id).favorite)
                api.import_games([game.id])
                self.assertIn(game.id, [t.id for t in api._visible_tiles()])

    def test_opt_out_updates_availability_and_preserves_manual_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            api = Api(config_path=path, start_threads=False)
            api.activate("action:autoimport")  # Explicit opt-out with the new default.
            api = Api(config_path=path, start_threads=False)
            self.assertFalse(api.settings["auto_import_games"])
            self.assertTrue(api.add_tile("steam", "620", "My Portal shortcut")["ok"])
            saved = next(t for t in api.tiles if t.target == "620")
            api.item_state.set_favorite(saved.id, True)
            api.item_state.mark_played(saved.id, 123)
            portal = config.Tile(config.STEAM, "Portal 2", "620", id="steam-620")
            new = config.Tile(config.STEAM, "New game", "440", id="steam-440")
            with patch.object(api.registry.get("steam"), "discover", return_value=[portal, new]) as scan, \
                 patch.object(api.registry.get("epic"), "discover", return_value=[]), \
                 patch.object(api.registry.get("gog"), "discover", return_value=[]), \
                 patch.object(api.registry.get("retroarch"), "discover", return_value=[]):
                self.assertFalse(api.settings["auto_import_games"])
                api._sync_installed_games()
                self.assertEqual(api._installed_sources["steam"], {"620", "440"})
                self.assertEqual(api._tile_item(saved)["subtitle"], "Steam game")
                self.assertNotIn(new.id, [t.id for t in api.tiles])
                checklist = {g["key"]: g for g in api.scan_games()["games"]}
                self.assertTrue(checklist[portal.id]["added"])
                self.assertFalse(checklist[new.id]["added"])
                self.assertEqual(api.import_games([new.id])["count"], 1)
                scan.return_value = []
                api._sync_installed_games()

            restored = Api(config_path=path, start_threads=False)
            self.assertFalse(restored.settings["auto_import_games"])
            self.assertIn(new.id, [t.id for t in restored._visible_tiles()])
            self.assertEqual([t.name for t in restored._visible_tiles() if t.target == "620"],
                             ["My Portal shortcut"])
            self.assertTrue(restored.item_state.get(saved.id).favorite)
            self.assertIn(saved.id, [t.id for _, t in restored._recent_tiles()])
            self.assertEqual(api._tile_item(saved)["subtitle"], "Not detected as installed")

    def test_auto_import_setting_defaults_on_unless_saved_off(self):
        self.assertTrue(config.settings_from({})["auto_import_games"])
        for value in (None, "true", 1):
            with self.subTest(value=value):
                self.assertTrue(config.settings_from({"settings": {"auto_import_games": value}})
                                ["auto_import_games"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            api = Api(config_path=path, start_threads=False)
            self._assert_auto_import_card(api, True)
            api.activate("action:autoimport")
            api = Api(config_path=path, start_threads=False)
            self._assert_auto_import_card(api, False)
            api.activate("action:autoimport")
            self._assert_auto_import_card(Api(config_path=path, start_threads=False), True)

    def _assert_auto_import_card(self, api, enabled):
        card = next(c for c in api.state()["items"]["settings"] if c["id"] == "action:autoimport")
        self.assertEqual((card["subtitle"], card["toggle"]), ("On" if enabled else "Off", enabled))

    def test_manual_steam_add_after_empty_snapshot_is_visible_and_launchable(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            api._installed_sources = {"steam": set()}
            self.assertTrue(api.add_tile("steam", "620", "Portal 2")["ok"])
            game = next(t for t in api.tiles if t.kind == config.STEAM and t.target == "620")
            self.assertIn(game.id, [t.id for t in api._visible_tiles()])
            api.item_state.set_favorite(game.id, True)
            api._steam_played = {"620": 123}
            self.assertIn(game.id, [t.id for _, t in api._recent_tiles()])
            self.assertEqual(api._tile_item(game)["subtitle"], "Not detected as installed")
            with patch.object(api, "_switch_to_running", return_value=False), \
                 patch("gamenow.services.session.system.allow_any_foreground"), \
                 patch("gamenow.services.session.launcher.launch", return_value=(lambda: False, 60)) as launch:
                result = api.activate(game.id)
                self.assertEqual(result.get("splash"), "Portal 2")
                launch.assert_called_once_with(game)
            api._installed_sources = {"steam": {"620"}}
            self.assertEqual(api._tile_item(game)["subtitle"], "Steam game")
            self.assertTrue(api.item_state.get(game.id).favorite)
            api._hide_library_item(game)
            self.assertNotIn(game.id, [t.id for t in api._visible_tiles()])
            self.assertNotIn(game.id, [t.id for _, t in api._recent_tiles()])

    def test_unavailable_saved_games_remain_visible_and_keep_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = Api(config_path=root / "config.json", start_threads=False)
            path = root / "Offline.exe"
            path.write_bytes(b"fixture")
            local = discovery.local_tile(path)
            gog = config.Tile(config.PROGRAM, "GOG fixture", str(root / "GOG.exe"), id="gog-123")
            epic = config.Tile(config.URI, "Epic fixture", "com.epicgames.launcher://apps/fixture", id="epic-fixture")
            api.tiles.extend([local, gog, epic])
            for tile in (local, gog, epic):
                api.item_state.set_favorite(tile.id, True)
                api.item_state.mark_played(tile.id, 123)
            api._installed_sources = {"local": set(), "gog": set(), "epic": set()}
            path.unlink()
            for tile in (local, gog, epic):
                self.assertIn(tile.id, [t.id for t in api._visible_tiles()])
                self.assertIn(tile.id, [t.id for _, t in api._recent_tiles()])
                self.assertTrue(api.item_state.get(tile.id).favorite)
                self.assertEqual(api._tile_item(tile)["subtitle"], "Installation not detected")
            with patch.object(api, "_switch_to_running", return_value=False), \
                 patch("gamenow.services.session.launcher.launch") as launch:
                result = api.activate(local.id)
                self.assertIn("Reconnect the drive", result["failed"]["message"])
                launch.assert_not_called()
            path.write_bytes(b"fixture")
            api._installed_sources["local"] = {local.id}
            self.assertEqual(api._tile_item(local)["subtitle"], "Local game")
            self.assertTrue(api.item_state.get(local.id).favorite)
            api._hide_library_item(local)
            self.assertNotIn(local.id, [t.id for t in api._visible_tiles()])
            self.assertNotIn(local.id, [t.id for _, t in api._recent_tiles()])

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
