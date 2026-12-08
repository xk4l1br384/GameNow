"""Steam: Big Picture and Steam games."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .. import config, items, steam_library
from .base import Provider

# Steam library cache name for each artwork role.
ART_KINDS = {"poster": "portrait", "hero": "hero", "icon": "header"}


class SteamProvider(Provider):
    name = "steam"

    def __init__(self, steam_root: Callable[[], Path | None]) -> None:
        self._steam_root = steam_root   # looked up lazily; Steam may be installed later

    def owns(self, tile: config.Tile) -> bool:
        return tile.kind in (config.STEAM, config.BIG_PICTURE)

    def discover(self) -> list[config.Tile]:
        root = self._steam_root()
        if root is None:
            return []
        return [config.Tile(config.STEAM, name, appid,
                            config.PALETTE[int(appid) % len(config.PALETTE)], id=f"steam-{appid}")
                for appid, name in steam_library.installed_games(root)]

    def category(self, tile: config.Tile) -> str:
        return items.GAME

    def process_match(self, tile: config.Tile) -> str:
        return "bigpicture" if tile.kind == config.BIG_PICTURE else tile.target

    def artwork(self, tile: config.Tile) -> dict[str, Path]:
        root = self._steam_root()
        if root is None or tile.kind != config.STEAM:
            return {}
        found = {role: steam_library.library_art(root, tile.target, kind) for role, kind in ART_KINDS.items()}
        return {role: path for role, path in found.items() if path is not None}
