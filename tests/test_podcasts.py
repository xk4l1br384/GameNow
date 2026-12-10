import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import pocketcasts as pc
from gamenow import sections
from gamenow.api import Api
from gamenow.services import podcastsvc
try:
    from test_pocketcasts import TOKENS, FakeHttp          # run by discovery (tests/ on the path)
except ImportError:
    from tests.test_pocketcasts import TOKENS, FakeHttp    # run as tests.test_podcasts


class SyncThread:
    """Runs a thread's work at once, so the tests see its effects."""

    def __init__(self, target=None, args=(), daemon=None):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


SHOWS = [{"uuid": "p1", "title": "The Show", "author": "Host"}, {"uuid": "p2", "title": "Other", "author": "B"}]
UP_NEXT = {"e1": {"title": "One", "podcast": "p1", "url": "https://cdn.example/e1.mp3", "duration": 3600},
           "e2": {"title": "Two", "podcast": "p2", "url": "https://cdn.example/e2.mp3", "duration": 1800}}
IN_PROGRESS = [{"uuid": "e1", "title": "One", "podcastUuid": "p1", "duration": 3600, "playedUpTo": 600},
               {"uuid": "e3", "title": "Three", "podcastUuid": "p2", "duration": 900, "playedUpTo": 60,
                "url": "https://cdn.example/e3.mp3"}]


def routes(**extra):
    r = {
        ("POST", "/device/authorize"): (200, {"device_code": "dc", "user_code": "ABC123", "verification_uri": "https://pocketcasts.com/pair",
                                              "verification_uri_complete": "https://pocketcasts.com/pair?user_code=ABC123",
                                              "expires_in": 1800, "interval": 5}),
        ("POST", "/user/token"): (200, TOKENS),
        ("POST", "/user/login_pocket_casts"): (200, TOKENS),
        ("POST", "/user/podcast/list"): (200, {"podcasts": SHOWS}),
        ("POST", "/up_next/list"): (200, {"episodes": UP_NEXT}),
        ("POST", "/user/in_progress"): (200, {"episodes": IN_PROGRESS}),
        ("POST", "/user/new_releases"): (200, {"episodes": []}),
        ("POST", "/user/episode"): lambda body, token: (200, {"uuid": body["uuid"], "playedUpTo": 754, "duration": 3600}),
        ("POST", "/sync/update_episode"): (200, {}),
        ("POST", "/up_next/remove"): (200, {}),
    }
    r.update(extra)
    return r


class PodcastTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.http = FakeHttp(routes())
        self.api._pc_http = self.http
        self.api._pc_sleep = lambda s: None
        self.js = []
        self.api._run_js = self.js.append
        self.api._menu_js = lambda s: None
        p = mock.patch.object(podcastsvc.threading, "Thread", SyncThread)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def sign_in(self):
        self.assertTrue(self.api.pocketcasts_login("me@example.com", "pw")["ok"])

    def test_signed_out_shows_a_sign_in_card_everywhere(self):
        state = self.api.state()
        self.assertFalse(state["podcasts"]["signedIn"])
        self.assertEqual(state["podcasts"]["shelves"][0]["items"][0]["id"], "action:pocketcasts")
        app = next(i for i in state["items"]["apps"] if i["id"] == "action:podcasts")
        self.assertEqual(app["subtitle"], "Sign in to listen")
        setting = next(i for i in state["items"]["settings"] if i["id"] == "action:pocketcasts")
        self.assertEqual(setting["subtitle"], "Not signed in")
        self.assertNotIn(sections.PODCASTS, [s["id"] for s in state["shelves"]])

    def test_device_sign_in_shows_a_code_then_signs_in_on_approval(self):
        r = self.api.activate("action:pocketcasts")
        self.assertEqual((r["open"], r["code"], r["url"]), ("pclink", "ABC123", "pocketcasts.com/pair"))
        self.assertTrue(r["qr"].startswith("<svg"))
        # The approval thread ran at once (SyncThread): signed in, lists read, the page told.
        self.assertTrue(pc.signed_in(self.api._pc_store))
        self.assertTrue(any("pcLinked" in s and '"ok": true' in s for s in self.js))
        self.assertTrue(self.api.state()["podcasts"]["signedIn"])

    def test_cancel_ignores_a_later_approval(self):
        with mock.patch.object(podcastsvc.threading, "Thread", mock.Mock()):
            self.api.activate("action:pocketcasts")
        gen = self.api._pc_gen
        self.api.activate("action:pc-cancel")
        self.api._pc_wait_for_approval(gen)
        self.assertFalse(pc.signed_in(self.api._pc_store))

    def test_an_expired_code_is_replaced_on_screen(self):
        self.http.routes[("POST", "/user/token")] = [(400, {"error": "authorization_pending"}),
                                                     (400, {"error": "expired_token"}), (200, TOKENS)]
        self.api.activate("action:pocketcasts")
        self.assertTrue(any("pcCode" in s for s in self.js))
        self.assertTrue(pc.signed_in(self.api._pc_store))

    def test_denied_stops_with_a_message(self):
        self.http.routes[("POST", "/user/token")] = (400, {"error": "access_denied"})
        self.api.activate("action:pocketcasts")
        self.assertFalse(pc.signed_in(self.api._pc_store))
        self.assertTrue(any("pcLinked" in s and '"ok": false' in s for s in self.js))

    def test_password_sign_in_checks_and_reports(self):
        self.assertFalse(self.api.pocketcasts_login("not-an-email", "pw")["ok"])
        self.http.routes[("POST", "/user/login_pocket_casts")] = (401, {"errorMessage": "Incorrect email or password"})
        r = self.api.pocketcasts_login("me@example.com", "wrong")
        self.assertEqual((r["ok"], r["message"]), (False, "Incorrect email or password"))
        self.http.routes[("POST", "/user/login_pocket_casts")] = (200, TOKENS)
        self.assertTrue(self.api.pocketcasts_login("me@example.com", "pw")["ok"])
        self.assertNotIn("pw", Path(self.api._pc_store).read_text())   # the password is never kept

    def test_lists_become_shelves_on_the_podcasts_screen_and_home(self):
        self.sign_in()
        state = self.api.state()
        shelves = {s["id"]: s for s in state["podcasts"]["shelves"]}
        self.assertEqual([c["id"] for c in shelves["pcupnext"]["items"]], ["pc:e1", "pc:e2"])
        self.assertEqual([c["id"] for c in shelves["pclistening"]["items"]], ["pc:e3"])   # e1 is already queued
        self.assertEqual(shelves["pcupnext"]["items"][0]["podcast"], "The Show")   # named from the podcast list
        self.assertEqual([c["id"] for c in shelves["pcshows"]["items"]], ["pcs:p1", "pcs:p2"])
        self.assertNotIn("pcnew", shelves)   # empty shelves are left out
        home = next(s for s in self.api.expand_shelves(state) if s["id"] == sections.PODCASTS)
        self.assertEqual(len(home["items"]), 2)
        app = next(i for i in state["items"]["apps"] if i["id"] == "action:podcasts")
        self.assertEqual(app["subtitle"], "2 in Up Next")

    def test_play_resumes_from_pocket_casts_and_rejects_unknown_ids(self):
        self.sign_in()
        r = self.api.activate("pc:e1")
        self.assertEqual((r["play"]["url"], r["play"]["position"], r["play"]["volume"]),
                         ("https://cdn.example/e1.mp3", 754, 80))
        self.assertIn("refresh", self.api.activate("pc:not-in-any-list"))

    def test_progress_is_saved_on_pause_and_every_minute(self):
        self.sign_in()
        self.api.activate("pc:e1")
        report = {"id": "pc:e1", "state": "playing", "position": 800, "duration": 3600}
        self.api.podcast_report(report)
        saves = [c for c in self.http.calls if c[1] == "/sync/update_episode"]
        self.assertEqual(len(saves), 1)   # the first playing report counts as due
        self.api.podcast_report({**report, "position": 810})
        self.assertEqual(len([c for c in self.http.calls if c[1] == "/sync/update_episode"]), 1)   # not yet a minute
        self.api.podcast_report({**report, "state": "paused", "position": 820})
        saves = [c for c in self.http.calls if c[1] == "/sync/update_episode"]
        self.assertEqual((len(saves), saves[-1][2]["position"]), (2, "820"))
        self.api.podcast_report({"id": "pc:other", "state": "paused", "position": 5})   # not the loaded episode
        self.assertEqual(len([c for c in self.http.calls if c[1] == "/sync/update_episode"]), 2)

    def test_the_end_marks_played_and_plays_the_next_up_next(self):
        self.sign_in()
        self.api.activate("pc:e1")
        self.api.podcast_report({"id": "pc:e1", "state": "ended", "position": 3600, "duration": 3600})
        played = [c for c in self.http.calls if c[1] == "/sync/update_episode" and c[2]["status"] == 3]
        self.assertEqual(played[0][2]["uuid"], "e1")
        self.assertIn(("POST", "/up_next/remove", {"version": 2, "uuids": ["e1"]}, "acc-1"), self.http.calls)
        nxt = [s for s in self.js if "podcast('play'" in s]
        self.assertTrue(nxt and '"id": "pc:e2"' in nxt[-1])
        self.assertEqual(self.api._pc_now["id"], "pc:e2")

    def test_control_centre_controls_the_podcast_only(self):
        self.sign_in()
        self.assertEqual(self.api._podcast_menu_action("toggle"), {})   # nothing loaded yet
        self.api.activate("pc:e1")
        self.api.podcast_report({"id": "pc:e1", "state": "playing", "position": 100, "duration": 3600})
        with mock.patch("gamenow.system.top_windows", return_value=[]):
            item = next(i for i in self.api.menu_state()["items"] if i["id"] == "podcast")
        self.assertEqual((item["label"], item["value"], item["playing"], item["volume"]), ("One", "The Show", True, 80))
        r = self.api.menu_action("podcast", "vol-up")
        self.assertEqual(r["podcast"]["volume"], 85)
        self.assertEqual(self.api.settings["podcast_volume"], 85)
        self.assertIn("window.gn.podcast('volume', 85)", self.js[-1])
        r = self.api.menu_action("podcast", "toggle")
        self.assertFalse(r["podcast"]["playing"])
        self.assertIn('podcast("toggle")', self.js[-1])
        self.api.menu_action("podcast", "mute")
        self.assertEqual(self.api.settings["podcast_volume"], 0)
        self.api.menu_action("podcast", "mute")
        self.assertEqual(self.api.settings["podcast_volume"], 85)   # back to where it was
        self.assertEqual(self.api.menu_action("podcast", "rm -rf"), {})

    def test_a_podcast_lists_its_episodes(self):
        self.sign_in()
        self.http.routes[("GET", "/podcast/full/p1")] = (200, {"podcast": {"title": "The Show", "episodes": [
            {"uuid": "x1", "title": "Latest", "url": "https://cdn.example/x1.mp3", "published": "2026-12-01"}]}})
        r = self.api.activate("pcs:p1")
        self.assertEqual((r["open"], r["title"], [c["id"] for c in r["episodes"]]), ("pcshow", "The Show", ["pc:x1"]))
        self.assertIn("play", self.api.activate("pc:x1"))   # playable once listed
        self.assertIn("refresh", self.api.activate("pcs:unknown"))

    def test_sign_out_forgets_everything_and_stops_playback(self):
        self.sign_in()
        self.api.activate("pc:e1")
        self.assertEqual(self.api.activate("action:pocketcasts")["confirm"]["then"], "action:pc-signout")
        self.api.activate("action:pc-signout")
        self.assertFalse(pc.signed_in(self.api._pc_store))
        self.assertIsNone(self.api._pc_now)
        self.assertIn("window.gn && window.gn.podcast('stop')", self.js)
        self.assertFalse(self.api.state()["podcasts"]["signedIn"])

    def test_expired_sign_in_during_refresh_signs_out(self):
        self.sign_in()
        pc.save({"access": "x", "refresh": "dead", "expires_at": 1}, self.api._pc_store)
        self.http.routes[("POST", "/user/token")] = (401, {})
        self.api._pc_refresh()
        self.assertFalse(self.api._pc_signed)

    def test_volume_setting_is_validated(self):
        from gamenow import config
        self.assertEqual(config.settings_from({"settings": {"podcast_volume": 150}})["podcast_volume"], 80)
        self.assertEqual(config.settings_from({"settings": {"podcast_volume": 35}})["podcast_volume"], 35)



class AudioFlagTests(unittest.TestCase):
    def test_flag_added_once_and_existing_arguments_kept(self):
        from gamenow import web_app
        env = {}
        web_app.allow_audio_without_click(env)
        self.assertEqual(env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"], "--autoplay-policy=no-user-gesture-required")
        web_app.allow_audio_without_click(env)
        self.assertEqual(env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"].count("autoplay"), 1)
        env = {"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--disable-gpu"}
        web_app.allow_audio_without_click(env)
        self.assertEqual(env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"], "--disable-gpu --autoplay-policy=no-user-gesture-required")

    def test_programs_gamenow_starts_do_not_inherit_the_flag(self):
        from gamenow import win
        with mock.patch.dict(win.os.environ, {win.WEBVIEW2_ARGS: win.AUTOPLAY_FLAG}):
            self.assertNotIn(win.WEBVIEW2_ARGS, win.child_env())
        with mock.patch.dict(win.os.environ, {win.WEBVIEW2_ARGS: "--disable-gpu " + win.AUTOPLAY_FLAG}):
            self.assertEqual(win.child_env()[win.WEBVIEW2_ARGS], "--disable-gpu")


if __name__ == "__main__":
    unittest.main()
