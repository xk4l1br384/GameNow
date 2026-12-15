import contextlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import audio, config, launcher, preview_mode, system
from gamenow.web_app import Api

NETSH_EN = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6 AX201 160MHz
    GUID                   : 0f2b3c4d-0000-1111-2222-333344445555
    Physical address       : aa:bb:cc:dd:ee:ff
    State                  : connected
    SSID                   : Living Room 5G
    BSSID                  : 11:22:33:44:55:66
    Network type           : Infrastructure
    Radio type             : 802.11ax
    Authentication         : WPA2-Personal
    Channel                : 44
    Receive rate (Mbps)    : 1201
    Signal                 : 82%
    Profile                : Living Room 5G

    Hosted network status  : Not available
"""

NETSH_DE = """
Es ist 1 Schnittstelle auf dem System vorhanden:

    Name                   : WLAN
    Status                 : Verbunden
    SSID                   : Küche: oben
    BSSID                  : 11:22:33:44:55:66
    Signal                 : 64 %
    Profil                 : Küche: oben
"""

NETSH_DISCONNECTED = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    State                  : disconnected
    Radio status           : Hardware On
"""


class VolumeStepTests(unittest.TestCase):
    def test_steps_snap_to_grid(self):
        self.assertEqual(audio.stepped(35, 1), 40)
        self.assertEqual(audio.stepped(37, 1), 40)
        self.assertEqual(audio.stepped(37, -1), 35)
        self.assertEqual(audio.stepped(35, -1), 30)
        self.assertEqual(audio.stepped(0, -1), 0)
        self.assertEqual(audio.stepped(98, 1), 100)
        self.assertEqual(audio.stepped(100, 1), 100)
        self.assertEqual(audio.stepped(3, -1), 0)

    def test_unavailable_off_windows(self):
        if system.IS_WINDOWS:
            self.skipTest("Windows")
        self.assertIsNone(audio.get())
        self.assertIsNone(audio.change(1))
        self.assertIsNone(audio.toggle_mute())


class WifiTests(unittest.TestCase):
    def test_english(self):
        self.assertEqual(system.parse_wlan_interfaces(NETSH_EN), {"ssid": "Living Room 5G", "signal": 82})

    def test_other_language_and_colon_in_name(self):
        # "64 %" has a space before the sign on some languages; the SSID keeps its colon.
        info = system.parse_wlan_interfaces(NETSH_DE)
        self.assertEqual(info["ssid"], "Küche: oben")

    def test_disconnected(self):
        self.assertIsNone(system.parse_wlan_interfaces(NETSH_DISCONNECTED))
        self.assertIsNone(system.parse_wlan_interfaces(""))


class QuickMenuTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.api = Api(config_path=Path(self._tmp.name) / "config.json", start_threads=False)

    def tearDown(self):
        self._tmp.cleanup()

    def _items(self):
        return {i["id"]: i for i in self.api.menu_state()["items"]}

    def test_volume_shows_exact_level(self):
        with mock.patch.object(audio, "get", return_value={"level": 35, "muted": False}):
            vol = self._items()["volume"]
        self.assertEqual((vol["level"], vol["muted"]), (35, False))
        with mock.patch.object(audio, "get", return_value=None):
            self.assertNotIn("level", self._items()["volume"])

    def test_volume_uses_core_audio_then_media_keys(self):
        with mock.patch.object(audio, "change", return_value={"level": 40, "muted": False}) as change, \
                mock.patch.object(system, "volume") as keys:
            r = self.api.menu_action("volume", "up")
        change.assert_called_once_with(1)
        keys.assert_not_called()
        self.assertEqual(r, {"volume": {"level": 40, "muted": False}})
        with mock.patch.object(audio, "change", return_value=None), \
                mock.patch.object(system, "volume") as keys:
            self.assertEqual(self.api.menu_action("volume", "down"), {})
        self.assertEqual(keys.call_args_list, [mock.call("down"), mock.call("down")])
        with mock.patch.object(audio, "toggle_mute", return_value=None), \
                mock.patch.object(system, "volume") as keys:
            self.api.menu_action("volume", "mute")
        keys.assert_called_once_with("mute")

    def test_power_is_a_submenu(self):
        power = self._items()["power"]
        self.assertEqual([c["id"] for c in power["children"]], ["sleep", "restart", "shutdown", "lock"])
        self.assertTrue(all(c.get("confirm") for c in power["children"] if c["id"] != "lock"))
        self.assertNotIn("shutdown", self._items())

    def test_independent_build_offers_system_categories_with_confirmations(self):
        hardware = [{"id": "resolution", "cycle": True}, {"id": "refresh", "cycle": True},
                    {"id": "hdr", "value": "On"}]
        with mock.patch.object(preview_mode, "ENABLED", True), \
                mock.patch.object(self.api, "_hardware_items", return_value=hardware), \
                mock.patch.object(self.api, "_switch_items", return_value=[{"id": "switch", "arg": "123", "label": "Sample"}]):
            items = self._items()
        for key in ("power", "connections", "resolution", "refresh", "hdr", "exit", "switcher"):
            self.assertIn(key, items)
        self.assertNotIn("desktop", items)
        self.assertEqual(items["exit"]["label"], "Exit GameNow")
        self.assertTrue(items["exit"]["confirm"])
        self.assertEqual([c["arg"] for c in items["connections"]["children"]], ["wifi", "bluetooth"])
        self.assertTrue(all(c.get("confirm") for c in items["power"]["children"] if c["id"] != "lock"))

    def test_close_and_force_close_offered_for_a_safe_app(self):
        self.api.menu_open = True
        self.api._menu_target = (77, 900, "Neon Drift")
        self.api._menu_target_started = 100.0
        with mock.patch.object(system, "is_protected", return_value=False), \
                mock.patch.object(system, "process_name", return_value="neondrift.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900):
            items = self._items()
        self.assertIn("close", items)
        self.assertTrue(items["kill"]["confirm"])

    def test_force_close_kills_without_asking(self):
        self.api._menu_target = (77, 900, "Neon Drift")
        self.api._menu_target_started = 100.0
        with mock.patch.object(system, "is_protected", return_value=False), \
                mock.patch.object(system, "process_name", return_value="neondrift.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(system, "close_window") as close, \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=True)
        close.assert_not_called()
        kill.assert_called_once_with(900, started_at=100.0)

    def test_status_includes_wifi_name(self):
        with mock.patch.object(system, "network", return_value="wifi"), \
                mock.patch.object(system, "wifi", return_value={"ssid": "Home", "signal": None}) as wifi:
            status = self.api.status()
            self.api._status = (0.0, None)
            self.api.status()
        self.assertEqual((status["ssid"], "signal" in status), ("Home", False))
        wifi.assert_called_once()   # cached between status checks
        with mock.patch.object(system, "network", return_value="ethernet"):
            self.api._status = (0.0, None)
            self.assertNotIn("ssid", self.api.status())

    def test_real_ownership_exposes_launched_app_but_protects_webview2_child(self):
        me = system.os.getpid()
        procs = [
            {"pid": 510, "ppid": me, "name": "msedgewebview2.exe", "create_time": 102.0},
            {"pid": 900, "ppid": me, "name": "VacuumTube.exe", "create_time": 110.0},
        ]
        own = system.own_pids_from(me, "GameNow.exe", 101.0, None, procs)
        with mock.patch.object(system, "own_pids", return_value=own), \
                mock.patch.object(system, "own_pid_identities", return_value={p: 101.0 for p in own}), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", side_effect=lambda h: 510 if h == 11 else 900):
            self.api._own_snapshot = (0.0, {})
            windows = [(10, me, "GameNow"), (11, 510, "Dialog"), (77, 900, "VacuumTube")]
            names = {me: "GameNow.exe", 510: "msedgewebview2.exe", 900: "VacuumTube.exe"}
            self.assertEqual(system.switchable(windows, names, self.api._pids()), [(77, 900, "VacuumTube")])
            self.api._menu_target = (11, 510, "Dialog")
            self.api._menu_target_started = 102.0
            with mock.patch.object(system, "process_name", side_effect=lambda p: names.get(p, "")):
                self.assertIsNone(self.api._menu_app())
            self.api._menu_target = (77, 900, "VacuumTube")
            self.api._menu_target_started = 110.0
            with mock.patch.object(system, "process_name", side_effect=lambda p: names.get(p, "")):
                self.assertEqual(self.api._menu_app(), "VacuumTube")

    def test_menu_app_does_not_inherit_stale_active_tile_for_unrelated_app(self):
        from gamenow import steamcover
        self.api.active_tile = config.Tile(config.PROGRAM, "Hades", r"C:\Games\Hades.exe", id="local-hades")
        self.api._cover = steamcover.Cover(
            tile_id="local-hades", name="Hades", appid=0, game_hwnd=88, game_pid=950,
            before=frozenset(), timing=steamcover.Timing(0.0), game_started_at=50.0,
        )
        self.api._menu_target = (88, 950, "Notepad")
        self.api._menu_target_started = 200.0   # different start time -> PID reused
        with mock.patch.object(system, "is_protected", return_value=False), \
                mock.patch.object(system, "process_name", return_value="notepad.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=950), \
                mock.patch.object(launcher, "running_pids", return_value=[900]):
            self.assertEqual(self.api._menu_app(), "Notepad")

    def test_close_app_refuses_stale_or_reused_target_on_start_and_escalation(self):
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="VacuumTube.exe"), \
                mock.patch.object(system, "pid_matches", return_value=False), \
                mock.patch.object(system, "close_window") as close, \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=False, target=(77, 900, "Secret Title", 100.0))
        close.assert_not_called()
        kill.assert_not_called()

        # Alive during polite close, then exits/PID reused before escalation.
        states = iter([True, True, False])
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="VacuumTube.exe"), \
                mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(system, "pid_matches", side_effect=lambda *_a, **_kw: next(states, False)), \
                mock.patch("gamenow.services.quickmenu.time.sleep"), \
                mock.patch("gamenow.services.quickmenu.time.monotonic", side_effect=[0.0, 0.5, 5.0, 5.0]), \
                mock.patch.object(system, "close_window") as close, \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=False, target=(77, 900, "Secret Title", 100.0))
        close.assert_called_once_with(77)
        kill.assert_not_called()

    def test_menu_close_binds_one_use_token_generation_and_blocks_interleaving(self):
        from gamenow.services import quickmenu
        from gamenow.web_app import MenuApi
        native = MenuApi(self.api)
        self.api.menu_open = True
        self.api._menu_gen = 3
        self.api._menu_target = (77, 900, "App A")
        self.api._menu_target_started = 100.0
        timers = []
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="appa.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(quickmenu.threading, "Timer",
                                  side_effect=lambda _d, fn, args=(): timers.append((fn, args)) or mock.Mock()):
            items_a = {i["id"]: i for i in native.state()["items"]}
            close_tok_a = items_a["close"]["arg"]
            kill_tok_a = items_a["kill"]["arg"]
            self.assertTrue(close_tok_a and kill_tok_a and close_tok_a != kill_tok_a)
            # Mismatched action (close token sent to kill) is rejected with a message.
            mismatch = native.action("kill", close_tok_a)
            self.assertIn("message", mismatch)
            # Bare call without token schedules safe no-op that never launches _close_app.
            native.action("kill")
            native.action("kill", kill_tok_a)
            # Consuming kill_tok_a atomically invalidated close_tok_a as well (cannot queue both).
            native.action("close", close_tok_a)
            native.action("kill", kill_tok_a)

        # Retarget _menu_target to App B and flip web_mode before timer fires.
        self.api._menu_target = (88, 950, "App B")
        self.api._menu_target_started = 200.0
        self.api.web_mode = True
        self.api._web = mock.Mock()
        captured = []
        with mock.patch.object(quickmenu.threading, "Thread",
                               side_effect=lambda target, args=(), daemon=True: captured.append((target, args)) or mock.Mock()):
            timers[0][0](*timers[0][1])   # bare call -> rejected
            self.assertEqual(captured, [])
            timers[1][0](*timers[1][1])   # kill_tok_a -> closes App A only
        self.assertEqual(len(captured), 1)
        _worker, (force, snap) = captured[0]
        self.assertTrue(force)
        self.assertEqual((snap["hwnd"], snap["pid"], snap["started_at"]), (77, 900, 100.0))

        # Native close (_on_menu_closed) retires tokens & generation; late MenuApi.state/action cannot kill.
        self.api.web_mode = False
        self.api.menu_open = True
        self.api._inline_menu = False
        self.api._menu_gen = 5
        self.api._menu_target = (77, 900, "App A")
        self.api._menu_target_started = 100.0
        timers.clear()
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="appa.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(quickmenu.threading, "Timer",
                                  side_effect=lambda _d, fn, args=(): timers.append((fn, args)) or mock.Mock()):
            tok_before_close = {i["id"]: i for i in native.state()["items"]}["kill"]["arg"]
            self.api._on_menu_closed()
            self.assertFalse(self.api.menu_open)
            # Closed native state mints no close/kill items.
            closed_items = {i["id"]: i for i in native.state()["items"]}
            self.assertNotIn("close", closed_items)
            self.assertNotIn("kill", closed_items)
            # Delayed native action after _on_menu_closed is rejected.
            native.action("kill", tok_before_close)
        self.assertEqual(timers, [])

        # Interleaving two open generations: firing earlier A timer after B opens does NOT dispatch B.
        self.api.menu_open = True
        self.api._menu_gen = 7
        timers.clear()
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="appa.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(quickmenu.threading, "Timer",
                                  side_effect=lambda _d, fn, args=(): timers.append((fn, args)) or mock.Mock()):
            tok_a = {i["id"]: i for i in native.state()["items"]}["kill"]["arg"]
            native.action("kill", tok_a)   # timer 0 bound to gen 7 App A
            self.api._menu_gen = 8
            self.api._menu_target = (88, 950, "App B")
            self.api._menu_target_started = 200.0
            with mock.patch.object(system, "window_pid", return_value=950):
                tok_b = {i["id"]: i for i in native.state()["items"]}["kill"]["arg"]
                native.action("kill", tok_b)   # timer 1 bound to gen 8 App B
        self.assertEqual(len(timers), 2)
        captured.clear()
        with mock.patch.object(quickmenu.threading, "Thread",
                               side_effect=lambda target, args=(), daemon=True: captured.append((target, args)) or mock.Mock()):
            timers[0][0](*timers[0][1])   # stale gen 7 timer -> rejected!
            self.assertEqual(captured, [])
            timers[1][0](*timers[1][1])   # gen 8 B timer -> dispatches B cleanly
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0][1][1]["pid"], 950)

    def test_menu_suppresses_close_when_identity_missing_denied_or_wrong_owner(self):
        # Missing creation time
        self.api._menu_target = (77, 900, "App")
        self.api._menu_target_started = None
        with mock.patch.object(system, "is_protected", return_value=False), \
                mock.patch.object(system, "process_name", return_value="app.exe"), \
                mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(system, "close_window") as close, \
                mock.patch.object(system, "kill_tree") as kill:
            items = self._items()
            self.assertNotIn("close", items)
            self.assertNotIn("kill", items)
            self.api._close_app(force=False, target=(77, 900, "App", None))
            self.api._close_app(force=True, target=(77, 900, "App", None))
        close.assert_not_called()
        kill.assert_not_called()

        # Wrong window owner on force close
        self.api._menu_target_started = 100.0
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="app.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "window_pid", return_value=999), \
                mock.patch.object(system, "kill_tree") as kill:
            self.assertNotIn("kill", self._items())
            self.api._close_app(force=True, target=(77, 900, "App", 100.0))
        kill.assert_not_called()

    def test_polite_close_stops_escalation_permanently_on_transient_or_persistent_window_loss(self):
        # Transient zero during wait must permanently stop escalation (never escalate early or late).
        owners = iter([900, 0, 900, 900])
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="app.exe"), \
                mock.patch.object(system, "IS_WINDOWS", True), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", side_effect=lambda _h: next(owners, 900)), \
                mock.patch("gamenow.services.quickmenu.time.sleep"), \
                mock.patch("gamenow.services.quickmenu.time.monotonic", side_effect=[0.0, 0.5, 5.0, 5.0]), \
                mock.patch.object(system, "close_window") as close, \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=False, target=(77, 900, "App", 100.0))
        close.assert_called_once_with(77)
        kill.assert_not_called()

    def _close_patches(self, **extra):
        """Common patches for a verified, safe, running target (pid 900, hwnd 77)."""
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(system, "own_pids", return_value={system.os.getpid()}))
        stack.enter_context(mock.patch.object(system, "process_name", return_value="app.exe"))
        stack.enter_context(mock.patch.object(system, "IS_WINDOWS", True))
        stack.enter_context(mock.patch.object(system, "window_pid", return_value=900))
        stack.enter_context(mock.patch("gamenow.services.quickmenu.time.sleep"))
        for name, value in extra.items():
            stack.enter_context(mock.patch.object(system, name, **value))
        return stack

    def test_force_close_rechecks_shutdown_after_blocking_validation(self):
        def shutdown_during_validation(*_a, **_kw):
            self.api._shutdown.set()
            return True
        with self._close_patches(pid_matches={"side_effect": shutdown_during_validation}), \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=True, target=(77, 900, "App", 100.0))
        kill.assert_not_called()

    def test_polite_close_rechecks_shutdown_after_blocking_validation(self):
        def shutdown_during_validation(*_a, **_kw):
            self.api._shutdown.set()
            return True
        with self._close_patches(pid_matches={"side_effect": shutdown_during_validation}), \
                mock.patch.object(system, "close_window") as close, \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=False, target=(77, 900, "App", 100.0))
        close.assert_not_called()
        kill.assert_not_called()

    def test_polite_close_wait_is_cancelled_when_shutdown_starts(self):
        with self._close_patches(pid_matches={"return_value": True}), \
                mock.patch("gamenow.services.quickmenu.time.monotonic", side_effect=[0.0, 0.5, 0.7, 5.0, 5.0]), \
                mock.patch.object(system, "close_window", side_effect=lambda _h: self.api._shutdown.set()) as close, \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=False, target=(77, 900, "App", 100.0))
        close.assert_called_once_with(77)
        kill.assert_not_called()

    def test_escalation_does_not_kill_when_shutdown_starts_during_final_identity_check(self):
        calls = {"n": 0}

        def pid_matches(*_a, **_kw):
            calls["n"] += 1
            if calls["n"] >= 2:   # start validation passed; the escalation check is the second
                self.api._shutdown.set()
            return True
        with self._close_patches(pid_matches={"side_effect": pid_matches}), \
                mock.patch("gamenow.services.quickmenu.time.monotonic", side_effect=[0.0, 5.0, 5.0, 5.0]), \
                mock.patch.object(system, "close_window") as close, \
                mock.patch.object(system, "kill_tree") as kill:
            self.api._close_app(force=False, target=(77, 900, "App", 100.0))
        close.assert_called_once_with(77)
        kill.assert_not_called()

    def test_closed_app_returns_through_the_controller_loop_not_the_close_thread(self):
        # The close thread must not restore GameNow itself: the controller loop also returns
        # when it sees the app end (a covered VacuumTube), and two threads moving and
        # scripting the same window at once is the freeze seen on build 39.
        self.api.hidden = True
        with self._close_patches(pid_matches={"side_effect": [True, False]}), \
                mock.patch.object(system, "close_window"), \
                mock.patch.object(system, "kill_tree"), \
                mock.patch.object(self.api, "_restore") as restore, \
                mock.patch.object(self.api.recall, "request") as recall:
            self.api._close_app(force=False, target=(77, 900, "App", 100.0))
        restore.assert_not_called()
        recall.assert_called_once_with()

    def test_force_closed_app_returns_through_the_controller_loop(self):
        self.api.hidden = True
        with self._close_patches(pid_matches={"return_value": True}), \
                mock.patch.object(system, "kill_tree") as kill, \
                mock.patch.object(self.api, "_restore") as restore, \
                mock.patch.object(self.api.recall, "request") as recall:
            self.api._close_app(force=True, target=(77, 900, "App", 100.0))
        kill.assert_called_once_with(900, started_at=100.0)
        restore.assert_not_called()
        recall.assert_called_once_with()

    def test_close_asks_for_no_return_when_gamenow_is_already_in_front(self):
        self.api.hidden = False
        with self._close_patches(pid_matches={"return_value": True}), \
                mock.patch.object(system, "kill_tree"), \
                mock.patch.object(self.api.recall, "request") as recall:
            self.api._close_app(force=True, target=(77, 900, "App", 100.0))
        recall.assert_not_called()

    def test_back_to_gamenow_over_a_hidden_app_returns_through_the_controller_loop(self):
        # The build 39 log ends at the Control Centre's "home": the menu's timer thread
        # restored GameNow itself while the loop was covering VacuumTube.
        self.api.hidden = True
        self.api.web_mode = False
        with mock.patch.object(self.api, "_close_menu"), \
                mock.patch.object(self.api, "_restore") as restore, \
                mock.patch.object(self.api.recall, "request") as recall:
            self.api._menu_do("home")
        restore.assert_not_called()
        recall.assert_called_once_with()

    def test_stale_menu_refresh_does_not_erase_the_current_generations_tokens(self):
        self.api.menu_open = True
        self.api._menu_gen = 4
        fresh = {"fresh-close": ("close", {"kind": "window", "hwnd": 77, "pid": 900}),
                 "fresh-kill": ("kill", {"kind": "window", "hwnd": 77, "pid": 900})}

        def resolve_then_menu_reopens(gen=None):
            # While this refresh was resolving, the menu was retired, reopened and re-minted.
            self.api._menu_gen = 5
            self.api._menu_close_tokens = dict(fresh)
            return {"kind": "window", "hwnd": 77, "pid": 900, "label": "App", "started_at": 100.0}
        with mock.patch.object(self.api, "_resolve_menu_close_target", side_effect=resolve_then_menu_reopens):
            items = self._items()
        self.assertNotIn("close", items)
        self.assertNotIn("kill", items)
        self.assertEqual(self.api._menu_close_tokens, fresh)

    def test_refresh_stalled_before_target_resolution_cannot_erase_a_newer_generations_tokens(self):
        self.api.menu_open = True
        self.api._menu_gen = 4
        fresh = {"fresh-close": ("close", {"kind": "window", "hwnd": 77, "pid": 900}),
                 "fresh-kill": ("kill", {"kind": "window", "hwnd": 77, "pid": 900})}

        def stalled_window_listing():
            # The old request is paused in an earlier step while the menu is retired and reopened.
            self.api._menu_gen = 5
            self.api._menu_close_tokens = dict(fresh)
            return []
        with mock.patch.object(self.api, "_switch_items", side_effect=stalled_window_listing), \
                mock.patch.object(self.api, "_resolve_menu_close_target",
                                  return_value={"kind": "window", "hwnd": 77, "pid": 900,
                                                "label": "App", "started_at": 100.0}):
            items = self._items()
        self.assertNotIn("close", items)
        self.assertEqual(self.api._menu_close_tokens, fresh)

    def test_concurrent_close_and_kill_and_refresh_before_delivery_dispatch_at_most_once(self):
        import threading
        from gamenow.services import quickmenu
        from gamenow.web_app import MenuApi
        native = MenuApi(self.api)
        self.api.menu_open = True
        self.api._menu_gen = 11
        self.api._menu_target = (77, 900, "App A")
        self.api._menu_target_started = 100.0
        timers = []
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="appa.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(quickmenu.threading, "Timer",
                                  side_effect=lambda _d, fn, args=(): timers.append((fn, args)) or mock.Mock()):
            items = {i["id"]: i for i in native.state()["items"]}
            close_tok = items["close"]["arg"]
            kill_tok = items["kill"]["arg"]
            barrier = threading.Barrier(2)
            results = {}

            def submit(kind, tok):
                barrier.wait()
                results[kind] = native.action(kind, tok)

            t1 = threading.Thread(target=submit, args=("close", close_tok))
            t2 = threading.Thread(target=submit, args=("kill", kill_tok))
            t1.start()
            t2.start()
            t1.join(timeout=5)
            t2.join(timeout=5)
            self.assertEqual(len(timers), 1)
            self.assertEqual(sum(1 for r in results.values() if "message" in r), 1)
            # Refreshing state() before timer delivery must NOT rearm close/kill in this generation.
            refreshed = {i["id"]: i for i in native.state()["items"]}
            self.assertNotIn("close", refreshed)
            self.assertNotIn("kill", refreshed)

        captured = []
        with mock.patch.object(quickmenu.threading, "Thread",
                               side_effect=lambda target, args=(), daemon=True: captured.append((target, args)) or mock.Mock()):
            timers[0][0](*timers[0][1])
            # Re-delivering the same callback a second time must not dispatch again.
            timers[0][0](*timers[0][1])
        self.assertEqual(len(captured), 1)

        # Sequential refresh-before-delivery: accept Close, refresh state(), confirm no Force close is minted.
        self.api.menu_open = True
        self.api._retire_menu_generation()
        timers.clear()
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="appa.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(quickmenu.threading, "Timer",
                                  side_effect=lambda _d, fn, args=(): timers.append((fn, args)) or mock.Mock()):
            items = {i["id"]: i for i in native.state()["items"]}
            self.assertEqual(native.action("close", items["close"]["arg"]), {})
            refreshed = {i["id"]: i for i in native.state()["items"]}
            self.assertNotIn("close", refreshed)
            self.assertNotIn("kill", refreshed)
            rejected = native.action("kill", items["kill"]["arg"])
            self.assertIn("message", rejected)
        self.assertEqual(len(timers), 1)
        captured.clear()
        with mock.patch.object(quickmenu.threading, "Thread",
                               side_effect=lambda target, args=(), daemon=True: captured.append((target, args)) or mock.Mock()):
            timers[0][0](*timers[0][1])
        self.assertEqual(len(captured), 1)
        self.assertFalse(captured[0][1][0])   # polite close, not forced

    def test_shutdown_retires_pending_force_close_before_auxiliary_cleanup(self):
        from gamenow import api as api_mod
        from gamenow.services import quickmenu
        from gamenow.web_app import MenuApi
        native = MenuApi(self.api)
        self.api.window = mock.Mock()
        self.api.menu_open = True
        self.api._retire_menu_generation()
        self.api._menu_target = (77, 900, "App A")
        self.api._menu_target_started = 100.0
        all_timers = []
        with mock.patch.object(system, "own_pids", return_value={system.os.getpid()}), \
                mock.patch.object(system, "process_name", return_value="appa.exe"), \
                mock.patch.object(system, "pid_matches", return_value=True), \
                mock.patch.object(system, "window_pid", return_value=900), \
                mock.patch.object(api_mod.threading, "Timer",
                                  side_effect=lambda _d, fn, args=(): all_timers.append((fn, args)) or mock.Mock()):
            kill_tok = {i["id"]: i for i in native.state()["items"]}["kill"]["arg"]
            self.assertEqual(native.action("kill", kill_tok), {})
            self.assertEqual(len(all_timers), 1)
            # Begin exit with launcher window present: delayed cleanup timer has NOT fired yet,
            # menu_open is still True, yet shutdown must immediately block Force close!
            self.api.request_exit()
            self.assertTrue(self.api._shutdown.is_set())
            self.assertTrue(self.api.menu_open)
            self.assertEqual(len(all_timers), 2)
            # Minting and acceptance are also rejected during shutdown.
            st_during_exit = {i["id"]: i for i in native.state()["items"]}
            self.assertNotIn("close", st_during_exit)
            self.assertNotIn("kill", st_during_exit)
            self.assertEqual(native.action("kill", kill_tok), {})

        menu_timer, exit_timer = all_timers[0], all_timers[1]
        captured = []
        with mock.patch.object(quickmenu.threading, "Thread",
                               side_effect=lambda target, args=(), daemon=True: captured.append((target, args)) or mock.Mock()):
            menu_timer[0](*menu_timer[1])
            # Also verify after auxiliary cleanup completes.
            with mock.patch.object(system, "repair_taskbar"):
                exit_timer[0](*exit_timer[1])
            menu_timer[0](*menu_timer[1])
        self.assertEqual(captured, [])


if __name__ == "__main__":
    unittest.main()
