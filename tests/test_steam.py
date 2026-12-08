import tempfile
import unittest
from pathlib import Path

from gamenow import steam_library, vdf

LIBRARYFOLDERS = r'''
"libraryfolders"
{
    "0"
    {
        "path"      "C:\\Program Files (x86)\\Steam"
        "apps"
        {
            "228980"    "123"
        }
    }
    "1"
    {
        "path"      "D:\\SteamLibrary"
        "apps"
        {
        }
    }
}
'''


def manifest(appid, name):
    return f'''"AppState"
{{
    "appid"     "{appid}"
    "name"      "{name}"
    "StateFlags"        "4"
}}
'''


class VdfTests(unittest.TestCase):
    def test_nested_blocks_and_escapes(self):
        data = vdf.parse(LIBRARYFOLDERS)
        self.assertEqual(data["libraryfolders"]["0"]["path"], r"C:\Program Files (x86)\Steam")
        self.assertEqual(data["libraryfolders"]["1"]["path"], r"D:\SteamLibrary")
        self.assertEqual(data["libraryfolders"]["0"]["apps"]["228980"], "123")

    def test_comments_ignored(self):
        self.assertEqual(vdf.parse('// hi\n"a" "b" // trailing\n'), {"a": "b"})

    def test_unbalanced_raises(self):
        with self.assertRaises(ValueError):
            vdf.parse('"a" { "b" "c"')
        with self.assertRaises(ValueError):
            vdf.parse('"a" "b" }')


class SteamLibraryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "Steam"
        (self.root / "steamapps").mkdir(parents=True)
        # Second library on another drive: its path is written in libraryfolders.vdf.
        self.lib2 = Path(self._tmp.name) / "SteamLibrary"
        (self.lib2 / "steamapps").mkdir(parents=True)
        text = LIBRARYFOLDERS.replace(r"C:\\Program Files (x86)\\Steam", str(self.root).replace("\\", "\\\\"))
        text = text.replace(r"D:\\SteamLibrary", str(self.lib2).replace("\\", "\\\\"))
        (self.root / "steamapps" / "libraryfolders.vdf").write_text(text, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_finds_games_across_libraries(self):
        (self.root / "steamapps" / "appmanifest_1145360.acf").write_text(manifest("1145360", "Hades"), encoding="utf-8")
        (self.lib2 / "steamapps" / "appmanifest_1245620.acf").write_text(manifest("1245620", "Elden Ring"), encoding="utf-8")
        games = steam_library.installed_games(self.root)
        self.assertEqual(games, [("1245620", "Elden Ring"), ("1145360", "Hades")])

    def test_skips_redistributables_and_bad_manifests(self):
        (self.root / "steamapps" / "appmanifest_228980.acf").write_text(manifest("228980", "Steamworks Common Redistributables"), encoding="utf-8")
        (self.root / "steamapps" / "appmanifest_1.acf").write_text("garbage {", encoding="utf-8")
        self.assertEqual(steam_library.installed_games(self.root), [])

    def test_missing_libraryfolders_still_scans_main_library(self):
        (self.root / "steamapps" / "libraryfolders.vdf").unlink()
        (self.root / "steamapps" / "appmanifest_570.acf").write_text(manifest("570", "Dota 2"), encoding="utf-8")
        self.assertEqual(steam_library.installed_games(self.root), [("570", "Dota 2")])


if __name__ == "__main__":
    unittest.main()
