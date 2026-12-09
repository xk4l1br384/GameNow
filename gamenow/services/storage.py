"""Storage and downloads: drive space, the biggest installed games and Steam's download queue."""
from __future__ import annotations

import time

from .. import log, steam_library, win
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
