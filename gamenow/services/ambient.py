"""The screensaver's slides."""
from __future__ import annotations

import time

from .. import (
    config,
    stats,
)
from .common import (
    played_label,
)


class AmbientMixin:
    """The screensaver's slides."""

    AMBIENT_MAX = 40

    def _ambient_slides(self) -> list[dict]:
        """Backdrops for the screensaver: recently played first, then the rest; each with a
        line about it. Plex's Continue Watching joins in when linked."""
        now = time.time()
        slides = []
        ranked = sorted(self._visible_tiles(), key=lambda t: -self._last_played(t))
        for tile in ranked:
            image = self._art_uri(tile, "hero") or self._steam_art(tile, "hero")
            if not image:
                continue
            played = self._last_played(tile)
            total = self._total_seconds(tile)
            line = (played_label(played, now) if played
                    else f"{stats.duration(total)} played" if total >= 3600
                    else self._tile_item_kicker(tile))
            slides.append({"image": image, "name": tile.name, "line": line})
        for card in self.plex_shelf():
            if card.get("hero"):
                slides.append({"image": card["hero"], "name": card["name"],
                               "line": f"Continue Watching \u00B7 {card['subtitle']}"})
        return slides[: self.AMBIENT_MAX]

    def _last_played(self, tile: config.Tile) -> int:
        played = self.item_state.get(tile.id).last_played
        if tile.kind == config.STEAM:
            played = max(played, int(self._steam_played.get(tile.target, 0)))
        return played

    def _tile_item_kicker(self, tile: config.Tile) -> str:
        return {config.STEAM: "Steam game", config.BIG_PICTURE: "Steam", config.WEB: "Website",
                config.URI: "Epic Games"}.get(tile.kind, "In your library")
