"""Anything the player added by hand: programs, websites, Store apps."""
from __future__ import annotations

from .. import config
from .base import Provider


class CustomProvider(Provider):
    name = "custom"

    def owns(self, tile: config.Tile) -> bool:
        return True   # the catch-all; always last in the registry
