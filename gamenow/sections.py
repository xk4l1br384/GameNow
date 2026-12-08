"""Sections shown in the left rail. Pure logic, no UI imports.

Recent: the five most recently played games and apps (Steam's own history plus launches
from GameNow). Built on the fly; nothing is stored as a tile.
Games: Steam Big Picture and game-centric tiles (Steam games).
Apps: program tiles (.exe), e.g. Plex, YouTube Music, Pocket Casts later on.
Utilities: actions that add things (import Steam games, add a game).
Settings: startup, tile size, exit.
"""
from __future__ import annotations

from . import config

RECENT = "recent"
GAMES = "games"
APPS = "apps"
UTILITIES = "utilities"
SETTINGS = "settings"
ORDER = (RECENT, GAMES, APPS, UTILITIES, SETTINGS)
TITLES = {RECENT: "Recent", GAMES: "Games", APPS: "Apps", UTILITIES: "Utilities", SETTINGS: "Settings"}

UTILITY_ACTIONS = (("import", "Import Steam games"), ("add", "Add game"))
SETTINGS_ACTIONS = (("size", "Tile size"), ("startup", "Start with Windows"), ("exit", "Exit GameNow"))


def section_of(tile: config.Tile) -> str:
    if tile.kind in (config.BIG_PICTURE, config.STEAM):
        return GAMES
    return APPS  # programs and websites


def tiles_in(section: str, tiles: list[config.Tile]) -> list[config.Tile]:
    """Tiles of one section, keeping their relative order."""
    return [t for t in tiles if section_of(t) == section]


def next_section(current: str, delta: int) -> str:
    """Move through the rail, clamped at both ends (LB = -1, RB = +1)."""
    i = ORDER.index(current) + delta
    return ORDER[min(max(i, 0), len(ORDER) - 1)]
