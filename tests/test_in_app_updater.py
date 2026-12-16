"""In-app updates from GitHub releases for GameNow Obsidian Preview (issue #22, D-71).

Everything here uses fake release lists and fake executables in temporary folders. Nothing is
downloaded, started, replaced or closed: process operations are a fake (FakeOps) and the
GitHub feed is driven through a fake open_url.
"""
import hashlib
import io
import itertools
import json
import tempfile
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import launcher, preview_mode, safefetch, update_feed, update_install, update_offer, update_policy

COMMIT = "a" * 40
DAY = 86400
REPO_URL = "https://github.com/xk4l1br384/GameNow/releases/download/"


def publish(feed: Path, body: bytes, build=300, prerelease=True, breakage="", github_digest=True):
    """Add a release to a lab folder the way the build workflow publishes one."""
    tag = update_offer.tag_for(build, COMMIT)
    digest = hashlib.sha256(body).hexdigest()
    entry = update_offer.release_entry(tag, len(body), prerelease, COMMIT, digest if github_digest else "")
    (feed / tag).mkdir(parents=True, exist_ok=True)
    (feed / tag / update_offer.ASSET_NAME).write_bytes(body)
    checksum = update_offer.checksum_line(digest)
    if breakage == "bad-checksum":
        checksum = b"not a checksum"
    if breakage == "checksum-mismatch":
        entry["assets"][0]["digest"] = "sha256:" + "0" * 64
    (feed / tag / update_offer.CHECKSUM_NAME).write_bytes(checksum)
    listing = feed / "releases.json"
    releases = json.loads(listing.read_text()) if listing.exists() else []
    listing.write_text(json.dumps([entry] + [r for r in releases if r["tag_name"] != tag]))
    return update_offer.Offer("preview" if prerelease else "stable", build, tag, COMMIT, entry["published_at"],
                              update_offer.Asset(update_offer.ASSET_NAME, len(body), digest,
                                                 update_offer.download_url(tag, update_offer.ASSET_NAME)))


class ReleaseTests(unittest.TestCase):
    def entry(self, build, prerelease, **kw):
        return update_offer.release_entry(update_offer.tag_for(build, COMMIT), 10, prerelease, COMMIT, **kw)

    def test_builds_come_only_from_this_repositorys_workflow_releases(self):
        good = self.entry(30, True)
        draft = dict(self.entry(31, True), draft=True)
        other_tag = dict(self.entry(32, True), tag_name="v2.0")
        old_tag = dict(self.entry(33, True), tag_name="obsidian-preview-20123456-abcdef1")
        no_checksum = self.entry(34, True)
        no_checksum["assets"] = no_checksum["assets"][:1]
        foreign = self.entry(35, True)
        foreign["assets"][0]["browser_download_url"] = foreign["assets"][0]["browser_download_url"].replace(
            "xk4l1br384/GameNow", "someone/GameNow")
        elsewhere = self.entry(36, True)
        elsewhere["assets"][0]["browser_download_url"] = "https://example.com/GameNow-Obsidian-Preview.exe"
        http = self.entry(37, True)
        http["assets"][0]["browser_download_url"] = http["assets"][0]["browser_download_url"].replace("https", "http")
        empty = self.entry(38, True)
        empty["assets"][0]["size"] = 0
        found = update_offer.parse_releases([good, draft, other_tag, old_tag, no_checksum, foreign, elsewhere,
                                             http, empty, "junk", None])
        self.assertEqual([r.build for r in found], [30])
        self.assertEqual(found[0].commit, COMMIT)
        mixed_case = self.entry(39, True)
        mixed_case["assets"][0]["browser_download_url"] = mixed_case["assets"][0]["browser_download_url"].replace(
            "xk4l1br384/GameNow", "xk4l1br384/gamenow")
        self.assertEqual([r.build for r in update_offer.parse_releases([mixed_case])], [39])
        with self.assertRaises(update_offer.OfferError):
            update_offer.parse_releases({"message": "rate limited"})

    def test_full_releases_are_stable_and_preview_takes_the_newest_of_either(self):
        releases = update_offer.parse_releases([self.entry(40, True), self.entry(38, False), self.entry(36, False)])
        self.assertEqual(update_offer.pick(releases, "stable").build, 38)
        self.assertEqual(update_offer.pick(releases, "preview").build, 40)
        newer_stable = update_offer.parse_releases([self.entry(40, True), self.entry(41, False)])
        self.assertEqual(update_offer.pick(newer_stable, "preview").build, 41)
        self.assertIsNone(update_offer.pick(update_offer.parse_releases([self.entry(40, True)]), "stable"))
        with self.assertRaises(update_offer.OfferError):
            update_offer.pick(releases, "nightly")

    def test_checksum_file_must_be_one_line_for_the_exe(self):
        digest = "ab" * 32
        self.assertEqual(update_offer.parse_checksum(update_offer.checksum_line(digest)), digest)
        self.assertEqual(update_offer.parse_checksum(
            b"\xef\xbb\xbf" + digest.upper().encode() + b" *GameNow-Obsidian-Preview.exe\r\n"), digest)
        for bad in (b"", digest.encode(), (digest + "  other.exe").encode(), b"zz" * 32 + b"  GameNow-Obsidian-Preview.exe",
                    update_offer.checksum_line(digest) * 2, b"\xff\xfe", b"x" * 2000):
            with self.subTest(bad[:20]), self.assertRaises(update_offer.OfferError):
                update_offer.parse_checksum(bad)

    def test_github_digest_must_agree_with_the_checksum_file(self):
        digest = "ab" * 32
        release = update_offer.parse_releases([self.entry(30, True, digest=digest)])[0]
        offer = update_offer.offer(release, "preview", update_offer.checksum_line(digest))
        self.assertEqual((offer.build, offer.asset.sha256, offer.asset.size), (30, digest, 10))
        with self.assertRaises(update_offer.OfferError):
            update_offer.offer(release, "preview", update_offer.checksum_line("cd" * 32))

    def test_classify_never_downgrades_and_skips_failed_builds(self):
        self.assertEqual(update_offer.classify(30, 30), update_offer.UP_TO_DATE)
        self.assertEqual(update_offer.classify(29, 30), update_offer.UP_TO_DATE)
        self.assertEqual(update_offer.classify(31, 30), update_offer.AVAILABLE)
        self.assertEqual(update_offer.classify(31, 30, [31]), update_offer.SKIPPED)


class PolicyTests(unittest.TestCase):
    H = update_policy.INTERVAL

    def test_no_check_before_home_then_once_then_every_12_hours(self):
        policy = update_policy.CheckPolicy("stable")
        self.assertIsNone(policy.begin(0))
        policy.home_opened(10)
        ticket = policy.begin(10)
        self.assertIsNotNone(ticket)
        self.assertIsNone(policy.begin(11))          # one at a time
        self.assertTrue(policy.finish(ticket, 12))
        self.assertFalse(policy.due(12 + self.H - 1))
        self.assertTrue(policy.due(12 + self.H))
        policy.home_opened(500)                       # Home again: no extra check
        self.assertFalse(policy.due(500))

    def test_missed_intervals_give_one_check(self):
        policy = update_policy.CheckPolicy("stable")
        policy.home_opened(0)
        policy.finish(policy.begin(0), 0)
        late = 5 * self.H                             # the PC slept through four checks
        ticket = policy.begin(late)
        self.assertIsNotNone(ticket)
        policy.finish(ticket, late)
        self.assertIsNone(policy.begin(late + 1))
        self.assertFalse(policy.due(late + self.H - 1))

    def test_manual_check_runs_now_or_right_after_the_current_one(self):
        policy = update_policy.CheckPolicy("stable")
        policy.home_opened(0)
        auto = policy.begin(0)
        self.assertIsNone(policy.begin(1, manual=True))
        policy.finish(auto, 2)
        self.assertTrue(policy.take_pending())
        self.assertIsNotNone(policy.begin(3, manual=True))

    def test_channel_switch_discards_a_late_result_and_rechecks(self):
        policy = update_policy.CheckPolicy("stable")
        policy.home_opened(0)
        stale = policy.begin(0)
        self.assertTrue(policy.set_channel("preview"))
        self.assertFalse(policy.finish(stale, 1))      # stable result arrived after the switch
        self.assertTrue(policy.take_pending())
        fresh = policy.begin(1, manual=True)
        self.assertEqual(fresh.channel, "preview")
        self.assertTrue(policy.finish(fresh, 2))
        self.assertFalse(policy.set_channel("preview"))


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, length=None):
        super().__init__(body)
        self.length = str(len(body) if length is None else length)

    def getheader(self, name):
        return self.length if name == "Content-Length" else None


class FeedTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_github_is_the_feed_unless_the_lab_is_set(self):
        source = update_feed.source({})
        self.assertEqual(source.kind, "github")
        self.assertEqual(update_feed.RELEASES_URL,
                         "https://api.github.com/repos/xk4l1br384/GameNow/releases?per_page=30")
        self.assertEqual(update_feed.source({update_feed.LAB_ENV: str(self.root)}).kind, "none")  # no releases.json
        (self.root / "releases.json").write_text("[]")
        self.assertEqual(update_feed.source({update_feed.LAB_ENV: str(self.root)}).kind, "lab")
        self.assertEqual(update_feed.source({update_feed.LAB_ENV: "relative\\lab"}).kind, "none")

    def test_lab_stays_on_this_pc(self):
        for path in ("\\\\server\\share\\lab", "//server/share/lab", "\\\\?\\UNC\\server\\lab"):
            with self.subTest(path):
                self.assertEqual(update_feed.source({update_feed.LAB_ENV: path}).kind, "none")

    def test_folder_feed_reads_the_channel_release_and_its_file(self):
        feed = update_feed.FolderFeed(self.root)
        with self.assertRaises(update_feed.FeedError) as caught:
            feed.read("stable")
        self.assertEqual(caught.exception.kind, update_feed.UNAVAILABLE)
        (self.root / "releases.json").write_text("[]")
        with self.assertRaises(update_feed.FeedError) as caught:
            feed.read("stable")
        self.assertEqual(caught.exception.kind, update_feed.NO_RELEASE)
        expected = publish(self.root, b"exe", build=301, prerelease=False)
        offer = feed.read("stable")
        self.assertEqual(offer, expected)
        with feed.open_asset(offer) as f:
            self.assertEqual(f.read(), b"exe")
        publish(self.root, b"bad", build=302, breakage="bad-checksum")
        with self.assertRaises(update_offer.OfferError):
            feed.read("preview")
        self.assertEqual(feed.read("stable").build, 301)

    def github(self, answers, seen=None):
        def open_url(url, headers=None):
            if seen is not None:
                seen.append((url, headers))
            answer = answers[url]
            if isinstance(answer, Exception):
                raise answer
            return answer(), url
        return update_feed.GitHubFeed(open_url=open_url)

    def test_github_feed_reads_the_api_list_then_the_checksum(self):
        digest = hashlib.sha256(b"exe").hexdigest()
        tag = update_offer.tag_for(301, COMMIT)
        listing = json.dumps([update_offer.release_entry(tag, 3, False, COMMIT, digest)]).encode()
        checksum_url = update_offer.download_url(tag, update_offer.CHECKSUM_NAME)
        exe_url = update_offer.download_url(tag, update_offer.ASSET_NAME)
        seen = []
        feed = self.github({update_feed.RELEASES_URL: lambda: FakeResponse(listing),
                            checksum_url: lambda: FakeResponse(update_offer.checksum_line(digest)),
                            exe_url: lambda: FakeResponse(b"exe")}, seen)
        offer = feed.read("stable")
        self.assertEqual((offer.build, offer.asset.sha256, offer.asset.url), (301, digest, exe_url))
        self.assertEqual(seen[0], (update_feed.RELEASES_URL, update_feed.API_HEADERS))
        self.assertEqual(seen[1][0], checksum_url)
        with feed.open_asset(offer) as r:
            self.assertEqual(r.read(), b"exe")

    def test_github_feed_statuses(self):
        missing = safefetch.FetchError("HTTP 404")
        missing.status = 404
        limited = safefetch.FetchError("HTTP 403")
        limited.status = 403
        tag = update_offer.tag_for(301, COMMIT)
        listing = json.dumps([update_offer.release_entry(tag, 3, False, COMMIT)]).encode()
        checksum_url = update_offer.download_url(tag, update_offer.CHECKSUM_NAME)
        cases = {"no releases": ({update_feed.RELEASES_URL: lambda: FakeResponse(b"[]")}, update_feed.NO_RELEASE),
                 "repository missing": ({update_feed.RELEASES_URL: missing}, update_feed.NO_RELEASE),
                 "rate limited": ({update_feed.RELEASES_URL: limited}, update_feed.UNAVAILABLE),
                 "offline": ({update_feed.RELEASES_URL: OSError("offline")}, update_feed.UNAVAILABLE),
                 "too large": ({update_feed.RELEASES_URL: lambda: FakeResponse(
                     b" " * (update_offer.MAX_RELEASES_BYTES + 1))}, update_feed.UNAVAILABLE),
                 "checksum missing": ({update_feed.RELEASES_URL: lambda: FakeResponse(listing), checksum_url: missing},
                                      update_feed.UNAVAILABLE)}
        for name, (answers, kind) in cases.items():
            with self.subTest(name), self.assertRaises(update_feed.FeedError) as caught:
                self.github(answers).read("stable")
            self.assertEqual(caught.exception.kind, kind)
        with self.assertRaises(update_offer.OfferError):
            self.github({update_feed.RELEASES_URL: lambda: FakeResponse(b"<html>")}).read("stable")

    def test_github_feed_refuses_unsafe_answers(self):
        tag = update_offer.tag_for(301, COMMIT)
        offer = update_offer.Offer("stable", 301, tag, COMMIT, "", update_offer.Asset(
            update_offer.ASSET_NAME, 3, "ab" * 32, update_offer.download_url(tag, update_offer.ASSET_NAME)))

        def to_http(url, headers=None):
            return FakeResponse(b"exe"), "http://objects.example.invalid/x.exe"

        def wrong_length(url, headers=None):
            return FakeResponse(b"exe", length=999), url

        for name, opener in {"redirected to http": to_http, "size differs": wrong_length}.items():
            with self.subTest(name), self.assertRaises(OSError), \
                    update_feed.GitHubFeed(open_url=opener).open_asset(offer):
                pass
        with self.assertRaises(update_feed.FeedError):
            update_feed.GitHubFeed(open_url=to_http).read("stable")

    def test_default_fetch_is_https_only_on_every_hop(self):
        calls = []

        def fake_open(url, **kw):
            calls.append((url, kw))
            raise safefetch.FetchError("redirected to an address that is not allowed")

        with patch.object(safefetch, "open_url", side_effect=fake_open):
            with self.assertRaises(update_feed.FeedError):
                update_feed.GitHubFeed().read("stable")
        self.assertTrue(calls and all(kw.get("https_only") for _, kw in calls))
        with self.assertRaises(safefetch.FetchError):
            safefetch.open_url("http://api.github.com/x", https_only=True)


class FakeOps(update_install.Ops):
    """Processes as a dictionary; on_start decides what a started build does."""

    def __init__(self, alive=(), on_start=None):
        self.alive = set(alive)
        self.started = []
        self.stopped = []
        self.on_start = on_start
        self.clock = 0.0
        self._next = 1000
        self.start_times = {}

    def pid_alive(self, pid):
        return pid in self.alive

    def start(self, exe, args):
        self._next += 1
        self.started.append((Path(exe), list(args)))
        self.alive.add(self._next)
        if self.on_start:
            self.on_start(self._next, Path(exe), list(args))
        return self._next

    checked = None      # builds started through the Windows shell checks
    decline = False     # the person says no to the Windows prompt

    def start_checked(self, exe, args):
        if self.checked is None:
            self.checked = []
        self.checked.append((Path(exe), list(args)))
        if self.decline:
            raise OSError(1223, "the prompt was declined")
        return self.start(exe, args)

    def stop(self, pid):
        self.stopped.append(pid)
        self.alive.discard(pid)

    def sleep(self, seconds):
        self.clock += seconds

    def started_at(self, pid):
        return self.start_times.get(pid)

    def now(self):
        return self.clock


class InstallTests(unittest.TestCase):
    OLD, NEW = b"old build bytes", b"new build bytes!"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.updates = root / "updates"
        self.app = root / "app" / "GameNow-Obsidian-Preview.exe"
        self.app.parent.mkdir()
        self.app.write_bytes(self.OLD)
        self.feed = root / "feed"
        self.offer = publish(self.feed, self.NEW, build=301)
        self.profile = root / "GameNow-Preview" / "config.json"
        self.profile.parent.mkdir()
        self.profile.write_text('{"tiles": []}')

    def tearDown(self):
        self._tmp.cleanup()

    def opener(self):
        return lambda: update_feed.FolderFeed(self.feed).open_asset(self.offer)

    def staged(self):
        return update_install.stage(self.opener(), self.offer.asset, self.updates)

    def plan(self, app_pid=1):
        self.staged()
        token = update_install.new_token()
        update_install.write_plan(update_install.Plan(token, str(self.app), 300, 301, len(self.NEW),
                                                      hashlib.sha256(self.NEW).hexdigest(), app_pid), self.updates)
        return token

    def test_stage_reports_progress_and_keeps_only_verified_bytes(self):
        seen = []
        path = update_install.stage(self.opener(), self.offer.asset,
                                    self.updates, progress=lambda done, total: seen.append((done, total)))
        self.assertEqual(path.read_bytes(), self.NEW)
        self.assertEqual(seen[-1], (len(self.NEW), len(self.NEW)))
        self.assertEqual(self.app.read_bytes(), self.OLD)    # the running build is untouched

    def test_stage_refuses_changed_larger_and_cancelled_downloads(self):
        asset = self.feed / self.offer.tag / self.offer.asset.name
        cases = {"same size, changed bytes": self.NEW[:-1] + b"?", "larger": self.NEW + b"more",
                 "smaller": self.NEW[:-1]}
        for name, body in cases.items():
            with self.subTest(name):
                asset.write_bytes(body)
                with self.assertRaises(update_install.InstallError):
                    update_install.stage(self.opener(), self.offer.asset, self.updates)
                self.assertEqual(list(self.updates.glob("candidate*")), [])
        asset.write_bytes(self.NEW)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(update_install.Cancelled):
            update_install.stage(self.opener(), self.offer.asset, self.updates, cancel=cancel)
        self.assertEqual(list(self.updates.glob("candidate*")), [])

    def test_healthy_update_swaps_after_home_acknowledgement(self):
        token = self.plan(app_pid=7)

        def new_build(pid, exe, args):
            self.assertEqual(exe.read_bytes(), self.NEW)
            self.assertEqual(args, [update_install.TRIAL_ARG, token])
            self.assertTrue(update_install.acknowledge(token, 301, self.updates))

        ops = FakeOps(on_start=new_build)
        self.assertEqual(update_install.run_helper(self.updates, ops), "updated")
        self.assertEqual(self.app.read_bytes(), self.NEW)
        self.assertFalse((self.updates / update_install.KEEP_NAME).exists())
        self.assertFalse((self.updates / update_install.CANDIDATE_NAME).exists())
        self.assertEqual(len(ops.started), 1)
        self.assertEqual(self.profile.read_text(), '{"tiles": []}')
        state = update_install.read_state(self.updates)
        self.assertEqual(state["result"]["outcome"], "updated")
        self.assertIsNone(update_install.take_result(self.updates))   # the new build said so itself

    def test_broken_home_restores_exact_previous_bytes_once(self):
        self.plan()
        ops = FakeOps(on_start=lambda pid, exe, args: None)   # starts, never shows Home
        self.assertEqual(update_install.run_helper(self.updates, ops, trial_wait=5), "rolled-back")
        self.assertEqual(self.app.read_bytes(), self.OLD)
        self.assertEqual(len(ops.stopped), 1)
        self.assertEqual([a for _, a in ops.started], [[update_install.TRIAL_ARG, ops.started[0][1][1]], []])
        state = update_install.read_state(self.updates)
        self.assertEqual(state["failed_builds"], [301])
        self.assertEqual(update_install.take_result(self.updates)["outcome"], "rolled-back")
        self.assertIsNone(update_install.take_result(self.updates))
        self.assertEqual(self.profile.read_text(), '{"tiles": []}')

    def zone(self, path):
        z = Path(str(path) + update_install.ZONE_STREAM)
        return z.read_bytes().decode() if z.exists() else None

    def test_download_is_marked_as_from_the_internet_and_the_mark_reaches_the_installed_build(self):
        token = self.plan(app_pid=7)
        mark = self.zone(self.updates / update_install.CANDIDATE_NAME)
        self.assertIn("ZoneId=3", mark)
        self.assertIn("HostUrl=" + self.offer.asset.url, mark)
        self.assertTrue(update_install.marked_from_internet(self.updates / update_install.CANDIDATE_NAME))

        def new_build(pid, exe, args):
            self.assertEqual(self.zone(exe), mark)   # SmartScreen sees an internet download
            update_install.acknowledge(token, 301, self.updates)
        ops = FakeOps(on_start=new_build)
        self.assertEqual(update_install.run_helper(self.updates, ops), "updated")
        self.assertEqual(ops.checked, [(self.app, [update_install.TRIAL_ARG, token])])   # through the shell

    def test_without_the_internet_mark_nothing_is_installed(self):
        with patch.object(update_install, "_zone", side_effect=lambda p: Path("/nonexistent/dir/x")), \
                patch("gamenow.update_install.time.sleep"):
            with self.assertRaises(update_install.ProtectionError):
                self.staged()
        self.assertFalse((self.updates / update_install.CANDIDATE_NAME).exists())
        # A staged file whose mark went missing is kept out by the helper too.
        self.plan()
        Path(str(self.updates / update_install.CANDIDATE_NAME) + update_install.ZONE_STREAM).unlink()
        ops = FakeOps()
        self.assertEqual(update_install.run_helper(self.updates, ops), "kept")
        self.assertEqual(self.app.read_bytes(), self.OLD)
        self.assertIsNone(ops.checked)

    def test_declined_windows_prompt_restores_the_previous_build_and_its_mark(self):
        old_mark = update_install.internet_mark("https://github.com/xk4l1br384/GameNow/releases/download/old/x.exe")
        Path(str(self.app) + update_install.ZONE_STREAM).write_bytes(old_mark.encode())
        self.plan()
        ops = FakeOps()
        ops.decline = True
        self.assertEqual(update_install.run_helper(self.updates, ops), "rolled-back")
        self.assertEqual(self.app.read_bytes(), self.OLD)
        self.assertEqual(self.zone(self.app), old_mark)
        self.assertEqual(ops.started, [(self.app, [])])     # only the previous build, normally
        self.assertEqual(update_install.read_state(self.updates)["failed_builds"], [301])

    def test_a_mark_that_wont_stay_on_the_installed_build_rolls_back_without_skipping_it(self):
        self.plan()
        ops = FakeOps()
        real = update_install._write_zone

        def write(path, mark, sleep):
            if Path(path) == self.app:
                raise PermissionError("held by antivirus")
            return real(path, mark, sleep)
        with patch.object(update_install, "_write_zone", side_effect=write):
            self.assertEqual(update_install.run_helper(self.updates, ops), "rolled-back")
        self.assertEqual(self.app.read_bytes(), self.OLD)
        self.assertIsNone(ops.checked)                                    # the new build never ran
        self.assertEqual(update_install.read_state(self.updates)["failed_builds"], [])   # offered again

    def test_mark_writes_wait_out_a_brief_lock(self):
        calls = []
        real = Path.write_bytes

        def flaky(path, data):
            calls.append(path)
            if len(calls) < 3:
                raise PermissionError("held")
            return real(path, data)
        target = self.updates / "x.exe"
        self.updates.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"x")
        with patch.object(Path, "write_bytes", flaky):
            update_install.mark_from_internet(target, "https://github.com/xk4l1br384/GameNow/releases/download/t/x.exe",
                                              sleep=lambda s: None)
        self.assertTrue(update_install.marked_from_internet(target))

    def test_new_build_that_exits_is_rolled_back_without_waiting(self):
        self.plan()
        ops = FakeOps(on_start=lambda pid, exe, args: ops.alive.discard(pid) if args else None)
        self.assertEqual(update_install.run_helper(self.updates, ops, trial_wait=600), "rolled-back")
        self.assertLess(ops.clock, 5)
        self.assertEqual(self.app.read_bytes(), self.OLD)

    def test_nothing_replaced_when_gamenow_stays_open_or_the_staged_file_changed(self):
        self.plan(app_pid=7)
        ops = FakeOps(alive={7})
        self.assertEqual(update_install.run_helper(self.updates, ops, exit_wait=3), "kept")
        self.assertEqual((self.app.read_bytes(), ops.started), (self.OLD, []))

        self.plan(app_pid=7)
        (self.updates / update_install.CANDIDATE_NAME).write_bytes(self.NEW[:-1] + b"?")
        ops = FakeOps()
        self.assertEqual(update_install.run_helper(self.updates, ops), "kept")
        self.assertEqual(self.app.read_bytes(), self.OLD)
        self.assertEqual(ops.started, [(self.app, [])])        # the old build is started again

    def test_a_plan_is_followed_once(self):
        token = self.plan()
        ops = FakeOps(on_start=lambda pid, exe, args: update_install.acknowledge(token, 301, self.updates))
        update_install.run_helper(self.updates, ops)
        self.assertEqual(update_install.run_helper(self.updates, FakeOps()), "no-plan")

    def test_interrupted_trial_is_rolled_back_at_next_start(self):
        self.plan()
        # The helper swapped the file and started the trial, then died (no ack, helper gone).
        ops = FakeOps(on_start=lambda pid, exe, args: None)
        with patch.object(update_install, "_wait", side_effect=[True, False]), \
                patch.object(update_install, "_roll_back", return_value="crashed"):
            update_install.run_helper(self.updates, ops)
        self.assertEqual(self.app.read_bytes(), self.NEW)
        later = FakeOps()   # the helper pid recorded in the plan is not alive here
        self.assertEqual(update_install.recover_interrupted([], self.app, self.updates, later), "restored")
        self.assertEqual(self.app.read_bytes(), self.OLD)
        self.assertEqual(later.started[0][0], self.app)
        self.assertEqual(later.started[0][1][0], update_install.AFTER_PID_ARG)
        self.assertEqual(update_install.read_state(self.updates)["failed_builds"], [301])

    def test_interrupted_before_the_swap_only_tidies_up(self):
        self.plan()
        data = json.loads((self.updates / update_install.PLAN_NAME).read_text())
        data.update(state="waiting", helper_pid=999)
        (self.updates / update_install.PLAN_NAME).write_text(json.dumps(data))
        self.assertEqual(update_install.recover_interrupted([], self.app, self.updates, FakeOps()), "cleared")
        self.assertEqual(self.app.read_bytes(), self.OLD)
        self.assertEqual(update_install.recover_interrupted([], self.app, self.updates, FakeOps()), "none")

    def test_trial_and_live_helper_are_left_alone(self):
        token = self.plan()
        data = json.loads((self.updates / update_install.PLAN_NAME).read_text())
        data.update(state="trial", helper_pid=55)
        (self.updates / update_install.PLAN_NAME).write_text(json.dumps(data))
        self.assertEqual(update_install.recover_interrupted([], self.app, self.updates, FakeOps(alive={55})), "none")
        self.assertEqual(update_install.recover_interrupted([update_install.TRIAL_ARG, token], self.app,
                                                            self.updates, FakeOps()), "none")

    def test_interrupted_trial_that_reached_home_is_finished_not_rolled_back(self):
        token = self.plan()
        ops = FakeOps(on_start=lambda pid, exe, args: None)
        with patch.object(update_install, "_wait", side_effect=[True, False]), \
                patch.object(update_install, "_roll_back", return_value="crashed"):
            update_install.run_helper(self.updates, ops)   # the helper dies during the trial...
        update_install.acknowledge(token, 301, self.updates)  # ...after the new build showed Home
        self.assertEqual(self.app.read_bytes(), self.NEW)
        later = FakeOps()
        self.assertEqual(update_install.recover_interrupted([], self.app, self.updates, later), "cleared")
        self.assertEqual(self.app.read_bytes(), self.NEW)        # the proven build stays
        self.assertEqual(later.started, [])
        self.assertFalse((self.updates / update_install.KEEP_NAME).exists())
        self.assertEqual(list(self.updates.glob("ack-*")), [])
        state = update_install.read_state(self.updates)
        self.assertEqual((state["result"]["outcome"], state["failed_builds"]), ("updated", []))

    def test_a_reused_helper_pid_does_not_block_recovery(self):
        self.plan()
        data = json.loads((self.updates / update_install.PLAN_NAME).read_text())
        data.update(state="waiting", helper_pid=55, helper_started=1000.0)
        (self.updates / update_install.PLAN_NAME).write_text(json.dumps(data))
        same = FakeOps(alive={55})
        same.start_times[55] = 1000.0
        self.assertEqual(update_install.recover_interrupted([], self.app, self.updates, same), "none")
        reused = FakeOps(alive={55})
        reused.start_times[55] = 5000.0    # another process got the number after a reboot
        self.assertEqual(update_install.recover_interrupted([], self.app, self.updates, reused), "cleared")

    def test_helper_records_its_start_time(self):
        self.plan()
        ops = FakeOps(alive={1})
        ops.start_times[__import__("os").getpid()] = 42.0
        update_install.run_helper(self.updates, ops, exit_wait=1)
        _, data = update_install.read_plan(self.updates)
        self.assertEqual(data["helper_started"], 42.0)

    def test_leftovers_are_removed_only_when_no_update_is_under_way(self):
        self.plan()
        keep = self.updates / update_install.KEEP_NAME
        keep.write_bytes(self.OLD)
        update_install.cleanup_after_start(self.app, self.updates)    # plan is ready: keep everything
        self.assertTrue((self.updates / update_install.CANDIDATE_NAME).exists())
        self.assertTrue(keep.exists())
        data = json.loads((self.updates / update_install.PLAN_NAME).read_text())
        data["state"] = "kept"
        (self.updates / update_install.PLAN_NAME).write_text(json.dumps(data))
        (self.updates / (update_install.CANDIDATE_NAME + ".part")).write_bytes(b"x")
        update_install.cleanup_after_start(self.app, self.updates)
        for name in (update_install.CANDIDATE_NAME, update_install.CANDIDATE_NAME + ".part", update_install.KEEP_NAME):
            self.assertFalse((self.updates / name).exists(), name)

    def test_trial_token_and_acknowledgement_checks(self):
        self.assertIsNone(update_install.trial_token([update_install.TRIAL_ARG, "../../x"]))
        self.assertIsNone(update_install.trial_token([update_install.TRIAL_ARG]))
        token = update_install.new_token()
        self.assertEqual(update_install.trial_token(["x", update_install.TRIAL_ARG, token]), token)
        self.assertFalse(update_install.acknowledge("bad", 1, self.updates))
        update_install.acknowledge(token, 301, self.updates)
        self.assertTrue(update_install.acknowledged(token, 301, self.updates))
        self.assertFalse(update_install.acknowledged(token, 302, self.updates))

    def test_test_packages_keep_their_own_profile_and_channel(self):
        from gamenow import build_info
        cases = {"": ("GameNow-Preview", update_offer.STABLE),
                 "test-stable": ("GameNow-Preview-test-stable", update_offer.STABLE),
                 "test-preview": ("GameNow-Preview-test-preview", update_offer.PREVIEW),
                 "../elsewhere": ("GameNow-Preview", update_offer.STABLE)}
        for profile, (folder, channel) in cases.items():
            with self.subTest(profile), patch.object(build_info, "TEST_PROFILE", profile, create=True), \
                    patch.object(preview_mode, "ENABLED", True):
                self.assertEqual(preview_mode.app_dir().name, folder)
                self.assertEqual(update_install.read_state(self.updates)["channel"], channel)

    def test_channel_state_defaults_to_stable(self):
        self.assertEqual(update_install.read_state(self.updates)["channel"], "stable")
        update_install.write_state({"channel": "nightly", "failed_builds": [True, 3]}, self.updates)
        state = update_install.read_state(self.updates)
        self.assertEqual((state["channel"], state["failed_builds"]), ("stable", [3]))


@unittest.skipUnless(sys.platform == "win32", "Windows file system and shell")
class WindowsProtectionTests(unittest.TestCase):
    """On Windows CI: the Mark of the Web really is an NTFS stream that survives the copy the
    helper makes, and the shell-start structure has the size Windows expects."""

    def test_mark_is_a_real_stream_and_survives_a_verified_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dest = Path(tmp) / "a.exe", Path(tmp) / "b.exe"
            src.write_bytes(b"bytes")
            update_install.mark_from_internet(src, "https://github.com/xk4l1br384/GameNow/releases/download/t/x.exe")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.exe"])   # a stream, not a file
            size, sha = update_install.sha256_of(src)
            update_install._copy_verified(src, dest, size, sha, FakeOps())
            self.assertTrue(update_install.marked_from_internet(dest))

    def test_shell_execute_info_has_the_windows_size(self):
        from gamenow import win
        import ctypes
        self.assertEqual(ctypes.sizeof(win._ShellExecuteInfo), 112 if ctypes.sizeof(ctypes.c_void_p) == 8 else 60)


class SettingsFlowTests(unittest.TestCase):
    """The Settings cards and actions, through a real Api in preview mode."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.feed = root / "feed"
        self.feed.mkdir()
        (self.feed / "releases.json").write_text("[]")
        self.updates = root / "updates"
        self.patches = [patch.object(preview_mode, "ENABLED", True),
                        patch.object(update_install, "UPDATES_DIR", self.updates),
                        patch.dict("os.environ", {update_feed.LAB_ENV: str(self.feed)})]
        for p in self.patches:
            p.start()
        from gamenow.web_app import Api
        self.api = Api(config_path=root / "config.json", start_threads=False)
        self.api._run_js = lambda script: None
        self.notices = []
        self.api._notify = lambda text, glyph="": self.notices.append(text)
        self.toasts = []
        self.api._toast = self.toasts.append

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()

    def cards(self):
        return {c["id"]: c for c in self.api._section_items("settings") if c["id"].startswith("action:update")}

    def test_cards_replace_the_blocked_legacy_updater(self):
        cards = self.cards()
        self.assertEqual(set(cards), {"action:update-check", "action:update-channel"})
        order = [c["id"] for c in self.api._section_items("settings")]
        self.assertEqual(order[:2], ["action:update-check", "action:update-channel"])   # top of Settings
        self.assertEqual(cards["action:update-channel"]["subtitle"], "Stable")
        self.assertIn("test feed", cards["action:update-check"]["subtitle"])
        self.assertEqual(self.api.activate("action:update")["message"], "Unavailable in this independent build.")

    def test_check_finds_an_offer_and_update_needs_confirmation(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        card = self.cards()["action:update-check"]
        self.assertTrue(card["subtitle"].startswith("Build 5 is ready to install"))
        self.assertEqual(card["badge"], "New")
        result = self.api.activate("action:update-check")
        self.assertEqual(result["confirm"]["yes"], "Update & Restart")
        self.assertRegex(result["confirm"]["then"], r"^action:update-restart-confirm:[0-9a-f]{32}$")
        self.assertEqual(self.notices, [])    # a manual check needs no notification

    def _scheduled_update_check(self):
        self.api._upd_policy.next_due = 0
        self.api._upd_check(manual=False)

    def test_offer_change_invalidates_open_confirmation(self):
        for name, replacement in (("new build", 6), ("new asset for same build", 5),
                                  ("withdrawn", None)):
            with self.subTest(name=name):
                (self.feed / "releases.json").write_text("[]")
                publish(self.feed, b"original", prerelease=False, build=5)
                self.api._upd_check(manual=True)
                old_action = self.api.activate("action:update-check")["confirm"]["then"]
                (self.feed / "releases.json").write_text("[]")
                if replacement is not None:
                    publish(self.feed, b"modified", prerelease=False, build=replacement)
                self._scheduled_update_check()
                with patch("gamenow.services.updates.threading.Thread") as worker:
                    rejected = self.api.activate(old_action)
                    worker.assert_not_called()
                    self.assertEqual(self.api._upd_phase, "idle")
                    self.assertIn("Check for updates again", rejected["message"])
                    if replacement is not None:
                        new_prompt = self.api.activate("action:update-check")["confirm"]
                        self.assertIn(f"Build {replacement} ", new_prompt["text"])
                        self.api.activate(new_prompt["then"])
                        worker.assert_called_once()
                        self.assertEqual(worker.call_args.kwargs["args"], (self.api._upd_offer,))
                        self.api._upd_phase = "idle"

    def test_confirmation_only_authorizes_one_install_and_survives_identical_refresh(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        old_action = self.api.activate("action:update-check")["confirm"]["then"]
        action = self.api.activate("action:update-check")["confirm"]["then"]
        self.assertNotEqual(old_action, action)
        self._scheduled_update_check()
        with patch("gamenow.services.updates.threading.Thread") as worker:
            self.api.activate("action:update-restart-confirm")
            self.api.activate(old_action)
            worker.assert_not_called()
            self.api.activate(action)
            worker.assert_called_once()
            worker.return_value.start.assert_called_once()
            self.assertEqual(worker.call_args.kwargs["args"], (self.api._upd_offer,))
            self.api._upd_phase = "idle"  # The mocked worker stopped without changing the offer.
            self.api.activate(action)
            worker.assert_called_once()

    def test_channel_round_trip_cannot_restore_old_confirmation(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        old_action = self.api.activate("action:update-check")["confirm"]["then"]
        with patch.object(self.api, "_upd_start_check"):
            self.api.activate("action:update-channel")
            self.api.activate("action:update-channel")
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_offer.channel, "stable")
        with patch("gamenow.services.updates.threading.Thread") as worker:
            self.api.activate(old_action)
            worker.assert_not_called()

    def test_automatic_check_announces_once_and_installs_nothing(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_policy.home_opened(0)
        self.api._upd_check(manual=False)
        self.api._upd_policy.next_due = 0
        self.api._upd_check(manual=False)
        self.assertEqual(len(self.notices), 1)
        self.assertEqual(self.api._upd_phase, "idle")
        self.assertFalse((self.updates / update_install.CANDIDATE_NAME).exists())

    def test_statuses_for_each_outcome(self):
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "No Stable release yet")
        publish(self.feed, b"x", build=12)                        # a pre-release is Preview only
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "No Stable release yet")
        publish(self.feed, b"x", prerelease=False, build=10)
        # BUILD_NUMBER is 0 in a source run, so pin it for "up to date".
        with patch("gamenow.services.updates.BUILD_NUMBER", 10):
            self.api._upd_check(manual=True)
            self.assertEqual(self.api._upd_status, "You're up to date")
        publish(self.feed, b"x", prerelease=False, build=50, breakage="bad-checksum")
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: the release's checksum file isn't valid")
        publish(self.feed, b"x", prerelease=False, build=51, breakage="checksum-mismatch")
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: the release's checksum file isn't valid")
        tag = update_offer.tag_for(51, COMMIT)
        (self.feed / tag / update_offer.CHECKSUM_NAME).unlink()
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update feed unavailable")
        self.assertIsNone(self.api._upd_offer)
        self.api._upd_failed.append(52)
        publish(self.feed, b"y", prerelease=False, build=52)
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "You're up to date")    # failed here before: skipped

    def test_channel_switch_saves_clears_the_offer_and_rechecks(self):
        publish(self.feed, b"stable", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.assertIsNotNone(self.api._upd_offer)
        with patch.object(self.api, "_upd_start_check") as recheck:
            self.api.activate("action:update-channel")
        recheck.assert_called_once_with(manual=True)
        self.assertIsNone(self.api._upd_offer)
        self.assertEqual(self.cards()["action:update-channel"]["subtitle"], "Preview")
        self.assertEqual(update_install.read_state()["channel"], "preview")

    def test_install_in_a_source_run_stages_but_never_restarts(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        with patch.object(self.api, "request_exit") as exit_:
            self.api._upd_phase = "downloading"
            self.api._upd_install(self.api._upd_offer)
        exit_.assert_not_called()
        self.assertEqual(self.api._upd_phase, "idle")
        self.assertIn("source run", self.toasts[-1])

    def test_install_waits_for_a_running_game_and_can_be_cancelled(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api.hidden = True     # a game GameNow started is in front
        self.api._upd_phase = "downloading"
        with patch("gamenow.services.updates.time.sleep",
                   side_effect=lambda s: self.api.activate("action:update-cancel")), \
                patch.object(self.api, "request_exit") as exit_:
            self.api._upd_install(self.api._upd_offer)
        exit_.assert_not_called()
        self.assertEqual(self.toasts[-1], "Update cancelled.")
        self.assertFalse((self.updates / update_install.CANDIDATE_NAME).exists())

    def _launch_hades_then_return_home(self):
        """Start a game from GameNow, then come back to Home without quitting it."""
        self.api.add_tile("program", r"C:\Games\Hades\Hades.exe", "Hades")
        hades = next(t for t in self.api.tiles if t.name == "Hades")
        with patch.object(launcher, "running_pids", return_value=[]), \
                patch.object(launcher, "launch", return_value=(lambda: True, 20.0)):
            self.api.activate(hades.id)
        self.api._restore()   # the player returned to GameNow; Hades still runs
        self.assertIsNone(self.api.watch)
        self.assertFalse(self.api.hidden)
        return hades

    def _install_packaged(self, running_pids, sleep=None):
        """Run Update & Restart as the packaged build. Returns (helper starts, exits, events)."""
        exe = Path(self._tmp.name) / "GameNow-Obsidian-Preview.exe"
        exe.write_bytes(b"current")
        events = []

        def pids(tile):
            result = running_pids()
            events.append(("pids", bool(result)))
            return result

        def exit_():
            events.append(("exit", None))
            self.api._shutdown.set()
        with patch.object(update_install, "is_frozen", return_value=True), \
                patch("gamenow.services.updates.sys.executable", str(exe)), \
                patch("gamenow.services.updates.AFTER_GAME_GRACE", 0.0), \
                patch("gamenow.services.updates.GONE_CONFIRM", 0.0), \
                patch.object(update_install, "start_helper") as start, \
                patch("gamenow.services.updates.time.sleep", side_effect=sleep), \
                patch.object(launcher, "running_pids", side_effect=pids), \
                patch.object(self.api, "request_exit", side_effect=exit_) as exit_mock:
            self.api._upd_install(self.api._upd_offer)
        return start.call_count, exit_mock.call_count, events

    def test_game_still_running_after_home_holds_the_restart_until_it_quits(self):
        # Dotto's Windows test at 6507301: Hades launched, GameNow brought back without quitting
        # it, update confirmed, and GameNow restarted with Hades still running.
        self._launch_hades_then_return_home()
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "downloading"
        answers = itertools.chain([[4242]] * 4, itertools.repeat([]))   # runs a while, then the player quits
        statuses = []
        real = self.api._upd_set_status
        self.api._upd_set_status = lambda text: (statuses.append(text), real(text))
        starts, exits, events = self._install_packaged(lambda: next(answers))
        self.assertEqual((starts, exits), (1, 1))   # exactly one restart
        self.assertIn("Waiting for Hades to close", statuses)
        exit_at = events.index(("exit", None))
        self.assertEqual(events[:4], [("pids", True)] * 4)
        self.assertEqual(events[exit_at - 1], ("pids", False))   # only after Hades verifiably quit
        self.assertEqual(self.api._upd_games, {})

    def test_waiting_on_a_game_can_be_cancelled(self):
        self._launch_hades_then_return_home()
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "downloading"
        starts, exits, _ = self._install_packaged(
            lambda: [4242], sleep=lambda s: self.api.activate("action:update-cancel"))
        self.assertEqual((starts, exits), (0, 0))
        self.assertEqual(self.toasts[-1], "Update cancelled.")
        self.assertEqual(self.api._upd_phase, "idle")
        self.assertIn("Hades", [t.tile.name for t in self.api._upd_games.values()])   # still followed

    def test_unsure_about_a_game_means_wait(self):
        self._launch_hades_then_return_home()
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "downloading"
        calls = []

        def broken():
            calls.append(1)
            if len(calls) > 3:
                self.api._upd_cancel.set()
            raise PermissionError("access denied")
        starts, exits, _ = self._install_packaged(broken)
        self.assertEqual((starts, exits), (0, 0))   # never restarted while it couldn't tell

    def test_a_game_gamenow_cannot_check_waits_until_the_player_cancels(self):
        self._launch_hades_then_return_home()
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "downloading"
        statuses = []
        real = self.api._upd_set_status
        self.api._upd_set_status = lambda text: (statuses.append(text), real(text))
        with patch.object(launcher, "identifiable", return_value=False):
            starts, exits, _ = self._install_packaged(
                lambda: [], sleep=lambda s: self.api.activate("action:update-cancel"))
            self.assertEqual((starts, exits), (0, 0))
            self.assertTrue(any("can't check" in text for text in statuses))
            # Cancelling is the player's word that it's closed: the next update goes ahead.
            self.api._upd_cancel.clear()
            self.api._upd_phase = "downloading"
            starts, exits, _ = self._install_packaged(lambda: [])
        self.assertEqual((starts, exits), (1, 1))

    def test_a_game_counts_as_closed_only_after_it_was_seen_and_stayed_gone(self):
        self._launch_hades_then_return_home()
        item = next(iter(self.api._upd_games.values()))
        t = item.since
        with patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api._upd_game_state(item, t + 10), "running")    # still starting
            self.assertEqual(self.api._upd_game_state(item, t + 121), "unsure")    # never found: wait
        with patch.object(launcher, "running_pids", return_value=[4242]):
            self.assertEqual(self.api._upd_game_state(item, t + 130), "running")
        with patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api._upd_game_state(item, t + 132), "running")   # gone just now
        with patch.object(launcher, "running_pids", return_value=[4243]):          # relaunched itself
            self.assertEqual(self.api._upd_game_state(item, t + 135), "running")
        with patch.object(launcher, "running_pids", return_value=[]):
            self.assertEqual(self.api._upd_game_state(item, t + 140), "running")
            self.assertEqual(self.api._upd_game_state(item, t + 156), "closed")    # gone 16 s

    def test_nothing_starts_while_gamenow_restarts_and_a_late_start_is_waited_for(self):
        hades = self._launch_hades_then_return_home()
        self.api._upd_games.clear()
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "restarting"
        self.assertIn("restarting", self.api.activate(hades.id)["message"])
        # A game that started in the moment before the restart is caught by the last look.
        self.api._upd_phase = "downloading"
        looks = []
        real = self.api._upd_busy

        def busy():
            looks.append(self.api._upd_phase)
            if self.api._upd_phase == "restarting" and looks.count("restarting") == 1:
                self.api._upd_track_game(hades, seen=True)
            return real()
        self.api._upd_busy = busy
        answers = itertools.chain([[4242]] * 3, itertools.repeat([]))
        starts, exits, _ = self._install_packaged(lambda: next(answers))
        self.assertEqual((starts, exits), (1, 1))
        self.assertGreaterEqual(looks.count("restarting"), 2)   # waited, then looked again

    def test_restart_waits_while_a_game_launch_is_still_being_prepared(self):
        self.api.add_tile("program", r"C:\Games\Hades\Hades.exe", "Hades")
        hades = next(t for t in self.api.tiles if t.name == "Hades")
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)

        def poll(_seconds):
            self.assertEqual(self.api._upd_phase, "waiting-game")
            self.assertIn("Waiting for", self.api._upd_status)
            self.api.activate("action:update-cancel")

        def look_up_running_game(tile):
            # Run the updater in the middle of a real activation, before the game
            # has a watch or process record. The worker must still see it as busy.
            self.assertIsNone(self.api.watch)
            self.assertFalse(self.api._upd_games)
            starts, exits, _ = self._install_packaged(lambda: [], sleep=poll)
            self.assertEqual((starts, exits), (0, 0))
            self.assertEqual(self.toasts[-1], "Update cancelled.")
            return False

        self.api._upd_phase = "downloading"
        with patch.object(self.api, "_switch_to_running", side_effect=look_up_running_game), \
                patch.object(launcher, "launch", return_value=(lambda: True, 20.0)) as launch:
            self.assertEqual(self.api.activate(hades.id)["splash"], "Hades")
        launch.assert_called_once()

    def test_item_resolved_after_restart_reservation_cannot_launch(self):
        self.api.add_tile("program", r"C:\Games\Hades\Hades.exe", "Hades")
        hades = next(t for t in self.api.tiles if t.name == "Hades")
        visible = self.api._visible_tiles()
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)

        def resolve_tiles():
            # The activation's initial phase check has passed. Let the updater
            # reach handoff before the activation finishes resolving the tile.
            starts, exits, _ = self._install_packaged(lambda: [])
            self.assertEqual((starts, exits), (1, 1))
            return visible

        self.api._upd_phase = "downloading"
        with patch.object(self.api, "_visible_tiles", side_effect=resolve_tiles), \
                patch.object(launcher, "launch", return_value=(lambda: True, 20.0)) as launch:
            reply = self.api.activate(hades.id)
        launch.assert_not_called()
        self.assertIn("restarting", reply["message"])

    def test_test_packages_install_only_from_the_lab(self):
        from gamenow import build_info
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "downloading"
        self.api._upd_source = update_feed.Source("github", self.api._upd_source.feed, "")
        with patch.object(build_info, "TEST_PROFILE", "test-stable", create=True):
            starts, exits, _ = self._install_packaged(lambda: [])
        self.assertEqual((starts, exits), (0, 0))
        self.assertIn("test feed", self.toasts[-1])

    def test_no_internet_mark_means_no_install(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "downloading"
        with patch.object(update_install, "mark_from_internet",
                          side_effect=update_install.ProtectionError("no streams on this drive")), \
                patch.object(self.api, "request_exit") as exit_:
            self.api._upd_install(self.api._upd_offer)
        exit_.assert_not_called()
        self.assertIn("download protection", self.api._upd_status)
        self.assertIn("won't install", self.toasts[-1])
        self.assertFalse((self.updates / update_install.CANDIDATE_NAME).exists())

    def test_packaged_build_hands_over_to_the_helper_and_closes(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        self.api._upd_phase = "downloading"
        exe = Path(self._tmp.name) / "GameNow-Obsidian-Preview.exe"
        exe.write_bytes(b"current")
        with patch.object(update_install, "is_frozen", return_value=True), \
                patch("gamenow.services.updates.sys.executable", str(exe)), \
                patch.object(update_install, "start_helper") as start, \
                patch("gamenow.services.updates.time.sleep"), \
                patch.object(self.api, "request_exit", side_effect=self.api._shutdown.set) as exit_:
            self.api._upd_install(self.api._upd_offer)
        start.assert_called_once()
        exit_.assert_called_once()
        plan, _ = update_install.read_plan()
        self.assertEqual((plan.build, plan.target, plan.size), (5, str(exe), 3))
        self.assertEqual((self.updates / update_install.HELPER_NAME).read_bytes(), b"current")
        self.assertEqual((self.updates / update_install.CANDIDATE_NAME).read_bytes(), b"new")

    def test_install_reads_the_manifest_again_and_stops_if_it_changed(self):
        publish(self.feed, b"new", prerelease=False, build=5)
        self.api._upd_check(manual=True)
        offer = self.api._upd_offer
        cases = {"withdrawn": lambda: (self.feed / "releases.json").write_text("[]"),
                 "replaced": lambda: publish(self.feed, b"newer", prerelease=False, build=6),
                 "file changed": lambda: publish(self.feed, b"changed", prerelease=False, build=5),
                 "moved to pre-release": lambda: publish(self.feed, b"new", build=5)}
        for name, change in cases.items():
            with self.subTest(name):
                (self.feed / "releases.json").write_text("[]")
                publish(self.feed, b"new", prerelease=False, build=5)
                change()
                self.api._upd_phase = "downloading"
                with patch.object(update_install, "stage") as stage:
                    self.api._upd_install(offer)
                stage.assert_not_called()
                self.assertEqual(self.api._upd_phase, "idle")
                self.assertFalse((self.updates / update_install.CANDIDATE_NAME).exists())

    def test_a_kept_update_is_announced(self):
        update_install.record_result(self.updates, "kept", 9, 8, failed=False)
        with patch.object(self.api, "_upd_available", return_value=False):
            self.api._upd_after_start()
        self.assertTrue(any("stayed on build 8" in n for n in self.notices))

    def test_home_ready_acknowledges_only_a_trial(self):
        self.api.activate("action:home-ready")
        self.assertEqual(list(self.updates.glob("ack-*")) if self.updates.exists() else [], [])
        token = update_install.new_token()
        self.api._upd_trial = token
        self.api.activate("action:home-ready")
        self.api.activate("action:home-ready")
        self.assertTrue(update_install.acknowledged(token, 0))
        self.assertEqual(len(self.toasts), 1)

    def test_preview_channel_also_gets_a_newer_full_release(self):
        publish(self.feed, b"p", build=7)
        publish(self.feed, b"s", prerelease=False, build=6)
        with patch.object(self.api, "_upd_start_check"):
            self.api.activate("action:update-channel")  # Preview
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_offer.build, 7)
        publish(self.feed, b"s2", prerelease=False, build=8)
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_offer.build, 8)

    def test_without_the_lab_a_packaged_build_reads_github(self):
        with patch.dict("os.environ", {update_feed.LAB_ENV: ""}):
            from gamenow.web_app import Api
            api = Api(config_path=Path(self._tmp.name) / "other.json", start_threads=False)
        self.assertEqual(api._upd_source.kind, "github")
        card = {c["id"]: c for c in api._section_items("settings")}["action:update-check"]
        self.assertEqual(card["subtitle"], "Not checked yet")
        listing = json.dumps([update_offer.release_entry(update_offer.tag_for(5, COMMIT), 3, False, COMMIT)])
        checksum = update_offer.checksum_line("ab" * 32)
        answers = {update_feed.RELEASES_URL: listing.encode(),
                   update_offer.download_url(update_offer.tag_for(5, COMMIT), update_offer.CHECKSUM_NAME): checksum}
        api._upd_source = update_feed.Source("github", update_feed.GitHubFeed(
            open_url=lambda url, headers=None: (FakeResponse(answers[url]), url)), "")
        self.assertEqual(api._upd_query("stable")[0], "Build 5 is ready to install")
