"""The controller folder tree (folders.py, services/folderpick.py) and the Game drive setting."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, folders
from gamenow.services.folderpick import FolderPickMixin
from gamenow.web_app import Api


class PureTests(unittest.TestCase):
    def test_drive_letter(self):
        for raw in ("G", "g:", "G:\\", " g:/ ", "G:"):
            self.assertEqual(folders.drive_letter(raw), "G:", raw)
        for raw in ("", "GG", "G:\\Games", "\\\\server\\share", "/", None, 7, "1:"):
            self.assertEqual(folders.drive_letter(raw), "", raw)

    def test_letters_from_mask(self):
        self.assertEqual(folders.letters_from_mask(0b1000101), ["A:", "C:", "G:"])
        self.assertEqual(folders.letters_from_mask(0), [])
        self.assertEqual(folders.letters_from_mask(-1), [])

    def test_local_drives_leave_out_network_cd_and_unreadable(self):
        kinds = {"C:\\": 3, "D:\\": 5, "E:\\": 2, "N:\\": 4, "R:\\": 6, "X:\\": None}

        def kind(root):
            if root == "Z:\\":
                raise OSError("gone")
            return kinds.get(root)
        self.assertEqual(folders.local_drives(["C:", "D:", "E:", "N:", "R:", "X:", "Z:", "C:", "bad"], kind),
                         ["C:", "E:", "R:"])

    def test_chain_windows_text(self):
        roots = ["C:\\", "G:\\"]
        self.assertEqual(folders.chain("g:\\Games\\Hades\\", roots), ["G:\\", "G:\\Games", "G:\\Games\\Hades"])
        self.assertEqual(folders.chain("G:\\", roots), ["G:\\"])
        self.assertEqual(folders.chain("G:", roots), ["G:\\"])
        self.assertEqual(folders.chain("H:\\Games", roots), [])
        self.assertEqual(folders.chain("\\\\server\\share\\Games", roots), [])
        self.assertEqual(folders.chain("", roots), [])
        self.assertEqual(folders.chain(None, roots), [])

    def test_chain_posix_text(self):
        self.assertEqual(folders.chain("/srv/games/x", ["/srv"]), ["/srv", "/srv/games", "/srv/games/x"])
        self.assertEqual(folders.chain("/srvother/x", ["/srv"]), [])
        self.assertEqual(folders.chain("/a/b", ["/"]), ["/", "/a", "/a/b"])


class ListingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_subfolders_sorted_without_files_links_or_hidden_names(self):
        for name in ("beta", "Alpha", "gamma", ".hidden", "$Recycle.Bin", "System Volume Information"):
            (self.root / name).mkdir()
        (self.root / "file.exe").write_bytes(b"")
        try:
            os.symlink(self.root / "beta", self.root / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            pass
        names, more = folders.subfolders(self.root)
        self.assertEqual(names, ["Alpha", "beta", "gamma"])
        self.assertFalse(more)

    def test_subfolders_are_bounded(self):
        for i in range(12):
            (self.root / f"d{i:02}").mkdir()
        names, more = folders.subfolders(self.root, limit=5)
        self.assertEqual(names, ["d00", "d01", "d02", "d03", "d04"])
        self.assertTrue(more)
        names, more = folders.subfolders(self.root, max_scanned=3)
        self.assertEqual(len(names), 3)
        self.assertTrue(more)

    def test_subfolders_of_a_missing_folder_raise(self):
        with self.assertRaises(OSError):
            folders.subfolders(self.root / "missing")

    def test_usable_folder(self):
        (self.root / "real").mkdir()
        (self.root / "file").write_bytes(b"")
        self.assertTrue(folders.usable_folder(self.root / "real"))
        self.assertFalse(folders.usable_folder(self.root / "file"))
        self.assertFalse(folders.usable_folder(self.root / "missing"))
        self.assertFalse(folders.usable_folder(Path("relative")))
        self.assertFalse(folders.usable_folder(Path("\\\\server\\share")))
        try:
            os.symlink(self.root / "real", self.root / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            return
        self.assertFalse(folders.usable_folder(self.root / "link"))


class SettingTests(unittest.TestCase):
    def test_game_drive_is_normalised_or_dropped(self):
        self.assertEqual(config.settings_from({})["game_drive"], "")
        self.assertEqual(config.settings_from({"settings": {"game_drive": "g"}})["game_drive"], "G:")
        self.assertEqual(config.settings_from({"settings": {"game_drive": "G:\\Games"}})["game_drive"], "")
        self.assertEqual(config.settings_from({"settings": {"game_drive": 5}})["game_drive"], "")


class ApiTreeTests(unittest.TestCase):
    """The page sends back only numbers; Python looks each one up and checks it again (D-37)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.c = base / "c"
        self.g = base / "g"
        for folder in (self.c / "Windows", self.g / "Games" / "Hades", self.g / "Games" / "Celeste", self.g / "Emulators"):
            folder.mkdir(parents=True)
        self.api = Api(config_path=base / "config.json", start_threads=False)
        letters = {str(self.c): "C:", str(self.g): "G:"}
        patches = [
            mock.patch.object(FolderPickMixin, "_folder_roots", lambda _self: [str(self.c), str(self.g)]),
            mock.patch("gamenow.services.folderpick.folders.drive_letter", lambda value: letters.get(value, "")),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def open(self):
        r = self.api.activate("action:folders-open")
        self.assertIs(r["refresh"], False)
        return r["folders"]

    @staticmethod
    def names(tree):
        return {n["id"]: n["name"] for n in tree["nodes"]}

    def test_without_a_game_drive_every_drive_is_shown_closed(self):
        tree = self.open()
        self.assertEqual([n["name"] for n in tree["nodes"]], ["C:", "G:"])
        self.assertEqual(tree["focus"], 0)
        self.assertNotIn("path", str(tree["nodes"][0].keys()))   # the page never gets a path here

    def test_game_drive_opens_that_drive(self):
        self.api.settings["game_drive"] = "G:"
        tree = self.open()
        names = self.names(tree)
        self.assertEqual(names[tree["focus"]], "G:")
        g = next(n for n in tree["nodes"] if n["name"] == "G:")
        self.assertTrue(g["open"] and g["loaded"])
        self.assertEqual([n["name"] for n in tree["nodes"] if n["parent"] == g["id"]], ["Emulators", "Games"])

    def test_last_scanned_folder_is_opened_to_and_focused(self):
        self.api.settings["game_scan_folder"] = str(self.g / "Games" / "Hades")
        tree = self.open()
        names = self.names(tree)
        self.assertEqual(names[tree["focus"]], "Hades")
        hades = next(n for n in tree["nodes"] if n["id"] == tree["focus"])
        self.assertNotIn("open", hades)   # the folder itself stays closed
        games = next(n for n in tree["nodes"] if n["name"] == "Games")
        self.assertTrue(games["open"])
        self.assertEqual(names[games["parent"]], "G:")

    def test_last_folder_on_another_drive_than_the_game_drive_is_ignored(self):
        self.api.settings["game_drive"] = "C:"
        self.api.settings["game_scan_folder"] = str(self.g / "Games")
        tree = self.open()
        self.assertEqual(self.names(tree)[tree["focus"]], "C:")
        self.assertEqual([n["name"] for n in tree["nodes"] if n["parent"] == 0], ["Windows"])

    def test_a_deleted_last_folder_opens_as_far_as_it_exists(self):
        self.api.settings["game_scan_folder"] = str(self.g / "Games" / "Gone" / "Deeper")
        tree = self.open()
        self.assertEqual(self.names(tree)[tree["focus"]], "Games")

    def test_list_and_pick_by_number(self):
        tree = self.open()
        token = tree["token"]
        listed = self.api.activate(f"action:folders-list:{token}:1")["folders"]
        self.assertEqual(listed["parent"], 1)
        self.assertEqual([n["name"] for n in listed["nodes"]], ["Emulators", "Games"])
        games = next(n["id"] for n in listed["nodes"] if n["name"] == "Games")
        picked = self.api.activate(f"action:folders-pick:{token}:{games}")
        self.assertEqual(picked, {"refresh": False, "path": str(self.g / "Games")})

    def test_bad_numbers_and_old_lists_are_refused(self):
        token = self.open()["token"]
        for action in (f"folders-pick:{token}:9", f"folders-pick:{token}:-1", f"folders-pick:{token}:x",
                       f"folders-pick:{token}:", "folders-pick:other:0", f"folders-list:{token}:99",
                       "folders-pick", f"folders-pick:{token}:1:extra"):
            r = self.api.activate("action:" + action)
            self.assertIn("error", r, action)
            self.assertNotIn("path", r, action)
        self.open()   # a new list replaces the old numbers
        self.assertIn("error", self.api.activate(f"action:folders-pick:{token}:0"))

    def test_a_folder_removed_after_listing_is_refused(self):
        token = self.open()["token"]
        listed = self.api.activate(f"action:folders-list:{token}:1")["folders"]
        emu = next(n["id"] for n in listed["nodes"] if n["name"] == "Emulators")
        (self.g / "Emulators").rmdir()
        self.assertIn("error", self.api.activate(f"action:folders-pick:{token}:{emu}"))
        self.assertIn("error", self.api.activate(f"action:folders-list:{token}:{emu}"))

    def test_a_folder_replaced_by_a_link_is_refused(self):
        token = self.open()["token"]
        listed = self.api.activate(f"action:folders-list:{token}:1")["folders"]
        emu = next(n["id"] for n in listed["nodes"] if n["name"] == "Emulators")
        (self.g / "Emulators").rmdir()
        try:
            os.symlink(self.c / "Windows", self.g / "Emulators", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        self.assertIn("error", self.api.activate(f"action:folders-pick:{token}:{emu}"))

    def test_the_tree_is_bounded(self):
        token = self.open()["token"]
        with mock.patch.object(folders, "MAX_NODES", 3):
            listed = self.api.activate(f"action:folders-list:{token}:1")["folders"]
            self.assertEqual(len(listed["nodes"]), 1)
            self.assertTrue(listed["more"])
            self.assertIn("error", self.api.activate(f"action:folders-list:{token}:0"))

    def test_safe_mode_refuses(self):
        self.api.safe_mode = True
        self.assertIn("error", self.api.activate("action:folders-open"))

    def test_no_drives(self):
        with mock.patch.object(FolderPickMixin, "_folder_roots", lambda _self: []):
            self.assertIn("error", self.api.activate("action:folders-open"))


class GameDriveCardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        p = mock.patch.object(FolderPickMixin, "_folder_roots", lambda _self: ["C:\\", "G:\\"])
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def card(self):
        return next(c for c in self.api.state()["items"]["settings"] if c["id"] == "action:gamedrive")

    def test_cycles_not_set_then_each_drive_and_persists(self):
        self.assertEqual(self.card()["subtitle"], "Not set")
        self.assertEqual(self.api.state()["gameDrive"], "")
        seen = []
        for _ in range(3):
            self.api.activate("action:gamedrive")
            seen.append(self.api.settings["game_drive"])
        self.assertEqual(seen, ["C:", "G:", ""])
        self.api.activate("action:gamedrive")
        self.api.activate("action:gamedrive")
        self.assertEqual(self.card()["subtitle"], "G:")
        again = Api(config_path=self.path, start_threads=False)
        self.assertEqual(again.settings["game_drive"], "G:")
        self.assertEqual(again.state()["gameDrive"], "G:")

    def test_a_disconnected_drive_says_so_and_cycles_on(self):
        self.api.settings["game_drive"] = "H:"
        self.assertEqual(self.card()["subtitle"], "H: (not connected)")
        self.api.activate("action:gamedrive")
        self.assertEqual(self.api.settings["game_drive"], "C:")

    def test_no_drives_stays_unset(self):
        with mock.patch.object(FolderPickMixin, "_folder_roots", lambda _self: []):
            r = self.api.activate("action:gamedrive")
        self.assertEqual(self.api.settings["game_drive"], "")
        self.assertEqual(r["message"], "No local drives found.")


if __name__ == "__main__":
    unittest.main()
