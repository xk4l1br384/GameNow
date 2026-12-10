"""Adding games and programs."""
from __future__ import annotations

import ntpath
import threading
import uuid
from pathlib import Path
from .. import discovery
from urllib.parse import urlparse

from .. import (
    config,
    log,
    providers,
    shortcuts,
)


class ImportMixin:
    """Adding things: Import games (Steam, Epic, GOG, RetroArch), Add game, the program picker."""

    def _visible_tiles(self) -> list[config.Tile]:
        """Every saved tile except the ones the player hid. A store game that isn't installed
        stays (its favourite, play time and shelf are kept) and is marked "Not installed"."""
        hidden = set(self.settings["hidden_games"])
        return [t for t in self.tiles if discovery.hidden_key(t) not in hidden]

    def _installed(self, tile: config.Tile) -> bool | None:
        """True or False for a store or scanned game once a library sync has looked; None when
        unknown (not a store game, or that store couldn't be read)."""
        pair = discovery.identity(tile)
        if not pair:
            return None
        known = self._installed_sources.get(pair[0])
        return None if known is None else pair[1] in known

    def _sync_installed_games(self, add_new: bool | None = None) -> None:
        """Note which saved store games are installed. Adds newly installed ones only when the
        player asks (Refresh installed games) or turned on Settings → Add new games automatically.
        Never deletes saved records or artwork."""
        if add_new is None:
            add_new = bool(self.settings["auto_add_games"])
        if self.safe_mode or self._shutdown.is_set() or not self._discovery_lock.acquire(blocking=False):
            return
        try:
            found = []
            updates = {}
            for source in discovery.STORE_SOURCES:
                try:
                    tiles = self.registry.get(source).discover()
                    if source == "epic":
                        tiles = [t for t in tiles if t.folder and Path(t.folder).is_dir()]
                    elif source == "gog":
                        tiles = [t for t in tiles if discovery.is_file(t.target)]
                    updates[source] = {discovery.identity(t)[1] for t in tiles}
                    found.extend(t for t in tiles if not discovery.is_tool(t))
                except Exception as exc:
                    log.write(f"library sync: {source} scan failed: {exc}")
            updates["local"] = {t.id for t in list(self.tiles)
                                if t.id.startswith("local-") and discovery.is_file(t.target)}
            added = []
            with self._state_lock:
                if self._shutdown.is_set():
                    return
                if add_new:
                    hidden = set(self.settings["hidden_games"])
                    have = {discovery.identity_key(t) for t in self.tiles}
                    for tile in found:
                        key = discovery.identity_key(tile)
                        if key and key not in hidden and key not in have:
                            tile.color = self._next_color()
                            self.tiles.append(tile)
                            have.add(key)
                            added.append(tile)
                snapshot = {**self._installed_sources, **updates}
                changed = snapshot != self._installed_sources
                self._installed_sources = snapshot
            if added:
                self._save()
                for tile in added:
                    self._queue_icon(tile)
                    self._queue_art(tile)
                names = ", ".join(t.name for t in added[:3]) + (f" and {len(added) - 3} more" if len(added) > 3 else "")
                self._toast(f"Added {names}.")
            if changed or added:
                self._run_js("window.gn && window.gn.refresh()")
            log.write(f"library sync: {len(added)} new installed game(s)")
        finally:
            self._discovery_lock.release()

    def scan_folder(self, folder: str) -> dict:
        if self.safe_mode or not isinstance(folder, str) or len(folder) > 1024 or not folder.strip():
            return {"ok": False, "message": "Enter a local drive or folder outside safe mode."}
        try:
            root = Path(folder.strip())
            candidates, partial = discovery.scan_folder(root)
        except (ValueError, OSError) as exc:
            return {"ok": False, "message": str(exc)}
        token = uuid.uuid4().hex
        with self._state_lock:
            self._folder_candidates = {t.id: t for t in candidates}
            self._folder_token = token
            self.settings["game_scan_folder"] = str(root)
            have = {discovery.path_key(t.target) for t in self.tiles if t.kind == config.PROGRAM}
        self._save()
        return {"ok": True, "partial": partial, "token": token,
                "games": [{"key": t.id, "name": t.name, "source": t.target,
                           "added": discovery.path_key(t.target) in have} for t in candidates]}

    def import_folder_games(self, keys: list, token: str) -> dict:
        wanted = set(keys)
        added = []
        with self._state_lock:
            if not token or token != self._folder_token or self.safe_mode:
                return {"ok": False, "count": 0, "message": "Scan the folder again."}
            have = {discovery.path_key(t.target) for t in self.tiles if t.kind == config.PROGRAM}
            for key, tile in self._folder_candidates.items():
                path = discovery.path_key(tile.target)
                if key in wanted and path not in have and discovery.is_file(tile.target):
                    self.tiles.append(tile)
                    added.append(tile)
                    have.add(path)
            self._folder_candidates = {}
            self._folder_token = ""
            if added and "local" in self._installed_sources:
                self._installed_sources = {**self._installed_sources,
                                           "local": self._installed_sources["local"] | {t.id for t in added}}
        if added:
            self._save()
            for tile in added:
                self._queue_icon(tile)
                self._queue_art(tile)
        return {"ok": True, "count": len(added), "message": f"Added {len(added)} local game(s)."}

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
        if discovery.hidden_key(tile) in self.settings["hidden_games"]:
            return False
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
        restored = 0
        for _, tile in self._discovered():
            if tile.id not in wanted:
                continue
            with self._state_lock:
                key = discovery.hidden_key(tile)
                was_hidden = key and key in self.settings["hidden_games"]
                if was_hidden:
                    self.settings["hidden_games"].remove(key)
                if not self._already_added(tile):
                    tile.color = self._next_color()
                    self.tiles.append(tile)
                    added.append(tile)
                elif was_hidden:
                    restored += 1
                pair = discovery.identity(tile)
                if pair and pair[0] in self._installed_sources:
                    snapshot = dict(self._installed_sources)
                    snapshot[pair[0]] = set(snapshot[pair[0]]) | {pair[1]}
                    self._installed_sources = snapshot
        if added or restored:
            self._save()
            for tile in added:
                self._queue_icon(tile)
                self._queue_art(tile)
            if self._start_threads and any(t.kind == config.STEAM for t in added):
                threading.Thread(target=self._check_coop, daemon=True).start()
        count = len(added) + restored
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
