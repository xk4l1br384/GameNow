"""Signed in-app updates for GameNow Obsidian Preview (issue #22, D-71).

Everything here uses throwaway test keys and fake executables in temporary folders. Nothing
is downloaded, started, replaced or closed: process operations are a fake (FakeOps).
"""
import hashlib
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from gamenow import ed25519, preview_mode, update_install, update_lab, update_offer, update_policy

TEST_SEED = bytes(range(32))           # a test key; never used for anything real
OTHER_SEED = bytes(range(32, 64))
TEST_KEY = ed25519.public_key(TEST_SEED)
KEYS = {"lab-test-1": TEST_KEY}
COMMIT = "a" * 40
WHEN = "2026-12-12T15:40:00Z"


def make_offer(body: bytes, channel="preview", build=300, seed=TEST_SEED, key_id="lab-test-1",
               size=None, digest=None):
    meta = update_offer.metadata_bytes(channel, build, COMMIT, WHEN, len(body) if size is None else size,
                                       hashlib.sha256(body).hexdigest() if digest is None else digest)
    return meta, update_offer.sign_offer(seed, key_id, meta)


def publish(feed: Path, body: bytes, **kw):
    channel = kw.get("channel", "preview")
    folder = feed / channel
    folder.mkdir(parents=True, exist_ok=True)
    meta, sig = make_offer(body, **kw)
    (folder / "offer.json").write_bytes(meta)
    (folder / "offer.sig").write_bytes(sig)
    (folder / update_offer.ASSET_NAME).write_bytes(body)
    return update_offer.verify(meta, sig, KEYS)


class Ed25519Tests(unittest.TestCase):
    # RFC 8032 section 7.1, tests 1 and 2.
    VECTORS = [
        ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
         "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
         "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
        ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
         "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
         "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ]

    def test_rfc_8032_vectors(self):
        for seed, pub, msg, sig in self.VECTORS:
            with self.subTest(pub=pub[:8]):
                self.assertEqual(ed25519.public_key(bytes.fromhex(seed)).hex(), pub)
                self.assertEqual(ed25519.sign(bytes.fromhex(seed), bytes.fromhex(msg)).hex(), sig)
                self.assertTrue(ed25519.verify(bytes.fromhex(pub), bytes.fromhex(msg), bytes.fromhex(sig)))

    def test_rejects_changes_and_malformed_input(self):
        sig = ed25519.sign(TEST_SEED, b"offer")
        self.assertFalse(ed25519.verify(TEST_KEY, b"offer!", sig))
        self.assertFalse(ed25519.verify(ed25519.public_key(OTHER_SEED), b"offer", sig))
        flipped = bytearray(sig)
        flipped[5] ^= 1
        self.assertFalse(ed25519.verify(TEST_KEY, b"offer", bytes(flipped)))
        self.assertFalse(ed25519.verify(TEST_KEY, b"offer", sig[:63]))
        self.assertFalse(ed25519.verify(TEST_KEY[:31], b"offer", sig))
        # S must be below the group order (no malleable second form of a signature).
        s = int.from_bytes(sig[32:], "little") + ed25519._Q
        self.assertFalse(ed25519.verify(TEST_KEY, b"offer", sig[:32] + s.to_bytes(32, "little")))


class OfferTests(unittest.TestCase):
    def test_valid_offer_binds_channel_build_and_bytes(self):
        meta, sig = make_offer(b"new build")
        offer = update_offer.verify(meta, sig, KEYS)
        self.assertEqual((offer.channel, offer.build, offer.key_id), ("preview", 300, "lab-test-1"))
        self.assertEqual(offer.asset.size, 9)
        self.assertEqual(offer.asset.sha256, hashlib.sha256(b"new build").hexdigest())

    def test_signature_failures_fail_closed(self):
        meta, sig = make_offer(b"x")
        cases = {
            "no trusted keys": (meta, sig, {}),
            "metadata changed after signing": (meta.replace(b"300", b"301"), sig, KEYS),
            "signed by an untrusted key": make_offer(b"x", seed=OTHER_SEED) + (KEYS,),
            "unknown key id": make_offer(b"x", key_id="lab-other") + (KEYS,),
            "signature file not JSON": (meta, b"not json", KEYS),
            "signature not base64": (meta, b'{"key": "lab-test-1", "sig": "!!"}', KEYS),
            "empty signature file": (meta, b"", KEYS),
        }
        for name, (m, s, keys) in cases.items():
            with self.subTest(name), self.assertRaises(update_offer.OfferError) as caught:
                update_offer.verify(m, s, keys)
            self.assertEqual(caught.exception.kind, update_offer.BAD_SIGNATURE, name)

    def test_signed_but_invalid_offers_are_refused(self):
        good = json.loads(update_offer.metadata_bytes("preview", 300, COMMIT, WHEN, 5, "b" * 64))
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
            "extra field": {"url": "https://example.invalid/x.exe"},
            "other asset name": {"asset": {"name": "GameNow.exe", "size": 5, "sha256": "b" * 64}},
            "zero size": {"asset": {"name": update_offer.ASSET_NAME, "size": 0, "sha256": "b" * 64}},
            "md5 digest": {"asset": {"name": update_offer.ASSET_NAME, "size": 5, "sha256": "b" * 32}},
        }
        for name, change in changes.items():
            doc = {**good, **change}
            meta = json.dumps(doc).encode()
            with self.subTest(name), self.assertRaises(update_offer.OfferError) as caught:
                update_offer.verify(meta, update_offer.sign_offer(TEST_SEED, "lab-test-1", meta), KEYS)
            self.assertEqual(caught.exception.kind, update_offer.INVALID, name)

    def test_classify_channel_order_and_failed_builds(self):
        offer = update_offer.verify(*make_offer(b"x", channel="preview", build=300), KEYS)
        self.assertEqual(update_offer.classify(offer, "preview", 299), update_offer.AVAILABLE)
        self.assertEqual(update_offer.classify(offer, "preview", 300), update_offer.UP_TO_DATE)
        # Replay of an older validly signed offer is never an update.
        self.assertEqual(update_offer.classify(offer, "preview", 310), update_offer.UP_TO_DATE)
        self.assertEqual(update_offer.classify(offer, "preview", 299, [300]), update_offer.SKIPPED)
        with self.assertRaises(update_offer.OfferError) as caught:
            update_offer.classify(offer, "stable", 299)   # never a fallback to another channel
        self.assertEqual(caught.exception.kind, update_offer.WRONG_CHANNEL)
        # Switching to Stable never downgrades a newer preview: one build order for both.
        stable = update_offer.verify(*make_offer(b"x", channel="stable", build=280), KEYS)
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


class LabTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.feed = self.root / "feed"
        self.feed.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def write_lab(self, keys=None, feed=None):
        (self.root / "lab.json").write_text(json.dumps({
            "feed": str(feed or self.feed), "keys": keys if keys is not None else {"lab-test-1": TEST_KEY.hex()}}))
        return {update_lab.LAB_ENV: str(self.root)}

    def test_off_without_the_lab_and_no_production_keys(self):
        self.assertEqual(update_lab.PRODUCTION_KEYS, {})
        source = update_lab.source({})
        self.assertEqual(source.kind, "none")
        self.assertIn("aren't set up", source.reason)

    def test_lab_turns_on_with_valid_configuration_only(self):
        source = update_lab.source(self.write_lab())
        self.assertEqual((source.kind, source.feed, dict(source.keys)), ("lab", self.feed, KEYS))
        for keys, feed in (({}, None), ({"release-1": TEST_KEY.hex()}, None),
                           ({"lab-test-1": "zz"}, None), (None, self.root / "missing")):
            with self.subTest(keys=keys, feed=feed):
                self.assertEqual(update_lab.source(self.write_lab(keys, feed)).kind, "none")
        self.assertEqual(update_lab.source({update_lab.LAB_ENV: str(self.root / "nowhere")}).kind, "none")

    def test_feed_reports_no_release_apart_from_unavailable(self):
        with self.assertRaises(update_lab.FeedError) as caught:
            update_lab.read_offer(self.feed, "stable")
        self.assertEqual(caught.exception.kind, update_lab.NO_RELEASE)
        with self.assertRaises(update_lab.FeedError) as caught:
            update_lab.read_offer(self.root / "gone", "stable")
        self.assertEqual(caught.exception.kind, update_lab.UNAVAILABLE)
        publish(self.feed, b"exe")
        meta, sig = update_lab.read_offer(self.feed, "preview")
        self.assertEqual(update_offer.verify(meta, sig, KEYS).build, 300)


class FakeOps(update_install.Ops):
    """Processes as a dictionary; on_start decides what a started build does."""

    def __init__(self, alive=(), on_start=None):
        self.alive = set(alive)
        self.started = []
        self.stopped = []
        self.on_start = on_start
        self.clock = 0.0
        self._next = 1000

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

    def staged(self):
        return update_install.stage(update_lab.asset_path(self.feed, self.offer), self.offer.asset, self.updates)

    def plan(self, app_pid=1):
        self.staged()
        token = update_install.new_token()
        update_install.write_plan(update_install.Plan(token, str(self.app), 300, 301, len(self.NEW),
                                                      hashlib.sha256(self.NEW).hexdigest(), app_pid), self.updates)
        return token

    def test_stage_reports_progress_and_keeps_only_verified_bytes(self):
        seen = []
        path = update_install.stage(update_lab.asset_path(self.feed, self.offer), self.offer.asset,
                                    self.updates, progress=lambda done, total: seen.append((done, total)))
        self.assertEqual(path.read_bytes(), self.NEW)
        self.assertEqual(seen[-1], (len(self.NEW), len(self.NEW)))
        self.assertEqual(self.app.read_bytes(), self.OLD)    # the running build is untouched

    def test_stage_refuses_changed_larger_and_cancelled_downloads(self):
        asset = update_lab.asset_path(self.feed, self.offer)
        cases = {"same size, changed bytes": self.NEW[:-1] + b"?", "larger": self.NEW + b"more",
                 "smaller": self.NEW[:-1]}
        for name, body in cases.items():
            with self.subTest(name):
                asset.write_bytes(body)
                with self.assertRaises(update_install.InstallError):
                    update_install.stage(asset, self.offer.asset, self.updates)
                self.assertEqual(list(self.updates.glob("candidate*")), [])
        asset.write_bytes(self.NEW)
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(update_install.Cancelled):
            update_install.stage(asset, self.offer.asset, self.updates, cancel=cancel)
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
        (root / "lab.json").write_text(json.dumps({"feed": str(self.feed), "keys": {"lab-test-1": TEST_KEY.hex()}}))
        self.updates = root / "updates"
        self.patches = [patch.object(preview_mode, "ENABLED", True),
                        patch.object(update_install, "UPDATES_DIR", self.updates),
                        patch.dict("os.environ", {update_lab.LAB_ENV: str(root)})]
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
        (self.feed / "stable" / "offer.json").write_bytes(meta)      # signature no longer matches
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: the signature isn't trusted")
        meta, sig = make_offer(b"x", channel="preview", build=50)     # preview offer in the stable feed
        (self.feed / "stable" / "offer.json").write_bytes(meta)
        (self.feed / "stable" / "offer.sig").write_bytes(sig)
        self.api._upd_check(manual=True)
        self.assertEqual(self.api._upd_status, "Update refused: not a Stable release")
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
                patch.object(self.api, "request_exit") as exit_:
            self.api._upd_install(self.api._upd_offer)
        start.assert_called_once()
        exit_.assert_called_once()
        plan, _ = update_install.read_plan()
        self.assertEqual((plan.build, plan.target, plan.size), (5, str(exe), 3))
        self.assertEqual((self.updates / update_install.HELPER_NAME).read_bytes(), b"current")
        self.assertEqual((self.updates / update_install.CANDIDATE_NAME).read_bytes(), b"new")

    def test_home_ready_acknowledges_only_a_trial(self):
        self.api.activate("action:home-ready")
        self.assertEqual(list(self.updates.glob("ack-*")) if self.updates.exists() else [], [])
        token = update_install.new_token()
        self.api._upd_trial = token
        self.api.activate("action:home-ready")
        self.api.activate("action:home-ready")
        self.assertTrue(update_install.acknowledged(token, 0))
        self.assertEqual(len(self.toasts), 1)

    def test_without_the_lab_the_preview_cannot_update(self):
        with patch.dict("os.environ", {update_lab.LAB_ENV: ""}):
            from gamenow.web_app import Api
            api = Api(config_path=Path(self._tmp.name) / "other.json", start_threads=False)
        card = {c["id"]: c for c in api._section_items("settings")}["action:update-check"]
        self.assertEqual(card["subtitle"], "Updates aren't set up for this build yet.")
        for action in ("action:update-check", "action:update-restart-confirm", "action:update-channel"):
            self.assertEqual(api.activate(action)["message"], "Updates aren't set up for this build yet.")


if __name__ == "__main__":
    unittest.main()
