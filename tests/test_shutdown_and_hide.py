import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from gamenow.api import Api
from gamenow import config, system


class ShutdownAndHideTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.api = Api(config_path=Path(self.tmp.name) / "config.json", start_threads=False)

    def test_main_window_close_destroys_even_hidden_menu(self):
        api = self.api
        menu, web, main = Mock(), Mock(), Mock()
        api.menu, api._web, api.window = menu, web, main
        api.menu_open = False
        api.web_mode = True
        with patch.object(system, "repair_taskbar"):
            api.on_launcher_closing()
            api.on_launcher_closed()
            api.on_launcher_closed()
        self.assertTrue(api._shutdown.is_set())
        menu.destroy.assert_called_once()
        web.destroy.assert_called_once()
        self.assertIsNone(api.menu)
        self.assertIsNone(api._web)
        self.assertFalse(api.web_mode)
        self.assertIsNone(api.window)
        main.show.assert_not_called()

    def test_exit_uses_shutdown_not_window_hide(self):
        with patch.object(self.api, "request_exit") as request:
            self.api.activate("action:exit")
        request.assert_called_once_with()

    def test_hide_recent_only_steam_title_persists(self):
        api = self.api
        api._steam_names = {"42": "Framepacer"}
        api._steam_played = {"42": 1700000000}
        self.assertEqual(api._recent_items()[0]["id"], "recent:steam-42")
        self.assertTrue(api.item_action("recent:steam-42", "hide")["ok"])
        self.assertFalse(api._recent_items())
        self.assertIn("steam:42", config.load_settings(api.path)["hidden_games"])
        with patch.object(api.registry.get("steam"), "discover", return_value=[
            config.Tile(config.STEAM, "Framepacer", "42", id="steam-42")
        ]), patch.object(api.registry.get("epic"), "discover", return_value=[]), patch.object(api.registry.get("gog"), "discover", return_value=[]):
            api._sync_installed_games()
        self.assertNotIn("steam-42", [t.id for t in api.tiles])

    def test_hide_and_restore_manual_app_keeps_metadata(self):
        api = self.api
        api.add_tile("web", "https://example.com", "Example")
        tile = next(t for t in api.tiles if t.name == "Example")
        api.item_state.set_favorite(tile.id, True)
        api.item_state.mark_played(tile.id, 1700000000)
        self.assertTrue(api.item_action("recent:" + tile.id, "hide")["ok"])
        self.assertNotIn(tile.id, [t.id for t in api._visible_tiles()])
        self.assertNotIn("recent:" + tile.id, [t["id"] for t in api._recent_items()])
        self.assertIsNotNone(api._tile(tile.id))
        self.assertTrue(api.item_state.get(tile.id).favorite)
        api.activate("action:restorehidden-confirm")
        self.assertIn(tile.id, [t.id for t in api._visible_tiles()])

    def test_inline_menu_closes_without_creating_or_destroying_native_window(self):
        api = self.api
        api.window = Mock()
        api.window.evaluate_js.return_value = True
        api._menu_target = (123, 456, "GameNow")
        api.hidden = False
        api.web_mode = False
        with patch.object(api, "_hwnd", return_value=123), patch.object(system, "set_taskbar_visible") as taskbar:
            api._show_menu()
            self.assertTrue(api._inline_menu)
            self.assertTrue(api.menu_open)
            self.assertIsNone(api.menu)
            api._close_menu()
            self.assertFalse(api._inline_menu)
            self.assertFalse(api.menu_open)
            self.assertIsNone(api.menu)
            taskbar.assert_not_called()
        api.window.evaluate_js.assert_any_call("window.ov && window.ov.close()")

