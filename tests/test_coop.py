import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from gamenow import config, items, sections, steamstore
from gamenow.web_app import Api


def answer(appid, *category_ids, success=True):
    data = {"categories": [{"id": c, "description": "x"} for c in category_ids]} if category_ids else []
    return {str(appid): {"success": success, "data": data}}


class StoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cache = steamstore.StoreCache(Path(self._tmp.name) / "steam_store.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_parse(self):
        self.assertTrue(steamstore.parse("10", answer(10, 2, 39)))      # split screen co-op
        self.assertTrue(steamstore.parse("10", answer(10, 37)))         # split screen PvP
        self.assertFalse(steamstore.parse("10", answer(10, 1, 9, 38)))  # online only
        self.assertFalse(steamstore.parse("10", answer(10)))            # no categories at all
        self.assertIsNone(steamstore.parse("10", answer(10, success=False)))
        self.assertIsNone(steamstore.parse("10", "junk"))

    def test_check_caches_and_spaces_requests(self):
        calls, pauses = [], []
        get = lambda appid: calls.append(appid) or answer(appid, 39 if appid == "1" else 1)
        changed = steamstore.check(self.cache, ["1", "2"], get=get, sleep=pauses.append)
        self.assertEqual((changed, calls, len(pauses)), (1, ["1", "2"], 1))
        self.assertTrue(self.cache.coop("1"))
        self.assertFalse(self.cache.coop("2"))
        again = steamstore.StoreCache(self.cache.path)
        steamstore.check(again, ["1", "2"], get=get, sleep=pauses.append)
        self.assertEqual(calls, ["1", "2"])   # nothing due: no new requests

    def test_recheck_after_90_days_and_failures_after_a_day(self):
        self.cache.record("1", True, now=1000)
        self.assertFalse(self.cache.due("1", now=1000 + 89 * 86400))
        self.assertTrue(self.cache.due("1", now=1000 + 91 * 86400))
        self.cache.record("1", None, failed=True, now=5000)
        self.assertTrue(self.cache.coop("1"))   # last good answer kept
        self.assertFalse(self.cache.due("1", now=5000 + 3600))
        self.assertTrue(self.cache.due("1", now=5000 + 86400))

    def test_stops_when_asked_too_often(self):
        def get(appid):
            raise urllib.error.HTTPError("u", 429, "Too Many Requests", None, None)
        calls = []
        steamstore.check(self.cache, ["1", "2", "3"], get=lambda a: calls.append(a) or get(a), sleep=lambda s: None)
        self.assertEqual(calls, ["1"])

    def test_network_errors_are_not_fatal(self):
        def get(appid):
            if appid == "1":
                raise urllib.error.URLError("offline")
            return answer(appid, 39)
        steamstore.check(self.cache, ["1", "2"], get=get, sleep=lambda s: None)
        self.assertIsNone(self.cache.coop("1"))
        self.assertTrue(self.cache.coop("2"))


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.api.add_tile("steam", "100", "Split Racer")
        self.api.add_tile("steam", "200", "Solo Quest")
        self.api.add_tile("program", r"C:\party.exe", "Party Box")
        self.api.store_cache.record("100", True)
        self.api.store_cache.record("200", False)
        self.ids = {t.name: t.id for t in self.api.tiles}

    def tearDown(self):
        self._tmp.cleanup()

    def item(self, name):
        state = self.api.state()
        for section in ("games", "apps"):
            for it in state["items"][section]:
                if it["name"] == name:
                    return it
        raise KeyError(name)

    def test_store_and_manual_choice(self):
        self.assertTrue(self.item("Split Racer")["coop"])
        self.assertFalse(self.item("Solo Quest")["coop"])
        self.assertFalse(self.item("Party Box")["coop"])
        self.api.item_action(self.ids["Party Box"], "coop")      # auto -> yes
        self.assertEqual((self.item("Party Box")["coop"], self.item("Party Box")["coopChoice"]), (True, "on"))
        self.api.item_action(self.ids["Split Racer"], "coop")    # auto -> yes
        self.api.item_action(self.ids["Split Racer"], "coop")    # yes -> no
        self.assertFalse(self.item("Split Racer")["coop"])
        self.api.item_action(self.ids["Split Racer"], "coop")    # no -> auto (store says yes)
        self.assertTrue(self.item("Split Racer")["coop"])
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded.item_state.get(self.ids["Party Box"]).coop, "on")

    def test_shelf_only_with_two_controllers(self):
        with mock.patch.object(self.api, "_pad_count", return_value=1):
            self.assertNotIn(sections.COUCH_COOP, [s["id"] for s in self.api.expand_shelves(self.api.state())])
        with mock.patch.object(self.api, "_pad_count", return_value=2):
            shelves = self.api.expand_shelves(self.api.state())
        # Couch Co-op comes right under the lead row.
        self.assertEqual(shelves[0]["id"], sections.GAME_SHELF)
        self.assertEqual(shelves[1]["id"], sections.COUCH_COOP)
        self.assertEqual([i["name"] for i in shelves[1]["items"] if i["kind"] == "tile"], ["Split Racer"])

    def test_check_runs_for_steam_games(self):
        with mock.patch.object(steamstore, "check", return_value=1) as check, \
                mock.patch.object(self.api, "_run_js") as js:
            self.api._check_coop()
        self.assertEqual(sorted(check.call_args[0][1]), ["100", "200"])
        js.assert_called_once()

    def test_bad_stored_choice_ignored(self):
        self.assertEqual(items.ItemState.from_dict({"coop": "maybe"}).coop, "")


if __name__ == "__main__":
    unittest.main()
