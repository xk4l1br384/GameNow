"""Podcasts: parsing, guarded fetching, the audio relay and the service (issue #23).

All network access is faked; fixtures are inert sample documents."""
import http.client
import ipaddress
import json
import os
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gamenow import podcast_audio, podcasts, safefetch
from gamenow.web_app import Api, MenuApi, PageApi

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64

OPML = b"""<?xml version="1.0" encoding="utf-8"?>
<opml version="1.0"><head><title>Pocket Casts Feeds</title></head><body>
<outline text="feeds">
  <outline type="rss" text="Checkpoint Radio" xmlUrl="https://feeds.example.com/checkpoint.xml"/>
  <outline type="rss" text="Frame Perfect" xmlUrl="https://feeds.example.com/frame.xml"/>
  <outline type="rss" text="Duplicate" xmlUrl="https://feeds.example.com/checkpoint.xml"/>
  <outline type="rss" text="Secret" xmlUrl="https://user:pass@feeds.example.com/private.xml"/>
  <outline type="rss" text="Local" xmlUrl="http://192.168.1.10/feed.xml"/>
  <outline type="rss" text="FTP" xmlUrl="ftp://feeds.example.com/x.xml"/>
</outline></body></opml>"""


def feed(title="Checkpoint Radio", art="https://cdn.example.com/art.jpg", episodes=3, guid_prefix="g"):
    items = []
    for i in range(episodes):
        items.append(f"""<item><title>Episode {i} &amp; more</title><guid>{guid_prefix}{i}</guid>
<pubDate>Mon, 0{i + 1} Dec 2025 10:00:00 +0000</pubDate>
<enclosure url="https://media.example.com/ep{i}.mp3" type="audio/mpeg" length="1"/>
<itunes:duration>{i + 1}:00:00</itunes:duration><description>&lt;p&gt;Notes {i}&lt;/p&gt;</description></item>""")
    items.append("""<item><title>Video only</title><guid>v</guid>
<enclosure url="https://media.example.com/v.mp4" type="video/mp4"/></item>""")
    items.append("""<item><title>Bad address</title><guid>b</guid>
<enclosure url="http://10.0.0.5/x.mp3" type="audio/mpeg"/></item>""")
    image = f'<itunes:image href="{art}"/>' if art else ""
    return f"""<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel><title>{title}</title>{image}{''.join(items)}</channel></rss>""".encode()


class ParseTests(unittest.TestCase):
    def test_clean_url(self):
        ok = podcasts.clean_url
        self.assertEqual(ok("https://Feeds.Example.com/a.xml"), "https://feeds.example.com/a.xml")
        self.assertEqual(ok("http://example.com"), "http://example.com/")
        for bad in ("ftp://example.com/a", "https://user:pw@example.com/a", "https://user@example.com/",
                    "http://127.0.0.1/", "http://192.168.0.1/", "http://10.1.2.3/", "http://169.254.1.1/",
                    "http://100.64.0.1/", "http://[::1]/", "http://[fe80::1]/", "http://localhost/",
                    "http://printer.local/", "http://intranet/", "javascript:alert(1)", "https://a b.com/",
                    "https://example.com/" + "x" * 3000, None, 5, "file:///C:/x.opml", "http://0.0.0.0/"):
            self.assertIsNone(ok(bad), bad)

    def test_public_ip(self):
        self.assertTrue(podcasts.ip_is_public(ipaddress.ip_address("93.184.216.34")))
        for ip in ("127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.0.1", "224.0.0.1",
                   "::1", "fc00::1", "::ffff:192.168.1.1", "0.0.0.0", "255.255.255.255"):
            self.assertFalse(podcasts.ip_is_public(ipaddress.ip_address(ip)), ip)

    def test_opml_import_list(self):
        entries, invalid = podcasts.parse_opml(OPML)
        self.assertEqual([e["url"] for e in entries], ["https://feeds.example.com/checkpoint.xml",
                                                       "https://feeds.example.com/frame.xml"])
        self.assertEqual(entries[0]["title"], "Checkpoint Radio")
        self.assertEqual(invalid, 3)   # credential-bearing, private address, ftp

    def test_unsafe_or_malformed_documents_are_refused(self):
        bomb = b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><opml><body/></opml>'
        external = b'<?xml version="1.0"?><!DOCTYPE x SYSTEM "file:///etc/passwd"><rss><channel/></rss>'
        for data, parse in ((bomb, podcasts.parse_opml), (external, lambda d: podcasts.parse_feed(d, "https://a.com/f")),
                            (b"<opml><body>", podcasts.parse_opml), (b"not xml", podcasts.parse_opml),
                            (b"<html/>", podcasts.parse_opml), (b"<rss/>", lambda d: podcasts.parse_feed(d, "https://a.com/f")),
                            (b" " * (podcasts.MAX_OPML_BYTES + 1), podcasts.parse_opml)):
            with self.assertRaises(podcasts.FeedError):
                parse(data)

    def test_feed(self):
        parsed = podcasts.parse_feed(feed(), "https://feeds.example.com/checkpoint.xml")
        self.assertEqual(parsed["title"], "Checkpoint Radio")
        self.assertEqual(parsed["art"], "https://cdn.example.com/art.jpg")
        eps = parsed["episodes"]
        self.assertEqual([e["title"] for e in eps], ["Episode 2 & more", "Episode 1 & more", "Episode 0 & more"])
        self.assertEqual(eps[0]["duration"], 3 * 3600)
        self.assertEqual(eps[0]["summary"], "Notes 2")
        self.assertTrue(all(e["id"].startswith("e") and len(e["id"]) == 17 for e in eps))
        again = podcasts.parse_feed(feed(), "https://feeds.example.com/checkpoint.xml")
        self.assertEqual([e["id"] for e in eps], [e["id"] for e in again["episodes"]])   # stable ids

    def test_feed_without_artwork_or_with_bad_art_address(self):
        self.assertIsNone(podcasts.parse_feed(feed(art=""), "https://a.com/f")["art"])
        self.assertIsNone(podcasts.parse_feed(feed(art="http://192.168.1.2/a.jpg"), "https://a.com/f")["art"])

    def test_text_is_plain(self):
        self.assertEqual(podcasts.plain("<b>Hi</b> <script>x</script>\x00there"), "Hi x there")
        self.assertEqual(len(podcasts.plain("x" * 500)), podcasts.MAX_TITLE)

    def test_durations_and_resume(self):
        self.assertEqual(podcasts.duration_seconds("1:02:03"), 3723)
        self.assertEqual(podcasts.duration_seconds("62:03"), 3723)
        self.assertEqual(podcasts.duration_seconds("3723"), 3723)
        self.assertEqual(podcasts.duration_seconds("soon"), 0)
        self.assertEqual(podcasts.resume_at(120, 3600), 120)
        self.assertEqual(podcasts.resume_at(3, 3600), 0)
        self.assertEqual(podcasts.resume_at(3590, 3600), 0)   # finished: start again
        self.assertEqual(podcasts.resume_at("x", 1), 0)

    def test_image_type_checks_the_bytes(self):
        self.assertEqual(podcasts.image_type(PNG), "png")
        self.assertEqual(podcasts.image_type(JPEG), "jpg")
        self.assertEqual(podcasts.image_type(b"GIF89a" + b"\x00" * 20), "gif")
        self.assertEqual(podcasts.image_type(b"RIFF\x00\x00\x00\x00WEBPVP8 "), "webp")
        for bad in (b"<html>404 Not Found</html>", b"", b"\xff\xd8", b"<svg xmlns='...'></svg>" * 2, None):
            self.assertIsNone(podcasts.image_type(bad))


# --- safefetch ----------------------------------------------------------------------------------

def resolver(table):
    def resolve(host, port, type=0):
        if host not in table:
            raise socket.gaierror("no such host")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in table[host]]
    return resolve


class FakeResponse:
    def __init__(self, status=200, body=b"", headers=None, delay=0.0):
        self.status, self._body, self._headers, self._delay = status, body, headers or {}, delay
        self.closed = False

    def getheader(self, name, default=None):
        return next((v for k, v in self._headers.items() if k.lower() == name.lower()), default)

    def read(self, n=-1):
        if self._delay:
            time.sleep(self._delay)
        if n < 0:
            n = len(self._body)
        chunk, self._body = self._body[:n], self._body[n:]
        return chunk

    def close(self):
        self.closed = True


class FakeServer:
    """connect= stand-in: answers by URL, after the real resolver check has run."""
    def __init__(self, routes):
        self.routes, self.requests = routes, []

    def __call__(self, url, resolve, timeout):
        parts = safefetch.urlsplit(url)
        safefetch._resolve(parts.hostname, parts.port or 443, resolve)   # the real address check
        server = self

        class Conn:
            def request(self, method, path, headers=None):
                server.requests.append((method, url, dict(headers or {})))

            def getresponse(self):
                answer = server.routes.get(url)
                if isinstance(answer, Exception):
                    raise answer
                return answer() if callable(answer) else (answer or FakeResponse(404))

            def close(self):
                pass
        return Conn()


PUBLIC = resolver({"feeds.example.com": ["93.184.216.34"], "cdn.example.com": ["93.184.216.35"],
                   "rebind.example.com": ["93.184.216.36", "192.168.1.1"], "evil.example.com": ["127.0.0.1"]})


class SafeFetchTests(unittest.TestCase):
    def test_fetches_public_address(self):
        server = FakeServer({"https://feeds.example.com/a": FakeResponse(200, b"hello")})
        self.assertEqual(safefetch.fetch("https://feeds.example.com/a", 100, resolver=PUBLIC, connect=server), b"hello")
        self.assertNotIn("Authorization", server.requests[0][2])

    def test_refuses_private_and_rebinding_hosts(self):
        server = FakeServer({})
        for url in ("https://evil.example.com/a", "https://rebind.example.com/a", "https://nowhere.example.com/a",
                    "http://192.168.1.1/a", "https://user:pw@feeds.example.com/a"):
            with self.assertRaises(safefetch.FetchError, msg=url):
                safefetch.fetch(url, 100, resolver=PUBLIC, connect=server)
        self.assertEqual(server.requests, [])

    def test_redirects_are_checked(self):
        server = FakeServer({
            "https://feeds.example.com/a": FakeResponse(302, headers={"Location": "https://cdn.example.com/b"}),
            "https://cdn.example.com/b": FakeResponse(200, b"ok"),
            "https://feeds.example.com/to-lan": FakeResponse(301, headers={"Location": "http://192.168.1.1/admin"}),
            "https://feeds.example.com/to-evil": FakeResponse(307, headers={"Location": "https://evil.example.com/"}),
            "https://feeds.example.com/loop": lambda: FakeResponse(302, headers={"Location": "/loop"}),
        })
        self.assertEqual(safefetch.fetch("https://feeds.example.com/a", 100, resolver=PUBLIC, connect=server), b"ok")
        for url in ("https://feeds.example.com/to-lan", "https://feeds.example.com/to-evil", "https://feeds.example.com/loop"):
            with self.assertRaises(safefetch.FetchError, msg=url):
                safefetch.fetch(url, 100, resolver=PUBLIC, connect=server)

    def test_size_and_status_limits(self):
        server = FakeServer({"https://feeds.example.com/big": FakeResponse(200, b"x" * 101),
                             "https://feeds.example.com/declared": FakeResponse(200, b"x", {"Content-Length": "999999"}),
                             "https://feeds.example.com/404": FakeResponse(404, b"nope"),
                             "https://feeds.example.com/reset": ConnectionResetError()})
        for url in ("https://feeds.example.com/big", "https://feeds.example.com/declared",
                    "https://feeds.example.com/404", "https://feeds.example.com/reset"):
            with self.assertRaises(safefetch.FetchError, msg=url):
                safefetch.fetch(url, 100, resolver=PUBLIC, connect=server)

    def test_slow_trickle_is_cut_off(self):
        slow = FakeResponse(200, b"x" * 50)
        server = FakeServer({"https://feeds.example.com/slow": slow})
        with mock.patch.object(safefetch.time, "monotonic", side_effect=[0.0] + [100.0] * 100):
            with self.assertRaises(safefetch.FetchError):
                safefetch.fetch("https://feeds.example.com/slow", 1000, timeout=1, resolver=PUBLIC, connect=server)

    def test_only_range_and_accept_headers_are_forwarded(self):
        server = FakeServer({"https://feeds.example.com/a": FakeResponse(206, b"x")})
        response, _ = safefetch.open_url("https://feeds.example.com/a", headers={"Range": "bytes=0-", "Cookie": "c=1"},
                                         resolver=PUBLIC, connect=server)
        response.close()
        sent = server.requests[0][2]
        self.assertEqual(sent.get("Range"), "bytes=0-")
        self.assertNotIn("Cookie", sent)


# --- the audio relay -------------------------------------------------------------------------------

class RelayTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def opener(url, headers=None, method="GET"):
            self.calls.append((url, dict(headers or {}), method))
            if url.endswith("/gone.mp3"):
                raise safefetch.FetchError("HTTP 404")
            if url.endswith("/page.html"):
                return FakeResponse(200, b"<html>", {"Content-Type": "text/html"}), url
            if headers and headers.get("Range"):
                return FakeResponse(206, b"cd", {"Content-Type": "audio/mpeg", "Content-Range": "bytes 2-3/4",
                                                 "Content-Length": "2", "Accept-Ranges": "bytes"}), url
            return FakeResponse(200, b"abcd", {"Content-Type": "audio/mpeg", "Content-Length": "4",
                                               "Accept-Ranges": "bytes"}), url
        self.relay = podcast_audio.AudioRelay(opener)

    def tearDown(self):
        self.relay.close()

    def get(self, local, headers=None, host=None):
        parts = safefetch.urlsplit(local)
        conn = http.client.HTTPConnection("127.0.0.1", parts.port, timeout=5)
        hdrs = dict(headers or {})
        if host:
            hdrs["Host"] = host
        conn.request("GET", parts.path, headers=hdrs)
        r = conn.getresponse()
        body = r.read()
        conn.close()
        return r.status, dict(r.getheaders()), body

    def test_relays_only_the_current_episode(self):
        local = self.relay.serve("https://media.example.com/ep1.mp3")
        self.assertTrue(local.startswith("http://127.0.0.1:"))
        self.assertNotIn("media.example.com", local)
        status, headers, body = self.get(local)
        self.assertEqual((status, body, headers.get("Content-Type")), (200, b"abcd", "audio/mpeg"))
        status, headers, body = self.get(local, {"Range": "bytes=2-"})
        self.assertEqual((status, body, headers.get("Content-Range")), (206, b"cd", "bytes 2-3/4"))
        newer = self.relay.serve("https://media.example.com/ep2.mp3")
        self.assertEqual(self.get(local)[0], 404)       # stale session address
        self.assertEqual(self.get(newer)[0], 200)
        self.relay.revoke()
        self.assertEqual(self.get(newer)[0], 404)

    def test_refuses_other_hosts_and_non_audio(self):
        local = self.relay.serve("https://media.example.com/ep1.mp3")
        self.assertEqual(self.get(local, host="evil.example.com")[0], 403)
        self.assertEqual(self.get(local.rsplit("/", 1)[0] + "/guess")[0], 404)
        self.assertEqual(self.get(self.relay.serve("https://media.example.com/page.html"))[0], 415)
        self.assertEqual(self.get(self.relay.serve("https://media.example.com/gone.mp3"))[0], 502)

    def test_binds_loopback_only(self):
        self.relay.serve("https://media.example.com/ep1.mp3")
        self.assertEqual(self.relay._server.server_address[0], "127.0.0.1")


# --- the service ------------------------------------------------------------------------------------

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.downloads = self.dir / "Downloads"
        self.downloads.mkdir()
        self.api = self.make_api()
        self.js = []

    def make_api(self):
        api = Api(config_path=self.dir / "config.json", start_threads=False)
        api._pod_opml_folders = lambda: [self.downloads, self.dir / "missing"]
        api._run_js = lambda script: self.js.append(script)
        api._pod_relay = podcast_audio.AudioRelay(lambda *a, **k: (_ for _ in ()).throw(safefetch.FetchError("x")))
        self.routes = getattr(self, "routes", {})
        api._pod_fetch = self.fake_fetch
        return api

    def tearDown(self):
        self.api._pod_shutdown()
        self._tmp.cleanup()

    def fake_fetch(self, url, max_bytes, timeout=None):
        answer = self.routes.get(url)
        if answer is None:
            raise safefetch.FetchError("HTTP 404")
        if isinstance(answer, Exception):
            raise answer
        if len(answer) > max_bytes:
            raise safefetch.FetchError("too big")
        return answer

    def import_opml(self, data=OPML, name="podcasts.opml"):
        (self.downloads / name).write_bytes(data)
        setup = self.api.activate("action:podcasts-setup")
        self.assertEqual(setup["open"], "podsetup")
        n = next(f["n"] for f in setup["files"] if f["name"] == name)
        return self.api.activate(f"action:podcasts-import:{n}")

    def shelf(self):
        return self.api.state()["podcasts"]

    def test_empty_shelf_offers_setup(self):
        items = self.shelf()["items"]
        self.assertEqual([i["id"] for i in items], ["action:podcasts-setup"])
        self.assertNotIn("Sign in", json.dumps(items))

    def test_opml_import_duplicates_and_invalid(self):
        r = self.import_opml()
        self.assertEqual(r["message"], "Added 2 podcasts. 3 couldn't be used.")
        r = self.import_opml(name="again.opml")
        self.assertEqual(r["message"], "Added 0 podcasts. 2 were already here. 3 couldn't be used.")
        stored = json.loads((self.dir / "podcasts.json").read_text())
        self.assertEqual(len(stored["feeds"]), 2)
        self.assertNotIn("user:pass", json.dumps(stored))

    def test_import_rejects_bad_files_and_stale_choices(self):
        (self.downloads / "notes.opml").write_bytes(b"<html>hello</html>")
        (self.downloads / "big.opml").write_bytes(b" " * (podcasts.MAX_OPML_BYTES + 1))
        (self.downloads / "other.txt").write_bytes(OPML)
        setup = self.api.activate("action:podcasts-setup")
        self.assertEqual([f["name"] for f in setup["files"]], ["notes.opml"])   # too big and wrong type left out
        self.assertIn("isn't a podcast list", self.api.activate("action:podcasts-import:0")["message"])
        self.assertIn("no longer in the list", self.api.activate("action:podcasts-import:7")["message"])
        self.assertIn("Choose a file", self.api.activate("action:podcasts-import:../x")["message"])
        os.utime(self.downloads / "notes.opml", (1, 1))
        self.assertIn("changed", self.api.activate("action:podcasts-import:0")["message"])

    def refreshed(self):
        self.routes.update({
            "https://feeds.example.com/checkpoint.xml": feed(),
            "https://feeds.example.com/frame.xml": feed("Frame Perfect", art="https://cdn.example.com/frame.jpg", guid_prefix="f"),
            "https://cdn.example.com/art.jpg": JPEG,
        })
        self.import_opml()
        self.assertTrue(self.api._pod_refresh())

    def test_refresh_builds_cards_with_artwork_and_fallback(self):
        self.refreshed()
        items = self.shelf()["items"]
        episodes = [i for i in items if i["kind"] == "podcast"]
        self.assertEqual(len(episodes), 6)
        with_art = [i for i in episodes if i["show"] == "Checkpoint Radio"]
        without = [i for i in episodes if i["show"] == "Frame Perfect"]   # its picture is a 404
        self.assertTrue(all(i["icon"].startswith("file:") for i in with_art))
        self.assertTrue(all(i["icon"] is None and i["fullArt"] is False for i in without))
        self.assertEqual(items[-2]["id"], "action:podcasts-shows")
        self.assertIn("window.gn.refresh()", self.js[-1])
        # Nothing the page sees carries a feed or audio address.
        page = json.dumps(self.api.state()["podcasts"])
        self.assertNotIn("example.com", page)

    def test_artwork_failures_give_the_fallback(self):
        cases = {"malformed": b"<html>not an image</html>", "missing": None, "too-big": b"\xff\xd8\xff" + b"0" * podcasts.MAX_ART_BYTES,
                 "slow": TimeoutError("timed out"), "reset": ConnectionResetError()}
        for name, answer in cases.items():
            art = f"https://cdn.example.com/{name}.jpg"
            url = f"https://feeds.example.com/{name}.xml"
            self.routes[url] = feed(name, art=art, guid_prefix=name)
            if answer is not None:
                self.routes[art] = answer
        opml = "".join(f'<outline type="rss" text="{n}" xmlUrl="https://feeds.example.com/{n}.xml"/>' for n in cases)
        self.import_opml(f"<opml><body>{opml}</body></opml>".encode())
        self.api._pod_refresh()
        episodes = [i for i in self.shelf()["items"] if i["kind"] == "podcast"]
        self.assertTrue(episodes)
        self.assertTrue(all(i["icon"] is None for i in episodes))
        self.assertEqual(list((self.dir / "podcast_art").glob("*")) if (self.dir / "podcast_art").exists() else [], [])

    def test_artwork_change_and_recovery(self):
        self.routes["https://feeds.example.com/checkpoint.xml"] = feed()
        self.import_opml()
        self.api._pod_refresh()
        self.assertIsNone(self.shelf()["items"][0]["icon"])          # art 404 the first time
        self.routes["https://cdn.example.com/art.jpg"] = PNG
        self.api._pod_refresh()
        self.assertIn(".png", self.shelf()["items"][0]["icon"])     # retried and shown
        self.routes["https://feeds.example.com/checkpoint.xml"] = feed(art="https://cdn.example.com/new.jpg")
        self.routes["https://cdn.example.com/new.jpg"] = JPEG
        self.api._pod_refresh()
        self.assertIn(".jpg", self.shelf()["items"][0]["icon"])
        self.assertEqual(sorted(p.suffix for p in (self.dir / "podcast_art").iterdir()), [".jpg"])

    def test_failed_refresh_keeps_last_episodes(self):
        self.refreshed()
        before = [i["id"] for i in self.shelf()["items"]]
        self.routes["https://feeds.example.com/checkpoint.xml"] = safefetch.FetchError("HTTP 500")
        self.routes["https://feeds.example.com/frame.xml"] = b"<html>broken</html>"
        self.api._pod_refresh()
        self.assertEqual([i["id"] for i in self.shelf()["items"]], before)

    def test_cache_and_progress_survive_restart(self):
        self.refreshed()
        card = next(i for i in self.shelf()["items"] if i["kind"] == "podcast")
        play = self.api.activate(card["id"])["podcast"]
        self.assertEqual(play["position"], 0)
        self.assertTrue(self.api.podcast_status({"session": play["session"], "state": "playing", "position": 600, "duration": 3600})["ok"])
        self.api.podcast_status({"session": play["session"], "state": "paused", "position": 900, "duration": 3600})
        self.api._pod_shutdown()
        self.api = self.make_api()
        items = self.shelf()["items"]
        resumed = items[0]
        self.assertEqual((resumed["id"], resumed["kicker"]), (card["id"], "Continue listening"))
        self.assertAlmostEqual(resumed["progress"], 0.25)
        self.assertEqual(self.api.activate(card["id"])["podcast"]["position"], 900)

    def test_play_gives_session_and_loopback_address_only(self):
        self.refreshed()
        card = next(i for i in self.shelf()["items"] if i["kind"] == "podcast")
        r = self.api.activate(card["id"])
        self.assertFalse(r["refresh"])
        play = r["podcast"]
        self.assertTrue(play["src"].startswith("http://127.0.0.1:"))
        self.assertNotIn("example.com", json.dumps(play))
        self.assertEqual(play["volume"], 80)
        self.assertEqual(self.api.activate("pod:enope")["message"], "That episode is no longer available.")

    def test_stale_sessions_are_ignored(self):
        self.refreshed()
        cards = [i for i in self.shelf()["items"] if i["kind"] == "podcast"]
        first = self.api.activate(cards[0]["id"])["podcast"]["session"]
        second = self.api.activate(cards[1]["id"])["podcast"]["session"]
        self.assertTrue(self.api.podcast_status({"session": first, "state": "paused", "position": 500})["stale"])
        self.assertNotIn(cards[0]["id"][4:], self.api._pod_progress)
        for bad in (None, "x", {"session": second, "position": "nan?"}, {"session": second, "position": float("nan")}):
            self.assertFalse(self.api.podcast_status(bad)["ok"])
        self.assertTrue(self.api.podcast_status({"session": second, "state": "weird", "position": 60})["ok"])
        self.assertEqual(self.api._pod_status["state"], "paused")

    def test_end_marks_played_and_restarts_next_time(self):
        self.refreshed()
        card = next(i for i in self.shelf()["items"] if i["kind"] == "podcast")
        session = self.api.activate(card["id"])["podcast"]["session"]
        self.api.podcast_status({"session": session, "state": "ended", "position": 3600, "duration": 3600})
        self.assertTrue(self.api._pod_progress[card["id"][4:]]["done"])
        self.assertEqual(self.api.activate(card["id"])["podcast"]["position"], 0)

    def test_unavailable_stream_and_autoplay_block_are_logged_without_names(self):
        self.refreshed()
        card = next(i for i in self.shelf()["items"] if i["kind"] == "podcast")
        session = self.api.activate(card["id"])["podcast"]["session"]
        with mock.patch("gamenow.services.podcastsvc.log.write") as write:
            self.api.podcast_status({"session": session, "state": "error", "position": 0})
            self.api.podcast_status({"session": session, "state": "blocked", "position": 0})
        logged = " ".join(c.args[0] for c in write.call_args_list)
        self.assertIn("could not be played", logged)
        self.assertIn("autoplay", logged)
        self.assertNotIn("Episode", logged)
        self.assertNotIn("Checkpoint", logged)

    def test_prism_controls_act_on_the_session_only(self):
        self.refreshed()
        self.assertNotIn("podcast", [i["id"] for i in self.api.menu_state()["items"]])
        self.assertEqual(self.api.menu_action("podcast", "toggle")["message"], "Nothing is playing.")
        card = next(i for i in self.shelf()["items"] if i["kind"] == "podcast")
        session = self.api.activate(card["id"])["podcast"]["session"]
        self.api.podcast_status({"session": session, "state": "playing", "position": 100, "duration": 3600, "seekable": True})
        item = next(i for i in self.api.menu_state()["items"] if i["id"] == "podcast")
        self.assertEqual((item["label"], item["value"], item["playing"], item["seekable"]),
                         (card["name"], "Checkpoint Radio", True, True))
        with mock.patch("gamenow.services.quickmenu.system", create=True) as system, \
                mock.patch("gamenow.services.quickmenu.audio") as audio, \
                mock.patch("gamenow.services.quickmenu.win", create=True) as win:
            self.js.clear()
            r = self.api.menu_action("podcast", "toggle")
            self.assertFalse(r["podcast"]["playing"])
            self.api.menu_action("podcast", "fwd")
            self.api.menu_action("podcast", "back")
            self.api.menu_action("podcast", "vol-down")
            r = self.api.menu_action("podcast", "mute")
            self.assertEqual(r["podcast"]["volume"], 0)
            r = self.api.menu_action("podcast", "mute")
            self.assertEqual(r["podcast"]["volume"], 75)
            self.assertEqual(self.api.menu_action("podcast", "reboot"), {})
        audio.set.assert_not_called()
        audio.mute.assert_not_called()
        self.assertFalse([c for c in system.mock_calls + win.mock_calls if "media" in str(c).lower() or "key" in str(c).lower()])
        self.assertTrue(all(f'"session": "{session}"' in js for js in self.js))
        self.assertIn('"seconds": 30', self.js[1])
        self.assertIn('"seconds": -10', self.js[2])
        self.assertEqual(self.api.settings["podcast_volume"], 75)
        again = Api(config_path=self.dir / "config.json", start_threads=False)
        self.assertEqual(again.settings["podcast_volume"], 75)
        again._pod_shutdown()

    def test_unsupported_seek(self):
        self.refreshed()
        card = next(i for i in self.shelf()["items"] if i["kind"] == "podcast")
        session = self.api.activate(card["id"])["podcast"]["session"]
        self.api.podcast_status({"session": session, "state": "playing", "position": 10, "seekable": False})
        self.js.clear()
        self.assertEqual(self.api.menu_action("podcast", "fwd")["message"], "This episode can't skip.")
        self.assertEqual(self.js, [])
        self.assertFalse(next(i for i in self.api.menu_state()["items"] if i["id"] == "podcast")["seekable"])

    def test_stop_and_clear(self):
        self.refreshed()
        card = next(i for i in self.shelf()["items"] if i["kind"] == "podcast")
        self.api.activate(card["id"])
        self.api.menu_action("podcast", "stop")
        self.assertIsNone(self.api._pod_session)
        self.assertIn("'stop'", self.js[-1])
        self.assertIn("confirm", self.api.activate("action:podcasts-clear"))
        self.api.activate("action:podcasts-clear-confirm")
        self.assertEqual([i["id"] for i in self.shelf()["items"]], ["action:podcasts-setup"])
        self.assertEqual(list((self.dir / "podcast_art").iterdir()), [])

    def test_shows_and_episode_lists(self):
        self.refreshed()
        shows = self.api.activate("action:podcasts-shows")
        self.assertEqual([s["name"] for s in shows["items"]], ["Checkpoint Radio", "Frame Perfect"])
        one = self.api.activate(shows["items"][0]["id"])
        self.assertEqual((one["view"], len(one["items"])), ("episodes", 3))
        self.assertIn("no longer", self.api.activate("pods:fnothere")["message"])

    def test_page_bridge(self):
        bridge = PageApi(self.api)
        self.assertEqual(bridge.podcast_status({"session": "x"}), {"ok": False, "stale": True})
        self.assertFalse(hasattr(MenuApi(self.api), "podcast_status"))

    def test_bad_stored_files_are_ignored(self):
        (self.dir / "podcasts.json").write_text(json.dumps({"feeds": [{"id": "fx", "url": "http://192.168.1.1/f"},
                                                                       {"id": "bad", "url": "https://feeds.example.com/a"}, 7],
                                                             "progress": [1]}))
        (self.dir / "podcast_cache.json").write_text("{broken")
        api = Api(config_path=self.dir / "config.json", start_threads=False)
        self.assertEqual(api._pod_feeds, [])
        self.assertEqual(api.state()["podcasts"]["items"][0]["id"], "action:podcasts-setup")
        api._pod_shutdown()

    def test_volume_setting_is_validated(self):
        from gamenow import config
        for bad in (-1, 101, "50", True, None):
            self.assertEqual(config.settings_from({"settings": {"podcast_volume": bad}})["podcast_volume"], 80)
        self.assertEqual(config.settings_from({"settings": {"podcast_volume": 0}})["podcast_volume"], 0)


if __name__ == "__main__":
    unittest.main()
