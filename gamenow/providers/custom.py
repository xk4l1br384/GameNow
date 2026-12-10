"""Anything the player added by hand: programs, websites, Store apps."""
from __future__ import annotations

from .. import config, items
from .base import Provider


class CustomProvider(Provider):
    name = "custom"

    def owns(self, tile: config.Tile) -> bool:
        return True   # the catch-all; always last in the registry

    def category(self, tile: config.Tile) -> str:
        return items.GAME if tile.id.startswith("local-") else items.APP
