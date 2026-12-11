"""Item providers and the registry that turns stored tiles into items.

Adding a source (Epic/GOG, emulators, Plex) means adding a Provider subclass and listing it
in `default_registry()` before CustomProvider; the page and launcher need no changes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from .. import config, items
from .base import Provider
from .custom import CustomProvider
from .epic import EpicProvider
from .gog import GogProvider
from .retroarch import RetroArchProvider
from .steam import SteamProvider
from .stock import StockProvider

__all__ = ["Provider", "Registry", "default_registry", "CustomProvider", "EpicProvider", "GogProvider",
           "RetroArchProvider", "SteamProvider", "StockProvider"]

# Sources of games the Import games screen scans, in the order it lists them.
GAME_SOURCES = (("steam", "Steam"), ("epic", "Epic Games"), ("gog", "GOG"), ("retroarch", "RetroArch"))


class Registry:
    """Providers in priority order; the first that owns a tile describes it."""

    def __init__(self, providers: list[Provider]) -> None:
        if not providers or not isinstance(providers[-1], CustomProvider):
            providers = [*providers, CustomProvider()]
        self.providers = providers

    def get(self, name: str) -> Provider:
        return next(p for p in self.providers if p.name == name)

    def provider_for(self, tile: config.Tile) -> Provider:
        return next(p for p in self.providers if p.owns(tile))

    def item(self, tile: config.Tile, state: items.ItemState | None = None,
             with_artwork: bool = False) -> items.Item:
        """The item for a stored tile, with the player's state applied."""
        provider = self.provider_for(tile)
        state = state or items.ItemState()
        return items.Item(
            id=tile.id, name=state.custom_name or tile.name,
            category=state.category or provider.category(tile),
            provider=provider.name,
            launch_method=items.LAUNCH_METHODS[tile.kind],
            target=tile.target,
            process_match=provider.process_match(tile),
            controller_support=provider.controller_support(tile),
            kind=tile.kind, color=tile.color,
            artwork={k: str(v) for k, v in provider.artwork(tile).items()} if with_artwork else {},
            last_played=state.last_played, play_count=state.play_count, is_favorite=state.favorite,
        )

    def items(self, tiles: list[config.Tile], store: items.ItemStore) -> list[items.Item]:
        return [self.item(t, store.get(t.id)) for t in tiles]


def default_registry(steam_root: Callable[[], Path | None]) -> Registry:
    return Registry([SteamProvider(steam_root), EpicProvider(), GogProvider(), RetroArchProvider(steam_root),
                     StockProvider(), CustomProvider()])
