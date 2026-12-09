import json
import os
import threading
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

from gamenow import plex, sections
from gamenow.web_app import Api

EPISODE = {"ratingKey": "101", "type": "episode", "title": "The Long Tide", "grandparentTitle": "Harbor Lights",
           "parentIndex": 2, "index": 5, "duration": 3_000_000, "viewOffset": 1_140_000,
           "grandparentThumb": "/library/metadata/50/thumb/1", "thumb": "/library/metadata/101/thumb/1",
           "art": "/library/metadata/50/art/1"}
MOVIE = {"ratingKey": "102", "type": "movie", "title": "The Glass Orchard", "year": 2021,
         "duration": 6_000_000, "viewOffset": 1_680_000, "thumb": "/library/metadata/102/thumb/9"}
NEXT_UP = {"ratingKey": "103", "type": "episode", "title": "Crossing", "grandparentTitle": "Northbound",
           "parentIndex": 1, "index": 2, "duration": 2_400_000}

WATCHLIST = [
    {"ratingKey": "5d77aaa", "guid": "plex://show/local", "type": "show", "title": "Lighthouse Keepers", "year": 2024,
     "thumb": "https://metadata-static.plex.tv/a/poster.jpg", "art": "https://metadata-static.plex.tv/a/art.jpg"},
    {"ratingKey": "5d77bbb", "guid": "plex://movie/elsewhere", "type": "movie", "title": "The Quiet Orbit", "year": 2025,
     "thumb": "https://metadata-static.plex.tv/b/poster.jpg"},
]

RESOURCES = [
    {"name": "Friend's server", "provides": "server", "owned": False, "clientIdentifier": "friend",
     "accessToken": "shared", "connections": [{"uri": "https://friend.example:32400", "local": False}]},
    {"name": "Phone", "provides": "client,player", "connections": [{"uri": "http://10.0.0.9:32500"}]},
    {"name": "Living Room", "provides": "server", "owned": True, "clientIdentifier": "abc123",
     "accessToken": "server-token", "connections": [
         {"uri": "https://relay.plex.direct:8443", "relay": True, "local": False},
         {"uri": "https://1-2-3-4.abc.plex.direct:32400", "local": False},
         {"uri": "http://192.168.1.5:32400/", "local": True}]},
]


class FakeHttp:
    """plex.tv and a server, answering like the real ones."""

    def __init__(self, token_after=1, down=(), cw=(EPISODE, MOVIE, NEXT_UP), cw_path="/hubs/continueWatching/items"):
        self.calls = []
        self.checks = 0
        self.token_after = token_after
        self.down = set(down)
        self.cw = list(cw)
        self.cw_path = cw_path
        self.watchlist_down = False
        self.discover_down = False
        self.recent = []
        self.recent_down = False

    def __call__(self, method, url, hdrs, timeout=10):
        self.calls.append((method, url, dict(hdrs)))
        assert hdrs["X-Plex-Client-Identifier"]
        if url.startswith("https://plex.tv/api/v2/pins") and method == "POST":
            return {"id": 777, "code": "K7QD"}
        if url == "https://plex.tv/api/v2/pins/777":
            self.checks += 1
            return {"id": 777, "authToken": "user-token" if self.checks >= self.token_after else None}
        if url.startswith("https://plex.tv/api/v2/resources"):
            assert hdrs["X-Plex-Token"] == "user-token"
            return RESOURCES
        base = url.split("/", 3)
        origin = "/".join(base[:3])
        if origin in self.down:
            raise urllib.error.URLError("unreachable")
        path = "/" + base[3] if len(base) > 3 else "/"
        if path == "/identity":
            return {"MediaContainer": {"machineIdentifier": "abc123"}}
        if url.startswith(("https://discover.provider.plex.tv", "https://metadata.provider.plex.tv")):
            assert hdrs["X-Plex-Token"] == "user-token"   # the account's token, not the server's
            if "discover" in url and self.discover_down:
                raise urllib.error.URLError("down")
            if self.watchlist_down:
                raise urllib.error.URLError("down")
            return {"MediaContainer": {"Metadata": WATCHLIST}}
        if path.startswith("/library/all?guid="):
            guid = urllib.parse.unquote(path.split("=", 1)[1])
            return {"MediaContainer": {"Metadata": [{"ratingKey": "901"}] if guid == "plex://show/local" else []}}
        if path.startswith("/library/recentlyAdded"):
            assert hdrs["X-Plex-Token"] == "server-token"
            if self.recent_down:
                raise urllib.error.URLError("down")
            return {"MediaContainer": {"Metadata": self.recent}}
        if path == self.cw_path:
            assert hdrs["X-Plex-Token"] == "server-token"
            return {"MediaContainer": {"Metadata": self.cw}}
        return {"MediaContainer": {}}


class ModuleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Path(self._tmp.name) / "plex.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_client_id_is_made_once_and_survives_unlink(self):
        cid = plex.client_id(self.store)
        self.assertEqual(plex.client_id(self.store), cid)
        plex.save({"client_id": cid, "token": "t"}, self.store)
        self.assertTrue(plex.linked(self.store))
        plex.unlink(self.store)
        self.assertFalse(plex.linked(self.store))
        self.assertEqual(plex.client_id(self.store), cid)

    def test_pin_flow(self):
        http = FakeHttp(token_after=2)
        self.assertEqual(plex.start_link("c", http), {"id": 777, "code": "K7QD"})
        self.assertIsNone(plex.check_link("c", 777, http))
        self.assertEqual(plex.check_link("c", 777, http), "user-token")
        with self.assertRaises(ValueError):
            plex.start_link("c", lambda *a, **k: {})

    def test_servers_owned_first_best_connection_first(self):
        found = plex.servers("c", "user-token", FakeHttp())
        self.assertEqual([s["name"] for s in found], ["Living Room", "Friend's server"])
        self.assertEqual(found[0]["connections"], ["http://192.168.1.5:32400", "https://1-2-3-4.abc.plex.direct:32400",
                                                   "https://relay.plex.direct:8443"])
        self.assertEqual(found[0]["token"], "server-token")

    def test_reachable_skips_dead_connections(self):
        server = plex.servers("c", "user-token", FakeHttp())[0]
        http = FakeHttp(down={"http://192.168.1.5:32400"})
        self.assertEqual(plex.reachable(server, "c", http), "https://1-2-3-4.abc.plex.direct:32400")
        http = FakeHttp(down=set(server["connections"]))
        self.assertIsNone(plex.reachable(server, "c", http))

    def test_continue_watching_falls_back_to_on_deck(self):
        http = FakeHttp(cw_path="/library/onDeck")
        items = plex.continue_watching("http://s:32400", "c", "server-token", http)
        self.assertEqual([m["ratingKey"] for m in items], ["101", "102", "103"])

    def test_cards(self):
        ep = plex.card(EPISODE)
        self.assertEqual((ep["name"], ep["subtitle"], ep["poster"]),
                         ("Harbor Lights", "S2 E5 · 31 min left", "/library/metadata/50/thumb/1"))
        self.assertEqual(ep["progress"], 0.38)
        movie = plex.card(MOVIE)
        self.assertEqual((movie["name"], movie["subtitle"]), ("The Glass Orchard", "2021 · 1 h 12 min left"))
        nxt = plex.card(NEXT_UP)
        self.assertEqual((nxt["subtitle"], nxt["progress"]), ("S1 E2 · Crossing", 0))

    def test_web_url_and_image_url(self):
        self.assertEqual(plex.web_url("abc123", "101"),
                         "https://app.plex.tv/desktop/#!/server/abc123/details?key=%2Flibrary%2Fmetadata%2F101")
        url = plex.image_url("http://s:32400", "tok", "/library/metadata/1/thumb/2", 360, 540)
        self.assertTrue(url.startswith("http://s:32400/photo/:/transcode?width=360&height=540"))
        self.assertIn("url=%2Flibrary%2Fmetadata%2F1%2Fthumb%2F2", url)

    def test_image_cache_and_prune(self):
        art = Path(self._tmp.name) / "art"
        fetches = []
        fetch = lambda url: fetches.append(url) or b"\xff\xd8jpeg"
        first = plex.cache_image("http://x/1", "a", art, fetch)
        self.assertEqual(plex.cache_image("http://x/1", "a", art, fetch), first)
        self.assertEqual(len(fetches), 1)
        old = plex.cache_image("http://x/2", "b", art, fetch)
        past = time.time() - 30 * 86400
        import os
        os.utime(old, (past, past))
        plex.prune_images({first}, art)
        self.assertTrue(first.exists())
        self.assertFalse(old.exists())


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.http = FakeHttp()
        self.fetch = lambda url: b"\xff\xd8jpeg"

    def tearDown(self):
        self._tmp.cleanup()

    def link(self):
        with mock.patch.object(plex, "start_link", return_value={"id": 777, "code": "K7QD"}), \
                mock.patch("threading.Thread"):
            r = self.api.activate("action:plex")
        self.assertEqual((r["open"], r["code"]), ("plexlink", "K7QD"))
        with mock.patch.object(self.api, "_plex_refresh"), mock.patch.object(self.api, "_plex_linked") as told:
            self.api._plex_wait_for_link(777, poll=0, check=lambda c, p: plex.check_link(c, p, self.http))
        told.assert_called_once()
        self.api._plex_refresh(self.http, self.fetch)

    def test_link_then_continue_watching_on_home(self):
        self.link()
        stored = plex.load(Path(self._tmp.name) / "plex.json")   # tokens are encrypted on disk (Windows)
        self.assertEqual((stored["token"], stored["server"]["name"], stored["server"]["uri"]),
                         ("user-token", "Living Room", "http://192.168.1.5:32400"))
        shelves = self.api.state()["shelves"]
        watching = next(s for s in shelves if s["id"] == sections.CONTINUE_WATCHING)
        self.assertEqual([i["name"] for i in watching["items"]], ["Harbor Lights", "The Glass Orchard", "Northbound"])
        first = watching["items"][0]
        self.assertTrue(first["icon"].startswith("file:"))
        self.assertNotIn("token", first["icon"])   # posters are cached locally
        self.assertEqual(first["kind"], "plex")
        card = next(i for i in self.api.state()["items"]["settings"] if i["id"] == "action:plex")
        self.assertEqual(card["subtitle"], "Linked · Living Room")

    def test_recently_added_shelf(self):
        season = {"ratingKey": "300", "type": "season", "title": "Season 3", "parentTitle": "Harbor Lights",
                  "thumb": "/library/metadata/300/thumb/1"}
        new_movie = {"ratingKey": "301", "type": "movie", "title": "Paper Moons", "year": 2026,
                     "thumb": "/library/metadata/301/thumb/1"}
        self.http.recent = [season, MOVIE, new_movie]          # MOVIE is already in Continue Watching
        self.link()
        shelves = self.api.expand_shelves(self.api.state())
        recent = next(s for s in shelves if s["id"] == sections.PLEX_RECENT)
        self.assertEqual([(i["name"], i["subtitle"]) for i in recent["items"]],
                         [("Harbor Lights", "Season 3"), ("Paper Moons", "2026")])
        with mock.patch.object(self.api, "_open_web", return_value={"refresh": False}) as open_web:
            self.api.activate("plexr:301")
        self.assertEqual(open_web.call_args[0][0].target, plex.web_url("abc123", "301"))
        # The server stops answering for that list: the last one stays.
        self.http.recent_down = True
        self.api._plex_refresh(self.http, self.fetch)
        self.assertEqual(len(self.api.plex_recent()), 2)
        with mock.patch.object(self.api, "_open_web", return_value={"refresh": False}) as open_web:
            self.api.activate("plexr:301")
        open_web.assert_called_once()

    def test_play_opens_web_player_signed_in(self):
        self.link()
        with mock.patch.object(self.api, "_open_web", return_value={"refresh": False}) as open_web:
            self.api.activate("plex:101")
        tile = open_web.call_args[0][0]
        self.assertEqual(tile.target, plex.web_url("abc123", "101"))
        script = self.api._plex_sign_in_script()
        self.assertIn("myPlexAccessToken", script)
        self.assertIn('"user-token"', script)
        self.assertIn("app.plex.tv", script)
        self.assertEqual(self.api.activate("plex:999")["refresh"], True)

    def test_server_moved_is_found_again(self):
        self.link()
        data = plex.load(Path(self._tmp.name) / "plex.json")
        data["server"]["uri"] = "http://192.168.1.99:32400"   # old address
        (Path(self._tmp.name) / "plex.json").write_text(json.dumps(data))
        http = FakeHttp(down={"http://192.168.1.99:32400"})
        self.api._plex_refresh(http, self.fetch)
        self.assertEqual(len(self.api.plex_shelf()), 3)

    def test_unreachable_keeps_last_list(self):
        self.link()
        everything_down = FakeHttp(down={"http://192.168.1.5:32400", "https://1-2-3-4.abc.plex.direct:32400",
                                         "https://relay.plex.direct:8443"})
        self.api._plex_refresh(everything_down, self.fetch)
        self.assertEqual(len(self.api.plex_shelf()), 3)

    def test_watchlist_shelf(self):
        fetched = []
        self.fetch = lambda url: fetched.append(url) or b"\xff\xd8jpeg"
        self.link()
        shelves = self.api.state()["shelves"]
        ids = [s["id"] for s in shelves]
        self.assertEqual(ids.index(sections.WATCHLIST), ids.index(sections.CONTINUE_WATCHING) + 1)
        watch = next(s for s in shelves if s["id"] == sections.WATCHLIST)["items"]
        self.assertEqual([(i["name"], i["subtitle"], i["local"]) for i in watch],
                         [("Lighthouse Keepers", "Series · 2024 · In your library", True),
                          ("The Quiet Orbit", "Film · 2025", False)])
        # plex.tv's own artwork is fetched as is, never with the token added.
        self.assertIn("https://metadata-static.plex.tv/a/poster.jpg", fetched)
        self.assertFalse(any("metadata-static" in u and "Token" in u for u in fetched))
        with mock.patch.object(self.api, "_open_web", return_value={"refresh": False}) as open_web:
            self.api.activate("plexw:5d77aaa")
            self.api.activate("plexw:5d77bbb")
        local, elsewhere = (c[0][0].target for c in open_web.call_args_list)
        self.assertEqual(local, plex.web_url("abc123", "901"))       # the server's own copy
        self.assertEqual(elsewhere, plex.discover_url("5d77bbb"))      # Plex's page for it

    def test_watchlist_falls_back_and_keeps_last_list(self):
        self.http.discover_down = True        # the older host still answers
        self.link()
        self.assertEqual(len(self.api.plex_watchlist()), 2)
        self.http.watchlist_down = True
        self.api._plex_refresh(self.http, self.fetch)
        self.assertEqual(len(self.api.plex_watchlist()), 2)
        with mock.patch.object(self.api, "_open_web", return_value={"refresh": False}) as open_web:
            self.api.activate("plexw:5d77bbb")
        open_web.assert_called_once()

    def test_unlink(self):
        self.link()
        self.assertEqual(self.api.activate("action:plex")["confirm"]["then"], "action:plex-unlink")
        self.api.activate("action:plex-unlink")
        self.assertEqual(self.api.plex_shelf(), [])
        self.assertNotIn(sections.CONTINUE_WATCHING, [s["id"] for s in self.api.state()["shelves"]])

    def test_code_expires(self):
        self.api._plex_pin = {"id": 1, "code": "X", "until": time.monotonic() - 1}
        with mock.patch.object(self.api, "_plex_linked") as told:
            self.api._plex_wait_for_link(1, poll=0, check=lambda c, p: None)
        self.assertFalse(told.call_args[0][0])

    def test_not_linked_nothing_on_network(self):
        http = mock.Mock()
        self.api._plex_refresh(http)
        http.assert_not_called()
        with mock.patch.object(plex, "start_link", side_effect=urllib.error.URLError("offline")):
            self.assertIn("plex.tv", self.api.activate("action:plex")["message"])


if __name__ == "__main__":
    unittest.main()


class RaceTests(unittest.TestCase):
    """CG-05, CG-06, CG-07 and the two related findings (two refreshes at once; unlink keeps
    posters)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.api._run_js = lambda s: None
        self.fetch = lambda url: b"\xff\xd8jpeg"

    def tearDown(self):
        self._tmp.cleanup()

    def test_cancel_during_the_check_wins(self):
        self.api._plex_pin = {"id": 777, "code": "K7QD", "until": time.monotonic() + 600}

        def check(client, pin):
            self.api.activate("action:plex-cancel")   # pressed while the request is out
            return "user-token"
        with mock.patch.object(self.api, "_plex_refresh") as refresh:
            self.api._plex_wait_for_link(777, poll=0, check=check)
        self.assertFalse(plex.linked(self.api._plex_store))
        refresh.assert_not_called()

    def test_unlink_during_a_refresh_is_never_undone(self):
        plex.save({"client_id": "c", "token": "user-token"}, self.api._plex_store)
        http = FakeHttp()
        real = http.__call__

        def racing(method, url, hdrs, timeout=10):
            if "resources" in url:
                self.api.activate("action:plex-unlink")
            return real(method, url, hdrs, timeout)
        self.api._plex_refresh(racing, self.fetch)
        self.assertFalse(plex.load(self.api._plex_store).get("token"))
        self.assertEqual((self.api.plex_shelf(), self.api.plex_watchlist()), ([], []))

    def test_relink_during_a_refresh_publishes_only_the_new_account(self):
        plex.save({"client_id": "c", "token": "user-token", "server": {"name": "Old", "machine": "abc123",
                   "token": "server-token", "uri": "http://192.168.1.5:32400"}}, self.api._plex_store)
        http = FakeHttp()
        real = http.__call__

        def racing(method, url, hdrs, timeout=10):
            if "continueWatching" in url:
                with self.api._plex_lock:   # another account linked meanwhile
                    self.api._plex_gen += 1
            return real(method, url, hdrs, timeout)
        self.api._plex_refresh(racing, self.fetch)
        self.assertEqual(self.api.plex_shelf(), [])

    def test_one_refresh_at_a_time(self):
        plex.save({"client_id": "c", "token": "user-token"}, self.api._plex_store)
        inside, peak = [0], [0]
        lock = threading.Lock()
        http = FakeHttp()
        real = http.__call__

        def counting(method, url, hdrs, timeout=10):
            return real(method, url, hdrs, timeout)

        original = self.api._plex_refresh_once

        def tracked(h, f):
            with lock:
                inside[0] += 1
                peak[0] = max(peak[0], inside[0])
            time.sleep(0.05)
            try:
                return original(h, f)
            finally:
                with lock:
                    inside[0] -= 1
        with mock.patch.object(self.api, "_plex_refresh_once", side_effect=tracked):
            threads = [threading.Thread(target=self.api._plex_refresh, args=(counting, self.fetch)) for _ in range(3)]
            [t.start() for t in threads]
            [t.join() for t in threads]
        self.assertEqual(peak[0], 1)

    def test_offline_watchlist_keeps_its_artwork(self):
        plex.save({"client_id": "c", "token": "user-token"}, self.api._plex_store)
        http = FakeHttp()
        self.api._plex_refresh(http, self.fetch)
        old = time.time() - 8 * 86400
        for p in self.api._plex_art.glob("*.jpg"):
            os.utime(p, (old, old))
        http.watchlist_down = True
        self.api._plex_refresh(http, self.fetch)
        for card in self.api.plex_watchlist():
            self.assertTrue(all(p.exists() for p in self.api._plex_art_paths[card["id"]]), card["name"])

    def test_reused_artwork_counts_as_recent(self):
        art = Path(self._tmp.name) / "art"
        path = plex.cache_image("https://x.plex.tv/a.jpg", "a", art, self.fetch)
        old = time.time() - 30 * 86400
        os.utime(path, (old, old))
        plex.cache_image("https://x.plex.tv/a.jpg", "a", art, self.fetch)
        plex.prune_images(set(), art)
        self.assertTrue(path.exists())

    def test_unlink_removes_the_accounts_posters(self):
        plex.save({"client_id": "c", "token": "user-token"}, self.api._plex_store)
        self.api._plex_refresh(FakeHttp(), self.fetch)
        self.assertTrue(list(self.api._plex_art.glob("*.jpg")))
        self.api.activate("action:plex-unlink")
        self.assertEqual(list(self.api._plex_art.glob("*.jpg")), [])

    def test_watchlist_artwork_only_from_plex_hosts(self):
        self.assertTrue(plex.is_plex_image_host("https://metadata-static.plex.tv/a/p.jpg"))
        for bad in ("http://metadata-static.plex.tv/a.jpg", "https://plex.tv.evil.example/a.jpg",
                    "https://192.168.1.1/admin", "file:///C:/x.jpg"):
            self.assertFalse(plex.is_plex_image_host(bad), bad)
        server = {"uri": "http://s", "token": "t", "machine": "m"}
        self.assertIsNone(self.api._plex_image(server, "https://192.168.1.1/x.jpg", 10, 10, self.fetch))
