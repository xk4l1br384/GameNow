import tempfile
import unittest
from unittest import mock
from pathlib import Path

from gamenow import updater

SHA = "a" * 64


def release(tag="build-1234567", assets=("GameNow.exe",), body=f"Automated build\n\nSHA256: {SHA}"):
    return {
        "tag_name": tag,
        "body": body,
        "assets": [{"name": n, "url": f"https://api.github.com/repos/x/y/releases/assets/{i}"}
                   for i, n in enumerate(assets)],
    }


class UpdaterTests(unittest.TestCase):
    def test_parse_release_reads_asset_and_checksum(self):
        info = updater.parse_release(release())
        self.assertEqual(info.tag, "build-1234567")
        self.assertTrue(info.asset_url.endswith("/0"))
        self.assertEqual(info.sha256, SHA)

    def test_parse_release_rejects_missing_exe_or_wrong_tag(self):
        self.assertIsNone(updater.parse_release(release(assets=("other.zip",))))
        self.assertIsNone(updater.parse_release(release(tag="v1.0")))

    def test_checksum_is_optional(self):
        self.assertEqual(updater.parse_release(release(body="no checksum here")).sha256, "")

    def test_is_newer_compares_build_stamp(self):
        self.assertFalse(updater.is_newer("1234567890abcdef", "build-1234567"))
        self.assertTrue(updater.is_newer("1234567890abcdef", "build-fedcba9"))
        self.assertTrue(updater.is_newer("dev", "build-1234567"))

    def test_swap_script_waits_moves_and_restarts(self):
        script = updater.build_swap_script(Path(r"C:\GameNow\GameNow.new.exe"), Path(r"C:\GameNow\GameNow.exe"),
                                           4242, Path(r"C:\AppData\GameNow\gamenow.log"))
        self.assertIn('PID eq 4242', script)
        self.assertIn('move /Y "C:\\GameNow\\GameNow.new.exe" "C:\\GameNow\\GameNow.exe"', script)
        self.assertIn('start "" "C:\\GameNow\\GameNow.exe"', script)
        self.assertIn('del "%~f0"', script)

    def test_swap_script_waits_are_bounded_and_always_restart(self):
        script = updater.build_swap_script(Path(r"C:\G\new.exe"), Path(r"C:\G\GameNow.exe"), 1, Path(r"C:\l.log"))
        # No console in the helper, so no `timeout`; ping is the sleep.
        self.assertNotIn("timeout", script)
        self.assertIn("ping -n 2 127.0.0.1", script)
        self.assertIn("if %n% geq 60", script)
        self.assertIn("if %n% geq 30", script)
        self.assertIn('if not exist "C:\\G\\new.exe"', script)
        # Every failure path jumps to :start, which launches GameNow.
        self.assertEqual(script.count("goto start"), 4)
        self.assertLess(script.index(":start"), script.index('start "" "C:\\G\\GameNow.exe"'))
        self.assertIn("\r\n", script)

    def test_download_path_next_to_exe_when_writable(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "GameNow.exe"
            self.assertEqual(updater.download_path(target), Path(d) / "GameNow.new.exe")
            self.assertEqual(list(Path(d).iterdir()), [])  # write test cleaned up

    def test_download_path_falls_back_to_app_dir(self):
        target = Path("/nonexistent-folder-for-gamenow-test/GameNow.exe")
        self.assertEqual(updater.download_path(target), updater.config.APP_DIR / "GameNow.new.exe")

    def test_swap_in_place_renames_running_exe_aside(self):
        with tempfile.TemporaryDirectory() as d:
            target, new = Path(d) / "GameNow.exe", Path(d) / "GameNow.new.exe"
            target.write_bytes(b"old")
            new.write_bytes(b"new")
            old = updater.swap_in_place(new, target)
            self.assertEqual(target.read_bytes(), b"new")
            self.assertEqual(old.read_bytes(), b"old")
            self.assertEqual(old.name, "GameNow.old.exe")
            self.assertFalse(new.exists())

    def test_swap_in_place_restores_name_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "GameNow.exe"
            target.write_bytes(b"old")
            with self.assertRaises(OSError):
                updater.swap_in_place(Path(d) / "missing.exe", target)
            self.assertEqual(target.read_bytes(), b"old")
            self.assertFalse((Path(d) / "GameNow.old.exe").exists())

    def test_install_falls_back_to_helper_when_swap_fails(self):
        with mock.patch.object(updater, "swap_in_place", side_effect=OSError("nope")), \
                mock.patch.object(updater, "apply_update") as helper, \
                mock.patch.object(updater, "restart") as restart:
            how = updater.install_and_restart(Path("n.exe"), Path("t.exe"))
        self.assertEqual(how, "helper")
        helper.assert_called_once()
        restart.assert_not_called()

    def test_install_in_place_restarts(self):
        with mock.patch.object(updater, "swap_in_place", return_value=Path("GameNow.old.exe")), \
                mock.patch.object(updater, "apply_update") as helper, \
                mock.patch.object(updater, "restart") as restart:
            how = updater.install_and_restart(Path("n.exe"), Path("t.exe"))
        self.assertEqual(how, "in place")
        restart.assert_called_once_with(Path("t.exe"))
        helper.assert_not_called()

    def test_cleanup_old_removes_leftovers_only(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "GameNow.exe"
            for name in ("GameNow.exe", "GameNow.old.exe", "GameNow.old-123.exe", "Other.exe"):
                (Path(d) / name).write_bytes(b"x")
            updater.cleanup_old(target)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["GameNow.exe", "Other.exe"])

    def test_wait_for_previous_ignores_normal_starts(self):
        updater.wait_for_previous(["GameNow.exe"])            # returns at once
        updater.wait_for_previous(["GameNow.exe", "--after-update", "notanumber"])

if __name__ == "__main__":
    unittest.main()


class ChildEnvTests(unittest.TestCase):
    def test_started_gamenow_unpacks_its_own_copy(self):
        from unittest import mock
        from gamenow import win
        fake = {"PATH": "C:\\Windows", "_PYI_APPLICATION_HOME_DIR": "C:\\Temp\\_MEI123",
                "_PYI_ARCHIVE_FILE": "C:\\GameNow\\GameNow.exe", "_MEIPASS2": "C:\\Temp\\_MEI123"}
        with mock.patch.dict(win.os.environ, fake, clear=True):
            env = win.child_env()
        self.assertEqual(env, {"PATH": "C:\\Windows", "PYINSTALLER_RESET_ENVIRONMENT": "1"})
