"""Tile icons and artwork."""
from __future__ import annotations

import secrets
import threading
import time

from .. import (
    config,
    griddb,
    icons,
    log,
    sections,
    steam_library,
    stock,
    win,
)
from .common import (
    _icon_data_uri,
)

ART_SLOT_LABELS = {
    "grid": "Games cover",
    "wide": "Home card",
    "hero": "Hero backdrop",
}
ART_PICK_MAX_SESSIONS = 8
ART_PICK_TTL = 900.0


class ArtworkMixin:
    """Tile icons and artwork: Steam's cached art, SteamGridDB downloads, generated icons."""

    def _steam_art(self, tile: config.Tile, kind: str) -> str | None:
        """Steam's own cached artwork for a Steam game, as a file URL (looked up once)."""
        if tile.kind != config.STEAM:
            return None
        cache = self.__dict__.setdefault("_steam_art_cache", {})
        key = (tile.target, kind)
        if key not in cache:
            root = win.steam_path()
            path = steam_library.library_art(root, tile.target, kind) if root else None
            cache[key] = path.as_uri() if path else None
        return cache[key]

    # --- recently played ------------------------------------------------------------------

    def _art_uri(self, tile: config.Tile, kind: str) -> str | None:
        """SteamGridDB art as a file URL. The page is itself a local file, so it can load
        these directly; embedding banners would push megabytes through every refresh.
        The modification time busts the cache when the art is replaced."""
        if stock.is_stock(tile.id):
            return None
        path = griddb.art_path(tile.id, kind)
        if path is None:
            return None
        try:
            return f"{path.as_uri()}?v={int(path.stat().st_mtime)}"
        except OSError:
            return None

    ICON_REF = "gnicon:"

    def _tile_icon(self, tile: config.Tile) -> str | None:
        """Bundled stock artwork is referenced by URL (it sits next to the page). Generated
        icons are sent by reference ("gnicon:<id>:<mtime>"): the page asks for each one once
        through icons() and keeps it, so a refresh no longer carries every icon's bytes."""
        if stock.icon_file(tile.id) is not None:
            return f"stock/{tile.id}.png"
        grid = self._art_uri(tile, "grid")
        if grid is not None:
            return grid
        path = icons.icon_path(tile)
        try:
            mtime = int(path.stat().st_mtime)
        except OSError:
            return None
        return f"{self.ICON_REF}{tile.id}:{mtime}"

    def icons(self, refs: list) -> dict:
        """The icons behind "gnicon:" references, as data URIs (unknown ones are left out)."""
        out = {}
        for ref in list(refs or [])[:2000]:
            ref = str(ref)
            if not ref.startswith(self.ICON_REF):
                continue
            tile = self._tile(ref[len(self.ICON_REF):].rsplit(":", 1)[0])
            if tile is None:
                continue
            path = icons.icon_path(tile)
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            cached = self._uri_cache.get(path)
            if cached is None or cached[0] != mtime:
                cached = (mtime, _icon_data_uri(path))
                self._uri_cache[path] = cached
            if cached[1]:
                out[ref] = cached[1]
        return out

    def set_griddb_key(self, key: str) -> dict:
        key = (key or "").strip()
        if not key:
            return {"ok": False, "message": "Paste your SteamGridDB API key first."}
        if len(key) > 200 or any(c.isspace() for c in key):
            return {"ok": False, "message": "That does not look like a SteamGridDB API key."}
        try:
            griddb.save_key(key)
        except OSError as exc:
            return {"ok": False, "message": f"Could not save the key: {exc}"}
        self._art_enabled = True
        count = self._queue_all_art(force=False)
        log.write("steamgriddb: key saved")
        return {"ok": True, "message": f"Key saved. Fetching artwork for {count} tile(s)..."}

    def _wants_art(self, tile: config.Tile) -> bool:
        # Stock tiles bring their own artwork; websites rarely exist on SteamGridDB.
        return not stock.is_stock(tile.id) and tile.kind in (config.STEAM, config.PROGRAM, config.STORE, config.URI)

    def _needs_portrait_upgrade(self, tile: config.Tile) -> bool:
        return self._library_section(tile) == sections.GAMES and griddb.portrait_upgrade_needed(tile.id)

    def _queue_art(self, tile: config.Tile, force: bool = False) -> bool:
        if not self._wants_art(tile) or not griddb.read_key():
            return False
        if not force:
            has_all = all(griddb.art_path(tile.id, kind) is not None for kind in griddb.ART_KINDS)
            needs_upgrade = self._needs_portrait_upgrade(tile)
            if tile.id in self._art_attempted or (has_all and not needs_upgrade):
                return False
        self._art_attempted.add(tile.id)
        self._art_jobs.put((tile, bool(force)))
        return True

    def _queue_all_art(self, force: bool) -> int:
        return sum(1 for tile in list(self.tiles) if self._queue_art(tile, force))

    def _fetch_art_for_tile(self, tile: config.Tile, force: bool, key: str) -> dict[str, bool]:
        """Run one automatic/forced SteamGridDB sync for `tile` while respecting shared custom
        ownership and targeted portrait upgrades for legacy non-portrait Games covers."""
        skip = set(griddb.custom_slots(tile.id))
        portrait_only_grid = False
        if not force:
            for kind in griddb.ART_KINDS:
                if kind in skip:
                    continue
                if griddb.art_path(tile.id, kind) is not None:
                    if kind == "grid" and self._needs_portrait_upgrade(tile):
                        portrait_only_grid = True
                    else:
                        skip.add(kind)
        if len(skip) >= len(griddb.ART_KINDS):
            return {k: False for k in griddb.ART_KINDS}
        return griddb.fetch(tile, key, skip_kinds=skip, portrait_only_grid=portrait_only_grid)

    def _art_worker(self) -> None:
        while True:
            job = self._art_jobs.get()
            tile, force = job if isinstance(job, tuple) else (job, False)
            key = griddb.read_key()
            if not key or not self._art_enabled or self._tile(tile.id) is None:
                continue
            try:
                got = self._fetch_art_for_tile(tile, force, key)
            except griddb.GridDBError as exc:
                log.write(f"steamgriddb: '{tile.name}': {exc}")
                if "rejected the API key" in str(exc):
                    self._art_enabled = False
                    self._toast(str(exc))
                continue
            except Exception as exc:  # never let one bad reply stop the worker
                log.write(f"steamgriddb: '{tile.name}' failed: {exc}")
                continue
            log.write(
                f"steamgriddb: '{tile.name}' "
                f"grid={'yes' if got.get('grid') else 'no'} "
                f"wide={'yes' if got.get('wide') else 'no'} "
                f"hero={'yes' if got.get('hero') else 'no'}"
            )
            if any(got.values()):
                self._run_js("window.gn && window.gn.refresh()")
            time.sleep(0.3)  # be gentle with the API

    def _art_pick_store(self) -> tuple[threading.Lock, dict]:
        lock = self.__dict__.setdefault("_art_pick_lock", threading.Lock())
        sessions = self.__dict__.setdefault("_art_pick_sessions", {})
        return lock, sessions

    def _art_action(self, tile: config.Tile, action: str) -> dict:
        """Controller-driven SteamGridDB artwork picker via item_action (no new bridge methods)."""
        if not self._wants_art(tile):
            return {"ok": False, "message": "Artwork cannot be changed for this item."}
        parts = action.split(":")
        op = parts[1] if len(parts) > 1 else ""
        if op == "list" and len(parts) == 3:
            slot = parts[2]
            if slot not in griddb.ART_KINDS:
                return {"ok": False, "message": "Unknown artwork slot."}
            key = griddb.read_key()
            if not key:
                return {"ok": False, "open": "sgdb", "message": "Add a SteamGridDB API key first."}
            try:
                records = griddb.list_candidates(tile, slot, key, limit=18)
            except griddb.GridDBError as exc:
                log.write(f"steamgriddb: picker list failed: {exc}")
                return {"ok": False, "message": str(exc)}
            token = secrets.token_hex(8)
            now = time.monotonic()
            lock, sessions = self._art_pick_store()
            with lock:
                expired = [k for k, v in sessions.items() if now - v[0] > ART_PICK_TTL]
                for k in expired:
                    sessions.pop(k, None)
                while len(sessions) >= ART_PICK_MAX_SESSIONS:
                    oldest = min(sessions.items(), key=lambda kv: kv[1][0])[0]
                    sessions.pop(oldest, None)
                sessions[token] = (now, tile.id, slot, records)
            return {
                "ok": True,
                "tileId": tile.id,
                "tileName": self._display_name(tile),
                "slot": slot,
                "token": token,
                "custom": slot in griddb.custom_slots(tile.id),
                "items": [
                    {
                        "index": idx,
                        "thumb": rec["thumb"],
                        "width": rec["width"],
                        "height": rec["height"],
                        "score": rec["score"],
                        "style": rec["style"],
                    }
                    for idx, rec in enumerate(records)
                ],
            }
        if op == "pick" and len(parts) == 4:
            token, raw_idx = parts[2], parts[3]
            try:
                idx = int(raw_idx)
            except ValueError:
                return {"ok": False, "message": "Invalid artwork selection."}
            now = time.monotonic()
            lock, sessions = self._art_pick_store()
            with lock:
                entry = sessions.get(token)
            if entry is None or now - entry[0] > ART_PICK_TTL:
                return {"ok": False, "message": "Artwork choices expired. Open Change artwork again."}
            _, expected_tile_id, slot, records = entry
            if expected_tile_id != tile.id or idx < 0 or idx >= len(records):
                return {"ok": False, "message": "Invalid artwork selection."}
            start_gen = griddb.slot_generation(tile.id, slot)
            try:
                committed = griddb.save_record(
                    tile.id,
                    slot,
                    records[idx],
                    source="custom",
                    expected_gen=start_gen,
                )
            except (griddb.GridDBError, OSError) as exc:
                log.write(f"steamgriddb: custom {slot} failed: {exc}")
                return {"ok": False, "message": f"Could not save artwork: {exc}"}
            if not committed:
                return {"ok": False, "message": "Artwork changed while downloading. Try again.", "refresh": True}
            log.write(f"steamgriddb: custom {slot} saved for '{tile.name}'")
            label = ART_SLOT_LABELS.get(slot, "Artwork")
            return {"ok": True, "message": f"Updated {label} for {self._display_name(tile)}.", "refresh": True}
        if op == "reset" and len(parts) == 3:
            slot = parts[2]
            if slot not in griddb.ART_KINDS:
                return {"ok": False, "message": "Unknown artwork slot."}
            try:
                griddb.reset_slot(tile.id, slot)
            except OSError as exc:
                log.write(f"steamgriddb: reset {slot} failed: {exc}")
                return {"ok": False, "message": f"Could not reset artwork: {exc}"}
            if griddb.read_key():
                self._art_enabled = True
                self._art_attempted.discard(tile.id)
                self._queue_art(tile, force=False)
            label = ART_SLOT_LABELS.get(slot, "Artwork")
            return {"ok": True, "message": f"Reset {label} for {self._display_name(tile)}.", "refresh": True}
        return {"ok": False, "message": "Unknown artwork option."}

    def _queue_icon(self, tile: config.Tile) -> None:
        if tile.kind in (config.WEB, config.STORE) or stock.icon_file(tile.id) is not None:
            return
        if tile.id in self._icon_attempted or icons.icon_path(tile).exists():
            return
        self._icon_attempted.add(tile.id)
        with self._icon_lock:
            self._icon_jobs.append(tile)

    def _icon_worker(self) -> None:
        while True:
            tile = None
            with self._icon_lock:
                if self._icon_jobs:
                    tile = self._icon_jobs.pop(0)
            if tile is None:
                time.sleep(0.5)
                continue
            try:
                art = self.registry.provider_for(tile).artwork(tile)
                built = icons.build(tile, art.get("poster") if tile.id.startswith("ra-") else None)
            except Exception as exc:
                log.write(f"icon worker error for '{tile.name}': {exc}")
                built = False
            if built:
                self._run_js("window.gn && window.gn.refresh()")
