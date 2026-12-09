"""Wi-Fi setup for the page (Settings > Wi-Fi)."""
from __future__ import annotations

from .. import bluetooth, config, launcher, log, system, wifi, win

# Windows' Settings app, opened for Bluetooth pairing: the controller works as a mouse there.
WINDOWS_SETTINGS = config.Tile(config.PROGRAM, "Windows Settings", "SystemSettings.exe", "#0078d4",
                               id="windows-settings")


class NetworkMixin:
    """Nearby Wi-Fi networks and joining one; Bluetooth devices and pairing."""

    def _bluetooth(self) -> dict:
        devices = bluetooth.paired_devices()
        return {"available": devices is not None, "devices": devices or []}

    def _open_bluetooth_settings(self) -> dict:
        """Windows' own Bluetooth page, GameNow hidden until it is closed."""
        if not win.IS_WINDOWS:
            return {"message": "Bluetooth settings need Windows."}
        try:
            win.open_uri(bluetooth.SETTINGS_URI)
        except OSError as exc:
            log.write(f"bluetooth: could not open Windows' Bluetooth settings: {exc}")
            return {"message": "Could not open Windows' Bluetooth settings."}
        log.write("bluetooth: opened Windows' Bluetooth settings (controller as mouse)")
        self.watch = launcher.RunWatch(settings_window_probe(), 20.0)
        self.active_tile = WINDOWS_SETTINGS
        self._hide()
        return {"refresh": False}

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


def settings_window_probe():
    """Running while Windows' Settings app shows a window (its process can stay suspended in
    the background after the window closes, so the process alone is not enough)."""
    def probe() -> bool:
        try:
            import psutil
            pids = [p.pid for p in psutil.process_iter(["name"])
                    if (p.info.get("name") or "").lower() == "systemsettings.exe"]
        except Exception:   # noqa: BLE001
            return False
        return bool(pids) and system.main_window(pids) != 0
    return probe
