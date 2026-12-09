"""Tile icons and artwork."""
from __future__ import annotations

import time

from .. import (
    config,
    griddb,
    icons,
    log,
    steam_library,
    stock,
    win,
)
from .common import (
    _icon_data_uri,
)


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

    def _queue_art(self, tile: config.Tile, force: bool = False) -> bool:
        if not self._wants_art(tile) or not griddb.read_key():
            return False
        if not force and (tile.id in self._art_attempted or griddb.art_path(tile.id, "grid")):
            return False
        self._art_attempted.add(tile.id)
        self._art_jobs.put(tile)
        return True

    def _queue_all_art(self, force: bool) -> int:
        return sum(1 for tile in list(self.tiles) if self._queue_art(tile, force))

    def _art_worker(self) -> None:
        while True:
            tile = self._art_jobs.get()
            key = griddb.read_key()
            if not key or not self._art_enabled or self._tile(tile.id) is None:
                continue
            try:
                got_grid, got_hero = griddb.fetch(tile, key)
            except griddb.GridDBError as exc:
                log.write(f"steamgriddb: '{tile.name}': {exc}")
                if "rejected the API key" in str(exc):
                    self._art_enabled = False
                    self._toast(str(exc))
                continue
            except Exception as exc:  # never let one bad reply stop the worker
                log.write(f"steamgriddb: '{tile.name}' failed: {exc}")
                continue
            log.write(f"steamgriddb: '{tile.name}' grid={'yes' if got_grid else 'no'} "
                      f"hero={'yes' if got_hero else 'no'}")
            if got_grid or got_hero:
                self._run_js("window.gn && window.gn.refresh()")
            time.sleep(0.3)  # be gentle with the API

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
