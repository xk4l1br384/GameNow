import hashlib
import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from gamenow import qr, remote, system
from gamenow.web_app import Api


def bits(m):
    return "".join("".join("1" if v else "0" for v in row) for row in m)


class QrTests(unittest.TestCase):
    def test_reed_solomon_matches_the_standard_example(self):
        # ISO/IEC 18004 worked example: "01234567", version 1-M.
        data = [0x10, 0x20, 0x0C, 0x56, 0x61, 0x80, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11, 0xEC, 0x11]
        self.assertEqual(qr.rs_encode(data, 10), [0xA5, 0x24, 0xD4, 0xC1, 0xED, 0x36, 0xC7, 0x87, 0x2C, 0x55])

    def test_versions(self):
        self.assertEqual(qr.choose_version(1), 1)
        self.assertEqual(qr.choose_version(14), 1)
        self.assertEqual(qr.choose_version(15), 2)
        self.assertEqual(qr.choose_version(213), 10)
        with self.assertRaises(ValueError):
            qr.choose_version(214)

    def test_known_codes(self):
        # Matrices checked with an independent decoder (jsQR) when this encoder was written.
        cases = {"http://192.168.1.23:47800/#k=Zx8_aQ3mP0rT7vW2yB5dLg": (33, "8414e75ac27d679943d448dc22d5d81047f41f83"),
                 "z" * 213: (57, "026e415497f245fc047ca70830dfcc67f82ffe75")}
        for text, (size, digest) in cases.items():
            m = qr.encode(text)
            self.assertEqual(len(m), size)
            self.assertEqual(hashlib.sha1(bits(m).encode()).hexdigest(), digest)

    def test_structure(self):
        m = qr.encode("hello", mask=3)
        finder = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
        for x0, y0 in ((0, 0), (len(m) - 7, 0), (0, len(m) - 7)):
            self.assertEqual(["".join("1" if m[y0 + y][x0 + x] else "0" for x in range(7)) for y in range(7)], finder)
        self.assertEqual("".join("1" if m[6][x] else "0" for x in range(8, len(m) - 8)), "10101")   # timing
        self.assertTrue(m[len(m) - 8][8])   # dark module
        # Format bits (top-left copy) read back as level M with the forced mask.
        # Bit i of the 15 format bits, where the encoder puts it: column 8 going down, then row 8
        # going left (skipping the timing pattern).
        cells = [(8, y) for y in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(x, 8) for x in (5, 4, 3, 2, 1, 0)]
        value = sum((1 << i) for i, (x, y) in enumerate(cells) if m[y][x]) ^ 0x5412
        self.assertEqual(value >> 10, 0b00011)

    def test_svg(self):
        svg = qr.svg("x")
        self.assertTrue(svg.startswith("<svg") and 'viewBox="0 0 29 29"' in svg)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        handlers = {"GET /api/state": lambda body: {"screen": "home"},
                    "POST /api/press": lambda body: self.calls.append(body) or {"ok": True},
                    "POST /api/boom": lambda body: 1 / 0}
        self.server = remote.RemoteServer("k" * 22, handlers, ports=range(47850, 47860))
        self.port = self.server.start("127.0.0.1")
        self.addCleanup(self.server.stop)

    def req(self, method, path, body=None, key="k" * 22, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        headers = {"X-GameNow-Key": key} if key else {}
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_page_needs_no_key_but_api_does(self):
        status, body = self.req("GET", "/", key=None)
        self.assertEqual(status, 200)
        self.assertIn(b"GameNow Remote", body)
        self.assertEqual(self.req("GET", "/api/state", key=None)[0], 401)
        self.assertEqual(self.req("GET", "/api/state", key="wrong")[0], 401)
        status, body = self.req("GET", "/api/state")
        self.assertEqual((status, json.loads(body)), (200, {"screen": "home"}))

    def test_post_body_limits_and_errors(self):
        self.assertEqual(self.req("POST", "/api/press", {"button": "a"})[0], 200)
        self.assertEqual(self.calls, [{"button": "a"}])
        self.assertEqual(self.req("POST", "/api/press", raw=b"not json")[0], 400)
        self.assertEqual(self.req("POST", "/api/press", raw=b"[1]")[0], 400)
        self.assertEqual(self.req("POST", "/api/press", raw=b"x" * 5000)[0], 413)
        self.assertEqual(self.req("GET", "/api/nothing")[0], 404)
        self.assertEqual(self.req("POST", "/api/boom", {})[0], 500)
        self.assertEqual(self.req("GET", "/api/state")[0], 200)   # still serving

    def test_malformed_lengths_are_refused(self):
        for bad in ("abc", "-1", "1e3", "+5"):
            status = self.raw(f"POST /api/press HTTP/1.1\r\nHost: x\r\nX-GameNow-Key: {'k' * 22}\r\n"
                              f"Content-Length: {bad}\r\n\r\n")
            self.assertIn(status, ("400", "closed"), bad)
        self.assertEqual(self.req("GET", "/api/state")[0], 200)

    def raw(self, text):
        import socket
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        try:
            s.sendall(text.encode())
            data = s.recv(100)
            return data.split(b" ")[1].decode() if data else "closed"
        finally:
            s.close()

    def test_idle_connections_are_dropped(self):
        import socket
        import time as _time
        from gamenow import remote as r
        with mock.patch.object(r, "REQUEST_TIMEOUT", 1):
            srv = r.RemoteServer("k" * 22, {}, ports=range(47860, 47870))
            port = srv.start("127.0.0.1")
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=5)
                t = _time.monotonic()
                self.assertEqual(s.recv(10), b"")     # closed by the server
                self.assertLess(_time.monotonic() - t, 4)
                s.close()
            finally:
                srv.stop()

    def test_connection_cap(self):
        import socket
        from gamenow import remote as r
        with mock.patch.object(r, "MAX_CONNECTIONS", 2), mock.patch.object(r, "REQUEST_TIMEOUT", 3):
            srv = r.RemoteServer("k" * 22, {"GET /api/state": lambda b: {}}, ports=range(47870, 47880))
            port = srv.start("127.0.0.1")
            try:
                held = [socket.create_connection(("127.0.0.1", port)) for _ in range(2)]
                import time as _time
                _time.sleep(0.3)
                extra = socket.create_connection(("127.0.0.1", port), timeout=3)
                self.assertEqual(extra.recv(10), b"")   # refused while both slots are busy
                for s in held + [extra]:
                    s.close()
            finally:
                srv.stop()

    def test_home_network_only(self):
        from collections import namedtuple
        from gamenow import remote as r
        Addr = namedtuple("Addr", "family address netmask broadcast ptp")
        nics = {"Wi-Fi": [Addr(2, "192.168.1.23", "255.255.255.0", None, None)],
                "vEthernet (WSL)": [Addr(2, "172.20.0.1", "255.255.240.0", None, None)]}
        nets = r.home_networks("192.168.1.23", nics)
        self.assertEqual([str(n) for n in nets], ["192.168.1.0/24"])
        self.assertTrue(r.allowed_client("192.168.1.40", nets))
        self.assertTrue(r.allowed_client("127.0.0.1", nets))
        self.assertFalse(r.allowed_client("172.20.5.5", nets))     # the WSL machine
        self.assertFalse(r.allowed_client("10.8.0.2", nets))       # a VPN peer
        self.assertTrue(r.allowed_client("10.8.0.2", []))          # unknown network: private is allowed
        self.assertEqual(r.home_networks("", nics), [])

    def test_only_home_network_clients(self):
        for ok in ("192.168.1.20", "10.0.0.4", "172.16.5.5", "127.0.0.1", "::1", "fe80::1%3", "::ffff:192.168.1.2"):
            self.assertTrue(remote.allowed_client(ok), ok)
        for bad in ("8.8.8.8", "1.1.1.1", "2001:4860::8888", "nonsense"):
            self.assertFalse(remote.allowed_client(bad), bad)

    def test_key_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "remote.json"
            key = remote.load_key(path)
            self.assertGreaterEqual(len(key), 20)
            self.assertEqual(remote.load_key(path), key)
            path.write_text("{bad")
            self.assertNotEqual(remote.load_key(path), key)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        self.api = Api(config_path=self.path, start_threads=False)
        self.api.add_tile("steam", "1001", "Neon Drift")
        self.js, self.emitted = [], []
        self.api._run_js = self.js.append
        self.api._emit = self.emitted.append
        self.addCleanup(self.api._remote_stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_turn_on_shows_code_and_persists(self):
        with mock.patch.object(remote, "lan_address", return_value="192.168.1.23"), \
                mock.patch.object(remote, "PORTS", range(47870, 47880)):
            info = self.api.activate("action:remote-on")
            self.assertTrue(info["on"])
            self.assertTrue(info["url"].startswith("http://192.168.1.23:4787"))
            self.assertIn("#k=", info["url"])
            self.assertTrue(info["qr"].startswith("<svg"))
            old = self.api._remote.key
            renewed = self.api.activate("action:remote-newkey")
            self.assertNotEqual(self.api._remote.key, old)
            self.assertNotIn(old, renewed["url"])
        self.assertTrue(Api(config_path=self.path, start_threads=False).settings["remote"])
        off = self.api.activate("action:remote-off")
        self.assertFalse(off["on"])
        self.assertFalse(self.api._remote.running)

    def test_no_network(self):
        with mock.patch.object(remote, "lan_address", return_value=None), \
                mock.patch.object(remote, "PORTS", range(47880, 47890)):
            info = self.api.activate("action:remote-on")
        self.assertIn("network", info["message"])

    def test_buttons_follow_the_screen(self):
        self.api.remote_press("down")
        self.assertEqual(self.emitted, ["down"])
        with mock.patch.object(self.api, "_open_menu") as menu:
            self.api.remote_press("menu")
        menu.assert_called_once()
        self.api.hidden = True
        with mock.patch.object(system, "tap") as tap:
            self.api.remote_press("a")
            self.api.remote_press("y")   # nothing for the app
        tap.assert_called_once_with("enter")
        self.api.hidden, self.api.web_mode = False, True
        with mock.patch.object(self.api, "_web_command") as web, mock.patch.object(self.api, "_close_web") as close:
            self.api.remote_press("right")
            self.api.remote_press("view")
        web.assert_called_once_with("right")
        close.assert_called_once()
        self.assertEqual(self.api.remote_press("selfdestruct"), {"ok": False})

    def test_text_and_launch(self):
        self.api.remote_text("neon")
        self.assertIn('remoteText("neon")', self.js[-1])
        self.api.hidden = True
        with mock.patch.object(system, "type_text") as typed:
            self.api.remote_text("hello")
        typed.assert_called_once_with("hello")
        tile = next(t for t in self.api.tiles if t.name == "Neon Drift")
        self.assertFalse(self.api.remote_launch(tile.id)["ok"])   # something is running
        self.api.hidden = False
        self.assertTrue(self.api.remote_launch(tile.id)["ok"])
        self.assertIn("remoteLaunch", self.js[-1])
        self.assertFalse(self.api.remote_launch("nope")["ok"])

    def test_library_and_state(self):
        names = [i["name"] for i in self.api.remote_library()["items"]]
        self.assertIn("Neon Drift", names)
        self.assertEqual(self.api.remote_state()["screen"], "home")

    def test_type_text_off_windows(self):
        if system.IS_WINDOWS:
            self.skipTest("Windows")
        system.type_text("abc")   # no-op, no error


if __name__ == "__main__":
    unittest.main()
