import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from gamenow import config, items, launcher, stats, steam_library
from gamenow.web_app import Api

# A fixed "now": Wednesday 9 December 2026, 20:00 local time.
NOW = datetime(2026, 12, 9, 20, 0).timestamp()
DAY = 86400


def session(days_ago, item_id, minutes, hour=19):
    start = (datetime(2026, 12, 9, hour, 0) - timedelta(days=days_ago)).timestamp()
    return {"start": int(start), "id": item_id, "seconds": minutes * 60}


class LogTests(unittest.TestCase):
    def test_add_session_skips_short_and_prunes_old(self):
        log = [session(120, "old", 60), session(10, "kept", 60)]
        self.assertFalse(stats.add_session(log, "x", 10, end=NOW))
        self.assertTrue(stats.add_session(log, "x", 3600, end=NOW))
        self.assertEqual([s["id"] for s in log], ["kept", "x"])
        self.assertEqual(log[-1]["start"], int(NOW - 3600))

    def test_clean_log_drops_bad_entries(self):
        raw = [session(1, "a", 30), {"start": "x", "id": "b", "seconds": 5}, {"start": 1, "id": 3, "seconds": 5},
               {"start": 5, "id": "c", "seconds": True}, "junk"]
        self.assertEqual([s["id"] for s in stats.clean_log(raw)], ["a"])
        self.assertEqual(stats.clean_log(None), [])

    def test_duration(self):
        self.assertEqual(stats.duration(20), "under a minute")
        self.assertEqual(stats.duration(45 * 60), "45 min")
        self.assertEqual(stats.duration(3 * 3600), "3 h")
        self.assertEqual(stats.duration(3 * 3600 + 12 * 60 + 5), "3 h 12 min")


class SummaryTests(unittest.TestCase):
    NAMES = {"g1": {"name": "Neon Drift"}, "g2": {"name": "Iron Hollow"}, "g3": {"name": "Sky Harbor"}}

    def test_week_days_streak_top_longest(self):
        log = [session(10, "g1", 60), session(8, "g2", 120),           # last week: 3 h
               session(2, "g1", 90), session(1, "g2", 190), session(0, "g1", 30), session(0, "g3", 15),
               session(0, "removed", 600)]
        totals = {"g1": 50 * 3600, "g2": 10 * 3600, "g3": 30, "removed": 99 * 3600}
        s = stats.summarize(log, totals, self.NAMES, now=NOW)
        self.assertEqual(s["week"]["seconds"], (90 + 190 + 30 + 15 + 600) * 60)
        self.assertEqual(s["week"]["previous"], 180 * 60)
        self.assertEqual(s["week"]["sessions"], 5)
        self.assertEqual([d["label"] for d in s["days"]], ["Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Today"])
        self.assertEqual(s["days"][-1]["seconds"], (30 + 15 + 600) * 60)
        self.assertEqual(s["days"][-2]["text"], "3 h 10 min")
        self.assertEqual(s["days"][0]["text"], "")
        self.assertEqual(s["streak"], 3)
        self.assertEqual([t["name"] for t in s["top"]], ["Neon Drift", "Iron Hollow"])   # removed and <1 min left out
        self.assertEqual(s["longest"]["name"], "Iron Hollow")

    def test_streak_counts_until_yesterday_when_today_is_empty(self):
        log = [session(1, "g1", 30), session(2, "g1", 30), session(4, "g1", 30)]
        self.assertEqual(stats.summarize(log, {}, self.NAMES, now=NOW)["streak"], 2)

    def test_empty(self):
        s = stats.summarize([], {}, {}, now=NOW)
        self.assertEqual((s["week"]["seconds"], s["streak"], s["top"], s["longest"]), (0, 0, [], None))


class WatchTests(unittest.TestCase):
    def test_played_counts_first_to_last_seen(self):
        clock = [0.0]
        running = [False]
        w = launcher.RunWatch(lambda: running[0], 30, clock=lambda: clock[0], grace=5)
        w.poll()
        clock[0], running[0] = 12, True
        w.poll()
        clock[0] = 612
        w.poll()
        clock[0], running[0] = 615, False
        w.poll()
        self.assertEqual(w.played, 600)
        self.assertEqual(launcher.RunWatch(lambda: False, 5).played, 0)


class StorageTests(unittest.TestCase):
    def test_play_seconds_round_trip(self):
        store = items.ItemStore()
        store.add_play_time("g1", 125.7)
        store.add_play_time("g1", 60)
        again = items.ItemStore.from_json(json.loads(json.dumps(store.to_json())))
        self.assertEqual(again.get("g1").play_seconds, 185)
        self.assertEqual(items.ItemState.from_dict({"play_seconds": -4}).play_seconds, 0)

    def test_steam_playtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "userdata" / "111" / "config"
            cfg.mkdir(parents=True)
            (cfg / "localconfig.vdf").write_text('''"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "apps" {
                "1001" { "LastPlayed" "1600000000" "Playtime" "754" }
                "1002" { "Playtime" "0" } } } } } }''', encoding="utf-8")
            self.assertEqual(steam_library.playtime(Path(tmp)), {"1001": 754})


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.api.add_tile("steam", "1001", "Neon Drift")
        self.tile = next(t for t in self.api.tiles if t.target == "1001")

    def tearDown(self):
        self._tmp.cleanup()

    def test_restore_records_the_session_and_it_persists(self):
        watch = launcher.RunWatch(lambda: True, 30)
        watch._first_seen, watch._last_seen = 100.0, 100.0 + 45 * 60
        self.api.watch, self.api.active_tile, self.api.hidden = watch, self.tile, True
        self.api._restore()
        reloaded = Api(config_path=self.path, start_threads=False)
        self.assertEqual(reloaded.item_state.get(self.tile.id).play_seconds, 45 * 60)
        self.assertEqual([s["id"] for s in reloaded.playlog], [self.tile.id])
        self.assertEqual(reloaded._stats()["week"]["seconds"], 45 * 60)

    def test_steam_playtime_wins_when_larger(self):
        self.api.item_state.add_play_time(self.tile.id, 600)
        self.api._steam_minutes = {"1001": 754}
        self.assertEqual(self.api._total_seconds(self.tile), 754 * 60)
        top = self.api._stats()["top"]
        self.assertEqual((top[0]["name"], top[0]["text"]), ("Neon Drift", "12 h 34 min"))
        item = next(i for i in self.api.state()["items"]["games"] if i["id"] == self.tile.id)
        self.assertEqual(item["playSeconds"], 754 * 60)

    def test_website_time_counts(self):
        self.api.add_tile("web", "https://example.com", "Example")
        web = next(t for t in self.api.tiles if t.kind == config.WEB and t.name == "Example")
        self.api.web_mode = True
        self.api._web_started = (web.id, time.monotonic() - 120)
        self.api._close_web()
        self.assertEqual(self.api.item_state.get(web.id).play_seconds, 120)

    def test_stats_card_and_dialog(self):
        r = self.api.activate("action:stats")
        self.assertEqual(r["open"], "stats")
        self.assertIn("days", r["stats"])
        card = next(i for i in self.api.state()["items"]["utilities"] if i["id"] == "action:stats")
        self.assertEqual(card["subtitle"], "Nothing yet this week")

    def test_older_config_without_playlog_loads(self):
        data = json.loads(self.path.read_text())
        data.pop("playlog", None)
        self.path.write_text(json.dumps(data))
        self.assertEqual(Api(config_path=self.path, start_threads=False).playlog, [])


if __name__ == "__main__":
    unittest.main()


class PickFieldsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_fields_and_home_card(self):
        self.api.add_tile("steam", "1001", "Neon Drift")
        self.api.add_tile("steam", "1002", "Iron Hollow")
        tile = next(t for t in self.api.tiles if t.target == "1001")
        self.api._steam_played = {"1001": 1_700_000_000}
        stats.add_session(self.api.playlog, tile.id, 600)
        stats.add_session(self.api.playlog, tile.id, 1200)
        item = next(i for i in self.api.state()["items"]["games"] if i["id"] == tile.id)
        self.assertEqual((item["lastPlayed"], item["avgSession"]), (1_700_000_000, 900))
        first = self.api.expand_shelves(self.api.state())[0]
        self.assertEqual([i["id"] for i in first["items"][-2:]], ["action:pick", "nav:games"])
        self.assertEqual(self.api.activate("action:pick")["open"], "pick")
