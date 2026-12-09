"""Wi-Fi setup from the controller: nearby networks, joining one (with a password typed on
the on-screen keyboard) through Windows' own `netsh wlan`.

Parsing is pure (tested anywhere). netsh labels are translated on non-English Windows, so
values are recognised by their shape (SSID lines, "%" signals, authentication names), not
by the label text.

A new network is added as a Windows Wi-Fi profile (the same thing Windows' own Wi-Fi menu
creates); Windows encrypts the password when the profile is imported. The profile file
exists only for the moment netsh reads it, in a private temp folder, and is then deleted.
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from xml.sax.saxutils import escape

from . import log, win

_SSID = re.compile(r"^\s*SSID\s+\d+\s*:\s?(.*)$", re.IGNORECASE)
_AUTH = re.compile(r"^(open|owe|wpa|wep|shared)", re.IGNORECASE)


def _value(line: str) -> str | None:
    key, sep, value = line.partition(" :")
    if not sep:
        key, sep, value = line.partition(":")
    return value.strip() if sep else None


def parse_networks(text: str) -> list[dict]:
    """[{ssid, auth, secure, signal}] from `netsh wlan show networks mode=bssid`, strongest
    first, hidden (empty) names left out, one entry per name."""
    nets: list[dict] = []
    current = None
    for line in text.splitlines():
        m = _SSID.match(line)
        if m:
            current = {"ssid": m.group(1).strip(), "auth": "", "signal": 0}
            nets.append(current)
            continue
        if current is None:
            continue
        value = _value(line)
        if value is None:
            continue
        if not current["auth"] and _AUTH.match(value):
            current["auth"] = value
        elif value.endswith("%") and value[:-1].strip().isdigit():
            current["signal"] = max(current["signal"], int(value[:-1]))
    best: dict[str, dict] = {}
    for n in nets:
        if not n["ssid"]:
            continue
        n["secure"] = not n["auth"].lower().startswith(("open", "owe"))
        if n["ssid"] not in best or n["signal"] > best[n["ssid"]]["signal"]:
            best[n["ssid"]] = n
    return sorted(best.values(), key=lambda n: (-n["signal"], n["ssid"].lower()))


def parse_profiles(text: str) -> set[str]:
    """Saved Wi-Fi profile names from `netsh wlan show profiles` (indented "label : name")."""
    names = set()
    for line in text.splitlines():
        if line.startswith("    ") and line.strip() and not line.strip().startswith("-"):
            value = _value(line)
            if value and not value.startswith("<"):
                names.add(value)
    return names


def auth_settings(auth: str) -> tuple[str, str] | None:
    """(authentication, encryption) for a profile, or None when GameNow cannot join it
    (enterprise sign-in, WEP)."""
    a = auth.lower().replace(" ", "")
    if a.startswith("open"):
        return "open", "none"
    if a.startswith("owe"):
        return "OWE", "GCMP256"
    if "enterprise" in a or a.startswith(("wep", "shared")):
        return None
    if a.startswith("wpa3"):
        return "WPA3SAE", "AES"
    if a.startswith("wpa2"):
        return "WPA2PSK", "AES"
    if a.startswith("wpa"):
        return "WPAPSK", "AES"
    return None


def check_password(auth: tuple[str, str], password: str) -> str | None:
    """A reason the password cannot be right, or None."""
    if auth[0] in ("open", "OWE"):
        return None
    if not 8 <= len(password) <= 63:
        return "Wi-Fi passwords are 8 to 63 characters."
    return None


def profile_xml(ssid: str, auth: tuple[str, str], password: str = "") -> str:
    """A WLAN profile that joins automatically. The name is given in hex too, so any
    characters work."""
    hexname = ssid.encode("utf-8").hex().upper()
    security = ""
    if auth[0] not in ("open", "OWE"):
        security = ("<sharedKey><keyType>passPhrase</keyType><protected>false</protected>"
                    f"<keyMaterial>{escape(password)}</keyMaterial></sharedKey>")
    return (
        '<?xml version="1.0"?>'
        '<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">'
        f"<name>{escape(ssid)}</name>"
        f"<SSIDConfig><SSID><hex>{hexname}</hex><name>{escape(ssid)}</name></SSID></SSIDConfig>"
        "<connectionType>ESS</connectionType><connectionMode>auto</connectionMode>"
        "<MSM><security>"
        f"<authEncryption><authentication>{auth[0]}</authentication>"
        f"<encryption>{auth[1]}</encryption><useOneX>false</useOneX></authEncryption>"
        f"{security}</security></MSM></WLANProfile>")


# --- Windows ------------------------------------------------------------------------------

def _netsh(*args: str, timeout: float = 8) -> tuple[int, str]:
    out = subprocess.run(["netsh", "wlan", *args], capture_output=True, timeout=timeout,
                         creationflags=win.CREATE_NO_WINDOW)
    return out.returncode, out.stdout.decode("mbcs" if win.IS_WINDOWS else "utf-8", errors="replace")


def request_scan() -> None:
    """Ask every Wi-Fi adapter for a fresh scan (best effort; results take a few seconds)."""
    if not win.IS_WINDOWS:
        return
    try:
        wlan = ctypes.WinDLL("wlanapi")
        handle, version = ctypes.c_void_p(), ctypes.c_uint32()
        if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
            return
        try:
            info = ctypes.c_void_p()
            if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(info)) or not info:
                return
            # WLAN_INTERFACE_INFO_LIST: DWORD count, DWORD index, then 532-byte entries
            # that start with the interface GUID.
            count = ctypes.cast(info, ctypes.POINTER(ctypes.c_uint32))[0]
            base = info.value + 8
            for i in range(count):
                wlan.WlanScan(handle, ctypes.c_void_p(base + i * 532), None, None, None)
            wlan.WlanFreeMemory(info)
        finally:
            wlan.WlanCloseHandle(handle, None)
    except (OSError, AttributeError) as exc:
        log.write(f"wifi: scan request failed: {exc}")


def networks(scan: bool = True) -> dict:
    """{'networks': [...], 'saved': [...], 'available': bool}."""
    if not win.IS_WINDOWS:
        return {"networks": [], "saved": [], "available": False}
    if scan:
        request_scan()
        time.sleep(2.5)
    try:
        code, text = _netsh("show", "networks", "mode=bssid")
        _, prof = _netsh("show", "profiles")
    except (OSError, subprocess.SubprocessError) as exc:
        log.write(f"wifi: netsh failed: {exc}")
        return {"networks": [], "saved": [], "available": False}
    nets = parse_networks(text)
    saved = parse_profiles(prof)
    for n in nets:
        n["saved"] = n["ssid"] in saved
        n["joinable"] = auth_settings(n["auth"]) is not None or n["saved"]
    return {"networks": nets, "saved": sorted(saved), "available": code == 0}


def connect(ssid: str, auth: str, password: str = "") -> dict:
    """Join a network: a saved one directly, a new one by adding a profile first."""
    if not win.IS_WINDOWS:
        return {"ok": False, "message": "Wi-Fi setup needs Windows."}
    try:
        _, prof = _netsh("show", "profiles")
        if ssid not in parse_profiles(prof) or password:
            settings = auth_settings(auth)
            if settings is None:
                return {"ok": False, "message": "This network needs a sign-in GameNow cannot do. "
                                                "Use Windows' Wi-Fi settings."}
            problem = check_password(settings, password)
            if problem:
                return {"ok": False, "message": problem}
            with tempfile.TemporaryDirectory(prefix="gamenow-wifi-") as folder:
                path = Path(folder) / "profile.xml"
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(profile_xml(ssid, settings, password))
                code, out = _netsh("add", "profile", f"filename={path}", "user=current")
            if code != 0:
                log.write(f"wifi: adding a profile failed: {out.replace(ssid, '<network>').strip()[:200]}")
                return {"ok": False, "message": "Windows did not accept the network settings."}
        code, out = _netsh("connect", f"name={ssid}", f"ssid={ssid}")
    except (OSError, subprocess.SubprocessError) as exc:
        log.write(f"wifi: connect failed: {exc}")
        return {"ok": False, "message": "Could not reach Windows' Wi-Fi service."}
    if code != 0:
        log.write(f"wifi: connect to a network failed: {out.replace(ssid, '<network>').strip()[:200]}")
        return {"ok": False, "message": "Windows could not start connecting."}
    log.write("wifi: connecting to a network")   # the name stays out of the log
    return {"ok": True, "message": f"Connecting to {ssid}..."}
