"""Wi-Fi setup for the page (Settings > Wi-Fi)."""
from __future__ import annotations

from .. import wifi


class NetworkMixin:
    """Nearby Wi-Fi networks and joining one."""

    def wifi_networks(self) -> dict:
        result = wifi.networks(scan=True)
        current = wifi_now()
        result["current"] = current.get("ssid") if current else None
        return result

    def wifi_connect(self, ssid: str, auth: str, password: str = "") -> dict:
        ssid, auth, password = str(ssid)[:32 * 4], str(auth)[:40], str(password)[:63]
        if not ssid.strip():
            return {"ok": False, "message": "Choose a network."}
        return wifi.connect(ssid, auth, password)


def wifi_now() -> dict | None:
    from .. import system
    return system.wifi()
