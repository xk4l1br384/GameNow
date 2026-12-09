import tempfile
import unittest
from collections import namedtuple
from pathlib import Path

from gamenow import steam_library
from gamenow.services import storage

Part = namedtuple("Part", "device mountpoint fstype opts")
Usage = namedtuple("Usage", "total used free percent")


def manifest(folder: Path, appid: str, name: str, **fields) -> None:
    body = "".join(f'\t"{k}"\t\t"{v}"\n' for k, v in fields.items())
    (folder / f"appmanifest_{appid}.acf").write_text(
        f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n{body}}}\n', encoding="utf-8")


class SteamTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        apps = self.root / "steamapps"
        apps.mkdir()
        manifest(apps, "10", "Small", SizeOnDisk=1000, StateFlags=4)
        manifest(apps, "20", "Huge", SizeOnDisk=90_000_000_000, StateFlags=4)
        manifest(apps, "30", "Updating", SizeOnDisk=5, StateFlags=4 | 0x400 | 0x100000,
                 BytesDownloaded=250, BytesToDownload=1000)
        manifest(apps, "40", "Paused", StateFlags=4 | 0x200, BytesDownloaded=0, BytesToDownload=0)
        manifest(apps, "50", "Queued", StateFlags=4 | 0x2)
        manifest(apps, "228980", "Steamworks Common Redistributables", SizeOnDisk=10, StateFlags=4)
        (apps / "appmanifest_99.acf").write_text("not vdf {{{", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_sizes_largest_first(self):
        sizes = steam_library.game_sizes(self.root)
        self.assertEqual(sizes[0]["name"], "Huge")
        self.assertNotIn("228980", [g["appid"] for g in sizes])

    def test_downloads(self):
        dl = steam_library.downloads(self.root)
        self.assertEqual([(d["name"], d["state"]) for d in dl],
                         [("Updating", "downloading"), ("Paused", "paused"), ("Queued", "queued")])
        self.assertEqual(dl[0]["percent"], 25)
        self.assertIsNone(dl[1]["percent"])

    def test_size_text(self):
        self.assertEqual(steam_library.size_text(512), "512 B")
        self.assertEqual(steam_library.size_text(1536 * 1024 * 1024), "1.5 GB")
        self.assertEqual(steam_library.size_text(2 * 1024 ** 4), "2.0 TB")


class DriveTests(unittest.TestCase):
    def test_fixed_drives_only_with_low_space_flag(self):
        parts = [Part("C:\\", "C:\\", "NTFS", "rw,fixed"), Part("D:\\", "D:\\", "", "cdrom"),
                 Part("E:\\", "E:\\", "FAT32", "rw,removable"), Part("F:\\", "F:\\", "NTFS", "rw,fixed")]
        sizes = {"C:\\": Usage(1000, 950, 50, 95.0), "F:\\": Usage(1000, 100, 900, 10.0)}

        def usage(path):
            return sizes[path]
        out = storage.drives(parts, usage)
        self.assertEqual([d["name"] for d in out], ["C:", "F:"])
        self.assertTrue(out[0]["low"])
        self.assertFalse(out[1]["low"])
        self.assertEqual(out[0]["percent"], 95)

    def test_unreadable_drive_skipped(self):
        def usage(path):
            raise OSError("not ready")
        self.assertEqual(storage.drives([Part("C:\\", "C:\\", "NTFS", "rw,fixed")], usage), [])


if __name__ == "__main__":
    unittest.main()
