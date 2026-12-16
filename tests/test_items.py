import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, items, padmodes, providers, sections, steam_library
from gamenow.items import ItemState, ItemStore
from gamenow.web_app import Api

# A config as written by the build before the item registry (schema version 2).
V2_CONFIG = {
    "version": 2,
    "settings": {
        "tile_size": "small", "theme": "light", "hidden_stock": ["stock-plex"],
        "sounds": False, "dim_minutes": 20, "boot_animation": False, "menu_buttons": 0x0320,
        "pad_modes": {"stock-youtube": "mouse", "abc": "keys"},
        "recent": {"abc": 1_700_000_000, "stock-netflix": 1_700_000_500},
        "action_order": {"settings": ["exit", "size"]},
    },
    "tiles": [
        {"kind": "bigpicture", "name": "Steam Big Picture", "target": "", "color": "#1a9fff", "id": "bigpicture"},
        {"kind": "steam", "name": "Elden Ring", "target": "1245620", "color": "#e86a2c", "id": "abc"},
        {"kind": "program", "name": "Kodi", "target": "C:\\Kodi\\kodi.exe", "color": "#4caf50", "id": "kodi"},
        {"kind": "web", "name": "Twitch", "target": "https://www.twitch.tv/", "color": "#9c27b0", "id": "tw"},
    ],
}


class ItemStateTests(unittest.TestCase):
    def test_bad_values_fall_back_to_defaults(self):
        s = ItemState.from_dict({"last_played": "x", "play_count": -2, "favorite": "yes",
                                 "category": "nope", "pad_mode": "joystick"})
        self.assertEqual(s, ItemState())
        self.assertEqual(ItemState.from_dict(None), ItemState())

    def test_only_non_defaults_are_stored(self):
        self.assertEqual(ItemState(favorite=True).to_dict(), {"favorite": True})
        self.assertEqual(ItemState().to_dict(), {})


class ItemStoreTests(unittest.TestCase):
    def test_mark_played_counts_and_stamps(self):
        store = ItemStore()
        store.mark_played("a", 100)
        store.mark_played("a", 200)
        self.assertEqual((store.get("a").last_played, store.get("a").play_count), (200, 2))
        self.assertEqual(store.recent(), {"a": 200})

    def test_unknown_item_reads_as_default_without_being_stored(self):
        store = ItemStore()
        self.assertEqual(store.get("zzz"), ItemState())
        self.assertEqual(store.to_json(), {})

    def test_validation(self):
        store = ItemStore()
        with self.assertRaises(ValueError):
            store.set_pad_mode("a", "joystick")
        with self.assertRaises(ValueError):
            store.set_category("a", "podcasts")
        store.set_category("a", items.MUSIC)
        store.set_favorite("a", True)
        self.assertEqual(store.to_json(), {"a": {"favorite": True, "category": "music"}})

    def test_history_is_pruned_but_choices_are_kept(self):
        store = ItemStore()
        store.set_favorite("fav", True)
        for i in range(items.KEEP_HISTORY + 10):
            store.mark_played(f"g{i}", 1000 + i)
        self.assertIn("fav", store.to_json())
        self.assertNotIn("g0", store.to_json())                       # oldest history dropped
        self.assertIn(f"g{items.KEEP_HISTORY + 9}", store.to_json())  # newest kept
        self.assertEqual(len(store.legacy_recent()), items.LEGACY_RECENT)

    def test_round_trip_and_legacy(self):
        store = ItemStore.from_legacy({"a": 5, "b": 9}, {"a": "mouse", "c": "bad"})
        self.assertEqual(store.get("a"), ItemState(last_played=5, play_count=1, pad_mode="mouse"))
        self.assertEqual(store.legacy_pad_modes(), {"a": "mouse"})
        self.assertEqual(list(store.legacy_recent()), ["b", "a"])     # newest first
        again = ItemStore.from_json(json.loads(json.dumps(store.to_json())))
        self.assertEqual(again.to_json(), store.to_json())


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.original = json.dumps(V2_CONFIG, indent=2)
        self.path.write_text(self.original, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_v2_config_migrates_without_losing_anything(self):
        api = Api(config_path=self.path, start_threads=False)
        self.assertEqual(api.item_state.get("abc"),
                         ItemState(last_played=1_700_000_000, play_count=1, pad_mode="keys"))
        self.assertEqual(api.item_state.pad_mode("stock-youtube"), "mouse")
        api._save()

        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], config.SCHEMA_VERSION)
        # Every stored tile survives unchanged (stock tiles are re-added as before).
        stored = {t["id"]: t for t in data["tiles"]}
        for tile in V2_CONFIG["tiles"]:
            self.assertEqual(stored[tile["id"]], tile)
        # Every setting survives.
        for key, value in V2_CONFIG["settings"].items():
            self.assertEqual(data["settings"][key], value, key)
        self.assertEqual(data["items"]["stock-netflix"], {"last_played": 1_700_000_500, "play_count": 1})

    def test_backup_written_once_and_identical(self):
        api = Api(config_path=self.path, start_threads=False)
        api._save()
        backup = config.backup_path(self.path, 2)
        self.assertEqual(backup.read_text(encoding="utf-8"), self.original)
        api.item_state.mark_played("kodi", 1_800_000_000)
        api._save()
        self.assertEqual(backup.read_text(encoding="utf-8"), self.original)   # not overwritten
        self.assertEqual(config.backup_before_upgrade(self.path), None)       # already version 3

    def test_unversioned_config_is_backed_up_as_v1(self):
        old = {k: v for k, v in V2_CONFIG.items() if k != "version"}
        self.path.write_text(json.dumps(old), encoding="utf-8")
        self.assertEqual(config.backup_before_upgrade(self.path), config.backup_path(self.path, 1))

    def test_older_gamenow_still_reads_history_after_upgrade(self):
        api = Api(config_path=self.path, start_threads=False)
        api.item_state.mark_played("kodi", 1_800_000_000)
        api.item_state.set_pad_mode("kodi", padmodes.MOUSE)
        api._save()
        legacy = config.load_settings(self.path)   # what a version 2 build reads
        self.assertEqual(legacy["recent"]["kodi"], 1_800_000_000)
        self.assertEqual(legacy["pad_modes"]["kodi"], "mouse")
        self.assertEqual(config.load(self.path)[1].name, "Elden Ring")

    def test_save_without_items_keeps_stored_items(self):
        api = Api(config_path=self.path, start_threads=False)
        api.item_state.set_favorite("kodi", True)
        api._save()
        config.save(config.load(self.path), self.path, settings=config.load_settings(self.path))
        self.assertTrue(config.load_items(self.path).get("kodi").favorite)

    def test_new_install_has_empty_item_state(self):
        missing = Path(self._tmp.name) / "none.json"
        self.assertEqual(config.load_items(missing).to_json(), {})


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry = providers.default_registry(lambda: None)

    def item(self, tile, state=None):
        return self.registry.item(tile, state)

    def test_providers_and_categories(self):
        cases = [
            (config.Tile(config.BIG_PICTURE, "Steam Big Picture", id="bigpicture"), "steam", items.GAME, items.URI),
            (config.Tile(config.STEAM, "Elden Ring", "1245620"), "steam", items.GAME, items.URI),
            (config.Tile(config.STORE, "Netflix", "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App", id="stock-netflix"),
             "stock", items.VIDEO, items.URI),
            (config.Tile(config.WEB, "YouTube Music", "https://music.youtube.com/", id="stock-ytmusic"),
             "stock", items.MUSIC, items.BROWSER_APP),
            (config.Tile(config.TV, "YouTube", "https://www.youtube.com/tv", id="stock-youtube"),
             "stock", items.VIDEO, items.BROWSER_APP),
            (config.Tile(config.PROGRAM, "Kodi", r"C:\Kodi\Kodi.exe"), "custom", items.APP, items.EXE),
        ]
        for tile, provider, category, method in cases:
            with self.subTest(tile.name):
                item = self.item(tile)
                self.assertEqual((item.provider, item.category, item.launch_method), (provider, category, method))

    def test_process_match(self):
        self.assertEqual(self.item(config.Tile(config.PROGRAM, "Kodi", r"C:\Kodi\Kodi.exe")).process_match, "kodi.exe")
        self.assertEqual(self.item(config.Tile(config.STEAM, "X", "570")).process_match, "570")
        self.assertEqual(self.item(config.Tile(config.STORE, "N", "4DF9E0F8.Netflix_mcm4njqhnhss8!App")).process_match,
                         "4DF9E0F8.Netflix")
        self.assertEqual(self.item(config.Tile(config.WEB, "T", "https://www.twitch.tv/x")).process_match, "www.twitch.tv")

    def test_player_state_applies(self):
        tile = config.Tile(config.PROGRAM, "Kodi", r"C:\Kodi\Kodi.exe", id="kodi")
        item = self.item(tile, ItemState(last_played=9, play_count=3, favorite=True, category=items.VIDEO))
        self.assertEqual((item.category, item.last_played, item.play_count, item.is_favorite),
                         (items.VIDEO, 9, 3, True))
        self.assertEqual(item.to_dict()["id"], "kodi")

    def test_netflix_needs_mouse_and_starts_in_mouse_mode(self):
        tile = config.Tile(config.STORE, "Netflix", "4DF9E0F8.Netflix_mcm4njqhnhss8!Netflix.App", id="stock-netflix")
        self.assertEqual(self.item(tile).controller_support, items.MOUSE_FALLBACK)

    def test_steam_discover_and_artwork(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = providers.default_registry(lambda: root)
            steam = registry.get("steam")
            with mock.patch.object(steam_library, "installed_games", return_value=[("570", "Dota 2")]):
                found = steam.discover()
            self.assertEqual([(t.target, t.name, t.id) for t in found], [("570", "Dota 2", "steam-570")])
            cache = root / "appcache" / "librarycache"
            cache.mkdir(parents=True)
            (cache / "570_library_600x900.jpg").write_bytes(b"x")
            art = registry.item(config.Tile(config.STEAM, "Dota 2", "570"), with_artwork=True).artwork
            self.assertEqual(Path(art["poster"]).name, "570_library_600x900.jpg")

    def test_custom_provider_is_always_last(self):
        registry = providers.Registry([providers.StockProvider()])
        self.assertIsInstance(registry.providers[-1], providers.CustomProvider)


class ApiRegistryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_page_items_carry_registry_fields(self):
        apps = {i["id"]: i for i in self.api.state()["items"]["apps"]}
        self.assertEqual(apps["stock-netflix"]["category"], items.VIDEO)
        self.assertEqual(apps["stock-netflix"]["controllerSupport"], items.MOUSE_FALLBACK)
        self.assertEqual(apps["stock-ytmusic"]["launchMethod"], items.BROWSER_APP)
        self.assertFalse(apps["stock-ytmusic"]["favorite"])

    def test_pad_mode_defaults_and_overrides(self):
        tiles = {t.id: t for t in self.api.tiles}
        self.assertEqual(self.api._pad_mode(tiles["stock-netflix"]), padmodes.MOUSE)
        self.assertEqual(self.api._pad_mode(tiles["stock-youtube"]), padmodes.KEYS)
        self.assertEqual(self.api._pad_mode(tiles["bigpicture"]), padmodes.OFF)
        self.api.item_state.set_pad_mode("stock-netflix", padmodes.OFF)
        self.assertEqual(self.api._pad_mode(tiles["stock-netflix"]), padmodes.OFF)

    def test_launch_counts_plays(self):
        tile = next(t for t in self.api.tiles if t.id == "stock-ytmusic")
        self.api._mark_recent(tile)
        self.api._mark_recent(tile)
        self.assertEqual(self.api.item_state.get(tile.id).play_count, 2)
        self.assertIn(tile.id, self.api.settings["recent"])   # legacy mirror kept current

    def test_library_lists_every_tile(self):
        lib = self.api.library()
        self.assertEqual([i.id for i in lib], [t.id for t in self.api.tiles])


class ItemOptionsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.api._run_js = lambda script: None

    def tearDown(self):
        self._tmp.cleanup()

    def card(self, item_id, section="apps"):
        return next(i for i in self.api.state()["items"][section] if i["id"] == item_id)

    def test_favourite_toggles_and_persists(self):
        r = self.api.item_action("stock-plex", "favorite")
        self.assertTrue(r["ok"])
        self.assertIn("added to favourites", r["message"])
        self.assertTrue(self.card("stock-plex")["favorite"])
        self.assertTrue(config.load_items(self.path).get("stock-plex").favorite)
        self.api.item_action("stock-plex", "favorite")
        self.assertFalse(self.card("stock-plex")["favorite"])

    def test_shelf_cycles_and_returns_to_automatic(self):
        seen = [self.card("stock-plex")["category"]]
        for _ in range(4):
            self.api.item_action("stock-plex", "category")
            current = self.api.registry.item(self.api._tile("stock-plex"), self.api.item_state.get("stock-plex"))
            seen.append(self.card("stock-plex", "games" if current.category == items.GAME else "apps")["category"])
        self.assertEqual(seen, ["video", "music", "app", "game", "video"])
        self.assertEqual(self.api.item_state.get("stock-plex").category, "")   # automatic again

    def test_manual_program_category_moves_tabs_and_survives_restart(self):
        api = self.api
        target = r"C:\Games\Example\Example.exe"
        self.assertTrue(api.add_tile("program", target, "Example Game", "--fullscreen")["ok"])
        tile = next(t for t in api.tiles if t.name == "Example Game")
        self.assertEqual(self.card(tile.id)["category"], items.APP)
        api.item_state.set_favorite(tile.id, True)
        api.item_state.mark_played(tile.id, 1700000000)
        self.assertTrue(api.item_action(tile.id, "category")["ok"])  # App -> Game
        game = self.card(tile.id, "games")
        self.assertEqual(game["category"], items.GAME)
        self.assertEqual(game["subtitle"], "Game shortcut")
        self.assertTrue(game["favorite"])
        self.assertNotIn(tile.id, [i["id"] for i in api.state()["items"]["apps"]])
        remote = next(i for i in api.remote_library()["items"] if i["id"] == tile.id)
        self.assertEqual(remote["section"], "games")
        self.assertIn(f"recent:{tile.id}", [i["id"] for s in api.expand_shelves(api.state()) if s["id"] == "jump" for i in s["items"]])
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded._tile(tile.id).target, target)
        self.assertEqual(reloaded._tile(tile.id).args, "--fullscreen")
        self.assertEqual(reloaded.item_state.get(tile.id).last_played, 1700000000)
        self.assertIn(tile.id, [i["id"] for i in reloaded.state()["items"]["games"]])
        for _ in range(3):
            reloaded.item_action(tile.id, "category")  # Game -> Video -> Music -> App
        self.assertIn(tile.id, [i["id"] for i in reloaded.state()["items"]["apps"]])
        self.assertNotIn(tile.id, [i["id"] for i in reloaded.state()["items"]["games"]])
        self.assertTrue(reloaded.item_state.get(tile.id).favorite)

    def test_reordering_uses_effective_category(self):
        api = self.api
        a = config.Tile(config.STEAM, "A", "123")
        b = config.Tile(config.PROGRAM, "B", r"C:\B.exe")
        c = config.Tile(config.PROGRAM, "C", r"C:\C.exe")
        api.tiles.extend([a, c, b])
        api.item_state.set_category(b.id, items.GAME)
        self.assertTrue(api.move(b.id, -1)["ok"])
        self.assertEqual([t.id for t in api.tiles[-3:]], [b.id, c.id, a.id])

    def test_rename_is_display_only_persistent_and_shared_with_recent(self):
        api = self.api
        self.assertTrue(api.add_tile("program", r"C:\Games\Example.exe", "Original", "--fullscreen")["ok"])
        tile = next(t for t in api.tiles if t.name == "Original")
        api.item_state.set_favorite(tile.id, True)
        api.item_state.mark_played(tile.id, 1700000000)
        api.item_action(tile.id, "category")
        self.assertTrue(api.rename_item("recent:" + tile.id, "  My Game  ")["ok"])
        self.assertEqual(self.card(tile.id, "games")["name"], "My Game")
        self.assertEqual(self.card("recent:" + tile.id, "recent")["name"], "My Game")
        self.assertEqual(tile.name, "Original")
        self.assertTrue(self.card(tile.id, "games")["favorite"])
        for bad in ("", "  ", "x" * 121, "line\nbreak", None):
            self.assertFalse(api.rename_item(tile.id, bad)["ok"])
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded._tile(tile.id).args, "--fullscreen")
        self.assertEqual(reloaded._tile(tile.id).target, tile.target)
        self.assertEqual(reloaded.item_state.get(tile.id).custom_name, "My Game")
        self.assertEqual(reloaded.item_state.get(tile.id).last_played, 1700000000)
        self.assertTrue(reloaded.rename_item(tile.id, "Original")["ok"])
        self.assertEqual(reloaded.item_state.get(tile.id).custom_name, "")

    def test_stock_rename_retains_original_identity(self):
        from gamenow.services.facades import PageApi
        self.assertTrue(PageApi(self.api).rename_item("stock-plex", "Movies")["ok"])
        self.assertEqual(self.card("stock-plex")["name"], "Movies")
        self.assertEqual(self.card("stock-plex")["originalName"], "Plex")
        self.assertEqual(self.api._tile("stock-plex").name, "Plex")
        self.assertTrue(config.load_items(self.path).get("stock-plex").chosen)

    def test_controller_mode_cycles_from_the_items_default(self):
        self.assertEqual(self.card("stock-netflix")["padMode"], padmodes.MOUSE)
        self.api.item_action("stock-netflix", "padmode")
        self.assertEqual(self.card("stock-netflix")["padMode"], padmodes.KEYS)

    def test_recent_shortcut_shares_the_tiles_state(self):
        self.api.item_state.mark_played("stock-plex", 1_700_000_000)
        self.api.item_action("recent:stock-plex", "favorite")
        self.assertTrue(self.card("stock-plex")["favorite"])
        self.assertTrue(self.card("recent:stock-plex", "recent")["favorite"])

    def test_unknown_item_or_option(self):
        self.assertFalse(self.api.item_action("nope", "favorite")["ok"])
        self.assertFalse(self.api.item_action("stock-plex", "explode")["ok"])

    def test_page_bridge_forwards(self):
        from gamenow.web_app import PageApi
        self.assertTrue(PageApi(self.api).item_action("stock-plex", "favorite")["ok"])


class HomeStateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.api._run_js = lambda script: None

    def tearDown(self):
        self._tmp.cleanup()

    def shelves(self):
        return {s["id"]: [i["id"] for i in s["items"]] for s in self.api.expand_shelves(self.api.state())}

    def test_home_is_first_and_built_from_the_library(self):
        state = self.api.state()
        self.assertEqual(state["sections"][0], {"id": "home", "title": "Home"})
        self.assertNotIn("recent", [s["id"] for s in state["sections"]])
        shelves = self.shelves()
        self.assertNotIn("jump", shelves)                     # nothing played yet
        self.assertIn("bigpicture", shelves["game"])
        self.assertEqual(sorted(shelves["video"]), ["stock-netflix", "stock-plex", "stock-youtube"])
        self.assertEqual(shelves["music"], ["stock-ytmusic"])

    def test_play_history_orders_shelves_and_fills_jump_back_in(self):
        self.api.add_tile("steam", "1245620", "Elden Ring")
        elden = next(t for t in self.api.tiles if t.target == "1245620")
        self.api._steam_played = {"1245620": 1_900_000_000}     # Steam's own history counts
        self.api.item_state.mark_played("stock-ytmusic", 1_800_000_000)
        self.api.item_state.mark_played("stock-youtube", 1_700_000_000)
        shelves = self.shelves()
        # Jump Back In leads; Your Games, which only repeated it, is left out (All Games instead).
        self.assertEqual(list(shelves)[:3], ["jump", "music", "video"])
        self.assertNotIn("game", shelves)
        self.assertEqual(shelves["video"][0], "stock-youtube")
        self.assertEqual(shelves["jump"][:2], [f"recent:{elden.id}", "recent:stock-ytmusic"])
        self.assertEqual(shelves["jump"][-2:], ["action:pick", "nav:games"])

    def test_lead_row_ends_with_all_games_before_anything_is_played(self):
        state = self.api.state()
        shelves = self.api.expand_shelves(state)
        lead = shelves[0]
        self.assertEqual(lead["id"], "game")                   # no history: Your Games leads
        self.assertEqual(lead["items"][-1]["id"], "nav:games")
        self.assertEqual(lead["items"][-1]["name"], "All Games")
        games = len(state["items"]["games"])
        self.assertEqual("action:pick" in [i["id"] for i in lead["items"]], games >= 2)
        self.assertEqual(sum(i["id"] == "nav:games" for s in shelves for i in s["items"]), 1)
        # The Home-only card is never a library item, so the page can't send it to Python as one.
        self.assertNotIn("nav:games", [i["id"] for items in state["items"].values() for i in items])

    def test_emulator_only_library_gets_a_browse_games_row(self):
        # Nothing played and every game sits on a per-system shelf: no Your Games to lead with.
        cards = [({"id": "ra-snes-1", "kind": "tile", "name": "Comet", "category": "game", "system": "SNES"}, 0)]
        shelves = sections.home_shelves([], cards)
        self.assertIsNone(sections.lead_shelf(shelves))
        with mock.patch("gamenow.sections.home_shelves", return_value=shelves):
            got = self.api._home_shelves()
        self.assertEqual(got[0]["id"], "browse")
        self.assertEqual(got[0]["title"], "Browse Games")
        self.assertEqual(got[0]["items"][-1]["id"], "nav:games")

    def test_favourite_and_shelf_choice_show_on_home(self):
        self.api.item_action("stock-plex", "favorite")
        self.api.item_action("stock-plex", "category")          # Movies & TV -> Music
        shelves = self.shelves()
        self.assertEqual(shelves["favorites"], ["stock-plex"])
        self.assertIn("stock-plex", shelves["music"])
        self.assertNotIn("stock-plex", shelves["video"])
        self.assertTrue(all(i["fixed"] for s in self.api.expand_shelves(self.api.state()) for i in s["items"]))

    def test_home_items_launch_like_their_tiles(self):
        from gamenow import launcher
        from unittest import mock
        with mock.patch.object(launcher, "launch", return_value=(lambda: True, 20.0)), \
                mock.patch.object(launcher, "edge_path", return_value="msedge.exe"), \
                mock.patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api.activate("stock-youtube")["splash"], "YouTube")
