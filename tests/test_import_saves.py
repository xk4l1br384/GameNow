"""Import retries after a failed atomic write, through the page bridge."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import config, discovery, safeio
from gamenow.api import Api
from gamenow.services.facades import PageApi


class ImportSaveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "config.json"
        self.api = self.reopen()
        self.page = PageApi(self.api)
        offline = self.root / "Offline.exe"
        offline.write_bytes(b"fixture")
        self.assertTrue(self.page.add_tile("nonsteam", str(offline), "Offline")["ok"])
        self.offline = discovery.local_tile(offline).id
        self.api.item_state.set_custom_name(self.offline, "My offline game")
        self.api.item_state.set_favorite(self.offline, True)
        self.api.item_state.mark_played(self.offline, 123)
        self.api._save()
        offline.unlink()

    def reopen(self):
        return Api(config_path=self.path, start_threads=False)

    def assert_offline_preserved(self, api):
        self.assertIn(self.offline, [t.id for t in api._visible_tiles()])
        state = api.item_state.get(self.offline)
        self.assertEqual((state.custom_name, state.favorite, state.last_played, state.play_count),
                         ("My offline game", True, 123, 1))

    def fail_save(self, submit, *, count=False):
        previous = self.path.read_bytes()
        with patch.object(safeio, "write_text", side_effect=OSError("disk full")), \
                patch.object(self.api, "_queue_icon") as icon, patch.object(self.api, "_queue_art") as art:
            result = submit()
            icon.assert_not_called()
            art.assert_not_called()
        self.assertFalse(result["ok"], result)
        self.assertIn("Try again", result["message"])
        if count:
            self.assertEqual(result["count"], 0)
            self.assertTrue(result["retry"])
        self.assertEqual(self.path.read_bytes(), previous)
        self.assert_offline_preserved(self.reopen())

    def test_manual_shortcut_forms_can_retry_without_leaving_an_unsaved_tile(self):
        exe = self.root / "New.exe"
        exe.write_bytes(b"fixture")
        for kind, target in (("nonsteam", str(exe)), ("steam", "450"),
                             ("program", str(self.root / "Other.exe")), ("web", "https://example.com")):
            with self.subTest(kind=kind):
                name = f"New {kind}"

                def submit():
                    return self.page.add_tile(kind, target, name)

                self.fail_save(submit)
                self.assertFalse(any(t.name == name for t in self.api.tiles))
                self.assertTrue(submit()["ok"])
                reloaded = self.reopen()
                self.assertEqual(sum(t.name == name for t in reloaded.tiles), 1)
                self.assert_offline_preserved(reloaded)

    def test_folder_retry_reuses_the_same_selection_and_token(self):
        exe = self.root / "Scanned.exe"
        exe.write_bytes(b"fixture")
        result = self.page.scan_folder(str(self.root))
        key = next(g["key"] for g in result["games"] if g["source"] == str(exe))
        self.api._installed_sources["local"] = set()

        def submit():
            return self.page.import_folder_games([key], result["token"])

        self.fail_save(submit, count=True)
        self.assertIsNone(self.api._tile(key))
        self.assertNotIn(key, self.api._installed_sources["local"])
        self.assertEqual(submit()["count"], 1)
        self.assertEqual(submit()["count"], 0)
        reloaded = self.reopen()
        self.assertEqual(sum(t.id == key for t in reloaded.tiles), 1)
        self.assert_offline_preserved(reloaded)

    def test_store_batch_retries_both_new_and_hidden_games(self):
        self.assertTrue(self.page.add_tile("steam", "450", "Hidden original")["ok"])
        existing = next(t for t in self.api.tiles if t.target == "450")
        self.api.item_state.set_custom_name(existing.id, "Keep this alias")
        self.api.item_state.mark_played(existing.id, 456)
        self.page.item_action(existing.id, "hide")
        found = [("Steam", config.Tile(config.STEAM, "Discovered", "450", id="steam-450")),
                 ("Steam", config.Tile(config.STEAM, "New", "451", id="steam-451"))]
        self.api._installed_sources["steam"] = set()

        def submit():
            return self.page.import_games(["steam-450", "steam-451"])

        with patch.object(self.api, "_discovered", return_value=found):
            self.fail_save(submit, count=True)
            self.assertNotIn(existing.id, [t.id for t in self.api._visible_tiles()])
            self.assertIsNone(self.api._tile("steam-451"))
            self.assertEqual(self.api._installed_sources["steam"], set())
            self.assertEqual(submit()["count"], 2)
            self.assertEqual(submit()["count"], 0)
        reloaded = self.reopen()
        self.assertEqual([t.id for t in reloaded._visible_tiles() if t.target == "450"], [existing.id])
        self.assertEqual(sum(t.id == "steam-451" for t in reloaded.tiles), 1)
        self.assertEqual(reloaded.item_state.get(existing.id).custom_name, "Keep this alias")
        self.assertEqual(reloaded.item_state.get(existing.id).last_played, 456)
        self.assert_offline_preserved(reloaded)

    def test_auto_import_still_reports_availability_and_retries_new_games_on_next_sync(self):
        game = config.Tile(config.STEAM, "Found", "451", id="steam-451")

        self.api.settings["auto_import_games"] = True
        with patch.object(self.api.registry.get("steam"), "discover", return_value=[game]), \
                patch.object(self.api.registry.get("epic"), "discover", return_value=[]), \
                patch.object(self.api.registry.get("gog"), "discover", return_value=[]):
            with patch.object(safeio, "write_text", side_effect=OSError("disk full")):
                self.api._sync_installed_games()
            self.assertEqual(self.api._installed_sources["steam"], {"451"})
            self.assertIsNone(self.api._tile(game.id))
            self.api._sync_installed_games()
            self.api._sync_installed_games()
        reloaded = self.reopen()
        self.assertEqual(sum(t.id == game.id for t in reloaded.tiles), 1)
        self.assert_offline_preserved(reloaded)
