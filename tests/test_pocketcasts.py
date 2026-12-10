import tempfile
import unittest
from pathlib import Path

from gamenow import pocketcasts as pc

TOKENS = {"accessToken": "acc-1", "refreshToken": "ref-1", "expiresIn": 3600, "email": "a@b.c", "uuid": "u1"}


class FakeHttp:
    """Answers like api.pocketcasts.com: (status, json) per method + path."""

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.calls = []

    def __call__(self, method, url, body=None, token=None, timeout=15):
        path = url.split(".com", 1)[1]
        self.calls.append((method, path, body, token))
        answer = self.routes.get((method, path))
        if callable(answer):
            return answer(body, token)
        if isinstance(answer, list):   # answers in turn
            return answer.pop(0) if len(answer) > 1 else answer[0]
        return answer if answer is not None else (404, {})


class SignInTests(unittest.TestCase):
    def test_device_sign_in_codes_and_polling(self):
        http = FakeHttp({
            ("POST", "/device/authorize"): (200, {"device_code": "dc", "user_code": "5CTQ43",
                                                  "verification_uri": "https://pocketcasts.com/pair",
                                                  "verification_uri_complete": "https://pocketcasts.com/pair?user_code=5CTQ43",
                                                  "expires_in": 1800, "interval": 1}),
            ("POST", "/user/token"): [(400, {"error": "authorization_pending"}), (400, {"error": "slow_down"}),
                                      (400, {"error": "expired_token"}), (200, TOKENS)],
        })
        start = pc.start_device(http)
        self.assertEqual(start["user_code"], "5CTQ43")
        self.assertEqual(start["interval"], pc.MIN_POLL)          # never faster than the server allows
        self.assertEqual(http.calls[0][2], {"scope": "tv"})
        self.assertEqual(pc.poll_device("dc", http), ("pending", None))
        self.assertEqual(pc.poll_device("dc", http), ("slow", None))
        self.assertEqual(pc.poll_device("dc", http), ("expired", None))
        state, tokens = pc.poll_device("dc", http)
        self.assertEqual((state, tokens["access"], tokens["refresh"]), ("ok", "acc-1", "ref-1"))
        self.assertEqual(http.calls[1][2]["grant_type"], pc.DEVICE_GRANT)

    def test_denied_and_unknown_errors_stop(self):
        http = FakeHttp({("POST", "/user/token"): [(400, {"error": "access_denied"}), (500, {})]})
        self.assertEqual(pc.poll_device("dc", http)[0], "denied")
        self.assertEqual(pc.poll_device("dc", http)[0], "error")

    def test_start_failure_is_reported(self):
        with self.assertRaises(pc.PocketCastsError):
            pc.start_device(FakeHttp({("POST", "/device/authorize"): (503, {})}))

    def test_password_sign_in(self):
        http = FakeHttp({("POST", "/user/login_pocket_casts"): (200, TOKENS)})
        self.assertEqual(pc.login_password("a@b.c", "pw", http)["access"], "acc-1")
        self.assertEqual(http.calls[0][2], {"email": "a@b.c", "password": "pw", "scope": "tv"})
        bad = FakeHttp({("POST", "/user/login_pocket_casts"): (401, {"errorMessage": "Incorrect email or password"})})
        with self.assertRaises(pc.SignInError) as ctx:
            pc.login_password("a@b.c", "nope", bad)
        self.assertIn("Incorrect", str(ctx.exception))


class ClientTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "pocketcasts.json"
        self.now = [1000.0]

    def tearDown(self):
        self._tmp.cleanup()

    def client(self, routes):
        http = FakeHttp(routes)
        return pc.Client(self.path, http, clock=lambda: self.now[0]), http

    def sign_in(self, expires_at=0):
        pc.save({"access": "acc-1", "refresh": "ref-1", "expires_at": expires_at}, self.path)

    def test_tokens_are_encrypted_at_rest_and_sign_out_forgets_them(self):
        self.sign_in()
        self.assertTrue(pc.signed_in(self.path))
        self.assertEqual(pc.load(self.path)["access"], "acc-1")
        pc.sign_out(self.path)
        self.assertFalse(pc.signed_in(self.path))

    def test_not_signed_in(self):
        c, _ = self.client({})
        with self.assertRaises(pc.SignInError):
            c.up_next()

    def test_up_next_keyed_by_uuid_keeps_order(self):
        self.sign_in()
        c, http = self.client({("POST", "/up_next/list"): (200, {"episodes": {
            "e2": {"title": "Second", "podcast": "p1"}, "e1": {"title": "First", "podcast": "p1"}}})})
        self.assertEqual([e["uuid"] for e in c.up_next()], ["e2", "e1"])
        self.assertEqual(http.calls[0][3], "acc-1")   # bearer token

    def test_expired_token_is_renewed_before_the_request(self):
        self.sign_in(expires_at=1030)   # within a minute of running out
        c, http = self.client({
            ("POST", "/user/token"): (200, {**TOKENS, "accessToken": "acc-2", "refreshToken": ""}),
            ("POST", "/user/new_releases"): (200, {"episodes": [{"uuid": "e", "title": "T"}]}),
        })
        self.assertEqual(len(c.new_releases()), 1)
        self.assertEqual(http.calls[-1][3], "acc-2")
        self.assertEqual(pc.load(self.path)["refresh"], "ref-1")   # an empty refresh token keeps the old one

    def test_401_renews_once_then_gives_up(self):
        self.sign_in()
        c, http = self.client({
            ("POST", "/user/token"): (200, {**TOKENS, "accessToken": "acc-2"}),
            ("POST", "/user/in_progress"): [(401, {}), (200, {"episodes": []})],
        })
        self.assertEqual(c.in_progress(), [])
        c2, _ = self.client({("POST", "/user/token"): (401, {})})
        pc.save({"access": "x", "refresh": "dead", "expires_at": 1}, self.path)
        with self.assertRaises(pc.SignInError):
            c2.podcasts()

    def test_progress_and_played(self):
        self.sign_in()
        c, http = self.client({("POST", "/sync/update_episode"): (200, {}), ("POST", "/up_next/remove"): (200, {})})
        c.save_position("e1", "p1", 754.6)
        c.mark_played("e1", "p1")
        c.remove_from_up_next("e1")
        self.assertEqual(http.calls[0][2], {"uuid": "e1", "podcast": "p1", "status": 2, "position": "754"})
        self.assertEqual(http.calls[1][2]["status"], 3)
        self.assertEqual(http.calls[2][2], {"version": 2, "uuids": ["e1"]})

    def test_show_episodes_newest_first(self):
        c, _ = self.client({("GET", "/podcast/full/p1"): (200, {"podcast": {"title": "Show", "episodes": [
            {"uuid": "a", "title": "Old", "published": "2025-01-01T00:00:00Z"},
            {"uuid": "b", "title": "New", "published": "2026-01-01T00:00:00Z"}]}})})
        title, eps = c.show_episodes("p1")
        self.assertEqual((title, [e["uuid"] for e in eps]), ("Show", ["b", "a"]))


class ShapeTests(unittest.TestCase):
    EP = {"uuid": "e1", "title": "Episode One", "podcastUuid": "p1", "podcastTitle": "The Show",
          "duration": 3600, "playedUpTo": 1200, "url": "https://cdn.example/e1.mp3"}

    def test_card_has_no_audio_address(self):
        card = pc.episode_card(self.EP)
        self.assertEqual(card["id"], "pc:e1")
        self.assertEqual(card["subtitle"], "The Show · 40 min left")
        self.assertEqual(card["progress"], 0.333)
        self.assertNotIn("url", card)
        self.assertTrue(card["icon"].endswith("/p1.jpg"))

    def test_podcast_named_as_object_or_by_lookup(self):
        ep = {"uuid": "e", "title": "T", "podcast": {"uuid": "p9", "title": "Nine"}}
        self.assertEqual(pc.episode_card(ep)["podcast"], "Nine")
        ep = {"uuid": "e", "title": "T", "podcast": "p8"}
        self.assertEqual(pc.episode_card(ep, {"p8": "Eight"})["podcast"], "Eight")
        self.assertIsNone(pc.episode_card({"uuid": "e"}))

    def test_play_info_resumes_and_restarts_finished(self):
        info = pc.play_info(self.EP)
        self.assertEqual((info["url"], info["position"], info["podcast"]), ("https://cdn.example/e1.mp3", 1200, "The Show"))
        self.assertEqual(pc.play_info({**self.EP, "playingStatus": 3})["position"], 0)
        self.assertEqual(pc.play_info({**self.EP, "playedUpTo": 3590})["position"], 0)
        self.assertIsNone(pc.play_info({**self.EP, "url": "file:///C:/x.mp3"}))

    def test_time_left(self):
        self.assertEqual(pc.time_left(5400, 0), "1 h 30 min")
        self.assertEqual(pc.time_left(600, 300), "5 min left")
        self.assertEqual(pc.time_left(0, 0), "")

    def test_artwork_uses_a_size_the_image_server_has(self):
        # The server has no 480 px JPEG for any podcast (every artwork broke on the TV);
        # these sizes were there for every podcast tried.
        self.assertIn(pc.ART_SIZE, (130, 140, 200, 280, 340, 400, 680, 960))
        self.assertEqual(pc.artwork("p1"), "https://static.pocketcasts.com/discover/images/400/p1.jpg")
        self.assertEqual(pc.artwork(""), "")
        card = pc.episode_card({"uuid": "e1", "title": "One", "podcast": "p1"}, {"p1": "Show"}, "Up Next")
        self.assertTrue(card["icon"].endswith("/400/p1.jpg"))


if __name__ == "__main__":
    unittest.main()
