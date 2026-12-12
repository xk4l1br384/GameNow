"""Signed in-app updates for GameNow Obsidian Preview (issue #22, D-71).

Everything here uses throwaway test keys and fake executables in temporary folders. Nothing
is downloaded, started, replaced or closed: process operations are a fake (FakeOps) and the
https feed is driven through a fake open_url.
"""
import hashlib
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import preview_mode, safefetch, update_feed, update_install, update_offer, update_policy

STABLE_SEED = bytes(range(32))           # test keys; never used for anything real
PREVIEW_SEED = bytes(range(32, 64))
OTHER_SEED = bytes(range(64, 96))
SEEDS = {"stable": STABLE_SEED, "preview": PREVIEW_SEED}
KEY_IDS = {"stable": "lab-stable-1", "preview": "lab-preview-1"}
KEYS = {c: {KEY_IDS[c]: update_offer.public_key(SEEDS[c])} for c in SEEDS}
COMMIT = "a" * 40
DAY = 86400


def utc(when):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(when))


def make_offer(body: bytes, channel="preview", build=300, seed=None, key_id=None, size=None, digest=None,
               published=None, expires=None, url=update_offer.ASSET_NAME):
    now = time.time()
    meta = update_offer.metadata_bytes(channel, build, COMMIT, utc(now - 60 if published is None else published),
                                       utc(now + 30 * DAY if expires is None else expires),
                                       len(body) if size is None else size,
                                       hashlib.sha256(body).hexdigest() if digest is None else digest, url)
    return meta, update_offer.sign_offer(SEEDS[channel] if seed is None else seed,
                                         KEY_IDS[channel] if key_id is None else key_id, meta)


def write_manifest(feed: Path, folder_channel: str, meta: bytes, sig: bytes):
    folder = feed / folder_channel
    folder.mkdir(parents=True, exist_ok=True)
    (folder / update_offer.MANIFEST_NAME).write_bytes(meta)
    (folder / update_offer.SIGNATURE_NAME).write_bytes(sig)


def publish(feed: Path, body: bytes, **kw):
    channel = kw.get("channel", "preview")
    meta, sig = make_offer(body, **kw)
    write_manifest(feed, channel, meta, sig)
    (feed / channel / update_offer.ASSET_NAME).write_bytes(body)
    return update_offer.verify(meta, sig, KEYS[channel])


def lab_json(feed: Path) -> str:
    return json.dumps({"feed": str(feed), "keys": {c: {k: v.hex() for k, v in KEYS[c].items()} for c in KEYS}})


class SignatureTests(unittest.TestCase):
    """The maintained library (cryptography) does the Ed25519 work; these pin the behaviour."""
    # RFC 8032 section 7.1, test 2.
    SEED = "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb"
    PUB = "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c"
    SIG = ("92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
           "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")

    def test_rfc_8032_vector(self):
        seed = bytes.fromhex(self.SEED)
        self.assertEqual(update_offer.public_key(seed).hex(), self.PUB)
        sig = json.loads(update_offer.sign_offer(seed, "k", b"\x72"))["sig"]
        self.assertEqual(__import__("base64").b64decode(sig).hex(), self.SIG)

    def test_malleable_and_malformed_signatures_are_refused(self):
        meta, sig = make_offer(b"x", channel="stable")
        raw = __import__("base64").b64decode(json.loads(sig)["sig"])
        order = 2 ** 252 + 27742317777372353535851937790883648493
        high_s = raw[:32] + (int.from_bytes(raw[32:], "little") + order).to_bytes(32, "little")
        for name, bad in {"S above the group order": high_s, "short": raw[:63], "long": raw + b"\0"}.items():
            doc = json.dumps({"key": "lab-stable-1", "sig": __import__("base64").b64encode(bad).decode()}).encode()
            with self.subTest(name), self.assertRaises(update_offer.OfferError) as caught:
                update_offer.verify(meta, doc, KEYS["stable"])
            self.assertEqual(caught.exception.kind, update_offer.BAD_SIGNATURE)

    def test_public_keys_must_be_well_formed(self):
        self.assertEqual(update_offer.parse_public_key(self.PUB.upper()), bytes.fromhex(self.PUB))
        for bad in ("", "zz", self.PUB[:62], self.PUB + "00"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                update_offer.parse_public_key(bad)


class OfferTests(unittest.TestCase):
    def test_valid_manifest_binds_channel_build_bytes_and_expiry(self):
        meta, sig = make_offer(b"new build")
        offer = update_offer.verify(meta, sig, KEYS["preview"])
        self.assertEqual((offer.channel, offer.build, offer.key_id), ("preview", 300, "lab-preview-1"))
        self.assertEqual(offer.asset.size, 9)
        self.assertEqual(offer.asset.sha256, hashlib.sha256(b"new build").hexdigest())
        self.assertEqual(offer.asset.url, update_offer.ASSET_NAME)
        self.assertTrue(offer.expires.endswith("Z"))

    def test_signature_failures_fail_closed(self):
        meta, sig = make_offer(b"x")
        cases = {
            "no trusted keys": (meta, sig, {}),
            "manifest changed after signing": (meta.replace(b"300", b"301"), sig, KEYS["preview"]),
            "signed by an untrusted key": make_offer(b"x", seed=OTHER_SEED) + (KEYS["preview"],),
            "unknown key id": make_offer(b"x", key_id="lab-other") + (KEYS["preview"],),
            "signed with the Stable key, checked as Preview": make_offer(b"x", seed=STABLE_SEED,
                                                                          key_id="lab-stable-1") + (KEYS["preview"],),
            "signature file not JSON": (meta, b"not json", KEYS["preview"]),
            "signature not base64": (meta, b'{"key": "lab-preview-1", "sig": "!!"}', KEYS["preview"]),
            "empty signature file": (meta, b"", KEYS["preview"]),
        }
        for name, (m, s, keys) in cases.items():
            with self.subTest(name), self.assertRaises(update_offer.OfferError) as caught:
                update_offer.verify(m, s, keys)
            self.assertEqual(caught.exception.kind, update_offer.BAD_SIGNATURE, name)

    def test_signed_but_invalid_manifests_are_refused(self):
        now = time.time()
        good = json.loads(make_offer(b"12345")[0])
        asset = good["asset"]
        changes = {
            "older schema": {"schema": 0},
            "newer schema": {"schema": 2},
            "boolean schema": {"schema": True},
            "other product": {"product": "GameNow"},
            "unknown channel": {"channel": "nightly"},
            "zero build": {"build": 0},
            "string build": {"build": "300"},
            "short commit": {"commit": "abc1234"},
            "local time": {"published": "2026-12-12 15:40"},
            "no expiry": {"expires": None},
            "expires before published": {"expires": utc(now - 3600)},
            "valid for more than 90 days": {"expires": utc(now + 91 * DAY)},
            "extra field": {"mirror": "https://example.invalid/x.exe"},
            "other asset name": {"asset": {**asset, "name": "GameNow.exe"}},
            "zero size": {"asset": {**asset, "size": 0}},
            "md5 digest": {"asset": {**asset, "sha256": "b" * 32}},
            "http address": {"asset": {**asset, "url": "http://example.invalid/x.exe"}},
            "address with a user name": {"asset": {**asset, "url": "https://me@example.invalid/x.exe"}},
            "relative path": {"asset": {**asset, "url": "../GameNow-Obsidian-Preview.exe"}},
            "no address": {"asset": {k: v for k, v in asset.items() if k != "url"}},
        }
        for name, change in changes.items():
            doc = {**good, **change}
            meta = json.dumps(doc).encode()
            with self.subTest(name), self.assertRaises(update_offer.OfferError) as caught:
                update_offer.verify(meta, update_offer.sign_offer(PREVIEW_SEED, "lab-preview-1", meta), KEYS["preview"])
            self.assertEqual(caught.exception.kind, update_offer.INVALID, name)

    def test_classify_channel_expiry_order_and_failed_builds(self):
        offer = update_offer.verify(*make_offer(b"x", channel="preview", build=300), KEYS["preview"])
        self.assertEqual(update_offer.classify(offer, "preview", 299), update_offer.AVAILABLE)
        self.assertEqual(update_offer.classify(offer, "preview", 300), update_offer.UP_TO_DATE)
        # Replay of an older validly signed manifest is never an update.
        self.assertEqual(update_offer.classify(offer, "preview", 310), update_offer.UP_TO_DATE)
        self.assertEqual(update_offer.classify(offer, "preview", 299, [300]), update_offer.SKIPPED)
        with self.assertRaises(update_offer.OfferError) as caught:
            update_offer.classify(offer, "stable", 299)   # never a fallback to another channel
        self.assertEqual(caught.exception.kind, update_offer.WRONG_CHANNEL)
        # An expired manifest no longer says what is current: refused, even when up to date.
        later = time.time() + 31 * DAY
        for installed in (299, 300):
            with self.subTest(installed=installed), self.assertRaises(update_offer.OfferError) as caught:
                update_offer.classify(offer, "preview", installed, now=later)
            self.assertEqual(caught.exception.kind, update_offer.EXPIRED)
        # Switching to Stable never downgrades a newer preview: one build order for both.
        stable = update_offer.verify(*make_offer(b"x", channel="stable", build=280), KEYS["stable"])
        self.assertEqual(update_offer.classify(stable, "stable", 300), update_offer.UP_TO_DATE)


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
        self.feed = self.root / "feed"
        self.feed.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def write_lab(self, keys=None, feed=None):
        doc = json.loads(lab_json(feed or self.feed))
        if keys is not None:
            doc["keys"] = keys
        (self.root / "lab.json").write_text(json.dumps(doc))
        return {update_feed.LAB_ENV: str(self.root)}

    def test_off_without_the_lab_and_no_production_keys_or_feeds(self):
        self.assertEqual(update_feed.PRODUCTION_KEYS, {"stable": {}, "preview": {}})
        self.assertEqual(update_feed.PRODUCTION_FEEDS, {"stable": "", "preview": ""})
        self.assertFalse(update_feed.any_production_trust())
        source = update_feed.source({})
        self.assertEqual(source.kind, "none")
        self.assertIn("aren't set up", source.reason)

    def test_lab_turns_on_with_valid_per_channel_keys_only(self):
        source = update_feed.source(self.write_lab())
        self.assertEqual((source.kind, source.feed.folder), ("lab", self.feed))
        self.assertEqual({c: dict(k) for c, k in source.keys.items()}, KEYS)
        stable_hex = KEYS["stable"]["lab-stable-1"].hex()
        bad = {
            "no keys": {},
            "flat key list (old format)": {"lab-test-1": stable_hex},
            "not a lab key id": {"stable": {"release-1": stable_hex}},
            "malformed key": {"stable": {"lab-stable-1": "zz"}},
            "one key for both channels": {"stable": {"lab-a": stable_hex}, "preview": {"lab-b": stable_hex}},
            "same id in both channels": {"stable": {"lab-a": stable_hex},
                                         "preview": {"lab-a": KEYS["preview"]["lab-preview-1"].hex()}},
            "unknown channel": {"stable": {"lab-a": stable_hex}, "nightly": {"lab-n": OTHER_SEED.hex()}},
        }
        for name, keys in bad.items():
            with self.subTest(name):
                self.assertEqual(update_feed.source(self.write_lab(keys)).kind, "none")
        self.assertEqual(update_feed.source(self.write_lab(feed=self.root / "missing")).kind, "none")
        self.assertEqual(update_feed.source({update_feed.LAB_ENV: str(self.root / "nowhere")}).kind, "none")
        # One channel only is allowed: the other simply has no keys.
        only = update_feed.source(self.write_lab({"preview": {"lab-p": KEYS["preview"]["lab-preview-1"].hex()}}))
        self.assertEqual((only.kind, dict(only.keys.get("stable", {}))), ("lab", {}))

    def test_lab_never_replaces_real_keys_and_stays_on_this_pc(self):
        env = self.write_lab()
        real = {"stable": {"stable-1": update_offer.public_key(OTHER_SEED)}, "preview": {}}
        with patch.object(update_feed, "PRODUCTION_KEYS", real):
            self.assertTrue(update_feed.any_production_trust())
            source = update_feed.source(env)
            self.assertNotEqual(source.kind, "lab")
            self.assertEqual(source.keys, {})
        for path in ("\\\\server\\share\\lab", "//server/share/lab", "\\\\?\\UNC\\server\\lab"):
            with self.subTest(path):
                self.assertEqual(update_feed.source({update_feed.LAB_ENV: path}).kind, "none")
        doc = json.loads(lab_json(self.feed))
        doc["feed"] = "\\\\server\\share\\feed"
        (self.root / "lab.json").write_text(json.dumps(doc))
        self.assertEqual(update_feed.source(env).kind, "none")

    def test_folder_feed_reports_no_release_apart_from_unavailable(self):
        feed = update_feed.FolderFeed(self.feed)
        with self.assertRaises(update_feed.FeedError) as caught:
            feed.read("stable")
        self.assertEqual(caught.exception.kind, update_feed.NO_RELEASE)
        with self.assertRaises(update_feed.FeedError) as caught:
            update_feed.FolderFeed(self.root / "gone").read("stable")
        self.assertEqual(caught.exception.kind, update_feed.UNAVAILABLE)
        offer = publish(self.feed, b"exe")
        meta, sig = feed.read("preview")
        self.assertEqual(update_offer.verify(meta, sig, KEYS["preview"]).build, 300)
        with feed.open_asset(offer) as f:
            self.assertEqual(f.read(), b"exe")
        remote = offer._replace(asset=offer.asset._replace(url="https://example.invalid/x.exe"))
        with self.assertRaises(OSError), feed.open_asset(remote):
            pass

    def test_https_feed_reads_each_channel_from_its_own_address(self):
        meta, sig = make_offer(b"exe", channel="stable", url="https://dl.example.invalid/s/GameNow.exe")
        served = {"https://feeds.example.invalid/stable/manifest.json": meta,
                  "https://feeds.example.invalid/stable/manifest.sig": sig,
                  "https://dl.example.invalid/s/GameNow.exe": b"exe"}
        asked = []

        def open_url(url):
            asked.append(url)
            if url not in served:
                error = safefetch.FetchError("HTTP 404")
                error.status = 404
                raise error
            return FakeResponse(served[url]), url

        feed = update_feed.HttpsFeed({"stable": "https://feeds.example.invalid/stable/manifest.json",
                                      "preview": ""}, open_url=open_url)
        self.assertEqual(feed.read("stable"), (meta, sig))
        offer = update_offer.verify(meta, sig, KEYS["stable"])
        with feed.open_asset(offer) as r:
            self.assertEqual(r.read(), b"exe")
        with self.assertRaises(update_feed.FeedError) as caught:
            feed.read("preview")                       # no address for this channel in the build
        self.assertEqual(caught.exception.kind, update_feed.NO_RELEASE)
        served.pop("https://feeds.example.invalid/stable/manifest.json")
        with self.assertRaises(update_feed.FeedError) as caught:
            feed.read("stable")                        # 404: nothing published
        self.assertEqual(caught.exception.kind, update_feed.NO_RELEASE)
        self.assertNotIn("https://feeds.example.invalid/preview/manifest.json", asked)

    def test_https_feed_refuses_unsafe_answers(self):
        meta, sig = make_offer(b"exe", channel="stable", url="https://dl.example.invalid/x.exe")
        offer = update_offer.verify(meta, sig, KEYS["stable"])

        def failing(url):
            raise safefetch.FetchError("the address is not allowed")   # e.g. a home-network address

        def to_http(url):
            return FakeResponse(b"x"), "http://dl.example.invalid/x.exe"

        def big(url):
            return FakeResponse(b"x" * (update_offer.MAX_METADATA_BYTES + 1)), url

        def wrong_length(url):
            return FakeResponse(b"exe", length=999), url

        feeds = {"stable": "https://feeds.example.invalid/stable/manifest.json"}
        for name, opener in {"refused address": failing, "redirected to http": to_http, "too large": big}.items():
            with self.subTest(name), self.assertRaises(update_feed.FeedError) as caught:
                update_feed.HttpsFeed(feeds, open_url=opener).read("stable")
            self.assertEqual(caught.exception.kind, update_feed.UNAVAILABLE)
        for name, opener in {"redirected to http": to_http, "size differs": wrong_length}.items():
            with self.subTest(name), self.assertRaises(OSError), \
                    update_feed.HttpsFeed(feeds, open_url=opener).open_asset(offer):
                pass
        with self.assertRaises(update_feed.FeedError):
            update_feed.HttpsFeed({"stable": "http://feeds.example.invalid/m.json"},
                                  open_url=lambda u: (FakeResponse(meta), u)).read("stable")

    def test_default_fetch_refuses_an_http_hop_before_following_it(self):
        calls = []

        def fake_open(url, **kw):
            calls.append((url, kw))
            raise safefetch.FetchError("redirected to an address that is not allowed")

        with patch.object(safefetch, "open_url", side_effect=fake_open):
            with self.assertRaises(update_feed.FeedError):
                update_feed.HttpsFeed({"stable": "https://feeds.example.invalid/stable/manifest.json"}).read("stable")
        self.assertTrue(calls and all(kw.get("https_only") for _, kw in calls))
        with self.assertRaises(safefetch.FetchError):
            safefetch.open_url("http://feeds.example.invalid/m.json", https_only=True)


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
        asset = self.feed / self.offer.channel / self.offer.asset.name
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

    def test_channel_state_defaults_to_stable(self):
        self.assertEqual(update_install.read_state(self.updates)["channel"], "stable")
        update_install.write_state({"channel": "nightly", "failed_builds": [True, 3]}, self.updates)
        state = update_install.read_state(self.updates)
        self.assertEqual((state["channel"], state["failed_builds"]), ("stable", [3]))


class SettingsFlowTests(unittest.TestCase):
    """The Settings cards and actions, through a real Api in preview mode."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.feed = root / "feed"
        self.feed.mkdir()
        (root / "lab.json").write_text(lab_json(self.feed))
        self.updates = root / "updates"
        self.patches = [patch.object(preview_mode, "ENABLED", True),
                        patch.object(update_install, "UPDATES_DIR", self.updates),
                        patch.dict("os.environ", {update_feed.LAB_ENV: str(root)})]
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
        self.assertEqual(cards["action:update-channel"]["subtitle"], "Stable")
        self.assertIn("test feed", cards["action:update-check"]["subtitle"])
        self.assertEqual(self.api.activate("action:update")["message"], "Unavailable in this independent build.")

    def test_check_finds_an_offer_and_update_needs_confirmation(self):
        publish(self.feed, b"new", channel="stable", build=5)
        self.api._upd_check(manual=True)
        card = self.cards()["action:update-check"]
        self.assertTrue(card["subtitle"].startswith("Build 5 is ready to install"))
        self.assertEqual(card["badge"], "New")
        result = self.api.activate("action:update-check")
        self.assertEqual(result["confirm"]["yes"], "Update & Restart")
        self.assertEqual(result["confirm"]["then"], "action:update-restart-confirm")
        self.assertEqual(self.notices, [])    # a manual check needs no notification

    def test_automatic_check_announces_once_and_installs_nothing(self):
        publish(self.feed, b"new", channel="stable", build=5)
        self.api._upd_policy.home_opened(0)
        self.api._upd_check(manual=False)
        self.api._upd_policy.next_due = 0
        self.api._upd_check(manual=False)
        self.assertEqual(len(self.notices), 1)
        self.assertEqual(self.api._upd_phase, "idle")
        self.assertFalse((self.updates / update_install.CANDIDATE_NAME).exists())

    def test_statuses_for_each_outcome(self):
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "No compatible Stable release yet")
        publish(self.feed, b"x", channel="stable", build=10)
        # BUILD_NUMBER is 0 in a source run, so pin it for "up to date".
        with patch("gamenow.services.updates.BUILD_NUMBER", 10):
            self.api._upd_check(manual=True)
            self.assertEqual(self.api._upd_status, "You're up to date")
        meta, _ = make_offer(b"x", channel="stable", build=50)
        (self.feed / "stable" / update_offer.MANIFEST_NAME).write_bytes(meta)   # signature no longer matches
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: the signature isn't trusted")
        write_manifest(self.feed, "stable", *make_offer(b"x", channel="preview", build=50))  # Preview key
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: the signature isn't trusted")
        write_manifest(self.feed, "stable", *make_offer(b"x", channel="preview", build=50,
                                                        seed=STABLE_SEED, key_id="lab-stable-1"))
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: not a Stable release")
        now = time.time()
        write_manifest(self.feed, "stable", *make_offer(b"x", channel="stable", build=50,
                                                        published=now - 2 * DAY, expires=now - DAY))
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: the Stable release info has expired")
        write_manifest(self.feed, "stable", *make_offer(b"x", channel="stable", build=50,
                                                        expires=now + 200 * DAY))
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: the release info isn't valid")
        (self.feed / "stable" / update_offer.SIGNATURE_NAME).unlink()
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update feed unavailable")
        self.assertIsNone(self.api._upd_offer)

    def test_channel_switch_saves_clears_the_offer_and_rechecks(self):
        publish(self.feed, b"stable", channel="stable", build=5)
        self.api._upd_check(manual=True)
        self.assertIsNotNone(self.api._upd_offer)
        with patch.object(self.api, "_upd_start_check") as recheck:
            self.api.activate("action:update-channel")
        recheck.assert_called_once_with(manual=True)
        self.assertIsNone(self.api._upd_offer)
        self.assertEqual(self.cards()["action:update-channel"]["subtitle"], "Preview")
        self.assertEqual(update_install.read_state()["channel"], "preview")

    def test_install_in_a_source_run_stages_but_never_restarts(self):
        publish(self.feed, b"new", channel="stable", build=5)
        self.api._upd_check(manual=True)
        with patch.object(self.api, "request_exit") as exit_:
            self.api._upd_phase = "downloading"
            self.api._upd_install(self.api._upd_offer)
        exit_.assert_not_called()
        self.assertEqual(self.api._upd_phase, "idle")
        self.assertIn("source run", self.toasts[-1])

    def test_install_waits_for_a_running_game_and_can_be_cancelled(self):
        publish(self.feed, b"new", channel="stable", build=5)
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

    def test_packaged_build_hands_over_to_the_helper_and_closes(self):
        publish(self.feed, b"new", channel="stable", build=5)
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
        publish(self.feed, b"new", channel="stable", build=5)
        self.api._upd_check(manual=True)
        offer = self.api._upd_offer
        cases = {"withdrawn": lambda: [p.unlink() for p in (self.feed / "stable").iterdir()],
                 "replaced": lambda: publish(self.feed, b"newer", channel="stable", build=6),
                 "expired": lambda: publish(self.feed, b"new", channel="stable", build=5,
                                            published=time.time() - 2 * DAY, expires=time.time() - DAY)}
        for name, change in cases.items():
            with self.subTest(name):
                publish(self.feed, b"new", channel="stable", build=5)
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

    def test_a_channel_without_keys_says_so(self):
        (Path(self._tmp.name) / "lab.json").write_text(json.dumps(
            {"feed": str(self.feed), "keys": {"stable": {k: v.hex() for k, v in KEYS["stable"].items()}}}))
        from gamenow.web_app import Api
        api = Api(config_path=Path(self._tmp.name) / "other.json", start_threads=False)
        api._run_js = lambda script: None
        self.assertEqual(api._upd_query("preview")[0], "Preview updates aren't set up for this build yet")

    def test_without_the_lab_the_preview_cannot_update(self):
        with patch.dict("os.environ", {update_feed.LAB_ENV: ""}):
            from gamenow.web_app import Api
            api = Api(config_path=Path(self._tmp.name) / "other.json", start_threads=False)
        card = {c["id"]: c for c in api._section_items("settings")}["action:update-check"]
        self.assertEqual(card["subtitle"], "Updates aren't set up for this build yet.")
        for action in ("action:update-check", "action:update-restart-confirm", "action:update-channel"):
            self.assertEqual(api.activate(action)["message"], "Updates aren't set up for this build yet.")


if __name__ == "__main__":
    unittest.main()
