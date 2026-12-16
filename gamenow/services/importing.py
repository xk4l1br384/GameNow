"""Adding games and programs."""
from __future__ import annotations

import ntpath
import threading
import uuid
from pathlib import Path
from urllib.parse import urlparse

from .. import (
    config,
    discovery,
    log,
    providers,
    shortcuts,
)


SAVE_ERROR = "GameNow couldn't save your library. Try again."


class ImportMixin:
    """Adding things: Import games (Steam, Epic, GOG, RetroArch), Add game, the program picker."""

    def _visible_tiles(self) -> list[config.Tile]:
        """Saved library visibility depends on explicit Hide, not installation."""
        hidden = set(self.settings["hidden_games"])
        return [tile for tile in self.tiles if discovery.hidden_key(tile) not in hidden]

    def _installation_missing(self, tile: config.Tile) -> bool:
        """A completed provider snapshot did not detect this saved shortcut."""
        pair = discovery.identity(tile)
        if pair is None:
            return False
        source, key = pair
        snapshot = self._installed_sources.get(source)
        return snapshot is not None and key not in snapshot

    def _commit_import(self, added: list[config.Tile], unhide: set[str] | None = None) -> bool:
        """Persist the proposed changes before exposing them. Caller holds _state_lock."""
        if not added and not unhide:
            return True
        hidden = [key for key in self.settings["hidden_games"] if key not in unhide] if unhide else None
        if not self._save(tiles=[*self.tiles, *added], hidden_games=hidden):
            return False
        self.tiles.extend(added)
        if hidden is not None:
            self.settings["hidden_games"] = hidden
        return True

    def _sync_installed_games(self) -> None:
        """Refresh installation status and add newly detected store games if enabled."""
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
                    found.extend(tiles)
                except Exception as exc:
                    log.write(f"library sync: {source} scan failed: {exc}")
            local = {t.id for t in list(self.tiles)
                     if t.id.startswith("local-") and discovery.is_file(t.target)}
            added = []
            with self._state_lock:
                if self._shutdown.is_set():
                    return
                if self.settings["auto_import_games"]:
                    hidden = set(self.settings["hidden_games"])
                    have = {discovery.identity_key(t) for t in self.tiles}
                    for tile in found:
                        key = discovery.identity_key(tile)
                        if key and key not in hidden and key not in have:
                            have.add(key)
                            added.append(tile)
                    if not self._commit_import(added):
                        added.clear()
                snapshot = dict(self._installed_sources)
                snapshot.update(updates)
                snapshot["local"] = local | {t.id for t in self.tiles if t.id.startswith("local-") and t.id not in self._installed_sources.get("local", set()) and discovery.is_file(t.target)}
                changed = snapshot != self._installed_sources
                self._installed_sources = snapshot
            for tile in added:
                self._queue_icon(tile)
                self._queue_art(tile)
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
                    added.append(tile)
                    have.add(path)
            if not self._commit_import(added):
                return {"ok": False, "count": 0, "retry": True, "message": SAVE_ERROR}
            self._folder_candidates = {}
            self._folder_token = ""
            if added and "local" in self._installed_sources:
                snapshot = dict(self._installed_sources)
                snapshot["local"] = set(snapshot["local"]) | {t.id for t in added}
                self._installed_sources = snapshot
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
        unhide = set()
        selected = [tile for _, tile in self._discovered() if tile.id in wanted]
        with self._state_lock:
            hidden = set(self.settings["hidden_games"])
            steam_targets = {t.target for t in self.tiles if t.kind == config.STEAM}
            tile_ids = {t.id for t in self.tiles}
            snapshot = {source: set(keys) for source, keys in self._installed_sources.items()}
            for tile in selected:
                key = discovery.hidden_key(tile)
                was_hidden = key in hidden and key not in unhide
                if was_hidden:
                    unhide.add(key)
                exists = tile.target in steam_targets if tile.kind == config.STEAM else tile.id in tile_ids
                if not exists:
                    tile.color = self._next_color(len(added))
                    added.append(tile)
                    tile_ids.add(tile.id)
                    if tile.kind == config.STEAM:
                        steam_targets.add(tile.target)
                elif was_hidden:
                    restored += 1
                pair = discovery.identity(tile)
                if pair and pair[0] in snapshot:
                    snapshot[pair[0]].add(pair[1])
            if not self._commit_import(added, unhide):
                return {"ok": False, "count": 0, "retry": True, "message": SAVE_ERROR}
            self._installed_sources = snapshot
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
        if kind == "nonsteam":
            return self._add_nonsteam_game(target, name, args)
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
        with self._state_lock:
            if not self._commit_import([tile]):
                return {"ok": False, "message": SAVE_ERROR}
        self._queue_icon(tile)
        self._queue_art(tile)
        return {"ok": True, "message": f"Added {tile.name}."}

    def _add_nonsteam_game(self, target: str, name: str, args: str) -> dict:
        """Save a local executable to the Games library without launching it."""
        if self.safe_mode or self._shutdown.is_set():
            return {"ok": False, "message": "Close safe mode before adding a game."}
        path = Path(target)
        if (not target or len(target) > 1024 or "\0" in target or target.startswith(("\\\\", "//"))
                or ":" in ntpath.splitdrive(target)[1] or not path.is_absolute()
                or path.suffix.lower() != ".exe" or not discovery.is_file(target)):
            return {"ok": False, "message": "Choose an existing .exe on a local drive."}
        key = discovery.path_key(target)
        tile = discovery.local_tile(path)
        tile.name = name or tile.name
        tile.args = args
        with self._state_lock:
            existing = next((t for t in self.tiles if t.kind == config.PROGRAM
                             and discovery.path_key(t.target) == key), None)
            if existing is not None:
                message = "This executable is already in GameNow."
                if discovery.hidden_key(existing) in self.settings["hidden_games"]:
                    message += " Use Restore hidden items to show it."
                elif self._effective_category(existing) != "game":
                    message += " Use its Options → Shelf → Game to move it."
                return {"ok": False, "message": message}
            if not self._commit_import([tile]):
                return {"ok": False, "message": SAVE_ERROR}
            if "local" in self._installed_sources:
                snapshot = dict(self._installed_sources)
                snapshot["local"] = set(snapshot["local"]) | {tile.id}
                self._installed_sources = snapshot
        self._queue_icon(tile)
        return {"ok": True, "message": f"Added {tile.name} to Games."}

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
