import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, shortcuts
from gamenow.web_app import Api


def _strings(*texts: str) -> bytes:
    out = b""
    for text in texts:
        out += struct.pack("<H", len(text)) + text.encode("utf-16-le")
    return out


def make_lnk(local_path: str = "", relative: str = "", args: str = "", working: str = "",
             env_target: str = "", id_list: bool = True, unicode_info: bool = False) -> bytes:
    """A minimal shell link, laid out as Windows writes them."""
    flags = shortcuts.IS_UNICODE
    body = b""
    if id_list:
        flags |= shortcuts.HAS_ID_LIST
        items = b"\x14\x00" + b"\x1f\x50" + b"\x00" * 16 + b"\x00\x00"   # one item + terminator
        body += struct.pack("<H", len(items)) + items
    if local_path:
        flags |= shortcuts.HAS_LINK_INFO
        volume = struct.pack("<IIII", 16, 3, 0, 16)   # size, drive type, serial, label offset
        if unicode_info:
            header = 0x24
            base_ansi = b"\0"
            base_wide = local_path.encode("utf-16-le") + b"\0\0"
            vol_off = header
            base_off = vol_off + len(volume)
            suffix_off = base_off + len(base_ansi)
            wbase_off = suffix_off + 1
            wsuffix_off = wbase_off + len(base_wide)
            rest = volume + base_ansi + b"\0" + base_wide + b"\0\0"
            fields = struct.pack("<IIIIII", header, 1, vol_off, base_off, 0, suffix_off) \
                + struct.pack("<II", wbase_off, wsuffix_off)
        else:
            header = 0x1C
            base = local_path.encode("latin-1") + b"\0"
            vol_off = header
            base_off = vol_off + len(volume)
            suffix_off = base_off + len(base)
            rest = volume + base + b"\0"
            fields = struct.pack("<IIIIII", header, 1, vol_off, base_off, 0, suffix_off)
        info = fields + rest
        size = 4 + len(info)
        body += struct.pack("<I", size) + info
    texts = []
    if relative:
        flags |= shortcuts.HAS_RELATIVE_PATH
        texts.append(relative)
    if working:
        flags |= shortcuts.HAS_WORKING_DIR
        texts.append(working)
    if args:
        flags |= shortcuts.HAS_ARGUMENTS
        texts.append(args)
    body += _strings(*texts)
    if env_target:
        flags |= shortcuts.HAS_EXP_STRING
        ansi = env_target.encode("latin-1").ljust(260, b"\0")
        wide = env_target.encode("utf-16-le").ljust(520, b"\0")
        body += struct.pack("<II", 8 + 260 + 520, shortcuts.ENVIRONMENT_BLOCK) + ansi + wide
    body += struct.pack("<I", 0)   # terminal block
    header = struct.pack("<I", 0x4C) + shortcuts.LINK_CLSID + struct.pack("<I", flags)
    header = header.ljust(0x4C, b"\0")
    return header + body


class ParseTests(unittest.TestCase):
    def test_local_path_and_arguments(self):
        link = shortcuts.parse(make_lnk(r"C:\Program Files\Kodi\kodi.exe", args="-fs",
                                        working=r"C:\Program Files\Kodi"))
        self.assertEqual(link.target, r"C:\Program Files\Kodi\kodi.exe")
        self.assertEqual(link.arguments, "-fs")
        self.assertEqual(link.working_dir, r"C:\Program Files\Kodi")

    def test_unicode_local_path(self):
        link = shortcuts.parse(make_lnk("C:\\Spiele\\Café\\game.exe", unicode_info=True))
        self.assertEqual(link.target, "C:\\Spiele\\Café\\game.exe")

    def test_environment_block_wins(self):
        with mock.patch.dict("os.environ", {"LOCALAPPDATA": r"C:\Users\me\AppData\Local"}):
            link = shortcuts.parse(make_lnk(r"C:\Users\me\AppData\Local\Discord\Update.exe",
                                            args="--processStart Discord.exe",
                                            env_target=r"%LOCALAPPDATA%\Discord\Update.exe"))
        self.assertEqual(link.target.replace("/", "\\"), r"C:\Users\me\AppData\Local\Discord\Update.exe")
        self.assertEqual(link.arguments, "--processStart Discord.exe")

    def test_relative_path_resolved_against_shortcut_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Game.lnk"
            path.write_bytes(make_lnk(relative=r"..\Game\game.exe", id_list=False))
            link = shortcuts.read(path)
        self.assertTrue(link.target.lower().endswith(r"game\game.exe"))
        self.assertNotIn("..", link.target)

    def test_rejects_other_files(self):
        with self.assertRaises(shortcuts.LinkError):
            shortcuts.parse(b"MZ" + b"\0" * 100)
        with self.assertRaises(shortcuts.LinkError):
            shortcuts.parse(make_lnk(r"C:\a.exe", args="abc")[:-30])


class ScanTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "Programs"
        (self.root / "VideoLAN").mkdir(parents=True)
        (self.root / "Kodi").mkdir()
        (self.root / "Kodi" / "Kodi.lnk").write_bytes(make_lnk(r"C:\Kodi\kodi.exe"))
        (self.root / "Kodi" / "Uninstall Kodi.lnk").write_bytes(make_lnk(r"C:\Kodi\Uninstall.exe"))
        (self.root / "VideoLAN" / "VLC media player.lnk").write_bytes(make_lnk(r"C:\VLC\vlc.exe"))
        (self.root / "VideoLAN" / "Documentation.lnk").write_bytes(make_lnk(r"C:\VLC\doc.html"))
        (self.root / "VLC.lnk").write_bytes(make_lnk(r"C:\VLC\vlc.exe"))   # duplicate, shorter name
        (self.root / "broken.lnk").write_bytes(b"not a link")
        (self.root / "Discord.lnk").write_bytes(make_lnk(r"C:\Discord\Update.exe", args="--processStart Discord.exe"))

    def tearDown(self):
        self._tmp.cleanup()

    def test_scan_lists_programs_once_without_uninstallers(self):
        found = shortcuts.scan([self.root, Path(self._tmp.name) / "missing"])
        self.assertEqual([(p.name, p.folder) for p in found],
                         [("Discord", ""), ("Kodi", "Kodi"), ("VLC", "")])
        discord = found[0]
        self.assertEqual(discord.args, "--processStart Discord.exe")

    def test_wanted(self):
        self.assertTrue(shortcuts.wanted("Kodi", r"C:\Kodi\kodi.exe"))
        self.assertFalse(shortcuts.wanted("Kodi", r"C:\Kodi\kodi.html"))
        self.assertFalse(shortcuts.wanted("Uninstall Kodi", r"C:\Kodi\uninst.exe"))
        self.assertFalse(shortcuts.wanted("Kodi", r"C:\Kodi\unins000.exe"))


class ProgramTileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def test_arguments_saved_only_when_present(self):
        self.assertTrue(self.api.add_tile("program", r"C:\Discord\Update.exe", "Discord",
                                          "--processStart Discord.exe")["ok"])
        self.assertTrue(self.api.add_tile("program", r"C:\Kodi\kodi.exe", "Kodi")["ok"])
        saved = {t["name"]: t for t in json.loads(self.path.read_text())["tiles"]}
        self.assertEqual(saved["Discord"]["args"], "--processStart Discord.exe")
        self.assertNotIn("args", saved["Kodi"])
        reloaded = Api(config_path=self.path, start_threads=False)
        tile = next(t for t in reloaded.tiles if t.name == "Discord")
        self.assertEqual(tile.args, "--processStart Discord.exe")

    def test_programs_marks_added(self):
        self.api.add_tile("program", r"C:\Kodi\kodi.exe", "Kodi")
        found = [shortcuts.Program("Kodi", r"C:\Kodi\kodi.exe", "", "Kodi"),
                 shortcuts.Program("VLC", r"C:\VLC\vlc.exe", "", "")]
        with mock.patch.object(shortcuts, "scan", return_value=found):
            result = self.api.programs()["programs"]
        self.assertEqual([(p["name"], p["added"]) for p in result], [("Kodi", True), ("VLC", False)])

    def test_program_launch_passes_arguments(self):
        from gamenow import launcher
        tile = config.Tile(config.PROGRAM, "Discord", r"C:\Discord\Update.exe", args="--processStart Discord.exe")
        with mock.patch("os.path.isfile", return_value=True), \
                mock.patch("subprocess.Popen") as popen, \
                mock.patch.object(launcher.win, "child_env", return_value={}):
            popen.return_value.pid = 42
            launcher.launch(tile)
        self.assertEqual(popen.call_args[0][0], '"C:\\Discord\\Update.exe" --processStart Discord.exe')


if __name__ == "__main__":
    unittest.main()
