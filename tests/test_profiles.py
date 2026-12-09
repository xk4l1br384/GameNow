import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, profiles
from gamenow.api import Api


class PureTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.file = Path(self._tmp.name) / "profiles.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_default_when_missing_or_corrupt(self):
        self.assertEqual(profiles.load(self.file)["current"], "default")
        self.file.write_text("{nope", encoding="utf-8")
        data = profiles.load(self.file)
        self.assertEqual([p["id"] for p in data["profiles"]], ["default"])

    def test_paths(self):
        base = Path(self._tmp.name)
        self.assertEqual(profiles.config_path("default", base), base / "config.json")
        self.assertEqual(profiles.config_path("ab12", base), base / "profiles" / "ab12" / "config.json")

    def test_shared_data_dir(self):
        base = Path(self._tmp.name)
        self.assertEqual(profiles.data_dir(base / "config.json"), base)
        self.assertEqual(profiles.data_dir(base / "profiles" / "ab12" / "config.json"), base)

    def test_add_switch_remove(self):
        data = profiles.load(self.file)
        data, err = profiles.add(data, "  Sam  ")
        self.assertIsNone(err)
        sam = data["profiles"][1]
        self.assertEqual(sam["name"], "Sam")
        self.assertEqual(profiles.add(data, "sam")[1], "There is already a profile with that name.")
        self.assertIsNotNone(profiles.add(data, "   ")[1])
        data, _ = profiles.switch(data, sam["id"])
        self.assertIsNotNone(profiles.remove(data, sam["id"])[1])        # current
        self.assertIsNotNone(profiles.remove(data, "default")[1])
        profiles.save(data, self.file)
        again = profiles.load(self.file)
        self.assertEqual(again["current"], sam["id"])

    def test_bad_ids_dropped(self):
        profiles.save({"current": "../x", "profiles": [{"id": "../x", "name": "Evil"},
                                                       {"id": "ok1", "name": "Fine"}]}, self.file)
        data = profiles.load(self.file)
        self.assertEqual([p["id"] for p in data["profiles"]], ["default", "ok1"])
        self.assertEqual(data["current"], "default")

    def test_limit(self):
        data = profiles.load(self.file)
        for i in range(profiles.MAX_PROFILES - 1):
            data, err = profiles.add(data, f"P{i}")
            self.assertIsNone(err)
        self.assertIsNotNone(profiles.add(data, "One more")[1])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.api.profiles_file = Path(self._tmp.name) / "profiles.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_and_switch_restarts(self):
        r = self.api.profile_add("Sam")
        self.assertTrue(r["ok"])
        sam = r["profiles"]["profiles"][1]["id"]
        self.assertIn("Player 1", [i["subtitle"] for i in self.api.state()["items"]["settings"]])
        self.api.window = mock.Mock()
        with mock.patch.object(self.api, "_save") as save:
            self.api.activate(f"action:profile-switch:{sam}")
        save.assert_called_once()
        self.api.window.destroy.assert_called_once()
        self.assertEqual(self.api.exit_code, 75)
        self.assertEqual(profiles.load(self.api.profiles_file)["current"], sam)

    def test_unknown_profile(self):
        self.assertIn("message", self.api.activate("action:profile-switch:zzzz"))
        self.assertEqual(self.api.exit_code, 0)


if __name__ == "__main__":
    unittest.main()
