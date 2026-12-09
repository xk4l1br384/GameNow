import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gamenow import captures
from gamenow.api import Api


class ListTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.shots = Path(self._tmp.name) / "Screenshots"
        self.clips = Path(self._tmp.name) / "Captures"
        self.shots.mkdir()
        self.clips.mkdir()
        now = time.time()
        for folder, name, age in ((self.shots, "a.png", 300), (self.clips, "b.mp4", 10),
                                  (self.shots, "notes.txt", 1), (self.shots, "c.JPG", 50)):
            p = folder / name
            p.write_bytes(b"x" * 10)
            os.utime(p, (now - age, now - age))

    def tearDown(self):
        self._tmp.cleanup()

    def test_newest_first_known_types_only(self):
        items = captures.list_captures([self.shots, self.clips, Path(self._tmp.name) / "missing"])
        self.assertEqual([c["name"] for c in items], ["b.mp4", "c.JPG", "a.png"])
        self.assertEqual(items[0]["kind"], "video")

    def test_when_text(self):
        self.assertEqual(captures.when_text(1000, 1030), "Just now")
        self.assertEqual(captures.when_text(1000, 1000 + 600), "10 min ago")
        self.assertEqual(captures.when_text(1000, 1000 + 7200), "2 h ago")

    def test_page_refers_by_number_only(self):
        api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        with mock.patch.object(captures, "folders", return_value=[self.shots, self.clips]):
            r = api.activate("action:captures")
        self.assertEqual([i["name"] for i in r["captures"]["items"]], ["b.mp4", "c.JPG", "a.png"])
        self.assertNotIn("path", r["captures"]["items"][0])
        with mock.patch.object(os, "startfile", create=True) as start, mock.patch.object(api, "_hide"):
            self.assertIn("message", api.activate("action:capture-open:9"))
            self.assertIn("message", api.activate("action:capture-open:../x"))
            api.activate("action:capture-open:1")
        start.assert_called_once_with(str(self.shots / "c.JPG"))
        self.assertEqual(api._pad_mode(api.active_tile), "mouse")


if __name__ == "__main__":
    unittest.main()
