import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gamenow import griddb, plex, remote, secret, win


def fake_dpapi(name, data):
    # Stand-in for Windows: reversible and clearly not the plain text.
    return bytes(b ^ 0x5A for b in data)


class SecretTests(unittest.TestCase):
    def test_off_windows_values_are_kept_as_given(self):
        with mock.patch.object(win, "IS_WINDOWS", False):
            self.assertEqual(secret.protect("abc"), "abc")
            self.assertEqual(secret.reveal("abc"), "abc")
            self.assertIsNone(secret.reveal("dpapi:AAAA"))   # cannot be read here

    def test_round_trip_and_older_plain_values(self):
        with mock.patch.object(win, "IS_WINDOWS", True), mock.patch.object(secret, "_call", side_effect=fake_dpapi):
            stored = secret.protect("plex-token-123")
            self.assertTrue(stored.startswith(secret.PREFIX))
            self.assertNotIn("plex-token-123", stored)
            self.assertEqual(secret.reveal(stored), "plex-token-123")
            self.assertEqual(secret.reveal("old-plain-value"), "old-plain-value")
            self.assertEqual(secret.protect(stored), stored)     # never encrypted twice

    def test_undecryptable_value(self):
        with mock.patch.object(win, "IS_WINDOWS", True), \
                mock.patch.object(secret, "_call", side_effect=OSError(13, "bad data")):
            self.assertIsNone(secret.reveal("dpapi:AAAA"))

    @unittest.skipUnless(win.IS_WINDOWS, "real DPAPI needs Windows")
    def test_real_dpapi_on_windows(self):
        stored = secret.protect("héllo-🎮")
        self.assertTrue(stored.startswith(secret.PREFIX))
        self.assertEqual(secret.reveal(stored), "héllo-🎮")


class StoredSecretsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        patches = [mock.patch.object(win, "IS_WINDOWS", True),
                   mock.patch.object(secret, "_call", side_effect=fake_dpapi)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_plex_tokens_encrypted_on_disk(self):
        path = self.dir / "plex.json"
        plex.save({"client_id": "c", "token": "user-token",
                   "server": {"name": "S", "token": "server-token", "uri": "http://s"}}, path)
        raw = path.read_text()
        self.assertNotIn("user-token", raw)
        self.assertNotIn("server-token", raw)
        data = plex.load(path)
        self.assertEqual((data["token"], data["server"]["token"]), ("user-token", "server-token"))

    def test_plex_plain_token_from_an_older_version_is_read_then_encrypted(self):
        path = self.dir / "plex.json"
        path.write_text(json.dumps({"client_id": "c", "token": "old-plain"}))
        self.assertEqual(plex.load(path)["token"], "old-plain")
        plex.update(lambda d: None, path)
        self.assertNotIn("old-plain", path.read_text())

    def test_plex_token_from_another_pc_means_not_linked(self):
        path = self.dir / "plex.json"
        path.write_text(json.dumps({"client_id": "c", "token": "dpapi:AAAA"}))
        with mock.patch.object(secret, "_call", side_effect=OSError(13, "no")):
            self.assertFalse(plex.linked(path))

    def test_steamgriddb_key(self):
        path = self.dir / "key.txt"
        griddb.save_key("abc123def", path)
        self.assertNotIn("abc123def", path.read_text())
        self.assertEqual(griddb.read_key(path), "abc123def")

    def test_remote_key_migrates(self):
        path = self.dir / "remote.json"
        path.write_text(json.dumps({"key": "k" * 22}))
        self.assertEqual(remote.load_key(path), "k" * 22)
        self.assertNotIn("k" * 22, path.read_text())
        self.assertEqual(remote.load_key(path), "k" * 22)


if __name__ == "__main__":
    unittest.main()
