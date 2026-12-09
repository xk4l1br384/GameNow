import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from gamenow import wifi

NETWORKS = """
Interface name : Wi-Fi
There are 4 networks currently visible.

SSID 1 : Home Net
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
    Encryption              : CCMP
    BSSID 1                 : aa:bb:cc:dd:ee:01
         Signal             : 62%
         Radio type         : 802.11ax
    BSSID 2                 : aa:bb:cc:dd:ee:02
         Signal             : 88%

SSID 2 : Cafe
    Network type            : Infrastructure
    Authentification        : Ouvert
    Authentication          : Open
    Encryption              : None
    BSSID 1                 : aa:bb:cc:dd:ee:03
         Signal             : 40%

SSID 3 :
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
         Signal             : 99%

SSID 4 : Office
    Network type            : Infrastructure
    Authentication          : WPA2-Enterprise
         Signal             : 70%
"""

PROFILES = """
Profiles on interface Wi-Fi:

Group policy profiles (read only)
---------------------------------
    <None>

User profiles
-------------
    All User Profile     : Home Net
    All User Profile     : Old Place
"""


class ParseTests(unittest.TestCase):
    def test_networks(self):
        nets = wifi.parse_networks(NETWORKS)
        self.assertEqual([n["ssid"] for n in nets], ["Home Net", "Office", "Cafe"])
        home = nets[0]
        self.assertEqual((home["signal"], home["auth"], home["secure"]), (88, "WPA2-Personal", True))
        self.assertFalse(nets[2]["secure"])

    def test_profiles(self):
        self.assertEqual(wifi.parse_profiles(PROFILES), {"Home Net", "Old Place"})

    def test_auth_settings(self):
        self.assertEqual(wifi.auth_settings("WPA2-Personal"), ("WPA2PSK", "AES"))
        self.assertEqual(wifi.auth_settings("WPA3-Personal"), ("WPA3SAE", "AES"))
        self.assertEqual(wifi.auth_settings("WPA-Personal"), ("WPAPSK", "AES"))
        self.assertEqual(wifi.auth_settings("Open"), ("open", "none"))
        self.assertIsNone(wifi.auth_settings("WPA2-Enterprise"))
        self.assertIsNone(wifi.auth_settings("WEP"))

    def test_password_length(self):
        self.assertIsNotNone(wifi.check_password(("WPA2PSK", "AES"), "short"))
        self.assertIsNone(wifi.check_password(("WPA2PSK", "AES"), "longenough"))
        self.assertIsNone(wifi.check_password(("open", "none"), ""))


class ProfileTests(unittest.TestCase):
    NS = "{http://www.microsoft.com/networking/WLAN/profile/v1}"

    def test_profile_escapes_and_hexes(self):
        xml = wifi.profile_xml('Tom & "Jerry" <5G>', ("WPA2PSK", "AES"), "p<a>ss&word")
        root = ET.fromstring(xml)
        ns = self.NS
        self.assertEqual(root.find(f"{ns}name").text, 'Tom & "Jerry" <5G>')
        self.assertEqual(bytes.fromhex(root.find(f"{ns}SSIDConfig/{ns}SSID/{ns}hex").text).decode(), 'Tom & "Jerry" <5G>')
        self.assertEqual(root.find(f".//{ns}keyMaterial").text, "p<a>ss&word")
        self.assertEqual(root.find(f".//{ns}authentication").text, "WPA2PSK")

    def test_open_profile_has_no_key(self):
        root = ET.fromstring(wifi.profile_xml("Cafe", ("open", "none")))
        self.assertIsNone(root.find(f".//{self.NS}sharedKey"))


class ConnectTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(wifi.win, "IS_WINDOWS", True)
        p.start()
        self.addCleanup(p.stop)
        self.calls = []
        self.files = []

        def netsh(*args, timeout=8):
            self.calls.append(args)
            if args[:2] == ("show", "profiles"):
                return 0, PROFILES
            if args[0] == "add":
                path = args[2].split("=", 1)[1]
                with open(path, encoding="utf-8") as fh:
                    self.files.append((path, fh.read()))
            return 0, ""
        q = mock.patch.object(wifi, "_netsh", side_effect=netsh)
        q.start()
        self.addCleanup(q.stop)

    def test_saved_network_connects_directly(self):
        r = wifi.connect("Home Net", "WPA2-Personal")
        self.assertTrue(r["ok"])
        self.assertFalse(any(c[0] == "add" for c in self.calls))
        self.assertEqual(self.calls[-1], ("connect", "name=Home Net", "ssid=Home Net"))

    def test_new_network_adds_profile_then_deletes_the_file(self):
        import os
        r = wifi.connect("New", "WPA2-Personal", "correct horse")
        self.assertTrue(r["ok"])
        path, body = self.files[0]
        self.assertIn("correct horse", body)
        self.assertFalse(os.path.exists(path))

    def test_bad_password_and_enterprise_refused(self):
        self.assertFalse(wifi.connect("New", "WPA2-Personal", "short")["ok"])
        self.assertFalse(wifi.connect("Office", "WPA2-Enterprise", "whatever123")["ok"])
        self.assertFalse(any(c[0] in ("add", "connect") for c in self.calls))


if __name__ == "__main__":
    unittest.main()
