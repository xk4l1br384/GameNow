import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch

from gamenow import steam_catalog, steam_setup

ACCOUNT = '76561198000000000'
KEY = '0123456789abcdef' * 2


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = steam_catalog.CatalogStore(Path(self.tmp.name) / 'catalog.json')
        self.protect = patch.object(steam_catalog.secret, 'protect', side_effect=lambda x: 'dpapi:' + x[::-1])
        self.reveal = patch.object(steam_catalog.secret, 'reveal', side_effect=lambda x: x[6:][::-1])
        self.fetch = patch.object(steam_catalog, 'fetch', return_value=[])
        self.protect.start(); self.reveal.start(); self.fetch.start()
        self.addCleanup(self.protect.stop); self.addCleanup(self.reveal.stop); self.addCleanup(self.fetch.stop)
        self.addCleanup(self.tmp.cleanup)
        self.setup = steam_setup.Setup(self.store, '127.0.0.1')
        self.addCleanup(self.close)

    def close(self):
        self.setup.cancel()
        self.setup.thread.join(2)

    def post(self, url=None, account=ACCOUNT, key=KEY):
        data = urllib.parse.urlencode({'account': account, 'key': key}).encode()
        try:
            with urllib.request.urlopen(url or self.setup.url, data, timeout=3) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            return exc.code

    def test_invalid_token_and_input(self):
        self.assertEqual(self.post(self.setup.url + 'x'), 404)
        self.assertEqual(self.post(account='bad'), 400)
        self.assertEqual(self.setup.status(), 'waiting')
        self.assertFalse(self.store.status()['connected'])

    def test_submit_once_stores_protected_and_stops(self):
        self.assertEqual(self.post(), 200)
        self.setup.thread.join(2)
        self.assertFalse(self.setup.thread.is_alive())
        self.assertEqual(self.setup.status(), 'complete')
        self.assertTrue(self.store.status()['connected'])
        contents = self.store.path.read_text()
        self.assertNotIn(ACCOUNT, contents)
        self.assertNotIn(KEY, contents)
        with self.assertRaises((OSError, urllib.error.URLError)):
            self.post()

    def test_expiry_and_cancel_stop_server(self):
        self.setup.expire()
        self.setup.thread.join(2)
        self.assertEqual(self.setup.status(), 'expired')
        self.assertFalse(self.setup.thread.is_alive())

    def test_token_is_consumed_before_fetch_finishes(self):
        entered, release = threading.Event(), threading.Event()
        def fetch(*args):
            entered.set(); release.wait(2); return []
        with patch.object(steam_catalog, 'fetch', side_effect=fetch):
            worker = threading.Thread(target=self.post)
            worker.start()
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.post(), 404)
            release.set(); worker.join(3); self.setup.thread.join(2)
        self.assertEqual(self.setup.status(), 'complete')

    def test_cancel_during_fetch_prevents_storage(self):
        entered, release = threading.Event(), threading.Event()
        def fetch(*args):
            entered.set(); release.wait(2); return []
        with patch.object(steam_catalog, 'fetch', side_effect=fetch):
            worker = threading.Thread(target=self.post)
            worker.start()
            self.assertTrue(entered.wait(2))
            self.setup.cancel()
            release.set(); worker.join(3); self.setup.thread.join(2)
        self.assertFalse(self.store.path.exists())
        self.assertEqual(self.setup.status(), 'cancelled')
        self.assertFalse(self.setup.thread.is_alive())

    def test_fail_closed_if_dpapi_unavailable(self):
        with patch.object(steam_catalog.secret, 'protect', return_value='plain'):
            self.assertEqual(self.post(), 400)
        self.setup.thread.join(2)
        self.assertEqual(self.setup.status(), 'failed')
        self.assertFalse(self.store.path.exists())

    def test_ttl_timer_expires(self):
        self.setup.cancel(); self.setup.thread.join(2)
        self.setup = steam_setup.Setup(self.store, '127.0.0.1', ttl=.1)
        self.setup.thread.join(2)
        self.assertEqual(self.setup.status(), 'expired')
        self.assertFalse(self.setup.thread.is_alive())
