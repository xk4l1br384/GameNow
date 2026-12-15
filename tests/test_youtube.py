import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import config, launcher, log, padmodes, safeio, stock, system, win
from gamenow.api import Api
from gamenow.services import session
from gamenow.web_app import MenuApi, PageApi


class FallbackUrlTests(unittest.TestCase):
    def test_strips_tv(self):
        self.assertEqual(launcher.tv_fallback_url("https://www.youtube.com/tv"), "https://www.youtube.com/")
        self.assertEqual(launcher.tv_fallback_url("https://www.youtube.com/tv/#/"), "https://www.youtube.com/")
        self.assertEqual(launcher.tv_fallback_url("https://example.com/tvshows"), "https://example.com/tvshows/")


class ConfigMigrationTests(unittest.TestCase):
    def test_defaults_and_legacy_migration(self):
        self.assertEqual(config.settings_from(None)["youtube_player"], "edge_tv")
        self.assertTrue(config.settings_from(None)["youtube_tv"])
        s_false = config.settings_from({"settings": {"youtube_tv": False}})
        self.assertEqual(s_false["youtube_player"], "website")
        self.assertFalse(s_false["youtube_tv"])
        s_invalid = config.settings_from({"settings": {"youtube_player": "other", "youtube_tv": False}})
        self.assertEqual(s_invalid["youtube_player"], "website")
        s_conflict = config.settings_from({"settings": {"youtube_player": "website", "youtube_tv": True}})
        self.assertEqual(s_conflict["youtube_player"], "website")
        self.assertFalse(s_conflict["youtube_tv"])
        s_conflict_edge = config.settings_from({"settings": {"youtube_player": "edge_tv", "youtube_tv": False}})
        self.assertEqual(s_conflict_edge["youtube_player"], "edge_tv")
        self.assertTrue(s_conflict_edge["youtube_tv"])

    def test_mirror_keeps_last_browser_choice_while_vacuumtube_selected(self):
        for prior_tv in (True, False):
            loaded = config.settings_from({"settings": {"youtube_player": "vacuumtube", "youtube_tv": prior_tv}})
            self.assertEqual(loaded["youtube_player"], "vacuumtube")
            self.assertEqual(loaded["youtube_tv"], prior_tv)

    def test_path_field_validation_and_rollback_round_trip(self):
        bad_nul = config.settings_from({"settings": {"youtube_vacuumtube_path": "C:\\a\x00b\\VacuumTube.exe"}})
        self.assertEqual(bad_nul["youtube_vacuumtube_path"], "")
        bad_len = config.settings_from({"settings": {"youtube_vacuumtube_path": "C:\\" + ("a" * 1100)}})
        self.assertEqual(bad_len["youtube_vacuumtube_path"], "")
        bad_type = config.settings_from({"settings": {"youtube_vacuumtube_path": 123}})
        self.assertEqual(bad_type["youtube_vacuumtube_path"], "")
        # Missing file at load time (offline drive) does NOT erase stored path.
        kept = config.settings_from({"settings": {"youtube_vacuumtube_path": r"Z:\Missing\VacuumTube.exe"}})
        self.assertEqual(kept["youtube_vacuumtube_path"], r"Z:\Missing\VacuumTube.exe")


class VacuumTubeValidatorAndLaunchTests(unittest.TestCase):
    def test_validates_local_paths_with_spaces_and_unicode_and_rejects_unsafe_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            sub = Path(tmp) / "Café Apps"
            sub.mkdir()
            exe = sub / "VacuumTube.exe"
            exe.write_bytes(b"MZ")
            other = sub / "OtherApp.exe"
            other.write_bytes(b"MZ")
            subdir = sub / "VacuumTube.exe.dir"
            subdir.mkdir()

            ok, reason, resolved = launcher.validate_vacuumtube_path(
                str(exe),
                drive_type=lambda _p: 3,
                is_windows=True,
                realpath=lambda p: p,
            )
            self.assertTrue(ok)
            self.assertEqual(reason, "ok")
            self.assertEqual(resolved, str(exe))

            bad_cases = [
                ("", "unset"),
                ("   ", "unset"),
                (r"VacuumTube.exe", "invalid"),
                (r"C:VacuumTube.exe", "invalid"),
                (r'"C:\Apps\VacuumTube.exe"', "invalid"),
                (r"file:///C:/Apps/VacuumTube.exe", "invalid"),
                (r"%NO_SUCH_VAR_12345%\VacuumTube.exe", "invalid"),
                (str(exe) + ":ads", "invalid"),
                ("C:\\Apps\\\nVacuumTube.exe", "invalid"),
                ("C:\\" + ("a" * 1025) + "\\VacuumTube.exe", "invalid"),
                (r"\\server\share\VacuumTube.exe", "remote"),
                (r"\\?\C:\Apps\VacuumTube.exe", "remote"),
                (r"\\.\C:\Apps\VacuumTube.exe", "remote"),
                (str(other), "wrong_exe"),
                (str(exe) + ".missing.exe", "wrong_exe"),
                (str(sub / "Missing" / "VacuumTube.exe"), "wrong_exe" if False else "missing"),
            ]
            for raw, expected in bad_cases:
                with self.subTest(raw=raw):
                    ok_i, reason_i, path_i = launcher.validate_vacuumtube_path(
                        raw,
                        drive_type=lambda _p: 3,
                        is_windows=True,
                        realpath=lambda p: p,
                    )
                    self.assertFalse(ok_i)
                    self.assertEqual(reason_i, expected)
                    self.assertEqual(path_i, "")
                    self.assertNotIn(tmp, reason_i)

            # Directory named VacuumTube.exe
            dir_exe = sub / "dir" / "VacuumTube.exe"
            dir_exe.mkdir(parents=True)
            self.assertEqual(
                launcher.validate_vacuumtube_path(str(dir_exe), drive_type=lambda _p: 3, is_windows=True)[:2],
                (False, "not_file"),
            )

            # Mapped remote drive (DRIVE_REMOTE = 4)
            self.assertEqual(
                launcher.validate_vacuumtube_path(str(exe), drive_type=lambda _p: 4, is_windows=True)[:2],
                (False, "remote"),
            )

            # Symlink / realpath resolving to UNC remote share, non-.exe, or renamed .exe
            is_file_calls = []
            self.assertEqual(
                launcher.validate_vacuumtube_path(
                    str(exe), drive_type=lambda _p: 3, is_windows=True,
                    realpath=lambda _p: r"\\remote\share\VacuumTube.exe",
                    is_file=lambda p: (is_file_calls.append(p), True)[1],
                )[:2],
                (False, "remote"),
            )
            self.assertEqual(is_file_calls, [])   # remote redirect rejected before probing file
            self.assertEqual(
                launcher.validate_vacuumtube_path(
                    str(exe), drive_type=lambda _p: 3, is_windows=True,
                    realpath=lambda _p: r"C:\Apps\payload.bat",
                )[:2],
                (False, "wrong_exe"),
            )
            # Symlink/redirect pointing to a different .exe filename is rejected (Dotto #5 / Claude #2)
            self.assertEqual(
                launcher.validate_vacuumtube_path(
                    str(exe), drive_type=lambda _p: 3, is_windows=True,
                    realpath=lambda _p: r"C:\Apps\Other.exe",
                )[:2],
                (False, "wrong_exe"),
            )
            # Unknown drive type (None) fails closed
            self.assertEqual(
                launcher.validate_vacuumtube_path(str(exe), drive_type=lambda _p: None, is_windows=True)[:2],
                (False, "remote"),
            )
            # Failed realpath (OSError) fails closed
            self.assertEqual(
                launcher.validate_vacuumtube_path(
                    str(exe), drive_type=lambda _p: 3, is_windows=True,
                    realpath=mock.Mock(side_effect=OSError("bad link")),
                )[:2],
                (False, "invalid"),
            )
            # Directory alias returns canonical resolved path
            canonical = r"C:\RealTarget\VacuumTube.exe"
            ok_c, reason_c, path_c = launcher.validate_vacuumtube_path(
                str(exe), drive_type=lambda _p: 3, is_windows=True,
                realpath=lambda _p: canonical,
                is_dir=lambda _p: False,
                is_file=lambda p: p == canonical,
            )
            self.assertEqual((ok_c, reason_c, path_c), (True, "ok", canonical))
            # Apostrophe in profile folder name is accepted (Claude #1, no shell used)
            apos_path = r"C:\Users\O'Neil\AppData\Local\Programs\VacuumTube\VacuumTube.exe"
            ok_a, reason_a, path_a = launcher.validate_vacuumtube_path(
                apos_path, drive_type=lambda _p: 3, is_windows=True,
                realpath=lambda p: p, is_dir=lambda _p: False, is_file=lambda _p: True,
            )
            self.assertEqual((ok_a, reason_a, path_a), (True, "ok", apos_path))
            # Production default realpath uses strict=True so OS resolution failures fail closed.
            with mock.patch.object(launcher.os.path, "realpath", side_effect=PermissionError("access denied")) as rp:
                self.assertEqual(
                    launcher.validate_vacuumtube_path(str(exe), drive_type=lambda _p: 3, is_windows=True)[:2],
                    (False, "invalid"),
                )
                self.assertTrue(rp.call_args.kwargs.get("strict"))
            with mock.patch.object(launcher.os.path, "realpath", side_effect=FileNotFoundError("gone")):
                self.assertEqual(
                    launcher.validate_vacuumtube_path(str(exe), drive_type=lambda _p: 3, is_windows=True)[:2],
                    (False, "missing"),
                )
            with mock.patch.dict(os.environ, {"VT_HUGE": "A" * (config.YOUTUBE_PATH_MAX + 50)}):
                self.assertEqual(
                    launcher.validate_vacuumtube_path(
                        r"C:\%VT_HUGE%\VacuumTube.exe", drive_type=lambda _p: 3, is_windows=True,
                    )[:2],
                    (False, "invalid"),
                )

    def test_launch_vacuumtube_uses_exact_fullscreen_argv_list_without_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "VT Café"
            folder.mkdir()
            exe = folder / "VacuumTube.exe"
            exe.write_bytes(b"MZ")
            fake_proc = mock.Mock(pid=4321)
            with mock.patch.object(launcher, "validate_vacuumtube_path", return_value=(True, "ok", str(exe))), \
                    mock.patch.object(launcher.subprocess, "Popen", return_value=fake_proc) as popen, \
                    mock.patch.object(win, "child_env", return_value={"ENV": "1"}):
                _probe, timeout = launcher.launch_vacuumtube(str(exe))
            self.assertEqual(timeout, 20.0)
            popen.assert_called_once()
            args, kwargs = popen.call_args
            self.assertEqual(args[0], [str(exe), "--fullscreen"])
            self.assertFalse(kwargs.get("shell", False))
            self.assertEqual(kwargs.get("cwd"), str(folder))
            self.assertEqual(kwargs.get("env"), {"ENV": "1"})

    def test_detect_vacuumtube_path(self):
        self.assertEqual(launcher.detect_vacuumtube_path(("a",), lambda _p: (False, "missing", "")), "")
        self.assertEqual(
            launcher.detect_vacuumtube_path(("a", "b"), lambda p: (p == "b", "ok", "B_PATH")),
            "B_PATH",
        )


class LaunchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.js = []
        self.api._run_js = self.js.append

    def tearDown(self):
        self._tmp.cleanup()

    def _launch(self, edge):
        with mock.patch.object(launcher, "edge_path", return_value=edge), \
                mock.patch.object(self.api, "_open_web", return_value={"refresh": False}) as web, \
                mock.patch.object(launcher, "launch", return_value=(lambda: True, 30.0)) as launch, \
                mock.patch.object(self.api, "_switch_to_running", return_value=False):
            self.api.activate("stock-youtube")
        return web, launch

    def test_tv_interface_with_edge(self):
        web, launch = self._launch("msedge.exe")
        web.assert_not_called()
        launch.assert_called_once()

    def test_regular_site_without_edge(self):
        web, launch = self._launch(None)
        launch.assert_not_called()
        self.assertEqual(web.call_args[0][0].target, "https://www.youtube.com/")

    def test_regular_site_when_chosen(self):
        r = self.api.activate("action:youtube-player:website")
        self.assertEqual(r["player"], "website")
        self.assertFalse(self.api.settings["youtube_tv"])
        web, launch = self._launch("msedge.exe")
        launch.assert_not_called()
        web.assert_called_once()
        # Switching to VacuumTube preserves last browser value (False) and switching back keeps edge_tv mirror.
        self.api.activate("action:youtube-player:vacuumtube")
        self.assertFalse(self.api.settings["youtube_tv"])
        self.api.activate("action:youtube-player:edge_tv")
        self.assertTrue(self.api.settings["youtube_tv"])

    def test_invalid_player_mode_and_browse_cancel_and_atomic_save_failure(self):
        self.assertEqual(self.api.activate("action:youtube-player:bogus")["message"], "Unknown setting.")
        self.assertEqual(self.api.settings["youtube_player"], "edge_tv")

        with mock.patch.object(self.api, "pick_exe", return_value=""):
            r = self.api.activate("action:youtube-vacuumtube-browse")
        self.assertTrue(r["cancelled"])
        self.assertEqual(self.api.settings["youtube_player"], "edge_tv")

        with mock.patch.object(self.api, "pick_exe", return_value=r"C:\SecretUser\Other.exe"):
            r = self.api.activate("action:youtube-vacuumtube-browse")
        self.assertIn("error", r)
        self.assertNotIn("SecretUser", r["error"])
        self.assertEqual(self.api.settings["youtube_player"], "edge_tv")
        self.assertEqual(self.api.settings["youtube_vacuumtube_path"], "")

        with mock.patch.object(safeio, "write_text", side_effect=OSError("disk full")):
            r = self.api.activate("action:youtube-player:website")
        self.assertTrue(self.api.save_failed)
        self.assertIn("could not be saved", r["error"])

    def test_vacuumtube_setup_browse_and_failures_hide_paths_from_ui_and_logs(self):
        secret_dir = Path(self._tmp.name) / "OwnerSecretName"
        secret_dir.mkdir()
        exe = secret_dir / "VacuumTube.exe"
        exe.write_bytes(b"MZ")
        log_buf = io.StringIO()

        with mock.patch.object(log, "write", side_effect=lambda msg: log_buf.write(msg + "\n")):
            # Unset path -> 3-choice prompt, no _open_web, and preserves any existing deferred _focus_after
            self.api._focus_after = "recent:other-app"
            self.api.activate("action:youtube-player:vacuumtube")
            with mock.patch.object(self.api, "_open_web") as web:
                r = self.api.activate("stock-youtube")
            web.assert_not_called()
            self.assertEqual(r["youtubeSetup"]["id"], "stock-youtube")
            self.assertEqual(r["youtubeSetup"]["reason"], "unset")
            self.assertIsInstance(r["youtubeSetup"]["attempt"], int)
            self.assertEqual(self.api._focus_after, "recent:other-app")

            # Browse picks VacuumTube.exe cleanly (never passes path across PageApi)
            with mock.patch.object(self.api, "pick_exe", return_value=str(exe)), \
                    mock.patch.object(launcher, "validate_vacuumtube_path", return_value=(True, "ok", str(exe))):
                res = self.api.activate("action:youtube-vacuumtube-browse")
            self.assertEqual((res["player"], res["pathStatus"]), ("vacuumtube", "ok"))
            self.assertNotIn("OwnerSecretName", json.dumps(res))

            # Missing file after save -> 3-choice prompt
            exe.unlink()
            with mock.patch.object(self.api, "_open_web") as web:
                r2 = self.api.activate("stock-youtube")
            web.assert_not_called()
            self.assertEqual(r2["youtubeSetup"]["reason"], "missing")

            # OSError during launch -> 3-choice prompt, path absent from logs
            exe.write_bytes(b"MZ")
            with mock.patch.object(launcher, "validate_vacuumtube_path", return_value=(True, "ok", str(exe))), \
                    mock.patch.object(launcher, "running_pids", return_value=[]), \
                    mock.patch.object(launcher, "launch_vacuumtube", side_effect=OSError(str(exe))), \
                    mock.patch.object(self.api, "_open_web") as web:
                r3 = self.api.activate("stock-youtube")
            web.assert_not_called()
            self.assertEqual(r3["youtubeSetup"]["id"], "stock-youtube")
            self.assertEqual(r3["youtubeSetup"]["reason"], "launch_failed")
            self.assertIsInstance(r3["youtubeSetup"]["attempt"], int)

        self.assertNotIn("OwnerSecretName", log_buf.getvalue())

    def test_explicit_browser_fallback_is_guarded_oneshot_and_restores_focus(self):
        self.api.activate("action:youtube-player:vacuumtube")
        # Without a recovery prompt, fallback does nothing.
        with mock.patch.object(self.api, "_open_web") as web:
            self.api.activate("action:youtube-open-browser")
        web.assert_not_called()

        # Trigger recovery prompt
        self.api.item_state.mark_played("stock-youtube", 1_700_000_000)
        r = self.api.activate("recent:stock-youtube")
        self.assertEqual(r["youtubeSetup"]["id"], "recent:stock-youtube")

        # Refused while launching / hidden / web_mode / restarting (each retires attempt cleanly)
        attempt = r["youtubeSetup"]["attempt"]
        for attr, val in (("launching", self.api._tile("stock-youtube")), ("hidden", True),
                          ("web_mode", True), ("_upd_phase", "restarting")):
            prev = getattr(self.api, attr, None)
            setattr(self.api, attr, val)
            with mock.patch.object(self.api, "_open_web") as web:
                res = self.api.activate(f"action:youtube-open-browser:{attempt}")
            web.assert_not_called()
            self.assertIn("active", res["message"])
            setattr(self.api, attr, prev)
            r_next = self.api.activate("recent:stock-youtube")
            attempt = r_next["youtubeSetup"]["attempt"]
        # Never clears an unrelated active watch, preserves its _focus_after, retires attempt, and gives user feedback.
        unrelated_watch = mock.Mock()
        self.api.watch = unrelated_watch
        self.api._focus_after = "recent:other-app"
        r_refuse = self.api.activate("stock-youtube")
        att_refuse = r_refuse["youtubeSetup"]["attempt"]
        with mock.patch.object(self.api, "_open_web") as web:
            refused = self.api.activate(f"action:youtube-open-browser:{att_refuse}")
        web.assert_not_called()
        self.assertIs(self.api.watch, unrelated_watch)
        self.assertEqual(self.api._focus_after, "recent:other-app")
        self.assertIn("active", refused["message"])
        self.assertIsNone(self.api._youtube_recovery)
        self.api.watch = None

        # Re-arm fresh attempt for remaining tests
        r_fresh = self.api.activate("recent:stock-youtube")
        attempt = r_fresh["youtubeSetup"]["attempt"]
        # Bare browser and bare dismiss actions cannot consume or clear numbered recovery.
        with mock.patch.object(self.api, "_open_web") as web:
            self.api.activate("action:youtube-open-browser")
            self.api.activate("action:youtube-recovery-dismiss")
        web.assert_not_called()
        self.assertIsNotNone(self.api._youtube_recovery)
        # Stale attempt number rejected
        with mock.patch.object(self.api, "_open_web") as web:
            self.api.activate(f"action:youtube-open-browser:{attempt + 99}")
        web.assert_not_called()

        # Early web refusal (window not ready) must NOT overwrite an unrelated deferred watch's return tile.
        self.api.window = None
        self.api.watch = mock.Mock()
        self.api._focus_after = "recent:other-app"
        self.api.settings["youtube_player"] = "website"
        refused_web = self.api.activate("stock-youtube")
        self.assertIn("not ready", refused_web.get("message", ""))
        self.assertFalse(self.api.web_mode)
        self.assertEqual(self.api._focus_after, "recent:other-app")
        self.api.watch = None
        self.api.settings["youtube_player"] = "vacuumtube"

        # Re-arm fresh attempt after early web refusal test, then verify real _open_web
        # sets _focus_after only after passing admission checks.
        r_fresh2 = self.api.activate("recent:stock-youtube")
        attempt = r_fresh2["youtubeSetup"]["attempt"]
        self.api.window = mock.Mock()
        web_timers = []
        with mock.patch.object(session.threading, "Timer",
                               side_effect=lambda _d, fn, args=(): web_timers.append((fn, args)) or mock.Mock()):
            self.api.activate(f"action:youtube-open-browser:{attempt}")
        self.assertEqual(len(web_timers), 1)
        opened_tile = web_timers[0][1][0]
        self.assertEqual((opened_tile.kind, opened_tile.target), (config.WEB, "https://www.youtube.com/"))
        self.assertEqual(self.api.settings["youtube_player"], "vacuumtube")
        self.assertEqual(self.api._focus_after, "recent:stock-youtube")
        self.assertTrue(self.api.web_mode)

        # One-shot: second replay without a new failure does nothing.
        with mock.patch.object(self.api, "_open_web") as web:
            self.api.activate(f"action:youtube-open-browser:{attempt}")
        web.assert_not_called()

        # Closing website window emits restored(origin) for focus after reorder.
        self.api._close_web()
        self.assertIn('window.gn.restored("recent:stock-youtube")', self.js[-1])

        # Dismissal, mode change, and Hide-then-Restore invalidate recovery immediately.
        r_dismiss = self.api.activate("stock-youtube")
        att_d = r_dismiss["youtubeSetup"]["attempt"]
        self.api.activate(f"action:youtube-recovery-dismiss:{att_d}")
        with mock.patch.object(self.api, "_open_web") as web:
            self.api.activate(f"action:youtube-open-browser:{att_d}")
        web.assert_not_called()

        r_mode = self.api.activate("stock-youtube")
        att_m = r_mode["youtubeSetup"]["attempt"]
        self.api.activate("action:youtube-player:website")
        with mock.patch.object(self.api, "_open_web") as web:
            self.api.activate(f"action:youtube-open-browser:{att_m}")
        web.assert_not_called()

        self.api.activate("action:youtube-player:vacuumtube")
        r_hide = self.api.activate("stock-youtube")
        att_h = r_hide["youtubeSetup"]["attempt"]
        self.api.item_action("stock-youtube", "hide")
        self.assertIsNone(self.api._youtube_recovery)
        self.api.activate("action:restorehidden-confirm")
        with mock.patch.object(self.api, "_open_web") as web:
            self.api.activate(f"action:youtube-open-browser:{att_h}")
        web.assert_not_called()

    def test_pad_mode_override_ignored_for_vacuumtube_and_preserved_for_edge(self):
        self.api.item_state.set_pad_mode("stock-youtube", padmodes.KEYS)
        tile = self.api._tile("stock-youtube")
        self.assertEqual(self.api._pad_mode(tile), padmodes.KEYS)

        self.api.activate("action:youtube-player:vacuumtube")
        self.assertEqual(self.api._pad_mode(tile), padmodes.OFF)
        self.assertTrue(self.api._item_fields(tile)["padModeLocked"])
        # X menu and quick menu cannot overwrite stored Edge override while VacuumTube is active.
        res = self.api.item_action("stock-youtube", "padmode")
        self.assertIn("directly", res["message"])
        self.api.hidden = True
        self.api.active_tile = config.Tile(config.PROGRAM, "YouTube", r"C:\VT\VacuumTube.exe", id="stock-youtube")
        self.assertNotIn("mode", [i["id"] for i in self.api.menu_state()["items"]])
        self.api.menu_action("mode")

        self.api.activate("action:youtube-player:edge_tv")
        self.assertEqual(self.api._pad_mode(tile), padmodes.KEYS)
        self.assertFalse(bool(self.api._item_fields(tile).get("padModeLocked")))

    def test_settings_card_subtitles_bridge_contract_and_other_stock_tiles_unchanged(self):
        def yt_sub():
            cards = {c["id"]: c for c in self.api.state()["items"]["settings"]}
            return cards["action:youtubetv"]["subtitle"]

        self.assertEqual(yt_sub(), "TV interface")
        self.api.activate("action:youtube-player:website")
        self.assertEqual(yt_sub(), "Website")
        self.api.activate("action:youtube-player:vacuumtube")
        self.assertEqual(yt_sub(), "VacuumTube (not set up)")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "VacuumTube.exe"
            exe.write_bytes(b"MZ")
            with mock.patch.object(self.api, "pick_exe", return_value=str(exe)), \
                    mock.patch.object(launcher, "validate_vacuumtube_path", return_value=(True, "ok", str(exe))):
                self.api.activate("action:youtube-vacuumtube-browse")
                self.assertEqual(yt_sub(), "VacuumTube")

        # Bridge allow-lists untouched and other stock tiles unchanged.
        bridge = PageApi(self.api)
        self.assertEqual(
            {n for n in dir(bridge) if not n.startswith("_")},
            {"state", "activate", "add_tile", "pick_exe", "programs", "icons", "scan_games", "scan_folder",
             "import_folder_games", "import_games", "remove", "move", "item_action", "rename_item",
             "set_griddb_key", "status", "wifi_networks", "wifi_connect", "profile_add", "menu_state",
             "menu_action", "podcast_status"},
        )
        self.assertEqual({n for n in dir(MenuApi(self.api)) if not n.startswith("_")}, {"state", "action"})
        self.assertEqual([s.id for s in stock.STOCK],
                         ["bigpicture", "stock-plex", "stock-ytmusic", "stock-youtube", "stock-netflix"])
        self.assertEqual(self.api._tile("stock-youtube").kind, config.TV)


class VacuumTubeSessionEdgeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)
        self.js = []
        self.api._run_js = self.js.append
        self.api.window = mock.Mock(on_top=True)
        self.exe = Path(self._tmp.name) / "VacuumTube" / "VacuumTube.exe"
        self.exe.parent.mkdir()
        self.exe.write_bytes(b"MZ")
        self.api.settings["youtube_player"] = "vacuumtube"
        self.api.settings["youtube_vacuumtube_path"] = str(self.exe)

    def test_single_instance_probe_recognizes_existing_process_and_ignores_folder_neighbors(self):
        clock = [0.0]
        procs = [{"pid": 100, "exe": str(self.exe)}]
        probe = launcher.vacuumtube_probe(
            999, str(self.exe),
            processes=lambda: procs,
            pid_state=lambda _p: False,
            clock=lambda: clock[0],
        )
        self.assertTrue(probe())
        procs[:] = [{"pid": 101, "exe": str(self.exe.parent / "Helper.exe")}]
        clock[0] += launcher.PROGRAM_SCAN_INTERVAL
        self.assertFalse(probe())

    def test_single_instance_quit_with_hidden_existing_window_hands_over_cleanly(self):
        clock = [0.0]
        procs = [{"pid": 100, "exe": str(self.exe)}]
        probe = launcher.vacuumtube_probe(
            999, str(self.exe),
            processes=lambda: procs,
            pid_state=lambda _p: False,
            clock=lambda: clock[0],
        )
        with mock.patch.object(launcher, "validate_vacuumtube_path", return_value=(True, "ok", str(self.exe))), \
                mock.patch.object(launcher, "running_pids", return_value=[100]), \
                mock.patch.object(system, "top_windows", return_value=[]), \
                mock.patch.object(launcher, "launch_vacuumtube", return_value=(probe, 20.0)):
            r = self.api.activate("stock-youtube")
        self.assertEqual(r["splash"], "YouTube")
        # Even after second copy quits, RunWatch stays alive; when existing window shows, cover engages.
        with mock.patch.object(launcher, "running_pids", return_value=[100]), \
                mock.patch.object(system, "foreground", return_value=(77, 100, "YouTube")), \
                mock.patch.object(system, "top_windows", return_value=[(77, 100, "YouTube")]), \
                mock.patch.object(system, "process_started_at", return_value=10.0), \
                mock.patch.object(system, "own_pid_identities", return_value={1: 1.0}):
            self.api._own_snapshot = (0.0, {})
            self.api._launch_step(1.0, cancel=False)
            self.api._launch_step(1.3, cancel=False)
        self.assertTrue(self.api.hidden)
        self.assertIsNotNone(self.api._cover)
        self.api.window.hide.assert_not_called()

    def test_warm_activation_uses_lowered_cover_and_verifies_owner_and_foreground_before_focus(self):
        timers = []
        me_pid = os.getpid()
        self.api._hwnd = lambda _title: 10
        with mock.patch.object(launcher, "validate_vacuumtube_path", return_value=(True, "ok", str(self.exe))), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "process_started_at", return_value=50.0), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=200), \
                mock.patch.object(session.threading, "Timer",
                                  side_effect=lambda _d, fn, args=(): timers.append((fn, args)) or mock.Mock()), \
                mock.patch.object(launcher, "launch_vacuumtube") as cold_launch:
            r = self.api.activate("stock-youtube")
        cold_launch.assert_not_called()
        self.assertEqual(r["splash"], "YouTube")
        self.assertFalse(self.api.hidden)
        self.assertFalse(self.api.window.on_top)
        self.api.window.hide.assert_not_called()

        fn, args = timers[0]
        # Second qualifying window appearing before timer fires -> ambiguous, must NOT force focus.
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube"), (89, 200, "Popup")]), \
                mock.patch.object(system, "foreground", return_value=(10, me_pid, "GameNow")), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}), \
                mock.patch.object(system, "window_pid", return_value=200), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "force_foreground") as front:
            self.api._own_snapshot = (0.0, {})
            fn(*args)
        front.assert_not_called()

        # Foreground changing to foreign prompt DURING top_windows enumeration -> must NOT force focus.
        fg_state = [(10, me_pid, "GameNow")]

        def enum_then_prompt():
            fg_state[0] = (555, 777, "Prompt")
            return [(88, 200, "YouTube")]

        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", side_effect=enum_then_prompt), \
                mock.patch.object(system, "foreground", side_effect=lambda: fg_state[0]), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}), \
                mock.patch.object(system, "window_pid", return_value=200), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "force_foreground") as front:
            self.api._own_snapshot = (0.0, {})
            fn(*args)
        front.assert_not_called()

        # Already foreground -> must NOT call force_foreground.
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "window_pid", return_value=200), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "force_foreground") as front:
            fn(*args)
        front.assert_not_called()

        # Stale/reused owner PID does NOT call force_foreground.
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "foreground", return_value=(10, me_pid, "GameNow")), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}), \
                mock.patch.object(system, "window_pid", return_value=999), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "force_foreground") as front:
            self.api._own_snapshot = (0.0, {})
            fn(*args)
        front.assert_not_called()

        # Foreground switching to prompt DURING host window lookup (_hwnd / windows_of) -> must NOT force focus.
        fg_late = [(10, me_pid, "GameNow")]

        def hwnd_then_prompt(_title):
            fg_late[0] = (555, 777, "Late Prompt")
            return 10

        self.api._hwnd = hwnd_then_prompt
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "foreground", side_effect=lambda: fg_late[0]), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}), \
                mock.patch.object(system, "window_pid", return_value=200), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "force_foreground") as front:
            self.api._own_snapshot = (0.0, {})
            fn(*args)
        front.assert_not_called()
        self.api._hwnd = lambda _title: 10

        # Late mutations inside foreground(), WebView2 pid_matches(), or host lookup losing target owner -> must NOT force focus.
        orig_launching = self.api.launching
        orig_token = self.api._launch_token

        for mut_name, mutator in (
            ("end_launch", lambda: setattr(self.api, "launching", None)),
            ("replace_token", lambda: setattr(self.api, "_launch_token", orig_token + 1)),
            ("shutdown", lambda: self.api._shutdown.set()),
        ):
            with self.subTest(late_fg_mutation=mut_name):
                self.api.launching = orig_launching
                self.api._launch_token = orig_token
                self.api._shutdown.clear()

                def fg_and_mutate():
                    mutator()
                    return (10, me_pid, "GameNow")

                with mock.patch.object(system, "IS_WINDOWS", True), \
                        mock.patch.object(launcher, "running_pids", return_value=[200]), \
                        mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                        mock.patch.object(system, "foreground", side_effect=fg_and_mutate), \
                        mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}), \
                        mock.patch.object(system, "window_pid", return_value=200), \
                        mock.patch.object(system, "pid_matches", return_value=True), \
                        mock.patch.object(system, "force_foreground") as front:
                    self.api._own_snapshot = (0.0, {})
                    fn(*args)
                front.assert_not_called()

        self.api.launching = orig_launching
        self.api._launch_token = orig_token
        self.api._shutdown.clear()

        # Prompt appearing inside WebView2 child pid_matches() -> caught by final foreground reconfirmation.
        fg_wv = [(20, 510, "WebView2")]

        def pid_match_then_prompt(pid, started):
            if pid == 510:
                fg_wv[0] = (555, 777, "Late Prompt")
            return True

        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "foreground", side_effect=lambda: fg_wv[0]), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0, 510: 2.0}), \
                mock.patch.object(system, "window_pid", return_value=200), \
                mock.patch.object(system, "pid_matches", side_effect=pid_match_then_prompt), \
                mock.patch.object(system, "force_foreground") as front:
            self.api._own_snapshot = (0.0, {})
            fn(*args)
        front.assert_not_called()

        # Target HWND losing ownership during host handle lookup -> caught by final window_pid reconfirmation.
        owner_state = [200]

        def hwnd_loses_target_owner(_title):
            owner_state[0] = 999
            return 10

        self.api._hwnd = hwnd_loses_target_owner
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "foreground", return_value=(10, me_pid, "GameNow")), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}), \
                mock.patch.object(system, "window_pid", side_effect=lambda _h: owner_state[0]), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "force_foreground") as front:
            self.api._own_snapshot = (0.0, {})
            fn(*args)
        front.assert_not_called()
        self.api._hwnd = lambda _title: 10

        # Valid unique owner with GameNow in front calls force_foreground.
        with mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(launcher, "running_pids", return_value=[200]), \
                mock.patch.object(system, "foreground", return_value=(10, me_pid, "GameNow")), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "window_pid", return_value=200), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "force_foreground") as front:
            self.api._own_snapshot = (0.0, {})
            fn(*args)
        front.assert_called_once_with(88)

    def test_covered_vacuumtube_probe_ignores_lingering_helpers_and_supports_replacement(self):
        clock = [0.0]
        owner_alive = [True]
        wins = [(88, 200, "YouTube")]
        procs = [{"pid": 200, "exe": str(self.exe), "create_time": 50.0},
                 {"pid": 201, "exe": str(self.exe), "create_time": 51.0}]
        replaced = []
        probe = launcher.vacuumtube_cover_probe(
            str(self.exe), 200, 50.0,
            processes=lambda: procs,
            top_windows=lambda: wins,
            pid_matches=lambda p, t: (p == 200 and t == 50.0 and owner_alive[0]) or (p == 300 and t == 90.0),
            on_replace=lambda h, p, t: replaced.append((h, p, t)),
            clock=lambda: clock[0],
        )
        # Owner alive (even if minimized / no top window change) stays running.
        self.assertTrue(probe())
        # Owner exits leaving only a windowless Electron helper (PID 201): probe turns False!
        owner_alive[0] = False
        wins[:] = []
        procs[:] = [{"pid": 201, "exe": str(self.exe), "create_time": 51.0}]
        clock[0] += launcher.PROGRAM_SCAN_INTERVAL
        self.assertFalse(probe())

        # Qualifying replacement with visible window promotes owner cleanly.
        wins[:] = [(99, 300, "YouTube")]
        procs[:] = [{"pid": 300, "exe": str(self.exe), "create_time": 90.0}]
        clock[0] += launcher.PROGRAM_SCAN_INTERVAL
        self.assertTrue(probe())
        self.assertEqual(replaced, [(99, 300, 90.0)])

        # Enumeration exception never escapes into the input loop.
        err_probe = launcher.vacuumtube_cover_probe(
            str(self.exe), 200, 50.0,
            processes=mock.Mock(side_effect=RuntimeError("boom")),
            top_windows=lambda: [(99, 300, "YouTube")],
            pid_matches=lambda _p, _t: False,
            clock=lambda: clock[0],
        )
        self.assertFalse(err_probe())

    def test_stable_game_window_retries_transient_empty_identity_with_two_fresh_samples(self):
        me_pid = os.getpid()
        calls = [0]

        def pids_fn():
            calls[0] += 1
            return [] if calls[0] == 1 else [200]

        with mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}):
            self.api._own_snapshot = (0.0, {})
            self.assertIsNone(self.api._stable_game_window(1.0, pids_fn))
            self.assertEqual(calls[0], 1)
            # Before retry cadence -> cached miss, no handoff yet.
            self.assertIsNone(self.api._stable_game_window(1.2, pids_fn))
            self.assertEqual(calls[0], 1)
            # At retry cadence -> matches and starts fresh stability window (sample 1).
            self.assertIsNone(self.api._stable_game_window(1.6, pids_fn))
            self.assertEqual(calls[0], 2)
            # Second fresh sample after STEAM_WINDOW_STABLE confirms handoff.
            self.assertEqual(self.api._stable_game_window(1.9, pids_fn), (88, 200))

        # Throwing PID lookups obey the same 0.5 s retry cadence, and top_windows() OSError never escapes.
        err_calls = [0]

        def flaky_pids():
            err_calls[0] += 1
            if err_calls[0] <= 2:
                raise OSError("scan failed")
            return [200]

        self.api._steam_front_candidate = None
        self.api._steam_front_since = None
        self.api._steam_front_matched = False
        self.api._front_retry_at = 0.0
        with mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "own_pid_identities", return_value={me_pid: 1.0}):
            self.api._own_snapshot = (0.0, {})
            with mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]):
                self.assertIsNone(self.api._stable_game_window(0.0, flaky_pids))
                self.assertIsNone(self.api._stable_game_window(0.25, flaky_pids))
                self.assertEqual(err_calls[0], 1)   # did NOT bypass retry cadence
                self.assertIsNone(self.api._stable_game_window(0.55, flaky_pids))
                self.assertEqual(err_calls[0], 2)
                self.assertIsNone(self.api._stable_game_window(1.10, flaky_pids))
                self.assertEqual(err_calls[0], 3)
            # top_windows() raising OSError resets stability cleanly without escaping.
            with mock.patch.object(system, "top_windows", side_effect=OSError("enum fail")):
                self.assertIsNone(self.api._stable_game_window(1.40, flaky_pids))
                self.assertIsNone(self.api._steam_front_since)
            # Two fresh samples after recovery confirm handoff.
            with mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]):
                self.assertIsNone(self.api._stable_game_window(1.50, flaky_pids))
                self.assertEqual(self.api._stable_game_window(1.80, flaky_pids), (88, 200))

    def test_duplicate_reentrant_activation_and_web_mode_are_blocked(self):
        nested = []
        orig_mark = self.api._mark_recent

        def reenter(tile):
            nested.append(self.api.activate("stock-youtube"))
            return orig_mark(tile)

        with mock.patch.object(launcher, "validate_vacuumtube_path", return_value=(True, "ok", str(self.exe))), \
                mock.patch.object(launcher, "running_pids", return_value=[]), \
                mock.patch.object(launcher, "launch_vacuumtube", return_value=(lambda: True, 20.0)) as launch_fn, \
                mock.patch.object(self.api, "_mark_recent", side_effect=reenter):
            first = self.api.activate("stock-youtube")
        self.assertEqual(first["splash"], "YouTube")
        self.assertEqual(nested, [{"refresh": False}])
        launch_fn.assert_called_once()

        # Activation while web_mode=True is blocked.
        self.api.launching = None
        self.api.web_mode = True
        with mock.patch.object(launcher, "launch_vacuumtube") as launch_fn:
            self.assertEqual(self.api.activate("stock-youtube"), {"refresh": False})
        launch_fn.assert_not_called()

    def test_early_exit_prompts_only_when_gamenow_is_positively_in_front(self):
        vt_tile = config.Tile(config.PROGRAM, "YouTube", str(self.exe), id="stock-youtube")
        for in_front in (True, False):
            with self.subTest(in_front=in_front):
                self.js.clear()
                self.api.window = mock.Mock(on_top=False)
                self.api.launching = vt_tile
                self.api.active_tile = vt_tile
                self.api._focus_after = "stock-youtube"
                self.api._steam_splash_lowered = True
                self.api._steam_ontop_deferred = False
                self.api.watch = mock.Mock(seen=True, running=False, age=2.0)
                self.api.watch.poll.return_value = True
                with mock.patch.object(self.api, "_gamenow_in_front", return_value=in_front), \
                        mock.patch.object(system, "force_foreground") as front:
                    self.api._launch_step(2.0, cancel=False)
                front.assert_not_called()
                if in_front:
                    self.assertTrue(self.api.window.on_top)
                    self.assertIn("window.gn.youtubeSetup(", self.js[-1])
                else:
                    self.assertFalse(self.api.window.on_top)
                    self.assertTrue(self.api._steam_ontop_deferred)
                    self.assertNotIn("youtubeSetup", "".join(self.js))

    def test_updater_tracks_edge_and_vacuumtube_separately_under_same_stock_id(self):
        self.api._upd_enabled = True
        edge_tile = config.Tile(config.TV, "YouTube", "https://www.youtube.com/tv", id="stock-youtube")
        vt_tile = config.Tile(config.PROGRAM, "YouTube", str(self.exe), id="stock-youtube")
        self.api._upd_track_game(edge_tile, seen=True)
        self.api._upd_track_game(vt_tile, seen=True)
        self.assertEqual(len(self.api._upd_games), 2)

    def _fake_timer_factory(self, scheduled: list):
        class FakeTimer:
            def __init__(self, interval, fn, args=()):
                self.interval = interval
                self.fn = fn
                self.args = args
                self.daemon = False
                self.started = False
                self.cancelled = False
                scheduled.append(self)

            def start(self):
                self.started = True

            def cancel(self):
                self.cancelled = True

            def fire(self):
                if not self.cancelled:
                    return self.fn(*self.args)
                return None

        return FakeTimer

    def test_warm_windowed_vacuumtube_confirms_twice_logs_result_and_never_toggles_twice(self):
        from gamenow.services import session as session_mod

        vt_tile = config.Tile(config.PROGRAM, "YouTube", str(self.exe), id="stock-youtube")
        self.api.launching = vt_tile
        self.api.active_tile = vt_tile
        self.api._launch_token = 1
        self.api._reset_vt_f11()
        timers = []
        logs = []

        with mock.patch.object(self.api, "_safe_to_raise_local", return_value=True), \
                mock.patch.object(session_mod.threading, "Timer", self._fake_timer_factory(timers)), \
                mock.patch.object(session_mod.log, "write", side_effect=logs.append), \
                mock.patch.object(system, "IS_WINDOWS", False), \
                mock.patch.object(system, "force_foreground") as fg_force, \
                mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "is_window_fullscreen", side_effect=[False, False, False, True]), \
                mock.patch.object(system, "tap") as tap_fn, \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "process_started_at", return_value=10.0), \
                mock.patch.object(launcher, "vacuumtube_cover_probe", return_value=lambda: True):
            self.api._focus_running_local(1, vt_tile, 88, 200, 10.0)
            fg_force.assert_called_once_with(88)
            # First windowed read schedules confirm timer; no F11 yet.
            tap_fn.assert_not_called()
            self.assertEqual(len(timers), 1)
            self.assertEqual(timers[0].interval, session_mod.VT_F11_CONFIRM_DELAY)
            self.assertTrue(timers[0].started)
            # Subsequent _cover_game while confirm timer is pending does not schedule a duplicate timer.
            self.api._cover_game(vt_tile, 88, 200, 5.0)
            self.assertEqual(len(timers), 1)
            tap_fn.assert_not_called()
            # Second windowed read sends F11 once and schedules post-F11 verify check.
            self.assertTrue(timers[0].fire())
            tap_fn.assert_called_once_with("f11")
            self.assertEqual(len(timers), 2)
            self.assertEqual(timers[1].interval, session_mod.VT_F11_VERIFY_DELAY)
            # Post-F11 verify logs "yes" and never sends a second F11.
            self.assertEqual(timers[1].fire(), "yes")
            tap_fn.assert_called_once_with("f11")
            self.assertIn("youtube: sent F11 to enter fullscreen", logs)
            self.assertIn("youtube: fullscreen after F11: yes", logs)

        # Even if post-F11 check still sees windowed ("no"), never send a second F11.
        self.api.launching = vt_tile
        self.api.active_tile = vt_tile
        self.api._launch_token = 2
        self.api._reset_vt_f11()
        timers.clear()
        logs.clear()
        with mock.patch.object(session_mod.threading, "Timer", self._fake_timer_factory(timers)), \
                mock.patch.object(session_mod.log, "write", side_effect=logs.append), \
                mock.patch.object(system, "IS_WINDOWS", False), \
                mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "is_window_fullscreen", side_effect=[False, False, False]), \
                mock.patch.object(system, "tap") as tap_fn:
            self.assertTrue(self.api._ensure_vacuumtube_fullscreen(vt_tile, 88, 200, token=2))
            self.assertTrue(timers[0].fire())
            self.assertEqual(timers[1].fire(), "no")
            tap_fn.assert_called_once_with("f11")
            self.assertIn("youtube: fullscreen after F11: no", logs)

        # Already fullscreen on first read: no timer, no F11.
        self.api.launching = vt_tile
        self.api.active_tile = vt_tile
        self.api._launch_token = 3
        self.api._reset_vt_f11()
        timers.clear()
        with mock.patch.object(self.api, "_safe_to_raise_local", return_value=True), \
                mock.patch.object(session_mod.threading, "Timer", self._fake_timer_factory(timers)), \
                mock.patch.object(system, "IS_WINDOWS", False), \
                mock.patch.object(system, "force_foreground"), \
                mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "is_window_fullscreen", return_value=True), \
                mock.patch.object(system, "tap") as tap_fn:
            self.api._focus_running_local(3, vt_tile, 88, 200, 10.0)
            self.assertEqual(timers, [])
            tap_fn.assert_not_called()

    def test_cold_fullscreen_transition_prompt_and_cancel_skip_f11(self):
        from gamenow.services import session as session_mod

        vt_tile = config.Tile(config.PROGRAM, "YouTube", str(self.exe), id="stock-youtube")
        timers = []

        # Cold launch transitioning into fullscreen: first read False, second read True -> NO F11.
        self.api.launching = vt_tile
        self.api.active_tile = vt_tile
        self.api._launch_token = 4
        self.api._reset_vt_f11()
        with mock.patch.object(session_mod.threading, "Timer", self._fake_timer_factory(timers)), \
                mock.patch.object(system, "IS_WINDOWS", False), \
                mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "is_window_fullscreen", side_effect=[False, True]), \
                mock.patch.object(system, "tap") as tap_fn, \
                mock.patch.object(system, "top_windows", return_value=[(88, 200, "YouTube")]), \
                mock.patch.object(system, "process_started_at", return_value=10.0), \
                mock.patch.object(launcher, "vacuumtube_cover_probe", return_value=lambda: True):
            self.api._cover_game(vt_tile, 88, 200, 6.0)
            self.assertEqual(len(timers), 1)
            self.assertFalse(timers[0].fire())
            tap_fn.assert_not_called()

        # Prompt takes foreground before second read -> NO F11.
        self.api.launching = vt_tile
        self.api.active_tile = vt_tile
        self.api._launch_token = 5
        self.api._reset_vt_f11()
        timers.clear()
        with mock.patch.object(session_mod.threading, "Timer", self._fake_timer_factory(timers)), \
                mock.patch.object(system, "IS_WINDOWS", False), \
                mock.patch.object(
                    system,
                    "foreground",
                    side_effect=[(88, 200, "YouTube"), (999, 444, "Windows Prompt")],
                ), \
                mock.patch.object(system, "is_window_fullscreen", return_value=False), \
                mock.patch.object(system, "tap") as tap_fn:
            self.assertTrue(self.api._ensure_vacuumtube_fullscreen(vt_tile, 88, 200, token=5))
            self.assertFalse(timers[0].fire())
            tap_fn.assert_not_called()

        # Launch token changed or shutdown before second read -> NO F11.
        self.api.active_tile = vt_tile
        self.api._launch_token = 6
        self.api._reset_vt_f11()
        timers.clear()
        with mock.patch.object(session_mod.threading, "Timer", self._fake_timer_factory(timers)), \
                mock.patch.object(system, "IS_WINDOWS", False), \
                mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "is_window_fullscreen", return_value=False), \
                mock.patch.object(system, "tap") as tap_fn:
            self.assertTrue(self.api._ensure_vacuumtube_fullscreen(vt_tile, 88, 200, token=6))
            self.api._launch_token = 7
            self.assertFalse(timers[0].fire())
            tap_fn.assert_not_called()

        # Non-stock Program tile named VacuumTube.exe is out of scope (YouTube tile only).
        custom_tile = config.Tile(config.PROGRAM, "VacuumTube", str(self.exe), id="prog-custom-vt")
        self.api.active_tile = custom_tile
        self.api._launch_token = 8
        self.api._reset_vt_f11()
        timers.clear()
        with mock.patch.object(session_mod.threading, "Timer", self._fake_timer_factory(timers)), \
                mock.patch.object(system, "IS_WINDOWS", False), \
                mock.patch.object(system, "foreground", return_value=(88, 200, "YouTube")), \
                mock.patch.object(system, "is_window_fullscreen", return_value=False), \
                mock.patch.object(system, "tap") as tap_fn:
            self.assertFalse(self.api._ensure_vacuumtube_fullscreen(custom_tile, 88, 200, token=8))
            self.assertEqual(timers, [])
            tap_fn.assert_not_called()

    def test_single_youtube_stock_tile_and_branded_icon(self):
        import struct
        import zlib
        yt_stocks = [s for s in stock.STOCK if "youtube" in s.id or "youtube" in s.name.lower()]
        self.assertEqual([s.id for s in yt_stocks], ["stock-ytmusic", "stock-youtube"])
        self.assertEqual(stock.BY_ID["stock-youtube"].name, "YouTube")
        self.assertEqual(stock.BY_ID["stock-youtube"].category, "video")
        icon = stock.icon_file("stock-youtube")
        self.assertIsNotNone(icon)
        raw_png = icon.read_bytes()
        self.assertEqual(raw_png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", raw_png[16:24]), (512, 512))
        # Verify background matches Obsidian dark tile (#0b0b0b), not pure black (#000000).
        idx, idat = 8, bytearray()
        while idx < len(raw_png):
            ln, tp = struct.unpack(">I4s", raw_png[idx:idx + 8])
            if tp == b"IDAT":
                idat.extend(raw_png[idx + 8:idx + 8 + ln])
            idx += 12 + ln
        pixels = zlib.decompress(bytes(idat))
        self.assertEqual(tuple(pixels[1:4]), (11, 11, 11))



if __name__ == "__main__":
    unittest.main()
