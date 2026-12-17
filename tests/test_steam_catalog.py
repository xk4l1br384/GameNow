import io
import json
import unittest
import urllib.error
from unittest.mock import Mock

from gamenow import steam_catalog as catalog


class CatalogTests(unittest.TestCase):
    def test_payload_valid_empty_duplicate_and_strict(self):
        parse = catalog.parse_payload
        self.assertEqual(parse({"response": {"game_count": 0}}), [])
        self.assertEqual(parse({"response": {"game_count": 2, "games": [{"appid": 1, "name": "One"}, {"appid": 1, "name": "One"}]}}), [{"appid": 1, "name": "One"}])
        for payload in ({"response": {}}, {"response": {"game_count": 1}}, {"response": {"game_count": 1, "games": [{"appid": True, "name": "A"}]}}, {"response": {"game_count": 1, "games": [{"appid": 0, "name": "A"}]}}):
            with self.subTest(payload=payload), self.assertRaises(catalog.CatalogError):
                parse(payload)

    def test_http_errors_do_not_expose_credentials(self):
        for status, code in ((401, "unauthorized"), (429, "rate_limited"), (503, "server_error"), (302, "http_error")):
            opener = Mock()
            opener.open.side_effect = urllib.error.HTTPError("https://secret", status, "secret", {}, None)
            with self.assertRaises(catalog.CatalogError) as err:
                catalog.fetch("76561198000000000", "a" * 32, opener)
            self.assertEqual(str(err.exception), code)
            self.assertNotIn("secret", str(err.exception))

    def test_success_timeout_and_size(self):
        opener = Mock()
        opener.open.return_value.__enter__ = Mock(return_value=io.BytesIO(json.dumps({"response": {"game_count": 0}}).encode()))
        opener.open.return_value.__exit__ = Mock(return_value=False)
        self.assertEqual(catalog.fetch("76561198000000000", "a" * 32, opener), [])
        opener.open.return_value.__enter__.return_value = io.BytesIO(b"x" * (catalog.MAX_BYTES + 1))
        with self.assertRaises(catalog.CatalogError) as too_large:
            catalog.fetch("76561198000000000", "a" * 32, opener)
        self.assertEqual(too_large.exception.code, "too_large")
        opener.open.side_effect = TimeoutError()
        with self.assertRaises(catalog.CatalogError) as err:
            catalog.fetch("76561198000000000", "a" * 32, opener)
        self.assertEqual(err.exception.code, "offline")

    def test_redirects_are_not_followed(self):
        self.assertIsNone(catalog._NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com/"))

class StoreTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = catalog.CatalogStore(Path(self.temp.name) / "catalog.json")
        self.account = "76561198000000000"
        self.key = "0123456789abcdef" * 2
        self.protect = patch.object(catalog.secret, "protect", side_effect=lambda x: "dpapi:" + x[::-1])
        self.reveal = patch.object(catalog.secret, "reveal", side_effect=lambda x: x[6:][::-1])
        self.protect.start(); self.reveal.start()
        self.addCleanup(self.protect.stop); self.addCleanup(self.reveal.stop)

    def test_fail_closed(self):
        from unittest.mock import patch
        with patch.object(catalog.secret, "protect", side_effect=lambda x: x), self.assertRaises(catalog.CatalogError) as err:
            self.store.connect(self.account, self.key)
        self.assertEqual(err.exception.code, "secure_storage_unavailable")
        self.assertFalse(self.store.path.exists())

    def test_stale_failure_and_disconnect(self):
        from unittest.mock import patch
        with patch.object(catalog, "fetch", return_value=[{"appid": 1, "name": "A"}]):
            self.store.connect(self.account, self.key)
        self.assertNotIn(self.key, self.store.path.read_text())
        with patch.object(catalog, "fetch", side_effect=catalog.CatalogError("ambiguous_empty")):
            with self.assertRaises(catalog.CatalogError):
                self.store.refresh()
        self.assertTrue(self.store.status()["stale"])
        self.assertEqual(self.store.games(), [{"appid": 1, "name": "A"}])
        self.store.disconnect()
        self.assertFalse(self.store.status()["connected"])
        self.assertFalse(self.store.path.exists())

    def test_confirmed_empty_replaces_cache(self):
        from unittest.mock import patch
        with patch.object(catalog, "fetch", side_effect=[[{"appid": 1, "name": "A"}], []]):
            self.store.connect(self.account, self.key)
            self.store.refresh()
        self.assertTrue(self.store.status()["connected"])
        self.assertEqual(self.store.games(), [])

    def test_profile_isolation_and_age(self):
        from unittest.mock import patch
        other = catalog.CatalogStore(self.store.path.parent / "other" / "catalog.json")
        with patch.object(catalog, "fetch", return_value=[]):
            self.store.connect(self.account, self.key)
        self.assertFalse(other.status()["connected"])
        with patch.object(catalog.time, "time", return_value=catalog.time.time() + catalog.STALE_SECONDS + 1):
            self.assertTrue(self.store.status()["stale"])

    def test_numeric_deduplication(self):
        games = [{"appid": 10, "name": "A"}, {"appid": 20, "name": "B"}, {"appid": 30, "name": "C"}]
        self.assertEqual(catalog.owned_not_installed(games, ["00010"], ["20"]), [{"appid": 30, "name": "C"}])
        self.assertEqual(len(games), 3)

    def test_automatic_backoff_is_capped_and_manual_refresh_bypasses_it(self):
        from unittest.mock import patch
        with patch.object(catalog, "fetch", return_value=[{"appid": 1, "name": "A"}]):
            self.store.connect(self.account, self.key)
        now = [1000.0]
        with patch.object(catalog.time, "monotonic", side_effect=lambda: now[0]), \
             patch.object(catalog, "fetch", side_effect=catalog.CatalogError("rate_limited")) as fetch:
            for attempt in range(10):
                with self.assertRaises(catalog.CatalogError):
                    self.store.refresh(automatic=True)
                delay = min(catalog.BACKOFF_MAX, catalog.BACKOFF_INITIAL * 2 ** attempt)
                self.assertEqual(self.store._retry_at, now[0] + delay)
                with self.assertRaises(catalog.CatalogError) as err:
                    self.store.refresh(automatic=True)
                self.assertEqual(err.exception.code, "backoff")
                self.assertEqual(fetch.call_count, attempt + 1)
                now[0] += delay
            with self.assertRaises(catalog.CatalogError):
                self.store.refresh(automatic=False)
            self.assertEqual(fetch.call_count, 11)
        self.assertEqual(self.store.games(), [{"appid": 1, "name": "A"}])
        with patch.object(catalog, "fetch", return_value=[]):
            self.store.refresh(automatic=False)
        self.assertEqual(self.store._retry_at, 0)
        self.assertEqual(self.store._backoff_failures, 0)
    def test_automatic_backoff_only_for_transient_errors(self):
        from unittest.mock import patch
        with patch.object(catalog, "fetch", return_value=[]):
            self.store.connect(self.account, self.key)
        with patch.object(catalog.time, "monotonic", return_value=1000):
            for code in ("offline", "server_error", "rate_limited"):
                self.store._reset_backoff()
                with patch.object(catalog, "fetch", side_effect=catalog.CatalogError(code)):
                    with self.assertRaises(catalog.CatalogError):
                        self.store.refresh(automatic=True)
                self.assertEqual(self.store._retry_at, 1060)
            self.store._reset_backoff()
            with patch.object(catalog, "fetch", side_effect=catalog.CatalogError("unauthorized")):
                with self.assertRaises(catalog.CatalogError):
                    self.store.refresh(automatic=True)
            self.assertEqual(self.store._retry_at, 0)
