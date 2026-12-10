"""Milestones 20-21: the supervisor (watchdog, safe mode, rollback) and safe updates."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import supervision, supervisor, updater
from gamenow.supervisor import EXIT_OK, EXIT_RESTART, Policy


class PolicyTests(unittest.TestCase):
    def test_chosen_exit_and_restart_request(self):
        p = Policy()
        self.assertEqual(p.after_exit(EXIT_OK, 0, False, False), "stop")
        self.assertEqual(p.after_exit(EXIT_RESTART, 0, False, False), "restart")

    def test_three_crashes_then_safe_mode_or_rollback(self):
        p = Policy()
        self.assertEqual([p.after_exit(1, t, False, False) for t in (0, 10, 20)], ["restart", "restart", "safe"])
        p = Policy()
        self.assertEqual([p.after_exit(-1, t, False, True) for t in (0, 10, 20)], ["restart", "restart", "rollback"])

    def test_crashes_far_apart_are_forgiven(self):
        p = Policy()
        self.assertEqual([p.after_exit(1, t, False, False) for t in (0, 200, 400, 600)], ["restart"] * 4)

    def test_a_restart_request_clears_the_count(self):
        p = Policy()
        p.after_exit(1, 0, False, False)
        p.after_exit(1, 1, False, False)
        p.after_exit(EXIT_RESTART, 2, False, False)
        self.assertEqual(p.after_exit(1, 3, False, False), "restart")

    def test_safe_mode_crash_hands_over_to_windows(self):
        self.assertEqual(Policy().after_exit(1, 0, True, False), "desktop")

    def test_escape_combination(self):
        self.assertTrue(supervisor.escape_held(0x0030))
        self.assertTrue(supervisor.escape_held(0x0030 | 0x1000))
        self.assertFalse(supervisor.escape_held(0x0020))


class SuperviseLoopTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.data = self.dir / "data"
        self.data.mkdir()
        self.app = self.dir / "GameNow.exe"
        self.app.write_bytes(b"new")
        self.desktop = mock.Mock()
        self.notify = mock.Mock()

    def tearDown(self):
        self._tmp.cleanup()

    def run_with(self, codes, shell=True):
        seen = []

        def runner(app, safe, pads, until, log):
            seen.append("safe" if safe else "normal")
            return codes.pop(0)
        with mock.patch.object(supervisor, "_Pads"):
            why = supervisor.supervise(self.app, shell, self.data, runner=runner, clock=lambda: 0,
                                       sleep=lambda s: None, desktop=self.desktop, notify=self.notify)
        return why, seen

    def test_chosen_exit_as_shell_starts_the_desktop(self):
        self.assertEqual(self.run_with([0]), ("exit", ["normal"]))
        self.desktop.assert_called_once()

    def test_chosen_exit_at_sign_in_leaves_windows_alone(self):
        self.assertEqual(self.run_with([0], shell=False)[0], "exit")
        self.desktop.assert_not_called()

    def test_crashes_then_safe_mode_then_desktop(self):
        why, seen = self.run_with([1, 1, 1, 1])
        self.assertEqual((why, seen), ("desktop", ["normal"] * 3 + ["safe"]))
        self.desktop.assert_called_once()
        self.notify.assert_called_once()

    def test_safe_mode_then_back_to_normal(self):
        why, seen = self.run_with([1, 1, 1, EXIT_RESTART, 0])
        self.assertEqual(seen, ["normal"] * 3 + ["safe", "normal"])
        self.assertEqual(why, "exit")

    def test_escape_at_boot(self):
        self.assertEqual(self.run_with(["escape"])[0], "escape")
        self.desktop.assert_called_once()

    def test_missing_exe(self):
        self.app.unlink()
        self.assertEqual(self.run_with([])[0], "missing")
        self.desktop.assert_called_once()

    def test_failed_update_is_rolled_back_with_its_settings(self):
        supervisor.previous_exe(self.app).write_bytes(b"old")
        (self.data / "config.json").write_text('{"new": true}')
        (self.data / supervisor.PRE_UPDATE).write_text('{"old": true}')
        supervisor.write_json(self.data / supervisor.HEALTH, {"build": "abc1234def", "healthy": False})
        why, seen = self.run_with([1, 1, 1, 0])
        self.assertEqual(seen, ["normal"] * 4)          # rolled back, then started normally
        self.assertEqual(self.app.read_bytes(), b"old")
        self.assertEqual(self.app.with_name("GameNow.bad.exe").read_bytes(), b"new")
        self.assertEqual(json.loads((self.data / "config.json").read_text()), {"old": True})
        self.assertTrue(list(self.data.glob("config.rolled-back-*.json")))
        self.assertIn("abc1234def", supervisor.read_json(self.data / supervisor.STATE)["skip_builds"])

    def test_no_rollback_once_the_update_was_healthy(self):
        supervisor.previous_exe(self.app).write_bytes(b"old")
        supervisor.write_json(self.data / supervisor.HEALTH, {"build": "abc", "healthy": True})
        why, seen = self.run_with([1, 1, 1, 0])
        self.assertEqual(seen[3], "safe")
        self.assertEqual(self.app.read_bytes(), b"new")


@unittest.skipIf(os.name == "nt", "uses a shell script as the 'exe'")
class RunOnceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.app = Path(self._tmp.name) / "fake-gamenow"
        self.app.write_text(f"#!{sys.executable}\nimport os, sys\n"
                            "sys.exit(42 if os.environ.get('GAMENOW_SUPERVISED') == '1' and '--safe-mode' in sys.argv else 7)\n")
        self.app.chmod(self.app.stat().st_mode | stat.S_IEXEC)

    def tearDown(self):
        self._tmp.cleanup()

    def test_exit_code_marker_and_safe_mode_argument(self):
        pads = mock.Mock(buttons=lambda: 0)
        log = mock.Mock()
        self.assertEqual(supervisor.run_once(self.app, False, pads, 0, log, hung=lambda: False), 7)
        self.assertEqual(supervisor.run_once(self.app, True, pads, 0, log, hung=lambda: False), 42)

    def test_a_hang_is_ended(self):
        self.app.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(30)\n")
        clock = iter(range(0, 1000, 10))
        with mock.patch.object(supervisor, "_kill_tree", side_effect=lambda pid: os.kill(pid, 9)):
            code = supervisor.run_once(self.app, False, mock.Mock(buttons=lambda: 0), 0, mock.Mock(),
                                       clock=lambda: next(clock), sleep=lambda s: None, hung=lambda: True)
        self.assertEqual(code, -1)


class HealthTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_first_run_of_a_new_build_keeps_the_settings_from_before(self):
        (self.dir / "config.json").write_text('{"v": 1}')
        self.assertFalse(supervision.started("aaaaaaa1", self.dir))      # first ever: nothing to keep
        self.assertFalse((self.dir / supervisor.PRE_UPDATE).exists())
        supervision.mark_healthy("aaaaaaa1", self.dir)
        self.assertTrue(supervision.is_healthy("aaaaaaa1", self.dir))
        self.assertTrue(supervision.started("bbbbbbb2", self.dir))       # an update
        self.assertEqual((self.dir / supervisor.PRE_UPDATE).read_text(), '{"v": 1}')
        self.assertFalse(supervision.is_healthy("bbbbbbb2", self.dir))
        self.assertFalse(supervision.started("bbbbbbb2", self.dir))      # same build again

    def test_rollback_notice_once_and_skipped_builds(self):
        supervisor.write_json(self.dir / supervisor.STATE, {"skip_builds": ["abc1234ffff"], "rolled_back_at": 5})
        self.assertEqual(supervision.skipped_builds(self.dir), {"abc1234ffff"})
        self.assertIn("previous version", supervision.rolled_back_notice(self.dir))
        self.assertEqual(supervision.rolled_back_notice(self.dir), "")

    def test_install_copies_only_when_changed(self):
        bundle = self.dir / "bundle"
        bundle.mkdir()
        (bundle / supervision.SUPERVISOR_EXE).write_bytes(b"v1")
        local = self.dir / "local"
        with mock.patch.object(sys, "_MEIPASS", str(bundle), create=True), \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": str(local)}):
            path = supervision.install()
            self.assertEqual(path.read_bytes(), b"v1")
            mtime = path.stat().st_mtime_ns
            supervision.install()
            self.assertEqual(path.stat().st_mtime_ns, mtime)
            (bundle / supervision.SUPERVISOR_EXE).write_bytes(b"v2")
            supervision.install()
            self.assertEqual(path.read_bytes(), b"v2")
            with mock.patch.object(supervision.config, "APP_DIR", self.dir):
                cmd = supervision.command("shell", app=r"C:\Games\GameNow.exe")
            self.assertEqual(cmd, f'"{path}" --mode shell --app "C:\\Games\\GameNow.exe"')

    def test_no_supervisor_in_a_source_run(self):
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.dir)}):
            self.assertIsNone(supervision.install())
            self.assertIsNone(supervision.command("startup"))


class UpdateTests(unittest.TestCase):
    def test_numbered_tags(self):
        self.assertEqual((updater.tag_number("build-120-abcdef1"), updater.tag_sha("build-120-abcdef1")),
                         (120, "abcdef1"))
        self.assertEqual((updater.tag_number("build-abcdef1"), updater.tag_sha("build-abcdef1")), (0, "abcdef1"))

    def test_never_downgrade(self):
        self.assertTrue(updater.is_newer("x" * 40, "build-121-abcdef1", 120))
        self.assertFalse(updater.is_newer("x" * 40, "build-120-abcdef1", 120))
        self.assertFalse(updater.is_newer("x" * 40, "build-119-abcdef1", 120))
        self.assertFalse(updater.is_newer("x" * 40, "build-abcdef1", 120))        # an old-style tag
        self.assertTrue(updater.is_newer("1234567aaa", "build-5-abcdef1"))         # pre-numbering build
        self.assertFalse(updater.is_newer("abcdef1aaa", "build-5-abcdef1"))        # itself

    def test_release_without_checksum_is_refused(self):
        info = updater.UpdateInfo("build-5-abcdef1", "https://api.github.com/x", "")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(updater, "_no_redirect") as net:
            with self.assertRaises(updater.UpdateError):
                updater.download(info, "", Path(tmp) / "new.exe")
        net.open.assert_not_called()

    def test_supervised_install_leaves_the_restart_to_the_supervisor(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "GameNow.exe"
            new = Path(tmp) / "GameNow.new.exe"
            target.write_bytes(b"old")
            new.write_bytes(b"new")
            with mock.patch.object(updater, "restart") as restart:
                self.assertEqual(updater.install_and_restart(new, target, supervised=True), "supervised")
            restart.assert_not_called()
            self.assertEqual(target.read_bytes(), b"new")
            self.assertEqual(target.with_name("GameNow.old.exe").read_bytes(), b"old")

    def test_helper_script_keeps_the_previous_version(self):
        script = updater.build_swap_script(Path(r"C:\G\GameNow.new.exe"), Path(r"C:\G\GameNow.exe"), 1)
        self.assertIn(r'copy /Y "C:\G\GameNow.exe" "C:\G\GameNow.old.exe"', script)


class SafeModeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        from gamenow.web_app import Api
        self.path = Path(self._tmp.name) / "config.json"
        Api(config_path=self.path, start_threads=False).add_tile("steam", "1", "Kept")
        self.api = Api(config_path=self.path, start_threads=False, safe_mode=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_state_and_ways_out(self):
        self.assertEqual(self.api.state()["safeMode"], {"rollback": False})
        self.assertIn("no previous version", self.api.activate("action:safe-rollback")["message"])
        self.api.activate("action:safe-reset")
        self.assertEqual(self.api.exit_code, EXIT_RESTART)
        self.assertFalse(self.path.exists())
        kept = list(self.path.parent.glob("config.corrupt-*.json"))
        self.assertEqual(len(kept), 1)
        self.assertIn("Kept", kept[0].read_text())

    def test_normal_start_has_no_safe_mode(self):
        from gamenow.web_app import Api
        self.assertIsNone(Api(config_path=self.path, start_threads=False).state()["safeMode"])

    def test_chosen_exit_code(self):
        from gamenow.web_app import Api
        self.api.activate("action:exit")
        self.assertEqual(self.api.exit_code, EXIT_OK)
        self.assertTrue(self.api._shutdown.is_set())
        self.api.activate("action:safe-restart")
        self.assertEqual(self.api.exit_code, EXIT_OK)  # a closed instance cannot restart itself
        fresh = Api(config_path=self.path, start_threads=False, safe_mode=True)
        fresh.activate("action:safe-restart")
        self.assertEqual(fresh.exit_code, EXIT_RESTART)


if __name__ == "__main__":
    unittest.main()
