"""Adding games and programs."""
from __future__ import annotations

import ntpath
import threading
from urllib.parse import urlparse

from .. import (
    config,
    log,
    providers,
    shortcuts,
)


class ImportMixin:
    """Adding things: Import games (Steam, Epic, GOG, RetroArch), Add game, the program picker."""

    def _discovered(self) -> list[tuple[str, config.Tile]]:
        """(source label, tile) for every game the stores report as installed."""
        found = []
        for name, label in providers.GAME_SOURCES:
            try:
                tiles = self.registry.get(name).discover()
            except Exception as exc:   # one broken source must not hide the others
                log.write(f"import: {label} scan failed: {exc}")
                continue
            found += [(label, t) for t in tiles]
        return found

    def _already_added(self, tile: config.Tile) -> bool:
        if tile.kind == config.STEAM:   # older imports gave Steam tiles random ids
            return any(t.kind == config.STEAM and t.target == tile.target for t in self.tiles)
        return any(t.id == tile.id for t in self.tiles)

    def scan_games(self) -> dict:
        """Installed games for the Import games checklist."""
        games = [{"key": t.id, "name": t.name, "source": label, "added": self._already_added(t)}
                 for label, t in self._discovered()]
        log.write(f"import: found {len(games)} game(s), "
                  f"{sum(1 for g in games if not g['added'])} not yet in GameNow")
        return {"games": games}

    def import_games(self, keys: list) -> dict:
        wanted = {str(k) for k in (keys or [])}
        added = []
        for _, tile in self._discovered():
            if tile.id in wanted and not self._already_added(tile):
                tile.color = self._next_color()
                self.tiles.append(tile)
                added.append(tile)
        if added:
            self._save()
            for tile in added:
                self._queue_icon(tile)
                self._queue_art(tile)
            if self._start_threads and any(t.kind == config.STEAM for t in added):
                threading.Thread(target=self._check_coop, daemon=True).start()
        count = len(added)
        return {"ok": True, "count": count,
                "message": f"Added {count} game{'' if count == 1 else 's'}." if count else "Nothing new to add."}

    def add_tile(self, kind: str, target: str, name: str, args: str = "") -> dict:
        name = (name or "").strip()
        args = (args or "").strip()
        target = (target or "").strip()
        try:
            if kind == "steam":
                appid = config.parse_appid(target)
                if not appid:
                    return {"ok": False, "message": "That doesn't look like a Steam App ID."}
                tile = config.Tile(config.STEAM, name or f"Steam {appid}", appid, self._next_color())
            elif kind == "program":
                if not target:
                    return {"ok": False, "message": "Choose a program first."}
                default_name = ntpath.splitext(ntpath.basename(target))[0]
                tile = config.Tile(config.PROGRAM, name or default_name, target, self._next_color(),
                                   args=args)
            elif kind == "web":
                if not target.lower().startswith(("http://", "https://")):
                    return {"ok": False, "message": "The address must start with http:// or https://"}
                tile = config.Tile(config.WEB, name or (urlparse(target).hostname or target), target, self._next_color())
            else:
                return {"ok": False, "message": "Unknown kind of game."}
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        self.tiles.append(tile)
        self._save()
        self._queue_icon(tile)
        self._queue_art(tile)
        return {"ok": True, "message": f"Added {tile.name}."}

    def programs(self) -> dict:
        """Start-menu programs for the controller picker. `added` marks ones already tiles."""
        try:
            found = shortcuts.scan()
        except OSError as exc:
            log.write(f"programs: Start menu scan failed: {exc}")
            found = []
        have = {(t.target.lower(), t.args.lower()) for t in self.tiles if t.kind == config.PROGRAM}
        log.write(f"programs: {len(found)} Start-menu program(s)")
        return {"programs": [
            {"name": p.name, "target": p.target, "args": p.args, "folder": p.folder,
             "added": (p.target.lower(), p.args.lower()) in have}
            for p in found]}

    def pick_exe(self) -> str:
        """Native file picker for a program. Returns the chosen path, or '' if cancelled."""
        if self.window is None:
            return ""
        import webview

        dialog = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
        result = self.window.create_file_dialog(
            dialog, allow_multiple=False, file_types=("Programs (*.exe)", "All files (*.*)"))
        return result[0] if result else ""
