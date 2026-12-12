"""Issue #32: the build stamp shown under the GameNow logo."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import build_info, buildmeta
from gamenow.api import Api

SHA = "b2d7d26c0ffee0000000000000000000deadbeef"


class DescribeTests(unittest.TestCase):
    def test_ci_stamp(self):
        self.assertEqual(buildmeta.describe(SHA, 142, "2026-12-12T15:40:00Z"),
                         {"dev": False, "number": 142, "commit": "b2d7d26", "time": "2026-12-12T15:40:00Z"})

    def test_source_run_says_development_and_invents_nothing(self):
        self.assertEqual(buildmeta.describe("dev", 0, ""),
                         {"dev": True, "number": None, "commit": None, "time": None})

    def test_malformed_values_are_dropped_not_guessed(self):
        for bad_id in ("", "not-a-sha", "B2D7D26", 123, None, "abc"):
            self.assertIsNone(buildmeta.describe(bad_id or "x", 1, "")["commit"], bad_id)
        for bad_number in (0, -4, "142", 1.5, True, None):
            self.assertIsNone(buildmeta.describe(SHA, bad_number if bad_number is not None else "x", "")["number"], bad_number)
        for bad_time in ("2026-12-12 15:40:00", "2026-13-40T15:40:00Z", "2026-12-12T15:40:00+01:00", 0, "yesterday"):
            self.assertIsNone(buildmeta.describe(SHA, 1, bad_time)["time"], bad_time)

    def test_reads_the_stamp_file_and_tolerates_an_older_stamp_without_time(self):
        with mock.patch.object(build_info, "BUILD_ID", SHA), mock.patch.object(build_info, "BUILD_NUMBER", 7), \
                mock.patch.object(build_info, "BUILD_TIME", "2026-12-12T15:40:00Z"):
            self.assertEqual(buildmeta.describe()["number"], 7)
            self.assertEqual(buildmeta.describe()["time"], "2026-12-12T15:40:00Z")
        # build-exe.yml rewrites build_info.py without BUILD_TIME.
        with mock.patch.object(build_info, "BUILD_ID", SHA), mock.patch.object(build_info, "BUILD_NUMBER", 7):
            saved = build_info.BUILD_TIME
            del build_info.BUILD_TIME
            try:
                self.assertEqual(buildmeta.describe(), {"dev": False, "number": 7, "commit": "b2d7d26", "time": None})
            finally:
                build_info.BUILD_TIME = saved

    def test_nothing_private_or_local(self):
        info = buildmeta.describe(SHA, 142, "2026-12-12T15:40:00Z")
        self.assertEqual(set(info), {"dev", "number", "commit", "time"})
        self.assertFalse(any("\\" in str(v) or "/" in str(v) for v in info.values()))


class SelfTestStampTests(unittest.TestCase):
    def test_packaged_preview_requires_a_complete_stamp(self):
        from gamenow import web_app
        with mock.patch.object(build_info, "BUILD_ID", SHA), mock.patch.object(build_info, "BUILD_NUMBER", 9), \
                mock.patch.object(build_info, "BUILD_TIME", "2026-12-12T15:40:00Z"):
            self.assertTrue(web_app._build_stamp_check())
        for number, when in ((0, "2026-12-12T15:40:00Z"), (9, ""), (9, "bad")):
            with mock.patch.object(build_info, "BUILD_ID", SHA), mock.patch.object(build_info, "BUILD_NUMBER", number), \
                    mock.patch.object(build_info, "BUILD_TIME", when):
                with self.assertRaises(ValueError):
                    web_app._build_stamp_check()


class StateTests(unittest.TestCase):
    def test_state_carries_the_build_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = Api(config_path=Path(tmp) / "config.json", start_threads=False)
            with mock.patch.object(build_info, "BUILD_ID", SHA), mock.patch.object(build_info, "BUILD_NUMBER", 9), \
                    mock.patch.object(build_info, "BUILD_TIME", "2026-12-12T15:40:00Z"):
                self.assertEqual(api.state()["build"],
                                 {"dev": False, "number": 9, "commit": "b2d7d26", "time": "2026-12-12T15:40:00Z"})
            self.assertEqual(api.state()["build"], buildmeta.describe())


if __name__ == "__main__":
    unittest.main()
