"""The provider interface. A provider knows one source of items (Steam, GameNow's built-in
apps, things the player added; later Epic/GOG, emulators, Plex) and fills in what the rest of
GameNow needs to show and run them."""
from __future__ import annotations

import ntpath
from pathlib import Path
from urllib.parse import urlparse

from .. import config, items


class Provider:
    """Base class with sensible defaults; subclasses override what differs."""

    name = "custom"

    def owns(self, tile: config.Tile) -> bool:
        """This provider describes `tile`."""
        raise NotImplementedError

    def discover(self) -> list[config.Tile]:
        """Items this provider can find on the PC that the player may add (may be slow)."""
        return []

    def category(self, tile: config.Tile) -> str:
        return items.APP

    def controller_support(self, tile: config.Tile) -> str:
        return items.NATIVE

    def process_match(self, tile: config.Tile) -> str:
        """What identifies the item while it runs: exe name, App ID, package or host."""
        if tile.kind == config.PROGRAM:
            return ntpath.basename(tile.target).lower()
        if tile.kind == config.STORE:
            family = tile.target.split("!", 1)[0]
            return family.rpartition("_")[0] or family
        if tile.kind in (config.WEB, config.TV):
            return urlparse(tile.target).hostname or ""
        return tile.target

    def artwork(self, tile: config.Tile) -> dict[str, Path]:
        """Local artwork files by role ("poster", "hero", "icon"); only those that exist."""
        return {}
