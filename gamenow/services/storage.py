"""Storage and downloads: drive space, the biggest installed games and Steam's download queue."""
from __future__ import annotations

import os
import time

from .. import captures, config, log, steam_library, system, win
from ..steam_library import size_text

LOW_SPACE = 0.10   # a drive under 10% free is flagged


def drives(partitions, usage) -> list[dict]:
    """Fixed drives with their space. `partitions` and `usage` are psutil's (injected for tests)."""
    out, seen = [], set()
    for part in partitions:
        opts = (part.opts or "").lower()
        if "cdrom" in opts or "removable" in opts or not part.fstype:
            continue
        if part.mountpoint in seen:
            continue
        seen.add(part.mountpoint)
        try:
            u = usage(part.mountpoint)
        except OSError:
            continue
        free_share = u.free / u.total if u.total else 0
        out.append({"name": part.mountpoint.rstrip("\\\\/") or part.mountpoint,
                    "total": u.total, "free": u.free, "used": u.used,
                    "percent": round(100 * u.used / u.total) if u.total else 0,
                    "text": f"{size_text(u.free)} free of {size_text(u.total)}",
                    "low": free_share < LOW_SPACE})
    return out


class StorageMixin:
    """The Storage screen (Utilities) and the Steam download count."""

    def _storage(self) -> dict:
        try:
            import psutil
            disk = drives(psutil.disk_partitions(all=False), psutil.disk_usage)
        except Exception as exc:   # noqa: BLE001 (show what can be shown)
            log.write(f"storage: drives unavailable: {exc}")
            disk = []
        root = win.steam_path()
        games, queue = [], []
        if root is not None:
            try:
                games = steam_library.game_sizes(root)[:8]
                queue = steam_library.downloads(root)
            except OSError as exc:
                log.write(f"storage: Steam libraries unreadable: {exc}")
        for g in games:
            g["text"] = size_text(g["bytes"])
        for d in queue:
            if d["total"]:
                d["text"] = f"{size_text(d['done'])} of {size_text(d['total'])}"
            else:
                d["text"] = {"queued": "Update waiting", "paused": "Paused"}.get(d["state"], "Starting")
        return {"drives": disk, "games": games, "downloads": queue, "steam": root is not None}

    def _downloads_subtitle(self) -> str:
        now = time.monotonic()
        cached = getattr(self, "_dl_cache", None)
        if cached is not None and now - cached[0] < 15:
            return cached[1]
        text = self._count_downloads()
        self._dl_cache = (now, text)
        return text

    def _count_downloads(self) -> str:
        root = win.steam_path()
        if root is None:
            return "Drives and space"
        try:
            active = [d for d in steam_library.downloads(root) if d["state"] == "downloading"]
        except OSError:
            active = []
        return f"{len(active)} Steam download{'s' if len(active) != 1 else ''}" if active else "Drives and space"


# A capture opened in Windows' viewer (Photos or Media Player): the controller works as a mouse.
VIEWER = config.Tile(config.PROGRAM, "Captures", "explorer.exe", "#8e24aa", id="capture-viewer")


class CapturesMixin:
    """Screenshots from the quick menu and the Captures list (Utilities)."""

    def _captures(self) -> dict:
        items = captures.list_captures(captures.folders())
        self._capture_paths = [c["path"] for c in items]   # the page refers to them by number
        return {"items": [{"n": i, "name": c["name"], "kind": c["kind"],
                           "when": captures.when_text(c["mtime"]), "size": size_text(c["bytes"])}
                          for i, c in enumerate(items)]}

    def _open_capture(self, number: str) -> dict:
        paths = getattr(self, "_capture_paths", [])
        try:
            path = paths[int(number)]
        except (ValueError, IndexError):
            return {"message": "That capture is no longer there.", "refresh": False}
        try:
            os.startfile(path)   # type: ignore[attr-defined]  # Windows only
        except (OSError, AttributeError) as exc:
            log.write(f"captures: could not open a capture: {exc}")
            return {"message": "Windows could not open it.", "refresh": False}
        self.watch = None
        self.active_tile = VIEWER
        self._hide()
        return {"refresh": False}

    def _take_screenshot(self) -> None:
        """Win+PrtScn (saved to Pictures\\Screenshots), with the quick menu out of the way."""
        before = captures.newest_mtime(captures.folders())
        self._close_menu()
        time.sleep(0.5)
        system.tap("lwin", "snapshot")
        for _ in range(15):
            time.sleep(0.2)
            if captures.newest_mtime(captures.folders()) > before:
                self._notify("Screenshot saved to Pictures > Screenshots", "\U0001F4F7")
                return
        log.write("captures: no new screenshot appeared")
