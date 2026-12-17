import tempfile
import unittest
from pathlib import Path

from gamenow import config, sections, stock
from gamenow.web_app import Api, MenuApi, PageApi


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_stock_tiles_present_by_default(self):
        names = [t.name for t in self.api.tiles]
        self.assertEqual(names, ["Steam Big Picture", "Plex", "YouTube Music", "YouTube", "Netflix"])
        apps = [i["name"] for i in self.api.state()["items"]["apps"]]
        self.assertEqual(apps, ["Plex", "YouTube Music", "YouTube", "Netflix"])

    def test_removed_stock_tile_stays_removed_until_restored(self):
        self.api.remove("stock-netflix")
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertNotIn("stock-netflix", [t.id for t in reloaded.tiles])
        reloaded.activate("action:restore")
        self.assertIn("stock-netflix", [t.id for t in reloaded.tiles])
        again = Api(config_path=self.path, start_threads=False)
        self.assertIn("stock-netflix", [t.id for t in again.tiles])

    def test_page_bridge_exposes_only_page_methods(self):
        # pywebview exposes every public attribute of the js_api object to the page, recursively.
        bridge = PageApi(self.api)
        public = {n for n in dir(bridge) if not n.startswith("_")}
        self.assertEqual(public, {"state", "activate", "add_tile", "pick_exe", "programs", "icons", "scan_games", "scan_folder", "import_folder_games", "import_games", "remove", "move", "item_action", "rename_item",
                                  "set_griddb_key", "status", "wifi_networks", "wifi_connect", "profile_add", "menu_state", "menu_action",
                                  "podcast_status", "steam_catalog_status", "steam_catalog_connect", "steam_setup_start", "steam_setup_status", "steam_setup_cancel", "steam_catalog_refresh", "steam_catalog_disconnect", "steam_catalog_games", "steam_install", "steam_install_play", "steam_downloads_open"})
        self.assertEqual(bridge.state()["sections"][0]["id"], "home")
        menu = MenuApi(self.api)
        self.assertEqual({n for n in dir(menu) if not n.startswith("_")}, {"state", "action"})

    def test_first_state_marks_page_ready(self):
        # Deferred startup work (icons, update check) waits on this.
        self.assertFalse(self.api._page_ready.is_set())
        self.api.state()
        self.assertTrue(self.api._page_ready.is_set())

    def test_state_shape(self):
        state = self.api.state()
        self.assertEqual([s["id"] for s in state["sections"]], list(sections.ORDER))
        games = state["items"]["games"]
        self.assertEqual(games[0]["name"], "Steam Big Picture")
        self.assertEqual(games[0]["kind"], "tile")
        self.assertEqual({a["id"] for a in state["items"]["utilities"]},
                         {"action:import", "action:syncgames", "action:restorehidden", "action:scanfolder", "action:add", "action:pick", "action:stats", "action:captures", "action:storage", "action:art"})
        self.assertEqual(state["tileSize"], "large")

    def test_add_steam_and_program_go_to_right_sections(self):
        self.assertTrue(self.api.add_tile("steam", "steam://rungameid/1245620", "Elden")["ok"])
        self.assertTrue(self.api.add_tile("program", r"C:\Plex\Plex.exe", "")["ok"])
        state = self.api.state()
        self.assertIn("Elden", [i["name"] for i in state["items"]["games"]])
        self.assertIn("Plex", [i["name"] for i in state["items"]["apps"]])

    def test_add_nonsteam_game_persists_on_both_shelves_without_launching(self):
        from unittest.mock import patch

        target = self.path.parent / "Standalone Game.exe"
        target.write_bytes(b"fixture, never executed")
        with patch("gamenow.launcher.launch") as launch:
            result = PageApi(self.api).add_tile("nonsteam", str(target), "My game", "--windowed")
            self.assertTrue(result["ok"], result)
            launch.assert_not_called()
        reloaded = Api(config_path=self.path, start_threads=False)
        tile = next(t for t in reloaded.tiles if t.name == "My game")
        self.assertEqual(tile.kind, config.PROGRAM)
        self.assertEqual(tile.target, str(target))
        self.assertEqual(tile.args, "--windowed")
        self.assertTrue(tile.id.startswith("local-"))
        state = reloaded.state()
        self.assertIn(tile.id, [x["id"] for x in state["items"]["games"]])
        your_games = next(s for s in state["shelves"] if s["title"] == "Your Games")
        self.assertIn(tile.id, your_games["items"])
        self.assertNotIn(tile.id, [x["id"] for x in state["items"]["apps"]])

    def test_nonsteam_cannot_duplicate_or_reclassify_a_program(self):
        target = self.path.parent / "Game.exe"
        target.touch()
        self.assertTrue(self.api.add_tile("program", str(target), "Existing app")["ok"])
        result = self.api.add_tile("nonsteam", str(target), "New game")
        self.assertFalse(result["ok"])
        self.assertIn("Shelf", result["message"])
        self.assertEqual(len([t for t in self.api.tiles if t.target == str(target)]), 1)
        self.assertIn("Existing app", [x["name"] for x in self.api.state()["items"]["apps"]])

    def test_nonsteam_deduplicates_normalized_paths_and_rejects_bad_targets(self):
        folder = self.path.parent
        target = folder / "Existing.EXE"
        target.touch()
        script = folder / "setup.cmd"
        script.touch()
        exe_folder = folder / "directory.exe"
        exe_folder.mkdir()
        for bad in ("", "relative.exe", str(folder / "missing.exe"), str(script),
                    str(exe_folder), target.as_posix() + ":stream.exe", r"\\server\share\game.exe"):
            with self.subTest(target=bad):
                self.assertFalse(self.api.add_tile("nonsteam", bad, "not added")["ok"])
        self.assertTrue(self.api.add_tile("nonsteam", str(target), "")["ok"])
        alias = folder / "subfolder"
        alias.mkdir()
        duplicate = self.api.add_tile("nonsteam", str(alias / ".." / target.name), "Duplicate")
        self.assertIn("already", duplicate["message"])
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual([t.name for t in reloaded.tiles if t.id.startswith("local-")], ["Existing"])

    def test_add_validation(self):
        self.assertFalse(self.api.add_tile("steam", "not an id", "x")["ok"])
        self.assertFalse(self.api.add_tile("program", "", "x")["ok"])
        self.assertFalse(self.api.add_tile("weird", "x", "x")["ok"])

    def test_move_swaps_within_section_only(self):
        self.api.add_tile("steam", "1001", "A")
        self.api.add_tile("program", r"C:\p.exe", "P")
        self.api.add_tile("steam", "1002", "B")
        a = next(t for t in self.api.tiles if t.name == "A")
        self.api.move(a.id, 1)
        games = [t.name for t in sections.tiles_in(sections.GAMES, self.api.tiles)]
        self.assertEqual(games, ["Steam Big Picture", "B", "A"])  # A moved past B, skipping the program
        self.assertEqual([t.name for t in sections.tiles_in(sections.APPS, self.api.tiles)],
                         ["Plex", "YouTube Music", "YouTube", "Netflix", "P"])

    def test_remove(self):
        self.api.add_tile("steam", "1001", "A")
        a = next(t for t in self.api.tiles if t.name == "A")
        self.assertTrue(self.api.remove(a.id)["ok"])
        self.assertIsNone(self.api._tile(a.id))

    def test_size_toggle_persists(self):
        self.api.activate("action:size")
        self.assertEqual(config.load_settings(self.path)["tile_size"], "small")

    def test_add_website_goes_under_apps_with_host_as_default_name(self):
        r = self.api.add_tile("web", "https://www.example.com/watch?v=1", "")
        self.assertTrue(r["ok"])
        apps = [i for i in self.api.state()["items"]["apps"] if not stock.is_stock(i["id"])]
        self.assertEqual([i["name"] for i in apps], ["www.example.com"])
        self.assertEqual(apps[0]["subtitle"], "Website")

    def test_website_requires_http_scheme(self):
        self.assertFalse(self.api.add_tile("web", "example.com", "x")["ok"])
        self.assertFalse(self.api.add_tile("web", "javascript:alert(1)", "x")["ok"])

    def test_applied_theme_persists_and_is_in_state(self):
        self.assertEqual(self.api.state()["theme"], "obsidian")
        self.assertEqual(self.api.activate("action:theme")["open"], "theme")
        self.assertEqual(self.api.state()["theme"], "obsidian")
        self.assertTrue(self.api.activate("action:theme-apply:light")["ok"])
        self.assertEqual(self.api.state()["theme"], "light")
        self.assertIn("Light", [i["subtitle"] for i in self.api.state()["items"]["settings"]])
        self.assertEqual(config.load_settings(self.path)["theme"], "light")
        self.assertTrue(self.api.activate("action:theme-apply:obsidian")["ok"])
        self.assertEqual(self.api.state()["theme"], "obsidian")


    def test_dynamic_background_setting(self):
        self.assertTrue(self.api.state()["dynamicBg"])
        self.api.activate("action:dynamicbg")
        self.assertFalse(self.api.state()["dynamicBg"])
        self.assertFalse(config.load_settings(self.path)["dynamic_bg"])

    def test_stock_apps_have_a_tagline_other_tiles_none(self):
        apps = {i["id"]: i for i in self.api.state()["items"]["apps"]}
        self.assertEqual(apps["stock-netflix"]["tagline"], "Movies, series and originals.")
        self.api.add_tile("web", "https://example.com", "Example")
        site = next(i for i in self.api.state()["items"]["apps"] if i["name"] == "Example")
        self.assertEqual(site["tagline"], "")

    def test_accessibility_settings_cycle_persist_and_reach_the_page(self):
        st = self.api.state()
        self.assertEqual((st["textSize"], st["highContrast"], st["reduceMotion"], st["swapAB"]),
                         ("normal", False, False, False))
        self.api.activate("action:textsize")
        self.api.activate("action:contrast")
        self.api.activate("action:motion")
        self.api.activate("action:swapab")
        st = self.api.state()
        self.assertEqual((st["textSize"], st["highContrast"], st["reduceMotion"], st["swapAB"]),
                         ("large", True, True, True))
        saved = config.load_settings(self.path)
        self.assertEqual(saved["text_size"], "large")
        self.assertTrue(saved["high_contrast"] and saved["reduce_motion"] and saved["swap_ab"])
        self.api.activate("action:textsize")
        self.api.activate("action:textsize")
        self.assertEqual(self.api.state()["textSize"], "normal")      # wraps round

    def test_bad_accessibility_values_fall_back(self):
        settings = config.settings_from({"settings": {"text_size": "huge", "high_contrast": "yes"}})
        self.assertEqual(settings["text_size"], "normal")
        self.assertFalse(settings["high_contrast"])

    def test_unknown_tile_activation_is_safe(self):
        self.assertIn("message", self.api.activate("nope"))


if __name__ == "__main__":
    unittest.main()

# Inline controls share the trusted launcher facade and are unavailable when it is closed.
class PrismBridgeTests(unittest.TestCase):
    def test_inline_bridge_rejects_closed_or_native_menu(self):
        from unittest.mock import Mock
        api = Mock()
        api.menu_open = False
        api._inline_menu = True
        bridge = PageApi(api)
        self.assertEqual(bridge.menu_state(), {})
        self.assertEqual(bridge.menu_action("volume","up"), {})
        api.menu_open = True
        api._inline_menu = False
        self.assertEqual(bridge.menu_action("volume","up"), {})
        api._inline_menu = True
        bridge.menu_action("volume","up")
        api.menu_action.assert_called_once_with("volume","up")


class SteamCatalogBridgeTests(unittest.TestCase):
    def test_connect_refresh_disconnect_and_redacted_state(self):
        from unittest.mock import patch
        from gamenow import steam_catalog
        with tempfile.TemporaryDirectory() as folder:
            api = Api(config_path=Path(folder) / "config.json", start_threads=False)
            bridge = PageApi(api)
            account, key = "76561198000000000", "0123456789abcdef" * 2
            games = [{"appid": 12, "name": "Owned"}, {"appid": 13, "name": "Hidden"}]
            with patch.object(steam_catalog.secret, "protect", side_effect=lambda value: "dpapi:" + value[::-1]), \
                 patch.object(steam_catalog.secret, "reveal", side_effect=lambda value: value[6:][::-1]), \
                 patch.object(steam_catalog, "fetch", return_value=games):
                self.assertTrue(bridge.steam_catalog_connect(account, key)["ok"])
                api.add_tile("steam", "12", "Installed alias")
                api.settings["hidden_games"].append("steam:13")
                state = bridge.state()
                self.assertNotIn(key, repr(state))
                self.assertNotIn(account, repr(state))
                self.assertNotIn("Owned", repr(state))
                cards = bridge.steam_catalog_games()["items"]
                self.assertEqual([card["name"] for card in cards], ["Installed alias"])
                self.assertTrue(bridge.steam_catalog_refresh()["ok"])
                self.assertTrue(bridge.steam_catalog_disconnect()["ok"])
                self.assertFalse(bridge.steam_catalog_status()["connected"])

    def test_catalog_marks_unimported_manifest_without_mutating_library(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "steam"
            apps = root / "steamapps"
            apps.mkdir(parents=True)
            (apps / "appmanifest_12.acf").write_text('"AppState" { "appid" "12" "name" "Local" }')
            api = Api(config_path=Path(folder) / "config.json", start_threads=False)
            before = list(api.tiles)
            with patch("gamenow.win.steam_path", return_value=root), \
                 patch.object(api._steam_catalog, "games", return_value=[{"appid": 12, "name": "Owned"}, {"appid": 13, "name": "Other"}]):
                cards = api.steam_catalog_games()["items"]
            self.assertEqual([(c["name"], c["subtitle"]) for c in cards],
                             [("Owned", "Owned on Steam \u00b7 Install"), ("Other", "Owned on Steam \u00b7 Install")])
            self.assertEqual(api.tiles, before)
