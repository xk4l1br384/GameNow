"""GameNow's built-in apps (Plex, Netflix, YouTube, YouTube Music)."""
from __future__ import annotations

from pathlib import Path

from .. import config, stock
from .base import Provider


class StockProvider(Provider):
    name = "stock"

    def owns(self, tile: config.Tile) -> bool:
        return stock.is_stock(tile.id)

    def category(self, tile: config.Tile) -> str:
        return stock.BY_ID[tile.id].category

    def controller_support(self, tile: config.Tile) -> str:
        return stock.BY_ID[tile.id].controller_support

    def artwork(self, tile: config.Tile) -> dict[str, Path]:
        icon = stock.icon_file(tile.id)
        return {"icon": icon} if icon is not None else {}
