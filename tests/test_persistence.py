"""Milestone 18: nothing the player has set up is lost to a damaged file, a crash mid-save or
two saves at once."""
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, items, plex, safeio
from gamenow.web_app import Api


class SafeIoTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_write_is_flushed_and_leaves_no_temp_files(self):
        path = self.dir / "a.json"
        with mock.patch("os.fsync", wraps=os.fsync) as fsync:
            safeio.write_json(path, {"x": 1})
        fsync.assert_called_once()
        self.assertEqual(json.loads(path.read_text()), {"x": 1})
        self.assertEqual([p.name for p in self.dir.iterdir()], ["a.json"])

    def test_failed_write_keeps_the_old_file(self):
        path = self.dir / "a.json"
        safeio.write_json(path, {"v": "old"})
        with mock.patch("os.replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            safeio.write_json(path, {"v": "new"})
        self.assertEqual(json.loads(path.read_text()), {"v": "old"})
        self.assertEqual(len(list(self.dir.iterdir())), 1)   # the temp file was removed

    def test_read_statuses(self):
        path = self.dir / "c.json"
        self.assertEqual(safeio.read_json(path), (None, safeio.MISSING))
        for bad in (b"", b"{\"tiles\": [", b"not json", b"\xff\xfe\x00"):
            path.write_bytes(bad)
            self.assertEqual(safeio.read_json(path)[1], safeio.UNREADABLE, bad)
        path.write_bytes(b"\xef\xbb\xbf{\"a\": 1}")    # a byte order mark is fine
        self.assertEqual(safeio.read_json(path), ({"a": 1}, safeio.OK))

    def test_quarantine_never_overwrites_an_earlier_one(self):
        path = self.dir / "config.json"
        path.write_text("broken 1")
        first = safeio.quarantine(path)
        path.write_text("broken 2")
        second = safeio.quarantine(path)
        self.assertNotEqual(first, second)
        self.assertEqual({first.read_text(), second.read_text()}, {"broken 1", "broken 2"})
        self.assertFalse(path.exists())


class OpenConfigTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"

    def tearDown(self):
        self._tmp.cleanup()

    def library(self, *names):
        tiles = [config.Tile(config.STEAM, n, str(1000 + i)) for i, n in enumerate(names)]
        config.save(tiles, self.path)
        return tiles

    def test_new_and_ok(self):
        self.assertEqual(config.open_config(self.path).status, "new")
        self.library("A")
        loaded = config.open_config(self.path)
        self.assertEqual(loaded.status, "ok")
        self.assertEqual(config.last_good_path(self.path).read_bytes(), self.path.read_bytes())

    def test_damaged_file_restores_last_good_copy(self):
        self.library("A", "B")
        config.open_config(self.path)                    # a good load writes config.bak.json
        self.path.write_text(self.path.read_text()[:40])  # cut short, as by a power cut
        loaded = config.open_config(self.path)
        self.assertEqual(loaded.status, "restored")
        self.assertEqual([t.name for t in config.tiles_from(loaded.data)], ["A", "B"])
        self.assertTrue(loaded.quarantined.exists())
        self.assertIn(loaded.quarantined.name, loaded.notice)

    def test_damaged_file_without_backup_is_kept_not_destroyed(self):
        self.library("A")
        damaged = self.path.read_text()[:30]
        self.path.write_text(damaged)
        loaded = config.open_config(self.path)
        self.assertEqual((loaded.status, loaded.data), ("reset", None))
        self.assertEqual(loaded.quarantined.read_text(), damaged)

    def test_damaged_file_is_never_copied_into_the_backup(self):
        self.library("A")
        config.open_config(self.path)
        good = config.last_good_path(self.path).read_bytes()
        for bad in ("", "{", "[]", "null"):
            self.path.write_text(bad)
            config.open_config(self.path)
            self.assertEqual(config.last_good_path(self.path).read_bytes(), good, bad)

    def test_damaged_backup_too(self):
        self.library("A")
        config.open_config(self.path)
        config.last_good_path(self.path).write_text("also broken")
        self.path.write_text("broken")
        self.assertEqual(config.open_config(self.path).status, "reset")

    def test_one_parse_gives_every_part(self):
        self.library("A")
        data = config.open_config(self.path).data
        self.assertEqual([t.name for t in config.tiles_from(data)], ["A"])
        self.assertEqual(config.settings_from(data)["theme"], "obsidian")
        self.assertIsInstance(config.items_from(data), items.ItemStore)
        self.assertEqual(config.playlog_from(data), [])


class ApiRecoveryTests(unittest.TestCase):
    """GN-01: a damaged config must never silently cost the player their library."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "config.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_truncated_config_is_recovered_and_the_damaged_file_kept(self):
        api = Api(config_path=self.path, start_threads=False)
        for i in range(3):
            api.add_tile("steam", str(1000 + i), f"Game {i}")
        Api(config_path=self.path, start_threads=False)   # a normal start: keeps the last good copy
        good = self.path.read_text()
        self.path.write_text(good[: len(good) // 2])
        api2 = Api(config_path=self.path, start_threads=False)
        self.assertEqual(api2.config_status, "restored")
        self.assertIn("Game 2", [t.name for t in api2.tiles])
        notice = api2.state()["notice"]
        self.assertIn("restored", notice)
        api2.activate("action:sounds")   # saving now is safe
        self.assertIn("Game 2", [t["name"] for t in json.loads(self.path.read_text())["tiles"]])
        self.assertEqual(len(list(self.dir.glob("config.corrupt-*.json"))), 1)
        api2.activate("action:notice-seen")
        self.assertEqual(api2.state()["notice"], "")

    def test_reset_keeps_the_damaged_file(self):
        api = Api(config_path=self.path, start_threads=False)
        api.add_tile("steam", "1000", "Only Copy")
        self.path.write_text("{garbage")
        config.last_good_path(self.path).unlink(missing_ok=True)
        api2 = Api(config_path=self.path, start_threads=False)
        self.assertEqual(api2.config_status, "reset")
        api2.activate("action:sounds")
        kept = list(self.dir.glob("config.corrupt-*.json"))
        self.assertEqual([p.read_text() for p in kept], ["{garbage"])


class ConcurrencyTests(unittest.TestCase):
    """GN-03: saves from several threads at once."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_thousand_concurrent_changes_all_land(self):
        # 8 threads x 125 games each: every thread favourites its own games, saving each time.
        threads, per = 8, 125
        for t in range(threads):
            for i in range(per):
                self.api.tiles.append(config.Tile(config.STEAM, f"T{t}-{i}", str(10_000 + t * per + i),
                                                  id=f"g{t}-{i}"))
        self.api._save()
        start = threading.Barrier(threads)
        errors = []

        def work(t):
            start.wait()
            for i in range(per):
                try:
                    r = self.api.item_action(f"g{t}-{i}", "favorite")
                    if not r.get("ok"):
                        errors.append(r)
                except Exception as exc:   # noqa: BLE001
                    errors.append(exc)

        workers = [threading.Thread(target=work, args=(t,)) for t in range(threads)]
        [w.start() for w in workers]
        [w.join() for w in workers]
        self.assertEqual(errors, [])
        self.assertFalse(self.api.save_failed)
        reloaded = Api(config_path=self.path, start_threads=False)
        favourites = {k for k, s in reloaded.item_state._states.items() if s.favorite}
        self.assertEqual(favourites, {f"g{t}-{i}" for t in range(threads) for i in range(per)})

    def test_an_older_snapshot_never_overwrites_a_newer_one(self):
        real = safeio.write_text
        first_writing = threading.Event()
        release_first = threading.Event()
        calls = []

        def slow_first(path, text):
            calls.append(json.loads(text)["settings"]["theme"])
            if len(calls) == 1:
                first_writing.set()
                release_first.wait(5)
            return real(path, text)

        with mock.patch.object(safeio, "write_text", side_effect=slow_first):
            self.api.settings["theme"] = "light"
            t = threading.Thread(target=self.api._save)
            t.start()
            first_writing.wait(5)          # the first save holds the writer...
            self.api.settings["theme"] = "obsidian"
            t2 = threading.Thread(target=self.api._save)
            t2.start()                     # ...the second waits for it, then writes "obsidian"
            release_first.set()
            t.join(5)
            t2.join(5)
        self.assertEqual(json.loads(self.path.read_text())["settings"]["theme"], "obsidian")

    def test_item_state_can_be_read_while_it_changes(self):
        store = items.ItemStore()
        stop = threading.Event()
        errors = []

        def writer():
            n = 0
            while not stop.is_set():
                store.mark_played(f"x{n % 400}", n)
                n += 1

        def reader():
            for _ in range(400):
                try:
                    store.to_json()
                    store.recent()
                    store.play_seconds()
                except RuntimeError as exc:
                    errors.append(exc)

        w = threading.Thread(target=writer)
        w.start()
        readers = [threading.Thread(target=reader) for _ in range(3)]
        [r.start() for r in readers]
        [r.join() for r in readers]
        stop.set()
        w.join()
        self.assertEqual(errors, [])

    def test_failed_save_is_reported_not_silent(self):
        with mock.patch.object(safeio, "write_text", side_effect=OSError("disk full")), \
                mock.patch("gamenow.log.write") as logged:
            self.api._save()
        self.assertTrue(self.api.save_failed)
        self.assertIn("could not save", logged.call_args[0][0])


class PlexStoreTests(unittest.TestCase):
    def test_update_is_one_step_and_durable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plex.json"
            plex.save({"client_id": "c", "token": "t"}, path)
            with mock.patch("os.fsync", wraps=os.fsync) as fsync:
                plex.update(lambda d: d.pop("token"), path)
            fsync.assert_called_once()
            self.assertEqual(plex.load(path), {"client_id": "c"})
            plex.update(lambda d: False, path)   # False: nothing written
            self.assertEqual(plex.load(path), {"client_id": "c"})


if __name__ == "__main__":
    unittest.main()
