"""Sections shown in the left rail. Pure logic, no UI imports.

Home: the dashboard. Shelves (Jump Back In, Favorites, Your Games, Movies & TV, Music, Apps)
built on the fly from the library and play history; nothing is stored for it.
Recent: the most recently played games and apps (Steam's own history plus launches from
GameNow). No longer in the rail; it feeds Home's Jump Back In shelf.
Games: Steam Big Picture and game-centric tiles (Steam games).
Apps: program tiles (.exe), e.g. Plex, YouTube Music, Pocket Casts later on.
Utilities: actions that add things (import Steam games, add a game).
Settings: startup, tile size, exit.
"""
from __future__ import annotations

from . import config

HOME = "home"
RECENT = "recent"
GAMES = "games"
APPS = "apps"
UTILITIES = "utilities"
SETTINGS = "settings"
ORDER = (HOME, GAMES, APPS, UTILITIES, SETTINGS)
TITLES = {HOME: "Home", RECENT: "Recent", GAMES: "Games", APPS: "Apps", UTILITIES: "Utilities", SETTINGS: "Settings"}

SETTINGS_ACTIONS = (("size", "Tile size"), ("startup", "Start with Windows"), ("exit", "Exit GameNow"))


# Programs added by a game store's import (GOG, RetroArch) are games, not apps.
GAME_ID_PREFIXES = ("gog-", "epic-", "ra-", "local-")


def section_of(tile: config.Tile) -> str:
    if tile.kind in (config.BIG_PICTURE, config.STEAM, config.URI) or tile.id.startswith(GAME_ID_PREFIXES):
        return GAMES
    return APPS  # programs and websites


def tiles_in(section: str, tiles: list[config.Tile]) -> list[config.Tile]:
    """Tiles of one section, keeping their relative order."""
    return [t for t in tiles if section_of(t) == section]


def next_section(current: str, delta: int) -> str:
    """Move through the rail, clamped at both ends (LB = -1, RB = +1)."""
    i = ORDER.index(current) + delta
    return ORDER[min(max(i, 0), len(ORDER) - 1)]


# --- Home shelves ------------------------------------------------------------------------------

JUMP_BACK_IN, FAVORITES, CONTINUE_WATCHING, COUCH_COOP, WATCHLIST = "jump", "favorites", "plex", "coop", "watchlist"
PLEX_RECENT = "plexnew"
PODCASTS = "podnext"
# Category shelves, in their order when nothing has been played yet (items.CATEGORIES ids).
CATEGORY_SHELVES = (("game", "Your Games"), ("video", "Movies & TV"), ("music", "Music"), ("app", "Apps"))
SHELF_TITLES = {JUMP_BACK_IN: "Jump Back In", CONTINUE_WATCHING: "Continue Watching", FAVORITES: "Favorites",
                COUCH_COOP: "Couch Co-op", WATCHLIST: "Watchlist", PLEX_RECENT: "Recently Added on Plex", PODCASTS: "Podcasts: Up Next",
                **dict(CATEGORY_SHELVES)}


def home_shelves(recent: list[dict], cards: list[tuple[dict, int]], systems: bool = True,
                 watching: list[dict] | None = None, coop: bool = False,
                 watchlist: list[dict] | None = None, plex_recent: list[dict] | None = None,
                 podcasts: list[dict] | None = None) -> list[dict]:
    """Home's shelves. `recent` are Jump Back In cards (newest first); `cards` are
    (card, last played) for every tile, in library order, each card carrying its "category"
    and "favorite". Within a shelf the most recently played come first (ties keep library
    order); the category shelves are ordered by their most recent play. Empty shelves are
    left out. Home cards are fixed: they launch and have options, but are not moved there.

    With `systems`, cards carrying a "system" (emulator games) get a shelf per system, ranked
    with the category shelves, instead of joining Your Games. `watching` (Plex's Continue
    Watching, in Plex's order) comes right after Jump Back In. With `coop` (two or more
    controllers connected), couch co-op games get a shelf at the top."""
    def shelf(shelf_id: str, entries: list[tuple[dict, int]], title: str | None = None) -> dict:
        ranked = sorted(enumerate(entries), key=lambda e: (-e[1][1], e[0]))
        return {"id": shelf_id, "title": title or SHELF_TITLES[shelf_id],
                "items": [{**card, "fixed": True} for _, (card, _) in ranked]}

    shelves = []
    together = [(c, t) for c, t in cards if c.get("coop")] if coop else []
    if together:
        shelves.append(shelf(COUCH_COOP, together))
    if recent:
        shelves.append({"id": JUMP_BACK_IN, "title": SHELF_TITLES[JUMP_BACK_IN],
                        "items": [{**card, "fixed": True} for card in recent]})
    if watching:
        shelves.append({"id": CONTINUE_WATCHING, "title": SHELF_TITLES[CONTINUE_WATCHING],
                        "items": [{**card, "fixed": True} for card in watching]})
    if watchlist:
        shelves.append({"id": WATCHLIST, "title": SHELF_TITLES[WATCHLIST],
                        "items": [{**card, "fixed": True} for card in watchlist]})
    if plex_recent:
        shelves.append({"id": PLEX_RECENT, "title": SHELF_TITLES[PLEX_RECENT],
                        "items": [{**card, "fixed": True} for card in plex_recent]})
    if podcasts:
        shelves.append({"id": PODCASTS, "title": SHELF_TITLES[PODCASTS],
                        "items": [{**card, "fixed": True} for card in podcasts]})
    favorites = [(c, t) for c, t in cards if c.get("favorite")]
    if favorites:
        shelves.append(shelf(FAVORITES, favorites))
    by_category = []
    on_system = (lambda c: bool(c.get("system"))) if systems else (lambda c: False)
    for rank, (category, _) in enumerate(CATEGORY_SHELVES):
        entries = [(c, t) for c, t in cards if c.get("category") == category and not on_system(c)]
        if entries:
            latest = max(t for _, t in entries)
            by_category.append((-latest, rank, shelf(category, entries)))
    names = sorted({c["system"] for c, _ in cards if on_system(c)}, key=str.lower)
    for rank, name in enumerate(names, start=len(CATEGORY_SHELVES)):
        entries = [(c, t) for c, t in cards if on_system(c) and c["system"] == name]
        latest = max(t for _, t in entries)
        by_category.append((-latest, rank, shelf(f"system:{name}", entries, name)))
    shelves.extend(entry[2] for entry in sorted(by_category, key=lambda e: (e[0], e[1])))
    return shelves
