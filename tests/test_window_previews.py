"""DWM calls are faked even on Windows."""
import ctypes
import json
import os
import unittest
from unittest.mock import Mock, patch

from gamenow import system
from gamenow.window_previews import _Dwm, _fit, Session
from gamenow.services.quickmenu import QuickMenuMixin


class ThumbnailTests(unittest.TestCase):
    def test_fit_client_coordinates(self):
        self.assertEqual(_fit([0, 0, .5, .5], 1920, 1080, (400, 400)), (210, 0, 750, 540))
        self.assertEqual(_fit([.5, .5, 1, 1], 800, 600, (800, 400)), (400, 350, 800, 550))
        for box in [None, [], [-1, 0, 1, 1], [0, 0, 2, 1], [0, 0, 0, 1],
                    [0, 0, float('nan'), 1], [True, 0, 1, 1]]:
            self.assertIsNone(_fit(box, 800, 600, (800, 400)))

    def test_native_cleanup(self):
        def register(dest, src, handle):
            handle._obj.value = 100
            return 0

        def size(handle, ptr):
            ptr._obj.cx, ptr._obj.cy = 800, 400
            return 0

        def client(dest, ptr):
            ptr._obj.right, ptr._obj.bottom = 1600, 900
            return True

        dwm = _Dwm.__new__(_Dwm)
        dwm.minimized = Mock(return_value=False)
        dwm.register, dwm.size, dwm.client = register, size, client
        dwm.update, dwm.unregister = Mock(return_value=-1), Mock()
        self.assertIsNone(dwm.show(10, 20, [0, 0, 1, 1]))
        dwm.unregister.assert_called_once()
        dwm.update.return_value = 0
        self.assertEqual(dwm.show(10, 20, [0, 0, 1, 1]).value, 100)
        dwm.minimized.return_value = True
        self.assertIsNone(dwm.show(10, 20, [0, 0, 1, 1]))
        self.assertEqual(dwm.update.call_count, 2)

    def test_ctypes_signatures_on_windows(self):
        if os.name == "nt":
            native = _Dwm()
            self.assertEqual(ctypes.sizeof(native.unregister.argtypes[0]), ctypes.sizeof(ctypes.c_void_p))

    def test_closed_source_releases_handle(self):
        session = Session()
        session.dwm = Mock()
        session.source, session.handle = (5, 10, 20.0), 42
        with patch.object(system, "window_pid", return_value=0):
            session.check_source()
            session.check_source()
        session.dwm.unregister.assert_called_once_with(42)

    def test_identity_and_order(self):
        session = Session()
        session.targets["5"] = (5, 7, 1.0)
        session.dwm = Mock()
        with patch.object(system, "window_pid", side_effect=lambda h: 7 if h == 5 else os.getpid()), \
                patch.object(system, "pid_matches", return_value=True) as matches:
            def send(seq, key="5", token=session.token):
                session.request(json.dumps(dict(token=token, seq=seq, id=key, box=[0, 0, 1, 1])), lambda: 2)
            send(1, "99")
            send(2, token="retired")
            session.dwm.show.assert_not_called()
            send(3)
            send(5, "")
            send(4)
            matches.return_value = False
            send(6)
            session.dwm.show.assert_called_once()
            session.dwm.unregister.assert_called_once()
            self.assertIsNone(session.handle)

    def test_menu_retirement_and_hosts(self):
        menu = QuickMenuMixin()
        menu.menu_open = True
        menu._hwnd = Mock(return_value=100)
        preview = menu._switch_previews = Mock()
        preview.request.side_effect = lambda arg, destination: destination()
        for inline in (True, False):
            menu._inline_menu = inline
            menu.menu_action("switch-preview", "{}")
        self.assertEqual(len(set(c.args for c in menu._hwnd.call_args_list)), 2)
        menu._retire_menu_generation()
        menu.menu_action("switch-preview", "{}")
        self.assertEqual(preview.request.call_count, 2)
        preview.clear.assert_called_once()

    def test_unidentified_source_stays_switchable(self):
        menu = QuickMenuMixin()
        menu._switch_targets = Mock(return_value=[(1, 88, "Player")])
        session = Session()
        with patch.object(system, "process_started_at", return_value=None):
            self.assertEqual(menu._switch_items(session), menu._switch_items())
            self.assertFalse(session.targets)
